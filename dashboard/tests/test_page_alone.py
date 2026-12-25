"""Every page of docs/ in a real browser, opened from disk (plan T1160): what is true of all the pages tools/pages.py makes, as a
loop over `pages.SECTIONS`, and what the frame gives a section (`alone` in dashboard/web/alone/host.js), on an invented one. What
is one section's own is in test_page_alone_<name>.py; the base class in alone_page.py.

- `Opens`: from its `file:` address with no error and no request but itself. `Fits`: at every size, light and dark, no sideways
  scroll, the head and the foot whole; on a phone nothing to press under 44 px and no text under 14 px. `Policy`: the page
  cannot ask for anything.
- `Layouts`, `Bar`, `Copy`, `Clock`, `Address`: `alone`, each of its functions.

- `Front`: the front page, with the entries there are and with four. `Web`: on a web host (a server of the test's own, with the
  worker let in there): the first visit, no network, a new version in an open tab, the home screen. `NotOnTheWeb`: from disk and
  from another server than a web host nothing of it. `Installed`: the last address.

Skipped without Edge. Run: `python -m unittest discover -s dashboard/tests -p "test_page_alone*.py"`.
"""
import http.server
import json
import re
import tempfile
import threading
import time
import unittest
from pathlib import Path

import alone_page as A
from alone_page import pages
import test_pages as P                         # in tools/, which alone_page.py put on the path


class _Every(A.Page):
    def each(self, tail=""):
        """Every page, opened, one after another."""
        self.assertTrue(pages.SECTIONS)
        for self.name in pages.SECTIONS:
            self.open(tail)
            yield self.name


class Opens(_Every):
    def test_it_asks_for_nothing_but_itself(self):
        for name in self.each():
            with self.subTest(page=name):
                self.assertEqual(self.asked(1.4), [self.address])        # a tick too
                self.assertEqual(self.js("document.title"), pages.SECTIONS[name].title)


# what is wrong with a page as it stands; "press" and "text" are a phone's alone
LOOK = r"""((phone) => {
  const W = document.documentElement.clientWidth, out = [], vis = (n) => n.getClientRects().length > 0 && getComputedStyle(n).visibility !== "hidden", say = (what, n) => out.push(what + ": " + (n.className.baseVal || n.className || n.tagName) + " " + n.textContent.trim().slice(0, 40));
  const own = (n) => Array.from(n.childNodes).some((c) => c.nodeType === 3 && c.data.trim());
  if (document.documentElement.scrollWidth > innerWidth) out.push("the page is " + document.documentElement.scrollWidth + " px wide");
  const texts = Array.from(document.body.querySelectorAll("*")).filter((n) => !n.closest("script, svg, noscript") && own(n) && vis(n));
  if (phone) {
    for (const n of texts) if (parseFloat(getComputedStyle(n).fontSize) < 13.99) say("text", n);
    // what stands in a line that is itself pressed (its pointer says so) needs no 44 px of its own
    for (const n of document.querySelectorAll("button, a, input:not([type=radio], [type=checkbox]), label")) {
      if (!vis(n)) continue;
      let p = n;
      while (p && !(["pointer", "text", "default"].includes(getComputedStyle(p).cursor) || p === n) || p && p.getBoundingClientRect().height < 43.5) p = p.parentElement;
      if (!p || (p !== n && !n.closest("label") && getComputedStyle(p).cursor === "auto")) say("press", n);
    }
  }
  const head = document.querySelector(".pg"), foot = document.querySelector(".ft"), rect = (n) => n.getBoundingClientRect();
  const over = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
  for (const box of [head, foot]) {
    const kids = Array.from(box.children).filter(vis);
    for (const n of kids) if (rect(n).left < -1 || rect(n).right > W + 1 || n.scrollWidth > n.clientWidth + 1) say("cut", n);
    if (box === head) kids.forEach((n, i) => { for (const m of kids.slice(0, i)) if (over(rect(n), rect(m))) say("over", n); });
  }
  // a text in a box with a scroll of its own ends where the box does
  const seen = (n) => { const r = rect(n), out = { left: r.left, right: r.right, top: r.top, bottom: r.bottom }; for (let p = n.parentElement; p; p = p.parentElement) if (/auto|scroll/.test(getComputedStyle(p).overflowY)) out.bottom = Math.min(out.bottom, rect(p).bottom); return out; };
  for (const y of [0, 1e6]) {
    scrollTo(0, y);
    for (const n of texts) if (n.closest("main")) for (const m of foot.children) if (over(seen(n), rect(m))) say("the foot over", n);
  }
  if (rect(foot).bottom > innerHeight + 1) out.push("the foot cannot be reached");
  scrollTo(0, 0);
  return Array.from(new Set(out));
})(%s)"""


