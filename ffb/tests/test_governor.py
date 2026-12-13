"""The governor and the base's refusals (R2, R3, R5 to R9, R12, R13, R18's slew)."""
import itertools
import random
import unittest
from unittest import mock

import scffb_testlib as tl
import fixtures as fx
from scffb import base as B
from scffb import effects, governor as G, limits
from scffb.model import Inputs

CAP = 25.0                     # the plan's cap, written out (limits is pinned in test_fence)
TICK = limits.TICK_S
SEATED = dict(locomotion="SEATED", crew_role="PILOT", in_vehicle=True, vehicle_type="SPACESHIP")


def inputs(seq, t, **kw):
    return Inputs(seq=seq, t=t, **dict(SEATED, **kw))


def boost_only(_inputs):
    return [tl.command("boost", 1, "y", 12.0, continuous=True)]


class Driver:
    """A governor on a FakeBase, ticked by hand: one new snapshot per tick unless told."""

    def __init__(self, wanted=boost_only, fake=None):
        self.clock = tl.Clock(0.0)
        self.base = fake or B.FakeBase(self.clock)
        self.base.clock = self.clock
        self.base.open()
        self.gov = G.Governor(self.base, self.clock, wanted=tl.stub(wanted))
        self.seq = 0

    def tick(self, flags=tl.ON, cfg=None, age=0.05, new=True, **kw):
        if new:
            self.seq += 1
        r = self.gov.tick(inputs(self.seq, self.clock(), **kw), age, flags, cfg)
        self.clock.step(TICK)
        return r

    def since(self, t):
        return [c for c in self.base.calls if c.t >= t - 1e-9]


class Refusals(unittest.TestCase):
    def fake(self):
        f = B.FakeBase(tl.Clock(0.0))
        f.open()
        return f

    def test_R2_magnitude_and_saturation_at_most_the_cap(self):
        f = self.fake()
        f.periodic(1, "sine", "y", 25.0, 25, 100)
        f.spring(7, "x", 100, 25.0, 100)
        for bad in (25.0 + 1e-9, 25.01, 26, float("nan"), float("inf"), -1.0, "10", True, None):
            with self.assertRaises(B.Refused, msg=repr(bad)):
                f.periodic(2, "sine", "y", bad, 25, 100)
            with self.assertRaises(B.Refused, msg=repr(bad)):
                f.spring(8, "y", 50, bad, 100)
        self.assertEqual(sorted(f.live()), [1, 7])
        self.assertEqual(len(f.made("periodic", "refused")), 9)

    def test_R2_slot_axis_wave_period_coefficient(self):
        f = self.fake()
        for args in ((0, "sine", "y", 5, 25, 100), (9, "sine", "y", 5, 25, 100),
                     (True, "sine", "y", 5, 25, 100), (1, "saw", "y", 5, 25, 100),
                     (1, "sine", "z", 5, 25, 100), (1, "sine", "y", 5, 9, 100),
                     (1, "sine", "y", 5, 201, 100), (1, "sine", "y", 5, None, 100)):
            with self.assertRaises(B.Refused, msg=repr(args)):
                f.periodic(*args)
        for coefficient in (-1, 100.5, float("nan"), None):
            with self.assertRaises(B.Refused):
                f.spring(7, "x", coefficient, 10, 100)
        self.assertEqual(f.live(), {})

    def test_R3_duration_from_1_to_max_life(self):
        f = self.fake()
        f.periodic(1, "sine", "y", 5, 25, 1)
        f.periodic(2, "sine", "y", 5, 25, 500)
        for bad in (0, -1, 0.5, 500.5, 501, None, float("nan"), "100"):
            with self.assertRaises(B.Refused, msg=repr(bad)):
                f.periodic(3, "sine", "y", 5, 25, bad)
        self.assertEqual(sorted(f.live()), [1, 2])

    def test_R3_a_command_lives_its_duration_a_refresh_restarts_it(self):
        clock = tl.Clock(0.0)
        f = B.FakeBase(clock)
        f.open()
        f.periodic(1, "sine", "y", 5, 25, 500)
        self.assertIn(1, f.live(0.499))
        self.assertNotIn(1, f.live(0.5))
        clock.set(0.3)
        f.periodic(1, "sine", "y", 5, 25, 500)
        self.assertIn(1, f.live(0.79))
        f.stop(1)
        self.assertEqual(f.live(0.31), {})

    def test_R3_every_command_the_governor_sends_has_a_duration(self):
        for stream in (fx.boost(), fx.gear_cycle(), fx.turn(), fx.two_landings()):
            for c in tl.sends(tl.run(stream).base):
                duration = c.args[-1]
                self.assertTrue(1 <= duration <= limits.MAX_LIFE_MS)

    def test_closed_base_and_fail_on(self):
        f = B.FakeBase(tl.Clock(0.0))
        with self.assertRaises(B.BaseUnavailable):
            f.periodic(1, "sine", "y", 5, 25, 100)
        f.fail_on("open", B.BaseUnavailable, times=1)
        with self.assertRaises(B.BaseUnavailable):
            f.open()
        self.assertEqual(f.open()["model"], "AB6")


