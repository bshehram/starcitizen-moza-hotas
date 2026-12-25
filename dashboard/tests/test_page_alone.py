"""docs/daylight/index.html in a real browser, opened from disk (plan T1160, stage A): the page tools/pages.py makes.

- `Opens`: from its `file:` address with no error and no request but itself; the bodies, the regions, the light as the service
  works it out; the search; the clock's tick; what fits at 1280x900 and 1080x1920. `Address`: the planet in the `#`, both ways.
- `Policy`: the page cannot ask for anything. `Rules`: no rule of style.css that dresses the section stands outside the marks.
- `Sun`: every place's light and local time, to the ms, against scdash/daylight.py.

The clock is the test's (`Date.now`). The page is read as the dashboard's own section is (test_page_section_daylight.READ).
Skipped without Edge. Run: `python -m unittest discover -s dashboard/tests -p "test_page_alone.py"`.
"""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib
import test_page_browser as T
import test_page_section_daylight as S
from scdash import daylight as DL

sys.path.insert(0, str(lib.DASHBOARD.parent / "tools"))
import pages  # noqa: E402

PAGE = pages.DOCS / "daylight" / "index.html"
SITES, T0, MIN = S.SITES, S.T0, 60000
WATCH = r"""
(() => {
  const real = Date.now.bind(Date), err = window.__errs = [];
  window.__at = %d;
  Date.now = () => (window.__at === null ? real() : window.__at);
  addEventListener("error", (e) => err.push("error: " + e.message));
  addEventListener("securitypolicyviolation", (e) => err.push("policy: " + e.effectiveDirective));
  for (const k of ["warn", "error"]) { const f = console[k]; console[k] = (...a) => { err.push(k + ": " + a.map(String).join(" ")); f.apply(console, a); }; }
})();
""" % (T0 * 1000)


@unittest.skipUnless(T.find_edge(), "Edge is not installed")
@browser_gate.real_browser
class _Page(unittest.TestCase):
    maxDiff = None
    file = PAGE

    @classmethod
    def setUpClass(cls):
        edge = T.Edge(T.find_edge())
        cls.addClassCleanup(edge.close)
        cls.page = edge.new_page("about:blank", before=(WATCH,))
        cls.addClassCleanup(cls.page.close)
        cls.page.call("Network.enable")
        cls.page.call("Log.enable")
        cls.page.size(1280, 900)

    def js(self, s):
        return self.page.js(s)

    def open(self, tail=""):
        self.page.call("Page.navigate", {"url": "about:blank"})      # so that another `#` is a new load too
        self.assertTrue(self.page.wait("location.href === 'about:blank'", 5))
        self.page.take_events("Network.requestWillBeSent")
        self.page.call("Page.navigate", {"url": self.file.as_uri() + tail})
        self.assertTrue(self.page.wait("!!document.querySelector('.ds__row')", 10), "the page drew its places")
        return self.read()

    def read(self):
        return self.js(S.READ)

    def tearDown(self):
        self.assertEqual(self.js("window.__errs"), [], "no error, no warning and nothing the policy stopped")
        self.page.pump()
        self.assertEqual([e["params"]["entry"]["text"] for e in self.page.take_events("Log.entryAdded")], [])

    def press(self, css, text):
        self.js("Array.from(document.querySelectorAll(%s)).find((n) => n.textContent.startsWith(%s)).click()" % (json.dumps(css), json.dumps(text)))
        return self.read()


