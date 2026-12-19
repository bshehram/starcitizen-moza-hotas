"""The hands-off bench step `coef` (plan 13.22.8, stage G-A part 2, T770): R121, R119's `coef`
lines, R113 and R125 for `coef`. Fakes only: no test touches the device (the fence)."""

import argparse
import io
import json
import math
import subprocess
import sys
import unittest
from unittest import mock

import scffb_testlib as tl          # the fence; puts ffb/ on sys.path
from scffb import bench, limits
from test_bench import PASSED, Tmp


def setUpModule():
    """The bench's tests run at a ceiling of 40 %, whatever the shipped one is: their figures were worked
    out by hand there. The bench at the shipped ceiling is test_bench_caps.py."""
    tl.module_at(40)


EFFECT_CALLS = ("spring_raw", "spring", "periodic", "constant", "damper", "stop", "stop_all")


class Coef(Tmp):
    def coef(self, record=True, swing=None, **stick):
        """A fake `coef` run on the simulated clock: (exit code, the stored step or None). The stick
        has H3's slopes (COEF_FAKE_K) unless `stick` sets another; `stick` sets SimStick knobs;
        `swing` = (spring axis, swing axis, amplitude, lowest raw coefficient), see `swing_under`."""
        if record:
            self.record("bench-scale.json", PASSED)
        b = self.bench(out="bench-c.json")
        self.stick.spring_k = bench.COEF_FAKE_K
        for name, value in stick.items():
            setattr(self.stick, name, value)
        if swing is not None:
            self.swing_under(*swing)
        code = b.run(("coef",))
        return code, self.result()["steps"].get("coef")

    def swing_under(self, spring_axis, swing_axis, amplitude, from_raw):
        """The stick swings `amplitude` (a fraction of travel) on `swing_axis`, period WOBBLE_S,
        while a raw spring of at least `from_raw` lives on `spring_axis`. SimStick's own `wobble`
        swings only the spring's own axis; this may swing the other one."""
        stick, poll = self.stick, self.stick.poll

        def swung():
            s = poll()
            if s is None or stick.fake is None or not stick.fake.opened:
                return s
            t, x, y = s
            for e in stick.fake.live(t).values():
                if e.kind == "spring_raw" and e.axis == spring_axis and e.coefficient >= from_raw:
                    w = amplitude * math.sin(2 * math.pi * (t - e.start) / stick.WOBBLE_S)
                    return (t, x + w, y) if swing_axis == "x" else (t, x, y + w)
            return s
        stick.poll = swung

    def sent(self, *methods):
        return [c for c in self.calls() if c.method in (methods or EFFECT_CALLS)
                and c.outcome == "ok"]

    def raw_springs(self):
        return [c for c in self.sent("spring_raw")]


class ByName(Coef):
    def test_R113_coef_runs_only_by_name(self):
        self.assertNotIn("coef", bench.STEPS)
        self.assertIn("coef", bench.EXTRA_STEPS)
        seen = []
        with mock.patch.object(bench.Bench, "run", lambda self, steps: seen.append(steps) or 0):
            for step, start in ((None, None), (None, "smoke"), ("coef", None)):
                args = argparse.Namespace(child=None, fake=True, step=step, from_step=start,
                                          judge=None, out=str(self.tmp / "b.json"))
                bench.cmd_bench(args)
        self.assertNotIn("coef", seen[0])
        self.assertNotIn("coef", seen[1])
        self.assertEqual(tuple(seen[2]), ("coef",))
        parser = argparse.ArgumentParser()
        bench.register(parser.add_subparsers())
        with self.assertRaises(SystemExit):
            with mock.patch("sys.stderr", io.StringIO()):
                parser.parse_args(["bench", "--from", "coef"])

    def test_R113_no_passed_scale_record_exits_7_with_nothing_sent(self):
        code, step = self.coef(record=False)
        self.assertEqual(code, bench.EXIT_GATE)
        self.assertIsNone(step)
        self.assertEqual(self.sent(), [])


