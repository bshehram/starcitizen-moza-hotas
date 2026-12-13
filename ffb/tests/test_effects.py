"""The seven effects (plan section 5.5, R21 to R28, R18's filter), each fixture run through the model,
the effects and the governor onto a FakeBase. The "Never" cells come first in each class."""
import unittest
from unittest import mock

import scffb_testlib as tl
import fixtures as fx
from scffb import effects, limits

TICK = limits.TICK_S


def calls(r, effect, method="periodic"):
    return tl.effect_calls(r.base, effect, method)


def first_time(stream, pred):
    for t, snap in stream:
        if pred(snap["readings"], snap):
            return t
    return None


def modified(stream, after, **values):
    """The stream with readings changed (or dropped, with ABSENT) from time `after` on."""
    for t, snap in stream:
        if t >= after:
            for k, v in values.items():
                if v is fx.ABSENT:
                    snap["readings"].pop(k, None)
                else:
                    snap["readings"][k] = v
        yield t, snap


class Boost(unittest.TestCase):
    def test_R21_never_when_boost_is_not_known(self):
        r = tl.run(modified(fx.boost(), 0.0, boost_engaged=fx.ABSENT))
        self.assertEqual(calls(r, "boost"), [])

    def test_R21_fires_while_engaged_refreshed_then_stops(self):
        start = first_time(fx.boost(), lambda rd, s: rd["boost_engaged"])
        r = tl.run(fx.boost())
        got = calls(r, "boost")
        self.assertTrue(got)
        for c in got:
            self.assertEqual(c.args, (1, "sine", "y", effects.BOOST_PCT, effects.BOOST_PERIOD_MS,
                                      limits.MAX_LIFE_MS))
        self.assertLessEqual(got[0].t - start, TICK + 1e-9)
        gaps = [b.t - a.t for a, b in zip(got, got[1:])]
        self.assertLessEqual(max(gaps), limits.REFRESH_S + 1e-6)
        stops = calls(r, "boost", "stop")
        self.assertEqual(len(stops), 1)
        self.assertLessEqual(stops[0].t - 4.0, fx.DT + TICK + 1e-9)
        self.assertLess(got[-1].t, stops[0].t)
        self.assertEqual(r.base.live(), {})


class GearAndVtol(unittest.TestCase):
    def test_R22_never_from_or_to_not_known(self):
        def at(t):
            return fx.snapshot(gear="RETRACTED" if t < 1 else (None if t < 2
                                                               else "DEPLOYED"))
        r = tl.run(fx.stream(3.0, at))
        self.assertEqual(calls(r, "gear"), [])

    def test_R22_one_thunk_at_each_change(self):
        r = tl.run(fx.gear_cycle())
        got = calls(r, "gear")
        self.assertEqual(len(got), 4)
        for c, when in zip(got, (1.0, 3.0, 4.0, 6.0)):
            self.assertEqual(c.args, (2, "square", "y", effects.THUNK_PCT,
                                      effects.THUNK_PERIOD_MS, effects.THUNK_MS))
            self.assertTrue(when <= c.t <= when + fx.DT + TICK + 1e-9, (when, c.t))

    def test_R23_never_on_a_ship_whose_vtol_never_changes(self):
        self.assertEqual(calls(tl.run(fx.vtol_cycle(always_deployed=True)), "vtol"), [])

    def test_R23_one_thunk_at_each_change_on_x(self):
        got = calls(tl.run(fx.vtol_cycle()), "vtol")
        self.assertEqual(len(got), 4)
        self.assertTrue(all(c.args == (3, "square", "x", effects.THUNK_PCT,
                                       effects.THUNK_PERIOD_MS, effects.THUNK_MS) for c in got))


