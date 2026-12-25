"""Plan DX, stage DX-P1: the Rig controls switch on the page (`.claude/scbot/notes/DX/PLAN.md` §5.8,
requirements DX-R30 to DX-R36). With `service.page.controls` "hide" the controls block is not drawn on
Travel, Mining, Salvage, Combat and Cargo, and the view's other blocks get its room, in the render of
the message that carries the word, with no reload; the settings pop-up has a fifth part, Rig
controls, built as the Claude terminal's, that sets it. The service side (the setting itself) is
stage DX-S's, tested in test_controls_setting.py.

`Static` reads app.js and index.html (DX-R33, and the part's markup and words of DX-R34). The browser
class runs one real service on run_a.log at the arrival at ARC-L4 in the Golem with a played stream
(in a seat, so Combat has its controls), its config.json with `page.controls` "show" (the default is
"hide" since Dec 12, DECISIONS ST-11: a missing key hides the block, in the service and on the page;
task T673), Laranite 600+ and Titanium picked, and headless Edge started
through `test_page_browser.Edge` (so through tools/headless.py); a script installed before the page's
own (CTL_HOOK) writes the word into each message the page receives (`window.__ctl.word`: "hide",
"show", "no key" for a `service.page` without `controls`, "no page" for a `service` without `page`,
or null for the service's own word) and logs, right after the page's handler ran, what that message
left drawn. Skipped without Edge on Windows, like the other browser tests (set SCDASH_EDGE).

Task T524 adds two tests on the same page: the room the hidden block frees is used (a block of the
view the fit left with nothing to draw takes no room, and the view's bottom padding gives up to 8 px
when that lets a dropped block or line come back whole), and the padding never gives for nothing.

Run alone with `python -m unittest discover -s dashboard/tests -p "test_page_controls.py"`."""
import json
import re
import sys
import time
import unittest

import browser_gate
import scdash_testlib as lib
import test_page_browser as T
import test_page_static as S

WEB = lib.DASHBOARD / "web"
VIEWS = ("travel", "mining", "salvage", "combat", "cargo")
RENDERER_OF = {"travel": "vTravel", "mining": "vMining", "salvage": "vSalvage", "combat": "vCombat", "cargo": "vCargo"}
WORD_VAR = "ctlWord"                       # the page's one variable for the word (DX-R33)
HELP = {"show": "The stick and throttle controls for the mode are listed on Travel, Mining, Salvage, Combat and Cargo.",
        "hide": "Not listed on the views; their other blocks get the room. The rig reference still has every control."}
# Travel's arrival list: the knob step in the words of views._arrive_list, and one a plan wrote itself
ARRIVE = ["Turn the mode knob to Mining (knob detent 4).", "Tungsten reads 11,610.", "Turn the mode knob back when done"]
KEYS_LINE = [{"where": "MTQ A1", "what": "Jettison cargo (hold)"}]   # Cargo's "At a stop" line, written into its model


