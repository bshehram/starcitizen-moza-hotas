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
is matched by overlap: a play live within 150 ms of the spell, and a play is false when no spell
of its kind is within 150 ms of it. Signals count only while the trace's state is `active` (the
gate), and the stream's one-shots not inside the settle window (0.5 s after a seat or a ship).

Excused, not missing (each section 13.5's own rule, so a governor that keeps it is not faulted):
an event inside its `min_gap` after a play of its own slot ("gap"); an event while another event
plays on its axis, since two events of 70 do not fit one axis of 75 ("no room"); a bed or a
cadence spell covered whole by plays of a higher rank on its axis ("no room").

A trace written before section 13 (tonight's two, Dec 13) has none of the new fields. It is read
for what it has, and every kind whose fields it lacks is listed as not judged; the boost kick needs
`boost_critical`, which came with it. An effect switched off in DIR/settings.json is not judged
either: those settings are today's, not the flight's, and the output says so.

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

FFB = Path(__file__).resolve().parent.parent
DATA = FFB / "data"
EXIT_OK, EXIT_FAULT, EXIT_UNREADABLE = 0, 1, 2

TOL_S = 0.150                  # a play and its signal within this (section 13.8)
BEFORE_S = 1.0                 # the stick's movement in the second before each play
LONG_BED_S = 10.0              # a bed that played over this gets its torque reading printed
EDGE_S = 2.0                   # ... of its first and its last 2 s
WALL_MARGIN_S = 3600.0         # the effect log's lines an hour either side of the trace's span

# Section 13.4's rules, written out again here so that a changed effect shows up as false or
# missing plays instead of moving the judge with it. As effects.py and limits.py name them.
SETTLE_S = 0.5                 # limits.SETTLE_S
SIZE_PCT = 70.0                # every size (13.4)
FLOOR_PCT = 1.0                # a live bed or cadence under 1 % of torque is stopped (13.5 rule 4)
LOAD_ZERO = 0.25               # thrust and stiffness are 0 at this load, full at 1.0
THRUST_LOAD = LOAD_ZERO + (1.0 - LOAD_ZERO) * FLOOR_PCT / SIZE_PCT     # thrust at 1 %
STIFF_LOAD = LOAD_ZERO + (1.0 - LOAD_ZERO) * 1.0 / 100.0                # coefficient 1 of 100
Q_MIN, Q_MAX = 2000.0, 60000.0
BUFFET_Q = Q_MIN + (Q_MAX - Q_MIN) * FLOOR_PCT / SIZE_PCT              # buffet at 1 %
LIT = ("MINOR_FLASHING", "MINOR_ON", "MAJOR_FLASHING", "MAJOR_ON")
GEAR_STATES = ("DEPLOYING", "RETRACTING", "DEPLOYED", "RETRACTED")
CM_MAX_DROP = 8
CM_MERGE_S = 0.150
TD_TOL, TD_ARM_M, TD_LEARN_S, TD_SINK, TD_HISTORY = 0.15, 1.0, 1.0, 0.3, 3
REST_MAX_M = 20.0
CLASS_RE = re.compile(r"[A-Za-z0-9_]{1,64}")
JUMP_GRACE_S = 0.5             # `jump` not known this long inside a spell does not end it
SPOOL_S = 3.0
EXIT_MIN_S = 5.0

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
         ("vehicle_class", "landed", "radar_altitude_m", "vertical_speed_mps", "gear")),
    Kind("buffet", "buffet", "x", 2, "spell", None, None, ("q",)),
    Kind("quantum spool", "quantum", "x", 2, "spell", None, None, ("jump", "gear", "landed")),
    Kind("quantum exit", "quantum", "x", 0, "event", None, None, ("jump", "gear", "landed")),
    Kind("stiffness", "stiffness", "xy", 3, "spell", None, None, ("load",)),
    Kind("engines on", "engines", "y", 0, "event", 1.0, "engines", ("power_engines",)),
    Kind("engines off", "engines", "y", 0, "event", 1.0, "engines", ("power_engines",)),
)
KIND = {k.name: k for k in KINDS}
EFFECTS = ("thrust", "boost", "gunfire", "hit", "countermeasure", "missile_launch",
           "missile_warning", "gear", "vtol", "touchdown", "buffet", "quantum", "stiffness",
           "engines")
