"""MOZA's Flight SDK on disk: the pinned manifest, the held-handle hash check, and the fetch
(plan T693 A8, R14, R15, R19, R36).

- **The manifest**, `ffb/sdk_manifest.json`, pins the SDK: the zip MOZA serves (size and SHA-256)
  and each file the service loads (`files`, `MOZA_SDK.dll` first, then any DLL it needs from its
  own folder). Trust on first use, with one outside check: the first fetch pins nothing unless
  `MOZA_SDK.dll`'s SHA-256 equals `OUTSIDE_SHA256`, the value SC FFB pins for 1.0.0.6 x64 (plan F10).
- **`held(...)`** opens every listed file with no write and no delete sharing (on Windows), hashes
  each through that same handle, and yields the files' absolute paths only when every size and
  hash equals the manifest's; the handles stay open until the `with` ends, so the file that was
  hashed is the file that is loaded. `moza.py` does the load inside it (R16), with `LOAD_FLAGS`.
- **`fetch(...)`** downloads the zip over HTTPS (certificate checks on, redirects to HTTPS only,
  at most `MAX_ZIP_BYTES`, a generic client name, nothing else in the request) into a new folder
  under `%LOCALAPPDATA%\\scffb\\download\\`, unpacks it there (a member whose path would leave that
  folder stops the fetch), finds the x64 `MOZA_SDK.dll` and the DLLs it imports from its own folder,
  checks them against the manifest (or pins them, under the outside check), and copies only those
  and MOZA's terms texts into `ffb/sdk/`. It never unpacks under the repo (the game lists profile
  `.xml` files under its `mappings` folder) and never runs anything from the zip.
- **The fence (R19):** with `SCFFB_TEST` set, the real opener (the network) and the real download
  folder are refused: a test hands in a stand-in opener and its own folders.

Errors carry fixed words, never a path. Standard library only.
"""
import ctypes
import hashlib
import json
import os
import shutil
import ssl
import struct
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

FFB = Path(__file__).resolve().parent.parent
SDK_DIR = FFB / "sdk"
MANIFEST = FFB / "sdk_manifest.json"

SCHEMA = 1
SDK_VERSION = "1.0.0.6"
SOURCE_URL = "https://image.mozaracing.com/as23repository/MOZA_SDK_1.0.0.6_en.zip"   # plan F10
DLL_NAME = "MOZA_SDK.dll"
# MOZA_SDK.dll 1.0.0.6 x64 as SC FFB pins it [ref: SC FFB sdk_fetch.py, plan F10]: the one check
# from outside before the first fetch pins anything.
OUTSIDE_SHA256 = "9ea187a85461aa2562b8715991b573d6ceb593ac23d0370e636fadfc831b0c5f"
TERMS_FILE = "MOZA-TERMS.txt"          # written by hand from what M1 read (plan A8), not by the fetch

MAX_ZIP_BYTES = 300 * 1024 * 1024
MAX_UNPACKED_BYTES = 1024 * 1024 * 1024
MAX_MEMBERS = 5000
USER_AGENT = "Mozilla/5.0"            # a generic client name, nothing about the user or the project
TIMEOUT_S = 60
RETRY_WAIT_S = 3
CHUNK = 1 << 20

# A file in the zip whose name holds one of these words is a terms text and is copied beside the
# DLL; an .xml never is (the game lists profile .xml files under `mappings`).
TERMS_WORDS = ("license", "licence", "eula", "terms", "copyright", "notice", "agreement")
TERMS_SUFFIXES = ("", ".txt", ".md", ".rtf", ".pdf", ".html", ".htm")

# LoadLibraryExW's flags: the dependencies are looked for in the DLL's own folder and System32 only
# (R15); the DLL itself is named by its absolute path.
LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR = 0x00000100
LOAD_LIBRARY_SEARCH_SYSTEM32 = 0x00000800
LOAD_FLAGS = LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32

TEST_ENV = "SCFFB_TEST"
EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_MISMATCH = 0, 1, 2, 4

