"""The readings in the free lower part of the live views (plan T1049 stage EP3; requirements R-E16 and R-E17).

A live view's model may carry `free` (`views._free`): sections of the Ship and Me pages, drawn at the foot of the view
while it has room. The page's `freeFit()` gives them up before anything of the view's own and never lets one cost the
view a pixel, with one exception, the lead's ruling of Dec 19: a block that says there is nothing to show (`.empty`)
gives up the height it stretched to, its words whole, at their size, in the middle of the room that is left.

- `NothingMoves`: the design's states in the four frames, with `free` and with it null: every own block's place, height,
  cut and type step the same (R-E16). With `EP3_CAPTURES` naming a folder each state is captured there, named as the
  design's are (`free-travel_P-off.png`), beside the same view without (`..._null.png`), with `measured.jsonl`.
- `FirstToGo`, `ThePlace`, `Empty`: a view filled to a pixel; which section goes; the foot and the gaps.
- `NoFlicker`: the 48 px to come back; values that change; alerts and a contract that come and go; seat to foot (R-E17).
- `AsBefore`: the pinned markup of the seven views on a payload without `free` (made on main before this stage).
- `Hands`: the controls block's place, height and level; `What`: stale, unknown, null, absent, hostile; `TheSections`: a label and
  the weapons' heads stand apart; `Cost`: the time of 60 messages.

Every value is invented. The browser tests skip without Edge.
Run: `python -m unittest discover -s dashboard/tests -p "test_page_free.py"`.
"""
import copy
import hashlib
import json
import os
import time
import types
import unittest
import unittest.mock
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_band_fields as BF
import test_page_browser as T
import test_page_qt as QT
import test_page_status as PS
import test_views as TV
import test_views_combat as TVC
import test_views_tracker as TVT
from scdash import refdata
from scdash import views as VW

FRAMES = tuple(BF.FRAMES)
SEAT, FOOT = ("flight", "doors"), ("vitals", "surroundings")
COMBAT = ("weapons", "lamps", "flight", "doors")
VIEWS = ("now", "travel", "combat", "mining", "salvage", "cargo", "mission")

# `__fr.show(view, model, opt)`: the payload's view, model, band, alerts and hands; the bottom row in two halves, the
# controls shown or not, as the user has them
FEED = r"""
(() => {
  const two = () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  window.__fr = { two: two, show: async (name, model, opt) => {
    const g = window.__trk, cp = (x) => JSON.parse(JSON.stringify(x));
    g.edit = (p) => {
      if (p.board) {
        p.board.readouts = cp(opt.readouts || null);
        p.board.view = Object.assign({}, p.board.view, { name: name, rule: "test", picked: !!opt.picked, auto: name });
        p.board.model = cp(model);
        p.board.alerts = cp(opt.alerts || []);
        p.board.plan = null; p.board.plan_note = null;
      }
      p.hands = cp(opt.hands || null);                        // what is in the hands, for the controls block
      p.service = Object.assign({}, p.service || {}, { stats: { on: true }, page: Object.assign({}, (p.service || {}).page || {}, { controls: opt.hands ? "show" : "hide" }) });
      return p;
    };
    if (g.last && g.fn) g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) });
    if (!opt.quick) { await two(); await two(); }
  } };
})();
"""

