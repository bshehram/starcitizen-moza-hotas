"""Section 13.16 (stage E7b): the eleven cues and the chooser (RW2, RW4, RW5), the tunnel (RW3),
the ground rush (RW6) and touchdown's three shapes (RW7), on Inputs and a RigNow made by hand
(fixtures.seated, fixtures.rig). The governor's side (RW10) is test_governor_cues.py. Invented
values only. "Never" cases first in each class."""
import math
import random
import unittest

import fixtures as fx
from scffb import effects, limits

# The plan's one size (13.4), restated here so that a changed effects.SIZE_PCT fails a test:
# 10 since task T1046 (the user's "soft cap to 10%", Dec 19); 30 from task T828 (their "30% across the
# board", Dec 14); two thirds of 70 from task T823 (their "Scale all by 2/3"), 70 before.
SIZE = 10.0

DT = fx.DT
CUE = effects.CUE_SLOT
# Section 13.16.4's table, typed again here from the plan (not read from effects.CUES), with
# 13.19 T5's two ranks (R87: autopilot 3, proximity major 5; were 5 and 3) and 13.20's four shapes
# (R96, SH1 to SH4: tunnel exit 120 x 120, fuel 120 x 360, power on 100 x 400, ping 100 x 100):
# why -> (effect, priority, axis, wave, period_ms, length_ms).
PLAN = {"tunnel entry": ("tunnel", 1, "y", "square", 120, 240),
        "tunnel exit": ("tunnel", 1, "y", "square", 120, 120),
        "shields down": ("shields", 2, "x", "square", 80, 240),
        "proximity major": ("proximity", 5, "x", "square", 25, 50),
        "fuel quarter": ("fuel", 4, "y", "square", 120, 360),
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
        "ping": ("ping", 13, "x", "sine", 100, 100),      # round 1's shape (13.20 SH3)
        "lights": ("switch", 14, "y", "sine", 20, 20),
        "night vision": ("switch", 14, "y", "sine", 20, 20)}

# Each cue's edge: (values before, values at the edge, values after it; None: as at the edge).
EDGES = {"tunnel entry": ({"master": "NAV"}, {"master": "NAV", "g_force": 203.94},
                          {"master": "NAV"}),
         "proximity": ({}, {"warn_prox": "MINOR_ON"}, None),
         "proximity major": ({}, {"warn_prox": "MAJOR_FLASHING"}, None),
         "autopilot": ({"gear": "DEPLOYED"}, {"gear": "DEPLOYED", "esp": False, "g_safe": False},
                       None),
         "shields up": ({"warn_shld": "MAJOR_ON"}, {}, None),
         "shields down": ({}, {"warn_shld": "MAJOR_ON"}, None),
         "to nav": ({}, {"master": "NAV"}, None),
         "to scm": ({"master": "NAV"}, {}, None),
         "power on": ({"power_powerplants": False}, {}, None),
         "air edge": ({"atmospheric_density": 1.2}, {}, None),
         "liftoff": ({"landed": True}, {}, None),
         "boost ready": ({"boost_reserves": 0.3}, {}, None),
         "lights": ({}, {"lights_on": True}, None),
         "night vision": ({"lamp": True}, {}, None),
         "fuel quarter": ({"fuel_hydrogen": 0.26}, {"fuel_hydrogen": 0.24}, None),
         "fuel tenth": ({"fuel_hydrogen": 0.11}, {"fuel_hydrogen": 0.09}, None)}
EDGE_T = 1.5                   # past the settle window of the first snapshot


def rows(seconds, at, start=0.0):
    """[(t, values)] every DT for `seconds` from `start`; at(t) gives the values."""
    out = []
    for k in range(int(round(seconds / DT)) + 1):
        t = round(start + k * DT, 6)
        out.append((t, at(t)))
    return out


def run(table, rig_at=None, settings=None, state=None, knob=1, ages=None):
    """effects.wanted then effects.rig_wanted on each row of `table` ([(t, values)]), the governor's
    way (`now` = t + the row's age, 0 by default, never going back). Returns (out [(now,
    Command)], state, drops [(t, {"effect", "why"})], calls [[Command] per row])."""
    state = effects.State() if state is None else state
    prev, out, drops, calls, last = None, [], [], [], -1.0
    for k, (t, values) in enumerate(table):
        i = fx.seated(k + 1, t, **values)
        now = max(last + 1e-3, t + (ages[k] if ages else 0.0))
        last = now
        got = effects.wanted(i, prev, state, settings)
        drops += [(t, dict(d)) for d in state.dropped]
        got += effects.rig_wanted(rig_at(t) if rig_at else fx.rig(), knob, i, state, settings,
                                  now=now, live=True)
        drops += [(t, dict(d)) for d in state.dropped if (t, d) not in drops]
        out += [(now, c) for c in got]
        calls.append(got)
        prev = i
    return out, state, drops, calls


STEP = 0.063                   # the stream's own pace (13.19's tests)


def steps(seconds, at, extra_times=()):
    """[(t, values)] every STEP for `seconds`, with `extra_times` put in order among them."""
    times = sorted({round(k * STEP, 6) for k in range(int(round(seconds / STEP)) + 1)}
                   | set(extra_times))
    return [(t, at(t)) for t in times]


def cues(out):
    return [(round(t, 6), c.why) for t, c in out if c.slot == CUE and not c.continuous]


def edge_table(why, entity_changed=False):
    before, at, after = EDGES[why]
    after = at if after is None else after

    def values(t):
        if t < EDGE_T - 1e-9:
            return dict(before)
        if abs(t - edge_t) < 1e-6:
            return dict(at, entity_changed=entity_changed)
        return dict(after)
    edge_t = min(t for t, _v in rows(3.0, lambda t: None) if t >= EDGE_T - 1e-9)
    return rows(3.0, values), edge_t


def every_period(e=effects):
    """R96 (plan 13.20.5): every period the effects can send, from the constants, as
    [(effect, source, period_ms)]: R93's table of events (13.4's, 13.10.4's, touchdown's three and
    every cue of CUES, the ping among them), the beds and cadences (`thrust`, `boost` and its
    critical wave, both `gunfire` rates, `buffet`, the quantum spool, the laser's period at every
    place of the lever from rest to FULL with both ends and its unknown, both of BEAM_PERIOD_MS, the
    tunnel's bed, `ground_rush`), and, as a belt, every module constant named *PERIOD_MS (an int, a
    tuple or a dict of them), so a new constant is walked even before a row names it."""
    out = [("boost_kick", "KICK_PERIOD_MS", e.KICK_PERIOD_MS),
           ("hit", "HIT_PERIOD_MS", e.HIT_PERIOD_MS),
           ("countermeasure", "CM_PERIOD_MS", e.CM_PERIOD_MS),
           ("missile_launch", "LAUNCH_PERIOD_MS", e.LAUNCH_PERIOD_MS),
           ("missile_warning", "WARN_PERIOD_MS", e.WARN_PERIOD_MS),
           ("gear", "THUNK_PERIOD_MS", e.THUNK_PERIOD_MS),
           ("vtol", "THUNK_PERIOD_MS", e.THUNK_PERIOD_MS),
           ("quantum", "EXIT_PERIOD_MS", e.EXIT_PERIOD_MS),
           ("engines", "ENGINES_ON_PERIOD_MS", e.ENGINES_ON_PERIOD_MS),
           ("engines", "ENGINES_OFF_PERIOD_MS", e.ENGINES_OFF_PERIOD_MS),
           ("module", "MODULE_PERIOD_MS", e.MODULE_PERIOD_MS),
           ("tool_mode", "TOOL_MODE_PERIOD_MS", e.TOOL_MODE_PERIOD_MS),
           ("jettison", "JETTISON_PERIOD_MS", e.JETTISON_PERIOD_MS),
           ("tractor", "TRACTOR_PERIOD_MS", e.TRACTOR_PERIOD_MS),
           ("thrust", "THRUST_PERIOD_MS", e.THRUST_PERIOD_MS),
           ("boost", "BOOST_PERIOD_MS", e.BOOST_PERIOD_MS),
           ("boost", "BOOST_CRIT_PERIOD_MS", e.BOOST_CRIT_PERIOD_MS),
           ("gunfire", "GUN_PERIOD_MS", e.GUN_PERIOD_MS),
           ("gunfire", "GUN_2_PERIOD_MS", e.GUN_2_PERIOD_MS),
           ("buffet", "BUFFET_PERIOD_MS", e.BUFFET_PERIOD_MS),
           ("quantum", "QUANTUM_PERIOD_MS", e.QUANTUM_PERIOD_MS),
           ("laser", "LASER_PERIOD_UNKNOWN_MS", e.LASER_PERIOD_UNKNOWN_MS),
           ("tunnel", "TUNNEL_PERIOD_MS", e.TUNNEL_PERIOD_MS),
           ("ground_rush", "RUSH_PERIOD_MS", e.RUSH_PERIOD_MS)]
    out += [("touchdown", "TD_SHAPES %s" % why, period) for _f, period, _l, why in e.TD_SHAPES]
    out += [(eff, "CUES %s" % why, period) for why, (eff, _p, _a, _w, period, _l)
            in e.CUES.items()]
    out += [("laser", "LASER_PERIOD_MS[%d]" % k, p) for k, p in enumerate(e.LASER_PERIOD_MS)]
    out += [("laser", "laser_period_ms(%.2f)" % (k / 100.0), e.laser_period_ms(k / 100.0))
            for k in range(101)]
    out += [("beam", "BEAM_PERIOD_MS[%s]" % k, p) for k, p in e.BEAM_PERIOD_MS.items()]
    for name in sorted(n for n in dir(e) if n.endswith("PERIOD_MS")):
        v = getattr(e, name)
        values = v.values() if isinstance(v, dict) else v if isinstance(v, tuple) else (v,)
        out += [("(constant)", name, p) for p in values]
    return out


