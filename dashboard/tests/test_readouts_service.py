"""Stage 6b-B: the telemetry reader inside the service (dashboard/CLAUDE.md, "Stage 6 in the
service"; the brief's tests 1 to 11). The service runs `readouts.Readouts`, sets its gate each turn
from the log and the game process, samples it once a turn, and hands the model to `board.build`
and `board.pick` and nowhere else: not to `state.json`, `status`, the service's log or a summary.

Tests 1 to 9 drive a `Service` in this process with a stand-in for `Readouts` (`Scripted`, or the
real `Readouts` holding test_readouts' `StandIn` reader). Tests 10 and 11 run one background
instance with the real reader (`telemetry_sdk.SdkReader`) over `PlayedStream` (test_service_helpers): a
stand-in bridge in the instance's data folder, an empty program file beside the instance's log, and the
log line that announces the stream.

**Nothing here opens a connection.** The reader has none to open (its bridge does, and here that is the
stand-in, which prints lines); no log written here names the game's port; and an instance takes its
program file from beside its own log, where a test's temporary folder holds none unless a test writes
it, and its gate stays shut without that file (`TheGate`, `NoProgramFileOrOff`: the review T077's D). The
in-process cases put an empty file there (`RoCase.make`), which their stand-in readers never read, so
that the gate can open.
Values looked for in files and logs are ones chance cannot produce (`h.STREAM_BALANCE`,
`h.STREAM_SPEED`): a three-digit speed is in every time stamp."""
import json
import os
import random
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
import stream_lib as fake
import test_readouts as rd
from scdash import alerts as alertlib, board as boardlib, config, readouts as ro, service
from scdash import telemetry_readings as tr
from scdash.service import Service
from test_service import Case, Clock, Mono, Probe, answers, make_junction, run_in_thread, settings

BAL, SPEED = h.STREAM_BALANCE, h.STREAM_SPEED
SECRETS = (str(BAL), "{:,}".format(BAL), str(SPEED), "{:,}".format(SPEED))
RUN_A = h.RUN_A.read_bytes()
FIRST, _, REST = RUN_A.partition(b"\n")
PORT_A, PORT_B = 50123, 50177                 # ports a test log announces: nothing listens there
STANDIN_PORT = 50051                          # the stand-in reader's own port, in its status only
SEAT_LEFT = rd.SEAT_LEFT


def announcement(port, stamp=b"<2026-11-26T23:11:21.000Z>"):
    return stamp + h.STREAM_TAG + b"%d [Insecure]\r\n" % port


def announced(port, data=RUN_A):
    """`data` with the stream's announcement right after its first line (the start-up block)."""
    first, sep, rest = data.partition(b"\n")
    return first + sep + announcement(port) + rest


def first_line(stamp):
    """A log's first line for another session (another time, another backup name)."""
    return (b'<%s> BackupNameAttachment=" Build(13220821) 26 Nov 26 (%s)"  -- used by backup system\r\n'
            % (stamp.encode(), stamp[11:19].replace(":", " ").encode()))


class Req:
    """What a route handler gets, for calling one directly (test_wiring's)."""

    def __init__(self, body):
        self.json = body


def board(svc):
    return json.loads(svc.hub.latest)["board"]


_CLI = []


SOURCE_LINES = "\n  Source    sdk (CIG's bridge feeds the page)\n  Bridge    "


def condition_words(t):
    """`cli_words()` without its two last lines, the source and the bridge, which every block has."""
    text, sep, bridge = cli_words()(t).partition(SOURCE_LINES)
    assert sep and "\n" not in bridge, (text, bridge)
    return text


def cli_words():
    """scdash.py's `_telemetry_words`, the status lines (the script loaded once, as a module)."""
    if not _CLI:
        import importlib.util
        spec = importlib.util.spec_from_file_location("scdash_cli_telemetry_test", str(h.SCRIPT))
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        _CLI.append(cli._telemetry_words)
    return _CLI[0]


def cut_at(data, marker):
    lines = data.split(b"\n")
    i = next(i for i, x in enumerate(lines) if marker in x)
    return b"\n".join(lines[:i + 1]) + b"\n"


class Scripted:
    """A stand-in for `readouts.Readouts`: every call the service makes is recorded. `sample()`
    gives `model`; with `gated`, only while the last `allow()` opened the gate, as the real one.
    `status()` gives `state`, `reason` and `port` (its own: nothing listens there)."""

    def __init__(self, gated=False, state="waiting"):
        self.gated = gated
        self.model = None
        self.on = False
        self.calls = []
        self.state, self.reason, self.port = state, "", STANDIN_PORT
        self.version = 0
        self._last = None
        self.join_sleeps = False
        self.join_ends_after = None           # seconds after which a join sees the thread end
        self.join_took = None                 # how long the last join() waited
        self.watch = None                     # called from stop() and join() (test 8)

    def start(self):
        self.calls.append(("start",))

    def stop(self):
        self.calls.append(("stop",))
        if self.watch:
            self.watch("stop")

    def join(self, timeout=None):
        self.calls.append(("join", timeout))
        if self.watch:
            self.watch("join")
        t0 = time.monotonic()
        try:
            if self.join_sleeps:
                time.sleep(timeout)
                return False
            if self.join_ends_after is not None:            # a thread that ends that long after the stop
                time.sleep(min(timeout, self.join_ends_after))
                return timeout >= self.join_ends_after
            return True
        finally:
            self.join_took = time.monotonic() - t0

    def allow(self, on, port=None):
        self.calls.append(("allow", on, port))
        self.on = on is True

    def nudge(self):
        self.calls.append(("nudge",))

    def sample(self):
        self.calls.append(("sample",))
        m = self.model if (self.on or not self.gated) else None
        if m != self._last:
            self._last, self.version = m, self.version + 1
        return m

    def status(self):
        return {"source": "telemetry", "state": self.state, "reason": self.reason, "port": self.port,
                "version": self.version, "connected": self.state == "connected"}

    def allows(self):
        return [c[1:] for c in self.calls if c[0] == "allow"]

    def opened(self):
        return [c[2] for c in self.calls if c[0] == "allow" and c[1] is True]


class RoCase(Case):
    def make(self, readouts=None, running=True, mode="live", clock=None, log=None, data=None, program=True, **kw):
        """A service in this process. `program`: an empty file stands where the gate looks for the
        game's program file (`<the log's folder>/Bin64/<game_process>`, one stat; nothing here
        reads it: a stand-in reader, or a real one never started), so the gate can open."""
        s = settings(**kw)
        if program:
            exe = Path(log or self.inst.log).parent / "Bin64" / Path(s["game_process"]).name
            exe.parent.mkdir(parents=True, exist_ok=True)
            if not exe.exists():
                exe.write_bytes(b"")
        svc = Service(data or self.inst.data, log or self.inst.log, s, mode=mode, probe=Probe(running),
                      names=lib.NAMES, clock=clock or Clock(time.time()), readouts=readouts)
        self.services.append(svc)
        return svc

    def started(self, data, readouts=None, running=True, **kw):
        self.inst.write_log(data)
        svc = self.make(readouts, running=running, **kw)
        svc.start_reading()
        self.drain(svc)
        return svc

    def turn(self, svc, n=1):
        for _ in range(n):
            svc._next_probe = 0.0
            svc.tick()

    def log_lines(self, svc, pattern=r" INFO telemetry: "):
        text = svc.paths.log.read_text(encoding="utf-8") if svc.paths.log.exists() else ""
        return [x for x in text.splitlines() if re.search(pattern, x)]


# ---------------------------------------------------------------------------- 1. the message

class TheMessage(RoCase):
    def test_a_model_reaches_the_board_and_the_same_model_sends_nothing(self):
        st = Scripted()
        svc = self.started(RUN_A, st)
        self.assertIsNone(board(svc)["readouts"])
        st.model = rd.model("pilot", balance=1234567, speed=4321)
        svc.tick()
        b = board(svc)
        self.assertEqual(b["readouts"]["balance"], "1,234,567")
        self.assertEqual(b["readouts"]["ship"]["speed"]["text"], "4,321")
        sent = svc.publishes
        svc.tick()
        st.model = dict(st.model)                                 # an equal model, another object
        svc.tick()
        self.assertEqual(svc.publishes, sent, "the same model sends nothing")
        st.model = None
        svc.tick()
        self.assertIsNone(board(svc)["readouts"], "None takes it away")
        self.assertEqual(svc.publishes, sent + 1)

    def test_an_exception_in_the_turn_drops_the_model_and_the_turn_goes_on(self):
        st = Scripted()
        svc = self.started(RUN_A, st)
        st.model = rd.model("pilot", cls="ZQCLASS_Unique99", balance=BAL)
        svc.tick()
        self.assertIsNotNone(board(svc)["readouts"])
        errors = svc.errors
        with mock.patch.object(st, "sample", side_effect=RuntimeError("a stand-in that breaks")):
            svc.tick()
        self.assertIsNone(board(svc)["readouts"])
        self.assertEqual(svc.errors, errors + 1)
        self.assertEqual(len(self.log_lines(svc, r"error in the stream's readings")), 1)
        text = svc.paths.log.read_text(encoding="utf-8")
        for v in SECRETS + ("ZQCLASS",):
            self.assertNotIn(v, text, "the error's line and traceback hold no reading (the review T077, M44)")


# ---------------------------------------------------------------------------- 2. the state untouched

