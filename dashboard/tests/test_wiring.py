"""Stage 3 in the service (dashboard/STATE.md, "The
message and the endpoints"): the board built from the state, the plan and the user block, sent
beside the stage 2 parts; the four changing routes; the user block across restarts and a
state.json read late; plan.json picked up; the board rebuilt at next_change_ms and not before;
unmapped contracts recorded; nothing half-read sent while catching up; and the two faults in the
service's own log.

Every test has its own data folder, log and port; none touches dashboard/data/ or the real log."""
import json
import logging
import os
import random
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import types
import unittest
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
from scdash import config, server, service, theme
from scdash.service import Service
from test_service import Case, Clock, Mono, Probe, answers, run_in_thread, settings
from test_server import Stream

RUN_A = h.RUN_A.read_bytes()
MINING_CUT = RUN_A[:10756]          # in the Golem's pilot seat: the "ship" rule, context ship:<id>
TRAVEL_CUT = RUN_A[:12989]          # a quantum target chosen at offset 10756: the "travel" rule
PLAN_EXAMPLE = lib.DASHBOARD / "plan.example.json"
# the settings judged alone, off with the reason when the file cannot be used (config.load_settings)
ALONE = ("telemetry", "rig_input", "record", "frames", "stats", "trade", "alerts")


class Req:
    """What a route handler gets, for calling one directly."""

    def __init__(self, body):
        self.json = body


def board(svc):
    return json.loads(svc.hub.latest)["board"]


class WiringCase(Case):
    def setUp(self):
        super().setUp()
        self._holds = []                               # each file hold's let_go (ThemeHeld.hold), run in tearDown

    def tearDown(self):
        """Let every file hold go before the folder is removed (Case.tearDown). A cleanup registered
        with addCleanup runs after tearDown: when a test failed while holding config.json, tearDown
        could not remove the folder (it stayed in %TEMP%) and failed as well, so the failure was
        reported twice (T034's confirming run; T141). SettingsEndpoint borrows ThemeHeld.hold, so
        this lives here."""
        try:
            for let_go in self._holds:
                let_go()
        finally:
            super().tearDown()

    def make(self, running=True, names=lib.NAMES, clock=None, **kw):
        svc = Service(self.inst.data, self.inst.log, settings(**kw), probe=Probe(running), names=names,
                      clock=clock or Clock(time.time()))
        self.services.append(svc)
        return svc

    def started(self, data, running=True, **kw):
        self.inst.write_log(data)
        svc = self.make(running=running, **kw)
        svc.start_reading()
        self.drain(svc)
        return svc

    def saved_user(self):
        return (service.read_json(self.inst.data / "state.json") or {}).get("user")


# ---------------------------------------------------------------------------- the message

class Message(WiringCase):
    def test_the_board_goes_out_beside_the_stage_2_parts(self):
        svc = self.started(RUN_A, running=False)
        msg = json.loads(svc.hub.latest)
        self.assertEqual(sorted(msg), ["board", "clock", "flags", "hands", "service", "state"])   # hands: stage K4
        b = msg["board"]
        self.assertEqual(b["schema"], 1)
        self.assertEqual(b["view"]["name"], "idle")
        self.assertEqual(b["view"]["rule"], "no_game")
        self.assertEqual(b["problems"], [])
        self.assertFalse(b["plan"]["loaded"])
        self.assertIsNone(b["plan"]["notice"])                 # T1210: said by `status` (Status, below), not on the page
        self.assertIsInstance(b["next_change_ms"], int)
        self.assertEqual(svc.board_builds, 1)
        self.assertEqual(json.loads(svc.hub.latest)["state"]["alerts"], [], "the state's own slots stay empty")

    def test_the_board_is_not_built_every_turn(self):
        svc = self.started(RUN_A, running=True)
        builds = svc.board_builds
        for _ in range(5):
            svc.tick()
        self.assertEqual(svc.board_builds, builds, "no input changed and no moment reached")
        self.inst.write_log(b"<2026-11-26T23:59:00.000Z> [Notice] nothing an event is made of\n", "ab")
        svc.tick()
        self.assertEqual(svc.board_builds, builds, "bytes read that make no event change nothing")

    def test_a_board_that_raises_does_not_end_the_service(self):
        self.inst.write_log(RUN_A)
        svc = self.make(running=False)
        with mock.patch.object(service.boardlib, "build", side_effect=RuntimeError("broken board")):
            svc.start_reading()
            b = board(svc)
            self.assertEqual(b["problems"], ["service: RuntimeError"])
            self.assertEqual(b["view"]["rule"], "error")
            for _ in range(3):
                svc.tick()
        self.assertGreaterEqual(svc.errors, 1)
        svc._board_next_ms = 0                          # the minute's retry, now
        svc.tick()
        self.assertEqual(board(svc)["problems"], [], "built again once it works")
        log = svc.paths.log.read_text(encoding="utf-8")
        self.assertEqual(log.count("error in building the board"), 1)

    def test_problems_are_logged_once_per_distinct_set(self):
        svc = self.started(RUN_A, running=False)
        calls = {"n": 0}
        real = service.boardlib.build

        def flaky(*a, **kw):
            calls["n"] += 1
            p = real(*a, **kw)
            p["problems"] = ["model: KeyError"] if calls["n"] % 2 else ["strip: ValueError", "model: KeyError"]
            return p
        with mock.patch.object(service.boardlib, "build", side_effect=flaky):
            for _ in range(6):
                svc._board_next_ms = 0
                svc.tick()
        log = svc.paths.log.read_text(encoding="utf-8")
        self.assertEqual(log.count("the board left parts out"), 2, "two distinct sets, each once")


# ---------------------------------------------------------------------------- the changing routes

class Endpoints(WiringCase):
    """Each changing route is behind the CHANGE guard: refused without the token, with a foreign
    Host, with a foreign Origin, with a bad body; accepted otherwise."""

    ROUTES = (("/api/view", {"view": "mining"}), ("/api/view/live", {}),
              ("/api/timers/add", {"label": "Tea", "minutes": 5}),
              ("/api/timers/remove", {"id": "quick:q1"}),
              ("/api/settings", {"key": "theme.appearance", "value": "dark"}))    # settings stage S3
    BAD = {"/api/settings": [{"key": "theme.appearance"}, {"key": "x", "value": "dark"}, {"key": "theme.base", "value": [0, 0, 255]},
                             {"key": "theme.appearance", "value": "dark", "x": 1}, {"key": "page.orientation", "value": "up"}],
"/api/view": [{"view": "nope"}, {"view": 3}, {}, {"view": "mining", "extra": 1}, {"view": "MINING"},
                         {"view": "live"}],
                         # `crafting` was refused here from stage FW6 until stage AC3 part V drew it
                         # (`contracts` until stage TR2): both are accepted now
           "/api/view/live": [{"view": "now"}, {"x": None}],
           "/api/timers/add": [{"label": "Tea"}, {"minutes": 5}, {"label": "", "minutes": 5},
                               {"label": " ", "minutes": 5}, {"label": "x" * 61, "minutes": 5},
                               {"label": "Tea", "minutes": 0.1}, {"label": "Tea", "minutes": 1441},
                               {"label": "Tea", "minutes": "5"}, {"label": "Tea", "minutes": True},
                               {"label": 5, "minutes": 5}, {"label": "Tea", "minutes": 5, "id": "x"}],
           "/api/timers/remove": [{"id": "q1"}, {"id": "plan:t1"}, {"id": "quick:"}, {"id": "quick:" + "a" * 60},
                                  {"id": "quick:a b"}, {"id": 1}, {}]}

    def post(self, port, path, body, token, host=None, origin=None, ctype="application/json"):
        hdr = {"Content-Type": ctype, server.TOKEN_HEADER: token,
               "Origin": origin or "http://127.0.0.1:%d" % port}
        hdr = {k: v for k, v in hdr.items() if v is not None}
        return h.request(port, "POST", path, hdr, body, host=host)

    def test_the_guard_on_every_changing_route(self):
        self.inst.write_log(RUN_A)
        svc = self.make(running=False)
        t, out = run_in_thread(svc)
        try:
            run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
            port, token = run["port"], run["token"]
            self.assertTrue(h.wait_until(lambda: answers(port), 5))
            before = json.dumps(svc.user_data)
            for path, body in self.ROUTES:
                for tok in ("", "wrong", token + "x"):
                    self.assertEqual(self.post(port, path, body, tok)[0], 403, (path, tok))
                self.assertEqual(h.request(port, "POST", path, {"Content-Type": "application/json",
                                                               "Origin": "http://127.0.0.1:%d" % port}, body)[0], 403)
                self.assertEqual(self.post(port, path, body, token, host="evil.example:%d" % port)[0], 403, path)
                for origin in ("http://evil.example", "null", "http://127.0.0.1:%d" % (port + 1)):
                    self.assertEqual(self.post(port, path, body, token, origin=origin)[0], 403, (path, origin))
                self.assertEqual(self.post(port, path, body, token, ctype="text/plain")[0], 415, path)
                self.assertEqual(self.post(port, path, b"not json", token)[0], 400, path)
                self.assertEqual(self.post(port, path, b"[1]", token)[0], 400, path)
                for bad in self.BAD[path]:
                    status, _, raw = self.post(port, path, bad, token)
                    self.assertEqual(status, 400, (path, bad))
                    self.assertIn("error", json.loads(raw))
                self.assertEqual(h.request(port, "GET", path)[0], 405, path)
                self.assertEqual(self.post(port, path + "?token=" + token, body, "")[0], 403, "no token in a URL")
            self.assertEqual(json.dumps(svc.user_data), before, "nothing refused changed anything")
            # and each is accepted when everything is right
            status, _, raw = self.post(port, "/api/view", {"view": "reference"}, token)
            self.assertEqual(status, 200, raw)
            self.assertEqual(json.loads(raw)["view"], {"name": "reference", "auto": "idle", "picked": True})
            self.assertEqual(board(svc)["view"]["name"], "reference", "the next message has it")
            # Since stage TR2: the hand-view route takes `contracts`, as committed
            status, _, raw = self.post(port, "/api/view", {"view": "contracts"}, token)
            self.assertEqual(status, 200, raw)
            self.assertEqual(json.loads(raw)["view"], {"name": "contracts", "auto": "idle", "picked": True})
            self.assertEqual(board(svc)["view"]["name"], "contracts", "the next message has it")
            # Since stage AC3 part V: and `crafting`, which the route refused until then
            status, _, raw = self.post(port, "/api/view", {"view": "crafting"}, token)
            self.assertEqual(status, 200, raw)
            self.assertEqual(json.loads(raw)["view"], {"name": "crafting", "auto": "idle", "picked": True})
            self.assertEqual(board(svc)["view"]["name"], "crafting", "the next message has it")
            self.assertEqual(board(svc)["model"]["view"], "crafting", "and the view's model")
            status, _, raw = self.post(port, "/api/timers/add", {"label": "Tea", "minutes": 5}, token)
            self.assertEqual(status, 200, raw)
            tid = json.loads(raw)["timer"]["id"]
            self.assertTrue(tid.startswith("quick:q"))
            self.assertIn(tid, [x["id"] for x in board(svc)["timers"]])
            status, _, raw = self.post(port, "/api/timers/remove", {"id": tid}, token)
            self.assertEqual((status, json.loads(raw)["removed"]), (200, True))
            self.assertNotIn(tid, [x["id"] for x in board(svc)["timers"]])
            status, _, raw = self.post(port, "/api/timers/remove", {"id": tid}, token)
            self.assertEqual((status, json.loads(raw)["removed"]), (200, False), "removing twice is no error")
            status, _, raw = self.post(port, "/api/view/live", {}, token)
            self.assertEqual(status, 200, raw)
            self.assertEqual(json.loads(raw)["view"]["picked"], False)
            self.assertEqual(board(svc)["view"]["name"], "idle")
            self.assertNotIn("view", self.saved_user(), "saved at once, not 10 s later")
        finally:
            svc.request_stop()
            t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)

    def test_a_change_wakes_the_loop_and_the_page_gets_it(self):
        """The loop sleeps ~10 s with no game; a change is sent at once, not on its next turn."""
        self.inst.write_log(RUN_A)
        svc = self.make(running=False, process_check_seconds=10.0)
        t, out = run_in_thread(svc)
        try:
            run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
            self.assertTrue(h.wait_until(lambda: answers(run["port"]), 5))
            t0 = time.monotonic()
            status, _, _ = self.post(run["port"], "/api/view", {"view": "selling"}, run["token"])
            self.assertEqual(status, 200)
            st = answers(run["port"])
            self.assertEqual(st["board"]["view"]["name"], "selling")
            self.assertLess(time.monotonic() - t0, 2.0)
        finally:
            svc.request_stop()
            t.join(15)


# ---------------------------------------------------------------------------- picks

class Picks(WiringCase):
    def test_a_pick_survives_a_restart(self):
        svc = self.started(MINING_CUT)
        self.assertEqual(board(svc)["view"]["name"], "mining")
        status, answer = svc._api_view(Req({"view": "refinery"}))
        self.assertEqual(status, 200, answer)
        self.assertEqual(answer["view"], {"name": "refinery", "auto": "mining", "picked": True})
        self.assertEqual(self.saved_user()["view"]["view"], "refinery", "saved at once")
        self.assertEqual(self.saved_user()["view"]["context"], "ship:900000000014")
        svc.close()
        again = self.make(running=True)                  # restarted mid-session: reads from the top
        again.start_reading()
        self.drain(again)
        b = board(again)
        self.assertEqual((b["view"]["name"], b["view"]["picked"]), ("refinery", True))
        self.assertEqual(again.user_data["view"]["view"], "refinery")

    def test_a_pick_is_dropped_when_the_context_changes(self):
        svc = self.started(MINING_CUT)
        self.assertEqual(svc._api_view(Req({"view": "cargo"}))[0], 200)
        self.assertEqual(board(svc)["view"]["name"], "cargo")
        self.inst.write_log(TRAVEL_CUT[len(MINING_CUT):], "ab")    # a quantum target is chosen
        self.drain(svc)
        b = board(svc)
        self.assertEqual(b["view"]["name"], "travel")
        self.assertFalse(b["view"]["picked"])
        self.assertFalse(b["view"]["pick_dropped"], "the payload is built again without the pick")
        self.assertNotIn("view", svc.user_data)
        self.assertNotIn("view", self.saved_user(), "and the saved block forgets it at once")
        self.assertIn("dropped: its context changed", svc.paths.log.read_text(encoding="utf-8"))

    def test_the_reference_pick_survives_context_restart_and_session_end(self):
        svc = self.started(MINING_CUT)
        self.assertEqual(svc._api_view(Req({"view": "reference"}))[0], 200)
        b = board(svc)
        self.assertEqual((b["view"]["name"], b["view"]["auto"], b["model"]["mode"]), ("reference", "mining", "mining"))
        self.inst.write_log(TRAVEL_CUT[len(MINING_CUT):], "ab")    # context change
        self.drain(svc)
        b = board(svc)
        self.assertEqual((b["view"]["name"], b["view"]["auto"]), ("reference", "travel"))
        svc.close()
        again = self.make(running=True)                              # restart
        again.start_reading()
        self.drain(again)
        self.assertEqual(board(again)["view"]["name"], "reference")
        self.inst.write_log(RUN_A[len(TRAVEL_CUT):], "ab")           # the rest, to the quit line
        self.drain(again)
        again.probe.on = False                                       # and the game process goes
        again._next_probe = 0.0
        again.tick()
        b = board(again)
        self.assertEqual((b["view"]["name"], b["view"]["auto"]), ("reference", "idle"))
        self.assertEqual(self.saved_user()["view"]["view"], "reference")
        self.assertEqual(again._api_live(Req({}))[0], 200)
        self.assertEqual(board(again)["view"]["name"], "idle", "only Live ends it")

    def test_no_pick_while_a_large_log_is_half_read(self):
        """A pick is kept under the context it was made in; on a half-read state it would be
        dropped as soon as the rest came in: refused with 503 until caught up."""
        self.inst.write_log(RUN_A)
        with mock.patch.object(config, "READ_BUDGET", 2048):
            svc = self.make(running=True)
            svc.mono = Mono(1000.0)
            svc.start_reading()
            self.assertTrue(svc.tick(), "still catching up")
            self.assertEqual(svc._api_view(Req({"view": "mining"}))[0], 503)
            self.assertEqual(svc._api_timer_add(Req({"label": "x", "minutes": 1}))[0], 503,
                             "nothing changes before the log has been read once (finding G)")
            self.drain(svc, 200)
        self.assertEqual(svc._api_view(Req({"view": "mining"}))[0], 200)
        self.assertEqual(svc._api_timer_add(Req({"label": "x", "minutes": 1}))[0], 200)


# ---------------------------------------------------------------------------- quick timers

class QuickTimers(WiringCase):
    def test_added_removed_and_capped(self):
        svc = self.started(RUN_A, running=False)
        ids = []
        for i in range(12):
            status, answer = svc._api_timer_add(Req({"label": "Timer %d" % i, "minutes": 10 + i}))
            self.assertEqual(status, 200, answer)
            ids.append(answer["timer"]["id"])
            svc.clock.t += 0.001                              # a new millisecond each
        self.assertEqual(len(set(ids)), 12)
        quick = [x for x in board(svc)["timers"] if x["source"] == "quick"]
        self.assertEqual([x["label"] for x in quick], ["Timer %d" % i for i in range(2, 12)], "the newest ten")
        self.assertEqual(len(self.saved_user()["timers"]), 10)
        self.assertEqual(svc._api_timer_remove(Req({"id": ids[5]}))[1]["removed"], True)
        self.assertNotIn(ids[5], [x["id"] for x in board(svc)["timers"]])
        self.assertEqual(svc._api_timer_remove(Req({"id": ids[0]}))[1]["removed"], False, "already dropped by the cap")
        self.assertEqual(len(self.saved_user()["timers"]), 9)
        b = board(svc)
        t = next(x for x in b["timers"] if x["id"] == ids[11])
        self.assertEqual(t["state"], "running")
        self.assertAlmostEqual(t["ready_ms"], (svc.clock.t - 0.001 + 21 * 60) * 1000, delta=1.5)   # float ms

    def test_a_label_is_cleaned_and_bounded(self):
        svc = self.started(RUN_A, running=False)
        status, answer = svc._api_timer_add(Req({"label": "Tea\x1b[31m‮", "minutes": 0.5}))
        self.assertEqual(status, 200)
        self.assertEqual(answer["timer"]["label"], "Tea[31m")
        self.assertEqual(svc._api_timer_add(Req({"label": "\x1b\x07", "minutes": 1}))[0], 400)
        self.assertEqual(svc._api_timer_add(Req({"label": "x", "minutes": 10 ** 400}))[0], 400)
        self.assertEqual(svc._api_timer_add(Req({"label": "x", "minutes": float("nan")}))[0], 400)


# ---------------------------------------------------------------------------- the plan