class AxisSum(unittest.TestCase):
    def test_R5_boost_and_gear_scaled_by_one_factor(self):
        def wanted(i):
            out = [tl.command("boost", 1, "y", 12.0, continuous=True)]
            if i.seq == 5:
                out.append(tl.command("gear", 2, "y", 15.0))
            return out
        d = Driver(wanted)
        for _ in range(8):
            d.tick()
        f = 25.0 / 27.0
        at = [c for c in d.base.calls if c.method == "periodic" and abs(c.t - 4 * TICK) < 1e-9]
        self.assertEqual(sorted(round(c.args[3], 6) for c in at), [round(12 * f, 6),
                                                                   round(15 * f, 6)])
        self.assertTrue(all(c.sums["y"] <= CAP + 1e-9 for c in d.base.calls if c.sums))

    def test_R5_random_sets_never_pass_the_cap_on_an_axis(self):
        specs = [("boost", 1, "y", True), ("gear", 2, "y", False), ("vtol", 3, "x", False),
                 ("touchdown", 4, "y", False), ("countermeasure", 5, "y", False),
                 ("buffet", 6, "x", True)]
        for seed in range(12):
            rnd = random.Random(seed)

            def wanted(_i, rnd=rnd):
                out = []
                for effect, slot, axis, cont in specs:
                    if rnd.random() < (0.7 if cont else 0.25):
                        out.append(tl.command(effect, slot, axis, rnd.uniform(0, 30), cont,
                                              duration=rnd.choice((60, 100, 120, 300))))
                for slot, axis in ((7, "x"), (8, "y")):
                    if rnd.random() < 0.6:
                        out.append(tl.command("stiffness", slot, axis, rnd.uniform(0, 25),
                                              kind="spring", coefficient=rnd.uniform(0, 100)))
                return out
            d = Driver(wanted)
            for n in range(120):
                d.tick(new=n % 3 != 2, cfg=tl.cfg(master=rnd.choice((40, 100))))
                for axis in B.AXES:
                    self.assertLessEqual(d.base.live_sum(axis), CAP + 1e-9, (seed, n, axis))
            sums = [c.sums[a] for c in d.base.calls if c.sums for a in B.AXES]
            self.assertTrue(sums)
            self.assertLessEqual(max(sums), CAP + 1e-9, seed)


class Freshness(unittest.TestCase):
    def last_before(self, t):
        return max(s for s, _ in fx.hole() if s < t)

    def check(self, r, t_last):
        quiet = t_last + 0.3 + TICK + 1e-9
        late = [c for c in tl.sends(r.base) if quiet < c.t < 3.0]
        self.assertEqual(late, [])
        alls = [c for c in r.base.calls if c.method == "stop_all" and t_last < c.t < 3.0]
        self.assertEqual(len(alls), 1)
        self.assertLessEqual(alls[0].t, quiet)
        self.assertEqual(r.base.live(quiet + limits.MAX_LIFE_MS / 1000.0), {})

    def test_R6_a_hole_stops_everything_once(self):
        t_last = self.last_before(1.0)
        self.check(tl.run(fx.hole()), t_last)
        self.check(tl.run(fx.hole(), reader_stale_s=0.25), t_last)
        r = tl.run(fx.hole())
        self.assertTrue(any(c.t > 3.0 for c in tl.sends(r.base)))    # back after the hole

    def test_R6_nothing_live_even_when_stop_all_fails(self):
        t_last = self.last_before(1.0)
        fake = B.FakeBase(tl.Clock(0.0))
        fake.fail_on("stop_all")
        r = tl.run(fx.hole(), fake=fake)
        quiet = t_last + 0.3 + TICK + 1e-9
        self.assertEqual([c for c in tl.sends(r.base) if quiet < c.t < 3.0], [])
        self.assertEqual(r.base.live(quiet + limits.MAX_LIFE_MS / 1000.0), {})


