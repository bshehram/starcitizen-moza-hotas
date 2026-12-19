"""Plan T943 stage TD3: the trade desk's model (R-M1 to R-M7, R-N3, R-N6).

Cargo's `desk` and `run`, Travel's `run_there` and the view rule `trade_pin`, from a `hints["trade"]` built
here by hand in the shape TD2's service fills (plan T943 section 6, with the lead's Q3 change: the budget of a
press is the live balance, `answer["for"]["budget"]` with its `budget_read`). Every answer is invented, as are
its figures; the place names are the plan's own examples. One test for each row of plan section 4.6, the
examples of R-M1, R-M2, R-M3, R-M5 and R-M6 key for key, property P11, the ages after 20 minutes (R-M4), a
circuit as an own row and as a pinned run of four steps, and the longest values of the Designer's brief.

That a context without the hint gives Cargo and Travel as `main` does (R-M7) is shown three ways: here
(`desk`, `run` and `run_there` null, the rest equal to a build with the desk off and a pin and an answer in
hand), by `test_views_cargo.OneContractTest.test_every_old_key_is_mains` (one model against `main`'s, the
new keys taken out), and by `test_views_tracker`'s digests over every sample (`views_baseline.TD3_*_PATHS`).

Run: `python -m unittest test_views_desk` from `dashboard/tests`.
"""
import copy
import itertools
import json
import unittest
from unittest import mock

import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_views_trade as TV
import test_view_rules as VR
from scdash import board, rules, views
from scdash import events as E
from scdash import picks as pickslib
from scdash.names import LocationNames
from scdash.state import State
from scdash.words import parse_time

TZ = TV.TZ


def _place(name, short, place, system="Stanton"):
    return {"name": name, "short": short, "kind": "station", "place": place, "body": "Exampleton", "system": system}


NAMES = {"EX_AREA18": _place("Area18", "A18", "area18"), "EX_EVERUS": _place("Everus Harbor", "EVH", "everus"),
         "EX_TRESSLER": _place("Port Tressler", "PTR", "tressler"), "EX_LEVSKI": _place("Levski", "LEV", "levski", "Nyx")}
ASKED = "2026-12-17T07:01:10-08:00"
ASKED_T = parse_time(ASKED)
NOW = ASKED_T + 180                                  # "3 min ago"
NEVER = "A press asks UEX, sc-trade.tools and SC CargoDeck for this ship's routes; it goes online."   # ruling G3
KEY1 = "r5f0c2a9b7d3e4f6a8b9c0d1e"                   # R-M2's example key, 24 digits as R-N1 says (the plan's has 23)
BALANCE = 3100000


def key(n):
    return "r%024x" % n


def utc(t):
    from scdash.words import iso
    return iso(t)


def end(name, price, source, match_src, age_h, system="Stanton"):
    return {"name": name, "system": system, "price": price, "source": source, "auto_load": True,
            "terminal": None, "ours": None, "match": {"src": match_src, "age_h": age_h} if match_src else None}


def cd_row(rank, **kw):
    r = {"rank": rank, "commodity": "Tin", "load": 64, "net_profit": 153660, "fees": 4240, "fuel": 2100,
         "minutes": 8.0, "profit_per_hour": 1152450, "distance_gm": 30, "jump": False, "start_minutes": 12,
         "buy": end("Everus Harbor", 10000, "UEX", "UEX", 48.2),
         "sell": end("Port Tressler", 12500, "Player Scan", "CD", 0.62),
         "check": {"verdict": "ok", "detail": None, "notes": ["one scan"]}, "key": KEY1 if rank == 1 else key(rank)}
    r.update(kw)
    return r


def own_end(terminal, price, age_min, src="UEX", system="Stanton"):
    t = NOW - age_min * 60
    return {"terminal": terminal, "system": system, "price": price, "qty": 500, "ts_utc": utc(t),
            "age_h": round((ASKED_T - t) / 3600, 2), "age_mark": "fresh", "src": src, "flags": []}


def own_leg(commodity="Gold", buy=("Area18 / TDD", 6000, 90), sell=("Everus Harbor", 6900, 300), load=64, jumps=0):
    return {"commodity": commodity, "buy": own_end(*buy), "sell": own_end(*sell), "load": load,
            "profit": load * (sell[1] - buy[1]), "jumps": jumps, "minutes": 9.0, "flags": [], "auto_load": [True, True]}


def own_row(i, legs=None, kind="leg", start=3.2):
    legs = legs or [own_leg()]
    return {"kind": kind, "legs": legs, "profit": sum(x["profit"] for x in legs), "minutes": 9.0,
            "profit_per_hour": 384000, "start_minutes": start, "flags": ["one scan"], "key": key(100 + i)}


def market_row(i, **kw):
    r = {"rank": i + 1, "commodity": "Diamond", "terminal": "Area18 / TDD", "place": "Area18", "system": "Stanton",
         "price": 9200.0, "src": "UEX", "ts_utc": utc(NOW - 40 * 60), "age_h": 0.62, "age_mark": "fresh", "flags": [],
         "average": 8178.0, "average_src": "UEX", "change_pct": 12.5, "auto_load": True}
    r.update(kw)
    return r


def answer(cd=None, own=None, market=None, cd_state="ok", best=1, start_how="log", exit_=0, market_exit=0,
           warnings=(), budget=3104220, ship="Drake Golem OX", place="Area18"):
    cd = [cd_row(i + 1) for i in range(10)] if cd is None else cd
    own = [own_row(i) for i in range(10)] if own is None else own
    market = [market_row(i) for i in range(12)] if market is None else market
    cdk = {"state": cd_state, "reason": None if cd_state == "ok" else "network", "asked_utc": "2026-12-17T15:01:10Z",
           "age_min": 0, "patch": "4.10.3", "updated_utc": "2026-12-17T14:57:00Z", "note": None, "outside_systems": 0,
           "best_confirmed": best if cd_state == "ok" else None, "rows": cd if cd_state == "ok" else []}
    start = {"place": "stanton/area18", "name": "Area18", "system": "Stanton", "how": start_how} if start_how else None
    return {"schema": 1, "asked": ASKED, "took_s": 3.0, "requests": 3,
            "for": {"ship": ship, "place": place if start_how else None, "start_how": start_how, "budget": budget,
                    "budget_read": "2026-12-17T07:00:40-08:00" if budget else None},
            "routes": {"exit": exit_, "obj": {"generated_utc": "2026-12-17T15:01:12Z", "warnings": list(warnings),
                                              "ship": {"name": ship, "cargo_scu": 64, "cargo_how": "table"},
                                              "start": start, "rows": own, "cargodeck": cdk}},
            "market": {"exit": market_exit, "obj": {"generated_utc": "2026-12-17T15:01:13Z", "rows": market,
                                                    "totals": {}, "left_out": {}, "warnings": []}}}


def pin_of(row=None, at="2026-12-17T07:03:00-08:00", done=None):
    """The `trade_pin` TD2 copies from a CargoDeck row (T946's shape): the ends' CargoDeck words, `ts` null."""
    r = row or cd_row(1)

    def e(x):
        return {"place": x["name"], "system": x["system"], "terminal": x.get("terminal"), "price": x["price"],
                "ts": None, "src": x["source"]}
    return {"key": r["key"], "at": at, "source": "cd", "asked": ASKED,
            "legs": [{"commodity": r["commodity"], "load": r["load"], "buy": e(r["buy"]), "sell": e(r["sell"])}],
            "done": done or {"buy": None, "sell": None}, "check": r["check"], "cost": r["load"] * r["buy"]["price"],
            "net": r["net_profit"], "minutes": r["minutes"], "per_hour": r["profit_per_hour"]}


