"""Stage CB2 part B2 (dashboard/UPDATES.md phase 3, UP-R44's ways in and UP-R45 for the table's frames;
design/updates/combat/COMBAT.md "Layout" and the screens `t1` to `t8`, `s4`, `s6`; design/updates/tracker/TRACKER.md
"C, Picked" `c-full` and the empty tracker `a1-empty`; rulings U93, U95): the contract table's ways in.

- "Picked"'s CONTRACTS group whole: one line per picked family (its `giver`, `shape` and `up_to_word` joined by " · "),
  the group's `text`, the left-out line (the fixed caption with `left_out` as its figure, only above 0, in the group
  and in the table) and Clear (one `POST /api/picks/group` with `items: []`, through change());
- the empty tracker's "What I'm after" and Combat's quiet "Contract table" in the head (no contract and no card; not
  while `picks.catalog_revs.contracts` is null, `s6`): from Combat the view filter is on Combat, from the two others
  on all, and Back returns to the view under the layer;
- an older service (no `picks.contracts`): no way in anywhere;
- the frames: every T screen in the four frames at both regions (the bar off and drawn), with the catalog built from
  the real `reference/briefs.json` (170 families; an invented pay table whose `_meta.change` is copied from
  `reference/contracts.json` at test time, so rows read "est.") and with the design brief's longest values
  (test_page_contracts_table's `long_doc`): no text under 18 px, no box past the layer, only the rows scroll, and the
  rows wholly in sight at least the design's figure.

The catalog is fed through test_page_contracts_table's stub (CT_FEED), never by the scene's service (U95); the views
are test_views_tracker's and test_page_combat's models, made in-process, shown through TRK_FEED's `__trk.show` with
the picks payload over the board's. One service on run_a.log; skips without Edge. With `CB2_CAPTURES` naming a folder
the frames test saves each frame's capture there (`t1_P-on.png`, `t5_L-off_bar.png`, `c-full_P-on.png`,
`a1-empty_L-on.png`, `s4_P-off.png`, ...), and with `CB2_MEASURED` naming a file the rows wholly in sight.
"""
import copy
import json
import os
import re
import tempfile
import time
import types
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_browser as T
import test_page_combat as PC
import test_page_contracts_table as CT

HERE = Path(__file__).resolve().parent
APP = HERE.parent / "web" / "app.js"
REFDIR = HERE.parent / "reference"
LEFT = "Not in this build's table"
# the design's rows wholly in sight per frame (CB2 brief, "THE DESIGN": P-on 4 to 6, P-on bar 3 to 5, ...)
ROWS = {("P-on", False): (4, 6), ("P-on", True): (3, 5), ("P-off", False): (8, 10), ("P-off", True): (7, 9),
        ("L-on", False): (3, 4), ("L-on", True): (2, 3), ("L-off", False): (4, 6), ("L-off", True): (3, 4)}

GROUP_READ = r"""
(() => {
  const g = document.querySelector("#panel .ppick__grp[data-group=contracts]");
  if (!g) return null;
  return { fams: Array.from(g.querySelectorAll(".ppick__fams li")).map((l) => [l.textContent, l.title]),
           none: (g.querySelector(".ppick__none") || {}).textContent || null,
           when: Array.from(g.querySelectorAll(".ppick__when")).map((n) => n.textContent),
           buttons: Array.from(g.querySelectorAll(".ppick__acts button")).map((b) => b.textContent) };
})()
"""

WAYS = r"""
(() => ({ panel: !!document.querySelector("#panel .ppick__grp[data-group=contracts] .pbtn"),
          tracker: Array.from(document.querySelectorAll("#view-host .trk__empty .pbtn")).map((b) => b.textContent),
          combat: Array.from(document.querySelectorAll("#view-host .act__head .act__tools .pbtn")).map((b) => [b.textContent, b.className]),
          left: Array.from(document.querySelectorAll("#layer .otab__left")).map((p) => [p.textContent, (p.querySelector(".num") || {}).textContent || null]) }))()
"""

