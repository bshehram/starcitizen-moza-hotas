"""`telemetry_sdk.SdkReader` and `Comparer` (plan T1009 4.3 and 4.4, stage S3).

Every run is of `fake_bridge.py` (a scripted stand-in), handed in through `popen=` with a program
file of the test's own, its build.json and manifest: nothing here starts `scsdk/bin/scbridge.exe`
but `EndToEnd`, which skips without both programs or without the bridge's `layout` command. The
LIVE folder, its passphrase, the port and every value are invented; no socket is opened. Waits are
polls of at most 0.05 s; the fake clock drives staleness and the exit rule.
"""
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

import scdash_testlib as lib
import test_telemetry_layout as tl

from scdash import telemetry_sdk as sdk

FAKE = str(Path(__file__).resolve().parent / "fake_bridge.py")
PORT = 47911                      # invented; never the game's
PASSPHRASE = "Invented-Canary-Passphrase-7Q2"
COMMIT = "c0ffee00c0ffee00c0ffee00c0ffee00c0ffee00"
CANARIES = ("CanaryPlayerName", "CanaryShardId", "CanaryShardName", "CanaryContractId",
            "CanaryFieldName", "CanaryFieldText")


def wait_for(cond, limit=15.0):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Launcher:
    """popen= for the tests: the fake bridge in the program's place, every start counted, and a
    check that no earlier process of ours is alive at a new start."""

    def __init__(self, script):
        self.script = str(script)
        self.calls, self.procs, self.overlaps = [], [], 0
        self.lock = threading.Lock()

    def __call__(self, argv, **kw):
        with self.lock:
            self.overlaps += sum(1 for p in self.procs if p.poll() is None and p.args[3] == "run")
            self.calls.append((list(argv), dict(kw)))
            p = subprocess.Popen([sys.executable, FAKE, self.script] + list(argv[1:]), **kw)
            self.procs.append(p)
            return p

    def runs(self):
        return [c for c in self.calls if c[0][1] == "run"]

    def records(self):
        try:
            with open(self.script + ".record", encoding="utf-8") as fh:
                return [json.loads(x) for x in fh if x.strip()]
        except OSError:
            return []


def frame(seq, tree=None, gap=0, fields=None):
    lay = tl.layout()
    body = tl.printed(lay, lay.frame, dict(tree or {}, header={"sequence": seq, "game_time_unix_ms": 1797612345678}))
    line = {"t": "frame", "gap": gap, "frame": tl.wire_json(body)}
    if fields is not None:
        line["fields"] = fields
    return {"line": line}


SHIP = {"vehicle": {"state": {"name": "Invented Ship", "health": 0.97,
                              "flight": {"state": {"gear": 2}, "instruments": {"speed": 212.5}}}},
        "actor": {"state": {"locomotion": 2, "uec_balance": 1250000}}}
HELLO = {"line": {"t": "hello", "bridge": "0.1.0", "sdk_tag": "sc-5.0.4", "sdk_commit": "6142464dc436",
                  "schema": "sc.game.telemetry.v1", "fields": 138}}
CONNECTING = {"line": {"t": "status", "state": "connecting", "auth": "profile", "attempt": 0}}
CONNECTED = {"line": {"t": "status", "state": "connected", "auth": "profile", "actions": 193}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="scdash-sdk-")
        self.dir = Path(self.tmp.name)
        self.live = self.dir / "LIVE"
        self.live.mkdir()
        (self.live / "user.cfg").write_text("server.game.telemetry.passphrase = %s\n" % PASSPHRASE, encoding="utf-8")
        self.program = self.dir / "bin" / "scbridge.exe"
        self.program.parent.mkdir()
        self.program.write_bytes(b"invented program bytes")
        self.build = self.program.parent / "build.json"
        self.manifest = self.dir / "sdk_manifest.json"
        self.write_build()
        self.manifest.write_text(json.dumps({"sdk": {"commit": COMMIT}}), encoding="utf-8")
        self.running = True
        self.readers = []

    def tearDown(self):
        for r in self.readers:
            r.stop()
        for r in self.readers:
            r.join(8)
        self.tmp.cleanup()

    def write_build(self, sha=None, commit=COMMIT):
        sha = sha or hashlib.sha256(self.program.read_bytes()).hexdigest()
        self.build.write_text(json.dumps({"sdk_commit": commit, "sha256": sha, "rustc": "x", "built_unix_ms": 1}),
                              encoding="utf-8")

    def script(self, steps, layout=None, **extra):
        f = self.dir / ("script-%d.json" % len(list(self.dir.glob("script-*.json"))))
        f.write_text(json.dumps(dict(extra, layout=tl.layout_line() if layout is None else layout, run=steps)),
                     encoding="utf-8")
        return Launcher(f)

    def reader(self, launcher, **kw):
        kw.setdefault("game_running", lambda: self.running)
        kw.setdefault("waiter", lambda ev, s: ev.wait(min(s, 0.05)))
        r = sdk.SdkReader(self.live, program=self.program, build=self.build, manifest=self.manifest,
                          popen=launcher, **kw)
        self.readers.append(r)
        return r

    def state(self, r):
        st = r.status()
        return st["state"], st["reason"]


