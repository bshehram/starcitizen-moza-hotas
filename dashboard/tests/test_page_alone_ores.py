"""docs/ores/index.html in a real browser, opened from disk (tools/pages.py; plan T1160): what is the ores' own. What is true of
every page is test_page_alone.py's.

- `Table`: the ores and their odds at five places and at none, in the order the dashboard's table has, against `catalog.build`;
  the groups' heads, a mode, a sort, an ore's spots and every other place it is found; no tick box, no price and no module.
- `Search`: by a name; by a number off the scanner, whole and while it is typed. `Picker`: every place once, the short names, what
  has nothing for the mode, the button of a phone and of a portrait. `Address`: what stands in it, a reload, one changed by hand.
- `Look`: what the frame's own loop does not measure: nothing over another thing, what stays at the top, the foot, the empty box's words.
- `Rules`: no rule of style.css that dresses the page stands outside the marks.

Skipped without Edge. Run: `python -m unittest discover -s dashboard/tests -p "test_page_alone_ores.py"`.
"""
import json
import re
import time
import unittest

import alone_page as A
from scdash import catalog

pages = A.pages
READ = """(() => { const text = (n, css) => { const x = n.querySelector(css); return x ? x.textContent : null; };
  return Array.from(document.querySelectorAll('.orow')).map((n) => ({ ore: n.dataset.id, here: text(n, '.orow__here'), open: n.classList.contains('orow--open'),
    spots: Array.from(n.querySelectorAll('.bsl__row')).map((x) => [x.querySelector('.bsl__name b').textContent, x.querySelector('.bsl__share').textContent]) })); })()"""
PLACES = ("hurston", "daymar", "pyr6-l1-field", "nyx-i", "aaron-halo")


class _Ores(A.Page):
    name = "ores"
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cat = catalog.build(*pages.sources())                           # the dashboard's own answer, not the page's copy of it
        cls.spots = {x["spot"]: dict(x, system=s["system"]) for s in cls.cat["places"] for g in s["groups"] for x in g["spots"]}

    def at(self, spot):
        self.js("document.querySelector('.oxp__b[data-spot=\"%s\"]').click()" % (spot or ""))

    def mode(self, word):
        self.js("Array.from(document.querySelectorAll('.ox__bar .seg__b')).find((n) => n.textContent.startsWith(%s)).querySelector('input').click()" % json.dumps(word))

    def counts(self):
        return self.js("Array.from(document.querySelectorAll('.ox__bar .seg__b')).map((n) => n.textContent)")

    def heads(self):
        """Each group's head, and the ores that stand under it."""
        return self.js("""(() => { const out = []; for (const n of document.querySelector('.otab__rows').children) { if (n.matches('.ox__hh')) out.push([n.textContent, []]); else if (n.matches('.orow')) (out[out.length - 1] || out[out.push(['', []]) - 1])[1].push(n.dataset.id); } return out; })()""")

    def tap(self, ore):
        self.js("document.querySelector('.orow[data-id=%s] .orow__ore').click()" % json.dumps(json.dumps(ore))[1:-1])

    def say(self):
        """What the search says it found, or null while the chips stand there."""
        return self.js("document.querySelector('.ox__search').hidden ? null : document.querySelector('.ox__found').textContent")

    def order(self, spot, rows=None):
        """The order the table opens in (app.js `oreOpen`): what is there by its share, a ship's ores first; then the rest, the
        rarest first; the ores that spawn nowhere last; ties by name."""
        def key(r):
            at = r["at"].get(spot)
            if not r["pickable"]:
                return (3, 0, r["ore"])
            return (0 if r["mode"] == "Ship" else 1, -at["share"], r["ore"]) if at else (2, -(r["tier_rank"] or -1), r["ore"])
        return sorted(self.cat["ores"] if rows is None else rows, key=key)