def own_pin(row, done=None):
    def e(x):
        return {"place": x["terminal"], "system": x["system"], "terminal": None, "price": x["price"],
                "ts": x["ts_utc"], "src": x["src"]}
    return {"key": row["key"], "at": "2026-12-17T07:03:00-08:00", "source": "own", "asked": ASKED,
            "legs": [{"commodity": x["commodity"], "load": x["load"], "buy": e(x["buy"]), "sell": e(x["sell"])}
                     for x in row["legs"]],
            "done": done or {"buy": None, "sell": None, "buy2": None, "sell2": None}, "check": None,
            "cost": sum(x["load"] * x["buy"]["price"] for x in row["legs"]), "net": row["profit"],
            "minutes": row["minutes"], "per_hour": row["profit_per_hour"]}


def hint(ans="default", state="idle", since=None, failed=None, pin=None, enabled=True):
    return {"enabled": enabled, "state": state, "since": since, "answer": answer() if ans == "default" else ans,
            "failed": failed, "pin": pin, "budget": 3104220, "budget_read": "2026-12-17T07:00:40-08:00"}


class Desk(VR.Play):
    """An invented session over this file's places: in the game world, docked where asked, in the Golem OX."""

    def __init__(self, ref, at="EX_AREA18", ship=True):
        self.st = State(LocationNames(NAMES), ref)
        self.t = VR.T0
        self.off = itertools.count(1)
        self.ev(E.SessionStart, name="Build(1) 30 Nov 26 (08 00 00)", build="1", local=None)
        self.ev(E.Login, handle="Pilot_Example")
        self.enter()
        if ship:
            self.board("Drake Golem OX")
        if at:
            self.dock(at)


class Case(TV.Case):
    def ctx(self, trade=None, at="EX_AREA18", ship=True, seated=True, balance=BALANCE, now=NOW, game=True):
        p = Desk(self.ref(), at, ship)
        readouts = {"stale": False, "balance": balance} if balance is not None else None
        f = rules.Facts(p.st, None, game, readouts, TZ, None, None, trade)
        ctx = views.Ctx(p.st, None, f, now, TZ)
        ctx.picks = pickslib.block(ctx, {}, None)
        f.ship_info = {"name": "Drake Golem OX", "cargo_scu": 64} if ship else None
        f.seated = seated
        ctx.trade = trade
        return ctx

    def desk(self, trade=None, **kw):
        return views.cargo_view(self.ctx(hint() if trade is None else trade, **kw))["desk"]

    def pinned(self, trade, **kw):
        return views.cargo_view(self.ctx(trade, **kw))["run"]


# ---------------------------------------------------------------------------- the examples, key for key

R_M2 = {"key": KEY1, "rank": 1, "commodity": "Tin", "load": "64 SCU",
        "buy": {"place": "Everus Harbor", "system": "Stanton", "price": "10,000", "age": "2d", "src": "UEX", "here": False},
        "sell": {"place": "Port Tressler", "system": "Stanton", "price": "12,500", "age": "40m", "src": "scan", "here": False},
        "cost": "640,000", "over_balance": False, "net": "153,660", "net_how": "CargoDeck's, after its fees and fuel",
        "minutes": "8 min", "per_hour": "1,152,450", "start": "+12 min", "jump": False,
        "check": {"verdict": "ok", "tone": None, "detail": None, "notes": ["one scan"]}, "pinned": False}
R_M3 = {"commodity": "Diamond", "price": "9,200", "change": "+12.5 %", "dir": "up", "place": "Area18",
        "system": "Stanton", "age": "40m", "src": "UEX", "flags": []}


class ExamplesTest(Case):
    def test_r_m1(self):
        d = self.desk()
        self.assertEqual(d["state"], "ok")
        self.assertEqual({k: d[k] for k in ("can_ask", "ask_word", "asked", "busy", "mismatch", "note", "note_kind",
                                            "note_tone", "source", "best_note", "more")},
                         {"can_ask": True, "ask_word": "Ask again",
                          "asked": {"text": "Asked 7:01 AM", "age": "3 min ago", "stale": False}, "busy": None,
                          "mismatch": None, "note": None, "note_kind": None, "note_tone": None,
                          "source": {"kind": "cd", "text": "CargoDeck's ranking, checked",
                                     "sub": "patch 4.10.3 · its data of 6:57 AM"},
                          "best_note": None, "more": 5})
        # The lead's Q3: the budget used is the balance at the press, and when it was read.
        self.assertEqual(d["for"], {"ship": "Drake Golem OX", "ship_how": None, "hold": "64 SCU", "from": "Area18",
                                    "from_how": None, "budget": "3,104,220", "budget_read": "balance read 7:00 AM",
                                    "rule": "auto-load at both ends"})
        self.assertEqual(d["best"], R_M2)
        self.assertEqual(len(d["rows"]), 4)
        self.assertEqual({k: d["own"][k] for k in ("title", "sub", "more", "empty")},
                         {"title": "From Area18, by the reader", "sub": "minutes assumed, no fee or fuel counted",
                          "more": 7, "empty": None})
        self.assertEqual(set(d["own"]), {"title", "sub", "rows", "more", "empty"})
        self.assertEqual(len(d["own"]["rows"]), 3)
        self.assertEqual({k: d["market"][k] for k in ("sub", "more", "empty")},
                         {"sub": "Sell price against UEX's average", "more": 6, "empty": None})
        self.assertEqual(len(d["market"]["rows"]), 6)
        self.assertEqual(set(d), {"state", "can_ask", "ask_word", "asked", "busy", "for", "mismatch", "note",
                                  "note_kind", "note_tone", "source",
                                  "best", "best_note", "rows", "more", "own", "market"})

    def test_r_m2(self):
        self.assertEqual(self.desk()["best"], R_M2)

    def test_r_m2_an_own_row(self):
        r = self.desk()["own"]["rows"][0]
        self.assertEqual(r, {"key": key(100), "rank": 1, "commodity": "Gold", "load": "64 SCU",
                             "buy": {"place": "Area18 / TDD", "system": "Stanton", "price": "6,000", "age": "1h",
                                     "src": "UEX", "here": True},
                             "sell": {"place": "Everus Harbor", "system": "Stanton", "price": "6,900", "age": "5h",
                                      "src": "UEX", "here": False},
                             "cost": "384,000", "over_balance": False, "net": "57,600",
                             "net_how": "the reader's, minutes assumed", "minutes": "9 min", "per_hour": "384,000",
                             "start": "+3 min", "jump": False, "check": None, "flags": ["one scan"], "legs": None,
                             "pinned": False})

    def test_r_m3(self):
        self.assertEqual(self.desk()["market"]["rows"][0], R_M3)
        down = self.desk(hint(answer(market=[market_row(0, change_pct=-21.0, src="CD")])))["market"]["rows"][0]
        self.assertEqual((down["change"], down["dir"], down["src"]), ("-21.0 %", "down", "scan"))

    def test_r_m5(self):
        run = self.pinned(hint(pin=pin_of()), at="EX_EVERUS")
        self.assertEqual(run, {
            "title": "Tin, Everus Harbor to Port Tressler", "pinned": "Pinned 7:03 AM", "source": "CargoDeck's row, checked",
            "steps": [{"what": "buy", "state": "now", "text": "Buy 64 SCU Tin", "place": "Everus Harbor",
                       "system": "Stanton", "price": "10,000", "age": "2d", "src": "UEX", "here": True, "done": None},
                      {"what": "sell", "state": "open", "text": "Sell 64 SCU Tin", "place": "Port Tressler",
                       "system": "Stanton", "price": "12,500", "age": "40m", "src": "scan", "here": False, "done": None}],
            "cost": "640,000", "over_balance": False, "net": "153,660", "net_how": "CargoDeck's, after its fees and fuel",
            "check": {"verdict": "ok", "tone": None, "detail": None, "notes": ["one scan"]},
            "changed": None, "finished": False})

    def test_r_m6(self):
        ctx = self.ctx(hint(pin=pin_of()))
        ctx.f.jump = {"target": "EX_EVERUS", "selected": VR.T0, "start": None, "fuel": None}
        self.assertEqual(views.travel_view(ctx)["run_there"], {"text": "Pinned run: buy 64 SCU Tin there"})
        ctx.f.jump = {"target": "EX_TRESSLER", "selected": VR.T0, "start": None, "fuel": None}
        self.assertIsNone(views.travel_view(ctx)["run_there"])          # the sell step is open, not "now"
        done = pin_of(done={"buy": "2026-12-17T07:25:00-08:00", "sell": None})
        ctx = self.ctx(hint(pin=done))
        ctx.f.jump = {"target": "EX_TRESSLER", "selected": VR.T0, "start": None, "fuel": None}
        self.assertEqual(views.travel_view(ctx)["run_there"], {"text": "Pinned run: sell 64 SCU Tin there"})


