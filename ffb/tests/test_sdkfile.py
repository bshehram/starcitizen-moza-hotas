"""sdkfile.py (plan T693 R14, R15, R19, R36) and the entry script's dispatcher: the manifest, the
held-handle hash check, the PE reader, the unpacking, the fetch against a local stand-in zip and a
stand-in opener. No test touches the network, the real DLL or a device."""
import os

os.environ["SCFFB_TEST"] = "1"
os.environ["SCDASH_TEST_NO_GAME"] = "1"

import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
import struct  # noqa: E402
import tempfile  # noqa: E402
import unittest  # noqa: E402
import zipfile  # noqa: E402
from contextlib import redirect_stdout  # noqa: E402
from pathlib import Path  # noqa: E402

import scffb_testlib as tl  # noqa: E402,F401  (the fence and sys.path)
from scffb import sdkfile  # noqa: E402

WINDOWS = os.name == "nt"


def make_pe(machine=sdkfile.PE_MACHINE_X64, imports=(), delayed=(), extra=b""):
    """A minimal PE image: one section at RVA 0x1000 (file offset 0x400) holding the import and
    delay-load descriptors and the DLL names; `extra` bytes after it make two files differ."""
    pe32plus = machine == sdkfile.PE_MACHINE_X64
    opt_size = 240 if pe32plus else 224
    data = bytearray(0x400)
    data[0:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x80)
    data[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<HHIIIHH", data, 0x84, machine, 1, 0, 0, 0, opt_size, 0x2022)
    opt = 0x98
    if pe32plus:
        struct.pack_into("<H", data, opt, 0x20B)
        struct.pack_into("<Q", data, opt + 24, 0x180000000)
        struct.pack_into("<I", data, opt + 108, 16)
        dirs = opt + 112
    else:
        struct.pack_into("<H", data, opt, 0x10B)
        struct.pack_into("<I", data, opt + 28, 0x10000000)
        struct.pack_into("<I", data, opt + 92, 16)
        dirs = opt + 96
    sec = bytearray(0x1000)
    rva = 0x1000
    names_at = 0x400
    name_rvas = []
    for name in list(imports) + list(delayed):
        name_rvas.append(rva + names_at)
        raw = name.encode("ascii") + b"\0"
        sec[names_at:names_at + len(raw)] = raw
        names_at += len(raw)
    at = 0
    for i, _ in enumerate(imports):
        struct.pack_into("<IIIII", sec, at, 0, 0, 0, name_rvas[i], 0)
        at += 20
    if imports:
        struct.pack_into("<II", data, dirs + 8 * 1, rva, 20 * (len(imports) + 1))
    at = 0x200
    for j, _ in enumerate(delayed):
        struct.pack_into("<IIIIIIII", sec, at + 32 * j, 1, name_rvas[len(imports) + j], 0, 0, 0, 0,
                         0, 0)
    if delayed:
        struct.pack_into("<II", data, dirs + 8 * 13, rva + 0x200, 32 * (len(delayed) + 1))
    struct.pack_into("<8sIIII", data, opt + opt_size, b".idata\0\0", 0x1000, rva, 0x1000, 0x400)
    return bytes(data) + bytes(sec) + extra


def sha(data):
    return hashlib.sha256(data).hexdigest()


def make_zip(path, members):
    with zipfile.ZipFile(str(path), "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return Path(path).read_bytes()


class Response:
    """A stand-in for urllib's response."""

    def __init__(self, data, length=True):
        self._f = io.BytesIO(data)
        self.headers = {"Content-Length": str(len(data))} if length else {}
        self.closed = False

    def read(self, n=-1):
        return self._f.read(n)

    def close(self):
        self.closed = True


class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scffb-sdk-"))
        self.sdk = self.tmp / "sdk"
        self.sdk.mkdir()
        self.manifest_path = self.tmp / "sdk_manifest.json"

    def tearDown(self):
        shutil.rmtree(str(self.tmp), ignore_errors=True)

    def put(self, name, data):
        (self.sdk / name).write_bytes(data)
        return {"name": name, "size": len(data), "sha256": sha(data)}

    def manifest(self, *entries):
        return {"schema": 1, "sdk": "1.0.0.6", "source": "https://example.invalid/sdk.zip",
                "zip": {"size": 1, "sha256": "0" * 64}, "files": list(entries)}


class Manifest(Temp):
    def test_round_trip(self):
        m = self.manifest(self.put("MOZA_SDK.dll", b"dll"))
        sdkfile.write_manifest(m, self.manifest_path)
        self.assertEqual(sdkfile.read_manifest(self.manifest_path), m)

    def test_missing_manifest(self):
        with self.assertRaises(sdkfile.Missing):
            sdkfile.read_manifest(self.tmp / "none.json")

    def test_shape_refused(self):
        good = self.put("MOZA_SDK.dll", b"dll")
        bad = [
            dict(self.manifest(good), schema=2),
            self.manifest(),
            self.manifest(dict(good, name="..\\MOZA_SDK.dll")),
            self.manifest(dict(good, name="sub/MOZA_SDK.dll")),
            self.manifest(dict(good, sha256="XYZ")),
            self.manifest(dict(good, size=-1)),
            self.manifest(dict(good, name="other.dll")),           # MOZA_SDK.dll must come first
            self.manifest(good, dict(good)),                       # a name twice
        ]
        for obj in bad:
            with self.assertRaises(sdkfile.SdkError):
                sdkfile._check_manifest(obj)


class Held(Temp):
    def test_verify_passes_on_matching_files(self):
        a = self.put("MOZA_SDK.dll", b"main dll")
        b = self.put("dep.dll", b"dependency")
        rows = sdkfile.verify(self.manifest(a, b), self.sdk)
        self.assertEqual([r[0] for r in rows], ["MOZA_SDK.dll", "dep.dll"])

    def test_R14_one_byte_changed_is_a_mismatch(self):
        entry = self.put("MOZA_SDK.dll", b"main dll")
        (self.sdk / "MOZA_SDK.dll").write_bytes(b"main dlL")      # same size, one byte changed
        with self.assertRaises(sdkfile.Mismatch):
            sdkfile.verify(self.manifest(entry), self.sdk)

    def test_R14_a_changed_dependency_is_a_mismatch(self):
        a = self.put("MOZA_SDK.dll", b"main dll")
        b = self.put("dep.dll", b"dependency")
        (self.sdk / "dep.dll").write_bytes(b"dependencY")
        with self.assertRaises(sdkfile.Mismatch):
            sdkfile.verify(self.manifest(a, b), self.sdk)

    def test_missing_file(self):
        entry = self.put("MOZA_SDK.dll", b"main dll")
        os.unlink(str(self.sdk / "MOZA_SDK.dll"))
        with self.assertRaises(sdkfile.Missing):
            sdkfile.verify(self.manifest(entry), self.sdk)

    def test_R15_relative_folder_refused(self):
        entry = self.put("MOZA_SDK.dll", b"main dll")
        with self.assertRaises(sdkfile.Refused):
            with sdkfile.held(self.manifest(entry), "ffb/sdk"):
                pass

    @unittest.skipUnless(WINDOWS, "share modes are Windows'")
    def test_R14_held_file_cannot_be_written_replaced_or_renamed(self):
        entry = self.put("MOZA_SDK.dll", b"main dll")
        target = self.sdk / "MOZA_SDK.dll"
        other = self.tmp / "other.dll"
        other.write_bytes(b"evil dll")
        with sdkfile.held(self.manifest(entry), self.sdk) as paths:
            self.assertEqual(paths, [target])
            with self.assertRaises(PermissionError):
                open(str(target), "r+b").close()
            with self.assertRaises(PermissionError):
                os.replace(str(other), str(target))
            with self.assertRaises(PermissionError):
                os.rename(str(target), str(self.tmp / "moved.dll"))
            with open(str(target), "rb") as f:                   # reading is still shared
                self.assertEqual(f.read(), b"main dll")
        open(str(target), "r+b").close()                         # released after the with
        self.assertEqual(target.read_bytes(), b"main dll")


class PeReader(unittest.TestCase):
    def test_machine_and_imports(self):
        machine, names = sdkfile.pe_info(make_pe(imports=("KERNEL32.dll", "dep.dll"),
                                                 delayed=("late.dll",)))
        self.assertEqual(machine, 0x8664)
        self.assertEqual(names, ["KERNEL32.dll", "dep.dll", "late.dll"])

    def test_x86(self):
        machine, names = sdkfile.pe_info(make_pe(machine=0x14C, imports=("a.dll",)))
        self.assertEqual((machine, names), (0x14C, ["a.dll"]))

    def test_not_a_pe(self):
        for data in (b"", b"hello", b"MZ" + b"\0" * 100):
            with self.assertRaises(sdkfile.SdkError):
                sdkfile.pe_info(data)


class Unpack(Temp):
    def test_ordinary_zip(self):
        z = self.tmp / "a.zip"
        make_zip(z, {"top/bin/x.dll": b"x", "top/readme.md": b"r"})
        files = sdkfile.unpack(z, self.tmp / "out")
        self.assertEqual(sorted(p.name for p in files), ["readme.md", "x.dll"])

    def test_member_leaving_the_folder_refused_before_anything_is_written(self):
        for evil in ("../evil.txt", "a/../../evil.txt", "/abs.txt", "C:/evil.txt", "a\\..\\..\\e.txt"):
            z = self.tmp / "evil.zip"
            make_zip(z, {"ok.txt": b"ok", evil: b"evil"})
            out = self.tmp / "out"
            with self.assertRaises(sdkfile.Refused, msg=evil):
                sdkfile.unpack(z, out)
            self.assertFalse((out / "ok.txt").exists(), evil)
            self.assertFalse((self.tmp / "evil.txt").exists(), evil)

    def test_size_limit(self):
        z = self.tmp / "big.zip"
        make_zip(z, {"a.bin": b"\0" * 1000})
        with self.assertRaises(sdkfile.Refused):
            sdkfile.unpack(z, self.tmp / "out", max_bytes=999)


class Download(Temp):
    def test_not_https_refused(self):
        with self.assertRaises(sdkfile.Refused):
            sdkfile.download("http://example.invalid/x.zip", self.tmp / "x", opener=lambda u: None)

    def test_size_limit_by_header_and_by_stream(self):
        for length in (True, False):
            opener = lambda url, length=length: Response(b"x" * 100, length=length)  # noqa: E731
            with self.assertRaises(sdkfile.Refused):
                sdkfile.download("https://example.invalid/x.zip", self.tmp / "x", opener=opener,
                                 limit=99)

    def test_download_hashes(self):
        size, digest = sdkfile.download("https://example.invalid/x.zip", self.tmp / "x",
                                        opener=lambda url: Response(b"payload"))
        self.assertEqual((size, digest), (7, sha(b"payload")))
        self.assertEqual((self.tmp / "x").read_bytes(), b"payload")

    def test_redirect_to_http_refused(self):
        handler = sdkfile._HttpsOnlyRedirect()
        with self.assertRaises(sdkfile.Refused):
            handler.redirect_request(None, None, 302, "Found", {}, "http://example.invalid/x")

    def test_R19_fence_refuses_the_network_and_the_real_folder(self):
        with self.assertRaises(sdkfile.Fenced):
            sdkfile.download("https://example.invalid/x.zip", self.tmp / "x")
        with self.assertRaises(sdkfile.Fenced):
            sdkfile.fetch(manifest_path=self.manifest_path, sdk_dir=self.sdk,
                          work_root=self.tmp / "work")
        with self.assertRaises(sdkfile.Fenced):
            sdkfile.fetch(manifest_path=self.manifest_path, sdk_dir=self.sdk,
                          opener=lambda url: Response(b""))


class Fetch(Temp):
    """The fetch against a local stand-in of MOZA's zip (R36)."""

    def build(self, main_extra=b"", debug_extra=b"debug"):
        self.main = make_pe(imports=("KERNEL32.dll", "dep.dll"), extra=b"main" + main_extra)
        self.dep = make_pe(imports=("MSVCP140.dll",), extra=b"dep")
        members = {
            "SDK/README.md": b"readme",
            "SDK/LICENSE.txt": b"the terms",
            "SDK/profile.xml": b"<ActionMaps/>",
            "SDK/x64-debug/bin/MOZA_SDK.dll": make_pe(extra=debug_extra),
            "SDK/x64-release/bin/MOZA_SDK.dll": self.main,
            "SDK/x64-release/bin/dep.dll": self.dep,
            "SDK/x64-release/tools/ApiDebugTool.exe": make_pe(extra=b"tool"),
            "SDK/x64-release/tools/MOZA_SDK.dll": self.main,
            "SDK/x86-release/bin/MOZA_SDK.dll": make_pe(machine=0x14C, extra=b"x86"),
        }
        self.zip_bytes = make_zip(self.tmp / "stand-in.zip", members)
        return lambda url: Response(self.zip_bytes)

    def fetch(self, opener, outside=None, **kw):
        return sdkfile.fetch(url="https://example.invalid/sdk.zip",
                             manifest_path=self.manifest_path, sdk_dir=self.sdk,
                             work_root=self.tmp / "work", opener=opener,
                             outside_sha256=outside or sha(self.main), **kw)

    def test_R36_first_fetch_pins_and_copies_only_the_dlls_and_terms(self):
        result = self.fetch(self.build())
        self.assertTrue(result["pinned_now"])
        self.assertEqual(sorted(p.name for p in self.sdk.iterdir()),
                         ["LICENSE.txt", "MOZA_SDK.dll", "dep.dll"])
        self.assertEqual((self.sdk / "MOZA_SDK.dll").read_bytes(), self.main)
        m = sdkfile.read_manifest(self.manifest_path)
        self.assertEqual([e["name"] for e in m["files"]], ["MOZA_SDK.dll", "dep.dll"])
        self.assertEqual(m["zip"], {"size": len(self.zip_bytes), "sha256": sha(self.zip_bytes)})
        self.assertEqual(result["system_imports"], ["KERNEL32.dll", "MSVCP140.dll"])
        self.assertEqual(list((self.tmp / "work").iterdir()), [])     # the download folder removed
        sdkfile.verify(m, self.sdk)

    def test_second_fetch_matches_the_manifest(self):
        opener = self.build()
        self.fetch(opener)
        result = self.fetch(opener)
        self.assertFalse(result["pinned_now"])

    def test_outside_check_fails_pins_and_copies_nothing(self):
        with self.assertRaises(sdkfile.Mismatch):
            self.fetch(self.build(), outside="f" * 64)
        self.assertFalse(self.manifest_path.exists())
        self.assertEqual(list(self.sdk.iterdir()), [])

    def test_a_changed_zip_copies_nothing(self):
        self.fetch(self.build())
        before = {p.name: p.read_bytes() for p in self.sdk.iterdir()}
        with self.assertRaises(sdkfile.Mismatch):
            self.fetch(self.build(main_extra=b"!"))
        self.assertEqual({p.name: p.read_bytes() for p in self.sdk.iterdir()}, before)

    def test_a_changed_dll_inside_the_pinned_zip_size_is_still_caught(self):
        self.fetch(self.build())
        m = sdkfile.read_manifest(self.manifest_path)
        del m["zip"]                                   # only the files' pins left
        sdkfile.write_manifest(m, self.manifest_path)
        with self.assertRaises(sdkfile.Mismatch):
            self.fetch(self.build(main_extra=b"!"))

    def test_two_different_release_copies_refused(self):
        opener = self.build()
        members = {"a/x64-release/bin/MOZA_SDK.dll": make_pe(extra=b"1"),
                   "b/x64-release/bin/MOZA_SDK.dll": make_pe(extra=b"2")}
        data = make_zip(self.tmp / "two.zip", members)
        with self.assertRaises(sdkfile.SdkError):
            self.fetch(lambda url: Response(data))
        self.assertIsNotNone(opener)

    def test_no_x64_dll_refused(self):
        data = make_zip(self.tmp / "x86.zip", {"x86/MOZA_SDK.dll": make_pe(machine=0x14C)})
        with self.assertRaises(sdkfile.SdkError):
            self.fetch(lambda url: Response(data), outside="0" * 64)

    def test_terms_texts_never_an_xml(self):
        names = [Path(n) for n in ("a/LICENSE", "a/EULA.txt", "a/terms.xml", "a/readme.md",
                                   "a/Notice.html", "a/tool.exe")]
        self.assertEqual([p.name for p in sdkfile.terms_texts(names)],
                         ["EULA.txt", "LICENSE", "Notice.html"])


class Dispatcher(Temp):
    def setUp(self):
        super().setUp()
        spec = importlib.util.spec_from_file_location("scffb_entry", str(tl.FFB / "scffb.py"))
        self.entry = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.entry)
        self.saved = sdkfile.MANIFEST, sdkfile.SDK_DIR
        sdkfile.MANIFEST, sdkfile.SDK_DIR = self.manifest_path, self.sdk

    def tearDown(self):
        sdkfile.MANIFEST, sdkfile.SDK_DIR = self.saved
        super().tearDown()

    def run_main(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = self.entry.main(list(argv))
        return code, out.getvalue()

    def test_unbuilt_command_says_so_with_exit_2(self):
        for name in ("bench", "install"):
            if importlib.util.find_spec(self.entry.COMMANDS[name][0]) is not None:
                continue
            code, text = self.run_main(name)
            self.assertEqual(code, 2)
            self.assertIn("not built yet", text)

    def test_command_table_is_complete(self):
        self.assertEqual(set(self.entry.COMMANDS),
                         {"sdk", "probe", "bench", "run", "status", "stop", "set", "replay",
                          "install", "uninstall", "flight", "centering", "buttons"})

    def test_sdk_verify_exit_codes(self):
        entry = self.put("MOZA_SDK.dll", b"main dll")
        sdkfile.write_manifest(self.manifest(entry), self.manifest_path)
        self.assertEqual(self.run_main("sdk", "verify")[0], 0)
        (self.sdk / "MOZA_SDK.dll").write_bytes(b"main dlL")
        self.assertEqual(self.run_main("sdk", "verify")[0], 4)
        os.unlink(str(self.sdk / "MOZA_SDK.dll"))
        self.assertEqual(self.run_main("sdk", "verify")[0], 4)

    def test_manifest_in_the_repo_is_well_formed(self):
        path = tl.FFB / "sdk_manifest.json"
        if not path.exists():
            self.skipTest("no manifest yet")
        m = json.loads(path.read_text(encoding="utf-8"))
        sdkfile._check_manifest(m)
        self.assertEqual(m["files"][0]["sha256"], sdkfile.OUTSIDE_SHA256)
        self.assertEqual(m["source"], sdkfile.SOURCE_URL)


if __name__ == "__main__":
    unittest.main()
