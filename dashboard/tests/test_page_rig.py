"""The rig reference section of the page, in headless Edge over the DevTools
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
- The diagram is its PNG as a CSS mask over a box in the text color (the base color):
  the box has the art's size, its image is answered 200, and it is lit
  exactly where the image is; a masked box with nothing to draw paints nothing.

Skipped when Edge is not installed (set SCDASH_EDGE)."""
import json
import math
import re
import subprocess
import sys
import time
import unittest

import browser_gate
import scdash_testlib as lib
import test_page_browser as T

RIG = json.loads((lib.DASHBOARD / "web" / "rig" / "rig.json").read_text(encoding="utf-8"))
ROWS = {r["id"]: r for r in RIG["rows"]}
FILTERS = ("all", "flight", "mining", "salvage")
SHAPES = ((1920, 1080, "on"), (1920, 1080, "off"), (1080, 1920, "on"), (1080, 1920, "off"))
SMALL_TABS = ((1280, 720, "on"), (1280, 720, "off"), (820, 1000, "on"), (820, 1000, "off"))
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
# the statuses a row draws a mark for (app.js RIG_MARKS): Trial alone since T221 (the user, 2026-12-03:
# the Flown and Unverified marks went; rig.json keeps every status)
MARKED = ("trial",)


def job_status(row, f):
    """The status of the job a row shows under a filter (the schema's reading rule): a variant's own
    when the first live mode it acts in is that variant's, else the row's."""
    if f != "all" and not row.get("unbound"):
        first = next((m for m in RIG["live_modes"][f] if row["modes"][m] in ("primary", "variant")), None)
        if first and row["modes"][first] == "variant":
            v = next((x for x in row.get("variants", []) if x["mode"] == first), None)
            if v is not None:
                return v.get("status")
    return row.get("status")


# Installed before the page's script: every fetch() the page makes, by its address (T142: Resource
# Timing listed no entry for a fetch whose body is never read, so a fetch of rig.json at load passed).
FETCHES = r"""
(() => {
  const real = window.fetch, seen = window.__fetches = [];
  window.fetch = function (input, init) { seen.push(String(input && input.url ? input.url : input)); return real.apply(this, arguments); };
})();
"""

# ---- what each row says under a filter: app.js's rigJob, rigWhere, rigDashes
# and rigMark written again from RIG.md's reading rule, so the page cannot show another row's words, a
# stale variant or a wrong mark without a test failing. No wording is pinned: it is the generator's.
MODE_NAME = {m["id"]: m["name"] for m in RIG["modes"]}
FILTER_LABEL = {"all": "All", "flight": "Flight", "mining": "Mining", "salvage": "Salvage"}
MARKS = MARKED                                   # app.js RIG_MARKS: any other status draws no mark
ARROW = {"up": "↑", "down": "↓", "left": "←", "right": "→"}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def where_text(s):
    """rigWhere: "Right hat up" -> "Right hat ↑" (never in a place that names two, with a slash)."""
    return s if "/" in s else re.sub(r" (up|down|left|right)$", lambda m: " " + ARROW[m.group(1).lower()], s, flags=re.I)


def label_text(s):
    """rigDashes: the badge's ranges with an en dash."""
    return re.sub(r"(\d)-(\d)", "\\1\u2013\\2", s)


def mark_of(status, when):
    """rigMark of an unopened row's line: (status, the date beside it or None), or None for no mark."""
    if status not in MARKS:
        return None
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", when or "")
    return [status, "%s %d" % (MONTHS[int(m.group(2)) - 1], int(m.group(3))) if m else None]


def job(row, f):
    """rigJob: what a row shows under a filter: kind, text, status, when, tag and the lines under it."""
    def line(tag, text, status=None, when=None, off=None):
        return {"tag": tag, "text": text, "off": off, "mark": mark_of(status, when)}
    o = {"kind": "all", "text": row["text"], "status": row.get("status"), "when": row.get("status_when"), "tag": None, "subs": []}
    if row.get("unbound"):
        o["kind"] = "unbound"
        return o
    st, variants = row["modes"], row.get("variants", [])
    acts = lambda s: s in ("primary", "variant")                                   # noqa: E731
    home = st.get("combat") == "primary"
    if f == "all":
        prim = [m["id"] for m in RIG["modes"] if st.get(m["id"]) == "primary"]
        if not home and prim:
            o["tag"] = ", ".join(MODE_NAME[m] for m in prim)
        o["subs"] = [line(MODE_NAME.get(v["mode"], v["mode"]), v["text"], v.get("status"), v.get("status_when")) for v in variants]
        return o
    live = [m for m in RIG["live_modes"][f] if m in MODE_NAME]
    first = next((m for m in live if acts(st.get(m))), None)
    if first:
        v = next((x for x in variants if x["mode"] == first), None) if st[first] == "variant" else None
        if v:
            o.update(kind="change", text=v["text"], status=v.get("status"), when=v.get("status_when"))
        else:
            o["kind"] = "keep" if home or f == "flight" else "own"
        if first != live[0]:
            o["tag"] = MODE_NAME[first]
        o["subs"] = [line(MODE_NAME[x["mode"]], x["text"], x.get("status"), x.get("status_when"))
                     for x in variants if x["mode"] != first and x["mode"] in live]
    elif any(st.get(m) == "unknown" for m in live):
        o["kind"] = "keep"                                                          # app.js RIG_UNKNOWN "keep"
    else:
        o["kind"] = "none"
        a = [m["id"] for m in RIG["modes"] if acts(st.get(m["id"]))]
        if not home and a:
            o["tag"] = ", ".join(MODE_NAME[m] for m in a) + (" only" if len(a) == 1 else "")
    if o["kind"] != "none":
        for j in row.get("jobs", []):
            if live and all(j["modes"].get(m) == "none" for m in live):
                o["subs"].append(line(j["press"], j["text"], off="not in %s mode" % FILTER_LABEL[f].lower()))
    return o


def row_as_drawn(row, f):
    """What an unopened row on its part's page draws under a filter (rigRow with `line`): under Mining
    or Salvage a row that does nothing there is one line, its job whole in its title, with neither its
    place nor its mode's name."""
    o = job(row, f)
    short = o["kind"] == "none" and f in ("mining", "salvage")
    return {"k": row["id"], "n": label_text(row["label"]), "f": o["text"], "title": o["text"] if short else "",
            "tag": None if short else o["tag"], "hint": where_text(row["where"]) if row["where"] and not short else None,
            "line": short, "mark": mark_of(o["status"], o["when"]), "subs": o["subs"]}


# Every row of the page shown, as drawn: the badge, the job, its title, the tag, the place, one line or
# not, the mark (its status and the date beside it), and each line under it with its own mark.
ROWS_DRAWN = r"""
Array.from(document.querySelectorAll('.rig .rig__body .rr')).map((li) => {
  const q = (s) => li.querySelector(s), t = (n) => (n ? n.textContent : null);
  const mark = (n) => [Array.from(n.classList).find((c) => /^rmk--/.test(c) && c !== 'rmk--bare').slice(5), t(n.querySelector('.rmk__when'))];
  const out = { k: li.dataset.key, n: t(q('.rr__n')), f: t(q('.rr__l .rr__f')), title: q('.rr__l .rr__f').title,
                tag: t(q('.rr__l .rr__tag')), hint: t(q('.rr__l .rr__h')), line: li.classList.contains('rr--line'), mark: null, subs: [] };
  let cur = out;
  for (const c of li.children) {
    if (c.matches('.rr__v')) { cur = { tag: t(c.querySelector('.rr__t')), text: t(c.querySelector('.rr__vt')), off: t(c.querySelector('.rr__off')), mark: null }; out.subs.push(cur); }
    else if (c.matches('.rmk')) cur.mark = mark(c);
  }
  return out;
})
"""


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


# ------------------------------------------------- the base color: the diagram as a mask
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
@browser_gate.real_browser
class RigInTheBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = T.Scene("run_a.log", until=UNTIL_MINING, plan=T.RUN_A_PLAN, terminal=True).start()
        cls.edge = None
        try:
            cls.edge = T.Edge(T.find_edge())
            cls.page = cls.edge.new_page(cls.scene.url, before=(FETCHES,))
            if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
                raise AssertionError("the page drew nothing")
            if not cls.page.wait("document.getElementById('view-host').className === 'v v--mining'", 15):
                raise AssertionError("not the Mining view: %s" % cls.page.js("document.getElementById('view-host').className"))
            time.sleep(T.SETTLE)
            cls.before = cls.page.js("performance.getEntriesByType('resource').map((e) => e.name)")
            cls.fetched_before = cls.page.js("window.__fetches.slice()")
            cls.page.click("#sw-rig")
            if not cls.page.wait("window.scdash.rig() !== null", 20):
                raise AssertionError("the reference did not load: %s" % cls.page.js("(document.querySelector('.rig') || {}).textContent"))
            # the first page's image is fetched after rig() answers, when its page is drawn: read the
            # list once it is in, and a moment more for anything that should not be there (review
            # T064, round 2: read at once, the image was not in it yet when the service was slow)
            cls.page.wait("performance.getEntriesByType('resource').some((e) => e.name.endsWith('/rig/grip_front.png'))", 10)
            time.sleep(T.SETTLE)
            cls.after = cls.page.js("performance.getEntriesByType('resource').map((e) => e.name)")
            cls.fetched_after = cls.page.js("window.__fetches.slice()")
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
        self.assertEqual([u for u in self.fetched_before if "/rig/" in u], [], "a fetch under /rig/ before the reference was opened")
        self.assertEqual([u for u in self.fetched_after if "/rig/" in u], ["/rig/rig.json"], "rig.json once, when opened")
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

    def test_every_row_on_its_page_says_what_the_reading_rule_gives(self):
        """For every row of rig.json on its part's page, under each filter, the
        badge, the job (and its title), the mode's name beside it, the place, one line or not, the
        mark with its date, and every line under it with its mark, as `row_as_drawn` gives them."""
        p = self.page
        self.go("find")
        wrong = []
        for f in FILTERS:
            self.mode(f)
            for v in RIG["views"]:
                p.js("document.querySelector('.rig .tab[data-page=%s]').click()" % json.dumps(v["id"]))
                self.assertTrue(p.wait("window.scdash.rig().state.page === %s && window.scdash.rig().state.sel === null"
                                       % json.dumps(v["id"]), 5), v["id"])
                got = {r["k"]: r for r in p.js(ROWS_DRAWN)}
                self.assertEqual(sorted(got), sorted(v["rows"]), (f, v["id"]))
                for rid in v["rows"]:
                    want = row_as_drawn(ROWS[rid], f)
                    if got[rid] != want:
                        wrong.append("%s %s: drawn %r, the rule gives %r" % (f, rid, got[rid], want))
        self.assertEqual(wrong[:6], [], "%d rows differ" % len(wrong))
        # the rule is not idle: each part of it shows somewhere (a tap or hold half that does nothing
        # under a filter, "not in ... mode", has no case in the rig.json of 2026-12-01)
        drawn = [row_as_drawn(r, f) for r in ROWS.values() for f in FILTERS]
        for what, n in (("one line", sum(d["line"] for d in drawn)), ("a tag", sum(bool(d["tag"]) for d in drawn)),
                        ("a line under it", sum(bool(d["subs"]) for d in drawn)),
                        ("an arrow", sum(bool(d["hint"]) and d["hint"][-1] in "↑↓←→" for d in drawn)),
                        ("a range", sum("–" in d["n"] for d in drawn))):
            self.assertGreater(n, 0, what)
        # T221: no mark carries a date (a flight report's date went with the Flown mark)
        self.assertEqual([d["mark"] for d in drawn if d["mark"] and d["mark"][1]], [])
        self.assertTrue(any(d["mark"] for d in drawn), "the Trial mark is drawn somewhere")

    def test_each_row_carries_the_mark_of_the_job_it_shows(self):
        """Under each filter, every row in Find draws the mark of the job it shows, right after its words
        (a trial binding), and none for any other status (T142: the review's mutation `rig-mark-dropped`,
        a trial mark left out, was caught by no test). Since T221 flown and unverified draw nothing (the
        user's choice, 2026-12-03), though rig.json still has rows of both."""
        self.go("find")
        self.find_query("")
        seen = set()
        for f in FILTERS:
            self.mode(f)
            got = dict(self.page.js("Array.from(document.querySelectorAll('.rig .find .rr')).map((n) => { const l = n.querySelector(':scope > .rr__l');"
                                    " const m = l && l.nextElementSibling; return [n.dataset.key, m && m.classList.contains('rmk')"
                                    " ? Array.from(m.classList).filter((c) => c.startsWith('rmk--') && c !== 'rmk--bare').map((c) => c.slice(5))[0] : null]; })"))
            self.assertEqual(sorted(got), sorted(ROWS), f)
            wrong = []
            for rid, row in ROWS.items():
                want = job_status(row, f)
                want = want if want in MARKED else None
                seen.add(want)
                if got[rid] != want:
                    wrong.append("%s: %s, drawn %s" % (rid, want, got[rid]))
            self.assertEqual(wrong, [], f)
        self.assertIn("trial", seen, "the Trial mark is drawn somewhere: %s" % seen)
        statuses = {job_status(row, f) for row in ROWS.values() for f in FILTERS}
        self.assertTrue({"flown", "unverified"} <= statuses, "rows the data marks flown and unverified, drawn with no mark")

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
        of its buttons) is measured on every page under every filter, in the four shapes, the
        2560x1300 tab and the small tabs (1280x720, 820x1000; the 1280 tab with the
        terminal off is laid out as with it on): no two may intersect (neighboring tabs and buttons
        share a 1 px border) and none may leave the section."""
        p = self.page
        problems = []
        pages = [v["id"] for v in RIG["views"]] + ["find"]
        for w, h, term in SHAPES + ((2560, 1300, "off"), (2560, 1300, "on")) + SMALL_TABS:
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
        """Nothing moves while nothing is done; an alert that takes height draws the diagram smaller,
        and its going draws it as before (the layout kept for that room). The keypad: drawn at 2x
        beside its rows, it has room above its floor to shrink into (a diagram that would
        go under its floor is not drawn smaller, the section scrolls instead)."""
        p = self.page
        self.go("keypad")
        time.sleep(0.6)                                       # the page's own first fit, after it is drawn
        p.js("window.__rigMut = 0; window.__rigObs = new MutationObserver((l) => { window.__rigMut += l.length; });"
             "window.__rigObs.observe(document.querySelector('.rig'), {subtree: true, childList: true, attributes: true, characterData: true});")
        time.sleep(3.2)                                       # three ticks, and any message the service sends
        self.assertEqual(p.js("window.__rigObs.disconnect(), window.__rigMut"), 0)
        before = float(p.js("document.querySelector('.rig .dg__art').dataset.scale"))
        p.js("(() => { const d = document.createElement('div'); d.id = 'probe-alert'; d.className = 'alert alert--bad';"
             " d.textContent = 'probe'; document.getElementById('alerts').appendChild(d); d.style.height = '320px'; })()")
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


    # the base color: the diagram is a masked box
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


# ---- the rig reference in a frame drawn smaller (stage S2)

@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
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


# ---- the layout pass (with the lead's three decisions of 2026-12-01):
# the floor, the arrangements, the rows in sight and the one-line rows, with the ship band shown
APP_JS = (lib.DASHBOARD / "web" / "app.js").read_text(encoding="utf-8")


def app_const(name):
    return float(re.search(r"const %s = ([\d.]+);" % name, APP_JS).group(1))


GAP = {"round": app_const("RIG_DISC_GAP"), "box": app_const("RIG_BOX_GAP"), "unbound": app_const("RIG_UNBOUND_GAP")}
GAP_LEAST = app_const("RIG_DISC_GAP_LEAST")
DISC_MIN, BOX_MIN, ART_MIN = app_const("RIG_DISC_MIN"), app_const("RIG_BOX_MIN"), app_const("RIG_ART_MIN")
FITTED_FILTERS = ("flight", "mining", "salvage")


def mark_size(d, s):
    """A number's mark at scale s at its largest drawn size (app.js rigMarkSize, `upper`)."""
    side = lambda v, least: max(least, v * s + 2.5)                                 # noqa: E731
    if d.get("box"):
        return side(d["w"], BOX_MIN), side(d["h"], BOX_MIN)
    w = side(max(d["w"], d["h"]), DISC_MIN)
    return w, w


