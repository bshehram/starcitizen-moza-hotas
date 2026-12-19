"""Plan T964 stage SW2a (H-E1 to H-E5, H-S1 to H-S4): the commodity kiosk's lines and the state.

events.py reads three kiosk lines it ignored before, `kiosk_ship` (the ship a kiosk loads into),
`kiosk_item` (one line of the kiosk's list of boxes) and `kiosk_location` (the place the list was for),
and the commodity buy and sell lines gain `auto_loading`, `boxes_scu` and (a sale) `mode`. state.py keeps
the kiosk's block (`kiosk`), the newest list of each ship (`kiosk_lists`), the user's ships logged
destroyed (`lost`), and puts `auto`, `ship`, `mode` and `boxes_scu` on the commodity trade rows.

samples/kiosk/kiosk_hold.log is made of invented lines in the shapes of the plan's F1, F4, F5 and F14
(invented ids, shops from the reference table, invented amounts); it sits in a folder of its own, so
that the tests that replay every sample (views_baseline.py) do not take it up.
"""
import dataclasses
import json
import unittest

import scdash_testlib as lib
from scdash import events as E, pipeline
from scdash import state as S
from scdash.state import State
from scdash.words import iso

SAMPLE = "kiosk/kiosk_hold.log"
K = "CEntityComponentCommodityUIProvider"
V, W = "900000000101", "900000000102"
# the fixture's playerId, shopId and kioskId values: no kiosk or commodity event may carry one
LINE_IDS = ("900000000003", "900000000104", "900000000105", "900000000106", "900000000107")
BERYL = "93c8b7df-d6ac-4b4f-a115-b0e3afc238b8"
T0 = "<2026-12-01T10:00:00.000Z> "


def parse(*texts):
    """Lines (each after the time prefix) through a fresh parser: the events they make."""
    p = E.EventParser()
    p.begin(b'<2026-12-01T10:00:00.000Z> BackupNameAttachment=" Build(1) 01 Dec 26 (02 00 00)"')
    data = [(T0 + t).encode("utf-8") for t in texts]
    p.lines(data, [k * 1000 for k in range(len(data))])
    p.flush()
    return p.take()


def one(text):
    evs = parse(text)
    return evs[0] if len(evs) == 1 else (None if not evs else evs)


SHIP = "[Notice] <%s::LoadSelectedShipBindings> Sending VehicleCargoDataRequest for vehicleEntityId[%%s] [Team_CoreGameplayFeatures][Shops][UI]" % K
ITEM = ("[Notice] <%s::AddPlayerCommodityItem> AddingCommodityBox - playerId[900000000003] shopId[900000000104] "
        "shopName[%%s] commodityName[%%s] Cargo Box Data:  %%s [Team_CoreGameplayFeatures][Shops][UI]" % K)
LOC = "[Notice] <%s::ClSetSelectedPlayerLocationInfo> Selecting location with item(s) for LocationId[%%s] [Team_CoreGameplayFeatures][Shops]" % K
BUY = ("[Notice] <%s::SendCommodityBuyRequest> Sending SShopCommodityBuyRequest - playerId[900000000003] "
       "shopId[900000000104] shopName[SCShop_Levski_CargoOffice_Commodities] kioskId[900000000105] price[954180.000000] "
       "shopPricePerCentiSCU[153.899994] resourceGUID[%s] %%s quantity[6200.000000 cSCU] Cargo Box Data: %%s "
       "[Team_CoreGameplayFeatures][Shops][UI]" % (K, BERYL))
SELL = ("[Notice] <%s::SendCommoditySellRequest> Sending SShopCommoditySellRequest - playerId[900000000003] "
        "shopId[900000000106] shopName[SCShop_Pyro_RestStop_Rund_Admin] kioskId[900000000107] amount[1257732.000000] "
        "resourceGUID[%s] %%s quantity[62] %%s Cargo Box Data:  %%s [Team_CoreGameplayFeatures][Shops][UI]" % (K, BERYL))


def pairs(*p):
    return " ".join("[boxSize[%s] | unitAmount[%s]]" % x for x in p)


