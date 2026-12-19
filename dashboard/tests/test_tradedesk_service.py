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
from test_tradedesk import MARGINS, margin_secrets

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

    def svc(self, on=True, give=True, mode="live", ship="Test Hauler", place="Testport Gamma", system=None, **kw):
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
        svc._td_system = lambda: system                              # plan T998 M-V1's source, by hand too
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
        self.assertEqual(svc._td.runs, 3, "routes, margins (plan T998: in every run) and market")
        self.assertIn("trade desk: a run for Test Hauler, start log", svc.paths.log.read_text(encoding="utf-8"))

    def test_p3_an_ask_carries_nothing(self):
        svc = self.svc()
        for body in ({"ship": "x"}, {"key": None}, [], "x", None):
            st, _ = svc._api_trade_ask(types.SimpleNamespace(json=body))
            self.assertEqual(st, 400, body)
        self.assertEqual(svc._td.runs, 0)

    def test_mv2_no_ship_and_no_hold_starts_margins_and_market(self):
        # Plan T998 M-V2 (changed on purpose): this was a 409 "no ship known yet" that started nothing
        self.control_is(dict(GOOD, margins={"exit": 0, "out": "margins.json"}))
        svc = self.svc(ship=None)
        st, answer = self.ask(svc)
        self.assertEqual((st, answer["started"]), (200, True))
        self.ended(svc)
        self.assertEqual(self.argvs(), [["margins"] + MARGINS_TAIL, MARKET_ARGV])
        a = svc._td.answer
        self.assertEqual((a["routes"], a["sell"], a["margins"]["exit"], a["for"]["ship"]), (None, None, 0, None))

    def test_p9_the_balance_read_is_the_budget_and_never_in_status(self):
        svc = self.svc()
        svc._ro_model = {"balance": 4321987, "stale": False, "seat": "pilot"}
        svc._td_turn()
        self.assertEqual(svc.board_hints["trade"]["budget"], 4321987)
        self.ask(svc)
        self.ended(svc)
        self.assertIn("4321987", self.argvs()[0])
        # Plan T1000 T1: the balance goes to the reader only as --local-budget, which it keeps on this PC; never
        # as --budget, which the reader would send to SC CargoDeck.
        argv = self.argvs()[0]
        self.assertEqual(argv[argv.index("--local-budget") + 1], "4321987")
        self.assertTrue(all("--budget" not in a for a in self.argvs()), self.argvs())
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
        self.assertNotIn("--local-budget", self.argvs()[0])
        self.assertIsNone(svc.board_hints["trade"]["answer"]["for"]["budget"])

    def test_t1000_a_press_with_a_balance_fills_the_page_desk(self):
        import test_views_desk as D
        from scdash import views
        svc = self.svc()
        svc._ro_model = {"balance": 1234567, "stale": False, "seat": "pilot"}
        svc._td_turn()
        self.ask(svc)
        self.ended(svc)
        self.ref = lambda: D.Case.ref(self)           # the views tests' invented session
        d = views.cargo_view(D.Case.ctx(self, svc.board_hints["trade"]))["desk"]
        self.assertEqual((d["state"], d["source"]["kind"], d["for"]["budget"]), ("ok", "cd", "1,234,567"))
        self.assertIsNotNone(d["best"])
        self.assertTrue(d["own"]["rows"])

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
        st, again = self.ask(svc)                     # plan T998 M-V2 (changed on purpose): no 409 for no ship
        self.assertEqual((st, again["started"]), (200, False), "refused only by the 30 s gap")

    def test_the_model_reads_the_service_hint(self):
        import test_views_desk as D
        from scdash import views
        svc, name = self.last_ship_service()
        self.ref = lambda: D.Case.ref(self)           # the views tests' invented session, with no ship boarded
        ctx = D.Case.ctx(self, dict(svc.board_hints["trade"], answer=None, failed=None), ship=False, seated=False)
        d = views.cargo_view(ctx)["desk"]
        self.assertEqual((d["for"]["ship"], d["for"]["ship_how"], d["can_ask"], d["note_kind"]),
                         (name, "last flown", True, "never"))

    def test_t997_on_foot_mid_session_the_last_flown_ship_stays(self):
        """T997 (Dec 18, on foot at a station before boarding, the button disabled): a build that draws a
        live balance clears `board_hints["last"]` for the page (plan T539 §5.8, kept), and the desk still
        sends the closing state's last ship, "last flown" (plan T964 H-V9 step 4), so `can_ask` stays true
        and a press runs; with the recorder's switch off there is no closing state, and no ship."""
        import test_views_desk as D
        from scdash import views
        svc, name = self.last_ship_service()
        svc.game_running = True
        svc._last_after_build({"readouts": {"balance": 1}, "view": {"rule": "else"}})
        self.assertIsNone(svc.board_hints["last"], "the page's rule stands: no old figure mid-session")
        self.assertEqual(svc._td_ship(), (name, "last flown"))
        svc._td_hint()
        t = svc.board_hints["trade"]
        self.assertEqual((t["ship"], t["ship_how"]), (name, "last flown"))
        self.ref = lambda: D.Case.ref(self)
        ctx = D.Case.ctx(self, dict(t, answer=None, failed=None), ship=False, seated=False)
        self.assertTrue(views.cargo_view(ctx)["desk"]["can_ask"], "the page's Ask button is enabled")
        st, answer = self.ask(svc)
        self.assertEqual((st, answer["started"]), (200, True))
        self.ended(svc)
        self.assertEqual(self.argvs()[0][self.argvs()[0].index("--ship") + 1], name, "the press sent that ship")
        svc._rec_on = False                           # the recorder's switch off: the hint and the copy go
        svc._last_turn()
        self.assertEqual(svc._td_ship(), (None, None))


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
                         ["answer", "budget", "budget_read", "enabled", "failed", "hold", "pin", "ship", "ship_how",
                          "since", "state", "system"])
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
        for path, body in (("/api/trade/ask", {}), ("/api/trade/pin", {"key": None}),
                           ("/api/trade/gone", {"lot": "h" + "0" * 24, "gone": True})):    # plan T964 P6
            for hdr in (no_token, dict(good, **{server.TOKEN_HEADER: "wrong"}), dict(good, Origin="http://evil.example")):
                self.assertEqual(h.request(svc.port, "POST", path, hdr, body)[0], 403, path)
            self.assertEqual(h.request(svc.port, "GET", path, {server.TOKEN_HEADER: svc.token,
                                                                "Sec-Fetch-Site": "same-origin"})[0], 405)
        self.assertEqual(h.request(svc.port, "POST", "/api/trade/ask", good, {"x": 1})[0], 400)
        self.assertEqual(h.request(svc.port, "POST", "/api/trade/pin", good, {"key": 5})[0], 400)
        self.assertEqual(h.request(svc.port, "POST", "/api/trade/pin", good, {"key": None, "x": 1})[0], 400)
        self.assertEqual(h.request(svc.port, "POST", "/api/trade/gone", good, {"lot": 5, "gone": True})[0], 400)
        self.assertEqual(h.request(svc.port, "POST", "/api/trade/gone", good, {"lot": "h" + "0" * 24,
                                                                               "gone": True})[0], 409)
        self.assertEqual(svc._td.runs, 0)
        st, _, out = h.request(svc.port, "POST", "/api/trade/ask", good, {})
        self.assertEqual((st, json.loads(out)["started"]), (200, True))
        svc._td.thread.join(60)


