"""bench.py (plan T693 stage M2: R1, R3, R4, R19, R43 to R46, section 4.5 U4 and U6, section 4.6
part 3, section 4.7 and section 4.8: R47, R48) on FakeBenchBase and a simulated stick. No test loads
the real DLL, opens a device or reads real HID (the fence of scffb_testlib). The tests named Hn and
Pn are the breaks of brief M2's "What 4.6 adds" H and "What 4.7 adds" P: each fails when its rule is
broken. The tests numbered 1 to 10 (test_1_..., in ReturnRule, PushesUnderTheStop and ScaleStops)
are those of "What 4.8 adds" Y."""
import argparse
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import scffb_testlib as tl
from scffb import base, bench, limits, moza

EFFECTS = ("periodic", "constant", "spring", "damper")
SIZE = {"periodic": 3, "constant": 2, "spring": 3, "damper": 3}      # the magnitude's place
PASSED = {"passed": True, "info": dict(base.DEFAULT_INFO), "full_scale": 32767,
          "raw_ceiling": moza.RAW_CEILING, "rest": {"torque_mean": {"x": 0.0, "y": 0.0}},
          "values": []}


class StubChild:
    """The kill step's child, in process: the trace says its square is live until it is killed,
    and then for `after_s` more (the last refresh's life)."""

    def __init__(self, trace, clock, after_s):
        self.trace, self.clock, self.after_s, self.killed = trace, clock, after_s, False
        trace.write_text("%.6f\n" % (clock() + 1000.0), encoding="utf-8")

    def kill(self):
        if not self.killed:
            self.killed = True
            with open(str(self.trace), "a", encoding="utf-8") as f:
                f.write("%.6f\n" % (self.clock() + self.after_s))

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return 0 if self.killed else None


def raw_magnitudes(calls):
    """The raw magnitude of every periodic and constant sent, in order."""
    return [moza.raw("magnitude", abs(c.args[SIZE[c.method]])) for c in calls
            if c.method in ("periodic", "constant") and c.outcome == "ok"]


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scffb-bench-"))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.said = []

    def bench(self, info_change=None, rest_level=None, torque_factor=1.0):
        """An in-process fake bench on the simulated clock; `self.bases` keeps every base made."""
        clock = bench.SimClock()
        self.bases = []
        stick = bench.SimStick(clock)

        def make():
            b = bench.FakeBenchBase(clock)
            b.torque_factor = torque_factor
            if rest_level is not None:
                b.rest_level = dict(rest_level)
            if info_change is not None and self.bases:
                b._info.update(info_change)
            self.bases.append(b)
            stick.fake = b
            return b
        self.stick = stick
        return bench.Bench(make, stick, clock, clock.sleep, self.tmp / "bench-t.json", fake=True,
                           say=self.said.append, realtime=False)

    def result(self):
        return json.loads((self.tmp / "bench-t.json").read_text(encoding="utf-8"))

    def calls(self):
        return [c for fb in getattr(self, "bases", []) for c in fb.calls]

    def record(self, name, scale, fake=True):
        (self.tmp / name).write_text(json.dumps({"fake": fake, "steps": {"scale": scale}}),
                                     encoding="utf-8")


class Fence(unittest.TestCase):
    def test_R4_benchbase_constant_and_damper_only_in_bench_and_moza(self):
        found = []
        for path in sorted(tl.PACKAGE.glob("*.py")):
            if path.name in ("bench.py", "moza.py"):
                continue
            text = path.read_text(encoding="utf-8")
            found += ["%s: %s" % (path.name, w) for w in ("BenchBase", "constant(", "damper(")
                      if w in text]
        self.assertEqual(found, [])

    def test_R4_check_can_fail(self):
        text = (tl.PACKAGE / "bench.py").read_text(encoding="utf-8")
        for word in ("BenchBase", "constant(", "damper("):
            self.assertIn(word, text)


class Refused(Tmp):
    def test_real_bench_refused_while_a_scale_is_none_loading_nothing(self):
        args = argparse.Namespace(child=None, fake=False, step=None, out=str(self.tmp / "b.json"),
                                  lock=None, trace=None, expect=None)
        with mock.patch.dict(moza.FULL_SCALE, {"magnitude": None, "coefficient": None,
                                               "saturation": None}), \
                mock.patch.object(moza, "PERIOD_RAW_PER_MS", None), \
                mock.patch.object(moza, "load", side_effect=AssertionError("loaded")), \
                mock.patch.object(bench, "HidStick", side_effect=AssertionError("HID")), \
                mock.patch("builtins.print") as said:
            code = bench.cmd_bench(args)
        self.assertEqual(code, bench.EXIT_SCALE)
        text = said.call_args[0][0]
        for name in ("moza.FULL_SCALE['magnitude']", "moza.FULL_SCALE['coefficient']",
                     "moza.FULL_SCALE['saturation']", "moza.PERIOD_RAW_PER_MS"):
            self.assertIn(name, text)
        self.assertFalse((self.tmp / "b.json").exists())

    def test_scales_missing_is_empty_as_shipped(self):
        self.assertEqual(bench.scales_missing(), [])


