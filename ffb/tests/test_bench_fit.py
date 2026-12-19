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
from test_bench import Tmp, at_40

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

    def test_T847_eleven_reads_give_no_period_and_twelve_do(self):
        # review T844's M13: the numbers written out, not FIT_MIN_READS - 1
        self.assertEqual(bench._fit_period(square(100, reads=11)), (None, None))
        period, r2 = bench._fit_period(square(100, reads=12))
        self.assertIsNotNone(period)
        self.assertIsNotNone(r2)

    def test_T847_a_tie_goes_to_the_smallest_period(self):
        # review T844's M14: a clean 120 ms sine read every 40 ms from 0 is read as well by 60 ms
        # (the alias): 15 reads give the two candidates R squared equal to the last bit (seen with
        # the loop's own formula, T847), and the smaller wins
        pts = [(40.0 * k, math.sin(2 * math.pi * 40.0 * k / 120.0)) for k in range(15)]
        self.assertEqual(bench._fit_period(pts), (60.0, 1.0))
        for p in (60.0, 120.0):
            with mock.patch.object(bench, "FIT_RANGE_MS", (p, p)):
                self.assertEqual(bench._fit_period(pts), (None, 1.0))     # each alone fits fully

    def test_T847_a_singular_candidate_is_skipped_by_the_guard(self):
        # review T844's M20: reads at two instants only (repeated), so at every candidate the
        # cosine and sine columns, less their means, are dependent; floats leave det a hair over 0
        # on many of them, which the guard (det <= 1e-12 cc s2) skips and `det <= 0` would solve
        pts = [((0.0, 33.3)[k % 2], 1.0 if k % 2 else -1.0) for k in range(28)]
        self.assertEqual(bench._fit_period(pts), (None, None))
        with mock.patch.object(bench, "FIT_RANGE_MS", (41.0, 41.0)):
            self.assertEqual(bench._fit_period(pts), (None, None))

    def test_T847_a_best_r2_of_0_374_gives_no_period(self):
        # review T844's M22: a noisy 120 ms square whose best R squared is 0.374, under FIT_MIN_R2
        # before any rounding; a threshold of 0.35 would read a period inside the range (120.5 ms),
        # so only the compare keeps it out
        rnd = random.Random(15)
        pts = [(18.0 + 17.9 * k, (1.0 if math.sin(2 * math.pi * (18.0 + 17.9 * k) / 120.0) >= 0
                                  else -1.0) + rnd.uniform(-1, 1) * 1.6) for k in range(28)]
        self.assertEqual(bench._fit_period(pts), (None, 0.374))
        with mock.patch.object(bench, "FIT_MIN_R2", 0.35):
            self.assertEqual(bench._fit_period(pts), (120.5, 0.374))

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
    """T836-R1 to R4: R44 on the fast squares' line, the 40 Hz line recorded and noted. At the cap of
    40, the ruling's own ladder (Dec 15): see R44Parts."""

    def setUp(self):
        super().setUp()
        at_40(self)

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
        self.assertTrue(self.said[-1].startswith("scale: passed, found 32767, E fast y %d x %d, unit y "
                                                 "%d x %d (40 Hz y %d x %d), period y " % (
                                                     s["E_fast"]["y"], s["E_fast"]["x"],
                                                     s["E_unit"]["y"], s["E_unit"]["x"],
                                                     s["E"]["y"], s["E"]["x"])), self.said[-1])

    def test_R1_a_fast_line_under_the_band_fails_whatever_the_40_hz_line(self):
        fast = bench.FAST_PERIOD_MS
        for slow in (1.0, 0.8):                 # the 40 Hz line inside the band, then above it
            code, s = self.scale(lambda e, slow=slow: 1.35 if e.period_ms == fast else (
                slow if e.period_ms == bench.SQUARE_PERIOD_MS else 1.0))
            self.assertEqual(code, bench.EXIT_FAIL, slow)
            rule = s["failed_rule"]
            # ruling T846: 1.35 on every fast square lifts the unit values too: R44-U names it
            self.assertTrue(rule.startswith("scale: unit: E 24"), rule)
            self.assertTrue(rule.endswith("on y over the three lowest values, under 26000: more "
                                          "torque per raw unit than the scale says"), rule)
            self.assertTrue(24000 <= s["E_fast"]["y"] < 24600, s["E_fast"])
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
        # ruling T846: every fast square 1.35 times is R44-U on the re-check
        self.assertIn("ladder does not check: scale: unit: E 24", bench.ladder_word(slow_low))
        said = []
        b = bench.Bench(lambda: None, None, bench.SimClock(), None, self.tmp / "x.json", fake=True,
                        say=said.append, realtime=False)
        old = {k: v for k, v in old.items() if k not in ("E_unit", "E_unit_note", "row_max")}
        b.result = {"steps": {"scale": dict(old, passed=True)}}
        b.report("scale")
        self.assertTrue(said[0].startswith("scale: passed, found 32767, E fast y - x -, unit y - x - "
                                           "(40 Hz y "), said)
        self.assertNotIn("None", said[0])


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


