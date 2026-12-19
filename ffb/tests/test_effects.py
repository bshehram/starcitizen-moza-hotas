"""The seven first effects (plan section 5.5, R21 to R28, R18's filter, with section 13.4's
changes), each fixture run through the model, the effects and the governor onto a FakeBase. The
"Never" cells come first in each class. The seven new ones of section 13.4 and the fire mode (R57,
R58) are in test_effects_set.py."""
import unittest
from unittest import mock

import scffb_testlib as tl
import fixtures as fx
from scffb import effects, limits

SIZE = tl.SIZE                  # the plan's one size (13.4), the tests' own copy of it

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
        """The bed at its size, but for the kick's 100 ms (13.4 #2), when it shares what the kick
        leaves under the cap (13.5)."""
        start = first_time(fx.boost(), lambda rd, s: rd["boost_engaged"])
        r = tl.run(fx.boost())
        got = calls(r, "boost")
        self.assertTrue(got)
        kick = [c for c in r.base.calls if c.method == "periodic" and c.args[0] == 17]
        self.assertEqual(len(kick), 1)
        shared = limits.HARD_CAP_PCT - effects.KICK_PCT
        for c in got:
            during = kick[0].t <= c.t < kick[0].t + effects.KICK_MS / 1000.0
            self.assertEqual(c.args[:3] + c.args[4:], (1, "sine", "y", effects.BOOST_PERIOD_MS,
                                                       limits.MAX_LIFE_MS))
            self.assertAlmostEqual(c.args[3], shared if during else effects.BOOST_PCT, 9)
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
    """R24 by T1082's rule: the bump is at the contact, where `landed` turns true under a sink."""

    def test_R24_never_in_a_still_hover(self):
        self.assertEqual(calls(tl.run(fx.hover(5.0)), "touchdown"), [])

    def test_R24_never_when_the_descent_stops_above_the_ground(self):
        self.assertEqual(calls(tl.run(fx.descent_stops_above(2.0)), "touchdown"), [])

    def test_T1082_never_in_the_air_at_the_landed_height(self):
        """The two false plays of Dec 19, 2026: the radar altitude passing the height it reads
        while landed, with the ship still in the air, after a landing in the same ship."""
        landing = [p for p in fx.two_landings() if p[0] < 14.0]
        pass_ = [(round(14.0 + t, 6), s) for t, s in fx.low_pass()]
        r = tl.run(landing + pass_)
        self.assertTrue(any(i is not None and i.landed is False and i.radar_altitude_m < fx.REST
                            and t > 14.0 for t, _r, i in r.results))
        got = calls(r, "touchdown")
        self.assertEqual(len(got), 1)                       # the landing's own, none in the pass
        self.assertLess(got[0].t, 10.0)

    def test_R24_never_from_landed_turning_true_with_no_sink(self):
        r = tl.run(fx.landed_alone())
        self.assertEqual(calls(r, "touchdown"), [])
        self.assertTrue(any(i is not None and i.landed for _t, _r, i in r.results))

    def test_R24_never_with_the_gear_not_deployed_or_landed_or_the_sink_not_known(self):
        for change in ({"gear": "RETRACTED"}, {"landed": fx.ABSENT}, {"vertical_speed_mps": fx.ABSENT}):
            r = tl.run(modified(fx.two_landings(), 0.0, **change))
            self.assertEqual(calls(r, "touchdown"), [], change)

    def test_T1082_not_known_between_false_and_true_is_no_landing(self):
        c1, _c2 = fx.contact_times()
        hole = [(t, s) for t, s in fx.two_landings() if t < 10.0]
        for t, s in hole:
            if c1 <= t < c1 + 2 * fx.DT:
                s["readings"].pop("landed")
        self.assertEqual(calls(tl.run(hole), "touchdown"), [])

    def test_R24_each_landing_bumps_at_its_contact_the_first_too(self):
        contacts = fx.contact_times()
        got = calls(tl.run(fx.two_landings()), "touchdown")
        self.assertEqual(len(got), 2)
        low, high = effects.TD_PCT
        want = low + (2.0 - effects.TD_SINK) / (effects.TD_SINK_FULL - effects.TD_SINK) * (high - low)
        for c, contact in zip(got, contacts):
            self.assertTrue(contact <= c.t <= contact + fx.DT + TICK + 1e-9, (contact, c.t))
            self.assertEqual(c.args[:3], (4, "square", "y"))
            self.assertAlmostEqual(c.args[3], want, places=9)
            # A sink of 2.0 m/s is the "firm" band of 13.16.4's three shapes (RW7: 80 ms x 160 ms).
            self.assertEqual(c.args[4:], (80, 160))

    def test_T1082_the_altitude_is_not_read(self):
        """A pad inside a station read -54 m while landed on Dec 18, 2026, and no bump came."""
        for alt in (fx.ABSENT, -54.0, 1318.0):
            r = tl.run(modified(fx.two_landings(), 0.0, radar_altitude_m=alt))
            self.assertEqual(len(calls(r, "touchdown")), 2, alt)

    def test_R24_the_bump_grows_with_the_sink_rate_to_its_top(self):
        got = calls(tl.run(fx.two_landings(sink=6.0)), "touchdown")
        self.assertEqual(len(got), 2)
        self.assertAlmostEqual(got[0].args[3], effects.TD_PCT[1], places=9)

    def test_T1082_the_sink_is_the_last_three_snapshots_and_of_the_same_ship(self):
        """The least sink is 0.3 m/s; one read three snapshots before the contact, or in another
        ship, is not of this landing."""
        def land(sinks, classes=None):
            st, prev, out = effects.State(), None, []
            for k, sink in enumerate(sinks):
                i = fx.seated(k + 1, 10.0 + k * 0.05, landed=k == len(sinks) - 1, gear="DEPLOYED",
                              vertical_speed_mps=-sink,
                              vehicle_class=classes[k] if classes else "TEST_A")
                c = effects.touchdown(i, prev, st)
                out += [c] if c is not None else []
                prev = i
            return out
        self.assertEqual(len(land([0.0, 0.3, 0.0, 0.0])), 1)
        self.assertEqual(land([0.0, 0.29, 0.0, 0.0]), [])
        self.assertEqual(land([1.0, 0.0, 0.0, 0.0]), [])
        self.assertEqual(land([1.0, 1.0, 1.0, 0.0], ["TEST_A"] * 3 + ["TEST_B"]), [])

    def test_R13_R24_G2_a_flickering_landed_bumps_once_per_gap(self):
        got = calls(tl.run(fx.flicker(3.0)), "touchdown")
        self.assertGreaterEqual(len(got), 2)
        gaps = [b.t - a.t for a, b in zip(got, got[1:])]
        self.assertGreaterEqual(min(gaps), effects.TD_GAP_MS / 1000.0 - 1e-9)
        self.assertEqual(effects.TD_GAP_MS, 1000)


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

    def test_R25_G8_counts_left_out_between_two_counts_never_kick(self):
        for after in (5, 4):
            r = tl.run(fx.counts_left_out(after))
            out = [i for _t, _r, i in r.results if i is not None and i.decoys is None]
            self.assertTrue(out, after)                     # the hole was read, as not known
            self.assertEqual(calls(r, "countermeasure"), [], after)


