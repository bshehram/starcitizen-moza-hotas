"""Plan T998 stage MG3: the margins block (`views.margins_block`, M-M1 to M-M7).

The block from the margins part of the answer in hand, as the service trims it (M-V5), built here by hand in
M-T8's shape. Every figure is invented (the plan's own example where it gives one). One test for each of M-M1's
states, M-M2's row key by key and each of its cases, M-M3's move and anywhere mode, M-M4's lines, M-M5's source,
fee line and notes, the Architect's two rulings of Dec 18 (T1005: state 1's line is `note`; `system.text` always
words what a press now would send), T1020's rulings 4 and 8 of the same day (`not ranked` words the reader's own
rank, `check.word` "DIFFERS" when the prices differ), M-M7's tones as a table, and a hostile answer that still
draws. The desk with
no ship (M-M6) and a margin pin's run (M-N3) are in test_views_desk and test_views_hold.

Run: `python -m unittest test_views_margins` from `dashboard/tests`.
"""
import copy
import unittest
from unittest import mock

import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
from scdash import views
from scdash.words import parse_time

NOW = parse_time("2026-12-18T18:05:00Z")
ASKED_T = NOW - 120
KEY = "r%024x" % 0x5f0c
NEVER_FROM = "A press asks UEX, sc-trade.tools and SC CargoDeck for the best margins from Pyro; it goes online."
NEVER_ANY = "A press asks UEX, sc-trade.tools and SC CargoDeck for the best margins in every system; it goes online."
BUY = {"terminal": "Checkmate Station - Admin", "place": "Checkmate Station", "body": "Pyro II", "system": "Pyro",
       "price": 13000, "qty": 220, "ts_utc": "2026-12-18T16:00:00Z", "age_h": 2.1, "age_mark": None, "src": "CD",
       "flags": ["one scan"], "origins": ["scan"], "stock": {"level": 4, "name": "medium", "src": "scan", "age_h": 2.1}}
SELL = {"terminal": "Ruin Station - Admin", "place": "Ruin Station", "body": "Terminus", "system": "Pyro",
        "price": 17100, "demand": None, "ts_utc": "2026-12-18T07:00:00Z", "age_h": 11.1, "age_mark": None,
        "src": "UEX", "flags": [], "origins": ["UEX", "SCTT"], "stock": None}
LEFT0 = {"illegal": 0, "unknown_legality": 0, "unconfirmed": 0, "no_stock": 0, "manual_load": 0, "not_station": 0}


def row(**kw):
    r = {"key": KEY, "commodity": "Stileron", "margin": 4100, "margin_pct": 31.5, "buy": copy.deepcopy(BUY),
         "sell": copy.deepcopy(SELL), "jumps": 0, "via": [], "flags": ["one scan"], "more_buyers": 1,
         "cd": {"rank": 2, "agrees": True, "fee_per_scu": 64}}
    r.update(kw)
    return r


def ask(frm, to, state="ok"):
    return {"from": frm, "to": to, "state": state, "reason": None if state in ("ok", "cached") else "network",
            "asked_utc": "2026-12-18T18:04:58Z", "age_min": 0, "patch": "4.10.3",
            "updated_utc": "2026-12-18T17:53:44Z", "rows": 20}


def division(key, rows=(), state="ok", above=(), above_more=0, trades=None, left_out=None, asks=None):
    return {"key": key, "from": ["Pyro"], "to": ["Pyro"] if key == "within" else ["Nyx", "Stanton"],
            "rows": list(rows), "totals": {"trades": len(rows) if trades is None else trades, "legs": 14},
            "left_out": dict(LEFT0, **(left_out or {})),
            "cargodeck": {"state": state, "asks": asks if asks is not None else [ask("Pyro", "Pyro", state)],
                          "above": list(above), "above_more": above_more}}