def gap_at(a, b, s):
    (aw, ah), (bw, bh) = mark_size(a, s), mark_size(b, s)
    if a.get("box") or b.get("box"):
        return max(abs(a["x"] - b["x"]) * s - (aw + bw) / 2, abs(a["y"] - b["y"]) * s - (ah + bh) / 2)
    return math.hypot(a["x"] - b["x"], a["y"] - b["y"]) * s - aw / 2 - bw / 2


def apart(a, b, need):
    """The smallest scale at which two marks keep `need` px apart (the gap only grows with the scale)."""
    lo, hi = 0.05, 8.0
    if gap_at(a, b, hi) < need:
        return hi
    for _ in range(40):
        m = (lo + hi) / 2
        lo, hi = (lo, m) if gap_at(a, b, m) >= need else (m, hi)
    return hi


def page_floors(view):
    """With the lead's Q-A and Q-B: (floor, least) of a view from its numbers alone."""
    marks = [(d, not ROWS[rid].get("unbound")) for rid in view["rows"] for d in ROWS[rid]["discs"] if d.get("n") is not None]
    floor = least = ART_MIN
    for i, (a, bound_a) in enumerate(marks):
        for b, bound_b in marks[i + 1:]:
            both, box = bound_a and bound_b, a.get("box") or b.get("box")
            floor = max(floor, apart(a, b, (GAP["box"] if box else GAP["round"]) if both else GAP["unbound"]))
            least = max(least, apart(a, b, (GAP["box"] if box else GAP_LEAST) if both else GAP["unbound"]))
    return floor, least
STACKED_SIDE_ON = {"grip_side", "base", "levers", "right_module", "left_module"}   # the user's Q1 yes: five above their rows

# The page shown, as laid out: its arrangement and whether its floor gave way (the section's state),
# its scale and floors, its rows out of sight (in px, and the rows wholly in its list's sight, of
# rows_n, in the list's sight and the section's: on a scrolled section, at its scroll position), and every pair of the numbers drawn over the diagram:
# their kind (both bound and round, one a box, one unbound) and their gap in layout px (between two
# discs along their centers' line, else between their boxes: the larger axis's gap; negative: overlap).
LAYOUT = r"""
(() => {
  const s = window.scdash.rig(), st = s.state, pg = s.pages.find((x) => x.id === st.page);
  const art = document.querySelector('.rig .dg__art'), sc = document.querySelector('.rig .rows__scroll');
  const rig = document.querySelector('.rig'), fig = document.querySelector('.rig .dg'), rows = sc.querySelectorAll('.rr'), last = rows[rows.length - 1];
  const z = parseFloat(getComputedStyle(document.documentElement).zoom) || 1;
  const dn = Array.from(document.querySelectorAll('.rig .dn:not(.dn--axis)')).map((n) => ({ n: n.textContent.trim(),
               r: n.getBoundingClientRect(), box: n.classList.contains('dn--box'), off: n.classList.contains('dn--off') }));
  const pairs = [];
  for (let i = 0; i < dn.length; i++) for (let j = i + 1; j < dn.length; j++) {
    const a = dn[i], b = dn[j], A = a.r, B = b.r;
    const gap = a.box || b.box
      ? Math.max(Math.max(A.left, B.left) - Math.min(A.right, B.right), Math.max(A.top, B.top) - Math.min(A.bottom, B.bottom))
      : Math.hypot(A.left + A.width / 2 - B.left - B.width / 2, A.top + A.height / 2 - B.top - B.height / 2) - A.width / 2 - B.width / 2;
    pairs.push([a.n + '/' + b.n, a.off || b.off ? 'unbound' : a.box || b.box ? 'box' : 'round', gap / z]);
  }
  const sb = Math.min(sc.getBoundingClientRect().bottom, rig.getBoundingClientRect().bottom) + 1;
  return { page: st.page, arr: st.arr, gave: st.gave, scale: +art.dataset.scale, floor: pg.floor, least: pg.least,
           rows_over: sc.scrollHeight - sc.clientHeight, scroll: document.querySelector('.rig').classList.contains('rig--scroll'),
           in_sight: Array.from(rows).filter((r) => r.getBoundingClientRect().bottom <= sb).length, rows_n: rows.length,
           hints_cut: Array.from(sc.querySelectorAll('.rr__h')).filter((n) => n.scrollWidth > n.clientWidth + 1).length,
           oy: getComputedStyle(rig).overflowY, sh: rig.scrollHeight, rig_h: rig.clientHeight, fig_h: fig.offsetHeight,
           dg_bottom: (fig.getBoundingClientRect().bottom - rig.getBoundingClientRect().top) / z + rig.scrollTop,
           last_bottom: (last.getBoundingClientRect().bottom - rig.getBoundingClientRect().top) / z + rig.scrollTop,
           cols: getComputedStyle(sc.querySelector('.rr-list')).columnCount, pairs: pairs };
})()
"""
# The page shown beside its rows: the rows column's width as laid out, and for each width the page
# may give it (its own plus RIG_ROWS_GROW, down to RIG_ROWS_MIN, by 20 px) the rows wholly in sight
# under the filter drawn, or null where the column does not take it or the diagram falls under
# p.least (fit()'s scale, written again; `%s`: the view's art size). The layout is put back after.
TRY_WIDTHS = r"""
(() => {
  const wrap = document.querySelector('.rig .rig__body'), pane = wrap.querySelector(':scope > .rows'), sc = pane.querySelector('.rows__scroll');
  const stage = wrap.querySelector('.dg__stage'), s0 = window.scdash.rig(), pg = s0.pages.find((x) => x.id === s0.state.page), v = %s;
  const keep = wrap.style.getPropertyValue('--rows-w'), chosen = pane.offsetWidth, top = sc.scrollTop;
  const max = parseFloat(getComputedStyle(wrap.querySelector('.dg')).getPropertyValue('--dg-max')) || 2;
  const count = () => { const b = sc.getBoundingClientRect().bottom + 1; return Array.from(sc.querySelectorAll('.rr')).filter((r) => r.getBoundingClientRect().bottom <= b).length; };
  sc.scrollTop = 0;
  wrap.style.removeProperty('--rows-w');
  const base = pane.offsetWidth, out = {};
  for (let w = base + %d; ; w = Math.max(%d, w - 20)) {
    wrap.style.setProperty('--rows-w', w + 'px');
    const s = Math.min((stage.clientWidth - 16) / v.w, max, (stage.clientHeight - 16) / v.h);
    out[w] = pane.offsetWidth === w && s >= pg.least - 0.0005 ? count() : null;
    if (w <= %d) break;
  }
  if (keep) wrap.style.setProperty('--rows-w', keep); else wrap.style.removeProperty('--rows-w');
  sc.scrollTop = top;
  return { chosen: chosen, counts: out };
})()
"""
ROWS_GROW, ROWS_MIN = int(app_const("RIG_ROWS_GROW")), int(app_const("RIG_ROWS_MIN"))
# The rows of the page shown that do nothing in the filter's mode (gray), as drawn.
QUIET_ROWS = r"""
Array.from(document.querySelectorAll('.rig .rig__body .rr.rr--quiet')).map((li) => {
  const l = li.querySelector('.rr__l'), f = li.querySelector('.rr__f');
  return { k: li.dataset.key, line: li.classList.contains('rr--line'), sel: li.classList.contains('rr--sel'),
           lines: f.getClientRects().length, h: l.offsetHeight, bh: parseFloat(getComputedStyle(li).getPropertyValue('--bh')),
           hint: !!l.querySelector('.rr__h'), tag: !!l.querySelector('.rr__tag'), title: f.title, text: f.textContent,
           cut: f.scrollWidth > f.clientWidth };
})
"""
# Every text of a row (`%s`: the rows to read; never Find's actions, `.ar`), as painted (plan T395,
# RC-R1 to RC-R3): `empty` not drawn at all; `spill` the text painted past its own box (a Range over
# it); `out` its box past its line (`.rr__l` for the job, the tag and the name; `.rr__v` for a mode's
# line) or under its row; `hidden` what its own overflow clips; `lines` the lines it takes.
ROW_TEXTS = r"""
Array.from(document.querySelectorAll(%s)).flatMap((li) => {
  const row = li.getBoundingClientRect();
  return Array.from(li.querySelectorAll('.rr__f, .rr__h, .rr__tag, .rr__t, .rr__vt, .rr__off')).map((n) => {
    const box = n.getBoundingClientRect(), line = n.parentElement.getBoundingClientRect(), r = document.createRange();
    r.selectNodeContents(n);
    const ink = r.getBoundingClientRect(), cs = getComputedStyle(n);
    return { k: li.dataset.key, cls: n.className, text: n.textContent,
             empty: !(box.width > 0 && box.height > 0),
             spill: Math.max(box.left - ink.left, ink.right - box.right, 0),
             out: Math.max(line.left - box.left, box.right - line.right, box.bottom - row.bottom, 0),
             hidden: cs.overflowX === 'visible' ? 0 : Math.max(n.scrollWidth - n.clientWidth, 0),
             lines: new Set(Array.from(r.getClientRects()).map((x) => Math.round(x.top))).size };
  });
})
"""
PART_ROWS = "'.rig .rig__body .rows .rr:not(.ar)'"
FIND_ROWS = "'.rig .find .rows .rr:not(.ar)'"


def not_whole(t):
    """A text of ROW_TEXTS that is not painted whole (1 px for rounding)."""
    return t["empty"] or t["spill"] > 1 or t["out"] > 1 or t["hidden"] > 1


