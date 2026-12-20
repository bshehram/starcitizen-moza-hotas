"""The hands block on the page (plan T781 §4.11 surface 4, stage P2; DECISIONS VW-58; requirements KY-V16 to
KY-V22, KY-V27, KY-V28).

What is checked, in headless Edge over the DevTools protocol (started through tools/headless.py by the
harness), on the band scene of test_page_keys (run_a with a played stream, seated): every view is fed its
model in-process (TRK_FEED's stream, and `window.__hands` below, which also sets the message's top-level
`hands` and, for one test, `service.page.controls`). The models are the band's own, picked by hand through
`POST /api/view` (TRK_FEED answers it), with the five activity views' `controls` taken out where the hands
block stands in the strip's place (the service sends no strip then, §4.7). The hands states are the design's
invented ones (`dashboard/data/design/keys/data.js`, T788: every name and key invented, nothing the user's):

- every state drawn and read back: foot, ground, a MaxLift, a multi-tool with the mining head and with none,
  `keys` "none" and "old", the two longest names (KY-V18); a message that changes only `since_s` keeps the
  block's node (KY-V21);
- drawn on the eleven views with a model, on none of Preflight, Idle and the reference, a view drawn as its
  frame only (no model), a table in the view's place, or with `page.controls` "hide"; never beside a strip,
  and in the strip's place on the five, last on the six (KY-V16, KY-V17);
- the six other views in the four shapes and at smaller regions, each crowded with its own content (`crowded`:
  Contracts with the tracker's fullest screen and an "Ended this session" list, Refinery with five rows to refine,
  Now with notes and other timers, four timers on every board, so a head draws its timer chip), with a
  sixteen-row on-foot block: every
  unit, line size and type step of the view's own is in the state it is in with `context` "none", but a head
  timer chip (KY-V19); the levels read from the document, and above every `data-cut` of the view's own
  (KY-V20);
- the held height on Now and on Cargo: foot, a MaxLift, foot again move nothing; then each event that ends a
  hold (the view's own data, the region's size, `page.controls`, a seat and back) renders with no
  `min-height` (KY-V21);
- three columns at 1,500 px and more, two under (KY-V22);
- no text of the block under 12 px at its smallest step, nothing clipped, no sideways scroll (KY-V27);
- hostile shapes and a name with markup: no block, or the bad part left out, the view drawn, nothing as
  markup (KY-V28);
- an item's inputs put in device order before they are cut to six: a controller press tenth in the payload
  is drawn, a 70th (past the 64 looked at) is not (KY-V18; review T803 F4);
- "+N more" counts `total` at most KEYS_MORE_MAX (9,999), as the keyboard-only list's: a `total` of 1e300
  says a plain "+9983 more" under sixteen rows, never "+1e+300 more" (T821).

A last test runs a real service (stage K4) on the band's log with the game's stream and an invented actions
list in its data folder (test_page_keys.service_scene): its payload read over HTTP (`/api/state`,
test_service_helpers.state) carries `hands`; seated on Mining the hands are on the rig and no block is drawn;
on foot on Now the payload's block is the list's foot list, in the order the service sends it, and the page
draws it as the payload says. The views are picked through the service from a page of its own.

With `HANDS_CAPTURES` naming a folder, the screens are written there under the design's names
(`e3-foot_<view>_<shape>.png`, `e3-<state>_now_P-on.png`, `e3-maxlift_cargo_P-on.png`,
`e3-ground_travel_P-on.png`, `e3-swap_now_P-on.png`, `e3-swap_selling_P-on.png`), and the crowded views as
`e3-crowd_<view>_<shape>.png`; with `HANDS_MEASURED`
naming a file, what each screen drew (rows, step, the units the fit dropped).

Run: `python -m unittest discover -s dashboard/tests -p "test_page_hands.py"`."""
import copy
import json
import os
import sys
import time
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_browser as T
import test_page_keys as KP
import test_service_helpers as SH

HERE = Path(__file__).resolve().parent
FRAMES = KP.FRAMES
STRIP_VIEWS = ("travel", "mining", "salvage", "combat", "cargo")
FOOT_VIEWS = ("now", "mission", "contracts", "refinery", "crafting", "selling")
STRIP_LEVEL = {"travel": 5, "mining": 2.15, "salvage": 3, "combat": 3, "cargo": 3}
STRIP_ROWS = {"travel": 7, "mining": 2.45, "salvage": 7, "combat": 7, "cargo": 7}
BAND = {"steps": 9.8, "later": 9.5, "rows": 9.3, "chip": 9.2, "block": 9.1}


# ------------------------------------------------------------------- the design's hands states (invented)

def K(dev, parts, **o):
    d = {"dev": dev, "parts": list(parts), "tag": "", "changed": False, "shared": False}
    d.update(o)
    return d


def kb(p, **o):
    return K("kb", p, **o)


def mo(p, **o):
    return K("mouse", p, **o)


def pad(p, **o):
    return K("pad", p, **o)


def X(what, inputs):
    return {"what": what, "tag": "", "inputs": inputs}


FOOT16 = [
    X("Move forward / back", [pad(["Left stick up / down"], axis=True), kb(["W"]), kb(["S"])]),
    X("Move left / right", [pad(["Left stick left / right"], axis=True), kb(["A"]), kb(["D"])]),
    X("Look", [pad(["Right stick"], axis=True), mo(["Mouse"], axis=True)]),
    X("Jump", [pad(["A"]), kb(["Space"])]),
    X("Crouch", [pad(["B"]), kb(["Left Ctrl"])]),
    X("Sprint", [pad(["Left stick press"]), kb(["Left Shift"], tag="hold")]),
    X("Interact", [pad(["RB"], tag="hold"), kb(["F"], tag="hold")]),
    X("mobiGlas", [pad(["LB", "View"], tag="tap", shared=True), kb(["F1"])]),
    X("Map", [pad(["LB", "View"], tag="hold", shared=True), kb(["F2"])]),
    X("Fire", [pad(["RT"]), mo(["Left mouse button"])]),
    X("Aim down sights", [pad(["LT"]), mo(["Right mouse button"])]),
    X("Reload", [pad(["X"], tag="tap", shared=True), kb(["R"])]),
    X("Holster", [pad(["X"], tag="hold 0.5 s", shared=True), kb(["R"], tag="hold")]),
    X("Primary weapon", [pad(["D-pad left"]), kb(["1"])]),
    X("Sidearm", [pad(["D-pad right"]), kb(["3"])]),
    X("Flashlight", [pad(["LB", "D-pad down"]), kb(["T"])]),
]
FOOT = {"context": "foot", "since_s": None, "title": "On foot", "name": None, "head": None, "keys": "ok", "total": 60,
        "groups": [{"title": "On the controller", "items": FOOT16}]}
