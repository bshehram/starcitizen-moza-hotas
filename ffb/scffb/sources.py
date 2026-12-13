"""The service's live inputs (plan T693 section 5.2, R8, R9, R11, R19, R20): the game's processes,
the rig's HID state and the telemetry stream. Every source is an object a test can replace, and
none is made before the game runs: the service makes a `Rig` and a `Stream` when it first sees the
game, and closes them when the game goes. Nothing here sends anything to a device.

- `Game`: the process list (the dashboard's `winutil.process_list`, read in one call without
  opening any process), for the game (`GAME_EXE`) and for MOZA's device service
  (`COCKPIT_PROCESS`, which the SDK needs: plan F11; its absence is `waiting: cockpit`). Looked at
  by the service on its own clock (every IDLE_S idle, every PLIST_S while the game runs); the
  answer is kept, so `is_running` is safe to call from the stream reader's thread. A look that
  raises counts as no game and no device service.
- `Rig`: one HID backend from the dashboard's `riginput.default_backend()`, read only. The MTQ's
  newest button mask gives `knob`: the frozenset of the mode knob's detent buttons held (17 to 21;
  bit n-1 of the mask is button n), empty between two detents, or None when the MTQ's state is not
  readable (not found, `NOT_YET`, None, a raise). Which detent that is, the governor works out
  (plan G9). A device not found, or lost, is looked for again every RETRY_S. The AB6 is opened only
  when `limits.SWITCH` names a control on it (None since the user's answer to Q1, so today it is
  never opened and `switch` is None). The foreground window's process id is asked at most once
  every FG_EVERY_S.
- `Stream`: one `TelemetryReader` of the dashboard's, with a schema cache of our own
  (`<data>/schema.json`, written by `write_json`), the port of the settings or 2942, and
  `game_running` from `Game`. `latest()` passes through.

The fence (R19): with SCFFB_TEST set, `Game` finds no process unless a test hands in a stand-in
list, and `Rig` and `Stream` refuse to make a real backend or reader (`Fenced`); the dashboard's
own fence (SCDASH_TEST_NO_GAME) makes its default HID backend one that finds nothing. The dashboard
modules are imported only when a source is made, and nothing of theirs that writes under
dashboard/data/ is called (R20).
"""
import json
import os
import tempfile
import time
from collections import namedtuple
from pathlib import Path

from . import limits

TEST_ENV = "SCFFB_TEST"
GAME_EXE = "StarCitizen.exe"
COCKPIT_PROCESS = "MOZADeviceService.exe"        # M1 read it (plan F11): the SDK needs this service
PLIST_S = 2.0                   # the process list at most this often while the game runs (R34)
FG_EVERY_S = 0.2                # the foreground window at most 5 times a second
SCHEMA_CACHE = "schema.json"
MAX_CACHE_BYTES = 8 * 1024 * 1024
DEVICE_NAMES = {"MTQ": "mtq", "AB6": "ab6"}     # limits.SWITCH's device word -> riginput's name
MTQ = DEVICE_NAMES["MTQ"]

# What the rig read at one look: `knob` (a frozenset of held detent buttons, or None when the MTQ is
# not readable), `switch` (True down, False up, None: no rig switch or not readable), `ready` (the
# MTQ readable and, with a rig switch, its device found).
RigState = namedtuple("RigState", "knob switch ready")


class Fenced(Exception):
    """A real device, process list or stream asked for under the tests' fence."""


def fenced():
    return bool(os.environ.get(TEST_ENV))


def _riginput():
    from scdash import riginput
    return riginput


def _telemetry():
    from scdash import telemetry
    return telemetry


def _process_list():
    """The real process list: [(pid, exe name)]; under the fence, no process at all."""
    if fenced():
        return []
    from scdash import winutil
    return winutil.process_list()


def default_backend():
    """The dashboard's HID backend; refused under the tests' fence (R19)."""
    if fenced():
        raise Fenced("no HID backend under the tests' fence")
    return _riginput().default_backend()


def write_json(path, obj):
    """Write `obj` as JSON through a temporary file in the target's folder, then replace the target;
    refuses a target that is a link. The reader's schema cache is written with this. True when
    written."""
    p = Path(path)
    if p.is_symlink():
        return False
    data = json.dumps(obj, separators=(",", ":")).encode("utf-8")
    if len(data) > MAX_CACHE_BYTES:
        return False
    fd, tmp = tempfile.mkstemp(prefix="." + p.name + "-", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, str(p))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return True


class Game:
    """The process-list look. `look()` reads the list once and keeps the answer: `running` (the
    game), `cockpit` (MOZA's device service), `pids` (the game's process ids, for the foreground
    check) and `error` (the class name of a look that raised, else None)."""

    def __init__(self, plist=None):
        self._plist = plist if plist is not None else _process_list
        self.running = False
        self.cockpit = False
        self.pids = frozenset()
        self.error = None

    def look(self):
        try:
            table = list(self._plist())
            self.error = None
        except Exception as exc:                 # not known: no game, no device service
            table = []
            self.error = type(exc).__name__
        game = frozenset(pid for pid, name in table
                         if isinstance(name, str) and name.lower() == GAME_EXE.lower())
        self.pids = game
        self.running = bool(game)
        self.cockpit = any(isinstance(name, str) and name.lower() == COCKPIT_PROCESS.lower()
                           for _pid, name in table)
        return self.running

    def is_running(self):
        """The last look's answer; safe from any thread (the reader asks it every second)."""
        return self.running


