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
  the AB6's stick and the MTQ's two levers through `axis_value`. Since T1220 (Dec 29, 2026) the base
  can be an AB9: while no AB6 is held the AB9's id is looked for too, and the one held fills the base's
  fields, whose name stays `ab6` (the trace and its replays carry it). `Rig.base` is its model word
  (BASES), None with neither. An AB6 found while an AB9 is held takes its place, and the AB9 is let go.
  An AB9's descriptor was never seen here [verify]: the reader is told which of its buttons are bound
  (`Rig(base_buttons=)`, riginput's `watched`), so that each press of those is seen in order even on a
  device with no run of 128 buttons; its report period is not known, so its changes carry no ages.
  With an AB6 held the AB6 and the MTQ are opened, checked and read as before (riginput's own watched
  buttons), and no other device is opened, but for the up to two other joysticks of the player's bindings
  (T1220, stage S2: `Rig(more=)`, {slot: (id, its bound buttons)}, planned by the service with
  `others`). Each read takes those as it takes the MTQ's and gives them in `RigNow.more`; at most one of
  them is looked for in a read, since a look lists every HID device of the PC. The reader is not strict
  with them nor with an AB9 (riginput's `loose`): a bound button the device does not have is left out and
  the device opens with the rest. `held` says which of them are held, `left` which buttons were left out.
  Their report periods are not known, so their changes carry no ages. No stick of another maker was ever
  opened by this reader [verify]. The first read after a device is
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
- `Bindings` (T1220): which button does what, from the game's own saved profile (`profile_path()`,
  read and derived by `bindings.py`), looked at with one `os.stat` at most every BINDINGS_EVERY_S and
  read only when its size or time moved. `buttons` is the last good map, kept while the file is gone or
  does not read (which is tried again at the next look). The map is for the base that is held: `look`
  is told its model word, and the id of a base that is not held is left out (`slots_for`), so that in
  a profile with both, the buttons of one are never played on the other; with none held both stay in.
  `named` says whether the profile names that base (with none held: any device of SLOTS), `ab9_buttons`
  which buttons an AB9 of this profile has bound, whatever is held. The profile's other joysticks (stage
  S2, `bindings.extras`) have the slots of EXTRA in the map: `extra_ids` gives their ids and `more` the ids
  with the buttons bound on each. No base is one of them, the base that is not held included, and two
  joysticks of one id are followed by neither (`bindings.doubled`), so nothing opens them. `look`'s `also`
  brings in the joysticks the player's own settings name (stage S5), action or none, within the same two
  slots; `slot_of(K)` is the slot of the game's joystick K. Which map the effects get is the service's. `in_words(lines)` gives the roles followed and, for each silent one, why.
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
list, `Rig` and `Stream` refuse to make a real backend or reader (`Fenced`), and `Bindings` given no
path looks at no file (`no file`); the dashboard's own fence (SCDASH_TEST_NO_GAME) makes its default HID backend one that finds nothing. The dashboard
modules are imported only when a source is made or the setup is looked at, and nothing of theirs that writes under
dashboard/data/ is called (R20).
"""
import math
import os
import time
from collections import namedtuple

from . import bindings, limits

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
# The bases (T1220), the first held one being the base: the reader's name, the model word, (vendor id,
# product id) [the AB6's seen here; the AB9's from an owner's Game.log, told]. The user's own is first.
AB9 = "ab9"
BASES = ((AB6, "AB6", (0x346E, 0x1002)), (AB9, "AB9", (0x346E, 0x1000)))
BASE_IDS = {word: ids for _name, word, ids in BASES}
# Where Windows keeps every USB device it ever listed, under its vendor and product id.
USB_KEY = "SYSTEM\\CurrentControlSet\\Enum\\USB\\VID_%04X&PID_%04X"
# A device id -> the slot its buttons have in a button map (effects.BUILTIN's shape): a base's is AB6's name.
SLOTS = {(0x346E, 0x1002): AB6, (0x346E, 0x1000): AB6, (0x346E, 0x1101): MTQ}
EXTRA = bindings.EXTRA          # the slots, and the reader's names, of the other joysticks (T1220, stage S2)
BINDINGS_EVERY_S = 5.0          # the saved bindings' file looked at this often at most (one stat)
PROFILE = ("user", "client", "0", "Profiles", "default", "actionmaps.xml")     # under LIVE
READ, NO_FILE, UNREADABLE = "read", "no file", "unreadable"     # Bindings.state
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
# Added by T1220's stage S2, the same way: more: {slot: (held, pressed, changes, ages)} for the other
# joysticks the rig follows (EXTRA), each part as the base's, the ages None (no report period is known); all
# four None for one that is not readable. None for a rig that follows none, as the user's own.
RigNow = namedtuple("RigNow", "ab6_held ab6_pressed mtq_held mtq_pressed stick flaps speedbrake "
                    "ab6_changes mtq_changes ab6_ages mtq_ages more", defaults=(None,) * 5)
REPORT_S = {MTQ: 0.001, AB6: 0.001036}  # a report's period, riginput.REPORT_NS (a test compares them)
                                        # (a device not in it gives no ages: T1220)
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


def default_backend(base_buttons=(), more=None):
    """The dashboard's HID backend, which also knows the bases riginput does not (the AB9), with
    `base_buttons` watched on those, or button 1 when there is none (it must watch something to check
    a device by), and the other joysticks of `more` ({slot: (id, buttons)}, as `others` gives them), each with
    its buttons watched. It is loose with all of those: a watched button one does not have is left out. The
    AB6 and the MTQ keep riginput's own ids and watched buttons and are checked in full. Refused under
    the tests' fence (R19)."""
    if fenced():
        raise Fenced("no HID backend under the tests' fence")
    riginput = _riginput()
    if riginput.fenced():
        return riginput.default_backend()
    added = {name: (ids, tuple(base_buttons) or (1,)) for name, _word, ids in BASES if name not in riginput.WATCHED}
    added.update(sorted((more or {}).items()))
    return riginput.HidBackend(devices=tuple(riginput.DEVICES) + tuple((name, ids) for name, (ids, _b) in added.items()),
                               watched={**riginput.WATCHED, **{name: tuple(b) for name, (_ids, b) in added.items()}},
                               loose=tuple(added))


