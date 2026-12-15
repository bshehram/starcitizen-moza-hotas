"""Tests of SC Guide's Changes, About and PTU channel views (plan T854, stage S4; T894).

    python -m unittest discover -s tools -p "test_guide_app_misc.py"

Every test here but `Static` (no `className =` in js/app/, T911) starts headless Edge through tools/headless.py
(by way of tools/guide_app_support.py) and skips, saying so, while StarCitizen.exe runs or when no browser is found.

The Changes data is real: changes_tree() builds the compile fixture (guide_app_support.fixture_tree), puts a
"prev" side beside its game tables (copies of its ship components, with one record changed, one under another
key with the same guid and one more, and of its ship specs less one record), runs C2's diff (scguide.diff, as `guide.py kb diff`
does, without the dashboard tables, which need a git checkout) and builds again, so that C3's changes_app
writes changes.js and changes.d00.js. ptu_build() copies the live tables to game/ptu and runs
`guide.py build --channel ptu`.

With GUIDE_CAPTURES=<folder> set, Captures writes the stage's screenshots there (dark, L4K, L and P).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import guide_app_support as G

PAYLOAD = "<img src=x onerror=window.__x=1>"
KINDS = ["added", "removed", "renamed", "changed"]


def browser_skip():
    if G.game_running():
        return "StarCitizen.exe is running: browser tests wait until the game is closed"
    if not G.find_browser():
        return "no Edge or Chrome found"
    return None


def _rd(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _wr(p, v):
    Path(p).write_text(json.dumps(v, indent=1), encoding="utf-8")


def _build(tree, channel="live"):
    data = Path(tree) / "guide" / "data"
    r = subprocess.run([sys.executable, str(G.HERE / "guide.py"), "build", "--channel", channel, "--data", str(data),
                        "--ref", str(Path(tree) / "reference"), "--no-plan"], capture_output=True, text=True, cwd=str(G.REPO))
    if r.returncode != 0:
        raise RuntimeError("guide.py build --channel %s failed (%d): %s" % (channel, r.returncode, (r.stdout + r.stderr)[-2000:]))


def changes_tree(tmp):
    """The compile fixture's tree with a real diff (prev -> live) and the app data built with it."""
    from scguide import diff, relink
    page = G.fixture_tree(tmp, store=True)
    data = Path(tmp) / "guide" / "data"
    live, prev = data / "game" / "live", data / "game" / "prev"
    prev.mkdir()
    pb = {"version": "0.0.0.9", "change": "9", "branch": "fixture"}
    c = _rd(live / "ship_components.json")
    c["_meta"]["build"] = dict(pb)
    rec = c["records"]
    rec["powr_exmp_s01_spark"]["stats"].update(power_out=10, health=700)    # changed; the store links it
    rec["powr_exmp_s01_spark"]["size"] = 0                                 # a field with no buff or nerf: "up"
    old = json.loads(json.dumps(rec.pop("cool_exmp_s01_chill")))           # renamed: the same guid, another key
    old.update(id="cool_exmp_s01_old", name="Old Chill")
    old["size"] = 2                                                         # a field that came with the rename
    rec["cool_exmp_s01_old"] = old
    g = json.loads(json.dumps(old))                                         # removed: in prev only
    g.update(id="cool_exmp_s01_gone", name="Gone Cooler", guid="00000000-0000-0000-0000-000000000999")
    rec["cool_exmp_s01_gone"] = g
    _wr(prev / "ship_components.json", c)
    sp = _rd(live / "ship_specs.json")                                     # added: one record live only
    sp["_meta"]["build"] = dict(pb)
    sp["records"].pop(sorted(sp["records"])[0])
    _wr(prev / "ship_specs.json", sp)
    folder, files, _s, _d = diff.make(data, "prev", "live", root=None, store_links=relink.store_links(data / "user"))
    diff.write(data, folder, files)
    _build(tmp)
    return page


