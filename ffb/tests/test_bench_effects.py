"""The bench's `effects` step (plan T693 section 13.7's last paragraph, R63, K5): the real governor
at `Governor(cap=5.0)` and master 15 on the bench's base (cap 7.5 until task T828, master 10 until
T823), driven by a fixed script of invented Inputs and presses, each effect alone and then the
stacks, judged on the command log and the stick. Every run here is --fake on the simulated clock; no
test opens a device (the fence of scffb_testlib)."""
import json
import subprocess
import sys
import unittest
from unittest import mock

import scffb_testlib as tl          # the fence; puts ffb/ on sys.path
from scffb import base, bench, effects, governor

SIZE = tl.SIZE                  # the plan's one size (13.4), the tests' own copy of it
from test_bench import PASSED, Tmp


def setUpModule():
    """The bench's tests run at a ceiling of 40 %, whatever the shipped one is: their figures were worked
    out by hand there. The bench at the shipped ceiling is test_bench_caps.py."""
    tl.module_at(40)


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
        # master 15 since T823, kept by T828 (the lead's rulings A and A2): the sizes of 30 play at
        # 4.5 (7.0 before), the spring still at 2.5; the step's own cap 5.0 since T828 (7.5 before)
        self.assertEqual((step["cap"], step["master"], step["size"]), (5.0, 100 * 4.5 / SIZE, 4.5))
        rows = {row["name"]: row for row in step["rows"]}
        self.assertEqual(list(rows), [s.name for s in bench.effects_scenes()])
        for s in ALONE:
            self.assertEqual(set(rows[s.name]["plays"]), set(s.expect), s.name)
        self.assertEqual(len(STACKS), 8)            # 13.7's four, 13.10.7's fifth (K6), 13.16's three
        self.assertEqual(STACKS[0].on, ("boost", "gunfire"))
        for row in step["rows"]:
            self.assertTrue(row["back"]["back"])
            self.assertLessEqual(max(row["stick_pct"].values()), 3.0)
            self.assertEqual(bench._cue_overlaps(row["log"]), [], row["name"])

    def test_R63_effects_follows_response_and_carries_on(self):
        self.assertEqual(bench.STEPS[bench.STEPS.index("response") + 1], "effects")
        self.assertIn("effects", bench.CARRY_ON)
        with mock.patch.object(effects, "GUN_PERIOD_MS", 80):
            code, r = self.run_effects(("effects", "after"))
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertTrue(self.failed(r))
        self.assertIn("after", r["steps"])             # V6: a failed proof does not stop the run
        self.assertEqual(r["failed_steps"], ["effects"])

    def test_R63_every_send_at_most_7_5_and_each_alone_at_4_5(self):
        self.run_effects()
        sent = [c for c in self.calls() if c.method in ("periodic", "spring") and c.outcome == "ok"]
        self.assertTrue(sent)
        for c in sent:
            size = c.args[3]
            self.assertLessEqual(size, 7.5 if c.method == "periodic" else 2.5 + 1e-9, c)
            self.assertLessEqual(max(c.sums.values()), 5.0 + 1e-9, c)     # the step's cap since T828
        r = self.result()["steps"]["effects"]["rows"]
        for row in r:
            if row["name"] in [s.name for s in ALONE] and row["name"] not in ("thrust", "buffet",
                                                                               "tunnel"):
                sizes = {x[4] for x in row["log"] if x[1] == "periodic"}
                self.assertTrue(sizes <= {4.5}, (row["name"], sizes))     # 30 x master 15 %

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
        self.assertTrue(all(c.sums["y"] <= 5.0 + 1e-9 for c in y))     # nothing over was sent

    def test_R63_a_size_above_7_5_is_never_sent(self):
        with mock.patch.object(bench, "EFFECTS_MASTER", 100.0 * 10 / SIZE), \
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
           [900.0, "periodic", 12, "y", 2.5, 100, 500, "square", None, "gunfire"],
           [1000.0, "stop", 12]]
    if stop_spring and not spring_after:
        log.append([1000.0, "stop", 8])
    log.append([1000.0, "periodic", 5, "y", 4.5, 60, 60, "square", None, "countermeasure DECOY"])
    if spring_after:
        log.append([1000.0, "stop", 8])
    log += [[1000.0 + back_ms, "spring", 8, "y", 2.5, None, 500, None, 2.0, "g_force"],
            [1000.0 + back_ms, "periodic", 12, "y", 2.5, 100, 500, "square", None, "gunfire"]]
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
        log = [[600.0, "periodic", 10, "x", 4.5, 40, 80, "square", None, "hit"],
               [700.0, "periodic", 5, "y", 4.5, 60, 60, "square", None, "countermeasure DECOY"]]
        words = bench.effects_check(scene("hit"), log)
        self.assertEqual(words, ["countermeasure DECOY played in the hit scene, at 700.0 ms"])

    def test_an_alone_scene_fails_on_a_size_not_4_5(self):
        log = [[600.0, "periodic", 10, "x", 4.0, 40, 80, "square", None, "hit"]]
        self.assertEqual(bench.effects_check(scene("hit"), log), ["hit: size 4.0, not 4.5"])

    def test_a_missing_play_fails(self):
        self.assertEqual(bench.effects_check(scene("hit"), []), ["hit did not play"])


