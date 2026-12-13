"""bench.py (plan T693 stage M2: R1, R3, R4, R19, R43, and section 4.5 U4 and U6) on FakeBenchBase
and a simulated stick. No test loads the real DLL, opens a device or reads real HID (the fence of
scffb_testlib)."""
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
PASSED = {"passed": True, "info": dict(base.DEFAULT_INFO),
          "rest": {"torque_mean": {"x": 0.0, "y": 0.0}}, "values": []}


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scffb-bench-"))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.said = []

    def bench(self, info_change=None):
        """An in-process fake bench on the simulated clock; `self.bases` keeps every base made."""
        clock = bench.SimClock()
        self.bases = []
        stick = bench.SimStick(clock)

        def make():
            b = bench.FakeBenchBase(clock)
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

    def test_steps_of_at_most_1_55_from_raw_100_to_the_ceiling(self):
        pct = bench.SCALE_PCT
        self.assertEqual(pct[-1], 25)
        self.assertEqual(moza.raw("magnitude", pct[0]), 100)
        self.assertTrue(all(b / a <= 1.55 for a, b in zip(pct, pct[1:])))
        self.assertTrue(all(moza.raw("magnitude", p) <= moza.RAW_CEILING for p in pct))
        self.assertEqual(bench.STEPS[0], "scale")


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

    def test_a_child_that_would_send_force_checks_the_gate_itself(self):
        lock, trace = self.tmp / "c.lock", self.tmp / "c.trace"
        self.record("bench-x.json", dict(PASSED, info=dict(base.DEFAULT_INFO, spring=50)))
        for expect in (None, self.tmp / "none.json", self.tmp / "bench-x.json"):
            said = io.StringIO()
            self.assertEqual(bench.run_child("sine", True, lock, trace, expect, said),
                             bench.EXIT_GATE, expect)
            self.assertEqual(said.getvalue(), "refused\n")
        self.assertFalse(trace.exists())                 # no periodic was sent
        self.assertFalse(lock.exists())                  # and the base was released


class ScaleStops(Tmp):
    """R43: the scale step's stop rules."""

    def run_scale(self, response=None, torque=None):
        b = self.bench()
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

    def test_a_next_value_that_would_pass_the_line_is_not_sent(self):
        code = self.run_scale(response=lambda p: 0.001 * p if p < 5 else 0.08)
        self.assertEqual(code, bench.EXIT_FAIL)
        rule = self.result()["steps"]["scale"]["failed_rule"]
        self.assertTrue(rule.startswith("next value"), rule)
        self.assertEqual(max(abs(c.args[SIZE[c.method]]) for c in self.sent()), 5)

    def test_a_torque_reading_past_0_51_stops_at_once(self):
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

    def test_a_push_on_the_wrong_axis_fails_the_axis_check(self):
        b = self.bench()
        real = self.stick.poll

        def swapped():
            t, x, y = real()
            return t, y, x                       # every push lands on the other axis
        self.stick.poll = swapped
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        self.assertTrue(self.result()["steps"]["scale"]["failed_rule"].startswith("axis"))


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
        b = self.bench()
        real = self.stick.poll
        self.stick.poll = lambda: (lambda s: (s[0], 0.5, 0.5))(real())
        self.assertEqual(b.run(("scale", "smoke")), bench.EXIT_FAIL)
        r = self.result()
        self.assertTrue(r["steps"]["scale"]["passed"])           # the torque reading answers
        self.assertEqual(r["steps"]["smoke"]["failed"], ["the base holds the stick against the cap"])

    def test_smoke_push_follows_the_scale_result(self):
        b = self.bench()
        rows = [{"axis": "y", "pct": p, "push": {"end": e}} for p, e in ((5, 0.004), (11, 0.003))]
        b.scale = {"values": rows, "first_moving_pct": {"y": 16.5}}
        self.assertEqual(b.smoke_push(), 16.5)
        rows[1]["push"]["end"] = 0.006
        self.assertEqual(b.smoke_push(), bench.SMOKE_PUSH)
        rows[1]["push"]["end"] = 0.003
        b.scale["first_moving_pct"] = {"y": None}
        self.assertIsNone(b.smoke_push())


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
        self.assertLessEqual(abs(r["steps"]["life"]["end_ms"] - limits.MAX_LIFE_MS),
                             bench.LIFE_TOL_MS)
        s = r["steps"]["scale"]
        self.assertEqual((s["found"], s["E"]), ("10000", {"y": 10000, "x": 10000}))
        self.assertEqual(s["period_ms"], {"y": 25.0, "x": 25.0})
        self.assertEqual(len(s["values"]), 2 * len(bench.SCALE_PCT))
        runs = [row.get("run") for row in r["steps"]["spring"]["rows"]]
        self.assertEqual(runs.count("guard"), 2)
        self.assertEqual(runs.count("knee"), 6)
        self.assertEqual(r["info"], base.DEFAULT_INFO)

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
        self.assertIn("scale: passed, found 10000", p.stdout)
        self.assertEqual(p.stdout.count("scale: y raw"), len(bench.SCALE_PCT))
        self.assertIn("bench: done", p.stdout)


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
        rows = [{"raw": r, "square": {"torque": r / 10000 * 1.694, "reads": 20}}
                for r in (100, 150, 225, 340)]
        self.assertEqual(bench._scale_e(rows, 0.001), (10000, None))
        self.assertIsNone(bench._scale_e(rows[:3], 0.001)[0])
        rows[2]["square"]["torque"] = 0.0
        self.assertIsNone(bench._scale_e(rows, 0.0)[0])
        rows[2]["square"]["torque"], rows[1]["square"]["reads"] = 225 / 10000 * 1.694, 7
        self.assertIsNone(bench._scale_e(rows, 0.001)[0])


if __name__ == "__main__":
    unittest.main()
