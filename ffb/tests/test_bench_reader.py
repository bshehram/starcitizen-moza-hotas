"""Bench step J6, `reader` (plan T693 section 13.18, the lead's ruling on review T748's F4; T762):
does a reader beside a PLAYING sender leave its effect alone? The step runs here on --fake in real
time, with a real `--child reader` process (a FakeBenchBase stands in for the reader's base); no test
opens a device or loads the DLL.

The breaks, each made and seen to fail its test here (T762's notes):
- the step re-sends nothing after its first send (`due[0]` set to never in `send`):
  `test_J6_reader_passes_on_the_fake`;
- the per-call rules of `_reader_proof` dropped (its three `failed.append` for a call):
  `test_J6_a_close_that_cuts_the_play_fails`;
- the call's own error dropped from its record (`_reader_call`'s last `if`):
  `test_J6_a_reader_that_cannot_open_fails_with_its_words`."""
import io
import json
import math
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import scffb_testlib as tl
from scffb import base, bench, moza
from test_bench import Tmp

# A reader child whose base cannot open: the real `run_reader`, its base a stand-in that raises.
FAILING_READER = (
    "import sys\nsys.path.insert(0, sys.argv[1])\nfrom scffb import base, bench\n"
    "class B:\n"
    "    def open(self):\n"
    "        raise base.BaseUnavailable('no flight base listed')\n"
    "    def close(self):\n"
    "        pass\n"
    "bench._reader_base = lambda fake: B()\n"
    "sys.exit(bench.run_reader(False))\n")


class StubSdk:
    def version(self):
        return "1.0.0.6"

    def devices(self):
        return [{"id": 1}, {"id": 2}]

    def parameters(self, handle):
        return [(95, "a", True, False), (96, "b", True, False), (312, "c", True, True)]


class StubReader:
    """moza.MozaBase's stand-in for `run_reader`: records `reader`, its closes; `fails` on open."""
    made = []
    fails = None

    def __init__(self, reader=False, **kw):
        self.reader, self.closed, self.handle, self.sdk = reader, 0, 7, StubSdk()
        StubReader.made.append(self)

    def open(self):
        if StubReader.fails is not None:
            raise StubReader.fails
        return dict(base.DEFAULT_INFO)

    def info(self):
        return dict(base.DEFAULT_INFO)

    def close(self):
        self.closed += 1


class ReaderStep(Tmp):
    """The `reader` step on --fake in real time, with a real reader child process."""

    def real_time_bench(self, cut=None):
        def make():
            b = bench.FakeBenchBase(bench.REAL_CLOCK)
            if cut is not None:                 # a reader's call of this kind stops the play
                b.reader_cut, b.readers = cut, bnch.reader_log()
            return b
        bnch = bench.Bench(make, bench.SimStick(bench.REAL_CLOCK), bench.REAL_CLOCK, time.sleep,
                           self.tmp / "bench-r.json", fake=True, say=self.said.append,
                           realtime=True)
        bnch.open()
        bnch.rest()
        return bnch

    def test_J6_reader_passes_on_the_fake(self):
        r = self.real_time_bench().step_reader()
        self.assertEqual(r["failed"], [], r["failed"])
        self.assertEqual((r["wave"], r["axis"], r["period_ms"], r["bench_size"]),
                         ("sine", "y", 50, bench.HANDS_OFF_PCT))
        self.assertEqual([(c["n"], c["call"]) for c in r["calls"]],
                         [(n, call) for n in (1, 2, 3) for call in ("open", "close")])
        for c in r["calls"]:
            # the child's own times (REAL_CLOCK crosses processes) fall between the word and the
            # answer, and its call ended without an error
            self.assertLessEqual(c["word_ms"], c["t0_ms"], c)
            self.assertLessEqual(c["t0_ms"], c["t1_ms"], c)
            self.assertLessEqual(c["t1_ms"], c["seen_ms"], c)
            self.assertIsNone(c["error"])
            self.assertLessEqual(c["gap_ms"], 2 * 50)
            self.assertTrue(bench.READER_AMP[0] <= c["amp"][0] <= c["amp"][1] <= bench.READER_AMP[1])
            self.assertTrue(c["around"])
        opens = [c for c in r["calls"] if c["call"] == "open"]
        self.assertEqual([c["read"]["info"] for c in opens], [dict(base.DEFAULT_INFO)] * 3)
        # the next re-send waits READER_HOLD_OFF_S after each word, and the play is never left
        # without a send for MAX_LIFE_MS
        sends = r["sends_ms"]
        for c in r["calls"]:
            nxt = min(s for s in sends if s > c["word_ms"])
            self.assertGreaterEqual(nxt - c["word_ms"], 1000 * bench.READER_HOLD_OFF_S - 1)
        self.assertLess(max(b - a for a, b in zip(sends, sends[1:])), bench.limits.MAX_LIFE_MS)
        self.assertGreater(r["before"], r["floor"])
        self.assertTrue(r["return"]["back"])
        # the --fake child wrote its calls where a FakeBenchBase's `reader_cut` reads them
        logged = (self.tmp / "bench-r.readers").read_text(encoding="utf-8").split()
        self.assertEqual(logged[0::3], ["open", "close"] * 3)

    def test_J6_a_close_that_cuts_the_play_fails(self):
        r = self.real_time_bench(cut="close").step_reader()
        closes = [c for c in r["calls"] if c["call"] == "close"]
        opens = [c for c in r["calls"] if c["call"] == "open"]
        self.assertEqual(len(closes), 3)
        for c in closes:
            self.assertGreater(c["gap_ms"], 2 * 50, c)
            self.assertTrue(any(f.startswith("reader %d's close: the play cut out for " % c["n"])
                                for f in r["failed"]), r["failed"])
        for c in opens:
            self.assertLessEqual(c["gap_ms"], 2 * 50, c)
            self.assertFalse(any(f.startswith("reader %d's open" % c["n"]) for f in r["failed"]))

    def test_J6_a_reader_that_cannot_open_fails_with_its_words(self):
        def failing(self_):
            return subprocess.Popen([sys.executable, "-c", FAILING_READER, str(tl.FFB)],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, text=True, bufsize=1)
        b = self.real_time_bench()
        with mock.patch.object(bench.Bench, "reader_child", failing):
            r = b.step_reader()
        words = "failed: BaseUnavailable: no flight base listed"
        self.assertIn("the reader's 1st open " + words, r["failed"])
        self.assertEqual([f for f in r["failed"] if f.endswith(words)],
                         ["the reader's %s open %s" % (n, words) for n in ("1st", "2nd", "3rd")])
        self.assertEqual(len(r["calls"]), 6)          # every call given, each close answered
        self.assertEqual([c["error"] for c in r["calls"] if c["call"] == "close"], [None] * 3)

    def test_J6_a_reader_that_does_not_start_fails(self):
        def silent(self_):
            return subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, text=True, bufsize=1)
        b = self.real_time_bench()
        with mock.patch.object(bench.Bench, "reader_child", silent), \
                mock.patch.object(bench, "READER_START_S", 0.5):
            r = b.step_reader()
        self.assertEqual(r["failed"], ["the reader did not start (no answer)"])
        self.assertEqual(r["calls"], [])


