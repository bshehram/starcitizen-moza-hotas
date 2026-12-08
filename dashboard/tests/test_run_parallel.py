"""Tests of run_parallel.py, the suite's parallel runner: reading unittest's summary, the timing
record, the plan, and whole runs of the runner on made-up test files in a temporary folder (a
failure, an error, a crash, a hang cut at the limit, a file split into classes, a killed runner and
Ctrl+Break). Every process here is started through a Popen handle and ended through it; the
runner's own job ends what it started."""
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

import browser_gate  # noqa: F401  (the browser tripwire, T347)

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("run_parallel", HERE / "run_parallel.py")
rp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)
WINDOWS = os.name == "nt"

OK_LOG = """test_1 (m.A.test_1) ... ok
----------------------------------------------------------------------
Ran 4 tests in 0.010s

OK (skipped=1, expected failures=1)
"""
FAILED_LOG = """test_a (m.A.test_a) ... FAIL
Ran 99 tests in 1.0s
OK
======================================================================
ERROR: test_b (m.A.test_b)
----------------------------------------------------------------------
Traceback (most recent call last):
RuntimeError: an error on purpose

======================================================================
FAIL: test_a (m.A.test_a)
----------------------------------------------------------------------
AssertionError: 1 != 2

----------------------------------------------------------------------
Ran 3 tests in 0.020s

FAILED (failures=1, errors=1)
"""

FILES = {
    # A test that passes although a process it started was refused a browser (T347): the child ends
    # with the refusal's traceback, and the test ignores how it ended. The browser's name is built in
    # the child, so the unit's own tripwire never sees it in a command line; the path is in a folder
    # that does not exist, so even a broken tripwire starts nothing.
    "test_swallowed_browser.py": """
        import os, subprocess, sys, unittest
        CHILD = ("import os, subprocess, sys\\n"
                 "subprocess.Popen([os.path.join(sys.argv[1], 'ms' + 'edge.exe')])\\n")
        class A(unittest.TestCase):
            def test_child(self):
                subprocess.run([sys.executable, "-c", CHILD, os.path.join(os.getcwd(), "nowhere")],
                               capture_output=True, timeout=60)
    """,
    "test_ok.py": """
        import unittest
        class A(unittest.TestCase):
            def test_1(self): pass
            @unittest.skip("on purpose")
            def test_2(self): pass
        class B(unittest.TestCase):
            @unittest.expectedFailure
            def test_3(self): self.fail("expected")
            def test_4(self): pass
        """,
    "test_imports.py": """
        import unittest
        from test_ok import B          # an imported class runs here too, as discover does
        class C(unittest.TestCase):
            def test_5(self): pass
        """,
    "test_fail.py": """
        import unittest
        class Fails(unittest.TestCase):
            def test_fails(self): self.assertEqual(1, 2, "a failure on purpose")
            def test_errors(self): raise RuntimeError("an error on purpose")
            def test_passes(self): pass
        """,
    "test_exit.py": """
        import os, unittest
        class Exits(unittest.TestCase):
            def test_exits(self): os._exit(3)
        """,
    "test_hang.py": """
        import os, subprocess, sys, time, unittest
        BEAT = "import sys, time\\nwhile True:\\n    open(sys.argv[1], 'a').write('x')\\n    time.sleep(0.1)"
        class Hangs(unittest.TestCase):
            def test_hangs(self):
                # a grandchild that beats into a file: only the runner's job can end it
                self.child = subprocess.Popen([sys.executable, "-c", BEAT, os.environ["T113_BEAT"]])
                print("hanging now", flush=True)
                time.sleep(600)
        """,
    "test_none.py": """
        HELPER = 1        # matches the pattern, holds no tests
        """,
    # A test's word to whoever reads the run, as test_privacy says that its log tests skip (T368).
    "test_loud.py": """
        import sys, unittest
        class Loud(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                print("\\n*** test_loud: its tests SKIP, said on stderr ***", file=sys.stderr, flush=True)
                print("  *** not at the start of its line", flush=True)
                raise unittest.SkipTest("on purpose, loudly")
            def test_a(self): pass
        class Plain(unittest.TestCase):
            def test_b(self):
                # on a line of its own: under -v the test's name stands before its output
                print("\\n*** said by a test that passes, on stdout", flush=True)
        """,
    "test_slowimport.py": """
        import os, time, unittest
        open(os.environ["T141_LISTING"], "a").write("importing\\n")   # the listing has reached this file
        time.sleep(120)
        class Never(unittest.TestCase):
            def test_never(self): pass
        """,
}