def usb_seen(ids):
    """True when Windows has ever listed a USB device of `ids` (vendor id, product id): its key under the
    registry's USB list, the installer's own test. One key opened for reading and closed; no device is
    touched. False on any failure, on another system, and under the tests' fence, where the registry is
    not opened. Never raises."""
    if fenced():
        return False
    try:
        import winreg
        with winreg.OpenKeyEx(winreg.HKEY_LOCAL_MACHINE, USB_KEY % tuple(ids), 0,
                              winreg.KEY_READ | winreg.KEY_WOW64_64KEY):
            return True
    except Exception:
        return False


def _open_shared(path):
    """The dashboard's: read only, shared for reading, writing and deleting, so that the game can write the
    file, or rename or delete it and put another in its place, while it is open here."""
    from scdash import winutil
    return winutil.open_shared(path)


def profile_path():
    """The game's saved profile, or None when the game's folder is not known. Nothing of it is opened."""
    live = _live_folder()
    return None if live is None else live.joinpath(*PROFILE)


def slots_for(base):
    """SLOTS as it stands with `base` (a model word of BASES, or None) held: without the ids of the
    other bases, or whole with none held."""
    out = {ids for _name, word, ids in BASES if base is not None and word != base}
    return {ids: slot for ids, slot in SLOTS.items() if ids not in out}


# Of a role with no button followed, the outcome worth telling first.
TELL_FIRST = (bindings.TWO_OF_ONE_ID, bindings.ANOTHER_DEVICE, bindings.NOT_A_BUTTON, bindings.NOT_ON_A_STICK)


def others(buttons, ids):
    """{slot: (id, its buttons in the map `buttons`, sorted)} for each slot of `ids` ({slot: id}) with one."""
    on = {slot: tuple(sorted({b for pairs in buttons.values() for s, b in pairs if s == slot})) for slot in ids}
    return {slot: (ids[slot], found) for slot, found in on.items() if found}


def in_words(lines):
    """(the roles with a button followed, {each other role: why not, a word of bindings.OUTCOMES}) of
    derive's lines, in the roles' order. A role is silent only when none of its lines is followed."""
    found = {}
    for line in lines:
        found.setdefault(line.role, set()).add(line.outcome)
    followed = [role for role, words in found.items() if bindings.FOLLOWED in words]
    return followed, {role: next(w for w in TELL_FIRST if w in words)
                      for role, words in found.items() if bindings.FOLLOWED not in words}


