"""The session recorder's reader (T220's design, stage R4): scdash/recordread.py, scdash/recordcheck.py and
`scdash.py record`. Every recording here is invented: the sample in samples/record/ (a recording, a log
with canaries, empty files named as Game Bar names its captures) and recordings built line by line in
the writer's format (`Build`), one made by `recorder.Recorder` itself. No test reads the user's
data/record or Videos folder."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import scdash_testlib  # noqa: E402,F401  (the tests' fence: test_service.GameFence; the CLI test runs scdash.py's main)
from scdash import recordcheck, recorder, recordread  # noqa: E402

TZ = timezone(timedelta(hours=-8))
SAMPLE = HERE / "samples" / "record"
RUN = "run-2026-12-03T15-41-19-123Z.jsonl"
T0 = int(datetime(2026, 12, 3, 15, 41, 19, 123000, tzinfo=timezone.utc).timestamp() * 1000)
K_CHECKS = ("K1", "K2", "K3", "K4", "K5", "K6", "K7",     # stage RC1 part R: after the 54 (test_recordcheck_k)
            "K8", "K9", "K10", "K11", "K12", "K13", "K14", "K15")    # stage RC2: after K7
CANARIES = ("CanaryHandle_Q7", "canaryshard", "CanaryOther_9", "192.0.2.77", "SECRETTITLE", "03 Dec 26", "Build(")


def copy_sample(test):
    root = Path(tempfile.mkdtemp(prefix="scdash-rr-"))
    test.addCleanup(shutil.rmtree, root, True)
    shutil.copytree(SAMPLE, root / "s")
    caps = root / "s" / "captures"
    for n in os.listdir(caps):
        m = recordread.CAPTURE_RE.fullmatch(n)
        if m:
            h = int(m["h"]) % 12 + (12 if m["ap"] == "PM" else 0)
            t = datetime(int(m["y"]), int(m["mo"]), int(m["d"]), h, int(m["mi"]), int(m["s"]), tzinfo=TZ).timestamp()
            os.utime(caps / n, (t, t))
    return root / "s"


def run_cmd(s, **kw):
    return recordread.command(s / "data", captures_folder=s / "captures", live=s / "LIVE", tz=TZ, **kw)


# ---------------------------------------------------------------------------- building recordings

BASE_TEL = {"locomotion": "SEATED", "crew_role": "PILOT", "in_vehicle": True, "vehicle_class": "MISC_Test",
            "gear": "DEPLOYED", "vtol": "RETRACTED", "lights_on": False, "speed_mps": 0.0, "landed": False,
            "power_engines": True, "power_powerplants": True, "power_shield_generators": True,
            "power_weapons": True, "warn_qdrv": "OFF", "decoys": 10, "noise": 5, "boost_engaged": False,
            "boost_reserves_frac": 1.0, "speed_limiter": False, "g_safe": False, "light_amplification": False,
            "doors_open": "CLOSED", "doors_locked": "LOCKED", "coupled": True,
            "speed_limiter_available": True, "g_safe_available": True}
BASE_BAND = {"fuel": "99%", "qt": None, "dash": False, "gear": "Down", "vtol": None, "flight": "Coupled",
             "lights": "Off", "lamp": "Off", "power": [1, 1, 1, 1], "decoys": "10", "noise": "5"}
# NAV with the engines on, ESP on: with `speed_limiter` on and `esp` off on top of these readouts' jump rule
# reads a jump (T292, T317); BASE_TEL alone is SCM with the shields up, where the limiter-ESP pair is no jump
NAV_TEL = {"warn_qdrv": "NOMINAL", "power_shield_generators": False, "power_shield_emitters": False, "esp": True}


END_AFTER_MS = 10000     # the end line this long after the last line: past any window and watch


class Build:
    """A recording in the writer's format (DESIGN §4.2), line by line, on a clock starting at T0; the
    `end` line END_AFTER_MS after the last (a window the recording does not cover reads `seen`)."""

    def __init__(self, base=True, tel=None, end=True):
        self.lines, self.seq, self.end = [], 0, end
        if base:
            self.add(0, "head", v=1, why="game appeared", rig="on", tel="on", tz="-08:00")
            self.add(100, "tel", full=1, r=dict(BASE_TEL, **(tel or {})))
            self.add(200, "page", full=1, view="now", auto="now", rule="ship", picked=False, state="In game",
                     where="Daymar", ship="Test Ship", mode="SCM", master="SCM", op=None, stale=False,
                     verified=False, balance=True, band=dict(BASE_BAND), alerts=[], clients=1)

    def add(self, m, k, t=None, **f):
        """A line at `m`. Its `t` is worked out at write() as the writer stamps it: T0 + m plus the step
        of the latest `sync` at or before it (a sync given its own `t` steps the clock)."""
        self.lines.append(dict({"t": t, "m": m, "k": k}, **f))
        return self

    def press(self, d, b, m, hold=100, fg="game"):
        self.seq += 1
        self.add(m, "btn", d=d, b=b, v=1, seq=self.seq, fg=fg, est=1, gap=0)
        if hold is not None:
            self.seq += 1
            self.add(m + hold, "btn", d=d, b=b, v=0, seq=self.seq, fg=fg, est=1, gap=0)
        return self

    def tel(self, m, **r):
        return self.add(m, "tel", r=r)

    def page(self, m, **f):
        return self.add(m, "page", **f)

    def write(self, folder, name=RUN):
        folder.mkdir(parents=True, exist_ok=True)
        lines, shift = [], 0
        for x in sorted(self.lines, key=lambda y: y["m"]):
            if x["k"] == "sync" and x["t"] is not None:
                shift = x["t"] - (T0 + x["m"])
            lines.append(dict(x, t=T0 + x["m"] + shift if x["t"] is None else x["t"]))
        if self.end:
            last = max((x["m"] for x in lines), default=0) + END_AFTER_MS
            lines.append({"t": T0 + last + shift, "m": last, "k": "end", "why": "tail over", "lines": len(lines) + 1,
                          "bytes": 0, "dropped": 0})
        p = folder / name
        p.write_bytes("".join(json.dumps(x, separators=(",", ":")) + "\n" for x in lines).encode())
        return p


class Case(unittest.TestCase):
    def folder(self):
        d = Path(tempfile.mkdtemp(prefix="scdash-rr-"))
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def ctx(self, b, log=None, preflight=None, caps=None, vtol_before=("MISC_Test",)):
        rec = recordread.Recording(b.write(self.folder()))
        return recordcheck.Context(rec, log, preflight, caps, TZ, vtol_before)


# ---------------------------------------------------------------------------- the outputs, pinned

EXPECTED_LIST = """\
Recording                              Local start            Length          Lines Dropped  Ended                    Log                                Captures
run-2026-12-03T15-41-19-123Z.jsonl     12/03/2026 7:41:19 AM  1 min 10 s         32       0  service stopped          by the recording's log line        3
"""

EXPECTED_TEXT = """\
Recording run-2026-12-03T15-41-19-123Z.jsonl
Started   12/03/2026 7:41:19 AM    ended 7:42:29 AM (service stopped)    1 min 10 s
Rig on    Telemetry on    Lines 32
Log       by the recording's log line
Captures  <CAPTURES>

