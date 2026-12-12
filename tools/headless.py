"""The one place a headless Edge or Chrome is started, for the dashboard's tests and the tools.

Why it exists: on 2026-12-05 the dashboard's headless test browsers made 129 failed Windows sign-ins
and locked the user's account 13 times (T345). A Chromium browser on a fresh profile folder asks
Windows whether the account's password is blank by trying a sign-in with an empty password
(`LogonUser` in `CheckBlankPasswordWithPrefs`). It skips that only when the folder's `Local State`
already holds an answer that is not older than the password. So `start` and `run` seed the profile
themselves before every launch, with an answer dated 2100 (`seed_profile`), read it back, and start
nothing when it does not hold (`NotSeeded`). They also build the command line themselves, with the
GPU off.

A guard stands behind the seed, on Windows only. Around launches it reads the account's
bad-password count (`NetUserGetInfo`, a read: no sign-in is ever attempted here). Nothing starts
unless the count is 0: a count that moved to anything but 0, or a locked account, writes a latch
file (`TRIPPED.json` in the state folder) that stops every later launch from every process until a
person removes it, on the user's word; an unreadable count, or one that is not 0 but has not moved
(an old failure, cleared by the next good sign-in), starts nothing and sets no latch. A browser
started without a fresh proof is a canary: it runs alone under a machine-wide lock for ten seconds
with the count read every half second, and only after it may browsers start freely, for ten
minutes. The worst case is one failed sign-in, nine short of a lockout.

The guard holds, watches and ends the process it started, so that process has to be the browser.
Every launch here (`start`, `run`, `prove`) therefore removes Windows' `__COMPAT_LAYER` from the
browser's environment (`_browser_env`): with it set (`RunAsInvoker`, seen inherited from VS Code on
2026-12-08, T473), Edge relaunches itself, and the process started exits with code 0 within half a
second while its child, the same command line plus `--edge-skip-compat-layer-relaunch`, is the
browser. A canary whose started process ends inside its hold, for that or any other reason, is no
canary: the hold still runs its full ten seconds with the count read (a browser it handed over to
may live on), then no proof is written and `CanaryEnded` is raised (T475).

    python tools/headless.py status
        The guard's state: count, lock flag, latch, proof. Starts nothing, writes nothing.
    python tools/headless.py prove <browser> [--hold 60] [--exit]
        One watched launch. Exit 0 PROVEN, 3 NOT PROVEN, 2 FAILED (latch set), 1 refused.

State folder: %LOCALAPPDATA%\\scdash\\testbrowser\\, or the folder SCDASH_TESTBROWSER_STATE names.
Standard library only. Tests: python tools/test_headless.py (they start no real browser).
"""
import argparse
import contextlib
import ctypes
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

__all__ = [
    "SEED_LAST_CHANGED", "SHARED_FLAGS", "ALWAYS_OFF", "CANARY_S", "PROOF_TTL_S", "OBSERVE_S",
    "LOCK_WAIT_S", "STATE_ENV", "seed_profile", "new_profile", "seed_ok", "command", "start", "run",
    "ended", "in_launch", "read_account", "status", "GuardTripped", "GuardUnavailable", "CanaryEnded",
    "NotSeeded", "ACCOUNT_READER",
]

SEED_LAST_CHANGED = "15746918400000000"     # 2100-01-01 UTC, microseconds since 1601-01-01 UTC, a JSON string
SHARED_FLAGS = ("--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check")
ALWAYS_OFF = ("msWindowTabManagerPublic",)  # Edge's Alt+Tab registration (T114); an unknown name is ignored by Chrome
CANARY_S, PROOF_TTL_S, OBSERVE_S, LOCK_WAIT_S = 10.0, 600.0, 600.0, 120.0
STATE_ENV = "SCDASH_TESTBROWSER_STATE"      # tests point the guard's state folder at a temp folder

# The seed's bytes, exactly: UTF-8, no BOM, no newline. The browser reads an int64 pref from a JSON
# string of digits; a JSON number reads as absent, and then it asks Windows again.
_SEED_BYTES = json.dumps({"password_manager": {"os_password_blank": False,
                                               "os_password_last_changed": SEED_LAST_CHANGED}},
                         separators=(",", ":")).encode("utf-8")
_CHECK_EVERY_S = 0.5            # the canary's and prove's reads of the count
_LOCK_TRY_S = 0.25              # how often a waiting start tries the canary lock
_UF_LOCKOUT = 0x10              # usri2_flags: the account is locked
# Switches that restate or undo the helper's own part of the command line (matched as name prefixes).
_FORBIDDEN = ("headless", "user-data-dir", "disable-features", "enable-gpu", "use-gl", "use-angle",
              "ignore-gpu-blocklist", "enable-gpu-rasterization")
_O_BINARY = getattr(os, "O_BINARY", 0)
# Windows' application-compatibility layer variable: Edge relaunches itself when it is set (T473, T475).
_COMPAT_ENV = "__COMPAT_LAYER"

