"""The effects of section 13.4 (R57) and the rig's stand-ins with the fire mode (R58), on Inputs and
a RigNow made by hand (fixtures.seated, fixtures.rig). "Never" cases first in each class."""
import unittest
from unittest import mock

import scffb_testlib as tl
import fixtures as fx
from scffb import effects, limits

LIT = ("MINOR_FLASHING", "MINOR_ON", "MAJOR_FLASHING", "MAJOR_ON")
CALM = 1.0                         # s of plain flight first: the settle window has passed


def wants(at, seconds=4.0, state=None, cfg=None):
    """effects.wanted over fx.inputs(seconds, at): [(t, Command)] and the State."""
    state = effects.State() if state is None else state
    prev, out = None, []
    for t, i in fx.inputs(seconds, at):
        out += [(t, c) for c in effects.wanted(i, prev, state, cfg)]
        prev = i
    return out, state


def whys(out, why):
    return [t for t, c in out if c.why == why]


def one(out, why):
    got = [c for _t, c in out if c.why == why]
    return got[0] if got else None


class Shapes(unittest.TestCase):
    def test_R57_fourteen_effects_every_size_70(self):
        # The fourteen of 13.4 first; 13.10's six and the ping follow (test_effects_tools.py).
        self.assertEqual(effects.EFFECTS[:14], (
            "thrust", "boost", "gunfire", "hit", "countermeasure", "missile_launch",
            "missile_warning", "gear", "vtol", "touchdown", "buffet", "quantum", "stiffness",
            "engines"))
        self.assertEqual(len(set(effects.EFFECTS)), 33)     # with 13.10's seven and 13.16's twelve
        for name in ("THRUST_PCT", "BOOST_PCT", "KICK_PCT", "GUN_PCT", "HIT_PCT", "CM_PCT",
                     "LAUNCH_PCT", "WARN_PCT", "THUNK_PCT", "BUFFET_PCT", "QUANTUM_PCT",
                     "EXIT_PCT", "ENGINES_PCT"):
            self.assertEqual(getattr(effects, name), 70.0, name)
        self.assertEqual(effects.TD_PCT, (70.0, 70.0))
        slots = list(effects.SLOT.values()) + list(effects.STIFF_SLOTS.values()) + \
            [effects.BOOST_KICK_SLOT]
        self.assertEqual(sorted(slots), sorted(limits.SLOTS))       # 1-13, 15-24: F8's 14 unused
        self.assertNotIn(14, limits.SLOTS)

    def test_R57_the_table_row_by_row(self):
        """(slot, axis, wave, period, length or None for a bed, rank) of each, as 13.4."""
        rows = {"thrust": (9, "x", "sine", 28, None, 2), "boost": (1, "y", "sine", 50, None, 2),
                "boost critical": (1, "y", "square", 100, None, 2),
                "boost kick": (17, "y", "square", 100, 100, 0),
                "hit": (10, "x", "square", 40, 80, 0),
                "missile warning": (11, "x", "square", 60, 60, 1),
                "quantum spool": (15, "x", "sine", 40, None, 2),
                "quantum exit": (15, "x", "square", 60, 120, 0),
                "engines on": (16, "y", "sine", 40, 400, 0),       # ten whole periods (A3)
                "engines off": (16, "y", "square", 50, 100, 0),
                "gunfire": (12, "y", "square", 100, None, 1),
                "gunfire 2": (12, "y", "square", 60, None, 1),
                "missile launch": (13, "x", "square", 60, 120, 0)}
        gaps = {"boost kick": 500, "hit": 300, "missile warning": 400, "engines on": 1000,
                "engines off": 1000, "missile launch": 400}
        seen = {}

        def note(cmds):
            for c in cmds:
                seen.setdefault(c.why, c)
        state = effects.State()
        prev = None
        for t, i in fx.inputs(30.0, story):
            note(effects.wanted(i, prev, state))
            note(effects.rig_wanted(fx.rig(held=held(t), pressed=pressed(t)), knob(t), i, state))
            prev = i
        self.assertEqual(set(rows) - set(seen), set())
        for why, (slot, axis, wave, period, length, rank) in rows.items():
            c = seen[why]
            self.assertEqual((c.slot, c.axis, c.wave, c.period_ms, c.rank), (slot, axis, wave,
                                                                             period, rank), why)
            if why != "thrust":                     # its size follows the load (class Thrust)
                self.assertEqual(c.magnitude, 70.0, why)
            self.assertEqual(c.continuous, length is None, why)
            self.assertEqual(c.duration_ms, limits.MAX_LIFE_MS if length is None else length, why)
            self.assertEqual(c.min_gap_ms, gaps.get(why), why)


