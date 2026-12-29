"""The view Trade on the page (plan T998 stage MG4 part P: M-G1 to M-G10; the design T1001 drew as placement A).

What is checked, in headless Edge over the DevTools protocol (started through tools/headless.py by the harness), on one
service on run_a.log whose view Trade is fed models made in this file (the contract of `views.trade_view`: `desk`,
`margins`, `off`; the states of the design's models with the stage brief's rulings a to h applied; every figure,
price, age and stock invented):

- M-G1: every text drawn is a value of the model or one of the captions; an unknown value is "?" in its place, key by
  key; a model string holding markup is drawn as those characters;
- M-G2: Ask and every Pin send exactly their body, once, through change() (a spy on fetch answers for the service);
  Ask is disabled exactly when `can_ask` is false or `busy` is set and reads "Asking" while busy; an answer with
  "started": false shows the desk's toast;
- M-M7: each look by its key alone (`tone`, `age_tone`, `stock_tone`, `note_tone`, `fail`, `here`, `pinned`,
  `asked.stale`, `state` "never"), the sentence changed and the key not; the check tag draws the model's `word`;
- what each of the seventeen states draws (the design's fifteen, `failnever` and `failold`);
- M-G6, M-G7: the levels, to the figure, on the elements that carry them (`data-cut`);
- M-G9: `off` draws the view's empty block alone; `off` null with `desk` null the same block with "?";
- M-G8: the views menu lists Trade after Crafting with the coin;
- M-G5: the settings sentence; the style rules as text (no color literal, token sizes, the container query);
- the frames: the seventeen states in P-on, P-off, L-on, L-off, the hand-pick bar off and on, on foot (the region with
  no seat, the on-foot hands block sent) and in a seat: nothing scrolls or stands past the view, no text under 18 px,
  no figure clipped and no row past its edge, the margin the largest text of its row, the never list in sight with
  both first rows, "+N more" counting what gave way;
- with part R's `views.trade_view` in the tree: on a test service whose desk runs the tests' stand-in reader, Trade
  picked by hand and Ask pressed, both divisions drawn from the service's own model.

With `TRADE_CAPTURES` naming a folder the frames tests write `<state>[_seat]_<frame>[_bar].png` there, and
`main_P-off_light.png`; with `TRADE_MEASURED` naming a file, one JSON line a frame (the design's own probe, `case`
"A-<state>[ seat] <frame>[ bar]", so that a frame can be set beside the design's `measured-A.jsonl`).

Run: `python -m unittest discover -s dashboard/tests -p "test_page_trade.py"`."""
import copy
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_browser as T
import test_page_cargo as C
import test_page_desk as D
import test_page_hands as HN

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
BARE, SEAT = D.BARE, D.SEAT

# ---------------------------------------------------------------------------------- the models (invented)
SYS = "In Pyro, by the log's place"
SRC = {"text": "The reader's margins, checked against CargoDeck", "sub": "sell less buy a SCU, before fees · auto-load stations only"}
FEES = "CargoDeck counts about 64 a SCU in kiosk fees; not taken off"
NEVER = "A press asks UEX, sc-trade.tools and SC CargoDeck for the best margins from Pyro; it goes online."   # ruling a
OFF = "The trade desk is off. Turn it on in Settings, under Trade desk."
REPLAY = "A replay has no trade desk: it never goes online."
FAILED_RUN = "Could not ask at 10:04 AM: no price data could be read (is the PC online?)"
CHILD_FAILED = "no price data could be read (is the PC online?)"
HELP = ("On: Cargo and Trade have a trade desk. Only a press of its button goes online, to UEX, sc-trade.tools and SC CargoDeck; "
        "it sends your ship, its hold, the names of the commodities you carry and the star system you are in, nothing else about you; "
        "your balance stays on this PC.")
TOAST = D.TOAST
CAPTIONS = ("Trade", "Trade desk", "Asking", "since", "old answer", "Best margins", "Buy", "Sell", "a SCU", "here", "Pin", "Pinned",
            "No trade desk")


def E(place, where, system, price, age, src, here=False, old=False, stock=None, swarn=False):
    return {"place": place, "where": where, "system": system, "here": here, "price": price, "age": age,
            "age_tone": "warn" if old else None, "src": src, "stock": stock, "stock_tone": "warn" if swarn else None}


def CK(detail, warn=False, word="OK"):
    return {"word": word, "tone": "warn" if warn else None, "detail": detail}


DIFFERS = CK("from CargoDeck", True, "DIFFERS")        # ruling h: where the design had CK("CargoDeck differs", True)


def R(n, commodity, margin, pct, buy, sell, check, jumps=0, trip=None, others=None, pinned=False):
    return {"key": "r%02d%s7d3e4f6a8b9c0d1e" % (n, commodity[:3].lower()), "pinned": pinned, "commodity": commodity,
            "margin": margin, "margin_pct": pct, "buy": buy, "sell": sell, "trip": {"jumps": jumps, "text": trip},
            "check": check, "more_buyers": others}


CHECKMATE = E("Checkmate Station", "Pyro II", "Pyro", "13,000", "2h", "scan", here=True, stock="220 SCU in stock")
WITHIN = [
    R(1, "Stileron", "+4,100", "32 %", CHECKMATE, E("Ruin Station", "Terminus", "Pyro", "17,100", "11h", "UEX + SCTT", old=True),
      CK("one scan", True), others="+1 other buyer"),
    R(2, "Quantum Superconductors", "+2,640", "18 %", E("Orbituary", "Bloom", "Pyro", "14,600", "40 min", "scan", stock="low stock then", swarn=True),
      E("Checkmate Station", "Pyro II", "Pyro", "17,240", "3h", "UEX + scan", here=True), CK("CargoDeck agrees")),
    R(3, "Agricium", "+1,180", "47 %", E("Ruin Station", "Terminus", "Pyro", "2,510", "5h", "UEX"),
      E("Orbituary", "Bloom", "Pyro", "3,690", "1h", "UEX + SCTT", stock="takes 290 SCU"), CK("not in CargoDeck's list")),
]
OUT = [
    R(4, "Recycled Material Composite", "+3,050", "97 %", E("Gaslight", "Pyro V", "Pyro", "3,150", "5h", "UEX + scan", stock="low stock then", swarn=True),
      E("MIC-L3 Endless Odyssey Station", "microTech", "Stanton", "6,200", "3d", "UEX", old=True, stock="takes 49 SCU"),
      CK("CargoDeck agrees"), 1, "1 jump, through the Stanton Gateway"),
    R(5, "Laranite", "+1,420", "51 %", dict(copy.deepcopy(CHECKMATE), price="2,780", stock=None),
      E("Levski", "Delamar", "Nyx", "4,200", "5h", "UEX + SCTT"), DIFFERS, 1, "1 jump, through the Nyx Gateway"),
    R(6, "Titanium", "+610", "38 %", E("Ruin Station", "Terminus", "Pyro", "1,600", "4h", "UEX"),
      E("Area18", "ArcCorp", "Stanton", "2,210", "2h", "UEX + scan"), CK("CargoDeck agrees"), 1, "1 jump, through the Stanton Gateway"),
]