SVC   07:41:19.123  recording opened (game appeared), rig on, telemetry on
LOG   07:41:20.512  session start build 13220821
LOG   07:41:21.000  joystick index 1, device AB6
SVC   07:41:21.002  log session (build 13220821)
LOG   07:41:21.100  joystick index 2, device MTQ
RIG   07:41:21.123  MTQ found
RIG   07:41:21.223  AB6 found
RIG   07:41:21.623  MTQ held 17 22 26 28 30 43 49
TEL   07:41:22.123  crew_role PILOT, decoys 48, gear DEPLOYED, in_vehicle true, landed true, lights_on false, \
locomotion SEATED, noise 5, power_engines true, power_powerplants true, power_shield_generators true, speed_mps 0, \
vehicle_class DRAK_Golem, vtol RETRACTED, warn_qdrv OFF
PAGE  07:41:22.223  alerts [], auto now, balance true, band true, band.dash false, band.decoys 48, band.flight Coupled, \
band.fuel 99%, band.gear Down, band.lamp Off, band.lights Off, band.noise 5, band.power 1 1 1 1, clients 1, master SCM, \
mode SCM, picked false, rule ship, ship Drake Golem, stale false, state In game, verified false, view now, where Daymar
LOG   07:41:23.000  spawned
RIG   07:41:29.123  MTQ 27  no release  game
TEL   07:41:30.023  lights_on true
PAGE  07:41:30.123  band.lights On
RIG   07:41:39.123  MTQ 18  held 1004 ms  game
RULE  07:41:39.173  MTQ 18 in: - to MSL (SCM)
PAGE  07:41:39.223  mode SCM/MSL, op MSL
RIG   07:41:40.123  MTQ 19  no release  game
RULE  07:41:40.173  MTQ 19 in: MSL to SCN (SCM)
PAGE  07:41:40.223  mode SCM/SCN, op SCN
CAP   07:41:45.000  capture: Star Citizen
RIG   07:41:49.123  AB6 4  held 142 ms  game
RULE  07:41:49.173  AB6 4 in: SCN to ? (SCM)
PAGE  07:41:49.223  mode SCM/?, op ?
LOG   07:41:50.000  crime against you
RIG   07:41:59.123  MTQ RY moved to 0.43 (2.2 s)  game
CAP   07:42:00.000  capture: another window
CAP   07:42:10.000  capture: SC Dashboard
TEL   07:42:20.123  landed false, speed_mps 12
TEL   07:42:22.123  speed_mps 20
SVC   07:42:23.123  window opened
SVC   07:42:29.123  recording ended (service stopped), 32 lines, 0 dropped
LOG   07:42:30.000  quit
"""

EXPECTED_STATS = {"buttons": {"AB6 4": {"count": 1, "shortest": 142, "median": 142, "longest": 142},
                              "MTQ 18": {"count": 1, "shortest": 1004, "median": 1004, "longest": 1004},
                              "MTQ 19": {"count": 1, "shortest": None, "median": None, "longest": None},
                              "MTQ 27": {"count": 1, "shortest": None, "median": None, "longest": None}},
                  "devices": {"AB6": {"polls": 200, "full": 0, "maxgap": 31, "p95": 61}},
                  "knob_skips": [], "knob_unjudged": [], "unexplained_master_flips": [], "flips_unjudged": [],
                  "vtol": {"DRAK_Golem": {"words": ["RETRACTED"], "went_out": 0, "to_deployed_unpowered": 0, "row": False}}}
SAMPLE_CHECKS = {"1": "agreed", "2": "agreed", "5": "consistent", "7": "noted", "12": "consistent", "13": "seen",
                 "14": "seen", "15": "agreed", "27": "seen", "28": "seen", "M1": "agreed", "M2": "seen", "M11": "agreed"}


class Outputs(unittest.TestCase):
    def setUp(self):
        self.s = copy_sample(self)

    def test_list_pinned(self):
        self.assertEqual(run_cmd(self.s, list_=True), EXPECTED_LIST)

    def test_text_pinned(self):
        out = run_cmd(self.s).replace(recordread.shown(self.s / "captures"), "<CAPTURES>")
        self.assertEqual(out, EXPECTED_TEXT)

    def test_json_pinned(self):
        doc = json.loads(run_cmd(self.s, json_=True))
        self.assertEqual(set(doc), {"recording", "entries", "captures", "checks", "bindings", "stats"})
        self.assertEqual(doc["recording"], {
            "name": RUN, "start": "2026-12-03T07:41:19.123-08:00", "end": "2026-12-03T07:42:29.123-08:00",
            "length_ms": 70000, "lines": 32, "dropped": 0, "ended": "service stopped", "clean": True, "open": False,
            "log": "by the recording's log line", "captures": 3, "problems": []})
        texts = EXPECTED_TEXT.split("\n\n", 1)[1].rstrip("\n").split("\n")
        self.assertEqual(["%-4s  %s  %s" % (e["src"], e["t"][11:23], e["text"]) for e in doc["entries"]], texts)
        self.assertEqual(doc["stats"], EXPECTED_STATS)
        self.assertEqual([(c["title"], c["file"], c["inside"]) for c in doc["captures"]],
                         [("Star Citizen", "Star Citizen  12_3_2026 7_41_45 AM.png", True), ("another window", None, True),
                          ("SC Dashboard", "SC Dashboard 12_3_2026 7_42_10 AM.png", True)])
        # the press 7 s after the stream's first readings: the power plants' first value counts as a change
        # inside SLOW_MS (T262 round 3: a power-up just before the recording began is not seen either)
        lights = [b for b in doc["bindings"] if b["control"] == "js2_button27"][0]
        self.assertEqual((lights["verdict"], lights["presses"][0]["why"]), ("seen", recordcheck.GUARD_WHY))
        # the 54, and stage RC1's checks K1 to K7 after them, each `not yet` on this recording from before RC1
        self.assertEqual(len([c for c in doc["checks"] if c["id"] not in K_CHECKS]), 54)
        self.assertEqual([c["id"] for c in doc["checks"]][54:], list(K_CHECKS))
        # T262 R8 test 34: the verdicts pinned, `noted` (item 7) among them; the rest `not yet`
        self.assertEqual({c["id"]: c["verdict"] for c in doc["checks"] if c["verdict"] != "not yet"}, SAMPLE_CHECKS)

    def test_no_canary_in_any_output(self):
        outs = [run_cmd(self.s, **kw) for kw in ({}, {"json_": True}, {"list_": True}, {"checks": True},
                                                  {"checks": True, "json_": True}, {"show_all": True})]
        for out in outs:
            for c in CANARIES:
                self.assertNotIn(c, out)

    def test_the_command_line(self):
        sys.path.insert(0, str(HERE.parent))
        import scdash as _pkg  # noqa: F401
        spec = __import__("importlib.util").util.spec_from_file_location("scdash_cli", HERE.parent / "scdash.py")
        cli = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(["record", "--data", str(self.s / "data"), "--live", str(self.s / "LIVE"),
                             "--captures", str(self.s / "captures"), "--list"])
        self.assertEqual(code, 0)
        self.assertIn(RUN, buf.getvalue())
        with self.assertRaises(SystemExit):
            cli.main(["record", "nomatch", "--data", str(self.s / "data"), "--live", str(self.s / "LIVE"),
                      "--captures", str(self.s / "captures")])


class LogAndCaptures(unittest.TestCase):
    def test_the_log_whitelist(self):
        s = copy_sample(self)
        entries, ok = recordread.log_entries(s / "LIVE" / "Game.log")
        self.assertTrue(ok)
        self.assertEqual([e["kind"] for e in entries], ["session_start", "joystick", "joystick", "spawned",
                                                        "crime_against_you", "quit"])
        for e in entries:
            self.assertLessEqual(set(e), {"t", "kind"} | set(recordread.LOG_FIELDS[e["kind"]]))
        self.assertNotIn("CanaryHandle", json.dumps(entries))

    def test_captures(self):
        s = copy_sample(self)
        caps = recordread.captures(s / "captures", TZ)
        self.assertEqual([c["title"] for c in caps], ["Star Citizen", "another window", "SC Dashboard"])
        p = s / "captures" / "SC Dashboard 12_3_2026 7_42_10 AM.png"
        os.utime(p, (time.time(), time.time()))
        note = [c for c in recordread.captures(s / "captures", TZ) if c["title"] == "SC Dashboard"][0]["note"]
        self.assertIn("differs from its name", note)


# ---------------------------------------------------------------------------- the file's faults and the clock

class FileAndClock(Case):
    def test_torn_last_line_and_no_end(self):
        p = Build(end=False).press("MTQ", 27, 3000).write(self.folder())
        with open(p, "ab") as f:
            f.write(b'{"t":1,"m":5000,"k":"btn","d":"MT')
        rec = recordread.Recording(p)
        self.assertTrue(any("cut short (" in x for x in rec.problems))
        self.assertTrue(any("no end line" in x for x in rec.problems))
        self.assertEqual(len(rec.presses), 1)

    def test_an_open_span_is_cut_at_a_loss(self):
        b = Build().add(1000, "axis", d="MTQ", a="RY", s=1, fg="game").add(1500, "lost", d="MTQ")
        rec = recordread.Recording(b.write(self.folder()))
        self.assertTrue(rec.axes[0]["cut"])
        self.assertIn("cut (no end)", " ".join(e["text"] for e in recordread.entries(rec)))

    def test_a_wall_step_of_an_hour(self):
        b = Build().tel(500, lights_on=False)
        b.press("MTQ", 27, 59500, hold=1000)
        b.add(60000, "sync", t=T0 + 60000 + 3_600_000)
        b.tel(60500, lights_on=True)
        b.page(60600, band={"lights": "On"})
        rec = recordread.Recording(b.write(self.folder()))
        self.assertEqual(rec.steps, [(60000, 3_600_000)])
        self.assertTrue(any("stepped by +1:00:00.000" in x for x in rec.problems))
        self.assertEqual(rec.presses[-1]["hold"], 1000)
        self.assertEqual(rec.wall(60500), T0 + 60500 + 3_600_000)
        ctx = recordcheck.Context(rec, [{"t": T0 + 61000 + 3_600_000, "kind": "spawned"}], None, None, TZ)
        self.assertEqual([r["verdict"] for r in ctx.results], ["agreed"])
        self.assertEqual(ctx.log[0]["m"], 61000)

    def test_a_step_back_keeps_the_order(self):
        b = Build().press("MTQ", 27, 59000, hold=2000)
        b.add(60000, "sync", t=T0 + 60000 - 3_600_000)
        b.press("MTQ", 28, 62000)
        rec = recordread.Recording(b.write(self.folder()))
        ents = [e for e in recordread.entries(rec) if e["src"] == "RIG"]
        self.assertEqual([e["data"]["b"] for e in ents], [27, 28])
        self.assertEqual(rec.presses[0]["hold"], 2000)

    def test_a_recording_the_writer_made(self):
        data = self.folder()
        clock = {"wall": T0 / 1000, "mono": 10**12}
        r = recorder.Recorder(data, _Log(), clock=lambda: clock["wall"], mono_ns=lambda: clock["mono"])
        r.open("game appeared", {"rig": "on", "tel": "on"})
        mono = clock["mono"]
        r.emit("tel", mono + 10**8, {"r": dict(BASE_TEL)})
        r.emit("btn", mono + 2 * 10**9, {"d": "MTQ", "b": 27, "v": 1, "seq": 1, "fg": "game", "est": 1, "gap": 0})
        r.emit("btn", mono + 2 * 10**9 + 120 * 10**6, {"d": "MTQ", "b": 27, "v": 0, "seq": 2, "fg": "game", "est": 1, "gap": 0})
        r.close("tail over")
        r.stop()
        r.join(5)
        rec = recordread.load(recordread.find_recording(None, data), data)
        self.assertEqual(rec.problems, [])
        self.assertEqual([(p["d"], p["b"], p["hold"]) for p in rec.presses], [("MTQ", 27, 120)])
        self.assertEqual(recordread.value_at(rec.tel["vehicle_class"], 10**6), "MISC_Test")


class _Log:
    def warning(self, *a, **k):
        pass

    info = debug = error = warning


# ---------------------------------------------------------------------------- the controls' rules

PRESS = 10000            # past SLOW_MS (8 s) after the first readings at 100: the guard counts a first value as a change
LATE = 12000             # a master flip is judged only with WATCH_MS of fresh page before it (T262 R6)


def agreeing(rule, change=True):
    """A recording where every precondition of `rule` holds; the reading changes when `change`."""
    alt = rule["alts"][0]
    b = Build()
    name, before = alt[0], (alt[1][0] if alt[1] else 10)
    hold = 2500 if rule["kind"] == "hold" else 100
    if name == "master":
        before_tel, after_tel = {}, {"warn_qdrv": "NOMINAL", "power_shield_generators": False}
    else:
        before_tel = {name: before}
        if rule["kind"] == "toggle":
            after = not before
        elif rule["kind"] == "count":
            after = before - 1
        else:
            after = alt[2][0] if alt[2] else "RETRACTING"
        after_tel = {name: after}
    if before_tel:
        b.tel(1000, **before_tel)
    b.press(rule["d"], rule["b"], PRESS, hold=hold)
    if change:
        b.tel(PRESS + 800, **after_tel)
    return b


class Rules(Case):
    def verdicts(self, b, rule, **kw):
        ctx = self.ctx(b, **kw)
        return [r for r in ctx.results if r["control"] == rule["control"]]

    def test_each_rule_agrees_and_differs(self):
        for rule in recordcheck.BINDINGS:
            with self.subTest(rule=rule["control"]):
                agree, differ = ("agreed", "differed") if rule["kind"] != "none" else ("differed", "agreed")
                got = self.verdicts(agreeing(rule), rule)
                want = agree if rule["confirmed"] else "seen"
                self.assertEqual([g["verdict"] for g in got], [want], got)
                got = self.verdicts(agreeing(rule, change=False), rule)
                self.assertEqual([g["verdict"] for g in got], [differ if rule["confirmed"] and rule["differed_ok"] else "seen"], got)

    def test_each_precondition_broken_gives_seen(self):
        for rule in recordcheck.BINDINGS:
            for case in ("fg", "pilot", "pilot_end", "in_vehicle", "stale_at", "band_at", "stale_in", "after_state",
                         "other", "refused", "quiet", "again", "cut", "drop"):
                b = agreeing(rule)
                if case == "fg":
                    b.lines = [dict(x, fg="other") if x["k"] == "btn" else x for x in b.lines]
                elif case == "pilot":
                    b.tel(PRESS - 2000, crew_role="GUNNER")
                elif case == "pilot_end":                      # left the seat after the change, inside the window
                    b.tel(PRESS + 2000, crew_role="GUNNER")
                elif case == "in_vehicle":
                    b.tel(PRESS - 2000, in_vehicle=False)
                elif case == "stale_at":
                    b.page(PRESS - 500, stale=True)
                elif case == "band_at":
                    b.page(PRESS - 500, band=None)
                elif case == "again":                          # the same control again inside the window
                    b.press(rule["d"], rule["b"], PRESS + 600)
                elif case == "cut":                            # the file ends inside the window, no end line
                    b.end = False
                    b.lines = [x for x in b.lines if x["m"] <= PRESS + 900]
                elif case == "drop":                           # lines lost inside the window
                    b.add(PRESS + 400, "drop", n=12, why="queue full")
                elif case == "stale_in":
                    b.page(PRESS + 1500, stale=True)
                elif case == "after_state":
                    if rule["kind"] in ("count", "hold") or rule["alts"][0][0] == "master":
                        continue
                    alt = rule["alts"][0]
                    b.tel(1500, **{a[0]: (a[2][0] if a[2] else "RETRACTING") for a in rule["alts"]})
                    if rule["kind"] == "toggle" or rule["kind"] == "none":
                        b.tel(1500, **{alt[0]: None})
                elif case == "other":
                    other = [r for r in recordcheck.BINDINGS if r["control"] != rule["control"]][0]
                    b.press(other["d"], other["b"], PRESS + 500)
                elif case == "refused":
                    if not rule["extra"]:
                        continue
                    x = rule["extra"][0]
                    fix = {"not_landed": {"landed": True}, "engines_on": {"power_engines": False},
                           "scm": {"warn_qdrv": "NOMINAL", "power_shield_generators": False},
                           "reserves": {"boost_reserves_frac": 0.05}, "decoys_left": {"decoys": 0},
                           "powered": {"power_engines": False},
                           "noise_left": {"noise": 0}}.get(x)
                    if x == "held_2s":
                        b.lines = [dict(x2, m=PRESS + 500) if x2["k"] == "btn" and x2["v"] == 0 else x2 for x2 in b.lines]
                    elif fix:
                        b.tel(1200, **fix)
                elif case == "quiet":
                    if rule["kind"] in ("none", "count") or rule["alts"][0][0] == "master":
                        continue
                    b.lines = [x for x in b.lines if not (x["k"] == "tel" and x["m"] == 1000)]
                    alt = rule["alts"][0]
                    flip = {"set": alt[2][0] if alt[2] else None, "toggle": not alt[1][0], "hold": True}[rule["kind"]]
                    b.tel(PRESS - 3000, **{alt[0]: flip}).tel(PRESS - 300, **{alt[0]: alt[1][0]})
                with self.subTest(rule=rule["control"], case=case):
                    got = self.verdicts(b, rule)
                    self.assertEqual([g["verdict"] for g in got], ["seen"] * (2 if case == "again" else 1), got)
                    self.assertTrue(got[0]["why"])

    def test_lamp_held_past_a_tap_is_no_fault(self):
        """LAMP on A4 is the stock tap again (ISSUES item 42): only a press let go inside 0.25 s can `differ`."""
        rule = [r for r in recordcheck.BINDINGS if r["control"] == "js2_button4"][0]
        for hold, want in ((249, "differed"), (250, "seen"), (900, "seen"), (None, "seen")):
            with self.subTest(hold=hold):
                b = Build().tel(1000, light_amplification=False).press("MTQ", 4, PRESS, hold=hold)
                self.assertEqual([g["verdict"] for g in self.verdicts(b, rule)], [want])
        b = Build().tel(1000, light_amplification=False).press("MTQ", 4, PRESS, hold=900).tel(PRESS + 300, light_amplification=True)
        self.assertEqual([g["verdict"] for g in self.verdicts(b, rule)], ["agreed"])     # a change is a change

    def test_a_parked_ship_with_an_old_tel_line(self):
        b = Build()
        b.tel(1000, lights_on=False)
        b.page(590_000, clients=1)
        b.press("MTQ", 27, 600_000)
        b.tel(600_900, lights_on=True)
        rule = [r for r in recordcheck.BINDINGS if r["control"] == "js2_button27"][0]
        self.assertEqual([g["verdict"] for g in self.verdicts(b, rule)], ["agreed"])

    def test_toggle_b_up_with_the_lights_on(self):
        b = Build(tel={"lights_on": True}).press("MTQ", 27, PRESS)
        rule = [r for r in recordcheck.BINDINGS if r["control"] == "js2_button27"][0]
        got = self.verdicts(b, rule)
        self.assertEqual([g["verdict"] for g in got], ["seen"])
        self.assertIn("after-state", got[0]["why"])

    def test_49_at_a_space_brake_release_with_vtol_in(self):
        b = Build().press("MTQ", 51, PRESS - 3000, hold=2900).press("MTQ", 49, PRESS)
        rule = [r for r in recordcheck.BINDINGS if r["control"] == "js2_button49"][0]
        self.assertEqual([g["verdict"] for g in self.verdicts(b, rule)], ["seen"])

    def test_flight_ready_stays_seen_while_unconfirmed(self):
        rule = [r for r in recordcheck.BINDINGS if r["control"] == "js2_button24"][0]
        self.assertFalse(rule["confirmed"])
        got = self.verdicts(agreeing(rule), rule)
        self.assertEqual(got[0]["verdict"], "seen")
        self.assertIn("unconfirmed", got[0]["why"])

    def test_21a_taken(self):
        rule = [r for r in recordcheck.BINDINGS if r["control"] == "js2_button27"][0]
        b = agreeing(rule)
        b.lines = [dict(x, fg="dash") if x["k"] == "btn" else x for x in b.lines]
        ctx = self.ctx(b)
        self.assertEqual([r["verdict"] for r in ctx.taken], ["taken"])
        self.assertEqual(recordcheck.c21(ctx)["parts"]["a"], "taken")


# ---------------------------------------------------------------------------- the 54 items

BUCKETS = {**{str(i): "Auto" for i in (1, 2, 4, 5, 7, 8, 9, 10, 12, 15, 16, 19, 20, 26, 27, 28)},
           **{str(i): "Capture" for i in (6, 11, 13, 14, 17, 18, 23, 24)}, **{str(i): "Ask" for i in (3, 21, 22, 25)},
           **{"U%d" % i: "Auto" for i in (1, 2, 3, 11, 12, 13)}, **{"U%d" % i: "Capture" for i in (4, 6, 7, 8, 10)},
           "U5": "Ask", "U9": "Ask", "M1": "Auto", "M11": "Auto", "M12": "Auto", "M13": "Ask",
           **{"M%d" % i: "Capture" for i in range(2, 11)}}


def _joy(dev):
    return [{"t": T0 + 50, "kind": "joystick", "index": 1, "device": dev}]


def items():
    """id -> (builder, extra Context arguments, the verdict it gives when it came up)."""
    B = Build
    golem = {"vehicle_class": "DRAK_Golem"}
    lib = {"vehicle_class": "ANVL_Liberator"}
    return {
        "1": (B().add(300, "found", d="AB6"), {"log": _joy("AB6")}, "agreed"),
        "2": (B(), {}, "agreed"),
        "3": (B().add(500, "svc", what="setting", key="theme", value="blue"), {}, "seen"),
        "4": (B().add(500, "svc", what="terminal off").add(900, "svc", what="terminal ended", code=0, job_empty=True), {}, "agreed"),
        "5": (B(), {"preflight": True}, "consistent"),
        "6": (B(), {"log": [{"t": T0 + 400, "kind": "profile_loaded", "profile": "MOZA"}]}, "seen"),
        "7": (B().page(1000, stale=True), {"log": [{"t": T0 + 1500, "kind": "spawned"}]}, "noted"),
        "8": (B().tel(1000, locomotion="ON_FOOT").page(1500, band=None), {}, "consistent"),
        "9": (B().press("MTQ", 23, PRESS).tel(PRESS + 800, power_powerplants=False).page(PRESS + 900, band={"power": [0, 1, 1, 1]}), {}, "consistent"),
        "10": (B().press("MTQ", 5, PRESS).tel(PRESS + 800, warn_qdrv="NOMINAL", power_shield_generators=False), {}, "seen"),
        "11": (B(tel=lib).press("MTQ", 56, PRESS), {}, "seen"),
        "12": (B(tel=golem), {}, "consistent"),
        "13": (B().press("MTQ", 19, PRESS), {}, "seen"),
        "14": (B().press("AB6", 4, PRESS), {}, "seen"),
        "15": (B(tel={"landed": True}).add(2000, "axis", d="MTQ", a="RY", s=1, fg="game").add(3000, "axis", d="MTQ", a="RY", s=0, pos=0.5)
               .tel(4000, landed=False).tel(5000, speed_mps=3.0), {}, "agreed"),
        "16": (B().press("AB6", 12, PRESS), {}, "agreed"),
        "17": (B().press("MTQ", 57, PRESS, hold=120), {}, "seen"),
        "18": (B().press("AB6", 49, PRESS), {}, "seen"),
        "19": (B().press("AB6", 25, PRESS).tel(PRESS + 900, speed_mps=2.0), {}, "agreed"),
        "20": (B().press("AB6", 7, PRESS).tel(PRESS + 800, decoys=8).press("AB6", 9, PRESS + 20_000)
               .tel(PRESS + 20_800, noise=4), {}, "agreed"),
        "21": (B().add(500, "svc", what="keys", n=12, non_ascii=2, astral=1), {}, "seen"),
        "22": (B().page(1000, view="reference", picked=True), {}, "seen"),
        "23": (B().press("MTQ", 20, PRESS), {}, "seen"),
        "24": (B().page(1000, view="mining", scan=[2000, 4000]), {}, "seen"),
        "25": (B().page(1000, view="mining", auto="mining"), {}, "seen"),
        # T278 (fault D), T317: a jump is a spell of readouts' jump rule (NAV, the engines on, the pair), here
        # with this ship's quantum arrival by it
        "26": (B(tel=NAV_TEL).tel(1000, speed_limiter=True, esp=False)
               .page(1100, band=dict(BASE_BAND, dash=True), master="NAV").tel(6000, speed_limiter=False, esp=True),
               {"log": [{"t": T0 + 6500, "kind": "quantum_arrived", "vehicle_class": "MISC_Test"}]}, "agreed"),
        # T452 (PLAN §7): the marks as window.py writes them since T452, the launcher gone mark the launcher's
        # end itself (seen by the wait on its process), the close asked in the same turn
        "27": (B().add(500, "svc", what="launcher post").add(3000, "svc", what="launcher gone", waited=True)
               .add(3000, "svc", what="window close asked", why="launcher").add(3400, "svc", what="window closed"),
               {"log": [{"t": T0 + 100, "kind": "quit"}]}, "agreed"),
        "28": (B(), {}, "seen"),
        "U1": (B(tel={"in_vehicle": False}).tel(1000, in_vehicle=True, vehicle_class="ORIG_M80", vtol="DEPLOYED"), {}, "consistent"),
        "U2": (B().tel(1000, crew_role="GUNNER"), {}, "noted"),
        "U3": (B().tel(1000, vehicle_type="GROUND").page(1200, mode=None), {}, "consistent"),
        "U4": (B(tel=lib).press("MTQ", 8, PRESS, hold=100), {}, "seen"),          # ALT tapped (item 35; Items.test_u4_*)
        "U5": (B().press("AB6", 2, PRESS, hold=900), {}, "seen"),
        "U6": (B().press("MTQ", 21, 1000, hold=None).press("AB6", 1, PRESS), {}, "seen"),
        "U7": (B(tel={"vehicle_class": "GAMA_Hyun"}).press("MTQ", 21, 1000, hold=None).press("AB6", 24, PRESS), {}, "seen"),
        "U8": (B(tel={"vehicle_class": "DRAK_Golem_OX"}).press("MTQ", 21, 1000, hold=None).press("AB6", 17, PRESS), {}, "seen"),
        "U9": (B().press("MTQ", 1, PRESS, hold=80), {}, "seen"),
        "U10": (B(tel={"vehicle_class": "RSI_Perseus"}).press("MTQ", 53, PRESS), {}, "seen"),
        "U11": (B().add(500, "svc", what="service started", fg="game").add(900, "svc", what="actions", took_ms=800), {}, "agreed"),
        # T452 (PLAN §7): since TL-12 the launcher's close is asked with the terminal in use, and the window closes
        "U12": (B().add(500, "svc", what="window close asked", why="launcher", windows=1, own=True, in_use=True)
                .add(900, "svc", what="window closed"), {}, "agreed"),
        "U13": (B(), {"log": [{"t": T0 + 600, "kind": "contract_accepted"}]}, "seen"),
        "M1": (B().press("MTQ", 19, PRESS).page(PRESS + 100, op="SCN", mode="SCM/SCN"), {}, "agreed"),
        "M2": (B().press("AB6", 4, PRESS).add(PRESS + 50, "rule", seq=1, take="in", op=["SCN", "?"], master="SCM"), {}, "seen"),
        "M3": (B().press("AB6", 4, PRESS).add(PRESS + 50, "rule", seq=1, take="in", op=["MSL", "GUN"], master="SCM"), {}, "seen"),
        "M4": (B().press("AB6", 4, PRESS).add(PRESS + 50, "rule", seq=1, take="in", op=["MINE", "?"], master="SCM"), {}, "seen"),
        "M5": (B().press("MTQ", 18, 1000, hold=None).press("AB6", 4, PRESS)
               .add(PRESS + 50, "rule", seq=2, take="in", op=["MSL", "GUN"], master="SCM"), {}, "seen"),
        "M6": (B(tel=golem).press("MTQ", 21, PRESS), {}, "seen"),
        "M7": (B().page(1000, op="MSL").tel(PRESS, warn_qdrv="NOMINAL", power_shield_generators=False), {}, "seen"),
        "M8": (B(tel={"warn_qdrv": "NOMINAL", "power_shield_generators": False}).press("MTQ", 17, PRESS), {}, "seen"),
        "M9": (B(tel={"warn_qdrv": "NOMINAL", "power_shield_generators": False}).tel(PRESS, warn_qdrv="OFF", power_shield_generators=True), {}, "seen"),
        "M10": (B().tel(PRESS, warn_qdrv="NOMINAL", power_shield_generators=False), {}, "seen"),
        "M11": (B().press("MTQ", 18, PRESS, hold=None).press("MTQ", 19, PRESS + 1000, hold=None), {}, "agreed"),
        "M12": (B().press("MTQ", 5, LATE).tel(LATE + 800, warn_qdrv="NOMINAL", power_shield_generators=False), {}, "agreed"),
        "M13": (B().page(1000, clients=0).page(1500, clients=1), {}, "seen"),
    }


class Items(Case):
    def test_54_items_with_their_buckets(self):
        # stage RC1's checks K1 to K7 come after the 54 (test_recordcheck_k.Table)
        self.assertEqual({c["id"]: c["bucket"] for c in recordcheck.CHECKS if c["id"] not in K_CHECKS}, BUCKETS)
        self.assertEqual(len(recordcheck.CHECKS), 54 + len(K_CHECKS))

    def test_each_item_came_up(self):
        fns = {c["id"]: c for c in recordcheck.CHECKS}
        for cid, (b, kw, want) in items().items():
            with self.subTest(item=cid):
                res = recordcheck.run_checks([self.ctx(b, **kw)])
                got = [r for r in res if r["id"] == cid][0]
                self.assertEqual(got["verdict"], want, got)
                if fns[cid]["bucket"] in ("Ask",) and got["verdict"] == "seen":
                    self.assertTrue(got["ask"], got)
                if fns[cid]["bucket"] == "Capture" and got["verdict"] == "seen" and cid not in ("U6", "U7", "U8"):
                    self.assertTrue(got["ask"] and ":" in got["ask"], got)

    def test_each_item_not_yet(self):
        b = Build(tel={"vehicle_class": "MISC_Test"})
        res = {r["id"]: r["verdict"] for r in recordcheck.run_checks([self.ctx(b)])}
        for cid in res:
            with self.subTest(item=cid):
                self.assertEqual(res[cid], {"2": "agreed", "28": "seen"}.get(cid, "not yet"))

    def test_u4_counts_only_the_presses_that_fired_request_landing(self):
        # Review T488 N5: before the load of 6:33 PM on 2026-12-08 a press of ALT of 0.25 s or longer
        # fired the cargo-loading hold, not Request Landing; since that load any press fires it. The
        # recordings start on Dec 3 (T0); `load_at` steps the PC's clock so the moment `m` is the load.
        # The load's moment itself, as Game.log gives it (`MOZA.xml loaded`, review T494 F1):
        self.assertEqual(recordcheck.ALT_ON_PRESS_MS,
                         int(datetime(2026, 12, 9, 2, 33, 27, 184000, tzinfo=timezone.utc).timestamp() * 1000))

        def lib():
            return Build(tel={"vehicle_class": "ANVL_Liberator"})

        def load_at(b, m):
            return b.add(m - 5000, "sync", t=recordcheck.ALT_ON_PRESS_MS - 5000)

        hold_then_tap = lib().press("MTQ", 8, PRESS, hold=600).press("MTQ", 8, PRESS + 5000, hold=100)
        rows = (
            ("before the load, 249 ms", lib().press("MTQ", 8, PRESS, hold=249), "seen", PRESS),
            ("before the load, 250 ms", lib().press("MTQ", 8, PRESS, hold=250), "not yet", None),
            ("before the load, 600 ms", lib().press("MTQ", 8, PRESS, hold=600), "not yet", None),
            ("before the load, no release", lib().press("MTQ", 8, PRESS, hold=None), "not yet", None),
            ("1 ms before the load, 600 ms", load_at(lib(), PRESS + 1).press("MTQ", 8, PRESS, hold=600), "not yet", None),
            ("at the load, 600 ms", load_at(lib(), PRESS).press("MTQ", 8, PRESS, hold=600), "seen", PRESS),
            ("after the load, no release", load_at(lib(), PRESS - 1000).press("MTQ", 8, PRESS, hold=None), "seen", PRESS),
            ("a hold, then a tap", hold_then_tap, "seen", PRESS + 5000),
            ("another ship, a tap", Build().press("MTQ", 8, PRESS, hold=100), "not yet", None),
        )
        for name, b, want, at in rows:
            with self.subTest(row=name):
                ctx = self.ctx(b)
                got = [r for r in recordcheck.run_checks([ctx]) if r["id"] == "U4"][0]
                self.assertEqual(got["verdict"], want, got)
                if at is not None:                # the press the line and the ask name
                    self.assertEqual(recordcheck.u4(ctx)["at"], at)
                    self.assertIn(ctx.at(at), got["evidence"][0])
                    self.assertIn("At %s you pressed ALT" % ctx.at(at), got["ask"])

    def test_mode_11_and_12(self):
        skip = Build().press("MTQ", 17, 1000, hold=None).press("MTQ", 19, 3000, hold=None)
        ctx = self.ctx(skip)
        self.assertEqual(len(recordcheck.knob_skips(ctx)), 1)
        self.assertEqual(recordcheck.m11(ctx)["verdict"], "seen")             # T262 R7: the skip rule unconfirmed
        flip = Build().press("AB6", 1, 1000).tel(LATE + 3000, warn_qdrv="NOMINAL", power_shield_generators=False)
        ctx = self.ctx(flip)
        self.assertEqual(len(recordcheck.unexplained_flips(ctx)), 1)
        self.assertEqual(recordcheck.m12(ctx)["verdict"], "seen")             # T262 R6: never differed
        self.assertIn("did you switch it from the keyboard?", recordcheck.m12(ctx)["ask"])
        both = self.ctx(Build().press("AB6", 1, 1000))
        self.assertIsNone(recordcheck.m11(both))         # no knob move, no flip: not yet
        self.assertIsNone(recordcheck.m12(both))


# ---------------------------------------------------------------------------- fix round T261 (review T258)

def rule_of(control):
    return [r for r in recordcheck.BINDINGS if r["control"] == control][0]


def cap(m, title="Star Citizen"):
    return {"t": T0 + m, "title": title, "file": None, "note": None}


class FixRound(Case):
    def verdicts(self, b, control, **kw):
        return [r for r in self.ctx(b, **kw).results if r["control"] == control]

    def test_f1_a_toggle_one_way_is_not_flown(self):
        b = Build().press("MTQ", 4, PRESS).tel(PRESS + 800, light_amplification=True)
        ctx = self.ctx(b)
        lamp = [x for x in recordcheck.binding_verdicts([ctx]) if x["control"] == "js2_button4"][0]
        self.assertEqual([r["verdict"] for r in ctx.results], ["agreed"])
        self.assertEqual(lamp["verdict"], "seen")
        self.assertIn("one way only", lamp["note"])
        b.press("MTQ", 4, PRESS + 20_000).tel(PRESS + 20_800, light_amplification=False)
        lamp = [x for x in recordcheck.binding_verdicts([self.ctx(b)]) if x["control"] == "js2_button4"][0]
        self.assertEqual((lamp["verdict"], lamp["note"]), ("agreed", None))

    def test_f2_a_window_the_recording_did_not_see(self):
        cut = Build(end=False).press("MTQ", 4, PRESS)                      # no change, the file stops (T258 P1a)
        drop = Build().press("MTQ", 4, PRESS).add(PRESS + 300, "drop", n=12, why="queue full")   # (P1b)
        ends = Build(end=False).press("MTQ", 4, PRESS).tel(PRESS + 800, light_amplification=True)
        ends.add(PRESS + 1500, "end", why="tail over", lines=9, bytes=0, dropped=0)
        for b, word in ((cut, "cut short"), (drop, "dropped"), (ends, "ends inside")):
            with self.subTest(word=word):
                got = self.verdicts(b, "js2_button4")
                self.assertEqual([g["verdict"] for g in got], ["seen"], got)
                self.assertIn(word, got[0]["why"])

    def test_f3_the_evidence_gives_the_after_value(self):
        b = Build().press("AB6", 53, PRESS).tel(PRESS + 800, power_weapons=False)
        b.press("AB6", 7, PRESS + 20_000).tel(PRESS + 20_800, decoys=8)
        ev = [r["evidence"][0] for r in self.ctx(b).results]
        self.assertIn("power_weapons from true to false at", ev[0])
        self.assertIn("decoys from 10 to 8 at", ev[1])

    def test_o2_the_same_control_twice_in_the_window(self):
        b = Build().press("MTQ", 4, PRESS).press("MTQ", 4, PRESS + 600).tel(PRESS + 1300, light_amplification=True)
        got = self.verdicts(b, "js2_button4")
        self.assertEqual([g["verdict"] for g in got], ["seen", "seen"], got)

    def test_o9_a_differed_part_is_not_hidden(self):
        b = Build().press("MTQ", 23, PRESS).press("MTQ", 24, PRESS + 20_000)    # 23 nothing; 24 unconfirmed
        r = recordcheck.c9(self.ctx(b))
        self.assertEqual(r["parts"], {"left": "differed", "right": "seen"})
        self.assertEqual(r["verdict"], "differed")

    def test_o10_a_capture_covering_the_moment_drops_the_ask(self):
        b = Build().press("MTQ", 19, PRESS)
        cases = ((cap(PRESS + 2877), None), (cap(PRESS + 2877, "another window"), "ask"),
                 (cap(PRESS - 123), "ask"), (cap(PRESS + 11_000), "ask"))
        for c, want in cases:
            with self.subTest(c=c):
                got = [r for r in recordcheck.run_checks([self.ctx(b, caps=[c])]) if r["id"] == "13"][0]
                self.assertEqual(got["verdict"], "seen")
                self.assertEqual(bool(got["ask"]), want == "ask", got)
                self.assertEqual(any("covers it" in e for e in got["evidence"]), want is None)

    def test_o11_c17_c19_and_u3_have_the_preconditions(self):
        c17 = Build().press("MTQ", 57, PRESS, hold=120).page(PRESS - 500, stale=True).tel(PRESS + 800, coupled=False)
        self.assertEqual(recordcheck.c17(self.ctx(c17))["parts"]["coupled"], "seen")
        c19 = Build().press("AB6", 25, PRESS).page(PRESS - 500, stale=True).tel(PRESS + 900, speed_mps=2.0)
        self.assertEqual(recordcheck.c19(self.ctx(c19))["verdict"], "seen")
        u3 = (Build(tel={"vehicle_type": "GROUND"}).page(1200, mode=None)
              .add(2000, "axis", d="AB6", a="X", s=1, fg="other").add(3000, "axis", d="AB6", a="X", s=0, pos=0.5))
        self.assertEqual(recordcheck.u3(self.ctx(u3))["parts"]["stick"], "seen")

    def test_q1_c4_with_job_empty_null(self):
        b = Build().add(500, "svc", what="terminal off").add(900, "svc", what="terminal ended", code=0, job_empty=None)
        self.assertEqual(recordcheck.c4(self.ctx(b))["verdict"], "seen")

    def test_q3_a_step_back_of_an_hour(self):
        b = Build().add(60000, "sync", t=T0 + 60000 - 3_600_000).press("MTQ", 27, 62000)
        rec = recordread.Recording(b.write(self.folder()))
        log = [{"t": T0 + 1000, "kind": "spawned"}, {"t": T0 + 61000 - 3_600_000, "kind": "quit"}]
        ctx = recordcheck.Context(rec, log, None, [cap(62500 - 3_600_000)], TZ)
        self.assertEqual([e["m"] for e in ctx.log], [1000, 61000])
        self.assertEqual([c["m"] for c in ctx.caps], [62500])
        self.assertEqual(recordread.summary_row(rec)["length_ms"], rec.last_m)
        self.assertGreater(rec.last_m, 60000)

    def test_o5_a_hostile_line_is_skipped(self):
        data = self.folder()
        b = Build().press("MTQ", 27, PRESS)
        for f in ({"k": "btn", "d": "MTQ", "b": [1], "v": 1, "seq": 99}, {"k": "btn", "d": {"x": 1}, "b": 3, "v": 1},
                  {"k": "axis", "d": "MTQ", "a": ["RY"], "s": 1}, {"k": "btn", "d": "MTQ", "b": 4, "v": 1, "seq": {"a": 1}},
                  {"k": "held", "d": "MTQ", "b": 17}, {"k": "tel", "r": {"speed_mps": 10 ** 400}},
                  {"k": "tel", "r": {"speed_mps": float("inf")}}, {"k": "tel", "r": {"vehicle_class": {"a": 1}}},
                  {"k": "btn", "d": "MTQ", "b": True, "v": 1}, {"k": "svc", "what": "x", "a": [[[[[1]]]]]},
                  {"k": "tel", "r": {"speed_mps": "fast", "vehicle_class": 5}}, {"k": "page", "alerts": 5, "scan": "abc"},
                  {"k": "rule", "seq": 1, "op": [["GUN"]]}):
            b.add(PRESS + 50, f.pop("k"), **f)
        b.write(recordread.record_dir(data))
        caps = self.folder()
        for kw in ({}, {"json_": True}, {"list_": True}, {"checks": True}, {"show_all": True}):
            out = recordread.command(data, captures_folder=caps, live=None, tz=TZ, **kw)
            self.assertTrue(out)
        rec = recordread.Recording(recordread.record_dir(data) / RUN)
        self.assertTrue(any("11 lines with values of an unexpected type" in x for x in rec.problems), rec.problems)

    def test_o12_a_knob_turn_across_a_device_loss(self):
        b = (Build().add(300, "found", d="MTQ").add(400, "held", d="MTQ", b=[17]).add(2000, "lost", d="MTQ")
             .add(3000, "found", d="MTQ").add(3100, "held", d="MTQ", b=[19]).press("AB6", 1, PRESS))
        ctx = self.ctx(b)
        self.assertEqual(recordcheck.knob_skips(ctx), [])
        got = recordcheck.m11(ctx)                       # T262 R7: no judged move, not yet; the move listed
        self.assertEqual(got["verdict"], "not yet")
        self.assertIn("not judged", got["evidence"][0])

    def test_q5_r23_the_index_why(self):
        for why, said in (("fault", "the index says: fault"), ("OSError someone wrote here", "the index says: other")):
            with self.subTest(why=why):
                data = self.folder()
                p = Build(end=False).write(recordread.record_dir(data))
                (recordread.record_dir(data) / recorder.INDEX).write_text(
                    json.dumps({"recordings": [{"name": RUN, "end": None, "why": why}]}), encoding="utf-8")
                probs = " ".join(recordread.load(p, data).problems)
                self.assertIn(said, probs)
                self.assertNotIn("someone", probs)

    def test_q6_an_exact_name_wins(self):
        data = self.folder()
        for n in (RUN, RUN.replace(".jsonl", "-1.jsonl")):
            Build().write(recordread.record_dir(data), name=n)
        self.assertEqual(recordread.find_recording(RUN[:-6], data).name, RUN)
        self.assertEqual(recordread.find_recording(RUN[:-6] + "-1", data).name, RUN.replace(".jsonl", "-1.jsonl"))

    def test_r3s_svc_fields_are_read(self):
        b = (Build().add(500, "svc", what="window close asked", why="launcher", windows=2)
             .add(900, "svc", what="window closed", after_s=6.5).add(1200, "svc", what="terminal started", resume=True))
        text = " ".join(e["text"] for e in recordread.entries(self.ctx(b).rec))
        for w in ("window close asked, why launcher, windows 2", "window closed, after_s 6.5", "terminal started, resume true"):
            self.assertIn(w, text)

    def test_r8_r9_r10_a_reading_that_moves_elsewhere(self):
        for control, d, btn, tel in (("js2_button4", "MTQ", 4, {"light_amplification": None}),   # toggle to gone (R8)
                                     ("js1_button7", "AB6", 7, {"decoys": 20}),                 # a restock (R9)
                                     ("js2_button29", "MTQ", 29, {"gear": "UNSPECIFIED"})):      # set elsewhere (R10)
            with self.subTest(control=control):
                got = self.verdicts(Build().press(d, btn, PRESS).tel(PRESS + 800, **tel), control)
                self.assertEqual([g["verdict"] for g in got], ["seen"], got)
                self.assertIn("moved to", got[0]["why"])

    def test_r13_r14_r15_log_fields_never_raw(self):
        from types import SimpleNamespace as NS
        exp = [{"name": "MOZA AB6 FFB Base  {1002346E-0000-0000-0000-504944564944}", "label": "AB6"}]
        self.assertEqual(recordread._log_field(NS(name="CanaryPad X {0}"), "device", exp), "other device")
        self.assertEqual(recordread._log_field(NS(name="CanaryProfile"), "profile", exp), "another")
        self.assertIsNone(recordread._log_field(NS(vehicle_class="Canary Ship <x>"), "vehicle_class", exp))
        self.assertEqual(recordread._log_field(NS(vehicle_class="DRAK_Golem"), "vehicle_class", exp), "DRAK_Golem")

    def test_r16_the_text_output_is_cleaned(self):
        rec = recordread.Recording(Build().press("MTQ\u202e", 27, PRESS).write(self.folder()))
        out = recordread.render_text(rec, recordread.entries(rec), tz=TZ)
        self.assertIn("MTQ 27", out)
        self.assertNotIn("\u202e", out)

    def test_r19_a_span_open_at_a_loss_stays_cut(self):
        b = (Build().add(1000, "axis", d="MTQ", a="RY", s=1, fg="game").add(1500, "lost", d="MTQ")
             .add(2000, "found", d="MTQ").add(2500, "axis", d="MTQ", a="RY", s=0, pos=0.4))
        span = recordread.Recording(b.write(self.folder())).axes[0]
        self.assertEqual((span["cut"], span["pos"]), (True, None))

    def test_r21_a_nav_press_far_from_the_flip_explains_nothing(self):
        b = Build().press("MTQ", 5, 1000).tel(20000, warn_qdrv="NOMINAL", power_shield_generators=False)
        self.assertEqual(len(recordcheck.unexplained_flips(self.ctx(b))), 1)


# ---------------------------------------------------------------------------- T262's rulings (built in T261)

class Rulings(Case):
    def verdicts(self, b, control, **kw):
        return [r for r in self.ctx(b, **kw).results if r["control"] == control]

    def test_r3_10_to_14_a_no_change_needs_the_watch(self):
        stale = Build().press("MTQ", 4, PRESS).page(PRESS + 6000, stale=True)            # 10
        late = Build().press("MTQ", 4, PRESS).tel(PRESS + 4500, light_amplification=True)  # 11
        short = Build(end=False).press("MTQ", 4, PRESS)                                   # 13
        short.add(PRESS + 5000, "end", why="tail over", lines=9, bytes=0, dropped=0)
        gear = Build().press("AB6", 12, PRESS).page(PRESS + 5000, band=None)              # 14
        for b, control, word in ((stale, "js2_button4", "within 5 s after the window"), (late, "js2_button4", "changed late"),
                                 (short, "js2_button4", "inside the watch"), (gear, "js1_button12", "lost the band")):
            with self.subTest(word=word):
                got = self.verdicts(b, control)
                self.assertEqual([g["verdict"] for g in got], ["seen"], got)
                self.assertIn(word, got[0]["why"])
        self.assertEqual([g["verdict"] for g in self.verdicts(Build().press("MTQ", 4, PRESS), "js2_button4")], ["differed"])  # 12

    def test_r4_15_to_18_boost(self):
        def boost(hold, at=None, **tel):
            b = Build(tel=tel).press("MTQ", 65, PRESS, hold=hold)
            return b.tel(PRESS + at, boost_engaged=True) if at else b
        self.assertEqual([g["verdict"] for g in self.verdicts(boost(2500, 900), "js2_button65")], ["agreed"])     # 15
        got = self.verdicts(boost(2100, 2600), "js2_button65")                                                     # 16
        self.assertEqual(([g["verdict"] for g in got], got[0]["why"]), (["seen"], "boost engaged only after the release"))
        got = self.verdicts(boost(2500, boost_reserves_frac=0.8), "js2_button65")                                  # 17
        self.assertIn("it would give differed", got[0]["why"])
        got = self.verdicts(boost(2500, 900, power_engines=False), "js2_button65")                                 # 18
        self.assertEqual(([g["verdict"] for g in got], got[0]["why"]), (["seen"], "the engines are not powered"))

    def test_x1_x2_limiter_and_g_safe_by_their_switches(self):
        """T1083: judged by the `.enabled` readings, in a quantum jump and a boost too, where the `.active` ones say
        nothing of the press; the moves and their times are the recording's of Dec 19, 2:14 PM."""
        jump = dict(NAV_TEL, esp=False, speed_limiter=True, g_safe=False, boost_engaged=True)
        for button, name, acting in ((13, "speed_limiter_available", "speed_limiter"), (16, "g_safe_available", "g_safe")):
            control = "js2_button%d" % button
            b = Build(tel=jump).page(300, band=dict(BASE_BAND, dash=True), master="NAV")
            for at, after in ((PRESS, False), (PRESS + 4000, True)):
                b.press("MTQ", button, at, hold=230).tel(at + 870, **{name: after})
            ctx = self.ctx(b)
            got = [r for r in ctx.results if r["control"] == control]
            self.assertEqual([g["verdict"] for g in got], ["agreed", "agreed"], got)
            self.assertIn("%s from true to false" % name, got[0]["evidence"][0].lower())
            self.assertEqual(recordcheck.rollup(recordcheck.RULE_OF[control], got), ("agreed", None))
            self.assertEqual(recordcheck.rollup(recordcheck.RULE_OF[control], got[:1])[0], "seen", "one way only")
            # the acting reading moves and the switch does not: the press did nothing
            b = Build(tel=jump).press("MTQ", button, PRESS).tel(PRESS + 600, **{acting: button == 16})
            self.assertEqual([g["verdict"] for g in self.verdicts(b, control)], ["differed"])
            # a recording from before the switches were kept: not known, never a verdict
            b = Build(tel=dict(jump, **{name: None})).press("MTQ", button, PRESS).tel(PRESS + 600, **{acting: button == 16})
            got = self.verdicts(b, control)
            self.assertEqual([g["verdict"] for g in got], ["seen"])
            self.assertIn("not known (%s None)" % name, got[0]["why"])

    def test_r7_28_to_30_knob_moves_judged(self):
        def knob(*moves):
            b = Build()
            for m, k, v in moves:
                if k == "press":
                    b.press("MTQ", v, m, hold=None)
                elif k == "held":
                    b.add(m, "held", d="MTQ", b=[v])
                else:
                    b.add(m, k, d="MTQ", **({"n": 3, "why": "queue full"} if k == "drop" else {}))
            return self.ctx(b)
        loss = ((300, "found", None), (400, "held", 17), (20_400, "press", 18), (30_400, "lost", None),
                (31_000, "found", None), (31_100, "held", 20))
        ctx = knob(*loss)                                                                             # 28
        self.assertEqual((recordcheck.knob_skips(ctx), len(recordcheck.knob_unjudged(ctx))), ([], 1))
        self.assertEqual(recordcheck.m11(ctx)["verdict"], "agreed")
        ctx = knob(*[x for x in loss if x[1] != "press"])                                             # 28b
        self.assertEqual(recordcheck.knob_skips(ctx), [])
        self.assertEqual(recordcheck.m11(ctx)["verdict"], "not yet")
        ctx = knob((400, "held", 17), (2000, "held", 19))           # a held line is never a move to, even unbroken
        self.assertEqual((recordcheck.knob_skips(ctx), recordcheck.m11(ctx)["verdict"]), ([], "not yet"))
        ctx = knob((1000, "press", 17), (2000, "lost", None), (3000, "found", None), (6000, "press", 19))   # loss between presses
        self.assertEqual((recordcheck.knob_skips(ctx), recordcheck.m11(ctx)["verdict"]), ([], "not yet"))  # mutation: loss test removed
        drop = Build().press("MTQ", 17, 1000, hold=None).add(2000, "drop", n=3, why="queue full").press("MTQ", 19, 6000, hold=None)
        self.assertEqual(recordcheck.knob_skips(self.ctx(drop)), [])                                   # 29
        self.assertEqual(recordcheck.m11(self.ctx(drop))["verdict"], "not yet")
        mute = (Build().press("MTQ", 17, 1000, hold=None).add(1500, "mute", d="MTQ", b=18, s=1)
                .add(5000, "mute", d="MTQ", b=18, s=0, n=200).press("MTQ", 19, 6000, hold=None))
        self.assertEqual(recordcheck.knob_skips(self.ctx(mute)), [])
        plain = Build().press("MTQ", 17, 1000, hold=None).press("MTQ", 19, 6000, hold=None)            # 30
        self.assertEqual(len(recordcheck.knob_skips(self.ctx(plain))), 1)
        got = recordcheck.m11(self.ctx(plain))
        self.assertEqual(got["verdict"], "seen")
        self.assertIn("it would give differed", " ".join(got["evidence"]))
        self.addCleanup(setattr, recordcheck, "KNOB_SKIP_CONFIRMED", recordcheck.KNOB_SKIP_CONFIRMED)
        recordcheck.KNOB_SKIP_CONFIRMED = True
        self.assertEqual(recordcheck.m11(self.ctx(plain))["verdict"], "differed")

    def test_r8_31_to_33_noted_and_the_validator(self):
        c7 = Build().page(1000, stale=True)
        self.assertEqual(recordcheck.c7(self.ctx(c7, log=[{"t": T0 + 1500, "kind": "spawned"}]))["verdict"], "noted")
        self.assertEqual(recordcheck.u2(self.ctx(Build().tel(1000, crew_role="GUNNER")))["verdict"], "noted")
        ctx = self.ctx(Build())

        def counts(**bad):
            return dict({"OK": 126, "MISMATCH": 0, "INPUT-DIFF": 0, "LEFTOVER": 0, "NOT-IN-EXPORT": 5},
                        **{k.replace("_", "-"): v for k, v in bad.items()})
        for v, want, word in ((None, "seen", "was not run"),
                              ({"exit": 0, "counts": counts(), "note": False}, "agreed", "MISMATCH: 0"),
                              ({"exit": 1, "counts": counts(LEFTOVER=2), "note": False}, "differed", "LEFTOVER: 2"),
                              ({"exit": 1, "counts": None, "note": False}, "seen", "could not compare (exit 1, no counts)"),
                              ({"exit": 1, "counts": counts(INPUT_DIFF=6), "note": True}, "seen", "MOZA.xml was edited after"),
                              ({"exit": None, "counts": None, "note": False}, "seen", "it did not finish")):
            with self.subTest(v=v):
                got = [r for r in recordcheck.run_checks([ctx], validator=v) if r["id"] == "28"][0]
                self.assertEqual(got["verdict"], want)
                self.assertTrue(any(word in e for e in got["evidence"]), got["evidence"])

    def test_r8_the_validator_run_and_read(self):
        text = ("Profile (oracle): C:\\x\\actionmaps.xml\nMapping: C:\\x\\MOZA.xml\nNOTE: MOZA.xml was edited after the "
                "game last wrote its export\n\nOK: 119   MISMATCH: 0   INPUT-DIFF: 8   LEFTOVER: 0   NOT-IN-EXPORT: 4\n")
        self.assertEqual(recordread.parse_validator(1, text), {"exit": 1, "note": True, "counts": {
            "OK": 119, "MISMATCH": 0, "INPUT-DIFF": 8, "LEFTOVER": 0, "NOT-IN-EXPORT": 4}})
        self.assertEqual(recordread.parse_validator(1, "Game export not found: x\n"), {"exit": 1, "counts": None, "note": False})
        fake = self.folder() / "tools" / "fake_validator.py"          # a stand-in: the tests never run the real one
        fake.parent.mkdir()
        fake.write_text("import sys\nprint('OK: 3   MISMATCH: 0   INPUT-DIFF: 0   LEFTOVER: 1   NOT-IN-EXPORT: 0')\nsys.exit(1)\n")
        got = recordread.run_validator(fake, timeout=60)
        self.assertEqual((got["exit"], got["counts"]["LEFTOVER"], got["note"]), (1, 1, False))
        slow = fake.with_name("slow.py")
        slow.write_text("import time\ntime.sleep(30)\n")
        self.assertEqual(recordread.run_validator(slow, timeout=0.5), {"exit": None, "counts": None, "note": False})
        self.addCleanup(setattr, sys, "executable", sys.executable)
        sys.executable = str(fake.with_name("no-python-here.exe"))
        self.assertIsNone(recordread.run_validator(fake))

    def test_r8_the_command_line_runs_the_validator_unless_told_not_to(self):
        s = copy_sample(self)
        spec = __import__("importlib.util").util.spec_from_file_location("scdash_cli", HERE.parent / "scdash.py")
        cli = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        calls = []
        self.addCleanup(setattr, recordread, "run_validator", recordread.run_validator)
        recordread.run_validator = lambda *a, **k: calls.append(1) or {"exit": 0, "note": False, "counts": dict.fromkeys(
            recordcheck.COUNTS, 0)}
        args = ["record", "--data", str(s / "data"), "--live", str(s / "LIVE"), "--captures", str(s / "captures"), "--checks"]
        for extra, ran, want in (([], 1, "agreed"), (["--no-validator"], 0, "seen")):
            with self.subTest(extra=extra):
                calls.clear()
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    self.assertEqual(cli.main(args + extra + ["--json"]), 0)
                self.assertEqual(len(calls), ran)
                self.assertEqual([c for c in json.loads(buf.getvalue())["checks"] if c["id"] == "28"][0]["verdict"], want)