GROUND = {"context": "ground", "since_s": None, "title": "Ground vehicle", "name": "Anvil Ballista Dunestalker", "head": None,
          "keys": "ok", "total": 14, "groups": [
              {"title": "On the controller", "items": [
                  X("Drive forward / backward", [pad(["Left stick up / down"], axis=True), kb(["W"]), kb(["S"])]),
                  X("Steer left / right", [pad(["Left stick left / right"], axis=True), kb(["A"]), kb(["D"])]),
                  X("Brake", [pad(["LB", "Right stick press"], tag="hold"), kb(["X"], tag="hold")]),
                  X("Boost", [pad(["Left stick press"]), kb(["Left Shift"], tag="hold")]),
                  X("Look", [pad(["Right stick"], axis=True), mo(["Mouse"], axis=True)]),
                  X("Fire", [pad(["RT"]), mo(["Left mouse button"])]),
                  X("Aim", [pad(["LT"]), mo(["Right mouse button"])]),
                  X("Horn", [pad(["D-pad up"]), kb(["H"])]),
                  X("Headlights", [pad(["LB", "D-pad down"]), kb(["L"])]),
                  X("Cycle camera", [pad(["View"]), kb(["F4"])]),
                  X("Exit seat", [pad(["Y"], tag="hold"), kb(["Y"], tag="hold")])]},
              {"title": "Keyboard and mouse only", "items": [
                  X("Toggle Auto Braking On Idle", [kb(["C"])]),
                  X("Engine on / off", [kb(["I"])]),
                  X("Lock steering", [kb(["Left Alt", "K"])])]}]}
MAXLIFT = {"context": "tool", "since_s": 42, "title": "Tractor beam", "name": "MaxLift Tractor Beam", "head": None, "keys": "ok",
           "total": 7, "groups": [
               {"title": "On the controller", "items": [
                   X("Fire the beam", [pad(["RT"]), mo(["Left mouse button"])]),
                   X("Tractor Beam - Increase Distance", [pad(["RB"]), mo(["Mouse wheel up"], shared=True)]),
                   X("Tractor Beam - Decrease Distance", [pad(["LB"]), mo(["Mouse wheel down"])])]},
               {"title": "Keyboard and mouse only", "items": [
                   X("Rotate the held object (hold, and move the mouse)", [kb(["R"], tag="hold")]),
                   X("Detach", [kb(["B"])]),
                   X("Throw", [mo(["Right mouse button"])]),
                   X("Reset rotation", [mo(["Middle mouse button"])])]}]}
MT_MINING = {"context": "tool", "since_s": 5, "title": "Mining attachment", "name": "Pyro RYT Multi-Tool",
             "head": "OreBit Mining Attachment", "keys": "ok", "total": 4, "groups": [
                 {"title": "On the controller", "items": [X("Fire the laser", [pad(["RT"]), mo(["Left mouse button"])])]},
                 {"title": "Keyboard and mouse only", "items": [
                     X("Mining laser power", [kb(["Left Alt", "Mouse wheel"], axis=True)]),
                     X("Switch the laser", [mo(["Middle mouse button"])]),
                     X("Holster", [kb(["R"], tag="hold")])]}]}
MT_UNKNOWN = {"context": "tool", "since_s": 5, "title": "Multi-tool", "name": "Pyro RYT Multi-Tool", "head": None, "keys": "ok",
              "total": 1, "groups": [{"title": "On the controller", "items": [X("Fire", [pad(["RT"]), mo(["Left mouse button"])])]}]}
NONE = dict(MAXLIFT, keys="none", total=0, groups=None)
OLD = dict(GROUND, keys="old")
LONGEST = dict(MAXLIFT, name="Pyro RYT “Black Cherry” Multi-Tool", head="TruHold Tractor Beam Attachment")
LONGEST2 = dict(MAXLIFT, name="MaxLift-II “Keelback” Tractor Beam")
STATES = {"foot": FOOT, "ground": GROUND, "maxlift": MAXLIFT, "mtMining": MT_MINING, "mtUnknown": MT_UNKNOWN,
          "none": NONE, "groundOld": OLD, "longest": LONGEST, "longest2": LONGEST2}
OFF = {"context": "none", "since_s": None, "title": None, "name": None, "head": None, "keys": None, "total": None, "groups": None}

# ------------------------------------------------------------------------------------------ in the page

HANDS_FEED = r"""
(() => {
  const frames = () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  // the view `view` drawn from `model`, the message's `hands` (undefined: none sent), and page.controls `ctl`
  window.__hands = async (view, model, hands, ctl, picks, timers) => {
    const g = window.__trk;
    g.edit = (p) => {
      if (p.board) {
        p.board.view = Object.assign({}, p.board.view, { name: view, picked: false, auto: view });
        p.board.model = JSON.parse(JSON.stringify(model));
        if (picks !== undefined) p.board.picks = picks;
        if (timers !== undefined) p.board.timers = JSON.parse(JSON.stringify(timers));
      }
      if (hands === undefined) delete p.hands; else p.hands = JSON.parse(JSON.stringify(hands));
      if (ctl && p.service) p.service.page = Object.assign({}, p.service.page || {}, { controls: ctl });
      return p;
    };
    if (g.last && g.fn) g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) });
    await frames();
    await frames();
  };
})();
"""

# each row of the hands block: its presses, the icon's id and the caps
PRESSES = r"""Array.from(document.querySelectorAll('#view-host > .hands .ctl__item')).map((r) =>
  Array.from(r.querySelectorAll('dd .kp')).map((p) => [(p.querySelector(':scope > svg use') || { getAttribute: () => null }).getAttribute('href'),
    Array.from(p.querySelectorAll(':scope > .kc')).map((c) => c.textContent)]))"""

