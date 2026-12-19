"""The ship band with 5.0's fields (plan T1009 stage B4, design T1012 D2, option A): the shields and the hull in one
cell right after MODE, Decoy and Noise in one cell of two rows, the law marks as a row under Speed, and the master
mode in amber while the ship still spools into it.

- `OwnIsTodays`: a payload without `fight`, `law` and `mode.spooling` (the `own` path, 4.10) gives today's band,
  node for node: the SHA-256 of `#band`'s outerHTML, pinned on the page as it was before this stage (commit
  12d4c6c), fresh, stale and with the FFB and VTOL rows, in portrait and landscape; and the same again after a
  payload that had them. The pins are never changed for this stage's sake.
- `FightCell`, `LawAndMode`, `CountCell`: each state of the brief's two tables, its rows, texts, fills, tones, icon
  and title, read from the page.
- `NoGameText`: a key the plan does not name is not drawn, and a text that looks like markup makes no element.
- `Lines`: how many lines the band takes in each state, at 1080 and at 1920, counted as the design did (the distinct
  tops of its drawn cells).
- `Frames`: every state in P-off and L-off, and `busy` over Combat in a ship in all four frames: no text under 18 px,
  nothing past its box, no page or view scrolling. With `B4_CAPTURES` naming a folder the frames test writes each
  capture there, named as the design's are (`band-busy-A_P-off.png`), so the two can be laid side by side.

Every value is invented. One service on run_a.log for the module, the invented payload put in front of the page's own
listener; skips without Edge. Run: `python -m unittest discover -s dashboard/tests -p "test_page_band_fields.py"`.
"""
import copy
import hashlib
import json
import os
import time
import types
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_browser as T
import test_page_combat as TPC

# `__bf.show(ro, model, ffb)`: the payload's `readouts` block is `ro`, its view Combat with `model`, and
# `service.ffb` is `ffb`, for this message and every one the service sends after it
BF_FEED = r"""
(() => {
  window.__bf = { show: async (ro, model, ffb) => {
    const g = window.__trk, cp = (x) => JSON.parse(JSON.stringify(x));
    g.edit = (p) => {
      if (p.board) {
        p.board.readouts = cp(ro);
        p.board.view = Object.assign({}, p.board.view, { name: "combat", rule: "test", picked: false, auto: "combat" });
        p.board.model = cp(model);
        p.board.alerts = [];
      }
      if (p.service) p.service.ffb = ffb ? cp(ffb) : null;
      return p;
    };
    if (g.last && g.fn) g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) });
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  } };
})();
"""