ROWS = [round(s * 40.0, 6) for s in bench.SCALE_SHARES]         # the ladder's percents at the cap of 40
U_WORDS = ("scale: unit: E %d on %s over the three lowest values, under 26000: more torque per raw "
           "unit than the scale says")
# the fake's own numbers for the ruling's cases A.4, A.5 and A.7 (its reads carry a small noise)
T_A4_UNIT, T_A4_FAST = 46760, 23491
T_A4 = ("scale: the fast squares' E %d on y, under 26000, with the unit values at E %d: more torque "
        "up the ladder than its values say" % (T_A4_FAST, T_A4_UNIT))
V_A5 = "scale: at 12.0 % on y the fast square reads 1.449 times its value, over 1.4"
V_A7 = "scale: at 2.4 % on y the fast square reads 1.601 times its value, over 1.4"


def by_value(fast=None, slow=None):
    """A gain for the fake: fast[i] on the fast square of ladder value i, slow[i] on its 40 Hz
    square, 1.0 elsewhere (the period squares included)."""
    def gain(e):
        table = fast if e.period_ms == bench.FAST_PERIOD_MS else \
            slow if e.period_ms == bench.SQUARE_PERIOD_MS else None
        for i, pct in enumerate(ROWS):
            if table is not None and abs(e.magnitude - pct) < 1e-6:
                return table[i]
        return 1.0
    return gain


def built(axis, fast=None, change=None, slow=1.0):
    """One axis's ladder rows as `_scale_checks` reads them, every square reading its value as the
    scale says times fast[i] (the fast square) or `slow` (the 40 Hz square); `change` = {i: {key:
    value}} sets fields of row i's fast square."""
    from scffb.moza import FULL_TORQUE
    out = []
    for i, share in enumerate(bench.SCALE_SHARES):
        pct = bench.at(share)
        q = {"torque": pct / 100.0 * FULL_TORQUE, "torque_other": 0.0, "reads": 20, "mean": 0.0,
             "pp": 0.0, "peak": 0.0}
        f = dict(q, torque=q["torque"] * (fast[i] if fast else 1.0))
        f.update((change or {}).get(i, {}))
        out.append({"axis": axis, "share": share, "pct": pct, "raw": moza.raw("magnitude", pct),
                    "fast": f, "square": dict(q, torque=q["torque"] * slow)
                    if pct <= bench.SLOW_SQUARE_PCT else None,
                    "push": {"end": 0.01, "other": 0.0, "peak": 0.012}
                    if pct <= bench.SCALE_PUSH_PCT else None,
                    "back": True if pct <= bench.SCALE_PUSH_PCT else None})
    return out


