"""Plan T943 stage TD2: the trade desk in the service (dashboard/STATE.md, "The trade desk").

The switch (P1), the guard (P2), the ask's body (P3), the balance as the budget (P9), the pin (P10, R-N2,
R-N5), the pin's steps in the loop's turn (R-N4), `service.trade` and `hints["trade"]` (R-S8, section 6),
and the tests' fence (R-S9). Every instance is given the stand-in `tradedesk_standin.py` and a temporary
folder: **no test here starts the real tools/trade.py or reads the real data/**. All data is invented."""
import json
import os
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
from scdash import server, service, tradedesk as td
from scdash.service import Service
from test_service import Case, Clock, Probe, run_in_thread, settings

HERE = Path(__file__).resolve().parent
STANDIN = HERE / "tradedesk_standin.py"
GOOD = {"routes:log": {"exit": 0, "out": "routes.json", "requests": 3}, "market": {"exit": 0, "out": "market.json"}}


class TradeCase(Case):
    def setUp(self):
        super().setUp()
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.control = self.dir / "control.json"
        self.argv_log = self.dir / "argv.jsonl"
        self.control_is(GOOD)
        env = mock.patch.dict(os.environ, {"SCDASH_TRADE_STANDIN": str(self.control),
                                           "SCDASH_TRADE_STANDIN_LOG": str(self.argv_log)})
        env.start()
        self.addCleanup(env.stop)

    def control_is(self, steps):
        self.control.write_text(json.dumps(steps), encoding="utf-8")

    def svc(self, on=True, give=True, mode="live", ship="Test Hauler", place="Testport Gamma", **kw):
        if not self.inst.log.exists():
            self.inst.write_log(h.RUN_A.read_bytes())
        svc = Service(self.inst.data, self.inst.log, settings(trade={"enabled": on}, **kw), mode=mode,
                      probe=Probe(False), names=lib.NAMES, clock=Clock(time.time()),
                      trade=(STANDIN, self.dir / "trade") if give is True else give)
        self.services.append(svc)
        svc.start_reading()
        self.drain(svc)
        svc._td_ship = lambda: (ship, "aboard" if ship else None)    # the log's ship and place, set by hand
        svc._td_place = lambda: place                                # (R-S3's sources)
        return svc

    @staticmethod
    def ask(svc, body=None):
        return svc._api_trade_ask(types.SimpleNamespace(json={} if body is None else body))

    @staticmethod
    def pin(svc, key):
        return svc._api_trade_pin(types.SimpleNamespace(json={"key": key}))

    def ended(self, svc):
        svc._td.thread.join(60)
        self.drain(svc)

    @staticmethod
    def trade_msg(svc):
        return json.loads(svc.hub.latest)["service"]["trade"]

    def argvs(self):
        if not self.argv_log.is_file():
            return []
        return [json.loads(x) for x in self.argv_log.read_text(encoding="utf-8").splitlines()]


class Switch(TradeCase):
    def test_p1_off_both_routes_503_and_no_child_also_after_a_restart(self):
        for _ in range(2):
            svc = self.svc(on=False)
            self.assertEqual(self.ask(svc), (503, {"error": td.OFF_ERROR}))
            self.assertEqual(self.pin(svc, None), (503, {"error": td.OFF_ERROR}))
            self.assertEqual(self.trade_msg(svc), {"enabled": False})
            self.assertFalse(svc.board_hints["trade"]["enabled"])
            self.assertEqual((svc._td.runs, self.argvs()), (0, []))
            svc.close()
        self.assertFalse((self.dir / "trade" / td.DESK_NAME).exists())

    def test_p1_the_default_is_on(self):
        # on by default since Dec 17 (the user's choice); a bad value or an unreadable file still means off
        self.assertEqual(service.config.DEFAULTS["trade"], {"enabled": True})
        example = json.loads((HERE.parent / "config.example.json").read_text(encoding="utf-8"))
        self.assertEqual(example["trade"], {"enabled": True})

    def test_the_settings_endpoint_turns_it_on(self):
        svc = self.svc(on=False)
        st, answer = svc._api_settings(types.SimpleNamespace(json={"key": "trade.enabled", "value": "on"}))
        self.assertEqual((st, answer["applied"], answer["settings"]["trade.enabled"]), (200, True, "on"))
        self.assertTrue(json.loads((Path(self.inst.data) / "config.json").read_text(encoding="utf-8"))["trade"]["enabled"])
        self.assertEqual(self.ask(svc)[1]["started"], True)
        self.ended(svc)

    def test_r_s1_the_switch_is_409_in_a_replay_and_a_bad_value_400(self):
        """R-S1 (review T951 F-f): `trade.enabled` changed in a replay answers 409, as `stats.enabled` does,
        and config.json is not written; a bad value keeps its 400, in a replay and live."""
        svc = self.svc(mode="replay")
        cfg = Path(self.inst.data) / "config.json"
        before = cfg.read_bytes() if cfg.exists() else None
        for value in ("on", "off"):
            st, answer = svc._api_settings(types.SimpleNamespace(json={"key": "trade.enabled", "value": value}))
            self.assertEqual((st, answer), (409, {"error": "a replay has no trade desk"}), value)
        self.assertEqual(cfg.read_bytes() if cfg.exists() else None, before, "a replay's 409 writes nothing")
        for s in (svc, self.svc(on=False)):
            for value in ("maybe", "", True, None):
                st, _ = s._api_settings(types.SimpleNamespace(json={"key": "trade.enabled", "value": value}))
                self.assertEqual(st, 400, (s.mode, value))

    def test_r_s9_the_fence_and_a_replay(self):
        self.assertTrue(os.environ.get(service.GAME_FENCE_ENV))
        env = {k: v for k, v in os.environ.items() if k != td.TEST_ENV}
        with mock.patch.dict(os.environ, env, clear=True):
            svc = self.svc(give=None)
        self.assertIsNone(svc._td)
        self.assertTrue(svc._td_fenced)
        self.assertEqual(self.ask(svc), (503, {"error": td.OFF_ERROR}))
        self.assertNotIn("trade", svc.board_hints, "no desk: the views draw as main")
        with mock.patch.dict(os.environ, {td.TEST_ENV: str(STANDIN)}):
            svc2 = self.svc(give=None)
        self.assertEqual(svc2._td.script, STANDIN)
        self.assertIsNone(self.svc(mode="replay")._td)


