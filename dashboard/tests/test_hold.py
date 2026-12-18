"""The hold (plan T964, stage SW2b): `scdash/hold.py`, the rule for what the log says was bought at a commodity
kiosk and not sold (H-H1 to H-H7), tested on trade rows made by hand in the shapes `State.trade` has after stage
SW2a (`auto`, `ship`, `boxes_scu`), with the states of plan 3.3 that `hold.build` decides.

Every id, shop figure and time here is invented.
"""
import json
import time
import unittest

import scdash_testlib as lib  # noqa: F401 - puts dashboard/ on the path, and loads the browser tripwire
from scdash import config, hold
from scdash.words import iso, parse_time

NOW = parse_time("2026-12-18T04:00:00Z")
T = NOW - 3 * 3600
BERYL = "93c8b7df-0000-4000-8000-00000000b001"
GOLD = "e0000101-0000-4000-8000-000000000101"
OX, PISCES, UNKNOWN = "900000000001", "900000000002", "900000000009"
VEH = {OX: {"class": "DRAK_Golem_OX", "name": None}, PISCES: {"class": "ANVL_C8R_Pisces_Rescue", "name": None}}
SHOP = "SCShop_Levski_CargoOffice_Commodities"


def buy(dt, res=BERYL, scu=62.0, price=620000.0, ship=OX, auto=True, result=None, name="Beryl"):
    return {"t": T + dt, "offset": 0, "kind": "commodity_buy", "shop": SHOP, "item": res, "price": price,
            "quantity": "%d.000000 cSCU" % round(scu * 100), "result": result, "at": None, "commodity": name,
            "scu": scu, "per_scu": price / scu, "scu_verified": True, "auto": auto, "ship": ship if auto else None}


def sell(dt, res=BERYL, scu=30.0, boxes="same", verified=False, ship=OX, result=None):
    return {"t": T + dt, "offset": 0, "kind": "commodity_sell", "shop": "SCShop_Pyro_RestStop_Rund_Admin",
            "item": res, "price": 600000.0, "quantity": "%g" % scu if isinstance(scu, float) else "x",
            "result": result, "at": None, "commodity": "Beryl", "scu": scu, "scu_verified": verified, "box": None,
            "auto": True, "mode": "ResourceContainer", "boxes_scu": scu if boxes == "same" else boxes, "ship": ship}


def H(trades, lists=None, lost=None, carried=None, gone=None, now=NOW, vehicles=VEH):
    return hold.build(trades, lists or {}, lost or [], vehicles, carried, gone, now)


def ks(dt, *stacks):
    return {"t": T + dt, "stacks": sorted(float(s) for s in stacks)}


def carried(days, res=BERYL, scu=62.0, left=62.0, cls="DRAK_Golem_OX", sure=True, t=None):
    t = t if t is not None else NOW - days * 86400
    return {"id": hold.lot_id(t, res, "x"), "t": iso(t), "resource": res, "commodity": "Beryl", "scu": scu,
            "left": left, "left_sure": sure, "paid": 620000.0, "per_scu": 10000.0, "place": "Levski", "auto": True,
            "ship": {"class": cls} if cls else None, "sales": [], "session": "earlier"}


