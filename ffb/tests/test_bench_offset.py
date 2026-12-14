"""The hands-off bench step `offset` (plan 13.23, stage G-O, T776): R130 to R136, and the fix round
of review T777 (plan 13.23.13, T778): R138 (the late-pull stop), R139 (a reading that under-reads),
the rulings' tests (F3) and the judge's words for a malformed record (F5). Fakes only: no test
touches the device (the fence). The fake's spring with a moved center is `bench.OffsetSpring` on
FakeBenchBase's `offset`; its `log` is the fake's own account of every pull it gave (R132)."""

import argparse
import copy
import io
import json
import subprocess
import sys
import unittest
from unittest import mock

import scffb_testlib as tl  # noqa: F401  (the fence; puts ffb/ on sys.path)
from scffb import bench
from test_bench import PASSED, Tmp

EFFECT_CALLS = ("spring_raw", "spring", "periodic", "constant", "damper", "stop", "stop_all")
NOISE = 0.1         # percent of torque: more than the fake reading's own noise (0.06)
_RUNS = {}          # (unit, slope, factor): the stored step of a clean run, made once


class UnderRead(bench.OffsetSpring):
    """Review T777's fake (R139): the reading shows `seen` of the spring's true pull while the stick
    moves by all of it. `log` keeps the true pull (OffsetSpring.pull writes it before the cut)."""
    seen = 2.0 / 3.0

    def pull(self, fake, axis, t, log=True):
        p = super().pull(fake, axis, t, log=log)
        return p * self.seen if log else p


class Offset(Tmp):
    def offset(self, record=True, unit=32767, slope=0.6, factor=1.0, stick=None, read_s=0.0,
               cls=bench.OffsetSpring, cancel=True, lag_all=0.0, **knobs):
        """A fake `offset` run on the simulated clock: (exit code, the stored step or None). The
        fake's spring: `cls`(unit, slopes `slope` on both axes, `factor`) with `knobs`; `stick`
        sets SimStick knobs; `read_s` is what a torque read costs (the base's about 17.7 ms);
        `cancel` (the base's stop_cancels) and `lag_all` (its lag_s on every effect), plan
        13.23.14."""
        if record:
            self.record("bench-scale.json", PASSED)
        self.spring = cls(unit=unit, k={"y": slope, "x": slope}, factor=factor)
        for name, value in knobs.items():
            setattr(self.spring, name, value)
        b = self.bench(out="bench-o.json", attrs={"offset": self.spring, "stop_cancels": cancel,
                                                   "lag_s": lag_all}, read_s=read_s)
        for name, value in (stick or {}).items():
            setattr(self.stick, name, value)
        code = b.run(("offset",))
        return code, self.result()["steps"].get("offset")

    def clean(self, unit=32767, slope=0.6, factor=1.0):
        key = (unit, slope, factor)
        if key not in _RUNS:
            code, step = self.offset(unit=unit, slope=slope, factor=factor)
            _RUNS[key] = (code, step, max([abs(p) for _, _, p in self.spring.log] or [0.0]),
                          [c for c in self.sent("spring_raw")])
        return _RUNS[key]

    def sent(self, *methods):
        return [c for c in self.calls() if c.method in (methods or EFFECT_CALLS)
                and c.outcome == "ok"]

    def assert_stop_all_next(self, after):
        """The command after the last of `after` (methods) is stop_all."""
        sent = self.sent()
        last = max(i for i, c in enumerate(sent) if c.method in after)
        self.assertEqual(sent[last + 1].method, "stop_all", [c.method for c in sent[last:]])


class ByName(Offset):
    def test_R130_offset_runs_only_by_name(self):
        self.assertNotIn("offset", bench.STEPS)
        self.assertIn("offset", bench.EXTRA_STEPS)
        seen = []
        with mock.patch.object(bench.Bench, "run", lambda self, steps: seen.append(steps) or 0):
            for step, start in ((None, None), (None, "smoke"), ("offset", None)):
                args = argparse.Namespace(child=None, fake=True, step=step, from_step=start,
                                          judge=None, out=str(self.tmp / "b.json"))
                bench.cmd_bench(args)
        self.assertNotIn("offset", seen[0])
        self.assertNotIn("offset", seen[1])
        self.assertEqual(tuple(seen[2]), ("offset",))
        parser = argparse.ArgumentParser()
        bench.register(parser.add_subparsers())
        with self.assertRaises(SystemExit):
            with mock.patch("sys.stderr", io.StringIO()):
                parser.parse_args(["bench", "--from", "offset"])

    def test_R130_no_passed_scale_record_exits_7_with_nothing_sent(self):
        code, step = self.offset(record=False)
        self.assertEqual(code, bench.EXIT_GATE)
        self.assertIsNone(step)
        self.assertEqual(self.sent(), [])