class Ask(TradeCase):
    def test_done_when_started_asking_idle_and_desk_json(self):
        self.control_is(dict(GOOD, **{"routes:log": dict(GOOD["routes:log"], sleep=1.0)}))
        svc = self.svc()
        st, answer = self.ask(svc)
        self.assertEqual((st, answer["ok"], answer["started"], answer["trade"]["state"]), (200, True, True, "asking"))
        self.assertIn("view", answer)
        self.drain(svc)
        self.assertEqual(self.trade_msg(svc)["state"], "asking")
        self.assertEqual(svc.board_hints["trade"]["state"], "asking")
        self.assertEqual(self.ask(svc), (409, {"error": td.BUSY_ERROR}), "one run at a time")
        self.ended(svc)
        msg = self.trade_msg(svc)
        self.assertEqual((msg["state"], msg["last"]["ok"], msg["last"]["requests"]), ("idle", True, 3))
        on_disk = json.loads((self.dir / "trade" / td.DESK_NAME).read_text(encoding="utf-8"))
        routes = json.loads((HERE / "tradedesk_fixture" / "routes.json").read_text(encoding="utf-8"))
        self.assertEqual(on_disk["routes"]["obj"], td.trim_routes(routes))
        self.assertEqual(svc.board_hints["trade"]["answer"]["asked"], on_disk["asked"])
        st, again = self.ask(svc)
        self.assertEqual((st, again["started"]), (200, False), "within 30 s: nothing starts")
        self.assertEqual(svc._td.runs, 2)
        self.assertIn("trade desk: a run for Test Hauler, start log", svc.paths.log.read_text(encoding="utf-8"))

    def test_p3_an_ask_carries_nothing(self):
        svc = self.svc()
        for body in ({"ship": "x"}, {"key": None}, [], "x", None):
            st, _ = svc._api_trade_ask(types.SimpleNamespace(json=body))
            self.assertEqual(st, 400, body)
        self.assertEqual(svc._td.runs, 0)

    def test_no_ship_is_409_and_starts_nothing(self):
        svc = self.svc(ship=None)
        self.assertEqual(self.ask(svc), (409, {"error": td.NO_SHIP_ERROR}))
        self.assertEqual(svc._td.runs, 0)

    def test_p9_the_balance_read_is_the_budget_and_never_in_status(self):
        svc = self.svc()
        svc._ro_model = {"balance": 4321987, "stale": False, "seat": "pilot"}
        svc._td_turn()
        self.assertEqual(svc.board_hints["trade"]["budget"], 4321987)
        self.ask(svc)
        self.ended(svc)
        self.assertIn("4321987", self.argvs()[0])
        answer = json.loads((self.dir / "trade" / td.DESK_NAME).read_text(encoding="utf-8"))
        self.assertEqual(answer["for"]["budget"], 4321987)
        self.assertIsNotNone(td._epoch(answer["for"]["budget_read"]))
        self.assertNotIn("4321987", json.dumps(self.trade_msg(svc)))
        self.assertNotIn("4321987", json.dumps(svc._api_status(None)[1]))

    def test_p9_no_balance_no_budget(self):
        svc = self.svc()
        svc._ro_model = {"balance": 4321987, "stale": True}          # a held reading is not read this turn
        svc._td_turn()
        self.ask(svc)
        self.ended(svc)
        self.assertNotIn("--budget", self.argvs()[0])
        self.assertIsNone(svc.board_hints["trade"]["answer"]["for"]["budget"])

    def test_p9_the_budget_is_in_no_log(self):
        """P9 (review T951 M2b): after an ask with a budget, service.log holds the run's line, and neither
        that line nor any other line holds the figure, in digits or grouped."""
        svc = self.svc()
        svc._ro_model = {"balance": 4321987, "stale": False, "seat": "pilot"}
        svc._td_turn()
        self.ask(svc)
        self.ended(svc)
        self.assertIn("4321987", self.argvs()[0], "the figure was sent: the run had a budget")
        log = svc.paths.log.read_text(encoding="utf-8")
        runs = [x for x in log.splitlines() if "trade desk: a run for" in x]
        self.assertEqual(len(runs), 1, "the run's one line")
        for figure in ("4321987", "4,321,987", "4 321 987"):
            self.assertNotIn(figure, runs[0])
            self.assertNotIn(figure, log)


