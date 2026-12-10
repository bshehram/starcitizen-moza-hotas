"""Stage CG2 part B2 (dashboard/UPDATES.md phase 4, UP-R44's ways in; design/updates/cargo/CARGO.md "Each element":
Buy here and "Picked"; design/updates/tracker/TRACKER.md "C, Picked" `c-full`; rulings U111, U113): the goods table's
ways in, and "Picked"'s GOODS group whole.

- "Picked"'s GOODS group: the picked goods' keys joined by ", " on up to two lines (whole in the line's title), the
  group's `text`, the left-out line (the table's fixed caption with `left_out` as its figure, only above 0), "Goods
  table", "Clear" (one `POST /api/picks/group` with `items: []`, through change()) and part A2's switch exactly while
  `can_switch` (one `POST /api/picks/group/show` with exactly its body; nothing new drawn until the next message);
  empty: "Nothing picked" and "Goods table" alone;
- the three ways in, each opening the table (one function, `gtOpenTable`): the desk panel's "Goods table", Cargo's quiet
  control in the head (no contract, no trade, no card, no buy-here: the design's g6 and g7; not while
  `picks.catalog_revs.goods` is null) and buy-here's head (g3); an older service (no `picks.goods`, or no `goods` key
  in `picks.catalog_revs`): no way in anywhere;
- the frames: p1 and p1-leftout (the desk panel over Now), g6 and g7 with the quiet control, g3 and g3-bare with
  buy-here's control, in the four frames, the hand-pick bar off and on: no text under 18 px, nothing past its box,
  no view scrolling, the control in sight, and g3's buy-here rows at least the design's;
- every T screen of part B1 again with a catalog of 124 rows (GoodsTableFullCatalogInTheBrowser: part B1's frames test
  over a larger invented price table), so that the captures show the table as full as the design drew it.

Cargo's models are part A2's (test_page_cargo_trade: `views` over invented tables), Now's test_views_tracker's; the
goods catalog is `catalogs.goods_doc` over part B1's invented price table, fed by its stub (test_page_goods_table's
GT_FEED), which answers `POST /api/picks/group` too; part A2's spy answers `POST /api/picks/group/show`. One service on
run_a.log; skips without Edge. With `CG2_CAPTURES` naming a folder the frames tests write each capture there
(`p1_P-on.png`, `g6_L-off_bar.png`, `t2_P-on.png`, ...), and with `CG2_MEASURED` naming a file the measured figures.

Run: `python -m unittest discover -s dashboard/tests -p "test_page_goods_ways.py"`."""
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
import test_page_cargo as C
import test_page_cargo_trade as TR
import test_page_goods_table as GT

HERE = Path(__file__).resolve().parent
APP = HERE.parent / "web" / "app.js"
LEFT = "Not in the price table"
SIX = ["Quartz", "Sold Only", "Bought Only", "Example Good 04", "Example Good 05", "Losing Good"]

GROUP_READ = r"""
(() => {
  const g = document.querySelector("#panel .ppick__grp[data-group=goods]");
  if (!g) return null;
  const line = g.querySelector(".ppick__goods");
  return { line: line ? [line.textContent, line.title, line.className] : null,
           none: (g.querySelector(".ppick__none") || {}).textContent || null,
           when: Array.from(g.querySelectorAll(".ppick__when")).map((n) => n.textContent),
           buttons: Array.from(g.querySelectorAll(".ppick__acts button")).map((b) => b.textContent) };
})()
"""

WAYS = r"""
(() => ({ panel: !!document.querySelector("#panel .ppick__grp[data-group=goods] .pbtn"),
          head: Array.from(document.querySelectorAll("#view-host .act__head .act__tools .pbtn")).map((b) => [b.textContent, b.className]),
          bh: Array.from(document.querySelectorAll("#view-host .cg-bh .sr__from .pbtn")).map((b) => [b.textContent, b.className]) }))()
"""

# a control of the view in sight: drawn, wholly inside the view host and the window
IN_SIGHT = r"""
((sel) => {
  const b = document.querySelector(sel);
  if (!b || !b.getClientRects().length) return false;
  const r = b.getBoundingClientRect(), v = document.getElementById("view-host").getBoundingClientRect();
  return r.top >= v.top - 0.5 && r.bottom <= v.bottom + 0.5 && r.left >= v.left - 0.5 && r.right <= v.right + 0.5 && r.bottom <= innerHeight;
})(%s)
"""