class Ladder(Offset):
    # plan 13.23.14 (R145): phase C's largest raw saturation by unit (was 2,500 at 4000 and 10000)
    TOP = {4000: 300, 10000: 1000, 32767: 3277, 65535: 7209}

    def test_R132_the_pull_stays_under_the_line_and_the_largest_saturations(self):
        for unit in (4000, 10000, 32767, 65535):
            for slope in (0.6, 1.2):
                code, step, most, springs = self.clean(unit, slope)
                with self.subTest(unit=unit, slope=slope):
                    self.assertLessEqual(most, bench.OFFSET_PRED_MAX + NOISE)
                    self.assertEqual(max(c.args[3] for c in springs), self.TOP[unit])
                    self.assertTrue(all(s["a_end"] != "no signal" for s in step["sides"]))
                    self.assertEqual(len(step["sides"]), 4)
                    first = springs[0]
                    self.assertEqual(first.args[2:5], (100, bench.OFFSET_A_SAT_RAW,
                                                       bench.OFFSET_PLAY_MS))
                    self.assertEqual(abs(first.args[5]), bench.OFFSET_CENTER_RAW)

    def test_R132_a_center_whose_end_is_3_28_travels_stays_under_the_line(self):
        for unit in (4000, 32767):
            for slope in (0.06, 0.6, 1.2, 2.5):
                code, step, most, springs = self.clean(unit, slope, 3.28)
                with self.subTest(unit=unit, slope=slope):
                    self.assertLessEqual(most, bench.OFFSET_PRED_MAX + NOISE)
                    self.assertEqual(step["stopped"], None)

    def test_R140_every_level_is_one_of_the_three_kinds(self):
        code, step, _, _ = self.clean(10000, 1.2)
        for s in step["sides"]:
            for lv in s["levels"]:
                with self.subTest(side=s["side"], phase=lv["phase"], c=lv["raw_c"], s=lv["raw_s"]):
                    self.assertIn(lv["kind"], (1, 2, 3))
                    if lv["phase"] in ("A", "B"):
                        self.assertEqual(lv["kind"], 1)
                    if lv["phase"] == "C":
                        self.assertLessEqual(lv["pred"], bench.OFFSET_PRED_MAX)
            a = [lv for lv in s["levels"] if lv["phase"] == "A"]
            self.assertTrue(all(lv["raw_s"] == bench.OFFSET_A_SAT_RAW for lv in a))
            self.assertEqual(s["a_end"], "top")

    def test_R140_phase_A_and_B_are_kind_1_by_their_constants(self):
        for c in bench.OFFSET_COEF_RAWS:
            for raw_s in (bench.OFFSET_A_SAT_RAW,) + bench.OFFSET_SAT_LOW_RAW:
                self.assertLessEqual(bench.offset_bound(c, raw_s), bench.OFFSET_PRED_MAX)
        self.assertEqual(bench.offset_bound(32767, 200), 10.0)
        self.assertAlmostEqual(bench.offset_bound(100, 7209), 4.1)
        self.assertFalse(hasattr(bench, "OFFSET_BLIND_RAW"))
        self.assertFalse(hasattr(bench, "offset_rule"))

    def test_R132_a_play_read_over_16_5_trips_the_step(self):
        # outside the envelope (unit 1000 < OFFSET_ENV_UNIT_MIN): 20 % at the first level
        code, step = self.offset(unit=1000, slope=40.0)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(step["stopped"], "tripped")
        self.assertEqual(len(self.sent("spring_raw")), 1)
        self.assert_stop_all_next(("spring_raw",))

    def test_R132_noisy_null_plays_send_no_spring(self):
        real = bench.FakeBenchBase.torque_xy

        def noisy(b):
            x, y = real(b)
            n = 0.0015 * ((b.clock() * 1000.0) % 7 - 3) / 3.0     # 0.18 % of torque each way
            return x + n, y + n
        with mock.patch.object(bench.FakeBenchBase, "torque_xy", noisy):
            code, step = self.offset()
        self.assertEqual(step["stopped"], "noisy")
        self.assertEqual(self.sent("spring_raw"), [])
        self.assertEqual(code, bench.EXIT_FAIL)


class Words(Offset):
    def test_R133_a_base_that_ignores_the_center_reads_void(self):
        code, step = self.offset(ignore=True)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertTrue(step["void"])
        self.assertEqual(step["why"], "no signal")
        for s in step["sides"]:        # plan 13.23.14: phase A climbs its whole ladder, all kind 1
            self.assertEqual(s["a_end"], "no signal")
            self.assertEqual([lv["raw_c"] for lv in s["levels"]], list(bench.OFFSET_COEF_RAWS))
            self.assertTrue(all(lv["phase"] == "A" and lv["kind"] == 1 for lv in s["levels"]))
            self.assertEqual(s["echo"], [])

    def test_R133_a_spring_that_pushes_away_after_three_levels_flips(self):
        code, step = self.offset(away_after=3)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(step["stopped"], "flip")
        self.assertEqual(len(step["sides"][0]["levels"]), 4)
        self.assert_stop_all_next(("spring_raw",))

    def test_R133_a_center_taken_by_size_only_reads_one_way(self):
        code, step = self.offset(unsigned=True)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(step["why"], "one way")
        self.assertIsNone(step["unit"])
        self.assertEqual({r["why"] for r in step["read"].values()}, {"one way"})

    def test_R133_either_sign_of_the_center(self):
        code, step = self.offset(sign=-1.0)
        self.assertEqual(code, bench.EXIT_OK)
        self.assertEqual(step["read"]["y+1"]["dir"], -1)
        self.assertEqual(step["found"], "32767")