# ------------------------------------------------------------------------------- plan T964 stage SW3

GOOD3 = dict(GOOD, sell={"exit": 0, "out": "sell.json"})
SELL = json.loads((HERE / "tradedesk_fixture" / "sell.json").read_text(encoding="utf-8"))
SELL_TAIL = ["--auto-load", "--stations-only", "--systems", "all", "--top", "6", "--json"]
MARKET_ARGV = ["market", "--auto-load", "--stations-only", "--systems", "all", "--top", "12", "--json", "--offline"]
MARGINS_TAIL = ["--sort", "scu", "--auto-load", "--stations-only", "--top", "3", "--json"]   # plan T998 M-V3


class MarginsService(TradeCase):
    """Plan T998 stage MG2 in the service: the system a press sends (M-V1) and a press with no ship (M-V2)."""

    def test_mv1_the_system_of_the_logs_newest_place(self):
        from scdash.names import LocationNames
        svc = self.svc()
        del svc._td_system                            # the service's own method, not the test's stand-in
        state = svc.reader.state
        state.names = LocationNames({"LOC_T": {"name": "Teststation Alpha", "system": "Pyro"},
                                     "LOC_U": {"name": "Teststation Beta", "system": 'Py"ro'},
                                     "LOC_V": {"name": "Teststation Gamma"}})
        state.location = {"code": "LOC_T", "left": 1797523200.0}
        self.assertEqual(svc._td_system(), "Pyro", "a place left still gives its system")
        for code in ("LOC_U", "LOC_V", "LOC_NONE", None, "", 5):
            state.location = {"code": code, "left": None}
            self.assertIsNone(svc._td_system(), repr(code))
        state.location = None
        self.assertIsNone(svc._td_system())
        state.location = {"code": "LOC_T", "left": None}
        svc._td_hint()
        self.assertEqual(svc.board_hints["trade"]["system"], "Pyro")

    def test_mv1_mv7_a_press_sends_the_system_and_the_log_says_no_figure(self):
        self.control_is(dict(GOOD, **{"margins:system": {"exit": 0, "out": "margins.json"}}))
        svc = self.svc(system="Pyro")
        st, answer = self.ask(svc)
        self.assertEqual((st, answer["started"]), (200, True))
        self.ended(svc)
        self.assertEqual([a for a in self.argvs() if a[0] == "margins"], [["margins", "--system", "Pyro"] + MARGINS_TAIL])
        self.assertEqual((svc._td.answer["for"]["system"], self.trade_msg(svc)["last"]["system"]), ("Pyro", "Pyro"))
        self.assertEqual(svc.board_hints["trade"]["answer"]["margins"]["exit"], 0)
        log = svc.paths.log.read_text(encoding="utf-8")
        self.assertIn("margins exit 0, system Pyro", log)
        secrets = margin_secrets(MARGINS)             # M-V7, read from the stand-in's answer file (M-V8)
        self.assertGreater(len(secrets), 8)
        desk = "\n".join(x.split(" ", 2)[-1] for x in log.splitlines() if "trade desk" in x)     # its own lines, no time stamp or file id
        self.assertIn("margins exit 0, system Pyro", desk)
        for secret in secrets:
            self.assertNotIn(secret, desk + json.dumps(self.trade_msg(svc)))

    def test_mv2_every_other_refusal_stays(self):
        svc = self.svc(on=False, ship=None)
        self.assertEqual(self.ask(svc)[0], 503)
        svc = self.svc(give=None, ship=None)
        self.assertEqual(self.ask(svc)[0], 503)


