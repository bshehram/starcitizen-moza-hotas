"""Pure: Inputs now and before, the rig's state, the effects' own state and the settings -> the
wanted commands (plan T693 section 5.5, R21 to R28, and section 13.4: the fourteen effects, R57,
R58; section 13.10: mining and salvage; section 13.16: the cues, the tunnel and the ground rush,
RW2 to RW7).

Section 13.16 (stage E7b): eleven cues share the one cue slot, 24, through `choose` (at most one
a snapshot, none while the last plays, a loser dropped and listed in `State.dropped`, never late);
the tunnel's bed borrows thrust's slot 9 and switches thrust and stiffness off while it is open;
the ground-rush alarm borrows gunfire's slot 12 and switches gunfire off while it is on; the
ping, found on the rig in `rig_wanted`, is the one cue chosen on the tick clock.

One function per effect. `wanted` runs them all once per new snapshot (a new `Inputs.seq`); read
again for the same snapshot it hands back the continuous commands only, so a one-shot is asked for
once. `rig_wanted` runs on every tick that has Inputs, after `wanted`: the two stand-ins driven by
the rig's presses (gunfire, the missile launch) and the fire mode they need (P4), then section
13.10's mining and salvage stand-ins with the six firing beliefs they keep (R65 to R67) and the
radar ping; the governor hands it its tick clock and whether it is live. Which button of which
device does each of these jobs is `State.buttons` (plan T1220 section 5.2): `BUILTIN`, the user's own
rig, until `set_buttons` puts another map in force; how a press works on the six toggles and the
jettison is `State.modes` (section 5.5, stage S3): `BUILTIN_MODES`, the user's too, until `set_modes`
puts others in force. Magnitudes here
are each effect's own maximum: the governor scales them by strength and master, stacks them by
rank (section 13.5), caps them and sends them; this module sends nothing, keeps no clock and reads
no file.

Every size is SIZE_PCT, the user's "soft" cap, a percent of the base's full torque under the ceiling
(limits.py has the number, the ceiling and the trail of both). One size for all; where two things could
no longer be told apart by size they differ by wave or rate (section 13.4). A magnitude's percent is
of the base's full torque (raw 32767, plan section 4.7 W2).

Each Command carries a rank (section 13.5, P1): 0 an event (a short one-shot, served first at its
full size), 1 a cadence (gunfire, the missile warning), 2 a bed (boost, thrust, buffet, the quantum
spool). The spring is not ranked: the governor reserves it whole (R5) and lowers it only for an
event.

The settle window (R28): for SETTLE_S after the vehicle part appears (the first snapshot that has
one, also the very first snapshot read) and after `vehicle_entity` changes, every one-shot only
records what it sees. The window starts at the snapshot that brings the change, so the values of
two ships are never compared with a one-shot firing. Its start also sets the fire mode from the
knob again (P4).
"""
import math
from collections import deque, namedtuple

from . import limits

# The fourteen, in section 13.4's order (ranked by what each adds in the user's play); then
# section 13.10.4's six (mining and salvage) in its table's order, and the radar ping (the user's
# yes of Dec 13, about 6:52 PM, to 13.10.11's question): twenty-one.
EFFECTS = ("thrust", "boost", "gunfire", "hit", "countermeasure", "missile_launch",
           "missile_warning", "gear", "vtol", "touchdown", "buffet", "quantum", "stiffness",
           "engines", "laser", "module", "tool_mode", "jettison", "beam", "tractor", "ping",
           # section 13.16.4's twelve more in its table's order (`ping` is its #31, above):
           "tunnel", "proximity", "ground_rush", "autopilot", "shields", "master_mode", "power",
           "air_edge", "liftoff", "boost_ready", "switch", "fuel")

EVENT, CADENCE, BED = 0, 1, 2

# One wanted command. `kind` "periodic" or "spring"; for a spring `magnitude` is its saturation
# and `coefficient` its coefficient (percent), `wave` and `period_ms` are None. `min_gap_ms` is a
# one-shot's least gap between two plays of its effect (None for a continuous effect). `why` is a
# fixed word and, where there is one, a schema enum name. `rank` EVENT, CADENCE or BED (section
# 13.5); None (a Command made without one) is read by the governor as EVENT for a one-shot and BED
# for a continuous effect.
Command = namedtuple("Command", "effect slot kind wave axis magnitude period_ms duration_ms "
                                "coefficient continuous min_gap_ms why rank", defaults=(None,))

SLOT = {"boost": 1, "gear": 2, "vtol": 3, "touchdown": 4, "countermeasure": 5, "buffet": 6,
        "thrust": 9, "hit": 10, "missile_warning": 11, "gunfire": 12, "missile_launch": 13,
        "quantum": 15, "engines": 16,
        "laser": 18, "beam": 19, "module": 20, "tool_mode": 21, "jettison": 22, "tractor": 23,
        "ping": 24}            # 18 to 23 by 13.10.4; 24, the last slot free (M14), the ping's
STIFF_SLOTS = {"x": 7, "y": 8}
BOOST_KICK_SLOT = 17           # the boost kick: a slot and a name of its own, boost's settings

# An effect name whose settings are another's: the kick follows `boost` (section 13.6), and has a
# name of its own so the effect log tells its start from the bed's (E4's ask, Dec 13).
SETTING_OF = {"boost_kick": "boost"}


def setting_name(effect):
    """The name of the settings entry an effect follows."""
    return SETTING_OF.get(effect, effect)


# The warning lights' lit words (section 13.4, shared rules).
LIT = ("MINOR_FLASHING", "MINOR_ON", "MAJOR_FLASHING", "MAJOR_ON")

# The slowest period any effect may play (plan 13.20, tuning round 1): the free stick's own swing is
# 140 ms and up on both axes, 100 to 120 ms is its edge, 70 ms and under is clear (13.20 Y1, the
# bench's `response` in K3b). A rule for the tests (test_effects_cues.py walks every period the
# effects can send against it), not a clamp: no code path reads it, and limits.PERIOD_MS stays the
# safety bound (the bench's `response` and `period` steps play 140 and 200 ms on purpose).
SLOW_MAX_MS = 120

# --- the shared load (P5): filtered G over the ship's own G gauge ----------------------------
G_MAX = 30.0                   # G is clamped to 0..G_MAX first (was 12)
G_STEP_MAX = 15.0              # a larger step between two snapshots is ignored for it (was 6)
G_TAU_S = 0.3                  # then low-passed with this time constant
G_LIMIT_MIN = 3.0              # a g_limit under this, or not known, is not a scale ...
G_SCALE = 10.0                 # ... and this is used instead
LOAD_MIN = 0.25                # thrust's size and stiffness's coefficient are 0 at this load

# --- the size (13.4): every effect's own maximum, one size for all ---------------------------
# limits.SIZE_PCT, the user's "soft" cap (its values so far are there): read once, here, and every
# effect's constant below is made of it.
SIZE_PCT = limits.SIZE_PCT

# --- thrust (13.4 #1): x, sine, a bed refreshed while load is over LOAD_MIN -------------------
THRUST_PCT, THRUST_PERIOD_MS = SIZE_PCT, 28      # SIZE_PCT at load 1.0, linear from 0 at LOAD_MIN

# --- boost (R21, 13.4 #2): the bed while boost_engaged, and its kick -------------------------
BOOST_PCT, BOOST_PERIOD_MS = SIZE_PCT, 50     # 20 Hz
BOOST_CRIT_PERIOD_MS = 100     # the bed's wave while boost_critical: square, 10 Hz
KICK_PCT, KICK_PERIOD_MS, KICK_MS, KICK_GAP_MS = SIZE_PCT, 100, 100, 500

# --- gunfire and the missile launch (13.4 #3, #6): stand-ins from the rig's presses (P3) -----
TRIGGER, TRIGGER_2, MISSILE_BUTTON, MODE_BUTTON = 1, 6, 2, 4      # js1 buttons, in BUILTIN (below)
GUN_PCT, GUN_PERIOD_MS, GUN_2_PERIOD_MS = SIZE_PCT, 100, 60
LAUNCH_PCT, LAUNCH_PERIOD_MS, LAUNCH_MS, LAUNCH_GAP_MS = SIZE_PCT, 60, 120, 400
KNOB_MODE = {1: "guns", 2: "missiles"}            # the resolved knob (1 to 5) -> the fire mode

# --- hit (13.4 #4): warn_hit from NOMINAL to a lit word ---------------------------------------
HIT_PCT, HIT_PERIOD_MS, HIT_MS, HIT_GAP_MS = SIZE_PCT, 40, 80, 300

# --- the missile warning (13.4 #7): while warn_misl is lit, once per its gap ------------------
WARN_PCT, WARN_PERIOD_MS, WARN_MS, WARN_GAP_MS = SIZE_PCT, 60, 60, 400

# --- gear and vtol (R22, R23): once at each change into one of the four states ----------------
GEAR_STATES = ("DEPLOYING", "RETRACTING", "DEPLOYED", "RETRACTED")
THUNK_PCT, THUNK_PERIOD_MS, THUNK_MS, THUNK_GAP_MS = SIZE_PCT, 50, 100, 300

# --- touchdown (R24; its rule since T1082: `landed` turning true) ------------------------------
TD_SINK = 0.3                  # m/s: the least sink rate that bumps
TD_SINK_FULL = 5.0             # m/s: the sink rate of the largest bump
TD_PCT = (SIZE_PCT, SIZE_PCT)  # the bump at TD_SINK and at TD_SINK_FULL, linear between: one size
                               # since the lead set both ends to 70 (Dec 13)
TD_HISTORY = 3                 # snapshots of sink rate looked back on
TD_PERIOD_MS, TD_MS = 60, 120
TD_GAP_MS = 1000               # the least gap between two bumps (G2): a `landed` that flickers as
                               # the ship settles must not buzz

# --- countermeasure (R25): a count lower by 1 to 8 -------------------------------------------
CM_PCT, CM_PERIOD_MS, CM_MS = SIZE_PCT, 60, 60
CM_GAP_MS = 150                # launches inside this count as one; also the one-shot's min gap
CM_MAX_DROP = 8
CM_KINDS = (("decoys", "DECOY"), ("noise", "NOISE"))

# --- buffet (R26, 13.4 #11): q = density * speed^2 over Q_MIN, continuous ---------------------
Q_MIN = 50000.0                # 13.19 T1 (Z1): 202 m/s, the Golems' SCM top speed, in air of 1.22,
Q_MAX = 120000.0               # so ordinary cruise is silent; the top at 99.9 % of airborne q (was
                               # 2,000 and 60,000 by 13.4's H8)