# The gray rows of the page shown (`.rr--line`, under Mining or Salvage), with what their job needs
# on one line (the Range's width over a copy of the job held on one line, out of the flow, removed
# again: the job itself is not touched, since a style written through `f.style` and then removed
# left a `style` attribute on it in Edge, seen 2026-12-07) and what its line has (`.rr__l`'s width, unrounded); `one`: the row is one line tall.
GRAY_FIT = r"""
Array.from(document.querySelectorAll('.rig .rig__body .rr.rr--line')).map((li) => {
  const l = li.querySelector('.rr__l'), f = li.querySelector('.rr__f'), r = document.createRange(), c = f.cloneNode(true);
  c.style.cssText = 'position: absolute; visibility: hidden; white-space: nowrap';
  l.appendChild(c);
  r.selectNodeContents(c);
  const need = r.getBoundingClientRect().width;
  c.remove();
  const bh = parseFloat(getComputedStyle(li).getPropertyValue('--bh'));
  return { k: li.dataset.key, need: need, has: l.getBoundingClientRect().width, h: l.offsetHeight, bh: bh,
           one: l.offsetHeight <= bh + 1, hint: !!l.querySelector('.rr__h'), tag: !!l.querySelector('.rr__tag'),
           title: f.title, text: f.textContent };
})
"""


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class RigLayoutWithTheBand(unittest.TestCase):
    """The rig reference's layout on a service with a played stream,
    seated in a Golem at 186 m/s, so the ship band takes its room as it does in a ship (`band("off")`:
    on foot, no band). The lead's decisions of 2026-12-01: where holding the floor beside the diagram
    would put rows out of sight the floor gives way to RIG_DISC_GAP_LEAST between round numbers
    (`gave`), and where no rows width brings every row into sight the page stays beside at p.least
    or above with the most rows in sight (the section scrolls only when beside cannot hold p.least);
    scale_18 sets no floor; a page's arrangement is one for every filter."""

    @classmethod
    def setUpClass(cls):
        cls.scene = T.Scene("run_a.log", until=UNTIL_MINING, plan=T.RUN_A_PLAN, terminal=True, stream=True).start()
        cls.edge = None
        try:
            cls.edge = T.Edge(T.find_edge())
            cls.page = cls.edge.new_page(cls.scene.url)
            if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
                raise AssertionError("the page drew nothing")
            cls.page.click("#sw-rig")
            if not cls.page.wait("window.scdash.rig() !== null", 20):
                raise AssertionError("the reference did not load")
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
        self.band("on")
        self.shape(1080, 1920, "on")

    def band(self, on):
        if on == "on":
            # the VTOL out at 185 m/s first, so the stay's VTOL changes and the band keeps its VTOL row
            # whatever ran before (DECISIONS.md TM-19: a reading that never changes in a stay draws none)
            self.scene.stream.seat(speed=185.0, gear="RETRACTED", vtol="DEPLOYED", power=T._power_all())
            self.assertTrue(self.page.wait("(() => { const n = document.querySelector('#band .rd__n');"
                                           " return !!n && n.textContent === '185'; })()", 20), "the band at 185 m/s")
            self.scene.stream.seat(speed=186.0, gear="RETRACTED", vtol="RETRACTED", power=T._power_all())
            want = ("(() => { const n = document.querySelector('#band .rd__n'), v = document.querySelector('#band .rd--vtol');"
                    " return document.getElementById('band').getClientRects().length > 0 && !!n && n.textContent === '186'"
                    " && !!v && !v.hidden; })()")
        else:
            self.scene.stream.foot()
            want = "document.getElementById('band').getClientRects().length === 0"
        self.assertTrue(self.page.wait(want, 20), "the band is not %s" % on)
        time.sleep(0.3)

    def shape(self, w, h, term):
        self.page.size(w, h)
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.3)

    def mode(self, f):
        self.page.js("document.querySelector('.rig .mode[data-mode=%s]').click()" % json.dumps(f))
        self.assertTrue(self.page.wait("window.scdash.rig().state.mode === %s" % json.dumps(f), 5))

    def show(self, page_id):
        """The page drawn and fitted, no row open; what LAYOUT reads of it."""
        p = self.page
        if p.js("window.scdash.rig().state.page") == page_id:
            p.js("document.querySelector('.rig .tab[data-page=\"find\"]').click()")
        p.js("document.querySelector('.rig .tab[data-page=%s]').click()" % json.dumps(page_id))
        self.assertTrue(p.wait(FITTED % json.dumps(page_id), 5), "%s was never fitted" % page_id)
        return p.js(LAYOUT)

    def test_each_page_s_floors_are_the_gaps_between_its_numbers(self):
        """D4 with the lead's Q-B: a page's floor is RIG_ART_MIN or the smallest scale at which every
        two of its numbers keep their gap (bound round RIG_DISC_GAP, a box RIG_BOX_GAP, an unbound one
        RIG_UNBOUND_GAP), each mark at its largest drawn size; `least` the same with round pairs at
        RIG_DISC_GAP_LEAST. The file's scale_18 sets nothing (Base's would be 1.29). Then the shapes
        the stylesheet names: the roomy landscape shape only in a region 640 px high or more."""
        got = {pg["id"]: (pg["floor"], pg["least"]) for pg in self.page.js("window.scdash.rig().pages")}
        for v in RIG["views"]:
            want = page_floors(v)
            self.assertAlmostEqual(got[v["id"]][0], want[0], delta=0.002, msg=v["id"])
            self.assertAlmostEqual(got[v["id"]][1], want[1], delta=0.002, msg=v["id"])
        self.assertLess(got["base"][0], next(v["scale_18"] for v in RIG["views"] if v["id"] == "base"))
        self.assertLess(got["grip_front"][1], got["grip_front"][0])
        arr = "getComputedStyle(document.querySelector('.rig')).getPropertyValue('--rig-arr').trim()"
        for (w, h, term), want in (((1920, 1080, "off"), "wide"), ((1280, 720, "off"), "duo"), ((1080, 1920, "off"), "tall"),
                                   ((1080, 1920, "on"), "duo"), ((820, 1000, "off"), "narrow")):
            self.shape(w, h, term)
            self.show("keypad")
            self.assertEqual(self.page.js(arr), want, (w, h, term))

    def test_the_floor_holds_and_no_two_numbers_come_close_in_eight_shapes(self):
        """In the four main shapes and the four small tabs, every page under every filter: the
        diagram at its floor or above (at p.least where it gave way, in these shapes with every row in
        sight under the three filters; with less room it may give way with rows out of sight, below),
        every two bound round numbers RIG_DISC_GAP apart (RIG_DISC_GAP_LEAST
        where it gave way), two bound numbers with a box RIG_BOX_GAP, an unbound one RIG_UNBOUND_GAP
        from any other (0.5 px for rounding), so none touch; one arrangement per page and shape for
        every filter. Grip front on the side monitor with the terminal on gives way (the lead's Q-A)."""
        problems, arrs, gave = [], {}, set()
        for w, h, term in SHAPES + SMALL_TABS:
            self.shape(w, h, term)
            for f in FILTERS:
                self.mode(f)
                for v in RIG["views"]:
                    m = self.show(v["id"])
                    at = "%dx%d %s %s %s" % (w, h, term, f, v["id"])
                    arrs.setdefault((w, h, term, v["id"]), set()).add(m["arr"])
                    floor = m["least"] if m["gave"] else m["floor"]
                    if m["scale"] < floor - 0.005:
                        problems.append("%s: drawn at %.3f, under %.3f" % (at, m["scale"], floor))
                    for name, kind, gap in m["pairs"]:
                        need = GAP_LEAST if m["gave"] and kind == "round" else GAP[kind]
                        if gap < need - 0.5:
                            problems.append("%s: %s (%s) %.1f px apart, under %s" % (at, name, kind, gap, need))
                    if m["scroll"]:                     # the section scrolls, and reaches the diagram's bottom and the last row
                        if m["oy"] not in ("auto", "scroll") or max(m["dg_bottom"], m["last_bottom"]) > m["sh"] + 1:
                            problems.append("%s: scrolled, yet overflow %s, the diagram's bottom at %.0f and the last row's at %.0f of %d"
                                            % (at, m["oy"], m["dg_bottom"], m["last_bottom"], m["sh"]))
                        if m["fig_h"] > m["rig_h"] + 1 and m["scale"] > m["floor"] + 0.005:   # seen whole where the floor allows
                            problems.append("%s: scrolled, the diagram %d px tall in %d at %.3f, above its floor"
                                            % (at, m["fig_h"], m["rig_h"], m["scale"]))
                    if m["gave"]:
                        gave.add((w, h, term, v["id"]))
                        if m["arr"] != "beside" or f != "all" and m["rows_over"] > 1:
                            problems.append("%s: gave way, yet %s with %s px of rows out of sight" % (at, m["arr"], m["rows_over"]))
        self.assertEqual(problems[:20], [], "%d problems" % len(problems))
        self.assertEqual({k: a for k, a in arrs.items() if len(a) != 1}, {}, "an arrangement that follows the filter")
        self.assertIn((1080, 1920, "on", "grip_front"), gave)

    def test_every_row_in_sight_with_the_band_and_without(self):
        """Every page under Flight, Mining and Salvage, in the side monitor's two shapes and the
        main screen's with the terminal off, and every page but Grip front with it on (which scrolls):
        no row out of sight, with the ship band shown and with it gone."""
        problems = []
        for band in ("on", "off"):
            self.band(band)
            for w, h, term in ((1080, 1920, "on"), (1080, 1920, "off"), (1920, 1080, "off"), (1920, 1080, "on")):
                self.shape(w, h, term)
                for f in FITTED_FILTERS:
                    self.mode(f)
                    for v in RIG["views"]:
                        if (w, h, term) == (1920, 1080, "on") and v["id"] == "grip_front":
                            continue
                        m = self.show(v["id"])
                        if m["rows_over"] > 1:
                            problems.append("band %s, %dx%d %s, %s, %s (%s): %d px of rows out of sight"
                                            % (band, w, h, term, f, v["id"], m["arr"], m["rows_over"]))
        self.assertEqual(problems, [])

    def test_five_drawings_above_their_rows_on_the_side_monitor(self):
        """The user's Q1 yes: on the side monitor with the terminal and the band on, Grip side, Base,
        Levers, Right module and Left module are drawn above their rows and the other three beside,
        under each filter alike; Base at 1.5x or more. Opening a row on Base, and a filter, change
        neither its arrangement nor its scale."""
        p = self.page
        for f in FILTERS:
            self.mode(f)
            shown = {v["id"]: self.show(v["id"]) for v in RIG["views"]}
            self.assertEqual({k: m["arr"] for k, m in shown.items()},
                             {v["id"]: "stacked" if v["id"] in STACKED_SIDE_ON else "beside" for v in RIG["views"]}, f)
            # stacked: the rows in two columns (a region 900 px wide or more), no place cut short
            self.assertEqual({k: (m["cols"], m["hints_cut"]) for k, m in shown.items() if k in STACKED_SIDE_ON},
                             {k: ("2", 0) for k in STACKED_SIDE_ON}, f)
        self.mode("mining")
        m = self.show("base")
        self.assertGreaterEqual(m["scale"], 1.5)
        time.sleep(T.SETTLE)
        p.click('.rig .rig__body .rr[data-key="js1-50"]')
        self.assertTrue(p.wait("!!document.querySelector('.rig .rr--sel[data-key=\"js1-50\"]')", 5))
        time.sleep(0.3)
        opened = p.js(LAYOUT)
        self.assertEqual((opened["arr"], opened["scale"]), (m["arr"], m["scale"]), "opening a row moved Base")
        self.mode("salvage")
        time.sleep(0.3)
        later = p.js(LAYOUT)
        self.assertEqual((later["arr"], later["scale"]), (m["arr"], m["scale"]), "a filter moved Base")

    def test_a_row_opened_from_find_is_in_sight_on_a_stacked_page(self):
        """A row low on a page drawn above its rows, opened from Find, is in its list's sight: the page
        is laid out as it is shown before draw() brings the opened row into view."""
        p = self.page
        problems = []
        for pid in sorted(STACKED_SIDE_ON):
            rid = next(v for v in RIG["views"] if v["id"] == pid)["rows"][-1]
            p.js("document.querySelector('.rig .tab[data-page=\"find\"]').click()")
            self.assertTrue(p.wait("window.scdash.rig().state.page === 'find'", 5))
            time.sleep(T.SETTLE)
            sel = '.rig .find .rr[data-key="%s"]' % rid
            p.js("document.querySelector(%s).scrollIntoView({block: 'center'})" % json.dumps(sel))
            time.sleep(0.2)
            p.click(sel)
            self.assertTrue(p.wait("!!document.querySelector('.rig .rr--sel[data-key=%s]')" % json.dumps(rid), 5), rid)
            time.sleep(0.3)
            m = p.js(LAYOUT)
            box = p.js("(() => { const r = document.querySelector('.rig .rr--sel').getBoundingClientRect(),"
                       " b = document.querySelector('.rig .rr--sel').closest('.rows__scroll').getBoundingClientRect();"
                       " return [r.top - b.top, b.bottom - r.bottom]; })()")
            if m["arr"] != "stacked" or box[0] < -1 or box[1] < -1:
                problems.append("%s %s: %s, the opened row %s px from its list's top and bottom" % (pid, rid, m["arr"], box))
            time.sleep(T.SETTLE)
        self.assertEqual(problems, [])

    def alert(self, height):
        """A probe alert of `height` px above the view (None takes it away), and the page refitted."""
        if height is None:
            self.page.js("(() => { const n = document.getElementById('probe-alert'); if (n) n.remove(); })()")
        else:
            self.page.js("(() => { const d = document.createElement('div'); d.id = 'probe-alert'; d.className = 'alert alert--bad';"
                         " d.textContent = 'probe'; document.getElementById('alerts').appendChild(d);"
                         " d.style.setProperty('height', '%dpx'); })()" % height)
        time.sleep(0.4)

    def test_grip_front_gives_way_by_growing_its_rows_with_less_room(self):
        """Review T148: on the side monitor with the band on and 48 px less height (an alert, or a band
        on three lines), Grip front's rows were narrowed to 410 px with 114 to 188 px of them out of
        sight. Its rows column grows past the floor instead, down to p.least, so every row is in
        sight under Flight, Mining and Salvage, the numbers at least RIG_DISC_GAP_LEAST apart.
        Since T395 (names and gray jobs never cut, a second line instead) Salvage leaves 16 px of
        one row out of sight here, 21 of 22 rows in sight, the drawing at 1.128: the user chose
        whole words with the list scrolling by a row or two (Dec 7, "Whole words, list scrolls"; the
        lead records it as DECISIONS RG-8). Anything past that still fails."""
        self.alert(48)
        try:
            problems = []
            for f in FITTED_FILTERS:
                self.mode(f)
                m = self.show("grip_front")
                close = min(g for _, kind, g in m["pairs"] if kind == "round")
                over, sight = (17, m["rows_n"] - 1) if f == "salvage" else (1, m["rows_n"])   # T395: 16 px, 1 px rounding
                if (m["rows_over"] > over or m["in_sight"] < sight or m["scale"] < m["least"] - 0.005 or close < GAP_LEAST - 0.5
                        or not m["gave"]):
                    problems.append("%s: %s, gave %s, %.3f (least %.3f), %d px of rows out, closest %.1f px"
                                    % (f, m["arr"], m["gave"], m["scale"], m["least"], m["rows_over"], close))
            self.assertEqual(problems, [])
        finally:
            self.alert(None)

    def test_grip_front_keeps_its_rows_beside_it_with_much_less_room(self):
        """Review T148's second round: on the side monitor with the band on and 80 px or more less
        height (an alert of 80 or 120 px, or a 1080x1700 window), no rows width brings every row of
        Grip front into sight, and the section scrolled as a whole at about 2x with all 22 rows below
        the diagram. It stays beside its rows (the lead's rule: the section scrolls only when side by
        side cannot hold even p.least), the diagram at p.least or above (gave), round numbers at least
        RIG_DISC_GAP_LEAST apart, at the width that leaves the most rows in sight: 10 or more under
        each of Flight, Mining and Salvage, and no width the page may give the rows column leaving more
        in sight under the worst of the three."""
        view = next(v for v in RIG["views"] if v["id"] == "grip_front")
        js = TRY_WIDTHS % (json.dumps({"w": view["w"], "h": view["h"]}), ROWS_GROW, ROWS_MIN, ROWS_MIN)
        problems = []
        for (w, h), height in (((1080, 1920), 80), ((1080, 1920), 120), ((1080, 1700), None)):
            self.shape(w, h, "on")
            if height:
                self.alert(height)
            try:
                tried = []
                for f in FITTED_FILTERS:
                    self.mode(f)
                    m = self.show("grip_front")
                    close = min(g for _, kind, g in m["pairs"] if kind == "round")
                    if (m["arr"] != "beside" or not m["gave"] or m["scale"] < m["least"] - 0.005 or close < GAP_LEAST - 0.5
                            or m["in_sight"] < 10):
                        problems.append("%dx%d, alert %s, %s: %s, gave %s, %.3f (least %.3f), %d of %d rows in sight, closest %.1f px"
                                        % (w, h, height, f, m["arr"], m["gave"], m["scale"], m["least"], m["in_sight"],
                                           m["rows_n"], close))
                    tried.append(self.page.js(js))
                worst = {k: min(t["counts"][k] for t in tried) for k in tried[0]["counts"]
                         if all(t["counts"][k] is not None for t in tried)}
                chosen = str(tried[0]["chosen"])
                if chosen not in worst or worst[chosen] < max(worst.values()):
                    problems.append("%dx%d, alert %s: rows %s px wide, the rows in sight under the worst filter by width %s"
                                    % (w, h, height, chosen, worst))
            finally:
                if height:
                    self.alert(None)
        self.assertEqual(problems, [])

    def test_a_scrolled_section_brings_an_opened_row_into_sight_and_starts_each_page_at_its_top(self):
        """Review T148's second round: where the section scrolls as a whole (rig--scroll; 1280x720
        with the terminal on), draw() scrolled the rows' list, which does not scroll there, so a row
        opened from Find was never brought into sight; the section's place was lost when the page was
        laid out again; and it was carried from page to page. The section is scrolled to the opened
        row, keeps its place through a new layout, and starts each page at its top."""
        p = self.page
        # a size no other test of the class uses, so the band going measures the page again
        self.shape(1280, 710, "on")
        self.mode("flight")
        # a row from the middle of the list: the last one sits at the end of the section's range, which
        # shrinks when the band goes and the region grows, so its place there could not be kept
        rows = next(v for v in RIG["views"] if v["id"] == "grip_front")["rows"]
        rid = rows[len(rows) // 2]
        where = ("(() => { const rig = document.querySelector('.rig'), r = rig.getBoundingClientRect(),"
                 " s = document.querySelector('.rig .rr--sel'), b = s && s.getBoundingClientRect();"
                 " return [rig.scrollTop, !!b && b.top >= r.top - 1 && b.bottom <= r.bottom + 1]; })()")
        p.js("document.querySelector('.rig .tab[data-page=\"find\"]').click()")
        self.assertTrue(p.wait("window.scdash.rig().state.page === 'find'", 5))
        time.sleep(T.SETTLE)
        sel = '.rig .find .rr[data-key="%s"]' % rid
        p.js("document.querySelector(%s).scrollIntoView({block: 'center'})" % json.dumps(sel))
        time.sleep(0.2)
        p.click(sel)
        self.assertTrue(p.wait("!!document.querySelector('.rig .rig__body .rr--sel[data-key=%s]')" % json.dumps(rid), 5), rid)
        time.sleep(0.3)
        self.assertTrue(p.js(LAYOUT)["scroll"], "Grip front does not scroll as a whole at 1280x710")
        before = p.js(where)
        self.assertGreater(before[0], 0, "the section was not scrolled to the opened row")
        self.assertTrue(before[1], "the opened row is out of sight: %s" % before)
        try:
            self.band("off")
            gone = p.js(where)
            self.band("on")
            back = p.js(where)
        finally:
            self.band("on")
        self.assertEqual((gone[1], back[1]), (True, True), "the opened row went out of sight: %s, %s, %s" % (before, gone, back))
        self.assertLessEqual(max(abs(gone[0] - before[0]), abs(back[0] - before[0])), 1, (before, gone, back))
        p.js("document.querySelector('.rig .tab[data-page=\"base\"]').click()")
        self.assertTrue(p.wait(FITTED % json.dumps("base"), 5))
        time.sleep(0.3)
        self.assertEqual(p.js(where)[0], 0, "Base did not start at its top")
        p.js("document.querySelector('.rig .tab[data-page=\"grip_front\"]').click()")
        self.assertTrue(p.wait(FITTED % json.dumps("grip_front"), 5))
        time.sleep(0.3)
        self.assertEqual(p.js(where)[0], 0, "Grip front did not start at its top")

    def test_an_opened_row_stays_in_sight_through_a_new_layout(self):
        """Review T148: on the main screen with the terminal on, an opened Grip front row scrolled
        into sight dropped out of it when the band went and came back (the layout measured again
        and the rows' scroll position was lost). The position is kept."""
        p = self.page
        # a size no other test of the class uses: the band-off layout of a size seen before is kept
        # (layouts), and only a new one is measured, which is where the position was lost
        self.shape(1920, 1060, "on")
        self.mode("flight")
        self.show("grip_front")
        p.js("document.querySelector('.rig .rr[data-key=\"js1-27\"]').click()")
        self.assertTrue(p.wait("!!document.querySelector('.rig .rr--sel[data-key=\"js1-27\"]')", 5))
        time.sleep(0.3)
        seen = "(() => { const r = document.querySelector('.rig .rr--sel').getBoundingClientRect(), s = document.querySelector('.rig .rows__scroll'), b = s.getBoundingClientRect(); return [s.scrollTop, r.top >= b.top - 1 && r.bottom <= b.bottom + 1]; })()"
        before = p.js(seen)
        self.assertGreater(before[0], 0, "the opened row was not scrolled to")
        self.assertTrue(before[1], "the opened row is out of sight")
        self.band("off")
        self.band("on")
        after = p.js(seen)
        self.assertTrue(after[1], "the opened row went out of sight: %s, then %s" % (before, after))
        self.assertLessEqual(abs(after[0] - before[0]), 1, (before, after))
        p.js("document.querySelector('.rig .rr--sel').click()")

    def test_the_stacking_rule_draws_a_page_smaller_only_for_rows_out_of_sight(self):
        """The lead's amended Q-C (after review T148), rigChoose: above its rows only when that is
        RIG_STACK_GAIN times larger under the best filter and no smaller under the worst, while beside
        shows every row; when beside leaves rows out of sight and above holds its floor, above, gain
        or not (T151: rows in sight outrank size)."""
        cases = [((1.5, False, True), [1.4, 1.7, 1.7], "beside"),      # larger under two filters, smaller under one
                 ((1.5, False, True), [1.6, 1.7, 1.7], "stacked"),
                 ((1.5, False, True), [1.6, 1.6, 1.6], "beside"),      # larger, not by 1.1
                 ((0.9, False, True), [1.05, 1.1, 1.1], "stacked"),    # beside under its floor, stacked holds it
                 ((0.9, True, True), [0.95, 0.95, 0.95], "beside"),    # gave way: beside holds p.least
                 ((0.8, False, True), [0.9, 0.9, 0.9], "scroll"),
                 ((1.5, False, False), [1.2, 1.3, 1.3], "stacked"),    # rows out beside, stacked smaller but at its floor
                 ((1.5, False, False), [0.9, 1.3, 1.3], "beside"),     # rows out beside, stacked under its floor
                 ((0.9, True, False), [0.95, 0.95, 0.95], "beside")]   # gave way with rows out, stacked under its floor
        for (s, gave, every_row), ss, want in cases:
            got = self.page.js("window.scdash.rigChoose(1, 0.85, %s, %s)"
                               % (json.dumps({"s": s, "gave": gave, "all": every_row}), json.dumps(ss)))
            self.assertEqual(got, want, (s, gave, every_row, ss))

    def test_a_scrolled_section_draws_its_diagram_so_rows_stay_in_sight(self):
        """Review T148's last round (T151): on the side monitor with the band on and 100 px or more
        less height (or a 1080x1700 window) Right module, whose floor no side-by-side width or
        stacking holds, scrolled as a whole with its diagram drawn as tall as the section, at 2x: 3 of
        its 13 rows in sight at 100 px, 1 at 160 px. The lead's rule: the largest scale that leaves
        the most rows in sight under the diagram (as many as its floor leaves), never under the
        floor: 5 rows or more in sight here. Where no row is in sight even at the floor (Keypad and
        Left module in the 820x1000 tab with the terminal off) the diagram keeps the size the section
        shows whole (1.83x and 2x), not its floor (1x, 1.45x), which would gain no row."""
        problems = []
        for (w, h), height in (((1080, 1920), 100), ((1080, 1920), 120), ((1080, 1920), 160), ((1080, 1700), None)):
            self.shape(w, h, "on")
            if height:
                self.alert(height)
            try:
                for f in FITTED_FILTERS:
                    self.mode(f)
                    m = self.show("right_module")
                    if m["scale"] < m["floor"] - 0.005 or m["in_sight"] < 5:
                        problems.append("%dx%d, alert %s, %s: %s, %.3f (floor %.3f), %d of %d rows in sight"
                                        % (w, h, height, f, m["arr"], m["scale"], m["floor"], m["in_sight"], m["rows_n"]))
            finally:
                if height:
                    self.alert(None)
        self.shape(820, 1000, "off")
        self.mode("flight")
        for pid in ("keypad", "left_module"):
            m = self.show(pid)
            if not m["scroll"] or m["in_sight"] or m["scale"] < m["floor"] + 0.3 or m["fig_h"] > m["rig_h"] + 1:
                problems.append("820x1000 off, %s: %s, %.3f (floor %.3f), %d rows in sight, diagram %d px in %d"
                                % (pid, m["arr"], m["scale"], m["floor"], m["in_sight"], m["fig_h"], m["rig_h"]))
        self.assertEqual(problems, [])

    def test_without_the_terminal_a_page_under_its_floor_keeps_its_rows_beside_or_under_it(self):
        """T151 (the lead's yes to T150's question a): with the terminal off, a page under its floor in
        the 40 / 60 split (1280x1024) or above its rows in portrait (1000x1200) scrolled as a whole:
        7 of 8 pages in each, with 0 to 2 rows in sight. Side by side the rows give the diagram width
        first, then it gives way to p.least with every row in sight or the most; above its rows it
        gives way to p.least, its rows scrolling under it; the section scrolls only where neither
        holds p.least. Every page is drawn at its floor or at p.least (gave), with rows in sight."""
        want = {(1280, 1024): {v["id"]: "scroll" if v["id"] in ("grip_front", "right_module") else "beside" for v in RIG["views"]},
                (1000, 1200): {v["id"]: "stacked" for v in RIG["views"]}}
        problems = []
        for (w, h), arrs in want.items():
            self.shape(w, h, "off")
            for f in FITTED_FILTERS:
                self.mode(f)
                for v in RIG["views"]:
                    m = self.show(v["id"])
                    floor = m["least"] if m["gave"] else m["floor"]
                    close = [g for _, kind, g in m["pairs"] if kind == "round"]
                    if (m["arr"] != arrs[v["id"]] or m["scale"] < floor - 0.005 or m["arr"] != "scroll" and m["in_sight"] < 1
                            or close and min(close) < (GAP_LEAST if m["gave"] else GAP["round"]) - 0.5):
                        problems.append("%dx%d, %s, %s: %s, gave %s, %.3f (floor %.3f, least %.3f), %d of %d rows in sight"
                                        % (w, h, f, v["id"], m["arr"], m["gave"], m["scale"], m["floor"], m["least"],
                                           m["in_sight"], m["rows_n"]))
        self.assertEqual(problems, [])

    def test_the_scrolled_section_adds_no_sideways_scroll_from_its_tabs(self):
        """Review T148: at 1600x900 with the terminal on a scrolled section took a 2 to 15 px sideways
        range from its tabs row. The tabs are clipped as before; only a diagram wider than the
        section may scroll sideways."""
        self.shape(1600, 900, "on")
        p, scrolled, problems = self.page, 0, []
        for v in RIG["views"]:
            m = self.show(v["id"])
            if not m["scroll"]:
                continue
            scrolled += 1
            w = p.js("(() => { const r = document.querySelector('.rig'), a = document.querySelector('.rig .dg__art');"
                     " return [r.scrollWidth, r.clientWidth, a.getBoundingClientRect().width]; })()")
            if w[2] <= w[1] and w[0] > w[1] + 1:
                problems.append("%s: %d px wide in %d" % (v["id"], w[0], w[1]))
        self.assertGreater(scrolled, 0, "no page scrolled at 1600x900")
        self.assertEqual(problems, [])

    def test_rows_that_do_nothing_take_one_line_where_the_job_fits_and_open_whole(self):
        """The user's Q2 yes, as DECISIONS RG-7 amends it: on the side monitor with the terminal and the
        band on, under Mining (and Salvage), every gray row of Grip front has no place and no mode's
        name, its job not cut and its title the job (one line where the job fits, a second where it
        does not: RC-R2's test, which knows which jobs fit); opened, its place shows again. Grip
        front's rows are all in sight."""
        p = self.page
        for f in ("mining", "salvage"):
            self.mode(f)
            m = self.show("grip_front")
            self.assertLessEqual(m["rows_over"], 1, f)
            rows = p.js(QUIET_ROWS)
            # 10 under Mining, 1 under Salvage (js1 18): js1 2 and js1 5 act in Salvage since the tractor-beam
            # trial (rig.json of 2026-12-05, reference/ISSUES.md item 33; 3 under Salvage before)
            self.assertGreater(len(rows), 2 if f == "mining" else 0, f)
            bad = [r for r in rows if not (r["line"] and not r["cut"] and not r["hint"]
                                           and not r["tag"] and r["title"] == r["text"])]
            self.assertEqual(bad, [], f)
            self.assertTrue(any(ROWS[r["k"]]["where"] for r in rows), "no gray row with a place to drop")
        rid = next(r["k"] for r in p.js(QUIET_ROWS) if ROWS[r["k"]]["where"])
        time.sleep(T.SETTLE)
        p.click('.rig .rig__body .rr[data-key="%s"]' % rid)
        self.assertTrue(p.wait("!!document.querySelector('.rig .rr--sel[data-key=%s]')" % json.dumps(rid), 5))
        got = next(r for r in p.js(QUIET_ROWS) if r["k"] == rid)
        self.assertEqual((got["sel"], got["line"], got["hint"]), (True, False, True), got)
        time.sleep(T.SETTLE)
        p.click('.rig .rig__body .rr[data-key="%s"]' % rid)
        self.assertTrue(p.wait("!document.querySelector('.rig .rr--sel')", 5))

    # ---- plan T395 (DECISIONS RG-7): a control's name and a row's job are painted whole, never cut

    PORTRAIT_FIRST = SHAPES[2:] + SHAPES[:2]
    swept = None                                  # the one sweep RC-R1 and RC-R3 share, made by the first

    def find_query(self, text):
        """`text` typed into Find's box (cleared first with Escape, as a user does)."""
        p = self.page
        p.js("(() => { const i = document.querySelector('.rig .find__in'); i.focus(); i.select(); })()")
        p.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
        p.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
        if text:
            p.type_text(text)
        self.assertTrue(p.wait("window.scdash.rig().state.q === %s" % json.dumps(text), 5), text)
        time.sleep(T.SETTLE)

    def sweep(self):
        """Every row text (ROW_TEXTS) of the eight pages under the four filters, with the band on in
        the four main shapes (portrait first) and the four small tabs, and with it off in the four main
        shapes; then Find's control list, band on, in the four main shapes under the four filters,
        with nothing typed, "button" and "mode knob". Made once for RC-R1 and RC-R3; kept: each state's
        name, its count of names and of texts, and the texts not whole or of a name on two lines."""
        cls = type(self)
        if cls.swept is not None:
            return cls.swept
        p, states = self.page, []

        def keep(at, texts, rows_n=None):
            states.append({"at": at, "texts": len(texts), "names": sum("rr__h" in t["cls"] for t in texts), "rows_n": rows_n,
                           "bad": [t for t in texts if not_whole(t)],
                           "two": [t for t in texts if "rr__h" in t["cls"] and t["lines"] > 1]})
        try:
            for band, shapes in (("on", self.PORTRAIT_FIRST + SMALL_TABS), ("off", self.PORTRAIT_FIRST)):
                self.band(band)
                for w, h, term in shapes:
                    self.shape(w, h, term)
                    for f in FILTERS:
                        self.mode(f)
                        for v in RIG["views"]:
                            self.show(v["id"])
                            keep("band %s, %dx%d %s, %s, %s" % (band, w, h, term, f, v["id"]), p.js(ROW_TEXTS % PART_ROWS))
            self.band("on")
            p.js("document.querySelector('.rig .tab[data-page=\"find\"]').click()")
            self.assertTrue(p.wait("window.scdash.rig().state.page === 'find'", 5))
            time.sleep(T.SETTLE)
            for w, h, term in self.PORTRAIT_FIRST:
                self.shape(w, h, term)
                for f in FILTERS:
                    self.mode(f)
                    for q in ("", "button", "mode knob"):
                        self.find_query(q)
                        keep("Find %r, %dx%d %s, %s" % (q, w, h, term, f), p.js(ROW_TEXTS % FIND_ROWS),
                             p.js("document.querySelectorAll(%s).length" % FIND_ROWS))
                self.find_query("")
        finally:
            self.band("on")
            self.mode("all")
        cls.swept = states
        return states

    @staticmethod
    def said(at, t):
        return "%s: %s %s %r (empty %s, spill %.1f, out %.1f, hidden %.1f, %d lines)" % (
            at, t["k"], t["cls"], t["text"], t["empty"], t["spill"], t["out"], t["hidden"], t["lines"])

    def test_no_control_s_name_is_cut_on_any_page_under_any_filter(self):
        """RC-R1 (plan T395, DECISIONS RG-7): a control's name (`.rr__h`) is painted whole in every
        page and in Find's control list, in every state of the sweep: beside its job when it is whole
        there, else on a line of its own; never cut with an ellipsis, clipped, or painted outside its
        line. Until T395 a name stayed beside its job while 7em were free there and was cut when it
        was wider (Grip front at 1080x1920 off under Flight: js1-2 and js1-29). A name wider than the
        row's whole line wraps onto a second line, whole: Levers' js2-31-43 on the main screen with the
        terminal on (its rows 460 px wide, a 374 px line)."""
        states = self.sweep()
        bad = [self.said(s["at"], t) for s in states for t in s["bad"] if "rr__h" in t["cls"]]
        self.assertEqual(bad[:20], [], "%d names not whole" % len(bad))
        self.assertGreater(sum(s["names"] for s in states), 1000, "the sweep read too few names")
        # a name wider than its whole line: on two lines, whole (a name not whole is in `bad` above)
        two = {(st["at"], t["k"]) for st in states for t in st["two"]}
        self.assertIn(("band on, 1920x1080 on, flight, levers", "js2-31-43"), two)

    def test_a_gray_row_s_job_is_whole_and_takes_a_second_line_only_when_it_must(self):
        """RC-R2 (plan T395, DECISIONS RG-7): under Mining and Salvage a row of a part's page that
        does nothing there (`.rr--line`) shows no place and no mode's name, its title is its job, and
        its job is painted whole: on one line when it fits its line (GRAY_FIT, 1 px either way for
        rounding), on a second line only when it does not. The four main shapes, band on, every page.
        Until T395 such a job was held on one line and cut: js1-17 under Mining at 1080x1920 off."""
        problems, seen, js17 = [], 0, None
        for w, h, term in self.PORTRAIT_FIRST:
            self.shape(w, h, term)
            for f in ("mining", "salvage"):
                self.mode(f)
                for v in RIG["views"]:
                    self.show(v["id"])
                    jobs = {t["k"]: t for t in self.page.js(ROW_TEXTS % "'.rig .rig__body .rows .rr.rr--line'") if t["cls"] == "rr__f"}
                    for g in self.page.js(GRAY_FIT):
                        seen += 1
                        at = "%dx%d %s, %s, %s, %s" % (w, h, term, f, v["id"], g["k"])
                        t = jobs.get(g["k"])
                        if g["hint"] or g["tag"] or g["title"] != g["text"]:
                            problems.append("%s: a place %s, a mode's name %s, title %r" % (at, g["hint"], g["tag"], g["title"]))
                        if t is None or not_whole(t):
                            problems.append(self.said(at, t) if t else "%s: no job" % at)
                        if g["need"] < g["has"] - 1 and not g["one"] or g["need"] > g["has"] + 1 and g["one"]:
                            problems.append("%s: the job needs %.1f px of %.1f, the row %s line(s) tall (%d px, --bh %s)"
                                            % (at, g["need"], g["has"], "one" if g["one"] else "two or more", g["h"], g["bh"]))
                        if (w, h, term, f, g["k"]) == (1080, 1920, "off", "mining", "js1-17"):
                            js17 = g
                    left = self.page.js("document.querySelectorAll('.rig .rr [style]').length")
                    if left:
                        problems.append("%dx%d %s, %s, %s: %d inline styles left in the rows" % (w, h, term, f, v["id"], left))
        self.assertEqual(problems[:20], [], "%d problems" % len(problems))
        self.assertGreater(seen, 20, "too few gray rows seen")
        self.assertIsNotNone(js17, "js1-17 is not a gray row under Mining at 1080x1920 off")
        self.assertFalse(js17["one"], js17)

    def test_no_row_text_is_cut_in_parts_or_in_find(self):
        """RC-R3 (plan T395): the net over every text of a row (`.rr__f`, `.rr__h`, `.rr__tag`,
        `.rr__t`, `.rr__vt`, `.rr__off`) in the sweep RC-R1 reads (every page, filter and shape, and
        Find's control list with nothing typed, "button" and "mode knob"): none cut, clipped, empty
        or painted outside its line. Find with nothing typed lists every control."""
        states = self.sweep()
        bad = [self.said(s["at"], t) for s in states for t in s["bad"]]
        self.assertEqual(bad[:20], [], "%d texts not whole" % len(bad))
        every = [s for s in states if s["at"].startswith("Find ''")]
        self.assertEqual(len(every), 16)
        self.assertEqual({s["rows_n"] for s in every}, {len(RIG["rows"])})
        self.assertTrue(all(s["texts"] for s in states), [s["at"] for s in states if not s["texts"]])


# ---- the game's actions in Find (stage C1)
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
    """The page tests' actions.json, as a dict. Stage C2: its build is the one the scenes' log
    names, and it has no problem (the builder's test profile makes six on purpose). A list of
    another build than the running game's, or one with problems, draws notices of its own;
    the tests of those states write them in (ActionStatesInTheBrowser)."""
    import test_actions as TA                    # here, not at the top: the rig page's own tests above need none of it
    gd, prof = TA.gamedata, TA.profile_of()
    prev = json.loads(gd.dump(gd.build_actions(TA.sample_game(act_extend(TA.load_sample())), prof, RIG, None,
                                               today=ACT_TODAY, code="c0de")))
    listing = json.loads(gd.dump(gd.build_actions(TA.sample_game(act_extend(TA.sample_b())), prof, RIG, prev,
                                                  today=ACT_TODAY, code="c0de")))
    listing["_meta"]["build"]["version"] = LOG_BUILD
    global BUILDER_PROBLEMS
    BUILDER_PROBLEMS = listing["_meta"]["problems"]        # the builder's own, in gamedata's shapes (review T133, F6)
    listing["_meta"]["problems"] = []
    return listing


# the running game's build in the scenes' log (run_a.log's "FileVersion" line: state.session.version)
LOG_BUILD = re.search(rb"FileVersion: (\S+)", lib.sample_bytes("run_a.log")).group(1).decode("ascii")


LIST = GROUPS = BUILDER_PROBLEMS = None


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


def _jobs_row():
    """The AP key's row (js2 10) with a tap and a hold, as it was until 2026-12-08 (root
    reference/ISSUES.md item 35). No row of rig.json has jobs since, so the tests of the page's job
    path use this one, served to the page in place of the real row (jobs_page). The statuses are the
    fixture's own: the hold's (trial) draws a mark and the row's (unverified) draws none, so a page that
    gives the hold's action the row's mark, or draws no job at all, fails."""
    row = copy.deepcopy(ROWS["js2-10"])
    row.pop("status_when", None)
    row.update(text="Docking (tap); autoland (hold)", status="unverified")
    every = [m["id"] for m in RIG["modes"]]
    row["jobs"] = [{"press": "tap", "text": "Docking: initiate, cancel or undock", "actions": ["v_toggle_docking_request"],
                    "modes": dict.fromkeys(every, "unknown"), "status": "unverified"},
                   {"press": "hold", "text": "Autoland", "actions": ["v_autoland"],
                    "modes": dict.fromkeys(every, "live"), "status": "trial"}]
    row["actions"] = [a for a in row["actions"] if a["action"] != "v_toggle_docking_request"] + [
        {"part": "primary", "map": "spaceship_docking", "action": "v_toggle_docking_request", "label": "Docking (Initiate)",
         "activation": "tap"}]
    return row


JOBS_ROW = _jobs_row()

# Installed before the page's script: the page's rig.json with JOBS_ROW in place of the row of its id
# (counted in window.__jobsRow).
JOBS_STUB = r"""
(() => {
  const row = %s, f = window.fetch;
  window.__jobsRow = 0;
  window.fetch = function (u) {
    const r = f.apply(this, arguments);
    if (!String(u).endsWith("/rig/rig.json")) return r;
    return r.then((x) => x.json()).then((j) => {
      j.rows = j.rows.map((o) => (o.id === row.id ? (window.__jobsRow += 1, row) : o));
      return new Response(JSON.stringify(j), { status: 200, headers: { "Content-Type": "application/json" } });
    });
  };
})();
""" % json.dumps(JOBS_ROW)

# the opened row's tap and hold lines: [tag, text, whether a trial mark follows]
JOB_LINES = r"""
Array.from(document.querySelectorAll('.rig .rr--sel[data-key=%s] .rr__v')).map((v) => [v.querySelector('.rr__t').textContent,
  v.querySelector('.rr__vt').textContent, !!(v.nextElementSibling && v.nextElementSibling.matches('.rmk--trial'))])
  .filter((x) => x[0] === "tap" || x[0] === "hold")
"""


@contextlib.contextmanager
def jobs_page(case):
    """For an ActionsInTheBrowser test: `case.page` is, for the block's length, a page of the class's
    scene whose rig.json holds JOBS_ROW, left as setUp leaves the shared page, and ROWS holds JOBS_ROW
    for the test's own expectations."""
    p = case.edge.new_page(case.scene.url, before=(JOBS_STUB,))
    case.page = p
    try:
        case.assertTrue(p.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20))
        p.click("#sw-rig")
        case.assertTrue(p.wait("window.scdash.rig() !== null", 20))
        case.assertEqual(p.js("window.__jobsRow"), 1, "the fixture row was not served")
        case.setUp()
        with mock.patch.dict(ROWS, {JOBS_ROW["id"]: JOBS_ROW}):
            yield p
    finally:
        del case.page
        p.close()
        case.edge.browser.call("Target.closeTarget", {"targetId": p.target_id})


