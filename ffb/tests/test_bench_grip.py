"""The bench's `grip` step (plan T693 section 13.22, R113 to R120, R123 to R125): hands on, run only by
name. Every run here is --fake on the simulated clock, with FakeHand moving the stick and HeldTorque
reading the torque with a hand on (the G-A brief's fakes); no test opens a device or reads real HID
(the fence of scffb_testlib). R120's tests on BenchBase are in test_moza_effects.py, and the text
rules of R120 and R125 in test_fence.py."""
import argparse
import io
import json
import re
import subprocess
import sys
import unittest
from unittest import mock

import scffb_testlib as tl  # noqa: F401  (the fence; puts ffb/ on sys.path)
from scffb import base, bench, limits, moza
from test_bench import PASSED, Tmp

EFFECT_CALLS = ("spring_raw", "spring", "periodic", "constant", "damper", "stop", "stop_all")
FT = moza.FULL_TORQUE


def renderings():
    """Every line GRIP_WORDS can render: the count from 22 down to 1 (W1: never 0)."""
    out = {bench.grip_words(k) for k in bench.GRIP_WORDS if k not in ("move", "waiting", "count")}
    out |= {bench.grip_words(k, a) for k in ("move", "waiting") for a, _ in bench.GRIP_MOVES}
    return out | {bench.grip_count(n) for n in range(1, bench.GRIP_HOLD_S + 1)}


def console_view(text):
    """`text` as a console shows it, by a carriage-return overwrite model (review T771, F5): a
    carriage return puts the cursor at the line's start, a line feed starts a new line, any other
    character overwrites the one under the cursor. Returns (the lines on screen, and every state of
    the current line just before a carriage return, a line feed or the end: what the user saw)."""
    lines, cur, col, states = [], [], 0, []
    for ch in text:
        if ch in "\r\n":
            states.append("".join(cur))
            if ch == "\n":
                lines.append("".join(cur))
                cur = []
            col = 0
            continue
        if col < len(cur):
            cur[col] = ch
        else:
            cur.append(ch)
        col += 1
    states.append("".join(cur))
    if cur:
        lines.append("".join(cur))
    return lines, states


class Tty(io.StringIO):
    def isatty(self):
        return True


def on_tty(tty):
    """A setup that puts the run's console on `tty`, keeping the fake hand's cue."""
    def setup(b, stick, fake):
        cue = b.console.cue
        b.console = bench.GripConsole(stream=tty)
        b.console.cue = cue
    return setup


class Grip(Tmp):
    def grip(self, script=None, held=None, knobs=None, setup=None, steps=("grip",), record=True):
        """A fake `grip` run: (exit code, the stored step or None). `held` HeldTorque's arguments,
        `knobs` its attributes, `setup(bench, stick, fake base)` anything else, at the base's make."""
        if record:
            self.record("bench-scale.json", PASSED)
        clock = bench.SimClock()
        stick = bench.SimStick(clock)
        self.out, made = self.tmp / "bench-g.json", {}

        def make():
            b = made["fit"](bench.FakeBenchBase(clock))
            for k, v in (knobs or {}).items():
                setattr(b.held, k, v)
            stick.fake, self.fake = b, b
            if setup is not None:
                setup(self.b, stick, b)
            return b
        self.b = bench.Bench(make, stick, clock, clock.sleep, self.out, fake=True,
                             say=self.said.append, realtime=False)
        self.clock, self.stick = clock, stick
        self.hand, made["fit"] = bench.fake_grip(self.b, stick, script, **(held or {}))
        code = self.b.run(list(steps))
        return code, self.result()["steps"].get("grip")

    def calls(self, *methods):
        return [c for c in self.fake.calls if c.method in methods and c.outcome == "ok"]

    def phase_at(self, axis, t):
        """The step's phase in force on `axis` at clock `t` (its phase log)."""
        entries = [p for p in self.b.grip_log if p[0] == axis and p[2] <= t]
        return entries[-1][1] if entries else None


def at_phase(test, phase, nth, after, action):
    """A setup: `action(clock, stick)` once, `after` s into the nth entry `phase` of the log."""
    def setup(b, stick, fake):
        poll, done = stick.poll, []

        def wrapped():
            hits = [p[2] for p in b.grip_log if p[1] == phase]
            if not done and len(hits) >= nth and b.clock() >= hits[nth - 1] + after:
                done.append(b.clock())
                action(b.clock, stick)
            return poll()
        stick.poll = wrapped
        test.fired = done
    return setup


class ByName(Grip):
    def test_R113_grip_runs_only_by_name(self):
        self.assertNotIn("grip", bench.STEPS)
        self.assertIn("grip", bench.EXTRA_STEPS)
        seen = []
        with mock.patch.object(bench.Bench, "run", lambda self, steps: seen.append(steps) or 0):
            for step, start in ((None, None), (None, "smoke")):
                args = argparse.Namespace(child=None, fake=True, step=step, from_step=start,
                                          judge=None, out=str(self.tmp / "b.json"))
                bench.cmd_bench(args)
        self.assertEqual(len(seen), 2)
        for steps in seen:
            self.assertNotIn("grip", steps)
            self.assertNotIn("coef", steps)
        parser = argparse.ArgumentParser()
        bench.register(parser.add_subparsers())
        with self.assertRaises(SystemExit):
            with mock.patch("sys.stderr", io.StringIO()):
                parser.parse_args(["bench", "--from", "grip"])

    def test_R113_no_passed_scale_record_exits_7_with_nothing_sent(self):
        code, step = self.grip(record=False)
        self.assertEqual(code, bench.EXIT_GATE)
        self.assertIsNone(step)
        self.assertFalse(hasattr(self, "fake") and self.calls(*EFFECT_CALLS))


class Clean(Grip):
    def test_clean_run_passes_and_finds_32767(self):
        code, step = self.grip()
        self.assertEqual(code, bench.EXIT_OK, step["failed"])
        # the largest level is raw 6,144 since T1046 (the bench's hands-on ceiling 6,553; 8,192 before)
        self.assertEqual((step["found"], step["unit"], step["sat_raw_max"]), ("32767", 32767, 6144))
        self.assertTrue(step["passed"])
        self.assertEqual([a["axis"] for a in step["axes"]], ["y", "x"])
        for a in step["axes"]:
            self.assertAlmostEqual(a["d_hold"], -49.8, delta=0.1)    # R123: no 30 % stop in a hold
            self.assertIsNone(a["stopped"])
            self.assertEqual(step["read"][a["axis"]]["life"], "ok")

    def test_R114_every_send_is_a_spring_on_the_held_axis_inside_a_level(self):
        self.grip()
        sends = self.calls("spring_raw")
        self.assertTrue(sends)
        self.assertEqual(self.calls("spring", "periodic", "constant", "damper"), [])
        for c in sends:
            axis = c.args[1]
            self.assertIn(self.phase_at(axis, c.t), ("A", "C", "B"), c)
            self.assertTrue(self.hand.displacement(c.t), c)             # the hand holds the stick
            self.assertEqual(c.args[4], limits.MAX_LIFE_MS)
            self.assertEqual(c.args[0], bench.SLOT_SPRING)
        for axis in ("y", "x"):         # sent again every REFRESH_S: no gap of a life in a level
            ts = [c.t for c in sends if c.args[1] == axis]
            gaps = [b - a for a, b in zip(ts, ts[1:]) if self.phase_at(axis, b) == self.phase_at(
                axis, a)]
            self.assertLessEqual(max(gaps), limits.REFRESH_S + 0.05)

    def test_R114_no_send_after_the_hand_lets_go(self):
        # Break (R114): the place check taken out of the pass; sends then go on after the let-go.
        script = [dict(m) for m in bench.FakeHand(None).script]
        script[0]["until"] = {"phase": "A", "nth": 4, "after": 0.5}
        code, step = self.grip(script)
        let_go = self.hand.released[0]
        self.assertEqual([c for c in self.calls("spring_raw") if c.t > let_go], [])
        self.assertEqual(step["stopped"], "released")

    def test_R114_no_hold_no_command(self):
        for name, script in (("never", []),
                             ("30 %", [{"cue": ("move", "y"), "after": 0.5, "axis": "y", "to": -0.30,
                                        "over": 3.0, "until": None}]),
                             ("other axis", [{"cue": ("move", "y"), "after": 0.5, "axis": "x",
                                              "to": -0.498, "over": 3.0, "until": None}])):
            with self.subTest(name):
                self.said = []
                code, step = self.grip(script)
                self.assertEqual(self.calls(*EFFECT_CALLS), [])
                self.assertEqual((step["stopped"], step["why"], step["end"]),
                                 ("not held", "not held", "end_not_held"))
                self.assertTrue(step["void"])
                self.assertEqual(self.said.count(bench.grip_words("waiting", "y")), 2)


