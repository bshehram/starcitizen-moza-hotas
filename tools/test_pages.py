"""tools/pages.py: the pages that stand alone (plan T1160). No browser: that is dashboard/tests/test_page_alone.py. What one
section alone shows is tested in tools/test_pages_<name>.py.

- `Marks`: what is cut, and each fault of a mark. `Names`: a name of app.js used outside the marks stops the build; what is a use
  and what is not. `Styles`: a part whose braces or comments do not close. `Words`: a word that sends or keeps.
- `Sections`: the files of tools/alone/, each fault of one. `Made`: a page of an invented section. `Refusals`: a fault writes nothing.
- `Data`, `ThePage`, `Foot`: every section's: its shape, the same bytes each time, nothing opened in dashboard/data/; the policy and its
  hashes, no word that sends or keeps, nothing from elsewhere. `Docs`: docs/ is current, LF, no .xml.

Run: `python tools/test_pages.py`.
"""
import base64
import contextlib
import hashlib
import html
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pages  # noqa: E402

KNOWN = {"kit", "day"}
OPENED = []                                    # what this process opened while `opened` watched
WATCH = [False]


def _hook(event, args):
    if WATCH[0] and event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, Path)):
        OPENED.append(str(args[0]))


sys.addaudithook(_hook)                        # it cannot be taken out again: WATCH turns it on and off


def opened(make):
    """(what `make()` gives, the files it opened): the reference tables are read anew for it."""
    pages.sources.cache_clear()
    del OPENED[:]
    WATCH[0] = True
    try:
        got = make()
    finally:
        WATCH[0] = False
    return got, [p for p in OPENED if not p.endswith((".py", ".pyc")) and "__pycache__" not in p and Path(p).is_file()]


def js(*lines):
    return "\n".join(lines) + "\n"


def section_text(**over):
    """An invented section's file. A field given as None is left out, any other stands there as it is written."""
    fields = {"ORDER": "9", "NAME": '"Moons"', "TITLE": '"Every moon"', "DESCRIPTION": '"Every moon there is."', "LINE": '"Which moons there are."', "PARTS": '("kit",)', "ICONS": '("find",)',
              "OLD": '"a moon may be missing"', "NOTES": '("A note.",)', "CREDITS": '(("Names", "nobody", "https://example.org/x"),)',
              "data": 'def data(ref, names):\n    return {"schema": 1, "build": {"version": "5.0.1.2", "change": "3"}, "moons": ["Aa", "</b>"]}'}
    return "\n".join(v if k == "data" and v.startswith("def") else "%s = %s" % (k, v) for k, v in {**fields, **over}.items() if v is not None) + "\n"


class Marks(unittest.TestCase):
    TEXT = js("a", "  // [alone: kit]", "  const x = 1;", "  // [alone: end]", "b", "/* [alone: day] */", ".y { z: 1 }", "", "/* [alone: end] */", "// [alone: kit]", "c", "// [alone: end]")

    def refused(self, text, *words):
        with self.assertRaises(pages.Refused) as e:
            pages.cut("web/x.js", text, KNOWN)
        for w in words:
            self.assertIn(w, str(e.exception))

    def test_the_parts_in_the_files_order_with_the_line_each_begins_at(self):
        self.assertEqual([tuple(p) for p in pages.cut("web/x.js", self.TEXT, KNOWN)],
                         [("kit", "web/x.js", 3, "  const x = 1;\n"), ("day", "web/x.js", 7, ".y { z: 1 }\n\n"), ("kit", "web/x.js", 11, "c\n")])

    def test_a_part_a_section_does_not_want_is_left_out_and_one_it_wants_must_be_there(self):
        cut = pages.cut("web/x.js", self.TEXT, KNOWN)
        self.assertEqual([[p.part for p in got] for got in pages.parts_of([cut, []], ("kit",))], [["kit", "kit"], []])
        kit, day = ([p for p in cut if p.part == name] for name in ("kit", "day"))
        for files in ([kit, day], [day, kit], [cut, day]):                      # one file alone is enough
            self.assertEqual(pages.parts_of(files, ("kit", "day")), files)
        with self.assertRaisesRegex(pages.Refused, "no part day is marked in app.js or in style.css"):
            pages.parts_of([kit, kit], ("kit", "day"))

    def test_a_mark_with_no_end(self):
        self.refused(js("a", "// [alone: kit]", "b"), "web/x.js:2", "kit", "no end")
        self.refused(js("// [alone: kit]", "b", "// [alone: day]", "c", "// [alone: end]"), "web/x.js:1", "kit", "line 3")

    def test_an_end_with_no_mark(self):
        self.refused(js("a", "b", "/* [alone: end] */"), "web/x.js:3", "an end with no mark")

    def test_an_unknown_part(self):
        self.refused(js("// [alone: kti]", "// [alone: end]"), "web/x.js:1", "kti", "day, kit")

    def test_a_mark_that_shares_its_line(self):
        self.refused(js("const a = 1;  // [alone: kit]", "// [alone: end]"), "web/x.js:1", "a line of its own")


