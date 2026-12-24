"""`telemetry_sdk.SdkReader` (plan T1009 4.3, stage S3).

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
from unittest import mock

import scdash_testlib as lib
import test_telemetry_layout as tl

from scdash import telemetry_sdk as sdk, winutil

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
        self.assertEqual(snap["readings"]["frame_sequence"], 1003)
        self.assertIs(r.latest()[0], snap, "one build per frame")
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

    def test_fields_none_and_no_capture(self):
        la = self.script([CONNECTED, {"wait_stdin": True}])
        r = self.reader(la, fields=False, default_port=PORT)
        r.start()
        self.assertTrue(wait_for(lambda: la.runs()))
        self.assertEqual(la.runs()[0][0][-2:], ["--fields", "none"])
        self.assertIsNone(r.fields())

    def test_each_start_of_the_bridge_asks_for_a_capture_file_of_its_own(self):
        """The bridge creates its capture file anew, so two launches of the game must not share a name
        (T1044, Dec 19, 2026). Here the gate shuts and opens once between the starts, as the game's exit
        and next launch do; a name that cannot be made costs the capture, not the stream."""
        la = self.script([CONNECTED, {"wait_stdin": True}])
        asked, gate = [], [True]

        def name():
            asked.append(1)
            if len(asked) == 3:
                raise OSError("no folder")
            return self.dir / ("c%d.sctlm" % len(asked))

        r = self.reader(la, default_port=PORT, capture_file=name, capture_max=1000)
        r.game_running = lambda: gate[0]
        r.start()
        for n in (1, 2, 3):
            self.assertTrue(wait_for(lambda: len(la.runs()) == n and r.connected), r.status())
            gate[0] = False
            self.assertTrue(wait_for(lambda: self.state(r) == ("idle", sdk.REASON_NOT_RUNNING)), r.status())
            gate[0] = True
        r.stop()
        self.assertTrue(r.join(8))
        for argv, want in zip([c[0] for c in la.runs()], (["--capture", str(self.dir / "c1.sctlm"), "--capture-max-bytes", "1000"],
                                                          ["--capture", str(self.dir / "c2.sctlm"), "--capture-max-bytes", "1000"],
                                                          [])):
            self.assertEqual(argv[argv.index("text") + 1:], want)


class Lines(Base):
    """Plan 4.3's state table, D1, events and fields, fed line by line to a reader with a layout."""

    def setUp(self):
        super().setUp()
        self.r = self.reader(self.script([]))
        self.assertIsNone(self.r._ready())

    def feed(self, obj):
        self.r._line(json.dumps(obj).encode("utf-8") + b"\n")

    def test_a_frame_that_cannot_be_built_is_tried_once(self):
        self.feed(frame(1, SHIP)["line"])
        with mock.patch.object(self.r._readings, "build", side_effect=ValueError("invented")) as build:
            for _ in range(3):
                self.assertIsNone(self.r.latest()[0])
        self.assertEqual((build.call_count, self.r.status()["decode_errors"]), (1, 1))
        self.feed(frame(2, SHIP)["line"])
        self.assertIsNotNone(self.r.latest()[0], "the next frame is read")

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
        self.assertLessEqual(len(r._events), sdk.EVENT_KEEP)
        self.assertEqual(r.latest()[0]["readings"]["frame_sequence"], 10000)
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

    def failing_once(self, la, first):
        """popen= whose first `layout` call is `first(kw)`; every other call is `la`'s."""
        calls = []

        def popen(argv, **kw):
            calls.append(argv[1])
            if calls == ["layout"]:
                return first(kw)
            return la(argv, **kw)
        return popen, calls

    def test_one_failed_layout_call_costs_seconds_not_the_session(self):
        """Review T1057 F2: a program in use for a moment, and a call that runs past its limit."""
        def in_use(kw):
            raise PermissionError(13, "in use")

        def slow(kw):
            return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], **kw)
        for first in (in_use, slow):
            with self.subTest(first=first.__name__), mock.patch.object(sdk, "LAYOUT_TIMEOUT_S", 0.3 if first is slow else 5.0):
                popen, calls = self.failing_once(self.script([CONNECTED, {"wait_stdin": True}]), first)
                waits = []
                r = self.reader(popen, default_port=PORT, waiter=lambda ev, s: (waits.append(s), ev.wait(min(s, 0.05))))
                r.start()
                self.assertTrue(wait_for(lambda: self.state(r) == ("no bridge", sdk.REASON_NO_LAYOUT) or r.connected))
                if first is slow:
                    sdk.LAYOUT_TIMEOUT_S = 5.0       # the second call is a whole interpreter's start
                self.assertTrue(wait_for(lambda: r.connected), self.state(r))
                self.assertEqual(calls, ["layout", "layout", "run"])
                self.assertEqual(waits.count(sdk.CHECK_S), 1, "one wait of CHECK_S between the two")
                r.stop()
                self.assertTrue(r.join(8))

    def test_a_check_that_failed_is_made_again_though_the_program_stands(self):
        """Review T1057 F2: build.json or the manifest put right with the same program file."""
        def wrong_pin():
            self.manifest.write_text(json.dumps({"sdk": {"commit": "0" * 40}}), encoding="utf-8")

        def wrong_build():
            self.write_build(sha="0" * 64)
        for spoil, reason in ((wrong_pin, sdk.REASON_PIN), (wrong_build, sdk.REASON_HASH)):
            with self.subTest(reason=reason):
                spoil()
                la = self.script([CONNECTED, {"wait_stdin": True}])
                r = self.run_until_no_bridge(la)
                self.assertEqual(self.state(r), ("no bridge", reason))
                self.assertEqual(la.calls, [])
                self.manifest.write_text(json.dumps({"sdk": {"commit": COMMIT}}), encoding="utf-8")
                self.write_build()
                self.assertTrue(wait_for(lambda: r.connected), self.state(r))
                r.stop()
                self.assertTrue(r.join(8))

    def test_a_check_that_failed_for_a_moment_is_made_again_with_the_files_as_they_were(self):
        answers = [sdk.REASON_NOT_BUILT]             # a scanner holds the program while it is read
        real = sdk.check_program
        la = self.script([CONNECTED, {"wait_stdin": True}])
        with mock.patch.object(sdk, "check_program", side_effect=lambda *a: answers.pop() if answers else real(*a)) as check:
            r = self.reader(la, default_port=PORT)
            r.start()
            self.assertTrue(wait_for(lambda: r.connected), self.state(r))
        self.assertEqual(check.call_count, 2)

    def test_a_good_check_is_not_repeated_while_the_three_files_stand(self):
        la = self.script([CONNECTED, {"wait_stdin": True}])
        with mock.patch.object(sdk, "check_program", wraps=sdk.check_program) as check:
            r = self.reader(la, default_port=PORT)
            r.start()
            for n in (1, 2, 3):
                self.assertTrue(wait_for(lambda: len(la.runs()) == n and r.connected), r.status())
                self.running = False
                self.assertTrue(wait_for(lambda: self.state(r) == ("idle", sdk.REASON_NOT_RUNNING)))
                self.running = True
        self.assertEqual(check.call_count, 1)
        self.assertEqual([c[0][1] for c in la.calls[:4]], ["layout", "run", "run", "run"])

    def test_a_pin_or_a_build_that_moves_under_a_running_service_stops_the_next_start(self):
        """Review T1057 F2: the running bridge is left alone; its successor is not started."""
        for spoil, reason in ((lambda: self.manifest.write_text(json.dumps({"sdk": {"commit": "0" * 40}}), encoding="utf-8"),
                               sdk.REASON_PIN),
                              (lambda: self.write_build(sha="0" * 64), sdk.REASON_HASH)):
            with self.subTest(reason=reason):
                self.manifest.write_text(json.dumps({"sdk": {"commit": COMMIT}}), encoding="utf-8")
                self.write_build()
                la = self.script([CONNECTED, {"wait_stdin": True}])
                r = self.reader(la, default_port=PORT)
                r.start()
                self.assertTrue(wait_for(lambda: r.connected))
                spoil()
                time.sleep(0.3)
                self.assertTrue(r.connected, "the one that runs goes on")
                r.set_port(PORT + 1)
                self.assertTrue(wait_for(lambda: self.state(r) == ("no bridge", reason)), self.state(r))
                time.sleep(0.2)
                self.assertEqual(len(la.runs()), 1)
                r.stop()
                self.assertTrue(r.join(8))

    def stepping(self):
        """A clock that only the run loop's long waits move, and the waiter that moves it."""
        clock = Clock()

        def waiter(ev, s):
            if s >= sdk.RESTART_S:
                clock.t += s
            ev.wait(0.01)
        return clock, waiter

    def test_three_exits_in_sixty_seconds_then_one_try_every_300(self):
        self.three_exits([{"exit": 3}])

    def test_a_bridge_that_connects_and_then_dies_each_time_is_no_bridge_too(self):
        """Review T1057 F3: `connected` is no sign of health; it cleared the count, so a bridge like
        this one was started every 5 s for ever."""
        self.three_exits([HELLO, CONNECTING, CONNECTED, frame(1, SHIP), {"exit": 101}])

    def three_exits(self, steps):
        clock, waiter = self.stepping()
        la = self.script(steps)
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
        self.assertEqual(r.status()["exits"], len(la.runs()))

    def crashed_out(self, then):
        """A reader in `no bridge` / `exits` after three runs that connected and died, whose later
        runs follow the script `then`; its launchers and its clock."""
        clock, waiter = self.stepping()
        bad, good = self.script([CONNECTED, {"exit": 101}]), self.script(then)

        def popen(argv, **kw):
            return (good if len(bad.runs()) == 3 else bad)(argv, **kw)
        r = self.reader(popen, default_port=PORT, clock=clock, waiter=waiter)
        r.start()
        self.assertTrue(wait_for(lambda: self.state(r) == ("no bridge", sdk.REASON_EXITS) or good.runs(), 30))
        return r, bad, good, clock

    def test_a_run_that_lasted_a_minute_clears_the_exits_and_a_shorter_one_does_not(self):
        for lasts, after in ((sdk.RUN_GOOD_S - 1, ("no bridge", sdk.REASON_EXITS)), (sdk.RUN_GOOD_S, ("waiting", "restarting"))):
            with self.subTest(lasts=lasts):
                r, _bad, good, clock = self.crashed_out([CONNECTED, {"sleep": 1.0}, {"exit": 101}])
                self.assertTrue(wait_for(lambda: r.connected))
                clock.t += lasts                   # the run goes on for this long
                seen, put = [], r._set              # each state as it is set: "restarting" stands 10 ms here, and a busy PC looks past it
                r._set = lambda **kw: (put(**kw), seen.append((kw["state"], kw["reason"])) if kw.get("state") not in (None, "streaming") else None)
                self.assertTrue(wait_for(lambda: seen))
                self.assertEqual(seen[0], after, "the first state after the run")
                r.stop()
                self.assertTrue(r.join(8))

    def test_a_stream_the_game_cuts_and_opens_again_is_no_exit(self):
        """A server that restarts, or a loading screen that cuts the stream: the bridge says
        `disconnected` and lives on, so nothing counts, however often."""
        cut = [{"line": {"t": "status", "state": "disconnected", "why": why, "retry_ms": 500}}
               for why in ("ended", "connect", "unavailable", "unimplemented", "rpc")]
        steps = [HELLO, CONNECTED]
        for line in cut * 2:
            steps += [line, CONNECTING, CONNECTED]
        la = self.script(steps + [frame(9, SHIP), {"sleep": 0.5}, {"exit": 101}])
        clock, _ = self.stepping()
        r = self.reader(la, default_port=PORT, clock=clock)      # the clock stands still: no second start
        r.start()
        self.assertTrue(wait_for(lambda: r.status()["frames"] == 1))
        st = r.status()
        self.assertEqual((st["state"], st["starts"], st["exits"], r._exit_times), ("streaming", 1, 0, []))
        self.assertTrue(wait_for(lambda: self.state(r) == ("waiting", "restarting")), "then it does exit, once")
        self.assertEqual(len(r._exit_times), 1)

    def test_the_next_run_of_the_game_gets_a_try_at_once_after_exits(self):
        r, _bad, good, clock = self.crashed_out([CONNECTED, {"wait_stdin": True}])
        r.waiter = lambda ev, s: ev.wait(0.02)     # from here the clock stands: no 300 s go by
        self.running = False
        self.assertTrue(wait_for(lambda: self.state(r) == ("idle", sdk.REASON_NOT_RUNNING)))
        self.running = True
        self.assertTrue(wait_for(lambda: r.connected), self.state(r))

    def test_a_bridge_built_anew_gets_a_try_at_once_after_exits(self):
        r, _bad, good, clock = self.crashed_out([CONNECTED, {"wait_stdin": True}])
        r.waiter = lambda ev, s: ev.wait(0.02)
        self.program.write_bytes(b"invented program bytes, built again")
        self.write_build()
        self.assertTrue(wait_for(lambda: r.connected), self.state(r))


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
        out = [r.latest(), r.latest(allow_stale=True), r.contract(), r.fields(), r.take_events(), r.status()]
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