class Fits(_Every):
    def test_at_every_size_light_and_dark(self):
        for name in self.each():
            for at in self.sizes():
                with self.subTest(page=name, size=at):
                    self.assertEqual(self.js(LOOK % json.dumps(at[:2] in A.PHONES)), [])
                    self.assertEqual(self.js("parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0"), {390: 52, 844: 60, 640: 60}[at[1]] if at[:2] in A.PHONES else 0, "how much stays at the top: on every phone the bar")
                    self.assertEqual(self.js("[document.querySelector('.pg__t').textContent, document.querySelector('.ft__n').textContent, document.querySelector('.pg__more').getAttribute('href')]"), [pages.SECTIONS[name].name, pages.NOTICE, "../index.html"])


class Policy(_Every):
    def test_the_page_cannot_ask_for_anything(self):
        for name in self.each():
            with self.subTest(page=name):
                self.assertEqual(self.js("fetch('http://127.0.0.1:9/').then(() => 'answered', () => 'refused')"), "refused")      # were it let through, it would end on this PC
                self.assertEqual(self.js("(() => { const s = document.createElement('script'); s.textContent = 'window.__ran = 1'; document.head.appendChild(s); return window.__ran || 'refused'; })()"), "refused")
                self.assertEqual(self.js("(() => { const n = document.createElement('b'); n.setAttribute('style', 'color: red'); return n.style.color || 'refused'; })()"), "refused")
                self.assertEqual(self.js("window.__errs"), ["policy: connect-src", "policy: script-src-elem", "policy: style-src-attr"], "it was the policy that refused")
                self.js("window.__errs = []")
                self.page.pump(0.2)
                self.page.take_events("Log.entryAdded")


del _Every                                     # a base class, not a test


class _Moons(A.Page):
    """The invented section of these tests: a bar with moons to pick from and 60 places, each with a copy button."""
    SCRIPT = r"""
  const log = [], bar = alone.bar({ pick: "Pick a moon", find: "Find a moon", query: (q) => { log.push(q); draw(q); } }), list = h("div", "mx__list"), head = h("h2", "mx__h", "");
  function draw(q) {
    bar.at(head.textContent, !!q);
    list.replaceChildren(head, ...Array.from({ length: 60 }, (_, i) => { const n = h("p", "mx__n", "Place " + i + " of " + head.textContent); return h("div", "mx__row", n, alone.copy(n)); }).filter((r) => r.textContent.includes(q)));
  }
  function go(name) { head.textContent = name; bar.shut(); bar.text(""); draw(""); alone.top(list); }
  for (const name of ["Aa", "Bb"]) { const b = h("button", "mx__b", name); b.addEventListener("click", () => { go(name); alone.address.set(name.toLowerCase(), { show: "all", open: null }); }); bar.panel.append(b); }
  alone.root.append(h("div", "mx", bar.node, list));
  go(alone.address.first === "bb" ? "Bb" : "Aa");
  Object.assign(window, { alone: alone, bar: bar, list: list, log: log, time: () => TIME.format(new Date(Date.UTC(2026, 0, 1, 12))) });
"""
    STYLE = ".mx__b { min-height: 44px; }\n.mx__row { display: flex; min-height: 50px; }\n"

    @classmethod
    def setUpClass(cls):
        d = tempfile.TemporaryDirectory()
        cls.addClassCleanup(d.cleanup)
        cls.file = Path(d.name).resolve() / "index.html"
        cls.file.write_bytes(P.invented(cls.SCRIPT, cls.STYLE).encode("utf-8"))
        super().setUpClass()

    def key(self, key):
        for kind in ("keyDown", "keyUp"):
            self.page.call("Input.dispatchKeyEvent", {"type": kind, "key": key, "code": key, "windowsVirtualKeyCode": {"Escape": 27, "Enter": 13}[key]})

    def mouse(self, x, y):
        self.page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})