class Ladder(Grip):
    def true_max(self):
        return max(p for _, _, p in self.fake.held.log)

    def test_R115_the_pull_never_passes_20_4_and_the_saturation_follows_the_unit(self):
        # Break (R115): GRIP_PRED_MAX taken out (the prediction dropped): unit 4000 reads over 20.4
        # (25.5 until T1046, with GRIP_CAP_PCT 25). Unit 65535 runs with the bench's saturation
        # ceiling patched up to 13,107, 20 % at that unit (ruling T831 BL2): at the shipped 6,553 that
        # run ends "ceiling" (the next test). It also runs with moza.FULL_SCALE["saturation"] at that
        # base's unit, 65535, as a ceiling raised for a new unit would be: since BL3 a raw spring
        # counts raw x 100 / that unit in the bench's per-axis sum, and at 32767 raw 12,288 counts
        # 37.5, over the ceiling of 20, a BenchStop.
        for unit, top in ((10000, 2500), (32767, 6144), (65535, 12288), (4000, 2500)):
            with self.subTest(unit=unit), mock.patch.object(
                    moza, "BENCH_SATURATION_CEILING",
                    13107 if unit == 65535 else moza.BENCH_SATURATION_CEILING), \
                    mock.patch.dict(moza.FULL_SCALE, {"saturation": 65535} if unit == 65535 else {}):
                code, step = self.grip(held={"unit": unit, "noise": 0.0002})
                self.assertLessEqual(self.true_max(), bench.GRIP_PRED_MAX + 0.0002 * 100 / FT * 3)
                sends = self.calls("spring_raw")
                self.assertEqual(max(c.args[3] for c in sends), top)
                self.assertEqual([c.args[2] for c in sends][0], 100)        # the first at c 1
                if unit == 10000:
                    self.assertFalse(any(a["plateau"] for a in step["axes"]))
                if unit == 4000:
                    self.assertEqual(step["axes"][1]["a_end"], "cap")       # x: 70 would be 27

    def test_BL2_a_unit_of_65535_ends_phase_c_at_the_benchs_ceiling(self):
        """Ruling T831 BL2: on a base whose unit is 65535 phase C would ask for raw 8,192 and
        12,288 (under 20.4 % there); at the bench's ceiling of 6,553 it ends "ceiling" on both axes
        instead, with no refusal in the middle of a hold. Break: the "ceiling" check taken out of
        grip_rule (the run then ends in BenchBase's refusal)."""
        code, step = self.grip(held={"unit": 65535, "noise": 0.0002})
        self.assertEqual(code, bench.EXIT_OK, self.said)
        self.assertEqual(max(c.args[3] for c in self.calls("spring_raw")), 6144)
        self.assertEqual([a["c_end"] for a in step["axes"]], ["ceiling", "ceiling"])
        self.assertIsNone(step["stopped"])
        self.assertIsNone(self.result().get("stopped"))
        self.assertEqual([c for c in self.fake.calls if c.outcome == "refused"], [])
        for axis, _ in bench.GRIP_MOVES:
            self.assertIn(bench.grip_words("done", axis), self.said)
        self.assertEqual(self.calls(*EFFECT_CALLS)[-1].method, "stop_all")

    def test_BL3_the_sum_stops_a_raised_ceiling_at_the_measured_unit(self):
        """Rulings T831 BL2 with BL3: the ceiling patched up to 16,384 with the unit left at the
        measured 32767, raw 16,384 counts 50.0 in the per-axis sum, over the ceiling of 20. Since
        task T845 grip_refusal sees it first: exit 7 before any line or command. With that refusal
        taken out, the sum is still the second line: the bench stops before 8,192, the first level
        over the ceiling (25.0 %), is sent (exit 1). Break: BL3's count back at SPRING_CAP_PCT (the
        second run then sends 8,192)."""
        with mock.patch.object(moza, "BENCH_SATURATION_CEILING", 16384):
            code, step = self.grip(held={"unit": 65535, "noise": 0.0002})
        self.assertEqual(code, bench.EXIT_GATE, self.said)
        self.assertEqual(self.said, ["bench: refused: grip's largest spring, raw 16384, counts "
                                     "50.0015 % of torque, over the ceiling of 20.0 %"])
        self.assertEqual([c.method for c in self.fake.calls
                          if c.method in EFFECT_CALLS + ("start_ffb",)], [])
        self.said = []
        with mock.patch.object(moza, "BENCH_SATURATION_CEILING", 16384), \
                mock.patch.object(bench, "grip_refusal", lambda: None):
            code, step = self.grip(held={"unit": 65535, "noise": 0.0002})
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertIn("would sum to 25.0", self.result()["stopped"])
        self.assertEqual(max(c.args[3] for c in self.calls("spring_raw")), 6144)
        self.assertEqual(self.calls(*EFFECT_CALLS)[-1].method, "stop_all")

    def test_R115_a_reading_that_never_shows_the_spring(self):
        code, step = self.grip(knobs={"dead": True})
        self.assertLessEqual(max(c.args[2] for c in self.calls("spring_raw")), 1000)
        self.assertEqual(step["why"], "no signal")
        self.assertEqual([a["a_end"] for a in step["axes"]], ["no signal", "no signal"])
        self.assertEqual([lv["phase"] for lv in step["axes"][0]["levels"]], ["A"] * 4)

    def test_grip_rule_alone(self):
        self.assertEqual(bench.grip_rule("A", 1.0, None, 0.0, 72.0), (None, None))
        self.assertEqual(bench.grip_rule("A", 2.5, None, 0.0, 72.0)[1], "cap")
        blind = {"c": 10.0, "raw_s": 2500, "T": 0.1, "resolved": False}
        self.assertEqual(bench.grip_rule("A", 20.0, blind, 0.0, 72.0), (None, "no signal"))
        seen = {"c": 40.0, "raw_s": 2500, "T": 15.0, "resolved": True}
        self.assertEqual(bench.grip_rule("A", 70.0, seen, 0.0, 72.0)[1], "cap")       # 26.25
        # either side of GRIP_PRED_MAX, 20.4 (20 x 1.02 since T1046): 20.38 sent, 20.42 not
        self.assertEqual(bench.grip_rule("A", 80.0, dict(seen, T=10.19), 0.0, 72.0)[1], None)
        self.assertEqual(bench.grip_rule("A", 80.0, dict(seen, T=10.21), 0.0, 72.0)[1], "cap")
        self.assertEqual(bench.grip_rule("C", 4096, dict(seen, T=7.6), 0.0, 72.0)[1], None)
        self.assertEqual(bench.grip_rule("C", 4096, dict(seen, resolved=False), 0.0, 72.0)[1],
                         "cap")
        # the list run out: "top"; phase C after a level that did not grow: "slope"
        self.assertEqual(bench.grip_rule("A", None, seen, 0.0, 72.0), (None, "top"))
        self.assertEqual(bench.grip_rule("C", None, dict(seen, grew=True), 0.0, 72.0), (None, "top"))
        self.assertEqual(bench.grip_rule("C", 8192, dict(seen, grew=False), 0.0, 72.0),
                         (None, "slope"))
        self.assertEqual(bench.grip_rule("C", 6144, dict(seen, T=7.6, raw_s=4096, grew=True), 0.0,
                                         72.0)[1], None)

    def test_BL2_the_rule_ends_phase_c_over_the_benchs_ceiling_last(self):
        """Ruling T831 BL2: a phase C level above moza.BENCH_SATURATION_CEILING ends "ceiling",
        checked after "full", "slope", "top" and "cap"; with the ceiling patched up to 16,384 the
        same level is sent. Break: the check taken out of grip_rule."""
        at = {"c": 100.0, "raw_s": 8192, "T": 12.5, "resolved": True, "grew": True}
        self.assertEqual(bench.grip_rule("C", 12288, at, 0.0, 50.0), (18.75, "ceiling"))
        self.assertEqual(bench.grip_rule("C", 12288, dict(at, T=25.0), 0.0, 50.0), (37.5, "cap"))
        self.assertEqual(bench.grip_rule("C", 12288, at, 0.0, 82.5), (None, "full"))     # 95
        self.assertEqual(bench.grip_rule("C", 12288, dict(at, grew=False), 0.0, 50.0),
                         (None, "slope"))
        self.assertEqual(bench.grip_rule("C", 12288, dict(at, resolved=False), 0.0, 50.0),
                         (None, "cap"))
        self.assertEqual(bench.grip_rule("C", 6553, dict(at, raw_s=6144), 0.0, 50.0),
                         (12.5 * 6553 / 6144, None))                     # at the ceiling: sent
        self.assertEqual(bench.grip_rule("C", 6554, dict(at, raw_s=6144), 0.0, 50.0),
                         (12.5 * 6554 / 6144, "ceiling"))
        with mock.patch.object(moza, "BENCH_SATURATION_CEILING", 16384):
            self.assertEqual(bench.grip_rule("C", 12288, at, 0.0, 50.0), (18.75, None))
        # phase A has no "ceiling": its values are coefficients at raw 2,500
        self.assertEqual(bench.grip_rule("A", 70.0, {"c": 40.0, "raw_s": 2500, "T": 5.0,
                                                     "resolved": True}, 0.0, 50.0), (8.75, None))

    def test_R127_the_rule_ends_a_phase_at_a_level_read_near_full(self):
        """HR1 in the rule alone: B0 + T of the level just read at or over 95 ends A or C "full",
        ahead of every other word; just under it, the old rule stands."""
        small = {"c": 20.0, "raw_s": 2500, "T": 7.8, "resolved": True}
        self.assertEqual(bench.grip_rule("A", 40.0, small, 0.0, 87.2), (None, "full"))  # 95.0
        self.assertEqual(bench.grip_rule("A", 40.0, small, 0.0, 87.1)[1], None)         # 94.9
        self.assertEqual(bench.grip_rule("A", None, small, 0.0, 88.0), (None, "full"))
        self.assertEqual(bench.grip_rule("C", 8192, dict(small, grew=False), 0.0, 88.0),
                         (None, "full"))
        self.assertEqual(bench.grip_rule("C", None, dict(small, T=25.0, grew=True), 0.0, 75.0),
                         (None, "full"))
        self.assertEqual(bench.grip_rule("A", 40.0, dict(small, resolved=False), 0.0, 88.0),
                         (None, "full"))