class Shapes(unittest.TestCase):
    def test_R96_no_effect_plays_a_period_over_SLOW_MAX_MS(self):
        """Plan 13.20.5 R96: no period any effect can send is over effects.SLOW_MAX_MS (120), the
        edge of the free stick's own swing (13.20 Y1); the walk sees every effect but `stiffness`
        (a spring, no period)."""
        self.assertEqual(effects.SLOW_MAX_MS, 120)
        walk = every_period()
        over = [(eff, src, p) for eff, src, p in walk if p > effects.SLOW_MAX_MS]
        self.assertEqual(over, [])
        names = {eff for eff, _s, _p in walk} - {"(constant)"}
        self.assertEqual(names, (set(effects.EFFECTS) | {"boost_kick"}) - {"stiffness"})

    def test_R96_the_four_shapes_of_round_1(self):
        """SH1 to SH4, to the number, from effects.py itself."""
        e = effects
        self.assertEqual(e.CUES["tunnel exit"], ("tunnel", 1, "y", "square", 120, 120))
        self.assertEqual(e.CUES["power on"], ("power", 9, "y", "sine", 100, 400))
        self.assertEqual(e.CUES["fuel quarter"], ("fuel", 4, "y", "square", 120, 360))
        self.assertEqual(e.CUES["fuel tenth"], ("fuel", 4, "y", "square", 120, 360))
        self.assertEqual((e.PING_PERIOD_MS, e.PING_MS), (100, 100))
        self.assertEqual(e.CUES["ping"], ("ping", 13, "x", "sine", 100, 100))

    def test_R96_the_walk_catches_a_slow_period_anywhere(self):
        """The check above can fail: `fuel` back at 200 is named, and a period of 130 put on any
        one source of the walk (a constant, a cue, touchdown's shapes, the laser's ends, the beam's
        two) is found."""
        from unittest import mock
        fuel = dict(effects.CUES, **{"fuel quarter": ("fuel", 4, "y", "square", 200, 400)})
        with mock.patch.object(effects, "CUES", fuel):
            over = [(eff, src) for eff, src, p in every_period() if p > effects.SLOW_MAX_MS]
        self.assertEqual(over, [("fuel", "CUES fuel quarter")])
        names = sorted(n for n in dir(effects) if n.endswith("PERIOD_MS")
                       and isinstance(getattr(effects, n), int))
        self.assertIn("BOOST_CRIT_PERIOD_MS", names)
        for name in names + ["LASER_PERIOD_UNKNOWN_MS"]:
            with mock.patch.object(effects, name, 130):
                self.assertTrue(any(p == 130 for _e, _s, p in every_period()), name)
        for patched in ({"LASER_PERIOD_MS": (130, 25)}, {"LASER_PERIOD_MS": (60, 130)},
                        {"BEAM_PERIOD_MS": {"scrape": 35, "field": 130}},
                        {"BEAM_PERIOD_MS": {"scrape": 130, "field": 90}},
                        {"TD_SHAPES": ((5.0, 130, 260, "touchdown hard"),) + effects.TD_SHAPES[1:]},
                        {"CUES": dict(effects.CUES, ping=("ping", 13, "x", "sine", 130, 130))}):
            with mock.patch.multiple(effects, **patched):
                self.assertTrue(any(p > effects.SLOW_MAX_MS for _e, _s, p in every_period()),
                                patched)

    def test_R96_the_laser_walk_reads_the_function_not_only_the_constant(self):
        """laser_period_ms is walked over the lever, so a function that leaves LASER_PERIOD_MS's
        range is caught even with both ends at their numbers."""
        from unittest import mock
        with mock.patch.object(effects, "laser_period_ms", lambda share: 130):
            self.assertTrue(any(src.startswith("laser_period_ms") and p == 130
                                for _e, src, p in every_period()))


    def test_RW2_thirteen_names_after_the_twenty_one(self):
        self.assertEqual(effects.EFFECTS[21:], (
            "tunnel", "proximity", "ground_rush", "autopilot", "shields", "master_mode", "power",
            "air_edge", "liftoff", "boost_ready", "switch", "fuel"))
        self.assertEqual(effects.EFFECTS[20], "ping")
        self.assertEqual(effects.CUE_SLOT, 24)
        self.assertIn(24, limits.SLOTS)

    def test_RW2_every_cue_as_its_row_and_a_whole_number_of_periods(self):
        self.assertEqual(effects.CUES, {w: v for w, v in PLAN.items()})
        lo, hi = limits.PERIOD_MS
        for why, (effect, _p, axis, wave, period, length) in PLAN.items():
            c = effects._cue(why)
            self.assertEqual((c.effect, c.slot, c.axis, c.wave, c.period_ms, c.duration_ms,
                              c.rank, c.magnitude, c.min_gap_ms, c.continuous, c.why),
                             (effect, 24, axis, wave, period, length, 0, SIZE, None, False, why))
            self.assertEqual(length % period, 0, why)
            self.assertTrue(lo <= period <= hi, why)
        for name in ("TUNNEL_PCT", "RUSH_PCT", "CUE_PCT"):
            self.assertEqual(getattr(effects, name), SIZE, name)
        self.assertEqual(effects.TD_PCT, (SIZE, SIZE))

    def test_RW2_no_play_of_13_16_shares_axis_wave_period_and_length(self):
        """The table built from the code: (effect, axis, wave, period, length or 'bed')."""
        e = effects
        plays = [("thrust", "x", "sine", e.THRUST_PERIOD_MS, "bed"),
                 ("boost", "y", "sine", e.BOOST_PERIOD_MS, "bed"),
                 ("boost", "y", "square", e.BOOST_CRIT_PERIOD_MS, "bed"),
                 ("boost_kick", "y", "square", e.KICK_PERIOD_MS, e.KICK_MS),
                 ("gunfire", "y", "square", e.GUN_PERIOD_MS, "bed"),
                 ("gunfire", "y", "square", e.GUN_2_PERIOD_MS, "bed"),
                 ("hit", "x", "square", e.HIT_PERIOD_MS, e.HIT_MS),
                 ("countermeasure", "y", "square", e.CM_PERIOD_MS, e.CM_MS),
                 ("missile_launch", "x", "square", e.LAUNCH_PERIOD_MS, e.LAUNCH_MS),
                 ("missile_warning", "x", "square", e.WARN_PERIOD_MS, e.WARN_MS),
                 ("gear", "y", "square", e.THUNK_PERIOD_MS, e.THUNK_MS),
                 ("vtol", "x", "square", e.THUNK_PERIOD_MS, e.THUNK_MS),
                 ("buffet", "x", "sine", e.BUFFET_PERIOD_MS, "bed"),
                 ("quantum", "x", "sine", e.QUANTUM_PERIOD_MS, "bed"),
                 ("quantum", "x", "square", e.EXIT_PERIOD_MS, e.EXIT_MS),
                 ("engines", "y", "sine", e.ENGINES_ON_PERIOD_MS, e.ENGINES_ON_MS),
                 ("engines", "y", "square", e.ENGINES_OFF_PERIOD_MS, e.ENGINES_OFF_MS),
                 ("module", "x", "square", e.MODULE_PERIOD_MS, e.MODULE_MS),
                 ("tool_mode", "y", "square", e.TOOL_MODE_PERIOD_MS, e.TOOL_MODE_MS),
                 ("jettison", "y", "square", e.JETTISON_PERIOD_MS, e.JETTISON_MS),
                 ("tractor", "x", "square", e.TRACTOR_PERIOD_MS, e.TRACTOR_MS)]
        plays += [("touchdown", "y", "square", period, length)
                  for _f, period, length, _w in e.TD_SHAPES]
        plays += [("laser", "x", "sine", e.laser_period_ms(p / 100.0), "bed") for p in range(101)]
        plays += [("laser", "x", "sine", e.LASER_PERIOD_UNKNOWN_MS, "bed")]
        plays += [("beam", "x", "sine", p, "bed") for p in e.BEAM_PERIOD_MS.values()]
        new = [(eff, axis, wave, period, length) for eff, _p, axis, wave, period, length
               in e.CUES.values()]
        new += [("tunnel", "x", "sine", e.TUNNEL_PERIOD_MS, "bed"),
                ("ground_rush", "y", "square", e.RUSH_PERIOD_MS, "bed"),
                ("touchdown", "y", "square", 80, 160), ("touchdown", "y", "square", 100, 300)]
        every = plays + [p for p in new if p not in plays]
        for play in new:
            clash = {p[0] for p in every if p[1:] == play[1:] and p[0] != play[0]}
            self.assertEqual(clash, set(), play)

    def test_R93_every_event_has_its_own_axis_period_and_length(self):
        """13.19.11 V4: every event of 13.4, 13.10.4 and 13.16.4 (the cues), from the constants,
        as (effect, axis, period, length), the wave not counted: no (axis, period, length) belongs
        to two effects; and the table names every effect but the seven with no event."""
        e = effects
        events = [("boost", "y", e.KICK_PERIOD_MS, e.KICK_MS),               # the boost kick
                  ("hit", "x", e.HIT_PERIOD_MS, e.HIT_MS),
                  ("countermeasure", "y", e.CM_PERIOD_MS, e.CM_MS),
                  ("missile_launch", "x", e.LAUNCH_PERIOD_MS, e.LAUNCH_MS),
                  ("missile_warning", "x", e.WARN_PERIOD_MS, e.WARN_MS),      # its beat
                  ("gear", "y", e.THUNK_PERIOD_MS, e.THUNK_MS),
                  ("vtol", "x", e.THUNK_PERIOD_MS, e.THUNK_MS),
                  ("quantum", "x", e.EXIT_PERIOD_MS, e.EXIT_MS),              # the exit
                  ("engines", "y", e.ENGINES_ON_PERIOD_MS, e.ENGINES_ON_MS),
                  ("engines", "y", e.ENGINES_OFF_PERIOD_MS, e.ENGINES_OFF_MS),
                  ("module", "x", e.MODULE_PERIOD_MS, e.MODULE_MS),
                  ("tool_mode", "y", e.TOOL_MODE_PERIOD_MS, e.TOOL_MODE_MS),
                  ("jettison", "y", e.JETTISON_PERIOD_MS, e.JETTISON_MS),
                  ("tractor", "x", e.TRACTOR_PERIOD_MS, e.TRACTOR_MS)]
        events += [("touchdown", "y", period, length) for _f, period, length, _w in e.TD_SHAPES]
        self.assertEqual(len(e.TD_SHAPES), 3)
        events += [(eff, axis, period, length) for eff, _p, axis, _w, period, length
                   in e.CUES.values()]
        owners = {}
        for effect, *shape in events:
            owners.setdefault(tuple(shape), set()).add(effect)
        self.assertEqual({k: v for k, v in owners.items() if len(v) > 1}, {})
        self.assertEqual({ev[0] for ev in events}, set(e.EFFECTS) - {
            "thrust", "gunfire", "buffet", "stiffness", "laser", "beam", "ground_rush"})
        self.assertEqual((e.EXIT_PERIOD_MS, e.EXIT_MS), (100, 200))
        self.assertEqual((e.ENGINES_OFF_PERIOD_MS, e.ENGINES_OFF_MS), (70, 70))

    def test_RW2_the_table_catches_a_clash(self):
        """The check above can fail: a cue made the same as a 13.4 play is found."""
        e = effects
        plays = {("hit", "x", "square", e.HIT_PERIOD_MS, e.HIT_MS)}
        fake = ("shields", "x", "square", e.HIT_PERIOD_MS, e.HIT_MS)
        self.assertTrue(any(p[1:] == fake[1:] and p[0] != fake[0] for p in plays))