def story(t):
    """Thirty invented seconds that bring every effect of the table once (for the row test)."""
    v = {}
    if 2.0 <= t < 4.0:
        v.update(boost_engaged=True, boost_critical=t >= 3.0)
    if 4.0 <= t < 4.5:
        v.update(warn_hit="MAJOR_FLASHING", warn_misl="MAJOR_ON")
    if 5.0 <= t < 6.0:
        v.update(g_force=9.0)
    if 6.0 <= t < 7.0:
        v.update(power_engines=False)
    if 8.0 <= t < 20.0:
        v.update(jump=True)
    return v


def held(t):
    return {1, 6} if 21.0 <= t < 21.5 else ({1} if 22.0 <= t < 22.5 else set())


def pressed(t):
    return (2,) if 25.0 <= t < 25.0 + fx.DT else ()


def knob(t):
    return 2 if t >= 24.0 else 1


class Thrust(unittest.TestCase):
    def test_R57_never_with_g_not_known_or_under_a_quarter_load(self):
        out, _ = wants(lambda t: {"g_force": None})
        self.assertEqual(whys(out, "thrust"), [])
        out, _ = wants(lambda t: {"g_force": 2.2, "g_limit": 9.0})        # load 0.244
        self.assertEqual(whys(out, "thrust"), [])

    def test_R57_size_follows_the_load_and_the_ship_gauge(self):
        for g, limit, load in ((9.0, 9.0, 1.0), (13.0, 9.0, 1.0), (6.0, 2.0, 0.6),
                               (6.0, None, 0.6), (6.0, 12.0, 0.5)):
            out, state = wants(lambda t: {"g_force": g, "g_limit": limit}, seconds=4.0)
            got = [c for _t, c in out if c.why == "thrust"]
            self.assertAlmostEqual(state.load, load, 3, (g, limit))
            want = 70.0 * (load - 0.25) / 0.75
            self.assertAlmostEqual(got[-1].magnitude, want, 2, (g, limit))
            self.assertTrue(all(c.magnitude <= 70.0 for c in got))

    def test_R57_one_filtered_g_for_thrust_and_stiffness(self):
        out, state = wants(lambda t: {"g_force": 6.0, "g_limit": 12.0})
        last = [c for _t, c in out][-3:]
        thrust = [c for c in last if c.effect == "thrust"][0]
        springs = [c for c in last if c.effect == "stiffness"]
        share = (state.load - 0.25) / 0.75
        self.assertAlmostEqual(thrust.magnitude, 70.0 * share, 9)
        self.assertEqual([round(c.coefficient, 9) for c in springs], [round(100 * share, 9)] * 2)


class BoostKick(unittest.TestCase):
    def test_R57_never_from_not_known_or_in_the_settle_window(self):
        out, _ = wants(lambda t: {"boost_engaged": None if t < 2 else True})
        self.assertEqual(whys(out, "boost kick"), [])
        out, _ = wants(lambda t: {"boost_engaged": t >= 0.2})
        self.assertEqual(whys(out, "boost kick"), [])

    def test_R57_once_at_the_start_and_the_critical_wave(self):
        out, _ = wants(lambda t: {"boost_engaged": 2.0 <= t < 3.5, "boost_critical": t >= 3.0})
        self.assertEqual(len(whys(out, "boost kick")), 1)
        kick = one(out, "boost kick")
        self.assertEqual((kick.effect, effects.setting_name(kick.effect)), ("boost_kick", "boost"))
        off = wants(lambda t: {"boost_engaged": 2.0 <= t < 3.5}, cfg=tl.cfg(boost=(False, 100)))
        self.assertEqual(whys(off[0], "boost kick"), [])              # it follows boost's switch
        self.assertTrue(whys(out, "boost critical"))
        self.assertTrue(all(t >= 3.0 for t in whys(out, "boost critical")))