def DV(key, head, rows, more=0, empty=None, age=None, above=None, left=None):
    return {"key": key, "head": head, "rows": copy.deepcopy(rows), "more": more, "empty": empty, "age_note": age, "above": above, "left": left}


def MG(divs, state="ok", moved=None, note=None, tone=None, src=SRC, fees=FEES, text=SYS, asked="Pyro", now="Pyro"):
    return {"state": state, "system": {"asked": asked, "now": now, "text": text}, "moved": moved,
            "source": copy.deepcopy(src) if src else None, "fees": fees, "note": note, "note_tone": tone, "divisions": divs}


def m_main():
    return MG([DV("within", "In Pyro", WITHIN, 6, age="Its sell price was read 11h ago: the kiosk has the last word.",
                  above="CargoDeck ranks higher: Tungsten +4,400 (no stock at the buy kiosk by our data)",
                  left="3 unconfirmed and 2 with no stock left out"),
               DV("out", "From Pyro to another system", OUT, 4, left="4 unconfirmed left out")])


def m_never():
    return MG([], state="never", note=NEVER, src=None, fees=None, asked=None)


def m_failed():                      # the margins child of the answer in hand failed (M-M1's "failed")
    return MG([], state="failed", note=CHILD_FAILED, tone="warn", src=None, fees=None)


def m_longest():
    m = m_main()
    w, o = m["divisions"]
    w["rows"][0].update(commodity="Recycled Material Composite", margin="+99,999", margin_pct="1,250 %")
    w["rows"][0]["buy"].update(place="CRU-L4 Shallow Fields Station", where="Crusader", age="45 min", src="UEX + SCTT + scan")
    w["rows"][0]["sell"].update(place="Rod's Fuel 'N Supplies", where="Monox", age="12d", src="UEX + SCTT + scan")
    w["rows"][0]["check"] = CK("not in CargoDeck's list")
    w["rows"][1].update(margin="+88,880", margin_pct="1,250 %")
    w["above"] = ("CargoDeck ranks higher: Tungsten +4,400 (no stock at the buy kiosk by our data), "
                  "Stileron +4,150 (#5 by our prices) +3 more")              # ruling g's wording
    w["left"] = "3 unconfirmed, 2 with no stock, 4 at outposts and 1 not legal everywhere left out"
    o["rows"][0].update(commodity="Quantum Superconductors", margin="+99,999", margin_pct="1,250 %",
                        trip={"jumps": 2, "text": "2 jumps, through the Nyx Gateway, then the Stanton Gateway"})
    o["rows"][0]["sell"].update(place="MIC-L3 Endless Odyssey Station", src="UEX + SCTT + scan", age="12d")
    o["rows"][0]["buy"].update(src="UEX + SCTT + scan")
    o["age_note"] = "Its prices were read up to 12d ago: the kiosk has the last word."
    return m


def m_nocd():
    m = m_main()
    m["source"]["text"] = "The reader's margins"
    m.update(note="CargoDeck did not answer: not cross-checked.", note_tone="warn", fees=None)
    for d in m["divisions"]:
        d["above"] = None
        for r in d["rows"]:
            r["check"] = CK("reader only")
            for end, age in (("buy", "2d"), ("sell", "4d")):
                r[end].update(age=age, age_tone="warn")
        d["age_note"] = "Its prices were read up to 4d ago: the kiosk has the last word."
    return m


def m_anywhere():
    m = m_main()
    m["system"] = {"asked": None, "now": None, "text": "Current system: ?"}
    w, o = m["divisions"]
    w["head"], o["head"] = "Inside one system", "Between systems"
    w["rows"][1] = R(7, "Gold", "+2,300", "29 %", E("CRU-L4 Shallow Fields Station", "Crusader", "Stanton", "7,900", "1h", "UEX + scan"),
                     E("Area18", "ArcCorp", "Stanton", "10,200", "2h", "UEX"), CK("CargoDeck agrees"))
    for d in m["divisions"]:
        for r in d["rows"]:
            r["buy"]["here"] = r["sell"]["here"] = False
    return m


def m_empty():
    m = m_main()
    m["divisions"][1] = DV("out", "From Pyro to another system", [], 0, empty="No margin from Pyro to another system passes the check.",
                           above="CargoDeck ranks higher: Titanium +900 (one source only)", left="4 unconfirmed and 1 with no stock left out")
    return m


def m_one():
    m = m_main()
    d = m["divisions"][0]
    d["rows"], d["more"], d["above"] = d["rows"][:1], 0, None
    return m


def m_moved():                       # ruling b: system.text words where a press would ask now
    m = m_main()
    m["system"].update(now="Nyx", text="In Nyx, by the log's place")
    m["moved"] = "Asked in Pyro; you are in Nyx now."
    return m


def m_pinned():
    m = m_main()
    m["divisions"][0]["rows"][0]["pinned"] = True
    return m


MARGINS = {"main": m_main, "never": m_never, "failed": m_failed, "longest": m_longest, "nocd": m_nocd, "anywhere": m_anywhere,
           "empty": m_empty, "one": m_one, "moved": m_moved, "pinned": m_pinned}
ASKED = {"text": "Asked 10:04 AM", "age": "3 min ago", "stale": False}
STALE = {"text": "Asked 9:41 AM", "age": "22 min ago", "stale": True}
BUSY = {"since": "2026-12-18T18:20:00Z", "text": "Asking", "when": "10:20 AM"}


def head(state="ok", asked=ASKED, busy=None, word="Ask again", fail=None):
    """The view's `desk`: exactly the contract's six keys."""
    return {"state": state, "can_ask": True, "ask_word": word, "asked": copy.deepcopy(asked), "busy": copy.deepcopy(busy), "fail": fail}


def view_state(name):
    if name in ("off", "replay"):
        return {"view": "trade", "desk": None, "margins": None, "off": OFF if name == "off" else REPLAY}
    hd = {"never": head("never", None, None, "Find routes"), "asking0": head("never", None, BUSY, "Find routes"),
          "asking": head(busy=BUSY), "stale": head(asked=STALE),
          "failnever": head("failed", None, None, "Find routes", FAILED_RUN),
          "failold": head(asked=STALE, fail="Could not ask at 10:20 AM: no price data could be read (is the PC online?)")}.get(name) or head()
    mg = {"asking0": "never", "asking": "main", "stale": "main", "failnever": "never", "failold": "main"}.get(name, name)
    return {"view": "trade", "desk": hd, "margins": MARGINS[mg](), "off": None}


STATES = ("main", "never", "asking0", "asking", "stale", "moved", "anywhere", "nocd", "failed", "empty", "one", "pinned",
          "longest", "off", "replay", "failnever", "failold")
SC = {s: view_state(s) for s in STATES}


def values(x, out=None):
    return D.values(x, out)