class TheStateUntouched(RoCase):
    def test_the_state_is_the_same_with_and_without_a_model(self):
        models = [None, rd.model("pilot", balance=BAL, speed=SPEED), rd.model("foot", balance=BAL),
                  rd.model("seat", cls="AEGS_Avenger_Titan"), rd.model("pilot", stale=True)]
        for name in ("run_a.log", "courier.log", "built_bounty.log"):
            data = lib.sample_bytes(name)
            out = []
            for with_model in (False, True):
                rnd = random.Random(29)
                tag = "%s-%d" % (name, with_model)
                log = self.inst.dir / ("log-" + tag)
                log.write_bytes(b"")
                clock = Clock(service.line_time(data.split(b"\n", 1)[0]) or 1.8e9)
                st = Scripted()
                svc = self.make(st, log=log, data=self.inst.dir / ("data-" + tag), clock=clock)
                svc.start_reading()
                pos = 0
                while pos < len(data):
                    n = rnd.choice((7, 64, 500, 3000))
                    with open(log, "ab") as f:
                        f.write(data[pos:pos + n])
                    pos += n
                    clock.t += rnd.choice((0.5, 3.0, 40.0))
                    st.model = rnd.choice(models) if with_model else None
                    self.turn(svc)
                self.turn(svc, 3)
                s = svc.reader.state
                d = s.to_dict()
                out.append((s.session["last_t"], s.session["events"], json.dumps(d["feed"]),
                            json.dumps(svc.reader.summary(complete=True), sort_keys=True), json.dumps(d, sort_keys=True)))
                svc.close()
            self.assertEqual(out[0], out[1], name)


# ---------------------------------------------------------------------------- 3. the save rule

class TheSaveRule(RoCase):
    def test_a_reading_never_saves_the_state_and_a_log_line_does(self):
        st = Scripted()
        self.inst.write_log(cut_at(RUN_A, SEAT_LEFT))
        svc = self.make(st)
        svc.mono = Mono(1000.0)                                    # before the first read: its save is on this clock
        svc.start_reading()
        self.drain(svc)
        save = svc.settings["state_save_seconds"]
        for _ in range(3):                                         # the first save is behind us
            svc.mono.t += save + 0.01
            svc.tick()
        writes = []
        real = service.write_json

        def counting(path, obj, indent=1):
            if Path(path).name == "state.json":
                writes.append(1)
            return real(path, obj, indent)
        sent = svc.publishes
        with mock.patch.object(service, "write_json", side_effect=counting):
            for i in range(200):
                st.model = rd.model("pilot", balance=BAL, speed=SPEED + i)
                svc.mono.t += save + 0.01                          # a save would be due on every turn
                svc.tick()
            self.assertEqual(svc.publishes - sent, 200, "every turn sent a new message")
            self.assertEqual(writes, [], "and none of them saved the state")
            self.inst.write_log(b"<2026-11-27T00:10:00.000Z> [CSessionManager::OnClientSpawned] Spawned!\r\n", "ab")
            svc.mono.t += save + 0.01
            svc.tick()
            self.assertEqual(len(writes), 1, "a log line that changes the state is saved")
        text = svc.paths.state.read_text(encoding="utf-8")
        for v in SECRETS + (str(SPEED)[:7],):
            self.assertNotIn(v, text)
        self.assertIn("{:,}".format(BAL), svc.hub.latest, "the page has it, the file does not")

    def test_with_no_model_a_message_that_differs_outside_the_state_saves_nothing(self):
        """The half of the rule that reaches every service, stream or none: a message that differs
        only in what state.json does not hold (here the base color, in the service block) is no
        reason to write it (the review T077: "the old rule whenever there is no model" survived)."""
        st = Scripted()                                            # it never gives a model
        self.inst.write_log(cut_at(RUN_A, SEAT_LEFT))              # whole lines: the control line is one of its own
        svc = self.make(st)
        svc.mono = Mono(1000.0)
        svc.start_reading()
        self.drain(svc)
        save = svc.settings["state_save_seconds"]
        for _ in range(3):
            svc.mono.t += save + 0.01
            svc.tick()
        writes = []
        real = service.write_json

        def counting(path, obj, indent=1):
            if Path(path).name == "state.json":
                writes.append(1)
            return real(path, obj, indent)
        sent = svc.publishes
        with mock.patch.object(service, "write_json", side_effect=counting):
            for i in range(6):
                svc.theme = service.Theme((i * 40 + 10, 0, 255), "dark")   # what a changed theme.base does
                svc._dirty = True
                svc.mono.t += save + 0.01
                svc.tick()
            self.assertIsNone(svc._ro_model)
            self.assertEqual(svc.publishes - sent, 6, "every turn sent a new message")
            self.assertEqual(writes, [], "and none of them saved the state")
            self.inst.write_log(b"<2026-11-27T00:10:00.000Z> [CSessionManager::OnClientSpawned] Spawned!\r\n", "ab")
            svc.mono.t += save + 0.01
            svc.tick()
            self.assertEqual(len(writes), 1, "a log line that changes the state is saved (the count can count)")


# ---------------------------------------------------------------------------- 4. the board's inputs

class TheBoardInputs(RoCase):
    MODELS = [None, rd.model("pilot"), rd.model("pilot", speed=999), rd.model("foot"),
              rd.model("seat", cls="AEGS_Avenger_Titan"), rd.model("pilot", stale=True), rd.model("pilot", cls=None)]

    def same(self, svc, where):
        now = svc.clock.now()
        if svc._board_due(now):
            return 0
        fresh = boardlib.build(svc.reader.state, svc.plans, svc.user_data, now, bool(svc.game_running),
                               readouts=svc._ro_model,
                               hints=dict(svc.board_hints))   # an input too: since P2 catalog_rev is set
        self.assertEqual(fresh, svc.board, "%s: the board changed with no input changed" % where)
        return 1

    def test_a_board_not_rebuilt_equals_one_built_now_with_models_in_the_mix(self):
        rnd = random.Random(20261129)
        compared = 0
        for name in ("run_a.log", "courier.log", "built_hauling.log", "built_onfoot.log"):
            data = lib.sample_bytes(name)
            log = self.inst.dir / ("log-" + name)
            log.write_bytes(b"")
            clock = Clock(service.line_time(data.split(b"\n", 1)[0]) or 1.8e9)
            st = Scripted()
            svc = self.make(st, log=log, data=self.inst.dir / ("data-" + name), clock=clock)
            svc.start_reading()
            pos, step = 0, 0
            while pos < len(data) or step < 3:
                n = rnd.choice((1, 64, 500, 2048, 9000))
                with open(log, "ab") as f:
                    f.write(data[pos:pos + n])
                pos += n
                step += 1
                clock.t += rnd.choice((0.0, 0.5, 3.0, 40.0))
                if rnd.random() < 0.6:
                    st.model = rnd.choice(self.MODELS)
                if step == 6:
                    svc._api_view(Req({"view": "refinery"}))
                self.turn(svc)
                compared += self.same(svc, "%s step %d" % (name, step))
                st.model = rnd.choice(self.MODELS)                 # a turn where only the model may move
                self.turn(svc)
                compared += self.same(svc, "%s step %d+model" % (name, step))
            svc.close()
        self.assertGreater(compared, 100)

    def test_rebuilt_when_the_model_changes_and_not_otherwise(self):
        st = Scripted()
        svc = self.started(RUN_A, st)
        builds = svc.board_builds
        for m in (rd.model("pilot"), rd.model("pilot"), rd.model("pilot", speed=1000), None, None):
            changed = m != svc._ro_model
            st.model = m
            svc.tick()
            self.assertEqual(svc.board_builds, builds + (1 if changed else 0), m)
            builds = svc.board_builds


# ---------------------------------------------------------------------------- 5. the pick

class ThePick(RoCase):
    def test_a_pick_made_under_the_model_is_kept_with_it_and_dropped_on_foot(self):
        """The log says the Golem's seat was left; the model says pilot of the Golem: the only case
        in which the model changes the context a pick is made in (T045 B7)."""
        st = Scripted()
        st.model = rd.model("pilot", cls="DRAK_Golem")
        svc = self.started(cut_at(RUN_A, SEAT_LEFT), st)
        svc.tick()
        self.assertEqual(board(svc)["view"]["rule"], "ship", "the model put the user back in the seat")
        samples = st.calls.count(("sample",))
        st.model = rd.model("foot")                             # what the reader would say now, if asked
        code, answer = svc._api_view(Req({"view": "cargo"}))
        self.assertEqual(code, 200, answer)
        self.assertEqual(st.calls.count(("sample",)), samples, "a pick takes the last turn's model; only the loop "
                                                              "samples (the review T077, M34)")
        st.model = rd.model("pilot", cls="DRAK_Golem")
        for _ in range(3):
            svc._board_next_ms = 0                              # rebuilt, with the same model
            svc.tick()
            v = board(svc)["view"]
            self.assertEqual((v["name"], v["picked"], v["pick_dropped"]), ("cargo", True, False))
        self.assertIsNotNone(svc.user_data.get("view"))
        st.model = rd.model("foot")
        svc.tick()
        v = board(svc)["view"]
        self.assertFalse(v["picked"])
        self.assertIsNone(svc.user_data.get("view"), "the pick is dropped when the model says foot")


# ---------------------------------------------------------------------------- 6. the gate

