"""Pure: Inputs now and before, the effects' own state and the settings -> the wanted commands
(plan T693 section 5.5, R21 to R28).

One function per effect. `wanted` runs them all once per new snapshot (a new `Inputs.seq`); read
again for the same snapshot it hands back the continuous commands only, so a one-shot is asked for
once. Magnitudes here are each effect's own maximum: the governor scales them by strength and
master, caps them and sends them; this module sends nothing, keeps no clock and reads no file.

Every number below is a starting value from the plan's table. Stage B2b sets the final ones from
the bench (M2) and the recorded flight (M3), and writes each into ffb/BENCH.md with its reason. A
magnitude's percent is of the base's full torque (raw 32767, plan section 4.7 W2): the values were
rewritten from the old convention (1 % = raw 100) so that each effect keeps the raw value it had
(boost 12 became 3.7, raw 1,200 became 1,212).
`Q_MIN` and `Q_MAX` are None until M3 gives them (the density's unit is not known), and while
either is None the buffet is off whatever the settings say (R26).

The settle window (R28): for SETTLE_S after the vehicle part appears (the first snapshot that has
one, also the very first snapshot read) and after `vehicle_entity` changes, every one-shot only
records what it sees. The window starts at the snapshot that brings the change, so the values of
two ships are never compared with a one-shot firing.
"""
import math
import re
from collections import deque, namedtuple

from . import limits

EFFECTS = ("boost", "gear", "vtol", "touchdown", "countermeasure", "buffet", "stiffness")

# One wanted command. `kind` "periodic" or "spring"; for a spring `magnitude` is its saturation
# and `coefficient` its coefficient (percent), `wave` and `period_ms` are None. `min_gap_ms` is a
# one-shot's least gap between two plays (None for a continuous effect). `why` is a fixed word and,
# where there is one, a schema enum name.
Command = namedtuple("Command", "effect slot kind wave axis magnitude period_ms duration_ms "
                                "coefficient continuous min_gap_ms why")

SLOT = {"boost": 1, "gear": 2, "vtol": 3, "touchdown": 4, "countermeasure": 5, "buffet": 6}
STIFF_SLOTS = {"x": 7, "y": 8}

# --- boost (R21): while boost_engaged is true, continuous -------------------------------------
BOOST_PCT, BOOST_PERIOD_MS = 74.0, 50         # raw 24,248; 20 Hz (the user: 'as close to the new 75% ceiling as possible', Dec 13 ~6:21 PM)

# --- gear and vtol (R22, R23): once at each change into one of the four states ----------------
GEAR_STATES = ("DEPLOYING", "RETRACTING", "DEPLOYED", "RETRACTED")
THUNK_PCT, THUNK_PERIOD_MS, THUNK_MS, THUNK_GAP_MS = 74.0, 50, 100, 300    # raw 24,248 (as close to the 75 % cap as possible)

# --- touchdown (R24): learned rest height per ship class --------------------------------------
TD_TOL = 0.15                  # m: "within" the rest height
TD_SINK = 0.3                  # m/s: the least sink rate that bumps
TD_SINK_FULL = 5.0             # m/s: the sink rate of the largest bump
TD_PCT = (74.0, 74.0)          # the bump at TD_SINK and at TD_SINK_FULL, linear between (raw
                               # 786 and 1,999)
TD_ARM_M = 1.0                 # m above the rest height that arms it
TD_LEARN_S = 1.0               # s of `landed` before the radar altitude is the rest height
TD_HISTORY = 3                 # snapshots of sink rate looked back on
TD_PERIOD_MS, TD_MS = 60, 120
TD_GAP_MS = 1000               # the least gap between two bumps (G2): a radar reading that
                               # flickers between a pad and the ground beside it must not buzz
REST_MAX_M = 50.0              # a learned height outside 0 to this is not kept (plan 5.6)
CLASS_RE = re.compile(r"[A-Za-z0-9_]{1,64}")

# --- countermeasure (R25): a count lower by 1 to 8 -------------------------------------------
CM_PCT, CM_PERIOD_MS, CM_MS = 74.0, 60, 60     # raw 24,248 (as close to the 75 % cap as possible)
CM_GAP_MS = 150                # launches inside this count as one; also the one-shot's min gap
CM_MAX_DROP = 8
CM_KINDS = (("decoys", "DECOY"), ("noise", "NOISE"))