class OneShotGaps(unittest.TestCase):
    def test_R13_G2_every_one_shot_of_every_fixture_has_a_gap_no_shorter_than_it(self):
        runs = [fx.sit_down_gear_deployed(), fx.gear_cycle(),
                fx.gear_flip(), fx.vtol_cycle(), fx.boost(),
                fx.two_landings(), fx.two_landings(sink=6.0),
                fx.hover(), fx.descent_stops_above(),
                fx.landed_alone(), fx.flicker(),
                fx.low_pass(), fx.countermeasure_one(),
                fx.countermeasure_burst(), fx.countermeasure_rearm(),
                fx.first_snapshot_zero_counts(), fx.counts_left_out(4),
                fx.climb_thick_air(), fx.turn(), fx.spike(),
                fx.hole(), fx.change_of_ship(), fx.leave_seat_mid_boost()]
        seen = []

        def recording(inputs, previous, state, settings=None):
            out = effects.wanted(inputs, previous, state, settings)
            seen.extend(c for c in out if not c.continuous)
            return out
        for stream in runs:
            tl.run(stream, state=effects.State(), wanted=recording)
        self.assertEqual({c.effect for c in seen},
                         {"gear", "vtol", "touchdown", "countermeasure", "boost_kick"})
        for c in seen:
            self.assertTrue(isinstance(c.min_gap_ms, int) and c.min_gap_ms >= c.duration_ms > 0,
                            c)


    # The effects of effects.EFFECTS that only ever play continuously (beds, cadences refreshed,
    # springs): every other name of the table must be seen playing a one-shot below.
    CONTINUOUS_ONLY = {"thrust", "boost", "gunfire", "buffet", "stiffness", "laser", "beam",
                       "ground_rush"}

    def test_R13_G2_every_one_shot_of_the_effects_table_has_its_gap(self):
        """R13 and G2 over every name of effects.EFFECTS (13.4's fourteen, 13.10's seven, 13.16's
        twelve) and the boost kick, iterated, not listed: each name not in CONTINUOUS_ONLY is
        brought to a one-shot by the stories of the three table tests. A one-shot off the cue slot
        has an int `min_gap_ms` no shorter than its duration; a cue (slot 24) carries None (13.16.5
        rule 5) and the chooser holds the slot for at least its length. The quantum exit (F-C)
        is one of them."""
        import test_effects_cues as tc
        import test_effects_set as ts
        import test_effects_tools as tt
        shots = []                                  # (Command, its time, cue_busy after it)
        state, prev = effects.State(), None
        for t, i in fx.inputs(30.0, ts.story):      # 13.4's table story
            got = effects.wanted(i, prev, state)
            got += effects.rig_wanted(fx.rig(held=ts.held(t), pressed=ts.pressed(t)),
                                      ts.knob(t), i, state, now=t)
            shots += [(c, t, state.cue_busy) for c in got if not c.continuous]
            prev = i
        on = tl.cfg(tractor=(True, 100))
        for knob, presses in ((tt.MINE, ((1, "ab6"), (12, "ab6"), (24, "ab6"), (20, "ab6"))),
                              (tt.SALV, ((2, "ab6"),))):
            tool = tt.Tool(knob)
            for button, device in presses:
                at = tool.t
                got = tool.tap(button, device, settings=on)
                shots += [(c, at, tool.state.cue_busy) for c in got if not c.continuous]
            got = tool.hold(8, 1, "mtq")
            shots += [(c, tool.t, tool.state.cue_busy) for c in got if not c.continuous]
        for why in tc.EDGES:                        # 13.16's cues, each at its edge
            table, edge = tc.edge_table(why)
            out, st, _d, _c = tc.run(table)
            shots += [(c, edge, st.cue_busy) for _t, c in out if not c.continuous]
        seen = []

        def recording(inputs, previous, st, settings=None):
            out = effects.wanted(inputs, previous, st, settings)
            seen.extend(c for c in out if not c.continuous)
            return out
        for stream, st in ((fx.gear_cycle(), effects.State()),
                           (fx.vtol_cycle(), effects.State()), (fx.two_landings(), effects.State()),
                           (fx.countermeasure_one(), effects.State())):
            tl.run(stream, state=st, wanted=recording)
        shots += [(c, None, None) for c in seen]
        names = {c.effect for c, _t, _b in shots}
        for name in effects.EFFECTS + ("boost_kick",):
            if name in self.CONTINUOUS_ONLY:
                self.assertNotIn(name, names, name)
            else:
                self.assertIn(name, names, name)
        self.assertEqual({c.why for c, _t, _b in shots if c.slot == effects.CUE_SLOT},
                         set(effects.CUES) - {"tunnel exit"})
        self.assertIn("quantum exit", {c.why for c, _t, _b in shots})
        for c, t, busy in shots:
            if c.slot == effects.CUE_SLOT:
                self.assertIsNone(c.min_gap_ms, c)
                self.assertGreaterEqual(busy, t + c.duration_ms / 1000.0 - 1e-9, c)
            else:
                self.assertTrue(isinstance(c.min_gap_ms, int) and not isinstance(
                    c.min_gap_ms, bool) and c.min_gap_ms >= c.duration_ms > 0, c)


