"""CIG's Star Citizen SDK, pinned for this project: check, status, update, build (plan T1000, stage S1).

    python tools/scsdk.py check                 the copies, the bridge's pins and its build against the pin
    python tools/scsdk.py status [--online]     the pin; with --online, the SDK releases newer than it
    python tools/scsdk.py update --tag sc-X.Y.Z [--zip FILE --sums FILE] [--commit SHA] [--dry-run]
    python tools/scsdk.py build [--progress]    the bridge, from source, tested; refuses while the game runs
    python tools/scsdk.py clean                 the folder a build left that was ended from outside

`scsdk/sdk_manifest.json` pins CIG's SDK release (its tag, the commit the tag names, the release
ZIP's SHA-256) and lists the files of CIG's this repo holds a copy of, each with the path it has in
CIG's repo (`from`) and its SHA-256. The copies are byte for byte (`scsdk/.gitattributes` keeps git
from changing their line endings).

- **check** writes nothing and opens no connection. It exits 0 and prints one line, such as
  `scsdk: sc-5.0.4 (6142464dc436), 5 files, bridge: not built`, when every listed file is there with
  its SHA-256; when `scsdk/bridge/Cargo.toml` exists, every dependency on CIG's repo is pinned by
  `rev` to the manifest's commit, `Cargo.lock` is there and locks CIG's packages at that commit; and
  when `scsdk/bin/build.json` exists, its `sdk_commit` is the manifest's commit and
  `scsdk/bin/scbridge.exe` has the `sha256` it names ("built"). Otherwise it exits 1 with one line
  per fault, each starting with a fixed word (MANIFEST, MISSING, HASH-DIFF, CARGO-TOML, NO-SDK-DEP,
  NO-REV, REV-DIFF, NO-LOCK, LOCK-REV, LOCK-STALE, BUILD-JSON, BUILD-COMMIT, BUILD-MISSING,
  BUILD-HASH).
- **status** prints the pin; with `--online` it makes one anonymous GET of GitHub's release list for
  CIG's repo (a generic User-Agent, nothing else sent) and lists the tags newer than the pin.
- **update** takes a release: the ZIP and `SHA256SUMS` downloaded from the release into a new empty
  folder under the system's temporary folder, or the two files given with `--zip` and `--sums`. It
  checks the ZIP against the sum, refuses a ZIP with any member whose name is absolute or holds
  `..`, reads the listed files and `SDK_VERSION.md` out of it into memory (nothing is extracted),
  prints what changed in the protos (messages, fields by number with name, type and label, enum
  values by name) and in `fields.toml` (ids added, removed or changed), and then rewrites the
  copies, the `rev`s of `scsdk/bridge/Cargo.toml` when it exists, and the manifest last. The commit
  is asked with `git ls-remote` unless `--commit` gives it (offline use). `--dry-run` prints and
  writes nothing. Every check is made before the first write.
- **build** refuses with exit 3 while a process named `StarCitizen.exe` runs, exits 2 when `cargo`
  or `protoc` is missing or there is no `scsdk/bridge/Cargo.toml`, and exits 1 when the bridge is
  not pinned to the manifest's commit (the faults `check` names). Then `cargo build --release
  --locked` and `cargo test --release --locked` in `scsdk/bridge/`, with cargo's build folder
  outside the repo (`<temp>/scsdk-bridge-target`); only when both pass are `scbridge.exe` and
  `scbridge-mock.exe` copied into `scsdk/bin/`, and `bin/build.json` written last (`sdk_commit`,
  `sha256`, `mock_sha256`, `rustc`, `built_unix_ms`). It ends with `check`'s line and exit code.
  With `--progress` each line of cargo's is printed as it comes, after `cargo: `, for a program that
  shows how far the build is (`tools/scinstall/prereqs.py`); without it cargo's output is held back,
  and the end of it printed only when a step fails. On Windows, when a path the build uses has a letter
  outside ASCII (a user name such as Zoe with two dots is enough), it runs in a plain folder instead
  ("a plain folder for the build" below), which is deleted at the end, also after a failure or Ctrl+C.
- **clean** deletes such a folder when its build was ended before it could (a closed window, a power
  cut). The next build in a plain folder does the same first.

The fence: with `SCSDK_TEST` set in the environment, the real network calls (the HTTPS opener and
`git ls-remote`) refuse; tests hand in stand-ins. Standard library only.
"""
import argparse
import collections
import contextlib
import csv
import functools
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import urllib.error
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
SCSDK_DIR = ROOT / "scsdk"
MANIFEST_NAME = "sdk_manifest.json"
SDK_REPO = "https://github.com/cig-oss/starcitizen-sdk"
RELEASES_API = "https://api.github.com/repos/cig-oss/starcitizen-sdk/releases"
DOWNLOAD_URL = SDK_REPO + "/releases/download/{tag}/{name}"
ZIP_NAME = "starcitizen-sdk-{tag}.zip"
SUMS_NAME = "SHA256SUMS"
VERSION_FILE = "SDK_VERSION.md"
USER_AGENT = "release-check/1.0"         # generic: names nothing of the user or the project
GAME_PROCESS = "starcitizen.exe"

MAX_ZIP = 64 * 1024 * 1024
MAX_SUMS = 64 * 1024
MAX_API = 8 * 1024 * 1024
MAX_MEMBER = 8 * 1024 * 1024
TIMEOUT = 30
REPLACE_TRIES = 20

TAG_RE = re.compile(r"^sc-(\d+)\.(\d+)\.(\d+)$")
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
DEP_TABLES = ("dependencies", "dev-dependencies", "build-dependencies",
              "dev_dependencies", "build_dependencies")


class Refusal(Exception):
    """A reason to stop, in fixed words; printed as `REFUSED: <reason>. Nothing was written.`"""


# -- small helpers -------------------------------------------------------------------------------

def sha256(data):
    return hashlib.sha256(data).hexdigest()


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def short(value):
    """The first 12 characters of a hash, or a word when it is not a string."""
    return value[:12] if isinstance(value, str) and value else "nothing"


def shown(text, limit=80):
    """Untrusted text (a ZIP member's name, a tag from the network) as a bounded repr."""
    text = str(text)
    return repr(text if len(text) <= limit else text[:limit] + "...")


def safe_relative(name):
    """True when `name` is a plain relative path: `/` separators, no `..`, no drive, no backslash."""
    if not isinstance(name, str) or not name or "\\" in name or "\x00" in name or ":" in name:
        return False
    p = PurePosixPath(name)
    return not p.is_absolute() and all(part not in ("", ".", "..") for part in name.split("/"))


def tag_key(tag):
    m = TAG_RE.match(tag) if isinstance(tag, str) else None
    return tuple(int(g) for g in m.groups()) if m else None


