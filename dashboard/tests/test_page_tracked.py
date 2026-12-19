"""Stage B5 of plan T1009 (design T1012, D3): the contract the game tracks, as a card on Now, Combat and Cargo, drawn
from the payload's `tracked` (STATE.md, "`now`").

- `OwnIsTodays`: without `tracked`, and with it null, the three views draw what they drew before the stage: the node
  `.now__contract` of Now, the whole host of Combat (in a ship, on foot) and Cargo, with and without a contract of the
  log's, hashed on the page before the stage and pinned;
- `States`: the design's states, each text, the tag, and which lines are there;
- `Pay`: the log card's own pay node, on Now alone and only for the same contract;
- `NewTag`: "New" beside an objective whose text changed with the revision, for CON_NEW_MS of app.js, and when not;
- `Stale`: the card at .45 and the words; `TextIsPlainText`: the game's texts are text, in no attribute but `title`;
- `Frames`: every state in the four frames (portrait and landscape, the terminal's region off and on): nothing under
  18 px, nothing past its box, no text cut but the ones the model cut, no scrolling; the card always stands on Now, in
  portrait and where the log has no contract, and elsewhere goes only when it would not fit with every block above 2
  gone. With `B5_CAPTURES` naming a folder each is captured there as the design names its
  own (`con-main_P-off.png`, `con-long-combat_L-on.png`).

Every value is invented. One service on run_a.log and one page for the file; skips without Edge.

Run: `python -m unittest discover -s dashboard/tests -p "test_page_tracked.py"`.
"""
import copy
import hashlib
import json
import os
import re
import time
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_browser as T
import test_page_cargo as TPC

APP_JS = Path(__file__).resolve().parent.parent / "web" / "app.js"

# ------------------------------------------------------------------ what the page is sent
GIVER40 = "Invented Giver With A Very Long Company…"
TITLE60 = "Invented Long Contract Title For Testing The Two Line Clamp…"
OBJ120 = ("Deliver 3/5 boxes of Invented Commodity to Invented Place Delta and hand them to the quartermaster at the far terminal…")
OBJ120 = OBJ120[:-1] + "x" * (120 - len(OBJ120)) + "…"
ALSO = "The log's newest contract: Example Bounty Contract"
MAIN = {"wait": False, "stale": False, "revision": 3, "giver": "Invented Giver", "title": "Invented Supply Run",
        "objective": "Deliver 3/5 boxes to Invented Place", "progress": "2 of 5 done", "left": "14:32 left", "out": False,
        "same": True, "also": None}


def tr(**over):
    assert set(over) <= set(MAIN), over
    return dict(MAIN, **over)


STATES = {
    "main": tr(),
    "long": tr(title=TITLE60, giver=GIVER40, objective=OBJ120, progress="99 of 99 done", left="2:14:32 left"),
    "wait": tr(wait=True, giver=None, title=None, objective=None, progress=None, left=None, same=False),
    "noobj": tr(objective=None),
    "out": tr(left=None, out=True),
    "nolim": tr(left=None, giver=None),
    "nocount": tr(progress=None),
    "newobj": tr(revision=4, objective="Return to Invented Station", progress="3 of 5 done", left="11:05 left"),
    "differ": tr(same=False, also=ALSO),
    "stale": tr(stale=True),
}
CONTROLS = {"mode": "combat", "title": "Example controls",
            "items": [{"where": "Control %d" % i, "what": "What control %d does" % i, "status": None} for i in range(8)]}


def log_contract(pay="est. 15,000 aUEC", kind="Hauling", text="Deliver 5 boxes to Invented Place"):
    """The log's contract as the service sends it: with the tracker's keys when `pay`, else the older `reward`."""
    c = T.sent_contract(text, kind)
    c.update(title="Invented Supply Run", giver="Invented Giver")
    if pay:
        c.update(payout={"pay": pay}, line="Contract 1 of 2", time={"text": "Accepted 2:04 PM"})
    return c