class Table(_Ores):
    def test_the_ores_and_their_odds_at_five_places_and_at_none(self):
        self.open()
        for spot in (None, *PLACES, None):
            self.at(spot)
            want = self.order(spot)
            with self.subTest(spot=spot):
                got = self.js(READ)
                text = lambda r: "<1%" if r["at"][spot]["text"] == "0%" else r["at"][spot]["text"]          # there, so never "0%"
                self.assertEqual([(r["ore"], r["here"]) for r in got], [(r["ore"], (text(r) if spot in r["at"] else "") if spot else None) for r in want])
                here = [r for r in want if spot in r["at"]] if spot else want
                self.assertEqual(self.counts(), ["All%d" % len(here)] + ["%s%d" % (m, sum(r["mode"] == m for r in here)) for m in ("Ship", "ROC", "Hand")])
                self.assertTrue(here)

    def test_the_groups(self):
        self.open()
        by = {r["ore"]: r for r in self.cat["ores"]}
        for spot, want in ((None, ["By ship26, the rarest first", "ROC and hand12, by name", "Nowhereno place known in the game’s files"]),
                           ("daymar", ["By ship4, the best odds first", "ROC and hand10, the best odds first", "Not here24, the rarest first", "Nowhereno place known in the game’s files"]),
                           ("aaron-halo", None)):
            self.at(spot)
            got = self.heads()
            if want:
                self.assertEqual([g[0] for g in got], want)
            for head, ores in got:
                with self.subTest(spot=spot, head=head):
                    for r in (by[o] for o in ores):
                        self.assertEqual("Nowhere" if not r["pickable"] else "Not here" if spot and spot not in r["at"] else "By ship" if r["mode"] == "Ship" else "ROC", re.match("Nowhere|Not here|By ship|ROC", head)[0])
        self.assertEqual(self.js("document.querySelector('.ox__name').textContent + '|' + document.querySelector('.ox__say').textContent"), "Aaron Halo|Asteroid belt, Stanton")
        self.press(".otab__cols .colh", "Ore")
        self.assertEqual([g[0] for g in self.heads()], [""], "none once a head was pressed")

    def test_a_mode(self):
        self.open()
        self.at("daymar")
        for word, n in (("Ship", 26), ("ROC", 4), ("Hand", 8), ("All", 39)):
            self.mode(word)
            want = [r["ore"] for r in self.order("daymar") if word in ("All", r["mode"])]
            self.assertEqual(([r["ore"] for r in self.js(READ)], len(want)), (want, n), word)
        self.at("hur-l1-field")
        self.mode("ROC")
        self.assertEqual((self.js("document.querySelector('.ox__none').textContent"), [g[0] for g in self.heads()][-1]), ("No ROC ore at HUR L1. Where each is found:", "Not here4, the rarest first"))

    def test_an_opened_ore_shows_its_spots_for_the_place_in_hand(self):
        self.open()
        by = {r["ore"]: r for r in self.cat["ores"]}
        for spot, ore in ((None, "Taranite"), ("daymar", "Taranite"), ("daymar", "Savrilium"), ("nyx-i", "Iron"), (None, "Hadanite")):
            self.at(spot)                                       # what is open stays open, with the new place's own spots
            if not any(r["open"] and r["ore"] == ore for r in self.js(READ)):
                self.tap(ore)
            lists, little = by[ore]["best_spots"], lambda s: "<1%" if s == "0%" else s
            want = lists.get(self.spots[spot]["system"] if spot else "", lists[""])
            with self.subTest(spot=spot, ore=ore):
                self.assertEqual([(r["ore"], [tuple(s) for s in r["spots"]]) for r in self.js(READ) if r["open"] or r["spots"]],
                                 [(ore, [(s["name"], little(s["share"])) for s in want["spots"]])], "its own, and no other row's")
                rest = {k: v for k, v in by[ore]["at"].items() if k not in {s["spot"] for s in want["spots"]}}
                n = self.js("(() => { const r = document.querySelector('.orow--open .osp'); return r && [r.querySelector('.cap').textContent, r.querySelector('.osp__l').innerText.replace(/\\s+/g, ' ')]; })()")
                if not rest:
                    self.assertIsNone(n)
                    continue
                self.assertEqual(n[0], "One more" if len(rest) == 1 else "%d more" % len(rest))
                for k, v in rest.items():                       # each stands there: its name, or what follows the part it shares with its neighbors
                    self.assertIn(self.spots[k]["name"].split(" ")[-1], n[1])
                if len({v["text"] for v in rest.values()}) > 1:
                    self.assertEqual({t for t in re.findall(r"<?\d+%", n[1])}, {little(v["text"]) for v in rest.values()})
        self.tap("Hadanite")
        self.assertEqual([r for r in self.js(READ) if r["open"] or r["spots"]], [], "a second press closes it")
        self.js("document.querySelector('.orow[data-id=\"Vlk Limpet\"] .orow__ore').click()")
        self.assertEqual([r for r in self.js(READ) if r["open"]], [], "one that spawns nowhere has nothing to open")

    def test_a_heads_press_sorts_and_a_second_turns_it_round(self):
        self.open()
        heads = "Array.from(document.querySelectorAll('.otab__cols .colh')).filter((b) => b.getAttribute('aria-sort')).map((b) => [b.textContent, b.getAttribute('aria-sort')])"
        self.assertEqual(self.js(heads), [["Tier", "descending"]])
        names = sorted(r["ore"] for r in self.cat["ores"])
        for want, way in ((names, "ascending"), (names[::-1], "descending")):
            self.press(".otab__cols .colh", "Ore")
            self.assertEqual(([r["ore"] for r in self.js(READ)], self.js(heads)), (want, [["Ore", way]]))
        self.at("daymar")
        for first in ("59%", "<1%"):
            self.press(".otab__cols .colh", "Odds")
            shares = [r["here"] for r in self.js(READ)]
            self.assertEqual((shares[0], shares[-1]), (first, ""), "those not there last, both ways")
        self.at(None)
        self.assertEqual(self.js(heads), [["Tier", "descending"]], "no place, no odds to sort by")
        self.open("#daymar")
        self.assertEqual(self.js(heads), [["Odds", "descending"]])
        self.press(".otab__cols .colh", "Odds")
        self.assertEqual((self.js(heads), self.js(READ)[0]["here"]), ([["Odds", "ascending"]], "<1%"), "the list stood by the odds already: the first press turns it round")

    def test_no_tick_box_no_price_and_no_module(self):
        self.open()
        self.at("daymar")
        said = self.js("""(() => { let all = document.body.innerText; for (const r of Array.from(document.querySelectorAll('.orow')).map((n) => n.dataset.id)) {
            Array.from(document.querySelectorAll('.orow')).find((n) => n.dataset.id === r).querySelector('.orow__ore').click();
            all += '\\n' + document.body.innerText + '\\n' + Array.from(document.querySelectorAll('[title]')).map((n) => n.title).join('\\n'); } return all; })()""")
        self.assertIn("BEST SPOTS", said.upper(), "the rows were open")
        self.assertEqual(re.findall(r"(?i)price|auec|rieger|module", said), [])
        self.assertEqual(self.js("document.querySelectorAll('.tick, .orow__price, input[type=checkbox]').length"), 0)
        self.assertEqual(self.js("Array.from(document.querySelectorAll('.otab__cols, .orow')).filter((n) => !/colh|orow__ore/.test(n.firstElementChild.className)).length"), 0, "the first cell is the ore's name")


