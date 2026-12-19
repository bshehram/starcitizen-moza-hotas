"""bench.py (plan T693 stage M2: R1, R3, R4, R19, R43 to R46, section 4.5 U4 and U6, section 4.6
part 3, section 4.7 and section 4.8: R47, R48) on FakeBenchBase and a simulated stick. No test loads
the real DLL, opens a device or reads real HID (the fence of scffb_testlib). The tests named Hn and
Pn are the breaks of brief M2's "What 4.6 adds" H and "What 4.7 adds" P: each fails when its rule is
broken. The tests numbered 1 to 10 (test_1_..., in ReturnRule, PushesUnderTheStop and ScaleStops)
are those of "What 4.8 adds" Y. TorquePeriod, PeriodProof and PeriodStep, and test_H5_6 and
test_7_5, are the tests of "What 4.9 adds" AE (R49, R50), numbered as there; its 11 is in
test_fake_command_exits_0_and_writes_every_step."""
import argparse
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import scffb_testlib as tl
from scffb import base, bench, hold, limits, moza

# The bench's raw paths (plan 13.22.4 G7; the lead's rulings on stage G-B): the hands-off `spring`
# and `damper` steps send through them since G-B, so every check of what is sent sees them (review
# T817, finding F4). Their sizes are raws, never percents: read them with HANDS_OFF_RAW or pct_of.
RAW_EFFECTS = ("spring_raw", "damper_raw")
EFFECTS = ("periodic", "constant", "spring", "damper") + RAW_EFFECTS
SIZE = {"periodic": 3, "constant": 2, "spring": 3, "damper": 3,      # the magnitude's place
        "spring_raw": 3, "damper_raw": 3}                            # the raw saturation's
# The hands-off steps' raws (R52, R62; the lead's rulings on stage G-B), (coefficient, saturation)
# at most: the `spring` step's SPRING_COEFFICIENT_RAW and SPRING_SATURATION_RAWS' top, and the
# `damper` step's DAMPER_COEFFICIENT_RAW and DAMPER_SATURATION_RAW.
HANDS_OFF_RAW = {"spring_raw": (10000, 2500), "damper_raw": (10000, 1000)}


def pct_of(c):
    """A sent command's size in percent of full torque, as the bench's per-axis sum counts it: a
    magnitude or a percent saturation as sent; a raw spring its true share at the measured unit, raw
    x 100 / 32767 (ruling T831 BL3); a raw damper raw / 100, the counted unit of 10000 (the lead's
    ruling A2 on stage G-B). Until T1046 both counted raw / 100 here, which the cap of 20 has no
    room for: the `spring` step's 2,500 would count 25, where it is 7.63 %."""
    size = abs(c.args[SIZE[c.method]])
    if c.method == "spring_raw":
        return size * 100.0 / 32767
    return size / 100.0 if c.method == "damper_raw" else size


def ladder(axis, end=0.01, late=0.0, pp=0.0):
    """A made-up ladder of one axis (plan 4.10 AO): every share's push came back, left the stick
    `end` out and was `late` from 100 ms on; every square's peak to peak `pp`."""
    return [{"axis": axis, "share": s, "pct": bench.at(s), "square": {"pp": pp},
             "push": {"end": end, "peak": 1.2 * end}, "back": True,
             "return": {"back": True, "curve": [[0, end], [50, end / 2], [100, late], [150, late]]}}
            for s in bench.SCALE_SHARES]


# "found" as a real passed step has it: since ruling T846 D6 `gate_word` opens on no other
PASSED = {"passed": True, "found": "32767", "info": dict(base.DEFAULT_INFO), "full_scale": 32767,
          "raw_ceiling": moza.RAW_CEILING, "rest": {"torque_mean": {"x": 0.0, "y": 0.0}},
          "values": ladder("y") + ladder("x")}


class StubChild:
    """The kill step's child, in process: the trace says its square is live until it is killed,
    and then for `after_s` more (the last refresh's life)."""

    def __init__(self, trace, clock, after_s):
        self.trace, self.clock, self.after_s, self.killed = trace, clock, after_s, False
        trace.write_text("%.6f\n" % (clock() + 1000.0), encoding="utf-8")

    def kill(self):
        if not self.killed:
            self.killed = True
            with open(str(self.trace), "a", encoding="utf-8") as f:
                f.write("%.6f\n" % (self.clock() + self.after_s))

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return 0 if self.killed else None


def cap_25():
    """The cap and the raw ceiling of the runs at 25 % (the 5:07 PM file, the measured stick), for a
    test about that cap (brief CAP75 A3): a context manager that patches both."""
    stack = contextlib.ExitStack()
    stack.enter_context(mock.patch.object(limits, "HARD_CAP_PCT", 25.0))
    stack.enter_context(mock.patch.object(moza, "RAW_CEILING", 8192))
    return stack


def at_25(test):
    """In `setUp`: run this test at the cap of 25 (`cap_25`)."""
    stack = cap_25()
    stack.__enter__()
    test.addCleanup(stack.close)


def at_40(test):
    """Run this test at the cap of 40 and its raw ceiling, 13,107 (Dec 14 to 19): the rules over 25 %
    of torque (`top`, plan 4.11) have no ladder value to judge at the shipped 20."""
    for patch in (mock.patch.object(limits, "HARD_CAP_PCT", 40.0),
                  mock.patch.object(moza, "RAW_CEILING", 13107)):
        patch.start()
        test.addCleanup(patch.stop)


def raw_magnitudes(calls):
    """The raw magnitude of every periodic and constant sent, in order."""
    return [moza.raw("magnitude", abs(c.args[SIZE[c.method]])) for c in calls
            if c.method in ("periodic", "constant") and c.outcome == "ok"]


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scffb-bench-"))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.said = []

    def bench(self, info_change=None, rest_level=None, torque_factor=1.0, read_s=0.0,
              period_map=None, out="bench-t.json", attrs=None):
        """An in-process fake bench on the simulated clock; `self.bases` keeps every base made.
        `read_s` and `period_map` go to each FakeBenchBase (plan 4.9 AE), and `attrs` too (plan
        4.10 AO: `resend`, `min_play_ms`); `out` names the file."""
        clock = bench.SimClock()
        self.bases = []
        stick = bench.SimStick(clock)

        def make():
            b = bench.FakeBenchBase(clock)
            b.torque_factor, b.read_s = torque_factor, read_s
            if period_map is not None:
                b.period_map = period_map
            if rest_level is not None:
                b.rest_level = dict(rest_level)
            for k, v in (attrs or {}).items():
                setattr(b, k, v)
            if info_change is not None and self.bases:
                b._info.update(info_change)
            self.bases.append(b)
            stick.fake = b
            return b
        self.stick, self.out = stick, self.tmp / out
        return bench.Bench(make, stick, clock, clock.sleep, self.out, fake=True,
                           say=self.said.append, realtime=False)

    def result(self):
        return json.loads(getattr(self, "out", self.tmp / "bench-t.json").read_text(encoding="utf-8"))

    def calls(self):
        return [c for fb in getattr(self, "bases", []) for c in fb.calls]

    def record(self, name, scale, fake=True):
        (self.tmp / name).write_text(json.dumps({"fake": fake, "steps": {"scale": scale}}),
                                     encoding="utf-8")


class Fence(unittest.TestCase):
    def test_R4_benchbase_constant_and_damper_only_in_bench_and_moza(self):
        found = []
        for path in sorted(tl.PACKAGE.glob("*.py")):
            if path.name in ("bench.py", "moza.py"):
                continue
            text = path.read_text(encoding="utf-8")
            found += ["%s: %s" % (path.name, w) for w in ("BenchBase", "constant(", "damper(")
                      if w in text]
        self.assertEqual(found, [])

    def test_R4_check_can_fail(self):
        text = (tl.PACKAGE / "bench.py").read_text(encoding="utf-8")
        for word in ("BenchBase", "constant(", "damper("):
            self.assertIn(word, text)


class Refused(Tmp):
    def test_real_bench_refused_while_a_scale_is_none_loading_nothing(self):
        args = argparse.Namespace(child=None, fake=False, step=None, out=str(self.tmp / "b.json"),
                                  lock=None, trace=None, expect=None)
        with mock.patch.dict(moza.FULL_SCALE, {"magnitude": None, "coefficient": None,
                                               "saturation": None}), \
                mock.patch.object(moza, "PERIOD_RAW_PER_MS", None), \
                mock.patch.object(moza, "load", side_effect=AssertionError("loaded")), \
                mock.patch.object(bench, "HidStick", side_effect=AssertionError("HID")), \
                mock.patch("builtins.print") as said:
            code = bench.cmd_bench(args)
        self.assertEqual(code, bench.EXIT_SCALE)
        text = said.call_args[0][0]
        for name in ("moza.FULL_SCALE['magnitude']", "moza.FULL_SCALE['coefficient']",
                     "moza.FULL_SCALE['saturation']", "moza.PERIOD_RAW_PER_MS"):
            self.assertIn(name, text)
        self.assertFalse((self.tmp / "b.json").exists())

    def test_scales_missing_is_empty_as_shipped(self):
        self.assertEqual(bench.scales_missing(), [])


class ScaleLadder(unittest.TestCase):
    """R43 (plan section 4.5 U4): the staircase itself."""

    def test_steps_of_at_most_1_55_from_4_percent_of_the_cap_to_the_cap(self):
        shares = bench.SCALE_SHARES
        self.assertEqual((shares[0], shares[-1]), (0.04, 1.0))
        self.assertTrue(all(b / a <= 1.55 for a, b in zip(shares, shares[1:])))
        pct = [bench.at(s) for s in shares]
        self.assertEqual(moza.raw("magnitude", pct[0]), 262)            # at the cap 20 (T1046; 524 at 40)
        top = moza.raw("magnitude", pct[-1])                            # 6,553, the ceiling 6,553
        self.assertTrue(0 <= moza.RAW_CEILING - top <= 10, top)
        self.assertTrue(all(moza.raw("magnitude", p) <= moza.RAW_CEILING for p in pct))
        self.assertEqual(bench.STEPS[0], "scale")
        self.assertAlmostEqual(bench.scale_stop_torque(), 0.32768)       # twice 20 % of 0.8192 (0.65536 at 40)
        with cap_25():
            self.assertEqual(moza.raw("magnitude", bench.at(shares[0])), 328)
            self.assertEqual(moza.raw("magnitude", bench.at(shares[-1])), moza.RAW_CEILING)
            self.assertAlmostEqual(bench.scale_stop_torque(), 0.4096)
        self.assertAlmostEqual(bench.life_floor(7.5), 0.075 * 0.8192 / 3)         # 0.02048


class Gate(Tmp):
    """R43: no step but scale sends anything until scale has passed on the base as it is set."""

    def assert_nothing_sent(self):
        self.assertEqual([c for c in self.calls() if c.method in EFFECTS + ("stop_all",)], [])

    def test_a_step_alone_with_no_scale_on_record_is_refused(self):
        for step in bench.STEPS[1:]:
            b = self.bench()
            self.assertEqual(b.run((step,)), bench.EXIT_GATE, step)
            self.assert_nothing_sent()
            self.assertIn("refused", self.result()["stopped"])

    def test_a_failed_scale_or_another_info_is_refused(self):
        self.record("bench-old.json", dict(PASSED, passed=False))
        b = self.bench()
        self.assertEqual(b.run(("push",)), bench.EXIT_GATE)
        self.assert_nothing_sent()
        self.record("bench-new.json", dict(PASSED, info=dict(base.DEFAULT_INFO, spring=50)))
        b = self.bench()
        self.assertEqual(b.run(("push",)), bench.EXIT_GATE)
        self.assert_nothing_sent()
        self.assertIn("settings differ", self.result()["stopped"])

    def test_T846_R6_a_passed_step_that_found_no_unit_is_refused(self):
        # ruling T846 D6 (2.2 B.4): a passed record with `found` "not known", or none, opens nothing
        for i, rec in enumerate((dict(PASSED, found="not known"),
                                 {k: v for k, v in PASSED.items() if k != "found"})):
            self.assertEqual(bench.gate_word(rec, None), "the newest scale step did not find the unit")
            self.record("bench-n%d.json" % i, rec)
            b = self.bench()
            self.assertEqual(b.run(("push",)), bench.EXIT_GATE)
            self.assert_nothing_sent()
            self.assertIn("did not find the unit", self.result()["stopped"])
        for found in ("32767", "weaker"):
            self.assertIsNone(bench.gate_word(dict(PASSED, found=found), None))
        self.assertEqual(bench.gate_word(dict(PASSED, passed=False, found="not known"), None),
                         "the newest scale step did not pass")      # the passed check stays first

    def test_a_real_result_does_not_open_a_fake_run_and_the_newest_counts(self):
        self.record("bench-real.json", PASSED, fake=False)
        b = self.bench()
        self.assertEqual(b.run(("push",)), bench.EXIT_GATE)
        self.record("bench-fake.json", PASSED)
        b = self.bench()
        self.assertEqual(b.run(("push",)), bench.EXIT_OK, self.said)
        self.assertEqual(self.result()["gate"], "bench-fake.json")

    def test_P13_a_scale_passed_at_another_ceiling_opens_nothing(self):
        for i, change in enumerate(({"raw_ceiling": 2500}, {"full_scale": 10000},
                                    {"raw_ceiling": None}, {"full_scale": None})):
            rec = {k: v for k, v in dict(PASSED, **change).items() if v is not None}
            self.record("bench-c%d.json" % i, rec)
            b = self.bench()
            self.assertEqual(b.run(("smoke",)), bench.EXIT_GATE, change)
            self.assert_nothing_sent()
            self.assertIn("scale has not passed at this ceiling", self.result()["stopped"])
            said = io.StringIO()
            self.assertEqual(bench.run_child("push", True, self.tmp / "c.lock", self.tmp / "c.trace",
                                             self.tmp / ("bench-c%d.json" % i), said),
                             bench.EXIT_GATE)
            self.assertEqual(said.getvalue(), "refused\n")

    def test_a_child_that_would_send_force_checks_the_gate_itself(self):
        lock, trace = self.tmp / "c.lock", self.tmp / "c.trace"
        self.record("bench-x.json", dict(PASSED, info=dict(base.DEFAULT_INFO, spring=50)))
        for expect in (None, self.tmp / "none.json", self.tmp / "bench-x.json"):
            said = io.StringIO()
            self.assertEqual(bench.run_child("push", True, lock, trace, expect, said),
                             bench.EXIT_GATE, expect)
            self.assertEqual(said.getvalue(), "refused\n")
        self.assertFalse(trace.exists())                 # no periodic was sent
        self.assertFalse(hold.held(lock))                # and the hold was given back (13.18 L7)