class Touchdown(unittest.TestCase):
    def learned(self):
        return effects.State(rest_alt={fx.CLASS_A: fx.REST})

    def test_R24_never_in_a_still_hover(self):
        self.assertEqual(calls(tl.run(fx.hover(5.0), state=self.learned()), "touchdown"), [])

    def test_R24_never_when_the_descent_stops_above_the_rest_height(self):
        r = tl.run(fx.descent_stops_above(2.0), state=self.learned())
        self.assertEqual(calls(r, "touchdown"), [])

    def test_R24_never_from_landed_alone(self):
        r = tl.run(fx.landed_alone(), state=self.learned())
        self.assertEqual(calls(r, "touchdown"), [])
        self.assertTrue(any(i is not None and i.landed for _t, _r, i in r.results))

    def test_R24_never_with_the_gear_not_deployed_or_the_altitude_not_known(self):
        for change in ({"gear": "RETRACTED"}, {"radar_altitude_m": fx.ABSENT}):
            r = tl.run(modified(fx.two_landings(), 14.0, **change))
            self.assertEqual(calls(r, "touchdown"), [], change)

    def test_R24_first_landing_teaches_second_bumps_at_contact(self):
        c1, c2 = fx.contact_times()
        r = tl.run(fx.two_landings())
        got = calls(r, "touchdown")
        self.assertEqual(len(got), 1)
        self.assertTrue(c2 <= got[0].t <= c2 + fx.DT + TICK + 1e-9, (c2, got[0].t))
        low, high = effects.TD_PCT
        want = low + (2.0 - effects.TD_SINK) / (effects.TD_SINK_FULL - effects.TD_SINK) * (high - low)
        self.assertEqual(got[0].args[:3], (4, "square", "y"))
        self.assertAlmostEqual(got[0].args[3], want, places=9)
        self.assertEqual(got[0].args[4:], (effects.TD_PERIOD_MS, effects.TD_MS))
        self.assertEqual(r.governor.effects_state.learned(), {fx.CLASS_A: fx.REST})

    def test_R24_the_bump_grows_with_the_sink_rate_to_its_top(self):
        got = calls(tl.run(fx.two_landings(sink=6.0)), "touchdown")
        self.assertEqual(len(got), 1)
        self.assertAlmostEqual(got[0].args[3], effects.TD_PCT[1], places=9)

    def test_R24_learned_heights_are_checked(self):
        s = effects.State(rest_alt={"TEST_ok": 1.5, "bad name": 1.0, "TEST_far": 80.0,
                                    "TEST_nan": float("nan"), "TEST_bool": True})
        self.assertEqual(s.learned(), {"TEST_ok": 1.5})


class Countermeasure(unittest.TestCase):
    def test_R25_never_on_a_rearm_a_big_drop_or_to_not_known(self):
        for stream in (fx.countermeasure_rearm(), fx.counts([(1.0, 10, 12)]),
                       fx.counts([(1.0, None, None), (2.0, 23, 11)])):
            self.assertEqual(calls(tl.run(stream), "countermeasure"), [])

    def test_R25_one_launch_one_kick(self):
        got = calls(tl.run(fx.countermeasure_one()), "countermeasure")
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0].args, (5, "square", "y", effects.CM_PCT, effects.CM_PERIOD_MS,
                                       effects.CM_MS))
        self.assertTrue(1.0 <= got[0].t <= 1.0 + fx.DT + TICK + 1e-9)

    def test_R25_a_burst_is_one_kick_two_launches_apart_are_two(self):
        self.assertEqual(len(calls(tl.run(fx.countermeasure_burst()), "countermeasure")), 1)
        two = fx.counts([(1.0, 23, 12), (1.5, 23, 11)])
        self.assertEqual(len(calls(tl.run(two), "countermeasure")), 2)

    def test_R25_first_snapshot_zero_counts(self):
        got = calls(tl.run(fx.first_snapshot_zero_counts()), "countermeasure")
        self.assertEqual(len(got), 1)
        self.assertTrue(2.5 <= got[0].t <= 2.5 + fx.DT + TICK + 1e-9)


class Buffet(unittest.TestCase):
    ON = tl.cfg(buffet=(True, 100))

    def test_R26_off_until_m3_gives_its_numbers(self):
        self.assertIsNone(effects.Q_MIN)
        self.assertIsNone(effects.Q_MAX)
        self.assertEqual(calls(tl.run(fx.climb_thick_air(), cfg=self.ON), "buffet"), [])
        self.assertFalse(tl.settings.DEFAULTS.effect("buffet").on)

    @mock.patch.object(effects, "Q_MAX", 20000.0)
    @mock.patch.object(effects, "Q_MIN", 2000.0)
    def test_R26_never_in_space_or_with_no_vehicle_part(self):
        space = fx.stream(3.0, lambda t: fx.snapshot(speed_mps=1000.0))
        gone = fx.stream(3.0, lambda t: fx.snapshot(vehicle=False, other=fx.density(1.0)))
        for stream in (space, gone):
            self.assertEqual(calls(tl.run(stream, cfg=self.ON), "buffet"), [])

    @mock.patch.object(effects, "Q_MAX", 20000.0)
    @mock.patch.object(effects, "Q_MIN", 2000.0)
    def test_R26_rises_low_passed_falls_with_q_and_stops(self):
        r = tl.run(fx.climb_thick_air(), cfg=self.ON)
        got = calls(r, "buffet")
        self.assertTrue(got)
        for c in got:
            self.assertEqual((c.args[0], c.args[1], c.args[2], c.args[4], c.args[5]),
                             (6, "sine", "x", effects.BUFFET_PERIOD_MS, limits.MAX_LIFE_MS))
            self.assertTrue(0 < c.args[3] <= effects.BUFFET_PCT)
        self.assertLess(got[0].args[3], 0.5 * effects.BUFFET_PCT)       # low-passed from 0
        self.assertGreater(max(c.args[3] for c in got), 0.9 * effects.BUFFET_PCT)
        q_low = 1.2 * (1 - 2000.0 / (1.2 * 200.0 ** 2)) * 10.0          # density * 200^2 = Q_MIN
        self.assertLess(got[-1].t, q_low + fx.DT + TICK)
        self.assertEqual(len(calls(r, "buffet", "stop")), 1)