class TheGate(RoCase):
    def test_no_gate_before_the_announcement_then_its_port(self):
        st = Scripted(gated=True)
        svc = self.started(FIRST + b"\n", st)
        self.turn(svc, 3)
        self.assertEqual(st.opened(), [])
        self.assertTrue(st.allows())
        self.assertTrue(all(a == (False, None) for a in st.allows()), "shut, and no port handed over")
        self.inst.write_log(announcement(PORT_A), "ab")
        self.turn(svc)
        self.assertEqual(st.allows()[-1], (True, PORT_A))
        self.assertEqual(svc.status()["telemetry"]["condition"], "waiting")

    def test_no_reader_in_a_replay_or_with_the_setting_off(self):
        made = []
        with mock.patch.object(service.readoutslib, "Readouts", side_effect=lambda **kw: made.append(kw) or Scripted()):
            self.inst.write_log(announced(PORT_A))
            replay = self.make(mode="replay")
            off = self.make(data=self.inst.dir / "off", telemetry={"enabled": False})
            no_log = Service(self.inst.dir / "nolog", None, settings(), probe=Probe(True), names=lib.NAMES,
                             clock=Clock(time.time()))
            self.services.append(no_log)
            self.assertEqual(made, [])
            for svc, why in ((replay, "replay"), (off, "config"), (no_log, "no log")):
                self.assertIsNone(svc.readouts)
                svc.start_reading()
                self.turn(svc, 3)
                t = svc.status()["telemetry"]
                self.assertEqual((t["why_off"], t["condition"], t["reader"]), (why, "off", None), why)
            self.assertEqual(replay.status()["telemetry"]["enabled"], True)
            self.assertEqual(off.status()["telemetry"]["enabled"], False)
            self.make(data=self.inst.dir / "live")
            self.assertEqual(len(made), 1, "a live instance with the setting on makes one")

    def test_the_program_file_is_beside_the_followed_log(self):
        """Never from `settings["live"]` or `config.default_live()`: both name another folder here
        (in a worktree `default_live()` finds none, so the test gives it one)."""
        made = []
        other = self.inst.dir / "another-live"
        with mock.patch.object(service.readoutslib, "Readouts", side_effect=lambda **kw: made.append(kw) or Scripted()), \
                mock.patch.object(service.config, "default_live", return_value=other):
            svc = self.make(game_process="scdashstandin_x.exe", live=str(other))
        self.assertEqual(len(made), 1)
        self.assertEqual(svc._ro_exe, self.inst.log.parent / "Bin64" / "scdashstandin_x.exe")
        self.assertEqual(Path(made[0]["live_dir"]), self.inst.log.parent, "the folder the bridge is told")
        with mock.patch.object(service.readoutslib, "Readouts", side_effect=lambda **kw: made.append(kw) or Scripted()):
            svc = self.make(data=self.inst.dir / "odd", game_process=r"..\..\elsewhere\StarCitizen.exe")
        self.assertEqual(svc._ro_exe, self.inst.log.parent / "Bin64" / "StarCitizen.exe",
                         "only the setting's name is used: the file stays beside the log")

    def test_no_game_process_no_gate(self):
        st = Scripted(gated=True)
        svc = self.started(announced(PORT_A), st, running=False)
        self.turn(svc, 5)
        self.assertEqual(st.opened(), [])
        self.assertEqual(svc.status()["telemetry"]["condition"], "idle")
        self.assertEqual(svc.status()["telemetry"]["port"], PORT_A, "the log announced it all the same")

    def test_the_last_sessions_announcement_never_opens_the_gate_and_the_next_ones_does(self):
        st = Scripted(gated=True)
        st.model = rd.model("pilot")
        svc = self.started(announced(PORT_A), st, running=False)   # the last log read once, no game
        self.turn(svc, 2)
        svc.probe.on = True                                        # the game process appears ...
        self.turn(svc, 4)                                          # ... the log still holds the old session
        self.assertEqual(st.opened(), [])
        t = svc.status()["telemetry"]
        self.assertEqual((t["announced"], t["port"], t["condition"]), (False, None, "not announced"))
        self.inst.write_log(b"")                                   # the game empties the log
        self.turn(svc, 2)
        self.assertEqual(st.opened(), [])
        second = first_line("2026-11-27T01:00:00.000Z")
        self.inst.write_log(second + announcement(PORT_B, b"<2026-11-27T01:00:05.000Z>"))
        self.turn(svc)
        self.assertEqual(st.opened(), [PORT_B], "this session's port, and only it")
        self.turn(svc, 2)
        self.assertNotIn(PORT_A, st.opened())
        self.assertEqual(svc.status()["telemetry"]["condition"], "streaming")
        # A second session in the same file that announces nothing: shut again.
        third = first_line("2026-11-27T02:00:00.000Z")
        self.inst.write_log(third + b"<2026-11-27T02:00:04.000Z> [Notice] nothing of the stream\r\n")
        self.turn(svc)
        self.assertEqual(st.allows()[-1], (False, None))
        self.turn(svc, 2)
        self.assertEqual(st.opened().count(PORT_B), len(st.opened()))
        self.assertIsNone(svc._ro_model)

    def test_shut_and_no_model_on_the_turn_the_game_goes(self):
        st = Scripted(gated=True)
        st.model = rd.model("pilot")
        svc = self.started(announced(PORT_A, RUN_A[:20000]), st)
        self.turn(svc, 2)
        self.assertEqual(st.allows()[-1], (True, PORT_A))
        self.assertIsNotNone(board(svc)["readouts"])
        svc.probe.on = False
        n = len(st.calls)
        self.turn(svc)
        turn = st.calls[n:]
        self.assertIn(("allow", False, None), turn)
        self.assertEqual(turn[-1], ("sample",))
        self.assertIsNone(svc._ro_model)
        self.assertIsNone(board(svc)["readouts"])

    def test_one_nudge_when_the_log_reaches_the_game_world(self):
        st = Scripted(gated=True)
        self.inst.write_log(b"")
        svc = self.make(st)
        svc.start_reading()
        data = announced(PORT_A)
        for i in range(0, len(data), 1500):                       # menu, in_game, menu, ended
            self.inst.write_log(data[i:i + 1500], "ab")
            self.turn(svc)
        self.turn(svc, 2)
        self.assertEqual(st.calls.count(("nudge",)), 1)

    def test_a_nudge_again_when_a_later_session_reaches_the_game_world(self):
        """The mark is the last turn's, not the service's whole life (the review T077, M26)."""
        st = Scripted(gated=True)
        self.inst.write_log(b"")
        svc = self.make(st)
        svc.start_reading()
        for data in (announced(PORT_A), first_line("2026-11-27T01:00:00.000Z") + REST):
            self.inst.write_log(b"")                              # the game empties the log for its next run
            self.turn(svc)
            for i in range(0, len(data), 1500):
                self.inst.write_log(data[i:i + 1500], "ab")
                self.turn(svc)
            self.turn(svc, 2)
        self.assertEqual(st.calls.count(("nudge",)), 2, "once in each session")

    def test_the_gate_is_set_on_the_turns_of_a_catch_up(self):
        st = Scripted(gated=True)
        self.inst.write_log(announced(PORT_A, lib.sample_bytes("courier.log")))
        with mock.patch.object(config, "READ_BUDGET", 2048):
            svc = self.make(st)
            svc.mono = Mono(1000.0)
            svc.start_reading()
            turns = 0
            while svc.tick():
                turns += 1
                self.assertIsNone(svc.hub.latest, "nothing goes out while catching up")
        self.assertGreater(turns, 10)
        self.assertEqual(len(st.allows()), turns + 1, "one allow() a turn, the busy ones included")
        self.assertEqual(st.allows()[turns - 1], (True, PORT_A), "opened while still catching up")

    def test_no_program_file_no_gate(self):
        """With a bridge that passes its check in the data folder, the gate itself still asks that the
        game's program file exists (the review T077, D)."""
        h.PlayedStream(self.inst.dir, "another.exe")                # the stand-in bridge, and no game program
        svc = self.started(announced(PORT_A, RUN_A[:20000]), program=False)   # the service's own reader
        exe = svc._ro_exe
        self.assertEqual(exe, self.inst.log.parent / "Bin64" / config.DEFAULTS["game_process"])
        self.assertTrue(svc.readouts.bridge_built(), "the bridge itself is fine")
        self.turn(svc, 3)
        self.assertIs(svc.readouts.status()["allowed"], False, "never allowed")
        t = svc.status()["telemetry"]
        self.assertEqual((t["condition"], t["announced"], t["port"]), ("no program file", True, PORT_A))
        self.assertEqual(t["detail"], "the game's program is not in Bin64 beside its log")
        lines = self.log_lines(svc)
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("telemetry: no program file (port %d; the game's program is not in Bin64 beside its log)" % PORT_A, lines[0])
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_bytes(b"")                                  # the file there: the gate opens (one stat a turn)
        self.turn(svc)
        self.assertIs(svc.readouts.status()["allowed"], True)
        exe.unlink()
        self.turn(svc)
        self.assertIs(svc.readouts.status()["allowed"], False, "gone again: shut again")

    def test_an_announcement_from_before_the_game_says_so(self):
        """`not announced` covers two cases; `detail` tells the early announcement from none (F2)."""
        st = Scripted(gated=True)
        svc = self.started(announced(PORT_A), st, running=False)
        svc.probe.on = True
        self.turn(svc, 2)
        t = svc.status()["telemetry"]
        self.assertEqual((t["condition"], t["announced"], t["port"]), ("not announced", False, None))
        self.assertEqual(t["detail"], "the log's announcement is from before this run of the game")
        self.inst.write_log(b"")
        self.turn(svc, 2)
        self.inst.write_log(first_line("2026-11-27T01:00:00.000Z"))
        self.turn(svc, 2)
        t = svc.status()["telemetry"]
        self.assertEqual((t["condition"], t["detail"]), ("not announced", None), "this session has announced nothing")


# ---------------------------------------------------------------------------- 7. status and the log