class Static(unittest.TestCase):
    """DX-R33 (one place decides) and the fifth part's markup and words (DX-R34), read from the files."""

    @classmethod
    def setUpClass(cls):
        cls.html = (WEB / "index.html").read_text(encoding="utf-8")
        cls.js = S.strip_js_comments((WEB / "app.js").read_text(encoding="utf-8"))

    def body(self, name):
        got = S.function_at(self.js, self.js.index("function %s(" % name))
        self.assertEqual(got[0], name)
        return got[1]

    def test_dx_r33_the_block_is_made_in_one_place_called_from_the_five_views(self):
        sites = [m.start() for m in re.finditer(r"\bcontrolsBlock\(", self.js)]
        defs = [p for p in sites if self.js[max(0, p - 9):p] == "function "]
        self.assertEqual(len(defs), 1)
        spans = {}
        for name in RENDERER_OF.values():                  # each renderer's text (an arrow function inside one is its own)
            start = self.js.index("function %s(" % name)
            spans[name] = (start, start + len(self.body(name)))
        calls = [[n for n, (a, b) in spans.items() if a < p < b] for p in sites if p not in defs]
        self.assertEqual(sorted(sum(calls, [])), sorted(RENDERER_OF.values()),
                         "five call sites, one in each view's renderer, as before stage DX-P1")
        self.assertTrue(all(len(c) == 1 for c in calls), calls)
        self.assertEqual(len(re.findall(r'\bB\("ctl"', self.js)), 1, "only controlsBlock makes the block")
        self.assertIn('B("ctl"', self.body("controlsBlock"))

    def test_dx_r33_one_variable_set_in_applypage_read_in_controlsblock(self):
        uses = [m.start() for m in re.finditer(r"\b%s\b" % WORD_VAR, self.js)]
        where = [(S.function_at(self.js, p)[0], self.js[p:p + len(WORD_VAR) + 3]) for p in uses]
        self.assertEqual(len(re.findall(r'\blet %s = "hide";' % WORD_VAR, self.js)), 1,
                         "declared once, hiding: the service's default since Dec 12 (ST-11)")
        sets = [w for w, txt in where if re.match(r"%s\s*=[^=]" % WORD_VAR, txt)]
        self.assertEqual(sets, [None, "applyPage"], "assigned at its declaration and in applyPage only")
        reads = [w for w, txt in where if not re.match(r"%s\s*=[^=]" % WORD_VAR, txt)]
        self.assertEqual(reads, ["rigHidden", "controlsBlock", "handsHere", "handsSig"], "read only where the rig controls, the two single rig lines and the hands block are drawn (ST-11, KY-V16)")
        renderers = re.findall(r":\s*(v\w+)", re.search(r"const RENDERERS = \{(.*?)\};", self.js, re.S).group(1))
        self.assertIn("vMining", renderers)
        for name in renderers:
            self.assertNotIn(WORD_VAR, self.body(name), name)
            self.assertNotIn("page.controls", self.body(name), name)
            self.assertNotIn(".controls ===", self.body(name), name)

    def test_the_knob_step_is_the_services_own_sentence(self):
        rx = re.search(r"const KNOB_STEP = /(.+)/;", self.js).group(1)
        said = (lib.DASHBOARD / "scdash" / "views.py").read_text(encoding="utf-8")
        self.assertIn('"Turn the mode knob to %s (%s)." % (view.capitalize(), c["knob"])', said)
        for view in ("Mining", "Salvage", "Combat"):
            self.assertRegex("Turn the mode knob to %s (knob detent 4)." % view, rx)
        for own in ("Turn the mode knob back when done", "Turn the mode knob to Mining", "Then turn the mode knob to Mining (x)."):
            self.assertNotRegex(own, rx)

    def test_dx_r33_only_the_text_show_shows_and_it_is_read_before_the_layout_returns(self):
        """Since Dec 12 (ST-11, task T673) a missing or other word hides the block, as the service's own
        default does; until then only "hide" hid it."""
        ap = self.body("applyPage")
        line = [x for x in ap.splitlines() if WORD_VAR + " =" in x]
        self.assertEqual(len(line), 1)
        self.assertIn('pg.controls === "show" ? "show" : "hide"', line[0], "any other value hides, as the service's default")
        self.assertLess(ap.index(WORD_VAR + " ="), ap.index("return"), "before applyPage's first return")
        cb = self.body("controlsBlock")
        self.assertRegex(cb, r'if \(%s === "hide"\) return null;' % WORD_VAR)
        self.assertLess(cb.index("return null"), cb.index('B("ctl"'))
        rd = self.body("render")
        self.assertLess(rd.index("applyPage("), rd.index("renderView("), "the word is taken before the view is drawn")
        between = rd[rd.index("applyPage("):rd.index("renderView(")]
        self.assertNotIn("return", between, "no early return between the word and the view")
        for bad in ("localStorage", "sessionStorage", "document.cookie", "location.reload"):
            self.assertNotIn(bad, ap + cb)

    def test_dx_r34_the_fifth_part_after_layout_before_the_terminal(self):
        dlg = self.html[self.html.index('<dialog class="set"'):self.html.index("</dialog>")]
        heads = re.findall(r'<h3 class="cap" id="(set-[\w-]+)">([^<]+)</h3>', dlg)
        # Since stage F3 (DECISIONS ST-14) a sixth part, Frame rate capture, follows the terminal's; since
        # T658 stage S3 a seventh, System stats; since stage S6 (T674) an eighth, Stats colors.
        # since plan T693 stage B3b-2 force feedback's part is the first (hidden while service.ffb is null); since plan
        # T943 stage TD4 the trade desk's part follows System stats (hidden while service.trade is null)
        self.assertEqual(heads, [("set-ffb-h", "Force feedback"), ("set-base-h", "Base color"), ("set-app-h", "Appearance"), ("set-lay-h", "Layout"),
                                 ("set-ctl-h", "Rig controls"), ("set-term-h", "Claude terminal"),
                                 ("set-fr-h", "Frame rate capture"), ("set-st-h", "System stats"), ("set-td-h", "Trade desk"),
                                 ("set-lim-h", "Stats colors")])
        part = dlg[dlg.index('<section class="set__part" aria-labelledby="set-ctl-h">'):]
        part = part[:part.index("</section>")]
        self.assertIn('<div class="seg" role="radiogroup" aria-labelledby="set-ctl-h">', part)
        self.assertEqual(re.findall(r'<label class="seg__b"><input type="radio" name="controls" value="(\w+)"><span>(\w+)</span></label>', part),
                         [("hide", "Hide"), ("show", "Show")])
        self.assertIn('<p class="set__msg" id="set-ctl-err" role="alert" hidden><svg class="i"><use href="#i-stop"/></svg>'
                      '<span id="set-ctl-err-t"></span></p>', part)
        self.assertIn('<p class="set__help" id="set-ctl-help"></p>', part, "written by the page")
        self.assertNotIn("style=", part)

    def test_dx_r34_the_group_is_a_setting_like_the_others(self):
        groups = self.js[self.js.index("const SET_GROUPS ="):self.js.index("};", self.js.index("const SET_GROUPS ="))]
        self.assertIn('controls: "page.controls"', groups)
        names = self.js[self.js.index("const SET_NAMES ="):self.js.index("};", self.js.index("const SET_NAMES ="))]
        self.assertIn('"page.controls": "Rig controls"', names)
        self.assertIn('controls: pg.controls === "show" ? "show" : "hide"', self.body("settingsOf"),
                      "no key reads as Hide, the service's default since Dec 12 (ST-11)")
        self.assertIn('key === "page.controls" ? sp.ctlErr', self.body("lineOf"))
        self.assertIn('key === "page.controls" ? setNow.controls', self.body("settingNow"))
        self.assertNotIn(WORD_VAR, self.body("settingsOf"), "the pop-up reads the message's word, not the page's variable")
        start = self.js.index("const SET_CTL_HELP = {")
        help_ = dict(re.findall(r'(\w+): "([^"]*)"', self.js[start:self.js.index("};", start)]))
        self.assertEqual(help_, HELP)
        self.assertIn("setText(sp.ctlHelp, SET_CTL_HELP[setNow.controls])", self.body("writeSetHelp"), "the word in force")
        self.assertIn("sp.ctlErr", self.body("openSettings"), "an old refusal goes when it opens again")