class States(unittest.TestCase):
    """Plan 3.3, the states `hold.build` decides."""

    def test_2_and_10_a_counted_buy_makes_a_lot_in_the_kiosks_ship(self):
        b = buy(0)
        out = H([b, buy(10, GOLD, 8.0, 80000.0, ship=PISCES, name="Gold")])
        self.assertEqual(out["lots"][1], {
            "id": hold.lot_id(b["t"], BERYL, b["quantity"]), "t": T, "resource": BERYL, "commodity": "Beryl",
            "scu": 62.0, "left": 62.0, "left_sure": True, "paid": 620000.0, "per_scu": 10000.0, "shop": SHOP,
            "at": None, "place": None, "auto": True, "ship": {"id": OX, "class": "DRAK_Golem_OX", "how": "kiosk"},
            "session": "now", "seen": None, "sales": [], "ended": None})
        self.assertEqual(out["lots"][0]["ship"], {"id": PISCES, "class": "ANVL_C8R_Pisces_Rescue", "how": "kiosk"},
                         "state 10: each lot names its own ship; the newest buy first")
        self.assertEqual((out["more"], out["gone"], out["lost"], out["notes"], out["whole"]), (0, [], [], [], True))
        self.assertRegex(out["lots"][0]["id"], r"^h[0-9a-f]{24}$")
        json.dumps(out, allow_nan=False)

    def test_3_a_matching_list_confirms_the_lot_also_2_seconds_after_the_buy(self):
        for dt in (1.4, 2.0, 300.0):
            lot = H([buy(0)], {OX: ks(dt, 62)})["lots"][0]
            self.assertEqual(lot["seen"], {"t": T + dt, "ok": True, "stacks": [62.0]}, dt)
            self.assertEqual((lot["left"], lot["ended"]), (62.0, None))

    def test_4_a_differing_list_puts_a_doubt_and_changes_nothing(self):
        lot = H([buy(0)], {OX: ks(120, 40)})["lots"][0]
        self.assertEqual(lot["seen"], {"t": T + 120, "ok": False, "stacks": [40.0]})
        self.assertEqual((lot["scu"], lot["left"], lot["left_sure"], lot["ended"]), (62.0, 62.0, True, None))

    def test_5_a_part_sale_whose_line_agrees_is_sure(self):
        for row in (sell(100), sell(100, boxes=None, verified=True), sell(100, boxes=30.005)):
            lot = H([buy(0), row])["lots"][0]
            self.assertEqual((lot["left"], lot["left_sure"]), (32.0, True))
            self.assertEqual(lot["sales"], [{"t": T + 100, "scu": 30.0, "sure": True}])

    def test_6_a_part_sale_whose_line_does_not_agree_is_not_sure(self):
        for row in (sell(100, boxes=None), sell(100, boxes=31.0), sell(100, boxes="30")):
            lot = H([buy(0), row])["lots"][0]
            self.assertEqual((lot["left"], lot["left_sure"]), (32.0, False), row["boxes_scu"])
            self.assertEqual(lot["sales"], [{"t": T + 100, "scu": 30.0, "sure": False}])
        lot = H([buy(0), sell(100, boxes=None), sell(200, scu=10.0)])["lots"][0]
        self.assertEqual((lot["left"], lot["left_sure"]), (22.0, False), "a sure sale after does not make it sure")

    def test_7_a_whole_sale_ends_the_lot(self):
        out = H([buy(0), sell(100, scu=62.0)])
        self.assertEqual((out["lots"], out["gone"], out["lost"]), ([], [], []))

    def test_7_d22_a_sale_that_is_not_sure_never_ends_a_lot(self):
        for row in (sell(100, scu=62.0, boxes=None), sell(100, scu=80.0, boxes=None), sell(100, scu=62.0, boxes=24.0)):
            out = H([buy(0), row])
            lot = out["lots"][0]
            self.assertEqual((lot["left"], lot["left_sure"], lot["ended"]), (0.0, False, None), row["scu"])
            self.assertEqual(lot["sales"], [{"t": T + 100, "scu": 62.0, "sure": False}])
        unsure = [buy(0), sell(100, scu=62.0, boxes=None)]
        self.assertEqual(H(unsure + [sell(200, scu=5.0)])["lots"], [], "a sure sale ends it, finding nothing to take")
        self.assertEqual(len(H(unsure + [sell(200, scu=5.0, boxes=None)])["lots"]), 1, "another unsure one does not")
        out = H(unsure + [buy(150, scu=10.0), sell(200, scu=5.0)])
        self.assertEqual([(x["left"], x["left_sure"]) for x in out["lots"]], [(5.0, True)],
                         "the sure sale ends the emptied lot and takes its amount off the next")
        lid = H(unsure)["lots"][0]["id"]
        self.assertEqual(H(unsure, gone=[lid])["lots"], [], "Not carrying ends it")
        self.assertEqual(H(unsure, lost=[{"vehicle_id": OX, "class": "DRAK_Golem_OX", "t": T + 300}])["lots"], [],
                         "a logged loss of its ship ends it")
        block = hold.summary_block(unsure, [], VEH)
        self.assertEqual([(x["left"], x["left_sure"]) for x in block["lots"]], [(0.0, False)], "the summary keeps it")
        carried_lots = hold.carry([block], NOW)
        self.assertEqual([(x["left"], x["left_sure"]) for x in carried_lots], [(0.0, False)], "carried on")
        self.assertEqual(len(H([], carried=carried_lots)["lots"]), 1)
        self.assertEqual(H([], carried=carried_lots, now=NOW + 8 * 86400)["lots"], [], "the 7 days end it")
        sure_block = hold.summary_block([buy(0), sell(100, scu=62.0)], [], VEH)
        self.assertEqual(sure_block["lots"], [])

    def test_8_a_carried_lot_shows_as_earlier_and_drops_out_after_7_days(self):
        c = carried(2, left=40.0)
        lot = H([], carried=[c])["lots"][0]
        self.assertEqual((lot["id"], lot["t"], lot["session"], lot["left"], lot["place"], lot["shop"]),
                         (c["id"], parse_time(c["t"]), "earlier", 40.0, "Levski", None))
        self.assertEqual(lot["ship"], {"id": None, "class": "DRAK_Golem_OX", "how": "kiosk"})
        self.assertEqual(H([], carried=[carried(7, t=NOW - 7 * 86400 - 1)])["lots"], [], "past 7 days")
        self.assertEqual(len(H([], carried=[carried(7, t=NOW - 7 * 86400)])["lots"]), 1)
        self.assertEqual(H([], carried=[carried(2)], now=None)["lots"], [], "no clock: nothing carried")

    def test_8_a_sale_meets_a_carried_lot_by_class_and_this_sessions_by_id(self):
        rows = [buy(0, scu=20.0, ship=PISCES), sell(100, scu=10.0, ship=OX)]
        out = H(rows, carried=[carried(2)])
        self.assertEqual({(x["session"], x["left"]) for x in out["lots"]}, {("earlier", 52.0), ("now", 20.0)},
                         "the kiosk's ship is a Golem OX: the carried lot of that class first")
        out = H([buy(0, scu=20.0, ship=PISCES), sell(100, scu=10.0, ship=PISCES)], carried=[carried(2)])
        self.assertEqual({(x["session"], x["left"]) for x in out["lots"]}, {("earlier", 62.0), ("now", 10.0)},
                         "the kiosk's ship holds this session's lot: it goes first, though the carried one is older")

    def test_11_an_unknown_ship_and_a_manual_buy(self):
        out = H([buy(0, ship=None), buy(10, auto=False), dict(buy(20), auto=False), buy(30, ship=UNKNOWN)])
        self.assertEqual([x["ship"] for x in out["lots"]],
                         [{"id": UNKNOWN, "class": None, "how": "kiosk"}, None, None, None])
        self.assertEqual([x["auto"] for x in out["lots"]], [True, False, False, True])
        lot = H([buy(0, ship=None)], {OX: ks(10, 62)})["lots"][0]
        self.assertIsNone(lot["seen"], "a lot in an unknown ship is never checked")

    def test_12_a_lost_ship_ends_its_lots(self):
        lost = [{"vehicle_id": OX, "class": "DRAK_Golem_OX", "t": T + 500}]
        out = H([buy(0), buy(10, GOLD, 8.0, ship=PISCES, name="Gold")], lost=lost)
        self.assertEqual([x["resource"] for x in out["lots"]], [GOLD])
        self.assertEqual([(x["resource"], x["ended"]) for x in out["lost"]], [(BERYL, {"why": "lost", "t": T + 500})])
        self.assertEqual(len(H([buy(600)], lost=lost)["lots"]), 1, "bought after the loss: not in that ship")
        out = H([], lost=lost, carried=[carried(2), carried(2, GOLD, cls="ANVL_C8R_Pisces_Rescue")])
        self.assertEqual(([x["resource"] for x in out["lots"]], [x["resource"] for x in out["lost"]]), ([GOLD], [BERYL]),
                         "a carried lot ends by its class")
        out = H([buy(0), sell(600, scu=10.0)], lost=lost)
        self.assertEqual((out["lots"], len(out["lost"])), ([], 1), "a sale after the loss finds no open lot")

    def test_12_two_ships_of_one_class_are_told_apart_by_vehicle_id(self):
        ox2 = "900000000003"
        veh = dict(VEH, **{ox2: {"class": "DRAK_Golem_OX", "name": None}})
        out = H([buy(0)], lost=[{"vehicle_id": ox2, "class": "DRAK_Golem_OX", "t": T + 500}], vehicles=veh)
        self.assertEqual((len(out["lots"]), out["lost"]), (1, []), "the other Golem OX was lost")
        out = H([buy(0, scu=40.0), buy(100, scu=40.0, ship=ox2), sell(200, scu=10.0, ship=ox2)], vehicles=veh)
        self.assertEqual({x["ship"]["id"]: x["left"] for x in out["lots"]}, {OX: 40.0, ox2: 30.0})

    def test_13_a_list_for_a_ship_with_no_lot_gives_one_note(self):
        out = H([], {PISCES: ks(10, 8), OX: ks(20)})
        self.assertEqual(out["notes"], [{"kind": "unnamed", "ship": {"id": PISCES, "class": "ANVL_C8R_Pisces_Rescue"},
                                         "t": T + 10, "stacks": [8.0]}], "an empty list says nothing")
        self.assertEqual(out["lots"], [], "the list never makes a lot")

    def test_16_more_than_twelve_lots(self):
        rows = [buy(i * 10, res="e0000101-0000-4000-8000-%012d" % (i % 4), scu=1.0 + i, name="C%d" % (i % 4))
                for i in range(14)]
        out = H(rows)
        self.assertEqual(([x["scu"] for x in out["lots"]], out["more"]), ([14.0 - i for i in range(12)], 2))
        self.assertEqual(len({x["resource"] for x in out["lots"]}), 4, "the hold cuts no commodity: the press does")

    def test_17_the_trade_list_at_its_cap(self):
        self.assertEqual(hold.MAX_TRADES, config.MAX_TRADES)
        rows = [buy(i, scu=1.0) for i in range(hold.MAX_TRADES)]
        self.assertFalse(H(rows)["whole"])
        self.assertTrue(H(rows[1:])["whole"])