# ---------------------------------------------------------------------------- plan section 4.6, row by row

class StatesTest(Case):
    def test_the_switch_off(self):
        off = hint(pin=pin_of(), enabled=False)
        ctx = self.ctx(off)
        ctx.f.jump = {"target": "EX_EVERUS", "selected": VR.T0, "start": None, "fuel": None}
        m, t = views.cargo_view(ctx), views.travel_view(ctx)
        self.assertEqual((m["desk"], m["run"], t["run_there"]), (None, None, None))
        # The pin made earlier shows again when the switch is on.
        self.assertIsNotNone(self.pinned(hint(pin=pin_of())))

    def test_never_asked(self):
        d = self.desk(hint(ans=None))
        self.assertEqual((d["state"], d["ask_word"], d["can_ask"], d["asked"], d["best"], d["rows"], d["own"],
                          d["market"], d["source"]), ("never", "Find routes", True, None, None, [], None, None, None))
        self.assertEqual((d["note"], d["note_kind"], d["note_tone"]), (NEVER, "never", None))
        self.assertEqual(d["for"], {"ship": "Drake Golem OX", "ship_how": None, "hold": "64 SCU", "from": "Area18",
                                    "from_how": None, "budget": "3,104,220", "budget_read": "balance read 7:00 AM",
                                    "rule": "auto-load at both ends"})

    def test_asking(self):
        d = self.desk(hint(state="asking", since="2026-12-17T07:04:00-08:00"))
        self.assertEqual(d["busy"], {"since": "2026-12-17T07:04:00-08:00", "text": "Asking", "when": "7:04 AM"})
        self.assertFalse(d["can_ask"])
        self.assertEqual(d["best"], R_M2)                                 # the answer in hand stays under it

    def test_a_fresh_answer(self):
        d = self.desk()
        self.assertEqual((d["state"], d["asked"]["stale"]), ("ok", False))

    def test_an_old_answer_and_the_ages_after_20_minutes(self):
        d = self.desk(now=ASKED_T + 20 * 60)
        self.assertEqual(d["asked"], {"text": "Asked 7:01 AM", "age": "20 min ago", "stale": True})
        self.assertEqual((d["best"]["buy"]["age"], d["best"]["sell"]["age"]), ("2d", "57m"))
        self.assertEqual(d["market"]["rows"][0]["age"], "57m")
        # R-M4's own example: a price 40 minutes old when asked at 7:01 reads "1h" at 7:21.
        a = answer(cd=[cd_row(1, sell=end("Port Tressler", 12500, "Player Scan", "CD", 40 / 60))])
        self.assertEqual(self.desk(hint(a), now=ASKED_T + 20 * 60)["best"]["sell"]["age"], "1h")
        self.assertFalse(self.desk(now=ASKED_T + 15 * 60 - 1)["asked"]["stale"])
        self.assertTrue(self.desk(now=ASKED_T + 15 * 60)["asked"]["stale"])
        self.assertEqual(self.desk(now=ASKED_T + 3 * 3600)["asked"]["age"], "3h ago")

    def test_asked_for_another_ship_or_place(self):
        d = self.desk(hint(answer(ship="Anvil C8R Pisces Rescue")), at="EX_LEVSKI")
        self.assertEqual(d["mismatch"], "Asked for Anvil C8R Pisces Rescue at Area18; you are now in the Drake Golem OX "
                                         "at Levski.")
        self.assertEqual(self.desk(hint(answer(ship="Anvil C8R Pisces Rescue")))["mismatch"],
                         "Asked for Anvil C8R Pisces Rescue; you are now in the Drake Golem OX.")
        self.assertEqual(self.desk(at="EX_LEVSKI")["mismatch"], "Asked at Area18; you are now at Levski.")
        self.assertIsNone(self.desk(at=None)["mismatch"])                # the place now not known: nothing differs

    def test_cargodeck_did_not_answer(self):
        d = self.desk(hint(answer(cd_state="failed", exit_=4)))
        self.assertEqual(d["source"], {"kind": "own", "text": "The reader's own ranking",
                                       "sub": "minutes assumed, no fee or fuel counted"})
        self.assertEqual(d["note"], "CargoDeck's route finder did not answer (network); this is the reader's own ranking.")
        self.assertIsNone(d["own"])
        self.assertEqual(d["best"]["key"], key(100))
        self.assertEqual([r["key"] for r in d["rows"]], [key(101 + i) for i in range(4)])
        self.assertEqual(d["more"], 5)
        d = self.desk(hint(answer(cd_state="skipped")))
        self.assertEqual(d["note"], "CargoDeck was not asked; this is the reader's own ranking.")

    def test_the_run_failed_with_an_answer_in_hand(self):
        failed = {"when": "2026-12-17T07:20:00-08:00", "reason": "no price data could be read (is the PC online?)"}
        d = self.desk(hint(failed=failed), now=ASKED_T + 20 * 60)
        self.assertEqual((d["state"], d["best"]), ("ok", R_M2 | {"buy": R_M2["buy"] | {"age": "2d"},
                                                                  "sell": R_M2["sell"] | {"age": "57m"}}))
        self.assertEqual(d["note"], "Could not ask at 7:20 AM: no price data could be read (is the PC online?)")
        # A failure before the answer in hand is old news.
        self.assertIsNone(self.desk(hint(failed=dict(failed, when="2026-12-17T06:50:00-08:00")))["note"])

    def test_the_run_failed_with_none_in_hand(self):
        d = self.desk(hint(ans=None, failed={"when": "2026-12-17T07:20:00-08:00",
                                             "reason": "the trade reader did not finish in 3 minutes"}))
        self.assertEqual((d["state"], d["ask_word"], d["asked"], d["best"]), ("failed", "Ask again", None, None))
        self.assertEqual(d["note"], "Could not ask at 7:20 AM: the trade reader did not finish in 3 minutes")

    def test_the_ship_unknown(self):
        """Plan T998 M-M6 (was "?", False and "Sit in a ship once: ..." until MG3): a press needs no ship."""
        d = self.desk(hint(ans=None), ship=False)
        self.assertEqual((d["for"]["ship"], d["for"]["ship_how"], d["for"]["hold"], d["can_ask"], d["note"],
                          d["note_tone"]), (None, "no ship known", "?", True, NO_SHIP, None))

    def test_the_start_unknown(self):
        a = answer(start_how=None, cd=[cd_row(i + 1, start_minutes=None) for i in range(3)],
                   own=[own_row(i, start=None) for i in range(4)])
        d = self.desk(hint(a))
        self.assertEqual((d["for"]["from"], d["for"]["from_how"]), (None, "?"))
        rows = [d["best"]] + d["rows"] + d["own"]["rows"]
        self.assertEqual({r["start"] for r in rows}, {"?"})
        self.assertEqual(d["own"]["title"], "From ?, by the reader")
        d = self.desk(hint(ans=None), at=None)
        self.assertEqual((d["for"]["from"], d["for"]["from_how"]), (None, "?"))

    def test_no_row_passes_the_check(self):
        a = answer(cd=[cd_row(i + 1, check={"verdict": "differs", "detail": "sell ours 11,000 UEX 1d", "notes": []})
                       for i in range(3)], best=None)
        d = self.desk(hint(a))
        self.assertEqual((d["best"]["rank"], d["best_note"]), (1, "None of these rows passes the check."))
        self.assertEqual(d["best"]["check"], {"verdict": "differs", "tone": "warn", "detail": "sell ours 11,000 UEX 1d",
                                              "notes": []})
        self.assertEqual([r["rank"] for r in d["rows"]], [2, 3])

    def test_no_route_at_all(self):
        d = self.desk(hint(answer(cd=[], own=[], best=None)))
        self.assertEqual((d["best"], d["rows"], d["more"], d["note"]),
                         (None, [], 0, "No route for this ship and budget."))
        d = self.desk(hint(answer(cd_state="failed", own=[], exit_=4)))
        self.assertEqual((d["best"], d["rows"]), (None, []))

    def test_a_price_or_an_age_unknown(self):
        row = cd_row(1, buy=end("Everus Harbor", None, "UEX", None, None), net_profit=None, minutes=None,
                     profit_per_hour="12", load=None, jump="yes", check=None)
        b = self.desk(hint(answer(cd=[row])))["best"]
        self.assertEqual((b["buy"]["price"], b["buy"]["age"], b["buy"]["src"], b["cost"], b["over_balance"], b["net"],
                          b["minutes"], b["per_hour"], b["load"], b["jump"]),
                         ("?", "?", "UEX", "?", None, "?", "?", "?", "?", None))
        self.assertEqual(b["check"], {"verdict": "unknown", "tone": "warn", "detail": None, "notes": []})
        m = self.desk(hint(answer(market=[market_row(0, ts_utc=None, age_h=None, price="9200", src=5)])))
        self.assertEqual({k: m["market"]["rows"][0][k] for k in ("age", "price", "src")}, {"age": "?", "price": "?", "src": "?"})

    def test_the_game_not_running(self):
        d = self.desk(hint(answer(start_how="store")), seated=False, at=None, game=False)
        self.assertEqual((d["for"]["ship_how"], d["for"]["from"], d["for"]["from_how"]),
                         ("last flown", "Area18", "the Guide's record"))

    def test_the_market_flat_or_failed(self):
        d = self.desk(hint(answer(market=[])))
        self.assertEqual(d["market"], {"sub": "Sell price against UEX's average", "rows": [], "more": 0,
                                       "empty": "No sell price is 2 % or more off its average."})
        self.assertIsNone(self.desk(hint(answer(market_exit=1)))["market"])
        a = answer()
        a["market"] = {"exit": 0, "obj": None}
        self.assertIsNone(self.desk(hint(a))["market"])
        self.assertEqual(len(self.desk(hint(answer(market_exit=4)))["market"]["rows"]), 6)

    def test_pinned_buy_now_sell_now_finished(self):
        run = self.pinned(hint(pin=pin_of(done={"buy": "2026-12-17T07:25:00-08:00", "sell": None})), at="EX_EVERUS")
        self.assertEqual([(s["state"], s["done"]) for s in run["steps"]],
                         [("done", "Bought 7:25 AM, as logged"), ("now", None)])
        self.assertFalse(run["finished"])
        run = self.pinned(hint(pin=pin_of(done={"buy": "2026-12-17T07:25:00-08:00", "sell": "2026-12-17T07:41:00-08:00"})))
        self.assertEqual([s["done"] for s in run["steps"]], ["Bought 7:25 AM, as logged", "Sold 7:41 AM, as logged"])
        self.assertTrue(run["finished"])
        self.assertIsNone(self.pinned(hint()))                              # nothing pinned

    def test_pinned_changed(self):
        moved = answer(cd=[cd_row(1, sell=end("Port Tressler", 11000, "UEX", "UEX", 20))] + [cd_row(i + 2) for i in range(3)])
        run = self.pinned(hint(moved, pin=pin_of()))
        self.assertEqual(run["changed"], "Sell price now 11,000 (was 12,500).")
        self.assertEqual(run["steps"][1]["price"], "11,000")             # R-N3: the row's prices lead
        verdict = answer(cd=[cd_row(1, check={"verdict": "no stock", "detail": None, "notes": []})])
        run = self.pinned(hint(verdict, pin=pin_of()))
        self.assertEqual((run["changed"], run["check"]["tone"]), ("The check now says no stock.", "warn"))
        small = answer(cd=[cd_row(1, sell=end("Port Tressler", 12700, "Player Scan", "CD", 0.62))])
        self.assertIsNone(self.pinned(hint(small, pin=pin_of()))["changed"])     # 1.6 %: not moved

    def test_pinned_not_in_the_latest_answer(self):
        gone = answer(cd=[cd_row(i + 2) for i in range(3)], best=2)
        run = self.pinned(hint(gone, pin=pin_of()))
        self.assertEqual(run["changed"], "Not in the latest answer (asked 7:01 AM).")
        self.assertEqual([(s["place"], s["price"], s["age"], s["src"]) for s in run["steps"]],
                         [("Everus Harbor", "10,000", "?", "UEX"), ("Port Tressler", "12,500", "?", "scan")])
        self.assertEqual((run["cost"], run["net"], run["check"]["verdict"]), ("640,000", "153,660", "ok"))
        self.assertIsNone(self.pinned(hint(ans=None, pin=pin_of()))["changed"])   # no answer to compare with


