"""Stage AC3 part L (dashboard/UPDATES.md phase 5, §7.9, §7.12, §7.13, UP-R42, UP-R45; rulings U124, U125;
design/updates/crafting/CRAFTING.md, "Layout": Now, Idle; the AC3 brief's "THE DESIGN", part L): Now's and Idle's
new lines, each drawn only when its key is there.

- Now's `health`: Combat's own injury line (one function, `healthLine`, which both views call: Combat's block keeps its
  markup), a block of its own right after the top row, at `data-cut` 3.1;
- Now's `crafts`: a line each in the "Picked" block's list (the icon `doc`, one line, whole in the title), then "+N more"
  with the model's `more` alone; the lines and their "+N more" one kind (`data-group` "crafts") at 6.7, a gain from the
  tables (`data-fresh`: back only when nothing more important stays dropped); with no ore or
  place picked, the block holds the craft lines alone with no "as of" (and is the kind itself, so it never stands empty);
- the top row's box the same with and without the two keys; the fullest Now (`n3`) giving way in the design's order:
  in every frame where anything of Now is gone, the craft lines are among it, and the injury line and the contract stand;
- Idle's `fleet`: the block between "Last known" and the bottom row, a row's mark by its state (check, x, ship; the
  title "Retrieved", "Destroyed", "Seen"), the ship, the text; no row toned (a destroyed row's mark and text have a seen
  row's computed colors); rows past the third at 3.5 and rows 2 and 3 at 2.5, under "Last session" (the user's choice
  of Dec 10, 7:36 PM), counted on "+N more" with the model's `more`; a text of a
  60-character place on two lines, whole, its time not clipped; "Last session" without its "Ships" entry while the block
  is drawn, with it when `fleet` is null or missing; a Now model with a `fleet` key draws no fleet row;
- the frames: `n1`, `n2`, `n3` (in a seat) and their `-bare` twins, `i1`, `i2`, `i3`, each in the four frames at the
  design's regions: no text under 18 px, nothing past its box, the view never scrolling, and the counts the design
  sets as targets (`cr` 2/2 and "+3 more" on `n1`, `fl` 3/3 on `i1`, six rows and "+2 more" with nothing gone on `i2`
  in P-off, no fewer than three rows anywhere; the long row's text on two lines in portrait, where it does not fit one,
  and whole in every frame);
- the longest Idle (test_page_last's longest "Last known", in one column, and six rows) at L-on and lower: no scroll at
  the design's 891 px, nor wherever a row the fit may take is still drawn, and the rows giving way last-first: rows 4 to
  6 and "Last session" before row 3, row 3 before row 2, the first row never (test_page_last's frames test holds the
  service's own longest Idle, which scrolled 15 px at L-on before the fold).

Every model is invented here (the design's screens, `build.py`'s data, worded as AC2a's and AC2b's models word them).
One service on run_a.log; skips without Edge. With `AC3_CAPTURES` naming a folder the frames test writes each capture
there (`n1_P-on.png`, `i2_L-off.png`, ...), and with `AC3_MEASURED` naming a file the measured figures.

Run: `python -m unittest discover -s dashboard/tests -p "test_page_now_idle_lines.py"`.
"""
import json
import os
import time
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_browser as T
import test_page_last as TPL

# `__ni.show(view, model, timers)`: `view` drawn from `model` as if it came by itself, and the board's timers `timers`
# when given; a string "NOW+n" or "NOW-n" is the page's clock plus or minus n ms, read when it is shown
NI_FEED = r"""
(() => {
  window.__ni = { show: async (view, model, timers) => {
    const g = window.__trk;
    const c = (g.last && JSON.parse(g.last).clock) || {};
    const now = typeof c.virtual === "number" ? c.virtual + (Date.now() - c.real) * (c.rate || 1) : Date.now();
    const fix = (x) => JSON.parse(JSON.stringify(x), (k, v) => typeof v === "string" && /^NOW[+-][0-9]+$/.test(v) ? now + Number(v.slice(3)) : v);
    const m = fix(model), tm = timers ? fix(timers) : null;
    g.edit = (p) => {
      if (p.board) {
        p.board.view = Object.assign({}, p.board.view, { name: view, picked: false, auto: view });
        p.board.model = JSON.parse(JSON.stringify(m));
        if (tm) p.board.timers = JSON.parse(JSON.stringify(tm));
      }
      return p;
    };
    if (g.last && g.fn) g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) });
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  } };
})();
"""