def now_view(contract=None, crowded=False):
    m = {"view": "now", "next": None, "steps": [], "location": {"name": "Invented Station", "short": "Invented Station", "body": "Example Moon"},
         "timer": None, "here": None, "materials": None, "contract": contract, "notes": [], "picked": None, "crafts": None, "health": None}
    if crowded:
        m.update(health="Severe injury: left arm, tier 2", notes=["An invented note %d, in words enough for a line of its own" % i for i in range(5)],
                 picked={"ores": "Laranite 600+, Titanium", "place": "Place: Lyria (picked 4:04 PM)", "asof": "4:12 PM"},
                 here={"place": "Invented Station", "from": "log", "lines": ["Rocks here: Iron, Quartz", "Refinery: Laranite +3% (Oct 24)",
                                                                             "Buys Titanium at 9,400 (Nov 26)"], "parts": None})
    return m


def combat_view(contract=None, crowded=False):
    m = T.grow_combat(8) if crowded else T.sent_combat("Destroy the made-up target")
    m["contract"] = contract
    return m


def foot_view(contract=None, crowded=False):
    m = T.sent_foot("Clear the made-up outpost")
    m["contract"] = contract
    if crowded:
        m["law"] = T.grow_combat(0)["law"]
    return m


def cargo_view(contract=None, crowded=False):
    m = T.sent_cargo("Haul the made-up cargo to the made-up station")
    m["contract"] = contract
    if contract:
        m.update(next=None, manifest=copy.deepcopy(TPC.H2M if crowded else TPC.H1M), brief=copy.deepcopy(TPC.BR1), pickup=copy.deepcopy(TPC.PICKUP))
    if crowded:
        m.update(controls=dict(CONTROLS, mode="cargo"), earned={"big": "123,456", "unit": "aUEC"},
                 trade={"bought": "Bought the made-up lots at the made-up terminal", "sell": "Sell them at the other made-up terminal"})
    return m


VIEWS = {"now": ("now", now_view), "combat": ("combat", combat_view), "foot": ("combat", foot_view), "cargo": ("cargo", cargo_view)}
KINDS = {"now": "Hauling", "combat": "Bounty", "foot": "Mercenary", "cargo": "Hauling"}


def scene(where, tracked=None, contract=True, crowded=False, **over):
    """(view, model): `where` one of VIEWS, with the log's contract or without it, and `tracked` as its key."""
    view, make = VIEWS[where]
    m = make(log_contract(kind=KINDS[where]) if contract else None, crowded)
    m["tracked"] = copy.deepcopy(tracked)
    m.update(over)
    return view, m


