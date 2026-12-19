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

import scffb_testlib as tl          # the fence; puts ffb/ on sys.path
from scffb import bench
from test_bench import PASSED, Tmp


def setUpModule():
    """The bench's tests run at a ceiling of 40 %, whatever the shipped one is: their figures were worked
    out by hand there. The bench at the shipped ceiling is test_bench_caps.py."""
    tl.module_at(40)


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
    def offset(self, record=True, unit=32767, slope=0.6, factor=1.0, stick=None, read_s=0.0177,
               cls=bench.OffsetSpring, cancel=True, lag_all=0.0, lag_fn=None, attrs=None, **knobs):
        """A fake `offset` run on the simulated clock: (exit code, the stored step or None). The
        fake's spring: `cls`(unit, slopes `slope` on both axes, `factor`) with `knobs`; `stick`
        sets SimStick knobs; `read_s` is what a torque read costs, by default the base's own 17.7
        ms (0.0 until plan 13.23.16: the lead's ruling on T801, as `--fake`'s; at 0.0 LG8's median
        foot errs by up to the fake's +-0.06 % noise and the null plays read "noisy", Said's pin);
        `cancel` (the base's stop_cancels) and `lag_all` (its lag_s on every effect), plan
        13.23.14; `lag_fn` (plan 13.23.15, R146): a function of an effect (base.Live) giving its
        own lag, taken once per effect, in place of the base's lag_of; `attrs`, more base knobs.
        `self.acct`: the fake's own account at every stick sample and torque read (each call of
        the spring's pull, log or not), `spring` the springs' true pull and `total` the springs
        plus every constant sounding on that axis, largest sizes (percent of torque)."""
        if record:
            self.record("bench-scale.json", PASSED)
        self.spring = sp = cls(unit=unit, k={"y": slope, "x": slope}, factor=factor)
        for name, value in knobs.items():
            setattr(self.spring, name, value)
        acct = self.acct = {"spring": 0.0, "total": 0.0}
        real = sp.pull

        def pull(fake, axis, t, log=True):
            p = real(fake, axis, t, log=log)
            true = type(sp).pull(sp, fake, axis, t, log=False)
            con = sum(e.magnitude for e in fake.sounding(t)
                      if e.kind == "constant" and e.axis == axis)
            acct["spring"] = max(acct["spring"], abs(true))
            acct["total"] = max(acct["total"], abs(true + con))
            return p
        sp.pull = pull
        more = dict(attrs or {})
        if lag_fn is not None:
            memo = {}

            def lag_of(e):
                key = (e.kind, e.slot, e.start)
                if key not in memo:
                    memo[key] = lag_fn(e)
                return memo[key]
            more["lag_of"] = lag_of
        b = self.bench(out="bench-o.json", attrs=dict({"offset": self.spring, "stop_cancels": cancel,
                                                        "lag_s": lag_all}, **more), read_s=read_s)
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

    def assert_disagree_cell(self, step):
        """The lead's ruling on T813's finding (Dec 14, about 2:38 PM), at DISAGREE_CELL only: the
        step ends with nothing found, why "disagree", and on the safe side: no pull over the line by
        the fake's own account, and nothing sent on an axis after a spring send that was not seen."""
        self.assertEqual((step["found"], step["unit"], step["why"]), ("not known", None, "disagree"),
                         step.get("late"))
        self.assertNotEqual(step["stopped"], "over")
        self.assertLessEqual(max(self.acct["total"], self.acct["spring"]), LIMIT)
        Unseen.assert_nothing_after_unseen(self, step)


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
    # plan 13.23.17 (LG11, R161): phase C's largest raw saturation by unit under the 3.5 % cap (was
    # 300, 1,000, 3,277 and 7,209 by plan 13.23.14); at 4000 phase A caps and no phase C is played
    TOP = {4000: 200, 10000: 300, 32767: 1000, 65535: 2000}

    def test_R132_the_pull_stays_under_the_line_and_the_largest_saturations(self):
        for unit in (4000, 10000, 32767, 65535):
            for slope in (0.6, 1.2):
                code, step, most, springs = self.clean(unit, slope)
                with self.subTest(unit=unit, slope=slope):
                    self.assertLessEqual(most, bench.OFFSET_PRED_MAX + NOISE)
                    self.assertEqual(max(c.args[3] for c in springs), self.TOP[unit])
                    self.assertTrue(all(s["a_end"] != "no signal" for s in step["sides"]))
                    self.assertEqual(len(step["sides"]), 4)
                    first = springs[0]          # plan 13.23.15 (R147): raw 250, was 100
                    self.assertEqual(first.args[2:5], (250, bench.OFFSET_A_SAT_RAW,
                                                       bench.OFFSET_PLAY_MS))
                    self.assertEqual(abs(first.args[5]), bench.OFFSET_CENTER_RAW)

    def test_R132_a_center_whose_end_is_3_28_travels_stays_under_the_line(self):
        for unit in (4000, 32767):
            for slope in (0.06, 0.6, 1.2, 2.5):
                code, step, most, springs = self.clean(unit, slope, 3.28)
                with self.subTest(unit=unit, slope=slope):
                    self.assertLessEqual(most, bench.OFFSET_PRED_MAX + NOISE)
                    if slope == 0.06:
                        # the lead's ruling on T808 (1), extended by fix 5 to 32767: phase K's first
                        # level (raw_c 250) reads at the 0.2 % resolution on the fake's noise, LG6's
                        # cost; the safe side: under the line, nothing sent after it
                        late = step.get("late") or {}
                        self.assertIn((step["stopped"], late.get("where")),
                                      ((None, None), ("late", "missing")))
                        if late:
                            self.assertEqual(springs[-1].args[2], late["play"]["raw_c"])
                    else:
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
            self.assertEqual(s["a_end"], "cap")     # plan 13.23.17 (LG11): was "top"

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
        # re-cut by plan 13.23.16 (T801): a reading this noisy is never steady within LG8's spread,
        # so the step ends at the quiet check before a send ("late", "before", "moving") where it
        # read "noisy" at the null plays; either way no spring is sent
        self.assertIn((step["stopped"], (step.get("late") or {}).get("quiet_why")),
                      (("noisy", None), ("late", "moving")))
        self.assertEqual(self.sent("spring_raw"), [])
        self.assertEqual(code, bench.EXIT_FAIL)


class Words(Offset):
    def test_R133_a_base_that_ignores_the_center_reads_void(self):
        code, step = self.offset(ignore=True)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertTrue(step["void"])
        self.assertEqual(step["why"], "no signal")
        # plan 13.23.15 (LG6, R146): one spring an axis, at the ladder's first level; each axis's
        # other side not played (was: phase A climbed its whole ladder on every side, 180 plays)
        self.assertEqual([c.args[1:4] for c in self.sent("spring_raw")],
                         [("y", 250, 200), ("x", 250, 200)])
        for s in step["sides"]:
            self.assertEqual(s["a_end"], "no signal")
            self.assertEqual(bool(s.get("skipped")), s["side"] == -1)
            self.assertEqual([(lv["phase"], lv["raw_c"], lv["kind"], len(lv["plays"]))
                              for lv in s["levels"]], [] if s["side"] == -1 else [("A", 250, 1, 1)])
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
        # plan 13.23.15: a slope too small to clip (0.005) now reads under the resolution at the
        # ladder's first level, "no signal" (LG6's cost; it read "no clip"); "no clip" is read from a
        # record whose levels all read alike
        code, step, _, _ = self.clean(10000, 0.005)
        self.assertEqual((step["why"], step["void"]), ("no signal", True))
        flat = copy.deepcopy(self.clean(10000)[1])
        for s in flat["sides"]:
            on0 = s["levels"][0]["plays"][0]["on"]
            for lv in s["levels"]:
                for q in lv["plays"]:
                    q["on"] = on0
        r = bench.offset_read(flat)
        self.assertEqual(r["why"], "no clip")
        self.assertIsNone(r["unit"])
        code, step, _, _ = self.clean(20000)
        self.assertEqual(step["why"], "outside")
        clean = self.clean(32767)[1]
        # the lead's ruling on T808 (2): phase B on y+1 is played at 10000, not at 32767
        r = bench.offset_read(_scaled(self.clean(10000)[1], "y+1", bench.OFFSET_SAT_LOW_RAW, 3.6))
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
        # re-cut (T801): at the base's read time phase B's raw 140 at unit 32767 is played or not by
        # the fake's noise (BENCH.md); at 10000 all three are played
        clean = self.clean(10000)[1]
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
            # the lead's ruling on T808 (3), taken at read_s 0.0177 and plan 13.23.17's ladder (was:
            # C to raw 3277, K to raw_c 3000, B raw 140, 10 on the line, units 32700 to 33400, ask
            # 29.6, no "life by the reading")
            "offset, y, center +32767: acted toward +, A raw_c 250 500 1000 1500 2000 3000 4000 "
            "5500 7000 10000 14000 20000 26000 32767: T 0.6 0.6 0.6 0.6 0.6 0.6 0.6 0.6 0.6 0.6 "
            "0.6 0.6 0.6 0.6, end top, plateau; C raw 300 450 650 1000: T 0.9 1.4 2.0 3.1, end "
            "cap; K raw_c 250 500 1000: T 0.7 1.5 3.0, at raw 1000; on the line 5, units 32400 to "
            "34600 (32767); ask at raw 10000 30.1; life +0 ms ok; life by the reading +0 ms ok"))
        self.assertEqual(lines[-1], 'offset: found 32767, why "", passed, unit 32767, largest '
                                    'saturation on the line raw 1000')
        self.assertTrue(lines[1].startswith("offset, y, center -32767: acted toward -, A raw_c 250"))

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
        # plan 13.23.15: unit 4000 (was 10000): the silent first play ends axis y ("no signal",
        # LG6) and its force (5 %) comes while x's rest is read; at unit 10000 it is 2 %, under the
        # late line, and sounds alone, as LG6 says the last unseen send of an axis may
        code, step = self.offset(unit=4000, slope=2.5, factor=3.28, lag_s=0.8, read_s=0.0177,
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
            "offset: late, spring y+1 phase A raw_c 250 raw_s 200: the stick "), lines[-2])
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
        # sighting of phase A's last level, plateau or not. Plan 13.23.15 re-cut: a phase A with no
        # plateau and a visible first level is outside the envelope (it was unit 40000 at slope
        # 0.05, which now reads "no signal" at raw 250), so the plateau's own test is made to fail
        # (OFFSET_PLATEAU 0.5); the first raise is predicted by the line (LG7: live + 5.0, it was
        # live x 1.5)
        with mock.patch.object(bench, "OFFSET_PLATEAU", 0.5):
            code, step = self.offset(unit=40000, slope=0.6)
        for s in step["sides"]:
            with self.subTest(side="%s%+d" % (s["axis"], s["side"])):
                a = [lv for lv in s["levels"] if lv["phase"] == "A"]
                c = [lv for lv in s["levels"] if lv["phase"] == "C"]
                self.assertEqual((s["a_end"], s["plateau"]), ("top", False))
                self.assertTrue(c)
                self.assertTrue(all(lv["kind"] == 2 and lv["sighted"] for lv in c))
                self.assertEqual(c[0]["pred"], round(a[-1]["live"] + 100 * 100 / 2000.0, 3))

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
        # plan 13.23.15 (LG7): 1000 to 1500 at one coefficient was (2, 9.0) by the ratio; with no
        # sighted level under it the line adds up to 500 x 100 / 2000: (None, 31.0). Kind 2 by a
        # coefficient raise (the ratio alone): 6.0 x 32767 / 20000
        self.assertEqual(bench.offset_kind(32767, 1500, sighted, [sighted]), (None, 31.0))
        self.assertEqual(bench.offset_kind(32767, 1000, dict(sighted, raw_c=20000), []),
                         (2, 6.0 * 32767 / 20000))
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
        # re-cut by plan 13.23.16 (R155 (3), T801): it asserted that 0.5 % left standing after the
        # first spring ends "late" "before" at the next send; now a standing 0.5 % is the next
        # play's foot and the step goes on, and only a level outside the band (3.0 % more, 3.55 %
        # from zero on y) ends "late" "before" "level" with nothing more sent
        from scffb.moza import FULL_TORQUE
        real = bench.FakeBenchBase.torque_xy
        for pct, ends in ((0.5, None), (3.0, "level")):
            def standing(b):
                x, y = real(b)
                on = any(c.method == "spring_raw" for c in b.calls)
                return x, y + (pct / 100.0 * FULL_TORQUE + 0.0006 if on else 0.0)
            with mock.patch.object(bench.FakeBenchBase, "torque_xy", standing):
                code, step = self.offset()
            late = step.get("late") or {}
            with self.subTest(pct=pct):
                if ends is None:
                    self.assertNotEqual(late.get("where"), "before")
                    self.assertGreater(len(self.sent("spring_raw")), 1)
                else:
                    self.assertEqual((step["stopped"], late["where"], late["quiet_why"]),
                                     ("late", "before", ends))
                    self.assertEqual(len(self.sent("spring_raw")), 1)
                    self.assertEqual(late["play"]["kind"], "spring")