class StatusAndLog(RoCase):
    def test_status_and_the_log_hold_no_reading_and_name_both_ports(self):
        clock = rd.Clock()
        reader = rd.StandIn()
        real = ro.Readouts(reader=reader, clock=clock)
        svc = self.started(announced(PORT_A, RUN_A[:20000]), real)
        reader.snap = rd.snap(rd.seated(cls="ZQCLASS_Unique99", entity="ZQENTITY_Unique77", speed=float(SPEED),
                                        fuel=0.4321, cm=(77, 66)))
        reader.snap["readings"]["balance_auec"] = BAL
        reader.age = 0.0
        for _ in range(4):
            clock.t += 1.0
            self.turn(svc)
        payload = board(svc)["readouts"]
        self.assertEqual(payload["balance"], "{:,}".format(BAL), "the model reached the page")
        self.assertEqual(payload["ship"]["speed"]["text"], "{:,}".format(SPEED))
        s = svc.status()
        t = s["telemetry"]
        self.assertEqual(t["port"], PORT_A, "the log's port")
        self.assertEqual(t["reader"]["port"], 2942, "the reader's own (the stand-in's, which connects nowhere)")
        self.assertEqual((t["announced"], t["condition"], t["enabled"], t["why_off"]), (True, "streaming", True, None))
        self.assertEqual(set(t), BLOCK_KEYS)
        self.assertIsNone(t["detail"])
        text = json.dumps(s) + svc.paths.log.read_text(encoding="utf-8")
        for v in SECRETS + ("ZQCLASS", "ZQENTITY"):
            self.assertNotIn(v, text)

    def test_every_condition_word_once(self):
        off = self.make(data=self.inst.dir / "off", telemetry={"enabled": False})
        self.assertEqual(off.status()["telemetry"]["condition"], "off")
        st = Scripted(gated=True)
        svc = self.started(announced(PORT_A), st, running=False)
        seen = [svc.status()["telemetry"]["condition"]]
        svc.probe.on = True
        self.turn(svc, 2)
        seen.append(svc.status()["telemetry"]["condition"])
        self.inst.write_log(first_line("2026-11-27T01:00:00.000Z") + announcement(PORT_B, b"<2026-11-27T01:00:05.000Z>"))
        st.state, st.reason = "no bridge", "not built"
        self.turn(svc)
        seen.append(svc.status()["telemetry"]["condition"])
        svc._ro_exe.unlink()
        self.turn(svc)
        seen.append(svc.status()["telemetry"]["condition"])
        svc._ro_exe.write_bytes(b"")
        st.state, st.reason = "waiting", "no answer on port %d (refused or timed out)" % PORT_B
        self.turn(svc)
        seen.append(svc.status()["telemetry"]["condition"])
        st.model = rd.model("pilot", stale=True)
        self.turn(svc)
        seen.append(svc.status()["telemetry"]["condition"])
        self.assertEqual(seen, ["idle", "not announced", "no bridge", "no program file", "waiting", "streaming"])
        self.assertEqual(svc.status()["telemetry"]["stale_turns"], 1)
        st.model = None
        self.turn(svc)
        self.assertEqual(svc.status()["telemetry"]["lost"], 1, "a model gone while the gate stayed open")
        lines = self.log_lines(svc)
        words = [re.search(r"telemetry: ([a-z ]+?)(?: \(|$)", x).group(1) for x in lines]
        # No "idle" line first: the condition starts as "idle", so a first turn without the game
        # logs nothing (it came after the first message, and raced test_replay: the review T077, A).
        self.assertEqual(words, ["not announced", "no bridge", "no program file", "waiting", "streaming", "waiting"])
        self.assertIn("the log's announcement is from before this run of the game", lines[0])
        self.assertIn("port %d" % PORT_B, lines[1])
        self.assertIn("not built", lines[1])
        self.assertIn("the game's program is not in Bin64 beside its log", lines[2])
        self.assertIn("no answer on port %d" % PORT_B, lines[3])

    def test_a_first_turn_without_the_game_logs_nothing(self):
        """The first message goes out in start_reading() (no game); the loop's first turn comes
        after it and must add no line (test_replay counts the lines at that message)."""
        st = Scripted(gated=True)
        svc = self.started(RUN_A, st, running=False)
        self.assertIsNotNone(svc.hub.latest, "the first message is out")
        self.turn(svc, 3)
        self.assertEqual(self.log_lines(svc), [])
        svc.probe.on = True
        self.turn(svc)
        self.assertEqual(len(self.log_lines(svc)), 1, "a change is logged")
        svc.probe.on = False
        self.turn(svc)
        self.assertEqual(len(self.log_lines(svc)), 2, "and the game going (back to idle) too")

    def test_the_turn_that_opens_the_gate_quotes_no_reason_the_reader_gave_while_shut(self):
        """The reader takes up an opened gate on its own thread: on that turn its state is still
        "idle" and its reason "game not running", which the line and `status` must not repeat
        (the review T077, F1)."""
        st = Scripted(gated=True, state="idle")
        st.reason = "game not running"
        svc = self.started(announced(PORT_A, RUN_A[:20000]), st)
        lines = self.log_lines(svc)
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("telemetry: waiting (port %d)" % PORT_A, lines[0])
        self.assertNotIn("game not running", lines[0])
        t = svc.status()["telemetry"]
        self.assertEqual(t["condition"], "waiting")
        self.assertEqual(condition_words(t), "waiting on port %d" % PORT_A)
        st.state, st.reason = "waiting", "no answer on port %d (refused or timed out)" % PORT_A
        self.assertEqual(condition_words(svc.status()["telemetry"]),
                         "waiting: no answer on port %d (refused or timed out)" % PORT_A, "a reason of its own is said")

    def test_thirty_flips_log_twenty_one_lines_and_a_new_run_of_the_game_logs_again(self):
        st = Scripted(gated=True)
        svc = self.started(announced(PORT_A, RUN_A[:20000]), st)
        before = len(self.log_lines(svc))                        # the first condition of this run
        self.assertEqual(before, 1)
        for i in range(29):                                       # 30 changes in all
            st.model = rd.model("pilot") if st.model is None else None
            self.turn(svc)
        lines = self.log_lines(svc)
        self.assertEqual(len(lines), 21)
        self.assertIn("no more changes are logged", lines[-1])
        svc.probe.on = False
        self.turn(svc)
        self.assertEqual(len(self.log_lines(svc)), 21, "not even the game going")
        svc.probe.on = True
        self.turn(svc)
        self.assertEqual(len(self.log_lines(svc)), 22, "the game appeared: counted afresh")

    def test_the_condition_is_never_the_socket_s_state(self):
        """Connected with no model is "waiting", not "streaming": in the menu a silent stream is
        dropped and tried again every 30 s, which would flip the word for ever (the review T077, M46)."""
        st = Scripted(gated=True, state="connected")
        svc = self.started(announced(PORT_A, RUN_A[:20000]), st)
        self.turn(svc, 2)
        self.assertTrue(st.status()["connected"])
        self.assertEqual(svc.status()["telemetry"]["condition"], "waiting")
        self.assertEqual([re.search(r"telemetry: ([a-z ]+?)(?: \(|$)", x).group(1) for x in self.log_lines(svc)],
                         ["waiting"])

    def test_the_two_counters_count_what_they_say(self):
        """`stale_turns`: turns whose model was stale, not turns with a model; `lost`: a model gone
        while the gate stayed open, not one gone with the game (the review T077, M10 and M10b)."""
        st = Scripted(gated=True)
        st.model = rd.model("pilot")
        svc = self.started(announced(PORT_A, RUN_A[:20000]), st)
        self.turn(svc, 3)
        t = svc.status()["telemetry"]
        self.assertEqual((t["condition"], t["stale_turns"], t["lost"]), ("streaming", 0, 0), "fresh readings")
        st.model = rd.model("pilot", stale=True)
        self.turn(svc, 2)
        self.assertEqual(svc.status()["telemetry"]["stale_turns"], 2)
        svc.probe.on = False                                     # the game goes: the gate shuts, the model with it
        self.turn(svc)
        self.assertIsNone(svc._ro_model)
        self.assertEqual(svc.status()["telemetry"]["lost"], 0, "gone with the game is not lost")
        self.assertNotIn(("start",), st.calls, "a service driven in this process never starts the reader")


