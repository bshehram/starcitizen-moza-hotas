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
}


def make_tree(names):
    root = Path(tempfile.mkdtemp(prefix="rp-test-"))
    tests = root / "dashboard" / "tests"
    tests.mkdir(parents=True)
    shutil.copy2(HERE / "run_parallel.py", tests / "run_parallel.py")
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
        env = dict(os.environ, T113_BEAT=str(self.beat))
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


if __name__ == "__main__":
    unittest.main()