# the desk panel's goods group in a frame: no text under 18 px, no line past the panel's list, its buttons in sight once
# the panel (built with overflow: auto, taller than a landscape window) is scrolled to them; `scrolled` says it had to be
PANEL_FRAME = r"""
(() => {
  const g = document.querySelector("#panel .ppick__grp[data-group=goods] dd"), q = g.closest(".ppick__list").getBoundingClientRect();
  const panel = document.getElementById("panel"), top0 = panel.scrollTop;
  g.querySelector(".ppick__acts").scrollIntoView({ block: "nearest" });
  const pb = panel.getBoundingClientRect();
  const small = [], past = [];
  for (const el of [g].concat(Array.from(g.querySelectorAll("*")))) {
    if (el.closest("svg") || !el.getClientRects().length) continue;
    if (Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(el).fontSize) < 17.99)
      small.push(el.className + ": " + el.textContent.trim().slice(0, 30));
    const b = el.getBoundingClientRect();
    if (b.width && (b.right > q.right + 0.5 || b.left < q.left - 0.5)) past.push(el.className + ": " + el.textContent.trim().slice(0, 30));
  }
  const shown = Array.from(g.querySelectorAll(".ppick__acts button")).every((b) => {
    const r = b.getBoundingClientRect();
    return r.height > 0 && r.top >= pb.top - 0.5 && r.bottom <= pb.bottom + 0.5 && r.bottom <= innerHeight; });
  return { small: small, past: past, shown: shown, scrolled: panel.scrollTop !== top0 };
})()
"""


