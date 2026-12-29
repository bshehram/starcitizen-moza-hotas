"""Tests of `scffb.py flight` (plan T693 section 13.9, R64): a made trace and effect log, read with
no device and no stream. Every value here is invented."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from datetime import datetime, timedelta, timezone
from pathlib import Path

import scffb_testlib as tl          # the tests' fence, and ffb/ on sys.path
from scffb import flight, limits, service

SCRIPT = str(tl.FFB / "scffb.py")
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
                    if k in ("rig", "fire_mode", "load", "q", "state", "knob", "tools", "tunnel",
                             "tunnel_g", "rush", "mode"):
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

    def play(self, s, effect, why, duration_ms=100, event="start", wall_s=None, magnitude=None):
        """A log line; its magnitude is the reader's SIZE_PCT unless given (T830: the reader takes
        the flight's size from its events' magnitudes; until then every line said 70.0)."""
        wall = STAMP + timedelta(seconds=(wall_s if wall_s is not None else s) + WALL_SKEW_S)
        self.log.append({"t": wall.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                         "mono_ns": int(round((T0 + s) * 1e9)), "effect": effect,
                         "event": event, "axis": None,
                         "magnitude": (flight.SIZE_PCT if magnitude is None else magnitude)
                         if event == "start" else None,
                         "duration_ms": duration_ms if event == "start" else None,
                         "why": why if event == "start" else "", "dry": False})
        return self

    def end(self, s, effect):
        return self.play(s, effect, "", event="end")

    def drop(self, a, b):
        """No snapshot line in [a, b): the game's stream sent nothing (a stall, T842)."""
        self.snaps = [line for line in self.snaps if not a <= line["t"] - T0 < b]
        return self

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
                      "warning, touchdown, buffet, quantum spool, quantum exit, stiffness, engines on, "
                      "engines off, laser, module, tool mode, jettison, beam, tractor, tunnel "
                      "entry, tunnel bed, tunnel exit, proximity, proximity major, ground rush, "
                      "autopilot, shields up, shields down, to nav, to scm, power on, air edge, "
                      "liftoff, boost ready, ping, lights, night vision, fuel quarter, fuel "
                      "tenth.", text)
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
        f.at(4.0, 6.0, load=0.8).at(7.0, 9.0, q=80000.0)       # over Q_MIN 50,000 (13.19 T1)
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
        f = Flight(seconds=30.0).at(0.0, 30.0, esp=True, g_safe=True)
        for a, b in ((2.0, 14.0), (20.0, 24.0)):        # each with the drive's mark (13.19 T2)
            f.at(a, b, jump=True, esp=False, g_safe=False)
        f.at(8.0, 8.3, jump=None)                       # not known 0.3 s: the spell goes on
        f.play(2.03, "quantum", "quantum spool", 500).end(5.03, "quantum")
        f.play(14.03, "quantum", "quantum exit", 120)
        f.play(20.03, "quantum", "quantum spool", 500).end(23.03, "quantum")
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertEqual(text.count("quantum "), 1)     # its row only: nothing by time

    # --- T760 part 1: the quantum spell as effects keeps it (ruling F-B) ----------------------
    def jump_flight(self):
        """ESP and G-safe on from the start; the drive's mark at 2 s: `jump` true, ESP and G-safe
        off."""
        f = Flight(seconds=30.0).at(0.0, 30.0, esp=True, g_safe=True)
        return f.at(2.0, 30.0, esp=False, g_safe=False)

    def test_T760_a_jump_ends_only_on_jump_false_not_on_the_gear_landed_or_1_5_s_not_known(self):
        f = self.jump_flight().at(2.0, 14.0, jump=True)
        f.at(6.0, 7.0, gear="DEPLOYED").at(8.0, 9.0, landed=None)   # read nothing after the start
        f.at(10.0, 11.5, jump=None)                                 # under QUANTUM_UNKNOWN_S
        f.play(2.03, "quantum", "quantum spool", 500).end(5.03, "quantum")
        f.play(14.03, "quantum", "quantum exit", 200)
        f.play(6.03, "gear", "gear DEPLOYED", 100).play(7.03, "gear", "gear RETRACTED", 100)
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.findings(text), [])

    def test_T760_a_silent_end_has_no_thump_and_no_new_spell_until_jump_reads_false(self):
        """`jump` not known 8 to 10.5 s (over 2 s: a silent end), then true again with a fresh
        mark at 10.5 s: no spool (no `jump` false read since), no thump at 20 s; then false 20 to
        21 s, and a spell with the mark at 22 s spools."""
        f = self.jump_flight().at(2.0, 20.0, jump=True).at(8.0, 10.5, jump=None)
        f.at(10.4375, 10.5, esp=True).at(20.0, 21.0, jump=False).at(22.0, 30.0, jump=True)
        f.at(21.9375, 22.0, esp=True)
        f.play(2.03, "quantum", "quantum spool", 500).end(5.03, "quantum")
        f.play(22.03, "quantum", "quantum spool", 500).end(25.03, "quantum")
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.findings(text), [])
        snaps = flight.read_trace(f.write(self.data))[0]
        got = [(round(j.start - T0, 4), round(j.end - T0, 4), j.silent) for j in flight._jumps(snaps)]
        self.assertEqual(got, [(2.0, 10.0625, True), (22.0, 29.9375, False)])

    # --- T760 part 2: a spell is answered by coverage, not by any overlapping play ------------
    def test_T760_a_spell_with_one_short_play_and_a_long_gap_is_missing(self):
        for name, values, effect in (("buffet", {"q": 120000.0}, "buffet"),
                                     ("boost", {"boost_engaged": True}, "boost")):
            with self.subTest(name=name):
                f = Flight(seconds=12.0).at(2.0, 10.0, **values)
                if name == "boost":                     # its kick, at the rise
                    f.play(2.03, "boost_kick", "boost kick", 100)
                f.play(2.1, effect, name, 500).end(2.4, effect)
                code, text = self.read(f)
                self.assertEqual(code, 1, text)
                self.assertEqual([x[:4] for x in self.findings(text)],
                                 [["+2.400", "s", "missing", name]])
                self.assertIn("7.60 s of it unplayed", text)
                f = Flight(seconds=12.0).at(2.0, 10.0, **values)       # covered whole: answered
                if name == "boost":
                    f.play(2.03, "boost_kick", "boost kick", 100)
                f.play(2.1, effect, name, 500).end(10.05, effect)
                code, text = self.read(f)
                self.assertEqual(code, 0, text)
                self.assertEqual(self.findings(text), [])

    def test_T760_a_gap_inside_a_higher_play_is_not_missing_and_without_it_is(self):
        """Thrust (rank 2, x) stops for a hit (rank 0, x) of 300 ms and is back 100 ms after it."""
        def thrust(hit):
            f = Flight(seconds=12.0).at(2.0, 10.0, load=0.8)
            f.play(2.03, "thrust", "thrust", 500).end(5.0, "thrust")
            f.play(5.4, "thrust", "thrust", 500).end(10.03, "thrust")
            f.play(2.03, "stiffness", "g_force", 500).end(10.03, "stiffness")
            if hit:
                f.at(5.0, 6.0, warn_hit="MAJOR_ON").play(5.0, "hit", "hit", 300)
            return f
        code, text = self.read(thrust(True))
        self.assertEqual(code, 0, text)
        code, text = self.read(thrust(False))
        self.assertEqual(code, 1, text)
        self.assertEqual([x[:4] for x in self.findings(text)], [["+5.000", "s", "missing", "thrust"]])

    def test_T760_the_missile_warnings_beats_cover_it_until_two_are_left_out(self):
        def warning(skip=()):
            f = Flight(seconds=8.0).at(2.0, 6.0, warn_misl="MAJOR_FLASHING")
            for i in range(10):
                if i not in skip:
                    f.play(2.03 + 0.4 * i, "missile_warning", "missile warning", 60)
            return f
        code, text = self.read(warning())
        self.assertEqual(code, 0, text)
        code, text = self.read(warning(skip=(4, 5)))       # no beat from 3.63 to 4.43 s
        self.assertEqual(code, 1, text)
        self.assertEqual([x[:4] for x in self.findings(text)],
                         [["+3.630", "s", "missing", "missile"]])

    def test_T760_buffet_is_expected_from_its_filters_onset_and_not_when_it_never_reaches_1_pct(self):
        q15 = flight.Q_MIN + (flight.Q_MAX - flight.Q_MIN) * 1.5 / flight.SIZE_PCT
        # 0.5 to 1 s: under 1 % at its end (never expected); q at 0 resets the filter, so from
        # 2 s the size starts from 0 again and reaches 1 % at 2.5625 s
        f = Flight(seconds=10.0).at(0.5, 1.0, q=q15).at(2.0, 8.0, q=q15)
        snaps = flight.read_trace(f.write(self.data))[0]
        spans = flight._spells(snaps, flight._at_least("q", flight.BUFFET_Q))
        self.assertEqual([round(o - T0, 4) for _a, _b, o in flight._onsets(snaps, spans, 1.0)],
                         [1.0, 2.5625])
        f.play(2.6, "buffet", "buffet", 500).end(8.03, "buffet")
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        q105 = flight.Q_MIN + (flight.Q_MAX - flight.Q_MIN) * 1.05 / flight.SIZE_PCT
        code, text = self.read(Flight(seconds=6.0).at(2.0, 3.0, q=q105))   # 1 % only after 1.5 s
        self.assertEqual(code, 0, text)
        self.assertEqual(self.findings(text), [])

    def test_T760_unplayed_stretches(self):
        self.assertEqual(flight._unplayed([(1.0, 2.0), (1.5, 3.0), (4.0, 9.0)], 0.0, 5.0),
                         [(0.0, 1.0), (3.0, 4.0)])
        self.assertEqual(flight._unplayed([], 1.0, 2.0), [(1.0, 2.0)])
        self.assertEqual(flight._unplayed([(0.0, 3.0)], 1.0, 2.0), [])

    # --- R89 (13.19's T1 to T4: flight's own copies follow effects') -------------------------
    def test_R89_the_copies_equal_effects(self):
        from scffb import effects
        for name in ("Q_MIN", "Q_MAX", "QUANTUM_EDGE_S", "PROX_LIFTOFF_S", "QUANTUM_UNKNOWN_S",
                     "BUFFET_TAU_S"):
            self.assertEqual(getattr(flight, name), getattr(effects, name), name)
        self.assertEqual(flight.SPOOL_S, effects.QUANTUM_SPOOL_S)
        self.assertEqual(flight.EXIT_MIN_S, effects.QUANTUM_EXIT_AFTER_S)
        self.assertEqual(flight.WARN_GAP_S, effects.WARN_GAP_MS / 1000.0)
        self.assertEqual(flight.SIZE_PCT, effects.BUFFET_PCT)
        self.assertEqual(flight.SETTING_OF, effects.SETTING_OF)          # T830
        self.assertEqual(flight.LOAD_ZERO, effects.LOAD_MIN)              # T830: stiffness's floor

    def test_R111_the_copies_of_13_16_4s_numbers_equal_effects(self):
        """R111 (13.21.3 MU1) for flight's own copies: every number of 13.16.4 that flight
        judges by is effects' number, so a step moved in either file fails here."""
        from scffb import effects
        for name in ("TUNNEL_G", "TUNNEL_ARM_S", "TUNNEL_MOVED_MPS", "TUNNEL_MOVED_N",
                     "TUNNEL_EXIT_AFTER_S", "TUNNEL_MAX_S", "TUNNEL_G_LOST_S", "TUNNEL_PCT",
                     "TUNNEL_G_MAX", "TUNNEL_G_TAU_S", "TUNNEL_G_FLOOR", "TUNNEL_G_FULL",
                     "RUSH_SINK_ON", "RUSH_TIME_ON_S", "RUSH_SINK_OFF", "RUSH_TIME_OFF_S",
                     "RUSH_CLEAR_S", "AP_WINDOW_S", "AP_CONFIRM_S", "MASTER_SEEN_S", "AIR_STEP",
                     "AIR_THIN", "AIR_SPEED_MPS", "AIR_LOOKBACK", "BOOST_ARM_BELOW", "BOOST_FULL",
                     "FUEL_MARKS", "FUEL_MAX_FALL", "CUE_GAP_S", "MINOR", "MAJOR"):
            self.assertEqual(getattr(flight, name), getattr(effects, name), name)
        self.assertEqual(flight.EPS, effects.HOLD_EPS_S)

    def test_R106_flights_tunnel_holds_the_run_through_a_speed_not_known(self):
        """13.21.3 TN1 step 5 in flight's copy: a line with the speed not known is neither moved
        nor a reset of the run (effects' own test is in test_effects_cues)."""
        def snap(t, **v):
            values = {"master": "NAV", "landed": False, "g_force": 20.0, "speed_mps": 100.0}
            values.update(v)
            return flight.Snap(t, None, values.get)
        tunnels = []
        word, tun = flight._tunnel_step(None, snap(0.0, g_force=200.0), 0, False, tunnels)
        self.assertEqual(word, "tunnel entry")
        for k, (t, v) in enumerate(((1.0, 101.0), (1.067, None), (1.134, 101.0)), 1):
            word, tun = flight._tunnel_step(tun, snap(t, speed_mps=v), k, False, tunnels)
        self.assertIsNotNone(tun)                       # two moved, not three
        word, tun = flight._tunnel_step(tun, snap(1.2, speed_mps=101.0), 4, False, tunnels)
        self.assertIsNone(tun)                          # the third: the run held through it
        self.assertEqual(tunnels[0]["how"], "silently, by the speed under 20 s")

    def test_R89_arena_commanders_shape_expects_no_quantum(self):
        """Z5: ESP off from the first line, `jump` true 2 to 28 s, G-safe false only 10 to 20 s
        (a boost): no spell, so nothing is missing."""
        f = Flight(seconds=30.0).at(0.0, 30.0, esp=False, g_safe=True)
        f.at(2.0, 28.0, jump=True).at(10.0, 20.0, g_safe=False)
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.findings(text), [])

    def test_R89_q_30000_expects_no_buffet(self):
        code, text = self.read(Flight(seconds=12.0).at(2.0, 8.0, q=30000.0))
        self.assertEqual(code, 0, text)
        self.assertEqual(self.findings(text), [])

    def test_R89_a_lift_off_with_the_light_expects_liftoff_and_no_proximity(self):
        f = wide(Flight(seconds=12.0)).at(0.0, 5.0, landed=True)
        f.at(5.0, 12.0, warn_prox="MAJOR_ON")              # lit in the lift-off's own line
        f.play(5.03, "liftoff", "liftoff", 80)
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.findings(text), [])

    def test_R89_an_altitude_under_0_ends_the_expected_alarm(self):
        """On at 21 m sinking 20; then -19 m sinking 21 for 3 s: the alarm is expected for the
        0.3 s after the first reading under 0 and no longer. The state leaves `active` from 6.4 to
        7.0 s, so an alarm still expected after it (the old rule) would be a missing play."""
        f = wide(Flight(seconds=12.0))
        f.at(5.0, 6.0, radar_altitude_m=21.0, vertical_speed_mps=-20.0)
        f.at(6.0, 9.0, radar_altitude_m=-19.0, vertical_speed_mps=-21.0)
        f.at(5.0, 6.3125, rush=True).at(6.4, 7.0, state="ready")
        f.play(5.03, "ground_rush", "ground rush", 500).end(6.34, "ground_rush")
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.findings(text), [])

    # --- R95 (13.19.11 V6): a bed's 1 % floor at the settings' master and strength -------------
    def settings(self, master=100, **strengths):
        self.data.mkdir(parents=True, exist_ok=True)
        (self.data / "settings.json").write_text(json.dumps(
            {"enabled": True, "master": master,
             "effects": {n: {"on": True, "strength": s} for n, s in strengths.items()}}))

    def test_R95_thrust_and_buffet_at_1_5_pct_live_at_master_100_only(self):
        """A bed at 1.5 % of its flight size: expected (and so missing, unplayed) at master 100;
        not expected at master 50 or at its strength 50, which the output names."""
        load = flight.LOAD_ZERO + (1 - flight.LOAD_ZERO) * 1.5 / flight.SIZE_PCT
        q = flight.Q_MIN + (flight.Q_MAX - flight.Q_MIN) * 1.5 / flight.SIZE_PCT
        for name, values in (("thrust", {"load": load}), ("buffet", {"q": q})):
            for master, strength, missing in ((100, 100, True), (50, 100, False),
                                              (100, 50, False)):
                with self.subTest(name=name, master=master, strength=strength):
                    self.settings(master, stiffness=0, **{name: strength})   # its own load
                    code, text = self.read(Flight(seconds=12.0).at(2.0, 8.0, **values))
                    got = [x[2:4] for x in self.findings(text)]
                    self.assertEqual(got, [["missing", name]] if missing else [], text)
                    self.assertEqual(code, 1 if missing else 0)
                    said = "The 1 % live floor judged at settings.json now"
                    self.assertEqual(said in text, not missing, text)
                    if not missing:
                        self.assertIn("master %d" % master, text)
                        self.assertIn("%s %d" % (name, strength), text)

    def test_R95_the_tunnel_bed_at_its_share(self):
        """wider_flight's tunnel with its G let down to 1.5 % of the bed's size: the lines under
        2 % are live at a share of 1 and not at 0.5 (master 50)."""
        f = wider_flight().at(30.0, 44.0, g_force=flight.TUNNEL_G_FLOOR + (
            flight.TUNNEL_G_FULL - flight.TUNNEL_G_FLOOR) * 1.5 / flight.SIZE_PCT)
        snaps, _st, keys, _c = flight.read_trace(f.write(self.data))
        full = flight.wider(snaps, keys, {"tunnel": 1.0}).bed
        half = flight.wider(snaps, keys, {"tunnel": 0.5}).bed
        self.assertTrue(half and half < full)
        self.assertEqual(flight.wider(snaps, keys).bed, full)
        self.assertEqual(flight.wider(snaps, keys, {"tunnel": 0.0}).bed, set())

    def test_R95_master_0_leaves_the_three_beds_not_judged(self):
        self.settings(0, stiffness=0)
        code, text = self.read(Flight(seconds=12.0).at(2.0, 8.0, load=0.9, q=200000.0))
        self.assertEqual(code, 0, text)
        # thrust and buffet (the tunnel bed is not judged here for the trace's want of `tunnel`)
        self.assertEqual(text.count("master 0 in settings.json now"), 2, text)

    # --- R105 (13.21.3 SE1): settings.json read only through settings.load -------------------
    def write_settings(self, text):
        self.data.mkdir(parents=True, exist_ok=True)
        (self.data / "settings.json").write_text(text)

    def wide_read(self):
        return self.read(wide(Flight(seconds=12.0)).at(2.0, 8.0, load=0.9, q=200000.0))

    def test_R105_master_minus_5_is_master_0_for_the_three_floor_kinds(self):
        self.write_settings(json.dumps({"master": -5}))
        _code, text = self.wide_read()
        self.assertEqual(text.count("master 0 in settings.json now"), 3, text)
        self.assertIn("master 0,", text)

    def test_R105_a_strength_of_minus_1_is_off_and_the_others_are_judged(self):
        self.write_settings(json.dumps({"effects": {"thrust": {"strength": -1}}}))
        _code, text = self.wide_read()
        rows = {ln.split()[0]: ln for ln in text.splitlines() if ln.split()}
        self.assertIn("not judged: off in settings.json now", rows["thrust"])
        self.assertNotIn("not judged", rows["buffet"])
        self.assertNotIn("master 0 in settings.json now", text)
        self.assertIn("Off in settings.json now (today's settings, not the flight's): thrust, "
                      "tractor.", text)

    def test_R105_a_master_of_401_digits_is_judged_at_100(self):
        self.write_settings('{"master": 1%s}' % ("0" * 400))
        _code, text = self.wide_read()             # no exception
        (self.data / "settings.json").unlink()
        _c, plain = self.wide_read()
        self.assertNotIn("The 1 % live floor judged", text)
        self.assertEqual(text, plain)

    def test_R105_a_file_the_service_refuses_is_judged_as_no_file(self):
        self.write_settings(json.dumps({"schema": 2, "master": 0,
                                        "effects": {"thrust": {"on": False}}}))
        _code, text = self.wide_read()
        (self.data / "settings.json").unlink()
        _c, plain = self.wide_read()
        self.assertEqual(text, plain)
        self.assertIn("Off in settings.json now (today's settings, not the flight's): tractor.",
                      plain)

    def test_R105_settings_now_reads_through_settings_load(self):
        import inspect
        src = inspect.getsource(flight._settings_now)
        self.assertNotIn("json.loads", src)
        self.assertIn("settings.load_named(", src)
        self.assertFalse(hasattr(flight, "_settings_off") or hasattr(flight, "_settings_scales"))

    # --- T830: the 50 % flight's false and missing plays (Dec 14, 5:20 PM) --------------------
    def exit_flight(self, end_s):
        """A jump from 2 to 12 s (the drive's mark at 2 s): its spool played 2.03 to 5.03 s, its
        exit thump of 200 ms at 12.03 s, and an end line for `quantum` at `end_s`."""
        f = self.jump_flight().at(2.0, 12.0, jump=True)
        f.play(2.03, "quantum", "quantum spool", 500).end(5.03, "quantum")
        return f.play(12.03, "quantum", "quantum exit", 200).end(end_s, "quantum")

    def test_T830_an_end_line_just_after_the_quantum_exit_is_the_thumps_own(self):
        """The service logs an end line for an effect name after a one-shot of that name once a
        play of it was continuous (the trace of Dec 14 at +521.406 and +1467.453 s: the exit at
        200 ms, its end line 250 ms after its start). Until T830 the reader made a spool of the
        two and read it false. An end no later than TOL_S after the thump's own end is the
        thump's; a later one still closes a bed whose start line the thump hid."""
        for end_s, findings in ((12.28, []), (12.37, []), (12.42, [["false", "quantum"]]),
                                (13.0, [["false", "quantum"]])):
            with self.subTest(end_s=end_s):
                code, text = self.read(self.exit_flight(end_s))
                self.assertEqual([x[2:4] for x in self.findings(text)], findings, text)
                self.assertEqual(code, 1 if findings else 0, text)

    def test_T830_plays_of_reads_a_one_shots_end_line_by_its_time(self):
        exit_ = (10.0, "quantum", "start", "quantum exit", 200.0, 30.0)
        plays, _ = flight.plays_of([exit_, (10.25, "quantum", "end", "", None, None)], 20.0)
        self.assertEqual(plays, [flight.Play("quantum exit", 10.0, 10.2)])
        plays, _ = flight.plays_of([exit_, (10.5, "quantum", "end", "", None, None)], 20.0)
        self.assertEqual(plays, [flight.Play("quantum exit", 10.0, 10.2),
                                 flight.Play("quantum spool", 10.0, 10.5)])
        old = [exit_[:5], (10.25, "quantum", "end", "", None)]       # the 5-item shape reads too
        self.assertEqual(flight.plays_of(old, 20.0)[0], [flight.Play("quantum exit", 10.0, 10.2)])
        own = [(10.0, "quantum", "start", "quantum spool", 500.0, 30.0),
               (10.25, "quantum", "end", "", None, None)]               # a bed's own start: a bed
        self.assertEqual(flight.plays_of(own, 20.0)[0], [flight.Play("quantum spool", 10.0, 10.25)])

    def test_T837_lines_as_the_fixed_service_writes_them(self):
        """Since T837 the service ends a name by the governor's live continuous records: a spool's
        start and end, a later exit thump with no end line; a tunnel bed's start, then the exit
        cue's start and the bed's end with one time (the bed stopped on the tick the cue starts).
        Read through the file's own log, the reader gives each play once and nothing else."""
        f = Flight()
        f.play(2.03, "quantum", "quantum spool", 500).end(5.03, "quantum")
        f.play(12.03, "quantum", "quantum exit", 200)
        f.play(14.0, "tunnel", "tunnel", 500)
        f.play(16.0, "tunnel", "tunnel exit", 120).end(16.0, "tunnel")
        f.write(self.data)
        paths = sorted((self.data / "log").glob("effects-*.jsonl"))
        lines, missing, cut, dropped = flight.read_log(paths, T0, T0 + 20.0)
        self.assertEqual((missing, cut, dropped), ([], False, []))
        plays, unknown = flight.plays_of(lines, T0 + 20.0)
        self.assertEqual(unknown, set())
        got = [(p.kind, round(p.t0 - T0, 6), round(p.t1 - T0, 6)) for p in plays]
        self.assertEqual(got, [("quantum spool", 2.03, 5.03), ("quantum exit", 12.03, 12.23),
                               ("tunnel bed", 14.0, 16.0), ("tunnel exit", 16.0, 16.12)])

    def test_T830_stiffness_is_live_at_any_load_over_0_25(self):
        """The governor plays a spring at any coefficient over 0 (no floor), so stiffness is live
        at any load over LOAD_ZERO (the trace of Dec 14 at +1505.156 s: a spring at loads 0.253 to
        0.256; the reader asked for 0.2575 until T830 and read it false)."""
        played = Flight(seconds=12.0).at(2.0, 4.0, load=0.254)
        played.play(2.03, "stiffness", "g_force", 500).end(4.03, "stiffness")
        code, text = self.read(played)
        self.assertEqual((code, self.findings(text)), (0, []), text)
        code, text = self.read(Flight(seconds=12.0).at(2.0, 4.0, load=0.254))
        self.assertEqual([x[2:4] for x in self.findings(text)], [["missing", "stiffness"]], text)
        code, text = self.read(Flight(seconds=12.0).at(2.0, 4.0, load=0.25))
        self.assertEqual((code, self.findings(text)), (0, []), text)

    def size_flight(self, event_pct):
        """Thrust at 1.2 % of a size 1.5 times today's (0.8 % of today's) from 2 to 4 s, played; a hit at
        10 s whose play's magnitude is `event_pct`; stiffness off."""
        self.settings(100, stiffness=0)
        load = flight.LOAD_ZERO + (1 - flight.LOAD_ZERO) * 1.2 / (1.5 * tl.SIZE)
        f = Flight(seconds=12.0).at(2.0, 4.0, load=load).at(10.0, 11.0, warn_hit="MAJOR_ON")
        f.play(2.03, "thrust", "thrust", 500).end(4.03, "thrust")
        return f.play(10.03, "hit", "hit", 80, magnitude=event_pct)

    def test_T830_the_floor_is_judged_at_the_flights_own_size(self):
        """A flight flown at a larger size than today's (every event in its log says so: the trace of Dec
        14 at +1501.312 and +1630.875 s, flown at 46.67 % and read at 30, thrust at loads under the
        floor at 30 % and over it at 46.67 %) is judged at its own: its thrust play matches. Until T830
        the reader judged at today's SIZE_PCT and read it false, as it still does for a flight whose
        events say today's."""
        code, text = self.read(self.size_flight(1.5 * tl.SIZE))
        self.assertEqual((code, self.findings(text)), (0, []), text)
        self.assertIn("the flight's own size, %g %%" % (1.5 * tl.SIZE), text)
        code, text = self.read(self.size_flight(flight.SIZE_PCT))
        self.assertEqual([x[2:4] for x in self.findings(text)], [["false", "thrust"]], text)
        self.assertNotIn("the flight's own size", text)

    def test_T830_flight_size_is_the_largest_event_by_todays_share(self):
        def line(effect, why, mag, event="start"):
            return (1.0, effect, event, why, 100.0, mag)
        sc = {"master": 100, "hit": 100, "boost": 50, "thrust": 100}
        self.assertIsNone(flight.flight_size([], sc))
        self.assertIsNone(flight.flight_size([line("thrust", "thrust", 40.0)], sc))   # a bed
        self.assertIsNone(flight.flight_size([line("hit", "hit", 40.0)[:5]], sc))     # no magnitude
        self.assertIsNone(flight.flight_size([line("hit", "hit", None)], sc))
        self.assertEqual(flight.flight_size([line("hit", "hit", 40.0), line("hit", "hit", 46.67)],
                                            sc), 46.67)
        self.assertEqual(flight.flight_size([line("boost_kick", "boost kick", 23.33)], sc), 46.66)
        self.assertEqual(flight.flight_size([line("hit", "hit", 46.67)], dict(sc, master=50)), 93.34)
        self.assertEqual(flight.flight_size([line("hit", "hit", 60.0)], dict(sc, master=50)), 100.0)
        self.assertIsNone(flight.flight_size([line("hit", "hit", 46.67)], dict(sc, hit=0)))
        self.assertEqual(flight.flight_size([line("proximity", "proximity major", 46.67)], sc),
                         46.67)                                         # a cue is an event too

    # --- T842: the 40 % flight of Dec 14 (trace-20261215-033620) -------------------------------
    def test_T842_a_stall_closes_the_gate_FRESH_S_after_the_last_line(self):
        """The game's stream sent nothing for 1.25 s (the trace at +785.157 s): the service's gate
        closed FRESH_S after the last snapshot and ended thrust and stiffness (their end lines
        0.33 s after it), and they were back after the next. A line's state holds until the next
        line or FRESH_S after it, whichever comes first; until T842 it held until the next line,
        and both read missing."""
        def stalled():
            f = Flight(seconds=12.0).at(2.0, 10.0, load=0.8).drop(5.0625, 6.25)
            for effect, why in (("thrust", "thrust"), ("stiffness", "g_force")):
                f.play(2.03, effect, why, 500).end(5.33, effect)
                f.play(6.28, effect, why, 500).end(10.03, effect)
            return f
        code, text = self.read(stalled())
        self.assertEqual((code, self.findings(text)), (0, []), text)
        snaps = flight.read_trace(stalled().write(self.data))[0]
        self.assertEqual([(round(a - T0, 4), round(b - T0, 4))
                          for a, b in flight._active_spans(snaps)], [(0.0, 5.3), (6.25, 11.9375)])
        load = [(round(a - T0, 4), round(b - T0, 4))
                for a, b in flight._spells(snaps, flight.SPELL_RULES["stiffness"])]
        self.assertEqual(load, [(2.0, 5.3), (6.25, 10.0)])

    def stalled_presses(self, *plays):
        """Fire mode missiles; no snapshot from 5.0625 to 6.25 s (a stall), js1 2 pressed on the
        line at 6.25 (carried over the stall) and pressed and held on the line at 6.375 (live);
        a missile launch played at each of `plays`."""
        f = Flight(seconds=12.0).at(0.0, 12.0, fire_mode="missiles").drop(5.0625, 6.25)
        f.press(6.25, 2).rig_at(6.375, 6.4375, ab6_held=[2], ab6_pressed=[2])
        for s in plays:
            f.play(s, "missile_launch", "missile launch", 120)
        return f

    def test_T842_a_press_carried_over_a_stall_is_stale_and_takes_no_live_play(self):
        """The service's trace keeps every press since its last snapshot line, those of ticks
        while the gate was closed included (the trace at +786.407 and +787.657 s). Such a press,
        on a line more than FRESH_S after the one before, is "stale": a play from the line before
        to it answers it, none is not missing, and the live presses are answered first. Until
        T842 the stale press took the live one's play (+787.766 s read missing)."""
        code, text = self.read(self.stalled_presses(6.39))
        self.assertEqual((code, self.findings(text)), (0, []), text)
        self.assertIn("missile launch stale at +6.250 s", text)
        code, text = self.read(self.stalled_presses(5.1, 6.39))  # pressed before the gate closed
        self.assertEqual((code, self.findings(text)), (0, []), text)
        self.assertNotIn("stale at", text)
        code, text = self.read(self.stalled_presses())
        self.assertEqual([x[:5] for x in self.findings(text)],
                         [["+6.375", "s", "missing", "missile", "launch"]], text)
        self.assertIn("missile launch stale at +6.250 s", text)
        f = Flight(seconds=12.0).at(0.0, 12.0, knob=4, fire_mode=None).drop(5.0625, 6.25)
        code, text = self.read(f.press(6.25, 12))           # a mining module's press (13.10.4)
        self.assertEqual((code, self.findings(text)), (0, []), text)
        self.assertIn("module stale at +6.250 s", text)

    def test_T842_a_trigger_tap_between_two_lines_may_play_gunfire(self):
        """The trigger held on one tick only (the trace at +1168.110 s): the line written after it
        shows js1 1 pressed, not held (a line's rig is the rig of the tick that wrote it), and the
        service played gunfire for that tick. A play from the line before to the line with the
        press is not false, and none is not missing; until T842 it read false. Gunfire's other
        conditions still count."""
        def tapped(play=True, **inputs):
            f = Flight(seconds=12.0).press(10.0, 1)
            if inputs:
                f.at(9.9375, 10.0625, **inputs)
            if play:
                f.play(10.0, "gunfire", "gunfire", 500).end(10.047, "gunfire")
            return f
        for f in (tapped(), tapped(play=False)):
            code, text = self.read(f)
            self.assertEqual((code, self.findings(text)), (0, []), text)
        code, text = self.read(tapped(weapons_ready=None))
        self.assertEqual([x[2:4] for x in self.findings(text)], [["false", "gunfire"]], text)

    def test_T842_a_bed_covered_by_an_event_then_a_cadence_with_a_short_seam_has_no_room(self):
        """Boost live 0.375 s with nothing of its own played: its kick (rank 0, y) then gunfire
        (rank 1, y) 56 ms after the kick's end (the trace at +864.391 s). A higher play covers its
        time widened by TOL_S here too, as it does beside a play of the bed's own; until T842 the
        seam read missing."""
        f = Flight(seconds=12.0).at(5.0, 5.375, boost_engaged=True)
        f.rig_at(5.1875, 5.5, ab6_held=[1])
        f.play(5.016, "boost", "boost kick", 100)
        f.play(5.172, "gunfire", "gunfire", 500).end(5.422, "gunfire")
        code, text = self.read(f)
        self.assertEqual((code, self.findings(text)), (0, []), text)
        self.assertIn("boost no room at +5.000 s", text)

    # --- T852: the load's rounding and 13.5 rule 3's shared factor -----------------------------

    def excused(self, text):
        line = [ln for ln in text.splitlines() if ln.startswith("Excused")]
        return line[0] if line else ""

    def master_for_5(self):
        """The master that has every size play at 5 % whatever the shipped size is: thrust's floor, 1 %, is
        then at a load of 0.400 exactly, a whole number of thousandths."""
        return 100.0 * 5 / tl.SIZE

    def test_T852_an_old_trace_line_at_the_floor_is_excused_and_a_play_there_is_not_false(self):
        """A 3-place trace (every load a whole number of thousandths): one line at 0.400, thrust's
        floor at a size of 5 % (`master_for_5`), with nothing played is "at the floor" (the trace of Dec 15 at +3035.266 s, where the
        service's own load was 0.27461); a line at 0.401 clears the band and is missing unplayed;
        a play over lines at 0.400 is not false; a stretch at 0.400 left unplayed after a play is
        at the floor."""
        self.settings(self.master_for_5(), stiffness=0)
        code, text = self.read(Flight(seconds=12.0).at(2.0, 2.0625, load=0.4))
        self.assertEqual((code, self.findings(text)), (0, []), text)
        self.assertIn("thrust at the floor at +2.000 s", self.excused(text))
        self.assertIn("written to 3 places: a line within 0.0005 of a floor is at it", text)
        code, text = self.read(Flight(seconds=12.0).at(2.0, 2.0625, load=0.401))
        self.assertEqual([x[2:4] for x in self.findings(text)], [["missing", "thrust"]], text)
        played = Flight(seconds=12.0).at(2.0, 4.0, load=0.4)
        code, text = self.read(played.play(2.03, "thrust", "thrust", 500).end(4.03, "thrust"))
        self.assertEqual((code, self.findings(text)), (0, []), text)
        # a spell whose last second reads 0.400, the play stopped at its start (the trace of
        # Dec 15 at +3273.656 s: thrust's floor then 0.275, the service's own load 0.27499 falling): at the floor
        ended = Flight(seconds=12.0).at(2.0, 3.0, load=0.41).at(3.0, 4.0, load=0.4)
        code, text = self.read(ended.play(2.03, "thrust", "thrust", 500).end(3.03, "thrust"))
        self.assertEqual((code, self.findings(text)), (0, []), text)
        self.assertIn("thrust at the floor at +3.030 s", self.excused(text))

    def test_T852_a_trace_at_5_places_is_judged_by_its_exact_load(self):
        """A trace with a load that is not whole thousandths is read at LOAD_PLACES: a line at
        0.4001 (thrust 1.0007 % of a size of 5) unplayed is missing, where a 3-place reading would have it at the
        floor; a line at 0.40000 is at the floor to half a unit of the fifth place."""
        self.settings(self.master_for_5(), stiffness=0)
        code, text = self.read(Flight(seconds=12.0).at(2.0, 2.0625, load=0.4001)
                               .at(8.0, 9.0, load=0.10001))
        self.assertEqual([x[2:4] for x in self.findings(text)], [["missing", "thrust"]], text)
        self.assertIn("written to 5 places: a line within 5e-06 of a floor is at it", text)
        code, text = self.read(Flight(seconds=12.0).at(2.0, 2.0625, load=0.4)
                               .at(8.0, 9.0, load=0.10001))
        self.assertEqual((code, self.findings(text)), (0, []), text)
        self.assertIn("thrust at the floor at +2.000 s", self.excused(text))
        self.assertEqual(flight.LOAD_PLACES, service.LOAD_PLACES)

    def shared_flight(self, cap=None, spring_cap=16.67, size=30, event=None):
        """Buffet at full (q at Q_MAX) the whole flight, played; thrust at 1.12 % (load 0.278 at a
        size of 30) from 2 to 4 s, not played; the spring played over it. Under a 40 % cap the spring's
        16.67 leaves 23.33 for buffet 30 and thrust 1.12: a factor of 0.75 puts thrust at 0.84, under
        1 % (the trace of Dec 15 at +691.672 s). `cap`: the log's start lines carry the sizes; with
        none the reader takes today's size, and the load is 1.12 % of that."""
        load = 0.25 + 0.75 * 1.12 / (size if cap is not None else tl.SIZE)
        f = Flight(seconds=12.0).at(0.0, 12.0, q=flight.Q_MAX).at(2.0, 4.0, load=round(load, 5))
        f.play(0.03, "buffet", "buffet", 500)
        f.play(2.03, "stiffness", "g_force", 500).end(4.03, "stiffness")
        if event is not None:
            f.at(10.0, 11.0, warn_hit="MAJOR_ON").play(10.03, "hit", "hit", 80, magnitude=event)
        if cap is not None:
            for line in f.log:
                if line["event"] == "start":
                    line.update(cap=cap, spring_cap=spring_cap, size=size)
        return f

    def test_T852_a_bed_the_shared_factor_puts_under_1_pct_is_excused_when_the_cap_is_known(self):
        code, text = self.read(self.shared_flight(cap=40))
        self.assertEqual((code, self.findings(text)), (0, []), text)
        self.assertIn("thrust shared at +2.000 s", self.excused(text))
        self.assertIn("under the cap the effect log's, 40 %", text)
        code, text = self.read(self.shared_flight(cap=75))       # room for both: missing
        self.assertEqual([x[2:4] for x in self.findings(text)], [["missing", "thrust"]], text)
        code, text = self.read(self.shared_flight(cap=40, spring_cap=5))      # 35 >= 31.12
        self.assertEqual([x[2:4] for x in self.findings(text)], [["missing", "thrust"]], text)

    def test_T852_a_log_with_no_cap_uses_todays_limits_only_at_todays_size(self):
        """No `cap` on the log's lines: today's limits.HARD_CAP_PCT when the flight's size is
        today's SIZE_PCT (T850's (b)); a flight at a larger one is not restated and reads as before.
        The limits are patched to the shape of Dec 15's (a cap of 4/3 of the size, the spring 5/9 of it),
        where buffet, thrust and the spring do not fit, then to a cap with room for all three."""
        cap = 4 * tl.SIZE / 3
        with mock.patch.object(limits, "HARD_CAP_PCT", cap), \
                mock.patch.object(limits, "SPRING_CAP_PCT", 5 * tl.SIZE / 9):
            code, text = self.read(self.shared_flight())
            self.assertEqual((code, self.findings(text)), (0, []), text)
            self.assertIn("thrust shared at +2.000 s", self.excused(text))
            self.assertIn("today's, %g %% (the log records none)" % cap, text)
            code, text = self.read(self.shared_flight(event=tl.SIZE + 20))
            self.assertEqual([x[2:4] for x in self.findings(text)], [["missing", "thrust"]], text)
            self.assertIn("not restated: the log records no cap", text)
        with mock.patch.object(limits, "HARD_CAP_PCT", 2.5 * tl.SIZE):
            code, text = self.read(self.shared_flight())
            self.assertEqual([x[2:4] for x in self.findings(text)], [["missing", "thrust"]], text)

    def test_T852_the_starver_runs_the_governors_own_plan(self):
        """The reader restates no stacking of its own: a patched Governor._plan that gives every
        bed its whole size leaves the case missing."""
        def whole(_self, cap, fixed, shots, cont, springs):
            return {}, {k: v for k, v in cont.items()}
        with mock.patch.object(flight.governor.Governor, "_plan", whole):
            code, text = self.read(self.shared_flight(cap=40))
        self.assertEqual([x[2:4] for x in self.findings(text)], [["missing", "thrust"]], text)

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

    def test_T1082_the_ships_word_beats_the_knob_and_the_traces_own_mode(self):
        """The knob on 5, the ship in MINING, the laser believed on: the laser's play is right, a
        salvage beam's is false, and the figures count the time as Mining. The line's own `mode`
        (what the effects used) does not move the judge."""
        for hum, code, words in (("laser", 0, "No false and no missing play"),
                                 ("beam", 1, "false    beam")):
            f = Flight()
            f.at(0.0, 20.0, knob=5, op_mode="MINING", mode="salvage")
            f.at(4.0, 8.0, tools=tools("press", laser=True))
            f.play(4.03, hum, "laser" if hum == "laser" else "beam scrape").end(8.03, hum)
            got, text = self.read(f)
            self.assertEqual(got, code, text)
            self.assertIn(words, text)
            self.assertIn("Mining: 19.9 s in the mode", text)
            self.assertNotIn("Salvage: ", text)
        # no word, or TURRET: the knob's mode, as every trace before this one
        for word in (None, "TURRET"):
            f = Flight()
            f.at(0.0, 20.0, knob=5, op_mode=word)
            f.at(4.0, 8.0, tools=tools("press", beams=("focused",)))
            f.play(4.03, "beam", "beam scrape").end(8.03, "beam")
            self.assertEqual(self.read(f)[0], 0, word)

    def test_T1082_a_touchdown_is_judged_at_landed_and_not_in_the_air(self):
        def flight_(play, **kw):
            f = Flight()
            f.at(0.0, 20.0, gear="DEPLOYED", mode="guns", radar_altitude_m=1.6)
            f.at(6.0, 10.0, vertical_speed_mps=-1.0)
            f.at(10.0, 20.0, landed=True)
            f.at(0.0, 20.0, **kw)
            return f if play is None else f.play(play, "touchdown", "touchdown", 120)
        self.assertEqual(self.read(flight_(10.03))[0], 0)
        code, text = self.read(flight_(8.0))                # 2 s before the contact
        self.assertEqual(code, 1)
        self.assertIn("+8.000 s  false    touchdown", text)
        self.assertIn("+10.000 s  missing  touchdown", text)
        self.assertEqual(self.read(flight_(None))[0], 1)
        for kw in ({"gear": "RETRACTED"}, {"vertical_speed_mps": -0.29}, {"landed": None}):
            self.assertEqual(self.read(flight_(None, **kw))[0], 0, kw)
        # a trace from before T1082 (no `mode`) is not judged on it
        f = Flight()
        f.at(10.0, 20.0, landed=True).play(8.0, "touchdown", "touchdown", 120)
        code, text = self.read(f)
        self.assertEqual(code, 0)
        self.assertIn("the trace has no mode", text)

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


