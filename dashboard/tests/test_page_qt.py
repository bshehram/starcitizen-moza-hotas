"""Stage B3 of plan T1009 (design T1012 D1): Travel's quantum part in the "Heading to" frame, drawn from the model's
`qt` key (STATE.md, "`travel`"), which only Star Citizen 5.0's stream gives.

- `OwnIsTodays`: without `qt`, with `qt` null and with a `qt` that is no object the frame is the one drawn before this
  stage: the SHA-256 of `.dest`'s markup, pinned on the page as it was before the stage's first edit. Never change a pin.
- `TheModelsOwn`: the models drawn here are what `views._qt` makes of a reading (no browser).
- `States`: each state's line, right column, meters, figure, distance and note. Since T1048 the two meters stand while the
  drive spools or calibrates, as the model gives them, and the jump starting keeps the clock.
- `NameRule`: the stream's name leads, else the log's; the log's lines stay under it, and with no target in the log the
  stream's name stands alone.
- `Stale`: the frame's parts at .45 and "No new readings" with the triangle at its foot, and neither without `stale`.
- `TextIsPlainText`: the game's name for the target goes to the page as text, and into no attribute but `title`.
- `Frames`: every state in the four frames (portrait 1080x1920 and landscape 1920x1080, the terminal off and on): no text
  under 18 px, nothing past its box, the view never scrolling, the frame whole; the longest state also over a full Travel.

Every model is invented. One service on run_a.log with the page's clock held still, one browser for the file; skips
without Edge. With `B3_CAPTURES` naming a folder the frames test writes each capture there as the design names its own
(`qt-travel_P-off.png`), and with `B3_MEASURED` naming a file the measured figures.

Run: `python -m unittest discover -s dashboard/tests -p "test_page_qt.py"`.
"""
import copy
import hashlib
import json
import os
import time
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_browser as T
from scdash import views

# `__qt.show(model, seat)`: Travel drawn from `model` as if it came by itself, with the board's readings `seat`, and the
# page's clock held at one moment (rate 0), so the count-up reads the same at any time; "NOW-n" is that moment less n ms
QT_FEED = r"""
(() => {
  const AT = Date.UTC(2026, 11, 18, 20, 30, 0);
  const frames = () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  window.__qt = { show: async (model, seat) => {
    const g = window.__trk;
    const m = JSON.stringify(model, (k, v) => typeof v === "string" && /^NOW-[0-9]+$/.test(v) ? AT - Number(v.slice(4)) : v);
    g.edit = (p) => {
      p.clock = Object.assign({}, p.clock, { rate: 0, real: 0, virtual: AT });
      if (p.board) {
        p.board.view = Object.assign({}, p.board.view, { name: "travel", picked: false, auto: "travel" });
        p.board.model = JSON.parse(m);
        p.board.readouts = JSON.parse(JSON.stringify(seat));
        p.board.alerts = [];
      }
      return p;
    };
    if (g.last && g.fn) g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) });
    await frames();
    await frames();
  } };
})();
"""