class ShipAgreement(TradeCase):
    """Review T951 F-e: the ship the model shows is the ship a press sends. A new session not yet boarded,
    the closing state's last ship known: the service asks with it, and its hint carries it as "last
    flown", so the model shows it, can ask, and says what a press does (not `no_ship`)."""

    def last_ship_service(self):
        svc = self.svc()
        del svc._td_ship                              # the service's own R-S3 source, not the tests' stand-in
        svc.reader.state.ship = None                  # a new session: not boarded yet
        cls = next(c for c in ("DRAK_Golem_OX", "DRAK_Golem") if svc.reader.state.ref.ship(c, None))
        svc.board_hints["last"] = {"ship": {"v": cls}}
        svc._td_hint()
        return svc, svc.reader.state.ref.ship(cls, None)["name"]

    def test_the_hint_carries_the_ship_a_press_sends(self):
        svc, name = self.last_ship_service()
        self.assertEqual(svc._td_ship(), (name, "last flown"))
        t = svc.board_hints["trade"]
        self.assertEqual((t["ship"], t["ship_how"]), (name, "last flown"))
        st, answer = self.ask(svc)
        self.assertEqual((st, answer["started"]), (200, True))
        self.ended(svc)
        self.assertEqual(self.argvs()[0][self.argvs()[0].index("--ship") + 1], name, "the press sent that ship")
        svc.board_hints.pop("last")                   # no ship at all: the hint says so, and a press is refused
        svc._td_hint()
        self.assertEqual((svc.board_hints["trade"]["ship"], svc.board_hints["trade"]["ship_how"]), (None, None))
        self.assertEqual(self.ask(svc), (409, {"error": td.NO_SHIP_ERROR}))

    def test_the_model_reads_the_service_hint(self):
        import test_views_desk as D
        from scdash import views
        svc, name = self.last_ship_service()
        self.ref = lambda: D.Case.ref(self)           # the views tests' invented session, with no ship boarded
        ctx = D.Case.ctx(self, dict(svc.board_hints["trade"], answer=None, failed=None), ship=False, seated=False)
        d = views.cargo_view(ctx)["desk"]
        self.assertEqual((d["for"]["ship"], d["for"]["ship_how"], d["can_ask"], d["note_kind"]),
                         (name, "last flown", True, "never"))