class Gate(unittest.TestCase):
    PARTS = {"locomotion": ("SEATED", "ON_FOOT"), "crew_role": ("PILOT", "GUNNER"),
             "in_vehicle": (True, False), "vehicle_type": ("SPACESHIP", "GROUND")}

    def test_R7_every_combination_of_the_six_parts(self):
        for combo in itertools.product((True, False, None), repeat=6):
            d = Driver()
            self.assertEqual(d.tick().state, "active")
            kw = {}
            for (name, (yes, no)), value in zip(self.PARTS.items(), combo[:4]):
                kw[name] = yes if value is True else no if value is False else None
            front, fresh = combo[4], combo[5]
            flags = tl.ON._replace(front=front)
            t = d.clock()
            if fresh is None:
                r = d.gov.tick(None, None, flags, None)
            else:
                r = d.tick(flags=flags, age=0.05 if fresh else 0.31, **kw)
            if all(v is True for v in combo):
                self.assertEqual(r.state, "active", combo)
                continue
            self.assertEqual((r.state, r.stop_all, r.sent), ("ready", True, ()), combo)
            self.assertIn(r.why, G.READY_WHYS)
            self.assertEqual([c.method for c in d.since(t)], ["stop_all"], combo)
            self.assertEqual(d.base.live(), {}, combo)

    def test_R7_leaving_the_seat_mid_boost_stops_at_once(self):
        r = tl.run(fx.leave_seat_mid_boost())
        boost = tl.effect_calls(r.base, "boost", "periodic")
        self.assertTrue(boost)
        self.assertTrue(all(c.t < 2.0 + TICK for c in boost))
        alls = [c for c in r.base.calls if c.method == "stop_all"]
        self.assertEqual(len(alls), 1)
        self.assertTrue(2.0 <= alls[0].t <= 2.0 + fx.DT + TICK)


class Switch(unittest.TestCase):
    @mock.patch.object(limits, "SWITCH", ("AB6", 57))
    def test_R8_rig_switch_down_up_none(self):
        d = Driver()
        self.assertEqual(d.tick(flags=tl.ON._replace(switch=True)).state, "active")
        for value, word in ((False, "off"), (None, None), ("down", None)):
            r = d.tick(flags=tl.ON._replace(switch=value))
            self.assertEqual((r.state, r.why, r.switch), ("off", "switch", word))
            self.assertEqual(r.sent, ())
            self.assertEqual(d.base.live(), {})
            self.assertEqual(d.tick(flags=tl.ON._replace(switch=True)).state, "active")
        self.assertEqual(len(d.base.made("stop_all")), 3)

    def test_R8_no_rig_switch_settings_only(self):
        self.assertIsNone(limits.SWITCH)
        d = Driver()
        r = d.tick(flags=tl.ON._replace(switch=False))
        self.assertEqual((r.state, r.switch), ("active", None))
        r = d.tick(cfg=tl.cfg(enabled=False))
        self.assertEqual((r.state, r.why, r.stop_all), ("off", "settings", True))