# the view's blocks as they are drawn, the free ones apart; `state`: every own element that the fit marks
READ = r"""
(() => {
  const H = document.getElementById("view-host"), V = document.getElementById("view"), r2 = (x) => Math.round(x * 100) / 100;
  const drawn = (n) => n.getClientRects().length > 0, box = (n) => { const b = n.getBoundingClientRect(); return [r2(b.top), r2(b.height)]; };
  const all = Array.from(H.children), free = all.filter((n) => n.classList.contains("blk--free")), own = all.filter((n) => !n.classList.contains("blk--free"));
  const vb = V.getBoundingClientRect(), cs = getComputedStyle(V), out = { view: H.className, region: [Math.round(vb.width), Math.round(vb.height)] };
  out.foot = r2(vb.bottom - parseFloat(cs.paddingBottom));
  out.pad = cs.paddingBottom;
  out.own = own.map((n) => ({ key: n.dataset.key, cls: n.className, box: box(n) }));
  out.state = own.flatMap((n) => [n, ...n.querySelectorAll("*")]).map((n, i) => [i, n.classList.contains("is-cut"), n.classList.contains("is-hollow"), n.dataset.step || "", n.style.fontSize, n.dataset.lines || ""])
    .filter((x) => x.slice(1).some(Boolean)).map((x) => x.join("|"));
  out.free = free.map((n) => ({ key: n.dataset.key, cls: n.className, cut: n.classList.contains("is-cut"), box: box(n), title: n.querySelector(".sx__t").firstChild.data,
    cuts: n.querySelectorAll("[data-cut], [data-shrink]").length + (n.dataset.cut !== undefined ? 1 : 0) }));
  const e = H.querySelector(":scope > .empty");
  if (e) {
    const t = e.querySelector(".empty__t"), w = Array.from(e.children).map((n) => ({ text: n.textContent, size: getComputedStyle(n).fontSize, lines: n.getClientRects().length, box: box(n), past: n.scrollWidth > n.clientWidth + 1 || n.scrollHeight > n.clientHeight + 1 }));
    const a = e.children[0].getBoundingClientRect(), z = e.lastElementChild.getBoundingClientRect(), b = e.getBoundingClientRect();
    out.empty = { words: w, above: r2(a.top - b.top), below: r2(b.bottom - z.bottom) };
  }
  const last = own.filter(drawn).map((n) => n.getBoundingClientRect().bottom);
  out.room = last.length ? r2(out.foot - Math.max(...last)) : null;
  out.over = V.classList.contains("is-over");
  out.scrolls = V.scrollHeight > V.clientHeight + 1 || V.scrollWidth > V.clientWidth + 1 || document.documentElement.scrollHeight > window.innerHeight + 1;
  const small = [];
  for (const el of H.querySelectorAll(".blk--free *")) {
    if (el.closest("svg") || !drawn(el) || !Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.data.trim())) continue;
    if (parseFloat(getComputedStyle(el).fontSize) < 17.99) small.push(el.className);
  }
  out.small = small;
  const hands = H.querySelector(':scope > [data-key="hands"]');
  out.hands = hands ? { box: box(hands), level: hands.dataset.cut, shrink: hands.dataset.shrink, held: hands.style.minHeight !== "" } : null;
  return out;
})()
"""


# ------------------------------------------------------------------------------------------ the models
def free(*keys, state=None, stale=False):
    """A view's `free`: the status pages' own sections (R-E15), by their keys."""
    ship, me = PS.ship(state or "flight"), PS.me(state or "rest")
    have = {s["key"]: s for m in (ship, me) for s in m["status"]["sections"]}
    return {"stale": stale, "sections": [copy.deepcopy(have[k]) for k in keys]}


def made():
    """The design's states: {name: (view, model, seated)}, every model made by `views` from an invented session."""
    undo = []
    holder = types.SimpleNamespace(addCleanup=lambda f, *a, **k: undo.append((f, a, k)))
    prices = unittest.mock.patch.dict(os.environ, {refdata.PRICES_ENV: str(Path(__file__).with_name("no-prices.json"))})   # never this PC's own table: the pins are made without one
    prices.start()
    holder.addCleanup(prices.stop)
    import test_catalogs as TC
    try:
        ref, VR = TVT.tables(holder, pay=TC.PAY), TVT.VR
        one = TVT.Play(ref).accept(VR.B, VR.BOUNTY).set(VR.B, internal="Guild_Bounty_Easy_01").objective(VR.B, TVT.WORK)
        six, none = TVT.models(one.st), TVT.models(TVT.Play(ref).st)
        aboard = TVC.aboard(TVT.Play(ref)).st
        alone = VW.model(TVT.ctx_of(TV.read("run_a.log").state), "mining", {"name": "mining"})
        out = {"now": ("now", six["now"], True), "now-foot": ("now", six["now"], False), "now-note": ("now", dict(copy.deepcopy(six["now"]), notes=["Invented note"]), True), "now-bare": ("now", none["now"], True), "now-bare-foot": ("now", none["now"], False),
               "travel": ("travel", QT.travel(qt=QT.QT["travel"]), True), "travel-plan": ("travel", QT.travel(full=True), True),
               "combat-none": ("combat", TVC.combat(aboard, on_foot=False), True), "combat": ("combat", BF.combat_models()["plain"], True), "combat-foot": ("combat", six["combat"], False),
               "mining": ("mining", alone, True), "mining-none": ("mining", VW.model(TVT.ctx_of(aboard), "mining", {"name": "mining"}), True),
               "salvage": ("salvage", VW.model(TVT.ctx_of(TV.read("run_a.log").state), "salvage", {"name": "salvage"}), True), "salvage-none": ("salvage", none["salvage"], True),
               "cargo": ("cargo", VW.model(TVT.ctx_of(TV.read("built_hauling.log").state), "cargo", {"name": "cargo"}), True), "cargo-idle": ("cargo", none["cargo"], True),
               "mission": ("mission", six["mission"], True), "mission-foot": ("mission", six["mission"], False)}
        for _, m, _ in out.values():
            m["controls"] = None
            m.pop("free", None)
        return json.loads(json.dumps(out))
    finally:
        for f, a, k in reversed(undo):
            f(*a, **k)


