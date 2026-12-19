"""Plan T964 stage SW4: the model of "sell what you carry" (Cargo's `desk.hold`, H-M1 to H-M11).

Cargo's `desk.hold`, the sell pin's `run`, the desk's own part with no ship, and Cargo's older sell lines for a
carried commodity, from a `hints["trade"]` built here by hand in the shape SW3's service fills (plan T964 section 7:
plan T943's hint with `hold`, `hold.build`'s answer, and in `answer` the keys `for.holds`, `for.ship_how` and
`sell`, the reader's `sell --json` as the trim keeps it). Every lot, answer and figure is invented; the place names
are the plans' examples. One test for each state of plan 3.3 (1 to 20), each row of H-M2's state table, the
examples of 5.7, and the properties P11, P12, P14, P16, P18 and P19. H-M10 as the lead's ruling D20 has it: a
stock level 1 gets no note; an old lead gets "Read 11h ago: the kiosk may pay less now, ..." when H-M7 gave none.

Review T977's findings B and C (fix round T978): the model asks the service's own functions what a press asks
about (`tradedesk.hold_groups`, `asked_holds`, `safe_commodity`, `scu_arg`), and takes the answer's
`best_confirmed` only when its row is `ok` on two origins or more (`NotAskedTest`, `BestConfirmedTest`).

`hold_cargo_model()` gives Cargo's model for one load with sell rows in hand (a row on two origins, rows on one,
a stock note, a `yours`): stage SW5's page test imports it.

Run: `python -m unittest test_views_hold` from `dashboard/tests`.
"""
import copy
import unittest
from unittest import mock

import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_views_desk as TD
import test_views_trade as TV
from scdash import tradedesk, views

RES, RES2 = "93c8b7df-d6ac-4b4f-a115-b0e3afc238b8", "a1000000-0000-4000-8000-000000000002"
SHIPS = {"DRAK_Golem_OX": "Drake Golem OX", "ANVL_C8R_Pisces_Rescue": "Anvil C8R Pisces Rescue"}
NOW, ASKED_T = TD.NOW, TD.ASKED_T          # the answer at 7:01 AM, the build 3 minutes later
BUY_T = ASKED_T - 7 * 60                   # 6:54 AM
SUB = "From the log's kiosk buys and sales; the log cannot see the cargo grid."
SRC_CD = {"kind": "cd", "text": "CargoDeck's prices, checked, before fees", "sub": "minutes assumed, no fuel counted"}
ASKED = {"text": "Asked 7:01 AM", "age": "3 min ago", "stale": False}
TWO = "this is the highest price two sources agree on."
OLD_LEAD = "Read 11h ago: the kiosk may pay less now, and less as your load goes in."


def K(n):
    return "r%024x" % (500 + n)


def lot(n=1, commodity="Beryl", res=RES, scu=62.0, left=None, per=10000.0, t=BUY_T, sure=True, ship="DRAK_Golem_OX",
        auto=True, seen=None, sales=(), session="now", place=None):
    """A lot as `hold.build` gives it (plan H-H2, with SW2b's `place`)."""
    return {"id": "h%024x" % n, "t": t, "resource": res, "commodity": commodity, "scu": scu,
            "left": scu if left is None else left, "left_sure": sure, "paid": scu * per, "per_scu": per,
            "shop": None, "at": "EX_LEVSKI" if session == "now" else None, "place": place, "auto": auto,
            "ship": {"id": 900000000001 if session == "now" else None, "class": ship, "how": "kiosk"} if ship else None,
            "session": session, "seen": seen, "sales": list(sales), "ended": None}


def hold(*lots, notes=(), gone=(), lost=(), whole=True, more=0):
    return {"lots": list(lots), "more": more, "gone": list(gone), "lost": list(lost), "notes": list(notes), "whole": whole}


def srow(rank, place, price, origins=("UEX", "scan"), age_h=0.9, verdict="ok", notes=(), stock=None, demand=None,
         minutes=18.0, jumps=0, system="Stanton", detail=None, source="UEX"):
    """A CargoDeck row of the sell answer, as H-T5 and the trim (H-V4) have it, with its key (H-N1)."""
    return {"rank": rank, "place": place, "system": system, "terminal": None, "price": price, "source": source,
            "ts_utc": "2026-12-17T15:00:00Z", "age_h": age_h, "origins": list(origins), "stock": stock,
            "demand": demand, "takes": 62.0, "fetch": 1.0, "minutes": minutes, "jumps": jumps, "auto_load": True,
            "verdict": verdict, "detail": detail, "notes": list(notes), "ours": None, "key": K(rank)}


def orow(rank, place, price, origins=("UEX",), age_h=2.0, flags=(), notes=("one source",), stock=None):
    """One of the reader's own sell rows (H-T5's `rows`)."""
    r = srow(rank, place, price, origins, age_h, notes=notes, stock=stock)
    for k in ("source", "verdict", "detail", "ours"):
        del r[k]
    r.update(src="UEX", age_mark=None, flags=list(flags), key=K(50 + rank))
    return r


def stock(level):
    return {"level": level, "name": "?", "src": "UEX", "age_h": 1.0}


def cd_rows():
    return [srow(1, "Rod's Fuel 'N Supplies", 20000, ("UEX",), 11.0, notes=["one source"], stock=stock(1),
                 jumps=1, system="Pyro"),
            srow(2, "Everus Harbor", 18900, ("UEX", "scan"), 0.9, minutes=31.0, stock=stock(4)),
            srow(3, "Port Tressler", 18100, ("scan",), 5.0, notes=["one source", "one scan"], demand=40.0,
                 minutes=12.0, stock=stock(6)),
            srow(4, "Area18", 17600, ("UEX",), 2.0, verdict="differs", detail="ours 15,000, 2h", notes=["one source"]),
            srow(5, "Seraphim Station", 9000, ("UEX", "SCTT"), 1.0)]