class TheLayoutHelpersInOrder(unittest.TestCase):
    """Review T148's second round: rigChoose and its comment were put between rigApart's comment and
    rigApart. Each of the floor's helpers has its own comment straight above it (app.js read as text)."""

    def test_each_helper_s_comment_is_above_it(self):
        for name, opening in (("rigMarkSize", "A number's mark as fit() draws it"),
                              ("rigGap", "The px between two marks"),
                              ("rigApart", "The smallest scale at which two marks keep"),
                              ("rigChoose", "How a page is laid out in the terminal-on shape")):
            before = APP_JS[:APP_JS.index("  function %s(" % name)].rstrip()
            self.assertTrue(before.endswith("*/"), "%s has no comment straight above it" % name)
            comment = before[before.rindex("/*") + 2:].strip()
            self.assertTrue(comment.startswith(opening), "the comment above %s: %r" % (name, comment[:60]))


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
        # a bound action whose mark is its job's (on JOBS_ROW, the fixture: the job's draws a mark, the
        # row's none), and one whose mark is its variant's, each unlike its row's
        self.assertEqual(act("spaceship_movement", "v_autoland")["row"], JOBS_ROW["id"])
        hold = next(j for j in JOBS_ROW["jobs"] if "v_autoland" in j["actions"])
        self.assertNotEqual(JOBS_ROW.get("status") in MARKS, hold.get("status") in MARKS)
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

