"""The stats panel beside the Events feed (T658 stage S3; the design is
dashboard/data/design/stats/STATS.md, option B; the requirements are the plan's R14 to R22).

Read as text (no browser): the markup, the stylesheet's rules and app.js's stats section. In headless
Edge (through tools/headless.py, as every test browser here): a real service instance on the sample log,
with a hook installed before the page's own script that sets `service.stats.on` in each state message
(`window.__statsOn`) and hands the page's own `stats` listener events the test writes (`window.__stats`),
so the panel is drawn from known values and the instance's own sampler stays off. The settings pop-up's
row is driven against the real service (its write of config.json and the message that carries it)."""
import json
import re
import sys
import time
import unittest
from pathlib import Path

import browser_gate
import test_page_browser as B

WEB = Path(__file__).resolve().parent.parent / "web"


def read(name):
    return (WEB / name).read_text(encoding="utf-8")


def stats_section(js):
    a = js.index("// ---------------------------------------------------------------- the stats panel (T658 stage S3)")
    return js[a:js.index("// ---------------------------------------------------------------- the desk panel", a)]


def body(js, name):
    m = re.search(r"\n( *)function %s\(" % name, js)
    end = re.search(r"\n%s\}" % m.group(1), js[m.end():])
    return js[m.start():m.end() + end.end()]


class StatsAsText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read("index.html")
        cls.css = read("style.css")
        cls.js = read("app.js")
        cls.sec = stats_section(cls.js)

    def test_r14_the_row_is_display_contents_and_the_panel_hidden_until_the_message_says_on(self):
        self.assertRegex(self.html, r'<div class="botrow" id="botrow">\s*<section class="feed" id="feed"')
        self.assertIn('<section class="st" id="stats" aria-label="System and game stats" hidden></section>\n  </div>', self.html)
        self.assertRegex(self.css, r"\n\.botrow \{ display: contents; \}")
        self.assertIn('.app[data-stats="on"] .botrow { grid-area: feed;', self.css)
        r = body(self.sec, "renderStats")
        self.assertIn('st.on === true && svc.mode !== "replay"', r, "on only when the message says so, never in a replay")

    def test_r17_the_frame_rate_is_the_largest_type_in_each_form(self):
        sizes = {"--t-cap": 18, "--t-s": 18, "--t-m": 21, "--t-l": 26, "--t-xl": 32, "--t-2xl": 44, "--t-3xl": 60}
        sec = self.css[self.css.index("the bottom row and the stats panel (T658 stage S3)"):self.css.index("the x that dismisses a box")]
        used = {sizes[t] for t in re.findall(r"var\((--t-[\w]+)\)", sec) if t in sizes}
        self.assertEqual(max(used), 60)
        self.assertIn(".st__big { font-size: var(--t-2xl); }", sec, "the row form's numeral")
        self.assertIn("  .st__big { font-size: var(--t-3xl); }", sec, "the full form's numeral")
        self.assertNotRegex(sec, r"#[0-9a-fA-F]{3,8}\b|rgba?\(", "no color of its own")

    def test_r18_a_level_is_its_color_alone(self):
        # The user, Dec 12 (DECISIONS ST-17): no level word and no mark; the accent (the base color)
        # at ok in place of green, amber at warn, red at bad.
        self.assertNotIn("STATS_MARK", self.sec)
        self.assertIn('const STATS_LEVEL = { ok: "lv-ok", warn: "lv-warn", bad: "lv-bad" };', self.sec)
        for lv, tok in (("ok", "--c-accent"), ("warn", "--c-warn"), ("bad", "--c-bad")):
            self.assertIn(".lv-%s .st__num { color: var(%s); }" % (lv, tok), self.css)
            self.assertIn(".st .lv-%s .meter > i { background: repeating-linear-gradient(90deg, var(%s)" % (lv, tok), self.css)
        w = body(self.sec, "stWrite")
        self.assertNotIn("v.word", w, "the service's level word is not drawn")
        self.assertNotIn("c.w", w, "nothing is written into the word slot")

    def test_r19_the_stale_rule_runs_on_the_tick(self):
        self.assertIn("const STATS_STALE_MS = 3500;", self.sec)
        self.assertIn('guarded("stats", statsTick);', body(self.js, "tick"))

    def test_r20_a_stats_event_draws_the_panel_alone_and_is_no_proof_of_life(self):
        conn = body(self.js, "connect")
        line = [l for l in conn.splitlines() if '"stats"' in l]
        self.assertEqual(line, ['    source.addEventListener("stats", (e) => guarded("stats", () => onStats(e.data)));'])
        reach = self.sec
        for bad in ("render(", "queueFit", "fitView", "drawBlocks", "heardAt", "lostAt", "showOffline", "host.blocks", "renderFeed"):
            self.assertNotIn(bad, reach, bad)
        self.assertIn("if (key === x.graphKey) return;", body(self.sec, "stGraph"), "the path set only when the graph changed")

    def test_r21_text_as_text_and_no_style_but_custom_properties(self):
        for bad in ("innerHTML", "insertAdjacentHTML", "outerHTML", "document.write", ".style.", "cssText"):
            self.assertNotIn(bad, self.sec.replace('.style.setProperty("--v"', ""), bad)
        self.assertEqual(re.findall(r"setProperty\(\s*\"([^\"]+)\"", self.sec), ["--v"])

    def test_r22_the_row_is_a_setting_like_the_frame_capture(self):
        self.assertIn('frames: "frames.enabled", stats: "stats.enabled", tradedesk: "trade.enabled" };', self.js)
        dlg = self.html[self.html.index('<dialog class="set"'):self.html.index("</dialog>")]
        fr, st = dlg.index('id="set-fr-h"'), dlg.index('id="set-st-h"')
        self.assertLess(fr, st, "after Frame rate capture")
        part = dlg[st:dlg.index("</section>", st)]
        self.assertEqual(re.findall(r'<input type="radio" name="stats" value="(\w+)"><span>(\w+)</span>', part),
                         [("off", "Off"), ("on", "On")])
        self.assertIn("Live frame rate, load, temperature and power beside the Events feed. Samples once a second "
                      "while a dashboard window is open.", self.js)