def log_zap(stops_after=False, back_ms=90.0, laser=2.5, zap=True):
    """A made command log of the fifth stack (13.10.7, K6) around a module zap at 1000 ms: the laser
    (18) and thrust (9) sharing x, both stopped before the zap in its tick, back `back_ms` after."""
    beds = [[900.0, "periodic", 18, "x", laser, 25, 500, "sine", None, "laser"],
            [900.0, "periodic", 9, "x", 2.5, 28, 500, "sine", None, "thrust"]]
    stops = [[1000.0, "stop", 18], [1000.0, "stop", 9]]
    send = [[1000.0, "periodic", 20, "x", 4.5, 30, 90, "square", None, "module"]] if zap else []
    back = [[1000.0 + back_ms, "periodic", 18, "x", 2.5, 25, 500, "sine", None, "laser"],
            [1000.0 + back_ms, "periodic", 9, "x", 2.5, 28, 500, "sine", None, "thrust"]]
    return beds + (send + stops if stops_after else stops + send) + back


class FifthStack(unittest.TestCase):
    """13.10.7's fifth stack (K6, R71): the zap first, both hums back within 100 ms of its end."""

    def check(self, log):
        return bench.effects_check(scene("stack laser thrust module"), log)

    def test_a_right_log_passes(self):
        self.assertEqual(scene("stack laser thrust module").rule, "zap over hums")
        self.assertEqual(self.check(log_zap()), [])

    def test_the_zap_sent_before_the_beds_are_stopped_fails(self):
        self.assertEqual(self.check(log_zap(stops_after=True)),
                         ["stack laser thrust module: slot 18 was not stopped or lowered before "
                          "the module", "stack laser thrust module: slot 9 was not stopped or "
                          "lowered before the module"])

    def test_the_beds_back_late_fail(self):
        words = self.check(log_zap(back_ms=191.0))          # the zap's 90 ms and 101 more
        self.assertEqual(len(words), 2)
        self.assertTrue(all("not back within 100 ms of the module's end" in w for w in words), words)

    def test_no_zap_and_beds_not_sharing_fail(self):
        self.assertEqual(self.check(log_zap(zap=False)),
                         ["stack laser thrust module: the module did not play"])
        self.assertIn("did not share the cap", self.check(log_zap(laser=4.0))[0])


