"""Section 13.16 through the real governor on a FakeBase (stage E7b): RW10, a slot that changes
its effect (the tunnel's bed on thrust's slot 9, the ground-rush alarm on gunfire's slot 12) or,
for the cue slot 24, its axis; and the lead's not-a-fault refusal (a `Refused` whose exception
carries `not_a_fault = True`, moza.SpringUnconfirmed while SPRING_CONFIRMED does not hold, is a skipped
command and never latches the service). Invented values only."""
import unittest
from unittest import mock

import scffb_testlib as tl
import fixtures as fx
from scffb import base, effects, limits

# The plan's one size (13.4), restated here so that a changed effects.SIZE_PCT fails a test:
# 10 since task T1046 (the user's "soft cap to 10%", Dec 19); 30 from task T828 (their "30% across the
# board", Dec 14); two thirds of 70 from task T823 (their "Scale all by 2/3"), 70 before.
SIZE = 10.0

DT, TICK = fx.DT, limits.TICK_S


def periodic(run, slot):
    """(t, period_ms, magnitude) of every periodic sent on `slot`."""
    return [(c.t, c.args[4], c.args[3]) for c in fx.slot_sends(run, slot)]


def stops(run, slot):
    return [c.t for c in run.base.calls if c.method == "stop" and c.outcome == "ok"
            and c.args[0] == slot]


class TunnelOnThrustsSlot(unittest.TestCase):
    """RW10: thrust live, a tunnel opens: slot 9 stopped, the bed 0.5 s later, thrust back within
    one tick of the close; the bed with thrust off in settings."""

    @staticmethod
    def flight(start_k, length_k, after_g=30.0):
        """NAV at 166.2 m/s, G 9 (thrust at its full load); the jump point at snapshot `start_k`
        (203.94 G), the speed fixed for `length_k` snapshots at G 20, then moving at `after_g`."""
        def at(t):
            k = int(round(t / DT))
            if k < start_k:
                return {"master": "NAV", "speed_mps": 166.2, "g_force": 9.0}
            if k == start_k:
                return {"master": "NAV", "speed_mps": 166.2, "g_force": 203.94}
            if k < start_k + length_k:
                return {"master": "NAV", "speed_mps": 166.2, "g_force": 20.0}
            return {"master": "NAV", "speed_mps": 170.0, "g_force": after_g}
        return fx.inputs((start_k + length_k + 20) * DT, at)

    def test_RW10_thrust_stopped_then_the_bed_then_thrust_back_within_a_tick(self):
        for shift in range(4):                      # four alignments of the close with a refresh
            start_k, length_k = 30, 330 + shift
            r = fx.drive(self.flight(start_k, length_k))
            t_open = round(start_k * DT, 6)
            t_close = round((start_k + length_k + 2) * DT, 6)    # the third moved snapshot
            sends = periodic(r, 9)
            self.assertTrue([s for s in sends if s[0] < t_open and s[1] == 28], shift)
            self.assertTrue([t for t in stops(r, 9) if t_open <= t < t_open + TICK + 1e-9], shift)
            inside = [s for s in sends if t_open <= s[0] < t_close]
            self.assertEqual({s[1] for s in inside}, {65}, shift)        # no thrust inside
            self.assertTrue(t_open + 0.5 - 1e-9 <= inside[0][0] <= t_open + 0.5 + DT + TICK,
                            (shift, inside[0]))
            after = [s for s in sends if s[0] >= t_close - 1e-9]
            self.assertEqual(after[0][1], 28, shift)
            self.assertLessEqual(after[0][0] - t_close, TICK + 1e-9, (shift, after[0]))
            self.assertEqual([s for s in after if s[1] == 65], [], shift)
            # Logged under its own name, and nothing of the other effect left behind.
            names = {s.effect for _t, res, _i in r.results for s in res.sent if s.slot == 9}
            self.assertEqual(names, {"thrust", "tunnel"}, shift)
            playing = [res.playing for t, res, _i in r.results if t_open + 1.0 < t < t_close]
            self.assertTrue(all("thrust" not in p for p in playing), shift)
            self.assertTrue(any("tunnel" in p for p in playing), shift)

    def test_RW10_thrust_off_in_settings_and_the_tunnel_on_the_bed_plays(self):
        r = fx.drive(self.flight(30, 100), cfg=tl.cfg(thrust=(False, 100)))
        sends = periodic(r, 9)
        self.assertTrue(sends)
        self.assertEqual({s[1] for s in sends}, {65})
        r = fx.drive(self.flight(30, 100), cfg=tl.cfg(tunnel=(False, 100)))
        self.assertEqual({s[1] for s in periodic(r, 9)}, {28})