# --- buffet (R26): q = density * speed^2 over Q_MIN, continuous; off until M3 -----------------
Q_MIN = None
Q_MAX = None
BUFFET_PCT, BUFFET_PERIOD_MS, BUFFET_TAU_S = 74.0, 70, 0.5    # at most raw 24,248 (still off: Q_MIN / Q_MAX unset)

# --- stiffness (R27, R18): an added spring while filtered G is over G0 ------------------------
G0, G1 = 2.0, 8.0              # coefficient 0 at G0, 100 at G1, linear
G_MAX = 12.0                   # G is clamped to 0..G_MAX first
G_STEP_MAX = 6.0               # a larger step between two snapshots is ignored for that snapshot
G_TAU_S = 0.3                  # then low-passed with this time constant
# The springs' saturation: limits.SPRING_CAP_PCT, read when the effect runs (plan 4.7 W4), so the
# strength setting spans the whole of it; the governor scales it by strength x master and caps it at
# SPRING_CAP_PCT (G3). A test may patch this to a number; None means "the cap".
STIFF_SATURATION_PCT = None


def _periodic(effect, wave, axis, magnitude, period_ms, duration_ms, continuous, gap, why):
    return Command(effect, SLOT[effect], "periodic", wave, axis, magnitude, period_ms,
                   duration_ms, None, continuous, gap, why)


class State:
    """The effects' own small state. `rest_alt` ({class: m}) is what touchdown learned; the caller
    may load it (`State(rest_alt=...)`) and save it (`learned()`). Everything else is memory."""

    def __init__(self, rest_alt=None):
        self.rest_alt = {}
        for cls, height in (rest_alt.items() if isinstance(rest_alt, dict) else ()):
            self.learn(cls, height)
        self.seq = None
        self.continuous = []
        self.settle_until = None
        self.td_landed_since = None
        self.td_armed = False
        self.td_class = None
        self.td_sinks = deque(maxlen=TD_HISTORY)
        self.cm_last_launch = None
        self.buffet_pct = 0.0
        self.buffet_t = None
        self.g_prev = None
        self.g_filtered = 0.0
        self.g_t = None

    def learn(self, cls, height):
        """Keep a rest height: a class name of [A-Za-z0-9_]{1,64} and a finite height from 0 to
        REST_MAX_M; anything else is dropped. True when kept."""
        if not (isinstance(cls, str) and CLASS_RE.fullmatch(cls)):
            return False
        if not (isinstance(height, (int, float)) and not isinstance(height, bool)
                and math.isfinite(height) and 0 <= height <= REST_MAX_M):
            return False
        self.rest_alt[cls] = float(height)
        return True

    def learned(self):
        return dict(self.rest_alt)


# --- the one-shots: each records what it sees and returns a command or None -------------------
def _change(effect, axis, now, before):
    if now is None or before is None or now == before or now not in GEAR_STATES:
        return None
    return _periodic(effect, "square", axis, THUNK_PCT, THUNK_PERIOD_MS, THUNK_MS, False,
                     THUNK_GAP_MS, effect + " " + now)


def gear(inputs, previous, state):
    return _change("gear", "y", inputs.gear, previous.gear if previous else None)


def vtol(inputs, previous, state):
    """As gear, on axis x. A ship without VTOL reads DEPLOYED always [ref], so it never changes
    and never fires."""
    return _change("vtol", "x", inputs.vtol, previous.vtol if previous else None)