# the desk panel's group in a frame: no text under 18 px, no line past the panel's list
PANEL_FRAME = r"""
(() => {
  const g = document.querySelector("#panel .ppick__grp[data-group=contracts] dd"), q = g.closest(".ppick__list").getBoundingClientRect();
  const small = [], past = [];
  for (const el of [g].concat(Array.from(g.querySelectorAll("*")))) {
    if (el.closest("svg") || !el.getClientRects().length) continue;
    if (Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(el).fontSize) < 17.99)
      small.push(el.className + ": " + el.textContent.trim().slice(0, 30));
    const b = el.getBoundingClientRect();
    if (b.width && (b.right > q.right + 0.5 || b.left < q.left - 0.5)) past.push(el.className + ": " + el.textContent.trim().slice(0, 30));
  }
  return { small: small, past: past };
})()
"""


def real_doc(holder):
    """The contract catalog over the tracked reference/ folder (the real briefs.json), with an invented pay table
    whose `_meta.change` is copied from reference/contracts.json now, so that estimates are live (else "est."
    silently vanishes)."""
    from scdash import catalogs
    from scdash.refdata import RefData
    tmp = tempfile.TemporaryDirectory(prefix="scdash-ways-")
    holder.addCleanup(tmp.cleanup)
    data = Path(tmp.name)
    change = json.loads((REFDIR / "contracts.json").read_text(encoding="utf-8"))["_meta"]["change"]
    names = sorted(json.loads((REFDIR / "briefs.json").read_text(encoding="utf-8"))["contracts"])
    pay = {"_meta": {"source": "SCMDB", "fetched": "2026-12-05", "build": "x", "change": change, "join": "internal name"},
           "pay": {n: 10000 + 250 * i for i, n in enumerate(names) if i % 2 == 0}}
    (data / "pay.json").write_text(json.dumps(pay), encoding="utf-8")
    d = catalogs.contracts_doc(RefData(folder=REFDIR, prices=data / "prices.json"))
    d["rev"] = CT.REV + "-real"
    return d