# the frame as drawn: its texts, the colors beside the tokens they should be, the meters, the parts' opacity
READ = r"""
(() => {
  const d = document.querySelector("#view-host .dest");
  if (!d) return null;
  const q = (s) => d.querySelector(s), txt = (s) => q(s) ? q(s).textContent : null;
  const token = {}, probe = document.createElement("i");
  d.appendChild(probe);
  for (const k of ["accent", "text", "text-2", "text-3", "warn", "bad", "ok"]) {
    probe.style.color = "var(--c-" + k + ")";
    token[getComputedStyle(probe).color] = k;
  }
  probe.remove();
  const color = (n) => n ? token[getComputedStyle(n).color] || getComputedStyle(n).color : null;
  const clock = q(".dest__clock"), qtc = q(".qtc"), key = q(".stale-key"), line = q(".qt-state");
  const vs = qtc ? Array.from(qtc.querySelectorAll(".qtc__v")) : [], ms = qtc ? Array.from(qtc.querySelectorAll(".meter")) : [];
  const t4 = (() => { probe.style.fontSize = "var(--t-4xl)"; d.appendChild(probe); const x = parseFloat(getComputedStyle(probe).fontSize); probe.remove(); return x; })();
  return {
    name: txt(".dest__name"), title: q(".dest__name") ? q(".dest__name").title : null, sub: txt(".dest__sub"), via: txt(".dest__via"),
    none: !!q(".dest__name--none"), warn: txt(".dest__warn"),
    line: line ? { k: txt(".qt-state__k"), w: txt(".qt-state__w"), color: color(q(".qt-state__w")), busy: line.classList.contains("qt-state--busy"),
                   note: txt(".qt-state__t") } : null,
    clock: clock ? { cap: clock.querySelector(".cap").textContent, fig: txt(".dest__fig"), color: color(q(".dest__fig")),
                     eta: !!q(".dest__fig--eta"), big: parseFloat(getComputedStyle(q(".dest__fig")).fontSize) === t4,
                     since: txt(".dest__since"), dist: txt(".dest__dist"), distColor: color(q(".dest__dist")) } : null,
    qtc: qtc ? { cap: qtc.querySelector(".cap").textContent, rows: Array.from(qtc.querySelectorAll(".qtc__k")).map((k, i) => [
                   k.textContent, ms[i].style.getPropertyValue("--v"), ms[i].classList.contains("meter--live"),
                   Math.round(ms[i].firstElementChild.getBoundingClientRect().width / ms[i].getBoundingClientRect().width * 100) / 100,
                   vs[i].textContent, color(vs[i])]) } : null,
    stale: key ? { text: key.textContent, icon: key.querySelector("use").getAttribute("href"), opacity: getComputedStyle(key).opacity } : null,
    opacity: { main: getComputedStyle(q(".dest__main")).opacity, clock: clock ? getComputedStyle(clock).opacity : null,
               qtc: qtc ? getComputedStyle(qtc).opacity : null, dest: getComputedStyle(d).opacity },
    q: (d.textContent.match(/\?/g) || []).length };
})()
"""

# the view in a frame: what is too small (the rig controls' own type steps, `step`, aside: DECISIONS PG-14), past its box
# or clipped, the scroll, and the frame's place and wholeness
MEASURE = r"""
(() => {
  const v = document.getElementById("view"), host = document.getElementById("view-host"), d = host.querySelector(".dest");
  const drawn = (n) => !!n && n.getClientRects().length > 0 && !n.closest(".is-cut");
  const vr = v.getBoundingClientRect(), cs = getComputedStyle(v), dr = d.getBoundingClientRect(), dcs = getComputedStyle(d);
  const inner = { left: vr.left + parseFloat(cs.paddingLeft), right: vr.right - parseFloat(cs.paddingRight) };
  const din = { left: dr.left + parseFloat(dcs.paddingLeft), right: dr.right - parseFloat(dcs.paddingRight), top: dr.top, bottom: dr.bottom - parseFloat(dcs.paddingBottom) };
  const past = [], small = [], clipped = [];
  const name = (el) => (typeof el.className === "string" ? el.className : el.tagName) + ": " + el.textContent.trim().slice(0, 30);
  let least = 999, room = 999;
  for (const el of host.querySelectorAll("*")) {
    if (el.closest("svg") || !drawn(el)) continue;
    const texts = Array.from(el.childNodes).filter((n) => n.nodeType === 3 && n.textContent.trim());
    const fs = parseFloat(getComputedStyle(el).fontSize), b = el.getBoundingClientRect();
    if (texts.length && fs < 17.99 && !el.closest(".ctl[data-step]")) small.push(name(el));
    if (b.width && (b.right > inner.right + 0.5 || b.left < inner.left - 0.5 || b.bottom > vr.bottom + 0.5)) past.push(name(el));
    if (!d.contains(el) || el === d) continue;
    if (texts.length) {
      least = Math.min(least, fs);
      const r = document.createRange(); r.selectNodeContents(el);
      for (const x of r.getClientRects()) {
        room = Math.min(room, din.right - x.right);
        if (x.right > din.right + 0.5 || x.left < din.left - 0.5 || x.right > b.right + 1 || x.left < b.left - 1) clipped.push(name(el));
      }
      if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).display !== "inline") clipped.push(name(el));
    }
    if (b.width && b.bottom > din.bottom + 0.5) past.push("in the frame: " + name(el));
  }
  const nm = d.querySelector(".dest__name"), right = d.querySelector(".dest__clock, .qtc"), main = d.querySelector(".dest__main"), key = d.querySelector(".stale-key");
  const box = (n) => { if (!n) return null; const b = n.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.right), Math.round(b.bottom)]; };
  const over = (a, b) => !!a && !!b && a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
  return { region: [Math.round(vr.width), Math.round(vr.height)], small: small, past: past, clipped: Array.from(new Set(clipped)),
           scrolls: v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1, left: Math.round(vr.bottom - dr.bottom),
           dest: box(d), main: box(main), right: box(right), key: box(key), overlap: over(box(main), box(right)) || over(box(key), box(right)) || over(box(key), box(main)),
           cutDest: !!d.closest(".is-cut"), cutText: nm.dataset.cutText !== undefined, size: parseFloat(getComputedStyle(nm).fontSize), lines: nm.dataset.lines,
           least: least, room: Math.round(room), gone: host.querySelectorAll(".is-cut").length,
           step: (host.querySelector(".ctl[data-step]") || { dataset: {} }).dataset.step || null };
})()
"""