class CleanRun(Base):
    def test_idle_waiting_streaming_and_a_clean_stop(self):
        steps = [HELLO, CONNECTING, CONNECTED, frame(1001, SHIP), frame(1003, SHIP, gap=1),
                 {"line": {"t": "contract", "revision": 3, "details": {"title": "Invented Contract",
                                                                        "contract_id": "x1", "objectives_total": 4}}},
                 {"wait_stdin": True}]
        la = self.script(steps)
        r = self.reader(la)
        r.start()
        self.assertTrue(wait_for(lambda: self.state(r) == ("idle", sdk.REASON_NO_PORT)))
        self.assertEqual(la.runs(), [])
        r.set_port(PORT)
        self.assertTrue(wait_for(lambda: r.status()["frames"] == 2))
        self.assertEqual(self.state(r), ("streaming", ""))
        self.assertTrue(r.connected)
        snap, age = r.latest()
        self.assertEqual(set(snap), {"source", "stale", "readings", "withheld", "other", "schema"})
        self.assertEqual(snap["readings"]["gear"], "DEPLOYED")
        self.assertEqual(snap["readings"]["locomotion"], "SEATED")
        self.assertEqual(snap["schema"], "0123456789abcdef")
        self.assertEqual(snap["other"]["header"]["sequence"], 1003)
        self.assertIs(r.latest()[0], snap, "one build per frame")
        self.assertEqual(r.at(1001)["other"]["header"]["sequence"], 1001)
        self.assertIsNone(r.at(1002))
        self.assertTrue(wait_for(lambda: r.contract() is not None))
        self.assertEqual(r.contract(), {"revision": 3, "details": {"title": "Invented Contract", "objectives_total": 4}})
        st = r.status()
        self.assertEqual((st["gap_total"], st["starts"], st["auth"], st["actions"]), (1, 1, "profile", 193))
        self.assertEqual(st["bridge"], {"bridge": "0.1.0", "sdk_tag": "sc-5.0.4", "sdk_commit": "6142464dc436"})
        argv, kw = la.runs()[0]
        self.assertEqual(argv, [str(self.program), "run", "--live", str(self.live), "--addr", "127.0.0.1:%d" % PORT,
                                "--fields", "text"])
        self.assertEqual((kw["stdin"], kw["stdout"], kw["stderr"]), (subprocess.PIPE,) * 3)
        self.assertNotIn("shell", kw)
        if sys.platform == "win32":
            self.assertEqual(kw["creationflags"], subprocess.CREATE_NO_WINDOW)
        self.assertEqual([c[0][1] for c in la.calls], ["layout", "run"])
        r.stop()
        self.assertTrue(r.join(8))
        self.assertTrue(all(p.poll() is not None for p in la.procs))
        self.assertIn({"event": "stdin closed"}, la.records())
        self.assertEqual(self.state(r), ("stopped", ""))
        r.start()                                  # stopped and started again: it works
        self.assertTrue(wait_for(lambda: r.status()["starts"] == 2 and r.connected))
        self.assertEqual(la.overlaps, 0)

    def test_fields_none_and_capture_arguments(self):
        la = self.script([CONNECTED, {"wait_stdin": True}])
        r = self.reader(la, fields=False, default_port=PORT, capture_file=self.dir / "c.sctlm", capture_max=1000)
        r.start()
        self.assertTrue(wait_for(lambda: la.runs()))
        self.assertEqual(la.runs()[0][0][-6:], ["--fields", "none", "--capture", str(self.dir / "c.sctlm"),
                                                "--capture-max-bytes", "1000"])
        self.assertIsNone(r.fields())