def ptu_build(tree):
    data = Path(tree) / "guide" / "data"
    if (data / "game" / "ptu").exists():
        shutil.rmtree(data / "game" / "ptu")
    shutil.copytree(data / "game" / "live", data / "game" / "ptu")
    _build(tree, "ptu")
    return G.read_file(G.data_dir(tree, "ptu") / "manifest.js")


class Saved:
    """Keeps guide/data/app as it is and puts it back afterwards (a test's mutations stay its own)."""

    def __init__(self, tree):
        self.app = Path(tree) / "guide" / "data" / "app"
        self.keep = Path(tempfile.mkdtemp(prefix="scg-keep-"))

    def __enter__(self):
        shutil.copytree(self.app, self.keep / "app")
        return self

    def __exit__(self, *exc):
        shutil.rmtree(self.app)
        shutil.copytree(self.keep / "app", self.app)
        shutil.rmtree(self.keep, ignore_errors=True)
        return False


class Static(unittest.TestCase):
    def test_s4_sets_classes_only_through_dom_js(self):
        """T911 (T900's rule for the frame, scg.js's contract): no `className =` in js/app/ (dom.attr(node, "class", ...))."""
        files = sorted((G.REPO / "guide" / "app" / "js" / "app").glob("*.js"))
        self.assertGreaterEqual(len(files), 3)
        for p in files:
            code = re.sub(r"/\*.*?\*/", "", re.sub(r"(?m)^\s*//.*$", "", p.read_text(encoding="utf-8")), flags=re.S)
            self.assertIsNone(re.search(r"\.className\s*=[^=]", code), p.name)


class Base(unittest.TestCase):
    size = G.SIZES["L"]
    tree_maker = staticmethod(changes_tree)

    @classmethod
    def setUpClass(cls):
        why = browser_skip()
        if why:
            raise unittest.SkipTest(why)
        cls.tmp = Path(tempfile.mkdtemp(prefix="scg-misc-"))
        cls.page = cls.tree_maker(cls.tmp)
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

    def head(self):
        return G.read_file(G.data_dir(self.tmp) / "changes.js")

    def lists(self, table):
        head = self.head()
        t = [x for x in head["tables"] if x["table"] == table][0]
        out = {k: [] for k in KINDS}
        for c in t["chunks"]:
            part = G.read_file(G.data_dir(self.tmp) / ("changes.d%02d.js" % c))["tables"].get(table, {})
            for k in KINDS:
                out[k] += part.get(k, [])
        return out

    def text(self, sel):
        return self.b.eval("(function(){var e=document.querySelector(%s);return e?e.textContent:null;})()" % json.dumps(sel))

    def shown_list(self):
        """The names in the open list's drawn rows, in order of position."""
        return self.b.eval("""(function(){var rs=[].slice.call(document.querySelectorAll('main[data-section=changes] .rows__in > .row'));
          rs.sort(function(a,b){return a.getBoundingClientRect().top-b.getBoundingClientRect().top;});
          return rs.map(function(r){return [r.querySelector('.row__name').textContent, r.querySelector('.h-kind').textContent,
            r.querySelector('.h-val').textContent];});})()""")