class HoldCase(TradeCase):
    def buy(self, svc, t, res="res-beryl", name="Beryl", scu=62.0, per=15000.0, q="6200"):
        """An invented counted kiosk buy in the state's trade rows (the shape `hold._buy` reads)."""
        svc.reader.state.trade.append({"t": t, "kind": "commodity_buy", "result": None, "item": res, "commodity": name,
                                       "scu": scu, "price": scu * per, "per_scu": per, "quantity": q,
                                       "shop": "Testport Alpha", "auto": True, "ship": None})

    def lots(self, svc):
        return [(x["commodity"], x["left"]) for x in svc.board_hints["trade"]["hold"]["lots"]]

    def own_ship(self, svc):
        """The service's own H-V9 chain, not the tests' stand-in; nothing aboard, no kiosk, no closing state."""
        del svc._td_ship
        st = svc.reader.state
        st.ship, st.kiosk = None, {"ship": None, "ship_t": None, "items": []}
        svc.board_hints.pop("last", None)
        cls = [c for c in ("DRAK_Golem_OX", "DRAK_Golem", "MISC_Prospector") if st.ref.ship(c, None)]
        return st, [(c, st.ref.ship(c, None)["name"]) for c in cls]

    def gone(self, svc, lot, value=True):
        return svc._api_trade_gone(types.SimpleNamespace(json={"lot": lot, "gone": value}))