class Lines(Base):
    """Plan 4.3's state table, D1, events and fields, fed line by line to a reader with a layout."""

    def setUp(self):
        super().setUp()
        self.r = self.reader(self.script([]))
        self.assertIsNone(self.r._ready())

    def feed(self, obj):
        self.r._line(json.dumps(obj).encode("utf-8") + b"\n")

    def test_each_row_of_the_state_table(self):
        rows = [({"state": "connecting", "auth": "profile", "attempt": 0}, ("waiting", "connecting")),
                ({"state": "connected", "auth": "profile", "actions": 5}, ("streaming", "")),
                ({"state": "disconnected", "why": "ended"}, ("waiting", "ended")),
                ({"state": "disconnected", "why": "connect"}, ("waiting", "connect")),
                ({"state": "disconnected", "why": "malformed"}, ("waiting", "malformed")),
                ({"state": "disconnected", "why": "rpc", "code": 13}, ("waiting", "rpc")),
                ({"state": "disconnected", "why": "unavailable", "code": 14}, ("waiting", sdk.REASON_NOT_READY)),
                ({"state": "disconnected", "why": "throttled", "code": 8}, ("refused", sdk.REASON_SLOW_DOWN)),
                ({"state": "disconnected", "why": "unimplemented", "code": 12}, ("off in game", sdk.REASON_NOT_SERVED)),
                ({"state": "unauthenticated", "auth": "user.cfg"}, ("refused", sdk.REASON_REFUSED % "user.cfg")),
                ({"state": "no-passphrase", "profile": "read"}, ("refused", sdk.REASON_NONE_FOUND))]
        for line, want in rows:
            self.feed(dict(line, t="status"))
            self.assertEqual(self.state(self.r), want, line)
            self.assertEqual(self.r.connected, want[0] == "streaming")
        self.feed({"t": "status", "state": "disconnected", "why": "a text the game chose"})
        self.assertEqual(self.state(self.r), ("waiting", "rpc"))
        self.feed({"t": "status", "state": "flying"})
        self.assertEqual(self.r.status()["bad_lines"], 1)

    def test_idle_and_no_bridge_reasons(self):
        self.running = False
        self.assertEqual(self.r._gate()[:2], (False, sdk.REASON_NOT_RUNNING))
        self.running = True
        self.assertEqual(self.r._gate()[:2], (False, sdk.REASON_NO_PORT))
        self.r.set_port(PORT)
        self.assertEqual(self.r._gate(), (True, "", PORT))

    def test_contract_none_at_revision_zero_and_after_a_disconnect(self):
        self.assertIsNone(self.r.contract())
        self.feed({"t": "contract", "revision": 0, "details": None})
        self.assertIsNone(self.r.contract())
        self.feed({"t": "contract", "revision": 3, "details": {"title": "T", "contract_id": "id", "objectives_completed": 0}})
        self.assertEqual(self.r.contract(), {"revision": 3, "details": {"title": "T"}})
        self.feed({"t": "status", "state": "disconnected", "why": "ended"})
        self.assertIsNone(self.r.contract())
        self.feed({"t": "contract", "revision": 4, "details": {"title": "T"}})
        self.feed({"t": "contract", "revision": 0, "details": None})
        self.assertIsNone(self.r.contract())

    def test_events_by_their_short_names(self):
        self.feed(frame(5, {"events": {"events": [{"type": 3}, {"type": 2}]}})["line"])
        self.feed(frame(6, SHIP)["line"])
        ev = self.r.take_events()
        self.assertEqual([e["name"] for e in ev], ["ACTOR_ENTER_SEAT", "ACTOR_DEAD"])
        self.assertEqual(ev[0]["kind"], "telemetry.ACTOR_ENTER_SEAT")
        self.assertEqual(self.r.take_events(), [])

    def test_fields_without_the_players_name_and_only_when_fresh(self):
        clock = Clock()
        self.r.clock = clock
        self.feed(frame(9, SHIP, fields={"speed": {"v": 212.5, "text": "765 km/h"},
                                         "player_name": {"v": "CanaryFieldName", "text": "CanaryFieldText"}})["line"])
        self.assertEqual(self.r.fields(), {"speed": {"v": 212.5, "text": "765 km/h"}})
        clock.t += 3.5
        self.assertIsNone(self.r.fields())

    def test_stale_while_connected(self):
        clock = Clock()
        self.r.clock = clock
        self.feed(CONNECTED["line"])
        self.feed(frame(10, SHIP)["line"])
        self.assertIsNotNone(self.r.latest()[0])
        clock.t += 3.5
        snap, age = self.r.latest()
        self.assertIsNone(snap)
        self.assertAlmostEqual(age, 3.5)
        self.assertTrue(self.r.connected, "the bridge still says connected (D4)")
        old, _ = self.r.latest(allow_stale=True)
        self.assertTrue(old["stale"])

    def test_bad_lines_never_raise(self):
        for raw in (b"not json\n", b"[1,2]\n", b'{"t":"what"}\n', b'{"t":"frame","frame":5}\n', b'{"t":"frame"}\n',
                    b"\xff\xfe\n", b"[" * 100000 + b"\n", b'{"t":"contract","revision":"x"}\n',
                    b'{"t":"frame","gap":-4,"frame":{"vehicle":{"state":7}}}\n'):
            self.r._line(raw)
        snap, _ = self.r.latest()
        self.assertEqual(snap["other"]["vehicle"], {"state": 7})
        self.assertEqual(self.r.status()["gap_total"], 0)
        self.assertGreaterEqual(self.r.status()["bad_lines"], 7)


