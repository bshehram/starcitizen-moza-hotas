"""The last known values on the page (T539 stage K2 part B; PLAN §5.8 part 5; K2-R5, K2-R6, K2-R8;
design/idle/IDLE-LAST.md, variant 2, the user's choice of Dec 9): the idle view's "Last known" block,
drawn from the idle model's `last_known`, and the strip's aUEC cell while the game starts (the
hand-over), drawn from the payload's top-level `last`.

One service on samples/run_a.log with no game (the idle view, view.rule "no_game") and RUN_A_PLAN.
EDIT puts each state on the page: the `last` object (the same at the top level and in the idle model,
as the service sends it), and for the hand-over the view's rule and the readouts block. Every figure,
ship and time here is invented. The checks compare the drawing with the object the page was given:
the page words nothing of its own but "Last known", "aUEC", "As of", "Cut short", "H2" and "QT".

`K2B_CAPTURES=<folder>` saves a capture of each state in each frame. Skips without a browser."""

import json
import os
import time
import unittest
from pathlib import Path

import browser_gate
import test_page_browser as PB

# the four frames of the design (IDLE-LAST.md, "States"): portrait and landscape, the terminal's band on and off
FRAMES = (("P-on", 1080, 1920, "on"), ("P-off", 1080, 1920, "off"), ("L-on", 1920, 1080, "on"), ("L-off", 1920, 1080, "off"))
SHIP = "MISC Prospector"
LONG_SHIP = "Anvil F7C-M Super Hornet Heartseeker Mk II"


def js_number(x):
    """A number as the page's String() writes it: 1.0 is "1"."""
    return str(int(x)) if float(x).is_integer() else repr(x)


def last(bal=("1,284,350", "1:11 PM"), ship=(SHIP, "1:11 PM"), fuel=("97%", 0.974, None, "1:06 PM"), qt=None,
         cut=False, when="1:11 PM"):
    """A `last` object of PLAN §5.8 part 4's form (invented values)."""
    part = lambda f: None if f is None else {"text": f[0], "fill": f[1], "tone": f[2], "as_of": f[3]}
    return {"when_ms": 1796850711300, "when_text": when, "cut_short": cut,
            "balance": None if bal is None else {"text": bal[0], "as_of": bal[1]},
            "ship": None if ship is None else {"name": ship[0], "as_of": ship[1], "fuel": part(fuel), "qt_fuel": part(qt)}}


# The states of IDLE-LAST.md, "States"
FRESH = last()
OLD = last(bal=("1,284,350", "Dec 8, 8:03 PM"), ship=(SHIP, "Dec 5, 6:47 PM"), fuel=("14%", 0.14, "warn", "Dec 5, 6:40 PM"),
           when="Dec 8, 8:03 PM")
BAL_ONLY = last(ship=None)
NO_FUEL = last(fuel=None)
SHIP_ONLY = last(bal=None)
CUT = last(fuel=("8%", 0.08, "bad", "1:11 PM"), cut=True)
LONGEST = last(bal=("999,999,999,999,999,999", "Nov 26, 12:59 PM"), ship=(LONG_SHIP, "Nov 26, 12:59 PM"),
               fuel=("100%", 1.0, None, "Nov 26, 12:59 PM"), qt=("100%", 1.0, None, "Nov 26, 12:59 PM"), cut=True,
               when="Nov 26, 12:59 PM")