class ScaleLadder(unittest.TestCase):
    """R43 (plan section 4.5 U4): the staircase itself."""

    def test_steps_of_at_most_1_55_from_4_percent_of_the_cap_to_the_cap(self):
        shares = bench.SCALE_SHARES
        self.assertEqual((shares[0], shares[-1]), (0.04, 1.0))
        self.assertTrue(all(b / a <= 1.55 for a, b in zip(shares, shares[1:])))
        pct = [bench.at(s) for s in shares]
        self.assertEqual(moza.raw("magnitude", pct[0]), 328)            # at the cap 25
        self.assertEqual(moza.raw("magnitude", pct[-1]), moza.RAW_CEILING)
        self.assertTrue(all(moza.raw("magnitude", p) <= moza.RAW_CEILING for p in pct))
        self.assertEqual(bench.STEPS[0], "scale")
        self.assertAlmostEqual(bench.scale_stop_torque(), 0.4096)
        self.assertAlmostEqual(bench.life_floor(), 0.25 * 0.8192 / 3)


class Gate(Tmp):
    """R43: no step but scale sends anything until scale has passed on the base as it is set."""

    def assert_nothing_sent(self):
        self.assertEqual([c for c in self.calls() if c.method in EFFECTS + ("stop_all",)], [])

    def test_a_step_alone_with_no_scale_on_record_is_refused(self):
        for step in bench.STEPS[1:]:
            b = self.bench()
            self.assertEqual(b.run((step,)), bench.EXIT_GATE, step)
            self.assert_nothing_sent()
            self.assertIn("refused", self.result()["stopped"])

    def test_a_failed_scale_or_another_info_is_refused(self):
        self.record("bench-old.json", dict(PASSED, passed=False))
        b = self.bench()
        self.assertEqual(b.run(("push",)), bench.EXIT_GATE)
        self.assert_nothing_sent()
        self.record("bench-new.json", dict(PASSED, info=dict(base.DEFAULT_INFO, spring=50)))
        b = self.bench()
        self.assertEqual(b.run(("push",)), bench.EXIT_GATE)
        self.assert_nothing_sent()
        self.assertIn("settings differ", self.result()["stopped"])

    def test_a_real_result_does_not_open_a_fake_run_and_the_newest_counts(self):
        self.record("bench-real.json", PASSED, fake=False)
        b = self.bench()
        self.assertEqual(b.run(("push",)), bench.EXIT_GATE)
        self.record("bench-fake.json", PASSED)
        b = self.bench()
        self.assertEqual(b.run(("push",)), bench.EXIT_OK, self.said)
        self.assertEqual(self.result()["gate"], "bench-fake.json")

    def test_P13_a_scale_passed_at_another_ceiling_opens_nothing(self):
        for i, change in enumerate(({"raw_ceiling": 2500}, {"full_scale": 10000},
                                    {"raw_ceiling": None}, {"full_scale": None})):
            rec = {k: v for k, v in dict(PASSED, **change).items() if v is not None}
            self.record("bench-c%d.json" % i, rec)
            b = self.bench()
            self.assertEqual(b.run(("smoke",)), bench.EXIT_GATE, change)
            self.assert_nothing_sent()
            self.assertIn("scale has not passed at this ceiling", self.result()["stopped"])
            said = io.StringIO()
            self.assertEqual(bench.run_child("square", True, self.tmp / "c.lock", self.tmp / "c.trace",
                                             self.tmp / ("bench-c%d.json" % i), said),
                             bench.EXIT_GATE)
            self.assertEqual(said.getvalue(), "refused\n")

    def test_a_child_that_would_send_force_checks_the_gate_itself(self):
        lock, trace = self.tmp / "c.lock", self.tmp / "c.trace"
        self.record("bench-x.json", dict(PASSED, info=dict(base.DEFAULT_INFO, spring=50)))
        for expect in (None, self.tmp / "none.json", self.tmp / "bench-x.json"):
            said = io.StringIO()
            self.assertEqual(bench.run_child("square", True, lock, trace, expect, said),
                             bench.EXIT_GATE, expect)
            self.assertEqual(said.getvalue(), "refused\n")
        self.assertFalse(trace.exists())                 # no periodic was sent
        self.assertFalse(lock.exists())                  # and the base was released


