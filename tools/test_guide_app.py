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
             "sendBeacon", "import(", "Worker(", "@font-face", "@import", "setHTMLUnsafe", "parseHTMLUnsafe", "setHTML"]
PAYLOADS = ["<img src=x onerror=window.__x=1>", "<script>window.__x=1</script>"]
# What a page shows after a payload (R-A6): no code ran, no picture but the store's, no on... attribute, no script
# but the 22, and whether a payload's text is on the page. Taken from review T898's probe p1.
SAFE_JS = """(function(){var imgs=[].filter.call(document.images,function(i){var s=i.getAttribute('src')||'';
  return !/^\\.\\.\\/data\\/user\\/img\\//.test(s);}).length;
  return {x: window.__x===undefined?null:window.__x, badimgs: imgs,
          onattrs: document.querySelectorAll('[onerror],[onload],[onclick]').length,
          bodyscripts: document.querySelectorAll('body script').length,
          shows: document.body.textContent.indexOf('<img src=x')>=0};})()"""


def walk(v, fn):
    if isinstance(v, dict):
        return {k: walk(x, fn) for k, x in v.items()}
    if isinstance(v, list):
        return [walk(x, fn) for x in v]
    return fn(v) if isinstance(v, str) else v


def prose(s):
    """A payload before every string that reads as words (a space, over 8 characters): never an id or a key."""
    return (PAYLOADS[0] + " " + PAYLOADS[1] + " " + s) if (" " in s and len(s) > 8) else s


def every_route(tree):
    """Every route form of the fixture: each section, a record of every table, Search in each section, #/go/,
    a rename, not here."""
    m = G.read_file(G.data_dir(tree) / "manifest.js")
    out = ["#/" + s["route"] for s in m["sections"]]
    for name, tb in m["tables"].items():
        if tb.get("missing") or not tb.get("rows"):
            continue
        rows = G.read_file(G.data_dir(tree) / tb["rows"])["rows"]
        sec = m["kinds"].get(rows[0][0]) if rows else None
        if sec:
            out.append("#/%s/%s:%s" % (sec, rows[0][0], rows[0][1]))
            out.append("#/go/%s:%s" % (rows[0][0], rows[0][1]))
    out += ["#/search?q=a&in=" + s["route"] for s in m["sections"]]
    out += ["#/search?q=e", "#/search?q=a&in=own", "#/go/ship:none", "#/zzz", "#/ships/ship:none"]
    return out


