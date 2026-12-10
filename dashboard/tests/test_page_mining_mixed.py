"""Mining's fit with one picked ore priced and one not (task T466), in headless Edge.

The case: while landing T368 (Dec 8), a Worker found that with two ores on the Mining view, Taranite
priced and Tungsten not, the tall shape (1080x1920, terminal off) dropped the seventh and eighth
controls while the cards kept a QUALITY line, where with both ores priced it kept all eight controls
and dropped the cards' QUALITY and MOST lines (`test_page_browser.ScanReadingsInTheBrowser`, two
targets). T466 measured it: the order then in force put a control past the sixth at level 7, right
after the controls' type steps (8) and before every card line (2.9 to 2.5), and PG-13 kept only the
controls *block* (2.15) past the card lines. With Tungsten unpriced its card has no SELL line, the
cards are shorter, and dropping MOST was enough once the text was at 12 px and the two controls gone.
The user's answer (Dec 8, about 2:47 PM, DECISIONS PG-13): in Mining a control past the sixth gives way
at 2.45, after every card line and before the compact contract (2.4), so all eight controls outlast the
cards' extra lines; the other views keep 7. design/picks/PICKS.md S1 gives the order.

What is held here, in the mixed case, in every shape:
- the view's units carry the levels the order gives them (ORDER: a unit the order does not name fails);
- PG-13: the controls block and its first six controls are drawn, and a control is given way only when
  every card line is (the controls outlast the cards' extra lines);
- the order, as fit() applies it (its comment, PICKS.md S1): every unit that gave way still does not fit
  when every unit that goes before it is gone and the controls' text is at 12 px; a run (the controls
  past the sixth, the cards' kinds of line, the text's steps) is judged by its unit nearest the drawn ones;
- PG-14: the controls' text is no smaller than fits: one step larger overflows;
and in the tall shape with the terminal off, the case itself: all eight controls drawn, and the cards'
MOST and QUALITY lines given way.

The scene is one real service (test_page_browser.Scene, following run_a.log to the arrival at ARC-L4),
started with a copy of tests/prices_fixture.json that lacks Tungsten (SCDASH_TEST_PRICES), and one page.
Skipped without Edge, as test_page_browser is."""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

import browser_gate
import test_page_browser as PB
import test_service_helpers as H

UNPRICED = "Tungsten"           # the ore the scene's price table lacks
PRICED = "Taranite"
SCENES = {
    # the finding's scene: test_page_browser's SCAN_SCENES["m2"], the unpriced ore first
    "mixed": PB.scan_plan([(UNPRICED, 600), (PRICED, 700)], name="Mixed one"),
    # the same two ores, the priced one first
    "mixed2": PB.scan_plan([(PRICED, 700), (UNPRICED, 600)], name="Mixed two"),
}

# The Mining view's levels (`data-cut`; the higher goes first): app.js vMining's comment and
# design/picks/PICKS.md S1, "What gives way first". "steps" is the controls block's type steps
# (`data-shrink`, CTL_SHRINK), the rest are `data-cut`. Not every unit is in every frame. A control
# past the sixth ("control") at 2.45, after every card line: the user's answer of Dec 8 (it was 7).
# A full card's best-spots list ("spots", `.bsl`) and a half card's BEST line ("best") stand in FOUND's
# place and give way at its level, 2.7, as kinds of card line (T536; DECISIONS PG-21, design/bestspots
# DESIGN.md "What gives way"). The MODULES line ("modules", T552, T559; DECISIONS PG-22, design option B)
# gives way at 2.75, after QUALITY and before the spot list, as a kind of card line.
ORDER = {"steps": 8, "chip": 6, "foot": 5, "refine": 4,
         "most": 2.9, "quality": 2.8, "modules": 2.75, "found": 2.7, "spots": 2.7, "best": 2.7, "crafts": 2.6, "sell": 2.5, "control": 2.45,
         "contract": 2.4, "goal": 2.3, "row": 2.2, "controls": 2.15, "list": 2, "ore": 1}
TYPE_STEPS = ["18", "16", "14", "12"]        # app.js CTL_STEPS, PG-14 (12 px the floor)
KEEP = 6                                      # app.js CTL_KEEP: the controls never dropped one by one

