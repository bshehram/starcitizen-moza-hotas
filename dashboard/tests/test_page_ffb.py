"""Force feedback on the page (plan T693 stage B3b-2; DECISIONS TM-27 and ST-18; the design is
dashboard/data/design/ffb/, T717): the FFB row under LAMP in the ship band, the settings pop-up's first part
(the switch, the state line, "Strength and effects") and the window of its own, all from the message's
`service.ffb` (STATE.md, "Force feedback").

Read as text (no browser): no effect name, no cap figure, no "knob" and no HTML written in the code. In
headless Edge (through tools/headless.py, as every test browser here): a real service instance on the sample
log with a played telemetry stream (seated, so the band shows) and a force feedback folder of its own
(SCDASH_TEST_FFB: a `lock` file, so it counts as installed), with a hook installed before the page's script
that records each POST to /api/ffb (`window.__ffbPosts`), can answer one itself (`window.__ffbAnswer`), and
can put another `service.ffb` in each state message (`window.__ffbOver`, `window.__restate()`). The test for
V8 lets the real `python ffb/scffb.py set` write the folder's settings.json.

Each test is named for the requirement of the brief it shows (V1 to V17)."""
import json
import re
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib  # noqa: F401 - the path to scdash
import test_page_browser as B
from scdash import ffb as ffbmod

WEB = Path(__file__).resolve().parent.parent / "web"
EFFECTS7 = ("boost", "gear", "vtol", "touchdown", "countermeasure", "buffet", "stiffness")
LABELS7 = ("Boost", "Touchdown", "Countermeasures", "Buffet", "Stiffness")


def read(name):
    return (WEB / name).read_text(encoding="utf-8")


def ffb_code(js):
    a = js.index("// ---------------------------------------------------------------- force feedback")
    return js[a:js.index("function wireSettings()", a)]


def ffb_markup(html):
    a = html.index('<section class="set__part" id="set-ffb"')
    part = html[a:html.index("</section>", a)]
    b = html.index('<dialog class="set" id="ffbw"')
    return part + html[b:html.index("</dialog>", b)]


def ffb_css(css):
    return "\n".join(line for line in css.splitlines() if "ffb" in line)


class FfbAsText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js, cls.html, cls.css = read("app.js"), read("index.html"), read("style.css")
        cls.code, cls.markup = ffb_code(cls.js), ffb_markup(cls.html)

    def test_v13_no_cap_figure_in_the_page(self):
        for n in ("25", "60", "75", "80"):
            self.assertNotRegex(self.code, r"(?<![\w.])%s(?![\w.])" % n, "a cap figure in the code")
            self.assertNotIn(n + " %", self.markup)
        self.assertIn("ffbPct(f.cap)", self.code, "the cap line words the message's cap")

    def test_v14_no_effect_name_in_the_page(self):
        for name in EFFECTS7:
            self.assertNotIn('"%s' % name, self.code, name)
            self.assertNotIn(name, self.markup.lower().replace("ffb", ""), name)
        for label in LABELS7:
            self.assertNotIn(label, self.code)
            self.assertNotIn(label, self.markup)
        self.assertIn("for (const name of names)", self.code, "the rows are the message's names")

    def test_v15_text_as_text(self):
        for bad in ("innerHTML", "insertAdjacentHTML", "outerHTML"):
            self.assertNotIn(bad, self.code)
        self.assertNotRegex(self.code, r"--c-|#[0-9a-fA-F]{6}\b|rgba?\(", "a color written in app.js")

    def test_v17_no_knob_word(self):
        for text in (self.code, self.markup, ffb_css(self.css)):
            self.assertNotRegex(text, r"(?i)knob")

    def test_the_part_is_first_and_the_window_follows_the_settings_dialog(self):
        dlg = self.html[self.html.index('<dialog class="set" id="settings"'):self.html.index("</dialog>")]
        heads = re.findall(r'<h3 class="cap" id="(set-[\w-]+)">', dlg)
        self.assertEqual(heads[0], "set-ffb-h")
        self.assertGreater(self.html.index('id="ffbw"'), self.html.index('id="settings"'))
        self.assertNotIn("style=", self.markup)

    def test_only_the_rules_the_build_uses(self):
        sels = set(re.findall(r"\.(?:ffb|ffbset|rd--ffb|si--ffb)[\w-]*", self.css))
        self.assertFalse({".rd--ffb", ".si--ffb", ".ffbset__none"} & sels, sels)