# what the band shows: its drawn cells by class, and of this stage's parts every text, fill, tone, icon and title
READ = r"""
(() => {
  const B = document.getElementById("band");
  const box = (n) => !!n && n.getClientRects().length > 0;
  const q = (s, r) => (r || B).querySelector(s);
  const fill = (n) => n ? n.style.getPropertyValue("--v") : null;
  const use = (n) => { const s = Array.from(n.querySelectorAll("svg")).filter(box); return s.length ? s[0].querySelector("use").getAttribute("href") : null; };
  const color = (n) => getComputedStyle(n).color;
  const out = { cells: Array.from(B.children).filter(box).map((c) => c.className), stale: B.classList.contains("is-stale"),
                lines: new Set(Array.from(B.children).filter(box).map((c) => Math.round(c.getBoundingClientRect().top))).size };
  const f = q(":scope > .rd--fight");
  out.fight = f ? Array.from(f.querySelectorAll(":scope > .rd__row")).filter((r) => box(q(".rd__k", r))).map((r) => {
    const m = Array.from(r.querySelectorAll(".meter")).filter(box)[0], v = q(".rd__v", r), qd = q(".qd", r), low = q(".qd-low", r);
    const bars = box(qd) ? Array.from(qd.querySelectorAll(":scope > i")).filter(box) : [];
    return { k: q(".rd__k", r).textContent, cls: r.className, fill: m ? fill(m) : null, v: v.textContent, none: v.classList.contains("rd__v--none"),
             color: color(v),
             qd: box(qd) ? qd.className : null,
             bars: bars.map((i) => { const b = i.firstElementChild, o = i.getBoundingClientRect(), n = b.getBoundingClientRect();
               const wide = o.width > o.height;
               return [i.className, fill(b), Math.round(100 * (wide ? n.width / o.width : n.height / o.height)), getComputedStyle(b).backgroundColor]; }),
             low: box(low) ? { text: low.textContent, cls: low.className, color: color(low) } : null };
  }) : null;
  const cm = q(":scope > .rd--cm");
  out.cm = cm ? Array.from(cm.children).map((n) => [n.className, n.textContent]) : null;
  const law = q(".rd--speed > .rd__row");
  const cs = law ? q(".cs", law) : null, lamp = law ? q(".lamp", law) : null;
  out.law = law && box(q(".rd__k", law)) ? { k: q(".rd__k", law).textContent, lamp: box(lamp) ? [lamp.className, lamp.textContent] : null,
    cs: box(cs) ? { cls: cs.className, text: cs.textContent, icon: use(cs), color: color(cs) } : null } : null;
  const mode = q(".rd--mode"), mv = q(":scope > .rd__v", mode), sp = q(".rd__sp", mv);
  out.mode = { cls: mode.className, text: mv.textContent, title: mode.getAttribute("title"),
               sp: box(sp) ? { text: sp.textContent, icon: use(sp), color: color(sp) } : null, rest: color(q(".rd__t", mv)) };
  const probe = document.createElement("i");
  document.body.appendChild(probe);
  const tok = (n) => { probe.style.color = "var(" + n + ")"; return getComputedStyle(probe).color; };
  out.tokens = { warn: tok("--c-warn"), bad: tok("--c-bad"), text: tok("--c-text"), dim: tok("--c-text-3"), accent: tok("--c-accent") };
  probe.remove();
  return out;
})()
"""

# the four measures of PG-6: the smallest text on the page, what is past its box (the band's cells and their texts,
# the view's blocks), the page and the view scrolling
MEASURE = r"""
(() => {
  const drawn = (n) => n.getClientRects().length > 0 && !n.closest(".is-cut") && getComputedStyle(n).visibility !== "hidden";
  const name = (el) => (typeof el.className === "string" ? el.className : el.tagName) + ": " + el.textContent.trim().slice(0, 30);
  const small = [], past = [];
  let least = 99;
  for (const el of document.querySelectorAll("body *")) {
    if (el.closest("svg") || el.closest(".term") || !drawn(el)) continue;
    const b = el.getBoundingClientRect();
    if (b.width <= 1 || b.height <= 1) continue;                  // a name for screen readers only
    if (!Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
    const fs = parseFloat(getComputedStyle(el).fontSize);
    least = Math.min(least, fs);
    if (fs < 17.99) small.push(name(el));
  }
  const band = document.getElementById("band"), br = band.getBoundingClientRect();
  const cells = Array.from(band.children).filter(drawn);
  let room = 99;                                                  // the least space a drawn part keeps to its cell's edges
  for (const c of cells) {
    const r = c.getBoundingClientRect();
    if (r.right > br.right + 0.5 || r.bottom > br.bottom + 0.5 || r.left < br.left - 0.5) past.push("cell " + name(c));
    if (c.classList.contains("rd--key")) continue;
    for (const el of c.querySelectorAll("*")) {
      if (el.closest("svg") && el.tagName !== "svg" || !drawn(el)) continue;
      const b = el.getBoundingClientRect();
      if (b.right > r.right + 0.5 || b.left < r.left - 0.5 || b.top < r.top - 0.5 || b.bottom > r.bottom + 0.5) past.push("in " + c.className + " " + name(el));
      if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).display !== "inline") past.push("wide " + name(el));
      room = Math.min(room, r.right - b.right, b.top - r.top, r.bottom - b.bottom);
    }
  }
  for (let i = 0; i < cells.length; i++) for (let j = i + 1; j < cells.length; j++) {
    const a = cells[i].getBoundingClientRect(), b = cells[j].getBoundingClientRect();
    if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) past.push("over " + name(cells[i]) + " / " + name(cells[j]));
  }
  const v = document.getElementById("view"), host = document.getElementById("view-host");
  const vr = v.getBoundingClientRect(), cs = getComputedStyle(v);
  const left = vr.left + parseFloat(cs.paddingLeft), right = vr.right - parseFloat(cs.paddingRight);
  for (const el of host.querySelectorAll("*")) {
    if (el.closest("svg") || !drawn(el)) continue;
    const b = el.getBoundingClientRect();
    if (b.width && (b.right > right + 0.5 || b.left < left - 0.5 || b.bottom > vr.bottom + 0.5)) past.push("view " + name(el));
  }
  const d = document.documentElement;
  return { least: least, small: small, past: past, room: Math.round(room * 10) / 10, band: [Math.round(br.width), Math.round(br.height)],
           region: [Math.round(vr.width), Math.round(vr.height)],
           lines: new Set(cells.map((c) => Math.round(c.getBoundingClientRect().top))).size,
           scrolls: d.scrollHeight > window.innerHeight + 1 || v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1 };
})()
"""