BUFFET_PCT, BUFFET_PERIOD_MS, BUFFET_TAU_S = SIZE_PCT, 70, 0.5

# --- quantum (13.4 #12): the spool while a jump is live, the exit thump after a long one ------
QUANTUM_PCT, QUANTUM_PERIOD_MS = SIZE_PCT, 40     # the spool: x, sine, a bed
QUANTUM_SPOOL_S = 3.0          # the spool plays for the first this-many s of a spell
QUANTUM_EXIT_AFTER_S = 5.0     # a spell at least this long ends with the exit thump
QUANTUM_UNKNOWN_S = 2.0        # `jump` not known for up to this long inside a spell keeps it;
                               # longer ends it silently (the lead, Dec 13 about 7:50 PM: was 0.5)
QUANTUM_EDGE_S = 1.0           # 13.19 T2: a spell starts only with `esp` read true at most this
                               # long before (the drive's own mark: ESP falls with G-safe false)
EXIT_PCT, EXIT_PERIOD_MS, EXIT_MS = SIZE_PCT, 100, 200   # 13.19.11 V4 (R93): was 60 and 120,
                                                         # the missile launch's shape
EXIT_GAP_MS = 1000             # the exit thump's least gap (G2, R13): as the other once-a-change
                               # thumps of 13.4 (engines, touchdown); a real exit needs a spell of
                               # QUANTUM_EXIT_AFTER_S, so it never holds one back

# --- engines (13.4 #14): on and off ----------------------------------------------------------
ENGINES_PCT = SIZE_PCT
ENGINES_ON_PERIOD_MS, ENGINES_ON_MS = 40, 400     # sine: the shudder, ten whole periods (A3;
                                                  # the lead, Dec 13: was 33 ms, 12.1 periods)
ENGINES_OFF_PERIOD_MS, ENGINES_OFF_MS = 70, 70    # square: the thunk, one period (13.19.11 V4,
                                                  # R93: was 50, 100, the gear's)
ENGINES_GAP_MS = 1000

# --- stiffness (R27, R18, 13.4 #13): an added spring while the load is over LOAD_MIN ---------
# The springs' saturation: limits.SPRING_CAP_PCT, read when the effect runs (plan 4.7 W4), so the
# strength setting spans the whole of it; the governor scales it by strength x master and caps it at
# SPRING_CAP_PCT (G3). A test may patch this to a number; None means "the cap".
STIFF_SATURATION_PCT = None

# --- the seat's mode (T1082): the ship's own word first, the knob where it has none -----------
# A mode is the knob's number for it: 1 guns, 2 missiles, 3 scan, 4 mining, 5 salvage; NO_TOOL is a
# mode with no detent of its own, where no tool and no gun of these effects is live. Until Dec 19,
# 2026, the knob alone decided. That day it passed 4 and stopped on 5 in a Golem, which has no
# Salvage mode: the ship stayed in MINING and the salvage hum played in place of the laser's for
# 4 min 26 s [seen]. The ship's word also follows a change that is not the knob's (the missile
# button on the stick, the Stream Deck, the game's own). Not in the table, so the knob decides as
# without a word: TURRET. It says the seat is in a turret's view, not which tool or gun the turret
# has, and what the Golem OX's tractor view sends (SALVAGE or TURRET) is not seen yet [verify].
NO_TOOL = 0
SHIP_MODE = {"COMBAT": 1, "FLIGHT": 1, "MISSILE": 2, "SCANNING": 3, "MINING": 4, "SALVAGE": 5,
             "QUANTUM_NAVIGATION": NO_TOOL, "REFUEL": NO_TOOL, "INACTIVE": NO_TOOL}
FROM_SHIP, FROM_KNOB = "stream", "knob"

# --- mining and salvage (13.10): six stand-ins from the rig, two of them kept by beliefs -------
# Nothing the game writes says a laser or a beam fires (M1 to M3), so the two hums follow a belief
# of each fire toggle, kept from the presses by the game's own toggle rule (13.10.5, N1).
TOOL_KNOB = {"mining": 4, "salvage": 5}           # the mode of each tool (`seat_mode`)
SMART_HOLD_S = 0.30            # a hold this long that turned a belief on ends it at the release
                               # (M4: the game's 0.25, plus a tick of 0.05 to spare, rule 6) ...
SMART_HOLD_EXACT_S = 0.25      # ... and the game's own limit where the rig times both ends to a report
BREAK_FALL = 0.003             # rule 8: the shields fall by this or more as a rock breaks (seen: 0.004
                               # to 0.072, the recordings of Dec 19 and 21, 2026)
TOOL_SPEED_MAX = 30.0          # m/s: over this for TOOL_SPEED_S without a break ends a belief
TOOL_SPEED_S = 2.0             # (rule 7, M8)
JETTISON_HOLD_S = 0.25         # with the mode delayed_press: the thump on the tick a hold reaches it
HOLD_EPS_S = 1e-6              # times are compared with this margin: six ticks of 0.05 s are 0.30 s
LASER_PERIOD_MS = (60, 25)     # the hum's period at the lever's rest and at FULL (N3) ...
LASER_PERIOD_STEP_MS = 5       # ... in steps of this
LASER_PERIOD_UNKNOWN_MS = 40   # the lever not readable
BEAM_PERIOD_MS = {"scrape": 35, "field": 90}      # only scraper heads believed on; a structural tool
# Which end of the power lever's raw reading (RigNow.flaps, the rig reader's axis_value for SL0 passed
# on unchanged) is FULL. 1.0 is the lever at REST, the laser's 20 % floor, and 0.0 is FULL: the user's
# word (Dec 19, 2026: "i made sure it was just 20%", of a trip whose trace read 1.0 throughout), and the
# lever reads 1.0 in every session where it is not touched. It was True until that day, on plan 693's
# M9 ("1.0 is full power"), an inference: the hum ran quicker the LOWER the power was.
FLAPS_FULL_AT_ONE = False
LASER_PCT = BEAM_PCT = SIZE_PCT
MODULE_PCT, MODULE_PERIOD_MS, MODULE_MS, MODULE_GAP_MS = SIZE_PCT, 30, 90, 300
TOOL_MODE_PCT, TOOL_MODE_PERIOD_MS, TOOL_MODE_MS, TOOL_MODE_GAP_MS = SIZE_PCT, 40, 40, 150
JETTISON_PCT, JETTISON_PERIOD_MS, JETTISON_MS, JETTISON_GAP_MS = SIZE_PCT, 100, 200, 1000
TRACTOR_PCT, TRACTOR_PERIOD_MS, TRACTOR_MS, TRACTOR_GAP_MS = SIZE_PCT, 80, 160, 400
# The radar ping (js1 20, "Activate Ping (Hold & Release)"): one slow pulse on x at its release, in
# every knob place. Its shape is tuning round 1's (plan 13.20 SH3): sine, one period of 100 ms, the
# slowest period measured under x's own swing (0.2 % of travel at 100 ms, 3.5 % at 140: 13.20 Y1).
# It was the lead's starting shape until then, sine 200 ms x 400 ms (Dec 13, about 6:55 PM), which
# played on the free stick's own swing (13.20 Y2, Y7). The user's word was yes to a ping, not a shape.
PING_PCT, PING_PERIOD_MS, PING_MS, PING_GAP_MS = SIZE_PCT, 100, 100, 1000
# Since section 13.16 (stage E7b) the ping is a cue on the cue slot (below), its gap kept by its rule
# (PING_GAP_MS), with the power plant and the sensors powered; its shape is round 1's (above).
# The user's buttons, js1 unless named: the laser's type switch (the rocker center), the three module
# slots, the salvage heads' modifier, the MTQ's A1 (jettison), the tractor's throw, the ping.
LASER_TYPE, MODULES, SALVAGE_MODIFIER, JETTISON, TRACTOR_THROW, PING = 24, (12, 13, 14), 11, 1, 2, 20
# Each belief's own fire toggle as (device, button); `laser` is Mining's, the five Salvage's.
SALVAGE_TOGGLES = {"focused": ("ab6", 1), "left": ("mtq", 2), "right": ("mtq", 3),
                   "disintegrate": ("ab6", 10), "fracture": ("ab6", 8)}
BELIEF_BUTTONS = dict(laser=("ab6", TRIGGER), **SALVAGE_TOGGLES)
BELIEFS = tuple(BELIEF_BUTTONS)
FIELD_BELIEFS = ("disintegrate", "fracture")      # the structural tools: `beam` at its field rate

# --- the button map (plan T1220 section 5.2): which button of which device does each job ------
# {role: ((slot, button), ...)}: every role a key, its pairs sorted, none for a role with no button.
# A slot is a device's name in the rig's read: "ab6" the base (historic: an AB9 is read under it
# too), "mtq" the MTQ. BUILTIN is the user's own rig, made of the constants above: what a State starts
# with, and what an AB6 keeps when the game's saved bindings cannot be read. No rule below reads those
# constants: each asks `State.buttons` at the moment of use, and `set_buttons` is the one way to
# change it. The knob's detents are no roles (limits.KNOB_DETENTS, the MTQ's).
BUILTIN = {"guns1": (("ab6", TRIGGER),), "guns2": (("ab6", TRIGGER_2),),
           "missile": (("ab6", MISSILE_BUTTON),), "mode_toggle": (("ab6", MODE_BUTTON),),
           "laser": (BELIEF_BUTTONS["laser"],), "laser_type": (("ab6", LASER_TYPE),),
           "module": tuple(("ab6", b) for b in MODULES), "jettison": (("mtq", JETTISON),),
           "focused": (BELIEF_BUTTONS["focused"],), "left": (BELIEF_BUTTONS["left"],),
           "right": (BELIEF_BUTTONS["right"],), "disintegrate": (BELIEF_BUTTONS["disintegrate"],),
           "fracture": (BELIEF_BUTTONS["fracture"],), "structural": (("ab6", LASER_TYPE),),
           "salvage_modifier": (("ab6", SALVAGE_MODIFIER),), "tractor": (("ab6", TRACTOR_THROW),),
           "ping": (("ab6", PING),)}