# the design's names of the states this file names shorter
NAMED = {"now": "now-seat", "now-bare": "now-bare-seat", "mission": "mission-seat", "mining": "mining-noplan"}


def free_of(name, view, seated, **kw):
    return free(*((COMBAT if view == "combat" else SEAT) if seated else FOOT), **kw)


NEEDS_EDGE = unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")


@browser_gate.real_browser
class _Page(unittest.TestCase):
    """One scene, one browser and one page for the module."""
    page = None
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        if _Page.page is not None:
            return
        _Page.cases = made()
        scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=None)
        unittest.addModuleCleanup(scene.stop)
        scene.start()
        edge = T.Edge(T.find_edge())
        unittest.addModuleCleanup(edge.close)
        page = edge.new_page(scene.url, before=(T.GUARD, T.TRK_FEED, FEED))
        unittest.addModuleCleanup(page.close)
        unittest.addModuleCleanup(lambda: setattr(_Page, "page", None))
        page.call("Page.bringToFront")
        if not page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")
        _Page.page = page

    def setUp(self):
        self.frame("P-off")
        self.page.js("window.__trk.errs = []; window.__guard.markup = []")

    def tearDown(self):
        self.assertEqual(self.page.js("window.__trk.errs"), [], "no error on the page")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    def frame(self, name, height=0):
        w, h, term = BF.FRAMES[name]
        self.page.size(w, h + height)
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.3)

    def show(self, view, m, seated=True, **opt):
        opt.setdefault("readouts", BF.sdk() if seated else None)
        self.page.js("window.__fr.show(%s, %s, %s)" % (json.dumps(view), json.dumps(m), json.dumps(opt)))

    def case(self, name, f="own", **opt):
        """One of the design's states drawn, `f` its `free` ("own": the model's own for that seat), and read."""
        view, m, seated = self.cases[name]
        m = dict(copy.deepcopy(m), **({} if f == "absent" else {"free": free_of(name, view, seated) if f == "own" else f}))
        self.show(view, m, seated, **opt)
        self.assertTrue(self.page.wait("document.getElementById('view-host').classList.contains('v--%s')" % view, 10), "the view is drawn")
        return self.page.js(READ)


MARKUP = "document.getElementById('view-host').outerHTML"
PINNED = ("now", "travel-plan", "combat", "mining", "salvage", "cargo", "mission")
# made on main at c8748fb, before this stage's first line. A stage that changes how one of the seven views is drawn makes
# them again (`EP3_PINS=<file>`), after looking at why they moved; one that only touches `free` never does. Mining's four
# were made again in T1075: the ore table gained Nyx I (T1067), which the cards' best spots list; the page drew them the
# same at fb5fd39 and after T1074 and T1075; and once more for the cards' MODULES line (T1073, PG-36): with the
# mining.json of before it the page still draws the pins of T1075. Cargo's four were made again on Dec 25: with Rig
# controls on Hide its "At a stop" line goes too (26a285d, ST-11), and only those four moved with that commit
PINS = {
    "now_P-off": "ae525bede4fc32db", "now_P-on": "8381bff1f797f36f",
    "now_L-off": "8381bff1f797f36f", "now_L-on": "8381bff1f797f36f",
    "travel-plan_P-off": "2cfd86ce39867029", "travel-plan_P-on": "2755580fcc58fafd",
    "travel-plan_L-off": "2755580fcc58fafd", "travel-plan_L-on": "2755580fcc58fafd",
    "combat_P-off": "e72d0cf61b2a1ada", "combat_P-on": "19a5a83daed55999",
    "combat_L-off": "eb5bfa5e6b2def2d", "combat_L-on": "19a5a83daed55999",
    "mining_P-off": "1dee15c727e41426", "mining_P-on": "1d7ad314ef47ee43",
    "mining_L-off": "fd8b82bac2e826d6", "mining_L-on": "1d7ad314ef47ee43",
    "salvage_P-off": "749c903e091a719d", "salvage_P-on": "749c903e091a719d",
    "salvage_L-off": "749c903e091a719d", "salvage_L-on": "749c903e091a719d",
    "cargo_P-off": "61988ad4867b05ad", "cargo_P-on": "57eacb5ae73c7c50",
    "cargo_L-off": "57eacb5ae73c7c50", "cargo_L-on": "d4840541b261726f",
    "mission_P-off": "eb6e2a632a079e45", "mission_P-on": "4f1d590b8943957d",
    "mission_L-off": "fef99bbb3cc670d6", "mission_L-on": "4f1d590b8943957d",
}


