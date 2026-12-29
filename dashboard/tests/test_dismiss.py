"""Plan DX, stage DX-S part A (dismissing a box, the service side): the keys of the alerts and of the
plan's note (`scdash/dismiss.py`), the filter before the cut to six, the plan block's three keys,
the user block's `dismissed`, `POST /api/dismiss`, forgetting a note's key, and the recording's
page line. Each test names the requirement of PLAN.md §6 it holds (DX-R1 to DX-R19).

Every log, plan and state here is invented or a sanitized sample; every Service runs on its own
temporary folder. Run alone with
`python -m unittest discover -s dashboard/tests -p "test_dismiss.py"`."""
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_joysticks as J                 # its helpers only: its classes are not this module's names
import test_recordread as RR
import test_review3 as R3
import test_service_helpers as h
import test_wiring as tw
from scdash import alerts, board, config, dismiss, pipeline, recordcheck, recordread, service, timeline
from scdash.plan import PlanStore, clean_user
from scdash.words import parse_time
from test_service import Clock, answers, run_in_thread

NAMES = timeline.load_names()
PST = timezone(timedelta(hours=-8), "PST")
ZERO = "00000000-0000-0000-0000-000000000000"
CUT = tw.MINING_CUT                        # in the Golem's pilot seat, in game, the last line at 23:18:41 UTC
NOW = parse_time("2026-11-26T23:21:00Z")   # the service's clock in the service tests


def notice_line(stamp, text):
    return ('<%s> [Notice] <SHUDEvent_OnNotification> Added notification "%s: " [1] to queue. New queue size: 1, '
            'MissionId: [%s], ObjectiveId: [] [Team_CoreGameplayFeatures][Missions][Comms]\n' % (stamp, text, ZERO))


DOWN = notice_line("2026-11-26T23:20:00.000Z", "Monitored Space Down")
ARMISTICE = notice_line("2026-11-26T23:20:30.000Z", "Entering Armistice Zone - Combat Prohibited")


def read(data):
    mem = lib.MemoryLog(data)
    r = pipeline.LogReader("Game.log", NAMES, opener=mem.opener, keep_events=True)
    while r.poll() == "read":
        pass
    r.finish()
    return r.state


def note(st, t, kind, text):
    """A notable entry as State._note writes it."""
    st.notable.append({"t": t, "kind": kind, "text": text})


def store(notice, judged=True, plan=None):
    """A PlanStore holding `notice`, its last look judged (a missing file) or not (never looked)."""
    ps = PlanStore("unused-plan.json")
    ps.plan, ps.notice = plan, notice
    ps._sig = None if judged else False
    return ps


def user_with(*keys):
    return {"dismissed": {"keys": list(keys)}}


def bad_plan(third=False):
    """plan.example.json with two numbers out of range (three with `third`): a valid file whose notice
    is the shape notice."""
    d = json.loads(tw.PLAN_EXAMPLE.read_text(encoding="utf-8"))
    m = d["objectives"][0]["materials"][0]
    m["need_scu"], m["held_scu"] = -1, -2
    if third:
        m["min_quality"] = -3
    return d