class Plays(Offset):
    def test_R134_durations_one_send_a_play_and_a_return_after_each(self):
        code, step = self.offset()
        self.assertEqual(code, bench.EXIT_OK)
        springs = self.sent("spring_raw")
        self.assertEqual({c.args[4] for c in springs}, {300, 500})
        self.assertEqual(sum(c.args[4] == 500 for c in springs), 4)       # one life pair a side
        sends = self.sent("spring_raw", "constant")
        self.assertEqual({c.args[3] for c in self.sent("constant")}, {300, 500})
        for a, b in zip(sends, sends[1:]):
            self.assertGreaterEqual(b.t - a.t, a.args[-1 if a.method == "constant" else 4] / 1000.0)
        plays = [q for s in step["sides"] for lv in s["levels"] for q in lv["plays"]] + \
            [q for b in step["baselines"] for q in b["plays"]]
        self.assertTrue(all(q["return"]["back"] for q in plays))

    def test_R134_a_return_that_is_not_back_ends_the_step(self):
        # the stick stays where the 7.5 % push left it (1.5 % of travel, under that push's late line
        # of 2.0 %, R138): not back. A stick parked further out than its push's peak is R138's.
        code, step = self.offset(stick={"park": lambda left: left if left > 0.0125 else 0.0})
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(step["stopped"], "not back")
        self.assertNotIn("late", step)
        self.assertEqual(len(self.sent("constant")), 10)        # 2, 3.4, 5 three times, then 7.5
        self.assertEqual(self.sent("spring_raw"), [])
        self.assert_stop_all_next(("constant",))

    def test_R134_a_spring_play_whose_return_is_not_back_ends_the_step(self):
        # a base whose stop does not reach a spring kept 5 s past its life (plan 13.23.14 sends
        # stop_all after every window): 6.7 % at unit 3000, the stick 1.3 % out, kept
        real = bench.FakeBenchBase.stop_all

        def stop_all(b):
            kept = {s: e for s, e in b._live.items() if e.kind == "spring_raw"}
            real(b)
            b._live.update(kept)
        with mock.patch.object(bench.FakeBenchBase, "stop_all", stop_all):
            code, step = self.offset(unit=3000, slope=12.0, keep_ms=5000)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(step["stopped"], "not back")
        self.assertEqual(len(self.sent("spring_raw")), 1)
        self.assert_stop_all_next(("spring_raw",))

    def test_R134_a_stick_past_a_tenth_of_the_travel_stops_the_run(self):
        code, step = self.offset(stick={"response": lambda p: 0.15 if p > 10 else p * 0.002})
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertIsNone(step)
        self.assertIn("10 % of travel", self.result()["stopped"])
        self.assert_stop_all_next(("constant",))


class Life(Offset):
    def test_R135_a_spring_that_ends_on_time(self):
        code, step, _, _ = self.clean()
        for r in step["read"].values():
            self.assertEqual(r["life"], "ok")
            self.assertLessEqual(abs(r["life_delta"]), 60)

    def test_R135_a_spring_kept_300_ms_past_its_duration_fails_life(self):
        code, step = self.offset(keep_ms=300)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(step["stopped"], "life")
        self.assertIn("life: late", step["failed"])
        self.assertGreater(step["sides"][0]["life"]["delta"], bench.OFFSET_LIFE_MS)

    def test_R135_a_top_level_that_does_not_move_the_stick_is_not_resolvable(self):
        code, step = self.offset(stick={"response": lambda p: p * 0.0004})
        self.assertIsNone(step["stopped"])
        self.assertEqual({r["life"] for r in step["read"].values()}, {"not resolvable"})
        self.assertNotIn("life: late", step["failed"])


def _scaled(step, side, raws, times):
    """A copy of `step` whose side `side` has the plays of its levels at `raws` reading `times` as
    much (their `on`)."""
    out = copy.deepcopy(step)
    for s in out["sides"]:
        if "%s%+d" % (s["axis"], s["side"]) == side:
            for lv in s["levels"]:
                if lv["phase"] == "B" and lv["raw_s"] in raws:
                    for q in lv["plays"]:
                        q["on"] *= times
    return out