HOOK = r"""
(() => {
  const Real = window.EventSource;
  window.__ffbOver = undefined;       // undefined: the message as sent; else the service.ffb put in each message
  window.__ffbAnswer = null;          // {status, body}: answer the next POST /api/ffb with it (not sent on)
  window.__ffbPosts = [];
  window.__lastState = null;
  let stateFn = null;
  const realFetch = window.fetch;
  window.fetch = function (url, opts) {
    if (opts && opts.method === "POST" && String(url).indexOf("/api/ffb") >= 0) {
      window.__ffbPosts.push(JSON.parse(opts.body));
      const a = window.__ffbAnswer;
      if (a) {
        window.__ffbAnswer = null;
        return Promise.resolve(new Response(JSON.stringify(a.body), { status: a.status, headers: { "Content-Type": "application/json" } }));
      }
    }
    return realFetch.apply(this, arguments);
  };
  const W = function (url) {
    const es = new Real(url);
    const add = es.addEventListener.bind(es);
    es.addEventListener = (type, fn, opt) => {
      if (type !== "state") return add(type, fn, opt);
      stateFn = (e) => {
        window.__lastState = e.data;
        if (window.__ffbOver === undefined) return fn(e);
        const p = JSON.parse(e.data);
        if (p.service) p.service.ffb = window.__ffbOver;
        return fn({ data: JSON.stringify(p) });
      };
      return add(type, stateFn, opt);
    };
    return es;
  };
  W.CLOSED = Real.CLOSED; W.OPEN = Real.OPEN; W.CONNECTING = Real.CONNECTING;
  window.EventSource = W;
  window.__restate = () => { if (stateFn && window.__lastState) stateFn({ data: window.__lastState }); };
})();
"""

FIT = r"""((id) => { const d = document.getElementById(id), b = d.querySelector('.set__box');
  let min = 99;
  for (const el of d.querySelectorAll('*')) {
    if (el.closest('svg') || !el.getClientRects().length) continue;
    if (!Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
    min = Math.min(min, parseFloat(getComputedStyle(el).fontSize));
  }
  return { open: d.open, step: d.dataset.step || null, fits: b.scrollHeight <= b.clientHeight + 1, min: min,
           box: [b.clientWidth, b.clientHeight, b.scrollWidth, b.scrollHeight] }; })"""

BAND = r"""(() => { const band = document.getElementById('band');
  const r = (e) => { const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.width), Math.round(b.height)]; };
  const cells = Array.from(band.children).filter((e) => e.getClientRects().length);
  const tops = Array.from(new Set(cells.map((c) => r(c)[1])));
  const lamp = band.querySelector('.rd--lamp'), row = band.querySelector('.rd--ffbrow'), w = band.querySelector('.rd--ffbrow .ffb');
  const view = document.getElementById('view');
  return { lines: tops.length, band: r(band), lamp: lamp.className, lampBox: r(lamp), lights: r(band.querySelector('.rd--lights')),
           row: !!row && !row.hidden, word: w ? w.textContent : null, wordCls: w ? w.className : null,
           wordFont: w ? parseFloat(getComputedStyle(w).fontSize) : null, wordH: w && w.getClientRects().length ? r(w)[3] : null,
           wordFull: w ? w.scrollWidth <= w.clientWidth + 1 : null, view: r(view) }; })()"""

LOOK = r"""((sel) => { const w = document.querySelector(sel), cs = getComputedStyle(w), b = getComputedStyle(w, '::before');
  const probe = (v) => { const s = document.createElement('span'); s.style.color = 'var(' + v + ')'; document.body.append(s);
                         const c = getComputedStyle(s).color; s.remove(); return c; };
  const i = w.querySelector('svg');
  return { color: cs.color, before: b.display === 'none' ? null : b.backgroundColor, icon: !!i && !i.hasAttribute('hidden'),
           text: probe('--c-text'), text2: probe('--c-text-2'), text3: probe('--c-text-3'), bad: probe('--c-bad'),
           accent: probe('--c-accent'), word: w.textContent, ws: cs.whiteSpace }; })"""