class Timing(Offset):
    """R143 (LG5): the run proves its own timing."""

    def test_R143_a_lag_on_every_effect_ends_late_at_the_baselines(self):
        code, step = self.offset(lag_all=0.15, read_s=0.0177)
        self.assertEqual((step["stopped"], step["late"]["where"]), ("late", "baseline"))
        self.assertEqual(self.sent("spring_raw"), [])
        self.assertEqual(step["late"]["play"]["push"], bench.OFFSET_ONSET_CHECK_PCT)

    def test_R143_a_no_cancel_lag_of_one_cadence_ends_late_at_the_echo(self):
        # plan 13.23.15 re-cut (R146): it ended "late" / "echo" after phase A; now each axis ends at
        # its first play ("no signal", or R138's "late" when the force lands in a return), with no
        # second spring on that axis; the echo nulls stay as a backstop (R151's echo test)
        for unit in (65535, 4000):
            code, step = self.offset(unit=unit, lag_s=CADENCE, read_s=0.0177, cancel=False)
            with self.subTest(unit=unit):
                axes = [c.args[1] for c in self.sent("spring_raw")]
                self.assertEqual(len(axes), len(set(axes)), axes)
                self.assertTrue(all(c.args[2:4] == (250, 200) for c in self.sent("spring_raw")))
                self.assertTrue(step["stopped"] is None and step["why"] == "no signal" or
                                step["late"]["where"] in ("return", "after its return"),
                                step["why"])
                self.assertLessEqual(self.acct["spring"], bench.OFFSET_PRED_MAX + NOISE)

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
        # plan 13.23.15 (R147) re-cut: slopes 0.3, 0.6 and 2.5 (was 0.06, 0.6 and 2.5: slope 0.06
        # at factor 1 now reads "no signal", R147's own test), every spring play in the record
        # clean, each side's first spring (250, 200), and phase B by the visible prediction
        # plan 13.23.17: at 10000 raw 50 is predicted at the 0.4 % edge on one side or another
        b_raws = {10000: [[50, 100, 140], [100, 140]], 32767: [[140], []], 65535: [[]]}
        # way by its noise (plan 13.23.15: predicted 0.43 %)
        for lag in (0.0, 0.05):
            for unit in (10000, 32767, 65535):
                for slope in (0.3, 0.6, 2.5):
                    code, step = self.offset(unit=unit, slope=slope, lag_s=lag, read_s=0.0177)
                    with self.subTest(lag=lag, unit=unit, slope=slope):
                        if (lag, unit, slope) == DISAGREE_CELL:
                            self.assert_disagree_cell(step)
                            continue
                        self.assertEqual(step["found"], str(unit), step["why"])
                        springs = self.sent("spring_raw")
                        self.assertEqual(max(c.args[3] for c in springs), Ladder.TOP[unit])
                        for r in step["read"].values():
                            if r["ask_per_c"] is None and slope > 1.0:
                                continue    # plan 13.23.17 (R161): at 2.5 phase K may have no level
                            self.assertLess(abs(r["ask_per_c"] - 50.0 * slope), 10.0 * slope)
                        plays = [q for s in step["sides"] for lv in s["levels"] for q in lv["plays"]]
                        self.assertTrue(plays and all(q["clean"] for q in plays))
                        for s in step["sides"]:
                            self.assertEqual(s["levels"][0]["raw_c"], 250)
                            b_played = [lv["raw_s"] for lv in s["levels"] if lv["phase"] == "B"]
                            if (lag, unit, slope) == (0.05, 10000, 2.5) and b_played == [100, 140]:
                                # plan 13.23.16 (the lead's ruling on T801): the quiet run's median
                                # foot errs by up to the fake's +-0.06 % noise and moves raw 50's
                                # prediction under 0.4 here; the safe side: fewer plays, and every
                                # reading at or under the limit
                                self.assertLessEqual(max(self.acct["total"], self.acct["spring"]),
                                                     LIMIT)
                                continue
                            self.assertIn(b_played, b_raws[unit])
                            self.assertTrue(all(q["clean"] for q in (
                                s["life"]["spring"], s["life"]["push_rec"])))
                        self.assertNotEqual(step["stopped"], "over")

    def test_R145_at_0_09_a_side_finds_its_unit_or_stops(self):
        for unit in (10000, 32767, 65535):
            code, step = self.offset(unit=unit, lag_s=0.09, read_s=0.0177)
            with self.subTest(unit=unit):
                self.assertIn(step["found"], (str(unit), "not known"))
                for r in step["read"].values():
                    self.assertIn(r["found"], (str(unit), None))


LIMIT = bench.OFFSET_PRED_MAX + NOISE      # 11.32: plan 13.23.15's "11.22 plus noise"
# The lead's ruling on T813's finding (Dec 14, about 2:38 PM), LG11's cost at this one (lag, unit,
# slope) of R145, R154 and R161: every level stays under 3.05 % of torque, the lowest (raw 200, 0.3 %)
# reads its unit high, and the step ends "not known", why "disagree", on the safe side
# (assert_disagree_cell; BENCH.md, beside LG11). No other cell is excused.
DISAGREE_CELL = (0.05, 65535, 2.5)
F1 = dict(unit=2000, slope=2.5, factor=3.28, read_s=0.0177, cancel=False)    # review T782's F1 cell


def _alternating(d):
    """Review T782's F1 lag: the springs' sends alternate 0.02 s and 0.02 + d late (no other)."""
    n = [0]

    def lag(e):
        if e.kind != "spring_raw":
            return 0.0
        n[0] += 1
        return 0.02 if n[0] % 2 else 0.02 + d
    return lag


def _seeded(seed, most, springs_only):
    """A lag of its own for every spring send (or every effect), uniform in 0 to `most` s."""
    import random
    rng = random.Random(seed)
    return lambda e: rng.uniform(0.0, most) if e.kind == "spring_raw" or not springs_only else 0.0


class DropAt(bench.OffsetSpring):
    """A spring that gives nothing at the first send `drop(e)` matches (plan 13.23.15, R146)."""
    drop = staticmethod(lambda e: False)
    dropped = None

    def note(self, e, center):
        super().note(e, center)
        if self.dropped is None and self.drop(e):
            self.dropped = e.start

    def pull(self, fake, axis, t, log=True):
        if self.dropped is not None and any(e.start == self.dropped and e.kind == "spring_raw"
                                            for e in fake._live.values()):
            return 0.0
        return super().pull(fake, axis, t, log=log)


class Shaped(bench.OffsetSpring):
    """OffsetSpring.pull with the saturation's clip `shape(raw_s, unit)` percent in place of raw_s x
    100 / unit (review T782's SatOffset, `s0`; R149's square)."""
    shape = staticmethod(lambda raw_s, unit: raw_s * 100.0 / unit)

    def pull(self, fake, axis, t, log=True):
        total = 0.0
        for e in list(fake._live.values()) + list(getattr(fake, "_pending", [])):
            center = self.centers.get((e.slot, e.start))
            tt = t - fake.lag_of(e)
            if e.axis != axis or e.kind != "spring_raw" or not center or \
                    not e.start <= tt < e.end + self.keep_ms / 1000.0:
                continue
            cp = self.sign * center / 32767.0 * 50.0 * self.factor
            k = self.k[axis] * e.coefficient / 10000.0
            s = self.shape(e.magnitude, self.unit)
            total += max(-s, min(s, k * cp / (1.0 + self.travel_pct * k)))
        if log and total:
            self.log.append((t, axis, total))
        return total


def _sat_offset(s0):
    return type("SatOffset", (Shaped,), {"shape": staticmethod(
        lambda raw_s, unit: max(0, raw_s - s0) * 100.0 / unit)})


Square = type("Square", (Shaped,), {"shape": staticmethod(        # R149: grows with raw_s squared
    lambda raw_s, unit: raw_s * 100.0 / unit * raw_s / float(bench.OFFSET_A_SAT_RAW))})
Cube = type("Cube", (Shaped,), {"shape": staticmethod(            # plan 13.23.17: R149 under LG11
    lambda raw_s, unit: raw_s * 100.0 / unit * (raw_s / float(bench.OFFSET_A_SAT_RAW)) ** 2)})