def answer(rows=None, system="Pyro", within=None, out=None):
    rows = [row()] if rows is None else rows
    return {"system": system, "options": {"sort": "scu", "top": 3},
            "divisions": [within or division("within", rows, trades=9, left_out={"unconfirmed": 3, "no_stock": 2}),
                          out or division("out", [], left_out={"unconfirmed": 4})]}


def here_is(name):
    return lambda place: place == name


def block(ans="default", asked="Pyro", now="Pyro", here=None, failed=None, **kw):
    return views.margins_block(answer() if ans == "default" else ans, asked, now, here, failed, NOW, ASKED_T, **kw)


def first(b, k="within"):
    return next(d for d in b["divisions"] if d["key"] == k)


M_M2 = {"key": KEY, "pinned": False, "commodity": "Stileron", "margin": "+4,100", "margin_pct": "32 %",
        "buy": {"place": "Checkmate Station", "where": "Pyro II", "system": "Pyro", "here": True,
                "price": "13,000", "age": "2h", "age_tone": None, "src": "scan",
                "stock": "220 SCU in stock", "stock_tone": None},
        "sell": {"place": "Ruin Station", "where": "Terminus", "system": "Pyro", "here": False,
                 "price": "17,100", "age": "11h", "age_tone": "warn", "src": "UEX + SCTT",
                 "stock": None, "stock_tone": None},
        "trip": {"jumps": 0, "text": None},
        "check": {"word": "OK", "tone": "warn", "detail": "one scan"},
        "more_buyers": "+1 other buyer"}


class StatesTest(unittest.TestCase):
    """M-M1's three states, with the Architect's rulings T1005 1 and 2."""

    def test_never_with_a_system(self):
        b = block(None)
        self.assertEqual(b, {"state": "never", "system": {"asked": None, "now": "Pyro", "text": "In Pyro, by the log's place"},
                             "moved": None, "source": None, "fees": None, "note": NEVER_FROM, "note_tone": None,
                             "divisions": []})

    def test_never_with_no_system(self):
        b = block(None, now=None)
        self.assertEqual((b["note"], b["note_tone"], b["system"]),
                         (NEVER_ANY, None, {"asked": None, "now": None, "text": "Current system: ?"}))
        self.assertEqual((b["source"], b["fees"], b["moved"], b["divisions"]), (None, None, None, []))

    def test_ok(self):
        b = block()
        self.assertEqual((b["state"], b["system"], b["moved"], b["note"], b["note_tone"]),
                         ("ok", {"asked": "Pyro", "now": "Pyro", "text": "In Pyro, by the log's place"}, None, None, None))
        self.assertEqual([d["key"] for d in b["divisions"]], ["within", "out"])

    def test_failed(self):
        b = block(None, failed="no price data could be read (is the PC online?)")
        self.assertEqual((b["state"], b["note"], b["note_tone"], b["divisions"], b["source"], b["fees"]),
                         ("failed", "no price data could be read (is the PC online?)", "warn", [], None, None))
        self.assertEqual(b["system"]["asked"], "Pyro")
        b = block(None, failed="")
        self.assertEqual((b["state"], b["note"], b["note_tone"]), ("failed", "the reason is not known", "warn"))

    def test_system_text_always_words_what_a_press_now_sends(self):
        for ans, failed in ((None, None), ("default", None), (None, "x")):
            self.assertEqual(block(ans, failed=failed)["system"]["text"], "In Pyro, by the log's place")
            self.assertEqual(block(ans, failed=failed, now=None)["system"]["text"], "Current system: ?")
        b = block(asked="Stanton", now="Pyro")                     # after a move: the system the user is in now
        self.assertEqual((b["system"]["text"], b["system"]["asked"], b["system"]["now"]),
                         ("In Pyro, by the log's place", "Stanton", "Pyro"))
        b = block(answer(system=None), asked=None, now="Pyro")      # asked anywhere, read with a system known now
        self.assertEqual(([d["head"] for d in b["divisions"]], b["moved"], b["system"]["text"]),
                         (["Inside one system", "Between systems"], "Asked without a system; you are in Pyro now.",
                          "In Pyro, by the log's place"))

    def test_the_desk_off(self):
        self.assertIsNone(block(enabled=False))
        self.assertIsNone(block(None, enabled=False))