class AlarmOnGunfiresSlot(unittest.TestCase):
    """RW10: gunfire live, the alarm on: slot 12 carries 35 ms on the next tick, and gunfire's
    period the tick after it clears."""

    @staticmethod
    def flight(on_k, off_k):
        def at(t):
            k = int(round(t / DT))
            if on_k <= k < off_k:
                return {"radar_altitude_m": 21.0, "vertical_speed_mps": -20.0}
            return {"radar_altitude_m": 500.0, "vertical_speed_mps": 0.0 if k < on_k else -1.0}
        return fx.inputs((off_k + 20) * DT, at)

    def test_RW10_the_alarm_takes_slot_12_at_once_and_gives_it_back_at_once(self):
        for shift in range(4):
            on_k, off_k = 30 + shift, 60
            r = fx.drive(self.flight(on_k, off_k), rig_at=lambda now: fx.rig(held={1}))
            t_on = round(on_k * DT, 6)
            sends = periodic(r, 12)
            self.assertTrue([s for s in sends if s[0] < t_on and s[1] == 100], shift)
            first = [s for s in sends if s[0] >= t_on - 1e-9][0]
            self.assertEqual(first[1], 35, shift)
            self.assertLessEqual(first[0] - t_on, TICK + 1e-9, (shift, first))
            # Off: the clear starts at off_k and holds 0.3 s; gunfire back on that tick.
            t_clear = min(round(k * DT, 6) for k in range(off_k, off_k + 20)
                          if k * DT - off_k * DT >= 0.3 - 1e-9)
            back = [s for s in sends if s[0] >= t_clear - 1e-9][0]
            self.assertEqual(back[1], 100, shift)
            self.assertLessEqual(back[0] - t_clear, TICK + 1e-9, (shift, back))
            during = [s for s in sends if t_on + TICK < s[0] < t_clear - 1e-9]
            self.assertEqual({s[1] for s in during}, {35}, shift)
            names = {s.effect for _t, res, _i in r.results for s in res.sent if s.slot == 12}
            self.assertEqual(names, {"gunfire", "ground_rush"}, shift)


class CueSlotMovesAxis(unittest.TestCase):
    def test_RW10_a_cue_on_x_then_one_on_y_each_in_its_own_axis_sum(self):
        def at(t):
            return {"warn_prox": "MINOR_ON" if t >= 1.5 else "NOMINAL",
                    "lights_on": t >= 1.5 + 0.2}
        r = fx.drive(fx.inputs(3.0, at))
        cue = [c for c in r.base.calls if c.method == "periodic" and c.outcome == "ok"
               and c.args[0] == 24]
        self.assertEqual([c.args[2] for c in cue], ["x", "y"])
        self.assertAlmostEqual(cue[1].t - cue[0].t, 0.2, delta=DT + TICK)
        self.assertEqual(cue[0].sums, {"x": SIZE, "y": 0.0})
        self.assertEqual(cue[1].sums, {"x": 0.0, "y": SIZE})
        whys = [s.why for _t, res, _i in r.results for s in res.sent if s.slot == 24]
        self.assertEqual(whys, ["proximity", "lights"])


class Unconfirmed(base.Refused):
    """As moza.SpringUnconfirmed (T732): refused before any DLL call, not a fault."""
    not_a_fault = True