class Hold(HoldCase):
    def test_hv1_the_hold_is_in_the_hint_and_moves_the_version(self):
        svc = self.svc()
        self.assertEqual(svc.board_hints["trade"]["hold"]["lots"], [])
        v = svc._td_version
        self.buy(svc, svc.clock.now() - 60)
        svc._td_turn()
        self.assertEqual(self.lots(svc), [("Beryl", 62.0)])
        self.assertGreater(svc._td_version, v, "a buy read moves the hint's count")
        v = svc._td_version
        svc._td_turn()
        self.assertEqual(svc._td_version, v, "nothing new: the count stays")

    def test_hv1_a_fault_of_the_hold_costs_the_hold_only(self):
        svc = self.svc()
        self.buy(svc, svc.clock.now() - 60)
        with mock.patch.object(service.holdlib, "build", side_effect=RuntimeError("boom")):
            svc._td_turn()
        t = svc.board_hints["trade"]
        self.assertIsNone(t["hold"])
        self.assertEqual((t["enabled"], t["ship"], t["state"]), (True, "Test Hauler", "idle"), "the rest of the hint")
        svc._td_turn()
        self.assertEqual(self.lots(svc), [("Beryl", 62.0)], "the next turn has it again")

    def test_done_when_3_an_ask_with_one_open_lot(self):
        self.control_is(GOOD3)
        svc = self.svc()
        self.buy(svc, svc.clock.now() - 60)
        svc._td_turn()
        st, answer = self.ask(svc)
        self.assertEqual((st, answer["started"]), (200, True))
        self.ended(svc)
        on_disk = json.loads((self.dir / "trade" / td.DESK_NAME).read_text(encoding="utf-8"))
        self.assertEqual(on_disk["for"]["holds"], [{"resource": "res-beryl", "commodity": "Beryl", "scu": 62.0}])
        self.assertEqual(on_disk["sell"]["obj"], json.loads(json.dumps(td.trim_sell(SELL))))
        self.assertEqual(svc.board_hints["trade"]["answer"]["for"]["holds"], on_disk["for"]["holds"])
        self.assertEqual([a[0] for a in self.argvs()], ["routes", "sell", "margins", "market"])
        self.assertEqual(self.argvs()[1], ["sell", "--ship", "Test Hauler", "--from", "Testport Gamma", "--hold",
                                           "Beryl=62"] + SELL_TAIL)
        last = self.trade_msg(svc)["last"]
        self.assertEqual((last["sell_exit"], last["groups"], last["ship_how"], last["children"]),
                         (0, 1, "aboard", ["routes", "sell", "margins", "market"]))
        log = svc.paths.log.read_text(encoding="utf-8")
        line = next(x for x in log.splitlines() if "trade desk: a run for" in x).split(" INFO ", 1)[1]   # no time stamp: its digits may hold a 62
        self.assertIn("ship aboard, 1 group(s), children routes+sell+margins+market, sell exit 0", line)
        for secret in ("Beryl", "62", "15000", "930000"):
            self.assertNotIn(secret, line)
            self.assertNotIn(secret, json.dumps(self.trade_msg(svc)))

    def test_hv2_the_three_largest_groups_by_what_was_paid(self):
        self.control_is(GOOD3)
        svc = self.svc()
        now = svc.clock.now()
        for i, (name, scu, per) in enumerate((("Tin", 10.0, 100.0), ("Gold", 5.0, 9000.0), ("Iron", 50.0, 500.0),
                                              ("Beryl", 62.0, 15000.0))):
            self.buy(svc, now - 300 + i, res="res-" + name.lower(), name=name, scu=scu, per=per, q=str(i))
        svc._td_turn()
        self.ask(svc)
        self.ended(svc)
        self.assertEqual(self.argvs()[1][5:11], ["--hold", "Beryl=62", "--hold", "Gold=5", "--hold", "Iron=50"])


