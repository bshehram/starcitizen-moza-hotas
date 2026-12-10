"""Cargo with trade on the page (dashboard/UPDATES.md phase 4, stage CG2 part A2; requirement UP-R45 for
Cargo's trade blocks, Travel and Selling; the design dashboard/design/updates/cargo/CARGO.md, DECISIONS
VW-41, PG-17 as widened; rulings U106 to U109).

What is checked, in headless Edge over the DevTools protocol (started through tools/headless.py by the
harness), on one service on run_a.log whose Cargo, Travel and Selling views are fed models made in-process
by `views` (test_page_cargo's base, test_views_cargo's invented session and tables), with the design's
invented words put into CG1b's keys:

- the goods cards: a card with both sides, with one, with none (its name alone), with `at_here`, with and
  without `for_ship`; half cards exactly from four goods; `goods_line` as sent with `goods_from` once at its
  right, and no line made from `picks.goods.text` when it is null; a margin muted exactly when
  `margin.value` is below 0, its text unchanged; "here" exactly on an entry whose `here` is true; every
  estimate drawn starts "est." and nothing else does;
- buy-here: its caption, `from` once, its rows and "+N more" with `more`; the trades: the captions, the
  quantity (SCU, "as logged" or nothing), the sums only when sent, the open lines, `last_session`'s text alone;
- the switch: "Show my picks" / "Show the plan" exactly when `picks.goods.can_switch`, one POST
  /api/picks/group/show with exactly its body (a spy on fetch), nothing new drawn until the next message;
- the empty block's second line is the user's, and no screen of the part says "aboard" or "loaded";
- Travel's "What terminals there buy and sell" (`goods_there`), Selling's "Your goods" above its own rows
  with the row tags;
- the frames: every A2 screen in the four frames, the hand-pick bar off and on, at the design's regions:
  nothing scrolls, nothing past the view, no text under 18 px, no figure, day or "here" cut, and the design's
  counts (`cd`, `bh`, `tr`, `th`, `sr`, and `st` on h6) met from below; under a haul (h6) the trade blocks
  give way before the controls; `rec` and `nt` written to the log;
- old and new meet: models without CG1b's keys (and Cargo's with them empty) draw Cargo, Travel and Selling
  as main did, compared with main's own page (its app.js and style.css read from git at BASE, served
  through the DevTools protocol's Fetch domain), and their drawn text with a literal pinned from main's page.

With `CG2_CAPTURES` naming a folder, the frames tests write every screen's capture there under the
design's names (`<id>_<frame>[_bar].png`); with `CG2_MEASURED` naming a file, the measured counts.

Run: `python -m unittest discover -s dashboard/tests -p "test_page_cargo_trade.py"`."""
import copy
import json
import os
import subprocess
import sys
import time
import types
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_browser as T
import test_page_cargo as C

BASE = "b5cf74d"                      # main when stage CG2 part A2 began (part A1 on it)
BARE = {"P-on": (1080, 1103), "P-off": (1080, 1583), "L-on": (1140, 891), "L-off": (1920, 891)}   # no seat (CARGO.md)
CG1B = ("goods", "goods_from", "goods_line", "buy_here", "trades")

# ---------------------------------------------------------------------------------- the design's words
# (dashboard/design/updates/cargo/build.py, G1 to G7, H6, V1 to V4; every name and figure invented)
RMC, PL40 = C.RMC, C.PL40
FROM = "UEX, newest Dec 2"
LINE = "Your picks · 4:11 PM"
EST40 = "est. +147,200 for 64 SCU in a Golem grid"


def gp(price, at, date, system="Stanton", here=False, value=None):
    return {"price": price, "at": at, "system": system, "date": date, "value": value, "here": here}


def G(key, buy=None, sell=None, margin=None, mv=0, for_ship=None, at_here=None):
    return {"key": key, "buy": buy, "sell": sell, "margin": {"text": margin, "value": mv} if margin else None,
            "for_ship": for_ship, "at_here": at_here}


SIX = [G("Titanium", gp("7,100", "Example Mining Outpost", "Dec 2", here=True), gp("9,400", "Example City", "Nov 26"), "+2,300 a SCU", 2300, EST40),
       G("Laranite", gp("27,400", "Example Station", "Dec 1"), gp("31,000", "Example City", "Nov 26"), "+3,600 a SCU", 3600, "est. +230,400 for 64 SCU"),
       G(RMC, gp("6,250", PL40, "Dec 2", "Pyro"), gp("7,700", "Example Trade Hub", "Nov 30"), "+1,450 a SCU", 1450, "est. +92,800 for 64 SCU"),
       G("Hydrogen", gp("1,100", "Example Station", "Dec 2"), gp("1,480", "Example Refinery Station", "Nov 29", "Pyro"), "+380 a SCU", 380, "est. +24,320 for 64 SCU"),
       G("Agricium", gp("24,900", "Example City", "Nov 28"), gp("27,100", "Example Station", "Nov 26"), "+2,200 a SCU", 2200, "est. +140,800 for 64 SCU"),
       G("Quartz", gp("1,520", "Example Mining Outpost", "Dec 2", here=True), gp("1,710", "Example City", "Nov 26"), "+190 a SCU", 190, "est. +12,160 for 64 SCU")]
EDGE = [G("Titanium", gp("7,100", "Example Mining Outpost", "Dec 2"), gp("9,400", "Example City", "Nov 26"), "+2,300 a SCU", 2300, "est. +147,200 for 64 SCU",
          {"buy": {"price": "7,300", "date": "Dec 1"}, "sell": {"price": "6,900", "date": "Nov 28"}}),
        G(RMC, gp("123,456", PL40, "Dec 2", "Pyro"), None, None, 0, None, {"buy": {"price": "123,456", "date": "Dec 2"}, "sell": None}),
        G("Example Commodity With No Price"),
        G("Quantanium", gp("88,600", "Example Refinery Station", "Dec 1", "Pyro"), gp("88,100", "Example Station", "Nov 30"), "-500 a SCU", -500, None)]