class StatusLine(unittest.TestCase):
    """`scdash.py status` prints one line from the block (`_telemetry_words`)."""

    def test_one_line_for_each_condition(self):
        w = condition_words
        reader = {"state": "waiting", "reason": "no answer on port 50123 (refused or timed out)", "connected": False}
        self.assertEqual(w({"condition": "streaming", "port": 50123, "reader": {"stale": False}}), "streaming on port 50123")
        self.assertEqual(w({"condition": "streaming", "port": 50123, "reader": {"stale": True}, "stale_turns": 3}),
                         "streaming on port 50123 (no new readings); stale on 3 turn(s)")
        self.assertEqual(w({"condition": "waiting", "port": 50123, "reader": reader}),
                         "waiting: no answer on port 50123 (refused or timed out)")
        self.assertEqual(w({"condition": "waiting", "port": 50123,
                            "reader": {"state": "streaming", "reason": "", "connected": True}}),
                         "waiting on port 50123: connected")
        self.assertEqual(w({"condition": "waiting", "port": 50123,
                            "reader": {"state": "idle", "reason": "game not running", "connected": False}}),
                         "waiting on port 50123", "a reason the reader gave while the gate was shut is not said (F1)")
        self.assertEqual(w({"condition": "not announced", "port": None, "reader": reader}),
                         "not announced by the game this session")
        self.assertEqual(w({"condition": "not announced", "port": None, "reader": reader,
                            "detail": "the log's announcement is from before this run of the game"}),
                         "not announced by the game this session: the log's announcement is from before this run "
                         "of the game", "an early announcement is told from none (F2)")
        self.assertEqual(w({"condition": "no program file", "detail": "the game's program is not in Bin64 beside its log",
                            "reader": {"state": "idle", "reason": "game not running"}}),
                         "no program file: the game's program is not in Bin64 beside its log")
        self.assertEqual(w({"condition": "off", "why_off": "config", "reader": None,
                            "detail": "telemetry.enabled in config.json is not true or false; a wrong value means off"}),
                         "off: telemetry.enabled in config.json is not true or false; a wrong value means off")
        self.assertEqual(w({"condition": "idle", "reader": reader}), "idle: the game is not running")
        self.assertEqual(w({"condition": "no bridge", "reader": {"reason": "hash differs"}}),
                         "no bridge: CIG's bridge cannot run: hash differs")
        self.assertEqual(w({"condition": "off", "why_off": "config", "reader": None}),
                         "off in config.json (telemetry.enabled is false)")
        self.assertEqual(w({"condition": "off", "why_off": "replay", "reader": None}), "not in a replay")
        self.assertEqual(w({"condition": "off", "why_off": "no log", "reader": None}), "off: no log is followed")
        self.assertEqual(w({"condition": "streaming", "port": 50123, "reader": {}, "lost": 2}),
                         "streaming on port 50123; lost 2 time(s) while announced")

    def test_the_source_and_the_bridge_under_every_condition_and_no_count_of_gaps(self):
        """The bridge's `gap_total` is the stream's normal sampling (frames the game built and did not send),
        not frames lost, so `status` prints no count of it (the lead's correction to plan T1009 4.7)."""
        w = cli_words()
        self.assertEqual(w({"condition": "idle", "reader": None}),
                         "idle: the game is not running" + SOURCE_LINES + "none made")
        br = {"state": "streaming", "reason": "", "bridge": {"sdk_tag": "sc-5.0.0-1"}, "frames": 57253,
              "gap_total": 81868, "exits": 1}
        text = w({"condition": "streaming", "port": 50123, "reader": {"bridge": br, "gap_total": 81868}})
        self.assertEqual(text, "streaming on port 50123" + SOURCE_LINES + "streaming; sdk sc-5.0.0-1; frames 57253; exits 1")
        self.assertNotIn("gap", text)
        self.assertNotIn("81868", text)
        text = w({"condition": "no bridge", "reader": {"reason": "exits", "bridge": dict(br, state="no bridge", reason="exits", bridge=None)}})
        self.assertTrue(text.endswith(SOURCE_LINES + "no bridge (exits); sdk ?; frames 57253; exits 1"), text)


# ---------------------------------------------------------------------------- the switch fails closed

def write_config(folder, content):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    raw = content if isinstance(content, bytes) else json.dumps(content).encode("utf-8")
    (folder / config.CONFIG_NAME).write_bytes(raw)


class TheSwitch(RoCase):
    """The user's decision (2026-11-29, the review T077's C): a `telemetry` value that is present
    but cannot be used, or a config.json that cannot be read or is damaged at the start, means
    off, with the reason in `status` (text and --json) and one line in the service's log."""
    REFUSED = {
        "false as the block": (False, "is not an object"),
        "a word as the block": ("off", "is not an object"),
        "null as the block": (None, "is not an object"),
        "0 as the block": (0, "is not an object"),
        "a list as the block": ([False], "is not an object"),
        "enabled as text": ({"enabled": "false"}, "is not true or false"),
        "enabled 0": ({"enabled": 0}, "is not true or false"),
        "enabled 1": ({"enabled": 1}, "is not true or false"),
        "enabled null": ({"enabled": None}, "is not true or false"),
        "Enabled misspelled": ({"Enabled": False}, "has a key other than enabled"),
        "enable misspelled": ({"enable": False}, "has a key other than enabled"),
        "a port beside it": ({"enabled": True, "port": 2942}, "has a key other than enabled"),
    }
    DAMAGED = {
        "not JSON": b"[1, 2",
        "not an object": b"[1, 2]",
        "not UTF-8": b'{"telemetry": {"enabled": false}, "x": "\xff"}',
        "too large": b" " * (config.MAX_CONFIG_BYTES + 1) + b"{}",
    }

    def load(self, folder):
        return config.load_settings(folder)

    def test_each_refused_value_means_off_with_its_reason_and_no_other_note(self):
        # The only words there can be: fixed, so no value or key of the file reaches status or the log.
        fixed = {"telemetry in config.json %s; a wrong value means off" % w for w in
                 ("is not an object", "has a key other than enabled")} | {
            "telemetry.enabled in config.json is not true or false; a wrong value means off"}
        for i, (name, (value, words)) in enumerate(self.REFUSED.items()):
            d = self.inst.dir / ("refused-%d" % i)
            write_config(d, {"telemetry": value, "port": 50001})
            s, notes = self.load(d)
            self.assertIs(s["telemetry"]["enabled"], False, name)
            self.assertIn(words, s["telemetry"]["refused"], name)
            self.assertIn(s["telemetry"]["refused"], fixed, name)
            self.assertEqual(s["port"], 50001, "%s: the other settings are read" % name)
            self.assertEqual(notes, [], "%s: said once, by the service: %s" % (name, notes))

    def test_a_file_that_cannot_be_read_or_is_damaged_means_off(self):
        cases = dict(self.DAMAGED)
        cases["a folder in its place"] = None
        for i, (name, raw) in enumerate(cases.items()):
            d = self.inst.dir / ("damaged-%d" % i)
            d.mkdir(parents=True)
            if raw is None:
                (d / config.CONFIG_NAME).mkdir()
            else:
                (d / config.CONFIG_NAME).write_bytes(raw)
            s, notes = self.load(d)
            self.assertIs(s["telemetry"]["enabled"], False, name)
            self.assertIn("config.json could not be read at the start", s["telemetry"]["refused"], name)
            self.assertEqual(len(notes), 1, "%s: the file's own note, nothing more: %s" % (name, notes))
            self.assertEqual(s["port"], config.PORT, name)

    def test_what_stays_on_and_what_is_plainly_off(self):
        for name, content, on in (("no file", None, True), ("no telemetry", {"port": 50001}, True),
                                  ("an empty block", {"telemetry": {}}, True),
                                  ("enabled true", {"telemetry": {"enabled": True}}, True),
                                  ("a comment beside it", {"telemetry": {"_why": "x", "enabled": True}}, True),
                                  ("enabled false", {"telemetry": {"enabled": False}}, False)):
            d = self.inst.dir / ("plain-" + name.replace(" ", "-"))
            d.mkdir(parents=True)
            if content is not None:
                write_config(d, content)
            s, notes = self.load(d)
            self.assertEqual(s["telemetry"], {"enabled": on}, name)
            self.assertEqual(notes, [], name)

    def test_the_service_says_why_in_status_and_once_in_its_log(self):
        for name, content in (("refused", {"telemetry": {"enabled": "false"}}), ("damaged", b"{not json")):
            d = self.inst.dir / ("svc-" + name)
            write_config(d, content)
            s, _ = self.load(d)
            self.inst.write_log(announced(PORT_A, RUN_A[:20000]))
            with mock.patch.object(service.readoutslib, "Readouts", side_effect=AssertionError("made")):
                svc = Service(d, self.inst.log, dict(s, port=0, process_check_seconds=0.001), probe=Probe(True),
                              names=lib.NAMES, clock=Clock(time.time()))
                self.services.append(svc)
            self.assertIsNone(svc.readouts, name)
            svc._start_readouts()                              # what run() logs before the loop
            svc.start_reading()
            self.turn(svc, 3)
            t = svc.status()["telemetry"]
            self.assertEqual((t["enabled"], t["why_off"], t["condition"], t["reader"]), (False, "config", "off", None))
            self.assertEqual(t["detail"], s["telemetry"]["refused"], name)
            self.assertEqual(json.loads(json.dumps(svc.status()))["telemetry"]["detail"], t["detail"], "--json has it")
            self.assertEqual(condition_words(t), "off: " + t["detail"], name)
            lines = self.log_lines(svc, r"telemetry: ")
            self.assertEqual(len(lines), 1, (name, lines))
            self.assertIn("WARNING telemetry: not read (%s)" % t["detail"], lines[0])


# ---------------------------------------------------------------------------- 8. the stop