# the view in a frame: the region, faults, and what is drawn of each new line and of the blocks around them
MEASURE = r"""
(() => {
  const v = document.getElementById("view"), host = document.getElementById("view-host");
  const drawn = (n) => !!n && n.getClientRects().length > 0 && !n.closest(".is-cut");
  const vr = v.getBoundingClientRect(), cs = getComputedStyle(v);
  const inner = { left: vr.left + parseFloat(cs.paddingLeft), right: vr.right - parseFloat(cs.paddingRight) };
  const past = [], small = [];
  const name = (el) => (typeof el.className === "string" ? el.className : el.tagName) + ": " + el.textContent.trim().slice(0, 30);
  for (const el of host.querySelectorAll("*")) {
    if (el.closest("svg") || !drawn(el)) continue;
    if (Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(el).fontSize) < 17.99) small.push(name(el));
    const b = el.getBoundingClientRect();
    if (b.width && (b.right > inner.right + 0.5 || b.left < inner.left - 0.5 || b.bottom > vr.bottom + 0.5)) past.push(name(el));
  }
  const all = (sel) => Array.from(host.querySelectorAll(sel));
  const cnt = (sel) => [all(sel).filter(drawn).length, all(sel).length];
  const one = (sel) => { const n = host.querySelector(sel); return n ? drawn(n) : null; };
  const lines = (sel) => all(sel).filter((n) => drawn(n) && !n.hidden).map((n) => n.textContent);
  const gone = new Set();
  for (const n of all("[data-cut]")) {
    if (!n.classList.contains("is-cut") || (n.parentElement && n.parentElement.closest(".is-cut"))) continue;
    const cls = n.className.split(" ").filter((c) => c && c !== "blk" && c !== "is-cut")[0];
    gone.add(n.dataset.group !== undefined ? "kind " + n.dataset.group : cls || n.tagName + ": " + n.textContent.trim().slice(0, 14));
  }
  const listed = (label) => all(".idle__last .list > li").filter((li) => { const b = li.querySelector(":scope > b"); return b && b.textContent === label; });
  const rows = all(".fleet__t").filter(drawn).map((el) => {
    const r = document.createRange(); r.selectNodeContents(el);
    const tops = new Set(Array.from(r.getClientRects()).map((x) => Math.round(x.top)));
    const txt = el.firstChild, eb = el.getBoundingClientRect();
    let end = true;
    if (txt && txt.nodeType === 3 && txt.length > 15) {
      const e = document.createRange(); e.setStart(txt, txt.length - 15); e.setEnd(txt, txt.length);
      for (const x of e.getClientRects()) if (x.bottom > eb.bottom + 0.5 || x.right > eb.right + 0.5) end = false;
    }
    const ship = el.parentElement.querySelector(".fleet__ship");
    return { text: el.textContent, lines: tops.size, clipped: el.scrollHeight > el.clientHeight + 1, end: end,
             ship: ship.textContent, shipCut: ship.scrollWidth > ship.clientWidth + 1 };
  });
  return { region: [Math.round(vr.width), Math.round(vr.height)], past: past, small: small,
           scrolls: v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1,
           cr: cnt(".hlist__craft"), crmore: lines(".hlist__more"), health: one(".now__health"), con: one(".now__contract"),
           here: one(".hblk--here"), picked: one(".hblk--picked"), timers: one(".now__timers"),
           fl: cnt(".fleet__row"), fmore: lines(".fleet__more"), rows: rows, notes: cnt(".idle__next .note"),
           last: one(".idle__last"), lastPicked: listed("Picked").filter(drawn).length, ships: listed("Ships").length,
           gone: Array.from(gone) };
})()
"""