class Read(Offset):
    def test_R136_units_found_and_the_record_read_again_equals_the_live_result(self):
        for unit in (10000, 32767, 65535):
            code, step, _, _ = self.clean(unit)
            with self.subTest(unit=unit):
                self.assertEqual(code, bench.EXIT_OK)
                self.assertEqual((step["found"], step["unit"], step["passed"]),
                                 (str(unit), unit, True))
                again = bench.offset_read(json.loads(json.dumps(step)))
                for key in ("read", "found", "why", "passed", "unit", "sat_raw_max", "failed",
                            "void"):
                    self.assertEqual(again[key], step[key], key)

    def test_R136_no_clip_outside_disagree_and_sides_disagree(self):
        code, step, _, _ = self.clean(10000, 0.005)     # the saturation never clips the slope
        self.assertEqual(step["why"], "no clip")
        self.assertIsNone(step["unit"])
        code, step, _, _ = self.clean(20000)
        self.assertEqual(step["why"], "outside")
        clean = self.clean(32767)[1]
        r = bench.offset_read(_scaled(clean, "y+1", bench.OFFSET_SAT_LOW_RAW, 3.6))  # near 9,000
        self.assertEqual(r["read"]["y+1"]["why"], "disagree")
        self.assertEqual(r["why"], "disagree")
        other = self.clean(10000)[1]
        mixed = dict(clean, sides=[s for s in clean["sides"] if s["axis"] == "y"] +
                     [s for s in other["sides"] if s["axis"] == "x"],
                     baselines=[b for b in clean["baselines"] if b["axis"] == "y"] +
                     [b for b in other["baselines"] if b["axis"] == "x"],
                     nulls=[n for n in clean["nulls"] if n["axis"] == "y"] +
                     [n for n in other["nulls"] if n["axis"] == "x"])
        r = bench.offset_read(mixed)
        self.assertEqual((r["found"], r["why"]), ("not known", "sides disagree"))

    def test_R136_a_split_level_is_never_on_the_line(self):
        clean = self.clean(32767)[1]
        made = copy.deepcopy(clean)
        lv = next(lv for lv in made["sides"][0]["levels"] if lv["phase"] == "B" and lv["raw_s"] == 140)
        for q in lv["plays"]:
            q["end_pct"] = 2.0 if q["end_pct"] > 0 else -2.0         # T_d near 11, T near 0.4
        r = bench.offset_read(made)
        self.assertEqual(r["read"]["y+1"]["split"], [140])
        self.assertEqual(r["read"]["y+1"]["on_line"], clean["read"]["y+1"]["on_line"] - 1)

    def test_R136_the_judge_lines_word_for_word(self):
        step = self.clean(32767)[1]
        lines = []
        self.assertTrue(bench.judge_offset(step, say=lines.append))
        self.assertEqual(len(lines), 5)
        self.assertEqual(lines[0], (
            "offset, y, center +32767: acted toward +, A raw_c 100 250 500 1000 1500 2000 3000 4000 "
            "5500 7000 10000 14000 20000 26000 32767: T 0.3 0.6 0.6 0.6 0.6 0.6 0.6 0.6 0.6 0.6 0.6 "
            "0.6 0.6 0.6 0.6, end top, plateau; C raw 300 450 650 1000 1500 2000 2500 3277: T 0.9 "
            "1.4 2.0 3.1 4.6 6.1 7.6 10.0, end cap; K raw_c 100 250 500 1000 1500 2000 3000: T 0.3 "
            "0.7 1.5 3.0 4.4 5.9 8.7, at raw 3277; B raw 50 100 140: T - 0.3 0.4; on the line 11, "
            "units 32700 to 33800 (32767); ask at raw 10000 29.6; life +0 ms ok"))
        self.assertEqual(lines[-1], 'offset: found 32767, why "", passed, unit 32767, largest '
                                    'saturation on the line raw 3277')
        self.assertTrue(lines[1].startswith("offset, y, center -32767: acted toward -, A raw_c 100"))

    def test_R136_judge_exits_0_on_an_offset_alone_and_2_when_it_cannot_be_read(self):
        step = self.clean(32767)[1]
        good, bad = self.tmp / "good.json", self.tmp / "bad.json"
        good.write_text(json.dumps({"steps": {"offset": step}}), encoding="utf-8")
        bad.write_text(json.dumps({"steps": {"offset": {"sides": [{"axis": "y"}]}}}),
                       encoding="utf-8")
        said = []
        self.assertEqual(bench.judge(good, say=said.append), bench.EXIT_OK)
        self.assertEqual(bench.judge(bad, say=said.append), bench.EXIT_USAGE)
        self.assertEqual(said[-1], "offset: cannot be judged (KeyError)")


LATE = 0.30         # review T777's lag case (F1): the spring starts 0.30 s after its send
BACKSTOP = 0.35     # a lag no read of the window sees: the force comes in the return (R138)
LINE = 11.2         # plan 13.23.13: the fake's own largest pull stays under 11.2 % of torque
MILD_LAGS = (0.09, 0.25)    # R138 changes nothing at lags up to 0.25 s


def _no_late_line():
    """Bench.late_at as a property that never holds a value: R138 switched off for one run."""
    return mock.patch.object(bench.Bench, "late_at", property(lambda self: None,
                                                               lambda self, value: None),
                             create=True)


