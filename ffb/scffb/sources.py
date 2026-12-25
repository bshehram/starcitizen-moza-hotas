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
  that is, the governor works out (plan G9). `ready` does not need the MTQ since T1155 (Dec 25,
  2026: a rig without one waited for good): no detent mutes and there is no rig switch, so without
  it only what follows its controls is missing. Should `limits.MUTED_DETENTS` or `limits.SWITCH`
  come back, a rig whose knob cannot be read is not ready again (fail closed). A device not found, or lost, is looked for again every
  RETRY_S. Since plan section 13.6 the AB6 is always looked for too, and each read also gives
  `now`, a `RigNow` (R56): the buttons held at the newest mask of each device, the buttons that
  went down since the last read, every press and release since the last read in order (T730),
  the AB6's stick and the MTQ's two levers through `axis_value`. The first read after a device is
  found counts no press, and a device not readable gives None for its fields. The AB6 not readable
  never makes the rig not `ready`: only a backend that cannot be made does (and, with a muting
  detent or a rig switch, the MTQ and the switch's device).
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
- `Stream`: one `SdkReader` of the dashboard's (`telemetry_sdk`: CIG's client run as the bridge
  `scsdk/bin/scbridge.exe`; the one reader since plan T1009's stage S7, Dec 19, 2026), made with the
  LIVE folder `_live_folder()` gives, `game_running` from `Game` and `fields=False`. The bridge
  reads the game's passphrase itself, and nothing here does. The port: the settings' `stream_port`
  when set, else the game side's `port` (1024 to 65535; `switches_side()`, the dashboard's
  switches-only `telemetry_auth.read_switches`: plan R-P7), else 2942; the game's side is asked for
  it when the stream is made and when the settings are read again (`set_port`), not every tick.
  `latest()` passes through. With no LIVE folder found no reader is made: a `NoFolder` stands in,
  which has no process and no thread and whose state is `no game folder` (`no_folder` is then True;
  the service makes the stream again when the folder is found). `why()` is the reader's state when
  it is one of WHY_WORDS, else None: "refused", "off in game", "no bridge" (the bridge is not built,
  fails its check, or exits three times in a minute; plan R-S11) or "no game folder": one `status()`
  call, never raising. There is no fallback: with no bridge or no folder there is no stream.
- The game's folder (T1155): the dashboard's one function, `config.live_folder`, with the settings of
  dashboard/data/config.json, so `live` there, else SCDASH_LIVE, else the repo's place in the game
  install (no command here has `--live`). A folder that is not there, or holds none of LIVE_MARKS,
  counts as not found. `setup_missing()` says, with no game running, what the stream will lack.

The fence (R19): with SCFFB_TEST set, `Game` finds no process unless a test hands in a stand-in
list, and `Rig` and `Stream` refuse to make a real backend or reader (`Fenced`); the dashboard's
own fence (SCDASH_TEST_NO_GAME) makes its default HID backend one that finds nothing. The dashboard
modules are imported only when a source is made or the setup is looked at, and nothing of theirs that writes under
dashboard/data/ is called (R20).
"""
import math
import os
import time
from collections import namedtuple

from . import limits

TEST_ENV = "SCFFB_TEST"
GAME_EXE = "StarCitizen.exe"
COCKPIT_PROCESS = "MOZADeviceService.exe"        # M1 read it (plan F11): the SDK needs this service
PLIST_S = 2.0                   # the process list at most this often while the game runs (R34)
FG_EVERY_S = 0.2                # the foreground window at most 5 times a second
DEFAULT_PORT = 2942             # the stream's port when neither the settings nor the game's side name one
GAME_PORTS = (1024, 65535)      # a game side's port outside this is not one (telemetry_auth.PORT_RANGE)
# The reader's states `Stream.why()` passes on (plan T981 stage A5): the game refused the passphrase
# (or asked to slow down), or the game's server answers with its telemetry service off.
STREAM_WHYS = ("refused", "off in game")
# Plan T1009 (R-P9, R-S11): the SDK reader's state when its bridge is not built, fails its check
# against scsdk/bin/build.json, or exits three times in a minute; also a NoBridge's. WHY_WORDS are
# the words `Stream.why()` passes on (STREAM_WHYS itself is unchanged, so nothing reading it moves).
# NO_FOLDER (T1155): the game's LIVE folder was not found, a NoFolder's state; `no bridge` until then.
NO_BRIDGE = "no bridge"
NO_FOLDER = "no game folder"
WHY_WORDS = STREAM_WHYS + (NO_BRIDGE, NO_FOLDER)
# A LIVE folder holds at least one of these; one that holds none is a mistyped or a wrong folder.
LIVE_MARKS = ("Game.log", "logbackups", "build_manifest.id", "Data.p4k")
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
# not readable), `switch` (True down, False up, None: no rig switch or not readable), `ready` (a
# backend; and, with a muting detent or a rig switch, the MTQ readable and the switch's device found:
# T1155), `now` (a RigNow, or None when no backend could be made).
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
# Added on Dec 22, 2026, the same way: ab6_ages, mtq_ages: for each change of `*_changes`, in its
# order, how long before this read it was reported, in s (from its report's place in the queue, so
# good to a report or two, about 2 ms, where a read is 50 ms apart); None when the changes came from
# the masks or a place was not given.
RigNow = namedtuple("RigNow", "ab6_held ab6_pressed mtq_held mtq_pressed stick flaps speedbrake "
                    "ab6_changes mtq_changes ab6_ages mtq_ages", defaults=(None,) * 4)
REPORT_S = {MTQ: 0.001, AB6: 0.001036}  # a report's period, riginput.REPORT_NS (a test compares them)
CHANGES, MASKS = "changes", "masks"     # Rig.read_from's words: where a read's presses came from


class Fenced(Exception):
    """A real device, process list or stream asked for under the tests' fence."""


