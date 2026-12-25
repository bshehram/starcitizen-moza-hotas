"""The page /contracts in a real browser (task T1173): the choices, the search, what an opened row says, the address, the links.
What is true of every page is test_page_alone.py's; what the page holds is tools/test_pages_contracts.py's.

What a choice or an address must show is worked out here from the page's own data, way by way (`fits`), and compared row for row.
"""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import alone_page as A

pages = A.pages
FILL = {"a name": "Kelto Ames", "a place": "Rust Hollow", "a ship": "Drake Cutter", "what to guard": "Fuel Tanks", "a number": "4471"}
SHOWN = "Array.from(document.querySelectorAll('[data-id]'), (n) => n.dataset.id)"
TYPE = """((all) => { const i = document.querySelector(".bar__find input"); return all.map((t) => {
  i.value = t; i.dispatchEvent(new Event("input", { bubbles: true })); const n = document.querySelectorAll("[data-id]");
  return [n.length, n.length ? n[0].dataset.id : null, n.length > 1 ? n[1].dataset.id : null]; }); })(%s)"""


def ways(r):
    shared = {k: v for k, v in r.items() if k not in ("id", "title", "giver", "pay", "goods", "ways")}
    return [{**shared, **w} for w in r.get("ways", [{}])]


class Contracts(A.Page):
    name = "contracts"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        html = (pages.DOCS / cls.name / "index.html").read_text(encoding="utf-8")
        cls.data = cls.data_in(html)
        cls.rows = cls.data["rows"]
        cls.by = {r["id"]: r for r in cls.rows}

    @staticmethod
    def data_in(html):
        return json.loads(re.search(r'<script[^>]*id="data"[^>]*>(.*?)</script>', html, re.S)[1])

    def shown(self):
        """The ids of every row in the list, all of them: "Show 50 more" is pressed until it is gone."""
        self.js("(() => { for (let k = 0; k < 40; k++) { const b = document.querySelector('.ct-more2:not(.ct-all)'); if (!b) return; b.click(); } })()")
        return self.js(SHOWN)

    def fits(self, giver=None, gives=None, **want):
        """The ids of the titles with one way that meets all of `want`, and {what is asked: how many more fit but for that one
        thing, which their files do not say}."""
        lists, sure, maybe = self.data["lists"], set(), {k: set() for k in ("in", "how", "law") if k in want}
        for r in self.rows:
            if giver is not None and r.get("giver") != giver:
                continue
            for w in ways(r):
                ok = all(w.get(k) == v for k, v in want.items() if k not in maybe)
                got = {self.data["names"][i][1] or self.data["names"][i][0] for e in w.get("blueprints", ()) for i in lists[e[0]]["names"]}
                ok = ok and (gives is None or (bool(got) if gives == "any" else gives in got))
                no = [k for k in maybe if not (want[k] in w.get("in", ()) if k == "in" else w.get(k) == want[k])]
                if ok and not no:
                    sure.add(r["id"])
                elif ok and len(no) == 1 and no[0] not in w:
                    maybe[no[0]].add(r["id"])
        return sure, {k: len(v - sure) for k, v in maybe.items() if v - sure}