def part(rows=None, own=(), cd_state="ok", bc=2, bs=1, commodity="Beryl"):
    return {"commodity": commodity, "key": commodity.lower(), "scu": 62.0, "illegal": False,
            "cargodeck": {"state": cd_state, "reason": None if cd_state == "ok" else "network", "note": None,
                          "asked_utc": "2026-12-17T15:01:10Z", "age_min": 0.0, "patch": "4.10.3", "total": 22,
                          "best_confirmed": bc, "best_single": bs, "passed": 5, "left_out": {},
                          "rows": cd_rows() if rows is None else rows},
            "rows": list(own), "passed": len(own), "left_out": {}}


def answer(parts=None, holds=None, routes=True, sell_exit=0, reason=None, ship_how=None):
    """The answer in hand (desk.json schema 2, H-V5): plan T943's, with `for.holds` and `sell`."""
    parts = [part()] if parts is None else parts
    a = TD.answer()
    if not routes:
        a.update(routes=None, market=None)
    a["for"]["holds"] = holds if holds is not None else [{"resource": RES, "commodity": "Beryl", "scu": 62.0}]
    a["for"]["ship_how"] = ship_how
    a["sell"] = {"exit": sell_exit, "obj": {"command": "sell", "holds": parts}} if sell_exit in (0, 4) else \
        {"exit": sell_exit, "obj": None, "reason": reason}
    return a


def hint(h, ans=None, ship="Drake Golem OX", ship_how="aboard", **kw):
    t = TD.hint(ans, **kw)
    t.update(hold=h, ship=ship, ship_how=ship_how)
    return t


# The examples, key for key (invented figures; the plan's H-M3 example is row 1, with D20's notes).
ROW1 = {"key": K(1), "rank": 1, "place": "Rod's Fuel 'N Supplies", "system": "Pyro", "here": False, "price": "20,000",
        "age": "11h", "age_tone": "warn", "src": "UEX", "fetch": "1,240,000", "takes": None, "gain": "+620,000",
        "gain_tone": None, "trip": "18 min", "jump": True,
        "check": {"verdict": "ok", "tone": "warn", "detail": "UEX alone", "notes": []}, "yours": None, "pinned": False}
ROW2 = {"key": K(2), "rank": 2, "place": "Everus Harbor", "system": "Stanton", "here": False, "price": "18,900",
        "age": "57m", "age_tone": None, "src": "UEX + scan", "fetch": "1,171,800", "takes": None, "gain": "+551,800",
        "gain_tone": None, "trip": "31 min", "jump": False,
        "check": {"verdict": "ok", "tone": None, "detail": None, "notes": []}, "yours": None, "pinned": False}
ROW3 = {"key": K(3), "rank": 3, "place": "Port Tressler", "system": "Stanton", "here": False, "price": "18,100",
        "age": "5h", "age_tone": None, "src": "scan", "fetch": "724,000", "takes": "takes 40 of 62 SCU",
        "gain": "+324,000", "gain_tone": None, "trip": "12 min", "jump": False,
        "check": {"verdict": "ok", "tone": "warn", "detail": "scan alone", "notes": ["nearly full then"]},
        "yours": None, "pinned": False}
ROW4 = {"key": K(4), "rank": 4, "place": "Area18", "system": "Stanton", "here": True, "price": "17,600",
        "age": "2h", "age_tone": None, "src": "UEX", "fetch": "1,091,200", "takes": None, "gain": "+471,200",
        "gain_tone": None, "trip": "18 min", "jump": False,
        "check": {"verdict": "differs", "tone": "warn", "detail": "ours 15,000, 2h", "notes": ["one source"]},
        "yours": None, "pinned": False}
PASSED = "Rank 1, Rod's Fuel 'N Supplies at 20,000, rests on UEX alone, 11h old; " + TWO
GROUP = {"id": "h%024x" % 1, "commodity": "Beryl", "amount": "62 SCU", "amount_sure": True, "of": None, "sold": None,
         "bought": "Bought 6:54 AM at Levski", "earlier": False, "paid": "620,000", "per_scu": "10,000",
         "ship": "Drake Golem OX", "ship_note": None, "check": None, "can_dismiss": True,
         "state": "ok", "note": None, "note_kind": None, "note_tone": None, "source": SRC_CD, "asked": ASKED,
         "best": ROW2, "best_note": PASSED, "rows": [ROW1, ROW3, ROW4], "more": 1}


class Case(TD.Case):
    def ctx(self, trade=None, **kw):
        ctx = super().ctx(trade, **kw)
        ctx.ref.ship = lambda cls=None, name=None: {"name": SHIPS[cls]} if cls in SHIPS else None   # this ctx's own ref
        return ctx

    def cargo(self, t, **kw):
        return views.cargo_view(self.ctx(t, **kw))

    def hold(self, t, **kw):
        return self.cargo(t, **kw)["desk"]["hold"]

    def group(self, t, **kw):
        return self.hold(t, **kw)["lots"][0]


def hold_cargo_model():
    """Cargo's model for one load (62 SCU Beryl, bought 6:54 AM at Levski, listed by the kiosk) with its sell rows
    in hand: Everus Harbor on two origins leads, Rod's Fuel 'N Supplies on one passed over (an old price), Port
    Tressler on one scan with "takes 40 of 62 SCU" and the stock note "nearly full then", Area18 that differs, and
    a `yours` on Everus Harbor (a logged sale there of 30 SCU at 7:00 AM). For SW5's page test."""
    ctx = Case().ctx(hint(hold(lot(seen={"t": BUY_T + 2, "ok": True, "stacks": [62.0]})), answer()))
    ctx.state.trade.append({"kind": "commodity_sell", "result": "Success", "item": RES, "scu": 30.0,
                            "scu_verified": True, "price": 608580.0, "t": ASKED_T - 60, "shop": None, "at": "EX_EVERUS",
                            "commodity": "Beryl", "quantity": "3000.000000 cSCU"})
    return views.cargo_view(ctx)


