"""Tests of SC Guide's app frame (plan T854, stage S1; T887), on the fixture's app data.

    python -m unittest discover -s tools -p "test_guide_app.py"

The static tests run any time. The browser tests start headless Edge through tools/headless.py (by way of
tools/guide_app_support.py) and skip, saying so, while StarCitizen.exe runs or when no browser is found.
"""
import json
import re
import shutil
import tempfile
import time
import unittest
from pathlib import Path

import guide_app_support as G

APP = G.REPO / "guide" / "app"
SCRIPTS = ["js/core/scg.js", "js/core/dom.js", "js/core/store.js", "js/core/router.js", "js/core/frame.js",
           "js/core/list.js", "js/core/search.js", "js/core/refresh.js", "js/kb/list.js", "js/kb/record.js",
           "js/kb/blocks.js", "js/you/prose.js", "js/you/now.js", "js/you/plans.js", "js/you/journal.js",
           "js/you/hangar.js", "js/you/notes.js", "js/you/yours.js", "js/app/changes.js", "js/app/about.js",
           "js/app/ptu.js", "js/core/start.js"]
FORBIDDEN = ["innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "DOMParser",
             "createContextualFragment", "srcdoc", "fetch(", "XMLHttpRequest", "WebSocket", "EventSource",
             "sendBeacon", "import(", "Worker(", "@font-face", "@import"]
PAYLOADS = ["<img src=x onerror=window.__x=1>", "<script>window.__x=1</script>"]


def app_files():
    return sorted(p for p in APP.rglob("*") if p.is_file())


def strip_comments(js):
    return re.sub(r"/\*.*?\*/", "", js, flags=re.S)