class Layouts(_Moons):
    def test_the_window_decides_and_a_change_is_told_without_a_load(self):
        self.open()
        self.page.size(320, 640)
        self.js("window.__same = 1; window.__turns = []; alone.onLayout(() => __turns.push(alone.layout()))")
        got = [self.js("alone.layout()") for w, h in A.SIZES if self.page.size(w, h) is None]
        self.assertEqual(got, ["phone", "phone", "phone", "portrait", "portrait", "landscape", "landscape"])
        self.assertEqual(self.js("__turns"), ["portrait", "landscape"])
        for (w, h), name in {(859, 900): "phone", (860, 900): "portrait", (1279, 900): "portrait", (1280, 1066): "landscape", (1280, 1067): "portrait", (1300, 496): "phone", (1300, 497): "landscape"}.items():
            self.page.size(w, h)
            self.assertEqual(self.js("alone.layout()"), name, (w, h))
            # the style's three are the script's: on a phone alone the picker's button is seen; in the narrow landscape the search stands on its own line
            self.assertEqual(self.js("[getComputedStyle(document.querySelector('.bar__at')).display !== 'none', getComputedStyle(document.querySelector('.bar__find')).float]"), [name == "phone", "right" if name == "portrait" else "none"], (w, h))
        self.assertEqual(self.js("window.__same"), 1)
        self.page.size(1280, 900)

    def test_top(self):
        """Under what stays at the top, from below and from above."""
        self.open()
        for (w, h), stick in (((390, 844), 60), ((844, 390), 52), ((960, 1040), 0), ((1280, 900), 0)):
            self.page.size(w, h)
            for start in (1500, 0):
                for under in (0, 30):
                    self.assertEqual(self.js("(() => { scrollTo(0, %d); const n = list.children[12]; alone.top(n, %d); return Math.round(n.getBoundingClientRect().top); })()" % (start, under)), stick + under, (w, h, start))
            self.assertEqual(self.js("(() => { alone.top(document.querySelector('.pg')); return scrollY; })()"), 0)
        self.page.size(1280, 900)

    def test_the_other_pages(self):
        self.open()
        self.assertEqual(self.js("[alone.page('daylight'), alone.page('daylight', '#hurston'), alone.page('nowhere'), alone.root.id]"), ["../daylight/index.html", "../daylight/index.html#hurston", None, "view-host"])


class Bar(_Moons):
    AT = "(() => { const b = document.querySelector('.bar__at'), p = document.querySelector('.bar__panel'); return [b.textContent, b.getAttribute('aria-label'), b.getAttribute('aria-expanded'), b.classList.contains('is-off'), p.getClientRects().length > 0]; })()"

    def test_on_a_phone_the_button_opens_what_can_be_picked(self):
        self.page.size(390, 844)
        self.open()
        self.assertEqual(self.js(self.AT), ["Aa", "Pick a moon, Aa", "false", False, False])
        self.js("scrollTo(0, 900)")
        self.assertEqual(self.js("Math.round(document.querySelector('.bar').getBoundingClientRect().top)"), 0, "it stays at the top")
        for again in (lambda: self.press(".bar__at"), lambda: self.key("Escape")):
            self.press(".bar__at")
            self.assertEqual(self.js(self.AT)[2:], ["true", False, True])
            self.assertLess(self.js("Math.abs(document.querySelector('.bar').getBoundingClientRect().top)"), 1)
            again()
            self.assertEqual((self.js(self.AT)[2:], self.js("scrollY")), (["false", False, False], 900), "and comes back to where the page stood")
        self.press(".bar__at")
        self.press(".mx__b", "Bb")
        self.assertEqual(self.js(self.AT), ["Bb", "Pick a moon, Bb", "false", False, False])
        self.assertLess(self.js("scrollY"), 60)
        self.press(".bar__at")
        self.page.size(960, 1040)
        self.assertEqual(self.js(self.AT)[2:], ["false", False, True], "elsewhere it is always there")
        self.page.size(390, 844)
        self.assertEqual(self.js(self.AT)[2:], ["false", False, False])
        self.page.size(1280, 900)

    def test_it_stays_at_the_top_of_every_phone(self):
        """Of one of 320 px too; with letters twice as large the page is half as wide in them, and nothing stays."""
        self.open()
        top = "(() => { scrollTo(0, 900); return [Math.round(document.querySelector('.bar').getBoundingClientRect().top), document.querySelector('.bar__at').getBoundingClientRect().top === document.querySelector('.bar__find').getBoundingClientRect().top]; })()"
        for w, h in A.PHONES:
            self.page.size(w, h)
            self.assertEqual(self.js(top), [0, True], (w, h))
        self.page.size(195, 422)                                     # 390x844 zoomed to 200 %: what the page is told then
        self.assertLess(self.js(top)[0], -500)
        for w, h in ((390, 844), (320, 640)):                        # and with the browser's own letters twice as large
            self.page.size(w, h)
            self.page.call("Page.setFontSizes", {"fontSizes": {"standard": 32}})
            try:
                self.assertLess(self.js(top)[0], -500)
                self.assertGreaterEqual(self.js("(() => { const t = document.querySelector('.pg__t'), r = t.getBoundingClientRect(), letters = 1.2 * parseFloat(getComputedStyle(t).fontSize); return document.querySelector('.pg').getBoundingClientRect().bottom - (r.top + r.bottom + letters) / 2; })()"), -0.5, "the foot of a y in the head's name is not under the bar")
            finally:
                self.page.call("Page.setFontSizes", {"fontSizes": {"standard": 16}})
        self.page.size(1280, 900)

    def test_the_search(self):
        self.page.size(390, 844)
        self.open()
        self.press(".bar__at")
        self.find("7 of")
        self.assertEqual((self.js("log"), self.js("list.querySelectorAll('.mx__row').length"), self.js(self.AT)[2:]), (["7 of"], 6, ["false", True, False]), "a letter shuts the panel: what is found is seen")
        self.find(" 7 of ")
        self.assertEqual(self.js("log"), ["7 of"], "trimmed, and the same words are not asked twice")
        self.assertEqual(self.js("document.querySelector('.bar__x').hidden"), False)
        self.press(".bar__x")
        self.assertEqual((self.js("log"), self.js("document.querySelector('.bar__find input').value"), self.js("document.querySelector('.bar__x').hidden"), self.js("document.activeElement.tagName")), (["7 of", ""], "", True, "INPUT"))
        self.find("9")
        self.key("Escape")
        self.assertEqual(self.js("log"), ["7 of", "", "9", ""])
        self.js("bar.text('zz')")
        self.assertEqual((self.js("log.length"), self.js("document.querySelector('.bar__find input').value")), (4, "zz"), "written without a question")
        self.assertEqual(self.js("(() => { const i = document.querySelector('.bar__find input'); return [i.placeholder, i.getAttribute('aria-label'), parseFloat(getComputedStyle(i).fontSize) >= 16]; })()"), ["Find a moon", "Find a moon", True])
        self.page.size(1280, 900)