class ScaleStops(Tmp):
    """R43: the scale step's stop rules."""

    def run_scale(self, response=None, torque=None, torque_factor=1.0):
        b = self.bench(torque_factor=torque_factor)
        if response is not None:
            self.stick.response = response
        if torque is not None:
            real = bench.FakeBenchBase.torque_xy
            patch = mock.patch.object(bench.FakeBenchBase, "torque_xy",
                                      lambda fb: torque(fb, real(fb)))
            patch.start()
            self.addCleanup(patch.stop)
        return b.run(bench.STEPS)

    def sent(self):
        return [c for c in self.calls() if c.method in EFFECTS and c.outcome == "ok"]

    def assert_none_after_stop_all(self):
        calls = self.calls()
        first = next(i for i, c in enumerate(calls) if c.method == "stop_all")
        self.assertEqual([c for c in calls[first:] if c.method in EFFECTS], [])

    def test_a_stick_past_10_percent_stops_at_once(self):
        code = self.run_scale(response=lambda p: 0.005 if p <= 5 else 0.12)
        self.assertEqual(code, bench.EXIT_FAIL)
        r = self.result()
        self.assertEqual(list(r["steps"]), ["scale"])
        self.assertIn("10 % of travel", r["steps"]["scale"]["failed_rule"])
        # the first push over 5 % (6 % at the cap of 20, 5.44 % at 40) is the last thing sent
        self.assertEqual(max(abs(c.args[SIZE[c.method]]) for c in self.sent()), bench.at(0.3))
        self.assert_none_after_stop_all()

    def test_8_a_square_that_would_pass_the_line_stops_the_next_value(self):
        # plan 4.8 X4: the "next value" rule reads the last square's largest excursion; a square of
        # 11 % moves the stick 4.4 % here, and 4.4 x 1.5 x 1.7 passes 10 % (at the cap of 25, where
        # the 40 Hz square plays on every value)
        at_25(self)
        b = self.bench()
        self.stick.follow = lambda p: 5.0 if p == bench.SQUARE_PERIOD_MS else (1.0 if p >= 50 else 0.0)
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        rule = self.result()["steps"]["scale"]["failed_rule"]
        self.assertTrue(rule.startswith("next value: the last square's largest excursion 4.4"), rule)
        self.assertIn("times 1.50 times 1.7 would pass 10 %, y at 0.66 of the cap", rule)
        self.assertTrue(rule.endswith("(raw 5407) not sent"), rule)
        mags = raw_magnitudes(self.calls())
        self.assertNotIn(5407, mags)
        self.assertEqual(max(mags), 3604)

    def test_a_torque_reading_past_the_line_stops_at_once(self):
        def strong(fb, reading):
            big = any(e.magnitude >= 7.5 for e in fb.live().values())
            return (reading[0], bench.scale_stop_torque() + 0.1) if big else reading
        self.assertEqual(self.run_scale(torque=strong), bench.EXIT_FAIL)
        self.assertIn("torque reading", self.result()["steps"]["scale"]["failed_rule"])
        # the first value of 7.5 % or more (8.8 % at the cap of 20, 8 % at 40): its fast square stops it
        self.assertEqual(max(abs(c.args[SIZE[c.method]]) for c in self.sent()), bench.at(0.44))
        self.assert_none_after_stop_all()

    def test_a_stick_that_is_never_still_fails_before_any_push(self):
        b = self.bench()
        real = self.stick.poll
        self.stick.poll = lambda: (lambda s: (s[0], s[1], s[2] + (0.003 if int(s[0] * 100) % 2
                                                                 else 0.0)))(real())
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        self.assertIn("not still", self.result()["steps"]["scale"]["failed_rule"])
        self.assertEqual(self.sent(), [])

    def test_H5_6_the_torque_reading_proves_the_period(self):
        # brief M2 "What 4.9 adds" AE test 6: the reading's period_map, a read costing 19 ms
        asked = bench.PERIOD_ASKED_MS
        for mapping, words in (({100: 10, 140: 14}, "period:"),
                               ({100: 1000, 140: 1400}, "period: none measured on y, 100 asked "
                                                        "(fit 0.2"),      # a poor fit (T836 S4)
                               ({140: 100}, "period: ")):
            b = self.bench(read_s=0.019, period_map=lambda p, m=mapping: m.get(p, p))
            self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL, words)
            rule = self.result()["steps"]["scale"]["failed_rule"]
            self.assertTrue(rule.startswith(words), rule)
            if mapping == {140: 100}:
                self.assertTrue(rule.endswith(" ms on y, 140 asked"), rule)
                self.assertTrue(90 <= float(rule.split()[1]) <= 110, rule)
        b = self.bench(read_s=0.019)
        self.assertEqual(b.run(("scale",)), bench.EXIT_OK, self.said)
        s = self.result()["steps"]["scale"]
        for axis in bench.SCALE_AXES:
            plays = s["period"][axis]["plays"]
            self.assertEqual([p["asked_ms"] for p in plays], list(asked))
            for p in plays:
                self.assertTrue(0.9 * p["asked_ms"] <= p["period_ms"] <= 1.1 * p["asked_ms"], p)

    def test_P12_more_torque_per_raw_unit_than_the_scale_fails(self):
        # ruling T836 S1: R44 is judged on the fast squares' line, E_fast; since ruling T846 a base
        # too strong on every value is named by the unit values first (R44-U)
        self.assertEqual(self.run_scale(torque_factor=1.4), bench.EXIT_FAIL)
        s = self.result()["steps"]["scale"]
        self.assertRegex(s["failed_rule"], r"^scale: unit: E 23\d{3} on y over the three lowest "
                                           r"values, under 26000: more torque per raw unit than "
                                           r"the scale says$")
        self.assertTrue(23000 <= s["E_fast"]["y"] < 24000, s["E_fast"])
        self.assertEqual(self.run_scale(torque_factor=0.6), bench.EXIT_OK)
        s = self.result()["steps"]["scale"]
        self.assertEqual(s["found"], "weaker")
        self.assertTrue(all(54000 < v < 55200 for v in s["E_fast"].values()), s["E_fast"])
        self.assertTrue(all(54000 < v < 55200 for v in s["E"].values()), s["E"])

    def test_a_push_on_the_wrong_axis_fails_the_axis_check(self):
        b = self.bench()
        real = self.stick.poll

        def swapped():
            t, x, y = real()
            return t, y, x                       # every push lands on the other axis
        self.stick.poll = swapped
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        self.assertTrue(self.result()["steps"]["scale"]["failed_rule"].startswith("axis"))


def measured(p):
    """The AB6 at set A as the 4:29 PM run showed it (plan 4.8 reading 2): a push of p % of full
    torque settles at (p - 3.25) / 3.76 % of travel, nothing under 3.25 %."""
    return max(0.0, (p - 3.25) / 3.76) / 100.0


class ReturnRule(Tmp):
    """R47 (plan 4.8 X1 to X3): the return waits for the stick, up to RETURN_WAIT_S, and is
    recorded. Tests 1 to 4 and 10 of brief M2 "What 4.8 adds" Y, and one for the tail."""

    def setUp(self):
        super().setUp()
        at_25(self)             # written for the stick and the numbers of the runs at the cap of 25

    def scale(self, **stick):
        b = self.bench()
        for name, value in stick.items():
            setattr(self.stick, name, value)
        code = b.run(("scale",))
        return code, self.result()["steps"]["scale"]

    def test_1_home_after_1_2_s(self):
        code, s = self.scale(home_s=1.2)
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        ret = next(r for r in s["values"] if r["axis"] == "y" and r["share"] == 0.66)["return"]
        self.assertTrue(ret["back"])
        self.assertTrue(1100 <= ret["ms"] <= 1500, ret["ms"])
        self.assertGreater(ret["out_ms"], 500)
        self.assertIn(1000, [p[0] for p in ret["curve"]])
        self.assertGreater(ret["samples"], 1000)      # 1.2 s and the tail, about one a ms
        self.assertLess(ret["min"], 0.001)
        self.assertGreater(ret["max"], 0.03)
        curve = dict(ret["curve"])                    # 3.3 % out at 0, falling in a straight line
        self.assertAlmostEqual(curve[0], 0.033, delta=0.001)
        self.assertAlmostEqual(curve[500], 0.033 * (1 - 0.5 / 1.2), delta=0.001)
        self.assertEqual(max(curve), 1500)
        self.assertTrue(all(r["return"]["back"] for r in s["values"] if r["push"] is not None))
        self.assertTrue(all(r["fast"]["return"]["back"] for r in s["values"]))
        self.assertNotIn("torque_at_fail", ret)

    def test_2_a_stick_that_parks_out_fails_the_step_and_says_where(self):
        code, s = self.scale(park=lambda left: 0.015 if left >= 0.03 else 0.0)
        self.assertEqual(code, bench.EXIT_FAIL)
        rule = s["failed_rule"]
        self.assertTrue(rule.startswith("the stick did not come back within 1 % of travel in 3 s, "
                                        "y at 0.66 of the cap, 16.5 % (raw 5407): it rests at y "),
                        rule)
        self.assertRegex(rule, r"it rests at y \+1\.(49|50|51) %, x [+-]0\.0\d %$")
        ret = s["values"][-1]["return"]
        self.assertFalse(ret["back"])
        self.assertIsNone(ret["ms"])
        self.assertAlmostEqual(ret["rest"]["y"], 0.015, delta=0.001)    # one HID step
        self.assertEqual(set(ret["torque_at_fail"]), {"y", "x"})
        self.assertTrue(all(abs(v) < 0.002 for v in ret["torque_at_fail"].values()), ret)
        self.assertGreaterEqual(ret["out_ms"], 2900)                    # out all the three seconds
        calls = self.calls()
        last = max(i for i, c in enumerate(calls) if c.method == "constant")
        self.assertEqual(moza.raw("magnitude", calls[last].args[2]), 5407)
        self.assertEqual([c for c in calls[last + 1:] if c.method in EFFECTS], [])

    def test_2b_after_the_period_square_too(self):
        b = self.bench()
        real, seen = self.stick.poll, []

        def leaning():
            t, x, y = real()
            if not seen and any(c.method == "periodic" and c.args[4] == bench.PERIOD_ASKED_MS[0]
                                for c in self.bases[-1].calls[-2:]):
                seen.append(t)
            return (t, x, y + 0.02) if seen else (t, x, y)
        self.stick.poll = leaning
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        s = self.result()["steps"]["scale"]
        self.assertRegex(s["failed_rule"], r"^the stick did not come back within 1 % of travel in "
                                           r"3 s, y, the period square at 100 ms: it rests "
                                           r"at y \+(1\.99|2\.0\d) %, x [+-]0\.0\d %$")
        plays = s["period"]["y"]["plays"]
        self.assertEqual(len(plays), 1)                    # the 140 ms square was not played
        self.assertFalse(plays[0]["return"]["back"])
        self.assertIn("torque_at_fail", plays[0]["return"])
        self.assertNotIn(140, [c.args[4] for c in self.calls() if c.method == "periodic"])

    def test_3_a_swing_through_the_center_is_waited_out(self):
        code, s = self.scale(swing=(0.02, 0.8, 0.2))
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        for row in s["values"]:
            ret = row["return"]
            if ret is None:                     # the cap's row: no push above 16.5 % (4.11 C3)
                continue
            self.assertGreaterEqual(ret["ms"], 800, row["share"])
            self.assertLess(ret["min"], 0)
            self.assertGreater(ret["max"], 0)

    def test_4_home_at_once_goes_on_at_once(self):
        b = self.bench()
        self.stick.home_s = 0.2
        real, waits = b.wait_back, []

        def timed(limit_s=bench.RETURN_WAIT_S):
            t0 = b.clock()
            got = real(limit_s)
            waits.append(b.clock() - t0)
            return got
        b.wait_back = timed
        self.assertEqual(b.run(("scale",)), bench.EXIT_OK)
        s = self.result()["steps"]["scale"]
        rets = [r["return"] for r in s["values"] if r["push"] is not None] + \
            [r["fast"]["return"] for r in s["values"]] + \
            [p["return"] for a in ("y", "x") for p in s["period"][a]["plays"]]
        n = len(bench.SCALE_SHARES)             # every value's fast square, every push but the cap's
        self.assertEqual(len(rets), 2 * (n - 1) + 2 * n + 4)
        self.assertTrue(all(r["back"] and r["ms"] < 400 for r in rets), rets)
        self.assertLess(max(waits), 1.0)
        top = next(r for r in s["values"] if r["share"] == 0.66)["return"]
        self.assertEqual([p[0] for p in top["curve"]][-1], 500)        # sampled about 0.55 s
        self.assertTrue(any("back in" in said for said in self.said))

    def test_10_wait_still_waits_3_s(self):
        b = self.bench()
        b.rest()
        self.stick.bump = ("y", 0.02)
        t0 = b.clock()
        with self.assertRaises(bench.NotStill) as caught:
            b.wait_still()
        self.assertTrue(3.0 <= b.clock() - t0 < 3.05, b.clock() - t0)
        self.assertEqual(str(caught.exception), "the stick was not still within 3.0 s")

    def test_the_rest_place_is_read_at_the_tails_end(self):
        # a stick that is "back" (within 1 %, still by the 0.2 % rule) but still creeping home:
        # its rest place is where it is RETURN_TAIL_S later, not where it was at "back"
        b = self.bench()
        b.open()
        b.rest()
        self.stick.response = lambda p: 0.009
        self.stick.home_s = 1.0
        b.push(5.0, "y", 300, torque=False)
        ret = b._return("y", b.clock())
        self.assertTrue(ret["back"])
        self.assertLess(ret["ms"], 200)
        self.assertEqual(ret["out_ms"], 0)
        want = 0.009 * (1 - (ret["ms"] / 1000.0 + bench.RETURN_TAIL_S - bench.END_SPAN_S / 2))
        self.assertAlmostEqual(ret["rest"]["y"], want, delta=0.0005)
        self.assertAlmostEqual(ret["rest"]["x"], 0.0, delta=0.0003)


class PushesUnderTheStop(Tmp):
    """R48 (plan 4.8 X4 to X6): no push past the travel stop, the slow square's share, and the
    checks on rows without a push. Tests 5 to 7 and 9 of brief M2 "What 4.8 adds" Y (8 is in
    ScaleStops). Written for the measured stick at the cap of 25, and run there (brief CAP75 A3):
    the push at the cap (25 %) is above the push limit (16.5 %) since plan 4.11 C3."""

    def setUp(self):
        super().setUp()
        at_25(self)

    def scale(self, response, **stick):
        b = self.bench()
        self.stick.response = response
        for name, value in stick.items():
            setattr(self.stick, name, value)
        real, self.far = self.stick.poll, 0.0

        def watched():
            s = real()
            self.far = max(self.far, abs(s[1] - 0.5), abs(s[2] - 0.5))
            return s
        self.stick.poll = watched
        code = b.run(("scale",))
        return code, self.result()["steps"]["scale"]

    def test_5_the_measured_stick_at_the_25_cap(self):
        self.assertEqual(limits.HARD_CAP_PCT, 25.0)
        code, s = self.scale(measured, overshoot=0.4, home_s=0.3)
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        self.assertEqual(s["found"], "32767")
        for axis in ("y", "x"):
            rows = [r for r in s["values"] if r["axis"] == axis]
            self.assertEqual([r["share"] for r in rows if r["push"] is not None],
                             list(bench.SCALE_SHARES[:-1]), axis)
            top = rows[-1]
            self.assertEqual((top["share"], top["push"], top["back"], top["return"]),
                             (1.0, None, None, None))
            self.assertEqual(top["push_skipped"],
                             "above the scale step's push limit, 16.5 % of torque")
            self.assertTrue(all("push_skipped" not in r for r in rows[:-1]))
            # AE test 5: it does not move under 3.25 % of torque, so the period plays at 0.09
            per = s["period"][axis]
            self.assertEqual((per["share"], per["pct"], per["raw"]), (0.09, 2.25, 737))
            self.assertEqual(bench.period_share(rows), 0.09)
            self.assertTrue(all(p["return"]["back"] for p in per["plays"]))
        squares = [(c.args[2], c.args[3]) for c in self.calls()
                   if c.method == "periodic" and c.args[4] == bench.SQUARE_PERIOD_MS]
        self.assertIn(("y", 25.0), squares)
        self.assertIn(("x", 25.0), squares)
        self.assertNotIn(25.0, [c.args[2] for c in self.calls() if c.method == "constant"])
        self.assertLess(self.far, bench.SCALE_STOP_TRAVEL)
        self.assertEqual(s["push_positive_moves"], {"y": "+", "x": "+"})
        self.assertTrue(any("no push" in said for said in self.said))

    def test_6_a_stiffer_stick_gets_every_push(self):
        code, s = self.scale(lambda p: measured(p) / 3, overshoot=0.4, home_s=0.3)
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        self.assertTrue(all(r["push"] is not None and r["return"]["back"]
                            for r in s["values"] if r["share"] != 1.0))
        self.assertEqual([r["push"] for r in s["values"] if r["share"] == 1.0], [None, None])
        self.assertEqual(len(s["values"]), 2 * len(bench.SCALE_SHARES))
        # its largest excursions: under half an HID step up to 0.136 of the cap, 0.2 % at 0.2
        self.assertEqual({a: s["period"][a]["share"] for a in ("y", "x")}, {"y": 0.136, "x": 0.136})

    def test_X4_still_skips_a_push_under_the_push_limit(self):
        # a stick moved 0.6 % of travel per % of torque: the push of 7.5 % leaves it 4.5 % out (5.2 %
        # at its overshoot) and 5.2 x 1.47 x 1.7 passes 10 %, so X4 skips from 0.44 of the cap; the
        # cap's row says the limit
        code, s = self.scale(lambda p: p * 0.006)
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        rows = [r for r in s["values"] if r["axis"] == "y"]
        self.assertEqual([r["share"] for r in rows if r["push"] is not None],
                         [0.04, 0.06, 0.09, 0.136, 0.2, 0.3])
        self.assertRegex(rows[6]["push_skipped"], r"^the last push's largest excursion 5\.\d+ % "
                                                  r"times 1\.47 times 1\.7 would pass 10 %$")
        self.assertTrue(rows[7]["push_skipped"].startswith("the last push's largest excursion"))
        self.assertEqual(rows[8]["push_skipped"], "above the scale step's push limit, 16.5 % of torque")

    def test_7_5_a_stick_every_push_moves_the_period_at_the_lowest_share(self):
        # AE test 5, second half: the default stick moves 0.2 % of travel per % of torque
        code, s = self.scale(lambda p: p * 0.002)
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        for axis in ("y", "x"):
            self.assertEqual((s["period"][axis]["share"], s["period"][axis]["pct"]), (0.04, 1.0))
        code, s = self.scale(lambda p: p * 0.00001)       # no push moves it 0.5 %
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        self.assertIsNone(s["first_moving_pct"]["y"])

    def test_the_axis_check_reads_the_highest_row_with_a_push(self):
        # the pushes stop at 0.66 (the measured stick); every push on y moves x as far: the axis
        # check reads the 0.66 push, not the cap's row, which has none
        b = self.bench()
        self.stick.response, self.stick.overshoot, self.stick.home_s = measured, 0.4, 0.3
        real = self.stick.poll

        def crossed():
            t, x, y = real()
            return t, x + (y - 0.5), y
        self.stick.poll = crossed
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        rule = self.result()["steps"]["scale"]["failed_rule"]
        self.assertTrue(rule.startswith("axis: at 0.66 of the cap the push on y moved the other "
                                        "axis"), rule)