class Names(unittest.TestCase):
    APP = js("(function () {", "  const far = 1, { near, was: other } = f(), list = [1, 2];", "  let big;", "  async function go(a, b) { const inner = a; return inner; }", "  class Kind { }", "  for (const each of list) go(each);", "})();")

    def top(self):
        return pages.Script(self.APP, pages.whole(self.APP)).top()

    def missing(self, *lines):
        text = js(*lines)
        return pages.Script(text, pages.whole(text)).missing(self.top())

    def test_what_a_script_declares_at_its_top(self):
        self.assertEqual(set(self.top()), {"far", "near", "other", "list", "big", "go", "Kind"})

    def test_the_real_app_js_declares_every_name_it_uses_of_its_own(self):
        text = pages.read(pages.WEB / "app.js")
        s = pages.Script(text, pages.whole(text))
        rough = set(re.findall(r"^  (?:async function|function|const|let|class) ([A-Za-z_$][\w$]*)", text, re.M))
        self.assertGreater(len(rough), 1000)
        self.assertEqual(rough - set(s.top()), set())
        self.assertEqual(s.missing(s.top()), [], "a reader that lost its place would find names with no home")

    def test_a_name_from_outside_the_marks_with_its_line(self):
        self.assertEqual(self.missing("const a = 1;", "function b() { return a + far; }"), [("far", "line 2")])
        self.assertEqual(self.missing("go(1);", "go(2); big = 3;"), [("go", "line 1"), ("big", "line 2")])

    def test_one_the_script_declares_is_not_missing(self):
        self.assertEqual(self.missing("const far = 1;", "function b() { return far; }"), [])
        self.assertEqual(self.missing("function b() { return go(); }", "function go() { }"), [], "a function stands before its line")

    def test_a_key_and_a_name_after_a_dot_are_not_uses(self):
        self.assertEqual(self.missing("const a = { far: 1, go: 2 };", "a.far = a?.go;", "const c = { list() { return 1; } };"), [])

    def test_these_are_uses(self):
        for line, name in (("const a = { far };", "far"), ("const a = b ? far : 1;", "far"), ("const a = b ? 1 : far;", "far"), ("const a = { k: far };", "far"), ("f(...list);", "list"), ("const a = [big];", "big"),
                           ("const a = `x ${far} y`;", "far"), ("const a = `x ${ { k: `${go()}` }.k }`;", "go"), ("const { a = far } = b;", "far"), ("const { far: a } = big;", "big"), ("function b(x = far) { }", "far"), ("new Kind();", "Kind"),
                           ("const a = b / far / 2;", "far"), ("const a = (b) / far;", "far")):
            self.assertEqual([n for n, _ in self.missing(line)], [name], line)

    def test_words_and_comments_and_patterns_are_not_uses(self):
        self.assertEqual(self.missing("// far", "/* go */", "const a = \"far\" + 'go' + `big ` + `\\${far}`;", "const b = /far[/]go/.test(a), c = a.split(/, list/);"), [])

    def test_a_name_holds_only_where_it_is_declared(self):
        """A local of the same name elsewhere hides nothing: `cut` is a function of app.js and a local of the section."""
        self.assertEqual(self.missing("function a(far) { return far; }", "const b = far;"), [("far", "line 2")])
        self.assertEqual(self.missing("function a() { const go = 1; return go; }", "function b() { return go; }"), [("go", "line 2")])
        self.assertEqual(self.missing("const a = (far) => far + 1, b = far;"), [("far", "line 1")])
        self.assertEqual(self.missing("const a = xs.map((far) => far + 1);", "f(far);"), [("far", "line 2")])
        self.assertEqual(self.missing("for (const far of xs) f(far);", "f(far);"), [("far", "line 2")])
        self.assertEqual(self.missing("try { f(); } catch (big) { f(big); }", "f(big);"), [("big", "line 2")])

    def test_every_way_to_declare_one(self):
        for line in ("function a([far, go]) { return far + go; }", "const a = ({ x: far, ...go }) => { return [far, go]; };", "const a = far => far;", "for (let far = 0, go = 1; far < go; far++) f(far);", "for (const [far, go] of xs) if (far) f(go);",
                     "const c = { m(far) { return far; } };", "const [far, , go = 1] = xs; f(far, go);", "let far = f(1, 2), go = { a: 1 }; f(far, go);"):
            self.assertEqual(self.missing(line), [], line)

    def test_a_script_that_does_not_close_stops_too(self):
        for text, says in (("const a = (1;", "does not close"), ("f(1));", r"a \) with no \("), ("/* x", "comment that does not close"), ("const a = \"x;", "string that does not close"), ("const a = `x ${b`;", "does not close")):
            with self.assertRaisesRegex(pages.Refused, says):
                pages.Script(text, pages.whole(text))

    def pieces(self, *texts):
        return [pages.Piece("kit", "web/%s.js" % n, line, text) for n, line, text in texts]

    def test_the_whole_script_names_the_file_and_its_line(self):
        with self.assertRaises(pages.Refused) as e:
            pages.script_of(self.pieces(("host", 1, "  const a = 1;\n"), ("app", 40, "  const b = a;\n  const c = far;\n"), ("own", 1, "  go();\n")), self.top())
        self.assertIn("web/app.js:41: the name far ", str(e.exception))
        self.assertIn("web/own.js:1: the name go ", str(e.exception))

    def test_a_name_declared_twice_at_the_top(self):
        with self.assertRaisesRegex(pages.Refused, "a is declared 2 times"):
            pages.script_of(self.pieces(("host", 1, "  const a = 1;\n"), ("app", 40, "  const a = 2;\n")), self.top())

    def test_a_good_one_is_one_strict_function(self):
        self.assertEqual(pages.script_of(self.pieces(("host", 1, "  const far = 1;\n"), ("app", 9, "  f(far);\n")), self.top()),
                         '\n(function () {\n  "use strict";\n  const far = 1;\n  f(far);\n})();\n')