# ---------------------------------------------------------------------------- the examples of 5.7, compared whole

class ExamplesTest(Case):
    def test_h_m1_and_h_m2(self):
        note = {"kind": "unnamed", "ship": {"id": 900000000002, "class": "DRAK_Golem_OX"}, "t": BUY_T + 300, "stacks": [8.0]}
        self.assertEqual(self.hold(hint(hold(lot(), notes=[note]), answer())), {
            "lots": [GROUP], "more": 0, "gone": None, "sub": SUB,
            "notes": [{"kind": "unnamed", "tone": "warn",
                       "text": "A kiosk at 6:59 AM listed 1 load in the Drake Golem OX (8 SCU) the log cannot name."}]})

    def test_h_m3_the_plans_row(self):
        self.assertEqual(self.group(hint(hold(lot()), answer()))["rows"][0], ROW1)

    def test_h_m7_a_lead_with_one_source(self):
        rows = [srow(1, "Everus Harbor", 18900, ("UEX",), 11.0, notes=["one source"]), srow(2, "Area18", 18000, ("UEX",))]
        g = self.group(hint(hold(lot()), answer([part(rows, bc=None, bs=1)])))
        self.assertEqual((g["best"]["rank"], g["best_note"]),
                         (1, "No price is backed by a second source: this one is UEX's alone, 11h old."))

    def test_h_m7_no_row_passes(self):
        rows = [srow(1, "Everus Harbor", 18900, verdict="differs"), srow(2, "Area18", 18000, verdict="unknown")]
        g = self.group(hint(hold(lot()), answer([part(rows, bc=None, bs=None)])))
        self.assertEqual((g["best"]["rank"], g["best_note"], [r["rank"] for r in g["rows"]]),
                         (1, "None of these rows passes the check.", [2]))

    def test_h_m7_the_readers_own_rows(self):
        own = [orow(1, "Everus Harbor", 19000, ("UEX",), 11.0), orow(2, "Area18", 18000, ("UEX", "SCTT"), 1.0)]
        g = self.group(hint(hold(lot()), answer([part([], own, cd_state="failed")])))
        self.assertEqual((g["source"], g["note"], g["note_tone"], g["best"]["rank"], g["best_note"]),
                         ({"kind": "own", "text": "The reader's own prices, before fees",
                           "sub": "minutes assumed, no fuel counted"},
                          "CargoDeck did not answer (network); these are the reader's own prices.", "warn", 2,
                          "Rank 1, Everus Harbor at 19,000, rests on UEX alone, 11h old; " + TWO))
        self.assertEqual((g["best"]["check"], g["best"]["flags"], g["rows"][0]["flags"]),
                         (None, ["one source"], ["one source"]))
        alone = self.group(hint(hold(lot()), answer([part([], own[:1], cd_state="failed")])))
        self.assertEqual(alone["best_note"], "No price is backed by a second source: this one is UEX's alone, 11h old.")

    def test_h_m9_yours(self):
        g = hold_cargo_model()["desk"]["hold"]["lots"][0]
        self.assertEqual(g["best"]["yours"], "The kiosk paid you 20,286 a SCU here at 7:00 AM, as logged.")
        self.assertEqual([r["yours"] for r in g["rows"]], [None, None, None])

    def test_h_m10_and_d20(self):
        rows = [srow(1, "Rod's Fuel 'N Supplies", 24000, ("UEX", "scan"), 11.0, stock=stock(1))]
        g = self.group(hint(hold(lot()), answer([part(rows, bc=1, bs=1)])))
        self.assertEqual((g["best"]["check"]["notes"], g["best_note"]), ([], OLD_LEAD))
        fresh = self.group(hint(hold(lot()), answer([part([dict(rows[0], age_h=5.0)], bc=1, bs=1)])))
        self.assertEqual(fresh["best_note"], None)

    def test_h_m5_a_sell_pin(self):
        pin = {"key": K(2), "at": "2026-12-17T07:03:00-08:00", "source": "sell", "asked": TD.ASKED,
               "legs": [{"commodity": "Beryl", "load": 62.0,
                         "buy": {"place": "Levski", "system": None, "terminal": None, "price": 10000.0,
                                 "ts": TD.utc(BUY_T), "src": "log"},
                         "sell": {"place": "Everus Harbor", "system": "Stanton", "terminal": None, "price": 18900.0,
                                  "ts": None, "src": "UEX"}}],
               "done": {"buy": TD.utc(BUY_T), "sell": None}, "check": {"verdict": "ok"}, "cost": 620000.0,
               "net": 551800.0, "minutes": 31.0, "per_hour": None}
        m = self.cargo(hint(hold(lot()), answer(), pin=pin))
        self.assertEqual(m["run"], {
            "title": "Sell 62 SCU Beryl at Everus Harbor", "pinned": "Pinned 7:03 AM",
            "source": "The log's buy; CargoDeck's price, checked",
            "steps": [{"what": "buy", "state": "done", "text": "Buy 62 SCU Beryl", "place": "Levski", "system": "?",
                       "price": "10,000", "age": "10m", "src": "log", "here": False, "done": "Bought 6:54 AM, as logged"},
                      {"what": "sell", "state": "now", "text": "Sell 62 SCU Beryl", "place": "Everus Harbor",
                       "system": "Stanton", "price": "18,900", "age": "57m", "src": "UEX + scan", "here": False,
                       "done": None}],
            "cost": "620,000", "over_balance": False, "net": "+551,800",
            "net_how": "by the listed price, less the log's buy, before fees", "check": ROW2["check"],
            "changed": None, "finished": False})
        self.assertTrue(m["desk"]["hold"]["lots"][0]["best"]["pinned"])
        bare = self.cargo(hint(hold(lot()), None, pin=pin))["run"]       # no answer: the pinned copy
        self.assertEqual((bare["steps"][1]["price"], bare["net"], bare["changed"], bare["net_how"]),
                         ("18,900", "+551,800", None, "by the listed price, less the log's buy, before fees"))


