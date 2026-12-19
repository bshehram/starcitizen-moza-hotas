"""Each ore's mining modules on the page, the MODULES line (T552, T559; DECISIONS PG-22;
the design's option B "ladder", the user's choice of Dec 9 over A "across"): on a full Mining
card the ladder at the end of the first column, under SELL (the set on its line, each rung on a line of its
own), the set alone on a half card, and the line under the ore table's open row. The line gives way at 2.75,
before the spot list, and costs nothing: in each frame, with one pick and with two, the controls' type and
every other kind of card line are what they are without the `modules` key (test_11).

One service on samples/run_a.log at the arrival at ARC-L4, with no plan; Mining is hand-picked and the ores
are picked through the service, so the cards and the catalog carry the model's own `modules`
(scdash/modules.py, T544 stage M). EDIT and PICKER_HOOK (test_page_browser) put on the page the blocks the
design draws and the service does not send today: the design's invented ones, a
hand, ROC and unknown ore, a mass, and an older payload with no `modules` at all. Each check compares the
drawing with the words want() makes from the block the page was given (the design's words): the page
ranks nothing and invents no figure.

`T552_CAPTURES=<folder>` saves a capture of each frame of the giving-way test and of the cost test (the
model's own blocks), and of the open row. Skips without Edge."""

import json
import math
import os
import time
import unittest
import urllib.request
from pathlib import Path

import browser_gate
import test_page_browser as PB

# the four frames of the design: portrait and landscape, the terminal's band on and off
FRAMES = (("P-on", 1080, 1920, "on"), ("P-off", 1080, 1920, "off"), ("L-on", 1920, 1080, "on"), ("L-off", 1920, 1080, "off"))
# the card's kinds of line with their levels (app.js FACT_CUT): the highest goes first; MODULES at 2.75,
# after QUALITY and before the spot list (design option B, the user's choice, DECISIONS PG-22; T559)
LEVEL = {"sell": 2.5, "crafts": 2.6, "spots": 2.7, "best": 2.7, "found": 2.7, "modules": 2.75, "quality": 2.8, "most": 2.9}

UNKNOWN = "Not known: the module table has no entry for this ore, or it did not load"
# a hand ore's title (T657 plan 5.5, stage W): the vehicle at reduced power after the hand tool, when the block names one
HAND = "Mined by hand (the Multi-Tool with the OreBit): no module applies"
HAND_GEO = "Mined by hand (the Multi-Tool with the OreBit), or with the ATLS GEO at reduced power: no module applies"
VEHICLE = "Mined with a ROC or ATLS GEO, not with the ship laser: no module applies"     # an older block, no `tool`
GEO_TITLE = "Mined with the ATLS GEO, not with the ship laser: no module applies"
R = "Rieger-C3"

# The design's blocks (invented, as the design's capture used them)
GOLD = {"mode": "ship", "setup": [R, R], "reach": None, "gadget": None,
        "harder": [{"modules": ["Overrun", "Overrun"], "ratio": 1.38, "fire": None},
                   {"modules": ["Surge", "Surge"], "ratio": 2.46, "fire": ["Surge", "Surge"]}]}
QUAN = {"mode": "ship", "setup": [R, R], "reach": None, "gadget": {"name": "Sabir", "ratio": 12.0},
        "harder": [{"modules": ["Overrun", "Overrun"], "ratio": 7.03, "fire": None},
                   {"modules": ["Surge", "Surge"], "ratio": 10.5, "fire": ["Surge", "Surge"]}]}
IRON = {"mode": "ship", "setup": [R, R], "reach": None, "gadget": None,
        "harder": [{"modules": ["Surge", "Surge"], "ratio": 1.44, "fire": ["Surge", "Surge"]}]}
COPPER = {"mode": "ship", "setup": [R, R], "reach": None, "gadget": None,
          "harder": [{"modules": [R, "Surge"], "ratio": 1.2, "fire": ["Surge"]}]}
BERYL = {"mode": "ship", "setup": [R, R], "reach": 8759, "gadget": None,
         "harder": [{"modules": ["Overrun", "Overrun"], "ratio": 1.38, "fire": None}]}
TIN = {"mode": "ship", "setup": [R, R], "reach": None, "gadget": None, "harder": []}
LONG = {"mode": "ship", "setup": [R, R], "reach": None, "gadget": None,
        "harder": [{"modules": ["Torrent III", "Torrent III"], "ratio": 1.21, "fire": None},
                   {"modules": ["Stampede", "Stampede"], "ratio": 10.55, "fire": ["Stampede", "Stampede"]}]}
HANDB = {"mode": "hand", "setup": None}          # the older blocks (before T657 stage W): no `modes`, no `tool`
ROC = {"mode": "vehicle", "setup": None}
# the model's blocks since stage W (modules.py, the table of Dec 12)
GEO = {"mode": "vehicle", "setup": None, "modes": ["vehicle"], "tool": "ATLS GEO"}
HAND_T = {"mode": "hand", "setup": None, "modes": ["hand"], "tool": "ATLS GEO"}
CARINITE = {"mode": "hand", "setup": None, "modes": ["hand", "vehicle"], "tool": "ATLS GEO"}
# a trip ore with the last resort (DECISIONS PG-28; Lindinium's block as the table of Dec 12 has it)
LIND = {"mode": "ship", "setup": ["Overrun", "Overrun"], "reach": None,
        "harder": [{"modules": ["Surge", "Surge"], "ratio": 1.66, "fire": ["Surge", "Surge"]}],
        "gadget": {"name": "Sabir", "ratio": 2.87, "with": ["Surge", "Surge"]}}

# an ore of the user's ladder since Dec 19 (DECISIONS PG-36; Iron's block as the table of that day has it)
IRON_19 = {"mode": "ship", "setup": [R, "Focus III"], "reach": None, "gadget": None,
           "harder": [{"modules": [R, R], "ratio": 1.32, "fire": None},
                      {"modules": ["Surge", "Surge"], "ratio": 1.89, "fire": ["Surge", "Surge"]}]}


def r1(x):
    """One decimal, as the page rounds (Math.round(x * 10) / 10, toFixed(1))."""
    return "%.1f" % (math.floor(x * 10 + 0.5) / 10)


def names(x):
    return isinstance(x, list) and len(x) > 0 and all(isinstance(s, str) and s for s in x)


