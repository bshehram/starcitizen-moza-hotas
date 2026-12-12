"""Each ore's best spots on the page (T525 part P, T536; DECISIONS PG-21; the design's
option B): the spot list on Mining's picked-ore cards, the half cards' BEST line, and the ore table's
one open row.

One service on samples/run_a.log at the arrival at ARC-L4 (Stanton, the place from the log), with no
plan; Mining is hand-picked and the ores are picked through the service, so the cards and the catalog
carry the model's own `best_spots` (scdash/bestspots.py, T534). EDIT and PICKER_HOOK (test_page_browser)
put on the page what the service does not send: a refinery with no position, a bonus with no report,
an ore with fewer spots, no spot in the place's system, a null list and an older payload with no
`best_spots` at all. Each check compares the drawing with the model the page was given, never with
figures typed here: the page ranks and words nothing of its own but its labels.

`T536_CAPTURES=<folder>` saves a capture of each frame of the giving-way test. Skips without Edge."""

import json
import os
import time
import unittest
import urllib.request
from pathlib import Path

import browser_gate
import test_page_browser as PB

# the four frames of the design: portrait and landscape, the
# terminal's band on and off
FRAMES = (("P-on", 1080, 1920, "on"), ("P-off", 1080, 1920, "off"), ("L-on", 1920, 1080, "on"), ("L-off", 1920, 1080, "off"))
# the card's kinds of line with their levels (app.js FACT_CUT): the highest goes first; MODULES (T552, T559;
# DECISIONS PG-22, design option B) at 2.75, after QUALITY and before the spot list
LEVEL = {"sell": 2.5, "crafts": 2.6, "spots": 2.7, "best": 2.7, "found": 2.7, "modules": 2.75, "quality": 2.8, "most": 2.9}
NO_REF = "The nearest refinery is not known: the spot has no position, or its system has no refinery with one"

# Each card as drawn: its name, its kinds of line (cut or not), the spot list's head, note and rows (each
# row's cells' text), the refinery cells' titles, the bonuses' classes, FOUND's text and the BEST line.
READ = r"""
(() => {
  const txt = (e) => (e ? e.textContent : null);
  return Array.from(document.querySelectorAll('#view-host .ore')).map((c) => {
    const l = c.querySelector('.bsl');
    const b = c.querySelector('.ofact[data-group="best"] dd > span');
    return { name: txt(c.querySelector('.ore__name')), half: c.classList.contains('ore--half'),
      kinds: Array.from(c.querySelectorAll('[data-group]')).map((n) => [n.dataset.group, n.classList.contains('is-cut'), +n.dataset.cut]),
      list: l ? { cut: l.classList.contains('is-cut'), tag: l.parentNode.tagName, n: txt(l.querySelector('.bsl__n')),
                  grade: txt(l.querySelector('.bsl__grade b')), own: txt(l.querySelector('.bsl__grade .bq')),
                  note: txt(l.querySelector('.bsl__note')),
                  rows: Array.from(l.querySelectorAll('.bsl__row')).map((r) => Array.from(r.children).map((x) => x.textContent)),
                  names: Array.from(l.querySelectorAll('.bsl__name')).map((x) => x.title),
                  refs: Array.from(l.querySelectorAll('.bsl__ref')).map((x) => x.title),
                  tones: Array.from(l.querySelectorAll('.bsl__bonus b')).map((x) => x.className) } : null,
      found: txt(c.querySelector('.ofact[data-group="found"] dd')),
      best: b ? { text: b.textContent, title: b.title, lead: txt(b.querySelector('.bq')) } : null };
  });
})()
"""

