"""Now's place and law line from the game's own stream (plan T1009 stage B7, design T1012 D5): Now's key `where`.

- `OwnIsTodays`: a Now model with no `where`, or with a null one, draws the top row as the page did before this stage, in
  each branch of its place cell (and with a plan's next step, which has no place cell): the SHA-256 of `.now__place` and of
  the whole `.now__top`, and the row's box, in the portrait and the landscape frame, taken on the page before the first
  edit. The pinned values never change.
- `States`: each state of the design on foot and seated: the caption, the name, the system, the law line with its key, the
  jurisdiction, the armistice lamp and the CrimeStat mark in its tone, and what is absent. The stream's place wins over the
  log's; a change of `where` alone redraws the block.
- `NoPlaceFromTheLog`: with no place from the log and none picked, the stream's place is drawn in place of "Place not
  known" (the lead's ruling of Dec 18); without `where` the words and the way to pick one stay.
- `PickKeepsItsBlock`: a place picked by hand keeps its block, with no law line, whatever `where` says.
- `TextIsPlainText`: the three texts the game sent (`name`, `system`, `law.name`) are drawn as characters, never markup.
- `Frames`: every state on foot and seated in the four frames, at the design's regions: no text under 18 px, nothing past
  its box or the view, no law name cut where its line has room, the view never scrolling, and the top row's height: the
  law line's own beside the same model without one, and with a countdown beside it in landscape none.

Every value is invented. One service on run_a.log; skips without Edge. With `B7_CAPTURES` naming a folder the frames test
writes each capture there under the design's names (`place-lamps_P-off.png`, `place-lamps-seat_L-on.png`), and with
`B7_MEASURED` naming a file the measured figures.

Run: `python -m unittest discover -s dashboard/tests -p "test_page_where.py"`.
"""
import hashlib
import json
import os
import time
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_browser as T
import test_page_now_idle_lines as N

# `__wh.show(model, opt)`: Now drawn from `model` as if it came by itself; `opt.picks` the board's `picks` block (null: an
# older service's message with none), `opt.seat` the seated ship's readouts or none, `opt.strip` the strip's place words.
# "NOW+n" and "NOW-n" in the model are the page's clock plus or minus n ms.
WH_FEED = r"""
(() => {
  window.__wh = { show: async (model, opt) => {
    const g = window.__trk;
    const c = (g.last && JSON.parse(g.last).clock) || {};
    const now = typeof c.virtual === "number" ? c.virtual + (Date.now() - c.real) * (c.rate || 1) : Date.now();
    const m = JSON.parse(JSON.stringify(model), (k, v) => typeof v === "string" && /^NOW[+-][0-9]+$/.test(v) ? now + Number(v.slice(3)) : v);
    g.edit = (p) => {
      if (p.board) {
        p.board.view = Object.assign({}, p.board.view, { name: "now", picked: false, auto: "now", rule: "else" });
        p.board.model = JSON.parse(JSON.stringify(m));
        p.board.timers = [];
        p.board.alerts = [];
        p.board.strip = Object.assign({}, p.board.strip, { where: opt.strip });
        p.board.readouts = opt.seat;
        if (opt.picks) p.board.picks = Object.assign({}, p.board.picks || {}, opt.picks); else delete p.board.picks;
      }
      return p;
    };
    if (g.last && g.fn) g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) });
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  } };
})();
"""