# ---------------------------------------------------------------------------- the follow-up: rulings G2, G3, G4, G7

FAILED = {"when": "2026-12-17T07:20:00-08:00", "reason": "no price data could be read (is the PC online?)"}
NO_ANSWER = "CargoDeck's route finder did not answer (network); this is the reader's own ranking."
NO_ANSWER_NO_ROW = "CargoDeck's route finder did not answer (network), and the reader found no route."
NOT_ASKED = "CargoDeck was not asked; this is the reader's own ranking."
TONES = {"failed": "warn", "no_ship": None, "never": None, "no_cd": "warn", "no_route": None, "warning": "warn"}


class NoteTableTest(Case):
    """R-M1's note table: `note`, `note_kind` and `note_tone` together, a test a row, the first row that
    applies winning."""

    def note(self, trade, **kw):
        d = self.desk(trade, **kw)
        kind, tone = d["note_kind"], d["note_tone"]
        self.assertTrue(kind is None and tone is None and d["note"] is None or kind in TONES and tone == TONES[kind],
                        (kind, tone))                       # no kind ever comes without its tone
        return d["note"], kind, tone

    def test_failed(self):
        want = ("Could not ask at 7:20 AM: no price data could be read (is the PC online?)", "failed", "warn")
        self.assertEqual(self.note(hint(failed=FAILED), now=ASKED_T + 20 * 60), want)     # an answer in hand
        self.assertEqual(self.note(hint(ans=None, failed=FAILED)), want)                   # none in hand
        self.assertEqual(self.note(hint(ans=None, failed=FAILED), ship=False), want)       # above `no_ship`
        older = dict(FAILED, when="2026-12-17T06:50:00-08:00")                           # older than the answer
        self.assertEqual(self.note(hint(failed=older)), (None, None, None))

    def test_no_ship(self):
        want = (NO_SHIP, "no_ship", None)            # plan T998 M-M6 (was "Sit in a ship once: ..." until MG3)
        self.assertEqual(self.note(hint(ans=None), ship=False), want)
        self.assertEqual(self.note(hint(answer(cd_state="failed")), ship=False), want)    # above `no_cd`

    def test_never(self):
        self.assertEqual(self.note(hint(ans=None)), (NEVER, "never", None))
        self.assertEqual(views.DESK_NEVER, NEVER)

    def test_no_cd_in_its_three_forms(self):
        self.assertEqual(self.note(hint(answer(cd_state="failed"))), (NO_ANSWER, "no_cd", "warn"))
        self.assertEqual(self.note(hint(answer(cd_state="failed", own=[]))), (NO_ANSWER_NO_ROW, "no_cd", "warn"))
        self.assertEqual(self.note(hint(answer(cd_state="skipped"))), (NOT_ASKED, "no_cd", "warn"))
        a = answer(cd_state="failed", own=[])
        a["routes"]["obj"]["cargodeck"]["reason"] = None                                 # no reason: "?"
        self.assertEqual(self.note(hint(a))[0],
                         "CargoDeck's route finder did not answer (?), and the reader found no route.")
        a = answer(cd_state="skipped", own=[])                                            # not asked, no row: as built
        self.assertEqual(self.note(hint(a)), (NOT_ASKED, "no_cd", "warn"))
        a = answer(cd_state="failed", own=[], exit_=4, warnings=["2 prices left out"])    # above `warning`
        self.assertEqual(self.note(hint(a)), (NO_ANSWER_NO_ROW, "no_cd", "warn"))

    def test_no_route(self):
        self.assertEqual(self.note(hint(answer(cd=[], own=[], best=None))),
                         ("No route for this ship and budget.", "no_route", None))
        a = answer(cd=[], own=[], best=None, exit_=4, warnings=["2 prices left out"])     # above `warning`
        self.assertEqual(self.note(hint(a))[1], "no_route")

    def test_no_row_from_cargodeck_with_own_rows_is_no_cd(self):
        """The lead's ruling on review T951 F-g: CargoDeck answered with no row while the reader's own
        ranking has rows: `no_cd` (warn) in these exact words; `no_route` only when neither has a row."""
        want = ("CargoDeck found no route for this ship and budget; this is the reader's own ranking.", "no_cd", "warn")
        self.assertEqual(self.note(hint(answer(cd=[], best=None))), want)
        self.assertEqual(self.note(hint(answer(cd=[], own=[own_row(0)], best=None, exit_=4,
                                                warnings=["2 prices left out"]))), want)     # above `warning`
        self.assertEqual(self.note(hint(answer(cd=[], own=[own_row(0)], best=None)))[1], "no_cd")   # one own row

    def test_no_row_from_cargodeck_the_readers_rows_lead(self):
        """The lead's ruling after T954: CargoDeck answered with no row while the reader has rows: the
        reader's rows lead exactly as when CargoDeck does not answer (`source` "own", `best` its first row,
        `rows` the rest, `own` null). With no row on either side: as before (`no_route`, `own.empty`)."""
        d = self.desk(hint(answer(cd=[], best=None)))
        same = self.desk(hint(answer(cd_state="failed")))           # CargoDeck not answering: the shape to match
        self.assertEqual(d["source"], {"kind": "own", "text": "The reader's own ranking",
                                       "sub": "minutes assumed, no fee or fuel counted"})
        self.assertEqual((d["best"]["rank"], [r["rank"] for r in d["rows"]], d["more"], d["own"], d["best_note"]),
                         (1, [2, 3, 4, 5], 5, None, None))
        self.assertEqual({k: d[k] for k in ("source", "best", "rows", "more", "own", "best_note")},
                         {k: same[k] for k in ("source", "best", "rows", "more", "own", "best_note")})
        self.assertEqual(self.desk(hint(answer(cd=[], own=[own_row(0)], best=None)))["best"]["rank"], 1)
        n = self.desk(hint(answer(cd=[], own=[], best=None)))
        self.assertEqual((n["source"]["kind"], n["best"], n["rows"], n["own"]["empty"], n["note_kind"]),
                         ("cd", None, [], "The reader found no route of its own.", "no_route"))

    def test_warning(self):
        a = answer(exit_=4, warnings=["2 prices left out: older than 7 days", "a second line"])
        self.assertEqual(self.note(hint(a)), ("2 prices left out: older than 7 days", "warning", "warn"))
        a = answer(exit_=0, warnings=["2 prices left out: older than 7 days"])            # exit 0: no note
        self.assertEqual(self.note(hint(a)), (None, None, None))
        self.assertEqual(self.note(hint(answer(exit_=4))), (None, None, None))           # exit 4, no line

    def test_none(self):
        self.assertEqual(self.note(hint()), (None, None, None))