class Changes(Base):
    """The head, "touches you" first, the counts and the four lists equal the files, a record's fields."""

    def test_head_touches_first_and_the_counts(self):
        b = self.browser("#/changes")
        b.wait("!!document.querySelector('main[data-section=changes] [data-part=tables]')")
        head = self.head()
        self.assertEqual(self.text("main[data-section=changes] .sh__where"), "0.0.0.9 to 0.0.1.1")
        parts = b.eval("[].map.call(document.querySelectorAll('main[data-section=changes] .pane .grp[data-part]'),function(e){return e.getAttribute('data-part');})")
        self.assertEqual(parts, ["touches", "tables"])
        touches = b.eval("""[].map.call(document.querySelectorAll('[data-part=touches] li[data-touch]'),function(li){
            var a=li.querySelector('a.lnk');return [li.textContent, a?a.getAttribute('href'):null];})""")
        self.assertEqual(len(touches), len(head["touches"]))
        self.assertTrue(head["touches"], "the fixture's diff touches the store")
        for (txt, href), t in zip(touches, head["touches"]):
            self.assertIn(t["name"], txt)
            self.assertIn(t["what"], txt)
            for line in t["lines"] + t["yours"]:
                self.assertIn(line, txt)
            self.assertEqual(href, "#/go/" + t["address"] if t["address"] and t["what"] != "removed" else None)
        rows = b.eval("""[].map.call(document.querySelectorAll('[data-part=tables] tr[data-table]'),function(tr){
            return [tr.getAttribute('data-table'), tr.querySelector('td').textContent].concat([].map.call(tr.querySelectorAll('td[data-kind]'),
            function(td){return [td.textContent, !!td.querySelector('a')];}));})""")
        self.assertEqual([r[0] for r in rows], [t["table"] for t in head["tables"]])
        for r, t in zip(rows, head["tables"]):
            self.assertTrue(r[1].startswith(t["label"]))
            for i, k in enumerate(KINDS):
                self.assertEqual(r[2 + i], ["{:,}".format(t[k]), t[k] > 0], (t["table"], k))

    def test_the_four_lists_equal_the_files(self):
        b = self.browser("#/changes")
        head = self.head()
        seen = set()
        for t in head["tables"]:
            lists = self.lists(t["table"])
            for k in KINDS:
                self.assertEqual(len(lists[k]), t[k], (t["table"], k))
                if not t[k]:
                    continue
                self.go("#/changes/%s?list=%s" % (t["table"], k))
                b.wait("document.querySelectorAll('main[data-section=changes] .rows__in > .row').length > 0")
                got = self.shown_list()
                if k == "renamed":
                    want = [[r[2], "was " + r[3], "%s to %s" % (r[0].split(":", 1)[1], r[1].split(":", 1)[1])] for r in lists[k]]
                    got = [g[:3] for g in got]
                elif k == "changed":
                    want = [[r[1], "%d field%s" % (len(r[2]), "" if len(r[2]) == 1 else "s"), r[0].split(":", 1)[1] if r[0] else "?"] for r in lists[k]]
                else:
                    want = [[r[1], k, (r[0].split(":", 1)[1] if r[0] else "?") if k == "added" else ""] for r in lists[k]]
                self.assertEqual(got, want, (t["table"], k))
                seen.add(k)
        self.assertEqual(seen, set(KINDS), "the fixture's diff has every kind of list")
        # added rows with an address are links; removed ones are struck names
        self.go("#/changes/ship_components?list=removed")
        b.wait("document.querySelectorAll('.rows__in > .row').length > 0")
        self.assertEqual(b.eval("document.querySelectorAll('.rows__in > .row .gone').length"), len(self.lists("ship_components")["removed"]))
        added = self.lists("ship_specs")["added"]
        self.go("#/changes/ship_specs?list=added")
        b.wait("document.querySelectorAll('.rows__in > .row a.lnk').length === %d" % len([r for r in added if r[0]]))
        self.assertEqual(b.eval("document.querySelectorAll('.rows__in > .row a.lnk').length"), len([r for r in added if r[0]]))
        b.click(".rows__in > .row")
        b.wait("location.hash.indexOf(%s) > 0" % json.dumps(added[0][0]), 5)
        self.assertIn(added[0][0], b.eval("location.hash"))

    def test_a_changed_record_opens_its_fields_with_the_data_direction_words(self):
        b = self.browser("#/changes/ship_components?list=changed")
        b.wait("document.querySelectorAll('.rows__in > .row').length > 0")
        b.click(".rows__in > .row")
        b.wait("!!document.querySelector('[data-open=changed] table.fields')")
        self.assertIn("rec=0", b.eval("location.hash"))
        fields = self.lists("ship_components")["changed"][0][2]
        got = b.eval("""[].map.call(document.querySelectorAll('[data-open=changed] tr[data-field]'),function(tr){
            var d=tr.querySelector('.dir');return [].map.call(tr.children,function(td){return td.textContent;}).concat([d?d.getAttribute('data-dir'):null]);})""")
        self.assertEqual(len(got), len(fields))
        for g, f in zip(got, fields):
            self.assertEqual(g[:4], [f[0], f[1], f[2], f[3] or ""])
            self.assertEqual(g[5], f[4])
            self.assertEqual(g[4].strip().split(" ")[-1] if f[4] else g[4], f[4] or "")
        # no word of praise or blame of our own: every "buff" / "nerf" on the page is a data cell's
        words = b.eval("(function(){var t=document.querySelector('main[data-section=changes]').textContent;return [t.split('buff').length-1,t.split('nerf').length-1];})()")
        head, lists = self.head(), self.lists("ship_components")
        data_words = " ".join(json.dumps(x) for x in (head["touches"], lists["changed"][0][2]))
        self.assertEqual(words, [data_words.count("buff"), data_words.count("nerf")])
        # renamed: both names and both ids, its fields
        self.go("#/changes/ship_components?list=renamed&rec=0")
        b.wait("!!document.querySelector('[data-open=renamed]')")
        r = self.lists("ship_components")["renamed"][0]
        t = self.text("[data-open=renamed]")
        for w in (r[2], r[3], r[0].split(":", 1)[1], r[1].split(":", 1)[1], r[4][0][0]):
            self.assertIn(w, t)

    def test_portrait_opens_a_list_in_place_with_the_back_bar(self):
        b = self.browser("#/changes", G.SIZES["P"])
        b.wait("!!document.querySelector('[data-part=tables]')")
        vis = "(function(s){var e=document.querySelector(s);return !!e && e.getBoundingClientRect().height>0;})(%s)"
        self.assertTrue(b.eval(vis % json.dumps("[data-part=touches]")))
        b.click("[data-part=tables] td[data-kind=changed] a")
        b.wait("document.querySelectorAll('.rows__in > .row').length > 0")
        self.assertFalse(b.eval(vis % json.dumps("[data-part=touches]")))
        self.assertTrue(b.eval(vis % json.dumps(".recbar .back")))
        b.click(".recbar .back")
        b.wait("location.hash === '#/changes'")
        b.settle(0.3)
        self.assertTrue(b.eval(vis % json.dumps("[data-part=touches]")))

    def test_three_thousand_changed_records_hold_at_most_150_rows(self):
        with Saved(self.tmp):
            many = [["ship_item:x%d" % i, "Example Record %04d" % i, [["stats.mass", "1", "2", "+100 %", "up"]]] for i in range(3000)]

            def d00(v):
                v["tables"]["ship_components"]["changed"] = many

            def head(v):
                for t in v["tables"]:
                    if t["table"] == "ship_components":
                        t["changed"] = 3000
            G.mutate(self.tmp, "changes.d00.js", d00)
            G.mutate(self.tmp, "changes.js", head)
            b = self.browser("#/changes/ship_components?list=changed")
            b.wait("document.querySelectorAll('.rows__in > .row').length > 0")
            n = b.eval("document.querySelectorAll('.rows__in > .row').length")
            self.assertTrue(0 < n <= 150, n)
            b.eval("(function(){var r=document.querySelector('main[data-section=changes] .rows');r.scrollTop=r.scrollHeight;})()")
            b.settle(0.4)
            self.assertLessEqual(b.eval("document.querySelectorAll('.rows__in > .row').length"), 150)
            self.assertIn("Example Record 2999", b.eval("document.querySelector('.rows__in').textContent"))

    def test_the_empty_states(self):
        cases = [("manifest.js", lambda m: m.update(changes=None), "First build: nothing to compare."),
                 ("changes.js", lambda h: [t.update(added=0, removed=0, renamed=0, changed=0, chunks=[]) for t in h["tables"]],
                  "Nothing changed between 0.0.0.9 and 0.0.1.1."),
                 ("changes.js", lambda h: h.update(touches=None), "No record to compare with."),
                 ("changes.js", lambda h: h.update(touches=[]), "Nothing that changed touches what you own, noted or planned.")]
        for f, fn, words in cases:
            with self.subTest(words=words), Saved(self.tmp):
                if f == "manifest.js":
                    G.mutate(self.tmp, f, lambda v: (fn(v), None)[1])
                else:
                    G.mutate(self.tmp, f, lambda v: (fn(v), None)[1])
                b = self.browser("#/changes")
                b.wait("!!document.querySelector('main[data-section=changes] .pane') && !document.querySelector('main[data-section=changes] [data-state=loading]')")
                b.settle(0.3)
                self.assertIn(words, self.text("main[data-section=changes]"))
                if f == "manifest.js":
                    self.assertEqual(b.eval("document.querySelectorAll('main[data-section=changes] .pane').length"), 1)


