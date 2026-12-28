"""Tests for tools/scsdk.py (plan T1000, stage S1).

    python tools/test_scsdk.py     (or: python -m unittest discover -s tools -p "test_scsdk.py")

The checks of the real `scsdk/` folder read it and write nothing. Every other test works on a copy
of the invented files in `tools/scsdk_fixture/` (`scsdk/` is a pinned folder, `release/` a newer
release laid out as CIG's repo; the ZIPs are built from it in a temporary folder) and changes only
that copy. No test opens a socket: while this module's tests run (setUpModule to tearDownModule,
never at import: other modules' tests share the process under `discover`), `SCSDK_TEST` is set, so
the tool's real HTTPS opener and its `git ls-remote` refuse, and `socket.socket` itself is replaced
by a guard that fails the test.
Set SCSDK_TOOL to test another copy of the script (a mutation run).
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TOOL = Path(os.environ.get("SCSDK_TOOL") or HERE / "scsdk.py").resolve()
FIXTURE = HERE / "scsdk_fixture"
REAL = ROOT / "scsdk"
OLD_COMMIT = "0123456789abcdef0123456789abcdef01234567"
NEW_COMMIT = "89abcdef0123456789abcdef0123456789abcdef"
TYPES = "proto/sc/game/telemetry/v1/types.proto"
CARGO_TOML = """[package]
name = "scbridge"
version = "0.1.0"
edition = "2021"

[dependencies]
sc-telemetry-client = {{ git = "https://github.com/cig-oss/starcitizen-sdk", rev = "{rev}" }}
serde_json = "1"

[dependencies.sc-field-catalog]
git = "https://github.com/cig-oss/starcitizen-sdk.git"
rev = "{rev2}"

[dev-dependencies]
sc-telemetry-mock = {{ git = "https://github.com/cig-oss/starcitizen-sdk", rev = "{rev}" }}
"""
CARGO_LOCK = """version = 4

[[package]]
name = "sc-telemetry-client"
version = "0.2.0"
source = "git+https://github.com/cig-oss/starcitizen-sdk?rev={rev}#{rev}"