class Robust(Base):
    def test_bad_input_from_the_process(self):
        steps = [CONNECTED, {"raw": "not json"}, {"raw": '{"t":"nope"}'}, {"raw": "x" * (300 * 1024)},
                 frame(20, {}), {"line": {"t": "frame", "gap": 0, "frame": {"vehicle": {}}}},
                 {"stderr": "a\x1b[31m log line\u2028" + "y" * 400}, {"half": '{"t":"frame","gap":0,"fr'}]
        la = self.script(steps)
        r = self.reader(la, default_port=PORT)
        r.start()
        self.assertTrue(wait_for(lambda: r.status()["exits"] >= 1))
        st = r.status()
        self.assertEqual((st["long_lines"], st["frames"]), (1, 2))
        self.assertGreaterEqual(st["bad_lines"], 3)
        self.assertTrue(st["bridge_log"])
        self.assertTrue(all(len(x) <= sdk.LOG_CHARS and "\x1b" not in x and "\u2028" not in x for x in st["bridge_log"]))

    def test_ten_thousand_lines_in_a_burst_keep_the_queues_bounded(self):
        ev = tl.printed(tl.layout(), tl.P + "EventsFrame", {"events": [{"type": 3}]})
        line = frame(1, {"events": ev})["line"]
        la = self.script([CONNECTED, {"repeat": 10000, "line": line}, {"wait_stdin": True}])
        r = self.reader(la, default_port=PORT)
        t0 = time.monotonic()
        r.start()
        self.assertTrue(wait_for(lambda: r.status()["frames"] == 10000, 30))
        self.assertLess(time.monotonic() - t0, 15)
        self.assertLessEqual(len(r._ring), sdk.RING)
        self.assertLessEqual(len(r._events), sdk.EVENT_KEEP)
        self.assertEqual(r.latest()[0]["other"]["header"]["sequence"], 10000)
        self.assertEqual(len(r.take_events()), sdk.EVENT_KEEP)
        self.assertGreater(r.status()["events_dropped"], 9000)


class Gate(Base):
    def test_the_gate_shut_ends_the_process_and_a_port_change_restarts_it_once(self):
        la = self.script([CONNECTED, {"wait_stdin": True}])
        r = self.reader(la, default_port=PORT)
        r.start()
        self.assertTrue(wait_for(lambda: r.connected))
        r.set_port(PORT + 1)
        self.assertTrue(wait_for(lambda: len(la.runs()) == 2 and r.connected))
        self.assertEqual(la.runs()[1][0][5], "127.0.0.1:%d" % (PORT + 1))
        self.assertEqual(la.overlaps, 0)
        t0 = time.monotonic()
        self.running = False
        self.assertTrue(wait_for(lambda: all(p.poll() is not None for p in la.procs), 5))
        self.assertLess(time.monotonic() - t0, 5)
        self.assertTrue(wait_for(lambda: self.state(r) == ("idle", sdk.REASON_NOT_RUNNING)))
        time.sleep(0.2)
        self.assertEqual(len(la.runs()), 2)

    def test_a_bridge_that_ignores_stdin_is_killed(self):
        la = self.script([CONNECTED, {"sleep": 30}], ignore_stdin=True)
        r = self.reader(la, default_port=PORT)
        r.start()
        self.assertTrue(wait_for(lambda: r.connected))
        t0 = time.monotonic()
        r.stop()
        self.assertTrue(r.join(8))
        self.assertLess(time.monotonic() - t0, 5)
        self.assertTrue(all(p.poll() is not None for p in la.procs))