# What a frame shows, measured: per card its kinds drawn, the name whole, the list's cells whole and
# inside the card; text under 18 px outside the controls block; the view's overflow; the controls' step.
MEASURE = r"""
(() => {
  const out = { cards: [], small: [], over: false, step: null };
  const v = document.getElementById('view');
  out.over = v.scrollHeight > v.clientHeight + 1;
  const ctl = document.querySelector('#view-host [data-key="ctl"]');
  out.step = ctl ? (ctl.classList.contains('is-cut') ? 'off' : ctl.dataset.step || 'full') : null;
  for (const c of document.querySelectorAll('#view-host .ore')) {
    const cr = c.getBoundingClientRect();
    const name = c.querySelector('.ore__name');
    const drawn = c.getClientRects().length > 0;
    const card = { drawn: drawn, kinds: {}, nameWhole: !!name && name.scrollWidth <= name.clientWidth + 1 && name.scrollHeight <= name.clientHeight + 1,
                   cells: [] };
    for (const n of c.querySelectorAll('[data-group]')) card.kinds[n.dataset.group] = !n.classList.contains('is-cut');
    for (const x of c.querySelectorAll('.bsl__share, .bsl__odds, .bsl__d, .bsl__bonus, .bsl__sys, .bsl__name, .bsl__grade')) {
      if (!x.getClientRects().length) continue;
      const r = x.getBoundingClientRect();
      if (x.scrollWidth > x.clientWidth + 1 || r.right > cr.right + 0.5 || r.left < cr.left - 0.5) card.cells.push(x.className + ': ' + x.textContent);
    }
    out.cards.push(card);
  }
  for (const e of document.querySelectorAll('#view-host *')) {
    if (!e.getClientRects().length || e.closest('[data-key="ctl"]') || e.closest('svg')) continue;
    const own = Array.from(e.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim());
    const fs = parseFloat(getComputedStyle(e).fontSize);
    if (own && fs < 17.5) out.small.push(e.className + ' ' + fs + 'px: ' + e.textContent.trim().slice(0, 30));
  }
  return out;
})()
"""


def want_row(bs, s):
    """A spot's row as the page draws it from the model: name and body, system, share, the floor and the
    odds, then the nearest refinery, its distance, its bonus with its date; or "?" and two empty cells."""
    body = s.get("body") if s.get("body") and s.get("body") != s["name"] else None
    odds = ((bs["floor_text"] + " ") if bs.get("floor_text") else "") + s["odds"] if s.get("odds") else ""
    r = s.get("refinery")
    if r and r.get("name"):
        bonus = (r["bonus"] + (" (%s)" % r["date"] if r.get("date") else "")) if r.get("bonus") else "no report"
        tail = [r["name"], r.get("distance") or "", bonus]
    else:
        tail = ["?", "", ""]
    return [s["name"] + (" " + body if body else ""), s.get("system") or "", s.get("share") or "", odds] + tail


def want_best(bs):
    """A half card's BEST line from the model: each spot with its body and, outside the place's system,
    its system in brackets, its share, then "+N more"; "Not in <system>: " first when none is there."""
    parts = []
    for s in bs["spots"][:3]:
        bits = [x for x in (s.get("body") if s.get("body") != s["name"] else None,
                            s.get("system") if s.get("system") != bs.get("system") else None) if x]
        parts.append(s["name"] + (" (%s)" % ", ".join(bits) if bits else "") + (" " + s["share"] if s.get("share") else ""))
    if isinstance(bs.get("total"), int) and bs["total"] > len(bs["spots"][:3]):
        parts.append("+%d more" % (bs["total"] - len(bs["spots"][:3])))
    lead = "Not in %s: " % bs["system"] if bs.get("in_system") is False and bs.get("system") else ""
    return lead + " · ".join(parts), lead or None


def want_found(o):
    """FOUND as the page drew it before T536 (app.js oreFacts): names with shares, then "+N more"."""
    parts = [x["name"] + (" " + x["share"] if x.get("share") else "") for x in o.get("found") or [] if x and x.get("name")]
    if isinstance(o.get("found_more"), int) and o["found_more"] >= 1:
        parts.append("+%d more" % o["found_more"])
    return " · ".join(parts) or None