class Styles(unittest.TestCase):
    def closed(self, text):
        return pages.closed(pages.Piece("kit", "web/x.css", 10, text))

    def test_whole_rules_pass(self):
        for text in (".a { b: 1 }\n", "/* } */ .a::before { content: \"}\"; }\n", "@container view (width > 1px) {\n  .a { b: 1 }\n}\n"):
            self.assertEqual(self.closed(text).text, text)

    def test_half_a_rule_or_half_a_comment(self):
        for text, says in ((".a { b: 1\n", "x.css:10: a rule of the part kit does not close"), (".a { }\n  b: 1 }\n", "x.css:11: a } with no {"), (".a { }\n/* why\n", "x.css:11: a comment that does not close")):
            with self.assertRaises(pages.Refused) as e:
                self.closed(text)
            self.assertIn(says, str(e.exception))


class Words(unittest.TestCase):
    def says(self, text, path="dashboard/web/alone/moons.js"):
        try:
            pages.words_of([pages.Piece("", path, 10, text)])
        except pages.Refused as e:
            return str(e)
        return None

    def test_a_word_that_sends_or_keeps_with_its_line(self):
        for word in pages.NEVER:
            self.assertEqual(self.says("  a();\n  x.%s y);\n" % word), "dashboard/web/alone/moons.js:11: the page's script may not hold %s" % word)
            self.assertIsNotNone(self.says("  x.%s y);\n" % word, "dashboard/web/app.js"), word)

    def test_host_js_may_hold_the_words_it_needs_and_no_other(self):
        host = "dashboard/web/alone/host.js"
        self.assertEqual(pages.HOST_MAY, ("localStorage", "serviceWorker"))
        for word in pages.NEVER:
            self.assertEqual(self.says("x.%s y);\n" % word, host) is None, word in pages.HOST_MAY, word)

    def test_another_host_and_a_style_attribute(self):
        self.assertIn("moons.js:10: the page's script names another host, https://uexcorp.space/x", self.says('f("https://uexcorp.space/x");\n'))
        self.assertIsNone(self.says('document.createElementNS("http://www.w3.org/2000/svg", "svg");\n'))
        for line in ('n.setAttribute("style", "x");\n', "f('<b style=\"x\">');\n"):
            self.assertIn("a style attribute", self.says(line))
        self.assertIsNone(self.says('n.style.setProperty("--a", 1);\n'))