FRAMES = {"P-off": (1080, 1920, "off"), "P-on": (1080, 1920, "on"), "L-off": (1920, 1080, "off"), "L-on": (1920, 1080, "on")}
FFB = {"known": True, "kind": "fault", "word": "Off", "text": "An invented fault", "settings": "ok", "enabled": True,
       "master": 30, "cap": 40, "effects": []}


def own(stale=False, vtol=None, flight=None):
    """The block of the `own` path: no key of this stage."""
    return {"stale": stale, "verified": False, "balance": "1,234,567", "ship": {
        "mode": {"text": "SCM/GUN", "master": "SCM", "operator": "GUN"},
        "fuel": {"text": "82%", "fill": 0.82, "tone": None}, "qt_fuel": {"text": "76%", "fill": 0.76, "tone": None},
        "speed": {"text": "187", "unit": "m/s"}, "gear": {"text": "Up", "tone": None}, "vtol": vtol,
        "flight": flight or {"text": "Coupled", "tone": None},
        "lights": {"text": "On", "tone": None}, "lamp": {"text": "Off", "tone": None},
        "power": [{"label": x, "on": True} for x in ("Main", "WPN", "THR", "SHD")], "decoys": "24", "noise": "6"}}


MOVING = {"text": "Moving", "tone": "warn"}
OWN = {"fresh": (own(), None), "stale": (own(stale=True), None),
       "rows": (own(vtol=MOVING, flight={"text": "Decoupled", "tone": "warn"}), FFB)}
# pinned on the page of commit 12d4c6c, before this stage's first edit; never changed for this stage's sake
PINS = {"fresh": "8d6c8e5b7e4ac4d46b7393a6bac0d351a9c2ee63408bac90679a654edcbc551b",
        "stale": "ec502040dbdd72c63ae9d2a50a24e567e3c591e5cd1768ee7262f4070248922c",
        "rows": "cbc163d2d32315893a468bdb213b66612dc7bfe95c262cb1a4f3f008586e8130"}


# ------------------------------------------------------------------ the states of the brief's two tables (invented)
def face(k, v):
    return {"k": k, "fill": v, "tone": "bad" if v < 0.25 else "warn" if v < 0.5 else None}


def shields(text, fill, faces=None, low=None, tone=None):
    return {"text": text, "fill": fill, "tone": tone, "faces": [face(k, v) for k, v in faces] if faces else None, "low": low}


def hull(text, fill, tone=None):
    return {"text": text, "fill": fill, "tone": tone}