def want(m, form="ladder"):
    """The value the design draws for a block in one of its forms ("ladder" a full card's, "line" the open
    row's, "set" a half card's): {set, rungs: [(text, tags)], title}. A rung's text is its lead (the ladder:
    "if impossible" for the first, "then" for the second; the line: "if impossible:" and "·"), the pair with
    " Fired" after each fired name (once after a twin pair both fired), and the ratio as "×1.4"; tags, its
    FIRED tags. The set form has no rung."""
    if not isinstance(m, dict):
        return {"set": "?", "rungs": [], "title": UNKNOWN}
    tool = m.get("tool") if isinstance(m.get("tool"), str) and m.get("tool") else None
    if m.get("mode") == "hand":
        return {"set": "None mined by hand", "rungs": [],
                "title": "Mined by hand (the Multi-Tool with the OreBit)" + (", or with the %s at reduced power" % tool if tool else "")
                         + ": no module applies"}
    if m.get("mode") == "vehicle":
        if tool:
            return {"set": "None mined with the " + tool, "rungs": [], "title": "Mined with the %s, not with the ship laser: no module applies" % tool}
        return {"set": "None mined with a ROC", "rungs": [], "title": VEHICLE}
    if m.get("mode") != "ship" or not names(m.get("setup")):
        return {"set": "?", "rungs": [], "title": UNKNOWN}
    setup = m["setup"]
    reach = m.get("reach")
    reach = ("to {:,} mass".format(int(math.floor(reach / 100 + 0.5)) * 100)
             if isinstance(reach, (int, float)) and not isinstance(reach, bool) and reach > 0 else None)
    out, titles, kept = [], [], []
    for i, r in enumerate([r for r in (m.get("harder") or []) if isinstance(r, dict) and names(r.get("modules"))
                           and isinstance(r.get("ratio"), (int, float))][:2]):
        mods, fire = r["modules"], (r["fire"] if names(r.get("fire")) else [])
        kept.append((mods, fire))
        fired = list(fire)
        if len(mods) == 2 and mods[0] == mods[1] and fired.count(mods[0]) >= 2:
            text, tags = " + ".join(mods) + " Fired", 1
        else:
            parts, tags = [], 0
            for x in mods:
                parts.append(x)
                if x in fired:
                    fired.remove(x)
                    parts[-1] += " Fired"
                    tags += 1
            text = " + ".join(parts)
        lead = ("then" if i else "if impossible") if form == "ladder" else ("·" if i else "if impossible:")
        out.append(("%s %s ×%s" % (lead, text, r1(r["ratio"])), tags))
        which = (" (always on)" if not fire else ", fired," if len(fire) >= len(mods) else " (%s fired)" % " and ".join(fire))
        titles.append(" + ".join(mods) + which + " breaks a rock " + r1(r["ratio"]) + " times as heavy")
    base = "two " + setup[0] if len(setup) == 2 and setup[0] == setup[1] else " + ".join(setup)
    title = "Fit " + " + ".join(setup) + (": it breaks a rock " + reach if reach else "") + "."
    if titles:
        title += " If a rock reads impossible: " + "; then ".join(titles) + ", against " + base + "."
    g = m.get("gadget")
    if isinstance(g, dict) and isinstance(g.get("name"), str) and g["name"] and isinstance(g.get("ratio"), (int, float)):
        if names(g.get("with")):
            # the last resort (DECISIONS PG-28): with the rung `with` names, fired as that rung fires
            fire = next((f for mods, f in kept if mods == g["with"]), [])
            fired = "" if not fire else " fired" if len(fire) >= len(g["with"]) else " (%s fired)" % " and ".join(fire)
            title += " Last resort: a %s on the rock, with %s%s, breaks a rock %s times as heavy." % (
                g["name"], " + ".join(g["with"]), fired, r1(g["ratio"]))
        else:
            title += " A %s on the rock: %s times." % (g["name"], r1(g["ratio"])[:-2] if r1(g["ratio"]).endswith(".0") else r1(g["ratio"]))
    return {"set": " + ".join(setup) + (" " + reach if reach else ""), "rungs": out if form != "set" else [], "title": title}


# One MODULES value as drawn (a card's or the open row's): its form, the set, each rung (text, FIRED tags, the
# tags' look, in sight or wrapped out of sight, whole, where it stands, and whether every name, tag and figure
# in it is whole inside the value's box), the title; and where the set and the value stand.
VALUE = r"""
// a node's contents as drawn: a ladder's rows are grid items as wide as the column, so the set is measured
// by what it holds
const modInk = (n) => { const g = document.createRange(); g.selectNodeContents(n); return g.getBoundingClientRect(); };
const modValueRead = (v) => {
  const vr = v.getBoundingClientRect();
  const set = v.querySelector(':scope > .omod__set');
  const sr = modInk(set);
  const inside = (p) => { const pr = p.getBoundingClientRect();
    return pr.left >= vr.left - 0.5 && pr.right <= vr.right + 0.5 && pr.top >= vr.top - 0.5 && pr.bottom <= vr.bottom + 1; };
  return { form: v.className, set: set.textContent, title: v.title, drawn: v.getClientRects().length > 0, setBottom: sr.bottom,
    setWhole: sr.left >= vr.left - 0.5 && sr.right <= vr.right + 0.5 && sr.top >= vr.top - 0.5 && sr.bottom <= vr.bottom + 1,
    lines: Math.round(vr.height / parseFloat(getComputedStyle(v).lineHeight)),
    rungs: Array.from(v.querySelectorAll(':scope > .omod__rung')).map((r) => {
      const rr = r.getBoundingClientRect();
      const tags = Array.from(r.querySelectorAll('.omod__fire'));
      return { text: r.textContent, tags: tags.length,
               tagLook: tags.map((t) => { const s = getComputedStyle(t); return [s.textTransform, s.borderTopStyle, s.borderTopWidth, s.fontSize]; }),
               on: rr.top < vr.bottom - 1, whole: rr.right <= vr.right + 0.5 && rr.bottom <= vr.bottom + 1 && rr.left >= vr.left - 0.5,
               below: rr.top >= vr.bottom - 0.5, top: rr.top, bottom: rr.bottom,
               piecesWhole: Array.from(r.querySelectorAll('.bq, .omod__pair, .omod__fire, .omod__x')).every(inside) };
    }) };
};
"""

# Each card as drawn: its name, half or full, its kinds of line, and the MODULES line: its level, label,
# where it stands (the column it is in, what comes before and after), and its value.
READ = r"""
(() => {
  %s
  return Array.from(document.querySelectorAll('#view-host .ore')).map((c) => {
    const f = c.querySelector('.ofact[data-group="modules"]');
    const col = f ? f.parentNode : null;
    const sib = (n) => (n ? (n.dataset.group || n.className) : null);
    return { name: (c.querySelector('.ore__name') || {}).textContent || null, half: c.classList.contains('ore--half'),
      kinds: Array.from(c.querySelectorAll('[data-group]')).map((n) => [n.dataset.group, n.classList.contains('is-cut'), +n.dataset.cut]),
      omods: c.querySelectorAll('.omod, .omod__across, [data-group="modules"]').length,
      dl: Array.from((c.querySelector('.ofacts') || { children: [] }).children).map((n) => n.className),
      mod: f ? { cut: f.classList.contains('is-cut'), level: +f.dataset.cut, label: f.querySelector('dt').textContent,
                 cls: f.className, col: col.className, colPrev: sib(col.previousElementSibling), colNext: sib(col.nextElementSibling),
                 prev: sib(f.previousElementSibling), next: sib(f.nextElementSibling), inDl: col.parentNode.tagName,
                 v: modValueRead(f.querySelector('dd > .omod__v')) } : null };
  });
})()
""" % VALUE

