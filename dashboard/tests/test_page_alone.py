"""Every page of docs/ in a real browser, opened from disk (plan T1160): what is true of all the pages tools/pages.py makes, as a
loop over `pages.SECTIONS`. What is one section's own is in test_page_alone_<name>.py; the base class in alone_page.py.

- `Opens`: from its `file:` address with no error and no request but itself. `Fits`: no sideways scroll at any size, light and
  dark. `Policy`: the page cannot ask for anything.

Skipped without Edge. Run: `python -m unittest discover -s dashboard/tests -p "test_page_alone*.py"`.
"""
import unittest

import alone_page as A
from alone_page import pages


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
    def test_nothing_is_wider_than_the_window(self):
        for name in self.each():
            for at in self.sizes():
                with self.subTest(page=name, size=at):
                    self.assertLessEqual(self.js("document.documentElement.scrollWidth - innerWidth"), 0)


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


if __name__ == "__main__":
    unittest.main()