class Copy(_Moons):
    def test_the_name_and_nothing_else(self):
        self.open()
        self.js("window.__got = []; window.__rows = 0; Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async (s) => { __got.push(s); } } }); document.querySelector('.mx__row').addEventListener('click', () => { __rows += 1; })")
        self.js("(() => { const n = document.createElement('p'); n.className = 'mx__after'; n.textContent = 'after it'; document.querySelector('.mx__row').append(n); })()")
        place = "['.copy', '.mx__after', '.mx__n'].map((s) => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })"
        was = self.js(place)
        self.press(".copy")
        self.assertEqual(self.js("(() => { const b = document.querySelector('.copy'); return [__got, b.textContent, b.className, b.querySelector('[role=status]').textContent, b.getAttribute('aria-label'), __rows]; })()"),
                         [["Place 0 of Aa"], "Copied", "copy is-done", "Copied", "Copy the name Place 0 of Aa", 0])
        self.assertEqual(self.js(place), was, "nothing moves, and no name wraps for it")
        self.assertEqual(self.js("(() => { const s = document.querySelector('.copy__s').getBoundingClientRect(), b = document.querySelector('.copy').getBoundingClientRect(); return [s.left >= b.left + 30, Math.abs(s.top + s.bottom - b.top - b.bottom) < 3]; })()"), [True, True], "over what is right of the button")
        time.sleep(1.5)
        self.assertEqual(self.js("document.querySelector('.copy').textContent"), "Copied")
        self.assertTrue(self.page.wait("document.querySelector('.copy').className === 'copy' && document.querySelector('.copy').textContent === ''", 2))

    def test_refused_or_not_there_the_name_is_selected(self):
        self.open()
        for value in ("{ writeText: async () => { throw new Error('no'); } }", "undefined"):
            self.js("getSelection().removeAllRanges(); Object.defineProperty(navigator, 'clipboard', { configurable: true, value: %s })" % value)
            self.press(".mx__row:nth-child(4) .copy")
            self.assertTrue(self.page.wait("document.querySelector('.mx__row:nth-child(4) .copy').classList.contains('is-not')", 2))
            self.assertEqual(self.js("[getSelection().toString(), document.querySelector('.mx__row:nth-child(4) .copy').textContent]"), ["Place 2 of Aa", "Press Ctrl+C"])


