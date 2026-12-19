"""bench.py's side of the machine's hold and the `spring` step made honest (plan T693 section 13.18,
stage HOLD-B: R79, R81, R82, and property 6 of 13.18.8). The `second` step runs here with real
processes on the real `hold` module and a temporary hold file (`--fake`, real time); no test opens a
device, loads the DLL or meets the machine's hold (`scffb_testlib` names `SCFFB_HOLD` in a temporary
folder, plan 13.18 L7).

The breaks of the stage brief, each made and seen to fail a test here:
- the clip condition removed from `spring_read`: `test_R82_k3b_rows_give_the_plans_figures` (K3b's
  fixture then yields levels);
- the real `open` child made a sending base: `test_R81_the_real_open_child_is_a_reader`;
- the `BaseHeld` branch removed from `run_child`: `test_R81_a_real_child_that_meets_the_hold_is_locked`.
`test_R79_with_the_childrens_take_switched_off_second_fails` is R79's own break (the children take
no hold)."""
import argparse
import contextlib
import io
import json
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

import scffb_testlib as tl
from scffb import base, bench, hold, moza
from test_bench import PASSED, Tmp


def setUpModule():
    """The bench's tests run at a ceiling of 40 %, whatever the shipped one is: their figures were worked
    out by hand there. The bench at the shipped ceiling is test_bench_caps.py."""
    tl.module_at(40)


# A process that takes the hold on argv[2] as "holder" and keeps it until its stdin closes or it
# is killed (another scffb program, for the tests).
HOLDER = ("import sys\nsys.path.insert(0, sys.argv[1])\nfrom scffb import hold\n"
          "h = hold.take('holder', sys.argv[2])\nprint('ready', flush=True)\nsys.stdin.read()\n")


@contextlib.contextmanager
def holder(path):
    """Another process holding the hold on `path` for the `with` block: yields its Popen."""
    p = subprocess.Popen([sys.executable, "-c", HOLDER, str(tl.FFB), str(path)],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         text=True)
    try:
        assert p.stdout.readline().strip() == "ready", "the holder did not start"
        yield p
    finally:
        p.kill()
        p.wait(5)


class StubBase:
    """The real base's stand-in for `run_child`: records `reader`; `open` raises `fails` if set."""
    made = []
    fails = None

    def __init__(self, reader=False, **kw):
        self.reader = reader
        StubBase.made.append(self)

    def open(self):
        if StubBase.fails is not None:
            raise StubBase.fails
        return dict(base.DEFAULT_INFO)

    def info(self):
        return dict(base.DEFAULT_INFO)

    def close(self):
        pass


class Second(Tmp):
    """R79 (L8): the `second` step on --fake in real time, with real child processes."""

    def real_time_bench(self):
        self.record("bench-g.json", PASSED)
        b = bench.Bench(lambda: bench.FakeBenchBase(bench.REAL_CLOCK),
                        bench.SimStick(bench.REAL_CLOCK), bench.REAL_CLOCK, time.sleep,
                        self.tmp / "bench-2.json", fake=True, say=self.said.append, realtime=True)
        b.gate_file = self.tmp / "bench-g.json"
        return b

    def test_R79_second_passes_when_the_hold_holds_the_second_program_off(self):
        b = self.real_time_bench()
        r = b.step_second()
        self.assertEqual(r["failed"], [], r)
        self.assertEqual((r["second_hold"], r["sdk_second_open"]), ("locked", "opened"))
        self.assertIsInstance(r["freed_ms"], int)
        self.assertLess(r["freed_ms"], 2000)
        self.assertFalse(hold.held(b.hold_file()))
        self.assertEqual(set(r), {"second_hold", "sdk_second_open", "freed_ms", "failed"})

    def test_R79_with_the_childrens_take_switched_off_second_fails(self):
        real_popen = subprocess.Popen

        def no_lock(cmd, *a, **kw):             # the break: the children are given no hold file
            if "--lock" in cmd:
                i = cmd.index("--lock")
                cmd = cmd[:i] + cmd[i + 2:]
            return real_popen(cmd, *a, **kw)
        b = self.real_time_bench()
        with mock.patch.object(bench.subprocess, "Popen", no_lock):
            r = b.step_second()
        self.assertEqual(r["second_hold"], "ready")
        self.assertEqual(r["failed"], ["a second program was not held off (ready)"])

    def test_R79_a_holder_that_outlives_its_end_fails_the_hold_was_not_freed(self):
        kept = []
        b = self.real_time_bench()
        try:
            with mock.patch.object(bench, "_end", kept.append):     # nothing is ended
                r = b.step_second()
        finally:
            for p in kept:
                bench._end(p)
        self.assertEqual(r["second_hold"], "locked")
        self.assertIsNone(r["freed_ms"])
        self.assertEqual(r["failed"], ["the hold was not freed by the holder's end"])

    def test_R81_a_child_that_answers_locked_stops_the_bench(self):
        b = self.real_time_bench()
        with holder(b.hold_file()):
            with self.assertRaises(bench.BenchStop) as e:
                b.child("hold")
        self.assertEqual(str(e.exception), "the base is held by another scffb program")


