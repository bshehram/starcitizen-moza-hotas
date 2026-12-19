"""Plan DX, stage DX-P2: the x that dismisses a box, on the page (`.claude/scbot/notes/DX/PLAN.md` §5.8,
requirements DX-R40 to DX-R51; DECISIONS PG-20; the design's option A). Each
drawn alert the service sent a `key` with, and the plan note with a `notice_key`, carry an x that asks the
service to dismiss the box by its key (`POST /api/dismiss`, `{"key": ...}`) through change(); the box goes
when a message without it arrives. The toast's x hides the toast. The service side is stage DX-S's
(test_dismiss.py).

`Static` reads app.js, style.css and index.html. `TheX` runs one real service on
samples/preflight_fail.log (a failed preflight at the main menu, so the Preflight view is a real one),
headless Edge through `test_page_browser.Edge` (so through tools/headless.py), and two pages on it: the
built page, and the base page: the same index.html with app.js and style.css as they were at BASE (the
commit before this stage, read with `git show` and served by the browser's Fetch domain), for DX-R47 and
DX-R50. A script installed before each page's own (DX_HOOK) writes the test's scene into every state
message (`board.alerts`, the plan's notice fields), can hand the page its last message again
(`__dx.feed()`), counts the page's `/api/dismiss` calls as it makes them (`__dx.sent`) and moves the
page's clock (`Date.now`: `__dx.now` fixes it, `__dx.ahead` adds to it). The requests themselves are
held by the Fetch domain and answered by the test. The toast is shown on both pages by a refused change
of view from the desk panel. `OnTheService` runs a second service and two pages with no stand-ins: the
real preflight alert dismissed on one page goes from both (DX-R48), and nothing else changes (DX-R49).
Skipped without Edge on Windows, like the other browser tests (set SCDASH_EDGE).

Run alone with `python -m unittest discover -s dashboard/tests -p "test_page_dismiss.py"`."""
import base64
import json
import re
import subprocess
import sys
import time
import unittest

import browser_gate
import scdash_testlib as lib
import test_page_browser as T
import test_page_static as S

WEB = lib.DASHBOARD / "web"
BASE = "511969a"                     # main before stage DX-P2 (DX-S and DX-P1 on it): the page without the x
FRAMES = (("P-on", 1080, 1920, "on"), ("P-off", 1080, 1920, "off"), ("L-on", 1920, 1080, "on"), ("L-off", 1920, 1080, "off"))
C1 = "Not taken: the service is busy reading the game log. Try again in a moment."
C2_WHY = "the dashboard service did not answer within 8 s. The alert may be unchanged"
C2 = "Not taken: " + C2_WHY + "."


def key_of(name, kind="a"):
    """A well-formed key (scdash/dismiss.py KEY_RE) made from a test's own name: the page never makes one."""
    import hashlib
    return kind + hashlib.sha256(name.encode()).hexdigest()[:24]


def alert(name, level, kind, title, text=None, do=None, keyed=True, since=False):
    a = {"id": "test:" + name, "level": level, "kind": kind, "title": title, "text": text, "do": do,
         "t": None, "t_ms": None, "until_ms": None, "since_ms": None}
    if keyed:
        a["key"] = key_of(name)
    if since:
        a["since_ms"] = 1                # the hangar queue: the page counts the wait up
    return a


# The design brief's screens (DX-D.design.brief.md, "A" to "E"); the words are invented or the board's own.
LONG_TITLE = ("Deliver 14 boxes of medical supplies from the Lorville outskirts to three outposts on the far side "
              "of Daymar before the storm closes the landing zones and the escort leaves, collecting the signed "
              "manifests at each stop and returning the empty crates to the cargo deck at Everus Harbor by dusk, "
              "then report to the quartermaster")[:299] + "…"
A1 = alert("A1", "bad", "Preflight failed", "Stick base not detected",
           "Joystick 1 is Joystick (Example Gaming Keyboard): every stick binding points at it.",
           "Quit the game. Switch on the AB6 base, wait until MOZA Cockpit shows it, then start the game again")
A2 = alert("A2", "ok", "Done", "Work order complete", "At ARC-L2")
A3 = alert("A3", "warn", "Attention", "Hangar queue stuck", "The estimate was 6 min.",
           "Cancel at the hangar terminal and request again", since=True)
A4 = alert("A4", "warn", "Contract", LONG_TITLE)
A5 = alert("A5", "bad", "Preflight failed", "8 devices not detected",
           "The game did not list 8 of your devices, so the bindings on them do nothing.",
           "Quit the game. Connect the devices marked Missing on the Preflight view, then start the game again")
B1 = [A3, alert("B1-line", "warn", "Contract", LONG_TITLE), A2]
B2 = [A1, A3, A2, A4, A5]
B3 = B1[1:]
D1 = "there is no plan.json yet"
D2 = ("plan.json: left out because they do not fit the shape: current_run (not a run id), 1 text (cut to length), "
      "1 key (not in the plan's shape), 1 entry in legs, 2 numbers (out of range or not a number), 1 time (not readable), "
      "3 entries in objectives, 2 keys in runs, 1 run kind (not one of the kinds), 4 numbers in legs, 2 more")[:299] + "…"