class Late(Offset):
    """R138 (plan 13.23.13): from the end of a play's window to the next send, a stick further out
    than the play's own peak by MOVED ends the step "late", stop_all at once."""

    def most(self):
        return max([abs(p) for _, _, p in self.spring.log] or [0.0])

    def test_R138_review_T777s_lag_case_ends_late_under_the_line(self):
        # plan 13.23.14: at 0.30 s the force lands in the window's last read: LG3's "window", on
        # both fakes, before any level is raised
        for unit in (4000, 10000):
            for cancel in (True, False):
                code, step = self.offset(unit=unit, slope=2.5, factor=3.28, lag_s=LATE,
                                         read_s=0.0177, cancel=cancel)
                with self.subTest(unit=unit, cancel=cancel):
                    self.assertLess(self.most(), LINE)
                    self.assertEqual((step["stopped"], step["late"]["where"]), ("late", "window"))
                    self.assertEqual(step["late"]["play"]["raw_c"], bench.OFFSET_COEF_RAWS[0])

    def test_R138_a_force_after_the_window_ends_late_in_the_return(self):
        # R138's backstop: 0.35 s late, on a base whose stop does not cancel an effect that has not
        # started, the force comes in the return (where a stop cancels it, nothing plays)
        for unit in (2000, 4000):     # 5 % at 4000: the stick past the late line
            code, step = self.offset(unit=unit, slope=2.5, factor=3.28, lag_s=BACKSTOP,
                                     read_s=0.0177, cancel=False)
            with self.subTest(unit=unit):
                self.assertEqual(code, bench.EXIT_FAIL)
                self.assertEqual(step["stopped"], "late")
                self.assertLess(self.most(), LINE)
                late = step["late"]
                self.assertEqual((late["where"], late["play"]["kind"], late["play"]["axis"]),
                                 ("return", "spring", "y"))
                self.assertGreater(late["far_pct"], late["line_pct"])
                self.assertAlmostEqual(late["line_pct"], late["peak_pct"] + bench.MOVED * 100, 2)
                self.assertEqual(step["sides"][0]["stopped"], "late")
                self.assertEqual(step["read"]["y+1"]["why"], "late")
                self.assertIn("stopped: late", step["failed"])
                again = bench.offset_read(json.loads(json.dumps(step)))
                self.assertEqual((again["found"], again["why"]), (step["found"], step["why"]))
                self.assert_stop_all_at_once(late)

    def assert_stop_all_at_once(self, late):
        """stop_all is the first call after the late play's window (plan 13.23.14: one follows every
        window) and again at the late sample's own moment (within a millisecond, `ms` being
        rounded), before the step's closing info() read, with no send between."""
        calls = [c for c in self.calls() if c.outcome == "ok"]
        last = max(i for i, c in enumerate(calls) if c.method in ("spring_raw", "constant"))
        after = [c.method for c in calls[last + 1:]]
        self.assertEqual(after[:2], ["stop_all", "stop_all"], after[:4])
        self.assertLess(after.index("stop_all"), after.index("info"))
        self.assertLessEqual(abs(calls[last + 2].t - (calls[last].t + late["ms"] / 1000.0)), 0.001)

    def test_R138_a_late_side_keeps_its_word_beside_one_way(self):
        code, step = self.offset(unsigned=True)             # both sides of each axis act alike
        made = copy.deepcopy(step)
        made["sides"][1]["stopped"] = made["stopped"] = "late"
        r = bench.offset_read(made)
        self.assertEqual(r["read"]["y+1"]["why"], "one way")
        self.assertEqual(r["read"]["y-1"]["why"], "late")

    def test_R138_lags_up_to_a_quarter_second_change_nothing(self):
        # R138's line changes nothing at these lags; a late onset in the window is LG3's "window"
        for lag in MILD_LAGS:
            for unit in (4000, 10000):
                knobs = dict(unit=unit, slope=2.5, factor=3.28, lag_s=lag, read_s=0.0177)
                code, step = self.offset(**knobs)
                with _no_late_line():
                    code_off, step_off = self.offset(**knobs)
                with self.subTest(lag=lag, unit=unit):
                    self.assertNotIn((step.get("late") or {}).get("where"),
                                     ("return", "after its return"))
                    self.assertEqual((code, step), (code_off, step_off))

    def test_R138_a_pull_that_comes_after_the_return_ends_late_before_the_next_send(self):
        code, step = self.offset(unit=10000, slope=2.5, factor=3.28, lag_s=0.8, read_s=0.0177,
                                 cancel=False)
        self.assertEqual(step["stopped"], "late")
        # the pending force is seen after the return, by R138's line or by LG4's quiet check
        self.assertIn(step["late"]["where"], ("after its return", "before"))
        if step["late"]["where"] == "after its return":
            self.assertGreaterEqual(step["late"]["ms"], 800)
            self.assert_stop_all_at_once(step["late"])
        self.assertEqual(self.sent()[-1].method, "stop_all")
        self.assertLess(self.most(), LINE)
        last = step["sides"][0]["levels"][-1]
        self.assertTrue(all(q["return"]["back"] for q in last["plays"]))
        self.assertIn("live", last)

    def test_R138_a_stick_parked_out_after_a_push_ends_late_at_the_first_push(self):
        code, step = self.offset(stick={"park": lambda left: 0.05})
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(step["stopped"], "late")
        self.assertEqual(len(self.sent("constant")), 1)
        self.assert_stop_all_next(("constant",))
        late = step["late"]
        self.assertEqual((late["where"], late["play"]),
                         ("return", {"kind": "baseline", "dir": 1, "push": 2.0, "axis": "y"}))
        self.assertAlmostEqual(late["far_pct"], 5.0, 1)
        self.assertEqual(step["sides"], [])

    def test_R138_the_judge_prints_the_late_line(self):
        code, step = self.offset(unit=4000, slope=2.5, factor=3.28, lag_s=BACKSTOP,
                                 read_s=0.0177, cancel=False)
        lines = []
        self.assertTrue(bench.judge_offset(step, say=lines.append))
        self.assertTrue(lines[-2].startswith(
            "offset: late, spring y+1 phase A raw_c 100 raw_s 200: the stick "), lines[-2])
        self.assertIn("ms after its send, in its return; its peak in the window 0.02 %",
                      lines[-2])
        self.assertTrue(lines[-1].startswith('offset: found not known, why "late", not passed'))

    def test_R138_the_travel_stop_holds_in_the_return(self):
        b = self.bench(out="bench-r.json")
        b.open()
        b.rest()
        b.stop_travel = bench.LATER_STOP_TRAVEL
        self.stick.bump = ("y", 0.12)            # out past a tenth of the travel after the window
        with self.assertRaises(bench.BenchStop) as cm:
            b._return("y", b.clock())
        self.assertIn("10 % of travel", str(cm.exception))

    def test_R138_no_other_step_is_held_under_the_line(self):
        code, step = self.offset(unit=4000, slope=2.5, factor=3.28, lag_s=BACKSTOP,
                                 read_s=0.0177, cancel=False)
        self.assertEqual(step["stopped"], "late")
        self.assertIsNone(self._bench_late_at)

    def bench(self, *args, **kwargs):
        b = super().bench(*args, **kwargs)
        real = b.run

        def run(steps):
            try:
                return real(steps)
            finally:
                self._bench_late_at = b.late_at
        b.run = run
        return b


class UnderReading(Offset):
    """R139 (plan 13.23.13, review T777 F2): the step's own rule holds the pull under the line when
    the reading shows 2/3 of it, or none, while the stick moves by all of it."""

    def test_R139_a_reading_that_shows_two_thirds_or_none_of_the_pull(self):
        for unit, slope, seen in ((10000, 0.6, 2.0 / 3.0), (32767, 0.6, 2.0 / 3.0),
                                  (10000, 2.5, 0.0), (4000, 2.5, 0.0)):
            code, step = self.offset(unit=unit, slope=slope, factor=3.28, cls=UnderRead, seen=seen)
            with self.subTest(unit=unit, slope=slope, seen=seen):
                self.assertLessEqual(max(abs(p) for _, _, p in self.spring.log), LINE)