def good_plan():
    return json.loads(tw.PLAN_EXAMPLE.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------- the keys (pure)

class Keys(unittest.TestCase):
    def test_the_key_function(self):
        k = dismiss.key("a", "x", None, "y")
        self.assertTrue(dismiss.KEY_RE.fullmatch(k) and k.startswith("a") and len(k) == 25)
        self.assertNotEqual(dismiss.key("a", "ab", "c"), dismiss.key("a", "a", "bc"), "parts are separated")
        self.assertEqual(dismiss.key("a", None), dismiss.key("a", ""))
        self.assertNotEqual(dismiss.key("a", "x")[1:], dismiss.key("a", "x", "")[1:])
        self.assertTrue(dismiss.key("n", "plan", "t").startswith("n"))
        with self.assertRaises(ValueError):
            dismiss.key("b", "x")
        self.assertEqual(dismiss.key("a", "\ud800"), dismiss.key("a", "\ud800"), "a lone surrogate is replaced, never raised")

    def test_dx_r1_every_alert_has_an_a_key_and_the_note_an_n_key(self):
        st = read(CUT + DOWN.encode())
        note(st, NOW - 10, "refinery_done", "Refinery work order complete")
        p = board.build(st, store("plan.json is not valid JSON (line 3)"), None, NOW)
        self.assertGreaterEqual(len(p["alerts"]), 2)
        for a in p["alerts"]:
            self.assertTrue(dismiss.KEY_RE.fullmatch(a["key"]) and a["key"].startswith("a"), a)
            self.assertEqual(list(a)[:2], ["id", "key"], "after the id")
        self.assertTrue(dismiss.KEY_RE.fullmatch(p["plan"]["notice_key"]) and p["plan"]["notice_key"].startswith("n"))
        self.assertIsNone(board.build(st, store(None), None, NOW)["plan"]["notice_key"], "no notice: null")
        self.assertIsNone(board.build(st, None, None, NOW)["plan"]["notice_key"], "no plan store: null")

    def test_dx_r2_a_dead_alert_keeps_its_key_across_local_midnight(self):
        st = read(CUT)
        t = datetime(2026, 11, 27, 23, 58, tzinfo=PST).timestamp()
        st.health = {"status": "dead", "t": t, "injuries": []}
        before = [a for a in alerts.build_alerts(st, t + 60, True, PST)[0] if a["kind"] == "Dead"]       # 11:59 PM
        after = [a for a in alerts.build_alerts(st, t + 180, True, PST)[0] if a["kind"] == "Dead"]       # 12:01 AM
        self.assertEqual((len(before), len(after)), (1, 1))
        self.assertNotEqual(before[0]["text"], after[0]["text"], "the text is worded with the clock")
        self.assertEqual(before[0]["key"], after[0]["key"])

    def test_dx_r2_monitored_space_keeps_its_key_across_another_zone_event(self):
        one = read(CUT + DOWN.encode())
        two = read(CUT + (DOWN + ARMISTICE).encode())
        self.assertNotEqual(one.zone["t"], two.zone["t"], "the armistice notice rewrote the zone's time")
        a = [x for x in alerts.build_alerts(one, NOW, True)[0] if x["title"] == "Monitored space down"]
        b = [x for x in alerts.build_alerts(two, NOW, True)[0] if x["title"] == "Monitored space down"]
        self.assertEqual((len(a), len(b)), (1, 1))
        self.assertEqual(a[0]["key"], b[0]["key"])
        self.assertEqual(a[0]["id"], "comms:%s" % parse_time("2026-11-26T23:20:00Z"), "the notice's own time")
        self.assertEqual(b[0]["t_ms"], int(two.zone["t"] * 1000), "the alert's own t stays the zone's")

    def test_monitored_space_falls_back_to_the_zones_time(self):
        st = read(CUT + DOWN.encode())
        st.notable[:] = [x for x in st.notable if x["kind"] != "monitored_down"]
        a = [x for x in alerts.build_alerts(st, NOW, True)[0] if x["title"] == "Monitored space down"]
        self.assertEqual(a[0]["id"], "comms:%s" % st.zone["t"])

    def test_dx_r3_the_key_differs_with_the_id_the_level_the_kind_or_the_title(self):
        st = read(CUT)
        note(st, NOW - 30, "refinery_done", "Refinery work order complete")
        note(st, NOW - 20, "refinery_done", "Refinery work order complete")
        out = [a for a in alerts.build_alerts(st, NOW, True)[0] if a["kind"] == "Done"]
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["title"], out[1]["title"])
        self.assertNotEqual(out[0]["key"], out[1]["key"], "two orders done at different times")
        base = ("id:1", "warn", "Law", "Title")
        k = dismiss.key("a", *base)
        for i, other in enumerate(("id:2", "bad", "Server", "Title!")):
            changed = list(base)
            changed[i] = other
            self.assertNotEqual(dismiss.key("a", *changed), k, other)
        self.assertEqual(alerts._alert(*base)["key"], k, "_alert makes it from the raw values")
        self.assertEqual(alerts._alert(*base, text="one", do="x")["key"], alerts._alert(*base, text="two")["key"],
                         "never the text or the do")

    def test_dx_r4_the_preflight_key_differs_with_the_missing_set(self):
        three = [{"label": "Stick", "name": J.STICK[0], "guid_prefix": None},
                 {"label": "Throttle", "name": J.THROTTLE[0], "guid_prefix": None},
                 {"label": "Pedals", "name": J.PEDALS[0], "guid_prefix": None}]
        no_12 = J.read_log(self, J.log_with([J.PEDALS]), joysticks=three)          # missing first, second
        no_13 = J.read_log(self, J.log_with([J.THROTTLE]), joysticks=three)        # missing first, third
        a = [x for x in alerts.build_alerts(no_12, no_12.session["last_t"] + 1, True)[0] if x["kind"] == "Preflight failed"]
        b = [x for x in alerts.build_alerts(no_13, no_13.session["last_t"] + 1, True)[0] if x["kind"] == "Preflight failed"]
        self.assertEqual((len(a), len(b)), (1, 1))
        self.assertEqual((a[0]["id"], a[0]["title"]), (b[0]["id"], b[0]["title"]))
        self.assertEqual(a[0]["title"], "2 devices not detected")
        self.assertNotEqual(a[0]["key"], b[0]["key"])
        pf = no_12.preflight
        self.assertEqual(a[0]["key"], dismiss.key("a", a[0]["id"], "bad", "Preflight failed", a[0]["title"],
                                                  *pf["missing"], *alerts._missing_of(pf, no_12)))

    def test_dx_r5_the_same_log_read_twice_gives_the_same_keys(self):
        data = CUT + (DOWN + ARMISTICE).encode()
        one, two = read(data), read(data)
        k1 = [a["key"] for a in board.build(one, store("x"), None, NOW)["alerts"]]
        k2 = [a["key"] for a in board.build(two, store("x"), None, NOW)["alerts"]]
        self.assertTrue(k1)
        self.assertEqual(k1, k2)