# ------------------------------------------------------------------ the page
# `__con.show(view, model)`: the view drawn from `model` as if it came by itself, with no timer of the log's
FEED = r"""
(() => {
  window.__con = { show: async (view, model) => {
    const g = window.__trk;
    g.edit = (p) => {
      if (p.board) {
        p.board.view = Object.assign({}, p.board.view, { name: view, picked: false, auto: view });
        p.board.model = JSON.parse(JSON.stringify(model));
        p.board.timers = [];
        if (window.__con.bare) { p.board.picks = null; p.board.plan = null; }
      }
      return p;
    };
    if (g.last && g.fn) g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) });
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  } };
})();
"""
# the tracked card as drawn: each line's text, its title, its color, and the order of the lines
READ = r"""
(() => {
  const card = document.querySelector("#view-host .contract--tracked");
  if (!card) return null;
  const drawn = (n) => !!n && n.getClientRects().length > 0 && !n.closest(".is-cut");
  const color = (n) => { const i = document.createElement("i"); i.style.color = n; card.appendChild(i); const c = getComputedStyle(i).color; i.remove(); return c; };
  const one = (sel) => {
    const n = card.querySelector(sel);
    if (!n) return null;
    const line = parseFloat(getComputedStyle(n).lineHeight);
    return { text: n.textContent, title: n.title, color: getComputedStyle(n).color, drawn: drawn(n),
             lines: Math.round(n.getBoundingClientRect().height / line), cut: n.dataset.cutText !== undefined || n.scrollHeight > n.clientHeight + line / 2 || n.scrollWidth > n.clientWidth + 1 };
  };
  const blk = card.closest(".blk");
  return { block: blk.dataset.key, cut: blk.dataset.cut, after: blk.previousElementSibling ? blk.previousElementSibling.dataset.key : null,
           lines: Array.from(card.children).map((n) => n.className.split(" ")[0]),
           head: Array.from(card.querySelector(".contract__head").children).map((n) => n.className.split(" ")[0]),
           giver: one(".contract__giver b"), from: one(".contract__from"), tag: one(".contract__tag"), title: one(".contract__title"), obj: one(".obj__t"), isnew: one(".obj__new"),
           count: Array.from(card.querySelectorAll(".contract__count > span")).map((n) => n.textContent),
           left: one(".contract__left"), stop: card.querySelectorAll(".contract__left--out .i use[href='#i-stop']").length, also: one(".contract__also"),
           pay: (card.querySelector(".contract__pay, .contract__reward") || {}).outerHTML || null,
           stale: one(".stale-key"), warn: card.querySelectorAll(".stale-key .i use[href='#i-warn']").length,
           opacity: Array.from(card.children).map((n) => [n.className.split(" ")[0], getComputedStyle(n).opacity]),
           accent: color("var(--c-accent)"), third: color("var(--c-text-3)"), bad: color("var(--c-bad)") };
})()
"""
# the view in a frame: the region, faults, the texts cut, and what of the fit's order is drawn
MEASURE = r"""
(() => {
  const v = document.getElementById("view"), host = document.getElementById("view-host");
  const drawn = (n) => !!n && n.getClientRects().length > 0 && !n.closest(".is-cut");
  const vr = v.getBoundingClientRect(), cs = getComputedStyle(v);
  const right = vr.right - parseFloat(cs.paddingRight), left = vr.left + parseFloat(cs.paddingLeft);
  const past = [], small = [], cut = [];
  const name = (el) => (typeof el.className === "string" ? el.className : el.tagName) + ": " + el.textContent.trim().slice(0, 30);
  const card = host.querySelector(".contract--tracked"), cr = card && drawn(card) ? card.getBoundingClientRect() : null;
  for (const el of host.querySelectorAll("*")) {
    if (el.closest("svg") || !drawn(el)) continue;
    const own = Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim());
    if (own && parseFloat(getComputedStyle(el).fontSize) < 17.99) small.push(name(el));
    const b = el.getBoundingClientRect();
    if (b.width && (b.right > right + 0.5 || b.left < left - 0.5 || b.bottom > vr.bottom + 0.5)) past.push(name(el));
    if (cr && card.contains(el) && el !== card) {
      if (b.right > cr.right + 0.5 || b.left < cr.left - 0.5 || b.bottom > cr.bottom + 0.5 || b.top < cr.top - 0.5) past.push("card " + name(el));
      const s = getComputedStyle(el);
      if (own && (el.scrollWidth > el.clientWidth + 1 && s.overflowX !== "visible" || el.scrollHeight > el.clientHeight + parseFloat(s.lineHeight) / 2 && s.overflowY !== "visible")) cut.push(name(el));
    }
  }
  const blk = card && card.closest(".blk");
  const high = Array.from(host.querySelectorAll("[data-cut]")).filter((n) => +n.dataset.cut > 2);
  const scrolls = () => v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1;
  const out = { region: [Math.round(vr.width), Math.round(vr.height)], past: past, small: small, cut: cut, scrolls: scrolls(),
                tracked: blk ? drawn(blk) : null, room: Math.round(vr.bottom - parseFloat(cs.paddingBottom) - Math.max(...Array.from(host.children).filter(drawn).map((n) => n.getBoundingClientRect().bottom))),
                high: high.filter(drawn).map(name), gone: high.filter((n) => !drawn(n)).length, must: null };
  if (blk && !out.tracked) {           // it gave way: would it have stood with everything above 2 gone?
    const was = high.filter((n) => !n.classList.contains("is-cut"));
    for (const n of was) n.classList.add("is-cut");
    blk.classList.remove("is-cut");
    out.must = scrolls();
    blk.classList.add("is-cut");
    for (const n of was) n.classList.remove("is-cut");
  }
  return out;
})()
"""
FRAMES = (("P-off", 1080, 1920, "off"), ("P-on", 1080, 1920, "on"), ("L-off", 1920, 1080, "off"), ("L-on", 1920, 1080, "on"))
REGIONS = {"P-off": 1366, "P-on": 886, "L-off": 811, "L-on": 811}      # the design's view regions, its band drawn
_shared = {}