class Search(_Ores):
    def test_a_name_whatever_the_mode(self):
        self.open()
        self.mode("ROC")
        self.assertIsNone(self.say())
        self.find(" qUa ")
        self.assertEqual(([r["ore"] for r in self.js(READ)], self.say()), (["Quantainium", "Quartz"], "2 ores for “qUa”"))
        self.assertEqual([r for r in self.js(READ) if r["open"]], [])
        self.find("zz<b>")
        self.assertEqual((self.js(READ), self.say()), ([], "No ore for “zz<b>”"))
        self.find("taran")
        self.assertEqual([(r["ore"], r["open"]) for r in self.js(READ)], [("Taranite", True)], "one left: its spots at once")
        self.tap("Taranite")
        self.assertEqual([r["open"] for r in self.js(READ)], [False], "and it closes on a press like any other")
        self.press(".ox__search .pbtn", "Clear")
        self.assertEqual((len(self.js(READ)), self.say(), self.js("document.querySelector('.bar__find input').value")), (4, None, ""), "the mode is there again")

    def test_a_number_off_the_scanner(self):
        self.open()
        want = {}                                                   # by the dashboard's own scan list of every place, and one rock's own number
        ref = pages.sources()[0]
        for r in self.cat["ores"]:
            one = ref.ore_reading(r["ore"])["signature"]
            for n, rocks in {(one, 1)} | {(x["scan"], x["rocks"]) for s in self.spots for g in ref.spot_scan(s)["groups"] for x in g["rows"] if x["ore"] == r["ore"]}:
                if n:
                    want.setdefault(n, set()).add(r["ore"])
        for q, says, ores in (("7110", "7,110 ×2: Taranite, two rocks", {"Taranite"}), ("7,110", "7,110 ×2: Taranite, two rocks", {"Taranite"}), ("3,555", "3,555 ×1: Taranite, one rock", {"Taranite"}),
                              ("17020", "17,020 ×4: Silicon, four rocks", {"Silicon"}), ("14220", "14,220 ×4: Taranite, four rocks", {"Taranite"}), ("1782", "1,782: Gold, one rock on its own", {"Gold"}),
                              ("4000", "4 ores read 4,000", {"Beradom", "Carinite", "Feynmaline", "Glacosite"}), ("5,000", "No ore reads 5,000", set())):
            with self.subTest(q=q):
                self.find(q)
                self.assertEqual((self.say(), {r["ore"] for r in self.js(READ)}), (says, ores))
                self.assertEqual(ores, want.get(int(q.replace(",", "")), set()), "the test's own words are the table's")
        for n, ores in want.items():
            self.find(str(n))
            self.assertEqual({r["ore"] for r in self.js(READ)}, ores, n)

    def test_a_number_while_it_is_typed(self):
        self.open()
        for q in ("3", "35"):
            self.find(q)
            self.assertEqual((len(self.js(READ)), self.say()), (39, "A scan number from its third digit on"))
        self.find("355")
        self.assertEqual(([(r["ore"], r["open"]) for r in self.js(READ)], self.say()), ([("Taranite", True)], "3,555 ×1: Taranite, one rock"))
        self.find("142")
        reads = lambda: self.js("Array.from(document.querySelectorAll('.orow')).map((n) => [n.dataset.id, n.querySelector('.oxh').textContent])")
        self.assertEqual((self.say(), sorted(reads())), ("2 ores read 142…", [["Borase", "Reads 14,280 ×4, four rocks"], ["Taranite", "Reads 14,220 ×4, four rocks"]]))
        self.at("daymar")
        self.assertEqual((self.say(), self.js("document.querySelector('.oxh')")), (None, None), "a place picked ends the search")
        self.find("4000")
        self.assertEqual([(g[0], len(g[1])) for g in self.heads()], [("By ROC4, the best odds first", 4)])
        self.find("3,000")
        got = self.heads()
        self.assertEqual(([g[0] for g in got], {self.cat_at(o, "daymar") for o in got[0][1]}, {self.cat_at(o, "daymar") for o in got[1][1]}), (["By hand6, the best odds first", "Not here2, the rarest first"], {True}, {False}), "those of the place first")

    def cat_at(self, ore, spot):
        return next(spot in r["at"] for r in self.cat["ores"] if r["ore"] == ore)