def _no_duplicates(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("the key %s is given twice" % shown(key, 40))
        out[key] = value
    return out


def write_through_temp(path, data):
    """Write `data` to `path` through a temporary file in the same folder and a rename, retried for
    about two seconds while a reader holds the old file; then read it back."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".scsdk-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(REPLACE_TRIES):
            try:
                os.replace(tmp, str(path))
                break
            except PermissionError:
                if attempt == REPLACE_TRIES - 1:
                    raise
                time.sleep(0.1)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    if path.read_bytes() != data:
        raise OSError("the file written does not read back the same")


# -- the manifest --------------------------------------------------------------------------------

SDK_KEYS = ("repo", "tag", "commit", "zip", "zip_sha256", "game", "schema", "crates")


def parse_manifest(data):
    """The manifest's dict from its bytes, or ValueError with a reason in fixed words."""
    try:
        m = json.loads(data.decode("utf-8"), object_pairs_hook=_no_duplicates)
    except UnicodeDecodeError:
        raise ValueError("is not UTF-8") from None
    except json.JSONDecodeError as e:
        raise ValueError("is not JSON (line %d)" % e.lineno) from None
    if not isinstance(m, dict) or not isinstance(m.get("sdk"), dict) or not isinstance(m.get("files"), dict):
        raise ValueError("has no `sdk` and `files` objects")
    sdk = m["sdk"]
    for key in SDK_KEYS:
        if not isinstance(sdk.get(key), str) or not sdk[key]:
            raise ValueError("has no sdk.%s" % key)
    if tag_key(sdk["tag"]) is None:
        raise ValueError("sdk.tag is not of the form sc-X.Y.Z")
    if not HEX40.match(sdk["commit"]):
        raise ValueError("sdk.commit is not a full commit id (40 hex digits)")
    if not HEX64.match(sdk["zip_sha256"]):
        raise ValueError("sdk.zip_sha256 is not a SHA-256")
    if not m["files"]:
        raise ValueError("lists no files")
    for name, entry in m["files"].items():
        if not safe_relative(name):
            raise ValueError("lists a file whose name is not a plain relative path: %s" % shown(name, 60))
        if not isinstance(entry, dict) or not safe_relative(entry.get("from")):
            raise ValueError("gives %s no plain relative `from` path" % name)
        if not isinstance(entry.get("sha256"), str) or not HEX64.match(entry["sha256"]):
            raise ValueError("gives %s no SHA-256" % name)
    return m


def load_manifest(folder):
    path = folder / MANIFEST_NAME
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        raise ValueError("is missing") from None
    except OSError as e:
        raise ValueError("is not read (%s)" % type(e).__name__) from None
    return parse_manifest(data)


def render_manifest(m):
    """The bytes `update` writes: two-space JSON in the manifest's own key order, LF, a final newline."""
    return (json.dumps(m, indent=2, ensure_ascii=True) + "\n").encode("ascii")


# -- the bridge's pins and its build ------------------------------------------------------------

def same_repo(url):
    """True when `url` names CIG's SDK repo (https, any case, with or without `.git` or a slash)."""
    if not isinstance(url, str):
        return False
    u = url.strip().lower().rstrip("/")
    if u.endswith(".git"):
        u = u[:-4]
    return u == SDK_REPO.lower()


def iter_dependencies(doc):
    """(table, name, spec) for every dependency a Cargo.toml declares: the plain, dev and build
    tables, the same under `[target.*]`, `[workspace.dependencies]` and `[patch.*]`."""
    def tables(where, holder):
        for key in DEP_TABLES:
            t = holder.get(key)
            if isinstance(t, dict):
                yield (where + key if not where else "%s.%s" % (where, key)), t
    found = list(tables("", doc))
    target = doc.get("target")
    if isinstance(target, dict):
        for cfg, holder in target.items():
            if isinstance(holder, dict):
                found += list(tables("target.%s" % cfg, holder))
    ws = doc.get("workspace")
    if isinstance(ws, dict) and isinstance(ws.get("dependencies"), dict):
        found.append(("workspace.dependencies", ws["dependencies"]))
    patch = doc.get("patch")
    if isinstance(patch, dict):
        for source, t in patch.items():
            if isinstance(t, dict):
                found.append(("patch.%s" % source, t))
    for where, table in found:
        for name, spec in table.items():
            yield where, name, spec


def sdk_dependencies(doc):
    return [(w, n, s) for w, n, s in iter_dependencies(doc)
            if isinstance(s, dict) and same_repo(s.get("git"))]


def bridge_faults(bridge_dir, commit):
    faults = []
    try:
        doc = tomllib.loads((bridge_dir / "Cargo.toml").read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        return ["CARGO-TOML bridge/Cargo.toml is not read (%s)" % type(e).__name__]
    deps = sdk_dependencies(doc)
    if not deps:
        faults.append("NO-SDK-DEP bridge/Cargo.toml names no dependency on %s" % SDK_REPO)
    for where, name, spec in deps:
        rev = spec.get("rev")
        if rev is None:
            how = "tag" if "tag" in spec else "branch" if "branch" in spec else "nothing"
            faults.append("NO-REV bridge/Cargo.toml %s %s: pinned by %s, not by rev" % (where, name, how))
        elif rev != commit:
            faults.append("REV-DIFF bridge/Cargo.toml %s %s: rev %s, the manifest's commit is %s"
                          % (where, name, short(rev), commit[:12]))
    lock = bridge_dir / "Cargo.lock"
    if not lock.is_file():
        faults.append("NO-LOCK bridge/Cargo.lock is missing (it is committed: every build is --locked)")
        return faults
    try:
        locked = tomllib.loads(lock.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        faults.append("NO-LOCK bridge/Cargo.lock is not read (%s)" % type(e).__name__)
        return faults
    seen = 0
    packages = locked.get("package")
    for pkg in packages if isinstance(packages, list) else []:
        source = pkg.get("source") if isinstance(pkg, dict) else None
        if not isinstance(source, str) or not source.startswith("git+"):
            continue
        url, _, at = source[4:].partition("#")
        if not same_repo(url.partition("?")[0]):
            continue
        seen += 1
        if at != commit:
            faults.append("LOCK-REV bridge/Cargo.lock %s: locked at %s, the manifest's commit is %s"
                          % (pkg.get("name"), short(at), commit[:12]))
    if deps and not seen:
        faults.append("LOCK-STALE bridge/Cargo.lock locks no package from %s" % SDK_REPO)
    return faults


def build_faults(bin_dir, commit):
    """([faults], built) for `bin/build.json` and the `scbridge.exe` beside it."""
    try:
        b = json.loads((bin_dir / "build.json").read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        return ["BUILD-JSON bin/build.json is not read (%s)" % type(e).__name__], False
    if not isinstance(b, dict):
        return ["BUILD-JSON bin/build.json is not an object"], False
    faults = []
    if b.get("sdk_commit") != commit:
        faults.append("BUILD-COMMIT bin/build.json was built from %s, the manifest's commit is %s"
                      % (short(b.get("sdk_commit")), commit[:12]))
    want = b.get("sha256")
    exe = bin_dir / "scbridge.exe"
    if not isinstance(want, str) or not HEX64.match(want):
        faults.append("BUILD-JSON bin/build.json gives no SHA-256 of scbridge.exe")
    elif not exe.is_file():
        faults.append("BUILD-MISSING bin/scbridge.exe is missing")
    else:
        got = file_sha256(exe)
        if got != want:
            faults.append("BUILD-HASH bin/scbridge.exe: %s, bin/build.json says %s" % (got[:12], want[:12]))
    return faults, not faults


# -- check ---------------------------------------------------------------------------------------

def copy_faults(folder, files):
    """The `MISSING` and `HASH-DIFF` lines for the copies of CIG's files the manifest lists."""
    faults = []
    for name, entry in files.items():
        path = folder / name
        if not path.is_file():
            faults.append("MISSING %s" % name)
            continue
        got = file_sha256(path)
        if got != entry["sha256"]:
            faults.append("HASH-DIFF %s: %s, the manifest says %s" % (name, got[:12], entry["sha256"][:12]))
    return faults


def cmd_check(folder=SCSDK_DIR, out=print):
    try:
        m = load_manifest(folder)
    except ValueError as e:
        out("MANIFEST %s %s" % (MANIFEST_NAME, e))
        return 1
    sdk, files = m["sdk"], m["files"]
    commit = sdk["commit"]
    faults = copy_faults(folder, files)
    if (folder / "bridge" / "Cargo.toml").exists():
        faults += bridge_faults(folder / "bridge", commit)
    built = False
    if (folder / "bin" / "build.json").exists():
        more, built = build_faults(folder / "bin", commit)
        faults += more
    if faults:
        for line in faults:
            out(line)
        return 1
    out("scsdk: %s (%s), %d files, bridge: %s"
        % (sdk["tag"], commit[:12], len(files), "built" if built else "not built"))
    return 0


# -- the network (fenced under SCSDK_TEST) -------------------------------------------------------

class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise Refusal("a redirect left HTTPS")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fenced(what):
    if os.environ.get("SCSDK_TEST"):
        raise Refusal("%s is refused while SCSDK_TEST is set (a test hands in a stand-in)" % what)


def https_get(url, max_bytes):
    """One anonymous GET over HTTPS: certificate checks on, redirects to HTTPS only, a generic
    User-Agent and nothing else of ours; at most `max_bytes`."""
    _fenced("the network")
    if not url.startswith("https://"):
        raise Refusal("only HTTPS is fetched")
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ssl.create_default_context()),
                                         _HttpsOnly())
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with opener.open(req, timeout=TIMEOUT) as r:
            data = r.read(max_bytes + 1)
    except urllib.error.HTTPError as e:
        raise Refusal("GitHub answered HTTP %d" % e.code) from None
    except (urllib.error.URLError, OSError) as e:
        raise Refusal("the request failed (%s)" % type(e).__name__) from None
    if len(data) > max_bytes:
        raise Refusal("the answer is larger than %d bytes" % max_bytes)
    return data


def git_ls_remote(repo, tag):
    """The commit `tag` names in `repo` (the peeled commit of an annotated tag), by `git ls-remote`."""
    _fenced("git ls-remote")
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        done = subprocess.run(["git", "ls-remote", "--tags", repo, "refs/tags/%s" % tag,
                               "refs/tags/%s^{}" % tag], capture_output=True, timeout=60, env=env)
    except (OSError, subprocess.SubprocessError) as e:
        raise Refusal("git ls-remote did not run (%s)" % type(e).__name__) from None
    if done.returncode != 0:
        raise Refusal("git ls-remote exited %d" % done.returncode)
    plain = peeled = None
    for line in done.stdout.decode("ascii", "replace").splitlines():
        sha, _, ref = line.partition("\t")
        if ref == "refs/tags/%s^{}" % tag:
            peeled = sha.strip()
        elif ref == "refs/tags/%s" % tag:
            plain = sha.strip()
    commit = peeled or plain
    if not commit:
        raise Refusal("CIG's repo has no tag %s" % tag)
    return commit


# -- status --------------------------------------------------------------------------------------

def newer_releases(data, pin):
    """[(tag, published, prerelease)] newer than `pin`, oldest first, from GitHub's release list."""
    try:
        listed = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise Refusal("GitHub's release list is not JSON") from None
    if not isinstance(listed, list):
        raise Refusal("GitHub's release list is not a list")
    pin_key, out = tag_key(pin), []
    for rel in listed:
        if not isinstance(rel, dict) or rel.get("draft"):
            continue
        key = tag_key(rel.get("tag_name"))
        if key is not None and key > pin_key:
            out.append((key, rel["tag_name"], str(rel.get("published_at") or "?"), bool(rel.get("prerelease"))))
    return [(t, p, pre) for _k, t, p, pre in sorted(out)], len(listed)


def cmd_status(folder=SCSDK_DIR, online=False, get=https_get, out=print):
    try:
        m = load_manifest(folder)
    except ValueError as e:
        out("MANIFEST %s %s" % (MANIFEST_NAME, e))
        return 1
    sdk = m["sdk"]
    out("pin: %s, commit %s (%s)" % (sdk["tag"], sdk["commit"], sdk["repo"]))
    out("release: %s, SHA-256 %s" % (sdk["zip"], sdk["zip_sha256"]))
    out("for: %s, schema %s, crates %s; %d files copied" % (sdk["game"], sdk["schema"], sdk["crates"], len(m["files"])))
    deck = m.get("stardeck")
    if isinstance(deck, dict):
        out("stardeck: %s, commit %s (adapted: %s)" % (deck.get("tag"), deck.get("commit"),
                                                       ", ".join(sorted(deck.get("adapted") or {})) or "nothing"))
    if not online:
        return 0
    newer, count = newer_releases(get(RELEASES_API + "?per_page=100", MAX_API), sdk["tag"])
    if not newer:
        out("online: no release newer than %s (%d listed)" % (sdk["tag"], count))
        return 0
    out("online: %d release%s newer than %s:" % (len(newer), "" if len(newer) == 1 else "s", sdk["tag"]))
    for tag, published, pre in newer:
        out("  %s  published %s%s" % (tag, published, ", a prerelease" if pre else ""))
    out("Next: python tools/scsdk.py update --tag %s --dry-run" % newer[-1][0])
    return 0


# -- the protos ----------------------------------------------------------------------------------

class ProtoError(ValueError):
    pass


_TOKEN = re.compile(r"""
    (?P<skip>\s+|//[^\n]*|/\*.*?\*/)
  | (?P<str>"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')
  | (?P<word>\.?[A-Za-z_][\w.]*)
  | (?P<num>[-+]?\d[\w.+-]*)
  | (?P<sym>.)
""", re.S | re.X)


def _tokens(text):
    out, pos = [], 0
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if m.lastgroup != "skip":
            out.append(m.group())
        pos = m.end()
    return out


class _Parser:
    """A reader of the proto3 subset CIG's files use: package, messages (nested), enums, oneof,
    map, optional / repeated, reserved, options; services, imports and extends are skipped."""

    def __init__(self, text):
        self.toks, self.i = _tokens(text), 0
        self.package = ""
        self.messages = {}       # full name -> {number: (name, type, label)}
        self.enums = {}          # full name -> {value name: number}

    def next(self):
        if self.i >= len(self.toks):
            raise ProtoError("the file ends inside a declaration")
        t = self.toks[self.i]
        self.i += 1
        return t

    def expect(self, want):
        t = self.next()
        if t != want:
            raise ProtoError("%s where %s was expected" % (shown(t, 30), want))

    def ident(self):
        t = self.next()
        if not re.match(r"^\.?[A-Za-z_][\w.]*$", t):
            raise ProtoError("%s where a name was expected" % shown(t, 30))
        return t

    def number(self):
        t = self.next()
        try:
            return int(t, 0)
        except ValueError:
            raise ProtoError("%s where a number was expected" % shown(t, 30)) from None

    def skip_statement(self):
        depth = 0
        while True:
            t = self.next()
            if t in "{[(" and len(t) == 1:
                depth += 1
            elif t in "}])" and len(t) == 1:
                depth -= 1
            elif t == ";" and depth <= 0:
                return

    def skip_block(self):
        while self.next() != "{":
            pass
        depth = 1
        while depth:
            t = self.next()
            depth += (t == "{") - (t == "}")

    def skip_options(self):
        if self.i < len(self.toks) and self.toks[self.i] == "[":
            depth = 0
            while True:
                t = self.next()
                depth += (t == "[") - (t == "]")
                if depth == 0:
                    return

    def type_name(self, t):
        t = t.lstrip(".")
        if self.package and t.startswith(self.package + "."):
            t = t[len(self.package) + 1:]
        return t

    def parse(self):
        while self.i < len(self.toks):
            t = self.next()
            if t in ("syntax", "edition", "import", "option"):
                self.skip_statement()
            elif t == "package":
                self.package = self.ident().lstrip(".")
                self.expect(";")
            elif t == "message":
                self.message(self.package)
            elif t == "enum":
                self.enum(self.package)
            elif t in ("service", "extend"):
                self.skip_block()
            elif t != ";":
                raise ProtoError("%s at the top level" % shown(t, 30))
        return self

    def full(self, scope, name):
        return "%s.%s" % (scope, name) if scope else name

    def message(self, scope):
        full = self.full(scope, self.ident())
        if full in self.messages:
            raise ProtoError("message %s is declared twice" % full)
        fields = self.messages[full] = {}
        self.expect("{")
        while True:
            t = self.next()
            if t == "}":
                return
            if t == ";":
                continue
            if t == "message":
                self.message(full)
            elif t == "enum":
                self.enum(full)
            elif t in ("option", "reserved", "extensions"):
                self.skip_statement()
            elif t == "extend":
                self.skip_block()
            elif t == "oneof":
                group = self.ident()
                self.expect("{")
                while True:
                    t = self.next()
                    if t == "}":
                        break
                    if t == ";":
                        continue
                    if t == "option":
                        self.skip_statement()
                        continue
                    self.field(full, fields, t, "oneof " + group)
            elif t == "map":
                self.expect("<")
                key = self.ident()
                self.expect(",")
                value = self.type_name(self.ident())
                self.expect(">")
                self.field_rest(full, fields, "map<%s, %s>" % (key, value), "")
            elif t == "group":
                raise ProtoError("groups are not read")
            else:
                self.field(full, fields, t, "")

    def field(self, owner, fields, first, label):
        if first in ("optional", "repeated", "required"):
            label, first = first, self.ident()
        self.field_rest(owner, fields, self.type_name(first), label)

    def field_rest(self, owner, fields, typ, label):
        name = self.ident()
        self.expect("=")
        num = self.number()
        self.skip_options()
        self.expect(";")
        if num in fields:
            raise ProtoError("field number %d is given twice in %s" % (num, owner))
        fields[num] = (name, typ, label)

    def enum(self, scope):
        full = self.full(scope, self.ident())
        if full in self.enums:
            raise ProtoError("enum %s is declared twice" % full)
        values = self.enums[full] = {}
        self.expect("{")
        while True:
            t = self.next()
            if t == "}":
                return
            if t == ";":
                continue
            if t in ("option", "reserved"):
                self.skip_statement()
                continue
            self.expect("=")
            num = self.number()
            self.skip_options()
            self.expect(";")
            if t in values:
                raise ProtoError("enum value %s is given twice in %s" % (t, full))
            values[t] = num


def parse_protos(texts):
    """{"messages": {...}, "enums": {...}} for a set of .proto texts {file name: text}."""
    messages, enums = {}, {}
    for name in sorted(texts):
        try:
            p = _Parser(texts[name]).parse()
        except ProtoError as e:
            raise ProtoError("%s: %s" % (name, e)) from None
        for full, fields in p.messages.items():
            if full in messages:
                raise ProtoError("%s: message %s is declared in two files" % (name, full))
            messages[full] = fields
        for full, values in p.enums.items():
            if full in enums:
                raise ProtoError("%s: enum %s is declared in two files" % (name, full))
            enums[full] = values
    return {"messages": messages, "enums": enums}


def _field_text(num, f):
    name, typ, label = f
    return "%d %s%s %s" % (num, label + " " if label else "", typ, name)


def proto_diff(old, new):
    """Lines `+`, `-` and `~` for the messages, fields (by number) and enum values (by name) that
    were added, removed or changed between two schemas from `parse_protos`."""
    lines = []
    om, nm = old["messages"], new["messages"]
    for msg in sorted(set(om) | set(nm)):
        if msg not in om:
            lines.append("+ message %s (%d fields)" % (msg, len(nm[msg])))
            for num in sorted(nm[msg]):
                lines.append("+ field %s %s" % (msg, _field_text(num, nm[msg][num])))
            continue
        if msg not in nm:
            lines.append("- message %s" % msg)
            continue
        a, b = om[msg], nm[msg]
        for num in sorted(set(a) | set(b)):
            if num not in a:
                lines.append("+ field %s %s" % (msg, _field_text(num, b[num])))
            elif num not in b:
                lines.append("- field %s %s" % (msg, _field_text(num, a[num])))
            elif a[num] != b[num]:
                lines.append("~ field %s %s -> %s" % (msg, _field_text(num, a[num]), _field_text(num, b[num])))
    oe, ne = old["enums"], new["enums"]
    for enum in sorted(set(oe) | set(ne)):
        if enum not in oe:
            lines.append("+ enum %s (%d values)" % (enum, len(ne[enum])))
            for value, num in sorted(ne[enum].items(), key=lambda kv: (kv[1], kv[0])):
                lines.append("+ enum value %s %s = %d" % (enum, value, num))
            continue
        if enum not in ne:
            lines.append("- enum %s" % enum)
            continue
        a, b = oe[enum], ne[enum]
        for value in sorted(set(a) | set(b), key=lambda v: (b.get(v, a.get(v)), v)):
            if value not in a:
                lines.append("+ enum value %s %s = %d" % (enum, value, b[value]))
            elif value not in b:
                lines.append("- enum value %s %s = %d" % (enum, value, a[value]))
            elif a[value] != b[value]:
                lines.append("~ enum value %s %s = %d -> %d" % (enum, value, a[value], b[value]))
    return lines


def field_ids(data):
    """{id: entry} of a fields.toml's `[[field]]` entries."""
    try:
        doc = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise ProtoError("fields.toml does not parse (%s)" % type(e).__name__) from None
    out = {}
    entries = doc.get("field")
    for entry in entries if isinstance(entries, list) else []:
        fid = entry.get("id") if isinstance(entry, dict) else None
        if not isinstance(fid, str):
            raise ProtoError("fields.toml has a [[field]] entry without an id")
        if fid in out:
            raise ProtoError("fields.toml gives the id %s twice" % shown(fid, 40))
        out[fid] = entry
    return out


def fields_diff(old, new):
    a, b = field_ids(old), field_ids(new)
    lines = ["+ id %s" % i for i in sorted(set(b) - set(a))]
    lines += ["- id %s" % i for i in sorted(set(a) - set(b))]
    lines += ["~ id %s" % i for i in sorted(set(a) & set(b)) if a[i] != b[i]]
    return lines, len(a), len(b)


# -- update --------------------------------------------------------------------------------------

def parse_sums(data, name):
    """The SHA-256 SHA256SUMS gives for `name` (lines `<hex>  <name>` or `<hex> *<name>`)."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Refusal("SHA256SUMS is not text") from None
    for line in text.splitlines():
        m = re.match(r"^([0-9a-fA-F]{64}) [ *](.+)$", line.strip())
        if m and m.group(2).strip() == name:
            return m.group(1).lower()
    raise Refusal("SHA256SUMS gives no SHA-256 for %s" % name)


def unsafe_member(name):
    """True for a ZIP member name that is absolute, has a drive, or holds a `..` part."""
    if not name or "\x00" in name or name.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", name):
        return True
    return any(part == ".." for part in re.split(r"[\\/]", name))


def read_members(zip_bytes, wanted):
    """{wanted path: bytes} read out of the ZIP into memory, nothing extracted. Every member's name
    is checked first; the ZIP may hold its files under one top folder (CIG's does:
    `starcitizen-sdk-<tag>/`)."""
    try:
        z = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile:
        raise Refusal("the ZIP does not open") from None
    with z:
        infos = z.infolist()
        for info in infos:
            if unsafe_member(info.filename):
                raise Refusal("the ZIP holds a member whose name is unsafe: %s" % shown(info.filename))
        tops = {info.filename.split("/", 1)[0] for info in infos}
        prefix = ""
        if len(tops) == 1 and all("/" in info.filename for info in infos):
            prefix = tops.pop() + "/"
        by_name = {}
        for info in infos:
            by_name.setdefault(info.filename, []).append(info)
        out = {}
        for want in wanted:
            found = by_name.get(prefix + want, [])
            if len(found) != 1 or found[0].is_dir():
                raise Refusal("the ZIP %s %s" % ("holds no file" if not found else "holds more than one", want))
            if found[0].file_size > MAX_MEMBER:
                raise Refusal("%s in the ZIP is larger than %d bytes" % (want, MAX_MEMBER))
            try:
                out[want] = z.read(found[0])
            except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError) as e:
                raise Refusal("%s does not read out of the ZIP (%s)" % (want, type(e).__name__)) from None
        return out


def parse_sdk_version(data):
    """{"game", "schema", "crates"} from the release's SDK_VERSION.md table."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Refusal("SDK_VERSION.md is not text") from None
    rows = {}
    for line in text.splitlines():
        m = re.match(r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*$", line)
        if m:
            rows[m.group(1)] = m.group(2).strip("` ")
    out = {}
    for key, row in (("game", "Game version"), ("schema", "Telemetry schema"), ("crates", "Rust crates")):
        if not rows.get(row):
            raise Refusal("SDK_VERSION.md has no %s row" % shown(row))
        out[key] = rows[row]
    return out


def rewrite_revs(text, old, new):
    """Cargo.toml's text with every `rev` of a dependency on CIG's repo moved from `old` to `new`.
    Refused when such a dependency is not pinned at `old` (check names it as REV-DIFF or NO-REV)."""
    doc = tomllib.loads(text)
    deps = sdk_dependencies(doc)
    stray = [n for _w, n, s in deps if s.get("rev") != old]
    if stray:
        raise Refusal("scsdk/bridge/Cargo.toml pins %s not at the manifest's commit, so its revs are "
                      "not rewritten: fix them by hand first (check lists them)" % ", ".join(sorted(stray)))
    if old == new or not deps:
        return text
    moved = re.sub(r'(\brev\s*=\s*["\'])%s(["\'])' % old, lambda m: m.group(1) + new + m.group(2), text)
    if any(s.get("rev") != new for _w, _n, s in sdk_dependencies(tomllib.loads(moved))):
        raise Refusal("scsdk/bridge/Cargo.toml's revs did not all move to the new commit")
    return moved


def cmd_update(folder, tag, zip_path=None, sums_path=None, commit=None, dry_run=False,
               get=https_get, ls_remote=git_ls_remote, scratch_root=None, out=print):
    if tag_key(tag) is None:
        raise Refusal("the tag %s is not of the form sc-X.Y.Z" % shown(tag, 40))
    if (zip_path is None) != (sums_path is None):
        raise Refusal("--zip and --sums go together")
    if commit is not None and not HEX40.match(commit):
        raise Refusal("--commit is not a full commit id (40 lower-case hex digits)")
    try:
        m = load_manifest(folder)
    except ValueError as e:
        raise Refusal("%s %s" % (MANIFEST_NAME, e)) from None
    sdk, files = m["sdk"], m["files"]
    zip_name = ZIP_NAME.format(tag=tag)

    if zip_path is not None:
        zip_bytes, sums = Path(zip_path).read_bytes(), Path(sums_path).read_bytes()
        if len(zip_bytes) > MAX_ZIP or len(sums) > MAX_SUMS:
            raise Refusal("a given file is larger than a release's")
    else:
        work = Path(tempfile.mkdtemp(prefix="scsdk-update-", dir=scratch_root))
        zip_bytes = get(DOWNLOAD_URL.format(tag=tag, name=zip_name), MAX_ZIP)
        sums = get(DOWNLOAD_URL.format(tag=tag, name=SUMS_NAME), MAX_SUMS)
        (work / zip_name).write_bytes(zip_bytes)
        (work / SUMS_NAME).write_bytes(sums)
        out("downloaded %s (%d bytes) and %s into %s" % (zip_name, len(zip_bytes), SUMS_NAME, work))

    want = parse_sums(sums, zip_name)
    got = sha256(zip_bytes)
    if got != want:
        raise Refusal("the ZIP's SHA-256 is %s, SHA256SUMS says %s" % (got[:12], want[:12]))
    members = read_members(zip_bytes, [e["from"] for e in files.values()] + [VERSION_FILE])
    version = parse_sdk_version(members[VERSION_FILE])
    if commit is None:
        commit = ls_remote(SDK_REPO, tag)
    if not HEX40.match(commit or ""):
        raise Refusal("the commit for %s is not a full commit id" % tag)

    new_bytes = {name: members[e["from"]] for name, e in files.items()}
    old_bytes = {}
    for name in files:
        try:
            old_bytes[name] = (folder / name).read_bytes()
        except FileNotFoundError:
            old_bytes[name] = None

    out("update: %s (%s) -> %s (%s); ZIP SHA-256 %s matches SHA256SUMS"
        % (sdk["tag"], sdk["commit"][:12], tag, commit[:12], got[:12]))
    out("SDK_VERSION.md: %s, schema %s, crates %s" % (version["game"], version["schema"], version["crates"]))
    protos = [n for n in files if n.endswith(".proto")]
    try:
        old_schema = parse_protos({n: (old_bytes[n] or b"").decode("utf-8") for n in protos})
        new_schema = parse_protos({n: new_bytes[n].decode("utf-8") for n in protos})
    except UnicodeDecodeError:
        raise Refusal("a proto is not UTF-8") from None
    except ProtoError as e:
        raise Refusal("the protos do not parse (%s): fix tools/scsdk.py's reader first" % e) from None
    lines = proto_diff(old_schema, new_schema)
    out("protos: %d change%s in messages, fields and enum values" % (len(lines), "" if len(lines) == 1 else "s"))
    for line in lines:
        out("  " + line)
    if not lines and any(old_bytes[n] != new_bytes[n] for n in protos):
        out("  (the bytes differ in comments or layout only)")
    catalog = [n for n in files if PurePosixPath(n).name == "fields.toml"]
    for n in catalog:
        try:
            flines, before, after = fields_diff(old_bytes[n] or b"", new_bytes[n])
        except ProtoError as e:
            raise Refusal(str(e)) from None
        out("%s: %d ids before, %d after, %d change%s" % (n, before, after, len(flines), "" if len(flines) == 1 else "s"))
        for line in flines:
            out("  " + line)
    for name in files:
        if old_bytes[name] is None:
            out("%s: not in this folder before" % name)
        elif old_bytes[name] != new_bytes[name] and name not in protos and name not in catalog:
            out("%s: changed" % name)

    cargo = folder / "bridge" / "Cargo.toml"
    cargo_new = None
    if cargo.exists():
        try:
            cargo_text = cargo.read_bytes().decode("utf-8")
            cargo_new = rewrite_revs(cargo_text, sdk["commit"], commit)
        except (UnicodeDecodeError, tomllib.TOMLDecodeError):
            raise Refusal("scsdk/bridge/Cargo.toml is not read") from None
        if cargo_new == cargo_text:
            cargo_new = None

    new_m = json.loads(json.dumps(m))
    new_m["sdk"].update(tag=tag, commit=commit, zip=zip_name, zip_sha256=got, **version)
    for name in files:
        new_m["files"][name]["sha256"] = sha256(new_bytes[name])
    manifest_bytes = render_manifest(new_m)

    changed = [n for n in files if old_bytes[n] != new_bytes[n]]
    if dry_run:
        out("dry run: nothing written (%d file%s would change%s)" % (
            len(changed), "" if len(changed) == 1 else "s", ", and the revs of bridge/Cargo.toml" if cargo_new else ""))
        return 0
    for name in changed:
        write_through_temp(folder / name, new_bytes[name])
    if cargo_new is not None:
        write_through_temp(cargo, cargo_new.encode("utf-8"))
    write_through_temp(folder / MANIFEST_NAME, manifest_bytes)
    out("written: %d file%s, %s%s" % (len(changed), "" if len(changed) == 1 else "s",
                                    "bridge/Cargo.toml's revs, " if cargo_new else "", MANIFEST_NAME))
    if cargo.exists():
        out("Next: refresh scsdk/bridge/Cargo.lock for the new commit (cargo update, in scsdk/bridge), "
            "then python tools/scsdk.py build and python tools/scsdk.py check")
    else:
        out("Next: python tools/scsdk.py check, then git diff scsdk/")
    return 0


# -- build ---------------------------------------------------------------------------------------

def running_processes():
    """Lower-case image names of the running processes. Windows: `tasklist`; elsewhere the game
    cannot run, so the list is empty. Raises OSError when the list cannot be read."""
    if sys.platform != "win32":
        return []
    done = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, timeout=30)
    if done.returncode != 0:
        raise OSError("tasklist exited %d" % done.returncode)
    text = done.stdout.decode("utf-8", "replace")
    return [row[0].lower() for row in csv.reader(io.StringIO(text)) if row]


BUILD_TIMEOUT = 1800                     # seconds for each cargo step (a cold build is a few minutes)
EXE_SUFFIX = ".exe" if sys.platform == "win32" else ""
PROGRAMS = ("scbridge", "scbridge-mock")
KEPT_LINES = 60                          # of cargo's with --progress, for the text of a failure

ODD_PATHS_FAIL = sys.platform == "win32"
PLAIN_PREFIX = "scsdk-build-"            # a plain folder's name: this and 16 hex digits, so no word of anyone's
PLAIN_NAME = re.compile(re.escape(PLAIN_PREFIX) + "[0-9a-f]{16}")
IN_USE = "in-use"                        # a file in it that its build holds open
DELETE_TRIES = 40                        # half a second apart: cargo's last programs, or the antivirus, let go


def default_target():
    """Cargo's build folder: outside the repo, kept between builds so that a rebuild is quick."""
    return Path(tempfile.gettempdir()) / "scsdk-bridge-target"


def default_cargo_home():
    return Path(os.environ.get("CARGO_HOME") or Path.home() / ".cargo")


def find_cargo(which, cargo_home):
    """`cargo` on PATH, else in `<CARGO_HOME>/bin` (rustup's place, for a process started before
    the install put it on PATH)."""
    found = which("cargo")
    if found:
        return found
    candidate = Path(cargo_home) / "bin" / ("cargo" + EXE_SUFFIX)
    return str(candidate) if candidate.is_file() else None


def tail(data, lines=30):
    text = (data or b"").decode("utf-8", "replace").replace("\r\n", "\n")
    return text.strip().split("\n")[-lines:]


def end_tree(started):
    """End a program this one started, with the programs it started (cargo's rustc and link)."""
    if started.poll() is None and sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(started.pid)], capture_output=True, timeout=30)
    if started.poll() is None:
        started.kill()