# the place cell read back: each text, the marks with their icons and computed colors, and what is absent
READ = r"""
(() => {
  const p = document.querySelector("#view-host .now__place");
  if (!p) return null;
  const text = (sel) => { const n = p.querySelector(sel); return n ? n.textContent : null; };
  const title = (sel) => { const n = p.querySelector(sel); return n ? n.title : null; };
  const ink = (v) => { const s = document.createElement("span"); s.style.color = "var(" + v + ")"; p.appendChild(s);
                       const c = getComputedStyle(s).color; s.remove(); return c; };
  const cs = p.querySelector(".cs"), lamp = p.querySelector(".lamp"), line = p.querySelector(".place__law");
  return { caption: text(".cap"), name: text(".place__name"), nameTitle: title(".place__name"), subs: p.querySelectorAll(".place__sub").length,
           sub: text(".place__sub"), system: text(".place__sys"), systemTitle: title(".place__sys"), lines: p.querySelectorAll(".place__law").length,
           key: text(".place__law .qt-state__k"), law: text(".place__lawname"), lawTitle: title(".place__lawname"),
           order: line ? Array.from(line.children).map((n) => n.className.split(" ")[0]) : [],
           lamp: lamp ? { text: lamp.textContent, cls: lamp.className } : null,
           cs: cs ? { text: cs.textContent, cls: cs.className, icon: cs.querySelector("use").getAttribute("href"),
                      tone: getComputedStyle(cs).color === ink("--c-warn") ? "warn" : getComputedStyle(cs).color === ink("--c-bad") ? "bad" : "?" } : null,
           button: Array.from(p.querySelectorAll("button")).map((n) => n.textContent.trim()), tags: Array.from(p.querySelectorAll("img, script, b, i")).length,
           all: p.textContent, cells: document.querySelectorAll("#view-host .now__place").length };
})()
"""

# the view in a frame: the region, faults, the top row, and the parts of the law line
MEASURE = r"""
(() => {
  const v = document.getElementById("view"), host = document.getElementById("view-host");
  const vr = v.getBoundingClientRect(), vs = getComputedStyle(v);
  const inner = { left: vr.left + parseFloat(vs.paddingLeft), right: vr.right - parseFloat(vs.paddingRight) };
  const drawn = (n) => !!n && n.getClientRects().length > 0 && !n.closest(".is-cut");
  const name = (el) => (typeof el.className === "string" ? el.className : el.tagName) + ": " + el.textContent.trim().slice(0, 30);
  const past = [], small = [];
  let least = 999, right = 0;
  for (const el of host.querySelectorAll("*")) {
    if (el.closest("svg") || !drawn(el)) continue;
    if (Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim())) {
      const px = parseFloat(getComputedStyle(el).fontSize);
      least = Math.min(least, px);
      if (px < 17.99) small.push(name(el));
    }
    const b = el.getBoundingClientRect();
    right = Math.max(right, b.right - inner.right);
    if (b.width && (b.right > inner.right + 0.5 || b.left < inner.left - 0.5 || b.bottom > vr.bottom + 0.5)) past.push(name(el));
  }
  // inside the place cell: no part past the cell, and whether a text is shortened by its own box
  const cell = host.querySelector(".now__place"), cr = cell.getBoundingClientRect();
  for (const el of cell.querySelectorAll("*")) {
    if (el.closest("svg")) continue;
    const b = el.getBoundingClientRect();
    if (b.right > cr.right + 0.5 || b.left < cr.left - 0.5 || b.bottom > cr.bottom + 0.5) past.push("cell " + name(el));
  }
  const n = cell.querySelector(".place__name"), law = cell.querySelector(".place__lawname"), line = cell.querySelector(".place__law");
  const top = host.querySelector(".now__top").getBoundingClientRect();
  const px = (x) => Math.round(x * 10) / 10;
  // the law line's rows: its parts' centers, a new row where one is more than 12 px under the one before
  const mids = line ? Array.from(line.children).map((k) => { const b = k.getBoundingClientRect(); return (b.top + b.bottom) / 2; }).sort((a, b) => a - b) : [];
  const rows = mids.filter((y, i) => !i || y - mids[i - 1] > 12).length;
  return { region: [Math.round(vr.width), Math.round(vr.height)], past: past, small: small, least: least, right: px(right),
           scrolls: v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1,
           room: px(vr.bottom - Math.max(...Array.from(host.children).filter(drawn).map((k) => k.getBoundingClientRect().bottom))),
           name: { px: parseFloat(getComputedStyle(n).fontSize), lines: Math.round(n.clientHeight / parseFloat(getComputedStyle(n).lineHeight)),
                   cut: n.dataset.cutText !== undefined, over: px(n.scrollHeight - n.clientHeight) },
           law: law ? { cut: law.scrollWidth > law.clientWidth, w: law.clientWidth, of: law.scrollWidth } : null, lawRows: rows,
           cell: [px(cr.width), px(cr.height)], top: px(top.height), line: line ? px(line.getBoundingClientRect().height) : 0,
           gone: Array.from(host.querySelectorAll("[data-cut].is-cut")).map((k) => k.className) };
})()
"""