class Children(Tmp):
    """R81: what each child answers at the hold, real (a stand-in BenchBase) and --fake."""

    def setUp(self):
        super().setUp()
        StubBase.made, StubBase.fails = [], None

    def answer(self, what, fake=False, lock=None):
        said = io.StringIO()
        with mock.patch.object(moza, "BenchBase", StubBase):
            code = bench.run_child(what, fake, lock, None, None, said)
        return code, said.getvalue()

    def test_R81_the_real_open_child_is_a_reader(self):
        self.assertEqual(self.answer("open"), (bench.EXIT_OK, "opened\n"))
        StubBase.fails = base.BaseUnavailable("not found")
        self.assertEqual(self.answer("open"), (bench.EXIT_FAIL, "unavailable\n"))
        StubBase.fails = None
        self.answer("hold")                     # no expect: refused at the gate, after the open
        self.assertEqual([m.reader for m in StubBase.made], [True, True, False])

    def test_R81_a_real_child_that_meets_the_hold_is_locked(self):
        StubBase.fails = base.BaseHeld("held by another scffb program (service, pid 7)")
        for what in ("hold", "push"):
            self.assertEqual(self.answer(what), (bench.EXIT_LOCKED, "locked\n"))
        self.assertEqual(bench.EXIT_LOCKED, 3)
        StubBase.fails = base.BaseUnavailable("not found")
        self.assertEqual(self.answer("hold"), (bench.EXIT_FAIL, "unavailable\n"))

    def test_R81_fake_children_take_the_real_hold_on_their_lock_file(self):
        lock = self.tmp / "c-hold.lock"
        with holder(lock):
            for what in ("hold", "push"):
                self.assertEqual(self.answer(what, True, lock), (bench.EXIT_LOCKED, "locked\n"))
            self.assertEqual(self.answer("open", True, lock), (bench.EXIT_OK, "opened\n"))
        # free: the child takes it, is refused at the gate (no result file), and gives it back
        self.assertEqual(self.answer("hold", True, lock), (bench.EXIT_GATE, "refused\n"))
        self.assertFalse(hold.held(lock))
        self.assertEqual(StubBase.made, [])     # --fake never makes the real base

    def test_R81_a_real_bench_is_refused_while_another_program_holds_the_hold(self):
        args = argparse.Namespace(child=None, judge=None, fake=False, step="smoke", from_step=None,
                                  out=str(self.tmp / "b.json"), lock=None, trace=None, expect=None)
        made = []

        class Seen:
            def __init__(self, *a, **kw):
                made.append(a)

            def run(self, steps):
                return bench.EXIT_OK
        from scffb import probe
        with mock.patch.object(bench, "scales_missing", lambda: []), \
                mock.patch.object(probe, "process_names", lambda: set()), \
                mock.patch.object(moza, "load", side_effect=AssertionError("loaded")):
            with holder(hold.path()) as p, \
                    mock.patch.object(bench, "Bench", side_effect=AssertionError("made")), \
                    mock.patch.object(bench, "HidStick", side_effect=AssertionError("HID")), \
                    mock.patch("builtins.print") as said:
                self.assertEqual(bench.cmd_bench(args), bench.EXIT_LOCKED)
            self.assertEqual(said.call_count, 1)
            self.assertEqual(said.call_args[0][0], "bench: refused, another scffb program holds "
                             "the base (holder, pid %d)" % p.pid)
            with mock.patch.object(bench, "Bench", Seen), \
                    mock.patch.object(bench, "HidStick", lambda: object()), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(bench.cmd_bench(args), bench.EXIT_OK)     # free: it goes on
        self.assertEqual(len(made), 1)
        self.assertFalse((self.tmp / "b.json").exists())

    def test_holder_words_trust_nothing_in_the_note(self):
        self.assertEqual(bench._holder_words({"what": "service", "pid": 42}), ("service", 42))
        for note in (None, [], {}, {"what": "Bad Word", "pid": "42"}, {"what": "x" * 17, "pid": -1}):
            self.assertEqual(bench._holder_words(note), ("?", "?"), note)
        self.assertEqual(bench._holder_words({"what": "bench", "pid": True}), ("bench", "?"))