def leftover(text, words):
    """What is left of `text` once every word (longest first), then "+N more" and the separators are taken out (the
    words first: a model's line may end in its own "+3 more", ruling g's `above`)."""
    text = re.sub(r"^\+\d+ more$", " ", text)       # the page's own "+N more" line, whole
    for w in sorted(words, key=len, reverse=True):
        if w:
            text = text.replace(w, " ")
    return re.sub(r"[\s·,.;:()#+\-/]+", "", re.sub(r"\+\d+ more", " ", text))


EMPTY = "Array.from(document.querySelectorAll('#view-host .empty p')).map((n) => n.textContent.trim())"
TAG = "Array.from(%s.querySelector('.tdck').childNodes).filter((n) => n.nodeName !== 'svg').map((n) => n.textContent.trim()).join(' ')"


# ---------------------------------------------------------------------------------- the page's probes
SHOW = r"""(async (m, bar, hands) => { const g = window.__trk; await g.show("trade", m, null); const e = g.edit;
  g.edit = (p) => { p = e(p); if (bar && p.board) p.board.view = Object.assign({}, p.board.view, { picked: true, auto: "now" });
    if (hands) p.hands = hands; else delete p.hands;
    if (p.service) p.service.page = Object.assign({}, p.service.page || {}, { controls: "show" }); return p; };
  g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) });
  await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))); })(%s, %s, %s)"""
# the design's probe (cap.py's MG), with the never list read too
PROBE = r"""(() => {
  const host = document.getElementById('view-host');
  const v = document.getElementById('view'), vr = v.getBoundingClientRect();
  const pb = parseFloat(getComputedStyle(v).paddingBottom) || 0, bot = vr.bottom - pb;
  const isCut = (e) => !!e.closest('.is-cut');
  const seen = (e) => !!e && !isCut(e) && e.getBoundingClientRect().height > 0 && e.getBoundingClientRect().bottom <= bot + 1
    && e.getBoundingClientRect().top >= vr.top - 1;
  const q = (r, s) => r ? Array.from(r.querySelectorAll(s)) : [];
  const mg = host.querySelector('.mg');
  const divs = q(mg, '.mgd').map((d) => ({ h: (d.querySelector('.mgd__h') || {}).textContent, rows: q(d, '.mgr').filter(seen).length,
    of: q(d, '.mgr').length, first: q(d, '.mgr').length ? seen(d.querySelector('.mgr')) : null,
    more: ((d.querySelector('.td-more') || {}).textContent || '').trim(), empty: seen(d.querySelector('.mgd__empty')),
    head: seen(d.querySelector('.mgd__h')) }));
  const clipped = [], past = [], notBiggest = [];
  for (const e of q(mg, '.mgr__m, .mge__keep, .tdck, .mgr__pct, .mgr__money, .mgr__act, .mge__p, .mge__age, .mge__src, .mge__keep > *, .tdck > *'))
    if (!isCut(e) && e.getBoundingClientRect().height > 0 && e.scrollWidth > e.clientWidth + 1) clipped.push(e.className + ':' + e.textContent.trim().slice(0, 30));
  const never = [];
  for (const r of q(mg, '.mgr').filter(seen)) {
    const rr = r.getBoundingClientRect();
    for (const c of q(r, '*')) { const b = c.getBoundingClientRect(); if (b.width && (b.right > rr.right + 1 || b.left < rr.left - 1)) { past.push(c.className); break; } }
    const m = parseFloat(getComputedStyle(r.querySelector('.mgr__m')).fontSize);
    for (const c of q(r, '*')) if (!c.closest('.mgr__m') && Array.from(c.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim())
      && parseFloat(getComputedStyle(c).fontSize) >= m) { notBiggest.push(c.className); break; }
    for (const s of ['.mgr__c', '.mgr__m', '.mgr__pct', '.tdck', '.tdpin'].concat(q(r, '.mge').map((x, i) => i)))
      if (typeof s === 'string' && !seen(r.querySelector(s))) never.push(s);
    for (const e of q(r, '.mge')) for (const s of ['.tde__w', '.mge__place', '.mge__sys', '.mge__p', '.mge__age', '.mge__src'])
      if (!seen(e.querySelector(s))) never.push(s);
    for (const e of q(r, '.mge__stock--warn')) if (!seen(e)) never.push('stock warn');
  }
  if (host.querySelector('.td')) for (const s of ['.tdh__k', '.tdh__btn']) if (!seen(host.querySelector(s))) never.push(s);
  for (const e of q(host, '.cln--warn')) if (!seen(e)) never.push('warn line');
  if (mg && mg.querySelector('.cln [href="#i-find"]') && !seen(mg.querySelector('.cln [href="#i-find"]').closest('.cln'))) never.push('never note');
  if (!seen(host.querySelector('[data-key="head"]'))) never.push('view head');
  let small = 99;
  for (const e of q(host, '*')) {
    if (isCut(e) || e.closest('.hands')) continue;
    if (Array.from(e.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim()) && e.getBoundingClientRect().height > 0)
      small = Math.min(small, parseFloat(getComputedStyle(e).fontSize));
  }
  const gave = q(host, '[data-cut]').filter((e) => e.classList.contains('is-cut')).map((e) => e.dataset.cut + ' ' + String(e.className).split(' ')[0]);
  const blocks = Array.from(document.querySelectorAll('#view-host > .blk'));
  let b = 0;
  for (const x of blocks) if (!x.classList.contains('is-cut') && !x.classList.contains('is-hollow')) b = Math.max(b, x.getBoundingClientRect().bottom);
  return { over: Math.round(b - bot), mg: !!mg && seen(mg.querySelector('.mg__h')), mgCut: !!mg && isCut(mg), divs: divs, clipped: clipped,
    past: past, notBiggest: notBiggest, small: small, gave: gave, never: never, btn: seen(host.querySelector('.tdh__btn')),
    hands: seen(host.querySelector('.hands')), blocks: blocks.map((x) => x.dataset.key + (x.classList.contains('is-cut') ? ':CUT' : '')) };
})()"""
LEVELS = r"""(() => {
  const host = document.getElementById('view-host');
  const lv = (n) => (!n ? 'missing' : n.dataset.cut === undefined ? null : Number(n.dataset.cut));
  const mg = host.querySelector('.mg');
  return {
    desk: lv(host.querySelector('[data-key="desk"]')), head: lv(host.querySelector('.tdh')), btn: lv(host.querySelector('[data-td="ask"]')),
    block: lv(mg), cap: lv(mg && mg.querySelector('.mg__h')), src: lv(mg && mg.querySelector('.mg__src')),
    srcSub: lv(mg && mg.querySelector('.mg__src > span')), fees: lv(mg && mg.querySelector('.mg__fees')),
    lines: Array.from(host.querySelectorAll('[data-key="desk"] .cln')).map((n) => [n.textContent.trim().slice(0, 24), lv(n)]),
    divs: Array.from(host.querySelectorAll('.mgd')).map((d) => ({
      head: lv(d.querySelector('.mgd__h')), empty: lv(d.querySelector('.mgd__empty')), left: lv(d.querySelector('.mgd__left')),
      rows: Array.from(d.querySelectorAll('.mgr')).map(lv),
      subs: Array.from(d.querySelectorAll('.mgr')).map((r) => Array.from(r.querySelectorAll('.mge__sub')).map(lv)) }))
  };
})()"""


