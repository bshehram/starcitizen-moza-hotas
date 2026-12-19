"""Stage EA of plan T1049 (5.4, requirement R-E21): the stream's lit warnings as the page's alert boxes.

`alerts.stream_alerts` (the table, what is left out, hostile models), the log's alerts unmoved (hashes made
from the code before the stage), the cut to six, dismissing through `board.build`, `board.held_keys` and the
service's route, a dismissed warning forgotten once it is over (`alerts.stream_over`, the lead's ruling of Dec 19,
2026), and the config's `alerts.stream`. The last class walks each warning from the stream's reading to its box. Every reading here is invented, the logs are sanitized samples, and every Service runs on its own
temporary folder. Run alone with
`python -m unittest discover -s dashboard/tests -p "test_alerts_stream.py"`."""
import copy
import hashlib
import json
import unittest
from datetime import timedelta, timezone
from unittest import mock

import scdash_testlib as lib
import test_dismiss as td                    # its helpers only: its classes are not this module's names
import test_readouts_all as ta
import test_readouts_fields as tf
import test_readouts_service as trs
import test_service_helpers as h
import test_wiring as tw
from scdash import alerts, board, config, dismiss, readouts as ro, service, views
from test_service import Clock, answers, run_in_thread

TZ = timezone(timedelta(hours=-8), "PST")
CUT, NOW = td.CUT, td.NOW                    # in the Golem's seat, in game; the clock two minutes after its last line
# CIG's formatted values, invented, as `cig` carries them.
CIG = {"oxygen": "22%", "health": "41.5", "body_temp": "34.8\u00b0", "hunger": "21.0", "thirst": "22.4",
       "ambient_radiation": "0.412", "intoxication": "DRUNK"}


def model(*lit, cig=CIG, temp=34.8, fuel=0.18, qt=0.153, **over):
    """A full model (test_readouts_all's frame) with `lit` warnings, each (id, level)."""
    m = ta.model()
    m.update(warnings=[{"id": i, "level": lv} for i, lv in lit], cig=cig)
    m["vitals"]["body_temp_c"] = temp
    m["ship"].update(fuel=fuel, qt_fuel=qt)
    m.update(over)
    return m


def box(*a, health="ok", **kw):
    """The one alert of a model with one warning lit."""
    got = alerts.stream_alerts(model(*a, **kw), health)
    assert len(got) == 1, got
    return got[0]


def ids(found):
    return [a["id"] for a in found]


# ---------------------------------------------------------------------------- 1. the table

# plan T1049 5.4: (id, level) -> (kind, title, text), each level its limit has
TABLE = {
    ("oxygen", "warn"): ("Vitals", "Oxygen", "Blood oxygen 22%"),
    ("oxygen", "bad"): ("Vitals", "Oxygen", "Blood oxygen 22%"),
    ("health", "warn"): ("Vitals", "Health", "Health 41.5"),
    ("health", "bad"): ("Vitals", "Health", "Health 41.5"),
    ("body_temp", "warn"): ("Vitals", "Body temperature", "34.8\u00b0, too cold"),
    ("body_temp", "bad"): ("Vitals", "Body temperature", "34.8\u00b0, too cold"),
    ("hunger", "warn"): ("Vitals", "Hunger", "Hunger 21.0: eat"),
    ("hunger", "bad"): ("Vitals", "Hunger", "Hunger 21.0: eat"),
    ("thirst", "warn"): ("Vitals", "Thirst", "Thirst 22.4: drink"),
    ("thirst", "bad"): ("Vitals", "Thirst", "Thirst 22.4: drink"),
    ("radiation", "warn"): ("Vitals", "Radiation", "Radiation 0.412"),
    ("radiation", "bad"): ("Vitals", "Radiation", "Radiation 0.412"),
    ("intoxication", "warn"): ("Vitals", "Intoxicated", None),
    ("intoxication", "bad"): ("Vitals", "Overdosed", None),
    ("fuel_h2", "warn"): ("Fuel", "Hydrogen fuel", "Hydrogen 18%"),
    ("fuel_h2", "bad"): ("Fuel", "Hydrogen fuel", "Hydrogen 18%"),
    ("fuel_qt", "warn"): ("Fuel", "Quantum fuel", "Quantum fuel 15%"),
    ("missile", "bad"): ("Missile", "Missile", "Incoming missile"),
}