# ---------------------------------------------------------------------------- T262's rulings (built in T270)

class RulingsRest(Case):
    def verdicts(self, b, control, **kw):
        return [r for r in self.ctx(b, **kw).results if r["control"] == control]

    def test_r1_1_to_5_vtol(self):
        def golem(**tel):
            return Build(tel=dict({"vehicle_class": "DRAK_Golem"}, **tel))
        got = self.verdicts(golem(vtol="DEPLOYED", power_engines=False, power_powerplants=False)
                            .press("MTQ", 49, PRESS), "js2_button49", vtol_before=())                    # 1
        self.assertEqual(([g["verdict"] for g in got], got[0]["why"][:26]), (["seen"], "the ship is not powered (t"))
        got = self.verdicts(golem(vtol="DEPLOYED").press("MTQ", 49, PRESS), "js2_button49", vtol_before=())  # 2
        self.assertEqual([g["verdict"] for g in got], ["seen"])
        self.assertIn("without having been seen going out", got[0]["why"])
        b = golem().press("MTQ", 50, PRESS).tel(PRESS + 800, vtol="DEPLOYING")                             # 3
        b.press("MTQ", 49, PRESS + 20_000).tel(PRESS + 20_900, vtol="RETRACTING")
        ctx = self.ctx(b, vtol_before=())
        self.assertEqual([(r["control"], r["verdict"]) for r in ctx.results],
                         [("js2_button50", "agreed"), ("js2_button49", "agreed")])
        out = golem().tel(1000, vtol="DEPLOYED").tel(2000, vtol="RETRACTED").press("MTQ", 50, PRESS)        # 4
        self.assertEqual([g["verdict"] for g in self.verdicts(out, "js2_button50", vtol_before=())], ["differed"])
        got = self.verdicts(golem().press("MTQ", 50, PRESS), "js2_button50", vtol_before=())
        self.assertEqual([g["verdict"] for g in got], ["seen"])
        self.assertIn("going out (DRAK_Golem)", got[0]["why"])
        on = golem(vtol="DEPLOYED").tel(1000, vtol="RETRACTING").tel(2000, vtol="RETRACTED")               # 5
        self.assertEqual(recordcheck.vtol_went_out(recordread.Recording(on.write(self.folder()))), set())
        self.assertEqual(recordcheck.vtol_went_out(recordread.Recording(out.write(self.folder()))), {"DRAK_Golem"})

    def test_r2_6_to_9c_a_ship_without_vtol(self):
        def stay(cls, vtols, row=None, opened=False):
            first = {"vtol": vtols[0]} if vtols else {}
            b = Build(tel=dict({"in_vehicle": opened, "vehicle_class": cls, "vtol": None}, **(first if opened else {})))
            if not opened:
                b.tel(1000, in_vehicle=True, **first)
            for k, v in enumerate(vtols[1:]):
                b.tel(2000 + 1000 * k, vtol=v)
            if row:
                b.page(30_000, band={"vtol": row})
            return b.tel(90_000, speed_mps=5.0)
        cases = ((stay("ORIG_M80", []), "not yet", None),                                              # 6
                 (stay("ORIG_M80", ["DEPLOYED"]), "consistent", "ORIG_M80: vtol read DEPLOYED through"),  # 7
                 (stay("ORIG_M80", ["DEPLOYED"], row="in"), "differed", "the page drew a VTOL row (in)"),   # 8
                 (stay("DRAK_Golem", ["DEPLOYED", "RETRACTING", "RETRACTED"]), "not yet", None),         # 9
                 (stay("ORIG_M80", ["DEPLOYED", "RETRACTING", "RETRACTED"], row="in"), "not yet",        # 9b
                  "the page drew a VTOL row for ORIG_M80, never seen going out"),
                 (stay("ORIG_M80", ["DEPLOYED"], row="in", opened=True), "not yet", None))                # 9c
        for b, want, word in cases:
            with self.subTest(want=want, word=word):
                got = recordcheck.u1(self.ctx(b, vtol_before=()))
                self.assertEqual(got["verdict"] if got else "not yet", want, got)
                if word:
                    self.assertTrue(any(word in e for e in got["evidence"]), got)
        ctx = self.ctx(cases[4][0], vtol_before=())
        self.assertEqual(recordcheck.stats_extra(ctx)["vtol"],
                         {"ORIG_M80": {"words": ["DEPLOYED", "RETRACTED", "RETRACTING"], "went_out": 0,
                                       "to_deployed_unpowered": 0, "row": True}})

    def test_r5_19_to_23_pressed_again_in_one_window(self):
        def lamp(*ms, flips=()):
            b = Build()
            for m in ms:
                b.press("MTQ", 4, PRESS + m)
            for k, m in enumerate(flips):
                b.tel(PRESS + m, light_amplification=not k % 2)
            return [g["verdict"] for g in self.verdicts(b, "js2_button4")]
        self.assertEqual(lamp(0, 600, flips=(1300,)), ["seen", "seen"])                                # 19
        self.assertEqual(lamp(0, 2500, flips=(800, 3300)), ["agreed", "agreed"])                       # 20
        self.assertEqual(lamp(0, 600), ["seen", "seen"])                                               # 21
        gear = Build(tel={"gear": "RETRACTED"}).press("MTQ", 30, PRESS).press("MTQ", 29, PRESS + 1000).press("MTQ", 30, PRESS + 2000)
        got = [r for r in self.ctx(gear).results if r["control"] in ("js2_button29", "js2_button30")]   # 22
        self.assertEqual([g["verdict"] for g in got], ["seen"] * 3)
        self.assertTrue(all(g["why"].startswith("another listed control") for g in got), got)
        got = self.verdicts(Build().press("AB6", 7, PRESS).press("AB6", 7, PRESS + 1500), "js1_button7")  # 23
        self.assertEqual([g["verdict"] for g in got], ["differed", "seen"])
        self.assertIn("1500 ms before and its change had not shown", got[1]["why"])

    def test_r6_24_to_27_master_flips(self):
        nav = {"warn_qdrv": "NOMINAL", "power_shield_generators": False}
        b = (Build().press("MTQ", 5, LATE).page(LATE + 500, band=None)                                 # 24
             .page(LATE + 20_500, band=dict(BASE_BAND)).tel(LATE + 20_600, **nav))
        got = recordcheck.m12(self.ctx(b))
        self.assertEqual(got["verdict"], "not yet")
        self.assertIn("master flip after a gap in the readings: not judged", got["evidence"][0])
        got = recordcheck.m12(self.ctx(Build().press("AB6", 1, 1000).tel(LATE, **nav)))                 # 25
        self.assertEqual(got["verdict"], "seen")
        self.assertEqual(got["ask"], "At 07:41:31.123 the master mode switched with no NAV key press recorded: did you "
                                     "switch it from the keyboard?")
        b = Build().press("MTQ", 5, LATE - 400).tel(LATE, warn_qdrv=None).tel(LATE + 900, **nav)        # 26
        got = recordcheck.m12(self.ctx(b))
        self.assertEqual((got["verdict"], got["evidence"]), ("agreed", ["1 master flip, each with its NAV key press"]))
        self.assertEqual([f["start"] for f in recordcheck.flips(self.ctx(b))], [LATE])
        self.assertIsNone(recordcheck.m12(self.ctx(Build().press("MTQ", 4, PRESS))))                   # 27
        st = recordcheck.stats_extra(self.ctx(Build().press("MTQ", 5, LATE).page(LATE + 500, band=None)
                                              .page(LATE + 20_500, band=dict(BASE_BAND)).tel(LATE + 20_600, **nav)))
        self.assertEqual((len(st["flips_unjudged"]), st["unexplained_master_flips"]), (1, []))

    def test_x1_x2_preconditions_before_the_mark(self):
        got = self.verdicts(Build(tel={"power_engines": False}).press("MTQ", 13, PRESS), "js2_button13")
        self.assertEqual(([g["verdict"] for g in got], got[0]["why"]), (["seen"], "the engines are not powered"))
        got = self.verdicts(Build(tel={"power_engines": False}).press("MTQ", 16, PRESS), "js2_button16")
        self.assertEqual(([g["verdict"] for g in got], got[0]["why"]), (["seen"], "the engines are not powered"))

    def test_r9_35_to_38_a_reading_not_changing_is_watched(self):
        tap = Build().press("MTQ", 57, PRESS, hold=120)
        self.assertEqual(recordcheck.c17(self.ctx(tap))["parts"]["coupled"], "agreed")                 # 36
        r = recordcheck.c17(self.ctx(tap.page(PRESS + 6000, stale=True)))                                # 35
        self.assertEqual(r["parts"]["coupled"], "seen")
        self.assertIn("within 5 s after the window", " ".join(r["evidence"]))
        late = Build().press("MTQ", 57, PRESS, hold=120).tel(PRESS + 4000, coupled=False)
        self.assertEqual(recordcheck.c17(self.ctx(late))["parts"]["coupled"], "seen")
        r = recordcheck.c19(self.ctx(Build().press("AB6", 26, PRESS).tel(PRESS + 1900, speed_mps=0.4)))  # 37
        self.assertEqual(r["verdict"], "seen")
        self.assertIn("speed moved under 1 m/s in 2 s", r["evidence"][0])
        u3 = (Build(tel={"vehicle_type": "GROUND"}).page(1200, mode=None)                                # 38
              .add(2000, "axis", d="AB6", a="X", s=1, fg="game").add(3000, "axis", d="AB6", a="X", s=0, pos=0.5))
        self.assertEqual(recordcheck.u3(self.ctx(u3))["parts"]["stick"], "agreed")
        self.assertEqual(recordcheck.u3(self.ctx(u3.page(7000, band=None)))["parts"]["stick"], "seen")

    def test_r10_39_40_power_and_master_changes(self):
        b = (Build().press("MTQ", 5, PRESS).press("AB6", 53, PRESS + 1500)                                  # 39
             .tel(PRESS + 1800, warn_qdrv="NOMINAL", power_shield_generators=False).tel(PRESS + 2000, power_weapons=False))
        got = self.verdicts(b, "js1_button53")
        self.assertEqual(([g["verdict"] for g in got], got[0]["why"]), (["seen"], recordcheck.GUARD_WHY))
        b = (Build(tel={"lights_on": True}).press("MTQ", 23, PRESS).tel(PRESS + 800, power_powerplants=False)  # 40
             .press("MTQ", 28, PRESS + 1200).tel(PRESS + 1800, lights_on=False))
        got = self.verdicts(b, "js2_button28")
        self.assertEqual(([g["verdict"] for g in got], got[0]["why"]), (["seen"], recordcheck.GUARD_WHY))
        self.assertEqual(recordcheck.GUARD_WHY, "the power plants or the master mode changed inside the window: the "
                                                "reading may have followed that")
        own = Build().press("MTQ", 23, PRESS).tel(PRESS + 800, power_powerplants=False)             # its own reading
        self.assertEqual([g["verdict"] for g in self.verdicts(own, "js2_button23")], ["agreed"])

    def test_41_a_muted_listed_control(self):
        b = (Build().add(PRESS - 500, "mute", d="MTQ", b=27, s=1).add(PRESS + 500, "mute", d="MTQ", b=27, s=0, n=40)
             .press("MTQ", 4, PRESS).tel(PRESS + 800, light_amplification=True))
        got = self.verdicts(b, "js2_button4")
        self.assertEqual([g["verdict"] for g in got], ["seen"])
        self.assertTrue(got[0]["why"].startswith("a listed control was muted: whether another was pressed is not known"))