class Stops(Grip):
    def test_R116_let_go_in_a_level_stop_all_next_and_void(self):
        script = [dict(m) for m in bench.FakeHand(None).script]
        script[1]["until"] = {"phase": "C", "nth": 1, "after": 0.4}
        code, step = self.grip(script)
        let_go = self.hand.released[-1]
        after = [c for c in self.fake.calls if c.t >= let_go and c.method in EFFECT_CALLS]
        self.assertEqual(after[0].method, "stop_all")
        self.assertLessEqual(after[0].t - let_go, 0.05)
        self.assertEqual((step["stopped"], step["why"], step["end"]),
                         ("released", "released", "end_released"))
        self.assertTrue(step["void"])
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(self.said[-1], bench.grip_words("end_released"))

    def test_R116_each_stop_of_the_table(self):
        def jump(clock, stick):
            clock.t += 0.3
        cases = (("away", {"knobs": {"sign": -1.0}}),
                 ("tripped", {"knobs": {"jump": (20.0, 5.0)}}),
                 ("stalled", {"setup": at_phase(self, "A", 3, 0.5, jump)}),
                 ("silence", {"setup": at_phase(self, "A", 2, 0.4, lambda clock, stick: setattr(
                     stick, "mute", [(clock(), clock() + 1.0)]))}))
        for word, kw in cases:
            with self.subTest(word):
                self.said = []
                code, step = self.grip(**kw)
                self.assertEqual((step["stopped"], step["why"]), (word, word))
                self.assertEqual(self.calls(*EFFECT_CALLS)[-1].method, "stop_all")
                self.assertEqual(step["void"], word == "stalled")
                self.assertEqual(self.said[-1], bench.grip_words("end_stopped"))

    def test_R116_keyboard_interrupt_in_a_level_ends_with_stop_all(self):
        def setup(b, stick, fake):
            fake.fail_on("spring_raw", exc=KeyboardInterrupt, after=12)
        with self.assertRaises(KeyboardInterrupt):
            self.grip(setup=setup)
        self.assertEqual(self.calls(*EFFECT_CALLS)[-1].method, "stop_all")

    def raw_bench(self):
        clock = bench.SimClock()
        b = bench.Bench(lambda: bench.FakeBenchBase(clock), bench.SimStick(clock), clock,
                        clock.sleep, self.tmp / "b.json", fake=True, say=self.said.append)
        b.open()
        return b

    def test_R123_a_second_command_over_the_cap_on_the_held_axis_stops(self):
        """Ruling T831 BL3 (R123's first half replaced): a raw spring counts its saturation's true
        share of torque at the measured unit, raw x 100 / 32767 (raw 2,500 counts 7.63, raw 6,144
        18.75), against the cap of 20. Until T833 it counted limits.SPRING_CAP_PCT whatever its
        raws. Break: the count back at SPRING_CAP_PCT (5.56: neither would then stop)."""
        for raw, room, over in ((2500, 12.3, 0.1), (6144, 1.2, 0.1)):
            with self.subTest(raw=raw):
                b = self.raw_bench()
                b.spring_raw(bench.SLOT_SPRING, "y", 10000, raw, 500)
                b.constant(bench.SLOT_A, "y", room, 300)
                with self.assertRaises(bench.BenchStop):
                    b.constant(bench.SLOT_B, "y", over, 300)
                self.assertEqual([c.method for c in b.base.calls if c.outcome == "ok"
                                  and c.method in EFFECT_CALLS], ["spring_raw", "constant"])

    def test_BL3_a_refused_raw_spring_is_neither_counted_nor_sent(self):
        for raw in (moza.BENCH_SATURATION_CEILING + 1, 8192, 2500.0, True):
            with self.subTest(raw=raw):
                b = self.raw_bench()
                live = list(b._live)
                with self.assertRaises(base.Refused):
                    b.spring_raw(bench.SLOT_SPRING, "y", 10000, raw, 500)
                self.assertEqual(b._live, live)
                self.assertEqual([c for c in b.base.calls if c.method == "spring_raw"], [])

    def test_BL3_no_unit_no_raw_spring(self):
        for unit in (None, 0, -32767, True, float("nan")):
            with self.subTest(unit=unit), mock.patch.dict(moza.FULL_SCALE, {"saturation": unit}):
                b = self.raw_bench()
                with self.assertRaises(bench.BenchStop):
                    b.spring_raw(bench.SLOT_SPRING, "y", 10000, 2500, 500)
                self.assertEqual(b._live, [])
                self.assertEqual([c for c in b.base.calls if c.method in EFFECT_CALLS], [])

    def test_BL3_the_raw_damper_keeps_its_count(self):
        b = self.raw_bench()
        b.damper_raw(bench.SLOT_SPRING, "y", 10000, 1000, 500)          # counts 10 (raw / 100)
        b.constant(bench.SLOT_A, "y", limits.HARD_CAP_PCT - 10.0, 300)
        with self.assertRaises(bench.BenchStop):
            b.constant(bench.SLOT_B, "y", 0.1, 300)

    def test_M10c_a_unit_that_is_a_bool_is_not_set(self):
        """Ruling T831 BL3, review T838's M10c: a saturation's unit of True (a bool is an int) is no
        unit: the send stops on the count's own words, before the per-axis sum (where raw x 100 /
        True would stop it with other words), with nothing live and nothing sent. The other units
        that are not set say the same. Break: `isinstance(unit, bool)` taken out of
        raw_spring_share."""
        for unit in (True, False, None, 0, -32767, float("nan"), float("inf")):
            with self.subTest(unit=unit), mock.patch.dict(moza.FULL_SCALE, {"saturation": unit}):
                b = self.raw_bench()
                with self.assertRaises(bench.BenchStop) as cm:
                    b.spring_raw(bench.SLOT_SPRING, "y", 10000, 2500, 500)
                self.assertEqual(str(cm.exception),
                                 "the saturation's unit is not set: a raw spring cannot be counted")
                self.assertEqual(b._live, [])
                self.assertEqual([c for c in b.base.calls if c.method in EFFECT_CALLS], [])
                with self.assertRaises(bench.BenchStop) as cm:
                    bench.raw_spring_share(2500)
                self.assertIn("unit is not set", str(cm.exception))

    def test_T845_the_count_grip_refusal_uses_is_the_sums(self):
        """Task T845: raw_spring_share is what Bench.spring_raw puts in the per-axis sum (raw x
        100 / the unit: 2,500 counts 7.63, 6,144 counts 18.7506 at 32767)."""
        self.assertAlmostEqual(bench.raw_spring_share(2500), 2500 * 100.0 / 32767, places=12)
        self.assertAlmostEqual(bench.raw_spring_share(8192), 25.0007629627369, places=12)
        with mock.patch.dict(moza.FULL_SCALE, {"saturation": 65535}):
            self.assertAlmostEqual(bench.raw_spring_share(8192), 8192 * 100.0 / 65535, places=12)
        b = self.raw_bench()
        b.spring_raw(bench.SLOT_SPRING, "y", 10000, 6144, 500)
        self.assertEqual([c[2] for c in b._live], [bench.raw_spring_share(6144)])
        self.assertAlmostEqual(b._live[0][2], 614400.0 / 32767, places=12)

    def test_T845_grip_largest_raw_follows_the_benchs_ceiling(self):
        """Phase C's levels up to the first above moza.BENCH_SATURATION_CEILING, with phase A's
        2,500 and phase B's levels: 6,144 at the shipped ceiling of 6,553, and at 8,191 or 6,144;
        4,096 at 6,143; 2,500 (phase A's) at a ceiling under 4,096; 8,192 at 8,192 (the ceiling until
        T1046); 16,384 at 16,384."""
        self.assertEqual(bench.grip_largest_raw(), 6144)
        for ceiling, largest in ((8192, 8192), (8191, 6144), (6144, 6144), (6143, 4096), (4095, 2500),
                                 (16384, 16384), (32767, 16384)):
            with self.subTest(ceiling=ceiling), \
                    mock.patch.object(moza, "BENCH_SATURATION_CEILING", ceiling):
                self.assertEqual(bench.grip_largest_raw(), largest)

    def test_BL4_grip_refusal_follows_the_hard_ceiling(self):
        """Ruling T831 BL4, as the lead ruled on review T838's F-a (task T845): grip_refusal judges
        the share of the largest raw grip may send, counted as the per-axis sum counts it, by the
        sum's own test (over the ceiling + 1e-9). At a ceiling of exactly 18.75 it refuses: 6,144
        counts 18.7506 there. Break: the old comparison of GRIP_CAP_PCT (20: 19.0 then refuses)."""
        share = 6144 * 100.0 / 32767
        for cap in (18.7, 18.75, share - 1e-8):
            with self.subTest(cap=cap), mock.patch.object(limits, "HARD_CAP_PCT", cap):
                text = bench.grip_refusal()
                self.assertEqual(text, "grip's largest spring, raw 6144, counts 18.7506 %% of "
                                       "torque, over the ceiling of %s %%" % cap)
        for cap in (share, share + 1e-12, 18.751, 19.0, 20.0):    # equal is not over, as in the sum
            with self.subTest(cap=cap), mock.patch.object(limits, "HARD_CAP_PCT", cap):
                self.assertIsNone(bench.grip_refusal())

    def test_T845_grip_refusal_follows_the_benchs_ceiling_and_the_unit(self):
        """The share, not GRIP_CAP_PCT: under a ceiling of 18.0 a bench ceiling of 4,096 leaves the
        largest send at 12.5 % (no refusal), and so does a unit of 65535 (6,144 counts 9.4); a
        unit that is not set refuses, with the count's own words, since no raw spring could be
        sent."""
        with mock.patch.object(limits, "HARD_CAP_PCT", 18.0):
            self.assertIsNotNone(bench.grip_refusal())
            with mock.patch.object(moza, "BENCH_SATURATION_CEILING", 4096):
                self.assertIsNone(bench.grip_refusal())
            with mock.patch.dict(moza.FULL_SCALE, {"saturation": 65535}):
                self.assertIsNone(bench.grip_refusal())
            with mock.patch.dict(moza.FULL_SCALE, {"saturation": 16384}):
                self.assertEqual(bench.grip_refusal(), "grip's largest spring, raw 6144, counts "
                                 "37.5 % of torque, over the ceiling of 18.0 %")
        for unit in (None, True, 0):
            with self.subTest(unit=unit), mock.patch.dict(moza.FULL_SCALE, {"saturation": unit}):
                self.assertEqual(bench.grip_refusal(), "grip's springs cannot be counted: the "
                                 "saturation's unit is not set: a raw spring cannot be counted")

    def test_BL4_grip_under_a_ceiling_below_its_cap_is_refused_before_anything(self):
        """Ruling T831 BL4: exit 7, `bench: refused:` with the refusal's text, no GRIP_WORDS line,
        no command (no session start). Break: the call taken out of step_grip."""
        with mock.patch.object(limits, "HARD_CAP_PCT", 18.7):
            code, step = self.grip()
        self.assertEqual(code, bench.EXIT_GATE, self.said)
        self.assertIsNone(step)
        self.assertTrue(self.result()["stopped"].startswith("refused: grip's largest spring"),
                        self.result()["stopped"])
        self.assertEqual([c.method for c in self.fake.calls
                          if c.method in EFFECT_CALLS + ("start_ffb",)], [])
        self.assertEqual(self.said, ["bench: refused: grip's largest spring, raw 6144, counts "
                                     "18.7506 % of torque, over the ceiling of 18.7 %"])
        self.assertEqual(set(self.said) & renderings(), set())

    def test_T845_F_a_grip_at_a_ceiling_of_exactly_25_is_refused_before_anything(self):
        """Review T838's F-a (its probe P1), ruled by the lead (task T845): at a hard ceiling of
        exactly 25.0 % (the raw ceiling 8,192 and a `scale` record made at it) grip used to start,
        ask for the hand, and stop in the middle of a hold when phase C's 8,192 counted 25.0008 in
        the sum. Now: exit 7 before its first line and before any command. The bench's ceiling is
        patched to the 8,192 of that review (6,553 since T1046). Break: grip_refusal back on
        GRIP_CAP_PCT (the run then starts and says GRIP_WORDS lines)."""
        with mock.patch.object(limits, "HARD_CAP_PCT", 25.0), \
                mock.patch.object(moza, "BENCH_SATURATION_CEILING", 8192), \
                mock.patch.object(moza, "RAW_CEILING", 8192):
            self.record("bench-scale.json", dict(PASSED, raw_ceiling=8192))
            code, step = self.grip(record=False)
        self.assertEqual(code, bench.EXIT_GATE, self.said)
        self.assertIsNone(step)
        self.assertEqual(self.said, ["bench: refused: grip's largest spring, raw 8192, counts "
                                     "25.0008 % of torque, over the ceiling of 25.0 %"])
        self.assertEqual(set(self.said) & renderings(), set())
        self.assertEqual([c.method for c in self.fake.calls
                          if c.method in EFFECT_CALLS + ("start_ffb",)], [])
        self.assertEqual(self.result()["stopped"],
                         "refused: " + self.said[0][len("bench: refused: "):])

    def test_rest_and_end_of_travel_refusals_send_nothing(self):
        for word, kw in (("motor full", {"held": {"base_slope": 2.0, "base_top": 96.0}}),
                         ("no base pull", {"held": {"base_slope": 0.0}}),
                         ("noisy", {"held": {"noise": 0.02}})):
            with self.subTest(word):
                self.said = []
                code, step = self.grip(**kw)
                self.assertEqual(self.calls(*EFFECT_CALLS), [])
                self.assertEqual((step["stopped"], step["end"]), (word, "end_full"))
                self.assertFalse(step["void"])
        self.said = []

        def shaky(b, stick, fake):
            stick.bump = ("x", 0.0)
            poll = stick.poll

            def moving():
                stick.bump = ("x", 0.004 if stick.bump[1] == 0.0 else 0.0)
                return poll()
            stick.poll = moving
        code, step = self.grip(setup=shaky)
        self.assertEqual((step["stopped"], step["end"]), ("not at rest", "end_not_rest"))
        self.assertEqual(self.calls(*EFFECT_CALLS), [])