class EachCue(unittest.TestCase):
    """RW2: each cue fires on its edge, once, with its row's shape; never in the settle window."""

    def test_RW2_never_in_the_settle_window(self):
        for why in EDGES:
            table, _edge = edge_table(why, entity_changed=True)
            self.assertEqual(cues(run(table)[0]), [], why)

    def test_RW2_each_fires_once_at_its_edge_with_its_row(self):
        for why in EDGES:
            table, edge = edge_table(why)
            out = run(table)[0]
            if why == "autopilot":                 # 13.21.3 AP1: AP_CONFIRM_S after the fall
                edge = min(t for t, _v in table if t >= edge + 0.2 - 1e-9)
            self.assertEqual(cues(out), [(edge, why)], why)
            c = [c for _t, c in out if c.why == why][0]
            effect, _p, axis, wave, period, length = PLAN[why]
            self.assertEqual((c.effect, c.slot, c.axis, c.wave, c.period_ms, c.duration_ms,
                              c.magnitude, c.rank, c.min_gap_ms),
                             (effect, CUE, axis, wave, period, length, SIZE, 0, None), why)

    def test_RW2_off_in_settings_nothing_and_not_listed_dropped(self):
        import scffb_testlib as tl
        for why in EDGES:
            table, _edge = edge_table(why)
            off = tl.cfg(**{PLAN[why][0]: (False, 100)})
            out, _s, drops, _c = run(table, settings=off)
            self.assertEqual(cues(out), [], why)
            self.assertEqual(drops, [], why)

    def test_RW2_proximity_never_from_off_or_not_known_or_landed(self):
        for before, at, extra in (("OFF", "MINOR_ON", {}), (None, "MAJOR_ON", {}),
                                  ("NOMINAL", None, {}), ("MINOR_ON", "MINOR_FLASHING", {}),
                                  ("NOMINAL", "MINOR_ON", {"landed": True}),
                                  ("NOMINAL", "MAJOR_ON", {"landed": None})):
            table = rows(3.0, lambda t: dict(extra, warn_prox=before if t < EDGE_T else at))
            self.assertEqual(cues(run(table)[0]), [], (before, at, extra))

    def test_RW2_proximity_gaps_and_attack_6(self):
        """Minor, major, minor, major inside 3 s: the minor once (3.0 s after any), the majors
        1.5 s apart at least."""
        seq = [(1.0, "NOMINAL"), (1.5, "MINOR_ON"), (1.8, "MAJOR_ON"), (2.1, "MINOR_ON"),
               (2.4, "MAJOR_ON"), (2.7, "NOMINAL"), (3.4, "MAJOR_ON"), (3.7, "NOMINAL"),
               (4.4, "MINOR_ON"), (4.7, "NOMINAL"), (5.6, "MINOR_ON"), (5.9, "NOMINAL"),
               (6.5, "MINOR_ON")]

        def word(t):
            return [w for at, w in seq if at <= t + 1e-9][-1] if t >= 1.0 else "NOMINAL"
        got = cues(run(rows(7.5, lambda t: {"warn_prox": word(t)}))[0])
        whys = [(round(t, 1), w) for t, w in got]
        self.assertEqual([w for _t, w in whys],
                         ["proximity", "proximity major", "proximity major", "proximity"], whys)
        self.assertGreaterEqual(got[2][0] - got[1][0], 1.5 - 1e-9)
        self.assertGreaterEqual(got[3][0] - got[2][0], 3.0 - 1e-9)

    def test_RW2_shields_never_from_off_or_not_powered_and_gap(self):
        for before, at, extra in (("OFF", "NOMINAL", {}), ("OFF", "MAJOR_ON", {}),
                                  ("MAJOR_ON", "NOMINAL", {"power_shields": False}),
                                  ("MAJOR_ON", "NOMINAL", {"power_shields": None}),
                                  ("NOMINAL", "MAJOR_ON", {"power_shields": False}),
                                  ("MAJOR_ON", None, {}), (None, "MAJOR_ON", {})):
            table = rows(3.0, lambda t: dict(extra, warn_shld=before if t < EDGE_T else at))
            self.assertEqual(cues(run(table)[0]), [], (before, at, extra))
        flips = rows(5.0, lambda t: {"warn_shld": "MAJOR_ON" if 1.0 <= t < 1.5 or 2.0 <= t < 2.5
                                     or 4.0 <= t < 4.5 else "NOMINAL"})
        got = cues(run(flips)[0])
        ups = [t for t, w in got if w == "shields up"]
        self.assertEqual(len(ups), 2, got)                      # the one at 2.5 is inside 2.0 s
        self.assertGreaterEqual(ups[1] - ups[0], 2.0 - 1e-9)

    def test_RW2_master_mode_never_from_not_known_and_one_unknown_snapshot_bridges(self):
        self.assertEqual(cues(run(rows(3.0, lambda t: {"master": None if t < EDGE_T
                                                       else "NAV"}))[0]), [])
        # Not known for 1.1 s between SCM and NAV: no cue (the last known seen over 1.0 s ago).
        table = rows(4.0, lambda t: {"master": "SCM" if t < 1.5 else (None if t < 2.6 else "NAV")})
        self.assertEqual(cues(run(table)[0]), [])
        # Attack 3: one snapshot not known inside the switch: the cue comes.
        mid = rows(3.0, lambda t: None)[23][0]
        table = rows(3.0, lambda t: {"master": "SCM" if t < mid - 1e-9 else
                                     (None if abs(t - mid) < 1e-6 else "NAV")})
        self.assertEqual([w for _t, w in cues(run(table)[0])], ["to nav"])
        # A word that is neither SCM nor NAV is not known.
        table = rows(3.0, lambda t: {"master": "SCM" if t < EDGE_T else "TEST_MODE"})
        self.assertEqual(cues(run(table)[0]), [])

    def test_RW2_power_liftoff_switch_never_from_not_known(self):
        for values in ({"power_powerplants": None}, {"landed": None}, {"lights_on": None},
                       {"lamp": None}):
            (name, _v), = values.items()
            after = {"power_powerplants": True, "landed": False, "lights_on": True,
                     "lamp": True}[name]
            table = rows(3.0, lambda t: values if t < EDGE_T else {name: after})
            self.assertEqual(cues(run(table)[0]), [], name)
        table = rows(3.0, lambda t: {"landed": t < EDGE_T, "power_engines": False})
        self.assertEqual(cues(run(table)[0]), [])               # liftoff needs the engines

    def test_RW2_air_edge_needs_airborne_speed_and_a_step_inside_4_snapshots(self):
        for extra in ({"landed": True}, {"speed_mps": 2.0}, {"speed_mps": None}):
            table = rows(3.0, lambda t: dict(extra, atmospheric_density=1.2 if t < EDGE_T
                                             else 0.0))
            self.assertEqual(cues(run(table)[0]), [], extra)
        # The step spread over 15 snapshots (0.08 a snapshot, under 0.4 in any 4): no bump.
        table = rows(3.0, lambda t: {"atmospheric_density": min(1.2, max(0.0, round(
            (t - 1.5) / DT) * 0.08))})
        self.assertEqual(cues(run(table)[0]), [])
        # Both sides thick: no bump.
        table = rows(3.0, lambda t: {"atmospheric_density": 1.2 if t < EDGE_T else 0.5})
        self.assertEqual(cues(run(table)[0]), [])

    def test_RW2_boost_ready_armed_under_half_only_with_boost_off(self):
        table = rows(3.0, lambda t: {"boost_reserves": 0.6 if t < EDGE_T else 1.0})
        self.assertEqual(cues(run(table)[0]), [])                # never under half
        table = rows(4.0, lambda t: {"boost_reserves": 0.3 if t < EDGE_T else 1.0,
                                     "boost_engaged": t < 3.0})
        got = cues(run(table)[0])
        self.assertEqual([w for _t, w in got], ["boost ready"])
        self.assertGreaterEqual(got[0][0], 3.0 - 1e-9)           # waits for the boost to end
        table = rows(3.0, lambda t: {"boost_reserves": 0.3 if t < EDGE_T else None})
        self.assertEqual(cues(run(table)[0]), [])

    def test_RW2_fuel_never_rising_or_on_a_jump(self):
        for before, at in ((0.24, 0.26), (0.30, 0.24), (0.15, 0.09), (None, 0.24), (0.26, None)):
            table = rows(3.0, lambda t: {"fuel_hydrogen": before if t < EDGE_T else at})
            self.assertEqual(cues(run(table)[0]), [], (before, at))

    def test_RW2_switch_lights_and_night_vision_and_its_gap(self):
        table = rows(3.0, lambda t: {"lights_on": 1.5 <= t < 2.0, "lamp": t >= 2.5})
        got = cues(run(table)[0])
        self.assertEqual([w for _t, w in got], ["lights", "lights", "night vision"], got)
        table = rows(3.0, lambda t: {"lights_on": 1.5 <= t < 1.7})     # off 0.2 s later:
        self.assertEqual(len(cues(run(table)[0])), 1)                  # inside its 0.3 s gap

    def test_RW2_ping_needs_the_sensors_and_the_power_plant(self):
        a, b = rows(3.0, lambda t: None)[24][0], rows(3.0, lambda t: None)[27][0]

        def rig_at(t):
            return fx.rig(held={20} if a - 1e-6 <= t < b - 1e-6 else (),
                          pressed=(20,) if abs(t - a) < 1e-6 else ())
        for extra, want in (({}, ["ping"]), ({"power_sensors": False}, []),
                            ({"power_powerplants": False}, []), ({"power_sensors": None}, [])):
            got = cues(run(rows(3.0, lambda t: extra), rig_at=rig_at)[0])
            self.assertEqual([w for _t, w in got], want, extra)
            if want:
                self.assertAlmostEqual(got[0][0], b, places=6)    # at the release


class Autopilot(unittest.TestCase):
    """RW5: the autopilot and not a jump, a power-off or a boost."""

    @staticmethod
    def table(esp_off, safe_off, extra=None, seconds=4.0):
        """ESP off from `esp_off`, G-safe from `safe_off` (None: never); gear down, airborne."""
        def values(t):
            v = {"gear": "DEPLOYED", "esp": not (esp_off is not None and t >= esp_off - 1e-9),
                 "g_safe": not (safe_off is not None and t >= safe_off - 1e-9)}
            v.update(extra(t) if callable(extra) else (extra or {}))
            return v
        return rows(seconds, values)

    def whys(self, table):
        return [w for _t, w in cues(run(table)[0])]

    def test_RW5_never_at_a_jump_a_power_off_a_boost_or_a_second_falling(self):
        t0 = rows(4.0, lambda t: None)[30][0]
        self.assertEqual(self.whys(self.table(t0, t0, {"jump": True, "gear": "RETRACTED"})), [])
        self.assertEqual(self.whys(self.table(t0, t0, lambda t: {"power_engines": t < t0})), [])
        self.assertEqual(self.whys(self.table(t0, t0, lambda t: {"power_engines": t >= t0})), [])
        self.assertEqual(self.whys(self.table(t0, t0, {"power_powerplants": False})), [])
        self.assertEqual(self.whys(self.table(t0, t0, {"landed": True})), [])
        self.assertEqual(self.whys(self.table(t0, t0, {"esp": None})), [])
        # G-safe off for 5 s (a boost), then ESP falls: nothing.
        self.assertEqual(self.whys(self.table(6.0, 1.0, seconds=7.0)), [])
        # A second falling with only ESP back on between: nothing.
        table = self.table(t0, t0, lambda t: {"esp": not (t0 - 1e-9 <= t < 2.5 or t >= 3.0)},
                           seconds=4.0)
        self.assertEqual(self.whys(table), ["autopilot"])

    def test_RW5_both_together_and_two_snapshots_apart(self):
        # 13.21.3 AP1: the cue at the first snapshot AP_CONFIRM_S or more after the fall (3 rows
        # of 0.067 s), not at the fall.
        t = [r[0] for r in rows(4.0, lambda t: None)]
        t0 = t[30]
        got = cues(run(self.table(t0, t0))[0])
        self.assertEqual(got, [(t[33], "autopilot")])
        t2 = t[32]
        self.assertEqual(cues(run(self.table(t0, t2))[0]), [(t[35], "autopilot")])
        t5 = rows(4.0, lambda t: None)[35][0]                   # 5 snapshots, 0.335 s apart
        self.assertEqual(cues(run(self.table(t0, t5))[0]), [])
        # The Liberator's docking: gear up in SCM, no jump.
        self.assertEqual(self.whys(self.table(t0, t0, {"gear": "RETRACTED"})), ["autopilot"])

    def test_R107_the_kept_fall_plays_once_0_2_s_late_or_not_at_all(self):
        t = [r[0] for r in rows(4.0, lambda t: None)]
        t0, t1 = t[30], t[32]                      # the fall, and a snapshot 0.134 s after it
        self.assertEqual(effects.AP_CONFIRM_S, 0.2)
        # Steady: once, at the first snapshot 0.2 s or more after the fall (t[33], +0.201 s).
        self.assertEqual(cues(run(self.table(t0, t0))[0]), [(t[33], "autopilot")])
        # The engines off one, two and three snapshots after the fall: dropped.
        for k in (1, 2, 3):
            off = t[30 + k]
            self.assertEqual(self.whys(self.table(t0, t0, lambda tt, off=off: {
                "power_engines": tt < off - 1e-9})), [], k)
        # The power plant off two after; `landed` not known two after.
        self.assertEqual(self.whys(self.table(t0, t0, lambda tt: {
            "power_powerplants": tt < t1 - 1e-9})), [])
        self.assertEqual(self.whys(self.table(t0, t0, lambda tt: {
            "landed": False if tt < t1 - 1e-9 else None})), [])
        # A jump read two snapshots after, the gear up: dropped.
        self.assertEqual(self.whys(self.table(t0, t0, lambda tt: {
            "gear": "RETRACTED", "jump": tt >= t1 - 1e-9})), [])
        # ESP true again at +0.134 s: dropped; it arms again, and a second fall plays its own.
        second = t[45]
        table = self.table(t0, t0, lambda tt: {
            "esp": not (t0 - 1e-9 <= tt < t1 - 1e-9 or tt >= second - 1e-9),
            "g_safe": not (t0 - 1e-9 <= tt < t1 + 0.07 or tt >= second - 1e-9)})
        self.assertEqual(cues(run(table)[0]), [(t[48], "autopilot")])
        # ESP not known at +0.134 s: dropped.
        self.assertEqual(self.whys(self.table(t0, t0, lambda tt: {
            "esp": None} if abs(tt - t1) < 1e-6 else {})), [])
        # A settle window opening at +0.134 s: dropped, and nothing after the window.
        self.assertEqual(self.whys(self.table(t0, t0, lambda tt: {
            "entity_changed": abs(tt - t1) < 1e-6})), [])