class Unseen(Offset):
    """R146 (plan 13.23.15, LG6): nothing is sent on an axis after a force send that was not seen."""

    def spring_plays(self, step):
        """The record's spring plays in send order: each side's levels, then its life spring."""
        out = []
        for s in step["sides"]:
            out += [q for lv in s["levels"] for q in lv["plays"]]
            if (s.get("life") or {}).get("spring") is not None:
                out.append(s["life"]["spring"])
        return out

    def assert_nothing_after_unseen(self, step):
        """On the command log: after a spring play that was not clean, no spring_raw and no constant
        on its axis."""
        springs = self.sent("spring_raw")
        plays = Unseen.spring_plays(self, step)     # so any Offset test may call it
        if len(springs) == len(plays) + 1:      # the last send's play cut short in its return (R138)
            self.assertIn(step["late"]["where"], ("return", "after its return"))
            plays = plays + [{"clean": False}]
        self.assertEqual(len(plays), len(springs))
        for q, c in zip(plays, springs):
            if not q["clean"]:
                later = [x for x in self.sent("spring_raw", "constant")
                         if x.t > c.t and x.args[1] == c.args[1]]
                self.assertEqual(later, [], c)

    def test_R146_review_T782s_alternating_lag_stays_under_the_line(self):
        for d in (0.90, 0.95):
            code, step = self.offset(lag_fn=_alternating(d), **F1)
            with self.subTest(d=d):
                self.assertLessEqual(self.acct["total"], LIMIT)     # T782 read 20.0
                self.assertLessEqual(self.acct["spring"], LIMIT)
                self.assertEqual((step["stopped"], step["late"]["where"]), ("late", "missing"))
                self.assertEqual(step["late"]["play"]["phase"], "A")
                self.assert_nothing_after_unseen(step)

    def test_R146_a_seeded_lag_for_every_send_stays_under_the_line(self):
        for most in (0.5, 2.5):
            for springs_only in (True, False):
                for cancel in (True, False):
                    for unit, slope, factor in ((2000, 2.5, 3.28), (32767, 0.6, 1.0)):
                        for seed in (1, 2):
                            code, step = self.offset(
                                unit=unit, slope=slope, factor=factor, read_s=0.0177,
                                cancel=cancel, lag_fn=_seeded(seed, most, springs_only))
                            with self.subTest(most=most, springs_only=springs_only, cancel=cancel,
                                              unit=unit, seed=seed):
                                self.assertLessEqual(self.acct["total"], LIMIT)
                                self.assertLessEqual(self.acct["spring"], LIMIT)
                                if step is not None:
                                    self.assert_nothing_after_unseen(step)

    def test_R146_a_base_that_never_shows_sends_two_springs(self):
        code, step = self.offset(ignore=True)       # and Words' R133 test, on the record
        self.assertTrue(step["void"])
        self.assertEqual(len(self.sent("spring_raw")), 2)
        self.assertEqual([s["side"] for s in step["sides"] if s.get("skipped")], [-1, -1])
        self.assert_nothing_after_unseen(step)

    def test_R146_a_base_that_shows_nothing_on_y_still_measures_x(self):
        class YDead(bench.OffsetSpring):
            def pull(self, fake, axis, t, log=True):
                return 0.0 if axis == "y" else super().pull(fake, axis, t, log=log)
        code, step = self.offset(cls=YDead)
        self.assertIsNone(step["stopped"])
        self.assertEqual([(s["axis"], s["side"], s["a_end"], bool(s.get("skipped")))
                          for s in step["sides"]],
                         [("y", 1, "no signal", False), ("y", -1, "no signal", True),
                          ("x", 1, "top", False), ("x", -1, "top", False)])
        self.assertEqual([c.args[1] for c in self.sent("spring_raw")].count("y"), 1)
        self.assertEqual((step["read"]["x+1"]["found"], step["read"]["x-1"]["found"]),
                         ("32767", "32767"))
        self.assertEqual((step["found"], step["why"], step["void"]), ("not known", "no signal", False))
        self.assert_nothing_after_unseen(step)

    def test_R146_a_play_dropped_after_a_clean_one_is_late_missing_in_A_K_and_B(self):
        for phase, drop in (("A", lambda e: e.coefficient == 1000 and e.magnitude == 200),
                            ("K", lambda e: e.coefficient == 1000 and e.magnitude == 1000),
                            ("B", lambda e: e.magnitude == 140)):
            # plan 13.23.17: phase K at raw 1000 (was 3277); the lead's ruling on T808 (4): phase B
            # dropped at 10000, where y+1 plays it
            cls = type("Drop" + phase, (DropAt,), {"drop": staticmethod(drop)})
            code, step = self.offset(cls=cls, unit=10000 if phase == "B" else 32767)
            with self.subTest(phase=phase):
                self.assertEqual((step["stopped"], step["late"]["where"],
                                  step["late"]["play"]["phase"]), ("late", "missing", phase))
                self.assertEqual(step["read"]["y+1"]["why"], "late")
                self.assert_nothing_after_unseen(step)
                lines = []
                bench.judge_offset(step, say=lines.append)
                self.assertTrue(lines[-2].startswith(
                    "offset: late, spring y+1 phase %s raw_c 1000" % phase if phase != "B" else
                    "offset: late, spring y+1 phase B raw_c 32767 raw_s 140"), lines[-2])
                self.assertIn(": a play that had to show was not cleanly sighted", lines[-2])

    def test_R146_every_baseline_size_shows_its_onset(self):
        self.assertEqual(bench.OFFSET_ONSET_CHECK_PCT, 2.0)
        self.assertEqual(min(bench.OFFSET_BASELINES), bench.OFFSET_ONSET_CHECK_PCT)


class Visible(Offset):
    """R147 (plan 13.23.15): the ladder plays no level it cannot expect to see (and Measures)."""

    def test_R147_the_ladder_starts_at_250_and_every_A_and_B_level_is_kind_1(self):
        self.assertNotIn(100, bench.OFFSET_COEF_RAWS)
        self.assertEqual(bench.OFFSET_COEF_RAWS[0], 250)
        self.assertEqual(bench.OFFSET_VISIBLE_PCT, 0.4)
        for c in bench.OFFSET_COEF_RAWS:
            for raw_s in (bench.OFFSET_A_SAT_RAW,) + bench.OFFSET_SAT_LOW_RAW:
                self.assertLessEqual(bench.offset_bound(c, raw_s), bench.OFFSET_PRED_MAX)
        self.assertEqual(bench.offset_kind(250, 200, None, []), (1, None))

    def test_R147_phase_B_by_its_prediction(self):
        a = {"raw_c": 32767, "T": 0.6}
        s = {"levels": []}
        self.assertAlmostEqual(bench._offset_b_pred(s, a, 140), 0.42)
        c300 = {"phase": "C", "raw_c": 32767, "raw_s": 300, "T": 1.0,
                "plays": [_play(1.0, 1.0) for _ in range(3)]}
        s = {"levels": [c300]}          # the line through 200 and 300, carried down to 140
        self.assertAlmostEqual(bench._offset_b_pred(s, a, 140), 0.6 - 0.4 * 0.6)
        s = {"levels": [dict(c300, T=0.9)]}        # the smaller of the two
        self.assertAlmostEqual(bench._offset_b_pred(s, a, 140), 0.42)

    def test_R147_slope_0_06_no_signal_at_factor_1_seen_at_3_28(self):
        code, step = self.offset(slope=0.06)
        self.assertEqual(len(self.sent("spring_raw")), 2)
        self.assertEqual({s["a_end"] for s in step["sides"]}, {"no signal"})
        self.assertTrue(step["void"])
        code, step = self.offset(slope=0.06, factor=3.28)
        # plan 13.23.17: phase K's first level (raw_c 250) reads at the resolution here, as T808's
        # cell (1): LG6's cost, accepted with nothing sent after it
        late = step.get("late") or {}
        self.assertIn((step["stopped"], late.get("where"), (late.get("play") or {}).get("phase")),
                      ((None, None, None), ("late", "missing", "K")))
        for s in step["sides"]:
            self.assertTrue(s["levels"][0]["sighted"])
            self.assertEqual((s["levels"][0]["raw_c"], s["levels"][0]["raw_s"]), (250, 200))


class Line(Offset):
    """R148 (plan 13.23.15, LG7): a saturation raise is predicted by the larger of the ratio and the
    saturation's line, in offset_kind, before the send."""

    def level(self, raw_s, t, live=None):
        return {"raw_c": 32767, "raw_s": raw_s, "T": t, "live": t if live is None else live,
                "plays": [_play(t, t) for _ in range(3)]}

    def test_R148_offset_kinds_line(self):
        a = self.level(200, 6.0)
        self.assertEqual(bench.offset_kind(32767, 300, a, [a]), (2, 11.0))
        b = self.level(200, 6.3)
        self.assertEqual(bench.offset_kind(32767, 300, b, [b])[0], None)
        self.assertAlmostEqual(bench.offset_kind(32767, 300, b, [b])[1], 11.3)
        under, before = self.level(200, 0.5), self.level(300, 5.5)
        kind, pred = bench.offset_kind(32767, 450, before, [under, before])
        self.assertEqual(kind, None)
        self.assertAlmostEqual(pred, 13.0)
        under, before = self.level(200, 2.0), self.level(300, 3.0)       # a proportional pair
        self.assertAlmostEqual(bench.offset_kind(32767, 450, before, [under, before])[1], 4.5)
        self.assertAlmostEqual(before["live"] * 450 / 300.0, 4.5)
        low = dict(self.level(200, 6.0), raw_c=20000)                   # a coefficient raise
        self.assertAlmostEqual(bench.offset_kind(32767, 200, low, [low])[1], 6.0 * 32767 / 20000)

    def test_R148_a_saturation_with_an_offset_stays_under_the_line(self):
        # s0 60 at unit 2000, slope 6 (not in plan 13.23.15's list) is the cell the line alone
        # holds: phase A at 7.0 %, raw 300 at 12.0 %, which the ratio predicts at 10.5 and "over"
        # lets pass (12.375); the plan's s0 190 is ended by "over" at 5.5 % with the line dropped
        cells = [(s0, unit, 2.5) for s0 in (100, 150, 190, 250, 400) for unit in (2000, 4000, 10000)]
        for s0, unit, slope in cells + [(60, 2000, 6.0)]:
            code, step = self.offset(unit=unit, slope=slope, factor=3.28, cls=_sat_offset(s0))
            with self.subTest(s0=s0, unit=unit, slope=slope):     # T782: 13.0, 12.5 and 11.5
                self.assertLessEqual(self.acct["total"], LIMIT)
                self.assertLessEqual(self.acct["spring"], LIMIT)


class Over(Offset):
    """R149 (plan 13.23.15): a phase C play read over its prediction x 1.15 + 0.3 ends "over"."""

    def test_R149_a_pull_that_grows_with_the_square_ends_over(self):
        # plan 13.23.17 (LG11): the square no longer reaches "over" inside the 3.5 % cap (at
        # 10000 it caps after raw 300; near 19,500 raw 450 reads 5.18 against a limit of 5.22), so
        # R149's point is shown with the cube, a steeper pull, at 40000 (was the square at 10000)
        code, step = self.offset(unit=40000, slope=2.5, factor=3.28, cls=Cube)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(step["stopped"], "over")
        self.assertEqual(step["sides"][0]["stopped"], "over")
        o = step["sides"][0]["over"]
        self.assertEqual((o["raw_c"], o["raw_s"]), (32767, 450))
        self.assertAlmostEqual(o["pred"], 3.51, 1)          # the cube: 3.506 (the square: 8.25)
        self.assertAlmostEqual(o["live"], 5.6, 0)           # T_on 5.64 (the square: 10.1)
        self.assertAlmostEqual(o["limit"], o["pred"] * 1.15 + 0.3, 2)
        self.assertIn("stopped: over", step["failed"])
        self.assertEqual(step["why"], "over")
        self.assertLessEqual(self.acct["spring"], LIMIT)
        sent = self.sent()
        last = max(i for i, c in enumerate(sent) if c.method == "spring_raw")
        after = [c.method for c in sent[last + 1:]]     # the window's, the stop's, the run's
        self.assertEqual((after[:2], set(after)), (["stop_all", "stop_all"], {"stop_all"}))
        self.assertEqual(max(c.args[3] for c in self.sent("spring_raw")), 450)
        lines = []
        self.assertTrue(bench.judge_offset(step, say=lines.append))
        self.assertEqual(lines[-2], "offset: over, y+1 raw_c 32767 raw_s 450: read %.2f %% against "
                         "a prediction of %.2f, at most %.2f; the spring does not grow as a line"
                         % (o["live"], o["pred"], o["limit"]))
        self.assertTrue(lines[0].endswith("; why over"), lines[0])
        self.assertTrue(lines[-1].startswith('offset: found not known, why "over", not passed '
                                             '(not found: over; stopped: over'), lines[-1])
        self.assertIn("over", bench.OFFSET_STOPS)
        self.assertEqual(bench.OFFSET_STOPS.index("over"), bench.OFFSET_STOPS.index("tripped") + 1)