# ---------------------------------------------------------------------------- fix round 3 (review T272, rulings round 3)

class Round3(Case):
    """T272's findings B1 to B3 and T262 round 3's tests 42 to 47."""

    def verdicts(self, b, control, **kw):
        return [r for r in self.ctx(b, **kw).results if r["control"] == control]

    def test_b1_m1_reads_only_a_page_it_can_read(self):
        def fresh():
            return Build().press("MTQ", 19, PRESS)

        def m1(b):
            return recordcheck.m1(self.ctx(b))["verdict"]
        nopage = fresh()
        nopage.lines = [x for x in nopage.lines if x["k"] != "page"]
        self.assertEqual(m1(nopage), "seen")                                        # no page lines: op None
        self.assertIn("no page lines", recordcheck.m1(self.ctx(nopage))["evidence"][0])
        self.assertEqual(m1(fresh().page(PRESS - 500, stale=True)), "seen")
        self.assertEqual(m1(fresh().page(PRESS - 500, band=None)), "seen")
        self.assertEqual(m1(fresh().page(PRESS + 100, op="SCN")), "agreed")
        # never differed (T272's confirming round): another word may be right (a seat refusing Scan), and
        # the MODE rule shows "?" by design; the word goes in the evidence
        self.assertEqual(m1(fresh().page(PRESS + 100, op="GUN")), "seen")
        self.assertIn("showed GUN, not SCN", recordcheck.m1(self.ctx(fresh().page(PRESS + 100, op="GUN")))["evidence"][0])
        self.assertEqual(m1(fresh()), "seen")                                       # a fresh page with no operator word
        early = fresh().press("MTQ", 20, PRESS + 300).page(PRESS + 900, op="MINE")  # the knob went on past Scan
        self.assertEqual(m1(early), "seen")
        for fg, master in (("other", "SCM"), ("game", "SCM"), ("game", "NAV")):     # T272 probe6: "?" by design
            b = Build().press("MTQ", 19, PRESS, fg=fg).page(PRESS + 300, op="?", mode=master + "/?", master=master)
            self.assertEqual(m1(b.add(PRESS + 20000, "svc", what="rig")), "seen")

    def test_b2_u3_mode_part_reads_only_a_page_it_can_read(self):
        def ground():
            return Build().tel(1000, vehicle_type="GROUND")

        def mode(b):
            return recordcheck.u3(self.ctx(b))["parts"]["mode"]
        nopage = ground().page(1200, mode=None)
        nopage.lines = [x for x in nopage.lines if x["k"] != "page"]
        self.assertEqual(mode(nopage), "seen")
        self.assertEqual(mode(ground().page(1200, mode=None, stale=True)), "seen")
        self.assertEqual(mode(ground().page(1200, mode=None, band=None)), "seen")
        self.assertEqual(mode(ground().page(1200, mode=None)), "consistent")         # DESIGN §7.1: a page part
        self.assertEqual(mode(ground()), "differed")                                 # MODE SCM in a ground vehicle

    def test_47_b3_item_20_one_part_per_control(self):
        def decoy():
            return Build().press("AB6", 7, PRESS).tel(PRESS + 800, decoys=8)
        r = recordcheck.c20(self.ctx(decoy()))
        self.assertEqual((r["verdict"], r["parts"]), ("not yet", {"decoy": "agreed"}))          # 47
        b = decoy().press("AB6", 9, PRESS + 20_000).page(PRESS + 20_500, stale=True)          # B3: noise only seen
        r = recordcheck.c20(self.ctx(b))
        self.assertEqual((r["verdict"], r["parts"]), ("seen", {"decoy": "agreed", "noise": "seen"}))
        b = decoy().press("AB6", 9, PRESS + 20_000).tel(PRESS + 20_800, noise=4)
        self.assertEqual(recordcheck.c20(self.ctx(b))["verdict"], "agreed")
        one, two = self.ctx(decoy()), self.ctx(Build().press("AB6", 9, PRESS).tel(PRESS + 800, noise=4))
        got = [r for r in recordcheck.run_checks([one, two]) if r["id"] == "20"][0]      # one part in each recording
        self.assertEqual((got["verdict"], got["parts"]), ("agreed", {"decoy": "agreed", "noise": "agreed"}))
        got = [r for r in recordcheck.run_checks([one]) if r["id"] == "20"][0]
        self.assertEqual((got["verdict"], got["parts"]), ("not yet", {"decoy": "agreed"}))
        r = recordcheck.c20(self.ctx(Build().press("AB6", 7, PRESS)))                         # no decoy left
        self.assertEqual((r["verdict"], r["parts"]), ("differed", {"decoy": "differed"}))

    def test_42_to_44_p1_the_look_back(self):
        other = "another listed control in the window"
        b = Build().press("MTQ", 24, PRESS).press("AB6", 54, PRESS + 1500).tel(PRESS + 2000, power_engines=False)  # 42
        got = self.verdicts(b, "js1_button54")
        self.assertEqual([g["verdict"] for g in got], ["seen"])
        self.assertTrue(got[0]["why"].startswith(other), got)
        b = (Build().press("MTQ", 27, PRESS).tel(PRESS + 800, lights_on=True)              # the look-back alone
             .press("AB6", 54, PRESS + 2500).tel(PRESS + 3000, power_engines=False))
        got = self.verdicts(b, "js1_button54")
        self.assertTrue(got[0]["why"].startswith(other), got)

        def up(plants=True, press=True):
            b = Build(tel={"power_powerplants": False, "power_shield_generators": False})
            if press:
                b.press("MTQ", 24, PRESS)
            if plants:
                b.tel(PRESS + 500, power_powerplants=True)
            return b.press("AB6", 55, PRESS + 5000).tel(PRESS + 5500, power_shield_generators=True)
        got = self.verdicts(up(), "js1_button55")                                             # 43
        self.assertEqual(([g["verdict"] for g in got], got[0]["why"]), (["seen"], recordcheck.GUARD_WHY))
        got = self.verdicts(up(press=False), "js1_button55")       # the guard's look-back alone (the keyboard)
        self.assertEqual(got[0]["why"], recordcheck.GUARD_WHY)
        got = self.verdicts(up(plants=False), "js1_button55")      # the slow press alone, no plants change
        self.assertEqual(got[0]["why"], "Flight Ready, power off or the NAV key was pressed 5.0 s before: readings "
                                        "may still be moving")
        b = Build().press("MTQ", 24, PRESS).press("MTQ", 23, PRESS + 5000).tel(PRESS + 5800, power_powerplants=False)
        self.assertEqual([g["verdict"] for g in self.verdicts(b, "js2_button23")], ["agreed"])   # its own reading
        b = (Build(tel={"power_powerplants": False, "power_shield_generators": False}).press("MTQ", 24, PRESS)  # 44
             .tel(PRESS + 500, power_powerplants=True).press("AB6", 55, PRESS + 9000)
             .tel(PRESS + 9600, power_shield_generators=True))
        self.assertEqual([g["verdict"] for g in self.verdicts(b, "js1_button55")], ["agreed"])
        self.assertEqual(recordcheck.SLOW_MS, recordcheck.WATCH_MS)

    def test_45_s2_an_unpowered_move_to_deployed(self):
        b = (Build(tel={"vehicle_class": "DRAK_Golem"})                                      # powered, RETRACTED
             .tel(1000, power_powerplants=False, power_engines=False).tel(1500, vtol="DEPLOYED")   # power-off
             .tel(3000, power_powerplants=True, power_engines=True).tel(3500, vtol="RETRACTING")
             .tel(4000, vtol="RETRACTED").press("MTQ", 50, 20_000))
        ctx = self.ctx(b, vtol_before=())
        got = [r for r in ctx.results if r["control"] == "js2_button50"]
        self.assertEqual([g["verdict"] for g in got], ["seen"])
        self.assertTrue(got[0]["why"].startswith("no run has shown this class's VTOL going out"), got)
        st = recordcheck.stats_extra(ctx)["vtol"]["DRAK_Golem"]
        self.assertEqual((st["went_out"], st["to_deployed_unpowered"]), (0, 1))
        self.assertEqual(recordcheck.vtol_went_out(ctx.rec), set())

    def test_46_s3_the_speed_already_changing(self):
        b = Build().press("AB6", 26, PRESS)
        for k in range(10):                                      # 2 m/s a second from 3 s before, on through the press
            b.tel(PRESS - 3000 + 500 * k, speed_mps=1.0 * k)
        r = recordcheck.c19(self.ctx(b))
        self.assertEqual(r["verdict"], "seen")
        self.assertIn("the speed was already changing before the press", r["evidence"][0])