# ---------------------------------------------------------------------------- the board (pure)

class Board(unittest.TestCase):
    def seven(self):
        st = read(CUT)
        note(st, NOW - 5, "attacked", "Attacked by another player")                 # bad: the most severe
        for i in range(6):
            note(st, NOW - 100 + i, "refinery_done", "Refinery work order complete")  # ok
        return st

    def test_dx_r6_a_dismissed_alert_frees_its_place_before_the_cut(self):
        st = self.seven()
        full, _ = alerts._all_alerts(st, NOW, True)
        self.assertEqual(len(full), 7)
        p = board.build(st, None, None, NOW)
        self.assertEqual([a["key"] for a in p["alerts"]], [a["key"] for a in full[:6]])
        gone, seventh = full[0], full[6]
        self.assertEqual(gone["kind"], "Attacked")
        p = board.build(st, None, user_with(gone["key"]), NOW)
        keys = [a["key"] for a in p["alerts"]]
        self.assertEqual(len(keys), 6)
        self.assertIn(seventh["key"], keys)
        self.assertNotIn(gone["key"], keys)
        self.assertEqual(p["alerts_dismissed"], [{"kind": "Attacked", "level": "bad"}], "kind and level only (R19)")
        self.assertEqual(board.build(st, None, None, NOW)["alerts_dismissed"], [])

    def test_the_next_change_is_worked_out_from_every_alert(self):
        st = self.seven()
        every = [a["key"] for a in alerts._all_alerts(st, NOW, True)[0]]
        self.assertEqual(alerts.build_alerts(st, NOW, True, dismissed=every)[1], alerts.build_alerts(st, NOW, True)[1])
        self.assertEqual(alerts.build_alerts(st, NOW, True, dismissed=every)[0], [])
        self.assertEqual(sorted(alerts.alert_keys(st, NOW, True)), sorted(every), "before the cut, dismissed or not")
        self.assertEqual(len(alerts.dismissed_now(st, NOW, True, dismissed=every)), alerts.MAX_ALERTS)

    def test_dx_r7_a_dismissed_alert_hides_no_other(self):
        st = read(CUT)
        note(st, NOW - 30, "refinery_done", "Refinery work order complete")
        first = alerts.build_alerts(st, NOW, True)[0][0]
        note(st, NOW - 10, "refinery_done", "Refinery work order complete")
        p = board.build(st, None, user_with(first["key"]), NOW)
        self.assertEqual([a["kind"] for a in p["alerts"]], ["Done"])
        self.assertNotEqual(p["alerts"][0]["key"], first["key"])
        self.assertEqual(p["alerts"][0]["id"], "refinery_done:%d" % ((NOW - 10) * 1000))

    def test_h1_only_the_whole_key_hides(self):
        st = read(CUT)
        note(st, NOW - 30, "refinery_done", "Refinery work order complete")
        k = alerts.build_alerts(st, NOW, True)[0][0]["key"]
        for near in (k[:-1], k + "0", k.upper(), "a" + "0" * 24, "n" + k[1:]):
            self.assertEqual(len(board.build(st, None, user_with(near), NOW)["alerts"]), 1, near)

    def test_dx_r8_a_dismissed_note_is_still_the_fact(self):
        st = read(CUT)
        text = "plan.json: left out because they do not fit the shape: 2 numbers (out of range or not a number)"
        k = board.notice_key(text)
        p = board.build(st, store(text), user_with(k), NOW)["plan"]
        self.assertEqual((p["notice"], p["notice_key"], p["notice_shown"], p["notice_dropped"]), (text, k, False, False))
        p = board.build(st, store(text), None, NOW)["plan"]
        self.assertEqual((p["notice_shown"], p["notice_dropped"]), (True, False))
        p = board.build(st, store("plan.json is not valid JSON (line 3)"), user_with(k), NOW)["plan"]
        self.assertEqual((p["notice_shown"], p["notice_dropped"]), (True, True), "another notice")
        p = board.build(st, store(None), user_with(k), NOW)["plan"]
        self.assertEqual((p["notice"], p["notice_key"], p["notice_shown"], p["notice_dropped"]), (None, None, False, True))
        alert_only = dismiss.key("a", "x")
        self.assertFalse(board.build(st, store(None), user_with(alert_only), NOW)["plan"]["notice_dropped"],
                         "an alert key is never a dropped note")

    def test_dx_r11_no_note_key_is_dropped_while_the_last_look_did_not_judge_the_file(self):
        st = read(CUT)
        k = board.notice_key("plan.json: left out because they do not fit the shape: 1 number")
        p = board.build(st, store("plan.json cannot be read now (PermissionError)", judged=False), user_with(k), NOW)
        self.assertFalse(p["plan"]["notice_dropped"])
        p = board.build(st, store(None, judged=False), user_with(k), NOW)
        self.assertFalse(p["plan"]["notice_dropped"], "before the first look")
        self.assertFalse(PlanStore("never-looked.json").judged)
        self.assertTrue(board.build(st, {"schema": 1}, user_with(k), NOW)["plan"]["notice_dropped"],
                        "a plan given as a dict counts as judged")

    def test_judged_follows_the_stores_last_look(self):
        with lib.TempDir() as d:
            ps = PlanStore(Path(d) / "plan.json")
            self.assertFalse(ps.judged, "not looked yet")
            ps.refresh()
            self.assertTrue(ps.judged, "a missing file is judged")
            (Path(d) / "plan.json").mkdir()                      # open() fails: cannot be read now
            ps.refresh()
            self.assertIn("cannot be read now", ps.notice)
            self.assertFalse(ps.judged)

    def test_dx_r16_the_key_is_made_before_the_scrub(self):
        g = R3.Lines()
        st = g.read().state
        self.assertEqual(st.me["handle"], "Pilot_Example")
        t = st.session["last_t"] + 1
        raw = "Attacked by Pilot_Example near Pilot_Example's ship"
        note(st, t, "attacked", raw)
        p = board.build(st, None, None, t + 1)
        a = next(x for x in p["alerts"] if x["kind"] == "Attacked")
        self.assertNotIn("Pilot_Example", a["title"], "the title was scrubbed")
        self.assertEqual(a["key"], dismiss.key("a", a["id"], "bad", "Attacked", raw), "the key of the raw values")
        p = board.build(st, None, user_with(a["key"]), t + 1)
        self.assertNotIn(a["key"], [x["key"] for x in p["alerts"]], "dismissed by the sent key")

    def test_dx_r17_build_is_still_pure(self):
        st = read(CUT + DOWN.encode())
        note(st, NOW - 10, "refinery_done", "Refinery work order complete")
        u = user_with(alerts.build_alerts(st, NOW, True)[0][0]["key"])
        ps = store("plan.json is not valid JSON (line 3)")
        self.assertEqual(board.build(st, ps, u, NOW), board.build(st, ps, u, NOW))

    def test_held_keys(self):
        st = read(CUT + DOWN.encode())
        text = "plan.json is not valid JSON (line 3)"
        want = set(alerts.alert_keys(st, NOW, True)) | {board.notice_key(text)}
        self.assertEqual(board.held_keys(st, store(text), NOW, True), want)
        with mock.patch.object(alerts, "alert_keys", side_effect=RuntimeError("x")):
            self.assertEqual(board.held_keys(st, store(text), NOW, True), {board.notice_key(text)})

    def test_the_failed_build_payloads_keep_their_shape(self):
        st = read(CUT)
        with mock.patch.object(board, "_build", side_effect=RuntimeError("x")):
            p = board.build(st, store("x"), None, NOW)
        self.assertNotIn("notice_key", p["plan"])
        self.assertNotIn("alerts_dismissed", p)
        f = service.fallback_board(store("x"), RuntimeError())
        self.assertNotIn("notice_key", f["plan"])
        self.assertNotIn("alerts_dismissed", f)

    def test_an_alert_build_that_raises_gives_no_dismissed_list(self):
        st = read(CUT)
        with mock.patch.object(alerts, "_all_alerts", side_effect=RuntimeError("x")):
            p = board.build(st, None, user_with(dismiss.key("a", "x")), NOW)
        self.assertEqual((p["alerts"], p["alerts_dismissed"]), ([], []))
        self.assertIn("alerts: RuntimeError", p["problems"])