class MiningAndSalvage(Tmp):
    """R71: the six of 13.10.4 in `effects` (each alone, knob on 4 or 5) and in the fifth stack."""
    run_effects, failed = Step.run_effects, Step.failed

    def test_R71_the_six_alone_and_the_fifth_stack(self):
        names = [s.name for s in bench.effects_scenes()]
        for name in ("laser", "module", "tool_mode", "jettison", "beam", "tractor",
                     "stack laser thrust module"):
            self.assertIn(name, names)
        self.assertEqual({scene(n).knob for n in ("laser", "module", "tool_mode", "jettison")},
                         {20})                                 # the knob's detent 4: Mining
        self.assertEqual({scene(n).knob for n in ("beam", "tractor")}, {21})     # 5: Salvage

    def test_R71_periodic_and_bursts_play_the_six_at_their_bench_size(self):
        want = {"laser rest": ("sine", "x", SIZE, 60, 500), "laser full": ("sine", "x", SIZE, 25, 500),
                "beam scrape": ("sine", "x", SIZE, 35, 500),
                "beam field": ("sine", "x", SIZE, 90, 500),
                "module": ("square", "x", SIZE, 30, 90), "tool mode": ("square", "y", SIZE, 40, 40),
                "jettison": ("square", "y", SIZE, 100, 200),
                "tractor throw": ("square", "x", SIZE, 80, 160)}
        # at test_10's gap two of 13.16.4's cues do not show on the fake (test_10 says why)
        # (the switch's 20 ms is under SHORT_BURST_MS: played three times since plan 13.20 BR3)
        short = {0.022: ["the air edge burst does not show in the torque reading",
                         "the switch burst does not show in the torque reading (3 plays)"]}
        for read_s in (0.0, 0.0177, 0.022):       # every read, the base's gap, test_10's gap
            self.record("bench-g.json", PASSED)
            b = self.bench(read_s=read_s)
            b.run(("periodic", "bursts"))
            r = self.result()["steps"]
            self.assertEqual(r["periodic"]["failed"] + r["bursts"]["failed"],
                             short.get(read_s, []), (read_s, self.said))
            rows = {x["name"]: x for s in ("periodic", "bursts") for x in r[s]["rows"]}
            self.assertEqual({k: (rows[k]["wave"], rows[k]["axis"], rows[k]["size"],
                                  rows[k]["period_ms"], rows[k]["duration_ms"]) for k in want}, want)
            self.assertEqual({rows[k]["bench_size"] for k in want}, {7.5})
            self.assertTrue(all(rows[k]["failed"] == [] for k in want), read_s)
            if read_s:                    # 3 flips read every 17.7 or 22 ms: not judged (V5 bound)
                for k in ("jettison", "tractor throw"):
                    self.assertTrue(rows[k]["period_check"].startswith("not resolvable: a read "
                                                                       "every"), rows[k])
            else:
                self.assertEqual({rows[k]["period_check"] for k in want if k != "tool mode"},
                                 {"ok"})

    def test_R71_fails_with_the_lasers_axis_changed(self):
        real = effects._bed

        def on_y(effect, wave, axis, *a, **kw):
            return real(effect, wave, "y" if effect == "laser" else axis, *a, **kw)
        with mock.patch.object(effects, "_bed", on_y):
            _code, r = self.run_effects()
        words = self.failed(r)
        self.assertTrue(any(w.startswith("effects, laser: laser: slot") for w in words), words)

    def test_R71_fails_with_the_modules_period_changed(self):
        with mock.patch.object(effects, "MODULE_PERIOD_MS", 45):
            _code, r = self.run_effects()
        words = self.failed(r)
        self.assertTrue(any(w.startswith("effects, module: module: slot") for w in words), words)

    def test_R71_a_new_effect_above_7_5_is_never_sent(self):
        # the laser's size raised to 80: at master 10 it would be 8.0; the governor's cap and the
        # bench's guard keep every send at or under 7.5, and the scene fails on its size
        with mock.patch.object(effects, "LASER_PCT", 80.0):
            code, r = self.run_effects()
        self.assertEqual(code, bench.EXIT_FAIL)
        sent = [c for c in self.calls() if c.method == "periodic" and c.outcome == "ok"]
        self.assertTrue(sent)
        self.assertTrue(all(c.args[3] <= 7.5 + 1e-9 for c in sent), sent)
        self.assertTrue(any(w.startswith("effects, laser:") for w in self.failed(r)),
                        self.failed(r))


