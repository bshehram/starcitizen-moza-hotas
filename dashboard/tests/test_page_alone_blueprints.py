"""docs/blueprints/index.html in a real browser, opened from disk (task T1169): the blueprints on a page of their own.
What is true of every page is in test_page_alone.py; the base class and its helpers in alone_page.py; the data's rules in
tools/test_pages_blueprints.py.

- `Rows`: the list, 50 and 50 more; a row opened, a second beside it, closed; what it says of a choice, a start, a finish, a job.
- `Picks`: kinds, parts, sizes, a material, a giver, "from a contract", alone and together, against the page's own data.
- `Search`: a name, a finish, a material and a giver as lines to press, nothing; the time a letter takes.
- `Address`: every key both ways, a reload with what is set, the open row and the scroll.
- `Look`: the frame's own measure of a page with a row open, something set, the picker open and a search, at every size; what
  stays at the top; where the head and the foot stand; no rule of the dashboard's left out.
- `Contracts`: a giver's link to the page of the contracts, once there is one.
- `Markup`: a name with `<b>` in the data stands as those letters.

Skipped without Edge. Run: `python -m unittest discover -s dashboard/tests -p "test_page_alone_blueprints.py"`.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import alone_page as A
import test_page_alone as F                    # the frame's own measure of a page: LOOK
from alone_page import pages

READ = """(() => {
  const t = (n) => (n ? n.textContent.replace(/\\u00a0/g, " ") : null), all = (css) => Array.from(document.querySelectorAll(css)).filter((n) => n.getClientRects().length);
  return { title: t(all(".bp-title")[0]), say: t(all(".bp-say")[0]), rows: all(".bp-n").map(t), n: document.querySelectorAll(".bp-row").length,
    open: all(".bp-row.is-open .bp-n").map(t), body: t(document.querySelector(".bp-open")), sets: all(".bp-set__n").map(t), lines: all(".bp-hit").map(t),
    none: t(document.querySelector(".bp-none__t")), more: t(document.querySelector(".bp-more")), sizes: all(".bp-sizes .seg__b").map(t), at: location.hash };
})()"""


class _Blueprints(A.Page):
    name, drawn = "blueprints", ".bp-row, .bp-none"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.data = pages.data_of(pages.SECTIONS["blueprints"])

    def open(self, tail=""):
        super().open(tail)
        return self.js(READ)

    def press(self, css, text=""):
        super().press(css, text)
        return self.js(READ)

    def find(self, text):
        super().find(text)
        return self.js(READ)

    def left(self, fit=bool, of=bool):
        """The rows `fit` lets through with a blueprint `of` lets through: (their names in order, how many blueprints)."""
        got = [(r["name"], n) for r in self.data["rows"] if fit(r) for n in [sum(1 for o in r["of"] if of(o))] if n]
        return [g[0] for g in got], sum(g[1] for g in got)


class Rows(_Blueprints):
    def test_fifty_and_fifty_more_by_name(self):
        names, n = self.left()
        at = self.open()
        self.assertEqual((at["title"], at["say"], at["rows"]), ("All blueprints", "%s blueprints, %d models" % (format(n, ","), len(names)), names[:50]))
        self.assertEqual(at["more"], "Show 50 more of %d" % (len(names) - 50))
        self.assertEqual(self.press(".bp-more")["rows"], names[:100])
        self.assertEqual(self.js("document.activeElement.querySelector('.bp-n').textContent"), names[50], "the keyboard goes on at the first new one")

    def test_a_pressed_row_opens_in_its_place_and_two_stand_open(self):
        rows = self.open()["rows"]
        ids = [r["id"] for r in self.data["rows"]]
        self.assertEqual(self.press(".bp-row__b", rows[0])["at"], "#" + ids[0])
        y = "document.querySelectorAll('.bp-row')[4].getBoundingClientRect().top"
        self.js("window.scrollTo(0, 300)")
        was = self.js(y)
        at = self.press(".bp-row__b", rows[4])
        self.assertEqual((at["open"], at["at"]), ([rows[0], rows[4]], "#%s&also=%s" % (ids[4], ids[0])))
        self.assertAlmostEqual(self.js(y), was, delta=1.5)
        at = self.press(".bp-row__b", rows[4])
        self.assertEqual((at["open"], at["at"]), ([rows[0]], "#" + ids[0]))
        at = self.press(".bp-k", "Armor")
        self.assertEqual((at["open"], at["at"]), ([], "#kind=armor"), "another pick closes them")

    def test_what_an_opened_row_says(self):
        for tail, says, not_says in (
                ("#p6-lr-sniper-rifle", ("Taranite", "0.06 SCU", "Hadanite", "1 piece", "Citizens for Prosperity", "Pyro", "from Jr. Contractor", "one of 12", "Finish: Plain", "No contract gives these 3 finishes", "Archangel, Blacklist, Rime"), ("Takes one of",)),
                ("#agni", ("Agricium", "4.28 SCU", "Injector Nozzles", "Better quality improves: integrity"), ("Finish",)),
                ("#aztalan-legs", ("Takes one of these", "No contract of this build gives this blueprint."), ()),
                ("#deluge-module", ("quality 800 or more",), ()),
                ("#field-recon-suit-core", ("Everyone starts with this blueprint.",), ("No contract",))):
            at = self.open(tail)
            with self.subTest(tail=tail):
                self.assertEqual(len(at["open"]), 1)
                self.assertEqual([s for s in says if s not in at["body"]] + [s for s in not_says if s in at["body"]], [], at["body"])

    def test_every_job_line_of_the_row_with_the_most(self):
        r = max(self.data["rows"], key=lambda r: len({j for o in r["of"] for j in o["jobs"]}))
        self.open("#" + r["id"])
        self.assertEqual(self.js("document.querySelectorAll('.bp-j').length"), len({j for o in r["of"] for j in o["jobs"]}))

    def test_no_word_of_money(self):
        self.open()
        self.assertNotRegex(self.js("document.body.textContent").lower(), r"auec|price")


class Picks(_Blueprints):
    def test_alone_and_together(self):
        jobs = self.data["jobs"]
        cooler = lambda r: r["kind"] == "ship components" and r["part"] == "Cooler"
        taranite = lambda r: any(n["what"] == "Taranite" for n in r["needs"])
        cfp = lambda o: any(jobs[j]["giver"] == "Citizens for Prosperity" for j in o["jobs"])
        for tail, fit, of, title in (
                ("#kind=ship-parts", lambda r: r["kind"] == "ship components", bool, "Ship parts"), ("#kind=ship-parts&part=cooler", cooler, bool, "Cooler"), ("#part=cooler", cooler, bool, "Cooler"),
                ("#kind=ship-parts&part=cooler&size=s2", lambda r: cooler(r) and r["size"] == "S2", bool, "Cooler"), ("#uses=taranite", taranite, bool, "Taranite"),
                ("#by=citizens-for-prosperity", bool, cfp, "Citizens for Prosperity"), ("#uses=taranite&by=citizens-for-prosperity&from=contract", taranite, cfp, "Taranite"),
                ("#from=contract", bool, lambda o: o["jobs"], "All blueprints")):
            names, n = self.left(fit, of)
            at = self.open(tail)
            with self.subTest(tail=tail):
                self.assertEqual((at["title"], at["rows"]), (title, names[:50]))
                self.assertRegex(at["say"], r"\b%s blueprint.*, %d model" % (format(n, ","), len(names)))

    def test_pressed(self):
        self.open()
        at = self.press(".bp-k", "Ship parts")
        self.assertEqual((at["title"], at["at"], at["sizes"][0]), ("Ship parts", "#kind=ship-parts", "Any size"))
        self.assertEqual(self.press(".bp-k", "Cooler")["at"], "#kind=ship-parts&part=cooler")
        self.assertRegex(self.press(".bp-sizes input:not(:checked)")["at"], r"^#kind=ship-parts&part=cooler&size=s\d$")
        at = self.press(".bp-k", "Armor")
        self.assertEqual((at["at"], at["sizes"]), ("#kind=armor", []), "a size goes with its kind")
        self.assertEqual(self.press(".bp-con input:not(:checked)")["at"], "#kind=armor&from=contract")

    def test_with_a_giver_set_no_switch_asks_for_a_contract(self):
        seen = "[...document.querySelectorAll('.bp-bar, .bp-con, .bp-sizes')].map((n) => n.getClientRects().length > 0)"
        for tail, want in (("", [True, True, False]), ("#by=citizens-for-prosperity", [False, False, False]), ("#by=headhunters&kind=ship-weapons", [True, False, True])):
            with self.subTest(tail=tail):
                self.open(tail)
                self.assertEqual(self.js(seen), want, "the line, the contract's switch, the sizes")

    def test_nothing_together_has_its_ways_back(self):
        gadgets = {n["what"] for r in self.data["rows"] if r["kind"] == "gadgets" for n in r["needs"]}
        m = next(m for m in self.data["materials"] if m["name"] not in gadgets)
        self.open()
        self.js("location.hash = '#kind=gadgets&uses=%s'" % m["id"])
        self.assertTrue(self.page.wait("!!document.querySelector('.bp-none')", 3), "an address changed by hand is followed")
        self.assertEqual(self.js(READ)["none"], "None of these needs %s." % m["name"])
        self.assertGreater(self.press(".bp-none .pbtn", "All kinds")["n"], 0)


class Search(_Blueprints):
    def test_each_kind_of_hit(self):
        self.open()
        for text, first in (("agni", ["Agni"]), ("P6-LR", ["P6-LR Sniper Rifle", "P6-LR Magazine (8 cap)"]), ("p6lr", ["P6-LR Sniper Rifle", "P6-LR Magazine (8 cap)"]), ("karna", ["Karna Rifle", "Karna Rifle Battery (35 cap)"]),
                            ("sniper ri", ["A03 Sniper Rifle"]), ("  AGNI ", ["Agni"])):
            self.assertEqual(self.find(text)["rows"][:len(first)], first, text)
        n = next(m["n"] for m in self.data["materials"] if m["name"] == "Taranite")
        self.assertEqual(self.find("taran")["lines"], ["Taranite%d blueprints need it" % n])
        at = self.press(".bp-hit", "Taranite")
        self.assertEqual((at["at"], at["sets"], at["title"]), ("#uses=taranite", ["Taranite"], "Taranite"))
        self.assertEqual(self.js("document.querySelector(%s).value" % json.dumps(self.search)), "")
        self.assertRegex(self.find("citizens")["lines"][0], r"^Citizens for Prosperitygives \d+ blueprints$")
        self.assertEqual(self.press(".bp-hit", "Citizens")["at"], "#uses=taranite&by=citizens-for-prosperity")
        self.assertEqual(self.press(".bp-set", "Taranite")["at"], "#by=citizens-for-prosperity")

    def test_what_is_picked_is_pale_and_the_heads_are_gone_while_it_rules(self):
        self.open("#kind=armor")
        look = "[getComputedStyle(document.querySelector('.bp-k.is-on')).boxShadow.split('inset').length - 1, document.querySelector('.bp-cols').getClientRects().length, document.querySelector('.bp-h').getClientRects().length]"
        self.assertEqual(self.js(look), [2, 1, 1])
        self.find("agni")
        self.assertEqual(self.js(look), [1, 0, 0])
        self.assertEqual(self.press(".bp-k", "Armor")["title"], "Armor", "pressed, it is back at once")
        self.assertEqual(self.js(look), [2, 1, 1])

    def test_a_finish(self):
        """The line speaks of the finish that was typed, and in the opened row what gives it stands first, marked."""
        self.open()
        r, o = next((r, o) for r in self.data["rows"] if len(r["of"]) > 2 for o in r["of"][1:]
                    if o["jobs"] and {j for x in r["of"] for j in x["jobs"]} - set(o["jobs"]) and min(o["jobs"]) > min(j for x in r["of"] for j in x["jobs"]))
        self.assertIn(r["name"], self.find(r["name"] + " " + o["finish"])["rows"])
        line = self.js("Array.from(document.querySelectorAll('.bp-row')).find((n) => n.querySelector('.bp-n').textContent === %s).textContent" % json.dumps(r["name"]))
        self.assertIn("Finish: " + o["finish"], line)
        self.assertNotIn("finishes", line)
        self.assertIn("No contract", self.no_job())
        self.press(".bp-row__b", r["name"])
        hit = self.js("Array.from(document.querySelectorAll('.bp-j')).map((n) => !!n.querySelector('.is-hit'))")
        self.assertEqual(hit, sorted(hit, reverse=True))
        self.assertEqual((sum(hit), len(hit) > sum(hit)), (len(o["jobs"]), True))

    def no_job(self):
        """The line of a row found by a finish that no contract gives, though one gives another of its finishes; the search is put back."""
        was = self.js("document.querySelector(%s).value" % json.dumps(self.search))
        r, o = next((r, o) for r in self.data["rows"] for o in r["of"] if o["finish"] and not o["jobs"] and not o["start"] and any(x["jobs"] for x in r["of"]))
        self.find(r["name"] + " " + o["finish"])
        line = self.js("Array.from(document.querySelectorAll('.bp-row')).find((n) => n.querySelector('.bp-n').textContent === %s).textContent" % json.dumps(r["name"]))
        self.find(was)
        return line

    def test_nothing(self):
        self.open()
        for text in ("qqqq", "\u2014"):
            at = self.find(text)
            self.assertEqual((at["n"], at["none"]), (0, "Nothing is called \u201c%s\u201d." % text))
        self.assertEqual(self.press(".bp-none .pbtn", "Clear")["n"], 50)

    def test_a_letter_takes_under_30_ms(self):
        self.open()
        took = self.js("""(() => { const i = document.querySelector(%s), out = [];
          for (const w of ["a", "ar", "arm", "armo", "co", "core", "c"]) { i.value = w; const t = performance.now(); i.dispatchEvent(new Event("input", { bubbles: true })); out.push(performance.now() - t); }
          return out.sort((a, b) => a - b); })()""" % json.dumps(self.search))
        self.assertLess(took[len(took) // 2], 30, took)


class Address(_Blueprints):
    def test_a_row_that_what_is_set_leaves_out_was_meant(self):
        at = self.open("#agni&kind=armor")
        self.assertEqual((at["open"], at["title"]), (["Agni"], "All blueprints"))

    def test_two_open_rows(self):
        self.assertEqual(self.open("#karna-rifle&also=agni.p6-lr-sniper-rifle.karna-rifle.nothing")["open"], ["Agni", "Karna Rifle", "P6-LR Sniper Rifle"])
        self.assertEqual(self.open("#karna-rifle&also=agni&kind=personal-weapons")["open"], ["Karna Rifle"], "the second is not among what is set")
        self.assertAlmostEqual(self.js("document.querySelector('.bp-row.is-open').getBoundingClientRect().top"), 0, delta=1.5)

    def test_what_there_is_not_is_left_out(self):
        at = self.open("#nothing&kind=boats&uses=rust&size=s99&by=%")
        self.assertEqual((at["title"], at["open"]), ("All blueprints", []))

    def test_a_reload_keeps_what_is_set_the_row_and_the_scroll(self):
        self.open("#uses=aslarite")
        for _ in range(3):
            self.press(".bp-more")
        name = self.js(READ)["rows"][170]
        self.js("document.querySelectorAll('.bp-row__b')[170].click()")
        self.js("document.querySelector('.bp-row.is-open').scrollIntoView()")
        self.page.pump(0.8)
        was = self.js("[location.hash, Math.round(scrollY)]")
        self.page.call("Page.reload")
        self.page.pump(0.5)
        self.assertTrue(self.page.wait("document.readyState === 'complete' && !!document.querySelector('.bp-open')", 10))
        self.page.pump(0.3)
        self.assertEqual(self.js(READ)["open"], [name])
        now = self.js("[location.hash, Math.round(scrollY)]")
        self.assertEqual(now[0], was[0])
        self.assertAlmostEqual(now[1], was[1], delta=3)

    def test_a_search_puts_what_is_set_out_of_sight_and_back(self):
        self.open("#agni&part=quantum-drive")
        at = self.find("karna rifle")
        self.press(".bp-row__b", at["rows"][0])
        at = self.find("")
        self.assertEqual((at["open"], at["title"], at["at"]), (["Agni"], "Quantum drive", "#agni&kind=ship-parts&part=quantum-drive"), "one opened in the search and not among what is set is let go")

    def test_a_pick_goes_up_to_the_bar(self):
        for size in ((390, 844), (960, 1040), (1280, 900)):
            self.page.size(*size)
            self.open()
            self.js("scrollTo(0, 2000)")
            self.press(".bp-k", "Gadgets")
            with self.subTest(size=size):
                self.assertAlmostEqual(self.js("document.querySelector('.bp').getBoundingClientRect().top"), 0, delta=1.5) if self.js("document.documentElement.scrollHeight > innerHeight + 60") else self.assertGreaterEqual(self.js("document.querySelector('.bp').getBoundingClientRect().top"), 0)
        self.page.size(1280, 900)

    def test_a_reload_shows_as_many_rows_as_were_seen(self):
        """No row is open: the scroll alone says how far the visitor had come."""
        self.open()
        for _ in range(3):
            self.press(".bp-more")
        self.js("document.querySelectorAll('.bp-row')[180].scrollIntoView()")
        self.page.pump(0.8)
        was = self.js("Math.round(scrollY)")
        self.page.call("Page.reload")
        self.page.pump(0.5)
        self.assertTrue(self.page.wait("document.readyState === 'complete' && !!document.querySelector('.bp-row')", 10))
        self.page.pump(0.3)
        self.assertGreater(self.js(READ)["n"], 150)
        self.assertAlmostEqual(self.js("Math.round(scrollY)"), was, delta=3)


class Look(_Blueprints):
    LEFT = {".si > b, .sticks__note,": "every text apart from its neighbors' direction: the names are English",
            "@container page (orientation: portrait) | .seg__b {": "a padding the section's own rule sets again"}

    def test_every_state_at_every_size(self):
        """The frame's loop sees the page as it opens; these are its other faces."""
        self.states(A.SIZES)

    def test_every_state_on_a_phone_without_bahnschrift(self):
        """A phone has not the letters of this PC: the page once more in the next of its stack, which are wider."""
        bare = lambda p, read=pages.read: read(p).replace("Bahnschrift, system-ui,", "system-ui,", 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "x.html"
            with mock.patch.object(pages, "read", bare):
                path.write_text(pages.render(pages.SECTIONS["blueprints"]), encoding="utf-8")
            with mock.patch.object(type(self), "file", path):
                self.states(A.PHONES)

    def states(self, sizes):
        long = "#by=highpoint-wilderness-specialists&uses=recycled-material-composite"
        most = max(self.data["rows"], key=lambda r: len({j for o in r["of"] for j in o["jobs"]}))["id"]
        for tail, after in (("#" + most, None), ("#p6-lr-sniper-rifle&uses=taranite&by=citizens-for-prosperity", None), ("#kind=ship-weapons", None), (long, None), ("#part=underbarrel-attachment", "picker"), ("", "taranite")):
            self.open(tail)
            if after == "taranite":
                self.find(after)
            for at in self.sizes(sizes):
                if after == "picker" and at[:2] in A.PHONES:
                    self.press(".bar__at")
                with self.subTest(tail=tail, after=after, size=at):
                    self.assertEqual(self.js(F.LOOK % json.dumps(at[:2] in A.PHONES)), [])
                    self.assertEqual(self.js(self.OVER), [])
                if after == "picker" and at[:2] in A.PHONES:
                    self.press(".bar__at")

    # words that stand on each other, and words that end before their end where nothing says so
    OVER = r"""(() => {
      const vis = (n) => n.getClientRects().length > 0, out = [], r = (n) => n.getBoundingClientRect();
      for (const p of document.querySelectorAll(".bar, .bp-sets, .bp-kind, .bp-bar, .seg, .bp-h, .bp-hit, .bp-row__b, .bp-id, .bp-w, .bp-needs, .bp-by, .bp-open, .bp-m, .bp-giver__h, .bp-j, .bp-side")) {
        if (!vis(p)) continue;
        const k = Array.from(p.children).filter((n) => vis(n) && !n.matches(".bp-v"));      // the arrow has its own room beside a name
        k.forEach((n, i) => { for (const m of k.slice(0, i)) if (Math.min(r(n).right, r(m).right) - Math.max(r(n).left, r(m).left) > 1 && Math.min(r(n).bottom, r(m).bottom) - Math.max(r(n).top, r(m).top) > 3) out.push(p.className + ": " + m.textContent.slice(0, 20) + " x " + n.textContent.slice(0, 20)); });
      }
      for (const n of document.querySelectorAll(".bp *")) if (vis(n) && !n.matches(".bp-set__n, .bar__atn") && Array.from(n.childNodes).some((c) => c.nodeType === 3 && c.data.trim()) && getComputedStyle(n).display !== "inline" && n.scrollWidth > n.clientWidth + 1) out.push("cut: " + n.className + " " + n.textContent.slice(0, 30));
      return Array.from(new Set(out)).slice(0, 8);
    })()"""

    def test_what_stays_at_the_top_on_a_phone(self):
        """The bar with what is set, and under it the line of the opened row, which closes it from anywhere in it."""
        self.page.size(390, 844)
        self.addCleanup(self.page.size, 1280, 900)
        top = "Math.round(document.querySelector(%r).getBoundingClientRect().top)"
        for tail, high in (("#p6-lr-sniper-rifle", 60), ("#a03-sniper-rifle&uses=taranite", 112)):
            self.open(tail)
            with self.subTest(tail=tail):
                self.assertEqual(self.js("document.querySelector('.bar').offsetHeight"), high)
                self.assertEqual(self.js("scrollBy(0, 150), [%s, %s]" % (top % ".bar", top % ".is-open > .bp-row__b")), [0, high])
                self.press(".is-open > .bp-row__b")
                self.assertAlmostEqual(self.js("document.querySelector('[data-id=%s]').getBoundingClientRect().top" % tail[1:].split("&")[0]), high, delta=1.5, msg="closed from inside, its line comes to stand under the bar")

    def test_the_words_in_the_empty_search_are_whole(self):
        """They are shorter where a kind stands beside them, and on a narrow phone always."""
        words = "(() => { const i = document.querySelector('.bar__find input'); i.value = i.placeholder; const fits = i.scrollWidth <= i.clientWidth; i.value = ''; return [i.placeholder, fits]; })()"
        long, short = ["Find a name or material", True], ["Find", True]
        for tail, want in (("", (short, long, long, long)), ("#part=underbarrel-attachment", (short, short, long, long))):
            self.open(tail)
            for size, w in zip(((320, 640), (390, 844), (844, 390), (1280, 900)), want):
                self.page.size(*size)
                self.page.pump(0.2)
                with self.subTest(tail=tail, size=size):
                    self.assertEqual(self.js(words), w)
        self.page.size(1280, 900)

    def test_the_head_stands_under_the_picker_in_landscape(self):
        self.open()
        where = "(() => { const r = (c) => document.querySelector(c).getBoundingClientRect(), h = r('.bp-h'), b = r('.bar'), m = r('.bp-main'); return [h.right <= m.left, h.top >= b.bottom - 1]; })()"
        for size, left in (((1280, 900), True), ((960, 1040), False), ((1920, 1080), True), ((390, 844), False)):
            self.page.size(*size)
            self.page.pump(0.2)
            self.assertEqual(self.js(where), [left, True], size)
            self.find("agni")
            self.assertEqual(self.js("Array.from(document.querySelectorAll('.bp .frame')).filter((n) => n.getClientRects().length && !n.innerText.trim() && !n.querySelector('input')).length"), 0, "no empty box while a search rules")
            self.find("")
        self.page.size(1280, 900)

    def test_the_foot_keeps_clear_of_the_left_column(self):
        """With the kind of the most parts open and two set, as tall as the left column gets: fixed under it, or in the page's flow."""
        self.open("#kind=personal-weapons")
        self.js("Array.from(document.querySelectorAll('.bp-k')).forEach((n) => { n.hidden = false; })")
        fixed = set()
        for size in ((1792, 896), (1800, 1000), (1920, 1023), (1920, 1024), (1920, 1080), (2560, 1440)):
            self.page.size(*size)
            self.page.pump(0.1)
            at, side, foot, right, left = self.js("(() => { const f = document.querySelector('.ft'), r = f.getBoundingClientRect(), s = document.querySelector('.bp-side').getBoundingClientRect(); return [getComputedStyle(f).position, s.bottom, r.top, r.right, document.querySelector('.bp-main').getBoundingClientRect().left]; })()")
            fixed.add(at)
            if at == "fixed":
                self.assertLessEqual(side, foot, size)
                self.assertLessEqual(right, left + 1, size)
        self.page.size(1280, 900)
        self.assertEqual(fixed, {"fixed", "static"})

    def test_no_rule_of_the_dashboard_is_left_out(self):
        for tail in ("", "#kind=ship-parts&uses=taranite", "#p6-lr-sniper-rifle"):
            self.open(tail)
            self.assertEqual(self.left_out(".bp", self.LEFT), set())
        self.find("qqqq")
        self.assertEqual(self.left_out(".bp", self.LEFT), set())
        self.assertEqual(self.met, set(self.LEFT))


class Contracts(_Blueprints):
    def test_a_link_for_each_giver_once_there_is_a_page_of_them(self):
        """`/contracts` need not be built for this: the page is told which others there are, and so is the test's."""
        def page(there):
            text = pages.render(pages.SECTIONS["blueprints"])
            others = [n for n in pages.SECTIONS if n != "contracts"] + (["contracts"] if there else [])
            out = text.replace('data-pages="%s"' % " ".join(pages.SECTIONS), 'data-pages="%s"' % " ".join(others))
            self.assertIn('data-pages="%s"' % " ".join(others), out)
            return out
        links = "Array.from(document.querySelectorAll('.bp-giver')).map((n) => [n.querySelector('h3').textContent, (n.querySelector('a') || { getAttribute: () => null }).getAttribute('href')])"
        ids = {g["name"]: g["id"] for g in self.data["givers"]}
        for there in (True, False):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp).resolve() / "x.html"
                path.write_text(page(there), encoding="utf-8")
                with mock.patch.object(type(self), "file", path):
                    self.open("#r97-shotgun-magazine-18-cap")
                got = self.js(links)
                self.assertGreater(len(got), 1)
                self.assertEqual(got, [[g, "../contracts/index.html#by=%s&gives=r97-shotgun-magazine-18-cap" % ids[g] if there else None] for g, _ in got])


