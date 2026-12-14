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
                             "fire_mode": "guns", "load": 0.1, "q": 0.0})
            self.snaps.append(line)
        self.sticks = []
        self.log = []

    def at(self, a, b, **values):
        for line in self.snaps:
            if a <= line["t"] - T0 < b:
                for k, v in values.items():
                    if k in ("rig", "fire_mode", "load", "q", "state"):
                        line[k] = v
                    else:
                        line["inputs"][k] = v
        return self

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
                      "engines off.", text)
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


if __name__ == "__main__":
    unittest.main()
