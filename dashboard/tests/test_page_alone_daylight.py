"""docs/daylight/index.html in a real browser, opened from disk (plan T1160, stage A): Daylight on a page of its own.
What is true of every page is in test_page_alone.py; the base class and its helpers in alone_page.py.

- `Opens`: the bodies, the regions, the light as the service works it out; the search; the clock's tick. `Fits`: what stands on
  the first screen of every layout, what is picked through all of them, the hours over the bars for a visitor of another country.
  `Phone`: the picker's button, the end of an opened region. `Copy`: a place's name, on every place and on no region.
- `Hour`: a local time wanted, on a phone and through every layout; what each line says is held in test_page_section_daylight.
- `Address`: what is picked in the `#`, both ways, and through a reload. `Clock`: a sleep, midnight, a change of summer time,
  three days on end, a pointer left on the list. `Rules`: no rule of style.css that dresses the section stands outside the
  marks. `Sun`: every place's light and local time, and when it is each of the 24 hours there, to the ms, against scdash/daylight.py.

The clock is the test's (`Date.now`). The page is read as the dashboard's own section is (test_page_section_daylight.READ).
Skipped without Edge. Run: `python -m unittest discover -s dashboard/tests -p "test_page_alone_daylight.py"`.
"""
import json
import re
import tempfile
import time
import unittest
from pathlib import Path

import alone_page as A
import test_page_section_daylight as S
from alone_page import pages
from scdash import daylight as DL

SITES, T0, MIN = S.SITES, S.T0, 60000
NYX = SITES.bodies["nyx-i"]
NAMED = {(k, s.name): s for k in SITES.order for s in SITES.places[k]}
READ = S.READ.replace('document.getElementById("view")', 'document.querySelector(".view")')       # the dashboard's section is read the same way
# how many lines stand whole on the first screen, at least: the regions, a body's places or the halls
SIGHT = {(320, 640): (1, 1), (390, 844): (3, 3), (360, 740): (2, 2), (844, 390): (1, 0), (960, 1040): (8, 8), (1280, 900): (8, 10), (1920, 1080): (8, 13), (1080, 1920): (8, 19)}
SMALL = {(320, 640): 14, (390, 844): 14, (360, 740): 14, (844, 390): 14, (1080, 1920): 20}      # the smallest letters; 18 px elsewhere


class _Day(A.Page):
    name, now, drawn, search = "daylight", T0, ".ds__row", ".dsp__find input"

    def open(self, tail=""):
        super().open(tail)
        return self.read()

    def press(self, css, text=""):
        super().press(css, text)
        return self.read()

    def read(self):
        return self.js(READ)

    def go(self, now):
        """The page's clock at `now`, and the page seen again: what stands there at once, before a second passes."""
        return self.js("(() => { window.__at = %d; document.dispatchEvent(new Event('visibilitychange')); return %s; })()" % (round(now * 1000), READ.strip().rstrip(";")))

    def chip(self, text):
        return self.press(".ds__bar .seg__b", text)

    def whole(self):
        """How many lines of the list stand whole in the window."""
        return self.js("(() => { const a = document.querySelector('.ds__ax').getBoundingClientRect().bottom; return Array.from(document.querySelectorAll('.ds__list .ds__row')).filter((n) => { const b = n.getBoundingClientRect(); return b.top >= a - 1 && b.bottom <= innerHeight + 1; }).length; })()")

    def under(self, css, text=""):
        """How far the first of `css` whose words begin with `text` stands under what stays at the top: the hours."""
        return self.js("(() => { const n = Array.from(document.querySelectorAll(%s)).find((x) => x.textContent.startsWith(%s)); return Math.round(n.getBoundingClientRect().top - document.querySelector('.ds__ax').getBoundingClientRect().bottom) + 0; })()" % (json.dumps(css), json.dumps(text)))


class Opens(_Day):
    def test_every_body_and_the_regions_with_their_light(self):
        at = self.open()
        self.assertEqual((at["body"], at["bodies"], at["on"]), ("Nyx I", 27, ["Nyx I"]))
        self.assertEqual(at["trust"], pages.data_of(pages.SECTIONS["daylight"])["clocks"]["nyx-i"]["trust"]["text"])
        self.assertEqual(self.js("document.title"), "Daylight on every planet and moon · Star Citizen")
        want = {s.name: DL.light(SITES.bodies["nyx-i"], s, T0)[0] for s in SITES.places["nyx-i"] if s.kind == "region"}
        self.assertEqual(len(want), 8)
        self.assertEqual({r["name"]: r["state"] for r in at["rows"]}, {n: x["state"] for n, x in want.items()})
        for r in at["rows"]:
            self.assertEqual(r["clock"], self.js("%s + ' ' + new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' }).format(new Date(%d))" % (json.dumps(want[r["name"]]["next"]), want[r["name"]]["next_ms"])))
        self.assertEqual((at["ask"], at["own"], at["marks"]), ([], [], []), "no button that tells the service, nothing of the user's")

    def test_the_search_finds_one(self):
        self.open()
        self.find("U3QN17")
        at = self.read()
        self.assertEqual((at["found"], len(at["rows"])), ("1 place with “U3QN17” on 1 body", 1))
        self.assertIn("U3QN17", at["rows"][0]["name"])
        self.assertEqual(self.press(".ds__found + .pbtn", "Clear")["body"], "Nyx I")

    def test_the_tick_moves_the_words(self):
        first = self.open()["rows"][0]
        s = next(x for x in SITES.places["nyx-i"] if x.name == first["name"])
        for minutes in (0, 7, 45):
            now = T0 + 60 * minutes
            light = DL.light(SITES.bodies["nyx-i"], s, now)[0]
            left = (light["next_ms"] - now * 1000) // MIN
            self.js("window.__at = %d" % (now * 1000))
            has = "(() => { const r = Array.from(document.querySelectorAll('.ds__row')).find((n) => n.querySelector('.day__n').textContent === %s); return %%s; })()" % json.dumps(s.name)
            self.assertTrue(self.page.wait(has % ("r.querySelector('.day__word').textContent.includes(%s)" % json.dumps(" %d min" % left)), 4), (minutes, light, self.js(has % "r.textContent")))
            self.assertEqual(self.js(has % "r.querySelector('.ds__loc b').textContent"), DL.local_time(SITES.bodies["nyx-i"], s.lon, now))


