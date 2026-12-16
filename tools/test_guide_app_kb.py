"""Tests of SC Guide's Knowledge views (plan T854, stage S2; T896): guide/app/js/kb/{list,record,blocks}.js, on the
fixture's app data and mutated copies of it.

    python -m unittest discover -s tools -p "test_guide_app_kb.py"

Static: R-A14 (no table name or route of the manifest in js/kb/) and S1's forbidden words. The browser classes
start every browser through tools/guide_app_support.py (tools/headless.py) and skip, saying so, while
StarCitizen.exe runs or when no browser is found. Each class builds its own fixture tree in a temporary folder.
  Lists   every Knowledge section and category: the count against the rows file, each facet value narrowing as
          computed here, every column's sort (null last both ways), the text box, the no-match line.
  Big     a rows file grown to 5,000 rows: R-A5 (at most 150 row elements), a keystroke in "Narrow by name" under
          50 ms by Event Timing, the sizes at L4K / L / P (rows 40 / 66 px, rail 280, list 1,240 / 760 beside a
          record, rows wholly in view: the mockup's 46 / 19 / 21, one either way), measure() (no document scroll,
          text 18 px or more, nothing clipped without "..."), R-A2 (filters, scroll and the open record survive a
          switch to another section and Back), the keys.
  Blocks  a record whose page holds every block type of DATA.md section 6 and one unknown type: R-A10 (a name of
          87 characters cut in its row and whole in the record, a link group of 1,190, a tree of 150 nodes, a
          table of 60 rows folded), R-A12, R-A13 (the source line on every record of the fixture, a ref value with
          its mark), R-A6 (a record name, a stat label, a table cell and a category label holding a payload);
          since T911 the tree's head row and type column (a null size or type "?", four cells on one line) and the
          source block's mark (T899's data: every fixture record's mark drawn as the app's marks, user as "you",
          none or another word "?").
The figures measured are printed (KB-MEASURE lines) so a report can quote them.
"""
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from urllib.parse import quote

import guide_app_support as G

KB = G.REPO / "guide" / "app" / "js" / "kb"
FILES = ["list.js", "record.js", "blocks.js"]
FORBIDDEN = ["innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "DOMParser",
             "createContextualFragment", "srcdoc", "fetch(", "XMLHttpRequest", "WebSocket", "EventSource",
             "sendBeacon", "import(", "Worker(", "createElement", "setAttribute", ".textContent", "setTimeout(\""]
PAYLOAD = "<img src=x onerror=window.__x=1>"
LONG = ("Example Industries Sample Power Plant Heavy Duty Edition Mk2 With A Much Longer Tail Xy")  # 87 characters
EXPECT_IN_VIEW = {"L4K": 46, "L": 19, "P": 21}


def strip_comments(js):
    return re.sub(r"/\*.*?\*/", "", re.sub(r"(?m)^\s*//.*$", "", js), flags=re.S)


def enc(s):
    return quote(s, safe="-_.!~*'()")


def pykey(v):
    """The key a facet value has in the app (JS String(v); null is the empty key)."""
    if v is None:
        return ""
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def browser_skip():
    if G.game_running():
        return "StarCitizen.exe is running: browser tests wait until the game is closed"
    if not G.find_browser():
        return "no Edge or Chrome found"
    return None


def knowledge(m):
    return [s["route"] for s in m["sections"] if s.get("group") == "Knowledge"]


class Data:
    """The fixture's app data read here, to compute what each list must show."""

    def __init__(self, live):
        self.live = Path(live)
        self.m = G.read_file(self.live / "manifest.js")
        self.rows = {}

    def table_rows(self, t):
        if t not in self.rows:
            v = G.read_file(self.live / self.m["tables"][t]["rows"])
            idx = {c[0]: i for i, c in enumerate(v["columns"])}
            self.rows[t] = (idx, v["rows"])
        return self.rows[t]

    def cats(self, route):
        return self.m["display"]["sections"][route]["categories"]

    def tables(self, route):
        out = []
        for c in self.cats(route):
            t = c.get("table")
            if t and t not in out and not self.m["tables"].get(t, {}).get("missing"):
                out.append(t)
        return out

    def cat_rows(self, route, cat):
        """[(table, row)] the category lists (All: every row of the section's tables)."""
        out = []
        for c in self.cats(route):
            if c["id"] != cat:
                continue
            ts = [c["table"]] if c.get("table") else self.tables(route)
            for t in ts:
                idx, rows = self.table_rows(t)
                for r in rows:
                    if c.get("table") and r[4 + idx["_cat"]] != cat:
                        continue
                    if "_base" in idx and r[4 + idx["_base"]] is False:
                        continue
                    out.append((t, r))
        return out

    def value(self, t, r, path):
        idx, _ = self.table_rows(t)
        return r[4 + idx[path]] if path in idx else None

    def facets(self, route, cat):
        c = next(x for x in self.cats(route) if x["id"] == cat)
        if c.get("table"):
            return [p for p in self.m["tables"][c["table"]].get("facets", []) if p not in ("_cat", "_base")]
        ts = self.tables(route)
        if not ts:
            return []
        first = self.m["tables"][ts[0]].get("facets", [])
        return [p for p in first if p not in ("_cat", "_base") and all(p in self.m["tables"][t].get("facets", []) for t in ts)]