# ---------------------------------------------------------------------------- plan 3.3, states 1 to 20

class StatesTest(Case):
    def test_01_nothing_known(self):
        self.assertIsNone(self.hold(hint(hold())))
        self.assertNotIn("hold", self.cargo(TD.hint())["desk"])          # H-M6: no `hold` in the hint, no key

    def test_02_bought_not_sold_and_09_after_a_restart(self):
        t = hint(hold(lot()))
        g = self.group(t)
        self.assertEqual({k: g[k] for k in ("amount", "bought", "paid", "per_scu", "ship", "state", "note", "note_kind")},
                         {"amount": "62 SCU", "bought": "Bought 6:54 AM at Levski", "paid": "620,000",
                          "per_scu": "10,000", "ship": "Drake Golem OX", "state": "ask",
                          "note": "A press of the desk's button asks where this sells.", "note_kind": "ask"})
        self.assertEqual(self.hold(t), self.hold(copy.deepcopy(t)))      # the hold is the log's: built again, the same

    def test_03_the_kiosk_listed_it(self):
        g = self.group(hint(hold(lot(seen={"t": BUY_T + 1.4, "ok": True, "stacks": [62.0]}))))
        self.assertEqual(g["check"], {"tone": None, "text": "The kiosk listed 62 SCU in this ship at 6:54 AM"})

    def test_04_the_kiosk_list_differs(self):
        g = self.group(hint(hold(lot(seen={"t": BUY_T + 360, "ok": False, "stacks": [40.0]})), answer()))
        self.assertEqual(g["check"], {"tone": "warn",
                                      "text": "A kiosk at 7:00 AM listed other cargo in this ship (40 SCU); the log says 62."})
        self.assertEqual((g["state"], g["best"]["rank"]), ("ok", 2))

    def test_05_sold_in_part_sure(self):
        g = self.group(hint(hold(lot(left=32.0, sales=[{"t": BUY_T + 300, "scu": 30.0, "sure": True}])), answer()))
        self.assertEqual((g["amount"], g["of"], g["sold"], g["paid"], g["best"]["fetch"], g["best"]["gain"]),
                         ("32 SCU", "of 62", "30 sold 6:59 AM, as logged", "320,000", "604,800", "+284,800"))

    def test_06_sold_in_part_not_sure(self):
        g = self.group(hint(hold(lot(left=32.0, sure=False, sales=[{"t": BUY_T + 300, "scu": 30.0, "sure": False}])),
                            answer()))
        self.assertEqual((g["amount"], g["amount_sure"], g["of"], g["sold"], g["paid"], g["per_scu"]),
                         ("?", False, "of 62", "a sale of 30 as logged", "?", "10,000"))
        for r in [g["best"]] + g["rows"]:
            self.assertEqual((r["fetch"], r["takes"], r["gain"]), ("?", "?", "?"))
            self.assertNotEqual(r["price"], "?")

    def test_07_sold_whole(self):
        self.assertIsNone(self.hold(hint(hold(), answer())))

    def test_08_bought_in_an_earlier_session(self):
        g = self.group(hint(hold(lot(session="earlier", t=BUY_T - 86400, place="Levski"))))
        self.assertEqual((g["bought"], g["earlier"]), ("Bought Dec 16 at Levski", True))

    def test_10_in_another_ship(self):
        g = self.group(hint(hold(lot(ship="ANVL_C8R_Pisces_Rescue"))))
        self.assertEqual((g["ship"], g["ship_note"]),
                         ("Anvil C8R Pisces Rescue", "in the Anvil C8R Pisces Rescue; you are in the Drake Golem OX"))
        self.assertIsNone(self.group(hint(hold(lot(ship="ANVL_C8R_Pisces_Rescue"))), seated=False)["ship_note"])

    def test_11_ship_unknown(self):
        self.assertEqual([(g["ship"], g["ship_note"]) for g in (self.group(hint(hold(lot(ship=None)))),
                                                                  self.group(hint(hold(lot(ship=None, auto=False)))))],
                         [("?", None), ("?", "bought with manual loading: the log does not say where the boxes are")])

    def test_12_the_ship_was_lost(self):
        dead = dict(lot(), ended={"why": "lost", "t": BUY_T + 400})
        self.assertEqual(self.hold(hint(hold(lost=[dead]))), {
            "lots": [], "more": 0, "gone": None, "sub": SUB,
            "notes": [{"kind": "lost", "tone": "warn",
                       "text": "62 SCU Beryl was in the Drake Golem OX, destroyed 7:00 AM (as logged)"}]})

    def test_13_cargo_not_from_a_kiosk(self):
        note = {"kind": "unnamed", "ship": {"id": 9, "class": "DRAK_Golem_OX"}, "t": BUY_T, "stacks": [16.0, 16.0, 16.0]}
        self.assertEqual(self.hold(hint(hold(notes=[note])))["notes"][0]["text"],
                         "A kiosk at 6:54 AM listed 3 loads in the Drake Golem OX (48 SCU in all) the log cannot name.")

    def test_14_not_carrying_and_the_undo(self):
        self.assertTrue(self.group(hint(hold(lot())))["can_dismiss"])
        t = hint(hold(lot()))
        t["replay"] = True
        self.assertFalse(self.group(t)["can_dismiss"])
        gone = self.hold(hint(hold(gone=[dict(lot(), ended={"why": "gone", "t": None})])))
        self.assertEqual(gone["gone"], {"id": "h%024x" % 1, "text": "Taken off the desk: 62 SCU Beryl, bought 6:54 AM"})

    def test_15_commodity_not_named(self):
        g = self.group(hint(hold(lot(commodity="?")), answer()))
        self.assertEqual((g["commodity"], g["state"], g["note"], g["best"], g["rows"]),
                         ("?", "unnamed", "The reference table does not name this commodity.", None, []))

    def test_16_more_loads_than_a_press_asks_about(self):
        lots = [lot(i, "C%d" % i, "a1000000-0000-4000-8000-%012d" % i, per=1000.0 * (10 - i)) for i in range(1, 9)]
        h = self.hold(hint(hold(*lots, more=2)))
        self.assertEqual([(g["commodity"], g["state"]) for g in h["lots"]],
                         [("C1", "ask"), ("C2", "ask"), ("C3", "ask")] + [("C%d" % i, "not_asked") for i in (4, 5, 6)])
        self.assertEqual((h["more"], h["lots"][3]["note"]),
                         (4, "Not asked about: a press asks for the three largest loads."))

    def test_17_the_trade_list_at_its_cap(self):
        self.assertEqual(self.hold(hint(hold(lot(), whole=False)))["notes"],
                         [{"kind": "cap", "tone": None, "text": "Trades before ? are no longer in the list."}])

    def test_18_the_desk_off(self):
        self.assertIsNone(self.cargo(hint(hold(lot()), answer(), enabled=False))["desk"])

    def test_19_no_ship_known(self):
        d = self.cargo(hint(hold(lot()), None, ship=None, ship_how=None), seated=False)["desk"]
        self.assertEqual({k: d[k] for k in ("state", "can_ask", "ask_word", "note", "note_kind", "note_tone", "best",
                                             "rows", "own", "market")},
                         {"state": "never", "can_ask": True, "ask_word": "Find routes",
                          "note": "No ship known yet: a press asks where your load sells.", "note_kind": "no_ship",
                          "note_tone": None, "best": None, "rows": [], "own": None, "market": None})
        self.assertEqual((d["for"]["ship"], d["for"]["ship_how"], d["for"]["hold"]), (None, "no ship known", "?"))  # M-M6
        rows = [dict(r, minutes=None) for r in cd_rows()]
        d = self.cargo(hint(hold(lot()), answer([part(rows)], routes=False), ship=None, ship_how=None),
                       seated=False)["desk"]
        self.assertEqual((d["state"], d["can_ask"], d["note"]),
                         ("never", True, "No ship known yet: routes need one; this answer is where your load sells."))
        g = d["hold"]["lots"][0]
        self.assertEqual((g["state"], g["best"]["trip"], g["best"]["jump"]), ("ok", "?", False))
        bare = self.cargo(hint(hold(), None, ship=None, ship_how=None), seated=False)["desk"]
        self.assertEqual((bare["can_ask"], bare["note"]), (True, TD.NO_SHIP))   # plan T998 M-M6 (False and
                                                                                # "Sit in a ship once: ..." until MG3)

    def test_19_no_ship_and_a_hold_with_a_margins_answer(self):
        """Plan T998 M-M6 with a hold: the answer of a press with no ship (sell, margins and market, no `routes`)
        is in hand, the hold's sentence stays (H-M11), and the hold's rows are drawn as before."""
        a = answer(routes=False)
        a.update(schema=3, margins=TD.margins_part(), market=TD.answer()["market"])
        a["for"].update(ship=None, system="Pyro")
        d = self.cargo(hint(hold(lot()), a, ship=None, ship_how=None), seated=False)["desk"]
        self.assertEqual((d["state"], d["can_ask"], d["ask_word"], d["asked"]["text"], d["note"], d["note_tone"]),
                         ("ok", True, "Ask again", "Asked 7:01 AM",
                          "No ship known yet: routes need one; this answer is where your load sells.", None))
        self.assertEqual((d["best"], d["rows"], d["own"], d["for"]["ship"], d["for"]["ship_how"]),
                         (None, [], None, None, "no ship known"))
        self.assertEqual(d["hold"]["lots"][0]["state"], "ok")

    def test_19_how_the_ship_was_found(self):
        for how in ("on the kiosk", "last aboard", "last flown"):
            d = self.cargo(hint(hold(lot()), None, ship_how=how), seated=False)["desk"]
            self.assertEqual(d["for"]["ship_how"], how)
            d = self.cargo(hint(hold(lot()), answer(ship_how=how), ship_how=how), seated=False)["desk"]
            self.assertEqual(d["for"]["ship_how"], how)

    def test_20_an_old_price_and_the_stock(self):
        rows = [srow(1, "Rod's Fuel 'N Supplies", 20000, ("UEX",), 11.0, notes=["one source"], stock=stock(1)),
                srow(2, "Everus Harbor", 18900, stock=stock(1)),
                srow(3, "Port Tressler", 18100, stock=stock(6)),
                srow(4, "Area18", 17600, verdict="no stock", stock=stock(7)),
                srow(5, "Seraphim Station", 17000, stock=stock(7))]
        g = self.group(hint(hold(lot()), answer([part(rows, bc=2)])))
        made = {r["rank"]: r for r in [g["best"]] + g["rows"]}
        self.assertEqual([(made[n]["age_tone"], made[n]["check"]["notes"]) for n in (1, 2, 3, 4)],
                         [("warn", []), (None, []), (None, ["nearly full then"]), (None, [])])
        self.assertEqual(g["best_note"], PASSED)            # D20's sentence only where H-M7 gave none
        five = self.group(hint(hold(lot()), answer([part(rows[4:], bc=5)])))
        self.assertEqual(five["best"]["check"]["notes"], ["full then"])


