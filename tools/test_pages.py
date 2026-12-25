"""tools/pages.py: the pages that stand alone (plan T1160, stage A). No browser: that is dashboard/tests/test_page_alone.py.

- `Marks`: what is cut, and each fault of a mark. `Names`: a name of app.js used outside the marks stops the build; what is a use
  and what is not. `Styles`: a part whose braces or comments do not close. `Refusals`: a fault writes nothing.
- `Data`: its shape, the same bytes each time, the service's own catalog, and nothing opened in dashboard/data/.
- `ThePage`: the policy and its hashes, no word that sends or keeps, nothing from elsewhere. `Docs`: docs/ is current, LF, no .xml.

Run: `python tools/test_pages.py`.
"""
import base64
import contextlib
import hashlib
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
OPENED = []                                    # what this process opened while `watching`
WATCH = [False]


def _hook(event, args):
    if WATCH[0] and event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, Path)):
        OPENED.append(str(args[0]))


sys.addaudithook(_hook)                        # it cannot be taken out again: WATCH turns it on and off


def js(*lines):
    return "\n".join(lines) + "\n"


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
        self.assertEqual([p.part for p in pages.parts_of(cut, ("kit",), "web/x.js")], ["kit", "kit"])
        with self.assertRaisesRegex(pages.Refused, "web/x.js: no part day is marked"):
            pages.parts_of([p for p in cut if p.part == "kit"], ("kit", "day"), "web/x.js")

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


class Refusals(unittest.TestCase):
    """The real sources with one fault put in: the command says it, writes nothing and leaves with 1."""

    def build(self, name=None, old="", new=""):
        real, hit = pages.read, []

        def read(path):
            text = real(path)
            if path.name != name:
                return text
            hit.append(text.count(old))
            return text.replace(old, new, 1)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pages, "read", read), mock.patch.object(pages, "DOCS", Path(d) / "docs"):
            err, out = io.StringIO(), []
            with contextlib.redirect_stderr(err):
                code = pages.main(["build"], out.append)
            wrote = [p.relative_to(d).as_posix() for p in Path(d).rglob("*") if p.is_file()]
        if name:
            self.assertGreater(hit[0], 0, "the fault was put in")
        return code, wrote, err.getvalue()

    def test_with_none_it_writes_the_page(self):
        code, wrote, err = self.build()
        self.assertEqual((code, sorted(wrote), err), (0, ["docs/.gitattributes", "docs/.nojekyll", "docs/daylight/index.html"], ""))

    def test_each_fault(self):
        for name, old, new, says in (
                ("app.js", "  // [alone: kit]\n  const two = (n) => String(n).padStart(2, \"0\");\n  // [alone: end]\n", "  const two = (n) => String(n).padStart(2, \"0\");\n", "the name two is app.js's"),
                ("host.js", "const dayNow = null, ", "const ", "the name dayNow is app.js's"),
                ("daylight.js", "  tick();\n", "  tick();\n  minSec(1);\n", "alone/daylight.js:"),
                ("style.css", "/* [alone: end] */", "", "has no end before the next mark"),
                ("style.css", "  .ds__plus--short { display: block; }\n}\n", "  .ds__plus--short { display: block; }\n", "does not close"),
                ("alone.css", "}", "", "alone.css:1: a rule"),
                ("index.html", "id=\"i-find\"", "id=\"i-seek\"", "no icon find"),
                ("daylight.js", "  tick();\n", "  tick();\n  window.fetch(\"/x\");\n", "may not hold fetch("),
                ("daylight.js", "  tick();\n", "  tick();\n  f(\"</script>\");\n", "may not hold </script"),
                ("alone.css", "/* The frame", "/* </style> The frame", "may not hold </style")):
            with self.subTest(says=says):
                code, wrote, err = self.build(name, old, new)
                self.assertEqual((code, wrote), (1, []))
                self.assertIn(says, err)
                self.assertIn("Nothing was written", err)