# Seams. Tests replace them; nothing else should.
_WINDOWS = sys.platform == "win32"
_now = time.time                # wall clock, seconds: the records' times and every wait
_sleep = time.sleep


def _popen(cmd, **kw):
    return subprocess.Popen(cmd, **kw)


def _run(cmd, **kw):
    return subprocess.run(cmd, **kw)


class GuardTripped(RuntimeError):
    """The bad-password count rose, the account is locked, or the latch is set: nothing starts."""


class GuardUnavailable(RuntimeError):
    """The guard cannot do its job (count unreadable, or the canary lock not had): nothing starts."""


class CanaryEnded(GuardUnavailable):
    """The canary's started process ended inside its hold, so the guard held no browser to watch: the
    hold ran its full time with the count read, no proof was written, and the started process was
    reaped. A GuardUnavailable, so every caller that stops on one stops on this."""


class NotSeeded(RuntimeError):
    """The profile's Local State would make the browser try a sign-in: nothing was started."""


# ---------------------------------------------------------------------------------------------------
# The seed (R1, R2)

def _replace_bytes(path, data):
    """Write `data` to `path` through a temporary file and os.replace; raises on failure."""
    tmp = path.with_name(".%s.%d.%d.tmp" % (path.name, os.getpid(), threading.get_ident()))
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    finally:
        _unlink_quiet(tmp)


class _NotPlainJSON(ValueError):
    """A `Local State` holding NaN, Infinity or -Infinity, or a number too large for a float (it
    reads as infinity): Python's JSON parser takes them, JSON does not, and the seed would write them
    back as NaN or Infinity (review T648, item 3; T649)."""


def _no_constant(name):
    raise _NotPlainJSON("it holds %s, which JSON does not allow" % name)


def _finite(text):
    value = float(text)
    if not math.isfinite(value):
        raise _NotPlainJSON("it holds the number %s, too large to read back" % text[:40])
    return value


def _local_state(path):
    """The file `path` (a profile's `Local State`) as JSON, read strictly: raises OSError when it
    cannot be read, ValueError when it is not UTF-8 JSON (a BOM included), and _NotPlainJSON (a
    ValueError) when it holds NaN, Infinity or a number that reads as infinity. Every read of a
    `Local State` in this helper goes through it."""
    return json.loads(Path(path).read_bytes().decode("utf-8"), parse_constant=_no_constant, parse_float=_finite)


def _json_why(e):
    """The words in brackets after "cannot be read as JSON": the reason for _NotPlainJSON, else the
    error's kind (JSONDecodeError, UnicodeDecodeError, an OSError's)."""
    return str(e) if isinstance(e, _NotPlainJSON) else e.__class__.__name__


def seed_profile(path):
    """Make the folder `path` and, on Windows, seed it: `Local State` with
    password_manager.os_password_blank false and password_manager.os_password_last_changed the
    constant. A new file is exactly `_SEED_BYTES`; an existing one keeps every other key and gets the
    two set (the browser's own write-back is replaced). An existing file that is not a JSON object
    (NaN or Infinity in it included, `_local_state`), or a file that cannot be written, raises
    NotSeeded and leaves the file as it was. `First Run` is made empty when absent. Off
    Windows the folder is only made (the sign-in and its pref exist only in the Windows build).
    Returns the folder as a Path. `start` and `run` call it before every launch."""
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    if not _WINDOWS:
        return p
    ls = p / "Local State"
    if os.path.lexists(ls):
        try:
            doc = _local_state(ls)              # a BOM fails here: no guessing; NaN and Infinity too
        except (OSError, ValueError) as e:
            raise NotSeeded("headless: the profile's Local State %s cannot be read as JSON (%s); nothing was "
                            "started" % (ls, _json_why(e)))
        if not isinstance(doc, dict):
            raise NotSeeded("headless: the profile's Local State %s is not a JSON object; nothing was started" % ls)
        pm = doc.get("password_manager")
        if not isinstance(pm, dict):
            pm = doc["password_manager"] = {}
        pm["os_password_blank"] = False
        pm["os_password_last_changed"] = SEED_LAST_CHANGED
        try:
            data = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        except UnicodeEncodeError:              # a lone surrogate escaped in the file
            raise NotSeeded("headless: the profile's Local State %s holds text that cannot be written back as "
                            "UTF-8; nothing was started" % ls)
    else:
        data = _SEED_BYTES
    try:
        _replace_bytes(ls, data)
        with open(p / "First Run", "ab"):
            pass
    except OSError as e:
        raise NotSeeded("headless: the profile %s could not be seeded (%s); nothing was started" % (p, e))
    return p


def new_profile(prefix):
    """A new, empty temporary folder (`tempfile.mkdtemp(prefix=prefix)`), seeded. The caller removes it."""
    d = tempfile.mkdtemp(prefix=prefix)
    try:
        return seed_profile(d)
    except BaseException:
        shutil.rmtree(d, ignore_errors=True)
        raise


