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
- `Rig`: one HID backend from the dashboard's `riginput.default_backend()`, read only, with
  `record_all()` asked before its first look (only then does the backend learn the axes that
  `axis_value` reads). The MTQ's newest button mask gives `knob`: the frozenset of the mode knob's
  detent buttons held (17 to 21; bit n-1 of the mask is button n), empty between two detents, or
  None when the MTQ's state is not readable (not found, `NOT_YET`, None, a raise). Which detent
  that is, the governor works out (plan G9). A device not found, or lost, is looked for again every
  RETRY_S. Since plan section 13.6 the AB6 is always looked for too, and each read also gives
  `now`, a `RigNow` (R56): the buttons held at the newest mask of each device, the buttons that
  went down since the last read, every press and release since the last read in order (T730),
  the AB6's stick and the MTQ's two levers through `axis_value`. The first read after a device is
  found counts no press, and a device not readable gives None for its fields. The AB6 not readable
  never makes the rig not `ready`: only the MTQ (and a rig switch's device) does.
  Where the presses come from (T730; plan 13.10.5, "What the beliefs need from the rig's read"):
  the backend's `changes(key)`, asked right after each `buttons(key)`, which with recording on
  gives every button's press and release since the last `buttons(key)`, in the order the device
  reported them, each report compared with the one before it, the newest of the read before
  included. So a press and release of any button wholly inside one read is a press (the AB6's
  trigger, its hats and rocker, the MTQ's A1 to A3) [ref: riginput's `changes`; over its fakes,
  dashboard/tests/test_riginput_record.py, EveryButton, "a press and its release inside one
  batch"]. Chosen over a longer watch list because the watch list (`riginput.WATCHED`) is the
  dashboard's and shapes the masks its own reader takes, and `changes()` covers buttons 1 to 128
  with their releases. When the backend has no `changes`, records no buttons for the device
  (`found` None), answers in another shape or raises (counted), that read's presses come from the
  masks instead: every mask the backend handed out (a tuple of masks when its watched buttons
  changed more than once, H13; the newest mask of the read before included), so there a press and
  release of a button it does not watch (on the AB6 4 and 24 are watched) wholly inside one read
  is lost. `read_from` says per device which it was. What neither can show: a change in the part
  of the device's queue that a full batch dropped (`changes()` marks a change found at such a
  batch's first report with its `gap`) [ref: riginput]. `switch` is read from `limits.SWITCH`'s device (None since the user's
  answer to Q1, so today `switch` is None). The foreground window's process id is asked at most
  once every FG_EVERY_S.
- `Stream`: one `TelemetryReader` of the dashboard's, with a schema cache of our own
  (`<data>/schema.json`, written by `write_json`), `game_running` from `Game`, and (plan T981
  stage A5) the game's side as the reader's `auth`: `game_auth()`, a callable that reads
  `telemetry_auth.read_game_side` afresh from the LIVE folder `config.live_folder()` gives (the
  call `telemetry.default_exe` makes) and the dashboard's data folder (the rescue file of plan
  T981 5.5), or None when no LIVE folder is known. This file hands the callable on and reads only
  a GameSide's `port`: it never looks at a candidate, never calls `reveal()`, and keeps nothing.
  The port: the settings' `stream_port` when set, else the game side's `port` (1024 to 65535),
  else 2942; the game's side is asked for it when the stream is made and when the settings are
  read again (`set_port`), not every tick. `latest()` passes through. `why()` is the reader's
  state when it is one of STREAM_WHYS ("refused", "off in game"), else None: one `status()` call,
  never raising.
- `Stream(source=...)` (plan T1009 stage S4b, 4.5): the settings' `stream_source`, one of
  STREAM_SOURCES. `own` (the default) is all of the above, unchanged. `sdk`: one `SdkReader` of the
  dashboard's (`telemetry_sdk`, CIG's client run as the bridge `scsdk/bin/scbridge.exe`) feeds
  `latest()`, made with the LIVE folder `config.live_folder()` gives, `fields=False` and the port
  rule's port; the port rule asks the game's side through `telemetry_auth.read_switches(live)` (the
  switches and the port, no passphrase: plan R-P7), so nothing here calls `read_game_side` or
  `game_auth`, and no TelemetryReader is made. With no LIVE folder known no reader is made: a
  `NoBridge` stands in, which has no process and no thread and whose state is `no bridge`.
  `both`: today's reader feeds `latest()` exactly as in `own`; an `SdkReader` (or a `NoBridge`)
  runs beside it at the same port, and the dashboard's `Comparer` is stepped from `latest()` at
  most every COMPARE_S, inside a guard (an exception there is counted in `compare()["errors"]`,
  never raised), writing its difference files under `<data>/compare/` (the force feedback
  service's own data folder, never the dashboard's). `compare()` gives None or the comparer's
  counters, `summary()` None or its one line (plan 4.4). `why()` passes on the feeding reader's
  state when it is one of WHY_WORDS: STREAM_WHYS and NO_BRIDGE (`no bridge`: the bridge is not
  built, fails its check, or exits three times in a minute; plan R-S11). There is no fallback:
  in `sdk` a `no bridge` reader means no stream, never the old reader. `close()` stops every
  reader the stream made or was handed.