class Knob(unittest.TestCase):
    def state(self, d, knob):
        r = d.tick(flags=tl.ON._replace(knob=knob))
        return r.state, r.why, r.knob

    def test_R9_the_five_detents(self):
        for detent, want in ((17, ("active", "", 1)), (18, ("active", "", 2)),
                             (19, ("muted", "knob on 3", 3)), (20, ("muted", "knob on 4", 4)),
                             (21, ("muted", "knob on 5", 5))):
            self.assertEqual(self.state(Driver(), detent), want)
            self.assertEqual(self.state(Driver(), frozenset({detent})), want)

    def test_R9_muted_until_a_detent_is_seen(self):
        d = Driver()
        for knob in (None, (), [], "17", 16, (3, 22)):
            self.assertEqual(self.state(d, knob)[:2], ("muted", "knob not seen"), knob)
        self.assertEqual(d.base.calls[1:], [])         # only the open

    def test_R9_between_detents_keeps_the_last_two_at_once_newest_wins(self):
        d = Driver()
        self.assertEqual(self.state(d, (17,))[0], "active")
        self.assertEqual(self.state(d, ())[0], "active")                 # turning
        self.assertEqual(self.state(d, (17,))[0], "active")
        self.assertEqual(self.state(d, (17, 19))[:2], ("muted", "knob on 3"))
        self.assertEqual(self.state(d, (17, 19))[:2], ("muted", "knob on 3"))
        self.assertEqual(self.state(d, (17,))[0], "active")
        self.assertEqual(self.state(d, ())[0], "active")
        self.assertEqual(self.state(d, (17, 19))[:2], ("muted", "knob not seen"))  # can't tell
        self.assertEqual(self.state(d, (19,))[:2], ("muted", "knob on 3"))
        self.assertEqual(self.state(d, (18,))[0], "active")
        self.assertEqual(self.state(d, (18, 20))[:2], ("muted", "knob on 4"))
        self.assertEqual(self.state(d, None)[:2], ("muted", "knob not seen"))
        d2 = Driver()
        self.assertEqual(self.state(d2, (17, 18))[:2], ("muted", "knob not seen"))

    def test_R9_muting_stops_everything_at_that_tick(self):
        d = Driver()
        d.tick()
        r = d.tick(flags=tl.ON._replace(knob=20))
        self.assertEqual((r.state, r.stop_all, r.sent), ("muted", True, ()))
        self.assertEqual(d.base.live(), {})


class Faults(unittest.TestCase):
    @staticmethod
    def busy(i):
        out = [tl.command("boost", 1, "y", 12.0, continuous=i.seq % 9 < 6),
               tl.command("stiffness", 8, "y", 20.0, kind="spring", coefficient=60.0)]
        if i.seq % 4 == 0:
            out.append(tl.command("gear", 2, "y", 15.0))
        return [c for c in out if c.continuous or c.effect != "boost"]

    def test_R12_any_method_failing_at_any_depth(self):
        rnd = random.Random(7)
        for method in ("periodic", "spring", "stop", "stop_all"):
            for after in [0, 1, 2] + [rnd.randrange(3, 40) for _ in range(4)]:
                for times in (1, None):
                    d = Driver(self.busy)
                    d.base.fail_on(method, after=after, times=times)
                    for _ in range(300):
                        r = d.tick()                      # never raises
                        self.assertIn(r.state, G.STATES)
                    raised = [c for c in d.base.calls if c.outcome == "raised"]
                    for c in raised:
                        after_it = [x for x in d.base.calls
                                    if abs(x.t - c.t) < 1e-9 and d.base.calls.index(x)
                                    > d.base.calls.index(c)]
                        self.assertTrue(all(x.method == "stop_all" for x in after_it),
                                        (method, after, after_it))
                        self.assertLessEqual(len(after_it), 1)
                    # The spring is asked for at every tick, so with it always failing every
                    # tick faults and the run latches; other methods are called with good calls
                    # between, which end the run ("in a row").
                    if times is None and raised and method == "spring":
                        end = d.clock()
                        self.assertEqual(d.gov.state, "fault", (method, after))
                        self.assertEqual(d.base.live(end + limits.MAX_LIFE_MS / 1000.0), {})

    def test_R12_latches_at_ten_and_leaves_on_switch_off_and_on(self):
        d = Driver()
        d.base.fail_on("periodic")
        states = [d.tick().state for _ in range(limits.FAULT_LATCH)]
        self.assertEqual(states[:-1], ["waiting"] * (limits.FAULT_LATCH - 1))
        self.assertEqual(states[-1], "fault")
        n = len(d.base.calls)
        r = d.tick()
        self.assertEqual((r.state, r.why), ("fault", "base faults"))
        self.assertEqual(len(d.base.calls), n)
        self.assertEqual(d.tick(cfg=tl.cfg(enabled=False)).state, "off")
        d.base.fail_on("periodic", times=0)
        self.assertEqual(d.tick().state, "active")

    def test_R12_a_good_call_resets_the_run(self):
        d = Driver()
        d.base.fail_on("periodic", times=limits.FAULT_LATCH - 1)
        for _ in range(limits.FAULT_LATCH - 1):
            d.tick()
        self.assertEqual(d.tick().state, "active")
        d.base.fail_on("periodic", times=limits.FAULT_LATCH - 1)
        fails = 0
        while fails < limits.FAULT_LATCH - 1:
            r = d.tick()
            fails += r.fault
            self.assertNotEqual(r.state, "fault")
        self.assertEqual(d.tick().state, "active")

    def test_R12_an_effect_raising_sends_nothing_and_stops(self):
        flaky = {"n": 0}

        def wanted(inputs, previous, state, cfg):
            flaky["n"] += 1
            if flaky["n"] == 3:
                raise RuntimeError("secret/path/in/text")
            return boost_only(inputs)
        d = Driver()
        d.gov._wanted = wanted
        d.tick()
        d.tick()
        r = d.tick()
        self.assertEqual((r.state, r.error, r.stop_all, r.sent), ("ready", "RuntimeError", True, ()))
        self.assertEqual(d.tick().state, "active")