WIDE_INPUTS = {"esp": True, "g_safe": True, "warn_prox": "NOMINAL", "warn_shld": "NOMINAL",
               "power_powerplants": True, "power_shields": True, "power_sensors": True,
               "lights_on": False, "lamp": False, "boost_reserves": 1.0, "fuel_hydrogen": 0.9}


def wide(f):
    """A made flight with section 13.16.6's fields: the eleven Inputs fields, quiet, and the
    trace's `tunnel`, `tunnel_g` and `rush` beside `load`."""
    for line in f.snaps:
        line["inputs"].update(WIDE_INPUTS)
        line.update({"tunnel": False, "tunnel_g": None, "rush": False})
    return f


def dropped(f, s, effect, why):
    f.play(s, effect, why + " (dropped)", None)
    f.log[-1].update(sent=False, magnitude=None)
    return f


TUNNEL = (20.5, 44.125)          # wider_flight's tunnel: opened by 203.94 G, closed by the speed


def wider_flight():
    """Section 13.16.4's cues each lit once and played 30 ms later, a tunnel and a ground-rush
    spell, every value invented. At 1.0 s the power plant and the headlights change in one
    snapshot: `power on` plays and `lights` is dropped by the chooser (logged "sent": false)."""
    f = wide(Flight(seconds=50.0))
    f.at(0.5, 1.0, power_powerplants=False).at(1.0, 50.0, lights_on=True)
    f.play(1.03, "power", "power on", 450)
    dropped(f, 1.03, "switch", "lights")
    f.at(3.0, 3.5, warn_prox="MINOR_ON").play(3.03, "proximity", "proximity", 30)
    f.at(5.0, 5.5, warn_prox="MAJOR_ON").play(5.03, "proximity", "proximity major", 50)
    f.at(6.0, 7.0, warn_shld="MAJOR_ON")
    f.play(6.03, "shields", "shields down", 240).play(7.03, "shields", "shields up", 100)
    f.at(8.0, 9.0, master="NAV").play(8.03, "master_mode", "to nav", 180)
    f.play(9.03, "master_mode", "to scm", 100)
    f.at(10.0, 14.0, atmospheric_density=1.2)
    f.play(10.03, "air_edge", "air edge", 90).play(14.03, "air_edge", "air edge", 90)
    f.at(11.0, 12.0, boost_reserves=0.3).play(12.03, "boost_ready", "boost ready", 40)
    f.at(12.5, 13.0, landed=True).play(13.03, "liftoff", "liftoff", 80)
    f.press(15.0, 20).rig_at(15.0, 15.5, ab6_held=[20]).play(15.53, "ping", "ping", 400)
    f.at(16.0, 50.0, lamp=True).play(16.03, "switch", "night vision", 20)
    f.at(16.5, 17.0, fuel_hydrogen=0.26).at(17.0, 17.5, fuel_hydrogen=0.24)
    f.at(17.5, 18.0, fuel_hydrogen=0.12).at(18.0, 50.0, fuel_hydrogen=0.09)
    f.play(17.03, "fuel", "fuel quarter", 400).play(18.03, "fuel", "fuel tenth", 400)
    # 13.21.3 AP1: the swell AP_CONFIRM_S after the fall (the line 0.25 s after it), not at it
    f.at(19.0, 19.5, esp=False, g_safe=False).play(19.28, "autopilot", "autopilot", 240)
    # the tunnel: NAV from 20.0; 203.94 G at 20.5; the speed settles 2 snapshots later and stands
    # until 44.0; G 30 inside (the bed from 21.0); the trace's own tunnel_g 10, then 20 from 30.0
    f.at(20.0, 50.0, master="NAV").play(20.03, "master_mode", "to nav", 180)
    f.at(20.5, 20.5625, g_force=203.94, speed_mps=140.0).at(20.5625, 20.625, speed_mps=150.0)
    f.at(20.5625, 44.0, g_force=30.0).at(20.625, 44.0, speed_mps=166.2)
    f.at(44.0, 50.0, speed_mps=200.0)
    f.at(20.5, 44.125, tunnel=True, load=0.8)          # thrust and stiffness not wanted inside
    f.at(21.0, 30.0, tunnel_g=10.0).at(30.0, 44.125, tunnel_g=20.0)
    f.play(20.53, "tunnel", "tunnel entry", 240)
    f.play(21.03, "tunnel", "tunnel", 500).play(44.155, "tunnel", "tunnel exit", 150)
    f.end(44.155, "tunnel")

    def x(t):                       # the stick: 0.4 % on x inside the bed, 0.1 % before it
        wiggle = 0.002 if 21.0 <= t < 44.125 else 0.0005
        return 0.5 + (wiggle if round(t / 0.05) % 2 else -wiggle), 0.5
    f.stick(15.5, 45.0, x)
    # the ground rush: 21 m at 20 m/s down, then 18 m at 22, then 30 m at 9 (clear 0.3 s later)
    f.at(46.0, 46.5, radar_altitude_m=21.0, vertical_speed_mps=-20.0)
    f.at(46.5, 47.0, radar_altitude_m=18.0, vertical_speed_mps=-22.0)
    f.at(47.0, 48.0, radar_altitude_m=30.0, vertical_speed_mps=-9.0)
    f.at(46.0, 47.3125, rush=True)
    f.play(46.03, "ground_rush", "ground rush", 500).end(47.34, "ground_rush")
    return f


