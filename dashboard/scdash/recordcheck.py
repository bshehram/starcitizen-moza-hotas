"""The checks a recording can settle (stage R4 of T220's design, DESIGN §7 and §8): `BINDINGS`, a
control against the reading its action should change, and `CHECKS`, the retired flight checklist's
54 items, each with its verdict, its evidence and, where only the user or a capture can say more, the
one-line question to ask.

**Verdicts** (DESIGN §7.1): `agreed` (the game's own data, a reading or the log, shows what the control
should do or what the dashboard showed, every precondition met), `differed` (it shows otherwise, every
precondition met), `consistent` (the page followed its own inputs: items 5, 8, 12 and that kind of
part), `noted` (an observation item came up: items 7 and U2; nothing is judged), `seen` (it came up,
and only a capture or the user can say more, or a precondition failed: the reason is named), `not yet`
(it has not come up, or nothing in it could be judged). Item 21(a) says `taken` or `not taken`. The
principle (T262): no `agreed`, `differed` or flown that the recording does not support.

**A control against its reading** (DESIGN §7.2, `evaluate`). Every rule needs: the press made with the
game in front (`fg` "game"); the pilot's seat (`crew_role` PILOT, `in_vehicle` true) by the readings
before the press and at the window's end; the readings fresh, judged by the recorded page (`stale`
false and the band drawn) at the press and through the window, never by the spacing of `tel` lines
(a `tel` line is written only on a change, so a parked ship's are minutes apart); no other control of
the table pressed from WINDOW_MS before the press to the window's end (T262 round 3); nothing the game
is known to refuse (the rule's `extra`); no change of the power plants, no master flip and no press of
power off, Flight Ready or the NAV key from SLOW_MS before the press to the window's end unless that
reading is the rule's own (`guard`, `SLOW`, T262 R10 and round 3); no `mute` span of a listed
control there (`muted`); and for a set or toggle rule the reading in its before-state just before the
press. A press of the same control again inside one window is judged by T262 R5 (`prv`, `nxt`). Then
`agreed` needs the change within WINDOW_MS and the before-state held for the whole second before the
press; `differed` needs no change through the window and what a no-change verdict needs (`no_change`:
the reading, the page and the recording watched to WATCH_MS, `watch_why`, and the rule's `nochange`).
Anything else is `seen`, with the failed precondition. A rule marked unconfirmed (Flight Ready alone
since T1083: `confirmed` False, [verify]) gives `seen` once its preconditions hold, naming what it
would have given, until the lead clears the mark after a recording has shown the change. An `agreed`
is what may mark a binding flown, through the roll-up of §7.3 (`rollup`).

Durations and windows are on the recording's own clock (`m`), so a step of the PC's clock changes no
verdict.
"""
import re

from . import readouts, refdata, rules, telemetry_sdk
from .alerts import MAX_ALERTS
from .recordread import CAPTURE_PRESSES_S, LAW_KINDS, VALIDATOR_COUNTS, _txt, changes, fmt_clock, fmt_day, value_at
from .state import ACCEPT_BURST_S

DAY_RE = re.compile(r"\d{4}-\d{2}-\d{2} ")   # an evidence line that opens with its own local date (T278, F)

WINDOW_MS = 3000                    # one second of sampling plus the stream's delay [inferred]
DROP_SLACK_MS = 2000                # a `drop` line comes at the writer's next flush (a 1 s beat), after
                                    # the lines it counts: one this long after a window may count its lines [inferred]
# A verdict that rests on nothing changing needs the readings watched past the window (T262 §1): a
# silence of the stream turns the page stale only after telemetry_sdk.STALE_S, plus a turn of the loop.
FRESH_GUARD_MS = int((telemetry_sdk.STALE_S + 2.0) * 1000)
WATCH_MS = WINDOW_MS + FRESH_GUARD_MS
COVER_MS = CAPTURE_PRESSES_S * 1000  # a capture named from the moment to 10 s after it covers it (DESIGN §7);
                                    # its name is to the second, so one named before the moment does not
QUIET_MS = 1000                     # the before-state held, and no other control, from 1 s before
FOLLOW_MS = 2000                    # the page follows its inputs within 2 s (items 8, 12, 25)
DEV = {"js1": "AB6", "js2": "MTQ"}
KNOB = {17: "GUN", 18: "MSL", 19: "SCN", 20: "MINE", 21: "SALV"}
WPN_HAT = (52, 53, 54, 55, 56)
DRAWN = ("DEPLOYING", "DEPLOYED", "RETRACTING", "RETRACTED")
TOGGLE = (False, True)
MASTER = ("SCM", "NAV")


def _b(control, name, kind, alts, extra=(), confirmed=True, items=(), differed_ok=True, nochange=()):
    js, btn = control.split("_button")
    return {"control": control, "d": DEV[js], "b": int(btn), "name": name, "kind": kind,
            "alts": tuple(alts), "extra": tuple(extra), "confirmed": confirmed, "items": tuple(items),
            "differed_ok": differed_ok, "nochange": tuple(nochange)}


# kind: set (a reading from one state to another), toggle (it flips), hold (true while held), count
# (it drops), none (it must not move). alts: (reading, before-values, after-values) tried in turn.
# extra: preconditions of every verdict (`_extra`); nochange: those of a no-change verdict alone (NC4).
BINDINGS = (
    _b("js2_button27", "lights on (toggle B up)", "set", [("lights_on", (False,), (True,))]),
    _b("js2_button28", "lights off (toggle B down)", "set", [("lights_on", (True,), (False,))]),
    _b("js2_button29", "gear up (gear lever up)", "set", [("gear", ("DEPLOYED",), ("RETRACTING", "RETRACTED"))],
       extra=("not_landed",)),
    _b("js2_button30", "gear down (gear lever down)", "set", [("gear", ("RETRACTED",), ("DEPLOYING", "DEPLOYED"))]),
    # T262 R1: `vtol` reads DEPLOYED on an unpowered ship and goes RETRACTING, RETRACTED at power-on
    # [seen 2026-11-27, the Golem]: both rules need the ship powered; VTOL on's `differed` needs the
    # class seen going out before (NC4), VTOL off a DEPLOYED the recording saw being entered.
    _b("js2_button50", "VTOL on (switch forward)", "set", [("vtol", ("RETRACTED",), ("DEPLOYING", "DEPLOYED"))],
       extra=("powered",), nochange=("vtol_class",)),
    _b("js2_button49", "VTOL off (switch at rest)", "set", [("vtol", ("DEPLOYED", "DEPLOYING"), ("RETRACTING", "RETRACTED"))],
       extra=("powered", "vtol_out_seen")),
    # Toggle A by the doors alone: the stream's lock state stood still through a throw each way on 2026-12-19 (4:58:55 and
    # 4:59:02 PM, the M80), and in every other recording on 5.0 [seen]; the page does not show it either (views._sx_doors).
    _b("js2_button25", "doors open (toggle A up)", "set",
       [("doors_open", ("CLOSED",), ("OPENED",))], items=("32",)),
    _b("js2_button26", "doors shut (toggle A down)", "set",
       [("doors_open", ("OPENED",), ("CLOSED",))], items=("32",)),
    _b("js2_button23", "power off (rocker left)", "set", [("power_powerplants", (True,), (False,))]),
    _b("js2_button24", "Flight Ready (rocker right)", "toggle", [("power_engines", TOGGLE, TOGGLE)], confirmed=False),
    # T1083: the limiter's and G-safe's switches are their `.enabled` readings (`_available`): each of three presses of
    # each, inside a quantum jump on 2026-12-19, moved its own within a second, off, on and off [seen], and neither has
    # moved in a boost or a jump by itself. The `.active` readings are whether the assist is acting now (T262 X1 and X2):
    # `speed_limiter` stayed on through those presses to the jump's end, `g_safe` was off already. A recording from before
    # 2026-12-19 has no `_available` reading, and none holds a press of either [seen]: such a press would be `seen`.
    _b("js2_button13", "speed limiter (upper encoder press)", "toggle", [("speed_limiter_available", TOGGLE, TOGGLE)],
       extra=("engines_on",)),
    _b("js2_button16", "G-safe (lower encoder press)", "toggle", [("g_safe_available", TOGGLE, TOGGLE)], extra=("engines_on",)),
    # T262 R4: true while held; whether the game engages boost with no thrust asked is not known (M3)
    _b("js2_button65", "boost (Left Module button)", "hold", [("boost_engaged", (False,), (True,))],
       extra=("held_2s", "reserves", "engines_on"), differed_ok=False),
    # LAMP on A4 is the game's own `tap` again since 2026-12-19 (root reference/ISSUES.md item 42): a press held past 0.25 s
    # does nothing by design, so such a press is never a `differed`.
    _b("js2_button4", "LAMP (keypad A4)", "toggle", [("light_amplification", TOGGLE, TOGGLE)], nochange=("short_tap",)),
    _b("js1_button53", "weapons power (right wing 1)", "toggle", [("power_weapons", TOGGLE, TOGGLE)], extra=("scm",),
       items=("29",)),
    _b("js1_button54", "thrusters power (right wing 2)", "toggle", [("power_engines", TOGGLE, TOGGLE)], items=("29",)),
    _b("js1_button55", "shields power (right wing 3)", "toggle", [("power_shield_generators", TOGGLE, TOGGLE)],
       extra=("scm",), items=("29",)),
    _b("js1_button7", "decoy (left hat up)", "count", [("decoys", None, None)], extra=("decoys_left",)),
    _b("js1_button9", "noise (left hat down)", "count", [("noise", None, None)], extra=("noise_left",)),
    _b("js2_button5", "NAV key (keypad NAV)", "toggle", [("master", MASTER, MASTER)], extra=("engines_on",)),
    _b("js1_button12", "right hat up (the cleared stock gear toggle)", "none", [("gear", ("DEPLOYED",), ())]),
)
LISTED = {(r["d"], r["b"]) for r in BINDINGS}
# T262 R10: Flight Ready, power off and the NAV key move several readings over several seconds (item
# 10: the shields go off in NAV), so a change of the power plants or a master flip near a press makes
# every rule `seen`, but for the rule whose own reading it is.
OWN = {"js2_button23": "power_powerplants", "js2_button24": "power_powerplants", "js2_button5": "master"}
GUARD_WHY = "the power plants or the master mode changed inside the window: the reading may have followed that"
# T262 round 3 (P1): how far back the guard, and a press of one of those three controls, reach. A
# power-up keeps moving readings for seconds (T272: Flight Ready 1.5 s before thrusters power, shields
# 5 s after it, both read `agreed` with a 1 s look-back). How long they really keep moving readings is
# [verify] (M6: read it from recordings, then raise this alone).
SLOW_MS = WATCH_MS
SLOW = {(r["d"], r["b"]): OWN[r["control"]] for r in BINDINGS if r["control"] in OWN}
SLOW_WHY = "Flight Ready, power off or the NAV key was pressed %.1f s before: readings may still be moving"
# T262 R7: a skip (two knob positions with no detent between, the knob watched) has two causes, the
# reader missing a press and the device sending no detent on a fast turn [inferred]: `seen` until a
# recording shows a fast turn (two detents inside 100 ms) with every detent, then the lead sets it True.
KNOB_SKIP_CONFIRMED = False
FLIP_NONE_MS = 3000                 # a spell of no master word shorter than this is part of a flip (T262 R6)
VTOL_IN = ("RETRACTED", "RETRACTING")
VTOL_OUT = ("DEPLOYING", "DEPLOYED")


# ---------------------------------------------------------------------------- one recording's context

class Context:
    """One recording with what the checks read: its log entries placed on its clock, its captures,
    the master word's series and every listed press's evaluation."""

    def __init__(self, rec, log=None, preflight_ok=None, caps=None, tz=None, vtol_before=()):
        self.rec, self.tz = rec, tz
        self.log = [dict(e, m=m) for e, m in zip(log or [], rec.place([e["t"] for e in log or []]))]
        self.caps = [dict(c, m=rec.to_m(c["t"])) for c in caps or [] if rec.covers(c["t"])]
        self.preflight_ok = preflight_ok
        self.validator = None                 # item 28's validator result, set by run_checks
        self.again = None                     # check K9's namings (recordread._context), or None
        self.vtol_before = set(vtol_before)
        self.master = master_series(rec)
        self.results = [evaluate(self, r, p) for r in BINDINGS for p in rec.presses if (p["d"], p["b"]) == (r["d"], r["b"])]
        self.not_ours = [x for r in BINDINGS for x in not_ours(self, r)]     # plan T1009 B2 (`not_ours`)
        self.taken = [evaluate(self, r, p, fg=("dash", "other")) for r in BINDINGS for p in rec.presses
                      if (p["d"], p["b"]) == (r["d"], r["b"]) and p["fg"] in ("dash", "other")]

    @property
    def day(self):
        """The local date of the recording's start (T278, fault F): the date the evidence lines carry."""
        return fmt_day(self.rec.start_ms, self.tz) if self.rec.start_ms is not None else "????-??-??"

    def at(self, m):
        """A moment as local time; with its local date in front when that is not the start's (T278, F)."""
        wall = self.rec.wall(m)
        d = fmt_day(wall, self.tz)
        return fmt_clock(wall, self.tz) if d == self.day else "%s %s" % (d, fmt_clock(wall, self.tz))

    def series(self, name):
        return self.master if name == "master" else self.rec.tel.get(name)

    def reading(self, name, m):
        return value_at(self.series(name), m)

    def page(self, name, m):
        return value_at(self.rec.page.get(name), m)

    def presses(self, d, b):
        return [p for p in self.rec.presses if p["d"] == d and p["b"] in (b if isinstance(b, (tuple, list, range)) else (b,))]


def master_series(rec):
    """The master word by the readings (readouts' rule) at each change of what it reads."""
    names = ("master_mode",) + readouts.MASTER_RULE
    ms = sorted({m for n in names for m, _ in rec.tel.get(n, ())})
    out, last = [], object()
    for m in ms:
        word = readouts._master({n: value_at(rec.tel.get(n), m) for n in names if n in rec.tel and value_at(rec.tel.get(n), m) is not None})
        if word != last:
            out.append((m, word))
            last = word
    return out


def _vtol_moves(rec, before_m=None):
    """[(m, class, powered)]: each move of the `vtol` reading (before `before_m`) from RETRACTED or
    RETRACTING to DEPLOYING or DEPLOYED, from one recorded value to the next in one vehicle class.
    `powered`: `power_powerplants` and `power_engines` both true at the old value's last moment and at
    the new value. The power-on move (DEPLOYED, RETRACTING, RETRACTED) is incoming and proves nothing
    (T262 R1); an unpowered RETRACTED to DEPLOYED is the unpowered default coming back (round 3, S2)."""
    out, prev, prev_cls = [], None, None
    flags = ("power_powerplants", "power_engines")
    for m, v in rec.tel.get("vtol", ()):
        if before_m is not None and m >= before_m:
            break
        cls = value_at(rec.tel.get("vehicle_class"), m)
        if prev in VTOL_IN and v in VTOL_OUT and cls == prev_cls and isinstance(cls, str):
            out.append((m, cls, all(value_at(rec.tel.get(f), w) is True for f in flags for w in (m - 1, m))))
        prev, prev_cls = v, cls
    return out


def _outgoing(rec, before_m=None):
    """[(m, class)]: each outgoing move of the `vtol` reading (before `before_m`): a move of
    `_vtol_moves` with the ship powered at both values (T262 round 3, S2)."""
    return [(m, cls) for m, cls, powered in _vtol_moves(rec, before_m) if powered]


def vtol_went_out(rec, before_m=None):
    """The classes whose `vtol` reading made an outgoing move in this recording (before `before_m`):
    the classes that have shown VTOL (DESIGN §7.2's VTOL rules)."""
    return {cls for _, cls in _outgoing(rec, before_m)}


def stays(rec):
    """[(m0, m1, class, opened)]: each unbroken spell of `in_vehicle` true in one `vehicle_class`
    (m1 the moment it ended, or the recording's last line). `opened` is True for a spell already
    running at the recording's first reading: it did not begin inside the recording, so it is not a
    stay the page's own VTOL rule saw begin (T262 round 2)."""
    ms = sorted({m for n in ("in_vehicle", "vehicle_class") for m, _ in rec.tel.get(n, ())})
    out, cur, first = [], None, True
    for m in ms:
        inside, cls = value_at(rec.tel.get("in_vehicle"), m), value_at(rec.tel.get("vehicle_class"), m)
        key = cls if inside is True and isinstance(cls, str) else None
        if cur is not None and key != cur[2]:
            out.append((cur[0], m, cur[2], cur[3]))
            cur = None
        if key is not None and cur is None:
            cur = (m, None, key, first)
        first = False
    if cur is not None:
        out.append((cur[0], rec.last_m, cur[2], cur[3]))
    return out


# ---------------------------------------------------------------------------- a control against its reading

def _vtol_out_seen(ctx, m):
    """VTOL off's precondition (T262 R1): the run of DEPLOYING or DEPLOYED values that ends at the press
    began from RETRACTED or RETRACTING, and since then the pilot stayed in one vehicle class with both
    power flags true. None, or the why. A value at the press outside the run is left to the before-state
    test."""
    series = ctx.series("vtol") or []
    i = next((k for k in range(len(series) - 1, -1, -1) if series[k][0] <= m - 1), None)
    if i is None or series[i][1] not in VTOL_OUT:
        return None
    while i > 0 and series[i - 1][1] in VTOL_OUT:
        i -= 1
    start = series[i][0]
    held = {"in_vehicle": True, "power_powerplants": True, "power_engines": True}
    ok = i > 0 and series[i - 1][1] in VTOL_IN and \
        all(ctx.reading(n, start) is v and not changes(ctx.series(n), start, m - 1) for n, v in held.items()) and \
        not changes(ctx.series("vehicle_class"), start, m - 1)
    return None if ok else "VTOL reads DEPLOYED without having been seen going out: the unpowered or default reading"