# a closed action's row is one line: its hint is cut or left out, never under the name (it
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
    """Is a rail entry dimmed under filter `f`: a ship group dead in that mode,
    or under Flight dead in all three of its modes; unknown or unrecorded never."""
    if g["scope"] != "ship" or not g.get("modes") or f == "all":
        return False
    live = RIG["live_modes"][f]
    return bool(live) and all(m in g["modes"]["dead"] for m in live)


def act_mark(g, a):
    """The status a bound action's mark shows: its own job's, else its variant's,
    else its row's; None for no mark (and for a status that draws none: since T221 all but trial)."""
    s = _act_status(g, a)
    return s if s in MARKS else None


def _act_status(g, a):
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
@browser_gate.real_browser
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
        with jobs_page(self) as p:                                     # the AP key with a tap and a hold (JOBS_ROW)
            a = act("spaceship_movement", "v_autoland")
            row = ROWS[a["row"]]
            sel = act_sel("spaceship_movement", "v_autoland")
            self.assertEqual(p.js("document.querySelector(%s).textContent" % json.dumps(sel + " .rr__n")), row["label"])
            self.assertIn("Throttle · ", p.js("document.querySelector(%s).textContent" % json.dumps(sel + " .rr__h")))
            tags = p.js("Array.from(document.querySelectorAll(%s)).map((n) => n.textContent)" % json.dumps(sel + " .rr__tag"))
            self.assertEqual(tags, ["hold"])                           # its job on the AP key is the hold
            # its job (the hold, Autoland) is a trial in the fixture and the row is not: the job's mark
            self.assertEqual(row["jobs"][[j["press"] for j in row["jobs"]].index("hold")]["status"], "trial")
            self.assertNotIn(row["status"], MARKS)
            self.assertTrue(p.js("!!document.querySelector(%s)" % json.dumps(sel + " .rmk--trial")), "no mark for a trial job")
            text = self.open("spaceship_movement", "v_autoland")
            self.assertIn("spaceship_movement / v_autoland", text)
            p.click(sel + " .rchip")
            self.assertTrue(p.wait("window.scdash.rig().state.page === %s" % json.dumps(row["view"]), 5))
            self.assertEqual(self.state()["sel"], row["id"])
            self.assertTrue(p.js("!!document.querySelector('.rig .rr--sel[data-key=%s]')" % json.dumps(row["id"])))
            # opened, the row says each half of the key, the hold with its mark
            self.assertEqual(p.js(JOB_LINES % json.dumps(row["id"])),
                             [[j["press"], j["text"], j["status"] == "trial"] for j in row["jobs"]])
            self.settle()
            self.go_find()
            self.assertEqual(self.state()["list"], "actions")          # the choice is kept
            p.js("document.querySelector(%s).click()" % json.dumps(sel))   # closed again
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
        # its name in the second text color, not the normal one a ship group's unbound row has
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

    def test_a_dimmed_entry_is_at_70_percent(self):
        """Under Mining or Salvage a ship group dead in that mode is dimmed; under Flight only one
        dead in all three of its modes; a mode not known is never dead. At .70,
        the user's choice of 2026-12-01 (.55 was under 3:1: review T064, round 2; the contrast is
        test_page_static's)."""
        ship = [g for g in LIST["groups"] if g["scope"] == "ship" and g["actions"]]
        flight = RIG["live_modes"]["flight"]
        # the list has the cases that tell the rule apart: dead in some of Flight's modes only, and modes not known
        self.assertTrue(any(g.get("modes") and 0 < len(set(g["modes"]["dead"]) & set(flight)) < len(flight) for g in ship))
        self.assertTrue(any(g.get("modes") and "mining" in g["modes"]["unknown"] for g in ship))
        for f in ("mining", "salvage", "flight", "all"):
            self.mode(f)
            op = {e: o for e, _, _, o in self.drawn()["rail"]}
            for g in ship:
                self.assertEqual(op["g:" + g["id"]], "0.7" if act_dead(g, f) else "1", (f, g["id"]))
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

    def test_the_actions_list_keeps_its_one_line_hints(self):
        """RC-K5 (plan T395): a control's name in a part's page is never cut since T395, and an
        action's hint (`.ar .rr__h`), which took its one-line rule from the same base rule, keeps it:
        closed, on one line, clipped with an ellipsis, flex 1 1 6em; opened, as it was before T395
        (the values read on the tree before the change)."""
        p = self.page
        read = ("(() => { const n = document.querySelector(%s); if (!n) return null; const c = getComputedStyle(n);"
                " return [c.whiteSpace, c.overflowX, c.textOverflow, c.flexGrow, c.flexShrink, c.flexBasis, c.minWidth,"
                " c.maxWidth, c.fontSize, c.lineHeight, c.overflowWrap]; })()")
        first = ".rig .act__list .ar:not(.rr--sel) .rr__h"
        closed = p.js(read % json.dumps(first))
        gid, aid = p.js("document.querySelector(%s).closest('.ar').dataset.act" % json.dumps(first)).split("/", 1)
        self.open(gid, aid)
        opened = p.js(read % json.dumps(act_sel(gid, aid) + ".rr--sel .rr__h"))
        self.assertEqual((closed, opened),
                         (["nowrap", "hidden", "ellipsis", "1", "1", "108px", "108px", "max-content", "18px", "20px", "normal"],
                          ["normal", "hidden", "ellipsis", "1", "1", "108px", "0px", "max-content", "18px", "20px", "anywhere"]))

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
        a.update(id="constructor", label="constructor", act="constructor", keys={"kb": ["constructor"], "mouse": ["__proto__"]},
                 inputs=[{"dev": "kb", "raw": "constructor", "parts": ["constructor"], "src": "stock"},     # stage P3: the keys in force
                         {"dev": "mouse", "raw": "__proto__", "parts": ["__proto__"], "src": "stock"}])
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
                             "Keyboard constructor")
            labels = page.js("Array.from(document.querySelectorAll('.rig .act__list .ar .rr__f')).map((n) => n.textContent)")
            self.assertEqual(sorted(labels), ["constructor · constructor", "constructor · constructor_too"])
            self.open("valueOf", "constructor", page)
            lines = self.lines("valueOf", "constructor", page)
            self.assertEqual(lines["Press"], "constructor")
            self.assertEqual(lines["Keys"], "constructor__proto__")       # stage P3: the builder's words, as presses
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
        self.assertEqual(self.page.js("document.querySelector(%s).textContent" % json.dumps(sel + " .rr__h")), "Mouse up / down")
        self.open("spaceship_movement", "v_pitch_mouse")
        lines = self.lines("spaceship_movement", "v_pitch_mouse")
        self.assertEqual(lines["Keys"], "Mouse up / down")            # stage P3: the builder's words (KY-V26)
        self.assertEqual(lines["Press"], "The game's file gives it no press, hold or release trigger. It takes an analog value (an axis).")
        self.close_open()
        self.open("spaceship_movement", "v_ifcs_vector_decoupling_toggle")
        self.assertEqual(self.lines("spaceship_movement", "v_ifcs_vector_decoupling_toggle")["Keys"], "BtapCtap")   # pad first (KY-V2)
        self.close_open()
        # the game's "mouse1_2" (Melee - Block on foot) names the mouse too: once
        self.assertEqual(act("player", "melee_block")["keys"], {"mouse": ["mouse1_2"]})
        self.entry("off")
        self.assertEqual(self.page.js("document.querySelector(%s).textContent" % json.dumps(act_sel("player", "melee_block") + " .rr__h")),
                         "Left + right mouse buttons")
        self.open("player", "melee_block")
        self.assertEqual(self.lines("player", "melee_block")["Keys"], "Left + right mouse buttonshold")   # the cap, then its tag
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
        alt["_meta"]["removed"] = []             # stage C2: else "Gone since build ..." ends the list too (ActionStatesInTheBrowser)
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

    # ---- rules the stage's first tests did not hold (the mutations of review T064)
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
        when nothing is new."""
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
        gamepad group the two that touch the stick first."""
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
        """A bound action's mark is its own job's (the AP key's hold in JOBS_ROW, a trial on a row whose
        own status draws none), else its variant's (the right hat's mining module), else its row's."""
        with jobs_page(self) as p:
            marks = dict(p.js("Array.from(document.querySelectorAll('.rig .act__list .ar--bound')).map((n) => [n.dataset.act,"
                              " ((n.querySelector('.rmk') || {}).className || '').split(' ').filter((c) => /^rmk--/.test(c) && c !== 'rmk--bare').map((c) => c.slice(5))[0] || null])"))
            bound = [(g, a) for g in LIST["groups"] if g["scope"] == "ship" for a in g["actions"] if a["state"] == "bound"]
            self.assertTrue(bound)
            self.assertEqual(marks["spaceship_movement/v_autoland"], "trial")     # the job's case is there
            for g, a in bound:
                self.assertEqual(marks["%s/%s" % (g["id"], a["id"])], act_mark(g, a), a["id"])

    def test_typed_text_finds_by_every_field_in_every_part_and_the_keys_count_it(self):
        """Every word in the label, internal name, description, group, or a bound control's label,
        place and group; a number finds the actions on that button; all three parts."""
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
        """Two columns from a list width of 1040 px, and an opened action takes the whole width."""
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
            # Find drawn on Controls with nothing typed: the list is not wanted yet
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