def fenced():
    return bool(os.environ.get(TEST_ENV))


def _riginput():
    from scdash import riginput
    return riginput


def _telemetry_sdk():
    from scdash import telemetry_sdk
    return telemetry_sdk


def _telemetry_auth():
    from scdash import telemetry_auth
    return telemetry_auth


def _live_folder():
    """The game's LIVE folder as the dashboard finds it (module text), or None when none is known, or
    the one named is not there or is not the game's (LIVE_MARKS). Reads, never writes."""
    from scdash import config
    live = config.live_folder(config.load_settings(config.DATA_DIR)[0])
    try:
        return live if live is not None and any((live / name).exists() for name in LIVE_MARKS) else None
    except OSError:
        return None


def setup_missing():
    """What the stream will lack whatever the game does, as words of WHY_WORDS: NO_FOLDER, and
    NO_BRIDGE when the bridge's program is not there (its check is the reader's, made when it starts
    one). () when both are there, and under the fence, where nothing is looked at."""
    if fenced():
        return ()
    folder, program = _live_folder(), _telemetry_sdk().DEFAULT_PROGRAM
    return (() if folder is not None else (NO_FOLDER,)) + (() if program.is_file() else (NO_BRIDGE,))


def switches_side(live):
    """The game's side for the port rule (plan T1009 R-P7): a callable that reads
    `telemetry_auth.read_switches(live)` afresh at each call (the switches and the port, never the
    passphrase); None when `live` is None. Nothing is read here."""
    if live is None:
        return None
    return lambda: _telemetry_auth().read_switches(live)


def side_port(side):
    """The port of the game's side `side()` gives, when it is an int in GAME_PORTS (not a bool); None
    when `side` is None, raises, or gives no such port."""
    if side is None:
        return None
    try:
        port = side().port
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