def run_held(args, capture_output=True, cwd=None, env=None, timeout=None):
    """`subprocess.run` with its output held back, but a program that takes too long, or that Ctrl+C stops, is
    ended with the programs it started: they would go on in cargo's folder."""
    with subprocess.Popen(args, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as started:
        try:
            out, err = started.communicate(timeout=timeout)
        except BaseException:
            end_tree(started)
            raise
    return subprocess.CompletedProcess(args, started.returncode, out, err)


def run_shown(args, cwd=None, env=None, timeout=None, out=print):
    """`subprocess.run` for a step of cargo's whose lines are printed as they come, each after `cargo: `.
    Both of its streams come as one; the last lines are kept as the result's `stdout`."""
    started = subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT)
    late = threading.Event()

    def stop():
        late.set()
        end_tree(started)

    timer = threading.Timer(timeout, stop)
    timer.daemon = True
    timer.start()
    kept = collections.deque(maxlen=KEPT_LINES)
    try:
        for line in started.stdout:
            kept.append(line)
            out("cargo: " + line.decode("utf-8", "replace").rstrip())
        code = started.wait()
    except BaseException:                # Ctrl+C above all: leave no cargo running
        end_tree(started)
        raise
    finally:
        timer.cancel()
        started.stdout.close()
    if late.is_set():
        raise subprocess.TimeoutExpired(args, timeout)
    return subprocess.CompletedProcess(args, code, b"".join(kept), b"")