class RunReader(unittest.TestCase):
    """The child itself, in this process: what it makes, answers and closes."""

    def setUp(self):
        StubReader.made, StubReader.fails = [], None

    def answers(self, words, fake=False, trace=None):
        said = io.StringIO()
        with mock.patch.object(moza, "MozaBase", StubReader):
            code = bench.run_reader(fake, trace, io.StringIO(words), said)
        lines = said.getvalue().splitlines()
        return code, lines[0], [json.loads(x) for x in lines[1:]]

    def test_J6_the_real_reader_is_a_probe_reader_and_reads_what_the_probe_reads(self):
        code, first, a = self.answers("open\nclose\nopen\nend\nopen\n")
        self.assertEqual((code, first), (bench.EXIT_OK, "ready"))
        self.assertEqual([x["call"] for x in a], ["open", "close", "open"])     # nothing after end
        self.assertTrue(all(x["error"] is None for x in a))
        self.assertTrue(a[0]["t0"] <= a[0]["t_open"] <= a[0]["t1"] <= a[1]["t0"] <= a[1]["t1"])
        self.assertEqual(a[0]["read"], {"info": dict(base.DEFAULT_INFO), "sdk_version": "1.0.0.6",
                                        "devices": 2, "parameters": 3})
        self.assertEqual([m.reader for m in StubReader.made], [True, True])
        self.assertEqual([m.closed for m in StubReader.made], [1, 1])  # the end closes the second

    def test_J6_an_open_that_fails_is_answered_with_its_words(self):
        StubReader.fails = base.BaseUnavailable("no flight base listed")
        code, _, a = self.answers("open\nclose\n")
        self.assertEqual(code, bench.EXIT_OK)
        self.assertEqual(a[0]["error"], "BaseUnavailable: no flight base listed")
        self.assertNotIn("read", a[0])
        self.assertEqual(a[1]["error"], None)

    def test_J6_the_fake_reader_logs_its_calls_and_makes_no_real_base(self):
        folder = Path(tempfile.mkdtemp(prefix="scffb-reader-"))
        self.addCleanup(shutil.rmtree, str(folder), True)
        log = folder / "r.readers"
        code, _, a = self.answers("open\nclose\n", fake=True, trace=log)
        self.assertEqual(StubReader.made, [])
        self.assertEqual(a[0]["read"], {"info": dict(base.DEFAULT_INFO)})
        lines = log.read_text(encoding="utf-8").splitlines()
        self.assertEqual([ln.split()[0] for ln in lines], ["open", "close"])
        self.assertAlmostEqual(float(lines[0].split()[1]), a[0]["t0"], places=5)