@NEEDS_EDGE
@browser_gate.real_browser
class AsBefore(_Page):

    def test_the_pins(self):
        got = {"%s_%s" % (name, frame): None for frame in FRAMES for name in PINNED}
        for frame in FRAMES:
            self.frame(frame)
            for name in PINNED:
                self.case(name, "absent")
                got["%s_%s" % (name, frame)] = hashlib.sha256(self.page.js(MARKUP).encode("utf-8")).hexdigest()[:16]
        if os.environ.get("EP3_PINS"):
            Path(os.environ["EP3_PINS"]).write_text(json.dumps(got, indent=1), encoding="utf-8")
        self.assertEqual(got, PINS)


TITLE = {"flight": "Flight", "doors": "Doors", "weapons": "Weapons", "lamps": "Warning lamps", "vitals": "Vitals", "surroundings": "Surroundings"}


def standing(got):
    """The view's own blocks as a stage may not move them: place, height, marks. `.empty` (the ruling of Dec 19) keeps its place only."""
    return [(o["key"], o["box"][0], None if "empty" in o["cls"].split() else o["box"][1], o["cls"]) for o in got["own"]], got["state"], got["pad"], got["over"], got["scrolls"]


def drawn(got):
    return [f["title"] for f in got["free"] if not f["cut"]]


def words(got):
    return [(w["text"], w["size"], w["lines"], w["box"][1], w["past"]) for w in got["empty"]["words"]] if got.get("empty") else None


@NEEDS_EDGE
@browser_gate.real_browser
class NothingMoves(_Page):

    def test_every_state_in_the_four_frames(self):
        caps, out = os.environ.get("EP3_CAPTURES"), []
        for frame in FRAMES:
            self.frame(frame)
            for name, (view, _, seated) in self.cases.items():
                with self.subTest("%s_%s" % (name, frame)):
                    without = self.case(name, None)
                    if caps:
                        Path(caps).mkdir(parents=True, exist_ok=True)
                        self.page.screenshot(str(Path(caps) / ("free-%s_%s_null.png" % (NAMED.get(name, name), frame))))
                    got = self.case(name)
                    if caps:
                        self.page.screenshot(str(Path(caps) / ("free-%s_%s.png" % (NAMED.get(name, name), frame))))
                    out.append({"name": "free-%s_%s" % (NAMED.get(name, name), frame), "room": without["room"], "drawn": drawn(got), "cut": [f["title"] for f in got["free"] if f["cut"]],
                                "region": got["region"], "heights": [f["box"][1] for f in got["free"]]})
                    self.assertEqual(without["free"], [])
                    self.assertEqual(standing(got), standing(without), "every own block where it stands, as it stands")
                    self.assertEqual(words(got), words(without), "the words of an empty view whole, at their size")
                    self.assertEqual([f["title"] for f in got["free"]], [TITLE[k] for k in ((COMBAT if view == "combat" else SEAT) if seated else FOOT)])
                    self.assertEqual([f["cut"] for f in got["free"]], sorted(f["cut"] for f in got["free"]), "the last goes first")
                    self.assertEqual((got["small"], sum(f["cuts"] for f in got["free"])), ([], 0), "18 px or more; no level of the fit's on a free block")
        if caps:
            (Path(caps) / "free-measured.jsonl").write_text("".join(json.dumps(m) + "\n" for m in out), encoding="utf-8", newline="\n")