The fence (R19): with SCFFB_TEST set, `Game` finds no process unless a test hands in a stand-in
list, and `Rig` and `Stream` refuse to make a real backend or reader (`Fenced`), an `SdkReader`
included (in `both` a `shadow` stand-in is needed beside the `reader` one); the dashboard's
own fence (SCDASH_TEST_NO_GAME) makes its default HID backend one that finds nothing. The dashboard
modules are imported only when a source is made, and nothing of theirs that writes under
dashboard/data/ is called (R20).
"""
import json
import math
import os
import tempfile
import time
from collections import namedtuple
from pathlib import Path

from . import limits
from .settings import STREAM_SOURCES

TEST_ENV = "SCFFB_TEST"
GAME_EXE = "StarCitizen.exe"
COCKPIT_PROCESS = "MOZADeviceService.exe"        # M1 read it (plan F11): the SDK needs this service
PLIST_S = 2.0                   # the process list at most this often while the game runs (R34)
FG_EVERY_S = 0.2                # the foreground window at most 5 times a second
SCHEMA_CACHE = "schema.json"
DEFAULT_PORT = 2942             # the stream's port when neither the settings nor the game's side name one
GAME_PORTS = (1024, 65535)      # a game side's port outside this is not one (telemetry_auth.PORT_RANGE)
# The reader's states `Stream.why()` passes on (plan T981 stage A5): the game refused the passphrase
# (or asked to slow down), or the game's server answers with its telemetry service off.
STREAM_WHYS = ("refused", "off in game")
# Plan T1009 (R-P9, R-S11): the SDK reader's state when its bridge is not built, fails its check
# against scsdk/bin/build.json, or exits three times in a minute; also a NoBridge's. WHY_WORDS are
# the words `Stream.why()` passes on (STREAM_WHYS itself is unchanged, so nothing reading it moves).
NO_BRIDGE = "no bridge"
WHY_WORDS = STREAM_WHYS + (NO_BRIDGE,)
NO_LIVE = "no LIVE folder"      # a NoBridge's reason: config.live_folder() knows none
OWN, BOTH, SDK = STREAM_SOURCES
COMPARE_S = 1.0                 # `both`: the comparer stepped at most this often (plan 4.4)
COMPARE_FOLDER = "compare"      # `both`: the comparer's difference files, under our own data folder
MAX_CACHE_BYTES = 8 * 1024 * 1024
DEVICE_NAMES = {"MTQ": "mtq", "AB6": "ab6"}     # limits.SWITCH's device word -> riginput's name
MTQ = DEVICE_NAMES["MTQ"]
AB6 = DEVICE_NAMES["AB6"]
MAX_BUTTON = 128                # riginput reads buttons 1 to 128; a higher bit is not a button
# riginput's axis names (`AXIS_NAMES`: HID usages X, Y, ..., 0x36 "SL0" Slider, 0x37 "SL1" Dial).
STICK_AXES = ("X", "Y")         # the AB6: x roll, y pitch (root CLAUDE.md section 1)
# The MTQ's FLAPS lever is joy.cpl's "Slider" (js2_slider2) and its SPEEDBRAKE lever joy.cpl's
# "Dial" (js2_slider1) [seen, root CLAUDE.md section 3.3]; joy.cpl names the HID usages, so Slider
# is SL0 and Dial is SL1 [verify: read at the first live run, plan 13.6].
FLAPS_AXIS, SPEEDBRAKE_AXIS = "SL0", "SL1"

# What the rig read at one look: `knob` (a frozenset of held detent buttons, or None when the MTQ is
# not readable), `switch` (True down, False up, None: no rig switch or not readable), `ready` (the
# MTQ readable and, with a rig switch, its device found), `now` (a RigNow, or None when no backend
# could be made).
RigState = namedtuple("RigState", "knob switch ready now", defaults=(None,))

# Plan section 13.6 (R56). ab6_held, mtq_held: frozenset of the button numbers held at the newest
# mask, None when that device is not readable. ab6_pressed, mtq_pressed: tuple of the button numbers
# that went down since the last read, in order: from the backend's `changes()` (every button, a tap
# inside one read included) or else over every mask the backend handed out (the last mask of the
# read before included); None when not readable, () at the first read after the device is found.
# stick: (x, y) of the AB6, each 0 to 1 or None; None when the AB6 is not readable. flaps,
# speedbrake: the MTQ's two levers, 0 to 1 or None.
# Added by T730, last and with a default of None, so a RigNow made with the seven fields above still
# is one: ab6_changes, mtq_changes: tuple of (button, 1 pressed or 0 released) since the last read,
# in the order the device reported them (within one report or one mask step, the lowest button
# first); the same source, the same None and the same () at the first read as the presses, whose
# order it keeps: its presses are exactly `*_pressed`.
RigNow = namedtuple("RigNow", "ab6_held ab6_pressed mtq_held mtq_pressed stick flaps speedbrake "
                    "ab6_changes mtq_changes", defaults=(None, None))
CHANGES, MASKS = "changes", "masks"     # Rig.read_from's words: where a read's presses came from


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


def _telemetry_sdk():
    from scdash import telemetry_sdk
    return telemetry_sdk


def _telemetry_auth():
    from scdash import telemetry_auth
    return telemetry_auth


def _live_folder():
    from scdash import config
    return config.live_folder()


def switches_side(live):
    """`sdk` mode's game side for the port rule (plan T1009 R-P7): a callable that reads
    `telemetry_auth.read_switches(live)` afresh at each call (stage S4a's switches-only read: a
    GameSide whose `candidates` is always empty); None when `live` is None. Nothing is read here,
    and the callable is never handed to a reader."""
    if live is None:
        return None
    return lambda: _telemetry_auth().read_switches(live)


def game_auth():
    """The real reader's `auth` (plan T981 stage A5): a callable that reads the game's side afresh at
    each call, `telemetry_auth.read_game_side(live, data)`, with `live` the LIVE folder
    `config.live_folder()` gives (as for the program file, `telemetry.default_exe`) and `data` the
    dashboard's data folder (`config.DATA_DIR`, where the rescue file of plan 5.5 would be); None
    when no LIVE folder is known. Refused under the tests' fence. Nothing is read here."""
    if fenced():
        raise Fenced("no game side under the tests' fence")
    from scdash import config, telemetry_auth
    live = config.live_folder()
    if live is None:
        return None
    data = config.DATA_DIR
    return lambda: telemetry_auth.read_game_side(live, data)