# What each state message left drawn, logged right after the page's own handler ran (so in the render
# of that message), with the word written into it first. With `older` set, the Mining model's picked
# ores lose their `best_spots` and their `modules`, as a service from before T534 sends them: each card keeps
# FOUND (PG-21) and draws no MODULES line (T552, PG-22).
CTL_HOOK = r"""
(() => {
  const Real = window.EventSource;
  const c = window.__ctl = { word: null, keys: null, arrive: null, older: false, n: 0, log: [] };
  const W = function (url) {
    const es = new Real(url);
    const add = es.addEventListener.bind(es);
    es.addEventListener = (type, fn, opt) => add(type, (e) => {
      if (type !== "state") return fn(e);
      let p;
      try { p = JSON.parse(e.data); } catch (err) { return fn(e); }
      const svc = p && p.service, bd = p && p.board, m = bd && bd.model;
      if (c.word !== null && svc && typeof svc === "object") {
        if (c.word === "no key") { if (svc.page) delete svc.page.controls; }
        else if (c.word === "no page") delete svc.page;
        else if (svc.page) svc.page.controls = c.word;
      }
      if (bd && bd.view) bd.view.picked = false;          // drawn as if the view came by itself: no hand-pick bar
      if (c.keys && m && m.view === "cargo") m.keys = JSON.parse(JSON.stringify(c.keys));
      if (c.arrive && m && m.view === "travel") { m.arrive_from = "plan"; m.arrive = c.arrive.slice(); }
      if (c.older && m && Array.isArray(m.ores)) for (const o of m.ores) if (o && typeof o === "object") { delete o.best_spots; delete o.modules; }
      fn({ data: JSON.stringify(p) });
      const host = document.getElementById("view-host");
      c.n++;
      c.log.push({ n: c.n, word: !svc ? null : !svc.page ? "no page" : svc.page.controls === undefined ? "no key" : svc.page.controls,
                   model: m ? m.view : null, controls: !!(m && m.controls), view: host ? host.className : null,
                   ctl: host ? host.querySelectorAll(".ctl").length : -1, cut: host ? host.querySelectorAll(".is-cut").length : -1 });
      if (c.log.length > 40) c.log.shift();
    }, opt);
    return es;
  };
  W.CLOSED = Real.CLOSED; W.OPEN = Real.OPEN; W.CONNECTING = Real.CONNECTING;
  window.EventSource = W;
})();
"""

# The view's units the fit may drop ([data-cut]: blocks and rows), drawn or dropped, each named by its
# block's key, its class and its first words; and every drawn element whose box leaves the view region.
UNITS = r"""
(() => {
  const host = document.getElementById("view-host"), vr = document.getElementById("view").getBoundingClientRect();
  const drawn = (n) => !n.closest(".is-cut") && n.getClientRects().length > 0;
  const cls = (n) => Array.from(n.classList).filter((c) => c !== "is-cut").join(" ") || n.tagName;   // not whether the fit dropped it
  const name = (n) => { const b = n.closest(".blk"); return (b ? b.dataset.key : "?") + "|" + (n === b ? "block" : cls(n))
                          + "|" + n.textContent.replace(/\s+/g, " ").trim().slice(0, 80); };
  const units = Array.from(host.querySelectorAll("[data-cut]"));
  const over = Array.from(host.querySelectorAll("*")).filter((n) => !n.closest("svg") && drawn(n)).filter((n) => {
    const b = n.getBoundingClientRect();
    return b.width > 0 && b.height > 0 && (b.left < vr.left - 0.5 || b.right > vr.right + 0.5 || b.top < vr.top - 0.5 || b.bottom > vr.bottom + 0.5);
  }).map((n) => n.className + ": " + n.textContent.slice(0, 40));
  return { drawn: units.filter(drawn).map(name), cut: units.filter((n) => !drawn(n)).map(name), over: over,
           ctl: host.querySelectorAll(".ctl").length, blocks: Array.from(host.children).filter(drawn).map((n) => n.dataset.key),
           region: [Math.round(vr.width), Math.round(vr.height)] };
})()
"""