HANDS = {"context": "tool", "title": "Invented tool", "name": None, "head": None, "keys": "ok",
         "groups": [{"title": "Use", "items": [{"what": "Invented action %d" % i, "inputs": ["rt"]} for i in range(5)]}]}
FLIGHT, BOTH = 224, 330                # Flight and its gap over it in the user's frame; Flight, 16 px and Doors (px)


# the page's own sheet takes one rule more while a test fills the view (the page's policy lets no other style in)
SHEET = "Array.from(document.styleSheets).find((s) => (s.href || '').includes('/style.css'))"
NO_FILL = "(() => { const s = %s; if (window.__fill) s.deleteRule(s.cssRules.length - 1); window.__fill = false; })()" % SHEET


class _Room(_Page):
    """Travel in the user's frame with its own block made as tall as it takes to leave a given room under it: the window's
    height then moves that room by a pixel or by 90, the region's shape the same arrangement throughout."""

    def need(self, px):
        self.frame("P-off")
        self.page.js(NO_FILL)
        got = self.case("travel", None)
        tall = got["own"][0]["box"][1] + got["room"] - (px + 70)
        self.page.js("(() => { const s = %s; s.insertRule('#view-host > [data-key=\"dest\"] { min-height: %spx }', s.cssRules.length); window.__fill = true; })()" % (SHEET, round(tall, 2)))
        self.at = px + 70
        self.assertAlmostEqual(self.case("travel", None)["room"], self.at, delta=0.05)

    def room(self, px):
        """The view with `px` free under its last own block."""
        self.frame("P-off", height=px - self.at)
        self.page.js("window.__fr.two().then(window.__fr.two)")
        return self.page.js(READ)

    def tearDown(self):
        self.page.js(NO_FILL)
        super().tearDown()


@NEEDS_EDGE
@browser_gate.real_browser
class FirstToGo(_Room):

    def test_a_section_goes_whole_before_anything_of_the_views(self):
        for need, short, whole in ((BOTH, ["Flight"], ["Flight", "Doors"]), (FLIGHT, [], ["Flight"])):
            self.need(need)
            self.case("travel")
            self.assertEqual(drawn(self.room(need)), whole, "it fits to the pixel")
            for k in (1, 8, 15):
                self.assertEqual(drawn(self.room(need + 60)), whole)
                got = self.room(need - k)
                self.assertEqual(drawn(got), short, "%d px short of %d" % (k, need))
                self.assertFalse(got["over"] or got["scrolls"])
                without = self.case("travel", None)
                self.assertEqual(standing(got), standing(without))
                self.room(need + 60)
                self.case("travel")

    def test_a_view_that_overflows_is_the_one_without_them(self):
        gave = 0
        for h in (-120, -300, -420):
            for name in ("combat", "cargo", "travel-plan", "now"):
                self.frame("P-on", height=h)
                without, got = self.case(name, None), self.case(name)
                self.assertEqual(standing(got), standing(without), (name, h))
                if any("true" in x for x in without["state"]):
                    gave += 1
                    self.assertEqual(drawn(got), [], (name, h))
        self.assertGreater(gave, 4, "the fit gave something up")


@NEEDS_EDGE
@browser_gate.real_browser
class ThePlace(_Page):

    def test_the_foot_and_the_gaps(self):
        for frame in FRAMES:
            self.frame(frame)
            for name in ("now", "travel", "combat-none", "cargo-idle", "mission-foot"):
                got = self.case(name)
                shown = [f["box"] for f in got["free"] if not f["cut"]]
                if not shown:
                    continue
                self.assertAlmostEqual(shown[-1][0] + shown[-1][1], got["foot"], delta=0.1, msg=(name, frame))
                self.assertEqual([round(b[0] - a[0] - a[1], 1) for a, b in zip(shown, shown[1:])], [16.0] * (len(shown) - 1), (name, frame))
                self.assertGreaterEqual(shown[0][0] - max(sum(o["box"]) for o in got["own"]), 15.9, (name, frame))

    def test_now_with_a_note_keeps_it_at_the_foot_and_draws_above_it(self):
        for frame, least in (("P-off", 2), ("P-on", 1), ("L-off", 1), ("L-on", 1)):
            self.frame(frame)
            without, got = self.case("now-note", None), self.case("now-note")
            self.assertEqual(standing(got), standing(without), frame)
            shown = [f["box"] for f in got["free"] if not f["cut"]]
            self.assertGreaterEqual(len(shown), least, frame)
            note = max(o["box"][0] for o in got["own"])                       # the block at the foot
            above = max(sum(o["box"]) for o in got["own"] if o["box"][0] < note)
            self.assertGreaterEqual(round(note - sum(shown[-1]), 1), 15.9, frame)
            self.assertGreaterEqual(round(shown[0][0] - above, 1), 15.9, frame)