# ---------------------------------------------------------------- in the browser

HOOK = r"""
(() => {
  const Real = window.EventSource;
  window.__statsOn = null;            // null: as the service says; true / false: set in each state message
  window.__statsFns = [];
  window.__lastState = null;
  let stateFn = null;
  const W = function (url) {
    const es = new Real(url);
    const add = es.addEventListener.bind(es);
    window.__statsFns = [];
    es.addEventListener = (type, fn, opt) => {
      if (type === "stats") window.__statsFns.push(fn);
      if (type !== "state") return add(type, fn, opt);
      stateFn = (e) => {
        window.__lastState = e.data;
        if (window.__statsOn === null) return fn(e);
        const p = JSON.parse(e.data);
        p.service = p.service || {};
        p.service.stats = Object.assign({}, p.service.stats || {}, { on: window.__statsOn });
        return fn({ data: JSON.stringify(p) });
      };
      return add(type, stateFn, opt);
    };
    return es;
  };
  W.CLOSED = Real.CLOSED; W.OPEN = Real.OPEN; W.CONNECTING = Real.CONNECTING;
  window.EventSource = W;
  window.__stats = (d) => { for (const f of window.__statsFns) f({ data: typeof d === "string" ? d : JSON.stringify(d) }); };
  window.__restate = () => { if (stateFn && window.__lastState) stateFn({ data: window.__lastState }); };
})();
"""


def event(**over):
    """A stats event (invented values; the shape of dashboard/STATE.md, "The stats event")."""
    d = {"v": 1, "t": 1797103445,
         "game": {"state": "capturing", "word": None},
         "fps": {"text": "57", "level": "ok", "word": None, "low": "33", "ms": "17.5", "limit": "GPU-bound"},
         "graph": {"step_s": 5, "top": 60, "fps": [50 + (i * 7) % 10 for i in range(60)]},
         "gpu": {"load": {"text": "92", "fill": 0.92},
                 "temp": {"text": "71", "level": "ok", "word": None},
                 "power": {"text": "298", "of": "320", "fill": 0.93, "level": "ok", "word": None},
                 "vram": {"text": "7.9", "of": "10.0", "fill": 0.79, "level": "ok", "word": None}},
         "cpu": {"load": {"text": "31", "fill": 0.31, "level": "ok", "word": None}, "power": {"text": "112"}, "temp": None},
         "mem": {"text": "26.3", "of": "63.9", "fill": 0.41, "level": "ok", "word": None},
         "settings": {"text": "Vulkan · 3840x2160 · DLSS Performance · Medium · VSync on · 120 Hz",
                      "parts": ["Vulkan", "3840x2160", "DLSS Performance", "Medium", "VSync on", "120 Hz"]}}
    for k, v in over.items():
        d[k] = v
    return d


