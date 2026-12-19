"""How the effects stack on an axis (plan section 13.5, R59): events before cadences before beds,
an event taking the spring's room, the half-size rule, the 1 % stop, and the governor's own cap."""
import math
import random
import unittest
from unittest import mock

import scffb_testlib as tl
from scffb import base as B
from scffb import effects, governor as G, limits
from scffb.model import Inputs

# The plan's one size (13.4), restated: 10 since task T1046 (the user's "soft cap to 10%", Dec 19);
# 30 from task T828 (the user's "soft" ceiling, "30% across
# the board", Dec 14); two thirds of 70 from task T823 (their "Scale all by 2/3"), 70 before. The
# invented examples of section 13.5 (Example, Rules) keep their own numbers at
# the plan's cap of 75 and spring cap of 25, patched in (PLAN_13_5): they test the stacking rules,
# which do not change with the cap; OwnCap and RandomStacks run at the shipped cap and size.
SIZE = 10.0
PLAN_13_5 = (mock.patch.object(limits, "HARD_CAP_PCT", 75.0),
             mock.patch.object(limits, "SPRING_CAP_PCT", 25.0))


def plan_13_5(test):
    """Section 13.5's cap and spring cap for the length of each of `test`'s tests."""
    for patch in PLAN_13_5:
        patch.start()
        test.addCleanup(patch.stop)

TICK = limits.TICK_S
SEATED = dict(locomotion="SEATED", crew_role="PILOT", in_vehicle=True, vehicle_type="SPACESHIP")


def cmd(effect, slot, axis, size, rank, continuous=False, duration=None, gap=None):
    return tl.command(effect, slot, axis, size, continuous, gap=gap,
                      duration=duration)._replace(rank=rank)


def spring(axis, saturation):
    return tl.command("stiffness", effects.STIFF_SLOTS[axis], axis, saturation, kind="spring",
                      coefficient=100.0)


class Driver:
    """A governor on a FakeBase ticked by hand, one new snapshot a tick, `wanted(seq)` asked."""

    def __init__(self, wanted, cap=None):
        self.clock = tl.Clock(0.0)
        self.base = B.FakeBase(self.clock)
        self.base.open()
        self.gov = G.Governor(self.base, self.clock, wanted=tl.stub(lambda i: wanted(i.seq)),
                              cap=cap)
        self.seq = 0

    def tick(self, cfg=None):
        self.seq += 1
        r = self.gov.tick(Inputs(seq=self.seq, t=self.clock(), **SEATED), 0.05, tl.ON, cfg)
        self.clock.step(TICK)
        return r


def first_tick_after(t, length):
    """The first tick of the Driver's clock (a multiple of TICK) at or after t + length."""
    return TICK * math.ceil((t + length) / TICK - 1e-9)


def at(calls, t, slot=None, method="periodic"):
    return [c for c in calls if abs(c.t - t) < 1e-9 and c.method == method
            and (slot is None or c.args[0] == slot)]