BH_ROWS = [("Titanium", "7,100", "Dec 2", ("9,400", "Example City", "Stanton", "Nov 26"), "+2,300 a SCU", "est. +147,200 for 64 SCU"),
           (RMC, "6,250", "Dec 1", ("7,700", PL40, "Pyro", "Nov 30"), "+1,450 a SCU", "est. +92,800 for 64 SCU"),
           ("Hydrogen", "1,100", "Dec 2", ("1,480", "Example Refinery Station", "Pyro", "Nov 29"), "+380 a SCU", "est. +24,320 for 64 SCU"),
           ("Quartz", "1,520", "Dec 2", ("1,710", "Example City", "Stanton", "Nov 26"), "+190 a SCU", "est. +12,160 for 64 SCU"),
           ("Iron", "310", "Dec 2", ("420", "Example Station", "Stanton", "Nov 28"), "+110 a SCU", "est. +7,040 for 64 SCU"),
           ("Copper", "560", "Dec 1", ("650", "Example Trade Hub", "Pyro", "Nov 27"), "+90 a SCU", "est. +5,760 for 64 SCU"),
           ("Aluminum", "300", "Dec 2", ("370", "Example City", "Stanton", "Nov 26"), "+70 a SCU", "est. +4,480 for 64 SCU"),
           ("Silicon", "190", "Dec 2", ("240", "Example Station", "Stanton", "Nov 25"), "+50 a SCU", "est. +3,200 for 64 SCU")]
BH = {"where": "Example Mining Outpost", "from": FROM, "more": 3,
      "rows": [{"what": w, "buy": b, "date": d, "sell": {"price": s[0], "at": s[1], "system": s[2], "date": s[3]}, "margin": m, "for_ship": f}
               for w, b, d, s, m, f in BH_ROWS]}


def TR(did, what, scu, amount, at, text, logged=None):
    return {"did": did, "what": what, "scu": scu, "logged": logged, "amount": amount, "at": at, "text": text}


OPEN = [{"what": "Titanium", "text": "Bought 4:12 PM, no sale logged since"}]
TRADES = {"rows": [TR("Sold", RMC, None, "123,456,789", PL40, "12:41 PM", "8 as logged"), TR("Bought", "Titanium", "64", "454,400", "Example Mining Outpost", "4:12 PM"),
                   TR("Sold", "Laranite", "32", "992,000", "Example City", "3:40 PM"), TR("Bought", "Laranite", "32", "876,800", "Example Station", "3:02 PM"),
                   TR("Sold", "Quartz", "64", "109,440", "Example City", "2:31 PM"), TR("Bought", "Quartz", "64", "97,280", None, "2:05 PM")],
          "more": 2, "spent": "1,428,480", "earned": "124,558,229", "net": "+123,129,749", "open": OPEN, "last_session": None}
TRADES0 = dict(TRADES, spent=None, earned=None, net=None)
LAST = "Last session: bought 64 SCU of Titanium at Example Mining Outpost, Dec 7, no sale logged"
TRADES_L = {"rows": [], "more": 0, "spent": None, "earned": None, "net": None, "open": [], "last_session": {"what": "Titanium", "text": LAST}}
TR3 = {"rows": copy.deepcopy(TRADES["rows"][1:4]), "more": 0, "spent": "1,331,200", "earned": "992,000", "net": "-339,200", "open": OPEN, "last_session": None}
S400 = [dict(g, for_ship="est. +%s for 400 SCU" % format(g["margin"]["value"] * 400, ",")) for g in SIX[:3]]
BOUGHT = "Bought 64 SCU of Titanium at 7,100 (4:12 PM)"
BEST = [{"price": "9,400", "date": "Nov 26", "gain": "+147,200", "at": "Example City"}, {"price": "9,200", "date": "Nov 25", "gain": "+134,400", "at": PL40},
        {"price": "8,900", "date": "Nov 26", "gain": "+115,200", "at": "Example Trade Hub"}]
PLAN = "Plan: buy Titanium at Example Mining Outpost, sell it at Example City"
GOODS_THERE = [{"kind": "buys", "what": "Titanium", "why": "bought", "text": "Buys Titanium at 9,400 (Nov 26)"},
               {"kind": "sells", "what": "Hydrogen", "why": "picked", "text": "Sells Hydrogen at 1,100 (Dec 2)"},
               {"kind": "buys", "what": "Laranite", "why": "picked", "text": "Buys Laranite at 31,000 (Nov 26)"},
               {"kind": "buys", "what": RMC, "why": "picked", "text": "Sells " + RMC + " at 123,456 (Nov 26)"}]


def SR(what, here, hdate, best, why=None):
    bp, bd, bat = best
    r = {"what": what, "scu": None, "quality": None, "price": None, "uex": here, "uex_date": hdate, "value": None,
         "best": {"price": bp, "at": bat, "date": bd}, "note": None}
    if why:
        r["why"] = why
    return r


GOODS_V3 = [SR("Titanium", "9,400", "Nov 26", ("9,600", "Nov 25", PL40), "bought"), SR("Laranite", "30,200", "Nov 26", ("31,000", "Nov 26", "Example Trade Hub"), "picked"),
            SR(RMC, "7,500", "Nov 30", ("7,700", "Nov 30", "Example Trade Hub"), "picked"), SR("Agricium", "26,500", "Nov 26", ("27,100", "Nov 26", "Example Station"), "picked")]
PAYS = [SR("Hephaestanite", "1,750,000", "Nov 26", ("1,800,000", "Nov 26", "Example Refinery Station")), SR("Titanium", "9,400", "Nov 26", ("9,600", "Nov 25", PL40)),
        SR("Gold", "28,000", "Nov 26", ("28,400", "Nov 26", "Example Station")), SR("Beryl", "4,100", "Nov 26", ("4,300", "Nov 24", "Example Trade Hub"))]
GOODS_V4 = [SR("Titanium", None, None, ("9,600", "Nov 25", PL40), "bought"), SR("Laranite", None, None, ("31,000", "Nov 26", "Example Trade Hub"), "picked"),
            SR(RMC, None, None, ("7,700", "Nov 30", "Example Trade Hub"), "other")]