_GENERIC_READ = 0x80000000
_FILE_SHARE_READ = 0x00000001          # neither FILE_SHARE_WRITE (2) nor FILE_SHARE_DELETE (4)
_OPEN_EXISTING = 3
_FILE_ATTRIBUTE_NORMAL = 0x80
_INVALID_HANDLE = ctypes.c_void_p(-1).value

PE_MACHINE_X64 = 0x8664


class SdkError(Exception):
    """A fixed-words failure of the SDK file's checks or the fetch."""


class Missing(SdkError):
    """A listed file is not there, or the manifest is missing."""


class Mismatch(SdkError):
    """A file's size or SHA-256 differs from the manifest's."""


class Fenced(SdkError):
    """A real load or fetch was asked for under the tests' fence (R19)."""


class Refused(SdkError):
    """A request outside the rules: a relative path, a URL not HTTPS, a zip member leaving its
    folder, a download over the size limit."""


def fenced():
    return bool(os.environ.get(TEST_ENV))


# -- the manifest ------------------------------------------------------------------------------

def read_manifest(path=None):
    """The manifest as a dict, checked for shape; Missing when there is none."""
    path = Path(path) if path is not None else MANIFEST
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Missing("no manifest") from None
    except (OSError, ValueError):
        raise SdkError("manifest unreadable") from None
    _check_manifest(obj)
    return obj


def _check_manifest(obj):
    if not isinstance(obj, dict) or obj.get("schema") != SCHEMA:
        raise SdkError("manifest schema")
    files = obj.get("files")
    if not isinstance(files, list) or not files:
        raise SdkError("manifest files")
    names = set()
    for entry in files:
        if not isinstance(entry, dict):
            raise SdkError("manifest files")
        name, size, digest = entry.get("name"), entry.get("size"), entry.get("sha256")
        if (not isinstance(name, str) or not _plain_name(name) or name.lower() in names
                or not isinstance(size, int) or isinstance(size, bool) or size < 0
                or not _hex64(digest)):
            raise SdkError("manifest files")
        names.add(name.lower())
    if files[0]["name"].lower() != DLL_NAME.lower():
        raise SdkError("manifest files")
    zipinfo = obj.get("zip")
    if zipinfo is not None and (not isinstance(zipinfo, dict) or not _hex64(zipinfo.get("sha256"))
                                or not isinstance(zipinfo.get("size"), int)):
        raise SdkError("manifest zip")


def _plain_name(name):
    """A bare file name: no folder, no drive, nothing but the name."""
    return (bool(name) and name not in (".", "..") and "/" not in name and "\\" not in name
            and ":" not in name and name == name.strip())


def _hex64(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def write_manifest(obj, path=None):
    """Write the manifest through a temporary file in its folder."""
    _check_manifest(obj)
    path = Path(path) if path is not None else MANIFEST
    text = json.dumps(obj, indent=2) + "\n"
    _write_bytes(path, text.encode("utf-8"))


def _write_bytes(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, str(path))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# -- the held handle and the hash ----------------------------------------------------------------

def _kernel32():
    k32 = ctypes.WinDLL("kernel32.dll", use_last_error=True)
    create = k32.CreateFileW
    create.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                       ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    create.restype = ctypes.c_void_p
    close = k32.CloseHandle
    close.argtypes = [ctypes.c_void_p]
    close.restype = ctypes.c_int
    return create, close


def open_held(path):
    """The file opened for reading. On Windows with share mode read only: while it is open, no
    other open for writing or deleting succeeds, so the file cannot be changed, replaced or renamed
    away. Raises Missing when it is not there."""
    path = Path(path)
    if os.name != "nt":
        try:
            return open(str(path), "rb")
        except FileNotFoundError:
            raise Missing("file missing") from None
    import msvcrt
    create, close = _kernel32()
    handle = create(str(path), _GENERIC_READ, _FILE_SHARE_READ, None, _OPEN_EXISTING,
                    _FILE_ATTRIBUTE_NORMAL, None)
    if handle is None or handle == _INVALID_HANDLE:
        err = ctypes.get_last_error()
        if err in (2, 3):                             # file or path not found
            raise Missing("file missing")
        raise SdkError("file could not be opened (%d)" % err)
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY)
    except OSError:
        close(handle)
        raise SdkError("file could not be opened") from None
    return os.fdopen(fd, "rb")