# The roles whose rule follows the hold of one button, so at most one pair each: the game gives each of
# them one action, and an action holds one joystick input.
ONE_BUTTON = BELIEFS + ("jettison", "ping")
# The activation mode the game's bindings give a role of one action each (plan T1220 section 5.5, stage
# S3): beside the map, in `State.modes`, changed only by `set_modes`. BUILTIN_MODES is the user's own rig,
# as BUILTIN is: what `bindings.modes` gives of MOZA.xml (a test holds the two together). On a toggle one
# of FLIP_MODES flips at each press and no release ends it (`tap`'s and `delayed_press`'s 0.25 s, and
# `double_tap`'s second press, are not modeled: each flips at its press); HOLD_MODE is on while held; any
# other word, or none, is rule 6's. The jettison waits its quarter second with JETTISON_WAITS alone.
MODE_ROLES = BELIEFS + ("jettison",)
BUILTIN_MODES = {"laser": "smart_toggle", "focused": "smart_toggle", "left": "press", "right": "press",
                 "disintegrate": "smart_toggle", "fracture": "smart_toggle", "jettison": "delayed_press"}
FLIP_MODES = ("press", "tap", "double_tap", "delayed_press")
HOLD_MODE, JETTISON_WAITS = "hold", "delayed_press"
# The devices a read has, in the order its presses are taken in: the base, the MTQ, and the up to two other
# joysticks of the player's bindings (T1220, stage S2), whose parts are in RigNow's `more` in this order.
DEVICES = ("ab6", "mtq", "x1", "x2")
MORE_PARTS = ("held", "pressed", "changes", "ages")
BUTTON_MAX = 128               # the highest button number a joystick can report (HID usages 1 to 128)

# --- section 13.16: the cues, the tunnel and the ground rush (stage E7b) ----------------------
# A cue is a short event on the one cue slot (X1). At most one starts per snapshot, by priority (1
# first; ties by the effect's name), and none while `State.cue_busy` (a time) is later than the
# snapshot's: a loser is dropped, never played late. Each rule keeps its own gap in
# `State.cue_t`; a cue's Command carries `min_gap_ms` None (13.16.5 rule 5).
CUE_SLOT = 24
CUE_PCT = SIZE_PCT
CUE_MARGIN_S = 0.05            # cue_busy = the start + the cue's length + this (rule 3)
# why -> (effect, priority, axis, wave, period_ms, length_ms), as section 13.16.4's table.
#
# Tuning round 1 (plan 13.20 SH1 to SH4) moved four shapes off the free stick's own swing:
# `tunnel exit` 150 x 150 -> 120 x 120, `power on` 150 x 450 -> 100 x 400, `fuel` 200 x 400 ->
# 120 x 360, and the ping (PING_PERIOD_MS, PING_MS above) 200 x 400 -> 100 x 100. No effect plays a
# period over SLOW_MAX_MS (below).
CUES = {"tunnel entry": ("tunnel", 1, "y", "square", 120, 240),
        "tunnel exit": ("tunnel", 1, "y", "square", 120, 120),
        "shields down": ("shields", 2, "x", "square", 80, 240),
        "proximity major": ("proximity", 5, "x", "square", 25, 50),   # 5 and 3: 13.19 T5 (were
        "fuel quarter": ("fuel", 4, "y", "square", 120, 360),         # 3 and 5)
        "fuel tenth": ("fuel", 4, "y", "square", 120, 360),
        "autopilot": ("autopilot", 3, "y", "sine", 80, 240),
        "to nav": ("master_mode", 6, "y", "sine", 60, 180),
        "to scm": ("master_mode", 6, "y", "square", 25, 100),
        "shields up": ("shields", 7, "x", "sine", 25, 100),
        "air edge": ("air_edge", 8, "x", "sine", 45, 90),
        "power on": ("power", 9, "y", "sine", 100, 400),
        "proximity": ("proximity", 10, "x", "sine", 30, 30),
        "liftoff": ("liftoff", 11, "y", "sine", 80, 80),
        "boost ready": ("boost_ready", 12, "y", "sine", 20, 40),
        "ping": ("ping", 13, "x", "sine", PING_PERIOD_MS, PING_MS),
        "lights": ("switch", 14, "y", "sine", 20, 20),
        "night vision": ("switch", 14, "y", "sine", 20, 20)}
# The gaps each rule keeps (s), by the key it marks in State.cue_t.
CUE_GAP_S = {"proximity": 3.0, "proximity major": 1.5, "shields up": 2.0, "shields down": 2.0,
             "master_mode": 1.0, "power": 3.0, "air_edge": 3.0, "liftoff": 3.0,
             "ping": PING_GAP_MS / 1000.0, "switch": 0.3}
MINOR, MAJOR = ("MINOR_ON", "MINOR_FLASHING"), ("MAJOR_ON", "MAJOR_FLASHING")
# tunnel (#21): opens at g_force >= TUNNEL_G in NAV, airborne, the speed known; v0 follows the
# speed for TUNNEL_ARM_S, then is fixed; ends after TUNNEL_MOVED_N snapshots running with the
# speed known and more than TUNNEL_MOVED_MPS from v0 (a snapshot with the speed not known neither
# counts nor resets the run): with the exit cue when open TUNNEL_EXIT_AFTER_S or more at a
# snapshot that is not quiet, else silently; silently at TUNNEL_MAX_S. It is quiet (no bed, its
# filter at 0 and its clock cleared, so the bed swells back) in the settle window, with g_force not
# known for over TUNNEL_G_LOST_S, or with the speed not known (13.21.3 TN1); thrust and stiffness
# stay off while it is kept, quiet or not.
TUNNEL_G, TUNNEL_ARM_S, TUNNEL_MOVED_MPS, TUNNEL_MOVED_N = 150.0, 0.5, 0.5, 3
TUNNEL_EXIT_AFTER_S, TUNNEL_MAX_S, TUNNEL_G_LOST_S = 20.0, 150.0, 1.0
# The bed: slot 9 (thrust's, X2), x, sine, a bed from TUNNEL_ARM_S after the opening; size
# TUNNEL_PCT x clamp((Gt - TUNNEL_G_FLOOR) / (TUNNEL_G_FULL - TUNNEL_G_FLOOR), 0, 1), Gt the G
# clamped to 0..TUNNEL_G_MAX and low-passed over TUNNEL_G_TAU_S, a filter of its own that starts
# from 0 at the opening (13.16.4 does not say where it starts: from 0, the quiet choice).
TUNNEL_PCT, TUNNEL_PERIOD_MS = SIZE_PCT, 65
TUNNEL_G_MAX, TUNNEL_G_TAU_S, TUNNEL_G_FLOOR, TUNNEL_G_FULL = 80.0, 0.3, 5.0, 45.0
# ground_rush (#23): on while airborne, the radar altitude over 0, the sink over RUSH_SINK_ON and
# under RUSH_TIME_ON_S from the ground; off when for RUSH_CLEAR_S any of: the sink under
# RUSH_SINK_OFF, over RUSH_TIME_OFF_S from the ground, a reading not known, landed. Slot 12
# (gunfire's, X2), y, square, a cadence refreshed while on.
RUSH_SINK_ON, RUSH_TIME_ON_S, RUSH_SINK_OFF, RUSH_TIME_OFF_S, RUSH_CLEAR_S = 10.0, 2.0, 8.0, 2.5, 0.3
RUSH_PCT, RUSH_PERIOD_MS = SIZE_PCT, 35
AP_WINDOW_S = 0.3              # autopilot (#24): both were true at most this long ago
AP_CONFIRM_S = 0.2             # ... and the fall kept this long, nothing changed (13.21.3 AP1)
PROX_LIFTOFF_S = 5.0           # proximity (#22, 13.19 T4): no candidate this long after a lift-off
MASTER_SEEN_S = 1.0            # master_mode (#26): the last known word seen at most this long ago
AIR_STEP, AIR_THIN, AIR_SPEED_MPS, AIR_LOOKBACK = 0.4, 0.02, 3.0, 4      # air_edge (#28)
BOOST_ARM_BELOW, BOOST_FULL = 0.5, 0.995           # boost_ready (#30)
FUEL_MARKS = ((0.25, "fuel quarter"), (0.10, "fuel tenth"))     # fuel (#33) ...
FUEL_MAX_FALL = 0.05                                            # ... fallen by less than this
# touchdown's three shapes by `worst` (13.16.4's last paragraph, X6): (from m/s, period, length, why)
TD_SHAPES = ((5.0, 100, 300, "touchdown hard"), (2.0, 80, 160, "touchdown firm"),
             (0.0, TD_PERIOD_MS, TD_MS, "touchdown"))


def _periodic(effect, wave, axis, magnitude, period_ms, duration_ms, continuous, gap, why, rank,
              slot=None):
    return Command(effect, SLOT[effect] if slot is None else slot, "periodic", wave, axis,
                   magnitude, period_ms, duration_ms, None, continuous, gap, why, rank)


def _event(effect, wave, axis, magnitude, period_ms, duration_ms, gap, why, slot=None):
    return _periodic(effect, wave, axis, magnitude, period_ms, duration_ms, False, gap, why, EVENT,
                     slot)


def _bed(effect, wave, axis, magnitude, period_ms, why, rank=BED):
    return _periodic(effect, wave, axis, magnitude, period_ms, limits.MAX_LIFE_MS, True, None,
                     why, rank)