PLAN_ROWS = [{"what": "Quartz", "scu": "16", "quality": None, "price": "1,710", "uex": None, "value": "27,360", "note": None},
             {"what": "Iron", "scu": "32", "quality": None, "price": "420", "uex": None, "value": "13,440", "note": None}]


def picks(showing, can_switch=True, text="Picked 4:11 PM"):
    return {"goods": {"items": [{"key": g["key"]} for g in SIX[:3]], "text": text, "left_out": 0, "max": 6, "showing": showing,
                      "plan_goods": ["Titanium"], "can_switch": can_switch, "here": None, "here_name": None}}


# the design's counts drawn, [P-on, P-on bar, P-off, P-off bar, L-on, L-on bar, L-off, L-off bar] (THE DESIGN's table)
DESIGN = {"g1": {"cd": [6] * 8}, "g2": {"cd": [4] * 8}, "g3": {"bh": [7, 6, 8, 8, 5, 4, 5, 4]}, "g4": {"tr": [6, 4, 6, 6, 3, 4, 6, 5]},
          "g1-bare": {"cd": [6] * 8}, "g2-bare": {"cd": [4] * 8}, "g3-bare": {"bh": [8, 7, 8, 8, 6, 5, 6, 5]}, "g4-bare": {"tr": [6, 6, 6, 6, 4, 3, 6, 6]},
          "g2-noship": {"cd": [3] * 8}, "g4-nosum": {"tr": [6, 5, 6, 6, 4, 4, 6, 6]}, "g5-plan": {}, "g5-picks": {"cd": [3] * 8}, "g6": {}, "g7": {},
          "h6": {"st": [6, 6, 10, 9, 4, 4, 5, 4], "cd": [0] * 8, "tr": [0] * 8},
          "h6-usual": {"st": [2] * 8, "cd": [2, 0, 1, 0, 0, 0, 0, 0], "tr": [0, 0, 3, 3, 0, 0, 0, 0]},
          "v1": {"th": [6] * 8}, "v2": {"th": [2, 0, 6, 2, 0, 0, 0, 0]}, "v3": {"sr": [8, 8, 8, 8, 8, 6, 8, 6]}, "v4": {"sr": [5] * 8}}
# g4-nosum in P-on with the bar: the design measured 6 trade rows, the build draws 5 (Dec 9, T562: with every unit above
# 6.0 dropped the sixth row still does not fit; brought to the lead, not met)
DESIGN_REC = {"h6": [0] * 8, "h6-usual": [0, 2, 0, 2, 1, 1, 1, 0]}
DESIGN_NT = {"h6": [2, 0, 1, 0, 2, 0, 0, 0]}

# ---------------------------------------------------------------------------------- the page's probes
MEASURE = r"""
(() => {
  const v = document.getElementById("view"), host = document.getElementById("view-host");
  const drawn = (n) => !!n && n.getClientRects().length > 0 && !n.closest(".is-cut");
  const vr = v.getBoundingClientRect(), cs = getComputedStyle(v);
  const inner = { left: vr.left + parseFloat(cs.paddingLeft), right: vr.right - parseFloat(cs.paddingRight) };
  const past = [];
  for (const el of host.querySelectorAll("*")) {
    if (el.closest("svg") || !drawn(el)) continue;
    const b = el.getBoundingClientRect();
    if (b.width && (b.right > inner.right + 0.5 || b.left < inner.left - 0.5 || b.bottom > vr.bottom + 0.5))
      past.push((el.className && el.className.baseVal === undefined ? el.className : el.tagName) + ": " + el.textContent.trim().slice(0, 30));
  }
  // a figure, a day, "here", a margin, a sum or an estimate is never cut: drawn whole in its own box
  const cutFigs = [];
  for (const el of host.querySelectorAll(".dl__keep, .gc__m, .gc__here, .gc__est, .gtr__est, .fdate, .trow2__q, .trow2__amt, .trow2__t, .tsum__i, " +
                                         ".sr__here, .stop__scu, .fig__num, .fig__unit, .fig__al, .cman__k > *")) {
    if (!drawn(el)) continue;
    // an estimate wraps and is never clamped: its text taller than its box is cut too
    const est = el.matches(".gc__est, .gtr__est");
    let cutAt = (el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1) || (est && el.clientHeight > 0 && el.scrollHeight > el.clientHeight + 1);
    const b = el.getBoundingClientRect();
    for (let a = el.parentElement; a && !cutAt && a !== host; a = a.parentElement) {
      const s = getComputedStyle(a);
      if (s.overflowX === "visible" && s.overflowY === "visible") continue;
      const r = a.getBoundingClientRect();
      cutAt = b.left < r.left - 0.5 || b.right > r.right + 0.5 || b.top < r.top - 0.5 || b.bottom > r.bottom + 0.5;
    }
    if (cutAt) cutFigs.push(el.className + ": " + el.textContent);
  }
  const texts = (sel) => Array.from(host.querySelectorAll(sel)).filter(drawn).map((n) => n.textContent.trim());
  const ctl = host.querySelector(".ctl");
  return {
    region: [Math.round(vr.width), Math.round(vr.height)], past: past, cutFigs: cutFigs,
    scrolls: v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1, over: v.classList.contains("is-over"),
    cd: texts(".gcard").length, bh: texts(".bhr:not(.bhr--head)").length, tr: texts(".trow2").length,
    th: texts(".cg-there .hlist > li").length, sr: texts(".selltab .sr:not(.sr--head)").length,
    st: texts(".cman__stop").length, rec: texts(".cg-rec .cbr__list > .cln").length, nt: texts(".cman__notes > .cln").length,
    trade: texts(".gcard, .bhr:not(.bhr--head), .trow2, .cg-open .cln, .cg-sw .swl").length, ctl: ctl ? drawn(ctl) : null, now: drawn(host.querySelector(".cman__stop--now")),
    toned: texts(".cln--warn"), words: host.innerText,
    more: texts(".fams__more").filter(Boolean)
  };
})()
"""
SPY = r"""
(() => {
  const f = window.fetch;
  window.__sent = [];
  window.fetch = (url, opt) => {
    if (opt && opt.method === "POST" && String(url) === "/api/picks/group/show") {
      window.__sent.push(JSON.parse(opt.body));
      return Promise.resolve(new Response('{"ok": true}', { status: 200, headers: { "Content-Type": "application/json" } }));
    }
    return f(url, opt);
  };
})();
"""