class KioskEventsTest(unittest.TestCase):
    """H-E1 to H-E5 on real-shaped lines and on their hostile forms."""

    def test_he1_the_ship_line(self):
        ev = one(SHIP % V)
        self.assertEqual((ev.kind, ev.vehicle_id), ("kiosk_ship", V))
        self.assertIsInstance(ev.vehicle_id, str)
        other = ("[Notice] <%s::LoadSelectedShipBindings> %s::LoadSelectedShipBindings SoftLock_Terminal_x [900000000110]: "
                 "Getting location manager from m_svLinkedLocationManagerId[900000000111] to determine if loading area "
                 "exists [Team_CoreGameplayFeatures][Shops][UI]" % (K, K))
        self.assertIsNone(one(other))
        for bad in ("9" * 10000, "9" * 21, "12a4", "", "-5"):
            self.assertIsNone(one(SHIP % bad), bad[:30])
        self.assertEqual(one(SHIP % ("9" * 20)).vehicle_id, "9" * 20)

    def test_he2_the_list_line(self):
        ev = one(ITEM % ("SCShop_Levski_CargoOffice_Commodities", "", pairs(("2", 31))))
        self.assertEqual((ev.kind, ev.shop, ev.name, ev.boxes),
                         ("kiosk_item", "SCShop_Levski_CargoOffice_Commodities", None, ((2.0, 31),)))
        ev = one(ITEM % ("SCShop_CommEx_TDD_NewBabbage", "", pairs(("8", 3), ("1", 2), ("0.5", 1))))
        self.assertEqual(ev.boxes, ((8.0, 3), (1.0, 2), (0.5, 1)))
        self.assertTrue(all(type(b) is float and type(n) is int for b, n in ev.boxes))
        # a line with no pair, or a size that is no number, is no event
        self.assertIsNone(one(ITEM % ("SCShop_X", "", "")))
        self.assertIsNone(one(ITEM % ("SCShop_X", "", pairs(("1.2.3", 4)))))
        self.assertIsNone(one(ITEM % ("SCShop_X", "", pairs(("2", 4), ("1.2.3", 4)))))   # one bad pair: no total
        # 500 pairs: at most KIOSK_MAX_PAIRS kept, in order
        ev = one(ITEM % ("SCShop_X", "", pairs(*[(str(k + 1), 1) for k in range(500)])))
        self.assertEqual(len(ev.boxes), E.KIOSK_MAX_PAIRS)
        self.assertEqual(ev.boxes[0], (1.0, 1))
        # a control character in commodityName is taken out; a name is cut like any name
        ev = one(ITEM % ("SCShop_X", "Ber\x1b[31myl\x07", pairs(("2", 1))))
        self.assertEqual(ev.name, "Ber[31myl")
        ev = one(ITEM % ("SCShop_X", "A" * 2100, pairs(("2", 1))))
        self.assertIsNone(ev)                       # the pair is past MAX_TEXT: no event
        ev = one(ITEM % ("SCShop_X", "A" * 900, pairs(("2", 1))))
        self.assertEqual(len(ev.name), E.MAX_FIELD)
        # the shop's own offer list (LoadShopInventoryData) is a shop_offer, never a kiosk_item
        offer = ("[Notice] <%s::LoadShopInventoryData::<lambda_1>::operator ()> AddingCommodityBox - playerId[1] "
                 "shopId[2] shopName[SCShop_X] commodityName[ResourceType.Waste] Available Box Sizes:  boxSize[1] "
                 "boxSize[2] [Team_CoreGameplayFeatures][Shops][UI]" % K)
        self.assertEqual(one(offer).kind, "shop_offer")

    def test_he3_the_location_line(self):
        ev = one(LOC % V)
        self.assertEqual((ev.kind, ev.location_id), ("kiosk_location", V))
        self.assertEqual(one(LOC % "0").location_id, "0")
        err = ("[Error] <%s::ClSetSelectedPlayerLocationInfo> entityId[%s] was not found in location data! We should "
               "always find a location when explicitly looking for one [Team_CoreGameplayFeatures][Shops]" % (K, V))
        self.assertIsNone(one(err))
        for bad in ("9" * 10000, "9" * 21, "x"):
            self.assertIsNone(one(LOC % bad))

    def test_he4_the_buy_line(self):
        ev = one(BUY % ("autoLoading[1]", "boxSize[2.000000] | unitAmount[31]"))
        self.assertEqual((ev.shop, ev.resource_id, ev.price, ev.quantity),
                         ("SCShop_Levski_CargoOffice_Commodities", BERYL, 954180.0, "6200.000000 cSCU"))
        self.assertEqual((ev.auto_loading, ev.boxes_scu), (True, 62.0))
        self.assertIs(one(BUY % ("autoLoading[0]", "boxSize[2.000000] | unitAmount[31]")).auto_loading, False)
        for flag in ("", "autoLoading[2]", "autoLoading[]", "autoLoading[true]"):
            self.assertIsNone(one(BUY % (flag, "boxSize[2.000000] | unitAmount[31]")).auto_loading, flag)
        ev = one(BUY % ("autoLoading[1]", ""))
        self.assertIsNone(ev.boxes_scu)
        self.assertEqual(ev.price, 954180.0)       # a buy with no box data is still a buy
        ev = one(BUY % ("autoLoading[1]", "boxSize[1.2.3] | unitAmount[31]"))
        self.assertEqual((ev.kind, ev.boxes_scu), ("commodity_buy", None))
        ev = one(BUY % ("autoLoading[1]", "boxSize[2.000000] | unitAmount[31] boxSize[1.2.3] | unitAmount[1]"))
        self.assertEqual((ev.kind, ev.boxes_scu), ("commodity_buy", None))   # a total with a bad pair is no total

    def test_he4_the_sell_line(self):
        ev = one(SELL % ("autoLoading[1]", "transactionMode[ResourceContainer]", pairs(("2", 31))))
        self.assertEqual((ev.amount, ev.quantity, ev.box), (1257732.0, "62", "31 x 2"))
        self.assertEqual((ev.auto_loading, ev.mode, ev.boxes_scu), (True, "ResourceContainer", 62.0))
        ev = one(SELL % ("autoLoading[0]", "transactionMode[Entities]", ""))
        self.assertEqual((ev.auto_loading, ev.mode, ev.boxes_scu, ev.box), (False, "Entities", None, None))
        ev = one(SELL % ("", "", pairs(("8", 3), ("1", 2))))
        self.assertEqual((ev.auto_loading, ev.mode, ev.boxes_scu, ev.box), (None, None, 26.0, "3 x 8"))
        ev = one(SELL % ("autoLoading[1]", "transactionMode[%s]" % ("M\x1b" * 300), pairs(("2", 1))))
        self.assertEqual(ev.mode, "M" * E.MAX_MODE)
        ev = one(SELL % ("autoLoading[1]", "transactionMode[]", pairs(("2", 1))))
        self.assertIsNone(ev.mode)

    def test_he4_new_fields_come_last_with_defaults(self):
        names = [f.name for f in dataclasses.fields(E.CommodityBuy)]
        self.assertEqual(names[-2:], ["auto_loading", "boxes_scu"])
        self.assertEqual([f.name for f in dataclasses.fields(E.CommoditySell)][-4:], ["box", "auto_loading", "mode", "boxes_scu"])
        old = E.CommodityBuy("s", 1, 2.0, "shop", BERYL, 10.0, "100.000000 cSCU")
        self.assertEqual((old.auto_loading, old.boxes_scu), (None, None))
        old = E.CommoditySell("s", 1, 2.0, "shop", BERYL, 10.0, "1", None)
        self.assertEqual((old.auto_loading, old.mode, old.boxes_scu), (None, None, None))
        d = old.to_dict()
        for k in ("auto_loading", "mode", "boxes_scu"):
            del d[k]
        self.assertEqual(E.event_from_dict(d), old)  # an older dict reads as before

    def test_he5_no_line_id_and_no_exception(self):
        evs = pipeline.read_whole(lib.sample_path(SAMPLE), lib.NAMES).events
        mine = [ev for ev in evs if ev.kind.startswith("kiosk_") or ev.kind.startswith("commodity_")]
        self.assertEqual(sorted({ev.kind for ev in mine}),
                         ["commodity_buy", "commodity_sell", "kiosk_item", "kiosk_location", "kiosk_ship"])
        for ev in mine:
            text = json.dumps(ev.to_dict())
            for i in LINE_IDS:
                self.assertNotIn(i, text, ev.kind)
            for f in ("playerId", "shopId", "kioskId", "player_id", "shop_id", "kiosk_id"):
                self.assertNotIn(f, ev.to_dict())
        # hostile lines: no exception, no Unreadable from these handlers
        hostile = [SHIP % ("9" * 10000), ITEM % ("S" * 3000, "\x00" * 10, pairs(*[("9" * 30, 9999999999)] * 500)),
                   LOC % ("0" * 5000), BUY % ("autoLoading[" + "1" * 5000, "boxSize[" + "9" * 40),
                   SELL % ("autoLoading[1]", "transactionMode[" + "x" * 5000, pairs(*[("1", 1)] * 500))]
        for text in hostile:
            for ev in parse(text):
                self.assertNotEqual(ev.kind, "unreadable")
                self.assertLess(len(json.dumps(ev.to_dict())), 4000)

    def test_a_kiosk_item_survives_its_dict(self):
        ev = one(ITEM % ("SCShop_X", "", pairs(("2", 31), ("1", 2))))
        back = E.event_from_dict(json.loads(json.dumps(ev.to_dict())))
        self.assertEqual(back, ev)
        self.assertEqual(back.boxes, ((2.0, 31), (1.0, 2)))