class Check(Base):
    def run_until_no_bridge(self, la):
        r = self.reader(la, default_port=PORT)
        r.start()
        self.assertTrue(wait_for(lambda: self.state(r)[0] == "no bridge"))
        return r

    def test_not_built_hash_differs_pin_differs_no_layout(self):
        la = self.script([CONNECTED])
        os.remove(self.program)
        self.assertEqual(self.state(self.run_until_no_bridge(la)), ("no bridge", sdk.REASON_NOT_BUILT))
        self.program.write_bytes(b"another program")
        self.assertEqual(self.state(self.run_until_no_bridge(la)), ("no bridge", sdk.REASON_HASH))
        self.write_build(commit="beef")
        self.assertEqual(self.state(self.run_until_no_bridge(la)), ("no bridge", sdk.REASON_PIN))
        self.assertEqual(la.calls, [], "nothing started for a program that failed its check")
        self.write_build()
        for bad in ("garbage", {"t": "layout"}, dict(tl.layout_line(), schema="sc.other.v2")):
            la2 = self.script([CONNECTED], layout=bad)
            self.assertEqual(self.state(self.run_until_no_bridge(la2)), ("no bridge", sdk.REASON_NO_LAYOUT))
            self.assertEqual([c[0][1] for c in la2.calls], ["layout"])

    def test_three_exits_in_sixty_seconds_then_one_try_every_300(self):
        clock = Clock()

        def waiter(ev, s):
            if s >= sdk.RESTART_S:
                clock.t += s
            ev.wait(0.01)
        la = self.script([{"exit": 3}])
        at = []

        def timed(argv, **kw):
            if argv[1] == "run":
                at.append(clock.t)
            return la(argv, **kw)
        r = self.reader(timed, default_port=PORT, clock=clock, waiter=waiter)
        r.start()
        self.assertTrue(wait_for(lambda: self.state(r) == ("no bridge", sdk.REASON_EXITS), 30))
        self.assertEqual(len(la.runs()), 3)
        self.assertLess(at[2] - at[0], sdk.EXITS_WINDOW_S)
        self.assertTrue(wait_for(lambda: len(la.runs()) == 4, 30))
        self.assertGreaterEqual(at[3] - at[2], sdk.EXITS_RETRY_S)
        self.assertLess(at[3] - at[2], sdk.EXITS_RETRY_S + 2 * sdk.EXITS_WINDOW_S)
        self.assertTrue(wait_for(lambda: self.state(r) == ("no bridge", sdk.REASON_EXITS)))
        r.stop()
        self.assertTrue(r.join(8))
        self.assertEqual(r.status()["exits"], 4)


class Privacy(Base):
    def test_no_canary_in_anything_returned(self):
        tree = {"actor": {"state": {"player_name": "CanaryPlayerName", "locomotion": 2,
                                    "tracked_contract": {"details": {"contract_id": "CanaryContractId"}}}},
                "game": {"debug": {"shard_id": "CanaryShardId", "shard_name": "CanaryShardName", "server_fps": 30.0}},
                "events": {"events": [{"type": 3}]}}
        fields = {"player_name": {"v": "CanaryFieldName", "text": "CanaryFieldText"}, "hull": {"v": 0.9, "text": "90%"}}
        steps = [HELLO, CONNECTED, frame(77, tree, fields=fields),
                 {"line": {"t": "contract", "revision": 2, "details": {"contract_id": "CanaryContractId", "title": "T"}}},
                 {"stderr": "bridge started"}, {"wait_stdin": True}]
        la = self.script(steps)
        r = self.reader(la, default_port=PORT)
        r.start()
        self.assertTrue(wait_for(lambda: r.contract() is not None and r.status()["bridge_log"]))
        out = [r.latest(), r.latest(allow_stale=True), r.at(77), r.contract(), r.fields(), r.take_events(), r.status()]
        text = repr(out)
        for canary in CANARIES + (PASSPHRASE,):
            self.assertNotIn(canary, text)
        self.assertIn("hull", text)
        self.assertNotIn(PASSPHRASE, repr(la.calls))