class Clock(_Moons):
    now = 1798219080                            # Dec 25, 2026

    def test_a_tick_now_and_each_second_and_at_once_after_a_sleep(self):
        self.open()
        self.js("window.__t = []; alone.tick(() => { throw new Error('a part that throws'); }); alone.tick((ms) => __t.push(ms))")
        self.assertEqual(self.js("__t"), [self.now * 1000])
        self.js("window.__at += 7")
        self.assertTrue(self.page.wait("__t.length > 1", 2))
        self.assertEqual(self.js("__t[1]"), self.now * 1000 + 7)
        for n, what in enumerate(("document.dispatchEvent(new Event('visibilitychange'))", "dispatchEvent(new Event('pageshow'))", "document.dispatchEvent(new Event('resume'))", "dispatchEvent(new Event('focus'))"), 1):
            at = self.now * 1000 + n * 8 * 3600000
            self.assertEqual(self.js("(() => { __t.length = 0; window.__at = %d; %s; return __t; })()" % (at, what)), [at], what + ": before a second passes")
        self.assertEqual(len(self.js("window.__errs")), 1, "the one that throws is said once, and the others go on")
        self.js("window.__errs = []")

    def test_another_time_zone(self):
        plain = lambda: self.js("time()").replace("\u202f", " ")
        self.page.call("Emulation.setTimezoneOverride", {"timezoneId": "Europe/Berlin"})
        self.open()
        self.js("alone.tick(() => 0)")
        self.assertIn(plain(), ("1:00 PM", "13:00"))
        self.page.call("Emulation.setTimezoneOverride", {"timezoneId": "Asia/Tokyo"})
        self.js("dispatchEvent(new Event('focus'))")
        self.assertIn(plain(), ("9:00 PM", "21:00"))
        self.page.call("Emulation.setTimezoneOverride", {"timezoneId": ""})

    def test_hands(self):
        self.open()
        self.assertFalse(self.js("alone.hands()"))
        self.mouse(400, 400)
        self.mouse(420, 400)
        self.assertTrue(self.js("alone.hands()"))
        self.js("window.__at += 19999")
        self.assertTrue(self.js("alone.hands()"))
        self.js("window.__at += 6000")
        self.assertFalse(self.js("alone.hands()"), "a pointer that lies there is no hand")
        self.mouse(420, 400)                                         # the same place again, as a browser may send when the page moves under it
        self.assertFalse(self.js("alone.hands()"))
        for what in ("new KeyboardEvent('keydown', { key: 'a', bubbles: true })", "new WheelEvent('wheel', { bubbles: true })", "new PointerEvent('pointerdown', { bubbles: true })"):
            self.js("window.__at += 60000")
            self.assertFalse(self.js("alone.hands()"))
            self.js("document.body.dispatchEvent(%s)" % what)
            self.assertTrue(self.js("alone.hands()"), what)


class Address(_Moons):
    READ = "[alone.address.first, alone.address.get('show'), alone.address.get('open')]"

    def test_what_stands_in_it(self):
        for tail, want in (("", [None, None, None]), ("#", [None, None, None]), ("#Bb", ["bb", None, None]), ("#bb&show=HALLS", ["bb", "halls", None]), ("#show=halls&open=a%20b", [None, "halls", "a b"]),
                           ("#bb&&=&%zz&show", ["bb", None, None]), ("#%3Cb%3E&show=%", ["<b>", "%", None])):
            self.open(tail)
            self.assertEqual(self.js(self.READ), want, tail)
            self.assertEqual(self.js("location.hash"), tail if tail != "#" else "", "opening writes nothing")

    def test_a_choice_is_written_and_back_leaves_the_page(self):
        self.open("#aa&show=halls&open=x")
        n = self.js("history.length")
        self.press(".mx__b", "Bb")
        self.assertEqual(self.js("location.hash"), "#bb&show=all")
        self.js("alone.address.set('a b', { show: 'c&d' })")
        self.assertEqual((self.js("location.hash"), self.js(self.READ)), ("#a%20b&show=c%26d", ["a b", "c&d", None]))
        self.js("alone.address.set(null, { show: null })")
        self.assertEqual((self.js("location.href"), self.js("history.length")), (self.address, n))

    def test_one_changed_by_hand_is_told(self):
        self.open("#aa")
        self.js("window.__heard = []; alone.address.on(() => __heard.push(alone.address.first)); alone.address.set('bb')")
        self.js("location.hash = '#cc'")
        self.assertTrue(self.page.wait("__heard.length > 0", 2))
        self.assertEqual(self.js("__heard"), ["cc"], "not the page's own")

    def test_a_reload_comes_back_to_the_same_picture(self):
        self.open()
        self.press(".mx__b", "Bb")
        for y in (1234, 987):
            self.js("scrollTo(0, %d); window.__old = 1" % y)
            time.sleep(0.7)                                          # written once the page has come to rest
            self.page.call("Page.reload")
            self.assertTrue(self.page.wait("!window.__old && document.readyState === 'complete' && !!window.list", 5))
            self.assertEqual(self.js("[location.hash, document.querySelector('.mx__h').textContent, scrollY]"), ["#bb&show=all", "Bb", y])


del _Moons