class About(Base):
    """Every table row equals the manifest; the five marks; the switch only with a PTU manifest."""

    def test_every_table_row_equals_the_manifest(self):
        with Saved(self.tmp):
            m = G.read_file(G.data_dir(self.tmp) / "manifest.js")
            keys = [k for k in m["tables"] if not m["tables"][k].get("missing")]

            def man(v):
                v["tables"][keys[0]] = {"missing": True, "kinds": v["tables"][keys[0]]["kinds"]}
                v["tables"][keys[1]]["build"] = {"version": "0.0.0.1"}
            G.mutate(self.tmp, "manifest.js", lambda v: (man(v), None)[1])
            m = G.read_file(G.data_dir(self.tmp) / "manifest.js")
            b = self.browser("#/about")
            b.wait("!!document.querySelector('[data-part=tables] tr[data-table]')")
            rows = b.eval("""[].map.call(document.querySelectorAll('[data-part=tables] tr[data-table]'),function(tr){
                return [tr.getAttribute('data-table')].concat([].map.call(tr.children,function(td){return td.textContent;}));})""")
            self.assertEqual([r[0] for r in rows], list(m["tables"]))
            for r in rows:
                tb = m["tables"][r[0]]
                if tb.get("missing"):
                    self.assertEqual(r[2], "missing")
                    self.assertIn("missing", r[1])
                    continue
                made = b.eval("SCG.dom.dayWords(%s)" % json.dumps(tb["generated"]))
                old = tb["build"]["version"] != m["build"]["version"]
                self.assertEqual(r[1:], [tb["label"] + (" old build" if old else ""), "{:,}".format(tb["count"]), tb["build"]["version"], made])
            self.assertEqual(b.eval("document.querySelectorAll('[data-part=tables] tr[data-other] .sign').length"), 1)
            self.assertEqual(b.eval("document.querySelectorAll('[data-part=tables] tr[data-missing] .sign--gone').length"), 1)
            self.assertIn(m["build"]["version"], self.text("[data-part=builds] tr[data-row=kb]"))
            self.assertIn(b.eval("SCG.dom.dayWords(%s)" % json.dumps(m["user"]["updated"])), self.text("[data-part=user]"))

    def test_the_five_marks_and_the_parts(self):
        b = self.browser("#/about")
        b.wait("!!document.querySelector('[data-part=marks]')")
        marks = b.eval("""[].map.call(document.querySelectorAll('[data-part=marks] li[data-mark]'),function(li){
            var k=li.querySelector('.mk');return [k.className, k.querySelector('b').textContent, li.querySelector('.grow').textContent];})""")
        self.assertEqual([m[:2] for m in marks], [["mk mk--game", "game"], ["mk mk--seen", "seen"], ["mk mk--you", "you"],
                                                  ["mk mk--ref", "ref"], ["mk mk--wo", "worked out"]])
        self.assertTrue(all(m[2] for m in marks))
        for part in ("builds", "tables", "user", "joins", "layers", "notheld"):
            self.assertTrue(b.eval("!!document.querySelector('[data-part=%s]')" % part), part)
        self.assertIn("Refinery bonuses by station", self.text("[data-part=notheld]"))
        m = G.read_file(G.data_dir(self.tmp) / "manifest.js")
        unj = [k for k, r in m.get("relations", {}).items() if r.get("unjoined", 0) > 0]
        self.assertEqual(b.eval("document.querySelectorAll('[data-part=joins] tr[data-rel]').length"), len(unj))
        self.assertTrue(unj, "the fixture has links that join nothing")
        # installed game: "?" until status.manifest is "read"
        self.assertIn("?", self.text("[data-part=builds] tr[data-row=game]"))
        G.write_status(self.tmp, version="0.0.1.1", manifest="read")
        b.open("#/about")
        b.wait("!!document.querySelector('[data-part=builds]')")
        self.assertIn("0.0.1.1", self.text("[data-part=builds] tr[data-row=game]"))
        (Path(self.tmp) / "guide" / "data" / "status.js").unlink()

    def test_the_switch_only_with_a_ptu_manifest_and_it_keeps_the_route(self):
        b = self.browser("#/about")
        b.wait("!!document.querySelector('[data-part=marks]')")
        self.assertEqual(b.eval("SCG.channels"), ["live"])
        self.assertFalse(b.eval("!!document.querySelector('[data-part=channel]')"))
        try:
            pm = ptu_build(self.tmp)
            b.open("#/about")
            b.wait("!!document.querySelector('[data-part=channel] button[data-channel=ptu]')")
            b.wait("!!document.querySelector('[data-part=channel]').textContent.indexOf(%s) >= 0" % json.dumps(pm["build"]["version"]), 5)
            self.assertIn("PTU build " + pm["build"]["version"], self.text("[data-part=channel]"))
            b.click("[data-part=channel] button[data-channel=ptu]")
            b.wait("SCG.channel === 'ptu' && SCG.manifest && SCG.manifest.channel === 'ptu'")
            b.settle(0.3)
            self.assertEqual(b.eval("location.hash"), "#/about")
            self.assertEqual(b.eval("document.querySelector('.band').getAttribute('data-band')"), "ptu")
        finally:
            shutil.rmtree(G.data_dir(self.tmp, "ptu"), ignore_errors=True)