# What a frame shows, measured: per card its kinds drawn, the name whole, the MODULES value (set whole, the
# rungs on the line a leading part of them, each whole), text under 18 px outside the controls block (text
# a box clips out of sight is not drawn), the view's overflow, the controls' step.
MEASURE = r"""
(() => {
  %s
  const out = { cards: [], small: [], over: false, step: null };
  const v = document.getElementById('view');
  out.over = v.scrollHeight > v.clientHeight + 1;
  const ctl = document.querySelector('#view-host [data-key="ctl"]');
  out.step = ctl ? (ctl.classList.contains('is-cut') ? 'off' : ctl.dataset.step || 'full') : null;
  for (const c of document.querySelectorAll('#view-host .ore')) {
    const cr = c.getBoundingClientRect();
    const name = c.querySelector('.ore__name');
    const card = { drawn: c.getClientRects().length > 0, kinds: {}, mod: null,
                   nameWhole: !!name && name.scrollWidth <= name.clientWidth + 1 && name.scrollHeight <= name.clientHeight + 1 };
    for (const n of c.querySelectorAll('[data-group]')) card.kinds[n.dataset.group] = !n.classList.contains('is-cut');
    const mv = c.querySelector('.ofact[data-group="modules"]:not(.is-cut) .omod__v');
    if (mv && mv.getClientRects().length) {
      const r = mv.getBoundingClientRect();
      card.mod = Object.assign(modValueRead(mv), { inCard: r.left >= cr.left - 0.5 && r.right <= cr.right + 0.5 });
    }
    out.cards.push(card);
  }
  for (const e of document.querySelectorAll('#view-host *')) {
    if (!e.getClientRects().length || e.closest('[data-key="ctl"]') || e.closest('svg')) continue;
    const box = e.closest('.omod__v');
    if (box && e !== box && e.getBoundingClientRect().top >= box.getBoundingClientRect().bottom - 0.5) continue;
    const own = Array.from(e.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim());
    const fs = parseFloat(getComputedStyle(e).fontSize);
    if (own && fs < 17.5) out.small.push(e.className + ' ' + fs + 'px: ' + e.textContent.trim().slice(0, 30));
  }
  return out;
})()
""" % VALUE