class Stiffness(unittest.TestCase):
    def test_R18_a_one_snapshot_spike_is_ignored(self):
        self.assertEqual(calls(tl.run(fx.spike(40.0)), "stiffness", "spring"), [])

    def test_R27_springs_on_both_axes_through_a_turn_then_stop(self):
        r = tl.run(fx.turn(1.0, 9.0))
        got = calls(r, "stiffness", "spring")
        self.assertTrue(got)
        for c in got:
            slot, axis, coefficient, saturation, duration = c.args
            self.assertEqual(axis, {7: "x", 8: "y"}[slot])
            self.assertEqual((saturation, duration), (effects.STIFF_SATURATION_PCT,
                                                      limits.MAX_LIFE_MS))
            self.assertTrue(0 < coefficient <= 100)
        self.assertTrue(all(c.t > 1.0 for c in got))
        self.assertGreaterEqual(max(c.args[2] for c in got), 99.0)
        self.assertEqual(sorted(c.args[0] for c in calls(r, "stiffness", "stop")), [7, 8])
        self.assertEqual(r.base.live(), {})

    def test_R27_strength_scales_the_coefficient(self):
        r = tl.run(fx.turn(1.0, 9.0), cfg=tl.cfg(stiffness=(True, 50)))
        self.assertAlmostEqual(max(c.args[2] for c in calls(r, "stiffness", "spring")), 50.0, 6)

    def test_R18_filter_clamps_and_low_passes(self):
        s = effects.State()
        mk = tl.model.Inputs
        self.assertEqual(effects.stiffness(mk(seq=1, t=0.0, g_force=50.0), s), [])  # primes only
        out = effects.stiffness(mk(seq=2, t=0.067, g_force=50.0), s)
        self.assertEqual(s.g_prev, effects.G_MAX)
        self.assertLess(s.g_filtered, effects.G_MAX * 0.3)
        self.assertTrue(out == [] or out[0].coefficient < 100)


class SettleWindow(unittest.TestCase):
    ONE_SHOTS = ("gear", "vtol", "touchdown", "countermeasure")

    def one_shots(self, r):
        return [c for e in self.ONE_SHOTS for c in calls(r, e)]

    def test_R28_sitting_down_with_the_gear_deployed_fires_nothing(self):
        self.assertEqual(self.one_shots(tl.run(fx.sit_down_gear_deployed())), [])

    def test_R28_a_change_of_ship_fires_nothing_then_the_new_ship_works(self):
        r = tl.run(fx.change_of_ship())
        got = self.one_shots(r)
        self.assertEqual(len(got), 1)
        self.assertEqual(tl.SLOT_EFFECT[got[0].args[0]], "gear")
        self.assertTrue(4.0 <= got[0].t <= 4.0 + fx.DT + TICK + 1e-9)

    def test_R28_window_length(self):
        s = effects.State()
        mk = tl.model.Inputs
        a = mk(seq=1, t=0.0, in_vehicle=True, gear="RETRACTED")
        effects.wanted(a, None, s)
        inside = mk(seq=2, t=limits.SETTLE_S - 0.01, in_vehicle=True, gear="DEPLOYING")
        self.assertEqual(effects.wanted(inside, a, s), [])
        outside = mk(seq=3, t=limits.SETTLE_S + 0.01, in_vehicle=True, gear="DEPLOYED")
        self.assertEqual([c.effect for c in effects.wanted(outside, inside, s)], ["gear"])


if __name__ == "__main__":
    unittest.main()