class Picker(_Ores):
    def test_every_place_once_and_the_short_names(self):
        self.open()
        got = self.js("Array.from(document.querySelectorAll('.oxp__b')).map((b) => [b.dataset.spot, b.getAttribute('aria-label') || b.textContent])")
        self.assertEqual(got[0], ["", "Any place"])
        self.assertEqual(sorted(got[1:]), sorted([k, s["name"]] for k, s in self.spots.items()))
        runs = self.js("Array.from(document.querySelectorAll('.oxp__fam--run')).map((n) => Array.from(n.children).map((x) => x.textContent).join(' '))")
        self.assertIn("HUR L1 L2 L3 L4 L5", runs)
        self.assertIn("QV Breaker Station BRK-127 BRK-204 BRK-235 BRK-320 BRK-425 BRK-546", runs)
        self.assertEqual(self.js("Array.from(document.querySelectorAll('.oxp__fam:not(.oxp__fam--run) > .oxp__no')).map((n) => n.textContent)"), ["Crusader", "ArcCorp", "Pyro V"], "a planet with no ore of its own is no button")

    def test_what_has_nothing_for_the_mode_is_quiet(self):
        self.open()
        self.mode("ROC")
        quiet = set(self.js("Array.from(document.querySelectorAll('.oxp__b.is-none')).map((b) => b.dataset.spot)"))
        self.assertEqual(quiet, {k for k in self.spots if not any(r["mode"] == "ROC" and k in r["at"] for r in self.cat["ores"])})
        self.at("hur-l1-field")
        self.assertEqual(self.js("Array.from(document.querySelectorAll('.oxp__b.is-on')).map((b) => b.dataset.spot)"), ["hur-l1-field"], "and can still be picked")

    def test_shut_behind_its_button_but_in_landscape(self):
        shown = "document.querySelector('.bar__panel').getClientRects().length > 0"
        for size in A.SIZES:
            self.page.size(*size)
            self.open("#daymar")
            wide = size in A.SIZES[-2:]
            with self.subTest(size=size):
                self.assertEqual((self.js(shown), self.js("document.querySelector('.bar__at').getClientRects().length > 0")), (wide, not wide))
                self.js("scrollTo(0, 1500)")
                if not wide:
                    self.press(".bar__at", "Daymar")
                    self.assertTrue(self.js(shown))
                self.at("nyx-i")
                self.assertEqual(self.js("[%s, document.querySelector('.ox__name').textContent]" % shown), [wide, "Nyx I"])
                at = self.js("(() => { const m = document.querySelector('.ox__main').getBoundingClientRect().top; return [m, %s]; })()" % ("0" if wide else "document.querySelector('.bar').getBoundingClientRect().bottom"))
                self.assertGreater(at[0], at[1] - 1, "the new place is seen from its head")
        self.page.size(1280, 900)