class Pause(Grip):
    """The lead's ruling R126 (plan 13.22.13, Dec 14, 7:08 AM): after the `hands_off` line the step
    waits GRIP_OFF_WAIT_S (3 s) before its 1-second rest reading."""

    def leaving(self, until):
        """A hand still on the stick at the `hands_off` line, 5 % out on y and drifting 0.9 % of
        travel a second (a hand is never still), let go `until` s after the line; then the default
        clean holds."""
        return [{"cue": ("hands_off", None), "after": 0.0, "axis": "y", "to": 0.05, "over": 0.0,
                 "drift": 0.009, "until": until}] + bench.FakeHand(None).script

    def test_R126_a_hand_on_until_2_9_s_after_the_line_still_passes_the_rest(self):
        code, step = self.grip(script=self.leaving(2.9))
        self.assertEqual(code, bench.EXIT_OK, step["stopped"])
        self.assertIsNone(step["stopped"])
        self.assertTrue(step["passed"])
        self.assertLess(max(step["rest"]["noise_pp_pct"].values()), bench.GRIP_REST_PP_PCT)
        said = next(t for k, a, t in self.hand.heard if k == "hands_off")
        step_calls = [c for c in self.fake.calls if c.method not in ("open", "info")]   # the gate's
        self.assertGreaterEqual(step_calls[0].t, said + bench.GRIP_OFF_WAIT_S - 1e-9, step_calls[0])

    def test_R126_a_hand_held_past_4_s_still_fails_the_rest(self):
        code, step = self.grip(script=self.leaving(4.5))
        self.assertEqual((step["stopped"], step["end"]), ("not at rest", "end_not_rest"))
        self.assertEqual(self.calls(*EFFECT_CALLS), [])


