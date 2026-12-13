"""bench.py (plan T693 stage M2: R1, R3, R4, R19) on FakeBenchBase and a simulated stick. No test
loads the real DLL, opens a device or reads real HID (the fence of scffb_testlib)."""
import argparse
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
    def test_real_bench_refused_while_a_scale_is_unset_loading_nothing(self):
        args = argparse.Namespace(child=None, fake=False, step=None, out=str(self.tmp / "b.json"),
                                  lock=None, trace=None)
        with mock.patch.object(moza, "load", side_effect=AssertionError("loaded")), \
                mock.patch.object(bench, "HidStick", side_effect=AssertionError("HID")), \
                mock.patch("builtins.print") as said:
            code = bench.cmd_bench(args)
        self.assertEqual(code, bench.EXIT_SCALE)
        text = said.call_args[0][0]
        for name in ("moza.FULL_SCALE['magnitude']", "moza.FULL_SCALE['coefficient']",
                     "moza.FULL_SCALE['saturation']", "moza.PERIOD_RAW_PER_MS"):
            self.assertIn(name, text)
        self.assertFalse((self.tmp / "b.json").exists())

    def test_scales_missing_is_empty_once_every_scale_is_set(self):
        with mock.patch.dict(moza.FULL_SCALE, {"magnitude": 1, "coefficient": 1, "saturation": 1}), \
                mock.patch.object(moza, "PERIOD_RAW_PER_MS", 1):
            self.assertEqual(bench.scales_missing(), [])


class Stops(Tmp):
    def result(self):
        return json.loads((self.tmp / "bench-t.json").read_text(encoding="utf-8"))

    def test_an_excursion_stops_everything_and_writes(self):
        b = self.bench()
        real = self.stick.poll

        def bumped():
            t, x, y = real()
            return (t, x, y + 0.31) if b.result["steps"].get("rest") else (t, x, y)
        self.stick.poll = bumped
        self.assertEqual(b.run(("rest", "push")), bench.EXIT_FAIL)
        self.assertIn("30 % of travel", self.result()["stopped"])
        made = [c.method for c in self.bases[-1].calls]
        self.assertIn("stop_all", made)
        self.assertEqual(made[-1], "close")
        self.assertIn("rest", self.result()["steps"])

    def test_hid_silence_stops(self):
        b = self.bench()
        real = self.stick.poll
        self.stick.poll = lambda: real() if b.center is None else None
        self.assertEqual(b.run(("rest",)), bench.EXIT_FAIL)
        self.assertIn("no HID report for 200 ms", self.result()["stopped"])

    def test_smoke_fails_when_info_changes_and_nothing_else_runs(self):
        b = self.bench(info_change={"spring": 50})
        self.assertEqual(b.run(bench.STEPS), bench.EXIT_FAIL)
        r = self.result()
        self.assertEqual(list(r["steps"]), ["smoke"])
        self.assertIn("a parameter of info() changed", r["steps"]["smoke"]["failed"])

    def test_smoke_fails_when_the_push_does_not_move_the_stick(self):
        b = self.bench()
        real = self.stick.poll
        self.stick.poll = lambda: (lambda s: (s[0], 0.5, 0.5))(real())
        self.assertEqual(b.run(("smoke",)), bench.EXIT_FAIL)
        self.assertTrue(any("moved the stick less" in w for w in self.result()["steps"]["smoke"]["failed"]))


class Runs(Tmp):
    def test_every_command_is_inside_the_limits(self):
        b = self.bench()
        steps = tuple(s for s in bench.STEPS if s not in bench.NO_SDK_STEPS)
        self.assertEqual(b.run(steps), bench.EXIT_OK, self.said)
        calls = [c for fb in self.bases for c in fb.calls]
        self.assertTrue(any(c.method == "constant" for c in calls))
        self.assertEqual([c for c in calls if c.outcome != "ok"], [])
        force = {"periodic": 3, "constant": 2, "spring": 3, "damper": 3}   # the magnitude's place
        for c in calls:
            if c.method in force:
                self.assertLessEqual(abs(c.args[force[c.method]]), limits.HARD_CAP_PCT, c)
                self.assertLessEqual(c.args[-1], limits.MAX_LIFE_MS, c)
        r = json.loads((self.tmp / "bench-t.json").read_text(encoding="utf-8"))
        self.assertTrue(r["steps"]["after"]["equals_smoke"])
        self.assertLessEqual(abs(r["steps"]["life"]["end_ms"] - limits.MAX_LIFE_MS),
                             bench.LIFE_TOL_MS)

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


if __name__ == "__main__":
    unittest.main()