def note(text, key=True, shown=True):
    p = {"notice": text}
    if key:
        p["notice_key"] = key_of(text, "n")
    if shown is not None:
        p["notice_shown"] = shown
    return p


# name: (alerts, plan note fields or None, toast words or None)
SCENES = {"A1": ([A1], None, None), "A2": ([A2], None, None), "A3": ([A3], None, None), "A4": ([A4], None, None),
          "A5": ([A5], None, None), "B1": (B1, None, None), "B2": (B2, None, None), "B3": (B3, None, None),
          "C1": ([], None, C1), "C2": ([], None, C2), "C3": (B1, None, C1), "D1": ([], note(D1), None),
          "D2": ([], note(D2), None), "E": (B2, note(D2), C2)}

DX_HOOK = r"""
(() => {
  const d = window.__dx = { alerts: null, plan: null, fn: null, last: null, n: 0, sent: [], now: null, ahead: 0 };
  const realNow = Date.now.bind(Date);
  Date.now = () => d.now !== null ? d.now : realNow() + d.ahead;
  const realFetch = window.fetch.bind(window);
  window.fetch = function (url, opt) {
    if (String(url).indexOf("/api/dismiss") >= 0) d.sent.push({ url: String(url), method: opt && opt.method, body: opt && opt.body });
    return realFetch(url, opt);
  };
  d.deliver = (p0) => {
    const p = JSON.parse(JSON.stringify(p0)), bd = p && p.board;
    if (bd && typeof bd === "object") {
      if (bd.view) bd.view.picked = false;                // no hand-pick bar: the band's place as on a view that came by itself
      if (d.alerts !== null) bd.alerts = JSON.parse(JSON.stringify(d.alerts));
      if (d.plan !== null && bd.plan) {
        for (const k of ["notice", "notice_key", "notice_shown", "notice_dropped"]) delete bd.plan[k];
        Object.assign(bd.plan, d.plan);
      }
    }
    d.n++;
    d.fn({ data: JSON.stringify(p) });
  };
  d.feed = () => d.deliver(d.last);                       // the last message again, with the scene written in
  const Real = window.EventSource;
  const W = function (url) {
    const es = new Real(url);
    const add = es.addEventListener.bind(es);
    es.addEventListener = (type, fn, opt) => {
      if (type !== "state") return add(type, fn, opt);
      return add(type, (e) => {
        let p;
        try { p = JSON.parse(e.data); } catch (err) { return fn(e); }
        d.fn = fn;
        d.last = p;
        d.deliver(p);
      }, opt);
    };
    return es;
  };
  W.CLOSED = Real.CLOSED; W.OPEN = Real.OPEN; W.CONNECTING = Real.CONNECTING;
  window.EventSource = W;
})();
"""

# The boxes' heights, their texts (whole or cut, and their widths) and the x's hit areas, in the frame's
# own pixels (the page's drawnScale(): the root's zoom, or the forced frame's scale).
MEASURE = r"""
(() => {
  const f = document.getElementById("stage"), zz = parseFloat(getComputedStyle(document.documentElement).zoom);
  const k = getComputedStyle(f).transform === "none" ? (zz > 0 ? zz : 1) : f.getBoundingClientRect().width / f.offsetWidth;
  const drawn = (el) => !!el && !el.closest("[hidden]") && el.getClientRects().length > 0;
  const hgt = (el) => drawn(el) ? el.getBoundingClientRect().height / k : 0;
  const texts = Array.from(document.querySelectorAll("#alerts .alert__title, #alerts .alert__text, #alerts .alert__do, #plan-note-t, #toast > span"))
    .filter(drawn).map((el) => ({ what: (el.closest(".alert") ? "alert " + Array.from(el.closest("#alerts").children).indexOf(el.closest(".alert")) + " " : "")
                                        + (el.className || el.id || "toast"),
                                  whole: el.scrollWidth <= el.clientWidth + 1 && el.scrollHeight <= el.clientHeight + 1,
                                  w: el.getBoundingClientRect().width / k }));
  // the box's painted words (each text's line boxes, clipped to its element) under a hit area, by 1 px or more
  const painted = (root, skip) => {
    const out = [], walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      if (skip.contains(n) || !n.textContent.trim() || !drawn(n.parentElement)) continue;
      const c = n.parentElement.getBoundingClientRect(), rg = document.createRange();
      rg.selectNodeContents(n);
      for (const q of rg.getClientRects()) {
        const l = Math.max(q.left, c.left), r = Math.min(q.right, c.right), t = Math.max(q.top, c.top), b = Math.min(q.bottom, c.bottom);
        if (r - l > 0.5 && b - t > 0.5) out.push({ text: n.textContent.slice(0, 24), l: l, r: r, t: t, b: b });
      }
    }
    return out;
  };
  const xs = Array.from(document.querySelectorAll(".dismiss")).filter(drawn).map((b) => {
    const r = b.getBoundingClientRect(), box = b.parentElement.getBoundingClientRect(), g = b.querySelector("svg").getBoundingClientRect();
    const under = painted(b.parentElement, b).filter((q) => Math.min(q.r, r.right) - Math.max(q.l, r.left) >= 1 && Math.min(q.b, r.bottom) - Math.max(q.t, r.top) >= 1)
      .map((q) => q.text + " (" + ((Math.min(q.r, r.right) - Math.max(q.l, r.left)) / k).toFixed(1) + " x " + ((Math.min(q.b, r.bottom) - Math.max(q.t, r.top)) / k).toFixed(1) + ")");
    return { box: b.parentElement.id || b.parentElement.className, w: r.width / k, h: r.height / k, boxH: box.height / k, glyph: g.width / k, under: under };
  });
  return { band: hgt(document.getElementById("alerts")), toast: hgt(document.getElementById("toast")),
           note: hgt(document.getElementById("plan-note")), texts: texts, xs: xs, k: k };
})()
"""


