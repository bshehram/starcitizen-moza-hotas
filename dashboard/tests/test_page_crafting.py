"""Stage AC3 part V (dashboard/UPDATES.md phase 5, §7.9, UP-R45, UP-R58; design/updates/crafting/CRAFTING.md, "Layout":
Crafting, a card; the AC3 brief's "THE DESIGN", part V): the Crafting view, picked by hand.

- the view is on: in the page's view list (the picker offers it), drawn by its own renderer (`v--crafting`);
- the cards from the model (STATE.md, "`crafting`"): full with one or two, half cards exactly from three; a card's head,
  needs (a choice drawn as one: the ring, the tag and its title together), FOUND and REFINE, "Quality moves", FROM three
  ways, and the two actions; the states: nothing picked (the blueprint table in the view's place, `v--table`, no Back),
  the table missing (the empty block), a pick left out (the caption and its figure), a model with no `cards`;
- what gives way: each kind of card line one `data-group` at its level (REFINE 2.9, FOUND 2.8, "Quality moves" 2.7,
  FROM's rows past the first 2.6, FROM 2.55, a card after the first 2.1), no drawn card keeping a kind another lost;
- a FROM row opens the contract table with its family first (also when "Solo" would hide it and after a sort was chosen),
  Back shows Crafting again, and the desk panel's door then opens the table in its own order;
- "Pick its ores" (adding, replacing past six, disabled with every ore picked, absent with none) and "Start a timer"
  (the words carry `time`, the request `timer_min`), each one request with exactly its body;
- the frames: every C screen (`c1` to `c8` and their `-seat` twins) with the hand-pick bar in the four frames: no text
  under 18 px, nothing past its box, no figure cut, the view never scrolling, and the cards, needs and actions drawn no
  fewer than the design's (`c5`: the table's rows wholly in sight).

Every model is invented here (the design's screens, `build.py`'s data, worded as AC2a's model words them); the contract
catalog is `catalogs.contracts_doc` over test_views_tracker's invented tables (test_page_contracts_table's CT_FEED), the
blueprint catalog part T's invented one (test_page_blueprints_table's BT_FEED). `POST /api/picks/ores` and
`POST /api/timers/add` are answered by this file's stub (CR_FEED) and recorded, never by the service. One service on
run_a.log; skips without Edge. With `AC3_CAPTURES` naming a folder the frames test writes each capture there
(`c1_P-on_bar.png`, `c2-seat_L-on_bar.png`, ...), and with `AC3_MEASURED` naming a file the measured figures.

Run: `python -m unittest discover -s dashboard/tests -p "test_page_crafting.py"`.
"""
import json
import os
import time
import types
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_browser as T
import test_page_blueprints_table as BTT
from test_page_contracts_table import CT_FEED, REV as CT_REV, doc_of

CR_FEED = r"""
(() => {
  const g = window.__cr = { reqs: [], answer: { status: 200, body: { ok: true } } };
  const prev = window.fetch.bind(window);
  window.fetch = (url, opt) => {
    const u = String(url);
    if (opt && opt.method === "POST" && (u === "/api/picks/ores" || u === "/api/timers/add")) {
      g.reqs.push({ path: u, body: JSON.parse(opt.body) });
      return Promise.resolve(new Response(JSON.stringify(g.answer.body), { status: g.answer.status, headers: { "Content-Type": "application/json" } }));
    }
    return prev(url, opt);
  };
})();
"""

# the view in a frame: the box, what is drawn of the cards (drawn / in the page), the "+N more" lines, faults
CRAFT = r"""
(() => {
  const v = document.getElementById("view"), host = document.getElementById("view-host");
  const drawn = (n) => !!n && n.getClientRects().length > 0 && !n.closest(".is-cut");
  const vr = v.getBoundingClientRect(), cs = getComputedStyle(v);
  const inner = { left: vr.left + parseFloat(cs.paddingLeft), right: vr.right - parseFloat(cs.paddingRight) };
  const past = [], small = [], cut = [];
  const name = (el) => (typeof el.className === "string" ? el.className : el.tagName) + ": " + el.textContent.trim().slice(0, 30);
  for (const el of host.querySelectorAll("*")) {
    if (el.closest("svg") || !drawn(el)) continue;
    if (Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(el).fontSize) < 17.99) small.push(name(el));
    const b = el.getBoundingClientRect();
    const sc = el.parentElement && el.parentElement.closest(".otab__rows");   // a table row scrolls inside the rows' box, clipped by it
    if (!sc && b.width && (b.right > inner.right + 0.5 || b.left < inner.left - 0.5 || b.bottom > vr.bottom + 0.5)) past.push(name(el));
  }
  for (const el of host.querySelectorAll(".bneed__amt, .bneed__q, .frow__c, .bpc__time b, .bpc__acts b, .crf__left .num"))
    if (drawn(el) && el.scrollWidth > el.clientWidth + 1) cut.push(name(el));
  const cards = Array.from(host.querySelectorAll(".bpc")).filter(drawn);
  const inC = (sel) => cards.reduce((a, c) => a + Array.from(c.querySelectorAll(sel)).filter(drawn).length, 0);
  const all = (sel) => host.querySelectorAll(sel).length;
  const lines = (sel) => Array.from(host.querySelectorAll(sel)).filter((n) => drawn(n) && !n.hidden).map((n) => n.textContent);
  const rowsEl = host.querySelector(".otab__rows"), rb = rowsEl ? rowsEl.getBoundingClientRect() : null;
  const whole = rowsEl ? Array.from(rowsEl.children).filter((r) => { const b = r.getBoundingClientRect(); return b.top >= rb.top - 0.5 && b.bottom <= rb.bottom + 0.5; }).length : null;
  return { region: [Math.round(vr.width), Math.round(vr.height)], past: past, small: small, cut: cut,
           scrolls: v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1,
           cd: [cards.length, all(".bpc")], nd: [inC(".bneed"), all(".bneed")], ac: [inC(".bpc__acts button"), all(".bpc__acts button")],
           sub: [inC(".bneed__sub"), all(".bneed__sub")], fr: [inC(".frows > li"), all(".frows > li")],
           stats: [inC(".bpc__stats"), all(".bpc__stats")],
           more: lines(".bpcs__more"), fmore: lines(".frows__more"), nmore: lines(".bneeds__more"),
           rows: whole, rowsAll: rowsEl ? rowsEl.children.length : null };
})()
"""