class RowTest(unittest.TestCase):
    """M-M2, key for key, and each of its cases."""

    def test_the_example(self):
        self.assertEqual(first(block(here=here_is("Checkmate Station")))["rows"], [M_M2])

    def test_pinned(self):
        self.assertTrue(first(block(pin_key=KEY))["rows"][0]["pinned"])
        self.assertFalse(first(block(pin_key="r%024x" % 1))["rows"][0]["pinned"])

    def test_here_on_either_end(self):
        r = first(block(here=here_is("Ruin Station")))["rows"][0]
        self.assertEqual((r["buy"]["here"], r["sell"]["here"]), (False, True))
        r = first(block(here=None))["rows"][0]
        self.assertEqual((r["buy"]["here"], r["sell"]["here"]), (False, False))

        def broken(place):
            raise RuntimeError("no place table")
        self.assertEqual(first(block(here=broken))["rows"][0]["buy"]["here"], False)

    def check(self, r, state="ok"):
        within = division("within", [r], state=state)
        return first(block(answer(within=within)))["rows"][0]["check"]

    def test_check_each_case_in_its_order(self):
        """M-M2's `check` table (ruling 8, section 15), each row as a whole dict, the first row that applies."""
        no_scan = dict(row(), flags=[])
        differs, agrees = {"rank": 3, "agrees": False, "fee_per_scu": 64}, {"rank": 3, "agrees": True, "fee_per_scu": 64}
        one_scan = {"word": "OK", "tone": "warn", "detail": "one scan"}
        unsure = {"word": "OK", "tone": None, "detail": "?"}
        listed_not = {"word": "OK", "tone": None, "detail": "not in CargoDeck's list"}
        alone = {"word": "OK", "tone": None, "detail": "reader only"}
        table = [  # (row, the division's CargoDeck state, the whole check)
            (row(cd=differs), "ok", one_scan),                  # the flag first, also over a CargoDeck that differs
            (row(cd=agrees), "ok", one_scan),
            (dict(no_scan, cd=differs), "ok", {"word": "DIFFERS", "tone": "warn", "detail": "from CargoDeck"}),
            (dict(no_scan, cd=differs), "partial", {"word": "DIFFERS", "tone": "warn", "detail": "from CargoDeck"}),
            (dict(no_scan, cd=agrees), "ok", {"word": "OK", "tone": None, "detail": "CargoDeck agrees"}),
            (dict(no_scan, cd={"rank": 3, "agrees": "yes"}), "ok", unsure),
            (dict(no_scan, cd={"rank": 3, "agrees": 0}), "ok", unsure),       # falsy is not False
            (dict(no_scan, cd={"rank": 3, "agrees": None}), "ok", unsure),
            (dict(no_scan, cd={"rank": 3}), "ok", unsure),
            (dict(no_scan, cd=None), "ok", listed_not),
            (dict(no_scan, cd=None), "partial", listed_not),
            (dict(no_scan, cd="agrees"), "ok", listed_not),     # not a dict
            (dict(no_scan, cd=None), "failed", alone),
            (dict(no_scan, cd=None), "not asked", alone),
        ]
        for r, state, want in table:
            self.assertEqual(self.check(r, state), want, (r["cd"], r["flags"], state))

    def test_buy_stock(self):
        table = [  # (qty, stock, text, tone)
            (220, {"level": 2, "name": "low"}, "220 SCU in stock", None),
            (None, {"level": 2, "name": "low"}, "low stock then", "warn"),
            (None, {"level": 4, "name": "medium"}, "medium stock then", None),
            (None, {"level": 2}, None, None),
            (None, None, None, None),
        ]
        for qty, stock, text, tone in table:
            r = row(buy=dict(BUY, qty=qty, stock=stock))
            b = first(block(answer(rows=[r])))["rows"][0]["buy"]
            self.assertEqual((b["stock"], b["stock_tone"]), (text, tone), (qty, stock))

    def test_sell_stock(self):
        table = [  # (demand, stock, text, tone)
            (290, {"level": 6, "name": "nearly full"}, "takes 290 SCU", None),
            (None, {"level": 6, "name": "nearly full"}, "nearly full then", "warn"),
            (None, {"level": 7, "name": "full"}, None, None),
            (None, {"level": 1, "name": "empty"}, None, None),       # level 1 says nothing (plan T964 D20)
            (None, None, None, None),
        ]
        for demand, stock, text, tone in table:
            r = row(sell=dict(SELL, demand=demand, stock=stock))
            s = first(block(answer(rows=[r])))["rows"][0]["sell"]
            self.assertEqual((s["stock"], s["stock_tone"]), (text, tone), (demand, stock))

    def test_trip(self):
        table = [  # (jumps, via, trip)
            (0, [], {"jumps": 0, "text": None}),
            (1, ["Stanton Gateway"], {"jumps": 1, "text": "1 jump, through the Stanton Gateway"}),
            (2, ["Nyx Gateway", "Stanton Gateway"],
             {"jumps": 2, "text": "2 jumps, through the Nyx Gateway, then the Stanton Gateway"}),
            (None, None, {"jumps": None, "text": "?"}),
            (2, ["Nyx Gateway"], {"jumps": None, "text": "?"}),
        ]
        for jumps, via, trip in table:
            r = row(jumps=jumps, via=via)
            self.assertEqual(first(block(answer(rows=[r])))["rows"][0]["trip"], trip, (jumps, via))

    def test_more_buyers_and_the_percent(self):
        for n, text in ((0, None), (1, "+1 other buyer"), (3, "+3 other buyers"), (None, None)):
            self.assertEqual(first(block(answer(rows=[row(more_buyers=n)])))["rows"][0]["more_buyers"], text, n)
        for pct, text in ((31.5, "32 %"), (32.5, "33 %"), (31.4, "31 %"), (0.4, "0 %"), (None, "?")):
            self.assertEqual(first(block(answer(rows=[row(margin_pct=pct)])))["rows"][0]["margin_pct"], text, pct)

    def test_ages_from_the_report_time_else_from_the_ask(self):
        r = row(buy=dict(BUY, ts_utc=None, age_h=7.0), sell=dict(SELL, ts_utc=None, age_h=None))
        x = first(block(answer(rows=[r])))["rows"][0]
        self.assertEqual((x["buy"]["age"], x["buy"]["age_tone"], x["sell"]["age"], x["sell"]["age_tone"]),
                         ("7h", "warn", "?", None))