def make_tree(names):
    root = Path(tempfile.mkdtemp(prefix="rp-test-"))
    tests = root / "dashboard" / "tests"
    tests.mkdir(parents=True)
    shutil.copy2(HERE / "run_parallel.py", tests / "run_parallel.py")
    shutil.copy2(HERE / "browser_gate.py", tests / "browser_gate.py")             # the runner imports it
    shutil.copytree(HERE / "browser_tripwire", tests / "browser_tripwire", ignore=shutil.ignore_patterns("__pycache__"))
    for n in names:
        (tests / n).write_text(textwrap.dedent(FILES[n]), encoding="utf-8")
    return root


def beating(path):
    """Is something still appending to the file? (a size that grows within a second)"""
    try:
        a = path.stat().st_size
    except OSError:
        return False
    time.sleep(1.0)
    return path.stat().st_size != a


class Case(unittest.TestCase):
    def tree(self, names, record=None):
        root = make_tree(names)
        self.addCleanup(shutil.rmtree, root, True)
        self.timings = root / "timings.json"
        if record is not None:
            self.timings.write_text(json.dumps(record), encoding="utf-8")
        self.beat = root / "beat.txt"
        return root

    def start(self, root, *args, group=False):
        env = dict(os.environ, T113_BEAT=str(self.beat), T141_LISTING=str(root / "listing.txt"))
        out = open(root / "console.txt", "wb")
        self.addCleanup(out.close)
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if (group and WINDOWS) else 0
        p = subprocess.Popen([sys.executable, str(root / "dashboard" / "tests" / "run_parallel.py"),
                              "--timings", str(self.timings), "--logs", str(root / "logs")] + list(args),
                             cwd=str(root), stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                             env=env, creationflags=flags)
        self.addCleanup(self.end, p)
        return p

    def end(self, p):
        if p.poll() is None:
            p.kill()
            p.wait(30)

    def console(self, root):
        return (root / "console.txt").read_text(encoding="utf-8", errors="replace")

    def run_to_end(self, root, *args, timeout=120):
        p = self.start(root, *args)
        p.wait(timeout)
        return p.returncode, self.console(root)


class Parse(unittest.TestCase):
    def test_ok_with_skips_and_expected_failures(self):
        r, blocks = rp.parse(OK_LOG)
        self.assertEqual(r, {"ran": 4, "verdict": "OK", "skipped": 1, "expected failures": 1})
        self.assertEqual(blocks, "")

    def test_failed_counts_and_blocks_from_the_last_summary(self):
        r, blocks = rp.parse(FAILED_LOG)
        self.assertEqual(r, {"ran": 3, "verdict": "FAILED", "failures": 1, "errors": 1})
        self.assertTrue(blocks.startswith("=" * 70 + "\nERROR: test_b"), blocks[:80])
        self.assertIn("FAIL: test_a", blocks)
        self.assertTrue(blocks.endswith("AssertionError: 1 != 2"), blocks[-60:])

    def test_no_summary(self):
        self.assertEqual(rp.parse("test_x (m.A.test_x) ... \nTraceback\n"), ({}, ""))
        self.assertEqual(rp.parse("Ran 2 tests in 0.1s\n\n"), ({}, ""))


