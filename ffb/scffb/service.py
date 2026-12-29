"""The force-feedback service: the loop and its states, the lock, the status file, the logs and the
commands (plan T693 sections 5.2, 5.6 and 5.7; R6 to R12, R17, R20, R29 to R33, R41).

    python ffb/scffb.py run [--dry] [--trace] [--background] [--data DIR]
    python ffb/scffb.py status [--json] [--data DIR]   the state in a sentence, then what is missing
    python ffb/scffb.py stop [--data DIR]
    python ffb/scffb.py set KEY VALUE [--data DIR]     enabled, master, <effect>.on, <effect>.strength
    python ffb/scffb.py replay FILE [--data DIR]       a trace of ours
    python ffb/scffb.py buttons                        the base found, and which button plays what (T1220)

**The loop.** One thread. While the game is not running (`idle`) it wakes every IDLE_WAKE_S to see
the stop file, looks at the settings and writes the status every 2 s, and looks at the process list
every IDLE_S; nothing is open then: no SDK, no device, no stream, no HID. While the game runs it
ticks every TICK_S: read the sources, build the Inputs (the model), hand the governor the first
source that is not ready as `flags.waiting` (one of `governor.WAITING_WHYS`, in their order:
stream, rig, sdk file, cockpit, base, base mode), and write the governor's state and `why`
unchanged. The service itself decides only `idle` and `fault: sdk file changed`. One sleep a tick;
the process list at most every PLIST_S while the game runs.

**The base** is made once: a `FakeBase` on the real clock for `--dry`, else MOZA's through
`live_base()`, the one place `moza` is imported (R33). It is opened, read and closed only through
the governor. It is opened while the game and MOZA's device service run, on the loop's own thread
(an open can take 5 s: the status file is written just before it), and closed within one process
look of the game going (R11). A failed open is `waiting` (`sdk file`, `base`), never a fault, and is
tried again RETRY_S after it ended. While it is open its settings are read again every RETRY_S: the
mode 0 or 2, the work mode 0 and the force-feedback switch on, else `waiting: base mode` (R17; a
value that cannot be read counts as not so). A tick the governor marks as a base fault closes the
base; it is opened again RETRY_S later, and the governor latches `fault` after FAULT_LATCH such
ticks in a row (plan G6). An SDK file that does not match the manifest latches `fault: sdk file
changed` until a restart or the switch is seen off.

**Errors of our own** (R12, plan G1): a tick whose own code raises before the governor was called
still calls the governor, with no Inputs and `flags.error` set, so whatever played is stopped and
the answer is the governor's (`ready`, `internal error`, unless a state above it holds). The log
gets the class name once when such ticks begin and one line when they end. A source that raises
is not known, which closes the gate; the loop never ends by an exception.

**Files** (all in the data folder, `ffb/data/` unless `--data` says otherwise): `lock` (held open
for the process's life: a second `run` exits with 3, R10), `stop` (the `stop` command's request),
`status.json` (section 5.7, R29, written whole through a temporary file at each state change and
every 2 s, removed when the service ends), `settings.json` (section 5.6, R31),
`log/scffb-YYYYMMDD.log` and `log/effects-YYYYMMDD.jsonl` (R30, trimmed to 14 days and 20 MB), `trace/` (`--trace`, R33).

**Why there is no stream** (plan T981 stage A5): while the state is `waiting` / `stream`, the
stream's `why()` is asked at most every WHY_S, and its word (`refused` or `off in game`, the reader's
state, `sources.STREAM_WHYS`, and since plan T1009 stage S4b `no bridge`: `sources.WHY_WORDS`) is
status.json's `sources.stream_why`, null in every other state and for every other reader state; a
change of the word is written at once and logged (`stream why=refused`, `stream why=no_bridge`,
`stream why=-`). It is words only: no state, gate or effect follows it, and nothing of the game's
side but the word reaches a file. Since T1155 the game's LIVE folder not being found is a word of its
own, `no game folder` (`no bridge` until then).

**What is not there, in plain words** (T1155, Dec 25, 2026): status.json's `notes` is a list of fixed
sentences (NOTES), each what is missing and what to do, empty when nothing is: what the service is
waiting for, the game's folder and the bridge (`sources.setup_missing`, looked at when the service
starts and, while either is missing, every RETRY_S, the game running or not), and the MTQ throttle
while the game runs, which is not waited for (`sources.mtq` false; the sentence says which effects
need it). `status` prints the two about the setup when no service runs, too. A stream made with no
folder is made again when a later look finds it, so `live` can be set with the service running.
Words only, as above.

**Which button does what** (T1220, Dec 29, 2026) is read from the game's own saved bindings
(`sources.Bindings`, looked at when the service starts and at most every 5 s, the game running or not)
and handed to the effects as a whole map (`effects.set_buttons`), right after the rig's read and before
the governor's tick, whenever it changed. `button_map` picks it: (1) a profile was read: its map, for the
base that is held (`Rig.base`: the buttons of a base that is not held are left out); (2) no profile was
ever read and the base is an AB9: the empty map, so nothing that follows a button plays; (3) else, and on
an AB6 the profile does not name: `effects.BUILTIN`, the numbers of the author's own rig. A file that is
gone or stops reading leaves the last good map in force. With a map from the bindings go the activation
modes they have (`bindings.modes`, `effects.set_modes`: how a press works on the six toggles and the
jettison), with any other `effects.BUILTIN_MODES`. Where the bindings move a button the reader
watches on an AB9, the rig is closed and made again at the next tick; never on an AB6 or an MTQ.
status.json's `base` is the held base's model word or null, and `buttons` is {"from": "bindings", "built
in" or "none", "followed": [roles], "silent": {role: why}}: words and role names only, no id, button
number or path (R-S3); the log gets one line a change. Two of the `notes` are about it: `no bindings`
(an AB9 with none read) and `silent buttons` (something is bound where the service does not read, or
under a number the device does not have). The `buttons` command prints the same for a person, with ids
and numbers, by its own read of the devices and the file: it loads no SDK, sends nothing, and runs beside
the service.
Up to two other joysticks of the player's bindings are read too (stage S2; `sources.Bindings.extra_ids`), on any
base whose map comes from the bindings. `_rig_plan` is the one place that says what the rig is made with:
the buttons bound on an AB9, and those joysticks with theirs. When the plan is another than the rig's, the
rig is closed as above, at most once in RETRY_S, since where the map comes from can turn as a base comes
and goes. While a base is held, a role that the bindings follow is silent when none of its buttons is read
(`unread`): `device not read` when a button of it is on a joystick that is not held, else `no such button`.
The user's own profile names no other joystick, so his rig is made and read as before.

**A button the player names** (stage S5; `settings.buttons`, `set buttons.<role> ...`) goes over whichever map
`button_map` picked (`with_own`): that role gets exactly the buttons its value comes to, and every other role
keeps its own. `base` is the slot of the base, whatever is held, `mtq` the MTQ, `js<K>` what the saved
bindings say joystick K is (`sources.Bindings.slot_of`); a button on a joystick that comes to nothing is
dropped. `rig_plan` counts them: a button named on an AB9, and another joystick of the map in force, whatever
map that is. Such a role leaves what the bindings said of it: it is followed, with `unread` as for any role, or
silent as `off by your setting` (given `none`, which no note is about) or `setting not followed` (nothing left
of what was named). The mode of a press stays the action's.

**The master nobody set** (T1220 stage S3, Dec 29, 2026): while the settings name none, the master in force is
the base's own start, 50 on an AB9 and 100 on any other (`settings.in_force`), and an AB9 counts
when it is held, was last held in this run, or was ever listed by Windows, beside an AB6 too (`settings.start_base`, `sources.usb_seen`).
`Service.settings` and status.json's `master` are always the ones in force. Nothing is written for it, and
`set` of another key keeps a master that is not named (`null` in the file).

**What `run` and `status` print** (T1158, Dec 25, 2026): `run` prints two lines (RUN_LINES) before the
console goes quiet: that it runs, what ends it, and that `status` says what it does; with `--background`
nothing. `status` prints the state in a sentence (SAYS, `spoken`: the facts of the dashboard's
words for the same states, `dashboard/scdash/ffb.py` ROWS, in this module's own words), its raw words
in brackets, then `notes`, a line each. The status file as JSON, all this command printed until then, is
`status --json`.

**The stream's reader** is CIG's client, run as the bridge (`sources.Stream`, plan T1009; the one
reader since its stage S7, Dec 19, 2026): status.json's `sources.stream_source` is always `sdk`. A
stream with no bridge is no stream (no fallback, plan R-S11): the state waits on `stream` with
`stream_why` `no bridge`.

**The trace's files** (T767): with `--trace`, one file per game launch,
`trace/trace-YYYYMMDD-HHMMSS.jsonl` named by the UTC time the service saw the game start. It is
opened at that transition (the log's `game running`) and closed at `game gone` and at the
service's end; while the game is closed no trace file is open and none is made. `trim_traces`
trims the folder at the service's start (with or without `--trace`) and each time a trace file is
opened: the files TRACE_DAYS (14) or more UTC days old by the date in the name go, then the oldest
by the name's stamp until the trace files total at most TRACE_MAX_BYTES (500 MB); never the file
open now, nothing not named as a trace, and a file that cannot be removed is skipped. A file that
cannot be opened leaves that launch untraced (`trace open failed` in the log). The file work is
done only at these transitions, never per tick. Older traces, one per service start, read the
same way.

**The trace** (`--trace`, R33, plan section 13.6, R60): one line per new snapshot with the model's
Inputs, the state, the flags, the rig's buttons and levers (`rig`, from `sources.RigNow`, or null;
its presses are every press since the last line, so none seen on a tick without a new snapshot is
lost), the effects' fire mode and load (`effects.State.fire_mode`, `.load`) and `q`, the instant
density x speed^2 of the line's own Inputs (the value `buffet` compares with Q_MIN and Q_MAX; it
filters its size, not q); since section 13.10.6 `knob`, the governor's resolved knob (1 to 5, or
null when not seen; `flags.knob` is the held detent buttons), and `tools`, the mining and salvage
firing beliefs (`effects.State.tools`, section 13.10.5) as `{"laser": bool, "beams": [the salvage
beliefs that are on], "power": the power lever with FULL as 1 or null, "why": the word of the
newest change among the six or null}`, or null when the effects keep none; since section
13.16.6 the eleven new Inputs fields (in `inputs`, as every field of `model.FIELDS`) and, beside
`load` and `q`, `tunnel` (true while the effects hold a tunnel open, `effects.State.tunnel` not
null), `tunnel_g` (the tunnel bed's filtered G, `.tunnel_g`, or null) and `rush` (`.rush_on`);
since T1082 (Dec 19, 2026) `op_mode` in `inputs` (the ship's own operator mode) and, beside `knob`,
`mode` (the seat's mode the effects used: `guns`, `missiles`, `scan`, `mining`, `salvage`, `none` for
a mode with no detent, or null) and `mode_from` (`stream`, the ship's word, or `knob`);
and, on every tick while the state is `active`, a line `{"t", "stick", "torque"}`: the AB6's X and
Y (0 to 1, null for one not readable) and the newest motor torque reading per axis, which the
service asks of the base (`Governor.torque()`) only with `--trace`, at most every TORQUE_S, while
`active` (null until one is read). Nothing personal is in either. An old trace line, without these
fields, still reads (`inputs_from_trace`) and replays. A replay runs with the knob on its first
detent whatever the trace's `knob` says (as before section 13.10).

**status.json's `effects`** list every name of `settings.NAMES` (the thirty-three: section 13.4's
fourteen, section 13.10.4's six, the radar ping, and section 13.16.4's twelve others), each with
its `on`, `strength`, `playing` and `last`. The effect log's `why` is the Command's own word,
written when it is one of WHY_RE's (the mining and salvage effects': `laser`, `module`, `tool
mode`, `jettison`, `beam scrape`, `beam field`, `tractor throw`; the ping's `ping`; section
13.16.6's words, `tunnel entry` to `touchdown hard`). A `start` line of a command the governor
sent carries `"sent": true`. Since section 13.16.5 a cue the effects' chooser dropped
(`effects.State.dropped`, a list of `{"effect", "why"}` that this service empties once it has
read it) is a `start` line too, with `"sent": false`, the axis, magnitude and length null, and its
why followed by " (dropped)", the one suffix WHY_RE lets through; it is not counted as a start in
status.json's `last`. An `end` line carries no `sent`, and a line written before section 13.16
none at all.
Every word written is a fixed word or a schema enum name: never an exception's text, a path, a
process id or a field of a snapshot outside `model.Inputs`. The process's own CPU seconds are in
the log at each state change and at the end (R34 is measured from them).

**The console** (R41): a live run points the process's standard output and error at the null
device before `moza` is imported and leaves them there; a dry run does not.

Exit codes: 0 done, 1 the command could not do what was asked (one fixed line says why), 2 usage,
3 another instance holds the lock.
"""
import argparse
import importlib
import json
import math
import os
import re
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, bindings, effects, governor, limits, model, settings as settings_mod, sources
from .base import DEFAULT_INFO, BaseUnavailable, FakeBase

