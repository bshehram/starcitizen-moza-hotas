"""Plan T1009 stage S4a: `telemetry.source` ("own", "both", "sdk") and `telemetry.capture` choose the
dashboard's reader of the game's telemetry stream (`readouts.Readouts`, the service's `_ro_*` parts).

What is held here:
- "own" makes one `telemetry.TelemetryReader` and nothing else; "sdk" one `telemetry_sdk.SdkReader`,
  reads the switches only (`telemetry_auth.read_switches`) and never `read_game_side` (R-P7); "both"
  makes the two and a `Comparer`, stepped after each `sample()`, a comparer that raises counted and
  kept from the model.
- R-P8: the same scripted input through "own" and "both" (the shadow on S3's fake bridge) gives the
  same model, turn by turn.
- The service: `no bridge` is a condition in "sdk" (R-P9: the model None, no fallback), and a WARNING
  line and a count in "both"; the comparer's summary line at the game's exit; `capture` hands the
  bridge a file under `<data>/telemetry/capture/`; a wrong `source` or `capture` is refused with
  fixed words; a `found` of None (not known) raises no caution; the bridge's second way in (the
  lead's ruling of Dec 18) opens with no announcement when the switches are on and the bridge is
  built, and stays shut when Game Telemetry is off or the bridge is not built.
- The tests' fence: a "both" or "sdk" reader the service makes can start no program, even with a
  bridge that would pass its check where the code looks for one by default.

Every passphrase, port and value here is invented; no test starts the real bridge or reaches the
game's port. Run: `python -m unittest discover -s dashboard/tests -p "test_readouts_source.py"`.
"""
import hashlib
import json
import os
import re
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib                 # noqa: F401 - the tests' fence and environment
import test_readouts as rd
import test_readouts_service as rs
import test_service_helpers as h
import test_telemetry_sdk as ts

from scdash import config, readouts as ro, service, telemetry, telemetry_auth, telemetry_sdk as sdk

CANARY = "Invented-Canary-Passphrase-S4a"
SWITCHES_ON = "server.game.telemetry.enabled = 1\ngrpc.client.server.port = %d\n"
BRIDGE_PORT = 47923                          # invented; nothing listens there


def counting():
    """Patches that count what a Readouts makes: (made, [patchers]). TelemetryReader gives a
    stand-in; SdkReader and Comparer are the real ones, counted."""
    made = {"TelemetryReader": 0, "SdkReader": 0, "Comparer": 0}
    real_sdk, real_cmp = sdk.SdkReader, sdk.Comparer

    def tr(*a, **k):
        made["TelemetryReader"] += 1
        return rd.StandIn()

    def sr(*a, **k):
        made["SdkReader"] += 1
        return real_sdk(*a, **k)

    def cm(*a, **k):
        made["Comparer"] += 1
        return real_cmp(*a, **k)

    return made, [mock.patch.object(telemetry, "TelemetryReader", tr),
                  mock.patch.object(sdk, "SdkReader", sr), mock.patch.object(sdk, "Comparer", cm)]


