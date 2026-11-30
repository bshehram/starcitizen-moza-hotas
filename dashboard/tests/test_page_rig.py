"""The rig reference section of the page (PLAN §4 item 18), in headless Edge over the DevTools
protocol, showing a real service instance (test_page_browser's `Scene`) and the real
`web/rig/rig.json` and images.

What is checked:
- Nothing of the section is fetched before it is opened; then rig.json and only the shown page's
  image. It opens with one click on the switcher in landscape and portrait, terminal on and off,
  and goes back to Live with one click.
- The page's model holds every row of rig.json (`_meta.counts.rows`), each on its view's page, and
  every numbered row has one mark per button on its page, carrying the number.
- Under each filter every row is drawn as the schema's reading rule says (RIG.md, "Reading a
  page filter", written again here in Python): changes or own job cyan, does nothing gray,
  unknown as keeping its job, unbound dim; a control live only in missile or scan mode carries
  that mode's name under Flight; the filter's label names the knob detents.
- Real pointer events: a row rings its mark and a mark its row; a click opens the row with its job
  in every mode; a filter; a Find query (words and a number) and a result opened on its page.
- No computed type under 18 px in any page, filter, opened row or Find query, in the four shapes;
  the view never overflows its region.
- The head's parts (each tab, Find, the key's entries, the filter's label and buttons) never
  intersect and never leave the section, on every page under every filter, in the four shapes and
  the 2560x1300 tab with the terminal on and off.
- Every number drawn over a diagram sits on its mark (rig.json's `discs`), within 2.5 px.
- It stays open, unchanged, through a change of context on the live side; it never changes
  while nothing is done to it (the one-second tick does not touch it); the diagram refits when
  something above the view takes height.
- The diagram is its PNG as a CSS mask over a box in the text color (the base color,
  design/theme/THEME.md): the box has the art's size, its image is answered 200, and it is lit
  exactly where the image is; a masked box with nothing to draw paints nothing.

Skipped when Edge is not installed (set SCDASH_EDGE)."""
import json
import math
import re
import subprocess
import sys
import time
import unittest

import scdash_testlib as lib
import test_page_browser as T

RIG = json.loads((lib.DASHBOARD / "web" / "rig" / "rig.json").read_text(encoding="utf-8"))
ROWS = {r["id"]: r for r in RIG["rows"]}
FILTERS = ("all", "flight", "mining", "salvage")
SHAPES = ((1920, 1080, "on"), (1920, 1080, "off"), (1080, 1920, "on"), (1080, 1920, "off"))
UNTIL_MINING = "2026-11-26T23:23:00.000Z"        # run_a.log at the ARC-L4 field: the Mining view

# The numbers drawn over the diagram: each one's center, from the art's corner.
# The page shown is `id` and its art has been fitted: a size, and the scale fit() sets.
FITTED = r"""
window.scdash.rig().state.page === %s && (() => {
  const a = document.querySelector(".rig .dg__art");
  return !!(a && a.dataset.scale && a.getBoundingClientRect().width > 0);
})()
"""

DISCS = r"""
(() => {
  const art = document.querySelector(".rig .dg__art"), ar = art.getBoundingClientRect();
  return { s: +art.dataset.scale || 1, z: parseFloat(getComputedStyle(document.documentElement).zoom) || 1,
           discs: Array.from(document.querySelectorAll(".rig .dn")).map((n) => { const r = n.getBoundingClientRect();
             return { k: n.dataset.key, t: n.textContent.trim(), cx: r.left + r.width / 2 - ar.left, cy: r.top + r.height / 2 - ar.top }; }) };
})()
"""

# The head's parts as drawn, and every pair that intersects or part that leaves the section.
HEAD_OVERLAPS = r"""
(() => {
  const sec = document.querySelector(".rig").getBoundingClientRect();
  const parts = [];
  const name = (n) => n.matches(".tab") ? "tab " + n.dataset.page : n.matches(".mode") ? "filter " + n.dataset.mode
                    : n.matches(".rmk") ? "key " + n.textContent.trim() : "filter label";
  for (const n of document.querySelectorAll(".rig__head .tab, .rig__head .legend .rmk, .rig__head .modes__k, .rig__head .mode")) {
    const r = n.getBoundingClientRect();
    if (r.width && r.height) parts.push([name(n), r]);
  }
  const out = [];
  if (parts.length < 14) out.push("only " + parts.length + " parts drawn");
  const T = 1.5;                       // neighbors share a 1 px border (margin-left: -1px)
  for (const [k, r] of parts) {
    if (r.left < sec.left - 1 || r.right > sec.right + 1 || r.top < sec.top - 1 || r.bottom > sec.bottom + 1)
      out.push(k + " leaves the section");
  }
  for (let i = 0; i < parts.length; i++) for (let j = i + 1; j < parts.length; j++) {
    const a = parts[i][1], b = parts[j][1];
    const x = Math.min(a.right, b.right) - Math.max(a.left, b.left), y = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    if (x > T && y > T) out.push(parts[i][0] + " and " + parts[j][0] + " overlap by " + Math.round(x) + " x " + Math.round(y) + " px");
  }
  return out;
})()
"""


def kind(row, f):
    """The schema's reading rule: what a row is under a filter."""
    if row.get("unbound"):
        return "unbound"
    if f == "all":
        return "all"
    modes = RIG["live_modes"][f]
    st = row["modes"]
    first = next((m for m in modes if st[m] in ("primary", "variant")), None)
    if first:
        if st[first] == "variant":
            return "change"
        return "keep" if st["combat"] == "primary" or f == "flight" else "own"
    if any(st[m] == "unknown" for m in modes):
        return "keep"                             # drawn as keeping its job
    return "none"


def css_kind(classes):
    c = set(classes.split())
    if "rr--unbound" in c:
        return "unbound"
    if "rr--em" in c:
        return "em"
    if "rr--quiet" in c:
        return "none"
    return "plain"


EXPECT_CSS = {"change": "em", "own": "em", "none": "none", "unbound": "unbound", "keep": "plain", "all": "plain"}


class TheFileAsThePageReadsIt(unittest.TestCase):
    def test_the_schema_and_names_the_page_relies_on(self):
        self.assertEqual(RIG["_meta"]["schema"], 2)
        js = (lib.DASHBOARD / "web" / "app.js").read_text(encoding="utf-8")
        filters = re.findall(r'\["(\w+)", "\w+"\]', re.search(r"const RIG_FILTERS = \[(.*?)\];", js).group(1))
        self.assertEqual(filters, list(FILTERS))
        self.assertEqual(sorted(RIG["live_modes"]), sorted(f for f in FILTERS if f != "all"))
        image = re.compile(re.search(r"const RIG_IMAGE = /(.*?)/;", js).group(1))
        for v in RIG["views"]:
            self.assertTrue(image.fullmatch(v["image"]), v["image"])
            for rid in v["rows"]:
                self.assertEqual(ROWS[rid]["view"], v["id"])
        self.assertEqual(sum(len(v["rows"]) for v in RIG["views"]), RIG["_meta"]["counts"]["rows"])