# the longest Idle at a height: each fleet row given way or not, "Last session" gone, the scroll, the fleet's "+N more"
FOLD = r"""
(() => {
  const v = document.getElementById("view"), host = document.getElementById("view-host");
  const last = host.querySelector(".idle__last"), more = host.querySelector(".fleet__more");
  return { rows: Array.from(host.querySelectorAll(".fleet__row")).map((r) => r.classList.contains("is-cut")),
           last: !last || last.classList.contains("is-cut"), long: !!host.querySelector(".lastk--long"),
           scrolls: v.scrollHeight > v.clientHeight + 1, more: more && !more.hidden ? more.textContent : "",
           over: [v.scrollHeight, v.clientHeight], gone: Array.from(host.querySelectorAll(".is-cut, .is-hollow")).map((n) => n.className) };
})()
"""

# ------------------------------------------------------------------ the design's screens (build.py's data)
NAME40 = "Example Heavy Quantum Drive Mark Six Two"
RMC = "Recycled Material Composite"
CR = ["Example Drive: Agricium 4.28 SCU, Tungsten 1.7 SCU", "%s: %s 12.5 SCU, Laranite 2.1 SCU" % (NAME40, RMC)]
HEALTH = "Severe injury: left arm, tier 2"
PICKED = {"ores": "Laranite 600+, Titanium", "place": "Place: Lyria (picked 4:04 PM)", "asof": "4:12 PM"}
PLACE = "Example Mining Outpost"
TIMER = {"id": "t1", "kind": "refinery", "label": "Laranite", "where": "Example Refinery Station", "where_short": "ERS",
         "text": "ready at 4:54 PM", "state": "running", "started_ms": "NOW-1800000", "ready_ms": "NOW+2530000", "source": "log"}
OTHER = {"id": "t2", "kind": "quick", "label": "Example timer", "where": None, "where_short": None, "text": "ready at 4:30 PM",
         "state": "running", "started_ms": "NOW-600000", "ready_ms": "NOW+1085000", "source": "quick"}


def now(crafts=None, more=3, health=None, picked=True, contract=False, timer=False, here=False, **extra):
    """A Now model of the design's screens: the place from the log, and the parts asked for."""
    m = {"view": "now", "next": None, "steps": [], "location": {"name": PLACE, "short": PLACE, "body": "Example Moon"},
         "timer": TIMER if timer else None, "here": None, "materials": None, "contract": None, "notes": [],
         "picked": dict(PICKED) if picked else None, "crafts": {"lines": list(crafts), "more": more} if crafts else None,
         "health": health}
    if contract:
        c = T.sent_contract("Kill the Example Outlaw near Example Moon", "Ship bounty")
        c.update(giver="Bounty Hunters Guild", title="Kill the Example Outlaw near Example Moon", reward="18,250")
        m["contract"] = c
    if here:
        m["here"] = {"place": PLACE, "from": "log", "lines": ["Rocks here: Iron, Quartz, Laranite", "Refinery: Laranite +3% (Oct 24)",
                                                              "Buys Titanium at 9,400 (Nov 26)"], "parts": None}
    m.update(extra)
    return m


PL60 = "Example Deep Space Refinery and Trade Station Seven Annex B2"
LONG = "Seat left at %s, Nov 30, 3:05 PM" % PL60[:60]
FLEET3 = [("Drake Golem OX", "Seat left at Example Station, Nov 30, 3:05 PM", "seen"),
          ("Origin M80", "Retrieved at Example City, Nov 29, 6:40 PM", "retrieved"),
          ("Anvil C8R Pisces Rescue", "Destroyed, Nov 28, 9:12 PM", "destroyed")]
FLEET6 = [("Anvil C8R Pisces Rescue", LONG, "seen"), ("Drake Golem OX", "Stored at Example Station, Nov 30, 2:41 PM", "seen"),
          ("Origin M80", "Retrieved at Example City, Nov 29, 6:40 PM", "retrieved"),
          ("Anvil Liberator", "Quantum route set, Nov 29, 5:02 PM", "seen"),
          ("Drake Golem Teach's Special", "Destroyed, Nov 28, 9:12 PM", "destroyed"),
          ("Argo MOLE", "Seen at Example City, Nov 27, 8:15 PM", "seen")]