class ScaleStops(Tmp):
    """R43: the scale step's stop rules."""

    def run_scale(self, response=None, torque=None, torque_factor=1.0):
        b = self.bench(torque_factor=torque_factor)
        if response is not None:
            self.stick.response = response
        if torque is not None:
            real = bench.FakeBenchBase.torque
            patch = mock.patch.object(bench.FakeBenchBase, "torque",
                                      lambda fb: torque(fb, real(fb)))
            patch.start()
            self.addCleanup(patch.stop)
        return b.run(bench.STEPS)

    def sent(self):
        return [c for c in self.calls() if c.method in EFFECTS and c.outcome == "ok"]

    def assert_none_after_stop_all(self):
        calls = self.calls()
        first = next(i for i, c in enumerate(calls) if c.method == "stop_all")
        self.assertEqual([c for c in calls[first:] if c.method in EFFECTS], [])

    def test_a_stick_past_10_percent_stops_at_once(self):
        code = self.run_scale(response=lambda p: 0.005 if p <= 5 else 0.12)
        self.assertEqual(code, bench.EXIT_FAIL)
        r = self.result()
        self.assertEqual(list(r["steps"]), ["scale"])
        self.assertIn("10 % of travel", r["steps"]["scale"]["failed_rule"])
        self.assertEqual(max(abs(c.args[SIZE[c.method]]) for c in self.sent()), 7.5)
        self.assert_none_after_stop_all()

    def test_8_a_square_that_would_pass_the_line_stops_the_next_value(self):
        # plan 4.8 X4: the "next value" rule reads the last square's largest excursion; a square of
        # 11 % moves the stick 4.4 % here, and 4.4 x 1.5 x 1.7 passes 10 %
        b = self.bench()
        self.stick.follow = lambda p: 5.0 if p == bench.SQUARE_PERIOD_MS else (1.0 if p >= 50 else 0.0)
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        rule = self.result()["steps"]["scale"]["failed_rule"]
        self.assertTrue(rule.startswith("next value: the last square's largest excursion 4.4"), rule)
        self.assertIn("times 1.50 times 1.7 would pass 10 %, y at 0.66 of the cap", rule)
        self.assertTrue(rule.endswith("(raw 5407) not sent"), rule)
        mags = raw_magnitudes(self.calls())
        self.assertNotIn(5407, mags)
        self.assertEqual(max(mags), 3604)

    def test_a_torque_reading_past_the_line_stops_at_once(self):
        def strong(fb, reading):
            big = any(e.magnitude >= 7.5 for e in fb.live().values())
            return (reading[0], 0.6) if big else reading
        self.assertEqual(self.run_scale(torque=strong), bench.EXIT_FAIL)
        self.assertIn("torque reading", self.result()["steps"]["scale"]["failed_rule"])
        self.assertEqual(max(abs(c.args[SIZE[c.method]]) for c in self.sent()), 7.5)
        self.assert_none_after_stop_all()

    def test_a_stick_that_is_never_still_fails_before_any_push(self):
        b = self.bench()
        real = self.stick.poll
        self.stick.poll = lambda: (lambda s: (s[0], s[1], s[2] + (0.003 if int(s[0] * 100) % 2
                                                                 else 0.0)))(real())
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        self.assertIn("not still", self.result()["steps"]["scale"]["failed_rule"])
        self.assertEqual(self.sent(), [])

    def test_H5_the_slow_square_proves_the_period(self):
        for change, words in (({"period_map": lambda p: 10 if p == bench.SLOW_PERIOD_MS else p},
                               "period: 10.0 ms on y, 100 asked"),
                              ({"period_map": lambda p: 1000 if p == bench.SLOW_PERIOD_MS else p},
                               "period: "),
                              ({"period_map": lambda p: 400 if p == bench.SLOW_PERIOD_MS else p},
                               "period: none measured on y, 100 asked"),
                              ({"follow": lambda p: 0.0 if p == bench.SLOW_PERIOD_MS else 1.0},
                               "period: the slow square does not move y")):
            b = self.bench()
            for name, value in change.items():
                setattr(self.stick, name, value)
            self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL, words)
            rule = self.result()["steps"]["scale"]["failed_rule"]
            self.assertTrue(rule == words or words == "period: " and rule.startswith(words), rule)
        b = self.bench()
        self.assertEqual(b.run(("scale",)), bench.EXIT_OK)
        s = self.result()["steps"]["scale"]
        self.assertEqual(s["period_ms"], {"y": 100.0, "x": 100.0})
        slow = [c for c in self.calls() if c.method == "periodic" and c.args[4] == 100]
        # plan 4.8 X5: at the lowest share whose push swung the stick 1 % (0.2: 1 % x 1.15 here)
        self.assertEqual([(c.args[2], c.args[3], c.args[5]) for c in slow],
                         [("y", bench.at(0.2), 500), ("x", bench.at(0.2), 500)])
        self.assertEqual({a: s["slow"][a]["share"] for a in ("y", "x")}, {"y": 0.2, "x": 0.2})

    def test_P12_more_torque_per_raw_unit_than_the_scale_fails(self):
        self.assertEqual(self.run_scale(torque_factor=1.4), bench.EXIT_FAIL)
        s = self.result()["steps"]["scale"]
        self.assertRegex(s["failed_rule"], r"^scale: E 23\d{3} on y, under 26000: more torque per "
                                           r"raw unit than the scale says$")
        self.assertEqual(self.run_scale(torque_factor=0.6), bench.EXIT_OK)
        s = self.result()["steps"]["scale"]
        self.assertEqual(s["found"], "weaker")
        self.assertTrue(all(54000 < v < 55200 for v in s["E"].values()), s["E"])

    def test_a_push_on_the_wrong_axis_fails_the_axis_check(self):
        b = self.bench()
        real = self.stick.poll

        def swapped():
            t, x, y = real()
            return t, y, x                       # every push lands on the other axis
        self.stick.poll = swapped
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        self.assertTrue(self.result()["steps"]["scale"]["failed_rule"].startswith("axis"))


def measured(p):
    """The AB6 at set A as the 4:29 PM run showed it (plan 4.8 reading 2): a push of p % of full
    torque settles at (p - 3.25) / 3.76 % of travel, nothing under 3.25 %."""
    return max(0.0, (p - 3.25) / 3.76) / 100.0