class State:
    """The effects' own small state, all of it memory.
    `fire_mode` ("guns", "missiles" or None), `load` (0 to 1, or None when G is not known), `mode`
    and `mode_from` are read by the service for its trace, and so is `tools` (13.10.6): {"beliefs": {each of BELIEFS:
    bool}, "why": {each: the word of its last change of value, None until it has one}, "power":
    the lever's place with FULL as 1 (0 to 1) or None, "newest": the belief whose value changed
    last, None until one has}. `buttons` is the button map in force (BUILTIN's shape), changed only
    through `set_buttons`, and `modes` the modes in force (BUILTIN_MODES's shape), only through `set_modes`."""

    def __init__(self):
        self.buttons = BUILTIN
        self.modes = BUILTIN_MODES
        self.seq = None
        self.continuous = []
        self.settle_until = None
        self.settle_count = 0          # moves by one each time the settle window starts
        self.td_class = None
        self.td_sinks = deque(maxlen=TD_HISTORY)
        self.cm_last_launch = None
        self.buffet_pct = 0.0
        self.buffet_t = None
        self.g_prev = None
        self.g_filtered = 0.0
        self.g_t = None
        self.g_seq = None
        self.load = None
        self.q_start = None            # when the live quantum spell began, else None
        self.q_unknown_since = None    # when `jump` went not known inside it
        self.q_wait_false = False      # after a silent end: no spell until `jump` is known false
        self.q_esp_t = None            # the time of the last snapshot whose `esp` was True (13.19 T2)
        self.fire_mode = None
        self.mode = None               # the seat's mode on the last tick (`seat_mode`) ...
        self.mode_from = None          # ... and what gave it, FROM_SHIP or FROM_KNOB (T1082)
        self.fm_knob = None            # the last resolved knob the fire mode saw
        self.fm_settle = 0             # the settle_count it last set itself from
        self.tools = {"beliefs": dict.fromkeys(BELIEFS, False), "why": dict.fromkeys(BELIEFS),
                      "power": None, "newest": None}
        self.tool_hold = {}            # belief -> (the time of the press that turned it on, whether
                                       # the rig timed it to a report; else it is the tick's)
        self.tool_shield = None        # the highest shield level seen while `laser` is on (rule 8)
        self.tool_fast = {}            # belief -> since when the speed is over while it is on
        self.tool_settle = 0           # the settle_count the beliefs last saw (rule 2)
        self.jettison_since = None     # the tick time of the press of the hold under way
        self.jettison_done = False     # its thump is played (or recorded) for this hold
        self.ping_armed = False        # the ping's button pressed while live and not yet released
        # Section 13.16.6. `tunnel` None or {"since", "v0", "moved", "quiet"}; `tunnel_g` the bed's own
        # filtered G; `rush_on` the ground-rush alarm; `cue_busy` the time the cue slot is free
        # again; `cue_t` {gap key: the time its rule last gave a candidate}; `dropped` the cues the
        # chooser dropped on this tick, [{"effect", "why"}], cleared by each call of `wanted` (the
        # service logs them, "sent": false).
        self.tunnel = None
        self.tunnel_g = 0.0
        self.tunnel_g_t = None
        self.tunnel_g_lost = None      # since when g_force is not known inside a tunnel
        self.rush_on = False
        self.rush_clear_since = None
        self.cue_busy = 0.0
        self.cue_pending = None        # the length (ms) of a cue chosen at this snapshot, moved
                                       # onto the tick clock by `rig_wanted`
        self.cue_t = {}
        self.dropped = []
        self.ifcs_on_t = None          # the last snapshot with ESP and G-safe both true
        self.ap_armed = False
        self.ap_pending = None         # the time of a fall kept for AP_CONFIRM_S (13.21.3 AP1)
        self.prox_lift_t = None        # the time of the last lift-off (`landed` True to False, T4)
        self.master_known = None       # (the last "SCM" or "NAV", when it was last seen)
        self.density = deque(maxlen=AIR_LOOKBACK)
        self.boost_armed = False

# --- the shared load (P5) ---------------------------------------------------------------------
def load(inputs, state):
    """The ship's push as a share of its own G gauge, 0 to 1, or None when G is not known; worked
    out once per snapshot and kept in `state.load` (thrust and stiffness share it). G is clamped
    to 0..G_MAX; a step of more than G_STEP_MAX from the previous snapshot's G is ignored for that
    snapshot (the filter holds); then a low-pass with G_TAU_S. The first G after none only primes
    the step rule. The scale is `g_limit` when it is G_LIMIT_MIN or more, else G_SCALE."""
    if state.g_seq is not None and state.g_seq == inputs.seq:
        return state.load
    state.g_seq = inputs.seq
    g = inputs.g_force
    if g is None:
        state.g_prev, state.g_filtered, state.g_t, state.load = None, 0.0, None, None
        return None
    g = min(max(g, 0.0), G_MAX)
    prev, state.g_prev = state.g_prev, g
    if prev is not None and abs(g - prev) <= G_STEP_MAX and state.g_t is not None \
            and inputs.t > state.g_t:
        k = 1.0 - math.exp(-(inputs.t - state.g_t) / G_TAU_S)
        state.g_filtered += (g - state.g_filtered) * k
    state.g_t = inputs.t
    limit = inputs.g_limit
    scale = limit if isinstance(limit, (int, float)) and limit >= G_LIMIT_MIN else G_SCALE
    state.load = min(1.0, max(0.0, state.g_filtered / scale))
    return state.load


def _over(load_now):
    """0 at LOAD_MIN, 1 at a load of 1.0, linear; None at or under LOAD_MIN or not known."""
    if load_now is None or load_now <= LOAD_MIN:
        return None
    return min(1.0, (load_now - LOAD_MIN) / (1.0 - LOAD_MIN))


# --- the one-shots: each records what it sees and returns a command or None -------------------
def _change(effect, axis, now, before):
    if now is None or before is None or now == before or now not in GEAR_STATES:
        return None
    return _event(effect, "square", axis, THUNK_PCT, THUNK_PERIOD_MS, THUNK_MS, THUNK_GAP_MS,
                  effect + " " + now)


def gear(inputs, previous, state):
    return _change("gear", "y", inputs.gear, previous.gear if previous else None)


def vtol(inputs, previous, state):
    """As gear, on axis x. A ship without VTOL reads one word always, so it never changes and
    never fires (H11)."""
    return _change("vtol", "x", inputs.vtol, previous.vtol if previous else None)


def touchdown(inputs, previous, state):
    """The bump at the contact (13.4 #10, its rule changed by T1082): `landed` going from false to
    true with the gear DEPLOYED, when one of the last TD_HISTORY snapshots sank at TD_SINK or more.
    No altitude is read. Until Dec 19, 2026, the bump came when the radar altitude reached the
    height learned while landed, on the word that `landed` lags the contact by 2 to 3 s [ref]. In
    our own traces (Dec 17 to 19, 21 landings, three ships) the altitude reads 1.4 to 2.7 m while
    landed and goes on down to 0.0 to 0.5 m in the air before the gear touches, so every bump came
    0.5 to 3 s early; and `landed` turns true with the ship still sinking, 0.06 to 0.53 s before it
    stops: that is the contact [seen]."""
    if inputs.vehicle_class != state.td_class:
        state.td_class = inputs.vehicle_class
        state.td_sinks.clear()
    state.td_sinks.append(inputs.vertical_speed_mps)
    if previous is None or previous.landed is not False or inputs.landed is not True:
        return None
    sinks = [-v for v in state.td_sinks if v is not None]
    worst = max(sinks) if sinks else None
    if inputs.gear != "DEPLOYED" or worst is None or worst < TD_SINK:
        return None
    low, high = TD_PCT
    share = (min(worst, TD_SINK_FULL) - TD_SINK) / (TD_SINK_FULL - TD_SINK)
    # The shape by `worst` (13.16.4, X6): under 2 m/s as built, 2 to under 5 firm, 5 or more hard.
    _from, period, length, why = next(s for s in TD_SHAPES if worst >= s[0])
    return _event("touchdown", "square", "y", low + share * (high - low), period, length,
                  TD_GAP_MS, why)


def countermeasure(inputs, previous, state):
    if previous is None:
        return None
    launched = None
    for name, enum in CM_KINDS:
        now, before = getattr(inputs, name), getattr(previous, name)
        if now is None or before is None:
            continue
        if 1 <= before - now <= CM_MAX_DROP:
            launched = launched or enum
    if launched is None:
        return None
    merged = state.cm_last_launch is not None and \
        inputs.t - state.cm_last_launch < CM_GAP_MS / 1000.0
    state.cm_last_launch = inputs.t
    if merged:
        return None
    return _event("countermeasure", "square", "y", CM_PCT, CM_PERIOD_MS, CM_MS, CM_GAP_MS,
                  "countermeasure " + launched)


def boost_kick(inputs, previous, state):
    """Once when boost_engaged goes from false to true (never from not known)."""
    if previous is None or previous.boost_engaged is not False or inputs.boost_engaged is not True:
        return None
    return _event("boost_kick", "square", "y", KICK_PCT, KICK_PERIOD_MS, KICK_MS, KICK_GAP_MS,
                  "boost kick", slot=BOOST_KICK_SLOT)


def hit(inputs, previous, state):
    """Once when warn_hit goes from NOMINAL to a lit word: not from OFF or not known, and not
    from one lit word to another (one knock a lighting)."""
    before = previous.warn_hit if previous is not None else None
    if before != "NOMINAL" or inputs.warn_hit not in LIT:
        return None
    return _event("hit", "square", "x", HIT_PCT, HIT_PERIOD_MS, HIT_MS, HIT_GAP_MS, "hit")


def missile_warning(inputs, previous, state):
    """Asked at every snapshot while warn_misl is a lit word; the governor plays it once per its
    gap. A cadence (rank 1), not an event."""
    if inputs.warn_misl not in LIT:
        return None
    return _periodic("missile_warning", "square", "x", WARN_PCT, WARN_PERIOD_MS, WARN_MS, False,
                     WARN_GAP_MS, "missile warning", CADENCE)


def engines(inputs, previous, state):
    """Once when power_engines goes from false to true (the shudder) and once from true to false
    (the thunk); never from or to not known."""
    now = inputs.power_engines
    before = previous.power_engines if previous is not None else None
    if before is False and now is True:
        return _event("engines", "sine", "y", ENGINES_PCT, ENGINES_ON_PERIOD_MS, ENGINES_ON_MS,
                      ENGINES_GAP_MS, "engines on")
    if before is True and now is False:
        return _event("engines", "square", "y", ENGINES_PCT, ENGINES_OFF_PERIOD_MS,
                      ENGINES_OFF_MS, ENGINES_GAP_MS, "engines off")
    return None


def _quantum_silent_end(state, jump):
    """The spell ends with no thump; a new one needs `jump` known false first (a fresh edge)."""
    state.q_start = state.q_unknown_since = None
    state.q_wait_false = jump is not False