class Budget(unittest.TestCase):
    def test_R13_a_one_shot_at_most_once_per_its_gap(self):
        r = tl.run(fx.gear_flip())
        got = tl.effect_calls(r.base, "gear", "periodic")
        self.assertGreater(len(got), 5)
        gaps = [b.t - a.t for a, b in zip(got, got[1:])]
        self.assertGreaterEqual(min(gaps), effects.THUNK_GAP_MS / 1000.0 - 1e-9)

    def test_R13_at_most_the_budget_in_any_second(self):
        def flood(_i):
            out = [tl.command(e, s, a, 3.0) for e, s, a in
                   (("gear", 2, "y"), ("vtol", 3, "x"), ("touchdown", 4, "y"),
                    ("countermeasure", 5, "y"))]
            out += [tl.command("boost", 1, "y", 3.0, True), tl.command("buffet", 6, "x", 3.0, True)]
            return out
        d = Driver(flood)
        for _ in range(200):
            d.tick()
        times = [c.t for c in d.base.calls if c.method not in ("open", "stop_all")]
        worst = max(sum(1 for u in times if t - 1.0 < u <= t + 1e-9) for t in times)
        self.assertLessEqual(worst, limits.MAX_CMDS_PER_S)
        self.assertGreater(worst, limits.MAX_CMDS_PER_S - 5)
        self.assertGreater(d.gov.counts["lapsed"], 0)
        self.assertEqual(d.gov.counts["faults"], 0)


class Slew(unittest.TestCase):
    def check(self, springs, start):
        last = {}
        for c in springs:
            slot, coefficient = c.args[0], c.args[2]
            t0, v0 = last.get(slot, (start - TICK, 0.0))
            self.assertLessEqual(abs(coefficient - v0), 40.0 * (c.t - t0) + 1e-6, (slot, c.t))
            last[slot] = (c.t, coefficient)

    def test_R18_spring_slews_up_and_down(self):
        r = tl.run(fx.turn(1.0, 9.0))
        springs = tl.effect_calls(r.base, "stiffness", "spring")
        self.check(springs, springs[0].t)
        down = [c for c in springs if c.t > 5.0]
        self.assertTrue(down)
        self.assertGreaterEqual(down[-1].t - 5.0, (100 - 10) / 40.0 - 0.5)   # slewed down

    def test_R18_a_stop_drops_it_at_once_and_it_starts_again_from_zero(self):
        r = tl.run(fx.turn(1.0, 9.0), flags_at=lambda t: tl.ON._replace(
            knob=20 if 3.0 <= t < 3.5 else 17))
        springs = tl.effect_calls(r.base, "stiffness", "spring")
        stop = [c for c in r.base.calls if c.method == "stop_all" and 3.0 <= c.t < 3.5]
        self.assertEqual(len(stop), 1)
        self.assertEqual(r.base.live(stop[0].t), {})
        self.check([c for c in springs if c.t < 3.0], springs[0].t)
        again = [c for c in springs if c.t >= 3.5]
        self.check(again, again[0].t)


if __name__ == "__main__":
    unittest.main()