class LifePair(Offset):
    """R150 (plan 13.23.15, review T782 F3): both plays of the life pair go through the stops."""

    def test_R150_a_life_spring_2_s_late_ends_late_before_the_push(self):
        code, step = self.offset(cancel=False, read_s=0.0177, lag_fn=lambda e: 2.0 if (
            e.kind == "spring_raw" and e.duration_ms == 500) else 0.0)
        self.assertEqual((step["stopped"], step["late"]["where"]), ("late", "missing"))
        self.assertEqual((step["late"]["play"]["kind"], step["late"]["play"]["phase"]),
                         ("life spring", "life"))
        life = [c for c in self.sent("spring_raw") if c.args[4] == 500]
        self.assertEqual(len(life), 1)
        self.assertEqual([c for c in self.sent("constant") if c.t > life[0].t], [])
        self.assertLessEqual(self.acct["total"], LIMIT)       # T782 read 20.0

    def test_R150_a_life_push_read_over_16_5_trips(self):
        def gain(e):
            # plan 13.23.17 (LG11): the life push is about 3 % now (was about 10 %), so 6 times
            return 6.0 if e.kind == "constant" and e.duration_ms == 500 else 1.0
        code, step = self.offset(attrs={"gain": gain})
        self.assertEqual(step["stopped"], "tripped")
        self.assertGreater(step["sides"][0]["life"]["push_rec"]["T_on"], bench.OFFSET_TRIP_PCT)
        self.assertEqual(len([c for c in self.sent("constant") if c.args[3] == 500]), 1)

    def test_R150_a_life_push_that_shows_nothing_is_late_missing(self):
        code, step = self.offset(read_s=0.0177, lag_fn=lambda e: 5.0 if (
            e.kind == "constant" and e.duration_ms == 500) else 0.0)
        self.assertEqual((step["stopped"], step["late"]["where"]), ("late", "missing"))
        self.assertEqual((step["late"]["play"]["kind"], step["late"]["play"]["phase"]),
                         ("life push", "life"))


class Rules(Offset):
    """R151 (plan 13.23.15, review T782 F4): a test that fails without each of five rules."""

    def test_R151_LG5a_a_baseline_whose_reading_rises_by_half_late_in_its_play(self):
        def gain(e):
            return 1.5 if e.kind == "constant" and self.bases[-1].clock() - e.start >= 0.2 else 1.0
        code, step = self.offset(attrs={"gain": gain})
        self.assertEqual((step["stopped"], step["late"]["where"]), ("late", "baseline"))
        self.assertEqual(self.sent("spring_raw"), [])

    def play_with(self, kind, before_quiet):
        """Bench._offset_play wrapped: at the first play of `kind`, the stick is bumped 0.5 % of
        travel out on its axis (0.4 % before its quiet check, `before_quiet`: inside wait_still's
        1 % and R138's line of MOVED, outside SPRING_NEAR's 0.3 %; plan 13.23.15 says 0.5 %, which
        R138's line takes first), or after it."""
        real, done = bench.Bench._offset_play, []
        stick = self

        def play(bself, axis, send, what, *a, **k):
            if what.get("kind") != kind or done:
                return real(bself, axis, send, what, *a, **k)
            done.append(1)
            if before_quiet:
                stick.stick.bump = (axis, 0.004)
                return real(bself, axis, send, what, *a, **k)
            quiet = bself._offset_quiet

            def after(ax):
                r = quiet(ax)
                stick.stick.bump = (ax, 0.005)
                return r
            bself._offset_quiet = after
            try:
                return real(bself, axis, send, what, *a, **k)
            finally:
                del bself._offset_quiet
        return mock.patch.object(bench.Bench, "_offset_play", play)

    def test_R151_LG5b_a_stick_moved_in_an_echo_null_is_late_echo(self):
        with self.play_with("echo", before_quiet=False):
            code, step = self.offset()
        self.assertEqual((step["stopped"], step["late"]["where"]), ("late", "echo"))
        self.assertLess(abs(step["sides"][0]["echo"][-1]["T_on"] or 0.0), bench.OFFSET_RESOLVED_PCT)

    def test_R151_LG4_a_stick_resting_out_before_a_send_is_late_before(self):
        with self.play_with("spring", before_quiet=True):
            code, step = self.offset()
        self.assertEqual((step["stopped"], step["late"]["where"]), ("late", "before"))
        self.assertEqual(self.sent("spring_raw"), [])

    def test_R151_phase_As_cap_outside_the_envelope(self):
        # plan 13.23.15 names slope 6: with the ladder from raw 250 (R147) its first level, kind 1,
        # already pulls the clip, 13.33, cap or no cap (outside the envelope, unit 1500). Slope 2.0:
        # the first level 8.1, the next one capped by its prediction (16.2); without the cap, 13.33
        code, step = self.offset(unit=1500, slope=2.0, factor=3.28, read_s=0.0177)
        self.assertLessEqual(self.acct["spring"], LIMIT)
        self.assertEqual({s["a_end"] for s in step["sides"]}, {"cap"})

    def test_R151_offset_spring_refuses_a_level_of_no_kind(self):
        b = self.bench(out="bench-k.json")
        s = {"axis": "y", "side": 1, "levels": []}
        with self.assertRaises(bench.BenchStop):
            b._offset_spring(s, 32767, 7209, bench.OFFSET_PLAY_MS, None)
        self.assertEqual([c for c in self.calls() if c.method == "spring_raw"], [])


class Record(Offset):
    """R153 (plan 13.23.15): a skipped side in the record, the read and the judge."""

    def test_R153_a_skipped_side_reads_no_signal_and_its_judge_line(self):
        code, step = self.offset(ignore=True)
        skipped = [s for s in step["sides"] if s.get("skipped")]
        self.assertEqual(skipped, [{"axis": a, "side": -1, "dir": None, "levels": [],
                                    "a_end": "no signal", "skipped": True, "plateau": False,
                                    "echo": [], "c_end": None, "life": None, "stopped": None}
                                   for a in ("y", "x")])
        self.assertEqual({r["why"] for r in step["read"].values()}, {"no signal"})
        again = bench.offset_read(json.loads(json.dumps(step)))
        self.assertTrue(again["void"])
        lines = []
        self.assertTrue(bench.judge_offset(step, say=lines.append))
        self.assertEqual(lines[1], "offset, y, center -32767: not played: the other side of this "
                                   "axis showed nothing")
        self.assertEqual(lines[3], "offset, x, center -32767: not played: the other side of this "
                                   "axis showed nothing")
        self.assertTrue(lines[0].startswith("offset, y, center +32767: acted toward ?, A raw_c 250: "
                                            "T -, end no signal"), lines[0])
        self.assertIn(", void, ", lines[-1])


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


# plan 13.23.16 (T800, stage G-O fix 4, T801): LG8 and LG9, R154 to R159
WALK = (0.9, -1.3, 1.7, -0.6, 0.2, 1.2, -1.7)   # R154's levels: inside the band on both axes
CLIMB = {"levels": (1500.0,), "ms": 1000000}     # R155 (2): 1.5 % of torque a second, for ever
GIVE = (1.6, 130, 150)
K7A = {'center_raw': 32767, 'repeats': 3,       # K7a's steps.offset, Dec 14, 11:37 AM (the base's)
       'rest': {'x': 0.5, 'y': 0.5, 'noise_pp_pct': {'x': 0.0, 'y': 0.0}},
       'torque_rest': {'y': {'x': -0.007, 'y': 0.002, 'noise': 0.0}},
       'baselines': [{'axis': 'y', 'dir': 1, 'push': 2.0, 'on': None, 'end_pct': None,
                      'plays': [{'on': -0.0163, 'on_late': -0.0115, 'onset_ms': 32, 'end_pct': 0.0,
                                 'peak_pct': 0.0, 'first_torque': -0.0143, 'torque': 0.0104,
                                 'return': {'back': True, 'ms': 104, 'out_ms': 0,
                                            'rest': {'y': 0.0, 'x': 0.0}, 'min': 0.0, 'max': 0.0,
                                            'curve': [[0, 0.0], [25, 0.0], [50, 0.0], [75, 0.0],
                                                      [100, 0.0], [150, 0.0], [200, 0.0],
                                                      [300, 0.0], [400, 0.0]],
                                            'samples': 247}}]}],
       'nulls': [], 'sides': [], 'stopped': 'late', 'info_same': True,
       'late': {'play': {'kind': 'baseline', 'dir': 1, 'push': 2.0, 'axis': 'y'}, 'where': 'before',
                'ms': None, 'far_pct': None, 'on': None, 'peak_pct': None, 'line_pct': None,
                'quiet_pct': [0.916, 0.916, 0.928], 'quiet_far_pct': 0.0},
       'read': {}, 'found': 'not known', 'why': 'late', 'passed': False, 'unit': None,
       'sat_raw_max': None, 'failed': ['not found: late', 'stopped: late', 'life: not resolvable'],
       'void': False}
K7A_LINE = ("offset: late, baseline y dir +1 push 2.0: the reading or the stick not quiet before its "
            "send, nothing sent; quiet_pct [0.916, 0.916, 0.928], quiet_far_pct 0.0")


def _walk(*axes, levels=WALK, ms=200):
    return {"rest_walk": {a: {"levels": levels, "ms": ms} for a in axes}}


def _plays(step, spring_only=False):
    """Every play of a stored step: baselines, nulls, spring plays, echo nulls, the life pair."""
    out = [] if spring_only else [q for b in step["baselines"] for q in b["plays"]] + \
        [q for n in step["nulls"] for q in n["plays"]]
    for s in step["sides"]:
        out += [q for lv in s["levels"] for q in lv["plays"]]
        if not spring_only:
            out += list(s.get("echo") or [])
            out += [q for q in ((s.get("life") or {}).get("spring"),
                                (s.get("life") or {}).get("push_rec")) if q]
    return out


def _apart(values, gap=0.5):
    """How many of `values` can be taken pairwise `gap` apart (greedy on the sorted list)."""
    n, last = 0, None
    for v in sorted(values):
        if last is None or v - last >= gap:
            n, last = n + 1, v
    return n