@browser_gate.real_browser
class BestSpotsInTheBrowser(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.scene = PB.Scene("run_a.log", until=PB.SCAN_UNTIL, plan=PB.PICK_NO_PLAN,
                             settings=dict(PB.CONTROLS_SHOWN, keepalive_seconds=2))   # the controls drawn (T673)
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = PB.Edge(PB.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(PB.EDIT, PB.PICKER_HOOK))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__pk", 20):
            raise AssertionError("the page drew nothing")
        cat = json.loads(urllib.request.urlopen(cls.scene.url + "api/catalog", timeout=30).read())
        # ship ores whose list with no place has three spots, in the catalog's order
        cls.ores = [r["ore"] for r in cat["ores"] if r.get("pickable") is True and r.get("mode") == "Ship"
                    and isinstance(r.get("best_spots"), dict) and len((r["best_spots"].get("") or {}).get("spots") or []) == 3]
        if len(cls.ores) < 5:
            raise AssertionError("the catalog has fewer than five ship ores with three spots: %s" % cls.ores)
        cls.catalog = {r["ore"]: r for r in cat["ores"]}
        cls.n = 0
        cls.kept = []

    @classmethod
    def tearDownClass(cls):
        if cls.kept:
            print("\nkinds kept per frame (picks, frame: kinds drawn; the controls' step):")
            for line in cls.kept:
                print("  " + line)

    def setUp(self):
        # the message as the page draws it (after the test's edit) is kept as window.__raw
        self.page.js("window.__more = (p) => { const q = window.__ed ? window.__ed(p) : p; window.__raw = JSON.parse(JSON.stringify(q));"
                     " return q; }; window.__ed = null")
        self.frame(*FRAMES[3][1:])

    # --- helpers
    def post(self, path, body):
        a = self.page.js("window.scdash.post(%s, %s)" % (json.dumps(path), json.dumps(body)))
        self.assertTrue(a and a.get("ok"), "%s: %s" % (path, a))
        return a

    def redraw(self):
        a = self.post("/api/timers/add", {"label": "Redraw", "minutes": 30})
        self.post("/api/timers/remove", {"id": a["timer"]["id"]})

    def show(self, ores, edit=None):
        """Mining with `ores` picked (each its name, or (name, lowest quality)), the message passed
        through `edit` (the body of a function of the message `p`, which returns it) before the page
        draws it. The model's `ores_line` carries a mark, set only on a message whose cards are these picks
        (one sent before the picks were taken has the old cards), so the wait is for this drawing."""
        type(self).n += 1
        mark = "T536 drawing %d" % self.n
        names = [o if isinstance(o, str) else o[0] for o in ores]
        self.page.js("window.__ed = (p) => { const m = p.board && p.board.model;"
                     " if (m && m.ores_from === 'picks' && Array.isArray(m.ores) && JSON.stringify(m.ores.map((o) => o.name)) === %s) {"
                     " m.ores_line = %s; %s } return p; }" % (json.dumps(json.dumps(names, separators=(",", ":"))), json.dumps(mark), edit or ""))
        self.post("/api/view", {"view": "mining"})
        self.post("/api/picks/ores", {"ores": [{"ore": o, "min_quality": None} if isinstance(o, str) else {"ore": o[0], "min_quality": o[1]}
                                               for o in ores]})
        self.redraw()
        self.assertTrue(self.page.wait("(() => { const e = document.querySelector('#view-host .ores__from');"
                                       " return !!e && e.textContent === %s; })()" % json.dumps(mark), 15),
                        "the drawing %r did not come" % mark)
        time.sleep(0.3)
        return self.page.js("window.__raw.board.model"), self.page.js(READ)

    def frame(self, w, h, term):
        self.page.size(w, h)
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.4)                                # the fit runs on the region's ResizeObserver

    def snap(self, name):
        """A capture of the page as it stands, when T536_CAPTURES names a folder."""
        shots = os.environ.get("T536_CAPTURES")
        if not shots:
            return
        import base64
        data = self.page.call("Page.captureScreenshot", {"format": "png"})["data"]
        Path(shots).mkdir(parents=True, exist_ok=True)
        (Path(shots) / (name + ".png")).write_bytes(base64.b64decode(data))

    def check_list(self, o, card, where):
        bs = o["best_spots"]
        lst = card["list"]
        self.assertIsNotNone(lst, "%s: no spot list" % where)
        self.assertEqual(lst["tag"], "DL", "%s: the list stands in the card's dl" % where)
        self.assertEqual(lst["rows"], [want_row(bs, s) for s in bs["spots"][:3]], "%s: the rows" % where)
        self.assertEqual(lst["n"], bs.get("count"), "%s: the head's count" % where)
        self.assertEqual(lst["grade"], bs.get("grade"), "%s: GRADE" % where)
        self.assertEqual(lst["names"], [r[0] for r in lst["rows"]], "%s: each spot whole in its title" % where)
        refs = [((s.get("refinery") or {}).get("name") or NO_REF) for s in bs["spots"][:3]]
        self.assertEqual(lst["refs"], refs, "%s: the refinery cells' titles" % where)
        tones = []
        for s in bs["spots"][:3]:
            r = s.get("refinery") or {}
            if r.get("name") and r.get("bonus"):
                v = r.get("bonus_value")
                tones.append("num" + (" pos" if isinstance(v, (int, float)) and v > 0 else " neg" if isinstance(v, (int, float)) and v < 0 else ""))
        self.assertEqual(lst["tones"], tones, "%s: a gain .pos, a loss .neg" % where)
        note = "Not in %s: the best spots elsewhere" % bs["system"] if bs.get("in_system") is False and bs.get("system") else None
        self.assertEqual(lst["note"], note, "%s: the note" % where)
        self.assertIsNone(card["found"], "%s: FOUND gives its place to the list" % where)

    # --- the cards
    def test_1_one_pick_draws_the_models_list(self):
        m, cards = self.show(self.ores[:1])
        self.assertEqual(len(cards), 1)
        o = m["ores"][0]
        self.assertEqual(o["best_spots"]["system"], "Stanton", "the place's system first (ARC-L4)")
        self.check_list(o, cards[0], "one pick")
        self.assertEqual([k for k, _, _ in cards[0]["kinds"]].count("spots"), 1)
        self.assertEqual(dict((k, lv) for k, _, lv in cards[0]["kinds"])["spots"], LEVEL["spots"], "the list gives way at FOUND's level")

    def test_2_three_picks_each_card_its_own_list(self):
        m, cards = self.show(self.ores[:2] + [(self.ores[2], 900)])
        self.assertEqual([c["name"] for c in cards], [o["name"] for o in m["ores"]])
        self.assertEqual(m["ores"][2]["best_spots"]["floor_text"], "900+", "the third card's list at its own floor")
        for o, c in zip(m["ores"], cards):
            self.assertFalse(c["half"])
            self.check_list(o, c, o["name"])

    def test_3_the_unknowns_are_drawn_as_unknown(self):
        # a spot with no nearest refinery, a bonus with no report, a spot with no odds, two spots, none
        # in the place's system, a spot whose grade differs from the list's
        edit = ("const bs = p.board.model.ores[0].best_spots; bs.spots = bs.spots.slice(0, 2); bs.in_system = false;"
                " bs.spots[0].refinery = null; bs.spots[0].grade = '661-1000';"
                " const r = bs.spots[1].refinery || (bs.spots[1].refinery = {name: 'A refinery', distance: '1.0 Gm'});"
                " r.bonus = null; r.bonus_value = null; r.date = null; r.source = null; bs.spots[1].odds = null;")
        m, cards = self.show(self.ores[:1], edit)
        o, c = m["ores"][0], cards[0]
        self.check_list(o, c, "the unknowns")
        rows = c["list"]["rows"]
        self.assertEqual(len(rows), 2, "an ore with fewer spots draws only those")
        self.assertEqual(rows[0][4:], ["?", "", ""], "no nearest refinery: '?', no distance, no bonus")
        self.assertEqual(rows[1][6], "no report", "no bonus reported")
        self.assertEqual(rows[1][3], "", "no odds: the cell is empty, no floor alone")
        self.assertEqual(c["list"]["note"], "Not in Stanton: the best spots elsewhere")
        self.assertEqual(c["list"]["own"], "(661-1000 at %s)" % o["best_spots"]["spots"][0]["name"])
        self.frame(1080, 1920, "on")
        self.snap("unknowns_P-on")

    def test_4_a_null_list_or_an_older_payload_draws_found_as_before(self):
        for name, edit in (("null", "for (const o of p.board.model.ores) o.best_spots = null;"),
                           ("no spot", "for (const o of p.board.model.ores) o.best_spots.spots = [];"),
                           ("older", "for (const o of p.board.model.ores) delete o.best_spots;")):
            with self.subTest(name):
                m, cards = self.show(self.ores[:2], edit)
                for o, c in zip(m["ores"], cards):
                    self.assertIsNone(c["list"], name)
                    self.assertIsNone(c["best"], name)
                    self.assertEqual(c["found"], want_found(o), name)
                    self.assertNotIn("spots", [k for k, _, _ in c["kinds"]])
        # half cards of an older payload: FOUND as before, no BEST line
        m, cards = self.show(self.ores[:4], "for (const o of p.board.model.ores) delete o.best_spots;")
        self.assertTrue(all(c["half"] for c in cards))
        for o, c in zip(m["ores"], cards):
            self.assertIsNone(c["best"])
            self.assertEqual(c["found"], want_found(o))

    def test_5_half_cards_carry_the_best_line(self):
        m, cards = self.show(self.ores[:4], "p.board.model.ores[1].best_spots.in_system = false;")
        self.assertTrue(all(c["half"] for c in cards), "four picks: half cards")
        for o, c in zip(m["ores"], cards):
            text, lead = want_best(o["best_spots"])
            self.assertEqual(c["best"], {"text": text, "title": text, "lead": lead}, o["name"])
            self.assertIsNone(c["list"], "a half card has no list")
            self.assertIsNone(c["found"], "BEST stands in FOUND's place")
            self.assertEqual([lv for k, _, lv in c["kinds"] if k == "best"], [LEVEL["best"]])

    def test_6_the_frames_give_way_in_order(self):
        """In each frame, with one to four picks: a kind of line is drawn on every card or on none, and the
        kinds drawn are a leading part of the order of keeping (SELL, CRAFTS, the list or BEST, MODULES,
        QUALITY, MOST); the card's name is whole; no cell of the list is cut or painted past its card; no text under
        18 px outside the controls block; the view does not scroll."""
        for picks in (1, 2, 3, 4):
            self.show(self.ores[:picks])
            for name, w, h, term in FRAMES:
                self.frame(w, h, term)
                r = self.page.js(MEASURE)
                where = "%d picks, %s" % (picks, name)
                drawn = [c for c in r["cards"] if c["drawn"]]
                kinds = sorted({k for c in drawn for k in c["kinds"]}, key=lambda k: LEVEL[k])
                for k in kinds:
                    self.assertEqual(len({c["kinds"].get(k) for c in drawn if k in c["kinds"]}), 1, "%s: %s on some cards only" % (where, k))
                on = [k for k in kinds if any(c["kinds"].get(k) for c in drawn)]
                for k in on:
                    lower = [x for x in kinds if LEVEL[x] < LEVEL[k]]
                    self.assertTrue(all(x in on for x in lower), "%s: %s drawn while %s gave way" % (where, k, [x for x in lower if x not in on]))
                for c in drawn:
                    self.assertTrue(c["nameWhole"], "%s: a card's name is cut" % where)
                    self.assertEqual(c["cells"], [], "%s: a cell of the list cut or past its card" % where)
                self.assertEqual(r["small"], [], "%s: text under 18 px" % where)
                self.assertFalse(r["over"], "%s: the view scrolls" % where)
                type(self).kept.append("%d, %-5s: %s; ctl %s" % (picks, name, " ".join(on) or "none", r["step"]))
                self.snap("mining%d_%s" % (picks, name))

    # --- the ore table
    def open_table(self):
        self.page.click("#view-host .act__tools .pbtn--sm")
        self.assertTrue(self.page.wait("!document.getElementById('layer').hidden && !!document.querySelector('#layer .otab__rows .orow')", 15),
                        "the ore table did not open")
        time.sleep(PB.SETTLE)

    def click_name(self, ore):
        sel = '#layer .orow[data-id="%s"] .orow__ore' % ore
        self.page.js("document.querySelector(%s).scrollIntoView({block: 'center'})" % json.dumps(sel))
        time.sleep(0.2)
        self.page.click(sel)
        time.sleep(PB.SETTLE)

    def table(self):
        return self.page.js(r"""(() => ({
          open: Array.from(document.querySelectorAll('#layer .orow--open')).map((r) => r.dataset.id),
          lists: Array.from(document.querySelectorAll('#layer .orow > .bsl')).map((l) => ({ id: l.parentNode.dataset.id,
            rows: Array.from(l.querySelectorAll('.bsl__row')).map((r) => Array.from(r.children).map((x) => x.textContent)),
            after: l.previousElementSibling ? l.previousElementSibling.className : null,
            before: l.nextElementSibling ? l.nextElementSibling.className : null })),
          chev: Array.from(document.querySelectorAll('#layer .orow__ore .ochev')).map((i) => i.closest('.orow').dataset.id),
          rows: Array.from(document.querySelectorAll('#layer .orow')).map((r) => r.dataset.id) }))()""")

    def test_7_the_table_opens_one_row_at_a_time(self):
        picked = self.ores[0]
        m, _ = self.show([picked])
        self.open_table()
        raw = self.page.js("window.__raw.board.picks")
        system = (raw.get("place") or {}).get("system")
        self.assertEqual(system, "Stanton")
        t = self.table()
        self.assertEqual(t["open"], [])
        self.assertEqual(t["lists"], [])
        self.assertEqual(sorted(t["chev"]), sorted(x for x in t["rows"] if (self.catalog[x].get("best_spots") or {}).get(system)),
                         "a chevron on every row with spots to open")
        a, b = self.ores[3], self.ores[4]
        self.click_name(a)
        t = self.table()
        self.assertEqual(t["open"], [a])
        want = self.catalog[a]["best_spots"][system]
        self.assertEqual([x["id"] for x in t["lists"]], [a])
        self.assertEqual(t["lists"][0]["rows"], [want_row(want, s) for s in want["spots"][:3]], "the row's list for the place's system")
        self.assertEqual(t["lists"][0]["after"], "orow__line2", "under the second line")
        self.snap("table-open_L-off")
        self.click_name(b)
        t = self.table()
        self.assertEqual(t["open"], [b], "one row open at a time")
        self.assertEqual([x["id"] for x in t["lists"]], [b])
        self.click_name(b)
        t = self.table()
        self.assertEqual((t["open"], t["lists"]), ([], []), "a second click closes it")
        # a picked ore opens its own list, at its lowest quality, above its MODULES line (T552) and its
        # LOWEST choice
        self.click_name(picked)
        t = self.table()
        own = [x for x in raw["ores"] if x["ore"] == picked][0]["best_spots"]
        self.assertEqual(t["lists"][0]["rows"], [want_row(own, s) for s in own["spots"][:3]], "a picked ore's own list")
        self.assertEqual(t["lists"][0]["before"], "omod omod--row", "above the MODULES line (T552)")
        self.assertEqual(self.page.js("document.querySelector('#layer .orow--open > .omod').nextElementSibling.className"),
                         "orow__q", "then LOWEST")
        self.page.size(1080, 1920)
        self.page.js("document.documentElement.dataset.terminal = 'on'")
        time.sleep(0.5)
        self.snap("table-picked-open_P-on")
        self.click_name(picked)
        self.page.click("#layer .otab__bar > .pbtn--quiet")
        time.sleep(PB.SETTLE)

    def test_8_a_table_without_spots_opens_nothing(self):
        m, _ = self.show(self.ores[:1], "if (p.board.picks) { p.board.picks.catalog_rev = 'older'; for (const o of p.board.picks.ores || []) delete o.best_spots; }")
        self.page.js("window.__pk.catEdit = (a) => { for (const r of a.ores) delete r.best_spots; a.rev = 'older'; return a; }")
        self.open_table()
        self.assertTrue(self.page.wait("!document.querySelector('#layer .ochev')", 10), "a chevron with no spots to open")
        self.click_name(self.ores[3])
        t = self.table()
        self.assertEqual((t["open"], t["lists"], t["chev"]), ([], [], []))
        self.page.js("window.__pk.catEdit = null")
        self.page.click("#layer .otab__bar > .pbtn--quiet")
        time.sleep(PB.SETTLE)


if __name__ == "__main__":
    unittest.main()