class Loud(unittest.TestCase):
    """T368's review, finding F1: a line a test prints for the reader, which starts with ***, is
    repeated at the end of the summary (the console carries no unit's own output)."""

    def test_the_lines_read_from_a_log(self):
        text = ("test_x (m.A.test_x) ... ok\n\n*** one ***\r\n  *** indented, not taken\nx ***\n***\n"
                + "*** " + "y" * 400 + "\n")
        got = rp.loud_lines(text)
        self.assertEqual(got[:2], ["*** one ***", "***"])
        self.assertEqual(got[2], ("*** " + "y" * 400)[:rp.LOUD_WIDTH])
        self.assertEqual(len(got), 3)
        self.assertEqual(rp.loud_lines(OK_LOG), [])

    def summary_lines(self, units):
        for u in units:
            u.outcome, u.result = "ok", {"ran": 1, "verdict": "OK"}
        lines = []
        rp.summary(units, units, False, 1.0, 1, Path("logs"), None, rp.Sampler(None), "on", out=lines.append)
        return lines

    def test_the_summary_repeats_them_last_by_unit_and_counts_the_rest(self):
        a, b = rp.Unit("test_b.py"), rp.Unit("test_a.py")
        a.loud = ["*** b%d" % i for i in range(rp.LOUD_MAX)]
        b.loud = ["*** a"]
        lines = self.summary_lines([a, b])
        i = lines.index("\nsaid by the tests (each line of a unit's log that starts with ***):")
        self.assertGreater(i, next(n for n, x in enumerate(lines) if x.startswith("logs: ")), "after the summary")
        self.assertEqual(lines[i + 1:i + 4], ["  test_a.py: *** a", "  test_b.py: *** b0", "  test_b.py: *** b1"])
        self.assertEqual(len(lines) - i - 1, rp.LOUD_MAX + 1, "at most LOUD_MAX lines, then the count")
        self.assertEqual(lines[-1], "  and 1 more such lines: see the logs")

    def test_no_such_line_no_heading(self):
        lines = self.summary_lines([rp.Unit("test_a.py")])
        self.assertFalse([x for x in lines if "said by the tests" in x], lines)
        self.assertTrue(lines[-1].startswith("logs: "), lines[-1])


class Record(unittest.TestCase):
    def unit(self, f, cls, outcome, seconds):
        u = rp.Unit(f, cls, 1)
        u.outcome, u.seconds = outcome, seconds
        return u

    def test_only_units_with_a_summary_count_and_a_file_only_when_all_of_it_ran(self):
        path = Path(tempfile.mkdtemp(prefix="rp-rec-")) / "t.json"
        self.addCleanup(shutil.rmtree, path.parent, True)
        path.write_text(json.dumps({"files": {"other.py": 9.0}, "units": {"other.py": 9.0}}), encoding="utf-8")
        units = [self.unit("a.py", "a.A", "ok", 10.0), self.unit("a.py", "a.B", "failed", 20.0),
                 self.unit("b.py", "b.A", "ok", 5.0), self.unit("b.py", "b.B", "nosummary", 0.5),
                 self.unit("c.py", "c.A", "ok", 7.0), self.unit("c.py", "c.B", None, 0.0),
                 self.unit("d.py", None, "killed", 60.0), self.unit("e.py", None, "interrupted", 1.0)]
        rp.save_timings(path, units)
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["files"], {"other.py": 9.0, "a.py": 30.0})
        self.assertEqual(data["units"], {"other.py": 9.0, "a.py::a.A": 10.0, "a.py::a.B": 20.0,
                                         "b.py::b.A": 5.0, "c.py::c.A": 7.0})

    def test_only_finite_numbers_of_0_or_more_are_read(self):
        """T113's review, finding 1: a string or a null in the record crashed every run (in every tree
        sharing %TEMP%) until the file was deleted. Only names with finite numbers of 0 or more are
        kept; the rest is dropped, and gone from the file after the next save."""
        path = Path(tempfile.mkdtemp(prefix="rp-rec-")) / "t.json"
        self.addCleanup(shutil.rmtree, path.parent, True)
        path.write_text('{"files": {"good.py": 12, "zero.py": 0, "text.py": "12", "null.py": null, '
                        '"neg.py": -1, "nan.py": NaN, "inf.py": Infinity, "yes.py": true, "list.py": [1]}, '
                        '"units": [["a", 1]]}', encoding="utf-8")
        self.assertEqual(rp.load_timings(path), {"files": {"good.py": 12.0, "zero.py": 0.0}, "units": {}})
        path.write_text('{"files": {"big.py": %s, "ok.py": 1}, "units": {"big": -%s}}' % ("9" * 400, "9" * 400),
                        encoding="utf-8")         # T143: math.isfinite raised OverflowError on such an integer
        self.assertEqual(rp.load_timings(path), {"files": {"ok.py": 1.0}, "units": {}})
        for text in ('{"files": "x", "units": null}', "[1, 2]", "null", "not json", "[" * 100000):
            path.write_text(text, encoding="utf-8")
            self.assertEqual(rp.load_timings(path), {"files": {}, "units": {}}, text[:20])
        path.write_text('{"files": {"good.py": 12, "text.py": "12"}, "units": {"good.py": null}}', encoding="utf-8")
        rp.save_timings(path, [self.unit("new.py", None, "ok", 3.0)])
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((data["files"], data["units"]), ({"good.py": 12.0, "new.py": 3.0}, {"new.py": 3.0}))