# ---------------------------------------------------------------------------- H-M2's state table

class GroupStateTest(Case):
    def state(self, t):
        g = self.group(t)
        return g["state"], g["note"], g["note_tone"], g["source"], g["best"] is None

    def test_unnamed(self):
        self.assertEqual(self.state(hint(hold(lot(commodity="?")), answer()))[:2],
                         ("unnamed", "The reference table does not name this commodity."))

    def test_not_asked(self):
        lots = [lot(i, "C%d" % i, "a1000000-0000-4000-8000-%012d" % i) for i in range(1, 5)]
        self.assertEqual(self.hold(hint(hold(*lots), answer()))["lots"][3]["state"], "not_asked")

    def test_ask(self):
        self.assertEqual(self.state(hint(hold(lot()), answer(holds=[]))),
                         ("ask", "A press of the desk's button asks where this sells.", None, None, True))

    def test_failed(self):
        t = hint(hold(lot()), answer(sell_exit=2, reason="trade.py: no such command 'sell'"))
        self.assertEqual(self.state(t), ("failed", "Could not ask where this sells at 7:01 AM: trade.py: no such command "
                                         "'sell'", "warn", None, True))

    def test_none(self):
        self.assertEqual(self.state(hint(hold(lot()), answer([part([])]))),
                         ("none", "No auto-loading station or city is known to buy this.", None, None, True))

    def test_ok(self):
        self.assertEqual(self.state(hint(hold(lot()), answer()))[:4], ("ok", None, None, SRC_CD))
        own = [orow(1, "Everus Harbor", 19000)]
        self.assertEqual(self.state(hint(hold(lot()), answer([part([], own)])))[:3],
                         ("ok", "CargoDeck listed no auto-loading station or city for this; these are the reader's own "
                          "prices.", "warn"))


