"""A planet's ground on the page (Nyx I, T1075): Mining's strip of the grounds around the town, Now's records of the
town, Travel's towns for the picked ores.

The models are `views`' own, from `test_surface.py`'s invented log lines and the committed tables; the page and its feed
are `test_page_free.py`'s. Needs Edge on Windows. Run:
    python -m unittest discover -s dashboard/tests -p "test_page_surface.py"
"""
import copy
import json
import unittest

import browser_gate
import test_page_free as PF
import test_surface as TS
from scdash import views as VW

# what stands in the view beside the ground strip and the free blocks: each block's height, and every unit the fit dropped
STANDS = r"""(() => {
  const own = Array.from(document.getElementById('view-host').children).filter((n) => !n.matches('.grnd, .blk--free'));
  return { blocks: own.map((n) => [n.dataset.key, Math.round(n.getBoundingClientRect().height)]),
           cut: own.flatMap((n) => [n, ...n.querySelectorAll('.is-cut')]).filter((n) => n.classList.contains('is-cut')).map((n) => n.textContent.slice(0, 60)) };
})()"""
# every text drawn in `sel`: too small, past its box, or past the view's right edge
BAD = r"""((sel) => {
  const v = document.getElementById('view').getBoundingClientRect(), bad = [];
  for (const n of document.querySelectorAll(sel)) {
    if (!n.getClientRects().length || n.closest('.is-cut')) continue;
    const r = n.getBoundingClientRect(), text = Array.from(n.childNodes).some((x) => x.nodeType === 3 && x.data.trim());
    if (text && parseFloat(getComputedStyle(n).fontSize) < 17.99) bad.push(['small', n.textContent.slice(0, 40)]);
    if (n.scrollWidth > n.clientWidth + 1 && getComputedStyle(n).overflowX !== 'visible') bad.push(['cut', n.textContent.slice(0, 60)]);
    if (r.right > v.right + 1) bad.push(['out', n.textContent.slice(0, 60)]);
  }
  return bad;
})(%s)"""
TEXT = "(document.querySelector(%s) || { textContent: null }).textContent"


def logs():
    down, fly, levski, toward = TS.Log(), TS.Log(), TS.Log(), TS.Log()
    down.down()
    fly.fly()
    for x in (levski, toward):
        x.line(6, TS.TravelThere.LEVSKI)
    toward.line(10, TS.TravelThere.TARGET)
    return {"down": down, "fly": fly, "levski": levski, "toward": toward}


@PF.NEEDS_EDGE
@browser_gate.real_browser
class _Ground(PF._Page):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.logs = logs()

    def model(self, view, log, *ores):
        m = json.loads(json.dumps(VW.model(TS.context(self.logs[log], ores), view, {"name": view})))
        return dict(m, controls=None, free=PF.free("flight", "doors"))

    def draw(self, view, m):
        self.show(view, m)
        self.assertTrue(self.page.wait("document.getElementById('view-host').classList.contains('v--%s')" % view, 10))
        self.assertFalse(self.page.js("document.getElementById('view').classList.contains('is-over')"), "the view fits its region")

    def bad(self, sel):
        self.assertEqual(self.page.js(BAD % json.dumps(sel)), [])