class Plan(WiringCase):
    def write_plan(self, obj):
        text = obj if isinstance(obj, str) else json.dumps(obj)
        (self.inst.data / "plan.json").write_text(text, encoding="utf-8")

    def test_an_edit_is_picked_up_and_sent(self):
        svc = self.started(RUN_A, running=False)
        self.assertFalse(board(svc)["plan"]["loaded"])
        plan = json.loads(PLAN_EXAMPLE.read_text(encoding="utf-8"))
        self.write_plan(plan)
        svc._next_plan_check = 0.0
        svc.tick()
        b = board(svc)
        self.assertTrue(b["plan"]["loaded"])
        self.assertIsNone(b["plan"]["notice"])
        first_run = b["plan"]["run"]
        self.assertTrue(first_run)
        cur = next(r for r in plan["runs"] if r["id"] == plan["current_run"])
        cur["name"] = "Renamed run for the test"
        self.write_plan(plan)
        svc._next_plan_check = 0.0
        svc.tick()
        self.assertEqual(board(svc)["plan"]["run"], "Renamed run for the test")
        self.assertIn("plan.json read", svc.paths.log.read_text(encoding="utf-8"))
        self.assertTrue(svc.status()["plan"]["loaded"])

    def test_a_broken_plan_keeps_the_last_good_copy_with_a_notice(self):
        svc = self.started(RUN_A, running=False)
        self.write_plan(json.loads(PLAN_EXAMPLE.read_text(encoding="utf-8")))
        svc._next_plan_check = 0.0
        svc.tick()
        good = board(svc)["plan"]
        self.write_plan('{"schema": 1,\n "runs": [')
        svc._next_plan_check = 0.0
        svc.tick()
        b = board(svc)["plan"]
        self.assertTrue(b["loaded"])
        self.assertEqual(b["run"], good["run"])
        self.assertIn("not valid JSON", b["notice"])
        self.assertIn("last good copy", b["notice"])
        self.assertIn("not valid JSON", svc.status()["plan"]["notice"])

    def test_the_plan_is_looked_at_once_a_second_at_most(self):
        svc = self.started(RUN_A, running=True)
        svc.mono = Mono(5000.0)
        svc._next_plan_check = 0.0
        with mock.patch.object(svc.plans, "refresh", wraps=svc.plans.refresh) as spy:
            for _ in range(5):
                svc.tick()
            self.assertEqual(spy.call_count, 1)
            svc.mono.t += config.PLAN_CHECK_SECONDS
            svc.tick()
            self.assertEqual(spy.call_count, 2)

    def test_a_refresh_that_raises_does_not_end_the_loop(self):
        svc = self.started(RUN_A, running=True)
        with mock.patch.object(svc.plans, "refresh", side_effect=OSError("odd")):
            svc._next_plan_check = 0.0
            svc.tick()
        self.assertGreaterEqual(svc.errors, 1)
        self.assertIn("error in looking at plan.json", svc.paths.log.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------- next_change_ms

class NextChange(WiringCase):
    def test_rebuilt_at_next_change_and_not_before(self):
        data = lib.sample_bytes("built_failed.log")
        self.inst.write_log(data)
        first = service.log_span(self.inst.log)[1]
        clock = Clock(first + 1)
        svc = self.make(running=False, clock=clock, process_check_seconds=10.0)
        svc.start_reading()
        b = board(svc)
        nxt = b["next_change_ms"]
        alerts = len(b["alerts"])
        self.assertGreater(alerts, 0)
        builds = svc.board_builds
        clock.t = nxt / 1000.0 - 0.5
        for _ in range(3):
            svc.tick()
        self.assertEqual(svc.board_builds, builds, "not before the moment")
        wait = svc._next_wait()
        self.assertTrue(0.4 < wait <= 0.55, "the loop wakes for it, not 10 s later: %r" % wait)
        clock.t = nxt / 1000.0 + 0.001
        svc.tick()
        self.assertEqual(svc.board_builds, builds + 1, "rebuilt at the moment, with no new event")
        self.assertEqual(len(board(svc)["alerts"]), alerts - 1, "the alert that expired is gone")
        self.assertGreater(board(svc)["next_change_ms"], nxt)

    def test_the_wait_follows_the_replay_clock(self):
        svc = self.started(RUN_A, running=False, process_check_seconds=10.0)
        clock = service.ReplayClock(svc.clock.now(), 100.0)
        svc.clock = clock
        svc._board_next_ms = int((clock.now() + 50.0) * 1000)       # 50 s of replay time = 0.5 s
        self.assertLess(svc._next_wait(), 0.6)
        clock.freeze()
        self.assertGreater(svc._next_wait(), 1.0, "a frozen clock never reaches it")


# ---------------------------------------------------------------------------- state.json read late

class LateUserBlock(WiringCase):
    def test_unreadable_at_start_then_readable_is_merged_not_overwritten(self):
        self.inst.write_log(RUN_A)
        folder = self.inst.data / "state.json"
        folder.mkdir(parents=True)                       # cannot be opened as a file
        svc = self.make(running=False, state_save_seconds=2.0)
        svc.start_reading()
        self.assertFalse(svc._user_loaded)
        s1, a1 = svc._api_timer_add(Req({"label": "made while unreadable", "minutes": 30}))
        self.assertEqual(s1, 200)
        self.assertEqual(svc._api_view(Req({"view": "reference"}))[0], 200)
        self.assertEqual(svc._api_timer_remove(Req({"id": "quick:q-file-2"}))[0], 200, "maybe in the file")
        self.assertTrue(folder.is_dir(), "never saved over what was not read")
        self.assertEqual(board(svc)["view"]["name"], "reference", "shown already")
        # The file becomes readable, holding what an earlier run saved.
        folder.rmdir()
        file_block = {"timers": [{"id": "q-file-1", "label": "from the file", "added_at": "2026-11-26T23:00:00.000Z",
                                  "ready_at": "2026-11-27T01:00:00.000Z"},
                                 {"id": "q-file-2", "label": "removed while unreadable",
                                  "added_at": "2026-11-26T23:00:00.000Z", "ready_at": "2026-11-27T01:00:00.000Z"}],
                      "view": {"view": "mining", "context": "ship:1", "at": None}, "kept": {"other": 1}}
        service.write_json(folder, {"schema": 1, "user": file_block, "state": {}})
        svc._next_user_try = 0.0
        svc.tick()
        self.assertTrue(svc._user_loaded)
        labels = [x["label"] for x in svc.user_data["timers"]]
        self.assertEqual(labels, ["from the file", "made while unreadable"])
        self.assertEqual(svc.user_data["view"]["view"], "reference", "the newer pick wins")
        self.assertEqual(svc.user_data["kept"], {"other": 1}, "what the file holds is kept")
        saved = self.saved_user()
        self.assertEqual([x["label"] for x in saved["timers"]], labels, "and saved, merged")
        quick = [x["label"] for x in board(svc)["timers"] if x["source"] == "quick"]
        self.assertIn("made while unreadable", quick)
        self.assertIn("merged into it", svc.paths.log.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------- unmapped contracts

class UnmappedContracts(WiringCase):
    def test_written_beside_the_location_codes_and_kept(self):
        svc = self.started(lib.sample_bytes("built_unknown.log"), running=False)
        um = service.read_json(self.inst.data / "unmapped.json")
        self.assertIn("locations", um)
        entries = list(um["contracts"].values())
        self.assertEqual([(e["contract"], e["generator"], e["title"]) for e in entries],
                         [("Example_Unlisted_Contract", "Example_Generator", "A Very Unusual Job")])
        self.assertEqual(entries[0]["session"], "Build(13220821) 27 Nov 26 (21 00 00)")
        # another session's: merged, the first one kept
        svc.close()
        self.inst.write_log(lib.sample_bytes("built_failed.log"))
        svc2 = self.make(running=False)
        svc2.start_reading()
        um = service.read_json(self.inst.data / "unmapped.json")
        titles = sorted(e["title"] for e in um["contracts"].values())
        self.assertEqual(titles, ["A Very Unusual Job", "Claim #4521: Drake Cutlass Black Salvage Rights"])

    def test_bounded(self):
        svc = self.started(lib.sample_bytes("built_unknown.log"), running=False)
        with mock.patch.object(config, "MAX_UNMAPPED_CONTRACTS", 3):
            state = json.loads(svc.hub.latest)["state"]
            for i in range(6):
                state["session"]["last_event"] = "2030-01-01T00:00:0%d.000Z" % i
                svc._note_unmapped(state, {"unmapped_contracts": [{"contract": "C%d" % i, "generator": None,
                                                                   "title": "t" * 400}]})
            um = service.read_json(self.inst.data / "unmapped.json")
        self.assertEqual(sorted(e["contract"] for e in um["contracts"].values()), ["C3", "C4", "C5"])
        self.assertTrue(all(len(e["title"]) <= 300 for e in um["contracts"].values()))


# ---------------------------------------------------------------------------- catching up

class CatchUp(WiringCase):
    def test_nothing_half_read_goes_out_and_no_old_alert_flashes_up(self):
        """courier.log has a death at 7:05 AM and a respawn after it: read in 2 KB pieces, a
        half-read state would carry the Dead alert. Nothing is sent until the whole log is in."""
        self.inst.write_log(lib.sample_bytes("courier.log"))
        with mock.patch.object(config, "READ_BUDGET", 2048):
            svc = self.make(running=True)
            svc.mono = Mono(1000.0)
            svc.start_reading()
            self.assertIsNone(svc.hub.latest, "nothing before the first read")
            turns = 0
            while svc.tick():
                turns += 1
                self.assertIsNone(svc.hub.latest, "nothing while catching up")
        self.assertGreater(turns, 10)
        self.assertEqual(svc.publishes, 1)
        b = board(svc)
        self.assertNotIn("Dead", [a["kind"] for a in b["alerts"]])
        self.assertEqual(svc.board_builds, 1)

    def test_a_read_that_fails_while_catching_up_ends_the_catch_up(self):
        """Left set after a failed read, the flag refused every pick and held back every change
        from the page for as long as reads kept failing."""
        self.inst.write_log(RUN_A)
        with mock.patch.object(config, "READ_BUDGET", 2048):
            svc = self.make(running=True)
            svc.mono = Mono(1000.0)
            svc.start_reading()
            self.assertTrue(svc.tick(), "catching up")
            self.assertEqual(svc._api_view(Req({"view": "mining"}))[0], 503)
            with mock.patch.object(svc.reader, "poll", side_effect=OSError("a read that fails")):
                for _ in range(3):
                    with self.assertRaises(OSError):
                        svc.tick()                       # the loop logs it and waits a second
                self.assertIsNone(svc._busy_since)
                published = svc.publishes
                self.assertEqual(svc._api_timer_add(Req({"label": "x", "minutes": 1}))[0], 200)
                self.assertEqual(svc.publishes, published + 1, "a change from the page goes out")
                self.assertEqual(svc._api_view(Req({"view": "mining"}))[0], 200, "a pick is taken")
            self.drain(svc, 200)                         # reads work again: caught up as before
        self.assertFalse(svc.tick())
        self.assertIsNone(svc._busy_since)

    def test_a_very_long_catch_up_still_sends_now_and_then(self):
        self.inst.write_log(lib.sample_bytes("courier.log"))
        with mock.patch.object(config, "READ_BUDGET", 2048):
            svc = self.make(running=True)
            svc.mono = Mono(1000.0)
            svc.start_reading()
            svc.tick()
            svc.mono.t += config.CATCH_UP_PUBLISH_SECONDS
            svc.tick()
            self.assertIsNotNone(svc.hub.latest)


# ---------------------------------------------------------------------------- the lock

class TheLock(WiringCase):
    """A change from the page runs under the main loop's lock. Nothing in it may wait on a page's
    connection, and a disk that fails saves must not make the page's changes wait on it."""

    def test_while_saves_fail_a_change_does_not_wait_for_the_disk(self):
        svc = self.started(RUN_A, running=False)
        svc.mono = Mono(1000.0)
        real = service.write_json
        tries = []

        def held(path, obj, indent=1):
            if path.name != "state.json":
                return real(path, obj, indent)
            tries.append(time.monotonic())
            time.sleep(0.3)                              # a held file: atomic_write retries ~2 s
            raise PermissionError("[WinError 32] held by another program")
        with mock.patch.object(service, "write_json", side_effect=held):
            self.assertEqual(svc._api_timer_add(Req({"label": "first", "minutes": 5}))[0], 200)
            self.assertEqual(len(tries), 1, "saved at once, as always; it fails")
            t0 = time.monotonic()
            for i in range(4):
                self.assertEqual(svc._api_timer_add(Req({"label": "more %d" % i, "minutes": 5}))[0], 200)
            self.assertEqual(len(tries), 1, "no save tried from the page while saves fail")
            self.assertLess(time.monotonic() - t0, 0.25)
            svc.tick()
            self.assertEqual(len(tries), 1, "nor by the loop before its pause")
            svc.mono.t += svc.settings["state_save_seconds"]
            svc.tick()
            self.assertEqual(len(tries), 2, "the loop tries again at its own pace")
        svc.mono.t += svc.settings["state_save_seconds"]
        svc.tick()                                       # the file is free again
        self.assertEqual([x["label"] for x in self.saved_user()["timers"]],
                         ["first"] + ["more %d" % i for i in range(4)])
        self.assertEqual(svc._api_timer_add(Req({"label": "after", "minutes": 5}))[0], 200)
        self.assertEqual(self.saved_user()["timers"][-1]["label"], "after", "saved at once again")

    def test_a_page_that_never_reads_holds_up_no_change(self):
        """A page connection that reads nothing fills its socket's buffers; its own thread then
        waits in a write. The change requests and every other page carry on."""
        self.inst.write_log(RUN_A)
        svc = self.make(running=False, push_min_seconds=0.05)
        t, out = run_in_thread(svc)
        hung = None
        good = None
        try:
            run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
            port, token = run["port"], run["token"]
            self.assertTrue(h.wait_until(lambda: answers(port), 5))
            hung = socket.socket()
            hung.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
            hung.connect(("127.0.0.1", port))
            hung.sendall(b"GET /api/stream HTTP/1.0\r\nHost: 127.0.0.1:%d\r\n\r\n" % port)
            self.assertTrue(h.wait_until(lambda: svc.hub.clients == 1, 5))
            sent_before, published_before = svc.hub.sent, svc.publishes
            slowest = 0.0
            hdr = {"Content-Type": "application/json", server.TOKEN_HEADER: token,
                   "Origin": "http://127.0.0.1:%d" % port}
            for i in range(40):                          # each change a new message of ~size bytes
                t0 = time.monotonic()
                status, _, raw = h.request(port, "POST", "/api/timers/add", hdr, {"label": "t%d" % i, "minutes": 5})
                slowest = max(slowest, time.monotonic() - t0)
                self.assertEqual(status, 200, raw)
                if i % 10 == 9:
                    for x in svc.user_data["timers"]:
                        h.request(port, "POST", "/api/timers/remove", hdr, {"id": "quick:" + x["id"]})
                time.sleep(0.06)
            published, sent = svc.publishes - published_before, svc.hub.sent - sent_before
            self.assertGreaterEqual(published, 40)
            self.assertLess(sent, published / 4, "the page's thread is stuck in a write (%d of %d sent)"
                            % (sent, published))
            self.assertEqual(svc.hub.clients, 1, "and still connected")
            self.assertLess(slowest, 1.0, "no change waited on the page")
            good = Stream(port)
            self.assertTrue(h.wait_until(lambda: good.data() and good.data()[-1] == svc.hub.latest, 5),
                            "another page gets the newest state")
            self.assertEqual(h.request(port, "POST", "/api/timers/add", hdr, {"label": "final one", "minutes": 5})[0], 200)
            self.assertTrue(h.wait_until(lambda: "final one" in good.data()[-1], 5), "and the next change")
        finally:
            for c in (hung, good):
                if c is not None:
                    c.close()
            svc.request_stop()
            t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)


# ---------------------------------------------------------------------------- the board's inputs

class BoardInputs(WiringCase):
    """`_board_inputs()` is complete: whenever the service does not rebuild the board, a board
    built afresh from the same state, plan, user block, clock and game flag is the same payload.
    Every sample log, fed in random pieces with the clock moving, a plan and changes from the
    page on the way, and the game ending at the close."""

    def test_a_board_not_rebuilt_equals_one_built_now(self):
        rnd = random.Random(20261128)
        samples = sorted(p.name for p in (lib.DASHBOARD / "tests" / "samples").glob("*.log"))
        self.assertGreater(len(samples), 10)
        compared = 0
        for name in samples:
            data = lib.sample_bytes(name)
            folder = self.inst.data / ("case-" + name)
            log = self.inst.dir / ("log-" + name)
            log.write_bytes(b"")
            first = service.line_time(data.split(b"\n", 1)[0]) or 1.8e9
            clock = Clock(first)
            svc = Service(folder, log, settings(), probe=Probe(True), names=lib.NAMES, clock=clock)
            self.services.append(svc)
            svc.start_reading()
            pos, step = 0, 0
            while pos < len(data) or step < 3:
                n = rnd.choice((1, 7, 64, 500, 2048, 9000))
                with open(log, "ab") as f:
                    f.write(data[pos:pos + n])
                pos += n
                step += 1
                clock.t += rnd.choice((0.0, 0.5, 3.0, 40.0, 400.0))
                if step == 4:
                    (folder / "plan.json").write_text(PLAN_EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
                    svc._next_plan_check = 0.0
                if step == 6:
                    svc._api_timer_add(Req({"label": "a quick one", "minutes": 2}))
                if step == 8:
                    svc._api_view(Req({"view": "refinery"}))
                svc._next_probe = 0.0
                svc.tick()
                compared += self.same(svc, name, step)
                clock.t += rnd.choice((0.2, 30.0, 700.0))  # a turn with only the clock moving
                svc.tick()
                compared += self.same(svc, name, "%s+clock" % step)
            svc.probe.on = False                         # the game goes: the session is read to its end
            svc._next_probe = 0.0
            clock.t += 5.0
            svc.tick()
            compared += self.same(svc, name, "end")
            svc.close()
        self.assertGreater(compared, 200, "enough turns compared")

    def same(self, svc, name, step):
        now = svc.clock.now()
        if svc._board_due(now):
            return 0
        fresh = service.boardlib.build(svc.reader.state, svc.plans, svc.user_data, now, bool(svc.game_running),
                                       hints=dict(svc.board_hints))   # an input too: since P2 catalog_rev is set
        self.assertEqual(fresh, svc.board, "%s, step %s: the board changed with no input changed" % (name, step))
        return 1


# ---------------------------------------------------------------------------- lone surrogates

# A plan with lone surrogates, written as the JSON escapes a file can hold ("\ud800" is valid
# JSON; json.loads gives a code point UTF-8 cannot encode). Bytes, so nothing here encodes them.
SURROGATE_PLAN = (b'{"schema": 1, "notes": ["\\ud800 a lone surrogate"], "current_run": "r", '
                  b'"runs": [{"id": "r", "name": "Run \\udfff", "kind": "mining", "status": "in_progress"}]}')


def strict_json(raw):
    """Parsed as a browser's JSON.parse would: UTF-8, and no NaN or Infinity."""
    def no_constant(name):
        raise ValueError("not JSON: %s" % name)
    return json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw, parse_constant=no_constant)


def has_surrogate(obj):
    return any(0xD800 <= ord(ch) <= 0xDFFF for s in strings(obj) for ch in s)


def strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from strings(k)
            yield from strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from strings(v)


class LoneSurrogates(WiringCase):
    """No text from the plan, the log, state.json or a request body can make the page's message,
    state.json, unmapped.json, a summary, status or an endpoint's answer fail to encode (stage 3
    review: "\\ud800" in plan.json or a quick timer's label raised UnicodeEncodeError). The source
    modules may clean such text too; these tests also put it past them, so they hold either way."""

    def post(self, port, token, path, body):
        return h.request(port, "POST", path, {"Content-Type": "application/json", server.TOKEN_HEADER: token,
                                              "Origin": "http://127.0.0.1:%d" % port}, body)

    def test_a_plan_and_a_label_with_lone_surrogates_over_http(self):
        (self.inst.data).mkdir(parents=True, exist_ok=True)
        (self.inst.data / "plan.json").write_bytes(SURROGATE_PLAN)
        self.inst.write_log(MINING_CUT)
        svc = self.make(running=False)
        t, out = run_in_thread(svc)
        stream = None
        try:
            run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
            port, token = run["port"], run["token"]
            self.assertTrue(h.wait_until(lambda: answers(port), 5))
            status, _, raw = h.request(port, "GET", "/api/state")
            self.assertEqual(status, 200, raw[:200])
            msg = strict_json(raw)
            self.assertTrue(msg["board"]["plan"]["loaded"])
            self.assertFalse(has_surrogate(msg))
            stream = Stream(port)
            self.assertTrue(h.wait_until(lambda: stream.data(), 5), "the stream carries the message")
            self.assertFalse(has_surrogate(strict_json(stream.data()[0])))
            # a label with one: taken out like a control character; with nothing else: 400
            status, _, raw = self.post(port, token, "/api/timers/add", {"label": "Tea\ud800", "minutes": 5})
            self.assertEqual(status, 200, raw)
            self.assertEqual(strict_json(raw)["timer"]["label"], "Tea")
            for label in ("\ud800", "\udfff\ud800", " \ud800 "):
                status, _, raw = self.post(port, token, "/api/timers/add", {"label": label, "minutes": 5})
                self.assertEqual(status, 400, (ascii(label), raw))
            status, _, raw = self.post(port, token, "/api/view", {"view": "mining", "x\ud800": 1})
            self.assertEqual(status, 400)
            strict_json(raw)                                   # the error names the field: still JSON
            status, _, raw = h.request(port, "GET", "/api/status")
            self.assertEqual(status, 200)
            self.assertFalse(has_surrogate(strict_json(raw)))
            self.assertTrue(h.wait_until(lambda: any(
                "Tea" in d for d in stream.data()), 5), "the change reached the page")
            saved = strict_json((self.inst.data / "state.json").read_bytes())
            self.assertEqual([x["label"] for x in saved["user"]["timers"]], ["Tea"], "saved at once")
            self.assertEqual(svc.errors, 0, svc.paths.log.read_text(encoding="utf-8")[-3000:])
        finally:
            if stream is not None:
                stream.close()
            svc.request_stop()
            t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)

    def test_a_board_that_leaks_one_or_a_nan_still_goes_out_and_is_saved(self):
        """Past any cleaning at the source: a payload part with a lone surrogate and a NaN."""
        self.inst.write_log(RUN_A)
        real = service.boardlib.build

        def leaky(*a, **kw):
            p = real(*a, **kw)
            p["alerts"] = [{"id": "x\ud800", "level": "warn", "kind": "Attention", "title": "odd \udfff title",
                            "text": None, "do": None, "t": None, "t_ms": float("nan"), "until_ms": float("inf"),
                            "since_ms": None}]
            return p
        with mock.patch.object(service.boardlib, "build", side_effect=leaky):
            svc = self.make(running=False)
            svc.start_reading()
        msg = strict_json(svc.hub.latest.encode("utf-8"))
        a = msg["board"]["alerts"][0]
        self.assertEqual((a["title"], a["id"], a["t_ms"], a["until_ms"]), ("odd \ufffd title", "x\ufffd", None, None))
        status, (body, ctype) = svc._api_state(None)
        self.assertEqual(status, 200)
        strict_json(body)
        svc._unsaved = True
        svc._save_state()
        self.assertFalse(has_surrogate(strict_json((self.inst.data / "state.json").read_bytes())))
        self.assertEqual(svc.errors, 0)

    def test_a_state_json_and_an_unmapped_json_holding_them(self):
        self.inst.data.mkdir(parents=True, exist_ok=True)
        (self.inst.data / "state.json").write_bytes(
            b'{"schema": 1, "user": {"timers": [{"id": "q1", "label": "Tea \\ud800", '
            b'"added_at": "2030-01-01T00:00:00.000Z", "ready_at": "2030-01-01T01:00:00.000Z"}], '
            b'"kept\\udfff": ["x\\ud800"]}, "state": {}}')
        (self.inst.data / "unmapped.json").write_bytes(
            b'{"schema": 1, "locations": {"Code\\ud800": {"first_seen": "t\\udfff", "session": null, '
            b'"junk": "' + b"j" * 5000 + b'"}}, "contracts": {"k\\ud800": {"title": "T\\udfff"}}}')
        svc = self.started(lib.sample_bytes("built_unknown.log"), running=False)
        msg = strict_json(svc.hub.latest.encode("utf-8"))
        labels = [x["label"] for x in msg["board"]["timers"] if x["source"] == "quick"]
        self.assertEqual(len(labels), 1)                 # "Tea", or "Tea" and U+FFFD: either encodes
        self.assertTrue(labels[0].startswith("Tea") and not has_surrogate(labels), ascii(labels))
        self.assertFalse(has_surrogate(svc.user_data))
        svc._unsaved = svc._save_now = True
        svc._after_read(svc.clock.now())
        saved = strict_json((self.inst.data / "state.json").read_bytes())
        self.assertEqual(saved["user"]["kept\ufffd"], ["x\ufffd"], "kept, and encodable")
        um = strict_json((self.inst.data / "unmapped.json").read_bytes())
        code = [k for k in um["locations"] if k.startswith("Code")]       # cleaned: "Code" or "Code" + U+FFFD
        self.assertEqual(len(code), 1, list(um["locations"]))
        self.assertNotIn("junk", um["locations"][code[0]], "only the file's own two fields come back")
        self.assertFalse(has_surrogate(um))
        self.assertEqual(svc.errors, 0, svc.paths.log.read_text(encoding="utf-8")[-3000:])

    def test_status_and_the_service_log(self):
        svc = self.started(RUN_A, running=False)
        svc.plans.notice = "plan.json: odd \ud800"
        svc.user_data = {"view": {"view": "mining\udfff"}}
        st = svc.status()
        self.assertFalse(has_surrogate(st))
        json.dumps(st, ensure_ascii=False).encode("utf-8")
        svc.log.info("a line with a lone surrogate: %s", "x\ud800y")
        for hd in svc.log.handlers:
            hd.flush()
        text = svc.paths.log.read_text(encoding="utf-8")
        self.assertIn("a line with a lone surrogate: x\\ud800y", text, "escaped, not lost")

    def test_write_json_turns_them_and_nan_into_valid_json(self):
        p = self.inst.data / "x.json"
        service.write_json(p, {"a\ud800": ["b\udfff", float("nan"), float("-inf"), 1.5], "c": "\u00e9"})
        self.assertEqual(strict_json(p.read_bytes()), {"a\ufffd": ["b\ufffd", None, None, 1.5], "c": "\u00e9"})


# ---------------------------------------------------------------------------- status

class Status(WiringCase):
    def test_status_names_the_view_the_plan_and_the_problems(self):
        svc = self.started(MINING_CUT)
        st = svc.status()
        self.assertEqual(st["board"]["view"], "mining")
        self.assertEqual(st["board"]["rule"], "ship")
        self.assertEqual(st["board"]["problems"], 0)
        self.assertFalse(st["plan"]["loaded"])
        self.assertEqual(st["plan"]["notice"], "there is no plan.json yet")
        self.assertTrue(st["user"]["read"])
        self.assertIn("ships", st["reference_tables"])

    def test_the_status_command_prints_them(self):
        self.inst.write_log(MINING_CUT)
        svc = self.make(running=False)
        t, out = run_in_thread(svc)
        try:
            run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
            self.assertTrue(h.wait_until(lambda: answers(run["port"]), 5))
            r = h.cli("status", "--data", self.inst.data)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertRegex(r.stdout, r"View +idle \(rule no_game\)")
            self.assertRegex(r.stdout, r"Plan +none")
            self.assertRegex(r.stdout, r"Notice +there is no plan.json yet")
            self.assertRegex(r.stdout, r"Problems +0")
            j = json.loads(h.cli("status", "--data", self.inst.data, "--json").stdout)
            self.assertEqual(j["status"]["board"]["view"], "idle")
        finally:
            svc.request_stop()
            t.join(15)


# ---------------------------------------------------------------------------- the service's own log

class OwnLog(WiringCase):
    def test_a_save_that_always_fails_logs_one_traceback(self):
        """Each failure names a new temporary file; it is the same fault all the same."""
        svc = self.started(RUN_A, running=False)

        def fails(path, obj, indent=1):
            raise PermissionError("[WinError 5] Access is denied: '.scdash-tmp-%s-state.json.tmp'" % secrets.token_hex(4))
        svc.mono = Mono(1000.0)
        with mock.patch.object(service, "write_json", side_effect=fails):
            for _ in range(25):
                svc._unsaved = svc._save_now = True
                svc.mono.t += svc.settings["state_save_seconds"]      # the loop's retry, each time
                svc._after_read(svc.clock.now())
        log = svc.paths.log.read_text(encoding="utf-8")
        self.assertEqual(log.count("Traceback"), 1, log[-2000:])
        self.assertEqual(log.count("error in saving state.json (carrying on)"), 1)
        self.assertIn("the same error in saving state.json, 11 times now", log)

    def test_two_errors_that_take_turns_are_each_logged_once(self):
        svc = self.started(RUN_A, running=False)
        for i in range(20):
            try:
                if i % 2:
                    raise OSError("a %d" % i)
                raise ValueError("b %d" % i)
            except Exception:                              # noqa: BLE001
                svc._error("somewhere")
        self.assertEqual(svc.paths.log.read_text(encoding="utf-8").count("Traceback"), 2)

    def test_the_same_error_in_full_again_after_an_hour(self):
        svc = self.started(RUN_A, running=False)
        with mock.patch.object(config, "ERROR_FULL_AGAIN_SECONDS", 0.2):
            for _ in range(2):
                try:
                    raise OSError("again")
                except OSError:
                    svc._error("somewhere")
                time.sleep(0.25)
        self.assertEqual(svc.paths.log.read_text(encoding="utf-8").count("Traceback"), 2)


class FrontEndFaultsDiffer(unittest.TestCase):
    """The front end's one line a minute for repeats no longer holds back a different fault, and
    the count of repeats goes out on a timer, without waiting for the next fault or shutdown."""

    def test_a_different_fault_is_logged_at_once_and_counts_flush_on_a_timer(self):
        records = []

        class Grab(logging.Handler):
            def emit(self, record):
                records.append((time.monotonic(), record.getMessage()))
        lg = logging.getLogger("scdash-test-frontend-differ-%x" % id(self))
        lg.setLevel(logging.DEBUG)
        lg.propagate = False
        lg.addHandler(Grab())

        def fault_a():
            raise RuntimeError("fault A")

        def fault_b():
            raise KeyError("fault B")
        with mock.patch.object(server, "FAULT_REPORT_SECONDS", 0.6, create=True):
            srv = server.Server(h.free_port(), "token-for-the-test-only", logger=lg, poll_interval=0.05)
            srv.start()
            try:
                fe = srv._httpd
                real = fe._turn
                # Phase 1: A repeats (counted), then B comes once while A's count is pending.
                fe._turn = fault_a
                time.sleep(0.3)
                t_b = time.monotonic()
                once = {"n": 0}

                def b_once():
                    if once["n"] == 0:
                        once["n"] += 1
                        fault_b()
                    return real()
                fe._turn = b_once
                self.assertTrue(h.wait_until(lambda: any("fault B" in m for _, m in records), 2),
                                "the different fault is in the log at once")
                t_logged = next(t for t, m in records if "fault B" in m)
                self.assertLess(t_logged - t_b, 0.4, "not held back behind A's minute")
                # Phase 2: A again (known: counted), then no fault at all.
                fe._turn = fault_a
                time.sleep(0.3)
                fe._turn = real
                n_before = len(records)
                self.assertTrue(h.wait_until(lambda: any("more time" in m for _, m in records[n_before:]), 2),
                                "the count goes out on the timer, with no new fault and no shutdown")
                self.assertEqual(h.request(srv.port, "GET", "/api/nothing")[0], 404, "it still serves")
            finally:
                srv.stop()
        full = [m for _, m in records if "Traceback" in m]
        self.assertEqual(len(full), 2, "A once in full, B once in full")
        self.assertTrue(any("fault A" in m for m in full) and any("fault B" in m for m in full))


# ============================================================================ the review's fix round
# The wiring review of 2026-11-28 (data/handoff/session4/review-wiring/REPORT.md): each finding
# (A to K), and a test for each guard its mutation run found untested.

TIMER = {"id": "q1", "label": "Real timer", "added_at": "2030-01-01T00:00:00.000Z",
         "ready_at": "2030-01-01T05:00:00.000Z"}


def timer(tid, label):
    return dict(TIMER, id=tid, label=label)


def text_of(*codes):
    """A text from code points: invisible characters are written by number, never literally."""
    return "".join(map(chr, codes))


def post(port, token, path, body):
    return h.request(port, "POST", path, {"Content-Type": "application/json", server.TOKEN_HEADER: token,
                                          "Origin": "http://127.0.0.1:%d" % port}, body)


class FixCase(WiringCase):
    def write_state(self, text):
        self.inst.data.mkdir(parents=True, exist_ok=True)
        (self.inst.data / "state.json").write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))

    def log_text(self, svc):
        return svc.paths.log.read_text(encoding="utf-8")


class UserBlockFromFile(FixCase):
    """A: a user block nested 2,500 deep wiped the block and stopped the last log from being read.
    B: timers the board renamed could not be removed. D: unknown keys were kept without bound."""

    DEEP = "[" * 2500 + "1" + "]" * 2500           # json.loads takes it; a recursive walk does not

    def deep_block(self):
        return ('{"timers": [%s], "view": {"view": "reference", "context": "reference", "at": null}, '
                '"deep": %s, "small": {"a": 1}}' % (json.dumps(TIMER), self.DEEP))

    def check_kept(self, svc):
        self.assertEqual([x["label"] for x in svc.user_data["timers"]], ["Real timer"])
        self.assertEqual(svc.user_data["view"]["view"], "reference")
        self.assertNotIn("deep", svc.user_data)
        self.assertEqual(svc.user_data["small"], {"a": 1})
        self.assertIn("left out 'deep' (nested deeper than", self.log_text(svc))
        saved = self.saved_user()
        self.assertEqual(saved["timers"][0]["label"], "Real timer")
        self.assertNotIn("deep", saved)
        self.assertEqual(board(svc)["view"]["name"], "reference")

    def test_a_deeply_nested_key_is_left_out_and_the_rest_kept_no_game(self):
        self.write_state('{"schema": 1, "user": %s, "state": {}}' % self.deep_block())
        svc = self.started(RUN_A, running=False)
        self.assertGreater(svc.reader.state.session["events"], 0, "the last log is read at the start")
        self.check_kept(svc)

    def test_a_deeply_nested_key_is_left_out_and_the_rest_kept_game_running(self):
        self.write_state('{"schema": 1, "user": %s, "state": {}}' % self.deep_block())
        svc = self.started(RUN_A, running=True)
        self.check_kept(svc)

    def test_scrub_and_the_depth_check_never_recurse_too_far(self):
        x = 1
        for _ in range(5000):
            x = [x]
        self.assertTrue(server.json_depth_over(x, 100))
        self.assertFalse(server.json_depth_over([[1]], 2))
        self.assertTrue(server.json_depth_over([[[1]]], 2))
        out = server.scrub(x)                       # no RecursionError
        depth = 0
        while isinstance(out, list):
            out, depth = out[0], depth + 1
        self.assertEqual((depth, out), (server.MAX_DEPTH, None), "what is deeper becomes None")
        server._finite({"a": x, "n": float("nan")})            # no RecursionError either

    def test_a_state_json_that_does_not_parse_is_moved_aside_not_saved_over(self):
        """Each damaged file kept aside, the first copy never replaced (the review's second
        round: a second damage replaced the copy that held the user's real data)."""
        bads = (b'{"schema": 1, "user": {"timers": [ broken', b"\xff\xfe not UTF-8", b"[1, 2]")
        names = ("state.damaged.json", "state.damaged-2.json", "state.damaged-3.json")
        for bad, name in zip(bads, names):
            self.write_state(bad)
            svc = self.started(RUN_A, running=False)
            self.assertTrue(svc._user_loaded)
            self.assertIsNotNone(strict_json((self.inst.data / "state.json").read_bytes())["state"])
            self.assertIn("moved aside to %s;" % name, self.log_text(svc))
            svc.close()
        for bad, name in zip(bads, names):
            self.assertEqual((self.inst.data / name).read_bytes(), bad, name)
        self.assertEqual(sorted(p.name for p in self.inst.data.glob("state*")), sorted(names + ("state.json",)))

    def test_once_every_copy_name_is_taken_only_the_last_is_replaced(self):
        first = b'{"schema": 1, "user": {"timers": [ the first damage'
        self.write_state(first)
        self.started(RUN_A, running=False).close()
        for n in range(2, config.MAX_DAMAGED_COPIES + 2):
            self.write_state(b"{ damage %d" % n)
            self.started(RUN_A, running=False).close()
        self.assertEqual((self.inst.data / "state.damaged.json").read_bytes(), first, "the first copy is kept")
        last = config.MAX_DAMAGED_COPIES
        self.assertEqual((self.inst.data / ("state.damaged-%d.json" % last)).read_bytes(), b"{ damage %d" % (last + 1))
        self.assertEqual(len(list(self.inst.data.glob("state.damaged*"))), config.MAX_DAMAGED_COPIES)
        self.assertIn("replacing the copy that was there", self.log_text(self.services[-1]))

    def test_a_byte_order_mark_is_not_damage(self):
        """The review's second round: Windows PowerShell 5.1 saves UTF-8 with a byte-order mark;
        such a state.json was moved aside and the user's timers vanished."""
        self.write_state(b"\xef\xbb\xbf" + json.dumps({"schema": 1, "user": {"timers": [TIMER]}, "state": {}}).encode())
        svc = self.started(RUN_A, running=False)
        self.assertEqual([x["label"] for x in svc.user_data["timers"]], ["Real timer"])
        self.assertFalse((self.inst.data / "state.damaged.json").exists())
        self.assertEqual([x["label"] for x in board(svc)["timers"] if x["id"].startswith("quick:")], ["Real timer"])

    def test_a_damaged_state_json_that_cannot_be_moved_aside_is_never_saved_over(self):
        """Round 2 of the mutation run: a failed move aside had no test. A folder in the copy's
        place makes the rename fail: the damaged file must stay as it is, unread, until the
        move works, and then the copy holds it."""
        bad = b'{"schema": 1, "user": {"timers": [ broken'
        self.write_state(bad)
        aside = self.inst.data / "state.damaged.json"
        taken = [aside] + [self.inst.data / ("state.damaged-%d.json" % n)
                           for n in range(2, config.MAX_DAMAGED_COPIES + 1)]
        for p in taken:                                 # every copy's name a folder with something in it
            p.mkdir()
            (p / "keep").write_bytes(b"x")
        svc = self.started(RUN_A, running=False)
        self.assertEqual((self.inst.data / "state.json").read_bytes(), bad, "never saved over")
        self.assertFalse(svc._user_loaded)
        self.assertIn("could not be moved aside", self.log_text(svc))
        for p in taken:
            (p / "keep").unlink()
            p.rmdir()
        svc._next_user_try = 0.0
        svc.tick()
        self.assertTrue(svc._user_loaded)
        self.assertEqual(aside.read_bytes(), bad)
        self.assertTrue(svc._save_state(), "saved now, as at the next 10 s save")
        self.assertIsNotNone(strict_json((self.inst.data / "state.json").read_bytes())["state"])

    def test_a_fault_while_taking_the_block_aborts_nothing_and_saves_over_nothing(self):
        self.write_state('{"schema": 1, "user": {"timers": [%s]}, "state": {}}' % json.dumps(TIMER))
        before = (self.inst.data / "state.json").read_bytes()
        self.inst.write_log(RUN_A)
        with mock.patch.object(service, "user_block_from_file", side_effect=RuntimeError("odd")):
            svc = self.make(running=False)
            svc.start_reading()
            self.drain(svc)
            self.assertGreater(svc.reader.state.session["events"], 0, "the last log is read all the same")
            self.assertFalse(svc._user_loaded)
            self.assertIsNotNone(svc.hub.latest)
            self.assertEqual((self.inst.data / "state.json").read_bytes(), before, "never saved over")
        self.assertGreaterEqual(svc.errors, 1)

    def test_timers_the_file_holds_are_removed_by_the_id_the_page_shows(self):
        self.write_state(json.dumps({"schema": 1, "user": {"timers": [timer("q1", "First"), timer("q1", "Second"),
                                                                     timer("bad id!", "Odd"), {"label": "no time"}]},
                                     "state": {}}))
        svc = self.started(RUN_A, running=False)
        shown = [x["id"] for x in board(svc)["timers"] if x["source"] == "quick"]
        self.assertEqual(len(set(shown)), 3)
        self.assertEqual(sorted("quick:" + x["id"] for x in svc.user_data["timers"]), sorted(shown), "stored as shown")
        for tid in shown:
            status, answer = svc._api_timer_remove(Req({"id": tid}))
            self.assertEqual((status, answer["removed"]), (200, True), tid)
        self.assertEqual([x for x in board(svc)["timers"] if x["source"] == "quick"], [])
        self.assertEqual(self.saved_user().get("timers"), [])
        self.assertIn("1 quick timer(s) the page could not show", self.log_text(svc))

    def test_the_block_is_bounded_and_what_is_left_out_logged_once(self):
        extra = {"k%02d" % i: i for i in range(40)}
        extra["big"] = "x" * 20000
        self.write_state(json.dumps({"schema": 1, "user": dict({"timers": [TIMER]}, **extra), "state": {}}))
        svc = self.started(RUN_A, running=False)
        self.assertEqual(sorted(k for k in svc.user_data if k not in ("timers", "view")),
                         ["k%02d" % i for i in range(config.MAX_USER_EXTRA_KEYS)])
        self.assertLess((self.inst.data / "state.json").stat().st_size, 64 * 1024, "the 20 KB key is not rewritten")
        self.assertEqual(self.log_text(svc).count("user block: left out"), 1)
        svc.close()
        self.write_state(json.dumps({"schema": 1, "user": {"one": "y" * (config.MAX_USER_EXTRA_BYTES + 1)},
                                     "state": {}}))
        again = self.started(RUN_A, running=False)
        self.assertNotIn("one", again.user_data, "a key over the size bound")

    def test_a_key_name_over_64_characters_is_left_out(self):
        """Round 2 of the mutation run: the name bound had no test."""
        block, left_out = service.user_block_from_file({"n" * 64: 1, "m" * 65: 2})
        self.assertEqual(block, {"n" * 64: 1})
        self.assertEqual(len(left_out), 1)
        self.assertIn("a key name over 64 characters", left_out[0])

    def test_adding_the_same_timer_twice_keeps_one(self):
        u = service.apply_user_op({}, ("add", TIMER))
        self.assertEqual(len(service.apply_user_op(u, ("add", TIMER))["timers"]), 1)


