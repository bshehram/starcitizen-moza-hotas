"""Every page of docs/ in a real browser, opened from disk (plan T1160): what is true of all the pages tools/pages.py makes, as a
loop over `pages.SECTIONS`, and what the frame gives a section (`alone` in dashboard/web/alone/host.js), on an invented one. What
is one section's own is in test_page_alone_<name>.py; the base class in alone_page.py.

- `Opens`: from its `file:` address with no error and no request but itself. `Fits`: at every size, light and dark, no sideways
  scroll, the head and the foot whole; on a phone nothing to press under 44 px and no text under 14 px. `Policy`: the page
  cannot ask for anything.
- `Layouts`, `Bar`, `Copy`, `Clock`, `Address`: `alone`, each of its functions.

Skipped without Edge. Run: `python -m unittest discover -s dashboard/tests -p "test_page_alone*.py"`.
"""
import json
import tempfile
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


class Fits(_Every):
    # what is wrong with the page as it stands; "press" and "text" are a phone's alone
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
      for (const y of [0, 1e6]) {
        scrollTo(0, y);
        for (const n of texts) if (n.closest("main")) for (const m of foot.children) if (over(rect(n), rect(m))) say("the foot over", n);
      }
      if (rect(foot).bottom > innerHeight + 1) out.push("the foot cannot be reached");
      scrollTo(0, 0);
      return Array.from(new Set(out));
    })(%s)"""

    def test_at_every_size_light_and_dark(self):
        for name in self.each():
            for at in self.sizes():
                with self.subTest(page=name, size=at):
                    self.assertEqual(self.js(self.LOOK % json.dumps(at[:2] in A.PHONES)), [])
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
        for (w, h), name in {(859, 900): "phone", (860, 900): "portrait", (1199, 900): "portrait", (1200, 1000): "landscape", (1200, 1001): "portrait", (1300, 496): "phone", (1300, 497): "landscape"}.items():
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
        place = "(() => { const r = document.querySelector('.copy').getBoundingClientRect(); return [r.left, r.top, r.height]; })()"
        was = self.js(place)
        self.press(".copy")
        self.assertEqual(self.js("(() => { const b = document.querySelector('.copy'); return [__got, b.textContent, b.className, b.querySelector('[role=status]').textContent, b.getAttribute('aria-label'), __rows]; })()"),
                         [["Place 0 of Aa"], "Copied", "copy is-done", "Copied", "Copy the name Place 0 of Aa", 0])
        self.assertEqual(self.js(place), was, "nothing moves")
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


if __name__ == "__main__":
    unittest.main()
