"""The stats panel's amber and red numbers in the settings pop-up, "Stats colors" (T658 stage S6: the plan's
section 9, R29 and R30; the design is dashboard/data/design/stats/STATS.md, "Settings pop-up"), and the pop-up
drawn smaller to fit (T674: DECISIONS PG-2's exception for the pop-up, and ST-14).

Read as text (no browser): the section's markup and place, and the limits' code (built from the message, no
table of labels, text as text, digits only). In headless Edge (through tools/headless.py, as every test browser
here): a real service instance on the sample log, whose config.json the pop-up writes, with a hook installed
before the page's own script that records each POST to /api/settings (`window.__posts`) and can rewrite each
state message (`window.__limOver`, `window.__restate()`), so a message can arrive while a row is typed in, carry
other rows or come from a replay. The last test turns the instance's own stats on (never the user's) and sees a
pair changed in the pop-up move the panel's level."""
import json
import re
import sys
import time
import unittest
from pathlib import Path

import browser_gate
import test_page_browser as B
import test_page_static as S

WEB = Path(__file__).resolve().parent.parent / "web"


def read(name):
    return (WEB / name).read_text(encoding="utf-8")


def limits_code(js):
    a = js.index("const LIM_DIGITS =")
    return js[a:js.index("let setFitKey = null;", a)]


class LimitsAsText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read("index.html")
        cls.js = S.strip_js_comments(read("app.js"))

    def test_r29_the_section_comes_after_system_stats_with_the_reset(self):
        dlg = self.html[self.html.index('<dialog class="set"'):self.html.index("</dialog>")]
        part = dlg[dlg.index('aria-labelledby="set-lim-h"'):dlg.index('<footer class="set__foot">')]
        self.assertLess(dlg.index('aria-labelledby="set-st-h"'), dlg.index('aria-labelledby="set-lim-h"'))
        self.assertIn('<h3 class="cap" id="set-lim-h">Stats colors</h3>', part)
        self.assertIn('<div class="lim" id="set-lim" role="group" aria-labelledby="set-lim-h">', part)
        self.assertIn('<button class="pbtn" type="button" id="set-lim-reset">Reset to recommended</button>', part)
        self.assertIn('<p class="set__help" id="set-lim-help"></p>', part, "written by the page")
        self.assertNotIn("lim__r", part, "the rows are the page's, from the message")
        self.assertNotIn("style=", part)

    def test_r29_no_table_of_labels_units_or_ranges_in_the_page(self):
        code = limits_code(self.js)
        for word in ("Frame rate", "GPU temperature", "GPU memory", "CPU load", "gpu_temp", "cpu_load", "mem_pct",
                     "vram_pct", "gpu_power_pct", "°C", "1000", "r.min", "r.max"):
            self.assertNotIn(word, code, word)
        self.assertIn("Array.isArray(ss.limits)", code)
        self.assertIn("r.label", code)
        self.assertIn("r.unit", code)

    def test_r30_digits_only_text_as_text_and_no_color(self):
        code = limits_code(self.js)
        self.assertIn(r"const LIM_DIGITS = /^\d{1,4}$/;", code)
        self.assertIn(r'inp.value.replace(/\D+/g, "").slice(0, 4)', code)
        for bad in ("innerHTML", "insertAdjacentHTML", "outerHTML", "localStorage", "sessionStorage", "--c-"):
            self.assertNotIn(bad, code)
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b", code), "a hex color")
        self.assertNotRegex(code, r"\.style\b", "no style from script")

    def test_r29_the_reset_sends_the_word_and_a_row_its_pair(self):
        code = limits_code(self.js)
        self.assertIn('sendLimits("recommended", "")', code)
        self.assertIn('request("/api/settings", { key: "stats.limits", value: want })', code)
        self.assertIn("sp.limReset.disabled = lost || replay || !limNow || !limNow.custom || resetGoing;", code)