class Plan(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="rp-plan-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        for n in ("test_big.py", "test_small.py", "test_empty.py", "test_broken.py"):
            (self.dir / n).write_text("", encoding="utf-8")
        listing = {"test_big.py": [["test_big.X", 6], ["test_big.Y", 3], ["test_other.Z", 1]],
                   "test_small.py": [["test_small.S", 4]], "test_empty.py": [],
                   "test_broken.py": [["unittest.loader._FailedTest", 1], ["test_broken.Q", 2]]}
        for name, value in (("TESTS", self.dir), ("list_classes", lambda files: listing)):
            old = getattr(rp, name)
            setattr(rp, name, value)
            self.addCleanup(setattr, rp, name, old)

    def test_a_long_file_is_split_by_class_longest_first(self):
        timings = {"files": {"test_big.py": 200.0, "test_small.py": 12.0, "test_broken.py": 300.0},
                   "units": {"test_big.py::test_big.Y": 150.0}}
        units, loaded = rp.plan("test_*.py", timings, 150.0)
        self.assertEqual(loaded, 17)
        got = [(u.key, round(u.estimate), u.expected) for u in units]
        self.assertEqual(got, [("test_broken.py", 300, 3),            # an import error is never split
                               ("test_big.py::test_big.Y", 150, 3),   # its own record
                               ("test_big.py::test_big.X", 120, 6),   # the file's time by test count
                               ("test_big.py::test_other.Z", 20, 1),  # an imported class, by its own module
                               ("test_small.py", 12, 4)])
        self.assertEqual(units[3].argv()[-2:], ["-k", "test_other.Z.*"])
        self.assertEqual(units[3].label, "test_big.py test_other.Z")
        self.assertEqual(units[4].argv()[-2:], ["-p", "test_small.py"])

    def test_no_split(self):
        units, _ = rp.plan("test_*.py", {"files": {"test_big.py": 900.0}, "units": {}}, None)
        self.assertEqual(sorted(u.key for u in units), ["test_big.py", "test_broken.py", "test_small.py"])

    def test_several_patterns(self):
        units, _ = rp.plan(["test_small.py", "test_b*.py"], {"files": {}, "units": {}}, None)
        self.assertEqual(sorted(u.key for u in units), ["test_big.py", "test_broken.py", "test_small.py"])
        units, _ = rp.plan(["test_small.py"], {"files": {}, "units": {}}, None)
        self.assertEqual([u.key for u in units], ["test_small.py"])


class FakeProc:
    """A unit's process in an in-process run: ended (`code`) or running (None) until killed."""

    def __init__(self, code=None):
        self.returncode, self.kills = code, 0

    def poll(self):
        return self.returncode

    def kill(self):
        self.kills += 1
        self.returncode = 1

    def wait(self, timeout=None):
        return self.returncode


class Interrupts(unittest.TestCase):
    """T113's review, finding 2, in process: `run` with stand-in processes, and a Ctrl+C put where
    it is hard to time from outside (each a KeyboardInterrupt raised at that point, as Python raises
    it there)."""

    def setUp(self):
        self.logs = Path(tempfile.mkdtemp(prefix="rp-int-"))
        self.addCleanup(shutil.rmtree, self.logs, True)
        self.procs = []
        self.lines = []

    def popen(self, code=None, log=OK_LOG):
        def fake(argv, cwd=None, stdin=None, stdout=None, stderr=None):
            stdout.write(log.encode("utf-8"))
            p = FakeProc(code)
            self.procs.append(p)
            return p
        return mock.patch.object(rp.subprocess, "Popen", fake)

    def run_units(self, units, jobs, sampler):
        try:
            return rp.run(units, jobs, 600, self.logs, sampler, out=self.lines.append)
        except KeyboardInterrupt:
            self.fail("a Ctrl+C escaped run()")

    class Sampler:
        def __init__(self, interrupt_at=None):
            self.calls, self.at = 0, interrupt_at

        def sample(self, now):
            self.calls += 1
            if self.calls == self.at:
                raise KeyboardInterrupt

    def test_a_second_ctrl_c_while_the_units_are_ended(self):
        """It escaped as a traceback (exit 0xC000013A) with units still running. Now the ending goes
        on: every running unit is ended through its handle and counted once, and `run` returns."""
        units = [rp.Unit("test_a.py"), rp.Unit("test_b.py")]
        real_kill, kills = rp.kill, []

        def kill(u):
            kills.append(u.label)
            if len(kills) == 1:
                raise KeyboardInterrupt          # the second Ctrl+C, as the first unit is being ended
            real_kill(u)
        with self.popen(None), mock.patch.object(rp, "kill", kill):
            done, interrupted = self.run_units(units, 2, self.Sampler(interrupt_at=1))
        self.assertTrue(interrupted)
        self.assertEqual(sorted(u.label for u in done), ["test_a.py", "test_b.py"], "each counted once")
        self.assertEqual([u.outcome for u in done], ["interrupted", "interrupted"])
        self.assertTrue(all(p.kills >= 1 and p.returncode is not None for p in self.procs), "both ended")
        self.assertEqual(sum("interrupted; ending the 2 running units" in x for x in self.lines), 1)
        self.assertEqual(sorted(x.strip().split(" after")[0] for x in self.lines if x.startswith("  ended ")),
                         ["ended test_a.py", "ended test_b.py"])

    def test_a_ctrl_c_inside_finish_keeps_the_unit_in_the_counts(self):
        """Its process had ended and it was taken off the running list, then a Ctrl+C in finish()
        (reading its log) dropped it from both lists. It stays counted, finished from its log."""
        u = rp.Unit("test_a.py")
        real_finish, calls = rp.finish, []

        def finish(unit, now):
            calls.append(unit.label)
            if len(calls) == 1:
                raise KeyboardInterrupt
            real_finish(unit, now)
        with self.popen(0), mock.patch.object(rp, "finish", finish):
            done, interrupted = self.run_units([u], 1, self.Sampler())
        self.assertTrue(interrupted)
        self.assertEqual(done, [u])
        self.assertEqual((u.outcome, u.result.get("ran")), ("ok", 4), "finished from its log after all")
        failed = rp.summary([u], done, interrupted, 1.0, 1, self.logs, None, rp.Sampler(None), "on",
                            out=self.lines.append)
        self.assertIn("Ran 4 tests in ", "\n".join(self.lines))
        self.assertIsNotNone(failed)

    def test_a_ctrl_c_anywhere_before_the_run_exits_130(self):
        """Outside the run of the units (here while the record is read), one line and 130."""
        with mock.patch.object(rp, "IS_WINDOWS", False), \
                mock.patch.object(rp, "load_timings", side_effect=KeyboardInterrupt), \
                mock.patch.object(rp, "say", self.lines.append):     # no job object for this test process
            try:
                code = rp.main(["--list"])
            except KeyboardInterrupt:
                self.fail("a Ctrl+C escaped main()")
        self.assertEqual(code, 130)
        self.assertEqual(self.lines, ["\n[run_parallel: interrupted]"])


class WholeRuns(Case):
    def test_split_units_run_what_the_serial_run_runs(self):
        root = self.tree(["test_ok.py", "test_imports.py", "test_none.py"],
                         record={"files": {"test_ok.py": 500.0, "test_imports.py": 500.0}, "units": {}})
        code, text = self.run_to_end(root, "-j", "3")
        self.assertEqual(code, 0, text)
        for label in ("test_ok.py A ", "test_ok.py B ", "test_imports.py test_ok.B ", "test_imports.py C "):
            self.assertIn(label, text)
        serial = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "dashboard/tests"], cwd=str(root),
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
        r, _ = rp.parse(serial.stderr)
        self.assertEqual(r, {"ran": 7, "verdict": "OK", "skipped": 1, "expected failures": 2})
        self.assertIn("Ran 7 tests in ", text)
        self.assertIn("OK (skipped=1, expected failures=2)", text)
        self.assertIn("4 units from 2 files (2 split into classes), 7 tests loaded", text)

    def test_a_record_with_unusable_values_and_several_patterns(self):
        """T113's review, finding 1: a string or a null in the record crashed every run. And `-p`
        given twice takes both patterns (before, the last one alone)."""
        root = self.tree(["test_ok.py", "test_fail.py", "test_none.py"],
                         record={"files": {"test_ok.py": "500", "test_fail.py": None}, "units": {"x": "y"}})
        code, text = self.run_to_end(root, "--list", "-p", "test_ok.py", "-p", "test_fail.py")
        self.assertEqual(code, 0, text)
        self.assertNotIn("Traceback", text)
        self.assertIn("2 units from 2 files (0 split into classes), 7 tests loaded", text)
        code, text = self.run_to_end(root, "-p", "test_ok.py", "-p", "test_n*.py")
        self.assertEqual(code, 0, text)
        self.assertIn("1 units from 1 files", text)
        record = json.loads(self.timings.read_text(encoding="utf-8"))
        self.assertEqual(sorted(record["files"]), ["test_ok.py"], "the unusable entries are gone from the file")
        self.assertEqual(record["units"], {"test_ok.py": record["files"]["test_ok.py"]})

    def test_a_browser_start_refused_in_a_child_fails_the_run(self):
        """T347: the unit's test passes, but its child was refused a browser start: the run fails and
        names it. The same tree without that file passes. Both runs have real-browser tests switched
        off through the variable (T350 R22), so this runs whatever the outer run's setting."""
        off = mock.patch.dict(os.environ, {browser_gate.VAR: "0"})
        off.start()
        self.addCleanup(off.stop)
        root = self.tree(["test_ok.py", "test_swallowed_browser.py"])
        code, text = self.run_to_end(root)
        self.assertIn("[browser tests: OFF (SCDASH_BROWSER_TESTS='0', switched off: any value but empty or 1)", text)
        self.assertIn("test_swallowed_browser.py", text)
        self.assertIn("OK", text, "unittest itself saw no failure")
        self.assertIn("the run FAILED: 1 browser start refused (T347)", text)
        self.assertIn("msedge.exe", text)
        self.assertEqual(code, 1, text)
        code, text = self.run_to_end(root, "-p", "test_ok.py")
        self.assertEqual(code, 0, text)
        self.assertNotIn("browser start refused", text)
        self.assertNotIn("msedge.exe", text)

    def test_a_units_loud_lines_reach_the_console_after_the_summary(self):
        """T368's review, finding F1: test_privacy says on stderr that its log tests skip, and under
        the runner that line was only in the unit's log. Every line of a log that starts with *** is
        now repeated after the summary, with its unit; one with anything before the *** is not."""
        root = self.tree(["test_ok.py", "test_loud.py"])
        code, text = self.run_to_end(root)
        self.assertEqual(code, 0, text)
        tail = text[text.rindex("\nRan "):]
        self.assertIn("\nsaid by the tests (each line of a unit's log that starts with ***):\n", tail)
        self.assertIn("\n  test_loud.py: *** test_loud: its tests SKIP, said on stderr ***\n", tail)
        self.assertIn("\n  test_loud.py: *** said by a test that passes, on stdout", tail)
        self.assertNotIn("not at the start of its line", text)
        self.assertEqual(tail.count("\n  test_loud.py: ***"), 2, tail)
        code, text = self.run_to_end(root, "-p", "test_ok.py")
        self.assertEqual(code, 0, text)
        self.assertNotIn("said by the tests", text)

    def test_failures_a_crash_and_a_hang_are_reported(self):
        root = self.tree(["test_ok.py", "test_fail.py", "test_exit.py", "test_hang.py"])
        code, text = self.run_to_end(root, "-j", "4", "--limit", "0.1")
        self.assertEqual(code, 1, text)
        self.assertRegex(text, r"test_fail\.py +3 tests  FAILED \(failures=1, errors=1\)")
        self.assertRegex(text, r"test_exit\.py +- tests  NO SUMMARY: exit 3")
        self.assertIn("test_hang.py passed the 0.1 min limit; ending it", text)
        self.assertRegex(text, r"test_hang\.py +- tests  KILLED at the limit: cut after \d+ s; last line of its log: "
                               r".*hanging now")
        self.assertIn("AssertionError: 1 != 2 : a failure on purpose", text)
        self.assertIn("RuntimeError: an error on purpose", text)
        self.assertIn("Ran 7 tests in ", text)
        self.assertIn("FAILED (failures=1, errors=1, skipped=1, expected failures=1, units not finished=2)", text)
        self.assertEqual(sorted(p.name for p in (root / "logs").iterdir()),
                         ["test_exit.py.log", "test_fail.py.log", "test_hang.py.log", "test_ok.py.log"])
        record = json.loads(self.timings.read_text(encoding="utf-8"))
        self.assertEqual(sorted(record["files"]), ["test_fail.py", "test_ok.py"], "a cut or crashed unit is not recorded")
        if WINDOWS:
            self.assertRegex(text, r"still in the run's job after every unit ended, ended with the runner: \d+ python\.exe")
            self.assertFalse(beating(self.beat), "the hung test's child ended with the runner")