class NothingFromNotKnownOrTheWindow(unittest.TestCase):
    """R108 (13.21.3 BO1) and R109 (ST1)."""

    @staticmethod
    def boost(values):
        return [(round(1.0 + k * STEP, 6), {"boost_reserves": r}) for k, r in enumerate(
            [1.0] * 10 + values)]          # past the first snapshot's settle window

    def test_R108_a_reading_not_known_ends_boost_readys_arming(self):
        self.assertEqual(cues(run(self.boost([0.3] + [None] * 30 + [1.0, 1.0]))[0]), [])
        self.assertEqual([w for _t, w in cues(run(self.boost([0.3, None, 0.4, 1.0]))[0])],
                         ["boost ready"])
        self.assertEqual([w for _t, w in cues(run(self.boost([0.3, 1.0]))[0])], ["boost ready"])

    def test_R109_x1_a_density_step_0_185_s_before_the_windows_end(self):
        change = 1.008
        step = round(change + limits.SETTLE_S - 0.185, 6)
        new_step = round(step + 3.1, 6)

        def at(t):
            d = 1.2 if t < step - 1e-9 else 0.0
            if t >= new_step - 1e-9:
                d = 1.2
            return {"atmospheric_density": d, "entity_changed": abs(t - change) < 1e-6}
        table = steps(6.0, at, extra_times=(change, step, new_step))
        out, state, drops, _c = run(table)
        self.assertEqual(cues(out), [(new_step, "air edge")])
        self.assertEqual(drops, [])

    def test_R109_proximity_lit_in_the_window_and_again_1_s_after_it(self):
        change = 1.008
        lit1, lit2 = round(change + 0.2, 6), round(change + limits.SETTLE_S + 1.0, 6)

        def at(t):
            lit = lit1 - 1e-9 <= t < lit1 + 0.1 or lit2 - 1e-9 <= t < lit2 + 0.1
            return {"warn_prox": "MINOR_ON" if lit else "NOMINAL",
                    "entity_changed": abs(t - change) < 1e-6}
        table = steps(4.0, at, extra_times=(change, lit1, lit2))
        out, state, drops, _c = run(table)
        self.assertEqual(cues(out), [])
        self.assertEqual(drops, [])
        self.assertEqual(state.cue_t.get("proximity"), lit1)    # marked in the window

    def test_R109_nothing_dropped_or_chosen_in_the_window(self):
        for why in EDGES:
            table, edge = edge_table(why, entity_changed=True)
            out, state, drops, _c = run(table)
            self.assertEqual(cues(out), [], why)
            self.assertEqual(drops, [], why)


class Margin(unittest.TestCase):
    """R110 (13.21.3 CM1): slot 24 is free for the next cue only when the governor's record of the
    last is gone, so CUE_MARGIN_S is at least one tick."""

    def test_R110_the_margin_is_at_least_a_tick(self):
        self.assertGreaterEqual(effects.CUE_MARGIN_S, limits.TICK_S)

    def test_R110_no_slot_24_send_over_a_live_record(self):
        import scffb_testlib as tl
        from scffb import base, governor
        hits, sends = [], []
        orig = governor.Governor._play

        def play(gov, now, cmd, magnitude):
            if cmd.slot == CUE:
                sends.append((round(now, 3), cmd.why))
                rec = gov._live.get(CUE)
                if rec is not None:
                    hits.append((round(now, 3), rec.why if hasattr(rec, "why") else rec.effect,
                                 round(rec.end, 3), cmd.why))
            return orig(gov, now, cmd, magnitude)
        governor.Governor._play = play
        try:
            clock = tl.Clock(0.0)
            fake = base.FakeBase(clock)
            fake.open()
            gov = governor.Governor(fake, clock)
            fall = 1.0                         # the fuel mark crossed at 1.0 s, on a tick
            k, now = 0, 0.0
            while now < 3.0:
                clock.set(round(now, 9))
                k += 1
                values = {"fuel_hydrogen": 0.26 if now < fall - 1e-9 else 0.24,
                          # a switch flips at every snapshot after it: a candidate each time
                          "lights_on": bool(k % 2) if now > fall + 1e-9 else False}
                i = fx.seated(k, round(now, 6), **values)
                gov.tick(i, 0.0, tl.ON._replace(rig=fx.rig()), None)
                now = round(now + limits.TICK_S, 9)
        finally:
            governor.Governor._play = orig
        self.assertIn((1.0, "fuel quarter"), sends)
        self.assertTrue([s for s in sends if s[1] == "lights"], sends)
        self.assertEqual(hits, [])


class Chooser(unittest.TestCase):
    """RW4: one cue a snapshot by priority, none while the slot is busy, a loser dropped and
    listed, never late."""

    def test_RW4_shields_down_beats_proximity_major_whose_gap_moves(self):
        def values(t):
            if t < EDGE_T:
                return {}
            v = {"warn_shld": "MAJOR_ON"}
            v["warn_prox"] = ("MAJOR_ON" if t < 2.0 else "NOMINAL" if t < 2.5 else "MINOR_ON"
                              if t < 2.8 else "NOMINAL" if t < 3.0 else "MAJOR_ON")
            return v
        out, state, drops, _c = run(rows(4.0, values))
        self.assertEqual([w for _t, w in cues(out)], ["shields down"])
        self.assertEqual([d for _t, d in drops], [{"effect": "proximity",
                                                   "why": "proximity major"}])
        self.assertIsNotNone(state.cue_t.get("proximity major"))

    def test_RW4_a_switch_40_ms_into_a_power_cue_is_dropped_never_late(self):
        table = [(round(k * DT, 6), {"power_powerplants": False}) for k in range(25)]
        t0 = table[-1][0] + DT
        table += [(round(t0, 6), {}), (round(t0 + 0.04, 6), {"lights_on": True})]
        table += [(round(t0 + 0.04 + k * DT, 6), {"lights_on": True}) for k in range(1, 15)]
        out, state, drops, _c = run(table)
        self.assertEqual([w for _t, w in cues(out)], ["power on"])
        self.assertEqual(drops, [(round(t0 + 0.04, 6), {"effect": "switch", "why": "lights"})])
        self.assertEqual(state.dropped, [])                     # emptied at the next tick

    def test_RW4_dropped_is_emptied_by_the_next_call_of_wanted(self):
        state = effects.State()
        state.dropped = [{"effect": "switch", "why": "lights"}]
        i = fx.seated(1, 0.0)
        effects.wanted(i, None, state)
        self.assertEqual(state.dropped, [])
        state.dropped = [{"effect": "switch", "why": "lights"}]
        effects.wanted(i, None, state)                          # the same snapshot again
        self.assertEqual(state.dropped, [])

    def test_RW4_no_cue_while_the_slot_is_busy(self):
        state = effects.State()
        state.cue_busy = 10.0
        self.assertIsNone(effects.choose(state, [("lights", ("switch",))], 9.99))
        self.assertEqual(state.dropped, [{"effect": "switch", "why": "lights"}])
        self.assertIsNotNone(effects.choose(state, [("lights", ("switch",))], 10.0))
        self.assertAlmostEqual(state.cue_busy, 10.0 + 0.020 + effects.CUE_MARGIN_S)

    def test_RW4_2000_random_runs_never_overlap_on_slot_24(self):
        """Every cue rule firing at random, snapshots 20 to 120 ms apart, each handed to the
        governor 0 to 0.3 s after it arrived, the ping's button pressed at random: no two
        commands on slot 24 have overlapping spans (by the tick clock), on one axis or two; no
        call gives two."""
        rnd = random.Random(20261213)
        fields = {"warn_prox": ("NOMINAL", "MINOR_ON", "MAJOR_ON", "MINOR_FLASHING", "OFF", None),
                  "warn_shld": ("NOMINAL", "MAJOR_ON", "MAJOR_FLASHING", "OFF"),
                  "esp": (True, False), "g_safe": (True, False), "master": ("SCM", "NAV", None),
                  "power_powerplants": (True, False), "atmospheric_density": (0.0, 1.2),
                  "landed": (False, True), "lights_on": (False, True), "lamp": (False, True),
                  "boost_reserves": (0.3, 1.0), "fuel_hydrogen": (0.26, 0.24, 0.11, 0.09),
                  "g_force": (1.0, 203.94), "speed_mps": (100.0, 120.0)}
        played = dropped = 0
        for _run in range(2000):
            t, table, ages, values, presses = 0.0, [], [], {}, {}
            for k in range(30):
                if k > 8:
                    for name, choices in fields.items():
                        if rnd.random() < 0.3:
                            values[name] = rnd.choice(choices)
                    if rnd.random() < 0.3:
                        presses[round(t, 6)] = True
                table.append((round(t, 6), dict(values)))
                ages.append(rnd.uniform(0.0, 0.3))
                t += rnd.uniform(0.02, 0.12)
            held = {"on": False}

            def rig_at(now, presses=presses, held=held):
                if presses.get(round(now, 6)) and not held["on"]:
                    held["on"] = True
                    return fx.rig(held={20}, pressed=(20,))
                held["on"] = False
                return fx.rig()
            out, _s, drops, calls = run(table, rig_at=rig_at, ages=ages)
            for got in calls:
                self.assertLessEqual(len([c for c in got if c.slot == CUE]), 1)
            spans = sorted((now, now + c.duration_ms / 1000.0) for now, c in out
                           if c.slot == CUE)
            for (a0, a1), (b0, _b1) in zip(spans, spans[1:]):
                self.assertGreaterEqual(b0, a1 - 1e-9, spans)
            played += len(spans)
            dropped += len(drops)
        self.assertGreater(played, 2000)
        self.assertGreater(dropped, 500)


