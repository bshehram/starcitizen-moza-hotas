"""Stage AC2a (dashboard/UPDATES.md phase 5; §7.9, §11 Q5, UP-R41, UP-R58; rulings U120, U122, U125): the
Crafting view's model (`views.crafting_view`), Now's digest of the picked blueprints (the now model's
`crafts`, `views.now_crafts`), the blueprint names on Idle's "Picked" line (`views._idle_picked`), and the
fleet row's parked-ship rule (the lead's word on AC2b's report, T582).

Each class names the requirement it holds. Every table here is invented and written to a temporary folder:
a blueprint table (blueprints.json), a brief table (`test_catalogs.briefs_doc` with families added), an ore
table and a refinery table. `crafts` under `now` is taken out of the samples' digests by
`tests/views_baseline.py` (`AC2A_NOW_PATHS`), so `SamplesKeepTheirModels` (`tests/test_views_tracker.py`)
holds that nothing else of any model changed. `crafting` is in `views.MODELS`, and since stage AC3 part V in
`plan.VIEWS` too: picked by hand only, never by a rule (UP-R58).
"""
import json
import unittest
from unittest import mock

import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_catalogs as TC
import test_views as TV
import test_views_fleet as TF
import test_views_tracker as TT
from scdash import catalogs, pickgroups, rules, views
from scdash import picks as pickslib
from scdash import plan as planlib
from scdash.refdata import RefData
from scdash.state import State

NOW = TF.NOW                      # Dec 2, 12:00 PM PST
OWNING = ("owned", "you have", "missing", "still needed")      # never said (the brief's rule)

# ---------------------------------------------------------------------------- the invented tables

ORE_NAMES = ("Agricium", "Laranite", "Iron", "Copper", "Gold", "Tin", "Quartz", "Beryl", "Taranite")
ORES = {"ores": dict({o: TV._ship_ore("Rare", 1000 + 100 * i, 3000 + 300 * i) for i, o in enumerate(ORE_NAMES)},
                     Unspawned=TV._ship_ore("Rare", 9000, 9900)),        # in the table, no spawn record
        "spots": {
            "example-moon": {"name": "Example Moon", "system": "Example", "body": "Example Moon", "kind": "moon",
                             "mixes": ["m"], "rocks": {"ship": [TV._row("Agricium", 0.05, "R_1000")] + [
                                 TV._row(o, 0.1, "R_%d" % (1000 + 100 * i)) for i, o in enumerate(ORE_NAMES) if i]}},
            "other-belt": {"name": "Other Belt", "system": "Example", "body": None, "kind": "belt", "mixes": ["m"],
                           "rocks": {"ship": [TV._row("Agricium", 0.03, "R_1000")]}}}}
REFINERIES = {"methods": {}, "places": {"example-station": {"name": "Example Station"},
                                        "example-city": {"name": "Example City"}},
              "stations": {"example-city": {"name": "Example City Refinery", "system": "Example",
                                            "yields": {"Agricium": [{"bonus": 3, "date": "2026-11-20"}]}},
                           "example-station": {"name": "Example Station Refinery", "system": "Example",
                                               "yields": {"Agricium": [{"bonus": 7, "date": "2026-11-17"}]}}}}

N = TC._need
DRIVE = TC.DRIVE                  # "qdrv-s03-example-drive", the plan's example
RIFLE = "wpn-example-rifle"       # five families hand it out
ORPHAN = "armr-example-orphan"    # in a pool no family hands out
MANY = "armr-example-many"        # eight needs
PICKY = "comp-example-picky"      # the brief's pick_ores order
EIGHT = "comp-example-eight"      # eight ores
TEN = "comp-example-ten"          # ten long needs
LONG = "comp-example-long"        # a name over 60 characters, a kind the words lack
EX_FAM = "bounty-hunters-guild/ship-bounty/ship/lawful"
POOL_DRIVE, POOL_RIFLE = "Example_Pool_Drive", "Example_Pool_Rifle"
FIVE = [("fam-a/defend/ship/-", "Alpha Co", "defend", 0.1, 4), ("fam-b/defend/ship/-", "Beta Co", "defend", 0.5, None),
        ("fam-c/haul-a-b/-/lawful", "Gamma Co", "haul-a-b", 1.0, 12), ("fam-d/story/-/-", None, "story", 0.25, 30),
        ("fam-e/defend/ship/-", "Epsilon Co", "defend", 0.75, 3)]
