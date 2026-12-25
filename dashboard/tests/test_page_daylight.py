"""The Nyx I daylight clock on the page (plan T1108, stage P): the strip's word, the panel, "All halls", the two buttons.

The blocks are invented, in the service's exact shape (`TheShape` holds the keys against `scdash.daylight`); `Time` takes
the service's own rows of three real places. The job's views are the real view code's over an invented session (`jobs()`).
Every pay, time and state is invented; the places' and the jobs' names are the game's.

- `Words`: P2, P6, P7, P8. `Time`: no message, twelve moments, a change's very ms, nothing rebuilt. `Rows`: P4, P5.
- `Nothing`: no block, no game, a hostile block. `Room`: what gives way, in the four frames, and a job with many objectives.
- `Buttons`: the POST, the refusals, the service gone. `Halls`: the layer, its wheel, its keys.
- `Captures`: only with DAYLIGHT_CAPTURES naming a folder: the design's pictures (its names) and `measured.jsonl`.

The browser tests skip without Edge. Run: `python -m unittest discover -s dashboard/tests -p "test_page_daylight.py"`.
"""
import copy
import json
import os
import time
import unittest
import unittest.mock
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_band_fields as BF
import test_page_browser as T
import test_page_free as F
import test_place_numbers as tp
import test_views_tracker as TVT
from scdash import daylight as DL
from scdash import events as E
from scdash import refdata

VR = TVT.VR
SITES = tp.REF.day_sites(tp.NAMES)
TURN, MIN = 148.8, 60000
W9, LONG = "Covalex Center W9IG05", "Rayari Stefanelli Research & Development"
SPINE = "Spinebreak Farm"
HELD = (("a0000008-0000-4000-8000-000000000008", "Track Down Mara Voss"), ("a0000009-0000-4000-8000-000000000009", "Generator Demolition Contract"))
JOB_VIEWS = ("combat", "mission", "cargo")
JOBS = {"combat": ("CB_MG_G_Hockrow_Sabotage_Generators_Single_H", "Generator Strike"),
        "mission": ("CB_MG_G_Hockrow_Espionage_Download_Single-Locked_H", "Retrieve Pirated Data"),
        "cargo": ("CB_MG_R_Hockrow_RecoverItem_Single_M", "Stolen Item Recovery")}


# ------------------------------------------------------------------------------------------ the blocks
def place(now, name, sub, kind, in_min, tw=8.0, **more):
    """A place whose next change is `kind` in `in_min` minutes (and half a minute): day and night as long, dusk `tw` minutes."""
    half = TURN / 2
    rise = {"sunrise": in_min, "light": in_min + tw, "sunset": in_min - half, "dark": in_min - tw - half}[kind]
    at = {"light": rise - tw, "sunrise": rise, "sunset": rise + half, "dark": rise + half + tw}
    ch = sorted(([k, now + int(round(((m + 0.5) % TURN) * MIN))] for k, m in at.items()), key=lambda c: c[1])
    state = {"sunset": "day", "dark": "dusk", "light": "dark", "sunrise": "dawn"}[ch[0][0]]
    return dict({"place": "invented-" + name.lower().replace(" ", "-"), "name": name, "sub": sub, "state": state, "next": ch[0][0], "next_ms": ch[0][1],
                 "then": ch[1][0], "then_ms": ch[1][1], "changes": ch}, **more)


def unknown(name, sub, **more):
    return dict({"place": "invented", "name": name, "sub": sub, "state": None, "next": None, "next_ms": None, "then": None, "then_ms": None, "changes": []}, **more)


def why(w, title=None, *ids):
    return {"why": w, "job": title, "contract": ids[0] if ids else None, "contracts": list(ids)}


HALLS = [("Shubin Hub MGB-229", "Keystone Crest", "sunset", 66), ("Dohm's Complex", "Crystal Rock", "sunset", 53), ("Covalex Complex U3QN17", "Rising Park", "sunset", 51),
         ("Spooner's Operations", "Blackburn Range", "sunset", 50), (W9, "Prosperous Mission", "sunset", 48), ("Rayari Fakier Complex", "Vera Rest", "sunset", 47),
         ("Covalex Hub G7DD04", "Last County", "sunset", 44), ("Burchard's Main Site", "Liar's Ford", "sunset", 41), ("Covalex Central N0UY29", "Amity Range", "sunset", 33),
         ("Covalex Hub T4UC27", "Big Ridge", "sunset", 31), ("Covalex Main Site I2EE57", "Golden Tract", "sunset", 28), ("Shubin Operations SIO-397", "Happy Crest", "sunset", 7),
         ("Shubin Hub EBN-082", "Free Crest", "dark", 5), ("Shubin Complex FOE-759", "Keystone Park", "dark", 2),
         ("Drury's Capital", "Lucky Wells", "light", 23), ("Covalex Complex L2EO13", "Big Junction", "light", 27), ("Shubin Center FTK-723", "Port Hamlet", "light", 32), ("Devera's Square", "Shadow Territory", "light", 34),
         ("Covalex Center R1YW67", "Lone Ridge", "light", 41), ("Barraclough's Main Site", "New Haven", "light", 45), ("Nam's Hub", "Vera Vista", "light", 49), ("Martucci's Main Site", "Little Tract", "light", 50),
         ("Baltz's Main Site", "Rocky Hold", "light", 52), ("Rayari Embleton Hub", "Last Junction", "light", 53), ("Covalex Main Site J6IT41", "Winter Junction", "light", 55)]


def halls(now, which=None):
    """In the service's order: the ones with light first, the most of it left at the top, then the first to get light."""
    out = [place(now, *h) for h in (HALLS if which is None else which)]
    at = lambda x, k: dict(map(tuple, x["changes"]))[k]
    lit = [x for x in out if x["state"] != "dark"]
    return sorted(lit, key=lambda x: -at(x, "dark")) + sorted((x for x in out if x["state"] == "dark"), key=lambda x: at(x, "light"))


TRUST = {"checked": {"state": "checked", "text": "Sunrise seen Dec 23: right to about 3 min", "err_min": 3}, "worked_out": {"state": "worked_out", "text": "Worked out, right to about 8 min", "err_min": 8},
         "unchecked": {"state": "unchecked", "text": "Not checked on this build: may be up to 30 min off", "err_min": 30}, "doubtful": {"state": "doubtful", "text": "LAMP went on twice in its daylight", "err_min": 8}}


def block(now, rows, trust="worked_out", hall=None, ask=None, **over):
    return dict({"body": "Nyx I", "turn_min": TURN, "trust": TRUST[trust], "rows": rows, "halls": halls(now, hall), "ask": ask}, **over)


