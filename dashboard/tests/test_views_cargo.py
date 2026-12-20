"""Stage CG1a: Cargo's model for contracts (rulings U98 to U104, U115).

Cargo's three new keys, `manifest`, `brief` and `pickup`, and Travel's `stops_there`, each built from
an invented session over invented tables written to a temporary folder (ruling U113: nothing
git-ignored is read). Every name and figure here is invented.

Run: `python -m unittest discover -s dashboard/tests -p "test_views_cargo.py"`.
"""
import copy
import itertools
import json
import unittest
from datetime import timedelta, timezone
from unittest import mock

import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_catalogs as TC
import test_view_rules as VR
from scdash import events as E
from scdash import picks as pickslib
from scdash import rules, views
from scdash.names import LocationNames
from scdash.state import State

TZ = timezone(timedelta(hours=-8), "PST")
NEW_CARGO = ("manifest", "brief", "pickup")
STATION, OUTPOST, DEPOT, ROCK = "Example Station", "Example Mining Outpost", "Example Depot", "Nowhere Known Rock"


def _place(name, short, place, kind="station"):
    return {"name": name, "short": short, "kind": kind, "place": place, "body": "Exampleton", "system": "Stanton"}


NAMES = dict({"EX_STATION": _place(STATION, "EX-STA", "ex-station"),
              "EX_OUTPOST": _place(OUTPOST, "EX-MIN", "ex-outpost", "outpost"),
              "EX_DEPOT": _place(DEPOT, "EX-DEP", "ex-depot")},
             **{"EX_P%d" % i: _place("Example Place %d" % i, "EX-P%d" % i, "ex-p%d" % i) for i in range(1, 10)})


def mid(i):
    return "a%07d-0000-4000-8000-%012d" % (i, i)


def haul_row(**haul):
    """A brief row of the cargo family with `haul`'s fields over the example's."""
    h = {"route": "Interstellar", "grade": "Bulk", "max_box_scu": 32, "drops": 2, "pickups": 1,
         "orders": [{"what": "Titanium", "min_scu": 48, "max_scu": None, "max_box_scu": 16},
                    {"what": "Hydrogen", "min_scu": 8, "max_scu": 24, "max_box_scu": 2}],
         "orders_more": 0}
    h.update(haul)
    return h


def briefs(**rows):
    """The invented brief table with cargo rows: {internal: row fields} over the family FAM_MIXED."""
    doc = TC.briefs_doc()
    for k, kw in rows.items():
        doc["contracts"][k] = TC._row(TC.FAM_MIXED, "Easy", **kw)
    return doc


class Cargo(VR.Play):
    """An invented session over the test's own names and tables."""

    def __init__(self, ref):
        self.st = State(LocationNames(NAMES), ref)
        self.t = VR.T0
        self.off = itertools.count(1)
        self.ev(E.SessionStart, name="Build(1) 30 Nov 26 (08 00 00)", build="1", local=None)
        self.ev(E.Login, handle="Pilot_Example")
        self.enter()

    def haul(self, m, internal=None, title=None):
        self.accept(m, title or "Example Haul %s" % m[:8])
        self.st.contracts[m].update(view="cargo", kind="hauling", internal=internal)
        return self

    def drop(self, m, i, total, place, what="Titanium", done=0, unit="SCU", ev=E.ObjectiveNew):
        word = {"SCU": "SCU", "boxes": "Cargo Boxes"}[unit]
        text = "Deliver %d/%d %s%s to %s" % (done, total, word, " of %s" % what if what else "", place)
        return self.ev(ev, text=text, mission_id=m, objective_id="dropoff_%s_%d" % (m, i))

    def pick(self, m, i, item, place, ev=E.ObjectiveNew):
        return self.ev(ev, text="Collect %s From %s" % (item, place), mission_id=m, objective_id="pickup_%s_%d" % (m, i))

    def deliver(self, m, i, item, place, ev=E.ObjectiveNew):
        return self.ev(ev, text="Deliver %s To %s" % (item, place), mission_id=m, objective_id="dropoff_%s_%d" % (m, i))

    def blank(self, m, i, ev=E.ObjectiveNew):
        """A drop-off whose text matches none of `state._stop`'s shapes: only its id says drop-off."""
        return self.ev(ev, text="Unload at the marked pad", mission_id=m, objective_id="dropoff_%s_%d" % (m, i))


def ctx_of(st, pin=None, grid=64, here=None):
    f = rules.Facts(st, None, True, None, TZ, None, pin)
    ctx = views.Ctx(st, None, f, (st.session["last_t"] or VR.T0) + 5, TZ)
    ctx.picks = pickslib.block(ctx, {}, None)
    f.ship_info = {"name": "Drake Golem OX", "cargo_scu": grid} if grid else None
    if here is not None:
        f.here = here
    return ctx