@PF.NEEDS_EDGE
@browser_gate.real_browser
class Mining(_Ground):
    def test_the_strip_stands_first_and_costs_nothing(self):
        for ores in ((), ("Gold",), ("Copper", "Torite"), ("Copper", "Torite", "Aluminum", "Gold", "Iron")):
            with self.subTest(ores=ores):
                m = self.model("mining", "down", *ores)
                self.draw("mining", {k: v for k, v in m.items() if k != "ground"})
                before = self.page.js(STANDS)
                self.draw("mining", m)
                self.assertEqual(self.page.js(STANDS), before, "no block of the view's pays, none of its lines")
                self.assertEqual(self.page.js("Array.from(document.getElementById('view-host').children).slice(0, 3).map((n) => n.dataset.key)")[1], "ground")
                # two picks keep their best spots, which stand since a long range wraps in the card (T1081): the strip, before
                # every line of the cards in the order of giving way, pays for them
                two = ores == ("Copper", "Torite")
                self.assertEqual(self.page.js("document.querySelectorAll('.bsl:not(.is-cut)').length") > 0, two or ores == ("Gold",))
                self.assertEqual(self.page.js("!!document.querySelector('.grnd:not(.is-cut)')"), not two)
                if two:
                    continue
                self.assertIn("Ground near Baltz's Main SiteRocky Hold", self.page.js(TEXT % json.dumps(".grnd:not(.is-cut)")))
                marked = self.page.js("Array.from(document.querySelectorAll('.grnd .scan__k--target')).map((n) => n.textContent)")
                self.assertEqual(sorted(marked), sorted(o for o in ores if o not in ("Torite", "Iron")))
                self.bad(".grnd, .grnd *")

    def test_over_the_planet_the_long_words_stay_in_the_card(self):
        """The towns behind an ore's ground once ran past the card, and the view gave every other block up for it."""
        for frame in PF.FRAMES:
            for ores in (("Gold",), ("Copper", "Torite")):
                with self.subTest(frame=frame, ores=ores):
                    self.frame(frame)
                    self.draw("mining", self.model("mining", "fly", *ores))
                    self.assertFalse(self.page.js("!!document.querySelector('.grnd')"))
                    self.bad(".ore__head, .ore__tier")
                    self.assertEqual(self.page.js("document.querySelectorAll('.ore:not(.is-cut)').length"), len(ores))

    def test_an_odd_ground_draws_nothing_or_what_it_has(self):
        m = self.model("mining", "down")
        for odd in (None, 7, "x", [], {}, {"rows": 3}, {"rows": [None, 4, {}, {"ground": 5}]}):
            self.draw("mining", dict(m, ground=odd))
            self.assertFalse(self.page.js("!!document.querySelector('.grnd')"), odd)
        self.draw("mining", dict(m, ground={"rows": [{"ground": "<b>arid</b>", "ores": [{"name": 4}, None, {"name": "<i>x</i>"}]}]}))
        self.assertEqual(self.page.js(TEXT % json.dumps(".grnd")), "<b>arid</b><i>x</i>")


@PF.NEEDS_EDGE
@browser_gate.real_browser
class NowAndTravel(_Ground):
    def test_the_town_and_its_records(self):
        m = self.model("now", "down")
        m["where"] = json.loads(json.dumps(VW._where_on_ground(TS.context(self.logs["down"]), TS.STREAM)))
        for where in (m["where"], None):                         # the stream's planet with the log's town; the log alone
            self.draw("now", dict(m, where=where))
            self.assertEqual(self.page.js(TEXT % json.dumps(".place__name")), "Near Baltz's Main Site")
            self.assertEqual(self.page.js(TEXT % json.dumps(".now__place .cap")), "You are")       # not "You are at" "Near ..."
            self.assertEqual(self.page.js(TEXT % json.dumps(".place__sub")), "Rocky Hold, Eastern Expanse, Nyx I")
        self.assertEqual(self.page.js("Array.from(document.querySelector('.now__site .hblk__h').children).slice(0, 2).map((n) => n.textContent)"),
                         ["Near Baltz's Main Site", "Rocky Hold"])          # T1081: the map's name, the town's own after it
        self.assertEqual(self.page.js("Array.from(document.querySelectorAll('.site .ofact')).map((n) => [n.children[0].textContent, n.children[1].textContent])"),
                         [[r["k"], r["text"]] for r in m["site"]["rows"]])
        self.bad(".now__site *")
        for odd in (None, 3, [], {"rows": "x"}, {"rows": [{"k": 1, "text": "y"}, None]}):
            self.draw("now", dict(copy.deepcopy(m), site=odd))
            self.assertFalse(self.page.js("!!document.querySelector('.now__site')"), odd)

    def test_the_towns_for_the_picked_ores(self):
        for log, key, head in (("toward", "arrive", "On arrival"), ("levski", "go", "Where your picks stand")):
            m = self.model("travel", log, "Copper", "Torite")
            want = m["arrive"] if log == "toward" else m["go"]["lines"]
            self.draw("travel", m)
            block = "#view-host > [data-key=\"%s\"]" % key
            self.assertIn(head, self.page.js(TEXT % json.dumps(block)))
            self.assertEqual(self.page.js("Array.from(document.querySelectorAll(%s)).map((n) => n.textContent)" % json.dumps(block + " li")), want)
            self.assertEqual(want[-1], "No ship services on the surface: refuel and claim at Levski")
            self.bad(block + " *")


if __name__ == "__main__":
    unittest.main()