class Sections(unittest.TestCase):
    """The files of tools/alone/."""

    def read(self, **files):
        with tempfile.TemporaryDirectory() as d:
            for name, text in files.items():
                (Path(d) / (name.replace("_", "-") + ".py")).write_text(text, encoding="utf-8")
            return pages.sections(Path(d))

    def test_the_real_ones(self):
        self.assertIsNone(pages.BROKEN)
        self.assertEqual(list(pages.sections()), [k for k, s in sorted(pages.SECTIONS.items(), key=lambda x: x[1].order)])
        self.assertEqual(list(pages.SECTIONS)[0], "daylight")
        self.assertEqual(sorted(pages.SECTIONS), sorted(p.stem for p in pages.HERE.glob("*.py")))
        from scdash import server                              # on the path since pages.py read the colors
        self.assertEqual([n for n in pages.SECTIONS if server.PAGES.get("/" + n) != n + "/index.html"], [], "a page the dashboard's service does not know")

    def test_in_the_order_they_give(self):
        got = self.read(a=section_text(), b_c=section_text(ORDER="2"))
        self.assertEqual([(k, s.key, s.order, s.name, s.parts) for k, s in got.items()], [("b-c", "b-c", 2, "Moons", ("kit",)), ("a", "a", 9, "Moons", ("kit",))])

    def test_a_field_missing_or_of_the_wrong_kind(self):
        wrong = {"ORDER": "True", "NAME": '""', "TITLE": "3", "DESCRIPTION": '"a\\nb"', "LINE": '" a"', "PARTS": "()", "ICONS": '"find"', "OLD": "None", "NOTES": '["a"]', "CREDITS": '(("a", "b", "http://c"),)', "data": "data = 1"}
        self.assertEqual(set(wrong), set(pages.FIELDS))
        for field in pages.FIELDS:
            for value, says in ((None, "tools/alone/moons.py: %s is missing" % field), (wrong[field].replace("data = ", ""), "tools/alone/moons.py: %s is not " % field)):
                with self.assertRaises(pages.Refused) as e:
                    self.read(moons=section_text(**{field: value}))
                self.assertIn(says, str(e.exception))
                self.assertEqual(str(e.exception).count("\n"), 0, "the one fault")

    def test_a_name_that_is_no_address(self):
        for name in ("Moons", "1a", "-a", "a.b", "a b"):
            with self.assertRaisesRegex(pages.Refused, "small letters and hyphens"):
                self.read(**{name: section_text()})

    def test_two_with_one_place(self):
        with self.assertRaisesRegex(pages.Refused, "tools/alone/a.py and b.py: both have the ORDER 9"):
            self.read(a=section_text(), b=section_text())

    def test_one_that_cannot_be_read(self):
        with self.assertRaisesRegex(pages.Refused, "tools/alone/a.py: it cannot be read: SyntaxError"):
            self.read(a="def x(:\n")

    def test_a_broken_one_stops_the_command(self):
        err = io.StringIO()
        with mock.patch.object(pages, "BROKEN", pages.Refused("tools/alone/a.py: NAME is missing")), contextlib.redirect_stderr(err):
            self.assertEqual(pages.main(["check"], print), 1)
        self.assertIn("a.py: NAME is missing", err.getvalue())