def sine_trace(stop=4000, every=20.0, cut=None, half=None, lead_quiet=False):
    """A 50 ms sine of 7.5 % on y read every `every` ms, rest (x -0.008, y 0.0045); `cut` = (from,
    to) reads the rest there, `half` = (from, to) half the play there."""
    own = 7.5 / 100.0 * moza.FULL_TORQUE
    out, t = [], 0.0
    while t <= stop:
        a = own
        if cut and cut[0] <= t < cut[1] or lead_quiet and t < 600:
            a = 0.0
        elif half and half[0] <= t < half[1]:
            a = own / 2.0
        out.append([round(t, 1), -0.008, 0.0045 + a * math.sin(2 * math.pi * (t + 3.0) / 50.0)])
        t += every
    return out


CALLS = [{"n": 1, "call": "open", "word_ms": 1000.0, "seen_ms": 1500.0},
         {"n": 1, "call": "close", "word_ms": 2200.0, "seen_ms": 2250.0}]
REST = {"x": -0.008, "y": 0.0045}


class ReaderProof(unittest.TestCase):
    """`_reader_proof` on made traces: the limits as set (T762)."""

    def proof(self, trace, calls=CALLS):
        return bench._reader_proof(trace, REST, "y", 7.5, 50, calls, 600.0, 4000.0)

    def test_J6_a_steady_play_passes(self):
        p = self.proof(sine_trace())
        self.assertEqual(p["failed"], [])
        self.assertEqual(p["gap_limit_ms"], 100)
        self.assertLessEqual(p["longest_gap_ms"], 100)
        self.assertEqual([c["window_ms"] for c in p["calls"]], [[1000.0, 1800.0], [2200.0, 2550.0]])

    def test_J6_a_cut_in_a_calls_window_fails_that_call(self):
        p = self.proof(sine_trace(cut=(2230, 2430)))
        self.assertEqual(len(p["failed"]), 2, p["failed"])     # the gap and the amplitude
        self.assertTrue(p["failed"][0].startswith("reader 1's close: the play cut out for "))
        self.assertTrue(p["failed"][1].startswith("reader 1's close: the play fell to "))
        self.assertGreater(p["calls"][1]["gap_ms"], 100)
        self.assertLessEqual(p["calls"][0]["gap_ms"], 100)

    def test_J6_a_cut_of_three_periods_fails_on_its_gap(self):
        p = self.proof(sine_trace(cut=(1100, 1250)))
        self.assertEqual([f.split(":")[0] for f in p["failed"]], ["reader 1's open"])
        self.assertIn("the play cut out for", p["failed"][0])

    def test_J6_half_the_play_fails_on_the_amplitude(self):
        p = self.proof(sine_trace(half=(1000, 1800)))
        self.assertEqual(len(p["failed"]), 1, p["failed"])
        self.assertTrue(p["failed"][0].startswith("reader 1's open: the play fell to 0.5"))

    def test_J6_a_cut_outside_the_calls_fails_too(self):
        p = self.proof(sine_trace(cut=(3000, 3300)))
        self.assertEqual(len(p["failed"]), 1, p["failed"])
        self.assertIn("outside the reader calls", p["failed"][0])

    def test_J6_no_play_in_the_lead_in_fails(self):
        p = self.proof(sine_trace(lead_quiet=True))
        self.assertEqual(p["failed"], ["the play does not show in the torque reading before the "
                                       "first reader call"])


class Routing(Tmp):
    """`reader` runs in a fresh process on the simulated clock, in this one in real time."""

    def test_J6_reader_is_a_real_time_step_after_second(self):
        self.assertEqual(bench.STEPS[-3:], ("second", "reader", "after"))
        self.assertIn("reader", bench.REAL_TIME_STEPS)
        self.assertNotIn("reader", bench.NO_SDK_STEPS)

    def test_J6_on_the_simulated_clock_reader_runs_in_a_fresh_process(self):
        for realtime, fresh in ((False, 1), (True, 0)):
            b = self.bench(out="bench-%s.json" % realtime)
            b.realtime = b.scale = True
            seen = []
            with mock.patch.object(bench.Bench, "in_fresh_process",
                                   lambda self_, name: seen.append(name) or {"failed": []}), \
                    mock.patch.object(bench.Bench, "step_reader",
                                      lambda self_: seen.append("here") or {"failed": []}), \
                    mock.patch.object(bench.Bench, "rest", lambda self_: None):
                b.realtime = realtime
                self.assertEqual(b.run(["reader"]), bench.EXIT_OK)
            self.assertEqual(seen, ["reader"] if fresh else ["here"], realtime)


if __name__ == "__main__":
    unittest.main()