class Labels(FixCase):
    def test_a_label_needs_a_visible_character(self):
        """C: labels of only invisible characters were taken."""
        svc = self.started(RUN_A, running=False)
        for codes in ((0x200B, 0x200B), (0xFEFF,), (0x2060, 0x180E), (0xE0041, 0xE0042), (0x034F,), (0x00AD,),
                      (0x3000,), (0x20, 0x200D)):
            label = text_of(*codes)
            status, answer = svc._api_timer_add(Req({"label": label, "minutes": 5}))
            self.assertEqual(status, 400, ascii(label))
        for codes in ((0x200B, 0x54, 0x65, 0x61), (0xE9,), (0x37,), (0x21,), (0x2603,), (0x4E00,)):
            label = text_of(*codes)
            self.assertEqual(svc._api_timer_add(Req({"label": label, "minutes": 5}))[0], 200, ascii(label))


class UnmappedFile(FixCase):
    """J: unmapped.json was saved over after its one read had failed."""

    def test_never_saved_over_unread_and_merged_once_readable(self):
        um = self.inst.data / "unmapped.json"
        um.mkdir(parents=True)                     # cannot be opened as a file
        svc = self.started(lib.sample_bytes("built_unknown.log"), running=False)
        self.assertTrue(um.is_dir(), "never saved over")
        self.assertTrue(svc._unmapped_dirty, "the new entries wait in memory")
        um.rmdir()
        service.write_json(um, {"schema": 1, "contracts": {},
                                "locations": {"Earlier_Code": {"first_seen": "2026-01-01T00:00:00.000Z",
                                                               "session": "earlier"}}})
        svc._next_unmapped_try = 0.0
        svc.tick()
        data = strict_json(um.read_bytes())
        self.assertEqual(data["locations"]["Earlier_Code"]["first_seen"], "2026-01-01T00:00:00.000Z")
        self.assertIn("A Very Unusual Job", [e["title"] for e in data["contracts"].values()])
        self.assertFalse(svc._unmapped_dirty)

    def test_a_read_that_fails_once_is_not_followed_by_a_write(self):
        """Round 2 of the mutation run: in the test above the write fails too (a folder), so a
        write after a failed read went unseen. As in the review (finding J), the file is held at
        the read and free again at the write: nothing may be written before it has been read."""
        um = self.inst.data / "unmapped.json"
        self.inst.data.mkdir(parents=True, exist_ok=True)
        earlier = {"schema": 1, "contracts": {},
                   "locations": {"Earlier_Code": {"first_seen": "2026-01-01T00:00:00.000Z", "session": "earlier"}}}
        service.write_json(um, earlier)
        real = Service._read_data_file
        held = {"n": 0}

        def read(svc_self, path):
            if path.name == "unmapped.json" and held["n"] == 0:
                held["n"] += 1
                return service._UNREADABLE                # held without sharing at this one look
            return real(svc_self, path)
        with mock.patch.object(Service, "_read_data_file", read):
            svc = self.started(lib.sample_bytes("built_unknown.log"), running=False)
            svc._next_unmapped_try = 0.0
            svc.tick()                                    # the retry reads it and merges (if not done already)
        self.assertEqual(held["n"], 1, "the first look found it held")
        self.assertFalse(svc._unmapped_dirty)
        data = strict_json(um.read_bytes())
        self.assertIn("Earlier_Code", data["locations"], "the earlier session's entry is kept")
        self.assertIn("A Very Unusual Job", [e["title"] for e in data["contracts"].values()])

    def test_a_byte_order_mark_is_not_damage(self):
        um = self.inst.data / "unmapped.json"
        self.inst.data.mkdir(parents=True, exist_ok=True)
        um.write_bytes(b"\xef\xbb\xbf" + json.dumps({"schema": 1, "contracts": {}, "locations": {
            "Earlier_Code": {"first_seen": "2026-01-01T00:00:00.000Z", "session": "earlier"}}}).encode())
        self.started(lib.sample_bytes("built_unknown.log"), running=False)
        self.assertFalse((self.inst.data / "unmapped.damaged.json").exists())
        self.assertIn("Earlier_Code", strict_json(um.read_bytes())["locations"], "merged, not moved aside")

    def test_a_damaged_file_is_moved_aside(self):
        self.inst.data.mkdir(parents=True, exist_ok=True)
        (self.inst.data / "unmapped.json").write_bytes(b"not json")
        self.started(lib.sample_bytes("built_unknown.log"), running=False)
        self.assertEqual((self.inst.data / "unmapped.damaged.json").read_bytes(), b"not json")
        self.assertTrue(strict_json((self.inst.data / "unmapped.json").read_bytes())["contracts"])

    def test_locations_are_bounded(self):
        svc = self.started(lib.sample_bytes("built_unknown.log"), running=False)
        with mock.patch.object(config, "MAX_UNMAPPED", 3):
            state = json.loads(svc.hub.latest)["state"]
            for i in range(6):
                state["session"]["last_event"] = "2030-01-01T00:00:0%d.000Z" % i
                state["unmapped"] = ["Code_%d" % i]
                svc._note_unmapped(state, {"unmapped_contracts": []})
        um = strict_json((self.inst.data / "unmapped.json").read_bytes())
        self.assertEqual(sorted(um["locations"]), ["Code_3", "Code_4", "Code_5"])

    def test_texts_are_cleaned_and_go_through_the_name_scrubber_when_written(self):
        svc = self.started(lib.sample_bytes("built_unknown.log"), running=False)
        state = json.loads(svc.hub.latest)["state"]
        esc, rlo = chr(0x1B), chr(0x202E)

        def scrubber(obj):                          # stands in for the state's: hides one name, cleans nothing
            return json.loads(json.dumps(obj).replace("SecretHandle", "another player"))
        with mock.patch.object(svc.reader.state, "scrub", side_effect=scrubber):
            svc._note_unmapped(state, {"unmapped_contracts": [
                {"contract": "C1", "generator": None, "title": "Hunt SecretHandle " + esc + "[31m" + rlo}]})
        um = strict_json((self.inst.data / "unmapped.json").read_bytes())
        title = next(e["title"] for e in um["contracts"].values() if e["contract"] == "C1")
        self.assertEqual(title, "Hunt another player [31m")


class StopAndChanges(FixCase):
    """F: the last save ran without the lock and could overwrite a change already answered 200."""

    def test_a_change_after_the_stop_is_asked_for_gets_503(self):
        svc = self.started(RUN_A, running=False)
        svc.request_stop()
        for fn, body in ((svc._api_timer_add, {"label": "x", "minutes": 5}), (svc._api_view, {"view": "mining"}),
                         (svc._api_live, {}), (svc._api_timer_remove, {"id": "quick:q1"})):
            self.assertEqual(fn(Req(body)), (503, {"error": "shutting down"}))
        self.assertEqual(svc.user_data, {})

    def test_a_change_holding_the_lock_at_the_stop_is_answered_and_saved(self):
        self.inst.write_log(RUN_A)
        svc = self.make(running=False, process_check_seconds=10.0)
        inside, go = threading.Event(), threading.Event()
        real = service.boardlib.add_quick_timer

        def held(*a, **kw):
            inside.set()
            go.wait(10)
            return real(*a, **kw)
        t, out = run_in_thread(svc)
        res = {}
        try:
            run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
            port, token = run["port"], run["token"]
            self.assertTrue(h.wait_until(lambda: answers(port), 5))
            with mock.patch.object(service.boardlib, "add_quick_timer", side_effect=held):
                w = threading.Thread(target=lambda: res.setdefault(
                    "change", post(port, token, "/api/timers/add", {"label": "at the stop", "minutes": 5})))
                w.start()
                self.assertTrue(inside.wait(5), "the change holds the lock")
                s = threading.Thread(target=lambda: res.setdefault(
                    "stop", post(port, token, "/api/shutdown", {"reason": "test"})))
                s.start()
                self.assertTrue(h.wait_until(lambda: svc._closing, 5))
                time.sleep(0.3)                         # the last save is waiting for the lock now
                go.set()
                w.join(15)
                s.join(15)
        finally:
            go.set()
            svc.request_stop()
            t.join(15)
        self.assertEqual(res["change"][0], 200, res["change"][2][:200])
        self.assertEqual(res["stop"][0], 200)
        self.assertEqual(out.get("code"), service.EXIT_OK)
        self.assertIn("at the stop", [x["label"] for x in self.saved_user()["timers"]], "answered 200: on disk")

    def test_the_last_save_waits_for_a_change_made_while_saves_were_failing(self):
        """Round 2 of the mutation run: the test above passes without the last save's lock,
        because that change saves itself. A change made while saves are failing does not (only
        the loop retries), so the last save is the one that writes it: it must wait for the
        change and take its snapshot after it, or the change is answered 200 and lost."""
        svc = self.started(RUN_A, running=False)
        self.assertFalse(svc._unsaved)
        svc._save_failing = True                      # the last save failed; the disk works again
        inside, go = threading.Event(), threading.Event()
        real = service.boardlib.add_quick_timer

        def held(*a, **kw):
            inside.set()
            go.wait(10)
            return real(*a, **kw)
        res = {}
        with mock.patch.object(service.boardlib, "add_quick_timer", side_effect=held):
            w = threading.Thread(target=lambda: res.setdefault(
                "change", svc._api_timer_add(Req({"label": "while failing", "minutes": 5}))))
            w.start()
            self.assertTrue(inside.wait(5), "the change holds the lock")
            s = threading.Thread(target=svc._last_save_at_stop)
            s.start()
            time.sleep(0.3)
            self.assertTrue(s.is_alive(), "the last save waits for the change")
            go.set()
            w.join(10)
            s.join(10)
        self.assertEqual(res["change"][0], 200)
        self.assertEqual([x["label"] for x in self.saved_user()["timers"]], ["while failing"])

    def test_the_last_save_gives_up_on_a_lock_held_too_long(self):
        svc = self.started(RUN_A, running=False)
        held, release = threading.Event(), threading.Event()

        def holder():
            with svc._lock:
                held.set()
                release.wait(10)
        th = threading.Thread(target=holder)
        th.start()
        try:
            self.assertTrue(held.wait(5))
            with mock.patch.object(config, "SHUTDOWN_LOCK_SECONDS", 0.3):
                t0 = time.monotonic()
                svc._last_save_at_stop()
                took = time.monotonic() - t0
        finally:
            release.set()
            th.join(5)
        self.assertGreaterEqual(took, 0.25)
        self.assertLess(took, 5)
        self.assertIn("the last save is skipped", self.log_text(svc))

    def test_a_write_that_never_returns_does_not_hang_the_stop(self):
        """The review's second round: the last save waited on the write in flight without a
        bound. A write of state.json that never returns: the stop goes on after its bound."""
        svc = self.started(RUN_A, running=False)
        svc._change_user(("add", timer("q5", "unsaved")))
        svc._unsaved = True
        never = threading.Event()
        real = service.write_json

        def stuck(path, obj, indent=1):
            if path.name == "state.json":
                never.wait(20)
            return real(path, obj, indent)
        try:
            with mock.patch.object(service, "write_json", side_effect=stuck), \
                    mock.patch.object(config, "SHUTDOWN_SAVE_SECONDS", 0.3):
                s = threading.Thread(target=svc._last_save_at_stop)
                t0 = time.monotonic()
                s.start()
                s.join(5)
                alive, took = s.is_alive(), time.monotonic() - t0
        finally:
            never.set()
            h.wait_until(lambda: svc._written_seq >= svc._snap_seq, 5)   # the left-over write ends before cleanup
        self.assertFalse(alive, "the stop did not hang")
        self.assertGreaterEqual(took, 0.25)
        self.assertIn("the last save did not end in", self.log_text(svc))

    def test_the_last_save_writes_what_the_loop_had_not_saved_yet(self):
        """The save at shutdown happens: what the loop read since its last 10 s save is on disk."""
        svc = self.started(MINING_CUT, running=True)
        before = service.read_json(svc.paths.state)["state"]["session"]["events"]
        self.inst.write_log(RUN_A[len(MINING_CUT):], "ab")
        svc._last_save = svc.mono()                      # the 10 s save is not due on this turn
        svc.tick()
        now = svc.reader.state.session["events"]
        self.assertGreater(now, before)
        self.assertEqual(service.read_json(svc.paths.state)["state"]["session"]["events"], before, "not saved yet")
        svc._last_save_at_stop()
        self.assertEqual(service.read_json(svc.paths.state)["state"]["session"]["events"], now)


class SlowDisk(FixCase):
    """E: every change saved state.json under the lock, so a slow disk stalled the loop and other
    changes waited past 5 s for a 503."""

    def test_a_slow_save_holds_no_lock_and_changes_share_a_write(self):
        svc = self.started(RUN_A, running=False)
        real = service.write_json
        writes = []

        def slow(path, obj, indent=1):
            if path.name == "state.json":
                writes.append(time.monotonic())
                time.sleep(0.6)
            return real(path, obj, indent)
        res = []
        with mock.patch.object(service, "write_json", side_effect=slow):
            ths = [threading.Thread(target=lambda i=i: res.append(
                (svc._api_timer_add(Req({"label": "t%d" % i, "minutes": 5}))[0], time.monotonic()))) for i in range(5)]
            t0 = time.monotonic()
            for x in ths:
                x.start()
            time.sleep(0.2)
            self.assertTrue(svc._lock.acquire(timeout=0.2), "no write holds the lock: the loop can turn")
            svc._lock.release()
            for x in ths:
                x.join(10)
        self.assertEqual(sorted(s for s, _ in res), [200] * 5)
        self.assertLessEqual(len(writes), 3, "changes made together share writes (%d)" % len(writes))
        self.assertLess(max(t for _, t in res) - t0, 2.5, "no change waited for every other change's write")
        self.assertEqual(sorted(x["label"] for x in self.saved_user()["timers"]), ["t%d" % i for i in range(5)])

    def test_the_loops_own_slow_save_holds_no_lock(self):
        """Round 2 of the mutation run: only the changes' saves were tested. The loop's turn
        takes its snapshot under the lock and writes it after: a change meanwhile is not held up."""
        svc = self.started(MINING_CUT, running=True)
        self.inst.write_log(RUN_A[len(MINING_CUT):], "ab")
        svc._last_save = svc.mono() - 1e6                # the 10 s save is due on this turn
        real = service.write_json
        writing = threading.Event()

        def slow(path, obj, indent=1):
            if path.name == "state.json":
                writing.set()
                time.sleep(0.8)
            return real(path, obj, indent)
        with mock.patch.object(service, "write_json", side_effect=slow):
            t = threading.Thread(target=svc.tick)
            t.start()
            self.assertTrue(writing.wait(5), "the turn saves")
            got = svc._lock.acquire(timeout=0.3)
            if got:
                svc._lock.release()
            t.join(10)
        self.assertTrue(got, "the loop's write is made outside the lock")
        self.assertEqual(service.read_json(svc.paths.state)["state"]["session"]["events"],
                         svc.reader.state.session["events"], "and it is on disk")

    def test_an_older_snapshot_is_never_written_after_a_newer_one(self):
        svc = self.started(RUN_A, running=False)
        with svc._lock:
            svc._change_user(("add", timer("q7", "older")))
            svc._publish(svc._flags(svc.clock.now()), svc.clock.now())
            older = svc._take_snapshot()
            svc._change_user(("add", timer("q8", "newer")))
            svc._unsaved = True
            newer = svc._take_snapshot()
        self.assertTrue(svc._write_snapshot(newer))
        self.assertTrue(svc._write_snapshot(older), "already on disk: nothing written")
        self.assertEqual([x["label"] for x in self.saved_user()["timers"]], ["older", "newer"])


class FirstRead(FixCase):
    """G: a change made before the first read published a board built on an empty state."""

    CHANGES = (("_api_timer_add", {"label": "x", "minutes": 5}), ("_api_view", {"view": "cargo"}),
               ("_api_live", {}), ("_api_timer_remove", {"id": "quick:q1"}))

    def test_no_change_before_the_first_read(self):
        self.inst.write_log(MINING_CUT)
        svc = self.make(running=True)
        for name, body in self.CHANGES:             # the server answers before start_reading even ran
            self.assertEqual(getattr(svc, name)(Req(body))[0], 503, name)
        svc.start_reading()
        for name, body in self.CHANGES:
            self.assertEqual(getattr(svc, name)(Req(body))[0], 503, name)
        self.assertIsNone(svc.hub.latest, "nothing was published")
        self.assertEqual(svc.user_data, {})
        self.drain(svc)
        for name, body in self.CHANGES:
            self.assertEqual(getattr(svc, name)(Req(body))[0], 200, name)

    def test_a_last_log_that_cannot_be_read_does_not_lock_the_page_out(self):
        """Round 2 of the mutation run: no game, and the last log's read fails at the start and
        again on the next turn. The first read then counts as done: changes are taken, or the
        page could change nothing for as long as the log stays unreadable."""
        self.inst.write_log(MINING_CUT)
        svc = self.make(running=False)
        with mock.patch.object(svc, "_read_to_end", side_effect=OSError("held")):
            with self.assertRaises(OSError):
                svc.start_reading()
            self.assertEqual(svc._api_timer_add(Req({"label": "x", "minutes": 5}))[0], 503,
                             "the retry on the next turn comes first")
            with self.assertRaises(OSError):
                svc.tick()
        status, answer = svc._api_timer_add(Req({"label": "after", "minutes": 5}))
        self.assertEqual(status, 200, answer)
        self.assertEqual([x["label"] for x in self.saved_user()["timers"]], ["after"])

    def test_a_turn_that_raises_after_the_read_does_not_lock_the_page_out(self):
        """The review's second round: the read reaches the end, then a later step of the turn
        raises on every turn (`_flags` here). The first read is done all the same."""
        self.inst.write_log(MINING_CUT)
        svc = self.make(running=True)
        svc.start_reading()
        with mock.patch.object(svc, "_flags", side_effect=RuntimeError("a later step")):
            for _ in range(3):
                with self.assertRaises(RuntimeError):
                    svc.tick()
            self.assertTrue(svc._first_read_done)
            status, answer = svc._api_timer_add(Req({"label": "taken", "minutes": 5}))
        self.assertEqual(status, 200, answer)
        self.assertEqual(svc.user_data["timers"][-1]["label"], "taken")


class FailedBoards(FixCase):
    """H: a payload json could not write sent nothing at all. And the guards the mutation run found
    untested: the minute's retry of a failed board, and the fallback board's shape."""

    def test_a_payload_json_cannot_write_becomes_the_fallback_board(self):
        self.inst.write_log(RUN_A)
        real = service.boardlib.build

        def odd(*a, **kw):
            p = real(*a, **kw)
            p["alerts"] = [{"id": {1, 2}}]          # a set: json cannot write it
            return p
        with mock.patch.object(service.boardlib, "build", side_effect=odd):
            svc = self.make(running=False)
            svc.start_reading()
        b = board(svc)
        self.assertEqual((b["problems"], b["view"]["rule"]), (["service: TypeError"], "error"))
        self.assertAlmostEqual(svc._board_next_ms / 1000.0, svc.clock.now() + 60, delta=1)
        self.assertEqual(svc._api_timer_add(Req({"label": "x", "minutes": 5}))[0], 200)
        self.assertEqual(board(svc)["problems"], [], "built again with the next input change")

    def test_a_failed_board_is_built_again_a_minute_later_and_not_before(self):
        self.inst.write_log(RUN_A)
        clock = Clock(time.time())
        with mock.patch.object(service.boardlib, "build", side_effect=RuntimeError("broken")):
            svc = self.make(running=False, clock=clock, process_check_seconds=10.0)
            svc.start_reading()
            self.assertEqual(svc._board_next_ms, int(round((clock.t + 60) * 1000)))
            builds = svc.board_builds
            clock.t += 30
            svc.tick()
            self.assertEqual(svc.board_builds, builds, "not before the minute")
        clock.t += 31
        svc.tick()
        self.assertEqual(svc.board_builds, builds + 1)
        self.assertEqual(board(svc)["problems"], [])

    def test_the_fallback_board_has_the_keys_of_any_other(self):
        svc = self.started(RUN_A, running=False)
        normal = board(svc)
        fb = service.fallback_board(svc.plans, RuntimeError("x"))
        # Plan DX §5.3: the failed shapes keep theirs, without `alerts_dismissed` and the plan's
        # `notice_key`, `notice_shown`, `notice_dropped` (no x is drawn on them).
        self.assertEqual(sorted(fb), sorted(set(normal) - {"alerts_dismissed"} | {"hands"}))   # stage K4: lifted out of the message's board
        dx = {"plan": {"notice_key", "notice_shown", "notice_dropped"}, "view": set()}
        for k in ("view", "plan"):
            self.assertEqual(sorted(fb[k]), sorted(set(normal[k]) - dx[k]), k)
        for k in ("alerts", "timers", "unmapped_contracts", "problems"):
            self.assertIsInstance(fb[k], list, k)

    def test_problem_sets_logged_are_bounded(self):
        svc = self.started(RUN_A, running=False)
        with mock.patch.object(config, "MAX_PROBLEM_SETS", 2):
            for i in range(5):
                svc._log_problems(["p%d" % i])
        log = self.log_text(svc)
        self.assertEqual(log.count("the board left parts out"), 2)
        self.assertEqual(log.count("different sets of problems"), 1)