def invented(script="  f(DATA.moons);\n", style=None, **over):
    """The page of an invented section, "moons", as text: its files stand in a folder of the test's own."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        for name in ("host.js", "alone.css", "page.html"):
            (d / name).write_bytes((pages.ALONE / name).read_bytes())
        (d / "moons.py").write_text(section_text(**over), encoding="utf-8")
        if script is not None:
            (d / "moons.js").write_text(script, encoding="utf-8")
        if style is not None:
            (d / "moons.css").write_text(style, encoding="utf-8")
        with mock.patch.object(pages, "ALONE", d):
            return pages.render(pages.section_of(d / "moons.py"))


class Made(unittest.TestCase):
    """The page of an invented section."""

    render = staticmethod(invented)

    def refused(self, says, **kw):
        with self.assertRaises(pages.Refused) as e:
            self.render(**kw)
        self.assertIn(says, str(e.exception))

    def test_its_files_stand_last_and_its_data_is_in_it(self):
        page = self.render(style=".moon { top: 1px; }\n")
        self.assertIn("  f(DATA.moons);\n})();\n</script>", page)
        self.assertIn(".moon { top: 1px; }\n</style>", page)
        self.assertLess(page.index("color-scheme:light dark;"), page.index("The frame of a page that stands alone"))
        self.assertIn('"moons":["Aa","\\u003c/b>"]}</script>', page)
        self.assertIn("<title>Every moon</title>", page)
        self.assertIn('class="v v--moons"', page)

    def test_a_style_of_its_own_is_not_needed_and_a_script_is(self):
        self.assertTrue(self.render().split("</style>")[0].endswith(pages.read(pages.ALONE / "alone.css")))
        self.assertIn('<symbol id="i-copy"', self.render(ICONS='("copy",)'), "a section may name the frame's own icons too")
        self.refused("dashboard/web/alone/moons.js: there is no such file, and tools/alone/moons.py needs it", script=None)

    def test_a_word_in_its_script(self):
        self.refused("dashboard/web/alone/moons.js:2: the page's script may not hold fetch(", script="  f();\n  fetch(1);\n")

    def test_a_part_nobody_marked(self):
        self.refused("no part moon is marked in app.js or in style.css", PARTS='("kit", "moon")')

    def test_what_its_data_says_is_wrong(self):
        self.refused("tools/alone/moons.py: a moon has a price", data='def data(ref, names):\n    raise ValueError("a moon has a price")')
        for value in ("[]", "{}", '{"schema": 2, "build": {"version": "1", "change": "3"}}', '{"schema": 1, "build": {"version": "1"}}', '{"schema": 1, "build": {"version": "1", "change": 3}}'):
            self.refused("tools/alone/moons.py: its data is a dict with", data="def data(ref, names):\n    return " + value)

    def test_the_tables_it_is_given(self):
        """The tracked ones, with no price and no pay of anybody's: both would be read beside this path."""
        ref, names = pages.sources()
        self.assertEqual((ref.folder, ref.prices_path.exists(), ref.prices_path.with_name("pay.json").exists(), ref.fleet_file), (pages.ROOT / "dashboard" / "reference", False, False, None))
        self.assertIs(pages.sources()[1], names, "read once for all pages")


