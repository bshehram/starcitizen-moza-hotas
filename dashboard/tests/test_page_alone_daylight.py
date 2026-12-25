"""docs/daylight/index.html in a real browser, opened from disk (plan T1160, stage A): Daylight on a page of its own.
What is true of every page is in test_page_alone.py; the base class and its helpers in alone_page.py.

- `Opens`: the bodies, the regions, the light as the service works it out; the search; the clock's tick; what fits at 1280x900
  and 1080x1920. `Address`: the planet in the `#`, both ways. `Rules`: no rule of style.css that dresses the section stands
  outside the marks. `Sun`: every place's light and local time, to the ms, against scdash/daylight.py.

The clock is the test's (`Date.now`). The page is read as the dashboard's own section is (test_page_section_daylight.READ).
Skipped without Edge. Run: `python -m unittest discover -s dashboard/tests -p "test_page_alone_daylight.py"`.
"""
import json
import tempfile
import unittest
from pathlib import Path

import alone_page as A
import test_page_section_daylight as S
from alone_page import pages
from scdash import daylight as DL

SITES, T0, MIN = S.SITES, S.T0, 60000


class _Day(A.Page):
    name, now, drawn, search = "daylight", T0, ".ds__row", ".dsp__find input"

    def open(self, tail=""):
        super().open(tail)
        return self.read()

    def press(self, css, text=""):
        super().press(css, text)
        return self.read()

    def read(self):
        return self.js(S.READ)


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

    def test_what_fits(self):
        for w, h in ((1280, 900), (1080, 1920), (1920, 1080), (860, 1100)):
            self.page.size(w, h)
            for tail, chip in (("", None), ("#hurston", None), ("", "All")):
                at = self.open(tail)
                if chip:
                    at = self.press(".ds__bar .seg__b", chip)
                with self.subTest(size=(w, h), tail=tail, chip=chip):
                    self.assertEqual(at["bad"], [])
                    self.assertGreaterEqual(at["small"], 18)
                    self.assertLessEqual(at["tall"], 1)
                    self.assertGreater(at["sight"], 3)
                    self.assertEqual(self.js("document.documentElement.scrollWidth - innerWidth"), 0)      # the page itself scrolls down, never sideways
        self.page.size(1280, 900)


class Address(_Day):
    def test_it_opens_on_the_planet_in_it(self):
        for tail, body in (("#hurston", "Hurston"), ("#Pyro-IV", "Pyro IV"), ("", "Nyx I"), ("#", "Nyx I"), ("#nowhere", "Nyx I"), ("#%3Cb%3E", "Nyx I")):
            self.assertEqual(self.open(tail)["body"], body, tail)

    def test_a_pick_is_written_into_it(self):
        self.open()
        self.assertEqual(self.js("location.hash"), "", "opening writes nothing")
        n = self.js("history.length")
        for body, tail in (("Hurston", "#hurston"), ("Daymar", "#daymar"), ("Nyx I", "#nyx-i")):
            self.assertEqual((self.press(".dsp__b", body)["body"], self.js("location.hash")), (body, tail))
        self.assertEqual(self.js("history.length"), n, "Back leaves the page")

    def test_one_changed_by_hand_is_followed(self):
        self.open("#hurston")
        for tail, body in (("#yela", "Yela"), ("#nowhere", "Nyx I"), ("#yela", "Yela"), ("", "Nyx I")):
            self.js("location.hash = %s" % json.dumps(tail))
            self.assertTrue(self.page.wait("document.querySelector('.ds__body').textContent === %s" % json.dumps(body), 3), tail)


class Rules(_Day):
    # rules that fit the section, stay outside the marks and change nothing in it
    LEFT = {".si > b, .sticks__note,": "every text apart from its neighbors' direction: the names are English",
            "@container page (orientation: portrait) | .seg__b {": "a padding the section's own rule sets again"}

    def test_none_that_fits_the_section_is_left_out(self):
        self.open()
        found = set()
        for step in (lambda: None, lambda: self.js("document.querySelector('.ds__row--region').click()"), lambda: self.press(".ds__bar .seg__b", "All"), lambda: self.press(".ds__gf .seg__b", "No trees"),
                     lambda: self.press(".dsp__b", "Hurston"), lambda: self.press(".dsp__b", "Lyria"), lambda: self.find("mill"), lambda: self.find("covalax")):
            step()
            found |= self.left_out(".ds", self.LEFT)
        self.assertEqual(found, set(), "put it between the marks, or say in LEFT why the page needs it not")
        self.assertEqual(self.met, set(self.LEFT), "LEFT names a rule that is no longer there")


class Sun(_Day):
    """The page's own `dsLight` and `dsLocal`, handed out by one more line of script, against the service's arithmetic."""

    @classmethod
    def setUpClass(cls):
        d = tempfile.TemporaryDirectory()
        cls.addClassCleanup(d.cleanup)
        cls.file = Path(d.name).resolve() / "index.html"
        cls.file.write_bytes(pages.render(pages.SECTIONS["daylight"], "  window.sun = { light: dsLight, local: dsLocal, data: DATA };\n").encode("utf-8"))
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


del _Day                                       # a base class, not a test


if __name__ == "__main__":
    unittest.main()