# ------------------------------------------------- the base color: the diagram as a mask (THEME.md)
# Two screenshots compared on a canvas in the page itself (data: images are allowed by the policy
# and do not taint a canvas): the largest channel difference inside a rectangle, and how many
# pixels are lit (brighter than a third of white) in each.
COMPARE = r"""
(async (a, b, x, y, w, h) => {
  const load = (src) => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => no(new Error("image")); i.src = src; });
  const [ia, ib] = await Promise.all([load(a), load(b)]);
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  const g = c.getContext("2d", { willReadFrequently: true });
  g.drawImage(ia, x, y, w, h, 0, 0, w, h); const da = g.getImageData(0, 0, w, h).data;
  g.clearRect(0, 0, w, h);
  g.drawImage(ib, x, y, w, h, 0, 0, w, h); const db = g.getImageData(0, 0, w, h).data;
  let worst = 0, litA = 0, litB = 0;
  for (let i = 0; i < da.length; i += 4) {
    worst = Math.max(worst, Math.abs(da[i] - db[i]), Math.abs(da[i + 1] - db[i + 1]), Math.abs(da[i + 2] - db[i + 2]));
    if (da[i] + da[i + 1] + da[i + 2] > 255) litA++;
    if (db[i] + db[i + 1] + db[i + 2] > 255) litB++;
  }
  return { worst: worst, lit_a: litA, lit_b: litB, n: w * h };
})(%s, %s, %d, %d, %d, %d)
"""
MASKED_BOX = r"""
(() => {
  const b = document.querySelector(".rig .dg__img"), a = document.querySelector(".rig .dg__art");
  const s = getComputedStyle(b), rb = b.getBoundingClientRect(), ra = a.getBoundingClientRect();
  return { tag: b.tagName, role: b.getAttribute("role"), label: b.getAttribute("aria-label") || "",
           mask: s.maskImage || s.webkitMaskImage || "", bg: s.backgroundColor,
           box: [rb.x, rb.y, rb.width, rb.height], art: [ra.x, ra.y, ra.width, ra.height] };
})()
"""
PROBE_TEXT = r"""
(() => { const el = document.createElement("i"); document.body.appendChild(el); el.style.color = "var(--c-text)";
         const c = getComputedStyle(el).color; el.remove(); return c; })()
"""
IMG_IN_PLACE = r"""
(() => {
  const box = document.querySelector(".rig .dg__img"), i = document.createElement("img");
  i.className = "t001-img";
  for (const [k, v] of [["position", "absolute"], ["inset", "0"], ["width", "100%"], ["height", "100%"],
                        ["display", "block"], ["max-width", "none"]]) i.style.setProperty(k, v);
  i.src = "/rig/grip_front.png";
  box.after(i);
  box.style.setProperty("visibility", "hidden");
  return 1;
})()
"""
EMPTY_BOXES = r"""
((boxes) => {
  if (!document.querySelector(".t001-wrap")) {
    for (const [i, left] of [[0, 0], [1, 320]]) {
      const w = document.createElement("div");
      w.className = "t001-wrap t001-w" + i;
      for (const [k, v] of [["position", "fixed"], ["left", left + "px"], ["top", "0px"], ["width", "300px"],
                            ["height", "200px"], ["background", "#000"], ["z-index", "2147483647"]]) w.style.setProperty(k, v);
      document.body.appendChild(w);
    }
  }
  if (boxes) {
    const a = document.createElement("div");
    a.className = "dg__img";
    a.style.setProperty("--art", 'url("/rig/nope.png")');
    document.querySelector(".t001-w0").appendChild(a);
    const b = document.createElement("div");
    b.className = "dg__img";
    document.querySelector(".t001-w1").appendChild(b);
  }
  return 1;
})(%s)
"""


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
class RigInTheBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = T.Scene("run_a.log", until=UNTIL_MINING, plan=T.RUN_A_PLAN, terminal=True).start()
        cls.edge = None
        try:
            cls.edge = T.Edge(T.find_edge())
            cls.page = cls.edge.new_page(cls.scene.url)
            if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
                raise AssertionError("the page drew nothing")
            if not cls.page.wait("document.getElementById('view-host').className === 'v v--mining'", 15):
                raise AssertionError("not the Mining view: %s" % cls.page.js("document.getElementById('view-host').className"))
            cls.before = cls.page.js("performance.getEntriesByType('resource').map((e) => e.name)")
            cls.page.click("#sw-rig")
            if not cls.page.wait("window.scdash.rig() !== null", 20):
                raise AssertionError("the reference did not load: %s" % cls.page.js("(document.querySelector('.rig') || {}).textContent"))
            # the first page's image is fetched after rig() answers, when its page is drawn: read the
            # list once it is in, and a moment more for anything that should not be there (review
            # T064, round 2: read at once, the image was not in it yet when the service was slow)
            cls.page.wait("performance.getEntriesByType('resource').some((e) => e.name.endsWith('/rig/grip_front.png'))", 10)
            time.sleep(T.SETTLE)
            cls.after = cls.page.js("performance.getEntriesByType('resource').map((e) => e.name)")
            cls.opened_on = cls.page.js("window.scdash.rig().state.mode")
            cls.live_mode = cls.page.js("fetch('/api/state').then((r) => r.json()).then((s) => s.board.view.mode)")
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "page", None):
                cls.page.close()
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    def setUp(self):
        p = self.page
        p.size(1920, 1080)
        p.js("document.documentElement.dataset.terminal = 'on'")
        if p.js("document.getElementById('view-host').className") != "v v--reference":
            p.click("#sw-rig")
            self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--reference'", 10))
        time.sleep(T.SETTLE)

    # helpers
    def state(self):
        return self.page.js("window.scdash.rig().state")

    def go(self, page_id):
        self.page.click('.rig .tab[data-page="%s"]' % page_id)
        self.assertTrue(self.page.wait("window.scdash.rig().state.page === %s" % json.dumps(page_id), 5))
        time.sleep(T.SETTLE)                     # a click right after a redraw is not taken

    def mode(self, f):
        if self.state()["mode"] != f:
            self.page.click('.rig .mode[data-mode="%s"]' % f)
        self.assertTrue(self.page.wait("window.scdash.rig().state.mode === %s" % json.dumps(f), 5))
        time.sleep(T.SETTLE)

    def hover(self, selector):
        x, y = self.page.center(selector)
        self.page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y, "button": "none", "buttons": 0})
        time.sleep(0.05)

    def unbusy(self):
        """Before a click that follows a change through the service: app.js change() holds every
        control (aria-busy) until the service's answer and MOVED_MS more, and drops a click before
        that. The view's class changes with the stream's message, which can come before the
        answer, so a fixed wait after the class raced it (review T064, on 1858d1f too)."""
        self.assertTrue(self.page.wait("!document.querySelector('[aria-busy]')", 10), "a control stayed busy")
        time.sleep(T.SETTLE)

    def find_query(self, text):
        p = self.page
        p.click(".rig .find__in")
        p.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
        p.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
        if text:
            p.type_text(text)
        self.assertTrue(p.wait("window.scdash.rig().state.q === %s" % json.dumps(text), 5))
        time.sleep(T.SETTLE)

    # the checks
    def test_fetched_only_when_opened_and_opens_on_the_live_mode(self):
        self.assertEqual([u for u in self.before if "/rig/" in u], [])
        rig = sorted(u.rsplit("/", 1)[1] for u in self.after if "/rig/" in u)
        self.assertEqual(rig, ["grip_front.png", "rig.json"])          # the first page's image only
        self.assertEqual(self.live_mode, "mining")
        self.assertEqual(self.opened_on, "mining")

    def test_the_model_holds_every_row_and_every_numbered_row_has_its_marks(self):
        s = self.page.js("window.scdash.rig()")
        self.assertEqual(s["total"], RIG["_meta"]["counts"]["rows"])
        self.assertEqual(s["lost"], 0)
        self.assertEqual([x["id"] for x in s["pages"]], [v["id"] for v in RIG["views"]])
        for pg, v in zip(s["pages"], RIG["views"]):
            self.assertEqual(sorted(pg["rows"] + pg["axes"]), sorted(v["rows"]), v["id"])
            self.assertEqual(pg["discs"], sum(len(ROWS[r]["discs"]) for r in v["rows"]), v["id"])
        self.mode("all")
        for v in RIG["views"]:
            self.go(v["id"])
            drawn = self.page.js("Array.from(document.querySelectorAll('.rig .rr')).map((n) => n.dataset.key)")
            self.assertEqual(sorted(drawn), sorted(v["rows"]), v["id"])
            marks = self.page.js("Array.from(document.querySelectorAll('.rig .dn')).map((n) => [n.dataset.key, n.textContent])")
            for rid in v["rows"]:
                row = ROWS[rid]
                mine = [t for k, t in marks if k == rid]
                if row["buttons"]:
                    self.assertEqual(sorted(mine), sorted(str(b) for b in row["buttons"]), rid)
                else:
                    self.assertEqual(len(mine), len(row["discs"]), rid)     # an axis word's box, or none
        self.go("find")
        self.find_query("")
        self.assertEqual(self.page.js("document.querySelectorAll('.rig .find .rr').length"), len(RIG["rows"]))

    def test_every_row_under_every_filter_follows_the_reading_rule(self):
        self.go("find")
        self.find_query("")
        for f in FILTERS:
            self.mode(f)
            got = dict(self.page.js("Array.from(document.querySelectorAll('.rig .find .rr')).map((n) => [n.dataset.key, n.className])"))
            self.assertEqual(sorted(got), sorted(ROWS), f)
            wrong = ["%s: %s, drawn %s" % (rid, kind(r, f), css_kind(got[rid])) for rid, r in ROWS.items()
                     if EXPECT_CSS[kind(r, f)] != css_kind(got[rid])]
            self.assertEqual(wrong, [], f)
            if f in ("mining", "salvage"):
                lead = sum(1 for r in ROWS.values() if kind(r, f) in ("change", "own"))
                self.assertIn("· %d" % lead, self.page.js("document.querySelector('.rig .find__sec--lead').textContent"))
            knob = sorted(m["knob"]["detent"] for m in RIG["modes"] if m["id"] in RIG["live_modes"].get(f, []))
            label = self.page.js("document.querySelector('.rig .modes__k').textContent")
            self.assertEqual(label, "Mode" if f == "all" else "Mode · knob " + ("%d–%d" % (knob[0], knob[-1]) if len(knob) > 1 else str(knob[0])))
        # under Flight a control live only in missile or scan mode says which
        self.mode("flight")
        tags = dict(self.page.js("Array.from(document.querySelectorAll('.rig .find .rr')).map((n) => [n.dataset.key, (n.querySelector('.rr__l .rr__tag') || {}).textContent || null])"))
        self.assertEqual(tags["js1-2"], "Missile")
        self.assertEqual(tags["js1-18"], "Scan")
        self.assertIsNone(tags["js1-12"])

    def test_point_click_filter_and_find_with_the_pointer(self):
        p = self.page
        self.go("grip_front")
        self.mode("salvage")
        # row -> mark, mark -> row
        self.hover('.rig .rr[data-key="js1-12"]')
        self.assertTrue(p.js("document.querySelector('.rig .dn[data-key=\"js1-12\"]').classList.contains('is-hot')"))
        self.hover('.rig .dn[data-key="js1-13"]')
        self.assertTrue(p.js("document.querySelector('.rig .rr[data-key=\"js1-13\"]').classList.contains('is-hot')"))
        self.assertFalse(p.js("document.querySelector('.rig .dn[data-key=\"js1-12\"]').classList.contains('is-hot')"))
        # a filter: js1-12 takes its salvage job, cyan
        salv = next(v["text"] for v in ROWS["js1-12"]["variants"] if v["mode"] == "salvage")
        self.assertEqual(p.js("document.querySelector('.rig .rr[data-key=\"js1-12\"] .rr__f').textContent"), salv)
        self.assertTrue(p.js("document.querySelector('.rig .dn[data-key=\"js1-12\"]').classList.contains('dn--em')"))
        self.assertEqual(p.js("document.querySelector('.rig .tab[data-page=\"grip_front\"] .tab__n').textContent"),
                         "%d salvage" % sum(1 for r in RIG["views"][0]["rows"] if kind(ROWS[r], "salvage") in ("change", "own")))
        # a click on the mark opens the row with its job in every mode; a second closes it
        p.click('.rig .dn[data-key="js1-12"]')
        self.assertTrue(p.wait("!!document.querySelector('.rig .rr--sel[data-key=\"js1-12\"]')", 5))
        text = p.js("document.querySelector('.rig .rr--sel').textContent")
        for v in ROWS["js1-12"]["variants"]:
            self.assertIn(v["text"], text)
        self.assertIn(ROWS["js1-12"]["text"], text)
        self.assertTrue(p.js("document.querySelector('.rig .dn[data-key=\"js1-12\"]').classList.contains('is-sel')"))
        # a double click on a row opens it once (the second click of a double click is not taken)
        time.sleep(T.SETTLE)
        x, y = p.center('.rig .rr[data-key="js1-13"]')
        for cc in (1, 2):
            p.call("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": cc})
            p.call("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "buttons": 0, "clickCount": cc})
        time.sleep(T.SETTLE)
        self.assertEqual(self.state()["sel"], "js1-13")
        p.click('.rig .rr[data-key="js1-13"]')
        self.assertTrue(p.wait("!document.querySelector('.rig .rr--sel')", 5))
        time.sleep(T.SETTLE)
        p.click('.rig .dn[data-key="js1-12"]')
        self.assertTrue(p.wait("!!document.querySelector('.rig .rr--sel[data-key=\"js1-12\"]')", 5))
        time.sleep(T.SETTLE)
        p.click('.rig .rr[data-key="js1-12"]')
        self.assertTrue(p.wait("!document.querySelector('.rig .rr--sel')", 5))
        # Find: words as a phrase, then a number; a result opens on its page, outlined
        self.go("find")
        self.find_query("right hat")
        got = p.js("Array.from(document.querySelectorAll('.rig .find .rr')).map((n) => n.dataset.key)")
        self.assertEqual(sorted(got), sorted(r for r, x in ROWS.items() if x["group"] == "right hat"))
        self.find_query("58")                             # a button number: js1 57-59 (a range) and js2 58
        self.assertEqual(sorted(p.js("Array.from(document.querySelectorAll('.rig .find .rr')).map((n) => n.dataset.key)")),
                         sorted(r for r, x in ROWS.items() if 58 in x["buttons"]))
        p.click('.rig .find .rr[data-key="js1-57-59"]')
        self.assertTrue(p.wait("window.scdash.rig().state.page === 'base'", 5))
        self.assertTrue(p.js("!!document.querySelector('.rig .rr--sel[data-key=\"js1-57-59\"]')"))
        self.assertEqual(p.js("document.querySelector('.rig .tab[aria-selected=\"true\"]').dataset.page"), "base")
        self.go("find")
        self.find_query("")

    def test_no_type_under_18_px_and_no_overflow_in_any_state_or_shape(self):
        p = self.page
        problems = []
        pages = [v["id"] for v in RIG["views"]] + ["find"]
        for w, h, term in SHAPES:
            p.size(w, h)
            p.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
            for f in FILTERS:
                p.js("document.querySelector('.rig .mode[data-mode=%s]').click()" % json.dumps(f))
                for pg in pages:
                    p.js("document.querySelector('.rig .tab[data-page=%s]').click()" % json.dumps(pg))
                    if pg != "find" and f == "salvage":           # an opened row too
                        p.js("document.querySelector('.rig .rr').click()")
                    time.sleep(0.03)
                    for x in p.js(T.SMALL_TYPE):
                        problems.append("%dx%d %s %s %s: %s" % (w, h, term, f, pg, x))
                    over = p.js("(() => { const v = document.getElementById('view'); return Math.max(v.scrollHeight - v.clientHeight, v.scrollWidth - v.clientWidth); })()")
                    if over > 1:
                        problems.append("%dx%d %s %s %s: the view overflows by %s px" % (w, h, term, f, pg, over))
            p.js("(() => { const i = document.querySelector('.rig .find__in'); i.value = 'salvage'; i.dispatchEvent(new Event('input')); })()")
            for x in p.js(T.SMALL_TYPE):
                problems.append("%dx%d %s find 'salvage': %s" % (w, h, term, x))
            p.js("(() => { const i = document.querySelector('.rig .find__in'); i.value = ''; i.dispatchEvent(new Event('input')); })()")
        self.assertEqual(problems, [])

    def test_the_head_never_overlaps_in_any_page_filter_or_shape(self):
        """The user's first look at the real window (2026-11-28): at 1920x1080 with the terminal
        off, the marks' key was drawn on top of the Find tab (the tabs had grown with "+ axes").
        Every part of the head (each tab, Find, each entry of the key, the filter's label and each
        of its buttons) is measured on every page under every filter, in the four shapes and the
        2560x1300 tab: no two may intersect (neighboring tabs and buttons share a 1 px border) and
        none may leave the section."""
        p = self.page
        problems = []
        pages = [v["id"] for v in RIG["views"]] + ["find"]
        for w, h, term in SHAPES + ((2560, 1300, "off"), (2560, 1300, "on")):
            p.size(w, h)
            p.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
            for f in FILTERS:
                p.js("document.querySelector('.rig .mode[data-mode=%s]').click()" % json.dumps(f))
                for pg in pages:
                    p.js("document.querySelector('.rig .tab[data-page=%s]').click()" % json.dumps(pg))
                    time.sleep(0.03)
                    for x in p.js(HEAD_OVERLAPS):
                        problems.append("%dx%d terminal %s, %s, %s: %s" % (w, h, term, f, pg, x))
        self.assertEqual(problems[:20], [], "%d problems" % len(problems))

    def test_every_number_sits_on_its_mark(self):
        """Each number the page draws over a diagram is centered on the place rig.json gives its
        mark (`discs`, in the art's pixels, times the art's scale), within 2.5 px, on every page in
        three shapes. A number 9 px off passed every test before (page review)."""
        p = self.page
        problems = []
        for w, h, term in ((1920, 1080, "on"), (1080, 1920, "off"), (2560, 1300, "off")):
            p.size(w, h)
            p.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
            for v in RIG["views"]:
                if not v.get("image"):
                    continue
                p.js("document.querySelector('.rig .tab[data-page=%s]').click()" % json.dumps(v["id"]))
                # The new page's art is 0x0 until its first fit (a ResizeObserver callback at the
                # next rendering step): read only once it is fitted. A fixed 0.05 s raced it.
                self.assertTrue(p.wait(FITTED % json.dumps(v["id"]), 5), "%dx%d %s was never fitted" % (w, h, v["id"]))
                d = p.js(DISCS)
                if not d["discs"]:
                    problems.append("%dx%d %s: no numbers drawn" % (w, h, v["id"]))
                for x in d["discs"]:
                    want = [q for q in ROWS[x["k"]]["discs"]
                            if (str(q["n"]) == x["t"] if q["n"] is not None else not x["t"])]
                    err = min((abs(x["cx"] / d["z"] - q["x"] * d["s"]) + abs(x["cy"] / d["z"] - q["y"] * d["s"]) for q in want),
                              default=None)
                    if err is None or err > 2.5:
                        problems.append("%dx%d %s: %r of %s is %s px from its mark" % (w, h, v["id"], x["t"], x["k"], err))
        self.assertEqual(problems[:20], [], "%d problems" % len(problems))

    def test_still_while_untouched_and_refits_when_the_view_loses_height(self):
        p = self.page
        self.go("grip_front")
        time.sleep(0.6)                                       # the page's own first fit, after it is drawn
        p.js("window.__rigMut = 0; window.__rigObs = new MutationObserver((l) => { window.__rigMut += l.length; });"
             "window.__rigObs.observe(document.querySelector('.rig'), {subtree: true, childList: true, attributes: true, characterData: true});")
        time.sleep(3.2)                                       # three ticks, and any message the service sends
        self.assertEqual(p.js("window.__rigObs.disconnect(), window.__rigMut"), 0)
        before = float(p.js("document.querySelector('.rig .dg__art').dataset.scale"))
        p.js("(() => { const d = document.createElement('div'); d.id = 'probe-alert'; d.className = 'alert alert--bad';"
             " d.textContent = 'probe'; document.getElementById('alerts').appendChild(d); d.style.height = '220px'; })()")
        self.assertTrue(p.wait("parseFloat(document.querySelector('.rig .dg__art').dataset.scale) < %r" % (before - 0.01), 5),
                        "the diagram did not refit")
        p.js("(() => { const n = document.getElementById('probe-alert'); if (n) n.remove(); })()")
        self.assertTrue(p.wait("Math.abs(parseFloat(document.querySelector('.rig .dg__art').dataset.scale) - %r) < 0.002" % before, 5))

    def test_one_click_open_and_back_in_every_shape_and_it_stays_through_a_change_of_context(self):
        p = self.page
        for w, h, term in SHAPES:
            p.size(w, h)
            p.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
            self.unbusy()
            p.click("#sw-live")
            self.assertTrue(p.wait("document.getElementById('view-host').className !== 'v v--reference'", 10), (w, h, term))
            self.unbusy()
            p.click("#sw-rig")
            self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--reference'"
                                   " && !!document.querySelector('.rig .rig__head .tab')", 10), (w, h, term))
            self.unbusy()
        p.size(1920, 1080)
        p.js("document.documentElement.dataset.terminal = 'on'")
        self.go("levers")
        self.mode("salvage")
        p.click('.rig .rr[data-key="js2-dial"]')
        self.assertTrue(p.wait("!!document.querySelector('.rig .rr--sel[data-key=\"js2-dial\"]')", 5))
        kept = self.state()
        p.js("document.querySelector('.rig').dataset.probe = 'same node'")
        auto = p.js("fetch('/api/state').then((r) => r.json()).then((s) => s.board.view.auto)")
        # a new quantum target: the live side moves on (a new context)
        line = next(ln for ln in lib.sample_bytes("run_a.log").split(b"\n") if b"Player Selected Quantum Target" in ln and b"LOC_RR_S4_L2" in ln)
        line = b"<" + T.iso_ms(time.time()).encode("ascii") + line[line.index(b">"):] + b"\n"
        self.scene.inst.write_log(line, mode="ab")
        self.assertTrue(p.wait("fetch('/api/state').then((r) => r.json()).then((s) => s.board.view.auto !== %s)" % json.dumps(auto), 20),
                        "the live side did not move on")
        time.sleep(0.6)
        self.assertEqual(p.js("document.getElementById('view-host').className"), "v v--reference")
        self.assertEqual(p.js("document.querySelector('.rig').dataset.probe"), "same node")
        self.assertEqual(self.state(), kept)
        # back to Live with one click, and the reference comes back as it was, on the live mode
        self.unbusy()
        p.click("#sw-live")
        self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--travel'", 10), p.js("document.getElementById('view-host').className"))
        live_mode = p.js("fetch('/api/state').then((r) => r.json()).then((s) => s.board.view.mode)")
        self.unbusy()
        p.click("#sw-rig")
        self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--reference'", 10))
        s = self.state()
        self.assertEqual((s["page"], s["sel"], s["mode"]), ("levers", "js2-dial", live_mode))


    # the base color (design/theme/THEME.md, "The rig reference"): the diagram is a masked box
    def shot(self):
        return "data:image/png;base64," + self.page.call("Page.captureScreenshot", {"format": "png"}, timeout=60)["data"]

    def compare(self, a, b, rect):
        """The largest channel difference between two screenshots inside `rect`, and how many pixels
        are lit (brighter than a third of white) in each: read on a canvas in the page itself."""
        x, y, w, h = [int(round(v)) for v in rect]
        return self.page.js(COMPARE % (json.dumps(a), json.dumps(b), x, y, w, h), timeout=60)

    def test_the_diagram_is_its_png_as_a_mask_in_the_text_color(self):
        p = self.page
        self.go("grip_front")
        b = p.js(MASKED_BOX)
        self.assertEqual((b["tag"], b["role"]), ("DIV", "img"))
        self.assertTrue(b["label"].endswith(": the manufacturer's diagram"), b["label"])
        self.assertIn('/rig/grip_front.png")', b["mask"])
        self.assertEqual(b["box"], b["art"], "the box has the size of the art")
        self.assertGreater(b["box"][2] * b["box"][3], 10000)
        self.assertEqual(b["bg"], p.js(PROBE_TEXT), "drawn in the text color")
        got = p.js("performance.getEntriesByType('resource').filter((e) => e.name.endsWith('/rig/grip_front.png'))"
                   ".map((e) => e.responseStatus)")
        self.assertTrue(got and all(s == 200 for s in got), got)
        # Lit where the PNG is: the box in the diagrams' own ink against an <img> of the same file.
        p.js("document.querySelectorAll('.rig .dn').forEach((n) => n.style.setProperty('visibility', 'hidden'));"
             "document.querySelector('.rig .dg__img').style.setProperty('background-color', '#E4ECF2')")
        try:
            time.sleep(0.3)
            masked = self.shot()
            p.js(IMG_IN_PLACE)
            self.assertTrue(p.wait("document.querySelector('.t001-img').complete && "
                                   "document.querySelector('.t001-img').naturalWidth > 0", 10))
            time.sleep(0.3)
            img = self.shot()
        finally:
            p.js("document.querySelectorAll('.t001-img').forEach((n) => n.remove());"
                 "document.querySelectorAll('.rig .dn').forEach((n) => n.style.removeProperty('visibility'));"
                 "(() => { const b = document.querySelector('.rig .dg__img'); b.style.removeProperty('background-color');"
                 " b.style.removeProperty('visibility'); })()")
        r = self.compare(masked, img, b["box"])
        self.assertLessEqual(r["worst"], 2, r)
        self.assertGreater(r["lit_a"], 1000, r)
        self.assertLess(abs(r["lit_a"] - r["lit_b"]), max(20, r["lit_b"] // 100), r)

    def test_the_masked_box_with_nothing_to_draw_paints_nothing(self):
        """One whose --art names a file that is not served (a 404), one with no --art at all
        (without the fallback in the mask's value, a solid rectangle in the text color)."""
        p = self.page
        p.js(EMPTY_BOXES % "false")
        try:
            time.sleep(0.3)
            bare = self.shot()
            p.js(EMPTY_BOXES % "true")
            self.assertTrue(p.wait("performance.getEntriesByType('resource').some((e) => e.name.endsWith('/rig/nope.png'))", 10))
            time.sleep(0.5)
            boxed = self.shot()
            status = p.js("performance.getEntriesByType('resource').filter((e) => e.name.endsWith('/rig/nope.png'))"
                          ".map((e) => e.responseStatus)")
        finally:
            p.js("document.querySelectorAll('.t001-wrap').forEach((n) => n.remove())")
        self.assertEqual(status[-1:], [404])
        for rect in ((0, 0, 300, 200), (320, 0, 300, 200)):
            r = self.compare(bare, boxed, rect)
            self.assertEqual(r["worst"], 0, (rect, r))


# ---- the rig reference in a frame drawn smaller (design/settings/SETTINGS.md, "Layout", stage S2)

@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
class RigInAFrame(unittest.TestCase):
    """The rig reference under a layout forced on a window of the other shape: the same page,
    smaller, box for box (the diagram's floor, the rows' room and the head are decided in the
    frame's own sizes); a row and its number light each other under real pointer events at the drawn
    places; a row opened from Find is brought into sight in its own list (its scroll divided by the
    drawn scale). The setting is changed in the instance's config.json, as the user changes it."""

    @classmethod
    def setUpClass(cls):
        cls.scene = T.Scene("run_a.log", until=UNTIL_MINING, plan=T.RUN_A_PLAN, terminal=True).start()
        cls.edge = None
        try:
            cls.edge = T.Edge(T.find_edge())
            cls.page = cls.edge.new_page(cls.scene.url, before=(T.FREEZE,))
            if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
                raise AssertionError("the page drew nothing")
            cls.page.click("#sw-rig")
            if not cls.page.wait("window.scdash.rig() !== null", 20):
                raise AssertionError("the reference did not load")
            time.sleep(T.SETTLE)
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "page", None):
                cls.page.close()
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    def tearDown(self):
        self.page.js("window.__freezeAt = null")
        self.orient("auto")
        self.at(1920, 1080, "on")

    def orient(self, word):
        path = self.scene.inst.data / "config.json"
        tmp = path.with_name("config.json.edit")
        tmp.write_text(json.dumps({"terminal": {"enabled": True}, "page": {"orientation": word}}), encoding="utf-8")
        os.replace(tmp, path)
        self.assertTrue(self.page.wait("document.documentElement.dataset.orient === %s" % json.dumps(word), 15), word)
        time.sleep(0.3)

    def at(self, w, h, term):
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        self.page.size(w, h)
        time.sleep(0.6)

    def go(self, page_id):
        if self.page.js("window.scdash.rig().state.page") != page_id:
            self.page.click('.rig .tab[data-page="%s"]' % page_id)
            self.assertTrue(self.page.wait("window.scdash.rig().state.page === %s" % json.dumps(page_id), 5))
        time.sleep(T.SETTLE)

    def hover(self, selector):
        x, y = self.page.center(selector)
        self.page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y, "button": "none", "buttons": 0})
        time.sleep(0.05)

    def test_the_same_page_smaller(self):
        for page_id in ("grip_front", "find"):
            self.go(page_id)
            for term in ("on", "off"):
                for forced, small, full in (("portrait", (1920, 1080), (1080, 1920)), ("landscape", (1080, 1920), (1920, 1080))):
                    for attempt in range(T.RETAKES):
                        self.page.js("window.__freezeAt = Math.floor(Date.now() / 1000) * 1000 + 300")
                        self.orient("auto")
                        self.at(*full, term=term)
                        self.page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 1, "y": 1, "button": "none", "buttons": 0})
                        time.sleep(1.2)                      # the pointer off the rows; a tick draws the frozen time
                        s0, a = self.page.js(T.STRIP_TEXT), self.page.js(T.BOXES)
                        self.orient(forced)
                        self.at(*small, term=term)
                        self.page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 1, "y": 1, "button": "none", "buttons": 0})
                        time.sleep(0.2)
                        s1, b, f = self.page.js(T.STRIP_TEXT), self.page.js(T.BOXES), self.page.js(T.FRAME)
                        self.page.js("window.__freezeAt = null")
                        if s0 == s1:
                            break
                    self.assertEqual(s0, s1)
                    k = f["w"] / f["lw"]
                    self.assertLess(k, 0.99)
                    self.assertEqual([x[0] for x in a], [x[0] for x in b], (page_id, forced, term))
                    moved = ["%s by %.2f" % (x[0], max(abs(p - q) for p, q in zip(
                        x[1:], ((y[1] - f["x"]) / k, (y[2] - f["y"]) / k, y[3] / k, y[4] / k))))
                        for x, y in zip(a, b)
                        if max(abs(p - q) for p, q in zip(x[1:], ((y[1] - f["x"]) / k, (y[2] - f["y"]) / k, y[3] / k, y[4] / k))) > 0.5]
                    self.assertEqual(moved, [], "%s under %s, terminal %s" % (page_id, forced, term))

    def test_a_row_and_its_number_light_each_other_at_the_drawn_places(self):
        p = self.page
        for word, w, h in (("portrait", 1920, 1080), ("landscape", 1080, 1920)):
            self.orient(word)
            self.at(w, h, "off")
            self.go("grip_front")
            self.assertLess(p.js(T.FRAME)["w"], p.js(T.FRAME)["lw"] - 1, "drawn smaller")
            self.hover('.rig .rr[data-key="js1-12"]')
            self.assertTrue(p.js("document.querySelector('.rig .dn[data-key=\"js1-12\"]').classList.contains('is-hot')"), word)
            self.hover('.rig .dn[data-key="js1-13"]')
            self.assertTrue(p.js("document.querySelector('.rig .rr[data-key=\"js1-13\"]').classList.contains('is-hot')"), word)
            self.assertFalse(p.js("document.querySelector('.rig .dn[data-key=\"js1-12\"]').classList.contains('is-hot')"), word)
            p.click('.rig .dn[data-key="js1-12"]')
            self.assertTrue(p.wait("!!document.querySelector('.rig .rr--sel[data-key=\"js1-12\"]')", 5), word)
            time.sleep(T.SETTLE)
            p.click('.rig .rr[data-key="js1-12"]')
            self.assertTrue(p.wait("!document.querySelector('.rig .rr--sel')", 5), word)
            time.sleep(T.SETTLE)

    def test_a_row_opened_from_find_is_in_sight_in_its_list(self):
        """Find's result for a row low on its page opens that page with the row in its list's sight
        (draw() scrolls by the box difference over drawnScale()); in a frame drawn smaller, and
        drawn larger, as at full size."""
        p = self.page
        lows = [r for r in RIG["views"][0]["rows"]][-3:]     # the last rows of the grip's front page
        for word, w, h, term in (("auto", 1920, 1080, "on"), ("portrait", 1920, 1080, "on"),
                                 ("landscape", 1080, 1920, "on"), ("landscape", 2160, 3840, "on")):
            self.orient(word)
            self.at(w, h, term)
            for rid in lows:
                self.go("find")
                p.click(".rig .find__in")
                p.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
                p.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
                time.sleep(T.SETTLE)
                sel = '.rig .find .rr[data-key="%s"]' % rid
                p.js("document.querySelector(%s).scrollIntoView({block: 'center'})" % json.dumps(sel))
                time.sleep(0.2)
                p.click(sel)
                self.assertTrue(p.wait("!!document.querySelector('.rig .rr--sel[data-key=\"%s\"]')" % rid, 5), (word, rid))
                time.sleep(0.3)
                box = p.js("(() => { const r = document.querySelector('.rig .rr--sel').getBoundingClientRect(),"
                           " s = document.querySelector('.rig .rr--sel').closest('.rows__scroll');"
                           " if (!s) return null; const b = s.getBoundingClientRect();"
                           " return [r.top - b.top, b.bottom - r.bottom]; })()")
                if box is not None:
                    self.assertGreaterEqual(box[0], -1, "the opened row's top is in sight: %s %s %s" % (word, rid, box))
                    self.assertGreaterEqual(box[1], -1, "the opened row's bottom is in sight: %s %s %s" % (word, rid, box))
                p.click('.rig .rr--sel')
                self.assertTrue(p.wait("!document.querySelector('.rig .rr--sel')", 5))
                time.sleep(T.SETTLE)