# -- a plain folder for the build ----------------------------------------------------------------
#
# protoc on Windows reads its arguments in the PC's old code page and takes them for UTF-8: a folder with a letter
# outside ASCII "does not exist" for it (protoc 36.2, seen Dec 28 2026). It is given paths under the repo, under
# cargo's home and cargo's build folder (by the build script of CIG's sc-telemetry-proto) and under the temporary
# folder, and it looks for its own `include` beside itself. All of them sit under the user's name, so a build with
# such a letter in any of them runs in a new folder whose path has none. Rust stays where it is: it takes any path.

def is_plain(path):
    """True when a path is ASCII, as it is given and with its short names and links followed."""
    return str(path).isascii() and os.path.realpath(path).isascii()


def plain_bases():
    """Where a plain folder can be made, the first choice first: %ProgramData%, the system drive."""
    system = (os.environ.get("SystemDrive") or "C:") + "\\"
    return [Path(base) for base in (os.environ.get("ProgramData"), system) if base and is_plain(base)]


@contextlib.contextmanager
def plain_folder(out):
    """A new folder with a plain path, deleted at the end whatever happens; None when none can be made. Only this
    person and the PC's administrators get into it (mode 0o700, which Windows keeps since Python 3.12.4)."""
    path = held = None
    try:
        for base in plain_bases():
            path = base / (PLAIN_PREFIX + secrets.token_hex(8))
            try:
                path.mkdir(mode=0o700)
                held = open(path / IN_USE, "xb")
                break
            except OSError:
                delete_folder(path, tries=1)
        yield path if held else None
    finally:
        if held:
            held.close()
        if path and not delete_folder(path):
            out("scsdk build: %s could not be deleted: python tools/scsdk.py clean deletes it later" % path)


