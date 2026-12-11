"""Stage AC3 part T (dashboard/UPDATES.md phase 5; design/updates/crafting/CRAFTING.md, "Layout": the blueprint table,
Picked; UP-R44; the AC3 brief's "THE DESIGN", part T): the blueprint table, the ore table's component over a fourth
spec, as a layer over the view region with one door, the button "Blueprint table" in the desk panel's "Picked", and
"Picked"'s BLUEPRINTS group.

The catalog is invented here (`catalog()`, the shape of `GET /api/catalog/blueprints` in STATE.md, "The blueprint
catalog"), given a rev of the test's own and fed by a fetch stub (BT_FEED); `POST /api/picks/group` is answered by the
same stub, never by the service. The picks group is put over the board's through test_page_browser's TRK_FEED, and
the view under the layer is test_views_tracker's Now, made in-process. One service on run_a.log; skips without Edge.

With `AC3_CAPTURES` naming a folder, the frames test writes each screen's capture there (`t1_P-on_bar.png`,
`t1-seat_L-on_bar.png`, `t1-now_P-off.png`, `p1_P-on.png`, ...), and with `AC3_MEASURED` naming a file, the rows wholly
in sight per screen and frame.
"""
import copy
import json
import os
import re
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
REV = "btab-test-01"
KINDS = [("Ship component", "Quantum drive", "S3"), ("Personal weapon", "Rifle", None), ("Armor", "Helmet", None),
         ("Ship weapon", "Cannon", "S4"), ("Ship component", "Cooler", "S2"), ("Armor", "Core", None),
         ("Personal weapon", "Pistol", None), ("Ship component", "Shield generator", "S3")]
WORDS = ["Drive", "Rifle", "Helmet", "Cannon", "Cooler", "Core", "Pistol", "Shield Generator"]
CALLS = ["Alpha", "Bravo", "Delta", "Echo", "Foxtrot", "Golf", "Hotel", "India", "Juliet", "Kilo"]
ORES = ["Agricium 4.28", "Tungsten 1.7", "Laranite 2.1", "Titanium 1.25", "Copper 0.9", "Quartz 0.8", "Gold 0.5"]
NAME40 = "Example Heavy Quantum Drive Mark Six Two"
ODD_KEY = 'bp-"odd"<b>key</b>'
ODD_NAME = 'Example <b>Bold</b> "Quoted" Drive'