class TheStop(RoCase):
    def stop_time(self, svc):
        self.inst.write_log(RUN_A)
        t, out = run_in_thread(svc)
        self.assertTrue(h.wait_until(lambda: service.read_json(svc.paths.run), 10))
        self.assertTrue(h.wait_until(lambda: answers(service.read_json(svc.paths.run)["port"]), 10))
        t0 = time.monotonic()
        svc.request_stop()
        t.join(30)
        self.assertFalse(t.is_alive())
        self.assertEqual(out.get("code"), service.EXIT_OK)
        return time.monotonic() - t0

    def test_a_reader_that_will_not_end_costs_the_stop_at_most_its_wait_and_one_line(self):
        plain = self.make(data=self.inst.dir / "plain", running=False, telemetry={"enabled": False})
        base = self.stop_time(plain)
        st = Scripted()
        st.join_sleeps = True
        svc = self.make(st, running=False)
        free = []

        def watch(what):
            """Is the service's lock free while stop() or join() runs? Asked from a second thread,
            which lets go of it itself (an RLock belongs to the thread that took it)."""
            got = []

            def probe():
                ok = svc._lock.acquire(timeout=0.3)
                got.append(ok)
                if ok:
                    svc._lock.release()
            th = threading.Thread(target=probe)
            th.start()
            th.join(2)
            free.append((what, bool(got and got[0])))
        st.watch = watch
        took = self.stop_time(svc)
        # The brief's 2.5 s over a stop without a reader is the 2 s wait and 0.5 s for everything
        # else, which a loaded machine can take on its own (the review T077, F4). So: the wait was
        # the join's own (given READOUTS_JOIN_SECONDS, and it slept that long), and the rest of the
        # stop cost at most 1.5 s more than the stop without a reader.
        self.assertEqual(st.calls[[c[0] for c in st.calls].index("join")], ("join", service.READOUTS_JOIN_SECONDS))
        self.assertLess(st.join_took, service.READOUTS_JOIN_SECONDS + 0.5)
        self.assertLessEqual(took - st.join_took - base, 1.5,
                             "the stop took %.2f s (%.2f s of it the join), %.2f s without a reader"
                             % (took, st.join_took, base))
        self.assertEqual([c[0] for c in st.calls if c[0] in ("start", "stop", "join")], ["start", "stop", "join"])
        self.assertEqual(free, [("stop", True), ("join", True)], "neither ran under the service's lock")
        self.assertEqual(len(self.log_lines(svc, r"WARNING telemetry: the stream's reader had not ended")), 1)

    def test_stop_first_then_the_last_save_then_the_join(self):
        """The reader is asked to end right after the stop is asked for (it reads nothing more
        through the shutdown), and waited for only after the last save (the review T077, M20, M21)."""
        st = Scripted()
        svc = self.make(st, running=False)
        order = []
        st.watch = order.append
        real = svc._last_save_at_stop

        def last_save():
            order.append("save")
            return real()
        svc._last_save_at_stop = last_save
        self.stop_time(svc)
        self.assertEqual(order, ["stop", "save", "join"])

    def test_the_join_waits_for_a_reader_that_ends_soon(self):
        """A reader that ends half a second after the stop is waited for: no warning (the review
        T077, M39: a join of 0 s passed every test)."""
        st = Scripted()
        st.join_ends_after = 0.5
        svc = self.make(st, running=False)
        self.stop_time(svc)
        self.assertGreaterEqual(st.join_took, 0.45, "it waited")
        self.assertEqual(self.log_lines(svc, r"telemetry: the stream's reader had not ended"), [])


# ---------------------------------------------------------------------------- 9. the sweep

class Sweep(RoCase):
    def test_the_start_sweeps_data_telemetry(self):
        self.inst.write_log(RUN_A)
        folder = self.inst.data / "telemetry"
        folder.mkdir(parents=True)
        stale = folder / ".scdash-tmp-999999999-0badf00d-schema.json.tmp"
        stale.write_text("half", encoding="utf-8")
        kept = folder / "kept.json"                        # any other file there: an old capture, say
        kept.write_text("{}", encoding="utf-8")
        svc = self.make(running=False)
        t, out = run_in_thread(svc)
        try:
            self.assertTrue(h.wait_until(lambda: service.read_json(svc.paths.run), 10))
            self.assertFalse(stale.exists(), "a dead writer's temporary file is swept")
            self.assertTrue(kept.exists())
        finally:
            svc.request_stop()
            t.join(15)

    def test_the_start_sweeps_nothing_through_a_junction(self):
        """data/telemetry a junction: what it leads to is left alone (the review T077, M29)."""
        self.inst.write_log(RUN_A)
        elsewhere = self.inst.dir / "elsewhere"
        elsewhere.mkdir()
        stale = elsewhere / ".scdash-tmp-999999999-0badf00d-schema.json.tmp"
        stale.write_text("half", encoding="utf-8")
        self.inst.data.mkdir(parents=True, exist_ok=True)
        if not make_junction(self.inst.data / "telemetry", elsewhere):
            self.skipTest("no junction could be made here")
        svc = self.make(running=False)
        t, out = run_in_thread(svc)
        try:
            self.assertTrue(h.wait_until(lambda: service.read_json(svc.paths.run), 10))
            self.assertTrue(stale.exists(), "nothing is swept through a junction")
        finally:
            svc.request_stop()
            t.join(15)
        self.assertTrue(stale.exists())


# ---------------------------------------------------------------------------- 10, 11. the real reader in an instance

def payload(port):
    try:
        return h.state(port)
    except (service.NotListening, OSError, ValueError):
        return None


def ro_block(port):
    p = payload(port)
    return (p or {}).get("board", {}).get("readouts") if p else None


def status_of(port):
    try:
        return h.status(port)
    except (service.NotListening, OSError, ValueError):
        return None


class TheOrdinarySeat(unittest.TestCase):
    """What `PlayedStream` plays for a scene that asks for no warning lights none (T1061). A lit one is an
    alert box of 130 px above the view, so on Dec 19, 2026 a seat that sent hydrogen 0 with the engines on
    failed 18 layout tests whose scenes only wanted the band. Beside it `stream_lib.snapshot`'s frame."""

    SEATS = {"the defaults": {}, "all power": {"power": rd.POWER_ALL},
             "engines, no shields": {"power": ("powerplants", "engines", "weapons"), "limiter": True, "esp": False},
             "main power alone": {"power": ("powerplants",)}, "power off": {"power": (), "fuel": None},
             "a tank of quantum fuel": {"power": rd.POWER_ALL, "qt": 0.5},
             "every light": {"power": rd.POWER_ALL, "annun": rd.lights(), "lights": True, "lamp": True, "cm": (0, 0)},
             "a gunner's": {"power": rd.POWER_ALL, "role": "GUNNER"}}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.stream = h.PlayedStream(folder.name, "game.exe")

    def lit(self, frame=None):
        """(the model, the warnings' ids, the alerts' ids) after ten samples of what the stream plays now."""
        if frame is None:
            (frame,) = json.loads(self.stream.bridge.control.read_text(encoding="utf-8"))["frames"]
        snap = tr.Readings(self.stream.schema, fake.RESPONSE).build(self.stream.schema.sparse(frame))
        # as the service's own model is made (Readouts._sdk_inputs), or it has no lamps, no vitals and no radiation
        model = ro.clean(dict(snap, stale=False), sdk={"texts": True, "contract": None, "fields": None})
        warnings = ro.Warnings()
        for _ in range(10):
            lit = warnings.step(model)
        return model, [w["id"] for w in lit], [a["id"] for a in alertlib.stream_alerts(dict(model, warnings=lit), "ok")]

    def test_a_seat_that_names_no_warning_lights_none(self):
        for what, kw in self.SEATS.items():
            with self.subTest(what):
                self.stream.seat(speed=186.0, **kw)
                model, warnings, boxes = self.lit()
                self.assertIsNotNone(model["ship"], "seated")
                self.assertEqual((warnings, boxes), ([], []))
        self.stream.foot()
        model, *lit = self.lit()
        self.assertIsNone(model["ship"], "on foot")
        self.assertEqual(lit, [[], []])
        model, *lit = self.lit(json.loads(fake.snapshot(self.stream.schema)))
        self.assertIsNotNone(model["ship"], "stream_lib.snapshot")
        self.assertEqual(lit, [[], []])

    def test_the_check_sees_a_lit_one_and_a_named_fuel_is_sent_as_named(self):
        for kw, want in (({"fuel": 0.0}, "fuel_h2"), ({"fuel": 0.15}, "fuel_h2"), ({"qt": 0.15}, "fuel_qt"),
                         ({"annun": rd.lights(misl="MAJOR_FLASHING")}, "missile")):
            with self.subTest(kw):
                self.stream.seat(speed=186.0, power=rd.POWER_ALL, **kw)
                _, warnings, boxes = self.lit()
                self.assertEqual((warnings, boxes), ([want], ["w:" + want]))

    def test_hydrogen_as_the_game_sends_it(self):
        """0 with the engines off, which is no reading, and a value with them on [seen 2026-12-19]."""
        for power, want in ((rd.POWER_ALL, rd.FUEL_RUNNING), (("powerplants",), None), ((), None)):
            self.stream.seat(speed=186.0, power=power)
            self.assertEqual(self.lit()[0]["ship"]["fuel"], want, power)


class Instance(unittest.TestCase):
    """One background instance (`run --background`), spawned after its stand-in game so it starts
    with the game running, following a log that announces the played stream's port."""
    TIMINGS = {}                                         # what each run took, printed at the module's end

    def setUp(self):
        self.inst = h.Instance()
        self.addCleanup(self.inst.cleanup)
        self.game = h.FakeGame(self.inst.dir).start()
        self.addCleanup(self.game.stop)

    def stream(self, **kw):
        s = h.PlayedStream(self.inst.dir, self.game.name, **kw)
        self.addCleanup(s.cleanup)
        self.assertNotEqual(s.port, service.READOUTS_DEFAULT_PORT)
        return s

    def spawn(self, stream):
        self.inst.write_log(stream.announce(h.without_quit(h.log_bytes(0.6))))
        self.inst.spawn(process=self.game.name)

    def wait(self, fn, seconds):
        t0 = time.monotonic()
        ok = h.wait_until(fn, seconds, 0.1)
        return ok, time.monotonic() - t0

    def note(self, what, seconds):
        Instance.TIMINGS.setdefault(what, []).append(round(seconds, 2))