# What the view shows, and the order checked by trying each dropped unit back. Runs in the page, in
# one synchronous call, and puts every mark back before it returns, so no fit runs in between (fit()
# runs on a resize of the view or a new message, never on the tick). Its limits: the "+N more" lines
# are not rewritten while units are tried (the controls' one is in their head, on a line of its own
# text), and the leads fit() grows after its second pass keep the size they have. A block of the view
# left with nothing drawn takes no room (app.js hollow(), T524): the marks are worked out again the same
# way after each try, so a unit tried back in such a block is measured drawn; the view's bottom padding
# is measured as fit() left it (its snug pass, T524, gives it only when that brings a unit back).
ORDER_CHECK = r"""
((want, steps, keep) => {
  const host = document.getElementById("view-host"), view = document.getElementById("view");
  const over = () => view.scrollHeight > view.clientHeight + 1 || view.scrollWidth > view.clientWidth + 1;
  const role = (n) => {
    if (n.dataset.key === "ctl") return "controls";
    if (n.classList.contains("ctl__item")) return "control";
    if (n.classList.contains("chip")) return "chip";
    if (n.classList.contains("scan__foot")) return "foot";
    if (n.classList.contains("act__ref")) return "refine";
    if (n.classList.contains("ofact")) return n.dataset.group || "?ofact";
    if (n.classList.contains("bsl")) return n.dataset.group || "?bsl";
    if (n.classList.contains("goal")) return "goal";
    if (n.classList.contains("contract")) return "contract";
    if (n.dataset.key === "main") return "row";
    if (n.dataset.key === "scan") return "list";
    if (n.classList.contains("ore")) return "ore";
    return "?" + (n.dataset.key || n.className);
  };
  const nodes = Array.from(host.querySelectorAll("[data-cut]"));
  const ctl = host.querySelector(':scope > [data-key="ctl"]');
  const items = ctl ? Array.from(ctl.querySelectorAll(".ctl__item")) : [];
  const wrong = [];
  for (const n of nodes) {
    const r = role(n);
    if (!(r in want)) wrong.push(r + " at " + n.dataset.cut);
    else if (+n.dataset.cut !== want[r]) wrong.push(r + " at " + n.dataset.cut + ", not " + want[r]);
  }
  if (ctl && (+ctl.dataset.shrink !== want.steps || (ctl.dataset.steps || "") !== steps.join(" ")))
    wrong.push("the controls' steps " + ctl.dataset.steps + " at " + ctl.dataset.shrink);
  items.forEach((n, i) => { if ((i >= keep) !== (n.dataset.cut !== undefined)) wrong.push("control " + (i + 1) + " cut " + n.dataset.cut); });
  // the units, in the order fit() drops them: the higher level first, at one level the later first;
  // a kind of line is one unit (every card's line of that kind)
  const at = new Map(nodes.map((n, i) => [n, i]));
  const units = [];
  const groups = new Map();
  for (const n of nodes) {
    const r = role(n);
    if (KIND(r)) { if (!groups.has(r)) { groups.set(r, []); units.push({ role: r, kind: true, nodes: groups.get(r) }); } groups.get(r).push(n); }
    else units.push({ role: r, kind: false, nodes: [n] });
  }
  function KIND(r) { return ["most", "quality", "found", "spots", "best", "modules", "crafts", "sell"].includes(r); }
  const lvl = (u) => +u.nodes[0].dataset.cut;
  const pos = (u) => Math.max(...u.nodes.map((n) => at.get(n)));
  units.sort((a, b) => (lvl(b) - lvl(a)) || (pos(b) - pos(a)));
  const isCut = (u) => u.nodes[0].classList.contains("is-cut");
  const blocks = Array.from(host.children);
  const snap = { cut: nodes.map((n) => n.classList.contains("is-cut")), step: ctl ? ctl.dataset.step : undefined,
                 hollow: blocks.map((b) => b.classList.contains("is-hollow")) };
  const setStep = (s) => { if (!ctl) return; if (s === undefined || s === null) delete ctl.dataset.step; else ctl.dataset.step = s; };
  const ownText = (n) => Array.from(n.childNodes).some((x) => x.nodeType === 3 && x.textContent.trim());
  const emptied = (n) => n.classList.contains("is-cut") || (n.children.length > 0 && !ownText(n) && Array.from(n.children).every(emptied));
  const rehollow = () => { for (const b of blocks) b.classList.toggle("is-hollow", b.children.length > 0 && !ownText(b) && Array.from(b.children).every(emptied)); };
  const restore = () => { nodes.forEach((n, i) => n.classList.toggle("is-cut", snap.cut[i])); setStep(snap.step);
                          blocks.forEach((b, i) => b.classList.toggle("is-hollow", snap.hollow[i])); };
  const shown = (n) => !n.closest(".is-cut") && n.getClientRects().length > 0;
  const out = {
    wrong: wrong, over: over(), step: snap.step || null,
    controls: ctl ? { drawn: shown(ctl), items: items.length, shown: items.filter(shown).length,
                      firstShown: items.slice(0, keep).every(shown) } : null,
    cards: Array.from(host.querySelectorAll(".ores .ore")).map((c) => ({
      name: (c.querySelector(".ore__name") || {}).textContent || null, cut: c.classList.contains("is-cut"),
      lines: Array.from(c.querySelectorAll(".ofact, .bsl")).map((f) => [f.dataset.group, shown(f)]) })),
    dropped: units.filter(isCut).map((u) => u.role),
    tried: [], larger: null,
  };
  // Each unit that gave way, tried back with every unit that goes before it gone and the text at its
  // smallest step: the order keeps it out only if it still does not fit. A run is tried by the unit
  // nearest the drawn ones, the last of the run to go: the controls past the sixth (a row taken back
  // leaves no gap above a cut one), the kinds of line (the cards show a leading part of SELL, CRAFTS,
  // FOUND or what stands in its place (the spot list, BEST), MODULES, QUALITY, MOST: NP-R46).
  units.forEach((u, i) => {
    if (!isCut(u)) return;
    const later = units.slice(i + 1).filter(isCut);
    if (u.role === "control" && later.some((v) => v.role === "control")) return;
    if (u.kind && later.some((v) => v.kind)) return;
    restore();
    setStep(steps[steps.length - 1]);
    units.slice(0, i).forEach((v) => v.nodes.forEach((n) => n.classList.add("is-cut")));
    u.nodes.forEach((n) => n.classList.remove("is-cut"));
    rehollow();
    out.tried.push({ role: u.role, level: lvl(u), fits: !over() });
  });
  // PG-14 the other way: the text is as large as fits, so one step larger overflows
  restore();
  if (ctl && snap.step) {
    const k = steps.indexOf(snap.step);
    setStep(k > 0 ? steps[k - 1] : undefined);
    out.larger = { from: snap.step, to: k > 0 ? steps[k - 1] : "its own size", fits: !over() };
  }
  restore();
  out.overAfter = over();
  return out;
})(%s, %s, %d)
"""