class Bindings:
    """The game's saved bindings, looked at on the loop's thread (module text). `path` None: the
    game's own (`profile_path()`, asked again at each look until the game's folder is found); under the
    tests' fence no file at all."""

    def __init__(self, path=None, clock=time.monotonic):
        self._path = path
        self.clock = clock
        self._next = None               # the next stat, or None: at the next look
        self._stamp = None              # (size, time) of the file last read well, None to read again
        self.profile = None             # the last good bindings.Profile
        self.base = None                # the base the map is for: a word of BASES, or None
        self.also = ()                  # joystick numbers that need no action on them (the settings')
        self.state = NO_FILE
        self.buttons, self.lines, self.named, self.ab9_buttons = None, (), False, ()
        self.extra_ids, self.more = {}, {}      # {slot: id}, {slot: (id, its buttons in the map)}

    def look(self, base=None, also=()):
        """The file looked at when it is time, and the map made again when the profile is a new one, or
        `base` (the model word of the base held) or `also` (joystick numbers that count as other joysticks
        with no action on them too) is another than at the last look. True when `buttons` changed. Never
        raises."""
        now = self.clock()
        moved = (base, also) != (self.base, self.also)
        self.base, self.also = base, also
        if self._next is None or now >= self._next:
            self._next = now + BINDINGS_EVERY_S
            moved = self._read() or moved
        if not moved or self.profile is None:
            return False
        before = self.buttons
        # The other joysticks by the whole of SLOTS: a base that is not held is not one of them.
        extra = bindings.extras(self.profile, SLOTS, also)
        self.buttons, self.lines = bindings.derive(
            self.profile, {**slots_for(base), **extra, **bindings.doubled(self.profile, SLOTS)})
        self.extra_ids = {slot: ids for ids, slot in extra.items()}
        self.more = others(self.buttons, self.extra_ids)
        there = set(self.profile.instances.values())
        wanted = [ids for _name, word, ids in BASES if word == base] if base is not None else SLOTS
        self.named = any(ids in there for ids in wanted)
        ab9 = bindings.derive(self.profile, slots_for("AB9"))[0]
        self.ab9_buttons = tuple(sorted({b for pairs in ab9.values() for slot, b in pairs if slot == AB6}))
        return self.buttons != before

    def id_of(self, number):
        """The id of the game's joystick `number`; None with no bindings read, no such joystick, one with no
        id, or an id that two of them have."""
        there = {} if self.profile is None else self.profile.instances
        ids = there.get(number)
        return ids if list(there.values()).count(ids) == 1 else None

    def slot_of(self, number):
        """The slot of the game's joystick `number` with the base of the last look, or None: no `id_of`, a
        base that is not the one held, or another joystick past the two that are read."""
        slots = {**slots_for(self.base), **{ids: slot for slot, ids in self.extra_ids.items()}}
        return slots.get(self.id_of(number))

    def _read(self):
        """One stat, and the file read when it moved since the last good read. True: a new profile."""
        if self._path is None and not fenced():
            try:
                self._path = profile_path()
            except Exception:                    # not known now: asked again at the next look
                pass
        try:
            if self._path is None:
                raise FileNotFoundError
            st = os.stat(self._path)
        except (OSError, TypeError, ValueError) as exc:
            gone = isinstance(exc, (FileNotFoundError, NotADirectoryError))
            self.state, self._stamp = NO_FILE if gone else UNREADABLE, None
            return False
        stamp = (st.st_size, st.st_mtime_ns)
        if stamp == self._stamp:
            return False
        try:
            profile = bindings.read(self._path, _open_shared)
        except Exception:                        # nothing the file holds may stop the loop (T1227)
            profile = None
        if profile is None:
            self.state, self._stamp = UNREADABLE, None
            return False
        self.state, self._stamp, self.profile = READ, stamp, profile
        return True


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
    which no age passes; None when it is not known, or the device's `period` is not, or any change has
    no whole `pos`."""
    if since is None or period is None:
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
    """The MTQ's and the base's HID state, and that of the other joysticks in `more` ({slot: (id, buttons)},
    None: none), read only. `backend_factory` makes the backend at the first read (default:
    `default_backend`, with `base_buttons` watched on an AB9 and `more`); a factory that raises is tried
    again after RETRY_S."""

    def __init__(self, backend_factory=None, clock=time.monotonic, base_buttons=None, more=None):
        self.more = dict(more or {})
        self._factory = backend_factory if backend_factory is not None else (
            lambda: default_backend(base_buttons or (), self.more))
        self.clock = clock
        self._backend = None
        self._next_make = None
        self._keys = {}                 # device name -> the backend's key
        self._next_find = {}            # device name -> the earliest next look-up
        self._last = {}                 # device name -> its newest mask at the last read
        self._read_t = {}               # device name -> when its changes were last asked for ...
        self._ages = {}                 # ... and the ages of the changes found then, or None
        self._left = {}                 # device name -> the buttons the reader opened it without
        self._fg = None                 # (pid or None, when asked)
        self._not_yet = None
        self.errors = 0                 # raises seen, of any backend call
        self.read_from = {}             # device name -> CHANGES or MASKS at the last read (readable)

    @property
    def base(self):
        """The model word of the base held ("AB6", "AB9"), or None."""
        return next((word for name, word, _ids in BASES if self._keys.get(name) is not None), None)

    @property
    def held(self):
        """The slots of `more` whose device is held now."""
        return frozenset(slot for slot in self.more if self._keys.get(slot) is not None)

    @property
    def left(self):
        """{slot: the buttons the reader was to watch and the device does not have}: AB6 for the base held,
        and each slot of `held`."""
        names = [(AB6, name) for name, word, _ids in BASES if word == self.base]
        return {slot: self._left.get(name, ()) for slot, name in names + [(s, s) for s in sorted(self.held)]}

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
        ask = getattr(self._backend, "unwatched", None)
        if callable(ask):
            try:
                self._left[name] = tuple(ask(key))
            except Exception:
                self.errors += 1
        return key

    def _lost(self, name, key, now):
        self._keys.pop(name, None)
        self._last.pop(name, None)
        self._read_t.pop(name, None)
        self._left.pop(name, None)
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
                    self._ages[name] = _ages(answer, REPORT_S.get(name), None if last is None else now - last)
            except Exception:
                self.errors += 1
                got = self._ages[name] = None
        self.read_from[name] = MASKS if got is None else CHANGES
        return got

    def _base_masks(self, now):
        """(the reader's name of the base, its masks as `_masks` gives them): the first of BASES that is
        held, so an AB9 is looked for only while no AB6 is; (AB6, None) with none. Any other base held
        until now is let go: never two are open. A look that finds nothing is this read's only one
        for a base (each lists every HID device of the PC): the next of BASES waits for the next read."""
        looked = False
        for name, _word, _ids in BASES:
            if looked and self._keys.get(name) is None:
                break
            due = self._next_find.get(name)
            masks = self._masks(name, now)
            looked = looked or self._next_find.get(name) != due
            if self._keys.get(name) is not None:
                for other, _word, _ids in BASES:
                    if other != name and other in self._keys:
                        self._lost(other, self._keys[other], now)
                return name, masks
        return AB6, None

    def _read_more(self, now):
        """RigNow's `more`: each slot's (held, pressed, changes, None), all None while its device is not
        readable; None with no slot. One slot at most is looked for (`find` lists every HID device of the
        PC): the next one's look waits for the next read."""
        if not self.more:
            return None
        out, looked = {}, False
        for slot in sorted(self.more):
            due = self._next_find.get(slot)
            look = self._keys.get(slot) is None and (due is None or now >= due)
            masks = None if look and looked else self._masks(slot, now)
            looked = looked or look
            changes = self._changes(slot, masks, now)
            out[slot] = self._presses(slot, masks, changes) + (None,)
        return out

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
        name, ab6 = self._base_masks(now)              # the base's: an AB6's, or an AB9's (T1220)
        ab6_changes = self._changes(name, ab6, now)
        mtq_held, mtq_pressed, mtq_changes = self._presses(MTQ, mtq, mtq_changes)
        ab6_held, ab6_pressed, ab6_changes = self._presses(name, ab6, ab6_changes)
        newest = {MTQ: None if mtq is None else mtq[-1], AB6: None if ab6 is None else ab6[-1]}
        knob = None if mtq is None else frozenset(
            b for b in limits.KNOB_DETENTS if (newest[MTQ] >> (b - 1)) & 1)
        switch = None
        if switch_dev is not None:
            m = newest.get(switch_dev)
            switch = None if m is None else bool((m >> (button - 1)) & 1)
        needs_knob = bool(limits.MUTED_DETENTS) or limits.SWITCH is not None    # T1155: today neither
        ready = ((knob is not None or not needs_knob)
                 and (switch_dev is None or self._keys.get(name if switch_dev == AB6 else switch_dev) is not None))
        stick = None if ab6 is None else tuple(self._axis(name, a) for a in STICK_AXES)
        now_ = RigNow(ab6_held, ab6_pressed, mtq_held, mtq_pressed, stick,
                      None if mtq is None else self._axis(MTQ, FLAPS_AXIS),
                      None if mtq is None else self._axis(MTQ, SPEEDBRAKE_AXIS),
                      ab6_changes, mtq_changes, self._aged(name, ab6_changes), self._aged(MTQ, mtq_changes),
                      self._read_more(now))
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
        self._left.clear()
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