# the hands block read back: what is drawn of it
READ = r"""(() => {
  const b = document.querySelector('#view-host > .hands');
  if (!b) return null;
  const vis = (n) => !!n && n.getClientRects().length > 0 && !n.closest('.is-cut');
  const txt = (n) => (n && vis(n) ? n.textContent.replace(/\s+/g, ' ').trim() : null);
  const host = document.getElementById('view-host');
  return {
    cut: b.classList.contains('is-cut'), level: b.dataset.cut, shrink: b.dataset.shrink, step: b.dataset.step || null,
    // the last of the view's own: after it stand at most the free blocks of plan T1049 (T1075)
    last: Array.from(host.children).filter((x) => !x.classList.contains('blk--free')).pop() === b, index: Array.from(host.children).indexOf(b),
    icon: (b.querySelector('.ctl__title > svg use') || { getAttribute: () => null }).getAttribute('href'),
    title: txt(b.querySelector('.ctl__title > span:not(.ctl__more):not(.ctl__old)')),
    more: txt(b.querySelector('.ctl__title > .ctl__more')), old: txt(b.querySelector('.ctl__title > .ctl__old')),
    name: txt(b.querySelector('.hands__name > span:first-child')), head: txt(b.querySelector('.hands__head')),
    q: txt(b.querySelector('.hands__q')),
    groups: Array.from(b.querySelectorAll('.hands__g')).filter(vis).map((g) => ({
      title: txt(g.querySelector('.ctl__sub')),
      rows: Array.from(g.querySelectorAll('.ctl__item')).filter(vis).map((r) => ({
        what: txt(r.querySelector('dt')), presses: r.querySelectorAll('dd .kp').length, level: r.dataset.cut || null })) })),
    levels: Array.from(b.querySelectorAll('.hands__g')).map((g) => Array.from(g.querySelectorAll('.ctl__item')).map((r) => r.dataset.cut || null)),
    minH: b.style.minHeight, box: (() => { const r = b.getBoundingClientRect(); return [r.top, r.height]; })(),
    nameLines: (() => { const n = b.querySelector('.hands__name'); if (!n || !vis(n)) return 0;
      return Math.round(n.getBoundingClientRect().height / parseFloat(getComputedStyle(n).lineHeight || '0') || 1); })(),
  };
})()"""

# the view's own units: per block (outside the hands block) its key, its own cut, its step, each unit of it
# (a [data-cut] node: 1 drawn, 0 dropped, "chip" a head timer chip) and each lead's size; and every box.
# The free blocks (`blk--free`, plan T1049 stage EP3) are not the view's own: they give way to the hands block and come
# back without it, so they are left out here; what they may never cost is `test_page_free.py`'s (T1075)
OWN = r"""(() => {
  const host = document.getElementById('view-host');
  return Array.from(host.children).filter((b) => !b.classList.contains('hands') && !b.classList.contains('blk--free')).map((b) => ({
    key: b.dataset.key || b.className, cut: b.classList.contains('is-cut') || b.classList.contains('is-hollow'),
    step: b.dataset.step || null, grow: +getComputedStyle(b).flexGrow,
    units: Array.from(b.querySelectorAll('[data-cut]')).map((n) => (n.__chip ? 'chip'
           : n.classList.contains('is-cut') || !!n.parentNode.closest('.is-cut') ? 0 : 1)),
    chips: Array.from(b.querySelectorAll('[data-cut]')).filter((n) => n.__chip).map((n) => [n.dataset.cut, n.classList.contains('is-cut') ? 0 : 1]),
    leads: Array.from(b.querySelectorAll('[data-lead]')).map((n) => getComputedStyle(n).fontSize),
    box: (() => { const r = b.getBoundingClientRect(); return [Math.round(r.top), Math.round(r.height)]; })(),
    maxCut: Math.max(-1, ...Array.from(b.querySelectorAll('[data-cut]')).concat(b.dataset.cut ? [b] : [])
                              .filter((n) => !n.__chip).map((n) => +n.dataset.cut)),
  }));
})()"""

SMALL = r"""(() => {
  const b = document.querySelector('#view-host > .hands');
  const out = [], clip = [];
  if (!b) return { small: out, clip: clip, sideways: false };
  const w = document.createTreeWalker(b, NodeFilter.SHOW_TEXT);
  for (let t = w.nextNode(); t; t = w.nextNode()) {
    const p = t.parentElement;
    if (!t.textContent.trim() || !p.getClientRects().length) continue;
    const fs = parseFloat(getComputedStyle(p).fontSize);
    if (fs < 12) out.push([t.textContent.trim().slice(0, 30), fs]);
  }
  for (const n of b.querySelectorAll('*')) {
    if (!n.getClientRects().length || n instanceof SVGElement) continue;
    if (n.scrollWidth > n.clientWidth + 1 && getComputedStyle(n).overflowX !== 'visible') clip.push(n.className);
    const r = n.getBoundingClientRect(), br = b.getBoundingClientRect();
    if (r.right > br.right + 1 || r.left < br.left - 1) clip.push('out:' + n.className);
  }
  const v = document.getElementById('view');
  return { small: out, clip: clip, sideways: v.scrollWidth > v.clientWidth + 1 };
})()"""


def shape(page, frame, want=None):
    """The window of `frame` (with `want`, as tall as gives a view region `want` px high); the region."""
    if want:
        return KP.region(page, frame, want)
    w, h, term = FRAMES[frame]
    page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
    page.size(w, h)
    time.sleep(0.3)
    return page.js("(() => { const r = document.getElementById('view').getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; })()")