TIMES = {"bp-t60": 60, "bp-t1": 1, "bp-tnone": None, "bp-t1440": 86400, "bp-tover": 86401, "bp-t0": 0}


def blueprints_doc():
    rows = [TC._bprow(DRIVE, name="Example Drive", kind="ship components", slot="QuantumDrive", size=3, time_s=1710,
                      needs=[N("Agricium", 4.28, ore="Agricium", q=600), N("Example Gem", 3, unit="count", alt=True, slot="Lens")],
                      stats=["Fuel use", "Speed"], pools=[POOL_DRIVE]),
            TC._bprow(RIFLE, name="Example Rifle", kind="personal weapons", time_s=300,
                      needs=[N("Iron", 1.5, ore="Iron")], pools=[POOL_RIFLE]),
            TC._bprow(ORPHAN, name="Example Helmet", time_s=120, needs=[N("Tin", 0.5, ore="Tin")], pools=["Example_Pool_Nobody"]),
            TC._bprow(MANY, name="Example Many", time_s=600, needs=[N("Exampleite %d" % i, i + 1) for i in range(8)],
                      stats=["Integrity", "EM signature", "Fuel use", "Speed", "Heat", "Mass"]),
            TC._bprow(PICKY, name="Example Picky", time_s=600, needs=[
                N("Iron", 0.5, ore="Iron"), N("Copper", 2, unit="count", ore="Copper"), N("Agricium", 4.28, ore="Agricium", q=600),
                N("Laranite", 1.7, ore="Laranite", alt=True), N("Example Gem", 9, unit="count"),
                N("Absentite", 9.0, ore="Absentite"), N("Agricium", 1.0, ore="Agricium", q=800, alt=True),
                N("Unspawned", 8.0, ore="Unspawned")]),
            TC._bprow(EIGHT, name="Example Eight", time_s=600, needs=[
                N(o, 0.1 * (i + 1), ore=o) for i, o in enumerate(("Gold", "Tin", "Quartz", "Beryl", "Taranite", "Copper", "Iron",
                                                                   "Agricium"))]),
            TC._bprow(TEN, name="Example Ten", time_s=600, needs=[N("Exampleite Number %02d" % i, 1.25) for i in range(10)]),
            TC._bprow(LONG, name="Example " + "Long" * 20, kind="gadgets", time_s=7500, needs=[N("Iron", 2.0, ore="Iron")])]
    rows += [TC._bprow(k, name="Timer %s" % k, time_s=t) for k, t in TIMES.items()]
    return {"_meta": {"build": "4.10.201.48085", "change": TC.CHANGE, "generated_by": "invented", "lookup": "invented"},
            "rows": rows}


def briefs_doc():
    """`test_catalogs.briefs_doc` and six families: the example's, which hands out the drive's pool at 25% from
    12, and FIVE, which hand out the rifle's at the chances and sizes FIVE gives."""
    d = TC.briefs_doc()
    d["families"][EX_FAM] = TC._family("Bounty Hunters Guild", "ship-bounty", "ship", True, None, {"Easy": 1}, contracts=1)
    d["contracts"]["BHG_Bounty_01"] = TC._row(EX_FAM, "Easy", bps=[TC._bp(POOL_DRIVE, 12, 0.25)])
    for i, (fam, giver, shape, chance, size) in enumerate(FIVE):
        d["families"][fam] = TC._family(giver, shape, None, None, None, {"Easy": 1}, contracts=1)
        d["contracts"]["Five_%d" % i] = TC._row(fam, "Easy", bps=[TC._bp(POOL_RIFLE, size, chance)])
    return d