# ------------------------------------------------------------------ the design's screens (build.py's data, the model's words)
NAME40 = "Example Heavy Quantum Drive Mark Six Two"
FROM60 = "Example Security Collective · Courier with a ship fight"
REF50 = "+12% at Example Deep Space Refinery Station (Nov 17)"
RMC = "Recycled Material Composite"


def N(what, amount, quality=None, alt=False, found=None, refine=None):
    return {"what": what, "amount": amount, "quality": quality, "alt": alt, "found": found, "refine": refine}


def F(text, chance, family="example/family"):
    return {"family": family, "text": text, "chance": chance}


ORES = ["Agricium", "Tungsten", "Laranite", "Titanium", "Copper", "Quartz", "Gold"]


def CARD(name, kind, time_, needs, more=0, stats=None, frm=None, ores=1, timer=29, key=None):
    return {"key": key or "bp-" + name.lower().replace(" ", "-"), "name": name, "kind": kind, "time": time_, "needs": needs,
            "needs_more": more, "stats": stats, "from": frm,
            "pick_ores": [{"ore": o, "min_quality": 600 if i == 0 else None} for i, o in enumerate(ORES[:ores])], "timer_min": timer}


AG = N("Agricium", "4.28 SCU", "600+", found="Example Moon 5%", refine="+7% at Example Station (Nov 17)")
TU = N("Tungsten", "1.7 SCU", "600+", found="Example Planet 3%", refine="+4% at Example Refinery Station (Nov 20)")
GEM = N("Example Gem", "3 pieces")
BH = F("Bounty Hunters Guild · Ship bounty", "25%: one of 12 in the pool", "bhg/ship")
MERC = F("Example Mercenary Group · Defend a site", "10%: one of 30 in the pool", "merc/defend")
C1 = CARD("Example Drive", "Ship component", "28 min", [AG, TU, GEM], stats="Quality moves: fuel use, speed", frm={"rows": [BH], "more": 0})
FULL5 = [N(RMC, "12.5 SCU", "850+", found="Example Moon 5%", refine=REF50),
         N("Laranite", "2.1 SCU", "700+", found="Example Planet 4%", refine="+3% at Example Station (Nov 26)"),
         N("Titanium", "1.25 SCU", "600+", found="Example Moon 6%", refine="+2% at Example Refinery Station (Nov 30)"),
         N("Example Crystal", "2 pieces", alt=True), N("Quartz", "0.8 SCU", found="Example Asteroid Field 9%", refine="-1% at Example Station (Nov 28)")]
FROM3 = {"rows": [F(FROM60, "100%: one of 1 in the pool", "sec/courier"), BH, MERC], "more": 2}
C2 = [CARD(NAME40, "Ship component", "2 h 05 min", FULL5, stats="Quality moves: fuel use, speed, spool time, +2 more", frm=FROM3, ores=4, timer=125),
      CARD("Example Rifle", "Personal weapon", "12 min", [dict(n, alt=(i == 3)) for i, n in enumerate(FULL5)], stats="Quality moves: damage, recoil", frm=FROM3, ores=4, timer=12),
      CARD("Example Helmet", "Armor", "9 min", FULL5, stats="Quality moves: temperature range", frm=FROM3, ores=4, timer=9),
      CARD("Example Cannon", "Ship weapon", "41 min", FULL5, stats="Quality moves: damage, heat, ammunition", frm=FROM3, ores=4, timer=41)]