class MoveTest(unittest.TestCase):
    """M-M3: the system, a move, anywhere mode."""

    def test_moved_in_its_two_forms_and_null(self):
        self.assertEqual(block(asked="Stanton", now="Pyro")["moved"], "Asked in Stanton; you are in Pyro now.")
        self.assertEqual(block(answer(system=None), asked=None, now="Pyro")["moved"],
                         "Asked without a system; you are in Pyro now.")
        self.assertIsNone(block(asked="Pyro", now="Pyro")["moved"])
        self.assertIsNone(block(asked="Pyro", now="pyro")["moved"])
        self.assertIsNone(block(asked="Pyro", now=None)["moved"])
        self.assertIsNone(block(answer(system=None), asked=None, now=None)["moved"])

    def test_the_heads_keep_the_answers_system(self):
        b = block(asked="Stanton", now="Pyro")
        self.assertEqual([d["head"] for d in b["divisions"]], ["In Stanton", "From Stanton to another system"])

    def test_anywhere_mode(self):
        b = block(answer(system=None), asked=None, now=None)
        self.assertEqual(([d["head"] for d in b["divisions"]], b["system"]),
                         (["Inside one system", "Between systems"],
                          {"asked": None, "now": None, "text": "Current system: ?"}))
        self.assertEqual(first(b, "out")["empty"], "No margin between systems passes the check.")
        empty = answer(rows=[], system=None)
        self.assertEqual(first(block(empty, asked=None, now=None))["empty"], "No margin inside one system passes the check.")