class Tunnel(unittest.TestCase):
    """RW3 on made tunnels."""

    START = round(15 * DT, 6)              # a snapshot's time: 1.005 s

    @classmethod
    def made(cls, length, after=1.5, v0=166.2, g_at=None, start=None, master="NAV"):
        """NAV flight at v0 from 0; the jump point at `start` (203.94 G); the speed fixed for
        `length` s with G from `g_at(t)` (default 1.0); then the speed moving."""
        start = cls.START if start is None else start

        def values(t):
            if t < start - 1e-9:
                return {"master": master, "speed_mps": v0, "g_force": 1.0}
            if abs(t - start) < 1e-6:
                return {"master": master, "speed_mps": v0, "g_force": 203.94}
            if t < start + length - 1e-9:
                return {"master": master, "speed_mps": v0,
                        "g_force": g_at(t) if g_at else 1.0}
            return {"master": master, "speed_mps": v0 + 40.0, "g_force": 1.0}
        return rows(start + length + after, values)

    def test_RW3_never_in_scm_or_landed_or_speed_not_known(self):
        self.assertEqual(cues(run(self.made(4.0, master="SCM"))[0]), [])
        table = [(t, dict(v, landed=True)) for t, v in self.made(4.0)]
        self.assertEqual(cues(run(table)[0]), [])
        table = [(t, dict(v, speed_mps=None)) for t, v in self.made(4.0)]
        self.assertEqual(cues(run(table)[0]), [])

    def test_RW3_a_90_s_tunnel_entry_bed_no_thrust_exit(self):
        rnd = random.Random(7)
        gs = {}

        def g_at(t):
            return gs.setdefault(round(t, 6), rnd.uniform(0.2, 60.0))
        table = self.made(90.0, g_at=g_at)
        out, state, _d, calls = run(table)
        self.assertEqual([w for _t, w in cues(out)], ["tunnel entry", "tunnel exit"])
        start = self.START
        self.assertEqual(cues(out)[0][0], start)
        inside = [c for (t, _v), got in zip(table, calls) for c in got
                  if start <= t < start + 90.0]
        self.assertEqual([c for c in inside if c.effect in ("thrust", "stiffness")], [])
        # The bed: from 0.5 s, its size 70 x clamp((Gt - 5) / 40), Gt filtered here again.
        gt, gt_t, beds = 0.0, start, 0
        for (t, v), got in zip(table, calls):
            if not start < t < start + 90.0 - 1e-9:
                continue
            g = min(max(v["g_force"], 0.0), 80.0)
            gt += (g - gt) * (1.0 - math.exp(-(t - gt_t) / 0.3))
            gt_t = t
            bed = [c for c in got if c.effect == "tunnel"]
            want = SIZE * min(1.0, max(0.0, (gt - 5.0) / 40.0))
            if t - start < 0.5 - 1e-9 or want <= 0:
                self.assertEqual(bed, [], t)
                continue
            beds += 1
            self.assertEqual((bed[0].slot, bed[0].axis, bed[0].wave, bed[0].period_ms,
                              bed[0].rank, bed[0].why), (9, "x", "sine", 65, 2, "tunnel"))
            self.assertAlmostEqual(bed[0].magnitude, want, places=6)
        self.assertGreater(beds, 1000)
        self.assertIsNone(state.tunnel)

    def test_RW3_the_shared_filtered_g_is_0_at_the_close(self):
        table = self.made(30.0, g_at=lambda t: 40.0)
        state = effects.State()
        prev = None
        for k, (t, v) in enumerate(table):
            i = fx.seated(k + 1, t, **v)
            was = state.tunnel
            effects.wanted(i, prev, state)
            if was is not None and state.tunnel is None:
                # The closing snapshot: 0 then one step of the filter toward its G (1.0).
                self.assertLess(state.g_filtered, 1.0)
                break
            prev = i
        else:
            self.fail("the tunnel never closed")

    def test_RW3_a_4_s_tunnel_and_a_151_s_tunnel_have_no_exit(self):
        out, state, _d, _c = run(self.made(4.0))
        self.assertEqual([w for _t, w in cues(out)], ["tunnel entry"])
        out, state, _d, calls = run(self.made(151.0))
        self.assertEqual([w for _t, w in cues(out)], ["tunnel entry"])
        self.assertIsNone(state.tunnel)
        # Closed at 150 s: nothing of the tunnel after it, and thrust free to come back.
        late = [c for (t, _v), got in zip(self.made(151.0), calls) for c in got
                if t >= self.START + 150.0 + 1e-9 and c.effect == "tunnel"]
        self.assertEqual(late, [])

    def test_R106_g_not_known_for_1_2_s_quiets_it_and_it_goes_on(self):
        # Was RW3 "closes it silently"; 13.21.3 TN1: quiet from 1 s of G not known, the bed back
        # after it, the exit thump at the speed's move.
        table = self.made(40.0, g_at=lambda t: None if 30.0 <= t < 31.2 else 20.0)
        out, state, _d, calls = run(table)
        self.assertEqual([w for _t, w in cues(out)], ["tunnel entry", "tunnel exit"])
        beds = [t for (t, _v), got in zip(table, calls) for c in got
                if c.effect == "tunnel" and c.continuous]
        self.assertEqual([t for t in beds if 31.0 + 1e-6 < t < 31.2 - 1e-9], [])
        self.assertTrue([t for t in beds if 31.2 - 1e-9 <= t < 31.7], beds[-3:])
        table = self.made(40.0, g_at=lambda t: None if 30.0 <= t < 30.9 else 20.0)
        self.assertEqual([w for _t, w in cues(run(table)[0])], ["tunnel entry", "tunnel exit"])

    def test_R106_a_seat_change_inside_quiets_it_and_it_goes_on(self):
        # Was RW3 "closes it silently" (only "tunnel entry"); now the window is a quiet stretch.
        change = rows(40, lambda t: None)[400][0]
        table = [(t, dict(v, entity_changed=abs(t - change) < 1e-6))
                 for t, v in self.made(40.0, g_at=lambda t: 20.0)]
        out, state, _d, calls = run(table)
        self.assertEqual([w for _t, w in cues(out)], ["tunnel entry", "tunnel exit"])
        beds = [t for (t, _v), got in zip(table, calls) for c in got
                if c.effect == "tunnel" and c.continuous]
        self.assertTrue([t for t in beds if t < change])
        self.assertEqual([t for t in beds if change - 1e-9 <= t < change + 0.5 - 1e-9], [])
        self.assertTrue([t for t in beds if change + 0.5 - 1e-9 <= t < change + 1.0], beds[-3:])
        self.assertIsNone(state.tunnel)

    def test_RW3_v0_follows_for_half_a_second_then_is_fixed(self):
        def values(t):
            v = 166.2 + (3.0 if t >= 1.2 else 0.0) + (5.0 if t >= 1.6 else 0.0)
            return {"master": "NAV", "speed_mps": v, "g_force": 203.94 if abs(t - 1.005) < 0.04
                    else 10.0}
        out, state, _d, _c = run(rows(2.5, values))
        self.assertEqual([w for _t, w in cues(out)], ["tunnel entry"])
        self.assertIsNone(state.tunnel)                          # the step at 1.6 s closed it


class TunnelGoesOn(unittest.TestCase):
    """R106 (13.21.3 TN1): a tunnel is kept until the speed is seen to move or 150 s; quiet (no
    bed, no thump) in the settle window, with G lost over 1 s and with the speed not known;
    `thrust` and `stiffness` off from its opening to its end, quiet or not."""

    OPEN = Tunnel.START                    # 1.005 s: 203.94 G

    @classmethod
    def stream(cls, frozen=60.0, change=None, g_none=None, v_none=None, after_g=9.0):
        """NAV at 166.2 m/s, G 9 (thrust at its full load) before; the jump point at OPEN; G 20 and
        the speed frozen until `frozen`, then the speed moving and G `after_g`. `change`: a seat
        change at that snapshot; `g_none` / `v_none`: (a, b) with g_force / speed_mps not known."""
        def at(t):
            v = {"master": "NAV", "speed_mps": 166.2, "g_force": 9.0}
            if abs(t - cls.OPEN) < 1e-6:
                v["g_force"] = 203.94
            elif cls.OPEN < t < frozen - 1e-9:
                v["g_force"] = 20.0
            elif t >= frozen - 1e-9:
                v.update(speed_mps=170.0, g_force=after_g)
            if change is not None and abs(t - change) < 1e-6:
                v["entity_changed"] = True
            if g_none and g_none[0] - 1e-9 <= t < g_none[1] - 1e-9:
                v["g_force"] = None
            if v_none and v_none[0] - 1e-9 <= t < v_none[1] - 1e-9:
                v["speed_mps"] = None
            return v
        return rows(frozen + 2.0, at)

    def check(self, table, quiet_end, words=("tunnel entry", "tunnel exit"), end=60.0):
        out, state, _d, calls = run(table)
        got = cues(out)
        self.assertEqual([w for _t, w in got], list(words))
        for (t, _v), cmds in zip(table, calls):
            if self.OPEN - 1e-9 <= t < end - 1e-9:
                self.assertEqual([c.effect for c in cmds if c.effect in ("thrust", "stiffness")],
                                 [], t)
        beds = [t for (t, _v), cmds in zip(table, calls) for c in cmds
                if c.effect == "tunnel" and c.continuous]
        if quiet_end is not None:
            back = [t for t in beds if quiet_end - 1e-9 <= t]
            self.assertTrue(back and back[0] < quiet_end + 0.5, (quiet_end, back[:2]))
        self.assertIsNone(state.tunnel)
        return got, beds, calls

    def test_R106_a_seat_change_at_10_05_s(self):
        change = min(t for t, _v in rows(12.0, lambda t: None) if t >= 10.05 - 1e-9)
        table = self.stream(change=change)
        _got, beds, _c = self.check(table, change + limits.SETTLE_S)
        self.assertEqual([t for t in beds if change - 1e-9 <= t < change + limits.SETTLE_S - 1e-9],
                         [])

    def test_R106_g_not_known_from_10_0_to_11_2_s(self):
        table = self.stream(g_none=(10.0, 11.2))
        _got, beds, _c = self.check(table, 11.2)
        self.assertEqual([t for t in beds if 11.0 + 1e-6 < t < 11.2 - 1e-9], [])

    def test_R106_the_speed_not_known_from_30_to_40_s_then_back_at_v0(self):
        table = self.stream(v_none=(30.0, 40.0))
        got, beds, _c = self.check(table, 40.0)
        self.assertEqual([w for t, w in got if 29.9 < t < 40.5], [])
        self.assertEqual([t for t in beds if 30.0 - 1e-9 <= t < 40.0 - 1e-9], [])
        self.assertGreater(got[-1][0], 60.0 - 1e-9)             # the thump at the speed's move

    def test_R106_an_end_inside_a_settle_window_has_no_thump(self):
        change = min(t for t, _v in rows(62.0, lambda t: None) if t >= 59.9 - 1e-9)
        table = self.stream(change=change)
        self.check(table, None, words=("tunnel entry",))

    def test_R106_frozen_for_151_s_ends_silently_at_150_s_and_thrust_comes_back(self):
        table = self.stream(frozen=152.5)
        got, beds, calls = self.check(table, None, words=("tunnel entry",),
                                      end=self.OPEN + 150.0)
        after = [t for (t, _v), cmds in zip(table, calls) for c in cmds
                 if c.effect == "thrust" and t >= self.OPEN + 150.0 - 1e-9]
        self.assertTrue(after and after[0] < self.OPEN + 150.0 + 0.1, after[:2])
        self.assertEqual([t for t in beds if t >= self.OPEN + 150.0 - 1e-9], [])

    def test_R106_a_slam_whose_speed_moves_at_once_ends_in_3_snapshots_silently(self):
        def at(t):
            v = {"master": "NAV", "speed_mps": 166.2, "g_force": 9.0}
            if abs(t - self.OPEN) < 1e-6:
                v["g_force"] = 203.94
            elif t > self.OPEN:
                v.update(speed_mps=166.2 - 10.0 * (t - self.OPEN), g_force=9.0)
            return v
        table = rows(3.0, at)
        state, prev, ends = effects.State(), None, []
        for k, (t, values) in enumerate(table):
            i = fx.seated(k + 1, t, **values)
            was = state.tunnel
            effects.wanted(i, prev, state)
            if was is not None and state.tunnel is None:
                ends.append(t)
            prev = i
        # v0 follows the newest reading for 0.5 s (to 7 rows), so the move counts from the 8th:
        # the third moved snapshot is the 10th row after the opening.
        self.assertEqual(ends, [round(self.OPEN + 10 * DT, 6)])
        self.assertEqual([w for _t, w in cues(run(table)[0])], ["tunnel entry"])