SIX = [AG, N("Example Resin", "1.5 SCU"), N("Example Gem", "4 pieces", "600+"), TU, N("Example Fiber", "2 pieces", alt=True),
       N("Quartz", "0.4 SCU", found="Example Asteroid Field 9%")]
C3 = [CARD("Example Shield Generator", "Ship component", "35 min", SIX, more=2, stats="Quality moves: regeneration, health", frm={"rows": [BH], "more": 0}, ores=3, timer=35),
      CARD("Example Medical Pen", "Personal weapon", None, [N("Example Compound", "2 pieces"), N("Example Gel", "1 piece")], frm={"rows": [], "more": 0}, ores=0, timer=None)]
C4 = [CARD("Example Drive", "Ship component", "28 min", [AG, TU, GEM], stats="Quality moves: fuel use, speed", frm={"rows": [BH, MERC], "more": 1}),
      CARD("Example Cooler", "Ship component", "22 min", [AG, N("Copper", "0.9 SCU", "500+", found="Example Moon 7%")], stats="Quality moves: cooling",
           frm={"rows": [], "more": 0}, ores=2, timer=22),
      CARD("Example Knife", "Personal weapon", "6 min", [TU, N("Example Alloy", "1 piece")], stats="Quality moves: damage", frm=None, ores=1, timer=6)]
C7 = [CARD("Example Drive", "Ship component", "28 min", [AG, TU, GEM], stats="Quality moves: fuel use, speed", frm={"rows": [BH], "more": 0}, ores=2),
      CARD("Example Cannon", "Ship weapon", "41 min", FULL5[:3] + [N("Copper", "0.9 SCU", "500+", found="Example Moon 7%"), N("Gold", "0.5 SCU")],
           stats="Quality moves: damage, heat", frm={"rows": [BH], "more": 0}, ores=5, timer=41)]


def model(cards, more=0, picked="Picked 4:12 PM", left_out=0, nothing=False, missing=False):
    return {"view": "crafting", "cards": cards, "more": more, "nothing_picked": nothing, "table_missing": missing,
            "picked_text": None if nothing or missing else picked, "left_out": left_out}


TWO_OTHER = [{"ore": "Iron", "min_quality": 800}, {"ore": "Beryl", "min_quality": None}]   # picked, and on no card
SCREENS = {"c1": (model([C1]), []), "c2": (model(C2), []), "c3": (model(C3), []), "c4": (model(C4), []),
           "c5": (model([], nothing=True), None), "c6": (model([], missing=True), None),
           "c7": (model(C7), TWO_OTHER), "c8": (model([C1, C4[1]], left_out=1), [])}