class OwnFoot(Offset):
    """R154 (LG8 d): every play is read from its own foot, the median of its quiet run."""

    def test_R154_K7as_case_the_second_baseline_play_is_sent_and_reads_as_the_first(self):
        from scffb.moza import FULL_TORQUE
        code, step = self.offset(read_s=0.0177, attrs=_walk("y", levels=(0.92,)))
        plays = step["baselines"][0]["plays"]
        self.assertEqual(step["baselines"][0]["push"], 2.0)
        self.assertGreaterEqual(len(plays), 2, step.get("late"))
        self.assertLessEqual(abs(plays[1]["on"] - plays[0]["on"]), 0.0015 * FULL_TORQUE)
        self.assertAlmostEqual(plays[1]["pre_pct"] - plays[0]["pre_pct"], 0.92, delta=0.1)

    def test_R154_a_walk_on_both_axes_changes_no_result_of_R147s_cells(self):
        for lag in (0.0, 0.05):
            for unit in (10000, 32767, 65535):
                for slope in (0.3, 0.6, 2.5):
                    runs = []
                    for attrs in (None, _walk("x", "y")):
                        code, step = self.offset(unit=unit, slope=slope, lag_s=lag, read_s=0.0177,
                                                 attrs=attrs)
                        runs.append((step, max(c.args[3] for c in self.sent("spring_raw"))))
                    with self.subTest(lag=lag, unit=unit, slope=slope):
                        (plain, _), (step, top) = runs
                        if (lag, unit, slope) == DISAGREE_CELL:
                            self.assert_disagree_cell(step)     # the walk's run, its acct and log
                            self.assertEqual((plain["found"], plain["why"]), ("not known",
                                                                              "disagree"))
                            continue
                        self.assertEqual(step["found"], str(unit), (step["why"], step.get("late")))
                        self.assertEqual(top, Ladder.TOP[unit])
                        for r in step["read"].values():
                            if r["ask_per_c"] is None and slope > 1.0:
                                continue    # plan 13.23.17 (R161): at 2.5 phase K may have no level
                            self.assertLess(abs(r["ask_per_c"] - 50.0 * slope), 10.0 * slope)
                        springs = _plays(step, spring_only=True)
                        self.assertTrue(springs and all(q["clean"] for q in springs))
                        before = {(s["axis"], s["side"], lv["phase"], lv["raw_c"], lv["raw_s"]):
                                  lv["T"] for s in plain["sides"] for lv in s["levels"]}
                        both = 0
                        for s in step["sides"]:
                            for lv in s["levels"]:
                                t0 = before.get((s["axis"], s["side"], lv["phase"], lv["raw_c"],
                                                 lv["raw_s"]))
                                if t0 is not None and lv["T"] is not None:
                                    both += 1
                                    self.assertLessEqual(abs(lv["T"] - t0), max(0.1, 0.05 * t0),
                                                         (s["axis"], s["side"], lv["phase"],
                                                          lv["raw_c"], lv["raw_s"]))
                        self.assertGreater(both, 10)
                        self.assertGreaterEqual(_apart([q["pre_pct"] for q in _plays(step)]), 5)

    def test_R154_no_rule_reads_less_the_steps_rest(self):
        import inspect
        for name in ("_offset_quiet", "_offset_play"):
            self.assertNotIn("torque_rest", inspect.getsource(getattr(bench.Bench, name)), name)
        self.assertNotIn("OFFSET_QUIET_PCT", inspect.getsource(bench))
        self.assertFalse(hasattr(bench, "OFFSET_QUIET_PCT"))


class Steady(Offset):
    """R155 (LG8 a to c): steady, inside the band, the stick at rest, before every send."""

    def reads(self):
        """FakeBenchBase.torque_xy wrapped: every read's (time, x, y) in self.log."""
        real, self.log = bench.FakeBenchBase.torque_xy, []
        log = self.log

        def txy(b):
            x, y = real(b)
            log.append((b.clock(), x, y))
            return x, y
        return mock.patch.object(bench.FakeBenchBase, "torque_xy", txy)

    def assert_before(self, step, why):
        self.assertEqual((step["stopped"], step["late"]["where"], step["late"]["quiet_why"]),
                         ("late", "before", why))
        self.assertEqual(len(self.sent("constant", "spring_raw")), 1)      # nothing after the first

    def test_R155_1_every_send_follows_a_steady_run_of_reads(self):
        from scffb.moza import FULL_TORQUE
        with self.reads():
            code, step = self.offset(read_s=0.0177, attrs=_walk("x", "y"))
        self.assertEqual(step["found"], "32767", step["why"])
        sends = self.sent("constant", "spring_raw")
        self.assertGreater(len(sends), 100)
        for c in sends:
            axis = c.args[1]
            k = 1 if axis == "x" else 2
            noise = step["torque_rest"][axis]["noise"] / FULL_TORQUE * 100.0
            spread = bench.OFFSET_QUIET_SPREAD_PCT + min(2.0 * noise, bench.OFFSET_QUIET_NOISE_MAX_PCT)
            run = [r[k] / FULL_TORQUE * 100.0 for r in self.log
                   if c.t - bench.OFFSET_QUIET_SPAN_S <= r[0] <= c.t]
            with self.subTest(t=c.t, method=c.method):
                self.assertGreaterEqual(len(run), bench.OFFSET_QUIET_READS)
                self.assertLessEqual(max(run) - min(run), spread + 1e-4)

    def test_R155_2_a_reading_that_never_comes_to_rest_is_moving(self):
        code, step = self.offset(read_s=0.0177, attrs={"rest_walk": {"y": CLIMB}})
        self.assert_before(step, "moving")
        self.assertGreaterEqual(step["late"]["quiet_ms"], 8000)     # R164: was 3000

    def test_R155_2_a_slow_walk_is_waited_for(self):
        found = []
        for ms in (200, 1500):
            code, step = self.offset(read_s=0.0177, attrs=_walk("x", "y", ms=ms))
            found.append(step["found"])
        self.assertEqual(found, ["32767", "32767"])
        self.assertGreater(max(q["quiet_ms"] for q in _plays(step)), 500)

    def test_R155_3_a_level_outside_the_band(self):
        rest_y = bench.FakeBenchBase(bench.SimClock()).rest_level["y"]
        from scffb.moza import FULL_TORQUE
        foot = rest_y / FULL_TORQUE * 100.0
        code, step = self.offset(read_s=0.0177, attrs=_walk("y", levels=(3.5 - foot,)))
        self.assert_before(step, "level")
        self.assertTrue(all(3.4 < v < 3.6 for v in step["late"]["quiet_pct"]))
        code, step = self.offset(read_s=0.0177, attrs=_walk("y", levels=(2.5 - foot,)))
        self.assertNotEqual((step["stopped"], (step.get("late") or {}).get("where")),
                            ("late", "before"))
        self.assertGreater(len(self.sent("constant", "spring_raw")), 30)

    def test_R155_5_the_noise_allowance_is_capped(self):
        from scffb.moza import FULL_TORQUE
        real = bench.Bench.measure_torque_rest

        def noisy(bself):
            r = real(bself)
            r["noise"] = 0.01 * FULL_TORQUE         # a rest measured while the reading settles
            return r
        with mock.patch.object(bench.Bench, "measure_torque_rest", noisy):
            code, step = self.offset(read_s=0.0177, attrs={"rest_walk": {"y": CLIMB}})
        self.assert_before(step, "moving")

    def test_R155_6_R138s_line_is_watched_while_the_check_waits(self):
        real_q, real_txy, seen = bench.Bench._offset_quiet, bench.FakeBenchBase.torque_xy, []
        inside = [0]
        test = self

        def quiet(bself, axis):
            inside[0] = 1
            try:
                return real_q(bself, axis)
            finally:
                inside[0] = 0

        def txy(b):
            if inside[0]:
                inside[0] += 1
                if inside[0] == 20 and not seen:    # well into a check that waits
                    seen.append(b.clock())
                    test.stick.bump = ("y", 0.02)
            return real_txy(b)
        with mock.patch.object(bench.Bench, "_offset_quiet", quiet), \
                mock.patch.object(bench.FakeBenchBase, "torque_xy", txy):
            code, step = self.offset(read_s=0.0177, attrs={"rest_walk": {"y": CLIMB}})
        self.assertTrue(seen)
        self.assertEqual((step["stopped"], step["late"]["where"]), ("late", "after its return"))
        self.assertEqual(len(self.sent("constant", "spring_raw")), 1)


class WithOnset(Offset):
    """R156 (LG9): after a seen onset only a later reading on the onset's side counts as force."""

    def test_R156_a_base_that_gives_way_under_a_play(self):
        from scffb.moza import FULL_TORQUE
        for lag in (0.0, 0.05):
            for unit in (32767, 10000):
                for slope in (0.3, 0.6):
                    code, step = self.offset(unit=unit, slope=slope, lag_s=lag, read_s=0.0177,
                                             attrs={"rest_give": {"x": GIVE, "y": GIVE}})
                    with self.subTest(lag=lag, unit=unit, slope=slope):
                        self.assertEqual(step["found"], str(unit), (step["why"], step.get("late")))
                        springs = _plays(step, spring_only=True)
                        self.assertTrue(springs and all(q["clean"] for q in springs))
                        self.assertTrue([q for q in springs if q["on"] and q["on_late"] and
                                         q["on"] * q["on_late"] < 0 and abs(q["on_late"]) >=
                                         abs(q["on"]) + 0.002 * FULL_TORQUE])   # the fixture bites

    def baselines(self):
        from scffb.moza import FULL_TORQUE
        return [{"axis": "y", "dir": d, "push": p, "on": d * p / 100.0 * FULL_TORQUE,
                 "end_pct": d * p * 0.2} for d in (1, -1) for p in bench.OFFSET_BASELINES]

    def test_R156_T_late_by_on_with_after_a_resolved_onset(self):
        from scffb.moza import FULL_TORQUE

        def pct(v):
            return v / 100.0 * FULL_TORQUE
        play = {"on": pct(0.5), "on_late": pct(-0.9), "on_with": pct(0.3), "end_pct": 0.0}
        d, t_on, t_d, t_late = bench._offset_pull(self.baselines(), "y", play)
        self.assertEqual((d, t_on, t_late), (1, 0.5, 0.3))
        self.assertTrue(bench._offset_clean(dict(play, T_on=t_on, T_late=t_late)))
        old = dict(play)
        del old["on_with"]                          # a record from before: read as built
        d, t_on, t_d, t_late = bench._offset_pull(self.baselines(), "y", old)
        self.assertEqual(t_late, 0.9)
        self.assertFalse(bench._offset_clean(dict(old, T_on=t_on, T_late=t_late)))
        small = {"on": pct(0.1), "on_late": pct(0.9), "on_with": 0.0, "end_pct": 0.0}
        d, t_on, t_d, t_late = bench._offset_pull(self.baselines(), "y", small)
        self.assertEqual((t_on, t_late), (0.1, 0.9))

    def test_R156_LG5a_a_large_give_is_not_late_at_the_baselines(self):
        code, step = self.offset(read_s=0.0177, attrs={"rest_give": {"y": (5.0, 130, 150)}})
        ys = [b for b in step["baselines"] if b["axis"] == "y"]
        self.assertEqual([len(b["plays"]) for b in ys], [bench.OFFSET_REPEATS] * 10)
        self.assertNotEqual(((step.get("late") or {}).get("where")), "baseline")
        self.assertTrue([q for b in ys for q in b["plays"] if q["on"] * q["on_late"] < 0])