class WiderSet(unittest.TestCase):
    """Stage E7c (RW8): section 13.16.4's thirteen found again from the trace's own inputs and
    presses, paired with the effect log's plays within 150 ms, a dropped cue counted apart."""
    setUp, tearDown = FlightTests.setUp, FlightTests.tearDown
    read, findings = FlightTests.read, FlightTests.findings

    def rows(self, text):
        return {ln.split()[0]: ln.split()[1:7] for ln in text.splitlines()
                if ln.split() and ln.split()[0] in flight.WIDER}

    def test_RW8_a_clean_flight_with_one_dropped_cue_exits_0_and_counts_the_drop(self):
        code, text = self.read(wider_flight())
        self.assertEqual(code, 0, text)
        self.assertEqual(self.rows(text), {      # plays, signals, missing, false, excused, dropped
            "tunnel": ["3", "3", "0", "0", "0", "0"], "proximity": ["2", "2", "0", "0", "0", "0"],
            "ground_rush": ["1", "1", "0", "0", "0", "0"],
            "autopilot": ["1", "1", "0", "0", "0", "0"], "shields": ["2", "2", "0", "0", "0", "0"],
            "master_mode": ["3", "3", "0", "0", "0", "0"], "power": ["1", "1", "0", "0", "0", "0"],
            "air_edge": ["2", "2", "0", "0", "0", "0"], "liftoff": ["1", "1", "0", "0", "0", "0"],
            "boost_ready": ["1", "1", "0", "0", "0", "0"], "ping": ["1", "1", "0", "0", "0", "0"],
            "switch": ["1", "2", "0", "0", "0", "1"], "fuel": ["2", "2", "0", "0", "0", "0"]})
        self.assertIn("Dropped by the effects' chooser and logged, so answered (section 13.16.5): "
                      "lights at +1.000 s.", text)
        self.assertIn('1 cue the effects dropped ("sent": false) left out, not plays', text)
        self.assertNotIn("answered no signal", text)
        self.assertNotIn("not judged", text.split("Not judged")[0].split("\ntunnel ")[1])

    def test_RW8_a_missing_tunnel_exit_and_a_proximity_with_no_lighting_exit_1_named(self):
        f = wider_flight()
        f.log = [o for o in f.log if o["why"] != "tunnel exit"]
        f.play(30.0, "proximity", "proximity", 30)
        code, text = self.read(f)
        self.assertEqual(code, 1, text)
        self.assertEqual([x[:5] for x in self.findings(text)],
                         [["+30.000", "s", "false", "proximity", "no"],
                          ["+44.125", "s", "missing", "tunnel", "exit"]])

    def test_the_figures_of_the_tunnel_and_the_ground_rush_worked_out_by_hand(self):
        code, text = self.read(wider_flight())
        part = text.split("Tunnels and ground rush (section 13.16; evidence, no pass mark):\n")[1]
        # tunnel_g: the trace's own, 144 lines at 10 (21.0 to 30.0) and 226 at 20; the bed's size
        # SIZE x (g - 5) / 40 (2.5 and 7.5 at a size of 20)
        bed = "%.1f" % (tl.SIZE * (20 - 5) / 40)
        self.assertEqual(part.split("\n\n")[0].splitlines(), [
            "Tunnel at +20.500 s: 23.62 s, closed by the speed; the opening reading 203.9 G; 2 "
            "snapshots (0.125 s) from it to the speed standing still",
            "  tunnel_g: median 20.0, nine in ten 20.0, largest 20.0 (370); the bed's size: "
            "median {0} %, nine in ten {0} %, largest {0} % (370)".format(bed),
            "  stick p-p inside: x 0.4 %, y 0.0 %; in the 5 s before: x 0.1 %, y 0.0 %",
            "Ground rush at +46.000 s: 1.31 s; lowest radar altitude 18.0 m; largest sink "
            "22.0 m/s"])
        self.assertEqual(code, 0, text)
        f = wider_flight().at(21.0, 25.0, tunnel_g=None)     # no own reading: the restated filter
        snaps = flight.read_trace(f.write(self.data))[0]
        keys = flight.read_trace(f.write(self.data))[2]
        tun = flight.wider(snaps, keys).tunnels[0]
        g = flight.tunnel_figures(snaps, [], tun)["g"]
        self.assertAlmostEqual(g[2], 30.0 * (1 - 2.718281828 ** (-(25.0 - 20.5625) / 0.3)), 3)
        self.assertEqual(g[3], 370)
        self.assertEqual(flight._nine_in_ten(list(range(1, 11))), 9)
        self.assertEqual(flight._nine_in_ten(list(range(1, 12))), 10)

    def test_thrust_and_stiffness_are_expected_inside_a_tunnel_only_with_no_tunnel(self):
        f = wider_flight()
        f.play(20.53, "thrust", "thrust", 500).end(44.155, "thrust")
        code, text = self.read(f)
        self.assertEqual([x[2:4] for x in self.findings(text)], [["false", "thrust"]])
        f = wider_flight().at(20.5, 20.5625, g_force=100.0)    # under 150 G: no tunnel opens
        code, text = self.read(f)
        self.assertIn(["missing", "stiffness"], [x[2:4] for x in self.findings(text)])
        self.assertIn(["missing", "thrust"], [x[2:4] for x in self.findings(text)])
        self.assertIn(["false", "tunnel"], [x[2:4] for x in self.findings(text)])

    def test_a_tunnel_under_20_s_closes_silently_and_one_in_scm_never_opens(self):
        f = wide(Flight(seconds=10.0)).at(1.0, 10.0, master="NAV")
        f.at(2.0, 2.0625, g_force=203.94).at(2.0, 6.0, speed_mps=166.2).at(6.0, 10.0, speed_mps=90.0)
        f.play(1.03, "master_mode", "to nav", 180).play(2.03, "tunnel", "tunnel entry", 240)
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertIn("closed silently, by the speed under 20 s", text)
        f.play(6.155, "tunnel", "tunnel exit", 150)
        code, text = self.read(f)
        self.assertEqual([x[2:5] for x in self.findings(text)], [["false", "tunnel", "exit"]])
        f = wide(Flight(seconds=10.0)).at(2.0, 2.0625, g_force=203.94)        # SCM: nothing
        self.assertEqual(self.read(f)[0], 0)
        self.assertNotIn("Tunnel at", self.read(f)[1])

    def test_gunfire_is_not_expected_while_the_alarm_is_on(self):
        # the trigger held in guns mode only while the alarm is on (46.0 to 47.3125): no gunfire
        f = wider_flight().rig_at(46.0, 47.3125, ab6_held=[1]).at(45.0, 50.0, master="SCM")
        f.play(45.03, "master_mode", "to scm", 100)
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        # with the alarm off in settings, gunfire keeps its slot: due, and missing
        (self.data / "settings.json").write_text(json.dumps(
            {"effects": {"ground_rush": {"on": False, "strength": 100}}}), encoding="utf-8")
        f.log = [o for o in f.log if o["effect"] != "ground_rush"]
        code, text = self.read(f)
        self.assertEqual([x[:4] for x in self.findings(text)],
                         [["+46.000", "s", "missing", "gunfire"]])
        # and a gunfire play inside the alarm is false
        (self.data / "settings.json").unlink()
        f = wider_flight().at(45.0, 50.0, master="SCM").play(45.03, "master_mode", "to scm", 100)
        f.play(46.53, "gunfire", "gunfire", 500).end(47.0, "gunfire")
        code, text = self.read(f)
        self.assertEqual([x[2:4] for x in self.findings(text)], [["false", "gunfire"]])

    def test_a_cue_with_no_room_is_excused_and_a_stray_drop_is_noted(self):
        f = wider_flight().at(9.0, 50.0, gear="DEPLOYING").play(8.99, "gear", "gear", 100)
        f.log = [o for o in f.log if o["why"] != "to scm"]
        dropped(f, 25.0, "proximity", "proximity")
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertIn("to scm no room at +9.000 s", text)
        self.assertIn("1 of them answered no signal of their own within 150 ms", text)

    def test_proximity_keeps_its_two_gaps_and_is_none_when_landed(self):
        # a second minor inside 3 s is none; a major 1 s after a major is none, 2 s after is one
        self.assertEqual(self._run({}), {})
        self.assertEqual(self._run({
            (2.0, 2.5): {"warn_prox": "MINOR_ON"}, (3.0, 3.5): {"warn_prox": "MINOR_ON"},
            (4.0, 4.5): {"warn_prox": "MAJOR_ON"}, (5.0, 5.5): {"warn_prox": "MAJOR_FLASHING"},
            (6.0, 6.5): {"warn_prox": "MAJOR_ON"},
            (9.0, 9.5): {"warn_prox": "MINOR_ON"}, (8.5, 12.0): {"landed": True}}),
            {"proximity": [2.0], "proximity major": [4.0, 6.0]})

    def test_a_candidate_outside_the_gate_still_moves_its_gap(self):
        # a minor lighting at 2.0 while the state is `ready` is no signal, but its rule's gap
        # moves: the one at 3.0 (inside 3 s) is none either; the one at 6.0 is one
        self.assertEqual(self._run({(2.0, 2.5): {"warn_prox": "MINOR_ON", "state": "ready"},
                                    (3.0, 3.5): {"warn_prox": "MINOR_ON"},
                                    (6.0, 6.5): {"warn_prox": "MINOR_ON"}}),
                         {"proximity": [6.0]})

    def test_the_kinds_axes_and_ranks_are_13_16_4s(self):
        plan = {"tunnel entry": "y0", "tunnel bed": "x2", "tunnel exit": "y0", "proximity": "x0",
                "proximity major": "x0", "ground rush": "y1", "autopilot": "y0",
                "shields up": "x0", "shields down": "x0", "to nav": "y0", "to scm": "y0",
                "power on": "y0", "air edge": "x0", "liftoff": "y0", "boost ready": "y0",
                "ping": "x0", "lights": "y0", "night vision": "y0", "fuel quarter": "y0",
                "fuel tenth": "y0"}
        self.assertEqual({k.name: k.axis + str(k.rank) for k in flight.KINDS
                          if k.effect in flight.WIDER}, plan)
        # and the axis is what "no room" reads: a proximity under a hit (x) is excused
        f = wider_flight().at(30.0, 31.0, warn_prox="MINOR_ON", warn_hit="MAJOR_ON")
        f.play(29.99, "hit", "hit", 80)
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertIn("proximity no room at +30.000 s", text)

    def test_boost_ready_needs_the_reserves_at_0_995_and_the_boost_off(self):
        self.assertEqual(self._run({(2.0, 3.0): {"boost_reserves": 0.4},
                                    (3.0, 5.0): {"boost_reserves": 0.95},
                                    (5.0, 6.0): {"boost_reserves": 0.996, "boost_engaged": True},
                                    (6.0, 12.0): {"boost_reserves": 0.996}}),
                         {"boost ready": [6.0]})

    def test_a_trace_from_before_section_13_16_is_not_judged_on_the_master_mode(self):
        f = Flight().at(5.0, 20.0, master="NAV")        # E6's lines: `master`, no `tunnel` key
        code, text = self.read(f)
        self.assertEqual(code, 0, text)
        self.assertIn("to nav (the trace has no tunnel)", text)

    def _run(self, changes):
        f = wide(Flight(seconds=12.0))
        for (a, b), values in changes.items():
            f.at(a, b, **values)
        snaps, _st, keys, _c = flight.read_trace(f.write(self.data))
        ev = flight.wider(snaps, keys).events
        return {k: [round(t - T0, 4) for t, _d in v] for k, v in ev.items() if v}

    def test_autopilot_master_mode_switch_ping_and_fuel_rules(self):
        # autopilot: both fall together (fires); 2 snapshots apart (fires once); G-safe off 5 s
        # first (nothing); power_engines false at the snapshot before (nothing); jump and gear up
        self.assertEqual(self._run({(2.0, 2.5): {"esp": False, "g_safe": False},
                                    (4.0, 4.5): {"g_safe": False}, (4.125, 4.5): {"esp": False}}),
                         {"autopilot": [2.25, 4.375]})     # AP1: 0.2 s and more after
        self.assertEqual(self._run({(1.0, 7.0): {"g_safe": False}, (6.0, 7.0): {"esp": False},
                                    (8.0, 8.5): {"esp": False, "g_safe": False, "jump": True},
                                    (9.9375, 10.0): {"power_engines": False},
                                    (10.0, 10.5): {"esp": False, "g_safe": False}}), {})
        # master: a switch after over 1 s not known is no cue; inside 1 s of the last word it is
        self.assertEqual(self._run({(2.0, 3.25): {"master": None}, (3.25, 6.0): {"master": "NAV"},
                                    (6.0, 6.75): {"master": None},
                                    (6.75, 12.0): {"master": "SCM"}}), {"to scm": [6.75]})
        # switch: under 0.3 s apart the second is none; ping: a tap inside one line, sensors off
        got = self._run({(2.0, 12.0): {"lights_on": True}, (2.25, 12.0): {"lamp": True},
                         (3.0, 12.0): {"lights_on": False}})
        self.assertEqual(got, {"lights": [2.0, 3.0]})
        f = wide(Flight(seconds=6.0)).press(2.0, 20).press(4.0, 20).at(3.9, 6.0, power_sensors=False)
        snaps, _st, keys, _c = flight.read_trace(f.write(self.data))
        self.assertEqual([round(t - T0, 3) for t, _d in flight.wider(snaps, keys).events["ping"]],
                         [2.0])
        # fuel: a fall of 0.05 or more through a mark is none (a refuel's reading, a jump in it)
        self.assertEqual(self._run({(2.0, 3.0): {"fuel_hydrogen": 0.27},
                                    (3.0, 4.0): {"fuel_hydrogen": 0.2},
                                    (4.0, 12.0): {"fuel_hydrogen": 0.1}}), {})