def shared_page():
    """One service, browser and page for the file's classes."""
    if "page" not in _shared:
        sc = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z")
        unittest.addModuleCleanup(sc.stop)
        sc.start()
        edge = T.Edge(T.find_edge())
        unittest.addModuleCleanup(edge.close)
        page = edge.new_page(sc.url, before=(T.GUARD, T.TRK_FEED, FEED))
        unittest.addModuleCleanup(page.close)
        unittest.addModuleCleanup(_shared.clear)
        page.call("Page.bringToFront")
        if not page.wait(OnThePage.READY, 20):
            raise AssertionError("the page drew nothing")
        _shared["page"] = page
    return _shared["page"]


class OnThePage:
    READY = "document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk && !!window.__trk.last && !!window.__con"

    @classmethod
    def setUpClass(cls):
        cls.page = shared_page()

    def setUp(self):
        self.page.call("Page.reload")                # a fresh page: what was drawn last is forgotten
        self.assertTrue(self.page.wait(self.READY, 20), "the page drew nothing")
        self.frame("P-off")
        self.js("window.__trk.errs = []")

    def tearDown(self):
        self.assertEqual(self.js("window.__trk.errs"), [], "no error on the page")
        self.assertEqual(self.js("window.__guard.markup"), [], "no markup from text")

    def js(self, s):
        return self.page.js(s)

    def frame(self, name):
        _, w, h, term = next(f for f in FRAMES if f[0] == name)
        self.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        self.page.size(w, h)

    def show(self, view, m, settle=0.3):
        self.js("window.__con.show(%s, %s)" % (json.dumps(view), json.dumps(m)))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className.split(' ').includes('v--%s')" % view, 10), view)
        if settle:
            time.sleep(settle)

    def card(self, where, state, **kw):
        """The tracked card of `state` on `where`, as read."""
        self.show(*scene(where, STATES[state] if isinstance(state, str) else state, **kw))
        got = self.js(READ)
        self.assertIsNotNone(got, "the tracked card on %s" % where)
        return got


in_browser = unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")


# ------------------------------------------------------------------ today's page
# (view, contract of the log, frame): the SHA-256 of the part's outerHTML on the page before the stage. Never changed.
PINNED = {
    ("now", True, "P-off"): "e6589ca871133ac0c0d7cafec4fcf7af389b396ce22853df50c7576971d3d387",
    ("now", True, "L-off"): "a26b70b6d8a532a0b175027e7e9604191653c4140eb4a9294cb12bd76655aa35",
    ("combat", True, "P-off"): "3bf8919851d1d25f7678d0377a0d49cb4c6d5f502f1a7ed42f82fea8ba877c45",
    ("combat", True, "L-off"): "1ed3c85db621de1801434314048df9b089506ea42ca73ca9e3a69ce9f3cfd08d",
    ("combat", False, "P-off"): "d10d4c20eba9fcf10904b4ef07c6d034719970ff845125f6e82e713020769d17",
    ("combat", False, "L-off"): "6288716947028c0fa685b317cc3ae19c74cac42668df29ee8ac97c484487977c",
    ("foot", True, "P-off"): "185f336d7b41175abe1ea28cb18963d60b71252f69a2bb52f4bc57f8e702767e",
    ("foot", True, "L-off"): "a451cd7169b3a0afed4c9cf5a816eb378b5f2ccf5a7fb46f09cb5c26a1e4e2a1",
    ("foot", False, "P-off"): "10ffd69d88dbeb70566bb1ea7e072e0f359a4d41fe4ed5f778da36b9adca8b7f",
    ("foot", False, "L-off"): "10ffd69d88dbeb70566bb1ea7e072e0f359a4d41fe4ed5f778da36b9adca8b7f",
    ("cargo", True, "P-off"): "b9ec67b125f7b4a51922a414c5fac8751ccb5ad0c5562b1b7405d2be7ec83ba9",
    ("cargo", True, "L-off"): "b0a66111910a32879ef1fcae935cc1e080ebf189f770c52ca482effd40200dbc",
    ("cargo", False, "P-off"): "636389d7c9fc8771f98d7f74ca8c6332a900eb53145a0786dbeaa35bfc16119a",
    ("cargo", False, "L-off"): "008333e2536a9a38d7ec2d7db895c2cdebf63ba1110a42c59deadfed414d90c4",
    ("now, nothing", False, "L-off"): "d25521e345f52ea610c06c95cc0c75f9f094e11c5722c9b640ecbdcb9542d4d5",
}