def delete_folder(path, tries=DELETE_TRIES):
    """Delete a folder and what is in it; False when something of it is left."""
    def once_more(function, name, _error):             # git keeps its objects read-only
        os.chmod(name, stat.S_IWRITE)
        function(name)

    whole = ("\\\\?\\" if sys.platform == "win32" else "") + str(path)     # its deepest paths may pass 260 characters
    for left in reversed(range(tries)):
        try:
            shutil.rmtree(whole, onexc=once_more)
        except OSError:
            if os.path.lexists(whole) and left:
                time.sleep(0.5)
                continue
        break
    return not os.path.lexists(whole)


def delete_cut_off():
    """Delete the plain folders of builds that were ended before they could. Gives those deleted and those that
    could not be; one that a build is using now, or that is another person's, is in neither."""
    gone, stuck = [], []
    for base in plain_bases():
        for path in sorted(base.glob(PLAIN_PREFIX + "*")):
            if not PLAIN_NAME.fullmatch(path.name) or path.is_symlink() or path.is_junction():
                continue
            try:
                (path / IN_USE).unlink(missing_ok=True)          # Windows refuses while its build holds it open
            except OSError:
                continue
            (gone if delete_folder(path) else stuck).append(path)
    return gone, stuck


def cmd_clean(out=print):
    gone, stuck = delete_cut_off()
    for path in gone:
        out("scsdk clean: %s deleted" % path)
    for path in stuck:
        out("scsdk clean: %s could not be deleted" % path)
    if not gone and not stuck:
        out("scsdk clean: no build left anything")
    return 1 if stuck else 0