FFB = Path(__file__).resolve().parent.parent
DATA = FFB / "data"
EXIT_OK, EXIT_FAILED, EXIT_USAGE, EXIT_LOCKED = 0, 1, 2, 3

IDLE_WAKE_S = 1.0               # idle: the stop file looked at this often
STOP_CHECK_S = 0.5              # running: the stop file looked at this often
SETTINGS_S = 2.0                # the settings' stamp looked at this often (R31)
STATUS_S = 2.0                  # status.json at least this often (R29)
WHY_S = 1.0                     # while waiting for the stream, its why asked at most this often (T981 A5)
LOG_DAYS = 14
LOG_MAX_BYTES = 20 * 1024 * 1024
TRACE_DAYS = 14                 # trace files of this many UTC days kept (by the date in the name)
TRACE_MAX_BYTES = 500 * 1024 * 1024   # the trace files in all, the oldest removed first
# status.json's `notes` (T1155): what is not there and what to do, one fixed sentence or two for each
# word the service waits on (governor.WAITING_WHYS, and for the stream sources.WHY_WORDS), and NO_MTQ,
# which nothing waits on, as nothing waits on the two of T1220. No path of this PC, no id and nothing of
# the game's is ever in one.
NO_MTQ = "no mtq"
NO_BINDINGS, SILENT_BUTTONS = "no bindings", "silent buttons"      # T1220, the held base's buttons
# Why a role the bindings follow is silent all the same (T1220, stage S2), beside bindings.OUTCOMES.
NOT_READ, NO_BUTTON = "device not read", "no such button"
# Why a role the player's settings name is silent (stage S5), and the source `buttons` prints for such a role.
OFF_BY_SETTING, SETTING_LOST, YOUR_SETTING = "off by your setting", "setting not followed", "your setting"
NOTES = {
    "stream": "No telemetry from the game yet. It comes once you are in the world, and only with Game Telemetry "
              "set to Yes in the game's options (Comms, FOIP, VR & Head Tracking).",
    "refused": "The game refused the telemetry passphrase, or wants one and none was found. Set Game Telemetry to "
               "Yes in the game's options (Comms, FOIP, VR & Head Tracking); if it is, restart the game.",
    "off in game": "The game's telemetry service is off. Set Game Telemetry to Yes in the game's options "
                   "(Comms, FOIP, VR & Head Tracking).",
    sources.NO_BRIDGE: "The telemetry bridge is not built, failed its check, or keeps exiting. With the game closed, "
                       "build it: python tools/scsdk.py build.",
    sources.NO_FOLDER: "The game's folder was not found, so there is no telemetry. In dashboard/data/config.json "
                       "(copy dashboard/config.example.json there if you have none), set live to the game's LIVE "
                       "folder, written with forward slashes: C:/.../StarCitizen/LIVE. The service looks again every "
                       "10 seconds.",
    "rig": "Windows' game controllers could not be read. The service tries again every 10 seconds.",
    "sdk file": "MOZA's SDK file is missing from ffb/sdk. Fetch it: python ffb/scffb.py sdk fetch.",
    "cockpit": "MOZA's device service is not running. Start MOZA Cockpit.",
    "base": "The base did not open. Check that it is on, that MOZA Cockpit sees it, and that no other force "
            "feedback program holds it.",
    "base mode": "The base takes no effects in its present mode. In MOZA Cockpit set its force feedback mode to "
                 "Integrated or Telemetry, with force feedback switched on.",
    NO_MTQ: "No MTQ throttle, and none is needed: the other effects play. What follows its controls does not: the "
            "jettison thump and the hum of the left and right salvage beams, where they are bound on it (A1 to A3 "
            "in this project's profile). The mining hum keeps one pitch, and in a seat where the game gives no "
            "operator mode, such as a turret's view, the mining and salvage effects stay silent.",
    NO_BINDINGS: "The game's saved bindings were not found or not read, so the effects that follow a button (guns, "
                 "missile launch, radar ping, mining, salvage) wait for them. Quit the game once, so that it writes "
                 "them; the service reads them within a few seconds.",
    SILENT_BUTTONS: "Some effects that follow a button are silent: the game has that button on a device or a control "
                    "this service does not read, or under a number the device does not have, or your own setting "
                    "names a joystick it does not find. python ffb/scffb.py buttons lists them; every other effect "
                    "plays.",
}
# What `status` says for each (state, why), with the service running (T1158). `active`, `off` / `settings`
# and `idle` are finished in `spoken`; a test holds the pairs to the dashboard's ROWS, whose facts these are.
SAYS = {
    ("ready", "not seated"): "Ready: effects play once you sit in a ship's pilot or crew seat.",
    ("ready", "not pilot"): "Ready: effects play only from a pilot or crew seat.",
    ("ready", "not a spaceship"): "Ready: effects play only in a spaceship.",
    ("ready", "game not in front"): "Ready: effects play while the game's window is in front.",
    ("ready", "no fresh data"): "Nothing plays: the game's readings have stopped.",
    ("ready", "internal error"): "The service's own code failed, and nothing plays while that lasts.",
    ("waiting", "stream"): "Waiting for the game's telemetry.",
    ("waiting", "rig"): "Waiting for Windows' game controllers.",
    ("waiting", "sdk file"): "Waiting for MOZA's SDK file.",
    ("waiting", "cockpit"): "Waiting for MOZA Cockpit's device service.",
    ("waiting", "base"): "Waiting for the AB6 base.",
    ("waiting", "base mode"): "Waiting for the base to be in a force feedback mode that takes effects.",
    ("fault", "sdk file changed"): "Stopped: MOZA's SDK file is not the pinned one. Fetch it (python ffb/scffb.py sdk "
                                   "fetch), then switch the service off and on (python ffb/scffb.py set enabled false, "
                                   "a few seconds, then the same with true).",
    ("fault", "base faults"): "Stopped after repeated faults of the base. Off and on starts it again (python "
                              "ffb/scffb.py set enabled false, a few seconds, then the same with true).",
    ("idle", ""): "The game is not: effects start with it.",
    ("active", ""): "Effects play now.",
    ("off", "settings"): "Switched off (python ffb/scffb.py set enabled true switches it on).",
}
ACTIVE_DRY = "Effects would play now."
OFF_TOO = "And it is switched off, so nothing will play (python ffb/scffb.py set enabled true switches it on)."
OFF_INVALID = "Off: the settings file could not be read (deleting it gives the defaults)."
STATUS_OLD_S = 10.0             # a status last written longer ago than this is not the service's word any more
RUN_LINES = ("scffb: running%s. Ctrl+C here ends it, or in another window: python ffb/scffb.py stop",
             "scffb: this window stays quiet. What it is doing: python ffb/scffb.py status, in another window")
DRY_WORDS = " dry (nothing is sent to the base)"
TRACE_RE = re.compile(r"trace-(\d{8})-(\d{6})\.jsonl")   # the trace's name; nothing else is trimmed
# A trace line's `load` is rounded to this many places (3 until T852, Dec 15): at 3 a line at a
# floor (thrust's 0.275) was 0.2745 to 0.2755, either side of it, and the flight reader read a
# thrust the governor rightly left out as missing. At 5 a line is within 0.000005 of the load the
# effects used, 0.0002 % of torque at a size of 30; the reader judges a line within half a unit of
# the last place of a floor as at it (`flight.py`).
LOAD_PLACES = 5
STOP_WAIT_S = 15.0              # `stop` waits this long for the lock (an open can take 5 s)
TORQUE_S = 0.2                  # with --trace, the base's torque read at most this often (R60)
LOCK_TRIES, LOCK_WAIT_S = 3, 0.2
REPLAY_TAIL_S = 1.0
DRY_KEEP_CALLS = 1000           # the dry FakeBase's record is cut to this many calls

LOCK, STOP, STATUS, SETTINGS = "lock", "stop", "status.json", "settings.json"
# A fixed word, or a schema enum name; the one suffix " (dropped)" is allowed for the effect log's
# line of a cue the chooser dropped (plan section 13.16.5), and nothing else with a parenthesis.
DROPPED = " (dropped)"
WHY_RE = re.compile(r"[A-Za-z0-9_ ]{0,64}(?: \(dropped\))?")
INVALID_LINE = ("scffb: the settings file is not valid; nothing was changed "
                "(deleting it gives the defaults)")
# The trace's `tools` (plan section 13.10.6): the six firing beliefs of section 13.10.5, the mining
# laser's first and the salvage five in that section's order, and the words of their changes.
TRACE_MODES = {effects.NO_TOOL: "none", 1: "guns", 2: "missiles", 3: "scan", 4: "mining", 5: "salvage"}
TOOL_BELIEFS = ("laser", "focused", "left", "right", "disintegrate", "fracture")
BELIEF_WHYS = ("press", "release", "type", "mode", "seat", "lost", "speed", "broke")

# T1220: the `buttons` command's words for the roles of a button map, and where a map comes from.
ROLE_WORDS = {"guns1": "guns, group 1", "guns2": "guns, group 2", "missile": "missile launch",
              "mode_toggle": "missile mode", "laser": "mining laser", "laser_type": "mining laser type",
              "module": "mining modules", "jettison": "jettison cargo", "focused": "salvage beam, focused",
              "left": "salvage beam, left", "right": "salvage beam, right",
              "disintegrate": "salvage, disintegrate", "fracture": "salvage, fracture",
              "structural": "salvage field type", "salvage_modifier": "salvage modifier",
              "tractor": "tractor beam throw", "ping": "radar ping"}