@in_browser
@browser_gate.real_browser
class OwnIsTodays(OnThePage, unittest.TestCase):

    def test_the_views_without_the_key_are_the_page_before_the_stage(self):
        got = {}
        for where in VIEWS:
            for with_log in (True, False):
                for frame in ("P-off", "L-off"):
                    self.frame(frame)
                    for key in ("absent", "null"):
                        view, m = scene(where, None, contract=with_log)
                        if key == "absent":
                            del m["tracked"]
                        self.show("idle", {"view": "idle", "title": "Nothing running", "facts": [], "notes": [], "lists": []}, 0)
                        self.show(view, m, 0.5)
                        sel = ".now__contract" if where == "now" else "#view-host"
                        html = self.js("(() => { const n = document.querySelector('%s'); return n ? n.outerHTML : null; })()" % sel)
                        got[(where, with_log, frame, key)] = hashlib.sha256(html.encode("utf-8")).hexdigest() if html is not None else None
        # Now with nothing at all, not even the picks and the plan of the service: "No plan loaded"
        self.js("window.__con.bare = true")
        for key in ("absent", "null"):
            view, m = scene("now", None, contract=False)
            if key == "absent":
                del m["tracked"]
            self.show("idle", {"view": "idle", "title": "Nothing running", "facts": [], "notes": [], "lists": []}, 0)
            self.show(view, m, 0.5)
            html = self.js("document.querySelector('#view-host > .empty').outerHTML")
            got[("now, nothing", False, "L-off", key)] = hashlib.sha256(html.encode("utf-8")).hexdigest()
        if os.environ.get("B5_PRINT_PINS"):
            for k, v in got.items():
                print(k, v)
        for (where, with_log, frame, key), digest in got.items():
            with self.subTest(where=where, log_contract=with_log, frame=frame, tracked=key):
                if where == "now" and not with_log:
                    self.assertIsNone(digest, "no contract, no block")
                else:
                    self.assertEqual(digest, PINNED[(where, with_log, frame)])