class LockAndCatchUp(FixCase):
    """The mutation run: the lock could be removed from the changes, or its timeout, and a change
    during a catch-up could publish, and no test failed."""

    def test_a_change_waits_for_the_lock_and_gives_up_after_its_timeout(self):
        svc = self.started(RUN_A, running=False)
        held, release = threading.Event(), threading.Event()

        def holder():
            with svc._lock:
                held.set()
                release.wait(10)
        th = threading.Thread(target=holder)
        th.start()
        self.assertTrue(held.wait(5))
        res = {}
        with mock.patch.object(config, "CHANGE_LOCK_SECONDS", 0.3):
            t0 = time.monotonic()
            w = threading.Thread(target=lambda: res.setdefault(
                "r", (svc._api_timer_add(Req({"label": "x", "minutes": 5})), time.monotonic())))
            w.start()
            w.join(3)
            alive = w.is_alive()
        release.set()
        th.join(5)
        w.join(5)
        self.assertFalse(alive, "it gave up after its timeout")
        (status, answer), t1 = res["r"]
        self.assertEqual(status, 503, "it waited for the lock")
        self.assertGreaterEqual(t1 - t0, 0.25)
        self.assertNotIn("timers", svc.user_data)

    def test_a_change_during_a_catch_up_publishes_nothing_half_read(self):
        self.inst.write_log(MINING_CUT)
        svc = self.make(running=True)
        svc.mono = Mono(1000.0)
        svc.start_reading()
        self.drain(svc)
        with mock.patch.object(config, "READ_BUDGET", 2048):
            self.inst.write_log(RUN_A[len(MINING_CUT):], "ab")
            self.assertTrue(svc.tick(), "catching up")
            published, latest = svc.publishes, svc.hub.latest
            self.assertEqual(svc._api_timer_add(Req({"label": "during", "minutes": 5}))[0], 200)
            self.assertEqual((svc.publishes, svc.hub.latest), (published, latest), "nothing half-read went out")
            self.drain(svc, 400)
        self.assertIn("during", svc.hub.latest)
        self.assertEqual([x["label"] for x in self.saved_user()["timers"]], ["during"])

    def test_no_pick_during_a_catch_up_after_the_first_read(self):
        """Round 2 of the mutation run: with the first-read gate in front, the old catch-up test
        no longer reached the pick's own check. After the first read a large piece of log (a flood
        mid-session) makes a catch-up again: a pick then is refused with its own reason, other
        changes are taken, and the pick is taken once caught up."""
        self.inst.write_log(MINING_CUT)
        svc = self.make(running=True)
        svc.mono = Mono(1000.0)
        svc.start_reading()
        self.drain(svc)
        self.assertTrue(svc._first_read_done)
        with mock.patch.object(config, "READ_BUDGET", 2048):
            self.inst.write_log(RUN_A[len(MINING_CUT):], "ab")
            self.assertTrue(svc.tick(), "catching up")
            self.assertEqual(svc._api_view(Req({"view": "travel"})),
                             (503, {"error": "still reading the log: pick again in a moment"}))
            self.assertIsNone(svc.user_data.get("view"))
            self.assertEqual(svc._api_timer_add(Req({"label": "taken", "minutes": 5}))[0], 200)
            self.drain(svc, 400)
        status, answer = svc._api_view(Req({"view": "travel"}))
        self.assertEqual(status, 200)
        self.assertTrue(answer["view"]["picked"])

    def test_a_saved_pick_is_not_dropped_on_a_half_read_state_after_a_restart(self):
        svc = self.started(MINING_CUT)
        self.assertEqual(svc._api_view(Req({"view": "refinery"}))[0], 200)
        svc.close()
        with mock.patch.object(config, "READ_BUDGET", 1024):
            again = self.make(running=True)
            again.mono = Mono(5000.0)
            again.start_reading()
            half_read = 0
            while True:
                again.mono.t += config.CATCH_UP_PUBLISH_SECONDS     # a half-read message each turn
                busy = again.tick()
                half_read += busy
                if not busy:
                    break
        self.assertGreater(half_read, 3)
        b = board(again)
        self.assertEqual((b["view"]["name"], b["view"]["picked"]), ("refinery", True))
        self.assertNotIn("dropped", self.log_text(again))

    def test_live_while_state_json_is_unread_drops_the_file_pick_later(self):
        self.inst.write_log(RUN_A)
        folder = self.inst.data / "state.json"
        folder.mkdir(parents=True)
        svc = self.make(running=False, state_save_seconds=2.0)
        svc.start_reading()
        self.assertFalse(svc._user_loaded)
        self.assertEqual(svc._api_live(Req({})), (200, {"ok": True, "had_pick": False,
                                                       "view": {"name": "idle", "auto": "idle", "picked": False}}))
        folder.rmdir()
        # The reference pick, which no change of context drops (round 2 of the mutation run: a
        # mining pick was dropped by its context anyway, so the test passed with the op unrecorded).
        service.write_json(folder, {"schema": 1, "state": {},
                                    "user": {"view": {"view": "reference", "context": "reference", "at": None}}})
        svc._next_user_try = 0.0
        svc.tick()
        self.assertTrue(svc._user_loaded)
        self.assertNotIn("view", svc.user_data, "Live was asked for: the file's pick goes")
        self.assertNotIn("view", self.saved_user())
        self.assertNotEqual(board(svc)["view"]["name"], "reference")

    def test_changes_kept_for_an_unread_file_are_bounded(self):
        self.inst.write_log(RUN_A)
        (self.inst.data / "state.json").mkdir(parents=True)
        svc = self.make(running=False)
        svc.start_reading()
        with mock.patch.object(config, "MAX_USER_OPS", 3):
            for i in range(5):
                self.assertEqual(svc._api_timer_add(Req({"label": "t%d" % i, "minutes": 5}))[0], 200)
        self.assertEqual([op[1]["label"] for op in svc._user_ops], ["t2", "t3", "t4"])


class LoopTurns(FixCase):
    """I: every change ran a whole loop turn, with a poll of the log while the game runs."""

    def test_a_change_runs_no_turn_of_the_loop(self):
        self.inst.write_log(RUN_A)
        svc = self.make(running=True, process_check_seconds=10.0, poll_seconds=1.0)
        turns = []
        real = svc.tick

        def counted():
            turns.append(time.monotonic())
            return real()
        svc.tick = counted
        t, out = run_in_thread(svc)
        try:
            run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
            port, token = run["port"], run["token"]
            self.assertTrue(h.wait_until(lambda: answers(port), 5))
            n0, t0 = len(turns), time.monotonic()
            for i in range(40):
                self.assertEqual(post(port, token, "/api/timers/add", {"label": "t%d" % i, "minutes": 5})[0], 200)
            dt = time.monotonic() - t0
            n = len(turns) - n0
        finally:
            svc.request_stop()
            t.join(15)
        self.assertLessEqual(n, dt + 2, "%d turns in %.1f s for 40 changes: about one a second" % (n, dt))


class StatusPrivacy(FixCase):
    def test_status_shows_no_profile_folder_and_counts_withheld_notices(self):
        svc = self.started(RUN_A, running=False)
        home = os.path.normcase(os.path.normpath(os.environ.get("USERPROFILE") or os.path.expanduser("~")))
        st = svc.status()
        self.assertNotIn(home, os.path.normcase(json.dumps(st).replace("\\\\", "\\")))
        if os.path.normcase(sys.executable).startswith(home):
            self.assertTrue(st["python"].startswith("%USERPROFILE%"), st["python"])
        self.assertEqual(service.shown_path(os.path.join(home, "x", "y.exe")), os.path.join("%USERPROFILE%", "x", "y.exe"))
        self.assertEqual(service.shown_path(os.path.join(home + "x", "y")), os.path.join(home + "x", "y"),
                         "only the folder itself, not a name that starts like it")
        self.assertIn("withheld", st["session"])
        self.assertEqual(st["session"]["withheld_tips"], 0)       # the tip-shaped ones (round 5)


# ---------------------------------------------------------------------------- the base color
# Stage A: settings and service.

GREEN, RED, BLUE = "0,255,0", "255,0,0", "0,0,255"
_MTIME = [1_700_000_000 * 10 ** 9]


def write_config(data_dir, content):
    """data/config.json with `content` (an object as JSON, or bytes as they are), its time set to
    a new value each call: two writes of one size within the same tick of the file clock would
    otherwise share a signature."""
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / config.CONFIG_NAME
    raw = content if isinstance(content, bytes) else json.dumps(content).encode("utf-8")
    path.write_bytes(raw)
    _MTIME[0] += 10 ** 9
    os.utime(path, ns=(_MTIME[0], _MTIME[0]))
    return path


def sent_theme(svc):
    return json.loads(svc.hub.latest)["service"]["theme"]


def css_rev(css):
    m = re.search(r"--theme-rev:(r[0-9a-f]{12});", css)
    return m.group(1) if m else None


def sheet_of(base, appearance="dark"):
    """(rev, text) of /theme.css for a base ("r,g,b") under an appearance: both looks' tokens."""
    rgb = theme.parse_base(base)
    return theme.sheet(theme.derive(rgb)["tokens"], theme.derive(rgb, theme.LIGHT)["tokens"], appearance)


def block_of(base, appearance="dark", fixed=False):
    """service.theme in the message for a base and an appearance; `fixed` is true under --base
    (settings stage S3)."""
    rgb = theme.parse_base(base)
    d, lt = theme.derive(rgb), theme.derive(rgb, theme.LIGHT)
    return {"base": base, "rev": sheet_of(base, appearance)[0], "accent": "look" if d["hue"] is None else "base",
            "pale": d["pale"], "pale_light": lt["pale"], "appearance": appearance, "fixed": fixed}


class ThemeSettings(unittest.TestCase):
    """load_settings and its one reader of config.json."""

    def load(self, content):
        with lib.TempDir() as d:
            write_config(d, content)
            return config.load_settings(d)

    def test_each_accepted_form_gives_the_canonical_text(self):
        for value, want in (("0,255,0", GREEN), ("rgb(0, 255, 0)", GREEN), ("#00ff00", GREEN), ([0, 255, 0], GREEN),
                            (" 0 255 0 ", GREEN), ("000,255,000", GREEN), ("RGB(255 0 0)", RED)):
            s, notes = self.load({"theme": {"base": value}})
            self.assertEqual(s["theme"]["base"], want, value)
            self.assertEqual(notes, [], value)

    def test_a_refused_one_gives_the_default_and_a_note(self):
        """A refused theme.base names itself; a `theme` that is not an object names the group."""
        for theme_value, named in (({"base": "blue"}, "theme.base"), ({"base": [0, 0, 255.0]}, "theme.base"),
                                   ({"base": "256,0,0"}, "theme.base"), ({"base": 5}, "theme.base"),
                                   ({"base": None}, "theme.base"), ({"base": "0,0,255,0"}, "theme.base"),
                                   ("0,255,0", "theme"), ([0, 255, 0], "theme"), (None, "theme")):
            s, notes = self.load({"theme": theme_value, "port": 50001})
            self.assertEqual(s["theme"]["base"], BLUE, theme_value)
            self.assertEqual(s["theme"]["appearance"], "dark", theme_value)
            self.assertEqual(s["port"], 50001, "the other settings are still read")
            self.assertEqual(len(notes), 1, (theme_value, notes))
            self.assertIn("setting '%s' has the wrong type" % named, notes[0])

    def test_the_appearance_in_its_three_words(self):
        for word in ("dark", "light", "system"):
            s, notes = self.load({"theme": {"base": GREEN, "appearance": word}})
            self.assertEqual(s["theme"], {"base": GREEN, "appearance": word})
            self.assertEqual(notes, [], word)
        s, notes = self.load({"theme": {"base": GREEN}})
        self.assertEqual(s["theme"], {"base": GREEN, "appearance": "dark"}, "absent: the default")
        self.assertEqual(config.DEFAULTS["theme"], {"base": BLUE, "appearance": "dark"})

    def test_a_refused_appearance_is_dark_and_leaves_the_base(self):
        """Each key of a group is judged alone."""
        for bad in ("Light", "LIGHT", " light", "light ", "auto", "", None, 1, True, ["light"], {"light": 1}, "dark light"):
            s, notes = self.load({"theme": {"base": GREEN, "appearance": bad}})
            self.assertEqual(s["theme"], {"base": GREEN, "appearance": "dark"}, repr(bad))
            self.assertEqual(notes, ["setting 'theme.appearance' must be one of 'dark', 'light', 'system'; using 'dark'"],
                             repr(bad))

    def test_a_refused_base_leaves_the_appearance(self):
        s, notes = self.load({"theme": {"base": "blue", "appearance": "light"}})
        self.assertEqual(s["theme"], {"base": BLUE, "appearance": "light"})
        self.assertEqual(notes, ["setting 'theme.base' has the wrong type or is out of range; using '0,0,255'"])
        s, notes = self.load({"theme": {"base": "blue", "appearance": "nope"}})
        self.assertEqual(s["theme"], {"base": BLUE, "appearance": "dark"})
        self.assertEqual(len(notes), 2, "one note for each key")

    def test_every_group_is_judged_key_by_key(self):
        """Not only the theme: a bad key of the window group takes its own default and leaves the
        other (the whole group was refused before)."""
        s, notes = self.load({"window": {"browser": "msedge", "profile": 5}, "terminal": {"enabled": "yes"}})
        self.assertEqual(s["window"], dict(config.DEFAULTS["window"], browser="msedge"))
        self.assertEqual(s["terminal"], config.DEFAULTS["terminal"])   # stage 4b-B: the block has twelve keys
        self.assertEqual(sorted(notes), ["setting 'terminal.enabled' has the wrong type or is out of range; using False",
                                         "setting 'window.profile' has the wrong type or is out of range; using None"])

    def test_theme_setting_judges_each_key_alone(self):
        default = {"base": BLUE, "appearance": "dark"}
        self.assertEqual(config.theme_setting({}), (default, False, []))
        self.assertEqual(config.theme_setting({"theme": {"appearance": "light"}}),
                         ({"base": BLUE, "appearance": "light"}, False, []))
        self.assertEqual(config.theme_setting({"theme": {"base": "#00FF00", "appearance": "system"}}),
                         ({"base": GREEN, "appearance": "system"}, True, []))
        vals, given, notes = config.theme_setting({"theme": {"base": "blue", "appearance": "light"}})
        self.assertEqual((vals, given, len(notes)), ({"base": BLUE, "appearance": "light"}, False, 1))
        vals, given, notes = config.theme_setting({"theme": {"base": GREEN, "appearance": 0}})
        self.assertEqual((vals, given, len(notes)), ({"base": GREEN, "appearance": "dark"}, True, 1))
        self.assertEqual(config.theme_setting({"theme": "light"}), (default, False, [
            "setting 'theme' has the wrong type or is out of range; using {'base': '0,0,255', 'appearance': 'dark'}"]))

    def test_theme_setting_under_the_flag(self):
        """With --base the file's base is neither read nor judged, the base is the flag's, and a
        refused theme names the flag's base (the review T049's F7)."""
        flagged = {"base": RED, "appearance": "dark"}
        self.assertEqual(config.theme_setting({}, RED), (flagged, False, []))
        self.assertEqual(config.theme_setting({"theme": {"base": "blue", "appearance": "light"}}, RED),
                         ({"base": RED, "appearance": "light"}, False, []), "the file's base is not judged")
        self.assertEqual(config.theme_setting({"theme": {"base": GREEN}}, RED), (flagged, False, []))
        vals, given, notes = config.theme_setting({"theme": {"appearance": "auto"}}, RED)
        self.assertEqual((vals, given), (flagged, False))
        self.assertEqual(notes, ["setting 'theme.appearance' must be one of 'dark', 'light', 'system'; using 'dark'"])
        self.assertEqual(config.theme_setting({"theme": ["light"]}, RED), (flagged, False, [
            "setting 'theme' has the wrong type or is out of range; using {'base': '255,0,0', 'appearance': 'dark'}"]))
        self.assertEqual(config.DEFAULTS["theme"], {"base": BLUE, "appearance": "dark"}, "the defaults untouched")

    def test_a_file_with_a_byte_order_mark_is_read(self):
        s, notes = self.load(b"\xef\xbb\xbf" + json.dumps({"port": 50001, "theme": {"base": GREEN}}).encode("utf-8"))
        self.assertEqual(notes, [])
        self.assertEqual((s["port"], s["theme"]["base"]), (50001, GREEN))

    def test_too_large_and_too_deep_give_the_defaults_and_raise_nothing(self):
        big = b'{"port": 50001, "_pad": "' + b"x" * config.MAX_CONFIG_BYTES + b'"}'
        self.assertGreater(len(big), config.MAX_CONFIG_BYTES + 1)
        just_over = b" " * (config.MAX_CONFIG_BYTES - 14) + b'{"port": 50001}'   # 1 MB and one byte
        self.assertEqual(len(just_over), config.MAX_CONFIG_BYTES + 1)
        deep = b"[" * 100_000 + b"]" * 100_000
        deep_obj = b'{"port": 50001, "x": ' + b"[" * 100_000 + b"]" * 100_000 + b"}"
        for raw, why in ((big, "larger than"), (just_over, "larger than"), (deep, "nested too deep"),
                         (deep_obj, "nested too deep"), (b"[1, 2", "not JSON"), (b"\xff\xfe{}", "not UTF-8"),
                         (b"[1]", "not a JSON object")):
            s, notes = self.load(raw)
            # Every default but the telemetry stream's, which a damaged file turns off (the user's
            # decision, 2026-11-29: tests/test_readouts_service.py, TheSwitch), and the rig's buttons',
            # off by default and off with the reason then (stage M2: tests/test_riginput_service.py).
            self.assertEqual({k: v for k, v in s.items() if k not in ALONE},
                             {k: v for k, v in config.DEFAULTS.items() if k not in ALONE}, why)
            self.assertIs(s["telemetry"]["enabled"], False, why)
            self.assertIn(why, s["telemetry"]["refused"])
            self.assertIs(s["rig_input"]["enabled"], False, why)
            self.assertIn(why, s["rig_input"]["refused"])
            self.assertIs(s["alerts"]["stream"], False, why)            # stage EA, as the others
            self.assertIn(why, s["alerts"]["refused"])
            self.assertEqual(len(notes), 1, (why, notes))
            self.assertIn(why, notes[0])
        exact = b" " * (config.MAX_CONFIG_BYTES - 14) + b'{"port":50001}'           # exactly 1 MB is read
        self.assertEqual(len(exact), config.MAX_CONFIG_BYTES)
        self.assertEqual(self.load(exact)[0]["port"], 50001)

    def test_at_most_1_mb_and_one_byte_is_read(self):
        """A 100 MB config.json costs no 100 MB of memory: the reader asks for the bound and one
        byte, whatever the file's size."""
        asked = []
        real = open

        class Recording:
            def __init__(self, f):
                self.f = f

            def read(self, n=-1):
                asked.append(n)
                return self.f.read(n)

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                self.f.close()

        with lib.TempDir() as d:
            path = write_config(d, b" " * (3 * config.MAX_CONFIG_BYTES) + b"{}")
            with mock.patch.object(config, "open", create=True, new=lambda *a, **kw: Recording(real(*a, **kw))):
                kind, why = config.read_config(path)
        self.assertEqual((kind, why), ("damaged", "larger than 1024 KB"))
        self.assertEqual(asked, [config.MAX_CONFIG_BYTES + 1])

    def test_a_folder_in_its_place_gives_the_defaults(self):
        with lib.TempDir() as d:
            (d / config.CONFIG_NAME).mkdir()
            s, notes = config.load_settings(d)
            # Every default but the telemetry stream's, which a file that cannot be read turns off
            # (the user's decision, 2026-11-29: tests/test_readouts_service.py, TheSwitch), and the
            # rig's buttons', off with the reason then (stage M2).
            self.assertEqual(s["telemetry"]["enabled"], False)
            self.assertEqual(s["rig_input"]["enabled"], False)
            self.assertIn("could not be read", s["rig_input"]["refused"])
            self.assertEqual({k: v for k, v in s.items() if k not in ALONE},
                             {k: v for k, v in config.DEFAULTS.items() if k not in ALONE})
            self.assertEqual(len(notes), 1)
            self.assertIn("could not be read", notes[0])

    def test_the_reader_never_raises(self):
        with lib.TempDir() as d:
            for raw in (b"", b"\x00" * 100, b'{"a": NaN}', b'{"a": 1e999}', b'"\\ud800"', b"{" * 50_000):
                kind, value = config.read_config(write_config(d, raw))
                self.assertIn(kind, ("object", "damaged"), raw[:20])
            self.assertEqual(config.read_config(d / "nothing.json"), ("missing", None))
            self.assertEqual(config.config_signature(d / "nothing.json"), "missing")
            self.assertIsNone(config.config_signature(d), "a folder has no signature")


class ThemeSheet(WiringCase):
    """GET /theme.css on a running instance."""

    def test_the_sheet_route(self):
        write_config(self.inst.data, {"theme": {"base": GREEN}})
        self.inst.write_log(RUN_A)
        svc = self.make(running=False)
        t, out = run_in_thread(svc)
        try:
            run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
            port = run["port"]
            self.assertTrue(h.wait_until(lambda: answers(port), 10))
            status, headers, body = h.request(port, "GET", "/theme.css")
            self.assertEqual(status, 200)
            self.assertEqual(headers["content-type"], "text/css; charset=utf-8")
            self.assertEqual(headers["cache-control"], "no-store")
            want = sheet_of(GREEN)
            self.assertEqual(body.decode("ascii"), want[1])
            self.assertEqual(css_rev(body.decode("ascii")), answers(port)["service"]["theme"]["rev"])
            self.assertEqual(answers(port)["service"]["theme"], block_of(GREEN))
            self.assertEqual(answers(port)["service"]["theme"]["pale_light"], 0.0, "green's light accent is not quiet")
            for q in ("?v=anything", "?v=" + want[0], "?v=r000000000000&x=1", "?"):
                self.assertEqual(h.request(port, "GET", "/theme.css" + q)[2], body, q)
            for site in ("cross-site", "same-site"):
                self.assertEqual(h.request(port, "GET", "/theme.css", {"Sec-Fetch-Site": site})[0], 403, site)
            self.assertEqual(h.request(port, "GET", "/theme.css", {"Sec-Fetch-Site": "same-origin"})[0], 200)
            self.assertEqual(h.request(port, "POST", "/theme.css")[0], 405)
            self.assertEqual(svc.status()["theme"]["from"], "config.json")
        finally:
            svc.request_stop()
            t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)

    def test_the_appearance_changed_under_a_running_instance(self):
        """Stage S1: the appearance changed in config.json arrives in the
        next message with a new revision, and /theme.css carries the new color-scheme."""
        write_config(self.inst.data, {"theme": {"base": GREEN}})
        self.inst.write_log(RUN_A)
        svc = self.make(running=False, theme={"base": GREEN, "appearance": "dark"})
        t, out = run_in_thread(svc)
        try:
            run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
            port = run["port"]
            self.assertTrue(h.wait_until(lambda: answers(port), 10))
            self.assertIn(";color-scheme:dark;", h.request(port, "GET", "/theme.css")[2].decode("ascii"))
            dark = answers(port)["service"]["theme"]["rev"]
            for word, scheme in (("light", "light"), ("system", "light dark"), ("dark", "dark")):
                write_config(self.inst.data, {"theme": {"base": GREEN, "appearance": word}})
                self.assertTrue(h.wait_until(lambda: answers(port)["service"]["theme"]["appearance"] == word, 15), word)
                sent = answers(port)["service"]["theme"]
                self.assertEqual(sent, block_of(GREEN, word))
                body = h.request(port, "GET", "/theme.css")[2].decode("ascii")
                self.assertEqual(body, sheet_of(GREEN, word)[1])
                self.assertIn(";color-scheme:%s;" % scheme, body)
                self.assertEqual(css_rev(body), sent["rev"])
                self.assertEqual(svc.status()["theme"]["appearance"], word)
                self.assertEqual(sent["rev"] == dark, word == "dark", "a new revision with each appearance")
        finally:
            svc.request_stop()
            t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)
        log = svc.paths.log.read_text(encoding="utf-8")
        self.assertIn("theme appearance light (was dark)", log)
        self.assertIn("theme appearance system (was light)", log)
        self.assertNotIn("theme base", log, "the base did not change")