class LinesTest(unittest.TestCase):
    """M-M4: a division's lines."""

    def test_empty(self):
        b = block()
        self.assertEqual((first(b)["empty"], first(b, "out")["empty"]),
                         (None, "No margin from Pyro to another system passes the check."))
        self.assertEqual(first(block(answer(rows=[])))["empty"], "No margin in Pyro passes the check.")

    def test_age_note_in_its_three_forms(self):
        fresh = "2026-12-18T17:00:00Z"
        table = [  # (buy ts, sell ts, note)
            (fresh, fresh, None),
            (fresh, "2026-12-18T07:00:00Z", "Its sell price was read 11h ago: the kiosk has the last word."),
            ("2026-12-18T09:00:00Z", fresh, "Its buy price was read 9h ago: the kiosk has the last word."),
            ("2026-12-18T09:00:00Z", "2026-12-18T07:00:00Z",
             "Its prices were read up to 11h ago: the kiosk has the last word."),
        ]
        for tb, ts, note in table:
            r = row(buy=dict(BUY, ts_utc=tb), sell=dict(SELL, ts_utc=ts))
            old = row(key="r%024x" % 2, buy=dict(BUY, ts_utc="2026-12-17T00:00:00Z"))   # a later row never counts
            self.assertEqual(first(block(answer(rows=[r, old])))["age_note"], note, (tb, ts))
        self.assertIsNone(first(block(answer(rows=[])))["age_note"])

    def above(self, entries, more=0):
        within = division("within", [row()], above=entries, above_more=more)
        return first(block(answer(within=within)))["above"]

    def test_above_with_one_two_and_five(self):
        a = [{"rank": i + 1, "commodity": "C%d" % i, "buy": "B", "sell": "S", "margin": 4400 - i, "why": "no stock",
              "detail": None} for i in range(5)]
        self.assertEqual(self.above(a[:1]), "CargoDeck ranks higher: C0 +4,400 (no stock at the buy kiosk by our data)")
        self.assertEqual(self.above(a[:2]), "CargoDeck ranks higher: C0 +4,400 (no stock at the buy kiosk by our data), "
                                            "C1 +4,399 (no stock at the buy kiosk by our data)")
        self.assertEqual(self.above(a), "CargoDeck ranks higher: C0 +4,400 (no stock at the buy kiosk by our data), "
                                        "C1 +4,399 (no stock at the buy kiosk by our data), +3 more")
        self.assertEqual(self.above(a[:2], more=4)[-9:], ", +4 more")
        self.assertIsNone(self.above([]))

    def test_every_why_in_words(self):
        """Every `why` but `not ranked` keeps its words whatever its `detail` holds, a rank's form included."""
        words = {"no stock": "no stock at the buy kiosk by our data", "differs": "our price differs",
                 "unconfirmed": "one source only", "unknown": "not in our data", "not station": "an outpost",
                 "manual load": "no auto-load", "illegal": "not legal everywhere", "legality ?": "not legal everywhere",
                 "no margin": "no margin by our prices"}
        self.assertEqual(views.MG_WHY, words)       # `not ranked` has no fixed words: its rank is read (ruling 4)
        for why, text in words.items():
            for detail in (None, "ours #5", "ours #x", "", 7):
                got = self.above([{"rank": 1, "commodity": "Tungsten", "margin": 4400, "why": why, "detail": detail}])
                self.assertEqual(got, "CargoDeck ranks higher: Tungsten +4,400 (%s)" % text, (why, detail))
        full = {"rank": 1, "commodity": "Tungsten", "margin": 4400, "why": "no stock", "detail": "sell full"}
        self.assertEqual(self.above([full]), "CargoDeck ranks higher: Tungsten +4,400 (the buyer was full)")
        self.assertEqual(self.above([{"rank": 1, "commodity": "Tungsten", "margin": "x", "why": "new"}]),
                         "CargoDeck ranks higher: Tungsten ? (?)")

    def test_not_ranked_words_the_readers_rank(self):
        """M-M4 (ruling 4, section 15): "#N by our prices" from a `detail` that is exactly "ours #" and one to three
        ASCII digits with no leading zero; "?" with any other, so a cut or hostile answer never draws its own text."""
        def words(detail):
            got = self.above([{"rank": 1, "commodity": "Stileron", "margin": 4150, "why": "not ranked",
                               "detail": detail}])
            self.assertTrue(got.startswith("CargoDeck ranks higher: Stileron +4,150 ("), got)
            return got[len("CargoDeck ranks higher: Stileron +4,150 ("):-1]
        for detail, want in (("ours #5", "#5 by our prices"), ("ours #12", "#12 by our prices"),
                             ("ours #1", "#1 by our prices"), ("ours #999", "#999 by our prices")):
            self.assertEqual(words(detail), want, detail)
        bad = [None, 5, "", "ours #0", "ours #05", "ours #1234", "ours #5 ", "OURS #5", "ours #5 x",   # the brief's nine
               "ours #5\n", " ours #5", "ours 5", "ours #-5", "ours #\u0665", "ours #1\u0665",  # and more: no \d
               ["ours #5"], {"n": 5}]
        for detail in bad:
            self.assertEqual(words(detail), "?", repr(detail))
        no_detail = self.above([{"rank": 1, "commodity": "Stileron", "margin": 4150, "why": "not ranked"}])
        self.assertEqual(no_detail, "CargoDeck ranks higher: Stileron +4,150 (?)")

    def test_the_example_line(self):
        """M-M4's example, whole: a `no stock` item and a `not ranked` one."""
        got = self.above([{"rank": 1, "commodity": "Tungsten", "buy": "B", "sell": "S", "margin": 4400,
                           "why": "no stock", "detail": None},
                          {"rank": 2, "commodity": "Stileron", "buy": "B", "sell": "S", "margin": 4150,
                           "why": "not ranked", "detail": "ours #5"}])
        self.assertEqual(got, "CargoDeck ranks higher: Tungsten +4,400 (no stock at the buy kiosk by our data), "
                              "Stileron +4,150 (#5 by our prices)")

    def test_left(self):
        b = block()
        self.assertEqual((first(b)["left"], first(b, "out")["left"]),
                         ("3 unconfirmed and 2 with no stock left out", "4 unconfirmed left out"))
        every = {"illegal": 1, "unknown_legality": 2, "unconfirmed": 3, "no_stock": 4, "manual_load": 5, "not_station": 6}
        within = division("within", [row()], left_out=every)
        self.assertEqual(first(block(answer(within=within)))["left"],
                         "1 illegal, 2 of unknown legality, 3 unconfirmed, 4 with no stock, 5 with manual loading "
                         "and 6 at outposts left out")
        self.assertIsNone(first(block(answer(within=division("within", [row()]))))["left"])

    def test_more(self):
        b = block()
        self.assertEqual((first(b)["more"], first(b, "out")["more"]), (8, 0))
        rows = [row(key="r%024x" % i) for i in range(5)]
        self.assertEqual(len(first(block(answer(within=division("within", rows, trades=12))))["rows"]), 3)
        self.assertEqual(first(block(answer(within=division("within", rows, trades=12))))["more"], 9)