@browser_gate.real_browser
class ModulesInTheBrowser(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.scene = PB.Scene("run_a.log", until=PB.SCAN_UNTIL, plan=PB.PICK_NO_PLAN,
                             settings=dict(PB.CONTROLS_SHOWN, keepalive_seconds=2))   # the controls drawn (T673)
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = PB.Edge(PB.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(PB.EDIT, PB.PICKER_HOOK))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__pk", 20):
            raise AssertionError("the page drew nothing")
        cat = json.loads(urllib.request.urlopen(cls.scene.url + "api/catalog", timeout=30).read())
        # ship ores with spots to open and a module block of their own, in the catalog's order
        cls.ores = [r["ore"] for r in cat["ores"] if r.get("pickable") is True and r.get("mode") == "Ship"
                    and isinstance(r.get("best_spots"), dict) and len((r["best_spots"].get("") or {}).get("spots") or []) == 3
                    and isinstance(r.get("modules"), dict) and r["modules"].get("mode") == "ship"]
        if len(cls.ores) < 5:
            raise AssertionError("the catalog has fewer than five ship ores with spots and modules: %s" % cls.ores)
        cls.catalog = {r["ore"]: r for r in cat["ores"]}
        cls.n = 0
        cls.kept = []

    @classmethod
    def tearDownClass(cls):
        if cls.kept:
            print("\nkinds kept per frame (picks, frame: kinds drawn, rungs on the line; the controls' step):")
            for line in cls.kept:
                print("  " + line)

    def setUp(self):
        # the message as the page draws it (after the test's edit) is kept as window.__raw
        self.page.js("window.__more = (p) => { const q = window.__ed ? window.__ed(p) : p; window.__raw = JSON.parse(JSON.stringify(q));"
                     " return q; }; window.__ed = null; window.__pk.catEdit = null")
        self.frame(*FRAMES[3][1:])

    # --- helpers
    def post(self, path, body):
        a = self.page.js("window.scdash.post(%s, %s)" % (json.dumps(path), json.dumps(body)))
        self.assertTrue(a and a.get("ok"), "%s: %s" % (path, a))
        return a

    def redraw(self):
        a = self.post("/api/timers/add", {"label": "Redraw", "minutes": 30})
        self.post("/api/timers/remove", {"id": a["timer"]["id"]})

    def show(self, ores, blocks=None, edit=""):
        """Mining with `ores` picked, each card's `modules` set to `blocks[i]` (a block, None for a null,
        or "older" for no key) when given, and the message passed through `edit` (JavaScript on the message
        `p`) before the page draws it. The model's `ores_line` carries a mark, set only on a message whose
        cards are these picks, so the wait is for this drawing."""
        type(self).n += 1
        mark = "T552 drawing %d" % self.n
        if blocks is not None:
            edit = ("const B = %s; p.board.model.ores.forEach((o, i) => { const b = B[i %% B.length];"
                    " if (b === 'older') delete o.modules; else o.modules = b; });" % json.dumps(blocks)) + edit
        self.page.js("window.__ed = (p) => { const m = p.board && p.board.model;"
                     " if (m && m.ores_from === 'picks' && Array.isArray(m.ores) && JSON.stringify(m.ores.map((o) => o.name)) === %s) {"
                     " m.ores_line = %s; %s } return p; }" % (json.dumps(json.dumps(ores, separators=(",", ":"))), json.dumps(mark), edit))
        self.post("/api/view", {"view": "mining"})
        self.post("/api/picks/ores", {"ores": [{"ore": o, "min_quality": None} for o in ores]})
        self.redraw()
        self.assertTrue(self.page.wait("(() => { const e = document.querySelector('#view-host .ores__from');"
                                       " return !!e && e.textContent === %s; })()" % json.dumps(mark), 15),
                        "the drawing %r did not come" % mark)
        time.sleep(0.3)
        return self.page.js("window.__raw.board.model"), self.page.js(READ)

    def frame(self, w, h, term):
        self.page.size(w, h)
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.4)                                # the fit runs on the region's ResizeObserver

    def snap(self, name):
        """A capture of the page as it stands, when T552_CAPTURES names a folder."""
        shots = os.environ.get("T552_CAPTURES")
        if not shots:
            return
        import base64
        data = self.page.call("Page.captureScreenshot", {"format": "png"})["data"]
        Path(shots).mkdir(parents=True, exist_ok=True)
        (Path(shots) / (name + ".png")).write_bytes(base64.b64decode(data))

    def check_value(self, v, m, where, form="ladder"):
        w = want(m, form)
        self.assertEqual(v["form"], "omod__v omod__v--" + form, "%s: the form" % where)
        self.assertEqual(v["set"], w["set"], "%s: the set" % where)
        self.assertEqual([(r["text"], r["tags"]) for r in v["rungs"]], w["rungs"], "%s: the rungs" % where)
        self.assertEqual(v["title"], w["title"], "%s: the title" % where)

    def check_ladder(self, v, where):
        """A ladder as drawn: the set whole; every rung in sight and whole, each on a line of its own below
        the one before it (the first below the set), no name, tag or figure cut or past the value's box."""
        self.assertTrue(v["setWhole"], "%s: the set cut" % where)
        rs = v["rungs"]
        self.assertTrue(all(x["on"] and x["whole"] for x in rs), "%s: a rung out of sight or cut" % where)
        self.assertTrue(all(x["piecesWhole"] for x in rs), "%s: a name, tag or figure cut or past its box" % where)
        for i, x in enumerate(rs):
            self.assertGreaterEqual(x["top"], (rs[i - 1]["bottom"] if i else v["setBottom"]) - 0.5,
                                    "%s: rung %d is not on a line of its own" % (where, i + 1))

    # --- the cards
    def test_1_one_pick_draws_the_ladder_under_sell(self):
        # the model's own block, then the design's two-rung block, in the user's frame (portrait, the
        # terminal on), where one pick draws the ladder (test_11 prints where else it shows)
        self.frame(*FRAMES[0][1:])
        for name, blocks in (("the model's", None), ("two rungs", [GOLD])):
            with self.subTest(name):
                m, cards = self.show(self.ores[:1], blocks)
                o, c = m["ores"][0], cards[0]
                self.assertEqual(len(cards), 1)
                self.assertFalse(c["half"])
                if blocks is None:
                    self.assertEqual(o["modules"], self.catalog[o["name"]]["modules"], "the card's block is the catalog's")
                mod = c["mod"]
                self.assertIsNotNone(mod, "no MODULES line")
                self.assertEqual((mod["label"], mod["level"], mod["cls"]), ("Modules", LEVEL["modules"], "ofact omod"))
                self.assertEqual((mod["col"], mod["colPrev"], mod["colNext"]), ("ofacts__col", None, "ofacts__col"),
                                 "in the first column, beside the second")
                self.assertEqual((mod["prev"], mod["next"]), ("sell", None), "under SELL, the column's last line")
                self.assertEqual(mod["inDl"], "DL")
                self.assertEqual([x.replace(" is-cut", "") for x in c["dl"]], ["ofacts__col", "ofacts__col", "bsl"])
                self.assertEqual([k for k, _, _ in c["kinds"]].count("modules"), 1)
                self.check_value(mod["v"], o["modules"], name)
                self.assertFalse(mod["cut"], "%s: one pick, P-on: the line is drawn" % name)
                self.check_ladder(mod["v"], name)
                self.assertEqual(mod["v"]["lines"], 1 + len(mod["v"]["rungs"]), "the set on its line, each rung on one of its own")
                if blocks:
                    self.assertEqual(len(mod["v"]["rungs"]), 2)

    def narrow(self, sel):
        """The value at `sel` made narrower, a pixel step at a time, from its own width to its widest piece
        that never wraps (the set, a name, a tag or a figure): [width, the value as read] at each step."""
        return self.page.js("(() => {" + VALUE + r"""
          return (() => {
            const v = document.querySelector(%s);
            const full = Math.ceil(v.getBoundingClientRect().width);
            const least = Math.max(...Array.from(v.querySelectorAll('.omod__set, .omod__pair, .omod__fire, .omod__x'))
                                   .map((p) => Math.ceil(modInk(p).width)));
            const out = [];
            for (let w = full; w >= least; w -= 2) { v.style.width = w + 'px'; out.push([w, modValueRead(v)]); }
            v.style.width = '';
            return out;
          })(); })()""" % json.dumps(sel))

    def narrow_line(self, sel, name):
        """The line form narrowed (the open row's): the rungs on the line are always a leading part of them,
        each whole; the next rung goes below, out of sight; the set stays whole and first; one line high; and
        every count, two, one and none, is met on the way down."""
        seen = set()
        for w, v in self.narrow(sel):
            on = [x["on"] for x in v["rungs"]]
            k = on.count(True)
            seen.add(k)
            self.assertEqual(on, [True] * k + [False] * (len(on) - k), "%s at %d px: the rungs on the line lead" % (name, w))
            self.assertTrue(all(x["whole"] for x in v["rungs"] if x["on"]), "%s at %d px: a rung on the line is cut" % (name, w))
            self.assertTrue(all(x["below"] for x in v["rungs"] if not x["on"]), "%s at %d px: a rung half in sight" % (name, w))
            self.assertTrue(v["setWhole"], "%s at %d px: the set cut" % (name, w))
            self.assertEqual(v["lines"], 1, "%s at %d px: the line grew" % (name, w))
        self.assertEqual(seen, {0, 1, 2}, "%s: every count of rungs met" % name)

    def test_2_the_ladder_wraps_between_words_and_keeps_every_rung(self):
        """The ladder made narrower, a pixel step at a time, from the column's width to its widest piece:
        every rung stays in sight, whole and on a line of its own below the one before; no name, tag or
        figure is cut or painted past the value's box; the set stays whole and first; and on the way down a
        rung wraps onto a second line (as in a two-card row's first column of the design). In P-on, where one
        pick draws the ladder."""
        self.frame(*FRAMES[0][1:])
        for name, block in (("two rungs", GOLD), ("longest names", LONG)):
            with self.subTest(name):
                self.show(self.ores[:1], [block])
                r = self.narrow('#view-host .ofact[data-group="modules"] .omod__v')
                self.assertGreater(len(r), 10, "%s: too few steps" % name)
                grew = False
                for w, v in r:
                    self.check_ladder(v, "%s at %d px" % (name, w))
                    self.assertEqual(len(v["rungs"]), 2, name)
                    grew = grew or v["lines"] > 3
                self.assertTrue(grew, "%s: no rung wrapped on the way down" % name)

    def test_3_a_fired_module_carries_the_fired_tag(self):
        m, cards = self.show(self.ores[:3], [GOLD, COPPER, LONG])
        for o, c in zip(m["ores"], cards):
            self.check_value(c["mod"]["v"], o["modules"], o["name"])
        gold, copper, long_ = (c["mod"]["v"]["rungs"] for c in cards)
        self.assertEqual([x["tags"] for x in gold], [0, 1], "always on: no tag; a twin pair both fired: one tag")
        self.assertEqual(gold[1]["text"], "then Surge + Surge Fired ×2.5", "the tag after the pair")
        self.assertEqual(copper[0]["text"], "if impossible Rieger-C3 + Surge Fired ×1.2", "the tag after the fired name only")
        self.assertEqual(long_[1]["text"], "then Stampede + Stampede Fired ×10.6")
        for x in gold[1:] + copper:
            self.assertEqual(x["tagLook"], [["uppercase", "solid", "1px", "18px"]], "the label type in a 1 px box")

    def test_4_half_cards_show_the_default_pair_only(self):
        m, cards = self.show(self.ores[:4], [GOLD, QUAN, IRON, COPPER])
        self.assertTrue(all(c["half"] for c in cards), "four picks: half cards")
        for o, c in zip(m["ores"], cards):
            mod = c["mod"]
            self.assertIsNotNone(mod, o["name"])
            self.check_value(mod["v"], o["modules"], o["name"], form="set")
            self.assertEqual(want(o["modules"])["title"], mod["v"]["title"], "the rungs in the title")
            self.assertEqual(mod["v"]["rungs"], [], "no rung drawn on a half card")
            self.assertEqual(mod["col"], "ofacts__col", "in the one column")
            self.assertEqual(mod["prev"], "best", "after BEST")
            self.assertEqual(mod["colNext"], "ofacts__col", "before CRAFTS' column")
            self.assertEqual(mod["level"], LEVEL["modules"])
            self.assertNotIn("omod__across", " ".join(c["dl"]))

    def test_5_hand_roc_unknown_mass_and_no_rung(self):
        blocks = [HANDB, ROC, None, BERYL, TIN, {"mode": "ship", "setup": None}]
        m, cards = self.show(self.ores[:3], blocks[:3])
        m2, cards2 = self.show(self.ores[3:6], blocks[3:])
        for o, c in zip(m["ores"] + m2["ores"], cards + cards2):
            self.assertIsNotNone(c["mod"], o["name"])
            self.check_value(c["mod"]["v"], o["modules"], o["name"])
        sets = [c["mod"]["v"]["set"] for c in cards + cards2]
        self.assertEqual(sets, ["None mined by hand", "None mined with a ROC", "?", "Rieger-C3 + Rieger-C3 to 8,800 mass",
                                "Rieger-C3 + Rieger-C3", "?"])
        self.assertEqual(cards[2]["mod"]["v"]["title"], UNKNOWN, "unknown: the reason in the title, never the default pair")
        self.assertEqual(cards2[1]["mod"]["v"]["rungs"], [], "no rung: the set alone, no 'if impossible'")

    def test_6_the_hover_text(self):
        m, cards = self.show(self.ores[:3], [GOLD, QUAN, IRON])
        titles = [c["mod"]["v"]["title"] for c in cards]
        self.assertEqual(titles[0], "Fit Rieger-C3 + Rieger-C3. If a rock reads impossible: Overrun + Overrun (always on) breaks a rock"
                                    " 1.4 times as heavy; then Surge + Surge, fired, breaks a rock 2.5 times as heavy, against two Rieger-C3.")
        self.assertEqual(titles[1], "Fit Rieger-C3 + Rieger-C3. If a rock reads impossible: Overrun + Overrun (always on) breaks a rock"
                                    " 7.0 times as heavy; then Surge + Surge, fired, breaks a rock 10.5 times as heavy, against two Rieger-C3."
                                    " A Sabir on the rock: 12 times.")
        self.assertEqual(titles[2], "Fit Rieger-C3 + Rieger-C3. If a rock reads impossible: Surge + Surge, fired, breaks a rock 1.4 times"
                                    " as heavy, against two Rieger-C3.")
        line = self.page.js("Array.from(document.querySelectorAll('#view-host .omod__v')).map((v) => v.textContent).join(' | ')")
        self.assertNotIn("Sabir", line, "the gadget is in the title only")
        _, cards = self.show(self.ores[:1], [{"mode": "ship", "setup": [R, "Surge"], "reach": None, "gadget": None,
                                              "harder": [{"modules": ["Surge", "Surge"], "ratio": 3, "fire": ["Surge"]}]}])
        self.assertEqual(cards[0]["mod"]["v"]["title"], "Fit Rieger-C3 + Surge. If a rock reads impossible: Surge + Surge (Surge fired)"
                                                       " breaks a rock 3.0 times as heavy, against Rieger-C3 + Surge.")
        _, cards = self.show(self.ores[:1], [IRON_19])            # the user's ladder: the spare Rieger-C3 is the first rung
        v = cards[0]["mod"]["v"]
        self.assertEqual((v["set"], [x["text"] for x in v["rungs"]]),
                         ("Rieger-C3 + Focus III", ["if impossible Rieger-C3 + Rieger-C3 ×1.3", "then Surge + Surge Fired ×1.9"]))
        self.assertEqual(v["title"], "Fit Rieger-C3 + Focus III. If a rock reads impossible: Rieger-C3 + Rieger-C3 (always on) breaks"
                                     " a rock 1.3 times as heavy; then Surge + Surge, fired, breaks a rock 1.9 times as heavy,"
                                     " against Rieger-C3 + Focus III.")

    def test_5b_the_ground_vehicle_and_the_last_resort(self):
        """W2 (T657 plan 5.5, stage W; the user's yes to Q3, Dec 12): a vehicle ore's line names the ATLS GEO, a hand
        ore's title names the hand tool, then the GEO at reduced power; an older block keeps "a ROC"; the name is the
        block's, never the page's. The gadget's `with` words the last resort (PG-28); the line never shows the Sabir."""
        m, cards = self.show(self.ores[:3], [GEO, HAND_T, CARINITE])
        for o, c in zip(m["ores"], cards):
            self.check_value(c["mod"]["v"], o["modules"], o["name"])
        self.assertEqual([c["mod"]["v"]["set"] for c in cards], ["None mined with the ATLS GEO", "None mined by hand", "None mined by hand"])
        self.assertEqual([c["mod"]["v"]["title"] for c in cards], [GEO_TITLE, HAND_GEO, HAND_GEO])
        m, cards = self.show(self.ores[:2], [ROC, HANDB])
        self.assertEqual([(c["mod"]["v"]["set"], c["mod"]["v"]["title"]) for c in cards],
                         [("None mined with a ROC", VEHICLE), ("None mined by hand", HAND)], "an older block, no tool")
        other = dict(GEO, tool="Greycat ROC")
        _, cards = self.show(self.ores[:2], [other, dict(HAND_T, tool="Greycat ROC")])
        self.assertEqual([(c["mod"]["v"]["set"], c["mod"]["v"]["title"]) for c in cards],
                         [("None mined with the Greycat ROC", "Mined with the Greycat ROC, not with the ship laser: no module applies"),
                          ("None mined by hand", "Mined by hand (the Multi-Tool with the OreBit), or with the Greycat ROC at reduced"
                                                 " power: no module applies")], "the block's name, not the page's")
        m, cards = self.show(self.ores[:1], [LIND])
        self.check_value(cards[0]["mod"]["v"], m["ores"][0]["modules"], m["ores"][0]["name"])
        self.assertEqual(cards[0]["mod"]["v"]["title"], "Fit Overrun + Overrun. If a rock reads impossible: Surge + Surge, fired, breaks a"
                                                        " rock 1.7 times as heavy, against two Overrun. Last resort: a Sabir on the rock,"
                                                        " with Surge + Surge fired, breaks a rock 2.9 times as heavy.")
        line = self.page.js("Array.from(document.querySelectorAll('#view-host .omod__v')).map((v) => v.textContent).join(' | ')")
        self.assertNotIn("Sabir", line, "the gadget is in the title only")
        # a vehicle ore picked through the service: the model's own block (the committed mining.json), in the user's frame
        geo = sorted(o for o, r in self.catalog.items() if r.get("pickable") is True and isinstance(r.get("modules"), dict)
                     and r["modules"].get("mode") == "vehicle")
        self.assertTrue(geo, "the catalog has no vehicle ore")
        m, cards = self.show(geo[:1])
        self.assertEqual(m["ores"][0]["modules"], GEO, "the model's own block for %s" % geo[0])
        self.assertEqual((cards[0]["mod"]["label"], cards[0]["mod"]["v"]["set"]), ("Modules", "None mined with the ATLS GEO"))
        self.frame(*FRAMES[0][1:])
        self.assertTrue(self.page.js(MEASURE)["cards"][0]["kinds"].get("modules"), "drawn in the user's frame (P-on)")
        self.snap("vehicle-ore_P-on")
        self.frame(*FRAMES[3][1:])
        always = dict(LIND, harder=[{"modules": ["Surge", "Surge"], "ratio": 1.66, "fire": None}])
        _, cards = self.show(self.ores[:1], [always])
        self.assertTrue(cards[0]["mod"]["v"]["title"].endswith(" Last resort: a Sabir on the rock, with Surge + Surge, breaks a rock"
                                                              " 2.9 times as heavy."), "an always-on set is not fired")

    def test_7b_the_vehicle_words_move_no_frame(self):
        """W2: "None mined with the ATLS GEO" (7 characters longer than "None mined with a ROC") changes no measured frame:
        in each frame, with one to four picks, the kinds drawn, each card's MODULES line (its form, lines, the set whole
        and inside its card), the text sizes, the view's overflow and the controls' step are what they are with the
        older words; and the open row of the ore table holds the line on one line. If this fails, the words are a
        Designer's (brief W): report the frame, do not shorten them."""
        def measure(r):
            return {"kinds": [sorted(k for k, on in c["kinds"].items() if on) for c in r["cards"] if c["drawn"]],
                    "mods": [(c["mod"]["form"], c["mod"]["lines"], c["mod"]["setWhole"], c["mod"]["inCard"]) if c["mod"] else None
                             for c in r["cards"] if c["drawn"]],
                    "small": r["small"], "over": r["over"], "step": r["step"]}
        for picks in (1, 2, 3, 4):
            seen = {}
            for words, block in (("ROC", ROC), ("GEO", GEO)):
                self.show(self.ores[:picks], [block])
                for name, w, h, term in FRAMES:
                    self.frame(w, h, term)
                    seen[(words, name)] = measure(self.page.js(MEASURE))
            for name, _, _, _ in FRAMES:
                with self.subTest(picks=picks, frame=name):
                    self.assertEqual(seen[("GEO", name)], seen[("ROC", name)], "%d picks, %s: the frame moved" % (picks, name))
                    type(self).kept.append("W2 %d, %-5s: modules lines %s (ROC %s)" % (
                        picks, name, [x[1] if x else None for x in seen[("GEO", name)]["mods"]],
                        [x[1] if x else None for x in seen[("ROC", name)]["mods"]]))
        # the ore table's open row: the line on one line, the set whole, in landscape and in the user's portrait frame
        row = self.ores[3]
        rows = {}
        for words, block in (("ROC", ROC), ("GEO", GEO)):
            rev = json.dumps("T668 " + words)          # a catalog of its own revision, so the page fetches it again
            self.show(self.ores[:1], [IRON], "if (p.board.picks) p.board.picks.catalog_rev = %s;" % rev)
            self.page.js("window.__pk.catEdit = (a) => { for (const r of a.ores) if (r.ore === %s) r.modules = %s; a.rev = %s; return a; }"
                         % (json.dumps(row), json.dumps(block), rev))
            try:
                self.open_table()
                self.click_name(row)
                for name, w, h, term in (FRAMES[3], FRAMES[0]):
                    self.frame(w, h, term)
                    time.sleep(0.3)
                    v = self.rows()["mods"][0]["v"]
                    rows[(words, name)] = (v["set"], v["lines"], v["setWhole"])
                self.click_name(row)
            finally:
                self.page.js("window.__pk.catEdit = null")
                self.close_table()
                self.frame(*FRAMES[3][1:])
        for name in ("L-off", "P-on"):
            self.assertEqual(rows[("GEO", name)], ("None mined with the ATLS GEO", 1, True), "the open row, %s" % name)
            self.assertEqual(rows[("ROC", name)], ("None mined with a ROC", 1, True), "the open row, %s (before)" % name)

    def test_6b_a_laser_of_one_slot(self):
        """DECISIONS PG-24 (a laser of one slot, as the Prospector's Hofstede-S1 was): a set of one name draws as a pair does,
        without the " + ", and its fired rung carries the tag after the name."""
        one = {"mode": "ship", "setup": [R], "reach": None, "gadget": None,
               "harder": [{"modules": ["Surge"], "ratio": 1.32, "fire": ["Surge"]}]}
        m, cards = self.show(self.ores[:1], [one])
        v = cards[0]["mod"]["v"]
        self.check_value(v, m["ores"][0]["modules"], m["ores"][0]["name"])
        self.assertEqual(v["set"], "Rieger-C3")
        self.assertEqual([(x["text"], x["tags"]) for x in v["rungs"]], [("if impossible Surge Fired ×1.3", 1)])
        self.assertEqual(v["title"], "Fit Rieger-C3. If a rock reads impossible: Surge, fired, breaks a rock 1.3 times as"
                                     " heavy, against Rieger-C3.")

    def test_7_the_frames_give_way_in_order(self):
        """In each frame, with one to four picks: a kind of line is drawn on every card or on none, and the
        kinds drawn are a leading part of the order of keeping (SELL, CRAFTS, the list or BEST, MODULES,
        QUALITY, MOST); the card's name is whole; the MODULES value's set whole and inside the card; on a
        full card the ladder with every rung in sight, whole and on a line of its own, on a half card the set
        alone, one line high; no text under 18 px outside the controls block; the view does not scroll."""
        blocks = [GOLD, QUAN, IRON, COPPER]
        for picks in (1, 2, 3, 4):
            self.show(self.ores[:picks], blocks)
            for name, w, h, term in FRAMES:
                self.frame(w, h, term)
                r = self.page.js(MEASURE)
                where = "%d picks, %s" % (picks, name)
                drawn = [c for c in r["cards"] if c["drawn"]]
                kinds = sorted({k for c in drawn for k in c["kinds"]}, key=lambda k: LEVEL[k])
                for k in kinds:
                    self.assertEqual(len({c["kinds"].get(k) for c in drawn if k in c["kinds"]}), 1, "%s: %s on some cards only" % (where, k))
                on = [k for k in kinds if any(c["kinds"].get(k) for c in drawn)]
                for k in on:
                    lower = [x for x in kinds if LEVEL[x] < LEVEL[k]]
                    self.assertTrue(all(x in on for x in lower), "%s: %s drawn while %s gave way" % (where, k, [x for x in lower if x not in on]))
                rungs = []
                for c in drawn:
                    self.assertTrue(c["nameWhole"], "%s: a card's name is cut" % where)
                    if c["mod"]:
                        mv = c["mod"]
                        self.assertTrue(mv["setWhole"] and mv["inCard"], "%s: the set cut or past its card" % where)
                        if mv["form"].endswith("--set"):
                            self.assertEqual((mv["lines"], mv["rungs"]), (1, []), "%s: a half card's set alone, one line" % where)
                        else:
                            self.assertEqual(mv["form"], "omod__v omod__v--ladder", where)
                            self.check_ladder(mv, where)
                        flags = [x["on"] for x in mv["rungs"]]
                        rungs.append("%d/%d" % (flags.count(True), len(flags)))
                self.assertEqual(r["small"], [], "%s: text under 18 px" % where)
                self.assertFalse(r["over"], "%s: the view scrolls" % where)
                type(self).kept.append("%d, %-5s: %s%s; ctl %s" % (picks, name, " ".join(on) or "none",
                                                                   " (rungs %s)" % ",".join(rungs) if rungs else "", r["step"]))
                self.snap("mining%d_%s" % (picks, name))
                if picks == 1 and name == "P-on":
                    # the user's own frame (portrait, the terminal on): the line with both rungs (the design's fit table)
                    self.assertIn("modules", on, "one pick, P-on: the line gave way")
                    self.assertEqual(rungs, ["2/2"], "one pick, P-on: both rungs")

    # --- the ore table
    def open_table(self):
        self.page.click("#view-host .act__tools .pbtn--sm")
        self.assertTrue(self.page.wait("!document.getElementById('layer').hidden && !!document.querySelector('#layer .otab__rows .orow')", 15),
                        "the ore table did not open")
        time.sleep(PB.SETTLE)

    def close_table(self):
        self.page.click("#layer .otab__bar > .pbtn--quiet")
        time.sleep(PB.SETTLE)

    def click_name(self, ore):
        sel = '#layer .orow[data-id="%s"] .orow__ore' % ore
        self.page.js("document.querySelector(%s).scrollIntoView({block: 'center'})" % json.dumps(sel))
        time.sleep(0.2)
        self.page.click(sel)
        time.sleep(PB.SETTLE)

    def rows(self):
        return self.page.js(r"""(() => { %s
          return { open: Array.from(document.querySelectorAll('#layer .orow--open')).map((r) => r.dataset.id),
            mods: Array.from(document.querySelectorAll('#layer .orow > .omod')).map((l) => ({ id: l.parentNode.dataset.id,
              label: l.querySelector(':scope > .omod__k').textContent, labelCls: l.querySelector(':scope > .omod__k').className,
              after: l.previousElementSibling ? l.previousElementSibling.className : null,
              before: l.nextElementSibling ? l.nextElementSibling.className : null,
              v: modValueRead(l.querySelector(':scope > .omod__v')) })),
            any: document.querySelectorAll('#layer .omod').length }; })()""" % VALUE)

    def test_8_the_picker_open_row(self):
        picked = self.ores[0]
        self.show([picked], [COPPER], "if (p.board.picks) { p.board.picks.catalog_rev = 'T552 rows';"
                  " for (const x of p.board.picks.ores || []) x.modules = %s; }" % json.dumps(GOLD))
        self.page.js("window.__pk.catEdit = (a) => { for (const r of a.ores) if (r.ore === %s) r.modules = %s; a.rev = 'T552 rows'; return a; }"
                     % (json.dumps(self.ores[3]), json.dumps(LONG)))
        try:
            self.open_table()
            t = self.rows()
            self.assertEqual((t["open"], t["mods"], t["any"]), ([], [], 0), "no line while no row is open")
            a, b = self.ores[3], self.ores[4]
            self.click_name(a)
            t = self.rows()
            self.assertEqual([x["id"] for x in t["mods"]], [a])
            line = t["mods"][0]
            self.assertEqual((line["label"], line["labelCls"]), ("Modules", "cap omod__k"), "the label in the list head's type")
            self.assertEqual(line["after"], "bsl", "under the spot list")
            self.check_value(line["v"], LONG, "the row's block", form="line")
            self.assertTrue(all(x["on"] and x["whole"] for x in line["v"]["rungs"]), "the open row holds both rungs (landscape)")
            self.narrow_line("#layer .orow > .omod > .omod__v", "the open row, longest names")
            self.snap("table-open_L-off")
            self.click_name(b)
            t = self.rows()
            self.assertEqual([x["id"] for x in t["mods"]], [b], "one row open at a time")
            self.check_value(t["mods"][0]["v"], self.catalog[b]["modules"], "the model's own block", form="line")
            self.click_name(b)
            self.assertEqual(self.rows()["any"], 0, "a second click closes it")
            # a picked ore draws its own block (the pick's, not the row's), above its LOWEST choice
            self.click_name(picked)
            t = self.rows()
            self.check_value(t["mods"][0]["v"], GOLD, "a picked ore's own block", form="line")
            self.narrow_line("#layer .orow > .omod > .omod__v", "the open row, two rungs")
            self.assertEqual((t["mods"][0]["after"], t["mods"][0]["before"]), ("bsl", "orow__q"), "between the list and LOWEST")
            self.page.size(1080, 1920)
            self.page.js("document.documentElement.dataset.terminal = 'on'")
            time.sleep(0.5)
            t = self.rows()
            self.assertTrue(all(x["on"] and x["whole"] for x in t["mods"][0]["v"]["rungs"]), "the open row holds both rungs (P-on)")
            self.snap("table-picked-open_P-on")
            self.click_name(picked)
        finally:
            self.page.js("window.__pk.catEdit = null")
            self.close_table()

    def test_9_an_older_payload_is_drawn_as_before(self):
        """No `modules` key (a model from before T544): no MODULES line on any card or open row, and each
        card's facts the same nodes as a drawing with a block, the line's own nodes taken out."""
        for picks in (2, 4):
            with self.subTest(picks=picks):
                strip = ("(() => Array.from(document.querySelectorAll('#view-host .ore .ofacts')).map((d) => {"
                         " const c = d.cloneNode(true); c.querySelectorAll('.omod').forEach((n) => n.remove());"
                         " c.querySelectorAll('.is-cut').forEach((n) => n.classList.remove('is-cut'));"
                         " return c.outerHTML; }))()")
                ncols = ("Array.from(document.querySelectorAll('#view-host .ore .ofacts')).map((d) =>"
                         " getComputedStyle(d).gridTemplateColumns.split(' ').length)")
                self.show(self.ores[:picks], [GOLD])
                withb, colsb = self.page.js(strip), self.page.js(ncols)
                _, cards = self.show(self.ores[:picks], ["older"])
                self.assertEqual([c["omods"] for c in cards], [0] * picks, "no MODULES node")
                self.assertNotIn("modules", [k for c in cards for k, _, _ in c["kinds"]])
                self.assertEqual(self.page.js(strip), withb, "the facts are the nodes they were")
                self.assertEqual(self.page.js(ncols), colsb, "the grid's columns as they were")
        # the ore table: the list as before, LOWEST right under it, no line
        self.show(self.ores[:1], ["older"], "if (p.board.picks) { p.board.picks.catalog_rev = 'T552 older';"
                  " for (const x of p.board.picks.ores || []) delete x.modules; }")
        self.page.js("window.__pk.catEdit = (a) => { for (const r of a.ores) delete r.modules; a.rev = 'T552 older'; return a; }")
        try:
            self.open_table()
            self.click_name(self.ores[0])
            t = self.rows()
            self.assertTrue(self.page.wait("!document.querySelector('#layer .omod')", 10), "a MODULES line from an older payload")
            t = self.rows()
            self.assertEqual((t["open"], t["any"]), ([self.ores[0]], 0))
            nxt = self.page.js("(() => { const l = document.querySelector('#layer .orow--open > .bsl');"
                               " return l && l.nextElementSibling ? l.nextElementSibling.className : null; })()")
            self.assertEqual(nxt, "orow__q", "LOWEST right under the list, as before")
            self.click_name(self.ores[0])
        finally:
            self.page.js("window.__pk.catEdit = null")
            self.close_table()

    def test_10_with_no_sell_the_first_column_holds_modules_alone(self):
        """With no SELL the first column holds MODULES alone, beside the second column; when the line gives
        way the card keeps the grid it has without the `modules` key (one column, the second column's lines
        at its full width). With no second column (no crafts) the card is one column, SELL then MODULES."""
        cols = ("(() => { const d = document.querySelector('#view-host .ore .ofacts');"
                " return { cols: Array.from(d.querySelectorAll(':scope > .ofacts__col')).map((c) =>"
                " Array.from(c.children).map((n) => n.dataset.group)), n: getComputedStyle(d).gridTemplateColumns.split(' ').length,"
                " w: Array.from(d.querySelectorAll(':scope > .ofacts__col')).map((c) => c.getBoundingClientRect().width).pop() }; })()")
        no_sell = "for (const o of p.board.model.ores) o.sell = null;"
        self.frame(*FRAMES[0][1:])                     # P-on: one pick draws the line
        self.show(self.ores[:1], ["older"], no_sell)
        older = self.page.js(cols)
        self.assertEqual((older["n"], len(older["cols"])), (1, 1), "without the key: one column, CRAFTS' %s" % older)
        self.show(self.ores[:1], [GOLD], no_sell)
        g = self.page.js(cols)
        self.assertEqual(g["cols"][0], ["modules"], "MODULES alone in the first column")
        self.assertEqual(g["cols"][1], older["cols"][0], "the second column as it was")
        self.assertEqual(g["n"], 2, "beside the second column")
        cut = self.page.js("(() => { const f = document.querySelector('#view-host .ofact[data-group=\"modules\"]');"
                           " f.classList.add('is-cut'); const r = %s; f.classList.remove('is-cut'); return r; })()" % cols)
        self.assertEqual(cut["n"], 1, "given way: the one-column grid it has without the key")
        self.assertAlmostEqual(cut["w"], older["w"], delta=1, msg="given way: the second column at its full width")
        self.show(self.ores[:1], [GOLD], "for (const o of p.board.model.ores) o.crafts = null;")
        g = self.page.js(cols)
        self.assertEqual((g["cols"], g["n"]), ([["sell", "modules"]], 1), "no crafts: one column, SELL then MODULES")

    def test_11_the_line_costs_nothing_in_any_frame(self):
        """In the four frames, with one pick and with two, with the model's own blocks and with the design's
        two-rung ones: the controls block's type is what it is without the `modules` key, and every other
        kind of card line drawn without the key is drawn with it, no more and no fewer (the design's B at 2.75:
        the ladder stands beside the second column and gives way before the spot list). Where the line itself
        shows is printed, not asserted."""
        variants = (("without", ["older"]), ("the model's", None), ("two rungs", [GOLD, QUAN]))
        for picks in (1, 2):
            seen = {}
            for vname, blocks in variants:
                self.show(self.ores[:picks], blocks)
                for name, w, h, term in FRAMES:
                    self.frame(w, h, term)
                    r = self.page.js(MEASURE)
                    drawn = [c for c in r["cards"] if c["drawn"]]
                    on = {k for c in drawn for k, v in c["kinds"].items() if v}
                    seen[vname, name] = (r["step"], on)
                    self.assertEqual(r["small"], [], "%d picks, %s, %s: text under 18 px" % (picks, name, vname))
                    self.assertFalse(r["over"], "%d picks, %s, %s: the view scrolls" % (picks, name, vname))
                    if vname == "the model's":
                        self.snap("cost%d_%s" % (picks, name))
            for name, *_ in FRAMES:
                base_step, base_on = seen["without", name]
                for vname, _ in variants[1:]:
                    step, on = seen[vname, name]
                    where = "%d picks, %s, %s" % (picks, name, vname)
                    self.assertEqual(step, base_step, "%s: the controls' type moved" % where)
                    self.assertEqual(on - {"modules"}, base_on, "%s: another card line moved" % where)
                    type(self).kept.append("cost %d, %-5s, %-11s: ctl %s as without; modules %s; spots %s"
                                           % (picks, name, vname, step, "drawn" if "modules" in on else "gave way",
                                              "drawn" if "spots" in on else "gave way"))


if __name__ == "__main__":
    unittest.main()