class ReturnRule(Tmp):
    """R47 (plan 4.8 X1 to X3): the return waits for the stick, up to RETURN_WAIT_S, and is
    recorded. Tests 1 to 4 and 10 of brief M2 "What 4.8 adds" Y, and one for the tail."""

    def scale(self, **stick):
        b = self.bench()
        for name, value in stick.items():
            setattr(self.stick, name, value)
        code = b.run(("scale",))
        return code, self.result()["steps"]["scale"]

    def test_1_home_after_1_2_s(self):
        code, s = self.scale(home_s=1.2)
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        ret = next(r for r in s["values"] if r["axis"] == "y" and r["share"] == 0.66)["return"]
        self.assertTrue(ret["back"])
        self.assertTrue(1100 <= ret["ms"] <= 1500, ret["ms"])
        self.assertGreater(ret["out_ms"], 500)
        self.assertIn(1000, [p[0] for p in ret["curve"]])
        self.assertGreater(ret["samples"], 1000)      # 1.2 s and the tail, about one a ms
        self.assertLess(ret["min"], 0.001)
        self.assertGreater(ret["max"], 0.03)
        curve = dict(ret["curve"])                    # 3.3 % out at 0, falling in a straight line
        self.assertAlmostEqual(curve[0], 0.033, delta=0.001)
        self.assertAlmostEqual(curve[500], 0.033 * (1 - 0.5 / 1.2), delta=0.001)
        self.assertEqual(max(curve), 1500)
        self.assertTrue(all(r["return"]["back"] for r in s["values"]))
        self.assertNotIn("torque_at_fail", ret)

    def test_2_a_stick_that_parks_out_fails_the_step_and_says_where(self):
        code, s = self.scale(park=lambda left: 0.015 if left >= 0.03 else 0.0)
        self.assertEqual(code, bench.EXIT_FAIL)
        rule = s["failed_rule"]
        self.assertTrue(rule.startswith("the stick did not come back within 1 % of travel in 3 s, "
                                        "y at 0.66 of the cap, 16.5 % (raw 5407): it rests at y "),
                        rule)
        self.assertRegex(rule, r"it rests at y \+1\.(49|50|51) %, x [+-]0\.0\d %$")
        ret = s["values"][-1]["return"]
        self.assertFalse(ret["back"])
        self.assertIsNone(ret["ms"])
        self.assertAlmostEqual(ret["rest"]["y"], 0.015, delta=0.001)    # one HID step
        self.assertEqual(set(ret["torque_at_fail"]), {"y", "x"})
        self.assertTrue(all(abs(v) < 0.002 for v in ret["torque_at_fail"].values()), ret)
        self.assertGreaterEqual(ret["out_ms"], 2900)                    # out all the three seconds
        calls = self.calls()
        last = max(i for i, c in enumerate(calls) if c.method == "constant")
        self.assertEqual(moza.raw("magnitude", calls[last].args[2]), 5407)
        self.assertEqual([c for c in calls[last + 1:] if c.method in EFFECTS], [])

    def test_2b_after_the_slow_square_too(self):
        b = self.bench()
        real, seen = self.stick.poll, []

        def leaning():
            t, x, y = real()
            if not seen and any(c.method == "periodic" and c.args[4] == bench.SLOW_PERIOD_MS
                                for c in self.bases[-1].calls[-2:]):
                seen.append(t)
            return (t, x, y + 0.02) if seen else (t, x, y)
        self.stick.poll = leaning
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        s = self.result()["steps"]["scale"]
        self.assertRegex(s["failed_rule"], r"^the stick did not come back within 1 % of travel in "
                                           r"3 s, y, the slow square at 0\.2 of the cap: it rests "
                                           r"at y \+(1\.99|2\.0\d) %, x [+-]0\.0\d %$")
        self.assertFalse(s["slow"]["y"]["return"]["back"])
        self.assertIn("torque_at_fail", s["slow"]["y"]["return"])

    def test_3_a_swing_through_the_center_is_waited_out(self):
        code, s = self.scale(swing=(0.02, 0.8, 0.2))
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        for row in s["values"]:
            ret = row["return"]
            self.assertGreaterEqual(ret["ms"], 800, row["share"])
            self.assertLess(ret["min"], 0)
            self.assertGreater(ret["max"], 0)

    def test_4_home_at_once_goes_on_at_once(self):
        b = self.bench()
        self.stick.home_s = 0.2
        real, waits = b.wait_back, []

        def timed(limit_s=bench.RETURN_WAIT_S):
            t0 = b.clock()
            got = real(limit_s)
            waits.append(b.clock() - t0)
            return got
        b.wait_back = timed
        self.assertEqual(b.run(("scale",)), bench.EXIT_OK)
        s = self.result()["steps"]["scale"]
        rets = [r["return"] for r in s["values"]] + [s["slow"][a]["return"] for a in ("y", "x")]
        self.assertTrue(all(r["back"] and r["ms"] < 400 for r in rets), rets)
        self.assertLess(max(waits), 1.0)
        top = next(r for r in s["values"] if r["share"] == 1.0)["return"]
        self.assertEqual([p[0] for p in top["curve"]][-1], 500)        # sampled about 0.55 s
        self.assertTrue(any("back in" in said for said in self.said))

    def test_10_wait_still_waits_3_s(self):
        b = self.bench()
        b.rest()
        self.stick.bump = ("y", 0.02)
        t0 = b.clock()
        with self.assertRaises(bench.NotStill) as caught:
            b.wait_still()
        self.assertTrue(3.0 <= b.clock() - t0 < 3.05, b.clock() - t0)
        self.assertEqual(str(caught.exception), "the stick was not still within 3.0 s")

    def test_the_rest_place_is_read_at_the_tails_end(self):
        # a stick that is "back" (within 1 %, still by the 0.2 % rule) but still creeping home:
        # its rest place is where it is RETURN_TAIL_S later, not where it was at "back"
        b = self.bench()
        b.open()
        b.rest()
        self.stick.response = lambda p: 0.009
        self.stick.home_s = 1.0
        b.push(5.0, "y", 300, torque=False)
        ret = b._return("y", b.clock())
        self.assertTrue(ret["back"])
        self.assertLess(ret["ms"], 200)
        self.assertEqual(ret["out_ms"], 0)
        want = 0.009 * (1 - (ret["ms"] / 1000.0 + bench.RETURN_TAIL_S - bench.END_SPAN_S / 2))
        self.assertAlmostEqual(ret["rest"]["y"], want, delta=0.0005)
        self.assertAlmostEqual(ret["rest"]["x"], 0.0, delta=0.0003)