def full_prices_doc():
    """Part B1's invented price table grown to 124 goods (the design's catalog size), the added goods by the same rule."""
    d = GT.prices_doc()
    buys = ("example-trade-hub", "example-deep-space", "example-refinery-station")
    for i in range(40, 118):
        b = 1000 + 211 * i
        s = b + (i * 397) % 2600 - 200
        sell_at = "example-station" if i % 2 == 0 else ("example-city", "example-trade-hub")[(i // 2) % 2]
        d["commodities"]["Example Good %02d" % i] = {"rows": [GT._row(buys[i % 3], b, None, "2026-12-0%d" % (1 + i % 3)),
                                                              GT._row(sell_at, None, s, "2026-11-2%d" % (4 + i % 5))]}
    return d


def catalog(holder, prices, prefix):
    from scdash.refdata import RefData
    tmp = tempfile.TemporaryDirectory(prefix=prefix)
    holder.addCleanup(tmp.cleanup)
    path = Path(tmp.name) / "prices.json"
    path.write_text(json.dumps(prices), encoding="utf-8")
    return GT.doc_of(RefData(prices=path))


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class GoodsWaysInTheBrowser(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        import test_views_tracker as TVT
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        cargo, _, _ = TR.base_models(holder)
        cls.sc = TR.trade_screens(cargo)
        cls.h1 = C.screens(cargo)["h1"]
        assert cls.h1["contract"] and not cls.sc["g6"]["contract"] and cls.sc["g3"]["buy_here"] and cls.sc["g4"]["trade"], "the screens"
        cls.doc = catalog(holder, GT.prices_doc(), "scdash-goodsways-")
        keys = {r["key"] for r in cls.doc["rows"]}
        assert set(SIX) <= keys, "the picks are rows of the table"
        cls.now = TVT.models(TVT.Play(TVT.tables(holder)).st)["now"]
        cls.scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z")
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(T.GUARD, T.TRK_FEED, GT.GT_FEED, TR.SPY))
        cls.addClassCleanup(cls.page.close)
        cls.page.call("Page.bringToFront")
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")

    # --- helpers
    def picks(self, items=(), left_out=0, can_switch=False, showing=None, rev=GT.REV):
        return {"goods": {"items": [{"key": k} for k in items], "text": "Picked 4:11 PM" if items else None, "left_out": left_out,
                          "max": 6, "showing": showing or ("picks" if items else None), "plan_goods": ["Quartz"] if can_switch else [],
                          "can_switch": can_switch, "here": None, "here_name": None},
                "catalog_revs": {"contracts": None, "goods": rev, "blueprints": None}}

    OLDER = ({"goods": None, "catalog_revs": None},                                                    # no goods group
             {"catalog_revs": {"contracts": None, "blueprints": None}})                                # no goods key

    def show(self, view, model, pk, bar=False):
        js = TR.CargoTradeInTheBrowser.PICKED if bar else "window.__trk.show(%s, %s, %s)"
        self.page.js(js % (json.dumps(view), json.dumps(model), json.dumps(pk)))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--%s'" % view, 10), view)
        time.sleep(0.3)

    def feed(self, doc=None):
        self.page.js("window.__gt.cat = %s; window.__gt.reqs = []; window.__gt.hold = false; window.__gt.answer = {status: 200, body: {ok: true}}"
                     % json.dumps({"status": 200, "body": self.doc if doc is None else doc}))

    def click(self, sel):
        self.assertTrue(self.page.js("(() => { const b = document.querySelector(%s); if (!b) return false; b.click(); return true; })()"
                                     % json.dumps(sel)), "no %s" % sel)
        time.sleep(0.15)

    WAY = {"panel": "#panel .ppick__grp[data-group=goods] .ppick__acts .pbtn:not(.pbtn--quiet)",
           "cargo": "#view-host .act__head .act__tools .pbtn", "buyhere": "#view-host .cg-bh .sr__from .pbtn"}

    def open_by(self, way):
        self.click(self.WAY[way])
        self.assertTrue(self.page.wait("!document.getElementById('layer').hidden && document.getElementById('layer').dataset.kind === 'goods'", 5), way)
        self.page.wait("!!document.querySelector('#layer .otab__rows, #layer .vfail, #layer .otab__state')", 5)
        time.sleep(0.3)
        return self.page.js(GT.READ)

    def back(self):
        if self.page.js("!document.getElementById('layer').hidden && document.getElementById('layer').dataset.kind === 'goods'"):
            self.page.js("(() => { const b = Array.from(document.querySelectorAll('#layer .pbtn--quiet')).find((x) => x.textContent === 'Back'); if (b) b.click(); })()")
            time.sleep(0.2)

    def setUp(self):
        self.reload()

    def reload(self):                  # a fresh page: a held or failed catalog stays so until Try again (NP-R48)
        self.page.call("Page.reload")
        self.assertTrue(self.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk && !!window.__trk.last", 20))
        self.page.size(1080, 1920)
        self.page.js("document.documentElement.dataset.terminal = 'off'")
        self.feed()
        self.page.js("window.__trk.errs = []; window.__sent = []")

    def tearDown(self):
        self.back()
        self.page.js("window.__gt.hold = false; if (window.__gt.release) window.__gt.release()")
        time.sleep(0.2)
        self.assertEqual(self.page.js("window.__trk.errs"), [], "no error on the page")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    # --- "Picked"'s GOODS group (TRACKER.md c-full, CARGO.md "Picked")
    def test_picked_draws_the_goods_the_text_and_the_left_out_line(self):
        words = ", ".join(SIX)
        self.show("now", self.now, self.picks(SIX))
        g = self.page.js(GROUP_READ)
        self.assertEqual(g["line"][:2], [words, words], "the keys joined by ', ', whole in the title")
        self.assertIn("clamp2", g["line"][2].split(), "on up to two lines")
        self.assertEqual((g["none"], g["when"], g["buttons"]), (None, ["Picked 4:11 PM"], ["Goods table", "Clear"]))
        r = self.open_by("panel")
        self.assertEqual(sorted(x["id"] for x in r["rows"] if x["ticked"]), sorted(SIX), "the picks ticked")
        self.back()
        # left_out above 0: the table's fixed caption with the figure, after the group's text
        self.show("now", self.now, self.picks(SIX, left_out=1))
        self.assertEqual(self.page.js(GROUP_READ)["when"], ["Picked 4:11 PM", LEFT + ": 1"])
        self.assertEqual(self.page.js("Array.from(document.querySelectorAll('#panel .ppick__grp[data-group=goods] .ppick__when .num')).map((n) => n.textContent)"),
                         ["1"], "the figure in the built figure look")
        # empty: "Nothing picked" and "Goods table" alone; with left_out above 0 the line and Clear too
        self.show("now", self.now, self.picks())
        g = self.page.js(GROUP_READ)
        self.assertEqual((g["line"], g["none"], g["when"], g["buttons"]), (None, "Nothing picked", [], ["Goods table"]))
        self.show("now", self.now, self.picks(left_out=1))
        g = self.page.js(GROUP_READ)
        self.assertEqual((g["line"], g["none"], g["when"], g["buttons"]), (None, "Nothing picked", [LEFT + ": 1"], ["Goods table", "Clear"]))
        # the switch exactly while can_switch: its words by `showing`
        for showing, label in (("picks", "Show the plan"), ("plan", "Show my picks")):
            self.show("now", self.now, self.picks(SIX[:3], can_switch=True, showing=showing))
            self.assertEqual(self.page.js(GROUP_READ)["buttons"], ["Goods table", "Clear", label], showing)
        self.show("now", self.now, self.picks(SIX[:3], can_switch=False, showing="plan"))
        self.assertEqual(self.page.js(GROUP_READ)["buttons"], ["Goods table", "Clear"], "no switch without can_switch")

    def test_clear_sends_the_group_with_an_empty_list(self):
        self.show("now", self.now, self.picks(SIX))
        self.page.js("window.__gt.hold = true")
        clear = "#panel .ppick__grp[data-group=goods] .ppick__acts .pbtn--quiet"
        self.click(clear)
        self.click(clear)
        self.assertEqual(self.page.js("window.__gt.reqs"), [{"group": "goods", "items": []}], "one request, items []")
        self.page.js("window.__gt.release()")
        time.sleep(0.2)
        self.click(clear)              # answered, held until a message redraws (CHANGE_HOLD_MS): still under way
        self.assertEqual(len(self.page.js("window.__gt.reqs")), 1, "none while the change is under way")
        self.assertEqual(self.page.js(GROUP_READ)["line"][0], ", ".join(SIX), "nothing changes until the next message")

    def test_the_switch_in_picked_sends_its_exact_body(self):
        for showing, label, body in (("picks", "Show the plan", {"group": "goods", "show": "plan"}),
                                     ("plan", "Show my picks", {"group": "goods", "show": "picks"})):
            with self.subTest(showing):
                self.page.js("window.__sent = []; window.__trk.reqs = []")
                self.show("now", self.now, self.picks(SIX[:3], can_switch=True, showing=showing))
                before = self.page.js(GROUP_READ)
                self.assertEqual(before["buttons"][-1], label)
                self.page.js("Array.from(document.querySelectorAll('#panel .ppick__grp[data-group=goods] .ppick__acts button')).pop().click()")
                time.sleep(0.6)
                self.assertEqual(self.page.js("window.__sent"), [body], "exactly its body, once")
                self.assertEqual(self.page.js("window.__gt.reqs"), [], "no pick list sent")
                self.assertEqual(self.page.js("window.__trk.reqs"), [], "no other request")
                self.assertEqual(self.page.js(GROUP_READ), before, "nothing new is drawn until the next message")
                time.sleep(2.7)        # change() holds the controls CHANGE_HOLD_MS (2.5 s) for the message that shows it

    # --- the three ways in
    def test_the_three_ways_in_each_open_the_table(self):
        self.show("cargo", self.sc["g6"], self.picks())
        w = self.page.js(WAYS)
        self.assertEqual((w["head"], w["bh"], w["panel"]), ([["Goods table", "pbtn pbtn--sm pbtn--quiet"]], [], True), "g6: the quiet control")
        for way, sid in (("cargo", "g6"), ("panel", "g6"), ("buyhere", "g3"), ("cargo", "g7")):
            with self.subTest(way=way, screen=sid):
                self.show("cargo", self.sc[sid], self.picks(["Quartz"]))
                r = self.open_by(way)
                self.assertTrue(r["open"] and len(r["rows"]) == len(self.doc["rows"]), "the table, its rows")
                self.assertEqual([x["id"] for x in r["rows"] if x["ticked"]], ["Quartz"], "the stored pick ticked")
                self.back()
                self.assertTrue(self.page.js("document.getElementById('layer').hidden"), "Back closes the layer")
                self.assertEqual(self.page.js("document.getElementById('view-host').className"), "v v--cargo", "Back: the view under it")
        self.show("cargo", self.sc["g3"], self.picks())
        w = self.page.js(WAYS)
        self.assertEqual((w["head"], w["bh"]), ([], [["Goods table", "pbtn pbtn--sm pbtn--quiet"]]), "g3: buy-here's head, not the view's")

    def test_the_quiet_control_only_with_nothing_else_on_cargo(self):
        for name, m, pk, head, bh in (("g6", self.sc["g6"], self.picks(), 1, 0),
                                      ("g7, the last session's open buy", self.sc["g7"], self.picks(), 1, 0),
                                      ("a contract (h1)", self.h1, self.picks(), 0, 0),
                                      ("a trade (g4)", self.sc["g4"], self.picks(), 0, 0),
                                      ("cards (g1)", self.sc["g1"], self.picks(SIX), 0, 0),
                                      ("the plan's trade and the switch (g5-plan)", self.sc["g5-plan"], self.picks(SIX[:3], can_switch=True, showing="plan"), 0, 0),
                                      ("buy-here (g3)", self.sc["g3"], self.picks(), 0, 1),
                                      ("g6, the goods catalog's revision null", self.sc["g6"], self.picks(rev=None), 0, 0),
                                      ("g3, the goods catalog's revision null", self.sc["g3"], self.picks(rev=None), 0, 0)):
            with self.subTest(name):
                self.show("cargo", m, pk)
                w = self.page.js(WAYS)
                self.assertEqual([b for b, _ in w["head"]], ["Goods table"] * head)
                self.assertEqual([b for b, _ in w["bh"]], ["Goods table"] * bh)
                self.assertTrue(w["panel"], "the desk panel's door stands")
                self.assertFalse(self.page.js("!!document.querySelector('.vfail')"), "the view was drawn")

    def test_an_older_service_draws_no_way_in(self):
        for n, label in ((0, "no goods group"), (1, "no goods key in catalog_revs")):
            for sid in ("g6", "g7", "g3"):
                with self.subTest(label, screen=sid):
                    pk = dict(self.OLDER[n])
                    if n == 1:             # the board's own goods group stays (TRK_FEED merges): only the key is gone
                        pk["goods"] = self.picks()["goods"]
                    self.show("cargo", self.sc[sid], pk)
                    self.assertEqual(self.page.js(WAYS), {"panel": False, "head": [], "bh": []})
                    self.assertIsNone(self.page.js(GROUP_READ))

    def test_every_way_calls_the_one_opening_function(self):
        src = APP.read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"(?<!function )gtOpenTable\(\);", src)), 2, "the panel's and the views' (gtFromPanel, gtFromView)")
        self.assertEqual(len(re.findall(r'"Goods table", gtFromView\)', src)), 2, "Cargo's head and buy-here's head")
        self.assertEqual(len(re.findall(r'"Goods table", gtFromPanel\)', src)), 1, "the desk panel's")
        self.assertEqual(src.count('"Not in the price table"'), 1, "the fixed caption, once")
        self.assertEqual((src.count('text: "Show my picks"'), src.count('text: "Show the plan"')), (1, 1), "one switch rule (cgSwitchFor)")

    # --- the frames: p1 and p1-leftout (the desk panel over Now), g6 and g7 with the quiet control, g3 and g3-bare
    def test_the_frames(self):
        caps, measured = os.environ.get("CG2_CAPTURES"), os.environ.get("CG2_MEASURED")
        out = []
        for sid in ("p1", "p1-leftout", "g6", "g7", "g3", "g3-bare"):
            for k, (frame, *_) in enumerate(C.FRAMES):
                for bar in (False, True):
                    what = "%s %s%s" % (sid, frame, " bar" if bar else "")
                    with self.subTest(what):
                        self.back()
                        if sid.startswith("p1"):
                            want = GT.NOW_REGION[frame] - (C.BAR if bar else 0)
                            pk = self.picks(SIX, left_out=1 if sid == "p1-leftout" else 0, can_switch=sid == "p1", showing="picks")
                            C.region(self.page, frame, want)
                            self.show("now", self.now, pk, bar)
                            got = C.region(self.page, frame, want)
                            self.assertEqual(got[1], want, "the region")
                            self.page.js("document.getElementById('sw-more').click()")
                            time.sleep(0.4)
                            p, g = self.page.js(PANEL_FRAME), self.page.js(GROUP_READ)
                            out.append("%-10s %-6s %-4s panel small %d past %d buttons in sight %s, the panel scrolled to them %s"
                                       % (sid, frame, "bar" if bar else "", len(p["small"]), len(p["past"]), p["shown"], p["scrolled"]))
                            if caps:
                                Path(caps).mkdir(parents=True, exist_ok=True)
                                self.page.screenshot(str(Path(caps) / ("%s_%s%s.png" % (sid, frame, "_bar" if bar else ""))))
                            self.page.js("document.getElementById('sw-more').click()")
                            time.sleep(0.2)
                            self.assertEqual((p["small"], p["past"]), ([], []), "the group in the panel")
                            self.assertTrue(p["shown"], "the group's buttons in sight in the panel")
                            self.assertEqual(g["line"][1], ", ".join(SIX))
                            self.assertEqual(g["buttons"], ["Goods table", "Clear", "Show the plan"] if sid == "p1" else ["Goods table", "Clear"])
                            self.assertEqual(g["when"], ["Picked 4:11 PM"] + ([LEFT + ": 1"] if sid == "p1-leftout" else []))
                            continue
                        regions = TR.BARE if sid in TR.BARE_IDS else C.REGION
                        want = regions[frame][1] - (C.BAR if bar else 0)
                        C.region(self.page, frame, want)
                        self.show("cargo", self.sc[sid], self.picks(), bar)
                        got = C.region(self.page, frame, want)
                        self.show("cargo", self.sc[sid], self.picks(), bar)
                        time.sleep(0.2)
                        f = self.page.js(TR.MEASURE)
                        sel = self.WAY["buyhere" if sid.startswith("g3") else "cargo"]
                        seen = self.page.js(IN_SIGHT % json.dumps(sel))
                        out.append("%-10s %-6s %-4s bh %d tr %d ctl %s control in sight %s" % (sid, frame, "bar" if bar else "", f["bh"], f["tr"], f["ctl"], seen))
                        if caps:
                            Path(caps).mkdir(parents=True, exist_ok=True)
                            self.page.screenshot(str(Path(caps) / ("%s_%s%s.png" % (sid, frame, "_bar" if bar else ""))))
                        self.assertEqual(got, [regions[frame][0], want], "the region")
                        self.assertEqual(self.page.js(T.SMALL_TYPE), [], "nothing under 18 px")
                        self.assertEqual(f["past"], [], "nothing past its box")
                        self.assertEqual(f["cutFigs"], [], "no figure, day or 'here' cut")
                        self.assertFalse(f["scrolls"] or f["over"], "no view scrolls")
                        self.assertTrue(seen, "the way in, in sight")
                        for key, n in TR.DESIGN[sid].items():
                            self.assertGreaterEqual(f[key], n[2 * k + bar], "the design's %s" % key)
        if measured:
            with open(measured, "a", encoding="utf-8") as fh:
                fh.write("\n".join(out) + "\n")
        self.back()
        self.page.size(1080, 1920)
        self.page.js("document.documentElement.dataset.terminal = 'off'")


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class GoodsTableFullCatalogInTheBrowser(GT.GoodsTableInTheBrowser):
    """Part B1's frames test (every T screen over Cargo and over Now, the four frames, the bar off and on, the design's
    rows in sight from below) over a catalog of 124 rows, the design's size; part B1's other tests are not run again."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        cls.doc = catalog(holder, full_prices_doc(), "scdash-goods124-")
        assert len(cls.doc["rows"]) == 124 and cls.doc["goods_text"].startswith("124 "), cls.doc["goods_text"]


for _name in [n for n in dir(GT.GoodsTableInTheBrowser) if n.startswith("test") and n != "test_the_frames"]:
    setattr(GoodsTableFullCatalogInTheBrowser, _name, None)     # not callable: the loader leaves it out


if __name__ == "__main__":
    unittest.main()