class Static(unittest.TestCase):
    def test_no_table_name_or_route(self):
        """R-A14: no table name or route of the fixture's manifest is written in js/kb/ (comments left out)."""
        tmp = Path(tempfile.mkdtemp(prefix="scg-kb-st-"))
        try:
            G.fixture_tree(tmp)
            m = G.read_file(G.data_dir(tmp) / "manifest.js")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        words = set(m["tables"]) | {s["route"] for s in m["sections"]}
        cats = {c["id"] for s in m["display"]["sections"].values() for c in s["categories"] if c["id"] != "all"}
        self.assertGreater(len(words), 20)
        for f in FILES:
            code = strip_comments((KB / f).read_text(encoding="utf-8"))
            for w in sorted(words | cats):
                hit = re.search(r"(?<![\w.-])%s(?![\w-])" % re.escape(w), code)
                self.assertIsNone(hit, "%s writes %r" % (f, w))

    def test_r_a14_check_can_fail(self):
        code = strip_comments('var x = "ores"; /* ships */')
        self.assertIsNotNone(re.search(r"(?<![\w.-])ores(?![\w-])", code))
        self.assertIsNone(re.search(r"(?<![\w.-])ships(?![\w-])", code))

    def test_forbidden_words(self):
        for f in FILES:
            code = strip_comments((KB / f).read_text(encoding="utf-8"))
            for w in FORBIDDEN:
                self.assertNotIn(w, code, "%s uses %s" % (f, w))
            self.assertIsNone(re.search(r"\.on[a-z]+\s*=", code), f)
            styles = re.findall(r"\.style\b[^;]*", code)
            self.assertTrue(all("setProperty(\"--cols\"" in s for s in styles), styles)


class Base(unittest.TestCase):
    size = G.SIZES["L"]
    grow = None          # (route, rows): grow the section's first table category to that many rows

    @classmethod
    def setUpClass(cls):
        why = browser_skip()
        if why:
            raise unittest.SkipTest(why)
        cls.tmp = Path(tempfile.mkdtemp(prefix="scg-kb-"))
        cls.page = G.fixture_tree(cls.tmp)
        cls.live = G.data_dir(cls.tmp)
        cls.d = Data(cls.live)
        cls.prepare()
        cls.d = Data(cls.live)
        cls.b = G.Browser(cls.page, size=cls.size)

    @classmethod
    def prepare(cls):
        pass

    @classmethod
    def tearDownClass(cls):
        try:
            cls.b.close()
        finally:
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.b.set_size(*self.size)

    def js(self, expr):
        return self.b.eval(expr)

    def nav(self, h, wait_rows=True):
        """Go to a route inside the open document and wait until its section has drawn it."""
        self.js("location.hash = %s" % json.dumps(h))
        sec = h[2:].split("?")[0].split("/")[0]
        cond = ("(function(){var r=SCG.route;var h=document.querySelector('main.main[data-section=%s]:not([hidden])');"
                "return !!(r && r.hash===%s && h && h.querySelector('.count') && !/^\\u2026/.test(h.querySelector('.count').innerText)"
                " && (!r.record || !!h.querySelector('.recpane[data-address=\"'+r.record+'\"] [data-b=source]')))})()") % (sec, json.dumps(h))
        self.b.wait(cond, 20)
        self.b.settle(0.1)

    def probe(self, route):
        return self.js("(function(){var p=SCG.kb.sections[%s]._probe();return {n:p.rows.length, base:p.base.length,"
                       "names:p.rows.map(function(x){return x.name}), addr:p.rows.map(function(x){return x.a}),"
                       "shown:p.view.shown.map(function(c){return c.path}), yours:p.view.yours}})()" % json.dumps(route))

    def host(self, expr):
        return self.js("(function(){var h=document.querySelector('main.main:not([hidden])');return %s})()" % expr)

    def no_errors(self):
        errs = [e for e in self.b.errors() if "ptu/" not in str(e) and "status.js" not in str(e)]
        self.assertEqual(errs, [], errs)


