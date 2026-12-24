"""A planet's ground on the page (Nyx I, T1075): Mining's strip of the grounds around the town, Now's records of the
town, Travel's towns for the picked ores.

The models are `views`' own, from `test_surface.py`'s invented log lines and the committed tables; the page and its feed
are `test_page_free.py`'s. The price table is never this PC's own (T1139): a SELL line on each card decides what else stands,
so the strip is checked with the invented table of the other page tests and with none. Needs Edge on Windows. Run:
    python -m unittest discover -s dashboard/tests -p "test_page_surface.py"
"""
import copy
import json
import unittest
from pathlib import Path

import browser_gate
import test_page_free as PF
import test_surface as TS
from scdash import views as VW
from scdash.refdata import RefData

# the price tables: as the service has one (invented figures), and a service without one
PRICES, NO_PRICES = (RefData(prices=str(Path(__file__).with_name(n))) for n in ("prices_fixture.json", "no-prices.json"))
# what stands in the view beside the ground strip and the free blocks: each block's height, and every unit the fit dropped
STANDS = r"""(() => {
  const own = Array.from(document.getElementById('view-host').children).filter((n) => !n.matches('.grnd, .blk--free'));
  return { blocks: own.map((n) => [n.dataset.key, Math.round(n.getBoundingClientRect().height)]),
           cut: own.flatMap((n) => [n, ...n.querySelectorAll('.is-cut')]).filter((n) => n.classList.contains('is-cut')).map((n) => n.textContent.slice(0, 60)) };
})()"""
# the height the strip could have: what the view without it leaves, with the 8 px that its bottom padding may give (app.js
# SNUG_PX) and the pixel overflows() lets pass; and what the strip needs, the gap under it included
ROOM = r"""(() => {
  const V = document.getElementById('view'), H = document.getElementById('view-host'), full = %d;
  const foot = Math.max(...Array.from(H.children).filter((n) => n.getClientRects().length).map((n) => n.getBoundingClientRect().bottom));
  return V.getBoundingClientRect().bottom - (full - 8) - foot + 1;
})()"""
NEEDS = r"""(() => {
  const g = document.querySelector('.grnd'), was = g.classList.contains('is-cut');
  g.classList.remove('is-cut');
  const px = g.nextElementSibling.getBoundingClientRect().top - g.getBoundingClientRect().top;
  g.classList.toggle('is-cut', was);
  return px;
})()"""
PADDING = "(() => { const v = document.getElementById('view'), was = v.style.paddingBottom; v.style.paddingBottom = ''; const px = parseFloat(getComputedStyle(v).paddingBottom); v.style.paddingBottom = was; return px; })()"
DRAWN = "!!document.querySelector('.grnd:not(.is-cut)')"
PICKS = ((), ("Gold",), ("Copper", "Torite"), ("Copper", "Aluminum", "Gold"), ("Copper", "Torite", "Aluminum", "Gold", "Iron"))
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

    def model(self, view, log, *ores, ref=PRICES, controls=False):
        self.logs[log].state.ref = ref
        m = json.loads(json.dumps(VW.model(TS.context(self.logs[log], ores), view, {"name": view})))
        return dict(m, controls=m["controls"] if controls else None, free=PF.free("flight", "doors"))

    def draw(self, view, m):
        self.show(view, m, hands={"context": "none"} if m["controls"] else None)       # the controls drawn, or hidden as the user has them
        self.assertTrue(self.page.wait("document.getElementById('view-host').classList.contains('v--%s')" % view, 10))
        self.assertFalse(self.page.js("document.getElementById('view').classList.contains('is-over')"), "the view fits its region")

    def bad(self, sel):
        self.assertEqual(self.page.js(BAD % json.dumps(sel)), [])


@PF.NEEDS_EDGE
@browser_gate.real_browser
class Mining(_Ground):
    def two(self, ref, *ores):
        """The view without the strip's data, then with it: what the rest draws both times, and the room it leaves."""
        m = self.model("mining", "down", *ores, ref=ref)
        self.draw("mining", {k: v for k, v in m.items() if k != "ground"})
        before, room = self.page.js(STANDS), self.page.js(ROOM % self.page.js(PADDING))
        self.draw("mining", m)
        self.assertEqual(self.page.js(STANDS), before, "no block of the view's pays, none of its lines")
        return m, room

    def test_the_strip_stands_first_and_costs_nothing(self):
        """The user's frame. With prices the cards' SELL lines take the strip's room: with none picked, two or five."""
        for ref, strip, spots in ((NO_PRICES, (1, 1, 0, 0, 1), (0, 1, 1, 0, 0)), (PRICES, (0, 1, 0, 0, 0), (0, 1, 0, 0, 0))):
            for ores, drawn, listed in zip(PICKS, strip, spots):
                with self.subTest(prices=ref is PRICES, ores=ores):
                    m, _ = self.two(ref, *ores)
                    self.assertEqual(any(o.get("sell") for o in m["ores"]), ref is PRICES, "the table this case is about")
                    self.assertEqual(self.page.js("Array.from(document.getElementById('view-host').children).slice(0, 3).map((n) => n.dataset.key)")[1], "ground")
                    self.assertEqual(self.page.js("document.querySelectorAll('.bsl:not(.is-cut)').length > 0"), bool(listed))
                    self.assertEqual(self.page.js(DRAWN), bool(drawn))
                    if not drawn:
                        continue
                    self.assertIn("Ground near Baltz's Main SiteRocky Hold", self.page.js(TEXT % json.dumps(".grnd:not(.is-cut)")))
                    marked = self.page.js("Array.from(document.querySelectorAll('.grnd .scan__k--target')).map((n) => n.textContent)")
                    self.assertEqual(sorted(marked), sorted(o for o in ores if o not in ("Torite", "Iron")))
                    self.bad(".grnd, .grnd *")

    def test_in_every_frame_it_costs_nothing_and_stands_where_it_fits(self):
        """T1139: the strip came back before the readings list's foot and before the snug pass's SELL line, in their room."""
        for frame in PF.FRAMES:
            self.frame(frame)
            for ref in (NO_PRICES, PRICES):
                for ores in PICKS:
                    with self.subTest(frame=frame, prices=ref is PRICES, ores=ores):
                        _, room = self.two(ref, *ores)
                        needs = self.page.js(NEEDS)
                        if abs(needs - room) > 1:                # nearer than a pixel, the browser's rounding decides
                            self.assertEqual(self.page.js(DRAWN), needs < room, "%.1f px for the strip, %.1f left" % (needs, room))

    def test_with_the_controls_shown_only_their_text_pays(self):
        """PG-14: they shrink before anything gives way. The strip takes that much and no more, or it is not drawn."""
        for frame, ores, drawn in (("P-off", ("Gold",), True), ("P-off", ("Copper", "Torite"), True), ("L-off", ("Gold",), False), ("L-on", ("Copper", "Torite"), False)):
            with self.subTest(frame=frame, ores=ores):
                self.frame(frame)
                m, got = self.model("mining", "down", *ores, controls=True), []
                for x in ({k: v for k, v in m.items() if k != "ground"}, m):
                    self.draw("mining", x)
                    stands = self.page.js(STANDS)
                    got.append((dict(stands["blocks"]).pop("ctl"), dict(stands, blocks=[b for b in stands["blocks"] if b[0] != "ctl"])))
                self.assertEqual(got[1][1], got[0][1], "no other block pays, no line")
                self.assertEqual(self.page.js(DRAWN), drawn)
                (self.assertLess if drawn else self.assertEqual)(got[1][0], got[0][0], "the controls' height")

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