class TheTable(unittest.TestCase):
    def test_every_row_at_each_of_its_levels(self):
        keys = set()
        for (wid, level), (kind, title, text) in TABLE.items():
            a = box((wid, level))
            self.assertEqual({k: v for k, v in a.items() if k != "key"},
                             {"id": "w:" + wid, "level": level, "kind": kind, "title": title, "text": text, "do": None,
                              "t": None, "t_ms": None, "until_ms": None, "since_ms": None})
            self.assertTrue(dismiss.is_key(a["key"]), (wid, level, a["key"]))
            self.assertEqual(a["key"], dismiss.key("a", "w:" + wid, level, kind, title))
            keys.add(a["key"])
        self.assertEqual(len(keys), len(TABLE), "each warning at each level is a box of its own")

    def test_the_table_is_the_limits_and_every_level_a_limit_has_is_held_here(self):
        self.assertEqual(list(alerts.STREAM_ALERTS), [lim.id for lim in ro.LIMITS])
        has = {lim.id: {"bad"} if lim.kind == "lamp" else
               {w for i, w in enumerate(ro.LEVELS) if (lim.low and lim.low[i]) or (lim.high and lim.high[i])}
               for lim in ro.LIMITS}
        self.assertEqual({(i, w) for i, ws in has.items() for w in ws}, set(TABLE))

    def test_the_key_stays_while_the_reading_moves_and_differs_by_level(self):
        a, b = box(("thirst", "warn")), box(("thirst", "warn"), cig=dict(CIG, thirst="22.3"))
        self.assertEqual((a["text"], b["text"]), ("Thirst 22.4: drink", "Thirst 22.3: drink"))
        self.assertEqual(a["key"], b["key"])
        self.assertNotEqual(a["key"], box(("thirst", "bad"))["key"])

    def test_the_side_of_the_body_temperature(self):
        cold, hot = next((lim.low[0], lim.high[0]) for lim in ro.LIMITS if lim.id == "body_temp")
        self.assertEqual(alerts.BODY_TEMP_MIDDLE_C, 36.75)
        self.assertEqual((cold, hot), (35.5, 38.0), "the middle above is between these")
        for v, side in ((-40.0, "cold"), (34.8, "cold"), (35.5, "cold"), (36.0, "cold"), (37.6, "hot"), (38.0, "hot"),
                        (41.2, "hot")):
            a = box(("body_temp", "warn"), temp=v, cig=dict(CIG, body_temp="%.1f\u00b0" % v))
            self.assertEqual(a["text"], "%.1f\u00b0, too %s" % (v, side))

    def test_the_fuels_percent_as_the_band_words_it(self):
        for v, want in ((0.2, "20%"), (0.1849, "18%"), (0.185, "19%"), (0.004, "1%"), (0.0001, "1%"), (0, "0%"), (0.0, "0%"),
                        (1.0, "100%")):
            self.assertEqual(box(("fuel_h2", "warn"), fuel=v)["text"], "Hydrogen " + want)
            self.assertEqual(box(("fuel_qt", "warn"), qt=v)["text"], "Quantum fuel " + want)
        for i in range(0, 10001, 7):
            self.assertEqual(box(("fuel_h2", "warn"), fuel=i / 10000)["text"], "Hydrogen " + views._pct(i / 10000))

    def test_the_missile_is_first_then_the_lists_order(self):
        every = [(lim.id, "bad") for lim in ro.LIMITS]
        self.assertNotEqual(every[0][0], "missile")                  # so the rule is seen at work
        self.assertEqual(ids(alerts.stream_alerts(model(*every), "ok")),
                         ["w:missile"] + ["w:" + i for i, _ in every if i != "missile"])


# ---------------------------------------------------------------------------- 2. a value missing; health

class Missing(unittest.TestCase):
    def test_a_value_missing_leaves_the_title_alone(self):
        for wid, name in (("oxygen", "oxygen"), ("health", "health"), ("body_temp", "body_temp"), ("hunger", "hunger"),
                          ("thirst", "thirst"), ("radiation", "ambient_radiation")):
            title = TABLE[(wid, "warn")][1]
            for cig in ({k: v for k, v in CIG.items() if k != name}, {}, None, dict(CIG, **{name: None}),
                        dict(CIG, **{name: ""}), dict(CIG, **{name: 22.4})):
                a = box((wid, "warn"), cig=cig)
                self.assertEqual((a["title"], a["text"]), (title, None), (wid, cig))
        for v in (None, True, -0.1, 1.01, float("nan"), float("inf"), "0.18", [0.18], 10 ** 400):
            self.assertIsNone(box(("fuel_h2", "bad"), fuel=v)["text"], repr(v)[:20])
            self.assertIsNone(box(("fuel_qt", "warn"), qt=v)["text"], repr(v)[:20])
        for v in (None, True, float("nan"), "34.8"):
            self.assertIsNone(box(("body_temp", "bad"), temp=v)["text"], "no side known: no guess")

    def test_a_block_missing_leaves_the_title_alone(self):
        for wid, kw in (("fuel_h2", {"ship": None}), ("fuel_qt", {"ship": None}), ("body_temp", {"vitals": None}),
                        ("oxygen", {"cig": None})):
            m = model((wid, "warn"))
            m.update(kw)
            self.assertEqual([(a["id"], a["text"]) for a in alerts.stream_alerts(m, "ok")], [("w:" + wid, None)])

    def test_health_is_not_raised_while_downed_or_dead(self):
        m = model(("oxygen", "bad"), ("health", "bad"))
        for status in ("downed", "dead"):
            self.assertEqual(ids(alerts.stream_alerts(m, status)), ["w:oxygen"], status)
        for status in ("ok", "injured", None):
            self.assertEqual(ids(alerts.stream_alerts(m, status)), ["w:oxygen", "w:health"], status)

    def test_the_logs_word_reaches_it(self):
        st, m = td.read(CUT), model(("health", "bad"))
        self.assertEqual(ids(alerts._all_alerts(st, NOW, True, TZ, m)[0]), ["w:health"])
        st.health.update(status="downed", t=NOW - 20)
        self.assertEqual([a["kind"] for a in alerts._all_alerts(st, NOW, True, TZ, m)[0]], ["Downed"])