class NotAFault(unittest.TestCase):
    """The lead's ruling: a refusal with `not_a_fault = True` is a skipped command, not a fault;
    every other Refused stays one."""

    @staticmethod
    def flight():
        return fx.inputs(3.0, lambda t: {"g_force": 9.0})     # thrust and stiffness wanted

    def test_not_a_fault_skips_the_spring_never_latches_and_shows_once(self):
        # at a cap of 12, where a reserved spring would cost thrust room: at the shipped 20 a size of
        # 10 fits beside it (14.4 left), so nothing would show
        lower = mock.patch.object(limits, "HARD_CAP_PCT", 12.0)
        lower.start()
        self.addCleanup(lower.stop)
        with mock.patch.object(base.FakeBase, "spring", side_effect=Unconfirmed("spring")):
            r = fx.drive(self.flight())
        states = {(res.state, res.why) for _t, res, _i in r.results}
        self.assertEqual(states, {("active", ""), ("ready", "no fresh data")})  # the drive's tail
        self.assertEqual(r.governor.counts["faults"], 0)
        self.assertEqual(r.governor.counts["not_a_fault"], 2)          # slots 7 and 8, once each
        active = [res for _t, res, _i in r.results if res.state == "active"]
        self.assertGreater(len(active), limits.FAULT_LATCH * 3)
        self.assertFalse(any(res.fault or res.stop_all for res in active))
        shown = [res for _t, res, _i in r.results if res.error is not None]
        self.assertEqual([(res.error, res.skipped) for res in shown], [("Unconfirmed", 1)])
        last_active = max(t for t, res, _i in r.results if res.state == "active")
        self.assertEqual([c for c in r.base.calls if c.method == "stop_all"
                          and c.t <= last_active], [])       # only the tail's way out of active
        # Thrust plays on, with the spring's room free: more than the 6.4 a reserved spring leaves
        # (the cap less the spring's cap: 12 less 5.56).
        thrust = periodic(r, 9)
        self.assertTrue(thrust)
        self.assertGreater(thrust[-1][2], limits.HARD_CAP_PCT - limits.SPRING_CAP_PCT + 1.0)

    def test_every_other_refused_stays_a_fault_and_latches(self):
        with mock.patch.object(base.FakeBase, "spring", side_effect=base.Refused("spring")):
            r = fx.drive(self.flight())
        self.assertEqual(r.results[-1][1].state, "fault")
        self.assertGreaterEqual(r.governor.counts["faults"], limits.FAULT_LATCH)
        self.assertEqual(r.governor.counts.get("not_a_fault", 0), 0)

    def test_the_attribute_must_be_true(self):
        class Maybe(base.Refused):
            not_a_fault = "yes"
        with mock.patch.object(base.FakeBase, "spring", side_effect=Maybe("spring")):
            r = fx.drive(self.flight())
        self.assertEqual(r.results[-1][1].state, "fault")

    def test_moza_spring_unconfirmed_carries_it(self):
        from scffb import moza
        cls = getattr(moza, "SpringUnconfirmed", None)
        if cls is None:
            self.skipTest("moza.SpringUnconfirmed comes with stage E3 (T732)")
        self.assertTrue(issubclass(cls, base.Refused))
        self.assertIs(getattr(cls, "not_a_fault", None), True)


class RealSpringGate(unittest.TestCase):
    """R122 (plan 13.22.10, stage G-B): `stiffness` through the governor, with moza's real spring
    gate (`MozaBase._spring_gate`, module constants only) in front of the FakeBase's spring: skipped,
    not a fault, while SPRING_CONFIRMED does not hold; sent on both axes once it holds, as it ships
    since the passed `grip` record of Dec 14."""

    @staticmethod
    def drive_gated():
        from scffb import moza
        real = base.FakeBase.spring

        def gated(fake, *args, **kw):
            moza.MozaBase._spring_gate(fake)
            return real(fake, *args, **kw)
        with mock.patch.object(base.FakeBase, "spring", gated):
            return fx.drive(NotAFault.flight())

    def springs(self, r):
        return [c for c in r.base.calls if c.method == "spring" and c.outcome == "ok"]

    def test_closed_gate_skips_stiffness_not_a_fault(self):
        from scffb import moza
        record = dict(moza.SPRING_CONFIRMED)
        for closed in (None, dict(record, ceiling=moza.SATURATION_CEILING - 1),
                       dict(record, unit=10000), {"stamp": "s", "unit": record["unit"]}):
            with mock.patch.object(moza, "SPRING_CONFIRMED", closed):
                r = self.drive_gated()
            self.assertEqual(self.springs(r), [], closed)
            self.assertEqual(r.governor.counts["faults"], 0, closed)
            self.assertEqual(r.governor.counts["not_a_fault"], 2, closed)    # slots 7 and 8
            shown = [res for _t, res, _i in r.results if res.error is not None]
            self.assertEqual([(res.error, res.skipped) for res in shown],
                             [("SpringUnconfirmed", 1)], closed)
            self.assertNotIn("fault", {res.state for _t, res, _i in r.results}, closed)

    def test_open_gate_as_shipped_sends_stiffness(self):
        from scffb import moza
        self.assertIsNotNone(moza.SPRING_CONFIRMED)
        r = self.drive_gated()
        sent = self.springs(r)
        self.assertEqual({c.args[0] for c in sent}, {7, 8})           # both axes' slots
        self.assertEqual({c.args[1] for c in sent}, {"x", "y"})
        self.assertEqual(r.governor.counts.get("not_a_fault", 0), 0)
        self.assertEqual(r.governor.counts["faults"], 0)
        self.assertTrue(all(0 < c.args[3] <= limits.SPRING_CAP_PCT for c in sent))
        self.assertTrue(all(moza.raw("saturation", c.args[3]) <= moza.SATURATION_CEILING
                            for c in sent))


if __name__ == "__main__":
    unittest.main()