class Fits(_Day):
    def tearDown(self):
        self.page.size(1280, 900)
        self.page.call("Emulation.setLocaleOverride", {})
        super().tearDown()

    def bad(self, at):
        """What stands over another part or past the section's edge, but for the ground's words: on a phone they slide."""
        return [b for b in at["bad"] if b not in ("past seg__b", "past ")]

    def test_the_first_screen_of_every_layout(self):
        for size, (regions, places) in SIGHT.items():
            self.page.size(*size)
            for tail, least in (("", regions), ("#hurston", places), ("#nyx-i&show=halls", places), ("#monox", 1), ("#crusader", 1)):
                at = self.open(tail)
                if size in SMALL and size[0] < 900:          # a phone has no Bahnschrift, and its own letters are wider
                    self.js("document.documentElement.style.setProperty('--f-ui', 'system-ui, sans-serif')")
                    at = self.read()
                with self.subTest(size=size, tail=tail):
                    self.assertEqual(self.bad(at), [])
                    self.assertEqual([c for c in at["cut"] if not c.startswith("ds__town")], [], "the town alone gives way")
                    self.assertEqual(at["small"], SMALL.get(size, 18))
                    self.assertGreaterEqual(self.whole(), least)
                    self.assertLessEqual(self.js("document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0)
                    self.assertEqual(self.js("Array.from(document.querySelectorAll('.ds, .ds *')).filter((n) => n.scrollHeight > n.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(n).overflowY)).length"), 0, "the page scrolls, no box in it")

    def test_what_is_picked_stays_through_every_layout(self):
        self.page.size(390, 844)
        self.open()
        self.chip("Hostile")
        self.press(".ds__gf .seg__b", "No trees")
        has = lambda at: (at["body"], at["chips"], at["grounds"], len(at["rows"]), self.bad(at))
        want = has(self.read())
        for w, h, wide in ((844, 390, False), (859, 900, False), (860, 900, False), (1279, 900, False), (1280, 900, True), (1280, 1067, False), (1791, 1000, True), (1920, 1080, True), (1080, 1920, False), (960, 1040, False), (390, 844, False)):
            self.page.size(w, h)
            at = self.read()
            self.assertEqual((has(at), at["wide"]), (want, wide), (w, h))

    def test_the_hours_over_the_bars_never_meet(self):
        for lang, form in (("en-US", r"\d{1,2}:\d\d"), ("en-AU", r"\d{1,2}:\d\d"), ("de-DE", r"\d{1,2}:\d\d"), ("da-DK", r"\d{1,2}\.\d\d"), ("fr-CA", r"\d{1,2} h \d\d"), ("ko-KR", r"\d{1,2}:\d\d")):
            self.page.call("Emulation.setLocaleOverride", {"locale": lang})
            for w, h in ((390, 844), (320, 640), (1280, 900)):
                self.page.size(w, h)
                for tail in ("#nyx-i", "#hurston", "#yela", "#monox"):
                    self.open(tail)
                    for now in (T0, T0 + 5000, T0 + 7 * 3600 + 1740):
                        self.go(now)
                        got = self.js("Array.from(document.querySelectorAll('.day__axis > span'), (n) => { const b = n.getBoundingClientRect(); return [n.textContent, b.left, b.right]; })")
                        with self.subTest(lang=lang, size=(w, h), tail=tail, now=now):
                            self.assertGreater(len(got), 1)
                            self.assertEqual([x for x, _, _ in got[1:] if not re.fullmatch(form, x)], [], "the hour alone, without its half of the day")
                            self.assertGreaterEqual(min(b[1] - a[2] for a, b in zip(got, got[1:])), 6)
                            self.assertLessEqual(got[-1][2], w)
        self.page.call("Emulation.setLocaleOverride", {"locale": "en-AU"})
        self.open()
        self.assertRegex(self.read()["rows"][0]["clock"], r"^\w+ \d{1,2}:\d\d\s[ap]m$", "in a line the half of the day stays")


class Phone(_Day):
    BAR = "Math.round(document.querySelector('.dsp__at').getBoundingClientRect().top)"
    OPEN = "[document.querySelector('.dsp__at').getAttribute('aria-expanded'), Array.from(document.querySelectorAll('.dsp__b')).filter((n) => n.getClientRects().length).length, Math.round(scrollY)]"

    def setUp(self):
        self.page.size(390, 844)

    def tearDown(self):
        self.page.size(1280, 900)
        super().tearDown()

    def top(self):
        return self.js("Math.round(document.querySelector('.ds__main').getBoundingClientRect().top - document.querySelector('.dsp').getBoundingClientRect().bottom)")

    def test_the_bodies_open_under_the_bar_and_a_pick_closes_them(self):
        self.open()
        self.assertEqual(self.js(self.OPEN), ["false", 0, 0])
        self.assertEqual(self.js("document.querySelector('.dsp__at').textContent"), "Nyx I")
        self.js("scrollTo(0, 700)")
        was = self.js(self.BAR)
        self.press(".dsp__at")
        self.assertEqual(self.js(self.OPEN)[:2], ["true", 27])
        self.assertEqual(self.js(self.BAR), was, "the bar stands where it stood")
        self.press(".dsp__at")
        self.assertEqual(self.js(self.OPEN), ["false", 0, 700], "closed with no pick: back to where the page was")
        self.press(".dsp__at")
        self.js("document.querySelector('.dsp__at').dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))")
        self.assertEqual(self.js(self.OPEN), ["false", 0, 700], "so does Escape")
        for body in ("Yela", "Yela", "Nyx I"):               # the body that is shown closes them too
            self.js("scrollTo(0, 700)")
            self.press(".dsp__at")
            self.assertEqual(self.press(".dsp__b", body)["body"], body)
            self.assertEqual((self.js(self.OPEN)[:2], self.js("document.querySelector('.dsp__at').textContent")), (["false", 0], body))
            self.assertLessEqual(abs(self.top()), 12, "the body from its head, right under the bar")

    def test_a_search_closes_them_and_quiets_the_button(self):
        self.open("#hurston")
        self.press(".dsp__at")
        self.find("rayari")
        self.assertEqual(self.js(self.OPEN)[:2], ["false", 0])
        self.assertTrue(self.js("document.querySelector('.dsp__at').classList.contains('is-off')"))
        self.press(".ds__found + .pbtn", "Clear")
        self.assertFalse(self.js("document.querySelector('.dsp__at').classList.contains('is-off')"))

    def test_the_end_of_an_opened_region_closes_it(self):
        self.open()
        n = self.press(".ds__open", "")["rows"][0]["name"]
        self.assertLessEqual(abs(self.under(".ds__row--region", "")), 45)
        self.assertEqual(self.js("Array.from(document.querySelectorAll('.ds__close'), (n) => n.textContent)"), ["Close " + n])
        self.press(".ds__more", "Show 30 more")
        self.js("document.querySelector('.ds__close').scrollIntoView()")
        self.assertGreater(self.js("scrollY"), 2000)
        at = self.press(".ds__close")
        self.assertEqual([r for r in at["rows"] if r["kid"]], [])
        self.assertLessEqual(abs(self.under(".ds__row--region", n)), 45, "its line stands under the hours again")
        self.page.size(1280, 900)
        self.press(".ds__row--region", n)
        self.assertEqual(self.js("document.querySelector('.ds__close').getClientRects().length"), 0, "a phone's alone: elsewhere its line stays in sight")


class Hour(_Day):
    def tearDown(self):
        self.page.size(1280, 900)
        super().tearDown()

    def hour(self, n):
        return self.press("[data-k='hour/%s']" % n)

    def lines(self, at, key, hour, now):
        """The drawn lines, in the order they stand in, are `daylight.at_local`'s: the first of its list, each with its words and times."""
        err = pages.data_of(pages.SECTIONS["daylight"])["clocks"][key]["trust"]["err_min"]
        spots = [NAMED[key, r["name"]] for r in at["rows"]]
        want = [S.by_hour(key, s, hour, now, err=err, unsure=key != "nyx-i") for s in spots]
        for r, w in zip(at["rows"], want):
            self.assertEqual((r["word"], r["clock"], r["then"], r["says"]), (w["word"], w["clock"], w["then"], w["says"]), (r["name"], hour, now))
        return [w["rank"] for w in want]

    def test_on_a_phone(self):
        self.page.size(390, 844)
        shown = "(() => { const g = document.querySelector('.ds__gf').getBoundingClientRect(), p = document.querySelector('.ds__gf :checked').parentNode.getBoundingClientRect(); return p.left >= g.left - 1 && p.right <= g.right + 1; })()"
        for ground in ("swamp", "mountains", "desert"):
            self.open("#nyx-i&show=halls&ground=" + ground)
            self.assertTrue(self.js(shown), "the picked ground is slid into sight: %s" % ground)
        self.assertEqual(self.js("Array.from(document.querySelectorAll('.dst__at > *')).filter((n) => n.getClientRects().length).map((n) => n.textContent)"), ["Local time", ""], "beside the ground's words: short ones")
        at = self.press(".dst__at")
        self.assertEqual((len(at["hours"]), at["time"]), (24, ["any", False, True]))
        self.assertEqual(self.js("Array.from(new Set(Array.from(document.querySelectorAll('.dst__h'), (n) => Math.round(n.getBoundingClientRect().top)))).length"), 4, "four lines of six")
        at = self.hour(22)
        self.assertEqual((at["hours"], at["time"]), ([], ["22:00", True, False]))
        ranks = self.lines(at, "nyx-i", 22, T0)
        self.assertEqual(ranks, sorted(ranks))
        self.assertEqual({r["ground"] for r in at["rows"]}, {"Desert"})
        self.page.size(844, 390)
        self.press(".dst__at")
        self.assertEqual(self.js("Array.from(new Set(Array.from(document.querySelectorAll('.dst__h'), (n) => Math.round(n.getBoundingClientRect().top)))).length"), 2, "on its side two of twelve")

    def test_nothing_scrolls_sideways_and_every_button_is_wide_enough(self):
        for size in list(SIGHT) + [(280, 600)]:
            self.page.size(*size)
            for tail in ("#nyx-i", "#nyx-i&show=halls", "#hurston", "#monox"):
                for more in ("", "&local=20"):
                    self.open(tail + more)
                    if size in SMALL and size[0] < 900:
                        self.js("document.documentElement.style.setProperty('--f-ui', 'system-ui, sans-serif')")
                    for step in (None, ".dst__at"):
                        at = self.press(step) if step else self.read()
                        with self.subTest(size=size, tail=tail + more, open=bool(step)):
                            self.assertLessEqual(self.js("document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0)
                            if size[0] >= 320:
                                self.assertEqual([b for b in at["bad"] if b not in ("past seg__b", "past ")], [])
                                self.assertEqual([c for c in at["cut"] if not c.startswith("ds__town")], [])
                                self.assertEqual(at["small"], SMALL.get(size, 18))
                            self.assertGreaterEqual(self.js("Math.min(...Array.from(document.querySelectorAll('.dst button, .dst__h'), (n) => n.getBoundingClientRect().height))"), 44)
                            self.assertGreaterEqual(self.js("Math.min(...Array.from(document.querySelectorAll('.dst button, .dst__h'), (n) => n.getBoundingClientRect().width))"), 32)

    def test_it_stays_through_every_layout_and_every_body(self):
        self.page.size(390, 844)
        self.open("#nyx-i&show=hostile&ground=no-trees&local=22")
        has = lambda at: (at["time"], at["chips"], at["grounds"], [r["name"] for r in at["rows"]])
        want = has(self.read())
        for w, h in ((844, 390), (860, 900), (1280, 900), (1920, 1080), (1080, 1920), (390, 844)):
            self.page.size(w, h)
            self.assertEqual(has(self.read()), want, (w, h))
        self.page.size(1280, 900)
        for name, key in (("Hurston", "hurston"), ("Lyria", "lyria"), ("Yela", "yela")):
            at = self.press(".dsp__b", name)
            self.assertEqual((at["body"], at["time"][0]), (name, "22:00"))
            ranks = self.lines(at, key, 22, T0)
            self.assertEqual(ranks, sorted(ranks))

    def test_after_a_sleep_and_through_a_day_no_odd_word(self):
        self.open("#hurston&local=22")
        for minutes in list(range(1, 151, 6)) + [8 * 60, 80 * 60]:
            at = self.go(T0 + 60 * minutes)
            ranks = self.lines(at, "hurston", 22, T0 + 60 * minutes)
            self.assertEqual(ranks, sorted(ranks), "%d min on: the nearest to now, then the soonest" % minutes)
            self.assertIsNone(re.search(r"NaN|undefined|null|Invalid|-\d", " ".join(r["word"] + " " + r["clock"] for r in at["rows"])))


class Copy(_Day):
    CLIP = "Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async (t) => { %s window.__clip = t; } } }); window.__clip = null;"
    SAYS = "(() => { const b = document.querySelector('.ds__copy'); return [b.textContent, document.querySelector('.ds__row').offsetHeight, getSelection().toString(), window.__clip]; })()"

    def test_it_gives_the_name_and_nothing_else(self):
        for size in ((390, 844), (1280, 900)):
            self.page.size(*size)
            for find, name in (("U3QN17", "Covalex Complex U3QN17"), ("SPAL-21", "Shubin Processing Facility SPAL-21"), ("Rayari Stef", None)):
                self.open()
                self.js(self.CLIP % "")
                self.find(find)
                name = name or self.read()["rows"][0]["name"]
                _, high, _, _ = self.js(self.SAYS)
                self.press(".ds__copy")
                self.assertTrue(self.page.wait("window.__clip !== null", 3))
                self.assertEqual(self.js(self.SAYS), ["Copied", high, "", name], "said in the button's own box: nothing moves")
                self.assertTrue(self.page.wait("document.querySelector('.ds__copy').textContent === ''", 4))
                self.assertIn(name, self.js("document.querySelector('.ds__copy').getAttribute('aria-label')"))

    def test_a_refusal_selects_it(self):
        self.open("#hurston")
        self.js(self.CLIP % "throw new Error('refused');")
        name = self.press(".ds__copy")["rows"][0]["name"]
        self.assertTrue(self.page.wait("getSelection().toString() !== ''", 3))
        self.assertEqual(self.js(self.SAYS)[2:], [name, None])
        self.assertIn(self.js(self.SAYS)[0], ("Press Ctrl+C", "Hold to copy"))

    def test_every_place_has_it_and_no_region(self):
        self.open()
        count = "[Array.from(document.querySelectorAll('.ds__row')).filter((n) => n.querySelectorAll('.ds__copy').length !== %d).length, document.querySelectorAll('.ds__row').length]"
        self.assertEqual(self.js(count % 0), [0, 8])
        opened = self.press(".ds__open")
        self.assertEqual(self.js("[document.querySelectorAll('.ds__row--region .ds__copy').length, document.querySelectorAll('.ds__kids .ds__row').length, document.querySelectorAll('.ds__kids .ds__copy').length]"), [0, 30, 30])
        self.js(self.CLIP % "")
        self.page.click(".ds__kids .ds__copy")
        self.assertTrue(self.page.wait("window.__clip !== null", 3))
        self.assertEqual([r["name"] for r in self.read()["rows"]], [r["name"] for r in opened["rows"]], "the press closes and opens no region")
        self.chip("All")
        self.assertEqual(self.js(count % 1), [0, self.js("document.querySelectorAll('.ds__row').length")])

    def test_the_keyboard_keeps_its_place_when_the_order_moves(self):
        self.open("#nyx-i&show=halls")
        self.js("document.querySelectorAll('.ds__copy')[3].focus({ focusVisible: true })")
        held = "document.activeElement.getAttribute('aria-label')"
        name = self.js(held)
        order = [r["name"] for r in self.read()["rows"]]
        self.assertIn(order[3], name)
        self.go(T0 + 40 * 60)
        self.assertNotEqual([r["name"] for r in self.read()["rows"]], order)
        self.assertEqual(self.js(held), name)


class Address(_Day):
    def test_it_opens_on_the_planet_in_it(self):
        for tail, body in (("#hurston", "Hurston"), ("#Pyro-IV", "Pyro IV"), ("", "Nyx I"), ("#", "Nyx I"), ("#nowhere", "Nyx I"), ("#%3Cb%3E", "Nyx I")):
            self.assertEqual(self.open(tail)["body"], body, tail)

    def test_every_choice_in_it_opens_so(self):
        for tail, chip, ground, kids in (("#nyx-i&show=halls", "Guild halls25*", None, 0), ("#Nyx-I&show=Hostile", "Hostile sites244*", "Any ground*", 0), ("#nyx-i&show=all&ground=desert", "All635*", "Desert*", 0),
                                         ("#nyx-i&show=all&ground=no-trees", "All635*", "No trees*", 0), ("#nyx-i&open=planters-claim", "Regions8*", None, 30), ("#nyx-i&show=halls&open=planters-claim", "Guild halls25*", None, 0),
                                         ("#nyx-i&show=towns&ground=lava&open=nowhere&x=1&&=", "Regions8*", None, 0), ("#nyx-i&show=all&open=covalex-complex-u3qn17", "All635*", "Any ground*", 0)):
            at = self.open(tail)
            with self.subTest(tail=tail):
                self.assertEqual((at["body"], [c for c in at["chips"] if c.endswith("*")]), ("Nyx I", [chip]))
                self.assertEqual([g for g in at["grounds"] if g.endswith("*")], [ground] if ground else [g for g in at["grounds"] if g.endswith("*")])
                self.assertEqual(sum(r["kid"] for r in at["rows"]), kids)
                self.assertEqual(self.js("location.hash"), tail, "opening writes nothing")
        at = self.open("#hurston&ground=rock&show=halls&open=planters-claim")
        self.assertEqual((at["body"], [g for g in at["grounds"] if g.endswith("*")], at["chips"]), ("Hurston", ["Rock*"], []))
        self.assertEqual({r["ground"] for r in at["rows"]}, {"Rock"})
        for tail in ("#nyx-i&open=%", "#%E0%A4%A", "#nyx-i&show=%E0%A4%A"):       # no address at all
            self.assertEqual(self.open(tail)["body"], "Nyx I", tail)

    def test_every_choice_is_written_into_it(self):
        self.open()
        self.assertEqual(self.js("location.hash"), "", "opening writes nothing")
        n, tail = self.js("history.length"), lambda: self.js("location.hash")
        for body, want in (("Hurston", "#hurston"), ("Daymar", "#daymar"), ("Nyx I", "#nyx-i")):
            self.assertEqual((self.press(".dsp__b", body)["body"], tail()), (body, want))
        for css, text, want in ((".ds__row--region", "Planters", "#nyx-i&open=planters-claim"), (".ds__row--region", "Planters", "#nyx-i"), (".ds__row--region", "Keern", "#nyx-i&open=keern-region"), (".ds__bar .seg__b", "Guild", "#nyx-i&show=halls"),
                                (".ds__bar .seg__b", "Hostile", "#nyx-i&show=hostile"), (".ds__gf .seg__b", "Desert", "#nyx-i&show=hostile&ground=desert"), (".ds__bar .seg__b", "All", "#nyx-i&show=all&ground=desert"),
                                (".ds__gf .seg__b", "No trees", "#nyx-i&show=all&ground=no-trees"), (".ds__bar .seg__b", "Regions", "#nyx-i"), (".ds__bar .seg__b", "All", "#nyx-i&show=all&ground=no-trees"),
                                (".ds__gf .seg__b", "Any", "#nyx-i&show=all"), (".dsp__b", "Hurston", "#hurston"), (".ds__gf .seg__b", "Rock", "#hurston&ground=rock"), (".dsp__b", "Yela", "#yela"), (".dsp__b", "Nyx I", "#nyx-i&show=all")):
            self.press(css, text)
            self.assertEqual(tail(), want, text)
        self.find("mill")
        self.assertEqual(tail(), "#nyx-i&show=all", "not the search")
        self.assertEqual(self.js("history.length"), n, "Back leaves the page")

    def test_the_local_time_stands_in_it(self):
        for tail, time_ in (("#hurston&local=22", "22:00"), ("#hurston&local=5", "05:00"), ("#hurston&local=05", "05:00"), ("#hurston&local=0", "00:00"), ("#hurston&local=00", "00:00"), ("#Nyx-I&Local=23&show=halls", "23:00"),
                            ("#hurston&local=24", "any"), ("#hurston&local=-1", "any"), ("#hurston&local=x", "any"), ("#hurston&local=1e1", "any"), ("#hurston&local=022", "any"), ("#hurston&local=22:00", "any"), ("#hurston&local=", "any"), ("#hurston&local", "any")):
            at = self.open(tail)
            self.assertEqual((at["time"], at["heads"][0][0] in ("In light", "Dark")), ([time_, time_ != "any", False], time_ == "any"), tail)
            self.assertEqual(self.js("location.hash"), tail, "opening writes nothing")
        self.open("#nyx-i&show=halls&ground=desert")
        for css, want in ((".dst__at", ""), ("[data-k='hour/22']", "&local=22"), (".dst__at", "&local=22"), ("[data-k='hour/5']", "&local=05"), (".dst__at", "&local=05"), ("[data-k='hour/5']", ""), (".dst__at", ""), ("[data-k='hour/0']", "&local=00"), (".dst__x", "")):
            self.press(css)
            self.assertEqual(self.js("location.hash"), "#nyx-i&show=halls&ground=desert" + want, css)
        self.open("#nyx-i&open=planters-claim&local=3")
        self.assertEqual(sum(r["kid"] for r in self.read()["rows"]), 30)
        self.press(".dst__at")
        self.press("[data-k='hour/4']")
        self.assertEqual((self.js("location.hash"), sum(r["kid"] for r in self.read()["rows"])), ("#nyx-i&local=04&open=planters-claim", 30), "an opened region stays open")
        self.assertEqual((self.press(".dsp__b", "Hurston")["time"][0], self.js("location.hash")), ("04:00", "#hurston&local=04"))
        self.press(".dst__at")
        self.js("location.hash = '#yela&local=12'")
        self.assertTrue(self.page.wait("document.querySelector('.ds__body').textContent === 'Yela' && document.querySelector('.dst__at b').textContent === '12:00' && !document.querySelector('.dst__hours')", 3), "changed by hand")
        was = [(r["name"], r["word"]) for r in self.read()["rows"]]
        self.js("window.__old = 1")
        self.page.call("Page.reload")
        self.assertTrue(self.page.wait("!window.__old && document.readyState === 'complete' && !!document.querySelector('.ds__row')", 10))
        self.assertEqual([(r["name"], r["word"]) for r in self.read()["rows"]], was, "and through a reload")

    def test_one_changed_by_hand_is_followed(self):
        self.open("#hurston")
        for tail, body, rows in (("#yela", "Yela", None), ("#nowhere", "Nyx I", 8), ("#nyx-i&show=halls", "Nyx I", 25), ("#yela", "Yela", None), ("#nyx-i&open=planters-claim", "Nyx I", 38), ("", "Nyx I", 8)):
            self.js("location.hash = %s" % json.dumps(tail))
            self.assertTrue(self.page.wait("document.querySelector('.ds__body').textContent === %s && %s" % (json.dumps(body), "document.querySelectorAll('.ds__row').length === %d" % rows if rows else "true"), 3), tail)
        self.find("mill")
        self.js("location.hash = '#hurston'")
        self.assertTrue(self.page.wait("!document.querySelector('.ds__found')", 3), "a search ends with it")
        self.assertEqual((self.read()["body"], self.read()["q"]), ("Hurston", ""))

    def test_a_reload_comes_back_to_the_same_picture(self):
        for size in ((390, 844), (1280, 900)):
            self.page.size(*size)
            self.open()
            for css, text in ((None, None), (".ds__row--region", "Keern"), (".ds__bar .seg__b", "Hostile"), (".ds__gf .seg__b", "No trees"), (".dsp__b", "Hurston"), (".ds__gf .seg__b", "Desert")):
                if css:
                    self.press(css, text)
                self.js("scrollBy(0, 433)")
                self.page.wait("history.state && history.state.y === Math.round(scrollY)", 2)      # it is written a moment after a scroll
                has = lambda: (lambda at: (at["body"], at["chips"], at["grounds"], [(r["name"], r["word"], r["kid"]) for r in at["rows"]], self.js("Math.round(scrollY)"), self.js("location.hash")))(self.read())
                was = has()
                self.js("window.__old = 1")
                self.page.call("Page.reload")
                self.assertTrue(self.page.wait("!window.__old && document.readyState === 'complete' && !!document.querySelector('.ds__row')", 10))
                self.page.wait("Math.round(scrollY) === %d" % was[4], 2)
                self.assertEqual(has(), was, (size, text))
        self.page.size(1280, 900)


def west(ms):
    """Los Angeles's clock at `ms`, "11:52 PM": seven hours behind from 2 AM on Mar 14, 2027, eight before."""
    t = time.gmtime(ms / 1000.0 - (7 if ms >= 1805018400000 else 8) * 3600)
    return "%d:%02d %s" % (t.tm_hour % 12 or 12, t.tm_min, "AM" if t.tm_hour < 12 else "PM")


class Clock(_Day):
    def lines(self, at, now, body="nyx-i", most=10):
        """The words of `most` places as the service has them, against those that stand there."""
        for r in at["rows"][:most]:
            s = NAMED[body, r["name"]]
            want = S.ahead(body, s, now, unsure=body != "nyx-i")
            self.assertEqual((r["state"], r["word"], r["local"]), (want[0], want[1], want[3]), r["name"])
        self.assertGreaterEqual(len(at["rows"]), min(most, 8))

    def test_after_a_sleep_the_first_picture_is_right(self):
        for tail, body, again in (("#nyx-i&show=halls", "nyx-i", (("Hostile", "Guild"), ".ds__bar .seg__b")), ("#hurston", "hurston", (("Yela", "Hurston"), ".dsp__b"))):
            self.open(tail)
            for hours in (8, 8.31, 80):
                now = T0 + 3600 * hours
                at = self.go(now)
                self.lines(at, now, body)
                for text in again[0]:
                    fresh = self.press(again[1], text)
                self.assertEqual([r["name"] for r in at["rows"]], [r["name"] for r in fresh["rows"]], "in the order of a list made then")

    def test_midnight_and_a_change_of_summer_time(self):
        self.page.call("Emulation.setTimezoneOverride", {"timezoneId": "America/Los_Angeles"})
        self.page.call("Emulation.setLocaleOverride", {"locale": "en-US"})
        self.addCleanup(self.page.call, "Emulation.setTimezoneOverride", {"timezoneId": ""})
        self.addCleanup(self.page.call, "Emulation.setLocaleOverride", {})
        self.open("#nyx-i&show=halls")
        spring = 1805018400                                  # 2 AM on Mar 14, 2027, which is 3 AM
        for now in (T0 + 3 * 3600 + 3000, T0 + 4 * 3600 - 1, T0 + 4 * 3600, spring - 5400, spring - 90, spring - 1, spring, spring + 7200):
            at = self.go(now)
            with self.subTest(now=west(now * 1000)):
                self.lines(at, now)
                seen = set()
                for r in at["rows"]:
                    k, ms = DL.light(NYX, NAMED["nyx-i", r["name"]], now)[0]["changes"][0]
                    self.assertEqual(r["clock"], k + " " + west(ms), r["name"])
                    seen.add(west(ms)[-2:])
                hours = self.js("Array.from(document.querySelectorAll('.ds__ax .day__axis > span:not(.is-now)'), (n) => [n.textContent, +n.style.getPropertyValue('--a')])")
                self.assertGreater(len(hours), 1)
                for text, a in hours:
                    self.assertEqual(text, west(round((now * 1000 + a * DL._turn_ms(NYX)) / MIN) * MIN)[:-3])

    def test_three_days_on_end_leave_nothing_behind(self):
        self.open("#nyx-i&show=all")                         # 30 lines a group of 635 places: always others
        def count():
            self.page.call("HeapProfiler.collectGarbage")
            return self.page.call("Memory.getDOMCounters")
        def run(first, last):                                # in steps of ten minutes; the most nodes that stood there
            return self.js("(() => { let most = 0; for (let i = %d; i <= %d; i++) { window.__at = %d + i * 600000; document.dispatchEvent(new Event('visibilitychange')); most = Math.max(most, document.getElementsByTagName('*').length); } return most; })()" % (first, last, T0 * 1000))
        first = run(1, 6)
        one = count()
        day = run(7, 144)
        last = run(145, 432)
        three = count()
        self.assertLessEqual(last, max(first, day) + 5)
        self.assertLess(three["nodes"] - one["nodes"], 400, (one, three, "no line that was taken out is kept"))
        self.assertLessEqual(three["jsEventListeners"] - one["jsEventListeners"], 10)
        self.lines(self.read(), T0 + 432 * 600)

    def going_dark(self):
        """(a region of Nyx I, the second it gets fully dark), 3 s to 14 s before a whole minute."""
        for s in (s for s in SITES.places["nyx-i"] if s.kind == "region"):
            for turn in range(40):
                x = dict(DL.light(NYX, s, T0 + turn * 8928)[0]["changes"])
                if 46000 <= x["dark"] % 60000 <= 57000:
                    return s.name, x["dark"] / 1000.0
        self.fail("no such region")

    def left_there(self, press, touch=False):
        name, dark = self.going_dark()
        group = lambda at: self.js("(() => { let g = null; for (const n of document.querySelectorAll('.ds__hh, .ds__row--region')) { if (n.matches('.ds__hh')) g = n.querySelector('.cap').firstChild.data; else if (n.querySelector('.day__n').textContent === %s) return [g, n.classList.contains('is-open')]; } })()" % json.dumps(name))
        self.js("window.__at = %d" % ((dark - 30) * 1000))
        self.open()
        self.js("Array.from(document.querySelectorAll('.ds__row--region')).find((n) => n.textContent.startsWith(%s)).scrollIntoView({ block: 'center' })" % json.dumps(name))
        self.js("window.__at = %d" % ((dark - 2) * 1000))
        x, y = self.js("(() => { const b = Array.from(document.querySelectorAll('.ds__row--region')).find((n) => n.textContent.startsWith(%s)).querySelector('.day__n').getBoundingClientRect(); return [b.left + 20, b.top + 8]; })()" % json.dumps(name))
        press(x, y)
        self.assertTrue(self.page.wait("!!document.querySelector('.ds__row--region.is-open')", 3))
        if touch:
            self.assertTrue(self.js("matchMedia('(hover: none)').matches"))
            # as a phone's browser says after a tap, until the next one; the test's own does not
            self.js("(() => { const n = document.querySelector('.ds__scroll'), was = n.matches.bind(n); n.matches = (s) => s === ':hover' || was(s); })()")
        self.assertTrue(self.js("document.querySelector('.ds__scroll').matches(':hover')"), "the pointer rests on the list")
        self.assertEqual(group(self.go(dark - 1)), ["In light", True])
        at = self.go(dark + 15)
        self.assertEqual([r["state"] for r in at["rows"] if r["name"] == name], ["dark"])
        self.assertEqual(group(at), ["In light", True], "17 s after the press nothing slides away under it")
        self.assertEqual(group(self.go(dark + 23)), ["Dark", True], "25 s after it the order goes on, and the region stays open")

    def test_a_pointer_left_on_the_list_holds_the_order_for_20_s(self):
        def press(x, y):
            for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
                self.page.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left", "buttons": int(kind == "mousePressed"), "clickCount": 1})
        self.left_there(press)
        self.page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 2, "y": 2})

    def test_a_touch_does_not_hold_it_longer(self):
        self.page.call("Emulation.setTouchEmulationEnabled", {"enabled": True})
        self.page.call("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
        self.addCleanup(self.page.size, 1280, 900)
        self.addCleanup(self.page.call, "Emulation.setTouchEmulationEnabled", {"enabled": False})
        def press(x, y):
            self.page.call("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
            self.page.call("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        self.left_there(press, touch=True)


class Rules(_Day):
    # rules that fit the section, stay outside the marks and change nothing in it
    LEFT = {".si > b, .sticks__note,": "every text apart from its neighbors' direction: the names are English",
            "@container page (orientation: portrait) | .seg__b {": "a padding the section's own rule sets again"}

    def test_none_that_fits_the_section_is_left_out(self):
        self.open()
        found = set()
        for step in (lambda: None, lambda: self.js("document.querySelector('.ds__row--region').click()"), lambda: self.press(".ds__bar .seg__b", "All"), lambda: self.press(".ds__gf .seg__b", "No trees"),
                     lambda: self.press(".dst__at"), lambda: self.press("[data-k='hour/22']"), lambda: self.press(".dsp__b", "Hurston"), lambda: self.press(".dsp__b", "Lyria"), lambda: self.find("mill"), lambda: self.find("covalax")):
            step()
            found |= self.left_out(".ds", self.LEFT)
        self.assertEqual(found, set(), "put it between the marks, or say in LEFT why the page needs it not")
        self.assertEqual(self.met, set(self.LEFT), "LEFT names a rule that is no longer there")


class Sun(_Day):
    """The page's own `dsLight`, `dsLocal`, `dsWhen` and `dsSort`, handed out by one more line of script, against the service's arithmetic."""

    @classmethod
    def setUpClass(cls):
        d = tempfile.TemporaryDirectory()
        cls.addClassCleanup(d.cleanup)
        cls.file = Path(d.name).resolve() / "index.html"
        cls.file.write_bytes(pages.render(pages.SECTIONS["daylight"], "  window.sun = { light: dsLight, local: dsLocal, when: dsWhen, data: DATA, order: (key, hour, now) => { const b = ds.cat.by.get(key); ds.hour = hour; try { return dsSort(b.places.map((e) => dsItem(b, e)), now).map((x) => [x.id.slice(key.length + 1), x.rank]); } finally { ds.hour = null; } } };\n").encode("utf-8"))
        super().setUpClass()

    def test_every_place_at_six_moments_of_a_day(self):
        self.open()
        times = [int(T0) + k * 14400 + 61 * k for k in range(6)]
        got = self.js("""(() => { const at = %s, D = sun.data; return D.catalog.bodies.map((b) => [b.key, b.places.map((e) => [e.p, at.map((t) => {
            const c = D.clocks[b.key].shift_ms, l = sun.light(e, b.turn_ms, c, t * 1000); return [l.state, l.changes, sun.local(e.z, b.turn_ms, c, t * 1000)]; })])]); })()""" % json.dumps(times))
        count, bad = 0, []
        self.assertEqual([k for k, _ in got], [k for k in SITES.order if SITES.places[k]])
        for key, places in got:
            body = SITES.bodies[key]
            self.assertEqual([p for p, _ in places], [s.place for s in SITES.places[key]])
            for (p, reads), s in zip(places, SITES.places[key]):
                count += 1
                for t, read in zip(times, reads):
                    x = DL.light(body, s, t)[0]
                    state = x["state"] if x["changes"] or x["state"] != "dawn" else "dusk"      # twilight for good: one word for both
                    want = [state, [list(c) for c in x["changes"]], DL.local_time(body, s.lon, t)]
                    if read != want:
                        bad.append((key, p, t, read, want))
        self.assertEqual(count, 1166)
        self.assertEqual(bad[:5], [], "%d of %d differ" % (len(bad), count * len(times)))

    def test_when_it_is_each_of_the_24_hours_and_in_what_order(self):
        """Nyx I's clock, Hurston's (not checked: 30 min) and Lyria's (the longest day of all): every place of theirs, at three moments."""
        self.assertEqual(max((k for k in SITES.order if SITES.places[k]), key=lambda k: SITES.bodies[k]["hours"]), "lyria")
        clocks = pages.data_of(pages.SECTIONS["daylight"])["clocks"]
        self.assertEqual([clocks[k]["trust"]["err_min"] for k in ("nyx-i", "hurston", "lyria")], [NYX["err_min"], 30, 30])
        self.open()
        times, about = [int(T0), int(T0) + 14461, int(T0) + 3 * 86400 + 17], 0
        for key in ("nyx-i", "hurston", "lyria"):
            body, shift, err = SITES.bodies[key], clocks[key]["shift_ms"], clocks[key]["trust"]["err_min"]
            got = self.js("""(() => { const b = sun.data.catalog.bodies.find((x) => x.key === "%s"), out = [];
                for (const t of %s) for (let h = 0; h < 24; h++) out.push([b.places.map((e) => { const w = sun.when(e.z, b.turn_ms, %d, %d, h, t * 1000); return [w.at, w.is]; }), sun.order(b.key, h, t * 1000)]);
                return out; })()""" % (key, json.dumps(times), shift, err * MIN))
            for i, (when, order) in enumerate(got):
                t, hour = times[i // 24], i % 24
                want = [DL.at_local(body, s.lon, hour, t, shift / 60000.0, err) for s in SITES.places[key]]
                self.assertEqual([tuple(w) for w in when], want, (key, hour, t))
                rows = DL.local_listing(SITES, key, hour, t, shift / 60000.0, err)
                self.assertEqual(order, [[r["place"], 0 if r["now"] else 1] for r in rows], (key, hour, t))
                about += sum(now for _, now in want)
        self.assertGreater(about, 1000)
        # a day shorter than twice what the clock may be off (none today): the one just over and the next are both near, and the nearer one counts
        short = dict(SITES.bodies["yela"], hours=40 / 60.0)
        s, turn = SITES.places["yela"][0], DL._turn_ms(short)
        noon = DL._next_ms(short, s.lon, 0.0, int(T0) * 1000, 0.0)
        at = [int(T0) + 97 * k for k in range(30)]
        self.assertEqual([tuple(w) for w in self.js("%s.map((t) => { const w = sun.when(%d, %d, 0, %d, 12, t * 1000); return [w.at, w.is]; })" % (json.dumps(at), noon, turn, 30 * MIN))], [DL.at_local(short, s.lon, 12, t, 0.0, 30) for t in at])


del _Day                                       # a base class, not a test


if __name__ == "__main__":
    unittest.main()