class ShipOfThePressTest(Case):
    """Review T951 F-e: the hint's `ship` and `ship_how` are the ship a press sends (the service's
    `_td_ship`); `for.ship` with no answer in hand, `can_ask` and the `no_ship` note read them. Only a hint
    with no `ship` key falls back to the seated ship."""

    def test_the_last_ship_flown_not_yet_boarded(self):
        t = dict(hint(ans=None), ship="Drake Golem OX", ship_how="last flown")
        d = self.desk(t, ship=False, seated=False)
        self.assertEqual((d["for"]["ship"], d["for"]["ship_how"], d["can_ask"], d["note_kind"]),
                         ("Drake Golem OX", "last flown", True, "never"))

    def test_aboard(self):
        d = self.desk(dict(hint(ans=None), ship="Drake Golem OX", ship_how="aboard"))
        self.assertEqual((d["for"]["ship"], d["for"]["ship_how"], d["can_ask"], d["note_kind"]),
                         ("Drake Golem OX", None, True, "never"))

    def test_no_ship_in_the_hint_is_no_ship_even_with_one_in_the_state(self):
        for ans in (None, "default"):               # plan T998 M-M6: a press is offered all the same (False until MG3)
            d = self.desk(dict(hint(ans=ans), ship=None, ship_how=None))
            self.assertEqual((d["can_ask"], d["note_kind"]), (True, "no_ship"), ans)
        d = self.desk(dict(hint(ans=None), ship=None, ship_how="last flown"))
        self.assertEqual((d["for"]["ship"], d["for"]["ship_how"]), (None, "no ship known"))   # ("?", None) until MG3

    def test_a_hint_without_the_key_reads_the_state_as_before(self):
        d = self.desk(hint(ans=None), ship=False, seated=False)
        self.assertEqual((d["for"]["ship"], d["for"]["ship_how"], d["can_ask"], d["note_kind"]),
                         (None, "no ship known", True, "no_ship"))       # ("?", "last flown", False) until MG3 (M-M6)
        d = self.desk(hint(ans=None))
        self.assertEqual((d["for"]["ship"], d["can_ask"]), ("Drake Golem OX", True))

    def test_the_mismatch_still_compares_with_the_seated_ship(self):
        t = dict(hint(answer(ship="Anvil C8R Pisces Rescue")), ship="Anvil C8R Pisces Rescue", ship_how="last flown")
        self.assertEqual(self.desk(t)["mismatch"], "Asked for Anvil C8R Pisces Rescue; you are now in the Drake Golem OX.")


class FollowUpTest(Case):
    def test_own_empty(self):
        """Ruling G4: null with a row, the sentence with none, and `own` itself null when CargoDeck is silent."""
        self.assertIsNone(self.desk()["own"]["empty"])
        own = self.desk(hint(answer(own=[])))["own"]
        self.assertEqual((own["rows"], own["more"], own["empty"]), ([], 0, "The reader found no route of its own."))
        self.assertIsNone(self.desk(hint(answer(cd_state="failed")))["own"])
        self.assertIsNone(self.desk(hint(answer(cd_state="failed", own=[])))["own"])

    def test_busy_when(self):
        """Ruling G7: `busy.when` is `since` in the clock's words, "?" when `since` is not a time."""
        d = self.desk(hint(state="asking", since="2026-12-17T07:20:00-08:00"))
        self.assertEqual(d["busy"], {"since": "2026-12-17T07:20:00-08:00", "text": "Asking", "when": "7:20 AM"})
        for bad in ("not a time", None, 7, ""):
            d = self.desk(hint(state="asking", since=bad))
            self.assertEqual(d["busy"], {"since": None, "text": "Asking", "when": "?"}, bad)
        self.assertIsNone(self.desk(hint(state="idle", since="2026-12-17T07:20:00-08:00"))["busy"])


# ---------------------------------------------------------------------------- properties and limits