def head():
    s = "s"
    return [E.SessionStart(s, 0, 0.0, s, None, None), E.Character(s, 1, 0.5, "900000000003", True),
            E.Login(s, 2, 1.0, "Pilot_Example"), E.JoinServer(s, 3, 2.0, "x"), E.Spawned(s, 4, 3.0)]


def run(*evs):
    st = State(lib.NAMES)
    for ev in head() + list(evs):
        st.apply(ev)
    return st


def buy(off, t, auto=True, scu=10.0):
    return E.CommodityBuy("s", off, t, "SCShop_Levski_CargoOffice_Commodities", BERYL, 1000.0,
                          "%.6f cSCU" % (scu * 100), auto, scu)


def sell(off, t, auto=True, mode="ResourceContainer", scu=10.0):
    return E.CommoditySell("s", off, t, "SCShop_Pyro_RestStop_Rund_Admin", BERYL, 2000.0, "%d" % scu, None,
                           auto, mode, scu)


class KioskStateTest(unittest.TestCase):
    """H-S1 to H-S3 on invented events."""

    def test_hs1_a_list_for_the_ship_and_none_for_another_place(self):
        st = run(E.KioskShip("s", 10, 100.0, V), E.KioskItem("s", 11, 101.0, "x", None, ((2.0, 31),)),
                 E.KioskItem("s", 12, 101.0, "x", None, ((8.0, 3), (1.0, 2))), E.KioskLocation("s", 13, 101.0, V))
        self.assertEqual(st.kiosk_lists, {V: {"t": 101.0, "stacks": [26.0, 62.0]}})
        self.assertEqual(st.kiosk, {"ship": V, "ship_t": 100.0, "items": []})
        st.apply(E.KioskItem("s", 14, 102.0, "x", None, ((2.0, 5),)))
        st.apply(E.KioskLocation("s", 15, 102.5, "0"))
        self.assertEqual(st.kiosk_lists, {V: {"t": 101.0, "stacks": [26.0, 62.0]}})   # no list for `0`
        self.assertEqual(st.kiosk, {"ship": V, "ship_t": 100.0, "items": []})        # the ship stays
        st.apply(E.KioskLocation("s", 16, 103.0, V))                                 # an empty list now
        self.assertEqual(st.kiosk_lists[V], {"t": 103.0, "stacks": []})

    def test_hs1_no_list_without_a_ship_line(self):
        st = run(E.KioskItem("s", 11, 101.0, "x", None, ((2.0, 31),)), E.KioskLocation("s", 13, 101.0, V))
        self.assertEqual(st.kiosk_lists, {})

    def test_hs1_bounds(self):
        evs = [E.KioskShip("s", 10, 100.0, V)] + [E.KioskItem("s", 11 + k, 100.5, "x", None, ((1.0, k + 1),))
                                                  for k in range(50)]
        st = run(*evs)
        self.assertEqual(len(st.kiosk["items"]), S.MAX_KIOSK_ITEMS)
        evs = []
        for k in range(10):
            vid = "90000000020%d" % k
            evs += [E.KioskShip("s", 100 + 2 * k, 200.0 + k, vid), E.KioskLocation("s", 101 + 2 * k, 200.5 + k, vid)]
        evs += [E.KioskShip("s", 200, 300.0, "900000000203"), E.KioskLocation("s", 201, 300.5, "900000000203")]
        st = run(*evs)
        self.assertEqual(len(st.kiosk_lists), S.MAX_KIOSK_LISTS)
        # the two oldest went; the ship recorded again moved to the newest place
        self.assertEqual(list(st.kiosk_lists), ["90000000020%d" % k for k in (2, 4, 5, 6, 7, 8, 9, 3)])

    def test_hs1_resets(self):
        ship = E.KioskShip("s", 10, 100.0, V)
        lst = E.KioskLocation("s", 11, 100.5, V)
        st = run(ship, lst, E.KioskShip("s", 12, 110.0, V), E.KioskItem("s", 13, 110.5, "x", None, ((2.0, 1),)))
        st.apply(E.Spawned("s", 14, 120.0))                                      # a respawn
        self.assertEqual(st.kiosk, {"ship": None, "ship_t": None, "items": []})
        self.assertIn(V, st.kiosk_lists)
        st = run(ship, lst, E.FrontEnd("s", 12, 110.0, "x"))                    # back to the menu
        self.assertEqual(st.session["game"], "menu")
        self.assertEqual(st.kiosk["ship"], None)
        self.assertIn(V, st.kiosk_lists)
        st.apply(E.SessionStart("t", 0, 200.0, "t", None, None))                 # a new launch
        self.assertEqual((st.kiosk["ship"], st.kiosk_lists, st.lost), (None, {}, []))

    def test_hs2_the_900_second_rule(self):
        st = run(E.KioskShip("s", 10, 100.0, V), buy(11, 1000.0), buy(12, 1000.001), sell(13, 1000.0),
                 sell(14, 1000.001))
        self.assertEqual([r["ship"] for r in st.trade], [V, None, V, None])
        st = run(E.KioskShip("s", 10, 100.0, V), buy(11, 101.0, auto=False), buy(12, 102.0, auto=None),
                 sell(13, 103.0, auto=False), sell(14, 104.0, auto=None))
        self.assertEqual([(r["auto"], r["ship"]) for r in st.trade],
                         [(False, None), (None, None), (False, V), (None, V)])
        st = run(buy(11, 101.0), sell(12, 102.0))                               # no ship line at all
        self.assertEqual([r["ship"] for r in st.trade], [None, None])

    def test_hs2_the_rows_keys(self):
        st = run(E.KioskShip("s", 10, 100.0, V), buy(11, 101.0), sell(12, 102.0))
        b, s_ = st.trade
        self.assertEqual({k: b[k] for k in ("auto", "ship")}, {"auto": True, "ship": V})
        self.assertNotIn("mode", b)
        self.assertNotIn("boxes_scu", b)
        self.assertEqual({k: s_[k] for k in ("auto", "mode", "boxes_scu", "ship")},
                         {"auto": True, "mode": "ResourceContainer", "boxes_scu": 10.0, "ship": V})

    def test_hs3_the_lost_ships(self):
        def hit(off, t, vid, owner, lf, lt, cls="DRAK_Golem_OX", reason="Combat"):
            return E.VehicleDestroyed("s", off, t, cls, vid, owner, reason, lf, lt, "PU_Example_Pilot", "900000000120")
        st = run(hit(10, 100.0, V, "900000000003", 0, 1), hit(11, 101.0, V, "900000000003", 1, 2),
                 hit(12, 102.0, W, "900000000999", 0, 2), hit(13, 103.0, "900000000104", "900000000003", 0, 2,
                                                              "ANVL_C8R_Pisces", "SelfDestruct"))
        self.assertEqual(st.lost, [{"vehicle_id": V, "class": "DRAK_Golem_OX", "t": 101.0},
                                   {"vehicle_id": "900000000104", "class": "ANVL_C8R_Pisces", "t": 103.0}])
        st = run(*[hit(10 + k, 100.0 + k, "90000000030%02d" % k, "900000000003", 0, 2) for k in range(25)])
        self.assertEqual(len(st.lost), S.MAX_LOST)
        self.assertEqual(st.lost[0]["vehicle_id"], "9000000003005")

    def test_to_dict(self):
        st = run(E.KioskShip("s", 10, 100.0, V), E.KioskItem("s", 11, 100.5, "x", None, ((2.0, 3),)),
                 E.KioskLocation("s", 12, 100.5, V))
        d = st.to_dict()
        self.assertEqual(d["kiosk"]["ship"], V)
        self.assertEqual(d["kiosk_lists"][V]["stacks"], [6.0])
        self.assertIsInstance(d["kiosk_lists"][V]["t"], str)
        self.assertEqual(d["lost"], [])
        json.dumps(d)