def item(row, tier=None):
    """A `picks.contracts` item as the service words it (STATE.md `picks`): the row's giver and shape."""
    word = next((t["word"] for t in row["tiers"] if t["tier"] == tier), None) if tier else None
    return {"key": row["key"], "giver": row["giver"], "shape": row["shape"], "up_to": tier,
            "up_to_word": "up to " + word if word else None}


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class ContractWaysInTheBrowser(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        import test_catalogs as TC
        import test_views_combat as TVC
        import test_views_tracker as TVT
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        cls.ref = TVT.tables(holder, pay=TC.PAY)
        cls.doc = CT.doc_of(cls.ref)
        cls.real = real_doc(holder)
        assert len(cls.real["rows"]) == 170 and cls.real["families_text"].startswith("170 "), cls.real["families_text"]
        assert cls.real["est_from"] and any(r.get("pay_from") == "estimate" for r in cls.real["rows"]), "estimates are live"
        rows = {r["giver"]: r for r in cls.doc["rows"]}
        cls.SHIP, cls.FOOT = rows["Example Guild"], rows["Example Gang"]
        st = TVT.Play(cls.ref).st
        cls.models = TVT.models(st)
        cls.empty = TVT.views.model(TVT.ctx_of(st), "contracts", {"name": "contracts"})
        assert cls.empty["held"] == [] and not (cls.empty["carried"] or cls.empty["last"] or cls.empty["ended"]), cls.empty
        # Combat's screens, Part A's way (test_page_combat's models over its invented tables)
        cx = PC.CombatRecordsInTheBrowser("test_the_ship_screens_draw_the_model_s_words")
        ref2 = TVC.tables(holder, pay=TC.PAY)
        cx.ship = TVC.combat(TVC.aboard(TVC.held(ref2).objective(TVC.B, TVT.WORK)).st, on_foot=False)
        cx.foot = TVC.combat(TVC.held(ref2, "Gang_Eliminate_Agree", "foot").objective(TVC.B, TVT.WORK).st, on_foot=True)
        fams = [{"key": TVC.FAM}, {"key": TVC.FAM_FOOT}, {"key": TVC.FAM_GROUP}, {"key": TVC.FAM_ZULU}]
        cx.cards = TVC.combat(TVT.Play(ref2).st, picks=fams, on_foot=False)
        cx.cards_foot = TVC.combat(TVT.Play(ref2).st, picks=fams, on_foot=True)
        S = cx.screens()

        def bare(m):                   # no contract and no card: the design's s4 (and s6, with the picks payload's rev null)
            m["contract"], m["brief"], m["after"], m["after_more"], m["after_est_from"] = None, None, [], 0, None
            m["law"]["crime"] = None
            return m
        cls.s1, cls.s3 = S["s1"], S["s3"]
        cls.s4 = bare(cx.ship_screen(PC.B1))
        cls.s4_foot = bare(cx.foot_screen(PC.BF1))
        assert cls.s3["after"] and not cls.s3["contract"] and cls.s1["contract"]
        cls.scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z")
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(T.GUARD, T.TRK_FEED, CT.CT_FEED))
        cls.addClassCleanup(cls.page.close)
        cls.page.call("Page.bringToFront")
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")

    # --- helpers
    def picks(self, items=(), left_out=0, rev=CT.REV):
        return {"contracts": {"items": list(items), "text": "Picked 4:10 PM" if items else None, "left_out": left_out, "max": 6},
                "catalog_revs": {"contracts": rev, "goods": None, "blueprints": None}}

    OLDER = {"contracts": None, "catalog_revs": None}

    def show(self, view, model, picks, bar=False):
        """A message: `view` drawn from `model`, with `picks` over the board's picks (the bar: picked by hand)."""
        self.page.js("window.__trk.show(%s, %s, %s)" % (json.dumps(view), json.dumps(model), json.dumps(picks)))
        if bar:
            self.page.js("""(() => { const g = window.__trk, e = g.edit;
              g.edit = (p) => { p = e(p); if (p.board) p.board.view = Object.assign({}, p.board.view, { picked: true, auto: "now" }); return p; };
              g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) }); })()""")
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--%s'" % view, 10), view)
        time.sleep(0.3)

    def feed(self, doc=None, status=200):
        self.page.js("window.__ct.cat = %s; window.__ct.reqs = []; window.__ct.hold = false; window.__ct.answer = {status: 200, body: {ok: true}}"
                     % json.dumps("hold" if doc == "hold" else {"status": status, "body": self.doc if doc is None else doc}))

    def click(self, sel):
        self.assertTrue(self.page.js("(() => { const b = document.querySelector(%s); if (!b) return false; b.click(); return true; })()"
                                     % json.dumps(sel)), "no %s" % sel)
        time.sleep(0.15)

    def opened(self):
        self.assertTrue(self.page.wait("!document.getElementById('layer').hidden && document.getElementById('layer').dataset.kind === 'contracts'", 5))
        self.page.wait("!!document.querySelector('#layer .otab__rows, #layer .vfail, #layer .v__wait')", 5)
        time.sleep(0.3)
        return self.page.js(CT.READ)

    def open_by(self, way):
        sel = {"panel": "#panel .ppick__grp[data-group=contracts] .ppick__acts .pbtn:not(.pbtn--quiet)",
               "tracker": "#view-host .trk__empty .pbtn", "combat": "#view-host .act__head .act__tools .pbtn"}[way]
        self.click(sel)
        return self.opened()

    def back(self):
        if self.page.js("!document.getElementById('layer').hidden && document.getElementById('layer').dataset.kind === 'contracts'"):
            self.page.js("(() => { const b = Array.from(document.querySelectorAll('#layer .pbtn--quiet')).find((x) => x.textContent === 'Back'); if (b) b.click(); })()")
            time.sleep(0.2)

    def setUp(self):
        self.reload()

    def reload(self):                  # a fresh page: a held or failed catalog stays so until Try again (NP-R48)
        self.page.call("Page.reload")
        self.assertTrue(self.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk && !!window.__trk.last", 20))
        self.page.size(1080, 1920)
        self.page.js("document.documentElement.dataset.terminal = 'off'")
        self.feed()
        self.page.js("window.__trk.errs = []")

    def tearDown(self):
        self.back()
        self.page.js("window.__ct.hold = false; if (window.__ct.release) window.__ct.release()")
        time.sleep(0.2)
        self.assertEqual(self.page.js("window.__trk.errs"), [], "no error on the page")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    # --- "Picked"'s CONTRACTS group (TRACKER.md c-full)
    def test_picked_draws_each_family_the_text_and_the_left_out_line(self):
        two = [item(self.SHIP, "Hard"), item(self.FOOT)]
        assert two[0]["up_to_word"] == "up to Hard", two[0]
        self.show("mining", self.models["mining"], self.picks(two))
        g = self.page.js(GROUP_READ)
        want = [" · ".join([self.SHIP["giver"], self.SHIP["shape"], "up to Hard"]), " · ".join([self.FOOT["giver"], self.FOOT["shape"]])]
        self.assertEqual(g["fams"], [[w, w] for w in want], "giver · shape · up_to_word, a null part left out, each whole in its title")
        self.assertEqual((g["none"], g["when"], g["buttons"]), (None, ["Picked 4:10 PM"], ["Contract table", "Clear"]))
        r = self.open_by("panel")
        self.assertEqual(self.page.js(WAYS)["left"], [], "left_out 0: no left-out line in the table")
        self.assertEqual(sorted(x["id"] for x in r["rows"] if x["ticked"]), sorted([two[0]["key"], two[1]["key"]]), "the picks ticked")
        self.back()
        # left_out above 0: the fixed caption with the figure, in the group and in the table
        self.show("mining", self.models["mining"], self.picks(two, left_out=2))
        g = self.page.js(GROUP_READ)
        self.assertEqual(g["when"], ["Picked 4:10 PM", LEFT + ": 2"])
        self.open_by("panel")
        self.assertEqual(self.page.js(WAYS)["left"], [[LEFT + ":2", "2"]], "the table's left-out line, once")
        self.back()
        # empty: "Nothing picked" and the table button alone; with left_out above 0 the line and Clear too
        self.show("mining", self.models["mining"], self.picks())
        g = self.page.js(GROUP_READ)
        self.assertEqual((g["fams"], g["none"], g["when"], g["buttons"]), ([], "Nothing picked", [], ["Contract table"]))
        self.show("mining", self.models["mining"], self.picks(left_out=1))
        g = self.page.js(GROUP_READ)
        self.assertEqual((g["fams"], g["none"], g["when"], g["buttons"]),
                         ([], "Nothing picked", [LEFT + ": 1"], ["Contract table", "Clear"]))
        self.open_by("panel")
        self.assertEqual(self.page.js(WAYS)["left"], [[LEFT + ":1", "1"]])

    def test_clear_sends_one_request_and_none_while_a_change_is_under_way(self):
        self.show("mining", self.models["mining"], self.picks([item(self.SHIP, "Hard"), item(self.FOOT)]))
        self.page.js("window.__ct.hold = true")
        clear = "#panel .ppick__grp[data-group=contracts] .ppick__acts .pbtn--quiet"
        self.click(clear)
        self.click(clear)
        self.assertEqual(self.page.js("window.__ct.reqs"), [{"group": "contracts", "items": []}], "one request, items []")
        self.page.js("window.__ct.release()")
        time.sleep(0.2)
        self.click(clear)              # answered, held until a message redraws (CHANGE_HOLD_MS): still under way
        self.assertEqual(len(self.page.js("window.__ct.reqs")), 1, "none while the change is under way")

    # --- the three ways in
    def test_the_three_ways_in_each_open_the_layer(self):
        # Combat, no contract and no card: the quiet control, the view filter on Combat; the desk panel's on all
        self.show("combat", self.s4, self.picks())
        w = self.page.js(WAYS)
        self.assertEqual(w["combat"], [["Contract table", "pbtn pbtn--sm pbtn--quiet"]], "s4's quiet control in the head")
        self.assertTrue(w["panel"])
        r = self.open_by("combat")
        self.assertEqual(r["view"], "Combat", "opened from Combat: the view filter on Combat")
        self.assertTrue(r["solo"])
        self.back()
        self.assertTrue(self.page.js("document.getElementById('layer').hidden"))
        self.assertEqual(self.page.js("document.getElementById('view-host').className"), "v v--combat", "Back: the view under it")
        r = self.open_by("panel")     # the desk panel's, from a screen where Combat's is drawn
        self.assertEqual(r["view"], "All", "from the desk panel: all")
        self.back()
        self.assertEqual(self.page.js("document.getElementById('view-host').className"), "v v--combat")
        # the empty tracker: "What I'm after", on all, with the desk panel's beside it
        self.show("contracts", self.empty, self.picks())
        w = self.page.js(WAYS)
        self.assertEqual((w["tracker"], w["combat"], w["panel"]), (["What I'm after"], [], True))
        r = self.open_by("tracker")
        self.assertEqual(r["view"], "All", "from the tracker: all")
        self.back()
        self.assertEqual(self.page.js("document.getElementById('view-host').className"), "v v--contracts", "Back: the tracker")
        # Combat on foot, no contract and no card: the same control
        self.show("combat", self.s4_foot, self.picks())
        self.assertEqual(self.page.js(WAYS)["combat"], [["Contract table", "pbtn pbtn--sm pbtn--quiet"]])
        self.assertEqual(self.open_by("combat")["view"], "Combat")

    def test_combat_draws_its_control_only_with_no_contract_no_card_and_a_catalog(self):
        for name, m, picks, want in (("a contract (s1)", self.s1, self.picks(), []),
                                     ("cards (s3)", self.s3, self.picks(), []),
                                     ("the brief table missing (s6)", self.s4, self.picks(rev=None), []),
                                     ("nothing (s4)", self.s4, self.picks(), ["Contract table"])):
            with self.subTest(name):
                self.show("combat", m, picks)
                w = self.page.js(WAYS)
                self.assertEqual([b for b, _ in w["combat"]], want)
                self.assertTrue(w["panel"], "the desk panel's door stands")
        # s6: the tracker's way still stands (the table opens and says what failed)
        self.show("contracts", self.empty, self.picks(rev=None))
        self.assertEqual(self.page.js(WAYS)["tracker"], ["What I'm after"])

    def test_an_older_service_draws_no_way_in(self):
        for view, m in (("combat", self.s4), ("contracts", self.empty), ("combat", self.s4_foot)):
            with self.subTest(view):
                self.show(view, m, self.OLDER)
                self.assertEqual(self.page.js(WAYS), {"panel": False, "tracker": [], "combat": [], "left": []})
                self.assertIsNone(self.page.js(GROUP_READ))

    def test_every_way_calls_the_one_opening_function(self):
        src = APP.read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r'ctOpenTable\("combat"\)', src)), 1, "Combat's control")
        self.assertEqual(len(re.findall(r"ctOpenTable\(null\)", src)), 2, "the tracker's and the desk panel's")
        self.assertEqual(src.count('"What I\'m after"'), 1)
        self.assertEqual(src.count("Not in this build's table"), 1, "the fixed caption, once")

    # --- the frames (UP-R45 for the table): every T screen, the group, the empty tracker, s4 and s6
    def test_the_frames(self):
        real, long_ship, long_foot = self.real, CT.long_doc(self.doc), CT.long_doc(self.doc, foot=True)
        caps, measured = os.environ.get("CB2_CAPTURES"), os.environ.get("CB2_MEASURED")
        out, frame_now = [], [""]
        by = {r["key"]: r for r in real["rows"]}
        foot_rows = [r for r in real["rows"] if r["setting"] == "On foot" and r["group"] != "all"]
        unlawful = next(r for r in real["rows"] if r["law"] == "Unlawful" and r["group"] != "all")
        six = [item(r, r["tiers"][-1]["tier"] if i % 2 and r["tiers"] else None) for i, r in enumerate(real["rows"][:6])]
        # the real table has on-foot families, none of them group content today (so t5 draws no toned mark; t4's
        # longest values do) [seen, the catalog over reference/ of Dec 9]
        assert foot_rows, "on-foot rows"

        def t1(bar):                   # as it opens from Combat
            self.feed(real)
            self.show("combat", self.s4, self.picks(rev=real["rev"]), bar=bar)
            self.open_by("combat")

        def t2(bar):                   # two ticked, a tier choice open (the longest values)
            self.feed(long_ship)
            self.show("combat", self.s4, self.picks(rev=long_ship["rev"]), bar=bar)
            self.open_by("panel")
            for r in (long_ship["rows"][0], long_ship["rows"][2]):
                self.click(CT.ContractTableInTheBrowser.row(None, r["key"]) + " .tick")
            self.click(CT.ContractTableInTheBrowser.row(None, long_ship["rows"][0]["key"]) + ' .seg__b[data-tier="Hard"] input')
            self.page.js("document.querySelector('#layer .otab__rows').scrollTop = 0")

        def t3(bar):                   # a seventh refused, scrolled to it
            self.feed(real)
            self.show("combat", self.s4, self.picks(rev=real["rev"]), bar=bar)
            self.open_by("panel")
            for k in self.page.js("Array.from(document.querySelectorAll('#layer .otab__rows > .orow')).slice(0, 7).map((r) => r.dataset.id)"):
                self.click(CT.ContractTableInTheBrowser.row(None, k) + " .tick")
            self.page.js(CT.TO_REFUSED)

        def t4(bar):                   # on-foot rows with their site lines (the longest values)
            self.feed(long_foot)
            self.show("combat", self.s4, self.picks(rev=long_foot["rev"]), bar=bar)
            self.open_by("panel")
            self.click('#layer .seg[data-filter="setting"] .seg__b[data-value="On foot"] input')

        def t5(bar):                   # on-foot families of the real table: the toned mark, the site lines
            self.feed(real)
            self.show("contracts", self.empty, self.picks(rev=real["rev"]), bar=bar)
            self.open_by("tracker")
            self.click('#layer .seg[data-filter="setting"] .seg__b[data-value="On foot"] input')

        def t6(bar):                   # loading
            self.feed("hold")
            self.show("combat", self.s4, self.picks(rev=real["rev"] + "-t6-" + frame_now[0]), bar=bar)
            self.open_by("panel")

        def t6f(bar):                  # failed: the service's own words
            self.feed({"error": "briefs.json: missing, not JSON, or families not an object"}, status=503)
            self.show("combat", self.s4, self.picks(rev=real["rev"] + "-t6f-" + frame_now[0]), bar=bar)
            self.open_by("panel")

        def t7(bar):                   # a pick the table no longer has
            self.feed(real)
            self.show("combat", self.s4, self.picks([item(real["rows"][3])], left_out=1, rev=real["rev"]), bar=bar)
            self.open_by("panel")

        def t8(bar):                   # sorted by Pay, filtered by law and system; a ticked row stays
            self.feed(real)
            self.show("combat", self.s4, self.picks([item(unlawful)], rev=real["rev"]), bar=bar)
            self.open_by("panel")
            self.click('#layer .seg[data-filter="law"] .seg__b[data-value="Lawful"] input')
            sysv = self.page.js("(document.querySelector('#layer .seg[data-filter=\"system\"] .seg__b[data-value]') || {dataset: {}}).dataset.value || null")
            if sysv:
                self.click('#layer .seg[data-filter="system"] .seg__b[data-value=%s] input' % json.dumps(sysv))
            self.page.js("Array.from(document.querySelectorAll('#layer .colh')).find((b) => b.textContent.trim() === 'Pay').click()")
            time.sleep(0.3)
            ids = [x["id"] for x in self.page.js(CT.READ)["rows"]]
            self.assertIn(unlawful["key"], ids, "the ticked row stays under the law filter")

        # the failed catalog last: a failed catalog stays so until Try again (NP-R48), on this page for the screens after it
        screens = (("t1", t1), ("t2", t2), ("t3", t3), ("t4", t4), ("t5", t5), ("t6-loading", t6), ("t7", t7), ("t8", t8),
                   ("t6-failed", t6f))
        for sid, make in screens:
            self.back()
            self.reload()              # each screen on a fresh page: t6's catalog is held or failed for the page's life
            for frame, _, _, _ in PC.FRAMES:
                for bar in (False, True):
                    with self.subTest(screen=sid, frame=frame, bar=bar):
                        self.back()
                        want = PC.REGION[frame][1] - (PC.BAR if bar else 0)
                        frame_now[0] = "%s%s" % (frame, bar)
                        PC.CombatRecordsInTheBrowser.region(self.page, frame, want)
                        make(bar)
                        got = PC.CombatRecordsInTheBrowser.region(self.page, frame, want)
                        self.assertEqual(got[1], want, "the region")
                        if sid == "t3":
                            self.page.js(CT.TO_REFUSED)
                        time.sleep(0.4)
                        m = self.page.js(CT.FRAME)
                        if caps:
                            Path(caps).mkdir(parents=True, exist_ok=True)
                            self.page.screenshot(str(Path(caps) / ("%s_%s%s.png" % (sid, frame, "_bar" if bar else ""))))
                        out.append("%s %s%s region %s rows wholly in sight %d of %d" % (sid, frame, " bar" if bar else "", m["region"], m["whole"], m["rows"]))
                        self.assertEqual(m["small"], [], "nothing under 18 px")
                        self.assertEqual(m["past"], [], "no box past the layer")
                        self.assertEqual(m["scrolls"], [], "only the rows scroll")
                        if sid in ("t1", "t5", "t7", "t8"):   # the real table: the design's figure
                            low = min(ROWS[(frame, bar)][0], m["rows"])
                            self.assertGreaterEqual(m["whole"], low, "the design's rows wholly in sight")
                        elif sid in ("t2", "t4"):              # every row at the longest values: two at least (as part B1's)
                            self.assertGreaterEqual(m["whole"], 2, "rows in sight")
                        if sid == "t7":
                            self.assertEqual(self.page.js(WAYS)["left"], [[LEFT + ":1", "1"]])
                        if sid == "t1":
                            self.assertEqual(self.page.js(CT.READ)["view"], "Combat", "t1 opens from Combat on Combat")
        # the desk panel's group with six families (c-full), the empty tracker with its button (a1-empty), s4 and s6
        for sid in ("c-full", "a1-empty", "s4", "s6"):
            for frame, _, _, _ in PC.FRAMES:
                with self.subTest(screen=sid, frame=frame):
                    self.back()
                    PC.CombatRecordsInTheBrowser.region(self.page, frame, PC.REGION[frame][1])
                    if sid == "c-full":
                        self.show("combat", self.s4, self.picks(six, left_out=1, rev=real["rev"]))
                        self.page.js("document.getElementById('sw-more').click()")
                        time.sleep(0.4)
                        p = self.page.js(PANEL_FRAME)
                        self.assertEqual((p["small"], p["past"]), ([], []), "the group in the panel")
                        self.assertEqual(len(self.page.js(GROUP_READ)["fams"]), 6)
                    elif sid == "a1-empty":
                        self.show("contracts", self.empty, self.picks(rev=real["rev"]))
                    else:
                        self.show("combat", self.s4, self.picks(rev=real["rev"] if sid == "s4" else None))
                        self.assertEqual(len(self.page.js(WAYS)["combat"]), 1 if sid == "s4" else 0)
                    time.sleep(0.3)
                    if caps:
                        self.page.screenshot(str(Path(caps) / ("%s_%s.png" % (sid, frame))))
                    if sid == "c-full":
                        self.page.js("document.getElementById('sw-more').click()")
                        time.sleep(0.2)
        if measured:
            Path(measured).write_text("\n".join(out) + "\n", encoding="utf-8")
        self.page.size(1080, 1920)
        self.page.js("document.documentElement.dataset.terminal = 'off'")


if __name__ == "__main__":
    unittest.main()