# The pop-up: its parts and Done, whether each is inside the box as it shows, and whether the box scrolls.
POPUP_BOX = r"""
(() => {
  const d = document.getElementById("settings"), b = d.querySelector(".set__box"), br = b.getBoundingClientRect(), r = d.getBoundingClientRect();
  const inside = (el) => { const x = el.getBoundingClientRect(); return x.height > 0 && x.top >= br.top - 0.5 && x.bottom <= br.bottom + 0.5
                                                                    && x.left >= br.left - 0.5 && x.right <= br.right + 0.5; };
  // the parts in the pop-up as drawn: the Force feedback part is hidden while the service is not installed (stage B3b-2)
  const items = Array.from(d.querySelectorAll(".set__part:not([hidden])")).map((p) => [p.querySelector("h3").textContent, p]).concat([["Done", document.getElementById("set-done")]]);
  return { items: items.map((x) => x[0]), out: items.filter((x) => !inside(x[1])).map((x) => x[0]),
           scrolls: b.scrollHeight > b.clientHeight + 1, overflowY: getComputedStyle(b).overflowY,
           inWindow: r.top >= -0.5 && r.bottom <= innerHeight + 0.5 && r.left >= -0.5 && r.right <= innerWidth + 0.5,
           h: Math.round(r.height), ih: innerHeight };
})()
"""

CTL_STATE = r"""
(() => {
  const d = document.getElementById("settings");
  const err = document.getElementById("set-ctl-err");
  return { open: d.open, radios: Array.from(d.querySelectorAll('input[name="controls"]')).map((r) => [r.value, r.checked, r.disabled]),
           err: err.hidden ? null : err.textContent, help: document.getElementById("set-ctl-help").textContent,
           busy: Array.from(d.querySelectorAll("[aria-busy=true]")).map((e) => e.textContent.trim()) };
})()
"""
LABEL = '#settings label.seg__b:has(input[name="controls"][value="%s"])'


def fits_whole(room):
    """The units of ROOM's result still dropped that the fit should have put back: those that fit alone,
    less a kind of card line held by a more important kind still dropped."""
    return [f["name"] for f in room["fits"] if f["level"] is None or not any(k < f["level"] for k in room["kinds"])]