def base_models(holder):
    """Cargo's, Travel's and Selling's models of test_views_cargo's one haul, made by `views` over invented tables."""
    import test_catalogs as TC
    import test_views_cargo as TVC
    from scdash import views
    t = TC.Tables(briefs=TC.briefs_doc())
    holder.addCleanup(t.cleanup)
    p = TVC.one_haul(t.ref())
    cargo, travel, selling = (views.cargo_view(TVC.ctx_of(p.st)), views.travel_view(TVC.ctx_of(p.st)),
                              views.selling_view(TVC.ctx_of(p.st)))
    assert cargo["contract"] and cargo["manifest"] and all(k in cargo for k in CG1B), "the base model"
    for m in (cargo, travel):
        m["controls"] = copy.deepcopy(C.CTL)
    return cargo, travel, selling


def trade_screens(cargo):
    """The design's G screens (no contract) and H6's two, from Cargo's model with CG1b's keys filled."""
    g0 = copy.deepcopy(cargo)
    g0.update(contract=None, manifest=None, brief=None, pickup=None, this_stop=None, stops=[], grid=None, contract_total=None, keys=None,
              trade=None, earned=None, next=None, head="Pilot seat · Drake Golem OX", goods=[], goods_from=None, goods_line=None,
              buy_here=None, trades=None)

    def g(**kw):
        m = copy.deepcopy(g0)
        m.update(copy.deepcopy(kw))
        return m
    sc = {
        "g1": g(goods=SIX, goods_from=FROM, goods_line=LINE),
        "g2": g(goods=EDGE, goods_from=FROM, goods_line=LINE),
        "g3": g(buy_here=BH),
        "g4": g(head="Trade run", trade={"bought": BOUGHT, "sell": None, "best": BEST}, trades=TRADES),
        "g2-noship": g(goods=[dict(x, for_ship=None) for x in SIX[:3]], goods_from=FROM, goods_line=LINE),
        "g4-nosum": g(head="Trade run", trade={"bought": BOUGHT, "sell": None, "best": BEST[:1]}, trades=TRADES0),
        "g5-plan": g(trade={"bought": None, "sell": PLAN, "best": []}),
        "g5-picks": g(goods=SIX[:3], goods_from=FROM, goods_line=LINE),
        "g6": g(),
        "g7": g(trades=TRADES_L),
    }
    for k in ("g1", "g2", "g3", "g4"):
        sc[k + "-bare"] = sc[k]
    hs = C.screens(cargo)
    h6, hu = hs["h6"], copy.deepcopy(hs["h1"])
    hu["manifest"]["grid"] = C.GR("room to spare", None, "Anvil Liberator grid", "400")
    for m in (h6, hu):
        m.update(goods=copy.deepcopy(S400), goods_from=FROM, goods_line=LINE, trades=copy.deepcopy(TR3))
    sc["h6"], sc["h6-usual"] = h6, hu
    return sc


PICKS = {"g5-plan": picks("plan"), "g5-picks": picks("picks")}


def other_screens(travel, selling):
    tv = C.travel_screens(travel)
    for m in tv.values():
        m["goods_there"] = copy.deepcopy(GOODS_THERE)
    s0 = copy.deepcopy(selling)
    s0.update(where="Example City · trade terminal", rows_from="place", rows=copy.deepcopy(PAYS), total=None, sold=[], goods=copy.deepcopy(GOODS_V3))
    s4 = copy.deepcopy(s0)
    s4.update(where="Place not known", rows_from="plan", rows=copy.deepcopy(PLAN_ROWS), total="40,800 aUEC", goods=copy.deepcopy(GOODS_V4))
    return {"v1": tv["v1"], "v2": tv["v2"], "v3": s0, "v4": s4}