# ---------------------------------------------------------------------------- the user block (pure)

class UserBlock(unittest.TestCase):
    def keys(self, n, start=0, kind="a"):
        return [dismiss.key(kind, str(i)) for i in range(start, start + n)]

    def test_dx_r14_the_file_read_looks_at_a_bounded_tail(self):
        many = self.keys(100_000)
        block, left = service.dismissed_from_file({"keys": many})
        self.assertEqual(block["keys"], many[-dismiss.MAX_KEYS:], "the newest 200 of the last 800")
        self.assertTrue(any("over 200" in x for x in left), left)
        early = self.keys(1, 10**6)                                  # well formed, before the tail
        tail = ["junk", 5, None] * 260 + self.keys(20)              # 800 entries: 780 junk, 20 keys
        self.assertEqual(len(tail), dismiss.KEY_TAIL)
        block, left = service.dismissed_from_file({"keys": early + tail})
        self.assertEqual(block["keys"], self.keys(20), "the key before the tail is not kept")
        self.assertIn("780 dismissed key(s) that were not keys, or doubled", left)
        self.assertIn("1 dismissed key(s) over 200", left)
        k = self.keys(2)
        block, left = service.dismissed_from_file({"keys": [k[0], k[1], k[0]], "x": 1})
        self.assertEqual(block["keys"], [k[1], k[0]], "a doubled key once, at its newest place")
        self.assertEqual(left, ["1 dismissed key(s) that were not keys, or doubled", "1 dismissed key(s) it does not know"])
        self.assertEqual(service.dismissed_from_file([1]), (None, ["a dismissed that is not an object"]))
        self.assertEqual(service.dismissed_from_file({"keys": "x"}), ({"keys": []}, ["a dismissed.keys that is not a list"]))

    def test_dx_r14_in_the_user_block_with_the_other_keys_untouched(self):
        raw = {"timers": [tw.TIMER], "view": None, "picks": {"ores": []}, "tracker": {"dismissed": []},
               "dismissed": {"keys": ["junk"] + self.keys(3)}}
        out, left = service.user_block_from_file(raw)
        self.assertEqual(out["dismissed"], {"keys": self.keys(3)})
        self.assertIn("1 dismissed key(s) that were not keys, or doubled", left)
        without, _ = service.user_block_from_file({k: v for k, v in raw.items() if k != "dismissed"})
        self.assertEqual({k: v for k, v in out.items() if k != "dismissed"}, without, "the other keys untouched")
        out, left = service.user_block_from_file(dict(raw, dismissed="no"))
        self.assertNotIn("dismissed", out)
        self.assertIn("a dismissed that is not an object", left)
        self.assertEqual(clean_user(dict(raw, dismissed="no"))["dismissed"], [])
        self.assertEqual(clean_user(raw)["dismissed"], self.keys(3))

    def test_dx_r15_the_201st_dismissal_drops_the_oldest(self):
        u = {}
        ks = self.keys(201)
        for k in ks:
            u = service.apply_user_op(u, ("dismiss", k))
        self.assertEqual(u["dismissed"]["keys"], ks[1:])
        u = service.apply_user_op(u, ("dismiss", ks[5]))
        self.assertEqual(u["dismissed"]["keys"][-1], ks[5], "dismissed again: moved to the end, once")
        self.assertEqual(len(u["dismissed"]["keys"]), 200)

    def test_dismiss_notes_keeps_every_alert_key(self):
        a, n = self.keys(3), self.keys(3, 10, "n")
        u = {"dismissed": {"keys": [a[0], n[0], a[1], n[1], a[2], n[2]]}, "timers": []}
        self.assertEqual(service.apply_user_op(u, ("dismiss_notes", n[1]))["dismissed"]["keys"], [a[0], a[1], n[1], a[2]])
        self.assertEqual(service.apply_user_op(u, ("dismiss_notes", None))["dismissed"]["keys"], a)
        self.assertEqual(service.apply_user_op(u, ("dismiss_notes", None))["timers"], [], "the block's other keys")