class Case(unittest.TestCase):
    def ref(self, briefs=True, blueprints=True, ores=True):
        t = TC.Tables(briefs=briefs_doc() if briefs else None)
        self.addCleanup(t.cleanup)
        if blueprints:
            TC.write_table(t.dir, blueprints_doc())
        for name, doc in (("ores", ORES if ores else None), ("refineries", REFINERIES)):
            if doc is not None:
                (t.dir / (name + ".json")).write_text(json.dumps(doc), encoding="utf-8")
        return t.ref()

    def ctx(self, keys=(), ref=None, stored=True, **kw):
        """A context over the invented tables with `keys` picked: through the real picks block
        (`picks.block`, picked at 10:12 AM) when `stored`, else the group's items set as they are."""
        ref = ref or self.ref(**kw)
        c = TT.ctx_of(State(TF.NAMES, ref), live=False, now=NOW)
        if stored:
            at = "2026-12-02T10:12:00-08:00"
            c.picks = pickslib.block(c, {"crafts": {"items": [{"key": k} for k in keys], "at": at}}, None)
        else:
            c.picks = pickslib.empty_block()
            c.picks["crafts"] = {"items": [{"key": k, "name": "Name %s" % k} for k in keys], "text": "Picked 10:12 AM",
                                 "left_out": 0, "max": 4}
        return c

    def view(self, c):
        m = views.crafting_view(c)
        for text in TT.texts(m):
            self.assertLessEqual(len(text), views.MAX_LINE, text)
            for word in OWNING:
                self.assertNotIn(word, text.lower(), "nothing says what the user owns: %r" % text)
        return m

    def card(self, key, **kw):
        cards = self.view(self.ctx([key], **kw))["cards"]
        self.assertEqual(len(cards), 1)
        return cards[0]


# ---------------------------------------------------------------------------- UP-R41, a card

class TheExampleCardTest(Case):
    """UP-R41: the brief's example from invented tables, field by field. Two fields differ from the example
    on purpose: a count reads as `refdata._amount_text` words it ("3 pieces"), and one family gives `more` 0."""

    def test_the_example(self):
        m = self.view(self.ctx([DRIVE]))
        self.assertEqual(m, {
            "view": "crafting",
            "cards": [{"key": DRIVE, "name": "Example Drive", "kind": "Ship component", "time": "28 min",
                       "needs": [{"what": "Agricium", "amount": "4.28 SCU", "quality": "600+", "alt": False,
                                  "found": "Example Moon 5%", "refine": "+7% at Example Station (Nov 17)"},
                                 {"what": "Example Gem", "amount": "3 pieces", "quality": None, "alt": True,
                                  "found": None, "refine": None}],
                       "needs_more": 0,
                       "stats": "Quality moves: fuel use, speed",
                       "from": {"rows": [{"family": EX_FAM, "text": "Bounty Hunters Guild · Ship bounty",
                                          "chance": "25%: one of 12 in the pool"}], "more": 0},
                       "pick_ores": [{"ore": "Agricium", "min_quality": 600}],
                       "timer_min": 29}],
            "more": 0, "nothing_picked": False, "table_missing": False,
            "picked_text": "Picked 10:12 AM", "left_out": 0})


class FromTest(Case):
    """`from`: at most MAX_FROM rows, the highest chance first; none and missing stay two facts (U120)."""

    def test_five_families_give_three_rows_and_more_two(self):
        f = self.card(RIFLE)["from"]
        self.assertEqual(f, {"rows": [
            {"family": "fam-c/haul-a-b/-/lawful", "text": "Gamma Co · Haul A to B", "chance": "100%: one of 12 in the pool"},
            {"family": "fam-e/defend/ship/-", "text": "Epsilon Co · Defend", "chance": "75%: one of 3 in the pool"},
            {"family": "fam-b/defend/ship/-", "text": "Beta Co · Defend", "chance": "50%"}], "more": 2})

    def test_the_shape_alone_with_no_giver(self):
        with mock.patch.object(views, "MAX_FROM", 5):
            rows = self.card(RIFLE)["from"]["rows"]
        self.assertEqual(rows[3], {"family": "fam-d/story/-/-", "text": "Story", "chance": "25%: one of 30 in the pool"})

    def test_no_family_gives_an_empty_list(self):
        self.assertEqual(self.card(ORPHAN)["from"], {"rows": [], "more": 0})

    def test_the_brief_table_missing_gives_null_and_the_card_stands(self):
        c = self.card(DRIVE, briefs=False)
        self.assertIsNone(c["from"])
        self.assertEqual((c["name"], c["timer_min"], c["needs"][0]["what"]), ("Example Drive", 29, "Agricium"))