VIEW_OF = {"v1": "travel", "v2": "travel", "v3": "selling", "v4": "selling"}
BARE_IDS = {"g1-bare", "g2-bare", "g3-bare", "g4-bare", "v3", "v4"}


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class CargoTradeInTheBrowser(unittest.TestCase):
    """UP-R45 for Cargo's trade blocks, Travel and Selling (stage CG2 part A2): the design's screens from models made in-process."""

    @classmethod
    def setUpClass(cls):
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        cargo, travel, selling = base_models(holder)
        cls.sc = trade_screens(cargo)
        cls.sc.update(other_screens(travel, selling))
        cls.scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z")
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(T.GUARD, T.TRK_FEED, SPY))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")

    PICKED = r"""
    (async (view, m, pk) => { const g = window.__trk; await g.show(view, m, pk); const e = g.edit;
      g.edit = (p) => { p = e(p); if (p.board) p.board.view = Object.assign({}, p.board.view, { picked: true, auto: "now" }); return p; };
      g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) });
      await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))); })(%s, %s, %s)
    """

    def show(self, model, view="cargo", bar=False, pk=None):
        if bar:
            self.page.js(self.PICKED % (json.dumps(view), json.dumps(model), json.dumps(pk)))
        else:
            self.page.js("window.__trk.show(%s, %s, %s)" % (json.dumps(view), json.dumps(model), json.dumps(pk)))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--%s'" % view, 10), view)
        self.page.js("window.__trk.errs = []")
        time.sleep(0.25)

    def text(self, sel):
        return self.page.js(C.WORDS % json.dumps("#view-host " + sel))

    def no_errors(self):
        self.assertEqual(self.page.js("window.__trk.errs"), [])
        self.assertFalse(self.page.js("!!document.querySelector('.vfail')"), "the view could not be drawn")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    def setUp(self):
        C.region(self.page, "P-off", 3000)      # roomy: nothing gives way for want of room in the state checks

    # --- the goods cards
    def test_the_cards_draw_the_model_s_words(self):
        self.show(self.sc["g2"])
        self.no_errors()
        self.assertEqual(self.text(".gcard .ore__name"), [g["key"] for g in EDGE])
        self.assertEqual(self.text(".fams__top .ores__from"), [LINE])
        self.assertEqual(self.text(".gcards .asof"), [FROM], "goods_from once, at the line's right")
        cards = self.text(".gcard")
        self.assertEqual(cards[0], "Titanium +2,300 a SCU est. +147,200 for 64 SCU Buy at 7,100 (Dec 2) at Example Mining Outpost, Stanton "
                                   "Sell at 9,400 (Nov 26) at Example City, Stanton Buy here 7,300 (Dec 1) Sell here 6,900 (Nov 28)")
        self.assertEqual(cards[1], RMC + " Buy at 123,456 (Dec 2) at " + PL40 + ", Pyro Buy here 123,456 (Dec 2)", "one side, and at_here's buy")
        self.assertEqual(cards[2], "Example Commodity With No Price", "a card with no source is its name alone")
        self.assertEqual(cards[3], "Quantanium -500 a SCU Buy at 88,600 (Dec 1) at Example Refinery Station, Pyro "
                                   "Sell at 88,100 (Nov 30) at Example Station, Stanton", "no estimate")
        self.assertEqual(self.text(".gcard .ofact > dt"), ["Buy at", "Sell at", "Buy here", "Sell here", "Buy at", "Buy here", "Buy at", "Sell at"])

    def test_half_cards_exactly_from_four_goods(self):
        for n in (1, 3, 4, 6):
            with self.subTest(n=n):
                m = copy.deepcopy(self.sc["g1"])
                m["goods"] = m["goods"][:n]
                self.show(m)
                self.no_errors()
                self.assertEqual(self.page.js("document.querySelectorAll('#view-host .gcard.ore--half').length"), n if n >= 4 else 0)
                self.assertEqual(self.page.js("document.querySelectorAll('#view-host .gcards--half').length"), 1 if n >= 4 else 0)
                self.assertEqual(len(self.text(".gcard")), n)

    def test_the_margin_is_muted_by_its_value(self):
        colors = {}
        for v, muted in ((-500, True), (-1, True), (0, False), (2300, False), (None, False)):
            with self.subTest(v=v):
                m = copy.deepcopy(self.sc["g2"])
                m["goods"][0]["margin"] = {"text": "+2,300 a SCU", "value": v}
                self.show(m)
                self.no_errors()
                self.assertEqual(self.text(".gcard:first-child .gc__m"), ["+2,300 a SCU"], "the text unchanged")
                q = "document.querySelector('#view-host .gcard .gc__m')"
                self.assertEqual(self.page.js(q + ".classList.contains('gc__m--neg')"), muted)
                colors.setdefault(muted, set()).add(self.page.js("getComputedStyle(%s).color" % q))
        self.assertEqual([len(colors[True]), len(colors[False])], [1, 1])
        self.assertNotEqual(colors[True], colors[False], "the muted look differs from the plain one")

    def test_here_stands_exactly_on_an_entry_whose_here_is_true(self):
        self.show(self.sc["g1"])
        marks = self.page.js("Array.from(document.querySelectorAll('#view-host .gc__here')).map((n) => [n.closest('.gcard').querySelector('.ore__name').textContent, "
                             "n.closest('.ofact').querySelector('dt').textContent, n.innerText])")
        self.assertEqual(marks, [["Titanium", "Buy at", "HERE"], ["Quartz", "Buy at", "HERE"]])
        m = copy.deepcopy(self.sc["g1"])
        m["goods"][1]["sell"]["here"] = True
        m["goods"][0]["buy"]["here"] = "yes"         # only true is true
        self.show(m)
        self.assertEqual(self.page.js("Array.from(document.querySelectorAll('#view-host .gc__here')).map((n) => n.closest('.gcard').querySelector('.ore__name').textContent)"),
                         ["Laranite", "Quartz"])

    def test_the_estimate_is_the_model_s(self):
        for sid in ("g1", "g2", "g3", "h6-usual"):
            with self.subTest(sid):
                self.show(self.sc[sid])
                ests = self.text(".gc__est, .gtr__est")
                self.assertTrue(ests and all(x.startswith("est.") for x in ests), ests)
                starts = self.page.js("(() => { const w = document.createTreeWalker(document.getElementById('view-host'), NodeFilter.SHOW_TEXT), s = [];"
                                      " while (w.nextNode()) if (/^\\s*est\\./.test(w.currentNode.textContent)) s.push(w.currentNode.parentElement.className); return s; })()")
                self.assertTrue(starts and all(c in ("gc__est", "gtr__est") for c in starts), starts)
        self.assertEqual(len(EST40), 40)
        self.show(self.sc["g1"])
        self.assertIn(EST40, self.text(".gc__est"))
        self.show(self.sc["g2-noship"])
        self.assertEqual(self.text(".gc__est"), [], "no estimate without a ship")

    def test_goods_line_as_sent_and_never_made(self):
        m = copy.deepcopy(self.sc["g5-picks"])
        m["goods_line"] = "Your picks"
        self.show(m, pk=picks("picks", can_switch=False))
        self.assertEqual(self.text(".gcards .ores__from"), ["Your picks"])
        m["goods_line"] = None
        self.show(m, pk=picks("picks", can_switch=False, text="Picked 4:11 PM"))
        self.no_errors()
        self.assertEqual(self.text(".gcards .ores__from"), [])
        self.assertNotIn("Picked 4:11 PM", self.page.js("document.getElementById('view-host').innerText"))
        self.assertNotIn("4:11", self.page.js("document.getElementById('view-host').innerText"))

    # --- buy here and the trades
    def test_buy_here(self):
        self.show(self.sc["g3"])
        self.no_errors()
        self.assertEqual(self.text(".cg-bh .sr__from"), ["Sold here, pays more elsewhere " + FROM + " Goods table"])  # CG2 part B2: buy-here's way to the goods table (the scene's picks carry a goods catalog)
        self.assertEqual(self.text(".bhr--head > *"), ["What", "Buy here", "Sell at", "Margin"])
        rows = self.text(".bhr:not(.bhr--head)")
        self.assertEqual(len(rows), 8)
        self.assertEqual(rows[0], "Titanium est. +147,200 for 64 SCU 7,100 (Dec 2) 9,400 (Nov 26) at Example City, Stanton +2,300 a SCU")
        self.assertEqual(self.text(".cg-bh .fams__more"), ["+3 more"], "the model's more")
        self.assertEqual(self.text(".cg-bh .gc__here"), [], "no here mark in buy-here")

    def test_the_trades(self):
        self.show(self.sc["g4"])
        self.no_errors()
        self.assertEqual(self.text(".cg-trades .hblk__h"), ["Trades this session as logged"])
        rows = self.text(".trow2")
        self.assertEqual(rows[0], "Sold %s 8 as logged 123,456,789 %s 12:41 PM" % (RMC, PL40))
        self.assertEqual(rows[1], "Bought Titanium 64 SCU 454,400 Example Mining Outpost 4:12 PM")
        self.assertEqual(rows[5], "Bought Quartz 64 SCU 97,280 2:05 PM", "no place: nothing in its slot")
        self.assertEqual(self.text(".cg-trades .fams__more"), ["+2 more"])
        self.assertEqual(self.text(".tsum__i"), ["Spent 1,428,480", "Earned 124,558,229", "Net +123,129,749"])
        self.assertEqual(self.text(".cg-open .cln"), ["Titanium: Bought 4:12 PM, no sale logged since"])
        m = copy.deepcopy(self.sc["g4"])
        m["trades"]["rows"][1].update(scu=None, logged=None)
        m["trades"]["spent"] = None
        self.show(m)
        self.assertEqual(self.text(".trow2")[1], "Bought Titanium 454,400 Example Mining Outpost 4:12 PM", "no quantity: nothing")
        self.assertEqual(self.text(".tsum__i"), ["Earned 124,558,229", "Net +123,129,749"], "a sum only when sent")
        self.show(self.sc["g4-nosum"])
        self.assertEqual(self.text(".tsum"), [], "no sums line when all three are null")
        self.show(self.sc["g7"])
        self.no_errors()
        self.assertEqual(self.text(".cg-open .cln"), [LAST], "last_session's text alone")
        self.assertEqual(self.text(".trow2"), [])

    def test_the_switch(self):
        for sid, showing, label, body in (("g5-picks", "picks", "Show the plan", {"group": "goods", "show": "plan"}),
                                          ("g5-plan", "plan", "Show my picks", {"group": "goods", "show": "picks"})):
            with self.subTest(sid):
                self.page.js("window.__sent = []")
                self.show(self.sc[sid], pk=picks(showing))
                self.no_errors()
                self.assertEqual(self.text(".swl"), [label])
                before = self.page.js(C.TEXT)
                self.page.js("window.__trk.reqs = []")
                self.page.js("document.querySelector('#view-host .swl').click()")
                time.sleep(0.6)
                self.assertEqual(self.page.js("window.__sent"), [body], "exactly its body, once")
                self.assertEqual(self.page.js(C.TEXT), before, "nothing new is drawn until the next message")
                self.assertEqual(self.page.js("window.__trk.reqs"), [], "no other request")
                time.sleep(2.7)                 # change() holds the controls CHANGE_HOLD_MS (2.5 s) for the message that shows it
        for pk in (picks("picks", can_switch=False), picks("plan", can_switch=False), None):
            with self.subTest(pk=pk and pk["goods"]["showing"]):
                self.show(self.sc["g5-picks"], pk=pk)
                self.assertEqual(self.text(".swl"), [], "drawn exactly when can_switch")

    def test_the_empty_block_is_the_user_s(self):
        self.show(self.sc["g6"])
        self.no_errors()
        self.assertEqual(self.text(".empty"), ["No haul or trade under way Stops come from contracts and trades from the log; the log cannot see the cargo grid."])
        self.show(self.sc["g7"])
        self.assertEqual(len(self.text(".empty")), 1, "the empty block stands with the last session's line")
        self.show(self.sc["g1"])
        self.assertEqual(self.text(".empty"), [], "no empty block under the cards")

    # --- Travel and Selling
    def test_travel_s_prices_there(self):
        self.show(self.sc["v1"], view="travel")
        self.no_errors()
        self.assertEqual(self.text(".cg-there .hblk__h"), ["Your stops there Example Station", "What terminals there buy and sell each dated"])
        self.assertEqual(self.text(".cg-there .hblk:last-child .hlist > li"), [x["text"] for x in GOODS_THERE])
        m = copy.deepcopy(self.sc["v1"])
        m["stops_there"] = []
        self.show(m, view="travel")
        self.assertEqual(self.text(".cg-there .hblk__h"), ["What terminals there buy and sell each dated"])
        m["goods_there"] = []
        self.show(m, view="travel")
        self.assertEqual(self.text(".cg-there"), [])

    def test_selling_s_goods(self):
        self.show(self.sc["v3"], view="selling")
        self.no_errors()
        tabs = self.text(".selltab .sr__from")
        self.assertEqual(tabs, ["Your goods", "This terminal pays most for"], "Your goods above the place's rows")
        self.assertEqual(self.text(".cg-goods .sr__why"), ["Bought", "Picked", "Picked", "Picked"])
        self.assertEqual(self.page.js("Array.from(document.querySelectorAll('#view-host .cg-goods .sr__why')).map((n) => n.innerText)"),
                         ["BOUGHT", "PICKED", "PICKED", "PICKED"])
        self.assertEqual(self.text(".cg-goods .sr:not(.sr--head)")[0], "Titanium Bought 9,400 (Nov 26) best 9,600 (Nov 25) at " + PL40)
        self.show(self.sc["v4"], view="selling")
        self.no_errors()
        self.assertEqual(self.text(".cg-goods .sr__why"), ["Bought", "Picked"], "no tag for another word")
        self.assertEqual(self.page.js("Array.from(document.querySelectorAll('#view-host .blk')).map((n) => n.dataset.key)")[:2], ["head", "goods"])

    # --- the frames
    def frames(self, ids, check):
        caps = os.environ.get("CG2_CAPTURES")
        rows = []
        try:
            for sid in ids:
                m, view, pk = self.sc[sid], VIEW_OF.get(sid, "cargo"), PICKS.get(sid)
                regions = BARE if sid in BARE_IDS else C.REGION
                for k, (frame, *_) in enumerate(C.FRAMES):
                    for bar in (False, True):
                        want = regions[frame][1] - (C.BAR if bar else 0)
                        self.show(m, view=view, bar=bar, pk=pk)
                        got = C.region(self.page, frame, want)
                        self.show(m, view=view, bar=bar, pk=pk)
                        time.sleep(0.2)
                        f = self.page.js(MEASURE)
                        i = 2 * k + bar
                        what = "%s %s%s" % (sid, frame, " bar" if bar else "")
                        rows.append("%-10s %-6s %-4s cd %d bh %d tr %d th %d sr %d st %d rec %d nt %d ctl %s more %s over %s past %d"
                                    % (sid, frame, "bar" if bar else "", f["cd"], f["bh"], f["tr"], f["th"], f["sr"], f["st"], f["rec"], f["nt"],
                                       f["ctl"], f["more"], f["scrolls"] or f["over"], len(f["past"])))
                        if caps:
                            Path(caps).mkdir(parents=True, exist_ok=True)
                            self.page.screenshot(str(Path(caps) / ("%s_%s%s.png" % (sid, frame, "_bar" if bar else ""))))
                        with self.subTest(what):
                            self.assertEqual(got, [regions[frame][0], want], what)
                            self.no_errors()
                            self.assertEqual(self.page.js(T.SMALL_TYPE), [], what)
                            self.assertEqual(f["past"], [], what)
                            self.assertEqual(f["cutFigs"], [], what + ": no figure, day or 'here' cut")
                            self.assertFalse(f["scrolls"] or f["over"], what)
                            for word in ("aboard", "loaded"):
                                self.assertNotIn(word, f["words"], what)
                            for key, want_n in DESIGN[sid].items():
                                self.assertGreaterEqual(f[key], want_n[i], "%s: the design's %s" % (what, key))
                            self.assertEqual(f["toned"], [m["manifest"]["grid"]["sub"]] if sid == "h6" else [], what + ": toned")
                            check(sid, m, f, i, what)
        finally:
            out = os.environ.get("CG2_MEASURED")
            if out:
                with open(out, "a", encoding="utf-8") as fh:
                    fh.write("\n".join(rows) + "\n")

    def test_the_cargo_trade_frames(self):
        def check(sid, m, f, i, what):
            if sid.startswith("h6"):
                self.assertTrue(f["now"], what + ": the stop under way in sight")
                if f["trade"]:
                    self.assertTrue(f["ctl"], what + ": the trade blocks give way before the controls")
        self.frames(("g1", "g2", "g3", "g4", "g1-bare", "g2-bare", "g3-bare", "g4-bare", "g2-noship", "g4-nosum", "g5-plan", "g5-picks",
                     "g6", "g7", "h6", "h6-usual"), check)

    def test_the_travel_and_selling_frames(self):
        self.frames(("v1", "v2", "v3", "v4"), lambda *a: None)