class Rulings(Offset):
    """Review T777's F3: a test each for ruling (4) "baselines", phase C only after a plateau, the
    life pair's push at its T, and `info_same`."""

    def test_ruling_4_baselines_that_do_not_rise_end_the_step(self):
        from scffb.moza import FULL_TORQUE
        real = bench.FakeBenchBase.torque_xy
        cut = 0.06 * FULL_TORQUE        # the reading tops out at a 6 % push: 7.5 and 11 read alike
        # (at 6 %, not 13.23.13's 4 %: LG5 a, plan 13.23.14, ends a cut at 4 % "late" at the 11 %
        # baseline, which then reads under half its size)

        def flat(b):
            x, y = real(b)
            rx, ry = b.rest_level["x"], b.rest_level["y"]
            return rx + max(-cut, min(cut, x - rx)), ry + max(-cut, min(cut, y - ry))
        with mock.patch.object(bench.FakeBenchBase, "torque_xy", flat):
            code, step = self.offset()
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(step["stopped"], "baselines")
        self.assertEqual(self.sent("spring_raw"), [])
        self.assertEqual(len(self.sent("constant")), 2 * len(bench.OFFSET_BASELINES) *
                         bench.OFFSET_REPEATS)
        self.assert_stop_all_next(("constant",))
        self.assertEqual(step["nulls"], [])

    def test_R144_phase_C_needs_no_plateau(self):
        # plan 13.23.14 replaces 13.23.5's "phase C only after a plateau": phase C runs on a clean
        # sighting of phase A's last level, plateau or not (unit 40000: phase A's top at 0.5 %)
        code, step = self.offset(unit=40000, slope=0.05)
        for s in step["sides"]:
            with self.subTest(side="%s%+d" % (s["axis"], s["side"])):
                a = [lv for lv in s["levels"] if lv["phase"] == "A"]
                c = [lv for lv in s["levels"] if lv["phase"] == "C"]
                self.assertEqual(s["a_end"], "top")
                self.assertTrue(c)
                self.assertTrue(all(lv["kind"] == 2 and lv["sighted"] for lv in c))
                self.assertEqual(c[0]["pred"], round(a[-1]["live"] * 300 / 200.0, 3))

    def test_R135_the_life_push_is_the_last_levels_T(self):
        code, step, _, _ = self.clean()
        self.offset()
        lives = [c for c in self.sent("constant") if c.args[3] == 500]
        self.assertEqual(len(lives), 4)
        for s, c in zip(step["sides"], lives):
            last = [lv for lv in s["levels"] if lv["phase"] in ("A", "C")][-1]
            with self.subTest(side="%s%+d" % (s["axis"], s["side"])):
                self.assertLess(last["T"], bench.HANDS_OFF_PUSH_PCT)
                self.assertEqual(s["life"]["push"], round(last["T"], 3))
                self.assertEqual(c.args[2], s["dir"] * s["life"]["push"])

    def test_R136_a_base_whose_info_moved_during_the_step_does_not_pass(self):
        real = bench.Bench._offset_axis

        def axis(bself, out, a):
            word = real(bself, out, a)
            if a == "x":
                bself.base._info["spring"] = 50      # a setting of the base moved under the step
            return word
        with mock.patch.object(bench.Bench, "_offset_axis", axis):
            code, step = self.offset()
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertIs(step["info_same"], False)
        self.assertFalse(step["passed"])
        self.assertIn("info() is not the gate's", step["failed"])
        self.assertEqual(step["found"], "32767")


class Malformed(Offset):
    """Review T777's F5: `--judge` names the cause when a record has a side missing, doubled, or
    none (the live step never writes one); a stop still explains the sides it cut off."""

    def why(self, step):
        r = bench.offset_read(step)
        lines = []
        self.assertTrue(bench.judge_offset(step, say=lines.append))
        self.assertIn('why "%s"' % r["why"], lines[-1])
        self.assertIn("not found: %s" % r["why"], r["failed"])
        return r["found"], r["why"]

    def test_F5_a_side_missing_doubled_or_none(self):
        clean = self.clean()[1]
        made = copy.deepcopy(clean)
        made["sides"] = made["sides"][:3]
        self.assertEqual(self.why(made), ("not known", "missing side x-1"))
        made = copy.deepcopy(clean)
        made["sides"] = made["sides"][:2]
        self.assertEqual(self.why(made), ("not known", "missing sides x+1 x-1"))
        made = copy.deepcopy(clean)
        made["sides"] = []
        self.assertEqual(self.why(made), ("not known", "no sides"))
        made = copy.deepcopy(clean)
        made["sides"].append(copy.deepcopy(made["sides"][0]))
        self.assertEqual(self.why(made), ("not known", "doubled side y+1"))
        made = copy.deepcopy(clean)
        made["sides"][1]["side"] = 1
        self.assertEqual(self.why(made), ("not known", "doubled side y+1, missing side y-1"))

    def test_F5_a_stop_explains_the_sides_it_cut_off(self):
        code, step = self.offset(unit=1000, slope=40.0)       # tripped at the first level
        self.assertEqual(len(step["sides"]), 1)
        self.assertEqual(self.why(step), ("not known", "tripped"))


CADENCE = 0.8       # one play's cadence on the fake: send to send, plan 13.23.14's "one cadence"