class Front(A.Page):
    drawn = ".fr__a"

    def looks(self, want):
        self.open()
        self.assertEqual(self.js("document.scripts.length"), 0)
        self.assertEqual(self.js("Array.from(document.querySelectorAll('.fr__a'), (a) => [a.firstChild.textContent, a.lastChild.textContent, a.getAttribute('href')])"), want)
        for at in self.sizes():
            with self.subTest(size=at):
                self.assertEqual(self.js(LOOK % json.dumps(at[:2] in A.PHONES)), [])
                self.assertEqual(self.js("document.querySelector('.ft__n').textContent"), pages.NOTICE)
                self.assertGreaterEqual(self.js("Math.min(...Array.from(document.querySelectorAll('.fr__a'), (a) => a.getBoundingClientRect().height))"), 44)

    def test_every_page_there_is(self):
        self.file = pages.DOCS / "index.html"
        self.looks([[s.name, s.line, name + "/index.html"] for name, s in pages.SECTIONS.items()])
        self.assertEqual(self.asked(0.3), [self.address])
        for name in pages.SECTIONS:                                  # each link leads there from disk, and back again
            self.open()
            self.js("document.querySelector('.fr__a[href^=\"%s/\"]').click()" % name)
            self.assertTrue(self.page.wait("!!document.querySelector('#view-host > *')", 10), name)
            self.js("document.querySelector('.pg__more').click()")
            self.assertTrue(self.page.wait("!!document.querySelector('.fr__a')", 10), name)

    def test_with_one_entry_and_with_four(self):
        words = "Every job, what it asks, where it goes and which blueprints it can give."
        with tempfile.TemporaryDirectory() as d:
            self.file = Path(d).resolve() / "index.html"
            for n in (1, 4):
                names = ["moons", "ores", "blueprints", "contracts"][:n]
                one = next(iter(pages.SECTIONS.values()))
                self.file.write_bytes(pages.front([one._replace(key=name, name=name.capitalize(), line=words) for name in names]).encode("utf-8"))
                self.looks([[name.capitalize(), words, name + "/index.html"] for name in names])


class Host:
    """A web host of the test's own: `files` ({path: bytes}) under /repo/, each good for ten minutes, as GitHub sends them."""
    TYPES = {"html": "text/html; charset=utf-8", "js": "text/javascript", "webmanifest": "application/manifest+json", "png": "image/png"}

    def __init__(self, files):
        self.files, self.asked, self.port, self.up = files, [], 0, None
        self.start()

    def start(self):
        host = self

        class Answer(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if host.up is None:              # stopped: a connection the browser had opened ahead gets no answer either
                    self.close_connection = True
                    return
                path = self.path.partition("?")[0].removeprefix("/repo/")
                host.asked.append(path)
                name = path + "index.html" if path.endswith("/") or not path else path
                body = host.files.get(name)
                self.send_response(404 if body is None else 200)
                self.send_header("Content-Type", Host.TYPES.get(name.rpartition(".")[2], "text/html"))
                self.send_header("Cache-Control", "max-age=600")
                self.send_header("Content-Length", str(len(body or b"")))
                self.end_headers()
                self.wfile.write(body or b"")

            def log_message(self, *a):
                pass
        self.up = http.server.ThreadingHTTPServer(("127.0.0.1", self.port), Answer)
        self.up.daemon_threads = True
        self.port = self.up.server_port
        threading.Thread(target=self.up.serve_forever, args=(0.05,), daemon=True).start()

    def stop(self):
        up, self.up = self.up, None
        if up:
            up.shutdown()
            up.server_close()


def as_web(host_js):
    """host.js that takes this PC's own server for a web host, and looks more often than every 5 s."""
    for old, new in (('location.protocol === "https:"', 'location.protocol === "http:"'), ("setInterval(look, 5000)", "setInterval(look, 100)")):
        assert host_js.count(old) == 1, old
        host_js = host_js.replace(old, new)
    return host_js


class _Site(A.Page):
    now = 1798219080
    where = "moons/"
    let_in = staticmethod(as_web)

    def setUp(self):
        self.page.call("Page.navigate", {"url": "about:blank"})
        self.host = Host(self.made(moons="One.", suns=None))
        self.addCleanup(self.host.stop)

    def made(self, **names):
        icons = {p.name: p.read_bytes() for p in pages.DOCS.glob("*.png")}
        return {**P.site(self.let_in, **names), **icons}

    @property
    def address(self):
        return "http://127.0.0.1:%d/repo/%s" % (self.host.port, self.where)

    def controlled(self):
        self.assertTrue(self.page.wait("!!navigator.serviceWorker.controller", 10), "the worker took the page")

    def quiet(self):
        """What the browser itself says of a server that does not answer is no fault of the page. (ERR_FAILED: a page the worker has no copy of.)"""
        self.page.pump(0.1)
        self.assertEqual([t for t in (e["params"]["entry"]["text"] for e in self.page.take_events("Log.entryAdded")) if not re.search("ERR_CONNECTION_REFUSED|ERR_EMPTY_RESPONSE|ERR_FAILED|status of 404", t)], [])

    def opens(self, where, note=None):
        """`where` opens and shows its page, and `note` in its foot."""
        self.where = where
        self.open()
        if note:
            self.assertIn(note, self.js("document.querySelector('.ft').textContent"))

    def later(self, seconds):
        self.js("window.__at += %d" % (seconds * 1000))
        time.sleep(0.4)

    def key(self):
        self.page.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "a", "code": "KeyA"})


