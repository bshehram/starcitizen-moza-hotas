"""T1076 in the browser: where a guild hall's board hands a contract out, on the contract table's rows with
the filter "Taken at", on a picked family's card on Combat, in the desk panel's "Picked", and on a held
contract's card (the tracker's "Taken at", and the site's indoors or open word on Mission's, Cargo's and
Now's contract line). The words are `test_taken.py`'s; here only that the page draws them, filters by them,
and keeps the frames.

The catalog and the models are made from the committed tables; the held contracts come from
`test_taken.held_log`'s invented log. The helpers are test_page_contracts_table's, borrowed by name.

With `TAKEN_CAPTURES` naming a folder the frames test writes each screen there, and with `TAKEN_PRICES`
naming a prices.json the pay estimates beside it (pay.json, git-ignored) are in the captures.
"""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_browser as T
import test_page_combat as PC
import test_page_contracts_table as CT
import test_taken as TK
import test_view_rules as VR
import test_views_tracker as TVT
from scdash import catalogs, pipeline, views
from scdash import picks as pickslib
from scdash.refdata import RefData

SABOTAGE, BOUNTY = "hockrow-agency/sabotage/foot/lawful", "bounty-hunters-guild/ship-bounty/ship/lawful"
ELIMINATE = "eckhart-security/eliminate-all/foot/lawful"
PICKS = [{"key": SABOTAGE}, {"key": BOUNTY, "up_to": "Hard"}, {"key": ELIMINATE}]
HELD = {"combat": ("CB_MG_G_Hockrow_Sabotage_Servers_Multi_H_Locked", "HockrowAgency_CareerBoard", "Multi-Location Demolition Run",
                   "Go to Last Landings"),
        "mission": ("CB_MG_G_Hockrow_Espionage_Download_Multi_H", "HockrowAgency_CareerBoard", "Multi-Location Data Recovery",
                    "Go to Winter Junction"),
        "cargo": ("CB_ITG_L_RedWind_RecoverLostCargo_Agriculture_1box", "RedWind_CareerBoard", "Return Missing Box",
                  "Go to Rocky Hold")}