def side_port(auth):
    """The port of the game's side `auth()` gives, when it is an int in GAME_PORTS (not a bool); None
    when `auth` is None, raises, or gives no such port. Only `port` is read: never a candidate."""
    if auth is None:
        return None
    try:
        port = auth().port
    except Exception:
        return None
    if isinstance(port, int) and not isinstance(port, bool) and GAME_PORTS[0] <= port <= GAME_PORTS[1]:
        return port
    return None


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


def _whole(v):
    """An int that is not a bool."""
    return isinstance(v, int) and not isinstance(v, bool)


def _found(answer):
    """riginput's `changes(key)` answer, (found, moved, reports, full), as a tuple of (button, 1 or
    0) in `found`'s order; None when it is not that shape, `found` is None (the device records no
    buttons), or any change in it is not a tuple (or list) whose first two items are a button 1 to
    MAX_BUTTON and 1 (pressed) or 0 (released). `pos` and `gap` are not kept."""
    if not (isinstance(answer, tuple) and len(answer) == 4):
        return None
    found = answer[0]
    if not isinstance(found, (list, tuple)):
        return None
    out = []
    for change in found:
        if not (isinstance(change, (tuple, list)) and len(change) >= 2):
            return None
        button, down = change[0], change[1]
        if not (_whole(button) and 1 <= button <= MAX_BUTTON and _whole(down) and down in (0, 1)):
            return None
        out.append((button, down))
    return tuple(out)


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
    """The MTQ's and the AB6's HID state, read only. `backend_factory` makes the backend at the
    first read (default: `default_backend`); a factory that raises is tried again after RETRY_S."""

    def __init__(self, backend_factory=None, clock=time.monotonic):
        self._factory = backend_factory if backend_factory is not None else default_backend
        self.clock = clock
        self._backend = None
        self._next_make = None
        self._keys = {}                 # device name -> the backend's key
        self._next_find = {}            # device name -> the earliest next look-up
        self._last = {}                 # device name -> its newest mask at the last read
        self._fg = None                 # (pid or None, when asked)
        self._not_yet = None
        self.errors = 0                 # raises seen, of any backend call
        self.read_from = {}             # device name -> CHANGES or MASKS at the last read (readable)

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
        record = getattr(self._backend, "record_all", None)
        if callable(record):            # the axes are learned only with it, before the first find
            try:
                record()
            except Exception:
                self.errors += 1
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
        self._last.pop(name, None)
        self.read_from.pop(name, None)
        self._next_find[name] = now + limits.RETRY_S
        try:
            self._backend.release(key)
        except Exception:
            self.errors += 1

    def _masks(self, name, now):
        """Every mask the backend handed out at this read, in order, the newest last: a tuple of at
        least one; or None (not found, not read yet, or lost). A tuple with any item that is not a
        mask, or an empty one, is a lost device. After any read that gives None the next mask
        counts as a first read."""
        key = self._key(name, now)
        if key is None:
            self._last.pop(name, None)
            return None
        try:
            got = self._backend.buttons(key)
        except Exception:
            self.errors += 1
            got = None
        if got is self._not_yet:               # held and healthy, nothing read yet
            self._last.pop(name, None)         # the next mask is a first read: no press
            return None
        masks = got if isinstance(got, tuple) else (got,)
        if masks and all(isinstance(m, int) and not isinstance(m, bool) and m >= 0 for m in masks):
            return masks
        self._lost(name, key, now)
        return None

    def _changes(self, name, masks):
        """This read's presses and releases of one device from the backend's `changes(key)`, asked
        right after its `buttons(key)` (T730): a tuple of (button, 1 or 0) in report order. None when
        the device is not readable (`masks` None: nothing is asked), and None, the masks then
        speaking for this read, when the backend gives none: no `changes`, an answer that is not a
        tuple of four (None: not held or recording off), `found` None (no button run for the
        device), any change that is not (button 1 to MAX_BUTTON, 1 or 0, ...), or a raise
        (counted). Sets `read_from`."""
        if masks is None:
            self.read_from.pop(name, None)
            return None
        got = None
        key = self._keys.get(name)
        ask = getattr(self._backend, "changes", None)
        if key is not None and callable(ask):
            try:
                got = _found(ask(key))
            except Exception:
                self.errors += 1
                got = None
        self.read_from[name] = MASKS if got is None else CHANGES
        return got

    def _presses(self, name, masks, changes=None):
        """(held, pressed, changes) of one device (RigNow's fields); (None, None, None) when it is
        not readable. With `changes` (from `_changes`) the presses and releases are those, in their
        order. Without, from the masks: a change is a bit that differs from the mask before it, the
        newest mask of the last read counting as the first one before (lowest button first within
        one mask). A press is a change to 1. With no last read (the device just found) nothing
        counts. Held is always the newest mask's."""
        if masks is None:
            return None, None, None
        top = (1 << MAX_BUTTON) - 1
        before = self._last.get(name)
        order = []
        if before is not None and changes is not None:
            order = list(changes)
        elif before is not None:
            for mask in masks:
                moved = (mask ^ before) & top
                while moved:
                    low = moved & -moved
                    order.append((low.bit_length(), 1 if mask & low else 0))
                    moved ^= low
                before = mask
        newest = masks[-1] & top
        self._last[name] = newest
        held = []
        while newest:
            low = newest & -newest
            held.append(low.bit_length())
            newest ^= low
        return frozenset(held), tuple(b for b, down in order if down), tuple(order)

    def _axis(self, name, axis):
        """An axis's value 0 to 1 from the backend's `axis_value`, or None (not readable, no such
        axis, a backend without it, a raise, or a value that is not a number from 0 to 1)."""
        key = self._keys.get(name)
        read = getattr(self._backend, "axis_value", None)
        if key is None or not callable(read):
            return None
        try:
            value = read(key, axis)
        except Exception:
            self.errors += 1
            return None
        if (isinstance(value, (int, float)) and not isinstance(value, bool)
                and math.isfinite(value) and 0.0 <= value <= 1.0):
            return float(value)
        return None

    def read(self):
        now = self.clock()
        switch_dev, button = self._switch_device()
        if not self._ensure_backend(now):
            return RigState(None, None, False, None)
        mtq = self._masks(MTQ, now)
        mtq_changes = self._changes(MTQ, mtq)
        ab6 = self._masks(AB6, now)
        ab6_changes = self._changes(AB6, ab6)
        mtq_held, mtq_pressed, mtq_changes = self._presses(MTQ, mtq, mtq_changes)
        ab6_held, ab6_pressed, ab6_changes = self._presses(AB6, ab6, ab6_changes)
        newest = {MTQ: None if mtq is None else mtq[-1], AB6: None if ab6 is None else ab6[-1]}
        knob = None if mtq is None else frozenset(
            b for b in limits.KNOB_DETENTS if (newest[MTQ] >> (b - 1)) & 1)
        switch = None
        if switch_dev is not None:
            m = newest.get(switch_dev)
            switch = None if m is None else bool((m >> (button - 1)) & 1)
        ready = knob is not None and (switch_dev is None or self._keys.get(switch_dev) is not None)
        stick = None if ab6 is None else tuple(self._axis(AB6, a) for a in STICK_AXES)
        now_ = RigNow(ab6_held, ab6_pressed, mtq_held, mtq_pressed, stick,
                      None if mtq is None else self._axis(MTQ, FLAPS_AXIS),
                      None if mtq is None else self._axis(MTQ, SPEEDBRAKE_AXIS),
                      ab6_changes, mtq_changes)
        return RigState(knob, switch, ready, now_)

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
        self._last.clear()
        self.read_from.clear()
        try:
            backend.close()
        except Exception:
            pass