# ---- the game's actions in Find (design/actions/ACTIONS.md §6, §10 "The page, the lists": stage C1)
# The list the page reads here is built from the invented game part of the builder's own tests
# (samples/actions_game.json, as build B of its patch path, so one action is new, plus a few actions
# added below), test_actions' profile and the real web/rig/rig.json (a chip opens a real row). A
# real instance serves it: SCDASH_ACTIONS names the stand-in builder, which copies the file in.
import contextlib                                # noqa: E402
import copy                                      # noqa: E402
import datetime                                  # noqa: E402
import os                                        # noqa: E402
from unittest import mock                        # noqa: E402

STANDIN = lib.DASHBOARD / "tests" / "actions_standin.py"
ACT_TODAY = datetime.date(2035, 1, 2)


def act_extend(sample):
    """Cases the builder's sample does not have: a ship action the game's file gives no trigger and
    no analog value, a second group named "On Foot - All", an emote, and a gamepad group with all
    three of its states (cleared, a live default, not bound) and more live defaults than cleared
    ones among the gamepad's (their order and the paragraph's two numbers can then be told apart)."""
    sample["labels"].update({"ui_odd": "Something Fired Somehow", "ui_rollr": "Roll Right (while Prone)",
                             "ui_g_emotes": "Emotes", "ui_wave": "Emote - Wave",
                             "ui_long": "Y Offset Negative / Spectator Freecam Focal Point Backward And Then Some More",
                             "ui_dstock": "Drive Something Stock", "ui_dfree": "Drive Something Free"})
    move = next(m for m in sample["actionmaps"] if m["name"] == "spaceship_movement")
    move["actions"].append({"name": "v_odd_one", "UILabel": "@ui_odd"})
    move["actions"].append({"name": "v_long_one", "activationMode": "press", "keyboard": "lalt+np_8", "UILabel": "@ui_long"})
    drive = next(m for m in sample["actionmaps"] if m["name"] == "vehicle_driver")
    drive["actions"].append({"name": "v_drive_stock", "activationMode": "press", "joystick": "button20", "UILabel": "@ui_dstock"})
    drive["actions"].append({"name": "v_drive_free", "activationMode": "press", "keyboard": "lalt+d", "UILabel": "@ui_dfree"})
    sample["labels"]["ui_block"] = "Melee - Block (Hold)"
    foot = next(m for m in sample["actionmaps"] if m["name"] == "player")
    foot["actions"].append({"name": "melee_block", "activationMode": "hold", "mouse": "mouse1_2", "UILabel": "@ui_block"})   # the game's own form
    sample["actionmaps"].append({"name": "prone", "UILabel": "@ui_g_foot",
                                 "actions": [{"name": "prone_rollright", "keyboard": "e", "UILabel": "@ui_rollr"}]})
    sample["actionmaps"].append({"name": "player_emotes", "UILabel": "@ui_g_emotes",
                                 "actions": [{"name": "emote_wave", "activationMode": "press", "keyboard": "lalt+w", "UILabel": "@ui_wave"}]})
    return sample


def act_list():
    """The page tests' actions.json, as a dict."""
    import test_actions as TA                    # here, not at the top: the rig page's own tests above need none of it
    gd, prof = TA.gamedata, TA.profile_of()
    prev = json.loads(gd.dump(gd.build_actions(TA.sample_game(act_extend(TA.load_sample())), prof, RIG, None,
                                               today=ACT_TODAY, code="c0de")))
    return json.loads(gd.dump(gd.build_actions(TA.sample_game(act_extend(TA.sample_b())), prof, RIG, prev,
                                               today=ACT_TODAY, code="c0de")))


LIST = GROUPS = None


def act_load():
    """The list, built the first time a test of it runs (review T064: the module built it, and
    imported the builder's tests, at import time, so the rig page's tests above failed with them)."""
    global LIST, GROUPS
    if LIST is None:
        LIST = act_list()
        GROUPS = {g["id"]: g for g in LIST["groups"]}
    return LIST


def act(gid, aid):
    return next(a for a in GROUPS[gid]["actions"] if a["id"] == aid)


def act_sel(gid, aid):
    return '.rig .ar[data-act="%s/%s"]' % (gid, aid)


class TheListAsThePageReadsIt(unittest.TestCase):
    """The built list has the cases the browser tests below rely on (no browser needed)."""

    @classmethod
    def setUpClass(cls):
        act_load()

    def test_the_cases_are_there(self):
        self.assertEqual(LIST["_meta"]["schema"], 1)
        self.assertEqual(act("spaceship_movement", "v_ifcs_toggle_esp")["state"], "unbound")
        self.assertTrue(act("spaceship_movement", "v_ifcs_vector_decoupling_toggle").get("slot_cleared"))
        both = act("spaceship_mining", "v_mining_throttle")
        self.assertEqual((both["state"], both["press"], both["analog"]), ("unbound", True, True))
        odd = act("spaceship_movement", "v_odd_one")
        self.assertEqual((odd["state"], odd["press"], odd["analog"]), ("unbound", False, False))
        self.assertEqual(act("spaceship_movement", "v_autoland")["row"], "js2-10")
        self.assertEqual(act("spaceship_weapons", "v_weapon_preset_attack")["state"], "stock")
        self.assertEqual(act("spaceship_movement", "v_toggle_landing_system")["state"], "cleared")
        self.assertEqual([GROUPS[g]["name"] for g in ("player", "prone")], ["On Foot - All", "On Foot - All"])
        self.assertEqual(LIST["_meta"]["counts"]["total"]["new"], 1)
        every = GROUPS["spaceship_movement"]["modes"]["live"]
        self.assertEqual(len(every), len(RIG["modes"]))                    # always live
        self.assertTrue(GROUPS["spaceship_movement"]["room"]["buttons"]["free"])
        self.assertTrue(any(GROUPS[g].get("room", {}).get("buttons", {}).get("maybe") for g in GROUPS), "no maybe row anywhere")
        # the list is built when a test of it runs, not when the module is imported
        out = subprocess.run([sys.executable, "-c", "import sys, test_page_rig; print('test_actions' in sys.modules, test_page_rig.LIST is None)"],
                             cwd=str(lib.DASHBOARD / "tests"), capture_output=True, text=True, timeout=120)
        self.assertEqual(out.stdout.split()[-2:], ["False", "True"], out.stderr[-500:])
        drive = {a["state"] for a in GROUPS["vehicle_driver"]["actions"]}
        self.assertEqual(drive, {"cleared", "stock", "unbound"})          # an `off` group's three sections
        off = [a for g in LIST["groups"] if g["scope"] == "off" for a in g["actions"]]
        self.assertNotEqual(sum(a["state"] == "stock" for a in off), sum(a["state"] == "cleared" for a in off))
        # a bound action whose mark is its job's, and one whose mark is its variant's, each unlike its row's
        self.assertNotEqual(ROWS["js2-10"].get("status"), next(j for j in ROWS["js2-10"]["jobs"] if "v_autoland" in j["actions"]).get("status"))
        self.assertNotEqual(ROWS["js1-12"].get("status"), next(v for v in ROWS["js1-12"]["variants"] if v["mode"] == "mining").get("status"))


