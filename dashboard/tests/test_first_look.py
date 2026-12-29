"""T1210: what a person sees right after the install, with no plan and no session of the game yet.

- A plan is its owner's own file: with none there and none read before, the page gets no notice (the
  service's log and `status` keep it: test_wiring.Status, test_plan, test_replay). A plan that is gone, and
  every notice about one that is there, reach the page as before.
- The idle model says what to do (`do`) only while nothing of any session is known and the game is not
  running; a model with an earlier session has no such key, so its page stays as it was.
- The page draws that line under "Nothing running", in both layouts, and the last session in its place once
  there is one. One service on an empty Game.log; skips without Edge.
"""
import json
import os
import sys
import time
import unittest

import browser_gate
import scdash_testlib as lib
import test_page_browser as T
import test_service_helpers as H
import test_views_fleet as VF
import test_views_last as VL
from scdash import board, service, views
from scdash.plan import NO_PLAN, PlanStore
from scdash.state import State

START = "Start Star Citizen. This page fills in as you play."


class NoPlan(unittest.TestCase):
    def built(self, store, user=None):
        return board.build(State(VL.VR.NAMES, VL.VR.REF), store, user, VL.NOW, game_running=False, tz=VL.TZ)["plan"]

    def test_a_plan_nobody_made_is_no_notice_on_the_page(self):
        with lib.TempDir() as d:
            store = PlanStore(d / "plan.json")
            store.refresh()
            p = self.built(store)
            self.assertEqual((p["loaded"], p["notice"], p["notice_key"], p["notice_shown"], p["notice_dropped"]),
                             (False, None, None, False, False))
            self.assertEqual(store.notice, "there is no plan.json yet")        # what `status` and the log say
            self.assertIsNone(service.fallback_board(store, RuntimeError("x"))["plan"]["notice"])

    def test_the_note_somebody_dismissed_is_forgotten(self):
        """The key of the notice every page had until T1210, still in a user block."""
        key = board.notice_key(NO_PLAN)
        with lib.TempDir() as d:
            store = PlanStore(d / "plan.json")
            store.refresh()
            p = self.built(store, {"dismissed": {"keys": [key]}})
            self.assertEqual((p["notice"], p["notice_shown"], p["notice_dropped"]), (None, False, True))
            self.assertNotIn(key, board.held_keys(State(VL.VR.NAMES, VL.VR.REF), store, VL.NOW, False, VL.TZ))

    def test_every_other_notice_reaches_it(self):
        with lib.TempDir() as d:
            path = d / "plan.json"
            for content, says in ((b"{", "plan.json is not valid JSON"), (b"[]", "plan.json is not a JSON object"),
                                  (b'{"notes": ["hello"]}', None), (None, "plan.json is gone; showing the last good copy")):
                if content is None:
                    os.remove(path)
                else:
                    lib.write(path, content)
                    store = PlanStore(path)
                store.refresh()
                for p in (self.built(store), service.fallback_board(store, RuntimeError("x"))["plan"]):
                    if says is None:
                        self.assertIsNone(p["notice"])
                    else:
                        self.assertTrue(p["notice"].startswith(says), p["notice"])
                self.assertEqual(self.built(store)["notice_shown"], says is not None)


class WhatToDo(unittest.TestCase):
    def test_with_no_session_yet_the_model_says_what_to_do(self):
        m = VL.build(None)["model"]
        self.assertEqual((m["view"], m["last"], m["facts"], m["lists"], m["do"]), ("idle", None, [], [], START))

    def test_with_an_earlier_session_the_model_is_as_it_was(self):
        ships = [{"class": "DRAK_Golem", "event": "seat_left", "t": "2026-12-08T03:00:00.000Z", "place": None}]
        fleet = views.idle_view(VF.ctx(State(VL.VR.NAMES, VL.VR.REF), ships))
        self.assertTrue(fleet["fleet"], "the sample's own check: a ship the ledger knows")
        for name, m in (("a session in the log", board.build(self.played(), None, None, VL.NOW, game_running=False)["model"]),
                        ("only the last known values", VL.build(VL.hint())["model"]), ("only a ship seen before", fleet)):
            with self.subTest(name):
                self.assertEqual(m["view"], "idle")
                self.assertEqual(set(m), {"view", "title", "last", "last_known", "fleet", "facts", "next", "notes", "lists"})

    def test_with_the_game_running_nobody_is_told_to_start_it(self):
        """Idle picked by hand while the game starts: its log has no line yet."""
        for live in (True, False):
            self.assertEqual("do" in views.idle_view(VF.ctx(State(VL.VR.NAMES, VL.VR.REF), live=live)), not live)

    @staticmethod
    def played():
        from scdash.pipeline import LogReader
        with lib.TempDir() as d:
            lib.write(d / "Game.log", lib.sample_bytes("run_a.log"))
            reader = LogReader(d / "Game.log", names=VL.VR.NAMES)
            while reader.poll() == "read":
                pass
            return reader.state


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class FirstLookInTheBrowser(unittest.TestCase):
    LINE = "Array.from(document.querySelectorAll('#view-host .idle__hello p')).map((n) => n.textContent)"

    @classmethod
    def setUpClass(cls):
        cls.inst = H.Instance()
        cls.addClassCleanup(cls.inst.cleanup)
        cls.inst.data.mkdir(parents=True)
        cls.inst.write_log(b"")
        (cls.inst.data / "config.json").write_text(json.dumps(
            {"joysticks": {"expected": []}, "process_check_seconds": 2.0}), encoding="utf-8")      # the first as Setup writes it
        cls.game = H.FakeGame(cls.inst.dir)
        cls.addClassCleanup(cls.game.stop)
        cls.inst.spawn(process=cls.game.name)
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page("http://127.0.0.1:%d/" % cls.inst.port)
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
            raise AssertionError("the page drew nothing")

    def test_the_first_look_and_the_page_after_a_session(self):
        p = self.page
        for w, h in ((1080, 1920), (1920, 1080)):
            with self.subTest(w=w, h=h):
                p.size(w, h)
                time.sleep(0.6)
                self.assertEqual(p.js(self.LINE), [START])
                self.assertTrue(p.js("(() => { const n = document.querySelector('#view-host .idle__hello p'), r = n.getBoundingClientRect(), "
                                     "u = document.querySelector('.idle__state').getBoundingClientRect(); return r.height > 0 && r.top >= u.bottom "
                                     "&& n.scrollWidth <= n.clientWidth && r.bottom < innerHeight; })()"), "the line is whole, under the title")
                self.assertTrue(p.js("document.getElementById('plan-note').hidden"))
                self.assertNotIn("plan", p.js("document.body.innerText").lower())
                self.assertEqual(p.js(T.SMALL_TYPE), [])
        self.game.start()                              # the log is followed while the game runs
        self.inst.write_log(lib.sample_bytes("run_a.log"))
        self.assertTrue(H.wait_until(lambda: H.state(self.inst.port)["state"]["session"]["start"], 20), "the session was not read")
        self.game.stop()
        self.assertTrue(p.wait("(() => { const l = %s; return l.length === 1 && l[0].startsWith('Last session '); })()" % self.LINE, 20),
                        p.js(self.LINE))


if __name__ == "__main__":
    unittest.main()