def later(b, now):
    """The block as the service sends it at `now`: every change that is past comes a turn later, the state with it, the halls in their new order."""
    def at(x):
        ch = sorted(([k, ms + int(max(0, -((ms - now) // (TURN * MIN))) * TURN * MIN)] for k, ms in x["changes"]), key=lambda c: c[1])
        return dict(x, changes=ch, state={"sunset": "day", "dark": "dusk", "light": "dark", "sunrise": "dawn"}[ch[0][0]], next=ch[0][0], next_ms=ch[0][1], then=ch[1][0], then_ms=ch[1][1])
    when, all_ = (lambda x, k: dict(map(tuple, x["changes"]))[k]), [at(x) for x in b["halls"]]
    lit = sorted((x for x in all_ if x["state"] != "dark"), key=lambda x: -when(x, "dark"))
    return dict(b, rows=[at(r) for r in b["rows"]], halls=lit + sorted((x for x in all_ if x["state"] == "dark"), key=lambda x: when(x, "light")))


def ask(*options, **noted):
    return {"place": "invented", "options": list(options), "noted": noted}


def w9(now, w, kind="sunset", m=48, **more):
    return place(now, W9, "Prosperous Mission", kind, m, **dict(why(w), **more))


def voss(now, title="Track Down Mara Voss", *ids, w="job"):
    return place(now, SPINE, "Holcomb Territories", "light", 12, 6, **why(w, title if w == "job" else None, *(ids or ("m-voss",))))


def gen(now):
    return place(now, "Moraine Farm of Vigor IX", "Planters Claim", "sunrise", 4, 7, **why("job", "Generator Demolition Contract", "m-gen"))


# ------------------------------------------------------------------------------------------ the views
def jobs(objectives=1, held=0, window=False):
    """{view: the model} of a Mercenary Guild job on Nyx I, by the page's own view code (scdash/views.py) and the real
    contract tables; `objectives` of them, `held` other contracts, `window` a delivery window."""
    ref = refdata.RefData(Path(refdata.__file__).resolve().parents[1] / "reference")
    out = {}
    for view, (key, title) in JOBS.items():
        p = TVT.Play(ref).accept(VR.B, title).set(VR.B, internal=key)
        p.ev(E.ObjectiveNew, 1.0, text="Go to " + SPINE, mission_id=VR.B, objective_id="o1")
        for i in range(2, objectives + 1):
            p.obj(VR.B, "Destroy the invented generator number %d behind the long west wall of the farm" % i, "o%d" % i)
        for mid, other in HELD[:held]:
            p.accept(mid, other)
        if held:                                                              # the job of the view is the newest touched again
            p.obj(VR.B, "Leave " + SPINE, "o99")
        m = json.loads(json.dumps(TVT.models(p.st)[view]))
        m["contract"]["giver"] = "Hockrow Agency"
        m["contract"]["payout"]["pay"] = "est. 45,000 aUEC"
        if window:
            m["contract"]["time"] = {"window": True, "text": "Delivery window: ?", "ends_ms": None}
        m["controls"] = None
        m.pop("free", None)
        if view == "mission":
            m["go_next"] = {"place": SPINE, "sub": "Marker set by the contract"}
        out[view] = m
    return out


def cases():
    """{case: (view, model, seated)}: Travel and Now from the page tests' invented session, the job's three from jobs()."""
    made, out = F.made(), {}
    v, m, _ = copy.deepcopy(made["travel"])
    m["dest"] = {"short": W9, "name": W9, "code": "INVENTED", "sub": "Prosperous Mission · Nyx I"}
    m["qt"].update(dest=W9, eta="1:12", distance="14.8 Gm")
    m["from"] = "Levski"
    out["travel"] = (v, m, True)
    for k, seated in (("now", True), ("now-foot", False)):
        v, m, _ = copy.deepcopy(made["now-bare" if seated else "now-bare-foot"])
        m["location"] = {"name": W9, "short": W9, "region": "Keern Region", "body": "Nyx I"}
        m.pop("where", None)
        out[k] = (v, m, seated)
    for v, m in jobs().items():
        out[v + "-foot"] = (v, m, False)
    m = copy.deepcopy(out["combat-foot"][1])
    m.update(on_foot=False, where="Pilot seat · Anvil C8R Pisces Rescue")
    out["combat"] = ("combat", m, True)
    for v, m in jobs(objectives=11, held=2, window=True).items():
        out[v + "-many"] = (v, m, False)
    out["combat-none"] = copy.deepcopy(made["combat-none"])                    # a job's view with no contract
    none = json.loads(json.dumps(TVT.models(TVT.Play(refdata.RefData(Path(refdata.__file__).resolve().parents[1] / "reference")).st)))
    for v in JOB_VIEWS:
        none[v]["controls"] = None
        none[v].pop("free", None)
        out[v + "-none-foot"] = (v, none[v], False)
    for v, k in SOME.items():
        out[v + "-some"] = (v, jobs(objectives=k, held=2, window=True)[v], False)
    return out


SOME = {"combat": 4, "mission": 4, "cargo": 6}       # the objectives that leave the panel some of its places in the user's frame
FIVE = ("travel", "now-foot", "combat-foot", "mission-foot", "cargo-foot")

# Before each page's own scripts. `Date.now` is the test's while `now` is set, and the page's one-second tick is then run by
# hand (`go`); /api/daylight is answered here (`answers`, null: no answer), and every request is noted (`all`)
HOOK = r"""
(() => {
  const d = window.__day = { block: undefined, guild: undefined, whole: null, rule: null, where: "Covalex Center W9IG05", now: null, tick: null, sent: [], all: [], answers: [[200, { ok: true, had: false }]], picks: true, controls: false };
  const real = Date.now.bind(Date), st = window.setTimeout.bind(window), rf = window.fetch.bind(window), cp = (x) => JSON.parse(JSON.stringify(x));
  Date.now = () => (d.now !== null ? d.now : real());
  window.setTimeout = (fn, ms, ...a) => { if (fn && fn.name === "tick") { d.tick = fn; if (d.now !== null) return 0; } return st(fn, ms, ...a); };
  d.go = (ms) => { d.now = ms; d.tick(); };
  d.stop = () => { if (d.now !== null) { d.now = null; d.tick(); } };
  window.fetch = (url, opt) => {
    const u = String(url), a = u === "/api/guild" ? d.whole || undefined : u === "/api/daylight" ? (d.answers.length > 1 ? d.answers.shift() : d.answers[0]) : undefined;
    d.all.push(((opt && opt.method) || "GET") + " " + u);
    if (a === undefined) return rf(url, opt);
    if (u === "/api/daylight") d.sent.push(opt.body);
    return a === null ? Promise.reject(new TypeError("no answer")) : Promise.resolve(new Response(JSON.stringify(a[1]), { status: a[0], headers: { "Content-Type": "application/json" } }));
  };
  d.feed = async () => { const g = window.__trk; g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) }); await window.__fr.two(); await window.__fr.two(); };
  d.show = async (name, model, opt) => {
    const g = window.__trk, fn = g.fn;
    g.fn = null;                                       // the scene is set first, then sent once
    window.__fr.show(name, model, Object.assign({}, opt, { quick: true }));
    g.fn = fn;
    const e = g.edit;
    g.edit = (p) => {
      p = e(p);
      p.clock = { rate: 1, real: 0, virtual: 0 };
      if (p.service) p.service.page = Object.assign({}, p.service.page, { controls: d.controls ? "show" : "hide" });
      const b = p.board;
      if (b) {
        if (d.block === undefined) delete b.daylight; else b.daylight = cp(d.block);
        if (d.guild === undefined) delete b.guild; else b.guild = cp(d.guild);      // test_page_guild.py
        if (!d.picks) b.picks = null;
        b.view.rule = d.rule || "test";
        b.view.picked = false;
        if (b.strip) b.strip = Object.assign({}, b.strip, { where: Object.assign({}, b.strip.where, { text: d.where }), ship: { text: "Anvil C8R Pisces Rescue" } });
      }
      return p;
    };
    await d.feed();
  };
})();
"""

READ = r"""
(() => {
  const H = document.getElementById("view-host"), V = document.getElementById("view"), vis = (n) => !!n && n.getClientRects().length > 0 && getComputedStyle(n).visibility !== "hidden";
  const box = (n) => { const b = n.getBoundingClientRect(); return [Math.round(b.top * 10) / 10, Math.round(b.height * 10) / 10]; }, tx = (n) => (n ? n.textContent : null);
  const mark = (n) => { const m = n.querySelector(".dm"); return m ? m.getAttribute("class").replace("dm dm--", "") : null; };
  const row = (n) => ({ name: tx(n.querySelector(".day__n")), sub: tx(n.querySelector(".day__s")), state: mark(n), word: tx(n.querySelector(".day__word")), clock: tx(n.querySelector(".day__clock")), cut: !vis(n), h: box(n)[1] });
  const w = document.getElementById("s-day"), day = H.querySelector(":scope > .day"), L = document.getElementById("layer"), out = { rows: [], halls: [], panel: null };
  out.word = vis(w) ? { text: tx(w.querySelector(".dw__t")), state: mark(w), warn: vis(w.querySelector(".i")), mark: vis(w.querySelector(".dm")), title: w.title } : null;
  out.name = (() => { const b = document.getElementById("s-loc").getBoundingClientRect(); return [b.x, b.y, b.height]; })();
  if (day) {
    const l = day.querySelector(".day__lead"), t = day.querySelector(".day__trust");
    out.panel = vis(day) ? box(day) : "cut";
    out.lead = l ? { cap: tx(l.querySelector(".cap")), name: tx(l.querySelector(".day__n")), sub: tx(l.querySelector(".day__s")), then: tx(l.querySelector(".day__then")), state: mark(l), word: tx(l.querySelector(".day__w")),
      fig: Array.from(l.querySelector(".day__fig").children).map(tx).filter(Boolean).join(" ") } : null;
    out.rows = Array.from(day.querySelectorAll(".day__sites > .day__row"), row);
    out.halls = Array.from(day.querySelectorAll(".day__halls > .day__row"), row);
    out.more = vis(day.querySelector(".day__more")) ? tx(day.querySelector(".day__more")) : null;
    out.hallsHead = vis(day.querySelector(".day__hh")) ? [tx(day.querySelector(".day__hh .cap > span")), tx(day.querySelector(".day__cnt"))] : null;
    out.trust = { text: tx(t), title: t.title, bad: t.classList.contains("day__trust--bad") };
    out.ask = Array.from(day.querySelectorAll(".day__ask > *")).filter(vis).map((n) => (n.tagName === "BUTTON" ? "[" + tx(n) + "]" : tx(n)));
    out.all = vis(day.querySelector(".day__all"));
    out.unsure = day.classList.contains("day--unsure");
    out.head = box(day.querySelector(".day__h"));
  }
  const own = Array.from(H.children).filter((n) => !n.classList.contains("blk--free"));
  out.keys = own.map((n) => n.dataset.key);
  out.boxes = own.filter(vis).map((n) => [n.dataset.key].concat(box(n)));
  out.low = Array.from(H.querySelectorAll("[data-cut]")).filter((n) => !n.closest(".day") && +n.dataset.cut <= 6.7).map((n) => n.classList.contains("is-cut"));
  out.free = Array.from(H.querySelectorAll(":scope > .blk--free")).filter(vis).map((n) => n.querySelector(".sx__t").firstChild.data);
  out.over = V.classList.contains("is-over");
  out.layer = L.hidden ? null : { kind: L.dataset.kind, label: L.getAttribute("aria-label"), rows: Array.from(L.querySelectorAll(".day__row"), row) };
  // no text under 18 px, no text past its box but where it says so in an ellipsis with its title, no part over another
  let small = 99;
  const cutText = [], over = [], own1 = (n) => Array.from(n.childNodes).some((c) => c.nodeType === 3 && c.data.trim());
  for (const n of document.querySelectorAll(".day *, .si--loc *")) {
    if (!vis(n) || n.closest("svg") || !own1(n)) continue;
    small = Math.min(small, parseFloat(getComputedStyle(n).fontSize));
    if (n.scrollWidth > n.clientWidth + 1 && getComputedStyle(n).overflowX !== "visible") cutText.push(String(n.className || n.parentNode.className).split(" ")[0] + (n.closest("[title]") && n.closest("[title]").title.includes(tx(n)) ? "" : " NO TITLE"));
  }
  for (const v of document.querySelectorAll(".day__v, .day__now, .day__h, .si__top")) {
    if (!vis(v)) continue;
    const k = Array.from(v.children).filter(vis).map((n) => n.getBoundingClientRect());
    for (let i = 1; i < k.length; i++) if (k[i].left < k[i - 1].right - 1 && k[i].top < k[i - 1].bottom - 2) over.push(tx(v).slice(0, 40));
  }
  for (const s of document.querySelectorAll("section.day")) { const r = s.getBoundingClientRect(); for (const n of s.querySelectorAll("*")) { const b = n.getBoundingClientRect(); if (b.width && (b.right > r.right + 1 || b.left < r.left - 1)) over.push("past " + (n.className.baseVal || n.className)); } }
  out.small = small; out.cutText = Array.from(new Set(cutText)); out.overlap = Array.from(new Set(over));
  return out;
})()
"""
STRIP = "document.querySelector('.si--loc').outerHTML"


def scene(settings=None):
    """(the page, what ends it): one service, one browser, one page."""
    sc, ends = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=None, settings=settings), []
    ends.append(sc.stop)
    try:
        sc.start()
        edge = T.Edge(T.find_edge())
        ends.append(edge.close)
        page = edge.new_page(sc.url, before=(T.GUARD, T.TRK_FEED, F.FEED, HOOK))
        ends.append(page.close)
        page.call("Page.bringToFront")
        if not page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")
        return page, ends
    except BaseException:
        for f in reversed(ends):
            f()
        raise


@browser_gate.real_browser
class _Page(unittest.TestCase):
    page = None
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        if _Page.page is None:
            _Page.cases = cases()
            _Page.page, ends = scene()
            for f in ends:
                unittest.addModuleCleanup(f)
            unittest.addModuleCleanup(lambda: setattr(_Page, "page", None))

    def setUp(self):
        self.now = int(time.time() * 1000)
        self.frame("P-off")
        self.js("window.__trk.errs = []; window.__guard.markup = []; window.__day.sent = []; window.__day.answers = [[200, { ok: true, had: false }]]; window.__day.rule = null; window.__day.picks = true; window.__day.controls = false")

    def tearDown(self):
        self.js("window.__day.stop()")
        self.assertEqual(self.js("window.__trk.errs"), [], "no error on the page")
        self.assertEqual(self.js("window.__guard.markup"), [], "no markup from text")

    def js(self, s):
        return self.page.js(s)

    def frame(self, name, height=None):
        w, h, term = BF.FRAMES[name]
        self.page.size(w, height or h)
        self.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.2)

    def show(self, case, b, free=True):
        view, m, seat = self.cases[case]
        ro = BF.sdk() if seat else {"stale": False, "verified": False, "ship": None}
        ro["balance"] = "1,234,567"
        m = dict(copy.deepcopy(m), free=F.free_of(case, view, seat) if free else None)
        text = json.dumps(m).replace('"NOW-161000"', str(self.now - 161000))
        self.js("window.__day.block = %s; window.__day.show(%s, %s, %s)" % ("undefined" if b is Ellipsis else json.dumps(b), json.dumps(view), text, json.dumps({"readouts": ro})))
        return self.js(READ)

    def feed(self, b=Ellipsis):
        """The next message: the same scene, with another block when one is given."""
        self.js("(async () => { %s await window.__day.feed(); })()" % ("" if b is Ellipsis else "window.__day.block = %s;" % json.dumps(b)))
        return self.js(READ)

    def key(self, name):
        for kind in ("rawKeyDown", "keyUp"):
            self.page.call("Input.dispatchKeyEvent", {"type": kind, "key": name, "code": name, "windowsVirtualKeyCode": {"Escape": 27, "Enter": 13}[name]})
            if kind == "rawKeyDown" and name == "Enter":
                self.page.call("Input.dispatchKeyEvent", {"type": "char", "text": "\r", "key": "Enter"})

    def own(self, view):
        return self.cases[view + "-foot"][1]["contract"]["id"]

    def camp(self, near, sub, title, *ids):
        """A job's camp that has no name of its own: the service sends no place, only what it is near."""
        return dict(voss(self.now, title, *ids), place=None, name="Near " + near, sub=sub)

    def job(self, view="combat", *more, **kw):
        """The usual scene of a job's view: here at the hall, the view's own job at Spinebreak Farm, another job held."""
        n = self.now
        return block(n, [w9(n, "here"), voss(n, "Another title", self.own(view)), gen(n)], **kw)


class TheShape(unittest.TestCase):

    def test_the_invented_rows_have_the_services_keys(self):
        now = time.time()
        got, _ = DL.row(SITES, SITES.halls["nyx-i"][0].place, now, 0.0)
        for mine in (place(int(now * 1000), "Invented", "Town", "sunset", 48), unknown("Invented", None)):
            self.assertEqual(list(mine), list(got))
        self.assertEqual([type(x) for x in place(0, "Invented", "Town", "sunset", 48)["changes"][0]], [type(x) for x in got["changes"][0]])


@F.NEEDS_EDGE
class Words(_Page):

    def test_the_strip_and_the_large_row_in_every_state(self):
        n = self.now
        for kind, m, state, text, word, fig in (("sunset", 48, "day", "Light, 48 min left", "Light", "48 min left"), ("dark", 6, "dusk", "Getting dark, 6 min", "Getting dark", "6 min"),
                                                ("light", 31, "dark", "Dark, light in 31 min", "Dark", "light in 31 min"), ("sunrise", 4, "dawn", "Getting light, 4 min", "Getting light", "4 min"),
                                                ("sunset", 0, "day", "Light, under 1 min left", "Light", "under 1 min left"), ("light", 0, "dark", "Dark, light in under 1 min", "Dark", "light in under 1 min")):
            for w, cap in (("here", "You are here"), ("heading", "Heading to")):
                with self.subTest(text, why=w):
                    got = self.show("now-foot", block(n, [w9(n, w, kind, m), voss(n)]))
                    self.assertEqual(got["word"], {"text": text, "state": state, "warn": False, "mark": True, "title": W9 + ": " + text})
                    self.assertEqual([got["lead"][k] for k in ("cap", "name", "sub", "state", "word", "fig")], [cap, W9, "Prosperous Mission", state, word, fig])
                    self.assertEqual((got["rows"][0]["word"], got["rows"][0]["state"], got["rows"][0]["sub"]), ("Dark, light in 12 min", "dark", "Track Down Mara Voss · Holcomb Territories"))
                    self.assertRegex(got["lead"]["then"], r"^%s \d+:\d\d [AP]M · \w+ \d+:\d\d [AP]M$" % kind)
                    self.assertRegex(got["rows"][0]["clock"], r"^light \d+:\d\d [AP]M$")

    def test_only_the_place_of_the_cell_has_the_word(self):
        n = self.now
        got = self.show("now-foot", block(n, [voss(n), gen(n)]))              # a job on Nyx I held from Levski (plan R1)
        self.assertIsNone(got["word"])
        self.assertEqual((got["lead"]["cap"], got["lead"]["name"]), ("Job site", SPINE))

    def test_another_planets_light_is_the_strips_word_alone(self):
        """T1144: a body without guild halls, here with a day of 109.2 minutes: the word by its own turn, and no panel."""
        n = self.now
        at = dict(w9(n, "here"), name="Invented Shelter", sub=None, changes=[[k, n + int((m + 0.5) * MIN)] for k, m in (("sunset", 48), ("dark", 56), ("light", 95), ("sunrise", 103))])
        b = block(n, [at], "unchecked", (), key="yela", body="Yela", panel=False, turn_min=109.2)
        for case in ("travel", "now-foot", "combat-none-foot"):
            with self.subTest(case):
                without = self.show(case, None)
                self.assertEqual((without["word"], without["panel"]), (None, None))
                got = self.show(case, b)
                self.assertEqual((got["panel"], got["keys"]), (None, without["keys"]))
                self.assertEqual(got["word"], {"text": "Light, about 48 min left", "state": "day", "warn": False, "mark": True, "title": "Invented Shelter: Light, about 48 min left"})
                self.js("window.__day.go(%d)" % (n + 110 * MIN))              # its next day: 157.7 less 110
                got = self.js(READ)
                self.assertEqual((got["word"]["text"], got["panel"]), ("Light, about 47 min left", None))
                self.js("window.__day.stop()")
        del b["panel"]                                                    # an older service, which knew Nyx I alone
        got = self.show("travel", b)
        self.assertEqual((got["lead"]["name"], got["word"]["text"]), ("Invented Shelter", "Light, about 48 min left"))

    def test_a_place_that_is_not_known(self):
        n = self.now
        no_change = dict(w9(n, "here"), changes=[])
        for first in (unknown("Barren Farm", "Holcomb Territories", **why("here")), no_change):
            got = self.show("now-foot", block(n, [first, unknown("Rusty Point Survey", None, **why("job", "Generator Demolition Contract", "m"))]))
            self.assertEqual((got["word"]["text"], got["word"]["state"]), ("Light ?", "q"))
            self.assertEqual([got["lead"][k] for k in ("word", "fig", "then", "state")], ["Light", "?", "Its place on the planet is not known", "q"])
            self.assertEqual((got["rows"][0]["word"], got["rows"][0]["clock"]), ("Light ?", ""))
            self.assertEqual(self.js("Array.from(document.querySelectorAll('.day__sites .day__bar'), (b) => [getComputedStyle(b).borderBottomStyle, b.childNodes.length])"), [["dashed", 0]] * 2)

    def test_the_trust(self):
        n = self.now
        for t, say, bad, unsure in (("checked", "Checked, right to about 3 min", False, False), ("worked_out", "Worked out, right to about 8 min", False, False),
                                    ("unchecked", "Not checked, up to 30 min off", False, True), ("doubtful", "LAMP went on twice in its daylight", True, True)):
            with self.subTest(t):
                got, about = self.show("travel", block(n, [w9(n, "here"), voss(n)], t)), "about " if unsure else ""
                self.assertEqual(got["trust"], {"text": say, "title": TRUST[t]["text"], "bad": bad})
                self.assertEqual((got["unsure"], got["word"]["warn"], got["word"]["mark"]), (unsure, bad, not bad))
                self.assertEqual((got["word"]["text"], got["lead"]["fig"], got["rows"][0]["word"]), ("Light, %s48 min left" % about, about + "48 min left", "Dark, light in %s12 min" % about))
                self.assertEqual("sunset about " in got["lead"]["then"], unsure)


@F.NEEDS_EDGE
class Time(_Page):

    def test_twelve_moments_with_no_message_are_the_services(self):
        t0 = self.now / 1000.0
        hall = SITES.halls["nyx-i"]
        three = [hall[0], hall[9], hall[17]]
        b = {"body": "Nyx I", "turn_min": round(SITES.bodies["nyx-i"]["hours"] * 60.0, 1), "trust": TRUST["worked_out"], "ask": None, "halls": DL.halls(SITES, "nyx-i", t0, 0.0)[0],
             "rows": [dict(DL.row(SITES, s.place, t0, 0.0)[0], **why(w, "Invented job" if w == "job" else None)) for s, w in zip(three, ("heading", "job", "job"))]}
        self.show("travel", b)
        self.js("window.__day.all = []; window.__day.sent = []")
        edge = b["rows"][1]["changes"]
        moments = [t0 * 1000 + m * MIN for m in (7, 23, 61, 100, 149, 210, 333, 421, 600)] + [edge[0][1], edge[2][1] - 1, edge[1][1] + b["turn_min"] * MIN, t0 * 1000 - 40 * MIN, t0 * 1000 - 120 * MIN]
        for i, ms in enumerate(moments):
            ms = int(round(ms))
            with self.subTest(i, minutes=round((ms - self.now) / MIN, 2)):
                self.js("window.__day.go(%d)" % ms)
                got = self.js(READ)
                want = [DL.light(SITES.bodies["nyx-i"], s, ms / 1000.0)[0] for s in three]
                left = [max(1, (x["next_ms"] - ms) // MIN) for x in want]
                self.assertEqual([got["lead"]["state"]] + [r["state"] for r in got["rows"]], [x["state"] for x in want])
                self.assertEqual([int(r.split(" min")[0].split()[-1]) for r in [got["lead"]["fig"]] + [r["word"] for r in got["rows"]]], left)
                self.assertEqual(got["word"]["state"], want[0]["state"])
                lit = sum(1 for s in hall if DL.light(SITES.bodies["nyx-i"], s, ms / 1000.0)[0]["state"] != "dark")
                self.assertEqual(got["hallsHead"], ["25 guild halls", "%d in light, the longest first" % lit])
        self.assertEqual(self.js("window.__day.all.concat(window.__day.sent)"), [], "no request comes of time")

    def test_time_and_messages_take_no_button_away_and_move_no_height(self):
        n = self.now
        b = block(n, [w9(n, "here", m=66), voss(n), gen(n)], ask=ask("sunset", "dark"))
        first = self.show("travel", b)
        self.js("window.__keep = Array.from(document.querySelectorAll('.day .pbtn')); window.__cells = document.querySelector('.day__bar').childNodes[0]")
        bars = set()
        for m in range(0, 71, 5):
            self.js("window.__day.go(%d)" % (n + m * MIN + 700))
            if m in (20, 40, 60):                                             # the service's block of that moment: other states, other halls
                self.feed(later(b, n + m * MIN + 700))
            got = self.js(READ)
            bars.add(self.js("document.querySelector('.day__bar').innerHTML"))
            self.assertEqual(self.js("(() => { const k = Array.from(document.querySelectorAll('.day .pbtn')); return [k.length, k.every((x, i) => x === window.__keep[i])]; })()"), [3, True], m)
            self.assertEqual((got["panel"], [r["h"] for r in got["rows"] + got["halls"]]), (first["panel"], [r["h"] for r in first["rows"] + first["halls"]]), m)
        self.assertEqual(len(bars), 15, "the bar moves with the minute")
        self.assertNotEqual([r["name"] for r in got["halls"]], [r["name"] for r in first["halls"]], "the halls did change under it")
        whole = (n // MIN + 71) * MIN                                    # a whole minute: a second later is the same one at any time of day
        self.js("window.__day.go(%d)" % (whole + 700))
        self.js("window.__cells = document.querySelector('.day__bar').childNodes[0]; window.__day.go(%d)" % (whole + 1700))
        self.assertTrue(self.js("window.__cells === document.querySelector('.day__bar').childNodes[0]"), "within a minute it is not drawn again")


@F.NEEDS_EDGE
class Rows(_Page):

    def names(self, got):
        return ([(got["lead"]["cap"], got["lead"]["name"], got["lead"]["sub"])] if got.get("lead") else []) + [(r["name"], r["sub"]) for r in got["rows"]]

    def test_a_jobs_view(self):
        n, late = self.now, ("Moraine Farm of Vigor IX", "Generator Demolition Contract · Planters Claim")
        for view in JOB_VIEWS:
            mine, title = self.own(view), JOBS[view][1]
            spine, here = ("Job site", SPINE, title + " · Holcomb Territories"), (W9, "You are here · Prosperous Mission")
            cases_ = {"its own job; `here` is not repeated": ([w9(n, "here"), voss(n, "Another title", mine), gen(n)], [spine, late], ["Here:"]),
                      "two jobs at one site: the title of the job shown": ([gen(n), voss(n, "The newer job there", "m-other", mine)], [spine, late], ["Here:"]),
                      "the job's site is here": ([voss(n, None, mine, w="here"), gen(n)], [("You are here",) + spine[1:], late], []),
                      "heading: as they come": ([w9(n, "heading"), voss(n, "Another title", mine), gen(n)], [("Heading to", W9, "Prosperous Mission"), (SPINE, "Another title · Holcomb Territories"), late], ["Here:"]),
                      "no row holds the id: as they come": ([gen(n), dict(w9(n, "here"))], [("Job site", late[0], late[1]), here], ["Here:"])}
            for what, (rows, want, away) in cases_.items():
                with self.subTest(what, view=view):
                    got = self.show(view + "-foot", block(n, rows, ask=ask("sunset", "dark")))
                    self.assertEqual(self.names(got), want)
                    self.assertEqual((got["halls"], got["hallsHead"], got["all"]), ([], None, True))
                    self.assertEqual(got["ask"], away + ["[Sun is down]", "[It is dark]"])
                    self.assertEqual(got["keys"][-1], "day", "after the job's own blocks")
            self.assertIsNone(self.show(view + "-foot", block(n, []))["panel"], "no rows: no panel in the job's views")

    def test_travel_and_now(self):
        n = self.now
        for case, after in (("travel", "dest"), ("now-foot", "top")):
            got = self.show(case, block(n, [w9(n, "heading"), w9(n, "here", "dark", 5), voss(n)]))
            self.assertEqual(self.names(got), [("Heading to", W9, "Prosperous Mission"), (W9, "You are here · Prosperous Mission"), (SPINE, "Track Down Mara Voss · Holcomb Territories")])
            self.assertEqual(got["keys"][got["keys"].index("day") - 1], after)
            alone = self.show(case, block(n, []))
            self.assertEqual((alone["lead"], alone["rows"], len(alone["halls"]), alone["word"]), (None, [], 3, None), "no rows: the halls alone")
            self.assertIsNone(self.show(case, block(n, [], halls=[]))["panel"])

    def test_a_jobs_view_with_no_job_has_the_halls(self):
        """Combat came up by itself on arrival, and the halls were gone (the user, Dec 23): only a contract takes them away."""
        n = self.now
        for case in ("combat-none",) + tuple(v + "-none-foot" for v in JOB_VIEWS):
            with self.subTest(case):
                self.assertIsNone(self.cases[case][1]["contract"])
                got, travel = self.show(case, block(n, [w9(n, "here")])), self.show("travel", block(n, [w9(n, "here")]))
                self.assertEqual(self.names(got), [("You are here", W9, "Prosperous Mission")])
                self.assertEqual(([r["name"] for r in got["halls"]], got["hallsHead"], got["all"]), ([r["name"] for r in travel["halls"]], travel["hallsHead"], True))
                self.assertEqual((len(got["halls"]), [r["cut"] for r in got["halls"]]), (3, [False] * 3), "all three are seen in the user's frame")

    def test_it_stands_over_the_rigs_controls(self):
        """page.controls "show": after the job's own blocks and before the controls; in Travel still under the destination."""
        n = self.now
        for case in ("combat", "cargo-foot", "travel"):          # Combat on foot has none
            view, m, seat = self.cases[case]
            with unittest.mock.patch.dict(self.cases, {case: (view, dict(m, controls=T._CONTROLS), seat)}):
                self.js("window.__day.controls = true")
                got = self.show(case, block(n, [w9(n, "heading"), voss(n)]))["keys"]
                self.assertEqual(got[-2:], ["day", "ctl"], got)
                self.assertEqual([k for k in self.show(case, None)["keys"]], [k for k in got if k != "day"])

    def test_camps_with_no_name(self):
        """Two rows may have a null `place`: the contract's id finds the row, and the order holds."""
        n, mine = self.now, self.own("combat")
        far, own = self.camp(LONG, "1.4 km, Holcomb Territories", "Another title", "m-far"), self.camp(SPINE, "900 m, Holcomb Territories", "Own title", mine)
        got = self.show("combat-foot", block(n, [w9(n, "here"), far, own, gen(n)]))
        self.assertEqual(self.names(got), [("Job site", "Near " + SPINE, "Generator Strike · 900 m, Holcomb Territories"), ("Near " + LONG, "Another title · 1.4 km, Holcomb Territories"),
                                           ("Moraine Farm of Vigor IX", "Generator Demolition Contract · Planters Claim")])
        for f in BF.FRAMES:                                                   # the longest name, as the large row and as another
            self.frame(f)
            for rows in ([dict(far, contracts=[mine]), own], [dict(own, contracts=["m-own"]), dict(far, contracts=[mine]), gen(n)]):
                was, got = self.show("combat-foot", None), self.show("combat-foot", block(n, rows))
                self.assertEqual((got["low"], got["over"], got["overlap"], got["lead"]["name"]), (was["low"], was["over"], [], "Near " + LONG))
                self.assertEqual([c for c in got["cutText"] if c not in ("day__s", "day__n")], [], "a cut name has its title")

    def test_a_region_alone_asks_nothing(self):
        n = self.now
        got = self.show("now-foot", block(n, [place(n, "Holcomb Territories", None, "sunset", 3, **why("here"))]))
        self.assertEqual((got["word"]["text"], got["lead"]["name"], got["lead"]["sub"], got["ask"], got["all"]), ("Light, 3 min left", "Holcomb Territories", "", [], True))

    def test_the_jobs_site_moves_while_the_job_runs(self):
        """A Track Down's terminal, then its target: the next message's row is the large one, at the same place in the view."""
        n, mine = self.now, self.own("combat")
        rows = lambda spot: block(n, [w9(n, "here"), spot, gen(n)])
        first = self.show("combat-foot", rows(voss(n, "x", mine)))
        got = self.feed(rows(place(n, "Barren Farm", "Fenwick Territories", "sunset", 20, **why("job", "x", mine))))
        self.assertEqual([(g["lead"]["name"], g["lead"]["fig"]) for g in (first, got)], [(SPINE, "light in 12 min"), ("Barren Farm", "20 min left")])
        self.assertEqual((got["keys"], got["panel"], got["free"], len(got["rows"])), (first["keys"], first["panel"], first["free"], 1))
        last = self.feed(rows(dict(self.camp(SPINE, "1.4 km, Holcomb Territories", "x", mine))))
        self.assertEqual((last["lead"]["name"], last["panel"], last["free"]), ("Near " + SPINE, first["panel"], first["free"]))

    def test_the_three_halls(self):
        n, one = self.now, lambda i, kind, m: ("Invented Hall %d" % i, "Town %d" % i, kind, m)
        lit, dark = [one(i, "sunset", 70 - i) for i in range(5)], [one(i, "light", 5 * i) for i in range(5, 9)]
        for which, want, head in ((lit + dark, [0, 1, 5], "5 in light, the longest first"), (lit[:1] + dark, [0, 5, 6], "1 in light, the longest first"), (dark, [5, 6, 7], "none in light, the next one first"),
                                  (lit, [0, 1, 2], "5 in light, the longest first"), (lit[:1] + dark[:1], [0, 5], "1 in light, the longest first"),
                                  ([one(0, "dark", 5), one(1, "sunrise", 3)] + dark, [1, 0, 5], "2 in light, the longest first")):
            with self.subTest(head, n=len(which)):
                got = self.show("travel", block(n, [w9(n, "heading")], hall=which))
                self.assertEqual([r["name"] for r in got["halls"]], ["Invented Hall %d" % i for i in want])
                self.assertEqual((got["hallsHead"], got["all"]), (["%d guild halls" % len(which), head], len(which) > 3))
        got = self.show("travel", block(n, [w9(n, "heading")]))
        self.assertEqual((got["hallsHead"], [r["name"] for r in got["halls"]]), (["25 guild halls", "14 in light, the longest first"], [HALLS[0][0], HALLS[1][0], HALLS[14][0]]))


HOSTILE = '<img src=x onerror="window.__pwned=1">'


@F.NEEDS_EDGE
class Nothing(_Page):

    def test_without_a_block_the_page_is_as_it_was(self):
        n = self.now
        for case in FIVE + ("now", "combat"):
            with self.subTest(case):
                for what, b, rule in (("null", None, None), ("no game", self.job(), "no_game"), ("the menu", self.job(), "menu")):
                    self.js("window.__day.rule = %s" % json.dumps(rule))              # a rule takes the ship band away too: its own "before"
                    bare = self.show(case, ...)                                       # an older service: no key
                    strip, markup = self.js(STRIP), self.js(F.MARKUP)
                    self.js("window.__day.rule = null")
                    was, lit = self.show(case, ...), self.show(case, self.job())
                    self.assertEqual((lit["name"], bool(lit["word"]), bool(lit["panel"])), (was["name"], True, True), "the name does not move by a pixel for the word")
                    self.js("window.__day.rule = %s" % json.dumps(rule))
                    got = self.show(case, b)
                    self.assertEqual((got["word"], got["panel"], bare["panel"]), (None, None, None), what)
                    self.assertEqual((self.js(STRIP), self.js(F.MARKUP)), (strip, markup), what)
                    self.js("window.__day.rule = null")

    def test_a_block_that_is_not_one(self):
        n, good = self.now, self.job()
        bad = ["x", 5, [good], {}] + [dict(good, turn_min=t) for t in (None, "148.8", 0, -148.8, 1e12, 0.001, [148.8], True)]
        self.show("now-foot", None)
        markup = self.js(F.MARKUP)
        for b in bad:
            got = self.feed(b)
            self.assertEqual((got["word"], got["panel"], self.js(F.MARKUP)), (None, None, markup), str(b)[:60])

    def test_parts_of_a_wrong_type_draw_nothing(self):
        n = self.now
        good = w9(n, "here")
        junk = [None, 5, "x", [], {}, dict(good, name=5), dict(good, name=None), dict(good, why="constructor"), dict(good, why=None)]
        got = self.show("travel", block(n, junk + [good] + [voss(n)] * 20, halls=junk + [good]))
        self.assertEqual((got["lead"]["name"], len(got["rows"]), len(got["halls"])), (W9, 7, 3), "the good ones alone, eight at most (a hall needs no why)")
        for over in ({"rows": {"0": good}}, {"rows": 5, "halls": "x"}, {"halls": {"a": 1}}, {"trust": []}, {"trust": {"state": 5, "text": {"a": 1}, "err_min": "x"}}, {"ask": []}, {"ask": {"options": "sunset"}},
                     {"ask": {"options": ["constructor", 5, None, "sunset", "sunset"], "noted": [1]}}, {"ask": {"options": ["dark"], "noted": {"dark": "x"}}}, {"body": 5}):
            self.show("travel", dict(block(n, [good]), **over))
        got = self.feed(block(n, [good], ask={"options": ["constructor", 5, None, "sunset", "sunset"], "noted": {"sunset": "x"}}))
        self.assertEqual(got["ask"], ["[Sun is down]"])
        for ch in (None, "x", 5, [5], [["sunset", "x"]], [["constructor", n]], [["sunset", 1e300]], [["sunset"]]):
            got = self.show("travel", block(n, [dict(good, changes=ch), dict(voss(n), state="constructor", sub=5, job={"a": 1}, contracts=5)]))
            self.assertEqual((got["word"]["text"], got["rows"][0]["word"]), ("Light ?", "Light ?"), str(ch))

    def test_names_are_text(self):
        n = self.now
        b = block(n, [dict(w9(n, "here"), name=HOSTILE, sub=HOSTILE), voss(n, HOSTILE)], hall=[(HOSTILE, HOSTILE, "sunset", 5)] * 4, body=HOSTILE, trust="doubtful")
        b["trust"] = dict(b["trust"], text=HOSTILE)
        got = self.show("travel", b)
        self.assertEqual((got["lead"]["name"], got["halls"][0]["name"], got["overlap"]), (HOSTILE, HOSTILE, []))
        self.js("document.querySelector('.day__all').click()")
        self.assertEqual(self.js("[document.querySelectorAll('.day img, #layer img, .si--loc img').length, window.__pwned === undefined]"), [0, True])
        self.key("Escape")


KEPT = {"travel": ["Flight", "Doors"], "now-foot": ["Vitals", "Surroundings"], "combat-foot": ["Vitals"], "mission-foot": ["Vitals"], "cargo-foot": ["Vitals"]}      # DESIGN section 4, one job
TALL = {("travel", 3): 557, ("now-foot", 1): 427, ("combat-foot", 2): 260, ("combat-foot", 1): 195}             # the design's panel, px in the user's frame


@F.NEEDS_EDGE
class Room(_Page):

    def sound(self, got):
        """Nothing under 18 px or over another part, and only a line under a name (or the trust) is cut, with its title."""
        self.assertGreaterEqual(got["small"], 18)
        self.assertEqual((got["overlap"], [c for c in got["cutText"] if c not in ("day__s", "day__trust")]), ([], []))
        ends = [(k, t, t + h) for k, t, h in got["boxes"]]
        self.assertEqual([(a[0], b[0]) for a, b in zip(ends, ends[1:]) if b[1] < a[2] - 0.5], [], "no block over another")

    def scene_of(self, case, more=True):
        n = self.now
        if case.split("-")[0] in JOB_VIEWS:
            return self.job(case.split("-")[0]) if more else block(n, [w9(n, "here"), voss(n, "Another title", self.own(case.split("-")[0]))])
        return block(n, [w9(n, "heading" if case == "travel" else "here")] + ([voss(n), gen(n)] if case == "travel" else []))

    def test_nothing_a_view_is_for_goes_for_it_in_the_four_frames(self):
        for f in BF.FRAMES:
            self.frame(f)
            for case in FIVE + ("combat",):
                with self.subTest(case, frame=f):
                    was, got = self.show(case, None), self.show(case, self.scene_of(case))
                    self.assertEqual((got["low"], got["over"]), (was["low"], was["over"]))
                    self.sound(got)
                    self.assertTrue(got["word"])

    def test_the_users_frame_keeps_the_designs_readings_and_heights(self):
        def stays(case, more):                    # a reading that was there and stays: one that was not needs 48 px to spare (freeFit)
            self.show(case, None)
            return self.show(case, self.scene_of(case, more=more))
        self.show("now", None)                    # another view: the free blocks forget the room the last test left them
        for case, want in KEPT.items():
            got = stays(case, False)
            self.assertEqual(got["free"], want, case)
            places = 1 + len(got["rows"])
            if (case, places) in TALL:
                self.assertAlmostEqual(got["panel"][1], TALL[case, places], delta=2)
        got = stays("combat-foot", True)
        self.assertEqual(got["free"], ["Vitals"], "with a second job too")
        self.assertAlmostEqual(got["panel"][1], TALL["combat-foot", 2], delta=2)
        self.assertEqual(stays("combat", True)["free"], ["Weapons", "Warning lamps"])

    def test_with_no_job_the_halls_go_for_vitals(self):
        """On foot in a job's view with no contract: where Vitals stands without the panel's halls, it stands with them, the last hall first to go."""
        n, given = self.now, set()
        for tall in range(1920, 1000, -40):
            self.frame("P-off", tall)
            for case in tuple(v + "-none-foot" for v in JOB_VIEWS):
                with self.subTest(case, height=tall):
                    self.show(case, None)
                    bare = self.show(case, block(n, [w9(n, "here")], hall=[]))["free"]
                    self.show(case, None)
                    got = self.show(case, block(n, [w9(n, "here")]))
                    gone = [r["cut"] for r in got["halls"]]
                    self.assertEqual("Vitals" in got["free"], "Vitals" in bare)
                    self.assertEqual((gone, got["over"]), (sorted(gone), False))
                    self.assertEqual(got["hallsHead"] is None, all(gone), "the halls' head goes with the last")
                    if got["free"]:
                        given.add(sum(gone))
                    self.sound(got)
        self.assertTrue({0, 3} <= given, sorted(given))

    def test_the_order_things_go_in_as_the_room_shrinks(self):
        """From tall to short: the readings, the halls (the last first, their head with the last), the places, the panel."""
        n = self.now
        rows = [w9(n, "heading"), w9(n, "here", "dark", 5)] + [place(n, "Invented Farm %d" % i, "Town", "light", 9 + i, **why("job", "Invented job %d" % i, "m%d" % i)) for i in range(6)]
        seen = set()
        for tall in range(1920, 1000, -40):
            self.frame("P-off", tall)
            was, got = self.show("travel", None), self.show("travel", block(n, rows))
            hall, spot, panel = [r["cut"] for r in got["halls"]], [r["cut"] for r in got["rows"]], got["panel"] != "cut"
            with self.subTest(height=tall):
                self.assertEqual((hall, spot), (sorted(hall), sorted(spot)), "the last go first")
                self.assertTrue(not got["free"] or not any(hall + spot), "the readings before the halls")
                self.assertTrue(all(hall) or not any(spot), "the halls before the places")
                self.assertTrue(panel or all(spot + hall), "the places before the panel")
                self.assertEqual(got["more"] if panel else None, "+ %d more" % sum(spot) if any(spot) and panel else None)
                self.assertEqual(got["hallsHead"] is None, all(hall), "the halls' head goes with the last")
                self.assertEqual((got["low"], got["over"]), (was["low"], was["over"]))
                self.sound(got)
            seen.add((bool(got["free"]), sum(hall), bool(sum(spot)), panel))
        self.assertTrue({k[1] for k in seen} >= {0, 3} and {k[2] for k in seen} == {True, False} and len(seen) >= 4, sorted(seen))

    def test_the_panel_goes_before_the_jobs_last_lines(self):
        """A Combat job's partial-pay line stands at 6.6, right under the panel's 6.8: at the very height where one has to go, it is the panel."""
        view, m, seat = copy.deepcopy(self.cases["combat-some"])
        m["brief"]["expect"] = [{"kind": "partial", "text": "Pays a part for each invented generator", "tone": None, "name": None}]
        b, went = block(self.now, [w9(self.now, "here"), voss(self.now, "x", m["contract"]["id"])]), []
        with unittest.mock.patch.dict(self.cases, {"edge": (view, m, seat)}):
            for tall in range(1852, 1828, -2):
                self.frame("P-off", tall)
                got = self.show("edge", b)
                self.assertEqual((any(got["low"]), got["over"]), (False, False), tall)
                went.append(got["panel"] == "cut")
        self.assertEqual((went[0], went[-1], went), (False, True, sorted(went)), "it stands, and then it goes")

    def test_a_job_with_many_objectives(self):
        """More than the view can draw: the whole panel goes, the job loses nothing. A few less: "+N more" says what went."""
        n, said = self.now, {}
        for case in [v + how for v in JOB_VIEWS for how in ("-some", "-many")]:
            view = case.split("-")[0]
            b = block(n, [w9(n, "here"), voss(n, "Another title", self.cases[case][1]["contract"]["id"]), gen(n),
                          place(n, "Rusty Point Survey", "Unified Autonomous Region", "dark", 3, **why("job", "Recover the Stolen Prototype Shield Generators", "m-r"))])
            for f in BF.FRAMES:
                self.frame(f)
                with self.subTest(case, frame=f):
                    was, got = self.show(case, None), self.show(case, b)
                    said[case, f] = "cut" if got["panel"] == "cut" else got["more"]
                    cut = [r["cut"] for r in got["rows"]]
                    self.assertEqual((got["low"], got["over"]), (was["low"], was["over"]))
                    self.assertTrue(not got["free"] or not any(cut))
                    if got["panel"] == "cut":
                        self.assertTrue(all(cut))
                    else:
                        self.assertEqual((got["lead"]["name"], got["more"]), (SPINE, "+ %d more" % sum(cut) if any(cut) else None))
                    self.sound(got)
                    self.assertTrue(got["word"], "the strip's word never goes")
        self.assertEqual({c: said[c, "P-off"] for c in ("combat-some", "mission-some", "cargo-some", "combat-many", "mission-many", "cargo-many")},
                         {"combat-some": "+ 1 more", "mission-some": "+ 1 more", "cargo-some": "+ 2 more", "combat-many": "cut", "mission-many": "cut", "cargo-many": "cut"})


@F.NEEDS_EDGE
class Buttons(_Page):
    FIRST = ".day__ask .pbtn"

    def ready(self, **kw):
        n = self.now
        return self.show("travel", block(n, [w9(n, "here", m=3), voss(n)], ask=ask("sunset", "dark"), **kw))

    def toast(self):
        self.assertTrue(self.page.wait("!document.getElementById('toast').hidden && !document.querySelector('.day__ask [aria-busy]')", 5))
        return self.js("(() => { const t = document.getElementById('toast'), s = t.textContent; t.click(); return s; })()")

    def test_a_press_tells_it_once_and_the_next_message_says_noted(self):
        n = self.now
        for how in ("pointer", "double click", "Enter"):
            with self.subTest(how):
                self.assertEqual(self.ready()["ask"], ["[Sun is down]", "[It is dark]"])
                self.js("window.__day.sent = []")
                time.sleep(0.8)                                               # the page's own guard after a redraw
                if how == "Enter":
                    self.js("document.querySelector('%s').focus()" % self.FIRST)
                    self.key("Enter")
                else:
                    self.page.click(self.FIRST)
                    if how == "double click":
                        x, y = self.page.center(self.FIRST)
                        for kind in ("mousePressed", "mouseReleased"):
                            self.page.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 2})
                self.assertTrue(self.page.wait("window.__day.sent.length > 0", 5))
                time.sleep(0.3)
                self.assertEqual([json.loads(x) for x in self.js("window.__day.sent")], [{"saw": "sunset"}])
                self.assertEqual(self.js(READ)["ask"], ["[Sun is down]", "[It is dark]"], "the page notes nothing itself")
                told = n - 5 * MIN
                got = self.feed(block(n, [w9(n, "here", "dark", 5), voss(n)], ask=ask("sunset", "dark", sunset=told)))
                self.assertEqual(got["ask"], ["Noted, " + self.js("new Intl.DateTimeFormat('en-US', { hour: 'numeric', minute: '2-digit' }).format(new Date(%d))" % told), "[It is dark]"])
                self.assertEqual(self.js("document.querySelectorAll('.day__noted .i').length"), 1)
                time.sleep(0.8)                                               # until the page takes a change again

    def test_a_click_under_a_fresh_redraw_is_not_a_press(self):
        """A button that slides under a pointer which has just clicked there tells nothing; the same click a moment later does."""
        self.ready()
        x, y = self.page.center(self.FIRST)
        def click():
            for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
                self.page.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1})
        b = block(self.now, [w9(self.now, "here", m=3), voss(self.now)])
        self.feed(b)                                                          # nothing is asked: the click meets the bare head
        self.js("window.__day.sent = []")
        time.sleep(0.8)
        click()
        self.feed(dict(b, ask=ask("sunset", "dark")))
        click()
        self.page.pump(0.3)
        self.assertEqual(self.js("window.__day.sent"), [])
        time.sleep(0.8)
        click()
        self.assertTrue(self.page.wait("window.__day.sent.length === 1", 5))
        self.feed()
        time.sleep(0.8)

    def test_the_four_words_in_the_services_order(self):
        n = self.now
        got = self.show("now-foot", block(n, [w9(n, "here")], ask=ask("light", "sunrise", "dark", "sunset")))
        self.assertEqual(got["ask"], ["[It gets light]", "[Sun is up]", "[It is dark]", "[Sun is down]"])

    def test_a_refusal_is_said_and_the_button_is_back(self):
        busy, disk = "the service is busy reading the game log", "it could not be saved: press again in a moment"
        for answer, say in (([400, {"error": "nothing is asked here now"}], "Not taken: nothing is asked here now."), ([503, {"error": "the log is being caught up"}], "Not taken: " + busy + ". Try again in a moment."),
                            ([503, {"error": disk}], "Not taken: " + disk + "."), (None, "Not taken: the dashboard service did not answer. The daylight clock is unchanged.")):
            with self.subTest(say):
                self.ready()
                self.js("window.__day.answers = [%s]" % json.dumps(answer))
                time.sleep(0.8)
                self.page.click(self.FIRST)
                self.assertIn(say, self.toast())
                self.assertEqual(self.js(READ)["ask"], ["[Sun is down]", "[It is dark]"])
                self.js("window.__day.sent = []; window.__day.answers = [[200, { ok: true, had: false }]]")
                time.sleep(0.8)
                self.page.click(self.FIRST)                                   # it can be pressed again
                self.assertTrue(self.page.wait("window.__day.sent.length === 1", 5))
                self.feed()
                time.sleep(0.8)

    def test_the_service_gone(self):
        n = self.now
        before = self.ready()
        self.assertEqual(before["word"]["text"], "Light, 3 min left")
        at, edge = self.page.center(self.FIRST), "document.querySelector('.day__trust').getBoundingClientRect().right"
        stood = self.js(edge)
        for s in (60, 63):                                                    # neither a state nor a keepalive: the page says so
            self.js("window.__day.go(%d)" % (n + s * 1000))
        got = self.js(READ)
        self.assertTrue(self.js("document.body.classList.contains('is-offline')"))
        self.assertEqual((got["ask"], got["head"][1], got["trust"], self.js(edge)), ([], before["head"][1], before["trust"], stood), "the buttons are not drawn, their room stays")
        for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
            self.page.call("Input.dispatchMouseEvent", {"type": kind, "x": at[0], "y": at[1], "button": "left", "buttons": 1, "clickCount": 1})
        self.js("window.__day.go(%d)" % (n + 2 * MIN + 1000))
        got = self.js(READ)
        self.assertEqual((got["word"]["text"], got["lead"]["fig"], self.js("window.__day.sent")), ("Light, 1 min left", "1 min left", []), "the words go on counting")
        self.js("window.__day.stop()")
        self.assertTrue(self.page.wait("!document.body.classList.contains('is-offline')", 15))
        self.js("window.__trk.errs = []")


@F.NEEDS_EDGE
class Halls(_Page):
    ALL, CLOSE = ".day__all", ".day__close"
    FOCUS = "document.activeElement.className"
    LAST = r"""(() => { const c = document.querySelector('#layer .day__cols').getBoundingClientRect(), r = Array.from(document.querySelectorAll('#layer .day__row')).pop().getBoundingClientRect(),
      s = document.querySelector('#layer .day').getBoundingClientRect(), hh = document.querySelector('#layer .day__hh').getBoundingClientRect(), hd = document.querySelector('#layer .day__h').getBoundingClientRect(),
      top = document.elementFromPoint(hh.x + 20, hh.y + hh.height / 2), l = document.getElementById('layer').getBoundingClientRect();
      return { last: r.bottom <= c.bottom + 1 && r.bottom <= l.bottom, head: hd.top >= s.top && hh.top >= hd.bottom - 1 && hh.top < c.top + 2 && !!top.closest('.day__hh'), inside: s.bottom <= l.bottom + 1,
               scrolls: document.querySelector('#layer .day__cols').scrollHeight > document.querySelector('#layer .day__cols').clientHeight + 1 }; })()"""

    def setUp(self):
        super().setUp()
        self.show("travel", block(self.now, [w9(self.now, "heading"), voss(self.now)]))

    def tearDown(self):
        self.js("(() => { const b = document.querySelector('#layer .day__close'); if (b) b.click(); })()")
        super().tearDown()

    def open(self):
        time.sleep(0.05)
        self.page.click(self.ALL)
        got = self.js(READ)["layer"]
        self.assertEqual((got["kind"], got["label"], self.js(self.FOCUS + ".includes('day__close')")), ("halls", "Guild halls", True))
        return got

    def closed(self, back=True):
        self.assertIsNone(self.js(READ)["layer"])
        if back:
            self.assertTrue(self.js(self.FOCUS + ".includes('day__all')"), "the focus is back on the button")

    def test_all_25_opened_and_closed(self):
        self.js("window.__day.all = []")
        got = self.open()
        self.assertEqual([r["name"] for r in got["rows"]], [h[0] for h in HALLS[:12]] + [HALLS[i][0] for i in (12, 13)] + [h[0] for h in HALLS[14:]])
        self.assertEqual((got["rows"][0]["word"], got["rows"][24]["word"], got["rows"][0]["sub"]), ("Light, 66 min left", "Dark, light in 55 min", "Keystone Crest"))
        self.assertEqual({r["h"] for r in got["rows"]} , {got["rows"][0]["h"]})
        self.js("window.__day.go(%d)" % (self.now + 2 * MIN))
        self.assertEqual(self.js(READ)["layer"]["rows"][0]["word"], "Light, 64 min left", "its texts tick")
        self.js("window.__day.stop()")
        self.page.click(self.CLOSE)
        self.closed()
        self.open()
        self.key("Escape")
        self.closed()
        self.assertEqual([x for x in self.js("window.__day.all") if "catalog" in x or "POST" in x], [], "no catalog is loaded for it")

    def test_escape_does_one_thing(self):
        self.open()
        self.frame("P-on")
        self.js("document.getElementById('terminal').focus()")
        self.key("Escape")
        self.assertTrue(self.js(READ)["layer"], "the terminal's own key")
        self.js("document.querySelector('#layer .day__close').focus(); document.getElementById('settings').showModal()")
        self.key("Escape")
        self.assertEqual((self.js("document.getElementById('settings').open"), bool(self.js(READ)["layer"])), (False, True), "the pop-up's")
        self.page.click("#sw-more")
        self.key("Escape")
        self.assertEqual((self.js("document.getElementById('panel').hidden"), bool(self.js(READ)["layer"])), (True, True), "the desk panel's")
        self.key("Escape")
        self.closed()

    def test_what_happens_under_it(self):
        n = self.now
        self.open()
        got = self.show("combat-foot", self.job())
        self.assertEqual(got["layer"]["kind"], "halls", "another view under it leaves it open")
        self.js("window.__day.picks = false")
        self.assertEqual(self.feed()["layer"]["kind"], "halls", "it needs no picks")
        self.js("window.__day.picks = true")
        self.feed()
        for gone in (None, block(n, [w9(n, "here")], halls=[])):
            self.feed(self.job())
            self.js("(() => { const b = document.querySelector('.day__all'); if (document.getElementById('layer').hidden) b.click(); })()")
            self.assertTrue(self.js(READ)["layer"])
            self.feed(gone)
            self.closed(back=False)
        self.feed(self.job())
        self.assertIsNone(self.js(READ)["layer"], "it does not come back by itself")
        self.open()
        self.page.click("#sw-more")
        self.js("Array.from(document.querySelectorAll('#panel button')).find((b) => /^(Ore table|Pick ores)$/.test(b.textContent)).click()")
        self.assertEqual(self.js(READ)["layer"]["kind"], "table", "another table takes its place")
        self.js("Array.from(document.querySelectorAll('#layer button')).find((b) => b.textContent === 'Back').click()")
        self.assertIsNone(self.js(READ)["layer"])

    def test_the_wheel_brings_the_last_hall_with_the_terminal_shown(self):
        n = self.now
        for f, scrolls in (("P-on", True), ("L-on", True), ("L-off", None), ("P-off", False)):
            with self.subTest(f):
                self.frame(f)
                self.feed(block(n, [w9(n, "heading"), voss(n)]))
                self.js("document.querySelector('.day__all').click()")
                at = self.js(self.LAST)
                self.assertTrue(at["inside"] and at["head"], at)
                if scrolls is not None:
                    self.assertEqual(at["scrolls"], scrolls)
                x, y = self.page.center("#layer .day__cols")
                for _ in range(8):
                    self.page.call("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": x, "y": y, "deltaX": 0, "deltaY": 400})
                self.assertTrue(self.page.wait(self.LAST + ".last", 5), "the last hall is in sight")
                self.assertTrue(self.js(self.LAST)["head"], "the head and the half hours are still there")
                got = self.js(READ)
                self.assertEqual((got["overlap"], got["small"] >= 18, [c for c in got["cutText"] if c not in ("day__s", "day__trust")]), ([], True, []))
                y0 = self.js("document.querySelector('#layer .day__cols').scrollTop")
                for trust in ("worked_out", "checked"):                      # a message, and one that draws it again
                    self.feed(block(n, [w9(n, "heading"), voss(n)], trust))
                    self.assertEqual(self.js("document.querySelector('#layer .day__cols').scrollTop"), y0, "the scroll place is kept")
                self.assertTrue(self.js(self.FOCUS + ".includes('day__close')"))
                self.key("Escape")
        self.frame("L-off")
        self.js("document.querySelector('.day__all').click()")
        self.assertEqual(self.js("(() => { const x = Array.from(document.querySelectorAll('#layer .day__row'), (r) => Math.round(r.getBoundingClientRect().x)); return [new Set(x).size, Array.from(document.querySelectorAll('#layer .day__axis')).filter((a) => a.getClientRects().length).length]; })()"), [2, 2], "two columns, each with its half hours")


@unittest.skipUnless(os.environ.get("DAYLIGHT_CAPTURES"), "pictures only: DAYLIGHT_CAPTURES names their folder")
@F.NEEDS_EDGE
class Captures(_Page):
    """The design's pictures, by its names, and what was measured on each; the light look from a second service."""

    def shots(self, page, look=""):
        out, n = Path(os.environ["DAYLIGHT_CAPTURES"]), self.now
        out.mkdir(parents=True, exist_ok=True)
        both, noted = ask("sunset", "dark"), ask("sunset", "dark", sunset=n - MIN)
        one = lambda v: [w9(n, "here"), voss(n, "x", self.own(v))]
        two = lambda v: one(v) + [gen(n)]
        full = ("P-off", "P-on", "L-off", "L-on")
        many = lambda v: two(v) + [place(n, "Rusty Point Survey", "Unified Autonomous Region", "dark", 3, **why("job", "Recover the Stolen Prototype Shield Generators", "m-r"))]
        plans = [("travel-day", "travel", block(n, [w9(n, "heading"), voss(n), gen(n)]), full), ("combat-foot-here", "combat-foot", block(n, two("combat")), full)] + ([] if look else [
            ("now-foot-nojobs", "now-foot", block(n, [w9(n, "here")]), full), ("now-foot-hall", "now-foot", block(n, [w9(n, "here", m=11)], ask=both), full), ("combat-foot-onejob", "combat-foot", block(n, one("combat")), full),
            ("combat-foot-herenoted", "combat-foot", block(n, [w9(n, "here", "dark", 5)] + two("combat")[1:], ask=noted), full), ("mission-foot-here", "mission-foot", block(n, two("mission")), full),
            ("mission-foot-onejob", "mission-foot", block(n, one("mission")), full), ("cargo-foot-here", "cargo-foot", block(n, two("cargo")), full), ("cargo-foot-onejob", "cargo-foot", block(n, one("cargo")), full),
            ("combat-here", "combat", block(n, two("combat")), full), ("combat-foot-checked", "combat-foot", block(n, two("combat"), "checked", ask=both), full), ("combat-foot-doubtful", "combat-foot", block(n, two("combat"), "doubtful", ask=both), full),
            ("combat-foot-near", "combat-foot", block(n, [w9(n, "here"), self.camp(SPINE, "2.4 km, Keern Region", "x", self.own("combat")), gen(n)]), full), ("combat-some", "combat-some", block(n, many("combat")), full), ("cargo-some", "cargo-some", block(n, many("cargo")), full), ("combat-many", "combat-many", block(n, many("combat")), full), ("mission-many", "mission-many", block(n, many("mission")), full), ("cargo-many", "cargo-many", block(n, many("cargo")), full)])
        lines = []

        def take(tag):
            page.screenshot(out / (tag + ".png"))
            got = page.js(READ)
            lines.append(dict({k: got.get(k) for k in ("panel", "free", "small", "cutText", "overlap", "more", "boxes")}, tag=tag, rows=sum(not r["cut"] for r in got["rows"]), halls=sum(not r["cut"] for r in got["halls"])))
        for f in full:
            self.frame(f)
            for tag, case, b, frames in plans:
                self.show(case, None)                       # as the design's: a reading that was there stays while it fits
                self.show(case, b)
                time.sleep(0.1)
                take("%s%s_%s" % (tag, look, f))
            self.show("travel", plans[0][2])
            page.js("document.querySelector('.day__all').click()")
            take("halls-all%s_%s" % (look, f))
            page.js("(() => { const c = document.querySelector('#layer .day__cols'); c.scrollTop = c.scrollHeight; })()")
            take("halls-all-end%s_%s" % (look, f))
            page.js("document.querySelector('.day__close').click()")
        for f in ("P-off", "L-off"):
            self.frame(f)
            for tag, first, t in (("day", w9(n, "here"), "worked_out"), ("dusk", w9(n, "here", "dark", 6), "worked_out"), ("dark", w9(n, "here", "light", 31), "worked_out"), ("dawn", w9(n, "here", "sunrise", 4), "worked_out"),
                                  ("unchecked", w9(n, "here"), "unchecked"), ("doubtful", w9(n, "here"), "doubtful"), ("unknown", unknown(W9, "Prosperous Mission", **why("here")), "worked_out"), ("last", w9(n, "here", m=0), "worked_out"),
                                  ("long", dict(w9(n, "here"), name=LONG), "worked_out")):
                page.js("window.__day.where = %s" % json.dumps(first["name"]))
                self.show("now-foot", block(n, [first, voss(n)], t))
                take("strip-%s%s_%s" % (tag, look, f))
            page.js("window.__day.where = %s" % json.dumps(W9))
        with open(out / "measured.jsonl", "a", encoding="utf-8", newline="\n") as fh:
            fh.write("".join(json.dumps(x) + "\n" for x in lines))
        self.assertEqual([(x["tag"], x["overlap"], x["small"]) for x in lines if x["overlap"] or x["small"] < 18], [])

    def test_the_dark_look(self):
        self.shots(self.page)

    def test_the_light_look(self):
        page, ends = scene({"theme": {"appearance": "light"}})
        try:
            with unittest.mock.patch.object(_Page, "page", page):
                self.shots(page, "-light")
        finally:
            for f in reversed(ends):
                f()


if __name__ == "__main__":
    unittest.main()