class Life(Grip):
    def test_R117_life_read_in_the_lapse(self):
        code, step = self.grip()
        for a in step["axes"]:
            self.assertTrue(440 <= a["lapse"]["life_ms"] <= 580, a["lapse"]["life_ms"])
        code, step = self.grip(knobs={"keep_ms": 300})
        self.assertEqual((step["stopped"], step["why"]), ("life", "life"))
        self.assertGreater(step["axes"][0]["lapse"]["life_ms"], bench.GRIP_LIFE_LATE_MS)
        self.assertEqual(self.calls(*EFFECT_CALLS)[-1].method, "stop_all")

    def test_R117_a_weak_last_level_is_not_resolvable_and_fails_nothing(self):
        code, step = self.grip(held={"k": {"y": 0.01, "x": 0.01}})
        self.assertIsNone(step["stopped"])
        self.assertEqual([step["read"][a]["life"] for a in ("y", "x")], ["not resolvable"] * 2)


def made_axis(axis="y", t_a=(), t_c=(), t_b=(), a_end="top", plateau=False, c_end=None, b0=72.0,
              b1=None, noise=0.07, life_ms=512, top_c=None):
    """A made record of one direction (plan 13.22.5's shape) from its levels' T, percent of torque:
    each `med` is B0 less T (the side is -1, the base's reading negative)."""
    b0_raw, b1_raw = -b0 * FT / 100.0, -(b0 if b1 is None else b1) * FT / 100.0
    coefs = bench.GRIP_COEFS[:len(t_a)]
    top_c = (coefs[-1] if coefs else 100.0) if top_c is None else top_c
    rows = [("A", c, 2500, t) for c, t in zip(coefs, t_a)]
    rows += [("C", top_c, r, t) for r, t in zip(bench.GRIP_SAT_UP_RAW, t_c)]
    rows += [("B", top_c, r, t) for r, t in zip(bench.GRIP_SAT_LOW_RAW, t_b)]
    levels = [{"phase": p, "c": c, "raw_c": int(c * 100), "raw_s": r, "t": 1.5 + i, "pred": None,
               "med": b0_raw - t * FT / 100.0 + (b1_raw - b0_raw) * (1.5 + i - 0.75) / 20.45,
               "n": 36, "d": -49.8} for i, (p, c, r, t) in enumerate(rows)]
    last = len(t_a) + len(t_c) - 1
    return {"axis": axis, "side": -1, "d_hold": -49.8, "reach_s": 3.4, "stopped": None,
            "off": [{"t": 0.75, "B": b0_raw, "noise": noise * FT / 100.0, "n": 81},
                    {"t": 21.2, "B": b1_raw, "noise": noise * FT / 100.0, "n": 80}],
            "levels": levels, "a_end": a_end, "plateau": plateau, "c_end": c_end,
            "lapse": {"level": last, "last_send": 12.31, "life_ms": life_ms, "reads": []},
            "sweep": {"out": [[d, -min(1.5 * d, b0) * FT / 100.0, 5] for d in (5.0, 10.0, 25.0, 40.0)],
                      "in": [], "out_s": 3.1, "in_s": 2.8, "out_fast": False, "in_fast": False}}


def at_unit(unit, raws):
    return [r * 100.0 / unit for r in raws]


A_SLOPE = [0.0038 * c * 49.8 for c in bench.GRIP_COEFS]         # y at coefficient c, unclipped
U32 = made_axis(t_a=[min(t, 7.63) for t in A_SLOPE], plateau=True, c_end="slope",
                t_c=at_unit(32767, (4096, 6144)) + [18.92], t_b=at_unit(32767, bench.GRIP_SAT_LOW_RAW))
U10 = made_axis(t_a=A_SLOPE, t_b=[2.5, 5.0, 10.0, 15.0, 18.92])
U65 = made_axis(t_a=[min(t, 3.815) for t in A_SLOPE], plateau=True, c_end="slope",
                t_c=at_unit(65535, (4096, 6144, 8192, 12288)) + [18.92],
                t_b=at_unit(65535, bench.GRIP_SAT_LOW_RAW))
NO_CLIP = made_axis(t_a=[0.1 * t for t in A_SLOPE], t_b=[1.892] * 5)
OUTSIDE = made_axis(t_a=[min(t, 12.5) for t in A_SLOPE], plateau=True, c_end="cap",
                    t_c=at_unit(20000, (4096,)), t_b=at_unit(20000, bench.GRIP_SAT_LOW_RAW))
DISAGREE = made_axis(t_a=[min(t, 8.33) for t in A_SLOPE], plateau=True, c_end="top",
                     t_c=at_unit(30000, (4096, 6144)), t_b=[2.778, 5.556, 6.0, 7.0, 7.5])


def record(*axes, **kw):
    step = {"axes": [dict(a, axis=n) for a, n in zip(axes, ("y", "x"))], "stopped": None,
            "info_same": True}
    step.update(kw)
    return step


