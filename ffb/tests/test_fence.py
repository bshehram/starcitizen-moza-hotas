"""The tests' fence (R19), the plan's constants (section 5.4), and the text rules: the pure modules
use no clock, thread, file or ctypes; no module but governor.py calls a Base."""
import os
import re
import unittest

import scffb_testlib as tl
from scffb import limits

PURE = ("model.py", "effects.py", "governor.py")
FORBIDDEN_IN_PURE = (r"\bimport\s+time\b", r"\bfrom\s+time\b", r"\btime\.", r"\bsleep\b",
                     r"\bthreading\b", r"(?<!def )(?<![.\w])open\(", r"\bctypes\b", r"\bimport\s+os\b",
                     r"\bsubprocess\b", r"\bsocket\b", r"\bpathlib\b")
# A send to the base: only the governor makes one (bench.py is the plan's one exception, and
# base.py and moza.py are the implementations).
BASE_CALL = re.compile(r"\.(periodic|spring|stop_all|stop|constant|damper)\(|"
                       r"\bbase\.(open|info|close)\(")
MAY_CALL = ("governor.py", "base.py", "moza.py", "bench.py")


def _sources():
    for path in sorted(tl.PACKAGE.glob("*.py")):
        yield path.name, path.read_text(encoding="utf-8")


def _code(text):
    """The text without its comments (the docstrings' prose is written so it matches no rule)."""
    return "\n".join(line.split("#", 1)[0] for line in text.splitlines())


class Fence(unittest.TestCase):
    def test_R19_testlib_sets_the_fence(self):
        self.assertEqual(os.environ.get("SCFFB_TEST"), "1")
        self.assertEqual(os.environ.get("SCDASH_TEST_NO_GAME"), "1")

    def test_R19_the_tests_drive_only_a_fake_base(self):
        r = tl.run(iter([(0.0, {"readings": {}})]))
        self.assertIsInstance(r.base, tl.base.FakeBase)
        self.assertIs(r.governor.base, r.base)

    def test_limits_are_the_plans(self):
        for name, value in tl.PLAN_LIMITS.items():
            self.assertEqual(getattr(limits, name), value, name)

    def test_pure_modules_have_no_clock_thread_file_or_ctypes(self):
        for name, text in _sources():
            if name not in PURE:
                continue
            for pattern in FORBIDDEN_IN_PURE:
                self.assertIsNone(re.search(pattern, _code(text)), "%s: %s" % (name, pattern))

    def test_no_base_call_outside_governor(self):
        found = []
        for name, text in _sources():
            if name in MAY_CALL:
                continue
            for n, line in enumerate(_code(text).splitlines(), 1):
                if BASE_CALL.search(line):
                    found.append("%s:%d" % (name, n))
        self.assertEqual(found, [])

    def test_no_base_call_check_can_fail(self):
        self.assertTrue(BASE_CALL.search("    self.base.stop_all()"))
        self.assertTrue(BASE_CALL.search("x.periodic(1, 'sine')"))

    def test_R4_push_methods_only_in_bench_and_moza(self):
        for name, text in _sources():
            if name in ("bench.py", "moza.py"):
                continue
            for word in ("BenchBase", "constant(", "damper("):
                self.assertNotIn(word, text, name)

    def test_R16_no_ctypes_outside_moza_and_sdkfile(self):
        for name, text in _sources():
            if name not in ("moza.py", "sdkfile.py"):
                self.assertIsNone(re.search(r"\bctypes\b", _code(text)), name)


    def test_R120_the_raw_spring_only_in_bench_and_moza(self):
        for name, text in _sources():
            if name not in ("bench.py", "moza.py"):
                self.assertNotIn("spring_raw", text, name)

    def test_R131_the_center_is_the_benchs_alone(self):
        """Plan 13.23 OF2: `_condition` (the service's) sends the literal 0 as its center, and only
        bench.py passes a `center` to a spring."""
        text = (tl.PACKAGE / "moza.py").read_text(encoding="utf-8")
        cond = text[text.index("    def _condition("):text.index("    def spring(")]
        lines = [x.strip() for x in cond.splitlines() if "centerPointOffset" in x]
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("0,"), lines[0])
        for name, text in _sources():
            code = _code(text)
            if name not in ("bench.py", "moza.py"):
                self.assertIsNone(re.search(r"\bcenter\s*=", code), name)
        bench_code = _code((tl.PACKAGE / "bench.py").read_text(encoding="utf-8"))
        self.assertIn("center=center", bench_code)

    def test_R125_the_bench_never_waits_on_the_keyboard(self):
        text = _code((tl.PACKAGE / "bench.py").read_text(encoding="utf-8"))
        for word in ("input(", "msvcrt", "getch"):
            self.assertNotIn(word, text)

if __name__ == "__main__":
    unittest.main()