class ThemeLive(WiringCase):
    """The live look: one stat on a turn that runs anyway, a read only on a new signature, and
    each way a change takes effect."""

    def look(self, svc):
        svc._next_theme_check = 0.0                     # the look is due (it is at most once a second)
        svc.tick()

    def logged(self, svc):
        return svc.paths.log.read_text(encoding="utf-8")

    def test_a_new_base_reaches_the_next_message_with_its_log_line(self):
        svc = self.started(RUN_A, running=False)
        self.assertEqual(sent_theme(svc)["base"], BLUE)
        sent = svc.publishes
        write_config(self.inst.data, {"theme": {"base": GREEN}})
        self.look(svc)
        self.assertEqual(sent_theme(svc)["base"], GREEN)
        self.assertEqual(sent_theme(svc)["rev"], sheet_of(GREEN)[0])
        self.assertEqual(svc.publishes, sent + 1, "sent on that turn")
        self.assertIn("theme base 0,255,0 (was 0,0,255)", self.logged(svc))
        self.assertNotIn("theme appearance", self.logged(svc), "the appearance did not change")
        self.assertEqual(svc.theme.css, sheet_of(GREEN)[1].encode("ascii"))
        self.assertEqual(svc.status()["theme"], dict(sent_theme(svc), **{"from": "config.json"}))
        self.look(svc)
        self.assertEqual(svc.publishes, sent + 1, "nothing changed: nothing sent")

    def test_a_new_appearance_reaches_the_next_message_with_a_new_rev(self):
        write_config(self.inst.data, {"theme": {"base": GREEN}})
        svc = self.started(RUN_A, running=False, theme={"base": GREEN, "appearance": "dark"})
        dark = sent_theme(svc)
        self.assertEqual(dark, block_of(GREEN, "dark"))
        for word, scheme in (("light", "light"), ("system", "light dark")):
            sent = svc.publishes
            write_config(self.inst.data, {"theme": {"base": GREEN, "appearance": word}})
            self.look(svc)
            self.assertEqual(sent_theme(svc), block_of(GREEN, word))
            self.assertNotEqual(sent_theme(svc)["rev"], dark["rev"])
            self.assertEqual(svc.publishes, sent + 1, "sent on that turn")
            self.assertIn(b";color-scheme:%s;" % scheme.encode(), svc.theme.css)
            self.assertEqual(svc.status()["theme"]["appearance"], word)
            self.assertEqual(svc.status()["theme"]["from"], "config.json")
        self.assertIn("theme appearance light (was dark)", self.logged(svc))
        self.assertIn("theme appearance system (was light)", self.logged(svc))
        self.assertNotIn("theme base", self.logged(svc))

    def test_a_refused_appearance_is_dark_and_leaves_the_base(self):
        write_config(self.inst.data, {"theme": {"base": GREEN, "appearance": "light"}})
        svc = self.started(RUN_A, running=False, theme={"base": GREEN, "appearance": "light"})
        self.assertEqual(sent_theme(svc)["appearance"], "light")
        write_config(self.inst.data, {"theme": {"base": GREEN, "appearance": "Light"}})
        self.look(svc)
        self.assertEqual(sent_theme(svc), block_of(GREEN, "dark"))
        self.assertEqual(self.logged(svc).count("config: setting 'theme.appearance' must be one of"), 1)
        write_config(self.inst.data, {"theme": {"base": "blue", "appearance": "system"}})
        self.look(svc)
        self.assertEqual(sent_theme(svc), block_of(BLUE, "system"), "a refused base leaves the appearance")
        self.assertEqual(svc.status()["theme"]["from"], "default")
        self.assertEqual(self.logged(svc).count("config: setting 'theme.base' has the wrong type"), 1)
        write_config(self.inst.data, {"theme": "light"})
        self.look(svc)
        self.assertEqual(sent_theme(svc), block_of(BLUE, "dark"), "a theme that is not an object: both defaults")

    def test_the_start_takes_the_appearance_from_the_settings(self):
        """Before any look, the theme is the start's: load_settings' base and appearance."""
        svc = self.make(running=False, theme={"base": GREEN, "appearance": "light"})
        self.assertEqual((svc.theme.text, svc.theme.appearance), (GREEN, "light"))
        self.assertEqual(svc.theme.css, sheet_of(GREEN, "light")[1].encode("ascii"))
        for bad in ("Light", None, 3):
            svc = self.make(running=False, theme={"base": GREEN, "appearance": bad})
            self.assertEqual(svc.theme.appearance, "dark", repr(bad))

    def test_the_light_tokens_are_the_light_record_s(self):
        write_config(self.inst.data, {"theme": {"base": RED, "appearance": "light"}})
        svc = self.started(RUN_A, running=False, theme={"base": RED, "appearance": "light"})
        self.assertEqual(svc.theme.tokens, theme.derive((255, 0, 0))["tokens"])
        self.assertEqual(svc.theme.tokens_light, theme.derive((255, 0, 0), theme.LIGHT)["tokens"])
        self.assertEqual(sent_theme(svc)["pale_light"], 0.219)
        self.assertEqual(sent_theme(svc)["pale"], 0.812)
        self.assertEqual(svc.theme.css, sheet_of(RED, "light")[1].encode("ascii"))

    def test_never_there_is_the_default_and_nothing_logged(self):
        svc = self.started(RUN_A, running=False)
        for _ in range(3):
            self.look(svc)
        self.assertEqual(sent_theme(svc)["base"], BLUE)
        self.assertEqual(svc._theme_sig, "missing")
        self.assertEqual(svc.status()["theme"]["from"], "default")
        log = self.logged(svc)
        self.assertNotIn("config.json", log)
        self.assertNotIn("theme", log)

    def gone_from(self, appearance):
        """The file gone from under a page in `appearance`: the theme's defaults, both keys."""
        write_config(self.inst.data, {"theme": {"base": GREEN, "appearance": appearance}})
        svc = self.started(RUN_A, running=False, theme={"base": GREEN, "appearance": appearance})
        self.assertEqual(sent_theme(svc), block_of(GREEN, appearance))
        self.assertNotIn("theme base", self.logged(svc), "the first look finds the base the service started with")
        (self.inst.data / config.CONFIG_NAME).unlink()
        for _ in range(3):
            self.look(svc)
        self.assertEqual(sent_theme(svc), block_of(BLUE, "dark"))
        self.assertEqual((svc.theme.text, svc.theme.appearance), (BLUE, "dark"))
        self.assertEqual(svc.theme.css, sheet_of(BLUE, "dark")[1].encode("ascii"))
        self.assertEqual(self.logged(svc).count("config.json is gone"), 1)
        self.assertIn("config.json is gone: the theme takes its defaults, base 0,0,255 and the dark look", self.logged(svc))
        self.assertEqual(svc.status()["theme"]["from"], "default")
        self.assertEqual(svc.status()["theme"]["appearance"], "dark")

    def test_gone_is_the_default_logged_once(self):
        self.gone_from("dark")

    def test_gone_from_the_light_look_is_the_dark_look(self):
        """The file gone takes the default appearance too, not the last one (the review T049's F3:
        stage A's test started dark, so a look that kept the appearance passed)."""
        self.gone_from("light")

    def test_refused_is_the_default_and_the_note(self):
        write_config(self.inst.data, {"theme": {"base": GREEN}})
        svc = self.started(RUN_A, running=False)
        write_config(self.inst.data, {"theme": {"base": "blue"}})
        self.look(svc)
        self.assertEqual(sent_theme(svc)["base"], BLUE)
        self.assertIn("setting 'theme.base' has the wrong type", self.logged(svc))
        self.assertEqual(svc.status()["theme"]["from"], "default")

    def test_absent_is_the_default_and_other_keys_need_a_restart(self):
        write_config(self.inst.data, {"theme": {"base": GREEN}, "port": 50001})
        svc = self.started(RUN_A, running=False)
        write_config(self.inst.data, {"port": 50002, "_note": "comments are no setting", "nonsense": 1})
        self.look(svc)
        self.assertEqual(sent_theme(svc)["base"], BLUE)
        log = self.logged(svc)
        self.assertIn("config.json changed port: a restart is needed for that", log)
        self.assertNotIn("_note", log)
        self.assertEqual(svc.port, 0, "the running settings are untouched")

    def damaged_from(self, appearance):
        """Damaged files under a page in `appearance`: the theme stays, both keys."""
        write_config(self.inst.data, {"theme": {"base": GREEN, "appearance": appearance}})
        svc = self.started(RUN_A, running=False)
        self.assertEqual(sent_theme(svc), block_of(GREEN, appearance))
        damaged = ((b'{"theme": {"base": "255,0,0"}, "_pad": "' + b"x" * config.MAX_CONFIG_BYTES + b'"}', "larger than"),
                   (b'{"theme": ' + b"[" * 100_000 + b"]" * 100_000 + b"}", "nested too deep"),
                   (b'{"theme": {"base": "255,0,0"', "not JSON"), (b"\xff\xfe\x00", "not UTF-8"),
                   (b'["255,0,0"]', "not a JSON object"))
        for raw, why in damaged:
            write_config(self.inst.data, raw)
            turns = svc.publishes
            self.look(svc)
            self.look(svc)
            self.assertEqual(sent_theme(svc), block_of(GREEN, appearance), why)
            # The theme held, not only the last message: a change made without a publish would
            # still serve its sheet at /theme.css and show in status (T050's mutation run).
            self.assertEqual((svc.theme.text, svc.theme.appearance), (GREEN, appearance), why)
            self.assertEqual(svc.theme.css, sheet_of(GREEN, appearance)[1].encode("ascii"), why)
            self.assertEqual(svc.status()["theme"]["appearance"], appearance, why)
            self.assertEqual(self.logged(svc).count(why), 1, why)
            self.assertEqual(svc.errors, 0, why)
            self.assertGreaterEqual(svc.publishes, turns)
        write_config(self.inst.data, b"\xef\xbb\xbf" + json.dumps({"theme": {"base": RED, "appearance": appearance}}).encode("utf-8"))
        self.look(svc)
        self.assertEqual(sent_theme(svc), block_of(RED, appearance), "a byte-order mark is read live too")

    def test_a_damaged_file_keeps_the_theme_and_the_loop_turns(self):
        self.damaged_from("dark")

    def test_a_damaged_file_keeps_the_light_look(self):
        """A damaged file keeps the appearance as well as the base (the review T049's F3: stage A's
        test started dark, so a look that put a light page back to dark passed)."""
        self.damaged_from("light")

    def test_a_folder_in_its_place_keeps_the_theme_and_is_tried_again(self):
        write_config(self.inst.data, {"theme": {"base": GREEN}})
        svc = self.started(RUN_A, running=False)
        path = self.inst.data / config.CONFIG_NAME
        path.unlink()
        path.mkdir()
        for _ in range(3):
            self.look(svc)
        self.assertEqual(sent_theme(svc)["base"], GREEN)
        self.assertEqual(self.logged(svc).count("cannot be looked at"), 1, "logged once for that state")
        path.rmdir()
        write_config(self.inst.data, {"theme": {"base": RED}})
        self.look(svc)
        self.assertEqual(sent_theme(svc)["base"], RED)

    def test_a_look_that_fails_keeps_the_theme_and_the_loop(self):
        svc = self.started(RUN_A, running=False)
        write_config(self.inst.data, {"theme": {"base": GREEN}})
        with mock.patch.object(service.themelib, "derive", side_effect=RuntimeError("broken")):
            for _ in range(3):
                self.look(svc)
            self.assertEqual(sent_theme(svc)["base"], BLUE)
        self.assertGreaterEqual(svc.errors, 1)
        self.assertEqual(self.logged(svc).count("error in looking at the theme"), 1)
        self.look(svc)
        self.assertEqual(sent_theme(svc)["base"], GREEN, "the file was not counted as judged while derive failed")

    def test_the_look_rides_the_turns_at_most_once_a_second(self):
        svc = self.started(RUN_A, running=True)
        svc.mono = Mono(5000.0)
        svc._next_theme_check = 0.0
        svc.tick()
        write_config(self.inst.data, {"theme": {"base": GREEN}})
        svc.mono.t += 0.5
        svc.tick()
        self.assertEqual(sent_theme(svc)["base"], BLUE, "not before PLAN_CHECK_SECONDS")
        svc.mono.t += config.PLAN_CHECK_SECONDS
        svc.tick()
        self.assertEqual(sent_theme(svc)["base"], GREEN)

    def test_no_wake_up_of_its_own(self):
        import inspect
        src = inspect.getsource(Service._next_wait)
        self.assertNotIn("theme", src, "the loop's wait knows nothing of the theme")

    def test_the_first_look_logs_only_a_base_the_service_did_not_start_with(self):
        write_config(self.inst.data, {"theme": {"base": GREEN}})
        svc = self.started(RUN_A, running=False)         # its settings say blue: the file changed since
        self.assertEqual(sent_theme(svc)["base"], GREEN)
        self.assertIn("theme base 0,255,0 (was 0,0,255)", self.logged(svc))

    def test_the_first_look_does_not_repeat_the_start_s_note(self):
        """A refused theme is noted by load_settings at the start; the first look stands for that
        read and says nothing, a later one says it once (the review: logged twice went unseen)."""
        write_config(self.inst.data, {"theme": {"base": "blue"}})
        self.assertEqual(len(config.load_settings(self.inst.data)[1]), 1, "the start's own note")
        svc = self.started(RUN_A, running=False)
        self.assertNotIn("has the wrong type", self.logged(svc))
        write_config(self.inst.data, {"theme": {"base": [0, 0]}})
        self.look(svc)
        self.assertEqual(self.logged(svc).count("config: setting 'theme.base' has the wrong type"), 1)

    def test_an_empty_theme_is_the_default_from_the_default(self):
        """`{"theme": {}}` names no base: the default, and `status` says it came from the default
        (the review: "from" counted the theme block, not its base)."""
        self.assertEqual(config.theme_setting({"theme": {}}), ({"base": BLUE, "appearance": "dark"}, False, []))
        self.assertEqual(config.theme_setting({"theme": {"base": RED}}), ({"base": RED, "appearance": "dark"}, True, []))
        write_config(self.inst.data, {"theme": {"base": GREEN}})
        svc = self.started(RUN_A, running=False)
        self.assertEqual(svc.status()["theme"]["from"], "config.json")
        write_config(self.inst.data, {"theme": {}})
        self.look(svc)
        self.assertEqual(sent_theme(svc)["base"], BLUE)
        self.assertEqual(svc.status()["theme"]["from"], "default")

    def test_a_start_on_a_damaged_file_says_what_needs_a_restart(self):
        """Damaged at the start: the start ran on the defaults, so the first good file's other
        settings need a restart, and the log says so (the review's P2, T034)."""
        write_config(self.inst.data, b'{"port": 50001, "theme": {"base": "0,255,0"}')
        svc = self.started(RUN_A, running=False)
        self.assertIn("not JSON", self.logged(svc))
        self.assertNotIn("a restart is needed", self.logged(svc))
        write_config(self.inst.data, {"port": 50001, "theme": {"base": GREEN}})
        self.look(svc)
        self.assertEqual(sent_theme(svc)["base"], GREEN)
        self.assertIn("config.json changed port: a restart is needed for that", self.logged(svc))
        self.look(svc)
        self.assertEqual(self.logged(svc).count("a restart is needed"), 1)

    def test_a_good_start_says_nothing_until_the_file_changes(self):
        """The other side of P2: a start that could read the file runs on its settings, so the
        first look notices nothing, and a later change does."""
        write_config(self.inst.data, {"port": 50001, "theme": {"base": GREEN}})
        svc = self.started(RUN_A, running=False)
        self.look(svc)
        self.assertNotIn("a restart is needed", self.logged(svc))
        write_config(self.inst.data, {"port": 50002, "theme": {"base": GREEN}})
        self.look(svc)
        self.assertIn("config.json changed port: a restart is needed for that", self.logged(svc))


class ThemeFirstLook(WiringCase):
    def test_the_first_look_is_before_the_server_answers(self):
        """`_run` looks once before the server starts, so /theme.css and `status` are the file's
        from the first request; the start's read here is held back, so no later look can stand in
        for it (the review: with the first look gone, the defaults were served until a turn)."""
        write_config(self.inst.data, {"theme": {"base": GREEN}})
        self.inst.write_log(RUN_A)
        svc = self.make(running=False)                   # its settings say blue
        gate = threading.Event()
        real = svc.start_reading

        def held_back():
            gate.wait(20)
            return real()
        svc.start_reading = held_back
        t, out = run_in_thread(svc)
        try:
            run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
            self.assertTrue(run, "run.json is written before the first read")
            status, _, body = h.request(run["port"], "GET", "/theme.css")
            self.assertEqual(status, 200)
            self.assertEqual(css_rev(body.decode("ascii")), sheet_of(GREEN)[0])
            self.assertEqual(svc.status()["theme"]["base"], GREEN)
            self.assertEqual(svc.status()["theme"]["from"], "config.json")
            self.assertFalse(gate.is_set(), "and the first read has not run yet")
        finally:
            gate.set()
            svc.request_stop()
            t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)


@unittest.skipUnless(sys.platform == "win32", "a file held with no sharing is Windows behavior")
class ThemeHeld(WiringCase):
    def hold(self, path):
        """config.json opened with no sharing, as an editor or a scanner may hold it; returns the
        function that lets it go (and tearDown lets it go, before the folder is removed)."""
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        k32.CreateFileW.restype = wintypes.HANDLE
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = k32.CreateFileW(str(path), 0x80000000, 0, None, 3, 0x80, None)
        self.assertNotEqual(handle, wintypes.HANDLE(-1).value)
        done = []

        def let_go():
            if not done:
                done.append(k32.CloseHandle(handle))
        self._holds.append(let_go)
        return let_go

    def test_a_failure_while_held_is_reported_once_and_leaves_no_folder(self):
        """T141: a test of this class that fails while it holds config.json. Run here as an inner
        test, its result is one failure (not a failure and a tearDown error), and its folder is
        gone afterwards."""
        seen = {}

        class Inner(ThemeHeld):
            def test_fails_while_held(inner):
                seen["dir"] = inner.inst.dir
                inner.hold(write_config(inner.inst.data, {"theme": {"base": GREEN}}))
                inner.fail("injected while the file is held")

        result = unittest.TestResult()
        rt = h.remove_tree
        self.addCleanup(lambda: rt(seen["dir"], 2.0) if "dir" in seen else None)   # a folder left by a regression
        with mock.patch.object(h, "remove_tree", lambda p, seconds=15.0: rt(p, 1.0)):   # its retries cut short
            Inner("test_fails_while_held").run(result)
        self.assertEqual((len(result.failures), len(result.errors)), (1, 0),
                         [t for _, t in result.failures + result.errors])
        self.assertIn("injected while the file is held", result.failures[0][1])
        self.assertFalse(seen["dir"].exists(), "the folder was removed")

    def look(self, svc, times=1):
        for _ in range(times):
            svc._next_theme_check = 0.0
            svc.tick()

    def test_held_then_let_go(self):
        """With the signature recorded before the read, this one fails: the base would never come.
        It starts from a base the file gave (green), so "the old base stays" is not the default: a
        look that dropped to the default while the file is held fails here (the review, T034)."""
        write_config(self.inst.data, {"theme": {"base": GREEN}, "port": 50001})
        svc = self.started(RUN_A, running=False)         # the first look takes green from the file
        self.assertEqual(sent_theme(svc)["base"], GREEN)
        let_go = self.hold(write_config(self.inst.data, {"theme": {"base": RED}, "port": 50001}))
        self.look(svc, 3)
        self.assertEqual(sent_theme(svc)["base"], GREEN, "held: the old base stays")
        self.assertEqual(svc.status()["theme"]["from"], "config.json")
        self.assertEqual(svc.paths.log.read_text(encoding="utf-8").count("could not be opened"), 1)
        let_go()
        self.look(svc)                                   # nothing touched the file since
        self.assertEqual(sent_theme(svc)["base"], RED, "let go: the new base arrives")
        self.assertNotIn("a restart is needed", svc.paths.log.read_text(encoding="utf-8"),
                         "a hold after a judged look does not reset what the file's settings were")

    def test_a_start_that_found_it_held_says_what_needs_a_restart(self):
        """Held from before the start: the start ran on the defaults, so once the file can be
        read, its other settings need a restart, and the log says so (the review's P2, T034: no
        line came, because the first judged look counted as the start's own read)."""
        let_go = self.hold(write_config(self.inst.data, {"theme": {"base": GREEN}, "port": 50001,
                                                         "keepalive_seconds": 20}))
        svc = self.started(RUN_A, running=False)         # its settings are the defaults, as load_settings gives
        self.assertEqual(sent_theme(svc)["base"], BLUE)
        let_go()
        self.look(svc)
        self.assertEqual(sent_theme(svc)["base"], GREEN)
        line = "config.json changed keepalive_seconds, port: a restart is needed for those"
        self.assertIn(line, svc.paths.log.read_text(encoding="utf-8"))
        self.look(svc)
        self.assertEqual(svc.paths.log.read_text(encoding="utf-8").count("a restart is needed"), 1, "said once")