# ---------------------------------------------------------------------------- 3. none

class NoneOfThem(unittest.TestCase):
    def found(self, m, st=None, running=True, **kw):
        st = st or td.read(CUT)
        full = alerts._all_alerts(st, NOW, running, TZ, readouts=m, **kw)[0]
        self.assertEqual([a["key"] for a in full], alerts.alert_keys(st, NOW, running, TZ, readouts=m, **kw))
        return [a for a in full if a["id"].startswith("w:")]

    def test_the_switch_a_stale_model_no_model_no_game(self):
        m = model(("thirst", "bad"), ("missile", "bad"))
        self.assertEqual(len(self.found(m)), 2, "lit, so each `none` below can fail")
        self.assertEqual(self.found(m, stream=False), [])
        self.assertEqual(self.found(dict(m, stale=True)), [])
        self.assertEqual(self.found(None), [])
        self.assertEqual(self.found(m, running=False), [])

    def test_the_games_states(self):
        m = model(("thirst", "bad"))
        for name, want in (("menu", 1), ("in_game", 1), ("ended", 0), ("not_running", 0), ("starting", 0)):
            st = td.read(CUT)
            st.session["game"] = name
            self.assertEqual(len(self.found(m, st)), want, name)

    def test_a_hostile_model_gives_none_and_raises_nothing(self):
        bad = [None, 5, "warnings", [], {}, {"id": "thirst"}, {"level": "bad"}, {"id": "thirst", "level": "worse"},
               {"id": "thirst", "level": None}, {"id": "thirst", "level": ["bad"]}, {"id": "thirst", "level": "ok"},
               {"id": "hull", "level": "bad"}, {"id": ["thirst"], "level": "bad"}, {"id": {}, "level": {}},
               {"id": "w:thirst", "level": "bad"}]
        self.assertEqual(self.found(model(warnings=bad)), [])
        for w in (None, {}, {"id": "thirst", "level": "bad"}, "thirst", 7, (("thirst", "bad"),)):
            self.assertEqual(self.found(model(warnings=w)), [], repr(w))
        for m in (5, "x", [], [{"id": "thirst", "level": "bad"}], True):
            self.assertEqual(self.found(m), [], repr(m))
        for junk in ([], "x", 5, True):
            m = model(("oxygen", "bad"), ("body_temp", "bad"), ("fuel_h2", "bad"))
            m.update(cig=junk, vitals=junk, ship=junk)
            self.assertEqual([a["text"] for a in self.found(m)], [None] * 3, repr(junk))
        good = model(warnings=bad + [{"id": "thirst", "level": "bad"}])
        self.assertEqual(ids(self.found(good)), ["w:thirst"], "one bad entry does not lose a good one")


# ---------------------------------------------------------------------------- 4. the log's alerts do not move

# sample -> its lines read (None: all), the digest of `_all_alerts(state, last_t + 1, True, TZ)` by the code
# before this stage (commit d322b90), made before its first edit.
BEFORE = {
    "built_bounty.log": (None, "ae1795ba24234c29e612804c"),          # Attacked
    "built_failed.log": (None, "ba0e45123399705ff55b10e2"),          # two failed contracts
    "built_law.log": (None, "69f74d2caea6711da3064148"),             # two Law, Paid
    "preflight_fail.log": (12, "9ecbd0695136c0f6c4d270e5"),          # Preflight failed, at the menu
    "markers.log": (None, "cacee60b9be1938c19f41317"),               # seven, the session over
}


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()[:24]