# The kind an effect's continuous play is (its start and end lines bound it).
CONTINUOUS = {"thrust": "thrust", "boost": "boost", "gunfire": "gunfire", "buffet": "buffet",
              "quantum": "quantum spool", "stiffness": "stiffness"}
LINE_KEYS = ("rig", "fire_mode", "load", "q")

Snap = namedtuple("Snap", "t state get")
Play = namedtuple("Play", "kind t0 t1")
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
    the line beside it (`rig`, `fire_mode`, `load`, `q`); a stick line is (t, stick, torque)."""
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
    """(the effect log's lines in the trace's span as (t, effect, event, why, duration_ms) on the
    trace's clock, files not found, cut). A line is in the span by its mono_ns; with `start` its
    wall time must also lie within WALL_MARGIN_S of the trace's span (another boot)."""
    lines, missing, cut = [], [], False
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
            lines.append((t, obj["effect"], obj["event"], why, _num(obj.get("duration_ms"))))
    lines.sort(key=lambda x: x[0])
    return lines, missing, cut


def kind_of(effect, why):
    """The kind a start line plays, by its effect and its fixed `why` word (13.6); None when it is
    none of section 13.4's."""
    if effect in ("boost", "boost_kick"):
        return "boost kick" if effect == "boost_kick" or why == "boost kick" else "boost"
    if effect == "quantum":
        return "quantum exit" if why == "quantum exit" else "quantum spool"
    if effect == "engines":
        return "engines off" if why == "engines off" else "engines on"
    name = {"missile_launch": "missile launch", "missile_warning": "missile warning"}.get(
        effect, effect)
    return name if name in KIND else None


def plays_of(lines, t_end):
    """(plays, unknown effect names). A continuous effect's play runs from its first start line to
    its end line (or the trace's end); a one-shot's for its `duration_ms`. When an effect's end
    line closes a span whose only start was a one-shot of the same effect name (a kick logged
    under `boost` hides the bed's own start: the service logs one start per effect a tick), the
    bed is taken to have started with it."""
    plays, unknown, open_at = [], set(), {}     # effect -> (start, started by its own line)
    for t, effect, event, why, dur in lines:
        if event == "end":
            if effect in open_at:
                plays.append(Play(CONTINUOUS[effect], open_at.pop(effect)[0], t))
            continue
        kind = kind_of(effect, why)
        if kind is None:
            unknown.add(effect)
            continue
        if kind == CONTINUOUS.get(effect):
            if not open_at.get(effect, (None, False))[1]:
                open_at[effect] = (t, True)
            continue
        if effect in CONTINUOUS and effect not in open_at:
            open_at[effect] = (t, False)       # a bed only if an end line follows
        plays.append(Play(kind, t, t + (dur or 0.0) / 1000.0))
    for effect, (t, own) in open_at.items():
        if own:
            plays.append(Play(CONTINUOUS[effect], t, max(t, t_end)))
    plays.sort(key=lambda p: (p.t0, p.kind))
    return plays, unknown


# --- the signals (13.4) -----------------------------------------------------------------------
def _active_spans(snaps):
    """[(a, b)] where the state was `active`: a line's state holds until the next line."""
    spans = []
    for i, s in enumerate(snaps):
        if s.state != "active":
            continue
        b = snaps[i + 1].t if i + 1 < len(snaps) else s.t
        if spans and abs(spans[-1][1] - s.t) < 1e-9:
            spans[-1] = (spans[-1][0], b)
        else:
            spans.append((s.t, b))
    return spans


def _spells(snaps, live):
    """[(a, b)] where `live(snap)` and the state was `active`."""
    out = []
    for i, s in enumerate(snaps):
        if s.state != "active" or not live(s):
            continue
        b = snaps[i + 1].t if i + 1 < len(snaps) else s.t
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


def _gunfire(s):
    rig = _rig(s)
    held = rig.get("ab6_held") if rig else None
    return (isinstance(held, list) and 1 in held and s.get("fire_mode") == "guns"
            and s.get("master") == "SCM" and s.get("power_weapons") is True
            and s.get("weapons_ready") is True)


def _at_least(name, floor):
    def live(s):
        value = _num(s.get(name))
        return value is not None and value >= floor
    return live


SPELL_RULES = {
    "thrust": _at_least("load", THRUST_LOAD),
    "stiffness": _at_least("load", STIFF_LOAD),
    "boost": lambda s: s.get("boost_engaged") is True,
    "gunfire": _gunfire,
    "missile warning": lambda s: _lit(s.get("warn_misl")),
    "buffet": _at_least("q", BUFFET_Q),
}


def _jumps(snaps):
    """[(start, end, ended)] of section 13.4's quantum rule: live while `jump` is true, `gear`
    RETRACTED and `landed` false; `jump` not known for up to JUMP_GRACE_S inside does not end it.
    `ended` is the index of the snapshot that ended it (None at the trace's end)."""
    out, start, unknown_since = [], None, None
    for i, s in enumerate(snaps):
        frame = s.get("gear") == "RETRACTED" and s.get("landed") is False
        jump = s.get("jump")
        if frame and jump is True:
            unknown_since = None
            if start is None:
                start = s.t
            continue
        if start is not None and frame and jump is None:
            if unknown_since is None:
                unknown_since = s.t
            if s.t - unknown_since <= JUMP_GRACE_S:
                continue
        if start is not None:
            out.append((start, s.t, i))
        start, unknown_since = None, None
    if start is not None:
        out.append((start, snaps[-1].t, None))
    return out


def _clip(spans, a, b):
    out = []
    for x, y in spans:
        lo, hi = max(x, a), min(y, b)
        if lo < hi or (lo == hi and x <= a <= y):
            out.append((lo, hi))
    return out


def _touchdowns(snaps, rest_seed):
    """The times of section 13.4's touchdown, restated: the radar altitude reaching the class's
    rest height (within TD_TOL) after being over it by TD_ARM_M, sinking at TD_SINK or more over
    the last TD_HISTORY snapshots, gear DEPLOYED. A class's rest height is the lowest read after
    TD_LEARN_S landed, up to REST_MAX_M, starting from what the service has learned by now."""
    rest = {c: h for c, h in rest_seed.items()
            if isinstance(c, str) and CLASS_RE.fullmatch(c) and _num(h) is not None
            and 0 <= h <= REST_MAX_M}
    out, cls_seen, armed, since = [], object(), False, None
    sinks = deque(maxlen=TD_HISTORY)
    for s in snaps:
        cls, alt, landed = s.get("vehicle_class"), _num(s.get("radar_altitude_m")), s.get("landed")
        if cls != cls_seen:
            cls_seen, armed, since = cls, False, None
            sinks.clear()
        sinks.append(_num(s.get("vertical_speed_mps")))
        if landed is True:
            since = s.t if since is None else since
            if s.t - since >= TD_LEARN_S and isinstance(cls, str) and CLASS_RE.fullmatch(cls) \
                    and alt is not None and 0 <= alt <= REST_MAX_M \
                    and (cls not in rest or alt < rest[cls]):
                rest[cls] = alt
            armed = False
            continue
        since = None
        height = rest.get(cls) if isinstance(cls, str) else None
        if landed is not False or height is None or alt is None:
            armed = False
            continue
        if alt > height + TD_ARM_M:
            armed = True
            continue
        if not (armed and abs(alt - height) <= TD_TOL):
            continue
        armed = False
        worst = max((-v for v in sinks if v is not None), default=None)
        if s.get("gear") == "DEPLOYED" and worst is not None and worst >= TD_SINK:
            out.append(s)
    return out


def signals(snaps, rest_seed=None):
    """{kind: [(t, detail)]} for events and {kind: [(a, b)]} for spells, inside the gate. Events of
    the stream are not counted inside the settle window."""
    events = {k.name: [] for k in KINDS if k.shape == "event"}
    prev, settle_until, cm_last, settled = None, None, None, set()
    for s in snaps:
        appeared = s.get("in_vehicle") is True and (prev is None or prev.get("in_vehicle")
                                                    is not True)
        if appeared or s.get("entity_changed") is True:
            settle_until = s.t + SETTLE_S
        settling = settle_until is not None and s.t < settle_until
        active = s.state == "active"
        if active and not settling:
            settled.add(id(s))

        def fire(kind, detail, stream=True):
            if active and not (stream and settling):
                events[kind].append((s.t, detail))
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
            fire("missile launch", "js1 button 2 pressed", stream=False)
        prev = s
    for s in _touchdowns(snaps, rest_seed or {}):
        if id(s) in settled:
            events["touchdown"].append((s.t, "radar altitude at the rest height"))
    spells = {name: _spells(snaps, rule) for name, rule in SPELL_RULES.items()}
    spells["quantum spool"] = []
    active = _active_spans(snaps)
    for start, end, ended in _jumps(snaps):
        spells["quantum spool"] += _clip(active, start, min(end, start + SPOOL_S))
        if ended is not None and end - start >= EXIT_MIN_S and id(snaps[ended]) in settled:
            events["quantum exit"].append((end, "a jump of %.1f s ended" % (end - start)))
    return events, spells


# --- judging -------------------------------------------------------------------------------------
def _axes_meet(a, b):
    return bool(set(a) & set(b))


def _covered(spans, a, b):
    """True when the union of `spans` covers [a, b]."""
    pos = a
    for x, y in sorted(spans):
        if x > pos + 1e-9:
            break
        pos = max(pos, y)
    return pos >= b - 1e-9


def judge(kind, events, spells, plays):
    """(signals, missing, false, excused) of one kind; the last three are lists of Finding."""
    mine = [p for p in plays if p.kind == kind.name]
    missing, false, excused = [], [], []
    if kind.shape == "event":
        sigs = events[kind.name]
        group = [p for p in plays if KIND[p.kind].group == kind.group] if kind.group else mine
        unused = list(mine)                # one play answers one signal, the nearest first
        for t, detail in sorted(sigs):
            near = [p for p in unused if abs(p.t0 - t) <= TOL_S]
            if near:
                unused.remove(min(near, key=lambda p: abs(p.t0 - t)))
                continue
            if kind.gap and any(t - kind.gap <= p.t0 < t for p in group):
                excused.append(Finding(t, "gap", kind.name, detail))
            elif any(p.kind != kind.name and KIND[p.kind].rank == 0
                     and _axes_meet(KIND[p.kind].axis, kind.axis)
                     and p.t0 <= t <= p.t1 + TOL_S for p in plays):
                excused.append(Finding(t, "no room", kind.name, detail))
            else:
                missing.append(Finding(t, "missing", kind.name, detail))
        for p in unused:
            false.append(Finding(p.t0, "false", kind.name,
                                 "no signal of its own within %d ms" % round(TOL_S * 1000)))
        return len(sigs), missing, false, excused
    sigs = spells[kind.name]
    for a, b in sigs:
        if any(p.t0 <= b + TOL_S and p.t1 >= a - TOL_S for p in mine):
            continue
        higher = [(p.t0, p.t1) for p in plays if KIND[p.kind].rank < kind.rank < 3
                  and _axes_meet(KIND[p.kind].axis, kind.axis)]
        detail = "live %.2f s, nothing played" % (b - a)
        lo, hi = a + TOL_S, b - TOL_S          # a play starts up to a tick after its signal
        if lo > hi:
            lo = hi = (a + b) / 2.0
        if higher and _covered(higher, lo, hi):
            excused.append(Finding(a, "no room", kind.name, detail))
        else:
            missing.append(Finding(a, "missing", kind.name, detail))
    for p in mine:
        if not any(a <= p.t1 + TOL_S and b >= p.t0 - TOL_S for a, b in sigs):
            false.append(Finding(p.t0, "false", kind.name,
                                 "played %.2f s, its signal not live" % (p.t1 - p.t0)))
    return len(sigs), missing, false, excused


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


# --- the command --------------------------------------------------------------------------------
def _settings_off(data_dir):
    """The effects switched off (or at strength 0) in DIR/settings.json now."""
    try:
        with open(Path(data_dir) / "settings.json", "r", encoding="utf-8") as fh:
            obj = json.loads(fh.read(64 * 1024))
    except (OSError, ValueError, UnicodeDecodeError):
        return set()
    table = obj.get("effects") if isinstance(obj, dict) else None
    off = set()
    for name, entry in (table.items() if isinstance(table, dict) else ()):
        if isinstance(entry, dict) and (entry.get("on") is False or entry.get("strength") == 0):
            off.add(name)
    return off


def _learned(data_dir):
    try:
        with open(Path(data_dir) / "learned.json", "r", encoding="utf-8") as fh:
            obj = json.loads(fh.read(64 * 1024))
    except (OSError, ValueError, UnicodeDecodeError):
        return {}
    rest = obj.get("rest_alt") if isinstance(obj, dict) else None
    return dict(rest) if isinstance(rest, dict) else {}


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
        lines, not_found, log_cut = read_log(paths, t_first, t_last, start)
    except Unreadable as e:
        out("scffb: cannot read: %s" % e)
        return EXIT_UNREADABLE
    plays, unknown = plays_of(lines, t_last)
    off = _settings_off(data_dir)
    events, spells = signals(snaps, _learned(data_dir))
    active = sum(b - a for a, b in _active_spans(snaps))

    not_judged, results = {}, {}
    for kind in KINDS:
        lacking = [n for n in kind.needs if n not in keys]
        if lacking:
            not_judged[kind.name] = "the trace has no %s" % ", ".join(lacking)
        elif kind.effect in off:
            not_judged[kind.name] = "off in settings.json now"
        else:
            results[kind.name] = judge(kind, events, spells, plays)

    out("flight: %s: %d snapshots over %.1f s, %.1f s active, %d stick lines"
        % (Path(trace).name, len(snaps), t_last - t_first, active, len(sticks)))
    out("effect log: %d plays in the trace's span, from %s; matched by mono_ns within %d ms"
        % (len(plays), ", ".join(p.name for p in paths if p.name not in not_found) or "no file",
           round(TOL_S * 1000)))
    head = "%-16s %6s %8s %8s %6s %8s  %-20s %s" % (
        "effect", "plays", "signals", "missing", "false", "excused",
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
                 for i in range(4)]
            for k in judged:
                findings += results[k.name][1] + results[k.name][2]
            row = "%-16s %6d %8d %8d %6d %8d  %-20s %s" % (
                effect, len(mine), n[0], n[1], n[2], n[3], stick, _fmt(_median(before)))
        else:
            row = "%-16s %6d %8s %8s %6s %8s  %-20s %s" % (
                effect, len(mine), "-", "-", "-", "-", stick, _fmt(_median(before)))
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
    excused = [f for name in results for f in results[name][3]]
    if excused:
        out("Excused (section 13.5's gap and room): %s."
            % ", ".join("%s %s at +%.3f s" % (f.kind, f.what, f.t - t_first)
                        for f in sorted(excused)))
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