@in_browser
@browser_gate.real_browser
class States(OnThePage, unittest.TestCase):
    HEAD = ["contract__giver", "contract__tag"]
    LINES = ["contract__head", "contract__title", "objs", "contract__count"]

    def check(self, got, giver, title, obj, count, lines=None):
        self.assertEqual((got["from"]["text"], got["giver"]["text"], got["tag"]["text"]), ("From", giver, "Tracked in game"))
        self.assertEqual(got["tag"]["color"], got["accent"], "the tag in the accent")
        self.assertEqual((got["title"]["text"], got["obj"]["text"], got["count"]), (title, obj, count))
        self.assertEqual((got["giver"]["title"], got["title"]["title"], got["obj"]["title"]), (giver, title, obj), "each whole in its title")
        self.assertEqual(got["lines"], lines or self.LINES)
        self.assertIsNone(got["isnew"], "no New at a first draw")

    def test_main(self):
        for where, block, after in (("now", "con", "top"), ("combat", "tracked", "head"), ("foot", "tracked", "head"), ("cargo", "tracked", "head")):
            with self.subTest(where=where):
                got = self.card(where, "main")
                self.check(got, "Invented Giver", "Invented Supply Run", "Deliver 3/5 boxes to Invented Place", ["2 of 5 done", "14:32 left"])
                self.assertEqual((got["block"], got["after"], got["cut"]), (block, after, "3" if where == "now" else "1.8"))
                self.assertEqual(got["head"], self.HEAD + (["contract__pay"] if where == "now" else []))
                n = self.js("document.querySelectorAll('#view-host .contract:not(.contract--tracked)').length")
                self.assertEqual(n, 0 if where == "now" else 1, "Now's in the log card's place; the view's own card stays")

    def test_long(self):
        self.assertEqual((len(TITLE60), len(GIVER40), len(OBJ120)), (60, 40, 120))
        for where in ("now", "combat", "cargo"):
            with self.subTest(where=where):
                got = self.card(where, "long")
                self.check(got, GIVER40, TITLE60, OBJ120, ["99 of 99 done", "2:14:32 left"])
                self.assertLessEqual(got["title"]["lines"], 2)
                self.assertLessEqual(got["obj"]["lines"], 3)
                self.assertFalse(got["title"]["cut"] or got["obj"]["cut"] or got["giver"]["cut"], got)

    def test_wait(self):
        for where in ("now", "cargo"):
            got = self.card(where, "wait")
            self.check(got, "?", "?", "?", ["?"])
            self.assertEqual((got["pay"], got["left"]), (None, None), "no pay, no time")

    def test_noobj(self):
        got = self.card("now", "noobj")
        self.check(got, "Invented Giver", "Invented Supply Run", "No objective shown in the game", ["2 of 5 done", "14:32 left"])
        self.assertEqual(got["obj"]["color"], got["third"])

    def test_out(self):
        got = self.card("now", "out")
        self.check(got, "Invented Giver", "Invented Supply Run", "Deliver 3/5 boxes to Invented Place", ["2 of 5 done", "Time is up"])
        self.assertEqual((got["left"]["color"], got["stop"]), (got["bad"], 1), "red, with the octagon")

    def test_nolim_and_no_count(self):
        got = self.card("now", "nolim")
        self.check(got, "No giver", "Invented Supply Run", "Deliver 3/5 boxes to Invented Place", ["2 of 5 done"])
        got = self.card("now", "nocount")
        self.check(got, "Invented Giver", "Invented Supply Run", "Deliver 3/5 boxes to Invented Place", ["14:32 left"])
        got = self.card("now", tr(progress=None, left=None, title=None))
        self.check(got, "Invented Giver", "?", "Deliver 3/5 boxes to Invented Place", [], ["contract__head", "contract__title", "objs"])

    def test_differ(self):
        got = self.card("now", "differ")
        self.assertEqual(got["lines"], self.LINES + ["contract__also"])
        self.assertEqual((got["also"]["text"], got["also"]["title"], got["also"]["color"], got["pay"]), (ALSO, ALSO, got["third"], None))
        for where in ("combat", "foot", "cargo"):
            self.assertIsNone(self.card(where, "differ")["also"], "the line is Now's alone")

    def test_nothing_tracked(self):
        for where, n in (("now", 1), ("combat", 1), ("cargo", 1)):
            self.card(where, "main")
            self.show(*scene(where, None))
            self.assertEqual(self.js("[document.querySelectorAll('.contract--tracked').length, document.querySelectorAll('#view-host .contract').length]"), [0, n])
        # with nothing else on Now, its empty state stands without a tracked contract and gives place to one
        self.js("window.__con.bare = true")
        for x, n in ((None, 1), (STATES["main"], 0)):
            self.show(*scene("now", x, contract=False))
            self.assertEqual(self.js("document.querySelectorAll('#view-host > .empty').length"), n)