def longest():
    """Every value at its longest and bad (the design's s3)."""
    bad = lambda t, w, **k: dict({"text": t, "level": "bad", "word": w}, **k)
    return event(fps={"text": "240", "level": "bad", "word": "VERY LOW", "low": "240", "ms": "999.9", "limit": "CPU-bound"},
                 gpu={"load": {"text": "100", "fill": 1.0}, "temp": bad("105", "HOT"),
                      "power": bad("336", "AT LIMIT", of="336", fill=1.0), "vram": bad("24.0", "FULL", of="24.0", fill=1.0)},
                 cpu={"load": bad("100", "MAXED", fill=1.0), "power": {"text": "250"}, "temp": None},
                 mem=bad("127.9", "FULL", of="127.9", fill=1.0),
                 settings={"text": "x", "parts": ["Vulkan", "3840x2160", "DLSS Performance", "Custom (Very High)", "VSync off", "120 Hz"]})


READ = r"""
(() => {
  const box = (e) => { if (!e || !e.getClientRects().length) return null; const r = e.getBoundingClientRect();
                       return [r.left, r.top, r.width, r.height]; };
  const st = document.getElementById("stats");
  const sr = st.getBoundingClientRect();
  const shown = (sel) => Array.from(st.querySelectorAll(sel)).filter((e) => e.getClientRects().length > 0).length;
  const small = [];
  for (const e of st.querySelectorAll("*")) {
    if (!e.getClientRects().length) continue;
    const own = Array.from(e.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim());
    if (own && parseFloat(getComputedStyle(e).fontSize) < 18) small.push(e.className + " " + e.textContent);
  }
  const fonts = Array.from(st.querySelectorAll(".st__num")).filter((e) => e.getClientRects().length).map((e) => parseFloat(getComputedStyle(e).fontSize));
  const cut = [];
  for (const e of st.querySelectorAll(".st__num, .st__k, .st__w, .st__lim, .st__set > span, .st__say")) {
    if (!e.getClientRects().length || !e.textContent) continue;
    const r = e.getBoundingClientRect();
    if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow !== "visible") cut.push("ellipsis " + e.textContent);
    let c = { left: sr.left, top: sr.top, right: sr.right, bottom: sr.bottom };   // the box that clips it
    for (let p = e.parentElement; p && p !== st; p = p.parentElement) {
      if (getComputedStyle(p).overflow === "visible") continue;
      const q = p.getBoundingClientRect();
      c = { left: Math.max(c.left, q.left), top: Math.max(c.top, q.top), right: Math.min(c.right, q.right), bottom: Math.min(c.bottom, q.bottom) };
    }
    const inside = r.left >= c.left - 0.5 && r.top >= c.top - 0.5 && r.right <= c.right + 0.5 && r.bottom <= c.bottom + 0.5;
    const outside = r.left >= c.right - 0.5 || r.top >= c.bottom - 0.5 || r.right <= c.left + 0.5 || r.bottom <= c.top + 0.5;
    if (!inside && !outside) cut.push("cut " + e.textContent);
  }
  // texts drawn over each other (a block narrower than its content spills into the next)
  const marks = Array.from(st.querySelectorAll(".st__num, .st__k, .st__w, .st__lim, .st__say, .st__sub > span, .st__set > span, .st__more"))
    .filter((e) => e.getClientRects().length && e.textContent).map((e) => [e, e.getBoundingClientRect()]);
  const overlap = [];
  for (let i = 0; i < marks.length; i++) for (let j = i + 1; j < marks.length; j++) {
    const [a, ra] = marks[i], [b, rb] = marks[j];
    if (a.contains(b) || b.contains(a)) continue;
    const w = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left), h = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top);
    if (w > 1 && h > 1 && ra.top < sr.bottom && rb.top < sr.bottom) overlap.push(a.textContent + " / " + b.textContent);
  }
  return { on: document.getElementById("app").dataset.stats || null, overlap: overlap, row: box(document.getElementById("botrow")),
           feed: box(document.getElementById("feed")), stats: box(st), view: box(document.getElementById("view")),
           display: getComputedStyle(document.getElementById("botrow")).display,
           graph: shown(".st__graph"), set: shown(".st__set"), p2: shown(".st__r > .st__num"), tiles: shown(".st__t"),
           line: Array.from(st.querySelectorAll(".st__i")).filter((e) => e.getClientRects().length && e.getBoundingClientRect().top < sr.bottom).length,
           more: (document.querySelector(".st__more") || {}).textContent || "", lines: Array.from(document.querySelectorAll("#feed-list .ev")).filter((e) => e.getClientRects().length).length,
           small: small, fonts: fonts, cut: cut };
})()
"""