def _extra(ctx, rule, p, name):
    m = p["m"]
    if name == "not_landed":
        return None if ctx.reading("landed", m - 1) is not True else "the game refuses it: gear up while landed"
    if name == "short_tap":                   # ISSUES item 42: the stock tap fires on a release inside 0.25 s
        if p["hold"] is not None and p["hold"] < ALT_TAP_MS:
            return None
        return "the press was held too long for a tap (0.25 s), or its release was not recorded"
    if name == "vtol_class":                  # NC4 of VTOL on: the class has gone out before (T262 R1)
        cls = ctx.reading("vehicle_class", m - 1)
        if cls in ctx.vtol_before or cls in vtol_went_out(ctx.rec, m - QUIET_MS):
            return None
        return "no run has shown this class's VTOL going out (%s)" % (cls or "class not known")
    if name == "powered":
        end = m + WINDOW_MS
        flags = ("power_powerplants", "power_engines")
        if all(ctx.reading(f, w) is True for f in flags for w in (m - 1, end)) and \
                not any(changes(ctx.series(f), m - QUIET_MS, end) for f in flags):
            return None
        return "the ship is not powered (the VTOL reading is DEPLOYED on an unpowered ship)"
    if name == "vtol_out_seen":
        return _vtol_out_seen(ctx, m)
    if name == "engines_on":
        return None if ctx.reading("power_engines", m - 1) is True else "the engines are not powered"
    if name == "scm":                         # at the press and at the window's end (T262 R10)
        if ctx.reading("master", m - 1) == "SCM" and ctx.reading("master", m + WINDOW_MS) == "SCM":
            return None
        return "the master mode is not SCM by the readings"
    if name == "held_2s":
        return None if (p["hold"] or 0) >= 2000 else "held under 2 s"
    if name == "reserves":
        v = ctx.reading("boost_reserves_frac", m - 1)
        return None if isinstance(v, (int, float)) and v > 0.1 else "boost reserves at 0.1 or under"
    if name in ("decoys_left", "noise_left"):
        v = ctx.reading(name[:-5], m - 1)
        return None if isinstance(v, int) and v > 0 else "the game refuses it: %s at 0" % name[:-5]
    return None


def _is_after(rule, alt, before, v):
    kind = rule["kind"]
    if kind == "toggle":
        return v in alt[1] and v != before and type(v) is type(before)
    if kind == "count":
        return isinstance(v, int) and v < before
    return v in alt[2]


def unseen(ctx, lo, hi):
    """Why the recording did not observe [lo, hi] whole, or None: it ends inside it (cleanly, cut short
    or with a torn last line: the last line read is before `hi`), or lines were dropped there (a `drop`
    line from `lo` to DROP_SLACK_MS after `hi`: the line is written at the writer's next flush, after
    the lines it counts)."""
    rec = ctx.rec
    if rec.last_m < hi:
        return "the recording %s inside the window (its last line at %s)" % (
            "ends" if rec.end is not None else ("is still open, not yet past it," if rec.open else "is cut short"),
            ctx.at(rec.last_m))
    drops = [x for x in rec.drops if lo <= x["m"] <= hi + DROP_SLACK_MS]
    if drops:
        return "lines were dropped in the window (%s at %s)" % (drops[0].get("why") or "drop", ctx.at(drops[0]["m"]))
    return None


def preconditions(ctx, m, end, fg, fgs=("game",)):
    """The preconditions every rule shares (DESIGN §7.2) for a press at `m` judged through `end`: the
    game in front, the pilot's seat before and at the end, the page fresh (not stale, the band drawn)
    at `m` and through the window, and the window observed whole (`unseen`). The failed ones' words."""
    rec, fails = ctx.rec, []
    if fg not in fgs:
        fails.append("another window in front (%s)" % fg)
    for when in (m - 1, end):
        role, inside = ctx.reading("crew_role", when), ctx.reading("in_vehicle", when)
        if role != "PILOT" or inside is not True:
            fails.append("not the pilot (crew_role %s, in_vehicle %s)" % (role, inside))
            break
    stale_s, band_s = rec.page.get("stale"), rec.page.get("band")
    if not stale_s and not band_s:
        fails.append("no page lines: the readings' freshness is not known")
    elif ctx.page("stale", m) is not False or not ctx.page("band", m):
        fails.append("the page was stale or the band not drawn at the press")
    elif any(v is not False for _, v in changes(stale_s, m, end)) or any(not v for _, v in changes(band_s, m, end)):
        fails.append("the page went stale or lost the band inside the window")
    why = unseen(ctx, m, end)
    if why:
        fails.append(why)
    return fails