# The block as drawn: the view's blocks in order, then the block's parts and texts
READ = r"""
(() => {
  const txt = (e) => (e ? e.textContent : null);
  const keys = Array.from(document.querySelectorAll('#view-host > .blk')).map((n) => n.dataset.key);
  const k = document.querySelector('#view-host .lastk');
  if (!k) return { keys: keys, n: 0, block: null };
  const bal = k.querySelector('.lastk__bal'), ship = k.querySelector('.lastk__ship'), name = k.querySelector('.lastk__name');
  return { keys: keys, n: document.querySelectorAll('#view-host .lastk').length, block: {
    cls: k.className, tag: k.tagName, aria: k.getAttribute('aria-label'), cut: k.classList.contains('is-cut'),
    head: txt(k.querySelector(':scope > h2.label > .cap')), when: txt(k.querySelector(':scope > h2.label > .lastk__when')),
    warn: !!k.querySelector('.lastk__when > svg.i > use[href="#i-warn"]'),
    parts: Array.from(k.querySelector('.lastk__body').children).map((n) => n.className),
    bal: bal ? { num: txt(bal.querySelector('.fig__line > .fig__num')), unit: txt(bal.querySelector('.fig__line > .fig__unit')),
                 asof: txt(bal.querySelector(':scope > .asof')) } : null,
    ship: ship ? { name: txt(name), title: name.title, kids: name.children.length, asof: txt(ship.querySelector(':scope > .asof')),
                   rows: Array.from(ship.querySelectorAll(':scope > .lastk__row')).map((r) => ({ cls: r.className,
                     k: txt(r.querySelector('.lastk__k')), v: txt(r.querySelector('.lastk__v')), asof: txt(r.querySelector('.asof')),
                     meter: r.querySelector('.meter').className, fill: r.querySelector('.meter').style.getPropertyValue('--v'),
                     styleAttr: r.querySelector('.meter').hasAttribute('style') && r.querySelector('.meter').getAttribute('style') !== '' })) } : null } };
})()
"""

# The strip's aUEC cell: shown or not, its classes, its key's text and words, the figure
CELL = r"""
(() => {
  const c = document.getElementById('b-bal'), k = c.querySelector('.si__k'), cut = k.querySelector('.si__cut');
  return { shown: c.getClientRects().length > 0, last: c.classList.contains('si--last'), stale: c.classList.contains('is-stale'),
           key: k.textContent, cut: cut ? cut.textContent : null, kids: k.children.length, fig: document.getElementById('s-bal').textContent,
           title: k.getAttribute('title'), cells: document.querySelectorAll('.strip .si--bal').length };
})()
"""

# What a frame shows, measured (K2-R8): the block's texts' computed sizes, any node of it wider than its
# box or past the block's edge, the view's scroll height against its height, the room under the block
MEASURE = r"""
(() => {
  const v = document.getElementById('view'), k = document.querySelector('#view-host .lastk');
  const out = { sh: v.scrollHeight, ch: v.clientHeight, small: [], wide: [], minFs: null, h: null, room: null, cut: [], low: null };
  out.pad = parseFloat(getComputedStyle(v).paddingBottom);
  const vb = v.getBoundingClientRect().bottom - out.pad;
  for (const e of document.querySelectorAll('#view-host *')) {
    if (!e.getClientRects().length) continue;
    const d = e.getBoundingClientRect().bottom - vb;
    if (out.low === null || d > out.low[0]) out.low = [Math.round(d * 100) / 100, String(e.className.baseVal !== undefined ? e.className.baseVal : e.className), e.textContent.trim().slice(0, 30)];
  }
  out.cut = Array.from(document.querySelectorAll('#view-host > .blk.is-cut')).map((n) => n.dataset.key);
  if (!k) return out;
  const kr = k.getBoundingClientRect();
  out.h = Math.round(kr.height);
  const bottom = document.querySelector('#view-host > [data-key="bottom"]:not(.is-cut)');
  out.room = bottom ? Math.round(bottom.getBoundingClientRect().top - kr.bottom) : Math.round(v.getBoundingClientRect().bottom - kr.bottom);
  for (const e of [k, ...k.querySelectorAll('*')]) {
    if (!e.getClientRects().length || e.closest('svg')) continue;
    const own = Array.from(e.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim());
    const fs = parseFloat(getComputedStyle(e).fontSize);
    if (own) {
      out.minFs = out.minFs === null ? fs : Math.min(out.minFs, fs);
      if (fs < 18) out.small.push(e.className + ' ' + fs + 'px: ' + e.textContent.trim().slice(0, 30));
    }
    const r = e.getBoundingClientRect();
    if ((e.clientWidth > 0 && e.scrollWidth > e.clientWidth + 1) || r.right > kr.right + 0.5 || r.left < kr.left - 0.5
        || r.bottom > kr.bottom + 0.5 || r.top < kr.top - 0.5)
      out.wide.push(e.className + ': ' + e.textContent.trim().slice(0, 40));
  }
  return out;
})()
"""

# The idle view's nodes, as a list of (tag, classes, own text) in order, with the drawing's mark left out
NODES = r"""
(() => Array.from(document.querySelectorAll('#view-host *')).map((e) =>
  [e.tagName, e.getAttribute('class') || '', Array.from(e.childNodes).filter((n) => n.nodeType === 3).map((n) => n.textContent).join('')]))()
"""