class ShipChain(HoldCase):
    """Plan T964 H-V8, P17: the ship a press sends when the user is not aboard, the built lists compared whole."""

    def test_p17_a_after_a_kiosks_ship_line(self):
        svc = self.svc()
        st, ships = self.own_ship(svc)
        (cls, name), (other, _) = ships[0], ships[1]
        st.vehicles["900"] = {"class": cls}
        svc.board_hints["last"] = {"ship": {"v": other}}
        st.kiosk = {"ship": "900", "ship_t": svc.clock.now() - 60, "items": []}
        self.assertEqual(svc._td_ship(), (name, "on the kiosk"))
        self.buy(svc, svc.clock.now() - 30)
        svc._td_turn()
        self.assertEqual((svc.board_hints["trade"]["ship"], svc.board_hints["trade"]["ship_how"]), (name, "on the kiosk"))
        self.control_is(dict(GOOD3, **{"routes:log": dict(GOOD["routes:log"])}))
        self.ask(svc)
        self.ended(svc)
        self.assertEqual(self.argvs()[1], ["sell", "--ship", name, "--from", "Testport Gamma", "--hold", "Beryl=62"]
                         + SELL_TAIL)
        self.assertEqual(svc._td.answer["for"]["ship_how"], "on the kiosk")
        st.kiosk["ship_t"] = svc.clock.now() - 16 * 60
        self.assertNotEqual(svc._td_ship()[1], "on the kiosk", "past 15 minutes the kiosk's ship no longer counts")

    def test_p17_b_after_leaving_a_ship_with_the_closing_state_naming_another(self):
        svc = self.svc()
        st, ships = self.own_ship(svc)
        (cls, name), (other, other_name) = ships[0], ships[1]
        svc.board_hints["last"] = {"ship": {"v": other}}
        self.assertEqual(svc._td_ship(), (other_name, "last flown"))
        st.ship = {"name": name, "vehicle_id": "901", "class": cls, "aboard": False, "seated": False, "t": 1.0,
                   "own": True}
        self.assertEqual(svc._td_ship(), (name, "last aboard"))
        self.buy(svc, svc.clock.now() - 30)
        svc._td_turn()
        self.ask(svc)
        self.ended(svc)
        self.assertEqual(self.argvs()[0][:4], ["routes", "--ship", name, "--from"])
        self.assertEqual(self.argvs()[1], ["sell", "--ship", name, "--from", "Testport Gamma", "--hold", "Beryl=62"]
                         + SELL_TAIL)

    def test_p17_c_no_ship_anywhere_and_one_open_lot(self):
        self.control_is(GOOD3)
        svc = self.svc()
        self.own_ship(svc)
        self.assertEqual(svc._td_ship(), (None, None))
        # plan T998 M-V2 (changed on purpose): no ship and no load was a 409; now margins alone, which answers
        # nothing here (the control has no margins), so the run fails and nothing is written
        st, first = self.ask(svc)
        self.assertEqual((st, first["started"]), (200, True))
        self.ended(svc)
        self.assertEqual((self.argvs(), svc._td.failed["reason"]), ([["margins"] + MARGINS_TAIL], td.FAILED % 2))
        svc._td._ended = None                         # the 30 s gap aside
        self.argv_log.unlink()
        self.buy(svc, svc.clock.now() - 30)
        svc._td_turn()
        st, answer = self.ask(svc)
        self.assertEqual((st, answer["started"]), (200, True))
        self.ended(svc)
        self.assertEqual(self.argvs(), [["sell", "--from", "Testport Gamma", "--hold", "Beryl=62"] + SELL_TAIL,
                                        ["margins"] + MARGINS_TAIL, MARKET_ARGV])
        a = svc._td.answer
        self.assertEqual((a["routes"], a["for"]["ship"], a["for"]["ship_how"]), (None, None, None))
        self.assertEqual(self.trade_msg(svc)["last"]["ship_how"], "none")
        self.assertIn("ship none, 1 group(s), children sell+margins+market", svc.paths.log.read_text(encoding="utf-8"))