class SourceTest(unittest.TestCase):
    """M-M5: the source, the fee line, the three notes."""

    def two(self, within_state, out_state, out_asks=None):
        return answer(within=division("within", [row()], state=within_state),
                      out=division("out", [], state=out_state, asks=out_asks))

    def test_checked(self):
        b = block()
        self.assertEqual((b["source"], b["note"], b["note_tone"]),
                         ({"text": "The reader's margins, checked against CargoDeck",
                           "sub": "sell less buy a SCU, before fees \u00b7 auto-load stations only"}, None, None))

    def test_the_three_notes(self):
        b = block(self.two("failed", "failed"))
        self.assertEqual((b["source"]["text"], b["note"], b["note_tone"]),
                         ("The reader's margins", "CargoDeck did not answer: not cross-checked.", "warn"))
        b = block(self.two("not asked", "not asked"))
        self.assertEqual((b["source"]["text"], b["note"], b["note_tone"]),
                         ("The reader's margins", "CargoDeck was not asked.", None))
        b = block(self.two("ok", "partial", [ask("Pyro", "Nyx"), ask("Pyro", "Stanton", "failed")]))
        self.assertEqual((b["source"]["text"], b["note"], b["note_tone"]),
                         ("The reader's margins", "CargoDeck answered in part: Pyro to Stanton not cross-checked.", "warn"))
        b = block(self.two("ok", "failed", []))
        self.assertEqual(b["note"], "CargoDeck answered in part: from Pyro to another system not cross-checked.")
        b = block(answer(system=None, within=division("within", [row()], state="failed",
                                                      asks=[ask("All", "All", "failed")]),
                         out=division("out", [], state="ok")), asked=None, now=None)
        self.assertEqual(b["note"], "CargoDeck answered in part: every system not cross-checked.")

    def test_the_fee_line(self):
        self.assertEqual(block()["fees"], "CargoDeck counts about 64 a SCU in kiosk fees; not taken off")
        rows = [row(), row(key="r%024x" % 2, cd={"rank": 4, "agrees": True, "fee_per_scu": 60}),
                row(key="r%024x" % 3, cd={"rank": 5, "agrees": True, "fee_per_scu": 66})]
        self.assertEqual(block(answer(rows=rows))["fees"], "CargoDeck counts about 60 to 66 a SCU in kiosk fees; not taken off")
        self.assertIsNone(block(answer(rows=[row(cd=None)]))["fees"])
        self.assertIsNone(block(answer(rows=[row(cd={"rank": 1, "agrees": True, "fee_per_scu": 0})]))["fees"])