def hash_open(f):
    """(size, SHA-256 hex) of an open file, read from its start through that handle."""
    f.seek(0)
    h = hashlib.sha256()
    size = 0
    while True:
        block = f.read(CHUNK)
        if not block:
            break
        h.update(block)
        size += len(block)
    return size, h.hexdigest()


def hash_file(path):
    with open(str(path), "rb") as f:
        return hash_open(f)


@contextmanager
def held(manifest=None, sdk_dir=None):
    """Hold every listed file (no write or delete sharing), hash each through its handle, and
    yield their absolute paths (the main DLL first) when all match the manifest. Raises Missing or
    Mismatch, holding nothing, otherwise; Refused for a relative folder. The handles are closed when
    the `with` ends, after the caller's load."""
    manifest = read_manifest() if manifest is None else manifest
    _check_manifest(manifest)
    folder = Path(sdk_dir) if sdk_dir is not None else SDK_DIR
    if not folder.is_absolute():
        raise Refused("relative path")
    opened = []
    try:
        paths = []
        for entry in manifest["files"]:
            path = folder / entry["name"]
            f = open_held(path)
            opened.append(f)
            size, digest = hash_open(f)
            if size != entry["size"] or digest != entry["sha256"]:
                raise Mismatch("%s does not match the manifest" % entry["name"])
            paths.append(path)
        yield paths
    finally:
        for f in opened:
            try:
                f.close()
            except OSError:
                pass


def verify(manifest=None, sdk_dir=None):
    """Check every listed file as `held` does and release it; return [(name, size, sha256)]."""
    manifest = read_manifest() if manifest is None else manifest
    with held(manifest, sdk_dir) as paths:
        return [(p.name, e["size"], e["sha256"]) for p, e in zip(paths, manifest["files"])]


# -- a PE file's header and imports ----------------------------------------------------------------

def pe_info(data):
    """(machine, [imported DLL names, ordinary and delay-loaded]) of a PE image's bytes; raises
    SdkError("not a PE file") when it is not one."""
    try:
        if data[:2] != b"MZ":
            raise ValueError
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe:pe + 4] != b"PE\0\0":
            raise ValueError
        machine, nsec = struct.unpack_from("<HH", data, pe + 4)
        opt_size = struct.unpack_from("<H", data, pe + 20)[0]
        opt = pe + 24
        magic = struct.unpack_from("<H", data, opt)[0]
        if magic == 0x20B:
            image_base = struct.unpack_from("<Q", data, opt + 24)[0]
            ndirs = struct.unpack_from("<I", data, opt + 108)[0]
            dirs = opt + 112
        elif magic == 0x10B:
            image_base = struct.unpack_from("<I", data, opt + 28)[0]
            ndirs = struct.unpack_from("<I", data, opt + 92)[0]
            dirs = opt + 96
        else:
            raise ValueError
        sections = []
        sec = opt + opt_size
        for i in range(nsec):
            vsize, vaddr, rsize, raddr = struct.unpack_from("<IIII", data, sec + 40 * i + 8)
            sections.append((vaddr, max(vsize, rsize), raddr, rsize))

        def offset(rva):
            for vaddr, span, raddr, rsize in sections:
                if vaddr <= rva < vaddr + span and rva - vaddr < rsize:
                    return raddr + rva - vaddr
            raise ValueError

        def name_at(rva):
            start = offset(rva)
            end = data.index(b"\0", start, start + 512)
            return data[start:end].decode("ascii")

        def directory(i):
            if i >= ndirs:
                return 0, 0
            return struct.unpack_from("<II", data, dirs + 8 * i)

        names = []
        rva, size = directory(1)                      # the import directory
        if rva:
            at = offset(rva)
            for k in range(4096):
                desc = struct.unpack_from("<IIIII", data, at + 20 * k)
                if not any(desc):
                    break
                names.append(name_at(desc[3]))
        rva, size = directory(13)                     # the delay-load import directory
        if rva:
            at = offset(rva)
            for k in range(4096):
                desc = struct.unpack_from("<IIIIIIII", data, at + 32 * k)
                if not any(desc):
                    break
                name_rva = desc[1] if desc[0] & 1 else desc[1] - image_base
                names.append(name_at(name_rva))
        return machine, names
    except (ValueError, struct.error, IndexError, UnicodeDecodeError):
        raise SdkError("not a PE file") from None