FRAMES = (("P-off", 1080, 1920, "off"), ("P-on", 1080, 1920, "on"), ("L-off", 1920, 1080, "off"), ("L-on", 1920, 1080, "on"))

# the ship band over it: STATE.md's example of `readouts`
SEAT = {"stale": False, "verified": False, "balance": "1,234,567",
        "ship": {"fuel": {"text": "82%", "fill": 0.82, "tone": None}, "qt_fuel": {"text": "76%", "fill": 0.76, "tone": None},
                 "speed": {"text": "187", "unit": "m/s"}, "gear": {"text": "Up", "tone": None}, "vtol": None,
                 "flight": {"text": "Coupled", "tone": None}, "lights": {"text": "On", "tone": None},
                 "lamp": {"text": "Off", "tone": None}, "mode": {"text": "SCM/GUN", "master": "SCM", "operator": "GUN"},
                 "power": [{"label": x, "on": True} for x in ("Main", "Wpn", "Thr", "Shd")], "decoys": "24", "noise": "6"}}

CONTROLS = {"mode": "travel", "title": "Pilot seat · Landing and loading",
            "items": [{"where": w, "what": x, "status": None} for w, x in (
                ("Toggle A up / down", "Open up the ship · Seal the ship"), ("Gear lever up / down", "Landing gear up · down"),
                ("ALT key", "Request landing"), ("AP key", "Autoland"), ("NAV key", "Cycle master mode"), ("SPD key", "Engage quantum drive"))]}


def travel(full=False, **extra):
    """Travel's model with the log's target "Example Port"; `full`: the plan's legs, the arrival list, a timer too."""
    m = {"view": "travel", "dest": {"short": "Example Port", "name": "Example Port", "code": "EXAMPLE_PORT", "sub": "Example Moon · Stanton"},
         "since_ms": "NOW-161000", "since_text": "since 12:27 PM", "clock_label": "Since the target was set", "from": "Sample Point",
         "fuel": "153,453", "obstructed": False, "run": None, "legs": [], "arrive": [], "arrive_parts": [], "arrive_from": None,
         "timer": None, "controls": CONTROLS, "stops_there": [], "goods_there": [], "run_there": None}
    if full:
        m.update(run="Example run", arrive_from="plan", arrive=["Request landing and take the pad", "Collect the order", "Load the lots"],
                 legs=[{"place": "Sample Point", "why": "Refuel before the run", "state": "done", "gm": None},
                       {"place": "Example Port", "why": "Collect the refined lots", "state": "now", "gm": "21.4"},
                       {"place": "Invented City", "why": "Sell the low lots", "state": "later", "gm": "38.0"}],
                 timer={"id": "t1", "kind": "refinery", "label": "Example ore", "where_short": "EX-1", "text": "ready at 1:40 PM",
                        "state": "running", "started_ms": "NOW-600000", "ready_ms": "NOW-0", "source": "log"},
                 stops_there=[{"kind": "drop", "text": "2 drop-offs here: 20 SCU"}])
    m.update(extra)
    return m


