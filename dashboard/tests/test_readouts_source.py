"""The dashboard's one reader of the game's telemetry stream, CIG's bridge (plan T1009; our own
reader and the setting that chose between them left at stage S7): `readouts.Readouts` and the
service's `_ro_*` parts.

What is held here:
- A `Readouts` makes one `telemetry_sdk.SdkReader`; the game's side is the switches alone
  (`telemetry_auth.read_switches`), with nothing of the passphrase (R-P7).
- The service: `no bridge` is a condition (R-P9: the model None, no fallback); `capture` gives each start
  of the bridge a file of its own under `<data>/telemetry/capture/`; a wrong `capture` is refused with
  fixed words, and an old file's `source`, whatever it says, is not; switches that are not known raise
  no caution; the second way in (the lead's ruling of Dec 18) opens with no announcement when the
  switches are on and the bridge is built, and stays shut when Game Telemetry is off or the bridge is
  not built.
- The tests' fence: the reader the service makes can start no program but the test's own, even with a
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

from scdash import config, readouts as ro, service, telemetry_auth, telemetry_sdk as sdk

CANARY = "Invented-Canary-Passphrase-S4a"
SWITCHES_ON = "server.game.telemetry.enabled = 1\ngrpc.client.server.port = %d\n"
BRIDGE_PORT = 47923                          # invented; nothing listens there


class Made(ts.Base):
    """What a Readouts makes (never started: no process here)."""

    def make(self, **kw):
        return ro.Readouts(live_dir=self.live, bridge=dict({"program": self.dir / "no-such-bridge.exe"}, **kw))

    def test_one_sdk_reader_and_the_switches_only(self):
        (self.live / "user.cfg").write_text(SWITCHES_ON % BRIDGE_PORT + "server.game.telemetry.passphrase = %s\n"
                                            % CANARY, encoding="utf-8")
        real = sdk.SdkReader
        with mock.patch.object(telemetry_auth, "read_switches", wraps=telemetry_auth.read_switches) as switches, \
                mock.patch.object(sdk, "SdkReader", side_effect=real) as made:
            r = self.make()
            side = r.game_side()
        self.assertEqual((made.call_count, switches.call_count), (1, 1))
        self.assertIsInstance(r._reader, real)
        self.assertEqual(set(side), rs.SIDE_KEYS)
        self.assertEqual((side["enabled"], side["port"], side["built"]), (True, BRIDGE_PORT, False))
        self.assertNotIn(CANARY, repr(side))
        st = r.status()
        self.assertEqual(st["telemetry_source"], "sdk")
        self.assertEqual(st["bridge"]["state"], "stopped")
        self.assertNotIn("compare", st)

    def test_bridge_built_follows_check_program(self):
        r = self.make(program=self.program, build=self.build, manifest=self.manifest)
        self.assertIs(r.bridge_built(), True)
        self.write_build(sha="0" * 64)
        self.assertIs(r.bridge_built(), False, "build.json changed: checked again")

    def test_bridge_built_keeps_a_pass_and_never_a_failure(self):
        """Review T1057 F2: the files stand as they were, and the first check met a locked program."""
        r = self.make(program=self.program, build=self.build, manifest=self.manifest)
        with mock.patch.object(sdk, "check_program", side_effect=[sdk.REASON_NOT_BUILT, None]) as check:
            self.assertEqual([r.bridge_built() for _ in range(4)], [False, True, True, True])
        self.assertEqual(check.call_count, 2)


class SourceService(rs.RoCase):
    """The service over the bridge (in this process; nothing started unless a test says so)."""

    def svc(self, readouts=None, log=None, running=True, **block):
        self.inst.write_log(log if log is not None else rs.announced(rs.PORT_A, rs.RUN_A[:20000]))
        tel = dict({"enabled": True}, **block)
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

    def test_no_bridge_is_said_with_no_fallback_and_no_passphrase_read(self):
        # R-P7 and R-P9 over whole service turns.
        (self.inst.dir / "user.cfg").write_text("server.game.telemetry.passphrase = %s\n" % CANARY, encoding="utf-8")
        spawned = []

        def spy(reader, *a):
            spawned.append(a)
            raise OSError("refused by the test")

        with mock.patch.object(sdk.SdkReader, "_spawn", spy):
            svc = self.svc()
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
        svc.readouts._reader.say("not held (invented)")        # what the reader says goes to the service's log (T1060)
        self.assertEqual(len(self.log_lines(svc, r"WARNING telemetry: not held \(invented\)")), 1)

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
            svc = self.svc(capture=True)
            reader = svc.readouts._reader
            self.assertEqual(Path(reader.program).name, service.FENCED_BRIDGE)
            self.assertFalse(Path(reader.program).exists())
            svc._start_readouts()
            self.addCleanup(lambda: (svc.readouts.stop(), svc.readouts.join(8)))
            self.assertTrue(self.turn_until(svc, lambda: reader.status()["state"] == "no bridge"), reader.status())
            time.sleep(0.3)
        self.assertEqual((starts, reader.status()["starts"]), ([], 0))

    def test_capture_gives_each_start_a_file_of_its_own_under_the_data_folder(self):
        """The bridge creates its capture anew, over a file that is there: with one name for the service's
        whole run, each launch of the game wrote over the last capture (found by T1044 on Dec 19, 2026)."""
        svc = self.svc(capture=True)
        reader = svc.readouts._reader

        def capture():
            args = reader._args(BRIDGE_PORT)
            self.assertEqual(args[args.index("--capture-max-bytes") + 1], str(sdk.CAPTURE_MAX))
            return Path(args[args.index("--capture") + 1])

        with mock.patch.object(service.time, "strftime", return_value="20261219-143000") as stamp:
            first = capture()
            self.assertEqual(first, svc.paths.telemetry / "capture" / "20261219-143000.sctlm")
            self.assertTrue(first.parent.is_dir(), "the service makes the folder")
            first.write_bytes(b"the first launch")
            again = capture()                                     # a start within the same second
            self.assertEqual(again.name, "20261219-143000-2.sctlm")
            again.write_bytes(b"")
            self.assertEqual(capture().name, "20261219-143000-3.sctlm")
            stamp.return_value = "20261219-160000"
            self.assertEqual(capture().name, "20261219-160000.sctlm")
            self.assertIsInstance(stamp.call_args[0][1], time.struct_time, "a UTC time")
        self.assertEqual(first.read_bytes(), b"the first launch")
        self.assertRegex(capture().name, r"^\d{8}-\d{6}\.sctlm$")
        plain = self.svc()
        self.assertNotIn("--capture", plain.readouts._reader._args(BRIDGE_PORT), "capture false: none")
        with mock.patch.object(svc, "_linked", return_value=True):
            self.assertNotIn("--capture", reader._args(BRIDGE_PORT), "nothing through a junction")
        with mock.patch.object(svc, "_linked", side_effect=OSError("gone")):
            self.assertNotIn("--capture", reader._args(BRIDGE_PORT), "no capture rather than no stream")

    def test_a_wrong_capture_is_refused_with_fixed_words(self):
        for i, value in enumerate(("yes", None, 1)):
            d = self.inst.dir / ("refused-%d" % i)
            rs.write_config(d, {"telemetry": {"enabled": True, "capture": value}})
            s, notes = config.load_settings(d)
            self.assertEqual(s["telemetry"], {"enabled": False, "refused": "telemetry.capture in config.json is not true "
                                                                           "or false; a wrong value means off"}, value)
            self.assertEqual(notes, [])
        self.assertIs(config.telemetry_capture({}), False)
        self.assertEqual(config.DEFAULTS["telemetry"], {"enabled": True, "capture": False, "texts": True})

    def test_an_old_files_source_is_accepted_with_any_value_and_ignored(self):
        """`telemetry.source` chose the reader until stage S7; the files that still have it must load, not
        turn the stream off."""
        for i, value in enumerate(("own", "both", "sdk", "SDK", "", 1, None, True, ["own"], {"x": 1})):
            with self.subTest(value=value):
                d = self.inst.dir / ("source-%d" % i)
                rs.write_config(d, {"telemetry": {"source": value, "capture": True}})
                s, notes = config.load_settings(d)
                self.assertEqual((s["telemetry"], notes), ({"enabled": True, "capture": True}, []))
        svc = self.svc(source="own")                              # the block as an older service handed it on
        self.assertIsInstance(svc.readouts._reader, sdk.SdkReader)
        self.assertEqual((svc.status()["telemetry"]["enabled"], svc.status()["telemetry"]["source"]), (True, "sdk"))

    def test_switches_not_known_raise_no_caution(self):
        st = rs.Sided(rs.side(enabled=True), gated=True)          # external and triggers None
        svc = self.svc(readouts=st, log=rs.RUN_A[:20000])
        for _ in range(3):
            self.turn(svc)
        side = svc.status()["telemetry"]["game_side"]
        self.assertEqual((side["external"], side["triggers"]), (None, None))
        self.assertEqual(self.log_lines(svc, r"caution"), [])

    # -- the bridge's second way in (the lead's ruling, Dec 18) --------------------------------

    def test_the_texts_setting_reaches_the_reader(self):
        """Stage B2: the service hands `telemetry.texts` to the `Readouts` it makes (B1's gap)."""
        for block, want in (({}, True), ({"texts": True}, True), ({"texts": False}, False)):
            with self.subTest(block=block):
                self.assertIs(self.svc(**block).readouts.texts, want)

    def sdk_readouts(self, built=True, enabled="1"):
        folder = self.inst.dir / ("bridge-%s-%s" % (built, enabled))
        folder.mkdir()
        program = folder / "scbridge.exe"
        program.write_bytes(b"invented bridge bytes")
        manifest = folder / "sdk_manifest.json"
        manifest.write_text(json.dumps({"sdk": {"commit": ts.COMMIT}}), encoding="utf-8")
        sha = hashlib.sha256(program.read_bytes()).hexdigest() if built else "0" * 64
        (folder / "build.json").write_text(json.dumps({"sdk_commit": ts.COMMIT, "sha256": sha}), encoding="utf-8")
        (self.inst.dir / "user.cfg").write_text("server.game.telemetry.enabled = %s\ngrpc.client.server.port = %d\n"
                                                % (enabled, BRIDGE_PORT), encoding="utf-8")
        return ro.Readouts(live_dir=self.inst.dir, bridge={"program": program, "manifest": manifest,
                                                           "popen": mock.Mock(side_effect=AssertionError("started"))})

    def gate_after_turns(self, readouts):
        svc = self.svc(readouts=readouts, log=rs.RUN_A[:20000])      # no announcement
        self.turn(svc, 2)
        return svc, svc._ro_gate()

    def test_the_gate_opens_with_no_announcement_when_the_switches_are_on_and_the_bridge_is_built(self):
        svc, gate = self.gate_after_turns(self.sdk_readouts())
        self.assertEqual(gate, (True, BRIDGE_PORT, "open"))
        self.assertEqual(svc.readouts.allowed(), True)

    def test_the_gate_takes_the_default_port_when_the_switches_name_none(self):
        r = self.sdk_readouts()
        (self.inst.dir / "user.cfg").write_text("server.game.telemetry.enabled = 1\n", encoding="utf-8")
        _, gate = self.gate_after_turns(r)
        self.assertEqual(gate, (True, service.READOUTS_DEFAULT_PORT, "open"))

    def test_the_gate_stays_shut_when_telemetry_is_off_or_the_bridge_is_not_built(self):
        _, gate = self.gate_after_turns(self.sdk_readouts(enabled="0"))
        self.assertEqual(gate, (False, None, "off in game"))
        svc, gate = self.gate_after_turns(self.sdk_readouts(built=False))
        self.assertEqual(gate, (False, None, "not announced"))
        self.assertEqual(svc.status()["telemetry"]["detail"], "CIG's bridge is not built")


class Spawned(rs.Instance):
    """A background instance under the fence, with no bridge where it looks and an old config.json that
    still names the old reader: it runs, its status says the source and the bridge, and no bridge was
    started (`starts` 0) though the gate opened."""

    def test_status_names_the_source_and_the_bridge(self):
        stream = self.stream()
        stream.bridge.program.unlink()
        rs.write_config(self.inst.data, {"telemetry": {"source": "own"}})
        self.spawn(stream)

        def bridge():
            st = rs.status_of(self.inst.port)
            r = ((st or {}).get("telemetry") or {}).get("reader") or {}
            return st if r.get("state") == "no bridge" else None

        self.assertTrue(h.wait_until(bridge, 40, 0.2), rs.status_of(self.inst.port))
        t = bridge()["telemetry"]
        self.assertEqual((t["source"], t["condition"], t["reader"]["reason"], t["reader"]["starts"]),
                         ("sdk", "no bridge", "not built", 0))
        self.assertEqual(stream.starts, [])


if __name__ == "__main__":
    unittest.main()