def lay_out(plain, folder, cargo, cargo_home, protoc):
    """Copy into the plain folder what the build reads, and give its bridge folder and its environment."""
    shutil.copytree(folder, plain / "scsdk",
                    ignore=lambda where, names: {"bin"} if Path(where) == Path(folder) else set())
    for name in ("cargo", "temp"):
        (plain / name).mkdir()
    for name in ("config.toml", "config"):             # the person's own settings for cargo, such as a proxy
        if (Path(cargo_home) / name).is_file():
            shutil.copyfile(Path(cargo_home) / name, plain / "cargo" / name)
    temp = str(plain / "temp")
    env = {"CARGO_HOME": str(plain / "cargo"), "CARGO_TARGET_DIR": str(plain / "target"), "TEMP": temp, "TMP": temp,
           "PROTOC": plain_protoc(plain, protoc),
           # rustup's cargo looks for rustc in <CARGO_HOME>/bin, where there is none now, and then on PATH.
           "PATH": os.pathsep.join([str(Path(cargo).parent), os.environ.get("PATH", "")])}
    return plain / "scsdk" / "bridge", env


def plain_protoc(plain, protoc):
    """protoc for a build in the plain folder: a copy with its `include`, which it does not find itself under an
    odd path. One with a plain path, or with no `include` beside it (a shim), is used where it is."""
    real = Path(os.path.realpath(protoc))
    if is_plain(protoc):
        return str(protoc)
    for beside in (real.parent, real.parent.parent):
        if (beside / "include" / "google" / "protobuf").is_dir():
            copy = plain / "protoc" / real.relative_to(beside)
            copy.parent.mkdir(parents=True)
            shutil.copyfile(real, copy)
            shutil.copytree(beside / "include" / "google" / "protobuf",
                            plain / "protoc" / "include" / "google" / "protobuf")
            return str(copy)
    return str(protoc)