class _Checks:
    def check(self, obj, got):
        """The block drawn from `obj`: each part there exactly when it is in the object, with its texts."""
        self.assertEqual(got["n"], 1, "one block")
        b = got["block"]
        self.assertEqual(got["keys"].index("last"), got["keys"].index("facts") + 1, "after the facts: %s" % got["keys"])
        if "bottom" in got["keys"]:
            # since stage AC3 part L the fleet block stands between "Last known" and the bottom row when the idle model
            # carries `fleet` (as the service's own does on run_a.log): nothing else does
            after = [k for k in got["keys"] if k != "fleet"]
            self.assertEqual(after.index("bottom"), after.index("last") + 1, "and before the bottom row: %s" % got["keys"])
            if "fleet" in got["keys"]:
                self.assertEqual(got["keys"].index("fleet"), got["keys"].index("last") + 1, "the fleet block right after it")
        self.assertEqual(b["tag"], "SECTION")
        self.assertEqual(b["aria"], "Last known")
        self.assertFalse(b["cut"], "the block is never given way")
        self.assertEqual(b["head"], "Last known", "the head is always Last known (variant 1's Last ship is not built)")
        if obj["cut_short"]:
            self.assertEqual(b["when"], "Cut short " + obj["when_text"])
            self.assertTrue(b["warn"], "with the warn icon")
        else:
            self.assertIsNone(b["when"], "nothing on the head's right after a clean close")
        bal, ship = obj["balance"], obj["ship"]
        self.assertEqual(b["parts"], [x for x, on in (("lastk__bal", bal), ("lastk__ship", ship)) if on])
        if bal:
            self.assertEqual(b["bal"], {"num": bal["text"], "unit": "aUEC", "asof": "As of " + bal["as_of"]})
        self.assertEqual("lastk--long" in b["cls"].split(), bool(bal) and len(bal["text"]) > 11, b["cls"])
        self.assertTrue({"blk", "lastk", "frame"} <= set(b["cls"].split()), b["cls"])
        if ship:
            s = b["ship"]
            self.assertEqual((s["name"], s["title"], s["kids"], s["asof"]), (ship["name"], ship["name"], 0, "As of " + ship["as_of"]))
            want = []
            for key, f in (("H2", ship["fuel"]), ("QT", ship["qt_fuel"])):
                if f:
                    want.append({"cls": "lastk__row" + (" lastk__row--" + f["tone"] if f["tone"] else ""), "k": key, "v": f["text"],
                                 "asof": "As of " + f["as_of"], "meter": "meter meter--live", "fill": js_number(f["fill"]), "styleAttr": True})
            self.assertEqual(s["rows"], want)