class Example(unittest.TestCase):
    """Section 13.5's invented example, number for number, at the plan's cap of 75 (patched in
    since T823: the shipped cap is 20 since T1046, pinned in test_fence and test_moza_effects)."""

    def setUp(self):
        plan_13_5(self)
        self.assertEqual(limits.HARD_CAP_PCT, 75.0)
        self.assertEqual(limits.SPRING_CAP_PCT, 25.0)

    def test_y_spring_boost_gunfire_and_a_kick(self):
        def wanted(seq):
            out = [spring("y", 25.0), cmd("boost", 1, "y", 70.0, 2, continuous=True)]
            if seq >= 8:
                out.append(cmd("gunfire", 12, "y", 70.0, 1, continuous=True))
            if seq == 14:
                out.append(cmd("countermeasure", 5, "y", 70.0, 0, duration=60, gap=150))
            return out
        d = Driver(wanted)
        for _ in range(24):
            d.tick()
        calls = d.base.calls
        boost = [c for c in calls if c.method == "periodic" and c.args[0] == 1]
        self.assertEqual(boost[0].args[3], 70.0)      # tick 0: the spring's coefficient is still 0
        self.assertTrue(boost[1:])
        self.assertTrue(all(abs(c.args[3] - 50.0) < 1e-9 for c in boost[1:]))  # boost alone 50
        self.assertTrue(all(c.t < 7 * TICK + 1e-9 for c in boost))
        self.assertEqual([round(c.t, 6) for c in calls if c.method == "stop" and c.args[0] == 1],
                         [round(7 * TICK, 6)])                                # under 1: stopped
        gun = [c for c in calls if c.method == "periodic" and c.args[0] == 12]
        self.assertAlmostEqual(gun[0].args[3], 50.0, 9)
        self.assertAlmostEqual(gun[0].t, 7 * TICK, 9)
        t = 13 * TICK                                                          # the kick's tick
        kick = at(calls, t, 5)
        self.assertEqual([c.args[3] for c in kick], [70.0])
        tick = [c for c in calls if abs(c.t - t) < 1e-9]
        self.assertEqual(sorted((c.method, c.args[0]) for c in tick[:2]),
                         [("spring", 8), ("stop", 12)])                      # lowered first
        self.assertEqual((tick[2].method, tick[2].args[0]), ("periodic", 5))
        self.assertAlmostEqual(at(calls, t, 8, "spring")[0].args[3], 5.0, 9)
        # The first tick at or after the kick's 60 ms end plus one tick (S-1: its room is freed
        # TICK_S after its dated end): 3 ticks on, not 2.
        back = first_tick_after(t, 0.06 + TICK)
        self.assertAlmostEqual(back, t + 3 * TICK, 9)
        for held in (t + TICK, t + 2 * TICK):          # the room still held: nothing comes back
            self.assertEqual([round(c.args[3], 9) for c in at(calls, held, None, "spring")], [])
            self.assertEqual(at(calls, held, 12), [])
        self.assertEqual([c.args[3] for c in at(calls, back, 8, "spring")], [25.0])
        self.assertEqual([round(c.args[3], 9) for c in at(calls, back, 12)], [50.0])
        self.assertEqual([c for c in calls if c.method == "periodic" and c.args[0] == 1
                          and c.t > t], [])                                    # boost stays out
        self.assertTrue(all(c.sums["y"] <= 75.0 + 1e-9 for c in calls if c.sums))

    def test_x_two_beds_and_a_hit(self):
        def wanted(seq):
            out = [cmd("thrust", 9, "x", 70.0, 2, continuous=True),
                   cmd("buffet", 6, "x", 70.0, 2, continuous=True)]
            if seq == 6:
                out.append(cmd("hit", 10, "x", 70.0, 0, duration=80, gap=300))
            return out
        d = Driver(wanted)
        for _ in range(12):
            d.tick()
        calls = d.base.calls
        self.assertEqual(sorted(round(c.args[3], 6) for c in at(calls, 0.0)), [37.5, 37.5])
        t = 5 * TICK
        self.assertEqual([c.args[3] for c in at(calls, t, 10)], [70.0])
        tick = at(calls, t)
        self.assertEqual([c.args[0] for c in tick][-1], 10)                   # the hit last
        self.assertEqual(sorted(round(c.args[3], 6) for c in tick if c.args[0] != 10),
                         [2.5, 2.5])
        back = first_tick_after(t, 0.08 + TICK)    # the hit's 80 ms end plus one tick (S-1)
        self.assertAlmostEqual(back, t + 3 * TICK, 9)
        self.assertEqual(at(calls, t + 2 * TICK), [])
        self.assertEqual(sorted(round(c.args[3], 6) for c in at(calls, back)), [37.5, 37.5])
        self.assertTrue(all(c.sums["x"] <= 75.0 + 1e-9 for c in calls if c.sums))