class PickOresTest(Case):
    """`pick_ores`: what "Pick its ores" would send to POST /api/picks/ores."""

    def test_the_order_once_each_and_what_is_left_out(self):
        # 4.28 (Agricium, also named at 1.0 with 800 as a choice), 1.7 (Laranite, a choice), 0.5 (Iron), then the
        # count (Copper). Left out: Example Gem (no ore), Absentite (the ore table lacks it), Unspawned (no
        # spawn record: the route refuses it).
        self.assertEqual(self.card(PICKY)["pick_ores"], [
            {"ore": "Agricium", "min_quality": 800}, {"ore": "Laranite", "min_quality": None},
            {"ore": "Iron", "min_quality": None}, {"ore": "Copper", "min_quality": None}])

    def test_eight_ores_give_the_six_largest(self):
        # The largest need is last in the recipe: it stays, and the two smallest go.
        self.assertEqual([p["ore"] for p in self.card(EIGHT)["pick_ores"]],
                         ["Agricium", "Iron", "Copper", "Taranite", "Beryl", "Quartz"])

    def test_the_bound_is_the_routes(self):
        self.assertEqual(views.CARD_PICK_ORES, pickslib.MAX_PICK_ORES)

    def test_each_entry_is_one_the_route_takes(self):
        ref = self.ref()
        for p in self.card(PICKY)["pick_ores"] + self.card(EIGHT)["pick_ores"]:
            self.assertEqual(pickslib.ores_from_request([p], ref), [p])

    def test_no_ore_table_gives_an_empty_list(self):
        self.assertEqual(self.card(PICKY, ores=False)["pick_ores"], [])


class TimerTest(Case):
    """`timer_min`: minutes rounded up, at least 1; null with no time and over the route's most."""

    def test_the_minutes(self):
        self.assertEqual(self.card(DRIVE)["timer_min"], 29)             # 1710 s
        got = {k: self.card(k)["timer_min"] for k in TIMES}
        self.assertEqual(got, {"bp-t60": 1, "bp-t1": 1, "bp-tnone": None, "bp-t1440": 1440, "bp-tover": None, "bp-t0": 1})

    def test_the_bound_is_the_routes(self):
        from scdash import service
        self.assertEqual(views.CARD_TIMER_MAX, service.MINUTES_RANGE[1])


class NeedsTest(Case):
    """`needs`: at most MAX_NEEDS in the recipe's order; a count; a need with no ore; quality."""

    def test_eight_needs_give_six_and_more_two(self):
        c = self.card(MANY)
        self.assertEqual([n["what"] for n in c["needs"]], ["Exampleite %d" % i for i in range(6)])
        self.assertEqual(c["needs_more"], 2)

    def test_a_count_and_a_need_with_no_ore(self):
        gem = self.card(DRIVE)["needs"][1]
        self.assertEqual((gem["amount"], gem["found"], gem["refine"]), ("3 pieces", None, None))
        one = self.ctx([DRIVE])
        with mock.patch.object(one.ref, "blueprint", return_value=dict(one.ref.blueprint(DRIVE), needs=[
                {"resource": "Example Gem", "ore": None, "amount": 1, "unit": "count", "min_quality": None, "alt": False}])):
            self.assertEqual(self.view(one)["cards"][0]["needs"][0]["amount"], "1 piece")

    def test_quality_null_for_zero_and_null(self):
        c = self.ctx([DRIVE])
        row = c.ref.blueprint(DRIVE)
        needs = [dict(row["needs"][0], min_quality=q) for q in (0, None, 600, 1000.0)]
        with mock.patch.object(c.ref, "blueprint", return_value=dict(row, needs=needs)):
            got = [n["quality"] for n in self.view(c)["cards"][0]["needs"]]
        self.assertEqual(got, [None, None, "600+", "1,000+"])

    def test_stats_at_most_four_in_lower_case(self):
        self.assertEqual(self.card(MANY)["stats"], "Quality moves: integrity, EM signature, fuel use, speed, +2 more")
        self.assertIsNone(self.card(RIFLE)["stats"])