def base_files():
    """{name: bytes} of app.js and style.css at BASE, or None when git or the commit is not there."""
    out = {}
    for name in ("app.js", "style.css"):
        try:
            r = subprocess.run(["git", "show", "%s:dashboard/web/%s" % (BASE, name)], cwd=str(lib.DASHBOARD.parent),
                               capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            return None
        if r.returncode != 0 or not r.stdout:
            return None
        out[name] = r.stdout
    return out


def paused(page, seconds=10):
    """The next request the Fetch domain holds: its params (requestId, request), or None."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        page.pump(0.05)
        ev = page.take_events("Fetch.requestPaused")
        if ev:
            for extra in ev[1:]:
                page.events.append(extra)
            return ev[0]["params"]
    return None


def answer(page, rid, status, body):
    page.call("Fetch.fulfillRequest", {"requestId": rid, "responseCode": status,
                                       "body": base64.b64encode(json.dumps(body).encode()).decode(),
                                       "responseHeaders": [{"name": "Content-Type", "value": "application/json"}]})


def drawn_page(page):
    if not page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__dx.last", 25):
        raise AssertionError("the page drew nothing")


def open_base(edge, url, files):
    """A page on `url` whose app.js and style.css are BASE's, served by the Fetch domain on a reload."""
    page = edge.new_page(url, before=(DX_HOOK,))
    page.wait("document.readyState === 'complete'", 20)
    page.call("Fetch.enable", {"patterns": [{"urlPattern": "*/app.js*", "requestStage": "Request"},
                                            {"urlPattern": "*/style.css*", "requestStage": "Request"}]})
    page.call("Page.reload", {"ignoreCache": True})
    served, end = set(), time.monotonic() + 30
    while len(served) < 2 and time.monotonic() < end:
        page.pump(0.1)
        for ev in page.take_events("Fetch.requestPaused"):
            u = ev["params"]["request"]["url"]
            name = "app.js" if "/app.js" in u else "style.css"
            kind = "text/javascript; charset=utf-8" if name == "app.js" else "text/css; charset=utf-8"
            page.call("Fetch.fulfillRequest", {"requestId": ev["params"]["requestId"], "responseCode": 200,
                                               "body": base64.b64encode(files[name]).decode(),
                                               "responseHeaders": [{"name": "Content-Type", "value": kind}]})
            served.add(name)
    page.call("Fetch.disable")
    if served != {"app.js", "style.css"}:
        raise AssertionError("the base files were not served: %s" % sorted(served))
    return page


class Static(unittest.TestCase):
    """What the files say: no x on the banner, no key made in the page, nothing kept in the browser (DX-R40)."""

    @classmethod
    def setUpClass(cls):
        cls.html = (WEB / "index.html").read_text(encoding="utf-8")
        cls.js = S.strip_js_comments((WEB / "app.js").read_text(encoding="utf-8"))
        cls.css = (WEB / "style.css").read_text(encoding="utf-8")

    def body(self, name):
        got = S.function_at(self.js, self.js.index("function %s(" % name))
        self.assertEqual(got[0], name)
        return got[1]

    def test_dx_r40_the_banner_has_no_x_and_the_more_line_is_built_without_one(self):
        banner = self.html[self.html.index('id="offline"'):self.html.index('<header class="strip"')]
        self.assertIn("offline-detail", banner)
        self.assertNotIn("dismiss", banner)
        ra = self.body("renderAlerts")
        more = ra[ra.index("if (rest.length) {", ra.index("items.forEach")):]
        self.assertNotIn("xOf(", more, '"+N more" has no x')
        self.assertEqual(ra.count("xOf(a)"), 2, "the full alert and the line")

    def test_one_request_by_key_alone_and_nothing_kept_in_the_page(self):
        sends = re.findall(r'change\("/api/dismiss",\s*([^,]+),', self.js)
        self.assertEqual(sends, ["{ key: key() }"], "one call site; the body is the key alone (no id)")
        self.assertIn("() => a.key", self.body("renderAlerts"))
        self.assertIn('typeof p.notice_key === "string" && p.notice_key ? p.notice_key : null', self.body("renderPlanNote"))
        for bad in ("localStorage", "sessionStorage", "document.cookie", "indexedDB"):
            self.assertNotIn(bad, self.js)

    def test_every_rule_that_moves_a_box_holds_only_with_its_x(self):
        """So a box built without an x (an older service, the failed build's payload) is drawn as before."""
        start = self.css.index("the x that dismisses a box (plan DX, stage DX-P2)")
        block = self.css[start:self.css.index("the view region */", start)]
        rules = re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", block, flags=re.S))
        self.assertGreater(len(rules), 15)
        for sel, decl in rules:
            sel = sel.strip()
            if sel.startswith("@container"):
                continue
            self.assertTrue(".dismiss" in sel or sel == ".alerts > .alert", sel)
            if sel == ".alerts > .alert":
                self.assertEqual(decl.strip(), "position: relative;", "moves nothing")


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class TheX(unittest.TestCase):
    """DX-R40 to DX-R47, DX-R50, DX-R51 with the test's scenes on one real service (the module's docstring)."""

    @classmethod
    def setUpClass(cls):
        cls.files = base_files()
        cls.scene = T.Scene("preflight_fail.log", plan=T.RUN_A_PLAN, terminal=True)
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(DX_HOOK,))
        cls.addClassCleanup(cls.page.close)
        drawn_page(cls.page)
        a = cls.page.js("window.scdash.post('/api/view', {view: 'now'})")
        if not (a and a.get("ok")):
            raise AssertionError(a)
        # the tests start on Now, as drawn: the answer to the post comes before the message that draws it, and
        # without the base page below (no git, an export) nothing else gives that message the time to come
        if not cls.page.wait("document.getElementById('view-host').className === 'v v--now' && window.__dx.last"
                             " && window.__dx.last.board.view.name === 'now'", 15):
            raise AssertionError("the page did not draw Now")
        cls.base = None
        if cls.files:
            cls.base = open_base(cls.edge, cls.scene.url, cls.files)
            cls.addClassCleanup(cls.base.close)
            drawn_page(cls.base)

    def setUp(self):
        self.page.take_events("Fetch.requestPaused")              # none left from a test before (it would be stale)
        self.page.call("Fetch.enable", {"patterns": [{"urlPattern": "*/api/dismiss*", "requestStage": "Request"}]})

    def tearDown(self):
        p = self.page
        p.call("Fetch.disable")
        p.js("window.__dx.now = null; window.__dx.ahead += 300000")   # past every time a test fixed: no guard left
        self.assertTrue(p.wait("!document.querySelector('[aria-busy=true]')", 15), "a change was left under way")
        p.js("document.getElementById('toast').hidden || document.getElementById('toast').click()")
        self.shape(p, 1920, 1080, "on")

    # --- helpers
    @staticmethod
    def shape(page, w, h, term):
        page.size(w, h)
        page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.3)

    def feed(self, alerts, plan=None, page=None, settle=True):
        """The scene written into the page's last message, handed to it again (a rebuild of what differs)."""
        page = page or self.page
        page.js("(() => { const d = window.__dx; d.alerts = %s; d.plan = %s; d.feed(); })()"
                % (json.dumps(alerts), json.dumps(plan)))
        if settle:
            page.js("window.__dx.ahead += 1000")         # the page's clock past MOVED_MS: the x takes a pointer click

    def sent(self):
        return self.page.js("window.__dx.sent.length")

    def take(self, status=200, body=None):
        """The held /api/dismiss request, answered: its method, path and body."""
        got = paused(self.page)
        self.assertIsNotNone(got, "a request was sent")
        req = got["request"]
        answer(self.page, got["requestId"], status, body if body is not None else {"ok": True, "hidden": True, "view": {}})
        return req["method"], re.sub(r"^https?://[^/]+", "", req["url"]), req.get("postData")

    def none_held(self):
        self.page.pump(0.3)
        self.assertEqual(self.page.take_events("Fetch.requestPaused"), [], "a request was sent")

    def unbusy(self):
        self.page.js("window.__dx.ahead += 1000")
        self.feed_same()
        self.assertTrue(self.page.wait("!document.querySelector('[aria-busy=true]')", 15))

    def feed_same(self):
        self.page.js("window.__dx.feed()")

    def press(self, sel):
        """The x pressed from the keyboard: focused, Enter (a click with `detail` 0)."""
        self.page.js("document.querySelector(%s).focus()" % json.dumps(sel))
        for kind in ("keyDown", "keyUp"):
            ev = {"type": kind, "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13}
            if kind == "keyDown":
                ev["text"] = "\r"
            self.page.call("Input.dispatchKeyEvent", ev)

    def toast_on(self, page, words):
        """The toast with `words`, by a refused change of view from the desk panel (both pages have it)."""
        page.call("Fetch.enable", {"patterns": [{"urlPattern": "*/api/view*", "requestStage": "Request"}]})
        try:
            page.click("#sw-more")
            page.wait("!document.getElementById('panel').hidden", 5)
            page.click('#picks .pick[data-view="combat"]')
            got = paused(page)
            self.assertIsNotNone(got, "the change of view was sent")
            if words == C1:
                answer(page, got["requestId"], 503, {"error": "still reading the log: try again in a moment"})
            else:
                answer(page, got["requestId"], 400, {"error": C2_WHY})
            self.assertTrue(page.wait("!document.getElementById('toast').hidden && document.querySelector('#toast > span').textContent === %s"
                                      % json.dumps(words), 5))
        finally:
            page.call("Fetch.disable")
        page.click("#sw-more")
        page.wait("document.getElementById('panel').hidden", 5)

    def x_of(self, n):
        return "#alerts > .alert:nth-child(%d) > .dismiss" % n

    # --- DX-R40
    def test_dx_r40_one_x_on_each_drawn_alert_with_a_key_and_none_elsewhere(self):
        p = self.page
        self.feed(B2, note(D1, key=False))
        got = p.js("Array.from(document.querySelectorAll('#alerts > .alert')).map((a) => [a.className, a.querySelectorAll('.dismiss').length,"
                   " (a.querySelector(':scope > .dismiss') || {}).ariaLabel || null])")
        self.assertEqual(got, [["alert alert--bad", 1, "Dismiss: Stick base not detected"],
                               ["alert alert--warn alert--line", 1, "Dismiss: Hangar queue stuck"],
                               ["alert alert--bad alert--line alert--more", 0, None]])
        self.assertTrue(p.js("!document.getElementById('plan-note').hidden"), "the note without a key is drawn")
        self.assertEqual(p.js("document.querySelectorAll('#plan-note .dismiss, #offline .dismiss').length"), 0)
        self.feed([dict(A1, key=None), {k: v for k, v in A2.items() if k != "key"}, dict(A3, key="")])
        self.assertEqual(p.js("document.querySelectorAll('#alerts .alert').length"), 3)
        self.assertEqual(p.js("document.querySelectorAll('#alerts .dismiss').length"), 0, "no key, no x")
        # the Preflight view is the failed preflight alert in full: not drawn above it, so no x for it
        self.assertTrue(p.js("window.scdash.post('/api/view', {view: 'preflight'})").get("ok"))
        try:
            self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--preflight'", 10))
            self.feed([A1, A2])
            self.assertEqual(p.js("Array.from(document.querySelectorAll('#alerts .alert__title')).map((n) => n.textContent)"),
                             ["Work order complete"])
            self.assertEqual(p.js("document.querySelectorAll('#alerts .dismiss').length"), 1)
        finally:
            p.js("window.scdash.post('/api/view', {view: 'now'})")
            p.wait("document.getElementById('view-host').className === 'v v--now'", 10)

    # --- DX-R41
    def test_dx_r41_one_post_with_the_key_alone_and_a_double_click_sends_one(self):
        p = self.page
        self.feed(B1)
        x, y = p.center(self.x_of(1))
        for n in (1, 2):
            for kind in ("mousePressed", "mouseReleased"):
                p.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left",
                                                    "buttons": 1 if kind == "mousePressed" else 0, "clickCount": n})
        self.assertEqual(self.sent(), 1, "the double click's second click sent nothing")
        self.assertEqual(p.js("document.querySelector(%s).getAttribute('aria-busy')" % json.dumps(self.x_of(1))), "true")
        method, path, body = self.take()
        self.assertEqual((method, path, body), ("POST", "/api/dismiss", '{"key":"%s"}' % A3["key"]))
        self.none_held()
        # answered: nothing on the page changes until a message comes
        self.assertEqual(p.js("Array.from(document.querySelectorAll('#alerts .alert__title')).map((n) => n.textContent)"),
                         [A3["title"], LONG_TITLE, A2["title"]])
        self.assertTrue(p.js("document.getElementById('toast').hidden"))
        self.unbusy()

    # --- DX-R42
    def test_dx_r42_the_message_without_the_alert_moves_the_next_one_up(self):
        p = self.page
        self.feed(B2)
        p.click(self.x_of(1))
        self.take()
        self.feed(B2[1:])
        self.assertEqual(p.js("Array.from(document.querySelectorAll('#alerts > .alert')).map((a) => [a.className, a.querySelector('.alert__kind').firstChild.textContent])"),
                         [["alert alert--warn", "Attention"], ["alert alert--ok alert--line", "Done"],
                          ["alert alert--bad alert--line alert--more", "+2 more"]])
        self.unbusy()

    # --- DX-R43
    def test_dx_r43_a_refusal_keeps_the_alert_releases_the_x_and_is_said(self):
        p = self.page
        self.feed(B1)
        for status, body, words in ((503, {"error": "still reading the log: try again in a moment"}, C1),
                                    (403, {"error": "forbidden"}, "Not taken: this page is out of date. Reload it."),
                                    (None, None, "Not taken: the dashboard service did not answer. The alert is unchanged.")):
            p.js("window.__dx.ahead += 1000")
            p.click(self.x_of(1))
            got = paused(p)
            self.assertIsNotNone(got)
            if status is None:
                p.call("Fetch.failRequest", {"requestId": got["requestId"], "errorReason": "ConnectionRefused"})
            else:
                answer(p, got["requestId"], status, body)
            self.assertTrue(p.wait("document.querySelector('#toast > span') && document.querySelector('#toast > span').textContent === %s"
                                   " && !document.getElementById('toast').hidden" % json.dumps(words), 5), words)
            self.assertEqual(p.js("document.querySelectorAll('#alerts > .alert').length"), 3, "the alert is still drawn")
            self.assertIsNone(p.js("document.querySelector(%s).getAttribute('aria-busy')" % json.dumps(self.x_of(1))), "released")
        # a 200 that says the box was no box any more: done, no toast
        p.js("window.__dx.ahead += 1000")
        p.click(self.x_of(1))
        self.take(200, {"ok": True, "hidden": False, "view": {}})
        self.assertTrue(p.wait("document.getElementById('toast').hidden", 5))
        self.unbusy()

    # --- DX-R44
    def test_dx_r44_the_note_follows_notice_shown_and_its_x_sends_its_key(self):
        p = self.page
        drawn = "!document.getElementById('plan-note').hidden"
        for shown, want in ((False, False), (True, True), (None, True)):
            self.feed([], note(D1, shown=shown))
            self.assertEqual(p.js(drawn), want, "notice_shown %s" % shown)
            self.assertEqual(p.js("document.querySelectorAll('#plan-note .dismiss').length"), 1 if want else 0)
        self.feed([], {"notice": None, "notice_key": None, "notice_shown": False})
        self.assertFalse(p.js(drawn))
        self.feed([], note(D1, key=False, shown=None))
        self.assertTrue(p.js(drawn), "an older service's note: drawn")
        self.assertEqual(p.js("document.querySelectorAll('#plan-note .dismiss').length"), 0, "no key, no x")
        self.assertEqual(p.js("document.getElementById('plan-note-t').textContent"), D1)
        self.feed([], note(D1))
        self.assertEqual(p.js("document.querySelector('#plan-note .dismiss').ariaLabel"), "Dismiss: the plan's note")
        p.click("#plan-note .dismiss")
        self.assertEqual(self.take(), ("POST", "/api/dismiss", '{"key":"%s"}' % key_of(D1, "n")))
        self.assertTrue(p.js(drawn), "drawn until the message says otherwise")
        self.feed([], note(D1, shown=False))
        self.assertFalse(p.js(drawn))
        self.unbusy()

    # --- DX-R45
    def test_dx_r45_the_toast_x_hides_it_and_the_next_toast_shows(self):
        p = self.page
        self.feed(B1)
        for round_ in (1, 2):
            p.js("window.__dx.ahead += 1000")
            p.click(self.x_of(1))
            answer(p, paused(p)["requestId"], 503, {"error": "busy"})
            self.assertTrue(p.wait("!document.getElementById('toast').hidden && document.querySelector('#toast > span').textContent === %s" % json.dumps(C1), 5),
                            "round %d: the same words show again" % round_)
            m = p.js(MEASURE)
            toast_x = [x for x in m["xs"] if x["box"] == "toast"]
            self.assertEqual(len(toast_x), 1)
            self.assertEqual(p.js("getComputedStyle(document.querySelector('#toast .dismiss svg')).visibility"), "visible")
            self.assertGreaterEqual(toast_x[0]["glyph"], 18)
            p.click("#toast .dismiss")
            self.assertTrue(p.js("document.getElementById('toast').hidden"))
            self.assertEqual(p.js("document.querySelectorAll('#alerts > .alert').length"), 3, "hiding the toast leaves the alert")

    # --- DX-R46 (and the design's check that no word of the box is painted under its x)
    def test_dx_r46_every_hit_area_44_by_44_in_each_frame(self):
        p = self.page
        want = {"E": ["alert alert--bad", "alert alert--warn alert--line", "plan-note", "toast"],     # every kind of x
                "B1": ["alert alert--warn", "alert alert--warn alert--line", "alert alert--ok alert--line"]}   # a cut line title
        for (frame, w, h, term), scene in [(f, s) for f in FRAMES for s in ("E", "B1")]:
            name = "%s %s" % (scene, frame)
            self.shape(p, w, h, term)
            self.feed(*SCENES[scene][:2])
            if SCENES[scene][2]:
                self.toast_on(p, SCENES[scene][2])
            m = p.js(MEASURE)
            self.assertEqual(sorted(x["box"] for x in m["xs"]), sorted(want[scene]), name)
            for x in m["xs"]:
                self.assertGreaterEqual(x["w"], 44 - 0.01, (name, x))
                self.assertGreaterEqual(x["h"], min(44, x["boxH"]) - 0.01, (name, x))
                self.assertGreaterEqual(x["glyph"], 18, (name, x))
                self.assertEqual(x["under"], [], "%s: words painted under the x of %s" % (name, x["box"]))
            p.js("document.getElementById('toast').click()")

    # --- DX-R47 and DX-R50
    def test_dx_r47_r50_no_box_taller_and_no_text_cut_by_the_x(self):
        if self.base is None:
            self.skipTest("the base commit %s is not in this checkout (git show failed)" % BASE)
        b = self.base
        self.assertEqual(b.js("document.querySelectorAll('.dismiss').length"), 0)
        rows = []
        for fname, w, h, term in FRAMES:
            for page in (self.page, b):
                self.shape(page, w, h, term)
            for sname, (alerts, plan, words) in SCENES.items():
                got = []
                for page in (self.page, b):
                    self.feed(alerts, plan, page=page)
                    if words:
                        self.toast_on(page, words)
                    got.append(page.js(MEASURE))
                    if words:
                        page.js("document.getElementById('toast').click()")
                built, base = got
                where = "%s %s" % (sname, fname)
                self.assertEqual(b.js("document.querySelectorAll('.dismiss').length"), 0, where)
                for box in ("band", "toast", "note"):
                    self.assertLessEqual(built[box], base[box] + 1, "%s: the %s grew" % (where, box))
                self.assertEqual([t["what"] for t in built["texts"]], [t["what"] for t in base["texts"]], where)
                for tb, t0 in zip(built["texts"], base["texts"]):
                    if t0["whole"]:
                        self.assertTrue(tb["whole"], "%s: %s was whole" % (where, t0["what"]))
                    else:
                        self.assertLessEqual(t0["w"] - tb["w"], 44 + 0.5, "%s: %s lost more than the x" % (where, t0["what"]))
                rows.append((where, round(built["band"], 1), round(built["toast"], 1), round(built["note"], 1)))
        self.assertEqual(len(rows), len(SCENES) * len(FRAMES))

    # --- DX-R51
    def test_dx_r51_a_click_the_band_moved_under_is_not_taken(self):
        p = self.page
        # another band first, so that B1 at t0 is a rebuild whatever a test before left drawn (r46 ends on B1,
        # and r47, which draws others after it, is skipped where the base commit is not there)
        self.feed([])
        n0 = self.sent()
        t0 = p.js("Date.now()") + 100000
        p.js("window.__dx.now = %d" % t0)
        self.feed(B1, settle=False)                            # a new band at t0
        p.js("window.__dx.now = %d" % (t0 + 100))
        p.click(self.x_of(1))
        self.assertEqual(self.sent(), n0, "a pointer click 100 ms after the band was rebuilt")
        self.assertTrue(p.js("document.getElementById('toast').hidden"))
        self.assertIsNone(p.js("document.querySelector(%s).getAttribute('aria-busy')" % json.dumps(self.x_of(1))))
        self.none_held()
        p.js("window.__dx.now = %d" % (t0 + 500))
        p.click(self.x_of(1))
        self.assertEqual(self.sent(), n0 + 1, "at 500 ms")
        self.assertEqual(self.take()[2], '{"key":"%s"}' % A3["key"])
        self.unbusy()
        # a key press 100 ms after a rebuild is taken
        t1 = t0 + 10000
        p.js("window.__dx.now = %d" % t1)
        self.feed(B3, settle=False)
        p.js("window.__dx.now = %d" % (t1 + 100))
        self.press(self.x_of(1))
        self.assertEqual(self.sent(), n0 + 2, "a key press")
        self.take()
        self.unbusy()
        # a message that leaves the band as it is does not start the guard again
        t2 = t1 + 10000
        p.js("window.__dx.now = %d" % t2)
        self.feed(B1, settle=False)
        p.js("window.__dx.now = %d" % (t2 + 1000))
        self.feed_same()
        p.js("window.__dx.now = %d" % (t2 + 1100))
        p.click(self.x_of(1))
        self.assertEqual(self.sent(), n0 + 3, "100 ms after a message that changed nothing")
        self.take()
        self.unbusy()

    def test_dx_r51_a_text_written_in_place_takes_no_click_away(self):
        """A stream alert's text holds a reading (plan T1049 5.4): it is written in place, so a click on an x 100 ms
        after it changed is taken, and no box is drawn anew. A text that takes a second line moves the boxes: then the
        guard starts again. Any other change draws the band anew, as before."""
        p = self.page
        low = lambda n, **kw: [dict(alert("W1", "bad", "You", "Oxygen", "Blood oxygen %d%%" % n), **kw), alert("W2", "warn", "You", "Thirst", "Thirst %d" % n), dict(A3, text="The estimate was %d min." % n)]
        drawn = "Array.from(document.querySelectorAll('#alerts *')).filter((n) => !n.closest('svg')).map((n) => n.textContent)"
        self.feed([])
        t0 = p.js("Date.now()") + 200000
        p.js("window.__dx.now = %d" % t0)
        self.feed(low(40), settle=False)
        p.js("""window.__nodes = Array.from(document.querySelectorAll("#alerts *"))""")
        for i in range(1, 13):
            p.js("window.__dx.now = %d" % (t0 + 1000 * i))
            self.feed(low(40 - i), settle=False)
            self.assertIn("Blood oxygen %d%%" % (40 - i), p.js(drawn))
        self.assertTrue(p.js("""(() => { const now = Array.from(document.querySelectorAll("#alerts *")); return now.length === window.__nodes.length && now.every((n, i) => n === window.__nodes[i]); })()"""), "the same boxes")
        self.assertEqual(p.js("document.querySelector('#alerts .alert__text').title"), "Blood oxygen 28%")
        n0 = self.sent()
        p.js("window.__dx.now = %d" % (t0 + 12100))
        p.click(self.x_of(1))
        self.assertEqual(self.sent(), n0 + 1, "a click on the x 100 ms after the text changed")
        self.assertEqual(self.take()[2], '{"key":"%s"}' % low(1)[0]["key"])
        self.unbusy()
        # a second line moves the boxes under the pointer
        t1 = t0 + 30000
        for text, taken in (("A long invented text. " * 12, 0), ("An even longer invented text. " * 12, 1)):
            p.js("window.__dx.now = %d" % t1)
            self.feed(low(20, text=text), settle=False)
            p.js("window.__dx.now = %d" % (t1 + 100))
            n0 = self.sent()
            p.click(self.x_of(1))
            self.assertEqual(self.sent(), n0 + taken, "the box grew: the click is not taken" if not taken else "the box kept its two lines")
            t1 += 10000
        self.take()
        self.unbusy()
        # a wait's text follows too, and another level draws the band anew
        self.feed([dict(A3, text="The estimate was 6 min.")])
        self.feed([dict(A3, text="The estimate was 9 min.")])
        self.assertIn("The estimate was 9 min.", p.js("document.querySelector('#alerts .alert__wait').textContent"))
        p.js("""window.__nodes = document.querySelector("#alerts .alert")""")
        self.feed([dict(A3, text="The estimate was 9 min.", level="bad")])
        self.assertTrue(p.js("""!window.__nodes.isConnected && document.querySelector("#alerts .alert").classList.contains("alert--bad")"""))

    def test_dx_r51_the_note_the_same_three_ways(self):
        p = self.page
        n0 = p.js("window.__dx.sent.length")
        t0 = p.js("Date.now()") + 100000
        p.js("window.__dx.now = %d" % t0)
        self.feed([], {"notice": None, "notice_key": None, "notice_shown": False}, settle=False)
        self.feed([], note(D1), settle=False)                  # from not drawn to drawn at t0
        p.js("window.__dx.now = %d" % (t0 + 100))
        p.click("#plan-note .dismiss")
        self.assertEqual(self.sent(), n0, "a pointer click 100 ms after the note was drawn")
        self.assertTrue(p.js("document.getElementById('toast').hidden"))
        self.none_held()
        p.js("window.__dx.now = %d" % (t0 + 500))
        p.click("#plan-note .dismiss")
        self.assertEqual(self.sent(), n0 + 1)
        self.take()
        self.unbusy()
        # another key is a note drawn anew: a pointer click is not taken, a key press is
        t1 = t0 + 10000
        p.js("window.__dx.now = %d" % t1)
        self.feed([], note(D2), settle=False)
        p.js("window.__dx.now = %d" % (t1 + 100))
        p.click("#plan-note .dismiss")
        self.assertEqual(self.sent(), n0 + 1, "the key changed 100 ms before")
        self.press("#plan-note .dismiss")
        self.assertEqual(self.sent(), n0 + 2, "a key press")
        self.assertEqual(self.take()[2], '{"key":"%s"}' % key_of(D2, "n"))
        self.unbusy()
        # a message that leaves the note as it is does not
        t2 = t1 + 10000
        p.js("window.__dx.now = %d" % t2)
        self.feed([], note(D1), settle=False)
        p.js("window.__dx.now = %d" % (t2 + 1000))
        self.feed_same()
        p.js("window.__dx.now = %d" % (t2 + 1100))
        p.click("#plan-note .dismiss")
        self.assertEqual(self.sent(), n0 + 3, "100 ms after a message that left the note as it was")
        self.take()
        self.unbusy()