class Gone(HoldCase):
    def setup_lots(self, svc):
        now = 1797523200.0                              # fixed: the same log's rows after a restart (invented)
        self.buy(svc, now - 300, scu=31.0, q="1")
        self.buy(svc, now - 200, scu=31.0, q="2")
        self.buy(svc, now - 100, res="res-tin", name="Tin", scu=5.0, per=100.0, q="3")
        svc._td_turn()
        return {x["commodity"] + str(x["scu"]) + str(x["t"]): x["id"] for x in svc.board_hints["trade"]["hold"]["lots"]}

    def test_hv6_gone_and_its_undo_across_a_restart(self):
        svc = self.svc()
        ids = list(self.setup_lots(svc).values())
        beryl = [x["id"] for x in svc.board_hints["trade"]["hold"]["lots"] if x["commodity"] == "Beryl"]
        v = svc._td_version
        st, answer = self.gone(svc, beryl[0])
        self.assertEqual((st, answer["ok"]), (200, True))
        self.assertIn("view", answer)
        self.assertEqual(sorted(svc.user_data["trade_gone"]), sorted(beryl), "the whole group of the resource")
        self.assertEqual(self.lots(svc), [("Tin", 5.0)])
        self.assertEqual(sorted(x["id"] for x in svc.board_hints["trade"]["hold"]["gone"]), sorted(beryl))
        self.assertGreater(svc._td_version, v)
        svc.close()
        svc2 = self.svc()
        self.assertEqual(sorted(svc2.user_data["trade_gone"]), sorted(beryl), "kept across a restart")
        self.setup_lots(svc2)                           # the same log's rows again
        self.assertEqual(self.lots(svc2), [("Tin", 5.0)])
        st, _ = self.gone(svc2, beryl[1], False)
        self.assertEqual(st, 200)
        self.assertNotIn("trade_gone", svc2.user_data, "the group's ids all out")
        self.assertEqual(sorted(self.lots(svc2)), [("Beryl", 31.0), ("Beryl", 31.0), ("Tin", 5.0)])
        self.assertEqual(len(ids), 3)

    def test_p6_what_is_refused_changes_nothing(self):
        svc = self.svc()
        lots = self.setup_lots(svc)
        tin = next(v for k, v in lots.items() if k.startswith("Tin"))
        for body in ({"lot": 5, "gone": True}, {"lot": tin}, {"lot": tin, "gone": True, "x": 1}, {"lot": tin, "gone": "yes"},
                     {"lot": "H" + tin[1:], "gone": True}, {"lot": tin + "0", "gone": True}, [], None):
            self.assertEqual(svc._api_trade_gone(types.SimpleNamespace(json=body))[0], 400, body)
        self.assertEqual(self.gone(svc, "h" + "0" * 24), (409, {"error": td.GONE_ERROR}), "no lot has that id")
        self.assertEqual(self.gone(svc, tin, False), (409, {"error": td.GONE_ERROR}), "not taken off")
        self.assertNotIn("trade_gone", svc.user_data)
        self.assertEqual(len(self.lots(svc)), 3)
        self.assertEqual(self.gone(self.svc(on=False), tin), (503, {"error": td.OFF_ERROR}))
        self.assertEqual(self.gone(self.svc(mode="replay"), tin), (409, {"error": td.REPLAY_ERROR}))

    def test_a_damaged_trade_gone_is_cleaned(self):
        self.assertEqual(service.trade_gone_of({"trade_gone": ["h" + "a" * 24, "x", 5, "h" + "a" * 24,
                                                               "h" + "b" * 24]}), ["h" + "a" * 24, "h" + "b" * 24])
        ids = ["h%024x" % i for i in range(40)]
        self.assertEqual(service.trade_gone_of({"trade_gone": ids}), ids[-30:])
        for bad in (None, {"trade_gone": "x"}, {"trade_gone": {"a": 1}}):
            self.assertEqual(service.trade_gone_of(bad), [])
        self.assertEqual(service.apply_user_op({"trade_gone": ["h" + "a" * 24]}, ("trade_gone", [])), {})


class SellPinService(HoldCase):
    def test_hn2_a_sell_row_pinned_and_its_sell_step_marked_by_a_later_sale(self):
        self.control_is(GOOD3)
        svc = self.svc()
        t_buy = svc.clock.now() - 600
        self.buy(svc, t_buy)
        svc._td_turn()
        self.ask(svc)
        self.ended(svc)
        row = svc._td.answer["sell"]["obj"]["holds"][0]["cargodeck"]["rows"][0]
        st, _ = self.pin(svc, row["key"])
        self.assertEqual(st, 200)
        pin = svc.user_data["trade_pin"]
        self.assertEqual((pin["source"], pin["legs"][0]["load"]), ("sell", 62.0))
        self.assertEqual(td._epoch(pin["done"]["buy"]), int(t_buy), "the buy step is done from the start")
        self.assertIsNone(pin["done"]["sell"])
        svc.reader.state.trade.append({"t": svc.clock.now() + 5, "kind": "commodity_sell", "result": None,
                                       "item": "res-beryl", "commodity": "Beryl", "scu": 62.0, "boxes_scu": 62.0})
        svc._td_turn()
        self.assertIsNotNone(svc.user_data["trade_pin"]["done"]["sell"], "the next counted sale marks the sell step")
        self.assertEqual(svc.board_hints["trade"]["hold"]["lots"], [], "and the sale ends the lot")
        route = svc._td.answer["routes"]["obj"]["cargodeck"]["rows"][0]
        self.assertEqual(self.pin(svc, route["key"])[0], 200)
        self.assertEqual(svc.user_data["trade_pin"]["source"], "cd", "one pin at a time: a route pin replaces it")


if __name__ == "__main__":
    unittest.main()