def seed_ok(path):
    """Do the two keys of the profile's `Local State` hold the seed? (bool, why not). The constant
    must be a JSON string (the browser reads a number as absent and asks Windows again), and
    os_password_blank must be false. Nothing else is asked: no date arithmetic."""
    try:
        doc = _local_state(Path(path) / "Local State")
    except (OSError, ValueError) as e:
        return False, "the profile's Local State cannot be read as JSON (%s)" % _json_why(e)
    pm = doc.get("password_manager") if isinstance(doc, dict) else None
    if not isinstance(pm, dict):
        return False, "the profile's Local State has no password_manager object"
    v = pm.get("os_password_last_changed")
    if not (isinstance(v, str) and v == SEED_LAST_CHANGED):
        return False, ("os_password_last_changed is %r, not the seed's string %r (the browser would ask Windows)"
                       % (v, SEED_LAST_CHANGED))
    if pm.get("os_password_blank") is not False:
        return False, "os_password_blank is %r, not false" % (pm.get("os_password_blank"),)
    return True, "the two keys hold the seed"


# ---------------------------------------------------------------------------------------------------
# The command line (R3, R4)

def _strings(seq, what):
    if isinstance(seq, (str, bytes)):
        raise TypeError("%s must be a sequence of strings, not one string: %r" % (what, seq))
    out = []
    for a in seq:
        a = os.fspath(a)
        if not isinstance(a, str):
            raise TypeError("%s holds a non-string: %r" % (what, a))
        out.append(a)
    return out


def _switch_name(arg):
    """The switch an argument sets, in lower case, or None for a plain argument. Chromium trims each
    argument, accepts `--`, `-` and (on Windows) `/` before a switch, and on Windows ignores its case."""
    arg = arg.strip()
    for pre in ("--", "-", "/"):
        if arg.startswith(pre):
            return arg[len(pre):].split("=", 1)[0].lower()
    return None


def command(browser, profile, args=(), disable_features=()):
    """The browser's command line: the shared flags, the profile, one merged `--disable-features`
    (ALWAYS_OFF first, then `disable_features`; names deduped, order kept; a comma-joined name is
    split), then `args`. Raises ValueError for an arg that restates or undoes the shared part."""
    args = _strings(args, "args")
    names = []
    for item in list(ALWAYS_OFF) + _strings(disable_features, "disable_features"):
        for n in item.split(","):
            n = n.strip()
            if n and n not in names:
                names.append(n)
    for a in args:
        name = _switch_name(a)
        if name is not None and name.startswith(_FORBIDDEN):
            raise ValueError("headless.command: %r restates or undoes the helper's own part of the command line "
                             "(headless, profile, features, GPU off); feature names go in disable_features=" % a)
    return ([os.fspath(browser), SHARED_FLAGS[0], "--user-data-dir=%s" % os.fspath(profile)]
            + list(SHARED_FLAGS[1:]) + ["--disable-features=%s" % ",".join(names)] + args)


def _no_override(kw):
    for k in ("executable", "shell"):
        if k in kw:
            raise ValueError("headless: %s= is not accepted; the helper runs the browser it was given, "
                             "with the command line it builds" % k)


# ---------------------------------------------------------------------------------------------------
# The account read (R5)

def read_account():
    """The bad-password count, the lock flag and the password age (whole seconds) of the user of this
    process's own token: {"bad": 0, "locked": False, "age_s": 697786}. NetUserGetInfo, level 2, no
    admin needed; no sign-in is attempted. None off Windows, on any failure, and when the structure
    read does not hold what it must (review T354 F3): its user name is the token's user, its
    units-per-week is 168, and the count is not 0xFFFFFFFF (Windows' "unknown")."""
    if not _WINDOWS:
        return None
    try:
        return _account_from(_read_user_info())
    except Exception:
        return None


def _account_from(info):
    """read_account's checks on the raw fields of _read_user_info."""
    if not isinstance(info, dict):
        return None
    user, name = info.get("token_user"), info.get("name")
    if not user or not isinstance(name, str) or name.casefold() != user.casefold():
        return None                     # Windows account names are compared without case
    if info.get("units_per_week") != 168 or info.get("bad") == 0xFFFFFFFF:
        return None
    return {"bad": int(info["bad"]), "locked": bool(info["flags"] & _UF_LOCKOUT), "age_s": int(info["age_s"])}


