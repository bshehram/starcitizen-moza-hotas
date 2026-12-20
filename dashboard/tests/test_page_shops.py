"""The Shops table and Now's shops and services on the page (T1079).

The catalog is invented (the sites' terms forbid reproducing their prices), in the shape `shops.shops_doc` sends
(`test_shops.py` holds the model to it); Now's block is the model's own over the committed tables. The page and its feed
are `test_page_free.py`'s. Needs Edge on Windows. Run:
    python -m unittest discover -s dashboard/tests -p "test_page_shops.py"
"""
import copy
import json
import os
import unittest

import browser_gate
import test_page_free as PF
import test_page_surface as PS
import test_surface as TS
from scdash import views as VW

DAYS = [["Dec 19", False], ["Dec 18", False], ["Nov 28", True]]
SHOPS = [["ore", "Refinery Shop", "Levski", "levski", "Nyx", "Refinery deck", "mining modules, mining laser heads", 2, 0],
         ["desk", "Cargo office trade terminal", "Levski", "levski", "Nyx", "Cargo deck, the top deck", "buys and sells commodities by the SCU", 0, None],
         ["bar", "Café Example", "Levski", "levski", "Nyx", "Grand Barter, the bottom deck", "drinks and food", 0, None],
         ["bay", "Platinum Bay", "Example Station", "example-station", "Pyro", None, "ship parts", 2, 2],
         ["gun", "Example Arms", "Example City", "example-city", "Stanton", None, "personal weapons", 130, 1]]


def catalog(rev="r1"):
    things = [{"key": "item:Example Module", "name": "Example Module", "kind": "Mining Modules", "value": 1000,
               "rows": [[3, "1,000", 2], [0, "1,400", 0]]},
              {"key": "item:Example Laser", "name": "Example Laser", "kind": "Mining Laser Heads", "value": 4950, "rows": [[0, "4,950", 0]]},
              {"key": "item:Example Cooler", "name": "Example Cooler", "kind": "Coolers", "value": 20000,
               "rows": [[3, "20,000", 2]] + [[4, "{:,}".format(21000 + i), 1] for i in range(20)]}]
    things += [{"key": "item:Round %03d" % i, "name": "Round %03d" % i, "kind": "Attachments", "value": 10 + i, "rows": [[4, str(10 + i), 1]]}
               for i in range(129)]
    names = ("key", "name", "at", "place", "system", "deck", "sells", "n", "day")
    return {"schema": 1, "rev": rev, "shops_text": "132 things at 3 shops", "prices_from": "UEX, players' reports, newest Dec 19",
            "old_text": "before 5.0", "days": DAYS, "shops": [dict(zip(names, s)) for s in SHOPS],
            "things": sorted(things, key=lambda t: t["name"].casefold())}


FEED = r"""(() => {
  const g = window.__sh = { cat: null, status: 200, hits: 0 };
  const prev = window.fetch.bind(window);
  window.fetch = (url, opt) => {
    if (String(url) !== "/api/catalog/shops") return prev(url, opt);
    g.hits++;
    return Promise.resolve(new Response(JSON.stringify(g.cat), { status: g.status, headers: { "Content-Type": "application/json" } }));
  };
})()"""
READ = r"""(() => {
  const L = document.getElementById('layer'), drawn = (n) => !!n && n.getClientRects().length > 0;
  const text = (n) => Array.from(n.children).length ? Array.from(n.children).map((c) => c.textContent) : n.textContent;
  return { open: !L.hidden && L.dataset.kind === 'shops',
    rows: Array.from(L.querySelectorAll('.otab__rows > .orow')).map((r) => Array.from(r.children).filter((c) => c.tagName === 'SPAN' && drawn(c)).map(text)),
    heads: Array.from(L.querySelectorAll('.otab__cols .colh')).map((b) => b.textContent),
    counts: Array.from(L.querySelectorAll('.seg[data-filter=list] .seg__b')).map((b) => b.textContent),
    here: (L.querySelector('.seg[data-filter=here] .seg__b') || {}).textContent || null,
    sellers: Array.from(L.querySelectorAll('.seller')).map((n) => [n.classList.contains('seller--here'), Array.from(n.children).map((c) => c.textContent).join(' | ') || n.textContent]),
    more: (L.querySelector('.srow__more') || {}).textContent || null, none: (L.querySelector('.otab__state .otab__left') || {}).textContent || null,
    asof: (L.querySelector('.asof') || {}).textContent || null, shop: (L.querySelector('.srow__shop') || {}).textContent || null };
})()"""
CLICK = "(() => { const n = %s; n.dispatchEvent(new MouseEvent('click', { bubbles: true, detail: 0 })); return true; })()"
BTN = "Array.from(document.querySelectorAll('%s button')).find((b) => b.textContent.trim() === %s)"