@browser_gate.real_browser
class LastKnownInTheBrowser(_Checks, unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.scene = PB.Scene("run_a.log", plan=PB.RUN_A_PLAN, game=False, settings={"keepalive_seconds": 2})
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = PB.Edge(PB.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(PB.EDIT,))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')"
                             " && document.getElementById('view-host').className === 'v v--idle'", 20):
            raise AssertionError("the page drew no idle view")
        cls.n = 0
        cls.figures = []

    @classmethod
    def tearDownClass(cls):
        if cls.figures:
            print("\nK2-R8 (frame, state: block height, room under it, least text size, scroll/height, blocks given way):")
            for line in cls.figures:
                print("  " + line)

    def setUp(self):
        self.frame(*FRAMES[2][1:])

    def tearDown(self):
        self.page.js("window.__edit = null")

    # --- helpers
    def post(self, path, body):
        a = self.page.js("window.scdash.post(%s, %s)" % (json.dumps(path), json.dumps(body)))
        self.assertTrue(a and a.get("ok"), "%s: %s" % (path, a))
        return a

    def show(self, obj, key=True, top="same", rule=None, readouts="keep"):
        """The page given `obj` as the idle model's `last_known` (left out with key=False) and as the
        payload's top-level `last` (`top`: "same", or an object or None of its own); the view's rule and
        the readouts block replaced when given. Waits for a message carrying this drawing's mark (the edit
        runs inside the page's handler, just before the draw), then for the fit."""
        type(self).n += 1
        mark = "K2B drawing %d" % self.n
        spec = {"mark": mark, "key": key, "obj": obj, "top": obj if top == "same" else top, "rule": rule,
                "ro": readouts != "keep", "readouts": None if readouts == "keep" else readouts}
        self.page.js("window.__edit = (p) => { const S = %s; const b = p.board;"
                     " if (b) { b.last = S.top;"
                     "   if (b.model && b.model.view === 'idle') { if (S.key) b.model.last_known = S.obj; else delete b.model.last_known; }"
                     "   if (S.rule && b.view) b.view.rule = S.rule;"
                     "   if (S.ro) b.readouts = S.readouts; }"
                     " window.__got = S.mark; return p; }" % json.dumps(spec))
        a = self.post("/api/timers/add", {"label": "Redraw", "minutes": 30})
        self.post("/api/timers/remove", {"id": a["timer"]["id"]})
        self.assertTrue(self.page.wait("window.__got === %s" % json.dumps(mark), 15), "the drawing %r did not come" % mark)
        time.sleep(0.4)                                # the fit runs on the region's ResizeObserver
        return self.page.js(READ)

    def frame(self, w, h, term):
        self.page.size(w, h)
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.4)

    def snap(self, name):
        shots = os.environ.get("K2B_CAPTURES")
        if not shots:
            return
        Path(shots).mkdir(parents=True, exist_ok=True)
        self.page.screenshot(Path(shots) / (name + ".png"))

    def color(self, var):
        """The computed color of a page token, read through a probe element (set through CSSOM)."""
        return self.page.js("(() => { const s = document.createElement('span'); s.style.color = 'var(%s)';"
                            " document.getElementById('view-host').appendChild(s); const c = getComputedStyle(s).color; s.remove(); return c; })()" % var)

    # --- K2-R5: the block in each state
    def test_1_none_draws_nothing_and_the_view_is_as_it_was(self):
        self.show(None, key=False, top=None)
        before = self.page.js(NODES)
        cell = self.page.js(CELL)
        for obj, top in ((None, None), ({"balance": None, "ship": None, "cut_short": True, "when_text": "1:11 PM"}, None),
                         (last(bal=("1,28", "1:11 PM"), ship=("x" * 65, "1:11 PM")), "same"),
                         (last(bal=("1,284,350", ""), ship=(SHIP, None)), "same"), ("1,284,350", "same"), ([FRESH], "same")):
            got = self.show(obj, top=top)
            self.assertIsNone(got["block"], "no .lastk for %r" % (obj,))
            self.assertEqual(self.page.js(NODES), before, "the idle view's nodes as with no key: %r" % (obj,))
            self.assertEqual(self.page.js(CELL), cell, "the strip as it was")
        self.assertFalse(cell["shown"], "with no game, no aUEC cell")

    def test_2_fresh(self):
        got = self.show(FRESH)
        self.check(FRESH, got)
        self.assertEqual(got["block"]["parts"], ["lastk__bal", "lastk__ship"])
        self.assertFalse(self.page.js(CELL)["shown"], "with no game the figure is in the block alone")

    def test_3_old_with_mixed_ages_and_the_warn_tone(self):
        got = self.show(OLD)
        self.check(OLD, got)
        warn = self.color("--c-warn")
        tone = self.page.js("(() => { const r = document.querySelector('.lastk__row--warn'); return [getComputedStyle(r.querySelector('.lastk__v')).color,"
                            " getComputedStyle(r.querySelector('.meter > i')).backgroundImage]; })()")
        self.assertEqual(tone[0], warn, "the value in the warn color")
        self.assertIn(warn, tone[1], "and the lit cells")

    def test_4_partial(self):
        for obj in (BAL_ONLY, NO_FUEL, SHIP_ONLY):
            got = self.show(obj)
            self.check(obj, got)
        # one part alone takes the block's whole width
        for obj, part in ((BAL_ONLY, "lastk__bal"), (SHIP_ONLY, "lastk__ship")):
            self.show(obj)
            w = self.page.js("(() => { const b = document.querySelector('.lastk__body'), p = b.querySelector('.%s');"
                             " return [b.clientWidth, p.getBoundingClientRect().width]; })()" % part)
            self.assertAlmostEqual(w[0], w[1], delta=1, msg="%s alone, full width: %s" % (part, w))

    def test_5_cut_short_and_the_bad_tone(self):
        got = self.show(CUT)
        self.check(CUT, got)
        bad, warn = self.color("--c-bad"), self.color("--c-warn")
        self.assertEqual(self.page.js("getComputedStyle(document.querySelector('.lastk__when')).color"), warn, "Cut short in amber")
        tone = self.page.js("(() => { const r = document.querySelector('.lastk__row--bad'); return [getComputedStyle(r.querySelector('.lastk__v')).color,"
                            " getComputedStyle(r.querySelector('.meter > i')).backgroundImage]; })()")
        self.assertEqual(tone[0], bad)
        self.assertIn(bad, tone[1])
        # cut short with no time it can take: the words alone
        got = self.show(last(cut=True, when=""))
        self.assertEqual(got["block"]["when"], "Cut short")

    def test_6_longest_and_the_one_column_past_11_characters(self):
        got = self.show(LONGEST)
        self.check(LONGEST, got)
        for text, long_ in (("999,999,999", False), ("1,000,000,000", True), ("48", False)):
            got = self.show(last(bal=(text, "1:11 PM")))
            self.assertEqual("lastk--long" in got["block"]["cls"].split(), long_, text)
        # in one column the ship sits under the balance
        self.show(LONGEST)
        pos = self.page.js("(() => { const a = document.querySelector('.lastk__bal').getBoundingClientRect(),"
                           " b = document.querySelector('.lastk__ship').getBoundingClientRect(); return [a.bottom, b.top, a.left, b.left]; })()")
        self.assertLessEqual(pos[0], pos[1] + 0.5, "the ship under the balance: %s" % pos)
        self.assertAlmostEqual(pos[2], pos[3], delta=0.5)

    def test_7_what_the_page_does_not_take_is_not_drawn(self):
        # a row's percent, fill and time; an unknown tone draws no tone; a text with markup stays text
        bad_rows = last(fuel=("97", 0.974, None, "1:06 PM"), qt=("97%", 1.5, None, "1:06 PM"))
        got = self.show(bad_rows)
        self.assertEqual(got["block"]["ship"]["rows"], [], "a percent not of its form, a fill over 1: no row")
        got = self.show(last(fuel=("97%", "0.9", None, "1:06 PM"), qt=("97%", 0.5, None, "x" * 25)))
        self.assertEqual(got["block"]["ship"]["rows"], [], "a fill that is not a number, a time over 24 characters: no row")
        got = self.show(last(fuel=("97%", 0.974, "ok", "1:06 PM")))
        self.assertEqual(got["block"]["ship"]["rows"][0]["cls"], "lastk__row", "an unknown tone: no tone")
        odd = "<b>Ship</b> & Co"
        got = self.show(last(ship=(odd, "1:11 PM"), bal=("1,284,350", "x" * 25)))
        self.assertIsNone(got["block"]["bal"], "a time over 24 characters: no balance")
        self.assertEqual((got["block"]["ship"]["name"], got["block"]["ship"]["kids"]), (odd, 0), "the name as text")
        self.assertEqual(self.page.js("document.querySelectorAll('.lastk b b, .lastk i i').length"), 0)
        got = self.show(last(ship=("y" * 64, "1:11 PM")))
        self.assertEqual(got["block"]["ship"]["name"], "y" * 64, "a name of 64 characters is drawn")

    def test_8_a_new_message_with_the_same_object_keeps_the_block(self):
        self.show(FRESH)
        self.page.js("document.querySelector('.lastk').dataset.k2b = 'kept'")
        self.show(json.loads(json.dumps(FRESH)))
        self.assertEqual(self.page.js("document.querySelector('.lastk').dataset.k2b"), "kept", "compared as data: not rebuilt")
        self.show(OLD)
        self.assertIsNone(self.page.js("document.querySelector('.lastk').dataset.k2b || null"), "rebuilt when it changed")

    # --- K2-R6: the hand-over, as a sequence
    def test_9_the_hand_over_while_the_game_starts(self):
        live = lambda bal: {"stale": False, "balance": bal, "ship": None}
        # no game: the block has the figure, no cell
        self.show(FRESH)
        self.assertFalse(self.page.js(CELL)["shown"])
        # the game starting (rule menu): the readouts block is not drawn there; the last figure in the cell
        got = self.show(FRESH, rule="menu", readouts=None)
        cell = self.page.js(CELL)
        self.assertEqual(cell, {"shown": True, "last": True, "stale": False, "key": "aUEC · 1:11 PM", "cut": None, "kids": 0,
                                "fig": "1,284,350", "title": "aUEC, last known 1:11 PM", "cells": 1})
        self.assertEqual(self.page.js("getComputedStyle(document.getElementById('s-bal')).color"), self.color("--c-text-2"),
                         "one step down from live text")
        self.snap("k2b-hand-menu")
        menu_box = self.page.js("JSON.stringify(document.getElementById('b-bal').getBoundingClientRect())")
        # cut short: the two words in their span, in amber
        self.show(CUT, rule="menu", readouts=None)
        cell = self.page.js(CELL)
        self.assertEqual((cell["key"], cell["cut"], cell["kids"], cell["last"]), ("aUEC · CUT SHORT 1:11 PM", "CUT SHORT", 1, True))
        self.assertEqual(self.page.js("getComputedStyle(document.querySelector('#b-bal .si__cut')).color"), self.color("--c-warn"))
        # the game world with the stream on but no balance sent yet: still the last figure
        self.show(FRESH, rule="ship", readouts={"stale": False, "balance": None, "ship": None})
        cell = self.page.js(CELL)
        self.assertEqual((cell["shown"], cell["last"], cell["key"], cell["fig"]), (True, True, "aUEC · 1:11 PM", "1,284,350"))
        # the live balance: the live cell, in place; never both figures
        self.show(FRESH, rule="ship", readouts=live("1,284,351"))
        cell = self.page.js(CELL)
        self.assertEqual(cell, {"shown": True, "last": False, "stale": False, "key": "aUEC", "cut": None, "kids": 0,
                                "fig": "1,284,351", "title": None, "cells": 1})
        self.assertNotEqual(self.page.js("getComputedStyle(document.getElementById('s-bal')).color"), self.color("--c-text-2"))
        live_box = json.loads(self.page.js("JSON.stringify(document.getElementById('b-bal').getBoundingClientRect())"))
        self.assertAlmostEqual(live_box["top"], json.loads(menu_box)["top"], delta=0.5, msg="the cell stays where it was")
        # the live balance with a service that still sends `last`: the live one wins
        self.show(CUT, rule="ship", readouts=live("1,284,351"))
        self.assertEqual(self.page.js(CELL)["key"], "aUEC")
        # the game gone: no cell (the block has the figure)
        got = self.show(FRESH, rule="no_game", readouts=live("1,284,351"))
        self.assertFalse(self.page.js(CELL)["shown"])
        self.assertIsNotNone(got["block"])

    def test_10_the_hand_over_takes_only_a_figure_with_its_time(self):
        for top in (None, last(bal=None), last(bal=("1,28", "1:11 PM")), last(bal=("1,284,350", "")),
                    last(bal=("1,284,350", None)), {"balance": "1,284,350"}, [FRESH]):
            self.show(FRESH, top=top, rule="menu", readouts=None)
            self.assertFalse(self.page.js(CELL)["shown"], "no cell for %r" % (top,))
        # the key back to its word after a hand-over
        self.show(FRESH, rule="menu", readouts=None)
        self.assertEqual(self.page.js(CELL)["key"], "aUEC · 1:11 PM")
        self.show(FRESH, top=None, rule="menu", readouts=None)
        self.assertEqual(self.page.js(CELL)["key"], "aUEC")

    # --- K2-R8: measured in the four frames, Fresh and Longest
    def test_11_the_block_fits_every_frame(self):
        for state, obj in (("fresh", FRESH), ("long", LONGEST)):
            self.show(obj)
            for name, w, h, term in FRAMES:
                self.frame(w, h, term)
                time.sleep(0.3)
                m = self.page.js(MEASURE)
                type(self).figures.append("%s %s: %s px, %s px under it, least %s px, %s/%s, given way %s, lowest %s"
                                          % (name, state, m["h"], m["room"], m["minFs"], m["sh"], m["ch"], m["cut"], m["low"]))
                self.snap("k2b-v2-%s_%s" % (state, name))
                self.assertEqual(m["small"], [], "%s %s: no text of the block under 18 px" % (name, state))
                self.assertGreaterEqual(m["minFs"], 18)
                self.assertEqual(m["wide"], [], "%s %s: nothing of the block wider than its box" % (name, state))
                # the page's own rule (app.js overflows()): a fractional bottom rounds scrollHeight up, so 1 px is
                # no overflow; and nothing reaches past the view's bottom padding, where it would be clipped
                # Accepted (the user, Dec 11, DECISIONS VW-46): with a balance of 1,000,000,000 aUEC or more (the
                # "long" state) Idle in landscape scrolls by about 11 px; the bound below still catches a worse one.
                if state == "long" and w > h:
                    self.assertLessEqual(m["sh"], m["ch"] + 12, "%s %s: at most the accepted 11 px" % (name, state))
                else:
                    self.assertLessEqual(m["sh"], m["ch"] + 1, "%s %s: the view does not scroll" % (name, state))
                    self.assertLessEqual(m["low"][0], m["pad"], "%s %s: nothing past the view's padding: %s" % (name, state, m["low"]))
                self.assertNotIn("last", m["cut"], "%s %s: the block is not given way" % (name, state))
                self.assertGreaterEqual(m["room"], 0, "%s %s: the block above the bottom row" % (name, state))
        # the other states, captured for a look (portrait and landscape, the terminal on)
        if os.environ.get("K2B_CAPTURES"):
            for state, obj in (("old", OLD), ("partial", BAL_ONLY), ("nofuel", NO_FUEL), ("cut", CUT), ("shiponly", SHIP_ONLY)):
                self.show(obj)
                for name, w, h, term in (FRAMES[0], FRAMES[2]):
                    self.frame(w, h, term)
                    time.sleep(0.3)
                    self.snap("k2b-v2-%s_%s" % (state, name))