# ---- the Actions list in a frame drawn smaller or larger (stage S2;
# the review T076, F2, whose probe p3_rail.py these steps are)

# Where box b is in box a, in the frame's own lengths: [b's top below a's top, b's bottom above a's
# bottom] (negative: out of sight).
ACT_INSIDE = ("(() => { const a = document.querySelector(%s).getBoundingClientRect(), b = document.querySelector(%s).getBoundingClientRect(),"
              " s = document.getElementById('stage'), k = s.getBoundingClientRect().width / s.offsetWidth;"
              " return [(b.top - a.top) / k, (a.bottom - b.bottom) / k]; })()")


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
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


# ---- the list's states (stage C2)
# What the service says of the list (`service.actions`) and the running game's build
# (`state.session.version`) are set in the page's own copy of each message: ACT_STUB wraps the
# page's EventSource ahead of its script, writes the test's block and version into every message,
# and can deliver the last one again with new ones. So every state is made, the service's
# start-up ones included, and nothing about the service is changed. It also counts the page's
# fetches of the list. Three states are also made by the service itself, with the stand-in
# builder (ActionStepInTheBrowser below).
ACT_STUB = r"""
(() => {
  const Real = window.EventSource;
  const ctl = window.__actStub = { block: undefined, version: undefined, last: null, deliver: null, fetches: 0, hold: 0 };
  const rewrite = (data) => {
    if (ctl.block === undefined && ctl.version === undefined) return data;
    let p;
    try { p = JSON.parse(data); } catch (e) { return data; }
    if (ctl.block !== undefined && p.service) { if (ctl.block === null) delete p.service.actions; else p.service.actions = ctl.block; }
    if (ctl.version !== undefined && p.state && p.state.session) p.state.session.version = ctl.version;
    return JSON.stringify(p);
  };
  function Stub(url, opts) {
    const es = new Real(url, opts), add = es.addEventListener.bind(es);
    es.addEventListener = (type, fn, o) => {
      if (type !== "state") return add(type, fn, o);
      ctl.deliver = () => { if (ctl.last !== null) fn(new MessageEvent("state", { data: rewrite(ctl.last) })); };
      return add(type, (e) => { ctl.last = e.data; fn(new MessageEvent("state", { data: rewrite(e.data) })); }, o);
    };
    return es;
  }
  Stub.prototype = Real.prototype;
  Stub.CONNECTING = Real.CONNECTING; Stub.OPEN = Real.OPEN; Stub.CLOSED = Real.CLOSED;
  window.EventSource = Stub;
  ctl.set = (block, version) => {
    if (block !== "keep") ctl.block = block;
    if (version !== "keep") ctl.version = version;
    if (ctl.deliver) ctl.deliver();
    return true;
  };
  const f = window.fetch;
  // the list's fetches counted, and its answer held `hold` ms when the test sets it
  window.fetch = function (u) {
    const r = f.apply(this, arguments);
    if (!String(u).endsWith("/rig/actions.json")) return r;
    ctl.fetches += 1;
    const ms = ctl.hold;
    return ms > 0 ? r.then((x) => new Promise((ok) => setTimeout(() => ok(x), ms))) : r;
  };
})();
"""

# what the Actions list's states draw: the source line, the notices, the pane in the list's place
ACT_STATE = r"""
(() => {
  const s = document.querySelector(".rig .act__src"), use = s && s.querySelector("use");
  const pane = document.querySelector(".rig .find .act__pane");
  return {
    src: s ? [s.textContent, s.classList.contains("act__src--warn"), use ? use.getAttribute("href") : null, s.title] : null,
    notes: Array.from(document.querySelectorAll(".rig .act__note")).map((n) => [n.classList.contains("act__note--bad") ? "bad" : "warn",
             n.querySelector("use").getAttribute("href"), n.querySelector(".act__note-t").textContent]),
    pane: pane ? [pane.className, Array.from(pane.querySelectorAll("p")).map((p) => p.textContent), pane.querySelectorAll("button").length] : null,
    rows: document.querySelectorAll(".rig .act__list .ar").length,
    fetches: window.__actStub ? window.__actStub.fetches : null,
  };
})()
"""

ACT_REASONS = {
    "no-game": "Data.p4k was not found",
    "no-zstd": "Python has no zstd decoder (install the zstandard package)",
    "no-rig": "the rig reference's data is missing or of another version",
    "no-profile": "MOZA.xml could not be read",
    "no-builder": "tools/gamedata.py was not found",
    "busy": "the game's files were being changed while they were read (a patch, perhaps)",
    "timeout": "reading the game's files took longer than 30 seconds and was given up",
    "error": "the reader failed; the service's log has the detail",
}
ACT_DAY = "Jan 2, 2035"                          # ACT_TODAY as the page writes it
# the notices are seen: the first one whole in its box at its own height, and a few (up to three) all
# whole with no scroll (C2's first captures: the box shrank to 2 px beside the list)
ACT_NOTES_SEEN = r"""
(() => {
  const box = document.querySelector('.rig .act__notes');
  if (!box || !box.children.length) return "";
  const b = box.getBoundingClientRect(), f = box.firstElementChild.getBoundingClientRect();
  if (f.height < 30 || f.top < b.top - 1 || f.bottom > b.bottom + 1) return "the first notice is not whole: " + Math.round(f.height) + " px, box " + Math.round(b.height) + " px";
  if (box.children.length <= 3 && box.scrollHeight > box.clientHeight + 1) return "a few notices scroll: " + box.scrollHeight + " in " + box.clientHeight;
  return "";
})()
"""
# under 860 px the section scrolls: the source line brought into sight, as a reader scrolls to it
ACT_TO_SOURCE = "document.querySelector('.rig .act__src').scrollIntoView({block: 'nearest'})"


def act_block(state, rev=0, has_list=True, reason=None):
    """A `service.actions` block (STATE.md) for the test list."""
    return {"state": state, "rev": rev, "has_list": has_list, "build": LOG_BUILD if has_list else None,
            "generated": ACT_TODAY.isoformat() if has_list else None, "reason": reason}


def act_problems():
    """One problem of every kind the builder writes, and one of a kind it does not."""
    return [{"kind": "unknown", "map": "spaceship_movement", "action": "v_x", "inputs": ["js2_button9"]},
            {"kind": "no-row", "map": "spaceship_movement", "action": "v_y", "inputs": ["js1_button44"]},
            {"kind": "wrong-map", "map": "spaceship_view", "action": "v_z", "inputs": ["js1_button3"], "defined_in": ["seat_general"]},
            {"kind": "multi-bind", "map": "spaceship_movement", "action": "v_m", "inputs": ["js2_rotz", "kb1_s", "js1_button29"]},
            {"kind": "other-device", "map": "spaceship_movement", "action": "v_m", "inputs": ["js2_rotz", "kb1_s", "js1_button29"]},
            {"kind": "multi-bind", "map": "spaceship_movement", "action": "v_autoland", "inputs": ["js2_button10", "js1_ "]},
            {"kind": "other-device", "map": "spaceship_movement", "action": "v_c", "inputs": ["kb1_c", "js1_ "]},
            {"kind": "other-device", "map": "spaceship_movement", "action": "v_o", "inputs": [""]},
            {"kind": "extra-default", "map": "spaceship_targeting", "action": "v_e", "inputs": ["button3", "lalt+button4"]},
            {"kind": "unchecked", "map": "spaceship_movement", "action": "v_u", "inputs": ["js2_button2"]},
            # stage P3 (review T802, finding 6): every other kind the actions list can send, worded
            {"kind": "multi-bind", "map": "spaceship_movement", "action": "v_g", "inputs": ["js1_button3", "gp1_a", "gp1_ "]},
            {"kind": "saved-unread", "map": "spaceship_movement", "action": "v_s1", "inputs": ["zz1_c"]},
            {"kind": "saved-unknown", "map": "spaceship_movement", "action": "v_s2", "inputs": ["kb1_x"]},
            {"kind": "unworded-key", "token": "NP_ODD", "dev": "kb"},
            {"kind": "more", "of": "saved-unread", "count": 37},
            {"kind": "list-unknown", "map": "spaceship_hud", "action": "v_gone", "where": "activities.travel.first"},
            {"kind": "list-unknown", "map": "", "action": "", "where": "tools", "tool": "grin_odd_01", "key": "item_Namegrin_odd_01"},
            {"kind": "list-unworded", "map": "vehicle_general", "action": "v_x", "where": "contexts.ground"},
            {"kind": "lists-unread", "why": "damaged"},
            {"kind": "<b>odd</b>", "map": "spaceship_movement", "action": "v_w", "inputs": ["js1_button1"]}]


