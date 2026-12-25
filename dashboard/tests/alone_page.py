"""A page that stands alone (tools/pages.py) in a real browser, opened from its file: what its tests share (plan T1160).

`Page` is the base class: `name` is the section, `open(tail)` opens docs/<name>/index.html with that end of the address, `js`,
`press(css, text)`, `find(text)`, `sizes()` and `left_out(within, LEFT)` do what they say below. After each test the page must
have written no error and no warning, and its policy must have stopped nothing.

The tests of every page are in test_page_alone.py, a section's own in test_page_alone_<name>.py:

    import alone_page as A

    class Opens(A.Page):
        name = "ores"
        def test_it(self): ...

The base class stands in this module, which no test pattern matches, so unittest never runs it by itself.
"""
import json
import sys
import unittest

import browser_gate
import scdash_testlib as lib
import test_page_browser as T

sys.path.insert(0, str(lib.DASHBOARD.parent / "tools"))
import pages  # noqa: E402

SIZES = ((320, 640), (390, 844), (844, 390), (960, 1040), (1080, 1920), (1280, 900), (1920, 1080))
PHONES = SIZES[:3]                              # alone.css's phone; the next two are portrait, the last two landscape
WATCH = r"""
(() => {
  const real = Date.now.bind(Date), err = window.__errs = [];
  window.__at = %s;
  Date.now = () => (window.__at === null ? real() : window.__at);
  // not a fault: an observer's answer changed a size in the same frame, and the browser tells it in the next one
  addEventListener("error", (e) => { if (!/^ResizeObserver loop/.test(e.message)) err.push("error: " + e.message); });
  addEventListener("securitypolicyviolation", (e) => err.push("policy: " + e.effectiveDirective));
  for (const k of ["warn", "error"]) { const f = console[k]; console[k] = (...a) => { err.push(k + ": " + a.map(String).join(" ")); f.apply(console, a); }; }
})();
"""
FIND = """((css, within) => {
  const full = new CSSStyleSheet(), out = [];
  full.replaceSync(css);
  const flat = (rules, at) => Array.from(rules).flatMap((r) => (r.selectorText ? [[at + r.selectorText + " { " + r.style.cssText + " }", r.selectorText]] : r.cssRules ? flat(r.cssRules, r.cssText.split("{")[0].trim() + " | ") : []));
  const have = new Set(flat(document.styleSheets[0].cssRules, "").map((x) => x[0]));
  for (const [rule, sel] of flat(full.cssRules, "")) {
    if (have.has(rule)) continue;
    const still = sel.replace(/:(hover|focus-visible|focus-within|focus|active|disabled)\\b|::[a-z-]+/g, "");
    if (Array.from(document.querySelectorAll(still)).some((n) => n.closest(within))) out.push(rule);
  }
  return out;
})(%s, %s)"""


@unittest.skipUnless(T.find_edge(), "Edge is not installed")
@browser_gate.real_browser
class Page(unittest.TestCase):
    maxDiff = None
    name = None                                 # the section
    file = None                                 # another file than docs/<name>/index.html: a page the test made
    now = None                                  # the page's clock, in seconds: it stands there; None: this PC's
    drawn = "#view-host > *"                    # there once the section has drawn itself
    search = ".bar__find input"                 # its search box

    @classmethod
    def setUpClass(cls):
        edge = T.Edge(T.find_edge())
        cls.addClassCleanup(edge.close)
        cls.page = edge.new_page("about:blank", before=(WATCH % ("null" if cls.now is None else cls.now * 1000),))
        cls.addClassCleanup(cls.page.close)
        cls.page.call("Network.enable")
        cls.page.call("Log.enable")
        cls.page.size(1280, 900)

    def tearDown(self):
        self.assertEqual(self.js("window.__errs"), [], "no error, no warning and nothing the policy stopped")
        self.page.pump()
        self.assertEqual([e["params"]["entry"]["text"] for e in self.page.take_events("Log.entryAdded")], [])

    def js(self, s):
        return self.page.js(s)

    @property
    def address(self):
        return (self.file or pages.DOCS / self.name / "index.html").as_uri()

    def open(self, tail=""):
        """Loads the page anew, `tail` ("#hurston") at the end of its address, and waits until its section is drawn."""
        self.page.call("Page.navigate", {"url": "about:blank"})      # so that another `#` is a new load too
        self.assertTrue(self.page.wait("location.href === 'about:blank'", 5))
        self.page.take_events("Network.requestWillBeSent")
        self.page.call("Page.navigate", {"url": self.address + tail})
        self.assertTrue(self.page.wait("!!document.querySelector(%s)" % json.dumps(self.drawn), 10), "the page drew its section")

    def asked(self, seconds=0.2):
        """Every address the page asked for since `open`, but what it holds itself."""
        self.page.pump(seconds)
        return [u for u in (e["params"]["request"]["url"] for e in self.page.take_events("Network.requestWillBeSent")) if not u.startswith("data:")]

    def press(self, css, text=""):
        """Presses the first of `css` whose words begin with `text`."""
        self.js("Array.from(document.querySelectorAll(%s)).find((n) => n.textContent.startsWith(%s)).click()" % (json.dumps(css), json.dumps(text)))

    def find(self, text):
        """Writes `text` into the search box, as a keyboard would."""
        self.js("(() => { const i = document.querySelector(%s); i.focus(); i.value = %s; i.dispatchEvent(new Event('input', { bubbles: true })); })()" % (json.dumps(self.search), json.dumps(text)))

    def look(self, scheme):
        self.page.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": scheme}] if scheme else []})

    def sizes(self, only=SIZES):
        """The open page at each size, light and dark: (width, height, "light" or "dark"), one after another without a load."""
        for w, h in only:
            self.page.size(w, h)
            for scheme in ("light", "dark"):
                self.look(scheme)
                yield w, h, scheme
        self.look(None)
        self.page.size(1280, 900)

    def left_out(self, within, left=()):
        """The rules of style.css that fit something in `within` as the page stands now and are not in it: a rule left outside
        the marks dresses the dashboard's section and not the page, and nothing else would say so. `left`: how those begin
        that the page needs not (say why there); `self.met` holds the ones of them that were met."""
        found = self.js(FIND % (json.dumps(pages.read(pages.WEB / "style.css")), json.dumps(within)))
        self.met = getattr(self, "met", set()) | {x for x in left for r in found if r.startswith(x)}
        return {r[:200] for r in found if not r.startswith(tuple(left))}