class Run(Coef):
    def test_R121_a_straight_line_reads_linear(self):
        code, step = self.coef()
        self.assertEqual(code, bench.EXIT_OK, self.said)
        self.assertEqual(step["failed"], [])
        self.assertEqual(step["word"], "linear")
        for axis in ("y", "x"):
            self.assertAlmostEqual(step["ratio_20"][axis], 2.0, delta=0.4)     # within a fifth
            self.assertAlmostEqual(step["ratio_32"][axis], 3.2767, delta=3.2767 / 5)
            self.assertEqual(sorted(step["slopes"][axis]), ["10000", "20000", "32767"])
            # the order of plan 13.22.8: baselines, then for each coefficient its rest proof first
            runs = [(r["run"], r.get("coefficient")) for r in step["rows"] if r["axis"] == axis]
            self.assertEqual(runs, [("baseline", None)] * 4 + [
                x for c in bench.COEF_RAWS for x in (("rest", c), ("spring", c), ("spring", c))])
            plays = sum(len(r["plays"]) if r["run"] != "rest" else 1
                        for r in step["rows"] if r["axis"] == axis)
            self.assertEqual(plays, 53)
            self.assertTrue(all(q["return"]["back"] for r in step["rows"] for q in
                                r.get("plays", [])))
        springs = self.raw_springs()
        self.assertEqual([c.args[1] for c in springs], ["y"] * 33 + ["x"] * 33)
        self.assertEqual([c.args[2] for c in springs[:33]],
                         [c for c in bench.COEF_RAWS for _ in range(11)])        # lowest first
        self.assertEqual({(c.args[0], c.args[3], c.args[4]) for c in springs},
                         {(bench.SLOT_SPRING, bench.COEF_SATURATION_RAW, limits.MAX_LIFE_MS)})
        # the rest proof: the first spring of each coefficient has no push while it lives
        pushes = [c.t for c in self.sent("constant")]
        for c in bench.COEF_RAWS:
            for axis in ("y", "x"):
                first = next(s for s in springs if s.args[2] == c and s.args[1] == axis)
                self.assertFalse([t for t in pushes
                                  if first.t <= t < first.t + limits.MAX_LIFE_MS / 1000.0])
                proof = next(r for r in step["rows"] if r["run"] == "rest" and r["axis"] == axis
                             and r["coefficient"] == c)
                self.assertTrue(proof["rested"])
                self.assertLessEqual(max(proof["pp_pct"].values()), bench.COEF_REST_PP)
        # every push is SPRING_PUSHES or SPRING_BASELINES' size, 300 ms
        self.assertEqual({c.args[2] for c in self.sent("constant")} - {
            bench.push_size(p) for p in set(bench.SPRING_BASELINES) | set(bench.SPRING_PUSHES)},
            set())

    def test_R121_a_base_that_takes_nothing_above_raw_10000_reads_clamped(self):
        code, step = self.coef(coef_top=10000)
        self.assertEqual(code, bench.EXIT_OK, self.said)
        self.assertEqual(step["word"], "clamped")
        for axis in ("y", "x"):
            self.assertAlmostEqual(step["ratio_20"][axis], 1.0, delta=0.05)
            self.assertAlmostEqual(step["ratio_32"][axis], 1.0, delta=0.05)

    def test_R121_a_stick_that_swings_under_raw_32767_fails_the_rest_proof(self):
        code, step = self.coef(wobble=lambda c: 0.005 if c >= 32767 else 0.0)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(step["failed"], ["the stick did not rest under a coefficient of raw 32767"])
        self.assertIsNone(step["word"])
        proof = step["rows"][-1]
        self.assertEqual((proof["run"], proof["axis"], proof["coefficient"], proof["rested"]),
                         ("rest", "y", 32767, False))
        self.assertGreater(max(proof["pp_pct"].values()), bench.COEF_REST_PP)
        top = [c for c in self.raw_springs() if c.args[2] == 32767]
        self.assertEqual(len(top), 1)                       # the proof's own, and nothing after it
        self.assertEqual([c for c in self.sent("constant") if c.t > top[0].t], [])
        self.assertEqual([r for r in step["rows"] if r["axis"] == "x"], [])

    def test_R121_nothing_larger_after_a_failed_rest_proof(self):
        code, step = self.coef(wobble=lambda c: 0.005 if c >= 20000 else 0.0)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(step["failed"], ["the stick did not rest under a coefficient of raw 20000"])
        self.assertEqual([c.args[2] for c in self.raw_springs()], [10000] * 11 + [20000])

    # plan 13.22.8 step 2: the rest proof's peak to peak "must stay at or under COEF_REST_PP (0.2 %
    # of travel) on both axes" (review T773 F1, F3)
    def test_R121_the_rest_proof_reads_the_other_axis_too(self):
        # a spring on y that makes x swing (0.8 % of travel peak to peak): y itself rests
        code, step = self.coef(swing=("y", "x", 0.004, 20000))
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(step["failed"], ["the stick did not rest under a coefficient of raw 20000"])
        proof = step["rows"][-1]
        self.assertEqual((proof["run"], proof["axis"], proof["coefficient"], proof["rested"]),
                         ("rest", "y", 20000, False))
        self.assertLessEqual(proof["pp_pct"]["y"], 0.2)
        self.assertGreater(proof["pp_pct"]["x"], 0.2)
        self.assertEqual([c.args[2] for c in self.raw_springs()], [10000] * 11 + [20000])
        self.assertEqual([r for r in step["rows"] if r["axis"] == "x"], [])

    def test_R121_the_rest_proof_reads_x_under_a_spring_on_x(self):
        # y passes whole; x swings under its own spring of raw 20,000: x fails there
        code, step = self.coef(swing=("x", "x", 0.004, 20000))
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(step["failed"], ["the stick did not rest under a coefficient of raw 20000"])
        proof = step["rows"][-1]
        self.assertEqual((proof["run"], proof["axis"], proof["coefficient"], proof["rested"]),
                         ("rest", "x", 20000, False))
        self.assertLessEqual(proof["pp_pct"]["y"], 0.2)
        self.assertGreater(proof["pp_pct"]["x"], 0.2)
        self.assertTrue(all(r["rested"] for r in step["rows"] if r["run"] == "rest"
                            and r["axis"] == "y"))
        springs = [(c.args[1], c.args[2]) for c in self.raw_springs()]
        self.assertEqual(springs, [("y", c) for c in bench.COEF_RAWS for _ in range(11)]
                         + [("x", 10000)] * 11 + [("x", 20000)])
        self.assertNotIn(("x", 32767), springs)
        top = self.raw_springs()[-1]
        self.assertEqual([c for c in self.sent("constant") if c.t > top.t], [])

    def test_R121_the_rest_proof_bound_is_0_2_pct_of_travel(self):
        # the plan's literal: a swing measured just under 0.2 % rests (raw 10,000), one just over
        # it fails (raw 20,000); amplitudes 0.08 % and 0.085 % of travel, the fake's noise on top
        code, step = self.coef(wobble=lambda c: {10000: 0.0008, 20000: 0.00085}.get(c, 0.0))
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(step["failed"], ["the stick did not rest under a coefficient of raw 20000"])
        under, over = [r for r in step["rows"] if r["run"] == "rest"]
        self.assertEqual((under["axis"], under["coefficient"], under["rested"]), ("y", 10000, True))
        self.assertEqual((over["axis"], over["coefficient"], over["rested"]), ("y", 20000, False))
        self.assertTrue(0.19 <= under["pp_pct"]["y"] <= 0.2, under["pp_pct"])
        self.assertTrue(0.2 < over["pp_pct"]["y"] <= 0.21, over["pp_pct"])
        self.assertLessEqual(max(under["pp_pct"]["x"], over["pp_pct"]["x"]), 0.05)
        self.assertEqual([r["run"] for r in step["rows"] if r.get("coefficient") == 10000],
                         ["rest", "spring", "spring"])          # a proof that rests goes on

    def test_R121_the_saturation_is_raw_2500(self):
        # plan 13.22.8 and G10: "a spring at raw saturation 2,500", the literal, on every raw spring
        code, step = self.coef()
        self.assertEqual(code, bench.EXIT_OK, self.said)
        springs = self.raw_springs()
        self.assertEqual(len(springs), 66)
        self.assertEqual({c.args[3] for c in springs}, {2500})
        self.assertEqual(step["saturation_raw"], 2500)
        self.assertEqual({r["saturation"] for r in step["rows"] if r["run"] == "spring"}, {2500})

    def test_R121_the_rest_proof_waits_for_a_still_stick(self):
        # plan 13.22.8 step 2: "the stick still, then the spring alone". In the step every proof
        # follows a return that waited for the same stillness (`wait_back`), so a run cannot show
        # this wait; the test holds `_coef_rest` to it for any caller (review T773 F4)
        b = self.bench()
        b.open()
        b.rest()
        stick, poll, settled = self.stick, self.stick.poll, b.clock() + 1.0

        def settling():                 # 0.6 % of travel peak to peak on y for 1 s, then still
            s = poll()
            if s is None or s[0] >= settled:
                return s
            return s[0], s[1], s[2] + 0.003 * math.sin(2 * math.pi * s[0] / stick.WOBBLE_S)
        stick.poll = settling
        proof = b._coef_rest("y", 10000)
        springs = self.raw_springs()
        self.assertEqual(len(springs), 1)
        self.assertGreaterEqual(springs[0].t, settled)
        self.assertEqual((proof["axis"], proof["coefficient"], proof["rested"]), ("y", 10000, True))
        self.assertLessEqual(max(proof["pp_pct"].values()), 0.2)

    def test_R121_a_return_that_is_not_back_fails(self):
        def park(left):                 # the stick stays 2 % out after a push under raw 20,000
            last = [c for c in self.sent("spring_raw")]
            return 0.02 if last and last[-1].args[2] == 20000 else 0.0
        code, step = self.coef(park=park)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(len(step["failed"]), 1)
        self.assertIn("did not come back", step["failed"][0])
        self.assertIn("coef, y, a push of 7.5 % with a coefficient of raw 20000", step["failed"][0])
        self.assertIsNone(step["word"])
        self.assertNotIn(32767, [c.args[2] for c in self.raw_springs()])

    def test_the_spring_guard(self):
        """The median's line (1.1 x and 0.2 % of travel): a spring that pushes away a little,
        under the single play's line (ruling T831 BL6), fails after all its plays."""
        code, step = self.coef(spring_unit=None, spring_gain=-0.15)    # pushes away from the center
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(step["failed"], ["the spring pushed away from the center on y"])
        last = step["rows"][-1]
        self.assertEqual(len(last["plays"]), bench.COEF_REPEATS)
        base = next(r["d"] for r in step["rows"] if r["run"] == "baseline"
                    and r["push"] == last["push"] and r["axis"] == last["axis"])
        self.assertFalse(any(bench._guard_away(q["end_pct"], base, bench.GUARD_PLAY_TIMES,
                                               bench.GUARD_PLAY_FLOOR) for q in last["plays"]))
        self.assertTrue(bench._guard_away(last["d"], base))

    def test_BL6_a_spring_that_pushes_away_hard_stops_at_its_first_play(self):
        """Ruling T831 BL6: one play over 1.25 x its baseline and 0.5 % of travel more fails the
        step at once: two raw springs at that coefficient (the rest proof's and the one play's),
        then nothing but the return and stop_all. Break: the per-play check taken out (the row then
        plays COEF_REPEATS times)."""
        code, step = self.coef(spring_unit=None, spring_gain=-1.0)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(len(step["failed"]), 1)
        self.assertTrue(step["failed"][0].startswith(
            "the spring pushed away from the center on y (one play:"), step["failed"])
        last = step["rows"][-1]
        self.assertEqual((last["run"], last["d"], len(last["plays"])), ("spring", None, 1))
        c = last["coefficient"]
        springs = [x for x in self.raw_springs() if x.args[2] == c]
        self.assertEqual(len(springs), 2)
        sent = self.sent()
        after = sent[sent.index(springs[-1]) + 1:]
        self.assertEqual([x.method for x in after if x.method != "constant"], ["stop_all"])
        self.assertEqual(len([x for x in after if x.method == "constant"]), 1)  # the play's push

    def test_a_refused_coefficient_sends_nothing(self):
        with mock.patch.object(bench, "COEF_RAWS", (10000, 20000, 32768)):
            code, step = self.coef()
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(self.sent(), [])