class Lists(Base):
    def test_every_category_count(self):
        self.b.open("#/" + knowledge(self.d.m)[0])
        seen = 0
        for route in knowledge(self.d.m):
            for c in self.d.cats(route):
                if c.get("heading"):
                    continue
                self.nav("#/%s?cat=%s" % (route, enc(c["id"])))
                want = self.d.cat_rows(route, c["id"])
                p = self.probe(route)
                self.assertEqual(p["n"], len(want), (route, c["id"]))
                self.assertEqual(sorted(p["addr"]), sorted("%s:%s" % (r[0], r[1]) for _, r in want))
                count = self.host("h.querySelector('.count').innerText")
                self.assertTrue(count.startswith("%d of %d " % (len(want), len(want))), count)
                self.assertEqual(self.host("h.querySelectorAll('.rows__in > .row').length"), len(want))
                cells = self.host("Array.from(h.querySelectorAll('.rows__in > .row')).map(function(r){"
                                  "return r.querySelectorAll('.row__name').length + r.querySelectorAll('.row__vals > span').length"
                                  " + r.querySelectorAll('.row__mark').length})")
                heads = self.host("h.querySelectorAll('.lh > span').length")
                self.assertTrue(all(n == heads for n in cells), (route, c["id"], cells, heads))
                seen += 1
        self.assertGreater(seen, 20)
        self.no_errors()

    def test_every_facet_narrows(self):
        self.b.open("#/" + knowledge(self.d.m)[0])
        tried = 0
        for route in knowledge(self.d.m):
            for c in self.d.cats(route):
                if c.get("heading"):
                    continue
                rows = self.d.cat_rows(route, c["id"])
                for p in self.d.facets(route, c["id"]):
                    keys = {}
                    for t, r in rows:
                        v = self.d.value(t, r, p)
                        for e in (v if isinstance(v, list) and v else [None] if isinstance(v, list) else [v]):
                            keys.setdefault(pykey(e), set()).add("%s:%s" % (r[0], r[1]))
                    for k, want in keys.items():
                        self.nav("#/%s?cat=%s&%s=%s" % (route, enc(c["id"]), enc(p), enc(enc(k))))
                        got = self.probe(route)
                        self.assertEqual(sorted(got["addr"]), sorted(want), (route, c["id"], p, k))
                        tried += 1
                    if len(keys) > 1:
                        a, b = sorted(keys)[:2]
                        self.nav("#/%s?cat=%s&%s=%s" % (route, enc(c["id"]), enc(p), enc(enc(a) + "," + enc(b))))
                        self.assertEqual(sorted(self.probe(route)["addr"]), sorted(keys[a] | keys[b]))
                        label = self.host("h.querySelector('.fl.is-set[data-facet]').innerText")
                        self.assertIn("×", label)
        self.assertGreater(tried, 10)

    def test_facet_menu_counts(self):
        route = knowledge(self.d.m)[0]
        for r in knowledge(self.d.m):
            for c in self.d.cats(r):
                if not c.get("heading") and self.d.facets(r, c["id"]):
                    route, cat, p = r, c["id"], self.d.facets(r, c["id"])[0]
                    break
            else:
                continue
            break
        self.b.open("#/%s?cat=%s" % (route, enc(cat)))
        self.b.settle(0.5)
        self.b.click(".fl[data-facet=%s]" % json.dumps(p))
        self.b.settle(0.2)
        got = self.host("Array.from(h.querySelectorAll('.fmenu button')).map(function(b){return [b.getAttribute('data-value'), b.querySelector('.n').innerText]})")
        want = {}
        for t, r in self.d.cat_rows(route, cat):
            v = self.d.value(t, r, p)
            for e in (v if isinstance(v, list) and v else [None] if isinstance(v, list) else [v]):
                want[pykey(e)] = want.get(pykey(e), 0) + 1
        self.assertEqual({k: int(n.replace(",", "")) for k, n in got}, want)
        if "" in want:
            self.assertEqual(got[-1][0], "", "Not known goes last")

    def test_every_sort(self):
        self.b.open("#/" + knowledge(self.d.m)[0])
        tried = 0
        for route in knowledge(self.d.m):
            for c in self.d.cats(route):
                if c.get("heading") or not c.get("table"):
                    continue
                rows = self.d.cat_rows(route, c["id"])
                t = c["table"]
                for col, _ in self.d.m["tables"][t]["columns"]:
                    if col in ("_cat", "_base"):
                        continue
                    for desc in (False, True):
                        self.nav("#/%s?cat=%s&sort=%s" % (route, enc(c["id"]), enc(col + ("-" if desc else ""))))
                        got = self.probe(route)["addr"]
                        vals = {"%s:%s" % (r[0], r[1]): self.d.value(t, r, col) for _, r in rows}
                        seq = [vals[a] for a in got]
                        nn = [v for v in seq if v is not None]
                        self.assertEqual(seq[:len(nn)], nn, "null last: %s %s" % (route, col))

                        def k(v):
                            if isinstance(v, bool):
                                return (0, int(v))
                            if isinstance(v, (int, float)):
                                return (0, v)
                            if isinstance(v, list):
                                return (1, ", ".join(str(x) for x in v if x is not None).lower())
                            return (1, str(v).lower())
                        ks = [k(v) for v in nn]
                        self.assertEqual(ks, sorted(ks, reverse=desc), (route, c["id"], col, desc))
                        tried += 1
        self.assertGreater(tried, 20)

    def test_text_box_and_no_match(self):
        route = knowledge(self.d.m)[0]
        rows = self.d.cat_rows(route, "all")
        name = rows[0][1][2]
        word = name.split()[0].upper()
        self.b.open("#/%s?cat=all" % route)
        self.b.settle(0.5)
        self.js("document.querySelector('main.main:not([hidden]) .fl--txt').focus()")
        self.b.type(word.lower())
        self.b.settle(0.6)
        want = sorted("%s:%s" % (r[0], r[1]) for _, r in rows if word.lower() in r[2].lower())
        self.assertEqual(sorted(self.probe(route)["addr"]), want)
        self.assertIn("q=" + enc(word.lower()), self.js("location.hash"))
        self.assertEqual(self.js("document.activeElement.className"), "fl fl--txt")
        self.nav("#/%s?cat=all&q=%s" % (route, enc("zz no such name")))
        line = self.host("h.querySelector('.rows__end').innerText")
        self.assertIn("“zz no such name”", line)
        self.assertIn("Clear filters", line)
        self.b.click("main.main:not([hidden]) .rows__end button")
        self.b.settle(0.5)
        self.assertEqual(self.probe(route)["n"], len(rows))