CUE_SCENES = ("tunnel", "proximity", "ground_rush", "autopilot", "shields", "master_mode", "power",
              "air_edge", "liftoff", "boost_ready", "ping", "switch", "fuel", "touchdown firm",
              "touchdown hard")
NEW_STACKS = ("stack cue boost spring", "stack rush gunfire", "stack tunnel thrust")


def cue_shape(why):
    """A cue's (wave, axis, size, period, length) as effects.py defines it, read by name."""
    _effect, _priority, axis, wave, period, length = effects.CUES[why]
    return (wave, axis, effects.CUE_PCT, period, length)


class WiderSet(Tmp):
    """RW8 (plan 13.16.7), the bench's part (stage E7c): `periodic` and `bursts` play each of
    13.16.4 at its bench size, and `effects` fires each of the thirteen alone and in 13.16's three
    stacks through the real governor at a cap of 5.0 and master 15 (7.5 and 10 at first), failing
    when one's slot, axis or period is changed in effects.py, when the ground rush leaves slot 12
    and when two cues overlap on slot 24. Every shape here is read from effects.py by name."""
    run_effects, failed = Step.run_effects, Step.failed

    def test_RW8_the_thirteen_alone_and_three_stacks_pass(self):
        names = [s.name for s in bench.effects_scenes()]
        self.assertEqual(names[20:35], list(CUE_SCENES))      # after 13.4's 14 and 13.10.4's 6
        self.assertEqual(tuple(s.name for s in STACKS[5:]), NEW_STACKS)
        code, r = self.run_effects()
        self.assertEqual(code, bench.EXIT_OK, self.failed(r))
        rows = {row["name"]: row for row in r["steps"]["effects"]["rows"]}
        for name in CUE_SCENES:
            self.assertEqual(set(rows[name]["plays"]), set(scene(name).expect), name)
        for why, n in (("tunnel entry", 1), ("tunnel exit", 1)):
            self.assertEqual(rows["tunnel"]["plays"][why], n)
        bed = [x for x in rows["tunnel"]["log"] if x[1] == "periodic" and x[9] == "tunnel"]
        self.assertEqual({(x[2], x[3], x[5], x[7]) for x in bed},
                         {(effects.SLOT["thrust"], "x", effects.TUNNEL_PERIOD_MS, "sine")})
        self.assertEqual(max(x[4] for x in bed), 4.5)     # the made G passes TUNNEL_G_FULL
        exit_ = [x for x in rows["tunnel"]["log"] if x[1] == "periodic" and x[9] == "tunnel exit"]
        self.assertGreaterEqual(exit_[0][0], (bench.EFFECTS_START_S
                                              + effects.TUNNEL_EXIT_AFTER_S) * 1000.0)
        rush = [x for x in rows["ground_rush"]["log"] if x[1] == "periodic"]
        self.assertEqual({(x[2], x[3], x[4], x[5], x[7]) for x in rush},
                         {(effects.SLOT["gunfire"], "y", 4.5, effects.RUSH_PERIOD_MS, "square")})
        for name in CUE_SCENES[3:13]:                 # every cue at 4.5 on slot 24, its own shape
            for x in [x for x in rows[name]["log"] if x[1] == "periodic"]:
                self.assertEqual((x[2], x[4]), (effects.CUE_SLOT, 4.5), (name, x))
                self.assertEqual((x[7], x[3], x[5], x[6]),
                                 tuple(cue_shape(x[9])[i] for i in (0, 1, 3, 4)), (name, x))
        for name in NEW_STACKS:
            self.assertEqual(rows[name]["failed"], [], name)
        self.assertEqual(rows["stack rush gunfire"]["plays"].keys(), {"gunfire", "ground rush"})
        sent = [c for c in self.calls() if c.method == "periodic" and c.outcome == "ok"]
        self.assertTrue(all(c.args[3] <= 7.5 for c in sent))

    def test_RW8_periodic_and_bursts_play_the_thirteen_at_their_bench_size(self):
        e = effects
        firm, hard = ({s[3]: s for s in e.TD_SHAPES}[w] for w in ("touchdown firm",
                                                                  "touchdown hard"))
        want = {"tunnel": ("sine", "x", e.TUNNEL_PCT, e.TUNNEL_PERIOD_MS, 500),
                "ground rush": ("square", "y", e.RUSH_PCT, e.RUSH_PERIOD_MS, 500),
                "switch": cue_shape("lights"), "fuel": cue_shape("fuel quarter"),
                "touchdown firm": ("square", "y", e.TD_PCT[1], firm[1], firm[2]),
                "touchdown hard": ("square", "y", e.TD_PCT[1], hard[1], hard[2])}
        want.update({w: cue_shape(w) for w in (
            "tunnel entry", "tunnel exit", "proximity", "proximity major", "autopilot", "shields up",
            "shields down", "to nav", "to scm", "power on", "air edge", "liftoff", "boost ready",
            "ping")})
        self.assertEqual(len(want), 20)
        self.assertEqual(list(bench.service_cues()), [              # 13.16.4's table's order
            "tunnel entry", "tunnel exit", "proximity", "proximity major", "autopilot",
            "shields up", "shields down", "to nav", "to scm", "power on", "air edge", "liftoff",
            "boost ready", "ping", "switch", "fuel", "touchdown firm", "touchdown hard"])
        for read_s in (0.0, 0.0177):              # every read, and the real base's gap
            self.record("bench-g.json", PASSED)
            b = self.bench(read_s=read_s)
            self.assertEqual(b.run(("periodic", "bursts")), bench.EXIT_OK, (read_s, self.said))
            r = self.result()["steps"]
            rows = {x["name"]: x for s in ("periodic", "bursts") for x in r[s]["rows"]}
            self.assertEqual({k: (rows[k]["wave"], rows[k]["axis"], rows[k]["size"],
                                  rows[k]["period_ms"], rows[k]["duration_ms"]) for k in want}, want)
            self.assertEqual({rows[k]["bench_size"] for k in want}, {7.5})
            self.assertEqual({rows[k]["size"] for k in want}, {SIZE})
            self.assertTrue(all(rows[k]["failed"] == [] and rows[k]["return"]["back"]
                                for k in want), read_s)
        # read at the call: a shape changed in effects.py is the one played
        moved = effects.CUES["power on"][:4] + (effects.CUES["power on"][4] + 20,
                                                effects.CUES["power on"][5])
        with mock.patch.dict(effects.CUES, {"power on": moved}):
            self.assertEqual(bench.service_bursts()["power on"][3], moved[4])
        # two `why`s of one effect that differ in shape each get a play of their own
        tenth = effects.CUES["fuel tenth"][:4] + (effects.CUES["fuel tenth"][4] - 50,
                                                  effects.CUES["fuel tenth"][5])
        with mock.patch.dict(effects.CUES, {"fuel tenth": tenth}):
            got = bench.service_cues()
        self.assertNotIn("fuel", got)
        self.assertEqual((got["fuel quarter"], got["fuel tenth"][3]),
                         (cue_shape("fuel quarter"), tenth[4]))

    def test_RW8_fails_with_a_cues_slot_axis_or_period_changed(self):
        with mock.patch.object(effects, "CUE_SLOT", 23):
            _code, r = self.run_effects()
        words = self.failed(r)
        self.assertTrue(any(w.startswith("effects, power: power on: slot") for w in words), words)
        c = effects.CUES["shields up"]
        on_y = c[:2] + ("y" if c[2] == "x" else "x",) + c[3:]
        with mock.patch.dict(effects.CUES, {"shields up": on_y}):
            _code, r = self.run_effects()
        self.assertTrue(any(w.startswith("effects, shields: shields up: slot")
                            for w in self.failed(r)), self.failed(r))
        with mock.patch.object(effects, "TUNNEL_PERIOD_MS", effects.TUNNEL_PERIOD_MS + 5):
            code, r = self.run_effects()
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertTrue(any(w.startswith("effects, tunnel: tunnel: slot") for w in self.failed(r)),
                        self.failed(r))

    def test_RW8_fails_when_the_ground_rush_leaves_slot_12(self):
        real = effects.ground_rush

        def elsewhere(*a, **kw):
            cmd = real(*a, **kw)
            return None if cmd is None else cmd._replace(slot=effects.SLOT["missile_warning"])
        with mock.patch.object(effects, "ground_rush", elsewhere):
            _code, r = self.run_effects()
        words = self.failed(r)
        self.assertTrue(any(w.startswith("effects, ground_rush: ground rush: slot") for w in words),
                        words)
        self.assertTrue(any(w.startswith("effects, stack rush gunfire: stack rush gunfire: the "
                                         "ground rush did not take slot 12") for w in words), words)

    def test_R100_the_bench_table_holds_round_1s_four_shapes(self):
        """Plan 13.20.5 R100: EFFECT_SPEC's five rows as effects.CUES (SH1 to SH4) and the
        bench's play lists (`service_cues`) the same."""
        for why in ("tunnel exit", "power on", "ping", "fuel quarter", "fuel tenth"):
            effect, _p, axis, wave, period, length = effects.CUES[why]
            self.assertEqual(bench.EFFECT_SPEC[why], (effect, 24, axis, wave, period, length,
                                                      "fixed"), why)
        self.assertEqual(bench.EFFECT_SPEC["tunnel exit"][4:6], (120, 120))
        self.assertEqual(bench.EFFECT_SPEC["power on"][4:6], (100, 400))
        self.assertEqual(bench.EFFECT_SPEC["ping"][4:6], (100, 100))
        self.assertEqual(bench.EFFECT_SPEC["fuel quarter"][4:6], (120, 360))
        self.assertEqual(bench.EFFECT_SPEC["fuel tenth"][4:6], (120, 360))
        cues = bench.service_cues()
        self.assertEqual(cues["tunnel exit"][3:], (120, 120))
        self.assertEqual(cues["power on"][3:], (100, 400))
        self.assertEqual(cues["ping"][3:], (100, 100))
        self.assertEqual(cues["fuel"][3:], (120, 360))

    def test_R100_a_row_left_at_its_old_shape_fails_its_scene(self):
        """The fake `effects` step judges every send against EFFECT_SPEC: with the five rows at
        their shapes before round 1, the tunnel, power, ping and fuel scenes each fail on theirs."""
        old = {"tunnel exit": ("tunnel", 24, "y", "square", 150, 150, "fixed"),
               "power on": ("power", 24, "y", "sine", 150, 450, "fixed"),
               "ping": ("ping", 24, "x", "sine", 200, 400, "fixed"),
               "fuel quarter": ("fuel", 24, "y", "square", 200, 400, "fixed"),
               "fuel tenth": ("fuel", 24, "y", "square", 200, 400, "fixed")}
        with mock.patch.dict(bench.EFFECT_SPEC, old):
            code, r = self.run_effects()
        self.assertEqual(code, bench.EXIT_FAIL)
        words = self.failed(r)
        for scene, why in (("tunnel", "tunnel exit"), ("power", "power on"), ("ping", "ping"),
                           ("fuel", "fuel quarter")):
            self.assertTrue(any(w.startswith("effects, %s: %s: " % (scene, why)) for w in words),
                            (scene, words))

    def test_RW8_fails_when_two_cues_overlap_on_slot_24(self):
        on = bench.EFFECTS_START_S
        # power on (y, 400 ms), then shields up (x) one tick later: on the other axis the
        # governor has room for it, so only the chooser's `cue_busy` keeps slot 24 to one cue
        close = bench.EffectsScene("two cues", ("power", "shields"), 1.4,
                                   lambda t: {"power_powerplants": t >= on - 1e-9,
                                              "warn_shld": "MAJOR_ON" if t < on + 0.05 - 1e-9
                                              else "NOMINAL"},
                                   expect=("power on", "shields up"))
        self.record("bench-scale.json", PASSED)

        def step_of(scenes):
            b = self.bench()
            b.open()
            b.rest()
            return b.step_effects(scenes)
        step = step_of([close])                        # the real chooser: shields up is dropped
        self.assertEqual(step["failed"], ["effects, two cues: shields up did not play"])
        real = effects.choose

        def never_busy(state, *a, **kw):
            state.cue_busy = 0.0
            return real(state, *a, **kw)
        with mock.patch.object(effects, "choose", never_busy):
            step = step_of([close])
        self.assertEqual(len(step["failed"]), 1, step["failed"])
        self.assertRegex(step["failed"][0], r"^effects, two cues: shields up at \d+\.\d ms started "
                                            r"inside power on \(\d+\.\d ms for 400 ms\) on slot 24$")
        with mock.patch.object(effects, "choose", never_busy):
            _code, r = self.run_effects()          # the script itself: its cues are spaced out
        self.assertFalse([w for w in self.failed(r) if "started inside" in w], self.failed(r))