PICKED_LINE = "Laranite 600+, Titanium · place: Lyria (picked Nov 30, 4:04 PM) · craft: Example Drive, Example Rifle"


def fleet(rows, more=0):
    return {"rows": [{"ship": s, "text": x, "state": st} for s, x, st in rows], "more": more}


def idle(fl=None, picked=None, place60=False, drop=False):
    """An Idle model of the design's screens; `fl` the `fleet` key (None: null), `drop`: no `fleet` key at all."""
    pl = "Area 18, %s, Example Moon, Example City" % (PL60 if place60 else "Example Station")
    lists = [{"label": "Places", "text": pl, "ok": False},
             {"label": "Ships", "text": "Drake Golem OX, Origin M80, Anvil C8R Pisces Rescue", "ok": False}]
    if picked:
        lists.append({"label": "Picked", "text": picked, "ok": False})
    lists.append({"label": "Waiting", "text": "Laranite at Example Refinery Station: Work order complete at 12:40 PM", "ok": True})
    m = {"view": "idle", "title": "Nothing running", "last": "Last session Mon, Nov 30 · 1:42 PM to 3:40 PM",
         "facts": [{"value": v, "label": w} for v, w in (("1:58", "played"), ("4", "places"), ("1", "contracts done"),
                                                         ("147,200", "aUEC from sales"), ("0", "deaths"))],
         "last_known": {"when_ms": 1796850711300, "when_text": "3:40 PM", "cut_short": False,
                        "balance": {"text": "1,284,350", "as_of": "3:40 PM"},
                        "ship": {"name": "Drake Golem OX", "as_of": "3:38 PM",
                                 "fuel": {"text": "74%", "fill": 0.74, "tone": None, "as_of": "3:38 PM"}, "qt_fuel": None}},
         "next": None, "notes": ["Switch on the AB6 base before you start the game"], "lists": lists, "fleet": fl}
    if drop:
        del m["fleet"]
    return m