BY_BINDINGS, BY_BUILTIN, BY_NONE = "bindings", "built in", "none"       # status.json's buttons.from

# The FakeBase of a dry run reads as a base whose settings take SDK effects (moza.py's keys).
DRY_INFO = dict(DEFAULT_INFO, mode_value=2, work_mode_value=0, ffb_on=True)


# --- small helpers --------------------------------------------------------------------------------

def make_flags(switch=None, knob=None, front=None, waiting="", error=False, rig=None):
    """governor.Flags, with `error` and `rig` (a `sources.RigNow`, plan 13.6) when the governor
    has the field (stage B1F adds `error`, stage E2 `rig`)."""
    kw = {"switch": switch, "knob": knob, "front": front, "waiting": waiting}
    if "error" in governor.Flags._fields:
        kw["error"] = error
    if "rig" in governor.Flags._fields:
        kw["rig"] = rig
    return governor.Flags(**kw)


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def mode_ok(info):
    """True when the base's settings take SDK effects (plan section 5.2, R17)."""
    if not isinstance(info, dict):
        return False
    mode, work = info.get("mode_value"), info.get("work_mode_value")
    return (_is_int(mode) and mode in (0, 2) and _is_int(work) and work == 0
            and info.get("ffb_on") is True)


def button_map(saved, base):
    """(the button map for the base held, a word of BASES' models or None; where it comes from) of a
    `sources.Bindings` that was just looked at for it: the three cases of the module's text."""
    if saved.buttons is not None and (saved.named or base == "AB9"):
        return saved.buttons, BY_BINDINGS
    return (bindings.EMPTY, BY_NONE) if base == "AB9" else (effects.BUILTIN, BY_BUILTIN)


def joysticks_named(chosen):
    """The game's joystick numbers that a `settings.buttons` names, sorted, each once."""
    return tuple(sorted({int(word[2:]) for _role, pairs in chosen for word, _n in pairs if word.startswith("js")}))


def _slot(word, saved):
    """The slot of a pair's device word, or None when it comes to nothing (module text)."""
    return {"base": sources.AB6, "mtq": sources.MTQ}.get(word) or saved.slot_of(int(word[2:]))


def with_own(buttons, chosen, saved):
    """(the map with each role of `chosen` replaced by what its pairs come to, {role: OFF_BY_SETTING or
    SETTING_LOST} for those left with none). `buttons` is a map of effects.BUILTIN's shape, `chosen` a
    `settings.buttons` and `saved` a sources.Bindings just looked at for the base held, with its
    `joysticks_named`."""
    out, why = dict(buttons), {}
    for role, pairs in chosen:
        found = {(_slot(word, saved), number) for word, number in pairs}
        out[role] = tuple(sorted(pair for pair in found if pair[0] is not None))
        if not out[role]:
            why[role] = SETTING_LOST if pairs else OFF_BY_SETTING
    return out, why


def rig_plan(saved, chosen, buttons):
    """What a rig is made with: (the buttons to watch on an AB9: those the bindings have there and those
    `chosen`, a `settings.buttons`, names there; the other joysticks of the map `buttons` with theirs, as
    `sources.others` gives them)."""
    ab9 = sources.BASE_IDS["AB9"]
    named = {number for _role, pairs in chosen for word, number in pairs
             if word == "base" or (word.startswith("js") and saved.id_of(int(word[2:])) == ab9)}
    return tuple(sorted(named.union(saved.ab9_buttons))), sources.others(buttons, saved.extra_ids)


def unread(buttons, held, left):
    """{role: NOT_READ or NO_BUTTON} for the roles of a button map with a button and none that is read: a
    pair is not read when its slot is one of sources.EXTRA and not in `held` (the slots held), or its button
    is in `left[slot]` (what the reader left out of a device). `held` or `left` None: not known, so
    nothing is unread by it (T1220, R-D8)."""
    out = {}
    for role, pairs in buttons.items():
        away = [held is not None and slot in sources.EXTRA and slot not in held for slot, _b in pairs]
        gone = [left is not None and button in left.get(slot, ()) for slot, button in pairs]
        if pairs and all(a or g for a, g in zip(away, gone)):
            out[role] = NOT_READ if any(away) else NO_BUTTON
    return out