class StatesTest(Case):
    """The view's states: nothing picked, the table missing, a key the table lacks, four, a broken row."""

    def test_nothing_picked(self):
        m = self.view(self.ctx([]))
        self.assertEqual((m["cards"], m["more"], m["nothing_picked"], m["table_missing"]), ([], 0, True, False))

    def test_the_table_missing(self):
        m = self.view(self.ctx([DRIVE], stored=False, blueprints=False))
        self.assertEqual((m["cards"], m["nothing_picked"], m["table_missing"]), ([], False, True))

    def test_a_key_the_table_lacks_is_skipped(self):
        m = self.view(self.ctx(["no-such-blueprint", DRIVE], stored=False))
        self.assertEqual([c["key"] for c in m["cards"]], [DRIVE])
        self.assertEqual(m["more"], 0)

    def test_four_picked_give_four_cards(self):
        m = self.view(self.ctx([DRIVE, RIFLE, ORPHAN, MANY]))
        self.assertEqual([c["key"] for c in m["cards"]], [DRIVE, RIFLE, ORPHAN, MANY])
        self.assertEqual(m["more"], 0)

    def test_five_items_give_four_and_more_one(self):
        m = self.view(self.ctx([DRIVE, RIFLE, ORPHAN, MANY, PICKY], stored=False))
        self.assertEqual((len(m["cards"]), m["more"]), (views.MAX_CRAFT_CARDS, 1))

    def test_a_row_whose_needs_hold_a_number_costs_that_card_alone(self):
        c = self.ctx([DRIVE, RIFLE])
        real = c.ref.blueprint
        broken = lambda k: dict(real(k), needs=[5]) if k == DRIVE else real(k)      # noqa: E731
        with mock.patch.object(c.ref, "blueprint", side_effect=broken):
            m = self.view(c)
        self.assertEqual([x["key"] for x in m["cards"]], [RIFLE])

    def test_picked_text_and_left_out_are_the_groups(self):
        c = self.ctx([DRIVE], stored=False)
        c.picks["crafts"].update(text="Picked Nov 30, 4:12 PM", left_out=2)
        m = self.view(c)
        self.assertEqual((m["picked_text"], m["left_out"]), ("Picked Nov 30, 4:12 PM", 2))


class CardEqualsTheTableTest(Case):
    """A card's `name`, `kind` and `time` are the blueprint catalog's row's (`catalogs.blueprint_row`)."""

    def test_each_key(self):
        ref = self.ref()
        for key in (DRIVE, RIFLE, LONG, "bp-tnone", "bp-t1440"):
            with self.subTest(key=key):
                card, row = self.card(key, ref=ref), catalogs.blueprint_row(ref, key)
                self.assertEqual((card["name"], card["kind"], card["time"]), (row["name"], row["kind"], row["time"]))
        self.assertEqual(self.card(LONG, ref=ref)["time"], "2 h 05 min")
        self.assertEqual(len(self.card(LONG, ref=ref)["name"]), views.MAX_NAME_TEXT)


# ---------------------------------------------------------------------------- Now's `crafts` (U125)

class NowCraftsTest(Case):
    """Now's `crafts`: at most MAX_NOW_CRAFTS lines, the rest counted; `picked` unchanged."""

    def crafts(self, keys, **kw):
        m = views.now_view(self.ctx(keys, **kw))
        for text in TT.texts(m["crafts"]):
            self.assertLessEqual(len(text), views.MAX_LINE)
        return m["crafts"]

    def test_one_two_and_five(self):
        self.assertEqual(self.crafts([DRIVE]), {"lines": [
            "Example Drive: Agricium 4.28 SCU, Example Gem 3 pieces (a choice)"], "more": 0})
        self.assertEqual(self.crafts([DRIVE, RIFLE]), {"lines": [
            "Example Drive: Agricium 4.28 SCU, Example Gem 3 pieces (a choice)", "Example Rifle: Iron 1.5 SCU"], "more": 0})
        five = self.crafts([DRIVE, RIFLE, ORPHAN, MANY, PICKY], stored=False)
        self.assertEqual((len(five["lines"]), five["more"]), (2, 3))

    def test_ten_needs_cut_at_a_whole_piece(self):
        line = self.crafts([TEN])["lines"][0]
        self.assertLessEqual(len(line), views.MAX_LINE)
        head, _, body = line.partition(": ")
        self.assertEqual(head, "Example Ten")
        pieces = body.split(", ")
        self.assertRegex(pieces[-1], r"^\+\d+ more$")
        shown = pieces[:-1]
        self.assertEqual(shown, ["Exampleite Number %02d 1.25 SCU" % i for i in range(len(shown))])
        self.assertEqual(int(pieces[-1].split()[0][1:]), 10 - len(shown))

    def test_null_with_nothing_picked_or_no_table(self):
        self.assertIsNone(self.crafts([]))
        self.assertIsNone(self.crafts([DRIVE], stored=False, blueprints=False))

    def test_picked_is_mains(self):
        # Literals from 57285f3 (main before the stage), for the same picks block with a blueprint added.
        c = idle_ctx(self, crafts=[DRIVE])
        self.assertEqual(views.now_view(c)["picked"], {"asof": "11:05 AM", "ores": "Laranite 600+, Titanium",
                                                       "place": "Place: Lyria (picked Nov 30, 4:04 PM)"})