# ---------------------------------------------------------------------------- the properties

class PropertiesTest(Case):
    def test_p11_order_kept_and_the_lead(self):
        rows = [srow(1, "Rod's Fuel 'N Supplies", 24000, verdict="differs", detail="ours 20,000"),
                srow(2, "Area18", 20000, ("UEX",), notes=["one source"]), srow(3, "Everus Harbor", 18900)]
        g = self.group(hint(hold(lot()), answer([part(rows, bc=3, bs=2)])))
        self.assertEqual((g["best"]["rank"], [r["rank"] for r in g["rows"]], g["best_note"]),
                         (3, [1, 2], "Rank 1, Rod's Fuel 'N Supplies at 24,000, does not pass the check (differs); " + TWO))

    def test_p12_totals_follow_the_hold(self):
        a = self.group(hint(hold(lot()), answer()))
        b = self.group(hint(hold(lot(left=32.0, sales=[{"t": BUY_T + 60, "scu": 30.0, "sure": True}])), answer()))
        for x, y in zip([a["best"]] + a["rows"], [b["best"]] + b["rows"]):
            self.assertEqual(x["price"], y["price"])
            self.assertNotEqual((x["fetch"], x["gain"]), (y["fetch"], y["gain"]))
        self.assertEqual((b["best"]["fetch"], b["best"]["gain"]), ("604,800", "+284,800"))

    def test_p14_an_age_never_fresher(self):
        for minutes in (0, 20, 600):
            g = self.group(hint(hold(lot()), answer()), now=ASKED_T + minutes * 60)
            self.assertEqual(g["rows"][0]["age"], "%dh" % int(11 + minutes / 60))
        self.assertEqual(self.group(hint(hold(lot()), answer()), now=ASKED_T - 600)["rows"][0]["age"], "11h")

    def test_p16_one_sell_place_on_cargo(self):
        p = TV.Trade(self.ref()).buy()                   # Titanium bought at the outpost: Cargo's `trade.best` names it
        t_ok = hint(hold(lot(commodity="Titanium", res=TV.TI)),
                    answer([part(commodity="Titanium")], holds=[{"resource": TV.TI, "commodity": "Titanium", "scu": 62.0}]))
        t_ask = hint(hold(lot(commodity="Titanium", res=TV.TI)))
        for kw in ({"picked": ("Titanium",)}, {"here": "ex-outpost"}):
            models = {}
            for name, t in (("ok", t_ok), ("ask", t_ask)):
                ctx = TV.ctx_of(p.st, **kw)
                ctx.trade = t
                models[name] = views.cargo_view(ctx)
            ok, ask = models["ok"], models["ask"]
            self.assertEqual(ok["desk"]["hold"]["lots"][0]["state"], "ok")
            if "picked" in kw:
                self.assertTrue(ask["trade"]["best"])
                self.assertEqual(ok["trade"]["best"], [])
                self.assertIsNotNone(ask["goods"][0]["sell"])
                self.assertEqual((ok["goods"][0]["sell"], ok["goods"][0]["margin"], ok["goods"][0]["for_ship"]),
                                 (None, None, None))
                self.assertEqual(ask["desk"]["hold"]["lots"][0]["note"],
                                 "A press of the desk's button asks where this sells. Cargo's other prices are the UEX "
                                 "snapshot of Nov 26.")
            else:
                self.assertIn("Titanium", [r["what"] for r in ask["buy_here"]["rows"]])
                self.assertNotIn("Titanium", [r["what"] for r in (ok["buy_here"] or {"rows": []})["rows"]])
            self.assertEqual(ok["trade"]["bought"], ask["trade"]["bought"])        # D16: the lead stays

    def test_p18_stock_moves_no_rank_verdict_tone_or_best(self):
        rows = [srow(1, "Rod's Fuel 'N Supplies", 24000, ("UEX", "scan"), 11.0), srow(2, "Everus Harbor", 18900),
                srow(3, "Area18", 18000)]
        bare = self.group(hint(hold(lot()), answer([part(copy.deepcopy(rows), bc=1)])))
        for r, level in zip(rows, (1, 7, 6)):
            r["stock"] = stock(level)
        withs = self.group(hint(hold(lot()), answer([part(rows, bc=1)])))
        self.assertEqual((bare["best_note"], withs["best_note"]), (OLD_LEAD, OLD_LEAD))
        for x, y in zip([bare["best"]] + bare["rows"], [withs["best"]] + withs["rows"]):
            self.assertEqual({k: v for k, v in x.items() if k != "check"}, {k: v for k, v in y.items() if k != "check"})
            self.assertEqual({k: v for k, v in x["check"].items() if k != "notes"},
                             {k: v for k, v in y["check"].items() if k != "notes"})
        self.assertEqual([r["check"]["notes"] for r in [withs["best"]] + withs["rows"]],
                         [[], ["full then"], ["nearly full then"]])

    def test_p19_no_figure_after_fees(self):
        g = self.group(hint(hold(lot()), answer()))
        self.assertTrue(g["source"]["text"].endswith("before fees"))
        own = self.group(hint(hold(lot()), answer([part([], [orow(1, "Area18", 18000)])])))
        self.assertTrue(own["source"]["text"].endswith("before fees"))
        self.assertNotIn("after", repr(g))