@in_browser
@browser_gate.real_browser
class Pay(OnThePage, unittest.TestCase):

    def test_the_logs_own_pay_for_the_same_contract_on_now_alone(self):
        for pay in ("est. 15,000 aUEC", None):
            c = log_contract(pay)
            view, m = scene("now", None)
            m["contract"] = c
            self.show(view, m)
            want = self.js("document.querySelector('.now__contract .contract__pay, .now__contract .contract__reward').outerHTML")
            self.assertIn("contract__pay" if pay else "contract__reward", want)
            m["tracked"] = copy.deepcopy(STATES["main"])
            self.show(view, m)
            self.assertEqual(self.js(READ)["pay"], want, "node for node the log card's")
        self.assertIsNone(self.card("now", tr(same=False))["pay"], "another contract's pay is not shown")
        self.assertIsNone(self.card("now", "main", contract=False)["pay"], "no log contract")
        for where in ("combat", "foot", "cargo"):
            self.assertIsNone(self.card(where, "main")["pay"], where)


@in_browser
@browser_gate.real_browser
class NewTag(OnThePage, unittest.TestCase):
    MS = int(re.search(r"const CON_NEW_MS = (\d+);", APP_JS.read_text(encoding="utf-8")).group(1))

    def new(self, state, where="now"):
        got = self.card(where, state)
        return got["isnew"] and got["isnew"]["text"]

    def test_shown_for_a_new_objective_then_gone(self):
        self.assertEqual(self.MS, 15000, "the design's 15 s")
        self.assertIsNone(self.new("main"), "not at the first draw")
        self.assertIsNone(self.new(tr(progress="3 of 5 done", revision=4, left="14:31 left")), "not for the count or the time")
        self.assertIsNone(self.new(tr(objective="Another text", revision=4)), "not for a text with no new revision")
        t0 = time.monotonic()
        self.assertEqual(self.new(tr(revision=5, objective="Return to Invented Station")), "New")
        self.assertEqual(self.js("(() => { const n = document.querySelector('.obj__new'); return n.previousElementSibling.className.includes('obj__t') && getComputedStyle(n).color; })()"),
                         self.js(READ)["accent"], "beside the objective, in the accent")
        self.assertEqual(self.new(tr(revision=6, objective="Return to Invented Station", left="11:04 left")), "New", "it outlives a redraw")
        self.assertEqual(self.new(tr(revision=6, objective="Return to Invented Station"), "combat"), "New", "and a change of view")
        time.sleep(max(0, 13 - (time.monotonic() - t0)))
        self.assertEqual(self.js("document.querySelectorAll('.obj__new').length"), 1, "still there short of its time")
        self.assertTrue(self.page.wait("document.querySelectorAll('.obj__new').length === 0", 20 - (time.monotonic() - t0)), "gone")
        self.assertGreaterEqual(time.monotonic() - t0, self.MS / 1000 - 0.5)

    def test_not_to_or_from_wait_nor_after_nothing_tracked(self):
        other = tr(revision=9, objective="Return to Invented Station")
        self.assertIsNone(self.new("main"))
        self.assertIsNone(self.new(dict(STATES["wait"], revision=8)))
        self.assertIsNone(self.new(other), "not coming from wait")
        self.show(*scene("now", None))
        self.assertIsNone(self.new("main"), "not after nothing tracked")


@in_browser
@browser_gate.real_browser
class Stale(OnThePage, unittest.TestCase):

    def test_dimmed_with_the_words(self):
        for where in VIEWS:
            with self.subTest(where=where):
                got = self.card(where, "stale")
                self.assertEqual((got["stale"]["text"], got["warn"]), ("No new readings", 1))
                self.assertEqual(got["opacity"], [[n, "0.45"] for n in States.LINES] + [["stale-key", "1"]])
                got = self.card(where, "main")
                self.assertIsNone(got["stale"])
                self.assertEqual({o for _, o in got["opacity"]}, {"1"})