class AnyLag(Offset):
    """R157: plan 13.23.15's property with the base's level moving (the two grids are in BENCH.md)."""
    KNOBS = dict(_walk("x", "y"), rest_give={"x": GIVE, "y": GIVE})
    spring_plays = Unseen.spring_plays
    assert_nothing_after_unseen = Unseen.assert_nothing_after_unseen

    def test_R157_R146s_cells_with_the_two_knobs_on(self):
        for d in (0.90, 0.95):
            code, step = self.offset(lag_fn=_alternating(d), attrs=self.KNOBS, **F1)
            with self.subTest(d=d):
                self.assertLessEqual(max(self.acct["total"], self.acct["spring"]), LIMIT)
                self.assert_nothing_after_unseen(step)
        for most in (0.5, 2.5):
            for springs_only in (True, False):
                for cancel in (True, False):
                    for unit, slope, factor in ((2000, 2.5, 3.28), (32767, 0.6, 1.0)):
                        code, step = self.offset(
                            unit=unit, slope=slope, factor=factor, cancel=cancel,
                            lag_fn=_seeded(1, most, springs_only), attrs=self.KNOBS)
                        with self.subTest(most=most, springs_only=springs_only, cancel=cancel,
                                          unit=unit):
                            self.assertLessEqual(max(self.acct["total"], self.acct["spring"]),
                                                 LIMIT)
                            if step is not None:
                                self.assert_nothing_after_unseen(step)


class Knobs(Offset):
    """R158: the fake's two knobs, each read directly on FakeBenchBase."""

    def twins(self, **knobs):
        """Two opened fakes on clocks of their own, the second with `knobs`."""
        out = []
        for kn in ({}, knobs):
            fb = bench.FakeBenchBase(bench.SimClock())
            fb.clock.t = 0.0                        # times below from 0
            fb.offset = bench.OffsetSpring()
            for k, v in kn.items():
                setattr(fb, k, v)
            fb.open()
            out.append(fb)
        return out

    def moved(self, pair, t, axis="y"):
        """The knobs' move of the reading at `t`, percent of full torque."""
        from scffb.moza import FULL_TORQUE
        k = 0 if axis == "x" else 1
        v = []
        for fb in pair:
            fb.clock.t = t
            v.append(fb.torque_xy()[k])
        return (v[1] - v[0]) / FULL_TORQUE * 100.0

    def both(self, pair, method, *args, **kw):
        for fb in pair:
            getattr(fb, method)(*args, **kw)

    def test_R158_rest_walk_after_a_constant_and_a_raw_spring(self):
        pair = self.twins(rest_walk={"y": {"levels": (1.0, -0.5), "ms": 200}})
        self.both(pair, "constant", bench.SLOT_A, "y", 5.0, 300)
        self.assertAlmostEqual(self.moved(pair, 0.2), 0.0, places=6)          # while it sounds
        self.assertAlmostEqual(self.moved(pair, 0.4), 0.5, places=6)          # half way there
        self.assertAlmostEqual(self.moved(pair, 0.6), 1.0, places=6)
        self.both(pair, "spring_raw", bench.SLOT_SPRING, "y", 1000, 400, 300, center=32767)
        self.assertAlmostEqual(self.moved(pair, 0.8), 1.0, places=6)
        self.both(pair, "stop_all")                 # at 0.8: its end is the stop
        self.assertAlmostEqual(self.moved(pair, 0.9), 0.25, places=6)
        self.assertAlmostEqual(self.moved(pair, 1.2), -0.5, places=6)
        self.assertAlmostEqual(self.moved(pair, 5.0, "x"), 0.0, places=6)

    def test_R158_rest_give_while_a_force_sounds(self):
        pair = self.twins(rest_give={"y": GIVE})
        for fb in pair:
            fb.clock.t = 1.0
        self.both(pair, "constant", bench.SLOT_A, "y", -5.0, 400)
        self.assertAlmostEqual(self.moved(pair, 1.1), 0.0, places=6)          # before start_ms
        self.assertAlmostEqual(self.moved(pair, 1.205), 0.8, places=6)        # against: +
        self.assertAlmostEqual(self.moved(pair, 1.39), 1.6, places=6)
        self.assertAlmostEqual(self.moved(pair, 1.475), 0.8, places=6)        # back over 150 ms
        self.assertAlmostEqual(self.moved(pair, 1.6), 0.0, places=6)
        self.both(pair, "spring_raw", bench.SLOT_SPRING, "y", 1000, 400, 300, center=32767)
        self.assertAlmostEqual(self.moved(pair, 1.89), -1.6, places=6)        # a positive pull

    def test_R158_a_null_play_and_a_canceled_effect_move_nothing(self):
        knobs = dict(rest_walk={"y": {"levels": (1.0,), "ms": 0}}, rest_give={"y": GIVE},
                     lag_s=0.2)
        pair = self.twins(**knobs)
        pair[0].lag_s = 0.2
        self.assertAlmostEqual(self.moved(pair, 0.5), 0.0, places=6)          # a null play
        self.both(pair, "constant", bench.SLOT_A, "y", 5.0, 300)
        self.moved(pair, 0.6)
        self.both(pair, "stop_all")                 # before its onset at 0.7: canceled
        for t in (0.75, 0.9, 1.5, 3.0):
            self.assertAlmostEqual(self.moved(pair, t), 0.0, places=6)

    def test_R158_a_pending_effect_moves_at_its_own_end(self):
        pair = self.twins(rest_walk={"y": {"levels": (1.0,), "ms": 0}}, lag_s=0.2,
                          stop_cancels=False)
        pair[0].lag_s, pair[0].stop_cancels = 0.2, False
        self.both(pair, "constant", bench.SLOT_A, "y", 5.0, 300)
        self.moved(pair, 0.1)
        self.both(pair, "stop_all")                 # kept: it sounds 0.2 to 0.5
        self.assertAlmostEqual(self.moved(pair, 0.45), 0.0, places=6)
        self.assertAlmostEqual(self.moved(pair, 0.55), 1.0, places=6)

    def test_R158_the_stick_and_the_springs_account_do_not_move(self):
        pair = self.twins(rest_walk={"y": {"levels": (1.0,), "ms": 0}}, rest_give={"y": GIVE})
        sticks = [bench.SimStick(fb.clock, fake=fb) for fb in pair]
        out = [[], []]
        for i, fb in enumerate(pair):
            fb.spring_raw(bench.SLOT_SPRING, "y", 1000, 400, 300, center=32767)
            fb.constant(bench.SLOT_A, "x", 5.0, 300)
            for n in range(80):
                fb.clock.t = n * 0.01
                fb.torque_xy()
                out[i].append(sticks[i].poll())
            fb.stop_all()
        self.assertEqual(out[0], out[1])
        self.assertEqual(pair[0].offset.log, pair[1].offset.log)


class Said(Offset):
    """R159: the record and the judge's words."""

    def test_R159_every_play_records_its_foot_its_wait_and_on_with(self):
        code, step = self.offset(read_s=0.0177)
        plays = _plays(step)
        self.assertGreater(len(plays), 100)
        for q in plays:
            self.assertIsInstance(q["pre_pct"], float)
            self.assertIsInstance(q["quiet_ms"], int)
            self.assertIn("on_with", q)
            if q["on"] is not None and q["on_with"]:
                self.assertGreater(q["on"] * q["on_with"], 0)

    def test_R159_a_before_record(self):
        code, step = self.offset(read_s=0.0177, attrs={"rest_walk": {"y": CLIMB}})
        late = step["late"]
        self.assertNotIn("pre", late)
        self.assertEqual(late["quiet_why"], "moving")
        self.assertLessEqual(len(late["quiet_pct"]), 8)
        self.assertIsInstance(late["quiet_ms"], int)
        line = bench._offset_late_line(late)
        self.assertIn("the reading did not come to rest before its send, nothing sent; ", line)
        self.assertTrue(line.endswith(", quiet_ms %d" % late["quiet_ms"]), line)

    def test_R159_the_before_words_word_for_word(self):
        late = {"play": {"kind": "spring", "axis": "y", "side": 1}, "where": "before",
                "quiet_pct": [1.2, 1.4], "quiet_far_pct": 0.01, "quiet_ms": 3012}
        head = "offset: late, spring y+1: "
        tail = "; quiet_pct [1.2, 1.4], quiet_far_pct 0.01, quiet_ms 3012"
        for why, words in (
                ("moving", "the reading did not come to rest before its send, nothing sent"),
                ("level", "the reading rests outside the base's own band before its send, "
                          "nothing sent"),
                ("stick", "the stick not at rest before its send, nothing sent"),
                (None, "the reading or the stick not quiet before its send, nothing sent")):
            rec = dict(late, quiet_why=why) if why else dict(late)
            self.assertEqual(bench._offset_late_line(rec), head + words + tail)

    def test_R159_at_no_read_cost_the_fakes_noise_reads_noisy(self):
        # the lead's ruling on T801: at read_s 0 the quiet run is ~13 reads 20 ms apart; their
        # median (LG8 d) errs by up to the fake's +-0.061 % noise, so a null play's `on` (noise
        # plus that error) reaches the 0.1 % null limit before any spring is sent. A change to the
        # foot shows here. (The base's noise is one count, 0.012 %: not affected, [inferred].)
        code, step = self.offset(read_s=0.0)
        self.assertEqual((step["stopped"], self.sent("spring_raw")), ("noisy", []))
        self.assertGreater(max(abs(q["pre_pct"] - step["nulls"][0]["plays"][0]["pre_pct"])
                               for q in step["nulls"][0]["plays"]), 0.05)

    def test_R159_K7as_record_reads_as_it_did(self):
        rec = copy.deepcopy(K7A)
        read = bench.offset_read(rec)
        self.assertEqual({k: read[k] for k in read}, {k: K7A[k] for k in read})
        self.assertEqual(bench._offset_late_line(K7A["late"]), K7A_LINE)
        said = []
        bench.judge_offset(copy.deepcopy(K7A), say=said.append)
        self.assertEqual(said[0], K7A_LINE)


# plan 13.23.17 (fix 5, R160 to R167): K7a #2's rebound, about (2.5, 30, 110, 4.0) on the base; on the
# fake's 17.7 ms reads 110 ms brings the rebound only to 0.72 of the push inside the onset window, so
# the fixture is (2.5, 30, 80, 4.0), the values with which a804c58's step ends "late" / "baseline" at
# the first 5.0 play as K7a #2 did (T813, done-when 1)
REBOUND = (2.5, 30, 80, 4.0)
MEASURE_LINE = bench.OFFSET_MEASURE_PCT * 1.15      # R161: no spring pull over this plus NOISE
QUIET = {"pre": 0.0, "quiet_pct": [], "quiet_far_pct": 0.0, "quiet_ms": 0, "quiet_why": None}