# ---------------------------------------------------------------------------- Idle's "Picked" line (§7.9)

ORES_PICKED = [{"ore": "Laranite", "min_quality": 600}, {"ore": "Titanium", "min_quality": None}]
LONG_ORES = [{"ore": "Exampleite%02d" % i, "min_quality": 700} for i in range(12)]
PLACE = {"from": "pick", "name": "Lyria", "spot": "lyria", "text": "Picked Nov 30, 4:04 PM"}
# Idle's entry with no blueprint picked, taken from 57285f3 (an export of main before the stage), byte for byte.
MAIN_IDLE = {
    "ores_place": "Laranite 600+, Titanium · place: Lyria (picked Nov 30, 4:04 PM)",
    "ores": "Laranite 600+, Titanium",
    "place": "Place: Lyria (picked Nov 30, 4:04 PM)",
    "long_place": "Exampleite00 700+, Exampleite01 700+, Exampleite02 700+, Exampleite03 700+, Exampleite04 700+, "
                  "Exampleite05 700+, Examp… · place: Lyria (picked Nov 30, 4:04 PM)",
    "long": "Exampleite00 700+, Exampleite01 700+, Exampleite02 700+, Exampleite03 700+, Exampleite04 700+, "
            "Exampleite05 700+, Exampleite06 700+, Exampleite07 700+, Example…"}
CASES = {"ores_place": (ORES_PICKED, PLACE), "ores": (ORES_PICKED, None), "place": ([], PLACE),
         "long_place": (LONG_ORES, PLACE), "long": (LONG_ORES, None), "none": ([], None)}


def idle_ctx(test, case="ores_place", crafts=(), names=None):
    ores, place = CASES[case]
    c = test.ctx([], stored=False)
    c.picks["ores"], c.picks["ores_text"], c.picks["place"] = ores, "Picked 11:05 AM" if ores else None, place
    c.picks["crafts"]["items"] = [{"key": k, "name": (names or {}).get(k, k.split("-", 1)[1].replace("-", " ").title())}
                                  for k in crafts]
    return c


def idle_picked(c):
    got = [e["text"] for e in views.idle_view(c)["lists"] if e["label"] == "Picked"]
    for text in got:
        assert len(text) <= views.MAX_LINE, text
    return got[0] if got else None


class IdlePickedTest(Case):
    """§7.9: the entry names the picked blueprints after what it says today; unchanged with none picked."""

    def test_the_three_wordings(self):
        both = [DRIVE, RIFLE]
        names = {DRIVE: "Example Drive", RIFLE: "Example Rifle"}
        self.assertEqual(idle_picked(idle_ctx(self, "ores_place", both, names)),
                         "Laranite 600+, Titanium · place: Lyria (picked Nov 30, 4:04 PM) · craft: Example Drive, Example Rifle")
        self.assertEqual(idle_picked(idle_ctx(self, "none", both, names)), "Craft: Example Drive, Example Rifle")
        self.assertEqual(idle_picked(idle_ctx(self, "place", both, names)),
                         "Place: Lyria (picked Nov 30, 4:04 PM) · craft: Example Drive, Example Rifle")
        self.assertEqual(idle_picked(idle_ctx(self, "ores", both, names)),
                         "Laranite 600+, Titanium · craft: Example Drive, Example Rifle")

    def test_with_no_blueprint_the_entry_is_mains(self):
        for case, want in MAIN_IDLE.items():
            with self.subTest(case=case):
                self.assertEqual(idle_picked(idle_ctx(self, case)), want)
        self.assertIsNone(idle_picked(idle_ctx(self, "none")))

    def test_the_names_give_way_first(self):
        keys = ["bp-%d" % i for i in range(4)]
        names = {k: "Example Long Blueprint Name %d" % i for i, k in enumerate(keys)}
        text = idle_picked(idle_ctx(self, "ores_place", keys, names))
        front = "Laranite 600+, Titanium · place: Lyria (picked Nov 30, 4:04 PM) · craft: "
        self.assertTrue(text.startswith(front), text)
        self.assertEqual(text[len(front):], "Example Long Blueprint Name 0, Example Long Blueprint Name 1, +2 more")

    def test_then_the_ores_and_the_place_time_always_shows(self):
        keys = ["bp-%d" % i for i in range(4)]
        names = {k: "Example Long Blueprint Name %d" % i for i, k in enumerate(keys)}
        text = idle_picked(idle_ctx(self, "long_place", keys, names))
        self.assertTrue(text.endswith(" · place: Lyria (picked Nov 30, 4:04 PM) · craft: +4 more"), text)
        self.assertTrue(text.startswith("Exampleite00 700+, "), text)
        self.assertLessEqual(len(text), views.MAX_LINE)
        alone = idle_picked(idle_ctx(self, "long", keys, names))
        self.assertTrue(alone.endswith("… · craft: +4 more"), alone)