class KioskSampleTest(unittest.TestCase):
    """The fixture log through the pipeline (done-when 1)."""

    @classmethod
    def setUpClass(cls):
        cls.reader = pipeline.read_whole(lib.sample_path(SAMPLE), lib.NAMES)
        cls.data = lib.sample_bytes(SAMPLE)

    def line(self, ev):
        return self.data.count(b"\n", 0, ev.offset) + 1

    def test_the_lists_line_by_line(self):
        st = State(lib.NAMES)
        seen = {}
        for ev in self.reader.events:
            st.apply(ev)
            if ev.kind == "kiosk_location":
                seen[self.line(ev)] = {k: list(v["stacks"]) for k, v in st.kiosk_lists.items()}
        self.assertEqual(seen[11], {V: []})                          # the ship chosen, nothing in it
        self.assertEqual(seen[16], {V: [40.0]})                      # a list after a buy
        self.assertEqual(seen[19], {V: []})                          # the lag: empty 2 s after a buy
        self.assertEqual(seen[22], {V: [50.0]})                      # both buys, 8 s later
        self.assertEqual(seen[27], {V: [50.0]})                      # `LocationId[0]`: no list recorded
        self.assertEqual(seen[30], {V: [50.0], W: [14.0]})           # a second ship's list: one line, one stack
        self.assertEqual(seen[34], {W: [14.0], V: [50.0]})           # before the sale
        self.assertEqual(seen[39], {W: [14.0], V: []})               # an empty list after the sale
        self.assertEqual(list(seen[39]), [W, V])                     # the newest list last

    def test_the_end_state(self):
        st = self.reader.state
        self.assertEqual(st.kiosk_lists, {W: {"t": st.kiosk_lists[W]["t"], "stacks": [14.0]},
                                          V: {"t": st.kiosk_lists[V]["t"], "stacks": []}})
        self.assertEqual([x["vehicle_id"] for x in st.lost], [V])        # destroyed once; another's not
        self.assertEqual(st.kiosk, {"ship": None, "ship_t": None, "items": []})   # the quit left the world
        rows = [(r["kind"], r["scu"], r["auto"], r["ship"], r.get("mode"), r.get("boxes_scu")) for r in st.trade]
        self.assertEqual(rows, [("commodity_buy", 40.0, True, V, None, None),
                                ("commodity_buy", 10.0, True, V, None, None),
                                ("commodity_buy", 2.0, False, None, None, None),    # manual: no ship
                                ("commodity_sell", 50.0, True, V, "ResourceContainer", 50.0),
                                ("commodity_buy", 10.0, True, None, None, None)])   # 901 s after the ship line

    def test_hs4_nothing_that_exists_changes(self):
        """The same log without the kiosk lines and without the new fields gives the same trade rows
        (their old keys), `bought` and feed lines."""
        new = {"commodity_buy": ("auto_loading", "boxes_scu"), "commodity_sell": ("auto_loading", "mode", "boxes_scu")}
        old_evs = []
        for ev in self.reader.events:
            if ev.kind.startswith("kiosk_"):
                continue
            d = ev.to_dict()
            for k in new.get(ev.kind, ()):
                del d[k]
            old_evs.append(E.event_from_dict(d))
        a, b = State(lib.NAMES), State(lib.NAMES)
        for ev in self.reader.events:
            a.apply(ev)
        for ev in old_evs:
            b.apply(ev)
        added = {"auto", "ship", "mode", "boxes_scu"}
        strip = lambda rows: [{k: v for k, v in r.items() if k not in added} for r in rows]
        self.assertEqual(strip(a.trade), strip(b.trade))
        self.assertEqual(len(a.trade), 5)
        self.assertEqual(a.bought, b.bought)
        self.assertEqual(list(a.feed), list(b.feed))
        da, db = a.to_dict(), b.to_dict()
        for k in ("kiosk", "kiosk_t", "kiosk_lists", "lost", "trade", "session"):
            da.pop(k), db.pop(k)
        self.assertEqual(da, db)



