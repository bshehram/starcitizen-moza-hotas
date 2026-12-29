"""Reading a flight: a trace and the effect log of the same span -> the tuning evidence (plan T693
sections 13.6, 13.8 and 13.9; requirement R64). No device, no stream, nothing written.

    python ffb/scffb.py flight [TRACE] [--data DIR] [--log FILE ...]

TRACE is a `--trace` file of the service (default: the newest in DIR/trace/, DIR ffb/data). The
effect log is DIR/log/effects-YYYYMMDD.jsonl for the UTC days the trace spans (the trace's name
gives its start), or the `--log` files. Each effect log line is placed on the trace's clock by its
`mono_ns`, never by its wall time: the trace's `t` and the log's `mono_ns` are the same monotonic
clock of the service. The wall time is used only to leave out another boot's lines, whose
monotonic values may fall in the same range (an hour either side of the trace's span).

For each effect it prints its plays, its signals (worked out from the trace with section 13.4's
rules: `inputs`, `rig`, `fire_mode`, `load`, `q` and `state`), the signals with no play within
150 ms (missing), the plays with no signal within 150 ms (false), the signals the effect is
excused from (see below), and the stick's peak to peak during its plays and in the second before
each (the trace's `stick` lines, in percent of travel, on the effect's own axis). Then the false
and missing plays by time, and for each bed that played over 10 s the torque reading of its first
and last 2 s.

The judging units ("kinds") are finer than the effects: `boost` has its bed and its kick,
`quantum` its spool and its exit, `engines` on and off. An event (a one-shot) is matched by time:
a play within 150 ms of the signal. A spell (a bed or a cadence, live while its condition holds)
is matched by coverage (T760): its plays must cover it from its start to its end, leaving no
stretch over 150 ms unplayed that a play of a higher rank on its axis does not explain (`judge`
says which gaps the effects' own rules allow); a spell with no play within 150 ms of it is
missing; and a play is false when no spell of its kind is within 150 ms of it. Until T760 any
play overlapping a spell answered all of it, so a short play hid a long silent stretch. Signals
count only while the trace's state is `active` (the
gate), and the stream's one-shots not inside the settle window (0.5 s after a seat or a ship).
A line's state holds until the next line, or 0.3 s after it (FRESH_S, when the service's gate
closes on old data) when the stream stalled (T842). A press on the line after such a stall may be
from a tick with the gate closed: matched to a play from the line before, else excused "stale". A
trigger pressed and not held on a line was held between two lines: gunfire may play there.

Excused, not missing (each section 13.5's own rule, so a governor that keeps it is not faulted):
an event inside its `min_gap` after a play of its own slot ("gap"); an event while another event
plays on its axis, since two events of 70 do not fit one axis of 75 ("no room"); a bed or a
cadence spell covered whole by plays of a higher rank on its axis ("no room"); since T852 a bed
stretch the axis's shared factor puts under 1 % (rule 3, restated through the governor's own
`_plan` under the cap the effect log's start lines record: "shared"), and a thrust or stiffness
stretch at its floor only to the trace's rounding of `load` ("at the floor").

Mining and Salvage (section 13.10, stage E6, R70): the six of 13.10.4 are judged in the seat's mode
(T1082, `_mode`): the ship's own operator mode (`op_mode` in the trace's `inputs`) where it has a
word that names one, else the trace's own `knob` (the governor's resolved knob), which is all a
trace from before T1082 has; with the `rig` presses and the `tools` beliefs (13.10.6). In what
follows 4 is Mining and 5 Salvage. `module` (js1 12, 13, 14 on 4), `tool mode` (js1 24 on 4; js1 24 or 11 on 5),
`jettison` (MTQ 1 held 0.25 s on 4, timed from the line that carried the press) and `tractor` (js1
2 on 5) are events, matched as above; `laser` (the belief on, in 4) and `beam` (a salvage belief
on, in 5) are spells, and one on for HUM_MIN_S (0.3 s) or less may go unplayed. `tractor` is off
by default (N5) and judged only when settings.json switches it on. For each mode the trace holds,
13.10.7's figures follow the table: the time in the mode, the firing spells, their endings by word,
the mode's spells that ended with the belief on, in Mining the shares of lever moves and rocker
power presses in "on" time, and the stick's peak to peak during the hum. They are evidence and
move no exit code. A `start` line with `"sent": false` (a cue the effects dropped, 13.16.5) is no
play: it is left out and counted in the notes.

The wider set (section 13.16, stage E7c, RW8): the thirteen of 13.16.4 are judged from the trace's
own `inputs` and `rig` presses by the rules of their rows, restated here (a rule's own gap, kept
for every candidate outside the settle window whether it played or not, means a signal inside it
is none; the tunnel's opening, following and closing; the alarm's 0.3 s). The cues (`tunnel
entry`, `tunnel exit`, `proximity`, `proximity major`, `autopilot`, `shields up`, `shields down`,
`to nav`, `to scm`, `power on`, `air edge`, `liftoff`, `boost ready`, `ping`, `lights`, `night
vision`, `fuel quarter`, `fuel tenth`) are events, matched as above; a signal answered by a
`"sent": false` line of its own cue within 150 ms (the chooser dropped it, 13.16.5) is not missing
and is counted apart as "dropped". `tunnel bed` (the tunnel's bed, its size at 1 % or more of
torque) and `ground rush` are spells. While the restated tunnel is open `thrust` and `stiffness`
are not expected, and while the alarm is on `gunfire` is not (unless `ground_rush` is off in
settings.json). These rules need the trace's `tunnel` and `rush` keys (13.16.6), so a trace of a
service before section 13.16 is not judged on them. Per tunnel it prints the opening's time, the
snapshots from the opening reading to the speed standing still (the first line from which the
next TUNNEL_MOVED_N readings stay within TUNNEL_MOVED_MPS of it), the length and how it closed,
`tunnel_g`'s spread (the trace's own `tunnel_g` on the lines from TUNNEL_ARM_S after the opening,
the restated filter where a line has none: median, nine in ten by nearest rank, largest), the
bed's size spread from the same values, and the stick's peak to peak on x and y inside (from
TUNNEL_ARM_S) against the 5 s before; per `ground_rush` spell its length, the lowest radar
altitude and the largest sink rate. They are evidence and move no exit code.

`touchdown` is judged by the rule it has since T1082 (Dec 19, 2026): `landed` turning true under a
sink, the contact. A trace from before that has no `mode` beside its `knob`, and its touchdowns
played at a learned altitude, in the air, so it is not judged on them.

A trace written before section 13 (tonight's two, Dec 13) has none of the new fields. It is read
for what it has, and every kind whose fields it lacks is listed as not judged; the boost kick needs
`boost_critical`, which came with it. An effect switched off in DIR/settings.json is not judged
either: those settings are today's, not the flight's, and the output says so.

The sizes are the flight's own (T830): the beds' 1 % floor (R95) is judged at the size the
flight's effect log shows (`flight_size`: its largest event over its share at today's settings),
SIZE_PCT when the log has no event, and the output names a size that is not SIZE_PCT. A flight
flown before a change of the sizes is so judged as it was flown: the flight of Dec 14 at 5:20 PM
ran at 46.67 %, and judged at 30 % two thrust plays read false and one thrust signal missing.
`stiffness` is live at any load over LOAD_ZERO, as the governor plays it.

Exit 0 when no judged kind has a missing or a false play, 1 when one has, 2 when the trace or an
effect log cannot be read. Nothing personal is printed: no ship class, no entity, no wall time.
"""
import json
import math
import re
from bisect import bisect_left, bisect_right
from collections import deque, namedtuple
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import governor, limits, settings

FFB = Path(__file__).resolve().parent.parent
DATA = FFB / "data"
EXIT_OK, EXIT_FAULT, EXIT_UNREADABLE = 0, 1, 2

TOL_S = 0.150                  # a play and its signal within this (section 13.8)
BEFORE_S = 1.0                 # the stick's movement in the second before each play
LONG_BED_S = 10.0              # a bed that played over this gets its torque reading printed
EDGE_S = 2.0                   # ... of its first and its last 2 s
WALL_MARGIN_S = 3600.0         # the effect log's lines an hour either side of the trace's span

# Section 13.4's rules, written out again here so that a changed effect shows up as false or
# missing plays instead of moving the judge with it. As effects.py and limits.py name them. The size is
# read: it is the user's to change, and the log of a flight made with another says so (`flight_size`).
SETTLE_S = 0.5                 # limits.SETTLE_S
FRESH_S = 0.3                  # limits.FRESH_S: the gate closes on a snapshot older than this (T842)
SIZE_PCT = limits.SIZE_PCT     # every size (13.4), the user's "soft" cap: read, not restated, since T1063
FLOOR_PCT = 1.0                # a live bed or cadence under 1 % of torque is stopped (13.5 rule 4)
LOAD_ZERO = 0.25               # thrust and stiffness are 0 at this load, full at 1.0
THRUST_LOAD = LOAD_ZERO + (1.0 - LOAD_ZERO) * FLOOR_PCT / SIZE_PCT     # thrust at 1 %
# stiffness: live at any load over LOAD_ZERO (effects._over gives a coefficient over 0 there, and
# the governor plays a spring at any coefficient over 0: no floor, 13.5 rule 4 is the beds'). Until
# T830 the reader asked for coefficient 1 of 100 (a load of 0.2575), and a spring played at a load
# of 0.253 to 0.256 read false.
Q_MIN, Q_MAX = 50000.0, 120000.0          # effects.Q_MIN, Q_MAX (13.19 T1; were 2,000, 60,000)
BUFFET_Q = Q_MIN + (Q_MAX - Q_MIN) * FLOOR_PCT / SIZE_PCT              # buffet at 1 %
BUFFET_TAU_S = 0.5             # effects.BUFFET_TAU_S: the bed's size follows q's through this filter
WARN_GAP_S = 0.4               # effects.WARN_GAP_MS: the missile warning's beat, start to start
# 13.19.11 V6 (R95): the governor scales a size by the master and the effect's strength first and
# stops a bed under FLOOR_PCT of the result, so a bed is expected live only where its flight size
# times `share` (master / 100 x strength / 100, from DIR/settings.json now) reaches FLOOR_PCT.
# THRUST_LOAD and BUFFET_Q above are the share of 1; a share of 0 is never live (not judged).
# The flight size is SIZE_PCT unless the flight's own effect log shows another (`flight_size`,
# T830): a flight flown before a change of the sizes is judged at the sizes it was flown at, and
# `read_flight` folds the ratio into each share.
SETTING_OF = {"boost_kick": "boost"}      # effects.SETTING_OF: a log name -> its settings name
# T852 (Dec 15). A trace line's `load` is rounded: to 3 places until T852, to LOAD_PLACES since
# (service.LOAD_PLACES). A line within half a unit of its last place of a floor may have been
# either side of it, so `thrust` and `stiffness` are expected only where the line clears the floor
# by that band, and a play is not false where it reaches the floor within it (spells[kind + AT],
# excused "at the floor" when nothing played). A trace is read at LOAD_PLACES when one of its
# loads is not a whole number of thousandths (`load_band`). The trace of Dec 15 at +3035.266 and
# +3273.656 s read 0.275, thrust's floor, where the service's own load was 0.27461 to 0.27499.
LOAD_PLACES = 5
AT = " at the floor"
# 13.5 rule 3: on an axis the beds share what the events, the spring and the cadences leave of
# the cap by one factor, and a bed the factor puts under FLOOR_PCT is stopped. The reader restates
# the asked size of these beds (thrust from `load`, buffet from its filter, `_bed_ask`) and runs
# the governor's own `_plan` on them (`_starver`); a bed gap where every line gives the bed 0 is
# excused "shared". The cap and the spring's cap are the effect log's (`cap`, `spring_cap` on
# every start line since T852); for a log with none, today's limits only when the flight's size is
# today's SIZE_PCT, else not judged (read missing, as before).
SHARED_BEDS = ("thrust", "buffet")
_Ask = namedtuple("_Ask", "continuous rank")


def thrust_load(share=1.0):
    """The load at which thrust is live at `share`; None at 0."""
    if share <= 0:
        return None
    return LOAD_ZERO + (1.0 - LOAD_ZERO) * FLOOR_PCT / (SIZE_PCT * share)


def buffet_q(share=1.0):
    """The q at which buffet is live at `share`; None at 0."""
    if share <= 0:
        return None
    return Q_MIN + (Q_MAX - Q_MIN) * FLOOR_PCT / (SIZE_PCT * share)


LIT = ("MINOR_FLASHING", "MINOR_ON", "MAJOR_FLASHING", "MAJOR_ON")
GEAR_STATES = ("DEPLOYING", "RETRACTING", "DEPLOYED", "RETRACTED")
CM_MAX_DROP = 8
CM_MERGE_S = 0.150
TD_SINK, TD_HISTORY = 0.3, 3
QUANTUM_UNKNOWN_S = 2.0        # effects.QUANTUM_UNKNOWN_S: `jump` not known up to this long inside
                               # a spell keeps it; longer ends it silently (ruling F-B; was 0.5)
