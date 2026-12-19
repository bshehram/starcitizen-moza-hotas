"""The governor and the base's refusals (R2, R3, R5 to R9, R12, R13, R18's slew). The stacking of
section 13.5 (R59) is in test_governor_stack.py."""
import itertools
import random
import unittest
from unittest import mock

import scffb_testlib as tl
import fixtures as fx
from scffb import base as B
from scffb import effects, governor as G, limits
from scffb.model import Inputs

CAP = limits.HARD_CAP_PCT      # the user's ceiling (20 since Dec 19, T1046; 40 from T828, 75 from Dec 13), pinned in test_fence
# An invented size for the stacking rules, three quarters of the cap, as the plan's one size was until
# T1046 (30 of 40). The shipped size is 10 of 20 since then (PLAN_SIZE, the user's "soft cap to 10%"):
# two of them fit side by side, so at that size an event would leave a bed its whole size and the rules
# here would have nothing to lower (test_T1046_two_of_the_plans_size_fit_side_by_side).
PLAN_SIZE = 10.0
SIZE = 15.0
TICK = limits.TICK_S
SEATED = dict(locomotion="SEATED", crew_role="PILOT", in_vehicle=True, vehicle_type="SPACESHIP")


def inputs(seq, t, **kw):
    return Inputs(seq=seq, t=t, **dict(SEATED, **kw))


def boost_only(_inputs):
    return [tl.command("boost", 1, "y", 12.0, continuous=True)]


def spring(axis="y", saturation=10.0, coefficient=100.0):
    """A stiffness spring on its axis's slot (7 on x, 8 on y)."""
    return tl.command("stiffness", effects.STIFF_SLOTS[axis], axis, saturation, kind="spring",
                      coefficient=coefficient)


def flood(_i):
    """Four one-shots with no gap at every snapshot, and two continuous effects."""
    out = [tl.command(e, s, a, 3.0) for e, s, a in
           (("gear", 2, "y"), ("vtol", 3, "x"), ("touchdown", 4, "y"),
            ("countermeasure", 5, "y"))]
    out += [tl.command("boost", 1, "y", 3.0, True), tl.command("buffet", 6, "x", 3.0, True)]
    return out


def boom(_i):
    raise ValueError("secret/path/in/text")


def slot_calls(fake, slot, method):
    return [c for c in fake.calls if c.method == method and c.outcome == "ok" and c.args[0] == slot]