[[package]]
name = "serde_json"
version = "1.0.0"
source = "registry+https://github.com/rust-lang/crates.io-index"
"""

_spec = importlib.util.spec_from_file_location("scsdk_under_test", TOOL)
sd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sd)


class _NoSocket(socket.socket):
    def __init__(self, *a, **k):
        raise AssertionError("a test opened a socket")


def _no_connection(*a, **k):
    raise AssertionError("a test opened a socket")


_SAVED = {}


def setUpModule():
    """The socket guard and the fence flag, for this module's tests only: under `unittest discover`
    every tools test runs in one process, and SC Guide's app tests need real sockets (seen on
    Dec 18, when a guard installed at import broke them and left their browsers running)."""
    _SAVED.update(socket=socket.socket, create_connection=socket.create_connection,
                  flag=os.environ.get("SCSDK_TEST"))
    socket.socket, socket.create_connection = _NoSocket, _no_connection
    os.environ["SCSDK_TEST"] = "1"


def tearDownModule():
    socket.socket, socket.create_connection = _SAVED["socket"], _SAVED["create_connection"]
    if _SAVED["flag"] is None:
        os.environ.pop("SCSDK_TEST", None)
    else:
        os.environ["SCSDK_TEST"] = _SAVED["flag"]


def run(fn, *args, **kwargs):
    """(exit code, printed lines) of a cmd_* function."""
    lines = []
    code = fn(*args, out=lines.append, **kwargs)
    return code, lines


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def make_zip(path, files, top="starcitizen-sdk-sc-0.0.2/", extra=()):
    """A release ZIP of `files` {repo path: bytes} under `top`, plus `extra` [(member name, bytes)]."""
    with zipfile.ZipFile(path, "w") as z:
        if top:
            z.writestr(top, b"")
        for name, data in files.items():
            z.writestr(top + name, data)
        for name, data in extra:
            z.writestr(name, data)
    return path


class FixtureCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test_scsdk-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.dir = self.tmp / "scsdk"
        shutil.copytree(FIXTURE / "scsdk", self.dir)
        self.release = {p.relative_to(FIXTURE / "release").as_posix(): p.read_bytes()
                        for p in (FIXTURE / "release").rglob("*") if p.is_file()}

    def manifest(self):
        return json.loads((self.dir / sd.MANIFEST_NAME).read_text(encoding="utf-8"))

    def write_manifest(self, m):
        (self.dir / sd.MANIFEST_NAME).write_bytes(sd.render_manifest(m))

    def bridge(self, rev=OLD_COMMIT, rev2=None, lock_rev=OLD_COMMIT, lock=True, text=None):
        b = self.dir / "bridge"
        b.mkdir(exist_ok=True)
        (b / "Cargo.toml").write_text(text or CARGO_TOML.format(rev=rev, rev2=rev2 or rev), encoding="utf-8")
        if lock:
            (b / "Cargo.lock").write_text(CARGO_LOCK.format(rev=lock_rev), encoding="utf-8")

    def built(self, commit=OLD_COMMIT, exe=b"invented bridge program", sha=None):
        b = self.dir / "bin"
        b.mkdir(exist_ok=True)
        (b / "scbridge.exe").write_bytes(exe)
        (b / "build.json").write_text(json.dumps({"sdk_commit": commit, "sha256": sha or sd.sha256(exe)}),
                                      encoding="utf-8")

    def release_zip(self, name="starcitizen-sdk-sc-0.0.2.zip", **kw):
        return make_zip(self.tmp / name, self.release, **kw)

    def sums_for(self, zip_path, name=None, digest=None):
        p = self.tmp / "SHA256SUMS"
        p.write_text("%s  %s\n" % (digest or sd.file_sha256(zip_path), name or zip_path.name), encoding="utf-8")
        return p

    def update(self, zip_path, sums, **kw):
        kw.setdefault("commit", NEW_COMMIT)
        return run(sd.cmd_update, self.dir, kw.pop("tag", "sc-0.0.2"), zip_path, sums, **kw)


# -- the real folder -----------------------------------------------------------------------------

class RealFolder(unittest.TestCase):
    def test_check_passes_on_the_real_folder(self):
        code, lines = run(sd.cmd_check, REAL)
        self.assertEqual(code, 0, lines)
        self.assertEqual(len(lines), 1)
        self.assertRegex(lines[0], r"^scsdk: sc-\d+\.\d+\.\d+ \([0-9a-f]{12}\), 5 files, bridge: (not )?built$")

    def test_main_check_exits_0(self):
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(sd.main(["check"]), 0)
        self.assertTrue(buf.getvalue().startswith("scsdk: sc-"))

    def test_manifest_is_in_the_form_update_writes(self):
        data = (REAL / sd.MANIFEST_NAME).read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(sd.render_manifest(sd.parse_manifest(data)), data)

    def test_only_the_five_files_of_cigs_are_listed(self):
        m = sd.load_manifest(REAL)
        self.assertEqual(sorted(m["files"]), sorted([
            "LICENSE-CIG.txt", "NOTICE-CIG.txt", "fields.toml",
            "proto/sc/game/telemetry/v1/api.proto", TYPES]))
        self.assertTrue(sd.same_repo(m["sdk"]["repo"]))

    def test_copies_are_lf_and_git_keeps_their_bytes(self):
        m = sd.load_manifest(REAL)
        for name in m["files"]:
            self.assertNotIn(b"\r", (REAL / name).read_bytes(), name)
        try:
            done = subprocess.run(["git", "check-attr", "text", "--"] + list(m["files"]), cwd=REAL,
                                  capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            self.skipTest("git does not run here")
        if done.returncode != 0 or not done.stdout:
            self.skipTest("git gives no answer here (an export)")
        for line in done.stdout.decode("utf-8").splitlines():
            self.assertTrue(line.endswith(": text: unset"), line)

    def test_real_protos_and_catalog_parse(self):
        m = sd.load_manifest(REAL)
        texts = {n: (REAL / n).read_text(encoding="utf-8") for n in m["files"] if n.endswith(".proto")}
        schema = sd.parse_protos(texts)
        fields = sum(len(f) for f in schema["messages"].values())
        values = sum(len(v) for v in schema["enums"].values())
        ids = sd.field_ids((REAL / "fields.toml").read_bytes())
        self.assertGreater(fields, 0)
        self.assertIn("sc.game.telemetry.v1.TelemetryStreamResponse", schema["messages"])
        if m["sdk"]["tag"] == "sc-5.0.4":           # the count T1000 made of the published protos
            self.assertEqual((fields, values, len(ids)), (202, 74, 138))
        self.assertEqual(sd.proto_diff(schema, schema), [])

    def test_gitignore_keeps_the_build_out(self):
        lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("scsdk/bin/", lines)


# -- check ---------------------------------------------------------------------------------------

class Check(FixtureCase):
    def test_fixture_passes(self):
        self.assertEqual(run(sd.cmd_check, self.dir),
                         (0, ["scsdk: sc-0.0.1 (0123456789ab), 5 files, bridge: not built"]))

    def test_a_changed_byte_in_a_proto(self):
        p = self.dir / TYPES
        data = bytearray(p.read_bytes())
        data[-2] ^= 1
        p.write_bytes(bytes(data))
        code, lines = run(sd.cmd_check, self.dir)
        self.assertEqual(code, 1)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("HASH-DIFF %s: " % TYPES), lines)

    def test_a_missing_file(self):
        (self.dir / "fields.toml").unlink()
        self.assertEqual(run(sd.cmd_check, self.dir), (1, ["MISSING fields.toml"]))

    def test_one_line_per_fault(self):
        (self.dir / "fields.toml").unlink()
        (self.dir / "NOTICE-CIG.txt").write_bytes(b"changed\n")
        code, lines = run(sd.cmd_check, self.dir)
        self.assertEqual(code, 1)
        self.assertEqual(sorted(line.split()[0] for line in lines), ["HASH-DIFF", "MISSING"])

    def test_a_bad_manifest(self):
        m = self.manifest()
        m["sdk"]["commit"] = "6142464"
        self.write_manifest(m)
        code, lines = run(sd.cmd_check, self.dir)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["MANIFEST sdk_manifest.json sdk.commit is not a full commit id (40 hex digits)"])
        for bad in (b"{", b'{"sdk": {}, "files": {}}', b'{"sdk": 1, "sdk": 2, "files": {}}'):
            (self.dir / sd.MANIFEST_NAME).write_bytes(bad)
            code, lines = run(sd.cmd_check, self.dir)
            self.assertEqual(code, 1)
            self.assertTrue(lines[0].startswith("MANIFEST "), lines)

    def test_a_manifest_file_name_that_leaves_the_folder(self):
        m = self.manifest()
        m["files"]["../outside.txt"] = m["files"].pop("fields.toml")
        self.write_manifest(m)
        code, lines = run(sd.cmd_check, self.dir)
        self.assertEqual(code, 1)
        self.assertIn("not a plain relative path", lines[0])

    def test_bridge_pinned_at_the_commit_passes(self):
        self.bridge()
        self.assertEqual(run(sd.cmd_check, self.dir)[0], 0)

    def test_a_rev_that_differs(self):
        self.bridge(rev2=NEW_COMMIT)
        code, lines = run(sd.cmd_check, self.dir)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["REV-DIFF bridge/Cargo.toml dependencies sc-field-catalog: rev 89abcdef0123, "
                                 "the manifest's commit is 0123456789ab"])

    def test_a_dependency_pinned_by_tag(self):
        self.bridge(text=CARGO_TOML.format(rev=OLD_COMMIT, rev2=OLD_COMMIT).replace(
            'rev = "%s" }\nserde' % OLD_COMMIT, 'tag = "sc-0.0.1" }\nserde'))
        code, lines = run(sd.cmd_check, self.dir)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["NO-REV bridge/Cargo.toml dependencies sc-telemetry-client: pinned by tag, not by rev"])

    def test_a_missing_lock(self):
        self.bridge(lock=False)
        code, lines = run(sd.cmd_check, self.dir)
        self.assertEqual(code, 1)
        self.assertTrue(lines[0].startswith("NO-LOCK bridge/Cargo.lock is missing"), lines)

    def test_a_lock_of_another_commit(self):
        self.bridge(lock_rev=NEW_COMMIT)
        code, lines = run(sd.cmd_check, self.dir)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["LOCK-REV bridge/Cargo.lock sc-telemetry-client: locked at 89abcdef0123, "
                                 "the manifest's commit is 0123456789ab"])

    def test_a_bridge_without_cigs_crates(self):
        self.bridge(text='[package]\nname = "x"\nversion = "0.1.0"\n\n[dependencies]\n'
                         'sc-telemetry-client = { git = "https://example.invalid/fork", rev = "%s" }\n' % OLD_COMMIT)
        code, lines = run(sd.cmd_check, self.dir)
        self.assertEqual(code, 1)
        self.assertTrue(lines[0].startswith("NO-SDK-DEP "), lines)

    def test_a_build_of_another_commit(self):
        self.built(commit=NEW_COMMIT)
        code, lines = run(sd.cmd_check, self.dir)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["BUILD-COMMIT bin/build.json was built from 89abcdef0123, "
                                 "the manifest's commit is 0123456789ab"])

    def test_a_good_build_is_built(self):
        self.bridge()
        self.built()
        self.assertEqual(run(sd.cmd_check, self.dir),
                         (0, ["scsdk: sc-0.0.1 (0123456789ab), 5 files, bridge: built"]))

    def test_a_bridge_program_that_is_not_the_one_built(self):
        self.built(sha=sd.sha256(b"another program"))
        code, lines = run(sd.cmd_check, self.dir)
        self.assertEqual(code, 1)
        self.assertTrue(lines[0].startswith("BUILD-HASH bin/scbridge.exe: "), lines)
        (self.dir / "bin" / "scbridge.exe").unlink()
        self.assertEqual(run(sd.cmd_check, self.dir), (1, ["BUILD-MISSING bin/scbridge.exe is missing"]))


# -- the protos and the catalog ------------------------------------------------------------------

class Diff(unittest.TestCase):
    def schema(self, root):
        base = root / "proto/sc/game/telemetry/v1" if root.name == "scsdk" else \
            root / "crates/sc-telemetry-proto/proto/sc/game/telemetry/v1"
        return sd.parse_protos({p.name: p.read_text(encoding="utf-8") for p in base.glob("*.proto")})

    def test_the_invented_protos_differ_in_three_ways(self):
        old, new = self.schema(FIXTURE / "scsdk"), self.schema(FIXTURE / "release")
        self.assertEqual(sd.proto_diff(old, new), [
            "~ field test.fixture.v1.Vehicle 2 float fuel -> 2 double fuel",
            "+ field test.fixture.v1.Vehicle 9 optional float altitude",
            "- enum value test.fixture.v1.Mode MODE_B = 2",
        ])

    def test_the_reader_reads_every_construct(self):
        old = self.schema(FIXTURE / "scsdk")
        v = old["messages"]["test.fixture.v1.Vehicle"]
        self.assertEqual(v[1], ("speed", "double", "optional"))
        self.assertEqual(v[3], ("names", "string", "repeated"))
        self.assertEqual(v[5], ("counts", "map<string, int32>", ""))
        self.assertEqual(v[6], ("station", "string", "oneof where"))
        self.assertNotIn(4, v)                                     # reserved, not a field
        self.assertEqual(old["messages"]["test.fixture.v1.Header"][2], ("time", "double", "optional"))
        self.assertIn("test.fixture.v1.Vehicle.Inner", old["messages"])
        self.assertEqual(old["enums"]["test.fixture.v1.Vehicle.Gear"]["GEAR_DOWN"], 2)
        r = old["messages"]["test.fixture.v1.StreamResponse"]
        self.assertEqual(r, {1: ("header", "Header", ""), 2: ("vehicle", "Vehicle", "")})

    def test_messages_and_enums_added_and_removed(self):
        a = sd.parse_protos({"a.proto": "syntax = \"proto3\";\nmessage Gone { int32 x = 1; }\nenum E { E_A = 0; }"})
        b = sd.parse_protos({"a.proto": "syntax = \"proto3\";\nmessage New { int32 y = 1; }\n"
                                        "enum E { E_A = 1; }\nenum F { F_A = 0; }"})
        self.assertEqual(sd.proto_diff(a, b), [
            "- message Gone", "+ message New (1 fields)", "+ field New 1 int32 y",
            "~ enum value E E_A = 0 -> 1", "+ enum F (1 values)", "+ enum value F F_A = 0"])

    def test_a_proto_that_does_not_parse(self):
        for bad in ("message A { int32 x = ; }", "message A { int32 x = 1; int32 y = 1; }", "message A {",
                    "garbage;"):
            with self.assertRaises(sd.ProtoError, msg=bad):
                sd.parse_protos({"bad.proto": bad})

    def test_fields_toml_ids(self):
        old = (FIXTURE / "scsdk" / "fields.toml").read_bytes()
        new = (FIXTURE / "release" / "crates/sc-field-catalog/fields.toml").read_bytes()
        self.assertEqual(sd.fields_diff(old, new), (["+ id fx_alt", "- id fx_gear", "~ id fx_speed"], 3, 3))
        with self.assertRaises(sd.ProtoError):
            sd.field_ids(b'[[field]]\nid = "a"\n[[field]]\nid = "a"\n')


# -- update --------------------------------------------------------------------------------------

class Update(FixtureCase):
    def test_a_good_release(self):
        z = self.release_zip()
        code, lines = self.update(z, self.sums_for(z))
        self.assertEqual(code, 0, lines)
        text = "\n".join(lines)
        for want in ("+ field test.fixture.v1.Vehicle 9 optional float altitude",
                     "- enum value test.fixture.v1.Mode MODE_B = 2", "+ id fx_alt", "- id fx_gear",
                     "NOTICE-CIG.txt: changed", "SDK_VERSION.md: Test Game 0.0.2"):
            self.assertIn(want, text)
        m = self.manifest()
        self.assertEqual({k: m["sdk"][k] for k in ("tag", "commit", "zip", "zip_sha256", "game", "schema", "crates")},
                         {"tag": "sc-0.0.2", "commit": NEW_COMMIT, "zip": "starcitizen-sdk-sc-0.0.2.zip",
                          "zip_sha256": sd.file_sha256(z), "game": "Test Game 0.0.2",
                          "schema": "test.fixture.v1", "crates": "0.0.2"})
        old_m = json.loads((FIXTURE / "scsdk" / sd.MANIFEST_NAME).read_text(encoding="utf-8"))
        self.assertEqual(m["stardeck"], old_m["stardeck"])
        for name, entry in m["files"].items():
            self.assertEqual((self.dir / name).read_bytes(), self.release[entry["from"]], name)
        self.assertEqual(run(sd.cmd_check, self.dir),
                         (0, ["scsdk: sc-0.0.2 (89abcdef0123), 5 files, bridge: not built"]))
        self.assertFalse(any(p.name.endswith(".tmp") for p in self.dir.rglob("*")))

    def test_a_wrong_sum_is_refused_and_nothing_written(self):
        z = self.release_zip()
        before = snapshot(self.dir)
        with self.assertRaisesRegex(sd.Refusal, "SHA256SUMS says"):
            self.update(z, self.sums_for(z, digest="1" * 64))
        self.assertEqual(snapshot(self.dir), before)

    def test_a_sum_for_another_name_is_refused(self):
        z = self.release_zip()
        with self.assertRaisesRegex(sd.Refusal, "gives no SHA-256 for starcitizen-sdk-sc-0.0.2.zip"):
            self.update(z, self.sums_for(z, name="other.zip"))

    def test_a_member_named_dotdot_is_refused(self):
        before = snapshot(self.dir)
        for bad in ("../x", "starcitizen-sdk-sc-0.0.2/../../x", "/x", "C:/x", "a\\..\\x"):
            z = self.release_zip(extra=[(bad, b"x")])
            with self.assertRaisesRegex(sd.Refusal, "unsafe", msg=bad):
                self.update(z, self.sums_for(z))
            self.assertEqual(snapshot(self.dir), before, bad)
        self.assertFalse((self.tmp / "x").exists())

    def test_a_release_without_a_listed_file(self):
        del self.release["crates/sc-field-catalog/fields.toml"]
        z = self.release_zip()
        before = snapshot(self.dir)
        with self.assertRaisesRegex(sd.Refusal, "holds no file crates/sc-field-catalog/fields.toml"):
            self.update(z, self.sums_for(z))
        self.assertEqual(snapshot(self.dir), before)

    def test_a_zip_without_a_top_folder_is_read_too(self):
        z = self.release_zip(top="")
        self.assertEqual(self.update(z, self.sums_for(z))[0], 0)

    def test_dry_run_writes_nothing(self):
        z = self.release_zip()
        before = snapshot(self.dir)
        code, lines = self.update(z, self.sums_for(z), dry_run=True)
        self.assertEqual(code, 0)
        self.assertIn("dry run: nothing written (3 files would change)", lines)
        self.assertEqual(snapshot(self.dir), before)

    def test_the_bridge_revs_move_with_the_pin(self):
        self.bridge()
        z = self.release_zip()
        self.assertEqual(self.update(z, self.sums_for(z))[0], 0)
        text = (self.dir / "bridge" / "Cargo.toml").read_text(encoding="utf-8")
        self.assertEqual(text, CARGO_TOML.format(rev=NEW_COMMIT, rev2=NEW_COMMIT))
        code, lines = run(sd.cmd_check, self.dir)          # the lock is stale until cargo updates it
        self.assertEqual(code, 1)
        self.assertTrue(all(line.startswith("LOCK-REV ") for line in lines), lines)

    def test_a_bridge_not_at_the_pin_is_refused(self):
        self.bridge(rev2=NEW_COMMIT)
        z = self.release_zip()
        before = snapshot(self.dir)
        with self.assertRaisesRegex(sd.Refusal, "sc-field-catalog not at the manifest's commit"):
            self.update(z, self.sums_for(z))
        self.assertEqual(snapshot(self.dir), before)

    def test_the_commit_is_asked_of_git_when_not_given(self):
        z = self.release_zip()
        asked = []
        code, _lines = self.update(z, self.sums_for(z), commit=None,
                                   ls_remote=lambda repo, tag: asked.append((repo, tag)) or NEW_COMMIT)
        self.assertEqual(code, 0)
        self.assertEqual(asked, [(sd.SDK_REPO, "sc-0.0.2")])
        self.assertEqual(self.manifest()["sdk"]["commit"], NEW_COMMIT)

    def test_a_download_lands_in_a_new_folder(self):
        z = self.release_zip()
        sums = self.sums_for(z).read_bytes()
        got = []

        def get(url, limit):
            got.append(url)
            return z.read_bytes() if url.endswith(".zip") else sums
        scratch = self.tmp / "scratch"
        scratch.mkdir()
        code, lines = run(sd.cmd_update, self.dir, "sc-0.0.2", commit=NEW_COMMIT, get=get, scratch_root=scratch)
        self.assertEqual(code, 0, lines)
        self.assertEqual(got, [sd.SDK_REPO + "/releases/download/sc-0.0.2/starcitizen-sdk-sc-0.0.2.zip",
                               sd.SDK_REPO + "/releases/download/sc-0.0.2/SHA256SUMS"])
        (work,) = scratch.iterdir()
        self.assertEqual(sorted(p.name for p in work.iterdir()), ["SHA256SUMS", "starcitizen-sdk-sc-0.0.2.zip"])

    def test_bad_arguments(self):
        z = self.release_zip()
        for kw, word in (({"tag": "5.0.4"}, "not of the form"), ({"commit": "abc"}, "--commit")):
            with self.assertRaisesRegex(sd.Refusal, word):
                self.update(z, self.sums_for(z), **kw)
        with self.assertRaisesRegex(sd.Refusal, "go together"):
            run(sd.cmd_update, self.dir, "sc-0.0.2", z, None)

    def test_main_prints_a_refusal(self):
        z = self.release_zip()
        s = self.sums_for(z, digest="2" * 64)
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            code = sd.main(["update", "--dir", str(self.dir), "--tag", "sc-0.0.2", "--zip", str(z),
                            "--sums", str(s), "--commit", NEW_COMMIT])
        self.assertEqual(code, 1)
        self.assertTrue(buf.getvalue().startswith("REFUSED: the ZIP's SHA-256 is "), buf.getvalue())
        self.assertTrue(buf.getvalue().rstrip().endswith("Nothing was written."))


# -- status, build, the fence --------------------------------------------------------------------

class Status(FixtureCase):
    RELEASES = [{"tag_name": "sc-0.0.3", "published_at": "2026-12-19T00:00:00Z", "prerelease": True},
                {"tag_name": "sc-0.0.2", "published_at": "2026-12-18T00:00:00Z"},
                {"tag_name": "sc-0.0.1", "published_at": "2026-12-17T00:00:00Z"},
                {"tag_name": "v9.9.9"}, {"tag_name": "sc-0.0.9", "draft": True}]

    def test_the_pin(self):
        code, lines = run(sd.cmd_status, self.dir)
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("pin: sc-0.0.1, commit %s" % OLD_COMMIT), lines)
        self.assertEqual(len(lines), 4)

    def test_online_lists_the_newer_tags(self):
        urls = []

        def get(url, limit):
            urls.append(url)
            return json.dumps(self.RELEASES).encode()
        code, lines = run(sd.cmd_status, self.dir, online=True, get=get)
        self.assertEqual(code, 0)
        self.assertEqual(urls, [sd.RELEASES_API + "?per_page=100"])
        self.assertEqual(lines[4:], ["online: 2 releases newer than sc-0.0.1:",
                                     "  sc-0.0.2  published 2026-12-18T00:00:00Z",
                                     "  sc-0.0.3  published 2026-12-19T00:00:00Z, a prerelease",
                                     "Next: python tools/scsdk.py update --tag sc-0.0.3 --dry-run"])

    def test_online_nothing_newer(self):
        code, lines = run(sd.cmd_status, self.dir, online=True,
                          get=lambda url, limit: json.dumps(self.RELEASES[2:3]).encode())
        self.assertEqual(lines[-1], "online: no release newer than sc-0.0.1 (1 listed)")


class Build(FixtureCase):
    def test_refused_while_the_game_runs(self):
        code, lines = run(sd.cmd_build, self.dir, processes=lambda: ["explorer.exe", "starcitizen.exe"],
                          which=lambda name: "/bin/cargo")
        self.assertEqual(code, 3)
        self.assertIn("StarCitizen.exe runs", lines[0])

    def test_refused_when_the_process_list_is_not_read(self):
        def broken():
            raise OSError("no list")
        self.assertEqual(run(sd.cmd_build, self.dir, processes=broken, which=lambda n: None)[0], 3)

    def test_no_cargo(self):
        code, lines = run(sd.cmd_build, self.dir, processes=lambda: [], which=lambda name: None,
                          cargo_home=self.tmp / "no-cargo-home")
        self.assertEqual((code, len(lines)), (2, 1))
        self.assertIn("cargo is not installed", lines[0])

    def test_cargo_but_no_build_yet(self):
        code, lines = run(sd.cmd_build, self.dir, processes=lambda: [], which=lambda name: "/bin/cargo")
        self.assertEqual(code, 2)
        self.assertIn("no bridge to build", lines[0])


    # -- the build itself, with a stand-in for cargo -------------------------------------------

    def fake_cargo(self, fail=None, make=True):
        """A stand-in for subprocess.run: records each call; `cargo build` makes the two programs
        in the target folder; the step named by `fail` exits 101."""
        calls = []
        target = self.tmp / "target"

        def runner(args, **kw):
            calls.append((list(args), kw))
            step = args[1] if len(args) > 1 else ""
            if step == "build" and make:
                (target / "release").mkdir(parents=True, exist_ok=True)
                for program in sd.PROGRAMS:
                    (target / "release" / (program + sd.EXE_SUFFIX)).write_bytes(b"invented " + program.encode())
            code = 101 if step == fail else 0
            out = b"rustc 9.9.9 (invented)\n" if step == "--version" else b"invented output\n"
            return subprocess.CompletedProcess(args, code, out, b"")
        return runner, calls, target

    def build(self, runner, target, which=lambda name: "/bin/" + name):
        return run(sd.cmd_build, self.dir, processes=lambda: [], which=which, runner=runner, target=target,
                   cargo_home=self.tmp / "no-cargo-home")

    def test_a_build_runs_cargo_locked_then_writes_build_json_last(self):
        self.bridge()
        runner, calls, target = self.fake_cargo()
        with mock_env(PROTOC=None, CARGO_TARGET_DIR=None):
            code, lines = self.build(runner, target)
        self.assertEqual(code, 0, lines)
        self.assertEqual([c[0][1:] for c in calls[:2]],
                         [["build", "--release", "--locked"], ["test", "--release", "--locked"]])
        for args, kw in calls[:2]:
            self.assertEqual(kw["cwd"], str(self.dir / "bridge"))
            self.assertEqual(kw["env"]["CARGO_TARGET_DIR"], str(target))
            self.assertEqual(kw["env"]["PROTOC"], "/bin/protoc")
        b = json.loads((self.dir / "bin" / "build.json").read_text(encoding="utf-8"))
        self.assertEqual(b["sdk_commit"], OLD_COMMIT)
        self.assertEqual(b["sha256"], sd.sha256(b"invented scbridge"))
        self.assertEqual(b["mock_sha256"], sd.sha256(b"invented scbridge-mock"))
        self.assertEqual(b["rustc"], "rustc 9.9.9 (invented)")
        self.assertIsInstance(b["built_unix_ms"], int)
        self.assertEqual((self.dir / "bin" / "scbridge.exe").read_bytes(), b"invented scbridge")
        self.assertTrue(lines[-1].endswith("bridge: built"), lines)
        self.assertEqual(run(sd.cmd_check, self.dir)[0], 0)

    def test_a_failing_step_writes_nothing(self):
        for step in ("build", "test"):
            with self.subTest(step=step):
                self.bridge()
                runner, calls, target = self.fake_cargo(fail=step)
                code, lines = self.build(runner, target)
                self.assertEqual(code, 1)
                self.assertIn("cargo %s failed (exit 101)" % step, lines[-1])
                self.assertFalse((self.dir / "bin").exists())

    def test_no_program_made_writes_nothing(self):
        self.bridge()
        runner, calls, target = self.fake_cargo(make=False)
        code, lines = self.build(runner, target)
        self.assertEqual(code, 1)
        self.assertIn("cargo made no", lines[-1])
        self.assertFalse((self.dir / "bin").exists())

    def test_an_unpinned_bridge_is_not_built(self):
        self.bridge(rev=NEW_COMMIT)
        runner, calls, target = self.fake_cargo()
        code, lines = self.build(runner, target)
        self.assertEqual(code, 1)
        self.assertTrue(lines[0].startswith("REV-DIFF"), lines)
        self.assertEqual(calls, [])

    def test_a_copy_that_is_not_the_manifests_stops_the_build_before_cargo(self):
        # Review T1008 F4: build.rs compiles scsdk/proto/ into the program, so a changed or missing
        # copy stops the build before cargo runs, and nothing is written.
        files = self.manifest()["files"]
        proto = next(n for n in files if n.endswith(".proto"))
        other = next(n for n in files if n != proto)
        for change in ("changed", "missing"):
            with self.subTest(change=change):
                self.bridge()
                path = self.dir / (proto if change == "changed" else other)
                kept = path.read_bytes()
                if change == "changed":
                    path.write_bytes(kept + b"// an invented comment\n")
                else:
                    path.unlink()
                runner, calls, target = self.fake_cargo()
                code, lines = self.build(runner, target)
                path.write_bytes(kept)
                self.assertEqual(code, 1, lines)
                word = "HASH-DIFF " + proto if change == "changed" else "MISSING " + other
                self.assertTrue(lines[0].startswith(word), lines)
                self.assertIn("nothing built", lines[-1])
                self.assertEqual(calls, [])
                self.assertFalse((self.dir / "bin").exists())

    def test_no_protoc(self):
        self.bridge()
        runner, calls, target = self.fake_cargo()
        with mock_env(PROTOC=None):
            code, lines = self.build(runner, target, which=lambda name: None if name == "protoc" else "/bin/" + name)
        self.assertEqual(code, 2)
        self.assertIn("protoc", lines[0])
        self.assertEqual(calls, [])

    def test_cargo_is_found_in_cargo_home_when_not_on_path(self):
        home = self.tmp / "cargo-home"
        (home / "bin").mkdir(parents=True)
        (home / "bin" / ("cargo" + sd.EXE_SUFFIX)).write_bytes(b"")
        self.assertEqual(sd.find_cargo(lambda name: None, home), str(home / "bin" / ("cargo" + sd.EXE_SUFFIX)))
        self.assertIsNone(sd.find_cargo(lambda name: None, self.tmp / "nothing"))
        self.assertEqual(sd.find_cargo(lambda name: "/on/path/cargo", home), "/on/path/cargo")

    # -- build --progress (plan T1194, stage 5) ---------------------------------------------------

    def test_without_progress_every_line_is_what_it_was(self):
        self.bridge()
        runner, calls, target = self.fake_cargo()
        with mock_env(PROTOC=None, CARGO_TARGET_DIR=None, CARGO_TERM_COLOR="always"):
            code, lines = self.build(runner, target)
        self.assertEqual((code, lines), (0, [
            "scsdk build: cargo build --release --locked ...", "scsdk build: cargo test --release --locked ...",
            "scsdk build: scbridge.exe 17 bytes, SHA-256 " + sd.sha256(b"invented scbridge"),
            "scsdk: sc-0.0.1 (0123456789ab), 5 files, bridge: built"]))
        for args, kw in calls[:2]:
            self.assertEqual(set(kw), {"cwd", "env", "capture_output", "timeout"})
            self.assertEqual((kw["capture_output"], kw["timeout"]), (True, sd.BUILD_TIMEOUT))
            self.assertEqual(kw["env"]["CARGO_TERM_COLOR"], "always")
        runner, calls, target = self.fake_cargo(fail="build")
        self.assertEqual(self.build(runner, target), (1, [
            "scsdk build: cargo build --release --locked ...", "  invented output", "  ",
            "scsdk build: cargo build failed (exit 101): nothing built"]))

    def test_the_flag_reaches_the_build_and_nothing_else_does(self):
        for argv, given in ((["build"], {}), (["build", "--progress"], {"progress": True})):
            with self.subTest(argv=argv), mock.patch.object(sd, "cmd_build", return_value=0) as build:
                self.assertEqual(sd.main(argv + ["--dir", str(self.dir)]), 0)
                self.assertEqual(build.call_args.args, (self.dir,))
                self.assertEqual({k: v for k, v in build.call_args.kwargs.items() if k != "out"}, given)

    def test_with_progress_cargos_lines_come_through_and_a_failure_keeps_the_last(self):
        self.bridge()
        fake, calls, target = self.fake_cargo(fail="test")

        def shown(args, out, **kw):
            out("cargo:    Compiling invented v0.1.0")
            return fake(args, **kw)

        with mock.patch.object(sd, "run_shown", shown):
            code, lines = run(sd.cmd_build, self.dir, processes=lambda: [], which=lambda name: "/bin/" + name,
                              runner=fake, target=target, cargo_home=self.tmp / "no-cargo-home", progress=True)
        self.assertEqual((code, lines), (1, [
            "scsdk build: cargo build --release --locked ...", "cargo:    Compiling invented v0.1.0",
            "scsdk build: cargo test --release --locked ...", "cargo:    Compiling invented v0.1.0",
            "  invented output", "  ", "scsdk build: cargo test failed (exit 101): nothing built"]))
        for args, kw in calls:
            self.assertEqual(set(kw), {"cwd", "env", "timeout"})
            self.assertEqual((kw["timeout"], kw["env"]["CARGO_TERM_COLOR"]), (sd.BUILD_TIMEOUT, "never"))

    def child(self, code, timeout=60, out=None):
        """`run_shown` of a small Python program, and the lines it gave."""
        lines = []
        done = sd.run_shown([sys.executable, "-c", code], timeout=timeout, out=out or lines.append)
        return done, lines

    def test_a_line_is_passed_on_before_the_program_ends(self):
        seen = self.tmp / "seen"             # the child ends well only when its first line was passed on at once
        code = ("import os,sys,time\nprint('   Compiling one v1', flush=True)\nfor _ in range(300):\n"
                "    if os.path.exists(%r): break\n    time.sleep(0.1)\nelse: sys.exit(9)\nprint('two')" % str(seen))
        lines = []

        def out(line):
            lines.append(line)
            seen.write_bytes(b"")

        done, _ = self.child(code, out=out)
        self.assertEqual((done.returncode, lines), (0, ["cargo:    Compiling one v1", "cargo: two"]))

    def test_both_streams_are_shown_and_the_last_lines_kept(self):
        done, lines = self.child("import sys\nfor n in range(100): print(n, file=(sys.stdout, sys.stderr)[n % 2], "
                                 "flush=True)\nsys.exit(101)")
        self.assertEqual((done.returncode, lines), (101, ["cargo: %d" % n for n in range(100)]))
        self.assertEqual(sd.tail(done.stdout, 2), ["98", "99"])
        self.assertEqual(len(sd.tail(done.stdout, 500)), sd.KEPT_LINES)

    def test_a_step_that_takes_too_long_is_ended(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            self.child("import time\nprint('one', flush=True)\ntime.sleep(60)", timeout=1)


@unittest.skipUnless(sys.platform == "win32", "protoc reads any path elsewhere")
class PlainFolder(FixtureCase):
    """A build under a path protoc cannot read (T1209): it runs in a plain folder, and leaves nothing there."""

    def setUp(self):
        super().setUp()
        self.bridge()
        (self.dir / "bin").mkdir()
        (self.dir / "bin" / "old.txt").write_bytes(b"the build does not read this")
        (self.dir / "bridge" / "src" / "bin").mkdir(parents=True)
        (self.dir / "bridge" / "src" / "bin" / "one.rs").write_bytes(b"but this it does")
        self.odd = self.tmp / "Zo\u00eb & Sam"
        self.data, self.drive = self.tmp / "ProgramData", self.tmp / "drive"
        for folder in (self.odd, self.data, self.drive, self.tmp / "Temp", self.tmp / "home" / "bin"):
            folder.mkdir(parents=True)
        self.protoc(self.tmp / "protoc")
        self.places = {"folder": self.dir, "home": self.tmp / "home", "temp": self.tmp / "Temp",
                       "protoc": self.tmp / "protoc"}
        self.calls = []

    def protoc(self, folder, include=True):
        (folder / "bin").mkdir(parents=True)
        (folder / "bin" / "protoc.exe").write_bytes(b"MZ invented")
        if include:
            (folder / "include" / "google" / "protobuf").mkdir(parents=True)
            (folder / "include" / "google" / "protobuf" / "any.proto").write_bytes(b"// invented")

    def cargo(self, args, cwd=None, env=None, **_):
        """cargo as it is on Windows with protoc 36.2: a letter outside ASCII in any path protoc gets ends it."""
        self.calls.append((list(args), cwd, env))
        if args[-1] == "--version":
            return subprocess.CompletedProcess(args, 0, b"rustc 9.9.9 (invented)\n", b"")
        given = [cwd] + [env.get(name, "") for name in ("CARGO_HOME", "CARGO_TARGET_DIR", "TEMP", "TMP", "PROTOC")]
        if not all(path.isascii() for path in given):
            return subprocess.CompletedProcess(args, 101, b"", b"directory does not exist.\n")
        release = Path(env["CARGO_TARGET_DIR"]) / "release"
        release.mkdir(parents=True, exist_ok=True)
        for program in sd.PROGRAMS:
            (release / (program + ".exe")).write_bytes(b"invented " + program.encode())
        kept = Path(env["CARGO_TARGET_DIR"]) / "objects"
        if not kept.exists():
            kept.write_bytes(b"git keeps its objects read-only")
            os.chmod(kept, 0o444)
            self.addCleanup(lambda: kept.exists() and os.chmod(kept, 0o666))
        self.seen(args, Path(cwd), env)
        return subprocess.CompletedProcess(args, 0, b"", b"")

    def seen(self, args, cwd, env):
        """What a test looks at while cargo runs."""

    def build(self, runner=None, **places):
        p = {**self.places, **places}
        env = dict(PROTOC=str(p["protoc"] / "bin" / "protoc.exe"), CARGO_TARGET_DIR=None, CARGO_HOME=str(p["home"]),
                   TEMP=str(p["temp"]), TMP=str(p["temp"]), ProgramData=str(self.data), SystemDrive=str(self.drive))
        with mock_env(**env), mock.patch.object(tempfile, "tempdir", str(p["temp"])):
            return run(sd.cmd_build, p["folder"], processes=lambda: [], runner=runner or self.cargo,
                       which=lambda name: str(self.tmp / "rust" / (name + ".exe")))

    def nothing_left(self):
        return [p.name for base in (self.data, self.drive) for p in base.iterdir()]

    def move(self, place):
        """That one place, moved to a path with a letter protoc cannot read."""
        shutil.copytree(self.places[place], self.odd / place)
        return {place: self.odd / place}

    def test_one_letter_in_any_of_the_four_places(self):
        for place, said in (("folder", "the repo's folder"), ("home", "cargo's home"),
                            ("temp", "the temporary folder, cargo's build folder"), ("protoc", "protoc's folder")):
            with self.subTest(place=place):
                moved = self.move(place)
                code, lines = self.build(**moved)
                self.assertEqual(code, 0, lines)
                self.assertIn("cannot read a letter in the path of: %s. The build runs in %s" % (said, self.data), lines[0])
                self.assertTrue(lines[-1].endswith("bridge: built"), lines)
                there = moved.get("folder", self.dir)
                self.assertEqual((there / "bin" / "scbridge.exe").read_bytes(), b"invented scbridge")
                self.assertEqual(json.loads((there / "bin" / "build.json").read_bytes())["rustc"], "rustc 9.9.9 (invented)")
                self.assertEqual(self.nothing_left(), [])

    def test_a_letter_that_only_the_real_path_has(self):
        moved = self.move("temp")["temp"]
        with mock.patch.object(os.path, "realpath", lambda p, real=os.path.realpath: str(moved) if "TEMP~1" in str(p) else real(p)):
            self.assertFalse(sd.is_plain("C:\\TEMP~1"))
            self.assertTrue(sd.is_plain(self.dir))

    def test_a_plain_path_builds_where_it_always_did(self):
        self.data.rmdir()                        # a plain folder would have to be made in the other one
        code, lines = self.build()
        self.assertEqual((code, lines), (0, [
            "scsdk build: cargo build --release --locked ...", "scsdk build: cargo test --release --locked ...",
            "scsdk build: scbridge.exe 17 bytes, SHA-256 " + sd.sha256(b"invented scbridge"),
            "scsdk: sc-0.0.1 (0123456789ab), 5 files, bridge: built"]))
        for _, cwd, env in self.calls[:2]:
            self.assertEqual((cwd, env["CARGO_TARGET_DIR"]), (str(self.dir / "bridge"), str(self.tmp / "Temp" / "scsdk-bridge-target")))
            changed = {name for name in env if env[name] != os.environ.get(name)}
            self.assertLessEqual(changed, {"CARGO_TARGET_DIR", "PROTOC", "CARGO_HOME", "TEMP", "TMP", "PROGRAMDATA", "SYSTEMDRIVE"})
            self.assertEqual((env["CARGO_HOME"], env["TEMP"]), (str(self.tmp / "home"), str(self.tmp / "Temp")))
        self.assertEqual(list(self.drive.iterdir()), [])

    def test_what_is_in_the_folder_while_cargo_runs(self):
        (self.places["home"] / "config.toml").write_bytes(b"[http]\nproxy = \"invented\"\n")
        (self.places["home"] / "credentials.toml").write_bytes(b"[registry]\ntoken = \"invented\"\n")
        looked = []

        def seen(args, cwd, env):
            plain = cwd.parent.parent
            looked.append(args[1])
            self.assertEqual((plain.parent, cwd), (self.data, plain / "scsdk" / "bridge"))
            self.assertTrue(sd.PLAIN_NAME.fullmatch(plain.name), plain)
            copied = {n: b for n, b in snapshot(self.places["folder"]).items() if not n.startswith("bin/")}
            self.assertEqual(snapshot(plain / "scsdk"), copied)
            self.assertIn("bridge/src/bin/one.rs", copied)
            self.assertEqual(snapshot(plain / "protoc"), snapshot(self.odd / "protoc"))
            self.assertEqual([p.name for p in (plain / "cargo").iterdir()], ["config.toml"])
            self.assertEqual({env[n] for n in ("CARGO_HOME", "CARGO_TARGET_DIR", "TEMP", "TMP", "PROTOC")},
                             {str(plain / n) for n in ("cargo", "target", "temp", "protoc/bin/protoc.exe")})
            self.assertEqual(env["PATH"].split(os.pathsep)[0], str(self.tmp / "rust"))     # rustc, for rustup's cargo
            with self.assertRaises(OSError):
                (plain / sd.IN_USE).unlink()

        self.seen = seen
        self.assertEqual(self.build(**self.move("protoc"))[0], 0)
        self.assertEqual(looked, ["build", "test"])

    def test_protoc_stays_where_it_is_with_a_plain_path_or_without_its_include(self):
        self.build(**self.move("home"))
        self.assertEqual(self.calls[0][2]["PROTOC"], str(self.tmp / "protoc" / "bin" / "protoc.exe"))
        self.protoc(self.odd / "shim", include=False)
        self.calls.clear()
        self.build(protoc=self.odd / "shim")
        self.assertEqual(self.calls[0][2]["PROTOC"], str(self.odd / "shim" / "bin" / "protoc.exe"))

    def test_nothing_is_left_when_it_fails(self):
        moved = self.move("folder")
        there = snapshot(moved["folder"])

        def failing(args, **kw):
            self.cargo(args, **kw)
            return subprocess.CompletedProcess(args, 101, b"", b"invented")

        def not_run(args, **kw):
            self.cargo(args, **kw)
            raise subprocess.TimeoutExpired(args, 1)

        def no_program(args, **kw):
            return subprocess.CompletedProcess(args, 0, b"", b"")

        for runner in (failing, not_run, no_program):
            with self.subTest(runner=runner.__name__):
                code, lines = self.build(runner, **moved)
                self.assertEqual((code, self.nothing_left()), (1, []), lines)
                self.assertIn("nothing built", lines[-1])
        with mock.patch.object(shutil, "copytree", side_effect=OSError(28, "No space left on device")):
            code, lines = self.build(**moved)
        self.assertEqual((code, self.nothing_left()), (1, []))
        self.assertIn("No space left", lines[-1])
        self.assertEqual(snapshot(moved["folder"]), there)

    def test_nothing_is_left_after_ctrl_c(self):
        moved = self.move("folder")

        def stopped(args, **kw):
            self.cargo(args, **kw)
            self.assertEqual(len(self.nothing_left()), 1)
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.build(stopped, **moved)
        self.assertEqual(self.nothing_left(), [])

    def test_the_system_drive_when_program_data_cannot_be_used(self):
        moved = self.move("folder")
        self.data.rmdir()
        code, lines = self.build(**moved)
        self.assertEqual(code, 0, lines)
        self.assertIn("The build runs in %s" % self.drive, lines[0])
        self.data.mkdir()
        self.assertEqual(self.nothing_left(), [])

    def test_no_plain_folder_at_all(self):
        moved = {**self.move("folder"), **self.move("home")}
        self.data.rmdir()
        self.drive.rmdir()
        code, lines = self.build(**moved)
        self.assertEqual((code, len(lines), self.calls), (1, 1, []))
        self.assertTrue(lines[0].endswith("in the path of: the repo's folder, cargo's home: nothing built"), lines)

    def cut_off(self, base, name):
        folder = base / name
        (folder / "target").mkdir(parents=True)
        (folder / sd.IN_USE).write_bytes(b"")
        return folder

    def test_what_a_cut_off_build_left_goes_with_the_next_or_with_clean(self):
        digits = "0123456789abcdef"
        for way in ("build", "clean"):
            with self.subTest(way=way):
                gone = [self.cut_off(self.data, sd.PLAIN_PREFIX + digits), self.cut_off(self.drive, sd.PLAIN_PREFIX + digits)]
                used = self.cut_off(self.data, sd.PLAIN_PREFIX + digits[::-1])
                other = self.cut_off(self.data, sd.PLAIN_PREFIX + "of-mine")
                with open(used / sd.IN_USE, "rb"):
                    if way == "build":
                        self.assertEqual(self.build(**self.move("folder"))[0], 0)
                    else:
                        with mock_env(ProgramData=str(self.data), SystemDrive=str(self.drive)):
                            self.assertEqual(run(sd.cmd_clean), (0, ["scsdk clean: %s deleted" % p for p in gone]))
                    self.assertEqual(sorted(self.nothing_left()), sorted([used.name, other.name]))
                with mock_env(ProgramData=str(self.data), SystemDrive=str(self.drive)):
                    self.assertEqual(run(sd.cmd_clean), (0, ["scsdk clean: %s deleted" % used]))
                    self.assertEqual(run(sd.cmd_clean), (0, ["scsdk clean: no build left anything"]))
                shutil.rmtree(other)

    def test_a_folder_that_cannot_be_deleted_is_said(self):
        held = []

        def holding(args, **kw):
            done = self.cargo(args, **kw)
            if args[1] == "test":
                held.append(open(Path(kw["env"]["TEMP"]) / "held", "wb"))
            return done

        with mock.patch.object(sd.time, "sleep") as slept:
            code, lines = self.build(holding, **self.move("folder"))
        held[0].close()
        self.assertEqual((code, slept.call_count), (0, sd.DELETE_TRIES - 1))
        self.assertTrue(any("could not be deleted: python tools/scsdk.py clean" in line for line in lines), lines)
        self.assertTrue(lines[-1].endswith("bridge: built"))

    def test_a_step_that_takes_too_long_is_ended_with_what_it_started(self):
        # The grandchild holds a file open, as rustc does under cargo: it must be gone when run_held gives up.
        held, ready = self.tmp / "held", self.tmp / "ready"
        inner = "import time\nf = open(%r, 'wb')\nopen(%r, 'wb').close()\ntime.sleep(60)" % (str(held), str(ready))
        outer = "import subprocess, sys\nsubprocess.run([sys.executable, '-c', %r])" % inner
        began = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            sd.run_held([sys.executable, "-c", outer], timeout=5)
        self.assertLess(time.monotonic() - began, 40, "it waited for the grandchild's own end")
        self.assertTrue(ready.exists(), "the grandchild never started: nothing was shown")
        self.assertTrue(sd.delete_folder(held.parent))
        done = sd.run_held([sys.executable, "-c", "import sys; print('one'); print('two', file=sys.stderr); sys.exit(7)"],
                           capture_output=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout.split(), done.stderr.split()), (7, [b"one"], [b"two"]))


@contextlib.contextmanager
def mock_env(**values):
    saved = {k: os.environ.get(k) for k in values}
    try:
        for k, v in values.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

class Fence(unittest.TestCase):
    def test_the_real_network_calls_refuse_under_the_test_flag(self):
        with self.assertRaisesRegex(sd.Refusal, "SCSDK_TEST"):
            sd.https_get(sd.RELEASES_API, 10)
        with self.assertRaisesRegex(sd.Refusal, "SCSDK_TEST"):
            sd.git_ls_remote(sd.SDK_REPO, "sc-5.0.4")

    def test_the_socket_guard_is_on(self):
        with self.assertRaises(AssertionError):
            socket.socket()

    def test_sums_formats(self):
        h = "a" * 64
        self.assertEqual(sd.parse_sums(("%s  x.zip\n%s *y.zip\n" % ("b" * 64, h)).encode(), "y.zip"), h)


if __name__ == "__main__":
    unittest.main()