class TheLogsAlerts(unittest.TestCase):
    def test_they_do_not_move(self):
        bare = {k: v for k, v in model().items() if k != "warnings"}
        for name, (lines, want) in BEFORE.items():
            data = b"".join((lib.SAMPLES / name).read_bytes().splitlines(keepends=True)[:lines])
            st = td.read(data)
            now = st.session["last_t"] + 1.0
            lit = model(("oxygen", "bad"), ("fuel_qt", "warn"))
            for what, kw in (("as before", {}), ("no model", {"readouts": None}), ("no warnings key", {"readouts": bare}),
                             ("none lit", {"readouts": model()}), ("stale", {"readouts": dict(lit, stale=True)}),
                             ("off", {"readouts": lit, "stream": False})):
                self.assertEqual(digest(alerts._all_alerts(st, now, True, TZ, **kw)), want, (name, what))
            full, nxt = alerts._all_alerts(st, now, True, TZ)
            got, nxt2 = alerts._all_alerts(st, now, True, TZ, readouts=lit)
            self.assertEqual(nxt2, nxt, "the next change is the log's alone")
            self.assertEqual([a for a in got if not a["id"].startswith("w:")], full, name)
            self.assertEqual(len(got) - len(full), 0 if st.session["game"] == "ended" else 2, name)

    def test_the_payload_without_a_lit_warning_is_the_same_whatever_the_switch(self):
        st = td.read(CUT + td.DOWN.encode())
        for m in (None, model(), model(("thirst", "bad"), stale=True)):
            on, off = (board.build(st, None, None, NOW, True, TZ, readouts=m, stream_alerts=s) for s in (True, False))
            self.assertEqual(on, off)
            self.assertEqual([a["title"] for a in on["alerts"]], ["Monitored space down"])


# ---------------------------------------------------------------------------- 5. dismissing, 6. the cut

class OnTheBoard(unittest.TestCase):
    def build(self, st, m, *gone, **kw):
        p = board.build(st, None, td.user_with(*gone), NOW, True, TZ, readouts=m, **kw)
        self.assertEqual(p["problems"], [])
        return p

    def test_a_dismissed_warning_is_gone_and_listed_and_comes_back_at_red(self):
        st = td.read(CUT)
        warn, bad = model(("thirst", "warn")), model(("thirst", "bad"))
        a, = self.build(st, warn)["alerts"]
        self.assertEqual((a["id"], a["level"], a["text"]), ("w:thirst", "warn", "Thirst 22.4: drink"))
        p = self.build(st, warn, a["key"])
        self.assertEqual((p["alerts"], p["alerts_dismissed"]), ([], [{"kind": "Vitals", "level": "warn"}]))
        p = self.build(st, dict(warn, cig=dict(CIG, thirst="21.9")), a["key"])
        self.assertEqual((p["alerts"], len(p["alerts_dismissed"])), ([], 1), "a new number does not bring it back")
        p = self.build(st, bad, a["key"])
        self.assertEqual([(x["id"], x["level"]) for x in p["alerts"]], [("w:thirst", "bad")])
        self.assertEqual(p["alerts_dismissed"], [])
        p = self.build(st, bad, a["key"], stream_alerts=False)
        self.assertEqual((p["alerts"], p["alerts_dismissed"]), ([], []))
        p = self.build(st, warn, a["key"], stream_alerts=False)
        self.assertEqual((p["alerts"], p["alerts_dismissed"]), ([], []), "switched off, it does not hold")

    def test_held_keys_holds_the_key_while_the_warning_is_lit(self):
        st, warn = td.read(CUT), model(("thirst", "warn"))
        k = self.build(st, warn)["alerts"][0]["key"]
        held = lambda m, running=True, **kw: k in board.held_keys(st, None, NOW, running, TZ, readouts=m, **kw)
        self.assertTrue(held(warn))
        for what, got in (("cleared", held(model())), ("at red", held(model(("thirst", "bad")))),
                          ("stale", held(dict(warn, stale=True))), ("no model", held(None)),
                          ("no game", held(warn, False)), ("off", held(warn, stream_alerts=False))):
            self.assertFalse(got, what)

    def eight(self):
        st = td.read(CUT)
        td.note(st, NOW - 5, "attacked", "Attacked by another player")                    # red
        td.note(st, NOW - 9, "contract_failed", "Contract Failed: an invented one")      # amber
        td.note(st, NOW - 7, "refinery_done", "Refinery work order complete")             # green
        return st, model(("oxygen", "bad"), ("hunger", "warn"), ("thirst", "warn"), ("fuel_qt", "warn"), ("missile", "bad"))

    def test_eight_alerts_give_six_red_first_the_logs_before_the_streams(self):
        st, m = self.eight()
        full = alerts._all_alerts(st, NOW, True, TZ, m)[0]
        self.assertEqual([(a["kind"], a["title"], a["level"]) for a in full],
                         [("Attacked", "Attacked by another player", "bad"), ("Missile", "Missile", "bad"),
                          ("Vitals", "Oxygen", "bad"), ("Contract", "Contract Failed: an invented one", "warn"),
                          ("Vitals", "Hunger", "warn"), ("Vitals", "Thirst", "warn"), ("Fuel", "Quantum fuel", "warn"),
                          ("Done", "Refinery work order complete", "ok")])
        self.assertEqual([a["key"] for a in self.build(st, m)["alerts"]], [a["key"] for a in full[:6]])
        p = self.build(st, m, full[1]["key"])
        self.assertEqual([a["key"] for a in p["alerts"]], [a["key"] for a in full[:1] + full[2:7]], "its place is free")

    def test_build_is_pure(self):
        st, m = self.eight()
        kept = copy.deepcopy(m)
        self.assertEqual(self.build(st, m), self.build(st, m))
        self.assertEqual(m, kept, "the model is only read")