WORDS = {"off": "Off", "idle": "Idle", "aligning": "Jump starting", "traveling": "Traveling", "cooldown": "Cooling down", None: "?"}
NOTE = "no time or distance for this target"
LONG = "Invented Orbital Logistics Hub Delta Seven Stat…"      # 48 characters, as the model cuts them


def qt(state, **extra):
    """The model's `qt` in `state`, as `views._qt` gives it (`TheModelsOwn`)."""
    q = {"state": state, "word": WORDS[state], "busy": state in ("aligning", "traveling"), "stale": False, "dest": None,
         "spool": None, "calibration": None, "eta": None, "distance": None, "note": None}
    q.update(extra)
    return q


def part(text, fill):
    return {"text": text, "fill": fill}


TRAVELING = dict(dest="Invented Station", eta="5:12", distance="41.2 Gm")
QT = {
    "off": qt("off"), "rest": qt("idle"), "cool": qt("cooldown"),
    "spool": qt("idle", word="Spooling", busy=True, spool=part("64%", 0.64), calibration=part("0%", 0.0)),
    "spooled": qt("idle", word="Spooled"),
    "calibrate": qt("idle", word="Calibrating", busy=True, spool=part("100%", 1.0), calibration=part("38%", 0.38)),
    "ready": qt("idle", word="Ready"),
    "coolspool": qt("cooldown", spool=part("64%", 0.64), calibration=part("38%", 0.38)),
    "align": qt("aligning", dest="Invented Station"),
    "travel": qt("traveling", **TRAVELING),
    "long": qt("traveling", dest=LONG, eta="1:23:45", distance="123.45 Gm"),
    "nodest": qt("traveling", note=NOTE),
    "notext": qt("traveling", dest="Invented Station", eta="?", distance="41.2 Gm"),
    "stale": qt("traveling", stale=True, **TRAVELING),
    "unknown": qt(None),
}
TODAY = {"cap": "Since the target was set", "fig": "0:02:41", "color": "accent", "eta": False, "big": False,
         "since": "since 12:27 PM", "dist": None, "distColor": None}


class TheModelsOwn(unittest.TestCase):
    """The states above from the readings behind them, through `views._qt`."""

    def test_each_is_what_the_view_makes(self):
        for name, state, spool, calibration in (("off", "off", 0.0, 0.0), ("rest", "idle", 0.0, 0.0), ("spool", "idle", 0.64, 0.0),
                                                ("spooled", "idle", 1.0, 0.0), ("calibrate", "idle", 1.0, 0.38), ("ready", "idle", 1.0, 1.0),
                                                ("align", "aligning", 1.0, 1.0), ("cool", "cooldown", 0.0, 0.0),
                                                ("coolspool", "cooldown", 0.64, 0.38), ("unknown", None, 1.0, 1.0)):
            fx = {"ship": {"master": "NAV"}, "stale": False, "texts": {"destination": "Invented Station"},
                  "qt": {"state": state, "spool": spool, "calibration": calibration, "eta_s": None, "distance_m": None}}
            self.assertEqual(views._qt(fx), QT[name], name)


_stage = {}


def stage():
    """The file's one service, browser and page, made at the first test that needs them."""
    if "page" not in _stage:
        scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", settings=T.CONTROLS_SHOWN)
        unittest.addModuleCleanup(_stage.clear)
        unittest.addModuleCleanup(scene.stop)
        scene.start()
        edge = T.Edge(T.find_edge())
        unittest.addModuleCleanup(edge.close)
        page = edge.new_page(scene.url, before=(T.GUARD, T.TRK_FEED, QT_FEED))
        unittest.addModuleCleanup(page.close)
        page.call("Page.bringToFront")
        if not page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")
        _stage["page"] = page
    return _stage["page"]