def _read_user_info():
    """The raw fields: the token's user (GetUserNameW) and, from NetUserGetInfo level 2 about that
    user, usri2_name, usri2_units_per_week, usri2_bad_pw_count, usri2_flags, usri2_password_age.
    None when a call fails."""
    from ctypes import wintypes as W

    class USER_INFO_2(ctypes.Structure):
        _fields_ = [("usri2_name", W.LPWSTR), ("usri2_password", W.LPWSTR), ("usri2_password_age", W.DWORD),
                    ("usri2_priv", W.DWORD), ("usri2_home_dir", W.LPWSTR), ("usri2_comment", W.LPWSTR),
                    ("usri2_flags", W.DWORD), ("usri2_script_path", W.LPWSTR), ("usri2_auth_flags", W.DWORD),
                    ("usri2_full_name", W.LPWSTR), ("usri2_usr_comment", W.LPWSTR), ("usri2_parms", W.LPWSTR),
                    ("usri2_workstations", W.LPWSTR), ("usri2_last_logon", W.DWORD),
                    ("usri2_last_logoff", W.DWORD), ("usri2_acct_expires", W.DWORD),
                    ("usri2_max_storage", W.DWORD), ("usri2_units_per_week", W.DWORD),
                    ("usri2_logon_hours", ctypes.POINTER(ctypes.c_ubyte)), ("usri2_bad_pw_count", W.DWORD),
                    ("usri2_num_logons", W.DWORD), ("usri2_logon_server", W.LPWSTR),
                    ("usri2_country_code", W.DWORD), ("usri2_code_page", W.DWORD)]

    advapi = ctypes.WinDLL("advapi32")
    advapi.GetUserNameW.argtypes = [W.LPWSTR, ctypes.POINTER(W.DWORD)]
    advapi.GetUserNameW.restype = W.BOOL
    size = W.DWORD(257)
    name = ctypes.create_unicode_buffer(size.value)
    if not advapi.GetUserNameW(name, ctypes.byref(size)) or not name.value:
        return None
    net = ctypes.WinDLL("netapi32")
    net.NetUserGetInfo.argtypes = [W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.POINTER(ctypes.c_void_p)]
    net.NetUserGetInfo.restype = W.DWORD
    net.NetApiBufferFree.argtypes = [ctypes.c_void_p]
    net.NetApiBufferFree.restype = W.DWORD
    buf = ctypes.c_void_p()
    if net.NetUserGetInfo(None, name.value, 2, ctypes.byref(buf)) != 0 or not buf.value:
        return None
    try:
        u = ctypes.cast(buf, ctypes.POINTER(USER_INFO_2)).contents
        return {"token_user": name.value, "name": u.usri2_name, "units_per_week": int(u.usri2_units_per_week),
                "bad": int(u.usri2_bad_pw_count), "flags": int(u.usri2_flags), "age_s": int(u.usri2_password_age)}
    finally:
        net.NetApiBufferFree(buf)


ACCOUNT_READER = read_account               # the one seam: tests replace it with a fake


# ---------------------------------------------------------------------------------------------------
# The guard (R6 to R10)

_proc_lock = threading.Lock()
_last_bad = None                            # this process's last count read
_tls = threading.local()


def _state_dir():
    env = os.environ.get(STATE_ENV)
    if env:
        return Path(env)
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / "AppData" / "Local") / "scdash" / "testbrowser"