def quantum_exit(inputs, previous, state):
    """Keeps the quantum spell and returns the exit thump (13.4 #12, with the lead's rulings on
    review EV, Dec 13 about 7:45 and 7:50 PM).

    A spell starts when `jump` is true, the gear RETRACTED, `landed` false, `g_safe` false, and
    `esp` was read true at a snapshot at most QUANTUM_EDGE_S before this one (13.19 T2: the drive's
    own mark, which Arena Commander's NAV with ESP off never shows). The mark is a reading, not a
    play: `state.q_esp_t` takes every snapshot whose `esp` is true, first thing on every call, also
    in the settle window and with the effect off. Nothing after the start reads `g_safe`, `esp` or
    the mark. Once started it ends
    only when `jump` is known false: after at least QUANTUM_EXIT_AFTER_S with the thump, once. The
    gear and `landed`, not known or known otherwise, never end it (no thump, no second spool), and
    neither does `jump` not known for up to QUANTUM_UNKNOWN_S. Not known for longer ends it
    silently (not known never fires): the stretch counts from its first not-known snapshot to the
    snapshot read, so a hole in the snapshots counts too, and a `jump` false read after a longer
    stretch gives no thump. After a silent end a new spell needs `jump` known false first, so a
    true read right after the stretch starts no second spool."""
    jump, t = inputs.jump, inputs.t
    if _get(inputs, "esp") is True:
        state.q_esp_t = t
    if state.q_start is None:
        if jump is False:
            state.q_wait_false = False
        elif jump is True and not state.q_wait_false and inputs.gear == "RETRACTED" \
                and inputs.landed is False and _get(inputs, "g_safe") is False \
                and state.q_esp_t is not None and t - state.q_esp_t <= QUANTUM_EDGE_S + HOLD_EPS_S:
            state.q_start, state.q_unknown_since = t, None
        return None
    if jump is None:
        if state.q_unknown_since is None:
            state.q_unknown_since = t
        if t - state.q_unknown_since > QUANTUM_UNKNOWN_S:
            _quantum_silent_end(state, jump)
        return None
    if state.q_unknown_since is not None and t - state.q_unknown_since > QUANTUM_UNKNOWN_S:
        _quantum_silent_end(state, jump)       # a longer stretch read only now (a hole)
        return None
    state.q_unknown_since = None
    if jump is True:
        return None
    start, state.q_start = state.q_start, None
    if t - start < QUANTUM_EXIT_AFTER_S:
        return None
    return _event("quantum", "square", "x", EXIT_PCT, EXIT_PERIOD_MS, EXIT_MS, EXIT_GAP_MS,
                  "quantum exit")


# --- the continuous effects -------------------------------------------------------------------
def thrust(inputs, state):
    """Not wanted while a tunnel is open (X3): the load is still worked out, for the trace."""
    share = _over(load(inputs, state))
    if share is None or state.tunnel is not None:
        return None
    return _bed("thrust", "sine", "x", THRUST_PCT * share, THRUST_PERIOD_MS, "thrust")


def boost(inputs, state):
    if inputs.boost_engaged is not True:
        return None
    if inputs.boost_critical is True:
        return _bed("boost", "square", "y", BOOST_PCT, BOOST_CRIT_PERIOD_MS, "boost critical")
    return _bed("boost", "sine", "y", BOOST_PCT, BOOST_PERIOD_MS, "boost")


def buffet(inputs, state):
    density, speed = inputs.atmospheric_density, inputs.speed_mps
    if Q_MIN is None or Q_MAX is None or not Q_MAX > Q_MIN or density is None or speed is None \
            or density <= 0:
        state.buffet_pct, state.buffet_t = 0.0, None
        return None
    q = density * speed * speed
    if q <= Q_MIN:
        state.buffet_pct, state.buffet_t = 0.0, None
        return None
    target = BUFFET_PCT * min(1.0, (q - Q_MIN) / (Q_MAX - Q_MIN))
    if state.buffet_t is not None and inputs.t > state.buffet_t:
        k = 1.0 - math.exp(-(inputs.t - state.buffet_t) / BUFFET_TAU_S)
        state.buffet_pct += (target - state.buffet_pct) * k
    state.buffet_t = inputs.t
    if state.buffet_pct <= 0:
        return None
    return _bed("buffet", "sine", "x", state.buffet_pct, BUFFET_PERIOD_MS, "buffet")


def quantum_spool(inputs, state):
    """The spool for the first QUANTUM_SPOOL_S of a live spell (quantum_exit keeps the spell)."""
    if state.q_start is None or inputs.t - state.q_start >= QUANTUM_SPOOL_S:
        return None
    return _bed("quantum", "sine", "x", QUANTUM_PCT, QUANTUM_PERIOD_MS, "quantum spool")


def stiffness(inputs, state):
    """Two springs (x and y) while the load is over LOAD_MIN: coefficient 0 at LOAD_MIN to 100 at
    a load of 1.0. The governor scales the coefficient and the saturation by strength and master,
    caps the saturation at SPRING_CAP_PCT and limits the coefficient's slew (G3, R18). Not wanted
    while a tunnel is open (X3)."""
    share = _over(load(inputs, state))
    if share is None or state.tunnel is not None:
        return []
    saturation = limits.SPRING_CAP_PCT if STIFF_SATURATION_PCT is None else STIFF_SATURATION_PCT
    return [Command("stiffness", STIFF_SLOTS[axis], "spring", None, axis, saturation,
                    None, limits.MAX_LIFE_MS, share * 100.0, True, None, "g_force", BED)
            for axis in ("x", "y")]


# quantum_exit runs before quantum_spool (it keeps the spell the spool reads).
ONE_SHOTS = (gear, vtol, touchdown, countermeasure, boost_kick, hit, missile_warning, engines,
             quantum_exit)


def _on(settings, name):
    return settings is None or settings.effect(setting_name(name)).on


# --- section 13.16: the tunnel, the ground rush and the cue rules ------------------------------
def _get(inputs, name):
    """A field of section 13.16.6 (E7a adds them to model.Inputs); None when not known or absent
    (an Inputs from before them)."""
    return None if inputs is None else getattr(inputs, name, None)


def _gap_ok(state, key, t):
    last = state.cue_t.get(key)
    return last is None or t - last >= CUE_GAP_S[key] - HOLD_EPS_S


def tunnel(inputs, state, settling):
    """Keeps the tunnel (13.16.4 #21, read with 13.21.3 TN1) and its bed's filtered G; returns
    "tunnel entry", "tunnel exit" or None. Never opens in the settle window. A kept tunnel ends
    only by the speed (known, moved, TUNNEL_MOVED_N snapshots running) or at TUNNEL_MAX_S; in the
    settle window, with g_force not known for over TUNNEL_G_LOST_S or with the speed not known it
    is quiet (`tun["quiet"]`): no bed, its filter at 0 with its clock cleared, and an end there
    gives no exit thump. At every end the shared filtered G of section 13.4 is set to 0 (so thrust
    and stiffness come back from the ship's own G, not the tunnel's)."""
    t, g, v = inputs.t, inputs.g_force, inputs.speed_mps
    tun = state.tunnel
    if tun is None:
        if settling or g is None or g < TUNNEL_G or inputs.master != "NAV" \
                or inputs.landed is not False or v is None:
            return None
        state.tunnel = {"since": t, "v0": v, "moved": 0, "quiet": False}
        state.tunnel_g, state.tunnel_g_t, state.tunnel_g_lost = 0.0, t, None
        return "tunnel entry"
    age, end, word, quiet = t - tun["since"], False, None, False
    if age >= TUNNEL_MAX_S - HOLD_EPS_S:
        end = True
    else:
        if g is None:
            state.tunnel_g_lost = t if state.tunnel_g_lost is None else state.tunnel_g_lost
        else:
            state.tunnel_g_lost = None
        g_lost = state.tunnel_g_lost is not None \
            and t - state.tunnel_g_lost > TUNNEL_G_LOST_S + HOLD_EPS_S
        quiet = settling or g_lost or v is None
        tun["quiet"] = quiet
        if age < TUNNEL_ARM_S - HOLD_EPS_S and v is not None:
            tun["v0"] = v                          # follows the newest reading for 0.5 s
        if v is not None:                          # not known: the run holds where it is
            tun["moved"] = tun["moved"] + 1 if abs(v - tun["v0"]) > TUNNEL_MOVED_MPS else 0
        if tun["moved"] >= TUNNEL_MOVED_N:
            end = True
            if age >= TUNNEL_EXIT_AFTER_S - HOLD_EPS_S and not quiet:
                word = "tunnel exit"
    if end:
        state.tunnel, state.tunnel_g, state.tunnel_g_t, state.tunnel_g_lost = None, 0.0, None, None
        state.g_filtered = 0.0
        return word
    if quiet:
        state.tunnel_g, state.tunnel_g_t = 0.0, None
        return None
    if g is not None:
        gt = min(max(g, 0.0), TUNNEL_G_MAX)
        if state.tunnel_g_t is not None and t > state.tunnel_g_t:
            k = 1.0 - math.exp(-(t - state.tunnel_g_t) / TUNNEL_G_TAU_S)
            state.tunnel_g += (gt - state.tunnel_g) * k
        state.tunnel_g_t = t
    return None


def tunnel_bed(inputs, state):
    """The tunnel's bed on thrust's slot from TUNNEL_ARM_S after the opening (X2); none while the
    tunnel is quiet (TN1)."""
    tun = state.tunnel
    if tun is None or tun.get("quiet") or inputs.t - tun["since"] < TUNNEL_ARM_S - HOLD_EPS_S:
        return None
    share = (state.tunnel_g - TUNNEL_G_FLOOR) / (TUNNEL_G_FULL - TUNNEL_G_FLOOR)
    size = TUNNEL_PCT * min(1.0, max(0.0, share))
    if size <= 0:
        return None
    return _periodic("tunnel", "sine", "x", size, TUNNEL_PERIOD_MS, limits.MAX_LIFE_MS, True,
                     None, "tunnel", BED, slot=SLOT["thrust"])


def ground_rush(inputs, state, settling):
    """Keeps the alarm (13.16.4 #23) and returns its cadence while it is on; off in the settle
    window."""
    landed, alt, vs = inputs.landed, inputs.radar_altitude_m, inputs.vertical_speed_mps
    sink = None if vs is None else -vs
    if settling:
        state.rush_on, state.rush_clear_since = False, None
        return None
    if not state.rush_on:
        state.rush_clear_since = None
        state.rush_on = landed is False and alt is not None and alt > 0 and sink is not None \
            and sink > RUSH_SINK_ON and alt / sink < RUSH_TIME_ON_S
    else:
        clear = landed is not False or alt is None or alt <= 0 or sink is None \
            or sink < RUSH_SINK_OFF or alt / sink > RUSH_TIME_OFF_S     # alt <= 0: 13.19 T3
        if not clear:
            state.rush_clear_since = None
        else:
            if state.rush_clear_since is None:
                state.rush_clear_since = inputs.t
            if inputs.t - state.rush_clear_since >= RUSH_CLEAR_S - HOLD_EPS_S:
                state.rush_on, state.rush_clear_since = False, None
    if not state.rush_on:
        return None
    return _periodic("ground_rush", "square", "y", RUSH_PCT, RUSH_PERIOD_MS, limits.MAX_LIFE_MS,
                     True, None, "ground rush", CADENCE, slot=SLOT["gunfire"])