class PushesUnderTheStop(Tmp):
    """R48 (plan 4.8 X4 to X6): no push past the travel stop, the slow square's share, and the
    checks on rows without a push. Tests 5 to 7 and 9 of brief M2 "What 4.8 adds" Y (8 is in
    ScaleStops)."""

    def scale(self, response, **stick):
        b = self.bench()
        self.stick.response = response
        for name, value in stick.items():
            setattr(self.stick, name, value)
        real, self.far = self.stick.poll, 0.0

        def watched():
            s = real()
            self.far = max(self.far, abs(s[1] - 0.5), abs(s[2] - 0.5))
            return s
        self.stick.poll = watched
        code = b.run(("scale",))
        return code, self.result()["steps"]["scale"]

    def test_5_the_measured_stick_at_the_25_cap(self):
        self.assertEqual(limits.HARD_CAP_PCT, 25.0)
        code, s = self.scale(measured, overshoot=0.4, home_s=0.3)
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        self.assertEqual(s["found"], "32767")
        for axis in ("y", "x"):
            rows = [r for r in s["values"] if r["axis"] == axis]
            self.assertEqual([r["share"] for r in rows if r["push"] is not None],
                             list(bench.SCALE_SHARES[:-1]), axis)
            top = rows[-1]
            self.assertEqual((top["share"], top["push"], top["back"], top["return"]),
                             (1.0, None, None, None))
            self.assertRegex(top["push_skipped"], r"^the last push's largest excursion 4\.\d+ % "
                                                  r"times 1\.52 times 1\.7 would pass 10 %$")
            self.assertTrue(all("push_skipped" not in r for r in rows[:-1]))
            self.assertEqual(s["slow"][axis]["share"], 0.3)
            self.assertEqual((s["slow"][axis]["pct"], s["slow"][axis]["raw"]), (7.5, 2458))
            self.assertTrue(s["slow"][axis]["return"]["back"])
        squares = [(c.args[2], c.args[3]) for c in self.calls()
                   if c.method == "periodic" and c.args[4] == bench.SQUARE_PERIOD_MS]
        self.assertIn(("y", 25.0), squares)
        self.assertIn(("x", 25.0), squares)
        self.assertNotIn(25.0, [c.args[2] for c in self.calls() if c.method == "constant"])
        self.assertLess(self.far, bench.SCALE_STOP_TRAVEL)
        self.assertEqual(s["push_positive_moves"], {"y": "+", "x": "+"})
        self.assertTrue(any("no push" in said for said in self.said))

    def test_6_a_stiffer_stick_gets_every_push(self):
        code, s = self.scale(lambda p: measured(p) / 3, overshoot=0.4, home_s=0.3)
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        self.assertTrue(all(r["push"] is not None and r["return"]["back"] for r in s["values"]))
        self.assertEqual(len(s["values"]), 2 * len(bench.SCALE_SHARES))
        # its largest excursions: 0.96 % at 0.44 of the cap, 1.6 % at 0.66
        self.assertEqual({a: s["slow"][a]["share"] for a in ("y", "x")}, {"y": 0.66, "x": 0.66})

    def test_7_no_push_reaches_1_percent_the_slow_square_at_the_cap(self):
        code, s = self.scale(lambda p: p * 0.00015)
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        for axis in ("y", "x"):
            self.assertEqual((s["slow"][axis]["share"], s["slow"][axis]["pct"]), (1.0, 25.0))
        self.assertIsNone(s["first_moving_pct"]["y"])

    def test_9_smoke_takes_a_row_without_a_push_as_moved(self):
        b = self.bench()
        rows = [{"axis": "y", "share": 0.3, "push": {"end": 0.001}},
                {"axis": "y", "share": 0.44, "push": None}, {"axis": "y", "share": 1.0, "push": None}]
        b.scale = {"values": rows}
        self.assertEqual(b.smoke_push(), bench.at(bench.SMOKE_PUSH_SHARE))
        rows[1]["push"] = {"end": 0.001}
        self.assertEqual(b.smoke_push(), limits.HARD_CAP_PCT)      # the cap's row has no push
        rows[2]["push"] = {"end": 0.001}
        self.assertIsNone(b.smoke_push())

    def test_the_axis_check_reads_the_highest_row_with_a_push(self):
        # the pushes stop at 0.66 (the measured stick); every push on y moves x as far: the axis
        # check reads the 0.66 push, not the cap's row, which has none
        b = self.bench()
        self.stick.response, self.stick.overshoot, self.stick.home_s = measured, 0.4, 0.3
        real = self.stick.poll

        def crossed():
            t, x, y = real()
            return t, x + (y - 0.5), y
        self.stick.poll = crossed
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        rule = self.result()["steps"]["scale"]["failed_rule"]
        self.assertTrue(rule.startswith("axis: at 0.66 of the cap the push on y moved the other "
                                        "axis"), rule)