class Buffet(unittest.TestCase):
    ON = tl.cfg(buffet=(True, 100))

    def test_R26_R83_its_numbers(self):
        """13.19 T1 (R83): Q_MIN 50,000 and Q_MAX 120,000 (were 2,000 and 60,000); the size, the
        period and the filter stay."""
        self.assertEqual((effects.Q_MIN, effects.Q_MAX), (50000.0, 120000.0))
        self.assertEqual((effects.BUFFET_PCT, effects.BUFFET_PERIOD_MS), (SIZE, 70))
        self.assertEqual(effects.BUFFET_TAU_S, 0.5)

    @staticmethod
    def fly(density, speed, seconds=5.0, step=0.063):
        """effects.buffet on snapshots `step` s apart for `seconds`: [Command or None]."""
        state, out = effects.State(), []
        for k in range(int(round(seconds / step)) + 1):
            i = fx.seated(k + 1, round(k * step, 6), atmospheric_density=density,
                          speed_mps=speed)
            out.append(effects.buffet(i, state))
        return out

    def test_R83_never_at_the_golems_cruise_in_thick_air(self):
        """202 m/s at density 1.2 (q 48,965, under Q_MIN) for 5 s: no command at any snapshot."""
        got = self.fly(1.2, 202.0)
        self.assertEqual(len(got), 80)
        self.assertEqual([c for c in got if c is not None], [])

    def test_R83_a_quarter_way_and_full(self):
        """250 m/s at 1.2 (q 75,000) settles at 25/70 of SIZE (25.0 at the old size of
        70); 350 m/s at 1.0 (q 122,500, over Q_MAX) at SIZE, each within 0.1 after 5 s."""
        for density, speed, size in ((1.2, 250.0, SIZE * 25 / 70), (1.0, 350.0, SIZE)):
            with self.subTest(speed=speed):
                got = self.fly(density, speed)
                self.assertIsNotNone(got[-1])
                self.assertAlmostEqual(got[-1].magnitude, size, delta=0.1)

    @mock.patch.object(effects, "Q_MAX", None)
    def test_R26_off_while_a_number_is_missing(self):
        self.assertEqual(calls(tl.run(fx.climb_thick_air(), cfg=self.ON), "buffet"), [])

    def test_R26_never_in_space_or_with_no_vehicle_part(self):
        space = fx.stream(3.0, lambda t: fx.snapshot(speed_mps=1000.0))
        gone = fx.stream(3.0, lambda t: fx.snapshot(vehicle=False, other=fx.density(1.0)))
        for stream in (space, gone):
            self.assertEqual(calls(tl.run(stream, cfg=self.ON), "buffet"), [])

    def test_R26_rises_low_passed_falls_with_q_and_stops(self):
        r = tl.run(fx.climb_thick_air(), cfg=self.ON)
        got = calls(r, "buffet")
        self.assertTrue(got)
        for c in got:
            self.assertEqual((c.args[0], c.args[1], c.args[2], c.args[4], c.args[5]),
                             (6, "sine", "x", effects.BUFFET_PERIOD_MS, limits.MAX_LIFE_MS))
            self.assertTrue(0 < c.args[3] <= effects.BUFFET_PCT)
        # The climb starts at q 75,000: 25/70 of SIZE by R83's numbers (25 at the old size of 70), not
        # full; the filter's peak is under it, its first step from 0 under half of it.
        top = effects.BUFFET_PCT * (1.2 * fx.CLIMB_SPEED ** 2 - effects.Q_MIN) / (
            effects.Q_MAX - effects.Q_MIN)
        self.assertAlmostEqual(top, SIZE * 25 / 70, 9)
        self.assertLess(got[0].args[3], 0.5 * top)                      # low-passed from 0
        self.assertGreater(max(c.args[3] for c in got), 0.6 * top)
        self.assertLess(max(c.args[3] for c in got), top)
        v = fx.CLIMB_SPEED                                              # density * v^2 = Q_MIN
        q_low = (1 - effects.Q_MIN / (1.2 * v ** 2)) * 10.0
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
            self.assertEqual((saturation, duration), (limits.SPRING_CAP_PCT,
                                                      limits.MAX_LIFE_MS))
            self.assertTrue(0 < coefficient <= 100)
        self.assertTrue(all(c.t > 1.0 for c in got))
        self.assertGreaterEqual(max(c.args[2] for c in got), 99.0)
        self.assertEqual(sorted(c.args[0] for c in calls(r, "stiffness", "stop")), [7, 8])
        self.assertEqual(r.base.live(), {})

    def test_R5_R27_strength_and_master_scale_the_saturation_and_the_coefficient(self):
        full = calls(tl.run(fx.turn(1.0, 12.0)), "stiffness", "spring")    # over g_limit 9
        self.assertAlmostEqual(max(c.args[2] for c in full), 100.0, 6)
        self.assertEqual({c.args[3] for c in full}, {limits.SPRING_CAP_PCT})
        for cfg in (tl.cfg(stiffness=(True, 50)), tl.cfg(master=50)):
            got = calls(tl.run(fx.turn(1.0, 12.0), cfg=cfg), "stiffness", "spring")
            self.assertTrue(got)
            self.assertAlmostEqual(max(c.args[2] for c in got), 50.0, 6)
            for c in got:
                self.assertAlmostEqual(c.args[3], limits.SPRING_CAP_PCT / 2, 6)

    def test_R5_a_saturation_asked_above_the_spring_cap_is_sent_at_it(self):
        with mock.patch.object(effects, "STIFF_SATURATION_PCT", 30.0):
            got = calls(tl.run(fx.turn(1.0, 9.0)), "stiffness", "spring")
        self.assertTrue(got)
        self.assertEqual({c.args[3] for c in got}, {limits.SPRING_CAP_PCT})
        self.assertGreater(30.0, limits.SPRING_CAP_PCT)

    def test_R18_filter_clamps_and_low_passes(self):
        s = effects.State()
        mk = tl.model.Inputs
        self.assertEqual(effects.stiffness(mk(seq=1, t=0.0, g_force=50.0), s), [])  # primes only
        out = effects.stiffness(mk(seq=2, t=0.067, g_force=50.0), s)
        self.assertEqual((s.g_prev, effects.G_MAX), (30.0, 30.0))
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