class NotAskedTest(Case):
    """Review T977 finding B: what a press asks about is the service's own rule (H-V2), so a load it will not send
    never reads "A press of the desk's button asks where this sells.", before or after a press, and with no ship
    a press that can only be refused (409, "no ship known yet") is not offered."""
    NAME = "Not asked about: the desk cannot send this name to the trade reader."
    AMOUNT = "Not asked about: the log does not say how much of this is left."
    PAST = "Not asked about: a press asks for the three largest loads."
    ASK = "A press of the desk's button asks where this sells."
    # three of the reference table's names fail the command line's rule [seen, T977]; "=" would split NAME=SCU
    REFUSED = ("E'tam", "Xa'Pyen", 'CO<font size="%d">2</font>', "Be=ryl")

    def test_a_name_the_service_does_not_send(self):
        for name in self.REFUSED:
            for ans in (None, answer(parts=[], holds=[])):      # before a press, and after one that left it out
                g = self.group(hint(hold(lot(commodity=name, res=RES2)), ans))
                self.assertEqual((g["state"], g["note"], g["note_kind"], g["note_tone"], g["best"], g["rows"]),
                                 ("not_asked", self.NAME, "not_asked", None, None, []), (name, ans is None))

    def test_no_ship_and_only_such_a_load_offers_no_press(self):
        """Since plan T998 M-M6 a press is offered all the same (it asks margins and the market); until MG3 this
        case offered none and said "Sit in a ship once: ..."."""
        d = self.cargo(hint(hold(lot(commodity="E'tam", res=RES2)), None, ship=None, ship_how=None),
                       seated=False)["desk"]
        self.assertEqual((d["can_ask"], d["note"], d["note_kind"]), (True, TD.NO_SHIP, "no_ship"))
        self.assertEqual(d["hold"]["lots"][0]["state"], "not_asked")
        d = self.cargo(hint(hold(lot(commodity="E'tam", res=RES2), lot(2)), None, ship=None, ship_how=None),
                       seated=False)["desk"]               # beside a load the service sends, the press is offered
        self.assertEqual((d["can_ask"], d["note"], [g["state"] for g in d["hold"]["lots"]]),
                         (True, "No ship known yet: a press asks where your load sells.", ["not_asked", "ask"]))

    def test_the_next_load_does_not_take_its_place(self):
        """As `asked_holds`: of the three largest, the one the service cannot send is left off, and the fourth
        largest stays unasked."""
        lots = [lot(1, "E'tam", RES2, per=9000.0)] + [
            lot(i, "C%d" % i, "a1000000-0000-4000-8000-%012d" % (10 + i), per=1000.0 * (8 - i)) for i in (2, 3, 4)]
        h = self.hold(hint(hold(*lots)))
        self.assertEqual([(g["commodity"], g["state"], g["note"]) for g in h["lots"]],
                         [("E'tam", "not_asked", self.NAME), ("C2", "ask", self.ASK), ("C3", "ask", self.ASK),
                          ("C4", "not_asked", self.PAST)])

    def test_no_amount_to_send(self):
        """Ruling D22: a lot whose sale was not proven has 0 left, not sure; the service sends no amount for it."""
        g = self.group(hint(hold(lot(left=0.0, sure=False, sales=[{"t": BUY_T + 60, "scu": 62.0, "sure": False}])),
                            None))
        self.assertEqual((g["amount"], g["state"], g["note"]), ("?", "not_asked", self.AMOUNT))
        d = self.cargo(hint(hold(lot(left=0.0, sure=False)), None, ship=None, ship_how=None), seated=False)["desk"]
        self.assertEqual((d["can_ask"], d["note"]), (True, TD.NO_SHIP))      # M-M6 (False until MG3)

    def test_the_same_answer_as_the_service_for_every_name(self):
        for name in self.REFUSED + ("Beryl", "Laranite (Raw)", "-x", " Beryl", "a" * 60, "a" * 61, "Be\\ryl",
                                    "Be`ryl", 'Be"ryl'):
            h = hold(lot(commodity=name))
            sent = bool(tradedesk.asked_holds(tradedesk.hold_groups(h)))
            self.assertEqual(self.group(hint(h, None))["state"] == "ask", sent, name)
            d = self.cargo(hint(h, None, ship=None, ship_how=None), seated=False)["desk"]
            self.assertTrue(d["can_ask"], name)               # plan T998 M-M6: `sent` until MG3
            self.assertEqual(d["note"], views.DESK_NO_SHIP_HOLD if sent else TD.NO_SHIP, name)

    def test_the_model_asks_the_services_function(self):
        """No copy of the rule in the views: what `tradedesk.asked_holds` keeps is what reads "ask"."""
        lots = [lot(i, "C%d" % i, "a1000000-0000-4000-8000-%012d" % (10 + i)) for i in (1, 2)]
        real = tradedesk.asked_holds
        with mock.patch.object(tradedesk, "asked_holds", lambda gs: [g for g in real(gs) if g["commodity"] == "C2"]):
            got = [(g["commodity"], g["state"]) for g in self.hold(hint(hold(*lots)))["lots"]]
        self.assertEqual(got, [("C1", "not_asked"), ("C2", "ask")])