class OnThePage(unittest.TestCase):
    """What every class here shares; it holds no test."""

    @classmethod
    def setUpClass(cls):
        cls.page = stage()

    def setUp(self):
        self.js("window.__trk.errs = []; window.__guard.markup = []; delete window.__pwned")
        self.frame("P-off")

    def tearDown(self):
        self.assertEqual(self.js("window.__trk.errs"), [], "no error on the page")
        self.assertEqual(self.js("window.__guard.markup"), [], "no markup from text")

    def js(self, s):
        return self.page.js(s)

    def frame(self, name):
        _, w, h, term = next(f for f in FRAMES if f[0] == name)
        self.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        self.page.size(w, h)

    def show(self, model):
        self.js("window.__qt.show(%s, %s)" % (json.dumps(model), json.dumps(SEAT)))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--travel'", 10), "Travel")

    def read(self, q, **extra):
        self.show(travel(qt=q, **extra))
        return self.js(READ)


GATE = unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")


# the SHA-256 of `.dest`'s outerHTML on the page before this stage (main at 12d4c6c), never changed since
PINS = {
    "target P-off": "8e07b17238880b31c06ea5773b6ccbfa58d39dd4874d46ffce14e0d9c6260e41",
    "target L-off": "fd070ae7aaa3dc448ebbb5d882f7078264156592797309b308af9433705abdb4",
    "warned P-off": "311fc442c1daa0c378f075e5053d0ee0c89a7e712204841ede8801579e6acd69",
    "warned L-off": "34ae2d452c6162136bf5ea72e3ca4436c946e3aa31189c40404a6b28fc1f55fd",
    "named P-off": "217ad424338083660b2ed17c09dd5d736deb490b5c6e7b9bbf67999c49acd2b9",
    "named L-off": "9b65f1d78d6315c8ddbb66eee6d3460332725f8e473ffe7b0659a98a236ae3d6",
    "none P-off": "4f91842c7089644e03f4537994ee0d9b979e276f5743af96d34bc72a69f15e4b",
    "none L-off": "4f91842c7089644e03f4537994ee0d9b979e276f5743af96d34bc72a69f15e4b",
}


def own_models():
    """Travel as the `own` path gives it: a target, the dashboard's own words for an obstructed one, and none set."""
    return {"target": travel(), "warned": travel(obstructed=True, fuel=None, since_text=None),
            "named": travel(dest={"short": "EX-L4", "name": "EX-L4 Invented Glen Station", "code": "EX_L4", "sub": "leg 1 of 3"}),
            "none": travel(dest=None, since_ms=None, since_text=None, **{"from": None, "fuel": None})}


@GATE
@browser_gate.real_browser
class OwnIsTodays(OnThePage):
    maxDiff = None

    def digest(self):
        return hashlib.sha256(self.js("document.querySelector('#view-host .dest').outerHTML").encode("utf-8")).hexdigest()

    def test_the_frame_without_the_key_is_todays(self):
        got = {}
        for frame in ("P-off", "L-off"):
            self.frame(frame)
            for name, m in own_models().items():
                with self.subTest(model=name, frame=frame):
                    self.show(m)
                    got["%s %s" % (name, frame)] = self.digest()
                    self.assertEqual(got["%s %s" % (name, frame)], PINS.get("%s %s" % (name, frame)), "no `qt` key")
                    self.show(travel(qt=QT["travel"]))            # drawn, then gone: today's frame again
                    for q in (None, "x", 5, [QT["travel"]], True):
                        self.show(dict(copy.deepcopy(m), qt=q))
                        self.assertEqual(self.digest(), PINS.get("%s %s" % (name, frame)), "`qt` %r" % (q,))
        self.assertEqual(got, PINS)