class BadSettings:
    """Settings whose `effect` raises: the governor's own code raises inside `_send`."""
    enabled, master = True, 100.0

    def effect(self, name):
        raise KeyError(name)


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
        f.periodic(1, "sine", "y", CAP, 25, 100)
        f.spring(7, "x", 100, CAP, 100)
        for bad in (CAP + 1e-9, CAP + 0.01, CAP + 1, float("nan"), float("inf"), -1.0, "10", True,
                    None):
            with self.assertRaises(B.Refused, msg=repr(bad)):
                f.periodic(2, "sine", "y", bad, 25, 100)
            with self.assertRaises(B.Refused, msg=repr(bad)):
                f.spring(8, "y", 50, bad, 100)
        self.assertEqual(sorted(f.live()), [1, 7])
        self.assertEqual(len(f.made("periodic", "refused")), 9)

    def test_R2_slot_axis_wave_period_coefficient(self):
        f = self.fake()
        for args in ((0, "sine", "y", 5, 25, 100), (14, "sine", "y", 5, 25, 100),
                     (25, "sine", "y", 5, 25, 100),          # past 24, the last (M14)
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
    def test_T1046_two_of_the_plans_size_fit_side_by_side(self):
        """At the shipped cap (20) and size (10) an event of full size beside a bed of full size lowers
        nothing (at 40 and 30 it left the bed 10); a second bed then shares what is left, 5 each."""
        self.assertEqual((PLAN_SIZE, 2 * PLAN_SIZE), (effects.SIZE_PCT, limits.HARD_CAP_PCT))
        for beds, want in ((1, [PLAN_SIZE]), (2, [PLAN_SIZE / 2] * 2)):
            def wanted(i, beds=beds):
                out = [tl.command(n, s, "y", PLAN_SIZE, continuous=True)
                       for n, s in (("boost", 1), ("thrust", 9))[:beds]]
                return out + ([tl.command("gear", 2, "y", PLAN_SIZE, duration=200)]
                              if i.seq == 5 else [])
            d = Driver(wanted)
            for _ in range(7):
                d.tick()
            gear = slot_calls(d.base, 2, "periodic")
            self.assertEqual([round(c.args[3], 6) for c in gear], [PLAN_SIZE])
            live = [round(e.magnitude, 6) for s, e in d.base.live().items() if s in (1, 9)]
            self.assertEqual(live, want, beds)

    def test_a_continuous_command_of_any_rank_is_in_the_axis_sum(self):
        """Review T1057: a continuous command that says it is an event (rank 0; no effect makes one) was
        neither kept nor counted, so one already live stayed at its size beside a bed of the cap's."""
        for rank in (0, 1, 2, None, 7):
            def wanted(i, rank=rank):
                odd = tl.command("thrust", 9, "y", CAP, continuous=True)
                out = [odd if i.seq < 4 else odd._replace(rank=rank)]
                return out + ([tl.command("boost", 1, "y", CAP, continuous=True)] if i.seq >= 4 else [])
            d = Driver(wanted)
            for _ in range(10):
                d.tick()
                self.assertLessEqual(d.base.live_sum("y"), CAP + 1e-6, rank)
            self.assertIn(9, d.base.live(), "it plays on")

    def test_R5_two_beds_share_one_factor_an_event_comes_first_whole(self):
        """Two beds of SIZE on y share the cap by one factor (10 each under 20); an event of SIZE
        then plays whole and the two share what it leaves; at its end they are back."""
        def wanted(i):
            out = [tl.command("boost", 1, "y", SIZE, continuous=True),
                   tl.command("thrust", 9, "y", SIZE, continuous=True)]
            if i.seq == 5:
                out.append(tl.command("gear", 2, "y", SIZE, duration=100))
            return out
        d = Driver(wanted)
        for _ in range(12):
            d.tick()
        half = CAP / 2.0
        first = [round(c.args[3], 6) for c in d.base.calls
                 if c.method == "periodic" and abs(c.t) < 1e-9]
        self.assertEqual(sorted(first), [round(half, 6)] * 2)
        gear = slot_calls(d.base, 2, "periodic")
        self.assertEqual([round(c.args[3], 6) for c in gear], [round(SIZE, 6)])
        t = gear[0].t
        at = [round(c.args[3], 6) for c in d.base.calls
              if c.method == "periodic" and c.args[0] in (1, 9) and abs(c.t - t) < 1e-9]
        self.assertEqual(at, [round((CAP - SIZE) / 2, 6)] * 2)
        back = [c for c in d.base.calls if c.method == "periodic" and c.args[0] in (1, 9)
                and t + 0.1 - 1e-9 <= c.t < t + 0.1 + TICK]
        self.assertEqual(sorted(round(c.args[3], 6) for c in back), [round(half, 6)] * 2)
        self.assertTrue(all(c.sums["y"] <= CAP + 1e-9 for c in d.base.calls if c.sums))

    def test_R5_random_sets_never_pass_the_cap_on_an_axis(self):
        """Random wanted effects, springs among them, and random settings changes: the live sum
        per axis (magnitudes plus saturations) is at or under the cap after every tick and after
        every single call."""
        specs = [("boost", 1, "y", True), ("gear", 2, "y", False), ("vtol", 3, "x", False),
                 ("touchdown", 4, "y", False), ("countermeasure", 5, "y", False),
                 ("buffet", 6, "x", True)]
        springs_sent = 0
        for seed in range(16):
            rnd = random.Random(seed)

            def wanted(_i, rnd=rnd):
                out = []
                for effect, slot, axis, cont in specs:
                    if rnd.random() < (0.7 if cont else 0.25):
                        out.append(tl.command(effect, slot, axis, rnd.uniform(0, 1.2 * CAP),
                                              cont, duration=rnd.choice((60, 100, 120, 300))))
                for axis in ("x", "y"):
                    if rnd.random() < 0.6:
                        out.append(spring(axis, rnd.uniform(0, 1.2 * limits.SPRING_CAP_PCT),
                                          rnd.uniform(0, 100)))
                return out
            d = Driver(wanted)
            cfg = tl.cfg()
            for n in range(160):
                if rnd.random() < 0.15:
                    cfg = tl.cfg(master=rnd.choice((0, 40, 70, 100)),
                                 stiffness=(rnd.random() < 0.85, rnd.choice((0, 30, 60, 100))),
                                 boost=(True, rnd.choice((50, 100))))
                d.tick(new=n % 3 != 2, cfg=cfg)
                for axis in B.AXES:
                    self.assertLessEqual(d.base.live_sum(axis), CAP + 1e-9, (seed, n, axis))
            sums = [c.sums[a] for c in d.base.calls if c.sums for a in B.AXES]
            self.assertTrue(sums)
            self.assertLessEqual(max(sums), CAP + 1e-9, seed)
            for c in d.base.made("spring"):
                springs_sent += 1
                self.assertLessEqual(c.args[3], limits.SPRING_CAP_PCT + 1e-9, (seed, c))
        self.assertGreater(springs_sent, 100)

    def test_R5_R59_a_spring_first_wanted_while_an_event_plays_starts_at_what_it_leaves(self):
        """An event of SIZE plays on y when the spring is first wanted (15 + 5.56 > 20): the
        spring starts at the 5 the event leaves, its coefficient at most one tick's step above 0, and is
        at its own saturation from the tick the event's record ends. On x it starts whole.
        (Until section 13.5 it waited unsent for the one-shot to end; its test "a one-shot leaves
        every send of the spring at one saturation" is replaced by 13.5's rule 1, in
        test_governor_stack.py.)"""
        def wanted(i):
            out = []
            if i.seq == 2:
                out.append(tl.command("touchdown", 4, "y", SIZE, gap=1000, duration=120))
            if i.seq >= 3:
                out += [spring("y", limits.SPRING_CAP_PCT), spring("x", limits.SPRING_CAP_PCT)]
            return out
        d = Driver(wanted)
        for _ in range(10):
            d.tick()
        td = slot_calls(d.base, 4, "periodic")
        self.assertEqual([round(c.args[3], 6) for c in td], [round(SIZE, 6)])
        end = td[0].t + 0.12
        on_y = slot_calls(d.base, 8, "spring")
        on_x = slot_calls(d.base, 7, "spring")
        self.assertTrue(on_y and on_x)
        self.assertLess(on_x[0].t, end)
        self.assertEqual(on_x[0].args[3], limits.SPRING_CAP_PCT)
        self.assertLess(on_y[0].t, end)
        self.assertAlmostEqual(on_y[0].args[3], CAP - SIZE, delta=1e-6)
        self.assertGreater(on_y[0].args[2], 0)
        self.assertLessEqual(on_y[0].args[2], limits.STIFF_SLEW_PCT_PER_S * TICK + 1e-6)
        free = end + limits.TICK_S             # S-1: the room is freed one tick after the end
        self.assertEqual([c.args[3] for c in on_y if c.t < free - 1e-9],
                         [on_y[0].args[3]])        # held until then: no spring back at 25
        after = [c for c in on_y if c.t >= free - 1e-9]
        self.assertTrue(after)
        self.assertLess(after[0].t, free + TICK)
        self.assertEqual({c.args[3] for c in after}, {limits.SPRING_CAP_PCT})
        for c in d.base.calls:
            if c.sums:
                self.assertLessEqual(c.sums["y"], CAP + 1e-9, c)

    def test_R5_G3_a_settings_change_moves_the_saturation_at_the_next_send_only(self):
        d = Driver(lambda i: [spring("y", 5.0), tl.command("boost", 1, "y", 12.0, continuous=True)])
        for _ in range(6):
            d.tick()
        for _ in range(6):
            d.tick(cfg=tl.cfg(master=50))
        for _ in range(6):
            d.tick()
        sats = [round(c.args[3], 6) for c in slot_calls(d.base, 8, "spring")]
        self.assertEqual(sorted(set(sats)), [2.5, 5.0])          # 5 (under the spring's cap), at master 50
        self.assertEqual(sats[0], 5.0)
        self.assertEqual(sats[-1], 5.0)
        r = d.tick(cfg=tl.cfg(stiffness=(True, 0)))          # a saturation of 0: not sent
        self.assertIn(8, r.stops)
        self.assertNotIn(8, d.base.live())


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

    def test_T823_a_crew_seat_opens_the_gate_as_the_pilots_does(self):
        # The user's word of Dec 14, about 4:30 PM: the force cut out in the Golem OX's tractor
        # view, where the stream reads "CREW"; "id ratgher keep it on". PILOT and CREW open the
        # `pilot` key; any other word, a word in another case, and none keep the gate shut.
        self.assertEqual(limits.SEAT_ROLES, ("PILOT", "CREW"))
        for role in ("PILOT", "CREW"):
            d = Driver()
            self.assertEqual(d.tick().state, "active")
            r = d.tick(crew_role=role)
            self.assertEqual((r.state, r.gate["pilot"]), ("active", True), role)
        for role in ("GUNNER", "PASSENGER", "crew", "Pilot", "", "CREW ", None):
            d = Driver()
            self.assertEqual(d.tick().state, "active")
            t = d.clock()
            r = d.tick(crew_role=role)
            self.assertEqual((r.state, r.why, r.stop_all, r.sent), ("ready", "not pilot", True, ()),
                             role)
            self.assertEqual(r.gate["pilot"], None if role is None else False, role)
            self.assertEqual([c.method for c in d.since(t)], ["stop_all"], role)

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
    """R9 is withdrawn (plan 13.11): with the shipped limits the knob mutes nothing."""

    def test_13_4_no_detent_no_knob_and_no_rig_state_mute_nothing(self):
        self.assertEqual(limits.MUTED_DETENTS, ())
        self.assertEqual(G.MUTED_WHYS, ())
        d = Driver()
        for knob in (17, 18, 19, 20, 21, frozenset({19}), (17, 19), (17, 18), (), None, (30,),
                     "17"):
            r = d.tick(flags=tl.ON._replace(knob=knob))
            self.assertEqual((r.state, r.why, r.muted, r.stop_all), ("active", "", False, False),
                             knob)
        self.assertEqual(d.base.made("stop_all"), [])
        self.assertTrue(d.base.made("periodic"))
        d2 = Driver()                                     # a knob never seen, from the start
        self.assertEqual(d2.tick(flags=tl.ON._replace(knob=None)).state, "active")


@mock.patch.object(limits, "MUTED_DETENTS", (19, 20, 21))
class KnobPatched(unittest.TestCase):
    """The mute's path, kept working for a tuple that is not empty (T719's rule): the cases of
    R9 as they were, with MUTED_DETENTS patched to Scan, Mining and Salvage."""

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

    def test_R9_G9_the_cases_of_the_row(self):
        d = Driver()
        self.assertEqual(self.state(d, ())[:2], ("muted", "knob not seen"))     # none at start
        self.assertEqual(self.state(d, frozenset())[:2], ("muted", "knob not seen"))
        self.assertEqual(self.state(d, (18,))[0], "active")
        for _ in range(3):
            self.assertEqual(self.state(d, ())[:3], ("active", "", 2))           # the last stays
        # Not readable: muted, and the last is forgotten (between detents does not bring it back).
        self.assertEqual(self.state(d, None)[:3], ("muted", "knob not seen", None))
        self.assertEqual(self.state(d, ())[:2], ("muted", "knob not seen"))
        self.assertEqual(self.state(d, (17,))[0], "active")
        # Two at once, both new: not seen; again, neither new and the last not among them: still.
        self.assertEqual(self.state(d, (18, 19))[:2], ("muted", "knob not seen"))
        self.assertEqual(self.state(d, (18, 19))[:2], ("muted", "knob not seen"))
        self.assertEqual(self.state(d, (19,))[:2], ("muted", "knob on 3"))
        # Two at once with one new: the new one, in a list or a set as well.
        self.assertEqual(self.state(d, [19, 17])[:3], ("active", "", 1))
        self.assertEqual(self.state(d, {17, 21})[:2], ("muted", "knob on 5"))
        # Neither new and the last among them: it stays.
        self.assertEqual(self.state(d, {17, 21})[:2], ("muted", "knob on 5"))
        # A held button outside the detents makes the state not readable.
        self.assertEqual(self.state(d, (17, 30))[0], "active")
        self.assertEqual(self.state(d, (30,))[:2], ("muted", "knob not seen"))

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

    def internal(self, d, r, t, error):
        """An internal-error tick that was active: ready, internal error, one stop_all, nothing
        sent, nothing live, one error counted, no fault."""
        self.assertEqual((r.state, r.why, r.error, r.stop_all, r.sent, r.fault),
                         ("ready", "internal error", error, True, (), False))
        self.assertIn(r.why, G.READY_WHYS)
        self.assertEqual([c.method for c in d.since(t)], ["stop_all"])
        self.assertEqual(d.base.live(), {})
        self.assertEqual((d.gov.counts["errors"], d.gov.counts["faults"]), (1, 0))

    def test_R12_G1_an_effect_raising_while_active_is_an_internal_error(self):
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
        t = d.clock()
        self.internal(d, d.tick(), t, "RuntimeError")
        self.assertEqual(d.tick().state, "active")
        self.assertEqual(d.gov.counts["errors"], 1)

    def test_R12_G1_flags_error_while_active_is_an_internal_error(self):
        for with_inputs in (False, True):
            d = Driver()
            self.assertEqual(d.tick().state, "active")
            t = d.clock()
            if with_inputs:
                r = d.tick(flags=tl.ON._replace(error=True))
            else:
                r = d.gov.tick(None, None, tl.ON._replace(error=True), None)
                d.clock.step(TICK)
            self.internal(d, r, t, None)
            self.assertEqual(d.tick().state, "active")
            self.assertEqual(d.gov.counts["errors"], 1)

    def test_R12_G1_the_governor_raising_is_an_internal_error_with_the_five_gate_keys(self):
        d = Driver()
        d.tick()
        t = d.clock()
        r = d.tick(cfg=BadSettings())
        self.internal(d, r, t, "KeyError")
        self.assertEqual(r.gate, dict.fromkeys(G.GATE_KEYS))
        self.assertEqual(set(G.GATE_KEYS), {"seated", "pilot", "spaceship", "front", "fresh"})
        self.assertEqual(d.tick().state, "active")

    def test_R12_G1_off_muted_waiting_and_fault_keep_their_word_the_count_moves(self):
        patched = mock.patch.object(limits, "MUTED_DETENTS", (19, 20, 21))
        for flags, cfg, want, mute in (
                (tl.ON, tl.cfg(enabled=False), ("off", "settings"), False),
                (tl.ON._replace(knob=20), None, ("muted", "knob on 4"), True),
                (tl.ON._replace(knob=None), None, ("muted", "knob not seen"), True),
                (tl.ON._replace(waiting="stream"), None, ("waiting", "stream"), False)):
            if mute:                                 # only with the mute patched in (R9 is gone)
                patched.start()
            for how in ("effect", "flags"):
                d = Driver(boom if how == "effect" else boost_only)
                f = flags._replace(error=True) if how == "flags" else flags
                for n in (1, 2, 3):
                    r = d.tick(flags=f, cfg=cfg)
                    self.assertEqual((r.state, r.why), want, (how, want))
                    self.assertEqual(d.gov.counts["errors"], n, (how, want))
                self.assertEqual(d.base.calls[1:], [], (how, want))       # only the open
            if mute:
                patched.stop()
        d = Driver()
        d.base.fail_on("periodic")
        for _ in range(limits.FAULT_LATCH):
            d.tick()
            d.clock.step(limits.REFRESH_S)
        for n in (1, 2):
            r = d.tick(flags=tl.ON._replace(error=True))
            self.assertEqual((r.state, r.why), ("fault", "base faults"))
            self.assertEqual(d.gov.counts["errors"], n)

    def test_R12_G1_internal_errors_never_latch(self):
        for how in ("effect", "flags"):
            d = Driver(boom if how == "effect" else boost_only)
            if how == "flags":
                self.assertEqual(d.tick().state, "active")
            f = tl.ON._replace(error=True) if how == "flags" else tl.ON
            for _ in range(20):
                r = d.tick(flags=f)
                self.assertEqual((r.state, r.why), ("ready", "internal error"), how)
            self.assertEqual((d.gov.counts["errors"], d.gov.counts["faults"]), (20, 0), how)
            self.assertEqual(d.gov._fault_run, 0)
            self.assertEqual(len(d.base.made("stop_all")), 1 if how == "flags" else 0, how)

    def test_R12_G6_a_base_error_while_active_is_waiting_base(self):
        d = Driver()
        self.assertEqual(d.tick().state, "active")
        d.base.fail_on("periodic", times=1)
        d.clock.step(limits.REFRESH_S)                     # the boost is due
        r = d.tick()
        self.assertEqual((r.state, r.why, r.fault, r.error), ("waiting", "base", True, "BaseFault"))
        self.assertEqual((d.gov.counts["faults"], d.gov.counts["errors"]), (1, 0))
        self.assertEqual(d.base.live(), {})
        for word in ("nonsense", "BASE", "stream "):
            r = d.tick(flags=tl.ON._replace(waiting=word))
            self.assertEqual((r.state, r.why), ("waiting", "base"), word)
        for word in G.WAITING_WHYS:
            self.assertEqual(d.tick(flags=tl.ON._replace(waiting=word)).why, word)
        self.assertEqual(d.tick().state, "active")


class RecordsAtTheEdges(unittest.TestCase):
    """F-0 and S-1, the lead's rulings on review EV (Dec 13, about 7:45 PM)."""

    @staticmethod
    def engines_then_boost(i):
        if i.seq == 1:
            return [tl.command("engines", 16, "y", SIZE, gap=1000, duration=400)]
        return [tl.command("boost", 1, "y", SIZE, continuous=True)] if i.seq <= 6 else []

    def test_F_0_a_stop_all_that_faults_keeps_the_records_so_the_next_tick_plans_with_them(self):
        """A send faults and the stop_all after it faults too, on the tick after a 400 ms event of
        SIZE on y started (T735's probe_fault): the base may still play the event, so the next good
        tick gives the boost bed only the 5 left, and the sum on y never passes the cap."""
        d = Driver(self.engines_then_boost)
        d.tick()
        d.base.fail_on("periodic", exc=B.BaseFault, after=0, times=1)
        d.base.fail_on("stop_all", exc=B.BaseFault, after=0, times=1)
        r = d.tick()
        self.assertTrue(r.fault and r.stop_all)
        self.assertEqual(r.playing, frozenset({"engines"}))     # kept as live
        d.tick()
        boost = slot_calls(d.base, 1, "periodic")
        self.assertTrue(boost)
        self.assertAlmostEqual(boost[0].args[3], CAP - SIZE, delta=1e-6)
        for c in d.base.calls:
            if c.sums:
                self.assertLessEqual(c.sums["y"], CAP + 1e-9, c)
        self.assertLessEqual(max(d.base.live_sum("y", t) for t in
                                 (c.t for c in d.base.calls)), CAP + 1e-9)

    def test_F_0_a_stop_all_that_works_drops_the_records(self):
        d = Driver(self.engines_then_boost)
        d.tick()
        d.base.fail_on("periodic", exc=B.BaseFault, after=0, times=1)
        r = d.tick()
        self.assertTrue(r.fault and r.stop_all)
        self.assertEqual(r.playing, frozenset())
        d.tick()
        self.assertEqual([c.args[3] for c in slot_calls(d.base, 1, "periodic")][-1:], [SIZE])

    def test_S_1_a_one_shot_holds_its_room_until_one_tick_after_its_end(self):
        """An event of SIZE for exactly two ticks (100 ms) on y beside the boost bed: on the tick
        that lands on its dated end the bed still has only the 5 left; one tick later it is
        back at SIZE."""
        def wanted(i):
            out = [tl.command("boost", 1, "y", SIZE, continuous=True)]
            if i.seq == 3:
                out.append(tl.command("gear", 2, "y", SIZE, gap=1000,
                                      duration=int(round(2 * TICK * 1000))))
            return out
        d = Driver(wanted)
        for _ in range(8):
            d.tick()
        start = slot_calls(d.base, 2, "periodic")[0].t
        end = start + 2 * TICK                                  # a tick lands on it
        boost = [(round(c.t, 6), round(c.args[3], 6)) for c in slot_calls(d.base, 1, "periodic")]
        self.assertIn((round(start, 6), round(CAP - SIZE, 6)), boost)
        self.assertEqual([b for b in boost if abs(b[0] - end) < 1e-6], [])     # still held
        self.assertNotIn(round(end, 6), [round(c.t, 6) for c in d.base.made("periodic")])
        back = [b for b in boost if b[0] > start + 1e-6]
        self.assertEqual(back[0], (round(end + TICK, 6), round(SIZE, 6)))
        for c in d.base.calls:
            if c.sums:
                self.assertLessEqual(c.sums["y"], CAP + 1e-9, c)


class Budget(unittest.TestCase):
    def test_R13_a_one_shot_at_most_once_per_its_gap(self):
        r = tl.run(fx.gear_flip())
        got = tl.effect_calls(r.base, "gear", "periodic")
        self.assertGreater(len(got), 5)
        gaps = [b.t - a.t for a, b in zip(got, got[1:])]
        self.assertGreaterEqual(min(gaps), effects.THUNK_GAP_MS / 1000.0 - 1e-9)

    def test_R13_G4_with_the_budget_spent_leaving_active_still_stops_all(self):
        for leave in (dict(flags=tl.ON._replace(front=False)), dict(cfg=tl.cfg(enabled=False)),
                      dict(age=0.31)):
            d = Driver(flood)
            for _ in range(40):
                if d.gov._budget(d.clock()) <= 0:
                    break
                d.tick()
            self.assertLessEqual(d.gov._budget(d.clock()), 0, leave)      # spent
            t = d.clock()
            r = d.tick(**leave)
            self.assertNotEqual(r.state, "active", leave)
            self.assertTrue(r.stop_all, leave)
            self.assertEqual([c.method for c in d.since(t)], ["stop_all"], leave)
            self.assertEqual(d.base.live(), {}, leave)
            for _ in range(3):
                self.assertFalse(d.tick(**leave).stop_all, leave)
            per_tick = {}
            for c in d.base.calls:
                if c.method == "stop_all":
                    per_tick[round(c.t, 6)] = per_tick.get(round(c.t, 6), 0) + 1
            self.assertEqual(list(per_tick.values()), [1], leave)

    def test_R13_at_most_the_budget_in_any_second(self):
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
        """The settings switch off for 0.5 s mid-turn (the knob mutes nothing since Dec 13): one
        stop_all, nothing live, and the springs start again from a coefficient of 0."""
        snaps = list(fx.turn(1.0, 9.0))
        clock = tl.Clock(snaps[0][0])
        fake = B.FakeBase(clock)
        fake.open()
        gov = G.Governor(fake, clock)
        reader = tl.model.Model()
        i, newest, k = 0, None, 0
        while True:
            now = round(k * TICK, 9)
            if now > snaps[-1][0] + 1.0:
                break
            clock.set(now)
            while i < len(snaps) and snaps[i][0] <= now + 1e-9:
                newest = snaps[i]
                i += 1
            off = 3.0 <= now < 3.5
            gov.tick(reader.read(newest[1], newest[0]), now - newest[0], tl.ON,
                     tl.cfg(enabled=not off))
            k += 1
        springs = tl.effect_calls(fake, "stiffness", "spring")
        stop = [c for c in fake.calls if c.method == "stop_all" and 3.0 <= c.t < 3.5]
        self.assertEqual(len(stop), 1)
        self.assertEqual(fake.live(stop[0].t), {})
        self.assertEqual([c for c in springs if 3.0 <= c.t < 3.5], [])
        self.check([c for c in springs if c.t < 3.0], springs[0].t)
        again = [c for c in springs if c.t >= 3.5]
        self.assertTrue(again)
        self.check(again, again[0].t)

    def build_up(self):
        d = Driver(lambda i: [spring("y")])
        for _ in range(20):
            d.tick()
        built = slot_calls(d.base, 8, "spring")
        self.assertGreater(built[-1].args[2], 20.0)
        return d

    def test_R18_a_jump_of_the_clock_steps_at_most_one_refresh_from_zero(self):
        d = self.build_up()
        d.clock.step(3.0)                                  # a 3 s stall: the record ended
        t = d.clock()
        self.assertEqual(d.tick().state, "active")
        got = [c for c in slot_calls(d.base, 8, "spring") if c.t >= t]
        self.assertEqual(len(got), 1)
        self.assertGreater(got[0].args[2], 0)
        self.assertLessEqual(got[0].args[2],
                             limits.STIFF_SLEW_PCT_PER_S * limits.REFRESH_S + 1e-6)

    def test_R18_a_spring_lapsed_by_the_budget_starts_again_from_zero(self):
        d = self.build_up()
        n = len(d.base.calls)
        with mock.patch.object(limits, "MAX_CMDS_PER_S", 0):
            for _ in range(14):                            # 0.7 s: every refresh skipped
                d.tick()
        self.assertEqual(d.base.calls[n:], [])
        self.assertGreater(d.gov.counts["lapsed"], 0)
        self.assertNotIn(8, d.base.live())
        t = d.clock()
        d.tick()
        got = [c for c in slot_calls(d.base, 8, "spring") if c.t >= t]
        self.assertEqual(len(got), 1)
        self.assertGreater(got[0].args[2], 0)
        self.assertLessEqual(got[0].args[2], limits.STIFF_SLEW_PCT_PER_S * TICK + 1e-6)


class RigWantedEveryTick(unittest.TestCase):
    """13.19.11 V2, R91: the governor calls `rig_wanted` on every tick, Inputs or none, so a belief
    is cleared when the stream is lost (rule 1, "No Inputs: off") and a hold is forgotten across
    the span (rule 4), not when the stream comes back."""

    @staticmethod
    def mine(**rig):
        return tl.ON._replace(knob=20, rig=fx.rig(**rig))

    def lost(self, d, ticks, flags):
        out = []
        for _ in range(ticks):
            out.append(d.gov.tick(None, None, flags, None))
            d.clock.step(TICK)
        return out

    def test_R91_a_latched_belief_ends_at_the_first_tick_with_no_inputs(self):
        d = Driver()
        self.assertEqual(d.tick(flags=self.mine(pressed=(1,))).state, "active")     # a tap
        d.tick(flags=self.mine())
        tools = d.gov.effects_state.tools
        self.assertEqual((tools["beliefs"]["laser"], tools["why"]["laser"]), (True, "press"))
        for k, r in enumerate(self.lost(d, 5, self.mine())):
            self.assertEqual((r.error, r.sent), (None, ()), k)
            self.assertEqual((tools["beliefs"]["laser"], tools["why"]["laser"]), (False, "mode"))
        self.assertEqual(d.gov.counts["errors"], 0)

    def test_R91_a_hold_from_before_the_span_is_not_released_by_its_length_across_it(self):
        d = Driver()
        d.tick(flags=self.mine(held={1}, pressed=(1,)))                 # pressed and held
        tools = d.gov.effects_state.tools
        self.assertTrue(tools["beliefs"]["laser"])
        self.assertIn("laser", d.gov.effects_state.tool_hold)
        self.lost(d, 10, self.mine(held={1}))                           # 0.5 s with no Inputs
        self.assertEqual(d.gov.effects_state.tool_hold, {})
        d.tick(flags=self.mine(held={1}))
        d.tick(flags=self.mine())                                       # the release, 0.6 s on
        self.assertEqual((tools["beliefs"]["laser"], tools["why"]["laser"]), (False, "mode"))

    def test_R91_the_fire_mode_is_kept_across_a_span_with_no_inputs(self):
        d = Driver()
        d.tick()
        self.assertEqual(d.gov.effects_state.fire_mode, "guns")
        for r in self.lost(d, 5, tl.ON._replace(rig=fx.rig())):
            self.assertIsNone(r.error)
            self.assertEqual(d.gov.effects_state.fire_mode, "guns")
        d.tick()
        self.assertEqual(d.gov.effects_state.fire_mode, "guns")


class ContinuousRecords(unittest.TestCase):
    """T837 (T834's ruling, section 4): `Result.continuous`, the names with a live continuous
    record after the tick, which the service's effect log ends by. `playing` is unchanged."""

    @staticmethod
    def bed_then(after):
        """A quantum bed on slot 15 for snapshots 1 to 3, then `after` (a list) from 4 on."""
        def wanted(i):
            if i.seq <= 3:
                return [tl.command("quantum", 15, "x", 10.0, continuous=True)]
            return list(after) if i.seq == 4 else []
        return wanted

    def test_T837_a_continuous_name_while_its_record_lives_and_not_after_its_stop(self):
        d = Driver(self.bed_then([]))
        rs = [d.tick() for _ in range(5)]
        for r in rs[:3]:
            self.assertEqual((r.continuous, r.playing), (frozenset({"quantum"}),) * 2)
        self.assertEqual(rs[3].stops, (15,))
        self.assertEqual((rs[3].continuous, rs[3].playing), (frozenset(), frozenset()))
        self.assertIsInstance(rs[0].continuous, frozenset)

    def test_T837_never_a_one_shots_name_while_playing_has_it(self):
        d = Driver(lambda i: [tl.command("gear", 2, "y", 10.0, gap=1000, duration=400)]
                   if i.seq == 1 else [])
        seen = 0
        for _ in range(12):
            r = d.tick()
            self.assertEqual(r.continuous, frozenset())
            seen += "gear" in r.playing
        self.assertGreaterEqual(seen, 7)                     # 400 ms of ticks of 50 ms

    def test_T837_a_slot_from_a_continuous_send_to_a_one_shot_of_its_name_loses_it_that_tick(self):
        thump = tl.command("quantum", 15, "x", 10.0, gap=1000, duration=200)
        for after in ([thump], [tl.command("quantum", 15, "x", 10.0, continuous=True), thump]):
            with self.subTest(still_asked=len(after) == 2):
                d = Driver(self.bed_then(after))
                rs = [d.tick() for _ in range(4)]
                self.assertEqual(rs[2].continuous, frozenset({"quantum"}))
                self.assertEqual([s.continuous for s in rs[3].sent], [False])
                self.assertEqual(rs[3].playing, frozenset({"quantum"}))     # the thump's record
                self.assertEqual(rs[3].continuous, frozenset())

    def test_T837_empty_after_stop_all_kept_when_stop_all_faults(self):
        d = Driver(lambda i: [tl.command("boost", 1, "y", 10.0, continuous=True)])
        self.assertEqual(d.tick().continuous, frozenset({"boost"}))
        r = d.tick(age=10.0)                                 # not fresh: leaving active
        self.assertTrue(r.stop_all)
        self.assertEqual((r.continuous, r.playing), (frozenset(), frozenset()))
        d = Driver(lambda i: [tl.command("boost", 1, "y", 10.0, continuous=True)])
        d.tick()
        d.base.fail_on("stop_all", exc=B.BaseFault, after=0, times=1)
        r = d.tick(age=10.0)
        self.assertTrue(r.stop_all and r.fault)
        self.assertEqual(r.continuous, frozenset({"boost"}))     # F-0: the records are kept

    def test_T837_a_result_made_without_it_has_an_empty_frozenset(self):
        r = G.Result(*(None,) * (len(G.Result._fields) - 1))
        self.assertEqual(G.Result._fields[-2:], ("playing", "continuous"))
        self.assertEqual(r.continuous, frozenset())
        self.assertIsInstance(r.continuous, frozenset)


if __name__ == "__main__":
    unittest.main()