class Big(Base):
    """A table's rows grown to 5,000 (its first category, so the section has a rail and tabs)."""

    @classmethod
    def prepare(cls):
        d = Data(cls.live)
        for route in knowledge(d.m):
            cats = [c for c in d.cats(route) if c.get("table")]
            if len(cats) >= 2:
                break
        cls.route, cls.cat = route, cats[0]
        t = cls.cat["table"]
        cls.table = t
        idx, rows = d.table_rows(t)
        cls.orig = ["%s:%s" % (r[0], r[1]) for r in rows if r[4 + idx["_cat"]] == cls.cat["id"]][0]
        base = next(r for r in rows if r[4 + idx["_cat"]] == cls.cat["id"])

        def grow(v):
            out = list(v["rows"])
            have = sum(1 for r in out if r[4 + idx["_cat"]] == cls.cat["id"])
            for i in range(5000 - have):
                r = list(base)
                r[1] = "%s_zz%04d" % (base[1], i)
                r[2] = r[4] = "%s %04d" % (base[2], i)
                out.append(r)
            v["rows"] = out
        G.mutate(cls.tmp, d.m["tables"][t]["rows"], grow)

    def list_route(self):
        return "#/%s?cat=%s" % (self.route, enc(self.cat["id"]))

    def test_r_a5_at_most_150(self):
        self.b.open(self.list_route())
        self.b.settle(0.5)
        self.assertGreaterEqual(self.probe(self.route)["n"], 5000)
        for top in (0, 40000, 120000, 199000):
            self.host("(h.querySelector('.rows').scrollTop=%d, 0)" % top)
            self.b.settle(0.15)
            self.assertLessEqual(self.host("h.querySelectorAll('.rows__in > .row').length"), 150)

    def test_keystroke_under_50ms(self):
        self.b.open(self.list_route())
        self.b.settle(0.5)
        self.js("window.__ev=[];new PerformanceObserver(function(l){l.getEntries().forEach(function(e){"
                "window.__ev.push([e.name,e.duration])})}).observe({type:'event',durationThreshold:16})")
        self.js("document.querySelector('main.main:not([hidden]) .fl--txt').focus()")
        self.b.type("9")
        self.b.settle(0.6)
        ev = self.js("window.__ev")
        worst = max([e[1] for e in ev if e[0] in ("keydown", "keypress", "input", "keyup", "beforeinput")] or [0])
        print("KB-MEASURE keystroke on 5,000 rows: worst event %.1f ms (entries over 16 ms: %d)" % (worst, len(ev)))
        self.assertLess(worst, 50)
        self.assertLess(self.probe(self.route)["n"], 5000)

    def in_view(self):
        return self.host("(function(){var rs=h.querySelector('.rows').getBoundingClientRect(),n=0;"
                         "h.querySelectorAll('.rows__in > .row').forEach(function(r){var b=r.getBoundingClientRect();"
                         "if(b.top>=rs.top-0.5&&b.bottom<=rs.bottom+0.5)n++});return [n, rs.height]})()")

    def test_sizes(self):
        out = {}
        for name in ("L4K", "L", "P"):
            w, hgt = G.SIZES[name]
            self.b.set_size(w, hgt)
            self.b.open(self.list_route())
            self.b.settle(0.8)
            heights = set(self.host("Array.from(h.querySelectorAll('.rows__in > .row')).map(function(r){return r.getBoundingClientRect().height})"))
            self.assertEqual(heights, {66.0 if name == "P" else 40.0}, name)
            n, ph = self.in_view()
            m = G.measure(self.b)
            out[name] = {"in_view": n, "rows_pane_h": ph, "min_font": m["minFont"]}
            self.assertFalse(m["docScrolls"], (name, m["scroll"]))
            self.assertGreaterEqual(m["minFont"], 18, (name, m["minFontAt"]))
            self.assertEqual(m["clipped"], [], name)
            self.assertEqual(m["past"], [], name)
            self.assertLessEqual(abs(n - EXPECT_IN_VIEW[name]), 1, (name, n, ph))
            self.nav("#/%s/%s?cat=%s" % (self.route, self.orig, enc(self.cat["id"])))
            self.b.settle(0.5)
            m = G.measure(self.b)
            self.assertFalse(m["docScrolls"], (name, "record", m["scroll"]))
            self.assertEqual(m["clipped"], [], (name, "record"))
            self.assertGreaterEqual(m["minFont"], 18, (name, "record", m["minFontAt"]))
            wid = self.host("[h.querySelector('.cats').getBoundingClientRect().width, h.querySelector('.listpane').getBoundingClientRect().width,"
                            " h.querySelector('.recpane').getBoundingClientRect().width, getComputedStyle(h.querySelector('.rec__name')).fontSize]")
            out[name].update({"rail_w": wid[0], "list_w": wid[1], "rec_w": wid[2], "rec_name": wid[3]})
            if name == "L4K":
                self.assertEqual(wid[:2], [280, 1240])
                self.assertEqual(wid[3], "44px")
            elif name == "L":
                self.assertEqual(wid[1], 760)
                self.assertEqual(wid[3], "32px")
            else:
                self.assertEqual(wid[1], 0, "portrait: the record replaces the list")
                bar = self.host("h.querySelector('.recbar').innerText")
                self.assertIn(" of ", bar)
        print("KB-MEASURE sizes " + json.dumps(out))

    def test_keys_and_portrait_bar(self):
        self.b.open(self.list_route())
        self.b.settle(0.5)
        self.js("document.querySelector('main.main:not([hidden]) .rows').focus()")
        self.b.key("ArrowDown")
        self.b.key("ArrowDown")
        self.b.key("Enter")
        self.b.settle(0.6)
        addr = self.probe(self.route)["addr"]
        self.assertIn("/" + addr[1] + "?", self.js("location.hash"))
        self.js("document.querySelector('main.main:not([hidden]) .rows').focus()")
        self.b.key("ArrowDown")
        self.b.settle(0.6)
        self.assertIn("/" + addr[2] + "?", self.js("location.hash"), "the record follows after 150 ms")
        self.b.key("Escape")
        self.b.settle(0.4)
        self.assertNotIn(addr[2], self.js("location.hash"))
        self.b.set_size(*G.SIZES["P"])
        self.nav("#/%s/%s?cat=%s" % (self.route, addr[3], enc(self.cat["id"])))
        self.assertEqual(self.host("h.querySelector('.recbar .pos').innerText.replace(/\\s+/g,' ').trim()"), "4 of 5,000")
        self.b.click("main.main:not([hidden]) .recbar button[title=Next]")
        self.b.settle(0.6)
        self.assertIn("/" + addr[4] + "?", self.js("location.hash"))
        self.nav("#/%s/%s?cat=%s&q=%s" % (self.route, addr[4], enc(self.cat["id"]), enc("zz none")))
        self.assertEqual(self.host("[h.querySelector('.recbar .pos').innerText.indexOf(' of '), h.querySelector('.recbar button[title=Next]').disabled]"), [-1, True])
        self.b.click("main.main:not([hidden]) .recbar .back")
        self.b.settle(0.5)
        self.assertEqual(self.host("h.className"), "main kb no-rec")

    def test_r_a2_switch_and_back(self):
        facet = Data(self.live).facets(self.route, self.cat["id"])
        q = "&q=%s" % enc(self.cat_name_word())
        h = "#/%s/%s?cat=%s%s" % (self.route, self.orig, enc(self.cat["id"]), q)
        self.b.open(h)
        self.b.settle(0.8)
        self.host("(h.querySelector('.rows').scrollTop=4000, 0)")
        self.b.settle(0.3)
        top = self.host("h.querySelector('.rows').scrollTop")
        other = [r for r in knowledge(self.d.m) if r != self.route][0]
        self.js("SCG.go(SCG.lastHash(%s))" % json.dumps(other))
        self.b.settle(0.8)
        self.js("SCG.go(SCG.lastHash(%s))" % json.dumps(self.route))
        self.b.settle(0.8)
        self.assertEqual(self.js("location.hash"), h)
        self.assertEqual(self.host("h.querySelector('.rows').scrollTop"), top)
        self.assertEqual(self.host("h.querySelector('.recpane').getAttribute('data-address')"), self.orig)
        self.js("history.back()")
        self.b.settle(0.8)
        self.js("history.back()")
        self.b.settle(0.8)
        self.assertEqual(self.js("location.hash"), h)
        self.assertEqual(self.host("h.querySelector('.rows').scrollTop"), top)
        self.assertEqual(self.host("h.querySelector('.fl--txt').value"), self.cat_name_word())
        self.assertTrue(facet is not None)

    def cat_name_word(self):
        return self.d.table_rows(self.table)[1][0][2].split()[0]