class Survivors(Case):
    """A test for each mutation T272 found no test catching (its mutate.py, K numbers), but K14 and K50,
    which no recording can tell apart (DOCS.md)."""

    def verdicts(self, b, control, **kw):
        return [r for r in self.ctx(b, **kw).results if r["control"] == control]

    def assertSeen(self, got, word):
        self.assertEqual([g["verdict"] for g in got], ["seen"], got)
        self.assertIn(word, got[0]["why"])

    def test_k2_a_drop_line_written_after_the_window(self):
        b = (Build().press("MTQ", 4, PRESS).tel(PRESS + 800, light_amplification=True)
             .add(PRESS + 4500, "drop", n=3, why="queue full"))
        self.assertSeen(self.verdicts(b, "js2_button4"), "dropped")

    def test_k13_k15_k57_the_vtol_power_and_class(self):
        def golem():
            return Build(tel={"vehicle_class": "DRAK_Golem"})
        b = golem().press("MTQ", 50, PRESS).tel(PRESS + 500, power_engines=False).tel(PRESS + 800, vtol="DEPLOYING")
        self.assertSeen(self.verdicts(b.tel(PRESS + 1500, power_engines=True), "js2_button50"), "not powered")   # K13

        def off(**between):
            b = golem().press("MTQ", 50, PRESS).tel(PRESS + 800, vtol="DEPLOYED")
            for k, (n, v) in enumerate(between.items()):
                b.tel(PRESS + 5000 + 1000 * k, **{n: v})
            return b.press("MTQ", 49, PRESS + 20_000).tel(PRESS + 20_900, vtol="RETRACTING")
        self.assertEqual([g["verdict"] for g in self.verdicts(off(), "js2_button49")], ["agreed"])
        engines = off(power_engines=False, vehicle_class="DRAK_Golem")
        engines.tel(PRESS + 6500, power_engines=True)
        self.assertSeen(self.verdicts(engines, "js2_button49"), "without having been seen going out")         # K15
        self.assertSeen(self.verdicts(off(vehicle_class="DRAK_Golem_OX"), "js2_button49"),                      # K57
                        "without having been seen going out")

    def test_k17_k18_u1_needs_off_the_ground_and_the_pilot(self):
        def stay(**tel):
            return (Build(tel=dict({"in_vehicle": False, "vehicle_class": "ORIG_M80", "vtol": None}, **tel))
                    .tel(1000, in_vehicle=True, vtol="DEPLOYED").tel(90_000, speed_mps=5.0))
        self.assertEqual(recordcheck.u1(self.ctx(stay(), vtol_before=()))["verdict"], "consistent")
        self.assertIsNone(recordcheck.u1(self.ctx(stay(landed=True), vtol_before=())))                # K17
        self.assertIsNone(recordcheck.u1(self.ctx(stay(crew_role="GUNNER"), vtol_before=())))         # K18

    def test_k19_k21_a_flip_needs_the_pilot_and_a_short_gap(self):
        nav = {"warn_qdrv": "NOMINAL", "power_shield_generators": False}
        ok = Build().press("MTQ", 5, LATE - 400).tel(LATE, **nav)
        self.assertEqual(recordcheck.m12(self.ctx(ok))["verdict"], "agreed")
        gunner = Build(tel={"crew_role": "GUNNER"}).press("MTQ", 5, LATE - 400).tel(LATE, **nav)
        self.assertEqual(recordcheck.m12(self.ctx(gunner))["verdict"], "not yet")                     # K19
        gap = Build().press("MTQ", 5, LATE - 400).tel(LATE, warn_qdrv=None).tel(LATE + 3500, **nav)
        self.assertEqual(recordcheck.m12(self.ctx(gap))["verdict"], "not yet")                        # K21

    def test_k24_c17_coupled_before(self):
        b = Build(tel={"coupled": False}).press("MTQ", 57, PRESS, hold=120)
        self.assertEqual(recordcheck.c17(self.ctx(b))["parts"]["coupled"], "seen")

    def test_k26_to_k29_c19_preconditions(self):
        def move(b):
            return b.press("AB6", 25, PRESS).tel(PRESS + 900, speed_mps=2.0)
        self.assertEqual(recordcheck.c19(self.ctx(move(Build())))["verdict"], "agreed")
        cases = (("boost", move(Build(tel={"boost_engaged": True}))),                                   # K26
                 ("the throttle moved", move(Build().add(PRESS - 500, "axis", d="MTQ", a="RY", s=1, fg="game")
                                             .add(PRESS + 500, "axis", d="MTQ", a="RY", s=0, pos=0.5))),  # K27
                 ("landed", move(Build(tel={"landed": True}))),                                       # K28
                 ("the page went stale", move(Build().page(PRESS + 500, stale=True))))                # K29
        for word, b in cases:
            with self.subTest(word=word):
                r = recordcheck.c19(self.ctx(b))
                self.assertEqual(r["verdict"], "seen")
                self.assertIn(word, r["evidence"][0])

    def test_k30_u3_the_speed_watched_past_the_span(self):
        u3 = (Build(tel={"vehicle_type": "GROUND"}).page(1200, mode=None)
              .add(2000, "axis", d="AB6", a="X", s=1, fg="game").add(3000, "axis", d="AB6", a="X", s=0, pos=0.5)
              .tel(5500, speed_mps=1.0))
        self.assertEqual(recordcheck.u3(self.ctx(u3))["parts"]["stick"], "seen")

    def test_k32_c28_the_exit_code(self):
        ctx = self.ctx(Build())
        ctx.validator = {"exit": 1, "counts": dict.fromkeys(recordcheck.COUNTS, 0), "note": False}
        r = recordcheck.c28(ctx)
        self.assertEqual(r["verdict"], "seen")
        self.assertIn("exited 1 with no difference counted", r["evidence"][1])

    def test_k37_a_step_back_of_5_s_places_the_log_after_it(self):
        b = Build().add(60000, "sync", t=T0 + 55000).press("MTQ", 27, 66000)
        rec = recordread.Recording(b.write(self.folder()))
        ctx = recordcheck.Context(rec, [{"t": T0 + 59000, "kind": "spawned"}, {"t": T0 + 57000, "kind": "quit"}],
                                  None, None, TZ)
        self.assertEqual([e["m"] for e in ctx.log], [59000, 62000])

    def test_k38_a_line_nested_too_deep_is_skipped(self):
        b = Build().add(PRESS, "btn", d="MTQ", b=27, v=1, seq=1, fg="game", est=1, gap=0, x=[[[[1]]]])
        rec = recordread.Recording(b.write(self.folder()))
        self.assertEqual(rec.presses, [])
        self.assertTrue(any("unexpected type" in x for x in rec.problems), rec.problems)

    def test_k39_a_mute_cut_open(self):
        b = (Build().add(PRESS - 500, "mute", d="MTQ", b=27, s=1)
             .press("MTQ", 4, PRESS).tel(PRESS + 800, light_amplification=True))
        self.assertSeen(self.verdicts(b, "js2_button4"), "muted")

    def test_k42_scm_at_the_window_end(self):
        b = Build().press("AB6", 53, PRESS).tel(PRESS + 800, power_weapons=False).tel(PRESS + 2500, warn_qdrv=None)
        self.assertSeen(self.verdicts(b, "js1_button53"), "the master mode is not SCM")

    def test_k43_to_k47_the_extras(self):
        # K43 (G-safe's boost precondition) went with T1083: its switch does not move in a boost
        b = Build().press("MTQ", 65, PRESS, hold=1000).tel(PRESS + 500, boost_engaged=True)               # K44
        self.assertSeen(self.verdicts(b, "js2_button65"), "held under 2 s")
        b = Build(tel={"boost_reserves_frac": 0.05}).press("MTQ", 65, PRESS, hold=2500).tel(PRESS + 500, boost_engaged=True)
        self.assertSeen(self.verdicts(b, "js2_button65"), "boost reserves at 0.1 or under")              # K45
        self.assertSeen(self.verdicts(Build(tel={"decoys": 0}).press("AB6", 7, PRESS), "js1_button7"),    # K47
                        "decoys at 0")

    def test_k53_c10_shields_in_nav(self):
        b = Build(tel={"master_mode": "SCM"}).tel(PRESS, master_mode="NAVIGATION")
        self.assertEqual(recordcheck.c10(self.ctx(b))["parts"], {"shd": "differed"})
        b = Build(tel={"master_mode": "SCM"}).tel(PRESS, master_mode="NAVIGATION", power_shield_generators=False)
        self.assertEqual(recordcheck.c10(self.ctx(b))["parts"], {"shd": "agreed"})

    def test_k59_the_validator_child_opens_no_window(self):
        import subprocess
        from unittest import mock
        seen = {}

        def fake(cmd, **kw):
            seen.update(kw)
            return subprocess.CompletedProcess(cmd, 0, b"OK: 1   MISMATCH: 0   INPUT-DIFF: 0   LEFTOVER: 0   NOT-IN-EXPORT: 0\n")
        with mock.patch.object(subprocess, "run", fake):
            r = recordread.run_validator(Path(__file__))
        self.assertEqual(r["counts"]["OK"], 1)
        self.assertEqual(seen["creationflags"], subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)

    def test_an_svc_word_the_reader_does_not_know_prints_no_fields(self):
        b = Build().add(500, "svc", what="window closed", after_s=6.5).add(900, "svc", what="mystery", extra="CanaryX")
        text = " ".join(e["text"] for e in recordread.entries(self.ctx(b).rec))
        self.assertIn("window closed, after_s 6.5", text)
        self.assertIn("mystery", text)
        self.assertNotIn("CanaryX", text)



# ---------------------------------------------------------------------------- plan T539 §5.6: TEL's names