class BestConfirmedTest(Case):
    """Review T977 finding C (H-M7): the answer's `best_confirmed` leads with no sentence only when its row is
    `ok` on two origins or more; any other row it names counts as none, and H-M7's sentence then applies."""

    def test_a_row_on_one_origin_named_best_confirmed(self):
        rows = [srow(1, "Rod's Fuel 'N Supplies", 20000, ("UEX",), age_h=1.0), srow(2, "Everus Harbor", 18900)]
        for bs, want in ((1, (1, "No price is backed by a second source: this one is UEX's alone, 1h old.")),
                         (None, (1, "None of these rows passes the check."))):
            g = self.group(hint(hold(lot()), answer([part(rows, bc=1, bs=bs)])))
            self.assertEqual((g["best"]["rank"], g["best_note"]), want, bs)
            self.assertEqual([r["rank"] for r in g["rows"]], [2])

    def test_a_row_that_fails_the_check_named_best_confirmed(self):
        rows = [srow(1, "Rod's Fuel 'N Supplies", 20000, verdict="differs"), srow(2, "Everus Harbor", 18900)]
        g = self.group(hint(hold(lot()), answer([part(rows, bc=1, bs=None)])))
        self.assertEqual((g["best"]["rank"], g["best"]["check"]["verdict"], g["best_note"]),
                         (1, "differs", "None of these rows passes the check."))

    def test_a_confirmed_row_still_leads(self):
        rows = [srow(1, "Rod's Fuel 'N Supplies", 20000, ("UEX",), age_h=1.0), srow(2, "Everus Harbor", 18900)]
        g = self.group(hint(hold(lot()), answer([part(rows, bc=2, bs=1)])))
        self.assertEqual((g["best"]["rank"], g["best_note"]),
                         (2, "Rank 1, Rod's Fuel 'N Supplies at 20,000, rests on UEX alone, 1h old; " + TWO))


class GuardTest(Case):
    def test_a_fault_costs_the_hold_only(self):
        t = hint(hold(lot()), answer())
        with mock.patch.object(views, "_desk_hold", side_effect=RuntimeError("guard")):
            d = self.cargo(t)["desk"]
        self.assertIsNone(d["hold"])
        self.assertEqual({k: v for k, v in d.items() if k != "hold"},
                         {k: v for k, v in self.cargo(t)["desk"].items() if k != "hold"})

    def test_no_words_of_aboard(self):
        text = repr(self.cargo(hint(hold(lot(), lot(2, "Tin", RES2)), answer()))["desk"]["hold"]).casefold()
        for w in ("aboard", "in your hold", "you have"):
            self.assertNotIn(w, text)


class RefusedShipMV9Test(Case):
    """Plan T998 M-V9 (ruling 5): the answer of a press whose `routes` refused the ship. The ship stays in `for`,
    `routes` is the failed child with its reason (M-V4), and `sell` is the ship-less answer (no `ship` in it, no
    trip minutes, its start the log's place): "To sell" is drawn from it, and the desk's note is that reason."""

    def test_to_sell_is_drawn_and_the_note_is_routes_reason(self):
        reason = 'no ship matches "Drake Golem OX"'
        rows = [dict(r, minutes=None) for r in cd_rows()]
        a = answer([part(rows)], ship_how="aboard")
        a.update(schema=3, routes={"exit": 2, "reason": reason}, margins=TD.margins_part())
        a["for"].update(system="Stanton", start_how="log", place="Area18")
        a["sell"]["obj"].update(ship=None, start={"place": "stanton/area18", "key": "area18", "how": "--from"})
        d = self.cargo(hint(hold(lot()), a))["desk"]
        self.assertEqual({k: d[k] for k in ("state", "note", "note_kind", "note_tone", "best", "rows", "own")},
                         {"state": "ok", "note": reason, "note_kind": "failed", "note_tone": "warn", "best": None,
                          "rows": [], "own": None})
        self.assertEqual((d["for"]["ship"], d["for"]["ship_how"]), ("Drake Golem OX", None))   # "aboard": no words
        g = d["hold"]["lots"][0]
        self.assertEqual((g["state"], g["source"], g["note"], g["best"]["rank"], g["best"]["trip"]), ("ok", SRC_CD, None, 2, "?"))
        self.assertEqual([r["rank"] for r in g["rows"]], [1, 3, 4])
        self.assertEqual({k: g["best"][k] for k in ("place", "price", "gain")},
                         {"place": "Everus Harbor", "price": "18,900", "gain": "+551,800"})


if __name__ == "__main__":
    unittest.main()