class Made(ts.Base):
    """What each source makes (never started: no process here)."""

    def make(self, source, **kw):
        made, patches = counting()
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        r = ro.Readouts(None, None, live_dir=self.live, data_dir=self.dir / "data", source=source,
                        bridge={"program": self.dir / "no-such-bridge.exe"}, compare_dir=self.dir / "compare", **kw)
        return r, made

    def test_own_makes_the_old_reader_and_nothing_else(self):
        r, made = self.make("own")
        self.assertEqual(made, {"TelemetryReader": 1, "SdkReader": 0, "Comparer": 0})
        self.assertIsInstance(r._reader, rd.StandIn)
        self.assertNotIn("telemetry_source", r.status(), "own: today's status keys")
        self.assertNotIn("bridge", r.status())
        self.assertIsNone(r.contract())
        self.assertIsNone(r.fields())
        self.assertIsNone(r.bridge_built())

    def test_sdk_makes_one_sdk_reader_and_reads_the_switches_only(self):
        (self.live / "user.cfg").write_text(SWITCHES_ON % BRIDGE_PORT + "server.game.telemetry.passphrase = %s\n"
                                            % CANARY, encoding="utf-8")
        with mock.patch.object(telemetry_auth, "read_game_side", side_effect=AssertionError("read_game_side")), \
                mock.patch.object(telemetry_auth, "read_switches", wraps=telemetry_auth.read_switches) as switches:
            r, made = self.make("sdk")
            side = r.game_side()
        self.assertEqual(made, {"TelemetryReader": 0, "SdkReader": 1, "Comparer": 0})
        self.assertEqual(type(r._reader).__name__, "SdkReader")
        self.assertEqual(switches.call_count, 1)
        self.assertEqual((side["enabled"], side["port"], side["found"], side["built"]), (True, BRIDGE_PORT, None, False))
        self.assertNotIn(CANARY, repr(side))
        st = r.status()
        self.assertEqual(st["telemetry_source"], "sdk")
        self.assertEqual(st["bridge"]["state"], "stopped")
        self.assertNotIn("compare", st)

    def test_both_makes_both_and_steps_the_comparer(self):
        steps = []
        real_step = sdk.Comparer.step
        with mock.patch.object(sdk.Comparer, "step", lambda c: (steps.append(1), real_step(c))):
            r, made = self.make("both", clock=rd.Clock(), reader=rd.StandIn())
            self.assertEqual(made, {"TelemetryReader": 0, "SdkReader": 1, "Comparer": 1})
            r.allow(True, port=rd.PORT)
            for _ in range(3):
                r.sample()
        self.assertEqual(len(steps), 3, "one comparer step per sample")
        st = r.status()
        self.assertEqual((st["telemetry_source"], st["compare"]["errors"]), ("both", 0))
        self.assertIn("bridge", st)
        self.assertTrue(st["shadow_allowed"])
        self.assertIn("stream compare: paired=0 ", r.compare_summary())

    def test_a_comparer_that_raises_is_counted_and_never_reaches_the_model(self):
        r, _ = self.make("both", clock=rd.Clock(), reader=rd.StandIn())
        r._reader.snap, r._reader.age = rd.snap(rd.seated()), 0.0
        r.allow(True, port=rd.PORT)
        with mock.patch.object(r._compare, "step", side_effect=RuntimeError("invented")):
            m = r.sample()
        self.assertIsNotNone(m)
        self.assertEqual(r.compare_errors, 1)

    def test_the_shadow_has_a_gate_of_its_own(self):
        r, _ = self.make("both", clock=rd.Clock(), reader=rd.StandIn())
        r.allow(False, None, bridge=(True, BRIDGE_PORT))
        self.assertEqual((r.allowed(), r.shadow_allowed()), (False, True))
        self.assertEqual(r._shadow.status()["port"], BRIDGE_PORT)
        r.allow(True, rd.PORT)                                 # no bridge=: the shadow follows the reader
        self.assertEqual((r.allowed(), r.shadow_allowed()), (True, True))

    def test_bridge_built_follows_check_program(self):
        r = ro.Readouts(None, None, reader=rd.StandIn(), source="both", live_dir=self.live,
                        bridge={"program": self.program, "build": self.build, "manifest": self.manifest},
                        compare_dir=self.dir / "compare")
        self.assertIs(r.bridge_built(), True)
        self.write_build(sha="0" * 64)
        self.assertIs(r.bridge_built(), False, "build.json changed: checked again")