FRAMES = ((1080, 1920, "on"), (1080, 1920, "off"), (1920, 1080, "on"), (1920, 1080, "off"))


@unittest.skipUnless(B.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class StatsInTheBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = B.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=B.RUN_A_PLAN, terminal=True)
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = B.Edge(B.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(B.GUARD, HOOK))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
            raise AssertionError("the page drew nothing")

    def tearDown(self):
        self.set_on(None)
        self.shape(1920, 1080, "on")
        self.page.js("window.scdash.post('/api/view/live', {})")

    # helpers
    def set_on(self, on):
        self.page.js("window.__statsOn = %s; window.__restate()" % json.dumps(on))
        time.sleep(0.2)

    def shape(self, w, h, term):
        self.page.size(w, h)
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.35)

    def send(self, d):
        self.page.js("window.__stats(%s)" % json.dumps(json.dumps(d)))
        time.sleep(0.1)

    def read(self):
        return self.page.js(READ)

    def text(self, sel):
        return self.page.js("Array.from(document.querySelectorAll(%s)).filter((e) => e.getClientRects().length)"
                            ".map((e) => e.textContent)" % json.dumps(sel))

    # R14, R15
    def test_r14_off_is_today_s_page_and_r15_the_halves_and_the_row_s_height(self):
        for w, h, term in FRAMES:
            self.shape(w, h, term)
            self.set_on(False)
            off = self.read()
            self.assertIsNone(off["on"])
            self.assertEqual(off["display"], "contents")
            self.assertIsNone(off["stats"], "no panel while off")
            self.set_on(True)
            self.send(event())
            on = self.read()
            where = "%dx%d %s" % (w, h, term)
            self.assertEqual(on["on"], "on", where)
            self.assertAlmostEqual(on["feed"][2], on["stats"][2], delta=1, msg=where)
            self.assertAlmostEqual(on["feed"][2] + on["stats"][2], off["feed"][2], delta=1, msg=where)
            if h == 1920:
                self.assertAlmostEqual(on["row"][3], 304, delta=0.5, msg=where)
                self.assertAlmostEqual(off["view"][3] - on["view"][3], 120, delta=1, msg=where)
                self.assertEqual(on["lines"], 10 if off["lines"] >= 6 else off["lines"], where)
            else:
                self.assertAlmostEqual(on["row"][3], off["feed"][3], delta=0.5, msg=where)
                self.assertEqual(on["view"], off["view"], where)
            self.set_on(False)
            self.assertEqual(self.read()["view"], off["view"], "off again: " + where)

    # R16, R17
    def test_r16_the_three_forms_and_r17_nothing_under_18_px(self):
        self.set_on(True)
        for d in (event(), longest(), event(game={"state": "unavailable", "word": "Capture unavailable"}, fps=None, graph=None),
                  event(game={"state": "off", "word": "Game not running"}, fps=None, graph=None)):
            self.send(d)
            self.shape(1080, 1920, "on")
            full = self.read()
            self.assertEqual((full["graph"], full["set"], full["p2"], full["tiles"], full["line"]), (1, 1, 4, 3, 0))
            self.shape(1920, 1080, "off")
            wide = self.read()
            self.assertEqual((wide["graph"], wide["set"], wide["tiles"], wide["line"]), (0, 0, 3, 0))
            self.assertGreaterEqual(wide["p2"], 2, "at 960 px the table's values as items")
            self.shape(1920, 1080, "on")
            narrow = self.read()
            self.assertEqual((narrow["graph"], narrow["set"], narrow["p2"], narrow["tiles"]), (0, 0, 0, 3), "570 px: priority 1 only")
            self.shape(1080, 1300, "on")
            short = self.read()
            self.assertEqual((short["graph"], short["p2"], short["tiles"]), (0, 0, 3), "a short portrait frame: the row form")
            for r in (full, wide, narrow, short):
                self.assertEqual(r["small"], [])
                self.assertEqual(r["fonts"][0], max(r["fonts"]), "the frame rate is the largest type")
                self.assertEqual(r["cut"], [], "nothing cut at its edge")
                self.assertEqual(r["overlap"], [], "no text over another")
        # the settings line keeps whole parts and drops from its end
        self.shape(1080, 1920, "on")
        parts = self.page.js("Array.from(document.querySelectorAll('.st__set > span')).map((e) => e.offsetTop)")
        self.assertEqual(parts, sorted(parts))

    def test_r16_the_line_form_under_the_rig_reference(self):
        self.set_on(True)
        a = self.page.js("window.scdash.post('/api/view', {view: 'reference'})")
        self.assertTrue(a.get("ok"), a)
        self.assertTrue(self.page.wait("document.getElementById('app').dataset.view === 'reference'", 10))
        mixed = event(fps={"text": "38", "level": "warn", "word": "LOW", "low": "27", "ms": "26.3", "limit": "GPU-bound"},
                      gpu=dict(event()["gpu"], temp={"text": "94", "level": "bad", "word": "HOT"}))
        for w, h, term in FRAMES:
            self.shape(w, h, term)
            self.send(event())
            r = self.read()
            self.assertEqual((r["graph"], r["tiles"], r["p2"], r["set"]), (0, 0, 0, 0))
            self.assertEqual(self.text(".st__i .st__k"), ["FPS", "GPU", "GPU", "CPU"], "priority order")
            self.send(mixed)
            self.assertEqual(self.text(".st__i .st__k")[:2], ["GPU", "FPS"], "bad first, then warn")
            self.send(longest())
            r = self.read()
            self.assertEqual(r["small"], [])
            self.assertEqual(r["cut"], [])
            shown = r["line"]
            self.assertEqual(r["more"], "+%d" % (4 - shown) if shown < 4 else "", "each item whole or counted")
        self.page.js("window.scdash.post('/api/view/live', {})")

    # R18
    def test_r18_levels_draw_their_color_alone(self):
        self.set_on(True)
        self.shape(1080, 1920, "on")
        self.send(event(gpu=dict(event()["gpu"], temp={"text": "85", "level": "warn", "word": "WARM"},
                                 power={"text": "320", "of": "320", "fill": 1.0, "level": "bad", "word": "AT LIMIT"})))
        got = self.page.js(r"""(() => { const t = document.querySelectorAll('.st__t'), r = document.querySelectorAll('.st__r');
          const one = (e) => ({ cls: e.className, use: Array.from(e.querySelectorAll('.st__w use')).map((u) => u.getAttribute('href')),
                                word: e.querySelector('.st__w').textContent, color: getComputedStyle(e.querySelector('.st__num')).color });
          return { temp: one(t[0]), load: one(t[1]), power: one(r[0]), cpu: one(t[2]),
                   text: getComputedStyle(document.querySelector('.st__k')).color,
                   plain: getComputedStyle(document.getElementById('stats')).color,
                   accent: (() => { const p = document.createElement('i'); p.style.color = 'var(--c-accent)';
                                    document.getElementById('stats').append(p); const c = getComputedStyle(p).color; p.remove(); return c; })() }; })()""")
        self.assertEqual((got["temp"]["cls"], got["temp"]["use"], got["temp"]["word"]), ("st__t lv-warn", [], ""), "warn: amber, no word")
        self.assertEqual((got["power"]["cls"], got["power"]["use"], got["power"]["word"]), ("st__r lv-bad", [], ""), "bad: red, no word")
        self.assertEqual((got["cpu"]["cls"], got["cpu"]["use"], got["cpu"]["word"]), ("st__t lv-ok", [], ""), "ok: no mark")
        self.assertEqual(got["cpu"]["color"], got["accent"], "ok: the accent, not green")
        self.assertEqual((got["load"]["cls"], got["load"]["use"]), ("st__t", []), "no level: no status color")
        self.assertEqual(got["load"]["color"], got["plain"])
        self.assertNotEqual(got["temp"]["color"], got["cpu"]["color"])

    # R19
    def test_r19_dash_question_mark_and_the_stale_rule(self):
        self.set_on(True)
        self.shape(1080, 1920, "on")
        self.send(event(game={"state": "off", "word": "Game not running"}, fps=None, graph=None))
        self.assertEqual(self.text(".st__fps .st__num")[0], "–")
        self.assertEqual(self.text(".st__say"), ["Game not running"])
        self.assertEqual(self.page.js("document.querySelector('.st__graph path').getAttribute('d')"), "")
        self.send(event(game={"state": "no_frames", "word": "No frames"}, fps=None, graph=None))
        self.assertEqual(self.text(".st__fps .st__num")[0], "?")
        self.send(event(gpu=dict(event()["gpu"], temp={"text": None, "level": None, "word": None})))
        self.assertEqual(self.text(".st__t .st__num")[0], "?")
        self.assertIn("is-unk", self.page.js("document.querySelector('.st__t').className"))
        # the stale rule: no event for 3.5 s, every value "?", no level, the graph empty; the next restores
        self.send(event())
        self.assertTrue(self.page.wait("document.getElementById('stats').classList.contains('is-stale')", 6))
        nums = self.text(".st__num")
        self.assertTrue(nums and all(n.startswith("?") for n in nums), nums)
        self.assertEqual(self.page.js("document.querySelectorAll('#stats .lv-ok, #stats .lv-warn, #stats .lv-bad').length"), 0)
        self.assertEqual(self.page.js("document.querySelector('.st__graph path').getAttribute('d')"), "")
        self.send(event())
        self.assertEqual(self.text(".st__fps .st__num")[0], "57")
        self.assertFalse(self.page.js("document.getElementById('stats').classList.contains('is-stale')"))

    # R20, R21
    def test_r20_an_event_writes_the_panel_alone_and_only_what_changed_r21_as_text(self):
        self.set_on(True)
        self.shape(1080, 1920, "on")
        self.send(event())
        self.page.js(r"""(() => { window.__muts = []; const st = document.getElementById('stats');
          window.__mo = new MutationObserver((ms) => { for (const m of ms) window.__muts.push(
            [st.contains(m.target) ? 'in' : 'out', m.type, m.attributeName || '', (m.target.className && m.target.className.baseVal !== undefined ? 'svg' : String(m.target.className || m.target.nodeName))]); });
          window.__mo.observe(document.getElementById('app'), { subtree: true, childList: true, attributes: true, characterData: true }); })()""")
        self.send(event())
        same = self.page.js("window.__muts.splice(0)")
        self.assertEqual(same, [], "the same event again writes nothing")
        self.send(event(gpu=dict(event()["gpu"], load={"text": "93", "fill": 0.93})))
        changed = self.page.js("window.__muts.splice(0)")
        self.assertTrue(changed)
        self.assertEqual([m for m in changed if m[0] == "out"], [], "nothing outside the panel")
        self.assertNotIn("d", [m[2] for m in changed], "the graph did not change: its path is not set")
        self.send(event(graph={"step_s": 5, "top": 60, "fps": [None] * 50 + [40, None, 41, 42, 43, None, 44, 45, 46, 47]}))
        d = self.page.js("document.querySelector('.st__graph path').getAttribute('d')")
        self.assertEqual(d.count("M"), 3, "a gap breaks the line")
        self.assertEqual(d.count("h0"), 1, "a point alone is a dot")
        self.page.js("window.__mo.disconnect()")
        self.send(event(settings={"text": "x", "parts": ["<b>Vulkan</b>", "<img src=x onerror=alert(1)>"]}))
        self.assertEqual(self.text(".st__set > span")[:2], ["<b>Vulkan</b>", "<img src=x onerror=alert(1)>"])
        self.assertEqual(self.page.js("document.querySelectorAll('#stats b b, #stats img').length"), 0)

    # R22
    def test_r22_the_settings_row_turns_the_service_s_switch(self):
        conf = self.scene.inst.data / "config.json"
        self.page.js("document.getElementById('sw-gear').click()")
        self.assertTrue(self.page.wait("document.getElementById('settings').open", 5))
        self.assertEqual(self.page.js("document.getElementById('set-st-help').textContent"),
                         "Live frame rate, load, temperature and power beside the Events feed. Samples once a second "
                         "while a dashboard window is open.")
        self.assertTrue(self.page.js("document.querySelector('input[name=stats][value=off]').checked"))
        try:
            self.page.js("document.querySelector('input[name=stats]').scrollIntoView({block: 'center'})")
            time.sleep(0.2)
            self.page.click("input[name=stats][value=on] + span")
            self.assertTrue(self.page.wait("document.getElementById('app').dataset.stats === 'on'", 15), "the message carries it")
            self.assertIs(json.loads(conf.read_text(encoding="utf-8"))["stats"]["enabled"], True)
            self.assertTrue(self.page.js("document.querySelector('input[name=stats][value=on]').checked"))
            time.sleep(B.SETTLE)
            self.page.click("input[name=stats][value=off] + span")
            self.assertTrue(self.page.wait("!document.getElementById('app').dataset.stats", 15))
            self.assertIs(json.loads(conf.read_text(encoding="utf-8"))["stats"]["enabled"], False)
        finally:
            self.page.js("(() => { const d = document.getElementById('settings'); if (d.open) d.close(); })()")
            time.sleep(B.SETTLE)


if __name__ == "__main__":
    unittest.main()
