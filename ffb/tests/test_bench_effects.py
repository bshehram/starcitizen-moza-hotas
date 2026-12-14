"""The bench's `effects` step (plan T693 section 13.7's last paragraph, R63, K5): the real governor at
`Governor(cap=7.5)` and master 10 on the bench's base, driven by a fixed script of invented Inputs
and presses, each effect alone and then the stacks, judged on the command log and the stick. Every
run here is --fake on the simulated clock; no test opens a device (the fence of scffb_testlib)."""
import json
import subprocess
import sys
import unittest
from unittest import mock

import scffb_testlib as tl  # noqa: F401  (the fence; puts ffb/ on sys.path)
from scffb import base, bench, effects, governor
from test_bench import PASSED, Tmp

ALONE = [s for s in bench.effects_scenes() if s.rule is None]
STACKS = [s for s in bench.effects_scenes() if s.rule is not None]


def scene(name):
    return next(s for s in bench.effects_scenes() if s.name == name)


class Step(Tmp):
    def run_effects(self, steps=("effects",)):
        self.record("bench-scale.json", PASSED)
        b = self.bench()
        code = b.run(list(steps))
        return code, self.result()

    def failed(self, result):
        return result["steps"]["effects"]["failed"]

    def test_R63_effects_passes_on_the_default_fake(self):
        code, r = self.run_effects()
        self.assertEqual(code, bench.EXIT_OK, self.failed(r))
        step = r["steps"]["effects"]
        self.assertEqual(step["failed"], [])
        self.assertEqual((step["cap"], step["master"], step["size"]), (7.5, 10.0, 7.0))
        rows = {row["name"]: row for row in step["rows"]}
        self.assertEqual(list(rows), [s.name for s in bench.effects_scenes()])
        for s in ALONE:
            self.assertEqual(set(rows[s.name]["plays"]), set(s.expect), s.name)
        self.assertEqual(len(STACKS), 5)            # 13.7's four and 13.10.7's fifth (K6)
        self.assertEqual(STACKS[0].on, ("boost", "gunfire"))
        for row in step["rows"]:
            self.assertTrue(row["back"]["back"])
            self.assertLessEqual(max(row["stick_pct"].values()), 3.0)

    def test_R63_effects_follows_response_and_carries_on(self):
        self.assertEqual(bench.STEPS[bench.STEPS.index("response") + 1], "effects")
        self.assertIn("effects", bench.CARRY_ON)
        with mock.patch.object(effects, "GUN_PERIOD_MS", 80):
            code, r = self.run_effects(("effects", "after"))
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertTrue(self.failed(r))
        self.assertIn("after", r["steps"])             # V6: a failed proof does not stop the run
        self.assertEqual(r["failed_steps"], ["effects"])

    def test_R63_every_send_at_most_7_5_and_each_alone_at_7(self):
        self.run_effects()
        sent = [c for c in self.calls() if c.method in ("periodic", "spring") and c.outcome == "ok"]
        self.assertTrue(sent)
        for c in sent:
            size = c.args[3]
            self.assertLessEqual(size, 7.5 if c.method == "periodic" else 2.5 + 1e-9, c)
            self.assertLessEqual(max(c.sums.values()), 7.5 + 1e-9, c)
        r = self.result()["steps"]["effects"]["rows"]
        for row in r:
            if row["name"] in [s.name for s in ALONE] and row["name"] not in ("thrust", "buffet"):
                sizes = {x[4] for x in row["log"] if x[1] == "periodic"}
                self.assertTrue(sizes <= {7.0}, (row["name"], sizes))

    def test_R63_fails_with_a_rank_swapped(self):
        with mock.patch.object(effects, "CADENCE", effects.BED):     # gunfire a bed beside boost
            _code, r = self.run_effects()
        words = self.failed(r)
        self.assertTrue(any(w.startswith("effects, stack boost gunfire:") for w in words), words)

    def test_R63_fails_with_a_slot_changed(self):
        with mock.patch.dict(effects.SLOT, {"hit": 16}):
            _code, r = self.run_effects()
        self.assertTrue(any(w.startswith("effects, hit: hit: slot") for w in self.failed(r)),
                        self.failed(r))

    def test_R63_fails_with_a_period_changed(self):
        with mock.patch.object(effects, "HIT_PERIOD_MS", 20):
            _code, r = self.run_effects()
        self.assertTrue(any(w.startswith("effects, hit: hit: slot") for w in self.failed(r)),
                        self.failed(r))

    def test_R63_fails_when_the_spring_is_not_lowered_before_the_kick(self):
        plan = governor.Governor._plan

        def not_lowered(gov, cap, fixed, shots, cont, springs):
            play, keep = plan(gov, cap, fixed, shots, cont, springs)
            for slot, (cmd, want) in springs.items():   # the spring keeps its own saturation
                keep[slot] = (cmd, min(want, cap))
            return play, keep
        with mock.patch.object(governor.Governor, "_plan", not_lowered):
            code, r = self.run_effects()
        words = self.failed(r)
        self.assertTrue(any(w.startswith("effects, stack kick spring: a base call failed")
                            for w in words), words)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertNotIn("failed_steps", r)                # a safety stop: the run stops
        y = [c for c in self.calls() if c.method in ("periodic", "spring") and c.outcome == "ok"]
        self.assertTrue(all(c.sums["y"] <= 7.5 + 1e-9 for c in y))     # nothing over was sent

    def test_R63_a_size_above_7_5_is_never_sent(self):
        with mock.patch.object(bench, "EFFECTS_MASTER", 20.0), \
                mock.patch.object(bench, "EFFECTS_CAP", 10.0):        # every size at 10 %
            code, r = self.run_effects()
        self.assertEqual(code, bench.EXIT_FAIL)
        words = self.failed(r)
        self.assertTrue(words and "over 7.5 %" in words[0], words)
        sent = [c for c in self.calls() if c.method == "periodic" and c.outcome == "ok"]
        self.assertTrue(all(c.args[3] <= 7.5 for c in sent), sent)     # thrust's ramp, then none
        row = r["steps"]["effects"]["rows"][-1]
        self.assertEqual(row["name"], "thrust")
        self.assertEqual(row["log"][-2][1:3], ["refused", 9])
        self.assertTrue(r["steps"]["effects"]["halt"])

    def test_F0_a_faulted_tick_stops_all_and_closes_the_base(self):
        self.record("bench-scale.json", PASSED)
        b = self.bench()
        b.open()
        b.rest()
        fb = self.bases[-1]
        fb.fail_on("periodic", base.BaseFault, after=3, times=1)
        step = b.step_effects()
        self.assertTrue(step["halt"])
        self.assertIn("a base call failed", step["failed"][0])
        self.assertIsNone(b.base)                                   # closed by the step
        methods = [c.method for c in fb.calls]
        raised = methods.index("periodic", [i for i, c in enumerate(fb.calls)
                                            if c.outcome == "raised"][0])
        self.assertIn("stop_all", methods[raised:])
        self.assertEqual(methods[-1], "close")
        self.assertFalse(fb.opened)

    def test_R63_the_stick_rule_can_fail(self):
        with mock.patch.object(bench, "EFFECTS_TRAVEL", 0.001):
            _code, r = self.run_effects()
        self.assertTrue(any("the stick went" in w for w in self.failed(r)))

    def test_R63_step_effects_fake_command_exits_0(self):
        self.record("bench-scale.json", PASSED)
        out = self.tmp / "bench-cli.json"
        p = subprocess.run([sys.executable, str(bench.ENTRY), "bench", "--step", "effects",
                            "--fake", "--out", str(out)], capture_output=True, text=True,
                           timeout=300)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        step = json.loads(out.read_text(encoding="utf-8"))["steps"]["effects"]
        self.assertEqual(step["failed"], [])