class Page:
    """One service on run_a.log with a desk of its own (a stand-in reader that is never run: every ask and pin is
    answered by the spy), one Edge, one page with the harness's hooks and the spy."""

    @classmethod
    def start_page(cls):
        tmp = Path(tempfile.mkdtemp(prefix="trade-"))
        cls.addClassCleanup(shutil.rmtree, str(tmp), True)
        stub = tmp / "trade_stub.py"
        stub.write_text("import sys\nsys.exit(3)\n", encoding="utf-8")
        cls.scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", settings=T.CONTROLS_SHOWN, env={"SCDASH_TEST_TRADE": str(stub)},
                            note=True)
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(T.GUARD, T.TRK_FEED, D.SPY))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")

    def show(self, model, bar=False, hands=None):
        self.page.js(SHOW % (json.dumps(model), "true" if bar else "false", json.dumps(hands)))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--trade'", 10))
        self.page.js("window.__trk.errs = []")
        time.sleep(0.25)

    def no_errors(self):
        self.assertEqual(self.page.js("window.__trk.errs"), [])
        self.assertFalse(self.page.js("!!document.querySelector('.vfail')"), "the view could not be drawn")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    def js(self, expr):
        return self.page.js(expr)

    def texts(self, sel):
        return self.js("window.__td.texts(document.querySelector(%s))" % json.dumps("#view-host " + sel))

    def line(self, sel):
        return self.js("(() => { const n = document.querySelector(%s); return n ? n.textContent.replace(/\\s+/g, ' ').trim() : null; })()"
                       % json.dumps("#view-host " + sel))

    def count(self, sel):
        return self.js("document.querySelectorAll(%s).length" % json.dumps("#view-host " + sel))


