"""Plan T693 stage B3b-1: force feedback in the service (dashboard/STATE.md, "Force feedback").

`service.ffb` in the message and `status.ffb`, the look's pace (every 2 s while installed, one stat of
`lock` every process_check_seconds while not, sent only on a change), the tests' fence, and
`POST /api/ffb` with the properties P1 to P7 of the stage's brief. Every instance is given a temporary
folder of its own, or none: **no test here reads or writes ffb/data/**. The writer runs the real
`python ffb/scffb.py set` on those folders (needs ffb/scffb/ to import), or a stand-in that counts.
All data is invented."""
import builtins
import json
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
from scdash import ffb, server, service
from scdash.service import Service
from test_service import Case, Clock, Mono, Probe, run_in_thread, settings

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "ffb" / "scffb.py"


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


class Counting:
    """A writer that starts no process: it counts, and answers `answer`."""

    def __init__(self, script, folder, answer="ok"):
        self.script, self.folder, self.answer, self.runs = str(script), str(folder), answer, 0

    def set(self, key, value):
        self.runs += 1
        return self.answer


class FfbCase(Case):
    def setUp(self):
        super().setUp()
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)

    def install(self):
        (self.dir / "lock").write_bytes(b"")

    def put_status(self, state="active", why="", age=1.0, **kw):
        obj = {"schema": 1, "version": "0.1.0", "written": iso(time.time() - age), "state": state, "why": why,
               "dry": False, "cap": 75, "master": 100, "settings": "ok",
               "effects": {"gear": {"on": True, "strength": 70, "playing": False, "last": None},
                           "boost": {"on": True, "strength": 70, "playing": False, "last": None}}}
        obj.update(kw)
        (self.dir / "status.json").write_text(json.dumps(obj), encoding="utf-8")

    def put_settings(self, content):
        data = content if isinstance(content, bytes) else json.dumps(content).encode("utf-8")
        (self.dir / "settings.json").write_bytes(data)

    def svc(self, give=True, mode="live", **kw):
        self.inst.write_log(h.RUN_A.read_bytes())
        svc = Service(self.inst.data, self.inst.log, settings(**kw), mode=mode, probe=Probe(False), names=lib.NAMES,
                      clock=Clock(time.time()), ffb=(self.dir, SCRIPT) if give is True else give)
        self.services.append(svc)
        svc.start_reading()
        self.drain(svc)
        return svc

    @staticmethod
    def block(svc):
        return json.loads(svc.hub.latest)["service"]["ffb"]

    @staticmethod
    def post(svc, body):
        return svc._api_ffb(types.SimpleNamespace(json=body))

    def counting(self, svc, answer="ok"):
        svc._ffb_writer = Counting(SCRIPT, self.dir, answer)
        return svc._ffb_writer

    def log_text(self, svc):
        return svc.paths.log.read_text(encoding="utf-8") if svc.paths.log.is_file() else ""


# ------------------------------------------------------------------------------- the message