def app_files():
    """The app's text files: the window's icon (`icon/guide.ico`, the compass, X1-E) is binary and holds no code."""
    return sorted(p for p in APP.rglob("*") if p.is_file() and p.suffix != ".ico")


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

    def test_the_static_scan_can_fail(self):
        bad = "x.innerHTML = name; fetch('https:" + "//h/x.js')"
        self.assertTrue(any(w in bad for w in FORBIDDEN))
        self.assertIsNotNone(re.search(r"https?:", bad))
        for w in ("x.setHTMLUnsafe(s)", "Document.parseHTMLUnsafe(s)", "x.setHTML(s)"):     # review T898, M1
            self.assertTrue(any(f in w for f in FORBIDDEN), w)

    def test_core_sets_classes_only_through_dom_js(self):
        """Review T898's suggestion: no `className =` in the frame's own files (dom.attr(node, "class", ...))."""
        for p in sorted((APP / "js" / "core").glob("*.js")):
            if p.name != "dom.js":
                self.assertIsNone(re.search(r"\.className\s*=[^=]", strip_comments(p.read_text(encoding="utf-8"))), p)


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

    def works(self, section):
        """The section shows: its view (a built section; the state box hidden) or its "not built yet" box."""
        self.assertIn(self.state(), (None, "unbuilt"))
        self.assertEqual(self.b.eval("SCG.shownSection()"), section)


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
                b.wait("SCG.faultOf('search') !== null", 10)
                self.assertEqual(b.eval("SCG.faultOf('search')"), "search.00.js")
                self.assertIsNone(b.eval("SCG.fault"))                       # only the Search section (T900)
                self.assertEqual(b.eval("SCG.shownSection()"), "now")
                self.assertIsNone(b.eval("(function(){var s=document.querySelector('main.state');return s.hidden?null:s.getAttribute('data-state');})()"))
                b.eval("SCG.go('#/search?q=a')")
                b.settle(0.3)
                self.assertEqual(b.eval("document.querySelector('main.state').getAttribute('data-state')"), "cannotfile")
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
        """Every route form (every_route) and up to 150 of the in-app links they show (review T898, F5)."""
        b = self.browser("#/now")
        b.wait("SCG.search.loaded()")
        root = self.tmp.resolve().as_uri()
        links = []
        for r in every_route(self.tmp):
            self.go(r, 0.3)
            links += b.eval("[].map.call(document.querySelectorAll('main:not([hidden]) a[href^=\"#/\"], .nav a'),"
                            "function(a){return a.getAttribute('href');})")
        for r in sorted(set(links))[:150]:
            self.go(r, 0.1)
        b.settle(0.5)
        reqs = b.requests()
        self.assertGreater(len(set(links)), 20)
        self.assertTrue(reqs)
        self.assertEqual([u for u in reqs if not u.startswith(root)], [])

    def test_ra6_payloads_in_every_data_file_on_every_route(self):
        """R-A6 over every data file the fixture writes (review T898, F5): a payload before every string that reads
        as words in every file under guide/data/app/live, the labels of the manifest, status.js and build-status.js;
        then every route, each with the search panel open."""
        tmp = Path(tempfile.mkdtemp(prefix="scg-r6-"))
        try:
            page = G.fixture_tree(tmp, changes=True)
            d = G.data_dir(tmp)
            names = sorted(p.name for p in d.iterdir() if p.name != "manifest.js")
            for f in names:
                G.mutate(tmp, f, lambda v: walk(v, prose))

            def man(m):
                for s in m["sections"]:
                    s["label"] = PAYLOADS[0] + s["label"]
                for tn, tb in m["tables"].items():
                    tb["label"] = PAYLOADS[1] + tb.get("label", tn)
                m["tables"]["ores"]["build"]["version"] = "0.0.0.5" + PAYLOADS[0]
                m["user"]["updated"] = PAYLOADS[0]
                m["changes"]["to"]["build"] = PAYLOADS[0]
            G.mutate(tmp, "manifest.js", man)
            G.write_status(tmp, version="99.0.0.0" + PAYLOADS[0])
            G.mutate(tmp, "build-status.js", lambda v: {"ok": False, "faults": 1, "fault": PAYLOADS[1]})
            part = G.read_file(d / "search.00.js")
            part["name"][0], part["name"][1] = PAYLOADS
            G.put_file(tmp, "search.00.js", part)
            b = G.Browser(page, G.SIZES["L"], "#/now")
            try:
                b.wait("SCG.search.loaded()")
                seen, shown = {}, 0
                for r in every_route(tmp) + ["#/search?q=img", "#/search?q=script", "#/zzz%3Cimg%20src=x%3E"]:
                    b.eval("SCG.go(%s)" % json.dumps(r))
                    b.settle(0.3)
                    b.eval("SCG.search.show('img')")
                    s = b.eval(SAFE_JS)
                    b.eval("SCG.search.close()")
                    shown += 1 if s.pop("shows") else 0
                    seen[r] = s
                self.assertEqual({r: s for r, s in seen.items()
                                  if s != {"x": None, "badimgs": 0, "onattrs": 0, "bodyscripts": len(SCRIPTS)}}, {})
                self.assertGreater(len(seen), 40)
                self.assertEqual(shown, len(seen))                           # a payload's text shows on every route
                self.assertEqual(len(names), len(list(d.iterdir())) - 1)
            finally:
                b.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_dom_refuses_attributes_tags_and_script_paths(self):
        """dom.attr's allowed names (review T898, M1b), dom.el's allowed tags (its suggestion), dom.script's path
        check (M2b) and SCG.load's own name check (M2a), each alone: no request goes out."""
        b = self.browser("#/now")
        b.clear_events()
        out = b.eval("""(function(){
          function throws(fn){ try { fn(); return false; } catch (e) { return true; } }
          var D = SCG.dom, r = {attr: {}, tag: {}, script: {}};
          ['onclick','onerror','style','srcdoc','formaction','xlink:href','src'].forEach(function(n){
            r.attr[n] = throws(function(){ D.el('span', (function(){var o={}; o[n]='window.__x=1'; return o;})()); }) &&
                        throws(function(){ D.attr(D.el('span'), n, 'x'); }); });
          r.attr.href = throws(function(){ D.el('a', {href: 'javascript:window.__x=1'}); });
          r.attr.ok = !throws(function(){ D.el('span', {title: 't', 'data-x': '1', 'aria-label': 'l'}); });
          ['script','iframe','object','embed','link','style','meta','base','img','form','svg','template','frame']
            .forEach(function(t){ r.tag[t] = throws(function(){ D.el(t); }); });
          r.tag.ok = !throws(function(){ D.el('span'); D.el('table'); D.el('dl'); });
          ['../../x.js','../data/app/live/../../x.js','http:'+'//h/x.js','../data/x.js','../data/app/live/X.js',
           '../data/user/img/a.js','../data/app/other/a.js'].forEach(function(p){ r.script[p] = throws(function(){ D.script(p, 'x'); }); });
          r.script.ok = D.script('../data/app/live/user.js', 'user').tagName;
          window.__refused = null;
          SCG.load('zz_not_named.js').then(function(){ window.__refused = 'loaded'; }, function(e){ window.__refused = e.why; });
          return r; })()""")
        b.settle(0.4)
        self.assertEqual(out["attr"], dict({n: True for n in ["onclick", "onerror", "style", "srcdoc", "formaction",
                                                               "xlink:href", "src", "href"]}, ok=True))
        self.assertTrue(all(out["tag"].values()), out["tag"])
        self.assertEqual(out["script"].pop("ok"), "SCRIPT")
        self.assertTrue(all(out["script"].values()), out["script"])
        self.assertEqual(b.eval("window.__refused"), "refused")
        self.assertEqual([u for u in b.requests() if "zz_not_named" in u or "x.js" in u], [])
        self.assertIsNone(b.eval("SCG.faultOf('now')"))              # a name the manifest does not give faults nothing
        self.assertIsNone(b.eval("window.__x === undefined ? null : window.__x"))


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

    def test_a_filter_select_draws_at_18px_in_the_theme(self):
        """S3's filters are native <select class="fl">: inherited font (18 px floor) and the pane's color."""
        b = self.browser("#/now")
        b.eval("""(function(){var s=SCG.dom.el('select','fl',SCG.dom.el('option',null,'Owned'),SCG.dom.el('option',null,'Noted'));
          document.querySelector('.top').appendChild(s);})()""")
        m = G.measure(b)
        self.assertGreaterEqual(m["minFont"], 18, m)
        got = b.eval("""(function(){var s=document.querySelector('select.fl');
          return [parseFloat(getComputedStyle(s).fontSize), getComputedStyle(s).backgroundColor,
                  getComputedStyle(document.documentElement).getPropertyValue('--c-pane').trim()];})()""")
        self.assertGreaterEqual(got[0], 18)
        probe = b.eval("(function(){var d=SCG.dom.el('div');d.style.color='var(--c-pane)';document.body.appendChild(d);"
                       "var c=getComputedStyle(d).color;d.remove();return c;})()")
        self.assertEqual(got[1], probe)


# ----------------------------------------------------------------------------- test sections (registered at run time)

TEST_SECTIONS_JS = r"""(function(routes){
  window.__log = window.__log || [];
  routes.forEach(function(r){
    var n = 0;
    SCG.section(r, {
      mount: function(el){ el.__mounted = (el.__mounted || 0) + 1; window.__log.push(['mount', r]);
                           el.appendChild(SCG.dom.el('div', 'tsec', 'Test section ' + r)); },
      show: function(st, route){ n = (st && st.sec === r ? st.n : 0) + 1;
                                 window.__log.push(['show', r, st, route.hash, route.record, route.table || null,
                                                    route.row ? route.row[2] : null, route.query]); },
      hide: function(){ window.__log.push(['hide', r]); },
      state: function(){ return {sec: r, n: n}; }
    });
  });
  return true;
})(%s)"""

LAST_SHOW = "(function(){for(var i=__log.length-1;i>=0;i--) if(__log[i][0]==='show') return __log[i]; return null;})()"

LIST_SECTION_JS = r"""(function(route, n, extra){
  window.__opened = [];
  SCG.section(route, {
    mount: function(el){
      var rows = [];
      for (var i = 0; i < n; i++) rows.push(['Item ' + i + ' ' + extra, 'v' + i, String(i)]);
      var p = SCG.pane({cap: 'Test list', flush: true});
      window.__lst = SCG.list({rows: rows, columns: [{label: 'Name'}, {label: 'Value'}, {label: 'N', cls: 'r'}],
                               onOpen: function(row, i){ window.__opened.push(i); }});
      p.body.appendChild(window.__lst.el);
      el.appendChild(p.el);
      el.style.gridTemplateRows = 'minmax(0, 1fr)';
      el.style.setProperty('--cols', 'minmax(0, 1fr) 120px 80px 0px');   /* as a cols-* class gives S2's lists */
      window.__lst.rowsEl.style.height = '100%%';
      p.body.style.display = 'flex'; p.body.style.flexDirection = 'column';
    },
    show: function(st){ if (st) window.__lst.state(st); },
    hide: function(){},
    state: function(){ return window.__lst.state(); }
  });
  return true;
})(%s, %d, %s)"""