# -- build ---------------------------------------------------------------------------------------

def cmd_build(folder=SCSDK_DIR, processes=running_processes, which=shutil.which, out=print,
              runner=run_held, target=None, cargo_home=None, progress=False):
    """Build the bridge from source: the pins first, then `cargo build --release --locked`,
    `cargo test --release --locked`, the two programs copied into `bin/`, and `bin/build.json`
    last. Nothing is written into `bin/` unless every step passed. With `progress`, cargo's lines
    are printed as they come (`run_shown`). A path protoc cannot read moves it all into a plain folder."""
    try:
        running = set(processes())
    except (OSError, subprocess.SubprocessError) as e:
        out("scsdk build: cannot tell whether Star Citizen runs (%s): nothing built" % type(e).__name__)
        return 3
    if GAME_PROCESS in running:
        out("scsdk build: StarCitizen.exe runs, and nothing heavy runs beside the game: nothing built")
        return 3
    cargo_home = cargo_home or default_cargo_home()
    cargo = find_cargo(which, cargo_home)
    if cargo is None:
        out("scsdk build: cargo is not installed (Rust 1.88 or later, with protoc): nothing built")
        return 2
    protoc = os.environ.get("PROTOC") or which("protoc")
    if not protoc:
        out("scsdk build: protoc is not on PATH (or named by PROTOC): nothing built")
        return 2
    bridge = folder / "bridge"
    if not (bridge / "Cargo.toml").is_file():
        out("scsdk build: there is no bridge to build (scsdk/bridge/Cargo.toml): nothing built")
        return 2
    try:
        m = load_manifest(folder)
    except ValueError as e:
        out("MANIFEST %s %s" % (MANIFEST_NAME, e))
        return 1
    commit = m["sdk"]["commit"]
    # The copies first: build.rs compiles scsdk/proto/ into the program, so a proto that is not the
    # manifest's would build, and build.json would name the pin for a program made from other files
    # (review T1008, F4).
    faults = copy_faults(folder, m["files"])
    if faults:
        for line in faults:
            out(line)
        out("scsdk build: the copies of CIG's files are not the manifest's: nothing built")
        return 1
    faults = bridge_faults(bridge, commit)
    if faults:
        for line in faults:
            out(line)
        out("scsdk build: the bridge is not pinned to the manifest's commit: nothing built")
        return 1
    target = Path(target or os.environ.get("CARGO_TARGET_DIR") or default_target())
    env = dict(os.environ, CARGO_TARGET_DIR=str(target), PROTOC=str(protoc))
    places = (("the repo's folder", folder), ("cargo's home", cargo_home), ("the temporary folder", tempfile.gettempdir()),
              ("cargo's build folder", target), ("protoc's folder", protoc))
    odd = ", ".join(name for name, path in places if ODD_PATHS_FAIL and not is_plain(path))
    if not odd:
        built = run_cargo(cargo, bridge, target, env, which, runner, progress, out)
    else:
        delete_cut_off()
        with plain_folder(out) as plain:
            if plain is None:
                out("scsdk build: no plain folder could be made in %s, and protoc cannot read a letter in the path of: "
                    "%s: nothing built" % (" or ".join(map(str, plain_bases())), odd))
                return 1
            out("scsdk build: protoc cannot read a letter in the path of: %s. The build runs in %s, which is deleted "
                "at the end" % (odd, plain))
            try:
                bridge, moved = lay_out(plain, folder, cargo, cargo_home, protoc)
            except OSError as e:
                out("scsdk build: %s could not be filled (%s: %s): nothing built" % (plain, type(e).__name__, e))
                return 1
            env.update(moved)
            built = run_cargo(cargo, bridge, plain / "target", env, which, runner, progress, out)
    if built is None:
        return 1
    programs, rustc_version = built
    bin_dir = folder / "bin"
    for program, data in programs.items():
        # Always `.exe`: the name `check` and the Python side look for.
        write_through_temp(bin_dir / (program + ".exe"), data)
    record = {"sdk_commit": commit, "sha256": sha256(programs["scbridge"]),
              "mock_sha256": sha256(programs["scbridge-mock"]), "rustc": rustc_version,
              "built_unix_ms": int(time.time() * 1000)}
    write_through_temp(bin_dir / "build.json", (json.dumps(record, indent=2) + "\n").encode("utf-8"))
    out("scsdk build: scbridge.exe %d bytes, SHA-256 %s" % (len(programs["scbridge"]), record["sha256"]))
    return cmd_check(folder, out=out)