class RawPin(unittest.TestCase):
    """Plan 4.7 W2 (brief M2, M): a magnitude's percent became a true percent of full torque and
    every effect kept the raw value it had. What each effect sends alone on its axis at strength
    100 and master 100, as the integer moza.raw makes of it, pinned."""

    AFTER = dict.fromkeys(("boost", "gear", "vtol", "countermeasure", "touchdown least",
                           "touchdown most", "buffet most"), tl.raw_of(SIZE))

    def test_M_each_effect_keeps_its_raw_value(self):
        from scffb import moza
        sent = {"boost": effects.BOOST_PCT, "gear": effects.THUNK_PCT, "vtol": effects.THUNK_PCT,
                "countermeasure": effects.CM_PCT, "touchdown least": effects.TD_PCT[0],
                "touchdown most": effects.TD_PCT[1], "buffet most": effects.BUFFET_PCT}
        self.assertEqual({k: moza.raw("magnitude", v) for k, v in sent.items()}, self.AFTER)
        # 25.0 (W4): raw 2,500 at the convention's unit until stage G-B; since then a true quarter
        # of full torque at the unit `grip` measured, raw 8,192 (plan 13.22 R122); since T823 two
        # thirds of it, raw 5,461, kept by T828 (the user's spring words, limits.SPRING_CAP_PCT).
        self.assertEqual(moza.raw("saturation", limits.SPRING_CAP_PCT), tl.raw_of(tl.SPRING_CAP))

    def test_W4_the_springs_saturation_follows_the_spring_cap(self):
        with mock.patch.object(limits, "SPRING_CAP_PCT", 6.0):
            got = calls(tl.run(fx.turn(1.0, 9.0)), "stiffness", "spring")
            s, mk, out = effects.State(), tl.model.Inputs, []
            for i in range(60):                     # the effect itself, not the governor's cap
                out = effects.stiffness(mk(seq=i, t=i * 0.067, g_force=9.0), s)
        self.assertTrue(got and out)
        self.assertEqual({c.args[3] for c in got}, {6.0})
        self.assertEqual({c.magnitude for c in out}, {6.0})

    def test_M_the_governor_plays_each_alone_unscaled(self):
        r = tl.run(fx.turn(1.0, 9.0))
        self.assertEqual({c.args[3] for c in r.base.made("spring")}, {limits.SPRING_CAP_PCT})


if __name__ == "__main__":
    unittest.main()