class GroundRush(unittest.TestCase):
    """RW6."""

    @staticmethod
    def table(at, seconds=4.0):
        return rows(seconds, lambda t: dict({"gear": "DEPLOYED"}, **at(t)))

    def rush(self, table, **kw):
        out = run(table, **kw)[0]
        return [round(t, 6) for t, c in out if c.effect == "ground_rush"], out

    def test_RW6_never_at_9_m_s_or_in_a_landing_or_with_a_reading_not_known(self):
        on, _o = self.rush(self.table(lambda t: {"radar_altitude_m": 30.0,
                                                 "vertical_speed_mps": -9.0}))
        self.assertEqual(on, [])
        # A landing's last 3 s from W9's spread: 9.6 m/s at most, under 2 at the end.
        def landing(t):
            alt = max(0.5, 30.0 - 9.6 * max(0.0, t - 1.0))
            return {"radar_altitude_m": alt, "vertical_speed_mps": -9.6 if alt > 5.0 else -1.5}
        self.assertEqual(self.rush(self.table(landing))[0], [])
        for gone in ({"radar_altitude_m": None}, {"vertical_speed_mps": None}, {"landed": None},
                     {"landed": True}, {"radar_altitude_m": 0.0}):
            values = dict({"radar_altitude_m": 21.0, "vertical_speed_mps": -20.0}, **gone)
            self.assertEqual(self.rush(self.table(lambda t: values))[0], [], gone)

    def test_RW6_on_at_21_m_and_20_m_s_and_its_shape(self):
        on, out = self.rush(self.table(lambda t: {"radar_altitude_m": 21.0,
                                                  "vertical_speed_mps": -20.0}))
        self.assertTrue(on)
        c = [c for _t, c in out if c.effect == "ground_rush"][0]
        self.assertEqual((c.slot, c.axis, c.wave, c.period_ms, c.rank, c.magnitude, c.continuous,
                          c.why), (12, "y", "square", 35, 1, SIZE, True, "ground rush"))

    def test_RW6_the_0_3_s_before_it_clears_and_a_flicker_keeps_it(self):
        def at(t):
            sink = 20.0 if t < 2.0 else (5.0 if t < 2.2 else (20.0 if t < 2.5 else 5.0))
            return {"radar_altitude_m": 21.0, "vertical_speed_mps": -sink}
        on, _o = self.rush(self.table(at))
        clear = min(t for t in (r[0] for r in self.table(at)) if t >= 2.5)
        self.assertGreater(max(on), clear + 0.3 - DT - 1e-9)       # held for 0.3 s ...
        self.assertLess(max(on), clear + 0.3)                      # ... and no longer
        self.assertTrue(any(2.0 <= t < 2.5 for t in on))           # the 0.2 s flicker kept it

    def test_RW6_no_gunfire_while_it_is_on_and_gunfire_back_when_it_clears(self):
        def at(t):
            return {"radar_altitude_m": 21.0, "vertical_speed_mps": -20.0 if t < 2.5 else -1.0}
        table = self.table(at)
        out, _s, _d, calls = run(table, rig_at=lambda t: fx.rig(held={1}))
        for (t, _v), got in zip(table, calls):
            names = {c.effect for c in got}
            self.assertFalse({"gunfire", "ground_rush"} <= names, t)
        rush_t = [t for t, c in out if c.effect == "ground_rush"]
        gun_t = [t for t, c in out if c.effect == "gunfire"]
        self.assertTrue(rush_t and gun_t)
        self.assertAlmostEqual(min(t for t in gun_t if t > max(rush_t)) - max(rush_t), DT,
                               places=6)
        import scffb_testlib as tl
        off = tl.cfg(ground_rush=(False, 100))
        out = run(table, rig_at=lambda t: fx.rig(held={1}), settings=off)[0]
        self.assertTrue(all(c.effect != "ground_rush" for _t, c in out))
        self.assertGreater(len([1 for _t, c in out if c.effect == "gunfire"]), 40)

    def test_RW6_never_in_the_settle_window(self):
        table = self.table(lambda t: {"radar_altitude_m": 21.0, "vertical_speed_mps": -20.0,
                                      "entity_changed": 1.5 <= t < 1.6})
        on, _o = self.rush(table)
        self.assertFalse(any(1.5 <= t < 2.0 for t in on))


    def test_R85_a_radar_altitude_at_or_under_0_clears_it_and_never_starts_it(self):
        """13.19 T3 (Z6): on at 21 m sinking 20; then 0, -19, -41, -63 m (half a second each):
        nothing from 0.3 s after the first reading at or under 0, at any sink; then 15 m sinking
        20: on again at once. Snapshots 63 ms apart."""
        def at_sink(sink):
            def at(t):
                if t < 2.0:
                    return {"radar_altitude_m": 21.0, "vertical_speed_mps": -20.0}
                if t < 4.0:
                    alt = (0.0, -19.0, -41.0, -63.0)[min(3, int((t - 2.0) / 0.5))]
                    return {"radar_altitude_m": alt, "vertical_speed_mps": sink}
                return {"radar_altitude_m": 15.0, "vertical_speed_mps": -20.0}
            return at
        table = steps(5.0, at_sink(-21.0))
        first_low = min(t for t, _v in table if t >= 2.0)
        back = min(t for t, _v in table if t >= 4.0)
        for sink in (-21.0, -5.0, -60.0, 3.0, None):
            with self.subTest(sink=sink):
                on, _o = self.rush(steps(5.0, at_sink(sink)))
                self.assertTrue(any(1.0 < t < 2.0 for t in on))                 # on above 0
                self.assertEqual([t for t in on if first_low + 0.3 - 1e-9 <= t < back], [])
                self.assertIn(back, on)                                        # on again
        # A first reading at or under 0 never starts it, at any sink.
        for alt, vs in ((0.0, -100.0), (-5.0, -50.0), (-63.0, -21.0)):
            values = {"radar_altitude_m": alt, "vertical_speed_mps": vs}
            self.assertEqual(self.rush(steps(3.0, lambda t: values))[0], [], values)

    def test_R85_runs_under_0_end_it_each_time_above_0_starts_it(self):
        """The Reviewer's attack 4: runs of 0.378 s at -15 m and of 0.126 s at +15 m, the sink 20:
        on only from a reading above 0, off 0.3 s into each run under 0."""
        def alt(t):
            return 15.0 if (t - 1.008) % 0.504 < 0.126 - 1e-9 else -15.0
        table = steps(5.0, lambda t: {"radar_altitude_m": alt(t) if t >= 1.008 - 1e-9 else 15.0,
                                      "vertical_speed_mps": -20.0})
        on, _o = self.rush(table)
        lows, run_start = {}, None
        for t, v in table:
            if v["radar_altitude_m"] <= 0:
                run_start = t if run_start is None else run_start
                lows[t] = run_start
            else:
                run_start = None
        self.assertTrue(any(t in lows for t in on))                  # held into a run ...
        for t in on:
            if t in lows:
                self.assertLess(t - lows[t], 0.3 - 1e-9, t)          # ... for under 0.3 s
        starts = [t for (t, _v), (t0, _v0) in zip(table[1:], table) if t in on and t0 not in on]
        self.assertTrue(starts)
        for t in starts:
            self.assertNotIn(t, lows, t)                             # on only above 0