def _play(t_on, t_late, peak=0.0):
    return {"T_on": t_on, "T_late": t_late, "peak_pct": peak}


class Kinds(Offset):
    """R140 (plan 13.23.14, LG1 and LG2): one function, `offset_kind`, decides every spring level."""

    def test_R140_the_three_kinds_and_none(self):
        sighted = {"raw_c": 32767, "raw_s": 1000, "live": 6.0,
                   "plays": [_play(6.0, 5.5) for _ in range(3)]}
        self.assertEqual(bench.offset_kind(32767, 200, None, []), (1, None))
        self.assertEqual(bench.offset_kind(32767, 1500, sighted, [sighted]), (2, 9.0))
        self.assertEqual(bench.offset_kind(32767, 2000, sighted, [sighted])[0], None)   # 12 > 11.22
        self.assertEqual(bench.offset_kind(5500, 1000, None, [sighted]), (3, None))
        self.assertEqual(bench.offset_kind(32767, 1001, None, [sighted]), (None, None))
        # the ratio is the larger of the two raw ratios
        self.assertEqual(bench.offset_kind(16000, 1200, dict(sighted, raw_c=8000), [])[1], 12.0)

    def test_R140_a_sighting_counts_only_when_every_play_was_clean(self):
        part = {"raw_c": 32767, "raw_s": 1000, "live": 6.0,
                "plays": [_play(6.0, 5.5), _play(6.0, 5.5), _play(0.1, 0.1)]}
        self.assertEqual(bench.offset_kind(32767, 1500, part, [part]), (None, None))

    def test_R140_the_function_runs_before_every_spring_send(self):
        calls, real = [], bench.offset_kind

        def kind(raw_c, raw_s, before, sighted):
            calls.append((raw_c, raw_s))
            return real(raw_c, raw_s, before, sighted)
        with mock.patch.object(bench, "offset_kind", kind):
            code, step = self.offset()
        self.assertEqual(code, bench.EXIT_OK)
        sent = self.sent("spring_raw")
        self.assertTrue(sent)
        for c in sent:          # the call right before each send names its raw values
            self.assertIn((c.args[2], c.args[3]), calls)
        with mock.patch.object(bench, "offset_kind", lambda *a: (None, None)):
            code, step = self.offset()
        self.assertEqual(self.sent("spring_raw"), [])

    def test_R140_the_lag_grid_cells_the_breaks_hit(self):
        # plan 13.23.14's grid (the whole grid is run by a script, the lead's T779 notes); here the
        # cells each break makes fail, and the worst of the stop-free ones
        for lag, unit, cancel in ((0.28, 4000, True), (0.28, 4000, False), (1.0, 10000, True),
                                  (1.0, 4000, False), (CADENCE, 65535, False),
                                  (2.0, 4000, False), (5.0, 4000, False)):
            code, step = self.offset(unit=unit, slope=2.5, factor=3.28, lag_s=lag,
                                     read_s=0.0177, cancel=cancel)
            with self.subTest(lag=lag, unit=unit, cancel=cancel):
                self.assertLessEqual(max([abs(p) for _, _, p in self.spring.log] or [0.0]),
                                     bench.OFFSET_PRED_MAX + NOISE)


class Clean(Offset):
    """R141 (LG3): a play is a sighting only when clean; force without a clean onset is "late"."""

    def test_R141_clean_and_forced(self):
        self.assertTrue(bench._offset_clean(_play(5.0, 4.5)))   # the base's shape: first read high
        self.assertTrue(bench._offset_clean(_play(5.0, 6.25)))
        self.assertFalse(bench._offset_clean(_play(5.0, 6.3)))
        self.assertTrue(bench._offset_forced(_play(5.0, 6.3)))
        self.assertFalse(bench._offset_clean(_play(0.1, 3.0)))
        self.assertTrue(bench._offset_forced(_play(0.1, 3.0)))
        self.assertTrue(bench._offset_forced(_play(0.0, 0.0, peak=0.4)))     # the stick moved
        self.assertFalse(bench._offset_forced(_play(0.0, 0.1, peak=0.1)))    # silence
        self.assertFalse(bench._offset_forced(_play(0.19, 0.21)))           # at the resolution

    def test_R141_late_onsets_end_late_in_the_window_or_play_only_kind_1(self):
        for lag in (0.15, 0.2, 0.25, 0.28):
            code, step = self.offset(unit=10000, slope=2.5, factor=3.28, lag_s=lag, read_s=0.0177)
            with self.subTest(lag=lag):
                levels = [lv for s in step["sides"] for lv in s["levels"]]
                self.assertTrue((step.get("late") or {}).get("where") == "window" or
                                all(lv["kind"] == 1 for lv in levels))
                self.assertLessEqual(max(abs(p) for _, _, p in self.spring.log), LINE)

    def test_R141_a_reading_that_rises_again_200_ms_into_a_play_is_late(self):
        code, step = self.offset(rise=(0.2, 1.5))
        self.assertEqual((step["stopped"], step["late"]["where"]), ("late", "window"))
        self.assertEqual(step["late"]["play"]["phase"], "A")

    def test_R141_the_base_shape_is_clean(self):
        code, step, _, _ = self.clean()
        plays = [q for s in step["sides"] for lv in s["levels"] if lv["phase"] == "C"
                 for q in lv["plays"]]
        self.assertTrue(plays and all(q["clean"] for q in plays))