class Routes(Base):
    """R-A2 (each section keeps its state), R-A3 and R-A4 (every route form; not here, with the rename)."""
    changes = True

    def test_ra2_ten_switches_and_back_steps_keep_each_sections_state(self):
        b = self.browser("#/now")
        b.eval(TEST_SECTIONS_JS % json.dumps(["plans", "ships", "notes"]))
        self.go("#/ships?q=hauler&cat=c1", 0.2)
        seq = ["plans", "notes", "ships", "plans", "notes", "ships", "plans", "ships", "notes", "plans"]
        for r in seq:                                   # ten switches by the rail, as the user makes them
            b.click('.nav__a[data-route="%s"]' % r)
            b.settle(0.15)
        for _ in range(6):                              # six Back steps: four by history, two by the Back button
            b.eval("history.back()") if _ < 4 else b.click(".hb")
            b.settle(0.25)
        b.click(".hb:nth-child(2)")                     # one Forward step
        b.settle(0.25)
        log = b.eval("__log")
        shows = [e for e in log if e[0] == "show"]
        seen = {}
        for e in shows:
            r, st = e[1], e[2]
            with self.subTest(show=e):
                if r not in seen:
                    self.assertIsNone(st)
                else:
                    self.assertEqual(st, {"sec": r, "n": seen[r]})
                seen[r] = (st["n"] if st else 0) + 1
                if r == "ships":
                    self.assertEqual(e[3], "#/ships?q=hauler&cat=c1")       # the rail goes back to its last route
                    self.assertEqual(e[7], {"q": "hauler", "cat": "c1"})
        self.assertEqual(len(shows), 1 + 10 + 7)
        expect = ["ships"] + seq + list(reversed(["ships"] + seq[:-1]))[:6]
        expect.append(seq[4])
        self.assertEqual([e[1] for e in shows], expect)
        self.assertEqual([e[1] for e in log if e[0] == "mount"], ["ships", "plans", "notes"])
        hosts = b.eval("[].map.call(document.querySelectorAll('main.main'),function(h){return [h.getAttribute('data-section'),"
                       "h.__mounted||0,h.querySelectorAll('.tsec').length,h.hidden];})")
        for h in hosts:
            if h[0] in ("plans", "ships", "notes"):
                self.assertEqual(h[1:3], [1, 1], h)                          # mounted once, never rebuilt
            self.assertEqual(h[3], h[0] != seq[4], h)                        # only the section shown is visible
        self.assertEqual(b.eval("[document.querySelectorAll('.hb')[0].disabled, document.querySelectorAll('.hb')[1].disabled]"),
                         [False, False])

    def test_ra3_ra4_every_route_form_opens(self):
        b = self.browser("#/now")
        b.wait("SCG.search.loaded()")
        b.eval(TEST_SECTIONS_JS % json.dumps(["ships", "ship-items"]))
        self.go("#/ships")
        e = b.eval(LAST_SHOW)
        self.assertEqual((e[1], e[3], e[4], e[7]), ("ships", "#/ships", None, {}))
        self.assertEqual(b.eval("document.querySelector('.nav__a.is-on').getAttribute('data-route')"), "ships")
        self.go("#/ships?cat=c1&stats.speed=1,2&q=haul%20er&sort=name-&yours=owned")
        e = b.eval(LAST_SHOW)
        want = {"cat": "c1", "stats.speed": "1,2", "q": "haul er", "sort": "name-", "yours": "owned"}
        self.assertEqual(e[7], want)
        self.assertEqual(json.loads(b.eval("localStorage.getItem('scg.filters.ships')")), want)
        self.go("#/ships/ship:exmp_hauler")
        e = b.eval(LAST_SHOW)
        self.assertEqual((e[1], e[4], e[5], e[6]), ("ships", "ship:exmp_hauler", "ships", "Example Hauler"))
        self.go("#/ship-items/ship_item:exmp_hauler_paint_red")       # the second table that holds the kind
        e = b.eval(LAST_SHOW)
        self.assertEqual((e[1], e[4], e[5], e[6]), ("ship-items", "ship_item:exmp_hauler_paint_red", "ship_specs",
                                                    "Hauler Red Paint"))
        self.go("#/go/ship:exmp_hauler", 0.5)
        self.assertEqual(b.eval("location.hash"), "#/ships/ship:exmp_hauler")
        self.assertEqual(b.eval(LAST_SHOW)[4], "ship:exmp_hauler")
        self.go("#/search?q=example&in=ships", 0.5)
        self.assertEqual(b.eval("SCG.shownSection()"), "search")
        hrefs = b.eval("[].map.call(document.querySelectorAll('.searchsec .hit'),function(a){return a.getAttribute('href');})")
        self.assertTrue(hrefs)
        self.assertEqual([h for h in hrefs if not re.match(r"#/go/(ship|maker):", h)], [])
        self.assertIn("in Ships", b.eval("document.querySelector('.searchsec .sh__where').textContent"))
        for route, words in [("#/zzz", "#/zzz"), ("#/ships/ship:no_such_ship", "ship:no_such_ship"),
                             ("#/ores/ship:exmp_hauler", "ship:exmp_hauler"), ("#/ships/ship:", "ship:"),
                             ("#/go/nokind:x", "nokind:x")]:
            self.go(route, 0.4)
            with self.subTest(route=route):
                self.assertEqual(self.state(), "nothere")
                self.assertIn(words, b.eval("document.querySelector('main.state').textContent"))
                self.assertTrue(b.eval("document.querySelector('.rename') === null || document.querySelector('.rename').hidden"))
        self.go("#/go/ship:hauler_x", 0.5)
        self.assertEqual(self.state(), "nothere")
        near = b.eval("[].map.call(document.querySelectorAll('.nearest li a'),function(a){return a.textContent;})")
        self.assertIn("Example Hauler", near)
        self.assertLessEqual(len(near), 5)

    def test_ra4_a_renamed_record_shows_its_new_address(self):
        b = self.browser("#/now")
        b.wait("SCG.search.loaded()")
        self.go("#/go/bp:old_record_id", 0.6)
        self.assertEqual(b.eval("location.hash"), "#/blueprints/bp:old_record_id")
        self.assertEqual(self.state(), "nothere")
        b.wait("document.querySelector('.rename') && !document.querySelector('.rename').hidden", 5)
        ren = b.eval("[document.querySelector('.rename').textContent, document.querySelector('.rename a').getAttribute('href')]")
        self.assertIn("Renamed at game 0.0.1.1", ren[0])
        self.assertIn("bp:old_record_id is now Example Rifle", ren[0])
        self.assertEqual(ren[1], "#/go/bp:bp_craft_exmp_rifle_01")
        b.click(".rename a")
        b.settle(0.5)
        self.assertEqual(b.eval("location.hash"), "#/blueprints/bp:bp_craft_exmp_rifle_01")
        self.works("blueprints")
        # Opened straight there, with the search index held back 1.5 s (the start loads it one animation frame
        # after the first paint): the rename shows the bare address first, then the name once the index is in.
        ident = b.on_new_document("window.requestAnimationFrame = function (cb) { return setTimeout(cb, 1500); };")
        try:
            b.open("#/go/bp:old_record_id")
        finally:
            b.forget(ident)
        self.assertTrue(b.wait("!!document.querySelector('.rename a')", 5))
        self.assertEqual(b.eval("[SCG.search.loaded(), document.querySelector('.rename a').textContent]"),
                         [False, "bp:bp_craft_exmp_rifle_01"])
        self.assertTrue(b.wait("SCG.search.loaded() && document.querySelector('.rename a').textContent === 'Example Rifle'", 5),
                        b.eval("document.querySelector('main.state').textContent"))