# ---------------------------------------------------------------------------- UP-R58, the guards

class NotTurnedOnTest(Case):
    """UP-R58: the model exists; until stage AC3 the view was not chosen, listed or sent, and since its part V
    it is listed and sent on a hand pick (no rule chooses it: test_view_rules)."""

    def test_the_model_is_reachable_by_name(self):
        c = self.ctx([DRIVE])
        self.assertIs(views.MODELS["crafting"], views.crafting_view)
        self.assertEqual(views.model(c, "crafting", {"name": "crafting"})["view"], "crafting")

    def test_crafting_is_turned_on(self):
        """Since stage AC3 part V (until then the opposite: never sent before AC3)."""
        self.assertIn("crafting", planlib.VIEWS)
        self.assertIn("crafting", rules.VIEWS)

    def test_only_now_has_crafts(self):
        c = self.ctx([DRIVE])
        self.assertEqual({v for v in views.MODELS if "crafts" in views.model(c, v, {"name": v})}, {"now"})


class NoWordOfOwningTest(Case):
    """No text of the model, over every state these tests make, says what the user owns or holds."""

    def test_every_state(self):
        keys = [DRIVE, RIFLE, ORPHAN, MANY, PICKY, EIGHT, TEN, LONG] + list(TIMES)
        for kw in ({}, {"briefs": False}, {"ores": False}, {"blueprints": False}):
            ref = self.ref(**kw)
            for i in range(0, len(keys), 4):
                c = self.ctx(keys[i:i + 4], ref=ref, stored=False)
                for m in (views.crafting_view(c), views.now_view(c)["crafts"], views.idle_view(c)["lists"]):
                    for text in TT.texts(m):
                        self.assertLessEqual(len(text), views.MAX_LINE)
                        for word in OWNING:
                            self.assertNotIn(word, text.lower(), text)


# ---------------------------------------------------------------------------- the fleet row (T582, the lead)

class FleetParkedPlaceTest(TF.Case):
    """A fleet row leaves its place out when the place names the user's own parked ship: the state's marker
    (`names.is_marker`) and the ledger's place starting "your parked"."""

    def test_a_parked_marker_or_place_is_left_out(self):
        p = TF.Play(TF.Fleet(self).ref)
        p.ship("101", "ANVL_Liberator", "quantum_target", TF.pst("Nov 30 1:00 PM"), "XX_EXAMPLE_STATION")
        # The marker of vehicle 101 is _102 (`names.marker_vehicle`: the marker's id less one).
        p.ship("102", "DRAK_Golem_OX", "seat_left", TF.pst("Nov 30 3:05 PM"), "UnattendedVehicleMarker_102")
        self.assertEqual(p.st.place_word("UnattendedVehicleMarker_102"), "your parked Anvil Liberator")
        ships = [TF.led_row("ORIG_m80", "seat_left", TF.pst("Nov 29 6:40 PM"), "your parked Anvil Liberator"),
                 TF.led_row("ANVL_C8R_Pisces", "ship_retrieved", TF.pst("Nov 28 9:12 PM"), "Your parked ship")]
        rows = {r["ship"]: r["text"] for r in self.fleet(p.st, ships)["rows"]}
        self.assertEqual(rows, {"Drake Golem OX": "Seat left, Nov 30, 3:05 PM",
                                "Anvil Liberator": "Quantum route set at Example Station, Nov 30, 1:00 PM",
                                "Origin M80": "Seat left, Nov 29, 6:40 PM",
                                "Anvil C8R Pisces Rescue": "Retrieved, Nov 28, 9:12 PM"})
        for text in rows.values():
            self.assertNotIn("parked", text.lower())


if __name__ == "__main__":
    unittest.main()