HOLDER = """
import json, os, sys, time
sys.path[:0] = json.loads(sys.argv[1])
import scdash_testlib
import test_telemetry_sdk as ts
from scdash import telemetry_sdk as sdk
live, program, build, manifest, script, how = sys.argv[2:]
la = ts.Launcher(script)
r = sdk.SdkReader(live, program=program, build=build, manifest=manifest, popen=la, default_port=ts.PORT)
r.start()
ts.wait_for(lambda: r.connected)
print(la.procs[-1].pid, r.status()["state"], flush=True)
sys.stdin.readline()                               # the test has looked at the bridge (or kills this one)
if how == "crashed":
    os._exit(3)
r.stop()                                           # and no join(): as the force feedback service stops
"""


@unittest.skipUnless(winutil.IS_WINDOWS, "a job object is Windows' own")
class Held(Base):
    """Review T1057 F4: a bridge that does not notice its closed stdin ends with its service, in a job
    object. The service here is a process of its own that holds a reader, and the bridge the stand-in
    that ignores stdin (it ends by itself after 40 s, should a test fail)."""

    def born(self, pid):
        return next((created for p, _name, created in winutil.process_table() if p == pid), None)

    def test_a_hung_bridge_ends_with_its_service_however_that_ends(self):
        for how in ("stopped", "crashed", "killed"):
            with self.subTest(how=how):
                la = self.script([CONNECTED, {"sleep": 40}, {"exit": 0}], ignore_stdin=True)
                folders = [str(Path(__file__).resolve().parent), str(lib.DASHBOARD)]
                p = subprocess.Popen([sys.executable, "-c", HOLDER, json.dumps(folders), str(self.live), str(self.program),
                                      str(self.build), str(self.manifest), la.script, how],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
                try:
                    pid, state = p.stdout.readline().split()
                    born = self.born(int(pid))
                    self.assertEqual((state, born is not None), ("streaming", True))
                    if how == "killed":
                        p.kill()
                    else:
                        p.stdin.write("\n")
                        p.stdin.flush()
                    p.wait(15)
                finally:
                    if p.poll() is None:
                        p.kill()
                    p.wait(5)
                    p.stdin.close()
                    p.stdout.close()
                self.assertTrue(wait_for(lambda: self.born(int(pid)) != born, 3), "the bridge outlived its service")

    def test_one_job_for_a_run_of_the_reader_closed_at_its_end(self):
        la = self.script([CONNECTED, {"wait_stdin": True}])
        r = self.reader(la, default_port=PORT)
        with mock.patch.object(winutil, "kill_on_close_job", wraps=winutil.kill_on_close_job) as made, \
                mock.patch.object(winutil, "hold_in_job", wraps=winutil.hold_in_job) as held, \
                mock.patch.object(winutil, "close_handle", wraps=winutil.close_handle) as closed:
            r.start()
            self.assertTrue(wait_for(lambda: r.connected))
            r.set_port(PORT + 1)
            self.assertTrue(wait_for(lambda: len(la.runs()) == 2 and r.connected))
            self.assertEqual((made.call_count, held.call_count, closed.call_count), (1, 3, 0), "layout and two runs, one job")
            self.assertGreaterEqual(winutil.job_accounting(r._job)["processes"], 1, "the one that runs now")
            r.stop()
            self.assertTrue(r.join(8))
            self.assertEqual((closed.call_count, r._job), (1, None))

    def test_a_job_that_cannot_be_made_is_said_once_and_changes_nothing(self):
        for part in ("kill_on_close_job", "hold_in_job"):
            with self.subTest(part=part):
                la, said = self.script([CONNECTED, {"wait_stdin": True}]), []
                error = OSError(22, "invented", None, 5)
                with mock.patch.object(winutil, part, side_effect=error):
                    r = self.reader(la, default_port=PORT, say=lambda text: said.append(text) or 1 / 0)
                    r.start()
                    self.assertTrue(wait_for(lambda: r.connected))
                    r.set_port(PORT + 1)
                    self.assertTrue(wait_for(lambda: len(la.runs()) == 2 and r.connected))
                    r.stop()
                    self.assertTrue(r.join(8))
                self.assertEqual(len(said), 1, said)
                self.assertIn("not held in a job object (PermissionError 5)", said[0])
                self.assertTrue(all(p.poll() is not None for p in la.procs))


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

    def test_the_port_given_during_the_layout_call_is_the_one_used(self):
        la, r = self.slow()
        r.set_port(PORT + 1)
        args = []
        with mock.patch.object(r, "_args", side_effect=lambda port: args.append(port) or []):
            la.release.set()
            self.assertTrue(wait_for(lambda: args))
            r.stop()
            r.join(8)
        self.assertEqual(args[0], PORT + 1)

    def test_a_game_check_that_raises_is_a_shut_gate_and_the_thread_lives(self):
        la = self.script([CONNECTED, {"wait_stdin": True}])
        r = self.reader(la, default_port=PORT)
        r.game_running = mock.Mock(side_effect=OSError("invented"))
        r.start()
        self.assertTrue(wait_for(lambda: self.state(r) == ("idle", sdk.REASON_NOT_RUNNING)))
        self.assertEqual(la.runs(), [])
        r.game_running = lambda: True
        self.assertTrue(wait_for(lambda: r.connected), r.status())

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
        made = ro.Readouts(live_dir=self.live,
                           bridge={"program": self.program, "build": self.build, "manifest": self.manifest,
                                   "popen": la, "waiter": lambda ev, s: ev.wait(min(s, 0.05))})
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
        server = subprocess.Popen([str(BIN / "scbridge-mock.exe"), "--passphrase-file", str(pp), "--interval-ms", "50"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            first = json.loads(server.stdout.readline().decode("utf-8"))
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
            server.stdin.close()
            rest = server.stdout.read().decode("utf-8", "replace")
            server.wait(10)
        counters = [json.loads(x) for x in rest.splitlines() if '"counters"' in x]
        self.assertTrue(counters)
        self.assertEqual(counters[-1].get("trigger_calls"), 0)


if __name__ == "__main__":
    unittest.main()