ONE, WHOLE = shields("82%", 0.82), hull("97%", 0.97)
FOUR = shields("80%", 0.8, [("F", 1.0), ("B", 0.4), ("L", 0.9), ("R", 0.9)], {"text": "B 40%", "tone": "warn"})


def sdk(shd=ONE, hl=WHOLE, law=None, mode=None, stale=False, vtol=None):
    """The block of the SDK path: `own`'s, with the three keys (plan P.4, K1 to K3)."""
    ro = own(stale=stale, vtol=vtol)
    ro["ship"]["mode"] = dict({"text": "SCM/GUN", "master": "SCM", "operator": "GUN", "spooling": False}, **(mode or {}))
    ro["ship"]["fight"] = {"shields": copy.deepcopy(shd), "hull": copy.deepcopy(hl)}
    ro["ship"]["law"] = law
    return ro


ARM, CS2, CS5 = {"armistice": True, "crime": None}, {"text": "CS 2", "tone": "warn"}, {"text": "CS 5", "tone": "bad"}
SPOOLS = {"text": "STEALTH/TURRET", "master": "STEALTH", "operator": "TURRET", "spooling": True}
STATES = {                                # the design's states by its names, each the block and the FFB row's
    "rest": (sdk(), None),
    "f2": (sdk(shields("70%", 0.7, [("F", 1.0), ("B", 0.4)], {"text": "B 40%", "tone": "warn"})), None),
    "f4": (sdk(FOUR), None),
    "down": (sdk(shields("0%", 0, [("F", 0), ("B", 0), ("L", 0), ("R", 0)], tone="bad"), hull("71%", 0.71)), None),
    "noshd": (sdk(None), None),
    "nohull": (sdk(hl=hull(None, 0)), None),
    "law": (sdk(law={"armistice": True, "crime": CS2}), None),
    "cs5": (sdk(law={"armistice": False, "crime": CS5}), None),
    "modes": (sdk(mode=SPOOLS), None),
    "busy": (sdk(shields("63%", 0.6325, [("F", 1.0), ("B", 0.18), ("L", 0.9), ("R", 0.45)], {"text": "B 18%", "tone": "bad"}),
                 hull("20%", 0.2, "bad"), {"armistice": True, "crime": CS5}, SPOOLS, vtol=MOVING), FFB),
    "stale": (sdk(stale=True), None),
}
# the lines the band takes, at 1080 and at 1920 (plan PG-6, DESIGN.md D2, option A)
LINES = {name: (3, 2) if name == "busy" else (2, 2) if name == "law" else (2, 1) for name in STATES}


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def combat_models():
    """Combat in a ship: the plain screen and the fullest (test_page_combat's s1 and s2, on models `views` makes)."""
    import test_catalogs as TC
    import test_views_combat as TVC
    import test_views_tracker as TVT
    K = TPC.CombatRecordsInTheBrowser
    undo = []
    holder = types.SimpleNamespace(addCleanup=lambda f, *a, **k: undo.append((f, a, k)))
    try:
        ref = TVC.tables(holder, pay=TC.PAY)
        ship = TVC.combat(TVC.aboard(TVC.held(ref).objective(TVC.B, TVT.WORK)).st, on_foot=False)
        ns = types.SimpleNamespace(ship=ship, now_obj=K.now_obj, head=K.head)
        full = dict(title="Verified Bounty: Example Target With A Long Name at Example Mining Facility Tertiary Yard", obj=TPC.O300,
                    fit=TPC.FIT_S2, recent=TPC.REC, crime={"name": "Homicide", "text": "Felony", "felony": True, "when": "4:44 PM"},
                    note="Plan: Run C, the bounty leg")
        return {"plain": K.ship_screen(ns, TPC.B1), "full": K.ship_screen(ns, TPC.B2, **full)}
    finally:
        for f, a, k in reversed(undo):
            f(*a, **k)