def _unlink_quiet(p):
    try:
        os.unlink(p)
    except OSError:
        pass


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _when(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


def _write_soft(path, rec):
    """Best effort: through a temporary file and os.replace, a failed replace retried briefly, then
    given up (True when written)."""
    tmp = path.with_name(".%s.%d.%d.tmp" % (path.name, os.getpid(), threading.get_ident()))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_bytes(json.dumps(rec).encode("utf-8"))
    except OSError:
        _unlink_quiet(tmp)
        return False
    for _ in range(10):
        try:
            os.replace(tmp, path)
            return True
        except OSError:
            _sleep(0.05)
    _unlink_quiet(tmp)
    return False


def _is_count(v):
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def _valid_account(acc):
    return (isinstance(acc, dict) and _is_count(acc.get("bad")) and isinstance(acc.get("locked"), bool)
            and _is_count(acc.get("age_s")))


def _account():
    try:
        acc = ACCOUNT_READER()
    except Exception:
        acc = None
    if not _valid_account(acc):
        raise GuardUnavailable("Test-browser guard unavailable: the account's bad-password count could not be read "
                               "(got %r), so no headless browser was started. Tell your lead." % (acc,))
    return acc


def _refuse_if_latched(d):
    latch = d / "TRIPPED.json"
    try:
        os.lstat(latch)
    except FileNotFoundError:
        return
    except OSError as e:
        raise GuardUnavailable("Test-browser guard unavailable: the latch %s could not be looked at (%s), so no "
                               "headless browser was started. Tell your lead." % (latch, e))
    try:
        text = latch.read_text(encoding="utf-8", errors="replace").strip() or "(empty)"
    except OSError as e:
        text = "(unreadable: %s)" % e
    raise GuardTripped("Test-browser guard: the latch %s is set, so no headless browser starts from any process. "
                       "It reads: %s. Stop all browser work and tell your lead at once (a lead tells the user); only "
                       "a person removes the latch, on the user's word." % (latch, " ".join(text.split())))


def _trip(d, before, after, locked, where, browser):
    """Write the latch (exclusive create: an earlier latch is kept) and raise GuardTripped."""
    latch = d / "TRIPPED.json"
    rec = {"when": _when(_now()), "before": before, "after": after, "locked": locked, "where": where,
           "browser": os.fspath(browser) if browser is not None else None, "pid": os.getpid(),
           "cwd": os.getcwd(), "helper": str(Path(__file__).resolve())}
    fd = None
    try:
        d.mkdir(parents=True, exist_ok=True)    # a file in the way raises FileExistsError here: not a latch
        try:
            fd = os.open(latch, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_BINARY, 0o666)
        except FileExistsError:
            note = "The latch %s was already set by an earlier trip, which is kept." % latch
    except OSError as e:
        note = ("The latch %s COULD NOT BE WRITTEN (%s), so it does not stop other processes: say so to your "
                "lead." % (latch, e))
    if fd is not None:
        try:
            data = json.dumps(rec, indent=1).encode("utf-8")
            while data:
                data = data[os.write(fd, data):]
            note = "Latch written: %s." % latch
        except OSError as e:
            note = "Latch created but its text could not be written (%s): %s." % (e, latch)
        finally:
            os.close(fd)
    if after > before:
        seen = "the account's bad-password count rose from %d to %d" % (before, after)
    elif after < before:
        seen = ("the account's bad-password count fell from %d to %d, not to 0 (Windows starts the count again at "
                "1 when a bad password comes more than ten minutes after the last)" % (before, after))
    else:
        seen = "the account's bad-password count is %d" % after
    if locked:
        seen += ", and the account is LOCKED"
    raise GuardTripped("Test-browser guard tripped at %s (%s): %s. %s No headless browser starts until a person "
                       "removes the latch, on the user's word. A failed Windows sign-in was probably counted: stop "
                       "all browser work and tell your lead at once (a lead tells the user)."
                       % (rec["when"], where, seen, note))


def _shared_count(d):
    rec = _read_json(d / "counter.json")
    if not isinstance(rec, dict) or not _is_count(rec.get("bad")):
        return None
    at = rec.get("at")
    if isinstance(at, bool) or not isinstance(at, (int, float)):
        return None
    return rec["bad"] if _now() - at <= OBSERVE_S else None


def _check(where, browser=None):
    """One check (plan T350 §5.4, review T354 F1). The count v is compared with the last known one p:
    this process's last read, else counter.json's when at most OBSERVE_S old, else none. In order:
    latch -> GuardTripped; unreadable -> GuardUnavailable (no latch); lock flag -> trip; v == 0 ->
    clean (a good sign-in sets 0); v != 0 and v != p -> trip (a fall to a count that is not 0 too:
    Windows sets the count to 1, not up, on a bad password more than ten minutes after the last);
    v != 0 with p equal or none -> GuardUnavailable, no latch: an old failure is still counted and
    would hide the next one, so the guard works only from 0. Every read is recorded. Returns the
    account read, so no launch follows a check unless the count was 0."""
    global _last_bad
    d = _state_dir()
    _refuse_if_latched(d)
    acc = _account()
    v = acc["bad"]
    with _proc_lock:
        p = _last_bad if _last_bad is not None else _shared_count(d)
        _last_bad = v
    _write_soft(d / "counter.json", {"bad": v, "at": _now()})
    if acc["locked"]:
        _trip(d, v if p is None else p, v, True, where, browser)
    if v == 0:
        return acc
    if p is not None and v != p:
        _trip(d, p, v, False, where, browser)
    raise GuardUnavailable("Test-browser guard: no headless browser started (%s), because the account's "
                           "bad-password count is %d, not 0, %s. An earlier failed sign-in is still counted, and "
                           "a count that is not 0 would hide the next one, so the guard works only from 0. It "
                           "clears at the user's next good Windows sign-in (or unlock). No latch was set; tell "
                           "your lead." % (where, v, "the same as the last known value" if p is not None
                                           else "with no earlier value known"))


def _ready(profile, browser, where):
    """Before a launch: the check (so the count is 0), then the seed and its read-back."""
    acc = _check(where, browser)
    seed_profile(profile)
    ok, why = seed_ok(profile)
    if not ok:
        raise NotSeeded("headless: not started, the profile %s does not hold the seed: %s." % (profile, why))
    return acc


def _helper_sha256():
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def _browser_ident(browser):
    p = Path(browser).resolve()
    st = p.stat()
    return {"browser": str(p), "size": st.st_size, "mtime_ns": st.st_mtime_ns}


def _proof_why_not(rec, browser=None):
    """None when `rec` is a fresh proof (for `browser`, when given), else why it is not."""
    if not isinstance(rec, dict):
        return "no proof"
    at = rec.get("at")
    if isinstance(at, bool) or not isinstance(at, (int, float)):
        return "the proof has no time"
    age = _now() - at
    if not 0 <= age <= PROOF_TTL_S:
        return "the proof is %d s old (fresh for %d s)" % (age, PROOF_TTL_S)
    if rec.get("helper_sha256") != _helper_sha256():
        return "the proof was made by another version of headless.py"
    try:
        ident = _browser_ident(browser if browser is not None else rec.get("browser"))
    except (OSError, TypeError, ValueError):
        return "the browser file cannot be read"
    if any(rec.get(k) != ident[k] for k in ident):
        return "the proof is for another browser file (path, size or time differ)"
    return None


def _proof_fresh(d, browser):
    return _proof_why_not(_read_json(d / "proof.json"), browser) is None


def _write_proof(d, browser, held_s):
    try:
        rec = _browser_ident(browser)
    except OSError:
        return False
    rec.update(helper_sha256=_helper_sha256(), at=_now(), held_s=held_s)
    return _write_soft(d / "proof.json", rec)


@contextlib.contextmanager
def _canary_lock(d):
    """The machine-wide canary lock: an OS lock on the first byte of `canary.lock` (Windows drops it
    when the process dies), tried every 0.25 s for at most LOCK_WAIT_S, then GuardUnavailable."""
    import msvcrt
    path = d / "canary.lock"
    try:
        d.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_RDWR | os.O_CREAT | _O_BINARY, 0o666)
    except OSError as e:
        raise GuardUnavailable("Test-browser guard unavailable: the canary lock %s could not be opened (%s), so no "
                               "headless browser was started. Tell your lead." % (path, e))
    try:
        deadline = _now() + LOCK_WAIT_S
        while True:
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if _now() >= deadline:
                    raise GuardUnavailable("Test-browser guard unavailable: another process held the canary lock %s "
                                           "for %d s, so no headless browser was started. Tell your lead."
                                           % (path, LOCK_WAIT_S))
                _sleep(_LOCK_TRY_S)
    except BaseException:
        os.close(fd)
        raise
    try:
        yield
    finally:
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        os.close(fd)