class Opens(_Page):
    def test_it_asks_for_nothing_but_itself(self):
        self.open("#hurston")
        time.sleep(1.2)                                          # a tick too
        self.page.pump(0.2)
        asked = [e["params"]["request"]["url"] for e in self.page.take_events("Network.requestWillBeSent")]
        self.assertEqual([u for u in asked if not u.startswith("data:")], [self.file.as_uri()])

    def test_every_body_and_the_regions_with_their_light(self):
        at = self.open()
        self.assertEqual((at["body"], at["bodies"], at["on"]), ("Nyx I", 27, ["Nyx I"]))
        self.assertEqual(at["trust"], pages.daylight_data()["clocks"]["nyx-i"]["trust"]["text"])
        self.assertEqual(self.js("document.title"), "Daylight on every planet and moon · Star Citizen")
        want = {s.name: DL.light(SITES.bodies["nyx-i"], s, T0)[0] for s in SITES.places["nyx-i"] if s.kind == "region"}
        self.assertEqual(len(want), 8)
        self.assertEqual({r["name"]: r["state"] for r in at["rows"]}, {n: x["state"] for n, x in want.items()})
        for r in at["rows"]:
            self.assertEqual(r["clock"], self.js("%s + ' ' + new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' }).format(new Date(%d))" % (json.dumps(want[r["name"]]["next"]), want[r["name"]]["next_ms"])))
        self.assertEqual((at["ask"], at["own"], at["marks"]), ([], [], []), "no button that tells the service, nothing of the user's")

    def test_the_search_finds_one(self):
        self.open()
        self.js("(() => { const i = document.querySelector('.dsp__find input'); i.focus(); i.value = 'U3QN17'; i.dispatchEvent(new Event('input', { bubbles: true })); })()")
        at = self.read()
        self.assertEqual((at["found"], len(at["rows"])), ("1 place with “U3QN17” on 1 body", 1))
        self.assertIn("U3QN17", at["rows"][0]["name"])
        self.assertEqual(self.press(".ds__found + .pbtn", "Clear")["body"], "Nyx I")

    def test_the_tick_moves_the_words(self):
        first = self.open()["rows"][0]
        s = next(x for x in SITES.places["nyx-i"] if x.name == first["name"])
        for minutes in (0, 7, 45):
            now = T0 + 60 * minutes
            light = DL.light(SITES.bodies["nyx-i"], s, now)[0]
            left = (light["next_ms"] - now * 1000) // MIN
            self.js("window.__at = %d" % (now * 1000))
            has = "(() => { const r = Array.from(document.querySelectorAll('.ds__row')).find((n) => n.querySelector('.day__n').textContent === %s); return %%s; })()" % json.dumps(s.name)
            self.assertTrue(self.page.wait(has % ("r.querySelector('.day__word').textContent.includes(%s)" % json.dumps(" %d min" % left)), 4), (minutes, light, self.js(has % "r.textContent")))
            self.assertEqual(self.js(has % "r.querySelector('.ds__loc b').textContent"), DL.local_time(SITES.bodies["nyx-i"], s.lon, now))

    def test_what_fits(self):
        for w, h in ((1280, 900), (1080, 1920), (1920, 1080), (860, 1100)):
            self.page.size(w, h)
            for tail, chip in (("", None), ("#hurston", None), ("", "All")):
                at = self.open(tail)
                if chip:
                    at = self.press(".ds__bar .seg__b", chip)
                with self.subTest(size=(w, h), tail=tail, chip=chip):
                    self.assertEqual((at["bad"], at["small"]), ([], 18))
                    self.assertLessEqual(at["tall"], 1)
                    self.assertGreater(at["sight"], 3)
                    self.assertEqual(self.js("[document.documentElement.scrollWidth - innerWidth, document.documentElement.scrollHeight - innerHeight]"), [0, 0])
        self.page.size(1280, 900)


class Address(_Page):
    def test_it_opens_on_the_planet_in_it(self):
        for tail, body in (("#hurston", "Hurston"), ("#Pyro-IV", "Pyro IV"), ("", "Nyx I"), ("#", "Nyx I"), ("#nowhere", "Nyx I"), ("#%3Cb%3E", "Nyx I")):
            self.assertEqual(self.open(tail)["body"], body, tail)

    def test_a_pick_is_written_into_it(self):
        self.open()
        self.assertEqual(self.js("location.hash"), "", "opening writes nothing")
        n = self.js("history.length")
        for body, tail in (("Hurston", "#hurston"), ("Daymar", "#daymar"), ("Nyx I", "#nyx-i")):
            self.assertEqual((self.press(".dsp__b", body)["body"], self.js("location.hash")), (body, tail))
        self.assertEqual(self.js("history.length"), n, "Back leaves the page")

    def test_one_changed_by_hand_is_followed(self):
        self.open("#hurston")
        for tail, body in (("#yela", "Yela"), ("#nowhere", "Nyx I"), ("#yela", "Yela"), ("", "Nyx I")):
            self.js("location.hash = %s" % json.dumps(tail))
            self.assertTrue(self.page.wait("document.querySelector('.ds__body').textContent === %s" % json.dumps(body), 3), tail)


class Policy(_Page):
    def test_the_page_cannot_ask_for_anything(self):
        self.open()
        self.assertEqual(self.js("fetch('http://127.0.0.1:9/').then(() => 'answered', () => 'refused')"), "refused")      # were it let through, it would end on this PC
        self.assertEqual(self.js("(() => { const s = document.createElement('script'); s.textContent = 'window.__ran = 1'; document.head.appendChild(s); return window.__ran || 'refused'; })()"), "refused")
        self.assertEqual(self.js("window.__errs"), ["policy: connect-src", "policy: script-src-elem"], "it was the policy that refused")
        self.js("window.__errs = []")
        self.page.pump(0.2)
        self.page.take_events("Log.entryAdded")