def made_up(period_ms, every_ms, first_ms, span_ms=500.0):
    """A made-up torque reading (brief M2 "What 4.9 adds" AE test 1): a square of size 1 whose every
    half falls in a straight line to 0.4 of its start, read every `every_ms` from `first_ms` after
    its start, for `span_ms`: [(t seconds, value)]."""
    half, out, k = period_ms / 2.0, [], 0
    while first_ms + k * every_ms < span_ms:
        t = first_ms + k * every_ms
        n = int(t // half)
        out.append((t / 1000.0, (1 if n % 2 == 0 else -1) * (1 - 0.6 * (t - n * half) / half)))
        k += 1
    return out


class TorquePeriod(unittest.TestCase):
    """R49 (plan 4.9 Y1, AB): the period from the torque reading's sign flips. AE tests 1 to 3."""

    def test_1_a_made_up_reading_read_every_17_2_and_19_ms(self):
        for every in (17.2, 19.0):
            for first in (0, 5, 11):
                p, flips = bench._torque_period(made_up(100, every, first), 0.2)
                self.assertTrue(95 <= p <= 105 and flips in (8, 9), (every, first, p, flips))
                p, flips = bench._torque_period(made_up(140, every, first), 0.2)
                self.assertTrue(133 <= p <= 147 and 5 <= flips <= 7, (every, first, p, flips))

    def test_2_a_square_ten_times_faster_never_gives_both_ten_times_slower_none(self):
        for i in range(170, 201):
            for first in (0, 5, 11):
                p1 = bench._torque_period(made_up(10, i / 10.0, first), 0.2)[0]
                p2 = bench._torque_period(made_up(14, i / 10.0, first), 0.2)[0]
                both = p1 is not None and 90 <= p1 <= 110 and p2 is not None and 126 <= p2 <= 154
                self.assertFalse(both, (i / 10.0, first, p1, p2))
        for period in (1000, 1400):
            for first in (0, 5, 11):
                self.assertEqual(bench._torque_period(made_up(period, 19.0, first), 0.2), (None, 0))

    def test_3_the_dead_band_the_flip_time_and_the_five_flips(self):
        inside = [(k * 0.019, 0.15 * (-1) ** k) for k in range(30)]
        self.assertEqual(bench._torque_period(inside, 0.2), (None, 0))
        dip = [(0.0, 1.0), (0.02, 0.5), (0.04, -0.1), (0.06, 0.1), (0.08, -0.15), (0.1, 1.0)]
        self.assertEqual(bench._torque_flips(dip, 0.2), [])           # back on the same side
        self.assertEqual(bench._torque_flips([(0.0, 1.0), (0.02, -1.0)], 0.2), [0.01])
        self.assertEqual(bench._torque_flips([(0.0, 1.0), (0.02, 0.0), (0.04, -1.0)], 0.2), [0.03])
        self.assertEqual(bench._torque_flips([(0.0, 0.0), (0.02, -1.0), (0.04, 0.0)], 0.2), [])
        # five flips at known places: 0.010, 0.101, 0.201, 0.301, 0.401 s (the span / 4 x 2)
        pts = [(0.0, 1), (0.02, -1), (0.1, -1), (0.102, 1), (0.2, 1), (0.202, -1), (0.3, -1),
               (0.302, 1), (0.4, 1), (0.402, -1)]
        self.assertEqual(bench._torque_period(pts, 0.2), (195.5, 5))
        self.assertEqual(bench._torque_period(pts[:-2], 0.2), (None, 4))   # four flips: none
        self.assertEqual(bench._torque_period(made_up(200, 1.0, 0), 0.2), (None, 4))


def carried_record(period_map=lambda p: 10 * p if p in bench.PERIOD_ASKED_MS else p):
    """A fake `scale` result that failed on the period alone (its reading played ten times slower
    than asked): the result file's contents, made afresh in a folder of its own."""
    tmp = Path(tempfile.mkdtemp(prefix="scffb-bench-"))
    try:
        clock = bench.SimClock()
        stick = bench.SimStick(clock)

        def make():
            b = bench.FakeBenchBase(clock)
            b.period_map = period_map
            stick.fake = b
            return b
        out = tmp / "bench-old.json"
        bench.Bench(make, stick, clock, clock.sleep, out, fake=True, say=lambda s: None,
                    realtime=False).run(("scale",))
        return json.loads(out.read_text(encoding="utf-8"))
    finally:
        shutil.rmtree(str(tmp), True)


class PeriodProof(Tmp):
    """R49 in the scale step (plan 4.9 Y1, Y2, Y6). AE tests 4, 7 and 12, and break (l)."""

    def test_4_a_read_of_19_ms_two_plays_an_axis_with_their_traces(self):
        # the x rest level as at 5:07 PM (break l: the rest must come off before the sign)
        b = self.bench(read_s=0.019, rest_level={"x": -0.0041, "y": 0.0045})
        self.assertEqual(b.run(("scale",)), bench.EXIT_OK, self.said)
        s = self.result()["steps"]["scale"]
        share = bench.period_share([v for v in s["values"] if v["axis"] == "y"])
        self.assertEqual(share, 0.04)                       # every push moves the default stick
        size = bench.at(share) / 100.0 * moza.FULL_TORQUE
        calls = self.calls()
        for axis in bench.SCALE_AXES:
            per = s["period"][axis]
            self.assertEqual((per["share"], per["pct"]), (share, bench.at(share)))
            self.assertAlmostEqual(per["dead"], 0.2 * size, places=5)
            plays = per["plays"]
            self.assertEqual([p["asked_ms"] for p in plays], [100, 140])
            self.assertEqual(s["period_ms"][axis], plays[0]["period_ms"])
            for p in plays:
                self.assertTrue(0.9 * p["asked_ms"] <= p["period_ms"] <= 1.1 * p["asked_ms"], p)
                self.assertGreaterEqual(len(p["trace"]), 20)
                self.assertEqual(p["reads"], len(p["trace"]))
                self.assertTrue(p["stick"] and all(len(row) == 2 for row in p["stick"]))
                self.assertTrue(p["return"]["back"])
                self.assertEqual(bench._torque_period([(ms / 1000.0, v) for ms, v in p["trace"]],
                                                      per["dead"]), (p["flips_ms"], p["flips"]))
                self.assertEqual(bench._fit_period(p["trace"]), (p["period_ms"], p["fit_r2"]))
                self.assertGreaterEqual(p["fit_r2"], bench.FIT_MIN_R2)      # ruling T836 S4
                far = [v for _, v in p["trace"] if abs(v) > per["dead"]]
                self.assertTrue(far and all(abs(abs(v) - size) < 0.002 for v in far), (axis, far))
            cap_i = next(i for i, c in enumerate(calls) if c.method == "periodic"   # the cap's
                         and c.args[2] == axis and c.args[4] == bench.FAST_PERIOD_MS    # square
                         and c.args[3] == limits.HARD_CAP_PCT)
            mine = [(i, c.args[2:]) for i, c in enumerate(calls) if c.method == "periodic"
                    and c.args[2] == axis and c.args[4] in bench.PERIOD_ASKED_MS]
            self.assertEqual([m[1] for m in mine], [(axis, bench.at(share), 100, 500),
                                                    (axis, bench.at(share), 140, 500)])
            self.assertTrue(all(i > cap_i for i, _ in mine))
        self.assertNotIn("slow", s)

    def test_7_a_period_square_that_swings_the_stick_12_percent_stops(self):
        b = self.bench()
        swing = 0.12 / (0.0008 * bench.at(0.04))      # the period square at 0.04 of the cap: 12 %
        self.stick.follow = lambda p: swing if p in bench.PERIOD_ASKED_MS else (1.0 if p >= 50 else 0.0)
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        rule = self.result()["steps"]["scale"]["failed_rule"]
        self.assertEqual(rule, "stop: the stick passed 10 % of travel from its rest, y, the period "
                               "square at 100 ms")
        calls = self.calls()
        first = next(i for i, c in enumerate(calls) if c.method == "stop_all")
        self.assertEqual(calls[first - 1].method, "periodic")
        self.assertEqual(calls[first - 1].args[4], 100)
        self.assertEqual([c for c in calls[first:] if c.method in EFFECTS], [])

    def test_12_a_push_on_y_that_lands_on_x_is_skipped_at_the_cap_all_the_same(self):
        at_25(self)                  # the measured stick at the cap of 25: the cap is above 16.5 %
        b = self.bench()
        self.stick.response, self.stick.overshoot, self.stick.home_s = measured, 0.4, 0.3
        real = self.stick.poll
        self.stick.poll = lambda: (lambda s: (s[0], s[2], s[1]))(real())     # axes crossed
        b.run(("scale",))
        s = self.result()["steps"]["scale"]
        for axis in bench.SCALE_AXES:
            rows = [r for r in s["values"] if r["axis"] == axis]
            self.assertEqual((rows[-1]["share"], rows[-1]["push"]), (1.0, None), axis)
            self.assertEqual(rows[-1]["push_skipped"],
                             "above the scale step's push limit, 16.5 % of torque")
        self.assertNotIn(25.0, [c.args[2] for c in self.calls() if c.method == "constant"])


class PeriodStep(Tmp):
    """R50 (plan 4.9 Y3, AC): `bench --step period` carries a clean ladder or refuses. AE tests 8
    to 10 (11 is in Runs)."""

    def write_record(self, folder, step):
        (self.tmp / folder).mkdir(parents=True, exist_ok=True)
        (self.tmp / folder / "bench-old.json").write_text(
            json.dumps({"fake": True, "steps": {"scale": step}}), encoding="utf-8")

    def test_8_10_period_carries_the_ladder_and_opens_the_gate(self):
        slow = lambda p: 10 * p if p in bench.PERIOD_ASKED_MS else p        # noqa: E731
        b = self.bench(period_map=slow, out="bench-old.json")
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        old = self.result()["steps"]["scale"]
        self.assertTrue(old["failed_rule"].startswith("period: none measured on y, 100 asked"),
                        old["failed_rule"])
        self.assertIsNone(bench.ladder_word(old))
        b = self.bench(out="bench-new.json")
        self.assertEqual(b.run(("period",)), bench.EXIT_OK, self.said)
        r = self.result()
        self.assertEqual(list(r["steps"]), ["scale"])
        s = r["steps"]["scale"]
        self.assertEqual((s["passed"], s["failed_rule"], s["ladder_from"]),
                         (True, None, "bench-old.json"))
        for key in ("values", "E", "found", "rest", "info", "cap_pct", "full_scale", "raw_ceiling",
                    "share_at_cap", "push_positive_moves"):
            self.assertEqual(s[key], old[key], key)
        self.assertNotIn("slow", s)
        self.assertNotIn("failed", s)
        self.assertEqual(set(s["period_rest"]), set(old["rest"]))
        self.assertTrue(all(90 <= s["period_ms"][a] <= 110 for a in ("y", "x")), s["period_ms"])
        sent = [c for c in self.calls() if c.method in EFFECTS]
        self.assertEqual([(c.method, c.args[2], c.args[4]) for c in sent],
                         [("periodic", "y", 100), ("periodic", "y", 140),
                          ("periodic", "x", 100), ("periodic", "x", 140)])
        self.assertTrue(any("ladder from bench-old.json" in said for said in self.said))
        b = self.bench(out="bench-smoke.json")                     # AE test 10
        self.assertEqual(b.run(("smoke",)), bench.EXIT_OK, self.said)
        self.assertEqual(self.result()["gate"], "bench-new.json")

    def test_10_after_a_failed_period_run_the_gate_stays_shut(self):
        self.write_record("f", carried_record()["steps"]["scale"])
        b = self.bench(period_map=lambda p: 10 * p, out="f/bench-period.json")
        self.assertEqual(b.run(("period",)), bench.EXIT_FAIL)
        self.assertTrue(self.result()["steps"]["scale"]["failed_rule"].startswith("period: none"))
        b = self.bench(out="f/bench-smoke.json")
        self.assertEqual(b.run(("smoke",)), bench.EXIT_GATE)
        self.assertIn("the newest scale step did not pass (bench-period.json)",
                      self.result()["stopped"])

    def test_9_period_refuses_a_ladder_that_is_not_clean_sending_nothing(self):
        base_rec = carried_record()
        self.assertTrue(base_rec["steps"]["scale"]["failed_rule"].startswith("period:"))

        def changed(change):
            step = json.loads(json.dumps(base_rec["steps"]["scale"]))
            change(step)
            return step

        def x_rows_short(s):
            s["values"] = [v for v in s["values"] if not (v["axis"] == "x" and v["share"] == 1.0)]

        def not_back(s):
            s["values"][3]["back"] = False

        def x_on_the_other_axis(s):
            for v in s["values"]:
                if v["axis"] == "x" and v["push"] is not None:
                    v["push"]["other"] = 3 * abs(v["push"]["end"]) + 0.01
        cases = (
            (None, "no scale step on record (run --step scale first)"),
            (changed(lambda s: s.update(failed_rule="the stick did not come back within 1 % of "
                                                    "travel in 3 s, y at 0.66 of the cap")),
             "the newest scale step failed on its ladder (bench-old.json)"),
            (changed(lambda s: s.update(failed_rule="stop: the stick passed 10 % of travel")),
             "the newest scale step failed on its ladder (bench-old.json)"),
            (changed(x_rows_short), "the newest scale step's ladder does not check: the cap was "
                                    "not reached on x (bench-old.json)"),
            (changed(lambda s: s.update(raw_ceiling=2500)),
             "the newest scale step was made at another ceiling (bench-old.json)"),
            (changed(lambda s: s["info"].update(spring=50)),
             "the base's settings differ from the newest scale step's (bench-old.json)"),
            (changed(not_back), "a push of the newest scale step did not come back (bench-old.json)"),
            (changed(x_on_the_other_axis), "the newest scale step's ladder does not check: axis: at "
                                           "0.66 of the cap the push on x moved the other axis"))
        # (0.66 of the cap, 13.2 %: the highest push at the cap of 20, 12 % at 40, plan 4.11 C3)
        for i, (step, words) in enumerate(cases):
            folder = "c%d" % i
            if step is not None:
                self.write_record(folder, step)
            b = self.bench(out=folder + "/bench-p.json")
            with mock.patch.object(bench.Bench, "start_ffb") as started:
                self.assertEqual(b.run(("period",)), bench.EXIT_GATE, words)
            self.assertEqual(started.call_count, 0, words)
            self.assertEqual([c for c in self.calls() if c.method in EFFECTS + ("stop_all",)], [],
                             words)
            self.assertIn("refused: " + words, self.result()["stopped"])
            self.assertEqual(self.result()["steps"], {})


class Stops(Tmp):
    def test_an_excursion_stops_everything_and_writes(self):
        b = self.bench()
        real = self.stick.poll

        def bumped():
            t, x, y = real()
            return (t, x, y + 0.31) if b.result["steps"].get("rest") else (t, x, y)
        self.stick.poll = bumped
        self.assertEqual(b.run(("scale", "rest", "push")), bench.EXIT_FAIL)
        self.assertIn("30 % of travel", self.result()["stopped"])
        made = [c.method for c in self.bases[-1].calls]
        self.assertIn("stop_all", made)
        self.assertEqual(made[-1], "close")
        self.assertIn("rest", self.result()["steps"])

    def test_hid_silence_stops(self):
        b = self.bench()
        real = self.stick.poll
        self.stick.poll = lambda: real() if b.center is None else None
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        self.assertIn("no HID report for 200 ms", self.result()["stopped"])

    def test_smoke_fails_when_info_changes_and_nothing_else_runs(self):
        b = self.bench(info_change={"spring": 50})
        self.assertEqual(b.run(bench.STEPS), bench.EXIT_FAIL)
        r = self.result()
        self.assertEqual(list(r["steps"]), ["scale", "smoke"])
        self.assertIn("a parameter of info() changed", r["steps"]["smoke"]["failed"])

    def smoke(self, response, factors=None, overshoots=None):
        b = self.bench()
        b.scale = {"values": ladder("y")}                      # its home share at 20: 0.44, 8.8 % (0.2, 8 % at 40)
        self.stick.response = lambda p: response
        self.stick.push_factors, self.stick.overshoots = factors, overshoots
        return b.step_smoke()

    def test_H1_smoke_compares_where_each_push_settles(self):
        r = self.smoke(0.009, overshoots=[0.333, 0.055, 0.333])
        self.assertEqual(r["failed"], [])
        self.assertEqual(r["push_pct"], [0.9, 0.9, 0.9])
        peaks = r["peak_pct"]                     # about 1.2, 0.95, 1.2: apart by over 10 %
        self.assertGreater(abs(peaks[1] - peaks[0]), 0.1 * peaks[0], peaks)
        r = self.smoke(0.009, factors=[1.0, 0.5 / 0.9, 1.0])
        self.assertEqual(r["failed"], ["the three pushes differ by more than 10 % of the first and "
                                       "0.2 % of travel"])
        pushes = [c for c in self.calls() if c.method == "constant"]
        home = bench.home_share([v for v in PASSED["values"] if v["axis"] == "y"])
        self.assertEqual(home, 0.44)                # its highest at or under 11 % at the cap of 20 (0.2 at 40)
        self.assertEqual([c.args[2] for c in pushes], [bench.at(home)] * 3)

    def test_H2_smoke_has_a_floor_and_a_percent(self):
        for settled, ok in (((0.9, 0.8, 1.0), True), ((4.0, 3.7, 4.0), True),
                            ((4.0, 3.4, 4.0), False), ((0.9, 0.6, 0.9), False)):
            first = settled[0] / 100.0
            r = self.smoke(first, factors=[v / settled[0] for v in settled])
            self.assertEqual(r["failed"] == [], ok, (settled, r["push_pct"], r["failed"]))


class Runs(Tmp):
    def test_every_command_is_inside_the_limits_and_the_axis_sum(self):
        b = self.bench()
        steps = tuple(s for s in bench.STEPS if s not in bench.NO_SDK_STEPS)
        self.assertEqual(b.run(steps), bench.EXIT_OK, self.said)
        calls = self.calls()
        self.assertTrue(any(c.method == "constant" for c in calls))
        self.assertEqual([c for c in calls if c.outcome != "ok"], [])
        live = {}
        for c in calls:
            if c.method in ("stop_all", "close"):
                live = {}
            if c.method not in EFFECTS:
                continue
            size = pct_of(c)
            self.assertLessEqual(size, limits.HARD_CAP_PCT, c)
            self.assertLessEqual(c.args[-1], limits.MAX_LIFE_MS, c)
            axis = c.args[2] if c.method == "periodic" else c.args[1]
            live = {s: v for s, v in live.items() if v[2] > c.t}
            live[c.args[0]] = (axis, size, c.t + c.args[-1] / 1000.0)
            self.assertLessEqual(sum(v[1] for v in live.values() if v[0] == axis),
                                 limits.HARD_CAP_PCT, c)                     # U6
        r = self.result()
        self.assertTrue(r["steps"]["after"]["equals_smoke"])
        self.assertTrue(limits.MAX_LIFE_MS - bench.LIFE_EARLY_MS <= r["steps"]["life"]["end_ms"]
                        <= limits.MAX_LIFE_MS + bench.LIFE_LATE_MS)
        s = r["steps"]["scale"]
        self.assertEqual(s["found"], "32767")
        self.assertTrue(all(abs(v - 32767) <= 50 for v in s["E"].values()), s["E"])
        self.assertEqual((s["cap_pct"], s["full_scale"], s["raw_ceiling"]),
                         (limits.HARD_CAP_PCT, 32767, moza.RAW_CEILING))
        self.assertEqual({k: round(v, 2) for k, v in s["share_at_cap"].items()},
                         {a: round(limits.HARD_CAP_PCT / 100.0, 2) for a in ("y", "x")})
        self.assertTrue(all(90 <= s["period_ms"][a] <= 110 for a in ("y", "x")), s["period_ms"])
        self.assertEqual(len(s["values"]), 2 * len(bench.SCALE_SHARES))
        top = moza.raw("magnitude", limits.HARD_CAP_PCT)            # 6,553: the ceiling 6,553 (13,107 at 40)
        self.assertEqual(max(raw_magnitudes(calls)), top)
        self.assertTrue(0 <= moza.RAW_CEILING - top <= 10)
        for row in s["values"]:
            for sq in (row["fast"], row["square"]):
                if sq is not None:
                    self.assertGreater(sq["max_dev"], sq["torque"] * 0.99)
            self.assertTrue(row["push"] is None or row["return"]["back"], row["share"])
        self.assertNotIn("slow", s)
        for axis in bench.SCALE_AXES:                                   # plan 4.9 Y1, 4.8 X2
            self.assertEqual(s["period"][axis]["share"], 0.04)          # every push moves it
            self.assertTrue(all(p["return"]["back"] for p in s["period"][axis]["plays"]))
        runs = [row.get("run") for row in r["steps"]["spring"]["rows"]]      # plan 13.7
        self.assertEqual(runs.count("baseline"), 2 * len(bench.SPRING_BASELINES))
        self.assertEqual(runs.count("spring"),
                         2 * len(bench.SPRING_SATURATIONS) * len(bench.SPRING_PUSHES))
        self.assertEqual(r["steps"]["spring"]["found"], "10000")
        self.assertEqual(r["info"], base.DEFAULT_INFO)

    def test_P14_the_whole_bench_follows_the_cap(self):
        # R46 (plan 4.11): a cap of 30 (raw 9830). Since T833 (ruling T831 BL3) the bench's per-axis
        # sum counts each raw spring as its saturation's true share of torque, raw x 100 / 32767:
        # `spring`'s largest raw, 2,500, counts 7.63, so its largest sum is 11 + 7.63 = 18.63 and it
        # runs under 30, whatever limits.SPRING_CAP_PCT says (patched to 25 below, the spring cap of
        # the runs at 75). Until T833 a raw spring counted SPRING_CAP_PCT, and under that patch
        # `spring` stopped on the bench's own sum ("would sum to 32.5, over 30.0"); the sum's stop on
        # a raw spring is test_bench_grip's test_R123 and test_BL3_the_sum_stops_... now.
        # The spring cap 4.0: the effects step's spring is then 1.8 % (x master 45 %), under its cap.
        with mock.patch.object(limits, "HARD_CAP_PCT", 30.0), \
                mock.patch.object(limits, "SPRING_CAP_PCT", 4.0), \
                mock.patch.object(moza, "RAW_CEILING", 9830):
            b = self.bench()
            steps = tuple(s for s in bench.STEPS if s not in bench.REAL_TIME_STEPS + ("spring",))
            self.assertEqual(b.run(steps), bench.EXIT_OK, self.said)
            mags = raw_magnitudes(self.calls())
            sats = [moza.raw("saturation", c.args[3]) for c in self.calls()
                    if c.method in ("spring", "damper")]
        self.assertEqual((mags[0], max(mags)), (393, 9830))
        self.assertTrue(all(m <= 9830 for m in mags))
        self.assertLessEqual(max(sats), moza.SATURATION_CEILING)
        self.assertEqual(self.result()["steps"]["scale"]["raw_ceiling"], 9830)
        # plan 4.10 AO test 16, 4.11 C8: periodic plays up to the hands-off 7.5 %, whatever the cap
        rows = self.result()["steps"]["periodic"]["rows"]
        self.assertEqual(max(r["magnitude"] for r in rows), bench.HANDS_OFF_PCT)
        with mock.patch.object(limits, "HARD_CAP_PCT", 30.0), \
                mock.patch.object(limits, "SPRING_CAP_PCT", 25.0), \
                mock.patch.object(moza, "RAW_CEILING", 9830):
            self.assertEqual(self.bench(out="bench-s.json").run(("spring",)), bench.EXIT_OK,
                             self.said)
        self.assertIsNone(self.result().get("stopped"))
        self.assertEqual(sorted({c.args[3] for c in self.calls() if c.method == "spring_raw"
                                 and c.outcome == "ok"}), [250, 500, 1000, 2500])

    def test_H6_every_torque_step_reads_against_its_own_rest(self):
        rest = {"x": 0.05, "y": -0.04}
        self.record("bench-g.json", PASSED)                  # its torque_mean says 0
        b = self.bench(rest_level=rest)
        self.assertEqual(b.run(("push",)), bench.EXIT_OK, self.said)
        rows = self.result()["steps"]["push"]["rows"]
        for row in rows:
            want = abs(row["magnitude"]) / 100.0 * moza.FULL_TORQUE
            self.assertAlmostEqual(row["torque"], want, delta=0.002)
        b = self.bench(rest_level=rest)
        steps = tuple(s for s in bench.STEPS if s not in bench.NO_SDK_STEPS)
        self.assertEqual(b.run(steps), bench.EXIT_OK, self.said)
        r = self.result()["steps"]
        for name in ("periodic", "bursts", "push", "spring", "damper", "life"):
            got = r[name]["torque_rest"]
            self.assertAlmostEqual(got["x"], 0.05, delta=0.001, msg=name)
            self.assertAlmostEqual(got["y"], -0.04, delta=0.001, msg=name)
        self.assertAlmostEqual(r["scale"]["rest"]["torque_mean"]["x"], 0.05, delta=0.001)

    def test_the_bench_refuses_its_own_send_over_the_axis_sum(self):
        b = self.bench()
        b.open()
        b.spring(bench.SLOT_SPRING, "y", 100, 10, 500)
        with self.assertRaises(bench.BenchStop):
            b.constant(bench.SLOT_A, "y", limits.HARD_CAP_PCT - 9, 300)      # 10 + 11 > 20
        b.constant(bench.SLOT_A, "x", 15, 300)                   # the other axis is its own
        self.assertEqual([c.method for c in self.bases[0].calls if c.method in EFFECTS],
                         ["spring", "constant"])

    def test_fake_command_exits_0_and_writes_every_step(self):
        out = self.tmp / "bench-cli.json"
        p = subprocess.run([sys.executable, str(bench.ENTRY), "bench", "--fake", "--out", str(out)],
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        r = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(list(r["steps"]), list(bench.STEPS))
        # AE test 11: fifteen steps (`response` since plan 13.9, `effects` since 13.7's last
        # paragraph, R63, `reader` since bench step J6, T762), none of them period, which runs
        # only by name
        self.assertEqual(len(r["steps"]), 15)
        self.assertNotIn("period", bench.STEPS)
        self.assertNotIn("period squares", p.stdout.split("scale: passed")[1])
        parser = argparse.ArgumentParser()
        bench.register(parser.add_subparsers())
        self.assertEqual(parser.parse_args(["bench", "--step", "period", "--fake"]).step, "period")
        self.assertIsNone(r["stopped"])
        sec = r["steps"]["second"]                        # plan 13.18 L8 (R79)
        self.assertEqual((sec["second_hold"], sec["sdk_second_open"], sec["failed"]),
                         ("locked", "opened", []))
        self.assertLess(sec["freed_ms"], 2000)
        self.assertLessEqual(r["steps"]["kill"]["end_after_kill_ms"], bench.KILL_LIMIT_MS)
        self.assertEqual(sorted(x.suffix for x in self.tmp.iterdir()), [".json"] * 4)
        self.assertIn("scale: passed, found 32767", p.stdout)
        self.assertEqual(p.stdout.count("scale: y raw"), len(bench.SCALE_SHARES))
        s = r["steps"]["scale"]
        self.assertEqual((s["found"], s["full_scale"], s["raw_ceiling"]),
                         ("32767", 32767, moza.RAW_CEILING))
        self.assertEqual(max(v["raw"] for v in s["values"]), moza.raw("magnitude", limits.HARD_CAP_PCT))
        self.assertEqual(s["reached"], {"y": limits.HARD_CAP_PCT, "x": limits.HARD_CAP_PCT})
        self.assertIn("bench: done", p.stdout)


def rows_507():
    """y's ladder rows made to the 5:07 PM numbers (plan 4.10 AO: share, `end`, the return curve's
    largest size from 100 ms on, the square's peak to peak)."""
    out = []
    for share, end, late, pp in ((0.2, -0.006, 0.0, 0.0), (0.3, -0.0092, 0.0, 0.0),
                                 (0.44, -0.02, 0.004, 0.001), (0.66, -0.0384, 0.025, 0.006),
                                 (1.0, None, None, 0.025)):
        row = {"axis": "y", "share": share, "square": {"pp": pp}, "push": None, "back": None,
               "return": None}
        if end is not None:
            row.update(push={"end": end, "peak": 1.5 * abs(end)}, back=True)
            row["return"] = {"back": True, "curve": [[0, end], [50, end / 3], [100, late],
                                                     [150, late / 2], [200, 0.0]]}
        out.append(row)
    return out


class LaterShares(unittest.TestCase):
    """Plan 4.10 Z1, Z2, Z9 (R52): the home share, the still share, push_size. AO tests 1, 2, 16.
    The rows are the 5:07 PM run's, at the cap of 25, and are read there (brief CAP75 A3)."""

    def setUp(self):
        at_25(self)

    def test_1_home_share(self):
        rows = rows_507()
        self.assertEqual(bench.home_share(rows), 0.3)
        rows[1]["back"] = False
        self.assertEqual(bench.home_share(rows), 0.2)
        rows = rows_507()
        rows[0]["push"]["end"] = -0.004
        rows[1]["return"]["curve"][2] = [100, 0.004]
        self.assertIsNone(bench.home_share(rows))
        rows = rows_507()
        rows[1]["return"]["curve"][2] = [100, -0.002]          # exactly 0.2 %: home
        self.assertEqual(bench.home_share(rows), 0.3)
        rows[1]["return"]["curve"][2] = [100, -0.0021]
        self.assertEqual(bench.home_share(rows), 0.2)
        rows[1]["return"]["curve"] = [[0, -0.0092], [75, 0.0]]  # no point from 100 ms on
        self.assertEqual(bench.home_share(rows), 0.2)
        home = ladder("y", end=0.03)                            # home at once up to the cap
        self.assertEqual(bench.home_share(home), 0.44)
        self.assertEqual(bench.at(0.44), bench.HANDS_OFF_PUSH_PCT)

    def test_2_still_share(self):
        self.assertEqual(bench.still_share(rows_507()), 0.3)
        self.assertEqual(bench.still_share(ladder("y")), 0.3)   # still everywhere: never above 7.5 %
        self.assertIsNone(bench.still_share(ladder("y", pp=0.0005)))

    def test_done_when_4_the_5_07_pm_file(self):
        path = bench.DATA / "bench-20261213-170749.json"
        if not path.exists():
            self.skipTest("the 5:07 PM result file is not on this machine (git-ignored)")
        s = json.loads(path.read_text(encoding="utf-8"))["steps"]["scale"]
        rows = {a: [v for v in s["values"] if v["axis"] == a] for a in ("y", "x")}
        self.assertEqual((bench.home_share(rows["y"]), bench.home_share(rows["x"]),
                          bench.still_share(rows["y"])), (0.3, 0.3, 0.3))

    def test_16_push_size(self):
        # plan 4.11 C8: a percent of torque, the same at any cap
        for cap in (25.0, 40.0, 75.0):
            with mock.patch.object(limits, "HARD_CAP_PCT", cap):
                self.assertEqual(bench.push_size(11.0), 11.0)
                self.assertEqual(bench.push_size(5.0), 5.0)
                with self.assertRaises(bench.BenchStop) as caught:
                    bench.push_size(11.1)
                self.assertIn("above the bench's hands-off limit (11.0 %)", str(caught.exception))
        self.assertFalse(hasattr(bench, "push_pct"))


class LaterSteps(Tmp):
    """Plan 4.10 (R51 to R54): the later steps and `--from`. AO tests 3 to 15."""

    def scale_record(self):
        """A passed fake scale run in this folder, made with the default stick."""
        b = self.bench(out="bench-s.json")
        self.assertEqual(b.run(("scale",)), bench.EXIT_OK, self.said)
        self.said.clear()

    def sent(self):
        return [c for c in self.calls() if c.method in EFFECTS and c.outcome == "ok"]

    def assert_hands_off(self):
        """R52 and R62 (plan 13.7): no constant above 11 %, no periodic above 7.5 % of torque, no
        percent saturation above raw 2,500 (a damper's at most 10 %), nothing of the cap's size;
        and the raw paths read as raws (HANDS_OFF_RAW, review T817 F4): a raw spring at most
        coefficient 10,000 and saturation 2,500, a raw damper at most 10,000 and 1,000 (the damper
        step's 100 % and 10 % in the counted unit of 10000, whatever the saturation scale)."""
        for c in self.sent():
            if c.method in RAW_EFFECTS:
                coefficient, saturation = HANDS_OFF_RAW[c.method]
                self.assertLessEqual(c.args[2], coefficient, c)
                self.assertLessEqual(c.args[3], saturation, c)
                continue
            size = abs(c.args[SIZE[c.method]])
            self.assertNotAlmostEqual(size, bench.cap(), msg=c)
            if c.method == "spring":
                self.assertLessEqual(moza.raw("saturation", size), 2500, c)
                continue
            limit = {"constant": 11.0, "periodic": 7.5}.get(c.method, 10.0)
            self.assertLessEqual(size, limit + 1e-9, c)

    def test_3_from_smoke_runs_the_eleven_under_the_gate(self):
        self.scale_record()
        b = self.bench(out="bench-l.json")
        steps = bench.STEPS[bench.STEPS.index("smoke"):]
        self.assertEqual(b.run(steps), bench.EXIT_OK, self.said)
        # the spring and damper steps' raw sends are among what assert_hands_off reads (F4)
        self.assertEqual({c.method for c in self.sent()} & set(RAW_EFFECTS), set(RAW_EFFECTS))
        r = self.result()
        self.assertEqual(list(r["steps"]), list(bench.STEPS[1:]))
        self.assertEqual(r["gate"], "bench-s.json")
        self.assert_hands_off()
        self.assertTrue(any(c.method == "constant" and c.args[2] == bench.HANDS_OFF_PUSH_PCT
                            for c in self.sent()))
        self.assertIn(bench.HANDS_OFF_PCT, [c.args[3] for c in self.sent() if c.method == "periodic"])

    def test_4_from_refuses_and_does_not_go_with_step(self):
        b = self.bench()
        self.assertEqual(b.run(bench.STEPS[1:]), bench.EXIT_GATE)
        self.assertEqual([c for c in self.calls() if c.method in EFFECTS + ("stop_all",)], [])
        args = argparse.Namespace(child=None, fake=True, step="life", from_step="smoke",
                                  out=str(self.tmp / "b.json"), lock=None, trace=None, expect=None)
        with mock.patch("builtins.print") as said:
            self.assertEqual(bench.cmd_bench(args), bench.EXIT_USAGE)
        self.assertEqual(said.call_args[0][0], "bench: --step and --from do not go together")
        self.assertFalse((self.tmp / "b.json").exists())
        for argv, code in ((["--from", "smoke", "--step", "life"], 2), (["--from", "smoke"], 7)):
            p = subprocess.run([sys.executable, str(bench.ENTRY), "bench", "--fake", "--out",
                                str(self.tmp / "c.json")] + argv, capture_output=True, text=True,
                               timeout=120)
            self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        parser = argparse.ArgumentParser()
        bench.register(parser.add_subparsers())
        with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
            parser.parse_args(["bench", "--from", "scale"])

    def test_5_the_bare_bench_runs_scale_first_at_the_cap(self):
        b = self.bench()
        steps = tuple(s for s in bench.STEPS if s not in bench.NO_SDK_STEPS)
        self.assertEqual(b.run(steps), bench.EXIT_OK, self.said)
        self.assertEqual(list(self.result()["steps"])[0], "scale")
        self.assertEqual(max(raw_magnitudes(self.calls())), moza.raw("magnitude", bench.cap()))

    def test_6_smoke_pushes_at_the_home_share(self):
        at_25(self)                                 # the 5:07 PM rows, at the cap they were made at
        self.record("bench-g.json", dict(PASSED, values=rows_507(), raw_ceiling=moza.RAW_CEILING))
        b = self.bench()
        self.assertEqual(b.run(("smoke",)), bench.EXIT_OK, self.said)
        pushes = [c for c in self.sent() if c.method == "constant"]
        self.assertEqual([c.args[1:3] for c in pushes], [("y", bench.at(0.3))] * 3)
        r = self.result()["steps"]["smoke"]
        self.assertEqual((r["share"], len(r["returns"])), (0.3, 3))
        self.assertTrue(r["sine_return"]["back"])
        rows = rows_507()
        for row in rows:
            row["back"] = False if row["push"] is not None else None
        self.record("bench-h.json", dict(PASSED, values=rows, raw_ceiling=moza.RAW_CEILING))
        b = self.bench()
        self.assertEqual(b.run(("smoke",)), bench.EXIT_FAIL)
        self.assertEqual(self.result()["steps"]["smoke"]["failed"],
                         ["no push of the scale step moved y 0.5 % of travel and was home within "
                          "100 ms: an Architect cuts this step"])
        self.assertEqual(self.sent(), [])

    def later(self, **stick):
        self.scale_record()
        b = self.bench(out="bench-l.json")
        for name, value in stick.items():
            setattr(self.stick, name, value)
        return b.run(("smoke", "rest", "periodic", "bursts", "push", "spring", "damper"))

    def test_7_a_slow_stick_is_waited_for_and_a_parked_one_fails(self):
        self.assertEqual(self.later(swing=(0.005, 1.2, 0.2)), bench.EXIT_OK, self.said)
        s = self.result()["steps"]
        rets = s["smoke"]["returns"] + [r["return"] for r in s["push"]["rows"] if r["sent"]] + \
            [q["return"] for r in s["spring"]["rows"] for q in r["plays"]] + \
            [s["damper"][k]["return"] for k in ("without", "with")]
        self.assertEqual(len(rets), 3 + 12 + 3 * 2 * (4 + 4 * 2) + 2)       # plan 13.7's spring
        self.assertTrue(all(1100 <= r["ms"] <= 1500 for r in rets), [r["ms"] for r in rets])
        self.assertEqual(self.later(park=lambda left: 0.015 if left >= 0.005 else 0.0),
                         bench.EXIT_FAIL)
        sm = self.result()["steps"]["smoke"]
        self.assertTrue(sm["failed"][0].startswith("the stick did not come back within 1 % of "
                                                   "travel in 3 s, smoke, push 1"), sm["failed"])
        self.assertFalse(sm["returns"][0]["back"])
        self.assertEqual(list(self.result()["steps"]), ["smoke"])
        calls = self.calls()
        first = next(i for i, c in enumerate(calls) if c.method == "constant")
        self.assertEqual([c for c in calls[first + 1:] if c.method in EFFECTS], [])

    def test_8_a_stick_past_10_percent_stops_the_later_steps(self):
        self.scale_record()
        b = self.bench(out="bench-l.json")
        # smoke's first push, at the home share (0.44 of the cap, 8.8 % at 20; 8 % at 40), throws the stick
        self.stick.response = lambda p: 0.12 if p >= bench.at(0.44) - 1e-9 else p * 0.002
        self.assertEqual(b.run(bench.STEPS[1:]), bench.EXIT_FAIL)
        self.assertIn("the stick passed 10 % of travel", self.result()["stopped"])
        calls = self.calls()
        first = next(i for i, c in enumerate(calls) if c.method == "stop_all")
        self.assertEqual(calls[first - 1].method, "constant")
        self.assertEqual([c for c in calls[first:] if c.method in EFFECTS], [])

    def test_F4_a_stop_in_the_spring_step_sends_nothing_after_it(self):
        # Review T817 finding F4: the raw paths are in EFFECTS, so a check that nothing is sent
        # after a stop sees the spring and damper steps' own sends. A spring play that throws the
        # stick past 10 % of travel stops the bench there: no raw spring after the stop, and no
        # damper step (its raw damper).
        self.record("bench-g.json", PASSED)
        b = self.bench()
        self.stick._sprung = lambda push, settled, spring: 0.12
        self.assertEqual(b.run(("spring", "damper")), bench.EXIT_FAIL)
        self.assertIn("the stick passed 10 % of travel", self.result()["stopped"])
        calls = self.calls()
        first = next(i for i, c in enumerate(calls) if c.method == "spring_raw")
        stop = next(i for i, c in enumerate(calls) if c.method == "stop_all" and i > first)
        self.assertEqual([c.method for c in calls[first:stop]], ["spring_raw", "constant"])
        self.assertEqual([c for c in calls[stop:] if c.method in EFFECTS], [])

    def test_9_periodic_plays_every_continuous_effect_at_its_bench_size(self):
        # R62 (plan 13.7): each continuous effect of 13.4 with its own wave, axis and period, for
        # MAX_LIFE_MS, at min(10, 7.5) (10 since T1046, 30 before); the record carries both
        # sizes and the proofs
        self.record("bench-g.json", PASSED)
        b = self.bench()
        self.assertEqual(b.run(("periodic",)), bench.EXIT_OK, self.said)
        rows = self.result()["steps"]["periodic"]["rows"]
        table = bench.service_periodics()
        self.assertEqual([r["name"] for r in rows], list(table))
        self.assertEqual({r["name"]: (r["wave"], r["axis"], r["size"], r["period_ms"], r["duration_ms"])
                          for r in rows}, table)
        self.assertEqual({(r["size"], r["bench_size"], r["magnitude"]) for r in rows},
                         {(10.0, 7.5, 7.5)})
        self.assertTrue(all(r["period_check"] == "ok" and r["failed"] == [] for r in rows), rows)
        self.assertTrue(all(r["return"]["back"] and "curve" in r["return"] for r in rows))   # R53
        self.assertEqual(table["gunfire 2"][3], 60)
        from scffb import effects
        with mock.patch.object(effects, "BOOST_PERIOD_MS", 40):
            b = self.bench()
            self.assertEqual(b.run(("periodic",)), bench.EXIT_OK, self.said)
        rows = {r["name"]: r for r in self.result()["steps"]["periodic"]["rows"]}
        self.assertEqual(rows["boost"]["period_read_ms"], 40.0)          # effects.py's own
        # the reading at another period than asked fails the play; at 19 ms reads it is not judged
        b = self.bench(period_map=lambda ms: 1.25 * ms)
        self.assertEqual(b.run(("periodic",)), bench.EXIT_FAIL)
        self.assertIn("the thrust play's period is 35.0 ms, 28 asked",
                      self.result()["steps"]["periodic"]["failed"])
        b = self.bench(read_s=0.019)
        self.assertEqual(b.run(("periodic",)), bench.EXIT_OK, self.said)
        rows = {r["name"]: r for r in self.result()["steps"]["periodic"]["rows"]}
        self.assertTrue(rows["thrust"]["period_check"].startswith("not resolvable: a read every"))
        self.assertEqual(rows["boost critical"]["period_check"], "ok")   # 100 ms: four reads a period

    def test_10_bursts_every_one_shot_at_its_bench_size(self):
        # R62 (plan 13.7): each one-shot of 13.4 with its wave, axis, period and length, at 7.5
        self.record("bench-g.json", PASSED)
        # the 11 of 13.4, the 4 of 13.10.4 (R71) and the 18 cues of 13.16.4 (RW8); at a read every
        # 22 ms two cues of the fake do not show: the switch's 20 ms is shorter than the gap, and
        # every read of air edge's 45 ms sine falls near a zero (about two gaps a period). At the
        # real base's gap of 17.7 ms they do (test_R71's loop, RW8's in test_bench_effects).
        # Since plan 13.20 BR3 (R99) the switch, under SHORT_BURST_MS, is played three times
        # before it fails; air edge (90 ms) is played once.
        short = ["the air edge burst does not show in the torque reading",
                 "the switch burst does not show in the torque reading (3 plays)"]
        b = self.bench(read_s=0.022)
        self.assertEqual(b.run(("bursts",)), bench.EXIT_FAIL, self.said)
        self.assertEqual(self.result()["steps"]["bursts"]["failed"], short)
        rows = {r["name"]: r for r in self.result()["steps"]["bursts"]["rows"]}
        table = bench.service_bursts()
        self.assertEqual(len(table), 33)
        self.assertEqual({k: (r["wave"], r["axis"], r["size"], r["period_ms"], r["duration_ms"])
                          for k, r in rows.items()}, table)
        self.assertEqual({k: r["bench_size"] for k, r in rows.items()},
                         {k: min(v[2], bench.HANDS_OFF_PCT) for k, v in table.items()})
        self.assertTrue(all(r["return"]["back"] for r in rows.values()), rows)
        self.assertTrue(all(r["end_ms"] is not None for k, r in rows.items()
                            if k not in ("air edge", "switch")), rows)
        self.assertGreaterEqual(rows["countermeasure"]["reads"], 1)
        b = self.bench(attrs={"min_play_ms": 80})
        self.assertEqual(b.run(("bursts",)), bench.EXIT_FAIL)
        self.assertEqual(self.result()["steps"]["bursts"]["failed"],
                         ["the countermeasure burst does not show in the torque reading",
                          "the missile warning burst does not show in the torque reading",
                          "the engines off burst does not show in the torque reading",  # 70 ms
                          # under SHORT_BURST_MS: three plays each (plan 13.20 BR3, R99)
                          "the tool mode burst does not show in the torque reading (3 plays)",
                          "the proximity burst does not show in the torque reading (3 plays)",
                          "the proximity major burst's period was not read (0 flips)",   # 50 ms
                          "the proximity major burst does not show in the torque reading "
                          "(3 plays)",
                          "the boost ready burst's period was not read (0 flips)",      # 40 ms
                          "the boost ready burst does not show in the torque reading (3 plays)",
                          "the switch burst does not show in the torque reading (3 plays)"])
        b = self.bench(attrs={"gain": lambda e: 1.0 if e.duration_ms != 80 else 0.2})
        self.assertEqual(b.run(("bursts",)), bench.EXIT_FAIL)          # the hit reads too small
        self.assertEqual(self.result()["steps"]["bursts"]["failed"],
                         ["the hit burst does not show in the torque reading",
                          "the liftoff burst does not show in the torque reading"])     # 80 ms too
        from scffb import effects
        with mock.patch.object(effects, "HIT_MS", 160):   # effects.py's length is the one asked
            b = self.bench()
            self.assertEqual(b.run(("bursts",)), bench.EXIT_OK, self.said)
        rows = {r["name"]: r for r in self.result()["steps"]["bursts"]["rows"]}
        self.assertEqual((rows["hit"]["duration_ms"], rows["hit"]["end_ms"]), (160, 160))

    def test_11_push_rising_both_ways_under_the_peak_rule(self):
        self.record("bench-g.json", PASSED)
        b = self.bench()
        self.assertEqual(b.run(("push",)), bench.EXIT_OK, self.said)
        rows = self.result()["steps"]["push"]["rows"]
        self.assertEqual([(r["axis"], r["magnitude"]) for r in rows],
                         [(a, s * x) for a in ("y", "x") for s in (1, -1) for x in bench.PUSH_PCTS])
        self.assertTrue(all(r["sent"] and r["return"]["back"] for r in rows))
        # each size rests on the lowest ladder value at or above it: 6, 8.8 and 13.2 % at 20 (5.44, 8, 12 at 40)
        self.assertEqual([r["ladder_pct"] for r in rows[:3]], [bench.at(s) for s in (0.3, 0.44, 0.66)])
        values = ladder("y") + ladder("x")
        next(v for v in values if v["axis"] == "y" and v["share"] == 0.44)["push"]["peak"] = 0.06
        self.record("bench-h.json", dict(PASSED, values=values))
        b = self.bench()
        self.assertEqual(b.run(("push",)), bench.EXIT_OK, self.said)
        rows = self.result()["steps"]["push"]["rows"]
        # 7.5 % rests on 8.8 %, whose push peaked 6 %: 7.5 and the larger 11 are not sent on y
        self.assertEqual([(r["axis"], r["pct"]) for r in rows if not r["sent"]],
                         [("y", 7.5), ("y", 11.0), ("y", 7.5), ("y", 11.0)])
        self.assertEqual([abs(c.args[2]) for c in self.sent() if c.method == "constant"
                          and c.args[1] == "y"], [5.0, 5.0])
        with cap_25():                              # at the cap of 25: the old shares' rows
            values = ladder("y") + ladder("x")
            self.assertEqual([next(v["share"] for v in sorted(values, key=lambda v: v["pct"])
                                   if v["pct"] >= p - 1e-9) for p in bench.PUSH_PCTS],
                             [0.2, 0.3, 0.44])

    def test_12_spring_the_service_may_send(self):
        self.record("bench-g.json", PASSED)
        b = self.bench()
        self.assertEqual(b.run(("spring",)), bench.EXIT_OK, self.said)
        s = self.result()["steps"]["spring"]
        rows = s["rows"]
        self.assertEqual(len(rows), 2 * (4 + 4 * 2))
        self.assertTrue(all(len(r["plays"]) == 3 for r in rows))
        self.assertTrue(all(q["return"]["back"] for r in rows for q in r["plays"]))
        # Since stage G-B the step sends its saturations as fixed raws through the bench's raw path
        # (the lead's ruling, Dec 14): the same raws as before, 250 to 2,500, coefficient 10,000.
        springs = [c for c in self.calls() if c.method == "spring_raw" and c.outcome == "ok"]
        self.assertEqual(sorted({c.args[3] for c in springs}), [250, 500, 1000, 2500])
        self.assertEqual([x["raw"] for x in s["saturations"]], [250, 500, 1000, 2500])
        self.assertEqual([x["pct"] for x in s["saturations"]], [2.5, 5.0, 10.0, 25.0])
        self.assertEqual({c.args[2] for c in springs}, {10000})
        self.assertEqual([c for c in self.sent() if c.method == "spring"], [])
        self.assertEqual({r["push"] for r in rows if r["run"] == "spring"}, {7.5, 11.0})
        self.assertEqual(s["found"], "10000")
        # The fake's unit 10000 is not the present scale (32767 since stage G-B): a change.
        self.assertEqual(s["unit_changes"], moza.FULL_SCALE["saturation"] != 10000)
        b = self.bench()
        self.stick.spring_unit, self.stick.spring_gain = None, -2.0   # pushes away from the center
        self.assertEqual(b.run(("spring",)), bench.EXIT_FAIL)
        s = self.result()["steps"]["spring"]
        self.assertEqual(s["failed"], ["the spring pushed away from the center on y"])
        # the median's line, after all the row's plays, none over the single play's (T831 BL6)
        last = s["rows"][-1]
        base_d = next(r["d"] for r in s["rows"] if r["run"] == "baseline"
                      and r["push"] == last["push"] and r["axis"] == last["axis"])
        self.assertEqual(len(last["plays"]), bench.SPRING_REPEATS)
        self.assertFalse(any(bench._guard_away(q["end_pct"], base_d, bench.GUARD_PLAY_TIMES,
                                               bench.GUARD_PLAY_FLOOR) for q in last["plays"]))
        self.assertTrue(bench._guard_away(last["d"], base_d))

    def test_BL6_a_spring_that_pushes_away_hard_stops_at_its_first_play(self):
        """Ruling T831 BL6: one play over 1.25 x its baseline and 0.5 % of travel more fails
        `spring` at once: one raw spring at that saturation, then only the play's push and
        stop_all. Break: the per-play check taken out (the row then plays SPRING_REPEATS times)."""
        self.record("bench-g.json", PASSED)
        b = self.bench()
        self.stick.spring_unit, self.stick.spring_gain = None, -20.0
        self.assertEqual(b.run(("spring",)), bench.EXIT_FAIL)
        s = self.result()["steps"]["spring"]
        self.assertEqual(len(s["failed"]), 1)
        self.assertTrue(s["failed"][0].startswith(
            "the spring pushed away from the center on y (one play:"), s["failed"])
        last = s["rows"][-1]
        self.assertEqual((last["run"], last["d"], len(last["plays"])), ("spring", None, 1))
        sent = [c for c in self.calls() if c.method in EFFECTS + ("stop_all",) and c.outcome == "ok"]
        springs = [c for c in sent if c.method == "spring_raw" and c.args[3] == last["raw"]]
        self.assertEqual(len(springs), 1)
        after = sent[sent.index(springs[0]) + 1:]
        self.assertEqual([c.method for c in after], ["constant", "stop_all"])

    def test_BL5_a_stored_spring_failure_is_printed_in_place_of_found(self):
        """Ruling T831 BL5: `--judge` on a failed `spring` step says "spring: failed (...)" where an
        unfailed one says "spring: found ..."; the axis lines and the exit code as before. Break:
        the branch taken out of judge_spring."""
        self.record("bench-g.json", PASSED)
        self.assertEqual(self.bench().run(("spring",)), bench.EXIT_OK, self.said)
        step = self.result()["steps"]["spring"]
        path = self.tmp / "bench-j.json"

        def judged(failed):
            path.write_text(json.dumps({"steps": {"spring": dict(step, failed=failed)}}),
                            encoding="utf-8")
            lines = []
            return bench.judge(str(path), say=lines.append), lines
        code, unfailed = judged([])
        self.assertEqual((code, unfailed[-1]), (bench.EXIT_OK, 'spring: found 10000, why ""'))
        code, lines = judged(["the spring pushed away from the center on y", "two"])
        self.assertEqual(code, bench.EXIT_OK)
        self.assertEqual(lines, unfailed[:-1] + [
            "spring: failed (the spring pushed away from the center on y; two)"])
        for failed in (None, "text", {}):
            self.assertEqual(judged(failed)[1], unfailed)

    def test_G_B_the_spring_steps_raws_do_not_follow_the_saturation_scale(self):
        """The lead's ruling on stage G-B (R52, R62): the hands-off `spring` step sends the same
        raws whether FULL_SCALE["saturation"] is the convention's 10000 or the measured 32767. At
        the cap of 40: in the counted unit of 10000 its raw 2,500 counts 25, more than the shipped 20
        (7.63 at the measured unit, where the step runs at 20: FullSet's test from smoke)."""
        at_40(self)
        got = {}
        for scale in (10000, 32767):
            with mock.patch.dict(moza.FULL_SCALE, {"saturation": scale}):
                self.record("bench-g.json", dict(PASSED, raw_ceiling=moza.RAW_CEILING))
                b = self.bench()
                mark = len(self.calls())
                self.assertEqual(b.run(("spring",)), bench.EXIT_OK, self.said)
                calls = self.calls()[mark:]
                got[scale] = sorted((c.args[2], c.args[3]) for c in calls
                                    if c.method == "spring_raw" and c.outcome == "ok")
                self.assertEqual([c for c in calls if c.method == "spring"], [], scale)
                self.assertEqual([x["raw"] for x in self.result()["steps"]["spring"]["saturations"]],
                                 [250, 500, 1000, 2500], scale)
        self.assertTrue(got[10000])
        self.assertEqual(got[10000], got[32767])
        self.assertEqual({r for _c, r in got[32767]}, {250, 500, 1000, 2500})
        self.assertEqual({c for c, _r in got[32767]}, {10000})

    def test_13_life_once_and_re_sent(self):
        self.record("bench-g.json", PASSED)
        b = self.bench(read_s=0.019)
        self.assertEqual(b.run(("life",)), bench.EXIT_OK, self.said)
        r = self.result()["steps"]["life"]
        still = bench.still_share([v for v in PASSED["values"] if v["axis"] == "y"])
        self.assertEqual(still, 0.3)                # the highest at or under 7.5 % at the cap of 20: 6 % (0.136 at 40)
        self.assertEqual((r["share"], r["pct"]), (still, bench.at(still)))
        last = r["resent"]["sends_ms"][-1]
        self.assertEqual(len(r["resent"]["sends_ms"]), bench.LIFE_RESENDS + 1)
        self.assertTrue(last + 440 <= r["resent"]["end_ms"] <= last + 550, r["resent"])
        self.assertTrue(r["once"]["return"]["back"] and r["resent"]["return"]["back"])
        sizes = {c.args[3] for c in self.sent() if c.method == "periodic"}
        self.assertEqual(sizes, {bench.at(still)})
        for resend, words in (("gap", "the re-sent effect cut out for "),
                              ("ignored", "the re-sent effect ended at ")):
            b = self.bench(read_s=0.019, attrs={"resend": resend})
            self.assertEqual(b.run(("life",)), bench.EXIT_FAIL, resend)
            failed = self.result()["steps"]["life"]["failed"]
            self.assertTrue(failed[0].startswith(words), failed)
        real = bench.FakeBenchBase.periodic

        def longer(fb, slot, wave, axis, magnitude, period_ms, duration_ms):
            real(fb, slot, wave, axis, magnitude, period_ms, duration_ms)
            e = fb._live[slot]
            fb._live[slot] = e._replace(end=e.end + 0.2)
        with mock.patch.object(bench.FakeBenchBase, "periodic", longer):
            b = self.bench(read_s=0.019)
            self.assertEqual(b.run(("life",)), bench.EXIT_FAIL)
        self.assertTrue(self.result()["steps"]["life"]["failed"][0].startswith(
            "the square did not end at 500 ms"))

    def test_14_kill_on_a_held_push_in_real_time(self):
        import time
        self.record("bench-g.json", PASSED)
        out = self.tmp / "bench-k.json"
        trace = out.with_suffix(".trace")
        # plan 13.17.4 V1: the child writes its effects' ends on REAL_CLOCK, so the stick reads it too
        stick = bench.SimStick(bench.REAL_CLOCK, trace=trace)
        b = bench.Bench(lambda: bench.FakeBenchBase(bench.REAL_CLOCK), stick, bench.REAL_CLOCK,
                        time.sleep, out, fake=True, say=self.said.append, realtime=True)
        b.gate("kill")
        b.rest()
        r = b.step_kill()
        self.assertEqual(r["failed"], [], r)
        self.assertGreaterEqual(abs(r["held_pct"]), 0.5)
        self.assertLessEqual(r["end_after_kill_ms"], bench.KILL_LIMIT_MS)
        self.assertEqual([p[0] for p in r["after"]], list(bench.KILL_CURVE_MS))
        lines = [ln.split() for ln in trace.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertGreaterEqual(len(lines), 4)
        home = bench.home_share([v for v in PASSED["values"] if v["axis"] == "y"])     # 0.136
        self.assertEqual({tuple(ln[1:]) for ln in lines}, {("constant", "y", str(bench.at(home)))})
        ends = [float(ln[0]) for ln in lines]
        gaps = [b2 - a2 for a2, b2 in zip(ends, ends[1:])]
        self.assertTrue(all(0.15 <= g <= 0.35 for g in gaps), gaps)

    def kill(self, after_s, child_amp=0.008):
        b = self.bench()
        b.scale = PASSED
        trace = self.tmp / ("k%d.trace" % len(list(self.tmp.glob("k*.trace"))))     # a fresh one
        self.stick.trace, self.stick.child_amp = trace, child_amp
        b.child = lambda what, wait_ready=True: StubChild(trace, b.clock, after_s)
        b.rest()
        return b.step_kill()

    def test_14_kill_outlived_and_not_held(self):
        r = self.kill(0.4)
        self.assertEqual(r["failed"], [])
        self.assertTrue(350 <= r["end_after_kill_ms"] <= 450, r)
        r = self.kill(1.5)
        self.assertEqual(r["failed"], ["the push outlived the killed process"])
        r = self.kill(0.4, child_amp=0.0)
        self.assertEqual(r["failed"], ["the child's push does not hold the stick out: the kill "
                                       "cannot be timed"])
        self.assertEqual([p[0] for p in r["before"]][:3], [0, 100, 200])

    def test_15_damper_two_returns(self):
        self.record("bench-g.json", PASSED)
        b = self.bench()
        self.assertEqual(b.run(("damper",)), bench.EXIT_OK, self.said)
        r = self.result()["steps"]["damper"]
        self.assertTrue(r["without"]["return"]["back"] and r["with"]["return"]["back"])
        self.assertEqual({c.args[2] for c in self.sent() if c.method == "constant"},
                         {bench.DAMPER_PUSH})
        # Since the lead's ruling A2 on stage G-B the damper goes raw, twice (100 ms before the push
        # and again after it), its 100 % and 10 % in the counted unit of 10000; none through raw().
        self.assertEqual([c.args for c in self.calls() if c.method == "damper_raw" and c.outcome == "ok"],
                         [(bench.SLOT_SPRING, "y", 10000, 1000, limits.MAX_LIFE_MS)] * 2)
        self.assertEqual([c for c in self.calls() if c.method == "damper"], [])
        self.assertEqual((bench.DAMPER_COEFFICIENT, bench.DAMPER_SATURATION), (100, 10.0))

    def test_A2_the_damper_steps_raws_do_not_follow_the_saturation_scale(self):
        """The lead's ruling A2 on stage G-B (R52, R62): the hands-off `damper` step sends the same
        raws whether FULL_SCALE["saturation"] is the convention's 10000 or the measured 32767."""
        got = {}
        for scale in (10000, 32767):
            with mock.patch.dict(moza.FULL_SCALE, {"saturation": scale}):
                self.record("bench-g.json", PASSED)
                b = self.bench()
                mark = len(self.calls())
                self.assertEqual(b.run(("damper",)), bench.EXIT_OK, self.said)
                calls = self.calls()[mark:]
                got[scale] = [c.args for c in calls if c.method == "damper_raw" and c.outcome == "ok"]
                self.assertEqual([c for c in calls if c.method == "damper"], [], scale)
        self.assertEqual(len(got[10000]), 2)
        self.assertEqual(got[10000], got[32767])
        self.assertEqual({a[2:4] for a in got[32767]}, {(10000, 1000)})
        self.assertEqual((bench.DAMPER_COEFFICIENT_RAW, bench.DAMPER_SATURATION_RAW), (10000, 1000))

    def test_A2_a_raw_damper_the_bench_refuses_stops_the_step_with_nothing_sent(self):
        for name, value in (("DAMPER_SATURATION_RAW", moza.BENCH_SATURATION_CEILING + 1),
                            ("DAMPER_SATURATION_RAW", 1000.0),
                            ("DAMPER_COEFFICIENT_RAW", moza.BENCH_COEFFICIENT_CEILING + 1)):
            with self.subTest(name=name, value=value), mock.patch.object(bench, name, value):
                self.record("bench-g.json", PASSED)
                b = self.bench()
                self.assertEqual(b.run(("damper",)), bench.EXIT_FAIL)
                self.assertIn("Refused", self.result()["stopped"])
                self.assertEqual([c for c in self.calls() if c.method in EFFECTS], [])

    def test_A2_the_raw_damper_counts_its_percent_in_the_unit_of_10000(self):
        """The bench's sender counts a raw damper as its raw saturation / 100 in the per-axis sum
        (raw 1,000 counts 10, as the damper step's 10 % did before G-B), and refuses before counting
        or sending what _check_spring_raw refuses."""
        b = self.bench()
        b.open()
        b.damper_raw(bench.SLOT_SPRING, "y", 10000, 1000, 500)
        with self.assertRaises(bench.BenchStop):
            b.constant(bench.SLOT_A, "y", limits.HARD_CAP_PCT - 9.5, 300)       # 10 + 40.5 > 50
        b.constant(bench.SLOT_A, "y", limits.HARD_CAP_PCT - 10, 300)            # 10 + 40 = 50
        for bad in ("1000", None, 1000.0, True, -1, moza.BENCH_SATURATION_CEILING + 1):
            with self.subTest(bad=bad), self.assertRaises(base.Refused):
                b.damper_raw(bench.SLOT_SPRING, "x", 10000, bad, 300)
        self.assertEqual([c.method for c in self.bases[0].calls
                          if c.method in EFFECTS and c.outcome == "ok"],
                         ["damper_raw", "constant"])


class FullSet(Tmp):
    """Plan 13.7 and 13.9 (R61 to R63, stage E3): the spring's unit, the later steps at fixed
    percents with every effect at its bench size, and `response`."""
    scale_record = LaterSteps.scale_record
    sent = LaterSteps.sent

    def spring_found(self, **stick):
        self.record("bench-g.json", dict(PASSED, raw_ceiling=moza.RAW_CEILING))
        b = self.bench()
        for name, value in stick.items():
            setattr(self.stick, name, value)
        self.assertEqual(b.run(("spring",)), bench.EXIT_OK, self.said)
        return self.result()["steps"]["spring"]

    def test_R61_found_follows_the_fake_springs_unit(self):
        for unit in (10000, 32767, 65535):
            s = self.spring_found(spring_unit=unit)
            self.assertEqual(s["found"], str(unit), s["levels"])
            self.assertGreaterEqual(len({lv["saturation"] for lv in s["levels"]}), 2)
            for lv in s["levels"]:            # unit = raw x 100 / level, the level read as T
                self.assertAlmostEqual(lv["unit"], unit, delta=0.02 * unit)
            # `unit_changes`: the found unit is not the present scale (32767 since stage G-B).
            self.assertEqual(s["unit_changes"], unit != moza.FULL_SCALE["saturation"])

    def test_R61_a_spring_that_never_levels_is_not_known(self):
        # The two fakes below are written in the counted unit of 10000 (the stiffness of
        # `spring_gain`, and a raw saturation / 100 as its percent): since stage G-B the step sends
        # its fixed raws (250 to 2,500) and the scale is 32767, so the counted unit is set here, at
        # the cap of 40 (the raw 2,500 counts 25 in that unit, over the shipped cap of 20).
        at_40(self)
        scale = mock.patch.dict(moza.FULL_SCALE, {"saturation": 10000})
        scale.start()
        self.addCleanup(scale.stop)
        s = self.spring_found(spring_unit=None)       # a stiffness that grows with the push
        self.assertEqual((s["found"], s["levels"]), ("not known", []))
        # two pushes whose T differ by 1 % of torque around the level of a unit of 10000: their
        # mean would say "10000", but neither saturation levels
        s = self.spring_found(_sprung=lambda push, settled, spring: settled / push * max(
            push - spring.magnitude / 100.0 * (1.2 if push > 8 else 0.8), 0.0))
        self.assertEqual((s["found"], s["levels"]), ("not known", []))
        rows = [r for r in s["rows"] if r["run"] == "spring" and r["saturation"] == 2.5
                and r["axis"] == "y"]
        self.assertEqual([r["T"] for r in rows], [2.0, 3.0])

    def test_R61_found_rules(self):
        lv = lambda s, unit: {"axis": "y", "saturation": s, "raw": 0, "level": 1.0, "unit": unit}
        self.assertEqual(bench._spring_found([lv(2.5, 9000), lv(5.0, 11900)]), "10000")
        self.assertEqual(bench._spring_found([lv(2.5, 9000)]), "not known")         # one only
        self.assertEqual(bench._spring_found([lv(2.5, 9000), dict(lv(2.5, 9100), axis="x")]),
                         "not known")                       # two axes, one saturation
        self.assertEqual(bench._spring_found([lv(2.5, 9000), lv(5.0, 30000)]), "not known")
        self.assertEqual(bench._spring_found([lv(2.5, 9000), lv(5.0, 20000)]), "not known")
        self.assertEqual(bench._spring_found([lv(2.5, 30000), lv(10.0, 39000)]), "32767")
        self.assertEqual(bench._spring_found([lv(2.5, 60000), lv(25.0, 79000)]), "65535")

    def test_R62_from_smoke_at_20_hands_off_every_effect_at_its_bench_size(self):
        self.assertEqual(limits.HARD_CAP_PCT, 20.0)                 # the shipped cap (T1046; 40 from T828)
        self.scale_record()
        b = self.bench(out="bench-l.json")
        self.assertEqual(b.run(bench.STEPS[bench.STEPS.index("smoke"):]), bench.EXIT_OK, self.said)
        sent = self.sent()
        self.assertLessEqual(max(abs(c.args[2]) for c in sent if c.method == "constant"), 11.0)
        self.assertLessEqual(max(c.args[3] for c in sent if c.method == "periodic"), 7.5)
        self.assertLessEqual(max(moza.raw("saturation", c.args[3]) for c in sent
                                 if c.method in ("spring", "damper")), 2500)
        for method, (coefficient, saturation) in HANDS_OFF_RAW.items():   # read as raws (F4)
            raws = [c for c in sent if c.method == method]
            self.assertTrue(raws, method)
            self.assertLessEqual(max(c.args[2] for c in raws), coefficient, method)
            self.assertLessEqual(max(c.args[3] for c in raws), saturation, method)
        r = self.result()["steps"]
        from scffb import effects
        for step, table in (("periodic", bench.service_periodics()), ("bursts", bench.service_bursts())):
            rows = r[step]["rows"]
            self.assertEqual([x["name"] for x in rows], list(table))
            self.assertTrue(all(x["size"] == 10.0 == effects.BOOST_PCT and x["bench_size"] == 7.5
                                for x in rows), rows)
            self.assertEqual(r[step]["failed"], [])
        self.assertEqual(r["spring"]["found"], "10000")

    def test_R62_a_share_is_a_percent_of_torque_whatever_the_cap(self):
        # the home share (push) and the still share (periodic) at or under 11 and 7.5 % of torque
        rows = ladder("y")
        self.assertAlmostEqual(bench.at(bench.home_share(rows)), 8.8)           # at the cap of 20 (share 0.44)
        with mock.patch.object(limits, "HARD_CAP_PCT", 40.0):                  # the run at 40 (T828)
            self.assertAlmostEqual(bench.at(bench.home_share(ladder("y"))), 8.0)
        with mock.patch.object(limits, "HARD_CAP_PCT", 50.0):                  # the run at 50 (T823)
            self.assertAlmostEqual(bench.at(bench.home_share(ladder("y"))), 10.0)
        self.assertLessEqual(bench.at(bench.still_share(rows)), bench.HANDS_OFF_PCT)
        with mock.patch.object(limits, "HARD_CAP_PCT", 75.0):                  # the runs at 75
            self.assertAlmostEqual(bench.at(bench.home_share(ladder("y"))), 10.2)
        with cap_25():
            self.assertAlmostEqual(bench.at(bench.home_share(ladder("y"))), 11.0)
        self.assertEqual(bench.bench_size(70.0), 7.5)
        self.assertEqual(bench.bench_size(5.0), 5.0)

    def test_R63_response_eleven_rows_an_axis_none_above_7_5(self):
        self.record("bench-g.json", PASSED)
        b = self.bench(read_s=0.019)
        self.assertEqual(b.run(("response",)), bench.EXIT_OK, self.said)
        s = self.result()["steps"]["response"]
        for axis in ("y", "x"):
            rows = [r for r in s["rows"] if r["axis"] == axis]
            self.assertEqual([r["period_ms"] for r in rows], list(bench.RESPONSE_PERIODS_MS))
            self.assertEqual(len(rows), 11)
            self.assertTrue(all(r["pp_pct"] is not None and r["torque"] for r in rows), rows)
            self.assertTrue(all(r["return"]["back"] for r in rows))
        sent = [c for c in self.sent() if c.method == "periodic"]
        self.assertEqual(len(sent), 22)
        self.assertEqual({(c.args[1], c.args[3], c.args[5]) for c in sent},
                         {("sine", 7.5, 500)})
        # the default stick follows only from 50 ms: it moves under the slow periods alone
        rows = [r for r in s["rows"] if r["axis"] == "y"]
        self.assertGreater(rows[-1]["pp_pct"], 10 * rows[0]["pp_pct"])
        self.assertEqual(bench.STEPS[bench.STEPS.index("kill") + 1], "response")


class Cap75(Tmp):
    """Plan 4.11 (R72, R44, R47, R48, R52): the gate at the 75 % ceiling, brief CAP75 A3 tests 1 to 7,
    on --fake with the shipped constants unless a test patches the cap. Since the ceiling went to
    50 % (task T823, Dec 14) the class keeps the brief's name; the figures of tests 1 to 4 and 6 are
    the 40 cap's (task T828, the same evening), patched in since the cap went to 20 (task T1046, Dec
    19), where no ladder value is over SLOW_SQUARE_PCT and `top` has nothing to judge."""

    def scale(self, out="bench-t.json", **attrs):
        b = self.bench(out=out, attrs=attrs)
        code = b.run(("scale",))
        return code, self.result()["steps"]["scale"]

    def ladder_calls(self, axis):
        """(magnitude, period) of every ladder square on `axis`, in order (not the period proof)."""
        return [(c.args[3], c.args[4]) for c in self.calls() if c.method == "periodic"
                and c.outcome == "ok" and c.args[2] == axis and c.args[4] not in bench.PERIOD_ASKED_MS]

    def test_1_the_ladder_at_20(self):
        """The shipped cap (T1046): every value plays both squares (20 is under SLOW_SQUARE_PCT, 25),
        a push up to 13.2 % (0.66; 20 is over SCALE_PUSH_PCT, 16.5), and `top` has no rows."""
        code, s = self.scale()
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        self.assertEqual((s["found"], s["cap_pct"], s["raw_ceiling"]), ("32767", 20.0, 6553))
        pct = [0.8, 1.2, 1.8, 2.72, 4.0, 6.0, 8.8, 13.2, 20.0]
        for axis in bench.SCALE_AXES:
            self.assertEqual([(round(p, 6), ms) for p, ms in self.ladder_calls(axis)],
                             [(p, ms) for p in pct for ms in (10, 25)], axis)
            self.assertEqual([round(c.args[2], 6) for c in self.calls() if c.method == "constant"
                              and c.args[1] == axis], pct[:-1])
            self.assertEqual(s["top"][axis]["rows"], [])
        self.assertEqual(s["reached"], {"y": 20.0, "x": 20.0})
        self.assertEqual(max(raw_magnitudes(self.calls())), 6553)
        self.assertIsNone(bench.ladder_word(s))
        self.assertIsNone(bench.gate_word(s, s["info"]))

    def test_1_the_ladder_at_40(self):
        at_40(self)
        code, s = self.scale()
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        self.assertEqual(s["found"], "32767")
        self.assertEqual((s["fast_period_ms"], s["slow_square_pct"], s["push_limit_pct"]),
                         (10, 25.0, 16.5))
        for axis in bench.SCALE_AXES:
            want = []                       # the 40 Hz square up to 25 % of torque: 0.44 at 40 (17.6)
            for share in bench.SCALE_SHARES:
                pct = bench.at(share)
                want += [(pct, 10), (pct, 25)] if share <= 0.44 else [(pct, 10)]
            self.assertEqual(self.ladder_calls(axis), want, axis)
            self.assertEqual([round(p, 6) for p, ms in want if ms == 25],
                             [1.6, 2.4, 3.6, 5.44, 8.0, 12.0, 17.6])
            self.assertEqual([round(p, 6) for p, ms in want if ms == 10],
                             [1.6, 2.4, 3.6, 5.44, 8.0, 12.0, 17.6, 26.4, 40.0])
            # the pushes up to 16.5 % of torque: 12 %, 0.3 at 40 (0.44 is 17.6)
            self.assertEqual([c.args[2] for c in self.calls() if c.method == "constant"
                              and c.args[1] == axis], [bench.at(x) for x in bench.SCALE_SHARES[:6]])
            top = s["top"][axis]
            self.assertEqual([r["share"] for r in top["rows"]], [0.66, 1.0])
            self.assertTrue(all(0.9 <= r["ratio"] <= 1.1 for r in top["rows"]), top)
            self.assertTrue(0.9 <= top["g"] <= 1.1, top)
            self.assertFalse(top["weaker"])
        sent = [c for c in self.calls() if c.method in EFFECTS and c.outcome == "ok"]
        self.assertEqual(max(abs(c.args[SIZE[c.method]]) for c in sent), 40.0)
        self.assertEqual([c for c in sent if c.method == "periodic" and c.args[4] == 25
                          and c.args[3] > 25.0], [])
        self.assertEqual([c for c in sent if c.method == "constant" and abs(c.args[2]) > 16.5], [])
        self.assertEqual(s["reached"], {"y": 40.0, "x": 40.0})
        self.assertTrue(all(r["fast"]["return"]["back"] and r["fast"]["period_ms"] == 10
                            and "curve" in r["fast"]["return"] for r in s["values"]))
        self.assertEqual([r["square"] is None for r in s["values"] if r["axis"] == "y"],
                         [s_ > 0.44 for s_ in bench.SCALE_SHARES])

    @staticmethod
    def top_gain(g):
        return lambda e: g if e.period_ms == bench.FAST_PERIOD_MS and e.magnitude > 25.0 else 1.0

    @staticmethod
    def row_gain(g, pct):
        """`g` on the fast square of the one ladder row at `pct` % of torque, 1.0 elsewhere."""
        return lambda e: g if e.period_ms == bench.FAST_PERIOD_MS and \
            abs(e.magnitude - pct) < 1e-6 else 1.0

    def test_2_more_torque_at_the_top_fails_and_less_is_weaker(self):
        # Ruling T836 S1: R44 judges the fast squares' line over every row, the top two included,
        # and its raw-squared weighting gives those two about 80 % of the line. So 1.5 on both top
        # rows puts the line at 32767 / 1.4, about 23,400, under the band: R44 stops the step
        # before `top` is judged (the lead's ruling (a), Dec 15). Ruling T846 D2: the unit values
        # read as the scale says, so it is R44-T, and its words carry their E.
        at_40(self)
        code, s = self.scale(gain=self.top_gain(1.5))
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertRegex(s["failed_rule"], r"^scale: the fast squares' E 23\d{3} on y, under 26000, "
                                           r"with the unit values at E 32735: more torque up the "
                                           r"ladder than its values say$")
        self.assertEqual(s["found"], "not known")
        # `top` is still reached by an excess the line does not carry: 1.5 on the 26.4 % row alone
        # (about 24 % of the line's weight) keeps the line near 29,200, inside the band, and the
        # row reads 1.5 times the line of the rows under 25 %, over TOP_OVER
        code, s = self.scale(gain=self.row_gain(1.5, bench.at(0.66)))
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertTrue(all(28500 <= v <= 30000 for v in s["E_fast"].values()), s["E_fast"])
        self.assertRegex(s["failed_rule"], r"^top: at 26\.4 % on y the fast square reads 1\.5 times "
                                           r"the line, over 1\.4: more torque per raw unit than "
                                           r"the scale says$")
        self.assertEqual(s["top"]["y"]["rows"][0]["ratio"], 1.5)
        # a weaker top is said, never failed (ruling T846 D7), where the line still reads: the
        # cap's value alone at 0.68 (27.2 % of torque, over the 26.4 % value before it)
        code, s = self.scale(gain=self.row_gain(0.68, bench.at(1.0)))
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        self.assertTrue(s["top"]["y"]["weaker"] and s["top"]["x"]["weaker"], s["top"])
        self.assertTrue(any(w.startswith("scale: y reads weaker than the line above 25 %")
                            for w in self.said), self.said)
        # until ruling T846, 0.6 on both top values passed here with `found` "not known": its top
        # four do not rise (15.8 and 24 % after 17.6), so the line cannot be read, which now fails
        # the step on R44-B (review T844 finding B; ruling T846 2.2 B.1)
        code, s = self.scale(gain=self.top_gain(0.6))
        self.assertEqual((code, s["failed_rule"], s["found"]),
                         (bench.EXIT_FAIL, "scale: not read on y: the fast squares' line (the square "
                          "torques do not rise with the value)", "not known"))

    def test_3_a_fast_square_that_cannot_carry_the_line(self):
        at_40(self)
        fast = bench.FAST_PERIOD_MS
        code, s = self.scale(gain=lambda e: 0.3 if e.period_ms == fast else 1.0)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertTrue(s["failed_rule"].startswith("top: the fast square reads"), s["failed_rule"])
        # 1.2, not 1.3, since ruling T836 S1: the fast squares' line is R44's, and 1.3 puts it at
        # 25,205, under the band (that failure is test_bench_fit.FastLine's)
        code, s = self.scale(gain=lambda e: 1.2 if e.period_ms == fast else 1.0)
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        self.assertTrue(all(abs(v - 32767) <= 50 for v in s["E"].values()), s["E"])   # 40 Hz only
        self.assertTrue(all(abs(v - 32767 / 1.2) <= 100 for v in s["E_fast"].values()), s["E_fast"])
        for axis in bench.SCALE_AXES:
            self.assertAlmostEqual(s["top"][axis]["g"], 1.2, delta=0.02)
            self.assertTrue(all(0.95 <= r["ratio"] <= 1.05 for r in s["top"][axis]["rows"]))

    def test_4_the_fast_squares_own_stop(self):
        # the stick moves 0.16 % of travel per % at any period: 4.22 % at 26.4, x 1.52 x 1.7 > 10 %
        # (at 50 it was 0.12 % per %, 3.96 % at 33; at 40 that would be 3.17 at 26.4, under the stop)
        at_40(self)
        b = self.bench()
        self.stick.follow = lambda ms: 2.0
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        s = self.result()["steps"]["scale"]
        self.assertRegex(s["failed_rule"], r"^next value: the last fast square's largest excursion "
                                           r"4\.2\d % times 1\.52 times 1\.7 would pass 10 %, y at "
                                           r"1\.0 of the cap, 40\.0 % \(raw 13107\) not sent$")
        sent = [c for c in self.calls() if c.method in EFFECTS and c.outcome == "ok"]
        self.assertEqual(max(abs(c.args[SIZE[c.method]]) for c in sent), bench.at(0.66))   # 26.4
        self.assertEqual(s["reached"], {"y": bench.at(0.66)})
        self.assertEqual([c for c in sent if (c.args[2] if c.method == "periodic" else c.args[1])
                          == "x"], [])
        # a stick thrown past 10 % while the cap's fast square plays: stopped at once
        b = self.bench()
        real = self.stick.poll

        def thrown():
            t, x, y = real()
            live = self.bases[-1].live(t).values() if self.bases and self.bases[-1].opened else ()
            big = any(e.kind == "periodic" and e.period_ms == bench.FAST_PERIOD_MS
                      and e.magnitude >= 40.0 - 1e-9 for e in live)
            return t, x, y + (0.12 if big else 0.0)
        self.stick.poll = thrown
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        s = self.result()["steps"]["scale"]
        self.assertTrue(s["failed_rule"].startswith("stop: the stick passed 10 %"), s["failed_rule"])
        self.assertEqual(s["reached"], {"y": bench.at(0.66)})
        calls = self.calls()
        first = next(i for i, c in enumerate(calls) if c.method == "stop_all")
        self.assertEqual((calls[first - 1].method, calls[first - 1].args[3:5]), ("periodic", (40.0, 10)))
        self.assertEqual([c for c in calls[first:] if c.method in EFFECTS], [])

    def test_4_a_stick_not_back_after_a_fast_square_fails_there(self):
        # R47 (plan 4.11): every fast square is followed by its return; a stick left 2 % out after
        # the fast square at 26.4 % (33 % at the cap of 50) fails the step there, with nothing more sent
        at_40(self)
        b = self.bench()
        real, out = self.stick.poll, []

        def parked():
            t, x, y = real()
            live = self.bases[-1].live(t).values() if self.bases and self.bases[-1].opened else ()
            if any(e.kind == "periodic" and e.period_ms == bench.FAST_PERIOD_MS
                   and e.magnitude >= 26.4 - 1e-9 for e in live):
                out.append(t)
            return t, x, y + (0.02 if out and t > out[0] + 0.45 else 0.0)
        self.stick.poll = parked
        self.assertEqual(b.run(("scale",)), bench.EXIT_FAIL)
        s = self.result()["steps"]["scale"]
        self.assertTrue(s["failed_rule"].endswith("y at 0.66 of the cap, 26.4 % (raw 8650), after "
                                                  "the fast square: it rests at y +2.00 %, x +0.00 %"),
                        s["failed_rule"])
        last = s["values"][-1]
        self.assertEqual((last["share"], last["square"], last["push"]), (0.66, None, None))
        self.assertFalse(last["fast"]["return"]["back"])
        self.assertIn("torque_at_fail", last["fast"]["return"])
        self.assertEqual(self.ladder_calls("y")[-1], (bench.at(0.66), bench.FAST_PERIOD_MS))   # 26.4

    def test_5_at_a_cap_of_25(self):
        at_25(self)
        code, s = self.scale(out="bench-s.json")
        self.assertEqual(code, bench.EXIT_OK, s.get("failed_rule"))
        self.assertTrue(all(r["fast"] is not None and r["square"] is not None for r in s["values"]))
        for axis in bench.SCALE_AXES:
            rows = [r for r in s["values"] if r["axis"] == axis]
            self.assertEqual([r["share"] for r in rows if r["push"] is not None],
                             list(bench.SCALE_SHARES[:-1]))
            self.assertEqual(s["top"][axis]["rows"], [])
        self.assertIsNone(bench.ladder_word(s))
        b = self.bench(out="bench-p.json")
        self.assertEqual(b.run(("period",)), bench.EXIT_OK, self.said)
        self.assertEqual(self.result()["steps"]["scale"]["ladder_from"], "bench-s.json")

    def test_6_scale_checks_on_made_up_rows(self):
        from scffb.moza import FULL_TORQUE
        at_40(self)
        noise = 0.0005

        def rows(axis):
            out = []
            for share in bench.SCALE_SHARES:
                pct = bench.at(share)
                q = {"torque": pct / 100.0 * FULL_TORQUE, "torque_other": 0.0, "reads": 20,
                     "mean": 0.0, "pp": 0.0, "peak": 0.0}
                out.append({"axis": axis, "share": share, "pct": pct,
                            "raw": moza.raw("magnitude", pct), "fast": dict(q),
                            "square": dict(q) if pct <= bench.SLOW_SQUARE_PCT else None,
                            "push": {"end": 0.01, "other": 0.0, "peak": 0.012}
                            if pct <= bench.SCALE_PUSH_PCT else None,
                            "back": True if pct <= bench.SCALE_PUSH_PCT else None})
            return out
        short = {"values": rows("y")[:-1] + rows("x"), "info": {}}
        self.assertEqual(bench._scale_checks(short, noise), "the cap was not reached on y")
        clean = {"values": rows("y") + rows("x"), "info": {}}
        self.assertIsNone(bench._scale_checks(clean, noise))
        self.assertEqual(clean["found"], "32767")
        self.assertEqual([r["ratio"] for r in clean["top"]["x"]["rows"]], [1.0, 1.0])
        step = {"passed": True, "full_scale": 32767, "raw_ceiling": moza.RAW_CEILING,
                "cap_pct": bench.cap(), "rest": {"torque_noise": noise}, "info": {},
                "values": rows("y") + rows("x")}
        self.assertIsNone(bench.ladder_word(step))

    def later_commands(self):
        """The commands of periodic, bursts, push and damper after a fake scale run (the spring's
        push and saturation sum to 36 % of torque, more than a cap of 25 lets through)."""
        b = self.bench(out="bench-s.json")
        self.assertEqual(b.run(("scale",)), bench.EXIT_OK, self.said)
        b = self.bench(out="bench-l.json")
        self.assertEqual(b.run(("periodic", "bursts", "push", "damper")), bench.EXIT_OK, self.said)
        return [(c.method, c.args) for c in self.calls()
                if c.method in EFFECTS and c.outcome == "ok"]

    def test_7_the_later_steps_do_not_move_with_the_cap(self):
        b = self.bench(out="bench-s.json")
        self.assertEqual(b.run(("scale",)), bench.EXIT_OK, self.said)
        b = self.bench(out="bench-l.json")
        self.assertEqual(b.run(bench.STEPS[1:]), bench.EXIT_OK, self.said)
        sent = [c for c in self.calls() if c.method in EFFECTS and c.outcome == "ok"]
        self.assertLessEqual(max(abs(c.args[2]) for c in sent if c.method == "constant"), 11.0)
        self.assertLessEqual(max(c.args[3] for c in sent if c.method == "periodic"), 7.5)
        dampers = [c for c in self.calls() if c.method == "damper_raw" and c.outcome == "ok"]
        self.assertEqual({c.args[2:4] for c in dampers}, {(10000, 1000)})    # A2: raw, 10 %
        self.assertEqual([c for c in sent if c.method == "damper"], [])
        self.assertLessEqual(max(moza.raw("saturation", c.args[3]) for c in sent
                                 if c.method == "spring"), 2500)             # R62
        r = self.result()["steps"]
        self.assertEqual(len(r["periodic"]["rows"]), len(bench.service_periodics()))
        bursts = bench.service_bursts()
        self.assertEqual([(x["magnitude"], x["period_ms"], x["duration_ms"]) for x in r["bursts"]["rows"]],
                         [(min(v[2], bench.HANDS_OFF_PCT), v[3], v[4]) for v in bursts.values()])
        self.assertEqual(sorted({abs(x["magnitude"]) for x in r["push"]["rows"] if x["sent"]}),
                         [5.0, 7.5, 11.0])
        self.assertEqual(sorted({x["magnitude"] for x in r["push"]["rows"] if x["sent"]}),
                         [-11.0, -7.5, -5.0, 5.0, 7.5, 11.0])
        at50 = self.later_commands()
        with cap_25():
            at25 = self.later_commands()
        self.assertEqual(at50, at25)
        self.assertTrue(at50)


class Helpers(unittest.TestCase):
    def test_vibration_end(self):
        samples = [(i / 1000.0, 0.5, 0.5 + (0.004 if i < 300 and i % 2 else 0.0)) for i in range(800)]
        self.assertEqual(bench._vibration_end(samples, 0.5, 0.0), 299)
        self.assertIsNone(bench._vibration_end([(0, 0.5, 0.5)], 0.5, 0.0))

    def test_fake_bench_base_refuses_as_bench_base_does(self):
        fb = bench.FakeBenchBase(bench.SimClock())
        fb.open()
        cap = limits.HARD_CAP_PCT
        for bad in ((1, "y", cap + 0.01, 300), (1, "y", -(cap + 1), 300), (1, "y", 5, 501),
                    (max(limits.SLOTS) + 1, "y", 5, 300)):
            with self.assertRaises(base.Refused):
                fb.constant(*bad)
        with self.assertRaises(base.Refused):
            fb.damper(1, "y", 50, cap + 0.5, 300)
        for bad in ((1, "y", 10000, moza.BENCH_SATURATION_CEILING + 1, 300), (1, "y", 10000, 1000.0, 300),
                    (1, "y", moza.BENCH_COEFFICIENT_CEILING + 1, 1000, 300), (1, "y", 10000, 1000, limits.MAX_LIFE_MS + 1)):
            with self.assertRaises(base.Refused):              # BenchBase.damper_raw's (A2)
                fb.damper_raw(*bad)
        self.assertEqual([c for c in fb.calls if c.method == "damper_raw" and c.outcome == "ok"], [])

    def test_equivalent_push(self):
        curve = [(0, 0.0), (5, 1.0), (10, 2.0), (15, 3.0)]
        self.assertEqual(bench._equivalent_push(curve, 1.5), 7.5)
        self.assertEqual(bench._equivalent_push(curve, 4.0), 20.0)
        self.assertIsNone(bench._equivalent_push([(0, 0.0), (5, 0.1), (10, 0.2), (15, 0.3)], 0.1))

    def test_e_needs_four_rising_values(self):
        def torque(r):
            return r / 32767 * moza.FULL_TORQUE
        rows = [{"raw": r, "square": {"torque": torque(r), "reads": 20}}
                for r in (100, 150, 225, 340)]
        self.assertEqual(bench._scale_e(rows, 0.0001), (32767, None))
        self.assertIsNone(bench._scale_e(rows[:3], 0.0001)[0])
        rows[2]["square"]["torque"] = 0.0
        self.assertIsNone(bench._scale_e(rows, 0.0)[0])
        rows[2]["square"]["torque"], rows[1]["square"]["reads"] = torque(225), 7
        self.assertIsNone(bench._scale_e(rows, 0.0001)[0])

    def test_e_looks_at_the_top_four_for_the_rise(self):
        rows = [{"raw": r, "square": {"torque": r / 32767 * moza.FULL_TORQUE, "reads": 20}}
                for r in (328, 492, 737, 1114, 1638, 2458)]
        rows[0]["square"]["torque"], rows[1]["square"]["torque"] = \
            rows[1]["square"]["torque"], rows[0]["square"]["torque"]        # low ones swapped
        self.assertIsNotNone(bench._scale_e(rows, 0.0001)[0])
        rows[3]["square"]["torque"], rows[4]["square"]["torque"] = \
            rows[4]["square"]["torque"], rows[3]["square"]["torque"]        # in the top four
        self.assertEqual(bench._scale_e(rows, 0.0001),
                         (None, "the square torques do not rise with the value"))

    def test_smoke_agree(self):
        self.assertTrue(bench._smoke_agree([0.009, 0.008, 0.010]))         # the floor
        self.assertTrue(bench._smoke_agree([0.040, 0.037, 0.040]))         # the percent
        self.assertFalse(bench._smoke_agree([0.040, 0.034, 0.040]))
        self.assertFalse(bench._smoke_agree([0.009, 0.006, 0.009]))

    def test_BL6_the_guards_two_lines(self):
        """Ruling T831 BL6: `_guard_away(d, base)` at one play's line (1.25 x and 0.5 % of travel)
        and at the median's (the defaults, 1.1 x and 0.2 %), (base, d) in percent of travel."""
        play = (bench.GUARD_PLAY_TIMES, bench.GUARD_PLAY_FLOOR)
        self.assertEqual(play, (1.25, 0.005))
        self.assertEqual((bench.GUARD_TIMES, bench.GUARD_FLOOR), (1.1, 0.002))
        for base_d, d, away in ((1.933, 2.0, False), (2.0, 2.45, False), (2.0, 2.51, True),
                                (0.6, 1.05, False), (0.6, 1.11, True), (4.0, 4.9, False),
                                (4.0, 5.01, True), (0.0, 0.4, False), (0.0, 0.51, True)):
            with self.subTest(line="play", base=base_d, d=d):
                self.assertIs(bench._guard_away(d, base_d, *play), away)
        for base_d, d, away in ((2.0, 2.19, False), (2.0, 2.21, True), (0.6, 0.79, False),
                                (0.6, 0.81, True)):
            with self.subTest(line="median", base=base_d, d=d):
                self.assertIs(bench._guard_away(d, base_d), away)


if __name__ == "__main__":
    unittest.main()