@browser_gate.real_browser
class TheServicesOwnPayload(_Checks, unittest.TestCase):
    """The block from the service's own payload, with no edit: a scene with `record.enabled` on and a `last.json`
    (invented values, plan T539 §5.4's form) in its data folder before it starts; the service reads it at its
    start (part A, `_last_turn`) and words it (`views.last_known`). The drawing is compared with the payload the
    page was given, and that payload's two copies with each other."""
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.scene = PB.Scene("run_a.log", plan=PB.RUN_A_PLAN, game=False, settings={"keepalive_seconds": 2, "record": {"enabled": True}})
        cls.addClassCleanup(cls.scene.stop)
        t = int(time.time() * 1000) - 3_600_000
        last_json = {"v": 1, "written": t + 1000,
                     "recording": {"name": "run-2026-12-08T20-00-00-000Z.jsonl", "start": t - 60_000, "tz": None,
                                   "game_gone": t, "end": t + 500, "why": "tail over"},
                     "items": {"balance_auec": {"v": 1284350, "t": t, "s": t - 50_000},
                               "vehicle_class": {"v": "MISC_Prospector", "t": t, "s": t - 40_000},
                               "fuel_hydrogen_frac": {"v": 0.14, "t": t - 1000, "s": t - 30_000}}}
        folder = cls.scene.inst.data / "record"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "last.json").write_text(json.dumps(last_json), encoding="utf-8")
        cls.scene.start()
        cls.edge = PB.Edge(PB.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(PB.EDIT, "window.__edit = (p) => { window.__raw = JSON.parse(JSON.stringify(p)); return p; };"))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && document.getElementById('view-host').className === 'v v--idle'"
                             " && !!document.querySelector('#view-host .lastk')", 20):
            raise AssertionError("the page drew no Last known block from the service's payload")

    def test_the_block_from_the_payload(self):
        b = self.page.js("window.__raw.board")
        self.assertIsNotNone(b.get("last"), "the service sent `last`")
        self.assertEqual(b["model"]["last_known"], b["last"], "the idle model's copy is the top-level one")
        self.assertIsInstance(b["model"].get("last"), str, "the hello's since line keeps its key")
        got = self.page.js(READ)
        self.check(b["last"], got)
        self.assertEqual(got["block"]["bal"]["num"], "1,284,350")
        self.assertEqual(got["block"]["ship"]["rows"][0]["v"], "14%")
        self.assertIn("lastk__row--warn", got["block"]["ship"]["rows"][0]["cls"], "the band's tone for 14 %")
        self.assertFalse(self.page.js(CELL)["shown"], "with no game, no aUEC cell")


if __name__ == "__main__":
    unittest.main()