@browser_gate.real_browser
class _Page(unittest.TestCase):
    """One scene, one browser and one page for the module."""
    page = None

    @classmethod
    def setUpClass(cls):
        if _Page.page is not None:
            return
        _Page.models = combat_models()
        scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z")
        unittest.addModuleCleanup(scene.stop)
        scene.start()
        edge = T.Edge(T.find_edge())
        unittest.addModuleCleanup(edge.close)
        page = edge.new_page(scene.url, before=(T.GUARD, T.TRK_FEED, BF_FEED))
        unittest.addModuleCleanup(page.close)
        unittest.addModuleCleanup(lambda: setattr(_Page, "page", None))
        page.call("Page.bringToFront")
        if not page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")
        _Page.page = page

    def setUp(self):
        self.load()

    def load(self):
        """The page loaded again: the band's nodes new, with nothing left in them from the state before."""
        self.page.call("Page.reload")
        self.assertTrue(self.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')"
                                       " && !!window.__trk && !!window.__trk.last && !!window.__bf", 20), "the page drew nothing")
        self.frame("P-off")
        self.page.js("window.__trk.errs = []")

    def tearDown(self):
        self.assertEqual(self.page.js("window.__trk.errs"), [], "no error on the page")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    def frame(self, name):
        w, h, term = FRAMES[name]
        self.page.size(w, h)
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.3)

    def show(self, ro, ffb=None, model="plain"):
        self.page.js("window.__bf.show(%s, %s, %s)" % (json.dumps(ro), json.dumps(self.models[model]), json.dumps(ffb)))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--combat'"
                                       " && document.getElementById('band').getClientRects().length > 0", 10), "the band is drawn")
        time.sleep(0.2)

    def html(self):
        return self.page.js("document.getElementById('band').outerHTML")


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class OwnIsTodays(_Page):

    def test_the_band_without_the_new_keys(self):
        for frame in ("P-off", "L-off"):
            for name, (ro, ffb) in OWN.items():
                with self.subTest(frame=frame, payload=name):
                    self.load()
                    self.frame(frame)
                    self.show(ro, ffb)
                    self.assertEqual(PINS.get(name), sha(self.html()), name)

    def test_the_same_again_after_the_new_keys(self):
        """A payload without the keys after one that had them all: nothing of this stage stays in the band."""
        ro = sdk(FOUR, hull("20%", 0.2, "bad"), {"armistice": True, "crime": CS5}, SPOOLS)
        self.show(ro)
        self.assertNotEqual(sha(self.html()), PINS["fresh"])
        self.show(OWN["fresh"][0])
        self.assertEqual(PINS["fresh"], sha(self.html()))