# the design's targets from below, [P-on, P-off, L-on, L-off]: (cards, needs, actions); `c5` the table's rows wholly in sight
TARGETS = {"c1": [(1, 3, 2)] * 4, "c2": [(4, 20, 8), (4, 20, 8), (2, 10, 4), (4, 20, 8)],
           "c3": [(2, 8, 2)] * 4, "c3-seat": [(2, 8, 2), (2, 8, 2), (1, 6, 2), (2, 8, 2)],
           "c4": [(3, 7, 6)] * 4, "c7": [(2, 8, 4), (2, 8, 4), (1, 3, 2), (2, 8, 4)], "c8": [(2, 5, 4)] * 4,
           "c5": [9, 14, 6, 6], "c5-seat": [8, 13, 5, 5]}


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class CraftingInTheBrowser(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        import test_catalogs as TC
        import test_views_tracker as TVT
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        ref = TVT.tables(holder, pay=TC.PAY)
        cls.ct_doc = doc_of(ref)
        rows = {r["giver"]: r for r in cls.ct_doc["rows"]}
        cls.SHIP, cls.ALL = rows["Example Guild"]["key"], rows["Aardvark Co"]["key"]
        assert rows["Aardvark Co"]["group"] == "all", "Solo hides it at an opening"
        cls.bt_doc = BTT.catalog()
        cls.scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z")
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(T.GUARD, T.TRK_FEED, CT_FEED, BTT.BT_FEED, CR_FEED))
        cls.addClassCleanup(cls.page.close)
        cls.page.call("Page.bringToFront")
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")

    # --- helpers
    def picks(self, ores=(), crafts=True, ways=True, max_ores=6):
        """The picks block over the board's: the ore picks, a crafts group and the contract and blueprint catalogs'
        revisions. `crafts` True: one picked blueprint; a list: those items (empty: nothing picked, as `c5`'s model says);
        False: null, an older service (the feed merges these keys over the service's own, so the key is sent as null,
        never left out). `ways` False: the contract catalog has no revision (no way into the contract table)."""
        p = {"ores": list(ores), "max_ores": max_ores,
             "contracts": {"items": [], "text": None, "left_out": 0, "max": 6},
             "catalog_revs": {"contracts": CT_REV if ways else None, "goods": None, "blueprints": BTT.REV}}
        items = [{"key": "bp-0000", "name": "Example Alpha Drive"}] if crafts is True else list(crafts or [])
        p["crafts"] = {"items": items, "text": "Picked 4:12 PM" if items else None, "left_out": 0, "max": 4} if crafts is not False else None
        return p

    def show(self, m, picks=None, bar=True):
        """A message: Crafting drawn from `m`, picked by hand (the bar), under the board's picks with `picks` over them."""
        picks = self.picks() if picks is None else picks
        self.page.js("window.__trk.show('crafting', %s, %s)" % (json.dumps(m), json.dumps(picks)))
        if bar:
            self.page.js("""(() => { const g = window.__trk, e = g.edit;
              g.edit = (p) => { p = e(p); if (p.board) p.board.view = Object.assign({}, p.board.view, { picked: true, auto: "now" }); return p; };
              g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) }); })()""")
        self.assertTrue(self.page.wait("document.getElementById('view-host').className.startsWith('v v--crafting')", 10))
        time.sleep(0.35)

    def js(self, s):
        return self.page.js(s)

    def click(self, sel, nth=0):
        self.assertTrue(self.js("(() => { const b = document.querySelectorAll(%s)[%d]; if (!b) return false; window.__clicked = b; b.click(); return true; })()"
                                % (json.dumps(sel), nth)), "no %s" % sel)
        time.sleep(0.2)

    def reqs(self, n=1):
        """The requests recorded, once `n` of them are in (a request goes out after the click's handler has run), and
        once the clicked control is free again: a taken change holds the page's controls until a message shows it
        (CHANGE_HOLD_MS at most), and the stub's answer brings no message, so a click before that is dropped."""
        if n:
            self.page.wait("window.__cr.reqs.length >= %d" % n, 5)
            self.assertTrue(self.page.wait("!window.__clicked || !window.__clicked.hasAttribute('aria-busy')", 6), "the control stayed busy")
        return self.js("window.__cr.reqs")

    def ct_ids(self):
        return self.js("Array.from(document.querySelectorAll('#layer .otab__rows > .orow')).map((r) => r.dataset.id)")

    def layer(self):
        return self.js("(() => { const L = document.getElementById('layer'); return L.hidden ? null : L.dataset.kind; })()")

    def back(self):
        self.js("(() => { const L = document.getElementById('layer'); if (L.hidden) return;"
                " const b = Array.from(L.querySelectorAll('.pbtn--quiet')).find((x) => x.textContent === 'Back'); if (b) b.click(); })()")
        time.sleep(0.25)

    def setUp(self):
        self.page.call("Page.reload")
        self.assertTrue(self.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk && !!window.__trk.last", 20))
        self.page.size(1080, 1920)
        self.js("document.documentElement.dataset.terminal = 'off'")
        self.js("window.__ct.cat = %s; window.__bt.cat = %s; window.__cr.reqs = []"
                % (json.dumps({"status": 200, "body": self.ct_doc}), json.dumps({"status": 200, "body": self.bt_doc})))
        self.js("window.__trk.errs = []")

    def tearDown(self):
        self.back()
        self.assertEqual(self.js("window.__trk.errs"), [], "no error on the page")
        self.assertEqual(self.js("window.__guard.markup"), [], "no markup from text")

    # --- UP-R58: the view is on, picked by hand, drawn by its own renderer
    def test_r58_the_view_is_on_and_drawn(self):
        self.assertTrue(self.js("!!document.querySelector('button[data-view=\"crafting\"]')"), "the view picker offers Crafting")
        self.show(model([C1]))
        r = self.js("""(() => { const h = document.getElementById('view-host');
          return { kind: (h.querySelector('.act__kind') || {}).textContent, tool: Array.from(h.querySelectorAll('.act__tools .pbtn')).map((b) => b.textContent),
                   cards: h.querySelectorAll('.bpc').length, now: !!h.querySelector('.hlist, .now__top') }; })()""")
        self.assertEqual(r, {"kind": "Crafting", "tool": ["Blueprint table"], "cards": 1, "now": False})
        # the tool opens the blueprint table as a layer, and Back shows Crafting again
        self.click("#view-host .act__tools .pbtn")
        self.assertTrue(self.page.wait("document.getElementById('layer').dataset.kind === 'blueprints' && !document.getElementById('layer').hidden", 5))
        self.back()
        self.assertIsNone(self.layer())
        self.assertTrue(self.js("document.getElementById('view-host').className.startsWith('v v--crafting')"))
        # an older service: no picks.crafts, no tool
        self.show(model([C1]), self.picks(crafts=False))
        self.assertEqual(self.js("document.querySelectorAll('#view-host .act__tools .pbtn').length"), 0)

    # --- the cards: full with one or two, half from three; the head, the needs, the line over the cards
    def test_the_cards(self):
        for cards, half in (([C1], False), (C2[:2], False), (C2[:3], True), (C2, True)):
            self.show(model(cards))
            r = self.js("""(() => { const h = document.getElementById('view-host'), b = h.querySelector('.bpcs__cards');
              return { half: b.classList.contains('bpcs--half'), two: b.classList.contains('bpcs--two'),
                       halves: h.querySelectorAll('.bpc--half').length, heads: Array.from(h.querySelectorAll('.bneeds__h')).filter((n) => n.getClientRects().length).length,
                       names: Array.from(h.querySelectorAll('.bpc__name')).map((n) => [n.textContent, n.title]),
                       subs: Array.from(h.querySelectorAll('.bpc__sub')).map((n) => n.textContent),
                       top: (h.querySelector('.crf__top') || {}).textContent || null }; })()""")
            self.assertEqual(r["half"], half, len(cards))
            self.assertEqual(r["two"], len(cards) == 2)
            self.assertEqual(r["halves"], len(cards) if half else 0)
            self.assertEqual(r["heads"], 0 if half else len(cards), "the column heads on a full card only")
            self.assertEqual(r["names"], [[c["name"], c["name"]] for c in cards])
            self.assertEqual(r["subs"], [c["kind"] + c["time"] for c in cards])
            self.assertEqual(r["top"], "Picked 4:12 PM")
        # a need: what, amount, quality; FOUND and REFINE under their keys; "+N more" under the needs; a card with no time
        self.show(model(C3))
        r = self.js("""(() => { const c = document.querySelectorAll('#view-host .bpc');
          const need = (n) => [n.querySelector('.bneed__what').textContent, n.querySelector('.bneed__amt').textContent, n.querySelector('.bneed__q').textContent,
                               Array.from(n.querySelectorAll('.bneed__sub')).map((s) => s.textContent)];
          return { needs: Array.from(c[0].querySelectorAll('.bneed')).map(need), more: c[0].querySelector('.bneeds__more').textContent,
                   sub2: c[1].querySelector('.bpc__sub').textContent, clock2: !!c[1].querySelector('.bpc__time'),
                   acts2: c[1].querySelectorAll('.bpc__acts button').length, stats2: !!c[1].querySelector('.bpc__stats') }; })()""")
        self.assertEqual(r["needs"][0], ["Agricium", "4.28 SCU", "600+", ["FoundExample Moon 5%", "Refine+7% at Example Station (Nov 17)"]])
        self.assertEqual(r["needs"][1], ["Example Resin", "1.5 SCU", "", []])
        self.assertEqual(r["more"], "+2 more")
        self.assertEqual((r["sub2"], r["clock2"], r["acts2"], r["stats2"]), ("Personal weapon", False, 0, False), "a null draws nothing")
        # the left-out caption and its figure (c8)
        self.show(SCREENS["c8"][0])
        self.assertEqual(self.js("document.querySelector('#view-host .crf__left').textContent"), "Not in the blueprint table:1")
        # five cards sent: four drawn, "+N more picked" counts the model's `more` and the rest
        self.show(model(C2, more=2))
        self.assertEqual(self.js("document.querySelector('#view-host .bpcs__more').textContent"), "+2 more picked")

    # --- the states: nothing picked (c5), the table missing (c6), no cards key
    def test_the_states(self):
        self.show(SCREENS["c5"][0], self.picks(crafts=[]))
        self.page.wait("!!document.querySelector('#view-host .otab__rows')", 10)
        r = self.js("""(() => { const h = document.getElementById('view-host');
          return { cls: h.className, head: !!h.querySelector('.act__head'), table: !!h.querySelector('.otab--bp .otab__rows'),
                   back: Array.from(h.querySelectorAll('.pbtn')).filter((b) => b.textContent === 'Back').length,
                   title: (h.querySelector('.otab__title h1') || {}).textContent }; })()""")
        self.assertEqual(r, {"cls": "v v--crafting v--table", "head": False, "table": True, "back": 0, "title": "Blueprints"})
        # the desk panel's door does not open a second table over it
        self.click("#panel .ppick__grp[data-group=blueprints] .pbtn")
        self.assertIsNone(self.layer())
        # ticking there sends the crafts list, as the layer does
        self.click("#view-host .orow .tick")
        self.click("#view-host .otab__send")
        self.assertEqual(self.js("window.__bt.reqs"), [{"group": "crafts", "items": [{"key": self.js("document.querySelector('#view-host .orow').dataset.id")}]}])
        self.show(SCREENS["c6"][0])
        r = self.js("""(() => { const h = document.getElementById('view-host');
          return [h.className, (h.querySelector('.act__kind') || {}).textContent, Array.from(h.querySelectorAll('.empty p')).map((p) => p.textContent),
                  h.querySelectorAll('.act__tools .pbtn').length]; })()""")
        self.assertEqual(r, ["v v--crafting", "Crafting", ["No blueprint table", "This service has no blueprint table, so there is nothing to pick or craft from."], 0])
        self.show({"view": "crafting", "more": 0, "nothing_picked": False, "table_missing": False, "picked_text": None, "left_out": 0})
        self.assertEqual(self.js("Array.from(document.querySelectorAll('#view-host > .blk')).map((b) => b.dataset.key)"), ["head"])

    # --- a choice reads as one: the ring, the tag and its title together, the name quieter
    def test_a_choice(self):
        self.show(model([C2[1]]))
        r = self.js("""(() => { const ns = Array.from(document.querySelectorAll('#view-host .bneed'));
          const of = (n) => { const tag = n.querySelector('.bneed__alt'), dot = getComputedStyle(n.querySelector('.bneed__dot'));
            return { alt: n.classList.contains('bneed--alt'), tag: tag ? [tag.textContent, tag.title, getComputedStyle(tag).textTransform] : null,
                     ring: dot.backgroundColor === 'rgba(0, 0, 0, 0)' && parseFloat(dot.borderTopWidth) > 0,
                     color: getComputedStyle(n.querySelector('.bneed__what')).color, amt: getComputedStyle(n.querySelector('.bneed__amt')).color }; };
          return ns.map(of); })()""")
        alt, plain = r[3], r[0]
        self.assertEqual((alt["alt"], alt["tag"], alt["ring"]),
                         (True, ["A choice", "One of the options the recipe accepts: not all of them are needed", "uppercase"], True))
        self.assertEqual((plain["alt"], plain["tag"], plain["ring"]), (False, None, False))
        self.assertNotEqual(alt["color"], plain["color"])
        self.assertNotEqual(alt["amt"], plain["amt"])

    # --- what gives way: the levels and the kinds
    def test_the_order(self):
        self.show(model(C2))
        r = self.js("""(() => { const h = document.getElementById('view-host'), at = (sel) => Array.from(h.querySelectorAll(sel)).map((n) => [n.dataset.cut || null, n.dataset.group || null]);
          return { refine: at('.bneed__sub:nth-child(2)'), found: at('.bneed__sub:first-child'), stats: at('.bpc__stats'), from: at('.bpc__from'),
                   from2: at('.frows > li:not(:first-child)'), from1: at('.frows > li:first-child'), cards: at('.bpc'),
                   never: at('.bpc__head, .bpc__needs, .bneed, .bpc__acts') }; })()""")
        uniq = lambda xs: sorted(set(map(tuple, xs)))  # noqa: E731
        self.assertEqual(uniq(r["found"]), [("2.8", "found")])
        self.assertEqual(uniq(r["refine"]), [("2.9", "refine")])
        self.assertEqual(uniq(r["stats"]), [("2.7", "stats")])
        self.assertEqual(uniq(r["from"]), [("2.55", "from")])
        self.assertEqual(uniq(r["from2"]), [("2.6", "from2")])
        self.assertEqual(uniq(r["from1"]), [(None, None)])
        self.assertEqual([tuple(x) for x in r["cards"]], [(None, None), ("2.1", None), ("2.1", None), ("2.1", None)])
        self.assertEqual(uniq(r["never"]), [(None, None)])
        # L-on with the bar: two cards and "+2 more picked"; no drawn card draws a kind another drawn card lacks
        self.page.size(1920, 1080)
        self.js("document.documentElement.dataset.terminal = 'on'")
        time.sleep(0.6)
        r = self.js("""(() => { const cards = Array.from(document.querySelectorAll('#view-host .bpc')).filter((c) => !c.classList.contains('is-cut'));
          const kinds = ['found', 'refine', 'stats', 'from', 'from2'];
          return { n: cards.length, more: document.querySelector('#view-host .bpcs__more').textContent,
                   kinds: cards.map((c) => kinds.map((k) => { const xs = Array.from(c.querySelectorAll('[data-group=' + k + ']'));
                     return xs.length ? xs.filter((x) => !x.classList.contains('is-cut') && !x.closest('.is-cut')).length > 0 : null; })) }; })()""")
        self.assertEqual((r["n"], r["more"]), (2, "+2 more picked"))
        for i in range(5):
            self.assertEqual(len({k[i] for k in r["kinds"]} - {None}) <= 1, True, r["kinds"])

    # --- FROM three ways, and a row's way into the contract table
    def test_from_three_ways_and_the_door(self):
        c4 = [dict(C4[0], **{"from": {"rows": [F("Aardvark Co · Hauling", "25%: one of 4 in the pool", self.ALL),
                                               F("Example Guild · Ship bounty", "5%", self.SHIP)], "more": 1}})] + C4[1:]
        self.show(model(c4))
        r = self.js("""(() => Array.from(document.querySelectorAll('#view-host .bpc')).map((c) => ({
          cap: Array.from(c.querySelectorAll('.bpc__from > .cap')).map((n) => n.textContent),
          none: (c.querySelector('.bpc__none') || {}).textContent || null,
          rows: Array.from(c.querySelectorAll('.frow')).map((b) => [b.tagName, b.querySelector('.frow__t').textContent, b.querySelector('.frow__c').textContent, !!b.querySelector('svg')]),
          more: (c.querySelector('.frows__more') || {}).textContent || null })))()""")
        self.assertEqual(r[0]["cap"], ["From"])
        self.assertEqual(r[0]["rows"], [["BUTTON", "Aardvark Co · Hauling", "25%: one of 4 in the pool", True], ["BUTTON", "Example Guild · Ship bounty", "5%", True]])
        self.assertEqual(r[0]["more"], "+1 more")
        self.assertEqual((r[1]["cap"], r[1]["none"], r[1]["rows"]), (["From"], "No contract family hands it out", []))
        self.assertEqual((r[2]["cap"], r[2]["none"], r[2]["rows"]), ([], None, []), "`from` null: nothing at all")
        # a sort chosen at the desk panel's door, then Back
        self.click("#panel .ppick__grp[data-group=contracts] .pbtn")
        self.assertTrue(self.page.wait("!!document.querySelector('#layer .otab__rows .orow')", 10))
        self.assertNotIn(self.ALL, self.ct_ids(), "Solo hides it at an opening")
        self.js("Array.from(document.querySelectorAll('#layer .otab__cols .colh')).find((b) => b.textContent === 'Contracts').click()")
        time.sleep(0.3)
        self.back()
        # the FROM row: the family first, though Solo would hide it and a sort was chosen; Back shows Crafting
        self.click("#view-host .frow", 0)
        self.assertTrue(self.page.wait("document.getElementById('layer').dataset.kind === 'contracts' && !!document.querySelector('#layer .otab__rows .orow')", 10))
        from_ids = self.ct_ids()
        self.assertEqual(from_ids[0], self.ALL)
        self.assertEqual(self.js("document.querySelector('#layer .otab__rows').scrollTop"), 0)
        self.back()
        self.assertIsNone(self.layer())
        self.assertTrue(self.js("document.getElementById('view-host').className.startsWith('v v--crafting')"))
        # the desk panel's door: the table's own order again, the family hidden by Solo; the FROM door is that order
        # with the family put first (the sort it cleared stays cleared)
        self.click("#panel .ppick__grp[data-group=contracts] .pbtn")
        self.assertTrue(self.page.wait("!!document.querySelector('#layer .otab__rows .orow')", 10))
        desk = self.ct_ids()
        self.assertNotIn(self.ALL, desk)
        self.assertEqual(from_ids, [self.ALL] + desk)
        self.back()
        # a family not hidden: first too
        self.click("#view-host .frow", 1)
        self.assertTrue(self.page.wait("!!document.querySelector('#layer .otab__rows .orow')", 10))
        self.assertEqual(self.ct_ids()[0], self.SHIP)
        self.back()
        # no way into the contract table: the rows drawn as text, no icon, no click
        self.show(model(c4), self.picks(ways=False))
        r = self.js("Array.from(document.querySelectorAll('#view-host .frow')).map((b) => [b.tagName, !!b.querySelector('svg')])")
        self.assertEqual(r, [["DIV", False], ["DIV", False]])
        self.click("#view-host .frow", 0)
        self.assertIsNone(self.layer())

    # --- UP-R45: "Pick its ores"
    def test_pick_its_ores(self):
        three = [{"ore": "Agricium", "min_quality": 600}, {"ore": "Tungsten", "min_quality": None}, {"ore": "Laranite", "min_quality": 700}]
        card = dict(C1, pick_ores=three)
        words = "(() => Array.from(document.querySelectorAll('#view-host .bpc__pick')).map((b) => [b.textContent, b.title, b.disabled]))()"
        # two picked, one of them the card's: one request, the picked first as stored, then the card's new two
        self.show(model([card]), self.picks(ores=[{"ore": "Quartz", "min_quality": 500}, {"ore": "Agricium", "min_quality": "600"}]))
        self.assertEqual(self.js(words), [["Pick its ores", "", False]])
        self.click("#view-host .bpc__pick")
        self.assertEqual(self.reqs(), [{"path": "/api/picks/ores", "body": {"ores": [
            {"ore": "Quartz", "min_quality": 500}, {"ore": "Agricium", "min_quality": 600},
            {"ore": "Tungsten", "min_quality": None}, {"ore": "Laranite", "min_quality": 700}]}}])
        # five picked and three new: the replacing words, and the card's three alone
        self.js("window.__cr.reqs = []")
        five = [{"ore": o, "min_quality": None} for o in ("Quartz", "Gold", "Copper", "Iron", "Beryl")]
        self.show(model([card]), self.picks(ores=five))
        self.assertEqual(self.js(words), [["Pick its ores in place of yours", "Your picked ores and this card's would pass six: its ores replace yours", False]])
        self.click("#view-host .bpc__pick")
        self.assertEqual(self.reqs(), [{"path": "/api/picks/ores", "body": {"ores": three}}])
        # every ore of the card picked: disabled, nothing sent
        self.js("window.__cr.reqs = []")
        self.show(model([card]), self.picks(ores=three))
        self.assertEqual(self.js(words), [["Pick its ores", "Its ores are already picked", True]])
        self.click("#view-host .bpc__pick")
        time.sleep(0.3)
        self.assertEqual(self.reqs(0), [])
        # no ore to pick, or no ore picks in the message (an older service): no control
        self.show(model([dict(C1, pick_ores=[])]))
        self.assertEqual(self.js(words), [])
        p = self.picks()
        del p["ores"]
        self.js("window.__trk.edit = null")
        self.page.js("window.__trk.show('crafting', %s, %s)" % (json.dumps(model([card])), json.dumps(p)))
        self.js("""(() => { const g = window.__trk, e = g.edit; g.edit = (q) => { q = e(q); if (q.board && q.board.picks) delete q.board.picks.ores; return q; };
                   g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) }); })()""")
        time.sleep(0.4)
        self.assertEqual(self.js(words), [])

    # --- "Start a timer": the words carry `time`, the request `timer_min`
    def test_start_a_timer(self):
        self.show(model([dict(C1, time="28 min", timer_min=29)]))
        r = self.js("(() => { const b = Array.from(document.querySelectorAll('#view-host .bpc__acts .pbtn--quiet')); return b.map((x) => [x.textContent, x.title]); })()")
        self.assertEqual(r, [["Start a timer · 28 min", "A quick timer named Example Drive"]])
        self.click("#view-host .bpc__acts .pbtn--quiet")
        self.assertEqual(self.reqs(), [{"path": "/api/timers/add", "body": {"label": "Example Drive", "minutes": 29}}])
        self.show(model([dict(C1, time=None, timer_min=None)]))
        self.assertEqual(self.js("document.querySelectorAll('#view-host .bpc__acts .pbtn--quiet').length"), 0)
        self.show(model([dict(C1, time=None, timer_min=5)]))
        self.assertEqual(self.js("document.querySelector('#view-host .bpc__acts .pbtn--quiet').textContent"), "Start a timer")

    # --- the frames: every C screen, bare and in a seat, with the bar
    def test_the_frames(self):
        import test_page_combat as PC
        caps, measured = os.environ.get("AC3_CAPTURES"), os.environ.get("AC3_MEASURED")
        out = []
        for base in ("c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"):
            for sid, where in ((base, "bare"), (base + "-seat", "seat")):
                m, ores = SCREENS[base]
                for i, (frame, _, _, _) in enumerate(PC.FRAMES):
                    with self.subTest(screen=sid, frame=frame):
                        self.back()
                        want = (PC.BARE if where == "bare" else PC.REGION)[frame][1] - PC.BAR
                        PC.CombatRecordsInTheBrowser.region(self.page, frame, want)
                        self.show(m, self.picks(ores=ores or [], crafts=[] if base == "c5" else True))
                        if base == "c5":
                            self.page.wait("!!document.querySelector('#view-host .otab__rows')", 10)
                        got = PC.CombatRecordsInTheBrowser.region(self.page, frame, want)
                        self.assertEqual(got[1], want, "the region")
                        time.sleep(0.4)
                        r = self.js(CRAFT)
                        if caps:
                            Path(caps).mkdir(parents=True, exist_ok=True)
                            self.page.screenshot(str(Path(caps) / ("%s_%s_bar.png" % (sid, frame))))
                        out.append("%s %s region %s cd %d/%d nd %d/%d ac %d/%d sub %d/%d fr %d/%d stats %d/%d more %s fmore %s rows %s"
                                   % (sid, frame, r["region"], *r["cd"], *r["nd"], *r["ac"], *r["sub"], *r["fr"], *r["stats"],
                                      r["more"], r["fmore"], r["rows"]))
                        self.assertEqual(r["small"], [], "nothing under 18 px")
                        self.assertEqual(r["past"], [], "nothing past its box")
                        self.assertEqual(r["cut"], [], "no figure cut")
                        self.assertFalse(r["scrolls"], "the view never scrolls")
                        need = TARGETS.get(sid, TARGETS.get(base))
                        if base == "c5":
                            self.assertGreaterEqual(r["rows"], need[i], "rows wholly in sight, the design's %d" % need[i])
                        elif need:
                            cd, nd, ac = need[i]
                            self.assertGreaterEqual(r["cd"][0], cd, "cards")
                            self.assertGreaterEqual(r["nd"][0], nd, "needs")
                            self.assertGreaterEqual(r["ac"][0], ac, "actions")
                            self.assertEqual(r["nd"][0], sum(len(c["needs"]) for c in m["cards"][:r["cd"][0]]), "a drawn card's needs all drawn")
                        if base == "c1":
                            self.assertEqual((r["sub"][0], r["fr"][0], r["stats"][0]), (r["sub"][1], r["fr"][1], r["stats"][1]), "the card whole")
                        if base == "c2" and frame == "L-on":
                            self.assertEqual(r["more"], ["+2 more picked"])
        if measured:
            Path(measured).write_text("\n".join(out) + "\n", encoding="utf-8")
        self.page.size(1080, 1920)
        self.js("document.documentElement.dataset.terminal = 'off'")


if __name__ == "__main__":
    unittest.main()