def texts(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from texts(v)
    elif isinstance(x, list):
        for v in x:
            yield from texts(v)


class Case(unittest.TestCase):
    def ref(self, doc=None, missing=False):
        t = TC.Tables(briefs=None if missing else (TC.briefs_doc() if doc is None else doc))
        self.addCleanup(t.cleanup)
        return t.ref()

    def play(self, doc=None, missing=False):
        return Cargo(self.ref(doc, missing))

    def cargo(self, p, **kw):
        m = views.cargo_view(ctx_of(p.st, **kw))
        for k in NEW_CARGO:
            for t in texts(m[k]):
                self.assertLessEqual(len(t), views.MAX_LINE)
                for word in ("aboard", "loaded", "held"):
                    self.assertNotIn(word, t.lower())
        return m

    def manifest(self, p, **kw):
        return self.cargo(p, **kw)["manifest"]

    def rows(self, man):
        return [r for pl in man["places"] for r in pl["stops"]]


# ---------------------------------------------------------------------------- one contract (U98)

def one_haul(ref):
    """The one-contract state: a haul with two drop-offs logged at two places, docked at the first."""
    p = Cargo(ref).haul(mid(1), internal="Ex_Haul_A")
    p.drop(mid(1), 0, 12, STATION).drop(mid(1), 1, 20, DEPOT, what="Titanium")
    p.dock("EX_STATION")
    return p


def old_keys(model):
    # Stage CG1b's five keys (U98; `views_baseline.CG1B_CARGO_PATHS`) are new too, and plan T943 TD3's two
    # (`desk`, `run`: `views_baseline.TD3_CARGO_PATHS`).
    # `taken` in the contract's brief is T1076's: where a board contract is taken.
    m = {k: v for k, v in model.items()
         if k not in NEW_CARGO + ("goods", "goods_from", "goods_line", "buy_here", "trades", "desk", "run")}
    brief = (m.get("contract") or {}).get("brief")
    return dict(m, contract=dict(m["contract"], brief={k: v for k, v in brief.items() if k != "taken"})) if brief else m


# Cargo's model of `one_haul` less the three new keys, made on `main` (2dff1ad) from an export
# (`git checkout-index --prefix=<scratch>/CG1a/main/ -a`) with this file copied in and
# `python -c "import test_views_cargo as T; print(T.main_literal())"` run in its tests folder.
MAIN_ONE_HAUL = json.loads(r'''
{
 "contract": {
  "after": 0,
  "before": 0,
  "brief": {
   "group": null,
   "law": "Lawful",
   "marks": null,
   "needs": null,
   "risk": "Ship could get damaged",
   "shape": "Haul A to B",
   "site": null,
   "solo": "Step three",
   "unlawful": false
  },
  "count": "Objective 1 of 2",
  "current": "Deliver 0/12 SCU of Titanium to Example Station",
  "est_from": null,
  "giver": null,
  "id": "a0000001-0000-4000-8000-000000000001",
  "kind": "hauling",
  "kind_name": "Hauling",
  "leads": true,
  "line": null,
  "more": 0,
  "n": 1,
  "obj_n": 1,
  "obj_of": 2,
  "objectives": [
   {
    "optional": false,
    "state": "now",
    "stop": {
     "amount": "0/12 SCU",
     "index": 0,
     "item": "Titanium",
     "kind": "dropoff",
     "place": "Example Station",
     "verified": false
    },
    "text": "Deliver 0/12 SCU of Titanium to Example Station"
   },
   {
    "optional": false,
    "state": "next",
    "stop": {
     "amount": "0/20 SCU",
     "index": 1,
     "item": "Titanium",
     "kind": "dropoff",
     "place": "Example Depot",
     "verified": false
    },
    "text": "Deliver 0/20 SCU of Titanium to Example Depot"
   }
  ],
  "of": 1,
  "payout": {
   "blueprints": null,
   "partial": null,
   "pay": null,
   "pay_from": null,
   "rep": "+100"
  },
  "pinned": false,
  "progress": {
   "done": 0,
   "failed": 0,
   "open": 2,
   "text": "0 of 2 done"
  },
  "reward": null,
  "setting": null,
  "status": "active",
  "time": null,
  "title": "Example Haul a0000001",
  "unmapped": true,
  "view": "cargo"
 },
 "contract_total": {
  "big": "32",
  "sub": "in 2 stops",
  "unit": "SCU"
 },
 "controls": null,
 "earned": null,
 "grid": {
  "big": "64",
  "sub": "room to spare",
  "title": "Drake Golem OX grid",
  "unit": "SCU"
 },
 "head": "Hauling Titanium · 2 stops",
 "keys": null,
 "next": null,
 "stops": [
  {
   "boxes": null,
   "delivered": 0,
   "index": 0,
   "item": "Titanium",
   "kind": "dropoff",
   "place": "Example Station",
   "scu": 12,
   "state": "active",
   "verified": false
  },
  {
   "boxes": null,
   "delivered": 0,
   "index": 1,
   "item": "Titanium",
   "kind": "dropoff",
   "place": "Example Depot",
   "scu": 20,
   "state": "active",
   "verified": false
  }
 ],
 "this_stop": {
  "big": "12",
  "here": true,
  "kind": "dropoff",
  "sub": "Titanium, at Example Station",
  "unit": "SCU off",
  "verified": false
 },
 "trade": null,
 "unverified": [
  "Hauling drop-offs are read from the objective text the game has for them; that reading has not yet been checked against a real haul."
 ],
 "view": "cargo"
}
''')


def main_literal():
    t = TC.Tables(briefs=briefs(Ex_Haul_A={"haul": haul_row()}))
    try:
        return json.dumps(views.cargo_view(ctx_of(one_haul(t.ref()).st)), sort_keys=True)
    finally:
        t.cleanup()


class OneContractTest(Case):
    def test_two_drops_give_two_places_and_their_sum(self):
        p = one_haul(self.ref(briefs(Ex_Haul_A={"haul": haul_row()})))
        man = self.manifest(p)
        self.assertEqual(man["contracts"], 1)
        self.assertEqual([pl["place"] for pl in man["places"]], [STATION, DEPOT])
        self.assertEqual(man["total"], {"scu": "32", "at_least": False, "text": "32 SCU"})
        self.assertEqual(man["left"], {"scu": "32", "at_least": False, "text": "32 SCU still to deliver"})

    def test_every_old_key_is_mains(self):
        # a guard: passes on main's build already (the literal was made there)
        p = one_haul(self.ref(briefs(Ex_Haul_A={"haul": haul_row()})))
        m = json.loads(json.dumps(views.cargo_view(ctx_of(p.st))))
        self.assertEqual(old_keys(m), MAIN_ONE_HAUL)


# ---------------------------------------------------------------------------- several contracts

class SeveralTest(Case):
    def three(self, log_b=False):
        p = self.play().haul(mid(1)).haul(mid(2)).haul(mid(3))
        p.drop(mid(1), 0, 20, STATION)
        p.pick(mid(3), 0, "Data Probe", OUTPOST).deliver(mid(3), 0, "Data Probe", DEPOT)
        if log_b:
            p.drop(mid(2), 0, 30, DEPOT)
        return p

    def test_a_haul_with_no_stop_makes_the_total_at_least(self):
        man = self.manifest(self.three())
        self.assertEqual((man["contracts"], man["no_stops"]), (3, 1))
        self.assertTrue(man["total"]["at_least"])
        self.assertTrue(man["total"]["text"].startswith("at least "))
        self.assertEqual((man["grid"]["sub"], man["grid"]["fits"]), ("?", None))

    def test_once_logged_the_grid_compares(self):
        man = self.manifest(self.three(log_b=True))
        self.assertEqual((man["no_stops"], man["total"]["at_least"]), (0, False))
        self.assertEqual(man["total"]["text"], "50 SCU")
        self.assertEqual((man["grid"]["sub"], man["grid"]["fits"]), ("room to spare", True))
        man = self.manifest(self.three(log_b=True), grid=40)
        self.assertEqual((man["grid"]["sub"], man["grid"]["fits"]), ("10 SCU more than the grid", False))


# ---------------------------------------------------------------------------- short, unsized

class ShortTest(Case):
    def state(self, logged, missing=False):
        p = self.play(briefs(Ex_Haul_A={"haul": haul_row(drops=3)}), missing=missing).haul(mid(1), "Ex_Haul_A")
        for i, place in enumerate((STATION, DEPOT, OUTPOST)[:logged]):   # one text per stop: the state
            p.drop(mid(1), i, 10, place)                                 # keeps one objective per text
        return p

    def test_fewer_drops_than_the_record(self):
        man = self.manifest(self.state(1))
        self.assertEqual((man["short"], man["total"]["at_least"], man["total"]["text"]), (1, True, "at least 10 SCU"))
        man = self.manifest(self.state(3))
        self.assertEqual((man["short"], man["total"]["at_least"]), (0, False))

    def test_no_brief_table_counts_none_short(self):
        man = self.manifest(self.state(1, missing=True))
        self.assertEqual((man["short"], man["total"]["at_least"]), (0, False))

    def test_a_record_of_a_wrong_type_counts_none_short(self):
        for drops in ("3", True, 2.5, None):
            p = self.play(briefs(Ex_Haul_A={"haul": haul_row(drops=drops)})).haul(mid(1), "Ex_Haul_A")
            p.drop(mid(1), 0, 10, STATION)
            self.assertEqual(self.manifest(p)["short"], 0, drops)


class UnsizedTest(Case):
    def state(self, boxes_done=False):
        p = self.play().haul(mid(1)).haul(mid(2))
        p.drop(mid(1), 0, 58, STATION)
        p.drop(mid(2), 0, 12, DEPOT, what=None, unit="boxes")
        if boxes_done:
            p.drop(mid(2), 0, 12, DEPOT, what=None, unit="boxes", done=12, ev=E.ObjectiveComplete)
        return p

    def test_an_open_drop_off_in_boxes_is_unsized(self):
        for grid in (64, 58, 40):
            man = self.manifest(self.state(), grid=grid)
            self.assertEqual((man["unsized"], man["total"]["at_least"]), (1, True))
            self.assertIsNot(man["grid"]["fits"], True)
        self.assertEqual(self.manifest(self.state(), grid=40)["grid"]["sub"], "at least 18 SCU more than the grid")
        box = [r for r in self.rows(self.manifest(self.state())) if r["what"] is None][0]
        self.assertEqual((box["text"], box["scu"], box["done"]), ("0 of 12 boxes", None, None))

    def test_done_it_counts_no_more(self):
        man = self.manifest(self.state(boxes_done=True))
        self.assertEqual((man["unsized"], man["total"]["at_least"], man["grid"]["fits"]), (0, False, True))


# ---------------------------------------------------------------------------- left (U115)

class LeftTest(Case):
    def three(self):
        p = self.play()
        for i in (1, 2, 3):
            p.haul(mid(i)).drop(mid(i), 0, 24, STATION)
        return p

    def test_at_the_accept_left_is_the_total(self):
        man = self.manifest(self.three())
        self.assertEqual(man["left"]["scu"], man["total"]["scu"])
        self.assertEqual(man["total"]["text"], "72 SCU")
        self.assertEqual((man["grid"]["sub"], man["grid"]["fits"], man["grid"]["tone"]),
                         ("8 SCU more than the grid", False, "warn"))

    def test_a_delivered_haul_leaves_the_left(self):
        p = self.three()
        p.drop(mid(2), 0, 24, STATION, done=24, ev=E.ObjectiveComplete)
        man = self.manifest(p)
        self.assertEqual(man["total"]["text"], "72 SCU")
        self.assertEqual(man["left"], {"scu": "48", "at_least": False, "text": "48 SCU still to deliver"})
        self.assertEqual((man["grid"]["sub"], man["grid"]["fits"], man["grid"]["tone"]), ("room to spare", True, None))

    def test_part_over_and_failed(self):
        p = self.play().haul(mid(1)).haul(mid(2)).haul(mid(3))
        p.drop(mid(1), 0, 12, STATION, done=4)
        p.drop(mid(2), 0, 12, STATION, done=14)
        p.drop(mid(3), 0, 30, STATION).drop(mid(3), 0, 30, STATION, ev=E.ObjectiveFailed)
        man = self.manifest(p)
        self.assertEqual(man["left"]["scu"], "8")
        self.assertEqual(man["total"]["scu"], "54")


# ---------------------------------------------------------------------------- state, notes

class StateTest(Case):
    def test_one_stop_is_now_and_it_is_this_stop(self):
        p = self.play().haul(mid(1)).haul(mid(2))
        p.drop(mid(1), 0, 10, STATION).drop(mid(1), 1, 6, DEPOT, what="Quartz")
        p.drop(mid(2), 0, 5, OUTPOST, what="Gold").drop(mid(2), 1, 7, DEPOT, what="Gold", ev=E.ObjectiveFailed)
        m = self.cargo(p)
        self.assertIsNotNone(m["this_stop"])
        rows = self.rows(m["manifest"])
        now = [r for r in rows if r["state"] == "now"]
        self.assertEqual(len(now), 1)
        shown = m["contract"]["n"]
        self.assertEqual(now[0]["contract"], shown)
        self.assertEqual(now[0]["scu"], m["this_stop"]["big"])
        self.assertIn(now[0]["what"], m["this_stop"]["sub"])
        self.assertEqual([r["state"] for r in rows if r["what"] == "Gold" and r["scu"] == "7"], ["failed"])
        self.assertTrue(set(r["state"] for r in rows) <= {"now", "open", "done", "failed"})
        self.assertNotIn("active", [r["state"] for r in rows])

    def test_no_this_stop_no_now(self):
        p = self.play().haul(mid(1))
        p.drop(mid(1), 0, 10, STATION).drop(mid(1), 0, 10, STATION, done=10, ev=E.ObjectiveComplete)
        m = self.cargo(p)
        self.assertIsNone(m["this_stop"])
        self.assertEqual([r["state"] for r in self.rows(m["manifest"])], ["done"])


class NotesTest(Case):
    def test_one_line_per_count_in_order(self):
        p = self.play(briefs(Ex_Haul_A={"haul": haul_row(drops=3)})).haul(mid(1), "Ex_Haul_A").haul(mid(2)).haul(mid(3))
        p.drop(mid(1), 0, 10, STATION)
        p.drop(mid(3), 0, 4, DEPOT, what=None, unit="boxes")
        p.haul(mid(4))
        man = self.manifest(p)
        self.assertEqual([(n["kind"], n["text"]) for n in man["notes"]],
                         [("no_stops", "2 contracts have no stop in the log yet"),
                          ("short", "1 contract shows fewer drops in the log than its record gives"),
                          ("unsized", "1 contract has a drop-off whose SCU is not known"),
                          ("no_pickup", "4 contracts have no pickup in the log")])

    def test_singular_and_plural_and_none(self):
        doc = briefs(Ex_Haul_A={"haul": haul_row(drops=3)}, Ex_Haul_B={"haul": haul_row(drops=3)})
        p = self.play(doc).haul(mid(1), "Ex_Haul_A").haul(mid(2), "Ex_Haul_B").haul(mid(3))
        for m in (mid(1), mid(2)):
            p.pick(m, 0, "Crate", OUTPOST).drop(m, 0, 4, DEPOT, what=None, unit="boxes")
        p.pick(mid(3), 0, "Crate", OUTPOST)
        man = self.manifest(p)
        self.assertEqual([(n["kind"], n["text"]) for n in man["notes"]],
                         [("short", "2 contracts show fewer drops in the log than their records give"),
                          ("unsized", "2 contracts have drop-offs whose SCU is not known")])
        p = self.play().haul(mid(1))
        p.haul(mid(2)).pick(mid(2), 0, "Crate", OUTPOST)
        self.assertEqual([n["text"] for n in self.manifest(p)["notes"]],
                         ["1 contract has no stop in the log yet", "1 contract has no pickup in the log"])
        p = self.play().haul(mid(1)).pick(mid(1), 0, "Crate", OUTPOST).drop(mid(1), 0, 10, STATION)
        self.assertEqual(self.manifest(p)["notes"], [])


# ---------------------------------------------------------------------------- the grid's table

class GridTableTest(Case):
    def states(self):
        """{row: (play, grid)} for each row of the brief's table, each a state of its own."""
        out = {}
        p = self.play().haul(mid(1)).deliver(mid(1), 0, "Data Probe", DEPOT)
        out["none"] = (p, 64)
        p = self.play().haul(mid(1)).haul(mid(2)).drop(mid(1), 0, 20, STATION)
        out["at_least_under"] = (p, 64)
        p = self.play().haul(mid(1)).haul(mid(2)).drop(mid(1), 0, 70, STATION)
        out["at_least_over"] = (p, 64)
        out["under"] = (self.play().haul(mid(1)).drop(mid(1), 0, 20, STATION), 64)
        out["equal"] = (self.play().haul(mid(1)).drop(mid(1), 0, 64, STATION), 64)
        out["over"] = (self.play().haul(mid(1)).drop(mid(1), 0, 70, STATION), 64)
        out["at_least_none"] = (self.play().haul(mid(1)), 64)
        return out

    WANT = {"none": ("cargo grid", None), "at_least_none": ("?", None), "at_least_under": ("?", None),
            "at_least_over": ("at least 6 SCU more than the grid", False), "under": ("room to spare", True),
            "equal": ("exactly full", True), "over": ("6 SCU more than the grid", False)}

    def test_six_rows_and_their_tones(self):
        for row, (p, grid) in self.states().items():
            g = self.manifest(p, grid=grid)["grid"]
            self.assertEqual((g["sub"], g["fits"]), self.WANT[row], row)
            self.assertEqual(g["tone"], "warn" if g["fits"] is False else None, row)
            self.assertEqual((g["title"], g["big"], g["unit"]), ("Drake Golem OX grid", "64", "SCU"))

    def test_grid_out_of_the_table_is_never_toned(self):
        with mock.patch.dict(views.CARGO_WARN, clear=True):
            for row, (p, grid) in self.states().items():
                self.assertIsNone(self.manifest(p, grid=grid)["grid"]["tone"], row)

    def test_no_grid_figure(self):
        man = self.manifest(self.play().haul(mid(1)).drop(mid(1), 0, 70, STATION), grid=None)
        self.assertIsNone(man["grid"])
        self.assertEqual(man["total"]["text"], "70 SCU")


# ---------------------------------------------------------------------------- places, withdrawn, bounds

class PlacesTest(Case):
    def test_groups(self):
        p = self.play().haul(mid(1)).haul(mid(2)).haul(mid(3))
        p.drop(mid(1), 0, 5, STATION).drop(mid(1), 1, 6, STATION)
        p.drop(mid(2), 0, 7, STATION)
        p.drop(mid(3), 0, 8, "EX-STA").drop(mid(3), 1, 9, ROCK).drop(mid(3), 2, 3, OUTPOST)
        man = self.manifest(p)
        st = [pl for pl in man["places"] if pl["place"] in (STATION, "EX-STA")]
        self.assertEqual(len(st), 1)
        self.assertEqual(sorted(r["scu"] for r in st[0]["stops"]), ["5", "6", "7", "8"])
        self.assertEqual(len(man["places"]), 3)
        self.assertIn(ROCK, [pl["place"] for pl in man["places"]])

    def test_order(self):
        p = self.play().haul(mid(1)).haul(mid(2))
        p.drop(mid(1), 0, 5, DEPOT).drop(mid(1), 1, 6, OUTPOST).drop(mid(1), 2, 7, STATION)
        p.drop(mid(2), 0, 8, "Example Place 1").drop(mid(2), 0, 8, "Example Place 1", done=8, ev=E.ObjectiveComplete)
        man = self.manifest(p, here="ex-outpost")
        names = [pl["place"] for pl in man["places"]]
        self.assertEqual(names, [OUTPOST, DEPOT, STATION, "Example Place 1"])
        self.assertEqual([pl["here"] for pl in man["places"]], [True, False, False, False])
        man = self.manifest(p, here="ex-p1")     # here, but every stop there done: after every open place
        self.assertEqual([pl["place"] for pl in man["places"]][-1], "Example Place 1")
        self.assertTrue(man["places"][-1]["here"])

    def test_pickups_first_by_contract(self):
        p = self.play().haul(mid(1)).haul(mid(2))
        p.drop(mid(1), 0, 5, STATION).pick(mid(2), 0, "Crate", STATION).pick(mid(1), 0, "Box", STATION)
        rows = self.manifest(p)["places"][0]["stops"]
        self.assertEqual([(r["kind"], r["contract"]) for r in rows],
                         [("pickup", 1), ("pickup", 2), ("dropoff", 1)])
        self.assertEqual([r["text"] for r in rows], ["Box", "Crate", "Titanium 0 of 5 SCU"])

    def test_withdrawn_stops_have_no_row(self):
        p = self.play().haul(mid(1)).haul(mid(2)).drop(mid(2), 0, 5, STATION)
        p.drop(mid(1), 0, 9, DEPOT).drop(mid(1), 0, 9, DEPOT, ev=E.ObjectiveWithdrawn)
        man = self.manifest(p)
        n = views.contract_block(ctx_of(p.st), p.st.contracts[mid(2)])["n"]
        self.assertEqual([r["contract"] for r in self.rows(man)], [n])
        self.assertEqual(man["no_stops"], 1)


class BoundsTest(Case):
    def test_twenty_stops(self):
        p = self.play()
        for c in range(4):
            p.haul(mid(c + 1))
            for i in range(5):
                p.drop(mid(c + 1), i, i + 1, STATION)
        for c in (1, 2):                    # two done stops, from two contracts
            p.drop(mid(c), 0, 1, STATION, done=1, ev=E.ObjectiveComplete)
        man = self.manifest(p)
        rows = self.rows(man)
        self.assertEqual((len(rows), man["more"]), (16, 4))
        self.assertNotIn("done", [r["state"] for r in rows])
        self.assertEqual(man["total"]["text"], "60 SCU")
        self.assertEqual(man["left"]["text"], "58 SCU still to deliver")

    def test_nine_places(self):
        p = self.play()
        for i in range(1, 10):
            p.haul(mid(i)).drop(mid(i), 0, 1, "Example Place %d" % i)
        man = self.manifest(p)
        self.assertEqual(len(man["places"]), views.MAX_MANIFEST_PLACES)
        self.assertEqual(man["more"], 9 - len(self.rows(man)))
        self.assertEqual(man["more"], 1)
        self.assertEqual(man["total"]["scu"], "9")


class ContractNumberTest(Case):
    def test_each_row_is_its_blocks_n(self):
        p = self.play().haul(mid(1)).haul(mid(2)).haul(mid(3))
        for i in (1, 2, 3):
            p.drop(mid(i), 0, i, STATION)
        ns = {}
        for pin in (None, mid(1), mid(2)):
            ctx = ctx_of(p.st, pin=pin)
            n = ns[pin] = {c["mission_id"]: views.contract_block(ctx, c)["n"] for c in p.st.current_contracts()}
            man = views.cargo_view(ctx)["manifest"]
            self.assertEqual(len(self.rows(man)), 3)
            for r in self.rows(man):
                self.assertEqual(r["contract"], n[mid(int(r["scu"]))], pin)
        self.assertEqual((ns[None][mid(1)], ns[mid(1)][mid(1)], ns[mid(2)][mid(2)]), (3, 1, 1))


# ---------------------------------------------------------------------------- brief (U101)

class BriefTest(Case):
    def brief(self, doc_rows, internal="Ex_Haul_A", title=None):
        p = self.play(briefs(**doc_rows)).haul(mid(1), internal, title=title)
        return self.cargo(p)["brief"]

    def test_the_example(self):
        b = self.brief({"Ex_Haul_A": {"haul": haul_row(), "partial_pay": [[76, 99, 0.76], [26, 50, 0.15]]}})
        self.assertEqual(b, {
            "caption": "From the game's records",
            "lines": [{"kind": "route", "text": "Interstellar", "tone": None},
                      {"kind": "grade", "text": "Bulk", "tone": None},
                      {"kind": "box", "text": "boxes up to 32 SCU", "tone": None},
                      {"kind": "drops", "text": "2 drops", "tone": None},
                      {"kind": "partial", "text": "partial pay from 26%", "tone": None}],
            "line": "Interstellar · Bulk · boxes up to 32 SCU · 2 drops · partial pay from 26%",
            "orders": [{"what": "Titanium", "text": "48 SCU or more", "box": "boxes up to 16 SCU"},
                       {"what": "Hydrogen", "text": "8 to 24 SCU", "box": "boxes up to 2 SCU"}],
            "orders_more": 0,
            "orders_line": "Titanium 48 SCU or more, Hydrogen 8 to 24 SCU"})

    def test_each_line_absent_with_its_source(self):
        for field, bad in (("route", None), ("route", 3), ("grade", None), ("grade", ["Bulk"]),
                           ("max_box_scu", None), ("max_box_scu", True), ("max_box_scu", 0), ("max_box_scu", "32"),
                           ("drops", None), ("drops", "2"), ("drops", 0), ("drops", 1.5)):
            kinds = {"route": "route", "grade": "grade", "max_box_scu": "box", "drops": "drops"}
            b = self.brief({"Ex_Haul_A": {"haul": haul_row(**{field: bad})}})
            self.assertNotIn(kinds[field], [x["kind"] for x in b["lines"]], (field, bad))
        b = self.brief({"Ex_Haul_A": {"haul": haul_row(), "partial_pay": [["26", 50, 0.1], [1, 2]]}})
        self.assertNotIn("partial", [x["kind"] for x in b["lines"]])
        b = self.brief({"Ex_Haul_A": {"haul": haul_row(orders={"what": "Titanium", "min_scu": 4})}})
        self.assertEqual((b["orders"], b["orders_line"]), ([], None))

    def test_grade_pickups_and_one_drop(self):
        b = self.brief({"Ex_Haul_A": {"haul": haul_row(grade="ExtraSmall", pickups=1, drops=1)}})
        self.assertEqual([x["text"] for x in b["lines"]][1:], ["Extra small", "boxes up to 32 SCU", "1 drop"])
        b = self.brief({"Ex_Haul_A": {"haul": haul_row(grade="AVeryLongGradeWordIndeed", pickups=3)}})
        self.assertEqual([x["text"] for x in b["lines"]],
                         ["Interstellar", "AVeryLongGradeWordI…", "boxes up to 32 SCU", "2 drops", "3 pickups"])

    def test_orders(self):
        orders = [{"what": "Titanium", "min_scu": 48, "max_scu": None, "max_box_scu": 16},
                  {"what": "Quartz", "min_scu": 24, "max_scu": 24, "max_box_scu": None},
                  {"what": "Hydrogen", "min_scu": 8, "max_scu": 24, "max_box_scu": 2},
                  {"what": "Data Drive", "min_count": 1, "max_count": 1},
                  {"what": "Crate", "min_count": 3, "max_count": None},
                  {"what": "Sample", "min_count": 1, "max_count": 3},
                  {"what": "Mystery", "min_scu": None, "max_scu": None},
                  {"what": None, "min_scu": 2, "max_scu": 2, "max_box_scu": 1},
                  {"what": None, "min_count": None}]
        b = self.brief({"Ex_Haul_A": {"haul": haul_row(orders=orders)}})
        self.assertEqual([(o["what"], o["text"], o["box"]) for o in b["orders"]],
                         [("Titanium", "48 SCU or more", "boxes up to 16 SCU"), ("Quartz", "24 SCU", None),
                          ("Hydrogen", "8 to 24 SCU", "boxes up to 2 SCU"), ("Data Drive", "1 item", None),
                          ("Crate", "3 items", None), ("Sample", "1 to 3 items", None), ("Mystery", None, None),
                          (None, "2 SCU", "boxes up to 1 SCU")])
        self.assertEqual(b["orders_line"], "Titanium 48 SCU or more, Quartz 24 SCU, Hydrogen 8 to 24 SCU, "
                                           "Data Drive 1 item, Crate 3 items, Sample 1 to 3 items, Mystery, 2 SCU")

    def test_eight_orders_and_more(self):
        orders = [{"what": "Commodity Number %d With A Long Name" % i, "min_scu": 100 + i, "max_scu": None,
                   "max_box_scu": 32} for i in range(8)]
        b = self.brief({"Ex_Haul_A": {"haul": haul_row(orders=orders, orders_more=2)}})
        self.assertEqual((len(b["orders"]), b["orders_more"]), (8, 2))
        line = b["orders_line"]
        self.assertLessEqual(len(line), views.MAX_LINE)
        shown = line.split(", +")[0].split(", ")
        self.assertTrue(all(s in ["%s %s" % (o["what"], o["text"]) for o in b["orders"]] for s in shown))
        self.assertTrue(line.endswith(", +%d more" % (8 - len(shown) + 2)))

    def test_no_window_and_no_time_figure(self):
        for deadline in (None, 7777):
            row = {"haul": haul_row(), "deadline": deadline, "expected": 4321}
            p = self.play(briefs(Ex_Haul_A=row)).haul(mid(1), "Ex_Haul_A")
            m = self.cargo(p)
            self.assertNotIn("window", m["brief"])
            for t in texts(m):                  # no text of the whole model
                for fig in ("7777", "7,777", "4321", "4,321"):
                    self.assertNotIn(fig, t)

    def test_null_cases(self):
        self.assertIsNone(self.brief({"Ex_Haul_A": {"haul": None, "partial_pay": None}}))
        self.assertIsNone(self.brief({}, internal="Ex_Haul_Unknown"))
        p = self.play(missing=True).haul(mid(1), "Ex_Haul_A")
        self.assertIsNone(self.cargo(p)["brief"])
        self.assertIsNone(self.cargo(self.play())["brief"])
        p = self.play().haul(mid(1))
        p.st.contracts[mid(1)]["internal"] = {"not": "a text"}
        self.assertIsNone(self.cargo(p)["brief"])

    def test_a_name_gives_nothing(self):
        p = self.play(briefs(Example_5boxes_Courier={"haul": None, "partial_pay": [[26, 50, 0.1]]}))
        p.haul(mid(1), "Example_5boxes_Courier", title="Example_5boxes_Courier")
        m = self.cargo(p)
        self.assertEqual(m["brief"]["orders"], [])
        for k in NEW_CARGO:
            for t in texts(m[k]):
                self.assertNotIn("5", t.replace("partial pay from 26%", ""))
                self.assertNotIn("box", t)


# ---------------------------------------------------------------------------- pickup (U102)

class PickupTest(Case):
    def test_pickup(self):
        p = self.play().haul(mid(1)).drop(mid(1), 0, 5, STATION)
        self.assertEqual(self.cargo(p)["pickup"], {"text": "Pickup: ?"})
        p = self.play().haul(mid(1)).pick(mid(1), 0, "Data Probe", OUTPOST).deliver(mid(1), 0, "Data Probe", DEPOT)
        self.assertIsNone(self.cargo(p)["pickup"])
        self.assertIsNone(self.cargo(self.play())["pickup"])
        self.assertIsNone(self.cargo(self.play())["manifest"])
        p = self.play().haul(mid(1)).haul(mid(2)).haul(mid(3))
        p.drop(mid(1), 0, 5, STATION).pick(mid(2), 0, "Crate", OUTPOST)
        self.assertEqual(self.manifest(p)["no_pickup"], 2)

    def test_a_withdrawn_pickup_is_no_pickup(self):
        p = self.play().haul(mid(1)).pick(mid(1), 0, "Crate", OUTPOST).drop(mid(1), 0, 5, STATION)
        p.pick(mid(1), 0, "Crate", OUTPOST, ev=E.ObjectiveWithdrawn)
        self.assertEqual(self.cargo(p)["pickup"], {"text": "Pickup: ?"})


# ---------------------------------------------------------------------------- Travel's stops_there (U104)

class StopsThereTest(Case):
    def there(self, p, target="EX_STATION"):
        return views._stops_there(ctx_of(p.st), {"target": target} if target else None)

    def test_drop_offs_and_pickups(self):
        p = self.play().haul(mid(1)).haul(mid(2)).haul(mid(3))
        p.drop(mid(1), 0, 12, STATION, done=4).drop(mid(2), 0, 8, "EX-STA")
        p.drop(mid(2), 1, 30, STATION).drop(mid(2), 1, 30, STATION, done=30, ev=E.ObjectiveComplete)
        p.drop(mid(3), 0, 50, DEPOT).pick(mid(3), 0, "Data Probe", STATION)
        self.assertEqual(self.there(p), [{"kind": "dropoff", "text": "2 drop-offs here: 16 SCU"},
                                         {"kind": "pickup", "text": "1 pickup here: Data Probe"}])
        self.assertEqual(self.there(p, "EX_DEPOT"), [{"kind": "dropoff", "text": "1 drop-off here: 50 SCU"}])
        self.assertEqual(self.there(p, "EX_OUTPOST"), [])
        self.assertEqual(self.there(p, None), [])

    def test_two_pickups_and_no_figure(self):
        p = self.play().haul(mid(1)).haul(mid(2))
        p.pick(mid(1), 0, "Crate", STATION).pick(mid(2), 0, "Box", STATION).deliver(mid(2), 0, "Box", STATION)
        self.assertEqual(self.there(p), [{"kind": "dropoff", "text": "1 drop-off here"},
                                         {"kind": "pickup", "text": "2 pickups here"}])

    def test_in_travels_model(self):
        p = self.play().haul(mid(1)).drop(mid(1), 0, 12, STATION)
        p.ev(E.QuantumTarget, vehicle_class="DRAK_Golem_OX", vehicle_id="1", code="EX_STATION")
        self.assertEqual(views.travel_view(ctx_of(p.st))["stops_there"],
                         [{"kind": "dropoff", "text": "1 drop-off here: 12 SCU"}])
        self.assertEqual(views.travel_view(ctx_of(self.play().st))["stops_there"], [])


# ---------------------------------------------------------------------------- fix round 1 (review T501)

class FixRound1Test(Case):
    def test_an_id_only_drop_off_is_unsized(self):
        # F-A, the lead's ruling: an open drop-off with no unit and no item has a size nobody knows
        p = self.play().haul(mid(1)).drop(mid(1), 0, 12, STATION).blank(mid(1), 1)
        man = self.manifest(p)
        self.assertEqual((man["unsized"], man["total"]["at_least"], man["total"]["text"]), (1, True, "at least 12 SCU"))
        self.assertEqual((man["grid"]["sub"], man["grid"]["fits"]), ("?", None))
        self.assertIn(("unsized", "1 contract has a drop-off whose SCU is not known"),
                      [(n["kind"], n["text"]) for n in man["notes"]])
        blank = [r for r in self.rows(man) if r["what"] is None]
        self.assertEqual([(r["kind"], r["text"], r["scu"]) for r in blank], [("dropoff", None, None)])
        p.blank(mid(1), 1, ev=E.ObjectiveComplete)                    # done: no longer counted
        man = self.manifest(p)
        self.assertEqual((man["unsized"], man["total"]["at_least"], man["grid"]["sub"]), (0, False, "room to spare"))
        p = self.play().haul(mid(1)).drop(mid(1), 0, 12, STATION).deliver(mid(1), 1, "Data Probe", DEPOT)
        man = self.manifest(p)                                          # a courier's item stop is not one
        self.assertEqual((man["unsized"], man["total"]["at_least"], man["grid"]["fits"]), (0, False, True))
        p = self.play().haul(mid(1)).drop(mid(1), 0, 12, STATION, what=None)
        man = self.manifest(p)                                          # nor an SCU drop-off with no commodity
        self.assertEqual((man["unsized"], man["total"]["text"], man["grid"]["fits"]), (0, "12 SCU", True))

    def test_an_unreadable_pickup_is_not_unsized(self):
        # only a drop-off can be `unsized`: a pickup whose text matched no shape (id only) is not one
        p = self.play().haul(mid(1)).drop(mid(1), 0, 12, STATION)
        p.ev(E.ObjectiveNew, text="Something unreadable", mission_id=mid(1), objective_id="pickup_%s_1" % mid(1))
        man = self.manifest(p)
        self.assertEqual((man["unsized"], man["total"]["text"]), (0, "12 SCU"))

    def test_only_drop_offs_count_in_the_total(self):
        # a stop the state reads in SCU with a pickup's id: no part of `total` or `left`
        p = self.play().haul(mid(1)).drop(mid(1), 0, 12, STATION)
        p.ev(E.ObjectiveNew, text="Deliver 0/9 SCU of Quartz to %s" % DEPOT, mission_id=mid(1),
             objective_id="pickup_%s_0" % mid(1))
        man = self.manifest(p)
        self.assertIn(("pickup", "9"), [(r["kind"], r["scu"]) for r in self.rows(man)])
        self.assertEqual((man["total"]["text"], man["left"]["scu"]), ("12 SCU", "12"))

    def test_stops_there_with_a_drop_off_of_unknown_size(self):
        # F-C, the lead's ruling: the figure is not the whole when a stop there is counted in boxes
        # (an id-only drop-off has no place text, so it is never at the destination)
        p = self.play().haul(mid(1)).haul(mid(2)).drop(mid(1), 0, 10, STATION)
        p.drop(mid(2), 0, 4, STATION, what=None, unit="boxes")
        self.assertEqual(views._stops_there(ctx_of(p.st), {"target": "EX_STATION"}),
                         [{"kind": "dropoff", "text": "2 drop-offs here: at least 10 SCU"}])
        p = self.play().haul(mid(1)).haul(mid(2)).drop(mid(1), 0, 10, STATION)
        p.drop(mid(2), 0, 4, STATION, what=None, unit="boxes").drop(mid(2), 0, 4, STATION, what=None, unit="boxes",
                                                                    done=4, ev=E.ObjectiveComplete)
        self.assertEqual(views._stops_there(ctx_of(p.st), {"target": "EX_STATION"}),
                         [{"kind": "dropoff", "text": "1 drop-off here: 10 SCU"}])

    def test_the_current_stops_place_goes_second(self):
        p = self.play().haul(mid(1)).haul(mid(2)).drop(mid(2), 0, 5, DEPOT)
        p.haul(mid(3)).drop(mid(3), 0, 8, STATION)
        p.drop(mid(1), 0, 6, DEPOT).drop(mid(1), 1, 7, OUTPOST).drop(mid(1), 0, 6, DEPOT, ev=E.ObjectiveFailed)
        m = self.cargo(p)
        self.assertEqual((m["contract"]["id"], m["this_stop"]["big"]), (mid(1), "7"))
        self.assertEqual([pl["place"] for pl in m["manifest"]["places"]], [OUTPOST, DEPOT, STATION])
        self.assertEqual([pl["place"] for pl in self.manifest(p, here="ex-station")["places"]],
                         [STATION, OUTPOST, DEPOT])

    def test_the_contract_number_counts_a_held_contract_of_another_view(self):
        p = self.play().haul(mid(1)).haul(mid(2)).drop(mid(1), 0, 1, STATION).drop(mid(2), 0, 2, DEPOT)
        p.accept(mid(3), VR.BOUNTY)
        p.st.contracts[mid(3)].update(view="combat", kind="bounty")
        p.ev(E.ObjectiveNew, text="Defeat the example target", mission_id=mid(3), objective_id="obj_%s" % mid(3)[:8])
        ctx = ctx_of(p.st)
        n = {c["mission_id"]: views.contract_block(ctx, c)["n"] for c in p.st.current_contracts()}
        self.assertLess(n[mid(3)], max(n[mid(1)], n[mid(2)]))
        man = views.cargo_view(ctx)["manifest"]
        self.assertEqual(man["contracts"], 2)
        self.assertEqual(sorted((r["scu"], r["contract"]) for r in self.rows(man)),
                         [("1", n[mid(1)]), ("2", n[mid(2)])])

    def test_done_stops_leave_the_last_in_the_order_first(self):
        p = self.play()
        for c, k in ((1, 5), (2, 4), (3, 4), (4, 4)):            # 17 stops at one place
            p.haul(mid(c))
            for i in range(k):
                p.drop(mid(c), i, 10 * c + i, STATION)
        for c in (1, 4):
            p.drop(mid(c), 0, 10 * c, STATION, done=10 * c, ev=E.ObjectiveComplete)
        with mock.patch.object(views, "MAX_MANIFEST_STOPS", 99):
            whole = self.rows(self.manifest(p))
        done = [r for r in whole if r["state"] == "done"]
        self.assertEqual(len(done), 2)
        man = self.manifest(p)
        rows = self.rows(man)
        self.assertEqual((len(rows), man["more"]), (16, 1))
        self.assertNotIn(done[-1], rows)
        self.assertIn(done[0], rows)
        self.assertEqual(rows, [r for r in whole if r is not done[-1]])

    def test_inside_a_place_stops_go_by_contract(self):
        p = self.play().haul(mid(1)).haul(mid(2)).drop(mid(2), 0, 3, STATION)
        p.drop(mid(1), 0, 1, DEPOT).drop(mid(1), 1, 2, STATION)    # mid(1)'s stop there is its second
        m = self.cargo(p)
        self.assertEqual((m["contract"]["id"], m["contract"]["n"]), (mid(1), 1))
        st = [pl for pl in m["manifest"]["places"] if pl["place"] == STATION][0]["stops"]
        self.assertEqual([(r["contract"], r["scu"]) for r in st], [(1, "2"), (2, "3")])

    def test_route_is_cut_to_sixty(self):
        p = self.play(briefs(Ex_Haul_A={"haul": haul_row(route="R" * 70)})).haul(mid(1), "Ex_Haul_A")
        route = self.cargo(p)["brief"]["lines"][0]
        self.assertEqual((route["kind"], route["text"]), ("route", "R" * 59 + "…"))


# ---------------------------------------------------------------------------- each part fails alone

class FailsAloneTest(Case):
    def test_a_brief_lookup_that_raises(self):
        p = self.play(briefs(Ex_Haul_A={"haul": haul_row(drops=3)})).haul(mid(1), "Ex_Haul_A")
        p.drop(mid(1), 0, 10, STATION)
        ctx = ctx_of(p.st)
        with mock.patch.object(type(ctx.ref), "brief", side_effect=RuntimeError("x")):
            m = views.cargo_view(ctx)
        self.assertIsNone(m["brief"])
        self.assertEqual((m["manifest"]["short"], m["manifest"]["total"]["text"]), (0, "10 SCU"))
        self.assertEqual(m["pickup"], {"text": "Pickup: ?"})

    def test_each_part_in_its_guard(self):
        p = self.play().haul(mid(1)).drop(mid(1), 0, 10, STATION)
        for fn, key in (("_manifest", "manifest"), ("_cargo_brief", "brief"), ("_pickup", "pickup")):
            with mock.patch.object(views, fn, side_effect=RuntimeError("x")):
                m = views.cargo_view(ctx_of(p.st))
            self.assertIsNone(m[key])
            self.assertEqual(m["this_stop"]["big"], "10")
        with mock.patch.object(views, "_stops_there", side_effect=RuntimeError("x")):
            self.assertEqual(views.travel_view(ctx_of(p.st))["stops_there"], [])


# ---------------------------------------------------------------------------- a bad grid figure (T537)

class GridFigureTest(Case):
    """`cargo_view`'s `grid` reads a `ship_info.cargo_scu` that is not a finite number above 0 as unknown
    (null), as `_grid_scu` does for the trade keys, and the rest of Cargo still draws (T537; found by
    T520: a text or NaN figure raised and took down the whole model)."""

    def model(self, value):
        p = self.play().haul(mid(1)).drop(mid(1), 0, 10, STATION)
        ctx = ctx_of(p.st)
        ctx.f.ship_info = {"name": "Drake Golem OX", "cargo_scu": value}
        return views.cargo_view(ctx)

    def unknown(self, value):
        m = self.model(value)
        self.assertIsNone(m["grid"])
        self.assertEqual((m["view"], m["this_stop"]["big"], m["contract_total"]["big"]), ("cargo", "10", "10"))
        self.assertEqual(len(m["stops"]), 1)

    def test_a_text_figure(self):
        self.unknown("64")

    def test_a_nan_figure(self):
        self.unknown(float("nan"))

    def test_a_none_figure(self):
        self.unknown(None)

    def test_a_negative_figure(self):
        self.unknown(-64)

    def test_other_figures_that_are_no_grid(self):
        for value in (0, True, float("inf"), [64], {"scu": 64}):
            with self.subTest(value=value):
                self.unknown(value)

    def test_a_good_figure_still_draws(self):
        for value, big, sub in ((64, "64", "room to spare"), (10, "10", "exactly full"), (2.5, "2.5", "7.5 SCU more than the grid")):
            with self.subTest(value=value):
                self.assertEqual(self.model(value)["grid"], {"title": "Drake Golem OX grid", "big": big, "unit": "SCU", "sub": sub})

    def test_the_grid_in_its_guard(self):
        p = self.play().haul(mid(1)).drop(mid(1), 0, 10, STATION)
        with mock.patch.object(views, "_cargo_grid", side_effect=RuntimeError("x")):
            m = views.cargo_view(ctx_of(p.st))
        self.assertIsNone(m["grid"])
        self.assertEqual(m["this_stop"]["big"], "10")
        ctx = ctx_of(p.st)
        ctx.f.ship_info = {"cargo_scu": 64}                    # no name: the grid only is lost
        m = views.cargo_view(ctx)
        self.assertIsNone(m["grid"])
        self.assertEqual(m["this_stop"]["big"], "10")


class ManifestGridFigureTest(Case):
    """`manifest.grid` reads the figure as `cargo_view`'s `grid` does: a bad one costs `manifest.grid`
    only, not the whole manifest (T537)."""

    def manifest_of(self, value):
        p = self.play().haul(mid(1)).drop(mid(1), 0, 10, STATION)
        ctx = ctx_of(p.st)
        ctx.f.ship_info = {"name": "Drake Golem OX", "cargo_scu": value}
        return views.cargo_view(ctx)["manifest"]

    def unknown(self, value):
        man = self.manifest_of(value)
        self.assertIsNotNone(man)
        self.assertIsNone(man["grid"])
        self.assertEqual((man["contracts"], man["total"]["text"], man["left"]["text"]),
                         (1, "10 SCU", "10 SCU still to deliver"))

    def test_a_text_figure(self):
        self.unknown("64")

    def test_a_nan_figure(self):
        self.unknown(float("nan"))

    def test_a_none_figure(self):
        self.unknown(None)

    def test_a_negative_figure(self):
        self.unknown(-64)

    def test_other_figures_that_are_no_grid(self):
        for value in (0, True, float("inf"), [64], {"scu": 64}):
            with self.subTest(value=value):
                self.unknown(value)

    def test_a_good_figure_still_draws(self):
        for value, big, sub, fits in ((64, "64", "room to spare", True), (10, "10", "exactly full", True),
                                      (2.5, "2.5", "7.5 SCU more than the grid", False)):
            with self.subTest(value=value):
                g = self.manifest_of(value)["grid"]
                self.assertEqual((g["title"], g["big"], g["unit"], g["sub"], g["fits"]),
                                 ("Drake Golem OX grid", big, "SCU", sub, fits))

    def test_the_grid_in_its_guard(self):
        p = self.play().haul(mid(1)).drop(mid(1), 0, 10, STATION)
        ctx = ctx_of(p.st)
        ctx.f.ship_info = {"cargo_scu": 64}                    # no name: the grid only is lost
        man = views.cargo_view(ctx)["manifest"]
        self.assertIsNone(man["grid"])
        self.assertEqual(man["total"]["text"], "10 SCU")


class SalvageHoldFigureTest(Case):
    """Salvage's `hold` reads the seated ship's figure as Cargo's `grid` does: a bad one costs the hold
    only, not Salvage (T537). Here beside Cargo's grid tests for the context they share."""

    def salvage(self, value, goal=True):
        p = self.play()
        ctx = ctx_of(p.st)
        ctx.f.ship_info = {"name": "Drake Golem OX", "cargo_scu": value}
        if goal:
            ctx.run = {"salvage": {"goal": {"name": "RMC", "need_scu": 100, "held_scu": 20}}}
        return views.salvage_view(ctx)

    def unknown(self, value):
        for goal in (True, False):
            with self.subTest(goal=goal):
                m = self.salvage(value, goal)
                self.assertEqual(m["view"], "salvage")
                self.assertIsNone(m["hold"])
                if goal:
                    self.assertEqual((m["goal"]["title"], m["goal"]["need"]), ("RMC", "100"))

    def test_a_text_figure(self):
        self.unknown("64")

    def test_a_nan_figure(self):
        self.unknown(float("nan"))

    def test_a_none_figure(self):
        self.unknown(None)

    def test_a_negative_figure(self):
        self.unknown(-64)

    def test_other_figures_that_are_no_grid(self):
        for value in (0, True, float("inf"), [64], {"scu": 64}):
            with self.subTest(value=value):
                self.unknown(value)

    def test_a_good_figure_still_draws(self):
        for value, big, sub in ((64, "64", "About 2 full holds to go"), (80, "80", "About 1 full hold to go"),
                                (2.5, "2.5", "About 32 full holds to go")):
            with self.subTest(value=value):
                self.assertEqual(self.salvage(value)["hold"], {"title": "Drake Golem OX hold", "scu": big, "sub": sub})
        self.assertEqual(self.salvage(64, goal=False)["hold"], {"title": "Drake Golem OX hold", "scu": "64", "sub": None})

    def test_the_hold_in_its_guard(self):
        p = self.play()
        ctx = ctx_of(p.st)
        ctx.f.ship_info = {"cargo_scu": 64}                    # no name: the hold only is lost
        ctx.run = {"salvage": {"goal": {"name": "RMC", "need_scu": 100, "held_scu": 20}}}
        m = views.salvage_view(ctx)
        self.assertIsNone(m["hold"])
        self.assertEqual(m["goal"]["title"], "RMC")


if __name__ == "__main__":
    unittest.main()