@NEEDS_EDGE
@browser_gate.real_browser
class NoFlicker(_Room):

    def test_the_48_px_to_come_back(self):
        self.need(BOTH)
        self.case("travel")
        self.assertEqual(drawn(self.room(BOTH + 60)), ["Flight", "Doors"])
        self.assertEqual(drawn(self.room(BOTH - 1)), ["Flight"])
        for more in (19, 47):
            self.assertEqual(drawn(self.room(BOTH + more)), ["Flight"], more)
        self.assertEqual(drawn(self.room(BOTH + 48)), ["Flight", "Doors"])
        self.assertEqual(drawn(self.room(BOTH)), ["Flight", "Doors"], "one that is drawn only has to fit")
        seen = [tuple(drawn(self.room(BOTH + (5 if i % 2 else -5)))) for i in range(20)]
        self.assertLessEqual(sum(a != b for a, b in zip([("Flight", "Doors")] + seen, seen)), 1)

    def test_a_view_that_grows_with_the_same_data_takes_the_room_back(self):
        """T1084: the decision stands while the view's data does, but never over a view that no longer fits."""
        self.need(BOTH)
        self.case("travel")
        self.assertEqual(drawn(self.room(BOTH)), ["Flight", "Doors"])
        tall = "(() => { const r = %s.cssRules, x = r[r.length - 1].style; x.minHeight = (parseFloat(x.minHeight) + %%d) + 'px'; })()" % SHEET
        self.page.js(tall % 40)                 # the view's own block, taller by 40 px than the room has to give
        got = self.case("travel")
        self.assertEqual(drawn(got), ["Flight"])
        self.assertEqual(standing(got), standing(self.case("travel", None)))

    def test_the_memory_is_the_views_and_the_seats(self):
        self.need(BOTH)
        for other in ("now-foot", "now"):
            self.case("travel")
            self.room(BOTH + 60)
            self.assertEqual(drawn(self.room(BOTH + 20)), ["Flight", "Doors"])
            self.assertTrue(drawn(self.case(other)))
            self.assertEqual(drawn(self.case("travel")), ["Flight"], "starts from none")
            self.room(self.at)

    def test_values_move_nothing(self):
        for name, foot in (("travel", False), ("combat-none", False), ("now-foot", True)):
            view, m, seated = self.cases[name]
            keys = FOOT if foot else COMBAT if view == "combat" else SEAT
            models = []
            for i in range(120):
                src = {s["key"]: s for s in PS.walk("me" if foot else "ship", i)["status"]["sections"]}
                models.append(dict(m, free={"stale": i % 7 == 3, "sections": [src[k] for k in keys]}))
            self.show(view, models[0], seated)
            before = self.page.js(READ)
            self.page.js("""(() => { const H = document.getElementById("view-host"), w = window.__w = { nodes: 0, cls: [], texts: new Set() };
                w.obs = new MutationObserver((l) => { for (const r of l) { if (r.type === "childList") { if (r.target.closest(".blk--free") || r.target === H) w.nodes++; } else if (r.target.classList.contains("blk--free")) w.cls.push(r.oldValue + " > " + r.target.className); } });
                w.obs.observe(H, { subtree: true, childList: true, attributes: true, attributeFilter: ["class"], attributeOldValue: true }); })()""")
            ro = json.dumps(BF.sdk() if seated else None)
            for x in models:
                self.page.js("window.__fr.show(%s, %s, {readouts: %s, quick: true}); window.__w.texts.add(Array.from(document.querySelectorAll('.blk--free'), (n) => n.textContent).join('|'))" % (json.dumps(view), json.dumps(x), ro))
            got = self.page.js("(() => { const w = window.__w; w.obs.takeRecords().forEach((r) => { if (r.type === 'attributes' && r.target.classList.contains('blk--free') && !r.oldValue.includes('is-old') === !r.target.className.includes('is-old')) w.cls.push('x'); }); w.obs.disconnect(); return { nodes: w.nodes, cls: w.cls.filter((c) => c.replace(/ is-old/g, '').split(' > ').reduce((a, b) => a !== b)), texts: w.texts.size }; })()")
            self.assertEqual((got["nodes"], got["cls"]), (0, []), name)
            self.assertGreater(got["texts"], 10, "the values changed")
            after = self.page.js(READ)
            self.assertEqual([f["box"] for f in after["free"]], [f["box"] for f in before["free"]], "nor does a value move one")

    def test_alerts_and_a_contract_come_and_go(self):
        self.assertEqual(len(drawn(self.case("combat-none"))), 4)
        got = self.case("combat-none", alerts=PS.ALERTS)
        self.assertEqual(standing(got), standing(self.case("combat-none", None, alerts=PS.ALERTS)))
        self.assertEqual(drawn(self.case("combat")), [], "a contract takes the page")
        self.assertEqual(standing(self.case("combat")), standing(self.case("combat", None)))
        self.assertEqual(len(drawn(self.case("combat-none"))), 4)
        self.frame("P-on")
        self.assertEqual(drawn(self.case("travel")), ["Flight", "Doors"])
        got = self.case("travel", alerts=PS.ALERTS)
        self.assertEqual(drawn(got), [], "three alerts take the room")
        self.assertEqual(standing(got), standing(self.case("travel", None, alerts=PS.ALERTS)))
        self.assertEqual(drawn(self.case("travel")), ["Flight", "Doors"])

    def test_seat_to_foot_and_back(self):
        for name, keys in (("now", SEAT), ("now-foot", FOOT), ("now", SEAT)):
            got = self.case(name)
            self.assertEqual(([f["key"] for f in got["free"]], drawn(got)), (["free-" + k for k in keys], [TITLE[k] for k in keys]))