# -- the fetch -----------------------------------------------------------------------------------

class _HttpsOnlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme.lower() != "https":
            raise Refused("redirect not https")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _real_opener(url):
    context = ssl.create_default_context()           # certificate and host name checks on
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=context),
                                         _HttpsOnlyRedirect())
    opener.addheaders = []                            # no default header names the client
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return opener.open(request, timeout=TIMEOUT_S)


def download_root():
    """%LOCALAPPDATA%\\scffb\\download (Windows), else ~/.cache/scffb/download. Never under the repo."""
    base = os.environ.get("LOCALAPPDATA") if os.name == "nt" else None
    if not base:
        base = str(Path.home() / ".cache")
    return Path(base) / "scffb" / "download"


def download(url, dest, opener=None, limit=MAX_ZIP_BYTES):
    """Stream `url` into the file `dest`; return (size, sha256). Refused when not HTTPS or over
    `limit`; Fenced for the real opener under the tests' fence."""
    if urllib.parse.urlsplit(url).scheme.lower() != "https":
        raise Refused("url not https")
    if opener is None:
        if fenced():
            raise Fenced("no network under the tests' fence")
        opener = _real_opener
    response = opener(url)
    try:
        length = response.headers.get("Content-Length") if response.headers is not None else None
        if length is not None and length.strip().isdigit() and int(length) > limit:
            raise Refused("download over the size limit")
        h = hashlib.sha256()
        size = 0
        with open(str(dest), "wb") as out:
            while True:
                block = response.read(CHUNK)
                if not block:
                    break
                size += len(block)
                if size > limit:
                    raise Refused("download over the size limit")
                h.update(block)
                out.write(block)
    finally:
        close = getattr(response, "close", None)
        if close is not None:
            close()
    return size, h.hexdigest()


def unpack(zip_path, folder, max_bytes=MAX_UNPACKED_BYTES, max_members=MAX_MEMBERS):
    """Unpack every file member into `folder`; Refused, before anything is written, when a member's
    path is absolute, has a drive, climbs out with `..`, or would land outside `folder`, or when the
    zip is over the member or size limits. Return the files written, as paths."""
    folder = Path(folder).resolve()
    written = []
    with zipfile.ZipFile(str(zip_path)) as z:
        infos = z.infolist()
        if len(infos) > max_members:
            raise Refused("zip has too many members")
        if sum(i.file_size for i in infos) > max_bytes:
            raise Refused("zip unpacks over the size limit")
        plan = []
        for info in infos:
            name = info.filename.replace("\\", "/")
            parts = PurePosixPath(name).parts
            if (name.startswith("/") or (parts and ":" in parts[0]) or ".." in parts
                    or any(":" in p for p in parts)):
                raise Refused("zip member leaves its folder")
            target = (folder / Path(*parts)).resolve() if parts else folder
            if target != folder and folder not in target.parents:
                raise Refused("zip member leaves its folder")
            plan.append((info, target))
        for info, target in plan:
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(str(target), "wb") as dst:
                shutil.copyfileobj(src, dst, CHUNK)
            written.append(target)
    return written


def _choose(candidates):
    """The release build's copy: MOZA's 1.0.0.6 zip holds MOZA_SDK.dll under x64-debug and
    x64-release, each in bin/ and again beside its debug tool [seen 2026-12-13]. Among the x64
    copies, those in a folder whose name ends in "release" are preferred, and of those the ones in
    a bin/ folder; the copies left must be one file (one hash), or SdkError."""
    def parts(p):
        return [x.lower() for x in p.parent.parts]
    group = [p for p in candidates if any(x.endswith("release") for x in parts(p))] or candidates
    group = [p for p in group if "bin" in parts(p)] or group
    if len({hash_file(p)[1] for p in group}) > 1:
        raise SdkError("two different x64 %s in the zip" % DLL_NAME)
    return sorted(group, key=lambda p: (len(p.parts), str(p)))[0]