def row(i, numbered=False):
    k = KINDS[i % len(KINDS)]
    name = "Example %s %s" % (CALLS[i // len(KINDS) % 10], WORDS[i % len(WORDS)]) + (" %04d" % i if numbered else "")
    fn = (3, 1, 0, 2, 5, 1, None, 4)[i % 8]
    mins = 6 + (i * 7) % 50
    return {"key": "bp-%04d" % i, "name": name, "kind": k[0], "slot": k[1], "size": k[2], "time": "%d min" % mins,
            "value_time": mins * 60,
            "needs": ", ".join(ORES[(i + j) % len(ORES)] for j in range(2 + i % 3)) + (", Example Gem 3 (a choice)" if i % 4 == 0 else ""),
            "min_quality": ("600", "700", None, "500", "850")[i % 5], "stats": "Fuel use, Speed",
            "from": "?" if fn is None else ("%d contract famil%s" % (fn, "y" if fn == 1 else "ies") if fn else "No contract family"),
            "from_n": fn}


def catalog(n=40, rev=REV, other=False, long=False, odd=False):
    rows = [row(i, numbered=n > 80) for i in range(n)]
    if other:
        rows.append(dict(row(3), key="bp-other", name="Example Odd Gadget", kind="Gadget", slot=None, size=None))
    if long:
        rows.insert(0, dict(row(0), key="bp-long", name=NAME40, time="2 h 05 min", value_time=7500, min_quality="850",
                            needs="Recycled Material Composite 12.5, Laranite 2.1, Titanium 1.25, Quartz 0.8, Example Crystal 2 (a choice)",
                            **{"from": "?", "from_n": None}))
    if odd:
        rows.append(dict(row(5), key=ODD_KEY, name=ODD_NAME))
    return {"rev": rev, "blueprints_text": "%s blueprints in this build's table" % format(len(rows), ","), "rows": rows}


BT_FEED = r"""
(() => {
  const g = window.__bt = { cat: null, catHits: 0, reqs: [], answer: { status: 200, body: { ok: true } } };
  const prev = window.fetch.bind(window);
  const json = (status, body) => new Response(JSON.stringify(body), { status: status, headers: { "Content-Type": "application/json" } });
  window.fetch = (url, opt) => {
    const u = String(url);
    if (u === "/api/catalog/blueprints") {
      g.catHits++;
      if (g.cat === "hold") return new Promise((r) => { g.catRelease = (c) => r(json(c.status, c.body)); });
      const c = g.cat || { status: 503, body: { error: "no catalog fed" } };
      return Promise.resolve(json(c.status, c.body));
    }
    if (opt && opt.method === "POST" && u === "/api/picks/group") {
      g.reqs.push(JSON.parse(opt.body));
      return Promise.resolve(json(g.answer.status, g.answer.body));
    }
    return prev(url, opt);
  };
  g.keys = 0;      // key events of the search box that reached the document or the window
  for (const at of [document, window]) for (const k of ["keydown", "keypress", "keyup"])
    at.addEventListener(k, (e) => { if (e.target && e.target.closest && e.target.closest(".otab__find")) g.keys++; });
})();
"""

READ = r"""
(() => {
  const L = document.getElementById("layer");
  const drawn = (n) => !!n && n.getClientRects().length > 0;
  const rows = Array.from(L.querySelectorAll(".otab__rows > .orow")).map((r) => ({
    id: r.dataset.id, ticked: r.querySelector(".tick input").checked, cls: r.className,
    name: (r.querySelector(".brow__name") || {}).textContent || null, kind: (r.querySelector(".brow__kind") || {}).textContent || null,
    cells: Array.from(r.children).filter((c) => c.tagName === "SPAN" && drawn(c)).map((c) => [c.className, c.textContent, c.title || null]),
    refuse: (r.querySelector(".orow__refuse") || {}).textContent || null }));
  const kind = L.querySelector('.seg[data-filter="kind"] input:checked');
  const find = L.querySelector(".otab__find input");
  return { open: !L.hidden && L.dataset.kind === "blueprints", rows: rows, cls: L.firstChild ? L.firstChild.className : null,
           title: (L.querySelector(".otab__title h1") || {}).textContent || null,
           src: Array.from(L.querySelectorAll(".otab__src")).map((n) => n.textContent),
           kinds: Array.from(L.querySelectorAll('.seg[data-filter="kind"] .seg__b')).map((b) => b.textContent),
           kind: kind ? kind.closest("label").textContent : null,
           fam: L.querySelector('.seg[data-filter="fam"] input') ? L.querySelector('.seg[data-filter="fam"] input').checked : null,
           find: find ? [find.value, find.placeholder, find.getAttribute("aria-label")] : null,
           heads: Array.from(L.querySelectorAll(".otab__cols .colh")).filter(drawn).map((b) => [b.textContent, b.disabled === true, b.getAttribute("aria-sort")]),
           count: (L.querySelector(".otab__count") || {}).textContent || null,
           full: !!L.querySelector(".otab__count--full"),
           send: L.querySelector(".otab__send") ? [L.querySelector(".otab__send").textContent, L.querySelector(".otab__send").disabled] : null,
           left: Array.from(L.querySelectorAll(".otab__left")).map((n) => n.textContent),
           first: (L.querySelector(".otab__first") || {}).textContent || null,
           wait: (L.querySelector(".v__wait") || {}).textContent || null,
           fail: L.querySelector(".vfail") ? Array.from(L.querySelectorAll(".vfail p")).map((p) => p.textContent) : null,
           again: !!L.querySelector(".vfail .pbtn") };
})()
"""

GROUP = r"""
(() => {
  const g = document.querySelector('#panel .ppick__grp[data-group=blueprints]');
  if (!g) return null;
  const dd = g.querySelector("dd");
  return { label: g.querySelector("dt").textContent, names: (dd.querySelector(".ppick__bps") || {}).textContent || null,
           title: (dd.querySelector(".ppick__bps") || {}).title || null, none: (dd.querySelector(".ppick__none") || {}).textContent || null,
           when: Array.from(dd.querySelectorAll(".ppick__when")).map((n) => n.textContent),
           buttons: Array.from(g.querySelectorAll(".pbtn")).map((b) => b.textContent),
           after: g.previousElementSibling ? g.previousElementSibling.dataset.group : null,
           before: g.nextElementSibling ? g.nextElementSibling.dataset.group : null };
})()
"""

# the rows wholly in sight [P-on, P-off, L-on, L-off] (THE DESIGN's `rows` cells); a list: every row the filters keep
ROWS = {"t1": [9, 16, 6, 6], "t3": [9, 16, 6, 6], "t1-seat": [8, 14, 5, 5], "t3-seat": [8, 14, 6, 6],
        "t1-now": [9, 16, 6, 6], "t3-now": [9, 16, 6, 6], "t2": [10, 16, 7, 7], "t6": [10, 16, 7, 7],
        "t2-seat": [8, 15, 6, 6], "t6-seat": [8, 15, 6, 6], "t3-filter": "all", "t3-filter-seat": "all"}


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class BlueprintTableInTheBrowser(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        import test_views_tracker as TVT
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        cls.models = TVT.models(TVT.Play(TVT.tables(holder)).st)
        cls.doc = catalog()
        cls.scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z")
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(T.GUARD, T.TRK_FEED, BT_FEED))
        cls.addClassCleanup(cls.page.close)
        cls.page.call("Page.bringToFront")
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")

    # --- helpers
    def group(self, items=(), rev=REV, left_out=0, max_=4):
        return {"crafts": {"items": [{"key": k, "name": n} for k, n in items], "text": "Picked 4:12 PM" if items else None,
                           "left_out": left_out, "max": max_},
                "catalog_revs": {"contracts": None, "goods": None, "blueprints": rev}}

    def show(self, view="now", picks=None, bar=False):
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
        self.page.js("window.__bt.cat = %s; window.__bt.reqs = []; window.__bt.catHits = 0"
                     % json.dumps("hold" if doc == "hold" else {"status": status, "body": self.doc if doc is None else doc}))

    def read(self):
        return self.page.js(READ)

    def click(self, sel):
        self.assertTrue(self.page.js("(() => { const b = document.querySelector(%s); if (!b) return false; b.click(); return true; })()"
                                     % json.dumps(sel)), "no %s" % sel)
        time.sleep(0.15)

    def open_from_panel(self):
        self.click("#panel .ppick__grp[data-group=blueprints] .pbtn")
        self.assertTrue(self.page.wait("!document.getElementById('layer').hidden && document.getElementById('layer').dataset.kind === 'blueprints'", 5))
        self.page.wait("!!document.querySelector('#layer .otab__rows, #layer .vfail, #layer .otab__cols')", 10)
        time.sleep(0.3)

    def tick(self, key):
        self.assertTrue(self.page.js("(() => { const r = Array.from(document.querySelectorAll('#layer .orow')).find((x) => x.dataset.id === %s);"
                                     " if (!r) return false; r.querySelector('.tick').click(); return true; })()" % json.dumps(key)), key)
        time.sleep(0.15)

    def ticked(self):
        return [x["id"] for x in self.read()["rows"] if x["ticked"]]

    def ids(self):
        return [x["id"] for x in self.read()["rows"]]

    def back(self):
        self.page.js("(() => { const L = document.getElementById('layer'); if (L.hidden || L.dataset.kind !== 'blueprints') return;"
                     " const b = Array.from(L.querySelectorAll('.pbtn--quiet')).find((x) => x.textContent === 'Back'); if (b) b.click(); })()")
        time.sleep(0.2)

    def type_keys(self, text):
        for c in text:
            self.page.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": c, "text": c, "unmodifiedText": c})
            self.page.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": c})
            time.sleep(0.1)

    def setUp(self):
        self.reload()

    def reload(self):
        """A fresh page: a failed or held catalog stays so until Try again."""
        self.page.call("Page.reload")
        self.assertTrue(self.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk && !!window.__trk.last", 20))
        self.page.size(1080, 1920)
        self.page.js("document.documentElement.dataset.terminal = 'off'")
        self.feed()
        self.show()
        self.page.js("window.__trk.errs = []")

    def tearDown(self):
        self.back()
        self.assertEqual(self.page.js("window.__trk.errs"), [], "no error on the page")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    # --- UP-R44: the component's fourth spec (static)
    def test_the_component_over_a_fourth_spec(self):
        src = APP.read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"otabTable\(BLUEPRINT_TABLE,", src)), 1)
        self.assertEqual(len(re.findall(r'h\("div", "orow"', src)), 1, "a row is built in the component alone")
        part = src[src.index("// ---------------------------------------------------------------- the blueprint table"):
                   src.index("// ---------------------------------------------------------------- the contract tracker")]
        self.assertNotIn("innerHTML", part)
        self.assertNotIn("toLocaleString", part, "the page formats no figure")
        self.assertIn('most: "Four"', part)
        self.assertNotIn("most:", src[:src.index("// ---------------------------------------------------------------- the blueprint table")]
                         .split("const ORE_TABLE")[1][:400], "the ore table names no word: it reads Six")

    # --- the door, the columns, the sorts
    def test_the_door_the_columns_and_the_sorts(self):
        self.open_from_panel()
        r = self.read()
        self.assertTrue(r["open"])
        self.assertEqual(r["cls"], "otab otab--bp")
        self.assertEqual(r["title"], "Blueprints")
        self.assertEqual(r["src"], ["40 blueprints in this build's table"])
        self.assertEqual(r["heads"], [["Blueprint", False, "ascending"], ["Needs", True, None], ["Quality", True, None],
                                      ["Time", False, None], ["From", False, None]])
        self.assertEqual(r["count"], "0 of 4 picked")
        self.assertEqual(r["send"], ["Show blueprints", True])
        self.assertEqual(r["first"], "Tick up to four blueprints to see them as cards on Crafting: what each takes, where its "
                                     "ore is found, and where it comes from.")
        self.assertEqual(r["find"], ["", "Find by name", "Find a blueprint by name"])
        by_name = sorted(self.doc["rows"], key=lambda x: (x["name"], x["key"]))
        self.assertEqual(self.ids(), [x["key"] for x in by_name], "the opening order: by name, A to Z")
        one = next(x for x in r["rows"] if x["id"] == "bp-0000")
        self.assertEqual(one["name"], "Example Alpha Drive")
        self.assertEqual(one["kind"], "Ship component · Quantum drive · S3")
        cells = {c[0].split()[0]: c for c in one["cells"]}
        self.assertEqual(cells["brow__needs"][1:], ["Agricium 4.28, Tungsten 1.7, Example Gem 3 (a choice)"] * 2, "two lines, whole in title")
        self.assertEqual(cells["brow__q"][1], "600+")
        self.assertEqual(cells["brow__time"][1], "6 min")
        self.assertEqual(cells["brow__from"][1], "3 contract families")
        rifle = next(x for x in r["rows"] if x["id"] == "bp-0001")
        self.assertEqual(rifle["kind"], "Personal weapon · Rifle", "a null part left out")
        tones = {x["id"]: "brow__from--none" in next(c[0] for c in x["cells"] if c[0].startswith("brow__from")) for x in r["rows"]}
        self.assertEqual([tones["bp-0000"], tones["bp-0002"], tones["bp-0006"]], [False, True, True], "from_n 0 and null quiet")
        q2 = next(x for x in r["rows"] if x["id"] == "bp-0002")
        self.assertEqual(next(c[1] for c in q2["cells"] if c[0].startswith("brow__q")), "", "no quality: an empty cell")
        # Time: the shortest first; From: the most first, null last; Needs and Quality cannot be chosen
        self.click("#layer .otab__cols .colh:nth-of-type(4)")
        got = [next(x for x in self.doc["rows"] if x["key"] == k)["value_time"] for k in self.ids()]
        self.assertEqual(got, sorted(got))
        self.click("#layer .otab__cols .colh:nth-of-type(5)")
        fn = [next(x for x in self.doc["rows"] if x["key"] == k)["from_n"] for k in self.ids()]
        known = [x for x in fn if x is not None]
        self.assertEqual(known, sorted(known, reverse=True))
        self.assertEqual(fn[len(known):], [None] * (len(fn) - len(known)), "no value last")
        self.click("#layer .otab__cols .colh:nth-of-type(2)")
        self.assertEqual(self.read()["heads"][4][2], "descending", "a quiet head changes nothing")

    # --- UP-R44: two ticks, one send, the group
    def test_two_ticks_one_send_and_the_group(self):
        self.open_from_panel()
        self.tick("bp-0003")
        self.tick("bp-0001")
        r = self.read()
        self.assertEqual(r["count"], "2 of 4 picked")
        self.assertEqual(r["send"], ["Show 2 blueprints", False])
        self.click("#layer .otab__send")
        self.assertEqual(self.page.js("window.__bt.reqs"), [{"group": "crafts", "items": [{"key": "bp-0003"}, {"key": "bp-0001"}]}])
        self.show(picks=self.group([("bp-0003", "Example Alpha Cannon"), ("bp-0001", "Example Alpha Rifle")]))
        self.assertTrue(self.page.wait("document.getElementById('layer').hidden", 5), "the layer closes when the list sent arrives")
        g = self.page.js(GROUP)
        self.assertEqual(g["names"], "Example Alpha Cannon, Example Alpha Rifle")
        self.assertEqual(g["when"], ["Picked 4:12 PM"])
        self.assertEqual(g["buttons"], ["Blueprint table", "Clear"])
        self.open_from_panel()
        self.assertEqual(self.ids()[:2], ["bp-0003", "bp-0001"], "the stored picks stand first, by name: Cannon before Rifle")
        self.assertEqual(self.ticked(), ["bp-0003", "bp-0001"])
        self.assertIsNone(self.read()["first"], "no first-time line with a pick stored")
        self.assertEqual(self.read()["send"], ["Show 2 blueprints", False])

    # --- a fifth refused; the ore table's seventh still reads Six
    def test_a_fifth_is_refused_and_the_ore_table_still_reads_six(self):
        self.open_from_panel()
        keys = self.ids()[:5]
        for k in keys:
            self.tick(k)
        r = self.read()
        self.assertEqual(self.ticked(), keys[:4])
        refused = [x for x in r["rows"] if x["refuse"]]
        self.assertEqual([x["id"] for x in refused], [keys[4]])
        name = next(x["name"] for x in self.doc["rows"] if x["key"] == keys[4])
        self.assertEqual(refused[0]["refuse"], "Four at most: untick one to pick %s." % name)
        self.assertTrue(r["full"], "the count toned full")
        self.back()
        # the ore table, from the service's own catalog
        self.click("#panel .ppick__do .pbtn")
        self.assertTrue(self.page.wait("document.querySelectorAll('#layer .otab__rows .orow:not(.orow--nopick)').length >= 7", 15), "ore rows")
        ores = self.page.js("Array.from(document.querySelectorAll('#layer .otab__rows .orow:not(.orow--nopick)')).slice(0, 7).map((r) => r.dataset.id)")
        for k in ores:
            self.page.js("Array.from(document.querySelectorAll('#layer .orow')).find((x) => x.dataset.id === %s).querySelector('.tick').click()" % json.dumps(k))
            time.sleep(0.15)
        got = self.page.js("(document.querySelector('#layer .orow__refuse') || {}).textContent || null")
        self.assertTrue(got and got.startswith("Six at most: untick one to pick "), got)
        self.page.js("(() => { const b = Array.from(document.querySelectorAll('#layer .pbtn--quiet')).find((x) => x.textContent === 'Back'); if (b) b.click(); })()")
        time.sleep(0.2)

    # --- UP-R44: a draft survives; Back drops it; Clear sends []
    def test_a_draft_survives_back_drops_it_and_clear(self):
        self.open_from_panel()
        self.tick("bp-0010")
        self.tick("bp-0011")
        self.message(3)
        self.show("cargo")
        self.message(1)
        r = self.read()
        self.assertTrue(r["open"], "the layer stays over a view changing under it")
        self.assertEqual(sorted(self.ticked()), ["bp-0010", "bp-0011"])
        self.assertEqual(r["count"], "2 of 4 picked")
        self.back()
        self.assertFalse(self.read()["open"])
        self.open_from_panel()
        self.assertEqual(self.ticked(), [], "Back dropped the draft")
        self.back()
        self.show(picks=self.group([("bp-0010", "Example Bravo Cooler")], left_out=1))
        g = self.page.js(GROUP)
        self.assertEqual(g["buttons"], ["Blueprint table", "Clear"])
        self.page.js("window.__bt.reqs = []")
        self.page.js("(() => { const b = Array.from(document.querySelectorAll('#panel .ppick__grp[data-group=blueprints] .pbtn')).find((x) => x.textContent === 'Clear'); b.click(); })()")
        time.sleep(0.3)
        self.assertEqual(self.page.js("window.__bt.reqs"), [{"group": "crafts", "items": []}])

    # --- the filters (t3-filter)
    def test_the_filters(self):
        self.show(picks=self.group([("bp-0001", "Example Alpha Rifle")]))
        self.open_from_panel()
        self.assertEqual(self.read()["kinds"], ["All", "Armor", "Personal weapon", "Ship weapon", "Ship component"], "no Other without such a row")
        self.click('#layer .seg[data-filter="kind"] .seg__b[data-value="Ship component"] input')
        self.click('#layer .seg[data-filter="fam"] input')
        self.page.js("(() => { const i = document.querySelector('#layer .otab__find input'); i.focus(); })()")
        self.type_keys("dri")
        keep = [x["key"] for x in self.doc["rows"] if x["kind"] == "Ship component" and (x["from_n"] or 0) > 0 and "dri" in x["name"].lower()]
        self.assertTrue(keep)
        self.assertEqual(sorted(self.ids()), sorted(["bp-0001"] + keep), "the ticked row and the rows all three keep")
        self.back()
        self.open_from_panel()
        r = self.read()
        self.assertEqual([r["kind"], r["fam"], r["find"][0]], ["All", False, ""], "every filter on all at the next opening")
        self.assertEqual(len(r["rows"]), 40)
        self.back()
        doc = catalog(rev=REV + "-other", other=True)
        self.feed(doc)
        self.show(picks=self.group(rev=REV + "-other"))
        self.open_from_panel()
        self.assertEqual(self.read()["kinds"][-1], "Other")
        self.click('#layer .seg[data-filter="kind"] .seg__b[data-value="Other"] input')
        self.assertEqual(self.ids(), ["bp-other"])

    # --- the search box keeps its focus, text and caret; its keys reach no other handler
    def test_the_search_box(self):
        self.open_from_panel()
        self.page.js("document.querySelector('#layer .otab__find input').focus(); window.__bt.keys = 0")
        typed = ""
        for c in "ech":
            self.type_keys(c)
            typed += c
            s = self.page.js("(() => { const i = document.querySelector('#layer .otab__find input');"
                             " return [document.activeElement === i, i.value, i.selectionStart, i.selectionEnd]; })()")
            self.assertEqual(s, [True, typed, len(typed), len(typed)], typed)
            want = sorted(x["key"] for x in self.doc["rows"] if typed in x["name"].lower())
            self.assertEqual(sorted(self.ids()), want, typed)
        self.assertEqual(self.page.js("window.__bt.keys"), 0, "no key of the box reached the document")
        # a service message while typing keeps it too
        self.message(2)
        self.assertTrue(self.page.js("document.activeElement === document.querySelector('#layer .otab__find input')"))
        self.page.js("(() => { const r = document.querySelector('#layer .otab__rows'); r.scrollTop = 0; })()")
        # a filter change puts the rows' scroll at the top
        self.page.js("(() => { const i = document.querySelector('#layer .otab__find input'); i.value = ''; i.dispatchEvent(new Event('input')); })()")
        self.page.js("document.querySelector('#layer .otab__rows').scrollTop = 400")
        self.click('#layer .seg[data-filter="fam"] input')
        self.assertEqual(self.page.js("document.querySelector('#layer .otab__rows').scrollTop"), 0)

    # --- size: 1,627 rows
    def test_size(self):
        doc = catalog(n=1627, rev=REV + "-big")
        self.feed(doc)
        self.show(picks=self.group(rev=REV + "-big"))
        t0 = time.time()
        self.click("#panel .ppick__grp[data-group=blueprints] .pbtn")
        self.assertTrue(self.page.wait("document.querySelectorAll('#layer .otab__rows > .orow').length === 1627", 10))
        opened = time.time() - t0
        self.page.js("document.querySelector('#layer .otab__find input').focus()")
        t0 = time.time()
        self.type_keys("k")
        self.assertTrue(self.page.wait("document.querySelectorAll('#layer .otab__rows > .orow').length === %d"
                                       % sum(1 for x in doc["rows"] if "k" in x["name"].lower()), 10))
        typed = time.time() - t0 - 0.1
        print("\nsize: 1,627 rows opened in %.2f s; one letter drew the rows again in %.2f s" % (opened, typed))
        self.assertLess(opened, 5)
        self.assertLess(typed, 5)

    # --- a 503, no second fetch, Try again
    def test_a_503_and_try_again(self):
        self.feed({"error": "the catalog could not be built: TableError"}, status=503)
        self.show(picks=self.group(rev=None))
        self.open_from_panel()
        self.assertTrue(self.page.wait("!!document.querySelector('#layer .vfail')", 5))
        r = self.read()
        self.assertEqual(r["fail"][:2], ["The blueprint table could not be loaded", "the catalog could not be built: TableError"])
        self.assertTrue(r["again"])
        self.message(2)
        self.assertEqual(self.page.js("window.__bt.catHits"), 1, "no second fetch while it failed")
        self.feed()
        self.click("#layer .vfail .pbtn")
        self.assertTrue(self.page.wait("!!document.querySelector('#layer .otab__rows')", 5))
        self.assertEqual(self.page.js("window.__bt.catHits"), 1, "Try again: exactly one")
        self.message(2)
        self.assertEqual(self.page.js("window.__bt.catHits"), 1)
        # loading, then a catalog with no rows: the heads alone
        self.back()
        self.feed("hold")
        self.show(picks=self.group(rev=REV + "-hold"))
        self.open_from_panel()
        self.assertEqual(self.read()["wait"], "Loading the blueprint table…")
        self.page.js("window.__bt.catRelease({status: 200, body: {rev: %s, blueprints_text: null, rows: []}})" % json.dumps(REV + "-hold"))
        time.sleep(0.4)
        r = self.read()
        self.assertEqual([h[0] for h in r["heads"]], ["Blueprint", "Needs", "Quality", "Time", "From"])
        self.assertEqual(r["rows"], [])
        self.assertIsNone(r["send"])

    # --- the exact send: a key with a quote and an angle bracket
    def test_the_exact_send(self):
        doc = catalog(rev=REV + "-odd", odd=True)
        self.feed(doc)
        self.show(picks=self.group(rev=REV + "-odd"))
        self.open_from_panel()
        self.tick(ODD_KEY)
        self.assertEqual(next(x["name"] for x in self.read()["rows"] if x["id"] == ODD_KEY), ODD_NAME, "drawn as text")
        self.click("#layer .otab__send")
        self.assertEqual(self.page.js("window.__bt.reqs"), [{"group": "crafts", "items": [{"key": ODD_KEY}]}])

    # --- p1: the group whole, empty, absent; left-out in the table's top
    def test_the_group(self):
        four = [("bp-%04d" % i, row(i)["name"]) for i in range(4)]
        self.show(picks=self.group(four, left_out=1))
        g = self.page.js(GROUP)
        self.assertEqual(g["label"], "Blueprints")
        self.assertEqual(g["names"], ", ".join(n for _, n in four))
        self.assertEqual(g["title"], g["names"])
        self.assertEqual(g["when"], ["Picked 4:12 PM", "Not in the blueprint table: 1"])
        self.assertEqual(g["buttons"], ["Blueprint table", "Clear"])
        self.assertEqual(g["after"], "goods", "after the goods group")
        self.assertIn(g["before"], ("pin", None), "before the pin's group")
        self.open_from_panel()
        self.assertEqual(self.read()["left"], ["Not in the blueprint table:1"])
        self.back()
        self.show(picks=self.group())
        g = self.page.js(GROUP)
        self.assertEqual([g["none"], g["buttons"], g["when"]], ["Nothing picked", ["Blueprint table"], []])
        self.show(picks=self.group(left_out=2))
        self.assertEqual(self.page.js(GROUP)["buttons"], ["Blueprint table", "Clear"], "Clear stays while left_out is above 0")
        self.show(picks={"crafts": None, "catalog_revs": {"contracts": None, "goods": None, "blueprints": REV}})
        self.assertIsNone(self.page.js(GROUP), "no picks.crafts: no group")

    # --- the figures: rows wholly in sight in the four frames, nothing small, past its box or scrolling
    def test_the_frames(self):
        import test_page_combat as PC
        caps, measured = os.environ.get("AC3_CAPTURES"), os.environ.get("AC3_MEASURED")
        out = []
        two = [("bp-0000", "Example Alpha Drive"), ("bp-0001", "Example Alpha Rifle")]

        def t1():
            self.show("now", self.group(), bar=self.bar)
            self.open_from_panel()

        def t2():
            self.show("now", self.group(), bar=self.bar)
            self.open_from_panel()
            self.tick("bp-0000")
            self.tick("bp-0001")

        def t3():
            self.show("now", self.group(), bar=self.bar)
            self.open_from_panel()
            for k in self.ids()[:5]:
                self.tick(k)
            self.page.js(TO_REFUSED)

        def t3_filter():
            self.show("now", self.group(two[:1]), bar=self.bar)
            self.open_from_panel()
            self.click('#layer .seg[data-filter="kind"] .seg__b[data-value="Ship component"] input')
            self.click('#layer .seg[data-filter="fam"] input')
            self.page.js("(() => { const i = document.querySelector('#layer .otab__find input'); i.focus(); i.value = 'drive'; i.dispatchEvent(new Event('input')); })()")

        def t5():
            self.feed({"error": "the catalog could not be built: TableError"}, status=503)
            self.show("now", self.group(rev=REV + "-t5-" + self.tag), bar=self.bar)
            self.open_from_panel()

        def t6():
            self.feed(catalog(rev=REV + "-t6", long=True))
            self.show("now", self.group([("bp-long", NAME40)], rev=REV + "-t6"), bar=self.bar)
            self.open_from_panel()

        def p1():
            four = [("bp-%04d" % i, row(i)["name"]) for i in range(4)]
            self.show("now", self.group(four, left_out=1))
            self.page.js("document.getElementById('sw-more').click()")
            time.sleep(0.4)

        screens = [("t1", t1, "bare"), ("t2", t2, "bare"), ("t3", t3, "bare"), ("t3-filter", t3_filter, "bare"), ("t5", t5, "bare"),
                   ("t6", t6, "bare")]
        screens += [(s + "-seat", f, "seat") for s, f, _ in screens] + [("t1-now", t1, "now"), ("t3-now", t3, "now"), ("p1", p1, "now")]
        for sid, make, where in screens:
            for i, (frame, _, _, _) in enumerate(PC.FRAMES):
                with self.subTest(screen=sid, frame=frame):
                    self.back()
                    self.page.js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape'}))")
                    if i == 0:
                        self.reload()
                    self.feed()
                    self.bar = where != "now"
                    self.tag = frame
                    want = {"bare": PC.BARE[frame][1] - PC.BAR, "seat": PC.REGION[frame][1] - PC.BAR,
                            "now": {"P-on": 1006, "P-off": 1486, "L-on": 811, "L-off": 811}[frame]}[where]
                    PC.CombatRecordsInTheBrowser.region(self.page, frame, want)
                    make()
                    got = PC.CombatRecordsInTheBrowser.region(self.page, frame, want)
                    self.assertEqual(got[1], want, "the region")
                    if sid.startswith("t3") and "filter" not in sid:
                        self.page.js(TO_REFUSED)
                    time.sleep(0.4)
                    m = self.page.js(FRAME) if sid != "p1" else None
                    if caps:
                        Path(caps).mkdir(parents=True, exist_ok=True)
                        self.page.screenshot(str(Path(caps) / ("%s_%s%s.png" % (sid, frame, "_bar" if self.bar else ""))))
                    if m is None:
                        continue
                    out.append("%s %s region %s rows wholly in sight %d of %d" % (sid, frame, m["region"], m["whole"], m["rows"]))
                    self.assertEqual(m["small"], [], "nothing under 18 px")
                    self.assertEqual(m["past"], [], "no box past the layer")
                    self.assertEqual(m["scrolls"], [], "only the rows scroll")
                    need = ROWS.get(sid)
                    if need == "all":
                        self.assertEqual(m["whole"], m["rows"], "every row the filters keep")
                        self.assertEqual(m["rows"], 5, "the design's five")
                    elif need:
                        self.assertGreaterEqual(m["whole"], need[i], "rows wholly in sight, the design's %d" % need[i])
        if measured:
            Path(measured).write_text("\n".join(out) + "\n", encoding="utf-8")
        self.back()
        self.page.size(1080, 1920)
        self.page.js("document.documentElement.dataset.terminal = 'off'")


if __name__ == "__main__":
    unittest.main()