ROW = "document.querySelectorAll('#view-host .mgd')[%d].querySelectorAll('.mgr')[%d]"


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class TradeInTheBrowser(Page, unittest.TestCase):
    """The view's states, its presses and its looks, in a roomy region (nothing gives way for want of room)."""

    @classmethod
    def setUpClass(cls):
        cls.start_page()

    def setUp(self):
        C.region(self.page, "P-off", 3200)
        self.js("window.__td.sent = []; window.__td.answer = {status: 200, body: {ok: true, started: true}}; window.__trk.reqs = []")

    # --- M-G1
    def test_m_g1_every_text_is_the_model_s_or_a_caption(self):
        for sid in STATES:
            with self.subTest(sid):
                m = SC[sid]
                self.show(m)
                self.no_errors()
                words = values({"desk": m["desk"], "margins": m["margins"], "off": m["off"]}) | set(CAPTIONS)
                drawn = self.js("window.__td.texts(document.getElementById('view-host'))")
                self.assertTrue(drawn)
                self.assertEqual([x for x in drawn if leftover(x, words)], [], "words the model did not send")
                self.assertNotIn("(not ranked)", " ".join(drawn), "ruling g")

    def test_m_g1_an_unknown_is_a_question_mark_in_its_place(self):
        row = ROW % (0, 0)
        end = row + ".querySelectorAll('.mge')[%d].querySelector('%s')"
        cases = [("divisions/0/rows/0/commodity", row + ".querySelector('.mgr__c')"),
                 ("divisions/0/rows/0/margin", row + ".querySelector('.mgr__m')"),
                 ("divisions/0/rows/0/margin_pct", row + ".querySelector('.mgr__pct')"),
                 ("divisions/0/rows/0/check/word", row + ".querySelector('.tdck').childNodes[1]"),
                 ("divisions/1/rows/0/trip/text", ROW % (1, 0) + ".querySelector('.mgr__trip span')"),
                 ("divisions/0/head", "document.querySelector('#view-host .mgd__h .cap')"),
                 ("system/text", "document.querySelector('#view-host .mg__sys')"),
                 ("source/text", "document.querySelector('#view-host .mg__src b')")]
        for i, side in enumerate(("buy", "sell")):
            for key, cls in (("place", ".mge__place"), ("system", ".mge__sys"), ("price", ".mge__p"), ("age", ".mge__age"), ("src", ".mge__src")):
                cases.append(("divisions/0/rows/0/%s/%s" % (side, key), end % (i, cls)))
        for path, el in cases:
            with self.subTest(path):
                m = copy.deepcopy(SC["main"])
                at, keys = m["margins"], [int(k) if k.isdigit() else k for k in path.split("/")]
                for k in keys[:-1]:
                    at = at[k]
                self.show(m)
                self.no_errors()
                read = el + ".textContent"
                self.assertIn(at[keys[-1]], self.js(read), "the probe reads the key's own element")
                at[keys[-1]] = None
                self.show(m)
                self.no_errors()
                if keys[-1] == "system":            # its own text node, after " · where · "
                    read = el + ".lastChild.textContent"
                self.assertEqual(self.js(read), "?", path)
        for path, el in (("asked/text", ".tdh__asked"), ("ask_word", '[data-td="ask"]')):
            with self.subTest(path):
                m = copy.deepcopy(SC["main"])
                at, keys = m["desk"], path.split("/")
                for k in keys[:-1]:
                    at = at[k]
                at[keys[-1]] = None
                self.show(m)
                self.no_errors()
                self.assertIn("?", self.line(el).split(" "), path)
        m = copy.deepcopy(SC["main"])
        m["margins"]["divisions"][0]["rows"][0]["check"] = None
        self.show(m)
        self.assertEqual(self.js(ROW % (0, 0) + ".querySelector('.tdck').textContent"), "?", "no check")

    def test_m_g1_a_model_string_is_drawn_as_text(self):
        m = copy.deepcopy(SC["failold"])
        mk = "<b>x</b> &amp; <img src=x onerror=alert(1)>"
        g = m["margins"]
        g["divisions"][0]["rows"][0]["commodity"] = mk
        g["divisions"][0]["rows"][0]["check"]["word"] = "<b>OK</b>"
        g["divisions"][0]["above"] = mk
        g["system"]["text"] = mk
        m["desk"]["fail"] = mk
        self.show(m)
        self.no_errors()
        drawn = self.js("window.__td.texts(document.getElementById('view-host'))")
        self.assertGreaterEqual(drawn.count(mk), 4)
        self.assertIn("<b>OK</b>", drawn)
        self.assertEqual(self.count(".mg b b, .mg img, .td img"), 0)

    # --- M-G2
    def press(self, sel):
        self.js("window.__td.sent = []; window.__trk.reqs = []")
        self.assertTrue(self.js("!!document.querySelector(%s)" % json.dumps(sel)), sel)
        self.js("document.querySelector(%s).click()" % json.dumps(sel))
        time.sleep(0.6)
        sent = self.js("window.__td.sent")
        self.assertEqual(self.js("window.__trk.reqs"), [], "no other request")
        time.sleep(2.7)                 # change() holds the controls CHANGE_HOLD_MS (2.5 s)
        return sent

    def test_m_g2_the_presses_send_exactly_their_bodies(self):
        self.show(SC["main"])
        self.no_errors()
        self.assertEqual(self.press('#view-host [data-td="ask"]'), [{"path": "/api/trade/ask", "body": {}}])
        for d, r in ((0, 0), (0, 2), (1, 1)):
            self.js(ROW % (d, r) + ".querySelector('[data-td=\"pin\"]').setAttribute('data-probe', 'p%d%d')" % (d, r))
            key = SC["main"]["margins"]["divisions"][d]["rows"][r]["key"]
            self.assertEqual(self.press('#view-host [data-probe="p%d%d"]' % (d, r)), [{"path": "/api/trade/pin", "body": {"key": key}}])
        self.show(SC["pinned"])
        self.assertEqual(self.js(ROW % (0, 0) + ".querySelector('[data-td=\"pin\"]').textContent"), "Pinned")
        self.assertEqual(self.js(ROW % (0, 0) + ".querySelector('[data-td=\"pin\"]').getAttribute('aria-pressed')"), "true")
        self.js(ROW % (0, 0) + ".querySelector('[data-td=\"pin\"]').setAttribute('data-probe', 'pp')")
        self.assertEqual(self.press('#view-host [data-probe="pp"]'), [{"path": "/api/trade/pin", "body": {"key": None}}], "a pinned row's pin")
        self.assertEqual(self.count('[data-td="ask"]'), 1, "one Ask")

    def test_m_g2_the_button_disabled_exactly_when_it_cannot_ask(self):
        for sid, disabled, word in (("main", False, "Ask again"), ("never", False, "Find routes"), ("asking", True, "Asking"),
                                    ("asking0", True, "Asking"), ("failnever", False, "Find routes"), ("stale", False, "Ask again")):
            with self.subTest(sid):
                self.show(SC[sid])
                self.no_errors()
                self.assertEqual(self.count('[data-td="ask"]'), 1)
                self.assertEqual(self.js("document.querySelector('#view-host [data-td=\"ask\"]').disabled"), disabled)
                self.assertEqual(self.line('[data-td="ask"]'), word)
        m = copy.deepcopy(SC["main"])
        m["desk"]["can_ask"] = False
        self.show(m)
        self.assertTrue(self.js("document.querySelector('#view-host [data-td=\"ask\"]').disabled"), "can_ask false alone")
        self.show(SC["asking"])
        self.assertEqual(self.js(D.FLEX_LINE % json.dumps("#view-host .tdh__asked")), "Asking since 10:20 AM")
        self.assertNotIn("2026-12-18", self.js("document.getElementById('view-host').innerText"), "never the ISO time")
        self.show(SC["stale"])
        self.assertEqual(self.js(D.FLEX_LINE % json.dumps("#view-host .tdh__asked")), "Asked 9:41 AM · 22 min ago · old answer")

    def test_m_g2_an_answer_not_started_shows_the_toast(self):
        self.show(SC["main"])
        self.js("window.__td.answer = {status: 200, body: {ok: true, started: false}}")
        self.js("document.querySelector('#view-host [data-td=\"ask\"]').click()")
        self.assertTrue(self.page.wait("!document.getElementById('toast').hidden && document.getElementById('toast').textContent.includes(%s)"
                                       % json.dumps(TOAST), 5), "the toast")
        self.assertEqual(self.js("window.__td.sent"), [{"path": "/api/trade/ask", "body": {}}])
        time.sleep(2.7)
        self.js("window.__td.answer = {status: 200, body: {ok: true, started: true}}; document.getElementById('toast').hidden = true")
        self.js("document.querySelector('#view-host [data-td=\"ask\"]').click()")
        time.sleep(0.6)
        self.assertNotIn(TOAST, self.js("document.getElementById('toast').hidden ? '' : document.getElementById('toast').textContent"))
        time.sleep(2.7)

    # --- M-M7: each look by its key alone
    LOOK = r"""(() => {
      const host = document.getElementById('view-host'), r = %s, ends = r.querySelectorAll('.mge');
      return { warnRow: r.classList.contains('mgr--warn'), pinned: r.classList.contains('mgr--pinned'),
        tag: r.querySelector('.tdck').classList.contains('tdck--warn'), tagIcon: !!r.querySelector('.tdck svg'),
        old: ends[1].querySelector('.mge__age').classList.contains('mge__age--old'),
        stock: !!ends[0].querySelector('.mge__stock--warn'), here: Array.from(ends).map((e) => !!e.querySelector('.gc__here')),
        note: Array.from(host.querySelectorAll('.mg > .cln')).map((n) => [n.classList.contains('cln--warn'), (n.querySelector('use') || {getAttribute: () => ''}).getAttribute('href')]),
        fail: Array.from(host.querySelectorAll('.mgv > .cln')).map((n) => n.classList.contains('cln--warn')),
        asked: (host.querySelector('.tdh__asked') || {classList: {contains: () => null}}).classList.contains('tdh__asked--old') };
    })()"""

    def look(self, m, d=0, r=0):
        self.show(m)
        self.no_errors()
        return self.js(self.LOOK % (ROW % (d, r)))

    def test_m_m7_each_look_by_its_key_alone(self):
        base = self.look(SC["main"])
        self.assertEqual((base["warnRow"], base["tag"], base["tagIcon"], base["old"], base["here"], base["pinned"], base["asked"]),
                         (True, True, True, True, [True, False], False, False))
        m = copy.deepcopy(SC["main"])
        r = m["margins"]["divisions"][0]["rows"][0]
        r["check"]["detail"], r["sell"]["age"], r["buy"]["place"] = "CargoDeck agrees", "1 min", "Nowhere in particular"
        self.assertEqual(self.look(m), base, "the sentences changed, the keys not")
        r["check"]["tone"], r["sell"]["age_tone"], r["buy"]["here"], r["pinned"] = None, None, False, True
        got = self.look(m)
        self.assertEqual((got["warnRow"], got["tag"], got["tagIcon"], got["old"], got["here"], got["pinned"]),
                         (False, False, False, False, [False, False], True))
        q = copy.deepcopy(SC["main"])
        row2 = q["margins"]["divisions"][0]["rows"][1]
        self.assertTrue(self.look(q, 0, 1)["stock"])
        row2["buy"]["stock"] = "plenty in stock"
        self.assertTrue(self.look(q, 0, 1)["stock"], "stock_tone, not the words")
        row2["buy"]["stock_tone"] = None
        self.assertFalse(self.look(q, 0, 1)["stock"])
        s = copy.deepcopy(SC["stale"])
        self.assertTrue(self.look(s)["asked"])
        s["desk"]["asked"]["text"] = "Asked just now"
        self.assertTrue(self.look(s)["asked"], "asked.stale, not the words")
        s["desk"]["asked"]["stale"] = False
        self.assertFalse(self.look(s)["asked"])
        n = copy.deepcopy(SC["nocd"])
        self.assertEqual(self.look(n)["note"], [[True, "#i-warn"]])
        n["margins"]["note_tone"] = None
        self.assertEqual(self.look(n)["note"], [[False, "#i-dot"]], "note_tone, not the words")
        nv = copy.deepcopy(SC["never"])
        nv["margins"]["note"] = "Something else entirely."
        self.show(nv)
        self.assertEqual(self.js("document.querySelector('#view-host .mg > .cln use').getAttribute('href')"), "#i-find", "state never")
        f = copy.deepcopy(SC["failold"])
        self.assertEqual(self.look(f)["fail"], [True])
        f["desk"]["fail"] = None
        self.assertEqual(self.look(f)["fail"], [], "fail a string or nothing")
        mv = copy.deepcopy(SC["moved"])
        self.show(mv)
        self.assertEqual(self.js("Array.from(document.querySelectorAll('#view-host .mg > .cln--warn')).map((n) => n.textContent.trim())"),
                         [mv["margins"]["moved"]])

    def test_m_m7_the_check_tag_draws_the_model_s_word(self):
        for word in ("OK", "DIFFERS", "<b>x</b>"):
            for tone in ("warn", None):
                with self.subTest(word=word, tone=tone):
                    m = copy.deepcopy(SC["main"])
                    m["margins"]["divisions"][0]["rows"][0]["check"] = {"word": word, "tone": tone, "detail": "from CargoDeck"}
                    got = self.look(m)
                    self.assertEqual(self.js(TAG % (ROW % (0, 0))),
                                     word + " from CargoDeck" if word != "<b>x</b>" else "<b>x</b> from CargoDeck")
                    self.assertEqual((got["tag"], got["tagIcon"], got["warnRow"]), (tone == "warn",) * 3)
        self.show(SC["main"])
        self.assertEqual(self.js(TAG % (ROW % (1, 1))), "DIFFERS from CargoDeck")

    # --- what each state draws
    def test_what_each_state_draws(self):
        for sid in STATES:
            with self.subTest(sid):
                m = SC[sid]
                self.show(m)
                self.no_errors()
                keys = self.js(D.KEYS)
                if m["off"]:
                    self.assertEqual(keys, ["head", "empty"])
                    self.assertEqual(self.js(EMPTY), ["No trade desk", m["off"]])
                    continue
                self.assertEqual(keys[:2], ["head", "desk"])
                d, g = m["desk"], m["margins"]
                self.assertEqual(self.count(".mgd"), len(g["divisions"]))
                self.assertEqual(self.count(".mg__src"), 1 if g["state"] == "ok" else 0)
                self.assertEqual(self.count(".mg__fees"), 1 if g["state"] == "ok" and g["fees"] else 0)
                self.assertEqual(self.line(".mg__sys"), g["system"]["text"])
                fail = self.js("Array.from(document.querySelectorAll('#view-host .mgv > .cln')).map((n) => n.textContent.trim())")
                self.assertEqual(fail, [d["fail"]] if d["fail"] else [])
                if d["fail"]:
                    self.assertTrue(self.js("(() => { const f = document.querySelector('#view-host .mgv > .cln'); "
                                            "return f.previousElementSibling.classList.contains('tdh') && f.nextElementSibling.classList.contains('mg'); })()"),
                                    "between the head and the block")
                for i, dv in enumerate(g["divisions"]):
                    self.assertEqual(self.js("document.querySelectorAll('#view-host .mgd')[%d].querySelectorAll('.mgr').length" % i), len(dv["rows"]))
                    self.assertEqual(self.js("!!document.querySelectorAll('#view-host .mgd')[%d].querySelector('.mgd__empty')" % i), bool(dv["empty"]))
                    more = dv["more"]
                    self.assertEqual(self.js("(document.querySelectorAll('#view-host .mgd')[%d].querySelector('.td-more') || {textContent: ''}).textContent.trim()" % i),
                                     "+%d more" % more if more else "")
                notes = [x for x in (g["moved"], g["note"]) if x]
                self.assertEqual(self.js("Array.from(document.querySelectorAll('#view-host .mg > .cln')).map((n) => n.textContent.trim())"), notes)
        self.show(SC["pinned"])
        self.assertEqual(self.count(".mgr--pinned"), 1)
        self.show(SC["asking"])
        self.assertEqual(self.count(".mgr"), 6, "the answer in hand stays drawn under a run")

    # --- M-G9
    def test_m_g9_off_and_no_desk(self):
        for m, sub in ((SC["off"], OFF), (SC["replay"], REPLAY), ({"view": "trade", "desk": None, "margins": None, "off": None}, "?")):
            with self.subTest(sub):
                self.show(m)
                self.no_errors()
                self.assertEqual(self.js(D.KEYS), ["head", "empty"])
                self.assertEqual(self.js(EMPTY), ["No trade desk", sub])
                self.assertEqual(self.count(".td, .mg"), 0)
        m = copy.deepcopy(SC["main"])
        m["margins"] = None
        self.show(m)
        self.no_errors()
        self.assertEqual((self.count(".tdh"), self.count(".mg")), (1, 0), "margins null: the head alone")
        self.assertEqual(self.line(".tdh__asked"), "Asked 10:04 AM · 3 min ago")

    # --- M-G6, M-G7: the levels
    def test_m_g6_the_levels_to_the_figure(self):
        self.show(SC["main"])
        self.no_errors()
        got = self.js(LEVELS)
        self.assertEqual((got["desk"], got["head"], got["btn"], got["block"]), (None, None, None, None), "never")
        self.assertEqual((got["cap"], got["src"], got["srcSub"], got["fees"]), (2.2, 2.4, 2.6, 3.1))
        within, out = got["divs"]
        self.assertEqual(within["rows"], [None, 3.45, 3.85])
        self.assertEqual(out["rows"], [None, 3.5, 3.9])
        self.assertEqual((within["head"], out["head"], within["left"], out["left"]), (None, None, 3.3, 3.3))
        # sub-lines: row 1 2.8, rows 2 and 3 3.7, never a "warn" stock's (Quantum Superconductors' buy end, the out list's first)
        self.assertEqual(within["subs"], [[2.8, 2.8], [None], [3.7]])
        self.assertEqual(out["subs"], [[None, 2.8], [], []])
        self.assertEqual(sorted(x[1] for x in got["lines"] if x[1] is not None), [2.9, 3.2])
        m = copy.deepcopy(SC["main"])
        m["margins"].update(note="CargoDeck was not asked.", note_tone=None)
        self.show(m)
        self.assertIn(["CargoDeck was not asked.", 3.35], self.js(LEVELS)["lines"], "a note with no tone in state ok")
        for sid, want in (("nocd", None), ("never", None), ("failed", None), ("moved", None), ("failold", None), ("failnever", None)):
            with self.subTest(sid):
                self.show(SC[sid])
                lines = self.js(LEVELS)["lines"]
                warn = [x for x in lines if x[0][:12] in ("CargoDeck di", "A press asks", CHILD_FAILED[:12], "Asked in Pyr", "Could not as")]
                self.assertTrue(warn and all(x[1] is want for x in warn), (sid, lines))
        for sid in ("never", "failed"):
            self.show(SC[sid])
            self.assertIsNone(self.js(LEVELS)["cap"], "the caption line gives way in state ok only")
        e = copy.deepcopy(SC["empty"])
        self.show(e)
        self.assertIsNone(self.js(LEVELS)["divs"][1]["empty"], "a division's empty never")

    # --- M-G8: the views menu
    def test_m_g8_the_menu_lists_trade_after_crafting_with_the_coin(self):
        picks = self.js("Array.from(document.querySelectorAll('.pick[data-view]')).map((b) => [b.dataset.view, "
                        "b.querySelector('.pick__t').textContent, b.querySelector('use').getAttribute('href')])")
        names = [p[0] for p in picks]
        self.assertIn("trade", names)
        self.assertEqual(names[names.index("crafting") + 1], "trade")
        self.assertEqual(picks[names.index("trade")][1:], ["Trade", "#i-coin"])
        self.assertIn("trade", self.js("window.scdash.views"))