def find_sdk(files):
    """(the x64 MOZA_SDK.dll, [the DLLs it needs from its own folder, in load order], [system
    names it imports]) among the unpacked files. SdkError when no x64 copy is found, or the
    preferred x64 copies (`_choose`) differ."""
    candidates = []
    for path in files:
        if path.name.lower() != DLL_NAME.lower():
            continue
        machine, _ = pe_info(path.read_bytes())
        if machine == PE_MACHINE_X64:
            candidates.append(path)
    if not candidates:
        raise SdkError("no x64 %s in the zip" % DLL_NAME)
    main = _choose(candidates)
    folder = main.parent
    local = {p.name.lower(): p for p in folder.iterdir() if p.is_file()}
    needed, system, seen = [], [], {main.name.lower()}
    queue = [main]
    while queue:
        _, imports = pe_info(queue.pop(0).read_bytes())
        for name in imports:
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
            if key in local:
                needed.append(local[key])
                queue.append(local[key])
            else:
                system.append(name)
    return main, needed, sorted(set(system), key=str.lower)


def terms_texts(files):
    """The files of the zip that are terms texts by their names (TERMS_WORDS), never an .xml."""
    out = []
    for path in files:
        stem, suffix = path.stem.lower(), path.suffix.lower()
        if suffix == ".xml" or suffix not in TERMS_SUFFIXES:
            continue
        if any(word in stem for word in TERMS_WORDS):
            out.append(path)
    return sorted(out, key=lambda p: p.name.lower())


def fetch(url=None, manifest_path=None, sdk_dir=None, work_root=None, opener=None,
          outside_sha256=OUTSIDE_SHA256, keep=False, log=None):
    """Download, unpack, check or pin, and copy the SDK's DLLs and terms texts into `sdk_dir`.
    Returns a dict describing what was done. Raises Fenced, Refused, Mismatch or SdkError, copying
    nothing, when any check fails. `keep`: leave the download folder (it is left anyway on a
    failure, for a look)."""
    log = log or (lambda text: None)
    manifest_path = Path(manifest_path) if manifest_path is not None else MANIFEST
    sdk_dir = Path(sdk_dir) if sdk_dir is not None else SDK_DIR
    if not sdk_dir.is_absolute():
        raise Refused("relative path")
    try:
        pinned = read_manifest(manifest_path)
    except Missing:
        pinned = None
    url = url or (pinned or {}).get("source") or SOURCE_URL
    if work_root is None:
        if fenced():
            raise Fenced("no real download folder under the tests' fence")
        work_root = download_root()
    work_root = Path(work_root)
    work_root.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=str(work_root)))
    ok = False
    try:
        zip_path = work / "sdk.zip"
        for attempt in (1, 2):                        # one retry: a first try failed once [seen 2026-12-13]
            log("downloading")
            try:
                zsize, zsha = download(url, zip_path, opener=opener)
                break
            except (Refused, Fenced):
                raise
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(RETRY_WAIT_S)
        if pinned is not None and pinned.get("zip") is not None:
            if zsize != pinned["zip"]["size"] or zsha != pinned["zip"]["sha256"]:
                raise Mismatch("the zip does not match the manifest")
        log("unpacking")
        files = unpack(zip_path, work / "unpacked")
        main, needed, system = find_sdk(files)
        dlls = [main] + needed
        found = []
        for path in dlls:
            size, digest = hash_file(path)
            found.append({"name": path.name, "size": size, "sha256": digest})
        if pinned is None:
            if found[0]["sha256"] != outside_sha256:
                raise Mismatch("%s is not the SDK the outside check pins" % DLL_NAME)
            manifest = {"schema": SCHEMA, "sdk": SDK_VERSION, "source": url,
                        "zip": {"size": zsize, "sha256": zsha}, "files": found}
        else:
            want = {e["name"].lower(): e for e in pinned["files"]}
            have = {e["name"].lower(): e for e in found}
            if set(want) != set(have):
                raise Mismatch("the zip's DLLs are not the manifest's")
            for key, entry in want.items():
                if (have[key]["size"], have[key]["sha256"]) != (entry["size"], entry["sha256"]):
                    raise Mismatch("%s does not match the manifest" % entry["name"])
            manifest = pinned
        terms = terms_texts(files)
        sdk_dir.mkdir(parents=True, exist_ok=True)
        by_name = {p.name.lower(): p for p in dlls}
        for entry in manifest["files"]:
            _write_bytes(sdk_dir / entry["name"], by_name[entry["name"].lower()].read_bytes())
        copied_terms = []
        for path in terms:
            if path.name.lower() in by_name or path.name == TERMS_FILE:
                continue
            _write_bytes(sdk_dir / path.name, path.read_bytes())
            copied_terms.append(path.name)
        if pinned is None:
            write_manifest(manifest, manifest_path)
        verify(manifest, sdk_dir)
        ok = True
        return {"zip": {"size": zsize, "sha256": zsha}, "files": manifest["files"],
                "pinned_now": pinned is None, "terms": copied_terms, "system_imports": system,
                "zip_members": len(files), "work": str(work) if keep else None}
    finally:
        if ok and not keep:
            shutil.rmtree(str(work), ignore_errors=True)


