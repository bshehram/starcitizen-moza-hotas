"""Stage CG2 part B1 (dashboard/UPDATES.md phase 4; design/updates/cargo/CARGO.md, "Each element": the goods
table; UP-R44; rulings U111, U113): the goods table, the ore table's component over a third spec, as a layer over
the view region with one door, the button "Goods table" in the desk panel's "Picked".

The catalog is never the scene's own: `catalogs.goods_doc` over an invented price table written here (PRICES, with
a place-name stub), given a rev of the test's own and fed for `GET /api/catalog/goods` by a fetch stub (GT_FEED,
U113); `POST /api/picks/group` is answered by the same stub, never by the service. The picks group is put over the
board's through test_page_browser's TRK_FEED (`window.__trk.show(view, model, picks)`), and the views under the
layer (Cargo, Now) are test_views_tracker's models, made in-process. One service on run_a.log; skips without Edge.

With `CG2_CAPTURES` naming a folder, the frames test writes each table screen's capture there (`t2_P-on.png`,
`t4-now_L-off_bar.png`, ...), and with `CG2_MEASURED` naming a file, the rows wholly in sight per screen and frame.
"""
import copy
import json
import os
import re
import tempfile
import time
import types
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_browser as T
from test_page_contracts_table import FRAME, TO_REFUSED

HERE = Path(__file__).resolve().parent
APP = HERE.parent / "web" / "app.js"
REV = "gtab-test-01"
SPOT = "example-mining-outpost"          # the place here: a key of a row's `at`
SPOT_NAME = "Example Mining Outpost"

# ---------------------------------------------------------------------------------- the invented price table
PLACES = {"example-mining-outpost": ("Stanton", "Example Mining Outpost"), "example-station": ("Pyro", "Example Station"),
          "example-trade-hub": ("Nyx", "Example Trade Hub"), "example-refinery-station": ("Stanton", "Example Refinery Station"),
          "example-deep-space": ("Nyx", "Example Deep Space Mining Outpost Seven A"), "example-city": ("Pyro", "Example City")}
TERM = {p: str(i + 1) for i, p in enumerate(PLACES)}
LONG = "Example Good With A Very Long Commodity Name For The Row Edges"


def _row(place, buy, sell, date):
    return {"terminal": int(TERM[place]), "place": place, "buy": buy, "sell": sell, "date": date}