def made_rows(slopes, axes=("y", "x"), d_round=3):
    """Rows as the step stores them, for a spring whose slope at each raw coefficient is given:
    baselines on a straight line from 0 (5 % of torque per percent of travel), and under the push
    of 11 % the place where T = slope x d."""
    rows = []
    for axis in axes:
        for p in bench.SPRING_BASELINES:
            rows.append({"axis": axis, "run": "baseline", "push": p, "coefficient": None,
                         "d": round(p / 5.0, d_round), "plays": []})
        for c, s in zip(bench.COEF_RAWS, slopes):
            rows.append({"axis": axis, "run": "rest", "coefficient": c,
                         "pp_pct": {"y": 0.04, "x": 0.05}, "n": 500, "rested": True})
            for p in bench.SPRING_PUSHES:
                rows.append({"axis": axis, "run": "spring", "push": p, "coefficient": c,
                             "saturation": 2500, "d": round(p / (s + 5.0), d_round), "plays": [],
                             "T": None, "T_at_least": None})
    return rows


class Read(unittest.TestCase):
    def test_R121_the_word(self):
        for slopes, word in (((0.5, 1.0, 1.64), "linear"),
                             ((0.5, 0.65, 1.1), "linear"),          # 1.3 and 2.2: at the marks
                             ((0.5, 0.64, 1.64), "not clear"),      # ratio_20 1.28
                             ((0.5, 1.0, 1.09), "not clear"),       # ratio_32 2.18
                             ((0.5, 0.5, 0.5), "clamped"),
                             ((0.5, 0.75, 0.75), "clamped"),        # 1.5: at the mark
                             ((0.5, 0.76, 0.75), "not clear"),
                             ((0.5, 0.6, 1.2), "not clear")):
            with self.subTest(slopes):
                r = bench.coef_read(made_rows(slopes))
                self.assertEqual(r["word"], word, r)

    def test_R121_both_axes_are_needed(self):
        r = bench.coef_read(made_rows((0.5, 1.0, 1.64), axes=("y",)))
        self.assertEqual((r["ratio_32"]["y"], r["ratio_32"]["x"], r["word"]),
                         (3.28, None, "not clear"))
        rows = made_rows((0.5, 1.0, 1.64))
        for row in rows:                # under SPRING_NEAR: only "at least", so no slope
            if row["run"] == "spring" and row["coefficient"] == 10000 and row["axis"] == "x":
                row["d"] = 0.2
        r = bench.coef_read(rows)
        self.assertEqual((r["slopes"]["x"].get("10000"), r["ratio_20"]["x"], r["word"]),
                         (None, None, "not clear"))
        self.assertIsNotNone(next(q for q in rows if q["axis"] == "x" and q["run"] == "spring"
                                  and q["coefficient"] == 10000)["T_at_least"])

    def test_the_slope_is_T_over_d_under_the_larger_push(self):
        r = bench.coef_read(made_rows((0.5, 1.0, 1.64), d_round=6))
        self.assertEqual(r["slopes"]["y"], {"10000": 0.5, "20000": 1.0, "32767": 1.64})
        self.assertEqual((r["ratio_20"]["y"], r["ratio_32"]["y"]), (2.0, 3.28))