class Search(Contracts):
    def test_every_title_typed_whole(self):
        """With an invented name in each gap the title itself comes first, for every one of them, as it is written and in capitals;
        two are the same words ("Green light on {a place}" and "{a name}"), and both show."""
        self.open()
        said = [re.sub(r"\{([^}]*)\}", lambda m: FILL[m[1]], r["title"]) for r in self.rows]
        for texts in (said, [t.upper() for t in said]):
            bad = []
            for r, (n, first, second) in zip(self.rows, self.js(TYPE % json.dumps(texts))):
                if not n or self.by[first]["title"] != r["title"]:
                    bad.append((r["title"], first and self.by[first]["title"], second and self.by[second]["title"]))
            self.assertLessEqual({b[0] for b in bad}, {"Green light on {a name}", "Green light on {a place}"}, bad[:5])
            self.assertLessEqual(len(bad), 1)

    def test_what_is_typed(self):
        self.open()
        first = lambda text, n=2: (self.find(text), self.js(SHOWN)[:n])[1]      # noqa: E731
        self.assertEqual(first("chase down kelto ames"), ["chase-down"])
        self.assertEqual(first("Verified Bounty: Kelto Ames | High-Risk Target"), ["verified-bounty-high-risk-target", "verified-bounty"])
        self.assertEqual(self.by[first("kelto ames cant escape", 1)[0]]["title"], "{a name} Can't Escape")
        self.assertIn("chase-down", first("chase d", 60))
        self.assertTrue(all("help" in self.by[i]["title"].lower() for i in first("needs help", 1)))
        words = first("down chase", 60)
        self.assertEqual(words[0], "chase-down", "the words of a title in another order")
        self.find("zzz")
        self.assertEqual((self.js(SHOWN), "Type the words around it." in self.js("document.querySelector('.view').innerText")), ([], True))
        self.find("")
        self.assertGreater(self.js("document.querySelectorAll('.ct-co').length"), 30, "the letters gone, the companies are back")

    HITS = "Array.from(document.querySelectorAll('.ct-hit'), (n) => [n.querySelector('.ct-hit__n').textContent, (n.querySelector('.ct-hit__s') || {}).textContent || ''])"

    def test_the_lines_above_the_titles(self):
        """A company, a place, a kind, a job and a blueprint whose names the letters fit; each says how many titles it has, pressed
        so many are there. Four blueprints, and the others behind a line of their own; a finish when its own words were typed."""
        self.open()
        for text, name in (("pyro", "Pyro"), ("salv", "Salvage"), ("ship bounty", "Ship bounty"), ("adagio", "Adagio Holdings"), ("p6", "P6-LR Sniper Rifle")):
            with self.subTest(text):
                self.find(text)
                n = re.search(r"([\d,]+) titles?", next(s for hit, s in self.js(self.HITS) if hit == name))[1]
                self.press(".ct-hit", name)
                self.assertEqual((self.js("document.querySelector('.ct-title').textContent"), str(len(self.shown()))), (name, n))
                self.open()
        self.find("rifle")
        self.assertEqual(sum("give" in s for _, s in self.js(self.HITS)), 4)
        more = int(re.match(r"(\d+) more blueprints", self.js(self.HITS)[-1][0])[1])
        self.press(".ct-hit--rest")
        self.assertEqual(sum("give" in s for _, s in self.js(self.HITS)), 4 + more)
        name = next(n for n, i in self.data["names"] if i == "model-k2-rifle" and '"' in n)      # one finish of several
        self.find(re.search(r'"(.*?)"', name)[1])
        self.assertIn(name, dict(self.js(self.HITS)))
        self.press(".ct-hit", name)
        at = next(i for i, (n, _) in enumerate(self.data["names"]) if n == name)
        want = {r["id"] for r in self.rows for w in ways(r) if any(at in self.data["lists"][e[0]]["names"] for e in w.get("blueprints", ()))}
        self.assertEqual((set(self.shown()), self.js("document.querySelector('.ct-title').textContent")), (want, name))
        tail = self.js("location.hash")
        self.open(tail)
        self.assertEqual(set(self.shown()), want, "a finish has an address too")

    def test_a_company_and_a_blueprint_as_lines(self):
        """Pressed it is set and the letters go. What was set stays beside it, but not when that would leave nothing."""
        self.open("#in=nyx")
        self.find("citizens")
        self.assertEqual(self.js("document.querySelectorAll('.ct-hit').length"), 1)
        self.press(".ct-hit", "Citizens for Prosperity")
        self.assertEqual(self.js("location.hash"), "#by=citizens-for-prosperity&in=nyx")
        self.open("#in=stanton&kind=mining")
        self.find("citizens")
        self.press(".ct-hit", "Citizens for Prosperity")
        me = next(i for i, g in enumerate(self.data["givers"]) if g["id"] == "citizens-for-prosperity")
        self.assertEqual(self.js("document.querySelector('.bar__find input').value"), "")
        self.assertEqual(set(self.shown()), self.fits(giver=me)[0])
        self.assertEqual(self.js("location.hash"), "#by=citizens-for-prosperity")
        for text in ("p6-lr", "P6LR", "p6 lr sniper"):
            self.find(text)
            self.assertTrue(self.js("document.querySelector('.ct-hit').textContent").startswith("P6-LR Sniper Rifle"), text)

    def test_a_letter_is_quick(self):
        """The longest of 40 letters typed, the search and the list drawn (30 ms is the aim; a PC at work gets more room here)."""
        self.open()
        took = self.js("""(() => { const i = document.querySelector(".bar__find input"), t = "verified bounty kelto ames high risk targe", out = [];
          for (let k = 1; k <= t.length; k++) { const at = performance.now(); i.value = t.slice(0, k); i.dispatchEvent(new Event("input", { bubbles: true })); out.push(performance.now() - at); }
          return out.sort((a, b) => a - b); })()""")
        print("\n  a letter of the search: %.0f ms the middle one, %.0f ms the longest" % (took[len(took) // 2], took[-1]), file=sys.stderr)
        self.assertLess(took[len(took) // 2], 100)


class Choices(Contracts):
    def test_one_way_meets_all_of_it(self):
        """Each choice, and several together: the titles with ONE way that meets them all, and no other."""
        combat = next(k for k in self.data["kinds"] if k["kind"] == "combat")
        for tail, want in (("#in=pyro&gives=any", {"in": "Pyro", "gives": "any"}), ("#kind=combat", {"kind": "combat"}), ("#kind=combat&job=ship-bounty", {"kind": "combat", "job": "Ship bounty"}),
                           ("#how=foot", {"how": "On foot"}), ("#how=vehicle", {"how": "In a vehicle"}), ("#law=unlawful&in=nyx", {"law": "Unlawful", "in": "Nyx"}),
                           ("#how=ship&law=lawful&in=stanton&kind=combat&gives=any", {"how": "In a ship", "law": "Lawful", "in": "Stanton", "kind": "combat", "gives": "any"})):
            with self.subTest(tail):
                self.open(tail)
                sure, maybe = self.fits(**want)
                self.assertEqual(set(self.shown()), sure)
                words = {"in": "where", "how": "whether on foot or in a ship", "law": "whether it is lawful"}
                said = "%d titles." % len(sure) + "".join(" %d more %s not say %s." % (maybe[k], "does" if maybe[k] == 1 else "do", w) for k, w in words.items() if k in maybe)
                self.assertEqual(self.js("document.querySelector('.ct-say').textContent"), said)
        self.assertTrue(combat["n"])
        both = self.fits(**{"in": "Pyro"})[0] & self.fits(gives="any")[0]
        self.assertGreater(len(both - self.fits(**{"in": "Pyro", "gives": "any"})[0]), 0, "there are titles that a careless filter would show: this test can fail")

    def test_the_order_without_a_search(self):
        """Company by company, those of none last; inside one the lowest rank first, those without one last; then by title."""
        self.open("#kind=combat")
        low = lambda r: min((w["step"] for w in ways(r) if "step" in w), default=99)      # noqa: E731
        ids = self.shown()
        key = lambda i: (self.by[i].get("giver", 99), low(self.by[i]), self.rows.index(self.by[i]))      # noqa: E731
        self.assertEqual(ids, sorted(ids, key=key))

    def test_the_number_beside_a_choice(self):
        """What would be left with it and with all else that is set: pressed, so many are."""
        self.open("#in=pyro&gives=any")
        for word in ("Unlawful", "On foot", "Combat"):
            n = self.js("Array.from(document.querySelectorAll('.bar__panel button')).find((b) => b.textContent.startsWith(%s)).textContent.match(/([\\d,]+)$/)[1]" % json.dumps(word))
            self.press(".bar__panel button", word)
            self.assertEqual(str(len(self.shown())), n, word)
        self.press(".bar__panel button", "Unlawful")
        self.assertNotIn("law=", self.js("location.hash"), "pressed again it is taken off")
        for word in ("Stanton", "Nyx"):
            n = self.js("Array.from(document.querySelectorAll('.ct-where label')).find((b) => b.textContent.startsWith(%s)).textContent.match(/([\\d,]+)$/)[1]" % json.dumps(word))
            self.press(".ct-where label", word)
            self.assertEqual((str(len(self.shown())), "in=" + word.lower() in self.js("location.hash")), (n, True))

    def test_the_picker_of_a_phone(self):
        """It stays open while things are picked and says how many there are; "Show ... titles" closes it, at the top of the list, and
        so does its button, though the page stood deep in another list when it was opened."""
        self.page.size(390, 844)
        self.addCleanup(self.page.size, 1280, 900)
        up = "document.querySelector('.ct').getBoundingClientRect().top"
        is_open = "document.querySelector('.bar').classList.contains('is-open')"
        for way_out in (".ct-done", ".bar__at"):
            with self.subTest(way_out):
                self.open("#kind=combat")
                self.js("window.scrollTo(0, 3000)")
                self.press(".bar__at")
                self.press(".bar__panel button", "Unlawful")
                self.press(".bar__panel button", "On foot")
                n = len(self.fits(kind="combat", law="Unlawful", how="On foot")[0])
                self.assertEqual(self.js("[%s, document.querySelector('.ct-done').textContent]" % is_open), [True, "Show %d titles" % n])
                self.press(way_out)
                self.assertFalse(self.js(is_open))
                self.assertAlmostEqual(self.js(up), 0, delta=1)
                self.assertEqual(self.js("Array.from(document.querySelectorAll('.ct-set')).filter((n) => n.offsetWidth).map((n) => n.textContent)"), ["On foot", "Unlawful"])
        self.open("#by=citizens-for-prosperity")
        self.press(".ct-set", "Citizens for Prosperity")
        self.assertGreater(self.js("document.querySelectorAll('.ct-co').length"), 30, "what is set is taken off by its name")

    def test_words_that_have_no_room(self):
        """The empty search says less beside a long job, and with letters twice as large; there the head's link stands clear of the name."""
        self.addCleanup(self.page.size, 1280, 900)
        self.addCleanup(self.page.call, "Page.setFontSizes", {"fontSizes": {"standard": 16, "fixed": 13}})
        said = "document.querySelector('.bar__find input').placeholder"
        for size, letters, tail, words in (((390, 844), 16, "", "Find a title or company"), ((390, 844), 16, "#job=courier-with-a-ship-fight", "Find a title"), ((320, 640), 16, "#job=courier-with-a-ship-fight", "Find"), ((320, 640), 32, "", "Find a title"),
                                           ((1280, 900), 16, "#job=courier-with-a-ship-fight", "Find a title or company")):
            with self.subTest(size=size, letters=letters, at=tail):
                self.page.size(*size)
                self.page.call("Page.setFontSizes", {"fontSizes": {"standard": letters, "fixed": 13}})
                self.open(tail)
                self.assertEqual(self.js(said), words)
                box = lambda css: self.js("(() => { const b = document.querySelector('%s').getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; })()" % css)      # noqa: E731
                name, more = box(".pg__t"), box(".pg__more")
                self.assertTrue(more[0] >= name[2] or more[1] >= name[3], (name, more))

    def test_nothing_for_all_that_is_set(self):
        """Each of them has its way off, and leads to titles again."""
        self.open("#kind=mining&law=unlawful&in=nyx")
        self.assertEqual(self.js("[document.querySelectorAll('[data-id]').length, Array.from(document.querySelectorAll('.ct-none button'), (n) => n.textContent)]"), [0, ["Mining", "Nyx", "Unlawful"]])
        self.press(".ct-none button", "Mining")
        self.assertEqual(set(self.shown()), self.fits(**{"law": "Unlawful", "in": "Nyx"})[0])


class Address(Contracts):
    OPEN = "Array.from(document.querySelectorAll('[data-id]')).filter((n) => n.querySelector('[aria-expanded=true]')).map((n) => n.dataset.id)"

    def test_every_address(self):
        """A row's, open and in view; a company's; a blueprint's; the choices, with a row before them or not; and a part not known is passed over."""
        cfp = next(i for i, g in enumerate(self.data["givers"]) if g["id"] == "citizens-for-prosperity")
        self.open("#chase-down")
        self.assertEqual(self.js(self.OPEN), ["chase-down"])
        self.assertTrue(self.js("(() => { const b = document.querySelector('[data-id=chase-down]').getBoundingClientRect(); return b.top > -1 && b.top < innerHeight; })()"))
        self.open("#by=citizens-for-prosperity")
        self.assertEqual(set(self.shown()), self.fits(giver=cfp)[0])
        self.open("#by=no-company")
        self.assertEqual(len(self.shown()), sum("giver" not in r for r in self.rows))
        if any(n[1] for n in self.data["names"]):
            self.open("#by=citizens-for-prosperity&gives=p6-lr-sniper-rifle")
            got = self.shown()
            self.assertEqual(set(got), self.fits(giver=cfp, gives="p6-lr-sniper-rifle")[0])
            self.assertTrue(got)
        self.open("#verified-bounty-high-risk-target&kind=combat&law=lawful&nonsense=1&how=swim")
        self.assertEqual(self.js(self.OPEN), ["verified-bounty-high-risk-target"])
        self.assertEqual(set(self.shown()), self.fits(kind="combat", law="Lawful")[0])
        self.open("#no-such-contract")
        self.assertGreater(self.js("document.querySelectorAll('.ct-co').length"), 30)
        self.open("#chase-down&kind=mining")
        self.assertEqual(self.js("[%s, location.hash]" % self.OPEN), [["chase-down"], "#chase-down"], "the title was meant, not what it is not")

    def test_a_title_alone(self):
        """Opened from its address it stands alone; closed it stays there; "All companies" is the way on."""
        self.open("#chase-down")
        self.press("[data-id=chase-down] button")
        self.assertEqual(self.js("[%s, %s, location.hash]" % (SHOWN, self.OPEN)), [["chase-down"], [], ""])
        self.press(".ct-more2", "All companies")
        self.assertGreater(self.js("document.querySelectorAll('.ct-co').length"), 30)

    def test_the_ways_that_give_it_first(self):
        """Asked for one blueprint, an opened title shows the ways that give it before those that do not."""
        names, lists = self.data["names"], self.data["lists"]
        for r in self.rows:
            ids = [{names[i][1] for e in w.get("blueprints", ()) for i in lists[e[0]]["names"]} for w in r.get("ways", ())]
            only = next((x for x in (ids[-1] - ids[0] if ids else ()) if x), None)
            if only:
                break
        else:
            self.skipTest("the blueprints' page is not in this build: its ids are asked for")
        self.open("#%s&gives=%s" % (r["id"], only))
        first = self.js("document.querySelector('[data-id=%s] .ct-way').innerHTML.includes(%s)" % (r["id"], json.dumps("#" + only)))
        self.assertTrue(first, "%s in %s" % (only, r["title"]))

    def test_loaded_again(self):
        """The same choices, the same row open, the page scrolled where it stood; also deep below the first fifty rows."""
        self.page.size(390, 844)
        self.addCleanup(self.page.size, 1280, 900)
        for press in ("at().querySelector('button').click();", ""):      # with a row open down there, and with none
            with self.subTest(open=bool(press)):
                self.open("#kind=combat")
                self.shown()
                self.js("(() => { const at = () => document.querySelectorAll('[data-id]')[120]; %s window.scrollTo(0, at().getBoundingClientRect().top + scrollY - 200); })()" % press)
                self.page.pump(0.7)
                was = self.js("[location.hash, Math.round(scrollY), %s]" % self.OPEN)
                self.assertGreater(was[1], 3000)
                self.page.call("Page.reload")
                self.page.pump(0.5)
                self.assertTrue(self.page.wait("document.readyState === 'complete' && !!document.querySelector('[data-id]')", 10))
                now = self.js("[location.hash, Math.round(scrollY), %s]" % self.OPEN)
                self.assertEqual((now[0], now[2]), (was[0], was[2]))
                self.assertAlmostEqual(now[1], was[1], delta=2)

    def test_several_open(self):
        """The pressed one stays where the finger is; the address names them all, and brings them back; one closed from deep inside
        leaves its line right under the bar, and the page still."""
        self.page.size(390, 844)
        self.addCleanup(self.page.size, 1280, 900)
        self.open("#kind=combat")
        ids = self.js(SHOWN)
        top = "document.querySelectorAll('[data-id]')[%d].getBoundingClientRect().top"
        for i in (30, 34):
            y = self.js("(() => { const n = document.querySelectorAll('[data-id]')[%d]; n.scrollIntoView({ block: 'center' }); const y = n.getBoundingClientRect().top; n.querySelector('button').click(); return [y, %s]; })()" % (i, top % i))
            self.assertAlmostEqual(y[0], y[1], delta=1)
        self.assertEqual(self.js("[%s, location.hash]" % self.OPEN), [[ids[30], ids[34]], "#%s&also=%s&kind=combat" % (ids[34], ids[30])])
        self.open(self.js("location.hash"))
        self.assertEqual(self.js(self.OPEN), [ids[30], ids[34]])
        self.assertAlmostEqual(self.js(top % 34), 60, delta=1)
        self.js("window.scrollBy(0, document.querySelectorAll('[data-id]')[34].offsetHeight - 200)")
        self.page.pump(0.2)
        self.assertAlmostEqual(self.js("document.querySelectorAll('[data-id]')[34].firstChild.getBoundingClientRect().top"), 60, delta=1, msg="its line stays in reach")
        self.press("[data-id='%s'] button" % ids[34])
        self.page.pump(0.2)
        self.assertEqual(self.js(self.OPEN), [ids[30]])
        self.assertAlmostEqual(self.js(top % 34), 60, delta=1)


class Opened(Contracts):
    LINKS = "Array.from(document.querySelectorAll('.ct-bp > *'), (n) => [n.textContent, n.getAttribute('href')])"

    def made(self, change):
        """This page with other data in it, in a file of its own: `change(data)`; opened by `self.open`."""
        html = (pages.DOCS / self.name / "index.html").read_text(encoding="utf-8")
        data = self.data_in(html)
        html = change(data, html) or html
        text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "index.html"
        self.addCleanup(setattr, self, "file", None)
        self.file.write_text(re.sub(r'(<script[^>]*id="data"[^>]*>).*?(</script>)', lambda m: m[1] + text + m[2], html, count=1, flags=re.S), encoding="utf-8")

    def test_no_row_says_a_word_of_the_machine(self):
        """Every title opened: no "null", "undefined", "NaN", no brace, no token, and each says something."""
        self.open("#in=nyx")
        self.js("history.replaceState = () => {}")             # a thousand addresses in a second: the browser would say so in its log
        got = self.js("""((ids) => { const out = [], bad = /null|undefined|NaN|[{}]|~mission|\\[object/; const i = document.querySelector(".bar__find input");
          for (const [id, title] of ids) {
            i.value = title; i.dispatchEvent(new Event("input", { bubbles: true }));
            const li = document.querySelector('[data-id="' + id + '"]');
            if (!li) { out.push([id, "not found by its title"]); continue; }
            li.querySelector("button").click();
            const t = document.querySelector('[data-id="' + id + '"]').textContent;
            if (bad.test(t)) out.push([id, t.match(bad)[0]]);
          } return out; })(%s)""" % json.dumps([[r["id"], r["title"].replace("{", "").replace("}", "")] for r in self.rows]))
        self.assertEqual(got[:10], [])

    def test_every_way_is_said(self):
        """Ways that differ in one thing alone share a block. Over all titles: each way stands in one block, a block says no pairing
        that is not offered and joins none that lacks a fact with one that has it, and what a way says is in its block, or in what
        holds for all."""
        many = [r for r in self.rows if "ways" in r]
        self.open("#in=nyx")
        self.js("history.replaceState = () => {}")
        got = self.js("""((ids) => { const i = document.querySelector(".bar__find input");
          return ids.map(([id, title]) => {
            i.value = title; i.dispatchEvent(new Event("input", { bubbles: true }));
            const at = () => document.querySelector('[data-id="' + id + '"]');
            at().querySelector("button").click();
            const more = at().querySelector(".ct-more1"); if (more) more.click();
            return [Array.from(at().querySelectorAll(".ct-c"), (n) => n.textContent).join(" "), Array.from(at().querySelectorAll(".ct-way"), (n) => [n.dataset.ways, n.textContent])]; }); })(%s)""" % json.dumps([[r["id"], r["title"].replace("{", "").replace("}", "")] for r in many]))
        shared = 0
        for r, (top, blocks) in zip(many, got):
            with self.subTest(r["id"]):
                parts = [([int(i) for i in of.split()], text) for of, text in blocks] or [(list(range(len(r["ways"]))), "")]
                self.assertEqual(sorted(i for of, _ in parts for i in of), list(range(len(r["ways"]))))
                for of, text in parts:
                    pairs = 1
                    for k in {k for w in r["ways"] for k in w} - {"step"}:
                        if k == "in" and ("places" in r or all("places" in r["ways"][i] for i in of)):
                            continue                                       # said by the places
                        said = {json.dumps(r["ways"][i].get(k)) for i in of}
                        self.assertFalse("null" in said and len(said) > 1, k)
                        pairs *= len(said)
                    self.assertEqual(pairs, len(of))
                    shared += len(of) > 1
                    if len(blocks) > 1 and len(of) > 1:
                        self.assertIn("%d ways" % len(of), text)
                    for w in (r["ways"][i] for i in of):
                        words = [x for p in w.get("places", w.get("in", ())) for x in p.split(": ")] + ([w["rank"]] if "rank" in w else []) + (["+{:,}".format(w["rep"])] if "rep" in w else [])
                        words += [str(w[s]["at"]) for s in ("risk", "skill", "mental") if s in w] + ([w["class"]] if "class" in w else [])
                        for e in w.get("blueprints", ()):
                            names = [self.data["names"][i][0] for i in self.data["lists"][e[0]]["names"]]
                            words += names[:1] + (["one of these %d" % self.data["lists"][e[0]]["of"]] if len(names) > 1 else [])
                        for word in words:
                            self.assertIn(word.lower(), (text + " " + top).lower())
        self.assertGreater(shared, 100)

    def test_a_title_is_words_and_never_markup(self):
        def change(data, html):
            data["rows"][0]["title"] = "A <b>Bold</b> <img src=x onerror=alert(1)> Job"
        self.made(change)
        self.open("#" + self.rows[0]["id"])
        self.assertEqual(self.js("[document.querySelectorAll('[data-id] b, [data-id] img').length, document.querySelector('[data-id]').textContent.includes('<b>Bold</b>')]")[1], True)
        self.assertEqual(self.js("document.querySelectorAll('.ct-n b, .ct-n img').length"), 0)

    def test_the_links_to_the_blueprints(self):
        """A blueprint's name is a link to its row, on a page of this build; where that page is not built, plain words and the page whole."""
        one = next(r for r in self.rows if "blueprints" in r and "ways" not in r)
        self.open("#" + one["id"])
        with_page = "blueprints" in pages.SECTIONS
        got = self.js(self.LINKS)
        self.assertTrue(got)
        names = {n: i for n, i in self.data["names"]}
        self.assertEqual({(n, h) for n, h in got}, {(n, "../blueprints/index.html#" + names[n] if with_page and names[n] else None) for n, _ in got})
        way = next(r for r in self.rows if any(len(self.data["lists"][e[0]]["names"]) == 1 for w in r.get("ways", ()) for e in w.get("blueprints", ())))
        self.open("#" + way["id"])
        self.assertGreater(self.js("document.querySelectorAll('.ct-wb a[href*=blueprints]').length"), 0, "one that a way gives is a link at once")
        self.made(lambda data, html: re.sub(r'data-pages="[^"]*"', 'data-pages="daylight contracts"', html))
        self.open("#" + one["id"])
        self.assertEqual({h for _, h in self.js(self.LINKS)}, {None})
        self.made(lambda data, html: data["names"].__setitem__(slice(None), [[n, None] for n, _ in data["names"]]))
        self.open("#" + one["id"])
        self.assertEqual({h for _, h in self.js(self.LINKS)}, {None}, "no ids: no link")


if __name__ == "__main__":
    unittest.main()