class WiderAgreesWithEffects(unittest.TestCase):
    """The restated rules against effects.py's own: random made snapshots through
    `effects.wanted` (the cue chosen and the cues dropped, the tunnel open, the bed at 1 % or more,
    the alarm on) and through `flight.wider` give the same, line for line. The ping, a rig stand-in
    on the tick clock, is tested by hand above."""

    def test_random_snapshots_give_the_same_cues_tunnel_bed_and_alarm(self):
        import random
        from scffb import effects, model
        choices = {
            "warn_prox": ["NOMINAL", "MINOR_ON", "MINOR_FLASHING", "MAJOR_ON", "MAJOR_FLASHING", None],
            "warn_shld": ["NOMINAL", "MAJOR_ON", "MAJOR_FLASHING", None],
            "esp": [True, False, None], "g_safe": [True, False, None],
            "power_powerplants": [True, False, None], "power_shields": [True, False, None],
            "power_engines": [True, False, None], "lights_on": [True, False, None],
            "lamp": [True, False, None], "boost_reserves": [0.2, 0.6, 0.996, 1.0, None],
            "boost_engaged": [True, False], "fuel_hydrogen": [0.3, 0.26, 0.24, 0.2, 0.11, 0.09, None],
            "landed": [True, False, False, None], "master": ["SCM", "NAV", "NAV", None],
            "atmospheric_density": [0.0, 0.01, 1.2, 0.5, None],
            "g_force": [1.0, 30.0, 203.94, 60.0, 4.0, None],
            "radar_altitude_m": [None, 21.0, 30.0, 5.0, 0.0],
            "vertical_speed_mps": [0.0, -20.0, -9.0, -12.0, -7.0, None],
            "jump": [False, True], "gear": ["RETRACTED", "DEPLOYED", "DEPLOYING"],
            "entity_changed": [False] * 30 + [True]}
        rate = {"speed_mps": 0.002, "g_force": 0.005, "entity_changed": 0.05}
        seen = {"cues": 0, "exit": 0, "bed": 0, "rush": 0}
        for seed in range(12):
            rnd = random.Random(seed)
            values = {k: v[0] for k, v in choices.items()}
            values.update(in_vehicle=True, speed_mps=166.2)
            state, prev, lines, mine = effects.State(), None, [], []
            for i in range(3000):
                for k, v in choices.items():
                    if rnd.random() < rate.get(k, 0.06 if seed % 2 else 0.02):
                        values[k] = rnd.choice(v)
                if rnd.random() < rate["speed_mps"]:
                    values["speed_mps"] = rnd.choice([166.2, 166.5, 200.0, None, 2.0])
                if values["entity_changed"] and rnd.random() < 0.5:
                    values["entity_changed"] = False
                t = T0 + i * STEP
                inputs = model.Inputs(seq=i + 1, t=t, **values)
                cmds = effects.wanted(inputs, prev, state)
                cues = sorted([c.why for c in cmds if c.slot == effects.CUE_SLOT]
                              + [d["why"] for d in state.dropped])
                bed = any(c.effect == "tunnel" and c.continuous and c.magnitude >= 1.0
                          for c in cmds)
                mine.append((round(t, 4), cues, state.tunnel is not None, bed, state.rush_on))
                lines.append(dict(values, t=t))
                prev = inputs
            snaps = [flight.Snap(o["t"], "active", o.get) for o in lines]
            wide_ = flight.wider(snaps, set(lines[0]) | {"tunnel", "rush"})
            by_t = {}
            for kind, sigs in wide_.events.items():
                for t, _d in sigs:
                    by_t.setdefault(round(t, 4), []).append(kind)
            for (t, cues, tun, bed, rush), s in zip(mine, snaps):
                self.assertEqual(sorted(by_t.get(t, [])), cues, (seed, t - T0))
                self.assertEqual(id(s) in wide_.tunnel, tun, (seed, t - T0))
                self.assertEqual(id(s) in wide_.bed, bed, (seed, t - T0))
                self.assertEqual(id(s) in wide_.rush, rush, (seed, t - T0))
                seen["cues"] += len(cues)
                seen["exit"] += "tunnel exit" in cues
                seen["bed"] += bed
                seen["rush"] += rush
        self.assertTrue(all(seen.values()), seen)          # each part was reached