# the screens: (view, model, board timers)
SCREENS = {
    "n1": ("now", now(CR), None),
    "n2": ("now", now(health=HEALTH, picked=False), None),
    "n3": ("now", now(CR, health=HEALTH, contract=True, timer=True, here=True), [TIMER, OTHER]),
    "i1": ("idle", idle(fleet(FLEET3)), None),
    "i2": ("idle", idle(fleet(FLEET6, 2), picked=PICKED_LINE, place60=True), None),
    "i3": ("idle", idle(None, picked=PICKED_LINE), None),
}
FRAMES = (("P-on", 1080, 1920, "on"), ("P-off", 1080, 1920, "off"), ("L-on", 1920, 1080, "on"), ("L-off", 1920, 1080, "off"))
REGIONS = {"seat": {"P-on": 1006, "P-off": 1486, "L-on": 811, "L-off": 811},      # THE DESIGN's regions (px high)
           "bare": {"P-on": 1103, "P-off": 1583, "L-on": 864, "L-off": 864},
           "idle": {"P-on": 1103, "P-off": 1583, "L-on": 891, "L-off": 891}}


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class NowIdleLinesInTheBrowser(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z")
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(T.GUARD, T.TRK_FEED, NI_FEED))
        cls.addClassCleanup(cls.page.close)
        cls.page.call("Page.bringToFront")
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")

    # --- helpers
    def show(self, view, m, timers=None):
        self.page.js("window.__ni.show(%s, %s, %s)" % (json.dumps(view), json.dumps(m), json.dumps(timers)))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--%s'" % view, 10), view)
        time.sleep(0.35)

    def js(self, s):
        return self.page.js(s)

    def region(self, frame, want):
        """The window of `frame` as tall as gives a view region `want` px high; the region."""
        _, w, hh, term = next(f for f in FRAMES if f[0] == frame)
        self.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        got = None
        for _ in range(8):
            self.page.size(w, hh)
            time.sleep(0.3)
            got = self.js("(() => { const r = document.getElementById('view').getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; })()")
            if got[1] == want:
                return got
            hh += want - got[1]
        return got

    def setUp(self):
        self.page.call("Page.reload")
        self.assertTrue(self.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk && !!window.__trk.last", 20))
        self.page.size(1080, 1920)
        self.js("document.documentElement.dataset.terminal = 'off'")
        self.js("window.__trk.errs = []")

    def tearDown(self):
        self.assertEqual(self.js("window.__trk.errs"), [], "no error on the page")
        self.assertEqual(self.js("window.__guard.markup"), [], "no markup from text")

    # --- Now: the craft lines
    def test_now_crafts(self):
        self.show("now", now(CR))
        got = self.js("""(() => { const p = document.querySelector('#view-host .hblk--picked');
          return { lines: Array.from(p.querySelectorAll('.hlist__craft')).map((li) => [li.textContent, li.querySelector('span').title,
                     li.querySelector('svg use').getAttribute('href'), li.dataset.cut, li.dataset.group, li.dataset.fresh,
                     li.querySelector('span').className]),
                   more: Array.from(p.querySelectorAll('.hlist__more')).map((li) => [li.textContent, li.dataset.cut, li.dataset.group, li.dataset.fresh]),
                   order: Array.from(p.querySelectorAll('.hlist > li')).map((li) => li.className || li.querySelector('svg use').getAttribute('href')),
                   asof: Array.from(p.querySelectorAll('.hblk__h .asof')).map((n) => n.textContent),
                   cut: p.dataset.cut, group: p.dataset.group === undefined ? null : p.dataset.group }; })()""")
        self.assertEqual(got["lines"], [[x, x, "#i-doc", "6.7", "crafts", "", "clamp1"] for x in CR], "a line each, whole in the title")
        self.assertEqual(got["more"], [["+3 more", "6.7", "crafts", ""]], "+N more: the model's more alone, of the kind")
        self.assertEqual(got["order"], ["#i-pick", "#i-pin", "hlist__craft", "hlist__craft", "hlist__more"], "after the ore and place lines")
        self.assertEqual((got["asof"], got["cut"], got["group"]), (["4:12 PM"], "6", None), "the block's own as of and level")
        # no more: no "+N more" line
        self.show("now", now(CR, more=0))
        self.assertEqual(self.js("document.querySelectorAll('#view-host .hlist__more').length"), 0)
        # no ore or place picked: the block holds the craft lines alone, with no "as of", and is the kind itself
        self.show("now", now(CR, picked=False))
        alone = self.js("""(() => { const p = document.querySelectorAll('#view-host .hblk--picked');
          return p.length !== 1 ? p.length : { lis: Array.from(p[0].querySelectorAll('.hlist > li')).map((li) => li.className),
            asof: p[0].querySelectorAll('.asof').length, cut: p[0].dataset.cut, group: p[0].dataset.group,
            inner: p[0].querySelectorAll('[data-cut]').length, fresh: p[0].dataset.fresh !== undefined }; })()""")
        self.assertEqual(alone, {"lis": ["hlist__craft", "hlist__craft", "hlist__more"], "asof": 0, "cut": "6.7", "group": "crafts", "inner": 0,
                                 "fresh": True})
        # null and missing: no craft line, the block as before
        base = now(CR)
        for m in (dict(base, crafts=None), {k: v for k, v in base.items() if k != "crafts"}):
            self.show("now", m)
            self.assertEqual(self.js("""(() => [document.querySelectorAll('#view-host .hlist__craft, #view-host .hlist__more, #view-host [data-group=crafts]').length,
                Array.from(document.querySelectorAll('#view-host .hblk--picked .hlist > li')).length])()"""), [0, 2])
        bare = now(None, picked=False)
        for m in (bare, {k: v for k, v in bare.items() if k != "crafts"}):
            self.show("now", m)
            self.assertEqual(self.js("document.querySelectorAll('#view-host .hblk--picked').length"), 0, "no Picked block")

    # --- Now: the injury line, Combat's own
    def test_now_health(self):
        self.show("now", now(None, health=HEALTH, picked=False))
        got = self.js("""(() => { const host = document.getElementById('view-host'), n = host.querySelector('[data-key=health]');
          return n && { first: host.children[0].dataset.key, second: host.children[1].dataset.key, tag: n.tagName, cls: n.className,
                        cut: n.dataset.cut, html: n.innerHTML, text: n.textContent }; })()""")
        self.assertIsNotNone(got, "the injury line")
        self.assertEqual((got["first"], got["second"]), ("top", "health"), "right after the top row")
        self.assertEqual((got["tag"], got["cls"], got["cut"]), ("P", "blk act__next act__next--warn now__health", "3.1"))
        self.assertEqual(got["text"], "Health" + HEALTH)
        now_html = got["html"]
        bare = now(None, picked=False)
        for m in (bare, {k: v for k, v in bare.items() if k != "health"}):
            self.show("now", m)
            self.assertEqual(self.js("document.querySelectorAll('#view-host [data-key=health], #view-host .now__health').length"), 0)
        # Combat draws the same line, its block as it was (no level, no Now class)
        cm = T.sent_combat("Destroy the made-up target")
        cm["health"] = HEALTH
        self.show("combat", cm)
        cb = self.js("""(() => { const n = document.querySelector('#view-host [data-key=health]');
          return n && { tag: n.tagName, cls: n.className, cut: n.dataset.cut === undefined ? null : n.dataset.cut, html: n.innerHTML }; })()""")
        self.assertEqual((cb["tag"], cb["cls"], cb["cut"]), ("P", "blk act__next act__next--warn", None))
        self.assertEqual(cb["html"], now_html, "one line, the same markup in both views")
        self.assertIn('<span class="cap">Health</span><span class="clamp2" title="%s">%s</span>' % (HEALTH, HEALTH), cb["html"])

    # --- Now: the top row's box with and without the two keys
    def test_now_top_row_stays(self):
        box = "(() => { const r = document.querySelector('#view-host .now__top').getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()"
        self.show("now", now(None, timer=True), [TIMER])
        before = self.js(box)
        self.show("now", now(CR, health=HEALTH, timer=True), [TIMER])
        self.assertEqual(self.js("document.querySelectorAll('#view-host .now__health, #view-host .hlist__craft').length"), 3)
        self.assertEqual(self.js(box), before, "the top row's box")

    # --- Idle: the fleet block
    def test_idle_fleet(self):
        self.show("idle", idle(fleet(FLEET3)))
        got = self.js("""(() => { const host = document.getElementById('view-host'), f = host.querySelector('.fleet');
          const st = (el) => getComputedStyle(el).color;
          return { keys: Array.from(host.children).map((n) => n.dataset.key), aria: f.getAttribute('aria-label'),
                   head: Array.from(f.querySelectorAll(':scope > .label > *')).map((n) => [n.className, n.textContent]),
                   rows: Array.from(f.querySelectorAll('.fleet__row')).map((r) => [r.className, r.querySelector('.fleet__m').title,
                     r.querySelector('.fleet__m use').getAttribute('href'), r.querySelector('.fleet__ship').textContent,
                     r.querySelector('.fleet__ship').title, r.querySelector('.fleet__t').textContent, r.querySelector('.fleet__t').title,
                     r.dataset.cut === undefined ? null : r.dataset.cut]),
                   colors: Array.from(f.querySelectorAll('.fleet__row')).map((r) => [st(r.querySelector('.fleet__m')), st(r.querySelector('.fleet__m svg')),
                     st(r.querySelector('.fleet__ship')), st(r.querySelector('.fleet__t'))]),
                   more: f.querySelector('.fleet__more').hidden,
                   lists: Array.from(host.querySelectorAll('.idle__last .list > li > b')).map((b) => b.textContent) }; })()""")
        self.assertEqual(got["keys"], ["hello", "facts", "last", "fleet", "bottom"], "between Last known and the bottom row")
        self.assertEqual(got["aria"], "Fleet")
        self.assertEqual(got["head"], [["cap", "Fleet"], ["asof", "The last the log saw of each ship"]])
        mark = {"seen": ("Seen", "#i-ship"), "retrieved": ("Retrieved", "#i-check"), "destroyed": ("Destroyed", "#i-x")}
        self.assertEqual(got["rows"], [["fleet__row fleet__row--%s" % st, mark[st][0], mark[st][1], s, s, x, x, cut]
                                       for (s, x, st), cut in zip(FLEET3, (None, "2.5", "2.5"))])
        self.assertEqual(len(set(map(tuple, got["colors"]))), 1, "no row toned: %s" % got["colors"])
        self.assertTrue(got["more"], "no +N more with none left out")
        self.assertEqual(got["lists"], ["Places", "Waiting"], "no Ships entry beside the block")
        # any other state word: the ship mark, "Seen"
        self.show("idle", idle(fleet([("Origin M80", "Seen at Example City, Nov 27, 8:15 PM", "aboard")])))
        self.assertEqual(self.js("(() => { const r = document.querySelector('#view-host .fleet__row'); return [r.className, r.querySelector('.fleet__m').title, r.querySelector('use').getAttribute('href')]; })()"),
                         ["fleet__row fleet__row--seen", "Seen", "#i-ship"])
        # six rows and +2 more: rows 4 to 6 at 3.5, rows 2 and 3 at 2.5, counted with the model's more
        self.show("idle", idle(fleet(FLEET6, 2)))
        self.assertEqual(self.js("Array.from(document.querySelectorAll('#view-host .fleet__row')).map((r) => r.dataset.cut === undefined ? null : r.dataset.cut)"),
                         [None, "2.5", "2.5", "3.5", "3.5", "3.5"])
        self.assertEqual(self.js("document.querySelector('#view-host .fleet__more').textContent"), "+2 more")
        # null, missing, or no row: no block, the Ships entry drawn as before
        for m in (idle(None), idle(drop=True), idle(fleet([])), idle({"rows": [{"ship": None, "text": "x", "state": "seen"}], "more": 0})):
            self.show("idle", m)
            self.assertEqual(self.js("[document.querySelectorAll('#view-host .fleet').length, Array.from(document.querySelectorAll('#view-host .idle__last .list > li > b')).map((b) => b.textContent)]"),
                             [0, ["Places", "Ships", "Waiting"]])
        # a Now model with a fleet key draws no fleet row
        self.show("now", now(CR, fleet=fleet(FLEET3)))
        self.assertEqual(self.js("document.querySelectorAll('#view-host .fleet, #view-host .fleet__row').length"), 0)

    # --- Idle at its longest: rows 2 and 3 fold last (the user's choice of Dec 10, 7:36 PM)
    def test_longest_idle_folds(self):
        m = idle(fleet([FLEET6[1], FLEET6[0]] + FLEET6[2:], 2), picked=PICKED_LINE, place60=True)   # the long row second
        # test_page_last's longest values (its balance past 11 characters: "Last known" in one column), no plan and no note
        m.update(last_known=TPL.LONGEST, next=None, notes=[])
        folded = set()
        for want in (891, 851, 811, 771, 731):
            with self.subTest(height=want):
                self.region("L-on", want)
                self.show("idle", m)
                self.assertEqual(self.region("L-on", want)[1], want, "the region")
                time.sleep(0.4)
                r = self.js(FOLD)
                self.assertTrue(r["long"], "Last known in one column")
                rows = r["rows"]
                self.assertFalse(rows[0], "the first row never gives way")
                if rows[1]:
                    self.assertTrue(rows[2], "row 3 before row 2: %s" % rows)
                if rows[2]:
                    self.assertTrue(all(rows[3:]) and r["last"], "rows 4 to 6 and Last session before row 3: %s" % r)
                self.assertEqual(r["more"], "+%d more" % (sum(rows) + 2), "counted with the model's more")
                if want == 891 or not rows[1]:
                    # at the design's region, and wherever a row the fit may take is still drawn, the view fits
                    self.assertFalse(r["scrolls"], "the view never scrolls: %s" % r)
                folded.update(i for i in (1, 2) if rows[i])
        self.assertEqual(folded, {1, 2}, "rows 2 and 3 each gave way in some height")

    # --- the frames
    def test_the_frames(self):
        caps, measured = os.environ.get("AC3_CAPTURES"), os.environ.get("AC3_MEASURED")
        out = []
        sids = ([(s, s, "seat") for s in ("n1", "n2", "n3")] + [(s + "-bare", s, "bare") for s in ("n1", "n2", "n3")]
                + [(s, s, "idle") for s in ("i1", "i2", "i3")])
        for sid, base, regions in sids:
            view, m, timers = SCREENS[base]
            for frame, _, _, _ in FRAMES:
                with self.subTest(screen=sid, frame=frame):
                    want = REGIONS[regions][frame]
                    self.region(frame, want)
                    self.show(view, m, timers)
                    got = self.region(frame, want)
                    self.assertEqual(got[1], want, "the region")
                    time.sleep(0.4)
                    r = self.js(MEASURE)
                    if caps:
                        Path(caps).mkdir(parents=True, exist_ok=True)
                        self.page.screenshot(str(Path(caps) / ("%s_%s.png" % (sid, frame))))
                    out.append("%s %s region %s cr %d/%d crmore %s health %s con %s here %s picked %s timers %s fl %d/%d fmore %s "
                               "notes %d/%d last %s lastPicked %s ships %s gone %s rows %s"
                               % (sid, frame, r["region"], *r["cr"], r["crmore"], r["health"], r["con"], r["here"], r["picked"],
                                  r["timers"], *r["fl"], r["fmore"], *r["notes"], r["last"], r["lastPicked"], r["ships"], r["gone"],
                                  [(x["lines"], x["clipped"], x["end"], x["shipCut"]) for x in r["rows"]]))
                    self.assertEqual(r["small"], [], "nothing under 18 px")
                    self.assertEqual(r["past"], [], "nothing past its box")
                    self.assertFalse(r["scrolls"], "the view never scrolls")
                    if base == "n1":
                        self.assertEqual(r["cr"], [2, 2], "two craft lines")
                        self.assertEqual(r["crmore"], ["+3 more"])
                    if base == "n2":
                        self.assertTrue(r["health"], "the injury line")
                    if base == "n3":
                        self.assertTrue(r["health"] and r["con"], "the injury line and the contract stand")
                        if r["gone"]:
                            self.assertIn("kind crafts", r["gone"], "the craft lines are among what gave way")
                        if r["cr"][0]:
                            self.assertEqual(r["crmore"], ["+3 more"], "the kind whole")
                    if view == "idle":
                        self.assertEqual(r["ships"], 1 if base == "i3" else 0, "the Ships entry exactly without the block")
                        for x in r["rows"]:
                            self.assertFalse(x["clipped"] or not x["end"] or x["shipCut"], "a row whole: %s" % x)
                            self.assertLessEqual(x["lines"], 2, x["text"])
                    if base == "i1":
                        self.assertEqual(r["fl"], [3, 3])
                    if base == "i2":
                        self.assertGreaterEqual(r["fl"][0], 3, "no fewer than three rows")
                        long = [x for x in r["rows"] if x["text"] == LONG]
                        self.assertEqual([x["ship"] for x in long], ["Anvil C8R Pisces Rescue"], "the long row drawn, its ship whole")
                        if frame.startswith("P"):
                            self.assertEqual(long[0]["lines"], 2, "the long text on two lines in portrait")
                        if frame == "P-off":
                            self.assertEqual((r["fl"], r["fmore"], r["gone"]), ([6, 6], ["+2 more"], []), "six rows, +2 more, nothing gone")
                    if base == "i3":
                        self.assertEqual(r["fl"], [0, 0])
        if measured:
            Path(measured).write_text("\r\n".join(out) + "\r\n", encoding="utf-8")
        self.page.size(1080, 1920)
        self.js("document.documentElement.dataset.terminal = 'off'")


if __name__ == "__main__":
    unittest.main()