class Static(unittest.TestCase):
    """Rules 1 and 2 of the brief, read from the files (no browser)."""

    def test_no_markup_or_network_word_in_any_file(self):
        for p in app_files():
            text = p.read_text(encoding="utf-8")
            for w in FORBIDDEN:
                self.assertNotIn(w, strip_comments(text) if p.suffix == ".js" else text, "%s holds %s" % (p, w))
            self.assertIsNone(re.search(r"https?:", text, re.I), "%s holds an http(s) address" % p)
            self.assertIsNone(re.search(r"""["'(]\s*//|url\(""", text), "%s holds a //-address or url(" % p)
            self.assertIsNone(re.search(r"\son[a-z]+\s*=", text if p.suffix == ".html" else ""), "%s: an on... attribute" % p)
            self.assertIsNone(re.search(r"set(Timeout|Interval)\(\s*['\"]", text), "%s: a string timer" % p)

    def test_only_dom_js_makes_elements_and_attributes(self):
        for p in app_files():
            if p.suffix != ".js" or p.name == "dom.js" and p.parent.name == "core":
                continue
            text = p.read_text(encoding="utf-8")
            for w in ("setAttribute", "createElement", "createTextNode"):
                self.assertNotIn(w, text, "%s holds %s" % (p, w))
            self.assertIsNone(re.search(r"(?<!SCG)\.(src|href)\s*=[^=]", text), "%s sets src or href" % p)

    def test_index_names_exactly_the_scripts(self):
        html = (APP / "index.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'<script src="([^"]+)"></script>', html), SCRIPTS)
        self.assertEqual(html.count("<script"), len(SCRIPTS))
        for s in SCRIPTS:
            self.assertTrue((APP / s).is_file(), s)

    def test_stubs_are_a_comment_and_nothing_else(self):
        for s in SCRIPTS[8:21]:
            self.assertEqual(strip_comments((APP / s).read_text(encoding="utf-8")).strip(), "", s)

    def test_the_static_scan_can_fail(self):
        bad = "x.innerHTML = name; fetch('https:" + "//h/x.js')"
        self.assertTrue(any(w in bad for w in FORBIDDEN))
        self.assertIsNotNone(re.search(r"https?:", bad))


def browser_skip():
    if G.game_running():
        return "StarCitizen.exe is running: browser tests wait until the game is closed"
    if not G.find_browser():
        return "no Edge or Chrome found"
    return None


class Base(unittest.TestCase):
    store = True
    changes = False
    size = G.SIZES["L"]

    @classmethod
    def setUpClass(cls):
        why = browser_skip()
        if why:
            raise unittest.SkipTest(why)
        cls.tmp = Path(tempfile.mkdtemp(prefix="scg-app-"))
        cls.page = G.fixture_tree(cls.tmp, store=cls.store, changes=cls.changes)
        cls.b = None

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "b", None):
            cls.b.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def browser(self, route="", size=None):
        if self.__class__.b is None:
            self.__class__.b = G.Browser(self.page, size or self.size, route)
        else:
            self.b.set_size(*(size or self.size))
            self.b.open(route)
        return self.__class__.b

    def go(self, route, settle=0.4):
        self.b.eval("SCG.go(%s)" % json.dumps(route))
        self.b.settle(settle)

    def state(self):
        return self.b.eval("(function(){var s=document.querySelector('main.state');return s.hidden?null:s.getAttribute('data-state');})()")

    def band(self):
        return self.b.eval("(function(){var b=document.querySelector('.band');return b.hidden?null:[b.getAttribute('data-band'),b.textContent];})()")


class Safety(Base):
    """R-A6 (data is never markup), the loader's refusals and R-A7 (only local files)."""

    def test_ra6_payloads_show_as_text(self):
        G.mutate(self.tmp, "manifest.js", lambda m: m["sections"][0].update(label=PAYLOADS[0]))
        part = json.loads(json.dumps(G.read_file(G.data_dir(self.tmp) / "search.00.js")))
        part["name"][0] = PAYLOADS[0]
        part["name"][1] = PAYLOADS[1]
        G.put_file(self.tmp, "search.00.js", part)
        G.mutate(self.tmp, "user.js", lambda u: u.update(updated="2027-01-10T09:00:00-08:00"))
        b = self.browser("#/search?q=" + "%3Cimg")
        b.wait("SCG.search.loaded()")
        b.settle(0.5)
        self.assertIn(PAYLOADS[0], b.eval("document.querySelector('.nav').textContent"))
        self.go("#/search?q=script")
        self.assertIn(PAYLOADS[1], b.eval("document.querySelector('.searchsec').textContent"))
        self.assertEqual(b.eval("document.images.length"), 0)
        self.assertEqual(b.eval("document.querySelectorAll('body script').length"), len(SCRIPTS))
        self.assertIsNone(b.eval("window.__x === undefined ? null : window.__x"))

    def test_loader_refuses_names_outside_the_folder(self):
        tmp = Path(tempfile.mkdtemp(prefix="scg-ld-"))
        try:
            page = G.fixture_tree(tmp, store=False)
            bad = ["../../x.js", "http:" + "//127.0.0.1:9/x.js", "//h/x.js", "C:/x.js"]
            G.mutate(tmp, "manifest.js", lambda m: [m["files"].__setitem__(f, "sha256:0") for f in bad] and None)
            b = G.Browser(page, self.size)
            try:
                b.wait("SCG.fault !== null")
                self.assertEqual(self.__class__.state.__get__(self)() if False else b.eval(
                    "document.querySelector('main.state').getAttribute('data-state')"), "cannotread")
                reqs = b.requests()
                for f in ["x.js", "127.0.0.1"]:
                    self.assertFalse([u for u in reqs if f in u], reqs)
                self.assertEqual(b.eval("document.querySelector('.band').getAttribute('data-band')"), "cannot")
            finally:
                b.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_a_file_that_puts_another_name_is_refused(self):
        tmp = Path(tempfile.mkdtemp(prefix="scg-ld2-"))
        try:
            page = G.fixture_tree(tmp, store=False)
            v = G.read_file(G.data_dir(tmp) / "search.00.js")
            G.put_file(tmp, "search.00.js", v, name="manifest")
            b = G.Browser(page, self.size)
            try:
                b.wait("SCG.fault !== null", 10)
                self.assertEqual(b.eval("SCG.fault"), "search.00.js")
                self.assertIn("search.00.js", b.eval("document.querySelector('main.state').textContent"))
            finally:
                b.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_img_names_and_the_load_api_refuse_without_a_request(self):
        b = self.browser("#/search")
        b.clear_events()
        out = b.eval("""(function(){var r=[];
          ['../x.png','img/../x.png','img/a b.png','http:'+'//h/x.png','img/x.svg','/img/x.png'].forEach(function(n){
            r.push(SCG.dom.img(n,'alt').className);});
          SCG.load('../../x.js').catch(function(){}); SCG.load('C:/x.js').catch(function(){});
          return r;})()""")
        b.settle(0.3)
        self.assertEqual(set(out), {"picture-off"})
        self.assertEqual([u for u in b.requests() if "x.png" in u or "x.js" in u], [])
        self.assertEqual(b.eval("SCG.dom.img('img/ok.png','alt').tagName"), "IMG")

    def test_ra7_every_request_is_a_local_file_under_the_tree(self):
        b = self.browser("#/now")
        root = self.tmp.resolve().as_uri()
        for r in ["#/now", "#/plans", "#/ships", "#/ship-items", "#/search?q=a", "#/search", "#/go/ship:none", "#/zzz",
                  "#/about", "#/changes"]:
            self.go(r, 0.3)
        b.settle(0.5)
        reqs = b.requests()
        self.assertTrue(reqs)
        self.assertEqual([u for u in reqs if not u.startswith(root)], [])


class Frame(Base):
    """R-A1 and R-A10 at the three sizes, rule 8's sizes, and the states of rule 7."""

    ROUTES = ["#/now", "#/search", "#/search?q=a", "#/search?q=zzqx", "#/go/ship:nothing_here", "#/ships"]

    def test_ra1_sizes_and_measures(self):
        for name, size in G.SIZES.items():
            b = self.browser("#/now", size)
            for r in self.ROUTES:
                self.go(r, 0.3)
                if r == "#/search?q=a":
                    b.eval("SCG.search.focus(); SCG.search.show('a')")
                m = G.measure(b)
                with self.subTest(size=name, route=r):
                    self.assertFalse(m["docScrolls"], m)
                    self.assertGreaterEqual(m["minFont"], 18, m)
                    self.assertEqual(m["past"], [], m)
                    self.assertEqual(m["clipped"], [], m)
                b.eval("SCG.search.close()")
            dims = b.eval("""(function(){var q=function(s){var e=document.querySelector(s);return e?e.getBoundingClientRect():null;};
              var t=q('.top'),n=q('.nav'),a=q('.nav__grp.is-cur .nav__a'),h=q('.nav__h'),bk=q('.hb'),s=q('.search');
              return {top:t.height,nav:n.width,item:a.height,head:h.height,hb:[bk.width,bk.height],search:s.width};})()""")
            with self.subTest(size=name, dims=dims):
                if name == "L4K":
                    self.assertEqual((dims["top"], dims["nav"], dims["item"], dims["hb"]), (72, 280, 44, [48, 44]))
                    self.assertLessEqual(dims["search"], 1400)
                elif name == "L":
                    self.assertEqual((dims["top"], dims["nav"], dims["item"]), (72, 232, 44))
                    self.assertEqual(b.eval("getComputedStyle(document.querySelector('.build .cap')).display"), "none")
                else:
                    self.assertEqual((dims["head"], dims["item"]), (50, 52))

    def test_floor_notice(self):
        b = self.browser("#/now", (1600, 850))
        self.assertEqual(b.eval("getComputedStyle(document.querySelector('.toosmall')).display"), "grid")
        b.set_size(900, 1600)
        b.settle(0.2)
        self.assertEqual(b.eval("getComputedStyle(document.querySelector('.toosmall')).display"), "grid")
        b.set_size(*G.SIZES["P"])
        b.settle(0.2)
        self.assertEqual(b.eval("getComputedStyle(document.querySelector('.toosmall')).display"), "none")

    def test_theme_and_ra9_storage_cleared(self):
        b = self.browser("#/search?q=a")
        before = b.eval("[document.querySelectorAll('.nav__a').length, document.querySelector('.build').textContent, document.querySelectorAll('.searchsec .hit').length]")
        b.click(".tbtn")
        self.assertEqual(b.eval("document.documentElement.getAttribute('data-theme')"), "light")
        self.assertEqual(b.eval("localStorage.getItem('scg.theme')"), '"light"')
        self.assertEqual(b.eval("Object.keys(localStorage).filter(function(k){return k.indexOf('scg.')!==0;}).length"), 0)
        b.eval("localStorage.clear()")
        b.open("#/search?q=a")
        b.wait("SCG.search.loaded()")
        b.settle(0.3)
        after = b.eval("[document.querySelectorAll('.nav__a').length, document.querySelector('.build').textContent, document.querySelectorAll('.searchsec .hit').length]")
        self.assertEqual(before, after)
        self.assertEqual(b.eval("document.documentElement.getAttribute('data-theme')"), "dark")


if __name__ == "__main__":
    unittest.main()
