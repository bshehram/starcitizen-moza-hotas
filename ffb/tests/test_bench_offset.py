"""The hands-off bench step `offset` (plan 13.23, stage G-O, T776): R130 to R136. Fakes only: no
test touches the device (the fence). The fake's spring with a moved center is `bench.OffsetSpring`
on FakeBenchBase's `offset`; its `log` is the fake's own account of every pull it gave (R132)."""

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


class Offset(Tmp):
    def offset(self, record=True, unit=32767, slope=0.6, factor=1.0, stick=None, **knobs):
        """A fake `offset` run on the simulated clock: (exit code, the stored step or None). The
        fake's spring: OffsetSpring(unit, slopes `slope` on both axes, `factor`) with `knobs`;
        `stick` sets SimStick knobs."""
        if record:
            self.record("bench-scale.json", PASSED)
        self.spring = bench.OffsetSpring(unit=unit, k={"y": slope, "x": slope}, factor=factor)
        for name, value in knobs.items():
            setattr(self.spring, name, value)
        b = self.bench(out="bench-o.json", attrs={"offset": self.spring})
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
    def test_R132_the_pull_stays_under_the_line_and_the_largest_saturations(self):
        top = {4000: 2500, 10000: 2500, 32767: 3277, 65535: 7209}
        for unit in (4000, 10000, 32767, 65535):
            for slope in (0.06, 0.6, 1.2):
                code, step, most, springs = self.clean(unit, slope)
                with self.subTest(unit=unit, slope=slope):
                    self.assertLessEqual(most, bench.OFFSET_PRED_MAX + NOISE)
                    self.assertEqual(max(c.args[3] for c in springs), top[unit])
                    self.assertTrue(all(s["a_end"] != "no signal" for s in step["sides"]))
                    self.assertEqual(len(step["sides"]), 4)
                    first = springs[0]
                    self.assertEqual(first.args[2:5], (100, 2500, bench.OFFSET_PLAY_MS))
                    self.assertEqual(abs(first.args[5]), bench.OFFSET_CENTER_RAW)

    def test_R132_a_center_whose_end_is_3_28_travels_stays_under_the_line(self):
        for unit in (4000, 32767):
            for slope in (0.06, 0.6, 1.2, 2.5):
                code, step, most, springs = self.clean(unit, slope, 3.28)
                with self.subTest(unit=unit, slope=slope):
                    self.assertLessEqual(most, bench.OFFSET_PRED_MAX + NOISE)
                    self.assertEqual(step["stopped"], None)

    def test_R132_every_raised_level_by_the_rule(self):
        code, step, _, _ = self.clean(10000, 1.2)
        for s in step["sides"]:
            a = [lv for lv in s["levels"] if lv["phase"] == "A"]
            for before, lv in zip(a, a[1:]):
                self.assertTrue(before["resolved"] or lv["raw_c"] <= bench.OFFSET_BLIND_RAW)
                self.assertLessEqual(lv["pred"], bench.OFFSET_PRED_MAX)
            self.assertFalse(any(lv["raw_s"] > 2500 for lv in s["levels"]))     # no plateau
            self.assertEqual(s["a_end"], "cap")

    def test_R132_a_play_read_over_16_5_trips_the_step(self):
        code, step = self.offset(unit=4000, slope=40.0)       # 20 % at the first level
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
        for s in step["sides"]:
            self.assertEqual(s["a_end"], "no signal")
            self.assertLessEqual(len(s["levels"]), 4)
            self.assertTrue(all(lv["raw_c"] <= 1000 for lv in s["levels"]))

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
        code, step = self.offset(stick={"park": lambda left: 0.05})
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(step["stopped"], "not back")
        self.assertEqual(len(self.sent("constant")), 1)
        self.assert_stop_all_next(("constant",))

    def test_R134_a_spring_play_whose_return_is_not_back_ends_the_step(self):
        code, step = self.offset(slope=12.0, keep_ms=5000)      # 6 %: the stick 1.2 % out, kept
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
        code, step, _, _ = self.clean(1000000)          # the saturation never clips the slope
        self.assertEqual(step["why"], "no clip")
        self.assertIsNone(step["unit"])
        code, step, _, _ = self.clean(20000)
        self.assertEqual(step["why"], "outside")
        clean = self.clean(32767)[1]
        r = bench.offset_read(_scaled(clean, "y+1", (125, 250, 500), 3.6))     # units near 9,000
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
        lv = next(lv for lv in made["sides"][0]["levels"] if lv["phase"] == "B" and lv["raw_s"] == 500)
        for q in lv["plays"]:
            q["end_pct"] = 2.0 if q["end_pct"] > 0 else -2.0         # T_d near 11, T near 1.5
        r = bench.offset_read(made)
        self.assertEqual(r["read"]["y+1"]["split"], [500])
        self.assertEqual(r["read"]["y+1"]["on_line"], clean["read"]["y+1"]["on_line"] - 1)

    def test_R136_the_judge_lines_word_for_word(self):
        step = self.clean(32767)[1]
        lines = []
        self.assertTrue(bench.judge_offset(step, say=lines.append))
        self.assertEqual(len(lines), 5)
        self.assertEqual(lines[0], (
            "offset, y, center +32767: acted toward +, A raw_c 100 250 500 1000 1500 2000 3000 4000 "
            "5500 7000 10000 14000 20000 26000 32767: T 0.3 0.7 1.5 3.0 4.4 5.9 7.6 7.6 7.6 7.6 7.6 "
            "7.6 7.6 7.6 7.6, end top, plateau; C raw 3277: T 10.0, end cap; B raw 125 250 500 1000 "
            "1500 2000: T 0.4 0.8 1.5 3.1 4.6 6.1; on the line 8, units 32800 to 33800 (32767); "
            "ask at raw 10000 29.5; life +0 ms ok"))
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