def block(**kw):
    """An invented service.ffb (STATE.md's shape); `n` effects named e1..eN unless `effects` is given."""
    n = kw.pop("n", 7)
    effects = kw.pop("effects", None)
    if effects is None:
        effects = [{"name": "e%d" % (i + 1), "label": "Effect %d" % (i + 1), "text": "A line for effect %d" % (i + 1),
                    "on": i % 3 != 2, "strength": 70} for i in range(n)]
    b = {"known": True, "word": "Live", "kind": "live", "text": "Effects play now.", "enabled": True, "settings": "ok",
         "master": 80, "cap": 75, "effects": effects}
    b.update(kw)
    return b


SEVEN = [{"name": n, "label": n.title(), "text": "line", "on": True, "strength": 70} for n in ("boost", "e2", "e3", "e4", "e5", "e6", "e7")]


@unittest.skipUnless(B.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class FfbInTheBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ffb_dir = Path(tempfile.mkdtemp(prefix="scdash-ffb-"))
        cls.addClassCleanup(shutil.rmtree, cls.ffb_dir, True)
        (cls.ffb_dir / "lock").write_bytes(b"")
        cls.scene = B.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=B.RUN_A_PLAN, terminal=True, stream=True,
                            settings={"keepalive_seconds": 2}, env={"SCDASH_TEST_FFB": str(cls.ffb_dir)})
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = B.Edge(B.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(B.GUARD, HOOK))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
            raise AssertionError("the page drew nothing")
        cls.page.size(1080, 1920)
        cls.seat(214, cls="ORIG_m80", entity="TEST_M80_1", gear="DEPLOYED", vtol="DEPLOYED", coupled=True, cm=(24, 16),
                 lights=True, lamp=False)

    @classmethod
    def seat(k, speed, **kw):  # noqa: N805 (a class method whose keywords include `cls`, the ship's class)
        import test_readouts as rd
        kw.setdefault("power", rd.POWER_ALL)
        k.scene.stream.seat(speed=float(speed), **kw)
        ok = k.page.wait("(() => { const n = document.querySelector('#band .rd__n'); return !!n && n.textContent === %s"
                           " && document.getElementById('band').getClientRects().length > 0; })()" % json.dumps("{:,}".format(int(speed))), 20)
        if not ok:
            raise AssertionError("not seated at %s" % speed)

    def setUp(self):
        self.page.size(1080, 1920)
        self.over(block())

    def tearDown(self):
        self.page.js("(() => { for (const id of ['ffbw', 'settings']) { const d = document.getElementById(id); if (d.open) d.close(); } })()")
        self.page.js("window.__ffbAnswer = null; window.__ffbPosts = []")
        time.sleep(B.SETTLE)

    # helpers
    def over(self, b):
        self.page.js("window.__ffbOver = %s; window.__restate()" % ("undefined" if b is Ellipsis else json.dumps(b)))
        time.sleep(0.25)

    def band(self):
        return self.page.js(BAND)

    def open_settings(self):
        if not self.page.js("document.getElementById('settings').open"):
            self.page.click("#sw-gear")
            self.assertTrue(self.page.wait("document.getElementById('settings').open", 5))
        time.sleep(0.3)

    def open_window(self):
        self.open_settings()
        self.page.js("document.getElementById('set-ffb-open').scrollIntoView({block: 'center'})")
        time.sleep(0.1)
        self.page.click("#set-ffb-open")
        self.assertTrue(self.page.wait("document.getElementById('ffbw').open", 5))
        time.sleep(0.3)

    def fit(self, dlg):
        return self.page.js(FIT + "(%s)" % json.dumps(dlg))

    def posts(self):
        return self.page.js("window.__ffbPosts")

    def key(self, name, code):
        for kind in ("rawKeyDown", "keyUp"):
            self.page.call("Input.dispatchKeyEvent", {"type": kind, "key": name, "code": name, "windowsVirtualKeyCode": code})
            if kind == "rawKeyDown" and name == "Enter":
                self.page.call("Input.dispatchKeyEvent", {"type": "char", "text": "\r", "key": "Enter"})

    def field_sel(self, name):
        return '#ffbw input[data-ffb="%s"]' % ("master" if name == "master" else name + ".strength")

    def type_in(self, name, text):
        sel = self.field_sel(name)
        self.page.js("document.querySelector(%s).scrollIntoView({block: 'center'})" % json.dumps(sel))
        time.sleep(0.15)
        self.page.click(sel)
        self.page.js("document.querySelector(%s).select()" % json.dumps(sel))
        self.page.type_text(text)

    def value(self, name):
        return self.page.js("document.querySelector(%s).value" % json.dumps(self.field_sel(name)))

    def disabled_all(self):
        return self.page.js("Array.from(document.querySelectorAll('#set-ffb input, #ffbw input')).map((i) => i.disabled)")

    # V1
    def test_v1_nothing_without_the_block(self):
        for w, h in ((1080, 1920), (1920, 1080)):
            self.page.size(w, h)
            self.over(None)
            b = self.band()
            self.assertFalse(b["row"], (w, h))
            self.assertEqual(b["lamp"], "rd rd--lamp")
            self.assertEqual(b["lampBox"][3], b["lights"][3], "LAMP's cell as tall as Lights', one row")
            self.open_settings()
            self.assertTrue(self.page.js("document.getElementById('set-ffb').hidden"))
            self.page.js("document.getElementById('set-ffb-open').click()")
            time.sleep(0.2)
            self.assertFalse(self.page.js("document.getElementById('ffbw').open"), "the window cannot open")
            self.page.js("document.getElementById('settings').close()")
        # a window open when the block goes closes
        self.page.size(1080, 1920)
        self.over(block())
        self.open_window()
        self.over(None)
        self.assertFalse(self.page.js("document.getElementById('ffbw').open"))
        self.over(Ellipsis)                           # absent: the real instance's block, which is there (lock)
        self.over(None)
        b = self.page.js("(() => { const p = JSON.parse(window.__lastState); delete p.service.ffb; return p; })()")
        self.page.js("window.__ffbOver = undefined")
        self.assertNotIn("ffb", b["service"])

    # V2
    def test_v2_each_kind_draws_as_the_table_says(self):
        for kind, word in (("live", "Live"), ("rest", "Not seated"), ("dry", "Dry run"), ("fault", "SDK changed")):
            self.over(block(kind=kind, word=word))
            look = self.page.js(LOOK + "('#band .rd--ffbrow .ffb')")
            self.assertEqual(look["word"], word)
            if kind == "live":
                self.assertEqual(look["before"], look["accent"], "the filled square")
            elif kind == "fault":
                self.assertIsNone(look["before"])
                self.assertTrue(look["icon"], "the octagon")
                self.assertEqual(look["color"], look["bad"])
            else:
                self.assertEqual(look["before"], "rgba(0, 0, 0, 0)", kind + ": the empty square, never the filled one")
            if kind != "fault":
                self.assertFalse(look["icon"])
            self.assertEqual(look["color"], {"live": look["text"], "rest": look["text2"], "dry": look["text"], "fault": look["bad"]}[kind])
        self.over(block(known=False, kind="unknown", word="?"))
        look = self.page.js(LOOK + "('#band .rd--ffbrow .ffb')")
        self.assertEqual((look["word"], look["before"], look["color"]), ("?", None, look["text3"]))

    # V3, V4
    def test_v3_v4_the_band_keeps_its_lines_and_the_word_whole(self):
        try:
            L = {k: v for k, v in B.LONGEST.items() if k != "speed"}
            self.seat(2093, **dict(L, vtol="DEPLOYED"))
            self.seat(int(B.LONGEST["speed"]), **L)
            self.page.size(1080, 1920)
            self.over(None)
            before = self.band()
            self.over(block(kind="rest", word="Not in front"))
            after = self.band()
            self.assertEqual(after["word"], "Not in front")
            self.assertTrue(after["wordFull"], "never cut")
            self.assertLessEqual(after["wordH"], 30, "never wrapped")
            self.assertEqual(after["lines"], 2)
            self.assertEqual(after["view"][3], before["view"][3], "the view as tall as without the row")
            self.assertGreaterEqual(after["wordFont"], 18)
            # landscape at the same longest values (the band may take a second line): the word stays whole
            self.page.size(1920, 1080)
            land = self.band()
            self.assertEqual(land["word"], "Not in front")
            self.assertTrue(land["wordFull"], "never cut, landscape at the longest values")
            self.assertLessEqual(land["wordH"], 30, "never wrapped, landscape at the longest values %s" % land)
        finally:
            self.seat(214, cls="ORIG_m80", entity="TEST_M80_1", gear="DEPLOYED", vtol="DEPLOYED", coupled=True, cm=(24, 16),
                      lights=True, lamp=False)
        self.page.size(1920, 1080)
        self.over(block(kind="rest", word="Not seated"))
        b = self.band()
        self.assertEqual(b["lines"], 1, "landscape, everyday values: one line")
        self.assertGreaterEqual(b["wordFont"], 18)
        # the two state lines, where the word's own nowrap is all that holds it (in the band `.rd` holds it too):
        # beside the status's longest sentence the word stays whole on one line, both ways up
        longest = max((r[2] for r in ffbmod.ROWS.values()), key=len)
        for w, h in ((1080, 1920), (1920, 1080)):
            self.page.size(w, h)
            self.over(block(kind="fault", word="Base faults", text=longest))
            self.open_window()
            for sel in ("#set-ffb-state .ffb", "#ffbw-state .ffb"):
                got = self.page.js("""((sel) => { const w = document.querySelector(sel), t = w.lastElementChild;   // the word's own span
                  return { h: t.getBoundingClientRect().height, font: parseFloat(getComputedStyle(t).fontSize),
                           full: w.scrollWidth <= w.clientWidth + 1, word: w.textContent }; })(%s)""" % json.dumps(sel))
                self.assertEqual(got["word"], "Base faults", sel)
                self.assertTrue(got["full"], (w, h, sel, got))
                self.assertLess(got["h"], 1.5 * got["font"], ("one line", w, h, sel, got))
            self.page.js("document.getElementById('ffbw').close(); document.getElementById('settings').close()")
            time.sleep(0.2)

    # V5
    def test_v5_settings_in_portrait_whole_at_14_and_never_under_12(self):
        self.open_settings()
        f = self.fit("settings")
        self.assertFalse(self.page.js("document.getElementById('set-ffb').hidden"))
        self.assertEqual((f["step"], f["fits"]), ("14", True), "today's parts, nine limit rows among them, whole (DECISIONS ST-23): %s" % f)
        self.assertEqual(f["min"], 14, f)
        # a part more takes it down the steps, 12 px the last, where it scrolls instead
        for extra, step, fits in ((120, "13", True), (2000, "12", False)):
            self.page.js("(() => { const d = document.createElement('div'); d.id = 'v5-more'; d.style.height = '%dpx';"
                         " document.querySelector('#settings .set__box').append(d); })()" % extra)
            self.over(block())                                       # a message: the fit is made again
            f = self.fit("settings")
            self.page.js("document.getElementById('v5-more').remove()")
            self.assertEqual((f["step"], f["fits"], f["min"]), (step, fits, int(step)), (extra, f))
        self.over(block())
        self.assertEqual(self.fit("settings")["step"], "14", "back with the part gone")
        self.page.js("document.getElementById('settings').close()")
        self.page.size(1920, 1080)
        self.over(None)
        self.open_settings()
        without = self.fit("settings")
        self.page.js("document.getElementById('settings').close()")
        self.over(block())
        self.open_settings()
        self.assertEqual(self.fit("settings")["step"], without["step"], "landscape as today")

    # V6
    def test_v6_the_window_with_seven_effects_at_full_size(self):
        for w, h in ((1080, 1920), (1920, 1080)):
            self.page.size(w, h)
            self.over(block(effects=SEVEN))
            self.open_window()
            f = self.fit("ffbw")
            self.assertIsNone(f["step"], (w, h, f))
            self.assertTrue(f["fits"], (w, h, f))
            self.assertGreaterEqual(f["min"], 18)
            self.assertTrue(self.page.js("document.getElementById('settings').open"))
            self.page.js("document.getElementById('ffbw').close(); document.getElementById('settings').close()")
            time.sleep(0.2)

    # V7
    def test_v7_thirty_three_effects_every_row_reached(self):
        for w, h in ((1080, 1920), (1920, 1080)):
            self.page.size(w, h)
            self.over(block(n=33))
            self.open_window()
            f = self.fit("ffbw")
            self.assertEqual(self.page.js("document.querySelectorAll('#ffbw-grid .lim__r').length"), 34)
            self.assertIsNotNone(f["step"], (w, h, f))     # stepped down; at 12 px it scrolls inside itself
            self.assertTrue(f["fits"] or f["step"] == "12", (w, h, f))
            self.assertGreaterEqual(f["min"], 12)
            self.assertLessEqual(f["box"][2], f["box"][0], "nothing clipped sideways")
            reach = self.page.js("""(() => { const b = document.querySelector('#ffbw .set__box'), rows = document.querySelectorAll('#ffbw-grid .lim__r');
              const last = rows[rows.length - 1]; last.querySelector('input').scrollIntoView({block: 'end'});
              const r = last.querySelector('input').getBoundingClientRect(), o = b.getBoundingClientRect();
              return r.top >= o.top - 1 && r.bottom <= o.bottom + 1 && r.right <= o.right + 1; })()""")
            self.assertTrue(reach, "the last row is reached")
            self.page.js("document.getElementById('ffbw').close(); document.getElementById('settings').close()")
            time.sleep(0.2)

    # V8
    def test_v8_off_sends_one_post_and_the_file_follows(self):
        self.over(Ellipsis)                           # the real instance's block: installed, no status, no settings file
        self.assertTrue(self.page.wait("(() => { const p = JSON.parse(window.__lastState); return !!p.service.ffb && p.service.ffb.enabled === true; })()", 10))
        self.open_settings()
        self.page.js("window.__ffbPosts = []")
        self.page.click('#set-ffb input[value="off"]')
        self.assertTrue(self.page.wait("!!document.querySelector('#set-ffb .seg__b[aria-busy=\"true\"]')", 2), "busy from the click")
        self.assertTrue(self.page.wait("!document.querySelector('#set-ffb .seg__b[aria-busy=\"true\"]')", 10), "free once a message has it")
        self.assertEqual(self.posts(), [{"key": "enabled", "value": "off"}])
        self.assertTrue(self.page.js("document.querySelector('#set-ffb input[value=\"off\"]').checked"))
        self.assertFalse(json.loads((self.ffb_dir / "settings.json").read_text(encoding="utf-8"))["enabled"])
        last = json.loads(self.page.js("window.__lastState"))
        self.assertFalse(last["service"]["ffb"]["enabled"])
        # back on, for the other tests
        self.page.click('#set-ffb input[value="on"]')
        self.assertTrue(self.page.wait("document.querySelector('#set-ffb input[value=\"on\"]').checked && "
                                       "!document.querySelector('#set-ffb .seg__b[aria-busy=\"true\"]')", 10))

    # V9
    def test_v9_a_typed_strength_sends_on_enter_and_on_leaving(self):
        self.over(block(effects=SEVEN))
        self.open_window()
        self.page.js("window.__ffbPosts = []")
        self.page.js("window.__ffbAnswer = {status: 200, body: {ok: true}}")
        self.type_in("boost", "55")
        self.key("Enter", 13)
        self.assertTrue(self.page.wait("window.__ffbPosts.length === 1", 3))
        self.assertEqual(self.posts(), [{"key": "boost.strength", "value": 55}])
        self.assertTrue(self.page.js("document.querySelector('#ffbw .lim__r[data-key=boost] .lim__in').getAttribute('aria-busy') === 'true'"))
        seven = json.loads(json.dumps(SEVEN))
        seven[0]["strength"] = 55
        self.over(block(effects=seven))
        self.assertTrue(self.page.wait("!document.querySelector('#ffbw .lim__in[aria-busy]')", 3))
        # leaving the row sends
        self.page.js("window.__ffbAnswer = {status: 200, body: {ok: true}}")
        self.type_in("master", "65")
        self.page.click(self.field_sel("e2"))
        self.assertTrue(self.page.wait("window.__ffbPosts.length === 2", 3))
        self.assertEqual(self.posts()[1], {"key": "master", "value": 65})
        self.over(block(effects=seven, master=65))
        time.sleep(0.3)
        # the number in force sends nothing; 250 is marked and not sent
        self.type_in("e3", "70")
        self.key("Enter", 13)
        self.type_in("e3", "250")
        self.assertEqual(self.value("e3"), "250")
        self.key("Enter", 13)
        time.sleep(0.4)
        self.assertEqual(len(self.posts()), 2)
        self.assertEqual(self.page.js("document.querySelector('#ffbw .lim__r[data-key=e3] .lim__in').getAttribute('aria-invalid')"), "true")
        self.type_in("e3", "1234x")
        self.assertEqual(self.value("e3"), "123", "digits only, three at most")
        # the arrows move by 5 inside 0 to 100
        self.type_in("e4", "98")
        self.key("ArrowUp", 38)
        self.assertEqual(self.value("e4"), "100")
        self.key("ArrowDown", 40)
        self.assertEqual(self.value("e4"), "95")
        self.type_in("e4", "3")
        self.key("ArrowDown", 40)
        self.assertEqual(self.value("e4"), "0")
        self.assertEqual(len(self.posts()), 2, "the arrows send nothing")
        # a message while typing leaves the field alone
        self.over(block(effects=seven, master=65))
        self.assertEqual(self.value("e4"), "0")

    # V10
    def test_v10_a_refusal_shows_the_service_s_words(self):
        self.over(block(effects=SEVEN))
        self.open_window()
        for status, why in ((409, "the force feedback settings file is not valid: nothing was changed; fix it or delete it"),
                            (503, "the force feedback settings could not be written: nothing was changed")):
            self.page.js("window.__ffbAnswer = %s" % json.dumps({"status": status, "body": {"error": why + " <b>x</b>"}}))
            self.type_in("e2", "40")
            self.key("Enter", 13)
            self.assertTrue(self.page.wait("!document.querySelector('#ffbw .lim__r[data-key=e2] .set__msg').hidden", 3))
            msg = self.page.js("document.querySelector('#ffbw .lim__r[data-key=e2] .set__msg').textContent")
            self.assertEqual(msg, "Not saved: " + why + " <b>x</b>. It still runs with 70 %.")
            self.assertEqual(self.page.js("document.querySelectorAll('#ffbw .lim__r[data-key=e2] .set__msg b').length"), 0)
            self.assertEqual(self.value("e2"), "70", "back at the value in force")
            self.assertFalse(self.page.js("!!document.querySelector('#ffbw [aria-busy]')"))
        # a refused switch goes back too
        self.page.js("window.__ffbAnswer = %s" % json.dumps({"status": 503, "body": {"error": "nope"}}))
        self.page.click('#ffbw input[name="ffbw"][value="off"]')
        self.assertTrue(self.page.wait("!document.getElementById('ffbw-err').hidden", 3))
        self.assertEqual(self.page.js("document.getElementById('ffbw-err').textContent"), "Not saved: nope. It is still on.")
        self.assertTrue(self.page.js("document.querySelector('#ffbw input[name=\"ffbw\"][value=\"on\"]').checked"))

    # V11
    def test_v11_an_invalid_file_disables_everything(self):
        self.over(block(effects=SEVEN, settings="invalid", enabled=None, kind="rest", word="Bad settings"))
        self.open_window()
        self.assertTrue(all(self.disabled_all()))
        checked = self.page.js("Array.from(document.querySelectorAll('input[name=\"ffb\"], input[name=\"ffbw\"]')).some((i) => i.checked)")
        self.assertFalse(checked, "both cells unchecked")
        for el in ("set-ffb-bad", "ffbw-bad"):
            self.assertFalse(self.page.js("document.getElementById('%s').hidden" % el))
            self.assertIn("could not read its settings file", self.page.js("document.getElementById('%s').textContent" % el))
        self.page.js("window.__ffbPosts = []")
        self.page.click('#ffbw input[name="ffbe-boost"][value="off"]')
        self.page.click('#ffbw input[name="ffbw"][value="off"]')
        time.sleep(0.4)
        self.assertEqual(self.posts(), [])

    # V12
    def test_v12_not_known_reads_a_question_mark(self):
        self.over(block(known=False, kind="unknown", word="?", text="The service's status is not known.", cap=None))
        self.assertEqual(self.band()["word"], "?")
        self.open_window()
        for el in ("set-ffb-state", "ffbw-state"):
            self.assertEqual(self.page.js("document.querySelector('#%s .ffb').textContent" % el), "?")
            self.assertIn("not known", self.page.js("document.getElementById('%s').textContent" % el))
        self.assertEqual(self.page.js("document.getElementById('ffbw-cap').textContent"), "? The service's status is not known.")
        # the "?" is a word in the line, not the page's boxed quality badge (`.q`, a border and padding: T739's capture)
        q = self.page.js("(() => { const s = getComputedStyle(document.querySelector('#ffbw-cap b')); "
                         "return [s.borderTopStyle, s.paddingLeft, s.display]; })()")
        self.assertEqual(q, ["none", "0px", "inline"])
        self.assertFalse(self.page.js("document.querySelector('#set-ffb input[value=\"off\"]').disabled"), "the switch usable")

    # V13
    def test_v13_the_cap_line_words_the_cap(self):
        self.open_window()
        for cap, words in ((37, "37 %"), (7.6, "7.6 %"), (75, "75 %")):
            self.over(block(cap=cap))
            self.assertEqual(self.page.js("document.querySelector('#ffbw-cap b').textContent"), words)
            self.assertTrue(self.page.js("document.getElementById('ffbw-cap').textContent").startswith(words + " of the base's full force"))

    # V14, V15
    def test_v14_v15_rows_from_the_message_and_text_as_text(self):
        effects = [{"name": "hull_groan", "label": "<b>x</b>", "text": "<i>y</i>", "on": False, "strength": 100}]
        self.over(block(effects=effects))
        self.open_window()
        rows = self.page.js("Array.from(document.querySelectorAll('#ffbw-grid .lim__r')).map((r) => [r.dataset.key, r.querySelector('.lim__name b').textContent, r.querySelectorAll('.lim__name b b, .lim__name i').length])")
        self.assertEqual(rows, [["master", "Overall", 0], ["hull_groan", "<b>x</b>", 0]])
        self.assertTrue(self.page.js("document.querySelector('input[name=\"ffbe-hull_groan\"][value=\"off\"]').checked"))
        self.assertEqual(self.page.js("document.getElementById('set-ffb-help').textContent"), "Overall strength 80 %, 0 of 1 effects on.")
        self.over(block(effects=[]))
        self.assertFalse(self.page.js("document.getElementById('ffbw-none').hidden"))
        self.assertEqual(self.page.js("document.getElementById('set-ffb-help').textContent"),
                         "Overall strength 80 %. The effects are listed while the force feedback service runs.")

    # V16
    def test_v16_escape_and_done_close_the_window_only(self):
        for how in ("Escape", "Done"):
            self.open_window()
            if how == "Escape":
                self.key("Escape", 27)
            else:
                self.page.click("#ffbw-done")
            self.assertTrue(self.page.wait("!document.getElementById('ffbw').open", 3), how)
            self.assertTrue(self.page.js("document.getElementById('settings').open"), how)
            self.assertEqual(self.page.js("document.activeElement && document.activeElement.id"), "set-ffb-open", how)


if __name__ == "__main__":
    unittest.main()