def held_models(ref, view):
    with tempfile.TemporaryDirectory(prefix="scdash-taken-") as tmp:
        p = Path(tmp) / "Game.log"
        p.write_bytes(TK.held_log(*HELD[view]))
        st = pipeline.read_whole(p, VR.NAMES).state
    st.ref = ref
    return dict(TVT.models(st), contracts=TVT.tracker(st))


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class TakenInTheBrowser(unittest.TestCase):
    # the table's own test helpers, not its tests (no alias at module level: unittest would run the class again)
    group, show, message, feed, read, click, open_from_panel, row, back, setUp, tearDown = (
        getattr(CT.ContractTableInTheBrowser, k) for k in ("group", "show", "message", "feed", "read", "click", "open_from_panel",
                                                           "row", "back", "setUp", "tearDown"))

    @classmethod
    def setUpClass(cls):
        prices = os.environ.get("TAKEN_PRICES")
        cls.ref = RefData(prices=Path(prices) if prices else Path(tempfile.gettempdir()) / "scdash-no-such-prices.json")
        cls.doc = catalogs.contracts_doc(cls.ref)
        cls.doc["rev"] = CT.REV
        cls.rows = {r["key"]: r for r in cls.doc["rows"]}
        st = TVT.Play(cls.ref).st
        ctx = TVT.ctx_of(st)
        ctx.picks = pickslib.block(ctx, {"contracts": {"items": PICKS, "at": "2026-11-30T16:20:00.000Z"}}, None)
        cls.items = ctx.picks["contracts"]["items"]
        cls.models = TVT.models(st)
        cls.cards = views.model(ctx, "combat", {"name": "combat"})
        cls.held = {v: held_models(cls.ref, v) for v in HELD}
        cls.scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z")
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(T.GUARD, T.TRK_FEED, CT.CT_FEED))
        cls.addClassCleanup(cls.page.close)
        cls.page.call("Page.bringToFront")
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")

    def draw(self, view, model, picks=None):
        self.page.js("window.__trk.show(%s, %s, %s)" % (json.dumps(view), json.dumps(model), json.dumps(picks or self.group())))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--%s'" % view, 10), view)
        time.sleep(0.4)

    def choose(self, value):
        self.click('#layer .seg[data-filter="taken"] ' + ('.seg__b[data-value="%s"] input' % value if value else ".seg__b:last-child input"))

    # --- the table
    def test_a_rows_line_and_its_guild(self):
        self.open_from_panel()
        got = {r["id"]: r for r in self.read()["rows"]}
        for key in (SABOTAGE, BOUNTY, "-/gather/-/-"):
            with self.subTest(key):
                row, want = got[key], self.rows[key]
                w = want["taken"]
                self.assertEqual(row["site"][0], " · ".join(x for x in (w["text"], w["job"], w["where"]) if x))
                fields = [f for f in row["line2"] if f.startswith("Guild ")]
                g = want["guild"] or {}
                self.assertEqual(fields, ["Guild " + k + g[k] for k in ("rank", "rep") if g.get(k)])
        mobi = [r for k, r in got.items() if self.rows[k]["taken"] is None]
        self.assertTrue(mobi)
        self.assertFalse([r for r in mobi if any("Guild hall" in x for x in r["site"])], "nothing for the mobiGlas")

    def test_the_filter_with_the_others_and_over_messages(self):
        self.open_from_panel()
        shown = lambda: {r["id"] for r in self.read()["rows"]}
        want = lambda f: {r["key"] for r in self.doc["rows"] if r["group"] != "all" and f(r)}
        for w in ("mobiGlas", "Guild board", "Notice board"):
            self.choose(w)
            self.assertEqual(shown(), want(lambda r: w in r["taken_at"]), w)
        self.choose("Guild board")
        self.click('#layer .seg[data-filter="setting"] .seg__b[data-value="On foot"] input')
        both = want(lambda r: "Guild board" in r["taken_at"] and r["setting"] == "On foot")
        self.assertEqual(shown(), both, "with another filter: both hold")
        self.assertTrue(both)
        self.message(2)
        self.assertEqual(shown(), both, "kept over the messages")
        self.click(self.row(SABOTAGE) + " .tick")
        self.choose("Notice board")
        self.assertIn(SABOTAGE, shown(), "a ticked row is never hidden")
        self.choose(None)
        self.assertEqual(shown(), want(lambda r: r["setting"] == "On foot") | {SABOTAGE}, "All")
        self.back()
        self.open_from_panel()
        self.assertEqual(self.page.js("document.querySelector('#layer .seg[data-filter=taken] input:checked').closest('label').textContent"),
                         "All", "opened again: every filter on all")

    def test_an_older_services_catalog(self):
        d = json.loads(json.dumps(self.doc))
        del d["filters"]["taken"]
        for r in d["rows"]:
            for k in ("taken", "taken_at", "guild"):
                del r[k]
        d["rev"] = "older-01"
        self.feed(d)
        self.show(picks=self.group(rev="older-01"))
        self.open_from_panel()
        got = self.read()
        self.assertTrue(got["rows"])
        self.assertEqual(self.page.js("document.querySelectorAll('#layer .seg[data-filter=taken], #layer .otab__seg').length"), 0)
        self.assertNotIn("Guild hall", got["text"])
        self.assertNotIn("Guild rank", got["text"])

    # --- the picks
    def test_the_card_says_where_to_take_it(self):
        self.draw("combat", self.cards)
        got = self.page.js("""Array.from(document.querySelectorAll('#view-host .fams__cards > .fam')).map((c) => ({
            lines: Array.from(c.querySelectorAll('.fam__lines .cln__t')).map((n) => n.textContent),
            facts: Object.fromEntries(Array.from(c.querySelectorAll('.ofact')).map((f) => [f.querySelector('dt').textContent, f.querySelector('dd').textContent])) }))""")
        self.assertEqual(len(got), 3)
        by = {c["key"]: c for c in self.cards["after"]}
        order = [c["key"] for c in self.cards["after"]]
        for g, key in zip(got, order):
            with self.subTest(key):
                w = by[key]["taken"]
                self.assertEqual(g["lines"][0], " · ".join(x for x in (w["hall"], w["job"], w["where"]) if x))
                self.assertIn("a guild hall on Nyx I (25 on the map, such as Rayari Embleton Hub): Mercenary Guild board", g["lines"][0])
                self.assertEqual(g["facts"].get("Guild"), by[key]["guild"]["rank"])
                self.assertEqual(g["facts"]["Rep"], "%s, %s" % (by[key]["rep"], by[key]["guild"]["rep"]), "the guild's beside the giver's")
        plain = json.loads(json.dumps(self.cards))
        for c in plain["after"]:
            c["taken"] = c["guild"] = None
        self.draw("combat", plain)
        self.assertNotIn("uild hall", self.page.js("document.querySelector('#view-host .fams').textContent"))

    def test_the_picked_panel(self):
        picks = self.group(items=self.items)
        self.show(picks=picks)
        lis = self.page.js("Array.from(document.querySelectorAll('#panel .ppick__fams li')).map((n) => Array.from(n.children).map((c) => c.textContent))")
        self.assertEqual([x[1] for x in lis], [i["taken"] for i in self.items])
        self.assertEqual(lis[0], ["Hockrow Agency · Sabotage", "Guild hall: Mercenary Guild board"])

    # --- held
    def test_a_held_contract(self):
        self.draw("contracts", self.held["combat"]["contracts"])
        dl = self.page.js("Object.fromEntries(Array.from(document.querySelectorAll('#view-host .trk__pay dt')).map((n) => [n.textContent, n.nextElementSibling.textContent]))")
        self.assertEqual(dl["Taken at"], "Guild hall: Mercenary Guild board")
        self.assertIn("+200 with Mercenary Guild", dl["Reputation"])
        self.assertIn("Indoors", self.page.js("document.querySelector('#view-host .trk__site').textContent"))
        for view, word in (("mission", "Indoors"), ("cargo", "In the open")):
            with self.subTest(view):
                self.draw(view, self.held[view][view])
                text = self.page.js("document.querySelector('#view-host .contract__brief').textContent")
                self.assertIn(" · %s · " % word, text)
        self.draw("combat", self.held["combat"]["combat"])
        self.assertNotIn("Indoors", self.page.js("document.querySelector('#view-host .contract__brief').textContent"), "Combat's band says it")
        self.assertIn("Indoors", self.page.js("document.querySelector('#view-host .cwarn').textContent"))

    # --- the frames
    def test_the_frames(self):
        caps = os.environ.get("TAKEN_CAPTURES")

        def table(_frame):
            self.show(picks=self.group())
            self.open_from_panel()
            self.choose("Guild board")
            self.click('#layer .seg[data-filter="setting"] .seg__b[data-value="On foot"] input')
            self.click(self.row(SABOTAGE) + " .tick")
            self.page.js("document.querySelector('#layer .otab__rows').scrollTop = 0")

        screens = [("table", table, True), ("cards", lambda f: self.draw("combat", self.cards), False)]
        screens += [("held-" + v, lambda f, v=v: self.draw(v, self.held[v][v]), False) for v in HELD]
        screens += [("held-now", lambda f: self.draw("now", self.held["combat"]["now"]), False),
                    ("held-contracts", lambda f: self.draw("contracts", self.held["combat"]["contracts"]), False)]
        for frame, _, _, _ in PC.FRAMES:
            for sid, make, judged in screens:
                with self.subTest(screen=sid, frame=frame):
                    self.back()
                    PC.CombatRecordsInTheBrowser.region(self.page, frame, PC.REGION[frame][1])
                    make(frame)
                    PC.CombatRecordsInTheBrowser.region(self.page, frame, PC.REGION[frame][1])
                    time.sleep(0.4)
                    if caps:
                        Path(caps).mkdir(parents=True, exist_ok=True)
                        self.page.screenshot(str(Path(caps) / ("%s_%s.png" % (sid, frame))))
                    if judged:
                        m = self.page.js(CT.FRAME)
                        self.assertEqual((m["small"], m["past"], m["scrolls"]), ([], [], []))
                        self.assertGreaterEqual(m["whole"], 2, "rows in sight")
                    if sid == "cards":
                        self.assertTrue(self.page.js("""(() => { const c = document.querySelector('#view-host .fams__cards > .fam .fam__lines .cln__t');
                          return !!c && getComputedStyle(c).visibility !== 'hidden' && c.getClientRects().length > 0; })()"""), "the first card's line stands")


if __name__ == "__main__":
    unittest.main()