class PtuChannel(Base):
    """R-T3: in ptu every pane of every route of every section registered carries the PTU line; no yours."""

    @staticmethod
    def tree_maker(tmp):
        page = changes_tree(tmp)
        ptu_build(tmp)
        return page

    def routes(self, b):
        mods = b.eval("Object.keys(SCG._modules)")
        out = []
        m = b.eval("SCG.manifest")
        for r in mods:
            out.append("#/" + r)
            info = [s for s in m["sections"] if s["route"] == r]
            if info and info[0]["group"] == "Knowledge":
                kinds = [k for k, s in m["kinds"].items() if s == r]
                for t, tb in m["tables"].items():
                    if not tb.get("missing") and set(tb.get("kinds", [])) & set(kinds):
                        row = G.read_file(G.data_dir(self.tmp, "ptu") / tb["rows"])["rows"]
                        hit = [x for x in row if x[0] in kinds]
                        if hit:
                            out.append("#/%s/%s:%s" % (r, hit[0][0], hit[0][1]))
                            break
        return mods, out

    def test_rt3_every_pane_holds_the_ptu_line_and_no_yours(self):
        b = self.browser("#/about")
        b.wait("SCG.channels.indexOf('ptu') >= 0")
        ver = G.read_file(G.data_dir(self.tmp, "ptu") / "manifest.js")["build"]["version"]
        # live first: the store's text is found by search (so the ptu check below can fail)
        b.eval("(function(){var i=SCG.frame.searchInput();i.focus();})()")
        b.type("Planned")
        b.wait("SCG.search.loaded()")
        b.settle(0.6)
        self.assertGreater(b.eval("document.querySelectorAll('.hit--text').length"), 0)
        b.key("Escape", vk=27)
        yours = "(function(){var f=SCG.blockFor('yours');return f?!!f('ship_item:powr_exmp_s01_spark'):null;})()"
        live_yours = b.eval(yours)
        b.eval("SCG.setChannel('ptu')")
        b.wait("SCG.channel === 'ptu' && SCG.manifest.channel === 'ptu' && SCG.frame.phase() === 'ready'")
        b.settle(0.4)
        if live_yours is not None:              # S3's yours block: a block in live, none in ptu
            self.assertTrue(live_yours)
            self.assertFalse(b.eval(yours))
        band = b.eval("[document.querySelector('.band').getAttribute('data-band'), document.querySelector('.band').textContent]")
        self.assertEqual(band[0], "ptu")
        self.assertIn("PTU build %s: provisional, not the live game" % ver, band[1])
        self.assertIn("Back to Live", band[1])
        mods, routes = self.routes(b)
        self.assertIn("changes", mods)
        self.assertIn("about", mods)
        checked = []
        for r in routes:
            self.go(r, 0.6)
            b.wait("!document.querySelector('[data-state=loading]')", 5)
            got = b.eval("""(function(){var ps=[].slice.call(document.querySelectorAll('main.main:not([hidden]) .pane'));
                return [ps.length, ps.filter(function(p){var l=p.querySelector(':scope > .ptu-line');return !l || l.textContent.indexOf(%s) < 0;}).length];})()"""
                         % json.dumps("PTU build %s: provisional" % ver))
            self.assertEqual(got[1], 0, r)
            sec = [x for x in b.eval("SCG.manifest.sections") if "#/" + x["route"] == r]
            if sec and sec[0]["group"] == "You":         # S3's sections: their live-only box
                self.assertTrue(b.eval("!!document.querySelector('main.main:not([hidden]) [data-nostore=ptu]')"), r)
            checked.append([r, got[0]])
        every = b.eval("""[document.querySelectorAll('.pane').length, [].filter.call(document.querySelectorAll('.pane'),function(p){
            return !p.querySelector(':scope > .ptu-line');}).length]""")
        self.assertEqual(every[1], 0, every)
        self.assertGreater(every[0], 0)
        self.assertEqual(b.eval("document.querySelectorAll('.yours, [data-yours], [data-block=yours]').length"), 0)
        self.assertIsNone(b.eval("SCG.user()"))
        self.assertIsNone(b.eval("SCG.overlay('ship_item:powr_exmp_s01_spark')"))
        b.eval("(function(){var i=SCG.frame.searchInput();i.value='';i.focus();})()")
        b.type("Planned")
        b.settle(0.8)
        self.assertEqual(b.eval("document.querySelectorAll('.hit--text').length"), 0)
        b.key("Escape", vk=27)
        sys.stderr.write("\n  R-T3 routes checked in ptu: %s\n" % json.dumps(checked))
        # Back to Live: the same route, in live, the band cleared
        self.go("#/changes", 0.6)
        b.click(".band button[data-act=live]")
        b.wait("SCG.channel === 'live' && SCG.manifest.channel === 'live' && SCG.frame.phase() === 'ready'")
        b.settle(0.4)
        self.assertEqual(b.eval("location.hash"), "#/changes")
        self.assertNotEqual(b.eval("document.querySelector('.band').getAttribute('data-band')"), "ptu")
        self.assertEqual(b.eval("document.querySelectorAll('main.main:not([hidden]) .ptu-line').length"), 0)
        self.assertGreater(b.eval("document.querySelectorAll('main.main:not([hidden]) .pane').length"), 0)

    def test_sizes_on_changes_about_and_a_ptu_view(self):
        views = [("live", "#/changes"), ("live", "#/changes/ship_components?list=changed&rec=0"), ("live", "#/about"),
                 ("ptu", "#/about"), ("ptu", "#/changes")]
        for name, (w, h) in G.SIZES.items():
            for ch, route in views:
                with self.subTest(size=name, channel=ch, route=route):
                    b = self.browser(route, (w, h))
                    if ch == "ptu":
                        b.wait("SCG.channels.indexOf('ptu') >= 0")
                        b.eval("SCG.setChannel('ptu')")
                        b.wait("SCG.channel === 'ptu' && SCG.manifest.channel === 'ptu' && SCG.frame.phase() === 'ready'")
                    b.wait("!!document.querySelector('main.main:not([hidden]) .pane')")
                    b.settle(0.6)
                    m = G.measure(b)
                    self.assertFalse(m["docScrolls"], m)
                    self.assertGreaterEqual(m["minFont"], 18, m)
                    self.assertEqual(m["past"], [], m)
                    self.assertEqual(m["clipped"], [], m)