class TradeStyleAsText(unittest.TestCase):
    """The view's rules use the built tokens, no color literal of their own; the two columns by a container query;
    the four lists and the settings sentence in app.js."""

    SEL = re.compile(r"\.(mg|mgv|mgd|mgl|mgr|mge|mgck)(?![a-z0-9])|\.(mg|mgd|mgr|mge)__")

    def css(self):
        return re.sub(r"/\*.*?\*/", "", (WEB / "style.css").read_text(encoding="utf-8"), flags=re.S)

    def rules(self):
        return [(s.strip(), b) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", self.css()) if self.SEL.search(s)]

    def test_no_color_literal_and_token_sizes(self):
        rules = self.rules()
        self.assertGreaterEqual(len(rules), 40, "the view's rules are in style.css")
        bad = ["%s { %s }" % (sel, decl.strip()) for sel, body in rules for decl in body.split(";")
               if ":" in decl and D.DeskStyleAsText.COLOR.search(decl.split(":", 1)[1])]
        self.assertEqual(bad, [])
        sizes, icons = [], []
        for sel, body in rules:
            for decl in body.split(";"):
                if ":" not in decl:
                    continue
                prop, val = (x.strip() for x in decl.split(":", 1))
                if prop.lower() not in ("font-size", "font"):
                    continue
                if prop.lower() == "font-size" and re.fullmatch(r"\d+(\.\d+)?px", val) and sel.endswith(".i"):
                    icons.append(sel)
                elif D.DeskStyleAsText.SIZE.search(val) or "var(--t-" not in val:
                    sizes.append("%s { %s: %s }" % (sel, prop, val))
        self.assertEqual(sizes, [], "a text size not from the page's tokens")
        self.assertEqual(len(icons), 3, "the icons' px sizes")

    def test_one_size_set_and_the_container_query(self):
        css = self.css()
        self.assertNotIn("mg--view", css, "M-G6: no placement-B size remains")
        self.assertNotIn("mg--view", (WEB / "app.js").read_text(encoding="utf-8"))
        self.assertRegex(css, r"@container view \(width >= 1500px\)\s*\{\s*\.mg__divs\s*\{[^}]*grid-template-columns:\s*minmax\(0, 1fr\) minmax\(0, 1fr\)")
        for sel, want in ((r"\.mgr__c", r"var\(--t-xl\)"), (r"\.mgr__m", r"var\(--t-2xl\)"), (r"\.mgr", r"padding: var\(--s-3\) 0 var\(--s-3\) var\(--s-3\)"),
                          (r"\.mg__divs", r"gap: var\(--s-5\)"), (r"\.mg", r"gap: var\(--s-3\); min-width: 0; margin-top: var\(--s-3\)")):
            self.assertRegex(css, r"(?m)^%s \{[^}]*%s" % (sel, want), sel)

    def test_the_lists_and_the_settings_sentence(self):
        js = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn('["crafting", "Crafting", "doc"], ["trade", "Trade", "coin"],', js)
        self.assertRegex(js, r'HANDS_FOOT_VIEWS = new Set\(\[[^\]]*"trade"')
        self.assertRegex(js, r'SHORT_FEED = new Set\(\[[^\]]*"trade"')
        self.assertIn("trade: vTrade,", js)
        m = re.search(r"const SET_TD_HELP = ((?:\s*\"[^\"]*\"\s*\+?)+);", js)
        self.assertEqual("".join(re.findall(r"\"([^\"]*)\"", m.group(1))), HELP)


# ---------------------------------------------------------------------------------- the frames
class Frames(Page):
    REGIONS, NAME, HANDS = BARE, "", HN.FOOT

    @classmethod
    def setUpClass(cls):
        cls.start_page()

    def frames(self, ids):
        caps, rows = os.environ.get("TRADE_CAPTURES"), []
        try:
            for sid in ids:
                m = SC[sid]
                for frame, *_ in C.FRAMES:
                    for bar in (False, True):
                        want = self.REGIONS[frame][1] - (C.BAR if bar else 0)
                        what = "%s %s%s%s" % (sid, self.NAME, frame, " bar" if bar else "")
                        self.show(m, bar, self.HANDS)
                        got = C.region(self.page, frame, want)
                        self.show(m, bar, self.HANDS)
                        time.sleep(0.25)
                        p = self.js(PROBE)
                        f = self.js(D.MEASURE)
                        p.update(case="A-%s%s %s%s" % (sid, " seat" if self.NAME else "", frame, " bar" if bar else ""), region=got)
                        rows.append(json.dumps(p))
                        if caps:
                            Path(caps).mkdir(parents=True, exist_ok=True)
                            self.page.screenshot(str(Path(caps) / ("%s_%s%s%s.png" % (sid, self.NAME, frame, "_bar" if bar else ""))))
                        with self.subTest(what):
                            self.assertEqual(got, [self.REGIONS[frame][0], want], what)
                            self.no_errors()
                            self.assertEqual(self.js(T.SMALL_TYPE), [], what)
                            self.assertGreaterEqual(p["small"], 18, what)
                            self.assertEqual(f["past"], [], what)
                            self.assertFalse(f["scrolls"] or f["over"], what)
                            # the last block's bottom against the view's less its bottom padding: a rounding pixel into the
                            # padding is in sight (the design's probe allowed it too); past the view's own box is MEASURE's
                            self.assertLessEqual(p["over"], 1, what)
                            self.assertEqual((p["clipped"], p["past"], p["notBiggest"]), ([], [], []), what)
                            self.assertEqual(p["never"], [], what + ": the never list in sight")
                            self.check(m, p, what)
        finally:
            out = os.environ.get("TRADE_MEASURED")
            if out:
                with open(out, "a", encoding="utf-8") as fh:
                    fh.write("\n".join(rows) + "\n")

    def check(self, m, p, what):
        if m["off"] or not m["margins"]:
            return
        g = m["margins"]
        self.assertTrue(p["btn"], what + ": the button")
        self.assertEqual(len(p["divs"]), len(g["divisions"]))
        for dv, x in zip(g["divisions"], p["divs"]):
            self.assertTrue(x["head"], what + ": a division's head")
            if dv["rows"]:
                self.assertTrue(x["first"], what + ": its first row")
            if dv["empty"]:
                self.assertTrue(x["empty"], what + ": its empty line")
            n = dv["more"] + x["of"] - x["rows"]
            self.assertEqual(x["more"], "+%d more" % n if n else "", what + ": +N more")


def halves(ids):
    k = (len(ids) + 1) // 2
    return ids[:k], ids[k:]


A, B = halves(STATES)


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class TradeFramesFootA(Frames, unittest.TestCase):
    def test_frames(self):
        self.frames(A)


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class TradeFramesFootB(Frames, unittest.TestCase):
    def test_frames(self):
        self.frames(B)

    def test_main_in_the_light_look(self):
        """Captures only, with TRADE_CAPTURES: the tokens followed in the light look (looked at, not measured)."""
        caps = os.environ.get("TRADE_CAPTURES")
        if not caps:
            self.skipTest("TRADE_CAPTURES not set")
        conf = self.scene.inst.data / "config.json"
        keep = conf.read_text(encoding="utf-8")
        try:
            c = json.loads(keep)
            c["theme"] = dict(c.get("theme") or {}, appearance="light")
            conf.write_text(json.dumps(c), encoding="utf-8")
            time.sleep(3)
            self.show(SC["main"], False, self.HANDS)
            C.region(self.page, "P-off", BARE["P-off"][1])
            self.show(SC["main"], False, self.HANDS)
            Path(caps).mkdir(parents=True, exist_ok=True)
            self.page.screenshot(str(Path(caps) / "main_P-off_light.png"))
        finally:
            conf.write_text(keep, encoding="utf-8")
            time.sleep(3)


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class TradeFramesSeatA(Frames, unittest.TestCase):
    REGIONS, NAME, HANDS = SEAT, "seat_", None

    def test_frames(self):
        self.frames(A)


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class TradeFramesSeatB(Frames, unittest.TestCase):
    REGIONS, NAME, HANDS = SEAT, "seat_", None

    def test_frames(self):
        self.frames(B)


# ---------------------------------------------------------------------------------- the service's own model
# A hand pick sent to the service itself: TRK_FEED (test_page_browser) answers every POST /api/view with its own
# {ok: true} and sends nothing, so window.scdash.post cannot pick on a page that has it. An XMLHttpRequest is not
# wrapped by it; it carries the page's token as app.js's request() does. Resolves to {status, body}.
PICK_PAST_THE_STUB = ("new Promise((ok) => { const x = new XMLHttpRequest(); x.open('POST', '/api/view'); "
                      "x.setRequestHeader('Content-Type', 'application/json'); "
                      "x.setRequestHeader('X-SCDash-Token', document.querySelector('meta[name=\"scdash-token\"]').getAttribute('content')); "
                      "x.onload = () => ok({status: x.status, body: x.responseText}); x.onerror = () => ok({status: 0, body: ''}); "
                      "x.send(JSON.stringify({view: %s})); })")


def trade_view_built():
    try:
        from scdash import views
    except Exception:                     # noqa: BLE001
        return False
    return "trade" in getattr(views, "MODELS", {})


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@unittest.skipUnless(trade_view_built(), "waits on part R (scdash/views.py's MODELS has no 'trade'): the lead runs it once part R is in the tree")
@browser_gate.real_browser
class TradeFromTheService(unittest.TestCase):
    """A test service whose desk runs the tests' stand-in reader (tradedesk_standin.py, answering with
    tradedesk_fixture/'s files, a copy of the reader's own expected output): Trade picked by hand, Ask pressed, and the
    page draws both divisions from the service's own model. No figure, commodity or place of the fixture is pinned."""

    def test_ask_draws_both_divisions(self):
        tmp = Path(tempfile.mkdtemp(prefix="trade-svc-"))
        self.addCleanup(shutil.rmtree, str(tmp), True)
        control = tmp / "control.json"
        ok = lambda f: {"exit": 0, "out": f}                     # noqa: E731
        control.write_text(json.dumps({"routes:log": ok("routes.json"), "routes:store": ok("routes.json"), "routes:none": ok("routes.json"),
                                       "sell": {"exit": 2}, "margins": ok("margins.json"), "market": ok("market.json")}), encoding="utf-8")
        scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", settings=T.CONTROLS_SHOWN,
                        env={"SCDASH_TEST_TRADE": str(HERE / "tradedesk_standin.py"), "SCDASH_TRADE_STANDIN": str(control)})
        self.addCleanup(scene.stop)
        scene.start()
        edge = T.Edge(T.find_edge())
        self.addCleanup(edge.close)
        page = edge.new_page(scene.url, before=(T.GUARD, T.TRK_FEED))
        self.addCleanup(page.close)
        self.assertTrue(page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20))
        C.region(page, "P-off", 3200)
        # The pick goes past TRK_FEED's stub, which answers every POST /api/view itself and never sends it (T1027: the
        # stub's {ok: true} hid that the pick had not reached the service): an XMLHttpRequest with the page's token.
        got = page.js(PICK_PAST_THE_STUB % json.dumps("trade"))
        self.assertEqual(got.get("status"), 200, got)
        answer = json.loads(got["body"])
        self.assertTrue(answer.get("ok"), got)
        self.assertEqual((answer.get("view") or {}).get("name"), "trade", "the service's own answer, not the stub's")
        self.assertTrue(page.wait("document.getElementById('view-host').className === 'v v--trade'", 15), "Trade picked by hand")
        self.assertTrue(page.wait("!!document.querySelector('#view-host [data-td=\"ask\"]') && !document.querySelector('#view-host [data-td=\"ask\"]').disabled", 15),
                        page.js("document.getElementById('view-host').innerText"))
        page.js("document.querySelector('#view-host [data-td=\"ask\"]').click()")
        drawn = ("document.querySelectorAll('#view-host .mgd').length === 2 && "
                 "Array.from(document.querySelectorAll('#view-host .mgd .mgd__h')).every((h) => h.textContent.trim().length > 0) && "
                 "document.querySelectorAll('#view-host .mgd .mgr').length >= 1")
        self.assertTrue(page.wait(drawn, 45), page.js("document.getElementById('view-host').innerText"))
        model = json.loads(page.js("window.__trk.last"))["board"]["model"]     # the stream's payload: the board holds the model
        self.assertEqual(model["view"], "trade")
        self.assertEqual(model["margins"]["state"], "ok")
        heads = page.js("Array.from(document.querySelectorAll('#view-host .mgd__h')).map((h) => h.textContent.trim())")
        self.assertEqual(heads, [d["head"] for d in model["margins"]["divisions"]], "both heads from the service's own model")
        self.assertEqual(page.js("window.__trk.errs"), [])
        self.assertEqual(page.js("window.__guard.markup"), [])


if __name__ == "__main__":
    unittest.main()