class Pin(TradeCase):
    def asked(self, svc):
        self.ask(svc)
        self.ended(svc)
        return svc._td.answer["routes"]["obj"]["cargodeck"]["rows"][1]

    def test_p10_and_rn5_a_pin_is_a_copy_kept_across_a_restart(self):
        svc = self.svc()
        row = self.asked(svc)
        st, answer = self.pin(svc, row["key"])
        self.assertEqual((st, answer["ok"]), (200, True))
        pinned = svc.user_data["trade_pin"]
        self.assertEqual((pinned["key"], pinned["source"], pinned["legs"][0]["commodity"]), (row["key"], "cd", "Copper"))
        self.assertEqual(svc.board_hints["trade"]["pin"], pinned)
        for key in ("r" + "0" * 24, "r" + "f" * 24):
            self.assertEqual(self.pin(svc, key), (409, {"error": td.STALE_KEY_ERROR}))
        for bad in (5, "x", ["r" + "0" * 24]):
            self.assertEqual(self.pin(svc, bad)[0], 400)
        self.assertEqual(svc.user_data["trade_pin"], pinned, "a refused pin changes nothing")
        svc.close()
        svc2 = self.svc()
        self.assertEqual(svc2.user_data["trade_pin"], pinned, "a pin survives a restart")
        self.assertEqual(self.pin(svc2, None)[0], 200)
        self.assertNotIn("trade_pin", svc2.user_data)

    def test_rn4_the_turn_marks_the_steps_from_the_log(self):
        svc = self.svc()
        row = self.asked(svc)
        self.pin(svc, row["key"])
        at = td._epoch(svc.user_data["trade_pin"]["at"])
        trades = svc.reader.state.trade
        trades.append({"t": at - 5, "kind": "commodity_buy", "commodity": "Copper", "result": None})
        trades.append({"t": at + 5, "kind": "commodity_buy", "commodity": "Tin", "result": None})
        svc._td_turn()
        self.assertIsNone(svc.user_data["trade_pin"]["done"]["buy"], "before the pin, or another commodity")
        trades.append({"t": at + 9, "kind": "commodity_sell", "commodity": "Copper", "result": None})
        trades.append({"t": at + 10, "kind": "commodity_buy", "commodity": "Copper", "result": "Success"})
        svc._td_turn()
        done = svc.user_data["trade_pin"]["done"]
        self.assertEqual((td._epoch(done["buy"]), done["sell"]), (at + 10, None), "a sale before the buy marks nothing")
        trades.append({"t": at + 20, "kind": "commodity_sell", "commodity": "Copper", "result": None})
        svc._td_turn()
        self.assertEqual(td._epoch(svc.user_data["trade_pin"]["done"]["sell"]), at + 20)
        self.assertEqual(svc.board_hints["trade"]["pin"]["done"], svc.user_data["trade_pin"]["done"])


class Shape(TradeCase):
    def test_the_hint_and_the_block_shapes(self):
        svc = self.svc()
        svc._td_hint()                                # with the stand-in's ship (`svc` sets it after the first read)
        self.assertEqual(sorted(svc.board_hints["trade"]),
                         ["answer", "budget", "budget_read", "enabled", "failed", "pin", "ship", "ship_how", "since",
                          "state"])
        self.assertEqual((svc.board_hints["trade"]["ship"], svc.board_hints["trade"]["ship_how"]),
                         ("Test Hauler", "aboard"))
        self.assertEqual(self.trade_msg(svc), {"enabled": True, "state": "idle", "since": None, "last": None})
        self.assertEqual(svc._api_status(None)[1]["trade"], self.trade_msg(svc))

    def test_a_failed_run_shows_and_keeps_no_file(self):
        self.control_is({"routes:log": {"exit": 3}})
        svc = self.svc()
        self.ask(svc)
        self.ended(svc)
        self.assertEqual(svc.board_hints["trade"]["failed"]["reason"], td.NO_DATA)
        self.assertFalse(self.trade_msg(svc)["last"]["ok"])
        self.assertFalse((self.dir / "trade" / td.DESK_NAME).exists())


class OverHttp(TradeCase):
    """P2: only a CHANGE request reaches either route."""

    def test_p2_the_guard(self):
        self.inst.write_log(h.RUN_A.read_bytes())
        svc = Service(self.inst.data, self.inst.log, settings(port=self.inst.port, trade={"enabled": True}),
                      probe=Probe(False), names=lib.NAMES, clock=Clock(time.time()), trade=(STANDIN, self.dir / "trade"))
        svc._td_ship = lambda: ("Test Hauler", "aboard")
        svc._td_place = lambda: None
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
        no_token = {k: v for k, v in good.items() if k != server.TOKEN_HEADER}
        for path, body in (("/api/trade/ask", {}), ("/api/trade/pin", {"key": None})):
            for hdr in (no_token, dict(good, **{server.TOKEN_HEADER: "wrong"}), dict(good, Origin="http://evil.example")):
                self.assertEqual(h.request(svc.port, "POST", path, hdr, body)[0], 403, path)
            self.assertEqual(h.request(svc.port, "GET", path, {server.TOKEN_HEADER: svc.token,
                                                                "Sec-Fetch-Site": "same-origin"})[0], 405)
        self.assertEqual(h.request(svc.port, "POST", "/api/trade/ask", good, {"x": 1})[0], 400)
        self.assertEqual(h.request(svc.port, "POST", "/api/trade/pin", good, {"key": 5})[0], 400)
        self.assertEqual(h.request(svc.port, "POST", "/api/trade/pin", good, {"key": None, "x": 1})[0], 400)
        self.assertEqual(svc._td.runs, 0)
        st, _, out = h.request(svc.port, "POST", "/api/trade/ask", good, {})
        self.assertEqual((st, json.loads(out)["started"]), (200, True))
        svc._td.thread.join(60)


if __name__ == "__main__":
    unittest.main()