def last(text, what, after):
    """`text` without the last `what` before the first `after`."""
    at = text.rindex(what, 0, text.index(after))
    return text[:at] + text[at + len(what):]


class Refusals(unittest.TestCase):
    """The real sources with one fault put in: the command says it, writes nothing and leaves with 1."""

    def build(self, name=None, fault=None):
        real, hit = pages.read, []

        def read(path):
            text = real(path)
            if path.name != name:
                return text
            hit.append(fault(text) != text)
            return fault(text)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pages, "read", read), mock.patch.object(pages, "DOCS", Path(d) / "docs"):
            err, out = io.StringIO(), []
            with contextlib.redirect_stderr(err):
                code = pages.main(["build"], out.append)
            wrote = [p.relative_to(d).as_posix() for p in Path(d).rglob("*") if p.is_file()]
        if name:
            self.assertTrue(hit and all(hit), "the fault was put in")
        return code, wrote, err.getvalue()

    def test_with_none_it_writes_every_page(self):
        code, wrote, err = self.build()
        self.assertEqual((code, sorted(wrote), err), (0, sorted(["docs/.gitattributes", "docs/.nojekyll"] + ["docs/%s/index.html" % n for n in pages.SECTIONS]), ""))

    def test_each_fault(self):
        one = next(iter(pages.SECTIONS))
        for name, fault, says in (
                ("app.js", lambda t: t.replace("// [alone: kit]\n", "\n", 1).replace("// [alone: end]\n", "\n", 1), " is app.js's, and stands outside the marks"),
                (one + ".js", lambda t: t + "  minSec(1);\n", "alone/%s.js:" % one),
                (one + ".js", lambda t: t + "  const DATA = 1;\n", "the name DATA is declared 2 times"),
                ("style.css", lambda t: t.replace("/* [alone: end] */", "", 1), "has no end before the next mark"),
                ("style.css", lambda t: last(t, "}", "/* [alone: end] */"), "does not close"),
                ("alone.css", lambda t: last(t + "/**/", "}", "/**/"), "alone.css:1: a rule"),
                ("index.html", lambda t: t.replace('id="i-find"', 'id="i-seek"'), "no icon find"),
                (one + ".js", lambda t: t + '  window.fetch("/x");\n', "may not hold fetch("),
                (one + ".js", lambda t: t + '  localStorage.a = 1;\n', "may not hold localStorage"),
                (one + ".js", lambda t: t + '  f("</script>");\n', "may not hold </script"),
                ("alone.css", lambda t: "/* </style> */\n" + t, "may not hold </style")):
            with self.subTest(says=says):
                code, wrote, err = self.build(name, fault)
                self.assertEqual((code, wrote), (1, []))
                self.assertIn(says, err)
                self.assertIn("Nothing was written", err)