# -- the command ---------------------------------------------------------------------------------

def register(subparsers):
    p = subparsers.add_parser("sdk", help="fetch or verify MOZA's Flight SDK (ffb/sdk/)")
    sub = p.add_subparsers(dest="sdk_command", metavar="fetch|verify")
    f = sub.add_parser("fetch", help="download MOZA's zip, check it against the manifest (or pin "
                                     "it, the first time), copy the DLLs and terms into ffb/sdk/")
    f.add_argument("--keep", action="store_true",
                   help="keep the download folder under %%LOCALAPPDATA%%\\scffb\\download")
    f.set_defaults(func=cmd_fetch)
    v = sub.add_parser("verify", help="check ffb/sdk/ against the manifest; exit 4 on a mismatch")
    v.set_defaults(func=cmd_verify)
    p.set_defaults(func=lambda args: (p.print_help(), EXIT_USAGE)[1])


def cmd_verify(args):
    try:
        rows = verify()
    except (Missing, Mismatch) as e:
        print("sdk verify: %s" % e)
        return EXIT_MISMATCH
    except SdkError as e:
        print("sdk verify: %s" % e)
        return EXIT_MISMATCH
    for name, size, digest in rows:
        print("ok  %s  %d bytes  sha256 %s" % (name, size, digest))
    return EXIT_OK


def cmd_fetch(args):
    try:
        result = fetch(keep=args.keep, log=lambda text: print("sdk fetch: %s" % text))
    except Mismatch as e:
        print("sdk fetch: %s; nothing copied or pinned" % e)
        return EXIT_MISMATCH
    except SdkError as e:
        print("sdk fetch: %s; nothing copied or pinned" % e)
        return EXIT_FAIL
    except OSError as e:
        reason = getattr(e, "reason", None)           # a URLError's cause, by its class name only
        print("sdk fetch: %s%s; nothing copied or pinned"
              % (type(e).__name__, " (%s)" % type(reason).__name__ if reason is not None else ""))
        return EXIT_FAIL
    print("sdk fetch: zip %d bytes, sha256 %s" % (result["zip"]["size"], result["zip"]["sha256"]))
    for entry in result["files"]:
        print("sdk fetch: %s  %d bytes  sha256 %s" % (entry["name"], entry["size"], entry["sha256"]))
    print("sdk fetch: %s" % ("pinned now (the outside check passed)" if result["pinned_now"]
                             else "matches the manifest"))
    print("sdk fetch: terms texts copied: %s" % (", ".join(result["terms"]) or "none found"))
    print("sdk fetch: imports from the system: %s" % (", ".join(result["system_imports"]) or "none"))
    if result["work"]:
        print("sdk fetch: download folder kept: %s" % result["work"])
    return EXIT_OK