class ActScene(T.Scene):
    """A Scene whose service runs the stand-in builder, which copies `listing` in as the list."""

    def __init__(self, listing, until=UNTIL_MINING):
        super().__init__("run_a.log", until=until, plan=T.RUN_A_PLAN, terminal=True)
        # a LIVE folder of its own (empty: the stand-in reads nothing), so the step has one to name
        live = self.inst.dir / "live"
        live.mkdir()
        conf = self.inst.data / "config.json"
        conf.write_text(json.dumps(dict(json.loads(conf.read_text(encoding="utf-8")), live=str(live))), encoding="utf-8")
        self.listing = self.inst.dir / "list.json"
        self.listing.write_text(json.dumps(listing), encoding="utf-8")
        self.standin = self.inst.dir / "standin.json"
        self.standin.write_text(json.dumps({"copy": str(self.listing)}), encoding="utf-8")

    def start(self):
        if self.with_game:
            self.game.start()
        with mock.patch.dict(os.environ, {"SCDASH_STANDIN": str(self.standin)}):
            self.inst.spawn(process=self.game.name, actions=str(STANDIN))
        ready = lambda: ((T.H.state(self.inst.port) or {}).get("service") or {}).get("actions", {}).get("state") == "ready"
        if not T.H.wait_until(ready, 30):
            raise AssertionError("the actions list did not come in: %s" % (T.H.state(self.inst.port) or {}).get("service"))
        return self


# what the page drew: every text of the Actions list, and the rail's entries
ACT_DRAWN = r"""
(() => {
  const q = (s) => Array.from(document.querySelectorAll(s));
  return {
    keys: q(".rig .akey").map((b) => [b.dataset.key, b.getAttribute("aria-pressed"), b.querySelector(".akey__n").textContent]),
    rail: q(".rig .rail__b[data-entry]").map((b) => [b.dataset.entry, b.querySelector(".rail__n").textContent,
                                                     b.getAttribute("aria-current"), getComputedStyle(b).opacity]),
    rows: q(".rig .act__list .ar").map((n) => n.dataset.act),
    seg: q(".rig .seg__b").map((b) => [b.dataset.list, b.getAttribute("aria-pressed"), b.querySelector(".seg__n").textContent]),
  };
})()
"""

# every element of the Find page whose text is cut (scrollWidth over clientWidth), and the source
# line's box against the view's
ACT_CUT = r"""
(() => {
  const out = [];
  for (const n of document.querySelectorAll(%s)) {
    if (n.offsetParent === null) continue;
    if (n.scrollWidth > n.clientWidth + 1) out.push(n.className + ": " + n.textContent.trim().slice(0, 60));
  }
  return out;
})()
"""

ACT_SOURCE = r"""
(() => {
  const s = document.querySelector(".rig .act__src"), v = document.getElementById("view");
  if (!s) return "no source line";
  const a = s.getBoundingClientRect(), b = v.getBoundingClientRect();
  if (a.left < b.left - 1 || a.right > b.right + 1 || a.top < b.top - 1 || a.bottom > b.bottom + 1) return "outside the view";
  if (s.scrollWidth > s.clientWidth + 1) return "cut: " + s.textContent;
  return "";
})()
"""

# a closed action's row is one line: its hint is cut or left out, never under the name (§9: it
# wrapped in a portrait capture); every name drawn is on that line
ACT_ONE_LINE = r"""
Array.from(document.querySelectorAll(".rig .ar:not(.rr--sel)")).filter((n) => n.offsetParent !== null).map((n) => {
  const l = n.querySelector(".rr__l"), f = n.querySelector(".rr__f"), b = n.querySelector(".rr__n").getBoundingClientRect();
  const lr = l.getBoundingClientRect(), fr = f.getBoundingClientRect();
  if (lr.height > b.height + 12) return n.dataset.act + ": two lines (" + Math.round(lr.height) + " px)";
  if (fr.top > b.bottom) return n.dataset.act + ": the name is under the badge";
  return "";
}).filter(Boolean)
"""

# inline styles in the Find page: none but a rail bar's --fill
ACT_INLINE = r"""
Array.from(document.querySelectorAll(".rig .find [style]")).filter((n) => !(n.matches(".rail__bar") &&
  n.getAttribute("style").replace(/\s/g, "").replace(/;$/, "").split(";").every((d) => d.startsWith("--fill:"))))
  .map((n) => n.className + ": " + n.getAttribute("style"))
"""

# the Find page's sideways overflow: the view, the list's scroll box, and any element of the list
# whose box reaches past the list's right edge (a long unbroken word pushes it out)
ACT_WIDE = r"""
(() => {
  const out = [];
  const v = document.getElementById("view");
  if (v.scrollWidth > v.clientWidth + 1) out.push("the view scrolls sideways by " + (v.scrollWidth - v.clientWidth) + " px");
  for (const s of document.querySelectorAll(".rig .find .rows__scroll, .rig .rail, .rig .act__top")) {
    if (s.scrollWidth > s.clientWidth + 1) out.push(s.className + " scrolls sideways by " + (s.scrollWidth - s.clientWidth) + " px");
  }
  const box = document.querySelector(".rig .find .rows__scroll");
  if (box) {
    const right = box.getBoundingClientRect().right;
    // what a box between it and the list clips (a closed row's name, cut with an ellipsis) is not past the list
    const clipped = (n) => {
      for (let p = n.parentElement; p && p !== box; p = p.parentElement) {
        if (getComputedStyle(p).overflowX !== "visible" && p.getBoundingClientRect().right <= right + 1) return true;
      }
      return false;
    };
    for (const n of box.querySelectorAll("*")) {
      const r = n.getBoundingClientRect();
      if (r.width && r.right > right + 1 && !clipped(n)) { out.push(n.className + " reaches " + Math.round(r.right - right) + " px past the list"); break; }
    }
  }
  return out;
})()
"""

# the source line: its text on one line, and on a row of its own it is right-aligned under the keys
ACT_SOURCE_LINE = r"""
(() => {
  const s = document.querySelector(".rig .act__src"), k = document.querySelector(".rig .act__keys");
  const t = document.querySelector(".rig .act__top");
  const range = document.createRange();
  range.selectNodeContents(s);
  const lines = new Set(Array.from(range.getClientRects()).map((r) => Math.round(r.top))).size;
  const a = s.getBoundingClientRect(), b = k.getBoundingClientRect(), c = t.getBoundingClientRect();
  return { lines: lines, under: a.top >= b.bottom - 1, right: Math.round(c.right - a.right) };
})()
"""

# a probe element in the section's own type, to read a token's color as the browser resolves it
ACT_COLOR = r"""
(() => {
  const p = document.createElement("span");
  p.style.color = %s;
  document.querySelector(".rig").appendChild(p);
  const c = getComputedStyle(p).color;
  p.remove();
  return c;
})()
"""


def act_hay(g, a, names):
    """What the page searches in an action (app.js actMatches, written again): its label, internal
    name, description, group name (and internal name when the name is shared), and the control's
    label, place and group when it is bound."""
    sub = g["id"] if names[g.get("name") or g["id"]] > 1 and not g.get("unnamed") else ""
    parts = [a.get("label") or a["id"], a["id"], a.get("desc") or "", g.get("name") or g["id"], sub]
    row = ROWS.get(a.get("row") or "") if a["state"] == "bound" else None
    if row:
        parts += [row["label"], row["where"], row["group"]]
    return " ".join(parts).lower()


def act_matches(listing, q):
    """The actions of `listing` that `q` finds, as the page's search rule says, in the file's order
    of groups (the rail's parts order them again: see act_part)."""
    names = {}
    for g in listing["groups"]:
        names[g.get("name") or g["id"]] = names.get(g.get("name") or g["id"], 0) + 1
    out = []
    for g in listing["groups"]:
        for a in g["actions"]:
            hay = act_hay(g, a, names)
            ok = True
            for x in q.lower().split():
                if x.isdigit():
                    row = ROWS.get(a.get("row") or "") if a["state"] == "bound" else None
                    ok = ok and (bool(row) and int(x) in row["buttons"] or bool(re.search(r"(^|\D)%s(\D|$)" % x, a.get("label") or a["id"])))
                else:
                    ok = ok and x in hay
            if ok:
                out.append((g, a))
    return out


def act_part(g):
    return 1 if g["scope"] == "ship" else 3 if g["scope"] == "off" else 2


def act_dead(g, f):
    """Is a rail entry dimmed under filter `f` (ACTIONS.md §6.2): a ship group dead in that mode,
    or under Flight dead in all three of its modes; unknown or unrecorded never."""
    if g["scope"] != "ship" or not g.get("modes") or f == "all":
        return False
    live = RIG["live_modes"][f]
    return bool(live) and all(m in g["modes"]["dead"] for m in live)