class EndToEnd(Instance):
    def test_the_played_stream_on_the_page_stale_gone_and_back(self):
        s = self.stream()
        s.seat(speed=float(SPEED), fuel=0.5, gear="RETRACTED", power=("powerplants", "engines"))
        self.spawn(s)
        port = self.inst.port
        ok, took = self.wait(lambda: (ro_block(port) or {}).get("ship"), 20)
        self.assertTrue(ok, "the ship part never reached the page; status: %s" % (status_of(port) or {}).get("telemetry"))
        self.note("first ship part", took)
        b = ro_block(port)
        self.assertEqual((b["stale"], b["balance"], b["ship"]["speed"]["text"]),
                         (False, "{:,}".format(BAL), "{:,}".format(SPEED)))
        st = status_of(port)
        self.assertEqual(st["telemetry"]["condition"], "streaming")
        self.assertEqual(st["telemetry"]["port"], s.port)
        self.assertEqual(len(s.starts), 1)
        self.assertIn("127.0.0.1:%d" % s.port, s.starts[0], "the bridge is given the announced port")
        # Silent: stale within 6 s, the block gone within 16 s.
        s.silent()
        ok, took = self.wait(lambda: (ro_block(port) or {}).get("stale") is True, 6)
        self.assertTrue(ok, "not stale within 6 s")
        self.note("silent to stale", took)
        ok, took2 = self.wait(lambda: ro_block(port) is None, 16 - took)
        self.assertTrue(ok, "not gone within 16 s")
        self.note("silent to gone", took + took2)
        s.resume()
        ok, took = self.wait(lambda: (ro_block(port) or {}).get("ship") and not ro_block(port)["stale"], 4)
        self.assertTrue(ok, "not back within 4 s")
        self.note("resume to back", took)
        # Closed: gone within 4 s, with no stale step on the way.
        s.close()
        seen = []
        t0 = time.monotonic()
        while time.monotonic() - t0 < 4:
            b = ro_block(port)
            seen.append(None if b is None else b["stale"])
            if b is None:
                break
            time.sleep(0.1)
        self.assertIsNone(seen[-1], "not gone within 4 s")
        self.assertNotIn(True, seen, "a closed stream goes with no stale step")
        self.note("close to gone", time.monotonic() - t0)
        s.reopen()
        ok, took = self.wait(lambda: (ro_block(port) or {}).get("ship"), 30)
        self.assertTrue(ok, "the stream did not come back")
        self.note("reopen to back", took)
        self.assertEqual(len(s.starts), 1, "the same bridge all along")
        folder = self.inst.data / "telemetry"
        self.assertEqual(sorted(os.listdir(folder)), ["build.json", service.FENCED_BRIDGE],
                         "the service writes nothing there: no layout cache, no comparison, no capture")
        text = json.dumps(status_of(port)) + (self.inst.data / "service.log").read_text(encoding="utf-8")
        for v in SECRETS:
            self.assertNotIn(v, text)
        self.assertGreaterEqual(s.connections, 2)
        r = h.cli("status", "--data", self.inst.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"Telemetry +streaming on port %d" % s.port)
        for v in SECRETS:
            self.assertNotIn(v, r.stdout)


class NoProgramFileOrOff(Instance):
    def test_no_program_file_no_bridge(self):
        s = self.stream(program=False)
        s.seat()
        self.spawn(s)
        port = self.inst.port
        ok, took = self.wait(lambda: ((status_of(port) or {}).get("telemetry") or {}).get("condition") == "no program file", 8)
        self.assertTrue(ok, (status_of(port) or {}).get("telemetry"))
        self.note("no program file seen", took)
        time.sleep(max(0.0, 8 - took))
        self.assertEqual(s.starts, [])
        t = status_of(port)["telemetry"]
        self.assertEqual((t["condition"], t["announced"], t["port"]), ("no program file", True, s.port))
        self.assertEqual(t["detail"], "the game's program is not in Bin64 beside its log", "the gate's own look (T077, D)")
        self.assertEqual((t["reader"]["starts"], t["reader"]["allowed"]), (0, False))
        r = h.cli("status", "--data", self.inst.data)
        self.assertRegex(r.stdout, r"Telemetry +no program file: the game's program is not in Bin64 beside its log")

    def test_a_damaged_config_json_at_the_start_no_bridge(self):
        """The user's decision (2026-11-29): a config.json the service cannot read at its start
        leaves the stream alone, whatever it says; `status` and one log line say why."""
        s = self.stream()
        s.seat()
        self.inst.data.mkdir(parents=True, exist_ok=True)
        (self.inst.data / "config.json").write_bytes(b'{"telemetry": {"enabled": true},')
        self.spawn(s)
        port = self.inst.port
        time.sleep(3)
        self.assertEqual(s.starts, [])
        t = status_of(port)["telemetry"]
        self.assertEqual((t["condition"], t["why_off"], t["enabled"], t["reader"]), ("off", "config", False, None))
        self.assertIn("config.json could not be read at the start (not JSON)", t["detail"])
        log = (self.inst.data / "service.log").read_text(encoding="utf-8")
        self.assertEqual(log.count("telemetry: not read"), 1, log)
        r = h.cli("status", "--data", self.inst.data)
        self.assertRegex(r.stdout, r"Telemetry +off: config.json could not be read at the start")

    def test_the_setting_off_no_bridge(self):
        s = self.stream()
        s.seat()
        self.inst.data.mkdir(parents=True, exist_ok=True)
        service.write_json(self.inst.data / "config.json", {"telemetry": {"enabled": False}})
        self.spawn(s)
        port = self.inst.port
        time.sleep(8)
        self.assertEqual(s.starts, [])
        t = status_of(port)["telemetry"]
        self.assertEqual((t["condition"], t["why_off"], t["enabled"], t["reader"]), ("off", "config", False, None))
        self.assertEqual(sorted(os.listdir(self.inst.data / "telemetry")), ["build.json", service.FENCED_BRIDGE],
                         "only what the test put there")
        r = h.cli("status", "--data", self.inst.data)
        self.assertRegex(r.stdout, r"Telemetry +off in config.json")



# ---------------------------------------------------------------------------- 5.0: the game's side (plan T981 A4)

BLOCK_KEYS = {"enabled", "why_off", "announced", "port", "condition", "detail", "stale_turns", "lost", "reader", "source"}
SIDE_KEYS = {"enabled", "port", "external", "triggers", "debug", "profile", "built"}


def side(built=True, enabled=None, port=None, external=None, triggers=None):
    """What `Readouts.game_side()` gives: the game's six switches and whether the bridge may run."""
    return {"enabled": enabled, "port": port, "external": external, "triggers": triggers, "debug": None,
            "profile": "read", "built": built}


class Sided(Scripted):
    """`Scripted` with the game's side (`game_side()`), counting its reads."""

    def __init__(self, sd=None, **kw):
        super().__init__(**kw)
        self.side = sd
        self.side_reads = 0

    def game_side(self):
        self.side_reads += 1
        return dict(self.side) if self.side is not None else None


def no_side_environment():
    """The process environment without the game's own telemetry variables, so a real read of the
    game's side in a test folder finds nothing whatever this PC sets."""
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("SERVER_GAME_TELEMETRY", "GRPC_CLIENT_SERVER"))}
    return mock.patch.dict(os.environ, env, clear=True)