SNAPSHOT = r"""
(() => {
  const mask = (s) => s.replace(/\s+/g, " ").trim().replace(/\d/g, "#");    // a clock may tick between the two
  return { view: document.getElementById("view-host").className,
           strip: Array.from(document.querySelectorAll(".strip [id^='s-']")).filter((e) => e.id !== "s-clock" && e.id !== "s-date")
                    .map((e) => e.id + "=" + mask(e.textContent)),
           feed: Array.from(document.querySelectorAll("#feed .ev")).map((e) => mask(e.textContent)),
           alerts: Array.from(document.querySelectorAll("#alerts > .alert .alert__title")).map((e) => e.textContent) };
})()
"""


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class OnTheService(unittest.TestCase):
    """DX-R48 and DX-R49: two pages on one real service; the real red alert (the failed preflight, keyed by
    the service) dismissed on one goes from both, and nothing else on either page changes."""

    @classmethod
    def setUpClass(cls):
        cls.scene = T.Scene("preflight_fail.log", plan=T.RUN_A_PLAN)
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.pages = []
        for _ in range(2):
            page = cls.edge.new_page(cls.scene.url)
            cls.addClassCleanup(page.close)
            if not page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 25):
                raise AssertionError("the page drew nothing")
            cls.pages.append(page)

    def test_dx_r48_r49_dismissed_on_one_page_gone_from_both_and_nothing_else_moves(self):
        a, b = self.pages
        self.assertTrue(a.js("window.scdash.post('/api/view', {view: 'now'})").get("ok"))
        red = "document.querySelector('#alerts .alert--bad > .dismiss')"
        for page in (a, b):
            self.assertTrue(page.wait("document.getElementById('view-host').className === 'v v--now' && !!%s" % red, 15))
        time.sleep(0.6)                                   # past MOVED_MS after the band was drawn: a pointer click is taken
        before = [page.js(SNAPSHOT) for page in (a, b)]
        self.assertIn("Stick base not detected", before[0]["alerts"])
        a.click("#alerts .alert--bad > .dismiss")
        for page in (a, b):
            self.assertTrue(page.wait("!document.querySelector('#alerts .alert--bad')", 15), "gone from both pages")
        after = [page.js(SNAPSHOT) for page in (a, b)]
        for x, y in zip(before, after):
            x["alerts"] = [t for t in x["alerts"] if t != "Stick base not detected"]
            self.assertEqual(x, y, "only the box changed")


if __name__ == "__main__":
    unittest.main()