class ListReadings(Case):
    """Review K1 finding F2: a `tel` line whose `r` holds a list of numbers (5.0's `shield_faces`, which
    the writer keeps, `recorder.TEL_SHIELDS`) was skipped whole on read, its other readings with it, so
    `record` and `last` lost them and said only "values of an unexpected type"."""

    def data(self, faces):
        data = self.folder()
        Build().tel(PRESS, health=90.0, shield_faces=faces, balance_auec=5).write(recordread.record_dir(data))
        return data

    def test_a_list_of_numbers_is_read_with_its_line(self):
        data = self.data([0.5, 0.6, 0.7, 0.9])
        rec = recordread.Recording(recordread.record_dir(data) / RUN)
        self.assertEqual(rec.problems, [])
        self.assertEqual(recordread.value_at(rec.tel["shield_faces"], PRESS), [0.5, 0.6, 0.7, 0.9])
        self.assertEqual(recordread.value_at(rec.tel["health"], PRESS), 90.0)
        self.assertIn("shield_faces 0.5 0.6 0.7 0.9", recordread.command(data, captures_folder=self.folder(), live=None,
                                                                            tz=TZ))
        lines = recordread.load(recordread.record_dir(data) / RUN, data).lines
        self.assertEqual(sum(1 for x in lines if x["k"] == "tel"), 2)
        from scdash import closing
        items = closing.fold(lines, name=RUN).items()
        self.assertEqual(items["balance_auec"]["v"], 5)
        self.assertNotIn("shield_faces", items)                 # a list is no item of the closing state

    def test_a_list_holding_a_list_or_a_dict_is_still_skipped(self):
        for faces in ([[0.5]], [{"a": 1}], {"a": 1}):
            data = self.data(faces)
            rec = recordread.Recording(recordread.record_dir(data) / RUN)
            self.assertTrue(any("unexpected type" in x for x in rec.problems), faces)
            self.assertNotIn("shield_faces", rec.tel)


class TelShownNames(Case):
    """`record`'s default text shows a TEL change only for the names it showed before plan T539
    (`TEL_SHOWN`); every other name, the balance among them, only with --all; --json holds all."""

    def data(self):
        data = self.folder()
        b = Build()
        b.tel(PRESS, balance_auec=987654321, **{"o.actor.vitals.heart_rate": 71.5, "decoys": 47})
        b.write(recordread.record_dir(data))
        return data

    def out(self, data, **kw):
        return recordread.command(data, captures_folder=self.folder(), live=None, tz=TZ, **kw)

    def test_the_default_text_shows_no_new_name(self):
        text = self.out(self.data())
        self.assertIn("decoys 47", text)
        for word in ("balance_auec", "987654321", "heart_rate", "71.5"):
            self.assertNotIn(word, text)

    def test_all_and_json_show_every_name(self):
        data = self.data()
        text = self.out(data, show_all=True)
        self.assertIn("balance_auec 987654321", text)
        self.assertIn("o.actor.vitals.heart_rate 71.5", text)
        doc = json.loads(self.out(data, json_=True))
        tel = " ".join(e["text"] for e in doc["entries"] if e["src"] == "TEL")
        self.assertIn("balance_auec 987654321", tel)
        self.assertIn("o.actor.vitals.heart_rate 71.5", tel)

    def test_the_shown_names_are_the_writers_names_before_the_plan(self):
        self.assertEqual(len(recordread.TEL_SHOWN), 44)
        self.assertTrue(recordread.TEL_SHOWN >= {"speed_mps", "vehicle_class", "weapon_preset", "warn_misl", "decoys"})
        self.assertNotIn("balance_auec", recordread.TEL_SHOWN)


if __name__ == "__main__":
    unittest.main()


# ---------------------------------------------------------------------------- T278: the recorder's first-use faults

def _live_with(sessions):
    """A LIVE folder of invented logs: [(file name or None for Game.log, first ISO time, last ISO time)]."""
    from scdash import config
    live = Path(tempfile.mkdtemp(prefix="scdash-rr-live-"))
    (live / "logbackups").mkdir()
    for name, first, last in sessions:
        p = config.game_log(live) if name is None else config.backups_dir(live) / name
        p.write_text('<%s> BackupNameAttachment=" T278 test"  -- used by backup system\n<%s> a line\n' % (first, last),
                     encoding="utf-8")
    return live


def _iso(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:23] + "Z"


class FirstUseFaults(Case):
    """T278: the five faults the first recordings of 2026-12-04 showed (A to E) and the lead's sixth (F).
    Each test fails on the code before T278."""

    def live(self, sessions):
        live = _live_with(sessions)
        self.addCleanup(shutil.rmtree, live, True)
        return live

    # -- A: the reader merges the log whose session lies in the recording
    def test_a_a_stale_log_line_is_passed_over_for_the_session_in_the_recording(self):
        live = self.live([("Game old.log", _iso(T0 - 9_000_000), _iso(T0 - 7_000_000)),
                          (None, _iso(T0 - 4000), _iso(T0 + 600_000))])
        b = Build().add(50, "log", what="session", first=_iso(T0 - 9_000_000), change=1) \
                   .add(3000, "log", what="session", first=_iso(T0 - 4000), change=1)
        rec = recordread.Recording(b.write(self.folder()))
        path, how = recordread.log_for(rec, live)
        self.assertEqual((path.name, how), ("Game.log", "by the recording's log line"))

    def test_a_by_time_the_session_overlapping_most_wins(self):
        live = self.live([("Game old.log", _iso(T0 - 900_000), _iso(T0 - 19_000)),     # ended 19 s before it
                          (None, _iso(T0 + 1000), _iso(T0 + 600_000))])
        rec = recordread.Recording(Build().write(self.folder()))
        path, how = recordread.log_for(rec, live)
        self.assertEqual((path.name, how), ("Game.log", "by time"))

    # -- B: item 27 read T278's marks, the launcher gone mark the exit taken 5 to 10 s after the launcher's end.
    # Since T452 (PLAN §7, C-R4) such a recording (no `waited` key on the mark) reads `seen`, whole: none of
    # T278's verdicts, which rested on that old 5 s, is given any more. The shapes are T278's own cases.
    def quit_marks(self, gone, asked, held=None):
        b = Build().add(500, "svc", what="launcher post").add(gone, "svc", what="launcher gone")
        if held is not None:
            b.add(held, "svc", what="window close held")
        b.add(asked, "svc", what="window close asked", why="launcher").add(asked + 400, "svc", what="window closed")
        return recordcheck.c27(self.ctx(b, log=[{"t": T0 + 100, "kind": "quit"}]))

    def test_b_a_recording_from_before_t452_is_seen_whole(self):
        for gone, asked, held in ((9500, 9500, None), (7500, 7500, None), (7500, 13500, None), (7500, 13500, 8000),
                                  (7500, 9000, None), (9500, 12500, None), (2500, 9500, None), (3000, 3000, None)):
            with self.subTest(gone=gone, asked=asked, held=held):
                r = self.quit_marks(gone, asked, held)
                self.assertEqual((r["verdict"], r["parts"]), ("seen", None), r)
                self.assertIn("recorded before T452: its launcher gone mark is the exit taken 5 to 10 s after the "
                              "launcher's end", r["evidence"])

    def test_b_the_look_is_window_py_s(self):
        from scdash import window
        self.assertEqual(recordcheck.LAUNCHER_LOOK_MS, int(window.GameWindow.LAUNCHER_LOOK_SECONDS * 1000))
        self.assertFalse(hasattr(recordcheck, "GONE_AFTER_MS"))
        self.assertFalse(hasattr(recordcheck, "WINDOW_MAX_MS"))

    # -- C: open, not cut short
    def test_c_an_open_recording_is_open(self):
        p = Build(end=False).press("MTQ", 27, 3000).write(recordread.record_dir(self.folder()))
        last = json.loads(p.read_text(encoding="utf-8").splitlines()[-1])["t"] / 1000
        with open(p, "ab") as f:
            f.write(b'{"t":1,"m":5000,"k":"btn","d":"MT')     # the writer's line in hand
        rec = recordread.Recording(p, now=last + 30)
        self.assertTrue(rec.open)
        self.assertEqual(rec.problems, [])
        row = recordread.summary_row(rec, tz=TZ)
        self.assertEqual((row["open"], row["clean"]), (True, False))
        self.assertIn("  open  ", recordread.render_list([dict(row, _start=rec.start_ms)], TZ))
        self.assertIn("open: its last line so far at", recordread.render_text(rec, [], tz=TZ))
        self.assertNotIn("cut short", recordread.render_text(rec, [], tz=TZ))

    def test_c_a_silent_or_closed_one_is_cut_short(self):
        data = self.folder()
        p = Build(end=False).write(recordread.record_dir(data))
        last = json.loads(p.read_text(encoding="utf-8").splitlines()[-1])["t"] / 1000
        rec = recordread.Recording(p, now=last + recordread.OPEN_FRESH_S + 1)      # no sync for 2.5 min
        self.assertFalse(rec.open)
        self.assertTrue(any("cut short" in x for x in rec.problems))
        (recordread.record_dir(data) / recorder.INDEX).write_text(
            json.dumps({"recordings": [{"name": RUN, "start": T0, "end": T0 + 9000, "why": "tail over"}]}), encoding="utf-8")
        rec = recordread.load(p, data, now=last + 1)                                # closed by the index
        self.assertFalse(rec.open)
        self.assertTrue(any("cut short" in x for x in rec.problems))

    # -- D: item 26 counts a jump, not every speed dash
    def test_d_a_dash_at_a_power_off_is_no_jump(self):
        b = Build(tel={"esp": True}).tel(1000, speed_mps=None, power_engines=False) \
                                    .page(1100, band=dict(BASE_BAND, dash=True), master=None)
        self.assertIsNone(recordcheck.c26(self.ctx(b)))

    def test_d_the_limiter_esp_pair_alone_is_no_jump(self):
        # T317: the old rule (limiter on, ESP off) alone, in SCM with the shields up: readouts' jump rule
        # reads no jump, so nothing comes up (it was listed "not counted as a jump" until then)
        b = Build(tel={"esp": True}).tel(1000, speed_limiter=True, esp=False) \
                                    .page(1100, band=dict(BASE_BAND, dash=True), master="NAV").tel(4000, esp=True)
        self.assertIsNone(recordcheck.c26(self.ctx(b)))

    def test_d_a_jump_judged_and_another_ship_s_arrival_not_counted(self):
        def jump(master, cls="MISC_Test", dash=True):
            b = Build(tel=NAV_TEL).tel(1000, speed_limiter=True, esp=False) \
                .page(1100, band=dict(BASE_BAND, dash=dash), master=master).tel(6000, speed_limiter=False, esp=True)
            return recordcheck.c26(self.ctx(b, log=[{"t": T0 + 6500, "kind": "quantum_arrived", "vehicle_class": cls}]))
        r = jump("NAV")
        self.assertEqual(r["verdict"], "agreed")
        self.assertIn("a jump (arrival at ", " ".join(r["evidence"]))
        self.assertEqual(jump("SCM")["verdict"], "differed")
        self.assertEqual(jump("NAV", dash=False)["verdict"], "differed")         # review T316 (RM16): NAV, no dash
        r = jump("NAV", cls="AEGS_Other")                                        # the jump judged; the arrival not ours
        self.assertEqual(r["verdict"], "agreed")
        self.assertIn("a jump (no quantum arrival in the log)", " ".join(r["evidence"]))
        b = Build(tel=NAV_TEL).page(1100, band=dict(BASE_BAND, dash=True), master="NAV")
        r = recordcheck.c26(self.ctx(b, log=[{"t": T0 + 6500, "kind": "quantum_arrived", "vehicle_class": "MISC_Test"}]))
        self.assertEqual(r["verdict"], "seen")                                   # an arrival with no jump by the rule
        self.assertIn("no jump by the jump rule in the readings around it", " ".join(r["evidence"]))

    # -- E: item 12 accepts the operator rule's word after a master switch
    def test_e_a_master_switch_before_the_knob(self):
        golem = {"vehicle_class": "DRAK_Golem"}
        b = Build(tel=golem).add(1000, "reset", why="seat").page(1100, mode="SCM").add(1500, "master", master="SCM") \
                            .add(6000, "master", master="NAV").page(6100, mode="NAV/?")
        r = recordcheck.c12(self.ctx(b))
        self.assertEqual(r["verdict"], "consistent", r)
        self.assertIn("until the master switch", " ".join(r["evidence"]))
        b.page(4000, mode="SCM/?")                      # a word before any switch or knob: still differed
        self.assertEqual(recordcheck.c12(self.ctx(b))["verdict"], "differed")
        # the first word in the reset's own turn (one m); a page word naming the new master 6 ms before its
        # master line is the switch's own (T299: on 2026-12-04 the page lines came 0 to 16 ms after, never before)
        b = Build(tel=golem).add(1000, "reset", why="seat").add(1000, "master", master="NAV").page(1000, mode="NAV") \
                            .page(5994, mode="SCM/?").add(6000, "master", master="SCM")
        self.assertEqual(recordcheck.c12(self.ctx(b))["verdict"], "consistent")
        # as on 2026-12-04: the switch's word at its master line's own m
        b = Build(tel=golem).add(1000, "reset", why="seat").add(1000, "master", master="NAV").page(1000, mode="NAV") \
                            .add(6000, "master", master="SCM").page(6000, mode="SCM/?")
        self.assertEqual(recordcheck.c12(self.ctx(b))["verdict"], "consistent")

    # -- F: every date printed is the local date of the time beside it
    def test_f_local_dates_across_midnight(self):
        t0 = int(datetime(2026, 12, 5, 7, 50, 0, tzinfo=timezone.utc).timestamp() * 1000)    # 11:50 PM Dec 4 local
        from unittest import mock
        with mock.patch(__name__ + ".T0", t0):
            b = Build().press("MTQ", 20, 900_000)      # 12:05 AM Dec 5 local
            rec = recordread.Recording(b.write(self.folder(), name="run-2026-12-05T07-50-00-000Z.jsonl"))
        ctx = recordcheck.Context(rec, None, None, None, TZ, ("MISC_Test",))
        res = {r["id"]: r for r in recordcheck.run_checks([ctx])}
        self.assertEqual(res["2"]["evidence"], ["2026-12-04 head: rig on"])
        self.assertTrue(res["23"]["evidence"][0].startswith("2026-12-05 00:05:00.000 knob 4"), res["23"])
        text = recordread.render_text(rec, recordread.entries(rec), tz=TZ)
        self.assertIn("Started   12/04/2026 11:50:00 PM    ended 12/05/2026 12:05:10 AM", text)
        self.assertIn("\n      2026-12-05\nRIG   00:05:00.000", text)


class ReviewFixes(Case):
    """T299: the findings of T278's review (T289), F1 to F7. Each test fails on T278's code, or under the
    review's mutation it names (`mutate.py`)."""

    G = {"vehicle_class": "DRAK_Golem"}

    def live(self, sessions):
        live = _live_with(sessions)
        self.addCleanup(shutil.rmtree, live, True)
        return live

    # -- item 12
    def test_f1_e3_a_reset_with_nothing_judged_is_seen(self):
        b = Build(tel=self.G).add(1000, "reset", why="seat").page(1100, mode="SCM").press("MTQ", 20, 1500) \
                             .page(1600, mode="SCM/MINE")
        r = recordcheck.c12(self.ctx(b))
        self.assertEqual(r["verdict"], "seen", r)          # was `consistent` with no span judged (probe E1)
        self.assertIn("the knob 0.5 s after the reset, inside the page's 2 s: nothing judged", " ".join(r["evidence"]))
        b.add(20000, "reset", why="seat").page(20100, mode="SCM")    # a second reset, judged to the end
        self.assertEqual(recordcheck.c12(self.ctx(b))["verdict"], "consistent")

    def test_f4_the_evidence_names_what_ended_the_span(self):
        b = Build(tel=self.G, end=False).add(1000, "reset", why="seat").page(1100, mode="SCM")
        ev = " ".join(recordcheck.c12(self.ctx(b))["evidence"])
        self.assertIn("the recording's end 0.1 s after the reset", ev)            # probe E2
        self.assertNotIn("master switch", ev)
        b = Build(tel=self.G).add(1000, "reset", why="seat").add(1000, "master", master="SCM").page(1000, mode="SCM") \
                             .add(2500, "master", master="NAV").page(2500, mode="NAV/?")
        r = recordcheck.c12(self.ctx(b))
        self.assertEqual(r["verdict"], "seen")
        self.assertIn("a master switch 1.5 s after the reset", " ".join(r["evidence"]))
        b = Build(tel=self.G).add(1000, "reset", why="seat").page(1100, mode="SCM")
        r = recordcheck.c12(self.ctx(b))
        self.assertEqual(r["verdict"], "consistent")
        self.assertIn("MODE showed the master alone until the recording's end", " ".join(r["evidence"]))

    def test_f3_the_word_after_a_switch_is_given_not_called_the_rule_s(self):
        b = Build(tel=self.G).add(1000, "reset", why="seat").page(1100, mode="SCM").add(1500, "master", master="SCM") \
                             .add(6000, "master", master="NAV").page(6050, mode="NAV/MSL")
        r = recordcheck.c12(self.ctx(b))
        ev = " ".join(r["evidence"])
        self.assertEqual(r["verdict"], "consistent")
        self.assertIn("after it MODE showed NAV/MSL, which this check does not judge", ev)
        self.assertNotIn("operator rule", ev)                                    # probe E4

    def test_f6_e2_a_word_before_a_switch_is_judged_unless_it_names_the_new_master(self):
        def at(m, word):
            b = Build(tel=self.G).add(1000, "reset", why="seat").page(1100, mode="SCM") \
                .add(1500, "master", master="SCM").page(m, mode=word).add(6000, "master", master="NAV") \
                .page(6050, mode="NAV/?")
            return recordcheck.c12(self.ctx(b))
        self.assertEqual(at(5100, "SCM/GUN")["verdict"], "differed")             # the old master, 0.9 s before (E3)
        r = at(5100, "NAV/?")                                                    # the switch's own word come early
        self.assertEqual(r["verdict"], "consistent", r)
        self.assertIn("its word NAV/? at", " ".join(r["evidence"]))
        self.assertIn("900 ms before its master line", " ".join(r["evidence"]))
        self.assertEqual(at(4900, "NAV/?")["verdict"], "differed")               # past SWITCH_SLACK_MS: judged
        self.assertEqual(recordcheck.SWITCH_SLACK_MS, 1000)

    def test_e4_a_later_reset_restarts_the_switch_count(self):
        b = Build(tel=self.G).add(1000, "reset", why="seat").add(1000, "master", master="SCM") \
                             .add(5000, "reset", why="rig").add(5000, "master", master="NAV")
        self.assertIsNone(recordcheck.master_switch_after(self.ctx(b), 1000))
        b.add(8000, "master", master="SCM")
        self.assertEqual(recordcheck.master_switch_after(self.ctx(b), 1000), (8000, "SCM"))
        b = Build(tel=self.G).add(1000, "reset", why="seat").add(1000, "master", master=None) \
                             .add(1000, "master", master="SCM").add(4000, "master", master="NAV")
        self.assertEqual(recordcheck.master_switch_after(self.ctx(b), 1000), (4000, "NAV"))   # no word, then a word at one m

    # -- item 26
    def jump(self, tel, log_cls, page=None, off=6000, jump=True):
        b = Build(tel=dict(NAV_TEL if jump else {"esp": True}, **tel)).tel(1000, speed_limiter=True, esp=False) \
            .page(1100, **(page or {"band": dict(BASE_BAND, dash=True), "master": "NAV"})) \
            .tel(off, speed_limiter=False, esp=True)
        return recordcheck.c26(self.ctx(b, log=[{"t": T0 + off + 500, "kind": "quantum_arrived", "vehicle_class": log_cls}]))

    def test_f2_an_arrival_the_readings_cannot_place_is_seen(self):
        # probe D1: the stream gives no class; with no jump by the rule around it the arrival alone is `seen`
        r = self.jump({"vehicle_class": None}, "ANVL_Liberator", jump=False)
        self.assertEqual(r["verdict"], "seen", r)
        self.assertIn("the readings cannot place it", " ".join(r["evidence"]))
        r = self.jump({"vehicle_class": None}, "ANVL_Liberator")                 # the jump itself is still judged
        self.assertEqual(r["verdict"], "agreed", r)
        self.assertIn("the readings cannot place it", " ".join(r["evidence"]))
        r = self.jump({}, "ANVL_Liberator", jump=False)                          # a class read, another ship's
        self.assertIsNone(r)

    def test_d5_d6_a_jump_the_page_cannot_show_is_seen(self):
        r = self.jump({}, "MISC_Test", page={"band": None, "master": "NAV"})
        self.assertEqual(r["verdict"], "seen", r)
        self.assertIn("the band not drawn", " ".join(r["evidence"]))
        r = self.jump({}, "MISC_Test", off=2500)                                 # a spell of 1.5 s
        self.assertEqual(r["verdict"], "seen", r)
        self.assertIn("1.5 s, not longer than the page's 2 s", " ".join(r["evidence"]))
        r = self.jump({}, "MISC_Test", off=3000)                                 # exactly 2 s: still not judged
        self.assertEqual(r["verdict"], "seen", r)
        self.assertEqual(self.jump({}, "MISC_Test")["verdict"], "agreed")        # the same jump, long enough

    # -- open or cut short
    def open_at(self, age, step_back=0):
        b = Build(end=False).press("MTQ", 27, 3000)
        if step_back:
            b.add(4000, "sync", t=T0 + 4000 - step_back).press("MTQ", 27, 5000)
        p = b.write(self.folder())
        last = json.loads(p.read_text(encoding="utf-8").splitlines()[-1])["t"] / 1000
        return recordread.Recording(p, now=last + age)

    def test_f5_c3_open_or_cut_by_the_last_line_in_file_order(self):
        self.assertTrue(self.open_at(10, step_back=3_600_000).open)              # clock set back 1 h (probe C3)
        rec = self.open_at(-100)                                                 # a last line in the future (C4)
        self.assertFalse(rec.open)
        self.assertTrue(any("cut short" in x for x in rec.problems))
        self.assertTrue(self.open_at(149).open)
        self.assertFalse(self.open_at(200).open)                                 # 2 min 30 s at most, in seconds

    def test_c6_a_window_past_an_open_recording_s_last_line_says_open(self):
        for age, words in ((30, "is still open, not yet past it,"), (1000, "is cut short")):
            rec = self.open_at(age)
            ctx = recordcheck.Context(rec, None, None, None, TZ, ("MISC_Test",))
            self.assertIn(words, recordcheck.unseen(ctx, rec.last_m - 1000, rec.last_m + 5000))

    # -- the log merged by time
    def test_a2c_a_session_ended_within_a_minute_before_counts_by_time(self):
        rec = recordread.Recording(Build().write(self.folder()))
        for ended, want in ((30_000, ("Game old.log", "by time")), (90_000, (None, "no log session overlaps it"))):
            live = self.live([("Game old.log", _iso(T0 - 900_000), _iso(T0 - ended)),
                              (None, _iso(T0 + 7_200_000), _iso(T0 + 8_000_000))])
            path, how = recordread.log_for(rec, live)
            self.assertEqual((path.name if path else None, how), want)

    # -- item 27
    def test_b5_a_close_the_game_s_rule_asked_is_not_the_launcher_s(self):
        b = Build().add(500, "svc", what="launcher post").add(7500, "svc", what="launcher gone", waited=True) \
                   .add(7500, "svc", what="window close asked", why="game") \
                   .add(13500, "svc", what="window close asked", why="launcher").add(13900, "svc", what="window closed")
        r = recordcheck.c27(self.ctx(b, log=[{"t": T0 + 100, "kind": "quit"}]))
        self.assertEqual(r["parts"]["window"], "differed", r)                     # the launcher's ask, 6 s after gone