def in_launch():
    """True only while this thread is inside the helper's own Popen / run call."""
    return getattr(_tls, "depth", 0) > 0


def _browser_env(env=None):
    """The environment for a browser: `env` (None: this process's own, which a launch would inherit)
    without `__COMPAT_LAYER`, its name matched in any case (Windows ignores the case of a variable's
    name). None when there is nothing to remove, so the launch is left exactly as the caller made it.
    Why: with the variable set Edge relaunches itself, and the process started is not the browser
    (the module's docstring)."""
    src = os.environ if env is None else env
    if not any(isinstance(k, str) and k.upper() == _COMPAT_ENV for k in src):
        return None
    return {k: v for k, v in src.items() if not (isinstance(k, str) and k.upper() == _COMPAT_ENV)}


def _launch(fn, cmd, kw):
    """Every launch of a browser goes through here: `__COMPAT_LAYER` is taken out of its environment
    (`_browser_env`), and `in_launch()` is true for the call."""
    env = _browser_env(kw.get("env"))
    if env is not None:
        kw = dict(kw, env=env)
    _tls.depth = getattr(_tls, "depth", 0) + 1
    try:
        return fn(cmd, **kw)
    finally:
        _tls.depth -= 1


def _kill(proc):
    try:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=10)
    except Exception:
        pass


def _hold(proc, browser, seconds):
    """Watch a just-started canary for `seconds`: the count every 0.5 s and once at the end, the whole
    time even when the started process has ended (a browser it relaunched as, or handed over to, may
    still run). Returns None when no check raised and the started process still runs at the end;
    else (its exit code, seconds after the start it was first seen ended)."""
    t0 = _now()
    gone = None

    def look():
        code = proc.poll()
        return None if code is None else (code, _now() - t0)

    while True:
        gone = gone or look()
        left = seconds - (_now() - t0)
        if left <= 0:
            break
        _sleep(min(_CHECK_EVERY_S, left))
        _check("canary hold", browser)
    _check("canary end", browser)
    return gone or look()


def start(browser, profile, args=(), disable_features=(), **popen_kw):
    """Start a browser that stays up (for DevTools) on the folder `profile`; returns the Popen.
    On Windows: checked first (no launch unless the count is 0), then the profile is seeded and read
    back; without a fresh proof it is the canary: alone under the lock, held CANARY_S with the count read every 0.5 s, and the proof written only when
    every check passed and the browser still runs. Anything else inside the hold (a rise, an
    unreadable count, the latch, an interrupt, any error) kills the browser and waits for it, drops
    the lock, writes no proof, and the error goes on. A started process that ends by itself inside
    the hold is no canary: the hold still runs its full time with the count read, then it is reaped,
    the lock dropped, no proof written, and `CanaryEnded` raised with its exit code and when it
    ended. Every launch leaves `__COMPAT_LAYER` out of the browser's environment (`_launch`). Call
    `ended()` after the browser has exited."""
    cmd = command(browser, profile, args, disable_features)
    _no_override(popen_kw)
    if not _WINDOWS:
        return _launch(_popen, cmd, popen_kw)
    d = _state_dir()
    _ready(profile, browser, "before start")
    if _proof_fresh(d, browser):
        return _launch(_popen, cmd, popen_kw)
    with _canary_lock(d):
        _ready(profile, browser, "before start, lock had")
        if _proof_fresh(d, browser):            # another process proved it while this one waited
            return _launch(_popen, cmd, popen_kw)
        proc = _launch(_popen, cmd, popen_kw)
        try:
            gone = _hold(proc, browser, CANARY_S)
            if gone is not None:                # ended by itself: _kill below only reaps it
                raise CanaryEnded(
                    "Test-browser guard: the canary's started process (pid %s) ended %.1f s into its %g s hold, "
                    "with exit code %s, so the guard held no browser to watch. The count was read for the whole "
                    "hold; no proof was written, and this start is refused. A browser that relaunched itself or "
                    "handed its window to another running from the profile would run on unwatched. Tell your lead."
                    % (getattr(proc, "pid", "?"), gone[1], CANARY_S, gone[0]))
            _write_proof(d, browser, CANARY_S)  # a failed replace is ignored; anything raised ends it
        except BaseException:
            _kill(proc)
            raise
        return proc