class Payloads(Base):
    """R-A6 through these views: a table label, a changed field's value and a layer's source stay text."""

    def test_ra6(self):
        with Saved(self.tmp):
            def man(v):
                first = [k for k in v["tables"] if not v["tables"][k].get("missing")][0]
                v["tables"][first]["label"] = PAYLOAD
                v["layers"] = [{"file": "prices.json", "source": PAYLOAD, "day": "2026-12-18", "kind": "ship_item"}]

            def d00(v):
                v["tables"]["ship_components"]["changed"][0][2][0][1] = PAYLOAD
                v["tables"]["ship_components"]["changed"][0][1] = PAYLOAD

            def head(v):
                v["tables"][0]["label"] = PAYLOAD
            G.mutate(self.tmp, "changes.d00.js", d00)
            G.mutate(self.tmp, "changes.js", head)
            G.mutate(self.tmp, "manifest.js", man)
            b = self.browser("#/about")
            b.wait("!!document.querySelector('[data-part=layers] li')")
            self.assertIn(PAYLOAD, self.text("[data-part=tables]"))
            self.assertIn(PAYLOAD, self.text("[data-part=layers]"))
            self.go("#/changes/ship_components?list=changed&rec=0", 0.8)
            b.wait("!!document.querySelector('[data-open=changed]')")
            self.assertIn(PAYLOAD, self.text("[data-open=changed]"))
            self.assertIn(PAYLOAD, self.text("[data-part=tables]"))
            self.assertEqual(b.eval("document.images.length"), 0)
            self.assertIsNone(b.eval("window.__x === undefined ? null : window.__x"))