@GATE
@browser_gate.real_browser
class States(OnThePage):
    """One test a state: the drive's line, the right column, the figures."""

    def line(self, got, word, color, note=None):
        self.assertEqual(got["line"], {"k": "QT", "w": word, "color": color, "busy": color == "accent", "note": note})

    def meters(self, state, word, color, *rows):
        got = self.read(QT[state])
        self.line(got, word, color)
        self.assertEqual(got["qtc"], {"cap": "Quantum drive", "rows": [list(r) for r in rows]})
        self.assertIsNone(got["clock"], "the meters in the clock's place")
        self.assertEqual((got["name"], got["q"], got["stale"]), ("Example Port", 0, None))

    def resting(self, state, word, color="text-2", name="Example Port"):
        got = self.read(QT[state])
        self.line(got, word, color)
        self.assertEqual((got["clock"], got["qtc"]), (TODAY, None), "today's clock")
        self.assertEqual((got["name"], got["q"], got["stale"]), (name, 0, None))

    def test_off(self):
        self.resting("off", "Off")

    def test_rest(self):
        self.resting("rest", "Idle")

    def test_spooled_and_ready(self):
        self.resting("spooled", "Spooled")
        self.resting("ready", "Ready")

    def test_the_drive_spools_and_calibrates(self):
        """T1048: the meters in IDLE, which drew "Ready" and the clock while the drive spooled."""
        self.meters("spool", "Spooling", "accent", ("Spool", "0.64", True, 0.64, "64%", "text"), ("Calibration", "0", True, 0, "0%", "text"))
        self.meters("calibrate", "Calibrating", "accent", ("Spool", "1", True, 1, "100%", "text"), ("Calibration", "0.38", True, 0.38, "38%", "text"))

    def test_cool(self):
        self.resting("cool", "Cooling down")
        self.meters("coolspool", "Cooling down", "text-2", ("Spool", "0.64", True, 0.64, "64%", "text"), ("Calibration", "0.38", True, 0.38, "38%", "text"))

    def test_the_jump_starting_flashes_no_meters(self):
        self.resting("align", "Jump starting", "accent", "Invented Station")

    def test_travel(self):
        got = self.read(QT["travel"])
        self.line(got, "Traveling", "accent")
        self.assertEqual(got["clock"], {"cap": "Arrival in", "fig": "5:12", "color": "accent", "eta": True, "big": True, "since": None,
                                        "dist": "41.2 Gm left", "distColor": "text-2"})
        self.assertEqual((got["qtc"], got["name"], got["q"], got["stale"]), (None, "Invented Station", 0, None))

    def test_long(self):
        got = self.read(QT["long"])
        self.assertEqual((len(LONG), got["name"], got["title"]), (48, LONG, LONG), "the whole text, in the title too")
        self.assertEqual((got["clock"]["fig"], got["clock"]["dist"]), ("1:23:45", "123.45 Gm left"))

    def test_nodest(self):
        got = self.read(QT["nodest"])
        self.line(got, "Traveling", "accent", NOTE)
        self.assertEqual((got["clock"], got["qtc"], got["name"], got["q"]), (TODAY, None, "Example Port", 0), "today's clock, never a ?")

    def test_a_number_without_the_games_text(self):
        got = self.read(QT["notext"])
        self.assertEqual((got["clock"]["fig"], got["clock"]["color"]), ("?", "text-3"), "dimmed as the page's unknowns are")
        self.assertEqual((got["clock"]["dist"], got["clock"]["distColor"]), ("41.2 Gm left", "text-2"), "the distance as given")
        got = self.read(qt("traveling", dest="Invented Station", eta="5:12", distance="?"))
        self.assertEqual((got["clock"]["fig"], got["clock"]["color"], got["clock"]["dist"], got["clock"]["distColor"]),
                         ("5:12", "accent", "? left", "text-3"))
        # the spool's fraction not sent: `text` null and `fill` 0
        got = self.read(qt("idle", spool=part(None, 0), calibration=part("38%", 0.38)))
        self.assertEqual(got["qtc"]["rows"], [["Spool", "0", True, 0, "?", "text-3"], ["Calibration", "0.38", True, 0.38, "38%", "text"]])

    def test_one_number_of_the_two(self):
        # the game sent the one and not the other: a time alone has no distance line; a distance alone has a ? for its time
        got = self.read(qt("traveling", dest="Invented Station", eta="5:12"))
        self.assertEqual((got["clock"]["fig"], got["clock"]["dist"], got["q"]), ("5:12", None, 0))
        got = self.read(qt("traveling", dest="Invented Station", distance="41.2 Gm"))
        self.assertEqual((got["clock"]["cap"], got["clock"]["fig"], got["clock"]["color"], got["clock"]["dist"]),
                         ("Arrival in", "?", "text-3", "41.2 Gm left"))

    def test_unknown(self):
        got = self.read(QT["unknown"])
        self.line(got, "?", "text-3")
        self.assertEqual((got["clock"], got["qtc"], got["name"], got["q"]), (TODAY, None, "Example Port", 1))

    def test_no_state_is_toned_and_a_change_redraws(self):
        for state in QT:
            got = self.read(QT[state])
            self.assertNotIn(got["line"]["color"], ("warn", "bad", "ok"), state)
        self.read(QT["travel"])
        got = self.read(qt("traveling", dest="Invented Station", eta="5:11", distance="41.0 Gm"))
        self.assertEqual((got["clock"]["fig"], got["clock"]["dist"]), ("5:11", "41.0 Gm left"), "the next frame's figures")

    def test_the_clock_the_log_has_not(self):
        got = self.read(QT["rest"], since_ms=None, since_text=None)
        self.assertEqual((got["line"]["w"], got["clock"], got["qtc"]), ("Idle", None, None), "no clock where the log has no time")
        got = self.read(QT["travel"], since_ms=None, since_text=None, obstructed=True)
        self.assertEqual((got["clock"]["fig"], got["warn"]), ("5:12", "The game says the destination is obstructed"))