@unittest.skipUnless(WINDOWS, "the job object and Ctrl+Break are Windows'")
class Ending(Case):
    def wait_for_beat(self):
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if self.beat.exists() and self.beat.stat().st_size > 3:
                return
            time.sleep(0.1)
        self.fail("the hung test's child never beat")

    def test_a_killed_runner_leaves_nothing(self):
        root = self.tree(["test_hang.py"])
        p = self.start(root, "-j", "2")
        self.wait_for_beat()
        p.kill()                                   # TerminateProcess: no clean-up runs in the runner
        p.wait(30)
        deadline = time.monotonic() + 15
        while beating(self.beat):
            self.assertLess(time.monotonic(), deadline, "the grandchild outlived the killed runner")

    def test_ctrl_break_ends_the_units_and_says_so(self):
        root = self.tree(["test_hang.py", "test_ok.py"])
        p = self.start(root, "-j", "1", group=True)     # test_ok.py waits: one unit at a time
        self.wait_for_beat()
        try:
            os.kill(p.pid, signal.CTRL_BREAK_EVENT)
        except OSError as e:                       # no console shared with the runner to send it through
            self.skipTest("Ctrl+Break could not be sent: %s" % e)
        self.assertEqual(p.wait(60), 130)
        text = self.console(root)
        self.assertIn("[run_parallel: interrupted; ending the 1 running units]", text)
        self.assertIn("FAILED (interrupted: units ended=1, not started=1)", text)
        deadline = time.monotonic() + 15
        while beating(self.beat):
            self.assertLess(time.monotonic(), deadline, "the grandchild outlived the interrupted run")

    def test_ctrl_break_during_the_listing_exits_130(self):
        """T113's review, finding 2: a Ctrl+C or Ctrl+Break while the tests were being listed escaped
        as a traceback, exit 0xC000013A. Now one line and 130 (the listing's child gets the same
        Ctrl+Break, and subprocess.run ends it through its handle in any case)."""
        root = self.tree(["test_ok.py", "test_slowimport.py"])
        p = self.start(root, group=True)
        listing = root / "listing.txt"
        deadline = time.monotonic() + 60
        while not listing.exists():
            self.assertLess(time.monotonic(), deadline, "the listing never reached the slow file")
            self.assertIsNone(p.poll(), self.console(root))
            time.sleep(0.1)
        try:
            os.kill(p.pid, signal.CTRL_BREAK_EVENT)
        except OSError as e:
            self.skipTest("Ctrl+Break could not be sent: %s" % e)
        self.assertEqual(p.wait(60), 130, self.console(root))
        text = self.console(root)
        self.assertIn("[run_parallel: interrupted while listing the tests; nothing ran]", text)
        self.assertNotIn("Traceback", text)
        self.assertFalse((root / "logs").exists() and any((root / "logs").iterdir()), "no unit ran")