def act_mark(g, a):
    """The status a bound action's mark shows (ACTIONS.md §6.3): its own job's, else its variant's,
    else its row's; None for no mark."""
    row = ROWS.get(a.get("row") or "")
    if a["state"] != "bound" or not row:
        return None
    for j in row.get("jobs", []):
        if a["id"] in j.get("actions", []):
            return j.get("status")
    part = next((x["part"] for x in row.get("actions", []) if x["action"] == a["id"] and x["map"] == g["id"]), None)
    if part and part != "primary":
        v = next((v for v in row.get("variants", []) if v["mode"] == part), None)
        if v:
            return v.get("status")
    return row.get("status")


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
class ActionsInTheBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = ActScene(act_load()).start()
        cls.edge = None
        try:
            cls.edge = T.Edge(T.find_edge())
            cls.page = cls.edge.new_page(cls.scene.url)
            if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
                raise AssertionError("the page drew nothing")
            cls.page.click("#sw-rig")
            if not cls.page.wait("window.scdash.rig() !== null", 20):
                raise AssertionError("the reference did not load")
            cls.loaded_early = cls.page.js("performance.getEntriesByType('resource').some((e) => e.name.endsWith('/rig/actions.json'))")
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "page", None):
                cls.page.close()
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    def setUp(self):
        p = self.page
        p.size(1920, 1080)
        p.js("document.documentElement.dataset.terminal = 'on'")
        if p.js("document.getElementById('view-host').className") != "v v--reference":
            p.click("#sw-rig")
            self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--reference'", 10))
        self.go_find()
        self.query("")
        self.mode("all")
        self.list("actions")
        self.assertTrue(p.wait("!!document.querySelector('.rig .act__list')", 10), p.js("document.querySelector('.rig .find').textContent"))
        self.reset()

    def reset(self):
        """The Actions list as it opens: key All, All ship groups, part 3 folded, nothing open."""
        p = self.page
        if self.state()["key"] != "all":
            self.key("all")
        if self.state()["fold"]:
            p.click(".rig .rail__more")
            self.settle()
        if self.state()["grp"] != "ship":
            self.entry("ship")
        if self.state()["asel"]:
            p.js("document.querySelector('.rig .ar.rr--sel').click()")
            self.settle()
        s = self.state()
        self.assertEqual((s["key"], s["grp"], s["fold"], s["asel"], s["qgrp"]), ("all", "ship", False, None, None))

    # helpers
    def state(self, page=None):
        return (page or self.page).js("window.scdash.rig().state")

    def drawn(self, page=None):
        return (page or self.page).js(ACT_DRAWN)

    def settle(self):
        time.sleep(T.SETTLE)                      # a click right after a redraw is not taken

    def go_find(self):
        if self.state()["page"] != "find":
            self.page.click('.rig .tab[data-page="find"]')
            self.assertTrue(self.page.wait("window.scdash.rig().state.page === 'find'", 5))
            self.settle()

    def mode(self, f):
        if self.state()["mode"] != f:
            self.page.click('.rig .mode[data-mode="%s"]' % f)
            self.assertTrue(self.page.wait("window.scdash.rig().state.mode === %s" % json.dumps(f), 5))
            self.settle()

    def list(self, which):
        if self.state()["list"] != which:
            self.page.click('.rig .seg__b[data-list="%s"]' % which)
            self.assertTrue(self.page.wait("window.scdash.rig().state.list === %s" % json.dumps(which), 5))
            self.settle()

    def query(self, text):
        p = self.page
        p.js("(() => { const i = document.querySelector('.rig .find__in'); i.focus(); i.select(); })()")
        p.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
        p.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
        if text:
            p.type_text(text)
        self.assertTrue(p.wait("window.scdash.rig().state.q === %s" % json.dumps(text), 5))
        self.settle()

    def entry(self, eid, page=None):
        p = page or self.page
        sel = '.rig .rail__b[data-entry="%s"]' % eid
        p.js("document.querySelector(%s).scrollIntoView({block: 'nearest'})" % json.dumps(sel))
        p.click(sel)
        self.settle()

    def key(self, kid, page=None):
        p = page or self.page
        p.click('.rig .akey[data-key="%s"]' % kid)
        self.assertTrue(p.wait("window.scdash.rig().state.key === %s" % json.dumps(kid), 5))
        self.settle()

    def open(self, gid, aid, page=None):
        p = page or self.page
        sel = act_sel(gid, aid)
        p.js("document.querySelector(%s).scrollIntoView({block: 'center'})" % json.dumps(sel))
        p.click(sel + " .rr__n")
        self.assertTrue(p.wait("!!document.querySelector(%s)" % json.dumps(sel + ".rr--sel"), 5), sel)
        self.settle()
        return p.js("document.querySelector(%s).innerText" % json.dumps(sel))

    def lines(self, gid, aid, page=None):
        """An opened action's lines, caption to text."""
        return dict((page or self.page).js("Array.from(document.querySelectorAll(%s)).map((v) => [v.querySelector('.rr__t').textContent,"
                                           " v.textContent.slice(v.querySelector('.rr__t').textContent.length)])"
                                           % json.dumps(act_sel(gid, aid) + " .ar__v")))

    def close_open(self, page=None):
        p = page or self.page
        if self.state(p)["asel"]:
            p.js("document.querySelector('.rig .ar.rr--sel').click()")
            self.settle()

    def counts(self, actions):
        n = {"all": len(actions)}
        for s in ("bound", "unbound", "stock", "cleared"):
            n[s] = sum(1 for a in actions if a["state"] == s)
        n["new"] = sum(1 for a in actions if a.get("new"))
        return n

    def part(self, scope):
        return [a for g in LIST["groups"] if g["scope"] == scope for a in g["actions"]]

    @contextlib.contextmanager
    def alt_page(self, listing, before=(), want=".rig .act__list", size=(1920, 1080, "on")):
        """A second page whose list is `listing`, a file the builder never writes, made for one test:
        it is written over the service's list and put back after. The page is left on Find's
        Actions list once `want` is drawn."""
        target = self.scene.inst.data / "rig" / "actions.json"
        saved = target.read_bytes()
        target.write_text(json.dumps(listing), encoding="utf-8")
        page = None
        try:
            page = self.edge.new_page(self.scene.url, before=before)
            page.size(size[0], size[1])
            self.assertTrue(page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20))
            page.js("document.documentElement.dataset.terminal = %s" % json.dumps(size[2]))
            page.click("#sw-rig")
            self.assertTrue(page.wait("window.scdash.rig() !== null", 20))
            page.click('.rig .tab[data-page="find"]')
            self.assertTrue(page.wait("window.scdash.rig().state.page === 'find'", 5))
            time.sleep(T.SETTLE)
            page.click('.rig .seg__b[data-list="actions"]')
            if want:
                self.assertTrue(page.wait("!!document.querySelector(%s)" % json.dumps(want), 15),
                                page.js("document.querySelector('.rig .find').textContent.slice(0, 300)"))
            yield page
        finally:
            target.write_bytes(saved)
            if page:
                page.close()
                self.edge.browser.call("Target.closeTarget", {"targetId": page.target_id})

    def rows_text(self, page=None):
        """The text of the Actions list (what is shown under the keys)."""
        return (page or self.page).js("document.querySelector('.rig .act__list').textContent")

    def shown(self, page=None):
        """The rows the Actions list shows, as (group, action) keys."""
        return {tuple(k.split("/", 1)) for k in (page or self.page).js(ACT_DRAWN)["rows"]}

    # the checks
    def test_fetched_when_wanted_the_switch_counts_and_opens_on_all_ship_groups(self):
        self.assertFalse(self.loaded_early, "the list was fetched before it was wanted")
        d = self.drawn()
        self.assertEqual(d["seg"], [["controls", "false", str(len(RIG["rows"]))],
                                    ["actions", "true", str(LIST["_meta"]["counts"]["total"]["listed"])]])
        cur = [e for e, _, c, _ in d["rail"] if c == "true"]
        self.assertEqual(cur, ["ship"])
        self.assertEqual([k for k, pressed, _ in d["keys"] if pressed == "true"], ["all"])
        ship = [g["id"] for g in LIST["groups"] if g["scope"] == "ship" and g["actions"]]
        self.assertEqual(sorted({r.split("/")[0] for r in d["rows"]}), sorted(ship))
        self.assertEqual(self.page.js("document.querySelector('.rig .find__hint').textContent"), "Click an action to open it")
        self.assertEqual(self.page.js("document.querySelector('.rig .find__in').placeholder"), "A word, or a button number")
        self.assertEqual(self.page.js("document.querySelector('.rig .act__src').textContent"),
                         "Game files · build " + LIST["_meta"]["build"]["version"])

    def test_the_keys_filter_and_count_what_is_in_view(self):
        n = self.counts(self.part("ship"))
        self.assertEqual({k: int(c) for k, _, c in self.drawn()["keys"]}, n)
        self.key("unbound")
        rows = self.drawn()["rows"]
        self.assertEqual(len(rows), n["unbound"])
        self.assertTrue(all(act(*r.split("/"))["state"] == "unbound" for r in rows))
        self.key("new")
        self.assertEqual([act(*r.split("/"))["id"] for r in self.drawn()["rows"]], [a["id"] for a in self.part("ship") if a.get("new")])
        self.key("all")
        self.entry("g:spaceship_movement")
        self.assertEqual({k: int(c) for k, _, c in self.drawn()["keys"]}, self.counts(GROUPS["spaceship_movement"]["actions"]))
        self.entry("ship")

    def test_the_rail_counts_are_the_file_s_and_part_3_folds(self):
        d = self.drawn()
        rail = {e: c for e, c, _, _ in d["rail"]}
        c = LIST["_meta"]["counts"]
        self.assertEqual(rail["ship"], "%d / %d" % (c["scopes"]["ship"]["bound"], c["scopes"]["ship"]["listed"]))
        self.assertEqual(rail["off"], str(c["scopes"]["off"]["listed"]))
        for g in LIST["groups"]:
            if g["scope"] in ("ship", "seat", "new") and g["actions"]:
                self.assertEqual(rail["g:" + g["id"]], "%d / %d" % (g["counts"]["bound"], g["counts"]["listed"]), g["id"])
        off = ["g:" + g["id"] for g in LIST["groups"] if g["scope"] == "off" and g["actions"]]
        self.assertTrue(off)
        self.assertFalse(set(off) & set(rail), "part 3 is folded at first")
        self.page.click(".rig .rail__more")
        self.settle()
        rail = {e: c for e, c, _, _ in self.drawn()["rail"]}
        self.assertTrue(set(off) <= set(rail))
        for g in LIST["groups"]:
            if g["scope"] == "off" and g["actions"]:
                self.assertEqual(rail["g:" + g["id"]], str(g["counts"]["listed"]))
        self.assertIn("Hide its", self.page.js("document.querySelector('.rig .rail__more').textContent"))
        self.page.click(".rig .rail__more")                     # folded again, then unfolded by typing
        self.settle()
        self.assertFalse(set(off) & {e for e, *_ in self.drawn()["rail"]})
        self.query("roll")
        self.assertTrue(set(off) <= {e for e, *_ in self.drawn()["rail"]})
        self.query("")
        self.assertFalse(set(off) & {e for e, *_ in self.drawn()["rail"]}, "typing does not keep it unfolded")
        self.page.click(".rig .rail__more")                     # one of its groups chosen: it stays unfolded
        self.settle()
        self.entry("g:player")
        self.assertEqual((self.state()["grp"], self.state()["fold"]), ("g:player", True))
        self.entry("ship")
        self.assertTrue(set(off) <= {e for e, *_ in self.drawn()["rail"]})
        self.page.click(".rig .rail__more")
        self.settle()
        self.assertFalse(self.state()["fold"])

    def test_shared_names_show_the_internal_name(self):
        self.page.click(".rig .rail__more")
        self.settle()
        names = dict(self.page.js("Array.from(document.querySelectorAll('.rig .rail__b[data-entry]')).map((b) => [b.dataset.entry, b.querySelector('.rail__name').textContent])"))
        self.assertEqual(names["g:player"], "On Foot - All · player")
        self.assertEqual(names["g:prone"], "On Foot - All · prone")
        self.assertEqual(names["g:spaceship_movement"], "Flight - Movement")
        self.page.click(".rig .rail__more")
        self.settle()
        self.entry("g:spaceship_movement")
        labels = dict(self.page.js("Array.from(document.querySelectorAll('.rig .act__list .ar')).map((n) => [n.dataset.act, n.querySelector('.rr__f').textContent])"))
        self.assertEqual(labels["spaceship_movement/v_pitch"], "Pitch · v_pitch")
        self.assertEqual(labels["spaceship_movement/v_pitch_mouse"], "Pitch · v_pitch_mouse")
        self.assertEqual(labels["spaceship_movement/v_autoland"], "Autoland")            # a label of its own: none
        self.entry("ship")

    def test_a_bound_action_s_badge_is_its_row_s_label_and_its_chip_opens_the_row(self):
        p = self.page
        a = act("spaceship_movement", "v_autoland")
        row = ROWS[a["row"]]
        sel = act_sel("spaceship_movement", "v_autoland")
        self.assertEqual(p.js("document.querySelector(%s).textContent" % json.dumps(sel + " .rr__n")), row["label"])
        self.assertIn("Throttle · ", p.js("document.querySelector(%s).textContent" % json.dumps(sel + " .rr__h")))
        tags = p.js("Array.from(document.querySelectorAll(%s)).map((n) => n.textContent)" % json.dumps(sel + " .rr__tag"))
        self.assertEqual(tags, ["hold"])                               # its job on the AP key is the hold
        self.assertTrue(p.js("!!document.querySelector(%s)" % json.dumps(sel + " .rmk")), "its job's mark")
        text = self.open("spaceship_movement", "v_autoland")
        self.assertIn("spaceship_movement / v_autoland", text)
        p.click(sel + " .rchip")
        self.assertTrue(p.wait("window.scdash.rig().state.page === %s" % json.dumps(row["view"]), 5))
        self.assertEqual(self.state()["sel"], row["id"])
        self.assertTrue(p.js("!!document.querySelector('.rig .rr--sel[data-key=%s]')" % json.dumps(row["id"])))
        self.settle()
        self.go_find()
        self.assertEqual(self.state()["list"], "actions")              # the choice is kept
        p.js("document.querySelector(%s).click()" % json.dumps(sel))  # closed again
        self.settle()

    def test_room_of_an_always_live_action_and_a_maybe_row(self):
        p = self.page
        text = self.open("spaceship_movement", "v_ifcs_toggle_esp")
        self.assertIn("This group is live in every operator mode", text)
        self.assertIn("No bound button is idle in every mode", text)
        room = GROUPS["spaceship_movement"]["room"]["buttons"]
        sel = act_sel("spaceship_movement", "v_ifcs_toggle_esp")
        chips = p.js("Array.from(document.querySelectorAll(%s)).map((c) => c.dataset.row)" % json.dumps(sel + " .rchip"))
        self.assertEqual(sorted(chips), sorted(room["free"]))
        for rid in room["free"]:
            self.assertIn(ROWS[rid]["text"], text, rid)              # the row's own text, whole
        self.assertEqual(p.js(ACT_CUT % json.dumps(sel + " .rchip, " + sel + " .rchip *")), [])
        p.js("document.querySelector(%s).click()" % json.dumps(sel))
        self.settle()
        # a group with `maybe` rows: those come under "not known", never under "idle"
        gid = next(g["id"] for g in LIST["groups"] if g.get("room", {}).get("buttons", {}).get("maybe")
                   and any(a["state"] == "unbound" and a["press"] for a in g["actions"]))
        aid = next(a["id"] for a in GROUPS[gid]["actions"] if a["state"] == "unbound" and a["press"])
        self.entry("g:" + gid)
        self.open(gid, aid)
        lines = p.js("Array.from(document.querySelectorAll(%s)).map((v) => [v.querySelector('.rr__t').textContent,"
                     " Array.from(v.querySelectorAll('.rchip')).map((c) => c.dataset.row)])" % json.dumps(act_sel(gid, aid) + " .ar__v"))
        maybe = sorted(m["row"] for m in GROUPS[gid]["room"]["buttons"]["maybe"])
        unknown = [rows for cap, rows in lines if cap.endswith("not known")]
        self.assertEqual([sorted(r) for r in unknown], [maybe])
        idle = [r for cap, rows in lines if "idle" in cap.lower() for r in rows]
        self.assertFalse(set(idle) & set(maybe))
        self.assertNotIn("free", p.js("document.querySelector(%s).innerText" % json.dumps(act_sel(gid, aid))).lower())
        p.js("document.querySelector(%s).click()" % json.dumps(act_sel(gid, aid)))
        self.settle()
        self.entry("ship")

    def test_press_and_analog_neither_and_never_cannot_fire(self):
        p = self.page
        text = self.open("spaceship_mining", "v_mining_throttle")
        sel = act_sel("spaceship_mining", "v_mining_throttle")
        caps = p.js("Array.from(document.querySelectorAll(%s)).map((n) => n.textContent)" % json.dumps(sel + " .rr__t"))
        self.assertTrue(any("button" in c.lower() for c in caps) and any("axes" in c.lower() or "axis" in c.lower() for c in caps), caps)
        self.assertIn("It also takes an analog value", text)
        p.js("document.querySelector(%s).click()" % json.dumps(sel))
        self.settle()
        text = self.open("spaceship_movement", "v_odd_one")
        self.assertIn("The game's file does not say how this action is fired.", text)
        self.assertIn("The game's file gives it no press, hold or release trigger.", text)
        self.assertNotIn("cannot fire", p.js("document.body.innerText"))
        p.js("document.querySelector(%s).click()" % json.dumps(act_sel("spaceship_movement", "v_odd_one")))
        self.settle()

    def test_a_kept_empty_slot_is_not_bound_and_has_room(self):
        p = self.page
        self.entry("g:spaceship_movement")
        self.key("unbound")
        sel = act_sel("spaceship_movement", "v_ifcs_vector_decoupling_toggle")
        self.assertIn("spaceship_movement/v_ifcs_vector_decoupling_toggle", self.drawn()["rows"])
        self.assertIn("slot kept empty", p.js("document.querySelector(%s).textContent" % json.dumps(sel)))
        text = self.open("spaceship_movement", "v_ifcs_vector_decoupling_toggle")
        self.assertIn("MOZA.xml keeps this action's joystick slot empty.", text)
        self.assertIn("room", text.lower())
        p.js("document.querySelector(%s).click()" % json.dumps(sel))
        self.settle()
        self.key("all")
        self.entry("ship")

    def test_an_opened_gamepad_action_is_not_looked_for(self):
        p = self.page
        self.entry("off")
        self.assertIn("are played on the gamepad", p.js("document.querySelector('.rig .ar__why').textContent"))
        text = self.open("player", "moveforward")
        self.assertIn("Not looked for.", text)
        sel = act_sel("player", "moveforward")
        self.assertEqual(p.js("document.querySelectorAll(%s).length" % json.dumps(sel + " .rchip")), 0)
        self.assertTrue(p.js("document.querySelector(%s).classList.contains('ar--off')" % json.dumps(sel)))
        # its name in the second text color, not the normal one a ship group's unbound row has (§6.3)
        color = p.js("getComputedStyle(document.querySelector(%s)).color" % json.dumps(sel + " .rr__f"))
        self.assertEqual(color, p.js(ACT_COLOR % json.dumps("var(--c-text-2)")))
        self.assertNotEqual(color, p.js(ACT_COLOR % json.dumps("var(--c-text)")))
        p.js("document.querySelector(%s).click()" % json.dumps(sel))
        self.settle()
        self.entry("ship")
        self.assertEqual(p.js("getComputedStyle(document.querySelector(%s)).color" % json.dumps(act_sel("spaceship_movement", "v_ifcs_toggle_esp") + " .rr__f")),
                         p.js(ACT_COLOR % json.dumps("var(--c-text)")))

    def test_esp_typed_on_controls_shows_the_bridge(self):
        p = self.page
        self.list("controls")
        self.query("esp")
        self.assertIn("Nothing on the rig matches", p.js("document.querySelector('.rig .find__list').textContent"))
        head = p.js("document.querySelector('.rig .ar__bridge').textContent")
        hits = [a for g in LIST["groups"] for a in g["actions"]
                if "esp" in " ".join([a["label"], a["id"], a.get("desc", ""), g["name"]]).lower()]
        self.assertIn("The game's actions · ", head)
        self.assertIn("Show in Actions", head)
        self.assertTrue(p.js("!!document.querySelector(%s)" % json.dumps(act_sel("spaceship_movement", "v_ifcs_toggle_esp"))))
        self.assertGreaterEqual(int(re.search(r"· (\d+) match", head).group(1)), len(hits))
        p.click(".rig .ar__go")
        self.assertTrue(p.wait("window.scdash.rig().state.list === 'actions'", 5))
        self.assertEqual(self.state()["q"], "esp")
        self.settle()
        self.query("")

    def test_typing_marks_no_entry_a_click_narrows_and_clearing_brings_the_group_back(self):
        self.entry("g:spaceship_movement")
        self.query("decoy")
        d = self.drawn()
        self.assertEqual([e for e, _, c, _ in d["rail"] if c == "true"], [])
        self.assertIn("Matches", self.page.js("document.querySelector('.rig .rail__k').textContent"))
        hits = {r.split("/")[0] for r in d["rows"]}
        self.assertTrue(hits)
        gid = sorted(hits)[0]
        self.entry("g:" + gid)
        d = self.drawn()
        self.assertEqual([e for e, _, c, _ in d["rail"] if c == "true"], ["g:" + gid])
        self.assertEqual({r.split("/")[0] for r in d["rows"]}, {gid})
        self.entry("g:" + gid)                                     # a second click: every match again
        self.assertEqual([e for e, _, c, _ in self.drawn()["rail"] if c == "true"], [])
        self.query("")
        self.assertEqual([e for e, _, c, _ in self.drawn()["rail"] if c == "true"], ["g:spaceship_movement"])
        self.entry("ship")

    def test_a_dimmed_entry_is_at_55_percent(self):
        """Under Mining or Salvage a ship group dead in that mode is dimmed; under Flight only one
        dead in all three of its modes; a mode not known is never dead (ACTIONS.md §6.2)."""
        ship = [g for g in LIST["groups"] if g["scope"] == "ship" and g["actions"]]
        flight = RIG["live_modes"]["flight"]
        # the list has the cases that tell the rule apart: dead in some of Flight's modes only, and modes not known
        self.assertTrue(any(g.get("modes") and 0 < len(set(g["modes"]["dead"]) & set(flight)) < len(flight) for g in ship))
        self.assertTrue(any(g.get("modes") and "mining" in g["modes"]["unknown"] for g in ship))
        for f in ("mining", "salvage", "flight", "all"):
            self.mode(f)
            op = {e: o for e, _, _, o in self.drawn()["rail"]}
            for g in ship:
                self.assertEqual(op["g:" + g["id"]], "0.55" if act_dead(g, f) else "1", (f, g["id"]))
        self.assertEqual(op["g:spaceship_mining"], "1")
        self.assertTrue(all(o == "1" for o in [o for _, _, _, o in self.drawn()["rail"]]))

    def test_the_source_line_in_the_four_shapes_with_six_keys_and_nothing_cut(self):
        p = self.page
        problems = []
        self.assertEqual(len(self.drawn()["keys"]), 6)
        for w, hh, term in SHAPES:
            p.size(w, hh)
            p.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
            time.sleep(0.2)
            where = p.js(ACT_SOURCE)
            if where:
                problems.append("%dx%d %s: the source line is %s" % (w, hh, term, where))
            line = p.js(ACT_SOURCE_LINE)        # one line: beside the keys, or on a row of its own, right-aligned
            if line["lines"] != 1 or line["right"] > 2:
                problems.append("%dx%d %s: the source line %s" % (w, hh, term, line))
            cut = p.js(ACT_CUT % json.dumps(".rig .act__top *, .rig .rail__k"))
            problems += ["%dx%d %s: %s" % (w, hh, term, x) for x in cut]
        self.assertEqual(problems, [])

    def test_no_type_under_18_px_no_inline_style_and_no_overflow(self):
        p = self.page
        problems = []
        cases = [("ship", None, ""), ("g:spaceship_movement", ("spaceship_movement", "v_ifcs_toggle_esp"), ""),
                 ("g:spaceship_mining", ("spaceship_mining", "v_mining_throttle"), ""), ("off", ("player", "moveforward"), ""),
                 (None, None, "wave")]
        for w, hh, term in SHAPES + ((820, 1000, "on"),):
            p.size(w, hh)
            p.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
            for eid, opened, q in cases:
                p.js("(() => { const i = document.querySelector('.rig .find__in'); i.value = %s; i.dispatchEvent(new Event('input')); })()" % json.dumps(q))
                if eid:
                    p.js("document.querySelector('.rig .rail__b[data-entry=%s]').click()" % json.dumps(eid))
                if opened:
                    p.js("document.querySelector(%s).click()" % json.dumps(act_sel(*opened)))
                time.sleep(0.05)
                tag = "%dx%d %s %s %s" % (w, hh, term, eid, q)
                problems += ["%s: %s" % (tag, x) for x in p.js(T.SMALL_TYPE)]
                problems += ["%s: %s" % (tag, x) for x in p.js(ACT_ONE_LINE)]
                problems += ["%s: cut %s" % (tag, x) for x in p.js(ACT_CUT % json.dumps(".rig .rchip, .rig .rchip *"))]
                problems += ["%s: inline style %s" % (tag, x) for x in p.js(ACT_INLINE)]
                over = p.js("(() => { const v = document.getElementById('view'); return Math.max(v.scrollHeight - v.clientHeight, v.scrollWidth - v.clientWidth); })()")
                if over > 1 and w >= 1080:
                    problems.append("%s: the view overflows by %s px" % (tag, over))
                if opened:
                    p.js("document.querySelector(%s).click()" % json.dumps(act_sel(*opened)))
        p.js("(() => { const i = document.querySelector('.rig .find__in'); i.value = ''; i.dispatchEvent(new Event('input')); })()")
        self.assertEqual(problems, [])

    def test_no_text_of_a_missing_part(self):
        """Element.append(null) writes "null" where h() skips it: the keys read "NULL ALL" and a
        bound action's chip "null" once (T004's first captures)."""
        p = self.page
        bad = r"(() => /\b(null|undefined|NaN)\b/i.test(document.querySelector('.rig .find').textContent))()"
        self.assertFalse(p.js(bad), p.js("document.querySelector('.rig .act__top').textContent"))
        self.open("spaceship_movement", "v_autoland")                  # a chip with no note
        self.assertFalse(p.js(bad), p.js("document.querySelector(%s).textContent" % json.dumps(act_sel("spaceship_movement", "v_autoland"))))
        p.js("document.querySelector(%s).click()" % json.dumps(act_sel("spaceship_movement", "v_autoland")))
        self.settle()
        self.open("spaceship_movement", "v_ifcs_toggle_esp")            # chips with their notes
        self.assertFalse(p.js(bad))
        p.js("document.querySelector(%s).click()" % json.dumps(act_sel("spaceship_movement", "v_ifcs_toggle_esp")))
        self.settle()

    def test_the_narrow_layout_puts_the_rail_above_the_list(self):
        p = self.page
        p.size(820, 1000)
        time.sleep(0.3)
        r = p.js("(() => { const a = document.querySelector('.rig .rail').getBoundingClientRect(),"
                 " b = document.querySelector('.rig .act__list').getBoundingClientRect(); return [a.bottom <= b.top + 1, a.height]; })()")
        self.assertTrue(r[0], "the rail is not above the list")
        self.assertLessEqual(r[1], 5 * 30 + 8 + 1)

    # ---- review T064 (F1 to F6), each with a test that fails without its fix
    def test_the_bridge_opens_actions_on_every_match_and_an_empty_list_says_why(self):
        """F1: a row clicked in the bridge, and Show in Actions, open Actions on key All with no
        entry clicked, so the clicked action is in the list. The review's case: key Bound and an
        entry clicked while typing left "No action of the game matches" over a list of matches."""
        p = self.page
        esp = act_matches(LIST, "esp")
        self.assertIn(("spaceship_movement", "v_ifcs_toggle_esp"), {(g["id"], a["id"]) for g, a in esp})
        self.assertFalse([a for _, a in esp if a["state"] == "bound"])
        self.key("bound")
        self.query("esp")
        self.assertEqual(self.rows_text(), "%d actions match “esp”, but none of them is bound" % len(esp))
        self.entry("g:spaceship_mining")                          # an entry clicked while typing, with no match in it
        self.assertEqual(self.state()["qgrp"], "g:spaceship_mining")
        self.assertEqual(self.rows_text(), "%d actions match “esp”, none of them in Vehicles - Mining" % len(esp))
        # a row clicked in the bridge
        self.list("controls")
        sel = act_sel("spaceship_movement", "v_ifcs_toggle_esp")
        p.click(sel + " .rr__n")
        self.assertTrue(p.wait("window.scdash.rig().state.list === 'actions'", 5))
        self.settle()
        s = self.state()
        self.assertEqual((s["key"], s["qgrp"], s["asel"], s["q"]), ("all", None, "spaceship_movement/v_ifcs_toggle_esp", "esp"))
        self.assertTrue(p.js("!!document.querySelector('.rig .act__list .ar.rr--sel[data-act=\"spaceship_movement/v_ifcs_toggle_esp\"]')"))
        self.assertEqual(self.shown(), {(g["id"], a["id"]) for g, a in esp})
        # Show in Actions, from the same state
        self.key("bound")
        self.entry("g:spaceship_mining")
        self.list("controls")
        p.click(".rig .ar__go")
        self.assertTrue(p.wait("window.scdash.rig().state.list === 'actions'", 5))
        self.settle()
        self.assertEqual((self.state()["key"], self.state()["qgrp"]), ("all", None))
        self.assertEqual(self.shown(), {(g["id"], a["id"]) for g, a in esp})
        self.query("zzzz")
        self.assertEqual(self.rows_text(), "No action of the game matches “zzzz”")
        # one match is "it", with its own state ("1 action matches, none of them in" read wrong)
        wave = act_matches(LIST, "wave")
        self.assertEqual([a["state"] for _, a in wave], ["unbound"])
        self.key("bound")
        self.query("wave")
        self.assertEqual(self.rows_text(), "1 action matches “wave”, and it is not bound")
        self.entry("g:spaceship_mining")
        self.assertEqual(self.rows_text(), "1 action matches “wave”, but it is not in Vehicles - Mining")
        self.query("")

    def test_the_rail_stays_where_it_is_scrolled(self):
        """F2: the rail moves only when the chosen entry changes, or for the fold line just clicked
        (it stays in sight with the groups it showed). A key, a row, the mode filter: the rail stays
        where the user scrolled it. On a list with more groups than the real one, so that the rail
        scrolls in every shape."""
        big = copy.deepcopy(LIST)
        at = next(i for i, g in enumerate(big["groups"]) if g["scope"] != "ship")
        for i in range(40):
            g = copy.deepcopy(GROUPS["spaceship_hud"])
            g.update(id="zz_ship_%02d" % i, name="Ship Group %02d" % i)
            big["groups"].insert(at, g)
        for i in range(16):
            g = copy.deepcopy(GROUPS["player_emotes"])
            g.update(id="zz_off_%02d" % i, name="Gamepad Group %02d" % i)
            big["groups"].append(g)
        top = "document.querySelector('.rig .rail').scrollTop"
        inside = ("(() => { const r = document.querySelector('.rig .rail').getBoundingClientRect(), n = document.querySelector(%s);"
                  " const b = n.getBoundingClientRect(); return b.top >= r.top - 1 && b.bottom <= r.bottom + 1; })()")
        with self.alt_page(big) as page:
            for w, hh, term in SHAPES:
                tag = (w, hh, term)
                page.size(w, hh)
                page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
                time.sleep(0.2)
                self.assertGreater(page.js("(() => { const r = document.querySelector('.rig .rail'); return r.scrollHeight - r.clientHeight; })()"), 60, tag)
                # to the rail's end, then the fold line: it stays in sight, and so do the groups it showed
                page.js("(() => { const r = document.querySelector('.rig .rail'); r.scrollTop = r.scrollHeight; })()")
                before = page.js(top)
                page.click(".rig .rail__more")
                self.assertTrue(page.wait("window.scdash.rig().state.fold === true", 5), tag)
                self.settle()
                self.assertTrue(page.js(inside % json.dumps(".rig .rail__more")), tag)
                self.assertTrue(page.js(inside % json.dumps('.rig .rail__b[data-entry="g:player"]')), tag)
                self.assertGreater(page.js(top), before - 2, tag)
                # a key, the mode filter and a row leave it where it is
                kept = page.js(top)
                for click in ('.rig .akey[data-key="bound"]', '.rig .akey[data-key="all"]', '.rig .mode[data-mode="mining"]',
                              '.rig .mode[data-mode="all"]', ".rig .act__list .ar .rr__n", ".rig .act__list .ar.rr--sel .rr__n"):
                    if "act__list" in click:
                        page.js("document.querySelector(%s).scrollIntoView({block: 'nearest'})" % json.dumps(click))
                    page.click(click)
                    self.settle()
                    self.assertAlmostEqual(page.js(top), kept, delta=1, msg="%s after %s" % (tag, click))
                # a new choice is brought into sight
                page.js("document.querySelector('.rig .rail').scrollTop = 0")
                page.js("document.querySelector('.rig .rail__b[data-entry=\"g:zz_off_15\"]').scrollIntoView({block: 'nearest'})")
                page.click('.rig .rail__b[data-entry="g:zz_off_15"]')
                self.settle()
                self.assertTrue(page.js(inside % json.dumps('.rig .rail__b[data-entry="g:zz_off_15"]')), tag)
                page.js("document.querySelector('.rig .rail').scrollTop = 0")
                page.click('.rig .rail__b[data-entry="ship"]')
                self.settle()
                page.js("document.querySelector('.rig .rail__more').scrollIntoView({block: 'end'})")
                page.click(".rig .rail__more")                  # hidden again, from the rail's foot
                self.assertTrue(page.wait("window.scdash.rig().state.fold === false", 5), tag)
                self.settle()
                self.assertTrue(page.js(inside % json.dumps(".rig .rail__more")), tag)

    def test_the_hint_is_whole_in_the_four_shapes(self):
        """F3: Find's hint is whole in the four shapes, on both lists, with and without text (with
        a count beside the switch it was cut in three of the four)."""
        p = self.page
        problems = []
        for which, hint in (("controls", "Click a row to see it on its diagram"), ("actions", "Click an action to open it")):
            self.list(which)
            for q in ("", "esp"):
                self.query(q)
                for w, hh, term in SHAPES:
                    p.size(w, hh)
                    p.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
                    time.sleep(0.15)
                    r = p.js("(() => { const n = document.querySelector('.rig .find__hint'); return [n.textContent, n.scrollWidth, n.clientWidth]; })()")
                    if r[0] != hint or r[1] > r[2] or r[2] == 0:
                        problems.append("%s %r %dx%d %s: %r" % (which, q, w, hh, term, r))
        self.query("")
        self.list("actions")
        self.assertEqual(problems, [])

    def test_names_from_the_file_are_names_never_keys_of_an_object(self):
        """F4: a group, an action, a key, a mode or an activation named like a property every
        object has ("constructor", "__proto__", "toString"): the list is drawn, and the names read
        as they are (the review: "byName[G.name].push is not a function", the whole list lost)."""
        alt = copy.deepcopy(LIST)
        hud = GROUPS["spaceship_hud"]
        for gid, name in (("constructor", "constructor"), ("__proto__", "toString"), ("hasOwnProperty", "__proto__"), ("valueOf", "__proto__")):
            g = copy.deepcopy(hud)
            g.update(id=gid, name=name, modes={"live": ["constructor", "combat"], "dead": ["__proto__"], "unknown": ["toString"]})
            alt["groups"].insert(1, g)
        a = alt["groups"][1]["actions"][0]                       # in the group "valueOf", named "__proto__"
        a.update(id="constructor", label="constructor", act="constructor", keys={"kb": ["constructor"], "mouse": ["__proto__"]})
        alt["groups"][1]["actions"].append(dict(copy.deepcopy(a), id="constructor_too", keys={}))   # the same label twice in a group
        alt["_meta"]["activation"]["__proto__"] = {"words": "valueOf"}
        with self.alt_page(alt) as page:
            names = dict(page.js("Array.from(document.querySelectorAll('.rig .rail__b[data-entry]')).map((b) => [b.dataset.entry, b.querySelector('.rail__name').textContent])"))
            self.assertEqual(names["g:constructor"], "constructor")
            self.assertEqual(names["g:__proto__"], "toString")
            self.assertEqual(names["g:hasOwnProperty"], "__proto__ · hasOwnProperty")      # a shared name: its internal name after it
            self.entry("g:valueOf", page)
            self.assertEqual(page.js("document.querySelector('.rig .act__list .ar__sec-m').textContent"), "Live in Combat")
            self.assertEqual(page.js("document.querySelector(%s).textContent" % json.dumps(act_sel("valueOf", "constructor") + " .rr__h")),
                             "Keyboard Constructor")
            labels = page.js("Array.from(document.querySelectorAll('.rig .act__list .ar .rr__f')).map((n) => n.textContent)")
            self.assertEqual(sorted(labels), ["constructor · constructor", "constructor · constructor_too"])
            self.open("valueOf", "constructor", page)
            lines = self.lines("valueOf", "constructor", page)
            self.assertEqual(lines["Press"], "constructor")
            self.assertEqual(lines["Game default"], "keyboard Constructor · mouse __proto__")
            text = page.js("document.querySelector('.rig .find').textContent")
            for bad in ("function", "native code", "[object", "could not be"):
                self.assertNotIn(bad, text)

    def test_long_unbroken_text_wraps_inside_its_box(self):
        """F5: a group name, a label, a description, a key and a build number without a space wrap
        inside their boxes: nothing scrolls sideways, in the four shapes (the review: 4,596 px for
        the group name, 191,846 px for the description)."""
        alt = copy.deepcopy(LIST)
        g = copy.deepcopy(GROUPS["spaceship_hud"])
        g.update(id="zz_long", name="G" * 400)
        g["actions"][0].update(label="L" * 3000, desc="D" * 20000, keys={"kb": ["k" * 3000]})
        alt["groups"].insert(1, g)
        alt["_meta"]["build"]["version"] = "9." + "9" * 300
        aid = g["actions"][0]["id"]
        problems = []
        with self.alt_page(alt) as page:
            self.entry("g:zz_long", page)
            self.open("zz_long", aid, page)
            for w, hh, term in SHAPES:
                page.size(w, hh)
                page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
                time.sleep(0.25)
                problems += ["%dx%d %s: %s" % (w, hh, term, x) for x in page.js(ACT_WIDE)]
                # and whole: an opened row's label, hint and lines, and the group's name, are not clipped either
                cut = page.js(ACT_CUT % json.dumps(".rig .act__list .ar.rr--sel .rr__f, .rig .act__list .ar.rr--sel .rr__h, "
                                                   ".rig .act__list .ar.rr--sel .rr__vt, .rig .act__list .ar__sec-t"))
                problems += ["%dx%d %s: cut %s" % (w, hh, term, x[:60]) for x in cut]
                src = page.js(ACT_SOURCE)
                if src:
                    problems.append("%dx%d %s: the source line is %s" % (w, hh, term, src[:80]))
        self.assertEqual(problems, [])

    def test_a_mouse_axis_is_named_once_and_an_analog_action_without_a_trigger_says_so(self):
        """F6: "mouse Mouse Y axis" said the device twice. And the Press line of an action the game
        gives no trigger but an analog value, and a game default line with two devices."""
        sel = act_sel("spaceship_movement", "v_pitch_mouse")
        self.assertEqual(self.page.js("document.querySelector(%s).textContent" % json.dumps(sel + " .rr__h")), "Mouse Y axis")
        self.open("spaceship_movement", "v_pitch_mouse")
        lines = self.lines("spaceship_movement", "v_pitch_mouse")
        self.assertEqual(lines["Game default"], "Mouse Y axis")
        self.assertEqual(lines["Press"], "The game's file gives it no press, hold or release trigger. It takes an analog value (an axis).")
        self.close_open()
        self.open("spaceship_movement", "v_ifcs_vector_decoupling_toggle")
        self.assertEqual(self.lines("spaceship_movement", "v_ifcs_vector_decoupling_toggle")["Game default"], "keyboard C · gamepad b")
        self.close_open()
        # the game's "mouse1_2" (Melee - Block on foot) names the mouse too: once
        self.assertEqual(act("player", "melee_block")["keys"], {"mouse": ["mouse1_2"]})
        self.entry("off")
        self.assertEqual(self.page.js("document.querySelector(%s).textContent" % json.dumps(act_sel("player", "melee_block") + " .rr__h")), "Mouse1_2")
        self.open("player", "melee_block")
        self.assertEqual(self.lines("player", "melee_block")["Game default"], "Mouse1_2")
        self.close_open()
        self.entry("ship")

    def test_hiding_the_gamepad_groups_with_one_chosen_chooses_their_entry(self):
        """F6: with one of the gamepad's groups chosen, "Hide its groups" left no entry marked over
        that group's list; it now chooses "On foot, ground, menus", which holds them."""
        p = self.page
        p.click(".rig .rail__more")
        self.settle()
        self.entry("g:player")
        p.click(".rig .rail__more")
        self.assertTrue(p.wait("window.scdash.rig().state.fold === false", 5))
        self.settle()
        self.assertEqual(self.state()["grp"], "off")
        self.assertEqual([e for e, _, c, _ in self.drawn()["rail"] if c == "true"], ["off"])
        off = {(g["id"], a["id"]) for g in LIST["groups"] if g["scope"] == "off" for a in g["actions"]}
        self.assertEqual(self.shown(), off)
        self.entry("ship")

    def test_a_drag_over_the_internal_name_selects_it_and_the_row_stays_open(self):
        """F6: a drag over "spaceship_movement / v_ifcs_toggle_esp" (to copy it) ended in a click
        that closed the row. A plain click still closes it."""
        p = self.page
        sel = act_sel("spaceship_movement", "v_ifcs_toggle_esp")
        self.open("spaceship_movement", "v_ifcs_toggle_esp")
        r = p.js("(() => { const b = document.querySelector(%s).getBoundingClientRect(); return [b.left, b.right, b.top + b.height / 2]; })()"
                 % json.dumps(sel + " .rr__vt.ar__code"))
        x0, x1, y = r[0] + 1, r[1] - 1, r[2]
        for kind, x, buttons in (("mouseMoved", x0, 0), ("mousePressed", x0, 1), ("mouseMoved", (x0 + x1) / 2, 1),
                                 ("mouseMoved", x1, 1), ("mouseReleased", x1, 0)):
            p.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "none" if kind == "mouseMoved" and not buttons else "left",
                                                "buttons": buttons, "clickCount": 1})
        time.sleep(0.2)
        self.assertIn("v_ifcs_toggle_esp", p.js("String(window.getSelection())"))
        self.assertEqual(self.state()["asel"], "spaceship_movement/v_ifcs_toggle_esp")
        self.assertTrue(p.js("!!document.querySelector(%s)" % json.dumps(sel + ".rr--sel")))
        self.settle()
        p.click(sel + " .rr__n")                                   # a plain click: closed
        self.assertTrue(p.wait("window.scdash.rig().state.asel === null", 5))
        self.settle()

    def test_an_empty_list_says_so(self):
        """F6: a list with no group left the pane blank."""
        alt = copy.deepcopy(LIST)
        alt["groups"] = []
        with self.alt_page(alt) as page:
            self.assertEqual(self.rows_text(page), "The list holds no action in a ship group")

    def test_a_list_that_never_comes_is_given_up_and_said_so(self):
        """F6: a fetch with no answer left "Reading the game's actions…" for good. It now has the
        page's time limit for a request; then the pane says so, with Try again (and no retry: the
        user would wait twice)."""
        seconds = int(re.search(r"const REQUEST_SECONDS = (\d+);", (lib.DASHBOARD / "web" / "app.js").read_text(encoding="utf-8")).group(1))
        hang = ("window.__actCalls = 0; (() => { const f = window.fetch; window.fetch = function (u, init) {"
                " if (String(u).endsWith('/rig/actions.json') && ++window.__actCalls === 1) {"
                "   return new Promise((ok, no) => { if (init && init.signal) init.signal.addEventListener('abort', () => no(init.signal.reason)); });"
                " } return f.apply(this, arguments); }; })();")
        with self.alt_page(LIST, before=(hang,), want=None) as page:
            t = time.monotonic()
            self.assertTrue(page.wait("!!document.querySelector('.rig .act__pane.rig__fail')", seconds + 8), "never given up")
            self.assertGreater(time.monotonic() - t, seconds - 2)
            self.assertIn("did not answer within %d s" % seconds, page.js("document.querySelector('.rig .act__pane').textContent"))
            self.assertEqual(page.js("window.__actCalls"), 1)
            time.sleep(T.SETTLE)
            page.click(".rig .act__pane .pbtn")
            self.assertTrue(page.wait("!!document.querySelector('.rig .act__list .ar')", 10))
            self.assertEqual(page.js("window.__actCalls"), 2)

    # ---- rules of §6 and §8 the stage's first tests did not hold (the mutations of review T064)
    def test_a_list_of_another_schema_is_not_read(self):
        alt = copy.deepcopy(LIST)
        alt["_meta"]["schema"] = 2
        with self.alt_page(alt, want=".rig .act__pane.rig__fail") as page:
            text = page.js("document.querySelector('.rig .act__pane').textContent")
            self.assertIn("could not be loaded", text)
            self.assertIn("schema 2", text)
            self.assertTrue(page.js("!!document.querySelector('.rig .act__pane .pbtn')"))

    def test_room_is_the_file_s_and_follows_its_rules(self):
        """No room for a gamepad group, even when the file gives one; when the file does not know
        a group's modes, only the unbound controls, never idle or not known ones; and no New key
        when nothing is new (§8)."""
        alt = copy.deepcopy(LIST)
        by = {g["id"]: g for g in alt["groups"]}
        by["player"]["room"] = copy.deepcopy(by["spaceship_movement"]["room"])
        mining = by["spaceship_mining"]["room"]["buttons"]
        hud = by["spaceship_hud"]["room"]
        self.assertFalse(hud["known"])
        hud["buttons"]["free"] = list(hud["buttons"]["free"]) + [r for r in mining["free"] if not ROWS[r].get("unbound")]
        hud["buttons"]["maybe"] = copy.deepcopy(mining["maybe"])
        for g in alt["groups"]:
            for a in g["actions"]:
                a.pop("new", None)
        unbound = sorted(r for r in hud["buttons"]["free"] if ROWS[r].get("unbound"))
        self.assertTrue(unbound and len(unbound) < len(hud["buttons"]["free"]))
        with self.alt_page(alt) as page:
            self.assertEqual([k for k, _, _ in self.drawn(page)["keys"]], ["all", "bound", "unbound", "stock", "cleared"])
            self.entry("off", page)
            text = self.open("player", "moveforward", page)
            self.assertIn("Not looked for.", text)
            self.assertEqual(page.js("document.querySelectorAll(%s).length" % json.dumps(act_sel("player", "moveforward") + " .rchip")), 0)
            self.close_open(page)
            self.entry("g:spaceship_hud", page)
            self.open("spaceship_hud", "v_hud_thing", page)
            lines = self.lines("spaceship_hud", "v_hud_thing", page)
            self.assertIn("do not say in which operator modes", lines["Room"])
            self.assertFalse([c for c in lines if "idle" in c.lower() or "not known" in c.lower()], list(lines))
            chips = page.js("Array.from(document.querySelectorAll(%s)).map((c) => c.dataset.row)" % json.dumps(act_sel("spaceship_hud", "v_hud_thing") + " .rchip"))
            self.assertEqual(sorted(chips), unbound)

    def test_sections_come_in_their_order(self):
        """In a ship group: Bound, Not bound, Game default still live, Game default cleared; in a
        gamepad group the two that touch the stick first (§6.2)."""
        order = {"ship": ["bound", "unbound", "stock", "cleared"], "off": ["cleared", "stock", "unbound"]}
        word = {"bound": "Bound", "unbound": "Not bound", "stock": "Game default still live", "cleared": "Game default cleared"}
        self.page.click(".rig .rail__more")
        self.settle()
        for gid, kind in (("spaceship_movement", "ship"), ("spaceship_mining", "ship"), ("vehicle_driver", "off")):
            self.entry("g:" + gid)
            acts = GROUPS[gid]["actions"]
            want = ["%s · %d" % (word[s], n) for s in order[kind] for n in [sum(a["state"] == s for a in acts)] if n]
            self.assertEqual(self.page.js("Array.from(document.querySelectorAll('.rig .act__list .ar__k')).map((n) => n.textContent)"), want, gid)
        self.entry("ship")

    def test_the_bridge_lists_eight_gamepad_ones_last_and_counts_what_is_not_bound(self):
        p = self.page
        self.list("controls")
        for q in ("thing", "e"):
            self.query(q)
            hits = act_matches(LIST, q)
            hits.sort(key=lambda ga: act_part(ga[0]) == 3)            # stable: ship and seat ones first
            rows = p.js("Array.from(document.querySelectorAll('.rig .ag--bridge .ar')).map((n) => n.dataset.act)")
            self.assertEqual(rows, ["%s/%s" % (g["id"], a["id"]) for g, a in hits[:8]], q)
            head = p.js("document.querySelector('.rig .ar__bridge-t').textContent")
            self.assertEqual(head, "The game's actions · %d match · %d not bound" % (len(hits), sum(a["state"] == "unbound" for _, a in hits)), q)
        self.assertGreater(len(act_matches(LIST, "e")), 8)
        thing = act_matches(LIST, "thing")
        self.assertTrue(any(act_part(g) == 3 for g, _ in thing) and any(act_part(g) == 2 for g, _ in thing))
        self.assertNotEqual(sum(a["state"] == "unbound" for _, a in thing), sum(a["state"] != "bound" for _, a in thing))
        self.query("")
        self.list("actions")

    def test_every_bound_action_shows_its_own_job_s_mark(self):
        """A bound action's mark is its own job's (the AP key's hold), else its variant's (the right
        hat's mining module), else its row's (§6.3)."""
        marks = dict(self.page.js("Array.from(document.querySelectorAll('.rig .act__list .ar--bound')).map((n) => [n.dataset.act,"
                                  " ((n.querySelector('.rmk') || {}).className || '').split(' ').filter((c) => /^rmk--/.test(c) && c !== 'rmk--bare').map((c) => c.slice(5))[0] || null])"))
        bound = [(g, a) for g in LIST["groups"] if g["scope"] == "ship" for a in g["actions"] if a["state"] == "bound"]
        self.assertTrue(bound)
        for g, a in bound:
            self.assertEqual(marks["%s/%s" % (g["id"], a["id"])], act_mark(g, a), a["id"])

    def test_typed_text_finds_by_every_field_in_every_part_and_the_keys_count_it(self):
        """Every word in the label, internal name, description, group, or a bound control's label,
        place and group; a number finds the actions on that button; all three parts (§6.5)."""
        for q in ("wave", "between", "keypad", "10", "esp", "pitch", "drive something"):
            self.query(q)
            want = act_matches(LIST, q)
            self.assertTrue(want, q)
            self.assertEqual(self.shown(), {(g["id"], a["id"]) for g, a in want}, q)
            self.assertEqual({k: int(c) for k, _, c in self.drawn()["keys"]}, self.counts([a for _, a in want]), q)
        self.query("")

    def test_the_hints_of_a_live_default_and_a_cleared_one(self):
        p = self.page
        hint = lambda gid, aid: p.js("document.querySelector(%s).textContent" % json.dumps(act_sel(gid, aid) + " .rr__h"))   # noqa: E731
        self.assertTrue(hint("spaceship_weapons", "v_weapon_preset_attack").startswith("game default, still live · Stick · "))
        self.assertTrue(hint("spaceship_movement", "v_toggle_landing_system").startswith("game default removed · Stick 12 · "))

    def test_the_gamepad_paragraph_counts_what_touches_the_stick(self):
        off = [g for g in LIST["groups"] if g["scope"] == "off" and g["actions"]]
        acts = [a for g in off for a in g["actions"]]
        n = {s: sum(a["state"] == s for a in acts) for s in ("stock", "cleared")}
        self.entry("off")
        self.assertEqual(self.page.js("document.querySelector('.rig .ar__why').textContent"),
                         "On foot, E.V.A., ground vehicles, menus and spectator are played on the gamepad: the rig binds nothing there, by design. "
                         "They are listed so the whole game is in one place: %d actions in %d groups. %d of them touch the stick: %d game defaults "
                         "the profile clears and %d it leaves live." % (len(acts), len(off), n["stock"] + n["cleared"], n["cleared"], n["stock"]))
        self.entry("ship")

    def test_one_column_or_two_by_the_list_s_width(self):
        """Two columns from a list width of 1040 px, and an opened action takes the whole width (§6.2, §6.4)."""
        p = self.page
        self.entry("g:spaceship_movement")
        seen = set()
        for w, hh, term in SHAPES:
            p.size(w, hh)
            p.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
            time.sleep(0.2)
            r = p.js("(() => { const l = document.querySelector('.rig .act__list'), ol = l.querySelectorAll('.rr-list')[1];"
                     " return [l.clientWidth, new Set(Array.from(ol.children).map((n) => Math.round(n.getBoundingClientRect().left))).size]; })()")
            two = r[0] >= 1040
            seen.add(two)
            self.assertEqual(r[1], 2 if two else 1, (w, hh, term, r))
            if two:
                self.open("spaceship_movement", "v_ifcs_toggle_esp")
                o = p.js("(() => { const n = document.querySelector('.rig .act__list .ar.rr--sel'), ol = n.parentNode;"
                         " return [n.getBoundingClientRect().width, ol.getBoundingClientRect().width]; })()")
                self.assertGreater(o[0], o[1] - 2, (w, hh, term, o))
                self.close_open()
        self.assertEqual(seen, {True, False})
        self.entry("ship")

    def test_the_rail_bars_are_the_bound_share(self):
        def fill(n):
            v = math.floor((n["bound"] / n["listed"] if n["listed"] else 0) * 1000 + 0.5) / 10
            return "%g%%" % v
        bars = dict(self.page.js("Array.from(document.querySelectorAll('.rig .rail__b[data-entry]')).map((b) => [b.dataset.entry,"
                                 " b.querySelector('.rail__bar') ? b.querySelector('.rail__bar').style.getPropertyValue('--fill') : null])"))
        self.assertEqual(bars["ship"], fill(LIST["_meta"]["counts"]["scopes"]["ship"]))
        self.assertIsNone(bars["off"])
        for g in LIST["groups"]:
            if g["scope"] != "off" and g["actions"]:
                self.assertEqual(bars["g:" + g["id"]], fill(g["counts"]), g["id"])
        self.assertGreater(len({v for v in bars.values() if v}), 2)

    def test_a_group_heading_says_its_modes(self):
        names = {m["id"]: m["name"] for m in RIG["modes"]}
        for gid, want in (("spaceship_movement", "Live in every operator mode"), ("spaceship_hud", "Operator modes not known"),
                          ("stopwatch", "Operator modes not recorded"),
                          ("spaceship_targeting", "Live in %s · not known: %s, %s" % (names["combat"], names["missile"], names["scan"]))):
            self.entry("g:" + gid)
            self.assertEqual(self.page.js("document.querySelector('.rig .act__list .ar__sec-m').textContent"), want, gid)
        self.entry("ship")

    def test_the_typed_text_is_kept_across_the_switch(self):
        p = self.page
        self.list("controls")
        self.query("esp")
        self.list("actions")
        self.assertEqual((self.state()["q"], p.js("document.querySelector('.rig .find__in').value")), ("esp", "esp"))
        self.assertEqual(self.shown(), {(g["id"], a["id"]) for g, a in act_matches(LIST, "esp")})
        self.list("controls")
        self.assertEqual((self.state()["q"], p.js("document.querySelector('.rig .find__in').value")), ("esp", "esp"))
        self.list("actions")
        self.query("")

    def test_a_message_leaves_the_list_as_it_is(self):
        """Nothing on the tick or on a message: a message from the service (a new quantum target, so
        the live side moves on) changes nothing in Find."""
        p = self.page
        self.open("spaceship_movement", "v_ifcs_toggle_esp")
        p.js("window.__findMut = 0; window.__findObs = new MutationObserver((l) => { window.__findMut += l.length; });"
             "window.__findObs.observe(document.querySelector('.rig .find'), {subtree: true, childList: true, attributes: true, characterData: true});")
        auto = p.js("fetch('/api/state').then((r) => r.json()).then((s) => s.board.view.auto)")
        line = next(ln for ln in lib.sample_bytes("run_a.log").split(b"\n") if b"Player Selected Quantum Target" in ln and b"LOC_RR_S4_L2" in ln)
        line = b"<" + T.iso_ms(time.time()).encode("ascii") + line[line.index(b">"):] + b"\n"
        self.scene.inst.write_log(line, mode="ab")
        self.assertTrue(p.wait("fetch('/api/state').then((r) => r.json()).then((s) => s.board.view.auto !== %s)" % json.dumps(auto), 20),
                        "the live side did not move on")
        time.sleep(1.5)                                       # the message drawn, and a tick
        self.assertEqual(p.js("window.__findObs.disconnect(), window.__findMut"), 0)
        self.close_open()

    def test_the_floor_check_reads_half_a_pixel_as_rounding(self):
        """test_page_browser's SMALL_TYPE: a box 19.5 px wide with 18 px type is not type drawn at
        17.5 px (offsetWidth is the width rounded; the counts had a min-width to get past it); a box
        drawn at 90 % still is."""
        p = self.page
        p.js("(() => { const a = document.createElement('span'); a.id = 'floor-a'; a.textContent = '12';"
             " a.style.cssText = 'position: fixed; left: 0; top: 0; display: inline-block; width: 19.5px; height: 18px; font-size: 18px;"
             " line-height: 1; white-space: nowrap;';"
             " const b = document.createElement('span'); b.id = 'floor-b'; b.textContent = '34';"
             " b.style.cssText = 'position: fixed; left: 0; top: 40px; display: inline-block; width: 100px; height: 18px; font-size: 18px;"
             " line-height: 1; transform: scale(.9); transform-origin: 0 0;';"
             " document.body.append(a, b); })()")
        try:
            box = p.js("(() => { const a = document.getElementById('floor-a'); return [a.getBoundingClientRect().width, a.offsetWidth, a.offsetHeight]; })()")
            self.assertEqual((box[0], abs(box[0] - box[1]) == 0.5, box[1] >= box[2]), (19.5, True, True), box)   # read by its width, rounded
            out = p.js(T.SMALL_TYPE)
        finally:
            p.js("document.getElementById('floor-a').remove(); document.getElementById('floor-b').remove()")
        self.assertFalse([x for x in out if x.endswith(": 12")], out)
        self.assertTrue([x for x in out if x.endswith(": 34")], out)

    def test_with_the_list_missing_the_pane_and_controls_as_before(self):
        """A page whose list cannot be fetched (the file gone): one retry, then the plain pane with
        Try again; the Controls list is the rig's, with no bridge."""
        target = self.scene.inst.data / "rig" / "actions.json"
        saved = target.read_bytes()
        target.unlink()
        count = ("window.__acts = []; window.__actCalls = 0; (() => { const f = window.fetch; window.fetch = function (u) { const r = f.apply(this, arguments);"
                 " if (String(u).endsWith('/rig/actions.json')) { window.__actCalls += 1; r.then((x) => window.__acts.push(x.status), () => window.__acts.push(0)); }"
                 " return r; }; })();")
        page = self.edge.new_page(self.scene.url, before=(count,))
        try:
            self.assertTrue(page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20))
            page.click("#sw-rig")
            self.assertTrue(page.wait("window.scdash.rig() !== null", 20))
            page.click('.rig .tab[data-page="find"]')
            self.assertTrue(page.wait("window.scdash.rig().state.page === 'find'", 5))
            time.sleep(T.SETTLE)
            # Find drawn on Controls with nothing typed: the list is not wanted yet (§8)
            self.assertEqual(page.js("window.__actCalls"), 0, "fetched before it was wanted")
            page.click('.rig .seg__b[data-list="actions"]')
            self.assertTrue(page.wait("!!document.querySelector('.rig .act__pane.rig__fail')", 10))
            self.assertEqual(page.js("window.__acts"), [404, 404])     # the first fetch and its one retry
            self.assertIn("could not be read", page.js("document.querySelector('.rig .act__pane').textContent"))
            self.assertTrue(page.js("!!document.querySelector('.rig .act__pane .pbtn')"))
            time.sleep(T.SETTLE)
            page.click('.rig .seg__b[data-list="controls"]')
            self.assertTrue(page.wait("window.scdash.rig().state.list === 'controls'", 5))
            self.assertEqual(page.js("document.querySelectorAll('.rig .find .rr').length"), len(RIG["rows"]))
            page.js("(() => { const i = document.querySelector('.rig .find__in'); i.value = 'esp'; i.dispatchEvent(new Event('input')); })()")
            time.sleep(0.2)
            self.assertFalse(page.js("!!document.querySelector('.rig .ar__bridge')"))
            self.assertIn("Nothing on the rig matches", page.js("document.querySelector('.rig .find__list').textContent"))
            # the list back, Try again fetches it
            target.write_bytes(saved)
            page.js("(() => { const i = document.querySelector('.rig .find__in'); i.value = ''; i.dispatchEvent(new Event('input')); })()")
            time.sleep(T.SETTLE)
            page.click('.rig .seg__b[data-list="actions"]')
            time.sleep(T.SETTLE)
            page.click(".rig .act__pane .pbtn")
            self.assertTrue(page.wait("!!document.querySelector('.rig .act__list .ar')", 10))
        finally:
            if not target.exists():
                target.write_bytes(saved)
            page.close()
            self.edge.browser.call("Target.closeTarget", {"targetId": page.target_id})