def no_strip(model):
    m = copy.deepcopy(model)
    m["controls"] = None
    return m


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class HandsInTheBrowser(unittest.TestCase):
    """The hands block (stage P2) on fed models."""

    measured = {}

    @classmethod
    def setUpClass(cls):
        cls.band = None
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = KP.band_page(cls, cls.edge, (T.GUARD, T.TRK_FEED, HANDS_FEED))
        cls.models = KP.base_models(cls, cls.page)
        cls.models.update(cls.picked(FOOT_VIEWS + ("preflight", "idle")))
        cls.addClassCleanup(cls.write_measured)
        cls.page.call("Page.bringToFront")

    @classmethod
    def picked(cls, names):
        """Each view's model as the band scene's service makes it when the view is picked by hand."""
        out = {}
        pick = cls.edge.new_page(cls.band.url, before=(T.GUARD, T.EDIT, "window.__edit = (p) => { window.__seen = p; return p; };"))
        try:
            if not pick.wait("!!window.__seen", 20):
                raise AssertionError("the picking page drew nothing")
            for name in names:
                a = pick.js("window.scdash.post('/api/view', %s)" % json.dumps({"view": name}))
                assert a.get("ok"), (name, a)
                if not pick.wait("(() => { const b = window.__seen.board; return b.view.name === %s && !!b.model; })()" % json.dumps(name), 20):
                    raise AssertionError("no %s model" % name)
                out[name] = pick.js("window.__seen.board.model")
            pick.js("window.scdash.post('/api/view/live', {})")
        finally:
            pick.close()
        return out

    @classmethod
    def write_measured(cls):
        if os.environ.get("HANDS_MEASURED") and cls.measured:
            Path(os.environ["HANDS_MEASURED"]).write_text(json.dumps(cls.measured, indent=1, sort_keys=True), encoding="utf-8")

    def show(self, view, model, hands=None, ctl="show", picks=None, timers=None):
        self.page.js("window.__trk.errs = []")
        opt = lambda x: "undefined" if x is None else json.dumps(x)
        self.page.js("window.__hands(%s, %s, %s, %s, %s, %s)" % (json.dumps(view), json.dumps(model), opt(hands), json.dumps(ctl),
                                                                 opt(picks), opt(timers)))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className.startsWith('v v--%s')" % view, 10), view)
        time.sleep(0.35)

    def model(self, view):
        if view == "crafting":                     # the cards' view, not the blueprint table in its place
            return dict(copy.deepcopy(self.models[view]), nothing_picked=False)
        return no_strip(self.models[view]) if view in STRIP_VIEWS else copy.deepcopy(self.models[view])

    def crowded(self, view):
        """The view's model crowded with its own content, and the board's timers (KY-V19): Contracts with the
        tracker's fullest screen (twelve held, four more) and an "Ended this session" list, Refinery with five rows
        to refine, two to leave, its own timer and a note, Now with three long notes and three other timers; every
        view's board with four running timers, so the views with a head (Mission, Refinery, Crafting, Selling)
        draw a timer chip (Now and Contracts have no head chip: `headBlock` is not theirs)."""
        now = int(time.time() * 1000)
        timers = [{"id": "crowd%d" % i, "kind": "refinery" if i < 2 else "quick", "label": "Invented timer %d" % i,
                   "where": "Invented Station %d" % i, "where_short": "INV-L%d" % i, "text": "ready at %d:40 PM" % (i + 5),
                   "state": "running", "started_ms": now - 600000, "ready_ms": now + 3600000 * (i + 1),
                   "source": "log" if i < 2 else "quick"} for i in range(4)]
        m = self.model(view)
        if view == "contracts":
            screens = T.trk_screens()
            m = dict(screens["a4-fullest"][0], ended=screens["a13-ended-fullest"][0]["ended"])
        elif view == "refinery":
            m["refine"] = [{"ore": ore, "date": None, "bonus": "+%d%%" % (9 - i), "positive": True}
                           for i, ore in enumerate(("Borase", "Iron", "Copper", "Tungsten", "Beryl"))]
            m["leave"] = [{"ore": ore, "why": "worth less refined"} for ore in ("Quartz", "Aluminum")]
            m["timers"] = [dict(timers[0], where_short="here")]
            m["note"] = "Refine every line, keep the target-quality lots."
        elif view == "now":
            m["timer"] = dict(timers[0])
            m["notes"] = ["An invented note %d, long enough to wrap in a narrow column of the view" % i for i in range(3)]
        return m, timers

    def read(self):
        return self.page.js(READ)

    def own(self):
        return self.page.js(OWN)

    def no_errors(self):
        self.assertEqual(self.page.js("window.__trk.errs"), [])
        self.assertFalse(self.page.js("!!document.querySelector('.vfail')"), "the view could not be drawn")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    def capture(self, name, what=None):
        if os.environ.get("HANDS_CAPTURES"):
            d = Path(os.environ["HANDS_CAPTURES"])
            d.mkdir(parents=True, exist_ok=True)
            self.page.screenshot(d / name)
        if what is not None:
            self.measured[name] = what

    def drawn(self, r):
        """What a screen drew of the block, for measured.json."""
        if not r or r["cut"]:
            return {"block": "dropped"}
        return {"rows": sum(len(g["rows"]) for g in r["groups"]), "step": r["step"] or "18", "more": r["more"]}

    # --- KY-V18: every state, read back
    def test_every_state_drawn_and_read_back(self):
        shape(self.page, "P-on")
        want = {"foot": ("On foot", None, None, None, ["On the controller"]),
                "ground": ("Ground vehicle", "Anvil Ballista Dunestalker", None, None, ["On the controller", "Keyboard and mouse only"]),
                "maxlift": ("Tractor beam", "MaxLift Tractor Beam", None, None, ["On the controller", "Keyboard and mouse only"]),
                "mtMining": ("Mining attachment", "Pyro RYT Multi-Tool", "OreBit Mining Attachment", None,
                             ["On the controller", "Keyboard and mouse only"]),
                "mtUnknown": ("Multi-tool", "Pyro RYT Multi-Tool", None, None, ["On the controller"]),
                "none": ("Tractor beam", "MaxLift Tractor Beam", None, "?", []),
                "groundOld": ("Ground vehicle", "Anvil Ballista Dunestalker", None, None, ["On the controller", "Keyboard and mouse only"]),
                "longest": ("Tractor beam", LONGEST["name"], "TruHold Tractor Beam Attachment", None,
                            ["On the controller", "Keyboard and mouse only"]),
                "longest2": ("Tractor beam", LONGEST2["name"], None, None, ["On the controller", "Keyboard and mouse only"])}
        for key, H in STATES.items():
            with self.subTest(state=key):
                self.show("now", self.model("now"), H)
                self.no_errors()
                r = self.read()
                self.assertIsNotNone(r, "no block")
                self.capture("e3-%s_now_P-on.png" % key, self.drawn(r))
                title, name, head, q, groups = want[key]
                self.assertEqual(r["icon"], "#i-pad")
                self.assertEqual((r["title"], r["name"], r["head"], r["q"]), (title, name, head, q))
                if r["cut"]:
                    continue
                self.assertEqual([g["title"] for g in r["groups"]], groups[:len(r["groups"])])
                self.assertEqual(r["old"], "keys may be out of date" if H["keys"] == "old" else None)
                sent = sum(len(g["items"]) for g in (H["groups"] or []))
                drawn = sum(len(g["rows"]) for g in r["groups"])
                n = max(0, H["total"] - drawn) if H["keys"] != "none" else H["total"]
                self.assertEqual(r["more"], ("+%d more in the rig reference" % n) if n else None)
                self.assertLessEqual(drawn, sent)
                text = self.page.js("document.querySelector('#view-host > .hands').textContent")
                self.assertNotIn(str(H["since_s"]) + " s", text) if H["since_s"] else None
                if key.startswith("longest") and r["step"] in (None, "18"):
                    self.assertEqual(r["nameLines"], 1, "the longest name on one line at 18 px")

    def test_since_s_alone_rebuilds_nothing(self):
        shape(self.page, "P-on")
        self.show("now", self.model("now"), MAXLIFT)
        self.page.js("document.querySelector('#view-host > .hands').__mark = 1")
        self.show("now", self.model("now"), dict(MAXLIFT, since_s=43))
        self.assertEqual(self.page.js("(document.querySelector('#view-host > .hands') || {}).__mark || 0"), 1)
        self.show("now", self.model("now"), dict(MAXLIFT, since_s=44, name="MaxLift Tractor Beam B"))
        self.assertEqual(self.page.js("(document.querySelector('#view-host > .hands') || {}).__mark || 0"), 0)

    # --- KY-V16, KY-V17: where it is drawn
    def test_drawn_exactly_where_it_should_be(self):
        shape(self.page, "P-off")
        count = "document.querySelectorAll('#view-host > .ctl').length"
        for view in STRIP_VIEWS + FOOT_VIEWS:
            with self.subTest(view=view):
                self.show(view, self.model(view), MAXLIFT)
                self.no_errors()
                r = self.read()
                self.assertIsNotNone(r, "no block on %s" % view)
                self.assertEqual(self.page.js(count), 1)
                if view in FOOT_VIEWS:
                    self.assertTrue(r["last"], "the view's last block")
                    self.assertGreaterEqual(float(r["level"]), BAND["block"])   # lifted over a higher level of the view's (Selling)
                    self.assertEqual(round(float(r["shrink"]) - float(r["level"]), 2), round(BAND["steps"] - BAND["block"], 2))
                else:
                    self.assertEqual(float(r["level"]), STRIP_LEVEL[view])
                    self.assertEqual(float(r["shrink"]), 8)
                    self.assertEqual([x for x in r["levels"][1]], ["7.5"] * 4)
                    # the strip's own place: the block stands where the strip stood
                    self.show(view, self.models[view], MAXLIFT)
                    strip = self.page.js("Array.from(document.getElementById('view-host').children).indexOf(document.querySelector('#view-host > .ctl'))")
                    self.assertFalse(self.page.js("!!document.querySelector('#view-host > .hands')"), "never beside a strip")
                    self.assertEqual(self.page.js(count), 1)
                    self.assertEqual(r["index"], strip)
        # rows past the sixth at the strip's row level
        self.show("mining", self.model("mining"), FOOT)
        self.assertEqual(self.read()["levels"][0], [None] * 6 + ["2.45"] * 10)
        self.show("cargo", self.model("cargo"), FOOT)
        self.assertEqual(self.read()["levels"][0], [None] * 6 + ["7"] * 10)
        self.show("now", self.model("now"), GROUND)
        self.assertEqual(self.read()["levels"], [[None] * 6 + ["9.3"] * 5, ["9.5"] * 3])
        for view in ("preflight", "idle"):
            with self.subTest(view=view):
                self.show(view, self.models[view], FOOT)
                self.assertIsNone(self.read())
        self.show("reference", {"view": "reference"}, FOOT)
        self.assertIsNone(self.read())
        self.show("contracts", {"view": "other"}, FOOT)                  # no model: the view's frame only
        self.assertIsNone(self.read())
        self.show("mining", self.model("mining"), FOOT, picks={"showing": None})   # the ore table in Mining's place
        self.assertTrue(self.page.js("!!document.querySelector('#view-host > .otab')"))
        self.assertIsNone(self.read())
        self.show("combat", dict(self.model("combat"), downed=True), FOOT)
        self.assertIsNone(self.read())
        for ctx in ("rig", "none", "ROCK", None):
            self.show("now", self.model("now"), dict(FOOT, context=ctx))
            self.assertIsNone(self.read(), ctx)
        self.show("now", self.model("now"), None)                       # a service from before stage K4
        self.assertIsNone(self.read())

    def test_hide_draws_none_of_it(self):
        shape(self.page, "P-off")
        for view in ("now", "cargo"):
            self.show(view, self.model(view), FOOT, ctl="hide")
            self.no_errors()
            self.assertFalse(self.page.js("!!document.querySelector('.hands, .hands__g, .hands__name, .hands__q')"))
        self.show("now", self.model("now"), FOOT, ctl="show")
        self.assertIsNotNone(self.read())

    # --- KY-V19, KY-V20: the view never pays, but for the chip
    def test_the_view_never_pays_but_for_the_chip(self):
        # each view crowded with its own content (`crowded`) in every shape and at two smaller regions, and at the full
        # region also with the band scene's own model, the one the design's captures compare with (e3-foot_*; the
        # crowded screens are e3-crowd_*)
        for view in FOOT_VIEWS:
            for frame in FRAMES:
                full = shape(self.page, frame)
                for tall in (None, full[1] - 200, full[1] - 450):
                    if tall:
                        shape(self.page, frame, tall)
                    for kind in (("band", "crowd") if tall is None else ("crowd",)):
                        with self.subTest(view=view, frame=frame, tall=tall, kind=kind):
                            model, timers = (self.model(view), None) if kind == "band" else self.crowded(view)
                            if view == "now":             # a place's services go before the hands block (T1079):
                                model = dict(model, site=None)       # test_page_shops.py's matter
                            self.show(view, model, OFF, timers=timers)
                            base = self.own()
                            self.show(view, model, FOOT, timers=timers)
                            self.no_errors()
                            got, r = self.own(), self.read()
                            strip = lambda xs: [dict(x, units=[u for u in x["units"] if u != "chip"], chips=None, box=None, maxCut=None)
                                                for x in xs]
                            self.assertEqual(strip(got), strip(base))
                            lift = round(float(r["level"]) - BAND["block"], 2)   # the band lifted over a view's own higher level
                            self.assertTrue(all(x["maxCut"] < float(r["level"]) for x in got), [x["maxCut"] for x in got])
                            if lift:
                                self.assertEqual(lift, round(int(round(max(x["maxCut"] for x in got) - BAND["block"], 2) * 10 + 1e-9) / 10 + 0.1, 2))
                            self.assertEqual(float(r["shrink"]), round(BAND["steps"] + lift, 2))
                            for x in got:                                    # every chip is in the band while the block is there
                                self.assertTrue(all(float(c[0]) == round(BAND["chip"] + lift, 2) for c in x["chips"]), x["chips"])
                            if kind == "crowd" and view not in ("now", "contracts"):   # the views with a head draw the chip
                                self.assertTrue(any(x["chips"] for x in got), "no timer chip in the head")
                            if tall is None:
                                self.capture("e3-%s_%s_%s.png" % ("foot" if kind == "band" else "crowd", view, frame), self.drawn(r))
                            # and back: no chip keeps the raised level
                            self.show(view, model, OFF, timers=timers)
                            self.assertTrue(all(float(c[0]) == 6 for x in self.own() for c in x["chips"]))
        # Now in landscape with the terminal on (the design's region): the block gives way whole
        shape(self.page, "L-on")
        self.show("now", self.model("now"), FOOT)
        self.capture("e3-foot_now_L-on.png", self.drawn(self.read()))

    def test_the_band_s_levels_read_from_the_document(self):
        shape(self.page, "P-off")
        self.show("now", self.model("now"), GROUND)
        r = self.read()
        lv = self.page.js("""(() => { const b = document.querySelector('#view-host > .hands');
            return { shrink: +b.dataset.shrink, later: +b.querySelector('.hands__g:nth-of-type(2) .ctl__item').dataset.cut,
                     rows: +b.querySelector('.hands__g .ctl__item:nth-child(7)').dataset.cut, block: +b.dataset.cut,
                     chips: Array.from(document.querySelectorAll('#view-host [data-cut]')).filter((n) => n.__chip).map((n) => +n.dataset.cut),
                     subs: Array.from(b.querySelectorAll('.hands__g > .ctl__sub')).map((n) => n.dataset.cut || null) }; })()""")
        self.assertGreater(lv["shrink"], lv["later"])
        self.assertGreater(lv["later"], lv["rows"])
        self.assertGreater(lv["rows"], BAND["chip"])
        self.assertGreater(BAND["chip"], lv["block"])
        self.assertTrue(all(c == BAND["chip"] for c in lv["chips"]))
        self.assertEqual(lv["subs"], [None, None], "no sub-head has a level of its own")
        self.assertEqual(r["levels"][0][:6], [None] * 6)
        # a group with no drawn row draws no sub-head
        gone = self.page.js("""(() => { const g = document.querySelectorAll('#view-host > .hands .hands__g')[1];
            g.querySelectorAll('.ctl__item').forEach((n) => n.classList.add('is-cut'));
            const s = g.querySelector('.ctl__sub').getClientRects().length;
            g.querySelectorAll('.ctl__item').forEach((n) => n.classList.remove('is-cut')); return s; })()""")
        self.assertEqual(gone, 0)

    # --- KY-V21: the held height
    # Which held view meets a taller list on the swap (plan §4.11: "A taller list makes the block taller and is fitted
    # in the usual order; the new height is then the one held"). On Now the fit draws the sixteen on-foot rows, and the
    # MaxLift's seven are shorter; on Cargo, in the strip's place, it cuts the on-foot block to twelve rows at 12 px
    # (187.7 px), and the MaxLift's five two-device rows with its name line need 189.9 px at 12 px [seen, Dec 14, T807].
    TALLER = {"now": False, "cargo": True}
    NATURAL = """(() => { const b = document.querySelector('#view-host > .hands'); const m = b.style.minHeight;
        b.style.minHeight = ''; const h = b.getBoundingClientRect().height; b.style.minHeight = m; return h; })()"""

    def test_the_held_height(self):
        for view in ("now", "cargo"):
            with self.subTest(view=view):
                shape(self.page, "P-on")
                self.show(view, self.model(view), FOOT)
                time.sleep(1.0)                          # the region settles (the band's live rows), then a render holds
                self.show(view, self.model(view), FOOT)
                first, own = self.read(), self.own()
                self.assertFalse(first["cut"])
                self.page.js("Array.from(document.getElementById('view-host').children).forEach((n) => { n.__m = 1; })")
                rebuilt = ("Array.from(document.getElementById('view-host').children)"
                           ".filter((n) => !n.__m && !n.classList.contains('hands')).map((n) => n.dataset.key)")
                # a shorter list (one row) only leaves room inside the block: its box, and every box of the view's own, stay
                self.show(view, self.model(view), MT_UNKNOWN)
                short = self.read()
                self.assertEqual(short["box"], first["box"], "a shorter list keeps the block's box")
                self.assertLess(self.page.js(self.NATURAL), short["box"][1] - 1, "the one-row block is held, not its own height")
                self.assertEqual(self.own(), own, "nothing of the view's own moves")
                self.assertEqual(self.page.js(rebuilt), [], "a block of the view's own rebuilt by a message that changed only `hands`")
                self.show(view, self.model(view), FOOT)
                self.assertEqual(self.read()["box"], first["box"])
                self.assertEqual(self.own(), own)
                # the MaxLift: held where its list is no taller, else the block grows by what its list needs, from the top
                self.show(view, self.model(view), MAXLIFT)
                swap = self.read()
                self.assertEqual(self.page.js(rebuilt), [], "a block of the view's own rebuilt by a message that changed only `hands`")
                self.capture("e3-swap_%s_P-on.png" % view if view == "now" else "e3-maxlift_cargo_P-on.png", self.drawn(swap))
                after = self.own()
                if self.TALLER[view]:
                    grew = swap["box"][1] - first["box"][1]
                    self.assertGreater(grew, 1, "the MaxLift's list is taller here")
                    self.assertAlmostEqual(self.page.js(self.NATURAL), swap["box"][1], delta=0.01, msg="grown to its list, no more")
                    self.assertAlmostEqual(swap["box"][0] + swap["box"][1], first["box"][0] + first["box"][1], delta=1)
                    # nothing of the view's own is cut, stepped or moved: only a block that stretches into the view's
                    # spare room (Cargo's `.act__main`, flex-grow) gives the growth back from its foot
                    self.assertEqual(len(after), len(own))
                    for a, o in zip(after, own):
                        if a["grow"] > 0:
                            self.assertEqual(a["box"][0], o["box"][0], a["key"])
                            self.assertLessEqual(o["box"][1] - a["box"][1], grew + 1, a["key"])
                            a, o = dict(a, box=None), dict(o, box=None)
                        self.assertEqual(a, o, "nothing of the view's own moves")
                else:
                    self.assertEqual(swap["box"], first["box"], "the block keeps its box")
                    self.assertEqual(after, own, "nothing of the view's own moves")
                # and on foot again: the box the MaxLift left is the one held now
                self.show(view, self.model(view), FOOT)
                self.assertEqual(self.read()["box"], swap["box"])
                self.assertEqual(self.own(), after)
                # each event that ends a hold renders with no min-height
                grown = self.model(view)
                if view == "now":
                    grown["notes"] = list(grown.get("notes") or []) + ["A note the view gained"]
                else:
                    grown["head"] = "An invented head line"   # the head block's data: a change of the view's own blocks
                self.show(view, self.model(view), FOOT)
                self.show(view, grown, MAXLIFT)
                self.assertEqual(self.read()["minH"], "", "the view's own data changed")
                self.show(view, self.model(view), FOOT)
                self.show(view, self.model(view), FOOT)
                shape(self.page, "P-off")                # the region's size
                self.assertTrue(self.page.wait("document.querySelector('#view-host > .hands').style.minHeight === ''", 5))
                self.show(view, self.model(view), FOOT, ctl="hide")
                self.show(view, self.model(view), MAXLIFT, ctl="show")
                self.assertEqual(self.read()["minH"], "", "page.controls changed")
                self.show(view, self.model(view), FOOT)
                self.show(view, self.model(view), OFF)     # a seat: no block
                self.show(view, self.model(view), MAXLIFT)  # and back
                self.assertEqual(self.read()["minH"], "", "after a render with no block")
        # a shorter list held in Selling too
        shape(self.page, "P-on")
        self.show("selling", self.model("selling"), FOOT)
        self.show("selling", self.model("selling"), MAXLIFT)
        self.capture("e3-swap_selling_P-on.png", self.drawn(self.read()))

    def test_a_dropped_block_holds_nothing(self):
        shape(self.page, "L-on")
        self.show("now", self.model("now"), FOOT)
        self.page.js("document.querySelector('#view-host > .hands').style.minHeight = '5000px'")   # as if held
        self.show("now", self.model("now"), FOOT)
        r = self.read()
        if r["cut"]:
            self.assertEqual(r["minH"], "")

    # --- KY-V22: three columns at 1,500 px and more
    def test_three_columns_in_a_wide_region(self):
        cols = "getComputedStyle(document.querySelector('#view-host > .hands .ctl__list')).gridTemplateColumns.split(' ').length"
        full = shape(self.page, "L-off")
        self.assertGreaterEqual(full[0], 1500)
        self.show("travel", self.model("travel"), GROUND)
        self.capture("e3-ground_travel_L-off.png", self.drawn(self.read()))
        self.assertEqual(self.page.js(cols), 3)
        shape(self.page, "P-on")
        self.show("travel", self.model("travel"), GROUND)
        self.capture("e3-ground_travel_P-on.png", self.drawn(self.read()))
        self.assertEqual(self.page.js(cols), 2)

    # --- KY-V27: no text under 12 px, nothing clipped
    def test_nothing_under_12_px_nothing_clipped(self):
        for frame in FRAMES:
            for H in (FOOT, LONGEST, LONGEST2, GROUND):
                with self.subTest(frame=frame, name=H["name"]):
                    shape(self.page, frame)
                    self.show("cargo", self.model("cargo"), H)
                    self.page.js("(() => { const b = document.querySelector('#view-host > .hands'); if (b) b.dataset.step = '12'; })()")
                    got = self.page.js(SMALL)
                    self.assertEqual(got["small"], [])
                    self.assertEqual(got["clip"], [])
                    self.assertFalse(got["sideways"])

    # --- KY-V28: hostile shapes, a name with markup
    def test_hostile_shapes_are_left_out(self):
        shape(self.page, "P-off")
        cases = [
            ("a string", "foot", False),
            ("title missing", dict(FOOT, title=None), False),
            ("title a number", dict(FOOT, title=5), False),
            ("name an object", dict(MAXLIFT, name={"x": 1}), False),
            ("groups a string", dict(FOOT, groups="many"), "?"),
            ("groups null, keys ok", dict(FOOT, groups=None), "?"),
            ("keys unknown", dict(FOOT, keys="maybe"), "?"),
            ("groups of junk", dict(FOOT, groups=[None, 5, {"title": 3, "items": []}, {"title": "T", "items": "x"}]), "?"),
            ("items of junk", dict(FOOT, groups=[{"title": "T", "items": [None, {"what": 4}, {"what": "Ok", "inputs": {"dev": "kb"}},
                                                                               X("Fine", [kb(["F"])])]}]), 1),
            ("odd presses", dict(FOOT, groups=[{"title": "T", "items": [X("Odd", [K("zz", ["Q"]), {"dev": "kb", "parts": "Q"}, kb([]), kb(["w"] * 40), {"dev": "kb", "parts": ["P"], "was": 7}])]}]), 1),
            ("total negative", dict(FOOT, total=-4), 16),
            ("three groups, 40 rows", dict(FOOT, groups=[{"title": "G%d" % i, "items": FOOT16 * 1} for i in range(3)], total=48), 16),
            ("markup", dict(MAXLIFT, title="<b>T</b>", name="<img src=x onerror=alert(1)>", head="<i>h</i>",
                            groups=[{"title": "<b>g</b>", "items": [X("<b>what</b>", [kb(["<b>K</b>"])])]}]), 1),
        ]
        for label, H, want in cases:
            with self.subTest(case=label):
                self.show("now", self.model("now"), H)
                self.no_errors()
                self.assertTrue(self.page.js("document.querySelectorAll('#view-host > .blk').length > 1"), "the view stands")
                r = self.read()
                if want is False:
                    self.assertIsNone(r)
                elif want == "?":
                    self.assertEqual(r["q"], "?")
                    self.assertEqual(r["groups"], [])
                else:
                    self.page.js("(() => { document.querySelector('#view-host > .hands').style.minHeight = ''; })()")
                    n = self.page.js("document.querySelectorAll('#view-host > .hands .ctl__item').length")
                    self.assertEqual(n, want)
                    self.assertLessEqual(self.page.js("document.querySelectorAll('#view-host > .hands .hands__g').length"), 2)
                if label == "markup":
                    self.assertEqual((r["title"], r["name"], r["head"]), ("<b>T</b>", "<img src=x onerror=alert(1)>", "<i>h</i>"))
                    self.assertFalse(self.page.js("!!document.querySelector('#view-host > .hands b, #view-host > .hands img, #view-host > .hands i')"))
                if label == "total negative":
                    self.assertIsNone(r["more"])

    # --- KY-V18: ordered, then cut (review T803 F4: the hands block cut an item's inputs to six first)
    def test_the_controller_s_press_comes_before_the_cut(self):
        shape(self.page, "P-off")
        ten = [kb(["K%d" % i]) for i in range(9)] + [pad(["RB"])]
        far = [kb(["F%d" % i]) for i in range(69)] + [pad(["LB"])]          # the pad 70th: past the 64 looked at
        self.show("now", self.model("now"), dict(FOOT, total=2, groups=[{"title": "On the controller",
                                                                         "items": [X("Ten inputs", ten), X("Seventy inputs", far)]}]))
        self.no_errors()
        self.assertEqual(self.page.js(PRESSES), [[["#i-pad", ["RB"]]] + [["#i-kb", ["K%d" % i]] for i in range(5)],
                                                [["#i-kb", ["F%d" % i]] for i in range(6)]])

    # --- KY-V18: "+N more" capped as the keyboard-only list's (KEYS_MORE_MAX, 9,999; T821): an absurd `total`
    # prints a plain figure, never "+1e+300 more"
    def test_an_absurd_total_says_a_plain_capped_more(self):
        shape(self.page, "P-off", 3000)
        for H, cap in ((dict(FOOT, total=1e300), 9999), (dict(FOOT, total=10000), 9999), (dict(FOOT, total=9999), 9999),
                       (dict(FOOT, total=60), 60), (dict(FOOT, keys="none", total=1e300), 9999)):
            with self.subTest(total=H["total"], keys=H["keys"]):
                self.show("now", self.model("now"), H)
                self.no_errors()
                r = self.read()
                self.assertFalse(r["cut"])
                drawn = sum(len(g["rows"]) for g in r["groups"])
                self.assertEqual(drawn, 16 if H["keys"] != "none" else 0)
                self.assertEqual(r["more"], "+%d more in the rig reference" % (cap - drawn))


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class HandsFromTheService(unittest.TestCase):
    """The service's `hands` reaches the page (stage K4): read over HTTP, then drawn as the payload says."""

    def test_the_payload_carries_hands(self):
        sc = KP.service_scene()
        sc.start()
        self.addCleanup(sc.stop)
        got = SH.first_state(sc.port)                   # the scene's payload: GET /api/state
        self.assertIn(got["hands"]["context"], ("rig", "ground", "tool", "foot", "none"))
        edge = T.Edge(T.find_edge())
        self.addCleanup(edge.close)
        page = KP.service_page(self, sc, edge)
        shape(page, "P-off", 3000)                     # room for all of it: the fit drops the later group first on a full Now
        # seated on Mining: the hands on the rig, every other key null, no block
        sc.stream.seat(speed=611.0, fuel=0.9964, gear="RETRACTED", power=T._power_all())
        m = KP.pick(self, page, "mining", "!!m.hands && m.hands.context === 'rig'")
        self.assertEqual(m["hands"], dict(OFF, context="rig"))
        self.assertEqual(SH.state(sc.port)["hands"], m["hands"])
        self.assertIsNone(page.js(READ))
        # on foot on Now: the list's foot list, the controller's items first, and the page draws it
        sc.stream.foot()
        m = KP.pick(self, page, "now", "!!m.hands && m.hands.context === 'foot'")
        h = m["hands"]
        self.assertEqual(SH.state(sc.port)["hands"]["context"], "foot")
        self.assertIn(h["keys"], ("ok", "old"), h)
        self.assertEqual((h["title"], h["name"], h["head"], h["since_s"], h["total"]), ("On foot", None, None, None, 3))
        self.assertEqual([(g["title"], [x["what"] for x in g["items"]]) for g in h["groups"]],
                         [("On the controller", ["Jump", "Firearm - Attack"]), ("Keyboard and mouse only", ["Crouch"])])
        page.js("(() => { const b = document.querySelector('#view-host > .hands'); if (b) b.style.minHeight = ''; })()")
        r = page.js(READ)
        self.assertIsNotNone(r, "the page drew no hands block")
        self.assertEqual((r["cut"], r["title"], r["old"] is not None), (False, "On foot", h["keys"] == "old"), r)
        self.assertEqual([(g["title"], [x["what"] for x in g["rows"]]) for g in r["groups"]],
                         [(g["title"], [x["what"] for x in g["items"]]) for g in h["groups"]], r)
        self.assertEqual(page.js(PRESSES), [[list(p) for p in KP.drawn_presses(x["inputs"])] for g in h["groups"] for x in g["items"]])


if __name__ == "__main__":
    unittest.main()