class Web(_Site):
    drawn = "#view-host > *, .fr__a"

    def new_version(self, note):
        """The host has another page, the tab asks for the worker an hour on, under a hand, and the new one takes the page."""
        self.host.files = self.made(moons=note, suns=None)
        self.js("window.__worker = navigator.serviceWorker.controller; window.__old = 1; window.__at += 3601000; dispatchEvent(new KeyboardEvent('keydown', { key: 'a' }))")
        self.assertTrue(self.page.wait("navigator.serviceWorker.controller !== window.__worker", 10), "the new worker took the page")

    def anew(self):
        """How often the page was loaded since `new_version`: seen by what a load takes away."""
        return self.js("window.__old") is None

    def test_a_first_visit(self):
        self.open()
        self.controlled()
        self.js("window.__old = 1")
        self.assertEqual(set(self.host.asked) - {"moons/manifest.webmanifest", "icon-192.png"}, {"", "moons/", "suns/", "sw.js"}, "the worker keeps every page")
        self.later(120)
        self.later(120)
        self.assertFalse(self.anew(), "the first worker is no new version")
        self.assertEqual(self.js("fetch('../suns/').then(() => 'answered', () => 'refused')"), "refused", "the page itself may ask for nothing, the worker there or not")
        self.assertEqual(self.js("window.__errs"), ["policy: connect-src"])
        self.js("window.__errs = []")
        self.page.pump(0.2)
        self.page.take_events("Log.entryAdded")

    def test_without_a_network_every_page_still_opens(self):
        self.open()
        self.controlled()
        self.host.stop()
        for where in ("moons/", "suns/", "suns/index.html", "suns/?from=somewhere", "", "index.html"):
            with self.subTest(where=where):
                self.opens(where)
                self.assertEqual(self.js("document.querySelector('.pg__t').textContent"), {"m": "Moons", "s": "Suns"}.get(where[:1], "Pages for Star Citizen"))
        self.where = "nowhere/"
        with self.assertRaises(AssertionError):
            self.open()
        self.quiet()
        self.page.call("Page.navigate", {"url": "about:blank"})
        self.assertTrue(self.page.wait("location.href === 'about:blank'", 5))

    def test_the_network_comes_first_and_what_came_is_kept(self):
        self.open()
        self.controlled()
        files = self.made(moons="Two.", suns=None)
        self.host.files["moons/index.html"] = files["moons/index.html"]      # the page alone: the worker is the old one
        self.opens("moons/", "Two.")
        self.host.files["moons/index.html"] = None                          # gone: the host's own answer is shown, and not kept
        self.page.call("Page.navigate", {"url": self.address})
        self.assertTrue(self.page.wait("document.readyState === 'complete' && !document.querySelector('.pg')", 5))
        self.quiet()
        self.host.stop()
        self.opens("moons/index.html", "Two.")
        self.quiet()

    def test_a_new_version_in_an_open_tab_waits_until_nobody_touches_it(self):
        self.open("#aa")
        self.controlled()
        self.open("#aa")
        self.new_version("Two.")
        for _ in range(4):
            self.later(40)
            self.assertFalse(self.anew(), "not under a hand")
            self.key()
        self.later(61)
        self.assertTrue(self.page.wait("window.__old === undefined && !!document.querySelector('#view-host > *')", 10), "at rest it takes the new one")
        self.assertIn("Two.", self.js("document.querySelector('.ft').textContent"))
        self.assertEqual(self.js("location.hash"), "#aa")
        self.js("window.__old = 1")
        self.later(200)
        self.later(3601)
        self.later(200)
        self.assertFalse(self.anew(), "once")

    def test_one_that_was_opened_for_the_first_time_and_one_nobody_sees(self):
        """A tab of a first visit learns of a new version too. A hidden one takes it at once."""
        self.open()
        self.controlled()
        self.new_version("Two.")
        self.later(1)
        self.assertFalse(self.anew())
        self.js("Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' })")
        self.assertTrue(self.page.wait("window.__old === undefined && document.querySelector('.ft').textContent.includes('Two.')", 10))

    def test_asked_once_an_hour_and_no_network_is_no_fault(self):
        self.open()
        self.controlled()
        n = self.host.asked.count("sw.js")
        self.later(3500)
        self.assertEqual(self.host.asked.count("sw.js"), n)
        self.later(101)
        self.assertTrue(self.page.wait("true", 1))
        self.assertEqual(self.host.asked.count("sw.js"), n + 1)
        self.later(1800)
        self.assertEqual(self.host.asked.count("sw.js"), n + 1)
        self.host.stop()
        self.js("window.__old = 1")
        self.later(1801)
        self.host.start()
        self.later(60)
        self.assertEqual(self.host.asked.count("sw.js"), n + 1, "not again at once")
        self.later(3601)
        self.assertEqual(self.host.asked.count("sw.js"), n + 2)
        self.assertFalse(self.anew())
        self.quiet()

    def test_the_home_screen(self):
        self.open()
        got = self.page.call("Page.getAppManifest")
        self.assertEqual((got["url"], got["errors"]), (self.address + "manifest.webmanifest", []))
        ids = []
        for self.where in ("moons/", "suns/"):
            self.open()
            ids.append(self.page.call("Page.getAppId")["appId"])
            self.assertEqual(self.page.call("Page.getInstallabilityErrors")["installabilityErrors"], [])
        self.assertEqual(ids, [self.address.replace("suns/", w) for w in ("moons/", "suns/")], "two pages are two apps")
        self.assertEqual(self.js("(async () => { const i = new Image(); i.src = document.querySelector('link[rel=apple-touch-icon]').href; await i.decode(); return i.naturalWidth; })()"), 192)