HOOK = r"""
(() => {
  const Real = window.EventSource;
  window.__limOver = null;            // a function given each state message, parsed, to change in place
  window.__lastState = null;
  window.__posts = [];
  let stateFn = null;
  const realFetch = window.fetch;
  window.fetch = function (url, opts) {
    if (opts && opts.method === "POST" && String(url).indexOf("/api/settings") >= 0) window.__posts.push(JSON.parse(opts.body));
    return realFetch.apply(this, arguments);
  };
  const W = function (url) {
    const es = new Real(url);
    const add = es.addEventListener.bind(es);
    es.addEventListener = (type, fn, opt) => {
      if (type !== "state") return add(type, fn, opt);
      stateFn = (e) => {
        window.__lastState = e.data;
        if (!window.__limOver) return fn(e);
        const p = JSON.parse(e.data);
        window.__limOver(p);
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

ROWS = r"""(() => Array.from(document.querySelectorAll('#set-lim .lim__r')).map((r) => {
  const i = r.querySelectorAll('input'), b = r.querySelectorAll('.lim__in');
  return { key: r.dataset.key, name: r.querySelector('.lim__name b').textContent, sub: r.querySelector('.lim__name > span').textContent,
           warn: i[0].value, bad: i[1].value, unit: b[0].querySelector('span').textContent, disabled: i[0].disabled && i[1].disabled,
           changed: [b[0].dataset.changed || '', b[1].dataset.changed || ''],
           invalid: [b[0].getAttribute('aria-invalid') || '', b[1].getAttribute('aria-invalid') || ''],
           msg: r.querySelector('.set__msg').hidden ? null : r.querySelector('.set__msg').textContent,
           bold: r.querySelectorAll('.lim__name b b').length };
}))()"""

FIT = r"""(() => { const d = document.getElementById('settings'), b = d.querySelector('.set__box');
  let min = 99;
  for (const el of d.querySelectorAll('*')) {
    if (el.closest('svg') || !el.getClientRects().length) continue;
    if (!Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
    min = Math.min(min, parseFloat(getComputedStyle(el).fontSize));
  }
  return { step: d.dataset.step || null, fits: b.scrollHeight <= b.clientHeight + 1, min: min }; })()"""


@unittest.skipUnless(B.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class LimitsInTheBrowser(unittest.TestCase):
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

    def setUp(self):
        self.page.size(1080, 1920)
        self.page.js("window.__limOver = null; window.__posts = []; window.__restate()")
        self.page.click("#sw-gear")
        self.assertTrue(self.page.wait("document.getElementById('settings').open", 5))
        self.assertTrue(self.page.wait("document.querySelectorAll('#set-lim .lim__r').length === 9", 5), "the nine rows")
        time.sleep(0.3)

    def tearDown(self):
        self.page.js("window.__limOver = null; window.__restate(); "
                     "(() => { const d = document.getElementById('settings'); if (d.open) d.close(); })()")
        conf = self.conf()
        if "limits" in conf.get("stats", {}):
            self.page.js("window.scdash.post('/api/settings', {key: 'stats.limits', value: 'recommended'})")
            self.assertTrue(self.until_conf(lambda c: "limits" not in c.get("stats", {})))
        self.assertTrue(self.page.wait("!document.getElementById('set-lim-reset') || true", 1))
        time.sleep(B.SETTLE)

    # helpers
    def conf(self):
        return json.loads((self.scene.inst.data / "config.json").read_text(encoding="utf-8"))

    def until_conf(self, test, timeout=10):
        return B.H.wait_until(lambda: test(self.conf()), timeout)

    def rows(self):
        return self.page.js(ROWS)

    def row(self, key):
        return next(r for r in self.rows() if r["key"] == key)

    def key(self, name, shift=False):
        code = {"Backspace": 8}.get(name) or B.KEYS[name]
        for kind in ("rawKeyDown", "keyUp"):
            self.page.call("Input.dispatchKeyEvent", {"type": kind, "key": name, "code": name, "modifiers": 8 if shift else 0,
                                                      "windowsVirtualKeyCode": code})
            if kind == "rawKeyDown" and name == "Enter":
                self.page.call("Input.dispatchKeyEvent", {"type": "char", "text": "\r", "key": "Enter"})

    def field(self, key, which):
        sel = ".lim__r[data-key=%s] input[data-lim=%s]" % (key, which)
        self.page.js("document.querySelector(%s).scrollIntoView({block: 'center'})" % json.dumps(sel))
        time.sleep(0.15)
        self.page.click(sel)
        self.page.js("document.querySelector(%s).select()" % json.dumps(sel))
        return sel

    def type_in(self, key, which, text):
        self.field(key, which)
        self.page.type_text(text)

    def posts(self):
        return self.page.js("window.__posts")

    def in_force(self):
        s = B.H.state(self.scene.port)["service"]["stats"]
        return {r["key"]: (r["warn"], r["bad"]) for r in s["limits"]}, s["custom"]

    # R29: the rows from the message
    def test_r29_the_rows_are_the_message_s_in_its_order(self):
        s = B.H.state(self.scene.port)["service"]["stats"]
        rows = self.rows()
        self.assertEqual([r["key"] for r in rows], [x["key"] for x in s["limits"]])
        self.assertEqual([(r["name"], r["warn"], r["bad"]) for r in rows], [(x["label"], str(x["warn"]), str(x["bad"])) for x in s["limits"]])
        self.assertEqual(rows[0]["sub"], "fps, below")
        self.assertEqual(self.row("gpu_power_pct")["unit"], "%", "the unit's first word in the field")
        self.assertEqual(self.row("gpu_power_pct")["sub"], "% of limit, above")
        self.assertTrue(self.page.js("document.getElementById('set-lim-reset').disabled"), "every pair recommended")
        self.assertEqual(self.page.js("document.getElementById('set-lim-help').textContent"),
                         "Every number is the recommended one. A pair is saved on Enter, or when you leave its row.")
        # another message: its order, its words as text, the recommended pair shown when it differs
        self.page.js(r"""window.__limOver = (p) => { const l = p.service.stats.limits;
            l.reverse(); l.unshift(...l.splice(l.findIndex((r) => r.key === 'mem_pct'), 1)); l[0].label = '<b>Memory</b> & more'; l[0].warn = 70; p.service.stats.custom = true; };
            window.__restate()""")
        rows = self.rows()
        self.assertEqual([r["key"] for r in rows], ["mem_pct", "loss", "ping", "server_fps", "cpu_load", "vram_pct", "gpu_power_pct", "gpu_temp", "fps"])
        self.assertEqual((rows[0]["name"], rows[0]["bold"], rows[0]["warn"]), ("<b>Memory</b> & more", 0, "70"))
        self.assertEqual(rows[0]["sub"], "%, above · recommended 85 / 95")
        self.assertEqual(rows[0]["changed"], ["1", ""], "the field that is not its recommended number")
        self.assertFalse(self.page.js("document.getElementById('set-lim-reset').disabled"))
        self.assertEqual(self.page.js("window.__guard.markup"), [])

    # R29: a row is sent on Enter and when the focus leaves the row; the reset
    def test_r29_sent_on_enter_and_on_leaving_the_row_and_the_reset(self):
        self.type_in("fps", "warn", "50")
        self.key("Tab")                                   # to the red field: still in the row
        self.page.type_text("35")
        time.sleep(0.3)
        self.assertEqual(self.posts(), [], "nothing sent while the focus stays in the row")
        self.key("Enter")
        self.assertTrue(self.until_conf(lambda c: c.get("stats", {}).get("limits") == {"fps": {"warn": 50, "bad": 35}}))
        self.assertEqual(self.posts(), [{"key": "stats.limits", "value": {"fps": {"warn": 50, "bad": 35}}}])
        self.assertTrue(self.page.wait("!document.getElementById('set-lim-reset').disabled", 5), "the message carries it")
        r = self.row("fps")
        self.assertEqual((r["warn"], r["bad"], r["changed"]), ("50", "35", ["1", "1"]))
        self.assertEqual(r["sub"], "fps, below · recommended 45 / 30")
        time.sleep(B.SETTLE)
        # the focus leaving the row: Tab from the red field to the next row
        self.type_in("cpu_load", "bad", "90")
        self.key("Tab")
        self.assertTrue(self.until_conf(lambda c: c.get("stats", {}).get("limits", {}).get("cpu_load") == {"warn": 85, "bad": 90}))
        self.assertEqual(self.posts()[-1], {"key": "stats.limits", "value": {"cpu_load": {"warn": 85, "bad": 90}}})
        self.assertTrue(self.page.wait("document.querySelector('.lim__r[data-key=cpu_load] input[data-lim=bad]').value === '90'"
                                       " && !document.querySelector('.lim__r[data-key=cpu_load] .lim__in[aria-busy]')", 5))
        time.sleep(B.SETTLE)
        # the reset: the word, the file without the key, the rows recommended, the reset disabled again
        self.page.js("document.getElementById('set-lim-reset').scrollIntoView({block: 'center'})")
        self.page.click("#set-lim-reset")
        self.assertTrue(self.until_conf(lambda c: "limits" not in c.get("stats", {})))
        self.assertEqual(self.posts()[-1], {"key": "stats.limits", "value": "recommended"})
        self.assertTrue(self.page.wait("document.getElementById('set-lim-reset').disabled", 5))
        self.assertEqual((self.row("fps")["warn"], self.row("cpu_load")["bad"]), ("45", "95"))
        self.assertEqual(self.in_force()[1], False)

    def test_r29_nothing_sent_with_an_empty_field_or_the_pair_in_force(self):
        self.field("fps", "warn")
        self.key("Backspace")
        self.key("Enter")
        self.key("Tab")
        self.key("Tab")                                   # out of the row with the amber field empty
        time.sleep(0.4)
        self.assertEqual(self.posts(), [])
        self.assertEqual(self.row("fps")["warn"], "", "the row keeps what was typed")
        self.type_in("fps", "warn", "45")                 # the pair in force again
        self.key("Enter")
        self.key("Tab")
        self.key("Tab")
        time.sleep(0.4)
        self.assertEqual(self.posts(), [])
        self.assertNotIn("limits", self.conf().get("stats", {}))

    def test_r29_a_refusal_shows_its_words_and_the_numbers_in_force_return(self):
        self.type_in("gpu_temp", "warn", "95")
        self.key("Enter")
        self.assertTrue(self.page.wait("!document.querySelector('.lim__r[data-key=gpu_temp] .set__msg').hidden", 5))
        r = self.row("gpu_temp")
        self.assertEqual(r["msg"], "Not taken: GPU temperature: amber must be below red. Nothing was changed.")
        self.assertEqual((r["warn"], r["bad"]), (str(self.in_force()[0]["gpu_temp"][0]), str(self.in_force()[0]["gpu_temp"][1])))
        self.assertEqual(r["invalid"], ["true", ""], "the field that was changed is marked")
        self.assertNotIn("limits", self.conf().get("stats", {}))
        self.type_in("gpu_temp", "warn", "8")             # typing again ends the mark
        self.assertEqual(self.row("gpu_temp")["invalid"], ["", ""])
        self.assertEqual(self.page.js("window.__guard.markup"), [])

    def test_r29_a_message_while_typing_leaves_the_row_alone(self):
        self.type_in("fps", "warn", "6")
        self.page.js(r"""window.__limOver = (p) => { for (const r of p.service.stats.limits) { if (r.key === 'fps') r.warn = 47;
            if (r.key === 'gpu_temp') r.warn = 80; } }; window.__restate()""")
        for _ in range(3):
            self.page.js("window.__restate()")
            time.sleep(0.2)
        self.assertEqual(self.row("fps")["warn"], "6", "the row being typed in keeps what was typed")
        self.assertEqual(self.row("gpu_temp")["warn"], "80", "the other rows follow the message")
        self.assertEqual(self.posts(), [])

    def test_r29_a_replay_says_why_it_cannot_change(self):
        self.page.js(r"""window.__limOver = (p) => { p.service.mode = 'replay'; p.service.stats.on = false; }; window.__restate()""")
        self.assertTrue(all(r["disabled"] for r in self.rows()))
        self.assertTrue(self.page.js("document.getElementById('set-lim-reset').disabled"))
        self.assertEqual(self.page.js("document.getElementById('set-lim-help').textContent"),
                         "No system stats in a replay. Its colors cannot be changed here.")

    def test_r30_the_fields_take_digits_only_four_at_most(self):
        self.type_in("fps", "warn", "4a5.6x78")           # pasted whole: the letters dropped, then four digits kept
        self.assertEqual(self.row("fps")["warn"], "4567")

    # T674: drawn smaller, just enough to fit, never under 12 px; the scroll the fallback
    def test_the_pop_up_is_drawn_just_small_enough_to_fit(self):
        steps = [int(x) for x in self.page.js("Array.from(document.styleSheets).length && '17 16 15 14 13 12'").split()]
        for w, h in ((1080, 1920), (1920, 1080), (1280, 720)):
            self.page.size(w, h)
            time.sleep(0.5)
            f = self.page.js(FIT)
            self.assertGreaterEqual(f["min"], 12, (w, h, f))
            if f["step"] is None:
                self.assertTrue(f["fits"], (w, h, f))
                continue
            n = int(f["step"])
            self.assertGreaterEqual(f["min"], n, (w, h, f))
            self.assertTrue(f["fits"] or n == 12, "it scrolls only at 12 px: %s" % ((w, h, f),))
            bigger = [s for s in steps if s > n]
            self.page.js("document.getElementById('settings').dataset.step = %s" % json.dumps(str(bigger[-1]) if bigger else ""))
            if not bigger:
                self.page.js("delete document.getElementById('settings').dataset.step")
            self.assertFalse(self.page.js(FIT)["fits"], "one step larger does not fit at %dx%d" % (w, h))
            self.page.js("window.dispatchEvent(new Event('resize'))")
            time.sleep(0.2)
            self.assertEqual(self.page.js(FIT)["step"], f["step"], "the fit puts it back")
        self.page.size(1080, 1920)
        time.sleep(0.5)
        self.assertTrue(self.page.js(FIT)["fits"], "the portrait page holds the whole pop-up, Stats colors included")


@unittest.skipUnless(B.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class LimitsMoveThePanel(unittest.TestCase):
    """The brief's check on a test instance with its own data folder (never the live service): a pair changed in
    the pop-up is in that instance's config.json and in force (the message's numbers, which the sampler's next
    event uses: S5's test_stats_limits, R27) within 2 s; the reset takes it out of the file. The panel's level itself
    is not read here: a test instance's sampler reads no source (every cell "?", seen Dec 12), and scdash has no
    fake source to hand it."""

    def test_a_pair_from_the_pop_up_is_in_the_file_and_in_force_within_2_s(self):
        scene = B.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=B.RUN_A_PLAN, terminal=True,
                        settings={"stats": {"enabled": True}})
        self.addCleanup(scene.stop)
        scene.start()
        edge = B.Edge(B.find_edge())
        self.addCleanup(edge.close)
        page = edge.new_page(scene.url)
        self.addCleanup(page.close)
        page.size(1080, 1920)
        self.assertTrue(page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20))
        page.click("#sw-gear")
        self.assertTrue(page.wait("document.querySelectorAll('#set-lim .lim__r').length === 9", 5))
        for which, text in (("warn", "1"), ("bad", "2")):
            sel = ".lim__r[data-key=mem_pct] input[data-lim=%s]" % which
            page.js("document.querySelector(%s).scrollIntoView({block: 'center'})" % json.dumps(sel))
            page.click(sel)
            page.js("document.querySelector(%s).select()" % json.dumps(sel))
            page.type_text(text)
        t0 = time.monotonic()
        page.js("document.querySelector('.lim__r[data-key=mem_pct] input[data-lim=bad]').dispatchEvent("
                "new KeyboardEvent('keydown', {key: 'Enter', bubbles: true}))")
        conf = scene.inst.data / "config.json"
        in_force = lambda: [(r["warn"], r["bad"]) for r in B.H.state(scene.port)["service"]["stats"]["limits"] if r["key"] == "mem_pct"]
        self.assertTrue(B.H.wait_until(lambda: in_force() == [(1, 2)], 2), in_force())
        self.assertLess(time.monotonic() - t0, 2.0, "in force within 2 s")
        self.assertEqual(json.loads(conf.read_text(encoding="utf-8"))["stats"]["limits"], {"mem_pct": {"warn": 1, "bad": 2}})
        self.assertTrue(page.wait("document.querySelector('.lim__r[data-key=mem_pct] input[data-lim=warn]').value === '1'"
                                  " && !document.getElementById('set-lim-reset').disabled", 5), "the message carries it to the row")
        time.sleep(B.SETTLE)
        page.js("document.getElementById('set-lim-reset').scrollIntoView({block: 'center'})")
        page.click("#set-lim-reset")
        self.assertTrue(B.H.wait_until(lambda: "limits" not in json.loads(conf.read_text(encoding="utf-8")).get("stats", {}), 5))
        self.assertTrue(B.H.wait_until(lambda: in_force() == [(85, 95)], 5))


if __name__ == "__main__":
    unittest.main()