class Markup(_Blueprints):
    def test_every_text_of_the_data_is_text(self):
        """A row, its finish, its materials and its jobs with markup in them, on a page of the test's own."""
        bad, section = "<b>x</b><img src=x onerror=console.error(1)>", pages.SECTIONS["blueprints"]
        data = pages.data_of(section)
        r = next(r for r in data["rows"] if any(o["jobs"] for o in r["of"]) and len(r["of"]) > 1)
        r["name"] += bad
        r["of"][-1]["finish"] += bad
        for n in r["needs"]:
            n.update({"what": n["what"] + bad, "for": bad})
        for j in {j for o in r["of"] for j in o["jobs"]}:
            data["jobs"][j].update({"giver": bad, "what": bad, "rank": bad})
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pages, "data_of", lambda s: data):
            path = Path(tmp) / "x.html"
            path.write_text(pages.render(section), encoding="utf-8")
            with mock.patch.object(type(self), "file", path):
                at = self.open("#" + r["id"])
            self.assertEqual(self.js("document.querySelectorAll('.bp img, .bp b b, .bp h3 b, .bp-n b').length"), 0)
            self.assertGreaterEqual(at["body"].count(bad), 4)
            self.assertIn(bad, at["open"][0])


if __name__ == "__main__":
    unittest.main()