class Address(_Ores):
    NOW = "[location.hash, document.querySelector('.ox__name').textContent, document.querySelector('.ox__bar input:checked').parentNode.firstChild.nextSibling.data, (document.querySelector('.orow--open') || { dataset: {} }).dataset.id || null]"

    def test_what_it_opens(self):
        for tail, want in (("#daymar", ["Daymar", "All", None]), ("#Taranite", ["Every ore", "All", "Taranite"]), ("#mode=roc", ["Every ore", "ROC", None]), ("#nyx-i&mode=hand&open=sadaryx", ["Nyx I", "Hand", "Sadaryx"]),
                           ("#daymar&open=carinite%20(pure)", ["Daymar", "All", "Carinite (Pure)"]), ("#nowhere&mode=x&open=y", ["Every ore", "All", None]), ("", ["Every ore", "All", None])):
            self.open(tail)
            self.assertEqual(self.js(self.NOW), [tail] + want)

    def test_what_a_press_writes_and_a_reload(self):
        self.open()
        for do, want in ((lambda: self.tap("Taranite"), "#taranite"), (lambda: self.tap("Taranite"), ""), (lambda: self.mode("ROC"), "#mode=roc"), (lambda: self.at("daymar"), "#daymar&mode=roc"), (lambda: self.tap("Carinite"), "#daymar&mode=roc&open=carinite"),
                         (lambda: self.mode("All"), "#daymar"), (lambda: self.tap("Carinite (Pure)"), "#daymar&open=carinite%20(pure)")):
            do()
            self.assertEqual(self.js("location.hash"), want)
        for y in (900, 0):
            self.js("scrollTo(0, %d); window.__old = 1" % y)
            time.sleep(0.7)
            self.page.call("Page.reload")
            self.assertTrue(self.page.wait("!window.__old && document.readyState === 'complete' && !!document.querySelector('.orow')", 5))
            self.assertEqual(self.js(self.NOW + ".concat(scrollY)"), ["#daymar&open=carinite%20(pure)", "Daymar", "All", "Carinite (Pure)", y])

    def test_a_link_to_an_ore_shows_it(self):
        self.page.size(390, 844)
        self.open("#taranite")
        in_sight = "(() => { const r = document.querySelector('.orow--open').getBoundingClientRect(); return [r.top > 86, r.top < 300]; })()"      # under the bar and the line over the columns
        self.assertEqual(self.js(in_sight), [True, True])
        self.js("location.hash = '#iron'")
        self.assertTrue(self.page.wait("document.querySelector('.orow--open').dataset.id === 'Iron'", 2))
        self.assertEqual(self.js(in_sight), [True, True])
        self.page.size(1280, 900)

    def test_the_line_pressed_stays_where_it_was(self):
        for size in ((390, 844), (1280, 900)):
            self.page.size(*size)
            self.open("#quantainium")
            y = "document.querySelector('.orow[data-id=Gold]').getBoundingClientRect().top"
            self.js("scrollTo(0, 400)")
            at = self.js(y)
            self.tap("Gold")
            self.assertAlmostEqual(self.js(y), at, delta=1, msg=size)      # the page scrolls by whole pixels
            self.assertEqual(self.js("document.querySelector('.orow--open').dataset.id"), "Gold")
        self.page.size(1280, 900)