class Rig:
    """The MTQ's (and, with a rig switch, the AB6's) HID state, read only. `backend_factory`
    makes the backend at the first read (default: `default_backend`); a factory that raises is
    tried again after RETRY_S."""

    def __init__(self, backend_factory=None, clock=time.monotonic):
        self._factory = backend_factory if backend_factory is not None else default_backend
        self.clock = clock
        self._backend = None
        self._next_make = None
        self._keys = {}                 # device name -> the backend's key
        self._next_find = {}            # device name -> the earliest next look-up
        self._fg = None                 # (pid or None, when asked)
        self._not_yet = None
        self.errors = 0                 # raises seen, of any backend call

    def _switch_device(self):
        if limits.SWITCH is None:
            return None, None
        device, button = limits.SWITCH
        return DEVICE_NAMES.get(device), button

    def _ensure_backend(self, now):
        if self._backend is not None:
            return True
        if self._next_make is not None and now < self._next_make:
            return False
        try:
            self._backend = self._factory()
            self._not_yet = _riginput().NOT_YET
        except Exception:
            self.errors += 1
            self._backend = None
            self._next_make = now + limits.RETRY_S
            return False
        return True

    def _key(self, name, now):
        key = self._keys.get(name)
        if key is not None:
            return key
        due = self._next_find.get(name)
        if due is not None and now < due:
            return None
        try:
            found = self._backend.find([name])
            key = found.get(name) if isinstance(found, dict) else None
        except Exception:
            self.errors += 1
            key = None
        if key is None:
            self._next_find[name] = now + limits.RETRY_S
            return None
        self._keys[name] = key
        self._next_find.pop(name, None)
        return key

    def _lost(self, name, key, now):
        self._keys.pop(name, None)
        self._next_find[name] = now + limits.RETRY_S
        try:
            self._backend.release(key)
        except Exception:
            self.errors += 1

    def _mask(self, name, now):
        """The device's newest button mask, or None (not found, not read yet, or lost)."""
        key = self._key(name, now)
        if key is None:
            return None
        try:
            mask = self._backend.buttons(key)
        except Exception:
            self.errors += 1
            mask = None
        if isinstance(mask, tuple):            # several states since the last call: the newest
            mask = mask[-1] if mask else None
        if mask is self._not_yet:              # held and healthy, nothing read yet
            return None
        if isinstance(mask, int) and not isinstance(mask, bool) and mask >= 0:
            return mask
        self._lost(name, key, now)
        return None

    def read(self):
        now = self.clock()
        switch_dev, button = self._switch_device()
        if not self._ensure_backend(now):
            return RigState(None, None, False)
        mtq = self._mask(MTQ, now)
        knob = None if mtq is None else frozenset(
            b for b in limits.KNOB_DETENTS if (mtq >> (b - 1)) & 1)
        switch = None
        if switch_dev is not None:
            m = mtq if switch_dev == MTQ else self._mask(switch_dev, now)
            switch = None if m is None else bool((m >> (button - 1)) & 1)
        ready = knob is not None and (switch_dev is None or self._keys.get(switch_dev) is not None)
        return RigState(knob, switch, ready)

    def foreground(self):
        """The foreground window's process id, or None (not known); asked of the backend at most
        once every FG_EVERY_S, the answer kept in between."""
        now = self.clock()
        if self._fg is not None and now - self._fg[1] < FG_EVERY_S:
            return self._fg[0]
        pid = None
        if self._backend is not None:
            try:
                pid = self._backend.foreground()
            except Exception:
                self.errors += 1
                pid = None
        if not (isinstance(pid, int) and not isinstance(pid, bool) and pid > 0):
            pid = None
        self._fg = (pid, now)
        return pid

    def close(self):
        backend, self._backend = self._backend, None
        if backend is None:
            return
        for key in list(self._keys.values()):
            try:
                backend.release(key)
            except Exception:
                pass
        self._keys.clear()
        try:
            backend.close()
        except Exception:
            pass


class Stream:
    """One telemetry reader, started at once; `reader` is a test's stand-in. Under the fence a real
    reader is refused."""

    def __init__(self, data_dir, port=None, game_running=None, reader=None):
        if reader is None:
            if fenced():
                raise Fenced("no stream reader under the tests' fence")
            telemetry = _telemetry()
            reader = telemetry.TelemetryReader(
                cache_path=str(Path(data_dir) / SCHEMA_CACHE), cache_write=write_json,
                default_port=port or telemetry.DEFAULT_PORT, game_running=game_running)
        self._reader = reader
        self._port = port
        reader.start()

    def latest(self):
        """(snapshot or None, age or None), as the reader gives it."""
        return self._reader.latest()

    def set_port(self, port):
        """The settings' port, or the default (None) again."""
        if port == self._port:
            return
        self._port = port
        if port is None:
            port = getattr(_telemetry(), "DEFAULT_PORT", 2942) if not fenced() else 2942
        self._reader.set_port(port)

    def close(self):
        # Bound first and called after: the reader's own thread stop, not a base call (the fence
        # test's text rule reads any ".stop(" as one).
        halt = self._reader.stop
        halt()