def watch_why(ctx, m0, m1):
    """What a verdict resting on a reading not changing needs (T262 R9): the page fresh (not stale, the
    band drawn) and the recording unbroken from `m0` to FRESH_GUARD_MS after `m1` (a silence of the
    stream shows on the page only after telemetry_sdk.STALE_S and a turn of the loop). None, or the why."""
    hi = m1 + FRESH_GUARD_MS
    stale_s, band_s = ctx.rec.page.get("stale"), ctx.rec.page.get("band")
    if not stale_s and not band_s:
        return "no page lines: the readings' freshness is not known"
    if ctx.page("stale", m0) is not False or not ctx.page("band", m0):
        return "the page was stale or the band not drawn at the start (%s)" % ctx.at(m0)
    bad = [c for c, v in changes(stale_s, m0, hi) if v is not False] + [c for c, v in changes(band_s, m0, hi) if not v]
    if bad:
        return "the page went stale or lost the band %s: the readings may have stopped" % (
            "inside the window" if min(bad) <= m1 else "within %d s after the window" % (FRESH_GUARD_MS // 1000))
    why = unseen(ctx, m0, hi)
    return why.replace("inside the window", "inside the watch (%d s past the window)" % (FRESH_GUARD_MS // 1000)) if why else None


def guard(ctx, rule, m, end):
    """T262 R10: GUARD_WHY when the power plants changed, or the master word went from SCM to NAV or
    back, from SLOW_MS before the press to `end` (round 3: it was QUIET_MS), unless that reading is
    the rule's own; else None. The recording's first value of the power plants counts as a change: a
    power-up just before the recording began is not seen either."""
    own, lo = OWN.get(rule["control"]), m - SLOW_MS
    if own != "power_powerplants" and changes(ctx.series("power_powerplants"), lo, end):
        return GUARD_WHY
    if own != "master":
        words = {ctx.reading("master", lo)} | {v for _, v in changes(ctx.master, lo, end)}
        if all(w in words for w in MASTER):
            return GUARD_WHY
    return None


def muted(ctx, m, end):
    """T262 round 2: a `mute` span of a listed control overlapping [m - QUIET_MS, end] leaves "no other
    control" unknown. None, or the why."""
    hit = next((u for u in ctx.rec.mutes if (u["d"], u["b"]) in LISTED and u["m"] <= end
                and (u["end"] is None or u["end"] >= m - QUIET_MS)), None)
    return None if hit is None else "a listed control was muted: whether another was pressed is not known (%s %s at %s)" % (
        hit["d"], hit["b"], ctx.at(hit["m"]))


def _after_change(ctx, rule, q, hi):
    """When the change press `q` asked for (into its after-state) was recorded, up to `hi`; None when it
    was not (or its reading was not in a before-state, or moved elsewhere first)."""
    for alt in rule["alts"]:
        before = ctx.reading(alt[0], q["m"] - 1)
        if not (isinstance(before, int) if rule["kind"] == "count" else before in alt[1]):
            continue
        for cm, v in changes(ctx.series(alt[0]), q["m"] - 1, hi):
            if v == before:
                continue
            if rule["kind"] == "none" or _is_after(rule, alt, before, v):
                return cm
            break
    return None


def evaluate(ctx, rule, p, fg=("game",)):
    """One press of a rule's control: {"control", "name", "m", "time", "verdict", "why", "evidence",
    "before"} (`before`: the reading's value before the press, for a toggle's both ways)."""
    rec, m, end = ctx.rec, p["m"], p["m"] + WINDOW_MS
    out = {"control": rule["control"], "name": rule["name"], "m": m, "time": ctx.at(m), "verdict": "seen", "why": None,
           "before": None}
    fails = preconditions(ctx, m, end, p["fg"], fg)
    for why in [guard(ctx, rule, m, end)] + [_extra(ctx, rule, p, name) for name in rule["extra"]]:
        if why:
            fails.append(why)
    # T262 R5: the same control pressed again inside one window. `prv` is the last earlier press of it
    # within WINDOW_MS, `nxt` the first later one; rules 2 and 3 are applied below.
    same = [q for q in rec.presses if (q["d"], q["b"]) == (p["d"], p["b"])]
    i = next(k for k, q in enumerate(same) if q is p)
    prv = same[i - 1] if i > 0 and same[i - 1]["m"] >= m - WINDOW_MS else None
    nxt = same[i + 1] if i + 1 < len(same) and same[i + 1]["m"] <= m + WINDOW_MS else None
    # T262 round 3 (P1): an earlier control's own window is still open WINDOW_MS after it
    others = [q for q in rec.presses if (q["d"], q["b"]) in LISTED and (q["d"], q["b"]) != (p["d"], p["b"])
              and m - WINDOW_MS <= q["m"] <= end]
    if others:
        fails.append("another listed control in the window (%s %s at %s)" % (others[0]["d"], others[0]["b"], ctx.at(others[0]["m"])))
    # ... and Flight Ready, power off and the NAV key move readings for longer: a press of one SLOW_MS
    # before makes every other rule `seen`, but the rules of its own reading (as in R10's guard)
    own = OWN.get(rule["control"])
    slow = [q for q in rec.presses if SLOW.get((q["d"], q["b"]), own) != own and m - SLOW_MS <= q["m"] < m]
    if slow:
        fails.append(SLOW_WHY % ((m - slow[-1]["m"]) / 1000))
    if prv is not None and _after_change(ctx, rule, prv, m - QUIET_MS) is None:                   # R5 rule 1
        fails.append("the same control was pressed %d ms before and its change had not shown" % (m - prv["m"]))
    why = muted(ctx, m, end)
    if why:
        fails.append(why)
    live = []
    for alt in rule["alts"]:
        before = ctx.reading(alt[0], m - 1)
        if rule["kind"] == "count":
            if isinstance(before, int):
                live.append((alt, before))
        elif before in alt[1]:
            live.append((alt, before))
    if not live:
        now = ", ".join("%s %s" % (a[0], ctx.reading(a[0], m - 1)) for a in rule["alts"])
        fails.append("the reading already in its after-state or not known (%s)" % now)
    outcome, moved, quiet, hit = None, None, True, None
    for alt, before in live:
        series = ctx.series(alt[0])
        if changes(series, m - QUIET_MS, m - 1):
            quiet = False
        for cm, v in changes(series, m - 1, end):
            if v == before:
                continue
            if rule["kind"] == "none":
                outcome = "differed"
            elif _is_after(rule, alt, before, v):
                outcome = outcome or "agreed"
            else:
                moved = moved or "%s moved to %s" % (alt[0], _txt(v))
            out["evidence"] = ["%s %s: %s from %s to %s at %s" % (ctx.at(m), rule["control"], alt[0], _txt(before),
                                                                 _txt(v), ctx.at(cm))]
            out["before"], hit = before, cm
            break
    if nxt is not None and hit is not None and hit >= nxt["m"]:        # R5 rule 2
        fails.append("pressed again before the change showed: which press made it is not known")
    if live and outcome is None and moved is None:
        outcome = "agreed" if rule["kind"] == "none" else "differed"
        out["before"] = live[0][1]
        out.setdefault("evidence", ["%s %s: %s stayed %s through %d s" % (ctx.at(m), rule["control"], live[0][0][0],
                                                                         _txt(live[0][1]), WINDOW_MS // 1000)])
        if nxt is not None and rule["kind"] == "toggle":                 # R5 rule 3 (set, count: differed as usual)
            fails.append("pressed twice inside one window: two flips can pass between two samples")
        fails += no_change(ctx, rule, p, live)
    if outcome == "agreed" and rule["kind"] == "hold" and live:
        late = [cm for cm, v in changes(ctx.series(live[0][0][0]), m - 1, end) if v in live[0][0][2]]
        if p["hold"] is None:
            fails.append("the press has no recorded release")
        elif late and late[0] > m + p["hold"]:
            fails.append("boost engaged only after the release")
    if outcome == "agreed" and not quiet:
        fails.append("the reading changed within 1 s before the press")
    if moved and not fails:
        fails.append(moved)
    if fails:
        out["why"] = fails[0]
    elif not rule["confirmed"]:
        out["why"] = "the rule is unconfirmed [verify]: it would give %s" % outcome
    else:
        out["verdict"] = outcome
    if fg != ("game",) and out["verdict"] in ("agreed", "differed"):
        out["verdict"] = "taken" if out["verdict"] == "agreed" else "not taken"
    out.setdefault("evidence", [])
    return out


def no_change(ctx, rule, p, live):
    """What a no-change verdict (`differed`, `not taken`, `agreed` for kind `none`) needs besides the
    rest (T262 §1, NC1 to NC4): the reading unchanged, the page fresh and the recording unbroken to
    WATCH_MS after the press, and the rule's own no-change allowed. The failed ones' words."""
    m, watch, fails = p["m"], p["m"] + WATCH_MS, []
    for alt, before in live:
        late = [cm for cm, v in changes(ctx.series(alt[0]), m + WINDOW_MS, watch) if v != before]
        if late:
            fails.append("the reading changed late (+%.1f s after the press)" % ((late[0] - m) / 1000))
            break
    for why in [watch_why(ctx, m, m + WINDOW_MS)] + [_extra(ctx, rule, p, name) for name in rule["nochange"]]:
        if why:
            fails.append(why)
    if not rule["differed_ok"]:
        fails.append("the rule's no-change is unconfirmed [verify]: it would give differed")
    return fails


# ---------------------------------------------------------------------------- the checks' helpers

NOT_OURS = "not ours"


def not_ours(ctx, rule):
    """Plan T1009 stage B2 (5.5; T1000 section 9): the changes of a rule's readings that a press of its
    control would make (`_is_after`, from one of the rule's before-states), with no rig press of any
    control from WINDOW_MS before the change to it: made by something the rig did not touch (a Stream
    Deck key, the keyboard, a game default). Each is a result with the verdict `not ours`, never
    `differed`: it says nothing about the control, so it is kept apart (`Ctx.not_ours`), never rolled
    into a rule's or an item's verdict, and shown as an evidence line after a rule's press lines
    (`_rules`). A rule of kind `none` has none. [{"control", "name", "m", "time", "verdict", "why",
    "evidence", "before"}], in order."""
    if rule["kind"] == "none":
        return []
    out = []
    for alt in rule["alts"]:
        series = ctx.series(alt[0]) or []
        for i in range(1, len(series)):
            cm, v = series[i]
            before = series[i - 1][1]
            live = isinstance(before, int) and not isinstance(before, bool) if rule["kind"] == "count" else before in alt[1]
            if not live or v == before or not _is_after(rule, alt, before, v):
                continue
            if any(cm - WINDOW_MS <= q["m"] <= cm for q in ctx.rec.presses):
                continue
            out.append({"control": rule["control"], "name": rule["name"], "m": cm, "time": ctx.at(cm),
                        "verdict": NOT_OURS, "why": "no rig press in the %d s before" % (WINDOW_MS // 1000),
                        "evidence": ["%s %s: %s from %s to %s with no rig press" % (ctx.at(cm), rule["control"], alt[0],
                                                                                  _txt(before), _txt(v))],
                        "before": before})
    return sorted(out, key=lambda x: x["m"])


def R(verdict, evidence=(), ask=None, parts=None, at=None):
    """A check's result; `at` is the moment its ask names (a capture covering it drops the ask)."""
    return {"verdict": verdict, "evidence": list(evidence), "ask": ask, "parts": parts, "at": at}


NOT_YET = None                       # a check function returns None when its item has not come up
# `noted` (T262 R8): an observation item came up, its evidence line is the answer, nothing is judged.
ORDER = {"differed": 0, "not taken": 0, "agreed": 1, "taken": 1, "consistent": 2, "noted": 3, "seen": 4, "not yet": 5}
FIRM = ("differed", "not taken")     # a part with one of these is never hidden behind a less settled one


def roll(results):
    """One verdict from several: differed first, then agreed, consistent, seen, not yet."""
    vs = [r["verdict"] for r in results] or ["not yet"]
    return min(vs, key=lambda v: ORDER.get(v, 9))


def rollup(rule, results):
    """(verdict, note) of one rule over its presses: `roll`, but a toggle's `agreed` (or `taken`) needs
    both ways, a press of that verdict from each of its before-states (the user's rule: a toggle counts
    as flown only both ways); one way only is `seen`, with a note saying which way was seen."""
    v = roll(results)
    if rule["kind"] != "toggle" or v not in ("agreed", "taken"):
        return v, None
    ways = {r["before"] for r in results if r["verdict"] == v}
    want = rule["alts"][0][1]
    if all(w in ways for w in want):
        return v, None
    seen_ = [w for w in want if w in ways]
    return "seen", "one way only: %s from %s %s, from %s not yet" % (
        rule["alts"][0][0], " and ".join(_txt(w) for w in seen_), v, " and ".join(_txt(w) for w in want if w not in ways))


RULE_OF = {r["control"]: r for r in BINDINGS}


def _rules(ctx, *controls):
    rs = [r for r in ctx.results if r["control"] in controls]
    # B2 (`not_ours`): the changes no rig press made, as evidence lines after the presses' only; they are
    # never a verdict of the item (no press: the item has not come up, as before)
    theirs = [r for r in ctx.not_ours if r["control"] in controls]
    if not rs:
        return NOT_YET
    ev = ["%s %s: %s%s" % (r["time"], r["control"], r["verdict"], (" (%s)" % r["why"]) if r["why"] else "") for r in rs]
    ev += [e for r in theirs for e in r["evidence"]]
    vs = []
    for c in controls:
        mine = [r for r in rs if r["control"] == c]
        if mine:
            v, note = rollup(RULE_OF[c], mine)
            vs.append({"verdict": v})
            if note:
                ev.append("%s: %s" % (c, note))
    return R(roll(vs), ev)


def _parts(_all=False, **parts):
    """A multi-part item (DESIGN §7.3): `differed` when any part is, else its least settled part; the
    parts that came up are listed. With `_all` every part is needed: one not come up makes the item
    `not yet` unless another part is `differed` (item 20, T262 round 3)."""
    got = {k: v for k, v in parts.items() if v is not None}
    if not got:
        return NOT_YET
    firm = [r for r in got.values() if r["verdict"] in FIRM]
    head = firm[0] if firm else max(got.values(), key=lambda r: ORDER.get(r["verdict"], 9))
    verdict = "not yet" if _all and not firm and len(got) < len(parts) else head["verdict"]
    asking = next((r for r in got.values() if r.get("ask")), head)
    # The firm parts' lines first (Dec 10, item 9 of the 3:21 PM recording): the page part's line came
    # thirteenth, after the rocker's press lines, and `scdash.py record --checks` prints eight, so a
    # "page differed" printed with nothing to say why.
    ev = [line for firm_first in (True, False) for r in got.values() if (r["verdict"] in FIRM) == firm_first
          for line in r["evidence"]]
    return R(verdict, ev, asking.get("ask"), {k: r["verdict"] for k, r in got.items()}, asking.get("at"))


def covering(ctx, m):
    """The first capture of the game's window ("Star Citizen") named from `m` to COVER_MS after it."""
    return next((c for c in ctx.caps if c.get("title") == "Star Citizen" and m <= c["m"] <= m + COVER_MS), None)


def _first(ctx, d, b):
    ps = ctx.presses(d, b)
    return ps[0] if ps else None


def knob_at(ctx, m):
    ps = [p for p in ctx.rec.presses if p["d"] == "MTQ" and p["b"] in KNOB and p["m"] <= m]
    if ps:
        return ps[-1]["b"]
    for h in ctx.rec.held:
        if h.get("d") == "MTQ" and h["m"] <= m:
            hits = [b for b in (h.get("b") or ()) if b in KNOB]
            if hits:
                return hits[0]
    return None


def _cls(ctx, m):
    v = ctx.reading("vehicle_class", m)
    return v if isinstance(v, str) else ""


def _svc(ctx, what):
    return [x for x in ctx.rec.svcs if x.get("what") == what]


def moment_after(ctx, p):
    """When the page's word after a press is read: at FOLLOW_MS, or just before the next press if that
    comes sooner."""
    nxt = [q["m"] for q in ctx.rec.presses if q["m"] > p["m"]]
    return min([p["m"] + FOLLOW_MS] + [m - 1 for m in nxt])


def word_after(ctx, p, key="mode"):
    """The page's word after a press, at `moment_after`."""
    return ctx.page(key, moment_after(ctx, p))


def page_why(ctx, m):
    """Whether the recorded page can be read at `m` (T272 B1, B2): None when page lines exist and the
    page was not stale with the band drawn then; else the why. A word read off a stale page, or a
    recording with no page lines (every word None), says nothing about what the page drew."""
    if not ctx.rec.page.get("stale") and not ctx.rec.page.get("band"):
        return "no page lines: what the dashboard showed is not known"
    if ctx.page("stale", m) is not False or not ctx.page("band", m):
        return "the page was stale or the band not drawn at %s" % ctx.at(m)
    return None


# ---------------------------------------------------------------------------- the 28 checks

def c1(ctx):
    joys = [e for e in ctx.log if e["kind"] == "joystick"]
    found = [x for x in ctx.rec.found if x.get("d") == "AB6"]
    if not joys and not found:
        return NOT_YET
    in_log = any(e.get("device") == "AB6" for e in joys)
    ev = ["log joystick list: %s" % (", ".join("%s %s" % (e["index"], e["device"]) for e in joys) or "none")]
    ev.append("rig: AB6 %s" % ("found at %s" % ctx.at(found[0]["m"]) if found else "never found"))
    if in_log and found:
        return R("agreed", ev)
    return R("differed" if joys else "seen", ev)


def c2(ctx):
    h = ctx.rec.head
    if h is None:
        return NOT_YET
    return R("agreed" if h.get("rig") == "on" else "differed", ["head: rig %s" % h.get("rig")])


def c3(ctx):
    hits = _svc(ctx, "setting") + _svc(ctx, "terminal on")
    if not hits:
        return NOT_YET
    return R("seen", ["%s %s" % (ctx.at(x["m"]), x.get("what")) for x in hits[:3]],
             ask="When you used the settings pop-up and the Claude panel on the side monitor, was all of it readable "
                 "from your seat, with no folder line or gray text, and did /resume list your earlier conversation?")


def c4(ctx):
    offs = _svc(ctx, "terminal off")
    if not offs:
        return NOT_YET
    ends = _svc(ctx, "terminal ended")
    ev, vs = [], []
    for x in offs:
        nxt = [e for e in ends if x["m"] <= e["m"] <= x["m"] + 30_000]
        job = nxt[0].get("job_empty") if nxt else None
        gap = None if nxt else unseen(ctx, x["m"], x["m"] + 30_000)
        if nxt and job is None:               # R3 writes null when the session cannot say
            v, words = "seen", "ended, the session could not say whether the job is empty"
        elif gap:
            v, words = "seen", "no end seen: %s" % gap
        else:
            v = "agreed" if job is True else "differed"
            words = "ended, job empty" if job is True else ("ended, job not empty" if nxt else "no end within 30 s")
        vs.append({"verdict": v})
        ev.append("%s terminal off: %s" % (ctx.at(x["m"]), words))
    return R(roll(vs), ev)


def c5(ctx):
    if ctx.preflight_ok is None or not ctx.rec.page.get("alerts"):
        return NOT_YET if ctx.preflight_ok is None else R("seen", ["no page alerts recorded"])
    shown = any(isinstance(v, list) and "Preflight failed:bad" in v for _, v in ctx.rec.page.get("alerts", ()))
    ok = shown == (ctx.preflight_ok is False)
    return R("consistent" if ok else "differed",
             ["log preflight %s; page Preflight alert %s" % ("pass" if ctx.preflight_ok else "fail", "shown" if shown else "not shown")])


def c6(ctx):
    loads = [e for e in ctx.log if e["kind"] == "profile_loaded"]
    if not loads:
        return NOT_YET
    m = loads[0]["m"]
    return R("seen", ["%s profile loaded (%s); the file check is `gamedata.py check` (no STRAY-PROFILE), with the "
                      "game closed" % (ctx.at(m), loads[0].get("profile"))],
             ask="At %s the profile was loaded: in Options > Keybindings > Control Profiles, was MOZA listed once?" % ctx.at(m), at=m)


def c7(ctx):
    spawns = [e for e in ctx.log if e["kind"] == "spawned"]
    if not spawns or not ctx.rec.page.get("stale"):
        return NOT_YET
    ev = []
    for e in spawns:
        st = [m for m, v in changes(ctx.rec.page.get("stale"), e["m"] - 60_000, e["m"] + 60_000) if v is True]
        ev.append("%s spawned: the page %s" % (ctx.at(e["m"]), ("showed No new readings at %s" % ctx.at(st[0])) if st
                                               else "did not show No new readings within 60 s"))
    return R("noted", ev)


def c8(ctx):
    loco = ctx.rec.tel.get("locomotion")
    if not loco or not ctx.rec.page.get("band"):
        return NOT_YET
    ev, bad = [], False
    for m, v in loco[1:] if len(loco) > 1 else []:
        want = v == "SEATED" and ctx.reading("crew_role", m) == "PILOT"
        if v != "SEATED" or want:
            got = ctx.page("band", m + FOLLOW_MS)
            ok = bool(got) == want
            bad = bad or not ok
            ev.append("%s locomotion %s: band %s within 2 s" % (ctx.at(m), v, "drawn" if got else "not drawn"))
    if not ev:
        return NOT_YET
    return R("differed" if bad else "consistent", ev)


def c9(ctx):
    """Item 9: the rocker's two rules, and the page part: the band's Main lamp FOLLOW_MS after each change
    of `power_powerplants` (after its first value) against that change's value. A change is judged only
    when the recording observed its window whole (`unseen`), the band is drawn at its end, and the reading
    held through it (T600): one replaced at or before the band is read is not judged, because the band may
    already show the replacement with less than FOLLOW_MS to follow it, and the replacement is judged in its
    own window. Seen on Dec 10 (the 3:21 PM recording, the C8R Pisces): the seat taken at 4:06:17.537 PM
    with the reading off, the reading on at 4:06:19.522, 15 ms before the band was read, and the band on in
    the same ms, which the old comparison called differed. The window's end stays the moment the band is
    read, not the reading then, so a band that lags a late change is never compared with it. With no change
    judged there is no page part (before T600 it said consistent with nothing compared)."""
    page = None
    main, band = ctx.rec.tel.get("power_powerplants"), ctx.rec.page.get("band.power")
    if main and len(main) > 1 and band:
        judged, bad, skipped = 0, [], []
        for i in range(1, len(main)):
            m, v = main[i]
            why = unseen(ctx, m, m + FOLLOW_MS)
            got = value_at(band, m + FOLLOW_MS)
            if why is None and not (isinstance(got, list) and got):
                continue                                    # the band not drawn: nothing to compare
            if why is None and i + 1 < len(main) and main[i + 1][0] <= m + FOLLOW_MS:
                why = "changed again %d ms later" % (main[i + 1][0] - m)
            if why is not None:
                skipped.append("%s (%s)" % (ctx.at(m), why))
                continue
            judged += 1
            if bool(got[0]) != bool(v):
                bad.append(m)
        if judged:
            ev = ["page Main follows power_powerplants" + (" except at %s" % ctx.at(bad[0]) if bad else "")]
            if skipped:
                ev.append("page Main not judged at %s" % ", ".join(skipped))
            page = R("differed" if bad else "consistent", ev)
    return _parts(left=_rules(ctx, "js2_button23"), right=_rules(ctx, "js2_button24"), page=page)


def c10(ctx):
    key = _rules(ctx, "js2_button5")
    shd = None
    navs = [m for m, v in ctx.master if v == "NAV"]
    if navs:
        if "master_mode" not in ctx.rec.tel:
            shd = R("seen", ["the master word comes from the rule, which reads the shield flags itself (4.10)"])
        else:
            on = [m for m in navs if ctx.reading("power_shield_generators", m + FOLLOW_MS) is True]
            shd = R("differed" if on else "agreed", ["shields off in NAV" if not on else "shields on in NAV at %s" % ctx.at(on[0])])
    return _parts(key=key, shd=shd)


def c11(ctx):
    ps = [p for p in ctx.presses("MTQ", WPN_HAT) if "Liberator" in _cls(ctx, p["m"])]
    if not ps:
        return NOT_YET
    p = ps[0]
    return R("seen", ["%s MTQ %d in %s, crew_role %s" % (ctx.at(p["m"]), p["b"], _cls(ctx, p["m"]), ctx.reading("crew_role", p["m"]))],
             ask="At %s you pressed the WPN hat (MTQ %d) in the Liberator: did the shield faces rise?" % (ctx.at(p["m"]), p["b"]), at=p["m"])


def c12(ctx):
    golem = [m for m, v in ctx.rec.tel.get("vehicle_class", ()) if isinstance(v, str) and v.startswith("DRAK_Golem")]
    if not golem:
        return NOT_YET
    resets = [x["m"] for x in ctx.rec.resets if x.get("why") in ("seat", "entry")] or [golem[0]]
    ev, bad, judged = [], False, 0
    for r in resets:
        knob = [p["m"] for p in ctx.rec.presses if p["d"] == "MTQ" and p["b"] in KNOB and p["m"] > r]
        switch = master_switch_after(ctx, r)
        # the span judged ends at the first knob press, the first master switch or the recording's end,
        # whichever comes first (T299, F4: the evidence names which)
        ends = ([(knob[0], "the knob")] if knob else []) + ([(switch[0], "a master switch")] if switch else []) \
            + [(ctx.rec.last_m, "the recording's end")]
        stop, what = min(ends, key=lambda x: x[0])
        if stop <= r + FOLLOW_MS:                       # nothing the page could show before the stop
            ev.append("%s %s %.1f s after the reset, inside the page's 2 s: nothing judged" % (
                ctx.at(r), what, (stop - r) / 1000))
            continue
        judged += 1
        own = []
        for m, v in [(r, ctx.page("mode", r + FOLLOW_MS))] + changes(ctx.rec.page.get("mode"), r + FOLLOW_MS, stop):
            if not (isinstance(v, str) and "/" in v):
                continue
            seen_at = max(m, r + FOLLOW_MS)             # the first word is the one showing FOLLOW_MS after the reset
            if what == "a master switch" and seen_at >= stop - SWITCH_SLACK_MS \
                    and v.split("/", 1)[0] == switch[1]:
                own.append((seen_at, v))                # the switch's own word: it names the new master (T299, F6)
                continue
            bad = True
            ev.append("%s MODE %s before any knob turn" % (ctx.at(m), v))
            break
        else:
            if what == "a master switch":
                # T278 (fault E): after a switch made before the knob the word follows the operator rule
                # (DECISIONS TM-12), which this check does not replay (T299, F3: the word is given, not judged)
                early = "".join("; its word %s at %s, %d ms before its master line" % (v, ctx.at(m), stop - m)
                                for m, v in own if m < stop)
                ev.append("%s MODE showed the master alone until the master switch at %s%s; after it MODE showed %s, "
                          "which this check does not judge" % (ctx.at(r), ctx.at(stop), early,
                                                               _txt(ctx.page("mode", stop + FOLLOW_MS))))
            else:
                ev.append("%s MODE showed the master alone until %s" % (ctx.at(r), what))
    if bad:
        return R("differed", ev)
    # T299 (F1): with every reset's span empty nothing was judged: `seen`, the skip lines saying why
    return R("consistent" if judged else "seen", ev)


def master_switch_after(ctx, r):
    """The first master switch the operator rule took after the reset at `r` (its `master` lines), as
    (m, the new master word): the first word after a reset is no switch, a word different from the one
    before it is one (operatormode.master); None when there is none. A master line at `r` itself is that
    reset's first word (the rig's turn resets, then hands the word). A later reset (or a master line of no
    word, which only a reset makes) starts the count again."""
    last = None
    marks = sorted([(x["m"], 1, x.get("master")) for x in ctx.rec.masters if x["m"] >= r]      # a reset first at one m
                   + [(x["m"], 0, None) for x in ctx.rec.resets if x["m"] > r],
                   key=lambda x: x[:2])           # two master lines at one m keep their order (no word vs a word)
    for m, is_master, w in marks:
        if not is_master or w not in MASTER:
            last = None
            continue
        if last is not None and w != last:
            return m, w
        last = w
    return None


def c13(ctx):
    ps = ctx.presses("MTQ", tuple(KNOB))
    if not ps:
        return NOT_YET
    p = next((q for q in ps if q["b"] == 21 and _cls(ctx, q["m"]).startswith("DRAK_Golem")), ps[0])
    word = word_after(ctx, p)
    return R("seen", ["%s knob %d (%s), the dashboard showed %s" % (ctx.at(p["m"]), p["b"] - 16, KNOB[p["b"]], word)],
             ask="At %s you turned the mode knob to %d and the dashboard showed %s: did the HUD show the same?"
                 % (ctx.at(p["m"]), p["b"] - 16, word), at=p["m"])


def c14(ctx):
    p = _first(ctx, "AB6", 4)
    if p is None:
        return NOT_YET
    word = word_after(ctx, p)
    return R("seen", ["%s AB6 4, the dashboard showed %s" % (ctx.at(p["m"]), word)],
             ask="At %s you pressed the stick's missile toggle (AB6 4) and the dashboard showed %s: did the HUD agree?" % (ctx.at(p["m"]), word), at=p["m"])


def c15(ctx):
    landed = ctx.rec.tel.get("landed")
    lift = [m for m, v in (landed or ())[1:] if v is False]
    if not lift or not ctx.rec.head or ctx.rec.head.get("rig") != "on":
        return NOT_YET
    spans = [s for s in ctx.rec.axes if s["m"] >= lift[0] - 60_000]
    speed = [m for m, v in changes(ctx.rec.tel.get("speed_mps"), lift[0], ctx.rec.last_m) if isinstance(v, (int, float)) and v >= 1]
    ev = ["%s lift-off (landed false); %d axis spans; speed moving %s" % (ctx.at(lift[0]), len(spans), "yes" if speed else "no")]
    return R("agreed" if spans and speed else "seen", ev)


def c16(ctx):
    return _rules(ctx, "js1_button12")


def c17(ctx):
    taps = ctx.presses("MTQ", (57, 61))
    if not taps:
        return NOT_YET
    vs, ev = [], []
    for p in taps:                            # the same preconditions as §7.2's rules, and Coupled before
        m = p["m"]
        fails = preconditions(ctx, m, m + WINDOW_MS, p["fg"])
        if ctx.reading("coupled", m - 1) is not True:
            fails.append("Flight not Coupled by the readings before the press")
        moved = changes(ctx.rec.tel.get("coupled"), m, m + WINDOW_MS)
        if not moved:                         # T262 R9: `agreed` rests on nothing changing: watched to WATCH_MS
            late = changes(ctx.rec.tel.get("coupled"), m + WINDOW_MS, m + WATCH_MS)
            if late:
                fails.append("the reading changed late (+%.1f s after the press)" % ((late[0][0] - m) / 1000))
            why = watch_why(ctx, m, m + WINDOW_MS)
            if why:
                fails.append(why)
        v = "seen" if fails else ("differed" if moved else "agreed")
        vs.append({"verdict": v})
        ev.append("%s MTQ %d: coupled %s%s" % (ctx.at(p["m"]), p["b"], ("moved at %s" % ctx.at(moved[0][0])) if moved else "steady",
                                              (", %s (%s)" % (v, fails[0])) if fails else ""))
    coupled = R(roll(vs), ev)
    pin = next((p for p in taps if p["b"] == 57), None)
    ask = None
    if pin:
        ask = "At %s you tapped the COM hat press (MTQ 57, %s ms): did the HUD pin the target?" % (ctx.at(pin["m"]), pin["hold"])
    pinned = R("seen", [], ask, at=pin["m"]) if pin else None
    return _parts(coupled=coupled, pin=pinned)


def c18(ctx):
    ps = ctx.presses("AB6", (49, 50, 51, 52))
    if not ps:
        return NOT_YET
    p = ps[0]
    return R("seen", ["%s AB6 %d (%d presses of the left wing)" % (ctx.at(p["m"]), p["b"], len(ps))],
             ask="At %s you pressed the left wing button %d: did the power triangle move (button 4 resets it)?" % (ctx.at(p["m"]), p["b"] - 48), at=p["m"])


def c19(ctx):
    ps = ctx.presses("AB6", (25, 26, 27, 28))
    if not ps:
        return NOT_YET
    out = []
    for p in ps:
        m = p["m"]
        v0 = ctx.reading("speed_mps", m - 1)
        moved = [cm for cm, v in changes(ctx.rec.tel.get("speed_mps"), m, m + FOLLOW_MS)
                 if isinstance(v, (int, float)) and isinstance(v0, (int, float)) and abs(v - v0) >= 1]
        # T262 R9: never `differed`; `agreed` needs §7.2's preconditions from the press to the move
        fails = preconditions(ctx, m, moved[0] if moved else m + FOLLOW_MS, p["fg"])
        if ctx.reading("landed", m - 1) is True:
            fails.append("landed")
        if any(s["d"] == "MTQ" and s["a"] in ("RX", "RY") and s["m"] <= m + FOLLOW_MS and (s["end"] or m) >= m - QUIET_MS for s in ctx.rec.axes):
            fails.append("the throttle moved")
        if ctx.reading("boost_engaged", m - 1) is True or changes(ctx.rec.tel.get("boost_engaged"), m, m + FOLLOW_MS):
            fails.append("boost")
        # T262 round 3 (S3): the speed steady, no change recorded in [m - QUIET_MS, m)
        if changes(ctx.rec.tel.get("speed_mps"), m - QUIET_MS - 1, m - 1):
            fails.append("the speed was already changing before the press")
        if not isinstance(v0, (int, float)) or isinstance(v0, bool):
            fails.append("the speed not known before the press")
        if not moved:
            fails.append("speed moved under 1 m/s in 2 s: a short push or the speed cap looks the same")
        verdict = "seen" if fails else "agreed"
        out.append({"verdict": verdict, "line": "%s AB6 %d: %s%s" % (ctx.at(m), p["b"], verdict, (" (%s)" % fails[0]) if fails else "")})
    return R(roll(out), [o["line"] for o in out])


def c20(ctx):
    """Item 20 (T262 round 3): a multi-part item, one part per rule; `agreed` needs both, so one part
    agreed and the other not come up reads `not yet`."""
    return _parts(_all=True, decoy=_rules(ctx, "js1_button7"), noise=_rules(ctx, "js1_button9"))


# The items whose every part is needed (`_parts(_all=True)`): over several recordings `run_checks`
# combines each part first, then applies the rule (T272's confirming round).
ALL_PARTS = {"20": ("decoy", "noise")}


def c21(ctx):
    keys = _svc(ctx, "keys")
    outs = [r for r in ctx.rec.rules if r.get("take") == "out"]
    if not ctx.taken and not keys and not outs:
        return NOT_YET
    a = R(roll(ctx.taken), ["%s %s: %s" % (r["time"], r["control"], r["verdict"]) for r in ctx.taken]) if ctx.taken else None
    b = R("seen", ["%s a press outside the game (rule out)" % ctx.at(x["m"]) for x in outs[:3]]) if outs else None
    typing = R("seen", ["%s keys %s (%s non-ASCII, %s astral)" % (ctx.at(x["m"]), x.get("n"), x.get("non_ascii"), x.get("astral"))
                        for x in keys[:3]],
               "When you typed into the Claude panel, did the snowman and the emoji both show, and did Claude answer?") if keys else None
    return _parts(a=a, b=b, typing=typing)


def c22(ctx):
    hits = [m for m, v in ctx.rec.page.get("view", ()) if v == "reference"]
    if not hits:
        return NOT_YET
    return R("seen", ["%s the rig reference was picked" % ctx.at(hits[0])],
             ask="When you opened the rig reference under Mining on the side monitor, did each drawing sit above its rows, "
                 "with the unused controls as quiet gray lines?")


def c23(ctx):
    p = next((q for q in ctx.presses("MTQ", 20) if ctx.reading("crew_role", q["m"]) == "PILOT"), None)
    if p is None:
        return NOT_YET
    return R("seen", ["%s knob 4 (Mining) in %s" % (ctx.at(p["m"]), _cls(ctx, p["m"]))],
             ask="At %s you turned the knob to 4 (Mining) for the first time in the seat: did the HUD show the laser as "
                 "Fracture or Extract?" % ctx.at(p["m"]), at=p["m"])


def c24(ctx):
    hits = [(m, v) for m, v in ctx.rec.page.get("scan", ()) if v and isinstance(v, list)]
    if not hits:
        return NOT_YET
    m, v = hits[0]
    return R("seen", ["%s scan figures %s" % (ctx.at(m), v)],
             ask="At %s the Mining view listed the scan figures %s: did they match the HUD's scan?" % (ctx.at(m), " ".join(str(x) for x in v)), at=m)


def c25(ctx):
    hits = [m for m, v in ctx.rec.page.get("view", ()) if v == "mining"]
    if not hits:
        return NOT_YET
    m = hits[0]
    by_itself = ctx.page("picked", m) is False and ctx.page("auto", m) == "mining"
    view = R("consistent" if by_itself else "seen", ["%s the Mining view, %s" % (ctx.at(m), "by itself" if by_itself else "picked by hand")])
    line = R("seen", [], "When the Mining view was up, did you see any rows cut off without a '+N more' line?")
    return _parts(view=view, line=line)


# The service's turn (`Readouts.sample()`, once a second): a recording writes a `tel` line only when a
# reading changed, so the snapshot the service took a turn before a change is read at this distance
# before it (jump_spells, for the drive's mark).
TURN_MS = 1000
# What jump_spells reads: the jump rule's readings, the drive mark's, and the stay's (the recording
# keeps no entity name: the vehicle's class is its key).
JUMP_NAMES = readouts.JUMP_RULE + tuple(n for n in readouts.JUMP_MARK if n not in readouts.JUMP_RULE) \
    + ("in_vehicle", "vehicle_class", readouts.JUMP_FIELD)


def jump_spells(ctx):
    """[(m0, m1, jump)]: the spells in which readouts' jump rule (`readouts._jump` over the readings of
    `readouts.JUMP_RULE`, the one rule the page's speed dash follows) does not read False and that carry
    the drive's mark (`readouts.JumpMark`, the page's own since T761: `readouts.JUMP_MARK` has the rule):
    `jump` True (a quantum jump) or None (not known: the limiter-ESP pair holds and one of the rule's
    other readings is not sent). m0 the change that began one, m1 the change that ended it or the
    recording's last line; a change from True to None (or back) ends one spell and begins the next.
    The readings are walked through one JumpMark as the service samples them: at each change, and a
    turn (TURN_MS) before it with the readings then held, each at its own time; the stay's key is the
    vehicle's class. A spell of the rule without the mark is no spell here (Arena Commander's NAV, ESP
    off for a whole flight [seen, T761]). Until T761 (2026-12-13) every spell of the rule counted.
    Stage B2 (plan T1009, 2026-12-18): where the recording holds 5.0's `qt_state` (`readouts._qt_jump`),
    that word is the spell, TRAVELING to its end, as it is the page's jump; the rule is not asked then.
    Until T317 (2026-12-05) this read the limiter-ESP pair alone, which also held in a ship seated
    powered off, powering up or down, and landing in SCM with the gear down: 23 of its 36 spells in
    the recordings of 2026-12-04 and 05 were no jump [seen, T292]."""
    names = JUMP_NAMES
    moments = sorted({m for n in names for m, _ in (ctx.rec.tel.get(n) or ())})
    mark = readouts.JumpMark()
    out, start, cur, fed = [], None, False, None
    for m in moments:
        for t in ((m - TURN_MS,) if fed is None or fed < m - TURN_MS else ()) + (m,):
            r = {n: ctx.reading(n, t) for n in names}
            marked = mark.follow(r, t / 1000.0, r["vehicle_class"] if r["in_vehicle"] is True else None)
        fed = m
        now = readouts._qt_jump(r)                  # the game's own word, else the rule and its mark
        if now is None:
            now = readouts._jump(r)
            if now is not False and not marked:
                now = False
        if now is cur:
            continue
        if cur is not False:
            out.append((start, m, cur))
        start, cur = m, now
    if cur is not False:
        out.append((start, ctx.rec.last_m, cur))
    return out


def _not_sent(ctx, m):
    """The jump rule's readings past the limiter-ESP pair that are not sent at `m` (None, or not of
    their type: what makes `readouts._jump` read None), for an evidence line."""
    return [n for n in readouts.JUMP_RULE[2:]
            if not isinstance(ctx.reading(n, m), str if n == "warn_qdrv" else bool)]


def c26(ctx):
    """Item 26 (T278, fault D; on readouts' jump rule since T317): a jump is a spell in which the
    readings' jump rule (`jump_spells`, `readouts._jump`) reads True, with the drive's mark at its start
    (`readouts.JumpMark`, since T761: Arena Commander's NAV with ESP off is none). FOLLOW_MS after its start the page
    must show the speed dash and MODE NAV (`agreed`, else `differed`; its stale mark and QT are given,
    not judged); a jump no longer than FOLLOW_MS, or with no page lines or the band not drawn, is
    `seen`. A quantum arrival of the ship the pilot is in (the log's `quantum_arrived` with the readings'
    class) within JUMP_NEAR_MS of a jump is named in that jump's line; a jump needs none. The rule
    held through each of the 13 jumps of the recordings of 2026-12-04 and 05 and through none of the
    other 23 stretches of the old limiter-ESP pair [seen, T292]; 5 of the 13 logged an arrival, two
    were a route's first leg (the log's route lines), one ended when the pilot left the seat in the
    middle of a jump that the next spell saw arrive, and five were short hops to a marker, which log
    none (that they were jumps is inferred from the frozen speed and the location streaming, T292).
    What the reader cannot settle is `seen` and judges nothing (as item 12 does, T278 E, T299 F1): a spell in
    which the rule reads None (not known: one of its readings not sent; the page shows the dash then
    too), an arrival with no jump around it (a spell of None around it says so), naming no ship, or at
    a moment the readings give no ship (the stream off, T299). An arrival naming another ship than the
    readings' is not counted. The page's speed dash alone is no jump: it shows whenever the speed is
    not sent (a power-off, a seat change)."""
    spells = jump_spells(ctx)
    arrivals = [e for e in ctx.log if e["kind"] == "quantum_arrived"]
    # an arrival counts unless both name a ship and the ships differ: with no class in the log, or none in the
    # readings at that moment (the stream off, or no class sent), it is `seen` (T299, F2)
    ours = [e for e in arrivals if e.get("vehicle_class") is None or _cls(ctx, e["m"]) in ("", e["vehicle_class"])]
    if not spells and not ours:
        return NOT_YET
    out, arrival_of, told = [], {}, set()          # out: (m, verdict, line), put in time order at the end
    for e in ours:
        if e.get("vehicle_class") is None:
            out.append((e["m"], "seen", "%s a quantum arrival in the log names no ship: whose, the recording cannot "
                                        "say" % ctx.at(e["m"])))
            continue
        if not _cls(ctx, e["m"]):
            out.append((e["m"], "seen", "%s a quantum arrival of a %s in the log, and no ship in the readings then: "
                                        "whether the pilot's, the readings cannot place it" % (ctx.at(e["m"]), e["vehicle_class"])))
            continue
        near = [s for s in spells if s[0] - JUMP_NEAR_MS <= e["m"] <= s[1] + JUMP_NEAR_MS]
        jumps = [s for s in near if s[2] is True]
        if jumps:
            arrival_of.setdefault(jumps[-1], e)
            continue
        if near:                                   # only spells the rule cannot settle: said here, not again below
            told.update(near)
            out.append((e["m"], "seen", "%s a quantum arrival in the log, and the jump rule not known around it (%s "
                                        "not sent): not judged" % (ctx.at(e["m"]), ", ".join(_not_sent(ctx, near[-1][0])))))
            continue
        out.append((e["m"], "seen", "%s a quantum arrival in the log, and no jump by the jump rule in the readings "
                                    "around it" % ctx.at(e["m"])))
    for s in spells:
        m0, m1, jump = s
        if jump is None:
            if s not in told:
                out.append((m0, "seen", "%s the jump rule not known for %.1f s (%s not sent): not judged" % (
                    ctx.at(m0), (m1 - m0) / 1000, ", ".join(_not_sent(ctx, m0)))))
            continue
        e = arrival_of.get(s)
        head = "%s a jump (%s)" % (ctx.at(m0), "arrival at %s" % ctx.at(e["m"]) if e else "no quantum arrival in the log")
        at = m0 + FOLLOW_MS
        if m1 - m0 <= FOLLOW_MS or not ctx.rec.page.get("band"):
            out.append((m0, "seen", "%s: %s" % (head, "%.1f s, not longer than the page's 2 s" % ((m1 - m0) / 1000)
                                                if m1 - m0 <= FOLLOW_MS else "no page lines")))
            continue
        band, dash, word = ctx.page("band", at), ctx.page("band.dash", at), ctx.page("master", at)
        line = "%s: speed dash %s, MODE master %s, stale %s, QT %s" % (
            head, dash, word, ctx.page("stale", at), ctx.page("band.qt", at))
        if not band:
            out.append((m0, "seen", line + ": the band not drawn"))
            continue
        out.append((m0, "agreed" if dash is True and word == "NAV" else "differed", line))
    out.sort(key=lambda x: x[0])
    return R(roll([R(v) for _, v, _ in out]), [line for _, _, line in out])


def _launcher_ask(x):
    """A `window close asked` mark for the launcher's exit (a mark with no `why` is read as one, as item 27
    read it before T452)."""
    return x.get("why") in (None, "launcher")


def _launcher_hold(ctx, g, until=None):
    """The first `window close held` mark H that comes 0 to QUIT_WINDOW_MS after the `launcher gone` mark
    `g` (and not after `until`, when given), with no launcher ask from `g` to just before H: a busy
    terminal held the launcher's close (T452 PLAN §7, rulings 2 and 3). Before TL-12 that hold was made
    in the very turn that took the launcher's exit; since TL-12 the launcher's close is asked whatever
    the terminal does, so on a build since then no hold can follow G within a second [inferred, PLAN §7].
    A hold later than that is not this one: the launcher closed by hand in play, then the game's own
    close held by a busy terminal, which TL-9 keeps (the plan review's finding F5). None when none."""
    top = g["m"] + QUIT_WINDOW_MS if until is None else min(until, g["m"] + QUIT_WINDOW_MS)
    asks = [x["m"] for x in _svc(ctx, "window close asked") if _launcher_ask(x)]
    return next((h for h in _svc(ctx, "window close held")
                 if g["m"] <= h["m"] <= top and not any(g["m"] <= m < h["m"] for m in asks)), None)


def c27(ctx):
    """Item 27 read as window.py writes the marks since T452 (PLAN §7, ruling 3): "launcher post" P is
    LW's WM_CLOSE; "launcher gone" G is the launcher's end itself, with `waited` true when the wait on
    its process saw it, false when a look (every LAUNCHER_LOOK_MS) did, up to 5 s after the end; the
    launcher's window close A is asked in that same turn, and D is the window closed.
    - P, G or A missing: `seen`, which ones came.
    - G without the `waited` key, a recording from before T452, whose G was the exit taken 5 to 10 s after
      the launcher's end: the whole item `seen` (C-R4: nothing rests on that old 5 s any more).
    - The launcher part, g = G - P: `agreed` when g <= LAUNCHER_MS, whatever `waited` says; past that
      `seen`, never `differed` (finding F5): how long the launcher takes to close is not the dashboard's
      doing, and nothing measured yet rules out 3.1 s for a healthy quit.
    - The window part, a = A - G: a < 0 `seen` (the marks out of order); a hold on the launcher's close
      (U12's signature, `_launcher_hold`'s rule with the hold not after A) `differed`; a > QUIT_WINDOW_MS
      `differed`; else `agreed` with `waited` true and `seen` with it false (the end seen by a look).
    `waited` and the marks' fields are read as bools by key (`is True`), never by truthiness. Times in the
    words are to the millisecond (the review of stage C): "3.0 s" for 3,001 ms read against its own 3 s."""
    quits = [e for e in ctx.log if e["kind"] == "quit"]
    if not quits:
        return NOT_YET
    q = quits[0]["m"]

    def first(word, after, pick=lambda x: True):
        return next((x for x in _svc(ctx, word) if x["m"] >= after and pick(x)), None)
    post = first("launcher post", q - QUIT_SLACK_MS)
    gone = first("launcher gone", post["m"]) if post else None
    # A is looked for from P, so that an ask before G (out of order) is seen as one
    asked = first("window close asked", post["m"], _launcher_ask) if gone else None
    done = first("window closed", asked["m"]) if asked else None
    if not (post and gone and asked):
        return R("seen", ["%s quit; marks after it: post %s, launcher gone %s, close asked %s"
                          % (ctx.at(q), *("yes" if x else "no" for x in (post, gone, asked)))])
    g, a = gone["m"] - post["m"], asked["m"] - gone["m"]
    if "waited" not in gone:
        return R("seen", ["launcher post %s, launcher gone %.1f s after it" % (ctx.at(post["m"]), g / 1000),
                          "recorded before T452: its launcher gone mark is the exit taken 5 to 10 s after the "
                          "launcher's end"])
    waited = gone.get("waited") is True
    look = LAUNCHER_LOOK_MS // 1000
    ev = ["launcher post %s, launcher gone %.3f s after it (%s), window close asked %d ms after that%s"
          % (ctx.at(post["m"]), g / 1000, "by the wait on its process" if waited else "by a look", a,
             ", closed %.1f s after the ask" % ((done["m"] - asked["m"]) / 1000) if done else ", no closed mark")]
    if g <= LAUNCHER_MS:
        launcher = R("agreed", ["the launcher closed %s%.3f s after the post" % ("" if waited else "at most ", g / 1000)])
    elif waited:
        launcher = R("seen", ["the launcher took %.3f s to close after the post, over %d s: how long it takes is "
                              "not the dashboard's doing" % (g / 1000, LAUNCHER_MS // 1000)])
    else:
        launcher = R("seen", ["the launcher was gone %.3f s after the post, seen by a look, up to %d s after its end: "
                              "whether it closed within %d s the marks cannot show" % (g / 1000, look, LAUNCHER_MS // 1000)])
    held = _launcher_hold(ctx, gone, asked["m"])
    if a < 0:
        window = R("seen", ["the marks out of order: the window close was asked %d ms before the launcher was "
                            "seen gone" % -a])
    elif held:
        window = R("differed", ["a busy terminal held the launcher's close (%s, %d ms after the launcher was seen gone)"
                                % (ctx.at(held["m"]), held["m"] - gone["m"])])
    elif a > QUIT_WINDOW_MS:
        window = R("differed", ["the window close was asked %.3f s after the launcher was seen gone" % (a / 1000)])
    elif waited:
        window = R("agreed", ["the window close was asked %d ms after the launcher's end" % a])
    else:
        window = R("seen", ["the window close was asked at once, but the launcher's end was seen by a look, up to "
                            "%d s late" % look])
    out = _parts(launcher=launcher, window=window)
    out["evidence"] = ev + out["evidence"]
    return out


SWITCH_SLACK_MS = 1000                 # item 12: a page word naming a switch's new master this long before its master
                                       # line is that switch's own (T299, F6); a word naming any other master is judged
                                       # however close. Measured (T299) in the four recordings of Dec 4: all 12
                                       # switches' page lines came at their master line's own m (10) or 15 to 16 ms
                                       # after it (2), never before [seen]; the service writes the master line in the
                                       # rig's turn and the page line when the message is next published [read]
JUMP_NEAR_MS = 10_000                  # item 26: an arrival this close to a jump by the jump rule is that jump's [inferred];
                                       # in the recordings of Dec 4 and 5 each of the 5 came 0.2 to 0.9 s before
                                       # its jump's end [seen, T292]
QUIT_SLACK_MS = 2000                  # item 27: a post this long before the quit's log time is still its own
LAUNCHER_MS = 3000                     # item 27: the launcher closed within 3 s of the post
QUIT_WINDOW_MS = 1000                  # item 27: the window close asked within 1 s of the launcher gone mark; item U12
                                       # and item 27: a hold this soon after that mark is a hold on the launcher's
                                       # close (T452 PLAN §7, where it is WINDOW_MS: that name is the presses' 3 s here)
LAUNCHER_LOOK_MS = 5000                # window.GameWindow.LAUNCHER_LOOK_SECONDS: a launcher gone mark made by a look
                                       # (`waited` false) comes up to this long after its end (a test holds them equal)
COUNTS = VALIDATOR_COUNTS              # the validator's counts line (recordread.parse_validator)
PROBLEMS = ("MISMATCH", "INPUT-DIFF", "LEFTOVER")


def c28(ctx):
    """T262 R8 (round 2): judged on the validator's own result alone. `ctx.validator` (set by
    `run_checks`): None (not run) or {"exit": int, or None when it did not finish, "counts": its counts
    line as {name: int} or None when it printed none, "note": True when it printed its NOTE that
    MOZA.xml was edited after the game last wrote its export}. `agreed`: exit 0 and MISMATCH, INPUT-DIFF
    and LEFTOVER all 0; `differed`: counts with one of them above 0 and no NOTE; else `seen`, why."""
    v = ctx.validator
    tail = "the log part was read with timeline; service.log is not read by this tool"
    if not isinstance(v, dict):
        return R("seen", ["the validator was not run: `python tools/validate_actionmaps.py`", tail])
    code, counts = v.get("exit"), v.get("counts")
    if not isinstance(counts, dict) or not all(isinstance(counts.get(k), int) for k in COUNTS):
        why = ("exit %s, no counts" % code) if isinstance(code, int) else "it did not finish"
        return R("seen", ["the validator could not compare (%s)" % why, tail])
    line = "validator: exit %s; %s" % (code, "   ".join("%s: %d" % (k, counts[k]) for k in COUNTS))
    bad = any(counts[k] > 0 for k in PROBLEMS)
    if code == 0 and not bad:
        return R("agreed", [line, tail])
    if bad and v.get("note") is not True:
        return R("differed", [line, tail])
    why = "MOZA.xml was edited after the last load: a difference is expected" if v.get("note") is True else \
        "the validator exited %s with no difference counted" % code
    return R("seen", [line, why, tail])


# ---------------------------------------------------------------------------- when it comes up (13)

def _during(ctx, series, m0, m1):
    """The values a series held from `m0` to `m1`: its value at `m0` and every change after it."""
    return [value_at(series, m0)] + [v for _, v in changes(series, m0, m1)]


def u1(ctx):
    """T262 R2 (and round 2): the stream cannot say a ship has no VTOL (a VTOL ship reads DEPLOYED too
    until it has power), so the item reports what the page did with a reading that never left DEPLOYED,
    for a stay (`stays`: begun inside the recording) with the pilot's seat, a recorded `vtol`, every
    value of it DEPLOYED, the engines on and off the ground at some moment, in a class never seen going
    out. `consistent` when the page drew no VTOL row through the stay, `differed` when it drew one; no
    `vtol` recorded: `not yet`. A row drawn for a class never seen going out in a stay that does not
    qualify is `not yet` with that line."""
    gone = ctx.vtol_before | vtol_went_out(ctx.rec)
    vs, ev, lines = [], [], []
    for m0, end, cls, opened in stays(ctx.rec):
        m1 = end - 1                          # `end` is the first moment of what came next
        words = [v for v in _during(ctx, ctx.rec.tel.get("vtol"), m0, m1) if v is not None]
        rows = [(m, v) for m, v in [(m0, ctx.page("band.vtol", m0))] + changes(ctx.rec.page.get("band.vtol"), m0, m1)
                if v is not None]
        pilot = "PILOT" in _during(ctx, ctx.rec.tel.get("crew_role"), m0, m1)
        flying = any(ctx.reading("power_engines", m) is True and ctx.reading("landed", m) is False
                     for m in [m0] + [c for n in ("power_engines", "landed") for c, _ in changes(ctx.rec.tel.get(n), m0, m1)])
        if not opened and pilot and words and all(w == "DEPLOYED" for w in words) and flying and cls not in gone:
            tail = "Whether %s has VTOL is the fleet table's fact (root AGENTS.md §11)" % cls
            if rows:
                vs.append({"verdict": "differed"})
                ev.append("%s %s: vtol read DEPLOYED through %.1f min as pilot, powered and off the ground; the page drew "
                          "a VTOL row (%s) at %s. %s" % (ctx.at(m0), cls, (m1 - m0) / 60000, _txt(rows[0][1]), ctx.at(rows[0][0]), tail))
            else:
                vs.append({"verdict": "consistent"})
                ev.append("%s %s: vtol read DEPLOYED through %.1f min as pilot, powered and off the ground; the page drew "
                          "no VTOL row. %s" % (ctx.at(m0), cls, (m1 - m0) / 60000, tail))
        elif rows and cls not in gone:
            lines.append("%s the page drew a VTOL row for %s, never seen going out" % (ctx.at(rows[0][0]), cls))
    if vs:
        return R(roll(vs), ev + lines)
    return R("not yet", lines) if lines else NOT_YET


def u2(ctx):
    hits = [m for m, v in ctx.rec.tel.get("crew_role", ()) if v in ("GUNNER", "CREW")]
    if not hits:
        return NOT_YET
    m = hits[0]
    return R("noted", ["%s crew_role %s: the band %s" % (ctx.at(m), ctx.reading("crew_role", m), "drawn" if ctx.page("band", m + FOLLOW_MS) else "not drawn")])


def u3(ctx):
    hits = [m for m, v in ctx.rec.tel.get("vehicle_type", ()) if v == "GROUND"]
    if not hits:
        return NOT_YET
    m = hits[0]
    # The MODE part is the page's (DESIGN §7.1: `consistent`), read only off a page that can be read
    # then (`page_why`, T272 B2): a stale page or none shows no MODE word either
    mode, why = ctx.page("mode", m + FOLLOW_MS), page_why(ctx, m + FOLLOW_MS)
    dash = R("seen" if why else ("consistent" if mode is None else "differed"),
             ["%s ground vehicle: MODE %s%s" % (ctx.at(m), mode if mode else "dash", (" (%s)" % why) if why else "")])
    stick = None
    spans = [s for s in ctx.rec.axes if s["d"] == "AB6" and not s["cut"] and ctx.reading("vehicle_type", s["m"]) == "GROUND"]
    # A span counts with the vehicle still through it (DESIGN §7.2: the pad drives it, so a move says
    # nothing). "Drives nothing" rests on the speed not changing (T262 R9): speed 0 from the span's
    # start to FRESH_GUARD_MS after its end, §7.2's preconditions over the span (the game in front at
    # its start) and `watch_why` over it.
    def why_not(s):
        return (preconditions(ctx, s["m"], s["end"], s["fg"]) + [watch_why(ctx, s["m"], s["end"])])[0]
    still = [s for s in spans if ctx.reading("speed_mps", s["m"]) == 0
             and not changes(ctx.rec.tel.get("speed_mps"), s["m"], s["end"] + FRESH_GUARD_MS)]
    fair = [s for s in still if why_not(s) is None]
    if fair:
        stick = R("agreed", ["%s the stick moved with the vehicle still: it stayed still" % ctx.at(fair[0]["m"])])
    elif still:
        stick = R("seen", ["%s the stick moved with the vehicle still: %s" % (ctx.at(still[0]["m"]), why_not(still[0]))])
    elif spans:
        stick = R("seen", ["the stick moved only while the vehicle moved (the pad drives it)"])
    return _parts(mode=dash, stick=stick)


def _capture_item(ctx, presses, text, ask):
    if not presses:
        return NOT_YET
    p = presses[0]
    return R("seen", ["%s %s %d in %s (%s)" % (ctx.at(p["m"]), p["d"], p["b"], _cls(ctx, p["m"]) or "class not known", text)],
             ask=ask % ctx.at(p["m"]), at=p["m"])


# U4's presses (review T488 N5). The ALT key's Request Landing is what docks the Liberator at a station
# (it reserves a docking tube); the AP tap's docking request is off the rig (root reference/ISSUES.md
# item 35). It fires on the press since the load of 6:33:27 PM on 2026-12-08 (Game.log's
# `MOZA.xml loaded` at 2026-12-09T02:33:27.184Z [seen]). Before that load the key held it on the stock
# tap, which fires only on a release inside 0.25 s, beside Request Cargo Loading on a 0.25 s hold (root
# AGENTS.md §2.3): a press of 0.25 s or longer then was the cargo request, and one with no release
# recorded cannot be told. The load is a moment of the PC's clock, as Game.log's times are, so it is
# compared with the press's wall time (`rec.wall`), not the recording's own clock.
ALT_ON_PRESS_MS = 1796783607184      # 2026-12-09T02:33:27.184Z, the load
ALT_TAP_MS = 250                     # before the load, a press this long or longer was the cargo hold


def _alt_landed(ctx, p):
    """True when this press of ALT fired Request Landing: any press since the load, and before it a
    press released inside the stock tap's 0.25 s."""
    if ctx.rec.wall(p["m"]) >= ALT_ON_PRESS_MS:
        return True
    return p["hold"] is not None and p["hold"] < ALT_TAP_MS


def u4(ctx):
    ps = [p for p in ctx.presses("MTQ", 8) if "Liberator" in _cls(ctx, p["m"]) and _alt_landed(ctx, p)]
    return _capture_item(ctx, ps, "a press of ALT", "At %s you pressed ALT in the Liberator: did it get a docking tube and dock?")


def u5(ctx):
    ps = [p for p in ctx.presses("AB6", 2) if (p["hold"] or 0) >= 500]
    if not ps:
        return NOT_YET
    return R("seen", ["%s AB6 2 held %d ms" % (ctx.at(p["m"]), p["hold"]) for p in ps[:3]],
             ask="With missiles fitted, did holding the missile button ever do something a tap didn't?")


def _salvage(ctx, p):
    return knob_at(ctx, p["m"]) == 21


def u6(ctx):
    ps = [p for p in ctx.rec.presses if _salvage(ctx, p) and not (p["d"] == "MTQ" and p["b"] in KNOB)]
    return _capture_item(ctx, ps, "in Salvage", "At %s you used the salvage controls (knob 5): did the right hat bank, A2/A3 "
                                               "fire and the scan list do what the card says?")


def u7(ctx):
    ps = [p for p in ctx.presses("AB6", 24) if _salvage(ctx, p) and "Hyun" in _cls(ctx, p["m"]).replace("ū", "u")]
    return _capture_item(ctx, ps, "rocker center in Salvage", "At %s you pressed the rocker center in Salvage in the Hyun: "
                                                             "did the structural field change mode?")


def u8(ctx):
    ps = [p for p in ctx.presses("AB6", (17, 19)) if _salvage(ctx, p) and "Golem_OX" in _cls(ctx, p["m"])]
    return _capture_item(ctx, ps, "lower hat in Salvage", "At %s you pressed the lower hat in Salvage in the Golem OX: "
                                                         "did the tractor beam's load move?")


def u9(ctx):
    ps = ctx.presses("MTQ", 1)
    if not ps:
        return NOT_YET
    return R("seen", ["%s MTQ 1 held %s ms" % (ctx.at(p["m"]), p["hold"]) for p in ps[:3]],
             ask="When you jettisoned with A1, did a quick brush ever dump anything?")


def u10(ctx):
    ps = [p for p in ctx.presses("MTQ", WPN_HAT) if any(s in _cls(ctx, p["m"]) for s in ("Perseus", "Ironclad", "Corsair"))]
    if not ps:
        return NOT_YET
    p = ps[0]
    return R("seen", ["%s MTQ %d in %s, crew_role %s" % (ctx.at(p["m"]), p["b"], _cls(ctx, p["m"]), ctx.reading("crew_role", p["m"]))],
             ask="At %s you pressed the WPN hat in the %s: did the shield faces rise?" % (ctx.at(p["m"]), _cls(ctx, p["m"])), at=p["m"])


def u11(ctx):
    starts = [x for x in _svc(ctx, "service started") if x["m"] > 0]
    if not starts:
        return NOT_YET
    x = starts[0]
    opened = [w for w in _svc(ctx, "window opened") if w["m"] >= x["m"]]
    acts = _svc(ctx, "actions")
    ok = x.get("fg") == "game" and not opened and bool(acts)
    return R("agreed" if ok else ("differed" if opened else "seen"),
             ["%s service started with %s in front; window opened %s; actions %s" % (
                 ctx.at(x["m"]), x.get("fg"), "yes" if opened else "no", ("%s ms" % acts[0].get("took_ms")) if acts else "not timed")])


def u12(ctx):
    """Quit while the panel works (T452 PLAN §7, ruling 2): since TL-12 the window closes with the launcher
    whether the terminal is in use or not, so that is what this item checks. In order, the first that fits:
    a hold on the launcher's close (`_launcher_hold`: a `window close held` mark 0 to QUIT_WINDOW_MS after a
    `launcher gone` mark, no launcher ask between) is `differed`, as a recording from before T447 reads;
    else the first launcher ask made with the terminal in use (`in_use` true, read by key) is `agreed`
    when a `window closed` mark follows it and `seen` when none does; else not yet."""
    for g in _svc(ctx, "launcher gone"):
        h = _launcher_hold(ctx, g)
        if h is not None:
            return R("differed", ["%s close held %d ms after the launcher was seen gone: the launcher's close was held"
                                  % (ctx.at(h["m"]), h["m"] - g["m"])])
    asked = next((x for x in _svc(ctx, "window close asked") if _launcher_ask(x) and x.get("in_use") is True), None)
    if asked is None:
        return NOT_YET
    done = [x for x in _svc(ctx, "window closed") if x["m"] >= asked["m"]]
    if not done:
        return R("seen", ["%s close asked with the terminal in use; no closed mark" % ctx.at(asked["m"])])
    return R("agreed", ["%s close asked with the terminal in use; closed at %s" % (ctx.at(asked["m"]), ctx.at(done[0]["m"]))])


def u13(ctx):
    acc = [e for e in ctx.log if e["kind"] == "contract_accepted"]
    if not acc:
        return NOT_YET
    return R("seen", ["%s contract accepted (%d contract events in the log); the log's own checks are read with `timeline`"
                      % (ctx.at(acc[0]["m"]), sum(1 for e in ctx.log if e["kind"].startswith(("contract_", "objective_"))
                                                 and e["kind"] != "objective_upserted"))])   # the count as before part R


# ---------------------------------------------------------------------------- the MODE cell test (13)

def m1(ctx):
    ps = ctx.presses("MTQ", 19)
    if not ps:
        return NOT_YET
    # T272 B1: judged only off a page that can be read then. Never `differed` (the lead, T272's confirming
    # round): the MODE rule shows "?" by design (another window in front, a seat whose mode lists are
    # open, some detents in NAV) and a seat may refuse Scan, so a word other than SCN is `seen`, the word
    # in the evidence; a `differed` would need the operator rule's expected word.
    vs, ev = [], []
    for p in ps:
        t = moment_after(ctx, p)
        word, why = ctx.page("op", t), page_why(ctx, t)
        if why is None and word != "SCN":
            why = "the dashboard showed %s, not SCN: only the operator rule's own word could say which is right" % word
        v = "seen" if why else "agreed"
        vs.append({"verdict": v})
        ev.append("%s knob 3 (Scan): MODE operator %s%s" % (ctx.at(p["m"]), word, (", seen (%s)" % why) if why else ""))
    return R(roll(vs), ev)


def _toggle_from(ctx, words, knob_msl=False):
    hits = []
    for p in ctx.presses("AB6", 4):
        rule = next((r for r in ctx.rec.rules if r.get("seq") == p["seq"]), None)
        before = (rule.get("op") or [None])[0] if rule and isinstance(rule.get("op"), list) else None
        if before in words and (not knob_msl or knob_at(ctx, p["m"]) == 18):
            hits.append((p, before))
    if not hits:
        return NOT_YET
    p, before = hits[0]
    word = word_after(ctx, p)
    return R("seen", ["%s toggle from %s, the dashboard showed %s" % (ctx.at(p["m"]), before, word)],
             ask="At %s you pressed the stick's toggle in %s: what did the HUD show?" % (ctx.at(p["m"]), before), at=p["m"])


def m2(ctx):
    return _toggle_from(ctx, ("GUN", "SCN"))


def m3(ctx):
    return _toggle_from(ctx, ("MSL",))


def m4(ctx):
    return _toggle_from(ctx, ("MINE",))


def m5(ctx):
    return _toggle_from(ctx, ("MSL",), knob_msl=True)


def m6(ctx):
    ps = [p for p in ctx.presses("MTQ", 21) if _cls(ctx, p["m"]).startswith("DRAK_Golem") and "OX" not in _cls(ctx, p["m"])]
    return _capture_item(ctx, ps, "knob 5", "At %s you turned the knob to 5 (Salvage) in the Golem: did the HUD refuse it?")


def flips(ctx):
    """T262 R6: the master flips by the readings, [{"m", "start", "a", "b", "judged", "explained"}]. A
    flip is the word going from one of SCM, NAV to the other; a spell of no word between them is part of
    the flip when shorter than FLIP_NONE_MS (`m` when the new word shows, `start` when the old one
    ended), and a longer one leaves it not judged. A flip is judged only when, from WATCH_MS before
    `start` to `m`, the page was fresh with the band drawn, the recording unbroken and the pilot seated;
    a judged flip is explained by a NAV key press (`js2_button5`) from WINDOW_MS before `start` to `m`."""
    out, last, ended = [], None, None
    navs = ctx.presses("MTQ", 5)
    for m, w in ctx.master:
        if w not in MASTER:
            if last is not None and ended is None:
                ended = m
            continue
        if last is not None and w != last:
            start = m if ended is None else ended
            lo = start - WATCH_MS
            judged = m - start < FLIP_NONE_MS and watch_why(ctx, lo, m - FRESH_GUARD_MS) is None and \
                all(r == "PILOT" for r in _during(ctx, ctx.rec.tel.get("crew_role"), lo, m)) and \
                all(v is True for v in _during(ctx, ctx.rec.tel.get("in_vehicle"), lo, m))
            out.append({"m": m, "start": start, "a": last, "b": w, "judged": judged,
                        "explained": any(start - WINDOW_MS <= p["m"] <= m for p in navs)})
        last, ended = w, None
    return out


def _flips(ctx):
    return [(f["m"], f["a"], f["b"]) for f in flips(ctx)]


def m7(ctx):
    for m, a, b in _flips(ctx):
        if a == "SCM" and ctx.page("op", m - 1) == "MSL":
            return R("seen", ["%s MSL then NAV" % ctx.at(m)], ask="At %s you switched to NAV with Missile on: what operator mode did the HUD show after?" % ctx.at(m), at=m)
    return NOT_YET


def m8(ctx):
    ps = [p for p in ctx.presses("MTQ", 17) + ctx.presses("AB6", 4) if ctx.reading("master", p["m"] - 1) == "NAV"]
    return _capture_item(ctx, sorted(ps, key=lambda p: p["m"]), "in NAV", "At %s you pressed knob 1 or the stick's toggle in NAV: did the HUD refuse it?")


def _flip_item(ctx, a, b):
    hits = [f for f in _flips(ctx) if f[1] == a and f[2] == b]
    if not hits:
        return NOT_YET
    m = hits[0][0]
    return R("seen", ["%s %s to %s, MODE %s" % (ctx.at(m), a, b, ctx.page("mode", m + FOLLOW_MS))],
             ask="At %s you switched from %s to %s: which operator mode did the HUD keep?" % (ctx.at(m), a, b), at=m)


def m9(ctx):
    return _flip_item(ctx, "NAV", "SCM")


def m10(ctx):
    return _flip_item(ctx, "SCM", "NAV")


def _knob_moves(ctx):
    """[(m_from, a, m_to, b, judged)]: each move of the knob from one known position to another (its
    `held` positions and its presses, in order). A move is judged when the recording watched the knob
    between the two (`_blind` false) and it ends on a press: a `held` line gives a position to compare
    from, never a move to (it follows a `found`: T262 R7)."""
    seq = []
    for h in ctx.rec.held:
        if h.get("d") == "MTQ":
            seq += [(h["m"], 0, b) for b in (h.get("b") or ()) if b in KNOB]
    seq += [(p["m"], 1, p["b"]) for p in ctx.rec.presses if p["d"] == "MTQ" and p["b"] in KNOB]
    seq.sort()
    return [(m0, a, m, b, bool(press) and not _blind(ctx, m0, m)) for (m0, _, a), (m, press, b) in zip(seq, seq[1:]) if a != b]


def _blind(ctx, lo, hi):
    """True when the reader could not see the MTQ from `lo` to `hi`: it was lost or found again, or
    lines were dropped (a turn in that stretch is not a skip the reader made)."""
    return any(lo < x["m"] <= hi for x in ctx.rec.lost + ctx.rec.found if x.get("d") == "MTQ") or \
        any(lo < x["m"] <= hi + DROP_SLACK_MS for x in ctx.rec.drops) or \
        any(u["d"] == "MTQ" and u["b"] in KNOB and u["m"] <= hi and (u["end"] is None or u["end"] >= lo)
            for u in ctx.rec.mutes)


def knob_skips(ctx):
    """The judged knob moves that passed a detent with none recorded between: [(m, a, b)]."""
    return [(m, a, b) for m0, a, m, b, judged in _knob_moves(ctx) if judged and abs(b - a) > 1]


def knob_unjudged(ctx):
    """The knob moves not judged (across a loss, dropped lines, a mute, or to a `held` position)."""
    return [(m, a, b) for m0, a, m, b, judged in _knob_moves(ctx) if not judged]


def unexplained_flips(ctx):
    """The judged master flips with no NAV key press: [(m, a, b)] (T262 R6)."""
    return [(f["m"], f["a"], f["b"]) for f in flips(ctx) if f["judged"] and not f["explained"]]


def flips_unjudged(ctx):
    return [(f["m"], f["a"], f["b"]) for f in flips(ctx) if not f["judged"]]


def m11(ctx):
    """MODE step 11 (T262 R7, round 2): at least one judged knob move and no skip: `agreed`; no judged
    move: `not yet`; a skip: `seen` while KNOB_SKIP_CONFIRMED is False, then `differed`."""
    moves = _knob_moves(ctx)
    skips = knob_skips(ctx)
    ev = ["%s knob %d to %d with no detent between" % (ctx.at(m), a - 16, b - 16) for m, a, b in skips]
    ev += ["%s knob %d to %d across a device loss, dropped lines, a mute or a held position: not judged"
           % (ctx.at(m), a - 16, b - 16) for m, a, b in knob_unjudged(ctx)]
    judged = [x for x in moves if x[4]]
    if not judged:
        return R("not yet", ev) if ev else NOT_YET
    if not skips:
        return R("agreed", ["%d knob move%s judged, none skipped a detent" % (len(judged), "s"[:len(judged) != 1])] + ev)
    if KNOB_SKIP_CONFIRMED:
        return R("differed", ev)
    return R("seen", ev + ["the skip rule is unconfirmed [verify]: it would give differed"])


def m12(ctx):
    """MODE step 12 (T262 R6): never `differed` (a missed NAV press and the keyboard look the same).
    No judged flip: `not yet`; every judged flip explained: `agreed`; one unexplained: `seen`, asked."""
    fl = flips(ctx)
    judged = [f for f in fl if f["judged"]]
    ev = ["%s master flip after a gap in the readings: not judged" % ctx.at(f["m"]) for f in fl if not f["judged"]]
    if not judged:
        return R("not yet", ev) if ev else NOT_YET
    odd = [f for f in judged if not f["explained"]]
    if not odd:
        return R("agreed", ["%d master flip%s, each with its NAV key press" % (len(judged), "s"[:len(judged) != 1])] + ev)
    m = odd[0]["m"]
    return R("seen", ["%s master %s to %s with no NAV key press recorded in the 3 s before" % (ctx.at(f["m"]), f["a"], f["b"])
                      for f in odd] + ev,
             ask="At %s the master mode switched with no NAV key press recorded: did you switch it from the keyboard?" % ctx.at(m),
             at=m)


def m13(ctx):
    cl = ctx.rec.page.get("clients", ())
    rec_ = [m for (m0, a), (m, b) in zip(cl, cl[1:]) if isinstance(a, int) and isinstance(b, int) and b > a]
    if not rec_:
        return NOT_YET
    m = rec_[0]
    return R("seen", ["%s a page reconnected: MODE %s before, %s after" % (ctx.at(m), ctx.page("mode", m - 1), ctx.page("mode", m))],
             ask="(only if a capture or you report a wrong word) Did a refresh of the dashboard ever change the MODE word?")


# ---------------------------------------------------------------------------- checks K1 to K7 (stage RC1, part R)
#
# The check table: each comes up at a log entry (recordread.LOG_FIELDS,
# its facts read from the state at that entry) and compares the page's projection (the `page` lines'
# keys of stage RC1) within K_MS of the recording's clock after the entry's moment. Not judged (`not
# yet`): a window the recording did not observe whole (`unseen`: it ends inside the window, or lines
# were dropped there; review T591 F1), a moment with no page line yet, no page open (`clients` not a
# positive whole number) or the readouts stale (`stale` true), at the moment or at any change through
# the window (`k_why`). Counts
# moved by entries less than K_MS apart are judged together (`_clusters`): the page's count after the
# last of them against the count before the first plus their moves, so two accepts in one poll are
# not read as one count missed. A recording whose page lines never held the key a check reads (one
# from before stage RC1; a key always null is not kept as a series either) is `not yet` for that check.
# The evidence names times and counts only.

K_MS = 5000                          # "within 5 s"
K_REWARD_MS = 60_000                 # check K5's noted line: a reward line this soon after
MANIFEST_ROWS = 16                   # views.MAX_MANIFEST_STOPS: past it the rows can hide a done stop
END_LINES = {"notice": "the notice", "end_mission": "the <EndMission> line", "push": "the push", "left": "the player-left line"}
END_KINDS = ("contract_complete", "contract_failed", "contract_withdrawn", "mission_ended", "mission_ended_push",
             "mission_left")
ABOVE_BOUGHT = ("no_game", "menu", "downed", "travel", "leg", "sell", "contracts", "contract", "ship", "operator",
                "sold_here", "refinery_here")    # rules.RULES above `bought` (check K6)


def _whole(v):
    return isinstance(v, int) and not isinstance(v, bool)


def k_why(ctx, m0, m1):
    """Why checks K1 to K7 cannot read the page from `m0` to `m1` (None when they can): first `unseen`, as
    the older checks ask it (the recording ends inside the window, or lines were dropped there: review
    T591 F1), then no page line yet, no page open or the page stale."""
    why = unseen(ctx, m0, m1)
    if why:
        return why
    page = ctx.rec.page
    if not any(s and s[0][0] <= m0 for s in page.values()):
        return "no page line yet"
    ms = [m0] + [m for m, _ in changes(page.get("clients"), m0, m1)] + [m for m, _ in changes(page.get("stale"), m0, m1)]
    for m in ms:
        c = value_at(page.get("clients"), m)
        if not (_whole(c) and c > 0):
            return "no page open at %s" % ctx.at(m)
        if value_at(page.get("stale"), m) is True:
            return "the page was stale at %s" % ctx.at(m)
    return None


def _clusters(moves):
    """[(m, move, entry)] in groups whose members are each at most K_MS after the one before."""
    out = []
    for mv in sorted(moves, key=lambda x: x[0]):
        if out and mv[0] - out[-1][-1][0] <= K_MS:
            out[-1].append(mv)
        else:
            out.append([mv])
    return out


def _nth(v, idx):
    if idx is None:
        return v if _whole(v) else None
    return v[idx] if isinstance(v, list) and len(v) > idx and _whole(v[idx]) else None


def _after(ctx, key, idx, m0, m1):
    """The numbers the page's `key` read from just after `m0` to `m1`: each change, else the value held."""
    s = ctx.rec.page.get(key)
    vals = [v for _, v in changes(s, m0, m1)] or [value_at(s, m1)]
    return [n for n in (_nth(v, idx) for v in vals) if n is not None]


def _count(ctx, key, idx, cl, what):
    """One cluster against the page's count: (verdict, evidence line), or None when the page could not
    be read through it. `noted` when there was no count before or none after (the view drew none)."""
    m0, m1 = cl[0][0], cl[-1][0] + K_MS
    if k_why(ctx, m0 - 1, m1):
        return None
    before = _nth(value_at(ctx.rec.page.get(key), m0 - 1), idx)
    after = _after(ctx, key, idx, m0 - 1, m1)
    move = sum(d for _, d, _ in cl)
    head = "%s %s%s: %s %s before" % (ctx.at(m0), what, (" (%d entries within 5 s)" % len(cl)) if len(cl) > 1 else "",
                                      key, "-" if before is None else before)
    if before is None or not after:
        return "noted", "%s, %s within 5 s: not judged" % (head, " ".join(str(n) for n in after) or "-")
    want = before + move
    ok = want in after
    return ("agreed" if ok else "differed"), "%s, %s within 5 s (%d wanted)" % (head, " ".join(str(n) for n in after), want)


def _judged(res):
    return R(roll([{"verdict": v} for v, _ in res]), [line for _, line in res]) if res else NOT_YET


def _held_moves(ctx):
    acc = [(e["m"], 1, e) for e in ctx.log if e["kind"] == "contract_accepted" and e.get("new") is True]
    end = [(e["m"], -1, e) for e in ctx.log if e["kind"] in END_KINDS and e.get("ends") is True]
    return _clusters(acc + end)


def k1(ctx):
    """Check K1: a contract accepted (`new`: the active count rose) raises the page's `held` by one within
    5 s. `noted` when `held` was null before; an accept and an end within 5 s are not judged one by one."""
    if "held" not in ctx.rec.page:
        return NOT_YET
    res = []
    for cl in _held_moves(ctx):
        if not any(d > 0 for _, d, _ in cl):
            continue
        if any(d < 0 for _, d, _ in cl):
            if not k_why(ctx, cl[0][0] - 1, cl[-1][0] + K_MS):
                res.append(("noted", "%s a contract accepted and one ended within 5 s: not judged" % ctx.at(cl[0][0])))
            continue
        r = _count(ctx, "held", None, cl, "contract accepted")
        if r:
            res.append(r)
    return _judged(res)


def k2(ctx):
    """Check K2: a contract's end (the line that ended it, `ends`) lowers `held` by one within 5 s and, on
    the tracker, its newest ended row reads the end's word. A `noted` line says which end lines came for
    that contract (`lines`: the notice, the <EndMission> line, the push). The word is judged on a change
    (review T591 S4): a word that did not change and already read the end's word (an earlier end's) is
    `noted`, not judged, since a page line repeating a value writes nothing."""
    if "held" not in ctx.rec.page:
        return NOT_YET
    res = []
    for cl in _held_moves(ctx):
        ends = [e for _, d, e in cl if d < 0]
        if not ends:
            continue
        m0, m1 = cl[0][0], cl[-1][0] + K_MS
        if k_why(ctx, m0 - 1, m1):
            continue
        for e in ends:
            res.append(("noted", "%s a contract ended (%s): end lines %s" % (
                ctx.at(e["m"]), e.get("end") or "-",
                " and ".join(END_LINES.get(x, "another") for x in e.get("lines") or ()) or "none recorded")))
        if any(d > 0 for _, d, _ in cl):
            res.append(("noted", "%s a contract accepted and one ended within 5 s: not judged" % ctx.at(m0)))
            continue
        r = _count(ctx, "held", None, cl, "contract ended")
        if r:
            res.append(r)
        views = _during(ctx, ctx.rec.page.get("view"), m0 - 1, m1)
        if "contracts" in views and len(ends) == 1 and ends[0].get("end"):
            words = [v for v in _during(ctx, ctx.rec.page.get("ended"), m0 - 1, m1)[1:] if v is not None]
            if not words and value_at(ctx.rec.page.get("ended"), m1) == ends[0]["end"]:
                res.append(("noted", "%s the tracker's newest ended row: %s, unchanged, an earlier end's word: "
                                     "not judged" % (ctx.at(m0), _txt(ends[0]["end"]))))
                continue
            words = words or [value_at(ctx.rec.page.get("ended"), m1)]
            ok = ends[0]["end"] in words
            res.append(("agreed" if ok else "differed", "%s the tracker's newest ended row: %s (%s wanted)" % (
                ctx.at(m0), " ".join(_txt(w) for w in words), ends[0]["end"])))
    return _judged(res)


def _done_moves(ctx, cargo=False):
    """The entries that raised a contract's done count: a completed push that completed an open objective
    (`notice` open) and an objective complete notice that did (`up`); with `cargo`, a cargo contract's only."""
    return [(e["m"], 1, e) for e in ctx.log
            if (not cargo or e.get("cargo") is True) and (
                (e["kind"] == "objective_upserted" and e.get("state") == "completed" and e.get("notice") == "open")
                or (e["kind"] == "objective_complete" and e.get("up") is True))]


def k3(ctx):
    """Check K3: an objective push with the completed state, for an objective a notice named and still open,
    raises the drawn block's done count (`obj`'s first number) within 5 s; judged only with one contract
    held (with more, the drawn block may be another's). A push no notice named, or one for an objective
    already complete, is `noted`."""
    if "obj" not in ctx.rec.page:
        return NOT_YET
    res = []
    pushes = [e for e in ctx.log if e["kind"] == "objective_upserted" and e.get("state") == "completed"]
    for e in pushes:
        if e.get("notice") != "open" and not k_why(ctx, e["m"] - 1, e["m"] + K_MS):
            res.append(("noted", "%s an objective push (completed) %s" % (
                ctx.at(e["m"]), "no notice named" if e.get("notice") == "none" else "for an objective already complete")))
    for cl in _clusters(_done_moves(ctx)):
        if not any(x["kind"] == "objective_upserted" for _, _, x in cl):
            continue
        m0, m1 = cl[0][0], cl[-1][0] + K_MS
        if k_why(ctx, m0 - 1, m1):
            continue
        held = [h for h in _during(ctx, ctx.rec.page.get("held"), m0 - 1, m1)]
        if any(h != 1 for h in held):
            res.append(("noted", "%s an objective push (completed): held %s, the drawn block may be another "
                                 "contract's: not judged" % (ctx.at(m0), " ".join(_txt(h) for h in held))))
            continue
        r = _count(ctx, "obj", 0, cl, "an objective push (completed)")
        if r:
            res.append(r)
    return _judged(res)


def k4(ctx):
    """Check K4: a vehicle destroyed by the user (`by_user`, the tally's own test) raises Combat's tally
    within 5 s: its destroyed count for a line to level 2, its crippled count for a line to level 1 (not
    judged with a destroying line within 5 s). A `noted` line gives each line's reason word."""
    if "tally" not in ctx.rec.page:
        return NOT_YET
    res = []
    kills = [e for e in ctx.log if e["kind"] == "vehicle_destroyed" and e.get("by_user") is True]
    for e in kills:
        if not k_why(ctx, e["m"] - 1, e["m"] + K_MS):
            res.append(("noted", "%s a vehicle %s by you: reason %s" % (
                ctx.at(e["m"]), "destroyed" if (e.get("level") or 0) >= 2 else "crippled", e.get("reason") or "-")))
    dest = [(e["m"], 1, e) for e in kills if _whole(e.get("level")) and e["level"] >= 2]
    crip = [(e["m"], 1, e) for e in kills if e.get("level") == 1]
    for cl in _clusters(dest):
        r = _count(ctx, "tally", 0, cl, "destroyed by you")
        if r:
            res.append(r)
    for cl in _clusters(crip):
        if any(abs(m - c[0]) <= K_MS for m, _, _ in dest for c in cl):
            continue
        r = _count(ctx, "tally", 1, cl, "crippled by you")
        if r:
            res.append(r)
    return _judged(res)


def k5(ctx):
    """Check K5: an objective complete notice on a cargo contract (`cargo`) raises Cargo's manifest done
    stops (`manifest`'s third number) within 5 s, counted with the push that completed it first: a notice
    with `up` false logged within K_MS after a cargo push that completed an open objective joins that
    push's group, moving nothing itself (review T591 F2; the entries carry no id, so the time ties them
    [inferred]). Not judged when the notice completed nothing (a push did, more than 5 s before), and
    `noted` rather than `differed` when the stop rows moved or may be cut (MANIFEST_ROWS). `noted` lines
    (S7, S8): whether a reward line followed within K_REWARD_MS, and the stops counted before and after."""
    if "manifest" not in ctx.rec.page:
        return NOT_YET
    res = []
    notices = [e for e in ctx.log if e["kind"] == "objective_complete" and e.get("cargo") is True]
    if not notices:
        return NOT_YET
    moves = _done_moves(ctx, cargo=True)
    pushes = [m for m, _, x in moves if x["kind"] == "objective_upserted"]
    late = [(e["m"], 0, e) for e in notices if e.get("up") is False and any(p <= e["m"] <= p + K_MS for p in pushes)]
    for cl in _clusters(moves + late):
        mine = [x for _, _, x in cl if x["kind"] == "objective_complete"]
        if not mine:
            continue
        m0, m1 = cl[0][0], cl[-1][0] + K_MS
        if k_why(ctx, m0 - 1, m1):
            continue
        stops = [_nth(v, 1) for v in _during(ctx, ctx.rec.page.get("manifest"), m0 - 1, m1)]
        reward = any(x["kind"] == "reward" and m0 <= x["m"] <= m0 + K_REWARD_MS for x in ctx.log)
        res.append(("noted", "%s a cargo objective complete: stops %s before, %s after; a reward line %s" % (
            ctx.at(m0), _txt(stops[0]), _txt(stops[-1]), "followed" if reward else "did not follow within 60 s")))
        r = _count(ctx, "manifest", 2, cl, "a cargo objective complete")
        if r and r[0] == "differed" and (len(set(stops)) > 1 or any(_whole(s) and s > MANIFEST_ROWS for s in stops)):
            r = ("noted", r[1] + ": the stop rows moved or may be cut, not judged")
        if r:
            res.append(r)
    for e in notices:
        if e.get("up") is False and not any(x["m"] <= e["m"] <= x["m"] + K_MS for x in (y for _, _, y in moves)):
            if not k_why(ctx, e["m"] - 1, e["m"] + K_MS):
                res.append(("noted", "%s a cargo objective complete that completed nothing new: not judged" % ctx.at(e["m"])))
    return _judged(res)


def k6(ctx):
    """Check K6: a commodity buy with no contract held (`held` 0 or null) and no plan run (`run` false)
    shows Cargo by rule `bought` within 5 s. `not yet` with a plan run current or a view picked by hand
    (`picked`). A recording with no `run` at all (from before part R) is `not yet`; a `run` null at the
    buy (a board with no plan): the rule before it says a run (`leg`, `sell`: not yet); any other is
    `noted` unless the page agreed. `noted` too when a rule
    above `bought` (ABOVE_BOUGHT) held the view after the buy: only `else` there can be `differed`."""
    if "run" not in ctx.rec.page:
        return NOT_YET
    res = []
    for e in (x for x in ctx.log if x["kind"] == "commodity_buy"):
        m0, m1 = e["m"] - 1, e["m"] + K_MS
        if k_why(ctx, m0, m1):
            continue
        held, run, rule = ctx.page("held", m0), ctx.page("run", m0), ctx.page("rule", m0)
        if held not in (0, None) or run is True or (run is None and rule in ("leg", "sell")):
            continue
        if any(v is True for v in _during(ctx, ctx.rec.page.get("picked"), m0, m1)):
            continue
        ms = sorted({m0} | {m for m, _ in changes(ctx.rec.page.get("view"), m0, m1)} |
                    {m for m, _ in changes(ctx.rec.page.get("rule"), m0, m1)})
        seen = [(ctx.page("view", m), ctx.page("rule", m)) for m in ms if m > m0] or [(ctx.page("view", m1), ctx.page("rule", m1))]
        line = "%s a commodity buy (held %s, plan run %s): the page showed %s" % (
            ctx.at(e["m"]), _txt(held), "not recorded" if run is None else "none",
            ", then ".join("%s by %s" % (_txt(v), _txt(r)) for v, r in seen))
        if ("cargo", "bought") in seen:
            res.append(("agreed", line))
        elif run is None or any(r in ABOVE_BOUGHT for _, r in seen) or seen[-1][1] != "else":
            res.append(("noted", line + ": not judged"))
        else:
            res.append(("differed", line))
    return _judged(res)


LEAD_VIEWS = ("now", "mission", "contracts")          # views.leading_contract, the tracker's first row (check K7)
OWN_VIEWS = ("mining", "salvage", "combat", "cargo")   # views.own_contract: the leading one only of their kind


def _pin_read(ctx, m, seen):
    """Check K7 (review T591 F3a): (m, `pinned` at `m`, whether the block drawn at `m` is the pinned
    contract's). Now, Mission and the tracker draw the leading contract, the pinned one while its pin
    stands (views.leading_contract, views._held_order); Mining, Salvage, Combat and Cargo draw it only when
    it is of their kind, else the newest contract of that kind (views.own_contract). So there the block is
    known to be the pinned one only in a view where `pinned` read true in the watch (`seen`: the leading
    contract is the same one all through it) or with one contract held (`held` 1). A true reading is."""
    v, view = ctx.page("pinned", m), ctx.page("view", m)
    return m, v, v is True or view in LEAD_VIEWS or (view in OWN_VIEWS and (view in seen or ctx.page("held", m) == 1))


def _pin_moments(ctx, lo, hi):
    """Check K7: each change of `pinned`, `view` or `held` with lo < m <= hi, in order."""
    page = ctx.rec.page
    return sorted({m for k in ("pinned", "view", "held") for m, _ in changes(page.get(k), lo, hi)})


def k7(ctx):
    """Check K7: a `pin set` mark is followed by `pinned` true within 5 s, and `pinned` is not false at any
    later page line (with a page open) until a contract's end (`ends`), a `pin cleared` or another `pin
    set` mark. A null `pinned` (no contract block drawn) is no answer: `noted` when it never read true.
    Only the pinned contract's own block is read (review T591 F3a, `_pin_read`): a block that may be
    another contract's is no answer either way. A contract's end from K_MS before the pin set on: a false
    reading from K_MS before that end on is the end's, no verdict (F3b; the slack is K_MS, the window every
    K check gives a log moment and the page). The watch also stops DROP_SLACK_MS before a `drop` line
    (F1: the lines dropped before it may have held a false), and it starts at the first true reading
    (T596: a false after it inside the 5 s was missed)."""
    if "pinned" not in ctx.rec.page:
        return NOT_YET
    res = []
    marks = sorted(_svc(ctx, "pin set") + _svc(ctx, "pin cleared"), key=lambda x: x["m"])
    ends = sorted(e["m"] for e in ctx.log if e["kind"] in END_KINDS and e.get("ends") is True)
    for x in (y for y in marks if y.get("what") == "pin set"):
        m0, m1 = x["m"] - 1, x["m"] + K_MS
        if k_why(ctx, m0, m1):
            continue
        end = next((m for m in ends if m > x["m"] - K_MS), None)
        cut = None if end is None else end - K_MS          # a false at or after this is the end's (F3b)
        stop = min([y["m"] for y in marks if y["m"] > x["m"]] + [m for m in ends if m > x["m"]] + [ctx.rec.last_m + 1])
        gap = next((d["m"] - DROP_SLACK_MS for d in ctx.rec.drops if d["m"] > m1), None)
        until = stop if gap is None else min(stop, gap)
        seen = {ctx.page("view", m) for m in _pin_moments(ctx, m0, until - 1) + ([m1] if m1 < until else [])
                if ctx.page("pinned", m) is True}
        first = [_pin_read(ctx, m, seen) for m in _pin_moments(ctx, m0, m1)] or [_pin_read(ctx, m1, seen)]
        vals = [v for _, v, _ in first]
        if True not in vals:
            line = "%s pin set: pinned %s within 5 s" % (ctx.at(x["m"]), " ".join(_txt(v) for v in vals))
            false = [(m, ok) for m, v, ok in first if v is False]
            if any(ok and (cut is None or m < cut) for m, ok in false):
                res.append(("differed", line))
            elif any(ok for _, ok in false):
                res.append(("noted", line + ", from 5 s before a contract's end at %s: not judged" % ctx.at(end)))
            elif false:
                res.append(("noted", line + ", on a view that may show another contract (%s): not judged" % " ".join(
                    sorted({_txt(ctx.page("view", m)) for m, _ in false}))))
            else:
                res.append(("noted", line))
            continue
        t1 = next(m for m, v, _ in first if v is True)
        bad = [m for m, v, ok in (_pin_read(ctx, m, seen) for m in _pin_moments(ctx, t1, until - 1))
               if v is False and ok and (cut is None or m < cut) and not k_why(ctx, m, m)]
        if bad:
            res.append(("differed", "%s pin set: pinned true, then false at %s before any end or clear" % (
                ctx.at(x["m"]), ctx.at(bad[0]))))
            continue
        if cut is not None and cut < until:
            kept = "5 s before a contract's end at %s" % ctx.at(end)
        elif gap is not None and gap < stop:
            kept = "%s, where lines were dropped" % ctx.at(gap)
        else:
            kept = ctx.at(stop) if stop <= ctx.rec.last_m else "the recording's end"
        res.append(("agreed", "%s pin set: pinned true within 5 s and kept until %s" % (ctx.at(x["m"]), kept)))
    return _judged(res)


# ---------------------------------------------------------------------------- checks K8 to K15 (stage RC2)
#
# Five gather evidence and answer `noted` only,
# whatever they see (K8, K9, K13, K14, K15: they settle nothing by themselves, and no constant of scdash/
# changes on them); three compare the page with the log (K10, K11, K12). Their facts are recordread's
# K_FIELDS, in the checks' log only, and K9's namings (`ctx.again`). Each moment is judged, or noted, only
# when `k_why` passes over its window (the recording observed it whole and a page was open and fresh),
# else it is `not yet`, never "differed". The evidence holds times, counts, durations, class names from
# the game's records and the board's own words: never a mission id, a title, a handle, an amount or a place.

K10_MS = 3000                        # check K10: the view by rule `operator` "within 3 s"
K15_MS = 180_000                     # check K15: the 3 minutes after a ship channel's notice
ABOVE_CONTRACTS = ("no_game", "menu", "downed", "travel", "leg", "sell")      # rules.RULES above `contracts`
ABOVE_OPERATOR = ABOVE_CONTRACTS + ("contracts", "contract", "ship")           # ... and above `operator`


def _rc1(ctx):
    """Whether the recording's page lines hold stage RC1's keys (`held`): one from before RC1 reads every K
    check `not yet` (the brief's rule), whatever its log shows."""
    return "held" in ctx.rec.page


def _span(ms):
    """A duration of event time in words: "120 ms", "45 s", "12 min 5 s", "3 h 2 min"."""
    if ms < 1000:
        return "%d ms" % ms
    s = int(round(ms / 1000))
    if s < 60:
        return "%d s" % s
    if s < 3600:
        return "%d min %d s" % (s // 60, s % 60)
    return "%d h %d min" % (s // 3600, s % 3600 // 60)


def _against(since_s, sec):
    """The end against a deadline of `sec` seconds: "the end came 1 min 0 s after it" (or before)."""
    d = since_s - sec
    return "the end came at it" if d == 0 else "the end came %s %s it" % (_span(abs(d) * 1000), "after" if d > 0 else "before")


def k8(ctx):
    """Check K8 (T1, T2, S4): an <EndMission> line whose reason is a time-out text (recordread.TIMEOUT_REASONS,
    `reason` "timeout") words the event time from that contract's accept to its end beside its record's
    `deadline` read as minutes and as seconds. `noted` only; an end with any other reason never comes up."""
    if not _rc1(ctx):
        return NOT_YET
    res = []
    for e in ctx.log:
        if e["kind"] != "mission_ended" or e.get("reason") != "timeout" or k_why(ctx, e["m"] - 1, e["m"] + K_MS):
            continue
        s, d = e.get("since_s"), e.get("deadline")
        line = "%s a contract ended with the time-out reason, %s" % (
            ctx.at(e["m"]), "%s after its accept" % _span(s * 1000) if _whole(s) else "its accept not in this log")
        if not e.get("record"):
            line += "; no record found for it"
        elif not _whole(d):
            line += "; its record has no deadline"
        else:
            line += "; its record's deadline %d, read as minutes %s, as seconds %s" % (
                d, _span(d * 60_000), _span(d * 1000))
            if _whole(s):
                line += " (as minutes %s; as seconds %s)" % (_against(s, d * 60), _against(s, d))
        res.append(("noted", line))
    return _judged(res)


def k9(ctx):
    """Check K9 (T3): a mission id held at the end of the log before, named again in the recording's own
    log (`ctx.again`, read by recordread._context in memory: times and how, never an id). `noted` only: a
    line for each id named again, how, and one with the counts."""
    a = ctx.again
    if not a or not a.get("again") or not _rc1(ctx):
        return NOT_YET
    res = []
    ms = ctx.rec.place([t for t, _ in a["again"]])
    for m, (_, how) in zip(ms, a["again"]):
        if not k_why(ctx, m - 1, m + K_MS):
            res.append(("noted", "%s a contract held at the earlier session's end was named again: %s" % (ctx.at(m), how)))
    if not res:
        return NOT_YET
    res.append(("noted", "%d held at the earlier session's end, %d named again in this log (%d while recorded)" % (
        a["held"], len(a["again"]), len(res))))
    return _judged(res)


def _ship_info(cls):
    """refdata's facts for a vehicle class (its `job`: the fleet's, from ships.hand.json), or None."""
    return refdata.shared().ship(cls, None)


def _job(ctx, m):
    """(class, its table job, known): the stream's vehicle class at `m` and refdata's job for it (check K10)."""
    cls = _cls(ctx, m)
    info = _ship_info(cls) if cls else None
    return cls, (info or {}).get("job"), info is not None


def k10(ctx):
    """Check K10: a knob press to detent 4 or 5 (Mining, Salvage) in the pilot's seat of a ship whose table job
    is null (refdata's, for the stream's class) shows the view of the operator word by rule `operator` within
    3 s. The MODE word is the page's `op` after the press: "?" is `seen`, never judged. `noted` when a rule
    above `operator` held the view; `not yet` with a hand-picked view, a ship with a job or none known."""
    if "op" not in ctx.rec.page or not _rc1(ctx):
        return NOT_YET
    res = []
    for p in (q for q in ctx.rec.presses if q["d"] == "MTQ" and q["b"] in (20, 21)):
        m0, m1 = p["m"] - 1, p["m"] + K10_MS
        if k_why(ctx, m0, m1) or ctx.reading("crew_role", p["m"]) != "PILOT":
            continue
        cls, job, known = _job(ctx, p["m"])
        if not known or job is not None or any(v is True for v in _during(ctx, ctx.rec.page.get("picked"), m0, m1)):
            continue
        ops = [v for v in _during(ctx, ctx.rec.page.get("op"), p["m"], m1) if v is not None]
        op = ops[-1] if ops else None
        head = "%s knob %d (%s) in %s" % (ctx.at(p["m"]), p["b"] - 16, KNOB[p["b"]], cls)
        if op is None:
            continue
        if op not in rules.OPERATOR_VIEWS:
            res.append(("seen", "%s: the MODE word read %s, not judged" % (head, _txt(op))))
            continue
        want = rules.OPERATOR_VIEWS[op][0]
        ms = sorted({m0} | {m for k in ("view", "rule") for m, _ in changes(ctx.rec.page.get(k), m0, m1)})
        seen = [(ctx.page("view", m), ctx.page("rule", m)) for m in ms if m > m0] or [(ctx.page("view", m1), ctx.page("rule", m1))]
        line = "%s: MODE %s, the page showed %s (%s by operator wanted)" % (
            head, op, ", then ".join("%s by %s" % (_txt(v), _txt(r)) for v, r in seen), want)
        if (want, "operator") in seen:
            res.append(("agreed", line))
        elif any(r in ABOVE_OPERATOR for _, r in seen):
            res.append(("noted", line + ": a rule above it held the view, not judged"))
        else:
            res.append(("differed", line))
    return _judged(res)


def k11(ctx):
    """Check K11: a law notice that raised an alert (`alert`, its kind:level word) is held one more time in
    the page's `alerts` within 5 s. `noted` when the list was at alerts.MAX_ALERTS (the new one may be cut)."""
    if "alerts" not in ctx.rec.page or not _rc1(ctx):
        return NOT_YET
    res = []
    for e in (x for x in ctx.log if x["kind"] in LAW_KINDS and isinstance(x.get("alert"), str)):
        m0, m1 = e["m"] - 1, e["m"] + K_MS
        if k_why(ctx, m0, m1):
            continue
        lists = _during(ctx, ctx.rec.page.get("alerts"), m0, m1)
        lists = [x if isinstance(x, list) else [] for x in lists]
        before, after = lists[0].count(e["alert"]), [x.count(e["alert"]) for x in lists[1:]] or [lists[0].count(e["alert"])]
        line = "%s a law notice (%s): %s %d before, %s within 5 s" % (
            ctx.at(e["m"]), e["kind"].replace("_", " "), e["alert"], before, " ".join(str(n) for n in after))
        if any(n >= before + 1 for n in after):
            res.append(("agreed", line))
        elif any(len(x) >= MAX_ALERTS for x in lists):
            res.append(("noted", line + ": the list was full, not judged"))
        else:
            res.append(("differed", line))
    return _judged(res)


def _tracker_moments(ctx):
    """Check K12: [(start entry, work entry)]: rule `contracts`'s condition turning true on the reader's
    state (`tracker`), then the first objective event that worked a contract while it held (`was` true,
    `worked` a view word), which ends it. The condition is the rule's own (recordread._tracker_now)."""
    out, start = [], None
    for e in ctx.log:
        if "tracker" not in e:
            continue
        if e.get("was") is True and e.get("worked") and e.get("tracker") is False and start is not None:
            out.append((start, e))
            start = None
        elif e.get("tracker") is True and e.get("was") is not True:
            start = e
        elif e.get("tracker") is not True:
            start = None
    return out


def k12(ctx):
    """Check K12: with two contracts of different views held, no pin and none worked since
    the newest accept, the page shows `view` "contracts" within 5 s; then, at the first objective event that
    works one of them, that contract's own view within 5 s. Each half is judged on its own window and named;
    `noted` when a rule above `contracts` held the view. `not yet` with `pinned` true or a pin mark in the span
    (a pin stands), `pinned` never read false, or a hand-picked view."""
    if "pinned" not in ctx.rec.page:
        return NOT_YET
    res = []
    pins = [x["m"] for x in _svc(ctx, "pin set")]
    for s, w in _tracker_moments(ctx):
        a0, b0 = s["m"] - 1, w["m"] + K_MS
        pinned = _during(ctx, ctx.rec.page.get("pinned"), a0, b0)
        if True in pinned or False not in pinned or any(a0 <= m <= b0 for m in pins):
            continue
        for half, m0, m1, want, rule in (
                ("first half, the tracker", a0, min(s["m"] + K_MS, w["m"] - 1), "contracts", "contracts"),
                ("second half, the worked contract's view", w["m"] - 1, b0, w["worked"], "contract")):
            if m1 <= m0 or k_why(ctx, m0, m1) or any(v is True for v in _during(ctx, ctx.rec.page.get("picked"), m0, m1)):
                continue
            ms = sorted({m0} | {m for k in ("view", "rule") for m, _ in changes(ctx.rec.page.get(k), m0, m1)})
            seen = [(ctx.page("view", m), ctx.page("rule", m)) for m in ms if m > m0] or [(ctx.page("view", m1), ctx.page("rule", m1))]
            line = "%s %s: the page showed %s (%s by %s wanted)" % (
                ctx.at(m0 + 1), half, ", then ".join("%s by %s" % (_txt(v), _txt(r)) for v, r in seen), want, rule)
            if (want, rule) in seen:
                res.append(("agreed", line))
            elif any(r in ABOVE_CONTRACTS for _, r in seen):
                res.append(("noted", line + ": a rule above it held the view, not judged"))
            else:
                res.append(("differed", line))
    return _judged(res)


def k13(ctx):
    """Check K13 (S5, rules.ACCEPT_BURST_S): for each accept that raised the count, the event time to that
    contract's first objective notice (`first_ms`), or that none followed in the log; then the longest.
    `noted` only."""
    if not _rc1(ctx):
        return NOT_YET
    res, gaps = [], []
    for e in ctx.log:
        if e["kind"] != "contract_accepted" or e.get("new") is not True or "first_ms" not in e:
            continue
        if k_why(ctx, e["m"] - 1, e["m"] + K_MS):
            continue
        g = e.get("first_ms")
        if _whole(g):
            gaps.append(g)
            res.append(("noted", "%s a contract accepted: its first objective notice %s later" % (ctx.at(e["m"]), _span(g))))
        else:
            res.append(("noted", "%s a contract accepted: no objective notice for it followed in the log" % ctx.at(e["m"])))
    if gaps:
        res.append(("noted", "the longest of %d: %s (ACCEPT_BURST_S is %d s)" % (len(gaps), _span(max(gaps)), ACCEPT_BURST_S)))
    return _judged(res)


def k14(ctx):
    """Check K14: a vehicle destroyed by you while the leading contract's record has an
    encounter with `classes` (`listed` not null): whether its class is in one of the groups' lists.
    `noted` only, with the class named (a key of the game's records)."""
    if not _rc1(ctx):
        return NOT_YET
    res = []
    for e in ctx.log:
        if e["kind"] != "vehicle_destroyed" or e.get("by_user") is not True or e.get("listed") is None:
            continue
        if k_why(ctx, e["m"] - 1, e["m"] + K_MS):
            continue
        res.append(("noted", "%s %s destroyed by you: %s of the leading contract's %s" % (
            ctx.at(e["m"]), e.get("vehicle_class") or "a vehicle of no known class",
            "in a group's list" if e["listed"] else "in no group's list",
            "group list" if e.get("lists") == 1 else "%s group lists" % _txt(e.get("lists")))))
    return _judged(res)


def k15(ctx):
    """Check K15 (W2): a "You have joined channel" notice for an own ship (`own`): the rig's presses and
    the stream's seat reading (locomotion, crew_role, vehicle class) in the 3 minutes after. `noted` only."""
    if not _rc1(ctx):
        return NOT_YET
    res = []
    for e in ctx.log:
        if e["kind"] != "channel_joined" or e.get("own") is not True:
            continue
        m, end = e["m"], e["m"] + K15_MS
        if unseen(ctx, m - 1, end) or k_why(ctx, m - 1, m + K_MS):
            continue
        ps = [p for p in ctx.rec.presses if m < p["m"] <= end]
        line = "%s an own ship's channel joined: %d press%s in 3 min%s" % (
            ctx.at(m), len(ps), "" if len(ps) == 1 else "es",
            ", the first %s after (%s %d)" % (_span(ps[0]["m"] - m), ps[0]["d"], ps[0]["b"]) if ps else "")
        loco = _during(ctx, ctx.rec.tel.get("locomotion"), m, end)
        role = _during(ctx, ctx.rec.tel.get("crew_role"), m, end)
        seated = next((t for t, v in changes(ctx.rec.tel.get("locomotion"), m, end) if v == "SEATED"), None)
        line += "; locomotion %s, crew_role %s" % (" then ".join(_txt(v) for v in loco), " then ".join(_txt(v) for v in role))
        if seated is not None:
            cls = next((v for v in _during(ctx, ctx.rec.tel.get("vehicle_class"), seated, end) if isinstance(v, str)), None)
            line += "; seated %s after, in %s" % (_span(seated - m), cls or "no class read")
        res.append(("noted", line))
    return _judged(res)


# ---------------------------------------------------------------------------- the table

def _c(cid, label, bucket, fn):
    return {"id": cid, "label": label, "bucket": bucket, "fn": fn}


CHECKS = (
    _c("1", "AB6 powered before launch", "Auto", c1), _c("2", "Rig reader on", "Auto", c2),
    _c("3", "Pop-up and panel readable; /resume lists", "Ask", c3), _c("4", "Terminal Off ends its program", "Auto", c4),
    _c("5", "Joysticks Pass at launch", "Auto", c5), _c("6", "MOZA listed once in Control Profiles", "Capture", c6),
    _c("7", "No new readings during the load", "Auto", c7), _c("8", "Seat, stand, sit: band and strip follow", "Auto", c8),
    _c("9", "Rocker: power off and Flight Ready", "Auto", c9), _c("10", "NAV key: MODE follows; SHD off in NAV", "Auto", c10),
    _c("11", "WPN hat faces in the Liberator", "Capture", c11), _c("12", "Golem: MODE master alone until the knob", "Auto", c12),
    _c("13", "Knob: MODE words match the HUD", "Capture", c13), _c("14", "Stick toggle: GUN and MSL swap", "Capture", c14),
    _c("15", "First lift-off with the reader on", "Auto", c15), _c("16", "Right hat up with gear down", "Auto", c16),
    _c("17", "COM hat: pin on a tap; Flight stays Coupled", "Capture", c17), _c("18", "Left wing moves the triangle", "Capture", c18),
    _c("19", "Mini-stick strafes", "Auto", c19), _c("20", "Decoy and noise counts drop", "Auto", c20),
    _c("21", "Panel has the keyboard", "Ask", c21), _c("22", "Rig reference under Mining", "Ask", c22),
    _c("23", "Knob 4 first time: laser state", "Capture", c23), _c("24", "Scan figures in the Mining view", "Capture", c24),
    _c("25", "Mining view by itself; +N more", "Ask", c25), _c("26", "In a jump: dash, NAV, stale", "Auto", c26),
    _c("27", "Quit: launcher and window close", "Auto", c27), _c("28", "Claude reads the logs", "Auto", c28),
    _c("U1", "A ship without VTOL: no VTOL row", "Auto", u1), _c("U2", "A turret seat: the band", "Auto", u2),
    _c("U3", "A ground vehicle: MODE dash, the stick drives nothing", "Auto", u3),
    _c("U4", "Liberator at a port: ALT docks", "Capture", u4), _c("U5", "Missile button held", "Ask", u5),
    _c("U6", "A salvage session", "Capture", u6), _c("U7", "Hyun: rocker center in Salvage", "Capture", u7),
    _c("U8", "Golem OX: lower hat moves the load", "Capture", u8), _c("U9", "A1: a brush dumps nothing", "Ask", u9),
    _c("U10", "Perseus, Ironclad, Corsair: WPN hat faces", "Capture", u10),
    _c("U11", "Service restarted in play", "Auto", u11), _c("U12", "Quit while the panel works", "Auto", u12),
    _c("U13", "A contract", "Auto", u13),
    _c("M1", "Knob to Scan", "Auto", m1), _c("M2", "Toggle from GUN or SCN (verify 2)", "Capture", m2),
    _c("M3", "Toggle from MSL (verify 3)", "Capture", m3), _c("M4", "Toggle from MINE (verify 4)", "Capture", m4),
    _c("M5", "Toggle from a MSL the knob set (verify 5)", "Capture", m5),
    _c("M6", "Knob 5 in the Golem (verify 6)", "Capture", m6), _c("M7", "MSL then NAV (verify 7)", "Capture", m7),
    _c("M8", "In NAV: knob 1 and the toggle (verify 8)", "Capture", m8),
    _c("M9", "What a SCM switch keeps (verify 9)", "Capture", m9), _c("M10", "What a NAV switch keeps (verify 10)", "Capture", m10),
    _c("M11", "Knob turns: a skipped detent", "Auto", m11), _c("M12", "Master flips with no NAV key", "Auto", m12),
    _c("M13", "A refresh changes the word?", "Ask", m13),
    # Stage RC1 part R: the checks K1 to K7
    _c("K1", "Accept: the held count rises", "Auto", k1), _c("K2", "A contract ends: count and end word", "Auto", k2),
    _c("K3", "A completed push: the done count", "Auto", k3), _c("K4", "A kill: Combat's tally rises", "Auto", k4),
    _c("K5", "A cargo objective: the done stops", "Auto", k5), _c("K6", "A buy, no contract: Cargo by bought", "Auto", k6),
    _c("K7", "A pin holds until the contract ends", "Auto", k7),
    # Stage RC2: the checks K8 to K15
    _c("K8", "A time-out end: time beside the deadline", "Auto", k8),
    _c("K9", "A held contract named in the next log", "Auto", k9),
    _c("K10", "Knob 4 or 5, no table job: the view", "Auto", k10),
    _c("K11", "A law notice: its alert on the page", "Auto", k11),
    _c("K12", "Two kinds held: the tracker, then the worked view", "Auto", k12),
    _c("K13", "Accept to the first objective notice", "Auto", k13),
    _c("K14", "A kill: its class in the encounter's lists", "Auto", k14),
    _c("K15", "An own ship's channel: presses and seat", "Auto", k15),
)


def run_checks(ctxs, validator=None):
    """Every item over one or more recordings: [{"id", "label", "bucket", "verdict", "evidence", "ask", "parts"}].
    `validator`: None, or `tools/validate_actionmaps.py`'s result {"exit", "counts", "note"} (item 28,
    `c28`; `recordread.run_validator` makes it)."""
    for ctx in ctxs:
        ctx.validator = validator
    out = []
    for c in CHECKS:
        got = []
        for ctx in ctxs:
            r = c["fn"](ctx)
            if r is not None:
                cap = covering(ctx, r["at"]) if c["bucket"] == "Capture" and r.get("ask") and r.get("at") is not None else None
                if cap:                       # DESIGN §8: the ask only when no capture covers the moment
                    r = dict(r, ask=None, evidence=r["evidence"] + [
                        "%s a capture of the game's window covers it: open it to read the HUD" % ctx.at(cap["m"])])
                # T278 (fault F): each line under the local date of the recording's start (the name's
                # date is UTC); a line that opens with a moment of another local date carries its own
                r = dict(r, evidence=[e if DAY_RE.match(e) else "%s %s" % (ctx.day, e) for e in r["evidence"]])
                got.append(r)
        item = {"id": c["id"], "label": c["label"], "bucket": c["bucket"], "verdict": roll(got) if got else "not yet",
                "evidence": [e for r in sorted(got, key=lambda r: r["verdict"] not in FIRM) for e in r["evidence"]],
                "ask": None, "parts": None}    # a recording's firm verdict's lines first (item 9, Dec 10); parts as before
        for r in got:
            item["ask"] = item["ask"] or r.get("ask")
            if r.get("parts"):
                item["parts"] = dict(item["parts"] or {}, **r["parts"])
        if c["id"] in ALL_PARTS and got:      # every part needed: each part combined over the recordings first
            parts = {k: roll([{"verdict": r["parts"][k]} for r in got if k in (r.get("parts") or {})])
                     for k in ALL_PARTS[c["id"]]}
            item["parts"] = {k: v for k, v in parts.items() if v != "not yet"} or None
            item["verdict"] = _parts(_all=True, **{k: (R(v) if v != "not yet" else None) for k, v in parts.items()})["verdict"] \
                if item["parts"] else roll(got)
        out.append(item)
    return out


def binding_verdicts(ctxs):
    """§7.3: each rule's roll-up over the recordings (`rollup`: a toggle agreed both ways), with the
    profile items it can settle; `note` says why a toggle seen one way only is not agreed."""
    out = []
    for r in BINDINGS:
        rs = [x for ctx in ctxs for x in ctx.results if x["control"] == r["control"]]
        verdict, note = rollup(r, rs) if rs else ("not yet", None)
        out.append({"control": r["control"], "name": r["name"], "items": list(r["items"]), "confirmed": r["confirmed"],
                    "verdict": verdict, "note": note,
                    "presses": [{k: v for k, v in x.items() if k not in ("m", "before")} for x in rs]})
    return out


def vtol_stats(ctx):
    """T262 R2: per vehicle class of the recording, the `vtol` words seen, how many outgoing moves (the
    ship powered at both values), how many RETRACTED or RETRACTING to DEPLOYING or DEPLOYED moves
    without power (round 3, S2: what the Golem reads at power-off, M2), and whether the page drew the
    VTOL row in it: what M1 and M2 are read from."""
    out = {}
    for m, v in ctx.rec.tel.get("vtol", ()):
        cls = value_at(ctx.rec.tel.get("vehicle_class"), m)
        if isinstance(cls, str) and isinstance(v, str):
            out.setdefault(cls, {"words": set(), "went_out": 0, "to_deployed_unpowered": 0, "row": False})["words"].add(v)
    for _, cls, powered in _vtol_moves(ctx.rec):
        out[cls]["went_out" if powered else "to_deployed_unpowered"] += 1
    for m, v in ctx.rec.page.get("band.vtol", ()):
        cls = value_at(ctx.rec.tel.get("vehicle_class"), m)
        if v is not None and cls in out:
            out[cls]["row"] = True
    return {cls: dict(x, words=sorted(x["words"])) for cls, x in sorted(out.items())}


def stats_extra(ctx):
    return {"knob_skips": [ctx.at(m) for m, _, _ in knob_skips(ctx)],
            "knob_unjudged": [ctx.at(m) for m, _, _ in knob_unjudged(ctx)],
            "unexplained_master_flips": [ctx.at(m) for m, _, _ in unexplained_flips(ctx)],
            "flips_unjudged": [ctx.at(m) for m, _, _ in flips_unjudged(ctx)],
            "vtol": vtol_stats(ctx)}