class Guard(unittest.TestCase):
    """T350 R20: with real-browser tests on, on Windows, the test-browser guard's state (tools/headless.py)
    is said before the first unit and in the summary; a latch at the end fails the run, and the last lines
    say what to do. Shown with the helper's status() over a state folder of the test's own and a fake
    account read; the gate is turned on by patching enabled(), never through SCDASH_BROWSER_TESTS."""

    def setUp(self):
        self.h = browser_gate.helper()
        self.assertIsNotNone(self.h, "tools/headless.py loads")
        d = tempfile.TemporaryDirectory(prefix="scdash-guard-")
        self.addCleanup(d.cleanup)
        self.state = Path(d.name)
        self.bad = 0
        for p in (mock.patch.dict(os.environ, {self.h.STATE_ENV: str(self.state)}),
                  mock.patch.object(self.h, "ACCOUNT_READER", lambda: {"bad": self.bad, "locked": False, "age_s": 9})):
            p.start()
            self.addCleanup(p.stop)

    def test_a_latch_at_the_end_fails_the_run_and_the_last_lines_say_what_to_do(self):
        before = self.h.status()
        self.bad = 1
        (self.state / "TRIPPED.json").write_text('{"when": "2026-12-06 09:14:03", "before": 0, "after": 1}', encoding="utf-8")
        lines = []
        self.assertTrue(rp.guard_end(before, self.h.status(), out=lines.append))
        self.assertEqual(lines[0], "[test-browser guard: bad-password count before 0, after 1; latch SET]")
        self.assertIn("the run FAILED: the test-browser guard's latch is set", lines[1])
        self.assertIn('"after": 1', lines[2], "the latch's text")
        self.assertIn("Stop all browser work", lines[-3])
        self.assertIn("Tell your lead", lines[-2])
        self.assertIn("python tools/headless.py status", lines[-2])
        self.assertIn("Do not delete the latch", lines[-1])

    def test_no_latch_one_line_and_the_run_stands(self):
        st = self.h.status()
        lines = []
        self.assertFalse(rp.guard_end(st, st, out=lines.append))
        self.assertEqual(lines, ["[test-browser guard: bad-password count before 0, after 0; latch none]"])

    def test_the_line_before_the_first_unit_only_with_the_gate_on_on_windows(self):
        lines = []
        with mock.patch.object(browser_gate, "enabled", return_value=False):
            self.assertEqual(rp.guard_start(out=lines.append), (None, None))
        self.assertEqual(lines, [])
        with mock.patch.object(browser_gate, "enabled", return_value=True), mock.patch.object(rp.sys, "platform", "win32"):
            helper, st = rp.guard_start(out=lines.append)
        self.assertIs(helper, self.h)
        self.assertEqual(len(lines), 1)
        self.assertIn("bad-password count 0; latch none; proof none; state folder %s" % self.state, lines[0])
        self.assertFalse(any(self.state.iterdir()), "status() writes nothing")
        with mock.patch.object(browser_gate, "enabled", return_value=True), mock.patch.object(rp.sys, "platform", "win32"), \
                mock.patch.object(browser_gate, "helper", return_value=None):
            self.assertEqual(rp.guard_start(out=lines.append), (None, None))
        self.assertIn("could not be loaded", lines[-1])

    @unittest.skipUnless(WINDOWS, "the guard exists only on Windows")
    def test_a_latch_at_the_end_makes_main_exit_1(self):
        """_main itself, in this process, with the gate on (enabled() patched), the fake account read and
        the test's own state folder: one small real unit (test_plan.py) runs and passes; with no latch the
        run exits 0, with a latch it exits 1 and its last line says not to delete it."""
        import contextlib
        import io
        work = tempfile.TemporaryDirectory(prefix="scdash-guard-run-")
        self.addCleanup(work.cleanup)
        argv = ["-p", "test_plan.py", "-j", "1", "--no-split", "--logs", str(Path(work.name) / "logs"),
                "--timings", str(Path(work.name) / "timings.json")]

        def main():
            out = io.StringIO()
            with mock.patch.object(browser_gate, "enabled", return_value=True), \
                    mock.patch.object(rp, "_Win", side_effect=OSError("no job object in a test")), \
                    contextlib.redirect_stdout(out):
                code = rp._main(argv)
            return code, out.getvalue().strip().splitlines()
        code, lines = main()
        self.assertEqual(code, 0, lines[-12:])
        self.assertTrue(any(ln.startswith("[test-browser guard (tools/headless.py): bad-password count 0; latch none")
                            for ln in lines), lines[-12:])
        self.assertEqual(lines[-1], "[test-browser guard: bad-password count before 0, after 0; latch none]")
        (self.state / "TRIPPED.json").write_text('{"when": "2026-12-06 09:14:03", "before": 0, "after": 1}', encoding="utf-8")
        code, lines = main()
        self.assertEqual(code, 1, lines[-12:])
        self.assertIn("Do not delete the latch", lines[-1])

    def test_main_ends_with_the_guard_lines(self):
        """The runner calls guard_end last, after the totals, so a latch's instructions end the output."""
        src = (HERE / "run_parallel.py").read_text(encoding="utf-8")
        main = src[src.index("def _main("):]
        self.assertLess(main.index("guard_start()"), main.index("run(units, jobs"))
        self.assertGreater(main.index("guard_end("), main.index("tests loaded ran"))


if __name__ == "__main__":
    unittest.main()