SPOOL_S = 3.0                  # effects.QUANTUM_SPOOL_S
EXIT_MIN_S = 5.0               # effects.QUANTUM_EXIT_AFTER_S
QUANTUM_EDGE_S = 1.0           # effects.QUANTUM_EDGE_S: a start needs `esp` true this recently
# Section 13.10.4's six (stage E6, R70): judged in the seat's mode (`_mode`, T1082), from the trace's
# `op_mode` and `knob`, `rig` presses and `tools` beliefs (13.10.6), as effects.py names them.
# SHIP_MODE is effects.SHIP_MODE: a word it lacks (TURRET, none) leaves the mode to the knob.
SHIP_MODE = {"COMBAT": 1, "FLIGHT": 1, "MISSILE": 2, "SCANNING": 3, "MINING": 4, "SALVAGE": 5,
             "QUANTUM_NAVIGATION": 0, "REFUEL": 0, "INACTIVE": 0}
MINING, SALVAGE = 4, 5                          # effects.TOOL_KNOB
MODULES, LASER_TYPE, SALVAGE_MODIFIER, TRACTOR_THROW = (12, 13, 14), 24, 11, 2     # js1
JETTISON, JETTISON_HOLD_S = 1, 0.25             # MTQ button 1, the binding's delayed_press
HUM_MIN_S = 0.3                                 # a belief on longer than this with no play: missing
LEVER_MOVE = 0.02                               # a lever move: `flaps` changes this much between lines
ROCKER = (22, 23)                               # js1: the rocker's power presses
BELIEF_WHYS = ("press", "release", "type", "mode", "seat", "lost", "speed", "broke")   # 13.10.5's words
# Section 13.16.4's thirteen (stage E7c, RW8), as effects.py names them.
EPS = 1e-6                                      # effects.HOLD_EPS_S
TUNNEL_G, TUNNEL_ARM_S, TUNNEL_MOVED_MPS, TUNNEL_MOVED_N = 150.0, 0.5, 0.5, 3
TUNNEL_EXIT_AFTER_S, TUNNEL_MAX_S, TUNNEL_G_LOST_S = 20.0, 150.0, 1.0
TUNNEL_PCT, TUNNEL_G_MAX, TUNNEL_G_TAU_S, TUNNEL_G_FLOOR, TUNNEL_G_FULL = SIZE_PCT, 80.0, 0.3, 5.0, 45.0
TUNNEL_BEFORE_S = 5.0                           # the stick in the 5 s before a tunnel
RUSH_SINK_ON, RUSH_TIME_ON_S, RUSH_SINK_OFF, RUSH_TIME_OFF_S, RUSH_CLEAR_S = 10.0, 2.0, 8.0, 2.5, 0.3
AP_WINDOW_S, MASTER_SEEN_S = 0.3, 1.0
AP_CONFIRM_S = 0.2                              # effects.AP_CONFIRM_S (13.21.3 AP1)
PROX_LIFTOFF_S = 5.0                            # effects.PROX_LIFTOFF_S (13.19 T4)
AIR_STEP, AIR_THIN, AIR_SPEED_MPS, AIR_LOOKBACK = 0.4, 0.02, 3.0, 4
BOOST_ARM_BELOW, BOOST_FULL = 0.5, 0.995
FUEL_MARKS, FUEL_MAX_FALL = ((0.25, "fuel quarter"), (0.10, "fuel tenth")), 0.05
PING = 20                                       # js1: "Activate Ping (Hold & Release)"
TRIGGER = 1                                     # js1: the trigger (effects.TRIGGER)
TAP = " tap"            # spells[kind + TAP]: where a play of kind may be, none expected (T842)
CUE_GAP_S = {"proximity": 3.0, "proximity major": 1.5, "shields up": 2.0, "shields down": 2.0,
             "master_mode": 1.0, "power": 3.0, "air_edge": 3.0, "liftoff": 3.0, "ping": 1.0,
             "switch": 0.3}
MINOR, MAJOR = ("MINOR_ON", "MINOR_FLASHING"), ("MAJOR_ON", "MAJOR_FLASHING")
DROPPED = " (dropped)"                          # service.DROPPED
NEED_TUNNEL = ("g_force", "master", "landed", "speed_mps", "tunnel")

# kind: its effect (the log's `effect`), axis ("x", "y" or "xy"), rank (0 event, 1 cadence,
# 2 bed, 3 the spring), shape ("event" or "spell"), min_gap in s, the gap's group, the fields the
# trace must have (in `inputs` or beside it).
Kind = namedtuple("Kind", "name effect axis rank shape gap group needs")
KINDS = (
    Kind("thrust", "thrust", "x", 2, "spell", None, None, ("load",)),
    Kind("boost", "boost", "y", 2, "spell", None, None, ("boost_engaged",)),
    Kind("boost kick", "boost", "y", 0, "event", 0.5, "boost kick",
         ("boost_engaged", "boost_critical")),
    Kind("gunfire", "gunfire", "y", 1, "spell", None, None,
         ("rig", "fire_mode", "master", "power_weapons", "weapons_ready")),
    Kind("hit", "hit", "x", 0, "event", 0.3, "hit", ("warn_hit",)),
    Kind("countermeasure", "countermeasure", "y", 0, "event", 0.15, "countermeasure",
         ("decoys", "noise")),
    Kind("missile launch", "missile_launch", "x", 0, "event", 0.4, "missile launch",
         ("rig", "fire_mode", "master", "power_weapons")),
    Kind("missile warning", "missile_warning", "x", 1, "spell", None, None, ("warn_misl",)),
    Kind("gear", "gear", "y", 0, "event", 0.3, "gear", ("gear",)),
    Kind("vtol", "vtol", "x", 0, "event", 0.3, "vtol", ("vtol",)),
    Kind("touchdown", "touchdown", "y", 0, "event", 1.0, "touchdown",
         ("vehicle_class", "landed", "vertical_speed_mps", "gear", "mode")),     # `mode`: T1082's rule
    Kind("buffet", "buffet", "x", 2, "spell", None, None, ("q",)),
    Kind("quantum spool", "quantum", "x", 2, "spell", None, None,
         ("jump", "gear", "landed", "esp", "g_safe")),
    Kind("quantum exit", "quantum", "x", 0, "event", None, None,
         ("jump", "gear", "landed", "esp", "g_safe")),
    Kind("stiffness", "stiffness", "xy", 3, "spell", None, None, ("load",)),
    Kind("engines on", "engines", "y", 0, "event", 1.0, "engines", ("power_engines",)),
    Kind("engines off", "engines", "y", 0, "event", 1.0, "engines", ("power_engines",)),
    Kind("laser", "laser", "x", 2, "spell", None, None, ("knob", "tools")),
    Kind("module", "module", "x", 0, "event", 0.3, "module", ("knob", "rig")),
    Kind("tool mode", "tool_mode", "y", 0, "event", 0.15, "tool mode", ("knob", "rig")),
    Kind("jettison", "jettison", "y", 0, "event", 1.0, "jettison", ("knob", "rig")),
    Kind("beam", "beam", "x", 2, "spell", None, None, ("knob", "tools")),
    Kind("tractor", "tractor", "x", 0, "event", 0.4, "tractor", ("knob", "rig")),
    # Section 13.16.4 (stage E7c): every cue is an event on its own axis whose gap its rule keeps
    # (so none here); the tunnel's bed and the alarm are spells.
    Kind("tunnel entry", "tunnel", "y", 0, "event", None, None, NEED_TUNNEL),
    Kind("tunnel bed", "tunnel", "x", 2, "spell", None, None, NEED_TUNNEL),
    Kind("tunnel exit", "tunnel", "y", 0, "event", None, None, NEED_TUNNEL),
    Kind("proximity", "proximity", "x", 0, "event", None, None, ("warn_prox", "landed")),
    Kind("proximity major", "proximity", "x", 0, "event", None, None, ("warn_prox", "landed")),
    Kind("ground rush", "ground_rush", "y", 1, "spell", None, None,
         ("landed", "radar_altitude_m", "vertical_speed_mps", "rush")),
    Kind("autopilot", "autopilot", "y", 0, "event", None, None,
         ("esp", "g_safe", "power_engines", "power_powerplants", "landed", "jump", "gear")),
    Kind("shields up", "shields", "x", 0, "event", None, None, ("warn_shld", "power_shields")),
    Kind("shields down", "shields", "x", 0, "event", None, None, ("warn_shld", "power_shields")),
    Kind("to nav", "master_mode", "y", 0, "event", None, None, ("master", "tunnel")),
    Kind("to scm", "master_mode", "y", 0, "event", None, None, ("master", "tunnel")),
    Kind("power on", "power", "y", 0, "event", None, None, ("power_powerplants",)),
    Kind("air edge", "air_edge", "x", 0, "event", None, None,
         ("atmospheric_density", "landed", "speed_mps", "tunnel")),
    Kind("liftoff", "liftoff", "y", 0, "event", None, None, ("landed", "power_engines", "tunnel")),
    Kind("boost ready", "boost_ready", "y", 0, "event", None, None,
         ("boost_reserves", "boost_engaged")),
    Kind("ping", "ping", "x", 0, "event", None, None, ("rig", "power_sensors", "power_powerplants")),
    Kind("lights", "switch", "y", 0, "event", None, None, ("lights_on", "lamp")),
    Kind("night vision", "switch", "y", 0, "event", None, None, ("lights_on", "lamp")),
    Kind("fuel quarter", "fuel", "y", 0, "event", None, None, ("fuel_hydrogen",)),
    Kind("fuel tenth", "fuel", "y", 0, "event", None, None, ("fuel_hydrogen",)),
)
KIND = {k.name: k for k in KINDS}
WIDER = ("tunnel", "proximity", "ground_rush", "autopilot", "shields", "master_mode", "power",
         "air_edge", "liftoff", "boost_ready", "ping", "switch", "fuel")      # 13.16.4's order
EFFECTS = ("thrust", "boost", "gunfire", "hit", "countermeasure", "missile_launch",
           "missile_warning", "gear", "vtol", "touchdown", "buffet", "quantum", "stiffness",
           "engines", "laser", "module", "tool_mode", "jettison", "beam", "tractor") + WIDER
# The kind an effect's continuous play is (its start and end lines bound it).
CONTINUOUS = {"thrust": "thrust", "boost": "boost", "gunfire": "gunfire", "buffet": "buffet",
              "quantum": "quantum spool", "stiffness": "stiffness", "laser": "laser", "beam": "beam",
              "tunnel": "tunnel bed", "ground_rush": "ground rush"}
LINE_KEYS = ("rig", "fire_mode", "load", "q", "knob", "tools", "tunnel", "tunnel_g", "rush", "mode")

Snap = namedtuple("Snap", "t state get")
Play = namedtuple("Play", "kind t0 t1")
Drop = namedtuple("Drop", "kind t")           # a "sent": false line of a cue (13.16.5)
Finding = namedtuple("Finding", "t what kind detail")


class Unreadable(Exception):
    """A trace or an effect log this cannot read (exit 2)."""


