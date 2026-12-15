"""Ruling T836 (task T839, Dec 14): the bench's `scale` step judges R44 by the fast squares' line
(`E_fast`), keeps the 40 Hz squares' line (`E`) as a recorded note, and reads each period square's
period by a least-squares fit (`_fit_period`) instead of counting sign flips. The requirements
T836-R1 to R8; R9 (`_torque_flips`, `_torque_period`, `periodic`, `bursts` and `judge` unchanged)
is shown by the diff. No device: the fakes and synthetic traces, on the simulated clock."""
import hashlib
import math
import random
import unittest
from unittest import mock

import scffb_testlib  # noqa: F401  (the fence, R19; puts ffb/ on sys.path)
from scffb import bench, moza
from test_bench import Tmp

# x, 140 ms asked, Dec 14, 7:13 PM, the base at Adaptive Centering 40 / 20 (bench-20261214-191335,
# the period play's stored trace: [t ms, reading minus rest]; command 0.0295, dead band 0.0059)
X140 = [[18.2, 0.0045], [36.2, 0.0276], [52.5, 0.0128], [69.6, 0.0024], [87.5, 0.0015],
        [100.4, -0.02], [116.9, -0.0136], [133.2, -0.0152], [149.5, -0.0132], [162.8, 0.0597],
        [179.0, 0.0432], [196.2, 0.0098], [214.6, -0.0108], [227.8, 0.0065], [244.1, -0.0441],
        [261.2, -0.0248], [277.5, 0.0033], [291.4, 0.0026], [307.6, 0.0772], [324.6, 0.033],
        [341.2, -0.011], [361.0, 0.0015], [377.5, -0.0605], [396.1, -0.03], [412.5, -0.0013],
        [424.6, -0.0048], [440.8, 0.0222], [457.9, 0.0487], [475.9, 0.0095], [487.5, -0.0173],
        [506.0, 0.0054]]

# R8: the command log of an in-process --fake `scale` run (Tmp.bench's defaults), as
# sha256(repr([(t, method, args, outcome), ...])), made by the code of `main` at df15be8, before
# this change. A deliberate change to what `scale` sends changes it, with its reason.
SCALE_LOG_SHA256 = "8f09c8c55421f9fa6295e65e89a3c2675c0f6964e6e3ef97e60e1a7c301f6680"

NOTE = "the 40 Hz line is under 26000; the fast squares' line is the judged one"


def square(period_ms, reads=28, every_ms=17.9, first_ms=18.0, size=0.03):
    """A square of `period_ms` read every `every_ms` from `first_ms`: [(t ms, value)]."""
    return [(first_ms + k * every_ms,
             size if math.sin(2 * math.pi * (first_ms + k * every_ms) / period_ms) >= 0 else -size)
            for k in range(reads)]


class FitPeriod(unittest.TestCase):
    """T836-R6, R7: `_fit_period` on the real trace and on built ones."""

    def test_R6_the_trace_that_failed_on_its_flips(self):
        self.assertEqual(bench._fit_period(X140), (136.5, 0.602))
        self.assertEqual(bench._torque_period([(ms / 1000.0, v) for ms, v in X140], 0.0059), (96.9, 9))

    def test_R7_a_square_reads_as_its_own_period(self):
        for period, want in ((100, 100.0), (140, 142.5), (200, 198.0)):
            got, r2 = bench._fit_period(square(period))
            self.assertIsNotNone(got, period)
            self.assertLessEqual(abs(got - want), 2.0, (period, got))
            self.assertTrue(0.75 <= r2 <= 0.9, (period, r2))
        self.assertGreater(abs(bench._fit_period(square(200))[0] - 140), 14)   # not the asked one

    def test_R7_no_period_flat_too_few_or_at_an_end(self):
        self.assertEqual(bench._fit_period([(18.0 + 17.9 * k, 0.03) for k in range(28)]), (None, None))
        # 28 reads of 0.0537: their mean in floats is 0.053700000000000005, so the sum of squares
        # around it is about 1e-33, not 0; equal values are no trace, whatever the rounding
        self.assertEqual(bench._fit_period([(18.0 + 17.9 * k, 0.0537) for k in range(28)]),
                         (None, None))
        self.assertEqual(bench._fit_period(square(100, reads=bench.FIT_MIN_READS - 1)), (None, None))
        self.assertIsNotNone(bench._fit_period(square(100, reads=bench.FIT_MIN_READS))[1])
        self.assertEqual(bench._fit_period(square(600)), (None, 0.414))     # the grid's last
        # a sine of 39 ms read every ms: its best candidate is the grid's first, 40 ms, a good fit
        low = [(float(k), math.sin(2 * math.pi * k / 39.0)) for k in range(500)]
        period, r2 = bench._fit_period(low)
        self.assertIsNone(period)
        self.assertGreater(r2, bench.FIT_MIN_R2)
        self.assertEqual(bench._fit_period([]), (None, None))

    def test_R7_noise_does_not_read_as_the_asked_periods(self):
        rnd = random.Random(836)
        some = within = poor = 0
        for _ in range(200):
            t, points = 18.0, []
            for _ in range(28):
                points.append((t, rnd.gauss(0, 1)))
                t += rnd.uniform(13, 20)
            period, r2 = bench._fit_period(points)
            if period is None:
                poor += r2 is not None and r2 < bench.FIT_MIN_R2
                continue
            some += 1
            within += any(abs(period - a) <= bench.PERIOD_TOL * a for a in bench.PERIOD_ASKED_MS)
        self.assertLess(within, 10, (some, within))
        self.assertLess(some, 30, (some, within))
        self.assertGreater(poor, 150)                     # under FIT_MIN_R2: no period, R2 kept

    def test_a_candidate_that_cannot_be_solved_is_skipped(self):
        # reads every 40 ms: at P = 40 ms the cosine is constant (its column less its mean is 0),
        # so that candidate cannot be solved; a grid of that one candidate gives no fit at all
        points = [(40.0 * k, 1.0 if k % 6 < 3 else -1.0) for k in range(30)]
        with mock.patch.object(bench, "FIT_RANGE_MS", (40.0, 40.0)):
            self.assertEqual(bench._fit_period(points), (None, None))
        period, r2 = bench._fit_period(points)          # the whole grid: the square of 240 ms
        self.assertLessEqual(abs(period - 240.0), 2.0)
        self.assertGreater(r2, 0.8)