def _run_checked(cmd, kw, browser):
    try:
        return _launch(_run, cmd, kw)
    finally:
        _check("after run", browser)


def run(browser, profile, args=(), disable_features=(), timeout=180, **run_kw):
    """Run a browser to its exit (`--screenshot`, `--dump-dom`) on the folder `profile`; returns the
    CompletedProcess. On Windows: checked before (no launch unless the count is 0) and after, the
    profile seeded and read back first; without a fresh proof it runs under the canary lock, one at
    a time, and writes no proof."""
    cmd = command(browser, profile, args, disable_features)
    _no_override(run_kw)
    kw = dict(run_kw, timeout=timeout)
    if not _WINDOWS:
        return _launch(_run, cmd, kw)
    d = _state_dir()
    _ready(profile, browser, "before run")
    if not _proof_fresh(d, browser):
        with _canary_lock(d):
            _ready(profile, browser, "before run, lock had")
            if not _proof_fresh(d, browser):
                return _run_checked(cmd, kw, browser)
    return _run_checked(cmd, kw, browser)


def ended():
    """One check, after a browser from `start` has exited (raises like any check)."""
    if _WINDOWS:
        _check("ended")


# ---------------------------------------------------------------------------------------------------
# Status and the command line (R13)

def status():
    """The guard's state, read only: nothing is started or written, not even the state folder."""
    d = _state_dir()
    st = {"guard": _WINDOWS, "state_dir": str(d), "state_dir_exists": d.is_dir(), "account": None,
          "latch": None, "counter": None, "proof": None}
    if _WINDOWS:
        try:
            acc = ACCOUNT_READER()
        except Exception:
            acc = None
        st["account"] = acc if _valid_account(acc) else None
    latch = d / "TRIPPED.json"
    if os.path.lexists(latch):
        try:
            text = latch.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            text = "(unreadable: %s)" % e
        st["latch"] = {"path": str(latch), "text": text}
    rec = _read_json(d / "counter.json")
    if isinstance(rec, dict):
        st["counter"] = rec
    rec = _read_json(d / "proof.json")
    if isinstance(rec, dict):
        rec = dict(rec, fresh_why_not=_proof_why_not(rec))
        st["proof"] = rec
    return st


def _print_status(st, out=print):
    out("Test-browser guard (tools/headless.py): %s" % ("on" if st["guard"] else "off: not Windows, no guard and no seed"))
    out("  state folder: %s (%s)" % (st["state_dir"], "exists" if st["state_dir_exists"] else "not made yet"))
    if st["guard"]:
        acc = st["account"]
        out("  account:      %s" % ("UNREADABLE: no browser would start" if acc is None else
                                    "bad-password count %d, %s, password age %d s"
                                    % (acc["bad"], "LOCKED" if acc["locked"] else "not locked", acc["age_s"])))
        if acc is not None and acc["bad"] != 0:
            out("                no headless browser starts until the count is 0 again (the user's next good "
                "Windows sign-in clears it)")
    lt = st["latch"]
    out("  latch:        %s" % ("none" if lt is None else "SET, %s: %s" % (lt["path"], " ".join(lt["text"].split()))))
    c = st["counter"]
    if c and isinstance(c.get("at"), (int, float)):
        out("  last count:   %s, read %s (%d s ago)" % (c.get("bad"), _when(c["at"]), _now() - c["at"]))
    else:
        out("  last count:   none recorded")
    p = st["proof"]
    if p and isinstance(p.get("at"), (int, float)):
        out("  proof:        %s, %s (%d s ago), held %s s: %s" % (p.get("browser"), _when(p["at"]), _now() - p["at"],
                                                              p.get("held_s"), p["fresh_why_not"] or "fresh"))
    else:
        out("  proof:        none")


def _pref_value(profile):
    """The profile's os_password_last_changed string, or None when it cannot be read as one."""
    try:
        doc = _local_state(Path(profile) / "Local State")
    except (OSError, ValueError):
        return None
    pm = doc.get("password_manager") if isinstance(doc, dict) else None
    v = pm.get("os_password_last_changed") if isinstance(pm, dict) else None
    return v if isinstance(v, str) else None


def _remove(path):
    for _ in range(10):
        try:
            shutil.rmtree(path)
            return
        except FileNotFoundError:
            return
        except OSError:
            _sleep(0.5)
    shutil.rmtree(path, ignore_errors=True)