class Rules(unittest.TestCase):
    def test_h_h5_the_list_59_and_61_seconds_after_the_buy(self):
        cases = [(59, (), None), (61, (), False), (59, (62,), True), (61, (62,), True), (2, (), None),
                 (61, (62, 8), False), (61, (30,), False), (59, (30,), None)]
        for dt, stacks, ok in cases:
            lot = H([buy(0)], {OX: ks(dt, *stacks)})["lots"][0]
            self.assertEqual(lot["seen"] and lot["seen"]["ok"], ok, (dt, stacks))
            self.assertEqual((lot["left"], lot["left_sure"], lot["ended"], lot["scu"]), (62.0, True, None, 62.0),
                             "P2: the list changes nothing but `seen`")

    def test_d21_the_dec_7_list_lagging_only_the_newest_of_three_buys(self):
        """Ruling D21, on the Dec 7 log's timings and amounts (invented ids): buys of 20, 40 and 20 SCU of three
        commodities at +104.4, +139.1 and +174.7 s, a list at +176.6 s."""
        a, b, c = BERYL, GOLD, "e0000103-0000-4000-8000-000000000103"
        rows = [buy(104.4, a, 20.0, name="A"), buy(139.1, b, 40.0, name="B"), buy(174.7, c, 20.0, name="C")]

        def oks(*stacks):
            out = H(rows, {OX: ks(176.6, *stacks)})
            self.assertEqual(out["notes"], [])
            self.assertEqual([(x["left"], x["ended"]) for x in out["lots"]], [(20.0, None), (40.0, None), (20.0, None)],
                             "the list changes nothing but `seen`")
            return {x["commodity"]: x["seen"] and x["seen"]["ok"] for x in out["lots"]}
        self.assertEqual(oks(20, 40), {"A": True, "B": True, "C": None}, "the case: after the second buy it matches")
        self.assertEqual(oks(20), {"A": True, "B": None, "C": None}, "lagging two buys: the window's start")
        self.assertEqual(oks(20, 20, 40), {"A": True, "B": True, "C": True}, "not lagging")
        self.assertEqual(oks(40), {"A": False, "B": None, "C": None}, "no moment matches: a doubt on the settled lot")
        self.assertEqual(oks(), {"A": False, "B": None, "C": None})
        self.assertEqual(oks(20, 40, 20, 8), {"A": False, "B": None, "C": None})
        late = H(rows, {OX: ks(234.7, 20, 40)})["lots"]
        self.assertEqual({x["commodity"]: x["seen"]["ok"] for x in late}, {"A": False, "B": False, "C": False},
                         "60 s after the last buy, nothing lags: a doubt on all three")

    def test_d21_a_list_lagging_a_buy_after_a_sale(self):
        rows = [buy(0), sell(500, boxes=30.0), buy(530, GOLD, 8.0, name="Gold")]
        out = H(rows, {OX: ks(532, 32)})
        self.assertEqual({x["commodity"]: x["seen"] and x["seen"]["ok"] for x in out["lots"]}, {"Beryl": True, "Gold": None},
                         "matches after the sale, before the buy")
        out = H(rows, {OX: ks(532, 62)})
        self.assertEqual({x["commodity"]: x["seen"] and x["seen"]["ok"] for x in out["lots"]}, {"Beryl": None, "Gold": None},
                         "matches at the window's start: both changed since")

    def test_h_h5_case_2_a_list_lagging_the_second_buy(self):
        rows = [buy(0, scu=20.0), buy(100, GOLD, 40.0, name="Gold")]
        out = H(rows, {OX: ks(102, 20)})
        seen = {x["resource"]: x["seen"] for x in out["lots"]}
        self.assertEqual(seen, {BERYL: {"t": T + 102, "ok": True, "stacks": [20.0]}, GOLD: None})
        out = H(rows, {OX: ks(102, 25)})
        self.assertEqual({x["resource"]: x["seen"] and x["seen"]["ok"] for x in out["lots"]}, {BERYL: False, GOLD: None},
                         "case 3: the settled lot doubted, the young one never")

    def test_h_h5_a_list_lagging_a_sale_puts_no_doubt(self):
        lot = H([buy(0), sell(500)], {OX: ks(502, 62)})["lots"][0]
        self.assertIsNone(lot["seen"], "the lot was sold from 2 s before: no verdict")
        lot = H([buy(0), sell(500)], {OX: ks(502, 32)})["lots"][0]
        self.assertTrue(lot["seen"]["ok"])
        out = H([buy(0), sell(500, scu=62.0)], {OX: ks(502, 62)})
        self.assertEqual((out["lots"], out["notes"]), ([], []), "a list lagging a whole sale is no unnamed load")

    def test_h_h5_the_newest_list_and_a_lot_bought_after_it(self):
        lot = H([buy(500)], {OX: ks(100, 62)})["lots"][0]
        self.assertIsNone(lot["seen"])
        out = H([buy(0), buy(10, scu=20.0, ship=PISCES)], {OX: ks(100, 62), PISCES: ks(200, 5)})
        self.assertEqual([x["seen"]["ok"] for x in out["lots"]], [False, True], "each ship's own list")

    def test_h_h3_a_sale_larger_than_the_oldest_lot_runs_on(self):
        out = H([buy(0, scu=20.0), buy(100, scu=40.0), sell(200, scu=30.0, ship=None)])
        self.assertEqual([(x["scu"], x["left"]) for x in out["lots"]], [(40.0, 30.0)])
        out = H([buy(0, scu=20.0), buy(100, scu=40.0), sell(200, scu=70.0, ship=None)])
        self.assertEqual(out["lots"], [], "what is over after the last lot changes nothing")

    def test_h_h3_two_ships_one_commodity_the_kiosks_ship_first(self):
        rows = [buy(0, scu=40.0, ship=OX), buy(100, scu=40.0, ship=PISCES)]
        out = H(rows + [sell(200, scu=10.0, ship=PISCES)])
        self.assertEqual({x["ship"]["id"]: x["left"] for x in out["lots"]}, {OX: 40.0, PISCES: 30.0})
        out = H(rows + [sell(200, scu=50.0, ship=PISCES)])
        self.assertEqual({x["ship"]["id"]: x["left"] for x in out["lots"]}, {OX: 30.0}, "then the others")
        out = H(rows + [sell(200, scu=10.0, ship=None)])
        self.assertEqual({x["ship"]["id"]: x["left"] for x in out["lots"]}, {OX: 30.0, PISCES: 40.0}, "oldest first")

    def test_h_h1_a_refused_buy_or_sale_counts_for_nothing(self):
        self.assertEqual(H([buy(0, result="Failure")])["lots"], [])
        self.assertEqual(len(H([buy(0, result="Success")])["lots"]), 1)
        self.assertEqual(H([buy(0), sell(100, result="Failure")])["lots"][0]["left"], 62.0)
        self.assertEqual(H([{"t": T, "kind": "buy", "item": BERYL, "scu": 62.0, "result": None}])["lots"], [],
                         "a shop buy is no lot")

    def test_h_h1_an_unnamed_commodity_is_a_lot_with_a_question_mark(self):
        self.assertEqual(H([buy(0, name=None)])["lots"][0]["commodity"], "?")

    def test_h_h3_no_lot_bought_after_the_sale_and_none_of_another_resource(self):
        self.assertEqual(H([sell(0), buy(100)])["lots"][0]["left"], 62.0)
        self.assertEqual(H([buy(0), sell(100, res=GOLD)])["lots"][0]["left"], 62.0)

    def test_resources_compare_by_id_in_lower_case_never_by_name(self):
        self.assertEqual(H([buy(0, res=BERYL.upper()), sell(100, res=BERYL)])["lots"][0]["left"], 32.0)
        other = "93c8b7df-0000-4000-8000-00000000b002"
        self.assertEqual(H([buy(0), dict(sell(100), item=other)])["lots"][0]["left"], 62.0, "same name, other id")

    def test_a_sale_whose_amount_cannot_be_read_takes_nothing_and_is_not_sure(self):
        for scu in (None, "62", float("nan")):
            lot = H([buy(0), dict(sell(100), scu=scu)])["lots"][0]
            self.assertEqual((lot["left"], lot["left_sure"]), (62.0, False), scu)

    def test_h_h4_gone_ends_a_lot_and_taking_the_id_out_brings_it_back(self):
        rows = [buy(0), sell(100)]
        lid = H(rows)["lots"][0]["id"]
        out = H(rows, gone=[lid, "not an id", 5])
        self.assertEqual((out["lots"], [x["id"] for x in out["gone"]]), ([], [lid]))
        self.assertEqual((out["gone"][0]["left"], out["gone"][0]["sales"], out["gone"][0]["ended"]),
                         (62.0, [], {"why": "gone", "t": None}), "as bought: the ids carry no time")
        self.assertEqual(H(rows, gone=[])["lots"][0]["id"], lid)
        rows = [buy(0, scu=10.0), buy(100, scu=10.0, ship=PISCES), sell(200, scu=10.0, ship=None)]
        first = H(rows[:2])["lots"][1]["id"]
        out = H(rows, gone=[first])
        self.assertEqual((out["lots"], [x["id"] for x in out["gone"]]), ([], [first]),
                         "a sale goes to the lots the user still carries, not to one taken off")
        c = carried(2)
        self.assertEqual([x["id"] for x in H([], carried=[c], gone=[c["id"]])["gone"]], [c["id"]], "carried too")

    def test_h_h2_the_id_is_the_same_from_the_states_row_and_a_summarys_row(self):
        b = buy(0.123)
        from_state = hold.lot_id(b["t"], b["item"], b["quantity"])
        from_summary = hold.lot_id(iso(b["t"]), b["item"].upper(), b["quantity"])
        self.assertEqual(from_state, from_summary)
        self.assertEqual(H([b])["lots"][0]["id"], from_state)
        self.assertEqual(hold.summary_block([b], [], VEH)["lots"][0]["id"], from_state)
        self.assertNotEqual(hold.lot_id(b["t"] + 0.001, BERYL, b["quantity"]), from_state, "to the millisecond")
        self.assertNotEqual(hold.lot_id(b["t"], BERYL, "6201.000000 cSCU"), from_state)
        self.assertIsNone(hold.lot_id(None, BERYL, "x"))

    def test_every_input_as_junk(self):
        deep = []
        for _ in range(10000):
            deep = [deep]
        junk = [None, 5, "x", True, 1.5, float("nan"), deep, {"a": deep}, [None, "x", 5, deep, {}],
                [{"kind": "commodity_buy", "t": "x", "item": 5, "scu": "62", "result": []},
                 {"kind": "commodity_buy", "t": float("inf"), "item": BERYL, "scu": float("nan")},
                 dict(buy(0), scu=1e400), dict(buy(0), item="x" * 10 ** 6), dict(buy(0), ship=True),
                 dict(sell(10), boxes_scu=float("nan"), ship=[1]), dict(buy(1), commodity="Be\x1bryl\u202e" + "y" * 500)]]
        for value in junk:
            for args in ((value, {}, [], VEH, None, None, NOW), ([buy(0)], value, value, value, value, value, value),
                         (value,) * 7):
                out = hold.build(*args)
                self.assertEqual(set(out), {"lots", "more", "gone", "lost", "notes", "whole"})
                json.dumps(out, allow_nan=False)
            hold.summary_block(value, value, value, value)
            hold.clean_block(value)
            hold.carry(value, NOW)
            hold.carry([value], value)
        lots = sorted(H(junk[-1])["lots"], key=lambda x: len(x["commodity"]))
        self.assertEqual([(x["commodity"][:5], len(x["commodity"])) for x in lots], [("Beryl", 5), ("Beryl", 80)],
                         "two rows make lots (the same buy twice is one lot: one id): the text cleaned and cut")
        self.assertIsNone(lots[0]["ship"], "a ship id that is a bool is no ship")
        start = time.monotonic()
        out = H([buy(0)] * 10 ** 6, {str(i): ks(1, 62) for i in range(10 ** 5)}, [{"t": T}] * 10 ** 6,
                [carried(2)] * 10 ** 6, ["x"] * 10 ** 6)
        self.assertLess(time.monotonic() - start, 5.0, "every walk is bounded")
        self.assertFalse(out["whole"])
        bad = [dict(buy(0), scu=s) for s in (0, -1, "62", None, float("inf"))] + [dict(buy(0), t=t) for t in ("x", -1)]
        self.assertEqual(H(bad)["lots"], [], "no lot without an amount above 0 and a time")


if __name__ == "__main__":
    unittest.main()