class SameModel(ts.Base):
    """R-P8: "both" hands out "own"'s model for the same input, turn by turn, the shadow streaming."""

    def test_own_and_both_give_the_same_models(self):
        la = self.script([ts.HELLO, ts.CONNECTING, ts.CONNECTED] + [ts.frame(2000 + i, ts.SHIP) for i in range(40)]
                         + [{"wait_stdin": True}])
        clock = rd.Clock()
        own = ro.Readouts(None, None, reader=rd.StandIn(), clock=clock)
        both = ro.Readouts(None, None, reader=rd.StandIn(), clock=clock, source="both", live_dir=self.live,
                           bridge={"program": self.program, "build": self.build, "manifest": self.manifest,
                                   "popen": la, "waiter": lambda ev, s: ev.wait(min(s, 0.05))},
                           compare_dir=self.dir / "compare")
        self.addCleanup(lambda: (both.stop(), both.join(8)))
        both.start()
        for r in (own, both):
            r.allow(True, port=BRIDGE_PORT)
        self.assertTrue(ts.wait_for(lambda: (both.bridge_status() or {}).get("frames", 0) > 0), both.bridge_status())
        script = [rd.snap({"actor": rd.actor()}), rd.snap(rd.seated()), rd.snap(rd.seated(speed=88.5)), None,
                  rd.snap(rd.seated(gear="RETRACTED")), rd.snap({"actor": rd.actor(balance=17)})]
        for i, snap in enumerate(script):
            clock.t += 1.0
            for r in (own, both):
                r._reader.snap, r._reader.age = snap, (0.2 if snap is not None else 0.5)
                r._reader.events = [{"source": "telemetry", "name": ro.SEAT_EVENT}] if i == 1 else []
            self.assertEqual(own.sample(), both.sample(), "turn %d" % i)
            self.assertEqual(own.readings(), both.readings(), "turn %d" % i)
            self.assertEqual(own.version, both.version)
        self.assertEqual(both.compare_errors, 0)
        self.assertEqual(la.runs()[0][0][1:4], ["run", "--live", str(self.live)])