class SlowLayout:
    """popen= with no process at all: a `layout` call that holds until `release` is set (the
    bridge's 5 s limit stood in for), the starts counted by their command. Review T1022 F1."""

    def __init__(self):
        self.calls, self.entered, self.release = [], threading.Event(), threading.Event()
        self.line = (json.dumps(tl.layout_line()) + "\n").encode("utf-8")

    def __call__(self, argv, **kw):
        self.calls.append(argv[1])
        return SlowProc(self)


class SlowProc:
    def __init__(self, owner):
        self.owner, self.returncode = owner, None
        self.stdin, self.stdout, self.stderr = io.BytesIO(), io.BytesIO(b""), io.BytesIO(b"")

    def communicate(self, timeout=None):
        self.owner.entered.set()
        self.owner.release.wait(timeout)
        return self.owner.line, b""

    def wait(self, timeout=None):
        self.returncode = 0
        return 0

    def poll(self):
        return self.returncode

    def kill(self):
        self.returncode = -9


class Lifetime(Base):
    """R-P3 in the two cases review T1022 found open: a stop() or a shut gate while the layout call
    runs (F1), and stop() then start() with no join between (F2)."""

    def slow(self):
        la = SlowLayout()
        r = self.reader(la, default_port=PORT)
        r.start()
        self.assertTrue(la.entered.wait(10), "the layout call was made")
        return la, r

    def test_the_gate_shut_during_the_layout_call_starts_no_run(self):
        la, r = self.slow()
        self.running = False                       # the game quits while `layout` runs
        la.release.set()
        self.assertTrue(wait_for(lambda: self.state(r) == ("idle", sdk.REASON_NOT_RUNNING)))
        time.sleep(0.3)
        self.assertEqual(la.calls, ["layout"])
        self.assertEqual(r.status()["starts"], 0)

    def test_stop_during_the_layout_call_starts_no_run(self):
        la, r = self.slow()
        r.stop()
        la.release.set()
        self.assertTrue(r.join(8))
        self.assertEqual(la.calls, ["layout"])
        self.assertEqual(self.state(r), ("stopped", ""))

    def test_the_layout_is_still_used_once_the_gate_opens_again(self):
        la, r = self.slow()
        self.running = False
        la.release.set()
        self.assertTrue(wait_for(lambda: self.state(r) == ("idle", sdk.REASON_NOT_RUNNING)))
        self.running = True
        r.wake()
        self.assertTrue(wait_for(lambda: la.calls == ["layout", "run"]), la.calls)

    def test_stop_then_start_at_once_never_has_two_alive(self):
        la = self.script([CONNECTED, {"sleep": 30}], ignore_stdin=True)   # ends only when killed, END_GRACE_S on
        r = self.reader(la, default_port=PORT)
        r.start()
        self.assertTrue(wait_for(lambda: r.connected))
        r.stop()
        r.start()                                  # no join between: the new run waits for the old one
        self.assertTrue(wait_for(lambda: len(la.runs()) == 2, 20))
        self.assertEqual(la.overlaps, 0)
        self.assertTrue(wait_for(lambda: r.connected))


class Spawn(Base):
    def test_a_command_outside_the_list_starts_nothing(self):
        """`_spawn`'s own check, the second line behind the static test (review T1022 F5)."""
        la = self.script([])
        r = self.reader(la)
        for word in ("trigger", "Run", "run ", "", "kill", None, "--live"):
            with self.assertRaises(ValueError, msg=repr(word)):
                r._spawn(word)
        self.assertEqual(la.calls, [])
        proc = r._spawn("layout")                  # a listed command still reaches popen
        proc.communicate(timeout=15)
        r._close(proc)
        self.assertEqual([c[0][1] for c in la.calls], ["layout"])
        self.assertEqual(set(sdk.BRIDGE_COMMANDS), {"run", "layout", "facts", "version", "dump"})