class States(unittest.TestCase):
    """Every whole-app state of rule 7, each made by mutating a fresh copy of the fixture's tree, with its band's
    words, the band order (gravest first), the rail's signs, and R-A1's measures on every state screen."""

    @classmethod
    def setUpClass(cls):
        why = browser_skip()
        if why:
            raise unittest.SkipTest(why)
        cls.tmp = Path(tempfile.mkdtemp(prefix="scg-st-"))
        cls.pristine = cls.tmp / "pristine"
        G.fixture_tree(cls.pristine)
        cls.n = 0
        cls.b = None

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "b", None):
            cls.b.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def tree(self):
        self.__class__.n += 1
        t = self.tmp / ("t%d" % self.n)
        shutil.copytree(self.pristine, t)
        return t

    def open(self, tree, route="#/now", ready=True):
        page = tree / "guide" / "app" / "index.html"
        if self.__class__.b is None:
            self.__class__.b = G.Browser(page, G.SIZES["L"], route)
        else:
            self.b.set_size(*G.SIZES["L"])
            self.b.open(route, ready=ready, page=page)
        self.b.settle(0.3)
        return self.b

    def state(self):
        return self.b.eval("(function(){var s=document.querySelector('main.state');return s.hidden?null:s.getAttribute('data-state');})()")

    def band(self):
        return self.b.eval("(function(){var b=document.querySelector('.band');return b.hidden?null:[b.getAttribute('data-band'),b.textContent,b.className];})()")

    def works(self, section):
        """The section shows: its view (a built section; the state box hidden) or its "not built yet" box."""
        self.assertIn(self.state(), (None, "unbuilt"))
        self.assertEqual(self.b.eval("SCG.shownSection()"), section)

    def text(self, sel="main.state"):
        return self.b.eval("(function(){var e=document.querySelector(%s);return e?e.textContent:null;})()" % json.dumps(sel))

    def measures(self, label):
        for name, size in G.SIZES.items():
            self.b.set_size(*size)
            self.b.settle(0.25)
            m = G.measure(self.b)
            with self.subTest(state=label, size=name):
                self.assertFalse(m["docScrolls"], m)
                self.assertGreaterEqual(m["minFont"], 18, m)
                self.assertEqual(m["past"], [], m)
                self.assertEqual(m["clipped"], [], m)
        self.b.set_size(*G.SIZES["L"])
        self.b.settle(0.1)

    def test_first_run(self):
        t = self.tree()
        (G.data_dir(t) / "manifest.js").unlink()
        self.open(t)
        self.assertEqual(self.state(), "firstrun")
        self.assertIsNone(self.band())
        self.assertIn("python tools/guide.py build", self.text())
        self.assertEqual(self.b.eval("document.querySelectorAll('.nav__a').length"), 16)
        self.assertEqual(self.b.eval("[].map.call(document.querySelectorAll('.build > span'),function(s){return s.textContent;})"),
                         ["Game", "?", "·", "Your record", "?"])
        self.measures("firstrun")

    def test_loading(self):
        t = self.tree()
        self.open(t)
        ident = self.b.on_new_document(
            "document.addEventListener('DOMContentLoaded',function(){var s=document.querySelector('main.state'),"
            "b=document.querySelector('.band');window.__first=[s.getAttribute('data-state'),s.hidden,b.hidden,"
            "s.textContent,document.querySelector('.build').textContent];});")
        try:
            self.b.open("#/now", page=t / "guide" / "app" / "index.html")
        finally:
            self.b.forget(ident)
        first = self.b.eval("window.__first")
        self.assertEqual(first[:3], ["loading", False, True])
        self.assertIn("Loading SC Guide", first[3])
        self.works("now")                       # and then the route, once read
        t2 = self.tree()
        (G.data_dir(t2) / "manifest.js").unlink()
        self.open(t2)
        self.b.eval("SCG.frame.setPhase('loading')")                    # the loading screen held, for its measures
        self.assertEqual(self.state(), "loading")
        self.measures("loading")

    def test_cannot_read_the_manifest(self):
        t = self.tree()
        (G.data_dir(t) / "manifest.js").unlink()
        G.write_status(t, manifest="read")
        self.open(t)
        self.assertEqual(self.state(), "cannotread")
        b = self.band()
        self.assertEqual(b[0], "cannot")
        self.assertIn("band--bad", b[2])
        self.assertIn("guide/data/app/live/manifest.js", b[1])
        self.assertIn("guide/data/app/live/manifest.js", self.text())
        self.measures("cannotread")
        shutil.copy(G.data_dir(self.pristine) / "manifest.js", G.data_dir(t) / "manifest.js")   # R-A8: back
        self.b.eval("SCG.refresh().then(function(){return 1;})")
        self.b.settle(0.4)
        self.assertIsNone(self.b.eval("SCG.fault"))
        self.works("now")
        self.assertIsNone(self.band())

    def faulted(self):
        return self.b.eval("(function(){var o={};Object.keys(SCG.faults).forEach(function(f){o[f]=SCG.faults[f].owners;});return o;})()")

    def test_cannot_read_a_file_the_manifest_names(self):
        """The lead's ruling on review T898 F1/F2: user.js missing faults the You sections only, its box shows there,
        the Knowledge sections work, and the file read again at a refresh (the same hash) clears it."""
        t = self.tree()
        keep = (G.data_dir(t) / "user.js").read_bytes()
        (G.data_dir(t) / "user.js").unlink()
        self.open(t)
        self.assertIsNone(self.b.eval("SCG.fault"))
        self.assertEqual(self.faulted(), {"user.js": ["You"]})
        self.assertEqual(self.state(), "cannotfile")
        self.assertEqual(self.b.eval("document.querySelector('main.state').getAttribute('data-file')"), "user.js")
        self.assertIn("guide/data/app/live/user.js", self.text())
        self.assertEqual(self.band()[0], "cannot")
        self.assertIn("guide/data/app/live/user.js", self.band()[1])
        self.assertIn("Your record cannot be shown until it can; every other section works.", self.band()[1])
        self.assertTrue(self.b.eval("!!document.querySelector('.nav__a.is-on[data-route=\"now\"]')"))
        self.measures("cannotfile")
        for r in ("#/ships", "#/search?q=a", "#/about"):
            self.b.eval("SCG.go(%s)" % json.dumps(r))
            self.b.settle(0.3)
            self.works(r[2:].split("?")[0])
        self.b.eval("SCG.go('#/plans')")
        self.b.settle(0.3)
        self.assertEqual(self.state(), "cannotfile")
        (G.data_dir(t) / "user.js").write_bytes(keep)                    # back, the same hash
        self.b.eval("SCG.refresh().then(function(){return 1;})")
        self.b.settle(0.4)
        self.assertEqual(self.faulted(), {})
        self.works("plans")
        self.assertIsNotNone(self.b.eval("SCG.user()"))
        self.assertIsNone(self.band())

    def test_a_named_file_not_yet_written_faults_its_section_and_recovers(self):
        """Review T898 probe p5 a/b: the manifest names a rows file not on disk yet; the record route shows Ships'
        box (the rest works); once the file is written with its hash, the next refresh shows the record. Then a
        manifest that no longer names a faulted file clears it."""
        t = self.tree()
        d = G.data_dir(t)
        self.open(t)
        self.b.eval("SCG.refreshEvery(600000)")

        def man(m):
            m["tables"]["ships"]["rows"] = "ships2.rows.js"
            m["files"]["ships2.rows.js"] = "sha256:00"
        G.mutate(t, "manifest.js", man)
        self.b.eval("SCG.refresh().then(function(){return 1;})")
        self.b.eval("SCG.go('#/ships/ship:exmp_hauler')")
        self.b.settle(0.6)
        self.assertIsNone(self.b.eval("SCG.fault"))
        self.assertEqual(self.faulted(), {"ships2.rows.js": ["ships"]})
        self.assertEqual(self.b.eval("location.hash"), "#/ships/ship:exmp_hauler")
        self.assertEqual(self.b.eval("SCG.shownSection()"), "ships")
        self.assertEqual(self.state(), "cannotfile")
        self.assertIn("guide/data/app/live/ships2.rows.js", self.text())
        self.assertTrue(self.b.eval("!!document.querySelector('.nav__a.is-on[data-route=\"ships\"]')"))
        self.assertEqual(self.b.eval("[].filter.call(document.querySelectorAll('main.main'),function(h){return !h.hidden;}).length"), 0)
        self.b.eval("SCG.go('#/now')")
        self.b.settle(0.3)
        self.works("now")
        self.b.eval("SCG.go('#/ships/ship:exmp_hauler')")
        self.b.settle(0.3)
        self.assertEqual(self.state(), "cannotfile")
        self.b.clear_events()
        v = G.read_file(d / "ships.rows.js")
        G.put_file(t, "ships2.rows.js", v)                              # written, its hash in the manifest
        self.b.eval("SCG.refresh().then(function(){return 1;})")
        self.b.settle(0.5)
        self.assertEqual(self.faulted(), {})
        self.works("ships")
        self.assertEqual(self.b.eval("location.hash"), "#/ships/ship:exmp_hauler")
        self.assertEqual(len([u for u in self.b.requests() if u.endswith("/ships2.rows.js")]), 1)
        self.assertIsNone(self.band())
        # a fault whose file the next manifest no longer names is cleared, with no request for it
        G.mutate(t, "manifest.js", lambda m: (m["tables"]["ships"].update(rows="ships3.rows.js"),
                                              m["files"].__setitem__("ships3.rows.js", "sha256:00")) and None)
        self.b.eval("SCG.refresh().then(function(){return 1;})")
        self.b.eval("SCG.go('#/ships')")
        self.b.settle(0.4)
        self.assertEqual(self.faulted(), {"ships3.rows.js": ["ships"]})
        self.assertEqual(self.state(), "cannotfile")
        self.b.clear_events()
        G.mutate(t, "manifest.js", lambda m: (m["tables"]["ships"].update(rows="ships.rows.js"),
                                              m["files"].pop("ships3.rows.js")) and None)
        self.b.eval("SCG.refresh().then(function(){return 1;})")
        self.b.settle(0.4)
        self.assertEqual(self.faulted(), {})
        self.works("ships")
        self.assertEqual([u for u in self.b.requests() if "ships3" in u], [])

    def test_a_refused_name_faults_its_section(self):
        """Review T898 F3 (probe p8): a table's rows and a part of search.files that are no key of manifest.files are
        refused with no request, and fault the Ships and Search sections (their boxes), not the window; the manifest
        put right, the next refresh shows them."""
        t = self.tree()
        G.mutate(t, "manifest.js", lambda m: m["search"]["files"].append("nope.search.js"))
        self.open(t)
        self.b.eval("SCG.refreshEvery(600000)")
        self.b.settle(0.3)
        self.assertEqual(self.faulted(), {"nope.search.js": ["search"]})
        self.works("now")
        self.b.eval("SCG.go('#/search?q=a')")
        self.b.settle(0.3)
        self.assertEqual(self.state(), "cannotfile")
        self.b.eval("SCG.search.show('a')")
        self.assertIn("The names cannot be read", self.text(".sres"))
        self.b.eval("SCG.search.close()")
        G.mutate(t, "manifest.js", lambda m: m["tables"]["ships"].update(rows="../../x.js"))
        self.b.eval("SCG.refresh().then(function(){return 1;})")
        self.b.eval("SCG.go('#/now')")
        self.b.settle(0.3)
        self.b.clear_events()
        self.b.eval("SCG.go('#/ships/ship:exmp_hauler')")
        self.b.settle(0.5)
        self.assertEqual(self.b.eval("location.hash"), "#/ships/ship:exmp_hauler")
        self.assertEqual(self.b.eval("SCG.shownSection()"), "ships")
        self.assertEqual(self.state(), "cannotfile")
        self.assertEqual(self.b.eval("document.querySelector('main.state').getAttribute('data-file')"), "../../x.js")
        self.assertTrue(self.b.eval("!!document.querySelector('.nav__a.is-on[data-route=\"ships\"]')"))
        self.assertIsNone(self.b.eval("SCG.fault"))
        self.assertEqual([u for u in self.b.requests() if "x.js" in u], [])
        shutil.copy(G.data_dir(self.pristine) / "manifest.js", G.data_dir(t) / "manifest.js")
        self.b.eval("SCG.refresh().then(function(){return 1;})")
        self.b.settle(0.5)
        self.assertEqual(self.faulted(), {})
        self.works("ships")
        self.assertTrue(self.b.eval("SCG.search.loaded()"))
        self.b.eval("SCG.go('#/search?q=a')")
        self.b.settle(0.3)
        self.works("search")

    def test_record_fault(self):
        t = self.tree()
        G.mutate(t, "build-status.js", lambda v: (v or {}).update(ok=False, fault="plans/p1.json: a link to no record") or v)
        self.open(t)
        b = self.band()
        self.assertEqual(b[0], "fault")
        self.assertIn("band--bad", b[2])
        self.assertIn("plans/p1.json: a link to no record", b[1])
        self.assertIn("Showing the last good record, written ", b[1])
        self.assertNotIn("written ?", b[1])
        self.works("now")                       # the app still works
        self.measures("fault")

    def test_game_newer(self):
        t = self.tree()
        G.write_status(t, version="9.9.9.9")
        self.open(t)
        b = self.band()
        self.assertEqual(b[0], "newer")
        for w in ("9.9.9.9", "0.0.1.1", "Setup, Repair (Start menu, SC MOZA", "python tools/guide.py patch"):
            self.assertIn(w, b[1])
        self.measures("newer")
        G.write_status(t, version="0.0.0.1")                            # an older game is no band
        self.open(t)
        self.assertIsNone(self.band())

    def test_a_table_missing(self):
        """Reputation's one table missing: the band, the rail's sign and the section's box with the command.
        Then Ships' table too: Ships keeps two other tables (its makers), so it still works, with its sign."""
        t = self.tree()
        G.mutate(t, "manifest.js", lambda m: m["tables"]["reputation"].update(missing=True))
        self.open(t, "#/reputation")
        b = self.band()
        self.assertEqual(b[0], "missing")
        self.assertIn("The Organizations, ladders and factions table was not built", b[1])
        self.assertEqual(self.state(), "missing")
        self.assertIn("python tools/guide.py patch", self.text())
        self.assertTrue(self.b.eval("!!document.querySelector('.nav__a[data-route=\"reputation\"] .sign.sign--gone')"))
        self.assertEqual(self.b.eval("document.querySelectorAll('.nav .sign').length"), 1)
        self.assertNotEqual(self.b.eval("getComputedStyle(document.querySelector('.nav .sign span')).display"), "none")
        self.measures("missing")
        self.b.set_size(*G.SIZES["P"])
        self.b.settle(0.2)
        self.assertEqual(self.b.eval("getComputedStyle(document.querySelector('.nav .sign span')).display"), "none")
        self.b.set_size(*G.SIZES["L"])
        G.mutate(t, "manifest.js", lambda m: m["tables"]["ships"].update(missing=True))
        self.b.eval("SCG.refresh().then(function(){return 1;})")
        self.b.eval("SCG.go('#/ships')")
        self.b.settle(0.3)
        b = self.band()
        self.assertEqual(b[0], "missing")
        self.assertIn("The tables Organizations, ladders and factions, Ships and vehicles were not built", b[1])
        self.works("ships")                       # Ships still works on its other tables
        self.assertTrue(self.b.eval("!!document.querySelector('.nav__a[data-route=\"ships\"] .sign.sign--gone')"))
        self.b.eval("SCG.go('#/ship-items')")
        self.b.settle(0.3)
        self.works("ship-items")                       # every other section works

    def test_a_table_from_another_build(self):
        t = self.tree()
        G.mutate(t, "manifest.js", lambda m: m["tables"]["ores"]["build"].update(version="0.0.1.0"))
        self.open(t, "#/ores")
        b = self.band()
        self.assertEqual(b[0], "other")
        self.assertIn("Ores is from game 0.0.1.0", b[1])
        self.assertTrue(self.b.eval("!!document.querySelector('.nav__a[data-route=\"ores\"] .sign:not(.sign--gone)')"))
        self.works("ores")
        self.measures("other")

    def test_one_band_at_a_time_gravest_first(self):
        t = self.tree()
        G.mutate(t, "manifest.js", lambda m: (m["tables"]["ores"]["build"].update(version="0.0.1.0"),
                                              m["tables"]["ships"].update(missing=True)) and None)
        G.write_status(t, version="9.9.9.9")
        G.mutate(t, "build-status.js", lambda v: (v or {}).update(ok=False, fault="x") or v)
        self.open(t)
        b = self.b
        order = [self.band()[0]]
        b.eval("SCG.band.set('ptu', {grade: SCG.band.GRADES.ptu, kind: 'warn', key: 'PTU', nodes: ['PTU build: provisional']})")
        order.append(self.band()[0])
        G.mutate(t, "build-status.js", lambda v: v.update(ok=True, fault=None) or v)
        b.eval("SCG.refresh().then(function(){return 1;})")
        order.append(self.band()[0])
        b.eval("SCG.band.clear('ptu')")
        order.append(self.band()[0])
        G.write_status(t, version="0.0.1.1")
        b.eval("SCG.refresh().then(function(){return 1;})")
        order.append(self.band()[0])
        G.mutate(t, "manifest.js", lambda m: m["tables"]["ships"].pop("missing") and None)
        b.eval("SCG.refresh().then(function(){return 1;})")
        order.append(self.band()[0])
        G.mutate(t, "manifest.js", lambda m: m["tables"]["ores"]["build"].update(version="0.0.1.1"))
        b.eval("SCG.refresh().then(function(){return 1;})")
        order.append(self.band())
        b.eval("SCG.band.set('ptu', {grade: 3, kind: 'warn', key: 'PTU', nodes: ['x']}); SCG.cannotRead('zz.js')")
        order.append(self.band()[0])
        self.assertEqual(order, ["fault", "fault", "ptu", "newer", "missing", "other", None, "cannot"])
        self.assertEqual(self.state(), "cannotfile")                   # a file's fault: the section shown (T900)
        b.eval("SCG.cannotReadAll('manifest.js')")
        self.assertEqual(self.state(), "cannotread")

    def test_ptu_channel(self):
        t = self.tree()
        shutil.copytree(G.data_dir(t), G.data_dir(t, "ptu"))
        self.open(t)
        self.assertEqual(self.b.eval("SCG.channels"), ["live", "ptu"])
        self.assertIsNotNone(self.b.eval("SCG.user()"))
        self.b.eval("SCG.setChannel('ptu')")
        self.b.wait("SCG.frame.phase() === 'ready' && document.documentElement.getAttribute('data-channel') === 'ptu'", 5)
        self.b.settle(0.3)
        self.assertEqual(self.b.eval("document.querySelector('.build .chip').textContent"), "PTU")
        self.assertIsNone(self.b.eval("SCG.user()"))
        self.assertIsNone(self.b.eval("SCG.overlay('ship:exmp_hauler')"))
        self.assertIn("PTU build 0.0.1.1", self.b.eval("SCG.pane({cap: 'x'}).el.textContent"))