# Each cue rule: (inputs, previous, state) -> (why, the gap keys it marks) or None. A rule keeps
# its own memory (arming, the last known word) whether or not its cue plays; the gap keys are
# marked by `wanted` for every candidate, played or dropped (rule 4), and in the settle window too,
# where nothing is chosen (13.21.3 ST1).
def _proximity(inputs, previous, state):
    """13.19 T4: for PROX_LIFTOFF_S after a lift-off (`landed` True to False, not from not known)
    no candidate at all, so nothing is marked in `cue_t` and nothing is dropped; a snapshot exactly
    PROX_LIFTOFF_S after it is outside the window."""
    now, before, t = _get(inputs, "warn_prox"), _get(previous, "warn_prox"), inputs.t
    if _get(previous, "landed") is True and inputs.landed is False:
        state.prox_lift_t = t
    if state.prox_lift_t is not None and t - state.prox_lift_t < PROX_LIFTOFF_S - HOLD_EPS_S:
        return None
    if inputs.landed is not False:
        return None
    if now in MAJOR and (before == "NOMINAL" or before in MINOR) \
            and _gap_ok(state, "proximity major", t):
        return "proximity major", ("proximity", "proximity major")
    if now in MINOR and before == "NOMINAL" and _gap_ok(state, "proximity", t):
        return "proximity", ("proximity",)
    return None


def _autopilot(inputs, previous, state):
    """13.16.4 #24, read with 13.21.3 AP1: at the fall nothing plays; the fall is kept
    (`ap_pending`) and gives the candidate at the first snapshot AP_CONFIRM_S or more after it,
    unless ESP or G-safe is not false, the engines or the power plant not powered, `landed` not
    false or a jump with the gear up first (then it is dropped, silently). `wanted` drops it in
    the settle window. The arming is spent at the fall, kept or not."""
    esp, safe, t = _get(inputs, "esp"), _get(inputs, "g_safe"), inputs.t
    if state.ap_pending is not None:
        if esp is not False or safe is not False or inputs.power_engines is not True \
                or _get(inputs, "power_powerplants") is not True or inputs.landed is not False \
                or (inputs.jump is True and inputs.gear != "DEPLOYED"):
            state.ap_pending = None
        elif t - state.ap_pending >= AP_CONFIRM_S - HOLD_EPS_S:
            state.ap_pending = None
            return "autopilot", ()
    if esp is True and safe is True:
        state.ifcs_on_t, state.ap_armed = t, True
        return None
    if not (esp is False and safe is False and state.ap_armed):
        return None
    state.ap_armed = False                         # once per falling, played or not
    if state.ifcs_on_t is None or t - state.ifcs_on_t > AP_WINDOW_S + HOLD_EPS_S:
        return None
    if inputs.power_engines is not True or _get(previous, "power_engines") is not True \
            or _get(inputs, "power_powerplants") is not True or inputs.landed is not False:
        return None
    if inputs.jump is True and inputs.gear != "DEPLOYED":
        return None
    state.ap_pending = t                           # kept: the candidate AP_CONFIRM_S later
    return None


def _shields(inputs, previous, state):
    now, before, t = _get(inputs, "warn_shld"), _get(previous, "warn_shld"), inputs.t
    if before in MAJOR and now == "NOMINAL" and _get(inputs, "power_shields") is True \
            and _gap_ok(state, "shields up", t):
        return "shields up", ("shields up",)
    if before == "NOMINAL" and now in MAJOR and _get(previous, "power_shields") is True \
            and _gap_ok(state, "shields down", t):
        return "shields down", ("shields down",)
    return None


def _master_mode(inputs, previous, state):
    word, t, known, out = inputs.master, inputs.t, state.master_known, None
    if word not in ("SCM", "NAV"):
        return None
    if known is not None and word != known[0] and t - known[1] <= MASTER_SEEN_S + HOLD_EPS_S \
            and _gap_ok(state, "master_mode", t):
        out = ("to nav" if word == "NAV" else "to scm"), ("master_mode",)
    state.master_known = (word, t)
    return out


def _power(inputs, previous, state):
    if _get(previous, "power_powerplants") is False and _get(inputs, "power_powerplants") is True \
            and _gap_ok(state, "power", inputs.t):
        return "power on", ("power",)
    return None


def _air_edge(inputs, previous, state):
    d, speed, out = inputs.atmospheric_density, inputs.speed_mps, None
    if d is not None and inputs.landed is False and speed is not None and speed >= AIR_SPEED_MPS \
            and _gap_ok(state, "air_edge", inputs.t):
        for old in state.density:
            if old is not None and abs(d - old) >= AIR_STEP - 1e-9 and min(d, old) <= AIR_THIN:
                out = "air edge", ("air_edge",)
                break
    state.density.append(d)
    return out


def _liftoff(inputs, previous, state):
    if _get(previous, "landed") is True and inputs.landed is False \
            and inputs.power_engines is True and _gap_ok(state, "liftoff", inputs.t):
        return "liftoff", ("liftoff",)
    return None


def _boost_ready(inputs, previous, state):
    r = _get(inputs, "boost_reserves")
    if r is None:                                  # 13.21.3 BO1: not known ends the arming
        state.boost_armed = False
        return None
    if r < BOOST_ARM_BELOW:
        state.boost_armed = True
        return None
    if state.boost_armed and r >= BOOST_FULL - 1e-9 \
            and inputs.boost_engaged is False:
        state.boost_armed = False
        return "boost ready", ()
    return None


def _switch(inputs, previous, state):
    for name, why in (("lights_on", "lights"), ("lamp", "night vision")):
        now, before = _get(inputs, name), _get(previous, name)
        if isinstance(now, bool) and isinstance(before, bool) and now != before:
            return (why, ("switch",)) if _gap_ok(state, "switch", inputs.t) else None
    return None


def _fuel(inputs, previous, state):
    now, before = _get(inputs, "fuel_hydrogen"), _get(previous, "fuel_hydrogen")
    if now is None or before is None or not 0 <= before - now < FUEL_MAX_FALL:
        return None
    for mark, why in FUEL_MARKS:
        if before > mark >= now:
            return why, ()
    return None


CUE_RULES = (_proximity, _autopilot, _shields, _master_mode, _power, _air_edge, _liftoff,
             _boost_ready, _switch, _fuel)


def _cue(why):
    effect, _priority, axis, wave, period, length = CUES[why]
    return _periodic(effect, wave, axis, CUE_PCT, period, length, False, None, why, EVENT,
                     slot=CUE_SLOT)


def choose(state, candidates, t, settings=None):
    """Section 13.16.5's chooser: `candidates` [(why, gap keys)] of one snapshot (or one tick, for
    the ping) at time `t`. Marks each candidate's gap keys at `t`; drops one whose effect is off in
    settings (not logged: the user switched it off); then, unless `state.cue_busy` is later than
    `t`, starts the one of lowest priority (ties: the effect's name) and sets `cue_busy` to `t` +
    its length + CUE_MARGIN_S; every other is appended to `state.dropped`. Returns the Command, or
    None."""
    for _why, keys in candidates:
        for key in keys:
            state.cue_t[key] = t
    live = sorted((CUES[why][1], CUES[why][0], why) for why, _k in candidates
                  if _on(settings, CUES[why][0]))
    if not live:
        return None
    winner = None if state.cue_busy > t + 1e-9 else live[0]
    for item in live:
        if item is not winner:
            state.dropped.append({"effect": item[1], "why": item[2]})
    if winner is None:
        return None
    length = CUES[winner[2]][5]
    state.cue_busy = t + length / 1000.0 + CUE_MARGIN_S
    state.cue_pending = length
    return _cue(winner[2])


def wanted(inputs, previous, state, settings=None):
    """The commands wanted at this snapshot: the one-shots it fires (none in the settle window),
    at most one cue (section 13.16.5) and every continuous effect live now. Effects off in
    `settings` still record what they see, so turning one on fires nothing old. Each call starts
    the tick's choosing: `state.dropped` is emptied."""
    state.dropped = []
    if inputs is None:
        return []
    if state.seq is not None and inputs.seq == state.seq:
        return list(state.continuous)
    state.seq = inputs.seq
    state.cue_pending = None
    appeared = inputs.in_vehicle is True and (previous is None or previous.in_vehicle is not True)
    if appeared or inputs.entity_changed is True:
        state.settle_until = inputs.t + limits.SETTLE_S
        state.settle_count += 1
    settling = state.settle_until is not None and inputs.t < state.settle_until
    candidates = []
    word = tunnel(inputs, state, settling)         # before thrust and stiffness read the load
    if word is not None:
        candidates.append((word, ()))
    out = []
    for fn in ONE_SHOTS:
        cmd = fn(inputs, previous, state)
        if cmd is not None and not settling and _on(settings, cmd.effect):
            out.append(cmd)
    for rule in CUE_RULES:
        got = rule(inputs, previous, state)
        if got is not None:
            candidates.append(got)
    if settling:
        state.ap_pending = None                    # 13.21.3 AP1: a kept fall ends in the window
        for _why, keys in candidates:              # ST1: the gap runs from the window; nothing
            for key in keys:                       # is chosen, sent or logged
                state.cue_t[key] = inputs.t
    elif candidates:
        cue = choose(state, candidates, inputs.t, settings)
        if cue is not None:
            out.append(cue)
    continuous = [thrust(inputs, state), boost(inputs, state), buffet(inputs, state),
                  quantum_spool(inputs, state), tunnel_bed(inputs, state),
                  ground_rush(inputs, state, settling)] + stiffness(inputs, state)
    state.continuous = [c for c in continuous if c is not None and _on(settings, c.effect)]
    return out + state.continuous


# --- the button map in force (plan T1220) ----------------------------------------------------
def _is_map(mapping):
    """True when `mapping` has exactly BUILTIN's shape: a dict with every role and no other, each a
    sorted tuple of (slot, button) pairs with no pair twice (at most one for a role of ONE_BUTTON),
    the slot a string and the button a whole number from 1 to BUTTON_MAX."""
    if not isinstance(mapping, dict) or set(mapping) != set(BUILTIN):
        return False
    for role, pairs in mapping.items():
        if not isinstance(pairs, tuple) or (role in ONE_BUTTON and len(pairs) > 1):
            return False
        for pair in pairs:
            if not isinstance(pair, tuple) or len(pair) != 2 or not isinstance(pair[0], str) \
                    or type(pair[1]) is not int or not 1 <= pair[1] <= BUTTON_MAX:
                return False
        if list(pairs) != sorted(set(pairs)):
            return False
    return True