class T921(Base):
    """V1's display defects (T914, fixed by T921), on the blueprints section of the fixture: words in a narrow table
    column never broken letter by letter, a text's line breaks kept, a tab's count apart from its label, the Name
    column kept when a record opened by its route narrows the list, the category cells worded as the category, and a
    search result's kind word from the manifest."""

    TAKES = ["Frame", "Conduit", "Stabilizer", "Beradom", "Riccite", "[AUTO]"]

    @classmethod
    def prepare(cls):
        d = Data(cls.live)
        cls.route = "blueprints"
        idx, rows = d.table_rows("blueprints")
        r = next(x for x in rows if x[0] == "bp")
        cls.addr, cls.name = "%s:%s" % (r[0], r[1]), r[2]
        wide = {"b": "table", "cap": "Recipe", "head": ["Slot", "Uses", "Takes", "Amount", "Lowest quality", "Quality effects"],
                "align": ["l", "l", "l", "l", "r", "l"],
                "rows": [[w, "1 of 1 option", [["l", cls.addr, w]], "0.04 SCU", "0",
                          "Recoil Smoothness x1.4 to x0.6 over quality 0 to 1,000; Recoil Handling x1.4 to x0.6 over "
                          "quality 0 to 1,000; Recoil Kick x1.4 to x0.6 over quality 0 to 1,000"] for w in cls.TAKES]}
        text = {"b": "text", "cap": "Description", "paras": ["Battery Size: 35\nRate Of Fire: 500 rpm\n\nThe rifle itself."]}

        def ch(v):
            det = v["records"][cls.addr]
            det["page"] = [det["page"][0], text, wide] + det["page"][1:]
        G.mutate(cls.tmp, "blueprints.d%02d.js" % r[3], ch)

    def lines(self, sel):
        """[(text, number of line boxes)] of each element matching sel in the open record."""
        return self.js("(function(){var out=[];document.querySelectorAll(%s).forEach(function(e){var g=document.createRange();"
                       "g.selectNodeContents(e);var tops={};Array.prototype.forEach.call(g.getClientRects(),function(r){"
                       "if(r.width>0)tops[Math.round(r.top)]=1});out.push([e.textContent,Object.keys(tops).length])});return out})()"
                       % json.dumps(sel))

    def test_words_whole_in_narrow_columns(self):
        for size in ("L4K", "L", "P"):
            with self.subTest(size=size):
                self.b.set_size(*G.SIZES[size])
                self.b.open("#/blueprints/%s" % self.addr)
                self.b.wait("!!document.querySelector('.recpane [data-b=source]')", 20)
                cells = self.lines(".recpane .tbl td:first-child, .recpane .tbl td:nth-child(3)")
                mine = [c for c in cells if c[0] in self.TAKES]
                self.assertEqual(len(mine), 2 * len(self.TAKES), cells)
                self.assertEqual([c for c in mine if c[1] != 1], [], "a word broken over lines at %s" % size)
                # a table wider than its block scrolls inside it, with a thin visible scrollbar
                st = self.js("(function(){var w=document.querySelector('.recpane .tbl-wrap'),s=getComputedStyle(w);"
                             "return [s.overflowX, s.scrollbarWidth]})()")
                self.assertEqual(st, ["auto", "thin"])
                # the text's line breaks are kept: the card lines on lines of their own
                tx = self.js("(function(){var p=document.querySelector('.recpane [data-b=text] .rtext');var g=document.createRange();"
                             "g.selectNodeContents(p);var tops={};Array.prototype.forEach.call(g.getClientRects(),function(r){"
                             "if(r.width>0)tops[Math.round(r.top)]=1});return Object.keys(tops).length})()")
                self.assertGreaterEqual(tx, 3)
        self.no_errors()

    def test_name_column_kept_beside_a_record_opened_by_its_route(self):
        for size in ("L", "L4K"):
            with self.subTest(size=size):
                self.b.set_size(*G.SIZES[size])
                self.b.open("#/blueprints/%s" % self.addr)
                self.b.wait("!!document.querySelector('.recpane [data-b=source]')", 20)
                self.b.settle(0.2)
                got = self.host("[h.querySelector('.lh span').textContent, h.querySelector('.lh span').getBoundingClientRect().width,"
                                "h.querySelector('.rows').scrollLeft, h.querySelector('.rows').scrollWidth - h.querySelector('.rows').clientWidth,"
                                "h.querySelector('.row .row__name').getBoundingClientRect().width]")
                self.assertEqual(got[0], "Name")
                self.assertGreaterEqual(got[1], 300, got)
                self.assertEqual(got[2], 0, got)
                self.assertLessEqual(got[3], 0, got)
                self.assertGreaterEqual(got[4], 300, got)
                # closing the record gives the columns back
                self.nav("#/blueprints?cat=all")
                shown = self.probe("blueprints")["shown"]
                self.assertIn("category", shown)

    def test_tab_count_apart_and_category_cells_worded(self):
        self.b.set_size(*G.SIZES["L"])
        self.b.open("#/blueprints?cat=all")
        self.nav("#/blueprints?cat=all")
        gap = self.host("h.querySelector('.cattabs a.tab .n').getBoundingClientRect().left"
                        " - h.querySelector('.cattabs a.tab').children[0].getBoundingClientRect().right")
        self.assertGreaterEqual(gap, 6)
        shown = self.probe("blueprints")["shown"]
        i = shown.index("category")
        cells = self.host("Array.prototype.map.call(h.querySelectorAll('a.row[data-a]'),function(r){"
                          "var s=r.querySelectorAll('.row__vals > span')[%d];return s?s.textContent:null})" % i)
        self.assertIn("Personal weapon", cells)
        self.assertNotIn("FPSWeapons", cells)

    def test_search_kind_word(self):
        self.b.set_size(*G.SIZES["L"])
        self.b.open("#/search?q=" + enc(self.name.split()[0]))
        self.b.wait("!!document.querySelector('.hit .h-kind')", 20)
        kinds = self.js("Array.prototype.map.call(document.querySelectorAll('.hit .h-kind'),function(e){return e.textContent})")
        self.assertIn("Blueprint", kinds)
        self.assertNotIn("Bp", kinds)


