"""Stage CG1b part M: Cargo's model for trade (UPDATES §7.5, §7.8, §7.11; rulings U98, U106 to U109;
the addendum's DK1 and DK4).

Cargo's new keys `goods`, `goods_from`, `goods_line`, `buy_here` and `trades`, Travel's `goods_there`
and Selling's `goods`, each built from an invented session over an invented price table written to a
temporary folder (ruling U113: nothing git-ignored is read; no `RefData()` without `prices`). Every
name and figure here is invented.

Run: `python -m unittest discover -s dashboard/tests -p "test_views_trade.py"`.
"""
import itertools
import json
import unittest
from datetime import timedelta, timezone
from unittest import mock

import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_catalogs as TC
import test_view_rules as VR
from scdash import catalogs, config, rules, views
from scdash import events as E
from scdash import picks as pickslib
from scdash.names import LocationNames
from scdash.state import State
from scdash.words import iso

TZ = timezone(timedelta(hours=-8), "PST")
OUTPOST, CITY, YARD = "Example Mining Outpost", "Example City", "Example Yard"


def _place(name, short, place, system="Stanton"):
    return {"name": name, "short": short, "kind": "station", "place": place, "body": "Exampleton", "system": system}


NAMES = {"EX_OUTPOST": _place(OUTPOST, "EX-MIN", "ex-outpost"), "EX_CITY": _place(CITY, "EX-CIT", "ex-city"),
         "EX_YARD": _place(YARD, "EX-YRD", "ex-yard", "Pyro"), "EX_EMPTY": _place("Example Empty", "EX-EMP", "ex-empty")}
TERMINALS = {"1": {"terminal": "T1", "type": "commodity", "place": "ex-outpost", "system": "Stanton"},
             "2": {"terminal": "T2", "type": "commodity", "place": "ex-city", "system": "Stanton"},
             "3": {"terminal": "T3", "type": "commodity", "place": "ex-yard", "system": "Pyro"}}
P = TC._price


def table(**commodities):
    return {"terminals": TERMINALS, "commodities": {k.replace("_", " "): {"rows": v} for k, v in commodities.items()}}


PRICES = table(Titanium=[P("ex-outpost", 7100, None, "2026-12-02"), P("ex-city", None, 9400, "2026-11-26", 2),
                         P("ex-city", 7300, None, "2026-12-01", 2), P("ex-yard", 7200, 9000, "2026-11-20", 3)],
               Hydrogen=[P("ex-outpost", 1100, None, "2026-12-02"), P("ex-city", None, 1000, "2026-12-03", 2)],
               Gold=[P("ex-city", None, 5000, "2026-12-01", 2)],
               Quartz=[P("ex-city", 900, 1200, None, 2)])                       # no counted row: an empty card
RES = {"f0000201-0000-4000-8000-000000000201": "Titanium", "f0000202-0000-4000-8000-000000000202": "Hydrogen",
       "f0000203-0000-4000-8000-000000000203": "Gold", "f0000209-0000-4000-8000-000000000209": None}
TI, HY, GOLD, NOBODY = list(RES)
T_PICKED = VR.T0 + 1800


class Trade(VR.Play):
    """An invented session over the test's own names and price table."""

    def __init__(self, ref):
        self.st = State(LocationNames(NAMES), ref)
        self.t = VR.T0
        self.off = itertools.count(1)
        self.ev(E.SessionStart, name="Build(1) 30 Nov 26 (08 00 00)", build="1", local=None)
        self.ev(E.Login, handle="Pilot_Example")
        self.enter()

    def buy(self, rid=TI, price=454400.0, quantity="6400.000000 cSCU", result="Success", at="EX_OUTPOST"):
        self.dock(at)
        self.ev(E.CommodityBuy, shop="Admin Office", resource_id=rid, price=price, quantity=quantity)
        return self.ev(E.ShopResult, 0.4, shop=None, result=result, trade="Buying") if result else self

    def sell(self, rid=TI, amount=601600.0, quantity="64", result="Success", at="EX_CITY"):
        self.dock(at)
        self.ev(E.CommoditySell, shop="Admin Office", resource_id=rid, amount=amount, quantity=quantity, box=None)
        return self.ev(E.ShopResult, 0.4, shop=None, result=result, trade="Selling") if result else self


