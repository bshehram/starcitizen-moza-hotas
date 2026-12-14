"""The machine's one hold on the AB6 (plan T693 section 13.18, L1 and L7): whoever holds it may have
the real base open for sending, and nobody else on the machine, whatever tree its code runs from.

MOZA's SDK lets two programs open the base at once on this PC (plan 13.18, fact J4), and the data
folder's lock (`ffb/data/lock`, R10) holds only the programs that share a data folder. So the hold
is one file for the whole machine, outside every checkout: `path()`, read from the environment at
the call and from nothing else (not this file's place, not the working directory). Its first byte is
locked without blocking, as R10's lock is (`msvcrt.locking` with `LK_NBLCK` on Windows,
`fcntl.flock` elsewhere), so the system frees it when its holder ends, however it ends.

- `take(what)` makes the folder, opens the file and locks it: a `Hold` (`release()`, idempotent, and
  a context manager), `Held` when another holder has it (a second handle in the same process
  included), `Unusable` when the folder or the file cannot be made or opened. After the take it
  writes a note beside the lock file, best effort: `hold.json` for `hold.lock`,
  `{"pid": 4242, "what": "bench", "since": "2026-12-13 20:40:07"}` (local time). The note is for a
  refusal's words only and is never trusted: with the lock free, a note left by a killed holder
  means nothing. `release()` removes it before it unlocks (so an old holder never removes a new
  holder's note), and a take first removes any `hold.json.<pid>.tmp` a killed holder left.
- `held()` answers whether a take would be refused now (taken and given back at once, touching no
  note); a hold file that cannot be used counts as held (it fails closed). `note()` reads the note,
  at most NOTE_MAX bytes of it.
- **Tests never meet the machine's file** (L7): with `SCFFB_TEST` "1" and no `SCFFB_HOLD`, `path()`
  raises, and `ffb/tests/scffb_testlib.py` names a file in a temporary folder of its own process.

Standard library only; nothing else of the package is imported here. `moza.MozaBase` takes the hold
in its `open()` before the DLL is loaded and gives it back in its `close()` after the SDK's end.
"""
import json
import os
import time
from pathlib import Path

ENV_FILE = "SCFFB_HOLD"         # the hold file, when set and not empty (a test's, or another place)
ENV_TEST = "SCFFB_TEST"         # "1": the tests' fence (R19); then ENV_FILE must be set
FOLDER = "scffb"
NAME = "hold.lock"
NOTE_MAX = 4096                 # bytes of the note read at most; a longer note reads as None


class Held(Exception):
    """Another holder has the hold. `note` is its note's dict, or None (missing or not JSON)."""

    def __init__(self, note=None):
        super().__init__("the hold is held")
        self.note = note


class Unusable(Exception):
    """The hold's folder or file cannot be made or opened, or its path is not absolute."""


def _absolute(value):
    """`value` as a Path when it is a non-empty absolute path, else None (an XDG rule: a relative
    value is invalid and ignored)."""
    if not value:
        return None
    p = Path(value)
    return p if p.is_absolute() else None


def path(env=None):
    """The hold file. `env` defaults to os.environ, read at the call. SCFFB_HOLD when set and not
    empty; otherwise, with SCFFB_TEST "1", RuntimeError (a test must name its own file); otherwise
    on Windows %LOCALAPPDATA%\\scffb\\hold.lock (the user's AppData\\Local when the variable is
    missing, empty or relative), elsewhere $XDG_STATE_HOME/scffb/hold.lock (~/.local/state likewise).
    """
    env = os.environ if env is None else env
    given = env.get(ENV_FILE)
    if given:
        return Path(given)
    if env.get(ENV_TEST) == "1":
        raise RuntimeError("a test must name its own hold file (SCFFB_HOLD)")
    if os.name == "nt":
        root = _absolute(env.get("LOCALAPPDATA")) or Path.home() / "AppData" / "Local"
    else:
        root = _absolute(env.get("XDG_STATE_HOME")) or Path.home() / ".local" / "state"
    return root / FOLDER / NAME