class SourceService(rs.RoCase):
    """The service with each source (in this process; nothing started unless a test says so)."""

    def svc(self, source, readouts=None, log=None, running=True, **block):
        self.inst.write_log(log if log is not None else rs.announced(rs.PORT_A, rs.RUN_A[:20000]))
        tel = dict({"enabled": True, "source": source}, **block)
        svc = self.make(readouts, running=running, telemetry=tel)
        svc.start_reading()
        self.drain(svc)
        return svc

    def turn_until(self, svc, cond, limit=15.0):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            self.turn(svc)
            if cond():
                return True
            time.sleep(0.05)
        return cond()

    def test_sdk_reads_no_passphrase_and_says_no_bridge_with_no_fallback(self):
        # R-P7 and R-P9 over whole service turns: read_game_side and the old reader would raise.
        (self.inst.dir / "user.cfg").write_text("server.game.telemetry.passphrase = %s\n" % CANARY, encoding="utf-8")
        spawned = []

        def spy(reader, *a):
            spawned.append(a)
            raise OSError("refused by the test")

        with mock.patch.object(telemetry_auth, "read_game_side", side_effect=AssertionError("read_game_side")), \
                mock.patch.object(telemetry, "TelemetryReader", side_effect=AssertionError("TelemetryReader")), \
                mock.patch.object(sdk.SdkReader, "_spawn", spy):
            svc = self.svc("sdk")
            self.assertIsInstance(svc.readouts._reader, sdk.SdkReader)
            svc._start_readouts()
            self.addCleanup(lambda: (svc.readouts.stop(), svc.readouts.join(8)))
            ok = self.turn_until(svc, lambda: svc.status()["telemetry"]["condition"] == "no bridge")
            t = svc.status()["telemetry"]
            self.assertTrue(ok, t)
            self.assertEqual((t["source"], t["reader"]["state"], t["reader"]["reason"]), ("sdk", "no bridge", "not built"))
            self.assertIsNone(svc._ro_model, "no bridge: no model, no fallback")
            self.assertEqual(spawned, [], "the fenced bridge is never started")
            self.assertNotIn(CANARY, json.dumps(svc.status(), default=repr))
        fence = self.log_lines(svc, r"WARNING %s is set: the stream's bridge is never started \(the tests' fence\)"
                               % service.GAME_FENCE_ENV)
        self.assertEqual(len(fence), 1, fence)
        lines = self.log_lines(svc, r"telemetry: ")
        self.assertTrue(any(re.search(r"INFO telemetry: no bridge \(port %d; not built\)" % rs.PORT_A, x)
                            for x in lines), lines)
        self.assertTrue(any("INFO telemetry: source sdk" in x for x in lines), lines)
        self.assertEqual(rs.cli_words()(t).split("\n")[0], "no bridge: CIG's bridge cannot run: not built")

    def test_the_fence_starts_nothing_even_with_a_built_default_bridge(self):
        # A bridge that would pass its check where the code looks by default (the repo's scsdk/bin/, as on
        # main, where one is built): the service's own reader under the fence still starts nothing.
        folder = self.inst.dir / "built"
        folder.mkdir()
        program = folder / "scbridge.exe"
        program.write_bytes(b"invented bridge bytes")
        commit = json.loads(sdk.DEFAULT_MANIFEST.read_text(encoding="utf-8"))["sdk"]["commit"]
        (folder / "build.json").write_text(json.dumps({"sdk_commit": commit, "sha256": hashlib.sha256(
            program.read_bytes()).hexdigest()}), encoding="utf-8")
        self.assertIsNone(sdk.check_program(program, folder / "build.json", sdk.DEFAULT_MANIFEST))
        starts = []
        with mock.patch.object(sdk, "DEFAULT_PROGRAM", program), \
                mock.patch.object(sdk.SdkReader, "_spawn", lambda r, *a: (starts.append(a), (_ for _ in ()).throw(
                    OSError("refused by the test")))[1]):
            svc = self.svc("sdk", capture=True)
            reader = svc.readouts._reader
            self.assertEqual(Path(reader.program).name, service.FENCED_BRIDGE)
            self.assertFalse(Path(reader.program).exists())
            svc._start_readouts()
            self.addCleanup(lambda: (svc.readouts.stop(), svc.readouts.join(8)))
            self.assertTrue(self.turn_until(svc, lambda: reader.status()["state"] == "no bridge"), reader.status())
            time.sleep(0.3)
        self.assertEqual((starts, reader.status()["starts"]), ([], 0))

    def test_capture_hands_a_file_under_the_data_folder(self):
        svc = self.svc("sdk", capture=True)
        cap = Path(svc.readouts._reader.capture_file)
        self.assertEqual(cap.parent, svc.paths.telemetry / "capture")
        self.assertTrue(cap.parent.is_dir(), "the service makes the folder")
        self.assertRegex(cap.name, r"^\d{8}-\d{6}\.sctlm$")
        self.assertIn("--capture", svc.readouts._reader._args(BRIDGE_PORT))
        plain = self.svc("sdk")
        self.assertIsNone(plain.readouts._reader.capture_file, "capture false: none")
        own = self.svc("own", capture=True)
        self.assertIsInstance(own.readouts._reader, telemetry.TelemetryReader, "own: today's reader, no capture")

    def test_a_wrong_source_or_capture_is_refused_with_fixed_words(self):
        for i, (block, words) in enumerate((({"source": "SDK"}, "telemetry.source in config.json is not own, both or sdk"),
                                            ({"source": 1}, "telemetry.source in config.json is not own, both or sdk"),
                                            ({"capture": "yes"}, "telemetry.capture in config.json is not true or false"),
                                            ({"capture": None}, "telemetry.capture in config.json is not true or false"))):
            d = self.inst.dir / ("refused-%d" % i)
            rs.write_config(d, {"telemetry": dict(block, enabled=True)})
            s, notes = config.load_settings(d)
            self.assertEqual(s["telemetry"], {"enabled": False, "refused": words + "; a wrong value means off"}, block)
            self.assertEqual(notes, [])
        d = self.inst.dir / "named"
        rs.write_config(d, {"telemetry": {"source": "both", "capture": True}})
        s, _ = config.load_settings(d)
        self.assertEqual(s["telemetry"], {"enabled": True, "source": "both", "capture": True})
        self.assertEqual((config.telemetry_source({"enabled": True}), config.telemetry_capture({})), ("own", False))
        self.assertEqual(config.DEFAULTS["telemetry"], {"enabled": True, "source": "own", "capture": False,
                                                        "texts": True})   # `texts` since stage B1

    def test_a_found_of_none_raises_no_caution(self):
        self.assertIsNone(service._side_words(rs.side(found=None))["found"])
        self.assertEqual(service._side_words({"enabled": True})["found"], 0, "a missing count is today's 0")
        st = rs.Sided(rs.side(found=None, enabled=True), gated=True)
        svc = self.svc("sdk", readouts=st, log=rs.RUN_A[:20000])
        for _ in range(3):
            self.turn(svc)
        t = svc.status()["telemetry"]
        self.assertIsNone(t["found"])
        self.assertEqual(self.log_lines(svc, r"caution"), [])

    # -- the bridge's second way in (the lead's ruling, Dec 18) --------------------------------

    def test_the_texts_setting_reaches_the_reader(self):
        """Stage B2: the service hands `telemetry.texts` to the `Readouts` it makes (B1's gap)."""
        for block, want in (({}, True), ({"texts": True}, True), ({"texts": False}, False)):
            with self.subTest(block=block):
                self.assertIs(self.svc("sdk", **block).readouts.texts, want)

    def sdk_readouts(self, source="sdk", built=True, enabled="1"):
        folder = self.inst.dir / ("bridge-%s-%s-%s" % (source, built, enabled))
        folder.mkdir()
        program = folder / "scbridge.exe"
        program.write_bytes(b"invented bridge bytes")
        manifest = folder / "sdk_manifest.json"
        manifest.write_text(json.dumps({"sdk": {"commit": ts.COMMIT}}), encoding="utf-8")
        sha = hashlib.sha256(program.read_bytes()).hexdigest() if built else "0" * 64
        (folder / "build.json").write_text(json.dumps({"sdk_commit": ts.COMMIT, "sha256": sha}), encoding="utf-8")
        (self.inst.dir / "user.cfg").write_text("server.game.telemetry.enabled = %s\ngrpc.client.server.port = %d\n"
                                                % (enabled, BRIDGE_PORT), encoding="utf-8")
        return ro.Readouts(None, None, reader=rd.StandIn() if source == "both" else None, source=source,
                           live_dir=self.inst.dir, bridge={"program": program, "manifest": manifest,
                                                          "popen": mock.Mock(side_effect=AssertionError("started"))},
                           compare_dir=self.inst.dir / "compare")

    def gate_after_turns(self, readouts):
        svc = self.svc(readouts.source, readouts=readouts, log=rs.RUN_A[:20000])      # no announcement
        self.turn(svc, 2)
        return svc, svc._ro_gate()

    def test_sdk_opens_with_no_announcement_when_the_switches_are_on_and_the_bridge_is_built(self):
        svc, gate = self.gate_after_turns(self.sdk_readouts())
        self.assertEqual(gate, (True, BRIDGE_PORT, "open"))
        self.assertEqual(svc.readouts.allowed(), True)

    def test_sdk_takes_the_default_port_when_the_switches_name_none(self):
        r = self.sdk_readouts()
        (self.inst.dir / "user.cfg").write_text("server.game.telemetry.enabled = 1\n", encoding="utf-8")
        _, gate = self.gate_after_turns(r)
        self.assertEqual(gate, (True, service.READOUTS_DEFAULT_PORT, "open"))

    def test_sdk_stays_shut_when_telemetry_is_off_or_the_bridge_is_not_built(self):
        _, gate = self.gate_after_turns(self.sdk_readouts(enabled="0"))
        self.assertEqual(gate, (False, None, "off in game"))
        svc, gate = self.gate_after_turns(self.sdk_readouts(built=False))
        self.assertEqual(gate, (False, None, "not announced"))
        self.assertEqual(svc.status()["telemetry"]["detail"], "CIG's bridge is not built")

    def test_both_opens_the_shadow_alone(self):
        svc, gate = self.gate_after_turns(self.sdk_readouts(source="both"))
        self.assertEqual(gate, (False, None, "not announced"), "the old reader's gate is today's: no passphrase here")
        self.assertEqual((svc.readouts.allowed(), svc.readouts.shadow_allowed()), (False, True))
        svc2, _ = self.gate_after_turns(self.sdk_readouts(source="both", enabled="0"))
        self.assertFalse(svc2.readouts.shadow_allowed())

    def test_own_takes_no_second_way_without_a_passphrase(self):
        st = rs.Sided(rs.side(found=0, enabled=True, port=BRIDGE_PORT), gated=True)
        svc = self.svc("own", readouts=st, log=rs.RUN_A[:20000])
        self.turn(svc, 2)
        self.assertEqual(svc._ro_gate(), (False, None, "not announced"))

    # -- "both": the shadow's no bridge, and the summary line ---------------------------------

    def test_both_no_bridge_is_one_warning_and_a_count_and_the_summary_at_the_game_exit(self):
        old = rd.StandIn()
        old.snap, old.age = rd.snap(rd.seated()), 0.0
        r = ro.Readouts(None, None, reader=old, source="both", live_dir=self.inst.dir,
                        bridge={"program": self.inst.dir / "no-such-bridge.exe"}, compare_dir=self.inst.dir / "compare")
        svc = self.svc("both", readouts=r)
        r.start()
        self.addCleanup(lambda: (r.stop(), r.join(8)))
        self.assertTrue(self.turn_until(svc, lambda: (r.bridge_status() or {}).get("state") == "no bridge"))
        self.turn(svc, 3)
        self.assertEqual(svc.status()["telemetry"]["condition"], "streaming", "the old reader feeds the page")
        warn = self.log_lines(svc, r"WARNING telemetry: no bridge beside the reader")
        self.assertEqual(len(warn), 1, warn)
        self.assertIn("(not built)", warn[0])
        self.assertEqual(r.compare_status()["no_bridge"], 1)
        t = svc.status()["telemetry"]
        self.assertEqual((t["source"], t["reader"]["compare"]["no_bridge"]), ("both", 1))
        words = rs.cli_words()(t)
        self.assertIn("\n  Source    both", words)
        self.assertIn("\n  Bridge    no bridge (not built); sdk ?; frames 0; gaps 0; exits 0", words)
        self.assertIn("\n  Compare   paired 0, same 0, differ 0, missed ", words)
        svc.probe.on = False
        self.turn(svc, 3)
        lines = self.log_lines(svc, r"INFO telemetry: stream compare: ")
        self.assertEqual(len(lines), 1, lines)
        self.assertRegex(lines[0], r"paired=\d+ same=\d+ differ=0 missed=\d+ bridge_frames=0 bridge_gap=0 "
                                   r"no_bridge=1 first_s=none$")


class Spawned(rs.Instance):
    """A background instance under the fence with source sdk: its status says the source and the
    bridge, and the bridge was never started (`starts` 0) though the gate opened."""

    def test_status_names_the_source_and_the_bridge(self):
        stream = self.stream()
        rs.write_config(self.inst.data, {"telemetry": {"source": "sdk"}})
        self.spawn(stream)

        def bridge():
            st = rs.status_of(self.inst.port)
            r = ((st or {}).get("telemetry") or {}).get("reader") or {}
            return st if r.get("state") == "no bridge" else None

        self.assertTrue(h.wait_until(bridge, 40, 0.2), rs.status_of(self.inst.port))
        t = bridge()["telemetry"]
        self.assertEqual((t["source"], t["condition"], t["reader"]["reason"], t["reader"]["starts"]),
                         ("sdk", "no bridge", "not built", 0))


if __name__ == "__main__":
    unittest.main()