class JumpRule(Case):
    """T317: item 26 decides a jump by readouts' jump rule (`readouts._jump`, T292), not by the limiter-ESP pair
    alone, which also held seated in a dark ship and landing in SCM [seen, the recordings of 2026-12-04 and 05].
    The readings and times here are invented, shaped on what T292 read off those recordings. Each test fails
    with the pair swapped back into `jump_spells`."""
    DARK = {"power_powerplants": False, "power_engines": False, "power_shield_generators": False,
            "power_shield_emitters": False, "warn_qdrv": "OFF", "speed_mps": None, "speed_limiter": True, "esp": False}

    def dash(self, b, m, dash, master):
        return b.page(m, band=dict(BASE_BAND, dash=dash), master=master)

    def test_an_unpowered_seated_stretch_is_no_jump(self):
        # 239 s seated in a dark ship with the pair holding, then a power-up whose quantum light lights for 2 s
        # with the engines still off (the Liberator, 8:05 PM Dec 4), then flight ready, ESP on
        b = self.dash(Build(tel=self.DARK), 300, True, None) \
            .tel(239_000, power_powerplants=True).tel(240_000, warn_qdrv="NOMINAL").tel(242_000, warn_qdrv="OFF") \
            .tel(246_000, power_engines=True, power_shield_generators=True, power_shield_emitters=True, speed_mps=0.0) \
            .page(246_100, band=dict(BASE_BAND), master="SCM").tel(248_000, esp=True)
        ctx = self.ctx(b)
        self.assertEqual(recordcheck.jump_spells(ctx), [])
        self.assertIsNone(recordcheck.c26(ctx))

    def test_a_landing_in_scm_with_the_gear_down_is_no_jump(self):
        # SCM, engines and shields on, the quantum light off; ESP goes off for the 11 s of the landing; a quantum
        # light in SCM (a drive fault) with the shields up is no jump either
        b = Build(tel={"speed_limiter": True, "esp": True, "power_shield_emitters": True, "gear": "RETRACTED"}) \
            .tel(4000, gear="DEPLOYING").tel(5000, gear="DEPLOYED", esp=False, speed_mps=3.0) \
            .tel(8000, warn_qdrv="MINOR_ON").tel(16_000, esp=True, landed=True, speed_mps=0.0)
        ctx = self.ctx(b)
        self.assertEqual(recordcheck.jump_spells(ctx), [])
        self.assertIsNone(recordcheck.c26(ctx))

    def test_arena_commander_nav_with_esp_off_is_no_jump(self):
        # T761: the M80 in Arena Commander (Dec 13, 6:04 PM): ESP off for the whole flight, so NAV alone met
        # the rule and the page drew the dash [seen]; with no drive's mark (readouts.JumpMark) no spell here
        b = self.dash(Build(tel=dict(BASE_TEL, speed_limiter=True, esp=False, g_safe=True,
                                     power_shield_emitters=True, gear="RETRACTED")), 300, False, "SCM") \
            .tel(20_000, warn_qdrv="NOMINAL", power_shield_generators=False, power_shield_emitters=False,
                 speed_mps=220.0)
        self.dash(b, 20_100, True, "NAV").tel(25_000, g_safe=False, speed_mps=480.0) \
            .tel(46_000, warn_qdrv="OFF", power_shield_generators=True, power_shield_emitters=True, g_safe=True)
        self.dash(b, 46_100, False, "SCM").tel(60_000, warn_qdrv="NOMINAL", power_shield_generators=False,
                                                power_shield_emitters=False)
        self.dash(b, 60_100, True, "NAV").tel(90_000, speed_mps=300.0)
        ctx = self.ctx(b)
        self.assertEqual(recordcheck.jump_spells(ctx), [])
        self.assertIsNone(recordcheck.c26(ctx))

    def test_g_safe_on_at_the_start_is_no_jump(self):
        # T761: Dec 8, 7:43 PM, the Golem OX: ESP off with G-safe on, G-safe off 13 s later, the speed climbing
        # [seen]: no drive's mark at the spell's start, so no spell, also once G-safe goes off
        b = Build(tel=dict(BASE_TEL, **NAV_TEL, speed_limiter=True, g_safe=True, gear="RETRACTED")) \
            .tel(10_000, esp=False).tel(23_000, g_safe=False, speed_mps=69.0).tel(30_000, speed_mps=540.0)
        self.assertEqual(recordcheck.jump_spells(self.ctx(b)), [])

    def test_the_drive_mark_is_read_a_turn_before_the_change(self):
        # T761: a recording writes a line only on a change, so ESP's last true reading before a jump can be
        # long before its line; the service took it a turn (TURN_MS) before the change. The same jump with
        # G-safe on at its start is none
        for g, want in ((False, [(40_000, 70_000, True)]), (True, [])):
            with self.subTest(g_safe=g):
                b = Build(tel=dict(BASE_TEL, **NAV_TEL, speed_limiter=True, g_safe=True, gear="RETRACTED",
                                   speed_mps=500.0)) \
                    .tel(40_000, esp=False, g_safe=g).tel(70_000, esp=True, g_safe=True)
                self.assertEqual(recordcheck.jump_spells(self.ctx(b)), want)
        self.assertEqual(recordcheck.TURN_MS, 1000)

    def test_the_pilot_back_in_the_seat(self):
        # T761: the pilot stands up in the middle of a jump and sits back down in it [seen, twice]: the vehicle
        # (its class here, the recording keeps no entity name) of the last marked spell, ESP not read true
        # since, is the same jump, G-safe on or not; a seat taken in a jump with no jump before has no history
        # in its stay, and is one with G-safe off
        nav = dict(BASE_TEL, **NAV_TEL, speed_limiter=True, g_safe=True, gear="RETRACTED", speed_mps=500.0)
        up = dict(in_vehicle=False, locomotion="ON_FOOT", speed_limiter=None, esp=None, g_safe=None)
        b = Build(tel=nav).tel(10_000, esp=False, g_safe=False).tel(20_000, **up) \
            .tel(220_000, in_vehicle=True, locomotion="SEATED", speed_limiter=True, esp=False, g_safe=True) \
            .tel(260_000, esp=True)
        self.assertEqual(recordcheck.jump_spells(self.ctx(b)), [(10_000, 20_000, True), (220_000, 260_000, True)])
        b = Build(tel=nav).tel(20_000, **up) \
            .tel(220_000, in_vehicle=True, locomotion="SEATED", speed_limiter=True, esp=False, g_safe=False) \
            .tel(260_000, esp=True)
        self.assertEqual(recordcheck.jump_spells(self.ctx(b)), [(220_000, 260_000, True)])

    def test_a_hop_with_no_arrival_line_is_a_jump(self):
        # seated in a dark ship (the pair holds), flight ready (ESP on), NAV, the quantum key, a hop of 18 s to a
        # marker: the log has no arrival for a hop [seen, T292; that it is a jump is inferred]
        b = self.dash(Build(tel=self.DARK), 300, True, None) \
            .tel(10_000, power_powerplants=True, power_engines=True, power_shield_generators=True,
                 power_shield_emitters=True, speed_mps=0.0).page(10_100, band=dict(BASE_BAND), master="SCM") \
            .tel(12_000, esp=True) \
            .tel(20_000, warn_qdrv="NOMINAL", power_shield_generators=False, power_shield_emitters=False, speed_mps=400.0) \
            .page(20_100, master="NAV").press("MTQ", 7, 30_000, hold=1300) \
            .tel(31_000, esp=False)
        self.dash(b, 31_100, True, "NAV").tel(49_000, esp=True, speed_mps=37.0)
        self.dash(b, 49_100, False, "NAV")
        ctx = self.ctx(b)
        self.assertEqual(recordcheck.jump_spells(ctx), [(31_000, 49_000, True)])
        r = recordcheck.c26(ctx)
        self.assertEqual(r["verdict"], "agreed", r)
        self.assertEqual(len(r["evidence"]), 1, r)
        self.assertIn("a jump (no quantum arrival in the log): speed dash True, MODE master NAV", r["evidence"][0])

    def test_a_long_jump_on_a_two_leg_route(self):
        # a route of two legs in NAV (the first logs no arrival, the second does, 0.9 s before its end), then SCM
        # and a landing with the gear down (ESP off for 11 s): two jumps judged, the landing nothing
        b = Build(tel=dict(NAV_TEL, speed_limiter=True)).page(300, master="NAV").tel(10_000, esp=False)
        self.dash(b, 10_100, True, "NAV").tel(219_700, esp=True)
        self.dash(b, 219_800, False, "NAV").tel(240_000, esp=False)
        self.dash(b, 240_100, True, "NAV").tel(280_100, esp=True)
        self.dash(b, 280_200, False, "NAV").tel(290_000, warn_qdrv="OFF", power_shield_generators=True,
                                                  power_shield_emitters=True)
        self.dash(b, 290_100, False, "SCM").tel(300_000, esp=False, speed_mps=3.0).tel(311_000, esp=True, landed=True)
        ctx = self.ctx(b, log=[{"t": T0 + 279_200, "kind": "quantum_arrived", "vehicle_class": "MISC_Test"}])
        self.assertEqual(recordcheck.jump_spells(ctx), [(10_000, 219_700, True), (240_000, 280_100, True)])
        r = recordcheck.c26(ctx)
        self.assertEqual(r["verdict"], "agreed", r)
        self.assertEqual(len(r["evidence"]), 2, r)
        self.assertIn("a jump (no quantum arrival in the log): speed dash True, MODE master NAV", r["evidence"][0])
        self.assertIn("a jump (arrival at ", r["evidence"][1])
        self.assertIn("speed dash True, MODE master NAV", r["evidence"][1])

    def test_a_reading_not_sent_is_seen_and_judges_nothing(self):
        no_emitters = {k: v for k, v in NAV_TEL.items() if k != "power_shield_emitters"}     # BASE_TEL has none
        b = Build(tel=dict(no_emitters, speed_limiter=True)).page(300, master="NAV").tel(1000, esp=False)
        self.dash(b, 1100, True, "NAV").tel(21_000, esp=True)
        ctx = self.ctx(b)
        self.assertEqual(recordcheck.jump_spells(ctx), [(1000, 21_000, None)])
        r = recordcheck.c26(ctx)
        self.assertEqual(r["verdict"], "seen", r)
        self.assertEqual(r["evidence"], [ctx.at(1000) + " the jump rule not known for 20.0 s (power_shield_emitters "
                                                       "not sent): not judged"])
        # an arrival by it: one line, naming what is not sent; the spell is not listed again
        r = recordcheck.c26(self.ctx(b, log=[{"t": T0 + 20_500, "kind": "quantum_arrived", "vehicle_class": "MISC_Test"}]))
        self.assertEqual(r["verdict"], "seen", r)
        self.assertEqual(len(r["evidence"]), 1, r)
        self.assertIn("the jump rule not known around it (power_shield_emitters not sent): not judged", r["evidence"][0])
        # the quantum light gone (None) in the middle of a jump: the jump judged, the rest listed, not judged
        b = Build(tel=dict(NAV_TEL, speed_limiter=True)).page(300, master="NAV").tel(1000, esp=False)
        self.dash(b, 1100, True, "NAV").tel(11_000, warn_qdrv=None).tel(31_000, esp=True)
        ctx = self.ctx(b)
        self.assertEqual(recordcheck.jump_spells(ctx), [(1000, 11_000, True), (11_000, 31_000, None)])
        r = recordcheck.c26(ctx)
        self.assertEqual(r["verdict"], "agreed", r)
        self.assertEqual(len(r["evidence"]), 2, r)
        self.assertIn("the jump rule not known for 20.0 s (warn_qdrv not sent): not judged", r["evidence"][1])

    def test_a_not_known_stretch_open_at_the_recording_s_end_is_reported(self):
        # review T316 (RM3b): a spell of None still holding at the last line is listed, `seen`, as one that ended
        no_emitters = {k: v for k, v in NAV_TEL.items() if k != "power_shield_emitters"}
        b = Build(tel=dict(no_emitters, speed_limiter=True)).page(300, master="NAV").tel(1000, esp=False)
        self.dash(b, 1100, True, "NAV")
        ctx = self.ctx(b)
        self.assertEqual(recordcheck.jump_spells(ctx), [(1000, ctx.rec.last_m, None)])
        r = recordcheck.c26(ctx)
        self.assertEqual(r["verdict"], "seen", r)
        self.assertEqual(len(r["evidence"]), 1, r)
        self.assertIn("the jump rule not known for", r["evidence"][0])
        self.assertIn("(power_shield_emitters not sent): not judged", r["evidence"][0])

    def test_the_evidence_comes_in_time_order(self):
        # review T316 (RM15): a jump, then 40 s later an arrival with no jump around it; the arrivals are gone
        # through first, so without the sort the later arrival's line would come first
        b = Build(tel=dict(NAV_TEL, speed_limiter=True)).page(300, master="NAV").tel(1000, esp=False)
        self.dash(b, 1100, True, "NAV").tel(21_000, esp=True)
        self.dash(b, 21_100, False, "NAV")
        r = recordcheck.c26(self.ctx(b, log=[{"t": T0 + 61_000, "kind": "quantum_arrived", "vehicle_class": "MISC_Test"}]))
        self.assertEqual(r["verdict"], "agreed", r)
        self.assertEqual(len(r["evidence"]), 2, r)
        self.assertIn("a jump (no quantum arrival in the log)", r["evidence"][0])
        self.assertIn("no jump by the jump rule in the readings around it", r["evidence"][1])


# ---------------------------------------------------------------------------- the quit's checks after TL-12 (T452)

QUIT = [{"t": T0 + 100, "kind": "quit"}]
HELD_WORDS = "a busy terminal held the launcher's close"
BEFORE_T452 = "recorded before T452: its launcher gone mark is the exit taken 5 to 10 s after the launcher's end"