class Lists(Base):
    """R-A5 (a 5,000-row list holds at most 150 rows) and R-A11 (a keystroke under 50 ms by Event Timing, search
    over 40,000 synthetic names under 100 ms, the first usable view under 1.5 s)."""

    def test_lists_add_no_resize_listener_per_list(self):
        """Review T898 F4 (probe p6): 30 reshows of a windowed Search list add no window resize listener, the
        lists gone are let go, and a resize still redraws the list shown."""
        b = self.browser("")
        ident = b.on_new_document("""(function(){var add=window.addEventListener; window.__resize=0;
          window.addEventListener=function(t){ if(t==='resize') window.__resize++; return add.apply(this, arguments); };})();""")
        try:
            b.open("#/now")
        finally:
            b.forget(ident)
        b.wait("SCG.search.loaded()")
        b.eval("SCG.refreshEvery(600000); SCG.go('#/search?q=e&in=ships')")
        b.settle(0.4)
        n0 = b.eval("window.__resize")
        for _ in range(30):
            b.eval("SCG.reshow()")
            b.settle(0.03)
        b.settle(0.2)
        self.assertEqual(b.eval("window.__resize"), n0)
        self.assertGreater(b.eval("document.querySelectorAll('.searchsec .rows .hit').length"), 0)
        b.set_size(*G.SIZES["P"])
        b.settle(0.3)
        self.assertLessEqual(b.eval("SCG.list._live()"), 2)
        self.assertGreater(b.eval("document.querySelectorAll('.searchsec .rows .hit').length"), 0)
        b.set_size(*self.size)
        b.settle(0.2)

    def test_ra5_a_5000_row_list_holds_at_most_150_rows(self):
        b = self.browser("#/now")
        b.eval(LIST_SECTION_JS % (json.dumps("gear"), 5000, json.dumps("with a long name " * 20)))
        for name in ("L", "P"):
            b.set_size(*G.SIZES[name])
            self.go("#/gear", 0.4)
            h = 40 if name == "L" else 66
            for top in (0, 100000, 10 ** 7):
                b.eval("__lst.rowsEl.scrollTop = %d" % top)
                b.settle(0.2)
                got = b.eval("""(function(){var rs=document.querySelectorAll('.rows__in > .row');
                  var hs={}, cells={}, wrap=0, last=-1;
                  [].forEach.call(rs,function(r){hs[r.getBoundingClientRect().height]=1;
                    cells[r.querySelectorAll('.row__name').length+'/'+r.querySelectorAll('.row__vals > span').length]=1;
                    if (r.scrollHeight > r.clientHeight + 1) wrap++;
                    var y=parseFloat(r.style.transform.replace('translateY(',''));if(y>last)last=y;});
                  return {n: rs.length, h: Object.keys(hs), cells: Object.keys(cells), wrap: wrap, last: last,
                          inner: document.querySelector('.rows__in').getBoundingClientRect().height,
                          top: __lst.rowsEl.scrollTop, view: __lst.rowsEl.clientHeight};})()""")
                with self.subTest(size=name, top=top, got=got):
                    self.assertGreater(got["n"], 0)
                    self.assertLessEqual(got["n"], 150)
                    self.assertEqual(got["h"], [str(h)])
                    self.assertEqual(got["cells"], ["1/2"])
                    self.assertEqual(got["wrap"], 0)
                    self.assertEqual(got["inner"], 5000 * h)
                    self.assertLess(got["view"], 5000 * h)
                    if top == 10 ** 7:
                        self.assertEqual(got["last"], 4999 * h)
            m = G.measure(b)
            self.assertEqual((m["docScrolls"], m["past"], m["clipped"]), (False, [], []), m)
        b.set_size(*G.SIZES["L"])
        tiny = b.eval("""(function(){var rows=[];for(var i=0;i<5000;i++)rows.push(['r'+i,'v']);
          var l=SCG.list({rows: rows, rowHeight: 2}); l.rowsEl.style.height='1000px'; document.body.appendChild(l.el);
          l.redraw(); var n=l.rowsEl.querySelectorAll('.row').length; l.rowsEl.scrollTop=5000; l.redraw();
          var m=l.rowsEl.querySelectorAll('.row').length; l.el.remove(); return [n, m];})()""")
        self.assertEqual(tiny, [150, 150])                  # 500 rows would show at 2 px: the cap holds
        b.eval("__lst.rowsEl.scrollTop = 0; __lst.rowsEl.focus()")
        for _ in range(3):
            b.key("ArrowDown", vk=40)
        b.key("Enter", vk=13, text="\r")
        b.settle(0.2)
        self.assertEqual(b.eval("__opened"), [2])

    def test_ra11_first_usable_view_under_1500_ms(self):
        b = self.browser("#/now")
        ident = b.on_new_document(
            "(function f(){if(window.SCG&&SCG.frame&&SCG.frame.phase&&SCG.frame.phase()==='ready'&&"
            "document.querySelector('.nav__a')&&(SCG.shownSection()||!document.querySelector('main.state').hidden)){window.__ready=performance.now();}"
            "else requestAnimationFrame(f);})();")
        try:
            times = []
            for _ in range(3):
                b.open("#/now")
                b.wait("window.__ready", 10)
                times.append(b.eval("Math.round(window.__ready)"))
        finally:
            b.forget(ident)
        print("\n  first usable view (headless, no window creation), ms:", times)
        self.assertLess(max(times), 1500, times)

    def test_ra11_search_over_40000_names_and_a_keystroke(self):
        b = self.browser("#/now")
        b.wait("SCG.search.loaded()")
        out = b.eval("""(function(){
          var syl=['ra','to','vex','an','kor','li','mu','sel','dor','fa','qu','ni','bel','tar','os','win'];
          var ix={kind:[],id:[],name:[],words:[]};
          for (var i=0;i<40000;i++){var n='',k=i;for(var j=0;j<3;j++){n+=syl[k%16];k=Math.floor(k/16)+i%7;}
            ix.kind.push(i%3?'ship_item':'gear'); ix.id.push('n_'+i); ix.name.push(n.charAt(0).toUpperCase()+n.slice(1)+' Mk '+(i%40));
            ix.words.push(i%5?'':'words of record '+i);}
          SCG.search.setIndex(ix);
          var r={};
          ['ra','vexkor','mk 3','zzqx','record 39'].forEach(function(q){
            var t=[];for(var k=0;k<3;k++){var t0=performance.now();SCG.search.show(q);t.push(performance.now()-t0);}
            r[q]=[Math.round(Math.max.apply(null,t)*10)/10, SCG.search.run(q).length];});
          SCG.search.close();
          return r;})()""")
        print("\n  search over 40,000 names, worst of 3 (ms, hits):", out)
        for q, (ms, n) in out.items():
            self.assertLess(ms, 100, (q, ms))
        self.assertGreater(out["ra"][1], 200)
        b.eval("""window.__ev=[]; window.__evOK=PerformanceObserver.supportedEntryTypes.indexOf('event')>=0;
                  new PerformanceObserver(function(l){l.getEntries().forEach(function(e){__ev.push([e.name,e.duration]);});})
                    .observe({type:'event', durationThreshold:16, buffered:false}); true""")
        self.assertTrue(b.eval("window.__evOK"))
        b.eval("SCG.search.focus()")
        for ch in "vexk":
            b.key(ch, code="Key" + ch.upper(), vk=ord(ch.upper()), text=ch)
            b.settle(0.15)
        b.settle(0.5)
        ev = b.eval("__ev")
        self.assertTrue(b.eval("!document.querySelector('.sres').hidden"))
        self.assertIn("Vexk", b.eval("document.querySelector('.sres').textContent"))
        worst = max([d for n, d in ev] or [0])
        print("  keystroke Event Timing entries over 16 ms:", ev, "worst", worst)
        self.assertLess(worst, 50, ev)