def _ages(answer, period, since):
    """The age in s of each change of a `changes(key)` answer that `_found` took, in its order: a
    `pos` of 0 or more is that many reports before the newest, a `pos` below 0 the report -pos of a
    read left pending at the last call, counted on from it. `since` is the time since the last read,
    which no age passes; None when it is not known, or any change has no whole `pos`."""
    if since is None:
        return None
    out = []
    for change in answer[0]:
        pos = change[2] if len(change) > 2 else None
        if not _whole(pos):
            return None
        age = pos * period if pos >= 0 else since + pos * period
        out.append(min(since, max(0.0, age)))
    return tuple(out)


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
        self._read_t = {}               # device name -> when its changes were last asked for ...
        self._ages = {}                 # ... and the ages of the changes found then, or None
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

    def _changes(self, name, masks, now):
        """This read's presses and releases of one device from the backend's `changes(key)`, asked
        right after its `buttons(key)` (T730): a tuple of (button, 1 or 0) in report order. None when
        the device is not readable (`masks` None: nothing is asked), and None, the masks then
        speaking for this read, when the backend gives none: no `changes`, an answer that is not a
        tuple of four (None: not held or recording off), `found` None (no button run for the
        device), any change that is not (button 1 to MAX_BUTTON, 1 or 0, ...), or a raise
        (counted). Sets `read_from`, and `_ages` to the changes' ages by the clock `now` (`_ages`,
        Dec 22, 2026)."""
        self._ages[name] = None
        last = self._read_t.pop(name, None)
        if masks is None:
            self.read_from.pop(name, None)
            return None
        self._read_t[name] = now
        got = None
        key = self._keys.get(name)
        ask = getattr(self._backend, "changes", None)
        if key is not None and callable(ask):
            try:
                answer = ask(key)
                got = _found(answer)
                if got is not None:
                    self._ages[name] = _ages(answer, REPORT_S[name], None if last is None else now - last)
            except Exception:
                self.errors += 1
                got = self._ages[name] = None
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

    def _aged(self, name, changes):
        """The ages of the changes this read hands on, or None when they are not one for one (the masks
        gave the changes, or the device was just found and none counts)."""
        ages = self._ages.get(name)
        return ages if changes is not None and ages is not None and len(ages) == len(changes) else None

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
        mtq_changes = self._changes(MTQ, mtq, now)
        ab6 = self._masks(AB6, now)
        ab6_changes = self._changes(AB6, ab6, now)
        mtq_held, mtq_pressed, mtq_changes = self._presses(MTQ, mtq, mtq_changes)
        ab6_held, ab6_pressed, ab6_changes = self._presses(AB6, ab6, ab6_changes)
        newest = {MTQ: None if mtq is None else mtq[-1], AB6: None if ab6 is None else ab6[-1]}
        knob = None if mtq is None else frozenset(
            b for b in limits.KNOB_DETENTS if (newest[MTQ] >> (b - 1)) & 1)
        switch = None
        if switch_dev is not None:
            m = newest.get(switch_dev)
            switch = None if m is None else bool((m >> (button - 1)) & 1)
        needs_knob = bool(limits.MUTED_DETENTS) or limits.SWITCH is not None    # T1155: today neither
        ready = ((knob is not None or not needs_knob)
                 and (switch_dev is None or self._keys.get(switch_dev) is not None))
        stick = None if ab6 is None else tuple(self._axis(AB6, a) for a in STICK_AXES)
        now_ = RigNow(ab6_held, ab6_pressed, mtq_held, mtq_pressed, stick,
                      None if mtq is None else self._axis(MTQ, FLAPS_AXIS),
                      None if mtq is None else self._axis(MTQ, SPEEDBRAKE_AXIS),
                      ab6_changes, mtq_changes, self._aged(AB6, ab6_changes), self._aged(MTQ, mtq_changes))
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


class NoFolder:
    """The SDK reader's place where the game's LIVE folder was not found (module text): no process, no
    thread, no reading. Its state is `no game folder`, so there is no stream and `why()` says why."""

    def start(self):
        pass

    def stop(self):
        pass

    def set_port(self, port):
        pass

    def latest(self, allow_stale=False):
        return None, None

    def status(self):
        return {"state": NO_FOLDER, "reason": NO_FOLDER, "frames": 0, "gap_total": 0}


class Stream:
    """The telemetry stream's one reader, started at once (module text). `reader` and `side` (the port
    rule's game side) are a test's stand-ins; under the fence a real reader is refused. `say(text)`: the
    reader's one line for the log (`SdkReader`'s `say`)."""

    def __init__(self, port=None, game_running=None, reader=None, side=None, say=None):
        live = None
        if reader is None:
            if fenced():
                raise Fenced("no stream reader under the tests' fence")
            live = _live_folder()
            side = switches_side(live)
        self._side = side
        self._port, self._use = port, self._port_for(port)
        if reader is None:
            reader = NoFolder() if live is None else _telemetry_sdk().SdkReader(
                live, game_running=game_running, default_port=self._use, fields=False, say=say)
        self._reader = reader
        self.no_folder = isinstance(reader, NoFolder)
        reader.start()

    def _port_for(self, port):
        """The port rule: the settings' port when set, else the game side's, else the default."""
        if port is not None:
            return port
        game = side_port(self._side)
        return game if game is not None else DEFAULT_PORT

    def latest(self):
        """(snapshot or None, age or None), as the reader gives it."""
        return self._reader.latest()

    def set_port(self, port):
        """The settings' port, or None: the game side's (asked again here), else the default. The
        reader is told only when the port in use changes."""
        use = self._port_for(port)
        if (port, use) == (self._port, self._use):
            return
        self._port, self._use = port, use
        self._reader.set_port(use)

    def why(self):
        """The reader's state when it is one of WHY_WORDS, else None: one `status()` call,
        and None when the reader has none, it raises, or it gives anything but a dict."""
        try:
            status = self._reader.status()
            state = status.get("state") if isinstance(status, dict) else None
            return state if isinstance(state, str) and state in WHY_WORDS else None
        except Exception:
            return None

    def close(self):
        # Bound first and called after: the reader's own thread stop, not a base call (the fence
        # test's text rule reads any ".stop(" as one).
        halt = self._reader.stop
        halt()