class QuitAfterTL12(Case):
    """T452 PLAN §7 (queue T450): items U12 and 27 after TL-12 (the window closes with the launcher, the terminal
    in use or not) and after stage W (the `launcher gone` mark is the launcher's end itself, with `waited`;
    `window close asked` carries `own` and `in_use`). Times are invented, in ms on the recording's clock. The
    new tests here fail against the code before T452 (its `u12` waits for a held mark, its `c27` takes the
    gone mark 5 s after the launcher's end and has a held branch of `seen`)."""

    # -- item U12
    def u12(self, b):
        return recordcheck.u12(self.ctx(b))

    def test_u12_a_hold_within_a_second_of_the_launcher_gone_mark_differs(self):
        for after in (0, 500, 1000):
            with self.subTest(after=after):
                b = Build().add(1000, "svc", what="launcher gone", waited=True) \
                           .add(1000 + after, "svc", what="window close held")
                r = self.u12(b)
                self.assertEqual(r["verdict"], "differed", r)
                self.assertIn("close held %d ms after the launcher was seen gone: the launcher's close was held" % after,
                              r["evidence"][0])

    def test_u12_a_hold_that_is_not_the_launcher_s_does_not_differ(self):
        cases = {
            "1,001 ms after": Build().add(1000, "svc", what="launcher gone", waited=True)
                                     .add(2001, "svc", what="window close held"),
            # F5: the launcher closed by hand in play, then the game's own close held by a busy terminal (TL-9)
            "five minutes after": Build().add(1000, "svc", what="launcher gone", waited=False)
                                         .add(301_000, "svc", what="window close held"),
            "a launcher ask between": Build().add(1000, "svc", what="launcher gone", waited=True)
                                             .add(1200, "svc", what="window close asked", why="launcher", in_use=False)
                                             .add(1500, "svc", what="window close held"),
            "before the gone mark": Build().add(900, "svc", what="window close held")
                                           .add(1000, "svc", what="launcher gone", waited=True),
        }
        for name, b in cases.items():
            with self.subTest(name):
                self.assertIs(self.u12(b), recordcheck.NOT_YET)

    def test_u12_a_game_ask_between_does_not_hide_the_hold(self):
        b = Build().add(1000, "svc", what="launcher gone").add(1200, "svc", what="window close asked", why="game",
                                                               in_use=False).add(1500, "svc", what="window close held")
        self.assertEqual(self.u12(b)["verdict"], "differed")

    def test_u12_not_yet(self):
        cases = {
            "no mark": Build(),
            "a launcher ask with in_use false": Build().add(500, "svc", what="window close asked", why="launcher",
                                                            in_use=False).add(900, "svc", what="window closed"),
            "a launcher ask with no in_use": Build().add(500, "svc", what="window close asked", why="launcher")
                                                   .add(900, "svc", what="window closed"),
            "a launcher ask with in_use 1, not a bool": Build().add(500, "svc", what="window close asked",
                                                                    why="launcher", in_use=1)
                                                              .add(900, "svc", what="window closed"),
            "a game ask with in_use true": Build().add(500, "svc", what="window close asked", why="game", in_use=True)
                                                 .add(900, "svc", what="window closed"),
        }
        for name, b in cases.items():
            with self.subTest(name):
                self.assertIs(self.u12(b), recordcheck.NOT_YET)

    def test_u12_agreed_and_seen(self):
        ask = dict(what="window close asked", why="launcher", windows=1, own=False, in_use=True)
        r = self.u12(Build().add(1000, "svc", what="launcher gone", waited=True).add(1000, "svc", **ask)
                     .add(1800, "svc", what="window closed"))
        self.assertEqual(r["verdict"], "agreed", r)
        self.assertIn("close asked with the terminal in use; closed at", r["evidence"][0])
        r = self.u12(Build().add(1000, "svc", what="launcher gone", waited=True).add(1000, "svc", **ask))
        self.assertEqual(r["verdict"], "seen", r)
        self.assertIn("close asked with the terminal in use; no closed mark", r["evidence"][0])

    def test_u12_the_closed_mark_must_follow_the_ask(self):
        # the review of stage C (its mutant M14, every closed mark accepted): a window closed before the in-use
        # launcher ask, and none after it, is not that ask's close
        ask = dict(what="window close asked", why="launcher", windows=1, own=False, in_use=True)
        r = self.u12(Build().add(500, "svc", what="window closed").add(1000, "svc", what="launcher gone", waited=True)
                     .add(1000, "svc", **ask))
        self.assertEqual(r["verdict"], "seen", r)
        self.assertIn("close asked with the terminal in use; no closed mark", r["evidence"][0])

    def test_u12_a_held_launcher_close_then_a_good_one_differs(self):
        b = Build().add(1000, "svc", what="launcher gone").add(1000, "svc", what="window close held") \
                   .add(60_000, "svc", what="launcher gone", waited=True) \
                   .add(60_000, "svc", what="window close asked", why="launcher", in_use=True) \
                   .add(60_500, "svc", what="window closed")
        self.assertEqual(self.u12(b)["verdict"], "differed")

    # -- item 27
    def c27(self, g, a, waited="absent", held=None, closed=True):
        """P at 500, G at P + g, A (the launcher's ask) at G + a, D 400 ms after A; `held` a hold at G + held."""
        gone = {} if waited == "absent" else {"waited": waited}
        b = Build().add(500, "svc", what="launcher post").add(500 + g, "svc", what="launcher gone", **gone)
        if held is not None:
            b.add(500 + g + held, "svc", what="window close held")
        b.add(500 + g + a, "svc", what="window close asked", why="launcher", windows=1, own=True, in_use=False)
        if closed:
            b.add(500 + g + a + 400, "svc", what="window closed")
        return recordcheck.c27(self.ctx(b, log=QUIT))

    def test_27_the_table(self):
        for waited in (True, False, "absent"):
            for g in (2900, 3000, 3100, 9000):
                for a in (-1, 0, 1000, 1001):
                    with self.subTest(waited=waited, g=g, a=a):
                        r = self.c27(g, a, waited)
                        if waited == "absent":
                            self.assertEqual((r["verdict"], r["parts"]), ("seen", None), r)
                            self.assertIn(BEFORE_T452, r["evidence"])
                            continue
                        launcher = "agreed" if g <= 3000 else "seen"            # never differed (F5)
                        window = {-1: "seen", 1001: "differed"}.get(a, "agreed" if waited else "seen")
                        self.assertEqual(r["parts"], {"launcher": launcher, "window": window}, r)
                        want = "differed" if "differed" in (launcher, window) else \
                            "seen" if "seen" in (launcher, window) else "agreed"
                        self.assertEqual(r["verdict"], want, r)
                        text = " | ".join(r["evidence"])
                        if g > 3000 and waited:
                            self.assertIn("the launcher took %.3f s to close after the post" % (g / 1000), text)
                        if g > 3000 and not waited:
                            self.assertIn("seen by a look, up to 5 s after its end", text)
                        if a == -1:
                            self.assertIn("the marks out of order", text)
                        if a == 1001:
                            self.assertIn("the window close was asked 1.001 s after the launcher was seen gone", text)
                        if a in (0, 1000) and not waited:
                            self.assertIn("the launcher's end was seen by a look, up to 5 s late", text)
                        self.assertNotIn(BEFORE_T452, text)

    def test_27_the_launcher_part_is_never_differed(self):
        for waited in (True, False):
            for g in (3001, 5000, 20_000, 120_000):
                with self.subTest(waited=waited, g=g):
                    self.assertEqual(self.c27(g, 0, waited)["parts"]["launcher"], "seen")

    def test_27_the_words_never_round_across_a_limit(self):
        # the review of stage C: 3,001 ms past the 3 s limit read "took 3.0 s ... over 3 s", 1,001 ms "asked 1.0 s"
        for waited, words in ((True, "the launcher took 3.001 s to close after the post, over 3 s"),
                              (False, "the launcher was gone 3.001 s after the post, seen by a look")):
            with self.subTest(waited=waited):
                text = " | ".join(self.c27(3001, 1001, waited)["evidence"])
                self.assertIn(words, text)
                self.assertIn("launcher gone 3.001 s after it", text)
                self.assertIn("the window close was asked 1.001 s after the launcher was seen gone", text)

    def test_27_waited_is_read_as_a_bool_by_key(self):
        for value in (1, "true", None):
            with self.subTest(waited=value):
                r = self.c27(2000, 0, value)
                self.assertEqual(r["parts"], {"launcher": "agreed", "window": "seen"}, r)

    def test_27_a_hold_on_the_launcher_s_close(self):
        for held, a in ((0, 800), (500, 800), (800, 800), (1000, 2000)):
            with self.subTest(held=held, a=a):
                r = self.c27(2000, a, True, held=held)
                self.assertEqual((r["verdict"], r["parts"]["window"]), ("differed", "differed"), r)
                self.assertIn(HELD_WORDS, " | ".join(r["evidence"]))

    def test_27_a_hold_that_is_not_the_launcher_s_is_judged_by_a_alone(self):
        r = self.c27(2000, 2000, True, held=1001)            # between G and A, later than 1 s after G
        self.assertEqual(r["parts"]["window"], "differed", r)
        text = " | ".join(r["evidence"])
        self.assertNotIn(HELD_WORDS, text)
        self.assertIn("the window close was asked 2.000 s after the launcher was seen gone", text)
        for held in (900, -10):                              # after A; before G
            with self.subTest(held=held):
                r = self.c27(2000, 800, True, held=held)
                self.assertEqual(r["parts"], {"launcher": "agreed", "window": "agreed"}, r)

    def test_27_each_missing_mark(self):
        self.assertIs(recordcheck.c27(self.ctx(Build())), recordcheck.NOT_YET)     # no quit
        cases = {
            "post no, launcher gone no, close asked no": Build(),
            "post yes, launcher gone no, close asked no": Build().add(500, "svc", what="launcher post")
                                                                .add(900, "svc", what="window close asked", why="launcher"),
            "post yes, launcher gone yes, close asked no": Build().add(500, "svc", what="launcher post")
                                                                 .add(900, "svc", what="launcher gone", waited=True)
                                                                 .add(900, "svc", what="window close asked", why="game"),
        }
        for words, b in cases.items():
            with self.subTest(words):
                r = recordcheck.c27(self.ctx(b, log=QUIT))
                self.assertEqual((r["verdict"], r["parts"]), ("seen", None), r)
                self.assertIn(words, r["evidence"][0])
        r = self.c27(2000, 0, True, closed=False)                # no closed mark: said, not judged
        self.assertEqual(r["verdict"], "agreed", r)
        self.assertIn("no closed mark", r["evidence"][0])

    def test_27_the_sample_recording_as_it_is(self):
        # the sample holds a quit and no launcher mark at all: `seen` for the missing marks, as before T452
        doc = json.loads(run_cmd(copy_sample(self), checks=True, json_=True))
        r = [c for c in doc["checks"] if c["id"] == "27"][0]
        self.assertEqual(r["verdict"], "seen", r)
        self.assertIn("post no, launcher gone no, close asked no", " | ".join(r["evidence"]))

    def test_c_r6_the_launcher_closed_in_play_then_the_game_s_close_held(self):
        # a recording of the new build: the launcher closed by hand in play (G, line L2), no launcher ask, the
        # game's own close held by a busy terminal five minutes later: differed on neither item
        b = Build().add(1000, "svc", what="launcher gone", waited=True) \
                   .add(300_000, "svc", what="window close held")
        ctx = self.ctx(b, log=[{"t": T0 + 299_000, "kind": "quit"}])
        self.assertIs(recordcheck.u12(ctx), recordcheck.NOT_YET)
        self.assertEqual(recordcheck.c27(ctx)["verdict"], "seen")
        b.add(299_500, "svc", what="launcher post")              # and with a post before the held mark
        ctx = self.ctx(b, log=[{"t": T0 + 299_000, "kind": "quit"}])
        self.assertIs(recordcheck.u12(ctx), recordcheck.NOT_YET)
        self.assertEqual(recordcheck.c27(ctx)["verdict"], "seen")

    def test_the_54_stay_54(self):
        ids = [c["id"] for c in recordcheck.CHECKS if c["id"] not in K_CHECKS]
        self.assertEqual(len(ids), 54)
        self.assertEqual({c["id"]: c["bucket"] for c in recordcheck.CHECKS if c["id"] not in K_CHECKS}, BUCKETS)
        titles = {c["id"]: c["label"] for c in recordcheck.CHECKS}
        self.assertEqual((titles["27"], titles["U12"]), ("Quit: launcher and window close", "Quit while the panel works"))


# ---------------------------------------------------------------------------- stage RC1: the page's new keys

class RC1PageKeys(Case):
    """Stage RC1 (ruling U126): the reader's shapes for a `page` line know the eleven keys; a recording
    from before RC1 (no such key) reads them as null; the pin's marks (U127) are SVC_WORDS."""

    NEW = {"held": 2, "pinned": True, "obj": [1, 3], "ended": "Failed", "tally": [1, 0, 0], "brief": False,
           "site": ["Indoors"], "manifest": [1, 2, 0, 0], "trades": 3, "bought": True, "cards": 1}

    def test_the_new_keys_read_as_series(self):
        b = Build().page(1000, **self.NEW).page(2000, held=1, pinned=None)
        b.add(1500, "svc", what="pin set").add(2500, "svc", what="pin cleared")
        rec = recordread.Recording(b.write(self.folder()))
        self.assertEqual(rec.problems, [])
        for k, v in self.NEW.items():
            self.assertEqual(recordread.value_at(rec.page.get(k), 1200), v, k)
        self.assertEqual((recordread.value_at(rec.page["held"], 2100), recordread.value_at(rec.page["pinned"], 2100)), (1, None))
        self.assertEqual([recordread._svc_text(x) for x in rec.svcs], ["pin set", "pin cleared"])
        self.assertIn("pin set", recordread.SVC_WORDS)
        self.assertIn("pin cleared", recordread.SVC_WORDS)

    def test_an_old_recording_reads_every_new_key_as_null(self):
        rec = recordread.Recording(Build().page(1000, view="cargo").write(self.folder()))
        self.assertEqual(rec.problems, [])
        for k in self.NEW:
            self.assertIsNone(recordread.value_at(rec.page.get(k), 1500), k)

    def test_a_page_line_with_a_key_of_another_shape_is_skipped_and_said(self):
        for key, bad in (("held", "2"), ("pinned", 1), ("obj", "1 of 3"), ("ended", 3), ("tally", [1, "x", 0]),
                         ("site", [1]), ("bought", "yes"), ("cards", 1.5)):
            with self.subTest(key):
                rec = recordread.Recording(Build().page(1000, view="cargo", **{key: bad}).write(self.folder()))
                self.assertTrue(any("unexpected type" in p for p in rec.problems), rec.problems)
                self.assertEqual(recordread.value_at(rec.page.get("view"), 1500), "now", "the line skipped whole")

class C9PageWindow(Case):
    """Item 9's page part (T600): the band's Main lamp FOLLOW_MS after each change of `power_powerplants`,
    judged only when the reading held through that window and the recording observed it whole."""

    @staticmethod
    def band(*power):
        return dict(BASE_BAND, power=list(power))

    def page_part(self, b):
        r = recordcheck.c9(self.ctx(b))
        return (r or {}).get("parts", {}).get("page"), (r or {}).get("evidence", [])

    def test_a_reading_replaced_inside_the_window_is_not_judged(self):
        # Dec 10, the 3:21 PM recording, the C8R Pisces, on this clock: the seat left at 4:04:36.107 PM (the
        # reading gone, the band gone), the seat taken at 4:06:17.537 with the reading off, Flight Ready
        # pressed at .908, the band off at 4:06:18.569, the reading on at 4:06:19.522 and the band on in the
        # same ms, 15 ms before the band was read for the entry's change (FOLLOW_MS after it); then the band's
        # shields on at 4:06:20.553 [seen]. Before T600 the entry's change was judged by that band: differed.
        e = PRESS + 101_430
        b = (Build().tel(PRESS, power_powerplants=None).page(PRESS + 15, band=None)
             .tel(e, power_powerplants=False).press("MTQ", 24, e + 371).page(e + 1032, band=self.band(0, 0, 0, 0))
             .tel(e + 1985, power_powerplants=True).page(e + 1985, band=self.band(1, 1, 0, 1))
             .page(e + 3016, band=self.band(1, 1, 1, 1)))
        part, ev = self.page_part(b)
        self.assertEqual(part, "consistent", ev)
        self.assertTrue(any("not judged" in x and "changed again 1985 ms later" in x for x in ev), ev)

    def test_a_band_still_following_a_late_replacement_is_not_a_fault(self):
        # why the replaced change is skipped, not compared with the reading in force when the band is read:
        # off at PRESS and the band off, on 1,990 ms later and the band on 510 ms after that, within its own
        # FOLLOW_MS; at PRESS + FOLLOW_MS the band still shows off while the reading is already on
        b = (Build().tel(PRESS, power_powerplants=False).page(PRESS + 1000, band=self.band(0, 1, 1, 1))
             .tel(PRESS + 1990, power_powerplants=True).page(PRESS + 2500, band=self.band(1, 1, 1, 1)))
        part, ev = self.page_part(b)
        self.assertEqual(part, "consistent", ev)

    def test_a_real_mismatch_still_differs(self):
        cases = {
            "the band stays off 2 s after power on": Build(tel={"power_powerplants": False}).page(300, band=self.band(0, 0, 0, 0))
                .tel(PRESS, power_powerplants=True),
            "the band stays on 2 s after power off": Build().tel(PRESS, power_powerplants=False),
            "the band follows 1 ms late": Build().tel(PRESS, power_powerplants=False).page(PRESS + 2001, band=self.band(0, 1, 1, 1)),
            "a replaced change, its replacement not followed": Build().tel(PRESS, power_powerplants=False)
                .page(PRESS + 900, band=self.band(0, 1, 1, 1)).tel(PRESS + 1985, power_powerplants=True),
        }
        for name, b in cases.items():
            with self.subTest(name):
                part, ev = self.page_part(b)
                self.assertEqual(part, "differed", ev)
                self.assertIn("except at", ev[0])

    def test_the_window_ends_where_the_band_is_read(self):
        # the band never follows (Main stays on). Replaced at FOLLOW_MS: the band read then may already show
        # the replacement, so the off is not judged, and the on is; replaced 1 ms later: the band had the
        # whole window for the off and did not follow it
        for after, want in ((recordcheck.FOLLOW_MS, "consistent"), (recordcheck.FOLLOW_MS + 1, "differed")):
            with self.subTest(after=after):
                b = Build().tel(PRESS, power_powerplants=False).tel(PRESS + after, power_powerplants=True)
                part, ev = self.page_part(b)
                self.assertEqual(part, want, ev)

    def test_a_window_the_recording_did_not_see_whole_is_not_judged(self):
        ends = Build(end=False).tel(PRESS, power_powerplants=False)                  # the change is the last line
        dropped = Build().tel(PRESS, power_powerplants=False).add(PRESS + 800, "drop", n=12, why="queue full")
        for name, b in (("ends", ends), ("dropped", dropped)):
            with self.subTest(name):
                part, ev = self.page_part(b)
                self.assertIsNone(part, ev)
        both = dropped.tel(PRESS + 20_000, power_powerplants=True).page(PRESS + 20_500, band=self.band(1, 1, 1, 1))
        part, ev = self.page_part(both)
        self.assertEqual(part, "consistent", ev)
        self.assertTrue(any("not judged" in x and "lines were dropped" in x for x in ev), ev)

    def test_with_no_change_judged_there_is_no_page_part(self):
        # the band not drawn FOLLOW_MS after the change (the seat left): nothing compared, so no "consistent"
        b = Build().tel(PRESS, power_powerplants=None).page(PRESS + 15, band=None)
        self.assertIsNone(recordcheck.c9(self.ctx(b)))
        self.assertEqual(self.page_part(Build().tel(PRESS, power_powerplants=True))[0], None, "no change at all")