class Judge(Coef):
    def judge(self, step, extra=None):
        path = self.tmp / "bench-j.json"
        steps = {"coef": step}
        steps.update(extra or {})
        path.write_text(json.dumps({"steps": steps}), encoding="utf-8")
        lines = []
        return bench.judge(str(path), say=lines.append), lines

    def test_R119_the_lines_word_for_word(self):
        rows = made_rows((0.5, 1.0, 1.64), d_round=6)
        rows[4]["pp_pct"]["x"] = 0.31
        rows[4]["rested"] = False
        code, lines = self.judge({"rows": rows})
        self.assertEqual(code, bench.EXIT_OK)
        self.assertEqual(lines, [
            "coef, y: slope 0.5 at raw 10000, 1.0 at raw 20000, 1.64 at raw 32767; ratio 2.0 at raw "
            "20000, 3.28 at raw 32767; rest 0.31 at raw 10000 (moved), 0.05 at raw 20000, 0.05 at "
            "raw 32767",
            "coef, x: slope 0.5 at raw 10000, 1.0 at raw 20000, 1.64 at raw 32767; ratio 2.0 at raw "
            "20000, 3.28 at raw 32767; rest 0.05 at raw 10000, 0.05 at raw 20000, 0.05 at raw "
            "32767",
            "coef: linear"])

    def test_BL5_a_stored_failure_is_printed_in_place_of_the_word(self):
        """Ruling T831 BL5: a stored `coef` step whose `failed` is not empty ends with
        "coef: failed (...)", its texts joined by "; ", after the same axis lines; the exit code
        does not move. Break: the branch taken out of judge_coef (the line reads "coef: linear")."""
        rows = made_rows((0.5, 1.0, 1.64), d_round=6)
        _, unfailed = self.judge({"rows": rows})
        one = ["the stick did not rest under a coefficient of raw 20000"]
        code, lines = self.judge({"rows": rows, "failed": one})
        self.assertEqual(code, bench.EXIT_OK)
        self.assertEqual(lines, unfailed[:-1] + [
            "coef: failed (the stick did not rest under a coefficient of raw 20000)"])
        lines = []
        self.assertTrue(bench.judge_coef({"rows": rows, "failed": one + ["a second"]},
                                         say=lines.append))
        self.assertEqual(lines[-1], "coef: failed (the stick did not rest under a coefficient of "
                                    "raw 20000; a second)")
        for failed in ([], None, "a text", {"a": 1}):        # nothing stored: the word, as on main
            with self.subTest(failed=failed):
                self.assertEqual(self.judge({"rows": rows, "failed": failed})[1], unfailed)
        self.assertEqual(unfailed[-1], "coef: linear")

    def test_BL5_a_live_failed_coef_judged_again_says_failed(self):
        code, step = self.coef(spring_unit=None, spring_gain=-0.15)
        self.assertEqual(code, bench.EXIT_FAIL)
        lines = []
        self.assertTrue(bench.judge_coef(step, say=lines.append))
        self.assertEqual(lines[-1], "coef: failed (the spring pushed away from the center on y)")

    def test_R119_a_coef_that_cannot_be_read_exits_2_and_plays_keep_their_code(self):
        rows = made_rows((0.5, 1.0, 1.64))
        del rows[0]["push"]
        code, lines = self.judge({"rows": rows})
        self.assertEqual((code, len(lines)), (bench.EXIT_USAGE, 1))
        self.assertTrue(lines[0].startswith("coef: cannot be judged"))
        play = {"rows": [{"name": "boost", "trace": [[0, 0.0]], "rest": 0.0, "axis": "y",
                          "bench_size": 7.5, "period_ms": 50, "duration_ms": 500}]}
        with mock.patch.object(bench, "_play_proof", return_value={"failed": []}):
            code, lines = self.judge({"rows": rows}, {"periodic": play})
        self.assertEqual(code, bench.EXIT_OK)
        with mock.patch.object(bench, "_play_proof", return_value={"failed": ["too few flips"]}):
            code, lines = self.judge({"rows": made_rows((0.5, 1.0, 1.64))}, {"periodic": play})
        self.assertEqual(code, bench.EXIT_FAIL)
        code, lines = self.judge({"rows": None})
        self.assertEqual((code, lines), (bench.EXIT_USAGE, ["coef: cannot be judged (TypeError)"]))

    def test_R119_the_live_record_read_again_equals_its_result(self):
        code, step = self.coef()
        self.assertEqual(code, bench.EXIT_OK, self.said)
        again = bench.coef_read([dict(r) for r in step["rows"]])
        for key in ("slopes", "ratio_20", "ratio_32", "word"):
            self.assertEqual(again[key], step[key], key)
        lines = []
        self.assertTrue(bench.judge_coef(step, say=lines.append))
        self.assertEqual(lines[-1], "coef: linear")


class Command(Tmp):
    def test_R125_the_fake_command_with_stdin_closed(self):
        self.record("bench-scale.json", PASSED)
        out = self.tmp / "bench-c.json"
        p = subprocess.run([sys.executable, str(bench.ENTRY), "bench", "--step", "coef", "--fake",
                            "--out", str(out)], stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("bench: done, results in bench-c.json", p.stdout)
        step = json.loads(out.read_text(encoding="utf-8"))["steps"]["coef"]
        self.assertEqual(step["word"], "linear")
        j = subprocess.run([sys.executable, str(bench.ENTRY), "bench", "--judge", str(out)],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(j.returncode, 0, j.stdout + j.stderr)
        self.assertEqual(j.stdout.splitlines()[-1], "coef: linear")


if __name__ == "__main__":
    unittest.main()