class LiftoffAndRanks(unittest.TestCase):
    """13.19 T4 (R86): no proximity candidate for PROX_LIFTOFF_S after a lift-off; T5 (R87):
    autopilot 3, proximity major 5. Snapshots 63 ms apart."""
    LIFT = 2.016                                     # 32 snapshots in, past the settle window

    def lift(self, light, landed_before=True, seconds=9.0, extra_times=()):
        """`landed` `landed_before` until LIFT, false from it; `warn_prox` light(t - LIFT)."""
        def at(t):
            return {"landed": landed_before if t < self.LIFT - 1e-9 else False,
                    "warn_prox": light(round(t - self.LIFT, 6))}
        return run(steps(seconds, at, extra_times))

    def test_R86_the_constant(self):
        self.assertEqual(effects.PROX_LIFTOFF_S, 5.0)

    def test_R86_a_the_light_in_the_lift_offs_own_snapshot(self):
        out, state, drops, _c = self.lift(lambda dt: "MAJOR_ON" if dt >= 0 else "NOMINAL",
                                          seconds=4.0)
        self.assertEqual(cues(out), [(self.LIFT, "liftoff")])
        self.assertEqual(drops, [])
        self.assertEqual(state.dropped, [])
        self.assertNotIn("proximity", state.cue_t)
        self.assertNotIn("proximity major", state.cue_t)
        self.assertEqual(state.prox_lift_t, self.LIFT)

    def test_R86_b_lit_inside_the_window_and_still_lit_after_it(self):
        """The light lights 2.0 s after the lift-off and is still lit at 5.1 s: no cue but the
        lift-off's, nothing marked or dropped (no edge after the window)."""
        out, state, drops, _c = self.lift(lambda dt: "MAJOR_ON" if dt >= 2.0 - 1e-9 else
                                          "NOMINAL")
        self.assertEqual(cues(out), [(self.LIFT, "liftoff")])
        self.assertEqual(drops, [])
        self.assertNotIn("proximity major", state.cue_t)

    def test_R86_c_a_step_after_the_window_plays_and_5_0_s_is_outside(self):
        out = self.lift(lambda dt: "NOMINAL" if dt < 2.0 - 1e-9 else
                        "MINOR_ON" if dt < 6.0 - 1e-9 else "MAJOR_ON")[0]
        major = min(t for t, _w in cues(out) if t > self.LIFT)
        self.assertEqual([w for _t, w in cues(out)], ["liftoff", "proximity major"])
        self.assertTrue(self.LIFT + 6.0 - 1e-6 <= major < self.LIFT + 6.0 + STEP)
        # A lighting from NOMINAL exactly PROX_LIFTOFF_S after the lift-off plays.
        edge = round(self.LIFT + 5.0, 6)
        out = self.lift(lambda dt: "MINOR_ON" if dt >= 5.0 - 1e-9 else "NOMINAL",
                        extra_times=(edge,))[0]
        self.assertEqual(cues(out), [(self.LIFT, "liftoff"), (edge, "proximity")])

    def test_R86_d_landed_from_not_known_is_no_lift_off(self):
        out, state, _d, _c = self.lift(lambda dt: "MAJOR_ON" if dt >= 0 else "NOMINAL",
                                       landed_before=None, seconds=4.0)
        self.assertEqual(cues(out), [(self.LIFT, "proximity major")])
        self.assertIsNone(state.prox_lift_t)

    def test_R87_autopilot_beats_proximity_major_in_one_snapshot(self):
        """Autoland's start (Z8): ESP and G-safe fall with the gear down, and the light goes major
        the light goes major at the snapshot the kept fall gives its candidate (AP_CONFIRM_S
        after it, 13.21.3 AP1): `autopilot` plays, `proximity major` is dropped and listed."""
        fall = 2.016
        given = fall + 4 * STEP                    # the first snapshot 0.2 s or more after it

        def at(t):
            on = t < fall - 1e-9
            return {"gear": "DEPLOYED", "esp": on, "g_safe": on,
                    "warn_prox": "MAJOR_ON" if t >= given - 1e-9 else "NOMINAL"}
        out, state, drops, _c = run(steps(4.0, at))
        self.assertEqual(cues(out), [(round(given, 6), "autopilot")])
        self.assertEqual(drops, [(round(given, 6),
                                  {"effect": "proximity", "why": "proximity major"})])
        self.assertEqual((effects.CUES["autopilot"][1], effects.CUES["proximity major"][1]),
                         (3, 5))


class Touchdown(unittest.TestCase):
    """RW7: three shapes by `worst`, one size."""

    @staticmethod
    def landing(sink):
        rest = fx.REST

        def values(t):
            if t < 1.6:
                return {"landed": True, "radar_altitude_m": rest, "gear": "DEPLOYED"}
            if t < 2.6:
                return {"radar_altitude_m": rest + 3.0, "gear": "DEPLOYED"}
            alt = max(rest, rest + 3.0 - sink * (t - 2.6))
            return {"radar_altitude_m": alt, "gear": "DEPLOYED", "vertical_speed_mps": -sink}
        return rows(2.6 + 3.0 / sink + 0.5, values)

    def test_RW7_the_three_bands(self):
        for sink, want in ((0.5, (60, 120, "touchdown")), (2.0, (80, 160, "touchdown firm")),
                           (4.9, (80, 160, "touchdown firm")), (5.0, (100, 300, "touchdown hard")),
                           (9.6, (100, 300, "touchdown hard"))):
            got = [c for _t, c in run(self.landing(sink))[0] if c.effect == "touchdown"]
            self.assertEqual(len(got), 1, sink)
            self.assertEqual((got[0].period_ms, got[0].duration_ms, got[0].why), want, sink)
            self.assertEqual((got[0].slot, got[0].axis, got[0].wave, got[0].magnitude),
                             (4, "y", "square", SIZE), sink)