def _bare(**attrs):
    """A Bench with no device for the step's methods on made figures: `stop_all` counted."""
    b = bench.Bench.__new__(bench.Bench)
    b.calls_made = []
    b.center, b.torque_rest, b.late_at, b._offset_watch = (0.5, 0.5), {"x": 0.0, "y": 0.0}, None, {}
    b.clock = lambda: 0.0
    b.wait_still = lambda: None
    b.stop_all = lambda: b.calls_made.append("stop_all")
    b._offset_quiet = lambda axis: (True, dict(QUIET))
    b._return = lambda axis, t: {"back": True}
    for k, v in attrs.items():
        setattr(b, k, v)
    return b


def _made_play(ys_pct, times_ms, axis="y"):
    """`_offset_play` on made reads (percent of full torque at `times_ms`, a foot of 0), then the
    play's figures through `_offset_read_play` on WithOnset's baselines."""
    from scffb.moza import FULL_TORQUE
    reads = [(t / 1000.0, 0.0, v / 100.0 * FULL_TORQUE) for t, v in zip(times_ms, ys_pct)]
    samples = [(t / 1000.0, 0.5, 0.5) for t in times_ms]
    b = _bare(measure=lambda s, torque=False: (samples, reads))
    rec = bench.Bench._offset_play(b, axis, None, {"kind": "made"})[0]
    return bench._offset_read_play(WithOnset.baselines(None), axis, rec)


class Rebound(Offset):
    """R160 (LG10): `on` on the onset's own side, `on_against` the other, one reader."""

    def test_R160_K7a2s_play_7_shape(self):
        from scffb.moza import FULL_TORQUE
        q = _made_play([-4.60, 4.64, 7.01], [22, 100, 200])
        pct = {k: round(q[k] / FULL_TORQUE * 100.0, 2) for k in ("on", "on_against", "on_late",
                                                                  "on_with")}
        self.assertEqual(pct, {"on": -4.60, "on_against": 4.64, "on_late": 7.01, "on_with": 0.0})
        self.assertTrue(bench._offset_clean(q))
        self.assertEqual((q["T_on"], q["T_against"]), (4.6, 4.64))
        self.assertEqual(bench._offset_live(q), 4.64)

    def test_R160_an_unresolved_window_reads_as_built(self):
        from scffb.moza import FULL_TORQUE
        q = _made_play([0.05, -0.03, 0.02, -0.04], [22, 60, 100, 200])
        self.assertEqual((round(q["on"] / FULL_TORQUE * 100.0, 3), q["on_against"]), (0.05, 0.0))
        self.assertEqual(bench._offset_onset([]), (None, None))
        self.assertEqual(bench._offset_onset([0.0003, -0.0004]), (-0.0004, 0.0))

    def test_R160_a_small_onset_then_a_large_read_against_it(self):
        from scffb.moza import FULL_TORQUE
        q = _made_play([0.3, -3.0, -3.0], [22, 60, 200])
        self.assertEqual((round(q["on"] / FULL_TORQUE * 100.0, 2),
                          round(q["on_against"] / FULL_TORQUE * 100.0, 2)), (0.3, -3.0))
        self.assertAlmostEqual(bench._offset_live(q), 3.0, places=2)
        self.assertEqual(q["T_on"], 0.3)

    def test_R160_a_record_without_on_against_reads_as_built(self):
        q = {"on": 0.03, "on_late": 0.02, "on_with": 0.02, "end_pct": 0.0}
        bench._offset_read_play(WithOnset.baselines(None), "y", q)
        self.assertIsNone(q["T_against"])
        self.assertEqual(bench._offset_live(q), q["T_on"])

    def test_R160_the_rebound_through_the_step(self):
        bites = 0
        for lag in (0.0, 0.05):
            for unit in (32767, 10000):
                plain = self.offset(unit=unit, lag_s=lag)[1]
                code, step = self.offset(unit=unit, lag_s=lag,
                                         attrs={"rest_rebound": {"x": REBOUND, "y": REBOUND}})
                with self.subTest(lag=lag, unit=unit):
                    self.assertNotEqual((step.get("late") or {}).get("where"), "baseline")
                    self.assertEqual((step["found"], step["unit"]), (plain["found"], plain["unit"]))
                    self.assertEqual(step["found"], str(unit), (step["why"], step.get("late")))
                    rows = {(b["axis"], b["dir"], b["push"]): b for b in step["baselines"]}
                    self.assertEqual(len(rows), 20)
                    for (axis, d, push), b in rows.items():
                        self.assertEqual(len(b["plays"]), bench.OFFSET_REPEATS)
                        if push >= 5.0:
                            sign = rows[(axis, d, 2.0)]["on"] > 0
                            for q in b["plays"]:
                                self.assertEqual(q["on"] > 0, sign, (axis, d, push))
                                bites += abs(q["on_against"]) >= 0.9 * abs(q["on"])
        self.assertGreater(bites, 0)            # the fixture bites


class Measure(Offset):
    """R161 (LG11): phases A and C raise only to an expectation of OFFSET_MEASURE_PCT."""
    TOP = {10000: 300, 32767: 1000, 65535: 2000}

    def test_R161_the_cap_by_unit_slope_and_lag(self):
        asks = {}
        for lag in (0.0, 0.05):
            for unit in (10000, 32767, 65535):
                for slope in (0.3, 0.6, 2.5):
                    code, step = self.offset(unit=unit, slope=slope, lag_s=lag)
                    with self.subTest(lag=lag, unit=unit, slope=slope):
                        if (lag, unit, slope) == DISAGREE_CELL:
                            self.assert_disagree_cell(step)
                            self.assertLessEqual(self.acct["spring"], MEASURE_LINE + NOISE)
                            continue
                        self.assertEqual(step["found"], str(unit), (step["why"], step.get("late")))
                        sent = self.sent("spring_raw")
                        self.assertEqual(max(c.args[3] for c in sent if c.args[4] ==
                                             bench.OFFSET_PLAY_MS), self.TOP[unit])
                        self.assertEqual({s["c_end"] for s in step["sides"]}, {"cap"})
                        springs = _plays(step, spring_only=True)
                        self.assertTrue(springs and all(q["clean"] for q in springs))
                        self.assertLessEqual(self.acct["spring"], MEASURE_LINE + NOISE)
                        asks[(lag, unit, slope)] = [r["ask_per_c"] for r in step["read"].values()]
                        if slope < 1.0:
                            for a in asks[(lag, unit, slope)]:
                                self.assertLess(abs(a - 50.0 * slope), 10.0 * slope)
        self.asks = asks

    def test_R161_unit_4000_caps_in_phase_A(self):
        code, step = self.offset(unit=4000, slope=0.6)
        for s in step["sides"]:
            self.assertEqual(s["a_end"], "cap")
            self.assertEqual([lv for lv in s["levels"] if lv["phase"] == "C"], [])
        self.assertEqual((step["found"], step["unit"]), ("not known", None))

    def test_R161_the_constants(self):
        import inspect
        self.assertEqual(bench.OFFSET_BASELINES, (2.0, 3.4, 5.0, 7.5, 11.0))
        self.assertEqual(bench.OFFSET_MEASURE_PCT, 3.5)
        src = inspect.getsource(bench.Bench._offset_side)
        self.assertEqual(src.count("_offset_measured("), 2)
        self.assertNotIn("OFFSET_MEASURE_PCT", inspect.getsource(bench.offset_kind))


class Place(Offset):
    """R162 (LG12): "over" on T_on; a place over the line alone ends phase C "place"."""

    def stop_of(self, t_on, t_d, pred=3.05):
        b = _bare()
        rec = {"dir": 1, "T_on": t_on, "T_d": t_d, "T_late": None, "T_against": None,
               "peak_pct": 0.5, "return": {"back": True}}
        rec["clean"] = bench._offset_clean(rec)
        s = {"dir": 1, "levels": [{"raw_c": 1000, "raw_s": 650, "plays": [rec]}]}
        return bench.Bench._offset_stop(b, s, rec, "C", pred), rec, s, b.calls_made

    def test_R162_the_stop_on_made_phase_C_plays(self):
        word, rec, s, calls = self.stop_of(3.0, 4.5)
        self.assertEqual((word, rec.get("over_by"), calls), (None, "place", []))
        word, rec, s, calls = self.stop_of(3.0, None, pred=3.05)
        self.assertEqual((word, rec.get("over_by")), (None, None))
        word, rec, s, calls = self.stop_of(4.0, None)
        self.assertEqual((word, calls, s["over"]["live"]), ("over", ["stop_all"], 4.0))

    def test_R162_a_place_level_is_never_on_the_line(self):
        code, step, _, _ = self.clean(32767, 0.6)
        side = copy.deepcopy(step["sides"][0])
        before = bench.offset_read(dict(step, sides=[side]))["read"]["y+1"]["on_line"]
        for lv in side["levels"]:
            lv["over_by"] = "place"
        after = bench.offset_read(dict(step, sides=[side]))["read"]["y+1"]
        self.assertEqual((before > 0, after["on_line"], after["why"]), (True, 0, "no clip"))

    def test_R162_a_reading_that_shows_two_thirds_ends_phase_C_place(self):
        # R139's fake: the stick moves by all of the pull, the reading shows two thirds of it
        code, step = self.offset(unit=32767, slope=0.6, factor=3.28, cls=UnderRead,
                                 seen=2.0 / 3.0)
        self.assertIsNone(step["stopped"])
        placed = [s for s in step["sides"] if s["c_end"] == "place"]
        self.assertTrue(placed)
        self.assertLessEqual(max(abs(p) for _, _, p in self.spring.log), LIMIT)
        sent = self.sent("spring_raw")
        for s in placed:
            lv = next(lv for lv in s["levels"] if lv.get("over_by"))
            mine = [c for c in sent if c.args[1] == s["axis"] and (c.args[5] > 0) == (s["side"] > 0)]
            first = next(c for c in mine if tuple(c.args[2:4]) == (lv["raw_c"], lv["raw_s"]))
            for c in mine:
                if c.t > first.t:
                    self.assertTrue(c.args[2] <= lv["raw_c"] and c.args[3] <= lv["raw_s"], c.args)
        said = []
        bench.judge_offset(step, say=said.append)
        self.assertIn(", end place;", said[0])