class Data(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        del OPENED[:]
        WATCH[0] = True
        try:
            cls.data, cls.made = pages.daylight_data(), pages.pages()
        finally:
            WATCH[0] = False
        from scdash import config, daylight, refdata
        from scdash.names import LocationNames
        cls.DL, cls.private = daylight, Path(config.DATA_DIR)
        cls.sites = refdata.RefData().day_sites(LocationNames.load(config.REFERENCE_DIR / "locations.json"))

    def test_nothing_of_the_users_is_opened(self):
        folder = str(self.private).lower().replace("\\", "/")
        self.assertTrue(folder.endswith("dashboard/data"))
        self.assertTrue(any(p.endswith("daylight.json") for p in OPENED), "the watch works")
        self.assertEqual([p for p in OPENED if p.lower().replace("\\", "/").startswith(folder)], [])
        self.assertEqual([p for p in OPENED if p.endswith((".jsonl", "Game.log", "Data.p4k"))], [])

    def test_its_shape(self):
        meta = json.loads((pages.ROOT / "dashboard" / "reference" / "daylight.json").read_text(encoding="utf-8"))["_meta"]
        self.assertEqual(list(self.data), ["schema", "build", "catalog", "clocks"])
        self.assertEqual((self.data["schema"], self.data["build"]), (1, {"version": meta["build"], "change": meta["change"]}))
        self.assertEqual(self.data["catalog"], json.loads(self.DL.catalog(self.sites)[0]))
        self.assertEqual([len(self.data["catalog"]["bodies"]), sum(len(b["places"]) for b in self.data["catalog"]["bodies"])], [27, 1166])

    def test_every_bodys_clock_is_as_it_stands_with_nothing_seen(self):
        self.assertEqual(set(self.data["clocks"]), {b["key"] for b in self.data["catalog"]["bodies"]})
        for key, c in self.data["clocks"].items():
            self.assertEqual(c["shift_ms"], 0, key)
            self.assertIn(c["trust"]["state"], ("worked_out", "unchecked"), key)
            self.assertEqual(c["trust"], self.DL.trust(self.DL.judge((), self.sites, key, self.data["build"]["change"])))

    def test_the_same_sources_give_the_same_bytes(self):
        self.assertEqual(pages.pages(), self.made)


class ThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = (pages.DOCS / "daylight" / "index.html").read_text(encoding="utf-8")
        cls.script = re.search(r"<script>(.*?)</script>", cls.text, re.S)[1]
        cls.style = re.search(r"<style>(.*?)</style>", cls.text, re.S)[1]

    def test_the_policy_stands_first_and_holds_this_script_and_this_style_alone(self):
        sha = lambda s: base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode("ascii")
        self.assertIn('<head>\n<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'sha256-%s\'; style-src \'sha256-%s\'; img-src data:; base-uri \'none\'; form-action \'none\'">\n'
                      % (sha(self.script), sha(self.style)), self.text)
        self.assertEqual(self.text.count("Content-Security-Policy"), 1)

    def test_no_word_in_the_script_that_sends_or_keeps(self):
        for word in ("fetch(", "EventSource", "XMLHttpRequest", "WebSocket", "sendBeacon", "import(", "cookie", "localStorage", "sessionStorage", "indexedDB", "eval(", "Worker("):
            self.assertNotIn(word, self.script)

    def test_nothing_from_elsewhere_and_no_inline_style_or_handler(self):
        page = self.text.replace(self.script, "").replace(self.style, "")
        page = re.sub(r'<script type="application/json" id="data">.*?</script>', "", page, flags=re.S)
        self.assertEqual({u[:5] for u in re.findall(r'(?:href|src|action|data)="([^"]*)"', page)}, {"data:"})
        self.assertNotRegex(page, r"<(?:img|iframe|object|embed|form|base)\b|\sstyle=|\son[a-z]+=|@import|https?://")
        self.assertNotRegex(self.style, r"@import|url\(")
        self.assertEqual(self.text.count("<script"), 2)

    def test_its_words(self):
        for part in ('<html lang="en-US">', '<meta charset="utf-8">', "<title>Daylight on every planet and moon · Star Citizen</title>", '<meta name="description" content="Is it light', "color-scheme:light dark;"):
            self.assertIn(part, self.text)
        self.assertEqual(sorted(re.findall(r'<symbol id="i-([a-z]+)"', self.text)), ["check", "clock", "down", "find", "x"])
        self.assertNotRegex(self.text, r"(?i)[\\/]users[\\/]|appdata")

    def test_the_data_cannot_end_its_element(self):
        data = re.search(r'<script type="application/json" id="data">(.*?)</script>', self.text, re.S)[1]
        self.assertNotIn("<", data)
        self.assertEqual(json.loads(data), pages.daylight_data())
        self.assertEqual(pages.as_json({"a": "</script>"}), '{"a":"\\u003c/script>"}')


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
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pages, "DOCS", Path(d)):
            def run(what):
                out = []
                return pages.main([what], out.append), "\n".join(out)
            page = Path(d) / "daylight" / "index.html"
            code, says = run("check")
            self.assertEqual((code, page.exists()), (10, False), "check writes nothing")
            self.assertIn("index.html would change", says)
            code, says = run("build")
            size = page.stat().st_size
            self.assertEqual(code, 0)
            self.assertIn("%d bytes" % size, says)
            self.assertEqual([p.name for p in page.parent.iterdir()], ["index.html"], "no temporary file is left")
            self.assertEqual(run("check"), (0, "current"))
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), [".gitattributes", ".nojekyll", "daylight"])
            was = page.stat().st_mtime_ns
            code, says = run("build")
            self.assertEqual((code, page.stat().st_mtime_ns), (0, was), "one that is current is left alone")
            self.assertIn("unchanged", says)
            page.write_bytes(page.read_bytes().replace(b"Light", b"Dark", 1))
            self.assertEqual(run("check")[0], 10)


if __name__ == "__main__":
    unittest.main()