LOG = "Example Port"                                                                # the log's place
STRIP = {"icon": "pin", "text": "Example Harbor"}
SYS = "Stanton system"
LONG_NAME = "Invented Orbital Logistics Hub Delta Seven Outp\u2026"                       # 48 characters, as the model cuts them
LONG_LAW = "Invented Regional Security Authority Of Delta Z\u2026"
CS2, CS5 = {"text": "CrimeStat 2", "tone": "warn"}, {"text": "CrimeStat 5", "tone": "bad"}
PICK = {"place": {"spot": "somewhere", "name": "Somewhere", "system": "Pyro", "from": "pick", "text": None}}
NOPLACE = {"place": None}
# a seated ship's readouts (STATE.md's example, every figure invented)
SEAT = {"stale": False, "verified": False, "balance": "1,234,567",
        "ship": {"fuel": {"text": "99%", "fill": 0.9964, "tone": None}, "qt_fuel": {"text": "80%", "fill": 0.8, "tone": None},
                 "speed": {"text": "187", "unit": "m/s"}, "gear": {"text": "Up", "tone": None}, "vtol": None,
                 "flight": {"text": "Coupled", "tone": None}, "lights": {"text": "On", "tone": None},
                 "lamp": {"text": "Off", "tone": None}, "mode": {"text": "SCM", "master": "SCM", "operator": None},
                 "power": [{"label": "Main", "on": True}, {"label": "Wpn", "on": True}, {"label": "Thr", "on": True},
                           {"label": "Shd", "on": False}], "decoys": "48", "noise": "5"}}
TIMER = {"id": "t1", "kind": "refinery", "label": "Example ore", "where": "Example Refinery Station", "where_short": "ERS",
         "text": "ready at 4:54 PM", "state": "running", "started_ms": "NOW-1800000", "ready_ms": "NOW+2530000", "source": "log"}
MISSING = object()


def law(name="Invented Law", armistice=False, crime=None):
    return {"name": name, "armistice": armistice, "crime": crime}


def where(name="Invented Outpost", system=SYS, of=MISSING):
    return {"name": name, "system": system, "law": law() if of is MISSING else of}


def now(wh=MISSING, loc=LOG, timer=False, **extra):
    """A Now model with the log's place `loc` (None: the log knows none) and `wh` its key `where` (MISSING: no such key)."""
    m = {"view": "now", "next": None, "steps": [], "location": {"code": "X", "name": loc, "short": loc, "body": "Example Moon"} if loc else None,
         "timer": TIMER if timer else None, "here": None, "materials": None, "contract": None, "notes": [], "picked": None, "crafts": None,
         "health": None}
    if wh is not MISSING:
        m["where"] = wh
    m.update(extra)
    return m


# the design's states (its captures' names), each the key `where`
STATES = {
    "main": where(),
    "lamps": where("Invented Station", of=law(armistice=True, crime=CS2)),
    "high": where(of=law(crime=CS5)),
    "longest": where(LONG_NAME, "Invented Sys system", law(LONG_LAW, True, CS2)),
    "nolaw": where(system="Pyro system", of=law(None, True, None)),
    "nolaw-cs": where(of=law(None, False, CS2)),
    "lawless": where(of=None),
    "nosystem": where(system=None),
    "differ": where(),
    "empty": None,
    "stale": None,
}
FRAMES = (("P-on", 1080, 1920, "on"), ("P-off", 1080, 1920, "off"), ("L-on", 1920, 1080, "on"), ("L-off", 1920, 1080, "off"))
# the design's regions (px high, from its measured.jsonl): on foot, and under a seated ship's band
REGIONS = {"foot": {"P-on": 984, "P-off": 1464, "L-on": 865, "L-off": 865}, "seat": {"P-on": 887, "P-off": 1367, "L-on": 812, "L-off": 812}}