class Hit(unittest.TestCase):
    def test_R57_never_from_off_or_not_known_or_lit_to_lit(self):
        for first in ("OFF", None, "MINOR_ON"):
            out, _ = wants(lambda t: {"warn_hit": first if t < 2 else "MAJOR_FLASHING"})
            self.assertEqual(whys(out, "hit"), [], first)

    def test_R57_nominal_to_each_lit_word_once_a_lighting(self):
        for word in LIT:
            out, _ = wants(lambda t: {"warn_hit": word if 2 <= t < 3 or t >= 3.5 else "NOMINAL"})
            self.assertEqual(len(whys(out, "hit")), 2, word)
            self.assertTrue(2.0 <= whys(out, "hit")[0] < 2.0 + fx.DT + 1e-9)


class MissileWarning(unittest.TestCase):
    def test_R57_never_with_off_nominal_or_not_known(self):
        for word in ("OFF", "NOMINAL", None):
            out, _ = wants(lambda t: {"warn_misl": word})
            self.assertEqual(whys(out, "missile warning"), [], word)

    def test_R57_asked_every_snapshot_played_once_per_its_gap(self):
        run = fx.drive(fx.inputs(4.0, lambda t: {"warn_misl": "MAJOR_FLASHING" if t >= 1.5
                                                 else "NOMINAL"}))
        got = fx.plays(run, "missile warning")
        self.assertGreaterEqual(len(got), 5)
        gaps = [b.t - a.t for a, b in zip(got, got[1:])]
        self.assertGreaterEqual(min(gaps), 0.4 - 1e-9)
        self.assertLess(max(gaps), 0.4 + fx.DT + limits.TICK_S)


class Quantum(unittest.TestCase):
    def spell(self, length, **extra):
        def at(t):
            v = {"jump": 1.0 <= t < 1.0 + length}
            v.update({k: f(t) for k, f in extra.items()})
            return v
        return wants(at, seconds=length + 3.0)[0]

    def test_R57_never_with_the_gear_down_or_landed(self):
        for extra in ({"gear": lambda t: "DEPLOYED"}, {"landed": lambda t: True}):
            out = self.spell(12.0, **extra)
            self.assertEqual(whys(out, "quantum spool") + whys(out, "quantum exit"), [])

    def test_R57_a_12_s_spell_3_s_of_spool_one_exit(self):
        out = self.spell(12.0)
        spool = whys(out, "quantum spool")
        self.assertGreater(spool[0], 1.0 - 1e-9)
        self.assertLess(spool[-1] - spool[0], 3.0)
        self.assertGreater(spool[-1] - spool[0], 3.0 - 2 * fx.DT)
        exits = whys(out, "quantum exit")
        self.assertEqual(len(exits), 1)
        self.assertTrue(13.0 <= exits[0] < 13.0 + fx.DT + 1e-9)

    def test_R57_a_4_s_spell_spool_and_no_exit(self):
        out = self.spell(4.0)
        self.assertTrue(whys(out, "quantum spool"))
        self.assertEqual(whys(out, "quantum exit"), [])

    def test_R57_jump_not_known_for_one_snapshot_does_not_end_it(self):
        gap = round(round(6.0 / fx.DT) * fx.DT, 6)
        out = self.spell(12.0, jump=lambda t: None if abs(t - gap) < 1e-6 else 1.0 <= t < 13.0)
        self.assertEqual(len(whys(out, "quantum exit")), 1)
        self.assertGreater(whys(out, "quantum exit")[0], 12.9)

    def test_13_4_jump_not_known_longer_ends_it_with_no_thump(self):
        out = self.spell(12.0, jump=lambda t: None if 6.0 <= t < 7.0 else 1.0 <= t < 6.0)
        self.assertTrue(whys(out, "quantum spool"))
        self.assertEqual(whys(out, "quantum exit"), [])