GAME_TEXT = "CanaryGameMessage-F4"     # invented: stands for a text the game sent (a gRPC status message)
GAME_IDENT = "canary_game_message_f4"  # the same, shaped as a module name
STDERR = [                             # (a bridge stderr line, the words status() keeps of it)
    ("2026-12-18T22:24:28.123456Z  WARN sc_telemetry_client::stream: telemetry session failed "
     "addr=127.0.0.1:%d error=code: 'The request does not have valid authentication credentials', "
     "message: \"%s\"" % (PORT, GAME_TEXT), "WARN sc_telemetry_client::stream Unauthenticated"),
    ("2026-12-18T22:24:29.000001Z  WARN sc_telemetry_client::stream: malformed telemetry frame; reconnecting "
     "status=Status { code: Internal, message: \"%s\" }" % GAME_TEXT, "WARN sc_telemetry_client::stream Internal"),
    ("2026-12-18T22:24:30.5Z  INFO sc_telemetry_client::stream: connected to game telemetry addr=127.0.0.1:%d "
     "actions=193" % PORT, "INFO sc_telemetry_client::stream"),
    ("2026-12-18T22:24:31Z  WARN scbridge::supervisor: a frame was not printed error=%s seq=4" % GAME_TEXT,
     "WARN scbridge::supervisor"),
    ("2026-12-18T22:24:31Z  WARN scbridge::supervisor: x error=code: '%s'" % GAME_TEXT, "WARN scbridge::supervisor"),
    ("2026-12-18T22:24:32Z ERROR scbridge::%s: a module of no such name" % GAME_IDENT, "ERROR scbridge"),
    ("2026-12-18T22:24:32Z ERROR %s::stream: a target of no such crate" % GAME_IDENT, "other"),
    ("%s WARN scbridge::stream: a line that does not start with a time" % GAME_TEXT, "other"),
    ("scbridge: the capture file cannot be read (%s)" % GAME_TEXT, "scbridge"),
    ("\x1b[31m%s\u2028" % GAME_TEXT, "other"),
    ("", "other"),
]


class BridgeLog(Base):
    """The lead's ruling on review T1022 F4: of a bridge stderr line, status() keeps its level, its
    target and a gRPC code, plus a count of lines: never the message, which can be the game's."""

    def test_each_line_gives_its_words_alone(self):
        for line, want in STDERR:
            self.assertEqual(sdk.log_word(line), want, line)

    def test_the_reader_keeps_the_last_five_and_counts_every_line(self):
        r = self.reader(self.script([]))
        long_line = "2026-12-18T22:24:33Z  INFO scbridge::wire: " + "y" * 9000 + GAME_TEXT
        data = "".join(x + "\n" for x, _ in STDERR) + long_line + "\n" + "scbridge: last\n"
        r._read_stderr(type("P", (), {"stderr": io.BytesIO(data.encode("utf-8"))})())
        st = r.status()
        self.assertEqual(st["bridge_lines"], len(STDERR) + 2, "a line over LOG_PIECE is one line")
        self.assertEqual(st["bridge_log"], [w for _, w in STDERR][-3:] + ["INFO scbridge::wire", "scbridge"])
        self.assertNotIn(GAME_TEXT, repr(st))
        self.assertNotIn(GAME_IDENT, repr(st))

    def test_no_game_text_in_status_nor_in_the_services_reader_block(self):
        from scdash import readouts as ro
        steps = [HELLO, CONNECTED] + [{"stderr": x} for x, _ in reversed(STDERR)] + [{"wait_stdin": True}]
        la = self.script(steps)
        made = ro.Readouts(None, None, live_dir=self.live, data_dir=self.dir / "data", source="sdk",
                           bridge={"program": self.program, "build": self.build, "manifest": self.manifest,
                                   "popen": la, "waiter": lambda ev, s: ev.wait(min(s, 0.05))},
                           compare_dir=self.dir / "compare")
        r = made._reader
        self.readers.append(r)
        self.assertIsInstance(r, sdk.SdkReader)
        r.game_running = lambda: True
        r.set_port(PORT)
        r.start()
        self.assertTrue(wait_for(lambda: r.status()["bridge_lines"] == len(STDERR)), r.status())
        st = r.status()
        self.assertEqual(st["bridge_log"], [w for _, w in reversed(STDERR)][-5:])
        block = json.dumps(made.status())          # what the service's status puts under "reader"
        self.assertIn('"WARN sc_telemetry_client::stream Unauthenticated"]', block)
        self.assertIn('"bridge_lines": %d' % len(STDERR), block)
        for text in (repr(st), block):
            self.assertNotIn(GAME_TEXT, text)
            self.assertNotIn(GAME_IDENT, text)
            self.assertNotIn(PASSPHRASE, text)


class StubReader:
    def __init__(self):
        self.snap, self.frames, self.ats, self.st = None, {}, [], {"state": "streaming", "frames": 0, "gap_total": 0}

    def latest(self, allow_stale=False):
        return self.snap, 0.1

    def at(self, sequence):
        self.ats.append(sequence)
        return self.frames.get(sequence)

    def status(self):
        return dict(self.st)