# The fit's use of the room (T524), read without changing what is drawn (everything is put back in the
# same call, so no frame passes): the view's bottom padding as drawn and as the stylesheet has it;
# whether the view overflows with the stylesheet's padding, and with one pixel more than drawn; each block of the view whose element
# children are all dropped, with how many boxes it draws; each unit still dropped (a kind of card line
# with every line of its kind) that fits when put back alone, its block un-hollowed for the try; and the
# levels of the kinds still dropped (`kinds`). A kind that fits alone stays dropped by design while a
# more important kind (a lower level) stays dropped: the kinds are one run (NP-R46), see fits_whole().
ROOM = r"""
(() => {
  const v = document.getElementById("view"), host = document.getElementById("view-host");
  const over = () => v.scrollHeight > v.clientHeight + 1;
  const pad = parseFloat(getComputedStyle(v).paddingBottom);
  const given = v.style.paddingBottom;
  v.style.paddingBottom = "";
  const base = parseFloat(getComputedStyle(v).paddingBottom), overAtBase = over();
  v.style.paddingBottom = (pad + 1) + "px";
  const overAtMore = over();
  v.style.paddingBottom = given;
  const emptyBlocks = Array.from(host.children).filter((b) => b.children.length > 0
    && Array.from(b.children).every((k) => k.classList.contains("is-cut"))).map((b) => [b.dataset.key, b.getClientRects().length]);
  const fits = [], seen = new Set();
  for (const n of host.querySelectorAll("[data-cut].is-cut")) {
    if (seen.has(n)) continue;
    const u = n.dataset.group ? Array.from(host.querySelectorAll("[data-cut].is-cut")).filter((g) => g.dataset.group === n.dataset.group) : [n];
    for (const g of u) seen.add(g);
    const blks = new Set(u.map((g) => g.closest(".blk")).filter((b) => b && b.classList.contains("is-hollow")));
    for (const g of u) g.classList.remove("is-cut");
    for (const b of blks) b.classList.remove("is-hollow");
    if (!over()) fits.push({ name: n.className + ": " + n.textContent.replace(/\s+/g, " ").trim().slice(0, 40),
                             level: n.dataset.group ? +n.dataset.cut : null });
    for (const g of u) g.classList.add("is-cut");
    for (const b of blks) b.classList.add("is-hollow");
  }
  const kinds = Array.from(host.querySelectorAll("[data-cut][data-group].is-cut")).map((g) => +g.dataset.cut);
  return { pad: pad, base: base, overAtBase: overAtBase, overAtMore: overAtMore, emptyBlocks: emptyBlocks, fits: fits, kinds: kinds,
           isOver: v.classList.contains("is-over") };
})()
"""


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class SwitchInTheBrowser(unittest.TestCase):
    """DX-R30 to DX-R32, DX-R34 to DX-R36 on one real service and one page (the module's docstring)."""

    @classmethod
    def setUpClass(cls):
        cls.scene = T.Scene("run_a.log", until=T.SCAN_UNTIL, plan=T.PICK_NO_PLAN, terminal=True, stream=True,
                            settings=dict(T.CONTROLS_SHOWN, keepalive_seconds=2))     # the service's own word: "show"
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(CTL_HOOK,))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
            raise AssertionError("the page drew nothing")
        cls.page.js("window.__loaded = performance.timeOrigin")          # a reload would lose it
        cls.loaded = cls.page.js("window.__loaded")
        cls.speed = 300
        cls.shown = None
        cls.page.js("window.scdash.post('/api/picks/ores', %s)" % json.dumps({"ores": [{"ore": "Laranite", "min_quality": 600},
                                                                                      {"ore": "Titanium", "min_quality": None}]}))

    @classmethod
    def tearDownClass(cls):
        try:
            cls.page.js("window.__ctl.word = null; window.scdash.post('/api/view/live', {})")
        except Exception:
            pass

    def tearDown(self):
        self.page.call("Fetch.disable")
        self.page.js("(() => { const d = document.getElementById('settings'); if (d.open) d.close(); })()")
        self.page.js("window.__ctl.word = null; window.__ctl.keys = null; window.__ctl.older = false")
        self.shape(1920, 1080, "on")
        self.assertEqual(self.page.js("window.__loaded"), self.loaded, "the page was never loaded again")

    # --- helpers
    def shape(self, w, h, term):
        self.page.size(w, h)
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.3)

    def view(self, name):
        if type(self).shown != name:
            self.page.js("window.scdash.post('/api/view', {view: %s})" % json.dumps(name))
            type(self).shown = name
        self.message(None)
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--%s'" % name, 20), name)

    def message(self, word):
        """One more state message, with `word` written into it (None: the service's own); its log entry."""
        self.page.js("window.__ctl.word = %s" % json.dumps(word))
        n = self.page.js("window.__ctl.n")
        type(self).speed += 1
        self.scene.stream.seat(speed=float(self.speed), power=T._power_all())
        self.assertTrue(self.page.wait("window.__ctl.n > %d" % n, 20), "a message came")
        time.sleep(0.4)
        last = self.page.js("window.__ctl.log[window.__ctl.log.length - 1]")
        if word is not None:
            self.assertEqual(last["word"], word, "the message carried the word written into it")
        return last

    def units(self):
        return self.page.js(UNITS)

    def wait_word(self, word, seconds=20):
        """Until a message carries `word` as the service's own (the hook writes nothing): its log entry."""
        ok = self.page.wait("window.__ctl.log.length > 0 && window.__ctl.log[window.__ctl.log.length - 1].word === %s"
                            % json.dumps(word), seconds)
        self.assertTrue(ok, "a message with %r: %s" % (word, self.page.js("window.__ctl.log.slice(-3)")))
        return self.page.js("window.__ctl.log[window.__ctl.log.length - 1]")

    def open_popup(self):
        self.page.click("#sw-gear")
        self.assertTrue(self.page.wait("document.getElementById('settings').open", 5), "the gear opened nothing")
        time.sleep(0.2)

    def held(self, seconds=10):
        end = time.monotonic() + seconds
        while True:
            self.page.pump(0.1)
            got = self.page.take_events("Fetch.requestPaused")
            if got or time.monotonic() >= end:
                return got

    def fulfill(self, request, status, body):
        import base64
        self.page.call("Fetch.fulfillRequest", {"requestId": request["params"]["requestId"], "responseCode": status,
                                                "responseHeaders": [{"name": "Content-Type", "value": "application/json"}],
                                                "body": base64.b64encode(json.dumps(body).encode()).decode()})

    # --- DX-R30
    def test_dx_r30_one_block_with_show_none_with_hide_or_without_the_key(self):
        """Since Dec 12 a message without the key, or without `service.page`, hides the block, as the
        service's own default does (ST-11, task T673); until then it showed it."""
        problems = []
        for name in VIEWS:
            self.view(name)
            for word in ("hide", "show", "no key", "no page"):
                last = self.message(word)
                self.assertEqual(last["model"], name)
                self.assertTrue(last["controls"], "the %s model has controls" % name)
                want = 1 if word == "show" else 0
                if last["ctl"] != want:
                    problems.append("%s %s: %d blocks in the message's render" % (name, word, last["ctl"]))
                for w, h, term in T.FOUR_SHAPES:
                    self.shape(w, h, term)
                    got = self.page.js("document.querySelectorAll('#view-host .ctl').length")
                    if got != want:
                        problems.append("%s %s %dx%d %s: %d .ctl" % (name, word, w, h, term, got))
                self.shape(1920, 1080, "on")
        self.assertEqual(problems, [])

    # --- DX-R31
    def test_dx_r31_the_change_comes_in_the_message_with_no_reload(self):
        self.view("mining")
        self.shape(1080, 1920, "on")
        first = self.message("show")
        hidden = self.message("hide")
        back = self.message("show")
        self.assertEqual((first["ctl"], hidden["ctl"], back["ctl"]), (1, 0, 1), "in the render of each message")
        self.assertLess(hidden["cut"], first["cut"], "the fit ran in the message that hid the block: less is dropped")
        self.assertEqual(back["cut"], first["cut"], "and back as it was")
        # the service's own word, set through its route (the real path: config.json, the live look, the message)
        self.page.js("window.__ctl.word = null")
        try:
            a = self.page.js("window.scdash.post('/api/settings', {key: 'page.controls', value: 'hide'})")
            self.assertTrue(a and a.get("ok"), a)
            self.assertEqual(self.wait_word("hide")["ctl"], 0)
        finally:
            a = self.page.js("window.scdash.post('/api/settings', {key: 'page.controls', value: 'show'})")
        self.assertTrue(a and a.get("ok"), a)
        self.assertEqual(self.wait_word("show")["ctl"], 1)
        self.assertEqual(self.page.js("performance.getEntriesByType('navigation').length"), 1)

    # --- ST-11: the default
    def test_st11_a_config_without_the_key_hides_the_block(self):
        """The default since Dec 12 (the user: the rig controls not shown unless enabled; DECISIONS ST-11,
        task T673): with `page.controls` gone from config.json the service sends its default, "hide", and
        the page draws no controls block; with it back ("show") the block comes back, with no reload."""
        self.view("mining")
        self.shape(1080, 1920, "on")
        self.page.js("window.__ctl.word = null")
        path = self.scene.inst.data / "config.json"
        given = path.read_text(encoding="utf-8")
        conf = json.loads(given)
        self.assertEqual(conf["page"].get("controls"), "show", "the class's scene shows the block")
        self.assertEqual(self.wait_word("show")["ctl"], 1)

        def write(text):                                     # whole, as an editor saves it
            tmp = path.with_name("config.json.edit")
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(path)

        try:
            write(json.dumps(dict(conf, page={k: v for k, v in conf["page"].items() if k != "controls"})))
            last = self.wait_word("hide")
            self.assertEqual((last["model"], last["controls"], last["ctl"]), ("mining", True, 0),
                             "the model has controls, and none is drawn")
            self.assertEqual(self.page.js("document.querySelectorAll('#view-host .ctl').length"), 0)
        finally:
            write(given)
        self.assertEqual(self.wait_word("show")["ctl"], 1, "back with the key")
        self.assertEqual(self.page.js("performance.getEntriesByType('navigation').length"), 1)

    # --- DX-R32
    def test_dx_r32_mining_portrait_band_on_gets_the_room(self):
        self.view("mining")
        self.shape(1080, 1920, "on")
        self.message("show")
        shown = self.units()
        self.message("hide")
        hidden = self.units()
        self.assertEqual((shown["ctl"], hidden["ctl"]), (1, 0))
        gained = [u for u in hidden["drawn"] if u in shown["cut"]]
        self.assertTrue(gained, "a block or row dropped with the controls shown is drawn with them hidden: shown %s, hidden %s"
                        % (shown, hidden))
        self.assertEqual((shown["over"], hidden["over"]), ([], []), "nothing leaves the view region")

    # --- T524
    def test_t524_mining_portrait_band_on_hide_uses_the_room(self):
        """The brief's frame: the row of panes, its one pane (Refine) dropped, takes no room, and the
        bottom padding gives what MOST on both cards needs (2 px short without it), no more. That case is
        the cards as T524 measured them, each with its FOUND line: here a payload without best spots, as
        a service from before T534 sends it (PG-21: no list to draw, the card keeps FOUND).

        With the best-spots lists in FOUND's place (T536, PG-21) the cards are taller, and in this frame
        each list gives way at FOUND's level (2.7) after QUALITY and MOST: no unit still dropped fits back
        even with the 8 px the padding may give, so the padding stays whole (T545, Dec 9: this test held
        MOST drawn on both cards, which the lists' height ended)."""
        self.view("mining")
        self.shape(1080, 1920, "on")
        self.message("hide")
        u, room = self.units(), self.page.js(ROOM)
        for kind in ("ores|bsl|Best spots", "ores|ofact|Quality", "ores|ofact|Most"):
            self.assertEqual(len([x for x in u["cut"] if x.startswith(kind)]), 2, "%s gives way on both cards: %s" % (kind, u))
        self.assertEqual(room["pad"], room["base"], "the padding gives nothing for nothing: %s" % room)
        snug = self.page.js("(() => { const v = document.getElementById('view'), was = v.style.paddingBottom;"
                            " v.style.paddingBottom = '%dpx'; try { return %s; } finally { v.style.paddingBottom = was; } })()"
                            % (room["base"] - 8, ROOM.strip()))
        self.assertEqual(snug["pad"], room["base"] - 8, snug)
        self.assertEqual(fits_whole(snug), [], "with the 8 px the padding may give, still no unit comes back whole")
        self.assertTrue(room["emptyBlocks"], "a block with every child dropped (the row of panes): %s" % room)
        self.assertEqual([b for b in room["emptyBlocks"] if b[1]], [], "a block with every child dropped draws no box")
        self.assertEqual(fits_whole(room), [], "no unit still dropped fits back whole")
        self.assertEqual((u["over"], room["isOver"]), ([], False), "nothing leaves the view region")

        # the case T524 measured: the cards with FOUND
        self.page.js("window.__ctl.older = true")
        self.message("hide")
        u, room = self.units(), self.page.js(ROOM)
        self.assertEqual([x for x in u["drawn"] + u["cut"] if x.startswith("ores|bsl")], [], "no list without best spots: %s" % u)
        self.assertEqual(len([x for x in u["drawn"] + u["cut"] if x.startswith("ores|ofact|Found")]), 2, "each card keeps FOUND: %s" % u)
        most = [x for x in u["drawn"] if x.startswith("ores|ofact|Most")]
        self.assertEqual(len(most), 2, "MOST is drawn on both cards: %s" % u)
        self.assertTrue(room["emptyBlocks"], "a block with every child dropped (the row of panes): %s" % room)
        self.assertEqual([b for b in room["emptyBlocks"] if b[1]], [], "a block with every child dropped draws no box")
        self.assertEqual(room["base"], 24.0)
        self.assertTrue(16 <= room["pad"] < room["base"], "the padding gave, at most 8 px: %s" % room)
        self.assertTrue(room["overAtBase"], "and only for MOST: with all 24 px the view overflows")
        self.assertTrue(room["overAtMore"], "and no more than it needs: with one pixel more the view overflows")
        self.assertEqual(fits_whole(room), [], "no unit still dropped fits back whole")
        self.assertEqual((u["over"], room["isOver"]), ([], False), "nothing leaves the view region")

    def test_t524_the_padding_never_gives_for_nothing(self):
        """Frames where units stay dropped and none would come back with the 8 px: the padding stays at
        24 px (portrait, band off, Hide: the Readings foot needs 17 more; portrait, band on, Show: the
        cards' CRAFTS lines need more, the first to come back since the best-spots lists stand in FOUND's
        place, T536). In every frame of both words no block with every child dropped
        draws a box, and no unit still dropped fits back whole."""
        self.view("mining")
        problems = []
        for word in ("show", "hide"):
            self.message(word)
            for w, h, term in T.FOUR_SHAPES:
                self.shape(w, h, term)
                u, room = self.units(), self.page.js(ROOM)
                at = "%s %dx%d %s" % (word, w, h, term)
                if [b for b in room["emptyBlocks"] if b[1]]:
                    problems.append("%s: a block with every child dropped draws a box: %s" % (at, room["emptyBlocks"]))
                if fits_whole(room):
                    problems.append("%s: still dropped but fits whole: %s" % (at, fits_whole(room)))
                if u["over"] or room["isOver"]:
                    problems.append("%s: leaves the view region: %s" % (at, u["over"]))
                if (word, w, h, term) in (("hide", 1080, 1920, "off"), ("show", 1080, 1920, "on")):
                    if not u["cut"]:
                        problems.append("%s: the scene drops nothing, so it tests nothing" % at)
                    if room["pad"] != room["base"]:
                        problems.append("%s: the padding gave %s px for nothing" % (at, room["base"] - room["pad"]))
                elif room["pad"] != room["base"] and not room["overAtBase"]:
                    problems.append("%s: the padding gave %s px though the view fits without it" % (at, room["base"] - room["pad"]))
        self.assertEqual(problems, [])

    # --- DX-R34
    def test_dx_r34_a_click_sends_one_change_and_the_cell_follows_the_message(self):
        self.view("travel")
        self.message(None)
        self.open_popup()
        s = self.page.js(CTL_STATE)
        self.assertEqual([r[:2] for r in s["radios"]], [["hide", False], ["show", True]])
        self.assertEqual(s["help"], HELP["show"])
        self.page.call("Fetch.enable", {"patterns": [{"urlPattern": "*/api/settings*"}]})
        self.page.click(LABEL % "hide")
        got = self.held()
        self.assertEqual(len(got), 1)
        req = got[0]["params"]["request"]
        self.assertEqual((req["method"], json.loads(req["postData"])), ("POST", {"key": "page.controls", "value": "hide"}))
        self.assertEqual(self.page.js(CTL_STATE)["busy"], ["Hide"], "on its way: the clicked cell is busy, as in every group")
        self.fulfill(got[0], 200, {"ok": True, "value": "hide", "changed": True, "applied": True})
        # Taken, and no message carries it (the service behind the intercepted request still runs with
        # "show"): the help line stays Show's, and when the hold ends the cells show Show again.
        self.message(None)
        self.assertEqual(self.held(1.0), [], "one request, no more")
        self.assertEqual(self.page.js(CTL_STATE)["help"], HELP["show"], "the help line follows the message")
        self.assertTrue(self.page.wait("document.querySelectorAll('#settings [aria-busy=true]').length === 0", 20), "the hold ended")
        self.message(None)
        s = self.page.js(CTL_STATE)
        self.assertEqual((s["radios"], s["help"]), ([["hide", False, False], ["show", True, False]], HELP["show"]),
                         "the click did not set it: the message did not carry it")
        # a message that carries it, with no click: the cells and the help follow it
        self.message("hide")
        self.assertTrue(self.page.wait("document.querySelector('input[name=controls][value=hide]').checked", 5))
        s = self.page.js(CTL_STATE)
        self.assertEqual((s["radios"], s["help"], s["busy"]), ([["hide", True, False], ["show", False, False]], HELP["hide"], []))
        # a refusal is said in the part's own line, and the cells show what is in force
        self.page.click(LABEL % "show")
        got = self.held()
        self.assertEqual(len(got), 1)
        self.assertEqual(json.loads(got[0]["params"]["request"]["postData"]), {"key": "page.controls", "value": "show"})
        reason = "data/config.json changed while it was being written: nothing was changed, try again"
        self.fulfill(got[0], 503, {"error": reason})
        self.assertTrue(self.page.wait("!document.getElementById('set-ctl-err').hidden", 5))
        s = self.page.js(CTL_STATE)
        self.assertEqual(s["err"], "Not saved: " + reason + ".")
        self.assertEqual([r[:2] for r in s["radios"]], [["hide", True], ["show", False]])
        self.assertEqual(self.page.js("document.getElementById('set-ctl-err').parentElement.querySelector('h3').id"), "set-ctl-h")
        self.assertTrue(self.page.js("document.getElementById('set-lay-err').hidden && document.getElementById('set-term-err').hidden"),
                        "only its own line")

    # --- DX-R35
    def test_dx_r35_the_seven_parts_and_done_in_the_box(self):
        """The pop-up's parts and Done, in portrait all in sight; since stage F3 six parts, the sixth
        Frame rate capture (DECISIONS ST-14: in landscape the box scrolls and Done is below the fold);
        since T658 stage S3 seven, the seventh System stats; since stage S6 (T674) eight, Stats colors, with the
        pop-up drawn smaller to fit (DECISIONS ST-16), so portrait still shows all with no scroll."""
        self.message(None)
        self.open_popup()
        got = {}
        for w, h in ((1080, 1920), (1920, 1080)):
            for term in ("on", "off"):
                self.shape(w, h, term)
                got[(w, h, term)] = self.page.js(POPUP_BOX)
        for k, g in got.items():
            self.assertEqual(g["items"], ["Base color", "Appearance", "Layout", "Rig controls", "Claude terminal",
                                          "Frame rate capture", "System stats", "Trade desk", "Stats colors", "Done"], k)   # Trade desk: plan T943 TD4
            self.assertTrue(g["inWindow"], (k, g))
        for term in ("on", "off"):
            g = got[(1080, 1920, term)]
            self.assertEqual((g["out"], g["scrolls"]), ([], False), "portrait: all in sight, no scroll %s" % g)
            g = got[(1920, 1080, term)]
            # landscape: all in sight, or the box scrolls inside itself as it does in a short window (the
            # report says which; at the time of stage DX-P1: see the stage's notes)
            if g["scrolls"]:
                self.assertIn(g["overflowY"], ("auto", "scroll"), g)
            else:
                self.assertEqual(g["out"], [], g)
        print("\nDX-R35 at 1920x1080: %s" % ("the pop-up scrolls" if got[(1920, 1080, "on")]["scrolls"] else "no scroll"),
              {"%dx%d %s" % k: (g["h"], g["scrolls"], g["out"]) for k, g in got.items()}, file=sys.stderr)

    # --- DX-R36
    def test_dx_r36_the_rig_reference_is_the_same_and_the_keys_line_goes_too(self):
        """Cargo's "At a stop" line stayed until Dec 25 (the user: hidden with the rest)."""
        self.view("reference")
        rows = "(() => { const r = document.querySelector('#view-host .rig'); return r && !r.querySelector('.rig__wait') ? " \
               "[r.textContent, r.querySelectorAll('*').length] : null; })()"
        self.message("show")
        self.assertTrue(self.page.wait(rows, 20), "the rig reference drew")
        shown = self.page.js(rows)
        self.message("hide")
        hidden = self.page.js(rows)
        self.assertEqual(hidden, shown)
        self.assertGreater(shown[1], 100, "the reference's rows are there")
        self.page.js("window.__ctl.keys = %s" % json.dumps(KEYS_LINE))
        self.view("cargo")
        line = "(() => { const k = document.querySelector('#view-host > [data-key=keys]'); return k && !k.closest('.is-cut') " \
               "&& k.getClientRects().length > 0 ? k.textContent : null; })()"
        last = self.message("hide")
        self.assertEqual((last["ctl"], self.page.js(line)), (0, None))
        self.message("show")
        self.assertEqual(self.page.js(line), "At a stop" + KEYS_LINE[0]["where"] + KEYS_LINE[0]["what"])

    def test_the_knob_step_on_arrival_goes_with_the_rest_and_the_plans_own_words_stay(self):
        self.page.js("window.__ctl.arrive = %s" % json.dumps(ARRIVE))
        self.addCleanup(self.page.js, "window.__ctl.arrive = null")
        self.view("travel")
        lines = "Array.from(document.querySelectorAll('#view-host .arrive li')).map((x) => x.textContent)"
        self.message("hide")
        self.assertEqual(self.page.js(lines), ARRIVE[1:])
        self.message("show")
        self.assertEqual(self.page.js(lines), ARRIVE)


if __name__ == "__main__":
    unittest.main()