class FastLine(Tmp):
    """T836-R1 to R4: R44 on the fast squares' line, the 40 Hz line recorded and noted."""

    def scale(self, gain):
        b = self.bench(attrs={"gain": gain})
        code = b.run(("scale",))
        return code, self.result()["steps"]["scale"]

    def test_R2_a_40_hz_line_under_the_band_is_noted_and_passes(self):
        code, s = self.scale(lambda e: 1.35 if e.period_ms == bench.SQUARE_PERIOD_MS else 1.0)
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        self.assertEqual(s["found"], "32767")
        for axis in bench.SCALE_AXES:
            self.assertTrue(24000 <= s["E"][axis] <= 24600, s["E"])
            self.assertTrue(32000 <= s["E_fast"][axis] <= 33500, s["E_fast"])
            self.assertEqual(s["E_note"][axis], NOTE)
            self.assertIsNone(s["E_fast_note"][axis])
            said = [w for w in self.said if w.startswith("scale: %s 40 Hz line" % axis)]
            self.assertEqual(said, ["scale: %s 40 Hz line E %d is under 26000: noted, not judged (the "
                                    "fast squares' line is %d)" % (axis, s["E"][axis],
                                                                    s["E_fast"][axis])], self.said)
        self.assertTrue(self.said[-1].startswith("scale: passed, found 32767, E fast y %d x %d (40 Hz "
                                                 "y %d x %d), period y " % (
                                                     s["E_fast"]["y"], s["E_fast"]["x"],
                                                     s["E"]["y"], s["E"]["x"])), self.said[-1])

    def test_R1_a_fast_line_under_the_band_fails_whatever_the_40_hz_line(self):
        fast = bench.FAST_PERIOD_MS
        for slow in (1.0, 0.8):                 # the 40 Hz line inside the band, then above it
            code, s = self.scale(lambda e, slow=slow: 1.35 if e.period_ms == fast else (
                slow if e.period_ms == bench.SQUARE_PERIOD_MS else 1.0))
            self.assertEqual(code, bench.EXIT_FAIL, slow)
            rule = s["failed_rule"]
            self.assertTrue(rule.startswith("scale: the fast squares' E 24"), rule)
            self.assertTrue(rule.endswith("more torque per raw unit than the scale says"), rule)
            self.assertEqual(s["found"], "not known")
            self.assertTrue(all(abs(v - 32767 / slow) <= 60 for v in s["E"].values()), s["E"])
            self.assertTrue(all(e is None for e in s["E_note"].values()), s["E_note"])
            self.assertFalse([w for w in self.said if "40 Hz line E" in w], self.said)

    def test_R3_both_lines_recorded_and_E_as_before(self):
        from scffb.moza import FULL_TORQUE
        code, s = self.scale(lambda e: 1.1 if e.period_ms == bench.SQUARE_PERIOD_MS else 0.95)
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        noise = s["rest"]["torque_noise"]
        for axis in bench.SCALE_AXES:
            rows = [r for r in s["values"] if r["axis"] == axis]
            # E as `_scale_e` read it before the change: the 40 Hz squares alone
            q = [r for r in rows if r.get("square") is not None and r["square"]["torque"] is not None
                 and r["square"]["torque"] >= bench.E_NOISE_TIMES * noise]
            old = round(sum(r["raw"] ** 2 for r in q)
                        / sum(r["raw"] * r["square"]["torque"] / FULL_TORQUE for r in q))
            self.assertEqual(s["E"][axis], old)
            self.assertAlmostEqual(s["E"][axis], 32767 / 1.1, delta=60)
            self.assertAlmostEqual(s["E_fast"][axis], 32767 / 0.95, delta=60)
            self.assertEqual(s["E_fast"][axis], bench._scale_e(rows, noise, key="fast")[0])
            self.assertIn(axis, s["E_note"])
            self.assertIn(axis, s["E_fast_note"])

    def test_R4_a_40_hz_line_twice_the_fast_one_still_fails_through_g(self):
        code, s = self.scale(lambda e: 2.2 if e.period_ms == bench.SQUARE_PERIOD_MS else 1.0)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertRegex(s["failed_rule"], r"^top: the fast square reads 0\.45\d times the 40 Hz "
                                           r"square on y: it cannot carry the line$")
        self.assertEqual(s["found"], "32767")             # the fast line is in the band
        self.assertEqual(s["E_note"]["y"], NOTE)

    def test_the_rerun_of_a_record_from_before_works_E_fast_out(self):
        code, s = self.scale(lambda e: 1.0)
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        old = {k: v for k, v in s.items() if k not in ("E_fast", "E_fast_note")}
        self.assertIsNone(bench.ladder_word(old))
        slow_low = dict(old, values=[dict(v, fast=dict(v["fast"], torque=v["fast"]["torque"] * 1.35))
                                     for v in old["values"]])
        self.assertIn("the fast squares' E 24", bench.ladder_word(slow_low))
        said = []
        b = bench.Bench(lambda: None, None, bench.SimClock(), None, self.tmp / "x.json", fake=True,
                        say=said.append, realtime=False)
        b.result = {"steps": {"scale": dict(old, passed=True)}}
        b.report("scale")
        self.assertTrue(said[0].startswith("scale: passed, found 32767, E fast y - x - (40 Hz y "),
                        said)