@in_browser
@browser_gate.real_browser
class TextIsPlainText(OnThePage, unittest.TestCase):

    def test_the_games_texts(self):
        bad = {k: "<img src=x onerror=\"window.__pwned='%s'\"> &amp; %s" % (k, k) for k in ("giver", "title", "objective")}
        for where in VIEWS:
            with self.subTest(where=where):
                got = self.card(where, tr(**bad))
                self.assertEqual([got["giver"]["text"], got["title"]["text"], got["obj"]["text"]], list(bad.values()))
                r = self.js("""(() => { const c = document.querySelector('.contract--tracked'), at = [];
                  for (const n of document.querySelectorAll('*')) for (const a of n.attributes) if (a.value.includes('&amp; ')) at.push(a.name);
                  return { img: document.querySelectorAll('img[src=x]').length, at: at, pwned: window.__pwned === undefined, url: location.href.includes('onerror'),
                           kept: JSON.stringify(Object.assign({}, localStorage, sessionStorage)).includes('onerror') }; })()""")
                self.assertEqual(r, {"img": 0, "at": ["title"] * 3, "pwned": True, "url": False, "kept": False})


@in_browser
@browser_gate.real_browser
class Frames(OnThePage, unittest.TestCase):
    CAPTURE = {"now": "", "combat": "-combat", "cargo": "-cargo"}

    def region(self, frame, want=None):
        got = TPC.region(self.page, frame, want or REGIONS[frame])
        self.assertEqual(got[1], want or REGIONS[frame], "the region")

    def measured(self, where, state, frame, **kw):
        view, m = scene(where, STATES[state], **kw)
        self.show(*scene(where, tr() if state == "newobj" else None), 0)     # "New" for that state alone
        self.show(view, m, 0.4)
        r = self.js(MEASURE)
        self.assertEqual((r["small"], r["past"], r["cut"], r["scrolls"]), ([], [], [], False), (r, "under 18 px, past a box, cut, scrolls"))
        return r

    def test_every_state_in_the_four_frames(self):
        caps = os.environ.get("B5_CAPTURES")
        rooms = []
        for frame, _, _, _ in FRAMES:
            self.region(frame)
            jobs = [("now", s, True, False) for s in STATES] + [("now", "long", True, True)]
            jobs += [(w, s, log, False) for w in ("combat", "foot", "cargo") for s in ("main", "long") for log in (True, False)]
            for where, state, log, crowded in jobs:
                with self.subTest(frame=frame, where=where, state=state, log=log, crowded=crowded):
                    r = self.measured(where, state, frame, contract=log, crowded=crowded)
                    # whole, or cleanly gone only where it would not fit with every block above 2 gone: in landscape
                    # under a contract of the log's on foot or on Cargo, whose own card says the next step there
                    if frame.startswith("P") or where in ("now", "combat") or not log:
                        self.assertTrue(r["tracked"], "the tracked card stands: %s" % r)
                    else:
                        self.assertTrue(r["tracked"] or r["must"], "gone with room for it: %s" % r)
                    rooms.append((r["room"], frame, where, state, log))
                    if caps and where in self.CAPTURE and log and not crowded:
                        Path(caps).mkdir(parents=True, exist_ok=True)
                        self.page.screenshot(str(Path(caps) / ("con-%s%s_%s.png" % (state, self.CAPTURE[where], frame))))
        if caps:
            (Path(caps) / "rooms.txt").write_text("\n".join(map(str, sorted(rooms)[:12])) + "\n", encoding="utf-8")

    def test_the_tracked_block_is_the_last_to_go(self):
        stood, went = 0, 0
        for where in ("combat", "foot", "cargo"):
            for frame, heights in (("P-on", (886, 700)), ("L-on", (811, 700, 600, 500, 420))):
                for high in heights:
                    with self.subTest(where=where, frame=frame, high=high):
                        self.region(frame, high)
                        self.show(*scene(where, STATES["long"], crowded=True), 0.4)
                        r = self.js(MEASURE)
                        if r["tracked"]:
                            stood += r["gone"] > 0
                        else:
                            went += 1
                            self.assertTrue(r["must"], "with every block above 2 gone it would still not fit: %s" % r)
                            self.assertGreater(r["gone"], 0, "others went first")
        self.assertGreater(stood, 0, "others gave way while it stood")
        self.assertGreater(went, 0, "and in too small a region it gave way")


if __name__ == "__main__":
    unittest.main()