class Data(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made, cls.opened = opened(pages.pages)

    def test_nothing_of_the_users_is_opened(self):
        from scdash import config
        folder = str(config.DATA_DIR).lower().replace("\\", "/")
        self.assertTrue(folder.endswith("dashboard/data"))
        self.assertTrue(any(p.endswith("daylight.json") for p in self.opened), "the watch works")
        self.assertEqual([p for p in self.opened if p.lower().replace("\\", "/").startswith(folder)], [])
        inside = str(pages.ROOT).lower().replace("\\", "/") + "/"
        self.assertEqual([p for p in self.opened if not p.lower().replace("\\", "/").startswith(inside)], [])

    def test_the_same_sources_give_the_same_bytes(self):
        pages.sources.cache_clear()
        self.assertEqual(pages.pages(), self.made)

    def test_every_sections_table_is_of_one_build(self):
        builds = {n: pages.data_of(s)["build"] for n, s in pages.SECTIONS.items()}
        self.assertTrue(all(re.fullmatch(r"\d+(\.\d+){3}", b["version"]) and b["change"].isdigit() for b in builds.values()), builds)


class ThePage(unittest.TestCase):
    """What every page holds, and what none does."""

    def each(self):
        for name, s in pages.SECTIONS.items():
            text = pages.render(s)
            yield s, text, re.search(r"<script>(.*?)</script>", text, re.S)[1], re.search(r"<style>(.*?)</style>", text, re.S)[1]

    def test_the_policy_stands_first_and_holds_this_script_and_this_style_alone(self):
        sha = lambda s: base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode("ascii")
        for s, text, script, style in self.each():
            with self.subTest(page=s.key):
                self.assertIn('<head>\n<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'sha256-%s\'; style-src \'sha256-%s\'; img-src data:; base-uri \'none\'; form-action \'none\'">\n'
                              % (sha(script), sha(style)), text)
                self.assertEqual(text.count("Content-Security-Policy"), 1)

    def test_no_word_in_the_script_that_sends_or_keeps(self):
        for s, _, script, _ in self.each():
            with self.subTest(page=s.key):
                for word in ("fetch(", "EventSource", "XMLHttpRequest", "WebSocket", "sendBeacon", "import(", "cookie", "localStorage", "sessionStorage", "indexedDB", "eval(", "Worker("):
                    self.assertNotIn(word, script)

    def test_nothing_from_elsewhere_and_no_inline_style_or_handler(self):
        for s, text, script, style in self.each():
            with self.subTest(page=s.key):
                page = text.replace(script, "").replace(style, "")
                page = re.sub(r'<script type="application/json" id="data">.*?</script>', "", page, flags=re.S)
                links = re.findall(r'<a href="([^"]*)" rel="noopener noreferrer">', page)       # loaded only when a visitor presses one
                self.assertEqual(links, [where for _, _, where in s.credits] + [pages.REPO])
                self.assertEqual([u for u in re.findall(r'(?:href|src|action|data)="([^"]*)"', page) if not u.startswith("data:")], ["../"] + links)
                self.assertEqual(re.findall(r"https?://", page), ["https://"] * len(links))
                self.assertNotRegex(page, r"<(?:img|iframe|object|embed|form|base)\b|\sstyle=|\son[a-z]+=|@import")
                self.assertNotRegex(style, r"@import|url\(")
                self.assertEqual(text.count("<script"), 2)

    def test_its_words(self):
        for s, text, _, _ in self.each():
            with self.subTest(page=s.key):
                for part in ('<html lang="en-US">', '<meta charset="utf-8">', "<title>%s</title>" % html.escape(s.title), '<meta name="description" content="%s">' % html.escape(s.description), "color-scheme:light dark;"):
                    self.assertIn(part, text)
                self.assertEqual(sorted(re.findall(r'<symbol id="i-([a-z]+)"', text)), sorted({"check", "copy", "down", "find", "x", *s.icons}))
                self.assertIn('<h1 class="pg__t">%s</h1>' % html.escape(s.name), text)
                self.assertIn('data-pages="%s"' % " ".join(pages.SECTIONS), text)
                self.assertNotRegex(re.sub(r"<script.*", "", text.split("<body>")[1], flags=re.S), r"(?i)\blive\b|\bexact|real time")
                self.assertNotRegex(text, r"(?i)[\\/]users[\\/]|appdata")

    def test_the_data_cannot_end_its_element(self):
        for s, text, _, _ in self.each():
            with self.subTest(page=s.key):
                data = re.search(r'<script type="application/json" id="data">(.*?)</script>', text, re.S)[1]
                self.assertNotIn("<", data)
                self.assertEqual(json.loads(data), pages.data_of(s))
        self.assertEqual(pages.as_json({"a": "</script>"}), '{"a":"\\u003c/script>"}')


class Foot(unittest.TestCase):
    NOTICE = ("This is an unofficial fansite. It is not affiliated with, endorsed by or supported by Cloud Imperium Games or Roberts Space Industries. "
              "Star Citizen is a trademark of Cloud Imperium Games; the game's names, texts and figures are theirs.")

    def words(self, page):
        foot = re.search(r'<footer class="ft">(.*?)</footer>', page, re.S)[1]
        return [html.unescape(re.sub(r"<[^>]+>", "", p)) for p in re.findall(r"<p[^>]*>(.*?)</p>", foot)]

    def test_an_invented_ones_in_its_order(self):
        self.assertEqual(self.words(invented(NOTES='("One & two.", "Three.")')), [
            "Worked out for Alpha 5.0, build 5.0.1.2 (3). If your launcher shows a newer build, a moon may be missing.", "One & two.", "Three.",
            "This page sends nothing. What it keeps stays on your device.", "Names: nobody", "The source of this page", self.NOTICE])

    def test_every_pages(self):
        for name, s in pages.SECTIONS.items():
            with self.subTest(page=name):
                build, words = pages.data_of(s)["build"], self.words(pages.render(s))
                self.assertEqual(words[0], "Worked out for Alpha %s, build %s (%s). If your launcher shows a newer build, %s." % (re.match(r"\d+\.\d+", build["version"])[0], build["version"], build["change"], s.old))
                self.assertEqual(words[-1], self.NOTICE)
                self.assertIn("This page sends nothing. What it keeps stays on your device.", words)


class Docs(unittest.TestCase):
    def test_docs_is_current(self):
        self.assertEqual([p.relative_to(pages.ROOT).as_posix() for p in pages.stale(pages.pages())], [], "run python tools/pages.py build and commit docs/")

    def test_the_files_beside_the_pages(self):
        self.assertEqual((pages.DOCS / ".gitattributes").read_bytes(), b"* text eol=lf\n*.png binary\n")
        self.assertEqual((pages.DOCS / ".nojekyll").read_bytes(), b"")
        files = [p for p in pages.DOCS.rglob("*") if p.is_file()]
        self.assertEqual([p.name for p in files if p.suffix.lower() == ".xml"], [], "the game lists a profile file wherever it finds one")
        self.assertEqual([p.name for p in files if p.suffix != ".png" and b"\r" in p.read_bytes()], [])

    def test_build_and_check(self):
        name = next(iter(pages.SECTIONS))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pages, "DOCS", Path(d)):
            def run(what):
                out = []
                return pages.main([what], out.append), "\n".join(out)
            page = Path(d) / name / "index.html"
            code, says = run("check")
            self.assertEqual((code, page.exists()), (10, False), "check writes nothing")
            self.assertIn("index.html would change", says)
            code, says = run("build")
            size = page.stat().st_size
            self.assertEqual(code, 0)
            self.assertIn("%d bytes" % size, says)
            self.assertEqual([p.name for p in page.parent.iterdir()], ["index.html"], "no temporary file is left")
            self.assertEqual(run("check"), (0, "current"))
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), sorted([".gitattributes", ".nojekyll", *pages.SECTIONS]))
            was = page.stat().st_mtime_ns
            code, says = run("build")
            self.assertEqual((code, page.stat().st_mtime_ns), (0, was), "one that is current is left alone")
            self.assertIn("unchanged", says)
            page.write_bytes(page.read_bytes().replace(b"JavaScript", b"javascript", 1))
            self.assertEqual(run("check")[0], 10)


if __name__ == "__main__":
    unittest.main()