def checked(y=None, x=None, noise=0.0005):
    """`_scale_checks` on built rows: (its words, the record)."""
    out = {"values": (y or built("y")) + (x or built("x")), "info": {}}
    return bench._scale_checks(out, noise), out


class R44Parts(Tmp):
    """Ruling T846 (task T847): R44 in four parts, U the unit values, T the line, V one value, B not
    read; `found` "not known" on any of them; the record's new keys; the closing line. The cases
    are the ruling's 2.2, A.1 to A.8 and B.1 to B.5, worked out on the ladder at the cap of 40 (Dec 14
    to 19), which is patched in: the rules do not change with the cap, but at the shipped 20 no value
    is over 25 % of torque and the cases on the top values would test nothing. The step at 20 is
    test_bench's test_1_the_ladder_at_20."""

    def setUp(self):
        super().setUp()
        at_40(self)

    def scale(self, **kw):
        b = self.bench(**kw)
        code = b.run(("scale",))
        return code, self.result()["steps"]["scale"]

    def failed(self, words, **kw):
        code, s = self.scale(**kw)
        self.assertEqual((code, s["failed_rule"], s["found"]), (bench.EXIT_FAIL, words, "not known"))
        return s

    def test_A1_every_value_strong_with_the_cap_as_the_scale_says_fails_on_U(self):
        fast = bench.FAST_PERIOD_MS
        for k, e_unit in ((1.4, 23389), (1.5, 21827)):          # review T844's case (bypass.py)
            s = self.failed(U_WORDS % (e_unit, "y"), torque_factor=k, attrs={
                "gain": lambda e, k=k: 1.0 / k if e.period_ms == fast and e.magnitude > 30 else 1.0})
            self.assertTrue(all(v > bench.E_BAND[0] for v in s["E_fast"].values()), s["E_fast"])

    def test_A2_every_value_1_27_fails_on_U_and_1_2_passes(self):
        self.failed(U_WORDS % (25776, "y"), torque_factor=1.27)
        code, s = self.scale(torque_factor=1.2)
        self.assertEqual((code, s["found"]), (bench.EXIT_OK, "32767"), s.get("failed_rule"))

    def test_A3_a_drooping_top_fails_on_U_all_the_same(self):
        top = [1.0] * 6 + [1.26 / 1.4, 1.12 / 1.4, 0.98 / 1.4]
        self.failed(U_WORDS % (23389, "y"), torque_factor=1.4, attrs={"gain": by_value(fast=top)})

    def test_A4_unit_values_that_under_read_do_not_hide_the_rest(self):
        g = [0.7] * 3 + [1.4] * 6
        s = self.failed(T_A4, attrs={"gain": by_value(fast=g, slow=g)})
        self.assertEqual((s["E_unit"]["y"], s["E_fast"]["y"]), (T_A4_UNIT, T_A4_FAST))

    def test_A5_one_value_over_1_4_fails_on_V_after_top(self):
        g = [1.0] * 9
        g[5] = 1.45                                                     # 12 % of torque
        s = self.failed(V_A5, attrs={"gain": by_value(fast=g)})
        self.assertTrue(all(32000 <= v <= 33500 for v in s["E_unit"].values()), s["E_unit"])
        self.assertTrue(all(v >= bench.E_BAND[0] for v in s["E_fast"].values()), s["E_fast"])
        g[5] = 1.35
        code, s = self.scale(attrs={"gain": by_value(fast=g)})
        self.assertEqual((code, s["found"]), (bench.EXIT_OK, "32767"), s.get("failed_rule"))
        self.assertEqual(s["row_max"]["y"]["pct"], 12.0)
        g = [1.0] * 9
        g[7] = 1.5                                  # 26.4 %, above 25: `top`'s words, as before
        code, s = self.scale(attrs={"gain": by_value(fast=g)})
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(s["failed_rule"], "top: at 26.4 % on y the fast square reads 1.5 times the "
                                           "line, over 1.4: more torque per raw unit than the scale says")

    def test_A6_the_centerings_shape_passes(self):
        # the 60 / 30 record's x ratios (ruling T846 1.1), on both axes
        g = [0.96, 0.99, 0.99, 1.13, 1.09, 1.10, 0.92, 1.13, 1.28]
        code, s = self.scale(attrs={"gain": by_value(fast=g)})
        self.assertEqual((code, s["found"]), (bench.EXIT_OK, "32767"), s.get("failed_rule"))
        for axis in bench.SCALE_AXES:
            self.assertEqual(s["row_max"][axis]["pct"], 40.0)
            self.assertAlmostEqual(s["row_max"][axis]["ratio"], 1.28, delta=0.003)

    def test_A7_one_odd_unit_value_changes_nothing(self):
        s = self.failed(V_A7, attrs={"gain": by_value(fast=[1.0, 1.6] + [1.0] * 7)})
        self.assertTrue(all(32000 <= v <= 33500 for v in s["E_unit"].values()), s["E_unit"])
        code, s = self.scale(attrs={"gain": by_value(fast=[1.0, 0.5] + [1.0] * 7)})
        self.assertEqual((code, s["found"]), (bench.EXIT_OK, "32767"), s.get("failed_rule"))

    def test_A8_the_stored_real_records_pass_by_the_four_parts(self):
        import copy
        import json
        want = {"20261214-183200": (32008, 29672), "20261214-191335": (32768, 32936),
                "20261215-072655": (32106, 33020)}
        for stamp, (uy, ux) in want.items():
            path = bench.DATA / ("bench-%s.json" % stamp)
            if not path.exists():
                self.skipTest("the real records are not on this machine (git-ignored)")
            step = copy.deepcopy(json.loads(path.read_text(encoding="utf-8"))["steps"]["scale"])
            why = bench._scale_checks(step, (step.get("rest") or {}).get("torque_noise") or 0.0)
            self.assertIsNone(why, stamp)
            self.assertEqual(step["found"], "32767", stamp)
            self.assertLessEqual(abs(step["E_unit"]["y"] - uy), 1, (stamp, step["E_unit"]))
            self.assertLessEqual(abs(step["E_unit"]["x"] - ux), 1, (stamp, step["E_unit"]))

    def test_B1_every_way_a_part_cannot_be_read_fails_with_its_words(self):
        line = "scale: not read on %s: the fast squares' line (%s)"
        unit = "scale: not read on %s: the unit values (%s)"
        low = {i: {"torque": 0.001} for i in range(3, 9)}          # under 5 x 0.0005
        cases = [
            (built("y", change=low), None,
             line % ("y", "fewer than 4 values at 5 x the torque's rest noise")),
            (built("y", change={5: {"reads": 5}}), None,
             line % ("y", "a value had fewer than 8 torque reads in its window")),
            (built("y", fast=[1.0] * 8 + [26.4 / 40 * 0.99]), None,
             line % ("y", "the square torques do not rise with the value")),
            (None, built("x", fast=[1.0] * 8 + [26.4 / 40 * 0.99]),
             line % ("x", "the square torques do not rise with the value")),
            (built("y", change={1: {"reads": 5}}), None,
             unit % ("y", "the value at 2.4 % had fewer than 8 torque reads in its window")),
            (built("y", change={0: {"torque": 0.002}}), None,
             unit % ("y", "the value at 1.6 % read under 5 x the torque's rest noise")),
            (built("y", change={0: {"torque": None}}), None,
             unit % ("y", "the value at 1.6 % had no torque")),
            (None, built("x", change={2: {"torque": 0.0}}),
             unit % ("x", "the value at 3.6 % had no torque")),
        ]
        for y, x, words in cases:
            why, out = checked(y, x)
            self.assertEqual((why, out["found"]), (words, "not known"))

    def test_B2_no_fall_back_to_the_40_hz_line(self):
        # the 40 Hz line reads the scale; the fast squares' top does not rise: B, never passed
        g = [1.0] * 8 + [26.4 / 40 * 0.99]
        s = self.failed("scale: not read on y: the fast squares' line (the square torques do not rise "
                        "with the value)", attrs={"gain": by_value(fast=g)})
        self.assertTrue(all(32500 <= v <= 33000 for v in s["E"].values()), s["E"])
        self.assertEqual(s["E_fast"], {"y": None, "x": None})
        self.assertIsNone(s["strength_scales_sdk"])
        # nor does the axes' note read the 40 Hz line when the fast one is not read (M23)
        why, out = checked(built("y", fast=g), built("x", fast=g, slow=1.4))
        self.assertEqual(out["found"], "not known")
        self.assertNotIn("both", out["E_note"])

    def test_B3_the_reviewers_two_rows_fail(self):
        fast = bench.FAST_PERIOD_MS
        self.failed("scale: not read on y: the fast squares' line (the square torques do not rise "
                    "with the value)", attrs={"gain": lambda e: 1.5 if e.period_ms == fast and
                                              abs(e.magnitude - 12.0) < 1e-6 else 1.0})
        self.failed(U_WORDS % (23389, "y"), torque_factor=1.4, attrs={
            "gain": lambda e: 26.4 / 40.0 * 0.99 if e.period_ms == fast and e.magnitude > 30 else 1.0})

    def test_B5_no_made_up_ladder_passes_with_found_not_known(self):
        rnd = random.Random(846)
        outcomes = set()
        for _ in range(400):
            ladders = []
            for axis in bench.SCALE_AXES:
                f = [rnd.choice((1.0, rnd.uniform(0.6, 1.6))) for _ in range(9)]
                ch = {}
                if rnd.random() < 0.2:
                    ch[rnd.randrange(9)] = rnd.choice(({"reads": 5}, {"torque": None},
                                                       {"torque": 0.0}, {"torque": 0.001}))
                ladders.append(built(axis, fast=f, change=ch))
            why, out = checked(*ladders)
            outcomes.add((why is None, out["found"]))
            if why is None:
                self.assertIn(out["found"], ("32767", "weaker"), out)
        self.assertNotIn((True, "not known"), outcomes)
        self.assertIn((True, "32767"), outcomes)
        self.assertIn((False, "not known"), outcomes)

    def test_found_is_not_known_on_U_T_and_V_built(self):
        for y, start in ((built("y", fast=[1.4] * 9), U_WORDS % (23393, "y")),
                         (built("y", fast=[1.0] * 7 + [1.33, 1.33]), "scale: the fast squares' E"),
                         (built("y", fast=[1.0, 1.0, 1.0, 1.45] + [1.0] * 5),
                          "scale: at 5.44 % on y the fast square reads 1.45 times its value, over 1.4")):
            why, out = checked(y)
            self.assertTrue(why.startswith(start), why)
            self.assertEqual(out["found"], "not known")
            self.assertIsNone(out["strength_scales_sdk"])

    def test_the_axes_note_reads_the_fast_lines_only(self):
        # review T844's M24: fast lines more than 25 % apart, 40 Hz lines equal: the note is there
        why, out = checked(built("y", fast=[1.2] * 9), built("x", fast=[0.95] * 9))
        self.assertIsNone(why)
        self.assertEqual(out["found"], "32767")
        self.assertEqual(out["E_note"]["both"], "the fast squares' E on the two axes differs by more "
                                                "than 25 % of the smaller")
        # 40 Hz lines apart, fast lines equal: no note
        why, out = checked(built("y"), built("x", slow=1.4))
        self.assertIsNone(why)
        self.assertLess(out["E"]["x"], 0.75 * out["E"]["y"])
        self.assertNotIn("both", out["E_note"])

    def test_the_records_new_keys_on_a_passed_fake_run(self):
        code, s = self.scale()
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        self.assertEqual(s["E_unit_note"], {"y": None, "x": None})
        for axis in bench.SCALE_AXES:
            self.assertTrue(32000 <= s["E_unit"][axis] <= 33500, s["E_unit"])
            self.assertEqual(sorted(s["row_max"][axis]), ["pct", "ratio"])
            self.assertTrue(0.95 <= s["row_max"][axis]["ratio"] <= 1.05, s["row_max"])
        self.assertEqual(checked(built("y", change={i: {"torque": None} for i in range(9)}))[1]
                         ["row_max"]["y"], None)

    def test_the_closing_line_never_prints_None(self):
        def said(rec):
            out = []
            b = bench.Bench(lambda: None, None, bench.SimClock(), None, self.tmp / "x.json",
                            fake=True, say=out.append, realtime=False)
            b.result = {"steps": {"scale": rec}}
            b.report("scale")
            return out[0]
        rec = {"passed": True, "found": "32767", "E_fast": {"y": 27999, "x": 27552},
               "E_unit": {"y": 32106, "x": 33020}, "E": {"y": 35591, "x": 21455},
               "period_ms": {"y": 100.5, "x": 101.0}}
        self.assertEqual(said(rec), "scale: passed, found 32767, E fast y 27999 x 27552, unit y 32106 "
                                    "x 33020 (40 Hz y 35591 x 21455), period y 100.5 x 101.0 ms")
        self.assertEqual(said(dict(rec, E={"y": None, "x": None})),
                         "scale: passed, found 32767, E fast y 27999 x 27552, unit y 32106 x 33020 "
                         "(40 Hz y not read x not read), period y 100.5 x 101.0 ms")
        old = {k: v for k, v in rec.items() if k != "E_unit"}
        self.assertEqual(said(old), "scale: passed, found 32767, E fast y 27999 x 27552, unit y - x - "
                                    "(40 Hz y 35591 x 21455), period y 100.5 x 101.0 ms")
        for r in (rec, dict(rec, E={"y": None, "x": None}), old):
            self.assertNotIn("None", said(r))

    def test_ladder_word_good_and_now_failing_on_U(self):
        code, s = self.scale()
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        self.assertIsNone(bench.ladder_word(s))
        strong = dict(s, values=[dict(v, fast=dict(v["fast"], torque=v["fast"]["torque"] * 1.4))
                                 for v in s["values"]])
        self.assertRegex(bench.ladder_word(strong), r"^the newest scale step's ladder does not check: "
                                                    r"scale: unit: E 23\d{3} on y over the three "
                                                    r"lowest values")
        failed = dict(strong, passed=False, failed_rule="scale: unit: E 23389 on y")
        self.assertEqual(bench.ladder_word(failed), "the newest scale step failed on its ladder")

    def test_a_period_steps_record_carries_a_found_the_gate_accepts(self):
        code, s = self.scale(out="bench-s.json")
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        b = self.bench(out="bench-p.json")
        self.assertEqual(b.run(("period",)), bench.EXIT_OK, self.said)
        p = self.result()["steps"]["scale"]
        self.assertEqual((p["passed"], p["found"], p["ladder_from"]), (True, "32767", "bench-s.json"))
        self.assertIsNone(bench.gate_word(p, None))


class SendsTheSame(Tmp):
    """T836-R8: nothing the step sends changed, at the cap of 40 the log was pinned at."""

    def setUp(self):
        super().setUp()
        at_40(self)

    def test_R8_the_scale_steps_command_log(self):
        b = self.bench()
        self.assertEqual(b.run(("scale",)), bench.EXIT_OK, self.said)
        log = [(c.t, c.method, c.args, c.outcome) for c in self.calls()]
        self.assertEqual(len(log), 53)
        self.assertEqual(hashlib.sha256(repr(log).encode()).hexdigest(), SCALE_LOG_SHA256)
        self.assertEqual(moza.FULL_SCALE["magnitude"], 32767)


if __name__ == "__main__":
    unittest.main()