@GATE
@browser_gate.real_browser
class NameRule(OnThePage):

    def test_the_streams_name_leads(self):
        got = self.read(QT["travel"])
        self.assertEqual((got["name"], got["title"]), ("Invented Station", "Invented Station"))
        self.assertEqual((got["sub"], got["via"]), ("Example Moon · Stanton", "From Sample Point · fuel estimate 153,453"), "the log's lines stay")
        # the log's whole name under it, unless it is the name the stream gave
        ex = {"short": "EX-L4", "name": "EX-L4 Invented Glen Station", "code": "EX_L4", "sub": "leg 1 of 3"}
        self.assertEqual(self.read(QT["travel"], dest=ex)["sub"], "EX-L4 Invented Glen Station · leg 1 of 3")
        self.assertEqual(self.read(qt("traveling", dest=ex["name"], eta="5:12"), dest=ex)["sub"], "leg 1 of 3")

    def test_without_one_the_logs_name_leads(self):
        for q in (QT["nodest"], QT["rest"], QT["spool"], qt("aligning")):
            got = self.read(q)
            self.assertEqual((got["name"], got["sub"], got["via"]), ("Example Port", "Example Moon · Stanton", "From Sample Point · fuel estimate 153,453"))
        got = self.read(QT["rest"], dest=None)
        self.assertEqual((got["name"], got["none"], got["sub"]), ("No destination", True, "No quantum target is set"))

    def test_the_streams_name_alone(self):
        got = self.read(QT["travel"], dest=None)
        self.assertEqual((got["name"], got["none"], got["sub"], got["via"], got["line"]["w"]), ("Invented Station", False, None, None, "Traveling"))


@GATE
@browser_gate.real_browser
class Stale(OnThePage):

    def test_stale_is_dimmed_and_said(self):
        for frame in ("P-off", "L-off"):
            self.frame(frame)
            got = self.read(QT["stale"])
            self.assertEqual((got["opacity"]["main"], got["opacity"]["clock"], got["opacity"]["dest"]), ("0.45", "0.45", "1"), frame)
            self.assertEqual(got["stale"], {"text": "No new readings", "icon": "#i-warn", "opacity": "1"}, "said at full strength")
            self.assertEqual((got["name"], got["clock"]["fig"], got["clock"]["dist"]), ("Invented Station", "5:12", "41.2 Gm left"))
        got = self.read(dict(QT["spool"], stale=True))
        self.assertEqual((got["opacity"]["main"], got["opacity"]["qtc"], got["stale"]["text"]), ("0.45", "0.45", "No new readings"))
        got = self.read(dict(QT["rest"], stale=True))
        self.assertEqual((got["opacity"]["main"], got["opacity"]["clock"], got["stale"]["text"]), ("0.45", "0.45", "No new readings"))

    def test_fresh_is_neither(self):
        for state in ("travel", "spool", "align", "rest"):
            got = self.read(QT[state])
            self.assertIsNone(got["stale"], state)
            self.assertEqual({v for v in got["opacity"].values() if v is not None}, {"1"}, state)