# ---------------------------------------------------------------------------- in the service

class InService(tw.WiringCase):
    def go(self, plan=None, extra=DOWN, running=True):
        if plan is not None:
            self.write_plan(plan)
        return self.started(CUT + extra.encode(), running=running, clock=Clock(NOW))

    def write_plan(self, obj, mtime=None):
        f = self.inst.data / "plan.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(obj), encoding="utf-8")
        self._mt = getattr(self, "_mt", 1_700_000_000) + 10          # a new signature each write
        os.utime(f, (self._mt, self._mt))

    def look(self, svc):
        svc._next_plan_check = 0.0
        svc.tick()

    def comms(self, svc):
        return next(a for a in tw.board(svc)["alerts"] if a["title"] == "Monitored space down")

    def dismiss(self, svc, key):
        return svc._api_dismiss(tw.Req({"key": key}))

    def stored(self, svc):
        return list((svc.user_data.get("dismissed") or {}).get("keys") or [])

    def test_dx_r9_a_changed_notice_forgets_the_note_key_and_keeps_the_alert_keys(self):
        svc = self.go(bad_plan())
        a = self.comms(svc)["key"]
        n = tw.board(svc)["plan"]["notice_key"]
        self.assertEqual(self.dismiss(svc, a)[1]["hidden"], True)
        self.assertEqual(self.dismiss(svc, n)[1]["hidden"], True)
        self.assertEqual(self.stored(svc), [a, n])
        self.assertFalse(tw.board(svc)["plan"]["notice_shown"])
        self.write_plan(bad_plan(third=True))                            # another fault
        self.look(svc)
        self.assertIn("3 numbers", tw.board(svc)["plan"]["notice"])
        self.assertNotEqual(tw.board(svc)["plan"]["notice_key"], n)
        self.assertEqual(self.stored(svc), [a])
        self.assertTrue(tw.board(svc)["plan"]["notice_shown"])
        self.assertFalse(tw.board(svc)["plan"]["notice_dropped"])
        self.assertIn("a dismissed note is forgotten", svc.paths.log.read_text(encoding="utf-8"))
        self.assertTrue(h.wait_until(lambda: (self.saved_user() or {}).get("dismissed") == {"keys": [a]}, 5))
        svc.close()
        self.assertEqual(self.saved_user()["dismissed"], {"keys": [a]})

    def test_dx_r10_a_notice_that_went_and_came_back_is_shown_again(self):
        svc = self.go(good_plan())
        self.write_plan(bad_plan())
        self.look(svc)
        first = tw.board(svc)["plan"]
        self.assertTrue(first["loaded"])
        self.dismiss(svc, first["notice_key"])
        self.assertFalse(tw.board(svc)["plan"]["notice_shown"])
        self.write_plan(good_plan())
        self.look(svc)
        self.assertIsNone(tw.board(svc)["plan"]["notice"])
        self.write_plan(bad_plan())
        self.look(svc)
        third = tw.board(svc)["plan"]
        self.assertEqual(first["notice"], third["notice"], "the same words: the test would pass with nothing built otherwise")
        self.assertTrue(third["notice_shown"])
        self.assertNotIn(first["notice_key"], self.stored(svc))

    def test_dx_r11_both_stay_hidden_across_a_restart(self):
        svc = self.go(bad_plan())
        a, n = self.comms(svc)["key"], tw.board(svc)["plan"]["notice_key"]
        self.dismiss(svc, a)
        self.dismiss(svc, n)
        svc.close()
        again = self.make(running=True, clock=Clock(NOW))
        again.start_reading()
        self.drain(again)
        b = tw.board(again)
        self.assertNotIn(a, [x["key"] for x in b["alerts"]])
        self.assertEqual((b["plan"]["notice_key"], b["plan"]["notice_shown"]), (n, False))
        self.assertEqual(self.stored(again), [a, n])

    def test_dx_r11_a_plan_file_held_unreadable_forgets_nothing(self):
        svc = self.go(bad_plan())
        n = tw.board(svc)["plan"]["notice_key"]
        self.dismiss(svc, n)
        f = self.inst.data / "plan.json"
        f.unlink()
        f.mkdir()                                                  # open() fails: "cannot be read now"
        self.look(svc)
        p = tw.board(svc)["plan"]
        self.assertIn("cannot be read now", p["notice"])
        self.assertTrue(p["notice_shown"], "other words: a new box, shown")
        self.assertFalse(p["notice_dropped"])
        self.assertEqual(self.stored(svc), [n], "the store's last look did not judge the file")
        f.rmdir()
        self.write_plan(bad_plan())
        self.look(svc)
        p = tw.board(svc)["plan"]
        self.assertEqual((p["notice_key"], p["notice_shown"]), (n, False), "the old notice back: still hidden")

    def test_alert_keys_are_not_pruned_when_their_alert_is_absent(self):
        svc = self.go()
        a = self.comms(svc)["key"]
        self.dismiss(svc, a)
        with svc._lock:
            svc.game_running = False                           # no alert that holds "now" is built
            svc._board_next_ms = 0
            svc._update_board(NOW + 1)
        self.assertEqual(svc.board["alerts"], [])
        self.assertEqual(self.stored(svc), [a])

    def test_dx_r12_the_routes_answers_case_by_case(self):
        svc = self.go()
        self.assertTrue(h.wait_until(lambda: tw.state_bytes(svc) is not None, 10), "the first save")
        svc.tick()
        snap = lambda: (json.dumps(svc.user_data, sort_keys=True), svc._user_version, tw.state_bytes(svc))
        before = snap()
        for body, words in (([1], "the body must be a JSON object"), ({}, "missing field 'key'"),
                            ({"key": dismiss.key("a", "x"), "x": 1}, "unexpected field 'x'")):
            self.assertEqual(svc._api_dismiss(tw.Req(body)), (400, {"error": words}), body)
        fixed = (400, {"error": "key must be a box's key as the page was sent it"})
        k = self.comms(svc)["key"]
        for bad in (None, 5, True, [k], {"k": k}, "", k.upper(), k[:-1], k + "0", " " + k, k + "\n", "b" + k[1:],
                    "x" * 10000, "a" + "g" * 24):
            self.assertEqual(self.dismiss(svc, bad), fixed, repr(bad)[:40])
        self.assertEqual(snap(), before, "a refusal stores nothing")
        gone = dismiss.key("a", "an alert that went")
        status, answer = self.dismiss(svc, gone)
        self.assertEqual((status, answer["ok"], answer["hidden"]), (200, True, False))
        self.assertIn("view", answer)
        self.assertEqual(snap(), before, "hidden false: no operation, no version step, no save")
        svc._busy_since = time.monotonic()
        self.assertEqual(self.dismiss(svc, k), (503, {"error": "still reading the log: try again in a moment"}))
        svc._busy_since = None
        self.assertEqual(snap(), before)
        status, answer = self.dismiss(svc, k)
        self.assertEqual((status, answer["hidden"], sorted(answer)), (200, True, ["hidden", "ok", "view"]))
        self.assertNotIn(k, json.dumps(answer), "the key is never echoed")
        self.assertEqual(self.stored(svc), [k])
        version = svc._user_version
        self.assertEqual(self.dismiss(svc, k)[1]["hidden"], True, "dismissed already: still a box")
        self.assertEqual((self.stored(svc), svc._user_version), ([k], version + 1))
        self.assertNotIn(k, [a["key"] for a in tw.board(svc)["alerts"]], "the next message has it")
        svc._closing = True
        self.assertEqual(self.dismiss(svc, k), (503, {"error": "shutting down"}))
        svc._closing = False

    def test_dx_r12_before_the_first_read_and_with_the_lock_held(self):
        self.inst.write_log(CUT)
        svc = self.make(running=True, clock=Clock(NOW))
        self.assertEqual(self.dismiss(svc, dismiss.key("a", "x")),
                         (503, {"error": "still reading the log: try again in a moment"}))
        svc.start_reading()
        self.drain(svc)
        held, release = threading.Event(), threading.Event()

        def hold():
            with svc._lock:
                held.set()
                release.wait(10)
        t = threading.Thread(target=hold)
        t.start()
        try:
            held.wait(5)
            with mock.patch.object(config, "CHANGE_LOCK_SECONDS", 0.05):
                self.assertEqual(self.dismiss(svc, dismiss.key("a", "x"))[0], 503)
        finally:
            release.set()
            t.join(10)
        self.assertNotIn("dismissed", svc.user_data)

    def test_dx_r13_the_route_is_behind_the_change_guard(self):
        self.inst.write_log(CUT + DOWN.encode())
        svc = self.make(running=True, clock=Clock(NOW))
        t, out = run_in_thread(svc)
        path = "/api/dismiss"
        try:
            run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
            port, token = run["port"], run["token"]
            self.assertTrue(h.wait_until(lambda: answers(port), 5))
            self.assertTrue(h.wait_until(lambda: svc.board and svc.board.get("alerts"), 10))
            k = next(a["key"] for a in svc.board["alerts"] if a["title"] == "Monitored space down")
            before = json.dumps(svc.user_data)
            post = lambda body, tok=token, host=None, origin=None: tw.Endpoints.post(self, port, path, body, tok, host, origin)
            good = {"key": k}
            for tok in ("", "wrong", token + "x"):
                self.assertEqual(post(good, tok)[0], 403, tok)
            self.assertEqual(post(good, host="evil.example:%d" % port)[0], 403)
            self.assertEqual(post(good, origin="http://evil.example")[0], 403)
            self.assertEqual(post(json.dumps({"x": "z" * (65 * 1024)}).encode())[0], 413)
            self.assertEqual(post(b"not json")[0], 400)
            self.assertEqual(h.request(port, "GET", path)[0], 405)
            self.assertEqual(json.dumps(svc.user_data), before, "nothing refused changed anything")
            status, _, raw = post(good)
            self.assertEqual((status, json.loads(raw)["hidden"]), (200, True), raw)
            self.assertTrue(h.wait_until(lambda: (self.saved_user() or {}).get("dismissed") == {"keys": [k]}, 5))
        finally:
            svc.request_stop()
            t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)

    def test_dx_r18_the_status_counts_the_stored_keys(self):
        svc = self.go()
        self.assertEqual(svc.status()["user"]["dismissed_keys"], 0)
        self.dismiss(svc, self.comms(svc)["key"])
        self.assertEqual(svc.status()["user"]["dismissed_keys"], 1)