class Blocks(Base):
    """One record's page holds every block type and one unknown; its name is 87 characters."""

    @classmethod
    def prepare(cls):
        d = Data(cls.live)
        route = knowledge(d.m)[0]
        cls.route = route
        t = d.tables(route)[0]
        cls.table = t
        idx, rows = d.table_rows(t)
        r = rows[0]
        cls.addr = "%s:%s" % (r[0], r[1])
        cls.cat = r[4 + idx["_cat"]]
        chunk = "%s.d%02d.js" % (t, r[3])
        big = [["%s:zz%04d" % (r[0], i), "Linked %d" % i] for i in range(1190)]
        page = [
            {"b": "head", "kind_line": "Kind · Line", "facts": [["Fact one", "v1"], ["Fact two", None]], "chips": ["Illegal"]},
            {"b": "stats", "cap": "Stats", "groups": [{"label": "Group one", "items": [["Has value", "12", "units"], ["No value", None, None], [PAYLOAD, "1", None]]}]},
            {"b": "text", "cap": "Description", "paras": ["Para one.", ["Bold ", ["b", "word"]]]},
            {"b": "table", "cap": "Sixty", "head": ["Slot", "Count"], "align": ["l", "r"],
             "rows": [["row %d" % i, i] for i in range(59)] + [[PAYLOAD, None]], "fold": 12},
            {"b": "tree", "cap": "Loadout", "head": ["Port", "Item", "Size", "Type"],
             "nodes": [[i % 4, "port %d" % i, "item %d" % i, None if i == 1 else "%d" % (i % 4), None if i == 2 else "Type.T%d" % i]
                       for i in range(150)]},
            {"b": "scale", "cap": "Ranks", "ladder": "ladder:zz_none", "rungs": [{"name": "First", "min": 0, "lines": ["One line"], "opens": 3},
                                                                               {"name": "Second", "min": 100, "lines": []}]},
            {"b": "note", "cap": "Not in the files", "lines": ["No price."]},
            {"b": "links"}, {"b": "yours"}, {"b": "ref"},
            {"b": "zzfuture", "cap": "A future part"},
            {"b": "source", "record": "Fixture.Record.Name", "mark": "seen"},
        ]

        def ch(v):
            det = v["records"][cls.addr]
            det["name"] = LONG
            det["page"] = page
            det["links"] = {"rel_a": [["%s:zz_a" % r[0], "Alpha", "rank band"]], "rel_empty": []}
            det["unlinked"] = {"rel_a": ["loose:word"]}
            det["back"] = {"big_back": big}
            det["ref"] = [{"source": "SRC", "day": "2026-12-18", "value": {"sell_price": 12500}}]
        G.mutate(cls.tmp, chunk, ch)

        def rw(v):
            for row in v["rows"]:
                if "%s:%s" % (row[0], row[1]) == cls.addr:
                    row[2] = row[4] = LONG
        G.mutate(cls.tmp, d.m["tables"][t]["rows"], rw)

        def cl(v):
            cs = v["display"]["sections"][route]["categories"]
            next(c for c in cs if c["id"] == cls.cat)["label"] = PAYLOAD
        G.mutate(cls.tmp, "manifest.js", cl)

    def rec_route(self):
        return "#/%s/%s?cat=%s" % (self.route, self.addr, enc(self.cat))

    def test_every_block(self):
        self.b.open(self.rec_route())
        self.b.settle(1.0)
        types = self.host("Array.from(h.querySelectorAll('.recpane [data-b]')).map(function(e){return e.getAttribute('data-b')})")
        for b in ("stats", "text", "table", "tree", "scale", "note", "links", "ref", "zzfuture", "source"):
            self.assertIn(b, types)
        self.assertEqual(self.host("h.querySelectorAll('.recpane .yours').length"), 1 if self.js("!!SCG.overlay(%s)" % json.dumps(self.addr)) else 0)
        fut = self.host("h.querySelector('[data-b=zzfuture]').innerText")
        self.assertIn("A FUTURE PART", fut.upper())
        self.assertIn("This part needs a newer app.", fut)
        stats = self.host("Array.from(h.querySelectorAll('[data-b=stats] dd')).map(function(e){return e.innerText})")
        self.assertEqual(stats[1], "?")
        self.assertIn("units", stats[0])
        self.assertEqual(self.host("h.querySelector('.rh__facts').innerText").count("?"), 1)
        self.assertIn("ILLEGAL", self.host("h.querySelector('.rh__facts').innerText").upper())
        rung2 = self.host("Array.from(h.querySelectorAll('[data-b=scale] tbody tr')[1].children).map(function(e){return e.innerText})")
        self.assertEqual(rung2[4], "", "no 0 where the rung lacks the key")
        src = self.host("h.querySelector('.recpane .src').innerText")
        self.assertTrue(src.startswith("Fixture.Record.Name "), src)
        self.assertTrue(src.endswith(" · game %s" % self.d.m["tables"][self.table]["build"]["version"]), src)
        self.assertEqual(self.host("Array.from(h.querySelector('.recpane .src').children).map(function(e){return e.className})"),
                         ["mk mk--seen"], "the source's mark, drawn as the app's marks (T911)")
        ref = self.host("h.querySelector('[data-b=ref] li').innerText")
        self.assertIn("Sell price: 12,500", ref)
        self.assertEqual(self.host("h.querySelectorAll('[data-b=ref] li .mk--ref').length"), 1)
        self.assertIn("SRC · 2026-12-18", ref)
        self.no_errors()

    def test_r_a10_long_values(self):
        self.b.open(self.rec_route())
        self.b.settle(1.0)
        self.assertEqual(self.host("h.querySelector('.rec__name').innerText"), LONG)
        self.assertEqual(len(LONG), 87)
        cut = self.host("(function(){var e=h.querySelector('.rows__in > .row.is-sel .row__name');"
                        "return [e.innerText, e.scrollWidth > e.clientWidth, getComputedStyle(e).textOverflow, e.parentNode.getBoundingClientRect().height]})()")
        self.assertEqual(cut[0], LONG)
        self.assertEqual(cut[1:], [True, "ellipsis", 40])
        groups = self.host("Array.from(h.querySelectorAll('[data-b=links] .lg')).map(function(g){return [g.querySelector('.lg__h').innerText,"
                           " g.querySelectorAll('a.lnk').length + g.querySelectorAll('.uw').length, (g.querySelector('button.more')||{}).innerText||null]})")
        self.assertEqual(len(groups), 2, "the empty group is left out")
        self.assertIn("Alpha", self.host("h.querySelector('[data-b=links] .lg .lk').innerText"))
        self.assertIn("rank band", self.host("h.querySelector('[data-b=links] .lg .lk').innerText"))
        self.assertEqual(groups[0][1:], [2, None])
        self.assertEqual(groups[1][1:], [8, "Show all 1,190"])
        self.host("(h.querySelector('[data-b=links] .lg:nth-child(3) button.more').click(), 0)")
        self.b.settle(0.3)
        self.assertEqual(self.host("h.querySelectorAll('[data-b=links] .lg:nth-child(3) a.lnk').length"), 1190)
        self.assertEqual(self.host("h.querySelectorAll('[data-b=tree] li:not(.tree__h)').length"), 150)
        self.assertEqual(self.host("h.querySelectorAll('[data-b=table] tbody tr').length"), 12)
        self.host("(h.querySelector('[data-b=table] button.more').click(), 0)")
        self.b.settle(0.2)
        self.assertEqual(self.host("h.querySelectorAll('[data-b=table] tbody tr').length"), 60)
        m = G.measure(self.b)
        self.assertFalse(m["docScrolls"])
        self.assertEqual(m["clipped"], [])

    def test_tree_head_and_type(self):
        """T911 (after T899): the tree's head row, then port, item, size and type per node; a null size or type is "?"."""
        self.b.open(self.rec_route())
        self.b.settle(1.0)
        rows = self.host("Array.from(h.querySelectorAll('[data-b=tree] li')).slice(0, 4).map(function(li){"
                         "return [li.className, Array.from(li.children).map(function(e){return [e.className, e.innerText]})]})")
        self.assertEqual(rows[0][0], "d0 tree__h")
        self.assertEqual([c[1].upper() for c in rows[0][1]], ["PORT", "ITEM", "SIZE", "TYPE"])
        self.assertEqual([c[0] for c in rows[0][1]], ["port", "", "sz", "ty"])
        self.assertEqual(rows[1], ["d0", [["port", "port 0"], ["", "item 0"], ["sz", "0"], ["ty", "Type.T0"]]])
        self.assertEqual(rows[2], ["d1", [["port", "port 1"], ["", "item 1"], ["sz", "?"], ["ty", "Type.T1"]]], "a null size is ?")
        self.assertEqual(rows[3][1][2:], [["sz", "2"], ["ty", "?"]], "a null type is ?")
        for size in ("L", "P", "L4K"):
            self.b.set_size(*G.SIZES[size])
            self.b.settle(0.5)
            cols = self.host("(function(){var li=h.querySelectorAll('[data-b=tree] li');return Array.from(li).slice(0, 4).map(function(r){"
                             "return Array.from(r.children).map(function(e){return Math.round(e.getBoundingClientRect().top - r.getBoundingClientRect().top)})})})()")
            self.assertTrue(len(cols) == 4 and all(len(c) == 4 and len(set(c)) == 1 for c in cols), ("four cells on one line", size, cols))
            m = G.measure(self.b)
            self.assertEqual(m["clipped"], [], size)

    def test_tree_and_source_drawn_alone(self):
        """T911: a tree with no head keeps its node's own cells (at least three); the source's mark words, user as the
        app's "you", any other word or none "?"."""
        self.b.open(self.rec_route())
        self.b.settle(1.0)
        old = self.js("(function(){var n=SCG.kb.blocks.draw({b:'tree',cap:'x',nodes:[[0,'p','i','S1'],[1,'p2','i2']]},{});"
                      "return [n.querySelectorAll('.tree__h').length, Array.from(n.querySelectorAll('li')).map(function(li){"
                      "return Array.from(li.children).map(function(e){return e.innerText})})]})()")
        self.assertEqual(old, [0, [["p", "i", "S1"], ["p2", "i2", "?"]]])
        for word, want in (("game", "mk mk--game"), ("ref", "mk mk--ref"), ("seen", "mk mk--seen"), ("user", "mk mk--you"),
                           (None, "unk"), ("bogus", "unk"), ("constructor", "unk"), ("toString", "unk")):
            got = self.js("(function(){var b={b:'source',record:'R'};var w=%s;if(w!==null)b.mark=w;"
                          "var n=SCG.kb.blocks.draw(b,{table:%s});return [Array.from(n.children).map(function(e){return e.className}),"
                          "n.innerText]})()" % (json.dumps(word), json.dumps(self.table)))
            self.assertEqual(got[0], [want], (word, got))
            self.assertTrue(got[1].startswith("R ") and got[1].endswith(" · game %s" % self.d.m["tables"][self.table]["build"]["version"]), got)
        self.no_errors()

    def test_wide_record_columns(self):
        self.b.set_size(*G.SIZES["L4K"])
        self.b.open(self.rec_route())
        self.b.settle(1.0)
        cols = self.host("Array.from(h.querySelectorAll('.rbody > .rcol')).map(function(c){return Array.from(c.children).map(function(e){return e.getAttribute('data-b')||e.className})})")
        self.assertEqual(len(cols), 2)
        self.assertTrue(all(x in ("note", "ref") or "yours" in str(x) for x in cols[1]), cols)
        self.b.set_size(*G.SIZES["L"])
        self.b.settle(0.5)
        cols = self.host("h.querySelectorAll('.rbody > .rcol').length")
        self.assertEqual(cols, 1)

    def test_source_on_every_record(self):
        """R-A13: the source line closes every record of the fixture's Knowledge tables."""
        self.b.open("#/" + self.route)
        n, chunks, marks = 0, {}, {}
        want_of = {"game": "mk mk--game", "ref": "mk mk--ref", "seen": "mk mk--seen", "user": "mk mk--you"}
        for route in knowledge(self.d.m):
            for t in self.d.tables(route):
                _, rows = self.d.table_rows(t)
                for r in rows:
                    h = "#/%s/%s:%s" % (route, r[0], r[1])
                    self.nav(h)
                    src = self.host("h.querySelector('.recpane [data-b=source]').innerText")
                    self.assertTrue(src.endswith(" · game %s" % self.d.m["tables"][t]["build"]["version"]), (h, src))
                    # T911: the source block's mark (T899), drawn as the app's marks; none is "?".
                    f = "%s.d%02d.js" % (t, r[3])
                    if f not in chunks:
                        chunks[f] = G.read_file(self.live / f)["records"]
                    page = (chunks[f].get("%s:%s" % (r[0], r[1])) or {}).get("page") or []
                    mark = next((b.get("mark") for b in page if b.get("b") == "source"), None)
                    want = want_of.get(mark, "unk")
                    got = self.host("Array.from(h.querySelector('.recpane [data-b=source]').children).map(function(e){return e.className})")
                    self.assertEqual([c for c in got if c.startswith("mk")], [] if want == "unk" else [want], (h, mark, got))
                    if want == "unk":
                        self.assertIn("unk", got, (h, got))
                    marks[str(mark)] = marks.get(str(mark), 0) + 1
                    n += 1
        print("KB-MEASURE source lines checked on %d records; their marks %s" % (n, json.dumps(marks, sort_keys=True)))
        self.assertGreater(marks.get("game", 0), 20)
        self.assertGreater(n, 30)
        self.no_errors()

    def test_payloads_stay_text(self):
        self.js("window.__x = undefined")
        self.b.open(self.rec_route())
        self.b.settle(1.0)
        self.host("(h.querySelector('[data-b=table] button.more').click(), 0)")
        self.b.settle(0.3)
        body = self.js("document.body.innerText")
        self.assertIn(PAYLOAD, body)
        self.assertIsNone(self.js("window.__x === undefined ? null : window.__x"))
        self.assertEqual(self.js("document.querySelectorAll('main.main img').length"), 0)
        self.js("var e=document.querySelector('main.main:not([hidden]) .more-tab'); e && e.click()")
        self.b.settle(0.3)
        self.assertGreaterEqual(self.host("Array.from(h.querySelectorAll('a')).filter(function(a){return a.innerText.indexOf(%s)>=0}).length" % json.dumps(PAYLOAD)), 1)
        self.assertIsNone(self.js("window.__x === undefined ? null : window.__x"))
        self.no_errors()


if __name__ == "__main__":
    unittest.main()