class Read(unittest.TestCase):
    """R118 on made records. Break: the on-the-line rule reduced to `resolved`; the no-clip record
    then has levels on the line (`why` "disagree", not "no clip")."""

    def test_R118_each_unit_is_found_from_its_rows(self):
        for made, band, n in ((U10, "10000", 5), (U32, "32767", 8), (U65, "65535", 10)):
            with self.subTest(band):
                r = bench.grip_read(record(made, made))
                self.assertEqual((r["found"], r["why"], r["unit"]), (band, "", int(band)))
                self.assertEqual(r["read"]["y"]["on_line"], n)
                self.assertTrue(r["passed"])
        r10 = bench.grip_read(record(U10, U10))["read"]["y"]
        self.assertAlmostEqual(r10["units"][-1], 10571, delta=30)      # raw 2,000 by its growth
        self.assertAlmostEqual(bench.grip_read(record(U32, U32))["read"]["y"]["slope_at_100"],
                               0.38, delta=0.005)

    def test_R118_what_gives_no_unit(self):
        for made, why in ((NO_CLIP, "no clip"), (OUTSIDE, "outside"), (DISAGREE, "disagree"),
                          (dict(U32, off=made_axis(b1=72.8)["off"]), "drift")):
            with self.subTest(why):
                r = bench.grip_read(record(made, made))
                self.assertEqual((r["read"]["y"]["why"], r["read"]["y"]["found"]), (why, None))
                self.assertEqual((r["found"], r["why"]), ("not known", why))
                self.assertFalse(r["passed"])
        r = bench.grip_read(record(U10, U32))
        self.assertEqual((r["found"], r["why"]), ("not known", "axes disagree"))

    def test_R118_a_near_full_level_is_never_on_the_line(self):
        full = dict(U32, off=made_axis(b0=78.0)["off"],
                    levels=made_axis(b0=78.0, t_a=U32_T["A"], t_c=U32_T["C"], t_b=U32_T["B"])[
                        "levels"])
        r = bench.grip_read(record(full, full))["read"]["y"]
        self.assertTrue(any(r["near_full"]))
        self.assertLess(r["on_line"], bench.grip_read(record(U32, U32))["read"]["y"]["on_line"])
        for t, near in zip(r["T"], r["near_full"]):
            self.assertEqual(near, 78.0 + t > 95.0)

    def test_R118_the_live_record_read_again_equals_its_result(self):
        t = Clean("test_clean_run_passes_and_finds_32767")
        t.setUp()
        try:
            code, step = t.grip()
        finally:
            t.doCleanups()
        again = bench.grip_read(step)
        self.assertEqual(again, {k: step[k] for k in again})


U32_T = {"A": [min(t, 7.63) for t in A_SLOPE], "C": at_unit(32767, (4096, 6144)) + [18.92],
         "B": at_unit(32767, bench.GRIP_SAT_LOW_RAW)}


class Judge(Tmp):
    def judge(self, step, extra=None):
        path = self.tmp / "bench-j.json"
        steps = {"grip": step}
        steps.update(extra or {})
        path.write_text(json.dumps({"steps": steps}), encoding="utf-8")
        lines = []
        return bench.judge(str(path), say=lines.append), lines

    def test_R119_the_lines_word_for_word(self):
        code, lines = self.judge(record(U32, U32))
        self.assertEqual(code, bench.EXIT_OK)
        self.assertEqual(lines[0], (
            "grip, y: held at -49.8, the base 72.0 -> 72.0 % (noise 0.07); A c 1 2.5 5 10 20 40 70 "
            "100: T 0.2 0.5 0.9 1.9 3.8 7.6 7.6 7.6, end top, plateau; C raw 4096 6144 8192: T 12.5 "
            "18.8 18.9, end slope; B raw 250 500 1000 1500 2000: T 0.8 1.5 3.1 4.6 6.1; on the line "
            "8, units 32800 to 32800 (32767); slope at 100 0.38; full pull 18.9 at raw 8192 (slope); "
            "life 512 ms ok"))
        self.assertEqual(lines[2], 'grip: found 32767, why "", passed, unit 32767, largest '
                                   'saturation sent raw 8192')
        self.assertEqual(lines[3], "grip, y: the base at 5 10 25 40 % of travel 7.5 15.0 37.5 60.0; "
                                   "the spring at full load 1.9 3.8 5.6 5.6 (25 25 15 9 % more); "
                                   "at raw 32767 5.6 5.6 5.6 5.6 (74 37 15 9 % more)")
        self.assertEqual(len(lines), 5)

    def test_R119_a_grip_that_cannot_be_read_exits_2_and_plays_keep_their_code(self):
        broken = record(dict(U32, levels=[{"phase": "A"}]))
        code, lines = self.judge(broken)
        self.assertEqual((code, len(lines)), (bench.EXIT_USAGE, 1))
        self.assertTrue(lines[0].startswith("grip: cannot be judged"))
        play = {"rows": [{"name": "boost", "trace": [[0, 0.0]], "rest": 0.0, "axis": "y",
                          "bench_size": 7.5, "period_ms": 50, "duration_ms": 500}]}
        with mock.patch.object(bench, "_play_proof", return_value={"failed": []}):
            code, lines = self.judge(broken, {"periodic": play})
        self.assertEqual(code, bench.EXIT_OK)


class Words(Grip):
    BANNED = ("x", "y", "axis", "pitch", "roll", "yaw", "js1", "raw", "torque", "coefficient",
              "saturation", "spring", "slot", "hid")

    def test_R124_the_runs_say_only_the_tables_lines(self):
        released = [dict(m) for m in bench.FakeHand(None).script]
        released[0]["until"] = {"phase": "A", "nth": 2, "after": 0.3}
        allowed = renderings()
        for name, kw, end in (("passed", {}, "end_ok"), ("released", {"script": released},
                                                         "end_released"),
                              ("not held", {"script": []}, "end_not_held"),
                              ("motor full", {"held": {"base_slope": 2.0, "base_top": 96.0}},
                               "end_full")):
            with self.subTest(name):
                self.said = []
                self.grip(**kw)
                self.assertEqual([s for s in self.said if s not in allowed], [])
                self.assertEqual(self.said[:2], [bench.grip_words("intro"),
                                                 bench.grip_words("hands_off")])
                self.assertEqual(self.said[-1], bench.grip_words(end))

    def test_R124_plain_english(self):
        for line in renderings():
            words = set(re.findall(r"[a-z0-9]+", line.lower()))
            self.assertEqual(words & set(self.BANNED), set(), line)
            self.assertNotIn("%", line)
        y, x = bench.grip_words("move", "y"), bench.grip_words("move", "x")
        for key in ("move", "waiting"):
            y, x = bench.grip_words(key, "y"), bench.grip_words(key, "x")
            self.assertIn("all the way", y)
            self.assertIn("all the way", x)
            self.assertTrue("BACK" in y and "toward you" in y and "LEFT" not in y, y)
            self.assertTrue("LEFT" in x and "BACK" not in x, x)
        self.assertEqual([a for a, _ in bench.GRIP_MOVES], ["y", "x"])
        self.assertIn("HOLD", bench.grip_words("hold"))
        self.assertIn("%d seconds" % bench.GRIP_HOLD_S, bench.grip_words("hold"))
        for key in [k for k in bench.GRIP_WORDS if k.startswith("end_") or k == "done"]:
            line = bench.grip_words(key)
            has = "let go" in line or "Let go" in line
            self.assertEqual(has, key not in ("end_ok", "end_not_held", "end_not_rest"), key)

    def test_R124_the_count_in_place_on_a_console(self):
        tty = Tty()
        self.grip(setup=on_tty(tty))
        text = tty.getvalue()
        counts = re.findall(r"\r(Keep holding: (?:(\d+) seconds|1 second) left) *(\n?)", text)
        values = [int(n or 1) for _, n, _ in counts]
        first = values[:next((i for i in range(1, len(values)) if values[i] > values[i - 1]),
                             len(values))]             # the first direction's count, until done
        self.assertEqual(first, list(range(22, 22 - len(first), -1)))
        self.assertGreaterEqual(len(first), 15)
        self.assertEqual(values[len(first)], 22)        # the second direction counts from 22
        self.assertEqual(sum(nl == "\n" for _, _, nl in counts), 2)     # each hold's next line ends it
        self.assertNotIn("\nKeep holding", text)
        self.assertEqual(text.count(bench.grip_words("done")), 2)
        self.assertNotIn("bench:", text)