def _prove(browser, hold=60.0, to_exit=False, out=print):
    """The proof launch (plan T350 §9). Raises GuardTripped / GuardUnavailable / NotSeeded when it
    refuses before a launch; returns 0 PROVEN, 3 NOT PROVEN, 2 FAILED."""
    if not _WINDOWS:
        raise GuardUnavailable("prove is for Windows: the blank-password sign-in, its pref and the guard exist only there")
    d = _state_dir()
    _check("prove, before the lock", browser)
    with _canary_lock(d):
        acc = _check("prove, lock had", browser)
        before = acc["bad"]
        out("count before: %d (lock flag %s)" % (before, "set" if acc["locked"] else "clear"))
        prof = new_profile("scdash-prove-")
        try:
            ok, why = seed_ok(prof)
            if not ok:
                raise NotSeeded("headless prove: the new profile is not seeded: %s" % why)
            extra = ["--dump-dom", "about:blank"] if to_exit else ["--remote-debugging-port=0", "about:blank"]
            cmd = command(browser, prof, extra)
            out("starting: %s" % subprocess.list2cmdline(cmd))
            t0 = _now()
            proc = _launch(_popen, cmd, {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL})
            seen = None                     # (seconds after the start, the value) of the write-back
            tripped = None
            try:
                while True:
                    if to_exit and proc.poll() is not None:
                        out("the browser exited by itself after %.1f s" % (_now() - t0))
                        break
                    left = hold - (_now() - t0)
                    if left <= 0:
                        break
                    _sleep(min(_CHECK_EVERY_S, left))
                    _check("prove hold", browser)
                    v = _pref_value(prof)
                    if seen is None and v is not None and v != SEED_LAST_CHANGED:
                        seen = (_now() - t0, v)
                        out("write-back seen %.1f s after the start, at %s: %r" % (seen[0], _when(_now()), v))
            except GuardTripped as e:
                tripped = e
            except GuardUnavailable as e:
                out("STOPPED: the count could not be read during the hold; the proof browser had been started "
                    "and was killed. No verdict.")
                raise GuardUnavailable("Test-browser guard unavailable during the proof launch: the account's "
                                       "bad-password count could not be read in the hold, so the proof browser "
                                       "that had been started was killed, with no verdict. Tell your lead.") from e
            finally:
                _kill(proc)
            if tripped is None:
                try:
                    acc = _check("prove end", browser)
                except GuardTripped as e:
                    tripped = e
            v = _pref_value(prof)
            if tripped is None and seen is None and v is not None and v != SEED_LAST_CHANGED:
                seen = (_now() - t0, v)
                out("write-back seen after the browser was stopped: %s" % v)
        finally:
            _remove(prof)
        if tripped is not None:
            out("FAILED: the bad-password count rose or the account locked during the launch; the browser was "
                "stopped. %s" % tripped)
            return 2
        out("count after: %d" % acc["bad"])
        if seen is not None:
            if not to_exit:
                _write_proof(d, browser, hold)
            out("PROVEN: the browser replaced the seed's os_password_last_changed (%.1f s after the start) and the "
                "bad-password count stayed at %d: the check ran and the seed answered it.%s"
                % (seen[0], before, "" if to_exit else " Proof recorded in proof.json."))
            return 0
        out("NOT PROVEN: the bad-password count stayed at %d, but the browser was not seen to replace the seed's "
            "value, so the check was not seen to run." % before)
        return 3


class _Parser(argparse.ArgumentParser):
    def error(self, message):           # a usage error is a refusal (1), not argparse's 2 (= FAILED)
        self.print_usage(sys.stderr)
        self.exit(1, "%s: error: %s\n" % (self.prog, message))


def _main(argv=None, out=print):
    ap = _Parser(prog="headless.py", description="The test-browser guard: state, and the proof launch.")
    sub = ap.add_subparsers(dest="cmd", metavar="{status,prove}")
    sub.required = True
    sub.add_parser("status", help="print the guard's state; starts nothing, writes nothing")
    p = sub.add_parser("prove", help="one watched launch of a seeded browser (exit 0 PROVEN, 3 NOT PROVEN, "
                                     "2 FAILED, 1 refused)")
    p.add_argument("browser", help="path of msedge.exe or chrome.exe")
    p.add_argument("--hold", type=float, default=60.0, help="seconds to watch (a cap with --exit; default 60)")
    p.add_argument("--exit", dest="to_exit", action="store_true",
                   help="a run-to-exit launch (--dump-dom about:blank) instead; no proof record")
    a = ap.parse_args(argv)
    if a.cmd == "status":
        _print_status(status(), out)
        return 0
    if not (a.hold > 0 and math.isfinite(a.hold)):
        out("REFUSED: --hold must be a number of seconds above 0")
        return 1
    try:
        return _prove(a.browser, a.hold, a.to_exit, out)
    except (GuardTripped, GuardUnavailable, NotSeeded, ValueError, OSError) as e:
        out("REFUSED: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(_main())