def log_tunnel(thrust_inside=False, bed_at=1100.0, back_ms=50.0, stop=True):
    """A made log of 13.16's tunnel stack around an opening at 600 ms and a close at 2700 ms."""
    log = [[0.0, "periodic", 9, "x", 4.5, 28, 500, "sine", None, "thrust"],
           [500.0, "periodic", 9, "x", 4.5, 28, 500, "sine", None, "thrust"]]
    log += [[600.0, "stop", 9]] if stop else []
    log += [[600.0, "periodic", 24, "y", 4.5, 120, 240, "square", None, "tunnel entry"],
            [bed_at, "periodic", 9, "x", 2.0, 65, 500, "sine", None, "tunnel"]]
    log += [[1800.0, "periodic", 9, "x", 4.5, 28, 500, "sine", None, "thrust"]] \
        if thrust_inside else []
    log += [[2700.0 + back_ms, "periodic", 9, "x", 1.0, 28, 500, "sine", None, "thrust"]]
    return log


def log_rush(gun_inside=False, back_ms=0.0, rush_slot=12):
    """A made log of the rush stack: gunfire from 600 ms, the alarm at 1150, its clear at 2400."""
    gun = lambda t: [t, "periodic", 12, "y", 4.5, 100, 500, "square", None, "gunfire"]  # noqa
    rush = lambda t: [t, "periodic", rush_slot, "y", 4.5, 35, 500, "square", None,  # noqa
                      "ground rush"]
    return [gun(600.0), rush(1150.0)] + ([gun(1500.0)] if gun_inside else []) + \
        [rush(1650.0), gun(2400.0 + back_ms)]