def set_buttons(state, mapping):
    """Put a button map in force on `state`: True when taken. One of another shape (`_is_map`) is
    refused, False, and the map in force stays. What was under way on a button whose role moved is
    forgotten: a belief that was on ends (why `lost`: the button it followed is gone, and a hum
    with no button would have nothing to end it), and so do a jettison's hold and a ping's press. A
    role that kept its button keeps all of it, so the same map again changes nothing."""
    if not _is_map(mapping):
        return False
    before, state.buttons = state.buttons, dict(mapping)
    moved = {role for role, pairs in state.buttons.items() if pairs != before[role]}
    for name in BELIEFS:
        if name in moved:
            _set(state, name, False, "lost")
    if "jettison" in moved:
        state.jettison_since, state.jettison_done = None, False
    if "ping" in moved:
        state.ping_armed = False
    return True


def set_modes(state, modes):
    """Put the activation modes in force on `state`: True when taken. Anything but a dict with exactly the
    roles of MODE_ROLES, each a word or None, is refused, False, and the modes in force stay. A role whose
    word changed forgets what was under way, as in `set_buttons`: its belief ends (why `lost`), the
    jettison's hold is forgotten. The same modes again change nothing."""
    if not isinstance(modes, dict) or set(modes) != set(MODE_ROLES) \
            or not all(word is None or isinstance(word, str) for word in modes.values()):
        return False
    before, state.modes = state.modes, dict(modes)
    for role, word in state.modes.items():
        if word == before[role]:
            continue
        if role == "jettison":
            state.jettison_since, state.jettison_done = None, False
        else:
            _set(state, role, False, "lost")
    return True


def _one(state, role):
    """The one (slot, button) of a role of ONE_BUTTON, or None when it has none."""
    pairs = state.buttons[role]
    return pairs[0] if pairs else None


def _held(rig, pair):
    """True while the pair's button is held; False with no pair, or its device not readable."""
    held = None if pair is None else _device(rig, pair[0], "held")
    return held is not None and pair[1] in held


# --- the rig's stand-ins (R58, P3, P4) -------------------------------------------------------
def seat_mode(knob, inputs):
    """(the seat's mode, what gave it): the ship's own operator mode where SHIP_MODE has its word
    (1 to 5 or NO_TOOL, FROM_SHIP), else the resolved knob (1 to 5, or None when not seen,
    FROM_KNOB). Pure (T1082)."""
    word = None if inputs is None else inputs.op_mode
    if word in SHIP_MODE:
        return SHIP_MODE[word], FROM_SHIP
    return knob, FROM_KNOB


def _fire_mode(rig, knob, inputs, state):
    """P4, and the ship's word first (T1082). With the word the fire mode is the mode's own: "guns"
    in 1, "missiles" in 2, None in every other, whatever moved it, so a press of `mode_toggle` (the
    user's js1 4) needs no guess. Without it: None until the knob is seen; "guns" when the resolved
    knob turns to 1, "missiles" when it turns to 2, None on 3 to 5; a knob not seen (None) changes
    nothing. When the settle window starts (a new seat or ship) it is set from the knob again. Then
    each press of a `mode_toggle` button flips guns and missiles (nothing when None). The knob is
    followed under the word too, so when the word goes the last mode stays until the knob next
    turns."""
    mode, source = seat_mode(knob, inputs)
    turned = knob is not None and (knob != state.fm_knob or state.fm_settle != state.settle_count)
    if knob is not None:
        state.fm_knob, state.fm_settle = knob, state.settle_count
    if source == FROM_SHIP:
        state.fire_mode = KNOB_MODE.get(mode)
        return state.fire_mode
    if turned:
        state.fire_mode = KNOB_MODE.get(knob)
    for device in DEVICES:
        for button in (_device(rig, device, "pressed") or ()):
            if (device, button) in state.buttons["mode_toggle"] and state.fire_mode is not None:
                state.fire_mode = "missiles" if state.fire_mode == "guns" else "guns"
    return state.fire_mode


# --- mining and salvage (13.10): the beliefs and the six stand-ins, and the ping --------------
def _device(rig, device, part):
    """A RigNow's `<device>_<part>` (held, pressed, changes or ages), or for "x1" and "x2" that part of
    `more[device]`; None when the rig or the device is not readable, or the read has no such device."""
    if rig is None or device in ("ab6", "mtq"):
        return None if rig is None else getattr(rig, device + "_" + part, None)
    more = getattr(rig, "more", None)
    found = more.get(device) if isinstance(more, dict) else None
    return None if found is None else found[MORE_PARTS.index(part)]


def _set(state, name, on, why):
    """Set a belief. `why` and `newest` move only when its value changes; a belief turned off
    forgets its hold and its speed spell (`laser` its shield level too)."""
    tools = state.tools
    if tools["beliefs"][name] != on:
        tools["beliefs"][name], tools["why"][name], tools["newest"] = on, why, name
    if not on:
        state.tool_hold.pop(name, None)
        state.tool_fast.pop(name, None)
        if name == "laser":
            state.tool_shield = None


def _release(state, name, now, exact=False):
    """Rule 6 at a release, at `now`, of the button whose press turned `name` on: off, why `release`,
    when the hold lasted SMART_HOLD_S or more by the tick clock, or SMART_HOLD_EXACT_S where the rig
    timed both the press and the release (`exact`); else latched (the hold forgotten)."""
    start, timed = state.tool_hold.pop(name)
    limit = SMART_HOLD_EXACT_S if exact and timed else SMART_HOLD_S
    if now is not None and now - start >= limit - HOLD_EPS_S:
        _set(state, name, False, "release")


def _rock_broke(state, inputs):
    """Rule 8 (Dec 22, 2026): True when the shields have fallen by BREAK_FALL or more from their highest
    since the laser's belief came on, with the ship at TOOL_SPEED_MAX or under (or its speed not
    known). Faster, or with the level not known or the shields off, the mark starts again."""
    level, speed = inputs.shield_level, inputs.speed_mps
    if level is None or inputs.power_shields is False or (speed is not None and speed > TOOL_SPEED_MAX):
        state.tool_shield = None
        return False
    high = state.tool_shield
    state.tool_shield = level if high is None else max(high, level)
    return high is not None and high - level >= BREAK_FALL - HOLD_EPS_S


def _belief_mode(name):
    return TOOL_KNOB["mining" if name == "laser" else "salvage"]


def laser_period_ms(power):
    """The laser hum's period from the lever's place (FULL as 1): LASER_PERIOD_MS from rest to
    FULL, rounded half up to a step of LASER_PERIOD_STEP_MS; LASER_PERIOD_UNKNOWN_MS when None."""
    if power is None:
        return LASER_PERIOD_UNKNOWN_MS
    rest, full = LASER_PERIOD_MS
    step = LASER_PERIOD_STEP_MS
    return int(step * math.floor((rest + (full - rest) * power) / step + 0.5))


def _detent_presses(rig):
    """The knob detents (limits.KNOB_DETENTS, MTQ 17 to 21) pressed in this read: from the MTQ's
    ordered changes (the presses among them) where the rig hands them on, else from its presses.
    Presses, never the held mask."""
    changes = _device(rig, "mtq", "changes")
    if changes is not None:
        pressed = [b for b, down in changes if down]
    else:
        pressed = _device(rig, "mtq", "pressed") or ()
    return [b for b in pressed if b in limits.KNOB_DETENTS]


def _other_detent(name, detents, source=FROM_KNOB):
    """Rule 1's clause of 13.19.11 V1: a press in this read of a knob detent other than the
    belief's own mode's (16 + its knob: 20 for `laser`, 21 for the salvage five) ends it. While the
    ship's own word gives the mode (T1082) a press of the other tool's detent does not: no ship of
    the fleet has both tools, so the ship ignores it and the word stays. One of 17 to 19 still
    does: every seat seen has those modes, and a round trip through one inside a read is over
    before the word can show it."""
    own = 16 + _belief_mode(name)
    tools = [16 + k for k in TOOL_KNOB.values()] if source == FROM_SHIP else []
    return any(b != own and b not in tools for b in detents)


def beliefs(rig, knob, inputs, state, now=None, live=True):
    """Keep the six beliefs by section 13.10.5's seven rules and rule 8, in their order, and `tools["power"]`.
    The mode of rules 1 and 5 is the seat's (`seat_mode`, T1082): the ship's own word, else the knob.
    Returns the presses counted on this call as [(device, button)] in the order the rig gives them
    (the AB6's, then the MTQ's); none while not `live` (rule 4). `now` None (an old caller): no
    hold is measured, so every press is a tap, and the speed spell runs on `inputs.t`. A belief
    follows its one pair in `state.buttons` (T1220); with no pair it never turns on, and rule 3 asks
    about no device for it. Rule 6 reads a release from the device's ordered changes where the rig
    hands them on (T730), so a release and a new press inside one read after a hold count in their
    order; else from the newest mask (where that one case reads as the press alone, 13.10.5). Rule 6 is
    the rule of a toggle the game has on `smart_toggle`. The belief's mode in `state.modes` (T1220, stage
    S3) may be another: under one of FLIP_MODES each press flips it and no release ends it; under
    HOLD_MODE its press turns it on, and its button's release, read the same two ways, turns it off, why
    `release`, however short the hold, one that came while not `live` at the next live tick. While not
    `live` the beliefs are kept as they are (rules 1 to 3 still end them), and a running hold and a
    running speed spell are forgotten. Rule 1 also ends a belief, why `mode`, on a press in this
    read of another mode's knob detent (13.19.11 V1: a round trip of the knob inside one read leaves
    the resolved knob where it was), live or not, before rule 5's presses (`_other_detent` says
    which detents count while the ship's word gives the mode).
    Rule 6 times a hold to a report where the rig gives its changes' ages (Dec 22, 2026), so a pulse of
    250 to 350 ms, which the tick clock could take for a tap, ends at its release.
    Rule 8 (Dec 22, 2026): the game cuts the mining laser by itself when the rock breaks (the user's
    word), and nothing it sends says so: on Dec 21 the hum ran on for 13 to 25 s after a rock broke,
    until the mode was changed. What does show is the burst reaching the shields: a small fall with
    nobody shooting (`_rock_broke`). It ends `laser`, why `broke`. A rock that breaks too far away to
    touch the shields is still missed, and so is a laser that stops as an extraction runs out."""
    mode, source = seat_mode(knob, inputs)
    tools = state.tools
    flaps = None if rig is None else rig.flaps
    tools["power"] = None if flaps is None else (flaps if FLAPS_FULL_AT_ONE else 1.0 - flaps)
    seat = state.tool_settle != state.settle_count
    state.tool_settle = state.settle_count
    detents = _detent_presses(rig)
    own = {name: _one(state, name) for name in BELIEFS}    # each belief's (device, button), or None
    for name, pair in own.items():
        if inputs is None or mode != _belief_mode(name) \
                or _other_detent(name, detents, source):                       # rule 1
            _set(state, name, False, "mode")
        elif seat:                                                             # rule 2
            _set(state, name, False, "seat")
        elif pair is not None and _device(rig, pair[0], "held") is None:       # rule 3
            _set(state, name, False, "lost")
    if inputs is None or not live:                                             # rule 4
        state.tool_hold.clear()
        state.tool_fast.clear()
        return []
    # The rig's changes in order (presses and releases, T730's `<device>_changes`) where the device
    # hands them on, else its presses alone; the AB6's first, then the MTQ's.
    events = []
    for device in DEVICES:
        changes = _device(rig, device, "changes")
        ages = None if now is None else _device(rig, device, "ages")
        if changes is not None:
            ages = ages if ages is not None and len(ages) == len(changes) else (None,) * len(changes)
            events += [(device, b, bool(down), age) for (b, down), age in zip(changes, ages)]
        else:
            events += [(device, b, True, None) for b in (_device(rig, device, "pressed") or ())]
    presses = [(device, b) for device, b, down, _age in events if down]
    on = tools["beliefs"]
    for device, button, down, age in events:
        at = now if age is None else now - age
        if not down:                                       # rule 6, at the release in its order
            for name, pair in own.items():
                if pair == (device, button) and state.modes[name] == HOLD_MODE:
                    _set(state, name, False, "release")
                elif pair == (device, button) and name in state.tool_hold:
                    _release(state, name, at, age is not None)
            continue
        if (device, button) in state.buttons["laser_type"] and mode == TOOL_KNOB["mining"]:  # rule 5
            _set(state, "laser", False, "type")
        for name, pair in own.items():
            if pair != (device, button) or mode != _belief_mode(name):
                continue
            word = state.modes[name]
            _set(state, name, word == HOLD_MODE or not on[name], "press")
            if on[name] and now is not None and word != HOLD_MODE and word not in FLIP_MODES:
                state.tool_hold[name] = (at, age is not None)
    for name in BELIEFS:                                   # by the newest mask: a held toggle's release ...
        if on[name] and state.modes[name] == HOLD_MODE and not _held(rig, own[name]):
            _set(state, name, False, "release")
    for name in list(state.tool_hold):                     # ... and rule 6's
        if not _held(rig, own[name]):
            _release(state, name, now)
    clock = now if now is not None else inputs.t
    speed = inputs.speed_mps
    for name in BELIEFS:                                                       # rule 7
        if not on[name] or speed is None or speed <= TOOL_SPEED_MAX:
            state.tool_fast.pop(name, None)
            continue
        since = state.tool_fast.setdefault(name, clock)
        if clock - since >= TOOL_SPEED_S - HOLD_EPS_S:
            _set(state, name, False, "speed")
    if on["laser"] and _rock_broke(state, inputs):                             # rule 8
        _set(state, "laser", False, "broke")
    return presses


