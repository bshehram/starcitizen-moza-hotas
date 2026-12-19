"""The bench at the caps that ship, and at ceilings the user has had before (40 %, and 20 %, which is
under `grip`'s own 25): what a change of the two caps must not break in the bench (ffb/CLAUDE.md,
"Changing the two caps"). Every other bench test runs at 40 % (`setUpModule` there), where its figures
were worked out by hand; here nothing is pinned but the bench's own limits, which no cap moves: a push of
11 % and a periodic of 7.5 % hands off, `effects` at 4.5 and 2.5. All on the fakes and the simulated
clock."""
import unittest

import scffb_testlib as tl          # the fence; puts ffb/ on sys.path
import test_bench as tb
import test_bench_grip as tg
import test_bench_offset as to
from scffb import bench, limits, moza

CAPS = tuple(dict.fromkeys((tl.CAP, 40.0, 20.0)))


class AtTheCaps(tb.Tmp):
    sent, scale_record = tb.LaterSteps.sent, tb.LaterSteps.scale_record

    def test_scale_passes_and_sends_shares_of_the_cap(self):
        for cap in CAPS:
            with self.subTest(cap=cap), tl.at_caps(cap):
                b = self.bench(out="bench-%g.json" % cap)
                self.assertEqual(b.run(("scale",)), bench.EXIT_OK, self.said)
                s = self.result()["steps"]["scale"]
                self.assertEqual((s["found"], s["cap_pct"], s["raw_ceiling"]),
                                 ("32767", cap, tl.raw_of(cap)))
                self.assertIsNone(bench.gate_word(s, s["info"]))
                self.assertEqual(max(tb.raw_magnitudes(self.calls())), tl.raw_of(cap))
                pct = [round(x * cap, 9) for x in bench.SCALE_SHARES]
                for axis in bench.SCALE_AXES:
                    got = [c for c in self.calls() if c.outcome == "ok" and
                           c.method in ("periodic", "constant")]
                    fast = [round(c.args[3], 9) for c in got if c.method == "periodic"
                            and c.args[2] == axis and c.args[4] == bench.FAST_PERIOD_MS]
                    push = [round(c.args[2], 9) for c in got if c.method == "constant"
                            and c.args[1] == axis]
                    self.assertEqual(fast, pct)
                    self.assertEqual(push, [x for x in pct if x <= bench.SCALE_PUSH_PCT])
                    self.assertEqual([r["pct"] > bench.SLOW_SQUARE_PCT for r in s["top"][axis]["rows"]],
                                     [True] * sum(x > bench.SLOW_SQUARE_PCT for x in pct))

    def test_the_steps_after_scale_pass_and_stay_hands_off(self):
        """`smoke` to `effects`, each in its own words: nothing over the hands-off limits, and the
        effects step's sends the same at every cap and size (4.5, the spring 2.5)."""
        for cap in CAPS:
            with self.subTest(cap=cap), tl.at_caps(cap):
                self.scale_record()
                b = self.bench(out="bench-l.json")
                steps = bench.STEPS[bench.STEPS.index("smoke"):]
                self.assertEqual(b.run(steps), bench.EXIT_OK, self.said)
                sent = self.sent()
                self.assertLessEqual(max(abs(c.args[2]) for c in sent if c.method == "constant"), 11.0)
                self.assertLessEqual(max(c.args[3] for c in sent if c.method == "periodic"), 7.5)
                for step, r in self.result()["steps"].items():
                    self.assertFalse(r.get("failed"), step)

    def test_effects_sends_4_5_and_2_5_whatever_the_size(self):
        self.assertAlmostEqual(bench.EFFECTS_SIZE, 4.5)
        self.assertAlmostEqual(limits.SIZE_PCT * bench.EFFECTS_MASTER / 100, 4.5)
        self.assertAlmostEqual(bench.effects_spring(), min(2.5, 25.0 * bench.EFFECTS_MASTER / 100))
        self.assertLessEqual(bench.EFFECTS_COEF, 15.0)


class GripAtTheCaps(tg.Grip):
    def test_grip_finds_the_unit_under_its_own_cap_and_the_ceiling(self):
        for cap in CAPS:
            with self.subTest(cap=cap), tl.at_caps(cap):
                self.record("bench-scale.json", tb.passed())
                code, step = self.grip(record=False)
                self.assertEqual(code, bench.EXIT_OK, self.said)
                self.assertEqual((step["found"], step["passed"]), ("32767", True))
                top = max(r for r in (bench.GRIP_A_SAT_RAW,) + bench.GRIP_SAT_UP_RAW
                          if r <= min(8192, tl.raw_of(cap)))
                self.assertEqual((step["sat_raw_max"], bench.grip_largest_raw()), (top, top))
                self.assertLessEqual(top * 100 / 32767, cap)


class OffsetAtTheCaps(to.Offset):
    def test_offset_runs_with_every_level_the_benchs_ceiling_lets_through(self):
        for cap in CAPS:
            with self.subTest(cap=cap), tl.at_caps(cap):
                self.assertEqual(bench.offset_sat_up(), tuple(
                    r for r in bench.OFFSET_SAT_UP_RAW if r <= min(8192, tl.raw_of(cap))))
                self.record("bench-scale.json", tb.passed())
                code, step = self.offset(record=False)
                self.assertEqual(code, bench.EXIT_OK, self.said)
                self.assertEqual(step["found"], "32767")


class ShippedLimits(unittest.TestCase):
    def test_at_caps_sets_what_the_code_works_out_itself(self):
        """The helper's own formulas against the shipped constants: at the shipped caps it changes
        nothing."""
        names = ((limits, "HARD_CAP_PCT"), (limits, "SPRING_CAP_PCT"), (moza, "RAW_CEILING"),
                 (moza, "SATURATION_CEILING"), (moza, "BENCH_SATURATION_CEILING"),
                 (bench, "GRIP_CAP_PCT"), (bench, "GRIP_PRED_MAX"), (bench, "GRIP_TRIP_PCT"),
                 (bench, "DAMPER_PUSH"))
        shipped = [getattr(m, n) for m, n in names]
        with tl.at_caps(tl.CAP):
            for (m, n), value in zip(names, shipped):
                self.assertAlmostEqual(getattr(m, n), value, places=9, msg=n)


if __name__ == "__main__":
    unittest.main()