def log_kick(stop_spring=True, spring_after=False, back_ms=150.0):
    """A made command log of the kick's stack around a kick at 1000 ms."""
    log = [[900.0, "spring", 8, "y", 2.5, None, 500, None, 10.0, "g_force"],
           [900.0, "periodic", 12, "y", 5.0, 100, 500, "square", None, "gunfire"],
           [1000.0, "stop", 12]]
    if stop_spring and not spring_after:
        log.append([1000.0, "stop", 8])
    log.append([1000.0, "periodic", 5, "y", 7.0, 60, 60, "square", None, "countermeasure DECOY"])
    if spring_after:
        log.append([1000.0, "stop", 8])
    log += [[1000.0 + back_ms, "spring", 8, "y", 2.5, None, 500, None, 2.0, "g_force"],
            [1000.0 + back_ms, "periodic", 12, "y", 5.0, 100, 500, "square", None, "gunfire"]]
    return log


class Rules(unittest.TestCase):
    """The stack rules read the command log alone, so each can fail without a run."""

    def test_the_kick_rule_passes_a_right_log(self):
        self.assertEqual(bench.effects_check(scene("stack kick spring"), log_kick()), [])

    def test_the_kick_rule_fails_with_the_spring_left_at_its_size(self):
        words = bench.effects_check(scene("stack kick spring"), log_kick(stop_spring=False))
        self.assertEqual(words, ["stack kick spring: slot 8 was not stopped or lowered before the "
                                 "countermeasure DECOY"])

    def test_the_kick_rule_fails_with_the_spring_stopped_after_the_kick(self):
        words = bench.effects_check(scene("stack kick spring"), log_kick(spring_after=True))
        self.assertIn("slot 8 was not stopped", words[0])

    def test_the_kick_rule_fails_when_not_back_within_100_ms(self):
        words = bench.effects_check(scene("stack kick spring"), log_kick(back_ms=161.0))
        self.assertEqual(len(words), 2)
        self.assertTrue(all("not back within 100 ms" in w for w in words), words)

    def test_an_alone_scene_fails_on_a_play_it_does_not_name(self):
        log = [[600.0, "periodic", 10, "x", 7.0, 40, 80, "square", None, "hit"],
               [700.0, "periodic", 5, "y", 7.0, 60, 60, "square", None, "countermeasure DECOY"]]
        words = bench.effects_check(scene("hit"), log)
        self.assertEqual(words, ["countermeasure DECOY played in the hit scene, at 700.0 ms"])

    def test_an_alone_scene_fails_on_a_size_not_7(self):
        log = [[600.0, "periodic", 10, "x", 6.0, 40, 80, "square", None, "hit"]]
        self.assertEqual(bench.effects_check(scene("hit"), log), ["hit: size 6.0, not 7.0"])

    def test_a_missing_play_fails(self):
        self.assertEqual(bench.effects_check(scene("hit"), []), ["hit did not play"])


if __name__ == "__main__":
    unittest.main()