# K3b's `spring` rows (plan 13.18 J11; the result file of Dec 13, 7:56 PM, is git-ignored, so the
# figures are here): the baselines' median d at 3.4, 5.0, 7.5 and 11.0 %, then per raw saturation
# (250, 500, 1,000, 2,500) the d under the 7.5 % and the 11 % push, percent of travel.
K3B = {"y": ((0.0, 0.4, 0.9, 2.0), ((0.825, 1.829), (0.867, 1.75), (0.867, 1.775), (0.85, 1.8))),
       "x": ((0.0, 0.2, 0.567, 1.6), ((0.514, 1.3), (0.5, 1.3), (0.5, 1.3), (0.575, 1.333)))}


def k3b_rows():
    rows = []
    for axis, (baselines, springs) in K3B.items():
        for push, d in zip(bench.SPRING_BASELINES, baselines):
            rows.append({"axis": axis, "run": "baseline", "push": push, "saturation": None,
                         "raw": None, "d": d})
        for (s, raw), ds in zip(((2.5, 250), (5.0, 500), (10.0, 1000), (25.0, 2500)), springs):
            for push, d in zip(bench.SPRING_PUSHES, ds):
                rows.append({"axis": axis, "run": "spring", "push": push, "saturation": s,
                             "raw": raw, "d": d, "T": None, "T_at_least": None})
    return rows


def column(rows, axis, push, key="T"):
    return [r.get(key) for r in rows if r["axis"] == axis and r["run"] == "spring"
            and r["push"] == push]