class Rules(_Page):
    """A rule left outside the marks dresses the dashboard's section and not the page, and nothing else would say so."""

    # rules that fit the section, stay outside the marks and change nothing in it
    LEFT = {".si > b, .sticks__note,": "every text apart from its neighbors' direction: the names are English",
            "@container page (orientation: portrait) | .seg__b {": "a padding the section's own rule sets again"}
    FIND = """((css) => {
      const full = new CSSStyleSheet(), out = [];
      full.replaceSync(css);
      const flat = (rules, at) => Array.from(rules).flatMap((r) => (r.selectorText ? [[at + r.selectorText + " { " + r.style.cssText + " }", r.selectorText]] : r.cssRules ? flat(r.cssRules, r.cssText.split("{")[0].trim() + " | ") : []));
      const have = new Set(flat(document.styleSheets[0].cssRules, "").map((x) => x[0]));
      for (const [rule, sel] of flat(full.cssRules, "")) {
        if (have.has(rule)) continue;
        const still = sel.replace(/:(hover|focus-visible|focus-within|focus|active|disabled)\\b|::[a-z-]+/g, "");
        if (Array.from(document.querySelectorAll(still)).some((n) => n.closest(".ds"))) out.push(rule);
      }
      return out;
    })(%s)"""

    def test_none_that_fits_the_section_is_left_out(self):
        self.open()
        css, found = self.FIND % json.dumps(pages.read(pages.WEB / "style.css")), set()
        type_in = lambda q: lambda: self.js("(() => { const i = document.querySelector('.dsp__find input'); i.value = %s; i.dispatchEvent(new Event('input', { bubbles: true })); })()" % json.dumps(q))
        for step in (lambda: None, lambda: self.js("document.querySelector('.ds__row--region').click()"), lambda: self.press(".ds__bar .seg__b", "All"), lambda: self.press(".ds__gf .seg__b", "No trees"),
                     lambda: self.press(".dsp__b", "Hurston"), lambda: self.press(".dsp__b", "Lyria"), type_in("mill"), type_in("covalax")):
            step()
            found |= set(self.js(css))
        self.assertEqual({r[:200] for r in found if not r.startswith(tuple(self.LEFT))}, set(), "put it between the marks, or say in LEFT why the page needs it not")
        self.assertEqual(len(found), len(self.LEFT), "LEFT names a rule that is no longer there")


class Sun(_Page):
    """The page's own `dsLight` and `dsLocal`, handed out by one more line of script, against the service's arithmetic."""

    @classmethod
    def setUpClass(cls):
        d = tempfile.TemporaryDirectory()
        cls.addClassCleanup(d.cleanup)
        cls.file = Path(d.name).resolve() / "index.html"
        cls.file.write_bytes(pages.render("daylight", pages.SECTIONS["daylight"], "  window.sun = { light: dsLight, local: dsLocal, data: DATA };\n").encode("utf-8"))
        super().setUpClass()

    def test_every_place_at_six_moments_of_a_day(self):
        self.open()
        times = [int(T0) + k * 14400 + 61 * k for k in range(6)]
        got = self.js("""(() => { const at = %s, D = sun.data; return D.catalog.bodies.map((b) => [b.key, b.places.map((e) => [e.p, at.map((t) => {
            const c = D.clocks[b.key].shift_ms, l = sun.light(e, b.turn_ms, c, t * 1000); return [l.state, l.changes, sun.local(e.z, b.turn_ms, c, t * 1000)]; })])]); })()""" % json.dumps(times))
        count, bad = 0, []
        self.assertEqual([k for k, _ in got], [k for k in SITES.order if SITES.places[k]])
        for key, places in got:
            body = SITES.bodies[key]
            self.assertEqual([p for p, _ in places], [s.place for s in SITES.places[key]])
            for (p, reads), s in zip(places, SITES.places[key]):
                count += 1
                for t, read in zip(times, reads):
                    x = DL.light(body, s, t)[0]
                    state = x["state"] if x["changes"] or x["state"] != "dawn" else "dusk"      # twilight for good: one word for both
                    want = [state, [list(c) for c in x["changes"]], DL.local_time(body, s.lon, t)]
                    if read != want:
                        bad.append((key, p, t, read, want))
        self.assertEqual(count, 1166)
        self.assertEqual(bad[:5], [], "%d of %d differ" % (len(bad), count * len(times)))


del _Page                                      # a base class, not a test


if __name__ == "__main__":
    unittest.main()