def _file(p):
    return path() if p is None else Path(p)


def _note_path(p):
    """The note beside the lock file (its stem with ".json"), or None when that is the lock file."""
    n = p.with_suffix(".json")
    return None if n == p else n


def _lock(fh):
    fh.seek(0)
    if os.name == "nt":
        import msvcrt
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(fh):
    try:
        fh.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass
    finally:
        try:
            fh.close()
        except OSError:
            pass


def _open_locked(p, tries, wait):
    """The file at `p` open and locked: Unusable when it cannot be opened, Held when every one of
    `tries` attempts, `wait` s apart, is refused."""
    if not p.is_absolute():
        raise Unusable("the hold file's path is not absolute")
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        fh = open(str(p), "a+b")
    except OSError:
        raise Unusable("the hold file cannot be made or opened") from None
    tries = max(1, int(tries))
    for i in range(tries):
        try:
            _lock(fh)
            return fh
        except OSError:
            if i + 1 < tries:
                time.sleep(wait)
    try:
        fh.close()
    except OSError:
        pass
    raise Held(note(p))


def _write_note(p, what):
    """The note, through a temporary file beside it; a failure is ignored."""
    n = _note_path(p)
    if n is None:
        return
    tmp = n.with_name("%s.%d.tmp" % (n.name, os.getpid()))
    try:
        text = json.dumps({"pid": os.getpid(), "what": str(what),
                           "since": time.strftime("%Y-%m-%d %H:%M:%S")})
        with open(str(tmp), "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(str(tmp), str(n))
    except (OSError, ValueError, TypeError):
        try:
            os.unlink(str(tmp))
        except OSError:
            pass


def _sweep_notes(p):
    """Remove the note's temporary files (`hold.json.<pid>.tmp`) a killed holder left. Run only
    while the lock is held, when no other process can be writing one; failures are ignored."""
    n = _note_path(p)
    if n is None:
        return
    prefix = n.name + "."
    try:
        names = os.listdir(str(n.parent))
    except OSError:
        return
    for name in names:
        middle = name[len(prefix):-len(".tmp")] if name.endswith(".tmp") else ""
        if name.startswith(prefix) and middle.isdigit():
            try:
                os.unlink(str(n.parent / name))
            except OSError:
                pass


def _remove_note(p):
    n = _note_path(p)
    if n is None:
        return
    try:
        os.unlink(str(n))
    except OSError:
        pass


class Hold:
    """A taken hold: `release()` removes the note, unlocks and closes; idempotent."""

    def __init__(self, fh, file, what):
        self._fh, self.path, self.what = fh, file, what

    @property
    def taken(self):
        return self._fh is not None

    def release(self):
        fh, self._fh = self._fh, None
        if fh is None:
            return
        try:
            _remove_note(self.path)
        finally:
            _unlock(fh)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.release()
        return False


def take(what, path=None, tries=3, wait=0.05):
    """The hold for `what` (one word: "service", "bench"), on `path` or `path()`. Raises Held or
    Unusable (and path()'s RuntimeError under the tests' fence with no file named)."""
    p = _file(path)
    fh = _open_locked(p, tries, wait)
    _sweep_notes(p)
    _write_note(p, what)
    return Hold(fh, p, what)


def held(path=None):
    """True when a take would be refused now: the lock taken once and given back at once, no note
    written or removed. A hold file that cannot be used counts as held."""
    p = _file(path)
    try:
        fh = _open_locked(p, 1, 0)
    except (Held, Unusable):
        return True
    _unlock(fh)
    return False


def note(path=None):
    """The note's dict, or None when it is missing, unreadable, longer than NOTE_MAX bytes (only
    that much is read) or not a JSON object."""
    n = _note_path(_file(path))
    if n is None:
        return None
    try:
        with open(str(n), "rb") as fh:
            raw = fh.read(NOTE_MAX + 1)
    except OSError:
        return None
    if len(raw) > NOTE_MAX:
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None