def snap(seq, speed=212.5):
    return {"source": "telemetry", "stale": False, "schema": "x", "readings": {"speed_mps": speed},
            "withheld": {}, "other": {"header": {"sequence": seq}}}


class Compare(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="scdash-cmp-")
        self.clock = Clock()
        self.own, self.shadow = StubReader(), StubReader()
        self.c = sdk.Comparer(self.own, self.shadow, self.clock, out_dir=Path(self.tmp.name) / "compare",
                              wall=lambda: 1797612345.0)

    def tearDown(self):
        self.tmp.cleanup()

    def step(self, own=None, shadow=None, frames=1):
        self.own.snap = own
        if shadow is not None:
            self.shadow.frames[shadow["other"]["header"]["sequence"]] = shadow
        self.shadow.st["frames"] += frames
        self.c.step()
        self.clock.t += 1

    def test_same_differ_missed_and_the_summary(self):
        self.step(snap(1), snap(1, 212.5000001), frames=0)
        self.step(snap(2), snap(2, 99.0))
        self.step(snap(3))
        self.step(None)
        self.assertEqual((self.c.paired, self.c.same, self.c.differ, self.c.missed), (2, 1, 1, 1))
        self.assertEqual(self.c.diff_paths, ["readings.speed_mps"])
        files = list((Path(self.tmp.name) / "compare").glob("*.json"))
        self.assertEqual([f.name for f in files], ["20261218T164545Z-2.json"])
        self.assertEqual(json.loads(files[0].read_text(encoding="utf-8"))["sdk"]["readings"], {"speed_mps": 99.0})
        self.shadow.st.update(gap_total=12)
        self.assertEqual(self.c.summary(), "stream compare: paired=2 same=1 differ=1 missed=1 bridge_frames=3 "
                                           "bridge_gap=12 no_bridge=0 first_s=1.0")
        self.assertEqual(self.shadow.ats, [1, 2, 3])

    def test_no_bridge_is_counted_and_nothing_raises(self):
        self.shadow.st["state"] = "no bridge"
        self.step({"other": "x"})
        self.step({"other": {"header": {"sequence": True}}})
        self.assertEqual((self.c.no_bridge, self.c.paired), (1, 0))
        self.assertIn("first_s=none", sdk.Comparer(self.own, self.shadow, self.clock, out_dir=self.tmp.name).summary())


REPO = Path(lib.DASHBOARD).parent
BIN = REPO / "scsdk" / "bin"


class EndToEnd(Base):
    """The real bridge against CIG's mock (`scbridge-mock.exe`), on an invented LIVE folder."""

    def test_the_real_bridge_against_the_mock(self):
        if not (BIN / "scbridge.exe").is_file() or not (BIN / "scbridge-mock.exe").is_file():
            self.skipTest("scsdk/bin has no scbridge.exe and scbridge-mock.exe (tools/scsdk.py build)")
        tl.real_layout_or_skip(self)
        pp = self.dir / "passphrase.txt"
        pp.write_text(PASSPHRASE, encoding="utf-8")
        mock = subprocess.Popen([str(BIN / "scbridge-mock.exe"), "--passphrase-file", str(pp), "--interval-ms", "50"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            first = json.loads(mock.stdout.readline().decode("utf-8"))
            port = int(first["addr"].rsplit(":", 1)[1])
            self.assertTrue(first["addr"].startswith("127.0.0.1:"))
            r = sdk.SdkReader(self.live, game_running=lambda: True, default_port=port)
            self.readers.append(r)
            r.start()
            self.assertTrue(wait_for(lambda: r.status()["state"] == "streaming" and r.latest()[0] is not None, 10))
            self.assertTrue(r.latest()[0]["readings"])
            self.assertTrue(wait_for(lambda: r.contract() is not None, 10))
            c = r.contract()
            self.assertEqual(c["revision"], 3)
            self.assertNotIn("contract_id", repr(c))
            self.assertNotIn(PASSPHRASE, repr([r.status(), r.latest(), c, r.fields()]))
            r.stop()
            self.assertTrue(r.join(8))
        finally:
            mock.stdin.close()
            rest = mock.stdout.read().decode("utf-8", "replace")
            mock.wait(10)
        counters = [json.loads(x) for x in rest.splitlines() if '"counters"' in x]
        self.assertTrue(counters)
        self.assertEqual(counters[-1].get("trigger_calls"), 0)


if __name__ == "__main__":
    unittest.main()