class KioskTimeTest(unittest.TestCase):
    """Plan T998 M-R3 (stage MG4): `State.kiosk_t`, the event time of the newest commodity-kiosk line of any of
    four kinds, for the view rule `kiosk`; None at the start and wherever `kiosk` is reset; in the state's dict
    as `kiosk_t`. Invented lines and ids."""

    OFFER = ("[Notice] <%s::LoadShopInventoryData::<lambda_1>::operator ()> AddingCommodityBox - playerId[1] "
             "shopId[2] shopName[SCShop_X] commodityName[ResourceType.Waste] Available Box Sizes:  boxSize[1] "
             "boxSize[2] [Team_CoreGameplayFeatures][Shops][UI]" % K)

    def test_none_at_the_start(self):
        self.assertIsNone(State(lib.NAMES).kiosk_t)
        self.assertIsNone(run().kiosk_t)
        self.assertIsNone(run().to_dict()["kiosk_t"])

    def test_each_of_the_four_kinds_sets_it_to_its_own_time(self):
        for ev in (E.KioskShip("s", 10, 100.0, V), E.KioskItem("s", 10, 100.0, "x", None, ((2.0, 3),)),
                   E.KioskLocation("s", 10, 100.0, V), E.ShopOffer("s", 10, 100.0, "SCShop_X", "ResourceType.Waste")):
            with self.subTest(ev.kind):
                st = run(E.KioskShip("s", 9, 50.0, W), ev)
                self.assertEqual(st.kiosk_t, 100.0)
                st.apply(E.GameVersion("s", 11, 130.0, "4.10"))          # a later line of another kind
                self.assertEqual(st.kiosk_t, 100.0, "only a kiosk line moves it")

    def test_the_newest_wins_whatever_its_kind(self):
        st = run(E.KioskShip("s", 10, 100.0, V), E.KioskItem("s", 11, 100.5, "x", None, ((2.0, 1),)),
                 E.KioskLocation("s", 12, 101.0, V), E.ShopOffer("s", 13, 140.0, "SCShop_X", "ResourceType.Waste"))
        self.assertEqual(st.kiosk_t, 140.0)
        st.apply(E.KioskItem("s", 14, 150.0, "x", None, ((1.0, 1),)))
        self.assertEqual(st.kiosk_t, 150.0)

    def test_an_offer_list_with_no_ship_line_sets_it_and_makes_no_feed_line(self):
        """The Dec 7 shape (ruling d of the stage's brief): the offer list loads, and no ship line follows."""
        offer = one(self.OFFER)
        self.assertEqual(offer.kind, "shop_offer")
        st = run()
        before = len(st.feed)
        lines = st.apply(dataclasses.replace(offer, session="s", offset=20, t=200.0))
        self.assertEqual(st.kiosk_t, 200.0)
        self.assertEqual(lines, [])
        self.assertEqual(len(st.feed), before)
        self.assertIsNone(st.kiosk["ship"], "the kiosk's ship is not touched")

    def test_a_respawn_and_leaving_the_world_clear_it(self):
        st = run(E.ShopOffer("s", 10, 100.0, "SCShop_X", "ResourceType.Waste"))
        st.apply(E.Spawned("s", 11, 120.0))                                       # a respawn
        self.assertIsNone(st.kiosk_t)
        st = run(E.KioskShip("s", 10, 100.0, V), E.FrontEnd("s", 11, 110.0, "x"))  # back to the menu
        self.assertEqual(st.session["game"], "menu")
        self.assertIsNone(st.kiosk_t)
        st = run(E.KioskLocation("s", 10, 100.0, V))
        st.apply(E.SessionStart("t", 0, 200.0, "t", None, None))                  # a new launch
        self.assertIsNone(st.kiosk_t)

    def test_the_dict_carries_it(self):
        st = run(E.KioskItem("s", 10, 100.0, "x", None, ((2.0, 3),)))
        d = st.to_dict()
        self.assertEqual(d["kiosk_t"], iso(100.0))
        self.assertIsInstance(d["kiosk_t"], str)
        self.assertEqual(list(d).index("kiosk_t"), list(d).index("kiosk") + 1, "beside `kiosk`")
        json.dumps(d)


if __name__ == "__main__":
    unittest.main()