class ThemeFlag(WiringCase):
    """--base on run, start and replay; the file's theme.base is not read for that run, and its
    theme.appearance still is."""

    def flagged(self, base, **kw):
        self.inst.write_log(RUN_A)
        svc = Service(self.inst.data, self.inst.log, settings(**kw), probe=Probe(False), names=lib.NAMES,
                      clock=Clock(time.time()), base=base)
        self.services.append(svc)
        svc.start_reading()
        self.drain(svc)
        return svc

    def test_the_flag_fixes_the_base_and_the_file_still_sets_the_appearance(self):
        write_config(self.inst.data, {"theme": {"base": RED, "appearance": "light"}})
        svc = self.flagged(GREEN, theme={"base": RED, "appearance": "light"})
        self.assertEqual(sent_theme(svc), block_of(GREEN, "light", fixed=True), "the start: the flag's base, the file's appearance")
        self.assertEqual(svc.status()["theme"]["from"], "flag")
        for conf, want in (({"theme": {"base": BLUE, "appearance": "system"}}, "system"),
                           ({"theme": {"base": "blue", "appearance": "dark"}}, "dark"),
                           ({"theme": {"appearance": "light"}}, "light"), ({}, "dark")):
            write_config(self.inst.data, conf)
            svc._next_theme_check = 0.0
            svc.tick()
            self.assertEqual(sent_theme(svc), block_of(GREEN, want, fixed=True), conf)
            self.assertEqual(svc.status()["theme"]["from"], "flag", conf)
        log = svc.paths.log.read_text(encoding="utf-8")
        self.assertNotIn("theme base", log, "the base never moved")
        self.assertNotIn("'theme.base'", log, "the file's base is not read, so it is not judged either")
        self.assertIn("theme appearance system (was light)", log)

    def test_the_gone_and_the_refused_lines_name_the_flag_s_base(self):
        """Under the flag the live look still logs a refused `theme` and a file gone, and each line
        names the base in use, the flag's, which stays (the review T049's F7: they said "takes the
        default base" and "using {'base': '0,0,255', ...}")."""
        write_config(self.inst.data, {"theme": {"appearance": "light"}})
        svc = self.flagged(GREEN, theme={"base": RED, "appearance": "light"})

        def look(conf):
            if conf is None:
                (self.inst.data / config.CONFIG_NAME).unlink()
            else:
                write_config(self.inst.data, conf)
            svc._next_theme_check = 0.0
            svc.tick()
            return svc.paths.log.read_text(encoding="utf-8")

        log = look({"theme": "light"})
        self.assertEqual(sent_theme(svc), block_of(GREEN, "dark", fixed=True))
        self.assertIn("config: setting 'theme' has the wrong type or is out of range; using "
                      "{'base': '0,255,0', 'appearance': 'dark'}", log)
        log = look({"theme": {"base": RED, "appearance": "light"}})
        self.assertEqual(sent_theme(svc), block_of(GREEN, "light", fixed=True))
        log = look(None)
        self.assertEqual(sent_theme(svc), block_of(GREEN, "dark", fixed=True))
        self.assertEqual(svc.status()["theme"]["from"], "flag")
        self.assertIn("config.json is gone: the theme takes the default look, dark; the base stays 0,255,0 (--base)", log)
        self.assertNotIn("0,0,255", log, "the default base is named nowhere: it is not the one in use")

    def test_run_takes_the_flag_and_ignores_the_file(self):
        write_config(self.inst.data, {"theme": {"base": RED}})
        self.inst.write_log(RUN_A)
        cmd = [sys.executable, str(h.SCRIPT), "run", "--background", "--base", "rgb(0, 255, 0)"] + \
            [str(a) for a in self.inst.args()]
        kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        proc = subprocess.Popen(cmd, cwd=str(h.REPO), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, **kw)
        self.inst.procs.append(proc)
        self.assertEqual(h.first_state(self.inst.port)["service"]["theme"]["base"], GREEN)
        write_config(self.inst.data, {"theme": {"base": RED}})
        time.sleep(1.5)
        self.assertEqual(answers(self.inst.port)["service"]["theme"]["base"], GREEN, "the file is not read")
        r = h.cli("status", "--data", self.inst.data)
        self.assertRegex(r.stdout, r"Theme +0,255,0 \(flag\), dark\n")
        self.assertEqual(h.status(self.inst.port)["theme"]["from"], "flag")

    def test_start_hands_the_flag_to_the_background_instance(self):
        self.inst.write_log(RUN_A)
        r = h.cli("start", *self.inst.args("--base", "#FF0000"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        try:
            # `start` returns before the first read has sent a state (CLAUDE.md, "Stage 3 in the
            # service"): the first one is waited for (failed once under load in T141's run, 2026-12-01).
            self.assertEqual(h.first_state(self.inst.port)["service"]["theme"]["base"], RED)
            st = h.cli("status", "--data", self.inst.data)
            self.assertRegex(st.stdout, r"Theme +255,0,0 \(flag\)")
        finally:
            h.end_instance(self.inst.data)

    def test_start_on_a_running_instance_says_the_flag_was_not_applied(self):
        """`start --base` when an instance already runs starts nothing, so the flag does nothing:
        it says so, and how to apply it (the review's P1, T034: it was dropped without a word)."""
        self.inst.write_log(RUN_A)
        r = h.cli("start", *self.inst.args())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        try:
            again = h.cli("start", *self.inst.args("--base", "#FF0000"))
            self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
            self.assertIn("Already running", again.stdout)
            self.assertIn("--base 255,0,0 was not applied", again.stdout)
            self.assertIn("stop", again.stdout.split("not applied", 1)[1], "and how to apply it")
            # The first `start` returns before the first read has sent a state, as in the test
            # above: the first one is waited for (failed 2 runs in 6, T616's run, 2026-12-11).
            self.assertEqual(h.first_state(self.inst.port)["service"]["theme"]["base"], BLUE)
            plain = h.cli("start", *self.inst.args())
            self.assertNotIn("not applied", plain.stdout, "nothing to say without the flag")
        finally:
            h.end_instance(self.inst.data)

    def test_replay_takes_the_flag(self):
        """`replay --base` hands the base to its service, and the replay folder's config.json is
        not read for it (the review: a replay that dropped the flag went unseen)."""
        data = self.inst.dir / "replay-data"
        write_config(data, {"theme": {"base": GREEN}})
        port = h.free_port()
        cmd = [sys.executable, str(h.SCRIPT), "replay", str(h.RUN_A), "--minutes", "0.12", "--port", str(port),
               "--data", str(data), "--base", "255,0,0", "--exit-at-end"]
        kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        proc = subprocess.Popen(cmd, cwd=str(h.REPO), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, **kw)
        self.inst.procs.append(proc)
        self.addCleanup(h.end_instance, data)
        seen = h.wait_until(lambda: ((answers(port) or {}).get("service") or {}).get("theme"), 30)
        self.assertTrue(seen, "the replay answered")
        self.assertEqual(seen["base"], RED)
        self.assertEqual((h.status(port) or {}).get("theme", {}).get("from"), "flag")
        self.assertEqual(proc.wait(60), 0)

    def test_without_the_flag_status_names_the_file_or_the_default(self):
        self.inst.write_log(RUN_A)
        r = h.cli("start", *self.inst.args())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        try:
            self.assertRegex(h.cli("status", "--data", self.inst.data).stdout, r"Theme +0,0,255 \(default\), dark\n")
            # `status` has the theme from the start. The state comes with the first read, which
            # `start` does not wait for: the read below failed 2 runs in 14 on that (T618).
            h.first_state(self.inst.port)
            write_config(self.inst.data, {"theme": {"base": "0 255 0", "appearance": "light"}})
            self.assertTrue(h.wait_until(lambda: answers(self.inst.port)["service"]["theme"]["base"] == GREEN, 20),
                            "picked up within a loop turn, with no game process")
            st = h.cli("status", "--data", self.inst.data)
            self.assertRegex(st.stdout, r"Theme +0,255,0 \(config.json\), light\n")
            self.assertEqual(h.status(self.inst.port)["theme"]["appearance"], "light")
        finally:
            h.end_instance(self.inst.data)

    def test_a_bad_flag_is_a_usage_error(self):
        for command in ("run", "start"):
            r = h.cli(command, *self.inst.args("--base", "blue"))
            self.assertEqual(r.returncode, 2, (command, r.stdout, r.stderr))
            self.assertIn("not a base color", r.stderr)
        r = h.cli("replay", str(h.RUN_A), "--port", str(self.inst.port), "--base", "0,0,256")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("not a base color", r.stderr)
        r = h.cli("open", "--data", self.inst.data, "--base", "0,0,255")
        self.assertEqual(r.returncode, 2, "open takes no --base")
        self.assertFalse(service.Paths(self.inst.data).run.exists(), "nothing was started")


# ---------------------------------------------------------------------------- the page's layout
# page.orientation (stage S2):
# set in config.json, judged alone, looked at live with the theme, sent as service.page, served as
# data-orient.

class PageLayoutSettings(unittest.TestCase):
    """load_settings and config.page_setting for page.orientation."""

    def load(self, content):
        with lib.TempDir() as d:
            write_config(d, content)
            return config.load_settings(d)

    def test_its_three_words_and_its_default(self):
        self.assertEqual(config.DEFAULTS["page"], {"orientation": "auto", "controls": "hide"})   # plan DX §5.7; "hide" since Dec 12 (ST-11)
        self.assertEqual(config.ORIENTATIONS, ("auto", "landscape", "portrait"))
        for word in config.ORIENTATIONS:
            s, notes = self.load({"page": {"orientation": word}})
            self.assertEqual(s["page"], {"orientation": word, "controls": "hide"})
            self.assertEqual(notes, [], word)
        s, notes = self.load({"page": {}})
        self.assertEqual((s["page"], notes), ({"orientation": "auto", "controls": "hide"}, []), "absent: the default")
        s, notes = self.load({})
        self.assertEqual((s["page"], notes), ({"orientation": "auto", "controls": "hide"}, []))

    def test_any_other_value_is_auto_with_a_note_and_leaves_the_theme(self):
        for bad in ("Portrait", "PORTRAIT", " portrait", "follow", "", None, 1, True, ["portrait"], {"portrait": 1}):
            s, notes = self.load({"page": {"orientation": bad}, "theme": {"base": GREEN, "appearance": "light"}})
            self.assertEqual(s["page"], {"orientation": "auto", "controls": "hide"}, repr(bad))
            self.assertEqual(s["theme"], {"base": GREEN, "appearance": "light"}, repr(bad))
            self.assertEqual(notes, ["setting 'page.orientation' must be one of 'auto', 'landscape', 'portrait'; using 'auto'"],
                             repr(bad))
        s, notes = self.load({"page": "portrait", "theme": {"base": GREEN}})
        self.assertEqual((s["page"], s["theme"]["base"]), ({"orientation": "auto", "controls": "hide"}, GREEN),
                         "a page that is not an object")
        self.assertEqual(notes, ["setting 'page' has the wrong type or is out of range; using "
                                 "{'orientation': 'auto', 'controls': 'hide'}"])
        s, notes = self.load({"page": {"orientation": "portrait", "rotate": True}})
        self.assertEqual(s["page"], {"orientation": "portrait", "controls": "hide"})
        self.assertEqual(notes, ["unknown setting 'page.rotate' ignored"])

    def test_a_refused_theme_leaves_the_layout(self):
        s, notes = self.load({"page": {"orientation": "landscape"}, "theme": {"base": "blue", "appearance": "nope"}})
        self.assertEqual(s["page"], {"orientation": "landscape", "controls": "hide"})
        self.assertEqual(len(notes), 2)

    def test_page_setting_judges_it_alone(self):
        auto = {"orientation": "auto", "controls": "hide"}                  # plan DX §5.7: with controls
        self.assertEqual(config.page_setting({}), (auto, False, []))
        self.assertEqual(config.page_setting({"page": {"orientation": "portrait"}}),
                         ({"orientation": "portrait", "controls": "hide"}, True, []))
        self.assertEqual(config.page_setting({"page": {"orientation": "auto"}}), (auto, True, []))
        self.assertEqual(config.page_setting({"page": {"orientation": "sideways"}, "theme": {"base": GREEN}}),
                         (auto, False, ["setting 'page.orientation' must be one of 'auto', 'landscape', 'portrait'; using 'auto'"]))
        self.assertEqual(config.page_setting({"page": [1]}),
                         (auto, False, ["setting 'page' has the wrong type or is out of range; using "
                                        "{'orientation': 'auto', 'controls': 'hide'}"]))
        self.assertEqual(config.page_setting({"theme": "nonsense"}), (auto, False, []), "the theme is not its business")


class PageLayoutLive(WiringCase):
    """page.orientation looked at live with the theme (one stat, one read), sent as service.page,
    and served as data-orient to a page opened afterwards (the server's page_vars replaced whole)."""

    def look(self, svc):
        svc._next_theme_check = 0.0
        svc.tick()

    def logged(self, svc):
        return svc.paths.log.read_text(encoding="utf-8")

    @staticmethod
    def sent_page(svc):
        """service.page without `controls` (plan DX §5.7, tested in test_controls_setting.py): the layout."""
        return {k: v for k, v in json.loads(svc.hub.latest)["service"]["page"].items() if k != "controls"}

    @staticmethod
    def status_page(svc):
        """The status's page block without `controls` (plan DX §5.7)."""
        return {k: v for k, v in svc.status()["page"].items() if k != "controls"}

    def test_the_start_takes_it_from_the_settings(self):
        for word in config.ORIENTATIONS:
            svc = self.make(running=False, page={"orientation": word})
            self.assertEqual(svc.page_orientation, word)
            self.assertEqual(svc._page_vars()["orient"], word)
        for bad in ("Portrait", None, 3, ["portrait"]):
            svc = self.make(running=False, page={"orientation": bad})
            self.assertEqual(svc.page_orientation, "auto", repr(bad))

    def test_a_change_in_the_file_reaches_the_next_message_and_the_served_page(self):
        svc = self.started(RUN_A, running=False)
        self.assertEqual(self.sent_page(svc), {"orientation": "auto"})
        self.assertEqual(self.status_page(svc), {"orientation": "auto", "from": "default"})
        svc.server = mock.Mock(page_vars=svc._page_vars())            # what a running server holds
        before = svc.server.page_vars
        theme_rev = sent_theme(svc)["rev"]
        for word in ("portrait", "landscape", "auto"):
            sent = svc.publishes
            write_config(self.inst.data, {"page": {"orientation": word}})
            self.look(svc)
            self.assertEqual(self.sent_page(svc), {"orientation": word})
            self.assertEqual(svc.publishes, sent + 1, "sent on that turn")
            self.assertEqual(svc.server.page_vars["orient"], word, "a page opened afterwards is served it")
            self.assertIsNot(svc.server.page_vars, before, "replaced whole, never changed in place")
            before = svc.server.page_vars
            self.assertEqual(self.status_page(svc), {"orientation": word, "from": "config.json"})
            self.assertEqual(sent_theme(svc)["rev"], theme_rev, "the theme did not change")
        self.assertIn("page orientation portrait (was auto)", self.logged(svc))
        self.assertIn("page orientation auto (was landscape)", self.logged(svc))
        self.assertNotIn("a restart is needed", self.logged(svc), "it is read live: no restart")
        sent = svc.publishes
        self.look(svc)
        self.assertEqual(svc.publishes, sent, "nothing changed: nothing sent")

    def test_judged_alone_beside_the_theme(self):
        write_config(self.inst.data, {"page": {"orientation": "portrait"}, "theme": {"base": GREEN}})
        svc = self.started(RUN_A, running=False, page={"orientation": "portrait"}, theme={"base": GREEN, "appearance": "dark"})
        self.assertEqual(self.sent_page(svc), {"orientation": "portrait"})
        write_config(self.inst.data, {"page": {"orientation": "portrait"}, "theme": {"base": "blue"}})
        self.look(svc)
        self.assertEqual(self.sent_page(svc), {"orientation": "portrait"}, "a refused base leaves the layout")
        self.assertEqual(sent_theme(svc)["base"], BLUE)
        write_config(self.inst.data, {"page": {"orientation": "Portrait"}, "theme": {"base": RED}})
        self.look(svc)
        self.assertEqual(self.sent_page(svc), {"orientation": "auto"}, "a refused word is auto")
        self.assertEqual(sent_theme(svc)["base"], RED, "and leaves the theme")
        self.assertEqual(svc.status()["page"]["from"], "default")
        self.assertEqual(self.logged(svc).count("config: setting 'page.orientation' must be one of"), 1)

    def test_a_damaged_or_held_file_keeps_it_and_a_gone_one_is_auto(self):
        write_config(self.inst.data, {"page": {"orientation": "landscape"}})
        svc = self.started(RUN_A, running=False, page={"orientation": "landscape"})
        write_config(self.inst.data, b'{"page": {"orientation": "portrait"')
        self.look(svc)
        self.assertEqual(svc.page_orientation, "landscape", "a file halfway through a save is not judged")
        self.assertRegex(self.logged(svc), r"config\.json .*: the theme stays .* and the layout landscape\n",
                         "the warning names the layout that stays too (review T076, nits)")
        path = self.inst.data / config.CONFIG_NAME
        path.unlink()
        path.mkdir()
        self.look(svc)
        self.assertEqual(svc.page_orientation, "landscape", "a file that cannot be read now keeps it")
        self.assertRegex(self.logged(svc), r"config\.json .*: the theme stays .* and the layout landscape; looked at again")
        path.rmdir()
        self.look(svc)
        self.assertEqual(self.sent_page(svc), {"orientation": "auto"}, "no file: the default")
        self.assertEqual(self.status_page(svc), {"orientation": "auto", "from": "default"})

    def test_the_first_look_logs_nothing_for_the_layout_it_started_with(self):
        write_config(self.inst.data, {"page": {"orientation": "portrait"}})
        svc = self.started(RUN_A, running=False, page={"orientation": "portrait"})
        self.assertNotIn("page orientation", self.logged(svc))
        self.assertEqual(self.status_page(svc), {"orientation": "portrait", "from": "config.json"})

    def test_a_file_that_says_auto_is_where_auto_comes_from(self):
        """`from` is "config.json" when the file holds page.orientation "auto" when the service
        starts: the word is the default's, so the layout does not change, but the file said it
        (review T076, nit s4: `from` was set only when the word changed)."""
        write_config(self.inst.data, {"page": {"orientation": "auto"}})
        svc = self.started(RUN_A, running=False, page={"orientation": "auto"})
        self.assertEqual(self.status_page(svc), {"orientation": "auto", "from": "config.json"})
        write_config(self.inst.data, {"page": {}, "theme": {"base": GREEN}})
        self.look(svc)
        self.assertEqual(self.status_page(svc), {"orientation": "auto", "from": "default"}, "the key gone: the default's")
        self.assertNotIn("page orientation", self.logged(svc), "the layout never changed")


# ---------------------------------------------------------------------------- the settings pop-up's endpoint
# POST /api/settings (stage S3): one key of the user's
# config.json written, the rest of the file as it was; refused, never repaired; then read back
# through the live look.

ACCEPTED = (("theme.base", "0,255,0", "0,255,0"), ("theme.base", "rgb(255, 0, 0)", "255,0,0"),
            ("theme.base", " #0000ff ", "0,0,255"), ("theme.base", "128 128 128", "128,128,128"),
            ("theme.appearance", "light", "light"), ("theme.appearance", "system", "system"),
            ("theme.appearance", "dark", "dark"), ("page.orientation", "portrait", "portrait"),
            ("page.orientation", "landscape", "landscape"), ("page.orientation", "auto", "auto"))
# A hand-written file: comment keys, keys the service does not know, groups in an odd order, a key
# of the group the change goes into beside it.
HAND_WRITTEN = ('{\n  "_about": "mine",\n  "page": {"_note": "kept", "orientation": "auto"},\n  "port": 47826,\n'
                '  "unknown": [1, 2.5, {"a": null}],\n  "_theme": "the comment",\n'
                '  "theme": {"appearance": "dark", "base": "0,0,255", "extra": true},\n  "window": {"with_game": "off"}\n}\n')


def config_bytes(data_dir):
    return (data_dir / config.CONFIG_NAME).read_bytes()


def without(obj, key):
    """`obj` (a config.json object) with `key` ("group.name") taken out, for comparing the rest."""
    out = json.loads(json.dumps(obj))
    group, name = key.split(".")
    if isinstance(out.get(group), dict):
        out[group].pop(name, None)
    return out


def key_order(obj, prefix=""):
    """Every key's dotted path in the order the file has them."""
    out = []
    for k, v in obj.items():
        out.append(prefix + k)
        if isinstance(v, dict):
            out += key_order(v, prefix + k + ".")
    return out


class SettingsReader(unittest.TestCase):
    """The one reader's doubled-key report (the only change stage S3 makes to config.py)."""

    def read(self, raw, doubled):
        with lib.TempDir() as d:
            path = write_config(d, raw)
            return config.read_config(path, doubled=doubled)

    def test_a_key_written_twice_is_reported_anywhere_in_the_file(self):
        for raw, want in ((b'{"theme": {"base": "1,1,1"}, "theme": {"base": "0,255,0"}}', ["theme"]),
                          (b'{"theme": {"base": "1,1,1", "base": "0,255,0"}}', ["base"]),
                          (b'{"w": [{"a": 1, "a": 2}], "x": 1, "x": 2}', ["a", "x"]),
                          (b'{"a": 1, "a": 2, "a": 3}', ["a", "a"]),
                          (b'{"Theme": {}, "theme": {}}', [])):            # keys differ in case: two keys
            doubled = []
            kind, obj = self.read(raw, doubled)
            self.assertEqual(kind, "object", raw)
            self.assertEqual(doubled, want, raw)
            self.assertEqual(obj, json.loads(raw), "the same object as json's: the last of two kept, in the first's place")
            self.assertEqual(list(obj), list(json.loads(raw)), raw)

    def test_without_the_list_nothing_changes(self):
        raw = b'{"theme": {"base": "1,1,1"}, "theme": {"base": "0,255,0", "base": "255,0,0"}}'
        self.assertEqual(self.read(raw, None), ("object", json.loads(raw)))
        with lib.TempDir() as d:
            write_config(d, raw)
            s, notes = config.load_settings(d)
        self.assertEqual((s["theme"]["base"], notes), (RED, []), "load_settings reads such a file as before")
        for raw, kind in ((b"[1]", "damaged"), (b"\xff", "damaged"), (b"{", "damaged"), (b"[" * 100000, "damaged")):
            doubled = []
            self.assertEqual(self.read(raw, doubled)[0], kind, raw[:10])
            self.assertEqual(doubled, [])


class SettingsEndpoint(WiringCase):
    """POST /api/settings on a service in this process (its handler called directly; the guard and
    the timing are in SettingsOverHTTP)."""

    def setUp(self):
        super().setUp()
        self.path = self.inst.data / config.CONFIG_NAME

    def ask(self, svc, key, value):
        return svc._api_settings(Req({"key": key, "value": value}))

    def running(self, **kw):
        return self.started(RUN_A, running=False, **kw)

    def test_each_key_with_each_accepted_value_and_the_rest_of_the_file_as_it_was(self):
        write_config(self.inst.data, HAND_WRITTEN.encode("utf-8"))
        svc = self.running()
        for key, value, canon in ACCEPTED:
            before = json.loads(config_bytes(self.inst.data))
            status, answer = self.ask(svc, key, value)
            self.assertEqual(status, 200, (key, value, answer))
            self.assertTrue(answer["ok"])
            after = json.loads(config_bytes(self.inst.data))
            group, name = key.split(".")
            self.assertEqual(after[group][name], canon, (key, value))
            self.assertEqual(without(after, key), without(before, key), "every other key and comment as it was")
            self.assertEqual(key_order(after), key_order(before), "in the same order")
            self.assertEqual(answer["applied"], True, key)
            self.assertEqual(answer["value"], canon, "what was stored")
            self.assertEqual(answer["settings"][key], canon)
            self.assertEqual(sorted(answer["settings"]), sorted(service.SETTING_KEYS))
            msg = json.loads(svc.hub.latest)["service"]
            self.assertEqual(answer["theme"], msg["theme"])
            self.assertEqual(answer["page"], msg["page"])
            self.assertEqual({"theme.base": msg["theme"]["base"], "theme.appearance": msg["theme"]["appearance"],
                              "page.orientation": msg["page"]["orientation"],
                              "terminal.enabled": "on" if msg["terminal"] else "off",     # stage S4: the fourth key
                              "page.controls": msg["page"]["controls"],                 # plan DX §5.7: the fifth
                              "frames.enabled": "on" if msg["frames"]["on"] else "off",   # T619 stage F3: the sixth
                              "stats.enabled": "on" if msg["stats"]["on"] else "off",     # T658 stage S2: the seventh
                              "stats.limits": {row["key"]: {"warn": row["warn"], "bad": row["bad"]}   # T658 S5: the eighth
                                               for row in msg["stats"]["limits"]},
                              "trade.enabled": "on" if msg["trade"]["enabled"] else "off"},   # plan T943 TD2
                             answer["settings"], "the next message")
            self.assertIn("view", answer, "the view, as every change's answer carries it")
        self.assertFalse(json.loads(svc.hub.latest)["service"]["theme"]["fixed"])
        self.assertEqual(config_bytes(self.inst.data).count(b"\r\n"), 0, "a file with LF line ends keeps them")

    def test_a_file_with_a_byte_order_mark_is_written_without_one(self):
        write_config(self.inst.data, b"\xef\xbb\xbf" + json.dumps({"theme": {"base": BLUE}}).encode("utf-8"))
        svc = self.running()
        self.assertEqual(self.ask(svc, "theme.base", GREEN)[0], 200)
        raw = config_bytes(self.inst.data)
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(json.loads(raw), {"theme": {"base": GREEN}})

    def test_no_file_one_is_made_holding_only_the_group(self):
        svc = self.running()
        self.assertFalse(self.path.exists())
        status, answer = self.ask(svc, "theme.appearance", "light")
        self.assertEqual((status, answer["changed"], answer["applied"]), (200, True, True))
        self.assertEqual(config_bytes(self.inst.data), b'{\n  "theme": {\n    "appearance": "light"\n  }\n}\n')
        self.assertEqual(svc.theme.appearance, "light")
        self.assertEqual(svc.status()["theme"]["base"], BLUE, "the base the default still")
        status, answer = self.ask(svc, "page.orientation", "portrait")
        self.assertEqual(config_bytes(self.inst.data),                # bytes: a dict compare misses the order (T081)
                         b'{\n  "theme": {\n    "appearance": "light"\n  },\n  "page": {\n    "orientation": "portrait"\n  }\n}\n',
                         "a new group goes last")

    def test_text_outside_ascii_is_written_as_it_was(self):
        # a comment in another language comes back as its own characters, not as \u escapes (T081)
        raw = json.dumps({"_note": "Café ü, 日本, ✓", "theme": {"appearance": "dark"}},
                         indent=2, ensure_ascii=False).encode("utf-8") + b"\n"
        write_config(self.inst.data, raw)
        svc = self.running()
        self.assertEqual(self.ask(svc, "theme.appearance", "light")[0], 200)
        self.assertEqual(config_bytes(self.inst.data), raw.replace(b'"dark"', b'"light"'))

    def test_the_value_already_in_the_file_is_not_written(self):
        for held, asked in ((BLUE, BLUE), ("#0000FF", BLUE), ("rgb(0, 0, 255)", "0 0 255")):
            write_config(self.inst.data, {"theme": {"base": held, "appearance": "dark"}, "page": {"orientation": "auto"}})
            svc = self.running()
            before = os.stat(self.path).st_mtime_ns, config_bytes(self.inst.data)
            for key, value in (("theme.base", asked), ("theme.appearance", "dark"), ("page.orientation", "auto")):
                status, answer = self.ask(svc, key, value)
                self.assertEqual((status, answer["changed"], answer["applied"]), (200, False, True), (held, key))
                self.assertEqual((os.stat(self.path).st_mtime_ns, config_bytes(self.inst.data)), before, (held, key))

    def test_a_copy_of_the_example_changes_only_in_the_key_s_line(self):
        example = (lib.DASHBOARD / "config.example.json").read_bytes()
        for crlf in (True, False):
            text = example.replace(b"\r\n", b"\n")
            raw = text.replace(b"\n", b"\r\n") if crlf else text
            write_config(self.inst.data, raw)
            svc = self.running()
            for key, value, line in (("theme.base", GREEN, b'    "base": "0,255,0",'),
                                     ("theme.appearance", "light", b'    "appearance": "light"'),
                                     ("page.orientation", "portrait", b'    "orientation": "portrait",')):   # plan DX: controls follows
                old = config_bytes(self.inst.data)
                status, answer = self.ask(svc, key, value)
                self.assertEqual((status, answer["changed"]), (200, True), (key, answer))
                new = config_bytes(self.inst.data)
                eol = b"\r\n" if crlf else b"\n"
                self.assertEqual(new.count(b"\r\n"), new.count(b"\n") if crlf else 0, "the file's own line ends")
                a, b = old.split(eol), new.split(eol)
                self.assertEqual(len(a), len(b), key)
                changed = [i for i in range(len(a)) if a[i] != b[i]]
                self.assertEqual(len(changed), 1, (key, [(a[i], b[i]) for i in changed]))
                self.assertEqual(b[changed[0]], line)
            final = json.loads(config_bytes(self.inst.data))
            self.assertEqual(without(without(without(final, "theme.base"), "theme.appearance"), "page.orientation"),
                             without(without(without(json.loads(example), "theme.base"), "theme.appearance"),
                                     "page.orientation"))

    def refused(self, svc, raw, key="theme.appearance", value="light", status=409, reason=None):
        """`raw` written as config.json; the change refused with `status` and `reason` in the error,
        the file's bytes unchanged, the running settings unchanged."""
        if raw is not None:
            write_config(self.inst.data, raw)
        before = config_bytes(self.inst.data) if self.path.is_file() else None
        running = svc._settings_in_force()
        got, answer = self.ask(svc, key, value)
        self.assertEqual(got, status, (raw[:60] if isinstance(raw, bytes) else raw, answer))
        self.assertIn("error", answer)
        if reason:
            self.assertIn(reason, answer["error"])
        if before is not None:
            self.assertEqual(config_bytes(self.inst.data), before, "the file's bytes unchanged")
        self.assertEqual(svc._settings_in_force(), running, "nothing applied that the file does not hold")
        self.assertEqual([p.name for p in self.inst.data.glob(".scdash-tmp-*")], [], "no temporary file left")
        return answer["error"]

    def test_refused_never_repaired(self):
        svc = self.running()
        lead = "data/config.json is not a settings file the service can change ("
        cases = (
            (b'{"theme": {"base": "0,0,255"}, "theme": {"base": "0,255,0"}}', 'it holds the key "theme" twice'),
            (b'{"theme": {"base": "0,0,255", "base": "0,255,0"}}', 'it holds the key "base" twice'),
            (b'{"window": {"browser": "a", "browser": "b"}}', 'it holds the key "browser" twice'),
            (b'{"theme": "0,255,0"}', '"theme" is there and is not an object'),
            (b'{"theme": ["0,255,0"]}', '"theme" is there and is not an object'),
            (b'{"theme": null}', '"theme" is there and is not an object'),
            (('{"x": ' + "[" * 2000 + "]" * 2000 + "}").encode(), "nested deeper than 32"),
            (b'{"poll_seconds": NaN, "theme": {}}', '"poll_seconds" holds a number JSON cannot write'),
            (b'{"window": {"close_after_game_minutes": 1E400}}', '"window.close_after_game_minutes" holds a number'),
            (b'{"terminal": {"arguments": ["a", -Infinity]}}', '"terminal.arguments[1]" holds a number'),
            (b'{"live": "\\ud800"}', '"live" holds a text UTF-8 cannot hold'),
            (b'{"\\udc00": 1}', 'holds a key UTF-8 cannot hold'),
            (b"[1]", "(not a JSON object)"), (b'"theme"', "(not a JSON object)"),
            (b"{" + b" " * (1 << 20) + b"}", "(larger than 1024 KB)"),
            (b"[" * 100000, "(nested too deep)"), (b"\xff\xfe{}", "(not UTF-8)"), (b'{"theme": ', "(not JSON)"),
            (b"", "(it is empty)"))
        for raw, reason in cases:
            error = self.refused(svc, raw, reason=reason)
            self.assertTrue(error.startswith(lead) and error.endswith("): fix or remove it"), error)
        for key, value in (("theme.base", GREEN), ("page.orientation", "portrait")):
            self.refused(svc, b'{"theme": "0,255,0", "page": {}}' if key == "theme.base" else b'{"page": 1}',
                         key=key, value=value, reason="is there and is not an object")
        log = svc.paths.log.read_text(encoding="utf-8")
        self.assertNotIn("Traceback", log)
        self.assertNotIn("set to", log, "nothing was written")
        # the value the file already holds is refused the same way: nothing is written, but the
        # answer does not say "taken" for a file the pop-up could not change (step 4 before 5)
        self.refused(svc, b'{"poll_seconds": NaN, "theme": {"appearance": "light"}}', reason='"poll_seconds" holds')

    def test_a_file_the_write_would_make_too_large_for_the_reader(self):
        # review T081 F1: written at an indent of 2, a compact file under the reader's limit came out
        # over it, after which read_config refused it and every setting took its default
        svc = self.running()
        limit = config.MAX_CONFIG_BYTES
        reason = "(written again it would be larger than 1024 KB, the most the service reads)"
        one_line = ('{"theme":{"base":"0,0,255","appearance":"dark"},"_big":{"a":{"b":{"c":[%s]}}}}'
                    % ",".join(["1"] * 200000)).encode("utf-8")              # about 400 KB, 2.6 MB indented
        self.assertLess(len(one_line), limit)

        def near(n):
            return json.dumps({"_c": "x" * n, "theme": {"base": "0,0,255"}}).encode("utf-8")
        n = limit - 20 - len(near(0))
        twenty_under = near(n)                                              # the key added and the indent: over
        self.assertEqual(len(twenty_under), limit - 20)
        for raw, value in ((one_line, "light"), (one_line, "dark"), (twenty_under, "light")):   # "dark": held already
            error = self.refused(svc, raw, value=value, reason=reason)
            self.assertTrue(error.endswith("): fix or remove it"), error)
            self.assertEqual(config.read_config(self.path)[0], "object", "the reader still takes the file")
        # the edge: a file the change makes exactly as large as the reader takes is written
        written_empty = json.dumps({"_c": "", "theme": {"base": "0,0,255", "appearance": "light"}}, indent=2) + "\n"
        write_config(self.inst.data, near(limit - len(written_empty.encode("utf-8"))))
        status, answer = self.ask(svc, "theme.appearance", "light")
        self.assertEqual((status, answer.get("changed")), (200, True), answer)
        self.assertEqual(len(config_bytes(self.inst.data)), limit)
        self.assertEqual(config.read_config(self.path)[0], "object")

    def test_a_link_is_not_followed(self):
        svc = self.running()
        target = self.inst.dir / "elsewhere"
        target.mkdir()
        (target / "a").write_text("x")
        if not test_service_make_junction(self.path, target):
            self.fail("no junction could be made")
        try:
            self.refused(svc, None, reason="(it is a link, or a link is on the way to it)")
            self.assertEqual(sorted(p.name for p in target.iterdir()), ["a"], "nothing written through it")
        finally:
            os.rmdir(self.path)

    def test_a_file_that_cannot_be_opened_now_and_then_can(self):
        write_config(self.inst.data, {"theme": {"base": BLUE}})
        svc = self.running()
        before = config_bytes(self.inst.data)
        let_go = ThemeHeld.hold(self, self.path)
        status, answer = self.ask(svc, "theme.appearance", "light")
        error = answer["error"]
        self.assertEqual((status, error), (503, "data/config.json cannot be read right now: try again in a moment"))
        self.assertEqual(svc.theme.appearance, "dark")
        let_go()
        self.assertEqual(config_bytes(self.inst.data), before, "unchanged")
        status, answer = self.ask(svc, "theme.appearance", "light")
        self.assertEqual((status, answer["applied"]), (200, True), answer)
        self.assertEqual(json.loads(config_bytes(self.inst.data)), {"theme": {"base": BLUE, "appearance": "light"}})
        self.path.unlink()
        self.path.mkdir()
        try:
            self.assertEqual(self.refused(svc, None, status=503), error, "a folder in its place")
        finally:
            self.path.rmdir()

    def test_the_file_changed_while_the_rename_waits(self):
        """The rename held up (the test holds the file open) and the file's bytes changed from a
        second thread meanwhile: 503, and what the second thread wrote is what the file holds."""
        write_config(self.inst.data, {"theme": {"base": BLUE}})
        svc = self.running()
        f = open(self.path, "r+b")
        theirs = b'{"theme": {"base": "255,0,0"}, "_mine": "saved by an editor"}\n'

        def editor():
            time.sleep(0.4)
            f.seek(0)
            f.write(theirs)
            f.truncate()
            f.flush()
            os.fsync(f.fileno())
        t = threading.Thread(target=editor)
        t.start()
        t0 = time.monotonic()
        try:
            status, answer = self.ask(svc, "theme.appearance", "light")
        finally:
            t.join(5)
            f.close()
        self.assertEqual(status, 503, answer)
        self.assertEqual(answer["error"], "data/config.json changed while it was being written: nothing was changed, try again")
        self.assertLess(time.monotonic() - t0, 2.5)
        self.assertEqual(config_bytes(self.inst.data), theirs)
        self.assertEqual(svc.theme.appearance, "dark")
        self.assertEqual([p.name for p in self.inst.data.glob(".scdash-tmp-*")], [])

    def test_held_for_good_is_a_503_after_the_retries(self):
        write_config(self.inst.data, {"theme": {"base": BLUE}})
        svc = self.running()
        before = config_bytes(self.inst.data)
        with open(self.path, "rb"):
            t0 = time.monotonic()
            status, answer = self.ask(svc, "theme.appearance", "light")
            took = time.monotonic() - t0
        self.assertEqual(status, 503, answer)
        self.assertEqual(answer["error"], "data/config.json could not be written (PermissionError): nothing was changed")
        self.assertGreater(took, 1.5, "the rename was retried for about 2 s")
        self.assertEqual(config_bytes(self.inst.data), before)
        self.assertEqual(svc.theme.appearance, "dark")

    def test_the_read_back_fails_once(self):
        write_config(self.inst.data, {"theme": {"base": BLUE}})
        svc = self.running()
        real, calls = config.read_config, []

        def flaky(path, doubled=None):
            calls.append(doubled is not None)
            if len(calls) == 2:                        # the look's read of the file just written
                return "unreadable", "could not be opened (PermissionError)"
            return real(path, doubled=doubled)
        with mock.patch.object(service.config, "read_config", side_effect=flaky):
            status, answer = self.ask(svc, "theme.appearance", "light")
        self.assertEqual(calls, [True, False], "the write's read reports doubled keys; the look's does not")
        self.assertEqual((status, answer["changed"], answer["applied"]), (200, True, False), answer)
        self.assertEqual(answer["settings"]["theme.appearance"], "dark", "what the service runs with: not yet")
        self.assertEqual(json.loads(config_bytes(self.inst.data))["theme"]["appearance"], "light", "the file holds it")
        svc._next_theme_check = 0.0
        svc.tick()
        self.assertEqual(sent_theme(svc)["appearance"], "light", "the loop's next look applies it")

    def test_the_look_after_the_write_does_not_trust_the_signature(self):
        """Two writes of one size within about 1 ms can share a signature (the build's
        review): the look the write runs reads the file whatever its signature says. Here every
        signature is the same: a look that trusted it would read nothing and apply nothing."""
        write_config(self.inst.data, {"theme": {"base": BLUE}})
        svc = self.running()
        with mock.patch.object(service.config, "config_signature", return_value=(7, 7)):
            svc._theme_sig = (7, 7)                    # what the last look recorded
            status, answer = self.ask(svc, "theme.appearance", "light")
        self.assertEqual((status, answer["changed"], answer["applied"]), (200, True, True), answer)
        self.assertEqual(sent_theme(svc)["appearance"], "light")

    def test_each_400(self):
        svc = self.running()
        write_config(self.inst.data, {"theme": {"base": BLUE}})
        before = config_bytes(self.inst.data)
        keys = ("key must be one of: theme.base, theme.appearance, page.orientation, terminal.enabled, "   # S4: the fourth
                "page.controls, frames.enabled, stats.enabled, stats.limits, trade.enabled")   # plan T943 TD2       # plan DX §5.7; T619 stage F3; T658 S2, S5
        base = "three whole numbers from 0 to 255, like 0,0,255"
        cases = [({"key": k, "value": "light"}, keys) for k in ("theme", "theme.colour", "THEME.BASE", 5, None, ["theme.base"])]
        cases += [({"key": "theme.base", "value": v}, base)
                  for v in ("0,300,0", "blue", "0,0,255,0", "0.5,0,255", " 0,0,25" + "5" + " " * 25, [0, 255, 0], 5, None,
                            "0,0,255\n", "#0f0")]
        cases += [({"key": "theme.appearance", "value": v}, "appearance must be one of: dark, light, system")
                  for v in ("Light", "auto", "", ["dark"], True)]
        cases += [({"key": "page.orientation", "value": v}, "orientation must be one of: auto, landscape, portrait")
                  for v in ("Portrait", "follow", None, {"a": 1})]
        cases += [({"key": "theme.base", "value": GREEN, "extra": 1}, "unexpected field 'extra'"),
                  ({"key": "theme.base"}, "missing field 'value'"), ({"value": GREEN}, "missing field 'key'"),
                  ({}, "missing field 'key'")]
        self.assertEqual(len(" 0,0,25" + "5" + " " * 25), 33, "one over 32 characters, though parse_base would take it trimmed")
        for body, error in cases:
            status, answer = svc._api_settings(Req(body))
            self.assertEqual((status, answer), (400, {"error": error}), body)
        self.assertEqual(svc._api_settings(Req([1]))[0], 400, "a body that is not an object")
        self.assertEqual(config_bytes(self.inst.data), before)

    def test_a_service_started_with_base(self):
        write_config(self.inst.data, {"theme": {"base": RED}})
        self.inst.write_log(RUN_A)
        svc = Service(self.inst.data, self.inst.log, settings(), probe=Probe(False), names=lib.NAMES,
                      clock=Clock(time.time()), base=GREEN)
        self.services.append(svc)
        svc.start_reading()
        self.drain(svc)
        self.assertTrue(sent_theme(svc)["fixed"])
        before = config_bytes(self.inst.data)
        status, answer = self.ask(svc, "theme.base", BLUE)
        self.assertEqual((status, answer), (409, {"error": "the base color is fixed for this run: the service was started with --base"}))
        self.assertEqual(config_bytes(self.inst.data), before)
        for key, value in (("theme.appearance", "light"), ("page.orientation", "landscape")):
            status, answer = self.ask(svc, key, value)
            self.assertEqual((status, answer["applied"]), (200, True), (key, answer))
            self.assertEqual(answer["settings"]["theme.base"], GREEN, "the flag's base stays")
            self.assertTrue(answer["theme"]["fixed"])
        self.assertEqual(json.loads(config_bytes(self.inst.data)),
                         {"theme": {"base": RED, "appearance": "light"}, "page": {"orientation": "landscape"}})

    def test_before_the_first_read_and_at_a_stop(self):
        svc = self.make(running=False)
        status, answer = self.ask(svc, "theme.appearance", "light")
        self.assertEqual((status, answer["error"]), (503, "still reading the log: try again in a moment"))
        self.assertFalse(self.path.exists(), "nothing written before the first read")
        svc = self.running()
        svc._closing = True
        self.assertEqual(self.ask(svc, "theme.appearance", "light")[0], 503)
        self.assertFalse(self.path.exists())

    def test_the_user_block_is_left_alone_and_no_save_is_waited_for(self):
        svc = self.running()
        self.assertEqual(svc._api_timer_add(Req({"label": "Tea", "minutes": 5}))[0], 200)
        user = self.saved_user()
        self.assertEqual(len(user["timers"]), 1)
        with mock.patch.object(Service, "_write_snapshot", side_effect=AssertionError("a save of state.json")):
            for key, value in (("theme.base", GREEN), ("theme.appearance", "light"), ("page.orientation", "portrait")):
                self.assertEqual(self.ask(svc, key, value)[0], 200, key)
        self.assertEqual(self.saved_user(), user)
        self.assertEqual(svc.user_data["timers"], user["timers"])

    def test_the_restart_line_is_not_written_for_the_pop_up_s_own_change(self):
        write_config(self.inst.data, HAND_WRITTEN.encode("utf-8"))
        svc = self.running()
        for key, value, _ in ACCEPTED:
            self.ask(svc, key, value)
        log = svc.paths.log.read_text(encoding="utf-8")
        self.assertNotIn("a restart is needed", log)
        self.assertIn("config.json: theme.appearance set to light from the page", log)
        self.assertIn("theme appearance light (was dark)", log, "applied through the live look")


def test_service_make_junction(link, target):
    from test_service import make_junction
    return make_junction(link, target)


class SettingsOverHTTP(WiringCase):
    """POST /api/settings through the server: the guard, two changes at once, and the message."""

    def serve(self, **kw):
        self.inst.write_log(RUN_A)
        svc = self.make(running=False, **kw)
        t, out = run_in_thread(svc)
        self.addCleanup(lambda: (svc.request_stop(), t.join(15)))
        run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
        self.assertTrue(h.wait_until(lambda: answers(run["port"]), 5))
        return svc, run["port"], run["token"]

    def test_two_changes_at_once_are_both_in_the_file(self):
        svc, port, token = self.serve()
        results = {}

        def send(key, value):
            results[key] = post(port, token, "/api/settings", {"key": key, "value": value})[0]
        for _ in range(3):
            pairs = (("theme.appearance", random.choice(("light", "system"))),
                     ("page.orientation", random.choice(("portrait", "landscape"))),
                     ("theme.base", random.choice((GREEN, RED))))
            threads = [threading.Thread(target=send, args=p) for p in pairs]
            for th in threads:
                th.start()
            for th in threads:
                th.join(10)
            self.assertEqual(results, {k: 200 for k, _ in pairs})
            obj = json.loads(config_bytes(self.inst.data))
            self.assertEqual({k: obj[k.split(".")[0]][k.split(".")[1]] for k, _ in pairs}, dict(pairs))

    def test_the_message_comes_with_the_answer_with_no_game(self):
        svc, port, token = self.serve(process_check_seconds=10.0)
        for key, value, field in (("theme.base", GREEN, ("theme", "base")), ("page.orientation", "portrait", ("page", "orientation")),
                                  ("theme.appearance", "light", ("theme", "appearance"))):
            t0 = time.monotonic()
            status, _, raw = post(port, token, "/api/settings", {"key": key, "value": value})
            self.assertEqual(status, 200, raw)
            st = answers(port)
            self.assertEqual(st["service"][field[0]][field[1]], value, "the message after the answer has it")
            self.assertLess(time.monotonic() - t0, 1.0, "not the loop's next look, 10 s away")
        self.assertIn('data-orient="portrait"', h.request(port, "GET", "/")[2].decode("utf-8"), "a page opened afterwards")

    def test_the_guard(self):
        svc, port, token = self.serve()
        body = {"key": "theme.appearance", "value": "light"}
        cases = (({"Content-Type": "application/json", "Origin": "http://127.0.0.1:%d" % port}, 403),
                 ({"Content-Type": "application/json", server.TOKEN_HEADER: "wrong", "Origin": "http://127.0.0.1:%d" % port}, 403),
                 ({"Content-Type": "application/json", server.TOKEN_HEADER: token, "Origin": "http://evil.example"}, 403),
                 ({"Content-Type": "text/plain", server.TOKEN_HEADER: token, "Origin": "http://127.0.0.1:%d" % port}, 415))
        for hdr, want in cases:
            self.assertEqual(h.request(port, "POST", "/api/settings", hdr, body)[0], want, hdr)
        self.assertEqual(h.request(port, "GET", "/api/settings")[0], 405)
        self.assertFalse((self.inst.data / config.CONFIG_NAME).exists(), "nothing refused wrote anything")
        self.assertEqual(post(port, token, "/api/settings", body)[0], 200)
        self.assertTrue((self.inst.data / config.CONFIG_NAME).exists())



# ---------------------------------------------------------------------------- the picks (PLAN T277 stage P1)

def state_bytes(svc):
    f = svc.paths.data / "state.json"
    return f.read_bytes() if f.is_file() else None


class PicksRoutes(WiringCase):
    """NP-R1: the three routes take exactly the bodies of PLAN §4.2, answer its 400s and its 409,
    need what the other changing routes need, and a refusal changes nothing."""

    BAD = {"/api/picks/ores": [
        ({"ores": [{"ore": "Gold"}], "x": 1}, "unexpected field"),
        ({}, "missing field"),
        ({"ores": "Gold"}, "ores must be a list of at most 6"),
        ({"ores": [{"ore": o} for o in ("Gold", "Iron", "Beryl", "Quartz", "Copper", "Tin", "Taranite")]},
         "ores must be a list of at most 6"),
        ({"ores": [{"ore": "Gold", "min_quality": True}]}, "min_quality must be a whole number"),
        ({"ores": [{"ore": "Gold", "min_quality": 1001}]}, "min_quality must be a whole number"),
        ({"ores": [{"ore": "Gold", "min_quality": 600.5}]}, "min_quality must be a whole number"),
        ({"ores": [{"ore": "Gold", "x": 1}]}, "each entry of ores"),
        ({"ores": ["Gold"]}, "each entry of ores"),
        ({"ores": [{"ore": "Unobtainium"}]}, "no such ore: Unobtainium"),
        ({"ores": [{"ore": "x" * 10000}]}, "no such ore: " + "x" * 40),
        ({"ores": [{"ore": "Vlk Limpet"}]}, "Vlk Limpet has no spawn record in this build"),
        ({"ores": [{"ore": "Gold"}, {"ore": "gold"}]}, "an ore is listed twice: Gold")],
        "/api/picks/place": [
        ({"spot": "lyria", "x": 1}, "unexpected field"),
        ({}, "missing field"),
        ({"spot": True}, "no such place: True"),
        ({"spot": "nowhere"}, "no such place: nowhere"),
        ({"spot": "y" * 10000}, "no such place: " + "y" * 40),
        ({"spot": "nyx-i", "town": "nowhere"}, "no such town: nowhere"),            # T1081: a town of a ground spot
        ({"spot": "nyx-i", "town": 7}, "no such town: 7"),
        ({"spot": "lyria", "town": "liar-s-ford"}, "no such town: liar-s-ford"),
        ({"spot": None, "town": "liar-s-ford"}, "no such town: liar-s-ford")],
        "/api/picks/show": [
        ({"show": "picks", "x": 1}, "unexpected field"),
        ({"show": True}, "show must be one of: picks, plan"),
        ({"show": "PICKS"}, "show must be one of: picks, plan")]}
    GOOD = (("/api/picks/ores", {"ores": [{"ore": "Gold", "min_quality": None}]}),
            ("/api/picks/place", {"spot": "lyria"}), ("/api/picks/show", {"show": "plan"}))

    def post(self, port, path, body, token, origin=None):
        hdr = {"Content-Type": "application/json", server.TOKEN_HEADER: token,
               "Origin": origin or "http://127.0.0.1:%d" % port}
        return h.request(port, "POST", path, {k: v for k, v in hdr.items() if v is not None}, body)

    def test_guarded_refused_unchanged_then_accepted_over_http(self):
        self.inst.write_log(MINING_CUT)
        svc = self.make(running=True, names=LocationNames.load(config.LOCATIONS_FILE))      # Nyx I's towns (T1081)
        t, out = run_in_thread(svc)
        try:
            run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
            port, token = run["port"], run["token"]
            self.assertTrue(h.wait_until(lambda: answers(port), 5))
            self.assertTrue(h.wait_until(lambda: svc._first_read_done, 5))
            # The first read's save is written after the turn that marks the read done, outside
            # the lock: wait for it, or it can land between the two snapshots (T359, T344 fix round).
            self.assertTrue(h.wait_until(lambda: state_bytes(svc) is not None, 10), "the first save")
            before, saved = json.dumps(svc.user_data), state_bytes(svc)
            for path, body in self.GOOD:
                self.assertEqual(self.post(port, path, body, "")[0], 403, path)
                self.assertEqual(self.post(port, path, body, token + "x")[0], 403, path)
                self.assertEqual(self.post(port, path, body, token, origin="http://evil.example")[0], 403, path)
                big = json.dumps({"x": "z" * (65 * 1024)}).encode()
                self.assertEqual(self.post(port, path, big, token)[0], 413, path)
                for bad, reason in self.BAD[path]:
                    status, _, raw = self.post(port, path, bad, token)
                    self.assertEqual(status, 400, (path, bad if len(json.dumps(bad)) < 200 else "long"))
                    err = json.loads(raw)["error"]
                    self.assertIn(reason, err)
                    self.assertLessEqual(len(err), 120, "bounded")
                # control and bidi characters in a name are not repeated
                status, _, raw = self.post(port, path, {"ores": [{"ore": "Go‮ld\x07"}]} if path.endswith("ores")
                                           else {"spot": "ly‮ria\x07"} if path.endswith("place")
                                           else {"show": "pl‮an"}, token)
                self.assertEqual(status, 400)
                self.assertNotRegex(json.loads(raw)["error"], "[‮\x07]")
            self.assertEqual(json.dumps(svc.user_data), before, "nothing refused changed the user block")
            self.assertEqual(state_bytes(svc), saved, "nor state.json")
            # accepted: the table's own spelling is stored, and the next message has it
            status, _, raw = self.post(port, "/api/picks/ores", {"ores": [{"ore": "laranite", "min_quality": 600},
                                                                          {"ore": "TITANIUM", "min_quality": None}]}, token)
            self.assertEqual(status, 200, raw)
            self.assertEqual(set(json.loads(raw)), {"ok", "view"})
            self.assertEqual(svc.user_data["picks"]["ores"], [{"ore": "Laranite", "min_quality": 600},
                                                              {"ore": "Titanium", "min_quality": None}])
            got = board(svc)["picks"]
            first = {k: v for k, v in got["ores"][0].items()
                     if k not in ("best_spots", "modules")}        # T534's and T544's keys: test_bestspots, test_modules
            self.assertEqual((first, got["showing"]), ({"ore": "Laranite", "min_quality": "600"}, "picks"))
            self.assertEqual(self.saved_user()["picks"]["ores"][0]["ore"], "Laranite", "saved at once")
            status, _, raw = self.post(port, "/api/picks/place", {"spot": "Lyria"}, token)
            self.assertEqual(status, 200, raw)
            self.assertEqual(svc.user_data["picks"]["place"]["spot"], "lyria")
            self.assertEqual(svc.user_data["picks"]["place"]["anchor"], "new-babbage")
            self.assertEqual(board(svc)["picks"]["place"]["from"], "pick")
            self.assertNotIn("town", svc.user_data["picks"]["place"])
            status, _, raw = self.post(port, "/api/picks/place", {"spot": "nyx-i", "town": "liar-s-ford"}, token)
            self.assertEqual(status, 200, raw)
            self.assertEqual(self.saved_user()["picks"]["place"]["town"], "liar-s-ford")
            self.assertEqual(board(svc)["picks"]["place"]["town"]["map"], "Burchard's Main Site")
            self.assertEqual(self.post(port, "/api/picks/show", {"show": "plan"}, token)[0], 200)
            self.assertIsNone(svc.user_data["picks"]["over"])
            self.assertEqual(self.post(port, "/api/picks/place", {"spot": None}, token)[0], 200)
            self.assertIsNone(svc.user_data["picks"]["place"])
            self.assertEqual(len(svc.user_data["picks"]["ores"]), 2, "the ores stay")
            self.assertEqual(self.post(port, "/api/picks/ores", {"ores": []}, token)[0], 200)
            self.assertEqual(board(svc)["picks"]["ores"], [], "an empty list clears them")
        finally:
            svc.request_stop()
            t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)

    def test_a_missing_ore_table_is_409_and_judges_nothing(self):
        from scdash import refdata
        seeded = {"ores": [{"ore": "Laranite", "min_quality": 600}], "ores_at": "2026-11-30T16:05:00.000Z",
                  "over": None, "place": {"spot": "lyria", "at": "2026-11-30T16:04:40.000Z",
                                          "at_event": None, "anchor": "nowhere-known"}}
        self.inst.data.mkdir(parents=True, exist_ok=True)
        service.write_json(self.inst.data / "state.json", {"schema": 1, "user": {"picks": seeded}, "state": {}})
        with lib.TempDir() as empty, mock.patch.object(refdata, "_SHARED", refdata.RefData(folder=empty)):
            svc = self.started(TRAVEL_CUT)
            for path, body in PicksRoutes.GOOD:
                self.assertEqual(svc._api_picks_ores(Req(body)) if path.endswith("ores") else
                                 svc._api_picks_place(Req(body)) if path.endswith("place") else
                                 svc._api_picks_show(Req(body)),
                                 (409, {"error": "the ore table is missing: nothing to pick from"}), path)
            b = board(svc)["picks"]
            self.assertEqual((b["ores"], b["place_dropped"], b["showing"]), ([], False, None))
            for _ in range(3):
                svc._board_next_ms = 0
                svc.tick()
        svc.close()
        self.assertEqual(self.saved_user()["picks"], seeded, "the stored picks, byte for byte as they were")

    def test_a_table_whose_spots_or_ores_is_not_an_object_is_409_where_the_route_judges_by_it(self):
        """PLAN §4.2 (round 4): valid JSON, but `spots` (or `ores`) not an object. The place route
        judges by the spots, the ores route by both (an ore's spawn record is read from the spots),
        the show route by neither."""
        from scdash import refdata
        lyria = {"lyria": {"name": "Lyria", "kind": "moon", "body": "Lyria", "system": "Stanton"}}
        cases = (({"ores": {"Gold": {"tier": 1}}, "spots": ["lyria"]}, 409, 409),
                 ({"ores": ["Gold"], "spots": lyria}, 409, 200))
        for table, ores_status, place_status in cases:
            with self.subTest(table=table), lib.TempDir() as folder:
                (folder / "ores.json").write_text(json.dumps(table), encoding="utf-8")
                with mock.patch.object(refdata, "_SHARED", refdata.RefData(folder=folder)):
                    svc = self.started(TRAVEL_CUT)
                    self.assertTrue(svc.reader.state.ref.has_ores(), "valid JSON: read")
                    got = svc._api_picks_ores(Req({"ores": [{"ore": "Gold", "min_quality": None}]}))
                    self.assertEqual(got, svc.NO_ORE_TABLE if ores_status == 409 else got)
                    self.assertEqual(got[0], ores_status, got)
                    got = svc._api_picks_place(Req({"spot": "lyria"}))
                    self.assertEqual(got, svc.NO_ORE_TABLE if place_status == 409 else got)
                    self.assertEqual(got[0], place_status, got)
                    self.assertEqual(svc._api_picks_show(Req({"show": "plan"}))[0], 200)
                    self.assertEqual(svc.user_data["picks"]["ores"], [], "no ore was stored")
                    svc.close()


class PicksInService(WiringCase):
    def test_a_pick_made_while_state_json_is_unread_is_merged_on_top_of_the_file(self):
        """NP-R2."""
        self.inst.write_log(MINING_CUT)
        folder = self.inst.data / "state.json"
        folder.mkdir(parents=True)
        svc = self.make(running=True, state_save_seconds=2.0)
        svc.start_reading()
        self.drain(svc)
        self.assertFalse(svc._user_loaded)
        self.assertEqual(svc._api_picks_ores(Req({"ores": [{"ore": "Gold", "min_quality": 900}]}))[0], 200)
        got = board(svc)["picks"]["ores"]
        self.assertEqual([{k: v for k, v in o.items() if k not in ("best_spots", "modules")} for o in got],
                         [{"ore": "Gold", "min_quality": "900"}], "in the next message")
        self.assertEqual(got[0]["best_spots"]["floor"], 900, "T534: its best spots at its own floor")
        folder.rmdir()
        file_picks = {"ores": [{"ore": "Iron", "min_quality": None}], "ores_at": "2026-11-26T23:00:00.000Z",
                      "over": None, "place": {"spot": "lyria", "at": "2026-11-26T23:00:00.000Z",
                                              "at_event": "2026-11-27T06:00:00.000Z", "anchor": "new-babbage"}}
        service.write_json(folder, {"schema": 1, "user": {"picks": file_picks}, "state": {}})
        svc._next_user_try = 0.0
        svc.tick()
        self.assertTrue(svc._user_loaded)
        self.assertEqual(svc.user_data["picks"]["ores"], [{"ore": "Gold", "min_quality": 900}], "the newer list wins")
        self.assertEqual(svc.user_data["picks"]["place"], file_picks["place"], "the file's place stays")
        self.assertEqual(self.saved_user()["picks"], svc.user_data["picks"])

    def test_saved_and_read_back_the_same_and_a_block_without_picks_reads_as_none(self):
        svc = self.started(MINING_CUT)
        self.assertEqual(svc._api_picks_ores(Req({"ores": [{"ore": "Gold", "min_quality": 950}]}))[0], 200)
        self.assertEqual(svc._api_picks_place(Req({"spot": "aaron-halo"}))[0], 200)
        saved = self.saved_user()["picks"]
        svc.close()
        again = self.started(MINING_CUT)
        self.assertEqual(again.user_data["picks"], saved)
        self.assertEqual(service.user_block_from_file({"picks": saved}), ({"picks": saved}, []))
        self.assertEqual(service.user_block_from_file({"timers": []}), ({}, []))
        self.assertEqual(board(again)["picks"]["place"]["spot"], "aaron-halo", "kept over a restart")
        out, left = service.user_block_from_file({"picks": {"ores": [{"ore": "x" * 41}], "place": 5}})
        self.assertEqual((out["picks"]["ores"], out["picks"]["place"], len(left)), ([], None, 2))

    def test_the_service_drops_the_place_and_nothing_else_not_while_half_read(self):
        """NP-R5 in the service: a quantum target after the pick drops it; the ores stay."""
        svc = self.started(MINING_CUT)
        self.assertEqual(svc._api_picks_ores(Req({"ores": [{"ore": "Gold", "min_quality": None}]}))[0], 200)
        self.assertEqual(svc._api_picks_place(Req({"spot": "lyria"}))[0], 200)
        with mock.patch.object(service.pickslib, "place_dropped", return_value=True):
            svc._busy_since = 1.0                        # catching up on a large log
            svc._board_next_ms = 0
            svc._update_board(svc.clock.now())
            self.assertIsNotNone(svc.user_data["picks"]["place"], "not while a large log is half read")
            self.assertEqual(svc._api_picks_place(Req({"spot": "lyria"}))[0], 503)
            svc._busy_since = None
        self.inst.write_log(TRAVEL_CUT[len(MINING_CUT):], "ab")     # a quantum target is chosen
        self.drain(svc)
        self.assertIsNone(svc.user_data["picks"]["place"])
        self.assertEqual(svc.user_data["picks"]["ores"], [{"ore": "Gold", "min_quality": None}])
        self.assertIsNone(self.saved_user()["picks"]["place"])
        self.assertFalse(board(svc)["picks"]["place_dropped"], "built again without it")
        self.assertIn("the place picked by hand (lyria) is dropped", svc.paths.log.read_text(encoding="utf-8"))

    def test_with_a_plan_loaded_the_ores_route_sets_over_and_the_show_route_switches(self):
        """NP-R1, NP-R4 across the service: the ores route stores the current plan key as `over`;
        the show route's "picks" sets `over` to it, "plan" to null."""
        self.inst.data.mkdir(parents=True, exist_ok=True)
        (self.inst.data / "plan.json").write_text(json.dumps(
            {"schema": 1, "runs": [{"id": "r1", "name": "Run", "kind": "mining", "status": "in_progress",
                                    "targets": ["Agricium", "Beryl"]}]}), encoding="utf-8")
        svc = self.started(MINING_CUT)
        svc._next_plan_check = 0.0
        svc.tick()
        self.assertEqual(service.pickslib.plan_key(svc.plans.plan), "run:r1")
        self.assertEqual(svc._api_picks_ores(Req({"ores": [{"ore": "Gold", "min_quality": None}]}))[0], 200)
        self.assertEqual(svc.user_data["picks"]["over"], "run:r1")
        self.assertEqual(board(svc)["picks"]["showing"], "picks")
        self.assertEqual(svc._api_picks_show(Req({"show": "plan"}))[0], 200)
        self.assertIsNone(svc.user_data["picks"]["over"])
        self.assertEqual(board(svc)["picks"]["showing"], "plan")
        self.assertEqual(svc._api_picks_show(Req({"show": "picks"}))[0], 200)
        self.assertEqual(svc.user_data["picks"]["over"], "run:r1")
        self.assertEqual(board(svc)["picks"]["showing"], "picks")
        self.assertEqual(self.saved_user()["picks"]["over"], "run:r1")

    def test_a_key_a_later_build_wrote_inside_picks_survives_the_service_and_stays_out_of_the_payload(self):
        """Plan review T301: read from state.json, kept through a
        pick, saved again; never sent."""
        later = {"items": [{"name": "Hull scrap"}]}
        self.inst.data.mkdir(parents=True, exist_ok=True)
        service.write_json(self.inst.data / "state.json",
                           {"schema": 1, "user": {"picks": {"ores": [], "later_group": later}}, "state": {}})
        svc = self.started(MINING_CUT)
        self.assertEqual(svc.user_data["picks"]["later_group"], later)
        self.assertEqual(svc._api_picks_ores(Req({"ores": [{"ore": "Gold", "min_quality": None}]}))[0], 200)
        self.assertEqual(svc._api_picks_place(Req({"spot": "lyria"}))[0], 200)
        self.assertEqual(svc._api_picks_show(Req({"show": "plan"}))[0], 200)
        self.assertEqual(self.saved_user()["picks"]["later_group"], later)
        self.assertNotIn("Hull scrap", json.dumps(board(svc)))
        svc.close()
        self.assertEqual(self.saved_user()["picks"]["later_group"], later)

    def test_the_service_fallback_board_carries_the_empty_picks_block(self):
        fb = service.fallback_board(types.SimpleNamespace(plan=None, notice=None), RuntimeError("x"))
        self.assertEqual(fb["picks"], service.pickslib.empty_block())

    def test_a_changed_hint_is_in_the_next_message_with_no_other_change(self):
        """NP-R35."""
        svc = self.started(MINING_CUT)
        builds = svc.board_builds
        svc.tick()
        self.assertEqual(svc.board_builds, builds)
        svc.board_hints["catalog_rev"] = "3f9a1c"
        svc.tick()
        self.assertEqual(svc.board_builds, builds + 1)
        self.assertEqual(board(svc)["picks"]["catalog_rev"], "3f9a1c")
        svc.board_hints["last_seen"] = {"spot": "lyria", "name": "Lyria", "text": "Last seen Nov 30, 7:56 AM"}
        svc.tick()
        self.assertEqual(board(svc)["picks"]["last_seen"], svc.board_hints["last_seen"], "no place known here")
        self.assertEqual(svc.board_builds, builds + 2)


# ---------------------------------------------------------------------------- PLAN T277 §4.3: the place suggestion

from datetime import timedelta, timezone                         # noqa: E402
from scdash.names import LocationNames                           # noqa: E402
from scdash.refdata import RefData                               # noqa: E402
from scdash.words import day_clock, parse_time                   # noqa: E402

PACIFIC = timezone(timedelta(hours=-8), "PST")
WALK_NAMES = LocationNames({
    "Outpost_Bloom_A": {"name": "An outpost on Bloom", "short": "Outpost A", "kind": "outpost",
                        "place": "outpost-bloom-a", "body": "Bloom", "system": "Pyro"},
    "Somewhere_Else": {"name": "A city", "short": "City", "kind": "landing zone", "place": "a-city",
                       "body": None, "system": "Stanton"},
})
WALK_REF = RefData()
END = "2026-11-30T15:56:00.000Z"                                 # 7:56 AM in PACIFIC


def summary(start, session=None, places=(), jumps=(), end=END):
    """An invented session summary: its start names the file (service.summary_name), so names sort by it."""
    return {"session": session or "s-" + start, "start": start, "end": end, "build": "1",
            "ended": {"how": "quit", "t": end, "reason": None},
            "places": [{"code": c, "name": c, "place": p, "t": start, "how": "inventory"} for c, p in places],
            "jumps": [{"t": start, "target": {"code": "X", "name": "X", "place": "x"}, "from": None, "fuel": None,
                       "arrived": None, "closed_by": None} for _ in range(jumps)] if isinstance(jumps, int) else list(jumps)}


class LastSeenWalk(unittest.TestCase):
    """NP-R27: §4.3's walk (`service.last_seen`), on invented summaries in a temporary folder."""

    def setUp(self):
        self.tmp = lib.TempDir()
        self.d = self.tmp.__enter__()

    def tearDown(self):
        self.tmp.__exit__(None, None, None)

    def put(self, sm=None, raw=None, name=None):
        name = name or service.summary_name(sm)
        (self.d / name).write_bytes(raw if raw is not None else json.dumps(sm).encode("utf-8"))
        return name

    def walk(self, current=None):
        return service.last_seen(self.d, current, WALK_NAMES, WALK_REF, tz=PACIFIC)

    def test_the_newest_summary_with_a_place_gives_its_last_place_worded_with_its_end(self):
        self.put(summary("2026-11-29T10:00:00", places=[("A", "hur-l2")]))
        self.put(summary("2026-11-30T09:00:00", places=[("A", "a-city"), ("B", "lyria")]))
        self.assertEqual(self.walk(), ({"spot": "lyria", "name": "Lyria", "text": "Last seen: Lyria, Nov 30, 7:56 AM"}, 0))

    def test_a_jump_and_no_place_ends_the_walk_with_nothing(self):
        self.put(summary("2026-11-29T10:00:00", places=[("B", "lyria")]))
        self.put(summary("2026-11-30T09:00:00", jumps=1))
        self.assertEqual(self.walk(), (None, 0))

    def test_neither_is_passed_over(self):
        self.put(summary("2026-11-29T10:00:00", places=[("B", "lyria")]))
        self.put(summary("2026-11-30T09:00:00"))
        self.assertEqual(self.walk()[0]["spot"], "lyria")

    def test_the_current_session_s_own_summary_is_left_out(self):
        self.put(summary("2026-11-29T10:00:00", places=[("B", "lyria")]))
        self.put(summary("2026-11-30T09:00:00", session="now", places=[("Outpost_Bloom_A", None)]))
        self.assertEqual(self.walk(current="now")[0]["spot"], "lyria")
        self.assertEqual(self.walk(current=None)[0]["spot"], "bloom", "not left out when it is not the current one")

    def test_orders_3_to_5_and_no_spot_no_suggestion(self):
        base = next(p for p, s in WALK_REF._pick_index()[1].items() if p != s)   # an asteroid base of a group
        cases = [(("A", "arc-l1"), "arc-l1-field"),                                # 3: a station's field by name
                 (("A", base), WALK_REF.spot_by_places(base)),                     # 4: the spot whose places hold it
                 (("Outpost_Bloom_A", None), "bloom"),                             # 5: its body (the code's entry)
                 (("Somewhere_Else", None), None)]                                 # no spot: nothing
        for i, (place, spot) in enumerate(cases):
            with self.subTest(place=place):
                self.put(summary("2026-12-0%dT09:00:00" % (i + 1), places=[place]))
                got = self.walk()[0]
                self.assertEqual(got and got["spot"], spot)

    def test_with_no_end_time_the_place_s_own_time_and_with_neither_no_time(self):
        self.put(summary("2026-11-30T15:56:00Z", places=[("B", "lyria")], end=None))
        self.assertEqual(self.walk()[0]["text"], "Last seen: Lyria, Nov 30, 7:56 AM")
        sm = summary("2026-12-01T09:00:00", places=[("B", "lyria")], end=None)
        sm["places"][0]["t"] = None
        self.put(sm)
        self.assertEqual(self.walk()[0]["text"], "Last seen: Lyria")

    def test_a_damaged_summary_is_skipped_and_counted(self):
        self.put(summary("2026-11-28T10:00:00", places=[("B", "lyria")]))
        self.put(raw=b"{not json", name="2026-11-30T09-00-00Z_1.json")
        self.put(raw=b"[1, 2]", name="2026-11-30T08-00-00Z_1.json")
        self.put(raw=json.dumps({"places": {"a": 1}}).encode(), name="2026-11-30T07-00-00Z_1.json")
        self.put(raw=json.dumps({"places": [5]}).encode(), name="2026-11-30T06-00-00Z_1.json")
        self.put(raw=json.dumps({"jumps": "x"}).encode(), name="2026-11-30T05-00-00Z_1.json")
        self.put(raw=b"\xff\xfe", name="2026-11-30T04-00-00Z_1.json")
        self.assertEqual(self.walk(), ({"spot": "lyria", "name": "Lyria", "text": "Last seen: Lyria, Nov 30, 7:56 AM"}, 6))

    def test_a_deeply_nested_summary_under_1_mb_is_skipped_and_counted_and_the_walk_goes_on(self):
        """Review T312, F1: about 400 KB of nested lists makes the JSON reader raise RecursionError.
        It is a damaged summary like any other: counted, and the older good one is still read."""
        self.put(summary("2026-11-28T10:00:00", places=[("B", "lyria")]))
        self.put(raw=b"[" * 200000 + b"]" * 200000, name="2026-11-30T09-00-00Z_1.json")
        self.assertEqual(self.walk(), ({"spot": "lyria", "name": "Lyria", "text": "Last seen: Lyria, Nov 30, 7:56 AM"}, 1))

    def test_a_file_over_1_mb_is_not_read_and_counted(self):
        self.put(summary("2026-11-28T10:00:00", places=[("B", "lyria")]))
        big = summary("2026-11-30T09:00:00", places=[("A", "hur-l2")])
        big["pad"] = "x" * service.LAST_SEEN_BYTES
        self.put(big)
        self.assertEqual(self.walk()[1], 1)
        self.assertEqual(self.walk()[0]["spot"], "lyria")

    def test_at_most_20_files_are_opened(self):
        self.put(summary("2026-11-01T09:00:00", places=[("B", "lyria")]))
        for i in range(service.LAST_SEEN_FILES - 1):
            self.put(summary("2026-11-%02dT09:00:00" % (i + 2)))
        self.assertEqual(self.walk()[0]["spot"], "lyria", "the 20th newest is read")
        self.put(summary("2026-11-28T09:00:00"))
        self.assertEqual(self.walk(), (None, 0), "the 21st newest is not")
        opened = []
        real = open

        def counting(path, *a, **kw):
            opened.append(path)
            return real(path, *a, **kw)
        with mock.patch("builtins.open", counting):
            self.walk()
        self.assertEqual(len(opened), service.LAST_SEEN_FILES)

    def test_never_raises(self):
        self.assertEqual(service.last_seen(self.d / "missing", None, WALK_NAMES, WALK_REF), (None, 0))
        self.put(summary("2026-11-30T09:00:00", places=[("B", "lyria")]))
        with mock.patch.object(WALK_REF, "mining_spot", side_effect=RuntimeError("x")):
            self.assertEqual(self.walk(), (None, 0))
        self.assertEqual(service.last_seen(self.d, None, WALK_NAMES, WALK_REF, linked=lambda p: True), (None, 0))

    def test_a_file_behind_a_link_is_not_read(self):
        name = self.put(summary("2026-11-30T09:00:00", places=[("B", "lyria")]))
        got = service.last_seen(self.d, None, WALK_NAMES, WALK_REF, linked=lambda p: p.name == name)
        self.assertEqual(got, (None, 1))


class LastSeenInService(WiringCase):
    """The service works the suggestion out at its start and at each session start, outside the
    loop's lock, and hands it to the build in `hints` (NP-R27, NP-R35; PLAN §4.3)."""

    LYRIA = summary("2026-11-20T09:00:00", session="older", places=[("B", "lyria")])
    SECOND = MINING_CUT.replace(b"(15 11 12)", b"(16 11 12)", 1)      # another session: its first line differs
    FIRST = b"".join(RUN_A.splitlines(True)[:34])                     # run_a before line 35 names its place

    def put(self, sm):
        d = self.inst.data / "sessions"
        d.mkdir(parents=True, exist_ok=True)
        (d / service.summary_name(sm)).write_text(json.dumps(sm), encoding="utf-8")

    def expected(self):
        return {"spot": "lyria", "name": "Lyria", "text": "Last seen: Lyria, %s" % day_clock(parse_time(END))}

    def test_at_the_start_the_current_session_s_own_summary_left_out(self):
        self.put(self.LYRIA)
        svc = self.started(RUN_A, running=False)
        self.assertEqual(svc.summaries_written, 1, "run_a's own summary, which names New Babbage")
        self.assertEqual(svc.board_hints["last_seen"], self.expected())

    def test_at_a_session_start_and_never_in_between_and_the_next_message_carries_it(self):
        svc = self.started(self.FIRST)
        self.assertIsNone(svc.board_hints["last_seen"])
        self.put(self.LYRIA)
        self.drain(svc)
        self.assertIsNone(svc.board_hints["last_seen"], "the same session: not looked again")
        builds = svc.board_builds
        self.inst.write_log(self.SECOND)
        self.drain(svc)
        self.assertEqual(svc.summaries_written, 1, "the first session's, which names no place: passed over")
        self.assertEqual(svc.board_hints["last_seen"], self.expected())
        self.assertEqual(board(svc)["picks"]["last_seen"], self.expected(), "in the message: no place known here")
        self.assertIsNone(board(svc)["picks"]["place"], "the suggestion is never the place")
        self.assertGreater(svc.board_builds, builds)

    def test_a_previous_session_whose_last_place_is_no_spot_gives_nothing(self):
        """The newest summary's last place gives no spot, so the walk ends there with nothing, although
        an older summary holds a spot (PLAN §4.3, round 5a). The place is New Babbage, which gives no
        spot only in this test's place table, where it has no body: with the real tables it is
        microTech's, by order 5."""
        svc = self.started(MINING_CUT)
        self.put(self.LYRIA)
        self.inst.write_log(self.SECOND)
        self.drain(svc)
        self.assertEqual(svc.summaries_written, 1)
        self.assertIsNone(svc.board_hints["last_seen"])

    def test_a_changed_hint_alone_is_in_the_next_message(self):
        """NP-R35 for the hint this stage fills: the turn that works it out returns busy, and the very
        next turn builds once and sends it, with nothing else changed."""
        svc = self.started(MINING_CUT)
        self.put(self.LYRIA)
        builds, sig = svc.board_builds, svc._board_inputs()
        svc._hint_session = "a session before this one"            # as at a session start
        self.assertTrue(svc.tick(), "busy: the next turn comes at once")
        self.assertEqual(svc._board_inputs()[:-1], sig[:-1], "only the hints changed")
        svc.tick()
        self.assertEqual(svc.board_builds, builds + 1)
        self.assertEqual(board(svc)["picks"]["last_seen"], self.expected())

    def test_the_walk_runs_outside_the_service_s_lock(self):
        """Review T312, T1 (PLAN §4.3: "outside the main loop's lock"): at the start and at a session
        start, the walk is called while no thread holds `_lock` (another thread can take it at once)."""
        self.put(self.LYRIA)
        svc = self.make(running=False)
        real, calls = service.last_seen, []

        def try_lock(got):
            ok = svc._lock.acquire(timeout=0)
            if ok:
                svc._lock.release()                # an RLock is released by the thread that took it
            got.append(ok)

        def spy(*a, **kw):
            got = []
            t = threading.Thread(target=try_lock, args=(got,))
            t.start()
            t.join()
            calls.append(got[0])
            return real(*a, **kw)
        self.inst.write_log(RUN_A)
        with mock.patch.object(service, "last_seen", spy):
            svc.start_reading()
            svc._hint_session = "a session before this one"        # as at a session start
            svc.tick()
        self.assertEqual(calls, [True, True], "called twice, each time with the lock free")

    def test_a_damaged_summary_is_said_in_one_log_line(self):
        self.put(self.LYRIA)
        d = self.inst.data / "sessions"
        (d / "2026-11-29T09-00-00Z_1.json").write_bytes(b"{")
        (d / "2026-11-28T09-00-00Z_1.json").write_bytes(b"[]")
        svc = self.make(running=True)
        with self.assertLogs(svc.log, "INFO") as cm:
            svc.start_reading()
        lines = [x for x in cm.output if "place suggestion" in x]
        self.assertEqual(len(lines), 1)
        self.assertIn("passed over 2 session summaries", lines[0])
        self.assertEqual(svc.board_hints["last_seen"], self.expected())


# ---------------------------------------------------------------------------- the pick groups (stage FW1)

import test_pickgroups as pg                                   # noqa: E402 - the stand-in tables, the fixtures

PIN_TITLE = "Verified Bounty: Example Target"


def group_ref(folder):
    """The stand-in tables (tests/test_pickgroups.py, `StandIn`) with an invented prices.json in
    `folder`: families, commodities and blueprints that can be picked."""
    rows = {c: {"rows": [{"terminal": "T", "place": "arc-l1", "buy": 10, "sell": 12, "date": "2026-11-30"}]}
            for c in pg.COMMODITIES}
    (folder / "prices.json").write_text(json.dumps({"commodities": rows}), encoding="utf-8")
    return pg.StandIn(prices=folder / "prices.json")


def hold(svc, mid=pg.M1, cls=None):
    """An invented contract accepted (or `cls`, an end) in the service's state, one second on."""
    from scdash.events import ContractAccepted
    st = svc.reader.state
    st.apply((cls or ContractAccepted)(session=st.session["id"], offset=10 ** 9 + st.session["events"],
                                       t=(st.session["last_t"] or 0.0) + 1.0, title=PIN_TITLE, mission_id=mid))


class PickGroupRoutes(WiringCase):
    """The three routes take exactly their bodies, answer their 400s and 409, need what
    the other changing routes need, and a refusal leaves the user block and state.json as they were.
    The server refuses a body naming a field twice on every route (stage FW1, the lead's ruling)."""

    BAD = {"/api/picks/group": [
        ({"group": "goods", "items": [], "x": 1}, "unexpected field"),
        ({"group": "goods"}, "missing field"),
        ({"group": True, "items": []}, "no such group: True"),
        ({"group": "ores", "items": []}, "no such group: ores"),
        ({"group": "goods", "items": "Gold"}, "items must be a list of at most 6"),
        ({"group": "crafts", "items": [{"key": "a"}] * 5}, "items must be a list of at most 4"),
        ({"group": "goods", "items": [{"key": "Gold", "up_to": "Hard"}]}, "each entry of items"),
        ({"group": "contracts", "items": [{"key": pg.FAM, "x": 1}]}, "each entry of items"),
        ({"group": "goods", "items": ["Gold"]}, "each entry of items"),
        ({"group": "goods", "items": [{"key": "Gold"}, {"key": "gold"}]}, "gold is listed twice"),
        ({"group": "goods", "items": [{"key": "Unobtainium"}]}, "no such commodity: Unobtainium"),
        ({"group": "goods", "items": [{"key": True}]}, "no such commodity: True"),
        ({"group": "goods", "items": [{"key": "x" * 10000}]}, "no such commodity: " + "x" * 40),
        ({"group": "contracts", "items": [{"key": "nope"}]}, "no such contract family: nope"),
        ({"group": "crafts", "items": [{"key": "nope"}]}, "no such blueprint: nope"),
        ({"group": "contracts", "items": [{"key": pg.FAM, "up_to": "Very hard"}]},
         "no such tier for %s: Very hard" % pg.FAM[:40]),
        ({"group": "contracts", "items": [{"key": pg.FAM, "up_to": "Super"}]}, "no such tier for")],
        "/api/picks/group/show": [
        ({"group": "goods", "show": "plan", "x": 1}, "unexpected field"),
        ({"group": "goods"}, "missing field"),
        ({"group": "contracts", "show": "plan"}, "no such group: contracts"),
        ({"group": True, "show": "plan"}, "no such group: True"),
        ({"group": "goods", "show": True}, "show must be one of: picks, plan"),
        ({"group": "goods", "show": "PICKS"}, "show must be one of: picks, plan")],
        "/api/picks/pin": [
        ({"mission": None, "x": 1}, "unexpected field"),
        ({}, "missing field"),
        ({"mission": True}, "no such contract held"),
        ({"mission": "y" * 10000}, "no such contract held"),
        ({"mission": "not-held"}, "no such contract held")]}       # no id in the words (review T453)
    GOOD = (("/api/picks/group", {"group": "goods", "items": [{"key": "Titanium"}]}),
            ("/api/picks/group/show", {"group": "goods", "show": "plan"}),
            ("/api/picks/pin", {"mission": None}))
    TWICE = {"/api/picks/group": b'{"group": "goods", "group": "crafts", "items": []}',
             "/api/picks/group/show": b'{"group": "goods", "show": "plan", "show": "picks"}',
             "/api/picks/pin": b'{"mission": null, "mission": "x"}'}
    SNEAKY = {"/api/picks/group": {"group": "goods", "items": [{"key": "Ti‮tan\x07ium"}]},
              "/api/picks/group/show": {"group": "go‮ods\x07", "show": "plan"},
              "/api/picks/pin": {"mission": "m‮ission\x07"}}

    def post(self, port, path, body, token, origin=None):
        return PicksRoutes.post(self, port, path, body, token, origin)

    def test_guarded_refused_unchanged_then_accepted_over_http(self):
        from scdash import refdata
        self.inst.write_log(MINING_CUT)
        with lib.TempDir() as folder, mock.patch.object(refdata, "_SHARED", group_ref(folder)):
            svc = self.make(running=True)
            t, out = run_in_thread(svc)
            try:
                run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
                port, token = run["port"], run["token"]
                self.assertTrue(h.wait_until(lambda: answers(port), 5))
                self.assertTrue(h.wait_until(lambda: svc._first_read_done, 5))
                # The first read's save is written after the turn that marks the read done, outside
                # the lock: wait for it, or it can land between the two snapshots (T344 fix round).
                self.assertTrue(h.wait_until(lambda: state_bytes(svc) is not None, 10), "the first save")
                before, saved = json.dumps(svc.user_data), state_bytes(svc)
                for path, body in self.GOOD:
                    self.assertEqual(self.post(port, path, body, "")[0], 403, path)
                    self.assertEqual(self.post(port, path, body, token + "x")[0], 403, path)
                    self.assertEqual(self.post(port, path, body, token, origin="http://evil.example")[0], 403, path)
                    big = json.dumps({"x": "z" * (65 * 1024)}).encode()
                    self.assertEqual(self.post(port, path, big, token)[0], 413, path)
                    status, _, raw = self.post(port, path, self.TWICE[path], token)
                    self.assertEqual((status, json.loads(raw)["error"]), (400, "a field is named twice"), path)
                    for bad, reason in self.BAD[path]:
                        status, _, raw = self.post(port, path, bad, token)
                        self.assertEqual(status, 400, (path, bad if len(json.dumps(bad)) < 200 else "long"))
                        err = json.loads(raw)["error"]
                        self.assertIn(reason, err)
                        if reason == "no such contract held":
                            self.assertEqual(err, reason, "the words say what went wrong, no id (review T453)")
                        self.assertLessEqual(len(err), 120, "bounded")
                    status, _, raw = self.post(port, path, self.SNEAKY[path], token)
                    self.assertEqual(status, 400, path)
                    self.assertNotRegex(json.loads(raw)["error"], "[‮\x07]")
                self.assertEqual(json.dumps(svc.user_data), before, "nothing refused changed the user block")
                self.assertEqual(state_bytes(svc), saved, "nor state.json")
                # P1's routes refuse a doubled field too, nested as well; a normal body still passes
                for path, raw_body in (("/api/picks/show", b'{"show": "plan", "show": "picks"}'),
                                       ("/api/picks/ores", b'{"ores": [{"ore": "Gold", "ore": "Iron"}]}')):
                    status, _, raw = self.post(port, path, raw_body, token)
                    self.assertEqual((status, json.loads(raw)["error"]), (400, "a field is named twice"), path)
                self.assertEqual(self.post(port, "/api/picks/show", {"show": "plan"}, token)[0], 200)
                # accepted: the table's own spelling is stored, `at` stamped, the next message has it
                status, _, raw = self.post(port, "/api/picks/group", {"group": "goods", "items": [
                    {"key": "titanium"}, {"key": "DISTILLED spirits"}]}, token)
                self.assertEqual(status, 200, raw)
                self.assertEqual(set(json.loads(raw)), {"ok", "view"})
                stored = svc.user_data["picks"]["goods"]
                self.assertEqual((stored["items"], stored["over"]),
                                 ([{"key": "Titanium"}, {"key": "Distilled Spirits"}], None))
                self.assertIsNotNone(stored["at"])
                self.assertEqual(board(svc)["picks"]["goods"]["items"], [{"key": "Titanium"}, {"key": "Distilled Spirits"}])
                self.assertEqual(self.saved_user()["picks"]["goods"], stored, "saved at once")
                for name, items in (("contracts", [{"key": pg.FAM.upper(), "up_to": "Hard"}]),
                                    ("crafts", [{"key": "QDRV-S03-EXAMPLE-DRIVE"}])):
                    self.assertEqual(self.post(port, "/api/picks/group", {"group": name, "items": items}, token)[0], 200)
                self.assertEqual(svc.user_data["picks"]["contracts"]["items"], [{"key": pg.FAM, "up_to": "Hard"}])
                self.assertEqual(svc.user_data["picks"]["crafts"]["items"], [{"key": "qdrv-s03-example-drive"}])
                self.assertEqual(self.post(port, "/api/picks/group/show", {"group": "goods", "show": "picks"}, token)[0], 200)
                hold(svc)
                self.assertEqual(self.post(port, "/api/picks/pin", {"mission": pg.M1}, token)[0], 200)
                self.assertEqual(svc.user_data["picks"]["pin"]["mission"], pg.M1)
                self.assertEqual(board(svc)["picks"]["pin"]["title"], PIN_TITLE)
                self.assertEqual(self.post(port, "/api/picks/pin", {"mission": None}, token)[0], 200)
                self.assertNotIn("pin", svc.user_data["picks"], "cleared: absent")
                self.assertEqual(self.post(port, "/api/picks/group", {"group": "goods", "items": []}, token)[0], 200)
                self.assertEqual(board(svc)["picks"]["goods"]["items"], [], "an empty list clears it")
                self.assertEqual(len(svc.user_data["picks"]["contracts"]["items"]), 1, "the others stay")
            finally:
                svc.request_stop()
                t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)

    def test_a_missing_table_is_409_and_the_stored_group_is_the_same_bytes_after_a_run(self):
        """A missing table judges nothing, per group: main's RefData (no family or blueprint lookup) with no prices.json."""
        from scdash import refdata
        seeded = {"ores": [], "ores_at": None, "over": None, "place": None,
                  "contracts": {"items": [{"key": pg.FAM, "up_to": "Hard"}], "at": "2026-11-30T16:10:00.000Z"},
                  "goods": {"items": [{"key": "Titanium"}], "at": "2026-11-30T16:11:00.000Z", "over": None},
                  "crafts": {"items": [{"key": "qdrv-s03-example-drive"}], "at": "2026-11-30T16:12:00.000Z"}}
        self.inst.data.mkdir(parents=True, exist_ok=True)
        service.write_json(self.inst.data / "state.json", {"schema": 1, "user": {"picks": seeded}, "state": {}})
        with lib.TempDir() as empty, mock.patch.object(refdata, "_SHARED",
                                                       refdata.RefData(folder=empty, prices=empty / "prices.json")):
            svc = self.started(TRAVEL_CUT)
            for name in pg.pickgroups.GROUP_NAMES:
                table = pg.pickgroups.GROUPS[name]["table"]
                self.assertEqual(svc._api_picks_group(Req({"group": name, "items": [{"key": "x"}]})),
                                 (409, {"error": "the %s table is missing: nothing to pick from" % table}), name)
                b = board(svc)["picks"][name]
                self.assertEqual((b["items"], b["left_out"]), ([], 0), name)
            for _ in range(3):
                svc._board_next_ms = 0
                svc.tick()
        svc.close()
        for name in pg.pickgroups.GROUP_NAMES:
            self.assertEqual(json.dumps(self.saved_user()["picks"][name]), json.dumps(seeded[name]), name)