class Message(FfbCase):
    def test_not_installed_is_null(self):
        self.put_status()
        svc = self.svc()
        self.assertIsNone(self.block(svc))
        self.assertEqual(svc.status()["ffb"], {"installed": False, "status": None, "state": None, "why": None,
                                               "settings": None})

    def test_installed_the_block_and_the_status(self):
        self.install()
        self.put_status(state="ready", why="not seated")
        self.put_settings({"enabled": False, "master": 80})
        svc = self.svc()
        b = self.block(svc)
        self.assertEqual((b["known"], b["word"], b["enabled"], b["master"], b["cap"], b["settings"]),
                         (True, "Not seated", False, 80, 75, "ok"))
        self.assertEqual([e["name"] for e in b["effects"]], ["gear", "boost"])
        self.assertEqual(svc.status()["ffb"], {"installed": True, "status": "fresh", "state": "ready",
                                               "why": "not seated", "settings": "ok"})

    def test_p7_the_file_gone_after_a_live_and_an_old_one(self):
        self.install()
        self.put_status()
        svc = self.svc()
        svc.mono = mono = Mono()
        svc._ffb_next = 0
        svc.tick()
        self.assertEqual(self.block(svc)["word"], "Live")
        (self.dir / "status.json").unlink()
        mono.t += 2.0
        self.drain(svc)
        self.assertEqual((self.block(svc)["known"], self.block(svc)["word"]), (False, "?"))
        self.assertEqual(svc.status()["ffb"]["status"], "missing")
        self.put_status(age=11)
        mono.t += 2.0
        self.drain(svc)
        self.assertEqual(self.block(svc)["word"], "?")
        self.assertEqual(svc.status()["ffb"]["status"], "stale")
        self.put_status(age=0)
        svc._ffb_wall = lambda: time.time() - 6.5        # the dashboard's clock 6 s behind the file's (to the second)
        mono.t += 2.0
        self.drain(svc)
        self.assertEqual(self.block(svc)["word"], "?")
        svc._ffb_wall = time.time
        mono.t += 2.0
        self.drain(svc)
        self.assertEqual(self.block(svc)["word"], "Live")

    def test_a_whole_status_that_breaks_a_rule_is_not_known_at_once(self):  # review T738, F-A
        self.install()
        self.put_status(age=0)
        svc = self.svc()
        svc.mono = mono = Mono()
        svc._ffb_next = 0
        svc.tick()
        for kw in ({"state": "paused"}, {"schema": 2}, {"written": "2026-12-13 18:00:00Z"}):
            with self.subTest(kw=kw):
                self.put_status(age=0)
                mono.t += 2.0
                self.drain(svc)
                self.assertEqual((self.block(svc)["word"], svc.status()["ffb"]["status"]), ("Live", "fresh"))
                self.put_status(age=0, **kw)                  # written whole and fresh, and not a status
                mono.t += 2.0
                self.drain(svc)
                self.assertEqual((self.block(svc)["known"], self.block(svc)["word"]), (False, "?"))
                self.assertEqual((svc.status()["ffb"]["status"], svc.status()["ffb"]["state"]), ("unreadable", None))
        self.put_status(age=0)
        mono.t += 2.0
        self.drain(svc)
        (self.dir / "status.json").write_bytes(b'{"schema": 1, "state": "act')     # a torn read: still covered
        mono.t += 2.0
        self.drain(svc)
        self.assertEqual((self.block(svc)["word"], svc.status()["ffb"]["status"]), ("Live", "fresh"))

    def test_a_why_outside_the_rule_never_reaches_status_ffb(self):  # review T738, M36
        self.install()
        self.put_status(state="ready", why="not seated")
        svc = self.svc()
        svc.mono = mono = Mono()
        svc._ffb_next = 0
        svc.tick()
        self.assertEqual(svc.status()["ffb"]["why"], "not seated")
        for why in ("QQmarkQQ <b>", "qqmarkqq" * 5, 5, ["qqmarkqq"]):
            with self.subTest(why=why):
                self.put_status(state="ready", why=why)
                mono.t += 2.0
                self.drain(svc)
                look = svc.status()["ffb"]
                self.assertEqual((look["status"], look["state"], look["why"]), ("fresh", "ready", None))
                self.assertEqual(self.block(svc)["word"], "?")
                self.assertNotIn("markqq", json.dumps(svc.status()).lower())
                self.assertNotIn("markqq", svc.hub.latest.lower())

    def test_the_pace_every_2_s_installed_and_the_check_interval_not(self):
        self.install()
        self.put_status()
        self.put_settings({"master": 80})
        svc = self.svc(process_check_seconds=7.0)
        svc.mono = mono = Mono()
        svc._ffb_next = 0
        svc.tick()
        self.assertEqual(self.block(svc)["master"], 80)
        self.put_settings({"master": 30})
        mono.t += 1.0
        self.assertLessEqual(svc._next_wait(), 1.0 + 1e-9, "the loop wakes for the look")
        self.drain(svc)
        self.assertEqual(self.block(svc)["master"], 80, "not before 2 s")
        mono.t += 1.0
        self.drain(svc)
        self.assertEqual(self.block(svc)["master"], 30)
        (self.dir / "lock").unlink()
        mono.t += 2.0
        self.drain(svc)
        self.assertIsNone(self.block(svc))
        self.install()
        mono.t += 2.0
        self.drain(svc)
        self.assertIsNone(self.block(svc), "not installed: looked at every process_check_seconds")
        mono.t += 5.0
        self.drain(svc)
        self.assertEqual(self.block(svc)["master"], 30)

    def test_sent_only_when_a_word_or_a_value_changes(self):
        self.install()
        self.put_status(age=3)
        svc = self.svc()
        svc.mono = mono = Mono()
        svc._ffb_next = 0
        self.drain(svc)
        sent = svc.publishes
        for age in (2, 1, 0):
            self.put_status(age=age)                    # a newer `written`, nothing else
            mono.t += 2.0
            self.drain(svc)
        self.assertEqual(svc.publishes, sent)
        self.put_status(state="idle")
        mono.t += 2.0
        self.drain(svc)
        self.assertEqual(svc.publishes, sent + 1)
        self.assertEqual(self.block(svc)["word"], "No game")

    def test_a_look_begun_before_a_change_is_dropped(self):
        self.install()
        self.put_status()
        self.put_settings({"master": 80})
        svc = self.svc()
        svc.mono = mono = Mono()
        svc._ffb_next = 0
        svc.tick()
        real = svc._ffb_read

        def racing():
            got = real()
            svc._ffb_gen += 1                           # a change from the page landed meanwhile
            return got
        self.put_settings({"master": 30})
        mono.t += 2.0
        with mock.patch.object(svc, "_ffb_read", racing):
            self.assertFalse(svc._refresh_ffb())
        self.assertEqual(svc._ffb_block["master"], 80)