class Engines(unittest.TestCase):
    def test_R57_never_from_or_to_not_known(self):
        for seq in ((None, True), (True, None), (False, None), (None, False)):
            out, _ = wants(lambda t: {"power_engines": seq[0] if t < 2 else seq[1]})
            self.assertEqual(whys(out, "engines on") + whys(out, "engines off"), [], seq)

    def test_R57_on_and_off(self):
        out, _ = wants(lambda t: {"power_engines": not 2.0 <= t < 3.0})
        self.assertEqual(len(whys(out, "engines off")), 1)
        self.assertEqual(len(whys(out, "engines on")), 1)
        self.assertLess(whys(out, "engines off")[0], whys(out, "engines on")[0])


class Touchdown(unittest.TestCase):
    def rest(self, heights):
        """Landed at each height in turn for 2 s: what the class keeps."""
        def at(t):
            k = int(t // 2.0)
            if k >= len(heights):
                return {"landed": False, "radar_altitude_m": 50.0}
            return {"landed": True, "radar_altitude_m": heights[k], "gear": "DEPLOYED"}
        return wants(at, seconds=2.0 * len(heights) + 0.5)[1].learned()

    def test_R57_the_lowest_is_kept_and_over_20_m_nothing(self):
        self.assertEqual(self.rest([15.0, 3.0]), {fx.CLASS_A: 3.0})
        self.assertEqual(self.rest([3.0, 15.0]), {fx.CLASS_A: 3.0})
        self.assertEqual(self.rest([30.0]), {})
        self.assertEqual(self.rest([126.0, 26.0]), {})          # riding in a carrier (H10)
        self.assertEqual(effects.REST_MAX_M, 20.0)


class FireMode(unittest.TestCase):
    """R58: the fire mode (P4) and gunfire and the missile launch."""

    def tick(self, state, knob, held=(), pressed=(), cfg=None, rig=True, **values):
        i = fx.seated(state.seq_n, state.seq_n * 0.05, **values)
        state.seq_n += 1
        r = fx.rig(held, pressed) if rig else None
        return effects.rig_wanted(r, knob, i, state, cfg)

    def fresh(self, knob=1):
        s = effects.State()
        s.seq_n = 20                       # t 1.0: no settle window (wanted is not called)
        self.tick(s, knob)
        return s

    def test_R58_each_condition_false_or_not_known_nothing(self):
        for key, bad in (("master", "NAV"), ("master", None), ("power_weapons", False),
                         ("power_weapons", None), ("weapons_ready", False),
                         ("weapons_ready", None)):
            s = self.fresh()
            self.assertEqual(self.tick(s, 1, held={1}, **{key: bad}), [], (key, bad))
        s = self.fresh()
        self.assertEqual(self.tick(s, 1, held=()), [])
        self.assertEqual(self.tick(s, 1, held={1}, rig=False), [])
        s = self.fresh(knob=2)                                       # missiles
        self.assertEqual(self.tick(s, 2, held={1}), [])
        s = effects.State()
        s.seq_n = 20
        self.assertEqual(self.tick(s, None, held={1}), [])           # knob never seen

    def test_R58_gunfire_and_stage_two(self):
        s = self.fresh()
        got = self.tick(s, 1, held={1})
        self.assertEqual([(c.why, c.period_ms) for c in got], [("gunfire", 100)])
        got = self.tick(s, 1, held={1, 6})
        self.assertEqual([(c.why, c.period_ms) for c in got], [("gunfire 2", 60)])

    def test_R58_button_4_flips_a_knob_turn_and_a_new_seat_set_it_again(self):
        s = self.fresh()
        self.assertEqual(s.fire_mode, "guns")
        self.tick(s, 1, pressed=(4,))
        self.assertEqual(s.fire_mode, "missiles")
        self.tick(s, 1, pressed=(4, 4))
        self.assertEqual(s.fire_mode, "missiles")
        self.tick(s, 2)
        self.assertEqual(s.fire_mode, "missiles")
        self.tick(s, 1)
        self.assertEqual(s.fire_mode, "guns")                       # the knob turned to 1
        self.tick(s, 1, pressed=(4,))
        self.assertEqual(s.fire_mode, "missiles")
        s.settle_count += 1                                          # a new seat (wanted's)
        self.tick(s, 1)
        self.assertEqual(s.fire_mode, "guns")
        for k in (3, 4, 5):
            self.tick(s, k, pressed=(4,))
            self.assertEqual(s.fire_mode, None, k)
            got = self.tick(s, k, held={1}, pressed=(2,))          # (13.10: tractor on 5)
            self.assertEqual([c for c in got if c.effect in ("gunfire", "missile_launch")], [], k)
        self.tick(s, None)
        self.assertEqual(s.fire_mode, None)                         # not seen changes nothing

    def test_R58_the_settle_start_and_a_knob_turn_in_one_tick(self):
        s = self.fresh()
        self.tick(s, 1, pressed=(4,))
        s.settle_count += 1
        self.tick(s, 2, pressed=(4,))                    # set from the knob, then the flip
        self.assertEqual(s.fire_mode, "guns")

    def test_R58_off_in_settings_still_tracks_the_mode(self):
        off = tl.cfg(gunfire=(False, 100), missile_launch=(False, 100))
        s = self.fresh()
        self.assertEqual(self.tick(s, 1, held={1}, cfg=off), [])
        self.tick(s, 1, pressed=(4,), cfg=off)
        self.assertEqual(s.fire_mode, "missiles")
        self.assertEqual(self.tick(s, 1, pressed=(2,), cfg=off), [])
        self.assertEqual([c.why for c in self.tick(s, 1, pressed=(2,))], ["missile launch"])

    def test_R58_missile_launch_in_missiles_mode_only(self):
        s = self.fresh(knob=2)
        got = self.tick(s, 2, pressed=(2,))
        self.assertEqual([(c.why, c.slot, c.axis, c.rank) for c in got],
                         [("missile launch", 13, "x", 0)])
        for key, bad in (("master", "NAV"), ("power_weapons", None)):
            self.assertEqual(self.tick(s, 2, pressed=(2,), **{key: bad}), [], key)
        s = self.fresh(knob=1)
        self.assertEqual(self.tick(s, 1, pressed=(2,)), [])


class StandInsThroughTheGovernor(unittest.TestCase):
    def test_13_13_the_ab6_lost_with_the_trigger_held_ends_gunfire(self):
        stream = fx.inputs(3.0, lambda t: {})
        run = fx.drive(stream, rig_at=lambda t: fx.rig(held={1}, ab6=t < 2.0))
        gun = fx.slot_sends(run, 12)
        self.assertTrue(gun)
        self.assertTrue(all(c.t < 2.0 + 1e-9 for c in gun))
        self.assertEqual(run.base.live(2.0 + limits.MAX_LIFE_MS / 1000.0), {})

    def test_13_13_a_press_alone_makes_nothing_outside_the_gate_or_switched_off(self):
        stream = fx.inputs(2.0, lambda t: {})
        for kw in (dict(flags=tl.ON._replace(front=False)), dict(cfg=tl.cfg(enabled=False))):
            run = fx.drive(stream, rig_at=lambda t: fx.rig(held={1}), **kw)
            self.assertEqual(tl.sends(run.base), [], kw)

    def test_R58_gunfire_through_the_governor_at_its_size(self):
        run = fx.drive(fx.inputs(2.0, lambda t: {}), rig_at=lambda t: fx.rig(held={1}))
        gun = fx.slot_sends(run, 12)
        self.assertTrue(gun)
        self.assertEqual({c.args[1:] for c in gun},
                         {("square", "y", 70.0, 100, limits.MAX_LIFE_MS)})


if __name__ == "__main__":
    unittest.main()