def _ping(rig, state, presses):
    """True on the tick the release of the ping's button (the user's js1 20) is seen after a press
    counted while live: held before and not now, or pressed again (a release between), or a press
    and its release inside one read. Never with no button for it."""
    pair = _one(state, "ping")
    if pair is None or _device(rig, pair[0], "held") is None:
        state.ping_armed = False
        return False
    count, held = presses.count(pair), _held(rig, pair)
    fired = state.ping_armed and (count > 0 or not held)
    if count and not held:
        fired = True
    state.ping_armed = held and (count > 0 or state.ping_armed)
    return fired


def _jettison(rig, mode, state, presses, now):
    """True on the tick the jettison goes off, in Mining (the seat's `mode`). With its binding on
    JETTISON_WAITS (the user's MTQ 1): once per hold of its button, on the tick the hold, counted from its
    press, reaches JETTISON_HOLD_S; it needs `now`. With any other mode: on the tick of its press, and
    nothing more while it is held. Never with no button for it."""
    pair = _one(state, "jettison")
    if state.modes["jettison"] != JETTISON_WAITS:
        return mode == TOOL_KNOB["mining"] and pair in presses
    if now is None or mode != TOOL_KNOB["mining"] or not _held(rig, pair):
        state.jettison_since, state.jettison_done = None, False
        return False
    if pair in presses:
        state.jettison_since, state.jettison_done = now, False
    if state.jettison_since is None or state.jettison_done \
            or now - state.jettison_since < JETTISON_HOLD_S - HOLD_EPS_S:
        return False
    state.jettison_done = True
    return True


def tools_wanted(rig, knob, inputs, state, settings=None, now=None, live=True):
    """The beliefs kept (always), then section 13.10.4's six and the ping: nothing while not
    `live`, in the settle window, or off in settings (a one-shot then only records what it saw).
    Which tool's effects may play is the seat's mode (`seat_mode`, T1082)."""
    mode, _source = seat_mode(knob, inputs)
    presses = beliefs(rig, knob, inputs, state, now, live)
    if inputs is None or not live:
        state.ping_armed, state.jettison_since, state.jettison_done = False, None, False
        return []
    ping = _ping(rig, state, presses)
    jettison = _jettison(rig, mode, state, presses, now)
    if state.settle_until is not None and inputs.t < state.settle_until:
        return []
    mining, salvage = mode == TOOL_KNOB["mining"], mode == TOOL_KNOB["salvage"]
    on = state.tools["beliefs"]
    out = []

    def add(cmd):
        if _on(settings, cmd.effect):
            out.append(cmd)

    def pressed(*roles):
        return any(pair in presses for role in roles for pair in state.buttons[role])

    if mining and on["laser"]:
        add(_bed("laser", "sine", "x", LASER_PCT, laser_period_ms(state.tools["power"]), "laser"))
    if salvage and any(on[n] for n in SALVAGE_TOGGLES):
        field = any(on[n] for n in FIELD_BELIEFS)
        add(_bed("beam", "sine", "x", BEAM_PCT, BEAM_PERIOD_MS["field" if field else "scrape"],
                 "beam field" if field else "beam scrape"))
    if mining and pressed("module"):
        add(_event("module", "square", "x", MODULE_PCT, MODULE_PERIOD_MS, MODULE_MS, MODULE_GAP_MS,
                   "module"))
    if (mining and pressed("laser_type")) or (salvage and pressed("structural", "salvage_modifier")):
        add(_event("tool_mode", "square", "y", TOOL_MODE_PCT, TOOL_MODE_PERIOD_MS, TOOL_MODE_MS,
                   TOOL_MODE_GAP_MS, "tool mode"))
    if jettison:
        add(_event("jettison", "square", "y", JETTISON_PCT, JETTISON_PERIOD_MS, JETTISON_MS,
                   JETTISON_GAP_MS, "jettison"))
    if salvage and pressed("tractor"):
        add(_event("tractor", "square", "x", TRACTOR_PCT, TRACTOR_PERIOD_MS, TRACTOR_MS,
                   TRACTOR_GAP_MS, "tractor throw"))
    # The ping (13.16.4 #31): a cue, with the power plant and the sensors powered and its own gap,
    # through the chooser on the tick clock (13.16.5 rule 6).
    clock = now if now is not None else inputs.t
    if ping and _get(inputs, "power_sensors") is True \
            and _get(inputs, "power_powerplants") is True and _gap_ok(state, "ping", clock):
        cue = choose(state, [("ping", ("ping",))], clock, settings)
        state.cue_pending = None                   # chosen on the tick clock already
        if cue is not None:
            out.append(cue)
    return out


def rig_wanted(rig, knob, inputs, state, settings=None, now=None, live=True):
    """Called on every tick, after `wanted`, with the rig's state (a RigNow, or None), the resolved
    knob (1 to 5 or None), and from the governor its tick clock `now` and `live` (false when the
    gate is closed or the service is not `active`, section 13.10.6). Keeps the seat's mode
    (`state.mode`, `state.mode_from`: the ship's word, else the knob, T1082) and the fire mode; returns
    the gunfire cadence while its five conditions hold (a button of `guns1` or `guns2` held, fire
    mode guns, `master` SCM, `power_weapons` true, `weapons_ready` true), the faster one while one of
    `guns2` is, and a missile_launch event on a tick whose presses hold a button of `missile` while
    the fire mode is missiles, `master` SCM and `power_weapons` true (not in the settle window).
    Group 2 alone plays since T1220, for a stick that has it on a button of its own; on the user's
    grip it is the trigger's second stage, never held without the first (seen: 0 of 384,347 trace
    lines of Dec 27 and 28, 2026). Off in settings, it still tracks the fire mode. Then keeps the six
    beliefs and adds what `tools_wanted` returns (section 13.10). Gunfire is not wanted while the
    ground-rush alarm has its slot (13.16.4 #23, with `ground_rush` on in settings).

    A cue `wanted` chose at this tick's snapshot has its `cue_busy` moved onto this tick's clock
    (`now` + its length + CUE_MARGIN_S, when later): the governor plays it now, and a snapshot is
    never handed to it before it arrived, so the next cue cannot start inside this one whatever
    the snapshot's age."""
    if state.cue_pending is not None and now is not None:
        state.cue_busy = max(state.cue_busy, now + state.cue_pending / 1000.0 + CUE_MARGIN_S)
    state.cue_pending = None
    state.mode, state.mode_from = seat_mode(knob, inputs)
    mode = _fire_mode(rig, knob, inputs, state)
    tools = tools_wanted(rig, knob, inputs, state, settings, now, live)
    if inputs is None or rig is None:
        return tools
    first = any(_held(rig, pair) for pair in state.buttons["guns1"])
    second = any(_held(rig, pair) for pair in state.buttons["guns2"])
    launched = any(button in (_device(rig, device, "pressed") or ())
                   for device, button in state.buttons["missile"])
    armed = inputs.master == "SCM" and inputs.power_weapons is True
    out = []
    alarm = state.rush_on and _on(settings, "ground_rush")
    if (first or second) and mode == "guns" and armed and not alarm \
            and inputs.weapons_ready is True and _on(settings, "gunfire"):
        out.append(_periodic("gunfire", "square", "y", GUN_PCT,
                             GUN_2_PERIOD_MS if second else GUN_PERIOD_MS, limits.MAX_LIFE_MS,
                             True, None, "gunfire 2" if second else "gunfire", CADENCE))
    settling = state.settle_until is not None and inputs.t < state.settle_until
    if launched and mode == "missiles" and armed and not settling \
            and _on(settings, "missile_launch"):
        out.append(_event("missile_launch", "square", "x", LAUNCH_PCT, LAUNCH_PERIOD_MS,
                          LAUNCH_MS, LAUNCH_GAP_MS, "missile launch"))
    return out + tools