class PropertiesTest(Case):
    def test_p11_cargodecks_order_kept_whatever_the_verdict(self):
        diff = {"verdict": "differs", "detail": "sell ours 11,000 UEX 1d", "notes": []}
        rows = [cd_row(1, check=diff), cd_row(2, check={"verdict": "no stock", "detail": None, "notes": []}),
                cd_row(3), cd_row(4, check=diff), cd_row(5)]
        d = self.desk(hint(answer(cd=rows, best=3)))
        self.assertEqual(d["best"]["rank"], 3)
        self.assertEqual([r["rank"] for r in d["rows"]], [1, 2, 4, 5])
        self.assertEqual([r["check"]["verdict"] for r in d["rows"]], ["differs", "no stock", "differs", "ok"])
        self.assertIsNone(d["best_note"])

    def test_the_best_row_past_the_ten(self):
        rows = [cd_row(i + 1, check={"verdict": "differs", "detail": None, "notes": []}) for i in range(10)] + [cd_row(14)]
        d = self.desk(hint(answer(cd=rows, best=14)))
        self.assertEqual((d["best"]["rank"], [r["rank"] for r in d["rows"]], d["more"]), (14, [1, 2, 3, 4], 6))

    def test_a_circuit_as_an_own_row(self):
        legs = [own_leg("Gold", ("Area18 / TDD", 6000, 90), ("Everus Harbor", 6900, 300)),
                own_leg("Tin", ("Everus Harbor", 900, 30), ("Area18 / TDD", 1200, 60), jumps=1)]
        circ = own_row(0, legs, kind="circuit")
        d = self.desk(hint(answer(own=[circ, own_row(1)])))
        r = d["own"]["rows"][0]
        self.assertEqual((r["commodity"], r["cost"], r["net"], r["jump"]), ("Gold, then Tin", "441,600", "76,800", True))
        self.assertEqual([(x["commodity"], x["buy"]["place"], x["sell"]["place"]) for x in r["legs"]],
                         [("Gold", "Area18 / TDD", "Everus Harbor"), ("Tin", "Everus Harbor", "Area18 / TDD")])
        self.assertIsNone(d["own"]["rows"][1]["legs"])

    def test_a_circuit_as_a_pinned_run_of_four_steps(self):
        legs = [own_leg("Gold", ("Area18 / TDD", 6000, 90), ("Everus Harbor", 6900, 300)),
                own_leg("Tin", ("Everus Harbor", 900, 30), ("Area18 / TDD", 1200, 60))]
        circ = own_row(0, legs, kind="circuit")
        pin = own_pin(circ, {"buy": "2026-12-17T07:10:00-08:00", "sell": "2026-12-17T07:30:00-08:00",
                             "buy2": None, "sell2": None})
        run = self.pinned(hint(answer(own=[circ]), pin=pin))
        self.assertEqual([(s["what"], s["state"], s["text"], s["place"]) for s in run["steps"]],
                         [("buy", "done", "Buy 64 SCU Gold", "Area18 / TDD"),
                          ("sell", "done", "Sell 64 SCU Gold", "Everus Harbor"),
                          ("buy", "now", "Buy 64 SCU Tin", "Everus Harbor"),
                          ("sell", "open", "Sell 64 SCU Tin", "Area18 / TDD")])
        self.assertEqual(run["title"], "Gold, Area18 / TDD to Everus Harbor; then Tin, Everus Harbor to Area18 / TDD")
        self.assertEqual((run["source"], run["net_how"], run["check"], run["changed"]),
                         ("The reader's own row", "the reader's, minutes assumed", None, None))
        self.assertEqual(run["steps"][2]["age"], "30m")
        # Not in the answer: the pinned copy, its ages from its own report times.
        run = self.pinned(hint(answer(own=[own_row(5)]), pin=pin))
        self.assertEqual((run["changed"], run["steps"][2]["age"], run["steps"][2]["src"]),
                         ("Not in the latest answer (asked 7:01 AM).", "30m", "UEX"))
        done = dict(pin, done={"buy": "2026-12-17T07:10:00-08:00", "sell": "2026-12-17T07:30:00-08:00",
                               "buy2": "2026-12-17T07:50:00-08:00", "sell2": "2026-12-17T08:10:00-08:00"})
        self.assertTrue(self.pinned(hint(answer(own=[circ]), pin=done))["finished"])

    def test_over_balance(self):
        rows = [cd_row(1, load=64, buy=end("Everus Harbor", 60000, "UEX", "UEX", 1.0))]
        self.assertTrue(self.desk(hint(answer(cd=rows)))["best"]["over_balance"])          # 3,840,000 > 3,100,000
        self.assertFalse(self.desk(hint(answer(cd=rows)), balance=4000000)["best"]["over_balance"])
        self.assertIsNone(self.desk(hint(answer(cd=rows)), balance=None)["best"]["over_balance"])

    def test_the_balance_is_in_no_key(self):
        m = views.cargo_view(self.ctx(hint(pin=pin_of()), balance=3123457))
        text = json.dumps({"desk": m["desk"], "run": m["run"]})
        self.assertNotIn("3123457", text)
        self.assertNotIn("3,123,457", text)

    def test_the_budget_without_a_balance(self):
        d = self.desk(hint(answer(budget=None)))
        self.assertEqual((d["for"]["budget"], d["for"]["budget_read"]), ("none, balance not known", None))

    def test_nothing_says_what_is_aboard(self):
        m = views.cargo_view(self.ctx(hint(pin=pin_of(done={"buy": "2026-12-17T07:25:00-08:00", "sell": None}))))
        text = json.dumps({"desk": m["desk"], "run": m["run"]}).lower()
        for word in ("aboard", "carrying", "in the hold", "held"):
            self.assertNotIn(word, text)

    def test_the_longest_values_are_cut_as_the_views_cut_text(self):
        station = "Area18 / Trade & Development Division, the long way round, Stanton"   # over 60
        rows = [cd_row(1, commodity="Quantum Superconductors", load=64,
                       buy=end(station, 187500, "UEX", "UEX", 1.0), net_profit=12345678, profit_per_hour=23456789)]
        b = self.desk(hint(answer(cd=rows)))["best"]
        self.assertEqual(b["buy"]["place"], views._cut(station, 60))
        self.assertTrue(b["buy"]["place"].endswith("…") and len(b["buy"]["place"]) <= 60)   # _cut drops a space before the "…"
        self.assertEqual((b["commodity"], b["cost"], b["net"], b["per_hour"]),
                         ("Quantum Superconductors", "12,000,000", "12,345,678", "23,456,789"))
        failed = {"when": "2026-12-17T07:20:00-08:00", "reason": "x" * 500}
        note = self.desk(hint(failed=failed), now=ASKED_T + 20 * 60)["note"]
        self.assertLessEqual(len(note), views.MAX_LINE)
        self.assertTrue(note.endswith("…"))
        d = self.desk(hint(answer(ship="Anvil C8R Pisces Rescue " + "y" * 200)), at="EX_LEVSKI")
        self.assertLessEqual(len(d["mismatch"]), views.MAX_LINE)

    def test_a_wrong_type_reads_as_unknown(self):
        a = answer()
        a["routes"]["obj"]["cargodeck"]["rows"] = [5, "x", None, cd_row(1)]
        a["routes"]["obj"]["rows"] = {"not": "a list"}
        a["market"]["obj"]["rows"] = "rows"
        a["for"] = ["not", "a", "dict"]
        d = self.desk(hint(a))
        self.assertEqual(d["best"], R_M2)
        self.assertEqual((d["own"]["rows"], d["market"]["rows"], d["for"]["ship"], d["for"]["budget"]),
                         ([], [], "?", "none, balance not known"))
        bad_key = answer(cd=[cd_row(1, key="R5F0C2A9B7D3E4F6A8B9C0D1")])
        self.assertIsNone(self.desk(hint(bad_key))["best"]["key"])
        self.assertIsNone(self.desk(hint(ans={"routes": {"obj": "no"}}))["asked"])      # no routes object: none in hand
        for junk in (None, 5, "x", []):
            self.assertIsNone(views.cargo_view(self.ctx(junk))["desk"])
        self.assertIsNone(views.cargo_view(self.ctx(dict(hint(), enabled="true")))["desk"])

    def test_a_pinned_row_is_marked(self):
        d = self.desk(hint(pin=pin_of(cd_row(2))))
        self.assertEqual([r["pinned"] for r in [d["best"]] + d["rows"]], [False, True, False, False, False])

    def test_each_key_in_a_guard_of_its_own(self):
        ctx = self.ctx(hint(pin=pin_of()))
        ctx.f.jump = {"target": "EX_EVERUS", "selected": VR.T0, "start": None, "fuel": None}
        want = views.cargo_view(ctx)
        with mock.patch.object(views, "_desk", side_effect=RuntimeError):
            m = views.cargo_view(ctx)
        self.assertEqual((m["desk"], m["run"]), (None, want["run"]))
        with mock.patch.object(views, "_run", side_effect=RuntimeError):
            m, t = views.cargo_view(ctx), views.travel_view(ctx)
        self.assertEqual((m["run"], m["desk"], t["run_there"]), (None, want["desk"], None))
        self.assertEqual({k: v for k, v in m.items() if k != "run"}, {k: v for k, v in want.items() if k != "run"})

    def test_without_the_hint_cargo_and_travel_are_as_before(self):
        """R-M7: no hint, the desk off with an answer and a pin, or a hint that is no object: the same models,
        the three keys null."""
        models = []
        for trade in (None, hint(pin=pin_of(), enabled=False), "junk"):
            ctx = self.ctx(trade)
            ctx.f.jump = {"target": "EX_EVERUS", "selected": VR.T0, "start": None, "fuel": None}
            models.append((views.cargo_view(ctx), views.travel_view(ctx)))
        self.assertEqual(models[0], models[1])
        self.assertEqual(models[0], models[2])
        self.assertEqual((models[0][0]["desk"], models[0][0]["run"], models[0][1]["run_there"]), (None, None, None))