class Refresh(Base):
    """R-A8: the refresh on the timer (a 2 s seam) and on focus, with route, filters and scroll kept; a file
    whose hash changed read again; a status route taken once."""

    def test_ra8_a_change_shows_with_route_filters_and_scroll_kept(self):
        b = self.browser("#/now")                     # S2's real Ships module mounts at #/ships: the stand-in first
        b.eval(LIST_SECTION_JS % (json.dumps("ships"), 3000, json.dumps("")))
        b.eval("""(function(){var mod=SCG._modules.ships, show=mod.show; window.__shows=[]; window.__rowsN=[];
          mod.show=function(st, route){show(st, route); __shows.push([st, route.hash, route.query]);
            SCG.load(SCG.manifest.tables.ships.rows).then(function(v){__rowsN.push(v.rows.length);});};})()""")
        self.go("#/ships?cat=c1&q=haul", 0.3)
        b.eval("__lst.rowsEl.scrollTop = 4000")
        b.settle(0.2)
        before = [b.eval("document.querySelector('.build').textContent"), b.eval("__rowsN.slice()"),
                  b.eval("__shows.length")]
        b.eval("SCG.refreshEvery(2000)")
        b.settle(2.6)                                                   # a tick with nothing changed: no new show
        self.assertEqual(b.eval("__shows.length"), before[2])
        b.clear_events()
        new = "2027-02-03T10:00:00-08:00"
        G.mutate(self.tmp, "user.js", lambda u: u.update(_t890=1) or u)
        G.mutate(self.tmp, "ships.rows.js", lambda v: v["rows"].append(["ship", "exmp_new", "Example New"] + v["rows"][0][3:]) or v)
        G.mutate(self.tmp, "manifest.js", lambda m: m["user"].update(updated=new))
        self.assertTrue(b.wait("SCG.user() && SCG.user()._t890 === 1 && __rowsN.length > %d" % len(before[1]), 8))
        b.settle(0.3)
        self.assertNotEqual(b.eval("document.querySelector('.build').textContent"), before[0])
        self.assertEqual(b.eval("location.hash"), "#/ships?cat=c1&q=haul")
        last = b.eval("__shows[__shows.length-1]")
        self.assertEqual(last[1:], ["#/ships?cat=c1&q=haul", {"cat": "c1", "q": "haul"}])
        self.assertEqual(last[0]["scroll"], 4000)
        self.assertEqual(b.eval("__lst.rowsEl.scrollTop"), 4000)
        self.assertEqual(b.eval("__rowsN[__rowsN.length-1]"), before[1][-1] + 1)
        self.assertEqual(len([u for u in b.requests() if u.endswith("/ships.rows.js")]), 1)   # once per new hash
        b.eval("SCG.refreshEvery(600000)")

    def test_ra8_on_focus_and_the_search_box_takes_the_focus(self):
        b = self.browser("#/now")
        b.eval("SCG.refreshEvery(600000); document.activeElement && document.activeElement.blur()")
        G.mutate(self.tmp, "user.js", lambda u: u.update(_focus=2) or u)
        G.mutate(self.tmp, "manifest.js", lambda m: m["user"].update(updated="2027-02-04T10:00:00-08:00"))
        b.eval("window.dispatchEvent(new Event('focus'))")
        self.assertTrue(b.wait("SCG.user() && SCG.user()._focus === 2", 5))
        self.assertTrue(b.eval("SCG.FOCUS_SEARCH_ON_RETURN === true && document.activeElement === document.querySelector('.search__in')"))

    def test_ra8_a_status_route_is_taken_once(self):
        st = self.tmp / "guide" / "data" / "status.js"
        if st.exists():
            st.unlink()
        b = self.browser("#/now")
        b.eval("SCG.refreshEvery(700)")
        G.write_status(self.tmp, route="#/plans", written="2027-01-10T09:00:01-08:00")
        self.assertTrue(b.wait("location.hash === '#/plans'", 5))
        self.go("#/notes", 0.2)
        b.settle(1.8)
        self.assertEqual(b.eval("location.hash"), "#/notes")             # taken once
        G.write_status(self.tmp, route="#/journal", written="2027-01-10T09:00:05-08:00")
        self.assertTrue(b.wait("location.hash === '#/journal'", 5))
        G.write_status(self.tmp, route="#/about", written="2027-01-10T09:00:03-08:00")
        b.settle(1.8)
        self.assertEqual(b.eval("location.hash"), "#/journal")           # an older status is not taken
        b.eval("SCG.refreshEvery(600000)")
        st.unlink()

    def test_on_manifest_runs_before_the_first_route_and_at_each_new_manifest(self):
        """SCG.onManifest (for S2, T896): registered by a stage file before the start, it runs once the manifest is
        read and before the router's first handle(), then again at a manifest that differs."""
        start = self.tmp / "guide" / "app" / "js" / "core" / "start.js"
        keep = start.read_bytes()
        start.write_bytes(b"SCG.onManifest(function (m) { (window.__onM = window.__onM || []).push([m.sections.length, "
                          b"SCG.route === null, SCG.shownSection ? SCG.shownSection() : 'x', !!m.user]); });\r\n"
                          b"SCG.onManifest(function () { throw new Error('a stage fault'); });\r\n" + keep)
        try:
            b = self.browser("#/ships")
            self.assertEqual(b.eval("__onM"), [[16, True, None, True]])
            b.eval("SCG.refreshEvery(600000)")
            G.mutate(self.tmp, "manifest.js", lambda m: m["user"].update(updated="2027-02-05T10:00:00-08:00"))
            b.eval("SCG.refresh().then(function(){return 1;})")
            self.assertEqual(len(b.eval("__onM")), 2)
            b.eval("SCG.refresh().then(function(){return 1;})")        # the same manifest: no call
            self.assertEqual(len(b.eval("__onM")), 2)
            b.eval("SCG.onManifest(function (m) { window.__late = m.sections.length; })")
            self.assertEqual(b.eval("window.__late"), 16)
        finally:
            start.write_bytes(keep)


if __name__ == "__main__":
    unittest.main()