class Fence(FfbCase):
    def test_no_folder_under_the_fence(self):
        self.assertTrue(os.environ.get(service.GAME_FENCE_ENV))
        env = {k: v for k, v in os.environ.items() if k != ffb.TEST_ENV}
        with mock.patch.dict(os.environ, env, clear=True):
            svc = self.svc(give=None)
        self.assertIsNone(svc._ffb_folder)
        self.assertIsNone(svc._ffb_writer)
        self.assertIsNone(self.block(svc))
        self.assertEqual(self.post(svc, {"key": "enabled", "value": "off"}),
                         (409, {"error": ffb.NOT_INSTALLED_ERROR}))

    def test_the_folder_a_test_names(self):
        self.install()
        self.put_status()
        with mock.patch.dict(os.environ, {ffb.TEST_ENV: str(self.dir)}):
            svc = self.svc(give=None)
        self.assertEqual(svc._ffb_folder, self.dir)
        self.assertEqual(Path(svc._ffb_writer.script), SCRIPT)
        self.assertEqual(self.block(svc)["word"], "Live")

    def test_a_replay_has_none(self):
        self.install()
        self.put_status()
        svc = self.svc(mode="replay")
        self.assertIsNone(svc._ffb_folder)
        self.assertIsNone(self.block(svc))
        self.assertEqual(self.post(svc, {"key": "enabled", "value": "off"}), (409, {"error": ffb.REPLAY_ERROR}))


# ------------------------------------------------------------------------------- the change