# ---------------------------------------------------------------------------- the view rule (R-N6)

class RuleTest(Case):
    def play(self, at="EX_AREA18"):
        """Docked, in no ship: the cargo ship's own rule ("ship") would choose Cargo before the pin's."""
        return Desk(self.ref(), at, ship=False)

    def choose(self, p, trade, pick=None):
        return rules.choose(p.st, None, pick, True, None, TZ, trade=trade)[0]

    def test_an_open_pin_and_nothing_else_is_cargo(self):
        p = self.play()
        self.assertEqual(self.choose(p, None)["name"], "now")
        v = self.choose(p, hint(pin=pin_of()))
        self.assertEqual((v["name"], v["rule"], v["why"]), ("cargo", "trade_pin", "A pinned trade run"))
        self.assertEqual(v["context"], self.choose(p, None)["context"])     # Now's key

    def test_a_finished_pin_or_the_desk_off_chooses_nothing(self):
        p = self.play()
        done = pin_of(done={"buy": "2026-12-17T07:25:00-08:00", "sell": "2026-12-17T07:41:00-08:00"})
        self.assertEqual(self.choose(p, hint(pin=done))["name"], "now")
        self.assertEqual(self.choose(p, hint(pin=pin_of(), enabled=False))["name"], "now")
        self.assertEqual(self.choose(p, hint(pin={"legs": []}))["name"], "now")
        half = pin_of(done={"buy": "2026-12-17T07:25:00-08:00", "sell": "not a time"})
        self.assertEqual(self.choose(p, hint(pin=half))["name"], "cargo")

    def test_a_hand_pick_still_wins(self):
        p = self.play()
        picked = rules.pick(p.st, None, "mining", True)                # made with no trade hint, as board.pick does
        v = self.choose(p, hint(pin=pin_of()), pick=picked)
        self.assertEqual((v["name"], v["picked"], v["auto"]), ("mining", True, "cargo"))

    def test_bought_comes_first(self):
        p = self.play()
        p.buy()
        self.assertEqual(self.choose(p, hint(pin=pin_of()))["rule"], "bought")

    def test_through_the_board(self):
        p = self.play()
        hints = {"trade": hint(pin=pin_of())}
        pay = board.build(p.st, None, None, NOW, True, tz=TZ, hints=hints)
        self.assertEqual((pay["view"]["name"], pay["view"]["why"]), ("cargo", "A pinned trade run"))
        self.assertEqual(pay["model"]["run"]["title"], "Tin, Everus Harbor to Port Tressler")
        self.assertEqual(pay["model"]["desk"]["best"]["key"], KEY1)
        pay = board.build(p.st, None, None, NOW, True, tz=TZ, hints={})
        self.assertEqual(pay["view"]["name"], "now")


# ---------------------------------------------------------------------------- plan T1000 T1: the balance stays here

CUT = {"scu": 64, "fees": 4240, "net_profit": 153660, "profit_per_hour": 1152450}     # CargoDeck's own, invented


NO_SHIP = "No ship known yet: routes for a ship are not asked. Margins and the market are."   # plan T998 M-M6


def margins_part(rows=None, system="Pyro"):
    """The margins child of a schema 3 answer (plan T998 M-V6), trimmed as M-V5 says; figures invented."""
    import test_views_margins as M
    return {"exit": 0, "obj": M.answer(rows=rows, system=system)}


def answer3(routes="default", margins="default", ship="Drake Golem OX", system="Stanton"):
    """A schema 3 answer: `routes` an answer, a failure `{"exit", "reason"}` or None; `margins` likewise."""
    a = answer(ship=ship)
    a["schema"] = 3
    a["for"]["system"] = system
    a["routes"] = a["routes"] if routes == "default" else routes
    a["margins"] = margins_part(system=system) if margins == "default" else margins
    return a


class NoShipMarginsTest(Case):
    """Plan T998 M-M6: the desk with no ship (no ship and no hold here; with a hold in test_views_hold), and a
    failed `routes` child in a kept answer (M-V4)."""

    def test_no_ship_and_no_hold_before_a_press(self):
        d = self.desk(dict(hint(ans=None), ship=None, ship_how=None), ship=False, seated=False)
        self.assertEqual({k: d[k] for k in ("state", "can_ask", "ask_word", "asked", "note", "note_kind", "note_tone",
                                             "best", "rows", "own", "source")},
                         {"state": "never", "can_ask": True, "ask_word": "Find routes", "asked": None, "note": NO_SHIP,
                          "note_kind": "no_ship", "note_tone": None, "best": None, "rows": [], "own": None,
                          "source": None})
        self.assertEqual((d["for"]["ship"], d["for"]["ship_how"]), (None, "no ship known"))

    def test_no_ship_and_no_hold_with_a_margins_answer_in_hand(self):
        """The answer of a press with no ship (margins and market, no `routes`): the desk's age serves the block."""
        d = self.desk(dict(hint(answer3(routes=None, ship=None)), ship=None, ship_how=None), ship=False, seated=False)
        self.assertEqual((d["state"], d["can_ask"], d["ask_word"], d["asked"]["text"], d["note"], d["note_tone"]),
                         ("ok", True, "Ask again", "Asked 7:01 AM", NO_SHIP, None))
        self.assertEqual((d["best"], d["rows"], d["own"], d["source"], d["for"]["ship"], d["for"]["ship_how"]),
                         (None, [], None, None, None, "no ship known"))
        self.assertEqual(len(d["market"]["rows"]), views.MAX_MARKET_ROWS)        # the market is drawn as before

    def test_busy_is_the_one_thing_that_holds_the_press(self):
        for t in (dict(hint(ans=None), ship=None, ship_how=None), hint(ans=None)):
            self.assertTrue(self.desk(t, ship=False)["can_ask"])
            self.assertFalse(self.desk(dict(t, state="asking", since=ASKED), ship=False)["can_ask"])

    def test_a_failed_routes_child_in_a_kept_answer(self):
        reason = "the trade reader does not know this ship"
        d = self.desk(hint(answer3(routes={"exit": 2, "reason": reason})))
        self.assertEqual({k: d[k] for k in ("state", "can_ask", "ask_word", "note", "note_kind", "note_tone", "best",
                                             "rows", "own", "source")},
                         {"state": "ok", "can_ask": True, "ask_word": "Ask again", "note": reason, "note_kind": "failed",
                          "note_tone": "warn", "best": None, "rows": [], "own": None, "source": None})
        self.assertEqual((d["asked"]["text"], d["for"]["ship"]), ("Asked 7:01 AM", "Drake Golem OX"))
        d = self.desk(hint(answer3(routes={"exit": 2, "reason": None})))
        self.assertEqual((d["note"], d["note_tone"]), ("the reason is not known", "warn"))

    def test_a_run_failed_after_the_kept_answer_still_says_so_first(self):
        d = self.desk(hint(answer3(routes={"exit": 2, "reason": "x"}),
                           failed={"when": "2026-12-17T07:20:00-08:00", "reason": "the trade reader failed (exit 1)"}))
        self.assertEqual((d["note"], d["note_kind"]), ("Could not ask at 7:20 AM: the trade reader failed (exit 1)", "failed"))
        older = hint(answer3(routes={"exit": 2, "reason": "x"}), failed={"when": "2026-12-17T06:50:00-08:00", "reason": "y"})
        self.assertEqual(self.desk(older)["note"], "x")

    def test_a_schema_2_answer_without_routes_reads_as_before(self):
        a = answer3(routes=None, margins="default")
        del a["margins"]
        d = self.desk(dict(hint(a), ship=None, ship_how=None), ship=False, seated=False)
        self.assertEqual((d["state"], d["asked"], d["market"]), ("never", None, None))

    def test_a_routes_answer_with_margins_beside_it_is_unchanged(self):
        """Every key of the desk is the same with a `margins` part beside a `routes` answer."""
        plain, three = self.desk(hint()), self.desk(hint(answer3(system="Stanton")))
        self.assertEqual(plain, three)