ACT_PROBLEM_TEXT = [
    "MOZA.xml binds js2 button9 to spaceship_movement / v_x, which this build of the game does not have. That binding is dead.",
    "MOZA.xml binds js1 button44 to spaceship_movement / v_y, which the rig reference has no control for: its data is older than the profile.",
    "MOZA.xml binds js1 button3 to spaceship_view / v_z, but this build of the game has that action in seat_general. The game drops a "
    "binding filed in another group: that binding is dead.",
    "MOZA.xml gives spaceship_movement / v_m more than one joystick input (js2 rotz, kb1 s, js1 button29). The game keeps one input of each "
    "device type for an action: of the joystick ones, the last, js1 button29.",
    # review T133, F1: the pair the builder writes for one action bound to both kinds; F2: a clear kept last
    "MOZA.xml binds spaceship_movement / v_m to kb1 s as well, which is not a joystick input; the action's joystick slot holds js1 button29.",
    "MOZA.xml gives spaceship_movement / v_autoland more than one joystick input (js2 button10, a clear of js1). The game keeps one input "
    "of each device type for an action: of the joystick ones, the last, a clear, which empties the slot (and removes a game default it had).",
    "MOZA.xml binds spaceship_movement / v_c to kb1 c as well, which is not a joystick input; the action's joystick slot holds a clear "
    "(the slot is emptied).",
    "MOZA.xml binds spaceship_movement / v_o to an empty input, which is not a joystick input: the action's joystick slot stays as the game has it.",
    "The game gives spaceship_targeting / v_e more than one joystick default, or one with a modifier (button3, lalt+button4): the list takes "
    "the first plain one as its default on joystick 1.",
    "MOZA.xml binds js2 button2 to spaceship_movement / v_u, which the list kept from the last build does not hold: the game's files could not "
    "be read, so it is not checked.",
    "MOZA.xml gives spaceship_movement / v_g more than one gamepad input (js1 button3, gp1 a, a clear of gp1). The game keeps one input of "
    "each device type for an action: of the gamepad ones, the last, a clear, which empties the slot.",
    "The game's saved profile rebinds spaceship_movement / v_s1 to zz1 c, with a device prefix this page does not know or an input over 100 "
    "characters. That rebind is not applied here, so the keys shown for this action may not be the game's.",
    "The game's saved profile rebinds spaceship_movement / v_s2 (kb1 x), which this build of the game does not have in that group. That "
    "rebind is not shown.",
    "The keyboard key the game names NP_ODD has no words in the list's tables, so it is shown as the game writes it.",
    "And 37 more rebinds of the game's saved profile with a device prefix this page does not know, or an input over 100 characters, not listed.",
    "The hand table names spaceship_hud / v_gone in activities.travel.first, which this build of the game does not have. That entry is left out.",
    "The hand table names the hand tool grin_odd_01, whose name this build of the game does not have. It is left out of the Hand tools page.",
    "In the hand table's contexts.ground, vehicle_general / v_x has a key but neither a menu name nor words of its own. It is left out of "
    "that list.",
    "The hand table could not be read (damaged), so the list has none of the Keyboard only, Ground vehicle, Hand tools and On foot pages' lists.",
    "MOZA.xml: a problem with spaceship_movement / v_w (js1 button1) of a kind this page does not know: <b>odd</b>.",
]


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class ActionStatesInTheBrowser(unittest.TestCase):
    """The list's states, each said in the page's copy of the service's messages (ACT_STUB), on a real
    instance serving the test list. One page per test: what the page fetched and when is part of
    each state."""

    @classmethod
    def setUpClass(cls):
        cls.scene = ActScene(act_load()).start()
        cls.target = cls.scene.inst.data / "rig" / "actions.json"
        cls.saved = cls.target.read_bytes()
        cls.edge = None
        try:
            cls.edge = T.Edge(T.find_edge())
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    def tearDown(self):
        self.target.write_bytes(self.saved)

    @contextlib.contextmanager
    def page(self, block="keep", version="keep", listing=None, size=(1920, 1080, "on"), actions=True):
        """A page whose messages say `block` and `version` from the first one ("keep": what the
        service sends), on Find, on the Actions list when `actions`. `listing` is written over the
        service's list for it (tearDown puts it back)."""
        if listing is not None:
            self.write(listing)
        init = "(() => { const s = window.__actStub;%s%s })();" % (
            "" if block == "keep" else " s.block = %s;" % json.dumps(block),
            "" if version == "keep" else " s.version = %s;" % json.dumps(version))
        p = self.edge.new_page(self.scene.url, before=(ACT_STUB, init))
        try:
            p.size(size[0], size[1])
            self.assertTrue(p.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20))
            p.js("document.documentElement.dataset.terminal = %s" % json.dumps(size[2]))
            p.click("#sw-rig")
            self.assertTrue(p.wait("window.scdash.rig() !== null", 20))
            p.click('.rig .tab[data-page="find"]')
            self.assertTrue(p.wait("window.scdash.rig().state.page === 'find'", 5))
            time.sleep(T.SETTLE)
            if actions:
                self.to_list(p, "actions")
            yield p
        finally:
            p.close()
            self.edge.browser.call("Target.closeTarget", {"targetId": p.target_id})

    # helpers
    def write(self, listing):
        self.target.write_text(json.dumps(listing), encoding="utf-8")

    def say(self, p, block="keep", version="keep"):
        """The last message again, saying `block` and `version`."""
        p.js("window.__actStub.set(%s, %s)" % (json.dumps(block), json.dumps(version)))
        time.sleep(0.3)

    def drawn(self, p):
        return p.js(ACT_STATE)

    def to_list(self, p, which):
        if p.js("window.scdash.rig().state.list") != which:
            p.click('.rig .seg__b[data-list="%s"]' % which)
            self.assertTrue(p.wait("window.scdash.rig().state.list === %s" % json.dumps(which), 5))
            time.sleep(T.SETTLE)

    def type(self, p, text):
        p.js("(() => { const i = document.querySelector('.rig .find__in'); i.value = %s; i.dispatchEvent(new Event('input')); })()" % json.dumps(text))
        self.assertTrue(p.wait("window.scdash.rig().state.q === %s" % json.dumps(text), 5))
        time.sleep(T.SETTLE)

    def click(self, p, selector):
        p.js("document.querySelector(%s).scrollIntoView({block: 'nearest'})" % json.dumps(selector))
        p.click(selector)
        time.sleep(T.SETTLE)

    def listed(self, p):
        self.assertTrue(p.wait("!!document.querySelector('.rig .act__list .ar')", 15), self.drawn(p))

    def controls_work(self, p):
        """The Controls list is the rig's, whatever the Actions list's state, and finds by number."""
        self.to_list(p, "controls")
        self.assertEqual(p.js("document.querySelectorAll('.rig .find .rr').length"), len(RIG["rows"]))
        self.type(p, "29")
        self.assertTrue(p.js("Array.from(document.querySelectorAll('.rig .find .rr')).some((n) => n.dataset.key === 'js1-29')"))
        self.type(p, "")
        self.to_list(p, "actions")

    def plain(self):
        return "Game files · build " + LOG_BUILD

    # the first table of states
    def test_checking_then_building_without_a_list_then_ready_fetches_only_once_there_is_one(self):
        with self.page(block=act_block("checking", has_list=False)) as p:
            self.assertTrue(p.wait("!!document.querySelector('.rig .act__pane.rig__wait')", 10), self.drawn(p))
            d = self.drawn(p)
            self.assertEqual(d["pane"][1:], [[], 0])
            self.assertEqual(p.js("document.querySelector('.rig .act__pane').textContent"), "Reading the game's actions…")
            self.assertEqual(d["fetches"], 0, "fetched while the service has no list")
            self.controls_work(p)
            self.assertEqual(self.drawn(p)["fetches"], 0, "typing on Controls fetched while the service has no list")
            self.say(p, act_block("building", has_list=False))
            d = self.drawn(p)
            self.assertEqual((d["fetches"], d["rows"], p.js("document.querySelector('.rig .act__pane').textContent")),
                             (0, 0, "Reading the game's actions…"))
            self.say(p, act_block("ready", rev=1))
            self.listed(p)
            d = self.drawn(p)
            self.assertEqual(d["fetches"], 1)
            self.assertEqual(d["src"][:3], [self.plain(), False, None])
            self.assertEqual(d["notes"], [])
            self.assertEqual(p.js("window.scdash.rig().actions.rev"), 1)

    def test_building_with_a_list_then_a_new_rev_fetches_again_and_keeps_what_still_exists(self):
        with self.page(block=act_block("building")) as p:
            self.listed(p)
            d = self.drawn(p)
            self.assertEqual(d["src"][:3], ["Checking against the game's files…", False, None])
            self.assertIn("checking this list against the game's files", d["src"][3])
            self.assertEqual((d["notes"], d["fetches"]), ([], 1))
            # a group, a key, an open action
            self.click(p, '.rig .rail__b[data-entry="g:spaceship_movement"]')
            self.click(p, '.rig .akey[data-key="unbound"]')
            self.click(p, act_sel("spaceship_movement", "v_ifcs_toggle_esp") + " .rr__n")
            self.assertEqual(p.js("window.scdash.rig().state.asel"), "spaceship_movement/v_ifcs_toggle_esp")
            # the service replaces the list: one label renamed
            new = copy.deepcopy(LIST)
            esp = next(a for g in new["groups"] if g["id"] == "spaceship_movement" for a in g["actions"] if a["id"] == "v_ifcs_toggle_esp")
            esp["label"] = "E.S.P. as the new list names it"
            self.write(new)
            self.say(p, act_block("ready", rev=1))
            self.assertTrue(p.wait("document.querySelector(%s) && document.querySelector(%s).textContent.includes('as the new list names it')"
                                   % ((json.dumps(act_sel("spaceship_movement", "v_ifcs_toggle_esp")),) * 2), 10), self.drawn(p))
            s = p.js("window.scdash.rig().state")
            self.assertEqual((s["grp"], s["key"], s["asel"], s["list"]), ("g:spaceship_movement", "unbound", "spaceship_movement/v_ifcs_toggle_esp", "actions"))
            self.assertTrue(p.js("!!document.querySelector(%s)" % json.dumps(act_sel("spaceship_movement", "v_ifcs_toggle_esp") + ".rr--sel")))
            d = self.drawn(p)
            self.assertEqual((d["fetches"], d["src"][0]), (2, self.plain()))
            # text typed, an entry clicked (which closes the open action, as in C1), the action opened
            # again; then a list without the open action
            self.type(p, "toggle")
            self.click(p, '.rig .rail__b[data-entry="g:spaceship_movement"]')
            self.click(p, act_sel("spaceship_movement", "v_ifcs_toggle_esp") + " .rr__n")
            s = p.js("window.scdash.rig().state")
            self.assertEqual((s["qgrp"], s["asel"]), ("g:spaceship_movement", "spaceship_movement/v_ifcs_toggle_esp"))
            newer = copy.deepcopy(new)
            g = next(g for g in newer["groups"] if g["id"] == "spaceship_movement")
            g["actions"] = [a for a in g["actions"] if a["id"] != "v_ifcs_toggle_esp"]
            self.write(newer)
            self.say(p, act_block("ready", rev=2))
            self.assertTrue(p.wait("window.__actStub.fetches === 3 && !window.scdash.rig().actions.loading", 10), self.drawn(p))
            s = p.js("window.scdash.rig().state")
            self.assertEqual((s["q"], s["qgrp"], s["key"], s["asel"]), ("toggle", "g:spaceship_movement", "unbound", None))
            self.assertEqual(p.js("document.querySelector('.rig .find__in').value"), "toggle")
            # a group the next list does not have: All ship groups
            self.type(p, "")
            gone = copy.deepcopy(newer)
            gone["groups"] = [g for g in gone["groups"] if g["id"] != "spaceship_movement"]
            self.write(gone)
            self.say(p, act_block("ready", rev=3))
            self.assertTrue(p.wait("window.__actStub.fetches === 4 && !window.scdash.rig().actions.loading", 10), self.drawn(p))
            s = p.js("window.scdash.rig().state")
            self.assertEqual((s["grp"], s["key"]), ("ship", "unbound"))
            self.assertEqual(p.js("document.querySelector('.rig .rail__b[aria-current=\"true\"]').dataset.entry"), "ship")
            # the same rev again fetches nothing
            self.say(p, act_block("ready", rev=3))
            time.sleep(0.5)
            self.assertEqual(self.drawn(p)["fetches"], 4)
            # a new list that cannot be read is not drawn as the old one: the pane, with Try again
            bad = copy.deepcopy(gone)
            bad["_meta"]["schema"] = 2
            self.write(bad)
            self.say(p, act_block("ready", rev=4))
            self.assertTrue(p.wait("!!document.querySelector('.rig .act__pane.rig__fail')", 10), self.drawn(p))
            self.assertEqual(self.drawn(p)["rows"], 0)
            self.write(gone)
            time.sleep(T.SETTLE)
            p.click(".rig .act__pane .pbtn")
            self.listed(p)
            self.assertEqual(p.js("window.scdash.rig().state.key"), "unbound")

    def test_with_text_typed_controls_say_how_many_match(self):
        """Review T064, round 2: with the count gone from Find's bar (C1's fix F3), nothing said how
        many controls match ("25 of 96"). The list's head says it now; nothing with no text, and
        nothing over "Nothing on the rig matches"."""
        with self.page(actions=False) as p:
            self.assertFalse(p.js("!!document.querySelector('.rig .find__tally')"))
            for q in ("hat", "29", "throttle"):
                self.type(p, q)
                n = p.js("new Set(Array.from(document.querySelectorAll('.rig .find__list .rr:not(.ar)')).map((r) => r.dataset.key)).size")
                self.assertGreater(n, 0, q)
                self.assertEqual(p.js("document.querySelector('.rig .find__list').firstElementChild.textContent"),
                                 "%d of %d controls %s “%s”" % (n, len(RIG["rows"]), "matches" if n == 1 else "match", q))
            self.type(p, "zzzz")
            self.assertFalse(p.js("!!document.querySelector('.rig .find__tally')"))
            self.assertIn("Nothing on the rig matches", p.js("document.querySelector('.rig .find__list').textContent"))
            self.type(p, "")
            self.assertFalse(p.js("!!document.querySelector('.rig .find__tally')"))

    def test_ready_and_no_word_from_the_service_draw_the_list_as_the_game_s(self):
        for block in (act_block("ready"), None):
            with self.page(block=block) as p:
                self.listed(p)
                d = self.drawn(p)
                self.assertEqual((d["src"][:3], d["notes"], d["fetches"]), ([self.plain(), False, None], [], 1), block)

    def test_failed_with_a_list_says_not_checked_and_why_for_each_reason(self):
        with self.page(block=act_block("failed", reason="no-game")) as p:
            self.listed(p)
            for word, why in list(ACT_REASONS.items()) + [("constructor", ACT_REASONS["error"]), ("", ACT_REASONS["error"])]:
                self.say(p, act_block("failed", reason=word))
                d = self.drawn(p)
                self.assertEqual(d["src"][:3], ["Not checked · build " + LOG_BUILD, True, "#i-warn"], word)
                self.assertEqual(d["notes"], [["warn", "#i-warn", "The list could not be checked when the dashboard started: %s. This is the "
                                                                 "list read from build %s on %s." % (why, LOG_BUILD, ACT_DAY)]], word)
                self.assertEqual(p.js(ACT_NOTES_SEEN), "", word)
                self.assertGreater(d["rows"], 0)
            self.assertEqual(self.drawn(p)["fetches"], 1, "a new word with the same rev fetched the list again")
            self.controls_work(p)

    def test_failed_without_a_list_is_a_pane_with_no_button_and_fetches_nothing(self):
        with self.page(block=act_block("failed", has_list=False, reason="no-game")) as p:
            self.assertTrue(p.wait("!!document.querySelector('.rig .act__pane--none')", 10), self.drawn(p))
            for word, why in ACT_REASONS.items():
                self.say(p, act_block("failed", has_list=False, reason=word))
                d = self.drawn(p)
                self.assertEqual(d["pane"][1:], [["The game's actions could not be read", why[0].upper() + why[1:] + ".",
                                                  "It is tried again when the dashboard's service next starts."], 0], word)
                self.assertEqual(p.js("document.querySelectorAll('.rig .find button:not(.seg__b)').length"), 0, "a button in the pane")
            self.assertEqual(self.drawn(p)["fetches"], 0)
            self.controls_work(p)
            self.assertEqual(self.drawn(p)["fetches"], 0)

    def test_a_list_of_another_schema_is_the_failed_fetch_pane_and_controls_work(self):
        alt = copy.deepcopy(LIST)
        alt["_meta"]["schema"] = 2
        with self.page(listing=alt) as p:
            self.assertTrue(p.wait("!!document.querySelector('.rig .act__pane.rig__fail')", 15), self.drawn(p))
            d = self.drawn(p)
            self.assertIn("could not be loaded", " ".join(d["pane"][1]))
            self.assertEqual(d["pane"][2], 1, "Try again")
            self.assertEqual(d["fetches"], 2)                 # the fetch and its one retry
            self.controls_work(p)
            # a new rev with a list of schema 1 is fetched by itself (the scene's own step made rev 1)
            self.write(LIST)
            self.say(p, act_block("ready", rev=7))
            self.listed(p)
            self.assertEqual(self.drawn(p)["fetches"], 3)

    # the second table of states
    def test_another_build_of_the_game_is_out_of_date_except_while_the_list_is_checked(self):
        stale = ["warn", "#i-warn", "The game is now build 4.11.0.999. This list was read from build %s: actions may have been added, "
                 "renamed or removed since. It is checked again when the dashboard's service next starts." % LOG_BUILD]
        with self.page(block=act_block("ready"), version="4.11.0.999") as p:
            self.listed(p)
            d = self.drawn(p)
            self.assertEqual(d["src"][:3], ["Out of date · build " + LOG_BUILD, True, "#i-warn"])
            self.assertEqual(d["notes"], [stale])
            self.say(p, act_block("building"))
            d = self.drawn(p)
            self.assertEqual((d["src"][0], d["notes"]), ("Checking against the game's files…", []))
            self.say(p, act_block("failed", reason="busy"))
            d = self.drawn(p)
            self.assertEqual(d["src"][0], "Not checked · build " + LOG_BUILD)
            self.assertEqual([n[0] for n in d["notes"]], ["warn", "warn"])
            self.assertEqual(d["notes"][1], stale)
            self.say(p, act_block("ready"), LOG_BUILD)
            d = self.drawn(p)
            self.assertEqual((d["src"][0], d["notes"]), (self.plain(), []))
            self.say(p, "keep", "")                                # no version in the log yet
            self.assertEqual(self.drawn(p)["notes"], [])
            self.assertEqual(self.drawn(p)["fetches"], 1)

    def test_a_list_whose_game_files_were_not_read_is_kept(self):
        alt = copy.deepcopy(LIST)
        alt["_meta"]["game_read"] = False
        with self.page(listing=alt) as p:
            self.listed(p)
            d = self.drawn(p)
            self.assertEqual(d["src"][:3], [self.plain() + " · kept", False, None])
            self.assertIn("could not be read", d["src"][3])
            self.assertIn("read again when the dashboard's service next starts", d["src"][3])

    def test_each_problem_is_a_red_notice_with_its_sentence(self):
        alt = copy.deepcopy(LIST)
        alt["_meta"]["problems"] = act_problems()
        with self.page(listing=alt) as p:
            self.listed(p)
            d = self.drawn(p)
            self.assertEqual(d["notes"], [["bad", "#i-stop", t] for t in ACT_PROBLEM_TEXT])
            self.assertFalse(p.js("!!document.querySelector('.rig .act__notes b')"), "markup from the file")
            # every notice whole, the box scrolls through them, and the list still in sight under them
            self.assertEqual(p.js(ACT_CUT % json.dumps(".rig .act__note-t")), [])
            self.assertEqual(p.js(ACT_NOTES_SEEN), "")
            self.assertEqual(p.js("getComputedStyle(document.querySelector('.rig .act__notes')).overflowY"), "auto")
            self.assertTrue(p.js("(() => { const l = document.querySelector('.rig .act__list .ar').getBoundingClientRect(),"
                                 " v = document.getElementById('view').getBoundingClientRect(); return l.top < v.bottom - 40; })()"))

    def test_the_problems_the_builder_writes_read_as_their_sentences(self):
        """Review T133, F6: the problems as tools/gamedata.py writes them for test_actions' profile
        (act_list keeps them aside), in their own shapes and order, each read as its sentence."""
        act_load()
        self.assertEqual([x["kind"] for x in BUILDER_PROBLEMS], ["multi-bind", "no-row", "other-device", "unknown", "wrong-map", "extra-default"])
        alt = copy.deepcopy(LIST)
        alt["_meta"]["problems"] = copy.deepcopy(BUILDER_PROBLEMS)
        want = [
            "MOZA.xml gives spaceship_movement / v_strafe_up more than one joystick input (js1 button25, js1 button26). The game keeps one "
            "input of each device type for an action: of the joystick ones, the last, js1 button26.",
            "MOZA.xml binds js1 button30 to spaceship_movement / v_hidden_bound, which the rig reference has no control for: its data is "
            "older than the profile.",
            "MOZA.xml binds spaceship_movement / v_ifcs_toggle_esp to kb1 e, which is not a joystick input: the action's joystick slot "
            "stays as the game has it.",
            "MOZA.xml binds js1 button3 to spaceship_view / v_no_such_action, which this build of the game does not have. That binding is dead.",
            "MOZA.xml binds js1 button4 to spaceship_view / v_pitch_mouse, but this build of the game has that action in spaceship_movement. "
            "The game drops a binding filed in another group: that binding is dead.",
            "The game gives spaceship_targeting / v_two_defaults more than one joystick default, or one with a modifier (lctrl+button9, "
            "button8): the list takes the first plain one as its default on joystick 1.",
        ]
        with self.page(listing=alt) as p:
            self.listed(p)
            self.assertEqual(self.drawn(p)["notes"], [["bad", "#i-stop", t] for t in want])

    # review T133, F3 and F6: what each message does, and what it must not
    def test_no_message_fetches_the_list_before_it_is_wanted(self):
        """No fetch before the list is first wanted, on the per-message path too (actHear): on
        Controls with nothing typed and on a diagram page, messages saying a list is there, a new
        rev, a failure and a start fetch nothing; the Actions list then fetches it once."""
        with self.page(block=act_block("ready"), actions=False) as p:
            for block in (act_block("ready", rev=5), act_block("failed", reason="busy"), act_block("checking", has_list=False),
                          act_block("ready", rev=6), None):
                self.say(p, block)
            self.assertEqual(self.drawn(p)["fetches"], 0, "a message fetched the list on Controls")
            p.click('.rig .tab[data-page="%s"]' % RIG["views"][0]["id"])
            self.assertTrue(p.wait("window.scdash.rig().state.page === %s" % json.dumps(RIG["views"][0]["id"]), 5))
            time.sleep(T.SETTLE)
            for rev in (7, 8):
                self.say(p, act_block("ready", rev=rev))
            self.assertEqual(self.drawn(p)["fetches"], 0, "a message fetched the list on a diagram page")
            p.click('.rig .tab[data-page="find"]')
            self.assertTrue(p.wait("window.scdash.rig().state.page === 'find'", 5))
            time.sleep(T.SETTLE)
            self.assertEqual(self.drawn(p)["fetches"], 0)
            self.to_list(p, "actions")
            self.listed(p)
            self.assertEqual((self.drawn(p)["fetches"], p.js("window.scdash.rig().actions.rev")), (1, 8))

    def test_a_new_list_without_the_clicked_entry_drops_it_and_keeps_the_text(self):
        with self.page(block=act_block("ready")) as p:
            self.listed(p)
            self.type(p, "toggle")
            self.click(p, '.rig .rail__b[data-entry="g:spaceship_movement"]')
            self.assertEqual(p.js("window.scdash.rig().state.qgrp"), "g:spaceship_movement")
            gone = copy.deepcopy(LIST)
            gone["groups"] = [g for g in gone["groups"] if g["id"] != "spaceship_movement"]
            self.write(gone)
            self.say(p, act_block("ready", rev=1))
            self.assertTrue(p.wait("window.__actStub.fetches === 2 && !window.scdash.rig().actions.loading", 10), self.drawn(p))
            s = p.js("window.scdash.rig().state")
            self.assertEqual((s["q"], s["qgrp"]), ("toggle", None))
            self.assertFalse(p.js("!!document.querySelector('.rig .rail__b[aria-current=\"true\"]')"), "an entry marked while text is typed")

    def test_a_new_word_redraws_the_source_line_and_the_notices_only(self):
        """A message that changes only the service's word (it redraws only the source line and
        the notices): the keys, the rail and the rows are not rebuilt."""
        with self.page(block=act_block("ready")) as p:
            self.listed(p)
            p.js("window.__actMut = 0; window.__actObs = new MutationObserver((l) => { window.__actMut += l.length; });"
                 "for (const s of ['.rig .act__keys', '.rig .rail', '.rig .act__list'])"
                 " window.__actObs.observe(document.querySelector(s), {subtree: true, childList: true, attributes: true, characterData: true});")
            self.say(p, act_block("failed", reason="busy"))
            d = self.drawn(p)
            self.assertEqual((d["src"][0], len(d["notes"])), ("Not checked · build " + LOG_BUILD, 1))
            self.say(p, act_block("ready"), "4.11.0.999")
            self.assertEqual(self.drawn(p)["src"][0], "Out of date · build " + LOG_BUILD)
            self.assertEqual(p.js("window.__actObs.disconnect(), window.__actMut"), 0, "the keys, the rail or the rows were drawn again")

    def test_a_list_replaced_while_it_was_fetched_is_fetched_again(self):
        """The service's rev moved while a fetch was on its way: nothing more is asked until it
        ends, and then the list is fetched again, under the new rev."""
        with self.page(block=act_block("building"), actions=False) as p:
            p.js("window.__actStub.hold = 2500")
            self.to_list(p, "actions")
            self.say(p, act_block("ready", rev=1))
            self.assertEqual((self.drawn(p)["fetches"], p.js("window.scdash.rig().actions.loading")), (1, True))
            p.js("window.__actStub.hold = 0")
            self.assertTrue(p.wait("window.__actStub.fetches === 2 && !window.scdash.rig().actions.loading && window.scdash.rig().actions.rev === 1", 10),
                            self.drawn(p))
            self.listed(p)

    def test_what_is_gone_since_the_build_before_is_one_quiet_line_under_all_ship_groups(self):
        alt = copy.deepcopy(LIST)
        alt["_meta"]["previous"] = {"version": "9.9.1.100"}
        alt["_meta"]["removed"] = [{"group": "spaceship_movement", "id": "v_gone_1", "label": "Gone One", "state": "unbound"},
                                   {"group": "player", "id": "v_gone_2", "label": "Gone <i>Two</i>", "state": "unbound"},
                                   {"group": "zz_no_group", "id": "v_gone_3", "label": "Gone Three", "state": "bound"}]
        line = ".rig .act__list > .ar__gone"
        with self.page(listing=alt) as p:
            self.listed(p)
            self.assertEqual(p.js("document.querySelector('.rig .act__list').lastElementChild.className"), "ar__gone")
            self.assertEqual(p.js("document.querySelector(%s).textContent" % json.dumps(line)), "Gone from the game since build 9.9.1.100: 3 actions, in every group")
            self.assertEqual(p.js("document.querySelector(%s).title" % json.dumps(line)),
                             "Gone One (Flight - Movement), Gone <i>Two</i> (On Foot - All · player), Gone Three (zz_no_group)")
            self.click(p, '.rig .rail__b[data-entry="g:spaceship_movement"]')
            self.assertFalse(p.js("!!document.querySelector(%s)" % json.dumps(line)), "under another entry")
            self.click(p, '.rig .rail__b[data-entry="ship"]')
            self.type(p, "toggle")
            self.assertFalse(p.js("!!document.querySelector(%s)" % json.dumps(line)), "with text typed")

    def test_the_narrow_layout_puts_the_rail_above_the_list_and_the_section_scrolls(self):
        for size in ((820, 1400, "on"), (820, 1400, "off"), (840, 900, "on"), (1280, 800, "on")):   # the last: landscape, the view 755 px
            with self.page(block=act_block("failed", reason="timeout"), version="4.11.0.999", size=size) as p:
                self.listed(p)
                r = p.js("(() => { const q = (s) => document.querySelector(s).getBoundingClientRect(); const a = q('.rig .rail'),"
                         " b = q('.rig .act__list'), n = q('.rig .act__notes'), rig = document.querySelector('.rig');"
                         " return {above: a.bottom <= b.top + 1, notes: n.bottom <= a.top + 1, rail: a.height,"
                         " entry: document.querySelector('.rig .rail__b').getBoundingClientRect().height,"
                         " scrolls: getComputedStyle(rig).overflowY, over: rig.scrollHeight - rig.clientHeight,"
                         " view: document.getElementById('view').getBoundingClientRect().width}; })()")
                self.assertLess(r["view"], 860, (size, r))
                self.assertTrue(r["above"] and r["notes"], (size, r))
                self.assertLessEqual(r["rail"], 5 * r["entry"] + 8 + 1, (size, r))
                self.assertEqual(r["scrolls"], "auto", (size, r))
                self.assertGreater(r["over"], 100, (size, r))
                self.assertEqual(p.js(ACT_WIDE), [], size)
                # Find's bar wraps there: the hint whole on a line of its own, on both lists (C2's captures found it cut)
                for which in ("actions", "controls", "actions"):
                    self.to_list(p, which)
                    self.assertEqual(p.js(ACT_CUT % json.dumps(".rig .find__bar, .rig .find__bar *")), [], (size, which))
                p.js(ACT_TO_SOURCE)                   # the section scrolls: the line is where the reader scrolls to
                self.assertEqual(p.js(ACT_SOURCE), "", size)

    def test_no_type_under_18_px_no_inline_style_and_no_cut_source_line_in_any_state(self):
        """Each state of both tables in the four shapes and the narrow one: nothing under 18 px, no
        inline style but a rail bar's, nothing wider than its box, the source line whole and in
        the view, the notices and the pane whole."""
        kept = copy.deepcopy(LIST)
        kept["_meta"]["game_read"] = False
        kept["_meta"]["problems"] = act_problems()[:3]
        states = [("checking, no list", act_block("checking", has_list=False), "keep", None),
                  ("failed, no list", act_block("failed", has_list=False, reason="no-zstd"), "keep", None),
                  ("building", act_block("building"), "keep", None),
                  ("ready", act_block("ready"), "keep", None),
                  ("failed, a list", act_block("failed", reason="busy"), "keep", None),
                  ("failed and out of date", act_block("failed", reason="timeout"), "4." + "1" * 38, None),
                  ("kept, problems", act_block("ready", rev=1), LOG_BUILD, kept)]
        problems = []
        with self.page(block=act_block("checking", has_list=False)) as p:
            for name, block, version, listing in states:
                if listing is not None:
                    self.write(listing)
                self.say(p, block, version)
                if block["has_list"]:
                    self.listed(p)
                    if listing is not None:
                        self.assertTrue(p.wait("document.querySelectorAll('.rig .act__note').length === 3", 10), self.drawn(p))
                for w, hh, term in SHAPES + ((820, 1400, "on"),):
                    p.size(w, hh)
                    p.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
                    time.sleep(0.25)
                    tag = "%s %dx%d %s" % (name, w, hh, term)
                    problems += ["%s: %s" % (tag, x) for x in p.js(T.SMALL_TYPE)]
                    problems += ["%s: inline %s" % (tag, x) for x in p.js(ACT_INLINE)]
                    problems += ["%s: %s" % (tag, x) for x in p.js(ACT_WIDE)]
                    problems += ["%s: cut %s" % (tag, x) for x in p.js(ACT_CUT % json.dumps(".rig .act__note-t, .rig .act__pane p, .rig .act__top *"))]
                    seen = p.js(ACT_NOTES_SEEN)
                    if seen:
                        problems.append("%s: %s" % (tag, seen))
                    if block["has_list"]:
                        if w < 1000:
                            p.js(ACT_TO_SOURCE)
                        src = p.js(ACT_SOURCE)
                        if src:
                            problems.append("%s: the source line is %s" % (tag, src))
                        line = p.js(ACT_SOURCE_LINE)
                        if line["right"] > 2:
                            problems.append("%s: the source line %s" % (tag, line))
                p.size(1920, 1080)
                p.js("document.documentElement.dataset.terminal = 'on'")
        self.assertEqual(problems, [])