class Look(_Ores):
    OVER = """(() => { const out = new Set(), vis = (n) => n.getClientRects().length > 0 && getComputedStyle(n).visibility !== 'hidden';
      for (const p of document.querySelectorAll('.bar, .ox__h, .ox__bar, .ox__main, .orow, .orow__line2, .bsl__row, .otab__cols, .oax, .oxp__fam, .osp__l')) { if (!vis(p)) continue; const k = [...p.children].filter(vis).map((n) => [n.getBoundingClientRect(), n]);
        for (let i = 1; i < k.length; i++) for (let j = 0; j < i; j++) { const a = k[j][0], b = k[i][0]; if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 4) out.add(p.className + ': ' + k[j][1].className + ' x ' + k[i][1].className); } }
      for (const n of document.querySelectorAll('.ox__name, .orow__ore, .orow__here, .orow__clu, .orow__rock, .oxp__b, .bsl__name, .osp__p, .oxh, .colh')) if (vis(n) && n.scrollWidth > n.clientWidth + 1 && getComputedStyle(n).overflowX !== 'visible') out.add('cut ' + n.className + ' ' + n.textContent);
      if (document.documentElement.scrollWidth > innerWidth) out.add('sideways ' + document.documentElement.scrollWidth);
      return [...out]; })()"""

    def test_nothing_stands_over_another_thing_and_no_name_is_cut(self):
        for tail, q in (("#daymar&open=agricium", None), ("#iron", None), ("#qv-breaker-stations-in-nyx-off-the-star-map-31", None), ("#nyx-i", "142"), ("#daymar", "carinite")):
            self.open(tail)
            if q:
                self.find(q)
            for at in self.sizes():
                with self.subTest(tail=tail, q=q, size=at):
                    self.assertEqual(self.js(self.OVER), [])

    def test_what_stays_at_the_top(self):
        for size, parts in (((390, 844), [[".bar", 0], [".oax", 60]]), ((960, 1040), [[".bar", 0], [".otab__cols", 60]]), ((1080, 1920), [[".bar", 0], [".otab__cols", 60]]), ((1280, 900), [[".bar", 0], [".otab__cols", 0]]), ((1920, 1080), [[".bar", 0], [".otab__cols", 0]])):
            self.page.size(*size)
            self.open("#daymar")
            self.js("scrollTo(0, 1200)")
            for css, y in parts:
                self.assertAlmostEqual(self.js("document.querySelector('%s').getBoundingClientRect().top" % css), y, delta=1, msg=(size, css))
        self.page.size(1280, 900)

    def test_the_words_of_the_empty_box_fit_it(self):
        for (w, h), want in (((390, 844), "Find an ore"), ((844, 390), "Find an ore or a scan number"), ((1280, 900), "Find an ore or a scan number"), ((390, 844), "Find an ore")):
            self.page.size(w, h)
            if (w, h) == (390, 844) and want == "Find an ore":
                self.open()
            self.assertTrue(self.page.wait("document.querySelector('.bar__find input').placeholder === %s" % json.dumps(want), 2), (w, h))
            self.assertEqual(self.js("document.querySelector('.bar__find input').getAttribute('aria-label')"), "Find an ore or a scan number")
        self.page.size(1280, 900)


class Rules(_Ores):
    # rules that fit the page, stay outside the marks and change nothing in it
    LEFT = ("@container view", "@container page",               # the dashboard's own widths: this page has no container of either name
            ".si > b, .sticks__note,")                          # every text apart from its neighbors' direction: the names are English

    def test_none_that_fits_the_page_is_left_out(self):
        self.open()
        found = set()
        for step in (lambda: None, lambda: self.tap("Taranite"), lambda: self.at("daymar"), lambda: self.tap("Silicon"), lambda: self.mode("ROC"), lambda: self.find("qua")):
            step()
            found |= self.left_out(".ox", self.LEFT)
        self.assertEqual(found, set(), "put it between the marks, or say in LEFT why the page needs it not")
        self.assertEqual(self.met, set(self.LEFT), "LEFT names a rule that is no longer there")


del _Ores                                      # a base class, not a test


if __name__ == "__main__":
    unittest.main()