_SHARED = {}


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class WherePage(unittest.TestCase):
    """One service and one browser for the file's classes, stopped with the module."""

    @classmethod
    def setUpClass(cls):
        if "page" not in _SHARED:
            scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z")
            unittest.addModuleCleanup(scene.stop)
            scene.start()
            edge = T.Edge(T.find_edge())
            unittest.addModuleCleanup(edge.close)
            page = edge.new_page(scene.url, before=(T.GUARD, T.TRK_FEED, WH_FEED))
            unittest.addModuleCleanup(page.close)
            page.call("Page.bringToFront")
            if not page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
                raise AssertionError("the page drew nothing")
            unittest.addModuleCleanup(_SHARED.clear)
            _SHARED["page"] = page
        cls.page = _SHARED["page"]

    def setUp(self):
        self.page.call("Page.reload")
        self.assertTrue(self.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk && !!window.__trk.last", 20))
        self.js("window.__trk.errs = []")
        self.frame("P-off")

    def tearDown(self):
        self.assertEqual(self.js("window.__trk.errs"), [], "no error on the page")
        self.assertEqual(self.js("window.__guard.markup"), [], "no markup from text")
        self.assertEqual(self.js("window.__guard.csp"), [], "nothing the page's policy refused")

    def js(self, s):
        return self.page.js(s)

    def show(self, m, picks=NOPLACE, seat=False, strip=STRIP):
        self.page.js("window.__wh.show(%s, %s)" % (json.dumps(m), json.dumps({"picks": picks, "seat": SEAT if seat else None, "strip": strip})))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--now'", 10), "Now is drawn")
        time.sleep(0.2)

    def read(self, m, **kw):
        self.show(m, **kw)
        return self.js(READ)

    def frame(self, frame, want=None):
        """The window of `frame`, as tall as gives a view region `want` px high (its own height without one); the region."""
        _, w, hh, term = next(f for f in FRAMES if f[0] == frame)
        self.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        got = None
        for _ in range(8 if want else 1):
            self.page.size(w, hh)
            time.sleep(0.25)
            got = self.js("(() => { const r = document.getElementById('view').getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; })()")
            if not want or got[1] == want:
                return got
            hh += want - got[1]
        return got


# the top row on the page before this stage's first edit (main at 12d4c6c), pinned: (the place cell, the top row), and the box
OWN = {
    "log": (dict(), dict(picks=NOPLACE)),
    "log, an older service": (dict(), dict(picks=None)),
    "picked by hand": (dict(loc=None), dict(picks=PICK)),
    "no place, a way to pick one": (dict(loc=None), dict(picks=NOPLACE)),
    "the strip's words": (dict(loc=None), dict(picks=None)),
    "nothing known": (dict(loc=None), dict(picks=None, strip={"icon": "pin", "text": None})),
    "a plan's next step": (dict(next="Example step: go to Example Port"), dict(picks=NOPLACE)),
}
PINNED = {
    "log | P-off":
        ("821d0711304616152c26dbd9d67cd3d94120aaf45dee364dfa63670e26ab0782", "519f9eb19a956a2576aed9d42f4d9d7a0fd9bd53bce25207a39a27144e0a7f87", [36, 177, 1008, 201]),
    "log, an older service | P-off":
        ("821d0711304616152c26dbd9d67cd3d94120aaf45dee364dfa63670e26ab0782", "519f9eb19a956a2576aed9d42f4d9d7a0fd9bd53bce25207a39a27144e0a7f87", [36, 177, 1008, 201]),
    "picked by hand | P-off":
        ("43382cc603223a287ffd983a8c6edc731e6184cde48a7f00c404983047cef510", "5e2418392d0532c968eab9e185f530541ee1dc17859443821c9814656c8df67f", [36, 177, 1008, 201]),
    "no place, a way to pick one | P-off":
        ("55c6f70730ed6a2526b7875cea3f3bed0875a96788c2fd77d2360770b0300c4b", "2c248559f579368978fde4ce1ed1cb0eb7f008711cba32a985428025b5892a24", [36, 177, 1008, 214]),
    "the strip's words | P-off":
        ("1bdc1128ed1b95a29dc930a7af78883cc26c898727ba444d766e314af27548f7", "33d4f1a7d388635b23eece6b71148a450068ae8bc793084912935ed006af13dd", [36, 177, 1008, 158]),
    "nothing known | P-off":
        ("562210cfba2c5ea9f05335aa71b62846e3d36fad6cc6bfcdb063b27328e86dca", "ca5bcfa875cf31264f73e803d00220294165abb9fc60dd34c51c57431f6b1870", [36, 177, 1008, 158]),
    "a plan's next step | P-off":
        (None, "d0419d939058c34fa44206a976679359d6073c76eb2f54a756fe70647f87cd62", [36, 177, 1008, 100]),
    "log | L-off":
        ("7e0ec3116e44398047a08247716d284193fb7c32f352f5942c71be99fb88eef5", "fba9a9f6028b9a02a10ed2befc962d28418efcdef47fa352e765cb9b94fca40b", [40, 108, 1840, 142]),
    "log, an older service | L-off":
        ("7e0ec3116e44398047a08247716d284193fb7c32f352f5942c71be99fb88eef5", "fba9a9f6028b9a02a10ed2befc962d28418efcdef47fa352e765cb9b94fca40b", [40, 108, 1840, 142]),
    "picked by hand | L-off":
        ("ceb73b5dfc9135adf3c204af07e8d55c09dd3a4bda0b42a55a431e71a6348e00", "718efbe7ffec9c8628aa0227a70fa9af63f36afb0855f971f85476b46075dbfc", [40, 108, 1840, 142]),
    "no place, a way to pick one | L-off":
        ("ca0b07d23264431a5cd8d34437f6dbff20fe21adc95b052e53a8f6195bb45acb", "54266e577489ecea69b882fafa2db3cc3d19d6387bff86c3d478301fe6ec686f", [40, 108, 1840, 159]),
    "the strip's words | L-off":
        ("2de518ecb02f7ff7cc45b05fc982e458cabede7bbf43f6215f8bf082b6712c3b", "65d375698e41e72b174aedef04b2fa35e64c5033f46f905609a525b8807669f6", [40, 108, 1840, 103]),
    "nothing known | L-off":
        ("7e27281b215724d12eba4ff265679c18a0d4abefad41341ca7e13372cf4f10d5", "7032e8ead07f14b5ec6c0555684fdb94307342c9d46e450f4a60bc9730c6d1b9", [40, 108, 1840, 103]),
    "a plan's next step | L-off":
        (None, "f8cb58633eddca4ca0ceb1f6002d65578d321fe89db9f0cc0d4dce13d32f0b6a", [40, 108, 1840, 78]),
}
TOP = r"""
(() => {
  const n = document.querySelector("#view-host .now__top"), p = n.querySelector(".now__place"), r = n.getBoundingClientRect();
  return { place: p ? p.outerHTML : null, top: n.outerHTML, box: [r.x, r.y, r.width, r.height].map(Math.round) };
})()
"""


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest() if text is not None else None


class OwnIsTodays(WherePage):

    def test_the_top_row_is_the_pages_before_this_stage(self):
        for frame in ("P-off", "L-off"):
            self.frame(frame)
            for case, (m, opt) in OWN.items():
                for kind, wh in (("no key", MISSING), ("null", None)):
                    with self.subTest(case=case, frame=frame, where=kind):
                        self.show(now(wh, **m), **opt)
                        r = self.js(TOP)
                        self.assertNotIn("place__law", r["top"])
                        self.assertEqual((digest(r["place"]), digest(r["top"]), r["box"]), PINNED["%s | %s" % (case, frame)])


def texts(r):
    """What the place cell says and shows, part by part (READ's answer without the titles)."""
    return (r["caption"], r["name"], r["system"], r["key"], r["law"], r["lamp"] and r["lamp"]["text"], r["cs"] and r["cs"]["text"])


class States(WherePage):
    """The brief's table, each row on foot and in a seat: the block is the same, and no second place cell is drawn."""

    def both(self, m, **kw):
        foot = self.read(m, **kw)
        seat = self.read(m, seat=True, **kw)
        self.assertTrue(self.js("!document.getElementById('band').hidden"), "the seated twin has the ship's band")
        self.assertEqual(seat, foot, "seated, the same block")
        self.assertEqual(foot["cells"], 1)
        return foot

    def test_main(self):
        r = self.both(now(STATES["main"]))
        self.assertEqual(texts(r), ("You are at", "Invented Outpost", "Stanton system", "Law", "Invented Law", None, None))
        self.assertEqual(r["order"], ["qt-state__k", "place__lawname"])
        self.assertEqual((r["nameTitle"], r["systemTitle"], r["lawTitle"]), ("Invented Outpost", "Stanton system", "Invented Law"))
        self.assertEqual((r["subs"], r["lines"], r["button"]), (1, 1, []))
        self.assertNotIn("Near", r["all"], "the log's body is not drawn under the stream's place")

    def test_lamps(self):
        r = self.both(now(STATES["lamps"]))
        self.assertEqual(texts(r), ("You are at", "Invented Station", "Stanton system", "Law", "Invented Law", "Armistice", "CrimeStat 2"))
        self.assertEqual(r["order"], ["qt-state__k", "place__lawname", "lamp", "cs"], "the key, the name, the lamp, the mark")
        self.assertEqual(r["lamp"]["cls"], "lamp", "lit")
        self.assertEqual((r["cs"]["cls"], r["cs"]["icon"], r["cs"]["tone"]), ("cs cs--warn", "#i-warn", "warn"), "amber, the triangle")

    def test_a_high_crimestat(self):
        r = self.both(now(STATES["high"]))
        self.assertEqual((r["cs"]["text"], r["cs"]["cls"], r["cs"]["icon"], r["cs"]["tone"]), ("CrimeStat 5", "cs cs--bad", "#i-stop", "bad"))
        self.assertIsNone(r["lamp"])

    def test_longest(self):
        r = self.both(now(STATES["longest"]))
        self.assertEqual((len(r["name"]), len(r["law"])), (48, 48))
        self.assertEqual((r["name"], r["nameTitle"], r["law"], r["lawTitle"]), (LONG_NAME, LONG_NAME, LONG_LAW, LONG_LAW), "each whole in its title")

    def test_no_law_name(self):
        r = self.both(now(STATES["nolaw"]))
        self.assertEqual(texts(r), ("You are at", "Invented Outpost", "Pyro system", None, None, "Armistice", None), "no key without a name")
        self.assertEqual(r["order"], ["lamp"])
        r = self.both(now(STATES["nolaw-cs"]))
        self.assertEqual((r["order"], r["cs"]["text"]), (["cs"], "CrimeStat 2"))

    def test_no_law_at_all(self):
        r = self.both(now(STATES["lawless"]))
        self.assertEqual(texts(r), ("You are at", "Invented Outpost", "Stanton system", None, None, None, None))
        self.assertEqual(r["lines"], 0, "no line")
        self.assertEqual(self.both(now(where(of=law(None, False, None))))["lines"], 0, "a law block with nothing in it is no line either")

    def test_no_system(self):
        r = self.both(now(STATES["nosystem"]))
        self.assertEqual((r["system"], r["subs"], r["law"]), (None, 0, "Invented Law"), "no system line")

    def test_the_stream_wins_where_they_differ(self):
        r = self.both(now(STATES["differ"], loc=LOG))
        self.assertEqual(r["name"], "Invented Outpost")
        self.assertNotIn(LOG, r["all"], "the log's place is not drawn")

    def test_empty_and_stale_are_the_logs_block(self):
        for state in ("empty", "stale"):
            r = self.both(now(STATES[state]))
            self.assertEqual((r["caption"], r["name"], r["sub"], r["system"], r["lines"]), ("You are at", LOG, "Near Example Moon", None, 0), state)

    def test_a_change_of_where_alone_redraws(self):
        self.assertEqual(self.read(now(STATES["main"]))["lamp"], None)
        r = self.read(now(where(of=law(armistice=True, crime=CS5))))
        self.assertEqual((r["lamp"]["text"], r["cs"]["text"]), ("Armistice", "CrimeStat 5"))
        self.assertEqual(self.read(now(None))["name"], LOG, "and the log's place comes back")


class NoPlaceFromTheLog(WherePage):
    """The lead's ruling of Dec 18 on T1036: "Place not known" only while the stream names no place either."""

    def test_the_streams_place_is_drawn(self):
        for picks in (NOPLACE, {"place": dict(PICK["place"], name=None)}, None):
            r = self.read(now(STATES["lamps"], loc=None), picks=picks)
            self.assertEqual(texts(r), ("You are at", "Invented Station", "Stanton system", "Law", "Invented Law", "Armistice", "CrimeStat 2"), picks)
            self.assertEqual(r["button"], [], "nothing to pick")

    def test_without_where_the_words_and_the_button_stay(self):
        for wh in (MISSING, None):
            r = self.read(now(wh, loc=None))
            self.assertEqual((r["caption"], r["name"], r["button"], r["lines"]), ("Place", "Place not known", ["Pick a place"], 0))


class PickKeepsItsBlock(WherePage):

    def test_a_place_picked_by_hand(self):
        self.show(now(MISSING, loc=None), picks=PICK)
        today = self.js(TOP)
        self.show(now(STATES["lamps"], loc=None), picks=PICK)
        self.assertEqual(self.js(TOP), today, "today's block, byte for byte")
        r = self.js(READ)
        self.assertEqual((r["caption"], r["name"], r["sub"], r["lines"], r["lamp"], r["cs"]), ("Place", "Somewhere", "Pyro \u00b7 picked by hand", 0, None, None))

    def test_a_plans_next_step_has_no_place(self):
        self.show(now(STATES["lamps"], next="Example step: go to Example Port"))
        self.assertIsNone(self.js(READ), "the next step leads, as before")


class TextIsPlainText(WherePage):

    def test_markup_is_characters(self):
        for text in ("<img src=x onerror=alert(1)>", "<b>bold</b> &amp; <script>1</script>", "&amp;&lt;i&gt;"):
            with self.subTest(text=text):
                r = self.read(now(where(text, text + " system", law(text))))
                self.assertEqual((r["name"], r["system"], r["law"]), (text, text + " system", text))
                self.assertEqual((r["nameTitle"], r["systemTitle"], r["lawTitle"]), (text, text + " system", text))
                self.assertEqual(r["tags"], 0, "no element made from it")


class Frames(WherePage):
    """Each state in the four frames at the design's regions, on foot and under a seated ship's band."""

    def test_the_frames(self):
        caps, measured = os.environ.get("B7_CAPTURES"), os.environ.get("B7_MEASURED")
        out = []
        for state, wh in STATES.items():
            for kind in ("foot", "seat"):
                for frame, _, _, _ in FRAMES:
                    with self.subTest(state=state, kind=kind, frame=frame):
                        m, seat, want = now(wh), kind == "seat", REGIONS[kind][frame]
                        self.show(m, seat=seat)
                        self.assertEqual(self.frame(frame, want)[1], want, "the region")
                        time.sleep(0.25)
                        r = self.js(MEASURE)
                        if caps:
                            Path(caps).mkdir(parents=True, exist_ok=True)
                            self.page.screenshot(str(Path(caps) / ("place-%s%s_%s.png" % (state, "-seat" if seat else "", frame))))
                        # the same place with no law line: what the line adds to the row
                        bare = None
                        if wh and wh["law"]:
                            self.show(now(dict(wh, law=None)), seat=seat)
                            bare = self.js(MEASURE)
                        out.append("%s %s %s region %s least %s right %s room %s name %s law %s rows %d top %s line %s bare %s"
                                   % (state, kind, frame, r["region"], r["least"], r["right"], r["room"], r["name"], r["law"], r["lawRows"],
                                      r["top"], r["line"], bare and bare["top"]))
                        self.assertEqual(r["small"], [], "nothing under 18 px")
                        self.assertEqual(r["past"], [], "nothing past its box")
                        self.assertFalse(r["scrolls"], "the view never scrolls")
                        self.assertEqual(r["gone"], [], "nothing given way")
                        self.assertFalse(r["name"]["cut"], "the place's name whole")
                        self.assertLessEqual(r["name"]["lines"], 2)
                        self.assertFalse(r["law"] and r["law"]["cut"], "the law's name whole")
                        self.assertEqual(r["lawRows"], 1 if bare else 0, "the law line on one line")
                        if bare:
                            # 12 px above it (--s-3) and one line of text
                            self.assertAlmostEqual(r["top"] - bare["top"], r["line"] + 12, delta=0.6, msg="the row grows by its law line alone")
        if measured:
            Path(measured).write_text("\n".join(out) + "\n", encoding="utf-8")

    def test_beside_a_countdown(self):
        """With a countdown the row has two columns everywhere but the portrait page with the terminal off, and the countdown
        is the taller one: the law line moves nothing there, and the longest texts (the name and the line each on two rows
        in the narrow column) add under 5 px. In P-off the two stand under each other, and the row grows by the line."""
        out = []
        for state in ("lamps", "longest"):
            for frame, _, _, _ in FRAMES:
                with self.subTest(state=state, frame=frame):
                    self.show(now(STATES[state], timer=True))
                    self.assertEqual(self.frame(frame, REGIONS["foot"][frame])[1], REGIONS["foot"][frame])
                    time.sleep(0.25)
                    r = self.js(MEASURE)
                    self.show(now(dict(STATES[state], law=None), timer=True))
                    bare = self.js(MEASURE)
                    out.append("timer %s %s cell %s name %s law %s rows %d top %s line %s bare %s room %s" % (state, frame, r["cell"], r["name"],
                               r["law"], r["lawRows"], r["top"], r["line"], bare["top"], r["room"]))
                    self.assertEqual((r["small"], r["past"], r["scrolls"], r["gone"]), ([], [], False, []))
                    self.assertFalse(r["name"]["cut"] or r["law"]["cut"], "both names whole")
                    grown = r["top"] - bare["top"]
                    if frame == "P-off":
                        self.assertAlmostEqual(grown, r["line"] + 12, delta=0.6)
                    elif state == "lamps":
                        self.assertEqual(grown, 0, "the top row's height")
                    else:
                        self.assertLess(grown, 5)
        if os.environ.get("B7_MEASURED"):
            Path(os.environ["B7_MEASURED"] + ".timer").write_text("\n".join(out) + "\n", encoding="utf-8")

    def test_the_fullest_now(self):
        """The fullest Now of test_page_now_idle_lines (an injury, the contract, a countdown, Here, Picked, craft lines)
        under the longest place: the place cell whole, the view not scrolling, and what gave way in the fit's own order."""
        out = []
        for kind in ("foot", "seat"):
            for frame, _, _, _ in FRAMES:
                with self.subTest(kind=kind, frame=frame):
                    full = lambda wh: N.now(N.CR, health=N.HEALTH, contract=True, timer=True, here=True, where=wh)
                    want = REGIONS[kind][frame]
                    self.show(full(STATES["longest"]), seat=kind == "seat")
                    self.assertEqual(self.frame(frame, want)[1], want)
                    time.sleep(0.25)
                    r = self.js(MEASURE)
                    self.show(full(None), seat=kind == "seat")
                    today = self.js(MEASURE)
                    out.append("full %s %s room %s gone %s | today room %s gone %s" % (kind, frame, r["room"], r["gone"], today["room"], today["gone"]))
                    self.assertEqual((r["small"], r["past"], r["scrolls"]), ([], [], False))
                    self.assertFalse(r["name"]["cut"] or r["law"]["cut"], "the place and the law whole")
                    self.assertEqual([x for x in r["gone"] if "now__health" in x or "now__contract" in x], [], "the injury and the contract stand")
        if os.environ.get("B7_MEASURED"):
            Path(os.environ["B7_MEASURED"] + ".full").write_text("\n".join(out) + "\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