@NEEDS_EDGE
@browser_gate.real_browser
class Empty(_Page):

    def test_the_words_are_in_the_middle_of_the_room_left_and_come_back(self):
        for name in ("cargo-idle", "mining-none"):
            without, got = self.case(name, None), self.case(name)
            self.assertEqual(drawn(got), ["Flight", "Doors"])
            self.assertEqual(words(got), words(without))
            self.assertFalse(any(w["past"] for w in got["empty"]["words"]))
            self.assertAlmostEqual(got["empty"]["above"], got["empty"]["below"], delta=1)
            self.assertLess(got["empty"]["words"][0]["box"][0], without["empty"]["words"][0]["box"][0])
            self.assertEqual(self.case(name, None), without, "back to the pixel")


@NEEDS_EDGE
@browser_gate.real_browser
class Hands(_Page):
    """With the rig's controls shown (`page.controls`) and a tool in the hands."""

    def test_the_controls_block_stands_where_it_does_without_them(self):
        seen = {True: 0, False: 0}
        for frame in FRAMES:
            self.frame(frame)
            for name in self.cases:
                without, got = self.case(name, None, hands=HANDS), self.case(name, hands=HANDS)
                for x in (got, without):
                    (x["hands"] or {}).pop("held", None)
                self.assertEqual((standing(got), got["hands"]), (standing(without), without["hands"]), (name, frame))
                if got["hands"]:
                    seen[bool(drawn(got))] += 1
        self.assertTrue(seen[True] and seen[False], seen)

    def test_its_held_height_outlives_a_change_of_the_free_shape(self):
        self.case("now", hands=HANDS)
        self.assertTrue(self.case("now", hands=HANDS)["hands"]["held"])
        f = free(*SEAT)
        f["sections"][0]["cells"].pop()
        self.assertTrue(self.case("now", f, hands=HANDS)["hands"]["held"])