class WiderSetRules(unittest.TestCase):
    """13.16's stack rules and the slot-24 rule read the command log alone, so each can fail
    without a run. The made logs' times are the scenes' own (`_rush_times`, `_tunnel_times`) at
    effects.py's thresholds of this commit; each test first checks that they still are."""

    def setUp(self):
        _s, _a, on, clear = bench._rush_times()
        if (round(on * 1000.0), round(clear * 1000.0), round(bench._tunnel_times(True)[1] * 1000.0),
                effects.TUNNEL_ARM_S) != (1100, 2400, 2700, 0.5):
            self.skipTest("effects.py's thresholds moved: the made logs' times are stale")

    def test_the_tunnel_rule(self):
        check = lambda log: bench.effects_check(scene("stack tunnel thrust"), log)  # noqa: E731
        self.assertEqual(check(log_tunnel()), [])
        self.assertEqual(check(log_tunnel(thrust_inside=True)),
                         ["stack tunnel thrust: thrust sent inside the tunnel (at 1800.0 ms)"])
        self.assertIn("the bed did not start within 100 ms of 1100.0 ms",
                      check(log_tunnel(bed_at=1300.0))[0])
        self.assertIn("thrust not back on slot 9 within 100 ms of the close",
                      check(log_tunnel(back_ms=101.0))[0])
        self.assertEqual(check(log_tunnel(stop=False)),
                         ["stack tunnel thrust: slot 9 was not stopped at the opening"])

    def test_the_rush_rule(self):
        check = lambda log: bench.effects_check(scene("stack rush gunfire"), log)  # noqa: E731
        self.assertEqual(check(log_rush()), [])
        self.assertEqual(check(log_rush(gun_inside=True)),
                         ["stack rush gunfire: gunfire sent on slot 12 while the alarm held it "
                          "(at 1500.0 ms)"])
        self.assertIn("gunfire not back on slot 12 within 100 ms", check(log_rush(back_ms=101.0))[0])
        self.assertIn("the ground rush did not take slot 12", " ".join(check(log_rush(rush_slot=11))))

    def test_the_cue_rule(self):
        check = lambda log: bench.effects_check(scene("stack cue boost spring"), log)  # noqa
        before = [[0.0, "spring", 8, "y", 2.5, None, 500, None, 10.0, "g_force"],
                  [0.0, "periodic", 1, "y", 2.5, 50, 500, "sine", None, "boost"]]
        cue = [[1200.0, "periodic", 24, "y", 4.5, 25, 100, "square", None, "to scm"]]
        after = [[1350.0, "spring", 8, "y", 2.5, None, 500, None, 10.0, "g_force"],
                 [1350.0, "periodic", 1, "y", 2.5, 50, 500, "sine", None, "boost"]]
        stops = [[1200.0, "stop", 1], [1200.0, "spring", 8, "y", 0.5, None, 500, None, 10.0,
                                       "g_force"]]
        self.assertEqual(check(before + stops + cue + after), [])
        self.assertEqual(check(before + stops[1:] + cue + after),
                         ["stack cue boost spring: slot 1 was not stopped or lowered before the "
                          "to scm"])
        self.assertEqual(check(stops + cue + after),
                         ["stack cue boost spring: g_force was not live on slot 8 before the cue",
                          "stack cue boost spring: boost was not live on slot 1 before the cue"])

    def test_two_cues_overlapping_on_slot_24_fail_in_any_scene(self):
        # power on as plan 13.20 SH2 left it (y, sine, 100 ms, 400 ms)
        log = [[600.0, "periodic", 24, "y", 4.5, 100, 400, "sine", None, "power on"],
               [950.0, "periodic", 24, "y", 4.5, 20, 20, "sine", None, "lights"]]
        words = bench.effects_check(scene("power"), log)
        self.assertIn("lights at 950.0 ms started inside power on (600.0 ms for 400 ms) on slot "
                      "24", words)
        self.assertEqual(bench._cue_overlaps([log[0], [1000.0] + log[1][1:]]), [])   # just after
        self.assertTrue(bench._cue_overlaps(
            [[0.0, "periodic", 24, "x", 4.5, 25, 100, "square", None, "x"],
             [50.0, "periodic", 24, "y", 4.5, 25, 100, "square", None, "y"]]))   # either axis


if __name__ == "__main__":
    unittest.main()