class Rules(unittest.TestCase):
    """Section 13.5's rules with its invented numbers, at the plan's cap of 75 (as Example)."""

    def setUp(self):
        plan_13_5(self)

    def test_an_event_with_less_than_half_its_size_is_dropped_never_played_late(self):
        def wanted(seq):
            if seq == 2:
                return [cmd("touchdown", 4, "y", 50.0, 0, duration=300)]
            if seq == 3:
                return [cmd("gear", 2, "y", 70.0, 0), cmd("engines", 16, "y", 40.0, 0)]
            return []
        d = Driver(wanted)
        for _ in range(12):
            d.tick()
        self.assertEqual([c.args[3] for c in d.base.made("periodic") if c.args[0] == 4], [50.0])
        self.assertEqual([c for c in d.base.made("periodic") if c.args[0] == 2], [])  # 25 < 35
        self.assertEqual([c.args[3] for c in d.base.made("periodic") if c.args[0] == 16],
                         [25.0])                                     # 25 >= 20: the room

    def test_a_cadence_that_does_not_fit_waits_and_comes_back(self):
        def wanted(seq):
            out = [cmd("gunfire", 12, "y", 70.0, 1, continuous=True)]
            if seq == 3:
                out.append(cmd("touchdown", 4, "y", 70.0, 0, duration=120))
            return out
        d = Driver(wanted)
        for _ in range(10):
            d.tick()
        gun = [c for c in d.base.calls if c.args and c.args[0] == 12 and c.method != "open"]
        stop = [c for c in gun if c.method == "stop"]
        self.assertEqual(len(stop), 1)
        self.assertEqual(stop[0].t, 2 * TICK)
        again = [c for c in gun if c.method == "periodic" and c.t > stop[0].t]
        self.assertTrue(again)
        free = 2 * TICK + 0.12 + TICK          # the touchdown's end plus one tick (S-1)
        self.assertGreaterEqual(again[0].t, free - 1e-9)
        self.assertLess(again[0].t, free + TICK)
        self.assertEqual(again[0].args[3], 70.0)

    def test_F_D_a_bed_or_a_cadence_left_under_1_is_not_sent_and_a_live_one_stopped(self):
        """Rule 4 (R59, MIN_LIVE_PCT): an event of 74.5 on y leaves 0.5, and the boost bed playing
        at 70 is stopped, not lowered to 0.5; an event of 74.1 leaves 0.9, which a cadence of 1.5
        would take by the half-size rule, and gunfire playing at 1.5 is stopped, not sent at 0.9."""
        self.assertEqual(G.MIN_LIVE_PCT, 1.0)
        for effect, slot, rank, size, event in (("boost", 1, 2, 70.0, 74.5),
                                                 ("gunfire", 12, 1, 1.5, 74.1)):
            def wanted(seq, effect=effect, slot=slot, rank=rank, size=size, event=event):
                out = [cmd(effect, slot, "y", size, rank, continuous=True)]
                if seq == 3:
                    out.append(cmd("gear", 2, "y", event, 0, duration=400, gap=1000))
                return out
            d = Driver(wanted)
            for _ in range(6):
                d.tick()
            made = [c for c in d.base.made("periodic") if c.args[0] == slot]
            self.assertEqual([round(c.args[3], 6) for c in made if c.t < 2 * TICK + 1e-9],
                             [size], effect)
            self.assertEqual([c for c in made if 2 * TICK - 1e-9 < c.t], [], effect)
            self.assertEqual([round(c.t, 6) for c in d.base.calls
                              if c.method == "stop" and c.args[0] == slot],
                             [round(2 * TICK, 6)], effect)
            self.assertEqual([c.args[3] for c in d.base.made("periodic") if c.args[0] == 2],
                             [event], effect)

    def test_two_events_overlap_the_spring_follows_what_they_leave(self):
        """A gear thunk of 50 (300 ms) leaves the spring its 25; an engines event of 50 a tick
        later gets the 25 left (half its size) and the spring goes to 0, so it is stopped first;
        when the engines' 100 ms end, the spring is back at 25 within a tick while the thunk
        still plays, starting again from a coefficient of 0 (R18)."""
        def wanted(seq):
            out = [spring("y", 25.0)]
            if seq == 4:
                out.append(cmd("gear", 2, "y", 50.0, 0, duration=300))
            if seq == 5:
                out.append(cmd("engines", 16, "y", 50.0, 0, duration=100))
            return out
        d = Driver(wanted)
        for _ in range(16):
            d.tick()
        calls = d.base.calls
        t5 = 4 * TICK
        self.assertEqual([c.args[3] for c in at(calls, 3 * TICK, 2)], [50.0])
        self.assertEqual(at(calls, 3 * TICK, 8, "spring"), [])          # 50 + 25 fit: unchanged
        tick = [(c.method, c.args[0]) for c in calls if abs(c.t - t5) < 1e-9]
        self.assertEqual(tick, [("stop", 8), ("periodic", 16)])
        self.assertEqual([c.args[3] for c in at(calls, t5, 16)], [25.0])
        back = [c for c in d.base.made("spring") if c.t > t5]
        self.assertGreaterEqual(back[0].t, t5 + 0.1 - 1e-9)
        self.assertLess(back[0].t, t5 + 0.1 + TICK + 1e-9)               # within a tick
        self.assertEqual(back[0].args[3], 25.0)
        self.assertLessEqual(back[0].args[2], limits.STIFF_SLEW_PCT_PER_S * TICK + 1e-6)
        self.assertIn(2, d.base.live(back[0].t))                         # the thunk still plays
        self.assertTrue(all(c.sums["y"] <= 75.0 + 1e-9 for c in calls if c.sums))