@browser_gate.real_browser
class _Read(_Page):

    def read(self, ro, ffb=None):
        self.show(ro, ffb)
        return self.page.js(READ)

    def rows(self, r):
        return {x["k"]: x for x in r["fight"]}


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class FightCell(_Read):

    def test_rest(self):
        r = self.read(*STATES["rest"])
        self.assertEqual(r["cells"][:3], ["rd rd--mode", "rd rd--fight", "rd rd--h2"], "directly after MODE")
        self.assertEqual([x["k"] for x in r["fight"]], ["Shld", "Hull"], "the shields over the hull")
        x = self.rows(r)
        for k, v, f in (("Shld", "82%", "0.82"), ("Hull", "97%", "0.97")):
            self.assertEqual((x[k]["v"], x[k]["fill"], x[k]["cls"], x[k]["none"], x[k]["qd"], x[k]["low"]),
                             (v, f, "rd__row", False, None, None), k)
            self.assertEqual(x[k]["color"], r["tokens"]["text"], k)

    def test_two_faces(self):
        r = self.read(*STATES["f2"])
        x = self.rows(r)["Shld"]
        self.assertEqual((x["v"], x["cls"], x["color"]), ("70%", "rd__row", r["tokens"]["text"]), "never toned by a face")
        self.assertEqual(x["qd"], "qd qd--two")
        self.assertEqual([b[:3] for b in x["bars"]], [["qd__f", "1", 100], ["qd__b qd--warn", "0.4", 40]], "front and back alone")
        self.assertEqual([b[3] for b in x["bars"]], [r["tokens"]["accent"], r["tokens"]["warn"]])
        self.assertEqual(x["low"], {"text": "B 40%", "cls": "qd-low qd-low--warn", "color": r["tokens"]["warn"]})

    def test_four_faces(self):
        r = self.read(*STATES["f4"])
        x = self.rows(r)["Shld"]
        self.assertEqual((x["qd"], x["v"]), ("qd", "80%"))
        self.assertEqual([b[:3] for b in x["bars"]], [["qd__f", "1", 100], ["qd__b qd--warn", "0.4", 40], ["qd__l", "0.9", 90], ["qd__r", "0.9", 90]])
        self.assertEqual(x["low"]["text"], "B 40%")
        at = self.page.js("""(() => { const q = document.querySelector("#band .qd"), o = q.getBoundingClientRect();
          return Object.fromEntries(["f", "b", "l", "r"].map((k) => { const b = q.querySelector(".qd__" + k).getBoundingClientRect();
            return [k, [b.left - o.left, b.top - o.top, o.right - b.right, o.bottom - b.bottom].map(Math.round)]; })); })()""")
        self.assertEqual(at, {"f": [8, 0, 8, 30], "b": [8, 30, 8, 0], "l": [0, 8, 30, 8], "r": [30, 8, 0, 8]}, "front top, back bottom")

    def test_a_face_under_a_quarter(self):
        r = self.read(*STATES["busy"])
        x = self.rows(r)["Shld"]
        self.assertEqual([b[0] for b in x["bars"]], ["qd__f", "qd__b qd--bad", "qd__l", "qd__r qd--warn"])
        self.assertEqual(x["bars"][1][3], r["tokens"]["bad"])
        self.assertEqual(x["low"], {"text": "B 18%", "cls": "qd-low qd-low--bad", "color": r["tokens"]["bad"]})
        self.assertEqual(x["color"], r["tokens"]["text"], "the level keeps its color")

    def test_down(self):
        r = self.read(*STATES["down"])
        x = self.rows(r)
        self.assertEqual((x["Shld"]["v"], x["Shld"]["cls"], x["Shld"]["color"], x["Shld"]["fill"]), ("0%", "rd__row rd--bad", r["tokens"]["bad"], "0"))
        self.assertEqual([b[2] for b in x["Shld"]["bars"]], [0, 0, 0, 0], "the mark with empty bars")
        self.assertIsNone(x["Shld"]["low"], "no face text: down, not a weak face")
        self.assertEqual((x["Hull"]["v"], x["Hull"]["cls"]), ("71%", "rd__row"), "the hull keeps its own tone")

    def test_no_shields_message(self):
        r = self.read(*STATES["noshd"])
        self.assertEqual([(x["k"], x["v"]) for x in r["fight"]], [("Hull", "97%")], "no SHLD row")

    def test_shields_of_one_face_after_four(self):
        self.read(*STATES["f4"])
        x = self.rows(self.read(*STATES["rest"]))["Shld"]
        self.assertEqual((x["qd"], x["bars"], x["low"]), (None, [], None), "the mark and the text go with the keys")

    def test_hull_not_sent(self):
        r = self.read(*STATES["nohull"])
        x = self.rows(r)["Hull"]
        self.assertEqual((x["v"], x["none"], x["fill"], x["cls"], x["color"]), ("?", True, None, "rd__row", r["tokens"]["dim"]))
        self.assertEqual(self.rows(self.read(*STATES["rest"]))["Hull"]["fill"], "0.97", "its meter is back with it")

    def test_a_shield_text_not_sent(self):
        r = self.read(sdk(shields(None, 0.4)))
        x = self.rows(r)["Shld"]
        self.assertEqual((x["v"], x["none"], x["fill"], x["color"]), ("?", True, "0.4", r["tokens"]["dim"]))

    def test_the_games_own_percent_as_sent(self):
        self.assertEqual(self.rows(self.read(sdk(shields("82.5 %", 0.825))))["Shld"]["v"], "82.5 %")

    def test_hull_low(self):
        for tone, text, fill in (("warn", "40%", 0.4), ("bad", "20%", 0.2)):
            r = self.read(sdk(hl=hull(text, fill, tone)))
            x = self.rows(r)
            self.assertEqual((x["Hull"]["v"], x["Hull"]["cls"], x["Hull"]["color"]), (text, "rd__row rd--" + tone, r["tokens"][tone]))
            self.assertEqual(x["Shld"]["color"], r["tokens"]["text"], "the hull's tone is its row's")

    def test_the_tone_is_the_keys(self):
        x = self.rows(self.read(sdk(hl=hull("20%", 0.2, None))))["Hull"]
        self.assertEqual(x["cls"], "rd__row", "no number is compared on the page")


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class CountCell(_Read):

    def test_one_cell_with_the_shields_and_two_without(self):
        for name in ("rest", "noshd", "nohull", "busy"):
            r = self.read(*STATES[name])
            self.assertEqual(r["cm"], [["rd__k", "Decoy"], ["rd__v rd__v--num", "24"], ["rd__k", "Noise"], ["rd__v rd__v--num", "6"]], name)
            self.assertFalse([c for c in r["cells"] if "rd--decoys" in c or "rd--noise" in c], name)
        r = self.read(*OWN["fresh"])
        self.assertEqual((r["cm"], r["fight"]), (None, None))
        self.assertEqual(r["cells"][-2:], ["rd rd--decoys", "rd rd--noise"])

    def test_a_count_not_sent(self):
        ro = sdk()
        ro["ship"]["decoys"] = None
        self.assertEqual(self.read(ro)["cm"][1], ["rd__v rd__v--num rd__v--none", "\u2013"], "today's dash")


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class LawAndMode(_Read):

    def test_law(self):
        r = self.read(*STATES["law"])
        self.assertIn("rd rd--speed rd--two", r["cells"], "Speed's cell in the two-row form")
        self.assertEqual((r["law"]["k"], r["law"]["lamp"]), ("Law", ["lamp", "Armistice"]), "the lamp lit")
        self.assertEqual(r["law"]["cs"], {"cls": "cs cs--warn", "text": "CS 2", "icon": "#i-warn", "color": r["tokens"]["warn"]})

    def test_cs5(self):
        r = self.read(*STATES["cs5"])
        self.assertIsNone(r["law"]["lamp"])
        self.assertEqual(r["law"]["cs"], {"cls": "cs cs--bad", "text": "CS 5", "icon": "#i-stop", "color": r["tokens"]["bad"]})

    def test_armistice_alone_then_nothing(self):
        r = self.read(sdk(law=ARM))
        self.assertEqual((r["law"]["lamp"], r["law"]["cs"]), (["lamp", "Armistice"], None))
        r = self.read(sdk())
        self.assertIsNone(r["law"], "no law row")
        self.assertIn("rd rd--speed", r["cells"], "Speed's cell as it was")

    def test_spooling(self):
        r = self.read(*STATES["modes"])
        self.assertEqual((r["mode"]["text"], r["mode"]["title"], r["mode"]["cls"]), ("STEALTH/TURRET", "Spooling into STEALTH", "rd rd--mode"))
        self.assertEqual(r["mode"]["sp"], {"text": "STEALTH", "icon": "#i-warn", "color": r["tokens"]["warn"]})
        self.assertEqual(r["mode"]["rest"], r["tokens"]["text"], "the operator's part plain")

    def test_not_spooling(self):
        self.read(*STATES["modes"])
        r = self.read(sdk(mode=dict(SPOOLS, spooling=False)))
        self.assertEqual((r["mode"]["text"], r["mode"]["title"], r["mode"]["sp"]), ("STEALTH/TURRET", None, None))

    def test_spooling_with_no_operator(self):
        r = self.read(sdk(mode={"text": "NAV", "master": "NAV", "operator": None, "spooling": True}))
        self.assertEqual((r["mode"]["text"], r["mode"]["sp"]["text"], r["mode"]["title"]), ("NAV", "NAV", "Spooling into NAV"))

    def test_stale(self):
        ro = sdk(FOUR, law={"armistice": True, "crime": CS2}, stale=True)     # with the law's row, whose parts dim on their own
        r = self.read(ro)
        self.assertTrue(r["stale"])
        self.assertEqual(r["cells"][-1], "rd rd--key")
        time.sleep(0.4)
        dim = self.page.js("""(() => { const o = (s) => { let n = document.querySelector("#band " + s), v = 1;
              for (; n && n.id !== "band"; n = n.parentElement) if (getComputedStyle(n).display !== "contents") v *= Number(getComputedStyle(n).opacity);
              return Math.round(v * 100) / 100; };
            return [".rd--fight .qd, #band .rd--fight .rd__v", ".rd--cm .rd__v", ".rd--speed .rd__n", ".rd--speed > .rd__row > .rd__k", ".rd__law .lamp", ".rd__law .cs", ".rd--key .rd__k"].map(o); })()""")
        self.assertEqual(dim, [0.45] * 6 + [1], "every reading dimmed once, the key's words not")


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class NoGameText(_Read):

    def test_a_key_the_plan_does_not_name(self):
        law = {"armistice": True, "crime": dict(CS2, name="Invented Law"), "name": "Invented Law"}
        ro = sdk(law=law)
        ro["ship"]["fight"]["name"] = ro["ship"]["fight"]["hull"]["name"] = ro["ship"]["mode"]["name"] = "Invented Law"
        self.show(ro)
        self.assertNotIn("Invented Law", self.html())

    def test_markup_is_text(self):
        ro = sdk(shields("<b>8</b>&amp;", 0.8), law={"armistice": False, "crime": {"text": "<img src=x>&amp;", "tone": "bad"}})
        r = self.read(ro)
        self.assertEqual((self.rows(r)["Shld"]["v"], r["law"]["cs"]["text"]), ("<b>8</b>&amp;", "<img src=x>&amp;"))
        self.assertEqual(self.page.js("document.querySelectorAll('#band img, #band b b').length"), 0)


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class Lines(_Read):

    def test_the_lines_of_every_state(self):
        got = {name: [] for name in STATES}
        for frame in ("P-off", "L-off"):
            self.frame(frame)
            for name, (ro, ffb) in STATES.items():
                got[name].append(self.read(ro, ffb)["lines"])
        self.assertEqual({k: tuple(v) for k, v in got.items()}, LINES)


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class Frames(_Read):

    def test_the_frames(self):
        caps, measured = os.environ.get("B4_CAPTURES"), []
        runs = [(n, "plain", f) for f in ("P-off", "L-off") for n in STATES] + [("busy", m, f) for f in FRAMES for m in ("plain", "full")]
        for name, model, frame in runs:
            with self.subTest(state=name, frame=frame, combat=model):
                self.frame(frame)
                ro, ffb = STATES[name]
                self.show(ro, ffb, model)
                time.sleep(0.4)
                m = self.page.js(MEASURE)
                measured.append(dict(m, state=name, frame=frame, combat=model))
                if caps:
                    Path(caps).mkdir(parents=True, exist_ok=True)
                    self.page.screenshot(str(Path(caps) / ("band-%s-A%s_%s.png" % (name, "" if model == "plain" else "-full", frame))))
                self.assertEqual(m["small"], [], "nothing under 18 px")
                self.assertEqual(m["past"], [], "nothing past its box")
                self.assertFalse(m["scrolls"], "neither the page nor the view scrolls")
                self.assertGreater(m["region"][1], 400, "the view keeps its region")
        if caps:
            (Path(caps) / "measured.jsonl").write_text("".join(json.dumps(m) + "\n" for m in measured), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    unittest.main()