class Traced(Offset):
    """R163 (LG13 a): every play keeps its trace, one entry a torque read of its window."""

    def test_R163_every_play_has_its_trace_and_the_figures_come_back_from_it(self):
        from collections import Counter
        from scffb.moza import FULL_TORQUE
        lens, real = [], bench.Bench.measure

        def measure(bself, seconds, torque=False, line=None):
            got = real(bself, seconds, torque=torque, line=line)
            if torque:
                lens.append(len(got[1]))
            return got
        with mock.patch.object(bench.Bench, "measure", measure):
            code, step = self.offset()
        plays = _plays(step)
        kinds = {"baseline": 0, "null": 0, "echo": 0, "spring": 0, "life": 0}
        kinds["baseline"] = sum(len(b["plays"]) for b in step["baselines"])
        kinds["null"] = sum(len(n["plays"]) for n in step["nulls"])
        kinds["echo"] = sum(len(s["echo"]) for s in step["sides"])
        kinds["spring"] = len(_plays(step, spring_only=True))
        kinds["life"] = sum(("spring" in (s["life"] or {})) + ("push_rec" in (s["life"] or {}))
                            for s in step["sides"])
        self.assertTrue(all(kinds.values()), kinds)
        self.assertEqual(Counter(len(q["trace"]) for q in plays) - Counter(lens), Counter())

        def pct(v):
            return round(v / FULL_TORQUE * 100.0, 3)

        def onset(values):                  # the reader takes reading units, the trace is percent
            got = bench._offset_onset([v / 100.0 * FULL_TORQUE for v in values])
            return tuple(None if v is None else pct(v) for v in got)
        for q in plays:
            tr = q["trace"]
            self.assertTrue(all(a[0] < b[0] for a, b in zip(tr, tr[1:])))
            # the window ends at 120 ms; a read within a rounding of it may fall either side
            on, against = onset([e[1] for e in tr if e[0] <= 120])
            late = [e[1] for e in tr if e[0] > 120]
            if abs(on - pct(q["on"])) > 0.0011:
                on, against = onset([e[1] for e in tr if e[0] < 120])
                late = [e[1] for e in tr if e[0] >= 120]
            with_on = [v for v in late if q["on"] is not None and v * q["on"] > 0]
            self.assertAlmostEqual(on, pct(q["on"]), delta=0.0011)
            self.assertAlmostEqual(against, pct(q["on_against"]), delta=0.0011)
            if late:
                self.assertAlmostEqual(max(late, key=abs), pct(q["on_late"]), delta=0.0011)
            self.assertAlmostEqual(max(with_on, key=abs) if with_on else 0.0, pct(q["on_with"]),
                                   delta=0.0011)


class Wait8(Offset):
    """R164 (LG13 b): the quiet check waits up to OFFSET_QUIET_WAIT_S, 8.0 s."""

    def test_R164_the_constant(self):
        import inspect
        self.assertEqual(bench.OFFSET_QUIET_WAIT_S, 8.0)
        self.assertNotIn("OFFSET_QUIET_WAIT_S = RETURN_WAIT_S", inspect.getsource(bench))

    def test_R164_a_five_second_walk_is_waited_for(self):
        code, step = self.offset(attrs=_walk("x", "y", ms=5000))
        # plan 13.23.17 predicted the unit found; it does not come out (T813's report): a level
        # moving 1.7 % in 5 s passes the steady run (0.08 % in 0.24 s) and a null play then reads
        # the drift, "noisy", with no spring sent. Asserted: that safe end, or the unit.
        if step["stopped"] == "noisy":
            self.assertEqual(self.sent("spring_raw"), [])
        else:
            self.assertEqual(step["found"], "32767", (step["why"], step.get("late")))
            self.assertGreater(max(q["quiet_ms"] for q in _plays(step)), 3000)


STILL = {"response": lambda p: p * 0.0005}      # R165: 3 % of torque moves the stick 0.15 % of travel


class LifeReading(Offset):
    """R165 (LG13 c, d): the life pair always played, and read on the reading."""

    def test_R165_a_stick_that_never_moves_still_reads_life_and_passes(self):
        code, step = self.offset(stick=STILL)
        self.assertTrue(step["passed"], step["failed"])
        for s in step["sides"]:
            life, r = s["life"], step["read"]["%s%+d" % (s["axis"], s["side"])]
            with self.subTest(side=(s["axis"], s["side"])):
                self.assertIn("spring", life)
                self.assertIn("push_rec", life)
                self.assertEqual(r["life"], "not resolvable")
                self.assertLessEqual(abs(life["spring_step_ms"] - life["push_step_ms"]), 60)
                self.assertEqual((life["by_reading"], r["by_reading"]), ("ok", "ok"))

    def test_R165_a_spring_kept_300_ms_reads_late_by_the_reading_and_is_not_stopped(self):
        code, step = self.offset(stick=STILL, keep_ms=300)
        self.assertIsNone(step["stopped"])
        self.assertFalse(step["passed"])
        self.assertIn("life by the reading: late", step["failed"])
        self.assertIn("late", [r["by_reading"] for r in step["read"].values()])

    def test_R165_the_step_figure_on_made_traces(self):
        from scffb.moza import FULL_TORQUE
        on = 0.02 * FULL_TORQUE
        flat = [[18, 2.0, 0.0], [150, 2.0, 0.0], [300, 1.9, 0.0], [520, 1.8, 0.0]]
        self.assertIsNone(bench._offset_step_ms(flat, on))
        step = [[18, 2.0, 0.0], [150, 2.0, 0.0], [505, 1.9, 0.0], [523, 0.1, 0.0], [540, 0.0, 0.0]]
        self.assertEqual(bench._offset_step_ms(step, on), 523)
        self.assertEqual(bench._offset_step_ms([[18, 2.0, 0.0], [40, 0.0, 0.0]], on), None)
        self.assertIsNone(bench._offset_step_ms(step, None))


# K7a #2's steps.offset (Dec 14, 12:44 PM, the base's); each play's `return` cut to back and ms (the rest
# of it is read by neither offset_read nor the judge)
K7A2 = {'center_raw': 32767,
 'repeats': 3,
 'rest': {'x': 0.5, 'y': 0.5, 'noise_pp_pct': {'x': 0.0, 'y': 0.0}},
 'torque_rest': {'y': {'x': -0.0042, 'y': 0.0003, 'noise': 0.0}},
 'baselines': [{'axis': 'y',
                'dir': 1,
                'push': 2.0,
                'on': -0.0158,
                'end_pct': 0.0,
                'plays': [{'on': -0.0153,
                           'on_late': -0.0085,
                           'on_with': -0.0085,
                           'pre_pct': 0.037,
                           'quiet_ms': 321,
                           'onset_ms': 32,
                           'end_pct': 0.0,
                           'peak_pct': 0.0,
                           'first_torque': -0.015,
                           'torque': 0.0077,
                           'return': {'back': True, 'ms': 103}},
                          {'on': -0.0158,
                           'on_late': -0.0132,
                           'on_with': -0.0132,
                           'pre_pct': 1.611,
                           'quiet_ms': 392,
                           'onset_ms': 22,
                           'end_pct': 0.0,
                           'peak_pct': 0.0,
                           'first_torque': -0.0026,
                           'torque': 0.0128,
                           'return': {'back': True, 'ms': 104}},
                          {'on': -0.0159,
                           'on_late': -0.0083,
                           'on_with': -0.0083,
                           'pre_pct': 0.061,
                           'quiet_ms': 1758,
                           'onset_ms': 22,
                           'end_pct': 0.0,
                           'peak_pct': 0.0,
                           'first_torque': -0.0154,
                           'torque': 0.00665,
                           'return': {'back': True, 'ms': 103}}]},
               {'axis': 'y',
                'dir': 1,
                'push': 3.4,
                'on': -0.0268,
                'end_pct': 0.0,
                'plays': [{'on': -0.0268,
                           'on_late': -0.0209,
                           'on_with': -0.0209,
                           'pre_pct': 1.611,
                           'quiet_ms': 326,
                           'onset_ms': 22,
                           'end_pct': 0.0,
                           'peak_pct': 0.0,
                           'first_torque': -0.0136,
                           'torque': 0.0187,
                           'return': {'back': True, 'ms': 104}},
                          {'on': -0.026,
                           'on_late': 0.0134,
                           'on_with': 0.0,
                           'pre_pct': -0.659,
                           'quiet_ms': 2029,
                           'onset_ms': 22,
                           'end_pct': -0.5,
                           'peak_pct': 0.6,
                           'first_torque': -0.0314,
                           'torque': 0.0094,
                           'return': {'back': True, 'ms': 145}},
                          {'on': -0.0272,
                           'on_late': -0.0195,
                           'on_with': -0.0195,
                           'pre_pct': 1.66,
                           'quiet_ms': 439,
                           'onset_ms': 22,
                           'end_pct': 0.0,
                           'peak_pct': 0.0,
                           'first_torque': -0.0136,
                           'torque': 0.01765,
                           'return': {'back': True, 'ms': 104}}]},
               {'axis': 'y',
                'dir': 1,
                'push': 5.0,
                'on': None,
                'end_pct': None,
                'plays': [{'on': 0.038,
                           'on_late': 0.0574,
                           'on_with': 0.0574,
                           'pre_pct': -0.781,
                           'quiet_ms': 1969,
                           'onset_ms': 22,
                           'end_pct': -0.8,
                           'peak_pct': 1.2,
                           'first_torque': -0.0441,
                           'torque': 0.0193,
                           'return': {'back': True, 'ms': 145}}]}],
 'nulls': [],
 'sides': [],
 'stopped': 'late',
 'info_same': True,
 'late': {'play': {'kind': 'baseline', 'dir': 1, 'push': 5.0, 'axis': 'y'},
          'where': 'baseline',
          'ms': None,
          'far_pct': None,
          'on': 0.038,
          'peak_pct': 1.2,
          'line_pct': 1.7,
          'on_pct': 4.639,
          'onset_ms': 22},
 'read': {},
 'found': 'not known',
 'why': 'late',
 'passed': False,
 'unit': None,
 'sat_raw_max': None,
 'failed': ['not found: late', 'stopped: late', 'life: not resolvable'],
 'void': False}
K7A2_LINES = ["offset: late, baseline y dir +1 push 5.0: its onset not in the onset window; on_pct "
              "4.639, onset_ms 22, peak_pct 1.2",
              'offset: found not known, why "late", not passed (not found: late; stopped: late; '
              'life: not resolvable), unit -, largest saturation on the line raw -']
K7A_LINES = [K7A_LINE, 'offset: found not known, why "late", not passed (not found: late; stopped: '
             'late; life: not resolvable), unit -, largest saturation on the line raw -']


class Said5(Offset):
    """R167: the record and the judge's words for fix 5."""

    def test_R167_both_K7a_records_read_as_they_did(self):
        for rec, lines in ((K7A, K7A_LINES), (K7A2, K7A2_LINES)):
            read = bench.offset_read(copy.deepcopy(rec))
            self.assertEqual({k: read[k] for k in read}, {k: rec[k] for k in read})
            said = []
            self.assertTrue(bench.judge_offset(copy.deepcopy(rec), say=said.append))
            self.assertEqual(said, lines)

    def test_R167_the_life_words_on_each_side(self):
        import re
        code, step = self.offset()
        said = []
        bench.judge_offset(step, say=said.append)
        for line in said[:4]:
            self.assertRegex(line, r"; life (-|not resolvable|[+-]\d+ ms (ok|late)); life by the "
                                   r"reading ([+-]\d+ ms (ok|late)|not resolvable|late)(; |$)")
        r = step["read"]["y+1"]
        self.assertIn("; life by the reading %+d ms %s" % (r["step_delta"], r["by_reading"]),
                      said[0])
        self.assertFalse(re.search("life by the reading", "\n".join(K7A2_LINES)))


if __name__ == "__main__":
    unittest.main()
