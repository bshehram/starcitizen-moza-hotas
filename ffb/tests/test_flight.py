"""Tests of `scffb.py flight` (plan T693 section 13.9, R64): a made trace and effect log, read with
no device and no stream. Every value here is invented."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import scffb_testlib  # noqa: F401  (the tests' fence, and ffb/ on sys.path)
from scffb import flight

SCRIPT = str(scffb_testlib.FFB / "scffb.py")
STAMP = datetime(2026, 12, 14, 2, 0, 0, tzinfo=timezone.utc)
T0 = 1000.0                    # the trace's first `t` (the service's monotonic clock)
STEP = 0.0625                  # a snapshot every 62.5 ms
WALL_SKEW_S = 7.0              # the log's wall clock runs 7 s off the trace's: mono_ns decides

OLD_FIELDS = ("in_vehicle", "entity_changed", "vehicle_class", "landed", "gear", "vtol", "boost_engaged",
              "speed_mps", "vertical_speed_mps", "radar_altitude_m", "g_force", "decoys",
              "noise", "atmospheric_density")


def base_inputs():
    return {"in_vehicle": True, "entity_changed": False, "landed": False, "gear": "RETRACTED",
            "vtol": "RETRACTED", "boost_engaged": False, "speed_mps": 100.0,
            "vertical_speed_mps": 0.0, "radar_altitude_m": None, "g_force": 1.0, "decoys": 40,
            "noise": 5, "atmospheric_density": 0.0, "vehicle_class": "TEST_ship",
            "g_limit": 10.0, "boost_critical": False, "warn_hit": "NOMINAL",
            "warn_misl": "NOMINAL", "power_engines": True, "power_weapons": True,
            "weapons_ready": True, "master": "SCM", "jump": False}


TOOLS_OFF = {"laser": False, "beams": [], "power": None, "why": None}


def tools(why, laser=False, beams=()):
    return {"laser": laser, "beams": list(beams), "power": None, "why": why}


class Flight:
    """A made flight: `at(a, b, **values)` sets inputs (or `rig`, `fire_mode`, `load`, `q`,
    `state`) for every snapshot in [a, b) seconds from the start; `play(...)` adds an effect log
    line; `write()` writes both into a data folder."""

    def __init__(self, seconds=20.0, new=True):
        n = int(round(seconds / STEP))
        self.snaps = []
        for i in range(n):
            inputs = base_inputs()
            if not new:
                inputs = {k: inputs[k] for k in OLD_FIELDS}
            line = {"t": round(T0 + i * STEP, 4), "inputs": inputs, "state": "active",
                    "why": "", "flags": {}}
            if new:
                line.update({"rig": {"ab6_held": [], "ab6_pressed": [], "mtq_held": [],
                                     "mtq_pressed": [], "flaps": 0.2, "speedbrake": 0.0},
                             "fire_mode": "guns", "load": 0.1, "q": 0.0, "knob": 1,
                             "tools": dict(TOOLS_OFF)})
            self.snaps.append(line)
        self.sticks = []
        self.log = []

    def at(self, a, b, **values):
        for line in self.snaps:
            if a <= line["t"] - T0 < b:
                for k, v in values.items():
                    if k in ("rig", "fire_mode", "load", "q", "state", "knob", "tools"):
                        line[k] = v
                    else:
                        line["inputs"][k] = v
        return self

    def rig_at(self, a, b, **parts):
        """Set parts of `rig` (`ab6_pressed`, `mtq_held`, `flaps` ...) on every line in [a, b)."""
        for line in self.snaps:
            if a <= line["t"] - T0 < b:
                line["rig"] = dict(line["rig"], **parts)
        return self

    def press(self, s, button, device="ab6"):
        """A press on the line at `s` (one line: the presses since the line before)."""
        return self.rig_at(s, s + STEP / 2, **{device + "_pressed": [button]})

    def play(self, s, effect, why, duration_ms=100, event="start", wall_s=None):
        wall = STAMP + timedelta(seconds=(wall_s if wall_s is not None else s) + WALL_SKEW_S)
        self.log.append({"t": wall.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                         "mono_ns": int(round((T0 + s) * 1e9)), "effect": effect,
                         "event": event, "axis": None, "magnitude": 70.0,
                         "duration_ms": duration_ms if event == "start" else None,
                         "why": why if event == "start" else "", "dry": False})
        return self

    def end(self, s, effect):
        return self.play(s, effect, "", event="end")

    def stick(self, a, b, value, torque=None, step=0.05):
        """Stick lines every `step` in [a, b): value(t) -> (x, y)."""
        i = 0
        while a + i * step < b:
            t = a + i * step
            self.sticks.append({"t": round(T0 + t, 4), "stick": list(value(t)),
                                "torque": list(torque(t)) if torque else None})
            i += 1
        return self

    def write(self, data):
        (data / "trace").mkdir(parents=True, exist_ok=True)
        (data / "log").mkdir(parents=True, exist_ok=True)
        rows = sorted(self.snaps + self.sticks, key=lambda o: o["t"])
        trace = data / "trace" / ("trace-%s.jsonl" % STAMP.strftime("%Y%m%d-%H%M%S"))
        trace.write_text("".join(json.dumps(o) + "\n" for o in rows), encoding="utf-8")
        log = data / "log" / ("effects-%s.jsonl" % STAMP.strftime("%Y%m%d"))
        log.write_text("".join(json.dumps(o) + "\n" for o in self.log), encoding="utf-8")
        return trace


def clean_flight(**kw):
    """Boost 5 to 8 s (its kick logged under `boost`, which hides the bed's own start line), two
    hits at 10 and 14 s, each played 30 ms later."""
    f = Flight(**kw)
    f.at(5.0, 8.0, boost_engaged=True)
    f.at(10.0, 12.0, warn_hit="MAJOR_FLASHING").at(14.0, 15.0, warn_hit="MINOR_ON")
    f.play(5.03, "boost", "boost kick", 100).end(8.04, "boost")
    f.play(10.03, "hit", "hit", 80).play(14.03, "hit", "hit", 80)
    return f


class FlightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scffb-flight-"))
        self.data = self.tmp / "data"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def read(self, f, **kw):
        trace = f.write(self.data)
        lines = []
        code = flight.read_flight(trace, self.data, out=lines.append, **kw)
        return code, "\n".join(lines)

    def findings(self, text):
        part = text.split("by time (seconds from the trace's start):")
        return [] if len(part) < 2 else \
            [ln.split() for ln in part[1].split("\n\n")[0].splitlines() if ln.strip()]

    # --- R64 ----------------------------------------------------------------------------------
    def test_R64_a_clean_flight_exits_0(self):
        code, text = self.read(clean_flight())
        self.assertEqual(code, 0, text)
        self.assertIn("No false and no missing play", text)
        row = [ln for ln in text.splitlines() if ln.startswith("hit ")][0].split()
        self.assertEqual(row[1:6], ["2", "2", "0", "0", "0"])

    def test_R64_a_missing_hit_and_a_kick_with_no_boost_start_exit_1_and_are_named(self):
        f = clean_flight()
        f.log = [o for o in f.log if not (o["effect"] == "hit" and o["mono_ns"] > (T0 + 13) * 1e9)]
        f.play(16.0, "boost", "boost kick", 100)
        code, text = self.read(f)
        self.assertEqual(code, 1, text)
        found = self.findings(text)
        self.assertIn(["+14.000", "s", "missing", "hit"], [x[:4] for x in found])
        self.assertIn(["+16.000", "s", "false", "boost", "kick"], [x[:5] for x in found])
        self.assertEqual(len(found), 2, text)

    def test_R64_an_old_trace_exits_0_and_lists_what_it_cannot_judge(self):
        f = Flight(new=False)
        f.at(5.0, 8.0, boost_engaged=True).at(9.0, 20.0, gear="DEPLOYING")
        f.play(5.08, "boost", "boost", 500).end(8.04, "boost")
        f.play(9.03, "gear", "gear DEPLOYING", 100)
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertIn("Not judged: thrust, boost kick, gunfire, hit, missile launch, missile "
                      "warning, buffet, quantum spool, quantum exit, stiffness, engines on, "
                      "engines off, laser, module, tool mode, jettison, beam, tractor.", text)
        row = [ln for ln in text.splitlines() if ln.startswith("gear ")][0].split()
        self.assertEqual(row[1:6], ["1", "1", "0", "0", "0"])

    # --- the 150 ms ---------------------------------------------------------------------------
    def test_a_play_140_ms_late_matches_and_160_ms_late_is_missing_and_false(self):
        f = Flight().at(10.0, 11.0, warn_hit="MAJOR_ON").play(10.14, "hit", "hit", 80)
        self.assertEqual(self.read(f)[0], 0)
        f = Flight().at(10.0, 11.0, warn_hit="MAJOR_ON").play(10.16, "hit", "hit", 80)
        code, text = self.read(f)
        self.assertEqual(code, 1, text)
        self.assertEqual(sorted(x[2] for x in self.findings(text)), ["false", "missing"])

    def test_a_play_a_second_late_is_not_its_signals(self):
        f = Flight().at(10.0, 11.0, warn_hit="MAJOR_ON").play(11.0, "hit", "hit", 80)
        code, text = self.read(f)
        self.assertEqual(code, 1, text)
        self.assertEqual(len(self.findings(text)), 2)

    # --- the clock ----------------------------------------------------------------------------
    def test_plays_are_placed_by_mono_ns_not_by_wall_time(self):
        f = clean_flight()               # its wall clock is WALL_SKEW_S off the trace's
        self.assertEqual(self.read(f)[0], 0)

    def test_a_line_of_another_boot_with_the_same_monotonic_value_is_left_out(self):
        f = clean_flight().play(16.0, "hit", "hit", 80, wall_s=-3 * 3600.0)
        code, text = self.read(f)
        self.assertEqual(code, 0, text)

    # --- the stick and the torque -------------------------------------------------------------
    def test_the_stick_is_read_during_the_plays_and_in_the_second_before(self):
        def y(t):                       # still (2 %) inside 5.0 to 8.1 s, 40 % swings outside
            if 5.0 <= t < 8.1:
                return (0.5, 0.5 + (0.01 if int(t / 0.05) % 2 else -0.01))
            return (0.5, 0.5 + (0.2 if int(t / 0.05) % 2 else -0.2))
        f = clean_flight().stick(0.0, 20.0, y)
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        row = [ln for ln in text.splitlines() if ln.startswith("boost ")][0]
        self.assertIn("2.0 %, 2.0 %  ", row)
        self.assertTrue(row.rstrip().endswith("40.0 %"), row)
        sticks = flight.read_trace(f.write(self.data))[1]
        self.assertAlmostEqual(flight.peak_to_peak(sticks, T0 + 5.03, T0 + 8.04, "y"), 2.0)
        self.assertAlmostEqual(flight.peak_to_peak(sticks, T0 + 4.03, T0 + 5.03, "y",
                                                   closed=False), 40.0)
        self.assertIsNone(flight.peak_to_peak(sticks, T0 + 5.03, T0 + 8.04, "x") or None)

    def test_a_bed_over_10_s_gets_its_first_and_last_2_s_of_torque(self):
        f = Flight(seconds=20.0).at(2.0, 15.0, boost_engaged=True)
        f.play(2.03, "boost", "boost kick", 100).end(15.03, "boost")
        f.stick(0.0, 20.0, lambda t: (0.5, 0.5),
                torque=lambda t: (0.0, 0.3 if t < 10 else -0.2), step=0.2)
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        line = [ln for ln in text.splitlines() if "13.0 s" in ln][0]
        self.assertIn("first 0.3000", line)
        self.assertIn("last 0.2000", line)

    # --- the rules ----------------------------------------------------------------------------
    def test_outside_the_gate_a_signal_is_not_expected_and_a_play_is_false(self):
        f = Flight().at(10.0, 12.0, warn_hit="MAJOR_ON", state="ready")
        self.assertEqual(self.read(f)[0], 0)
        f.play(10.03, "hit", "hit", 80)
        self.assertEqual(self.read(f)[0], 1)

    def test_the_settle_window_holds_the_stream_one_shots(self):
        f = Flight().at(0.0, 0.3, gear="DEPLOYED")      # a change 0.3 s after the seat
        self.assertEqual(self.read(f)[0], 0)
        f = Flight().at(0.0, 0.6, gear="DEPLOYED")      # 0.6 s after: a thunk is due
        self.assertEqual(self.read(f)[0], 1)

    def test_a_signal_inside_the_gap_or_with_no_room_is_excused(self):
        f = Flight().at(10.0, 10.1, gear="DEPLOYING").at(10.1, 20.0, gear="DEPLOYED")
        f.play(10.03, "gear", "gear DEPLOYING", 100)
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertIn("gear gap at +10.125 s", text)
        f = Flight().at(10.0, 11.0, warn_hit="MAJOR_ON", rig={"ab6_held": [], "ab6_pressed": [2]},
                        fire_mode="missiles")
        f.at(10.0625, 11.0, rig={"ab6_held": [], "ab6_pressed": []})
        f.play(9.99, "missile_launch", "missile launch", 120)
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertIn("hit no room at +10.000 s", text)

    def test_a_short_spell_is_not_excused_by_a_higher_play_long_before_it(self):
        # a thrust spell of 0.25 s with no play, a hit (rank 0, on x) played 6 s before: missing
        # (the load lights the spring's spell too, which nothing ranks above)
        f = Flight().at(10.0, 11.0, warn_hit="MAJOR_ON").play(10.03, "hit", "hit", 80)
        f.at(16.0, 16.25, load=0.9)
        code, text = self.read(f)
        self.assertEqual(code, 1, text)
        self.assertEqual([x[:4] for x in self.findings(text)],
                         [["+16.000", "s", "missing", "stiffness"], ["+16.000", "s", "missing", "thrust"]])
        self.assertTrue(flight._covered([(15.9, 16.2)], 16.125, 16.125))
        self.assertFalse(flight._covered([(10.03, 10.11)], 16.125, 16.125))
        self.assertFalse(flight._covered([(1.0, 2.0), (3.0, 4.0)], 1.5, 3.5))

    def test_a_bed_squeezed_whole_by_a_cadence_is_excused(self):
        f = Flight().at(5.0, 8.0, boost_engaged=True, rig={"ab6_held": [1], "ab6_pressed": [1]})
        f.play(5.03, "gunfire", "gunfire", 500).end(8.04, "gunfire")
        f.play(5.03, "boost", "boost kick", 100)
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertIn("boost no room at +5.000 s", text)

    def test_gunfire_missile_launch_thrust_buffet_and_engines_follow_their_signals(self):
        f = Flight().at(2.0, 3.0, rig={"ab6_held": [1], "ab6_pressed": []})
        f.at(2.0, 3.0, weapons_ready=None)                       # not known: no gunfire
        f.at(4.0, 6.0, load=0.8).at(7.0, 9.0, q=30000.0)
        f.at(11.0, 20.0, power_engines=False)
        f.play(4.03, "thrust", "thrust", 500).end(6.03, "thrust")
        f.play(4.03, "stiffness", "g_force", 500).end(6.03, "stiffness")
        f.play(7.03, "buffet", "buffet", 500).end(9.03, "buffet")
        f.play(11.03, "engines", "engines off", 100)
        self.assertEqual(self.read(f)[0], 0)
        f.play(2.03, "gunfire", "gunfire", 500).end(3.03, "gunfire")
        code, text = self.read(f)
        self.assertEqual(code, 1, text)
        self.assertEqual([x[2:4] for x in self.findings(text)], [["false", "gunfire"]])

    def test_a_jump_spools_for_3_s_and_thumps_at_its_end_after_5_s(self):
        f = Flight(seconds=30.0).at(2.0, 14.0, jump=True).at(20.0, 24.0, jump=True)
        f.at(8.0, 8.3, jump=None)                       # not known 0.3 s: the spell goes on
        f.play(2.03, "quantum", "quantum spool", 500).end(5.03, "quantum")
        f.play(14.03, "quantum", "quantum exit", 120)
        f.play(20.03, "quantum", "quantum spool", 500).end(23.03, "quantum")
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertEqual(text.count("quantum "), 1)     # its row only: nothing by time

    def test_nothing_personal_or_of_the_ship_is_printed(self):
        code, text = self.read(clean_flight())
        self.assertNotIn("TEST_ship", text)
        self.assertNotIn("2026-12", text)

    # --- what it cannot read --------------------------------------------------------------------
    def test_a_line_that_is_not_json_exits_2_and_a_last_line_cut_short_is_left_out(self):
        trace = clean_flight().write(self.data)
        good = trace.read_text(encoding="utf-8")
        trace.write_text(good + '{"t": 1020.0, "inp', encoding="utf-8")
        self.assertEqual(flight.read_flight(trace, self.data, out=lambda s: None), 0)
        trace.write_text('{"t": 1000.0, "inp\n' + good, encoding="utf-8")
        self.assertEqual(flight.read_flight(trace, self.data, out=lambda s: None), 2)
        trace.write_text('{"t": 1000.0, "neither": 1}\n', encoding="utf-8")
        self.assertEqual(flight.read_flight(trace, self.data, out=lambda s: None), 2)

    def test_the_command_reads_the_newest_trace_and_says_when_there_is_none(self):
        def cli(*args):
            return subprocess.run([sys.executable, SCRIPT, "flight"] + list(args),
                                  capture_output=True, text=True, timeout=60)
        empty = cli("--data", str(self.tmp / "nothing"))
        self.assertEqual(empty.returncode, 2, empty.stdout + empty.stderr)
        self.assertIn("cannot read", empty.stdout)
        clean_flight().write(self.data)
        ok = cli("--data", str(self.data))
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertIn("trace-20261214-020000.jsonl", ok.stdout)


HUMS = ((3.03, 5.03), (7.03, 9.03), (12.03, 12.655))      # the laser's plays in mining_flight


def mining_flight():
    """Stage E6's Mining spell (plan 13.10.5's rules, every value invented): the knob on 4 from 2 to
    15 s, on 1 after. Three taps of js1 1 (3.0 on, 7.0 on, 9.0 off), the rocker center at 5.0 (the
    laser off, why `type`; the click plays), a 0.6 s hold from 12.0 (on at the press, off at the
    release, why `release`), a module press at 8.0. The lever moves at 4.0, 7.5 and 12.25 in "on"
    time and at 10.0 out of it, and at 1.0 and 16.0 out of Mining; the rocker's power presses at
    3.5 (on) and 6.0 (off). The stick wiggles 0.3 % on x during the hum and is still before it."""
    f = Flight(seconds=18.0)
    f.at(2.0, 15.0, knob=4, fire_mode=None)          # no fire mode in Mining (13.10.4)
    f.at(3.0, 5.0, tools=tools("press", laser=True)).at(5.0, 7.0, tools=tools("type"))
    f.at(7.0, 9.0, tools=tools("press", laser=True)).at(9.0, 12.0, tools=tools("press"))
    f.at(12.0, 12.625, tools=tools("press", laser=True)).at(12.625, 15.0, tools=tools("release"))
    f.at(15.0, 18.0, tools=tools("mode"))
    for s in (3.0, 7.0, 9.0, 12.0):
        f.press(s, 1)
    f.rig_at(12.0, 12.625, ab6_held=[1])
    f.press(5.0, 24).press(8.0, 12).press(3.5, 22).press(6.0, 23)
    for a, v in ((1.0, 0.25), (4.0, 0.6), (7.5, 0.8), (10.0, 0.3), (12.25, 0.5), (16.0, 0.7)):
        f.rig_at(a, 18.0, flaps=v)
    for a, b in HUMS:
        f.play(a, "laser", "laser", 500).end(b, "laser")
    f.play(5.03, "tool_mode", "tool mode", 40).play(8.03, "module", "module", 90)

    def wiggle(t):
        on = any(a <= t <= b for a, b in HUMS) and round(t / 0.05) % 2
        return 0.5 + (0.003 if on else 0.0), 0.5
    f.stick(0.0, 18.0, wiggle)
    return f


class MiningAndSalvage(unittest.TestCase):
    """Stage E6 (R70): the six of plan 13.10.4 judged from the trace's own knob, presses and beliefs,
    and section 13.10.7's figures."""
    setUp, tearDown = FlightTests.setUp, FlightTests.tearDown
    read, findings = FlightTests.read, FlightTests.findings

    def figures(self, text, name="Mining"):
        part = text.split("Mining and Salvage (section 13.10.7; evidence, no pass mark):\n")[1]
        lines = part.split("\n\n")[0].splitlines()
        i = [j for j, ln in enumerate(lines) if ln.startswith(name + ":")][0]
        return lines[i:i + 3]

    def test_R70_the_mining_spell_exits_0_with_the_figures_worked_out_by_hand(self):
        code, text = self.read(mining_flight())
        self.assertEqual(code, 0, text)
        rows = {ln.split()[0]: ln.split()[1:6] for ln in text.splitlines()
                if ln.split() and ln.split()[0] in ("laser", "module", "tool_mode", "jettison")}
        self.assertEqual(rows, {"laser": ["3", "3", "0", "0", "0"],
                                "module": ["1", "1", "0", "0", "0"],
                                "tool_mode": ["1", "1", "0", "0", "0"],
                                "jettison": ["0", "0", "0", "0", "0"]})
        self.assertEqual(self.figures(text), [
            "Mining: 13.0 s in the mode; firing spells 3 (median 2.0 s, longest 2.0 s); endings: "
            "press 1, release 1, type 1; spells of the mode 1, 0 ended with the belief on",
            '  in "on" time: lever moves 0.75 (3 of 4), rocker power presses 0.50 (1 of 2)',
            "  stick p-p during the hum: x 0.3 %, y 0.0 %; in the second before: x 0.0 %, "
            "y 0.0 %"])
        self.assertNotIn("Salvage:", text)
        self.assertIn("not judged: off in settings.json now", [ln for ln in text.splitlines()
                                                               if ln.startswith("tractor")][0])

    def test_R70_the_module_play_removed_exits_1_and_names_it(self):
        f = mining_flight()
        f.log = [o for o in f.log if o["effect"] != "module"]
        code, text = self.read(f)
        self.assertEqual(code, 1, text)
        self.assertEqual([x[:4] for x in self.findings(text)], [["+8.000", "s", "missing", "module"]])

    def test_R70_a_module_press_with_no_play_and_a_laser_play_on_knob_1_both_named(self):
        f = mining_flight()
        f.log = [o for o in f.log if o["effect"] != "module"]
        # a belief the trace still holds while the knob is on 1: the knob decides, not the belief
        f.at(16.0, 17.0, tools=tools("press", laser=True))
        f.play(16.03, "laser", "laser", 500).end(16.5, "laser")
        code, text = self.read(f)
        self.assertEqual(code, 1, text)
        self.assertEqual([x[:4] for x in self.findings(text)],
                         [["+8.000", "s", "missing", "module"], ["+16.030", "s", "false", "laser"]])

    def test_a_missing_tool_mode_is_named(self):
        f = mining_flight()
        f.log = [o for o in f.log if o["effect"] != "tool_mode"]
        code, text = self.read(f)
        self.assertEqual(code, 1, text)
        self.assertEqual([x[:5] for x in self.findings(text)],
                         [["+5.000", "s", "missing", "tool", "mode"]])

    def test_a_laser_belief_of_300_ms_or_less_may_go_unplayed_and_longer_is_missing(self):
        f = mining_flight()
        f.at(16.0, 16.25, knob=4, fire_mode=None, tools=tools("press", laser=True))
        code, text = self.read(f)
        self.assertEqual((code, self.findings(text)), (0, []), text)       # 0.25 s: not over 0.3
        f = mining_flight()
        f.at(16.0, 16.375, knob=4, fire_mode=None, tools=tools("press", laser=True))
        code, text = self.read(f)
        self.assertEqual(code, 1, text)
        self.assertEqual([x[:4] for x in self.findings(text)], [["+16.000", "s", "missing", "laser"]])

    def test_jettison_on_the_line_a_hold_reaches_0_25_s_once_and_not_for_a_shorter_one(self):
        f = mining_flight()
        f.press(13.0, 1, "mtq").rig_at(13.0, 13.375, mtq_held=[1])         # 0.375 s held
        f.press(14.0, 1, "mtq").rig_at(14.0, 14.1875, mtq_held=[1])        # 0.1875 s held
        f.play(13.28, "jettison", "jettison", 200)
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        row = [ln for ln in text.splitlines() if ln.startswith("jettison")][0].split()
        self.assertEqual(row[1:6], ["1", "1", "0", "0", "0"])
        f.log = [o for o in f.log if o["effect"] != "jettison"]
        code, text = self.read(f)
        self.assertEqual([x[:4] for x in self.findings(text)],
                         [["+13.250", "s", "missing", "jettison"]])

    def test_outside_mining_a_press_is_no_signal_and_its_play_is_false(self):
        f = mining_flight().press(16.0, 12).press(16.5, 24)
        f.play(16.03, "module", "module", 90)
        code, text = self.read(f)
        self.assertEqual(code, 1, text)
        self.assertEqual([x[:4] for x in self.findings(text)], [["+16.030", "s", "false", "module"]])

    def test_a_dropped_cue_is_not_a_play(self):
        f = mining_flight()
        f.play(16.03, "module", "module (dropped)", None)
        f.log[-1].update(sent=False, magnitude=None)
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertIn('1 cue the effects dropped ("sent": false) left out, not plays', text)

    def test_salvage_beams_tool_mode_and_the_tractor_when_switched_on(self):
        f = Flight(seconds=10.0)
        f.at(1.0, 9.0, knob=5, fire_mode=None)
        f.at(2.0, 4.0, tools=tools("press", beams=["focused"])).at(4.0, 9.0, tools=tools("press"))
        f.press(2.0, 1).press(4.0, 1).press(5.0, 11).press(6.0, 2).press(7.0, 24)
        f.play(2.03, "beam", "beam scrape", 500).end(4.03, "beam")
        f.play(5.03, "tool_mode", "tool mode", 40).play(7.03, "tool_mode", "tool mode", 40)
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertIn("Salvage: 8.0 s in the mode; firing spells 1 (median 2.0 s, longest 2.0 s)",
                      text)
        self.assertNotIn("Mining:", text)
        self.assertNotIn("lever moves", text)
        (self.data / "settings.json").write_text(json.dumps(
            {"effects": {"tractor": {"on": True, "strength": 100}}}), encoding="utf-8")
        code, text = self.read(f)
        self.assertEqual([x[:4] for x in self.findings(text)], [["+6.000", "s", "missing", "tractor"]])
        f.play(6.03, "tractor", "tractor throw", 160)
        self.assertEqual(self.read(f)[0], 0)


if __name__ == "__main__":
    unittest.main()