class Stops(Tmp):
    def test_an_excursion_stops_everything_and_writes(self):
        b = self.bench()
        real = self.stick.poll

        def bumped():
            t, x, y = real()
            return (t, x, y + 0.31) if b.result["steps"].get("rest") else (t, x, y)
        self.stick.poll = bumped
        self.assertEqual(b.run(("scale", "rest", "push")), bench.EXIT_FAIL)
        self.assertIn("30 % of travel", self.result()["stopped"])
        made = [c.method for c in self.bases[-1].calls]
        self.assertIn("stop_all", made)
        self.assertEqual(made[-1], "close")
        self.assertIn("rest", self.result()["steps"])

    def test_hid_silence_stops(self):
        b = self.bench()
        real = self.stick.poll
        self.stick.poll = lambda: real() if b.center is None else None
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        self.assertIn("no HID report for 200 ms", self.result()["stopped"])

    def test_smoke_fails_when_info_changes_and_nothing_else_runs(self):
        b = self.bench(info_change={"spring": 50})
        self.assertEqual(b.run(bench.STEPS), bench.EXIT_FAIL)
        r = self.result()
        self.assertEqual(list(r["steps"]), ["scale", "smoke"])
        self.assertIn("a parameter of info() changed", r["steps"]["smoke"]["failed"])

    def test_smoke_fails_when_the_base_holds_the_stick_against_the_cap(self):
        rows = [{"axis": "y", "share": s, "push": {"end": e}} for s, e in ((0.44, 0.0), (1.0, 0.001))]
        self.record("bench-held.json", dict(PASSED, values=rows))
        b = self.bench()
        self.assertEqual(b.run(("smoke",)), bench.EXIT_FAIL)
        r = self.result()
        self.assertEqual(r["steps"]["smoke"]["failed"], ["the base holds the stick against the cap"])
        self.assertEqual([c for c in self.calls() if c.method in EFFECTS], [])

    def test_smoke_push_follows_the_scale_result(self):
        b = self.bench()
        rows = [{"axis": "y", "share": s, "push": {"end": e}}
                for s, e in ((0.3, 0.004), (0.44, 0.006), (1.0, 0.009))]
        b.scale = {"values": rows}
        self.assertEqual(b.smoke_push(), 0.4 * limits.HARD_CAP_PCT)
        rows[1]["push"]["end"] = -0.0049
        self.assertEqual(b.smoke_push(), limits.HARD_CAP_PCT)
        rows[2]["push"]["end"] = -0.0019
        self.assertIsNone(b.smoke_push())

    def smoke(self, response, factors=None, overshoots=None):
        b = self.bench()
        b.scale = {"values": [{"axis": "y", "share": 0.44, "push": {"end": 0.01}}]}
        self.stick.response = lambda p: response
        self.stick.push_factors, self.stick.overshoots = factors, overshoots
        return b.step_smoke()

    def test_H1_smoke_compares_where_each_push_settles(self):
        r = self.smoke(0.009, overshoots=[0.333, 0.055, 0.333])
        self.assertEqual(r["failed"], [])
        self.assertEqual(r["push_pct"], [0.9, 0.9, 0.9])
        peaks = r["peak_pct"]                     # about 1.2, 0.95, 1.2: apart by over 10 %
        self.assertGreater(abs(peaks[1] - peaks[0]), 0.1 * peaks[0], peaks)
        r = self.smoke(0.009, factors=[1.0, 0.5 / 0.9, 1.0])
        self.assertEqual(r["failed"], ["the three pushes differ by more than 10 % of the first and "
                                       "0.2 % of travel"])
        pushes = [c for c in self.calls() if c.method == "constant"]
        self.assertEqual([c.args[2] for c in pushes], [0.4 * limits.HARD_CAP_PCT] * 3)

    def test_H2_smoke_has_a_floor_and_a_percent(self):
        for settled, ok in (((0.9, 0.8, 1.0), True), ((4.0, 3.7, 4.0), True),
                            ((4.0, 3.4, 4.0), False), ((0.9, 0.6, 0.9), False)):
            first = settled[0] / 100.0
            r = self.smoke(first, factors=[v / settled[0] for v in settled])
            self.assertEqual(r["failed"] == [], ok, (settled, r["push_pct"], r["failed"]))