class Headroom(Grip):
    """R127 (plan 13.22.15, HR1 to HR3) through the real step, on the made bases of review T771:
    the base's own pull 82 to 94 % at the end of the travel. Break: HR1's check taken out of
    `grip_rule`; the base of 88 then reads an ask of about 38.8 on x by the fake's own account."""
    NOISE = 0.0002

    def crossings(self, a):
        """The indexes of a stored direction's A and C levels whose B0 + T, read from the record
        itself (the first off's median and the level's), is at or over GRIP_HEADROOM_PCT."""
        b0 = a["off"][0]["B"]
        toward = 1.0 if b0 >= 0 else -1.0
        return [i for i, lv in enumerate(a["levels"]) if lv["phase"] in ("A", "C") and
                abs(b0) * 100.0 / FT + toward * (lv["med"] - b0) * 100.0 / FT >=
                bench.GRIP_HEADROOM_PCT]

    def test_R127_a_level_read_near_full_is_the_last_raise(self):
        for top in (82.0, 85.0, 88.0, 91.0, 94.0):
            for unit in (2000, 4000, 10000, 32767):
                with self.subTest(top=top, unit=unit):
                    self.said = []
                    code, step = self.grip(held={"unit": unit, "base_slope": 2.0, "base_top": top,
                                                 "noise": self.NOISE})
                    for axis in ("y", "x"):         # the fake's own account of the spring's ask
                        ask = max(p for _, ax, p in self.fake.held.log if ax == axis)
                        self.assertLessEqual(ask, bench.GRIP_PRED_MAX + self.NOISE * 100 / FT * 3,
                                             axis)
                    self.assertTrue(self.crossings(step["axes"][1]))     # x crosses at every top
                    for a in step["axes"]:
                        raised = [i for i, lv in enumerate(a["levels"]) if lv["phase"] in "AC"]
                        cross = self.crossings(a)
                        if cross:                   # the first crossing is the last raise (HR1)
                            self.assertEqual(raised[-1], cross[0], a["axis"])
                            phase = a["levels"][cross[0]]["phase"]
                            self.assertEqual(a["c_end" if phase == "C" else "a_end"], "full")
                        if a["a_end"] == "full":    # HR2: no plateau, no phase C
                            self.assertFalse(a["plateau"])
                            self.assertNotIn("C", [lv["phase"] for lv in a["levels"]])
                        log = [p for ax, p, _ in self.b.grip_log if ax == a["axis"]]
                        self.assertEqual(log.count("B"), 5)          # HR3: phase B and the lapse
                        self.assertEqual(log.count("lapse"), 1)
                        self.assertEqual([lv["raw_s"] for lv in a["levels"] if lv["phase"] == "B"],
                                         list(bench.GRIP_SAT_LOW_RAW))
                        self.assertIsNotNone(a["lapse"])
                    if top == 88.0 and unit == 10000:   # the plan's worked case: x ends at c 20
                        x = step["axes"][1]
                        self.assertEqual([lv["c"] for lv in x["levels"] if lv["phase"] == "A"],
                                         [1.0, 2.5, 5.0, 10.0, 20.0])
                        self.assertEqual(x["a_end"], "full")
                        self.assertEqual(step["why"], "headroom")

    def test_R127_no_plateau_from_a_phase_a_that_ended_full(self):
        """HR2: a base of 82 whose own pull creeps up 0.1 % a second, unit 20000: y's phase A ends
        "full" on a flat top (the motor's, not the saturation's), so no plateau and no phase C.
        Break: HR2 taken out; the record then says plateau and phase C ends "full"."""
        code, step = self.grip(held={"unit": 20000, "base_slope": 2.0, "base_top": 82.0},
                               knobs={"base_ramp": 0.1})
        y, t = step["axes"][0], step["read"]["y"]["T"]
        n_a = sum(lv["phase"] == "A" for lv in y["levels"])
        self.assertEqual(y["a_end"], "full")
        self.assertLessEqual(t[n_a - 1], bench.GRIP_PLATEAU * t[n_a - 2])     # a flat top ...
        self.assertEqual((y["plateau"], y["c_end"]), (False, None))          # ... and no plateau
        self.assertNotIn("C", [lv["phase"] for lv in y["levels"]])

    def test_R127_a_base_of_75_or_77_still_sends_6144_and_finds_32767(self):
        # a base of 75 ends phase C "cap" (8,192 would be 25 % there, over 20.4; until T1046 it was
        # sent, 75 + 25 = 100 read near full); a base of 77 ends it "full": 77 + 18.75 is over 95
        for top, c_end in ((75.0, "cap"), (77.0, "full")):
            with self.subTest(top=top):
                code, step = self.grip(held={"unit": 32767, "base_slope": 2.0, "base_top": top})
                self.assertEqual(code, bench.EXIT_OK)
                x = step["axes"][1]
                self.assertEqual((x["a_end"], x["plateau"], x["c_end"]), ("top", True, c_end))
                self.assertEqual([lv["raw_s"] for lv in x["levels"] if lv["phase"] == "C"],
                                 [4096, 6144])
                self.assertEqual(max(c.args[3] for c in self.calls("spring_raw")), 6144)
                self.assertEqual((step["found"], step["sat_raw_max"], step["passed"]),
                                 ("32767", 6144, True))
                self.assertLessEqual(max(p for _, _, p in self.fake.held.log), bench.GRIP_PRED_MAX)


HEADROOM_A = made_axis(t_a=[0.39, 0.97, 1.94, 3.88, 7.77], a_end="full", b0=88.0,
                       t_b=[2.5, 5.0, 7.77, 7.77, 7.77])        # x at unit 10000: full at c 20
FULL_C = made_axis(t_a=[min(0.0078 * c * 49.8, 7.63) for c in bench.GRIP_COEFS], plateau=True,
                   c_end="full", b0=75.0, t_c=[12.5, 18.75, 25.0],
                   t_b=at_unit(32767, bench.GRIP_SAT_LOW_RAW))  # x at unit 32767, a base of 75


class HeadroomRead(Tmp):
    """R128 on made records: "headroom" when a phase ended "full" and fewer than three levels are on
    the line, ahead of "no clip"; `--judge` prints "end full". Break: the "headroom" branch taken out
    of `_grip_read_axis`; the first record then reads "no clip"."""
    judge = Judge.judge

    def test_R128_a_full_phase_a_with_two_on_the_line_is_headroom(self):
        r = bench.grip_read(record(HEADROOM_A, HEADROOM_A))
        self.assertEqual((r["read"]["y"]["on_line"], r["read"]["y"]["why"]), (2, "headroom"))
        self.assertEqual((r["found"], r["why"], r["passed"], r["void"]),
                         ("not known", "headroom", False, False))
        top = dict(HEADROOM_A, a_end="top")
        self.assertEqual(bench.grip_read(record(top, top))["read"]["y"]["why"], "no clip")

    def test_R128_a_full_phase_c_with_five_on_the_line_is_found(self):
        r = bench.grip_read(record(FULL_C, FULL_C))
        self.assertGreaterEqual(r["read"]["y"]["on_line"], 5)
        self.assertEqual((r["found"], r["why"], r["unit"], r["sat_raw_max"]), ("32767", "", 32767,
                                                                                8192))

    def test_R128_judge_prints_end_full(self):
        code, lines = self.judge(record(HEADROOM_A, HEADROOM_A))
        self.assertEqual(code, bench.EXIT_OK)
        self.assertIn("A c 1 2.5 5 10 20: T 0.4 1.0 1.9 3.9 7.8, end full, no plateau;", lines[0])
        self.assertIn('grip: found not known, why "headroom"', lines[2])
        code, lines = self.judge(record(FULL_C, FULL_C))
        self.assertIn("C raw 4096 6144 8192: T 12.5 18.8 25.0, end full;", lines[0])