def prices_doc():
    goods = {}
    buys = ("example-trade-hub", "example-deep-space", "example-refinery-station")
    for i in range(40):
        b = 1000 + 211 * i
        s = b + (i * 397) % 2600 - 200
        sell_at = "example-station" if i % 2 == 0 else ("example-city", "example-trade-hub")[(i // 2) % 2]
        rows = [_row(buys[i % 3], b, None, "2026-12-0%d" % (1 + i % 3)), _row(sell_at, None, s, "2026-11-2%d" % (4 + i % 5))]
        if i % 2 == 0:
            rows.append(_row(SPOT, b + 300, None, "2026-12-01"))
            if i % 4 == 0:
                rows.append(_row(SPOT, None, s - 100, "2026-11-28"))
        goods["Example Good %02d" % i] = {"rows": rows}
    goods["Quartz"] = {"rows": [_row("example-deep-space", 19840, None, "2026-12-03"), _row("example-refinery-station", None, 21780, "2026-11-26"),
                                _row(SPOT, 20040, None, "2026-12-01"), _row(SPOT, None, 19930, "2026-11-28")]}
    goods["Sold Only"] = {"rows": [_row(SPOT, 7300, None, "2026-12-01"), _row("example-station", None, 9000, "2026-11-27")]}
    goods["Bought Only"] = {"rows": [_row("example-trade-hub", 4000, None, "2026-12-02"), _row(SPOT, None, 5200, "2026-11-29")]}
    goods["No Margin Good"] = {"rows": [_row("example-city", 500, None, "2026-12-02")]}
    goods["Losing Good"] = {"rows": [_row("example-station", 9000, None, "2026-12-02"), _row("example-city", None, 8000, "2026-12-01")]}
    goods[LONG] = {"rows": [_row("example-deep-space", 1234567, None, "2026-12-03"), _row("example-deep-space", None, 1351773, "2026-11-30"),   # +117,206 a SCU: the mockup's longest margin
                            _row(SPOT, 1300000, None, "2026-12-02"), _row(SPOT, None, 1350000, "2026-11-30")]}
    return {"terminals": {TERM[p]: {"terminal": "T" + TERM[p], "type": "commodity", "place": p, "system": PLACES[p][0]} for p in PLACES},
            "commodities": goods}


class Names:
    """A place table that names every place of PRICES (no short names)."""

    def place_short(self, place):
        return None

    def place_name(self, place):
        return PLACES.get(place, (None, None))[1]


def doc_of(ref, rev=REV):
    from scdash import catalogs
    d = catalogs.goods_doc(ref, Names())
    d["rev"] = rev
    return d


# the fetch stub: the goods catalog's answer (`cat`: {status, body}, or "hold" for one that never comes) and
# POST /api/picks/group (`answer`; `hold` true keeps the answer until `release()`)
GT_FEED = r"""
(() => {
  const g = window.__gt = { cat: null, catHits: 0, reqs: [], answer: { status: 200, body: { ok: true } }, hold: false, release: null };
  const prev = window.fetch.bind(window);
  const json = (status, body) => new Response(JSON.stringify(body), { status: status, headers: { "Content-Type": "application/json" } });
  window.fetch = (url, opt) => {
    const u = String(url);
    if (u === "/api/catalog/goods") {
      g.catHits++;
      if (g.cat === "hold") return new Promise((r) => { g.catRelease = () => { const c = g.cat === "hold" ? { status: 503, body: { error: "released" } } : g.cat; r(json(c.status, c.body)); }; });
      const c = g.cat || { status: 503, body: { error: "no catalog fed" } };
      return Promise.resolve(json(c.status, c.body));
    }
    if (opt && opt.method === "POST" && u === "/api/picks/group") {
      g.reqs.push(JSON.parse(opt.body));
      if (g.hold) return new Promise((r) => { g.release = () => { g.release = null; r(json(g.answer.status, g.answer.body)); }; });
      return Promise.resolve(json(g.answer.status, g.answer.body));
    }
    return prev(url, opt);
  };
})();
"""

# the layer as drawn
READ = r"""
(() => {
  const L = document.getElementById("layer");
  const drawn = (n) => !!n && n.getClientRects().length > 0;
  const rows = Array.from(L.querySelectorAll(".otab__rows > .orow")).map((r) => ({
    id: r.dataset.id, ticked: r.querySelector(".tick input").checked, can: !r.querySelector(".tick input").disabled, cls: r.className,
    cells: Array.from(r.children).filter((c) => c.tagName === "SPAN" && drawn(c)).map((c) => c.textContent),
    here: Array.from(r.querySelectorAll(".grow__h")).filter(drawn).map((c) => c.textContent),
    line2: Array.from(r.querySelectorAll(".orow__line2 .orow__f")).filter(drawn).map((f) => f.textContent),
    refuse: (r.querySelector(".orow__refuse") || {}).textContent || null }));
  const sys = L.querySelector('.seg[data-filter="system"] input:checked');
  return { open: !L.hidden && L.dataset.kind === "goods", rows: rows, cls: L.firstChild ? L.firstChild.className : null,
           src: Array.from(L.querySelectorAll(".otab__src")).map((n) => n.textContent),
           asof: Array.from(L.querySelectorAll(".asof")).map((n) => n.textContent),
           systems: Array.from(L.querySelectorAll('.seg[data-filter="system"] .seg__b')).map((b) => b.textContent),
           system: sys ? sys.closest("label").textContent : null,
           hereSeg: Array.from(L.querySelectorAll('.seg[data-filter="here"] .seg__b')).map((b) => b.textContent),
           heads: Array.from(L.querySelectorAll(".otab__cols .colh")).filter(drawn).map((b) => [b.textContent, b.disabled === true, b.getAttribute("aria-sort")]),
           count: (L.querySelector(".otab__count") || {}).textContent || null,
           send: L.querySelector(".otab__send") ? [L.querySelector(".otab__send").textContent, L.querySelector(".otab__send").disabled] : null,
           left: Array.from(L.querySelectorAll(".otab__left")).map((n) => n.textContent),
           first: (L.querySelector(".otab__first") || {}).textContent || null,
           wait: (L.querySelector(".v__wait") || {}).textContent || null,
           fail: L.querySelector(".vfail") ? Array.from(L.querySelectorAll(".vfail p")).map((p) => p.textContent) : null,
           text: L.textContent, toast: drawn(document.getElementById("toast")) ? document.getElementById("toast").textContent : null,
           door: !!document.querySelector('#panel .ppick__grp[data-group=goods] .pbtn') };
})()
"""

# no figure, day or margin cut in the rows wholly in sight: the margin and the here columns whole, each price's figure
# and day inside its cell, the here line's text whole
UNCUT = r"""
(() => {
  const rowsEl = document.querySelector("#layer .otab__rows");
  if (!rowsEl) return [];
  const rb = rowsEl.getBoundingClientRect(), drawn = (n) => !!n && n.getClientRects().length > 0, cut = [];
  for (const r of rowsEl.children) {
    const b = r.getBoundingClientRect();
    if (b.top < rb.top - 0.5 || b.bottom > rb.bottom + 0.5) continue;
    for (const c of r.querySelectorAll(".grow__m, .grow__h")) if (drawn(c) && c.scrollWidth > c.clientWidth + 1) cut.push(r.dataset.id + ": " + c.textContent);
    for (const n of r.querySelectorAll(".grow__p .num, .grow__p .fdate")) {
      const cell = n.closest(".grow__p").getBoundingClientRect(), nb = n.getBoundingClientRect();
      if (nb.right > cell.right + 0.5) cut.push(r.dataset.id + ": " + n.textContent);
    }
    for (const f of r.querySelectorAll(".orow__f.grow__n2 > span")) if (drawn(f) && f.scrollWidth > f.clientWidth + 1) cut.push(r.dataset.id + ": " + f.textContent);
  }
  return cut;
})()
"""

# the design's rows wholly in sight [P-on, P-on bar, P-off, P-off bar, L-on, L-on bar, L-off, L-off bar] (THE DESIGN's table)
ROWS = {"t1": [8, 7, 14, 13, 6, 5, 6, 5], "t2": [8, 7, 15, 14, 6, 5, 6, 5], "t3": [8, 7, 14, 13, 6, 5, 6, 5], "t4": [8, 7, 11, 11, 6, 5, 6, 5],
        "t5": [8, 7, 15, 14, 6, 5, 6, 5], "t7": [8, 7, 14, 13, 6, 5, 6, 5],
        "t1-now": [8, 7, 14, 13, 5, 4, 5, 4], "t2-now": [8, 7, 15, 14, 6, 5, 6, 5], "t3-now": [8, 7, 14, 13, 6, 4, 6, 4],
        "t4-now": [8, 7, 11, 11, 6, 5, 6, 5], "t5-now": [8, 7, 15, 14, 6, 5, 6, 5], "t7-now": [8, 7, 14, 13, 5, 4, 5, 4]}
NOW_REGION = {"P-on": 1006, "P-off": 1486, "L-on": 811, "L-off": 811}   # over Now (THE DESIGN's regions)


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class GoodsTableInTheBrowser(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        import test_views_tracker as TVT
        from scdash.refdata import RefData
        tmp = tempfile.TemporaryDirectory(prefix="scdash-goods-")
        cls.addClassCleanup(tmp.cleanup)
        path = Path(tmp.name) / "prices.json"
        path.write_text(json.dumps(prices_doc()), encoding="utf-8")
        cls.ref = RefData(prices=path)
        cls.doc = doc_of(cls.ref)
        rows = {r["key"]: r for r in cls.doc["rows"]}
        assert rows["Sold Only"]["at"][SPOT] == {"buy": "7,300", "sell": None, "buy_date": "Dec 1"}, rows["Sold Only"]["at"]
        assert "margin" not in rows["No Margin Good"] and rows["Losing Good"]["margin"]["value"] < 0, "the invented edges"
        assert cls.doc["goods_text"] and cls.doc["prices_from"], "the addendum's keys"
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        cls.models = TVT.models(TVT.Play(TVT.tables(holder)).st)
        cls.scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z")
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(T.GUARD, T.TRK_FEED, GT_FEED))
        cls.addClassCleanup(cls.page.close)
        cls.page.call("Page.bringToFront")
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")
        cls.page.size(1080, 1920)
        cls.page.js("document.documentElement.dataset.terminal = 'off'")

    # --- helpers
    def group(self, items=(), rev=REV, here=None, here_name=None, left_out=0, max_=6, revs=True):
        g = {"goods": {"items": [{"key": k} for k in items], "text": "Picked 4:11 PM" if items else None, "left_out": left_out,
                       "max": max_, "showing": "picks" if items else None, "plan_goods": [], "can_switch": False,
                       "here": here, "here_name": here_name}}
        g["catalog_revs"] = {"contracts": None, "goods": rev, "blueprints": None} if revs else {"contracts": None, "blueprints": None}
        return g

    def at_spot(self, items=(), **kw):
        return self.group(items, here=SPOT, here_name=SPOT_NAME, **kw)

    def show(self, view="cargo", picks=None, bar=False):
        picks = self.group() if picks is None else picks
        self.page.js("window.__trk.show(%s, %s, %s)" % (json.dumps(view), json.dumps(self.models[view]), json.dumps(picks)))
        if bar:
            self.page.js("""(() => { const g = window.__trk, e = g.edit;
              g.edit = (p) => { p = e(p); if (p.board) p.board.view = Object.assign({}, p.board.view, { picked: true, auto: "now" }); return p; };
              g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) }); })()""")
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--%s'" % view, 10), view)
        time.sleep(0.3)

    def message(self, n=1):
        for _ in range(n):
            self.page.js("window.__trk.fn({ data: JSON.stringify(window.__trk.edit(JSON.parse(window.__trk.last))) })")
            time.sleep(0.15)

    def feed(self, doc=None, status=200):
        self.page.js("window.__gt.cat = %s; window.__gt.reqs = []; window.__gt.hold = false; window.__gt.answer = {status: 200, body: {ok: true}}"
                     % json.dumps("hold" if doc == "hold" else {"status": status, "body": self.doc if doc is None else doc}))

    def read(self):
        return self.page.js(READ)

    def click(self, sel):
        self.assertTrue(self.page.js("(() => { const b = document.querySelector(%s); if (!b) return false; b.click(); return true; })()"
                                     % json.dumps(sel)), "no %s" % sel)
        time.sleep(0.15)

    def open_from_panel(self):
        self.click("#panel .ppick__grp[data-group=goods] .pbtn")
        self.assertTrue(self.page.wait("!document.getElementById('layer').hidden && document.getElementById('layer').dataset.kind === 'goods'", 5))
        self.page.wait("!!document.querySelector('#layer .otab__rows, #layer .vfail, #layer .otab__state')", 5)
        time.sleep(0.3)

    def row(self, key):
        return '#layer .orow[data-id="%s"]' % key

    def tick(self, key):
        self.click(self.row(key) + " .tick")

    def ticked(self):
        return [x["id"] for x in self.read()["rows"] if x["ticked"]]

    def ids(self):
        return [x["id"] for x in self.read()["rows"]]

    def back(self):
        if self.page.js("!document.getElementById('layer').hidden && document.getElementById('layer').dataset.kind === 'goods'"):
            self.page.js("(() => { const b = Array.from(document.querySelectorAll('#layer .pbtn--quiet')).find((x) => x.textContent === 'Back'); if (b) b.click(); })()")
            time.sleep(0.2)

    def setUp(self):
        self.reload()

    def reload(self):
        """A fresh page: a failed or held catalog stays so until Try again (NP-R48)."""
        self.page.call("Page.reload")
        self.assertTrue(self.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk && !!window.__trk.last", 20))
        self.page.size(1080, 1920)
        self.page.js("document.documentElement.dataset.terminal = 'off'")
        self.feed()
        self.show()
        self.page.js("window.__trk.errs = []")

    def tearDown(self):
        self.back()
        self.page.js("window.__gt.hold = false; if (window.__gt.release) window.__gt.release()")
        time.sleep(0.2)
        self.assertEqual(self.page.js("window.__trk.errs"), [], "no error on the page")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    # --- UP-R44: the component's third spec (static)
    def test_the_component_over_a_third_spec(self):
        src = APP.read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"otabTable\(GOODS_TABLE,", src)), 1)
        self.assertEqual(len(re.findall(r'h\("div", "orow"', src)), 1, "a row is built in the component alone")
        part = src[src.index("// ---------------------------------------------------------------- the goods table"):
                   src.index("// ---------------------------------------------------------------- the contract tracker")]
        self.assertNotIn("innerHTML", part)
        self.assertNotIn('"est."', part, "no est. added")
        self.assertNotIn("toLocaleString", part, "the page formats no figure")
        self.assertNotIn('"HERE"', part, "no HERE mark in the table")

    # --- the one door, the top line, the heads, Back
    def test_the_door_opens_the_layer_and_back_returns_to_the_view(self):
        self.assertTrue(self.read()["door"], "the panel's door is drawn with a goods group")
        self.open_from_panel()
        r = self.read()
        self.assertTrue(r["open"])
        self.assertEqual(r["src"], [self.doc["goods_text"]], "no place here: the catalog's goods_text as sent, alone")
        self.assertEqual(r["asof"], [self.doc["prices_from"]], "prices_from once")
        self.assertEqual(r["systems"], ["Nyx", "Pyro", "Stanton", "All"], "the rows' systems A to Z, then All")
        self.assertEqual(r["system"], "All")
        self.assertEqual(r["hereSeg"], [], "no here filter with picks.goods.here null")
        self.assertNotIn("otab--here", r["cls"])
        self.assertEqual([x["here"] for x in r["rows"] if x["here"]], [], "no here column")
        self.assertFalse(any(f.startswith("Here") for x in r["rows"] for f in x["line2"]), "no here line")
        self.assertEqual(r["first"], "Tick up to six goods to see them as cards on Cargo: where each is cheapest, where it pays most, and the margin.")
        self.assertEqual(r["count"], "0 of 6 picked")
        self.assertEqual(r["send"], ["Show goods", True])
        self.assertEqual([h[0] for h in r["heads"]], ["Goods", "Margin", "Buy at", "Sell at", "Systems"])
        self.assertEqual([h for h in r["heads"] if h[2]], [["Margin", False, "descending"]], "opened on the margin, the highest first")
        self.assertEqual([h[0] for h in r["heads"] if h[1]], ["Systems"], "the second line's head does not sort")
        # the opening order: the margin from the highest, no margin last
        rows = {x["key"]: x for x in self.doc["rows"]}
        vals = [rows[i]["margin"]["value"] if "margin" in rows[i] else None for i in self.ids()]
        some = [v for v in vals if v is not None]
        self.assertEqual(some, sorted(some, reverse=True))
        self.assertEqual(vals[len(some):], [None] * (len(vals) - len(some)), "no margin last")
        self.assertIn("No Margin Good", self.ids()[len(some):])
        # a row: the margin as sent, BUY AT and SELL AT with the price, its day in brackets and the place, the systems line
        q = next(x for x in r["rows"] if x["id"] == "Quartz")
        self.assertEqual(q["cells"][:4], ["Quartz", rows["Quartz"]["margin"]["text"],
                                          "19,840 (Dec 3) Example Deep Space Mining Outpost Seven A", "21,780 (Nov 26) Example Refinery Station"])
        self.assertEqual(q["line2"], ["SystemsBuy in Nyx · sell in Stanton"])
        lose = next(x for x in r["rows"] if x["id"] == "Losing Good")
        self.assertIn("grow__m--neg", self.page.js("document.querySelector('%s .grow__m').className" % self.row("Losing Good")), "a margin below 0 is muted")
        self.assertEqual(lose["cells"][1], rows["Losing Good"]["margin"]["text"], "its text as sent")
        self.assertNotIn("grow__m--neg", self.page.js("document.querySelector('%s .grow__m').className" % self.row("Quartz")))
        self.assertNotIn("undefined", r["text"])
        self.assertNotIn("()", r["text"])
        self.click('#layer .otab__bar > .pbtn--quiet')
        self.assertTrue(self.page.js("document.getElementById('layer').hidden"))
        self.assertEqual(self.page.js("document.getElementById('view-host').className"), "v v--cargo", "the view under it")

    def test_the_place_here_the_top_line_the_here_line_and_columns(self):
        self.show(picks=self.at_spot())
        self.open_from_panel()
        r = self.read()
        self.assertEqual(r["src"], [self.doc["goods_text"] + " · at " + SPOT_NAME])
        self.assertIn("otab--here", r["cls"])
        self.assertEqual(r["hereSeg"], ["Sold here", "Bought here"])
        q = next(x for x in r["rows"] if x["id"] == "Quartz")
        self.assertEqual(q["line2"], ["Hereyou buy 20,040 (Dec 1) · you sell 19,930 (Nov 28)", "SystemsBuy in Nyx · sell in Stanton"],
                         "the here line: each figure with its own day")
        s = next(x for x in r["rows"] if x["id"] == "Sold Only")
        self.assertEqual(s["line2"][0], "Hereyou buy 7,300 (Dec 1)", "the half whose figure is null is left out")
        b = next(x for x in r["rows"] if x["id"] == "Bought Only")
        self.assertEqual(b["line2"][0], "Hereyou sell 5,200 (Nov 29)")
        n = next(x for x in r["rows"] if x["id"] == "No Margin Good")
        self.assertEqual(n["line2"], ["SystemsBuy in Pyro"], "a row without the place has no here line")
        self.assertEqual([h[0] for h in r["heads"]], ["Goods", "Margin", "Buy at", "Sell at", "Here", "Systems"])
        self.assertEqual([h[0] for h in r["heads"] if h[1]], ["Here", "Systems"], "the here heads do not sort")
        # L-off (from 1700 px): the here line as two columns on line 1, quiet heads; the second line keeps the systems
        self.page.size(1920, 1080)
        time.sleep(0.6)
        r = self.read()
        q = next(x for x in r["rows"] if x["id"] == "Quartz")
        self.assertEqual(q["here"], ["20,040 (Dec 1)", "19,930 (Nov 28)"])
        self.assertEqual(q["line2"], ["SystemsBuy in Nyx · sell in Stanton"])
        s = next(x for x in r["rows"] if x["id"] == "Sold Only")
        self.assertEqual(s["here"], ["7,300 (Dec 1)", ""])
        self.assertEqual([h[0] for h in r["heads"] if h[1]], ["Buy here", "Sell here", "Systems"])
        sizes = self.page.js("Array.from(document.querySelectorAll('#layer .otab__cols .colh')).filter((b) => /^(Buy at|Buy here|Sell here)$/.test(b.textContent))"
                             ".map((b) => getComputedStyle(b).fontSize + ' ' + getComputedStyle(b).fontWeight)")
        self.assertEqual(len(sizes), 3)
        self.assertEqual(len(set(sizes)), 1, "the here columns' heads in the heads' type, not the cells': %s" % sizes)
        self.page.size(1080, 1920)
        time.sleep(0.3)

    # --- the filters (item 3, finding 7)
    def test_sold_here_bought_here_and_the_system(self):
        self.show(picks=self.at_spot())
        self.open_from_panel()
        all_ids = self.ids()
        self.click('#layer .seg[data-filter="here"] .seg__b[data-value="sold"] input')
        ids = self.ids()
        self.assertIn("Sold Only", ids, "at[here].buy 7,300: the terminal sells it")
        self.assertNotIn("Bought Only", ids)
        self.assertNotIn("No Margin Good", ids)
        rows = {x["key"]: x for x in self.doc["rows"]}
        self.assertEqual(sorted(ids), sorted(k for k in all_ids if SPOT in rows[k]["at"] and rows[k]["at"][SPOT]["buy"] is not None))
        self.click('#layer .seg[data-filter="here"] .seg__b[data-value="sold"] input')
        self.click('#layer .seg[data-filter="here"] .seg__b[data-value="bought"] input')
        ids = self.ids()
        self.assertNotIn("Sold Only", ids, "at[here].sell null: hidden by Bought here")
        self.assertIn("Bought Only", ids)
        self.assertEqual(sorted(ids), sorted(k for k in all_ids if SPOT in rows[k]["at"] and rows[k]["at"][SPOT]["sell"] is not None))
        self.click('#layer .seg[data-filter="here"] .seg__b[data-value="bought"] input')
        self.assertEqual(sorted(self.ids()), sorted(all_ids))
        # the system: a row is kept when either side is in it
        self.click('#layer .seg[data-filter="system"] .seg__b[data-value="Pyro"] input')
        ids = self.ids()
        want = [k for k in all_ids if any((rows[k].get(s) or {}).get("system") == "Pyro" for s in ("buy", "sell"))]
        self.assertEqual(sorted(ids), sorted(want))
        self.assertIn("No Margin Good", ids, "the buy side alone")
        self.assertNotIn("Quartz", ids)

    def test_a_filter_never_hides_a_ticked_row(self):
        self.show(picks=self.at_spot())
        self.open_from_panel()
        self.tick("Quartz")
        self.tick("Bought Only")
        for sel in ('.seg[data-filter="system"] .seg__b[data-value="Pyro"] input', '.seg[data-filter="here"] .seg__b[data-value="sold"] input'):
            self.click("#layer " + sel)
            self.assertTrue({"Quartz", "Bought Only"} <= set(self.ids()), sel)
        self.assertNotIn("Example Good 01", self.ids(), "the filters do hide an unticked row")
        # with the place gone the here filter is not offered and filters nothing
        self.show(picks=self.group())
        r = self.read()
        self.assertTrue(r["open"])
        self.assertEqual(r["hereSeg"], [])
        self.assertEqual(sorted(self.ticked()), ["Bought Only", "Quartz"], "the draft kept")

    # --- the draft: the order ticked, the seventh refused, kept through messages and a view change; the send (item 2)
    def test_a_draft_survives_messages_and_a_view_change_and_the_send_is_exact(self):
        self.open_from_panel()
        self.tick("Quartz")
        self.message(3)
        self.show("now")
        self.message(1)
        r = self.read()
        self.assertTrue(r["open"], "the layer stays over a view changing under it")
        self.assertEqual(self.ticked(), ["Quartz"])
        self.assertEqual(r["count"], "1 of 6 picked")
        self.assertEqual(r["send"], ["Show 1 good", False])
        self.click("#layer .otab__send")
        self.assertEqual(self.page.js("window.__gt.reqs"), [{"group": "goods", "items": [{"key": "Quartz"}]}])
        self.show("now", self.group(["Quartz"]))
        self.assertTrue(self.page.wait("document.getElementById('layer').hidden", 5), "the layer closes when the list sent arrives")
        # six, in the order ticked
        self.feed()
        self.show("cargo", self.group(["Quartz"]))
        self.open_from_panel()
        self.assertEqual(self.ticked(), ["Quartz"], "the stored pick stands ticked and first")
        six = ["Example Good 05", "Sold Only", "Example Good 12", LONG, "Losing Good"]
        for k in six:
            self.tick(k)
        self.click("#layer .otab__send")
        self.assertEqual(self.page.js("window.__gt.reqs"), [{"group": "goods", "items": [{"key": k} for k in ["Quartz"] + six]}])

    def test_a_seventh_is_refused_as_the_ore_table_refuses_it(self):
        self.open_from_panel()
        keys = self.ids()[:7]
        for k in keys:
            self.tick(k)
        r = self.read()
        self.assertEqual(sorted(self.ticked()), sorted(keys[:6]))
        refused = [x for x in r["rows"] if x["refuse"]]
        self.assertEqual([x["id"] for x in refused], [keys[6]])
        self.assertEqual(refused[0]["refuse"], "Six at most: untick one to pick %s." % keys[6])
        self.assertIn("otab__count--full", self.page.js("document.querySelector('#layer .otab__count').className"))

    def test_a_row_that_cannot_be_picked(self):
        doc = copy.deepcopy(self.doc)
        next(r for r in doc["rows"] if r["key"] == "Quartz")["pickable"] = False
        doc["rev"] = REV + "-nopick"
        self.feed(doc)
        self.show(picks=self.group(rev=doc["rev"]))
        self.open_from_panel()
        q = next(x for x in self.read()["rows"] if x["id"] == "Quartz")
        self.assertFalse(q["can"])
        self.assertIn("orow--nopick", q["cls"])
        self.assertEqual(q["cells"][0], "Quartzcan't be picked")
        self.tick("Quartz")
        self.assertEqual(self.ticked(), [])

    def test_a_click_acts_on_the_row_it_was_made_on(self):
        """UPDATES §10 item 11: a message re-sorts the table (a catalog of another revision, margins the other way)
        between the pointer going down on a tick and the click: no other row is ticked."""
        self.open_from_panel()
        first = self.ids()[0]
        pt = self.page.js("(() => { const b = document.querySelector('%s .tick').getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; })()"
                          % self.row(first))
        doc = copy.deepcopy(self.doc)
        for r in doc["rows"]:
            if "margin" in r:
                r["margin"]["value"] = -r["margin"]["value"]
        doc["rev"] = REV + "-resorted"
        self.feed(doc)
        self.page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": pt[0], "y": pt[1]})
        self.page.call("Input.dispatchMouseEvent", {"type": "mousePressed", "x": pt[0], "y": pt[1], "button": "left", "clickCount": 1})
        self.show(picks=self.group(rev=doc["rev"]))
        self.assertTrue(self.page.wait("!!document.querySelector('#layer .otab__rows .orow') && document.querySelector('#layer .otab__rows .orow').dataset.id !== %s"
                                       % json.dumps(first), 5), "the table re-sorted under the pointer")
        under = self.page.js("document.elementFromPoint(%f, %f).closest('.orow').dataset.id" % (pt[0], pt[1]))
        self.assertNotEqual(under, first)
        self.page.call("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": pt[0], "y": pt[1], "button": "left", "clickCount": 1})
        time.sleep(0.3)
        self.assertNotIn(under, self.ticked(), "the row slid under the pointer is not ticked")
        self.assertIn(self.ticked(), ([], [first]))

    # --- the states (item 4)
    def test_loading_failed_and_an_older_service(self):
        self.feed("hold")
        self.show(picks=self.group(rev=REV + "-hold"))
        self.open_from_panel()
        r = self.read()
        self.assertEqual(r["wait"], "Loading the goods table…")
        self.assertEqual(r["rows"], [])
        self.page.js("window.__gt.cat = %s; window.__gt.catRelease()" % json.dumps({"status": 503, "body": {"error": "the catalog could not be built: TableError"}}))
        self.assertTrue(self.page.wait("!!document.querySelector('#layer .vfail')", 5))
        self.assertEqual(self.read()["fail"][:2], ["The goods table could not be loaded", "the catalog could not be built: TableError"],
                         "the answer's own error in the built failed look")
        self.back()
        self.feed()
        for label, picks in (("no goods group", {"goods": None, "catalog_revs": {"contracts": None, "goods": REV, "blueprints": None}}),
                             ("no goods key in catalog_revs", self.group(revs=False)),
                             ("no catalog_revs", dict(self.group(), catalog_revs=None))):
            with self.subTest(label):
                self.show(picks=picks)
                self.assertFalse(self.read()["door"], "no door")
                self.assertFalse(self.read()["open"])
        self.show()

    def test_no_price_table(self):
        self.feed({"schema": 1, "rev": REV + "-none", "prices_from": None, "goods_text": None, "rows": []})
        self.show(picks=self.group(rev=REV + "-none"))
        self.open_from_panel()
        r = self.read()
        self.assertEqual(r["left"], ["No price table on this PC: there are no goods to pick."])
        self.assertEqual([h[0] for h in r["heads"]], ["Goods", "Margin", "Buy at", "Sell at", "Systems"], "the heads")
        self.assertEqual(r["rows"], [])
        self.assertIsNone(r["send"], "nothing to pick: no send")

    def test_picks_the_table_does_not_have(self):
        for n, want in ((0, []), (1, ["Not in the price table:1"]), (3, ["Not in the price table:3"])):
            with self.subTest(left_out=n):
                self.show(picks=self.group(["Quartz"], left_out=n))
                self.open_from_panel()
                self.assertEqual(self.read()["left"], want)
                self.back()

    def test_a_catalog_from_before_the_addendums_keys(self):
        doc = copy.deepcopy(self.doc)
        doc.pop("goods_text")
        for r in doc["rows"]:
            for e in r["at"].values():
                e.pop("buy_date", None)
                e.pop("sell_date", None)
        doc["rev"] = REV + "-old"
        self.feed(doc)
        self.show(picks=self.group(rev=doc["rev"]))
        self.open_from_panel()
        self.assertEqual(self.read()["src"], [], "no count, no place: no top line")
        self.back()
        self.show(picks=self.at_spot(rev=doc["rev"]))
        self.open_from_panel()
        r = self.read()
        self.assertEqual(r["src"], ["at " + SPOT_NAME], "the top line without the count")
        q = next(x for x in r["rows"] if x["id"] == "Quartz")
        self.assertEqual(q["line2"][0], "Hereyou buy 20,040 · you sell 19,930", "a here figure without a day")
        self.assertNotIn("()", r["text"])
        self.assertNotIn("undefined", r["text"])
        self.assertNotIn("null", r["text"])

    # --- the frames: every T screen over Cargo and over Now, four frames, the hand-pick bar off and on
    def test_the_frames(self):
        import test_page_combat as PC
        caps, measured = os.environ.get("CG2_CAPTURES"), os.environ.get("CG2_MEASURED")
        out, frame_now = [], [""]
        three = ["Quartz", "Example Good 04", "Sold Only"]

        def t1(view, bar):
            self.feed()
            self.show(view, self.group(), bar=bar)
            self.open_from_panel()

        def t2(view, bar):             # at a terminal, three ticked: the here line or columns
            self.feed()
            self.show(view, self.at_spot(three), bar=bar)
            self.open_from_panel()

        def t3(view, bar):             # six ticked and a seventh refused, scrolled to it
            self.feed()
            self.show(view, self.group(), bar=bar)
            self.open_from_panel()
            for k in self.ids()[:7]:
                self.tick(k)
            self.page.js(TO_REFUSED)

        def t4(view, bar):             # filters: Pyro, Sold here; a ticked row stays
            self.feed()
            self.show(view, self.at_spot(["Quartz"]), bar=bar)
            self.open_from_panel()
            self.click('#layer .seg[data-filter="system"] .seg__b[data-value="Pyro"] input')
            self.click('#layer .seg[data-filter="here"] .seg__b[data-value="sold"] input')

        def t5(view, bar):             # the rows' edges: the longest name and place, can't be picked, the last rows
            doc = copy.deepcopy(self.doc)
            for r in doc["rows"]:
                if r["key"] in (LONG, "Example Good 07"):
                    r["pickable"] = False
            doc["rev"] = REV + "-t5"
            self.feed(doc)
            self.show(view, self.at_spot(["Quartz"], rev=doc["rev"]), bar=bar)   # a pick stored: no first-time line, as the design's t5
            self.open_from_panel()

        def t6_loading(view, bar):
            self.feed("hold")
            self.show(view, self.group(rev=REV + "-t6-" + frame_now[0]), bar=bar)
            self.open_from_panel()

        def t6_build(view, bar):
            self.feed({"error": "the catalog could not be built: TableError"}, status=503)
            self.show(view, self.group(rev=REV + "-t6b-" + frame_now[0]), bar=bar)
            self.open_from_panel()

        def t6_noprice(view, bar):
            self.feed({"schema": 1, "rev": REV + "-t6n", "prices_from": None, "goods_text": None, "rows": []})
            self.show(view, self.group(rev=REV + "-t6n"), bar=bar)
            self.open_from_panel()

        def t7(view, bar):             # a pick the table no longer has
            self.feed()
            self.show(view, self.group(["Quartz"], left_out=1), bar=bar)
            self.open_from_panel()

        screens = (("t1", t1), ("t2", t2), ("t3", t3), ("t4", t4), ("t5", t5), ("t6-loading", t6_loading), ("t6-build", t6_build),
                   ("t6-noprice", t6_noprice), ("t7", t7))
        for over in ("cargo", "now"):
            for base, make in screens:
                sid = base if over == "cargo" else base + "-now"
                for i, (frame, _, _, _) in enumerate(PC.FRAMES):
                    for bar in (False, True):
                        with self.subTest(screen=sid, frame=frame, bar=bar):
                            self.back()
                            if i == 0 and not bar:     # each screen from a fresh page: a held or failed catalog stays so (NP-R48)
                                self.assertEqual(self.page.js("window.__trk.errs"), [], "no error on the page before %s" % sid)
                                self.reload()
                            want = (PC.REGION[frame][1] if over == "cargo" else NOW_REGION[frame]) - (PC.BAR if bar else 0)
                            frame_now[0] = "%s%s%s" % (over, frame, bar)
                            PC.CombatRecordsInTheBrowser.region(self.page, frame, want)
                            make(over, bar)
                            got = PC.CombatRecordsInTheBrowser.region(self.page, frame, want)
                            self.assertEqual(got[1], want, "the region")
                            if base == "t3":
                                self.page.js(TO_REFUSED)
                            time.sleep(0.4)
                            m = self.page.js(FRAME)
                            if caps:
                                Path(caps).mkdir(parents=True, exist_ok=True)
                                self.page.screenshot(str(Path(caps) / ("%s_%s%s.png" % (sid, frame, "_bar" if bar else ""))))
                            out.append("%s %s%s region %s rows wholly in sight %d of %d" % (sid, frame, " bar" if bar else "", m["region"], m["whole"], m["rows"]))
                            self.assertEqual(m["small"], [], "nothing under 18 px")
                            self.assertEqual(m["past"], [], "no box past the layer")
                            self.assertEqual(m["scrolls"], [], "only the rows scroll")
                            self.assertEqual(self.page.js(UNCUT), [], "no figure, day or margin cut")
                            if sid in ROWS:
                                self.assertGreater(m["rows"], 0, "the rows are drawn")
                                need = ROWS[sid][2 * i + (1 if bar else 0)]
                                self.assertGreaterEqual(m["whole"], min(need, m["rows"]), "rows wholly in sight, the design's %d" % need)
        if measured:
            Path(measured).write_text("\n".join(out) + "\n", encoding="utf-8")
        self.back()
        self.page.size(1080, 1920)
        self.page.js("document.documentElement.dataset.terminal = 'off'")
        self.feed()
        self.show()


if __name__ == "__main__":
    unittest.main()