class SpringRead(unittest.TestCase):
    """R82 (13.18.5) and property 6 of 13.18.8 on K3b's own rows."""

    def test_R82_k3b_rows_give_the_plans_figures(self):
        rows = k3b_rows()
        r = bench.spring_read(rows)
        self.assertEqual(r["foot"], {"y": [3.4, 0.0], "x": [5.0, 0.2]})
        want = {("y", 11.0): (0.544, 0.795, 0.716, 0.636), ("x", 11.0): (1.016, 1.016, 1.016, 0.905),
                ("y", 7.5): (0.375, 0.165, 0.165, 0.25), ("x", 7.5): (0.361, 0.456, 0.456, -0.027)}
        for (axis, push), ts in want.items():
            for got, t in zip(column(rows, axis, push), ts):
                self.assertAlmostEqual(got, t, delta=0.002, msg=(axis, push))
        for axis, clips in (("y", (0.092, -0.159, -0.08)), ("x", (-0.111,) * 3)):
            got = column(rows, axis, 11.0, "clip")
            self.assertIsNone(got[-1])              # the highest saturation is the reference
            for g, c in zip(got, clips):
                self.assertAlmostEqual(g, c, delta=0.002, msg=axis)
        self.assertNotIn("clip", [k for q in rows if q.get("push") == 7.5 for k in q])
        self.assertEqual((r["levels"], r["found"], r["why"]), ([], "not known", "no clip"))
        self.assertAlmostEqual(r["slopes"]["y"], 0.38, delta=0.01)
        self.assertAlmostEqual(r["slopes"]["x"], 0.78, delta=0.01)
        self.assertAlmostEqual(r["base_slope"]["y"], 3.18, delta=0.01)
        self.assertAlmostEqual(r["base_slope"]["x"], 3.39, delta=0.01)
        self.assertEqual(bench.SPRING_CLIP, 0.6)

    def test_R82_the_old_line_from_zero_cost_every_row_its_T(self):
        # J10: the line from (0, 0) through a flat 3.4 % baseline does not rise
        curve = [(0.0, 0.0)] + list(zip(bench.SPRING_BASELINES, K3B["y"][0]))
        self.assertIsNone(bench._equivalent_push(curve, 1.0))
        self.assertEqual(bench._spring_curve(dict(zip(bench.SPRING_BASELINES, K3B["y"][0])))[0],
                         (3.4, 0.0))
        self.assertEqual(bench._spring_curve({3.4: 0.5, 5.0: 0.8})[0], (0.0, 0.0))  # moved: as before
        self.assertIsNone(bench._equivalent_push([(11.0, 0.2)], 0.3))     # one point: no line

    def test_R82_why_in_its_order(self):
        rows = k3b_rows()                       # make y's lower saturations clip, one level each:
        for r in rows:                          # T_top 3.341, each lower T 1.5 and 0.955
            if r["axis"] == "y" and r["run"] == "spring":
                if r["saturation"] < 25.0:
                    r["d"] = {7.5: 0.6, 11.0: 1.7}[r["push"]]
                elif r["push"] == 11.0:
                    r["d"] = 0.95
        r = bench.spring_read(rows)
        self.assertEqual(len(r["levels"]), 3)
        self.assertEqual({lv["saturation"] for lv in r["levels"]}, {2.5, 5.0, 10.0})
        self.assertEqual(r["why"], "disagree")      # units 20,367, 40,733, 81,466: in no band
        one = [q for q in rows if not (q["axis"] == "y" and q.get("saturation") in (5.0, 10.0))]
        self.assertEqual(bench.spring_read(one)["why"], "one level")
        flat = [dict(q, d=0.1) if q["axis"] == "x" and q["run"] == "baseline" else q for q in one]
        r = bench.spring_read(flat)
        self.assertEqual(r["why"], "baselines")
        self.assertEqual((r["slopes"]["x"], r["foot"]["x"]), (None, None))
        self.assertTrue(all(q["T"] is None and q["T_at_least"] is None for q in flat
                            if q["axis"] == "x" and q["run"] == "spring"))