class Runs(Tmp):
    def test_every_command_is_inside_the_limits_and_the_axis_sum(self):
        b = self.bench()
        steps = tuple(s for s in bench.STEPS if s not in bench.NO_SDK_STEPS)
        self.assertEqual(b.run(steps), bench.EXIT_OK, self.said)
        calls = self.calls()
        self.assertTrue(any(c.method == "constant" for c in calls))
        self.assertEqual([c for c in calls if c.outcome != "ok"], [])
        live = {}
        for c in calls:
            if c.method in ("stop_all", "close"):
                live = {}
            if c.method not in EFFECTS:
                continue
            size = abs(c.args[SIZE[c.method]])
            self.assertLessEqual(size, limits.HARD_CAP_PCT, c)
            self.assertLessEqual(c.args[-1], limits.MAX_LIFE_MS, c)
            axis = c.args[2] if c.method == "periodic" else c.args[1]
            live = {s: v for s, v in live.items() if v[2] > c.t}
            live[c.args[0]] = (axis, size, c.t + c.args[-1] / 1000.0)
            self.assertLessEqual(sum(v[1] for v in live.values() if v[0] == axis),
                                 limits.HARD_CAP_PCT, c)                     # U6
        r = self.result()
        self.assertTrue(r["steps"]["after"]["equals_smoke"])
        self.assertTrue(limits.MAX_LIFE_MS - bench.LIFE_EARLY_MS <= r["steps"]["life"]["end_ms"]
                        <= limits.MAX_LIFE_MS + bench.LIFE_LATE_MS)
        s = r["steps"]["scale"]
        self.assertEqual(s["found"], "32767")
        self.assertTrue(all(abs(v - 32767) <= 50 for v in s["E"].values()), s["E"])
        self.assertEqual((s["cap_pct"], s["full_scale"], s["raw_ceiling"]),
                         (limits.HARD_CAP_PCT, 32767, moza.RAW_CEILING))
        self.assertEqual({k: round(v, 2) for k, v in s["share_at_cap"].items()},
                         {"y": 0.25, "x": 0.25})
        self.assertEqual(s["period_ms"], {"y": 100.0, "x": 100.0})
        self.assertEqual(len(s["values"]), 2 * len(bench.SCALE_SHARES))
        self.assertEqual(max(raw_magnitudes(calls)), moza.RAW_CEILING)
        for row in s["values"]:
            self.assertGreater(row["square"]["max_dev"], row["square"]["torque"] * 0.99)
            self.assertTrue(row["push"] is None or row["return"]["back"], row["share"])
        for axis in bench.SCALE_AXES:                                   # plan 4.8 X5, X2
            self.assertEqual(s["slow"][axis]["share"], 0.2)
            self.assertTrue(s["slow"][axis]["return"]["back"])
        runs = [row.get("run") for row in r["steps"]["spring"]["rows"]]
        self.assertEqual(runs.count("guard"), 2)
        self.assertEqual(runs.count("knee"), 6)
        self.assertEqual(r["info"], base.DEFAULT_INFO)

    def test_P14_the_whole_bench_follows_the_cap(self):
        with mock.patch.object(limits, "HARD_CAP_PCT", 15.0), \
                mock.patch.object(limits, "SPRING_CAP_PCT", 6.0), \
                mock.patch.object(moza, "RAW_CEILING", 4915):
            b = self.bench()
            steps = tuple(s for s in bench.STEPS if s not in bench.NO_SDK_STEPS)
            self.assertEqual(b.run(steps), bench.EXIT_OK, self.said)
            mags = raw_magnitudes(self.calls())
            sats = [moza.raw("saturation", c.args[3]) for c in self.calls()
                    if c.method in ("spring", "damper")]
        self.assertEqual((mags[0], max(mags)), (197, 4915))
        self.assertLessEqual(max(sats), moza.SATURATION_CEILING)
        self.assertEqual(self.result()["steps"]["scale"]["raw_ceiling"], 4915)

    def test_H6_every_torque_step_reads_against_its_own_rest(self):
        rest = {"x": 0.05, "y": -0.04}
        self.record("bench-g.json", PASSED)                  # its torque_mean says 0
        b = self.bench(rest_level=rest)
        self.assertEqual(b.run(("push",)), bench.EXIT_OK, self.said)
        rows = self.result()["steps"]["push"]["rows"]
        for row in rows:
            want = abs(row["magnitude"]) / 100.0 * moza.FULL_TORQUE
            self.assertAlmostEqual(row["torque"], want, delta=0.002)
        b = self.bench(rest_level=rest)
        steps = tuple(s for s in bench.STEPS if s not in bench.NO_SDK_STEPS)
        self.assertEqual(b.run(steps), bench.EXIT_OK, self.said)
        r = self.result()["steps"]
        for name in ("periodic", "bursts", "push", "spring", "damper", "life"):
            got = r[name]["torque_rest"]
            self.assertAlmostEqual(got["x"], 0.05, delta=0.001, msg=name)
            self.assertAlmostEqual(got["y"], -0.04, delta=0.001, msg=name)
        self.assertAlmostEqual(r["scale"]["rest"]["torque_mean"]["x"], 0.05, delta=0.001)

    def test_the_bench_refuses_its_own_send_over_the_axis_sum(self):
        b = self.bench()
        b.open()
        b.spring(bench.SLOT_SPRING, "y", 100, 20, 500)
        with self.assertRaises(bench.BenchStop):
            b.constant(bench.SLOT_A, "y", 6, 300)
        b.constant(bench.SLOT_A, "x", 25, 300)                   # the other axis is its own
        self.assertEqual([c.method for c in self.bases[0].calls if c.method in EFFECTS],
                         ["spring", "constant"])

    def test_fake_command_exits_0_and_writes_every_step(self):
        out = self.tmp / "bench-cli.json"
        p = subprocess.run([sys.executable, str(bench.ENTRY), "bench", "--fake", "--out", str(out)],
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        r = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(list(r["steps"]), list(bench.STEPS))
        self.assertIsNone(r["stopped"])
        self.assertEqual(r["steps"]["second"]["second_open"], "unavailable")
        self.assertLessEqual(r["steps"]["kill"]["end_after_kill_ms"], bench.KILL_LIMIT_MS)
        self.assertEqual(sorted(x.suffix for x in self.tmp.iterdir()), [".json"] * 3)
        self.assertIn("scale: passed, found 32767", p.stdout)
        self.assertEqual(p.stdout.count("scale: y raw"), len(bench.SCALE_SHARES))
        s = r["steps"]["scale"]
        self.assertEqual((s["found"], s["full_scale"], s["raw_ceiling"]),
                         ("32767", 32767, moza.RAW_CEILING))
        self.assertEqual(max(v["raw"] for v in s["values"]), moza.RAW_CEILING)
        self.assertIn("bench: done", p.stdout)


class LifeAndKill(Tmp):
    """R3 (plan 4.6 E and F): life timed by the torque reading, kill by the stick."""

    def stretched(self, life_ms):
        real = bench.FakeBenchBase.periodic

        def periodic(fb, slot, wave, axis, magnitude, period_ms, duration_ms):
            real(fb, slot, wave, axis, magnitude, period_ms, duration_ms)
            e = fb._live[slot]
            fb._live[slot] = e._replace(end=e.start + life_ms / 1000.0)
        return mock.patch.object(bench.FakeBenchBase, "periodic", periodic)

    def test_H3_life_ends_with_the_effect(self):
        self.record("bench-g.json", PASSED)
        b = self.bench()
        self.assertEqual(b.run(("life",)), bench.EXIT_OK, self.said)
        self.assertEqual(self.result()["steps"]["life"]["end_ms"], limits.MAX_LIFE_MS)
        sent = [c for c in self.calls() if c.method == "periodic"]
        self.assertEqual([c.args[1:] for c in sent],
                         [("square", "y", limits.HARD_CAP_PCT, 25, limits.MAX_LIFE_MS)])
        for life_ms in (700, 300):
            with self.stretched(life_ms):
                b = self.bench()
                self.assertEqual(b.run(("life",)), bench.EXIT_FAIL, life_ms)
            r = self.result()["steps"]["life"]
            self.assertEqual(r["failed"], ["the square did not end at 500 ms (%d)" % life_ms])
        b = self.bench(torque_factor=0.2)                   # the square under the floor
        self.assertEqual(b.run(("life",)), bench.EXIT_FAIL)
        self.assertEqual(self.result()["steps"]["life"]["failed"],
                         ["the square does not show in the torque reading"])

    def kill(self, after_s, child_amp=0.008):
        b = self.bench()
        trace = self.tmp / "k.trace"
        self.stick.trace, self.stick.child_amp = trace, child_amp
        b.child = lambda what, wait_ready=True: StubChild(trace, b.clock, after_s)
        b.rest()
        return b.step_kill()

    def test_H4_kill_times_the_childs_square(self):
        r = self.kill(0.4)
        self.assertEqual(r["failed"], [])
        self.assertTrue(350 <= r["end_after_kill_ms"] <= 450, r)
        r = self.kill(0.9)
        self.assertEqual(r["failed"], ["the vibration outlived the killed process"])
        r = self.kill(0.4, child_amp=0.0)
        self.assertEqual(r["failed"], ["the child's square does not move the stick: the kill cannot "
                                       "be timed"])

    def test_the_child_plays_a_square_at_the_cap(self):
        self.assertEqual(bench.CHILD_SQUARE, ("square", "y", 1.0, 200))
        self.assertEqual(bench.KILL_LIMIT_MS, limits.MAX_LIFE_MS + 200)


class Helpers(unittest.TestCase):
    def test_vibration_end(self):
        samples = [(i / 1000.0, 0.5, 0.5 + (0.004 if i < 300 and i % 2 else 0.0)) for i in range(800)]
        self.assertEqual(bench._vibration_end(samples, 0.5, 0.0), 299)
        self.assertIsNone(bench._vibration_end([(0, 0.5, 0.5)], 0.5, 0.0))

    def test_fake_bench_base_refuses_as_bench_base_does(self):
        fb = bench.FakeBenchBase(bench.SimClock())
        fb.open()
        for bad in ((1, "y", 25.01, 300), (1, "y", -26, 300), (1, "y", 5, 501), (9, "y", 5, 300)):
            with self.assertRaises(base.Refused):
                fb.constant(*bad)
        with self.assertRaises(base.Refused):
            fb.damper(1, "y", 50, 25.5, 300)

    def test_period_and_equivalent_push(self):
        import math
        pts = [(i / 1000.0, 0.004 * math.sin(2 * math.pi * i / 25.0)) for i in range(300)]
        self.assertAlmostEqual(bench._period_ms(pts), 25.0, delta=0.5)
        self.assertIsNone(bench._period_ms([(0, 0.0), (0.001, 0.0)]))
        curve = [(0, 0.0), (5, 1.0), (10, 2.0), (15, 3.0)]
        self.assertEqual(bench._equivalent_push(curve, 1.5), 7.5)
        self.assertEqual(bench._equivalent_push(curve, 4.0), 20.0)
        self.assertIsNone(bench._equivalent_push([(0, 0.0), (5, 0.1), (10, 0.2), (15, 0.3)], 0.1))

    def test_e_needs_four_rising_values(self):
        def torque(r):
            return r / 32767 * moza.FULL_TORQUE
        rows = [{"raw": r, "square": {"torque": torque(r), "reads": 20}}
                for r in (100, 150, 225, 340)]
        self.assertEqual(bench._scale_e(rows, 0.0001), (32767, None))
        self.assertIsNone(bench._scale_e(rows[:3], 0.0001)[0])
        rows[2]["square"]["torque"] = 0.0
        self.assertIsNone(bench._scale_e(rows, 0.0)[0])
        rows[2]["square"]["torque"], rows[1]["square"]["reads"] = torque(225), 7
        self.assertIsNone(bench._scale_e(rows, 0.0001)[0])

    def test_e_looks_at_the_top_four_for_the_rise(self):
        rows = [{"raw": r, "square": {"torque": r / 32767 * moza.FULL_TORQUE, "reads": 20}}
                for r in (328, 492, 737, 1114, 1638, 2458)]
        rows[0]["square"]["torque"], rows[1]["square"]["torque"] = \
            rows[1]["square"]["torque"], rows[0]["square"]["torque"]        # low ones swapped
        self.assertIsNotNone(bench._scale_e(rows, 0.0001)[0])
        rows[3]["square"]["torque"], rows[4]["square"]["torque"] = \
            rows[4]["square"]["torque"], rows[3]["square"]["torque"]        # in the top four
        self.assertEqual(bench._scale_e(rows, 0.0001),
                         (None, "the square torques do not rise with the value"))

    def test_smoke_agree(self):
        self.assertTrue(bench._smoke_agree([0.009, 0.008, 0.010]))         # the floor
        self.assertTrue(bench._smoke_agree([0.040, 0.037, 0.040]))         # the percent
        self.assertFalse(bench._smoke_agree([0.040, 0.034, 0.040]))
        self.assertFalse(bench._smoke_agree([0.009, 0.006, 0.009]))


if __name__ == "__main__":
    unittest.main()