def _num(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return float(value)
    return None


# --- reading ----------------------------------------------------------------------------------
def _json_lines(path):
    """The objects of a JSON lines file. A last line cut short (a power loss) is left out; any
    other line that is not a JSON object raises Unreadable. Returns (objects, cut)."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError) as e:
        raise Unreadable("%s: %s" % (Path(path).name, type(e).__name__))
    lines = text.split("\n")
    out, cut = [], False
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            obj = None
        if not isinstance(obj, dict):
            if i == len(lines) - 1:        # no newline after it: written in part
                cut = True
                continue
            raise Unreadable("%s: line %d is not a JSON object" % (Path(path).name, i + 1))
        out.append(obj)
    return out, cut


def read_trace(path):
    """(snapshots, stick lines, keys present, cut). A snapshot's `get(name)` reads `inputs`, then
    the line beside it (`rig`, `fire_mode`, `load`, `q`, since section 13.10.6 `knob` and `tools`,
    and since T1082 `mode`); a stick line is (t, stick, torque)."""
    objs, cut = _json_lines(path)
    snaps, sticks, keys = [], [], set()
    for obj in objs:
        t = _num(obj.get("t"))
        if t is None:
            raise Unreadable("%s: a line has no time" % Path(path).name)
        if isinstance(obj.get("inputs"), dict):
            values = dict(obj["inputs"])
            keys.update(values)
            for name in LINE_KEYS:
                if name in obj:
                    keys.add(name)
                    values[name] = obj[name]
            state = obj.get("state") if isinstance(obj.get("state"), str) else None
            snaps.append(Snap(t, state, values.get))
        elif "stick" in obj:
            sticks.append((t, _pair(obj.get("stick")), _pair(obj.get("torque"))))
        else:
            raise Unreadable("%s: a line is neither a snapshot nor a stick line" % Path(path).name)
    snaps.sort(key=lambda s: s.t)
    sticks.sort(key=lambda s: s[0])
    if not snaps:
        raise Unreadable("%s: no snapshot in it" % Path(path).name)
    return snaps, sticks, keys, cut


def _pair(value):
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return (_num(value[0]), _num(value[1]))
    return None


def trace_start(path):
    """The trace's start in UTC from its name (trace-YYYYMMDD-HHMMSS.jsonl), or None."""
    m = re.fullmatch(r"trace-(\d{8}-\d{6})\.jsonl", Path(path).name)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y%m%d-%H%M%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def log_files(log_dir, start, span_s):
    """The effect logs of the UTC days from `start` to `start + span_s`; every one when `start` is
    not known."""
    log_dir = Path(log_dir)
    if start is None:
        return sorted(log_dir.glob("effects-*.jsonl"))
    day, last = start.date(), (start + timedelta(seconds=span_s + 60)).date()
    out = []
    while day <= last:
        out.append(log_dir / ("effects-%s.jsonl" % day.strftime("%Y%m%d")))
        day += timedelta(days=1)
    return out


def _wall(text):
    if not isinstance(text, str):
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def read_log(paths, t_first, t_last, start=None):
    """(the effect log's lines in the trace's span as (t, effect, event, why, duration_ms,
    magnitude, sizes) on the trace's clock, files not found, cut, dropped); `sizes` is a start
    line's (cap, spring_cap, size) since T852, else None (`_log_sizes`). A line is in the span by its
    mono_ns; with
    `start` its wall time must also lie within WALL_MARGIN_S of the trace's span (another boot). A
    `start` line with `"sent": false` is a cue the effects' chooser dropped (section 13.16.5): no
    play, so it is left out of the lines and listed apart (`dropped`, in the span, as (t, effect,
    its why without " (dropped)"))."""
    lines, missing, cut, dropped = [], [], False, []
    lo_wall = hi_wall = None
    if start is not None:
        lo_wall = start - timedelta(seconds=WALL_MARGIN_S)
        hi_wall = start + timedelta(seconds=(t_last - t_first) + WALL_MARGIN_S)
    for path in paths:
        if not Path(path).is_file():
            missing.append(Path(path).name)
            continue
        objs, was_cut = _json_lines(path)
        cut = cut or was_cut
        for obj in objs:
            mono = obj.get("mono_ns")
            if not (isinstance(mono, int) and not isinstance(mono, bool)) \
                    or not isinstance(obj.get("effect"), str) \
                    or obj.get("event") not in ("start", "end"):
                continue
            t = mono / 1e9
            if not (t_first - TOL_S <= t <= t_last + TOL_S):
                continue
            if lo_wall is not None:
                wall = _wall(obj.get("t"))
                if wall is None or wall.tzinfo is None or not (lo_wall <= wall <= hi_wall):
                    continue
            why = obj.get("why") if isinstance(obj.get("why"), str) else ""
            if obj.get("sent") is False:
                dropped.append((t, obj["effect"],
                                why[:-len(DROPPED)] if why.endswith(DROPPED) else why))
                continue
            lines.append((t, obj["effect"], obj["event"], why, _num(obj.get("duration_ms")),
                          _num(obj.get("magnitude")), _log_sizes(obj)))
    lines.sort(key=lambda x: x[0])
    return lines, missing, cut, dropped


def _log_sizes(obj):
    """(cap, spring_cap, size) of a start line (service._log_effects, since T852), or None."""
    vals = tuple(_num(obj.get(k)) for k in ("cap", "spring_cap", "size"))
    if obj.get("event") != "start" or any(v is None or v < 0 for v in vals) \
            or not vals[0] > 0 or not vals[2] > 0:
        return None
    return vals


def flight_caps(lines, size):
    """caps(t) -> (cap, spring cap) the governor shared an axis by at `t`: the effect log's start
    line at or before `t` that records them (the first after it before any), or for a log with
    none, today's limits.HARD_CAP_PCT and SPRING_CAP_PCT when the flight's `size` is today's
    SIZE_PCT (T850's (b)), else None (not known: 13.5 rule 3 is not restated). Also the word for
    the output."""
    known = [(line[0], line[6]) for line in lines if len(line) > 6 and line[6] is not None]
    if known:
        times = [t for t, _v in known]

        def caps(t):
            i = max(0, bisect_right(times, t) - 1)
            return known[i][1][:2]
        return caps, "the effect log's, %g %%" % known[-1][1][0]
    if abs(size - SIZE_PCT) <= 0.005:
        today = (float(limits.HARD_CAP_PCT), float(limits.SPRING_CAP_PCT))
        return (lambda t: today), "today's, %g %% (the log records none)" % today[0]
    return None, None


def kind_of(effect, why):
    """The kind a start line plays, by its effect and its fixed `why` word (13.6); None when it is
    none of section 13.4's."""
    if effect in ("boost", "boost_kick"):
        return "boost kick" if effect == "boost_kick" or why == "boost kick" else "boost"
    if effect == "quantum":
        return "quantum exit" if why == "quantum exit" else "quantum spool"
    if effect == "engines":
        return "engines off" if why == "engines off" else "engines on"
    if effect == "tunnel":                      # 13.16.4 #21: two cues and the bed
        return why if why in ("tunnel entry", "tunnel exit") else "tunnel bed"
    if effect == "ground_rush":
        return "ground rush"
    if effect in WIDER:                         # a cue: its kind is its why word
        return why if why in KIND and KIND[why].effect == effect else None
    name = {"missile_launch": "missile launch", "missile_warning": "missile warning",
            "tool_mode": "tool mode"}.get(effect, effect)
    return name if name in KIND else None


def plays_of(lines, t_end):
    """(plays, unknown effect names). A continuous effect's play runs from its first start line to
    its end line (or the trace's end); a one-shot's for its `duration_ms`. When an effect's end
    line closes a span whose only start was a one-shot of the same effect name (a kick logged
    under `boost` hid the bed's own start: until T837 the service logged one start per effect name
    a tick, one-shots included), the
    bed is taken to have started with it, unless the end line comes no later than TOL_S after the
    one-shot's own end: until T837 (Dec 14) the service logged an end line for an effect name once
    any play of it was continuous, and so after a one-shot of that name too
    (`service._log_effects` kept its continuous effects by name), so such an end line is the
    one-shot's own (T830: the quantum exit's thump read as a spool of 0.25 s). Since T837 the
    service ends a name by the governor's live continuous records (`governor.Result.continuous`):
    a one-shot gets no end line and never hides a bed's start, but the logs written before it
    (kept 14 days) keep such lines, and this rule stays for them. A bed started with the one-shot
    that ended within that time is then not seen (its signal reads missing). A line may carry a
    sixth item, its magnitude (`read_log`); it is not read here."""
    plays, unknown, open_at = [], set(), {}     # effect -> (start, own line, the one-shot's end)
    for t, effect, event, why, dur, *_rest in lines:
        if event == "end":
            if effect in open_at:
                t0, own, shot_end = open_at.pop(effect)
                if own or t > shot_end + TOL_S + 1e-9:
                    plays.append(Play(CONTINUOUS[effect], t0, t))
            continue
        kind = kind_of(effect, why)
        if kind is None:
            unknown.add(effect)
            continue
        if kind == CONTINUOUS.get(effect):
            if not open_at.get(effect, (None, False, None))[1]:
                open_at[effect] = (t, True, None)
            continue
        t1 = t + (dur or 0.0) / 1000.0
        if effect in CONTINUOUS and effect not in open_at:
            open_at[effect] = (t, False, t1)   # a bed only if an end line follows, later
        plays.append(Play(kind, t, t1))
    for effect, (t, own, _shot_end) in open_at.items():
        if own:
            plays.append(Play(CONTINUOUS[effect], t, max(t, t_end)))
    plays.sort(key=lambda p: (p.t0, p.kind))
    return plays, unknown


def flight_size(lines, scales):
    """The size the flight's effects were sent at before the master and their strengths, in % of
    torque, as its effect log shows it (T830), or None when it shows none: the largest magnitude of
    a start line of an event kind (every one-shot and cue is SIZE_PCT before the scaling, and the
    governor sends one at its size or lowered, never raised) divided by its share at `scales`
    (the master and its effect's strength in settings.json now, as R95 reads them), at most 100.
    Lines of the old 5-item shape, with no magnitude, are not read."""
    master = scales.get("master", 100) / 100.0
    best = None
    for line in lines:
        if len(line) < 6 or line[2] != "start" or line[5] is None:
            continue
        kind = kind_of(line[1], line[3])
        share = master * scales.get(SETTING_OF.get(line[1], line[1]), 100) / 100.0
        if kind is None or KIND[kind].shape != "event" or share <= 0:
            continue
        size = min(100.0, line[5] / share)
        best = size if best is None else max(best, size)
    return None if best is None or best <= 0 else round(best, 2)


# --- the signals (13.4) -----------------------------------------------------------------------
def _until(snaps, i):
    """Where line i's state ends: at the next line, or FRESH_S after it when the next comes later.
    The service's gate closes on a snapshot older than FRESH_S (`fresh`, 13.10.5 rule 4), and the
    trace writes a line only for a new snapshot, so a stall of the game's stream leaves no line of
    the gate's closing (the trace of Dec 15 at +785.157 s: nothing for 1.25 s, thrust and stiffness
    ended 0.33 s after the last line). Until T842 a line's state held until the next line."""
    if i + 1 >= len(snaps):
        return snaps[i].t
    return min(snaps[i + 1].t, snaps[i].t + FRESH_S)


def _active_spans(snaps):
    """[(a, b)] where the state was `active`: a line's state holds until `_until`."""
    spans = []
    for i, s in enumerate(snaps):
        if s.state != "active":
            continue
        b = _until(snaps, i)
        if spans and abs(spans[-1][1] - s.t) < 1e-9:
            spans[-1] = (spans[-1][0], b)
        else:
            spans.append((s.t, b))
    return spans


def _spells(snaps, live):
    """[(a, b)] where `live(snap)` and the state was `active`, each line until `_until`."""
    out = []
    for i, s in enumerate(snaps):
        if s.state != "active" or not live(s):
            continue
        b = _until(snaps, i)
        if out and abs(out[-1][1] - s.t) < 1e-9:
            out[-1] = (out[-1][0], b)
        else:
            out.append((s.t, b))
    return out


def _lit(value):
    return value in LIT


def _rig(s):
    rig = s.get("rig")
    return rig if isinstance(rig, dict) else None


def _armed(s):
    """Gunfire's conditions but the trigger: fire mode guns, `master` SCM, weapons on and ready."""
    return (s.get("fire_mode") == "guns" and s.get("master") == "SCM"
            and s.get("power_weapons") is True and s.get("weapons_ready") is True)


def _gunfire(s):
    rig = _rig(s)
    held = rig.get("ab6_held") if rig else None
    return isinstance(held, list) and TRIGGER in held and _armed(s)


def _gun_tap(s):
    """The trigger pressed since the line before, with gunfire's other conditions (T842). A line's
    rig is the rig of the tick that wrote it (the first tick that read its snapshot, `service.
    _after`), so a trigger held on ticks between two lines shows only as a press: the trace at
    +1168.110 s on Dec 15, where the service played gunfire for the one tick it saw js1 1 held."""
    pressed = _buttons(_rig(s), "ab6_pressed")
    return bool(pressed) and TRIGGER in pressed and _armed(s)


def _at_least(name, floor):
    def live(s):
        value = _num(s.get(name))
        return floor is not None and value is not None and value >= floor
    return live


def _over(name, floor):
    def live(s):
        value = _num(s.get(name))
        return value is not None and value > floor + 1e-9
    return live


def _tools(s):
    tools = s.get("tools")
    return tools if isinstance(tools, dict) else {}


def _mode(s):
    """The seat's mode on this line (T1082, effects.seat_mode restated): the ship's own word where
    SHIP_MODE has it, else the resolved knob. The trace's own `mode`, which is what the effects
    used, is not read: a wrong one shows as false and missing plays."""
    word = s.get("op_mode")
    return SHIP_MODE[word] if isinstance(word, str) and word in SHIP_MODE else s.get("knob")


def _belief(s, mode):
    """The trace's firing belief of `mode` on this line (section 13.10.6): Mining's laser, or any
    of Salvage's five beams; only with the seat in the mode."""
    if _mode(s) != mode:
        return False
    tools = _tools(s)
    return tools.get("laser") is True if mode == MINING else \
        (isinstance(tools.get("beams"), list) and bool(tools["beams"]))


def _buttons(rig, name):
    value = rig.get(name) if rig else None
    return set(b for b in value if isinstance(b, int)) if isinstance(value, list) else None


SPELL_RULES = {
    "thrust": _at_least("load", THRUST_LOAD),
    "stiffness": _over("load", LOAD_ZERO),
    "boost": lambda s: s.get("boost_engaged") is True,
    "gunfire": _gunfire,
    "missile warning": lambda s: _lit(s.get("warn_misl")),
    "buffet": _at_least("q", BUFFET_Q),
    "laser": lambda s: _belief(s, MINING),
    "beam": lambda s: _belief(s, SALVAGE),
}


Jump = namedtuple("Jump", "start end ended silent")


def _jumps(snaps):
    """[Jump] of section 13.4's quantum rule as effects.quantum_exit keeps it (row 12 with the
    lead's ruling F-B on review EV, Dec 13 about 7:45 PM, and 13.19 T2), restated line for line.
    A spell starts on a line with `jump` true, `gear` RETRACTED, `landed` false, `g_safe` false
    and `esp` read true on a line at most QUANTUM_EDGE_S before (the drive's own mark; every line
    counts for the mark, in the gate or not), unless the last spell ended silently and `jump` has
    not been read false since. Once started, nothing but `jump` is read: it ends on a line with
    `jump` known false (`ended` that line's index, `silent` False: the exit thump when it lasted
    EXIT_MIN_S), or silently (`silent` True, no thump) on the first line read more than
    QUANTUM_UNKNOWN_S after the line where `jump` went not known: a not-known line that far on,
    or a known one after a hole that long. `ended` is None for a spell open at the trace's end.
    `end` is the time of the line that ended it (the trace's last line when open). Every line is
    read, active or not, as the effects read every snapshot; the gate is applied after."""
    out, start, unknown_since, esp_t, wait_false = [], None, None, None, False
    for i, s in enumerate(snaps):
        jump, t = s.get("jump"), s.t
        if s.get("esp") is True:
            esp_t = t
        if start is None:
            if jump is False:
                wait_false = False
            elif jump is True and not wait_false and s.get("gear") == "RETRACTED" \
                    and s.get("landed") is False and s.get("g_safe") is False \
                    and esp_t is not None and t - esp_t <= QUANTUM_EDGE_S + EPS:
                start, unknown_since = t, None
            continue
        if jump is None:
            if unknown_since is None:
                unknown_since = t
            if t - unknown_since > QUANTUM_UNKNOWN_S:
                out.append(Jump(start, t, i, True))
                start, unknown_since, wait_false = None, None, True
            continue
        if unknown_since is not None and t - unknown_since > QUANTUM_UNKNOWN_S:
            out.append(Jump(start, t, i, True))          # a longer stretch read only now (a hole)
            start, unknown_since, wait_false = None, None, jump is not False
            continue
        unknown_since = None
        if jump is True:
            continue
        out.append(Jump(start, t, i, False))
        start = None
    if start is not None:
        out.append(Jump(start, snaps[-1].t, None, False))
    return out


def _buffet_sizes(snaps):
    """{id(line): the buffet bed's size in % of torque before the master and strength}, by
    effects.buffet's filter restated: `q` over Q_MIN gives a target of SIZE_PCT times its place
    between Q_MIN and Q_MAX (at most 1), and the size moves toward it from the line before through
    BUFFET_TAU_S; `q` not known or at most Q_MIN sets the size to 0, and the next line over Q_MIN
    starts from 0 again (its own size 0: the filter has no line before). Every line is read, in the
    gate or not, as the effects read every snapshot."""
    out, pct, last = {}, 0.0, None
    for s in snaps:
        q = _num(s.get("q"))
        if q is None or q <= Q_MIN:
            pct, last = 0.0, None
        else:
            target = SIZE_PCT * min(1.0, (q - Q_MIN) / (Q_MAX - Q_MIN))
            if last is not None and s.t > last:
                pct += (target - pct) * (1.0 - math.exp(-(s.t - last) / BUFFET_TAU_S))
            last = s.t
        out[id(s)] = pct
    return out


def load_band(snaps):
    """Half a unit of the last place the trace's `load` was written to (T852): 0.000005 when one of
    its loads is not a whole number of thousandths (written at LOAD_PLACES), else 0.0005."""
    for s in snaps:
        value = _num(s.get("load"))
        if value is not None and abs(value - round(value, 3)) > 1e-9:
            return 0.5 * 10.0 ** -LOAD_PLACES
    return 0.0005


def _bed_ask(name, s, share, buffet):
    """The size a bed of SHARED_BEDS asks on line `s`, in % of torque after the master and its
    strength, as the governor stacks it (13.5 rule 3): thrust SIZE_PCT x its share x its place
    between LOAD_ZERO and a load of 1 (effects.thrust, effects._over), buffet its restated filter
    (`buffet`, `_buffet_sizes`) x its share; 0 when not asked."""
    if name == "thrust":
        load = _num(s.get("load"))
        if load is None or load <= LOAD_ZERO:
            return 0.0
        return SIZE_PCT * share.get("thrust", 1.0) * min(1.0, (load - LOAD_ZERO) / (1.0 - LOAD_ZERO))
    return buffet[id(s)] * share.get("buffet", 1.0)


def _starver(snaps, plays, caps, share, spring_share):
    """starved(kind, x, y): True when 13.5 rule 3's shared factor gave the bed `kind` under
    FLOOR_PCT on every active line of [x, y - TOL_S] (the last line at or before `x` when none
    lies there: the service stops a bed on the tick after the line that starves it, and starts it
    again within TOL_S of the line that frees it). Each line's axis is restated as the governor
    saw it: the beds of SHARED_BEDS on the axis with their asks (`_bed_ask`), and the spring's
    saturation as sent (the cap's `spring cap` x the spring's share, at most the spring cap) while
    a `stiffness` play is live on the tick that read the line (within TOL_S after it); then `governor.Governor._plan`, the governor's own stacking, with
    no event and no cadence (a gap the reader judges has no higher play on its axis). False for a
    kind outside SHARED_BEDS, when `caps` is None or gives None, and when another bed plays on the
    axis whose ask the reader does not restate."""
    times = [s.t for s in snaps]
    buffet = _buffet_sizes(snaps)

    def _on(p, t):            # live on the tick that read the line: within TOL_S after it
        return p.t0 <= t + TOL_S and p.t1 >= t

    def starved(kind, x, y):
        if caps is None or kind.name not in SHARED_BEDS:
            return False
        lines = [s for s in snaps[bisect_left(times, x - 1e-9):bisect_right(times, y - TOL_S)]
                 if s.state == "active"]
        if not lines:
            i = bisect_right(times, x + 1e-9) - 1
            lines = [snaps[i]] if i >= 0 else []
        if not lines:
            return False
        for s in lines:
            sizes = caps(s.t)
            if sizes is None:
                return False
            cap, spring_cap = sizes
            if any(KIND[p.kind].rank == 2 and p.kind not in SHARED_BEDS and _on(p, s.t)
                   and _axes_meet(KIND[p.kind].axis, kind.axis) for p in plays):
                return False
            beds = {}
            for name in SHARED_BEDS:
                ask = _bed_ask(name, s, share, buffet) if _axes_meet(KIND[name].axis, kind.axis) \
                    else 0.0
                if ask > 0 or name == kind.name:
                    beds[name] = (_Ask(True, 2), ask)
            if beds[kind.name][1] < FLOOR_PCT:
                return False          # not asked over its floor: not the factor's doing
            springs = {}
            if any(p.kind == "stiffness" and _on(p, s.t) for p in plays):
                springs["spring"] = (None, spring_cap * min(1.0, max(0.0, spring_share)))
            _play, keep = governor.Governor._plan(None, cap, 0.0, {}, beds, springs)
            if keep[kind.name][1] >= FLOOR_PCT:
                return False
        return True
    return starved


def _onsets(snaps, spans, share):
    """[(a, b, onset)] of buffet's spells: `onset` the time of the first line in [a, b) whose
    restated size (`_buffet_sizes`) at `share` reaches FLOOR_PCT, from which the governor plays
    the bed (13.5 rule 4 stops one under it); `b` when no line of the spell does (not expected).
    The spell itself stays the unfiltered `q` at the floor, so a play in the filter's fall after it
    is not false."""
    size, times, out = _buffet_sizes(snaps), [s.t for s in snaps], []
    for a, b in spans:
        onset = b
        for s in snaps[bisect_left(times, a - 1e-9):]:
            if s.t >= b:
                break
            if s.state == "active" and size[id(s)] * share >= FLOOR_PCT - 1e-9:
                onset = s.t
                break
        out.append((a, b, onset))
    return out


def _clip(spans, a, b):
    out = []
    for x, y in spans:
        lo, hi = max(x, a), min(y, b)
        if lo < hi or (lo == hi and x <= a <= y):
            out.append((lo, hi))
    return out


def _touchdowns(snaps):
    """The lines of the touchdown's signal, restated (13.4 #10 by T1082's rule): `landed` from false
    to true with the gear DEPLOYED, one of the last TD_HISTORY lines of the same ship class sinking
    at TD_SINK or more. The contact is `landed` itself; no altitude and no learned height is read."""
    out, cls_seen, before = [], object(), None
    sinks = deque(maxlen=TD_HISTORY)
    for s in snaps:
        cls, landed = s.get("vehicle_class"), s.get("landed")
        if cls != cls_seen:
            cls_seen = cls
            sinks.clear()
        sinks.append(_num(s.get("vertical_speed_mps")))
        worst = max((-v for v in sinks if v is not None), default=None)
        if before is False and landed is True and s.get("gear") == "DEPLOYED" \
                and worst is not None and worst >= TD_SINK:
            out.append(s)
        before = landed
    return out


# --- section 13.16.4's thirteen, restated (stage E7c) ------------------------------------------
# events: {kind: [(t, detail)]} of the cues inside the gate and outside the settle window; bed,
# tunnel, rush: the ids of the lines where the bed is live (1 % or more), a tunnel open, the alarm
# on (any state); tunnels and rushes: the records the figures print.
Wider = namedtuple("Wider", "events bed tunnel rush tunnels rushes")


def _gap_ok(cue_t, key, t):
    last = cue_t.get(key)
    return last is None or t - last >= CUE_GAP_S[key] - EPS


def _bed_pct(g):
    return TUNNEL_PCT * min(1.0, max(0.0, (g - TUNNEL_G_FLOOR) / (TUNNEL_G_FULL - TUNNEL_G_FLOOR)))


def _tunnel_step(tun, s, i, settling, tunnels):
    """13.16.4 #21, read with 13.21.3 TN1, on one line, as effects.tunnel: (the cue's word or None,
    the kept tunnel or None). A new tunnel's record is appended to `tunnels`; an ended one gets its
    `end` and `how`. `quiet` is the line's quiet (the settle window, g_force not known over
    TUNNEL_G_LOST_S, the speed not known), and `quiet_lines` lists the quiet lines' indexes: no bed
    is expected there, and the bed's filter starts again from 0 after them."""
    t, g, v = s.t, _num(s.get("g_force")), _num(s.get("speed_mps"))
    if tun is None:
        if settling or g is None or g < TUNNEL_G or s.get("master") != "NAV" \
                or s.get("landed") is not False or v is None:
            return None, None
        tun = {"i0": i, "t0": t, "g0": g, "v0": v, "moved": 0, "g": 0.0, "g_t": t, "lost": None,
               "quiet": False, "quiet_lines": [], "end": None, "how": None, "lines": []}
        tunnels.append(tun)
        return "tunnel entry", tun
    age, end, word, how, quiet = t - tun["t0"], False, None, None, False
    if age >= TUNNEL_MAX_S - EPS:
        end, how = True, "silently, at %d s" % TUNNEL_MAX_S
    else:
        if g is None:
            tun["lost"] = t if tun["lost"] is None else tun["lost"]
        else:
            tun["lost"] = None
        g_lost = tun["lost"] is not None and t - tun["lost"] > TUNNEL_G_LOST_S + EPS
        quiet = settling or g_lost or v is None
        tun["quiet"] = quiet
        if age < TUNNEL_ARM_S - EPS and v is not None:
            tun["v0"] = v                          # follows the newest reading for 0.5 s
        if v is not None:                          # not known: the run holds where it is
            tun["moved"] = tun["moved"] + 1 if abs(v - tun["v0"]) > TUNNEL_MOVED_MPS else 0
        if tun["moved"] >= TUNNEL_MOVED_N:
            end = True
            if age < TUNNEL_EXIT_AFTER_S - EPS:
                how = "silently, by the speed under %d s" % TUNNEL_EXIT_AFTER_S
            elif quiet:
                how = "silently, by the speed"
            else:
                word, how = "tunnel exit", "by the speed"
            if quiet:
                how += " (quiet)"
    if end:
        tun["end"], tun["how"] = t, how
        return word, None
    if quiet:
        tun["g"], tun["g_t"] = 0.0, None
        tun["quiet_lines"].append(i)
        return None, tun
    if g is not None:
        gt = min(max(g, 0.0), TUNNEL_G_MAX)
        if tun["g_t"] is not None and t > tun["g_t"]:
            tun["g"] += (gt - tun["g"]) * (1.0 - math.exp(-(t - tun["g_t"]) / TUNNEL_G_TAU_S))
        tun["g_t"] = t
    return None, tun


def _rush_step(rush, s, settling):
    """13.16.4 #23 on one line: whether the alarm is on after it. `rush` is {"on", "clear"}."""
    alt, vs = _num(s.get("radar_altitude_m")), _num(s.get("vertical_speed_mps"))
    sink, landed = (None if vs is None else -vs), s.get("landed")
    if settling:
        rush["on"], rush["clear"] = False, None
    elif not rush["on"]:
        rush["clear"] = None
        rush["on"] = landed is False and alt is not None and alt > 0 and sink is not None \
            and sink > RUSH_SINK_ON and alt / sink < RUSH_TIME_ON_S
    else:
        clear = landed is not False or alt is None or alt <= 0 or sink is None \
            or sink < RUSH_SINK_OFF or alt / sink > RUSH_TIME_OFF_S     # alt <= 0: 13.19 T3
        if not clear:
            rush["clear"] = None
        else:
            rush["clear"] = s.t if rush["clear"] is None else rush["clear"]
            if s.t - rush["clear"] >= RUSH_CLEAR_S - EPS:
                rush["on"], rush["clear"] = False, None
    return rush["on"]


def _cue_rules(s, prev, m, cue_t):
    """The cue rules of 13.16.4 on one line, in effects.CUE_RULES's order: [(why, gap keys,
    detail)]. `m` is the rules' memory, kept on every line whatever the state."""
    t, out = s.t, []

    def was(name):
        return None if prev is None else prev.get(name)
    # proximity (#22)
    now, before = s.get("warn_prox"), was("warn_prox")
    if was("landed") is True and s.get("landed") is False:          # 13.19 T4: a lift-off
        m["prox_lift_t"] = t
    lifted = m["prox_lift_t"] is not None and t - m["prox_lift_t"] < PROX_LIFTOFF_S - EPS
    if s.get("landed") is False and not lifted:
        if now in MAJOR and (before == "NOMINAL" or before in MINOR) \
                and _gap_ok(cue_t, "proximity major", t):
            out.append(("proximity major", ("proximity", "proximity major"),
                        "warn_prox %s -> %s" % (before, now)))
        elif now in MINOR and before == "NOMINAL" and _gap_ok(cue_t, "proximity", t):
            out.append(("proximity", ("proximity",), "warn_prox %s -> %s" % (before, now)))
    # autopilot (#24, read with 13.21.3 AP1): the fall is kept, the candidate AP_CONFIRM_S after
    # it with nothing changed; `wider` drops a kept fall in the settle window
    esp, safe = s.get("esp"), s.get("g_safe")
    if m["ap_pending"] is not None:
        if esp is not False or safe is not False or s.get("power_engines") is not True \
                or s.get("power_powerplants") is not True or s.get("landed") is not False \
                or (s.get("jump") is True and s.get("gear") != "DEPLOYED"):
            m["ap_pending"] = None
        elif t - m["ap_pending"] >= AP_CONFIRM_S - EPS:
            out.append(("autopilot", (), "esp and g_safe fell %.2f s before"
                        % (t - m["ap_pending"])))
            m["ap_pending"] = None
    if esp is True and safe is True:
        m["ifcs_on_t"], m["ap_armed"] = t, True
    elif esp is False and safe is False and m["ap_armed"]:
        m["ap_armed"] = False                          # once per falling, kept or not
        if m["ifcs_on_t"] is not None and t - m["ifcs_on_t"] <= AP_WINDOW_S + EPS \
                and s.get("power_engines") is True and was("power_engines") is True \
                and s.get("power_powerplants") is True and s.get("landed") is False \
                and not (s.get("jump") is True and s.get("gear") != "DEPLOYED"):
            m["ap_pending"] = t
    # shields (#25)
    now, before = s.get("warn_shld"), was("warn_shld")
    if before in MAJOR and now == "NOMINAL" and s.get("power_shields") is True \
            and _gap_ok(cue_t, "shields up", t):
        out.append(("shields up", ("shields up",), "warn_shld %s -> NOMINAL" % before))
    elif before == "NOMINAL" and now in MAJOR and was("power_shields") is True \
            and _gap_ok(cue_t, "shields down", t):
        out.append(("shields down", ("shields down",), "warn_shld NOMINAL -> %s" % now))
    # master_mode (#26)
    word, known = s.get("master"), m["master"]
    if word in ("SCM", "NAV"):
        if known is not None and word != known[0] and t - known[1] <= MASTER_SEEN_S + EPS \
                and _gap_ok(cue_t, "master_mode", t):
            out.append(("to nav" if word == "NAV" else "to scm", ("master_mode",),
                        "master %s -> %s" % (known[0], word)))
        m["master"] = (word, t)
    # power (#27)
    if was("power_powerplants") is False and s.get("power_powerplants") is True \
            and _gap_ok(cue_t, "power", t):
        out.append(("power on", ("power",), "power_powerplants false -> true"))
    # air_edge (#28)
    d, speed = _num(s.get("atmospheric_density")), _num(s.get("speed_mps"))
    if d is not None and s.get("landed") is False and speed is not None \
            and speed >= AIR_SPEED_MPS and _gap_ok(cue_t, "air_edge", t):
        for old in m["density"]:
            if old is not None and abs(d - old) >= AIR_STEP - 1e-9 and min(d, old) <= AIR_THIN:
                out.append(("air edge", ("air_edge",),
                            "atmospheric_density %.3f -> %.3f" % (old, d)))
                break
    m["density"].append(d)
    # liftoff (#29)
    if was("landed") is True and s.get("landed") is False and s.get("power_engines") is True \
            and _gap_ok(cue_t, "liftoff", t):
        out.append(("liftoff", ("liftoff",), "landed true -> false"))
    # boost_ready (#30)
    r = _num(s.get("boost_reserves"))
    if r is None:                                  # 13.21.3 BO1: not known ends the arming
        m["boost_armed"] = False
    elif r < BOOST_ARM_BELOW:
        m["boost_armed"] = True
    elif m["boost_armed"] and r >= BOOST_FULL - 1e-9 \
            and s.get("boost_engaged") is False:
        m["boost_armed"] = False
        out.append(("boost ready", (), "boost_reserves full again"))
    # switch (#32): the first of the two that changed, under one gap
    for name, why in (("lights_on", "lights"), ("lamp", "night vision")):
        now, before = s.get(name), was(name)
        if isinstance(now, bool) and isinstance(before, bool) and now != before:
            if _gap_ok(cue_t, "switch", t):
                out.append((why, ("switch",), "%s %s -> %s" % (
                    name, str(before).lower(), str(now).lower())))
            break
    # fuel (#33)
    now, before = _num(s.get("fuel_hydrogen")), _num(was("fuel_hydrogen"))
    if now is not None and before is not None and 0 <= before - now < FUEL_MAX_FALL:
        for mark, why in FUEL_MARKS:
            if before > mark >= now:
                out.append((why, (), "fuel_hydrogen %.3f -> %.3f" % (before, now)))
                break
    return out


def _ping_step(s, m, live):
    """13.16.4 #31's release on one line, as effects._ping on the rig's ticks: js1 20 not held now
    after a press counted while live (held at the line before, or pressed inside this line)."""
    held = _buttons(_rig(s), "ab6_held")
    if not live or held is None:
        m["ping_armed"] = False
        return False
    count = PING in (_buttons(_rig(s), "ab6_pressed") or ())
    fired = m["ping_armed"] and (count or PING not in held)
    if count and PING not in held:
        fired = True
    m["ping_armed"] = PING in held and (count or m["ping_armed"])
    return fired


def wider(snaps, keys, share=None):
    """Section 13.16.4's thirteen found again from the trace (a Wider). The tunnel and its bed
    need the trace's `tunnel` key, the alarm its `rush` key (13.16.6); the cues need their fields
    (KINDS' `needs` decide what is judged). Every rule runs on every line, as `effects.wanted` runs
    on every snapshot; a candidate marks its rule's gap, in the settle window too (13.21.3 ST1);
    it is a signal only outside the window and while the state is `active`. A quiet line of a
    tunnel (TN1) expects no bed."""
    scale = (share or {}).get("tunnel", 1.0)           # the bed's share of R95 (1: as sent)
    out = Wider({k.name: [] for k in KINDS if k.effect in WIDER and k.shape == "event"},
                set(), set(), set(), [], [])
    m = {"ifcs_on_t": None, "ap_armed": False, "ap_pending": None, "master": None,
         "boost_armed": False,
         "prox_lift_t": None,
         "ping_armed": False, "density": deque(maxlen=AIR_LOOKBACK)}
    cue_t, prev, settle_until, tun = {}, None, None, None
    rush, spell = {"on": False, "clear": None}, None
    for i, s in enumerate(snaps):
        appeared = s.get("in_vehicle") is True and (prev is None or prev.get("in_vehicle")
                                                    is not True)
        if appeared or s.get("entity_changed") is True:
            settle_until = s.t + SETTLE_S
        settling = settle_until is not None and s.t < settle_until
        active = s.state == "active"
        cands = []
        if "tunnel" in keys:
            was_open = tun
            word, tun = _tunnel_step(tun, s, i, settling, out.tunnels)
            if word == "tunnel entry":
                cands.append((word, (), "g_force %.1f in NAV" % tun["g0"]))
            elif word == "tunnel exit":
                cands.append((word, (), "the speed moved after %.1f s"
                              % (s.t - was_open["t0"])))
            if tun is not None:
                out.tunnel.add(id(s))
                if not tun["quiet"] and s.t - tun["t0"] >= TUNNEL_ARM_S - EPS:
                    tun["lines"].append((i, tun["g"]))
                    if _bed_pct(tun["g"]) * scale >= FLOOR_PCT:      # R95
                        out.bed.add(id(s))
        if "rush" in keys:
            if _rush_step(rush, s, settling):
                out.rush.add(id(s))
                if spell is None:
                    spell = []
                    out.rushes.append(spell)
                spell.append(i)
            else:
                spell = None
        cands += _cue_rules(s, prev, m, cue_t)
        if settling:
            m["ap_pending"] = None                     # 13.21.3 AP1: a kept fall ends there
        for why, gaps, detail in cands:                # ST1: marked in the window too
            for key in gaps:
                cue_t[key] = s.t
            if active and not settling:
                out.events[why].append((s.t, detail))
        if _ping_step(s, m, active) and not settling and s.get("power_sensors") is True \
                and s.get("power_powerplants") is True and _gap_ok(cue_t, "ping", s.t):
            cue_t["ping"] = s.t
            out.events["ping"].append((s.t, "js1 button %d released" % PING))
        prev = s
    return out


def signals(snaps, wide=None, off=(), share=None):
    """{kind: [(t, detail)]} for events and {kind: [(a, b)]} for spells, inside the gate (`buffet`'s
    as (a, b, onset), `_onsets`). Events of
    the stream are not counted inside the settle window. With `wide` (a Wider) the thirteen of
    section 13.16 join, `thrust` and `stiffness` are not expected while a tunnel is open, nor
    `gunfire` while the alarm is on (unless `ground_rush` is in `off`).

    Since T842: a signal of a press (`missile launch`, `_tool_presses`) on a line more than FRESH_S
    after the line before is "stale", (t, detail, the line before's t): the service's trace keeps
    every press since its last line, those of ticks while its gate was closed by the stall included
    (`service._trace_rig`), so the press may have been sent before the gate closed or never
    (`judge`). And `spells["gunfire" + TAP]` holds (the line before's t, t) of every line whose rig
    shows the trigger pressed with gunfire's other conditions (`_gun_tap`): a play of gunfire may be
    there, and none is expected."""
    events = {k.name: [] for k in KINDS if k.shape == "event"}
    prev, settle_until, cm_last, settled = None, None, None, set()
    hold = None                       # jettison: [the line that pressed MTQ 1, fired] while held
    for s in snaps:
        appeared = s.get("in_vehicle") is True and (prev is None or prev.get("in_vehicle")
                                                    is not True)
        if appeared or s.get("entity_changed") is True:
            settle_until = s.t + SETTLE_S
        settling = settle_until is not None and s.t < settle_until
        active = s.state == "active"
        stale = prev is not None and s.t - prev.t > FRESH_S + 1e-9     # after a stall (T842)
        if active and not settling:
            settled.add(id(s))

        def fire(kind, detail, stream=True, press=False):
            if active and not (stream and settling):
                events[kind].append((s.t, detail, prev.t) if press and stale else (s.t, detail))
        if prev is not None:
            if prev.get("boost_engaged") is False and s.get("boost_engaged") is True:
                fire("boost kick", "boost_engaged false -> true")
            if prev.get("warn_hit") == "NOMINAL" and _lit(s.get("warn_hit")):
                fire("hit", "warn_hit NOMINAL -> %s" % s.get("warn_hit"))
            for name in ("gear", "vtol"):
                now, before = s.get(name), prev.get(name)
                if now in GEAR_STATES and before is not None and before != now:
                    fire(name, "%s %s -> %s" % (name, before, now))
            launched = None
            for name in ("decoys", "noise"):
                now, before = s.get(name), prev.get(name)
                if isinstance(now, int) and isinstance(before, int) \
                        and 1 <= before - now <= CM_MAX_DROP:
                    launched = launched or name
            if launched:
                merged = cm_last is not None and s.t - cm_last < CM_MERGE_S
                cm_last = s.t
                if not merged:
                    fire("countermeasure", "%s fell" % launched)
            before, now = prev.get("power_engines"), s.get("power_engines")
            if before is False and now is True:
                fire("engines on", "power_engines false -> true")
            if before is True and now is False:
                fire("engines off", "power_engines true -> false")
        rig = _rig(s)
        pressed = rig.get("ab6_pressed") if rig else None
        if isinstance(pressed, list) and 2 in pressed and s.get("fire_mode") == "missiles" \
                and s.get("master") == "SCM" and s.get("power_weapons") is True:
            fire("missile launch", "js1 button 2 pressed", stream=False, press=True)
        _tool_presses(s, rig, lambda kind, detail: fire(kind, detail, press=True))
        hold = _jettison(s, rig, hold, active, fire)
        prev = s
    for s in _touchdowns(snaps):
        if id(s) in settled:
            events["touchdown"].append((s.t, "landed false -> true, sinking"))
    rules = dict(SPELL_RULES)
    share = share or {}
    band = load_band(snaps)                        # the load's rounding (T852)
    floor = thrust_load(share.get("thrust", 1.0))  # R95
    rules["thrust"] = _at_least("load", None if floor is None else floor + band - 1e-12)
    rules["thrust" + AT] = _at_least("load", None if floor is None else floor - band)
    rules["stiffness"] = _over("load", LOAD_ZERO + band)
    rules["stiffness" + AT] = _over("load", LOAD_ZERO - band)
    rules["buffet"] = _at_least("q", buffet_q(share.get("buffet", 1.0)))
    if wide is not None:
        events.update(wide.events)
        tunnel, rush, bed = wide.tunnel, wide.rush, wide.bed
        for name in ("thrust", "stiffness", "thrust" + AT, "stiffness" + AT):   # X3: no tunnel
            rules[name] = (lambda rule: lambda s: rule(s) and id(s) not in tunnel)(rules[name])
        if "ground_rush" not in off:               # the alarm has gunfire's slot (X2)
            rules["gunfire"] = lambda s: _gunfire(s) and id(s) not in rush
        rules["tunnel bed"] = lambda s: id(s) in bed
        rules["ground rush"] = lambda s: id(s) in rush
    else:
        rules["tunnel bed"] = rules["ground rush"] = lambda s: False
    spells = {name: _spells(snaps, rule) for name, rule in rules.items()}
    tap = (lambda s: _gun_tap(s) and id(s) not in wide.rush) \
        if wide is not None and "ground_rush" not in off else _gun_tap
    spells["gunfire" + TAP] = [(snaps[i - 1].t if i else s.t, s.t)
                               for i, s in enumerate(snaps) if tap(s)]
    spells["buffet"] = _onsets(snaps, spells["buffet"], share.get("buffet", 1.0))
    spells["quantum spool"] = []
    active = _active_spans(snaps)
    for start, end, ended, silent in _jumps(snaps):
        spells["quantum spool"] += _clip(active, start, min(end, start + SPOOL_S))
        if ended is not None and not silent and end - start >= EXIT_MIN_S \
                and id(snaps[ended]) in settled:
            events["quantum exit"].append((end, "a jump of %.1f s ended" % (end - start)))
    return events, spells


def _tool_presses(s, rig, fire):
    """Section 13.10.4's presses (R67): `module` (js1 12, 13 or 14 in Mining), `tool mode` (js1 24
    in Mining; js1 24 or 11 in Salvage), `tractor` (js1 2 in Salvage). One signal a line, whatever
    the presses in it (the governor plays one a tick, then waits out its gap)."""
    pressed = _buttons(rig, "ab6_pressed") or set()
    mode = _mode(s)
    if mode == MINING and pressed & set(MODULES):
        fire("module", "js1 button %d pressed" % min(pressed & set(MODULES)))
    tools = {LASER_TYPE} if mode == MINING else ({LASER_TYPE, SALVAGE_MODIFIER}
                                                  if mode == SALVAGE else set())
    if pressed & tools:
        fire("tool mode", "js1 button %d pressed" % min(pressed & tools))
    if mode == SALVAGE and TRACTOR_THROW in pressed:
        fire("tractor", "js1 button %d pressed" % TRACTOR_THROW)


def _jettison(s, rig, hold, active, fire):
    """Section 13.10.4's `jettison` (R67): MTQ button 1 pressed in Mining and held, live, for
    JETTISON_HOLD_S: one signal on the first line the hold reaches it, timed from the line that
    carried the press. A release, the seat out of Mining, the MTQ not readable or the gate closed ends
    the hold (13.10.5 rule 4: a running hold is forgotten). Returns the hold, or None."""
    held, pressed = _buttons(rig, "mtq_held"), _buttons(rig, "mtq_pressed") or set()
    if not active or _mode(s) != MINING or held is None or JETTISON not in held:
        return None
    if JETTISON in pressed:
        hold = [s.t, False]                     # a new press (one inside the line too) starts it
    if hold is not None and not hold[1] and s.t - hold[0] >= JETTISON_HOLD_S - 1e-9:
        hold[1] = True
        fire("jettison", "MTQ button %d held %.2f s" % (JETTISON, s.t - hold[0]))
    return hold


# --- judging -------------------------------------------------------------------------------------
def _axes_meet(a, b):
    return bool(set(a) & set(b))


def _covered(spans, a, b):
    """True when the union of `spans` covers [a, b] (a point when a == b). A span that ends before
    `a` covers nothing (until T746 one did: a spell of 300 ms or less, judged at its middle, was
    excused as "no room" by any higher play earlier on its axis)."""
    pos, touched = a, False
    for x, y in sorted(spans):
        if y < pos - 1e-9:
            continue
        if x > pos + 1e-9:
            break
        pos, touched = max(pos, y), True
    return touched and pos >= b - 1e-9


def _unplayed(spans, a, b):
    """[(x, y)] the stretches of [a, b] that the union of `spans` leaves uncovered, in order."""
    out, pos = [], a
    for x, y in sorted(spans):
        if y <= pos:
            continue
        if x >= b:
            break
        if x > pos:
            out.append((pos, x))
        pos = y
        if pos >= b:
            break
    if pos < b:
        out.append((pos, b))
    return out


def judge(kind, events, spells, plays, drops=(), starved=None):
    """(signals, missing, false, excused, dropped) of one kind; the last four are lists of Finding.
    A signal a play does not answer is answered by a `"sent": false` line of its own cue within
    TOL_S (`drops`, section 13.16.5): "dropped", not missing.

    A spell is answered by coverage (T760; the plan names no rule, so this is the reader's):
    with a play of its own live within TOL_S of it, it is missing when the plays leave a stretch
    of it longer than TOL_S unplayed, from its start (`buffet`: from the restated filter's onset,
    `_onsets`) to its end. The plays count as they ran; a missile warning's beat until its next is
    due (WARN_GAP_S after its start, asked every snapshot and played once per its gap); a play of a
    higher rank on its axis (13.5: an event over a cadence or a bed, a cadence over a bed) covers
    its time widened by TOL_S, since the governor stops the lower one at the higher's start and
    has it back within two ticks of its end (rules 1 to 4). A stretch of TOL_S or less is the
    tick's lag, not silence. The 500 ms life and the re-sends leave no gap in the log: a bed is a
    play while the governor's record of it is live. Not excused, so read as missing: a bed that
    13.5 rule 3's shared factor puts under 1 % beside other beds on its axis (only a bed near its
    own floor; flight does not restate the sizes of the beds beside it), and a bed lapsed by the
    call budget (R13; the trace does not record it) [verify: not seen]. A spell with no play
    of its own near it is missing, or "no room" when higher plays cover it whole, as before T760
    (widened by TOL_S, as beside a play of its own, since T842: a bed between a kick and a cadence
    56 ms apart read missing, the trace of Dec 15 at +864.391 s); a hum of HUM_MIN_S or less may go
    unplayed (E6). Since T852 a bed's gap, or a bed spell with nothing played, that `starved` (from
    `_starver`) finds 13.5 rule 3's shared factor put under 1 % is excused "shared": seen three
    times (the trace of Dec 15 at +1594.594 s, T842: thrust at 1.28 % beside a buffet of 29.9 %
    and the spring's 16.67 % under the 40 % cap got 0.96 % and was stopped; the trace of Dec 15,
    8:34 AM, at +691.672 and +4954.094 s, T850). Until T852 it read missing, since no log recorded
    the cap. Also since T852 a stretch of a thrust or stiffness spell at its floor only to the
    trace's rounding (`spells[kind + AT]`) left unplayed is excused "at the floor", and a play
    there is not false.

    Since T842 a stale event signal (`signals`: a press on a line after a stall) is matched after
    the live ones, by any play from TOL_S before the line before it to TOL_S after it, and with none
    is excused "stale", never missing; and a play of a spell's kind inside `spells[kind + TAP]`
    (widened by TOL_S) is not false."""
    mine = [p for p in plays if p.kind == kind.name]
    missing, false, excused, dropped = [], [], [], []
    if kind.shape == "event":
        sigs = events[kind.name]
        group = [p for p in plays if KIND[p.kind].group == kind.group] if kind.group else mine
        unused = list(mine)                # one play answers one signal, the nearest first
        spare = [d for d in drops if d.kind == kind.name]          # and one drop one signal
        for t, detail in sorted(sig for sig in sigs if len(sig) < 3):
            near = [p for p in unused if abs(p.t0 - t) <= TOL_S]
            if near:
                unused.remove(min(near, key=lambda p: abs(p.t0 - t)))
                continue
            near = [d for d in spare if abs(d.t - t) <= TOL_S]
            if near:
                spare.remove(min(near, key=lambda d: abs(d.t - t)))
                dropped.append(Finding(t, "dropped", kind.name, detail))
                continue
            if kind.gap and any(t - kind.gap <= p.t0 < t for p in group):
                excused.append(Finding(t, "gap", kind.name, detail))
            elif any(p.kind != kind.name and KIND[p.kind].rank == 0
                     and _axes_meet(KIND[p.kind].axis, kind.axis)
                     and p.t0 <= t <= p.t1 + TOL_S for p in plays):
                excused.append(Finding(t, "no room", kind.name, detail))
            else:
                missing.append(Finding(t, "missing", kind.name, detail))
        for t, detail, since in sorted(sig for sig in sigs if len(sig) > 2):     # stale (T842)
            near = [p for p in unused if since - TOL_S <= p.t0 <= t + TOL_S]
            if near:
                unused.remove(min(near, key=lambda p: abs(p.t0 - t)))
                continue
            near = [d for d in spare if since - TOL_S <= d.t <= t + TOL_S]
            if near:
                spare.remove(min(near, key=lambda d: abs(d.t - t)))
                dropped.append(Finding(t, "dropped", kind.name, detail))
                continue
            excused.append(Finding(t, "stale", kind.name, "%s, %.2f s after the line before"
                                   % (detail, t - since)))
        for p in unused:
            false.append(Finding(p.t0, "false", kind.name,
                                 "no signal of its own within %d ms" % round(TOL_S * 1000)))
        return len(sigs), missing, false, excused, dropped
    sigs = [(sig[0], sig[1], sig[2] if len(sig) > 2 else sig[0]) for sig in spells[kind.name]]
    sure = [(a, b) for a, b, _o in sigs]
    at = kind.name + AT in spells     # thrust, stiffness: the load's rounding (T852)
    if at:
        sigs = [(a, b, a) for a, b in spells[kind.name + AT]]

    def sure_part(x, y):
        return sum(q - p for p, q in _clip(sure, x, y))
    higher = [(p.t0, p.t1) for p in plays if KIND[p.kind].rank < kind.rank < 3
              and _axes_meet(KIND[p.kind].axis, kind.axis)]
    beat = WARN_GAP_S if kind.name == "missile warning" else 0.0
    own = [(p.t0, max(p.t1, p.t0 + beat)) for p in mine]           # a beat counts until the next
    room = own + [(x - TOL_S, y + TOL_S) for x, y in higher]
    for a, b, onset in sigs:
        if onset >= b:
            continue                  # the bed's filter never reached the floor: not expected
        if kind.name in ("laser", "beam") and b - a <= HUM_MIN_S:
            continue                  # a belief on for HUM_MIN_S or less may go unplayed (E6)
        if any(p.t0 <= b + TOL_S and p.t1 >= a - TOL_S for p in mine):
            gaps = []
            for x, y in [g for g in _unplayed(room, onset, b) if g[1] - g[0] > TOL_S + 1e-9]:
                if starved is not None and starved(kind, x, y):        # 13.5 rule 3 (T852)
                    excused.append(Finding(x, "shared", kind.name,
                                           "%.2f s unplayed, the axis's shared factor under %g %%"
                                           % (y - x, FLOOR_PCT)))
                elif at and sure_part(x, y) <= TOL_S + 1e-9:                    # the rounding (T852)
                    excused.append(Finding(x, "at the floor", kind.name,
                                           "%.2f s unplayed, at its floor to the trace's rounding"
                                           % (y - x)))
                else:
                    gaps.append((x, y))
            if gaps:
                x, y = max(gaps, key=lambda g: g[1] - g[0])
                missing.append(Finding(x, "missing", kind.name,
                                       "live %.2f s, %.2f s of it unplayed (the longest %.2f s, "
                                       "%.2f s in)" % (b - a, sum(g[1] - g[0] for g in gaps),
                                                       y - x, x - a)))
            continue
        detail = "live %.2f s, nothing played" % (b - a)
        lo, hi = onset + TOL_S, b - TOL_S      # a play starts up to a tick after its signal
        if lo > hi:
            lo = hi = (onset + b) / 2.0
        if at and sure_part(a, b) <= 0.0:
            excused.append(Finding(a, "at the floor", kind.name,
                                   detail + ", at its floor to the trace's rounding"))
        elif higher and _covered([(x - TOL_S, y + TOL_S) for x, y in higher], lo, hi):
            excused.append(Finding(a, "no room", kind.name, detail))
        elif starved is not None and starved(kind, onset, b):
            excused.append(Finding(a, "shared", kind.name, detail + ", the axis's shared factor "
                                   "under %g %%" % FLOOR_PCT))
        else:
            missing.append(Finding(a, "missing", kind.name, detail))
    taps = spells.get(kind.name + TAP, ())
    for p in mine:
        if not any(a <= p.t1 + TOL_S and b >= p.t0 - TOL_S for a, b, _o in sigs) \
                and not any(a <= p.t1 + TOL_S and b >= p.t0 - TOL_S for a, b in taps):
            false.append(Finding(p.t0, "false", kind.name,
                                 "played %.2f s, its signal not live" % (p.t1 - p.t0)))
    return len(sigs), missing, false, excused, dropped


def _samples(sticks, a, b, index, closed=True):
    """The stick's (or the torque's, index 2) values in [a, b] ([a, b) with `closed` false), per
    axis: ([x ...], [y ...])."""
    xs, ys = [], []
    lo = bisect_left(sticks, a, key=lambda row: row[0])
    hi = (bisect_right if closed else bisect_left)(sticks, b, key=lambda row: row[0])
    for row in sticks[lo:hi]:
        pair = row[index]
        if pair is None:
            continue
        if pair[0] is not None:
            xs.append(pair[0])
        if pair[1] is not None:
            ys.append(pair[1])
    return xs, ys


def peak_to_peak(sticks, a, b, axis, closed=True):
    """The stick's largest peak to peak in [a, b] on `axis` ("x", "y" or "xy"), in percent of its
    travel (the stick reads 0 to 1); None with fewer than two readings."""
    xs, ys = _samples(sticks, a, b, 1, closed)
    best = None
    for name, vals in (("x", xs), ("y", ys)):
        if name in axis and len(vals) >= 2:
            pp = (max(vals) - min(vals)) * 100.0
            best = pp if best is None else max(best, pp)
    return best


def _median(vals):
    vals = sorted(vals)
    if not vals:
        return None
    n = len(vals)
    return vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2.0


def _torque(sticks, a, b, axis):
    xs, ys = _samples(sticks, a, b, 2)
    vals = xs if axis == "x" else ys
    return (sum(abs(v) for v in vals) / len(vals), len(vals)) if vals else (None, 0)


# --- Mining and Salvage's figures (13.10.7) -----------------------------------------------------
def _runs(snaps, live):
    """[(a, b, the index of the line that ended it or None)] of the lines where `live(snap)`, any
    state: a line holds until the next; a run reaching the trace's end has None."""
    out, start = [], None
    for i, s in enumerate(snaps):
        if live(s) and start is None:
            start = s.t
        elif not live(s) and start is not None:
            out.append((start, s.t, i))
            start = None
    if start is not None:
        out.append((start, snaps[-1].t, None))
    return out


def _flaps(s):
    rig = _rig(s)
    return _num(rig.get("flaps")) if rig else None


def _share(lines, on):
    """(share, in on time, all) of the lines of `lines` (each counted as many times as given)."""
    n = len(lines)
    k = sum(1 for s in lines if on(s))
    return (round(k / float(n), 2) if n else None), k, n


def tool_figures(snaps, sticks, plays, mode):
    """Section 13.10.7's figures of `mode` (MINING or SALVAGE), evidence only (no exit code moves),
    or None when the trace never has the seat in it. Over the lines whose `_mode` is the mode, in
    any state: `time_s` in the mode; the firing spells (the belief on, `_belief`): `spells`, their
    `median_s` and `longest_s`; `endings`, the spells by the `why` word of `tools` on the line that
    ended each ("end" for one the trace's end cut); `mode_spells` and `ended_on`, the mode's own
    spells and those whose last line still had the belief on (one cut by the trace's end not
    counted). In Mining: `lever`, the share of lever moves (`flaps` changed by LEVER_MOVE or more
    since the line before, both read) on Mining lines that fell in "on" time (the later line's
    belief), and `rocker`, the same of the presses of js1 22 and 23. And `stick`, the median peak
    to peak on x and on y during the hum's plays (`laser` or `beam`) and in the second before each,
    in percent of travel."""
    in_mode = [s for s in snaps if _mode(s) == mode]
    if not in_mode:
        return None
    modes = _runs(snaps, lambda s: _mode(s) == mode)
    spells = _runs(snaps, lambda s: _belief(s, mode))
    lengths = [b - a for a, b, _ in spells]
    endings = {}
    for _a, _b, i in spells:
        word = "end" if i is None else _tools(snaps[i]).get("why")
        word = word if word in BELIEF_WHYS or word == "end" else "?"
        endings[word] = endings.get(word, 0) + 1
    last_on = sum(1 for _a, _b, i in modes if i is not None and _belief(snaps[i - 1], mode))
    out = {"time_s": round(sum(b - a for a, b, _ in modes), 2), "spells": len(spells),
           "median_s": None if not lengths else round(_median(lengths), 2),
           "longest_s": None if not lengths else round(max(lengths), 2),
           "endings": endings, "mode_spells": len(modes), "ended_on": last_on}
    if mode == MINING:
        moves = []
        for before, s in zip(snaps, snaps[1:]):
            f0, f1 = _flaps(before), _flaps(s)
            if _mode(s) == MINING and f0 is not None and f1 is not None \
                    and abs(f1 - f0) >= LEVER_MOVE - 1e-9:
                moves.append(s)
        presses = [s for s in in_mode for b in (_buttons(_rig(s), "ab6_pressed") or ())
                   if b in ROCKER]
        out["lever"] = _share(moves, lambda s: _belief(s, mode))
        out["rocker"] = _share(presses, lambda s: _belief(s, mode))
    hum = "laser" if mode == MINING else "beam"
    pp = {"x": [], "y": [], "x before": [], "y before": []}
    for p in plays:
        if p.kind != hum:
            continue
        for axis in ("x", "y"):
            d = peak_to_peak(sticks, p.t0, p.t1, axis)
            b = peak_to_peak(sticks, p.t0 - BEFORE_S, p.t0, axis, closed=False)
            if d is not None:
                pp[axis].append(d)
            if b is not None:
                pp[axis + " before"].append(b)
    out["stick"] = {k: (None if not v else round(_median(v), 2)) for k, v in pp.items()}
    return out


def _print_figures(out, name, fig):
    def share(v):
        return "- (none)" if v[0] is None else "%.2f (%d of %d)" % v
    out("%s: %.1f s in the mode; firing spells %d (median %s, longest %s); endings: %s; spells "
        "of the mode %d, %d ended with the belief on" % (
            name, fig["time_s"], fig["spells"], _fmt(fig["median_s"], " s"),
            _fmt(fig["longest_s"], " s"),
            ", ".join("%s %d" % (w, fig["endings"][w]) for w in BELIEF_WHYS + ("end", "?")
                      if w in fig["endings"]) or "none", fig["mode_spells"], fig["ended_on"]))
    if "lever" in fig:
        out("  in \"on\" time: lever moves %s, rocker power presses %s"
            % (share(fig["lever"]), share(fig["rocker"])))
    st = fig["stick"]
    out("  stick p-p during the hum: x %s, y %s; in the second before: x %s, y %s"
        % (_fmt(st["x"]), _fmt(st["y"]), _fmt(st["x before"]), _fmt(st["y before"])))


# --- section 13.16's figures (the tunnels and the ground rush) ----------------------------------
def _nine_in_ten(vals):
    """The value nine in ten readings are at or under (nearest rank), or None."""
    vals = sorted(vals)
    return vals[max(0, math.ceil(0.9 * len(vals)) - 1)] if vals else None


def _still(snaps, tun, last):
    """The index of the first line, from the tunnel's opening to `last`, from which the next
    TUNNEL_MOVED_N readings of the speed stay within TUNNEL_MOVED_MPS of its own; None if none."""
    for i in range(tun["i0"], last - TUNNEL_MOVED_N + 1):
        v = _num(snaps[i].get("speed_mps"))
        nxt = [_num(snaps[j].get("speed_mps")) for j in range(i + 1, i + 1 + TUNNEL_MOVED_N)]
        if v is not None and all(w is not None and abs(w - v) <= TUNNEL_MOVED_MPS for w in nxt):
            return i
    return None


def tunnel_figures(snaps, sticks, tun):
    """One tunnel's figures (13.16.7's F7): `t0`, `g0` (the opening reading), `length_s` (None when
    the trace ends with it open), `how`, `still` (snapshots from the opening reading to the speed
    standing still, and the time, or None), `g` and `bed` (median, nine in ten, largest, readings)
    of `tunnel_g` and the bed's size over its lines that are not quiet, `quiet` (the quiet lines and
    the stretches they make, 13.21.3 TN1: no bed expected there), and `stick` (peak to peak on x
    and y inside from TUNNEL_ARM_S, and in the TUNNEL_BEFORE_S before the opening)."""
    end = tun["end"] if tun["end"] is not None else snaps[-1].t
    last = next((i for i in range(tun["i0"], len(snaps)) if snaps[i].t >= end), len(snaps) - 1)
    i = _still(snaps, tun, last)
    gs = []
    for j, restated in tun["lines"]:
        own = _num(snaps[j].get("tunnel_g"))
        gs.append(own if own is not None else restated)
    beds = [_bed_pct(g) for g in gs]

    def spread(vals):
        return (None, None, None, 0) if not vals else \
            (_median(vals), _nine_in_ten(vals), max(vals), len(vals))
    a = tun["t0"] + TUNNEL_ARM_S
    return {"t0": tun["t0"], "g0": tun["g0"], "how": tun["how"] or "open at the trace's end",
            "length_s": None if tun["end"] is None else tun["end"] - tun["t0"],
            "still": None if i is None else (i - tun["i0"], snaps[i].t - tun["t0"]),
            "g": spread(gs), "bed": spread(beds),
            "quiet": (len(tun["quiet_lines"]), sum(
                1 for k, j in enumerate(tun["quiet_lines"])
                if k == 0 or tun["quiet_lines"][k - 1] != j - 1)),
            "stick": {axis: (peak_to_peak(sticks, a, end, axis, closed=False),
                             peak_to_peak(sticks, tun["t0"] - TUNNEL_BEFORE_S, tun["t0"], axis,
                                          closed=False)) for axis in ("x", "y")}}


def rush_figures(snaps, spell):
    """One ground-rush spell's figures (F10): `t0`, `length_s` (to the line that ended it, or the
    trace's last), the lowest radar altitude and the largest sink rate over its lines."""
    nxt = spell[-1] + 1
    end = snaps[nxt].t if nxt < len(snaps) else snaps[spell[-1]].t
    alts = [_num(snaps[i].get("radar_altitude_m")) for i in spell]
    sinks = [-v for v in (_num(snaps[i].get("vertical_speed_mps")) for i in spell) if v is not None]
    alts = [a for a in alts if a is not None]
    return {"t0": snaps[spell[0]].t, "length_s": end - snaps[spell[0]].t,
            "lowest_m": min(alts) if alts else None, "sink_mps": max(sinks) if sinks else None}


def _print_wider(out, wide, snaps, sticks, t_first):
    def three(v, unit=""):
        return "-" if v[3] == 0 else "median %.1f%s, nine in ten %.1f%s, largest %.1f%s (%d)" % (
            v[0], unit, v[1], unit, v[2], unit, v[3])
    for tun in wide.tunnels:
        f = tunnel_figures(snaps, sticks, tun)
        out("Tunnel at +%.3f s: %s, closed %s; the opening reading %.1f G; %s" % (
            f["t0"] - t_first, "-" if f["length_s"] is None else "%.2f s" % f["length_s"],
            f["how"], f["g0"], "the speed never stood still" if f["still"] is None else
            "%d snapshots (%.3f s) from it to the speed standing still" % f["still"]))
        out("  tunnel_g: %s; the bed's size: %s%s" % (
            three(f["g"]), three(f["bed"], " %"), "" if not f["quiet"][0] else
            "; quiet on %d snapshots in %d stretches, no bed expected there" % f["quiet"]))
        st = f["stick"]
        out("  stick p-p inside: x %s, y %s; in the %d s before: x %s, y %s" % (
            _fmt(st["x"][0]), _fmt(st["y"][0]), TUNNEL_BEFORE_S, _fmt(st["x"][1]),
            _fmt(st["y"][1])))
    for spell in wide.rushes:
        f = rush_figures(snaps, spell)
        out("Ground rush at +%.3f s: %.2f s; lowest radar altitude %s; largest sink %s" % (
            f["t0"] - t_first, f["length_s"], _fmt(f["lowest_m"], " m"),
            _fmt(f["sink_mps"], " m/s")))


# --- the command --------------------------------------------------------------------------------
FLOOR_EFFECTS = ("thrust", "buffet", "tunnel")              # the beds R95 judges at the scale
FLOOR_KINDS = ("thrust", "buffet", "tunnel bed")


def _settings_now(data_dir):
    """(off, scales) from DIR/settings.json now, read as the service reads it (13.21.3 SE1):
    as `settings.load(path)` does (`load_named`, which also says whether a master is named), so a number
    is clamped to 0 to 100, one that is not a number (or too large) is its default, and a file the
    service refuses gives the defaults; a master not named is the start of the base this PC has, as the
    service takes it with no base held (T1220 stage S3). `off`: every effect not on
    or at strength 0 (`tractor` by default, N5); `scales`: {"master", and each effect: percent}
    (R95; every effect's since T830, for `flight_size`). Nothing here can raise."""
    from . import sources                 # here only: `centering` reads through this module and loads no reader (C1)
    s, _status, named = settings.load_named(Path(data_dir) / "settings.json")
    s = settings.in_force(s, named, settings.start_base(None, None, sources.usb_seen(sources.BASE_IDS["AB9"])))
    off = {name for name, e in s.effects if not e.on or e.strength <= 0}
    scales = {"master": s.master}
    for name in FLOOR_EFFECTS + tuple(n for n, _e in s.effects if n not in FLOOR_EFFECTS):
        scales[name] = s.effect(name).strength       # every effect's: `flight_size` reads them
    return off, scales


def newest_trace(data_dir):
    traces = sorted((Path(data_dir) / "trace").glob("trace-*.jsonl"))
    return traces[-1] if traces else None


def _fmt(value, unit=" %"):
    return "-" if value is None else "%.1f%s" % (value, unit)


def read_flight(trace, data_dir, logs=None, out=print):
    """Print the evidence of one flight; the exit code."""
    try:
        snaps, sticks, keys, cut = read_trace(trace)
        t_first, t_last = snaps[0].t, snaps[-1].t
        start = trace_start(trace)
        paths = [Path(p) for p in logs] if logs else \
            log_files(Path(data_dir) / "log", start, t_last - t_first)
        lines, not_found, log_cut, dropped = read_log(paths, t_first, t_last, start)
    except Unreadable as e:
        out("scffb: cannot read: %s" % e)
        return EXIT_UNREADABLE
    plays, unknown = plays_of(lines, t_last)
    drops = [Drop(kind_of(effect, why), t) for t, effect, why in dropped]
    off, scales = _settings_now(data_dir)
    logged = [line[6][2] for line in lines if len(line) > 6 and line[6] is not None]
    size = logged[-1] if logged else (flight_size(lines, scales) or SIZE_PCT)    # T852, T830
    share = {name: scales["master"] / 100.0 * scales[name] / 100.0 * size / SIZE_PCT
             for name in FLOOR_EFFECTS}
    wide = wider(snaps, keys, share)
    events, spells = signals(snaps, wide, off, share)
    active = sum(b - a for a, b in _active_spans(snaps))
    caps, caps_word = flight_caps(lines, size)
    spring_share = scales["master"] / 100.0 * scales.get("stiffness", 100) / 100.0 \
        if "stiffness" not in off else 0.0
    starved = None if caps is None else _starver(snaps, plays, caps, share, spring_share)

    not_judged, results = {}, {}
    for kind in KINDS:
        lacking = [n for n in kind.needs if n not in keys]
        if lacking:
            not_judged[kind.name] = "the trace has no %s" % ", ".join(lacking)
        elif kind.effect in off:
            not_judged[kind.name] = "off in settings.json now"
        elif kind.name in FLOOR_KINDS and share[kind.effect] <= 0:
            not_judged[kind.name] = "master 0 in settings.json now"
        else:
            results[kind.name] = judge(kind, events, spells, plays, drops, starved)

    out("flight: %s: %d snapshots over %.1f s, %.1f s active, %d stick lines"
        % (Path(trace).name, len(snaps), t_last - t_first, active, len(sticks)))
    out("effect log: %d plays in the trace's span, from %s; matched by mono_ns within %d ms"
        % (len(plays), ", ".join(p.name for p in paths if p.name not in not_found) or "no file",
           round(TOL_S * 1000)))
    head = "%-16s %6s %8s %8s %6s %8s %8s  %-20s %s" % (
        "effect", "plays", "signals", "missing", "false", "excused", "dropped",
        "stick p-p in plays", "before")
    out("")
    out(head + "   (stick: median and largest, % of travel)")
    findings = []
    for effect in EFFECTS:
        kinds = [k for k in KINDS if k.effect == effect]
        mine = [p for p in plays if KIND[p.kind].effect == effect]
        judged = [k for k in kinds if k.name in results]
        during, before = [], []
        for p in mine:
            axis = KIND[p.kind].axis
            d = peak_to_peak(sticks, p.t0, p.t1, axis)
            b = peak_to_peak(sticks, p.t0 - BEFORE_S, p.t0, axis, closed=False)
            if d is not None:
                during.append(d)
            if b is not None:
                before.append(b)
        stick = "-" if not during else "%s, %s" % (_fmt(_median(during)), _fmt(max(during)))
        if judged:
            n = [sum(len(results[k.name][i]) if i else results[k.name][0] for k in judged)
                 for i in range(5)]
            for k in judged:
                findings += results[k.name][1] + results[k.name][2]
            row = "%-16s %6d %8d %8d %6d %8d %8d  %-20s %s" % (
                effect, len(mine), n[0], n[1], n[2], n[3], n[4], stick, _fmt(_median(before)))
        else:
            row = "%-16s %6d %8s %8s %6s %8s %8s  %-20s %s" % (
                effect, len(mine), "-", "-", "-", "-", "-", stick, _fmt(_median(before)))
        skipped = [k.name for k in kinds if k.name in not_judged]
        if skipped:
            row += "   not judged: %s" % "; ".join(
                "%s (%s)" % (name, not_judged[name]) if len(kinds) > 1 else not_judged[name]
                for name in skipped)
        out(row.rstrip())

    out("")
    if not_judged:
        out("Not judged: %s." % ", ".join(k.name for k in KINDS if k.name in not_judged))
    if off:
        out("Off in settings.json now (today's settings, not the flight's): %s."
            % ", ".join(sorted(off)))
    if any(scales[k] < 100 for k in ("master",) + FLOOR_EFFECTS):
        out("The 1 %% live floor judged at settings.json now (today's settings, not the flight's): "
            "%s." % ", ".join("%s %g" % (k, scales[k]) for k in ("master",) + FLOOR_EFFECTS))
    if abs(size - SIZE_PCT) > 0.005:
        out("The 1 %% live floor judged at the flight's own size, %g %% of torque (its effect "
            "log's largest event, by today's settings), not today's %g %%." % (size, SIZE_PCT))
    out("The shared bed factor (13.5 rule 3) restated under the cap %s." % caps_word
        if caps is not None else
        "The shared bed factor (13.5 rule 3) not restated: the log records no cap and the "
        "flight's size is not today's.")
    out("The trace's load written to %d places: a line within %g of a floor is at it."
        % (LOAD_PLACES if load_band(snaps) < 0.0005 else 3, load_band(snaps)))
    excused = [f for name in results for f in results[name][3]]
    if excused:
        out("Excused (section 13.5's gap, room and shared factor; a press carried over a stall; "
            "a load at its floor to the trace's rounding): %s."
            % ", ".join("%s %s at +%.3f s" % (f.kind, f.what, f.t - t_first)
                        for f in sorted(excused)))
    answered = [f for name in results for f in results[name][4]]
    if answered:
        out("Dropped by the effects' chooser and logged, so answered (section 13.16.5): %s."
            % ", ".join("%s at +%.3f s" % (f.kind, f.t - t_first) for f in sorted(answered)))
    figures = [(name, tool_figures(snaps, sticks, plays, mode))
               for name, mode in (("Mining", MINING), ("Salvage", SALVAGE))]
    figures = [(name, fig) for name, fig in figures if fig is not None]
    if figures:
        out("")
        out("Mining and Salvage (section 13.10.7; evidence, no pass mark):")
        for name, fig in figures:
            _print_figures(out, name, fig)
    if wide.tunnels or wide.rushes:
        out("")
        out("Tunnels and ground rush (section 13.16; evidence, no pass mark):")
        _print_wider(out, wide, snaps, sticks, t_first)
    out("")
    if findings:
        out("False and missing plays, by time (seconds from the trace's start):")
        for f in sorted(findings):
            out("  %11s s  %-7s  %-16s %s" % ("+%.3f" % (f.t - t_first), f.what, f.kind,
                                               f.detail))
    else:
        out("No false and no missing play in the judged effects.")
    long_beds = [p for p in plays if KIND[p.kind].rank == 2 and p.t1 - p.t0 > LONG_BED_S]
    if long_beds:
        out("")
        out("Beds over %d s: the torque reading, mean |reading| on its axis (readings), its first"
            " and last %d s:" % (LONG_BED_S, EDGE_S))
        for p in long_beds:
            axis = KIND[p.kind].axis
            a, na = _torque(sticks, p.t0, p.t0 + EDGE_S, axis)
            b, nb = _torque(sticks, p.t1 - EDGE_S, p.t1, axis)
            out("  %11s s  %-14s %6.1f s  first %s (%d)  last %s (%d)"
                % ("+%.3f" % (p.t0 - t_first), p.kind, p.t1 - p.t0, "-" if a is None else "%.4f" % a, na,
                   "-" if b is None else "%.4f" % b, nb))
    notes = []
    if not_found:
        notes.append("no effect log %s" % ", ".join(not_found))
    if cut or log_cut:
        notes.append("a last line written in part was left out")
    if unknown:
        notes.append("effects in the log this does not know: %s" % ", ".join(sorted(unknown)))
    if dropped:
        notes.append("%d cue%s the effects dropped (\"sent\": false) left out, not plays"
                     % (len(dropped), "" if len(dropped) == 1 else "s"))
        stray = sum(1 for d in drops if d.kind in results) - len(answered)
        if stray:
            notes.append("%d of them answered no signal of their own within %d ms"
                         % (stray, round(TOL_S * 1000)))
    if notes:
        out("")
        out("Notes: %s." % "; ".join(notes))
    return EXIT_FAULT if findings else EXIT_OK


def _data_dir(args, trace):
    if getattr(args, "data", None):
        return Path(args.data)
    if trace is not None and Path(trace).resolve().parent.name == "trace":
        return Path(trace).resolve().parent.parent
    return DATA


def cmd_flight(args):
    trace = Path(args.trace) if args.trace else newest_trace(_data_dir(args, None))
    if trace is None:
        print("scffb: cannot read: no trace in %s" % (_data_dir(args, None) / "trace"))
        return EXIT_UNREADABLE
    return read_flight(trace, _data_dir(args, trace if args.trace else None), args.log)


def register(subparsers):
    p = subparsers.add_parser("flight", help="read a flight's trace and effect log: false and "
                                             "missing plays, the stick's movement (R64)")
    p.add_argument("trace", nargs="?", help="a trace file (default: the newest in DIR/trace/)")
    p.add_argument("--data", metavar="DIR", help="the service's data folder (default ffb/data)")
    p.add_argument("--log", metavar="FILE", action="append",
                   help="an effect log to read instead of DIR/log/'s (may be given again)")
    p.set_defaults(func=cmd_flight)
