"""Stage CB2 part B1 (dashboard/UPDATES.md phase 3; design/updates/combat/COMBAT.md, "Layout": the contract
table; rulings U93, U95): the contract table, the ore table's component over a second spec, as a layer
over the view region with one door, the desk panel's "Contract table".

The catalog is never the scene's own: `catalogs.contracts_doc` over test_views_tracker's invented tables
(with the invented pay table, so a row's pay reads "est."), given a rev of the test's own and fed for
`GET /api/catalog/contracts` by a fetch stub (CT_FEED, U95); `POST /api/picks/group` is answered by the
same stub, never by the service. The picks group is put over the board's through test_page_browser's
TRK_FEED (`window.__trk.show(view, model, picks)`), and the views under the layer are test_views_tracker's
models, made in-process. One service on run_a.log; skips without Edge.

With `CB2_CAPTURES` naming a folder, the frames test writes each table screen's capture there
(`t2_P-on.png`, `t4_L-off_bar.png`, ...), and with `CB2_MEASURED` naming a file, the rows wholly in sight.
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

HERE = Path(__file__).resolve().parent
APP = HERE.parent / "web" / "app.js"
REV = "ctab-test-01"

# the fetch stub: the contract catalog's answer (`cat`: {status, body}, or "hold" for one that never comes)
# and POST /api/picks/group (`answer`; `hold` true keeps the answer until `release()`)
CT_FEED = r"""
(() => {
  const g = window.__ct = { cat: null, catHits: 0, reqs: [], answer: { status: 200, body: { ok: true } }, hold: false, release: null };
  const prev = window.fetch.bind(window);
  const json = (status, body) => new Response(JSON.stringify(body), { status: status, headers: { "Content-Type": "application/json" } });
  window.fetch = (url, opt) => {
    const u = String(url);
    if (u === "/api/catalog/contracts") {
      g.catHits++;
      if (g.cat === "hold") return new Promise((r) => { g.catRelease = () => { const c = g.cat === "hold" ? { status: 503, body: { error: "released" } } : g.cat; r(json(c.status, c.body)); }; });
      const c = g.cat || { status: 503, body: { error: "no catalog fed" } };
      return Promise.resolve(json(c.status, c.body));
    }
    if (opt && opt.method === "POST" && u === "/api/picks/group") {
      g.reqs.push(JSON.parse(opt.body));
      // a held answer is the one set when it is released, so a test can set it after the click
      if (g.hold) return new Promise((r) => { g.release = () => { g.release = null; r(json(g.answer.status, g.answer.body)); }; });
      return Promise.resolve(json(g.answer.status, g.answer.body));
    }
    return prev(url, opt);
  };
})();
"""

# the layer as drawn: the rows in order with their marks, ticks and tier choices, the top, the bar
READ = r"""
(() => {
  const L = document.getElementById("layer");
  const drawn = (n) => !!n && n.getClientRects().length > 0;
  const rows = Array.from(L.querySelectorAll(".otab__rows > .orow")).map((r) => ({
    id: r.dataset.id, ticked: r.querySelector(".tick input").checked, cls: r.className,
    cells: Array.from(r.children).filter((c) => c.tagName === "SPAN").map((c) => c.textContent),
    site: Array.from(r.querySelectorAll(".crow__site .cln")).map((c) => c.textContent),
    line2: Array.from(r.querySelectorAll(".orow__line2 .orow__f")).map((f) => f.textContent),
    marks: Array.from(r.querySelectorAll(".crow__mark")).map((m) => [m.classList.contains("crow__mark--plain") ? "plain" : "toned",
                                                                     m.textContent, !!m.closest(".orow__q")]),
    tiers: Array.from(r.querySelectorAll(".orow__q .seg__b")).map((b) => [b.dataset.tier || null, b.querySelector("input").checked]),
    refuse: (r.querySelector(".orow__refuse") || {}).textContent || null }));
  const checked = (f) => { const i = L.querySelector('.seg[data-filter="' + f + '"] input:checked'); return i ? i.closest("label").textContent : null; };
  return { open: !L.hidden && L.dataset.kind === "contracts", rows: rows,
           src: Array.from(L.querySelectorAll(".otab__src")).map((n) => n.textContent),
           asof: Array.from(L.querySelectorAll(".asof")).map((n) => n.textContent),
           view: checked("view"), setting: checked("setting"), solo: (L.querySelector('.seg[data-filter="solo"] input') || {}).checked,
           count: (L.querySelector(".otab__count") || {}).textContent || null,
           send: L.querySelector(".otab__send") ? [L.querySelector(".otab__send").textContent, L.querySelector(".otab__send").disabled] : null,
           wait: (L.querySelector(".v__wait") || {}).textContent || null,
           fail: L.querySelector(".vfail") ? Array.from(L.querySelectorAll(".vfail p")).map((p) => p.textContent) : null,
           text: L.textContent, toast: drawn(document.getElementById("toast")) ? document.getElementById("toast").textContent : null,
           door: !!document.querySelector('#panel .ppick__grp[data-group=contracts] .pbtn') };
})()
"""

# the frames' terms inside the layer: no text under 18 px, no box past the layer, only the rows scroll
FRAME = r"""
(() => {
  const L = document.getElementById("layer"), box = L.getBoundingClientRect(), rowsEl = L.querySelector(".otab__rows");
  const drawn = (n) => !!n && n.getClientRects().length > 0;
  const small = [], past = [], scrolls = [];
  for (const el of L.querySelectorAll("*")) {
    if (el.closest("svg") || !drawn(el)) continue;
    if (Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(el).fontSize) < 17.99)
      small.push(el.className + ": " + el.textContent.trim().slice(0, 30));
    const b = el.getBoundingClientRect();
    const inRows = rowsEl && rowsEl.contains(el) && el !== rowsEl;
    if (b.width && !inRows && (b.right > box.right + 0.5 || b.left < box.left - 0.5 || b.bottom > box.bottom + 0.5))
      past.push((typeof el.className === "string" ? el.className : el.tagName) + ": " + el.textContent.trim().slice(0, 30));
    if (inRows && b.width && (b.right > box.right + 0.5 || b.left < box.left - 0.5))
      past.push("row part " + el.className + ": " + el.textContent.trim().slice(0, 30));
    if (el !== rowsEl && (el.scrollHeight > el.clientHeight + 1 || el.scrollWidth > el.clientWidth + 1)
        && /(auto|scroll)/.test(getComputedStyle(el).overflowY + getComputedStyle(el).overflowX)) scrolls.push(el.className);
  }
  if (L.scrollHeight > L.clientHeight + 1 || L.scrollWidth > L.clientWidth + 1) scrolls.push("#layer");
  const rb = rowsEl ? rowsEl.getBoundingClientRect() : null;
  const whole = rowsEl ? Array.from(rowsEl.children).filter((r) => { const b = r.getBoundingClientRect(); return b.top >= rb.top - 0.5 && b.bottom <= rb.bottom + 0.5; }).length : 0;
  return { region: [Math.round(box.width), Math.round(box.height)], small: small, past: past, scrolls: scrolls, whole: whole,
           rows: rowsEl ? rowsEl.children.length : 0 };
})()
"""


# the rows scrolled so that the refused row's end (its "Six at most" line) is the rows' last line in sight
TO_REFUSED = r"""
(() => {
  const rows = document.querySelector("#layer .otab__rows"), r = rows.querySelector(".orow--refused");
  rows.scrollTop += r.getBoundingClientRect().bottom - rows.getBoundingClientRect().bottom;
})()
"""


def doc_of(ref, rev=REV):
    from scdash import catalogs
    d = catalogs.contracts_doc(ref)
    d["rev"] = rev
    return d


def long_doc(base, n=30, foot=False):
    """The design brief's longest values (UPDATES §7.22; COMBAT.md t2, t5) on `n` invented rows."""
    rows = []
    for i in range(n):
        r = copy.deepcopy(base["rows"][1])
        r.update({"key": "zz-long-%02d/courier-ship-fight/%s/unlawful" % (i, "foot" if foot else "ship"),
                  "giver": "Highpoint Wilderness Specialists", "shape": "Courier with a ship fight",
                  "setting": "On foot" if foot else "Ship", "law": "Unlawful", "contracts": "1,234",
                  "pay": "est. 1,234,500 to 12,345,000 aUEC", "pay_from": "estimate", "rank": "Junior Contractor to Senior Contractor",
                  "rank_min": 2, "marks": "From the start on some; at 34 to 50% left", "rep": "+1,250 to +12,500",
                  "blueprints": "12 pools, 25 to 100%", "systems": "Nyx, Pyro, Stanton", "group": "some",
                  "group_text": "1,000 of 1,234 not soloable, 234 not rated", "group_tone": "warn" if foot else None,
                  "solo": {"text": "Extremely hard to manage alone", "worst": 7},
                  "tiers": [{"tier": t, "word": w, "contracts": "289", "group": "some"} for t, w in
                            (("VeryEasy", "Very easy"), ("Easy", "Easy"), ("Medium", "Medium"), ("Hard", "Hard"),
                             ("VeryHard", "Very hard"), ("Super", "Super"), ("Extreme", "Extreme"))],
                  "harm": "Allies: do not harm on some; Civilians: do not harm on some" if foot else None,
                  "site": {"sites": "54", "indoors": "some", "mixed": "some", "open": "some", "own_not_hostile": "all", "no_list": None,
                           "text": "Indoors at 6, partly at 13, open at 33 of 54 sites",
                           "own_text": "The site's own people are not hostile by default at all 37 sites"} if foot else None})
        rows.append(r)
    d = dict(base, rows=rows + base["rows"], families_text="35 families in this build's table", rev=REV + ("-foot" if foot else "-long"))
    return d


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class ContractTableInTheBrowser(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        import test_catalogs as TC
        import test_views_tracker as TVT
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        cls.ref = TVT.tables(holder, pay=TC.PAY)
        cls.doc = doc_of(cls.ref)
        rows = {r["giver"]: r for r in cls.doc["rows"]}
        cls.SHIP, cls.FOOT = rows["Example Guild"]["key"], rows["Example Gang"]["key"]
        cls.SOME, cls.ALL = rows["Zed Haulers"]["key"], rows["Aardvark Co"]["key"]
        assert rows["Aardvark Co"]["group"] == "all" and rows["Zed Haulers"]["group"] == "some", rows
        assert rows["Example Guild"]["pay_from"] == "estimate" and cls.doc["est_from"], "the invented pay table gives an estimate"
        st = TVT.Play(cls.ref).st
        cls.models = TVT.models(st)
        cls.scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z")
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(T.GUARD, T.TRK_FEED, CT_FEED))
        cls.addClassCleanup(cls.page.close)
        cls.page.call("Page.bringToFront")
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")
        cls.page.size(1080, 1920)
        cls.page.js("document.documentElement.dataset.terminal = 'off'")

    # --- helpers
    def group(self, items=(), rev=REV, max_=6):
        return {"contracts": {"items": list(items), "text": "Picked 4:10 PM" if items else None, "left_out": 0, "max": max_},
                "catalog_revs": {"contracts": rev, "goods": None, "blueprints": None}}

    def show(self, view="mining", picks=None, bar=False):
        """A message: `view` drawn from the tracker's model under the board's picks with `picks` over them."""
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
        self.page.js("window.__ct.cat = %s; window.__ct.reqs = []; window.__ct.hold = false; window.__ct.answer = {status: 200, body: {ok: true}}"
                     % json.dumps("hold" if doc == "hold" else {"status": status, "body": self.doc if doc is None else doc}))

    def read(self):
        return self.page.js(READ)

    def click(self, sel):
        self.assertTrue(self.page.js("(() => { const b = document.querySelector(%s); if (!b) return false; b.click(); return true; })()"
                                     % json.dumps(sel)), "no %s" % sel)
        time.sleep(0.15)

    def open_from_panel(self):
        self.click("#panel .ppick__grp[data-group=contracts] .pbtn")
        self.assertTrue(self.page.wait("!document.getElementById('layer').hidden && document.getElementById('layer').dataset.kind === 'contracts'", 5))
        self.page.wait("!!document.querySelector('#layer .otab__rows, #layer .vfail')", 5)
        time.sleep(0.3)

    def row(self, key):
        return '#layer .orow[data-id="%s"]' % key

    def back(self):
        if self.page.js("!document.getElementById('layer').hidden && document.getElementById('layer').dataset.kind === 'contracts'"):
            self.page.js("(() => { const b = Array.from(document.querySelectorAll('#layer .pbtn--quiet')).find((x) => x.textContent === 'Back'); if (b) b.click(); })()")
            time.sleep(0.2)

    def setUp(self):
        # a fresh page for each test: a failed or held catalog stays so until Try again (NP-R48)
        self.page.call("Page.reload")
        self.assertTrue(self.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk && !!window.__trk.last", 20))
        self.page.size(1080, 1920)
        self.page.js("document.documentElement.dataset.terminal = 'off'")
        self.feed()
        self.show()
        self.page.js("window.__trk.errs = []")

    def tearDown(self):
        self.back()
        self.page.js("window.__ct.hold = false; if (window.__ct.release) window.__ct.release()")
        time.sleep(0.2)
        self.assertEqual(self.page.js("window.__trk.errs"), [], "no error on the page")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    # --- UP-R44: one table function, four specs (static; the goods table's, stage CG2 part B1, the third; the blueprint
    # table's, stage AC3 part T, the fourth)
    def test_one_table_function_two_specs(self):
        src = APP.read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"function otabTable\(", src)), 1)
        self.assertEqual(len(re.findall(r"otabTable\(ORE_TABLE,", src)), 1)
        self.assertEqual(len(re.findall(r"otabTable\(CONTRACT_TABLE,", src)), 1)
        self.assertEqual(len(re.findall(r"otabTable\(GOODS_TABLE,", src)), 1)
        self.assertEqual(len(re.findall(r"otabTable\(BLUEPRINT_TABLE,", src)), 1)
        self.assertEqual(len(re.findall(r"otab: \(spec, rows, st\) => \{ const tb = otabTable\(spec,", src)), 1, "the test hook (P4b)")
        self.assertEqual(len(re.findall(r"otabTable\(", src)), 6, "the definition, the four specs' calls and the test hook, nothing else")
        self.assertEqual(len(re.findall(r'h\("div", "orow"', src)), 1, "a row is built in the component alone")
        part = src[src.index("// ---------------------------------------------------------------- the contract table"):
                   src.index("// ---- the desk panel's Picked part (S5)")]
        self.assertNotIn("setting ===", part.replace("r.setting !== f.setting", ""), "the page never reads a row's setting for a tone")
        self.assertNotIn('"On foot"', part)
        self.assertNotIn('"est."', part)
        self.assertNotIn("innerHTML", part)

    # --- the one door, the top line, Back
    def test_the_door_opens_the_layer_and_back_returns_to_the_view(self):
        self.assertTrue(self.read()["door"], "the panel's door is drawn with a contracts group")
        self.open_from_panel()
        r = self.read()
        self.assertTrue(r["open"])
        self.assertEqual(r["src"], [self.doc["families_text"]], "the top line reads the fed families_text")
        self.assertEqual(r["asof"], ["est.: " + self.doc["est_from"]], "est_from once")
        self.assertIsNone(r["view"] if r["view"] != "All" else None, "from the desk panel the view filter is on all")
        self.assertTrue(r["solo"], "Solo on when the table opens")
        self.assertEqual(self.page.js("document.querySelector('#layer .colh[aria-sort]').textContent"), "Giver")
        self.click('#layer .otab__bar > .pbtn--quiet')
        self.assertTrue(self.page.js("document.getElementById('layer').hidden"))
        self.assertEqual(self.page.js("document.getElementById('view-host').className"), "v v--mining", "the view under it")

    def test_the_opening_function_takes_the_view_filter(self):
        self.page.js("window.scdash.openContracts('combat')")
        time.sleep(0.4)
        r = self.read()
        self.assertTrue(r["open"])
        self.assertEqual(r["view"], "Combat")
        ids = [x["id"] for x in r["rows"]]
        self.assertTrue(ids and all(i in (self.SHIP, self.FOOT) for i in ids), ids)
        self.back()
        self.open_from_panel()
        self.assertEqual(self.read()["view"], "All")

    # --- the filters
    def test_solo_hides_exactly_group_all_and_a_ticked_row_stays(self):
        self.open_from_panel()
        ids = [x["id"] for x in self.read()["rows"]]
        shown = [r["key"] for r in self.doc["rows"] if r["group"] != "all"]
        self.assertEqual(sorted(ids), sorted(shown), "Solo hides exactly the rows whose group is all")
        self.assertIn(self.SOME, ids, "a 'some' row is never hidden")
        self.click('#layer .seg[data-filter="solo"] input')
        self.assertEqual(sorted(x["id"] for x in self.read()["rows"]), sorted(r["key"] for r in self.doc["rows"]))
        self.click(self.row(self.ALL) + " .tick")
        self.click('#layer .seg[data-filter="solo"] input')
        self.assertTrue(self.read()["solo"])
        self.assertIn(self.ALL, [x["id"] for x in self.read()["rows"]], "a ticked row stays under Solo")
        for f, v in (("view", "cargo"), ("setting", "On foot"), ("law", "Unlawful"), ("system", "Pyro")):
            self.click('#layer .seg[data-filter="%s"] .seg__b[data-value="%s"] input' % (f, v))
            self.assertIn(self.ALL, [x["id"] for x in self.read()["rows"]], "a ticked row stays under %s" % f)
        self.click('#layer .seg[data-filter="setting"] .seg__b:not([data-value]) input')
        self.click('#layer .seg[data-filter="law"] .seg__b:not([data-value]) input')
        self.click('#layer .seg[data-filter="system"] .seg__b:not([data-value]) input')
        ids = [x["id"] for x in self.read()["rows"]]
        self.assertEqual(sorted(ids), sorted([self.SOME, self.ALL]), "the view filter cargo, and the ticked row")

    # --- the draft and the tier choice, through messages and a view change (UP-R44)
    def test_a_draft_survives_messages_and_a_view_change(self):
        self.open_from_panel()
        self.click(self.row(self.SHIP) + " .tick")
        self.click(self.row(self.SOME) + " .tick")
        r = self.read()
        tiers = {x["id"]: x["tiers"] for x in r["rows"]}
        self.assertEqual([t for t, _ in tiers[self.SHIP]], [None, "Easy", "Medium", "Hard", "VeryHard"], "Any first, then the row's own tiers")
        self.assertEqual(tiers[self.SHIP][0], [None, True], "ticked on Any")
        self.click(self.row(self.SHIP) + ' .seg__b[data-tier="Hard"] input')
        self.message(3)
        self.show("now")
        self.message(1)
        r = self.read()
        self.assertTrue(r["open"], "the layer stays over a view changing under it")
        ticked = [x["id"] for x in r["rows"] if x["ticked"]]
        self.assertEqual(sorted(ticked), sorted([self.SHIP, self.SOME]))
        chosen = {x["id"]: [t for t, on in x["tiers"] if on] for x in r["rows"] if x["ticked"]}
        self.assertEqual(chosen, {self.SHIP: ["Hard"], self.SOME: [None]})
        self.assertEqual(r["count"], "2 of 6 picked")
        self.assertEqual(r["send"], ["Show 2 families", False])
        # the send: one request with exactly the body; the row with no tier chosen sends no up_to
        self.click("#layer .otab__send")
        self.assertEqual(self.page.js("window.__ct.reqs"),
                         [{"group": "contracts", "items": [{"key": self.SHIP, "up_to": "Hard"}, {"key": self.SOME}]}])
        # the message that carries the list sent: the layer closes, the draft is done
        self.show("now", self.group([{"key": self.SHIP, "giver": "Example Guild", "shape": "Ship bounty", "up_to": "Hard", "up_to_word": "up to Hard"},
                                     {"key": self.SOME, "giver": "Zed Haulers", "shape": "Haul A to B", "up_to": None, "up_to_word": None}]))
        self.assertTrue(self.page.wait("document.getElementById('layer').hidden", 5), "the layer closes when the list sent arrives")

    def test_the_send_while_under_way_and_refusals(self):
        self.open_from_panel()
        self.click(self.row(self.SHIP) + " .tick")
        self.page.js("window.__ct.hold = true")
        self.click("#layer .otab__send")
        self.click("#layer .otab__send")
        self.assertEqual(len(self.page.js("window.__ct.reqs")), 1, "a click while a change is under way sends nothing")
        self.page.js("window.__ct.answer = {status: 400, body: {ok: false, error: 'no such contract family: x'}}; window.__ct.release()")
        self.assertTrue(self.page.wait("!document.getElementById('toast').hidden", 5), "a 400 shows the toast")
        time.sleep(0.4)
        r = self.read()
        self.assertIn("no such contract family", r["toast"])
        self.assertEqual([x["id"] for x in r["rows"] if x["ticked"]], [self.SHIP], "the draft is kept")
        self.assertEqual(r["send"], ["Show 1 family", False])
        self.page.js("window.__ct.hold = false; window.__ct.answer = {status: 409, body: {ok: false, error: 'the brief table is missing: nothing to pick from'}}")
        self.page.js("document.getElementById('toast').hidden = true")
        time.sleep(0.6)
        self.click("#layer .otab__send")
        self.assertTrue(self.page.wait("!document.getElementById('toast').hidden", 5), "a 409 shows the toast")
        time.sleep(0.4)
        r = self.read()
        self.assertIn("brief table is missing", r["toast"])
        self.assertEqual([x["id"] for x in r["rows"] if x["ticked"]], [self.SHIP], "the draft is kept")
        self.assertEqual(len(self.page.js("window.__ct.reqs")), 2)
        self.page.js("document.getElementById('toast').hidden = true")

    def test_a_seventh_is_refused_as_the_ore_table_refuses_it(self):
        self.show(picks=self.group(max_=2))
        self.open_from_panel()
        self.click(self.row(self.SHIP) + " .tick")
        self.click(self.row(self.FOOT) + " .tick")
        self.click(self.row(self.SOME) + " .tick")
        r = self.read()
        self.assertEqual(sorted(x["id"] for x in r["rows"] if x["ticked"]), sorted([self.SHIP, self.FOOT]))
        refused = [x for x in r["rows"] if x["refuse"]]
        self.assertEqual([x["id"] for x in refused], [self.SOME])
        self.assertEqual(refused[0]["refuse"], "Six at most: untick one to pick Zed Haulers · Haul A to B.")

    # --- the group mark: by group_tone alone
    def test_the_group_mark_follows_group_tone_alone(self):
        some = next(r for r in self.doc["rows"] if r["key"] == self.SOME)
        for tone, want in ((None, "plain"), ("warn", "toned")):
            doc = copy.deepcopy(self.doc)
            row = next(r for r in doc["rows"] if r["key"] == self.SOME)
            row["group_tone"] = tone
            row["setting"] = "On foot"                 # the setting word moves nothing (U87)
            doc["rev"] = REV + "-" + str(tone)
            self.feed(doc)
            self.show(picks=self.group(rev=doc["rev"]))
            self.open_from_panel()
            self.click(self.row(self.SOME) + " .tick")
            x = next(y for y in self.read()["rows"] if y["id"] == self.SOME)
            self.assertEqual(x["marks"], [[want, some["group_text"], False], [want, "", True]],
                             "the row's mark and its Super tier's (group all), %s" % want)
            self.back()
        self.feed()
        self.show()
        self.open_from_panel()
        x = next(y for y in self.read()["rows"] if y["id"] == self.SHIP)
        self.assertEqual(x["marks"], [], "group none: no mark")

    # --- est. on a T screen (U95)
    def test_est_and_its_source(self):
        self.open_from_panel()
        r = self.read()
        x = next(y for y in r["rows"] if y["id"] == self.SHIP)
        self.assertTrue(any(c.startswith("est. ") for c in x["cells"]), x["cells"])
        self.assertEqual(r["asof"], ["est.: " + self.doc["est_from"]])
        self.back()
        doc = copy.deepcopy(self.doc)
        for row in doc["rows"]:
            if row["pay_from"] == "estimate":
                row["pay"], row["pay_from"] = "15,000 to 90,000 aUEC", "record"
        doc["est_from"], doc["rev"] = None, REV + "-rec"
        self.feed(doc)
        self.show(picks=self.group(rev=doc["rev"]))
        self.open_from_panel()
        r = self.read()
        self.assertNotIn("est.", r["text"], "no est. anywhere")
        self.assertEqual(r["asof"], [])

    # --- the states
    def test_loading_failed_and_an_older_service(self):
        self.feed("hold")
        self.show(picks=self.group(rev=REV + "-hold"))
        self.open_from_panel()
        r = self.read()
        self.assertEqual(r["wait"], "Loading the contract table…")
        self.assertEqual(r["rows"], [])
        self.page.js("window.__ct.cat = %s; window.__ct.catRelease()" % json.dumps({"status": 503, "body": {"error": "briefs.json: missing, not JSON, or families not an object"}}))
        self.assertTrue(self.page.wait("!!document.querySelector('#layer .vfail')", 5))
        r = self.read()
        self.assertEqual(r["fail"][:2], ["The contract table could not be loaded", "briefs.json: missing, not JSON, or families not an object"],
                         "the service's own error")
        self.back()
        # an older service: no contracts group, no door, and no table opens
        self.feed()
        self.show(picks={"contracts": None, "catalog_revs": None})
        r = self.read()
        self.assertFalse(r["door"], "no door against a payload with no contracts group")
        self.page.js("window.scdash.openContracts(null)")
        time.sleep(0.3)
        self.assertFalse(self.read()["open"], "nothing that opens nothing")
        self.show()

    def test_a_failed_catalog_is_fetched_again_only_by_try_again(self):
        self.feed({"error": "x"}, status=503)
        self.show(picks=self.group(rev=REV + "-again"))
        self.open_from_panel()
        hits = self.page.js("window.__ct.catHits")
        self.message(2)
        self.assertEqual(self.page.js("window.__ct.catHits"), hits, "no fetch after a failure until Try again")
        # the answer of the revision the message names (one of another revision would be held as it is: T533)
        self.feed(doc_of(self.ref, REV + "-again"))
        self.page.js("(() => { const b = Array.from(document.querySelectorAll('#layer .vfail .pbtn')).find((x) => x.textContent === 'Try again'); b.click(); })()")
        self.assertTrue(self.page.wait("!!document.querySelector('#layer .otab__rows .orow')", 5))

    def test_a_catalog_of_another_revision_is_fetched_once_per_revision(self):
        # the service names a revision its fetch never returns (T533): before, each answer's draw fetched
        # again, back to back, with no message, for as long as the table stayed open
        self.feed(doc_of(self.ref, REV + "-served"))
        self.show(picks=self.group(rev=REV + "-named"))
        self.open_from_panel()
        self.assertTrue(self.page.wait("!!document.querySelector('#layer .otab__rows .orow')", 5),
                        "the rows of the catalog held (%s fetches)" % self.page.js("window.__ct.catHits"))
        time.sleep(1.5)
        self.assertEqual(self.page.js("window.__ct.catHits"), 1, "one fetch for the revision the message names")
        self.message(3)
        time.sleep(0.5)
        self.assertEqual(self.page.js("window.__ct.catHits"), 1, "messages of the same revision fetch nothing")
        # a message of another revision: one fetch more, and again no more
        self.show(picks=self.group(rev=REV + "-named-2"))
        self.open_from_panel()
        time.sleep(1.5)
        self.assertEqual(self.page.js("window.__ct.catHits"), 2, "one fetch for the next revision")
        self.assertTrue(self.read()["rows"], "the rows stay drawn")

    # --- the ore table and the contract table do not mix
    def test_an_ore_draft_and_a_family_draft_do_not_mix(self):
        self.open_from_panel()
        self.click(self.row(self.SHIP) + " .tick")
        ore_door = "(() => { const b = Array.from(document.querySelectorAll('#panel .ppick__do .pbtn')).find((x) => /Pick ores|Ore table/.test(x.textContent)); b.click(); })()"
        self.page.js(ore_door)
        self.assertTrue(self.page.wait("document.getElementById('layer').dataset.kind === 'table' && !!document.querySelector('#layer .orow')", 20),
                        "the ore table opens over the family table")
        ore = self.page.js("Array.from(document.querySelectorAll('#layer .orow')).map((r) => r.dataset.id)")
        self.assertNotIn(self.SHIP, ore)
        self.assertEqual(self.page.js("document.querySelectorAll('#layer .orow--picked').length"), 0, "no family in the ore draft")
        first = ore[0]
        self.page.js("document.querySelector('#layer .orow[data-id=\"%s\"] .tick').click()" % first)
        time.sleep(0.2)
        self.open_from_panel()
        r = self.read()
        self.assertEqual([x["id"] for x in r["rows"] if x["ticked"]], [self.SHIP], "the family draft as it was, no ore in it")
        self.assertNotIn(first, [x["id"] for x in r["rows"]])
        self.back()
        self.page.js(ore_door)
        self.page.wait("document.getElementById('layer').dataset.kind === 'table'", 5)
        self.page.js("(() => { const b = Array.from(document.querySelectorAll('#layer .pbtn--quiet')).find((x) => x.textContent === 'Back'); if (b) b.click(); })()")
        time.sleep(0.2)

    # --- the frames (T2 and T4 with the longest values) and the captures (T2, T3, T4, T6)
    def test_the_frames(self):
        import test_page_combat as PC
        long_ship = long_doc(self.doc)
        long_foot = long_doc(self.doc, foot=True)
        two = [{"key": long_ship["rows"][0]["key"], "up_to": None}, {"key": long_ship["rows"][2]["key"], "up_to": None}]
        caps, measured = os.environ.get("CB2_CAPTURES"), os.environ.get("CB2_MEASURED")
        out, frame_now = [], [""]

        def t2(bar):                   # two ticked, a tier choice open
            self.feed(long_ship)
            self.show(picks=self.group(rev=long_ship["rev"]), bar=bar)
            self.open_from_panel()
            for k in (two[0]["key"], two[1]["key"]):
                self.click(self.row(k) + " .tick")
            self.click(self.row(two[0]["key"]) + ' .seg__b[data-tier="Hard"] input')
            self.page.js("document.querySelector('#layer .otab__rows').scrollTop = 0")

        def t3(bar):                   # a seventh refused, scrolled to it
            self.feed(long_ship)
            self.show(picks=self.group(rev=long_ship["rev"]), bar=bar)
            self.open_from_panel()
            for r in long_ship["rows"][:7]:
                self.click(self.row(r["key"]) + " .tick")
            self.page.js(TO_REFUSED)

        def t4(bar):                   # on-foot rows with their site lines
            self.feed(long_foot)
            self.show(picks=self.group(rev=long_foot["rev"]), bar=bar)
            self.open_from_panel()
            self.click('#layer .seg[data-filter="setting"] .seg__b[data-value="On foot"] input')

        def t6(bar):                   # loading
            self.feed("hold")
            self.show(picks=self.group(rev=REV + "-t6-" + frame_now[0]), bar=bar)
            self.open_from_panel()

        screens = (("t2", t2, True), ("t4", t4, True), ("t3", t3, False), ("t6-loading", t6, False))
        for sid, make, judged in screens:
            for frame, _, _, _ in PC.FRAMES:
                for bar in (False, True):
                    with self.subTest(screen=sid, frame=frame, bar=bar):
                        self.back()
                        want = PC.REGION[frame][1] - (PC.BAR if bar else 0)
                        frame_now[0] = "%s%s" % (frame, bar)
                        PC.CombatRecordsInTheBrowser.region(self.page, frame, want)
                        make(bar)
                        got = PC.CombatRecordsInTheBrowser.region(self.page, frame, want)
                        self.assertEqual(got[1], want, "the region")
                        if sid == "t3":        # the window's last resize can move the rows: scrolled to the refused row again
                            self.page.js(TO_REFUSED)
                        time.sleep(0.4)
                        m = self.page.js(FRAME)
                        if caps:
                            Path(caps).mkdir(parents=True, exist_ok=True)
                            self.page.screenshot(str(Path(caps) / ("%s_%s%s.png" % (sid, frame, "_bar" if bar else ""))))
                        out.append("%s %s%s region %s rows wholly in sight %d of %d" % (sid, frame, " bar" if bar else "", m["region"], m["whole"], m["rows"]))
                        if judged or sid == "t6-loading":
                            self.assertEqual(m["small"], [], "nothing under 18 px")
                            self.assertEqual(m["past"], [], "no box past the layer")
                            self.assertEqual(m["scrolls"], [], "only the rows scroll")
                        if sid in ("t2", "t4"):
                            self.assertGreaterEqual(m["whole"], 2, "rows in sight")
        if measured:
            Path(measured).write_text("\n".join(out) + "\n", encoding="utf-8")
        self.back()
        self.page.size(1080, 1920)
        self.page.js("document.documentElement.dataset.terminal = 'off'")
        self.feed()
        self.show()


if __name__ == "__main__":
    unittest.main()