# ---------------------------------------------------------------------------- 7. the service

class InService(trs.RoCase):
    def go(self, m, **kw):
        self.live = trs.Scripted()
        self.live.model = m
        svc = self.started(CUT, self.live, clock=Clock(NOW), **kw)
        svc.tick()
        return svc

    def lit(self, svc):
        return [a for a in trs.board(svc)["alerts"] if a["id"].startswith("w:")]

    def test_the_dismiss_route_end_to_end(self):
        self.live = trs.Scripted()
        self.live.model = model(("thirst", "warn"))
        self.inst.write_log(CUT)
        svc = self.make(self.live, clock=Clock(NOW), poll_seconds=0.05)
        t, out = run_in_thread(svc)
        try:
            run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
            self.assertTrue(h.wait_until(lambda: answers(run["port"]), 5))
            self.assertTrue(h.wait_until(lambda: svc.board and self.lit(svc), 10))
            k = self.lit(svc)[0]["key"]
            post = lambda: tw.Endpoints.post(self, run["port"], "/api/dismiss", {"key": k}, run["token"], None, None)
            status, _, raw = post()
            self.assertEqual((status, {n: json.loads(raw)[n] for n in ("ok", "hidden")}), (200, {"ok": True, "hidden": True}))
            self.assertTrue(h.wait_until(lambda: not self.lit(svc), 5), "the next message is without it")
            self.assertEqual(trs.board(svc)["alerts_dismissed"], [{"kind": "Vitals", "level": "warn"}])
            self.live.model = model(("thirst", "bad"))
            self.assertTrue(h.wait_until(lambda: [a["level"] for a in self.lit(svc)] == ["bad"], 5), "a box again at red")
            self.live.model = model()
            self.assertTrue(h.wait_until(lambda: not self.lit(svc), 5))
            self.assertTrue(h.wait_until(lambda: svc._ro_model is not None and svc._ro_model["warnings"] == [], 5))
            status, _, raw = post()
            self.assertEqual((status, {n: json.loads(raw)[n] for n in ("ok", "hidden")}), (200, {"ok": True, "hidden": False}))
        finally:
            svc.request_stop()
            t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)
        self.assertEqual(svc.user_data["dismissed"], {"keys": []}, "forgotten when the warning was over")

    def test_the_switch_off_shows_none_and_dismisses_none(self):
        m = model(("thirst", "warn"))
        k = alerts.stream_alerts(m, "ok")[0]["key"]
        self.assertEqual([a["key"] for a in self.lit(self.go(m))], [k], "on by default")
        svc = self.go(m, alerts={"stream": False})
        self.assertEqual(self.lit(svc), [])
        self.assertIs(svc._api_dismiss(tw.Req({"key": k}))[1]["hidden"], False)
        self.assertEqual(self.log_lines(svc, r"alerts from the stream"), [], "the user's own off is no fault")

    def test_a_refused_setting_is_off_and_said_once(self):
        block = config.alerts_setting("object", {"alerts": {"stream": "CanaryValue"}})
        svc = self.go(model(("thirst", "warn")), alerts=block)
        self.turn(svc, 3)
        self.assertEqual(self.lit(svc), [])
        lines = self.log_lines(svc, r"alerts from the stream")
        self.assertEqual(len(lines), 1)
        self.assertIn("WARNING alerts from the stream: off (alerts.stream in config.json is not true or false; "
                      "a wrong value means off)", lines[0])
        self.assertNotIn("Canary", svc.paths.log.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------- a dismissed warning that is over

class Over(unittest.TestCase):
    """`alerts.stream_over`, pure: of the dismissed keys, those of the warnings that are over."""

    KEYS = [k for wid in alerts.STREAM_ALERTS for k in alerts.STREAM_KEYS[wid]]

    def test_the_keys_are_the_boxes_own(self):
        for (wid, level) in TABLE:
            self.assertEqual(box((wid, level))["key"], alerts.STREAM_KEYS[wid][("warn", "bad").index(level)])
        self.assertEqual(len(set(self.KEYS)), 2 * len(ro.LIMITS))

    def good(self, *lit, **over):
        return dict(ta.model(), warnings=[{"id": i, "level": lv} for i, lv in lit], **over)

    def test_every_one_on_a_good_model_and_no_other_boxs(self):
        other = [dismiss.key("a", "comms:1", "warn", "Law", "Monitored space down"), dismiss.key("n", "plan", "a note")]
        self.assertEqual(sorted(alerts.stream_over(self.good(), other + self.KEYS)), sorted(self.KEYS))
        self.assertEqual(alerts.stream_over(self.good(), other), [])
        self.assertEqual(alerts.stream_over(self.good(), []), [])
        amber = alerts.STREAM_KEYS["thirst"][0]
        self.assertEqual(alerts.stream_over(self.good(), [amber]), [amber])

    def test_not_a_lit_one_at_either_level(self):
        for level in ("warn", "bad"):
            got = alerts.stream_over(self.good(("thirst", level)), self.KEYS)
            self.assertEqual(set(self.KEYS) - set(got), set(alerts.STREAM_KEYS["thirst"]), level)

    def test_a_stale_model_or_none_forgets_nothing(self):
        for m in (None, dict(self.good(), stale=True), dict(self.good(), warnings=None), 5, []):
            self.assertEqual(alerts.stream_over(m, self.KEYS), [], repr(m)[:30])

    def test_a_reading_past_its_limit_or_not_sent_forgets_nothing_of_its_own(self):
        # a warning's reading: past its limit and not yet lit (the samples after a gap), then absent
        past = dict(oxygen=dict(oxygen_frac=0.5), health=dict(health=50.0), body_temp=dict(body_temperature_c=38.0),
                    hunger=dict(hunger=25.0), thirst=dict(thirst=25.0), radiation=dict(radiation_rate=0.3),
                    intoxication=dict(intoxication=2), fuel_h2=dict(fuel_hydrogen_frac=0.2),
                    fuel_qt=dict(fuel_quantum_frac=0.2), missile=dict(warn_misl="MAJOR_ON"))
        self.assertEqual(list(past), list(alerts.STREAM_ALERTS))
        for wid, readings in past.items():
            name, = readings
            for what, r in (("past its limit", readings), ("not sent", {name: ta.DROP})):
                m = dict(ta.model(r=ta.full(**r)), warnings=[])
                got = alerts.stream_over(m, self.KEYS)
                self.assertEqual(set(self.KEYS) - set(got), set(alerts.STREAM_KEYS[wid]), (wid, what))


class ForgottenInService(trs.RoCase):
    """The service over the real `Readouts` and a stand-in stream, one sample a turn: what the dismissed box does
    as the reading goes on."""

    LOW, RED, GOOD = dict(thirst=22.4), dict(thirst=9.0), dict(thirst=80.0)

    def go(self, **readings):
        self.reader = ta.stand_in(r=ta.full(**readings))
        self.live = ro.Readouts(reader=self.reader, clock=tf.Clock())
        self.live.allow = lambda on, port=None, bridge=None: ro.Readouts.allow(self.live, True, trs.STANDIN_PORT)
        return self.started(CUT, self.live, clock=Clock(NOW))

    def seconds(self, svc, n, **readings):
        self.reader.snap = ta.stand_in(r=ta.full(**readings)).snap
        for _ in range(n):
            self.live._clock.t += 1.0
            self.turn(svc)

    def gap(self, svc, n, age):
        with mock.patch.object(self.reader, "latest", lambda allow_stale=False: (None, age)):
            for _ in range(n):
                self.live._clock.t += 1.0
                self.turn(svc)

    def boxes(self, svc):
        return [(a["id"], a["level"]) for a in trs.board(svc)["alerts"] if a["id"].startswith("w:")]

    def keys(self, svc):
        return list((svc.user_data.get("dismissed") or {}).get("keys") or [])

    def dismissed(self):
        """A service whose lit amber thirst was just dismissed, and that box's key."""
        svc = self.go(**self.LOW)
        self.seconds(svc, 4, **self.LOW)
        self.assertEqual(self.boxes(svc), [("w:thirst", "warn")])
        k = next(a["key"] for a in trs.board(svc)["alerts"] if a["id"] == "w:thirst")
        self.assertIs(svc._api_dismiss(tw.Req({"key": k}))[1]["hidden"], True)
        self.assertEqual((self.boxes(svc), self.keys(svc)), ([], [k]))
        return svc, k

    def test_cleared_and_lit_again_shows_again(self):
        svc, k = self.dismissed()
        self.seconds(svc, 30, **self.LOW)
        self.assertEqual((self.boxes(svc), self.keys(svc)), ([], [k]), "hidden while it holds")
        self.seconds(svc, 4, **self.GOOD)
        self.assertEqual(self.keys(svc), [k], "good for four seconds: the warning is still lit")
        self.seconds(svc, 1, **self.GOOD)
        self.assertEqual(self.keys(svc), [], "over")
        self.seconds(svc, 2, **self.LOW)
        self.assertEqual(self.boxes(svc), [])
        self.seconds(svc, 1, **self.LOW)
        self.assertEqual(self.boxes(svc), [("w:thirst", "warn")], "the next one is a box")
        text = svc.paths.log.read_text(encoding="utf-8")
        self.assertEqual(text.count("a dismissed alert from the stream is forgotten: its warning is over"), 1)

    def test_over_a_restart(self):
        svc, k = self.dismissed()
        svc.close()
        svc = self.go(**self.LOW)
        self.seconds(svc, 5, **self.LOW)
        self.assertEqual((self.boxes(svc), self.keys(svc)), ([], [k]), "still low after the restart: still hidden")
        svc.close()
        svc = self.go(**self.GOOD)
        self.seconds(svc, 2, **self.GOOD)
        self.assertEqual(self.keys(svc), [], "over while the service was down")
        svc.close()
        self.assertEqual(service.read_json(self.inst.data / "state.json")["user"]["dismissed"], {"keys": []}, "and saved")
        svc = self.go(**self.LOW)
        self.seconds(svc, 4, **self.LOW)
        self.assertEqual(self.boxes(svc), [("w:thirst", "warn")])

    def test_a_gap_between_two_lit_spells_stays_hidden(self):
        svc, k = self.dismissed()
        for age in (4.0, 60.0):                                # a stale model, then none at all
            self.gap(svc, 4, age)
            self.assertEqual(svc._ro_model is None, age == 60.0)
            for _ in range(6):                                 # the two dark samples after it among them
                self.seconds(svc, 1, **self.LOW)
                self.assertEqual((self.boxes(svc), self.keys(svc)), ([], [k]), age)

    def test_a_reading_not_sent_forgets_nothing(self):
        svc, k = self.dismissed()
        self.seconds(svc, 10, thirst=ta.DROP)
        self.assertEqual(svc._ro_model["warnings"], [], "out, with no reading")
        self.seconds(svc, 5, **self.LOW)
        self.assertEqual((self.boxes(svc), self.keys(svc)), ([], [k]))

    def test_a_reading_that_flickers_at_its_limit_does_not_bring_it_back(self):
        svc, k = self.dismissed()
        for i in range(40):
            self.seconds(svc, 1 + i % 4, thirst=25.1)          # one to four seconds good, never five
            self.seconds(svc, 1, thirst=25.0)
            self.assertEqual((self.boxes(svc), self.keys(svc)), ([], [k]), i)

    def test_red_shows_and_amber_after_it_stays_hidden(self):
        svc, k = self.dismissed()
        self.seconds(svc, 1, **self.RED)
        self.assertEqual(self.boxes(svc), [("w:thirst", "bad")])
        self.seconds(svc, 5, **self.LOW)
        self.assertEqual((self.boxes(svc), self.keys(svc)), ([], [k]), "back to the amber they dismissed")

    def test_the_other_keys_stay(self):
        svc, k = self.dismissed()
        mine = [dismiss.key("a", "an alert of the log's"), *alerts.STREAM_KEYS["hunger"]]
        for x in mine:
            svc._change_user(("dismiss", x))
        self.seconds(svc, 4, thirst=80.0, hunger=20.0)
        self.assertEqual(self.boxes(svc), [])
        self.seconds(svc, 1, thirst=80.0, hunger=20.0)
        self.assertEqual(self.keys(svc), mine, "thirst's alone went")


# ---------------------------------------------------------------------------- 8. the config

class TheSwitch(unittest.TestCase):
    def load(self, raw):
        with lib.TempDir() as d:
            if raw is not None:
                (d / config.CONFIG_NAME).write_bytes(raw if isinstance(raw, bytes) else json.dumps(raw).encode("utf-8"))
            return config.load_settings(d)

    def test_on_by_default(self):
        self.assertEqual(config.DEFAULTS["alerts"], {"stream": True})
        for raw in (None, {}, {"port": 50001}, {"alerts": {}}, {"alerts": {"_note": "mine"}}, {"alerts": {"stream": True}}):
            s, notes = self.load(raw)
            self.assertEqual((s["alerts"], notes), ({"stream": True}, []), raw)
        s, notes = self.load({"alerts": {"stream": False, "_why": "mine"}})
        self.assertEqual((s["alerts"], notes), ({"stream": False}, []))
        self.assertEqual(config.DEFAULTS["alerts"], {"stream": True}, "the default is untouched")

    def test_each_unusable_value_is_off_with_its_words(self):
        def off(block, why):
            s, notes = self.load({"alerts": block})
            self.assertEqual(s["alerts"], {"stream": False, "refused": why + "; a wrong value means off"}, repr(block))
            self.assertEqual(notes, [], "said by the service, once")
        for value in ([], "CanaryValue", 1, True, None):
            off(value, "alerts in config.json is not an object")
        for key in ("Stream", "enabled", "CanaryKey"):
            off({"stream": True, key: True}, "alerts in config.json has a key other than stream")
        for value in ("true", 1, 0, None, [], {}, "CanaryValue"):
            off({"stream": value}, "alerts.stream in config.json is not true or false")

    def test_a_file_that_cannot_be_read_is_off(self):
        s, notes = self.load(b'{"alerts": {"stream": true}')
        self.assertIs(s["alerts"]["stream"], False)
        self.assertIn("could not be read at the start", s["alerts"]["refused"])
        self.assertEqual(len(notes), 1)

    def test_the_example_is_the_default_and_says_what_it_does(self):
        ex = json.loads(config.EXAMPLE_CONFIG.read_text(encoding="utf-8"))
        self.assertEqual(ex["alerts"], config.DEFAULTS["alerts"])
        for word in ("oxygen", "missile", "dismissed", "run `stop` and `start`"):
            self.assertIn(word, ex["_alerts"])

    def test_a_change_of_it_asks_for_a_restart(self):
        look = service.Service._setting_digests
        self.assertNotEqual(look({"alerts": {"stream": True}}), look({"alerts": {"stream": False}}))


# ---------------------------------------------------------------------------- from a reading to its box

class FromTheStream(unittest.TestCase):
    """The real `Readouts` over a stand-in stream, sampled once a second: the model's own warnings."""

    # the reading past its limit, CIG's text of it as the bridge prints it, and the box
    LIT = {"oxygen": (dict(oxygen_frac=0.22), {"oxygen": "22%"}, "bad", "Blood oxygen 22%"),
           "health": (dict(health=41.5), {"health": "41.5"}, "warn", "Health 41.5"),
           "body_temp": (dict(body_temperature_c=38.4), {"body_temp": "38.4\u00b0"}, "warn", "38.4\u00b0, too hot"),
           "hunger": (dict(hunger=21.0), {"hunger": "21.0"}, "warn", "Hunger 21.0: eat"),
           "thirst": (dict(thirst=9.0), {"thirst": "9.0"}, "bad", "Thirst 9.0: drink"),
           "radiation": (dict(radiation_rate=0.412), {"ambient_radiation": "0.412"}, "warn", "Radiation 0.412"),
           "intoxication": (dict(intoxication=3), {}, "bad", None),
           "fuel_h2": (dict(fuel_hydrogen_frac=0.181), {}, "warn", "Hydrogen 18%"),
           "fuel_qt": (dict(fuel_quantum_frac=0.07), {}, "warn", "Quantum fuel 7%"),
           "missile": (dict(warn_misl="MAJOR_FLASHING"), {}, "bad", "Incoming missile")}

    def test_each_warning_from_its_reading(self):
        st = td.read(CUT)
        self.assertEqual(list(self.LIT), [lim.id for lim in ro.LIMITS])
        for wid, (readings, texts, level, text) in self.LIT.items():
            clock = tf.Clock()
            live = ro.Readouts(reader=ta.stand_in(r=ta.full(**readings), f=texts), clock=clock)
            live.allow(True, port=trs.STANDIN_PORT)
            seen = []
            for _ in range(5):
                p = board.build(st, None, None, NOW, True, TZ, readouts=live.sample())
                seen.append([(a["id"], a["level"], a["text"]) for a in p["alerts"]])
                clock.t += 1.0
            # the third sample, the missile's the first; the ship's readings start one later (its settle second)
            dark = 1 if wid == "missile" else 3 if wid.startswith("fuel") else 2
            self.assertEqual(seen, [[]] * dark + [[("w:" + wid, level, text)]] * (5 - dark), wid)


if __name__ == "__main__":
    unittest.main()