class PeriodByFit(Tmp):
    """T836-R5: the period proof reads each play by the fit and keeps the flips beside it."""

    def test_R5_every_play_by_the_fit_with_its_flips(self):
        b = self.bench(read_s=0.019)
        self.assertEqual(b.run(("scale",)), bench.EXIT_OK, self.said)
        s = self.result()["steps"]["scale"]
        for axis in bench.SCALE_AXES:
            for p in s["period"][axis]["plays"]:
                asked = p["asked_ms"]
                self.assertTrue(0.9 * asked <= p["period_ms"] <= 1.1 * asked, p)
                self.assertGreaterEqual(p["fit_r2"], bench.FIT_MIN_R2, p)
                self.assertIsNotNone(p["flips_ms"])
                self.assertGreaterEqual(p["flips"], bench.PERIOD_MIN_FLIPS)
                self.assertEqual(bench._fit_period(p["trace"]), (p["period_ms"], p["fit_r2"]))

    def test_R5_another_period_fails_within_a_tenth(self):
        b = self.bench(read_s=0.019, period_map=lambda p: 200 if p == 100 else p)
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        self.assertRegex(self.result()["steps"]["scale"]["failed_rule"],
                         r"^period: 2\d\d(\.\d)? ms on y, 100 asked$")

    def test_R5_the_flips_judge_nothing(self):
        with mock.patch.object(bench, "_torque_period", lambda points, dead, min_flips=5: (55.5, 2)):
            b = self.bench(read_s=0.019)
            self.assertEqual(b.run(("scale",)), bench.EXIT_OK, self.said)
        plays = self.result()["steps"]["scale"]["period"]["y"]["plays"]
        self.assertEqual([(p["flips_ms"], p["flips"]) for p in plays], [(55.5, 2), (55.5, 2)])


class SendsTheSame(Tmp):
    """T836-R8: nothing the step sends changed."""

    def test_R8_the_scale_steps_command_log(self):
        b = self.bench()
        self.assertEqual(b.run(("scale",)), bench.EXIT_OK, self.said)
        log = [(c.t, c.method, c.args, c.outcome) for c in self.calls()]
        self.assertEqual(len(log), 53)
        self.assertEqual(hashlib.sha256(repr(log).encode()).hexdigest(), SCALE_LOG_SHA256)
        self.assertEqual(moza.FULL_SCALE["magnitude"], 32767)


if __name__ == "__main__":
    unittest.main()