class TonesTest(unittest.TestCase):
    """M-M7: "warn" exactly where M-M2 to M-M5 say, nowhere else; a table of inputs to tones."""

    @staticmethod
    def tones(b):
        out = {}

        def walk(x, path):
            if isinstance(x, dict):
                for k, v in x.items():
                    if k.endswith("tone") and v is not None:
                        out[path + k] = v
                    walk(v, path + k + ".")
            elif isinstance(x, list):
                for i, v in enumerate(x):
                    walk(v, "%s%d." % (path, i))
        walk(b, "")
        return out

    def test_the_table(self):
        fresh = "2026-12-18T17:00:00Z"
        calm = row(flags=[], buy=dict(BUY, ts_utc=fresh, qty=50), sell=dict(SELL, ts_utc=fresh))
        table = [  # (the block, the warning tones)
            (block(None), {}),
            (block(None, failed="x"), {"note_tone": "warn"}),
            (block(answer(rows=[calm])), {}),
            (block(), {"divisions.0.rows.0.sell.age_tone": "warn", "divisions.0.rows.0.check.tone": "warn"}),
            (block(answer(rows=[dict(calm, cd={"rank": 1, "agrees": False})])), {"divisions.0.rows.0.check.tone": "warn"}),
            (block(answer(rows=[dict(calm, buy=dict(calm["buy"], qty=None, stock={"level": 2, "name": "low"}))])),
             {"divisions.0.rows.0.buy.stock_tone": "warn"}),
            (block(answer(rows=[dict(calm, sell=dict(calm["sell"], stock={"level": 6, "name": "x"}))])),
             {"divisions.0.rows.0.sell.stock_tone": "warn"}),
            (block(answer(rows=[dict(calm, buy=dict(calm["buy"], ts_utc="2026-12-18T09:00:00Z"))])),
             {"divisions.0.rows.0.buy.age_tone": "warn"}),
            (block(answer(within=division("within", [calm], state="failed"), out=division("out", [], state="failed"))),
             {"note_tone": "warn"}),
            (block(answer(within=division("within", [calm], state="ok"), out=division("out", [], state="partial"))),
             {"note_tone": "warn"}),
            (block(answer(within=division("within", [calm], state="not asked"),
                          out=division("out", [], state="not asked"))), {}),
            (block(asked="Stanton", now="Pyro", ans=answer(rows=[calm])), {}),     # a move is a sentence, not a tone
        ]
        for i, (b, want) in enumerate(table):
            got = self.tones(b)
            self.assertEqual(got, want, i)
            self.assertTrue(all(v == "warn" for v in got.values()), i)