def ctx_of(st, picked=(), picked_at=T_PICKED, grid=64, here=None, showing=None, ledger=None, plan=None):
    f = rules.Facts(st, None, True, None, TZ, None, None)
    ctx = views.Ctx(st, plan, f, (st.session["last_t"] or VR.T0) + 5, TZ)
    stored = {"goods": {"items": [{"key": k} for k in picked], "at": iso(picked_at) if picked_at else None, "over": None}}
    ctx.picks = pickslib.block(ctx, stored if picked else {}, None)
    if showing is not None:                     # the plan's trade speaking (`pickgroups.block` sets it from a run)
        ctx.picks["goods"]["showing"] = showing
    f.ship_info = {"name": "Drake Golem OX", "cargo_scu": grid} if grid else None
    f.here = here
    ctx.ledger = ledger
    return ctx


def texts(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from texts(v)
    elif isinstance(x, list):
        for v in x:
            yield from texts(v)


NEW = ("goods", "goods_from", "goods_line", "buy_here", "trades")


class Case(unittest.TestCase):
    def ref(self, prices=PRICES):
        t = TC.Tables(briefs=TC.briefs_doc(), prices=prices)
        self.addCleanup(t.cleanup)
        (t.dir / "resources.json").write_text(json.dumps({"resources": {k: {"record": "r", "name": v}
                                                                         for k, v in RES.items() if v}}), encoding="utf-8")
        return t.ref()

    def play(self, prices=PRICES):
        return Trade(self.ref(prices))

    def cargo(self, p, **kw):
        m = views.cargo_view(ctx_of(p.st, **kw))
        self.assertTrue(set(NEW) <= set(m))
        self.assertNoAboard(m)
        return m

    def assertNoAboard(self, m):
        for t in texts(m):
            for word in ("aboard", "held", "carrying"):
                self.assertNotIn(word, t.lower())
            self.assertLessEqual(len(t), views.MAX_LINE)


# ---------------------------------------------------------------------------- UP-R38: `goods`, `goods_from`, DK1

class Goods(Case):
    def test_three_picked_goods_give_three_cards_in_the_picked_order(self):
        p = self.play()
        m = self.cargo(p, picked=("Hydrogen", "Titanium", "Gold"))
        self.assertEqual([c["key"] for c in m["goods"]], ["Hydrogen", "Titanium", "Gold"])
        ctx = ctx_of(p.st)
        for c in m["goods"]:
            want = catalogs.goods_card(ctx.ref, ctx.names, c["key"], None)
            self.assertEqual({k: c[k] for k in ("key", "buy", "sell", "margin")},
                             {k: want[k] for k in ("key", "buy", "sell", "margin")})
            self.assertEqual(list(c), ["key", "buy", "sell", "margin", "for_ship", "at_here"])
            self.assertNotIn("days", c)
        ti = m["goods"][1]
        self.assertEqual(ti["margin"], {"text": "+2,300 a SCU", "value": 2300})
        self.assertEqual(ti["for_ship"], "est. +147,200 for 64 SCU")
        self.assertEqual(m["goods"][0]["for_ship"], None, "a margin under 0")
        self.assertEqual((m["goods"][2]["margin"], m["goods"][2]["for_ship"]), (None, None), "one side only")
        self.assertEqual(m["goods_from"], "UEX, newest Dec 3")

    def test_here_marks_the_entry_of_the_place_the_user_stands_at(self):
        m = self.cargo(self.play(), picked=("Titanium",), here="ex-city")
        ti = m["goods"][0]
        self.assertEqual((ti["buy"]["here"], ti["sell"]["here"]), (False, True))

    def test_for_ship_null_with_no_ship(self):
        m = self.cargo(self.play(), picked=("Titanium",), grid=None)
        self.assertIsNone(m["goods"][0]["for_ship"])
        for grid in (0, -64, True):
            with self.subTest(grid=grid):
                self.assertIsNone(self.cargo(self.play(), picked=("Titanium",), grid=grid)["goods"][0]["for_ship"])
        self.assertEqual(self.cargo(self.play(), picked=("Titanium",), grid=400)["goods"][0]["for_ship"],
                         "est. +920,000 for 400 SCU")

    def test_a_picked_good_with_no_counted_price_is_the_empty_card(self):
        m = self.cargo(self.play(), picked=("Quartz",), here="ex-city")
        self.assertEqual(m["goods"], [{"key": "Quartz", "buy": None, "sell": None, "margin": None, "for_ship": None,
                                       "at_here": None}])
        self.assertIsNone(m["goods_from"])
        self.assertEqual(m["goods_line"], "Your picks · 8:30 AM")

    def test_at_here_both_sides_each_with_its_own_rows_day(self):
        m = self.cargo(self.play(), picked=("Titanium",), here="ex-city")
        self.assertEqual(m["goods"][0]["at_here"], {"buy": {"price": "7,300", "date": "Dec 1"},
                                                    "sell": {"price": "9,400", "date": "Nov 26"}})
        self.assertEqual(m["goods_from"], "UEX, newest Dec 2")

    def test_at_here_one_side(self):
        m = self.cargo(self.play(), picked=("Titanium",), here="ex-outpost")
        self.assertEqual(m["goods"][0]["at_here"], {"buy": {"price": "7,100", "date": "Dec 2"}, "sell": None})

    def test_at_here_counts_a_figure_only_as_the_goods_table_does(self):
        """A figure whose row has no day, a buy of 0, a date that is not a day: each side null (and with
        neither side left, `at_here` null); a counted figure of the same place stands beside them."""
        rows = [P("ex-outpost", 7100, None, "2026-12-02")]
        for label, extra, want in (
                ("no day", [P("ex-city", 7000, 9400, None, 2)], None),
                ("a buy of 0", [P("ex-city", 0, 9400, "2026-12-01", 2)], {"buy": None, "sell": {"price": "9,400", "date": "Dec 1"}}),
                ("not a day", [P("ex-city", 7000, None, "Dec 1", 2), P("ex-city", None, 9400, "2026-11-26", 2)],
                 {"buy": None, "sell": {"price": "9,400", "date": "Nov 26"}}),
                ("an undated lower buy", [P("ex-city", 5000, None, None, 2), P("ex-city", 7300, None, "2026-12-01", 2)],
                 {"buy": {"price": "7,300", "date": "Dec 1"}, "sell": None})):
            with self.subTest(label):
                m = self.cargo(self.play(table(Titanium=rows + extra)), picked=("Titanium",), here="ex-city")
                self.assertEqual(m["goods"][0]["at_here"], want)

    def test_at_here_null_with_no_place_or_a_place_with_no_row(self):
        for here in (None, "ex-empty", "nowhere"):
            with self.subTest(here=here):
                self.assertIsNone(self.cargo(self.play(), picked=("Titanium",), here=here)["goods"][0]["at_here"])

    def test_goods_from_is_the_newest_day_shown(self):
        """Titanium alone: its buy (Dec 2) and sell (Nov 26); at the city its buy there is Dec 1. Gold
        alone: Dec 1. An `at_here` day newer than the card's counts."""
        p = self.play(table(Titanium=[P("ex-outpost", 7100, None, "2026-11-02"), P("ex-city", None, 9400, "2026-11-03", 2),
                                      P("ex-yard", 7900, None, "2026-12-07", 3)]))
        self.assertEqual(self.cargo(p, picked=("Titanium",))["goods_from"], "UEX, newest Nov 3")
        self.assertEqual(self.cargo(p, picked=("Titanium",), here="ex-yard")["goods_from"], "UEX, newest Dec 7")

    def test_nothing_with_the_plan_showing_or_nothing_picked(self):
        p = self.play()
        for kw in ({"picked": ("Titanium",), "showing": "plan"}, {}, {"picked": ()}):
            with self.subTest(**{k: str(v) for k, v in kw.items()}):
                m = self.cargo(p, **kw)
                self.assertEqual((m["goods"], m["goods_from"], m["goods_line"]), ([], None, None))
        ctx = ctx_of(p.st, picked=("Titanium",))
        ctx.picks = None                       # a model made without the board
        m = views.cargo_view(ctx)
        self.assertEqual((m["goods"], m["goods_line"]), ([], None))

    def test_no_price_table_gives_cards_without_figures(self):
        for prices in (None, b"{"):
            with self.subTest(prices=prices):
                p = self.play(prices)
                ctx = ctx_of(p.st, here="ex-city")
                ctx.picks["goods"].update(items=[{"key": "Titanium"}], showing="picks", text="Picked 8:30 AM")
                m = views.cargo_view(ctx)
                self.assertEqual(m["goods"], [{"key": "Titanium", "buy": None, "sell": None, "margin": None,
                                               "for_ship": None, "at_here": None}])
                self.assertEqual((m["goods_from"], m["buy_here"]), (None, None))


class GoodsLine(Case):
    """The addendum's DK1."""

    def test_your_picks_and_the_time_the_group_was_picked(self):
        p = self.play()
        ctx = ctx_of(p.st, picked=("Titanium",))
        self.assertEqual(ctx.picks["goods"]["text"], "Picked 8:30 AM")
        self.assertEqual(views.cargo_view(ctx)["goods_line"], "Your picks · 8:30 AM")

    def test_your_picks_alone_with_no_time(self):
        p = self.play()
        self.assertEqual(self.cargo(p, picked=("Titanium",), picked_at=None)["goods_line"], "Your picks")

    def test_null_with_the_plan_showing_and_with_nothing_picked(self):
        p = self.play()
        self.assertIsNone(self.cargo(p, picked=("Titanium",), showing="plan")["goods_line"])
        self.assertIsNone(self.cargo(p)["goods_line"])


# ---------------------------------------------------------------------------- UP-R38: `buy_here`

def sells_table(n_paying, n_not=2):
    """At ex-outpost: `n_paying` goods that pay more at the city (margin 100 x i), `n_not` that do not;
    ex-outpost itself pays the most for "Good 01" (never its own best sell)."""
    rows = {}
    for i in range(1, n_paying + 1):
        rows["Good_%02d" % i] = [P("ex-outpost", 1000, None, "2026-12-01"), P("ex-city", None, 1000 + 100 * i, "2026-11-2%d" % (i % 9 + 1), 2)]
    if n_paying:
        rows["Good_01"].append(P("ex-outpost", None, 9000, "2026-12-01"))
    for i in range(n_not):
        rows["Cheap_%d" % i] = [P("ex-outpost", 2000, None, "2026-12-01"), P("ex-city", None, 1500, "2026-12-01", 2)]
    return table(**rows)


class BuyHere(Case):
    def test_three_rows_by_margin_from_five_goods_sold_here(self):
        p = self.play(sells_table(3))
        bh = self.cargo(p, here="ex-outpost")["buy_here"]
        self.assertEqual([r["what"] for r in bh["rows"]], ["Good 03", "Good 02", "Good 01"])
        self.assertEqual(bh["rows"][0], {"what": "Good 03", "buy": "1,000", "date": "Dec 1",
                                         "sell": {"price": "1,300", "at": "EX-CIT", "system": "Stanton", "date": "Nov 24"},
                                         "margin": "+300 a SCU", "for_ship": "est. +19,200 for 64 SCU"})
        self.assertEqual(bh["rows"][2]["sell"]["at"], "EX-CIT", "the best sell is never this place's own")
        self.assertEqual((bh["where"], bh["more"], bh["from"]), (OUTPOST, 0, "UEX, newest Dec 1"))

    def test_eight_rows_and_more_with_eleven(self):
        bh = self.cargo(self.play(sells_table(11)), here="ex-outpost")["buy_here"]
        self.assertEqual((len(bh["rows"]), bh["more"]), (8, 3))
        self.assertEqual([r["what"] for r in bh["rows"]][:2], ["Good 11", "Good 10"])

    def test_ties_by_name(self):
        p = self.play(table(Beryl=[P("ex-outpost", 100, None, "2026-12-01"), P("ex-city", None, 200, "2026-12-01", 2)],
                            Agricium=[P("ex-outpost", 100, None, "2026-12-01"), P("ex-city", None, 200, "2026-12-01", 2)]))
        self.assertEqual([r["what"] for r in self.cargo(p, here="ex-outpost")["buy_here"]["rows"]], ["Agricium", "Beryl"])

    def test_an_undated_sell_elsewhere_gives_way_to_a_dated_one(self):
        p = self.play(table(Beryl=[P("ex-outpost", 100, None, "2026-12-01"), P("ex-yard", None, 900, None, 3),
                                   P("ex-city", None, 300, "2026-11-30", 2)]))
        row = self.cargo(p, here="ex-outpost")["buy_here"]["rows"][0]
        self.assertEqual((row["sell"]["price"], row["sell"]["date"], row["margin"]), ("300", "Nov 30", "+200 a SCU"))

    def test_null_with_a_card_with_the_plan_with_no_place_with_no_table(self):
        p = self.play(sells_table(3))
        self.assertIsNone(self.cargo(p, here="ex-outpost", picked=("Good 01",))["buy_here"])
        self.assertIsNone(self.cargo(p, here="ex-outpost", showing="plan")["buy_here"])
        self.assertIsNone(self.cargo(p)["buy_here"])
        self.assertIsNone(self.cargo(p, here="ex-empty")["buy_here"])
        self.assertIsNone(self.cargo(self.play(sells_table(0)), here="ex-outpost")["buy_here"], "nothing pays more")
        self.assertIsNone(self.cargo(self.play(None), here="ex-outpost")["buy_here"])


# ---------------------------------------------------------------------------- UP-R38: `trades`, DK4

class Trades(Case):
    def test_two_buys_and_a_sale_give_three_rows_newest_first_and_the_sums(self):
        p = self.play().buy().buy(HY, price=70400.0).sell()
        tr = self.cargo(p)["trades"]
        self.assertEqual([(r["did"], r["what"]) for r in tr["rows"]], [("Sold", "Titanium"), ("Bought", "Hydrogen"),
                                                                       ("Bought", "Titanium")])
        self.assertEqual(tr["rows"][2], {"did": "Bought", "what": "Titanium", "scu": "64", "logged": None,
                                         "amount": "454,400", "at": OUTPOST, "text": tr["rows"][2]["text"]})
        self.assertEqual(tr["rows"][0]["at"], CITY)
        self.assertRegex(tr["rows"][0]["text"], r"^\d{1,2}:\d\d [AP]M$")
        self.assertEqual((tr["spent"], tr["earned"], tr["net"], tr["more"]), ("524,800", "601,600", "+76,800", 0))
        self.assertEqual(tr["open"], [{"what": "Hydrogen", "text": "Bought %s, no sale logged since" % tr["rows"][1]["text"]}])
        self.assertIsNone(tr["last_session"])

    def test_a_refused_buy_is_no_row_and_in_no_sum(self):
        p = self.play().buy().buy(HY, price=99.0, result="Failed")
        tr = self.cargo(p)["trades"]
        self.assertEqual([r["what"] for r in tr["rows"]], ["Titanium"])
        self.assertEqual((tr["spent"], tr["earned"], tr["net"]), ("454,400", None, "-454,400"))

    def test_a_sale_with_a_bare_number_is_as_logged_and_one_in_cscu_is_scu(self):
        tr = self.cargo(self.play().sell(quantity="8"))["trades"]
        self.assertEqual((tr["rows"][0]["scu"], tr["rows"][0]["logged"]), (None, "8 as logged"))
        tr = self.cargo(self.play().sell(quantity="6400.000000 cSCU"))["trades"]
        self.assertEqual((tr["rows"][0]["scu"], tr["rows"][0]["logged"]), ("64", None))
        self.assertEqual((tr["spent"], tr["earned"], tr["net"]), (None, "601,600", "+601,600"))

    def test_open_until_that_resource_is_sold_and_a_refused_sale_closes_nothing(self):
        p = self.play().buy()
        self.assertEqual([o["what"] for o in self.cargo(p)["trades"]["open"]], ["Titanium"])
        p.sell(result="Failed")
        self.assertEqual([o["what"] for o in self.cargo(p)["trades"]["open"]], ["Titanium"], "a refused sale")
        p.sell(HY)
        self.assertEqual([o["what"] for o in self.cargo(p)["trades"]["open"]], ["Titanium"], "another resource sold")
        p.sell()
        self.assertEqual(self.cargo(p)["trades"]["open"], [])
        p.buy()
        self.assertEqual([o["what"] for o in self.cargo(p)["trades"]["open"]], ["Titanium"], "bought again")

    def test_open_newest_first_at_most_three(self):
        p = self.play().buy(TI).buy(HY).buy(GOLD).buy(NOBODY)
        self.assertEqual([o["what"] for o in self.cargo(p)["trades"]["open"]], ["a commodity", "Gold", "Hydrogen"])

    def test_eight_rows_give_six_and_more_two_with_the_sums_over_all_eight(self):
        p = self.play()
        for i in range(4):
            p.buy(price=1000.0).sell(amount=1500.0)
        tr = self.cargo(p)["trades"]
        self.assertEqual((len(tr["rows"]), tr["more"]), (6, 2))
        self.assertEqual((tr["spent"], tr["earned"], tr["net"]), ("4,000", "6,000", "+2,000"))

    def test_a_trade_list_at_its_cap_has_no_sums(self):
        with mock.patch.object(config, "MAX_TRADES", 4):
            p = self.play().buy().sell().buy()
            self.assertEqual(self.cargo(p)["trades"]["spent"], "908,800", "under the cap")
            p.sell()
            tr = self.cargo(p)["trades"]
        self.assertEqual(len(p.st.trade), 4)
        self.assertEqual((tr["spent"], tr["earned"], tr["net"]), (None, None, None))
        self.assertEqual(len(tr["rows"]), 4)

    def test_null_with_no_row_and_no_last_session(self):
        self.assertIsNone(self.cargo(self.play())["trades"])
        self.assertIsNone(self.cargo(self.play().buy(result="Failed"))["trades"])

    LEDGER = {"commodity": "Titanium", "scu": 64.0, "price": 454400.0, "place": OUTPOST, "t": "2026-12-07T23:12:00.000Z"}

    def last(self, **hint):
        b = dict(self.LEDGER, **hint)
        tr = self.cargo(self.play(), ledger={"bought": b})["trades"]
        self.assertEqual((tr["rows"], tr["spent"], tr["earned"], tr["net"], tr["open"]), ([], None, None, None, []))
        return tr["last_session"]

    def test_last_session_names_what_was_bought(self):
        """DK4's four forms; the hint's `t` is an ISO time (`ledger._bought`), worded as its local day
        (Dec 7, 3:12 PM in the test's zone)."""
        for hint, text in (
                ({}, "Last session: bought 64 SCU of Titanium at Example Mining Outpost, Dec 7, no sale logged"),
                ({"scu": None}, "Last session: bought Titanium at Example Mining Outpost, Dec 7, no sale logged"),
                ({"place": None}, "Last session: bought 64 SCU of Titanium, Dec 7, no sale logged"),
                ({"commodity": None}, "Last session: bought 64 SCU of a commodity at Example Mining Outpost, Dec 7, no sale logged"),
                ({"t": None}, "Last session: bought 64 SCU of Titanium at Example Mining Outpost, no sale logged"),
                ({"t": "2026-12-08T07:30:00.000Z"}, "Last session: bought 64 SCU of Titanium at Example Mining Outpost, Dec 7, no sale logged")):
            with self.subTest(hint=hint):
                last = self.last(**hint)
                self.assertEqual(last["text"], text)
                self.assertIn(last["what"], last["text"])

    def test_no_last_session_without_a_hint(self):
        for ledger in (None, {}, {"bought": None}, {"bought": "Titanium"}):
            with self.subTest(ledger=ledger):
                self.assertIsNone(self.cargo(self.play(), ledger=ledger)["trades"])


# ---------------------------------------------------------------------------- UP-R39: Travel and Selling

class GoodsThere(Case):
    def there(self, p, target="EX_CITY", **kw):
        return views._goods_there(ctx_of(p.st, **kw), {"target": target} if target else None)

    def test_pays_for_the_bought_good_and_sells_a_picked_one(self):
        p = self.play().buy()
        self.assertEqual(self.there(p, picked=("Hydrogen", "Titanium", "Gold")),
                         [{"kind": "buys", "what": "Titanium", "why": "bought", "text": "Buys Titanium at 9,400 (Nov 26)"},
                          {"kind": "buys", "what": "Hydrogen", "why": "picked", "text": "Buys Hydrogen at 1,000 (Dec 3)"},
                          {"kind": "buys", "what": "Gold", "why": "picked", "text": "Buys Gold at 5,000 (Dec 1)"}])
        self.assertEqual(self.there(p, target="EX_OUTPOST", picked=("Hydrogen",)),
                         [{"kind": "sells", "what": "Hydrogen", "why": "picked", "text": "Sells Hydrogen at 1,100 (Dec 2)"}])

    def test_a_picked_good_with_both_sides_there(self):
        self.assertEqual([x["text"] for x in self.there(self.play(), picked=("Titanium",))],
                         ["Buys Titanium at 9,400 (Nov 26)", "Sells Titanium at 7,300 (Dec 1)"])

    def test_an_undated_row_gives_no_line(self):
        p = self.play(table(Titanium=[P("ex-city", 7300, 9400, None, 2)]))
        self.assertEqual(self.there(p.buy(), picked=("Titanium",)), [])

    def test_no_target_or_no_place_gives_nothing(self):
        p = self.play().buy()
        self.assertEqual(self.there(p, target=None, picked=("Titanium",)), [])
        self.assertEqual(self.there(p, target="NOT_A_PLACE", picked=("Titanium",)), [])

    def test_in_travels_model(self):
        p = self.play().buy()
        ctx = ctx_of(p.st)
        ctx.f.jump = {"target": "EX_CITY", "selected": p.t, "start": None, "fuel": None}
        m = views.travel_view(ctx)
        self.assertEqual([x["text"] for x in m["goods_there"]], ["Buys Titanium at 9,400 (Nov 26)"])


class SellingGoods(Case):
    def selling(self, p, plan=None, **kw):
        m = views.selling_view(ctx_of(p.st, plan=plan, **kw))
        for row in m["goods"]:
            self.assertEqual(list(row), ["what", "scu", "quality", "price", "uex", "uex_date", "value", "best", "note", "why"])
        return m

    def test_the_bought_good_first_then_the_picks_each_once(self):
        p = self.play().buy()
        m = self.selling(p, here="ex-city", picked=("Gold", "Titanium", "Hydrogen"))
        self.assertEqual([(r["what"], r["why"]) for r in m["goods"]], [("Titanium", "bought"), ("Gold", "picked"),
                                                                       ("Hydrogen", "picked")])
        ctx = ctx_of(p.st, here="ex-city")
        self.assertEqual(m["goods"][0], dict(views._sell_row(ctx, "Titanium", "ex-city", None, note=False), why="bought"))
        self.assertEqual((m["goods"][0]["uex"], m["goods"][0]["uex_date"]), ("9,400", "Nov 26"))

    def test_no_place_gives_rows_with_no_uex_and_best_filled(self):
        m = self.selling(self.play().buy())
        self.assertEqual([(r["uex"], r["best"]["price"]) for r in m["goods"]], [(None, "9,400")])

    def test_a_good_a_plan_row_here_lists_is_left_out_and_rows_stand(self):
        plan = {"sell": [{"what": "titanium", "where": CITY, "scu": 64, "price": 9000}]}
        p = self.play().buy()
        m = self.selling(p, plan=plan, here="ex-city", picked=("Gold",))
        self.assertEqual(m["rows_from"], "plan")
        self.assertEqual([(r["what"], r["why"]) for r in m["goods"]], [("Gold", "picked")])
        with mock.patch.object(views, "_sell_goods", side_effect=RuntimeError("guard")):
            bare = views.selling_view(ctx_of(p.st, plan=plan, here="ex-city", picked=("Gold",)))
        self.assertEqual(bare["goods"], [])
        self.assertEqual({k: v for k, v in bare.items() if k != "goods"}, {k: v for k, v in m.items() if k != "goods"},
                         "`rows` and `rows_from` and every other key are the model's without the new key")

    def test_none_without_a_buy_or_a_pick(self):
        self.assertEqual(self.selling(self.play(), here="ex-city")["goods"], [])


# ---------------------------------------------------------------------------- each part fails alone; words

class FailsAlone(Case):
    def test_each_lookup_that_raises_costs_its_own_key_only(self):
        p = self.play(sells_table(3)).buy()
        base = views.cargo_view(ctx_of(p.st, here="ex-outpost"))
        self.assertIsNotNone(base["buy_here"])
        for name, lost in (("sells", "buy_here"), ("goods_prices", None), ("price", None)):
            with self.subTest(name=name):
                ctx = ctx_of(p.st, here="ex-outpost")
                with mock.patch.object(ctx.ref, name, side_effect=RuntimeError("boom")):
                    m = views.cargo_view(ctx)
                self.assertEqual(m["trades"], base["trades"], "the log's part stands")
                if lost:
                    self.assertIsNone(m[lost])
        p = self.play().buy()
        ctx = ctx_of(p.st, here="ex-outpost", picked=("Titanium", "Gold"))
        real = ctx.ref.goods_prices
        with mock.patch.object(ctx.ref, "goods_prices", side_effect=lambda n: real(n) if n == "Gold" else 1 / 0):
            m = views.cargo_view(ctx)
        self.assertEqual([c["key"] for c in m["goods"]], ["Gold"], "a card that raises costs that card")
        self.assertEqual(m["goods_from"], "UEX, newest Dec 1")
        ctx = ctx_of(p.st, here="ex-city", picked=("Gold",))
        with mock.patch.object(ctx.ref, "price", side_effect=RuntimeError("boom")):
            s = views.selling_view(ctx)
        self.assertEqual(s["goods"], [])
        with mock.patch.object(ctx.ref, "goods_prices", side_effect=RuntimeError("boom")):
            ctx.f.jump = {"target": "EX_CITY", "selected": p.t, "start": None, "fuel": None}
            t = views.travel_view(ctx)
        self.assertEqual((t["goods_there"], t["dest"]["code"]), ([], "EX_CITY"))
        self.assertEqual([x["what"] for x in views.travel_view(ctx)["goods_there"]], ["Titanium", "Gold"])

    def test_every_estimate_is_for_ship_and_says_est(self):
        p = self.play(sells_table(3)).buy().sell()
        models = [self.cargo(p, picked=("Titanium", "Hydrogen", "Gold"), here="ex-city"), self.cargo(p, here="ex-outpost")]
        fs = [c["for_ship"] for c in models[0]["goods"]] + [r["for_ship"] for r in models[1]["buy_here"]["rows"]]
        self.assertTrue([x for x in fs if x])
        for x in fs:
            self.assertTrue(x is None or x.startswith("est. "), x)
        for m in models:
            others = [t for k in NEW if m[k] for t in texts(m[k])]
            self.assertEqual([t for t in others if "est." in t and t not in fs], [])


if __name__ == "__main__":
    unittest.main()