def _iso(wall, ms=False):
    dt = datetime.fromtimestamp(wall, timezone.utc)
    if ms:
        return dt.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (dt.microsecond // 1000)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _plain(number):
    if isinstance(number, float) and number.is_integer():
        return int(number)
    return number


def _word(text):
    return text if isinstance(text, str) and WHY_RE.fullmatch(text) else ""


def write_whole(path, text, fixed=False):
    """Write a text file whole: a temporary file in its folder, then a replace. `fixed`: the
    temporary file has one name (`.<name>.tmp`), for a file only the lock's holder writes (the
    status, every 2 s: cheaper than a random name, R34)."""
    p = Path(path)
    if fixed:
        tmp = str(p.parent / ("." + p.name + ".tmp"))
        fh = open(tmp, "w", encoding="utf-8", newline="\n")
    else:
        fd, tmp = tempfile.mkstemp(prefix="." + p.name + "-", suffix=".tmp", dir=str(p.parent))
        fh = os.fdopen(fd, "w", encoding="utf-8", newline="\n")
    try:
        with fh:
            fh.write(text)
        os.replace(tmp, str(p))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _unlink(path):
    try:
        os.unlink(str(path))
    except OSError:
        pass


# --- the lock (R10) -------------------------------------------------------------------------------

def _try_lock(fh):
    if os.name == "nt":
        import msvcrt
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def take_lock(path, tries=LOCK_TRIES, wait=LOCK_WAIT_S):
    """The lock file held open and locked, or None when another process holds it."""
    for i in range(max(1, tries)):
        fh = open(str(path), "a+b")
        try:
            _try_lock(fh)
            return fh
        except OSError:
            fh.close()
        if i + 1 < tries:
            time.sleep(wait)
    return None


def release_lock(fh):
    if fh is None:
        return
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass
    fh.close()


def lock_held(path):
    """True when a running service holds the lock (a probe: taken and given back at once)."""
    if not Path(path).exists():
        return False
    fh = take_lock(path, tries=1)
    if fh is None:
        return True
    release_lock(fh)
    return False


# --- the console and the live base (R41, R33) ---------------------------------------------------

def console_to_null():
    """Point standard output and error at the null device for the rest of the process's life."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except (AttributeError, OSError, ValueError):
            pass
    try:
        nul = os.open(os.devnull, os.O_WRONLY)
        try:
            os.dup2(nul, 1)
            os.dup2(nul, 2)
        finally:
            os.close(nul)
    except OSError:
        pass
    sys.stdout = open(os.devnull, "w")
    sys.stderr = sys.stdout


def _import_moza():
    return importlib.import_module("scffb.moza")


def live_base():
    """MOZA's base: the only place this service imports `moza` (R33)."""
    return _import_moza().MozaBase()


# --- the logs (R30) -------------------------------------------------------------------------------

class Logs:
    """`scffb-YYYYMMDD.log` (state changes, source changes, faults, CPU seconds) and
    `effects-YYYYMMDD.jsonl` (one line per effect start and continuous end), by UTC day; trimmed
    to LOG_DAYS days and LOG_MAX_BYTES in all at the start and at each new day."""

    def __init__(self, folder, wall):
        self.folder = Path(folder)
        self.wall = wall
        self._day = None

    def _file(self, kind, ext):
        day = datetime.fromtimestamp(self.wall(), timezone.utc).strftime("%Y%m%d")
        if day != self._day:
            self._day = day
            self.trim()
        return self.folder / ("%s-%s.%s" % (kind, day, ext))

    def _append(self, path, text):
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            try:
                if path.stat().st_size + len(text) > LOG_MAX_BYTES:
                    return
            except OSError:
                pass
            with open(path, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        except OSError:
            pass

    def line(self, text):
        self._append(self._file("scffb", "log"), "%s %s\n" % (_iso(self.wall(), ms=True), text))

    def effect(self, obj):
        self._append(self._file("effects", "jsonl"), json.dumps(obj, separators=(",", ":")) + "\n")

    def trim(self):
        try:
            files = [p for p in self.folder.iterdir() if p.is_file()
                     and re.fullmatch(r"(scffb-\d{8}\.log|effects-\d{8}\.jsonl)", p.name)]
        except OSError:
            return
        today = datetime.fromtimestamp(self.wall(), timezone.utc).date()
        keep = []
        for p in files:
            try:
                day = datetime.strptime(p.name.split("-", 1)[1][:8], "%Y%m%d").date()
            except ValueError:
                continue
            if (today - day).days >= LOG_DAYS:
                _unlink(p)
            else:
                keep.append((day, p))
        keep.sort()
        total = 0
        sizes = []
        for day, p in keep:
            try:
                size = p.stat().st_size
            except OSError:
                size = 0
            sizes.append((day, p, size))
            total += size
        for day, p, size in sizes:
            if total <= LOG_MAX_BYTES:
                break
            _unlink(p)
            total -= size


# --- the trace (R33) ------------------------------------------------------------------------------

def _remove(path):
    """True when the file was removed; a file that cannot be removed is left, never fatal."""
    try:
        os.unlink(str(path))
        return True
    except OSError:
        return False


def trim_traces(folder, wall, keep=None):
    """Trim the trace folder; the number of files removed. Only files named as a trace
    (TRACE_RE, with a real date and time) are looked at; links and folders are left alone. First
    every one whose UTC date in the name is TRACE_DAYS or more days before the day of `wall` (so
    the files of today and the TRACE_DAYS - 1 days before are kept, as the logs'), then the oldest
    by the name's stamp until the trace files left total at most TRACE_MAX_BYTES. `keep` (the
    file open now, a name in this folder) is counted in the total and never removed. A file that
    cannot be removed is skipped and the next one tried; a folder that cannot be read trims
    nothing. Never raises."""
    try:
        folder = Path(folder)
        keep_name = Path(keep).name if keep is not None else None
        try:
            entries = list(folder.iterdir())
        except OSError:
            return 0
        found = []
        for p in entries:
            m = TRACE_RE.fullmatch(p.name)
            if not m:
                continue
            try:
                stamp = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
                if p.is_symlink() or not p.is_file():
                    continue
                size = p.stat().st_size
            except (OSError, ValueError):
                continue
            found.append((stamp, p.name, p, size))
        found.sort()
        today = datetime.fromtimestamp(wall, timezone.utc).date()
        removed, left = 0, []
        for stamp, name, p, size in found:
            if name != keep_name and (today - stamp.date()).days >= TRACE_DAYS and _remove(p):
                removed += 1
            else:
                left.append((name, p, size))
        total = sum(size for _n, _p, size in left)
        for name, p, size in left:
            if total <= TRACE_MAX_BYTES:
                break
            if name != keep_name and _remove(p):
                removed += 1
                total -= size
        return removed
    except Exception:
        return 0


def _unit(value, places=4):
    """A number 0 to 1 rounded, or None."""
    if _number(value) and 0.0 <= value <= 1.0:
        return round(float(value), places)
    return None


def _buttons(value):
    """A held set or a press tuple as a list of button numbers (a set sorted), or None."""
    if isinstance(value, (set, frozenset)):
        return sorted(b for b in value if _is_int(b))
    if isinstance(value, tuple):
        return [b for b in value if _is_int(b)]
    return None


def trace_rig(rig):
    """The trace's `rig` part of a `sources.RigNow` (its stick goes in the stick line), or None. `more`, the
    other joysticks' buttons by slot, is there only when the rig follows one (R-D9)."""
    if not isinstance(rig, sources.RigNow):
        return None
    out = {"ab6_held": _buttons(rig.ab6_held), "ab6_pressed": _buttons(rig.ab6_pressed),
           "mtq_held": _buttons(rig.mtq_held), "mtq_pressed": _buttons(rig.mtq_pressed),
           "flaps": _unit(rig.flaps), "speedbrake": _unit(rig.speedbrake)}
    if rig.more is not None:
        out["more"] = {slot: {"held": _buttons(part[0]), "pressed": _buttons(part[1])}
                       for slot, part in rig.more.items()}
    return out


def dynamic_pressure(inputs):
    """q = atmospheric density x speed^2 of one snapshot (plan 13.4, H8), the instant value, not
    filtered, rounded to 0.1; or None."""
    rho, v = inputs.atmospheric_density, inputs.speed_mps
    if not (_number(rho) and _number(v)):
        return None
    q = float(rho) * float(v) * float(v)
    return round(q, 1) if math.isfinite(q) else None


def trace_tools(effects_state):
    """The trace's `tools` part (plan section 13.10.6) from `effects.State.tools`, or None when
    the state has none that reads: {"laser": the mining laser's belief, "beams": the salvage
    beliefs that are on (in TOOL_BELIEFS' order), "power": the power lever's place with FULL as 1
    (0 to 1, or None), "why": the word of the newest change among the six beliefs (one of
    BELIEF_WHYS, or None before any change)}. Only fixed words and numbers are written."""
    tools = getattr(effects_state, "tools", None)
    beliefs = tools.get("beliefs") if isinstance(tools, dict) else None
    if not isinstance(beliefs, dict):
        return None
    whys = tools.get("why")
    newest = tools.get("newest")
    word = whys.get(newest) if isinstance(whys, dict) and newest in TOOL_BELIEFS else None
    return {"laser": beliefs.get("laser") is True,
            "beams": [n for n in TOOL_BELIEFS[1:] if beliefs.get(n) is True],
            "power": _unit(tools.get("power")),
            "why": word if word in BELIEF_WHYS else None}


def trace_line(inputs, state, why, flags, rig=None, effects_state=None, knob=None):
    """One trace line: the model's Inputs (its fields only), the state, the flags, and since plan
    section 13.6 the rig's part (`trace_rig`), the effects' fire mode and load, and `q`; since
    section 13.10.6 `knob`, the governor's resolved knob (1 to 5, or None when not seen), and the
    tools' beliefs (`trace_tools`); since section 13.16.6 `tunnel` (whether the effects hold a
    tunnel open: `effects.State.tunnel` is not None), `tunnel_g` (the tunnel bed's filtered G,
    `.tunnel_g`, or None) and `rush` (`.rush_on` is True), read from the effects' state the way
    `load` is; since T1082 `mode`, the seat's mode the effects used (TRACE_MODES' word), and
    `mode_from`, what gave it ("stream", the ship's own word, or "knob")."""
    held = flags.knob
    fire = getattr(effects_state, "fire_mode", None)
    load = getattr(effects_state, "load", None)
    tunnel_g = getattr(effects_state, "tunnel_g", None)
    source = getattr(effects_state, "mode_from", None)
    obj = {"t": inputs.t, "inputs": {f: getattr(inputs, f) for f in model.FIELDS},
           "state": state, "why": why,
           "flags": {"switch": flags.switch,
                     "knob": sorted(held) if isinstance(held, (set, frozenset)) else held,
                     "front": flags.front, "waiting": flags.waiting,
                     "error": bool(getattr(flags, "error", False))},
           "rig": trace_rig(rig),
           "fire_mode": fire if fire in ("guns", "missiles") else None,
           "load": round(float(load), LOAD_PLACES) if _number(load) else None,
           "q": dynamic_pressure(inputs),
           "tunnel": getattr(effects_state, "tunnel", None) is not None,
           "tunnel_g": round(float(tunnel_g), 3) if _number(tunnel_g) else None,
           "rush": getattr(effects_state, "rush_on", False) is True,
           "knob": knob if _is_int(knob) and 1 <= knob <= len(limits.KNOB_DETENTS) else None,
           "mode": TRACE_MODES.get(getattr(effects_state, "mode", None)),
           "mode_from": source if source in (effects.FROM_SHIP, effects.FROM_KNOB) else None,
           "tools": trace_tools(effects_state)}
    return json.dumps(obj, separators=(",", ":")) + "\n"


def rig_from_trace(obj):
    """A `sources.RigNow` (with no stick) from a trace line's `rig`, or None (an old line too)."""
    part = obj.get("rig") if isinstance(obj, dict) else None
    if not isinstance(part, dict):
        return None

    def ints(key, kind, of=part):
        v = of.get(key)
        return kind(b for b in v if _is_int(b)) if isinstance(v, list) else None

    def unit(key):
        return _unit(part.get(key))
    more = part.get("more")
    if isinstance(more, dict):                   # the other joysticks' (R-D9)
        more = {slot: (ints("held", frozenset, more[slot]), ints("pressed", tuple, more[slot]), None, None)
                for slot in sources.EXTRA if isinstance(more.get(slot), dict)}
    return sources.RigNow(ints("ab6_held", frozenset), ints("ab6_pressed", tuple),
                          ints("mtq_held", frozenset), ints("mtq_pressed", tuple), None,
                          unit("flaps"), unit("speedbrake"), more=more if isinstance(more, dict) else None)


def stick_line(t, stick, torque):
    """The trace's line of one active tick: the AB6's X and Y and the newest torque reading."""
    pair = stick if isinstance(stick, tuple) and len(stick) == 2 else (None, None)
    reading = torque if isinstance(torque, tuple) and len(torque) == 2 else (None, None)
    obj = {"t": round(float(t), 3), "stick": [_unit(v) for v in pair],
           "torque": [round(float(v), 4) if _number(v) else None for v in reading]}
    return json.dumps(obj, separators=(",", ":")) + "\n"


def inputs_from_trace(obj):
    """model.Inputs from one trace line's object, or None when it is not one."""
    if not isinstance(obj, dict) or not isinstance(obj.get("inputs"), dict):
        return None
    fields = {f: obj["inputs"][f] for f in model.FIELDS if f in obj["inputs"]}
    if not _is_int(fields.get("seq")) or not isinstance(fields.get("t"), (int, float)):
        return None
    return model.Inputs(**fields)


# --- the service ------------------------------------------------------------------------------------

class Service:
    """The loop. Every seam a test needs is an argument: the clocks, the sleep, the process look
    (`game`), the makers of the rig, the stream and the base. `make_stream(port, running)` is
    called with the settings' port."""

    def __init__(self, data_dir, dry=False, trace=False, clock=time.monotonic, wall=time.time,
                 sleep=time.sleep, cpu=time.process_time, game=None, make_rig=None,
                 make_stream=None, make_base=None, make_bindings=None, usb_seen=None):
        now = clock()
        self.data = Path(data_dir)
        self.dry, self.trace = bool(dry), bool(trace)
        self.clock, self.wall, self.sleep, self.cpu = clock, wall, sleep, cpu
        self.game = game if game is not None else sources.Game()
        self._make_rig = make_rig if make_rig is not None else (
            lambda: sources.Rig(clock=clock, base_buttons=self._rig_buttons, more=self._rig_more))
        self._make_stream = make_stream if make_stream is not None else (
            lambda port, running: sources.Stream(port, running, say=lambda text: self.logs.line("stream: %s" % text)))
        if make_base is None:
            make_base = (lambda: FakeBase(clock, info=DRY_INFO)) if self.dry else live_base
        self.paths = {name: self.data / name for name in (LOCK, STOP, STATUS, SETTINGS)}
        self.logs = Logs(self.data / "log", wall)
        self.settings, self.settings_word = settings_mod.DEFAULTS, "default"   # the settings in force
        self.master_named = False       # whether the file names a master (T1220, stage S3)
        self._usb_seen = usb_seen if usb_seen is not None else (lambda: sources.usb_seen(sources.BASE_IDS["AB9"]))
        self._ab9_seen = False          # Windows has listed an AB9: kept once seen
        self._started_as = None         # the base whose own start is the master in force, or None
        self._stamp = None
        self.model = model.Model()
        self.effects_state = effects.State()
        self.device = make_base()
        self.governor = governor.Governor(self.device, clock, state=self.effects_state)
        self.rig = self.stream = None
        self.bindings = make_bindings() if make_bindings is not None else sources.Bindings(clock=clock)
        self.held_base = None           # the base's model word at the last look (T1220) ...
        self._last_base = None          # ... and the last one held in this run
        self.buttons_from, self._buttons_line = BY_BUILTIN, None
        self._own = {}                  # {role the settings in force name: None, or why it has no button}
        self._rig_buttons, self._rig_more = (), {}     # the plan (`_rig_plan`) the rig was last made with ...
        self._plan_closed = None        # ... and when a rig was last closed for another one
        self._next_make = None
        self.base_open = False
        self.base_info = None
        self._next_open = None
        self._next_info = None
        self._open_fail = "base"
        self.sdk_word = None
        self.sdk_latched = False
        self.result = None
        self.state, self.why = None, None
        self.stream_why, self._next_why = None, None    # the stream's why while waiting for it (T981 A5)
        self.setup, self._next_setup = (), now          # what the setup lacks; None: not looked at again (T1155)
        self.looks = {}
        self._error_name = None
        self._called = False
        self._playing_cont = set()
        self._last_start = {}
        self._last_seq = None
        self._trace_fh = None
        self._torque = None             # the newest torque reading, (x, y), with --trace
        self._trace_presses = {"ab6": [], "mtq": []}   # presses since the last snapshot line (and a slot's)
        self._next_torque = None
        self._next_plist = self._next_settings = self._next_status = self._next_stop = now
        self._stop = False

    # --- life ---------------------------------------------------------------------------------
    def start(self):
        self.data.mkdir(parents=True, exist_ok=True)
        _unlink(self.paths[STOP])
        self.logs.trim()
        self._trim_traces()                       # with or without --trace: old files go
        self._look_settings()
        self.logs.line("start version=%s dry=%s cpu=%.3f" % (__version__, self.dry, self.cpu()))
        self._look_buttons()

    def run(self, max_steps=None):
        """The loop, until the stop file (or `max_steps`, for the tests)."""
        self.start()
        steps = 0
        try:
            while not self._stop:
                began = self.clock()
                delay = self.step()
                steps += 1
                if max_steps is not None and steps >= max_steps:
                    break
                self.sleep(max(0.0, delay - (self.clock() - began)))
        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()

    def shutdown(self):
        self._to_idle()
        self.logs.line("end cpu=%.3f mono=%.3f" % (self.cpu(), self.clock()))
        self._close_trace()
        _unlink(self.paths[STATUS])
        _unlink(self.paths[STOP])

    # --- the trace's files: one per game launch -------------------------------------------------
    def _open_trace(self):
        """At `game running` with --trace: a new `trace/trace-<UTC stamp>.jsonl` for this launch,
        then the folder trimmed (never this file). A file that cannot be opened leaves the launch
        without a trace and one log line; the loop goes on."""
        self._close_trace()
        folder = self.data / "trace"
        stamp = datetime.fromtimestamp(self.wall(), timezone.utc).strftime("%Y%m%d-%H%M%S")
        path = folder / ("trace-%s.jsonl" % stamp)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            self._trace_fh = open(path, "a", encoding="utf-8", newline="\n", buffering=1)
        except OSError as exc:
            self.logs.line("trace open failed %s" % type(exc).__name__)
            path = None
        self._trace_presses = {"ab6": [], "mtq": []}
        self._trim_traces(keep=path)

    def _close_trace(self):
        """At `game gone` and at the end: the launch's trace file closed."""
        fh, self._trace_fh = self._trace_fh, None
        if fh is not None:
            try:
                fh.close()
            except OSError as exc:
                self.logs.line("trace close failed %s" % type(exc).__name__)

    def _trim_traces(self, keep=None):
        removed = trim_traces(self.data / "trace", self.wall(), keep)
        if removed:
            self.logs.line("trace trimmed removed=%d" % removed)

    # --- one step of the loop -----------------------------------------------------------------
    def step(self):
        now = self.clock()
        if now >= self._next_stop:
            self._next_stop = now + STOP_CHECK_S
            if self.paths[STOP].exists():
                self._stop = True
        if now >= self._next_settings:
            self._next_settings = now + SETTINGS_S
            self._look_settings()
        if self._next_setup is not None and now >= self._next_setup:
            self._look_setup(now)
        if now >= self._next_plist:
            was = self.game.running
            self.game.look()
            self._next_plist = now + (sources.PLIST_S if self.game.running else limits.IDLE_S)
            if self.game.running != was:
                self.logs.line("game %s" % ("running" if self.game.running else "gone"))
                if self.trace:                    # one trace file per game launch
                    if self.game.running:
                        self._open_trace()
                    else:
                        self._close_trace()
        if self.game.running:
            self._tick(now)
            delay = limits.TICK_S
        else:
            if self.rig is not None or self.stream is not None or self.base_open:
                self._to_idle()
            self._look_buttons()
            self.looks = {}
            self.result = None
            self.stream_why, self._next_why = None, None
            self._set_state("idle", "")
            delay = min(IDLE_WAKE_S, limits.IDLE_S)
        if now >= self._next_status:
            self._write_status()
        return delay

    def _set_state(self, state, why):
        if (state, why) != (self.state, self.why):
            self.state, self.why = state, why
            self.logs.line("state %s why=%s cpu=%.3f mono=%.3f"
                           % (state, why.replace(" ", "_") or "-", self.cpu(), self.clock()))
            self._write_status()

    # --- settings (R31) -----------------------------------------------------------------------
    def _look_settings(self):
        """The file read when it moved, then the start of a master it does not name: Windows is asked for an
        AB9 only while that can matter, so at most once per SETTINGS_S."""
        self._read_settings()
        if not self.master_named and not self._ab9_seen:
            self._ab9_seen = self._usb_seen() is True
        self._start_master()

    def _start_master(self):
        """The settings in force made of the ones read, for the base held now (module text): called after every
        look at the file and every look at the rig, so before the governor's tick. A log line when an
        AB9's own start becomes the master, and one when it no longer is."""
        base = settings_mod.start_base(self.held_base, self._last_base, self._ab9_seen)
        self.settings = settings_mod.in_force(self.settings, self.master_named, base)
        if self.settings_word == "invalid":       # off: nothing starts and nothing ends
            return
        own = base if not self.master_named and base in settings_mod.BASE_START else None
        if own != self._started_as:
            was, self._started_as = self._started_as, own
            self.logs.line("master %s: %s" % (_plain(self.settings.master),
                                              "the %s's start (none is set)" % own if own is not None
                                              else "the %s's start ends" % was))

    def _read_settings(self):
        path = self.paths[SETTINGS]
        stamp = settings_mod.stamp(path)
        if stamp == self._stamp and self.settings_word != "invalid":
            return
        self._stamp = stamp
        new, word, self.master_named = settings_mod.load_named(path, self.settings)
        if word == "invalid":                     # off, as settings.load says since B1F (G7)
            new = new._replace(enabled=False)
        if word != self.settings_word:
            self.logs.line("settings %s" % word)
        if self.sdk_latched and new.enabled is not True:
            self.sdk_latched = False              # the switch seen off leaves the latch
        self.settings, self.settings_word = new, word
        if self.stream is not None:
            try:
                self.stream.set_port(new.stream_port)
            except Exception:
                pass

    # --- the sources ----------------------------------------------------------------------------
    def _look_setup(self, now):
        """What the setup lacks (`sources.setup_missing`), looked at again every RETRY_S only while
        something is missing. A stream made with no folder is closed once one is found; the tick makes
        it again (T1155). Words only."""
        try:
            found = tuple(sources.setup_missing())
        except Exception:
            found = ()
        if found != self.setup:
            self.setup = found
            self.logs.line("setup missing=%s" % (",".join(w.replace(" ", "_") for w in found) or "-"))
        lost = getattr(self.stream, "no_folder", False) is True
        if lost and sources.NO_FOLDER not in found:
            self._close_stream()
            lost = False
        self._next_setup = now + limits.RETRY_S if found or lost else None

    def _ensure_sources(self, now):
        if self.rig is not None and self.stream is not None:
            return
        if self._next_make is not None and now < self._next_make:
            return
        try:
            if self.rig is None:
                self._rig_buttons, self._rig_more = self._rig_plan()
                self.rig = self._make_rig()
            if self.stream is None:
                self.stream = self._make_stream(self.settings.stream_port, self.game.is_running)
                if getattr(self.stream, "no_folder", False) is True and self._next_setup is None:
                    self._next_setup = now + limits.RETRY_S     # gone since the start's look
        except Exception as exc:
            self.logs.line("source error %s" % type(exc).__name__)
            self._next_make = now + limits.RETRY_S

    def _read_rig(self):
        if self.rig is None:
            return sources.RigState(None, None, False), None
        try:
            state = self.rig.read()
        except Exception:
            state = sources.RigState(None, None, False)
        try:
            pid = self.rig.foreground()
        except Exception:
            pid = None
        front = None if pid is None else pid in self.game.pids
        return state, front

    def _rig_plan(self):
        """`rig_plan` of the map in force: what a rig is made with, and the one place that says so."""
        return rig_plan(self.bindings, self.settings.buttons, self.effects_state.buttons)

    def _look_buttons(self):
        """The saved bindings looked at for the base held now, and the map they give, with the player's own
        settings over it, put in force (module text, T1220). When the rig's plan is another than the one it was
        made with (the first half of it only on an AB9), the rig is closed, at most once in RETRY_S: the next
        tick makes it again. A log line at each change of what it comes to."""
        saved, self.held_base = self.bindings, getattr(self.rig, "base", None)
        self._last_base = self.held_base or self._last_base
        self._start_master()
        chosen = self.settings.buttons
        saved.look(self.held_base, joysticks_named(chosen))
        buttons, source = button_map(saved, self.held_base)
        buttons, lost = with_own(buttons, chosen, saved)
        if buttons == self.effects_state.buttons or effects.set_buttons(self.effects_state, buttons):
            self.buttons_from, self._own = source, {role: lost.get(role) for role, _pairs in chosen}
        modes = bindings.modes(saved.lines) if self.buttons_from == BY_BINDINGS else effects.BUILTIN_MODES
        if modes != self.effects_state.modes:
            effects.set_modes(self.effects_state, modes)
        followed, silent = self._button_words()
        line = ("read: %d followed, %d silent" % (len(followed), len(silent)) if self.buttons_from == BY_BINDINGS
                else "%s: %s" % ("read, this base is not in them" if saved.state == sources.READ else saved.state,
                                 "the built-in buttons" if self.buttons_from == BY_BUILTIN else "no buttons"))
        line += ", %d by your settings" % len(self._own) if self._own else ""
        if line != self._buttons_line:
            self._buttons_line = line
            self.logs.line("bindings %s" % line)
        base_buttons, more = self._rig_plan()
        moved = (self.held_base == "AB9" and base_buttons != self._rig_buttons) or more != self._rig_more
        now = self.clock()
        if self.rig is not None and moved and (self._plan_closed is None
                                               or now - self._plan_closed >= limits.RETRY_S):
            self._plan_closed = now
            rig, self.rig = self.rig, None
            try:
                rig.close()
            except Exception:
                pass

    def _button_words(self):
        """(the roles whose buttons are followed, {role: why not}) of the map in force. A role the settings
        name has their word and none of the bindings'; with a base held, a role with no button read is one of
        the second (`unread`)."""
        buttons = self.effects_state.buttons
        silent = sources.in_words(self.bindings.lines)[1] if self.buttons_from == BY_BINDINGS else {}
        silent.update(self._own)
        if self.rig is not None and self.held_base is not None:
            silent.update(unread(buttons, getattr(self.rig, "held", None), getattr(self.rig, "left", None)))
        silent = {role: silent[role] for role in bindings.ROLES if silent.get(role)}
        return [role for role in bindings.ROLES if buttons[role] and role not in silent], silent

    def _read_stream(self):
        if self.stream is None:
            return None, None
        try:
            snap, age = self.stream.latest()
        except Exception:
            return None, None
        if not (isinstance(age, (int, float)) and not isinstance(age, bool) and math.isfinite(age)):
            return None, None
        return snap, age

    # --- the base ------------------------------------------------------------------------------
    def _close_base(self):
        self.governor.close()                   # stops everything first; never raises
        self.base_open = False
        self.base_info = None
        self._torque = None

    def _open_base(self):
        self._write_status()                     # an open can hold the loop for 5 s
        word = None
        try:
            info = self.governor.open()
        except Exception as exc:
            module = type(exc).__module__ or ""
            name = type(exc).__name__
            if module.endswith("sdkfile") and name == "Mismatch":
                self.sdk_word, self.sdk_latched, word = "changed", True, "base"
            elif module.endswith("sdkfile") and name == "Missing":
                self.sdk_word, word = "missing", "sdk file"
            else:
                word = "base"
            self.logs.line("base open failed %s" % name)
            self.governor.close()
            self.base_open, self.base_info = False, None
            self._open_fail = word
            self._next_open = self.clock() + limits.RETRY_S
            return
        if not self.dry:
            self.sdk_word = "ok"
        self.base_open, self.base_info = True, info
        self._next_info = self.clock() + limits.RETRY_S
        self.logs.line("base open mode=%s" % ("ok" if mode_ok(info) else "not_ok"))

    def _base_waiting(self, now):
        """The base's part of `flags.waiting`: "", "sdk file", "cockpit", "base" or "base mode"."""
        if self.sdk_latched:
            return "base"
        if self.sdk_word == "missing" and not self.base_open:
            first = "sdk file"
        else:
            first = None
        if not self.game.cockpit:
            if self.base_open:
                self._close_base()
            return first or "cockpit"
        if self.result is not None and self.result.state == "fault":
            if self.base_open:
                self._close_base()
            return "base"
        if not self.base_open:
            if self._next_open is not None and now < self._next_open:
                return first or self._open_fail
            self._open_base()
            if not self.base_open:
                return "sdk file" if self.sdk_word == "missing" else "base"
        elif now >= self._next_info:
            self._next_info = now + limits.RETRY_S
            try:
                self.base_info = self.governor.info()
            except Exception as exc:
                self.logs.line("base info failed %s" % type(exc).__name__)
                self._close_base()
                self._next_open = self.clock() + limits.RETRY_S
                return "base"
        return "" if mode_ok(self.base_info) else "base mode"

    # --- the tick ------------------------------------------------------------------------------
    def _looks(self, now):
        self._ensure_sources(now)
        rig, front = self._read_rig()
        self._look_buttons()                      # the map for the base just read, before the governor's tick
        snap, age = self._read_stream()
        base_word = self._base_waiting(now)
        if snap is None and age is None:
            waiting = "stream"
        elif not rig.ready:
            waiting = "rig"
        else:
            waiting = base_word
        if waiting not in governor.WAITING_WHYS:
            waiting = ""
        now_rig = getattr(rig, "now", None)
        now_rig = now_rig if isinstance(now_rig, sources.RigNow) else None
        self.looks = {"switch": rig.switch, "knob": rig.knob, "front": front, "waiting": waiting,
                      "rig": rig.ready, "rig_now": now_rig,
                      "ab6": now_rig is not None and now_rig.ab6_held is not None,
                      "mtq": now_rig is not None and now_rig.mtq_held is not None,
                      "snap": snap, "age": age, "stream": age is not None}
        return self.looks

    def _govern(self, inputs, age, looks, error):
        flags = make_flags(looks.get("switch"), looks.get("knob"), looks.get("front"),
                           looks.get("waiting", "base") if not self.sdk_latched else "sdk file",
                           error, looks.get("rig_now"))
        self._called = True
        return self.governor.tick(inputs, age, flags, self.settings), flags

    def _tick(self, now):
        self._called = False
        looks = {}
        try:
            looks = self._looks(now)
            snap, age = looks["snap"], looks["age"]
            inputs = self.model.read(snap, now - age) if snap is not None else None
            result, flags = self._govern(inputs, age, looks, False)
            self._after(result, flags, inputs, now, looks)
            if self._error_name is not None:
                self.logs.line("internal error ends")
                self._error_name = None
        except Exception as exc:                  # R12: the loop never ends by an exception
            if self._error_name is None:
                self._error_name = type(exc).__name__
                self.logs.line("internal error begins %s" % self._error_name)
            if not self._called:
                try:
                    result, flags = self._govern(None, None, looks or {"waiting": ""}, True)
                    self._after(result, flags, None, now)
                except Exception:
                    pass
        try:
            self._look_why(now)
        except Exception:
            pass

    def _look_why(self, now):
        """`stream_why` (plan T981 stage A5): while the state is waiting for the stream, the stream's
        why() at most every WHY_S; None in every other state. Words only: a changed word is logged
        and written at once, and nothing else follows from it."""
        word = None
        if (self.state, self.why) == ("waiting", "stream") and self.stream is not None:
            if self._next_why is not None and now < self._next_why:
                return
            self._next_why = now + WHY_S
            try:
                got = self.stream.why()
            except Exception:
                got = None
            word = got if isinstance(got, str) and got in sources.WHY_WORDS else None
        else:
            self._next_why = None
        if word != self.stream_why:
            self.stream_why = word
            self.logs.line("stream why=%s" % (word.replace(" ", "_") if word else "-"))
            self._write_status()

    def _after(self, result, flags, inputs, now, looks=None):
        self.result = result
        if result.fault and self.base_open:
            self._close_base()
            self._next_open = self.clock() + limits.RETRY_S
            self.logs.line("base fault %s" % _word(result.error or ""))
        if result.state == "fault" and self.base_open:
            self._close_base()
        self._log_effects(result, now)
        rig = (looks or {}).get("rig_now")
        fh = self._trace_fh                      # open while the game runs, with --trace
        if self.trace and fh is not None:
            rig = self._trace_rig(rig)
        if self.trace and fh is not None and inputs is not None and inputs.seq != self._last_seq:
            self._last_seq = inputs.seq
            fh.write(trace_line(inputs, result.state, result.why, flags, rig,
                                self.effects_state, knob=result.knob))
            self._trace_presses = {"ab6": [], "mtq": []}
        if self.trace and fh is not None and result.state == "active":
            self._read_torque(now)
            fh.write(stick_line(now, rig.stick if rig is not None else None, self._torque))
        if self.dry and len(getattr(self.device, "calls", ())) > 2 * DRY_KEEP_CALLS:
            del self.device.calls[:-DRY_KEEP_CALLS]
        if self.sdk_latched:
            self._set_state("fault", "sdk file changed")
        else:
            self._set_state(result.state, result.why)

    def _trace_rig(self, rig):
        """The tick's RigNow with, as its presses, every press since the last snapshot line: a
        trace line is written only for a new snapshot (about every 63 ms, H1) and the loop ticks
        every TICK_S, so a press on a tick with no new snapshot would otherwise be missing from
        the trace. A device not readable now and with no press kept reads None."""
        if rig is None:
            return None
        kept = self._trace_presses
        more = rig.more
        for name, pressed in [("ab6", rig.ab6_pressed), ("mtq", rig.mtq_pressed)] + [
                (slot, part[1]) for slot, part in (more or {}).items()]:
            if pressed:
                kept.setdefault(name, []).extend(pressed)
        if more:
            more = {slot: (part[0], tuple(kept[slot]) if kept.get(slot) else part[1]) + part[2:]
                    for slot, part in more.items()}
        return rig._replace(
            more=more,
            ab6_pressed=tuple(kept["ab6"]) if kept["ab6"] or rig.ab6_pressed is not None else None,
            mtq_pressed=tuple(kept["mtq"]) if kept["mtq"] or rig.mtq_pressed is not None else None)

    def _read_torque(self, now):
        """With --trace while active: the base's torque reading through the governor, at most
        every TORQUE_S (R60). A reading that is not {"x": number, "y": number} is not kept; a raise
        is not known. A governor without `torque()` (before stage E2) reads nothing."""
        if self._next_torque is not None and now < self._next_torque:
            return
        self._next_torque = now + TORQUE_S
        read = getattr(self.governor, "torque", None)
        if not callable(read):
            return
        try:
            got = read()
        except Exception:
            return
        if isinstance(got, dict) and _number(got.get("x")) and _number(got.get("y")):
            self._torque = (float(got["x"]), float(got["y"]))

    def _log_effects(self, result, now):
        """The effect log's lines of one tick: a `start` for every one-shot sent and for every
        continuous play that begins, then the cues the chooser dropped, then an `end` for every
        name that left the governor's live continuous records (`Result.continuous`) this tick.
        Since T837 (T834 section 4) a continuous play is the governor's own record, not a name once
        sent continuous: a one-shot that shares a bed's name (the quantum exit thump, the tunnel's
        cues) gets no `end` line and holds no bed's back, and never hides a bed's `start`. A
        continuous send gets no `start` while its name was live last tick, or when one of its
        name got one this tick (`stiffness`'s two springs: one line).

        Since T852 (Dec 15) every `start` line (a dropped cue's too, one shape) also carries the sizes the governor shared each
        axis by: `cap` (limits.HARD_CAP_PCT), `spring_cap` (limits.SPRING_CAP_PCT) and `size`
        (effects.SIZE_PCT), so that the flight reader can restate section 13.5's shared bed factor
        for the flight as it was flown. On each start line, not a line of their own: every reader
        of the log keeps working, and the facts stand beside the plays they shaped. Log lines only:
        nothing sent changes."""
        wall = self.wall()
        started = set()                 # names whose continuous send got a start line this tick
        sizes = {"cap": _plain(float(limits.HARD_CAP_PCT)),
                 "spring_cap": _plain(float(limits.SPRING_CAP_PCT)),
                 "size": _plain(float(effects.SIZE_PCT))}
        for sent in result.sent:
            if sent.continuous:
                if sent.effect in self._playing_cont or sent.effect in started:
                    continue
                started.add(sent.effect)
            self._last_start[sent.effect] = wall
            self.logs.effect(dict({"t": _iso(wall, ms=True), "mono_ns": int(now * 1e9),
                                   "effect": sent.effect, "event": "start", "axis": sent.axis,
                                   "magnitude": round(float(sent.magnitude), 2),
                                   "duration_ms": sent.duration_ms, "why": _word(sent.why),
                                   "dry": self.dry, "sent": True}, **sizes))
        for effect, why in self._take_dropped():
            self.logs.effect(dict({"t": _iso(wall, ms=True), "mono_ns": int(now * 1e9),
                                   "effect": effect, "event": "start", "axis": None,
                                   "magnitude": None, "duration_ms": None,
                                   "why": _word(why + DROPPED), "dry": self.dry, "sent": False},
                                  **sizes))
        playing = set(result.continuous)
        for name in sorted(self._playing_cont - playing):
            self.logs.effect({"t": _iso(wall, ms=True), "mono_ns": int(now * 1e9),
                              "effect": name, "event": "end", "axis": None, "magnitude": None,
                              "duration_ms": None, "why": "", "dry": self.dry})
        self._playing_cont = playing

    def _take_dropped(self):
        """[(effect, why)] of the cues the chooser dropped since the last call (plan section
        13.16.5 step 4): `effects.State.dropped`, a list of {"effect", "why"} that the effects
        refill at each choosing. The list is emptied here once read, so a tick on which the
        effects did not choose (the gate shut, the same snapshot) cannot log a drop twice. An item
        whose effect is not a settings name, or whose why is not a string, is left out or blanked:
        only fixed words reach the log."""
        dropped = getattr(self.effects_state, "dropped", None)
        if not isinstance(dropped, list) or not dropped:
            return []
        items = list(dropped)
        del dropped[:]
        out = []
        for item in items:
            effect = item.get("effect") if isinstance(item, dict) else None
            if isinstance(effect, str) and effect in settings_mod.NAMES:
                why = item.get("why")
                out.append((effect, why if isinstance(why, str) else ""))
        return out

    def _close_stream(self):
        """The stream closed. Never raises."""
        stream, self.stream = self.stream, None
        if stream is None:
            return
        try:
            stream.close()
        except Exception:
            pass

    def _to_idle(self):
        if self.base_open or self.rig is not None or self.stream is not None:
            self._close_base()
        self._close_stream()
        for name in ("stream", "rig"):
            src = getattr(self, name)
            setattr(self, name, None)
            if src is not None:
                try:
                    src.close()
                except Exception:
                    pass
        self._next_open = None
        self._next_make = None
        self._playing_cont = set()

    # --- status.json (section 5.7, R29) --------------------------------------------------------
    def notes(self):
        """The sentences of NOTES for what is not there now (module text, T1155), each once."""
        words = list(self.setup)
        if self.state == "waiting":
            words.append((self.stream_why or self.why) if self.why == "stream" else self.why)
        if self.looks.get("rig_now") is not None and not self.looks.get("mtq"):
            words.append(NO_MTQ)
        if self.held_base is not None:            # T1220
            silent = self._button_words()[1]
            if self.buttons_from == BY_NONE:
                words.append(NO_BINDINGS)
            if any(why not in (bindings.NOT_ON_A_STICK, OFF_BY_SETTING) for why in silent.values()):
                words.append(SILENT_BUTTONS)
        return [NOTES[w] for w in dict.fromkeys(words) if w in NOTES]

    def status(self):
        r, looks = self.result, self.looks
        gate = dict.fromkeys(("seated", "pilot", "spaceship", "front", "fresh"))
        if r is not None and isinstance(r.gate, dict):
            for key in gate:
                value = r.gate.get(key)
                gate[key] = value if isinstance(value, bool) else None
        counts = getattr(self.governor, "counts", {}) or {}
        age = looks.get("age")
        info = self.base_info if isinstance(self.base_info, dict) else {}
        mode = info.get("mode")
        effs = {}
        # An effect sent under a name of its own that follows another's settings (the boost kick,
        # "boost_kick", follows "boost": effects.setting_name) shows under that setting's name.
        setting = getattr(effects, "setting_name", None)
        setting = setting if callable(setting) else (lambda e: e)
        playing = {setting(e) for e in (r.playing if r is not None else ())}
        lasts = {}
        for effect, when in self._last_start.items():
            name = setting(effect)
            lasts[name] = max(when, lasts.get(name, when))
        for name in settings_mod.NAMES:
            es = self.settings.effect(name)
            last = lasts.get(name)
            effs[name] = {"on": es.on, "strength": _plain(es.strength), "playing": name in playing,
                          "last": _iso(last) if last is not None else None}
        followed, silent = self._button_words()
        st = {
            "schema": 1, "version": __version__, "written": _iso(self.wall()),
            "state": self.state, "why": self.why, "dry": self.dry,
            "switch": r.switch if r is not None and r.switch in ("on", "off") else None,
            "knob": r.knob if r is not None and _is_int(r.knob) else None,
            "muted": r.muted if r is not None and isinstance(r.muted, bool) else None,
            "sources": {"game": bool(self.game.running), "stream": bool(looks.get("stream")),
                        "stream_age_ms": int(age * 1000) if isinstance(age, (int, float)) else None,
                        "stream_why": self.stream_why if (self.state, self.why) == ("waiting", "stream")
                        and self.stream_why in sources.WHY_WORDS else None,
                        "rig": bool(looks.get("rig")), "ab6": bool(looks.get("ab6")),
                        "mtq": bool(looks.get("mtq")),
                        "cockpit": bool(self.game.cockpit),
                        "sdk_file": self.sdk_word, "base": "open" if self.base_open else "closed",
                        "base_mode": _word(mode) if isinstance(mode, str) and _word(mode) else None},
            "base": self.held_base,
            "buttons": {"from": self.buttons_from, "followed": followed, "silent": silent},
            "gate": gate, "cap": _plain(float(limits.HARD_CAP_PCT)),
            "master": _plain(self.settings.master), "settings": self.settings_word,
            "effects": effs,
            "counts": {k: int(counts.get(k, 0)) for k in
                       ("commands", "refused", "faults", "lapsed", "errors")},
            "game_ffb_frames": int(self.model.ffb_frames), "notes": self.notes()}
        st["sources"]["stream_source"] = "sdk"     # the one reader there is (the key stays from when there were two)
        return st

    def _write_status(self):
        if self.state is None:                   # nothing worked out yet: no file with no state
            return
        self._next_status = self.clock() + STATUS_S
        try:
            write_whole(self.paths[STATUS], json.dumps(self.status(), separators=(",", ":")) + "\n",
                        fixed=True)
        except OSError:
            pass


def make_service(data_dir, dry=False, trace=False, **kw):
    """A Service; a live one with the console at the null device before `moza` is imported."""
    if not dry and "make_base" not in kw:
        console_to_null()
    return Service(data_dir, dry=dry, trace=trace, **kw)


# --- replay --------------------------------------------------------------------------------------

def format_call(call):
    args = " ".join(str(round(a, 3) if isinstance(a, float) else a) for a in call.args)
    return ("%.3f %s %s" % (call.t, call.method, args)).rstrip()


def _replay_items(path):
    """[(t, Inputs, RigNow or None)] from a trace of ours; its stick lines are skipped."""
    with open(path, "rb") as fh:
        head = fh.read(16)
    if not head.lstrip().startswith(b"{"):         # not JSON lines
        raise ValueError("not a trace")
    out = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            if isinstance(obj, dict) and "stick" in obj and "inputs" not in obj:
                continue                            # an active tick's stick line (plan 13.6)
            inputs = inputs_from_trace(obj)
            if inputs is None:
                raise ValueError("not a trace line")
            out.append((float(inputs.t), inputs, rig_from_trace(obj)))
    return out


def replay(path, cfg=None):
    """Run a trace through the effects and the governor onto a FakeBase at the file's own times, a
    tick every TICK_S, with every flag that allows play; the base's calls, as lines."""
    items = _replay_items(path)
    if not items:
        return []
    clock_t = [items[0][0]]
    clock = lambda: clock_t[0]
    fake = FakeBase(clock, info=DRY_INFO)
    gov = governor.Governor(fake, clock)
    gov.open()
    flag_kw = dict(switch=True if limits.SWITCH is not None else None,
                   knob=frozenset({limits.KNOB_DETENTS[0]}), front=True, waiting="")
    cfg = cfg if cfg is not None else settings_mod.DEFAULTS._replace(enabled=True)
    start, end = items[0][0], items[-1][0] + REPLAY_TAIL_S
    i, newest, k = 0, None, 0
    while True:
        now = round(start + k * limits.TICK_S, 9)
        if now > end + 1e-9:
            break
        clock_t[0] = now
        fresh = {"ab6": [], "mtq": []}             # the presses of every line this tick took
        while i < len(items) and items[i][0] <= now + 1e-9:
            newest = items[i]
            if newest[2] is not None:
                fresh["ab6"].extend(newest[2].ab6_pressed or ())
                fresh["mtq"].extend(newest[2].mtq_pressed or ())
            i += 1
        inputs = age = rig = None
        if newest is not None:
            age = now - newest[0]
            inputs, rig = newest[1], newest[2]
            if rig is not None:                     # a line's presses count at one tick only
                rig = rig._replace(
                    ab6_pressed=tuple(fresh["ab6"]) if rig.ab6_pressed is not None else None,
                    mtq_pressed=tuple(fresh["mtq"]) if rig.mtq_pressed is not None else None)
        gov.tick(inputs, age, make_flags(rig=rig, **flag_kw), cfg)
        k += 1
    return [format_call(c) for c in fake.calls if c.method != "open"]


# --- the commands ----------------------------------------------------------------------------------

def _data(args):
    return Path(args.data) if getattr(args, "data", None) else DATA


def cmd_run(args):
    data = _data(args)
    data.mkdir(parents=True, exist_ok=True)
    lock = take_lock(data / LOCK)
    if lock is None:
        if not args.background:
            print("scffb: another instance is running")
        return EXIT_LOCKED
    try:
        if not args.background:                  # before make_service: a live run's console ends there
            print(RUN_LINES[0] % (DRY_WORDS if args.dry else ""))
            print(RUN_LINES[1], flush=True)
        svc = make_service(data, dry=args.dry, trace=args.trace)
        svc.run()
    finally:
        release_lock(lock)
    return EXIT_OK


def task_word():
    """The logon task in a word: "installed", "not installed", or "not known" when the scheduler
    could not be asked (under the tests' fence it never is: task.Blocked)."""
    from . import task as task_mod
    try:
        return "installed" if task_mod.installed() else "not installed"
    except (task_mod.SchedulerError, OSError):
        return "not known"


def spoken(obj, wall, enabled=None):
    """The lines `status` prints for a status.json object: the state in a sentence, its words in
    brackets, how old it is when it is not fresh, that it is switched off when another state stands
    before that one (`enabled` is the settings file's; `idle` and `waiting` do), then `notes`. A state or
    a word SAYS does not know (a status of another version) is given as the words alone; nothing but
    fixed words, `_word`s and the file's own `notes` is printed."""
    def text(value):
        return _word(value) if isinstance(value, str) else ""
    state, why = text(obj.get("state")), text(obj.get("why"))
    parts = obj.get("sources") if isinstance(obj.get("sources"), dict) else {}
    words = [w for w in (state, why, text(parts.get("stream_why"))) if w] or ["not known"]
    say = SAYS.get((state, why), "Its state is not one this command knows.")
    if (state, why) == ("off", "settings") and obj.get("settings") == "invalid":
        say = OFF_INVALID
    if (state, why) == ("active", "") and obj.get("dry") is True:
        say = ACTIVE_DRY
    lines = ["the service is running%s. %s (%s)" % (DRY_WORDS if obj.get("dry") is True else "", say, ", ".join(words))]
    try:
        age = wall - datetime.strptime(obj["written"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    except (KeyError, TypeError, ValueError):
        age = None
    if age is None or age > STATUS_OLD_S:
        lines.append("that is its last word, %s: it may be stuck. Stop it, then start it again."
                     % ("of %d seconds ago" % age if age is not None else "of a time not known"))
    if enabled is False and state != "off":
        lines.append(OFF_TOO)
    notes = obj.get("notes")
    return lines + [n for n in (notes if isinstance(notes, list) else ()) if isinstance(n, str)]


def cmd_status(args):
    data = _data(args)
    if not lock_held(data / LOCK):
        print("scffb: no service is running")
        print("scffb: the logon task is %s" % task_word())
        for word in sources.setup_missing():
            print("scffb: %s" % NOTES[word])
        return EXIT_OK
    try:
        with open(data / STATUS, "r", encoding="utf-8") as fh:
            obj = json.load(fh)
    except (OSError, ValueError):
        print("scffb: the status file is not readable")
        return EXIT_FAILED
    if getattr(args, "json", False) or not isinstance(obj, dict):
        print(json.dumps(obj, indent=1))
        return EXIT_OK
    for line in spoken(obj, time.time(), settings_mod.load(data / SETTINGS)[0].enabled):
        print("scffb: %s" % line)
    print("scffb: every reading: python ffb/scffb.py status --json")
    return EXIT_OK


def look_for(backend, name):
    """One look for a device of the reader's: (held, what came of it in words or None when it is not there,
    the reader's fixed words of why not every button is read or None, the buttons left out)."""
    before = dict(getattr(backend, "refusals", {}))
    key = backend.find([name]).get(name)
    if key is not None:
        words, _axes, why = backend.recorded(key) or ("", 0, None)
        ask = getattr(backend, "unwatched", None)
        every = words == "all buttons"
        return (True, "found, " + ("every button read" if every else "the buttons bound on it read"),
                None if every else why, tuple(ask(key)) if callable(ask) else ())
    now = dict(getattr(backend, "refusals", {}))
    new = sorted(words for words, n in now.items() if n > before.get(words, 0))
    return False, "seen and not read: " + "; ".join(new) if new else None, None, ()     # there, but not readable


def _left_out(left):
    """The line under a device about the buttons it does not have, in a list; [] with none."""
    return ["  not on this device: button%s %s" % ("" if len(left) == 1 else "s", ", ".join(map(str, left)))] if left else []


def look_for_base(backend):
    """(the held base's row of sources.BASES or None, the printed lines about it, the bound buttons it does
    not have) from a HID backend: each base's id looked for as the service does, the first one found being
    the base."""
    lines = []
    record = getattr(backend, "record_all", None)
    if callable(record):
        record()
    for row in sources.BASES:
        what = "Base: MOZA %s (%04X:%04X), " % ((row[1],) + row[2])
        held, words, why, left = look_for(backend, row[0])
        if words is not None:
            lines.append(what + words + (" (%s)" % why if why else ""))
        if held:
            return row, lines + _left_out(left), left
    return None, lines or ["Base: none found (looked for: %s)" % ", ".join(
        "MOZA %s, %04X:%04X" % ((word,) + ids) for _name, word, ids in sources.BASES)], ()


def look_for_more(saved, backend, plan):
    """(the slots of `plan`, the second half of `rig_plan`, held, {slot: the bound buttons it does not have},
    the printed lines): the other joysticks, each by its number in the bindings and its id."""
    held, left, lines = set(), {}, []
    for slot, (ids, _buttons_on_it) in plan.items():
        number = next(n for n, there in saved.profile.instances.items() if there == ids)
        try:
            there, words, _why, left[slot] = look_for(backend, slot)
        except Exception:                        # its words are not ours to print
            there, words, left[slot] = False, "could not be looked for", ()
        if there:
            held.add(slot)
        lines += ["Joystick %d (%04X:%04X): %s" % ((number,) + ids + (words or "not found",))] + _left_out(left[slot])
    return held, left, lines


def _where(lines):
    """The buttons of some `bindings.Line`s in words: "buttons 12, 13 on joystick 1"; "on joystick 1" for
    an input that is no button."""
    out = []
    for n in sorted({line.instance or 0 for line in lines}):
        found = sorted({line.button for line in lines if (line.instance or 0) == n and line.button is not None})
        what = "%s %s " % ("button" if len(found) == 1 else "buttons", ", ".join(map(str, found))) if found else ""
        out.append("%son joystick %s" % (what, n or "?"))
    return " and ".join(out)


def _where_named(pairs):
    """The same for pairs of the settings: "button 3 on the base and button 14 on joystick 2"; "-" for none."""
    words = {"base": "the base", "mtq": "the throttle"}
    out = []
    for word in dict.fromkeys(word for word, _n in pairs):
        found = sorted(n for there, n in pairs if there == word)
        out.append("%s %s on %s" % ("button" if len(found) == 1 else "buttons", ", ".join(map(str, found)),
                                    words.get(word) or "joystick " + word[2:]))
    return " and ".join(out) or "-"


def role_lines(saved, source, silent, chosen=()):
    """The `buttons` command's table: a line a role, and one more under it for what else the role is bound
    to and is not followed. `silent` ({role: a word}, `with_own`'s and `unread`'s) takes the outcome's place
    for a role whose followed buttons are not read. A role of `chosen`, a `settings.buttons`, has one line:
    the buttons named, without those that come to nothing unless all of them do."""
    rows, named = [], dict(chosen)
    for role in bindings.ROLES:
        if role in named:
            found = [(word, n) for word, n in named[role] if _slot(word, saved) is not None]
            rows.append((ROLE_WORDS[role], _where_named(found or named[role]), YOUR_SETTING,
                         silent.get(role, bindings.FOLLOWED)))
            continue
        if source != BY_BINDINGS:
            pairs = effects.BUILTIN[role] if source == BY_BUILTIN else ()
            slots = sorted({slot for slot, _b in pairs})
            rows.append((ROLE_WORDS[role], " and ".join(
                "%s %s on %s" % ("button" if len([1 for s, _b in pairs if s == slot]) == 1 else "buttons",
                                 ", ".join(str(b) for s, b in pairs if s == slot),
                                 "the base" if slot == sources.AB6 else "the throttle") for slot in slots) or "-",
                source, bindings.FOLLOWED if pairs else "no saved bindings"))
            continue
        mine = [line for line in saved.lines if line.role == role]
        label = ROLE_WORDS[role]
        for outcome in (bindings.FOLLOWED,) + sources.TELL_FIRST[:-1]:
            some = [line for line in mine if line.outcome == outcome]
            if some:
                own = any(line.source == bindings.FROM_BINDINGS for line in some)
                rows.append((label, _where(some), "your binding" if own else "stock",
                             silent.get(role, outcome) if outcome == bindings.FOLLOWED else outcome))
                label = "  and"
        if label != "  and":
            rows.append((label, "-", "-", bindings.NOT_ON_A_STICK))
    width = max(34, max(len(where) for _label, where, _source, _outcome in rows))
    return ["%-22s %-*s %-13s %s" % (label, width, where, by, outcome) for label, where, by, outcome in rows]


def button_report(saved, backend, chosen=()):
    """What `buttons` prints: ids and button numbers, and never a path, a serial or a device's name but the
    base's model. `backend` None: the game controllers could not be read; `chosen` the `settings.buttons`."""
    base, lines, left = None, ["Base: Windows' game controllers could not be read"], ()
    if backend is not None:
        try:
            base, lines, left = look_for_base(backend)
        except Exception:                        # its words are not ours to print
            pass
    word = None if base is None else base[1]
    saved.look(word, joysticks_named(chosen))
    buttons, source = button_map(saved, word)
    buttons, silent = with_own(buttons, chosen, saved)
    if backend is not None:
        held, missing, more = look_for_more(saved, backend, rig_plan(saved, chosen, buttons)[1])
        lines += more
        silent.update(unread(buttons, held, {sources.AB6: left, **missing}))
    lines.append("Saved bindings: %s" % {sources.READ: "found, read", sources.NO_FILE: "not found",
                                         sources.UNREADABLE: "found, not readable"}[saved.state])
    if saved.profile is not None:
        there = saved.profile.instances
        lines.append("Joysticks in your bindings: " + ("   ".join("%d: %s%s" % (
            n, "no id" if there[n] is None else "%04X:%04X" % there[n],
            " (the base)" if base is not None and there[n] == base[2] else "") for n in sorted(there)) or "none"))
        if word is not None and not saved.named:
            lines.append("This base is not among them%s. With it plugged in, load your bindings in the game once and "
                         "quit the game." % (", so the built-in buttons stand" if source == BY_BUILTIN else ""))
    elif source == BY_NONE:
        lines.append("Without them %s followed on this base. Quit the game once, so that it writes them."
                     % ("only the buttons you named are" if chosen else "no button is"))
    return lines + role_lines(saved, source, silent, chosen)


def cmd_buttons(args):
    chosen = settings_mod.load(_data(args) / SETTINGS)[0].buttons
    saved = sources.Bindings()
    saved.look(None, joysticks_named(chosen))    # first: a device is opened with its bound buttons watched
    try:
        backend = sources.default_backend(
            *rig_plan(saved, chosen, with_own(saved.buttons or bindings.EMPTY, chosen, saved)[0]))
    except Exception:
        backend = None
    try:
        for line in button_report(saved, backend, chosen):
            print(line)
    finally:
        if backend is not None:
            backend.close()
    return EXIT_OK


def cmd_stop(args):
    data = _data(args)
    if not lock_held(data / LOCK):
        print("scffb: no service is running")
        return EXIT_OK
    write_whole(data / STOP, "stop\n")
    end = time.monotonic() + STOP_WAIT_S
    while time.monotonic() < end:
        if not lock_held(data / LOCK):
            print("scffb: stopped")
            return EXIT_OK
        time.sleep(0.1)
    print("scffb: the service did not stop in time")
    return EXIT_FAILED


def _set_value(key, text):
    """(path in the settings object, value), or None for a key or value not allowed. The value None, of a
    role of `buttons` alone, takes the entry out."""
    low = text.strip().lower()
    parts = key.split(".")
    if len(parts) == 2 and parts[0] == "buttons" and parts[1] in settings_mod.BUTTON_ROLES:
        if low == "auto":
            return parts, None
        taken = settings_mod.from_obj({"buttons": {parts[1]: text}}).buttons      # the file's own rules
        return (parts, settings_mod.button_text(taken[0][1])) if taken else None
    if key == "enabled" or (len(parts) == 2 and parts[0] in settings_mod.NAMES
                            and parts[1] == "on"):
        if low not in ("true", "false"):
            return None
        value = low == "true"
    elif key == "master" or (len(parts) == 2 and parts[0] in settings_mod.NAMES
                             and parts[1] == "strength"):
        try:
            value = float(low)
        except ValueError:
            return None
        if not math.isfinite(value) or not 0 <= value <= 100:
            return None
        value = _plain(value)
    else:
        return None
    return (parts if len(parts) == 2 else [key]), value


def cmd_set(args):
    data = _data(args)
    parsed = _set_value(args.key, args.value)
    if parsed is None:
        print("scffb: set takes enabled true|false, master 0-100, <effect>.on true|false or "
              "<effect>.strength 0-100, or buttons.<role> base:N | mtq:N | js<K>:N | none | auto (roles: %s)"
              % ", ".join(settings_mod.BUTTON_ROLES))
        return EXIT_USAGE
    path = data / SETTINGS
    current, word, named = settings_mod.load_named(path)
    if word == "invalid":
        print(INVALID_LINE)
        return EXIT_FAILED
    obj = settings_mod.to_obj(current, named)     # a master not named stays so, unless it is the key
    keys, value = parsed
    if keys[0] == "buttons":
        obj["buttons"] = {**obj.get("buttons", {}), keys[1]: value}      # a None is left out as it is read back
    elif len(keys) == 2:
        obj["effects"][keys[0]][keys[1]] = value
    else:
        obj[keys[0]] = value
    data.mkdir(parents=True, exist_ok=True)
    settings_mod.save(path, settings_mod.from_obj(obj), settings_mod.names_master(obj))
    print("scffb: %s follows the game's bindings again" % args.key if value is None else
          "scffb: %s set to %s" % (args.key, json.dumps(value)))
    return EXIT_OK


def cmd_replay(args):
    data = _data(args)
    cfg, word = settings_mod.load(data / SETTINGS)
    cfg = (settings_mod.DEFAULTS if word == "invalid" else cfg)._replace(enabled=True)
    try:
        lines = replay(args.file, cfg)
    except (OSError, ValueError, KeyError, TypeError):
        print("scffb: the file is not a trace this can read")
        return EXIT_FAILED
    for line in lines:
        print(line)
    return EXIT_OK


def register(subparsers):
    def data_arg(p):
        p.add_argument("--data", metavar="DIR", help="the service's data folder (default ffb/data)")

    p = subparsers.add_parser("run", help="run the service")
    p.add_argument("--dry", action="store_true", help="a FakeBase: no SDK, nothing sent")
    p.add_argument("--trace", action="store_true", help="write the model's Inputs to data/trace/")
    p.add_argument("--background", action="store_true", help="print nothing, not even that it runs (the logon task)")
    data_arg(p)
    p.set_defaults(func=cmd_run)
    p = subparsers.add_parser("status", help="say what the service is doing, and what is missing")
    p.add_argument("--json", action="store_true", help="the whole status file, as JSON")
    data_arg(p)
    p.set_defaults(func=cmd_status)
    p = subparsers.add_parser("stop", help="ask the running service to stop")
    data_arg(p)
    p.set_defaults(func=cmd_stop)
    p = subparsers.add_parser("set", help="change a setting")
    p.add_argument("key")
    p.add_argument("value")
    data_arg(p)
    p.set_defaults(func=cmd_set)
    p = subparsers.add_parser("replay", help="replay a trace through the effects")
    p.add_argument("file")
    data_arg(p)
    p.set_defaults(func=cmd_replay)
    p = subparsers.add_parser("buttons", help="say which base is found and which button plays which effect")
    data_arg(p)
    p.set_defaults(func=cmd_buttons)