class HostileTest(unittest.TestCase):
    """A fault costs the block only, and an unusable answer still draws, with "?" where it was unusable."""

    def test_a_division_missing(self):
        a = answer()
        a["divisions"] = a["divisions"][:1]
        b = block(a)
        self.assertEqual([d["key"] for d in b["divisions"]], ["within", "out"])
        self.assertEqual(first(b, "out"), {"key": "out", "head": "From Pyro to another system", "rows": [], "more": None,
                                           "empty": None, "age_note": None, "above": None, "left": None})
        self.assertEqual((b["source"]["text"], b["note_tone"]), ("The reader's margins", "warn"))
        for bad in (None, "x", [], [1, "a"], [{"key": "x"}]):
            a = answer()
            a["divisions"] = bad
            b = block(a)
            self.assertEqual(([d["key"] for d in b["divisions"]], [d["rows"] for d in b["divisions"]]),
                             (["within", "out"], [[], []]), bad)

    def test_a_row_with_no_buy_and_strings_where_numbers_go(self):
        r = row(buy=None, margin="4100", margin_pct="31.5", more_buyers="1", jumps="0", cd="agrees")
        r["sell"]["price"], r["sell"]["ts_utc"], r["sell"]["age_h"] = "17100", "yesterday", "11"
        x = first(block(answer(rows=[r])))["rows"][0]
        self.assertEqual((x["margin"], x["margin_pct"], x["more_buyers"], x["trip"]), ("?", "?", None, {"jumps": None, "text": "?"}))
        self.assertEqual(x["buy"], {"place": "?", "where": None, "system": "?", "here": False, "price": "?", "age": "?",
                                    "age_tone": None, "src": "?", "stock": None, "stock_tone": None})
        self.assertEqual((x["sell"]["price"], x["sell"]["age"], x["sell"]["age_tone"]), ("?", "?", None))
        self.assertEqual(x["check"], {"word": "OK", "tone": "warn", "detail": "one scan"})

    def test_a_row_that_cannot_be_worded_is_left_out(self):
        with mock.patch.object(views, "_mg_row", side_effect=[RuntimeError("x"), first(block())["rows"][0]]):
            rows = first(block(answer(rows=[row(), row(key="r%024x" % 2)])))["rows"]
        self.assertEqual(len(rows), 1)

    def test_a_fault_costs_the_block_only(self):
        with mock.patch.object(views, "_margins_block", side_effect=RuntimeError("x")):
            self.assertIsNone(block())
        real = views._mg_division                              # the division's own guard

        def once(d, k, *a):
            if k == "within" and d is not None:
                raise RuntimeError("x")
            return real(d, k, *a)
        with mock.patch.object(views, "_mg_division", side_effect=once):
            b = block()
        self.assertEqual((first(b)["rows"], first(b, "out")["empty"]),
                         ([], "No margin from Pyro to another system passes the check."))

    def test_long_names_are_cut(self):
        r = row(commodity="C" * 200, buy=dict(BUY, place="P" * 200))
        x = first(block(answer(rows=[r])))["rows"][0]
        self.assertLessEqual(len(x["commodity"]), views.MAX_NAME_TEXT)
        self.assertLessEqual(len(x["buy"]["place"]), views.MAX_NAME_TEXT)


if __name__ == "__main__":
    unittest.main()