class EveryNumberEachSide(unittest.TestCase):
    """R111 (plan 13.21.3 MU1): every number of sections 13.16.4 and 13.16.5 pinned as a literal,
    typed from the plan, and for each number a rule compares against, one case at the number and
    one half a step on its other side (a step: what T758's mutation run moved it by; 2.95 and 3.0 s
    for a 3.0 s gap, 149.5 and 150 G), each through the rule itself on a fresh State. So a number
    moved one step either way fails a case here even without the pin."""

    # The numbers of 13.16.4 (with 13.19's T4 and 13.21's AP1) and 13.16.5, as the plan writes them.
    NUMBERS = {"CUE_SLOT": 24, "CUE_PCT": SIZE, "CUE_MARGIN_S": 0.05,
               "TUNNEL_G": 150.0, "TUNNEL_ARM_S": 0.5, "TUNNEL_MOVED_MPS": 0.5,
               "TUNNEL_MOVED_N": 3, "TUNNEL_EXIT_AFTER_S": 20.0, "TUNNEL_MAX_S": 150.0,
               "TUNNEL_G_LOST_S": 1.0, "TUNNEL_PCT": SIZE, "TUNNEL_PERIOD_MS": 65,
               "TUNNEL_G_MAX": 80.0, "TUNNEL_G_TAU_S": 0.3, "TUNNEL_G_FLOOR": 5.0,
               "TUNNEL_G_FULL": 45.0,
               "RUSH_SINK_ON": 10.0, "RUSH_TIME_ON_S": 2.0, "RUSH_SINK_OFF": 8.0,
               "RUSH_TIME_OFF_S": 2.5, "RUSH_CLEAR_S": 0.3, "RUSH_PCT": SIZE, "RUSH_PERIOD_MS": 35,
               "AP_WINDOW_S": 0.3, "AP_CONFIRM_S": 0.2, "PROX_LIFTOFF_S": 5.0,
               "MASTER_SEEN_S": 1.0,
               "AIR_STEP": 0.4, "AIR_THIN": 0.02, "AIR_SPEED_MPS": 3.0, "AIR_LOOKBACK": 4,
               "BOOST_ARM_BELOW": 0.5, "BOOST_FULL": 0.995,
               "FUEL_MARKS": ((0.25, "fuel quarter"), (0.10, "fuel tenth")),
               "FUEL_MAX_FALL": 0.05,
               "PING_PCT": SIZE, "PING_PERIOD_MS": 100, "PING_MS": 100, "PING_GAP_MS": 1000,
               "TD_SHAPES": ((5.0, 100, 300, "touchdown hard"), (2.0, 80, 160, "touchdown firm"),
                             (0.0, 60, 120, "touchdown")),
               "TD_PCT": (SIZE, SIZE),
               "MINOR": ("MINOR_ON", "MINOR_FLASHING"), "MAJOR": ("MAJOR_ON", "MAJOR_FLASHING")}
    GAPS = {"proximity": 3.0, "proximity major": 1.5, "shields up": 2.0, "shields down": 2.0,
            "master_mode": 1.0, "power": 3.0, "air_edge": 3.0, "liftoff": 3.0, "ping": 1.0,
            "switch": 0.3}

    def setUp(self):
        self.seq = 0

    def at(self, t, **values):
        self.seq += 1
        return fx.seated(self.seq, t, **values)

    def test_R111_the_table_pins_every_literal(self):
        for name, value in self.NUMBERS.items():
            self.assertEqual(getattr(effects, name), value, name)
        self.assertEqual(effects.CUE_GAP_S, self.GAPS)
        self.assertEqual(effects.CUES, PLAN)

    # --- the gaps (13.16.4 rows 22 and 25 to 32), each through its own rule ------------------
    # why -> (rule, the values the snapshot before, the values at the edge, the gap key)
    EDGE_OF = {"proximity": (effects._proximity, {}, {"warn_prox": "MINOR_ON"}),
               "proximity major": (effects._proximity, {}, {"warn_prox": "MAJOR_ON"}),
               "shields up": (effects._shields, {"warn_shld": "MAJOR_ON"}, {}),
               "shields down": (effects._shields, {}, {"warn_shld": "MAJOR_FLASHING"}),
               "power": (effects._power, {"power_powerplants": False}, {}),
               "liftoff": (effects._liftoff, {"landed": True}, {}),
               "switch": (effects._switch, {}, {"lights_on": True})}
    WHY = {"power": "power on", "switch": "lights"}

    def gap_case(self, key, after):
        """The rule's edge `after` s after the key was last marked (at 10.0): what it gives."""
        rule, before, edge = self.EDGE_OF[key]
        state = effects.State()
        state.cue_t[key] = 10.0
        t = 10.0 + after
        return rule(self.at(t, **edge), self.at(t - DT, **before), state)

    def test_R111_each_gap_at_its_number_and_half_a_step_under_it(self):
        for key in self.EDGE_OF:
            gap = self.GAPS[key]
            why = self.WHY.get(key, key)
            got = self.gap_case(key, gap)
            self.assertIsNotNone(got, key)
            self.assertEqual(got[0], why, key)
            self.assertIsNone(self.gap_case(key, gap - 0.05), key)

    def test_R111_master_modes_gap_and_its_1_0_s_bridge(self):
        def case(marked, seen, t):
            state = effects.State()
            if marked is not None:
                state.cue_t["master_mode"] = marked
            state.master_known = ("SCM", seen)
            return effects._master_mode(self.at(t, master="NAV"), None, state)
        self.assertEqual(case(10.0, 10.9, 11.0), ("to nav", ("master_mode",)))     # the gap
        self.assertIsNone(case(10.0, 10.9, 10.95))
        self.assertEqual(case(None, 10.0, 11.0), ("to nav", ("master_mode",)))     # MASTER_SEEN_S
        self.assertIsNone(case(None, 10.0, 11.05))

    def test_R111_air_edges_gap_step_thin_and_speed(self):
        def case(old, new, speed=100.0, marked=None, t=20.0):
            state = effects.State()
            if marked is not None:
                state.cue_t["air_edge"] = marked
            state.density.append(old)
            return effects._air_edge(self.at(t, atmospheric_density=new, speed_mps=speed), None,
                                     state)
        edge = ("air edge", ("air_edge",))
        self.assertEqual(case(1.2, 0.0, marked=17.0), edge)          # the gap, 3.0 s
        self.assertIsNone(case(1.2, 0.0, marked=17.05))
        self.assertEqual(case(0.0, 0.4), edge)                        # AIR_STEP 0.4
        self.assertIsNone(case(0.0, 0.375))
        self.assertEqual(case(0.02, 1.2), edge)                       # AIR_THIN 0.02
        self.assertIsNone(case(0.025, 1.2))
        self.assertEqual(case(1.2, 0.0, speed=3.0), edge)             # AIR_SPEED_MPS 3
        self.assertIsNone(case(1.2, 0.0, speed=2.5))
        for back, want in ((4, edge), (5, None)):                     # AIR_LOOKBACK 4 snapshots
            state = effects.State()
            for k in range(back):
                state.density.append(0.0 if k == 0 else 1.2)
            got = effects._air_edge(self.at(20.0, atmospheric_density=1.2), None, state)
            self.assertEqual(got, want, back)

    def test_R111_the_chooser_holds_the_slot_for_the_length_and_50_ms(self):
        """13.16.5 rule 3: `cue_busy` = the start + the length + 50 ms (CUE_MARGIN_S)."""
        for t, sent in ((10.125, False), (10.13, True)):
            state = effects.State()
            self.assertIsNotNone(effects.choose(state, [("liftoff", ("liftoff",))], 10.0))  # 80 ms
            got = effects.choose(state, [("lights", ("switch",))], t)
            self.assertEqual(got is not None, sent, t)

    def test_R111_ping_gap_and_never_in_the_settle_window(self):
        def pings(releases, seat_at=None):
            """Ping presses released at `releases` (each pressed 0.05 s before); rows every 0.1 s
            and at each press and release; a seat change at `seat_at`."""
            presses = [round(r - 0.05, 6) for r in releases]
            times = sorted({round(k * 0.1, 6) for k in range(41)} | set(presses) | set(releases)
                           | ({seat_at} if seat_at is not None else set()))
            table = [(t, {"entity_changed": seat_at is not None and abs(t - seat_at) < 1e-9})
                     for t in times]

            def rig_at(t):
                down = any(p - 1e-6 <= t < r - 1e-6 for p, r in zip(presses, releases))
                return fx.rig(held={20} if down else (),
                              pressed=(20,) if any(abs(t - p) < 1e-6 for p in presses) else ())
            return [(t, w) for t, w in cues(run(table, rig_at=rig_at)[0]) if w == "ping"]
        self.assertEqual(pings((1.0, 2.0)), [(1.0, "ping"), (2.0, "ping")])     # 1.0 s gap
        self.assertEqual(pings((1.0, 1.95)), [(1.0, "ping")])
        self.assertEqual(pings((0.3,)), [])                       # the first window, 0 to 0.5 s
        self.assertEqual(pings((2.45,), seat_at=2.0), [])         # a seat change's, 2.0 to 2.5
        self.assertEqual(pings((2.5,), seat_at=2.0), [(2.5, "ping")])

    def test_R111_proximitys_5_0_s_after_a_lift_off(self):
        for after, want in ((5.0, True), (4.95, False)):
            state = effects.State()
            state.prox_lift_t = 10.0
            got = effects._proximity(self.at(10.0 + after, warn_prox="MINOR_ON"),
                                     self.at(10.0 + after - DT), state)
            self.assertEqual(got is not None, want, after)

    # --- the tunnel (13.16.4 #21, read with 13.21.3 TN1) -------------------------------------
    def tunnel_from(self, state, t, **values):
        return effects.tunnel(self.at(t, **dict({"master": "NAV", "g_force": 20.0,
                                                  "speed_mps": 100.0}, **values)), state, False)

    def opened(self, g=200.0):
        state = effects.State()
        word = self.tunnel_from(state, 0.0, g_force=g)
        return state, word

    def test_R111_tunnel_opens_at_150_g(self):
        self.assertEqual(self.opened(150.0)[1], "tunnel entry")
        state, word = self.opened(149.5)
        self.assertIsNone(word)
        self.assertIsNone(state.tunnel)

    def test_R111_tunnel_v0_follows_for_0_5_s(self):
        for at, want in ((0.475, 120.0), (0.5, 100.0)):
            state, _w = self.opened()
            self.tunnel_from(state, at, speed_mps=120.0)
            self.assertEqual(state.tunnel["v0"], want, at)

    def test_R111_tunnel_moved_is_more_than_0_5_m_s_on_3_snapshots(self):
        for speed, n, ended in ((100.5, 6, False), (100.55, 3, True), (100.55, 2, False)):
            state, _w = self.opened()
            for k in range(n):
                self.tunnel_from(state, 1.0 + k * DT, speed_mps=speed)
            self.assertEqual(state.tunnel is None, ended, (speed, n))

    def test_R106_a_speed_not_known_holds_the_run_where_it_is(self):
        """TN1 step 5: neither counted as moved nor a reset (the mutation run's survivor)."""
        state, _w = self.opened()
        for t, v in ((1.0, 101.0), (1.067, None), (1.134, 101.0)):
            self.tunnel_from(state, t, speed_mps=v)
        self.assertIsNotNone(state.tunnel)              # two moved, not three
        self.tunnel_from(state, 1.2, speed_mps=101.0)
        self.assertIsNone(state.tunnel)                 # the third: the run held through it

    def test_R106_an_end_with_g_not_known_over_1_s_has_no_thump(self):
        """TN1 step 5: no exit word at a quiet end. In the settle window the chooser sends no cue
        anyway, so the quiet that shows it is G lost over 1 s (the speed known: it moved)."""
        for g_at_end, want in ((None, None), (20.0, "tunnel exit")):
            state, _w = self.opened()
            for t in (1.0, 10.0, 20.0, 25.0):
                self.tunnel_from(state, t)
            for t in (26.0, 27.0):
                self.tunnel_from(state, t, g_force=None)          # lost from 26.0
            words = [self.tunnel_from(state, t, speed_mps=101.0, g_force=g_at_end)
                     for t in (27.1, 27.2, 27.3)]
            self.assertIsNone(state.tunnel, g_at_end)
            self.assertEqual(words, [None, None, want], g_at_end)

    def test_R111_tunnel_exit_thump_from_20_s(self):
        for end, want in ((20.0, "tunnel exit"), (19.5, None)):
            state, _w = self.opened()
            for t in (1.0, 5.0, 10.0, 15.0):
                self.tunnel_from(state, t)
            words = [self.tunnel_from(state, round(end - k * DT, 6), speed_mps=101.0)
                     for k in (2, 1, 0)]
            self.assertIsNone(state.tunnel, end)
            self.assertEqual(words, [None, None, want], end)

    def test_R111_tunnel_ends_at_150_s(self):
        for last, kept in ((149.5, True), (150.0, False)):
            state, _w = self.opened()
            for t in (1.0, 50.0, 100.0, last):
                word = self.tunnel_from(state, t)
            self.assertIsNone(word, last)
            self.assertEqual(state.tunnel is not None, kept, last)

    def test_R111_tunnel_quiet_after_g_not_known_for_over_1_s(self):
        state, _w = self.opened()
        self.tunnel_from(state, 2.0)
        self.tunnel_from(state, 5.0, g_force=None)
        self.tunnel_from(state, 6.0, g_force=None)
        self.assertFalse(state.tunnel["quiet"])
        self.tunnel_from(state, 6.05, g_force=None)
        self.assertTrue(state.tunnel["quiet"])

    def test_R111_tunnel_g_clamped_at_80_before_its_filter(self):
        for g, want in ((79.5, 79.5), (80.5, 80.0)):
            state, _w = self.opened()
            for k in range(1, 100):
                self.tunnel_from(state, k * DT, g_force=g)
            self.assertAlmostEqual(state.tunnel_g, want, places=3, msg=g)

    # --- ground_rush (13.16.4 #23) -----------------------------------------------------------
    def rush(self, state, t, alt, sink):
        return effects.ground_rush(self.at(t, radar_altitude_m=alt, vertical_speed_mps=-sink),
                                   state, False)

    def test_R111_ground_rush_on_over_10_m_s_and_under_2_0_s(self):
        for alt, sink, on in ((40.0, 20.0, False), (39.0, 20.0, True),      # RUSH_TIME_ON_S
                              (5.0, 10.0, False), (5.0, 10.25, True)):      # RUSH_SINK_ON
            state = effects.State()
            self.rush(state, 1.0, alt, sink)
            self.assertEqual(state.rush_on, on, (alt, sink))

    def test_R111_ground_rush_off_under_8_m_s_or_over_2_5_s_for_0_3_s(self):
        for alt, sink, clear in ((10.0, 8.0, False), (10.0, 7.75, True),     # RUSH_SINK_OFF
                                 (25.0, 10.0, False), (25.5, 10.0, True)):   # RUSH_TIME_OFF_S
            state = effects.State()
            self.rush(state, 1.0, 10.0, 20.0)
            self.assertTrue(state.rush_on)
            for k in range(1, 8):                                  # 0.469 s of it
                self.rush(state, 1.0 + k * DT, alt, sink)
            self.assertEqual(state.rush_on, not clear, (alt, sink))
        for last, on in ((1.275, True), (1.3, False)):                       # RUSH_CLEAR_S
            state = effects.State()
            self.rush(state, 0.9, 10.0, 20.0)
            for t in (1.0, 1.2, last):
                self.rush(state, t, 10.0, 5.0)
            self.assertEqual(state.rush_on, on, last)

    # --- autopilot (13.16.4 #24 with 13.21.3 AP1) --------------------------------------------
    def autopilot(self, fall, ask):
        """Both on at 1.0, both off at `fall`; the rule asked at each time of `ask` with both
        still off: the words it gave."""
        state = effects.State()
        prev = self.at(1.0)
        effects._autopilot(prev, None, state)
        out = []
        for t in (fall,) + tuple(ask):
            now = self.at(t, esp=False, g_safe=False)
            got = effects._autopilot(now, prev, state)
            out.append(None if got is None else got[0])
            prev = now
        return out

    def test_R111_autopilot_fall_within_0_3_s_plays_0_2_s_after_it(self):
        self.assertEqual(self.autopilot(1.3, (1.475, 1.5, 1.6)), [None, None, "autopilot", None])
        self.assertEqual(self.autopilot(1.325, (1.5, 1.525, 1.6)), [None, None, None, None])

    # --- boost_ready (#30) and fuel (#33) ----------------------------------------------------
    def boost(self, values):
        state, out = effects.State(), []
        for k, r in enumerate(values):
            got = effects._boost_ready(self.at(1.0 + k * DT, boost_reserves=r), None, state)
            out.append(None if got is None else got[0])
        return [w for w in out if w]

    def test_R111_boost_ready_armed_under_0_5_and_full_at_0_995(self):
        self.assertEqual(self.boost((0.5, 1.0)), [])
        self.assertEqual(self.boost((0.475, 1.0)), ["boost ready"])
        self.assertEqual(self.boost((0.3, 0.995)), ["boost ready"])
        self.assertEqual(self.boost((0.3, 0.9925)), [])

    def test_R111_fuel_marks_and_its_largest_fall(self):
        def fuel(before, now):
            got = effects._fuel(self.at(2.0, fuel_hydrogen=now),
                                self.at(1.9, fuel_hydrogen=before), effects.State())
            return None if got is None else got[0]
        self.assertEqual(fuel(0.26, 0.25), "fuel quarter")
        self.assertIsNone(fuel(0.27, 0.255))
        self.assertEqual(fuel(0.11, 0.10), "fuel tenth")
        self.assertIsNone(fuel(0.12, 0.105))
        self.assertGreaterEqual(0.28 - 0.23, 0.05)                 # the literal is the number
        self.assertIsNone(fuel(0.28, 0.23))                        # FUEL_MAX_FALL 0.05
        self.assertEqual(fuel(0.275, 0.23), "fuel quarter")

    # --- touchdown's bands (13.16.4's last paragraph, X6) ------------------------------------
    def test_R111_touchdown_bands_at_2_and_5_m_s(self):
        for sink, want in ((1.95, "touchdown"), (2.0, "touchdown firm"),
                           (4.95, "touchdown firm"), (5.0, "touchdown hard")):
            got = [c.why for _t, c in run(Touchdown.landing(sink))[0] if c.effect == "touchdown"]
            self.assertEqual(got, [want], sink)


if __name__ == "__main__":
    unittest.main()