class OwnCap(unittest.TestCase):
    def beds(self, cap):
        d = Driver(lambda seq: [cmd("thrust", 9, "x", SIZE, 2, continuous=True)], cap=cap)
        d.tick()
        return d.gov.cap(), d.base.made("periodic")[0].args[3]

    def test_cap_can_only_lower(self):
        self.assertEqual(self.beds(80), (20.0, SIZE))         # the shipped cap, 20 since T1046 (40 from T828)
        self.assertEqual(self.beds(None), (20.0, SIZE))
        self.assertEqual(self.beds(7.5), (7.5, 7.5))
        for bad in (float("nan"), "7", True, float("inf")):
            self.assertEqual(self.beds(bad)[0], 20.0, bad)

    def test_the_limit_is_read_at_use(self):
        with mock.patch.object(limits, "HARD_CAP_PCT", 8.0):
            self.assertEqual(self.beds(None), (8.0, 8.0))
            self.assertEqual(self.beds(80), (8.0, 8.0))


class RandomStacks(unittest.TestCase):
    SPECS = [("thrust", 9, "x", 2, True), ("buffet", 6, "x", 2, True),
             ("quantum", 15, "x", 2, True), ("hit", 10, "x", 0, False),
             ("missile_warning", 11, "x", 1, False), ("missile_launch", 13, "x", 0, False),
             ("vtol", 3, "x", 0, False), ("boost", 1, "y", 2, True),
             ("gunfire", 12, "y", 1, True), ("gear", 2, "y", 0, False),
             ("touchdown", 4, "y", 0, False), ("countermeasure", 5, "y", 0, False),
             ("engines", 16, "y", 0, False), ("boost_kick", 17, "y", 0, False)]

    def test_R59_2000_random_sets_never_pass_the_cap_events_never_small_or_late(self):
        sets = 0
        for seed in range(20):
            for cap in (None, 7.5):
                rnd = random.Random(seed)
                top = limits.HARD_CAP_PCT if cap is None else cap      # 20 since T1046 (40 from T828)
                asked = {}

                def wanted(seq, rnd=rnd, asked=asked, top=top):
                    asked.clear()
                    out = []
                    for effect, slot, axis, rank, cont in self.SPECS:
                        if rnd.random() < (0.6 if cont else 0.2):
                            size = rnd.uniform(0, 1.2 * SIZE)
                            asked[slot] = size
                            out.append(cmd(effect, slot, axis, size, rank, cont,
                                           duration=rnd.choice((60, 80, 100, 120, 400))))
                    for axis in ("x", "y"):
                        if rnd.random() < 0.5:
                            out.append(spring(axis, rnd.uniform(0, 30.0 * 2 / 3)))
                    return out
                d = Driver(wanted, cap=cap)
                for _n in range(50):
                    r = d.tick()
                    sets += 1
                    for axis in B.AXES:
                        self.assertLessEqual(d.base.live_sum(axis), top + 1e-9, (seed, cap))
                    for s in r.sent:
                        if s.kind == "periodic" and not s.continuous:
                            self.assertIn(s.slot, asked, (seed, cap, s))     # never late
                            if dict((sp[1], sp[3]) for sp in self.SPECS)[s.slot] == 0:
                                want = min(asked[s.slot], top)
                                self.assertGreaterEqual(s.magnitude, want / 2 - 1e-9, s)
                for c in d.base.calls:
                    if c.sums:
                        for axis in B.AXES:
                            self.assertLessEqual(c.sums[axis], top + 1e-9, (seed, cap, c))
                for c in d.base.made("spring"):
                    self.assertLessEqual(c.args[3], limits.SPRING_CAP_PCT + 1e-9)
        self.assertEqual(sets, 2000)


if __name__ == "__main__":
    unittest.main()