class Change(FfbCase):
    def setUp(self):
        super().setUp()
        self.install()
        self.put_status()

    def test_ok_writes_through_set_and_answers_the_new_block(self):
        svc = self.svc()
        st, answer = self.post(svc, {"key": "master", "value": 40})
        self.assertEqual((st, answer["ok"], answer["ffb"]["master"]), (200, True, 40))
        self.assertEqual(json.loads((self.dir / "settings.json").read_text(encoding="utf-8"))["master"], 40)
        self.assertEqual(self.block(svc)["master"], 40, "the message that follows carries it")
        st, answer = self.post(svc, {"key": "gear.on", "value": "off"})
        self.assertEqual(st, 200)
        self.assertEqual([e["on"] for e in answer["ffb"]["effects"]], [False, True])
        st, answer = self.post(svc, {"key": "enabled", "value": "off"})
        self.assertIs(answer["ffb"]["enabled"], False)
        self.assertIn("force feedback: master set to 40: ok", self.log_text(svc))

    def test_p2_bad_keys_and_values_start_no_process(self):
        svc = self.svc()
        w = self.counting(svc)
        bad = [("stream_port", 1), ("cap", 50), ("schema", 1), ("--data", "x"), ("../x.on", "on"), ("Boost.on", "on"),
               ("boost.on ", "on"), ("master", 101), ("master", -1), ("master", 80.5), ("master", True),
               ("master", "80"), ("enabled", True), ("enabled", "true")]
        for key, value in bad:
            with self.subTest(key=key, value=value):
                self.assertEqual(self.post(svc, {"key": key, "value": value})[0], 400)
        self.assertEqual(w.runs, 0)

    def test_an_effect_must_be_one_the_block_lists(self):
        svc = self.svc()
        w = self.counting(svc)
        st, answer = self.post(svc, {"key": "thrust.on", "value": "off"})
        self.assertEqual(st, 400)
        self.assertIn("thrust", answer["error"])
        self.assertEqual(w.runs, 0)
        self.assertEqual(self.post(svc, {"key": "boost.strength", "value": 5})[0], 200)
        self.assertEqual(w.runs, 1)

    def test_p3_the_script_and_folder_are_the_services(self):
        svc = self.svc()
        before = (svc._ffb_writer.script, svc._ffb_writer.folder)
        for extra in ({"data": "x"}, {"script": "x"}, {"folder": str(ROOT)}):
            body = dict({"key": "enabled", "value": "off"}, **extra)
            self.assertEqual(self.post(svc, body)[0], 400)
        self.assertEqual(self.post(svc, {"key": "enabled"})[0], 400)
        self.assertEqual(self.post(svc, ["enabled", "off"])[0], 400)
        self.assertEqual((svc._ffb_writer.script, svc._ffb_writer.folder), before)
        self.assertEqual(before, (str(SCRIPT), str(self.dir)))

    def test_p4_the_dashboard_writes_nothing_there_and_never_opens_lock(self):
        self.put_settings({"master": 80})
        svc = self.svc()
        svc.mono = mono = Mono()
        svc._ffb_next = 0

        def listing():
            return sorted((p.name, p.read_bytes() if p.is_file() else None) for p in self.dir.iterdir())
        before = listing()
        opened = []
        real_open, real_os_open, real_shared = builtins.open, os.open, ffb.winutil.open_shared

        def spy(fn):
            def call(path, *a, **kw):
                opened.append(str(path))
                return fn(path, *a, **kw)
            return call
        with mock.patch.object(builtins, "open", spy(real_open)), mock.patch.object(os, "open", spy(real_os_open)), \
                mock.patch.object(ffb.winutil, "open_shared", spy(real_shared)):
            for _ in range(3):
                mono.t += 2.0
                self.drain(svc)
            self.assertEqual(self.post(svc, {"key": "nope.on", "value": "on"})[0], 400)
            self.assertEqual(self.post(svc, {"key": "master", "value": 101})[0], 400)
        self.assertEqual(listing(), before)
        self.assertTrue(any(p.endswith("status.json") for p in opened), "the spy saw the reads")
        self.assertFalse([p for p in opened if Path(p).name == "lock" and Path(p).parent == self.dir])

    def test_p5_an_invalid_settings_file_is_never_replaced(self):
        self.put_settings(b"{not json")
        self.put_status(state="off", why="settings", settings="invalid")
        svc = self.svc()
        b = self.block(svc)
        self.assertEqual((b["settings"], b["enabled"], b["word"]), ("invalid", None, "Bad settings"))
        for body in ({"key": "enabled", "value": "on"}, {"key": "gear.strength", "value": 50}):
            self.assertEqual(self.post(svc, body), (409, {"error": ffb.INVALID_ERROR}))
        self.assertEqual((self.dir / "settings.json").read_bytes(), b"{not json")
        w = self.counting(svc)
        self.post(svc, {"key": "enabled", "value": "on"})
        self.assertEqual(w.runs, 0, "refused before any run")

    def test_not_installed_is_409(self):
        svc = self.svc()
        (self.dir / "lock").unlink()
        self.assertEqual(self.post(svc, {"key": "enabled", "value": "off"}), (409, {"error": ffb.NOT_INSTALLED_ERROR}))
        self.assertFalse((self.dir / "settings.json").exists())

    def test_exit_2_an_effect_the_service_does_not_take(self):
        self.put_status(effects={"hull_groan_zz": {"on": True, "strength": 70}})
        svc = self.svc()
        self.assertEqual(self.post(svc, {"key": "hull_groan_zz.on", "value": "off"}),
                         (409, {"error": ffb.REFUSED_ERROR}))

    def stand_in(self, body):
        script = self.dir / "standin.py"
        script.write_text("import sys, pathlib\n" + body, encoding="utf-8")
        return script

    def test_exit_1_the_file_broken_meanwhile_is_409_else_503(self):
        svc = self.svc()
        breaker = self.stand_in("pathlib.Path(sys.argv[3], 'settings.json').write_bytes(b'{broken')\nsys.exit(1)\n")
        svc._ffb_writer = ffb.Writer(breaker, self.dir)
        self.assertEqual(self.post(svc, {"key": "enabled", "value": "off"}), (409, {"error": ffb.INVALID_ERROR}))
        (self.dir / "settings.json").unlink()
        svc._ffb_writer = ffb.Writer(self.stand_in("sys.exit(1)\n"), self.dir)
        self.assertEqual(self.post(svc, {"key": "enabled", "value": "off"}), (503, {"error": ffb.FAILED_ERROR}))
        self.counting(svc, "failed")
        self.assertEqual(self.post(svc, {"key": "enabled", "value": "off"}), (503, {"error": ffb.FAILED_ERROR}))