@PF.NEEDS_EDGE
@browser_gate.real_browser
class ShopsPage(PF._Page):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.log = TS.Log()
        cls.log.line(6, TS.TravelThere.LEVSKI)
        cls.page.js(FEED)

    def setUp(self):
        super().setUp()
        self.page.js("window.__sh.cat = %s; window.__sh.status = 200" % json.dumps(catalog()))

    def tearDown(self):
        self.page.js("(() => { const b = %s; if (b) b.click(); })()" % (BTN % ("#layer", '"Back"')))
        super().tearDown()

    def now(self, *ores):
        m = json.loads(json.dumps(VW.model(TS.context(self.log, ores), "now", {"name": "now"})))
        self.show("now", dict(m, controls=None))
        self.assertTrue(self.page.wait("!!document.querySelector('.now__site')", 10), "Now's block is drawn")
        return m

    def press(self, scope, words):
        self.assertTrue(self.page.js("!!(%s)" % (BTN % (scope, json.dumps(words)))), words)
        self.page.js(CLICK % (BTN % (scope, json.dumps(words))))

    def read(self, rows=None):
        self.assertTrue(self.page.wait("document.querySelectorAll('#layer .otab__rows').length === 1", 10), "the table is drawn")
        self.page.js("new Promise((r) => setTimeout(r, 100))")
        got = self.page.js(READ)
        self.assertTrue(got["open"])
        return got

    def here(self):
        self.now()
        self.press("#view-host", "Shops here")
        return self.read()

    def row(self, name):
        self.page.js(CLICK % ("Array.from(document.querySelectorAll('#layer .orow')).find((r) => r.textContent.includes(%s))" % json.dumps(name)))

    def type(self, words):
        self.page.js("(() => { const i = document.querySelector('#layer .otab__find input'); i.focus(); i.value = %s; i.dispatchEvent(new Event('input')); })()"
                     % json.dumps(words))

    def test_now_says_what_is_here_by_deck(self):
        for frame in PF.FRAMES:
            self.frame(frame)
            m = self.now()
            keys = [r["k"] for r in m["site"]["rows"]]
            self.assertEqual(keys[:4], ["Services", "Beds", "Trade", "Grand Barter"])
            drawn = self.page.js("Array.from(document.querySelectorAll('.now__site .ofact')).map((n) => n.firstChild.textContent)")
            self.assertEqual(drawn, keys, frame)
            self.assertEqual(self.page.js(PS.BAD % json.dumps(".now__site *")), [], frame)
            self.assertFalse(self.page.js("document.querySelector('.now__site').classList.contains('is-cut')"), frame)

    def test_the_shop_rows_go_first_then_the_block_and_nothing_else_pays(self):
        # the region made shorter step by step: no unit of the view's own is cut while a part of the block stands
        own = """(() => { const v = document.getElementById('view-host'), s = v.querySelector('.now__site');
            const cut = (n) => !!n.closest('.is-cut');
            const rest = Array.from(v.querySelectorAll('[data-cut]')).filter((n) => !s.contains(n) && !n.closest('[data-free]'));
            const shops = Array.from(s.querySelectorAll('[data-group="site-shops"]'));
            return { block: cut(s), shops: shops.map(cut), rest: rest.filter(cut).length }; })()"""
        seen = set()
        self.frame("P-off")
        self.now()
        try:
            for tall in range(1500, 120, -60):
                self.page.js("document.getElementById('view').style.maxHeight = '%dpx'; window.dispatchEvent(new Event('resize'))" % tall)
                self.page.js("new Promise((r) => setTimeout(r, 120))")
                got = self.page.js(own)
                with self.subTest(tall=tall):
                    self.assertTrue(got["shops"])
                    self.assertIn(len(set(got["shops"])), (1,), "the shop rows go together")
                    if got["block"]:
                        self.assertTrue(all(got["shops"]))
                    elif got["rest"]:
                        self.fail("something of the view's own went before the block: %s" % got)
                seen.add("gone" if got["block"] else "short" if got["shops"][0] else "whole")
        finally:
            self.page.js("document.getElementById('view').style.maxHeight = ''; window.dispatchEvent(new Event('resize'))")
        self.assertEqual(seen, {"whole", "short", "gone"})

    def test_the_way_in_from_now_opens_the_shops_of_the_place(self):
        got = self.here()
        self.assertEqual([r[0][0] for r in got["rows"]], ["Refinery Shop", "Cargo office trade terminal", "Café Example"])
        self.assertEqual(got["rows"][0][1:], [["Refinery deck"], "2", "Dec 19"])          # one place: its decks alone
        self.assertEqual(got["rows"][1][2:], ["–", "no report"])
        self.assertEqual((got["counts"], got["here"]), (["Things2", "Shops3"], "At Levski"))

    def test_a_shop_opens_its_goods_and_a_thing_its_sellers(self):
        self.here()
        self.row("Refinery Shop")
        got = self.read()
        self.assertIn("Refinery Shop", got["shop"])
        self.assertEqual([r[:4] for r in got["rows"]], [[["Example Laser", "Mining Laser Heads"], "4,950", ["only here, as reported"], "1"],
                                                        [["Example Module", "Mining Modules"], "1,400", ["1,000", "Example Station · Platinum Bay"], "2"]])
        self.assertIn("Cheapest elsewhere", got["heads"])
        self.row("Example Module")
        got = self.read()
        # the seller at the user's place first though dearer, then the cheapest; an old report says so
        self.assertEqual(got["sellers"], [[True, "1,400 | Refinery Shop · Levski · Refinery deck · Nyx | Dec 19"],
                                          [False, "1,000 | Platinum Bay · Example Station · Pyro | Nov 28 · before 5.0"]])

    def test_a_shop_with_no_report_says_so(self):
        for shop, words in (("Café Example", "No player has reported what it sells"), ("Cargo office", "It trades commodities: their prices are in the Goods table")):
            self.here()
            self.row(shop)
            got = self.read()
            self.assertEqual((got["rows"], got["none"]), ([], words))

    def test_everywhere_the_cheapest_leads_and_the_search_finds_in_both_lists(self):
        self.now()
        self.page.js("document.querySelector('#panel .ppick__grp[data-group=shops] .pbtn').click()")
        got = self.read()
        self.assertEqual(got["counts"], ["Things132", "Shops5"])
        self.assertEqual(len(got["rows"]), 120)
        self.assertEqual(got["more"], "+12 more: type a part of the name to find one")
        self.assertEqual(got["asof"], "UEX, players' reports, newest Dec 19")
        self.type("example module")
        got = self.read()
        self.assertEqual(got["rows"], [[["Example Module", "Mining Modules"], "1,000", ["Platinum Bay", "Example Station"], "2", "Nov 28 · before 5.0"]])
        self.assertEqual(got["counts"], ["Things1", "Shops0"])
        self.assertTrue(self.page.js("document.activeElement === document.querySelector('#layer .otab__find input')"), "the box keeps its focus")
        self.type("platinum")
        got = self.read()
        self.assertEqual((got["none"], got["counts"]), ("Nothing sold matches", ["Things0", "Shops1"]))
        self.press("#layer", "See the shop that does")
        self.assertEqual([r[0][0] for r in self.read()["rows"]], ["Platinum Bay"])

    def test_a_system_narrows_the_price_to_it(self):
        self.now()
        self.page.js("document.querySelector('#panel .ppick__grp[data-group=shops] .pbtn').click()")
        self.read()
        self.page.js("document.querySelector('#layer .seg[data-filter=system] .seg__b[data-value=Nyx] input').click()")
        got = self.read()
        self.assertEqual([(r[0][0], r[1]) for r in got["rows"]], [("Example Laser", "4,950"), ("Example Module", "1,400")])

    def test_many_sellers_are_counted(self):
        self.now()
        self.page.js("document.querySelector('#panel .ppick__grp[data-group=shops] .pbtn').click()")
        self.read()
        self.row("Example Cooler")
        got = self.read()
        self.assertEqual((len(got["sellers"]), got["sellers"][-1][1]), (15, "+7 more sellers at the same price or more"))

    def test_nothing_is_cut_or_small_in_any_frame(self):
        for frame in PF.FRAMES:
            self.frame(frame)
            self.here()
            self.assertEqual(self.page.js(PS.BAD % json.dumps("#layer .otab__top *, #layer .otab__cols *, #layer .srow__day, #layer .srow__n")), [], frame)
            self.row("Refinery Shop")
            self.read()
            self.row("Example Module")
            self.read()
            self.assertEqual(self.page.js(PS.BAD % json.dumps("#layer .otab__top *, #layer .otab__cols *, #layer .srow__day, #layer .srow__price, #layer .seller *")), [], frame)

    def test_0_a_failed_fetch_says_why_and_can_be_tried_again(self):     # first: the page holds no catalog yet
        self.page.js("window.__sh.cat = { error: 'no table' }; window.__sh.status = 503")
        self.now()
        self.press("#view-host", "Shops here")
        self.assertTrue(self.page.wait("!!document.querySelector('#layer .vfail')", 10))
        self.assertIn("The shop table could not be loadedno table", self.page.js("document.getElementById('layer').textContent"))
        self.page.js("window.__sh.cat = %s; window.__sh.status = 200" % json.dumps(catalog()))
        self.press("#layer", "Try again")
        self.assertEqual(len(self.read()["rows"]), 3)

    def test_the_desk_says_the_loading_fee_beside_the_net(self):
        """The trade desk's rows with the model's `fee`: its own words in the meta line, the net as it was."""
        import test_page_desk as PD
        desk = copy.deepcopy(PD.DESK)
        fee = VW._fee({"loading_fee": 3020, "fees": 4240})
        desk["best"].update(fee)
        model = json.loads(json.dumps(VW.model(TS.context(self.log), "cargo", {"name": "cargo"})))
        for frame in PF.FRAMES:
            self.frame(frame)
            self.show("cargo", dict(model, controls=None, desk=desk))
            self.assertTrue(self.page.wait("!!document.querySelector('.tdb__meta')", 10), "the best route is drawn")
            self.assertIn(fee["fee"], self.page.js("document.querySelector('.tdb__meta').textContent"))
            self.assertEqual(self.page.js("document.querySelector('.tdb__net b').textContent"), desk["best"]["net"])
            self.assertEqual(self.page.js(PS.BAD % json.dumps(".tdb__meta *")), [], frame)
            if os.environ.get("T1079_SHOTS"):
                self.page.screenshot(os.path.join(os.environ["T1079_SHOTS"], "desk-fee_%s.png" % frame))


if __name__ == "__main__":
    unittest.main()