# ---------------------------------------------------------------------------- the recording (R19)

class Recording(unittest.TestCase):
    def preflight_state(self):
        st = J.read_log(self, J.log_with([J.KEYBOARD]))               # the MOZA pair missing
        self.assertFalse(st.preflight["ok"])
        return st, st.session["last_t"] + 1

    def test_dx_r19_the_page_line_keeps_a_dismissed_alert(self):
        st, now = self.preflight_state()
        shown = board.build(st, None, None, now)
        pre = next(a for a in shown["alerts"] if a["kind"] == "Preflight failed")
        self.assertEqual(service.page_projection(shown)["alerts"], ["Preflight failed:bad"])
        b = board.build(st, None, user_with(pre["key"]), now)
        self.assertEqual(b["alerts"], [])
        self.assertEqual(b["alerts_dismissed"], [{"kind": "Preflight failed", "level": "bad"}])
        self.assertEqual(service.page_projection(b)["alerts"], ["Preflight failed:bad"], "once")
        both = dict(shown, alerts_dismissed=b["alerts_dismissed"])
        self.assertEqual(service.page_projection(both)["alerts"], ["Preflight failed:bad"], "not doubled")
        self.assertEqual(service.page_projection(dict(b, alerts_dismissed=None))["alerts"], [])

    def test_dx_r19_check_c5_on_a_recording_made_after_the_dismissal(self):
        st, now = self.preflight_state()
        pre = next(a for a in board.build(st, None, None, now)["alerts"] if a["kind"] == "Preflight failed")
        b = board.build(st, None, user_with(pre["key"]), now)
        proj = service.page_projection(b)
        rec = RR.Build(base=False)
        rec.add(0, "head", v=1, why="game appeared", rig="on", tel="on", tz="-08:00")
        rec.add(200, "page", full=1, **dict(proj, clients=1))
        rec.add(5200, "page", full=1, **dict(proj, clients=1))
        d = Path(tempfile.mkdtemp(prefix="scdash-dx-"))
        self.addCleanup(shutil.rmtree, d, True)
        ctx = recordcheck.Context(recordread.Recording(rec.write(d / "one")), None, False, None, RR.TZ)
        self.assertEqual(recordcheck.c5(ctx)["verdict"], "consistent")
        # The same lines with the dismissed alert left out, as page_projection wrote them before the stage.
        old = RR.Build(base=False)
        old.add(0, "head", v=1, why="game appeared", rig="on", tel="on", tz="-08:00")
        old.add(200, "page", full=1, **dict(proj, alerts=[], clients=1))
        ctx = recordcheck.Context(recordread.Recording(old.write(d / "two")), None, False, None, RR.TZ)
        self.assertEqual(recordcheck.c5(ctx)["verdict"], "differed")


if __name__ == "__main__":
    unittest.main()