class TunnelAndCuesAgreeWithEffects(unittest.TestCase):
    """R112 (13.21.3 TN1, AP1, BO1, ST1): random made flights with tunnels, seat changes, g_force
    and speed_mps not known for 0.2 to 3 s, power-offs, ESP and G-safe falls, density steps and
    boost refills, through `effects.wanted` and through `flight.wider`: the same tunnel spans, the
    same quiet lines and the same cue candidates (the settle window's included), line for line.
    The lines are 33 to 70 ms apart, so a time rule one step off (AP_CONFIRM_S) shows."""

    def test_random_flights_give_the_same_tunnels_quiet_lines_and_candidates(self):
        import random
        from unittest import mock
        from scffb import effects, model

        def make(seed):
            rnd = random.Random(seed)
            v = {"master": "NAV", "speed_mps": 166.2, "g_force": 1.0, "landed": False,
                 "esp": True, "g_safe": True, "power_engines": True, "power_powerplants": True,
                 "jump": False, "gear": "RETRACTED", "atmospheric_density": 0.0,
                 "boost_reserves": 1.0, "boost_engaged": False, "warn_prox": "NOMINAL",
                 "in_vehicle": True, "entity_changed": False}
            lines, t = [], T0
            tunnel_until = g_none_until = v_none_until = power_until = 0.0
            for i in range(2500):
                t = round(t + (rnd.choice([STEP, 0.05, 0.07, 0.033]) if i else 0.0), 6)
                v["entity_changed"] = rnd.random() < 0.004
                if tunnel_until <= t and rnd.random() < 0.004:
                    tunnel_until = t + rnd.choice([3.0, 8.0, 21.0, 30.0])
                    v.update(g_force=203.94, master="NAV", landed=False)
                elif tunnel_until > t:
                    v["g_force"] = rnd.uniform(2.0, 60.0)
                else:
                    v["g_force"] = rnd.choice([1.0, 4.0, 9.0])
                    v["speed_mps"] = round(166.2 + rnd.uniform(-3.0, 3.0), 3)
                if rnd.random() < 0.006:
                    g_none_until = t + rnd.uniform(0.2, 3.0)
                if rnd.random() < 0.004:
                    v_none_until = t + rnd.uniform(0.2, 3.0)
                if power_until <= t and rnd.random() < 0.004:
                    power_until = t + rnd.uniform(0.5, 4.0)
                if rnd.random() < 0.02:                  # ESP and G-safe fall, often together
                    v["esp"] = rnd.choice([False, False, True, None])
                    v["g_safe"] = v["esp"] if rnd.random() < 0.7 else rnd.choice([True, False])
                elif rnd.random() < 0.03:
                    v.update(esp=True, g_safe=True)
                for name, rate, choices in (
                        ("atmospheric_density", 0.02, [0.0, 0.01, 1.2, 0.5, None]),
                        ("boost_reserves", 0.03, [0.3, 0.6, 0.996, 1.0, None]),
                        ("boost_engaged", 0.02, [True, False, False]),
                        ("warn_prox", 0.01, ["NOMINAL", "MINOR_ON", "MAJOR_ON", None]),
                        ("landed", 0.004, [False, False, True, None]),
                        ("jump", 0.01, [False, False, True]),
                        ("gear", 0.01, ["RETRACTED", "DEPLOYED"]),
                        ("master", 0.004, ["NAV", "NAV", "SCM", None])):
                    if rnd.random() < rate:
                        v[name] = rnd.choice(choices)
                if power_until > t:
                    v.update(power_engines=False, power_powerplants=rnd.random() < 0.5)
                else:
                    v.update(power_engines=True, power_powerplants=True)
                line = dict(v, t=t)
                if g_none_until > t:
                    line["g_force"] = None
                if v_none_until > t:
                    line["speed_mps"] = None
                lines.append(line)
            return lines

        seen = {"tunnels": 0, "exits": 0, "quiet": 0, "autopilot": 0, "boost ready": 0,
                "air edge": 0, "in window": 0}
        for seed in range(40):
            lines = make(seed)
            # effects: the candidates of each snapshot, the tunnel kept and its quiet
            mine_c, mine_k, mine_q, spans, opened = [], [], [], [], None
            got = []
            rules = tuple((lambda r: lambda i, p, s: got.append(r(i, p, s)) or got[-1])(r)
                          for r in effects.CUE_RULES)
            real_tunnel = effects.tunnel

            def tunnel(i, s, settling):
                word = real_tunnel(i, s, settling)
                got.append(None if word is None else (word, ()))
                return word
            state, prev = effects.State(), None
            with mock.patch.object(effects, "CUE_RULES", rules), \
                    mock.patch.object(effects, "tunnel", tunnel):
                for k, o in enumerate(lines):
                    inputs = model.Inputs(seq=k + 1, **o)
                    del got[:]
                    before = state.tunnel
                    effects.wanted(inputs, prev, state)
                    mine_c.append(sorted((w, tuple(g)) for w, g in (x for x in got if x)))
                    mine_k.append(state.tunnel is not None)
                    mine_q.append(state.tunnel is not None and state.tunnel["quiet"])
                    if before is None and state.tunnel is not None:
                        opened = o["t"]
                    elif before is not None and state.tunnel is None:
                        spans.append((round(opened, 6), round(o["t"], 6)))
                        opened = None
                    prev = inputs
            # flight: the same through wider, the candidates caught at _cue_rules and the tunnel
            theirs = []
            real_rules, real_step = flight._cue_rules, flight._tunnel_step

            def cue_rules(s, p, m, cue_t):
                out = real_rules(s, p, m, cue_t)
                theirs[-1] += [(w, tuple(g)) for w, g, _d in out]
                return out

            def step(tun, s, i, settling, tunnels):
                theirs.append([])
                word, kept = real_step(tun, s, i, settling, tunnels)
                if word is not None:
                    theirs[-1].append((word, ()))
                return word, kept
            snaps = [flight.Snap(o["t"], "active", o.get) for o in lines]
            with mock.patch.object(flight, "_cue_rules", cue_rules), \
                    mock.patch.object(flight, "_tunnel_step", step):
                wide_ = flight.wider(snaps, set(lines[0]) | {"tunnel", "rush"})
            quiet = {j for tun in wide_.tunnels for j in tun["quiet_lines"]}
            their_spans = [(round(tun["t0"], 6), round(tun["end"], 6))
                           for tun in wide_.tunnels if tun["end"] is not None]
            self.assertEqual(their_spans, spans, seed)
            for k, s in enumerate(snaps):
                where = (seed, round(s.t - T0, 4))
                self.assertEqual(sorted(theirs[k]), mine_c[k], where)
                self.assertEqual(id(s) in wide_.tunnel, mine_k[k], where)
                self.assertEqual(k in quiet, mine_q[k], where)
            seen["tunnels"] += len(spans)
            seen["exits"] += sum(1 for c in mine_c for w, _g in c if w == "tunnel exit")
            seen["quiet"] += sum(mine_q)
            for k, c in enumerate(mine_c):
                for w, _g in c:
                    if w in seen:
                        seen[w] += 1
                settle = any(lines[j]["entity_changed"] for j in range(max(0, k - 7), k + 1))
                seen["in window"] += bool(c) and settle
        self.assertTrue(all(seen.values()), seen)          # each part was reached