class Count(Grip):
    """R129 (plan 13.22.15, W1 and W2) and review T771's F5: the count's words and its line on a
    console. Breaks: the count's floor of 1 taken out (a long hold shows "0 seconds"); the padding
    taken out (a console shows "leftt")."""

    def test_R129_the_count_renderings(self):
        for n in range(bench.GRIP_HOLD_S, 1, -1):
            self.assertEqual(bench.grip_count(n), "Keep holding: %d seconds left" % n)
        self.assertEqual(bench.grip_count(1), "Keep holding: 1 second left")
        self.assertEqual(bench.grip_words("count_one"), "Keep holding: 1 second left")
        for line in renderings():
            self.assertIsNone(re.search(r"\b[01] seconds", line), line)

    def test_R129_a_hold_of_23_5_s_shows_1_second_left_to_its_end(self):
        tty = Tty()
        with mock.patch.object(bench, "GRIP_STOP_GAP_S", 4.6):     # 19.2 s of hold made 23.6
            code, step = self.grip(setup=on_tty(tty))
        holds = [t for k, _, t in self.hand.heard if k == "hold"]
        dones = [t for k, _, t in self.hand.heard if k == "done"]
        self.assertGreaterEqual(dones[0] - holds[0], 23.5)
        text = tty.getvalue()
        self.assertIsNone(re.search(r"\b0 second|\b1 seconds", text))
        lines, _ = console_view(text)
        counted = [s.rstrip() for s in lines if s.startswith("Keep holding")]
        self.assertEqual(counted, [bench.grip_words("count_one")] * 2)    # each hold, at done
        self.assertEqual([s for s in self.b.console.said if s[0].startswith("count")][-1],
                         ("count_one", 1))

    def test_F5_each_count_line_clean_on_a_console(self):
        tty = Tty()
        self.grip(setup=on_tty(tty))
        lines, states = console_view(tty.getvalue())
        shown = [s.rstrip() for s in states if "Keep holding" in s]
        self.assertGreaterEqual(len(shown), 30)
        counts = {bench.grip_count(n) for n in range(1, bench.GRIP_HOLD_S + 1)}
        self.assertEqual([s for s in shown if s not in counts], [])
        self.assertEqual([s.rstrip() for s in lines if s.rstrip() not in renderings()], [])

    def test_R129_part_2_not_held_after_part_1_pulled(self):
        script = [m for m in bench.FakeHand(None).script if m["axis"] == "y"]
        code, step = self.grip(script)
        self.assertTrue([c for c in self.calls("spring_raw") if c.args[1] == "y"])   # part 1 pulled
        self.assertEqual((step["stopped"], step["end"]), ("not held", "end_not_held"))
        self.assertEqual(self.said[-1], "The test did not see the stick held at the end, so it "
                                        "stopped. No pull is on the stick.")

    def test_R129_the_two_closing_lines_hold_in_either_part(self):
        self.assertEqual(bench.grip_words("end_full"), (
            "The test stopped this part before adding any pull, because it could not get a steady "
            "reading with the stick at the end. Let go of the stick."))
        for line in renderings():
            self.assertNotIn("Nothing was sent", line)
            if "before adding any pull" in line:
                self.assertIn("this part", line)


class Order(Grip):
    """Review T771's F2 and F4: `stop_all` first, the words after; step 8's own `stop_all`. Breaks:
    `_grip_halt` without its `stop_all` (M05), the except branch of `run` saying its line before its
    `stop_all`, step 8's `stop_all` taken out (M28)."""

    def timed(self, setup=None):
        """A setup keeping each line said with the effect calls made before it (`self.timed`)."""
        self.lines_at = []

        def wrapped(b, stick, fake):
            def say(text):
                self.said.append(text)
                self.lines_at.append((text, [c for c in fake.calls
                                             if c.method in EFFECT_CALLS and c.outcome == "ok"]))
            b.console.lines = say
            if setup is not None:
                setup(b, stick, fake)
        return wrapped

    def assert_stop_all_before_the_end_line(self, since):
        text, before = self.lines_at[-1]
        self.assertTrue(text in {bench.grip_words(k) for k in bench.GRIP_WORDS if k.startswith("end_")})
        self.assertEqual(before[-1].method, "stop_all", text)       # nothing sent after it
        self.assertGreaterEqual(before[-1].t, since)                # and it came with the stop

    def test_F2_a_stop_says_its_words_after_stop_all(self):
        def jump(clock, stick):
            clock.t += 0.3
        released = [dict(m) for m in bench.FakeHand(None).script]
        released[0]["until"] = {"phase": "C", "nth": 1, "after": 0.4}
        released_x = [dict(m) for m in bench.FakeHand(None).script]
        released_x[1]["until"] = {"phase": "A", "nth": 3, "after": 0.5}      # x's third A level
        cases = (("released", {"script": released}), ("released", {"script": released_x}),
                 ("away", {"knobs": {"sign": -1.0}}),
                 ("tripped", {"knobs": {"jump": (20.0, 5.0)}}),
                 ("stalled", {"setup": at_phase(self, "A", 3, 0.5, jump)}),
                 ("silence", {"setup": at_phase(self, "A", 2, 0.4, lambda clock, stick: setattr(
                     stick, "mute", [(clock(), clock() + 1.0)]))}),
                 ("life", {"knobs": {"keep_ms": 300}}))
        for word, kw in cases:
            with self.subTest(word):
                self.said = []
                kw = dict(kw, setup=self.timed(kw.get("setup")))
                code, step = self.grip(**kw)
                self.assertEqual(step["stopped"], word)
                since = self.hand.released[-1] if word == "released" else 0.0
                self.assert_stop_all_before_the_end_line(since)
                self.assertIn("spring_raw", [c.method for c in self.lines_at[-1][1]])

    def test_F2_a_base_error_in_a_hold_says_end_stopped_after_stop_all(self):
        def fail(b, stick, fake):
            fake.fail_on("spring_raw", after=12)
        code, step = self.grip(setup=self.timed(fail))
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(self.lines_at[-1][0], bench.grip_words("end_stopped"))
        self.assert_stop_all_before_the_end_line(0.0)

    def test_F4_step_8_stops_the_spring_before_the_off_after(self):
        code, step = self.grip()
        self.assertEqual(code, bench.EXIT_OK)
        for axis in ("y", "x"):
            log = [(p, t) for ax, p, t in self.b.grip_log if ax == axis]
            t_stop = next(t for p, t in log if p == "stop")
            t_off = next(t for p, t in log if p == "off" and t > t_stop)
            stops = [c for c in self.calls("stop_all") if t_stop <= c.t <= t_off]
            self.assertTrue(stops, axis)
            self.assertEqual([c for c in self.calls("spring_raw") if c.t > t_stop], [] if axis == "x"
                             else [c for c in self.calls("spring_raw") if c.args[1] == "x"])
            self.assertEqual([t for t, ax, _ in self.fake.held.log if ax == axis and t >= t_off],
                             [], axis)      # no spring live in the off after (B1 reads the base)


class Released(Grip):
    """Review T771's F3: "released" at 1 % of travel (GRIP_LEFT) off the held place, not before.
    Break: GRIP_LEFT 0.05 (M31); the stick 1.2 % off its place then holds on to the end."""

    def shifted(self, delta):
        """A setup: from 0.5 s into y's third level of phase A until its way back, every sample of
        the stick sits `delta` of travel nearer the center than the hand's place."""
        def setup(b, stick, fake):
            poll = stick.poll

            def wrapped():
                s = poll()
                hits = [p[2] for p in b.grip_log if p[0] == "y" and p[1] == "A"]
                t = b.clock()
                if s is None or len(hits) < 3 or t < hits[2] + 0.5 or \
                        self.phase_at("y", t) in ("back", "reach"):
                    return s
                return s[0], s[1], s[2] + delta         # y's hold is at -49.8 %: + is inward
            stick.poll = wrapped
        return setup

    def test_F3_one_point_two_percent_off_is_released_and_point_eight_is_not(self):
        code, step = self.grip(setup=self.shifted(0.012))
        self.assertEqual((step["stopped"], step["axes"][0]["stopped"]), ("released", "released"))
        self.assertLess(len([lv for lv in step["axes"][0]["levels"] if lv["phase"] == "A"]), 3)
        self.said = []
        code, step = self.grip(setup=self.shifted(0.008))
        self.assertEqual((code, step["stopped"], step["found"]), (bench.EXIT_OK, None, "32767"))


class Command(Tmp):
    def test_R125_the_fake_command_with_stdin_closed_prints_only_the_table(self):
        self.record("bench-scale.json", PASSED)
        out = self.tmp / "bench-g.json"
        p = subprocess.run([sys.executable, str(bench.ENTRY), "bench", "--step", "grip", "--fake",
                            "--out", str(out)], stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        lines = p.stdout.splitlines()
        self.assertEqual([s for s in lines if s not in renderings()], [])
        self.assertEqual(lines[-1], bench.grip_words("end_ok"))
        step = json.loads(out.read_text(encoding="utf-8"))["steps"]["grip"]
        j = subprocess.run([sys.executable, str(bench.ENTRY), "bench", "--judge", str(out)],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(j.returncode, 0)
        self.assertIn('grip: found %s, why "", passed' % step["found"], j.stdout)
        self.assertEqual(step["found"], "32767")


if __name__ == "__main__":
    unittest.main()