class GameSideGate(RoCase):
    def sided(self, sd, running=True, program=True, data=RUN_A[:20000], readouts=None):
        """A service of its own (its own log folder, data folder and service.log), its first turn taken."""
        st = readouts or Sided(sd, gated=True)
        self._n = getattr(self, "_n", 0) + 1
        folder = self.inst.dir / ("sided%d" % self._n)
        folder.mkdir()
        self.log_path = folder / "Game.log"
        self.log_path.write_bytes(data)
        svc = self.make(st, running=running, program=program, log=self.log_path, data=folder / "data")
        svc.mono = Mono(1000.0)
        svc.start_reading()
        self.drain(svc)
        self.turn(svc)
        return svc, st

    def test_the_game_s_side_opens_the_gate_without_a_log_line(self):
        svc, st = self.sided(side())
        self.assertEqual(st.opened()[-1:], [2942], "no port of its own: 2942")
        t = svc.status()["telemetry"]
        self.assertEqual((t["condition"], t["port"], t["announced"], t["source"]), ("waiting", 2942, False, "sdk"))
        self.assertEqual(set(t), BLOCK_KEYS | {"game_side"})
        self.assertEqual(set(t["game_side"]), SIDE_KEYS)
        self.assertIn("telemetry: waiting (port 2942)", self.log_lines(svc)[-1])
        sd = side(port=3001)
        sd.update(extra="canary-walnut-harbor", profile="canary-walnut-harbor", debug="canary-walnut-harbor")
        svc2, st2 = self.sided(sd)
        self.assertEqual(st2.opened()[-1:], [3001], "the game's side's own port")
        t = svc2.status()["telemetry"]
        self.assertEqual(set(t["game_side"]), SIDE_KEYS, "only the seven words are kept")
        self.assertEqual((t["game_side"]["profile"], t["game_side"]["debug"]), (None, None), "each value checked again")
        self.assertNotIn("canary", json.dumps(svc2.status()) + svc2.paths.log.read_text(encoding="utf-8"))
        # The log's announcement still comes first.
        svc3, st3 = self.sided(side(port=3001), data=announced(PORT_A, RUN_A[:20000]))
        self.assertEqual(set(st3.opened()), {PORT_A})

    def test_each_input_shut_alone_keeps_it_shut(self):
        svc, st = self.sided(side(), running=False)
        self.assertEqual((st.opened(), st.side_reads, svc.status()["telemetry"]["condition"]), ([], 0, "idle"))
        svc, st = self.sided(side(), program=False)
        t = svc.status()["telemetry"]
        self.assertEqual((st.opened(), t["condition"], t["detail"]),
                         ([], "no program file", "the game's program is not in Bin64 beside its log"))
        svc, st = self.sided(side(enabled=False))
        t = svc.status()["telemetry"]
        self.assertEqual((st.opened(), t["condition"]), ([], "off in game"))
        self.assertEqual(condition_words(t), "Telemetry off in the game's options")
        self.assertIn("telemetry: off in game (the game's side says Game Telemetry is off)", self.log_lines(svc)[-1])
        svc, st = self.sided(side(built=False))
        t = svc.status()["telemetry"]
        self.assertEqual((st.opened(), t["condition"], t["detail"]), ([], "not announced", "CIG's bridge is not built"))
        svc, st = self.sided(None)                               # a reader made without the game's folder
        t = svc.status()["telemetry"]
        self.assertEqual((st.opened(), t["condition"]), ([], "not announced"))
        self.assertEqual(set(t), BLOCK_KEYS, "no game's side read")

    def test_without_a_built_bridge_only_the_log_opens_the_gate(self):
        """The real `Readouts`, its reader with no bridge program: made without the game's folder it reads no
        game's side; with this test's folder (no profile, no user.cfg) it reads one that names nothing and
        says the bridge is not built. Either way the log's line alone opens the gate."""
        lines = {}
        for name, live in (("no folder", None), ("a folder", self.inst.dir)):
            with no_side_environment():
                real = ro.Readouts(live_dir=live, reader=rd.StandIn(), clock=rd.Clock())
                svc, _ = self.sided(None, readouts=real, data=FIRST + b"\n")
                svc.mono.t += 30
                self.turn(svc, 3)
                self.assertEqual(svc.status()["telemetry"]["condition"], "not announced", name)
                self.assertFalse(real.allowed(), name)
                lines[name] = [x.split(" INFO ", 1)[1] for x in self.log_lines(svc)]
                with open(self.log_path, "ab") as f:
                    f.write(announcement(PORT_A))
                self.turn(svc)
                self.assertTrue(real.allowed(), name + ": the log's line opens it as today")
                lines[name] += [x.split(" INFO ", 1)[1] for x in self.log_lines(svc)][len(lines[name]):]
            svc.request_stop()
        self.assertEqual(lines["no folder"][0], "telemetry: not announced")
        self.assertEqual(lines["a folder"][0], "telemetry: not announced (CIG's bridge is not built)")
        self.assertEqual(lines["a folder"][1:], lines["no folder"][1:])

    def test_read_at_most_every_5_s_only_while_the_game_runs_and_the_gate_is_shut(self):
        svc, st = self.sided(side(built=False))
        self.turn(svc, 3)
        self.assertEqual(st.side_reads, 1)
        svc.mono.t += 4.9
        self.turn(svc)
        self.assertEqual(st.side_reads, 1)
        svc.mono.t += 0.2
        st.side = side()
        self.turn(svc)
        self.assertEqual((st.side_reads, st.opened()[-1:]), (2, [2942]), "read again, and the gate opened")
        for _ in range(4):
            svc.mono.t += 10
            self.turn(svc)
        self.assertEqual(st.side_reads, 2, "not read while the gate is open")
        svc.probe.on = False
        for _ in range(3):
            svc.mono.t += 10
            self.turn(svc)
        self.assertEqual(st.side_reads, 2, "not read without the game")
        self.assertIsNone(svc._ro_side, "what was read goes with the game")
        self.assertNotIn("game_side", svc.status()["telemetry"])

    def test_the_reader_s_refused_and_off_in_game(self):
        svc, st = self.sided(side())
        st.state, st.reason = "refused", "the game refused the passphrase from profile"
        self.turn(svc)
        t = svc.status()["telemetry"]
        self.assertEqual(t["condition"], "refused")
        self.assertEqual(condition_words(t), "Telemetry refused on port 2942: the game refused the passphrase from profile")
        self.assertIn("telemetry: refused (port 2942; the game refused the passphrase from profile)",
                      self.log_lines(svc)[-1])
        st.state, st.reason = "off in game", "the game's server answers and its telemetry service is off"
        self.turn(svc)
        t = svc.status()["telemetry"]
        self.assertEqual(t["condition"], "off in game")
        self.assertEqual(condition_words(t), "Telemetry off in the game's options")
        self.assertIn("telemetry: off in game (port 2942; the game's server answers and its telemetry service is off)",
                      self.log_lines(svc)[-1])
        st.model = rd.model("pilot")
        self.turn(svc)
        self.assertEqual(svc.status()["telemetry"]["condition"], "streaming", "a model wins")

    def test_each_caution_once_per_run_of_the_game(self):
        pattern = r" WARNING telemetry: caution: "
        svc, st = self.sided(side(built=False, triggers=True, external=True))
        for _ in range(3):
            svc.mono.t += 10
            self.turn(svc)
        got = self.log_lines(svc, pattern)
        self.assertEqual([x.split("caution: ", 1)[1] for x in got],
                         ["the game's Trigger Actions option is on", "the game's local services accept other computers"])
        words = condition_words(svc.status()["telemetry"])
        self.assertEqual(words.splitlines()[1:], ["  Caution   the game's Trigger Actions option is on",
                                                  "  Caution   the game's local services accept other computers"])
        st.side = side(triggers=True, external=True)    # the gate opens: still once
        svc.mono.t += 10
        self.turn(svc, 3)
        self.assertEqual(len(self.log_lines(svc, pattern)), 2)
        svc.probe.on = False
        self.turn(svc)
        svc.probe.on = True
        self.turn(svc)
        self.assertEqual(len(self.log_lines(svc, pattern)), 4, "the next run of the game says them again")
        svc, st = self.sided(side(triggers=False, external=None))
        self.turn(svc, 2)
        self.assertEqual(self.log_lines(svc, pattern), [])
        self.assertEqual(len(condition_words(svc.status()["telemetry"]).splitlines()), 1)


class CanaryRun(Instance):
    """A whole run of a background instance with a passphrase, the invented `canary-walnut-harbor`, in an
    invented profile beside the instance's log, the port in an invented user.cfg, and no announcement in
    the log: the gate opens by the game's side, the bridge is told the folder (`--live`) and never the
    passphrase, and the passphrase is in no argument, no file the run wrote, no `/api/status` or
    `/api/state` body, no `service.log` line and no `scdash.py status` output (plan T981 R3, R-P7)."""

    def test_the_passphrase_is_in_nothing_the_run_hands_on_or_writes(self):
        s = self.stream()
        s.seat(speed=float(SPEED), fuel=0.5, gear="RETRACTED", power=("powerplants", "engines"))
        profile = self.inst.dir / "user" / "client" / "0" / "Profiles" / "default" / "attributes.xml"
        profile.parent.mkdir(parents=True)
        profile.write_text('<Attributes Version="35">\n <Attr name="GameTelemetryEnabled" value="1"/>\n'
                           ' <Attr name="GameTelemetryPassphrase" value="%s"/>\n</Attributes>\n' % fake.CANARY,
                           encoding="utf-8")
        cfg = self.inst.dir / "user.cfg"
        cfg.write_text("grpc.client.server.port = %d\n" % s.port, encoding="utf-8")
        ours = {profile.resolve(), cfg.resolve()}
        self.inst.write_log(h.without_quit(h.log_bytes(0.6)))   # no announcement
        self.inst.spawn(process=self.game.name)
        port = self.inst.port
        ok, took = self.wait(lambda: (ro_block(port) or {}).get("ship"), 30)
        self.assertTrue(ok, "the ship part never reached the page; status: %s" % (status_of(port) or {}).get("telemetry"))
        self.note("canary: first ship part", took)
        t = status_of(port)["telemetry"]
        self.assertEqual((t["condition"], t["port"], t["announced"]), ("streaming", s.port, False))
        self.assertEqual(t["reader"]["auth"], "profile")
        self.assertEqual(t["game_side"]["enabled"], True)
        self.assertEqual(len(s.starts), 1)
        self.assertEqual(s.starts[0][s.starts[0].index("--live") + 1], str(self.inst.dir), "the folder, for the bridge to read")
        self.assertNotIn(fake.CANARY, json.dumps(s.starts), "no argument carries it")
        canary = fake.CANARY.encode("ascii")
        bodies = [service.http_call(port, "GET", path)[1] for path in ("/api/status", "/api/state")]
        r = h.cli("status", "--data", self.inst.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"Telemetry +streaming on port %d" % s.port)
        h.end_instance(self.inst.data, self.inst.procs)
        for body in bodies:
            self.assertNotIn(canary, body if isinstance(body, bytes) else str(body).encode("utf-8"))
        self.assertNotIn(fake.CANARY, r.stdout + r.stderr)
        log = (self.inst.data / "service.log").read_text(encoding="utf-8")
        self.assertIn("telemetry: streaming", log)
        self.assertNotIn(fake.CANARY, log)
        scanned = 0
        for path in self.inst.dir.rglob("*"):
            if path.is_file() and path.resolve() not in ours:
                scanned += 1
                self.assertNotIn(canary, path.read_bytes(), path)
        self.assertGreater(scanned, 3)


def tearDownModule():
    if Instance.TIMINGS:
        sys.stderr.write("\n[test_readouts_service timings, s: %s]\n" % json.dumps(Instance.TIMINGS))
    h.assert_only_the_run_left()


if __name__ == "__main__":
    unittest.main()