@GATE
@browser_gate.real_browser
class TextIsPlainText(OnThePage):

    def test_the_games_name_is_text(self):
        for text in ('<img src=x onerror="window.__pwned=1">', "&amp; <b>Invented</b> &lt;"):
            got = self.read(qt("traveling", dest=text, eta="5:12", distance="41.2 Gm"))
            self.assertEqual((got["name"], got["title"]), (text, text), "as written")
            time.sleep(0.2)
            where = self.js("""((text) => { const out = [];
              for (const el of document.querySelectorAll("*")) for (const a of el.attributes) if (a.value.includes(text)) out.push(el.className + "/" + a.name);
              return { attrs: out, made: document.querySelectorAll("#view-host .dest__name *, #view-host .dest img, #view-host .dest__main b").length,
                       pwned: window.__pwned === undefined ? null : window.__pwned, url: location.href.includes(text),
                       kept: JSON.stringify(Object.assign({}, localStorage)) + JSON.stringify(Object.assign({}, sessionStorage)) }; })(%s)""" % json.dumps(text))
            self.assertEqual(where["attrs"], ["dest__name lead/title"], "in no attribute but the name's title")
            self.assertEqual((where["made"], where["pwned"], where["url"]), (0, None, False), "no element made of it")
            self.assertNotIn("Invented", where["kept"])
            self.assertNotIn("onerror", where["kept"])


@GATE
@browser_gate.real_browser
class Frames(OnThePage):

    def test_the_frames(self):
        caps, measured = os.environ.get("B3_CAPTURES"), os.environ.get("B3_MEASURED")
        out = []
        sids = [(s, travel(qt=QT[s])) for s in QT] + [("full-long", travel(full=True, qt=QT["long"])), ("full-spool", travel(full=True, qt=QT["spool"])),
                                                      ("stale-long", travel(qt=dict(QT["long"], stale=True))),
                                                      ("notarget-spool", travel(qt=QT["spool"], dest=None, since_ms=None, since_text=None, fuel=None, **{"from": None}))]
        for sid, m in sids:
            for frame, _, _, _ in FRAMES:
                with self.subTest(state=sid, frame=frame):
                    self.frame(frame)
                    self.show(m)
                    time.sleep(0.25)
                    r = self.js(MEASURE)
                    if caps:
                        Path(caps).mkdir(parents=True, exist_ok=True)
                        self.page.screenshot(str(Path(caps) / ("qt-%s_%s.png" % (sid, frame))))
                    out.append("%s %s %s" % (sid, frame, json.dumps(r)))
                    self.assertEqual(r["small"], [], "nothing under 18 px")
                    self.assertGreaterEqual(r["least"], 18)
                    if not sid.startswith("full"):
                        self.assertEqual((r["step"], r["gone"]), (None, 0), "nothing beside the frame gives way for it")
                    self.assertEqual(r["past"], [], "nothing past its box")
                    self.assertEqual(r["clipped"], [], "every text of the frame within it")
                    self.assertFalse(r["scrolls"], "the view never scrolls")
                    self.assertFalse(r["cutDest"], "the frame itself never gives way")
                    self.assertFalse(r["cutText"], "the name whole")
                    self.assertFalse(r["overlap"], "the parts of the frame beside each other, never over")
                    self.assertGreaterEqual(r["left"], 0, "the frame ends in sight")
                    if frame.startswith("L"):
                        self.assertLess(r["main"][1], r["right"][3], "the figures beside the name in landscape")
                        self.assertGreater(r["right"][0], r["main"][0] + 400)
                    if "stale" in sid:
                        self.assertGreaterEqual(r["key"][1], max(r["main"][3], r["right"][3]), "the key at the frame's foot")
        if measured:
            Path(measured).write_text("\n".join(out) + "\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