@unittest.skipUnless(PB.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class MiningMixedPricesInTheBrowser(unittest.TestCase):
    """One service whose price table lacks Tungsten and has Taranite, one page; the plan is rewritten
    for each scene (the service rereads it).

    Measured by T466 on Dec 8 in the scene "mixed", against main's app.js at 2e0c937 (a control past
    the sixth at 7) and with the change (2.45):
    - 1080x1920, terminal off: before, 6 of 8 controls at 14 px, both cards keeping QUALITY and dropping
      MOST, the readings list's foot dropped; with the change, 8 of 8 at 18 px, both cards dropping
      QUALITY and MOST, the foot dropped. Both priced (test_page_browser's fixture as is): 8 of 8 at
      18 px, QUALITY and MOST dropped, before and after.
    - 1080x1920, terminal on: before, 6 of 8 at 14 px; with the change, 8 of 8 at 14 px (16 px with both
      priced), QUALITY and MOST dropped, the goal and refine panes dropped, before and after.
    - 1920x1080, terminal on and off: 6 of 8 at 12 px, every card line dropped, before and after (the
      seventh control does not fit even with every card line gone).
    Nothing runs over in any of them."""

    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix="scdash-t466-"))
        table = json.loads(H.TEST_PRICES.read_text(encoding="utf-8"))
        assert PRICED in table["commodities"], "the fixture prices %s" % PRICED
        del table["commodities"][UNPRICED]
        prices = cls.folder / "prices.json"
        prices.write_text(json.dumps(table), encoding="utf-8")
        cls.scene = PB.Scene("run_a.log", until=PB.SCAN_UNTIL, plan=SCENES["mixed"], terminal=True,
                             env={H.PRICES_ENV: str(prices)})
        cls.edge = cls.page = None
        try:
            cls.scene.start()
            cls.edge = PB.Edge(PB.find_edge())
            cls.page = cls.edge.new_page(cls.scene.url, before=(PB.GUARD,))
            if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
                raise AssertionError("the page drew nothing")
        except Exception:
            cls.tearDownClass()
            raise
        cls.at = "mixed"

    @classmethod
    def tearDownClass(cls):
        try:
            if cls.page:
                cls.page.close()
            if cls.edge:
                cls.edge.close()
        finally:
            try:
                cls.scene.stop()
            finally:
                shutil.rmtree(cls.folder, ignore_errors=True)

    def tearDown(self):
        self.page.js("document.documentElement.dataset.terminal = 'on'")
        self.page.size(1920, 1080)

    def load(self, name):
        """Write the scene's plan (when another is on the page) and wait until the page draws it."""
        if name != self.at:
            path = self.scene.inst.data / "plan.json"
            tmp = path.with_name("plan.json.tmp")
            tmp.write_text(json.dumps(PB.shift_plan(SCENES[name], self.scene.delta)), encoding="utf-8")
            os.replace(tmp, path)
            type(self).at = name
        token = "plan: " + SCENES[name]["runs"][0]["name"]
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--mining' && "
                                       "document.getElementById('view-host').textContent.includes(%s) && "
                                       "document.querySelectorAll('#view-host .ores .ore').length === 2"
                                       % json.dumps(token), 30), "the page did not draw scene %s" % name)

    def shape(self, w, h, term):
        self.page.size(w, h)
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.6)                     # past the fit's frame and app.js MOVED_MS (PB.SETTLE)
        return self.page.js(ORDER_CHECK % (json.dumps(ORDER), json.dumps(TYPE_STEPS), KEEP))

    def held(self, i, where):
        """What the order holds in any frame (see the module's docstring)."""
        self.assertEqual(i["wrong"], [], "%s: units off the order: %s" % (where, i))
        self.assertFalse(i["over"], "%s: the view runs over: %s" % (where, i))
        self.assertFalse(i["overAfter"], "%s: the check left the view other than it found it" % where)
        c = i["controls"]
        self.assertTrue(c and c["drawn"] and c["firstShown"],
                        "%s: PG-13, the controls block and its first %d controls are drawn: %s" % (where, KEEP, i))
        drawn = [shown for card in i["cards"] for _, shown in card["lines"]]
        if c["shown"] < c["items"]:
            self.assertFalse(any(drawn), "%s: PG-13, a control gave way while a card line is drawn: %s" % (where, i))
        self.assertEqual([x for x in i["tried"] if x["fits"]], [],
                         "%s: a unit gave way that fits with every unit before it gone and the text at 12 px "
                         "(the order, PG-14): %s" % (where, i))
        if i["larger"] is not None:
            self.assertFalse(i["larger"]["fits"], "%s: PG-14, the controls' text is smaller than fits: %s" % (where, i))
        self.assertEqual(len(i["cards"]), 2, i)
        self.assertEqual({c["name"] for c in i["cards"]}, {UNPRICED, PRICED}, i)
        lines = {c["name"]: [g for g, _ in c["lines"]] for c in i["cards"]}
        self.assertNotIn("sell", lines[UNPRICED], "%s: the unpriced ore's card has no SELL line: %s" % (where, i))
        self.assertIn("sell", lines[PRICED], "%s: the priced ore's card has its SELL line: %s" % (where, i))

    def test_the_tall_shape_keeps_every_control_and_drops_the_card_lines(self):
        """The finding's frame: 1080x1920, terminal off. The seventh and eighth controls (2.45) stay, and
        the cards' MOST (2.9) and QUALITY (2.8) lines give way: DECISIONS PG-13, the user's answer of
        Dec 8. Before it, the two controls gave way at 7 and both cards kept QUALITY."""
        for name in ("mixed", "mixed2"):
            self.load(name)
            i = self.shape(1080, 1920, "off")
            where = "%s 1080x1920 off" % name
            self.held(i, where)
            c = i["controls"]
            self.assertGreater(c["items"], KEEP, "%s: the case needs controls past the sixth: %s" % (where, i))
            self.assertEqual(c["shown"], c["items"], "%s: every control stays: %s" % (where, i))
            self.assertNotIn("control", i["dropped"], i)
            for kind in ("most", "quality"):
                shown = [s for card in i["cards"] for g, s in card["lines"] if g == kind]
                self.assertEqual(shown, [False, False], "%s: both cards give their %s line way: %s" % (where, kind.upper(), i))

    def test_every_shape_of_both_orders_keeps_the_order(self):
        for name in ("mixed", "mixed2"):
            self.load(name)
            for (w, h, term) in PB.SHAPES:
                with self.subTest(scene=name, shape=(w, h, term)):
                    self.held(self.shape(w, h, term), "%s %dx%d %s" % (name, w, h, term))


if __name__ == "__main__":
    unittest.main()