def run_cargo(cargo, bridge, target, env, which, runner, progress, out):
    """cargo's two steps: ({program: its bytes}, rustc's version), or None when one failed, which it says."""
    run_step = functools.partial(runner, capture_output=True)
    if progress:
        env["CARGO_TERM_COLOR"] = "never"              # the lines are read by a program
        run_step = functools.partial(run_shown, out=out)
    steps = (("build", [cargo, "build", "--release", "--locked"]),
             ("test", [cargo, "test", "--release", "--locked"]))
    for name, args in steps:
        out("scsdk build: cargo %s --release --locked ..." % name)
        try:
            done = run_step(args, cwd=str(bridge), env=env, timeout=BUILD_TIMEOUT)
        except (OSError, subprocess.SubprocessError) as e:
            out("scsdk build: cargo %s did not run (%s): nothing built" % (name, type(e).__name__))
            return None
        if done.returncode != 0:
            for line in tail(done.stdout) + tail(done.stderr):
                out("  " + line)
            out("scsdk build: cargo %s failed (exit %d): nothing built" % (name, done.returncode))
            return None
    built = {}
    for program in PROGRAMS:
        exe = target / "release" / (program + EXE_SUFFIX)
        try:
            built[program] = exe.read_bytes()
        except OSError:
            out("scsdk build: cargo made no %s: nothing built" % exe.name)
            return None
    rustc = Path(cargo).with_name("rustc" + EXE_SUFFIX)
    rustc = str(rustc) if rustc.is_file() else (which("rustc") or "rustc")
    try:
        version = runner([rustc, "--version"], capture_output=True, timeout=60)
        rustc_version = version.stdout.decode("utf-8", "replace").strip() if version.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        rustc_version = None
    return built, rustc_version


# -- main ----------------------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    texts = (("check", "compare the copies, the bridge's revs and its build with the pin; writes nothing"),
             ("status", "print the pin; with --online, the releases newer than it"),
             ("update", "take a new SDK release: check its sum, show what changed, rewrite the pin"),
             ("build", "build and test the bridge from source; refuses while the game runs"),
             ("clean", "delete the plain folder of a build that was ended from outside"))
    parsers = {}
    for name, text in texts:
        p = parsers[name] = sub.add_parser(name, help=text, description=text)
        p.add_argument("--dir", type=Path, default=SCSDK_DIR, help="the SDK folder (default: scsdk/)")
    parsers["status"].add_argument("--online", action="store_true",
                                   help="ask GitHub's release list (one anonymous GET)")
    u = parsers["update"]
    u.add_argument("--tag", required=True, help="the release's tag, sc-X.Y.Z")
    u.add_argument("--zip", type=Path, help="the release ZIP, already downloaded (with --sums)")
    u.add_argument("--sums", type=Path, help="the release's SHA256SUMS (with --zip)")
    u.add_argument("--commit", help="the commit the tag names (else asked with git ls-remote)")
    u.add_argument("--dry-run", action="store_true", help="print what would change, write nothing")
    parsers["build"].add_argument("--progress", action="store_true",
                                  help="print each line of cargo's as it comes, after 'cargo: '")
    args = ap.parse_args(argv)
    try:
        if args.command == "check":
            return cmd_check(args.dir)
        if args.command == "status":
            return cmd_status(args.dir, online=args.online)
        if args.command == "update":
            return cmd_update(args.dir, args.tag, args.zip, args.sums, args.commit, args.dry_run)
        if args.command == "clean":
            return cmd_clean()
        if hasattr(sys.stdout, "reconfigure"):         # cargo may print what this window cannot show
            sys.stdout.reconfigure(errors="replace")
        if args.progress:
            return cmd_build(args.dir, out=functools.partial(print, flush=True), progress=True)
        return cmd_build(args.dir)
    except Refusal as e:
        print("REFUSED: %s. Nothing was written." % e)
        return 1
    except OSError as e:
        print("ERROR: %s (%s)" % (type(e).__name__, e.strerror or "no text"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