class PickGroupsInService(WiringCase):
    def test_operations_made_while_state_json_is_unread_are_merged_on_top_of_the_file(self):
        """Each of the three operations is an operation of `apply_user_op`."""
        from scdash import refdata
        self.inst.write_log(MINING_CUT)
        folder = self.inst.data / "state.json"
        folder.mkdir(parents=True)
        with lib.TempDir() as tables, mock.patch.object(refdata, "_SHARED", group_ref(tables)):
            svc = self.make(running=True, state_save_seconds=2.0)
            svc.start_reading()
            self.drain(svc)
            self.assertFalse(svc._user_loaded)
            hold(svc)
            self.assertEqual(svc._api_picks_group(Req({"group": "goods", "items": [{"key": "gold"}]}))[0], 200)
            self.assertEqual(svc._api_picks_group_show(Req({"group": "goods", "show": "picks"}))[0], 200)
            self.assertEqual(svc._api_picks_pin(Req({"mission": pg.M1}))[0], 200)
            b = board(svc)["picks"]
            self.assertEqual((b["goods"]["items"], b["pin"]["mission"]), ([{"key": "Gold"}], pg.M1), "in the next message")
            folder.rmdir()
            file_picks = {"goods": {"items": [{"key": "Iron"}], "at": "2026-11-26T23:00:00.000Z", "over": None},
                          "crafts": {"items": [{"key": "armr-example-helmet"}], "at": "2026-11-26T23:00:00.000Z"}}
            service.write_json(folder, {"schema": 1, "user": {"picks": file_picks}, "state": {}})
            svc._next_user_try = 0.0
            svc.tick()
            self.assertTrue(svc._user_loaded)
            p = svc.user_data["picks"]
            self.assertEqual(p["goods"]["items"], [{"key": "Gold"}], "the newer list wins")
            self.assertEqual(p["crafts"], file_picks["crafts"], "the file's other group stays")
            self.assertEqual(p["pin"]["mission"], pg.M1)
            self.assertEqual(self.saved_user()["picks"], p)
            svc.close()

    def test_a_pin_needs_an_active_contract_and_the_service_removes_it_once_dropped(self):
        """The pin in the service: refused for a contract not held; dropped when the log ends it,
        and removed then; never while a large log is half read; 503 while it is."""
        from scdash.events import ContractComplete
        svc = self.started(MINING_CUT)
        self.assertEqual(svc._api_picks_pin(Req({"mission": pg.M2})),
                         (400, {"error": "no such contract held"}), "the words say what went wrong, no id (review T453)")
        hold(svc)
        self.assertEqual(svc._api_picks_pin(Req({"mission": pg.M1}))[0], 200)
        self.assertTrue(svc.board_hints["caught_up"])
        hold(svc, cls=ContractComplete)
        self.assertEqual(svc._api_picks_pin(Req({"mission": pg.M1}))[0], 400, "ended: not held any more")
        svc._busy_since = 1.0                              # catching up on a large log
        svc._board_next_ms = 0
        svc._update_board(svc.clock.now())
        self.assertIn("pin", svc.user_data["picks"], "not while a large log is half read")
        self.assertFalse(svc.board["picks"]["pin"]["dropped"], "nor marked dropped")
        self.assertEqual(svc._api_picks_pin(Req({"mission": None}))[0], 503)
        svc._busy_since = None
        svc._board_next_ms = 0
        svc.tick()                                         # the loop's turn: built, removed, saved
        self.assertNotIn("pin", svc.user_data["picks"], "dropped: removed")
        self.assertIsNone(svc.board["picks"]["pin"], "built again without it")
        self.assertIn("the pinned contract is dropped", svc.paths.log.read_text(encoding="utf-8"))
        svc.close()
        self.assertNotIn("pin", self.saved_user()["picks"])

    def test_with_a_trade_run_current_goods_picks_set_over_and_the_show_route_switches(self):
        """Goods' `over` at the routes (review of FW1: mutants M20, M22): with a run that has a `trade`
        block current, `POST /api/picks/group` for goods stores the plan key as `over`, so the picks
        show; `POST /api/picks/group/show` "plan" shows the plan's goods, "picks" the picks again."""
        from scdash import refdata
        self.inst.data.mkdir(parents=True, exist_ok=True)
        (self.inst.data / "plan.json").write_text(json.dumps(
            {"schema": 1, "runs": [{"id": "r1", "name": "Spirits run", "kind": "trade", "status": "in_progress",
                                    "trade": {"commodity": "Distilled Spirits", "scu": 32}}]}), encoding="utf-8")
        with lib.TempDir() as tables, mock.patch.object(refdata, "_SHARED", group_ref(tables)):
            svc = self.started(MINING_CUT)
            svc._next_plan_check = 0.0
            svc.tick()
            self.assertEqual(service.pickgroups.plan_key(svc.plans.plan), "run:r1")
            self.assertEqual(svc._api_picks_group(Req({"group": "goods", "items": [{"key": "titanium"}]}))[0], 200)
            self.assertEqual(svc.user_data["picks"]["goods"]["over"], "run:r1", "the route stores the plan key")
            g = board(svc)["picks"]["goods"]
            self.assertEqual((g["showing"], [x["key"] for x in g["items"]], g["plan_goods"], g["can_switch"]),
                             ("picks", ["Titanium"], ["Distilled Spirits"], True))
            self.assertEqual(svc._api_picks_group_show(Req({"group": "goods", "show": "plan"}))[0], 200)
            self.assertIsNone(svc.user_data["picks"]["goods"]["over"])
            self.assertEqual(board(svc)["picks"]["goods"]["showing"], "plan")
            self.assertEqual(svc._api_picks_group_show(Req({"group": "goods", "show": "picks"}))[0], 200)
            self.assertEqual(svc.user_data["picks"]["goods"]["over"], "run:r1")
            self.assertEqual(board(svc)["picks"]["goods"]["showing"], "picks")
            svc.close()
        self.assertEqual(self.saved_user()["picks"]["goods"]["over"], "run:r1")

    def test_a_service_started_with_no_game_builds_its_first_board_caught_up(self):
        """`caught_up` at the first build: with no game, start_reading reads the last log whole and
        then builds, so that build is caught up. A stored pin the log does not hold is dropped and
        removed by it, before any turn, and the next turn does not build again for the hint (T344
        finish: the first read was marked done only after that build)."""
        self.inst.write_log(RUN_A)
        self.inst.data.mkdir(parents=True, exist_ok=True)
        pin = {"mission": pg.M1, "at": "2026-11-30T16:00:00.000Z", "at_event": "2026-11-30T16:00:00.000Z"}
        service.write_json(self.inst.data / "state.json",
                           {"schema": 1, "user": {"picks": {"ores": [], "pin": pin}}, "state": {}})
        svc = self.make(running=False, process_check_seconds=10.0)
        svc.start_reading()
        self.assertTrue(svc.board_hints["caught_up"])
        self.assertNotIn("pin", svc.user_data["picks"], "dropped and removed by the first build")
        self.assertIsNone(svc.board["picks"]["pin"])
        builds = svc.board_builds
        svc.tick()
        self.assertEqual(svc.board_builds, builds, "the hint did not change: no second build for it")

    def test_view_picks_hand_the_user_block_to_board_pick(self):
        """Ruling U12: `/api/view`'s one call to board.pick passes the user block."""
        svc = self.started(MINING_CUT)
        hold(svc)
        self.assertEqual(svc._api_picks_pin(Req({"mission": pg.M1}))[0], 200)
        user = svc.user_data
        with mock.patch.object(service.boardlib, "pick", wraps=service.boardlib.pick) as spy:
            self.assertEqual(svc._api_view(Req({"view": "reference"}))[0], 200)
        self.assertIs(spy.call_args.kwargs["user"], user, "the block the next build gets, with its pin")


if __name__ == "__main__":
    unittest.main()