class SpringStep(Tmp):
    """R82 on the fake: R61's units still found where the fake spring clips; one that never clips
    is "no clip" at every unit; a breakout at the lowest baseline keeps the rows' T; baselines
    that do not rise are "baselines"."""

    def spring(self, **stick):
        self.record("bench-g.json", PASSED)
        b = self.bench()
        for name, value in stick.items():
            setattr(self.stick, name, value)
        self.assertEqual(b.run(("spring",)), bench.EXIT_OK, self.said)
        return self.result()["steps"]["spring"]

    def test_R82_a_spring_that_clips_is_still_found_at_each_unit(self):
        for unit in (10000, 32767, 65535):
            s = self.spring(spring_unit=unit)
            self.assertEqual((s["found"], s["why"]), (str(unit), ""), s["levels"])
            for lv in s["levels"]:
                row = [q for q in s["rows"] if q["axis"] == lv["axis"] and q["run"] == "spring"
                       and q["saturation"] == lv["saturation"] and q["push"] == 11.0][0]
                self.assertGreaterEqual(row["clip"], bench.SPRING_CLIP)

    def test_R82_a_spring_that_never_clips_is_no_clip_at_every_unit(self):
        for unit in (10000, 32767, 65535):
            s = self.spring(spring_unit=unit, spring_k=15.0)        # shallow: never at its level
            self.assertEqual((s["found"], s["why"], s["levels"]), ("not known", "no clip", []))
            self.assertTrue(all(q["T"] is not None for q in s["rows"]
                                if q["run"] == "spring" and q["push"] == 11.0), s["rows"])
            for axis in ("y", "x"):
                self.assertIsNotNone(s["slopes"][axis])

    def test_R82_a_still_lowest_baseline_keeps_every_rows_T(self):
        s = self.spring(response=lambda p: max(p - 3.4, 0.0) * 0.0026)
        base_rows = [q for q in s["rows"] if q["run"] == "baseline" and q["push"] == 3.4]
        self.assertEqual([q["d"] for q in base_rows], [0.0, 0.0])
        self.assertEqual(s["foot"], {"y": [3.4, 0.0], "x": [3.4, 0.0]})
        self.assertTrue(all(q["T"] is not None or q["T_at_least"] is not None for q in s["rows"]
                            if q["run"] == "spring"))
        # the rows reach the level rule (the fake's spring model assumes a stick without breakout,
        # so its units here, about 16,200, fall in no band: not this test's point)
        self.assertEqual({lv["saturation"] for lv in s["levels"]}, {2.5, 5.0})

    def test_R82_baselines_that_do_not_rise_are_baselines(self):
        s = self.spring(response=lambda p: 0.004)
        self.assertEqual((s["found"], s["why"], s["levels"]), ("not known", "baselines", []))
        self.assertEqual(s["foot"], {"y": None, "x": None})


class JudgeSpring(Tmp):
    """R82: `bench --judge` reads a stored spring record again and prints it; never its exit."""

    def write(self, steps):
        path = self.tmp / "bench-j.json"
        path.write_text(json.dumps({"fake": False, "steps": steps}), encoding="utf-8")
        return path

    def test_R82_judge_reads_k3bs_spring_alone_with_exit_0(self):
        rows = k3b_rows()
        for r in rows:                          # as stored: the old rule's empty T
            r.update(T=None, T_at_least=None)
        path = self.write({"spring": {"rows": rows, "found": "not known"}})
        before = path.read_bytes()
        lines = []
        self.assertEqual(bench.judge(path, say=lines.append), bench.EXIT_OK)
        self.assertEqual(lines[-1], "spring: found not known, why no clip")
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[0].startswith("spring, y: foot (3.4, 0.0); raw 250 500 1000 2500; "
                                            "T under 11.0 %: 0.544 0.795 0.716 0.636; "
                                            "clip 0.092 -0.159 -0.08 -; "
                                            "T under 7.5 %: 0.375 0.165 0.165 0.25"), lines[0])
        self.assertTrue(lines[0].endswith("levels none; slope 0.38, base slope 3.18"), lines[0])
        self.assertIn("foot (5.0, 0.2)", lines[1])
        self.assertTrue(lines[1].endswith("slope 0.78, base slope 3.39"), lines[1])
        self.assertEqual(path.read_bytes(), before)          # nothing written

    def test_R82_a_spring_that_cannot_be_read_changes_no_exit(self):
        path = self.write({"spring": {"rows": [{"axis": "y", "run": "spring", "d": "x"}]}})
        lines = []
        self.assertEqual(bench.judge(path, say=lines.append), bench.EXIT_USAGE)  # nothing judged
        self.assertEqual(lines[0], "spring: cannot be judged (TypeError)")
        self.assertEqual(bench.judge(self.write({"spring": {"rows": []}}), say=lines.append),
                         bench.EXIT_USAGE)


if __name__ == "__main__":
    unittest.main()