def margin_pin(row=None, per=4100, done=None):
    """MG2's `margin_pin` record (plan T998 M-N2): one leg with a null load, net and minutes null, `per_scu`."""
    import test_views_margins as M
    r = row or M.row()

    def e(x):
        return {"place": x["place"], "system": x["system"], "terminal": x["terminal"], "price": x["price"],
                "ts": x["ts_utc"], "src": x["src"]}
    return {"key": r["key"], "at": "2026-12-17T07:03:00-08:00", "source": "margins", "asked": ASKED,
            "legs": [{"commodity": r["commodity"], "load": None, "buy": e(r["buy"]), "sell": e(r["sell"])}],
            "done": done or {"buy": None, "sell": None}, "check": None, "cost": None, "net": None, "minutes": None,
            "per_hour": None, "per_scu": per}


class MarginPinTest(Case):
    """Plan T998 M-N3: a margin pin's run words its steps without an amount and its sum line as the margin a SCU;
    every other pin's words are held by the tests above, unchanged."""

    def test_not_in_an_answer(self):
        r = self.pinned(hint(ans=None, pin=margin_pin()))
        self.assertEqual([s["text"] for s in r["steps"]], ["Buy Stileron", "Sell Stileron"])
        self.assertEqual((r["title"], r["source"], r["cost"], r["over_balance"], r["net"], r["net_how"], r["check"],
                          r["changed"]),
                         ("Stileron, Checkmate Station to Ruin Station", "The reader's margins", "?", None,
                          "+4,100 a SCU", "before fees", None, None))
        self.assertEqual([(s["place"], s["price"], s["state"]) for s in r["steps"]],
                         [("Checkmate Station", "13,000", "now"), ("Ruin Station", "17,100", "open")])

    def test_in_the_answer_in_hand(self):
        import test_views_margins as M
        row = M.row()
        a = answer3(routes=None, ship=None, margins={"exit": 0, "obj": M.answer(rows=[row])})
        r = self.pinned(dict(hint(a, pin=margin_pin(row)), ship=None, ship_how=None), ship=False)
        self.assertEqual((r["net"], r["net_how"], r["changed"], r["check"]), ("+4,100 a SCU", "before fees", None, None))
        moved = dict(row, margin=3600, sell=dict(row["sell"], price=16600))
        a["margins"]["obj"] = M.answer(rows=[moved])
        r = self.pinned(dict(hint(a, pin=margin_pin(row)), ship=None, ship_how=None), ship=False)
        self.assertEqual((r["net"], r["changed"]), ("+3,600 a SCU", "Sell price now 16,600 (was 17,100)."))
        a["margins"]["obj"] = M.answer(rows=[dict(row, key=key(999))])
        r = self.pinned(dict(hint(a, pin=margin_pin(row)), ship=None, ship_how=None), ship=False)
        self.assertEqual((r["net"], r["changed"]), ("+4,100 a SCU", "Not in the latest answer (asked 7:01 AM)."))

    def test_bought_then_sold(self):
        r = self.pinned(hint(ans=None, pin=margin_pin(done={"buy": "2026-12-17T07:30:00-08:00", "sell": None})))
        self.assertEqual([(s["state"], s["text"], s["done"]) for s in r["steps"]],
                         [("done", "Buy Stileron", "Bought 7:30 AM, as logged"), ("now", "Sell Stileron", None)])

    def test_a_margin_unknown(self):
        self.assertEqual(self.pinned(hint(ans=None, pin=margin_pin(per=None)))["net"], "?")
        self.assertEqual(self.pinned(hint(ans=None, pin=margin_pin(per="4100")))["net"], "?")


class BalanceHereTest(Case):
    """The reader cut CargoDeck's rows to the balance (`capped`, `local_budget`): the page says which
    figures are worked out here and that the order is the reader's."""

    def with_budget(self, capped=1, left_out=0, rows=None):
        rows = rows or [cd_row(1, load=20, net_profit=40000, profit_per_hour=300000, cd_rank=2, capped=CUT),
                        cd_row(2, cd_rank=1, capped=None)]
        ans = answer(cd=rows)
        ans["routes"]["obj"]["cargodeck"]["local_budget"] = {"capped": capped, "left_out": left_out}
        return ans

    def test_a_cut_row_is_worked_out_here_and_the_order_is_ours(self):
        d = self.desk(hint(self.with_budget(capped=1, left_out=2)))
        self.assertEqual((d["best"]["net"], d["best"]["net_how"]), ("40,000", views.DESK_CD_NET_HERE))
        self.assertEqual(d["rows"][0]["net_how"], views.DESK_CD_NET)               # the balance covered it
        self.assertEqual(d["source"]["text"], views.DESK_CD_TEXT_HERE)
        self.assertEqual(d["source"]["sub"], "patch 4.10.3 · its data of 6:57 AM · 2 not affordable with the balance")

    def test_nothing_cut_keeps_cargodecks_words(self):
        rows = [cd_row(1, cd_rank=1, capped=None), cd_row(2, cd_rank=2, capped=None)]
        d = self.desk(hint(self.with_budget(capped=0, left_out=1, rows=rows)))
        self.assertEqual((d["source"]["text"], d["best"]["net_how"]), (views.DESK_CD_TEXT, views.DESK_CD_NET))
        self.assertTrue(d["source"]["sub"].endswith(" · 1 not affordable with the balance"), d["source"]["sub"])
        plain = self.desk()
        self.assertEqual((plain["source"]["text"], plain["source"]["sub"]),
                         (views.DESK_CD_TEXT, "patch 4.10.3 · its data of 6:57 AM"))

    def test_a_pinned_cut_row_says_so_when_it_is_not_in_the_latest_answer(self):
        gone = answer(cd=[cd_row(i + 2) for i in range(3)], best=2)
        self.assertEqual(self.pinned(hint(gone, pin=dict(pin_of(), here=True)))["net_how"], views.DESK_CD_NET_HERE)
        self.assertEqual(self.pinned(hint(gone, pin=pin_of()))["net_how"], views.DESK_CD_NET)
        cut = self.with_budget()
        found = self.pinned(hint(cut, pin=pin_of(cut["routes"]["obj"]["cargodeck"]["rows"][0])))
        self.assertEqual(found["net_how"], views.DESK_CD_NET_HERE)                 # from the answer in hand


if __name__ == "__main__":
    unittest.main()