class StepScene(ActScene):
    """An ActScene whose service finds `on_disk` as its list at the start (or none) and whose
    stand-in builder does `plan` (actions_standin.py: sleep, copy, code)."""

    def __init__(self, listing, on_disk, plan):
        super().__init__(listing)
        rig = self.inst.data / "rig"
        rig.mkdir(parents=True, exist_ok=True)
        if on_disk is not None:
            (rig / "actions.json").write_text(json.dumps(on_disk), encoding="utf-8")
        plan = dict(plan)
        if plan.pop("copy", False):
            plan["copy"] = str(self.listing)          # the scene's `listing`, copied over the list on disk
        self.standin.write_text(json.dumps(plan), encoding="utf-8")

    def start(self, state="ready"):
        if self.with_game:
            self.game.start()
        with mock.patch.dict(os.environ, {"SCDASH_STANDIN": str(self.standin)}):
            self.inst.spawn(process=self.game.name, actions=str(STANDIN))
        if not T.H.wait_until(lambda: self.block().get("state") == state, 30):
            raise AssertionError("the step did not reach %s: %s" % (state, self.block()))
        return self

    def block(self):
        return ((T.H.state(self.inst.port) or {}).get("service") or {}).get("actions") or {}


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class ActionStepInTheBrowser(unittest.TestCase):
    """Three states as the service's own step makes them, with the stand-in builder: a list on
    disk checked while the page is open, then replaced (`rev` 1); a list the builder could not
    check (exit 13: no-rig); no list and no game (exit 11)."""

    @classmethod
    def setUpClass(cls):
        cls.edge = T.Edge(T.find_edge())

    @classmethod
    def tearDownClass(cls):
        cls.edge.close()

    @contextlib.contextmanager
    def scene(self, on_disk, plan, state):
        sc = StepScene(act_load(), on_disk, plan)
        try:
            sc.start(state)
            p = self.edge.new_page(sc.url, before=(ACT_STUB,))
            try:
                self.assertTrue(p.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20))
                p.click("#sw-rig")
                self.assertTrue(p.wait("window.scdash.rig() !== null", 20))
                p.click('.rig .tab[data-page="find"]')
                self.assertTrue(p.wait("window.scdash.rig().state.page === 'find'", 5))
                time.sleep(T.SETTLE)
                p.click('.rig .seg__b[data-list="actions"]')
                self.assertTrue(p.wait("window.scdash.rig().state.list === 'actions'", 5))
                time.sleep(T.SETTLE)
                yield sc, p
            finally:
                p.close()
                self.edge.browser.call("Target.closeTarget", {"targetId": p.target_id})
        finally:
            sc.stop()

    def test_a_list_checked_while_the_page_is_open_then_replaced(self):
        act_load()
        old = copy.deepcopy(LIST)
        esp = next(a for g in old["groups"] if g["id"] == "spaceship_movement" for a in g["actions"] if a["id"] == "v_ifcs_toggle_esp")
        esp["label"] = "E.S.P. as the old list names it"
        with self.scene(old, {"sleep": 14, "copy": True}, "building") as (sc, p):
            self.assertTrue(p.wait("!!document.querySelector('.rig .act__list .ar')", 10), p.js(ACT_STATE))
            d = p.js(ACT_STATE)
            self.assertEqual((d["src"][0], d["fetches"]), ("Checking against the game's files…", 1))
            p.js("document.querySelector('.rig .rail__b[data-entry=\"g:spaceship_movement\"]').click()")
            time.sleep(T.SETTLE)
            p.js("document.querySelector(%s).click()" % json.dumps(act_sel("spaceship_movement", "v_ifcs_toggle_esp")))
            time.sleep(T.SETTLE)
            self.assertIn("as the old list names it", p.js("document.querySelector(%s).textContent" % json.dumps(act_sel("spaceship_movement", "v_ifcs_toggle_esp"))))
            self.assertTrue(T.H.wait_until(lambda: sc.block().get("state") == "ready", 30), sc.block())
            self.assertEqual((sc.block().get("rev"), sc.block().get("has_list")), (1, True))
            self.assertTrue(p.wait("window.__actStub.fetches === 2 && !window.scdash.rig().actions.loading", 10), p.js(ACT_STATE))
            sel = act_sel("spaceship_movement", "v_ifcs_toggle_esp")
            self.assertTrue(p.wait("!!document.querySelector(%s) && !document.querySelector(%s).textContent.includes('old list')"
                                   % (json.dumps(sel + ".rr--sel"), json.dumps(sel)), 5))
            d = p.js(ACT_STATE)
            self.assertEqual((d["src"][0], d["notes"]), ("Game files · build " + LOG_BUILD, []))
            s = p.js("window.scdash.rig().state")
            self.assertEqual((s["grp"], s["asel"]), ("g:spaceship_movement", "spaceship_movement/v_ifcs_toggle_esp"))
            self.assertEqual(p.js("window.scdash.rig().actions.rev"), 1)

    def test_a_list_the_builder_could_not_check(self):
        with self.scene(act_load(), {"code": 13}, "failed") as (sc, p):
            self.assertEqual((sc.block().get("reason"), sc.block().get("has_list")), ("no-rig", True))
            self.assertTrue(p.wait("!!document.querySelector('.rig .act__list .ar')", 10), p.js(ACT_STATE))
            d = p.js(ACT_STATE)
            self.assertEqual(d["src"][:2], ["Not checked · build " + LOG_BUILD, True])
            self.assertEqual([n[2] for n in d["notes"]], ["The list could not be checked when the dashboard started: %s. This is the list "
                                                          "read from build %s on %s." % (ACT_REASONS["no-rig"], LOG_BUILD, ACT_DAY)])

    def test_no_list_and_no_game(self):
        with self.scene(None, {"code": 11}, "failed") as (sc, p):
            self.assertEqual((sc.block().get("reason"), sc.block().get("has_list")), ("no-game", False))
            self.assertTrue(p.wait("!!document.querySelector('.rig .act__pane--none')", 10), p.js(ACT_STATE))
            d = p.js(ACT_STATE)
            self.assertEqual(d["pane"][1:], [["The game's actions could not be read", "Data.p4k was not found.",
                                              "It is tried again when the dashboard's service next starts."], 0])
            self.assertEqual(d["fetches"], 0)


if __name__ == "__main__":
    unittest.main()