# the drawn text of main's page (BASE) for the old models in P-off, pinned from main's own page
# (`CG2_PIN=<file>` writes it there from the second page, which runs main's app.js and style.css)
MAIN_TEXT = json.loads(r'''
{
"cargo": [
"CARGO Hauling · Haul 24 SCU of Quartz to two stops",
"THIS STOP 8 SCU off Quartz, at Example City STILL TO DELIVER 24 SCU IN ALL24 SCU DRAKE GOLEM OX GRID 64 SCU room to spare",
"FROM Covalex Shipping HAULING 18,250 aUEC Haul 24 SCU of Quartz to two stops 01 Deliver 8 SCU of Quartz to Example City 02 Deliver 16 SCU of Quartz to Example Station OBJECTIVE 1 OF 2 STOPS BY PLACE Pickup: ? Example City Quartz DROP OFF 0/8 SCU Example Station Quartz DROP OFF 0/16 SCU FROM THE GAME'S RECORDS Planetary · Small · boxes up to 4 SCU · 2 drops · partial pay from 26% Quartz 24 SCU TRADE Bought 64 SCU of Titanium for 454,400 aUEC at Example Mining Outpost EARNED THIS SESSION +46,250 aUEC",
"PILOT SEAT · LANDING AND LOADING Toggle A up / down OPEN UP THE SHIP · SEAL THE SHIP Gear lever up / down LANDING GEAR UP · DOWN Right Module switch VTOL ON · OFF · SPACEBRAKE ALT key REQUEST LANDING AP key AUTOLAND NAV key CYCLE MASTER MODE SPD key ENGAGE QUANTUM DRIVE HDG key MAP"
],
"cargo-empty": [
"CARGO Hauling · Haul 24 SCU of Quartz to two stops",
"THIS STOP 8 SCU off Quartz, at Example City STILL TO DELIVER 24 SCU IN ALL24 SCU DRAKE GOLEM OX GRID 64 SCU room to spare",
"FROM Covalex Shipping HAULING 18,250 aUEC Haul 24 SCU of Quartz to two stops 01 Deliver 8 SCU of Quartz to Example City 02 Deliver 16 SCU of Quartz to Example Station OBJECTIVE 1 OF 2 STOPS BY PLACE Pickup: ? Example City Quartz DROP OFF 0/8 SCU Example Station Quartz DROP OFF 0/16 SCU FROM THE GAME'S RECORDS Planetary · Small · boxes up to 4 SCU · 2 drops · partial pay from 26% Quartz 24 SCU TRADE Bought 64 SCU of Titanium for 454,400 aUEC at Example Mining Outpost EARNED THIS SESSION +46,250 aUEC",
"PILOT SEAT · LANDING AND LOADING Toggle A up / down OPEN UP THE SHIP · SEAL THE SHIP Gear lever up / down LANDING GEAR UP · DOWN Right Module switch VTOL ON · OFF · SPACEBRAKE ALT key REQUEST LANDING AP key AUTOLAND NAV key CYCLE MASTER MODE SPD key ENGAGE QUANTUM DRIVE HDG key MAP"
],
"travel": [
"HEADING TO Example Station Example Moon · Stanton",
"RUN C, LEG 2 OF 3 Example City Pick up the Titanium Example Station · 18 Gm Drop off the Titanium Example Outpost Delta · 22 Gm Sell the rest ON ARRIVAL Land at the pad ATC assigns Hand over the Titanium at the cargo deck Sell the Quartz at the trade terminal Refuel and restock Check the refinery order Take off for Example Outpost Delta",
"YOUR STOPS THERE EXAMPLE STATION 2 drop-offs here: 20 SCU 1 pickup here: Data Probe",
"PILOT SEAT · LANDING AND LOADING Toggle A up / down OPEN UP THE SHIP · SEAL THE SHIP Gear lever up / down LANDING GEAR UP · DOWN Right Module switch VTOL ON · OFF · SPACEBRAKE ALT key REQUEST LANDING AP key AUTOLAND NAV key CYCLE MASTER MODE SPD key ENGAGE QUANTUM DRIVE HDG key MAP"
],
"selling": [
"SELLING Example City · trade terminal",
"THIS TERMINAL PAYS MOST FOR WHAT HERE BEST ELSEWHERE Hephaestanite 1,750,000 (Nov 26) best 1,800,000 (Nov 26) at Example Refinery Station Titanium 9,400 (Nov 26) best 9,600 (Nov 25) at Example Deep Space Mining Outpost Seven A Gold 28,000 (Nov 26) best 28,400 (Nov 26) at Example Station Beryl 4,100 (Nov 26) best 4,300 (Nov 24) at Example Trade Hub"
]
}
''')