class NotOnTheWeb(_Site):
    let_in = staticmethod(lambda s: s)
    NOTHING = "(async () => [(await navigator.serviceWorker.getRegistrations()).length, (await caches.keys()).length, document.querySelectorAll('link[rel=manifest], link[rel=apple-touch-icon]').length])()"

    def test_the_dashboards_service_and_a_disk(self):
        """The page as it is, from this PC's server, with a slash at the end of its address and without; then as a file."""
        self.host.files["moons"] = self.host.files["moons/index.html"]
        for where in ("moons/", "moons"):
            self.opens(where)
            self.assertEqual(self.js(self.NOTHING), [0, 0, 0])
            self.assertEqual(self.js("document.querySelector('.pg__more').href"), self.address[:self.address.index("moons")] if where == "moons/" else self.address[:self.address.index("repo/")], where)
        self.assertNotIn("sw.js", self.host.asked)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d).resolve() / "index.html"
            f.write_bytes(self.host.files["moons/index.html"])
            self.page.call("Page.navigate", {"url": f.as_uri()})
            self.assertTrue(self.page.wait("location.protocol === 'file:' && !!document.querySelector('.mx')", 10))
            self.assertEqual(self.js("document.querySelectorAll('link[rel=manifest], link[rel=apple-touch-icon]').length"), 0)


class Installed(_Site):
    """`sc-alone:<name>` in the browser's storage: the last address, for a page that starts with none."""
    let_in = staticmethod(lambda s: s.replace("    return { root:", "    window.address = address;\n    return { root:"))
    READ = "[document.querySelector('.mx').textContent, location.hash, localStorage.getItem('sc-alone:moons')]"

    def setUp(self):
        super().setUp()
        self.open()
        self.js("localStorage.clear()")

    def before(self, source):
        """`source` runs before the page's own script from the next load on. -> takes it away again"""
        n = [self.page.call("Page.addScriptToEvaluateOnNewDocument", {"source": source})["identifier"]]
        gone = lambda: n and self.page.call("Page.removeScriptToEvaluateOnNewDocument", {"identifier": n.pop()})
        self.addCleanup(gone)
        return gone

    def app(self):
        """As an installed app: Edge's own emulation of media has no display-mode, so the page is told here."""
        return self.before("(() => { const real = window.matchMedia.bind(window); window.matchMedia = (q) => (/display-mode/.test(q) ? { matches: q === '(display-mode: standalone)' } : real(q)); })()")

    def test_the_last_address(self):
        tab = self.app()
        self.open()
        self.assertEqual(self.js(self.READ), ["none", "", None], "the first start is the section's own")
        self.js("address.set('Bb', { show: 'halls' })")
        self.open()
        self.assertEqual(self.js(self.READ), ["bb", "#Bb&show=halls", "#Bb&show=halls"])
        self.js("location.hash = '#cc'")
        self.assertTrue(self.page.wait("localStorage.getItem('sc-alone:moons') === '#cc'", 2), "one changed by hand too")
        self.open("#dd")
        self.assertEqual(self.js(self.READ), ["dd", "#dd", "#cc"], "an address of its own comes first, and opening writes nothing")
        self.where = "suns/"
        self.open()
        self.assertEqual(self.js("document.querySelector('.mx').textContent"), "none", "each page has its own")
        self.where = "moons/"
        tab()
        self.open()
        self.assertEqual(self.js(self.READ), ["none", "", "#cc"], "in a tab the address is the visitor's")
        self.js("address.set('ee'); address.set(null)")
        self.assertEqual(self.js(self.READ)[2], None)

    def test_broken_or_refused(self):
        self.app()
        for bad in ("x", "https://example.org/#aa", "", "javascript:1"):
            self.js("localStorage.setItem('sc-alone:moons', %s)" % json.dumps(bad))
            self.open()
            self.assertEqual(self.js("[document.querySelector('.mx').textContent, location.href]"), ["none", self.address])
        self.before("Object.defineProperty(window, 'localStorage', { get() { throw new DOMException('no', 'SecurityError'); } })")
        self.open()
        self.js("address.set('bb')")
        self.assertEqual(self.js("[document.querySelector('.mx').textContent, location.hash]"), ["none", "#bb"])


del _Site


if __name__ == "__main__":
    unittest.main()