@unittest.skipUnless(os.environ.get("GUIDE_CAPTURES"), "set GUIDE_CAPTURES=<folder> to write the stage's captures")
class Captures(Base):
    """Changes (with changes, and the first build), About (with and without the switch) and a PTU view."""

    def shot(self, name):
        import base64
        out = Path(os.environ["GUIDE_CAPTURES"])
        out.mkdir(parents=True, exist_ok=True)
        png = self.b.t.call("Page.captureScreenshot", {"format": "png"})["data"]
        (out / (name + ".png")).write_bytes(base64.b64decode(png))

    def test_captures(self):
        for name, (w, h) in G.SIZES.items():
            b = self.browser("#/changes/ship_components?list=changed&rec=0", (w, h))
            b.wait("!!document.querySelector('[data-open=changed]')")
            b.settle(0.5)
            self.shot("changes__" + name)
            b.open("#/changes")
            b.wait("!!document.querySelector('[data-part=tables]')")
            b.settle(0.5)
            self.shot("changes-overview__" + name)
            b.open("#/about")
            b.wait("!!document.querySelector('[data-part=marks]')")
            b.settle(0.5)
            self.shot("about__" + name)
            with Saved(self.tmp):
                G.mutate(self.tmp, "manifest.js", lambda m: m.update(changes=None))
                b.open("#/changes")
                b.wait("!!document.querySelector('[data-state=first]')")
                b.settle(0.5)
                self.shot("changes-first__" + name)
        try:
            ptu_build(self.tmp)
            for name, (w, h) in G.SIZES.items():
                b = self.browser("#/about", (w, h))
                b.wait("!!document.querySelector('[data-part=channel]')")
                b.settle(0.5)
                self.shot("about-switch__" + name)
                b.eval("SCG.setChannel('ptu')")
                b.wait("SCG.channel === 'ptu' && SCG.manifest.channel === 'ptu' && SCG.frame.phase() === 'ready'")
                b.settle(0.6)
                self.shot("st-ptu-about__" + name)
        finally:
            shutil.rmtree(G.data_dir(self.tmp, "ptu"), ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