class QuantumAgreesWithEffects(unittest.TestCase):
    """T760: random made snapshots, with holes in time, through `effects.wanted` (the spell kept in
    `State.q_start`, the exit thump among its commands) and through `flight._jumps` give the same
    spells, start and end, and the same thumps."""

    def test_random_snapshots_give_the_same_quantum_spells_and_thumps(self):
        import random
        from scffb import effects, model
        choices = {"jump": [True, True, True, False, None], "gear": ["RETRACTED"] * 4 + ["DEPLOYED", None],
                   "landed": [False] * 4 + [True, None], "esp": [True, False, None],
                   "g_safe": [True, False, False, None]}
        seen = {"spells": 0, "thumps": 0, "silent": 0, "hole": 0, "short": 0, "blocked": 0}
        for seed in range(40):
            rnd = random.Random(seed)
            values = {"jump": False, "gear": "RETRACTED", "landed": False, "esp": True, "g_safe": True}
            state, prev, t, lines = effects.State(), None, T0, []
            mine, open_at, thumps = [], None, []
            for i in range(2500):
                for k, v in choices.items():
                    if rnd.random() < 0.02:
                        values[k] = rnd.choice(v)
                if rnd.random() < 0.01:                     # the drive's mark: ESP falls, G-safe off
                    values.update(esp=True)
                elif values["esp"] is True and rnd.random() < 0.3:
                    values.update(esp=False, g_safe=False, jump=True)
                t += STEP if rnd.random() > 0.01 else rnd.choice([1.0, 1.9, 2.1, 3.0])
                inputs = model.Inputs(seq=i + 1, t=t, in_vehicle=True, entity_changed=False,
                                      **values)
                before = state.q_start
                if before is None and values["jump"] is True and state.q_wait_false:
                    seen["blocked"] += 1
                cmds = effects.wanted(inputs, prev, state)
                if any(c.why == "quantum exit" for c in cmds):
                    thumps.append(round(t, 6))
                if before is None and state.q_start is not None:
                    open_at = state.q_start
                elif before is not None and state.q_start is None:
                    mine.append((round(open_at, 6), round(t, 6)))
                    open_at = None
                lines.append(dict(values, t=t))
                prev = inputs
            if open_at is not None:
                mine.append((round(open_at, 6), round(t, 6)))
            snaps = [flight.Snap(o["t"], "active", o.get) for o in lines]
            jumps = flight._jumps(snaps)
            self.assertEqual([(round(j.start, 6), round(j.end, 6)) for j in jumps], mine, seed)
            theirs = [round(j.end, 6) for j in jumps if j.ended is not None and not j.silent
                      and j.end - j.start >= flight.EXIT_MIN_S]
            self.assertEqual(theirs, thumps, seed)
            seen["spells"] += len(jumps)
            seen["thumps"] += len(thumps)
            for j in jumps:
                if j.silent:
                    seen["silent"] += 1
                    seen["hole"] += snaps[j.ended].get("jump") is not None
                elif j.ended is not None and j.end - j.start < flight.EXIT_MIN_S:
                    seen["short"] += 1
        self.assertTrue(all(seen.values()), seen)          # each part was reached


if __name__ == "__main__":
    unittest.main()