def touchdown(inputs, previous, state):
    cls, alt, landed = inputs.vehicle_class, inputs.radar_altitude_m, inputs.landed
    if cls != state.td_class:
        state.td_class, state.td_armed, state.td_landed_since = cls, False, None
        state.td_sinks.clear()
    state.td_sinks.append(inputs.vertical_speed_mps)
    if landed is True:
        if state.td_landed_since is None:
            state.td_landed_since = inputs.t
        if inputs.t - state.td_landed_since >= TD_LEARN_S and cls is not None and alt is not None:
            state.learn(cls, alt)
        state.td_armed = False
        return None
    state.td_landed_since = None
    rest = state.rest_alt.get(cls) if cls is not None else None
    if landed is not False or rest is None or alt is None:
        state.td_armed = False         # not known closes it: no bump without every input
        return None
    if alt > rest + TD_ARM_M:
        state.td_armed = True
        return None
    if not (state.td_armed and abs(alt - rest) <= TD_TOL):
        return None
    state.td_armed = False             # arrived: once, bump or not
    sinks = [-v for v in state.td_sinks if v is not None]
    worst = max(sinks) if sinks else None
    if inputs.gear != "DEPLOYED" or worst is None or worst < TD_SINK:
        return None
    low, high = TD_PCT
    share = (min(worst, TD_SINK_FULL) - TD_SINK) / (TD_SINK_FULL - TD_SINK)
    return _periodic("touchdown", "square", "y", low + share * (high - low), TD_PERIOD_MS, TD_MS,
                     False, TD_GAP_MS, "touchdown")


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
    return _periodic("countermeasure", "square", "y", CM_PCT, CM_PERIOD_MS, CM_MS, False,
                     CM_GAP_MS, "countermeasure " + launched)


# --- the continuous effects -------------------------------------------------------------------
def boost(inputs, state):
    if inputs.boost_engaged is not True:
        return None
    return _periodic("boost", "sine", "y", BOOST_PCT, BOOST_PERIOD_MS, limits.MAX_LIFE_MS, True,
                     None, "boost")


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
    return _periodic("buffet", "sine", "x", state.buffet_pct, BUFFET_PERIOD_MS,
                     limits.MAX_LIFE_MS, True, None, "buffet")


def stiffness(inputs, state):
    """Two springs (x and y) while the filtered G is over G0. G is clamped to 0..G_MAX; a step of
    more than G_STEP_MAX from the previous snapshot's G is ignored for that snapshot (the filter
    holds); then a low-pass with G_TAU_S. The first G after none only primes the step rule. The
    governor scales the coefficient and the saturation by strength and master, caps the
    saturation at SPRING_CAP_PCT and limits the coefficient's slew (G3, R18)."""
    g = inputs.g_force
    if g is None:
        state.g_prev, state.g_filtered, state.g_t = None, 0.0, None
        return []
    g = min(max(g, 0.0), G_MAX)
    prev, state.g_prev = state.g_prev, g
    if prev is not None and abs(g - prev) <= G_STEP_MAX and state.g_t is not None \
            and inputs.t > state.g_t:
        k = 1.0 - math.exp(-(inputs.t - state.g_t) / G_TAU_S)
        state.g_filtered += (g - state.g_filtered) * k
    state.g_t = inputs.t
    if state.g_filtered <= G0:
        return []
    coefficient = min(100.0, (state.g_filtered - G0) / (G1 - G0) * 100.0)
    saturation = limits.SPRING_CAP_PCT if STIFF_SATURATION_PCT is None else STIFF_SATURATION_PCT
    return [Command("stiffness", STIFF_SLOTS[axis], "spring", None, axis, saturation,
                    None, limits.MAX_LIFE_MS, coefficient, True, None, "g_force")
            for axis in ("x", "y")]


ONE_SHOTS = (gear, vtol, touchdown, countermeasure)


def _on(settings, name):
    return settings is None or settings.effect(name).on


def wanted(inputs, previous, state, settings=None):
    """The commands wanted at this snapshot: the one-shots it fires (none in the settle window)
    and every continuous effect live now. Effects off in `settings` still record what they see,
    so turning one on fires nothing old."""
    if inputs is None:
        return []
    if state.seq is not None and inputs.seq == state.seq:
        return list(state.continuous)
    state.seq = inputs.seq
    appeared = inputs.in_vehicle is True and (previous is None or previous.in_vehicle is not True)
    if appeared or inputs.entity_changed is True:
        state.settle_until = inputs.t + limits.SETTLE_S
    settling = state.settle_until is not None and inputs.t < state.settle_until
    out = []
    for fn in ONE_SHOTS:
        cmd = fn(inputs, previous, state)
        if cmd is not None and not settling and _on(settings, cmd.effect):
            out.append(cmd)
    continuous = [boost(inputs, state), buffet(inputs, state)] + stiffness(inputs, state)
    state.continuous = [c for c in continuous if c is not None and _on(settings, c.effect)]
    return out + state.continuous