@NEEDS_EDGE
@browser_gate.real_browser
class What(_Page):

    def test_stale_and_unknown(self):
        dim = """Array.from(document.querySelectorAll(".blk--free .sc__w, .blk--free .sc__k, .blk--free .sx__t")).map((n) => { let o = 1;
            for (let e = n; e.id !== "view-host"; e = e.parentElement) o *= +getComputedStyle(e).opacity; return [n.className, Math.round(o * 100) / 100]; })"""
        for stale in (False, True):
            got = self.case("travel", free(*SEAT, stale=stale))
            self.assertEqual({tuple(x) for x in self.page.js(dim)}, {("sc__w", 0.45 if stale else 1), ("sc__k", 1), ("sx__t", 1)})
            self.assertNotIn("No new readings", self.page.js("document.getElementById('view-host').textContent"))
        self.case("travel", free(*SEAT, state="unknown"))
        self.assertEqual(self.page.js("document.querySelector('.blk--free .sc--f-climb .sc__w').textContent"), "?")
        self.assertEqual(drawn(got), ["Flight", "Doors"])

    def test_null_absent_and_hostile_draw_nothing(self):
        null = self.case("travel", None)
        markup = self.page.js(MARKUP)
        for f in ("absent", "a string", [], 7, {"sections": "x"}, {"sections": None}, {"sections": [None, "x", {"key": "flight"}, {"key": "doors", "cells": "x"}, {"key": "flight", "cells": []}]}):
            got = self.case("travel", f)
            self.assertEqual((got["free"], self.page.js(MARKUP)), ([], markup), f)
        two = free("flight", "flight")
        two["sections"][1]["key"] = two["sections"][0]["key"] = 'x" y'
        self.assertEqual([f["key"] for f in self.case("travel", two)["free"]], ["free-other"], "one block a key")
        self.assertEqual(standing(self.case("travel")), standing(null))
        self.show("travel", {"view": "now", "free": free(*SEAT)})
        self.assertEqual(self.page.js(READ)["free"], [], "a view with no model of its own")


@NEEDS_EDGE
@browser_gate.real_browser
class TheSections(_Page):
    """The two faults of the sections seen on the first built page (the lead, Dec 19), on the pages and here alike."""

    def test_a_label_and_the_heads_stand_apart(self):
        gaps = """(() => { const w = (n) => { const r = document.createRange(); r.selectNodeContents(n); return r.getBoundingClientRect(); }, d = (n) => n.getClientRects().length > 0;
          const lab = Array.from(document.querySelectorAll(".sx")).filter(d).map((s) => s.querySelector(".sx__g").getBoundingClientRect().left - w(s.querySelector(".sx__t")).right);
          const heads = Array.from(document.querySelectorAll(".wp--h")).filter(d).flatMap((h) => { const x = Array.from(h.children).slice(1).map(w); return [x[1].left - x[0].right, x[2].left - x[1].right]; });
          return { lab: Math.min(...lab), heads: heads.length ? Math.min(...heads) : null, size: Math.min(...Array.from(document.querySelectorAll(".wp--h")).map((h) => parseFloat(getComputedStyle(h).fontSize))) }; })()"""
        for frame in FRAMES:
            self.frame(frame)
            for draw in (lambda: self.case("combat-none"), lambda: self.show("ship", PS.ship("flight"))):
                draw()
                got = self.page.js(gaps)
                self.assertGreaterEqual(got["lab"], 15.5, (frame, got))
                if got["heads"] is not None:
                    self.assertGreaterEqual(got["heads"], 4.5, (frame, got))
                self.assertGreaterEqual(got["size"], 18)


@NEEDS_EDGE
@browser_gate.real_browser
class Cost(_Page):

    def test_sixty_messages_on_travel(self):
        """The time of a whole message with `free` and with it null, in the user's frame: the median's difference (budget 3 ms, not asserted tight)."""
        view, m, _ = self.cases["travel"]
        out = {}
        for tag in ("null", "free", "null2", "free2"):
            ms = []
            for i in range(60):
                src = {s["key"]: s for s in PS.walk("ship", i)["status"]["sections"]}
                x = dict(m, free={"stale": False, "sections": [src[k] for k in SEAT]} if tag.startswith("free") else None)
                ms.append(self.page.js("(() => { const t = performance.now(); window.__fr.show(%s, %s, {readouts: %s, quick: true}); document.body.offsetHeight; return performance.now() - t; })()"
                                       % (json.dumps(view), json.dumps(x), json.dumps(BF.sdk()))))
            out[tag] = round(sorted(ms[5:])[27], 2)
        if os.environ.get("EP3_CAPTURES"):
            Path(os.environ["EP3_CAPTURES"], "free-cost.json").write_text(json.dumps(out), encoding="utf-8")
        self.assertLess(out["free2"] - out["null2"], 12, out)


if __name__ == "__main__":
    unittest.main()