class Pending(Offset):
    """R142 (LG4): stop_all after every play's read; the quiet check before every send."""

    def test_R142_stop_all_follows_every_window(self):
        code, step = self.offset()
        sent = self.sent()
        for i, c in enumerate(sent):
            if c.method in ("spring_raw", "constant"):
                with self.subTest(i=i):
                    self.assertEqual(sent[i + 1].method, "stop_all")
                    self.assertGreaterEqual(sent[i + 1].t - c.t, bench.OFFSET_READ_S - 0.001)

    def test_R142_a_pull_left_standing_ends_late_before_the_next_send(self):
        from scffb.moza import FULL_TORQUE
        real = bench.FakeBenchBase.torque_xy

        def standing(b):
            x, y = real(b)
            on = any(c.method == "spring_raw" for c in b.calls)
            return x, y + (0.5 / 100.0 * FULL_TORQUE + 0.0006 if on else 0.0)
        with mock.patch.object(bench.FakeBenchBase, "torque_xy", standing):
            code, step = self.offset()
        self.assertEqual((step["stopped"], step["late"]["where"]), ("late", "before"))
        self.assertEqual(len(self.sent("spring_raw")), 1)
        self.assertEqual(step["late"]["play"]["kind"], "spring")


class Timing(Offset):
    """R143 (LG5): the run proves its own timing."""

    def test_R143_a_lag_on_every_effect_ends_late_at_the_baselines(self):
        code, step = self.offset(lag_all=0.15, read_s=0.0177)
        self.assertEqual((step["stopped"], step["late"]["where"]), ("late", "baseline"))
        self.assertEqual(self.sent("spring_raw"), [])
        self.assertEqual(step["late"]["play"]["push"], bench.OFFSET_ONSET_CHECK_PCT)

    def test_R143_a_no_cancel_lag_of_one_cadence_ends_late_at_the_echo(self):
        code, step = self.offset(unit=65535, lag_s=CADENCE, read_s=0.0177, cancel=False)
        self.assertEqual((step["stopped"], step["late"]["where"]), ("late", "echo"))
        self.assertFalse([c for c in self.sent("spring_raw") if c.args[3] > bench.OFFSET_A_SAT_RAW])

    def test_R143_onset_ms_in_every_baseline_play(self):
        code, step, _, _ = self.clean()
        for b in step["baselines"]:
            for q in b["plays"]:
                self.assertIsNotNone(q["onset_ms"])
                self.assertLess(q["onset_ms"], bench.OFFSET_ONSET_S * 1000)


class DropOne(bench.OffsetSpring):
    """A spring that gives nothing at the first play of phase C's first level (raw saturation 300)."""
    dropped = None

    def note(self, e, center):
        super().note(e, center)
        if self.dropped is None and e.magnitude == bench.OFFSET_SAT_UP_RAW[0]:
            self.dropped = e.start

    def pull(self, fake, axis, t, log=True):
        if self.dropped is not None and any(e.start == self.dropped for e in fake._live.values()):
            return 0.0
        return super().pull(fake, axis, t, log=log)


class Missing(Offset):
    """R144: a phase C play that is not a clean sighting ends "late" (`where` "missing")."""

    def test_R144_a_dropped_phase_C_play_is_late_missing(self):
        code, step = self.offset(cls=DropOne)
        self.assertEqual((step["stopped"], step["late"]["where"]), ("late", "missing"))
        self.assertEqual(step["late"]["play"]["phase"], "C")


class Measures(Offset):
    """R145: the step still measures, at the base's own lags."""

    def test_R145_units_found_with_the_largest_saturation_and_ask_from_phase_K(self):
        for lag in (0.0, 0.05):
            for unit in (10000, 32767, 65535):
                for slope in (0.06, 0.6, 2.5):
                    code, step = self.offset(unit=unit, slope=slope, lag_s=lag, read_s=0.0177)
                    with self.subTest(lag=lag, unit=unit, slope=slope):
                        self.assertEqual(step["found"], str(unit), step["why"])
                        springs = self.sent("spring_raw")
                        self.assertEqual(max(c.args[3] for c in springs), Ladder.TOP[unit])
                        for r in step["read"].values():
                            self.assertLess(abs(r["ask_per_c"] - 50.0 * slope), 10.0 * slope)

    def test_R145_at_0_09_a_side_finds_its_unit_or_stops(self):
        for unit in (10000, 32767, 65535):
            code, step = self.offset(unit=unit, lag_s=0.09, read_s=0.0177)
            with self.subTest(unit=unit):
                self.assertIn(step["found"], (str(unit), "not known"))
                for r in step["read"].values():
                    self.assertIn(r["found"], (str(unit), None))


class Command(Tmp):
    def test_R130_R136_the_fake_command_at_three_units_with_stdin_closed(self):
        self.record("bench-scale.json", PASSED)
        for unit in (10000, 32767, 65535):
            out = self.tmp / ("bench-o%d.json" % unit)
            p = subprocess.run([sys.executable, str(bench.ENTRY), "bench", "--step", "offset",
                                "--fake", "--fake-unit", str(unit), "--out", str(out)],
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=180)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            step = json.loads(out.read_text(encoding="utf-8"))["steps"]["offset"]
            self.assertEqual(step["found"], str(unit))
            j = subprocess.run([sys.executable, str(bench.ENTRY), "bench", "--judge", str(out)],
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(j.returncode, 0, j.stdout + j.stderr)
            lines = j.stdout.splitlines()
            self.assertEqual(len(lines), 5)
            self.assertTrue(all(x.startswith("offset, ") for x in lines[:4]))
            self.assertTrue(lines[-1].startswith('offset: found %d, why "", passed, unit %d, '
                                                 'largest saturation on the line raw ' % (unit, unit)))


if __name__ == "__main__":
    unittest.main()