class OverHttp(FfbCase):
    """P1: only POST /api/ffb behind CHANGE changes a setting."""

    def test_p1_the_guard(self):
        self.install()
        self.put_status()
        self.put_settings({"master": 80})
        self.inst.write_log(h.RUN_A.read_bytes())
        svc = Service(self.inst.data, self.inst.log, settings(port=self.inst.port), probe=Probe(False),
                      names=lib.NAMES, clock=Clock(time.time()), ffb=(self.dir, SCRIPT))
        t, _ = run_in_thread(svc)

        def stop():
            svc.request_stop()
            t.join(30)
        self.addCleanup(stop)

        def up():
            try:
                return service.http_call(svc.port, "GET", "/api/health")[0] == 200 and svc._first_read_done
            except (service.NotListening, OSError):
                return False
        self.assertTrue(h.wait_until(up, 15), "the instance did not come up")
        good = {"Origin": "http://127.0.0.1:%d" % svc.port, "Sec-Fetch-Site": "same-origin",
                "Content-Type": "application/json", server.TOKEN_HEADER: svc.token}
        before = (self.dir / "settings.json").read_bytes()
        body = {"key": "master", "value": 40}
        no_token = {k: v for k, v in good.items() if k != server.TOKEN_HEADER}
        for hdr in (no_token, dict(good, **{server.TOKEN_HEADER: "wrong"}), dict(good, Origin="http://evil.example")):
            self.assertEqual(h.request(svc.port, "POST", "/api/ffb", hdr, body)[0], 403)
        self.assertEqual(h.request(svc.port, "GET", "/api/ffb", {server.TOKEN_HEADER: svc.token,
                                                                  "Sec-Fetch-Site": "same-origin"})[0], 405)
        self.assertEqual((self.dir / "settings.json").read_bytes(), before)
        st, _, out = h.request(svc.port, "POST", "/api/ffb", good, body)
        self.assertEqual((st, json.loads(out)["ffb"]["master"]), (200, 40))
        self.assertEqual(json.loads((self.dir / "settings.json").read_text(encoding="utf-8"))["master"], 40)


if __name__ == "__main__":
    unittest.main()