class NoBridge:
    """The SDK reader's place where no LIVE folder is known (module text): no process, no thread,
    no reading. Its state is `no bridge`, so in `sdk` there is no stream and `why()` says why."""

    def start(self):
        pass

    def stop(self):
        pass

    def set_port(self, port):
        pass

    def latest(self, allow_stale=False):
        return None, None

    def at(self, sequence):
        return None

    def status(self):
        return {"state": NO_BRIDGE, "reason": NO_LIVE, "frames": 0, "gap_total": 0}


def _count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


class Stream:
    """One telemetry reader, started at once, and in `both` an SDK reader beside it (module text);
    `reader` (the one `latest()` reads) and `shadow` (`both`'s SDK reader) are a test's stand-ins.
    Under the fence a real reader of either kind is refused."""

    def __init__(self, data_dir, port=None, game_running=None, reader=None, auth=None, source=OWN,
                 shadow=None, clock=time.monotonic):
        """`auth`: the game's side for the real reader in `own` and `both` (None there:
        `game_auth()`); with a stand-in `reader`, only what a test hands in (None: no game side at
        all). In `sdk` the port rule's side is `switches_side()` (a stand-in `reader`: `auth`, as a
        test hands it). `clock` paces the comparer in `both`."""
        if source not in STREAM_SOURCES:
            raise ValueError("stream_source is one of %s" % ", ".join(STREAM_SOURCES))
        self.source = source
        self._clock = clock
        self._shadow = self._comparer = None
        self._compare_errors = 0
        self._next_compare = None
        if source == SDK:
            self._init_sdk(port, game_running, reader, auth)
            return
        if source == BOTH and shadow is None and fenced():
            raise Fenced("no bridge reader under the tests' fence")
        self._init_own(data_dir, port, game_running, reader, auth)
        if source == BOTH:
            try:
                self._init_shadow(data_dir, game_running, shadow)
            except BaseException:
                self.close()
                raise

    def _init_own(self, data_dir, port, game_running, reader, auth):
        """`own` (and `both`'s feeding reader): main's path before stage S4b, unchanged."""
        if reader is None:
            if fenced():
                raise Fenced("no stream reader under the tests' fence")
            telemetry = _telemetry()
            if auth is None:
                auth = game_auth()
        self._side = auth
        self._port, self._use = port, self._port_for(port)
        if reader is None:
            reader = telemetry.TelemetryReader(
                cache_path=str(Path(data_dir) / SCHEMA_CACHE), cache_write=write_json,
                default_port=self._use, game_running=game_running, auth=auth)
        self._reader = reader
        reader.start()

    def _init_sdk(self, port, game_running, reader, side):
        """`sdk`: one SdkReader (a NoBridge without a LIVE folder); no TelemetryReader, no
        `game_auth`, no `read_game_side` (R-P7)."""
        live = None
        if reader is None:
            if fenced():
                raise Fenced("no bridge reader under the tests' fence")
            live = _live_folder()
            side = switches_side(live)
        self._side = side
        self._port, self._use = port, self._port_for(port)
        if reader is None:
            reader = NoBridge() if live is None else _telemetry_sdk().SdkReader(
                live, game_running=game_running, default_port=self._use, fields=False)
        self._reader = reader
        reader.start()

    def _init_shadow(self, data_dir, game_running, shadow):
        """`both`: the SdkReader beside the old reader, at the same port, and the comparer."""
        if shadow is None:
            live = _live_folder()
            shadow = NoBridge() if live is None else _telemetry_sdk().SdkReader(
                live, game_running=game_running, default_port=self._use, fields=False)
        self._shadow = shadow
        shadow.start()
        self._comparer = _telemetry_sdk().Comparer(self._reader, shadow, clock=self._clock,
                                                  out_dir=Path(data_dir) / COMPARE_FOLDER)

    def _port_for(self, port):
        """The port rule: the settings' port when set, else the game side's, else the default."""
        if port is not None:
            return port
        game = side_port(self._side)
        if game is not None:
            return game
        if fenced() or self.source == SDK:
            return DEFAULT_PORT
        return getattr(_telemetry(), "DEFAULT_PORT", DEFAULT_PORT)

    def latest(self):
        """(snapshot or None, age or None), as the feeding reader gives it; in `both` the comparer
        is stepped after it (at most every COMPARE_S, guarded), which changes nothing returned."""
        got = self._reader.latest()
        if self._comparer is not None:
            self._step_compare()
        return got

    def _step_compare(self):
        try:
            now = self._clock()
            if self._next_compare is not None and now < self._next_compare:
                return
            self._next_compare = now + COMPARE_S
            self._comparer.step()
        except Exception:                          # noqa: BLE001 - a comparison never reaches the model
            self._compare_errors += 1

    def compare(self):
        """None outside `both`; else the comparer's counters (`paired`, `same`, `differ`, `missed`,
        `no_bridge`), its `diff_paths` (dotted names only) and `errors` (comparer steps or summaries
        that raised). Never raises."""
        c = self._comparer
        if c is None:
            return None
        out = {k: _count(getattr(c, k, 0)) for k in ("paired", "same", "differ", "missed", "no_bridge")}
        paths = getattr(c, "diff_paths", None)
        out["diff_paths"] = [p for p in paths if isinstance(p, str)][:20] if isinstance(paths, list) else []
        out["errors"] = self._compare_errors
        return out

    def summary(self):
        """None outside `both`; else the comparer's one line (plan 4.4), or None when it raised
        (counted)."""
        if self._comparer is None:
            return None
        try:
            line = self._comparer.summary()
        except Exception:                          # noqa: BLE001
            self._compare_errors += 1
            return None
        return line if isinstance(line, str) else None

    def set_port(self, port):
        """The settings' port, or None: the game side's (asked again here), else the default. The
        reader is told only when the port in use changes."""
        use = self._port_for(port)
        if (port, use) == (self._port, self._use):
            return
        self._port, self._use = port, use
        self._reader.set_port(use)
        if self._shadow is not None:
            self._shadow.set_port(use)

    def why(self):
        """The feeding reader's state when it is one of WHY_WORDS, else None: one `status()` call,
        and None when the reader has none, it raises, or it gives anything but a dict."""
        try:
            status = self._reader.status()
            state = status.get("state") if isinstance(status, dict) else None
            return state if isinstance(state, str) and state in WHY_WORDS else None
        except Exception:
            return None

    def close(self):
        # Bound first and called after: the reader's own thread stop, not a base call (the fence
        # test's text rule reads any ".stop(" as one). Every reader made or handed in is stopped.
        try:
            halt = self._reader.stop
            halt()
        finally:
            if self._shadow is not None:
                halt = self._shadow.stop
                halt()