# ---- the Actions list in a frame drawn smaller or larger (design/settings/SETTINGS.md, stage S2;
# the review T076, F2, whose probe p3_rail.py these steps are)

# Where box b is in box a, in the frame's own lengths: [b's top below a's top, b's bottom above a's
# bottom] (negative: out of sight).
ACT_INSIDE = ("(() => { const a = document.querySelector(%s).getBoundingClientRect(), b = document.querySelector(%s).getBoundingClientRect(),"
              " s = document.getElementById('stage'), k = s.getBoundingClientRect().width / s.offsetWidth;"
              " return [(b.top - a.top) / k, (a.bottom - b.bottom) / k]; })()")


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
class ActionsInAFrame(unittest.TestCase):
    """The rail of the game's groups and an opened action's row, in frames drawn smaller and larger:
    each scroll into sight divides what it measured on the screen by drawnScale() (drawRail and
    actClick), so the result is the one at full size. A rail of 97 groups (40 more in a ship, 16 more
    on the gamepad) and a ship group of 67 actions, so both scroll. Checked: the fold line clicked
    with the rail at its end stays in sight with the first group it showed; an entry half out of sight
    at the rail's foot, clicked, is brought just into sight; a row half out of sight at the list's
    foot, opened, likewise (its bottom on the list's: a scroll by the screen's difference alone falls
    short in a frame drawn smaller and goes too far in one drawn larger)."""

    @classmethod
    def setUpClass(cls):
        big = copy.deepcopy(act_load())
        at_ = next(i for i, g in enumerate(big["groups"]) if g["scope"] != "ship")
        for i in range(40):
            g = copy.deepcopy(GROUPS["spaceship_hud"])
            g.update(id="zz_ship_%02d" % i, name="Ship Group %02d" % i)
            big["groups"].insert(at_, g)
        for i in range(16):
            g = copy.deepcopy(GROUPS["player_emotes"])
            g.update(id="zz_off_%02d" % i, name="Gamepad Group %02d" % i)
            big["groups"].append(g)
        cls.scene = ActScene(big).start()
        cls.edge = None
        try:
            cls.edge = T.Edge(T.find_edge())
            cls.page = cls.edge.new_page(cls.scene.url)
            p = cls.page
            if not p.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
                raise AssertionError("the page drew nothing")
            p.click("#sw-rig")
            if not p.wait("window.scdash.rig() !== null", 20):
                raise AssertionError("the reference did not load")
            time.sleep(T.SETTLE)
            p.click('.rig .tab[data-page="find"]')
            if not p.wait("window.scdash.rig().state.page === 'find'", 5):
                raise AssertionError("Find did not open")
            time.sleep(T.SETTLE)
            p.click('.rig .seg__b[data-list="actions"]')
            if not p.wait("!!document.querySelector('.rig .act__list')", 15):
                raise AssertionError("the Actions list did not open")
            time.sleep(T.SETTLE)
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "page", None):
                cls.page.close()
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    def tearDown(self):
        self.orient("auto")
        self.page.size(1920, 1080)
        time.sleep(T.SETTLE)

    def orient(self, word):
        path = self.scene.inst.data / "config.json"
        conf = json.loads(path.read_text(encoding="utf-8"))           # its `live` and `terminal` kept
        conf["page"] = {"orientation": word}
        tmp = path.with_name("config.json.edit")
        tmp.write_text(json.dumps(conf), encoding="utf-8")
        os.replace(tmp, path)
        self.assertTrue(self.page.wait("document.documentElement.dataset.orient === %s" % json.dumps(word), 15), word)
        time.sleep(0.3)

    def state(self):
        return self.page.js("window.scdash.rig().state")

    def press(self, x, y):
        for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
            self.page.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left",
                                                        "buttons": 1 if kind == "mousePressed" else 0, "clickCount": 1})

    def inside(self, outer, inner):
        return self.page.js(ACT_INSIDE % (json.dumps(outer), json.dumps(inner)))

    def test_the_rail_and_an_opened_row_come_into_sight_as_at_full_size(self):
        p = self.page
        for word, w, h in (("portrait", 1920, 1080), ("landscape", 2160, 3840), ("portrait", 3840, 2000)):
            where = "%s %dx%d" % (word, w, h)
            self.orient(word)
            p.size(w, h)
            time.sleep(0.6)
            f = p.js(T.FRAME)
            k = f["w"] / f["lw"]
            self.assertGreater(abs(k - 1), 0.03, "drawn smaller or larger: " + where)
            p.js("document.querySelector('.rig .rail').scrollTop = 0")
            if self.state()["fold"]:                 # part 3 folded, as the list opens
                p.js("document.querySelector('.rig .rail__more').scrollIntoView({block: 'nearest'})")
                time.sleep(0.2)
                p.click(".rig .rail__more")
                self.assertTrue(p.wait("window.scdash.rig().state.fold === false", 5))
                time.sleep(T.SETTLE)
                p.js("document.querySelector('.rig .rail').scrollTop = 0")
            if self.state()["grp"] != "ship":
                p.click('.rig .rail__b[data-entry="ship"]')
                time.sleep(T.SETTLE)
            self.assertGreater(p.js("(() => { const r = document.querySelector('.rig .rail'); return r.scrollHeight - r.clientHeight; })()"),
                               600, "the rail scrolls: " + where)
            # 1: the rail at its end, the fold line clicked: the line and the first group it showed in sight
            p.js("(() => { const r = document.querySelector('.rig .rail'); r.scrollTop = r.scrollHeight; })()")
            time.sleep(0.2)
            p.click(".rig .rail__more")
            self.assertTrue(p.wait("window.scdash.rig().state.fold === true", 5))
            time.sleep(T.SETTLE)
            for sel in (".rig .rail__more", '.rig .rail__b[data-entry="g:player"]'):
                top, bottom = self.inside(".rig .rail", sel)
                self.assertGreaterEqual(top, -1, "%s's top in sight: %s" % (sel, where))
                self.assertGreaterEqual(bottom, -1, "%s's bottom in sight: %s" % (sel, where))
            # 2: an entry half out of sight at the rail's foot, clicked on its visible half: just in sight
            entry = '.rig .rail__b[data-entry="g:zz_off_07"]'
            p.js("(() => { const r = document.querySelector('.rig .rail'), e = document.querySelector(%s);"
                 " const er = e.getBoundingClientRect(), rr = r.getBoundingClientRect();"
                 " r.scrollTop += ((er.top + er.height / 2) - rr.bottom) / %r; })()" % (json.dumps(entry), k))
            time.sleep(0.2)
            self.assertLess(self.inside(".rig .rail", entry)[1], -5, "half out of sight first: " + where)
            x, y = p.js("(() => { const e = document.querySelector(%s).getBoundingClientRect(),"
                        " r = document.querySelector('.rig .rail').getBoundingClientRect(); return [e.x + e.width / 2, (e.top + r.bottom) / 2 - 1]; })()"
                        % json.dumps(entry))
            self.press(x, y)
            self.assertTrue(p.wait("window.scdash.rig().state.grp === 'g:zz_off_07'", 5), where)
            time.sleep(T.SETTLE)
            top, bottom = self.inside(".rig .rail", entry)
            self.assertAlmostEqual(bottom, 0, delta=1, msg="the entry's foot on the rail's: %s (%s, %s)" % (where, top, bottom))
            # 3: a row half out of sight at the list's foot, opened: just in sight
            p.js("document.querySelector('.rig .rail').scrollTop = 0")
            p.click('.rig .rail__b[data-entry="ship"]')
            self.assertTrue(p.wait("window.scdash.rig().state.grp === 'ship'", 5))
            time.sleep(T.SETTLE)
            p.js("(() => { const all = document.querySelectorAll('.rig .act__list .ar'), e = all[Math.min(all.length - 1, 30)]; e.id = 't042row';"
                 " const sc = e.closest('.rows__scroll'), er = e.getBoundingClientRect(), rr = sc.getBoundingClientRect();"
                 " sc.scrollTop += ((er.top + er.height / 2) - rr.bottom) / %r; })()" % k)
            time.sleep(0.2)
            key = p.js("document.getElementById('t042row').dataset.act")
            row = '.rig .ar[data-act="%s"]' % key
            self.assertLess(self.row_gap(row)[1], -5, "half out of sight first: " + where)
            x, y = p.js("(() => { const e = document.querySelector('#t042row .rr__n').getBoundingClientRect(),"
                        " sc = document.getElementById('t042row').closest('.rows__scroll').getBoundingClientRect();"
                        " return [e.x + e.width / 2, Math.min(e.top + e.height / 2, sc.bottom - 2)]; })()")
            self.press(x, y)
            self.assertTrue(p.wait("!!document.querySelector('.rig .ar.rr--sel')", 5), where)
            time.sleep(T.SETTLE)
            top, bottom = self.row_gap('.rig .ar.rr--sel')
            self.assertGreaterEqual(top, -1, "the opened row's top in sight: %s (%s, %s)" % (where, top, bottom))
            self.assertAlmostEqual(bottom, 0, delta=1, msg="its foot on the list's: %s (%s, %s)" % (where, top, bottom))
            p.js("document.querySelector('.rig .ar.rr--sel').click()")
            time.sleep(T.SETTLE)

    def row_gap(self, row):
        """ACT_INSIDE of a row in its own scrolling list."""
        return self.page.js("(() => { const e = document.querySelector(%s), sc = e.closest('.rows__scroll'),"
                            " a = sc.getBoundingClientRect(), b = e.getBoundingClientRect(), s = document.getElementById('stage'),"
                            " k = s.getBoundingClientRect().width / s.offsetWidth; return [(b.top - a.top) / k, (a.bottom - b.bottom) / k]; })()"
                            % json.dumps(row))


if __name__ == "__main__":
    unittest.main()