def git_blob(path):
    """The file `path` (from the repo root) at BASE, or None when no git or no such commit is at hand."""
    try:
        r = subprocess.run(["git", "show", "%s:%s" % (BASE, path)], cwd=str(Path(__file__).resolve().parent), capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 and r.stdout else None


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class OldAndNewMeetInTheBrowser(C.OldAndNewMeetInTheBrowser):
    """Against an older service (no `goods`, `goods_from`, `goods_line`, `buy_here`, `trades`, `goods_there`,
    Selling's `goods`), and with Cargo's keys sent empty, Cargo, Travel and Selling draw exactly as main's page
    draws them (main's app.js and style.css at BASE, read from git and served to a second page through the
    Fetch domain), and their text is main's pinned literal."""

    @classmethod
    def setUpClass(cls):
        cls.old_js, cls.old_css = git_blob("dashboard/web/app.js"), git_blob("dashboard/web/style.css")
        if not cls.old_js or not cls.old_css:
            raise unittest.SkipTest("no git with commit %s at hand: main's page cannot be read" % BASE)
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        cargo, travel, selling = base_models(holder)
        h1 = C.screens(cargo)["h1"]
        h1["trade"] = {"bought": "Bought 64 SCU of Titanium for 454,400 aUEC at Example Mining Outpost", "sell": None}
        h1["earned"] = {"big": "+46,250", "unit": "aUEC"}
        empty = copy.deepcopy(h1)
        empty.update(goods=[], goods_from=None, goods_line=None, buy_here=None, trades=None)
        for k in CG1B:
            h1.pop(k, None)
        sc = other_screens(travel, selling)
        v2, v3 = sc["v2"], sc["v3"]
        v2.pop("goods_there")
        v3.pop("goods")
        cls.models = {"cargo": h1, "cargo-empty": empty, "travel": v2, "selling": v3}
        cls.scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z")
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.new = cls.edge.new_page(cls.scene.url, before=(T.GUARD, T.TRK_FEED))
        cls.addClassCleanup(cls.new.close)
        cls.old = cls.edge.new_page("about:blank", before=(T.GUARD, T.TRK_FEED))
        cls.addClassCleanup(cls.old.close)
        cls.serve_main(cls.old, cls.scene.url)
        for p in (cls.new, cls.old):
            if not p.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
                raise AssertionError("the page drew nothing")

    def drawing(self, p, key, frame):
        p.call("Page.bringToFront")             # a page behind the other one is not painted
        C.region(p, frame, C.REGION[frame][1])
        view = key.split("-")[0]
        p.js("window.__trk.show(%s, %s, null)" % (json.dumps(view), json.dumps(self.models[key])))
        self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--%s'" % view, 10))
        time.sleep(0.4)
        return p.js(C.DRAWING), p.js(C.TEXT)

    def test_old_models_draw_as_main(self):
        texts = {}
        for key in ("cargo", "cargo-empty", "travel", "selling"):
            for frame in ("P-on", "P-off", "L-off"):
                with self.subTest(key, frame=frame):
                    new, new_text = self.drawing(self.new, key, frame)
                    old, old_text = self.drawing(self.old, key, frame)
                    self.assertTrue(len(old) > 20, "main drew the view")
                    self.assertEqual(new, old)
                    if frame == "P-off":
                        texts[key] = old_text
                        if MAIN_TEXT is not None:
                            self.assertEqual(new_text, MAIN_TEXT[key], "the literal pinned from main's page")
        if os.environ.get("CG2_PIN"):
            Path(os.environ["CG2_PIN"]).write_text(json.dumps(texts, indent=1, ensure_ascii=False), encoding="utf-8")
        self.assertIsNotNone(MAIN_TEXT, "the literal is pinned")


if __name__ == "__main__":
    unittest.main()
