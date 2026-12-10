"""Stage AC2b (dashboard/UPDATES.md phase 5; §7.12, §7.13, UP-R42; rulings U122 to U125): Idle's fleet
block (the idle model's `fleet`, `views.fleet_block`) and Now's injury line (the now model's `health`,
`views.injury_words`, the wording Combat's `health` shares).

Each class names the requirement it holds. Every place, time and vehicle id is invented. The fleet
is an invented fleet file in a temporary folder (`RefData(fleet=<path>)`, plan T442), never the
user's: its classes are keys of the tracked ships table, as in `tests/fleet_fixture.json`, so that
`RefData.ship` finds them. The two new keys are taken out of the samples' digests by
`tests/views_baseline.py` (`AC2B_IDLE_PATHS`, `AC2B_NOW_PATHS`), so `SamplesKeepTheirModels`
(`tests/test_views_tracker.py`) holds that nothing else of any model changed.
"""
import itertools
import json
import shutil
import tempfile
import unittest
from datetime import datetime
from unittest import mock

import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_views_tracker as TT
from scdash import events as E
from scdash import views
from scdash.names import LocationNames
from scdash.refdata import RefData
from scdash.state import VEHICLE_KINDS, State
from scdash.words import parse_time

TZ = TT.TZ                    # PST, the views tests' fixed zone
NOW = parse_time("2026-12-02T12:00:00-08:00")
NAMES = LocationNames({
    "XX_EXAMPLE_STATION": {"name": "Example Station", "short": "Example", "kind": "station",
                           "place": "example-station", "body": "Example Body", "system": "Example"},
    "XX_EXAMPLE_CITY": {"name": "Example City", "short": "City", "kind": "city", "place": "example-city",
                        "body": "Example Body", "system": "Example"},
    "XX_LONG_PLACE": {"name": "Long Place " + "x" * 189, "short": "Long", "kind": "station",
                      "place": "long-place", "body": "Example Body", "system": "Example"},
})
# The invented fleet: eight classes of the tracked ships table, named as the fleet file says.
FLEET = {"DRAK_Golem_OX": "Drake Golem OX", "ORIG_m80": "Origin M80", "ANVL_C8R_Pisces": "Anvil C8R Pisces Rescue",
         "ANVL_Liberator": "Anvil Liberator", "DRAK_Golem": "Drake Golem", "RSI_Salvation": "RSI Salvation",
         "DRAK_Corsair": "Drake Corsair", "RSI_Perseus": "RSI Perseus"}
NOT_FLEET = "DRAK_Ironclad_Assault"      # in the ships table, not in the invented fleet
BANNED = ("aboard", "inside", "carried", "parked in", "claim")   # §7.12, §11 (a): never said


def pst(text):
    """'Nov 30 3:05 PM' -> seconds, read in PST."""
    return datetime.strptime("2026 " + text, "%Y %b %d %I:%M %p").replace(tzinfo=TZ).timestamp()


def iso_pst(t):
    return datetime.fromtimestamp(t, TZ).isoformat()


class Fleet:
    """An invented fleet file and the RefData over it (the tracked tables; no price file)."""

    def __init__(self, test, fleet=FLEET):
        d = tempfile.mkdtemp(prefix="scdash-ac2b-")
        test.addCleanup(shutil.rmtree, d, True)
        path = "%s/fleet.json" % d
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"fleet": {c: {"name": n, "job": None} for c, n in fleet.items()}}, fh)
        self.ref = RefData(prices="%s/prices.json" % d, fleet=path)


class Play(TT.Play):
    """An invented session over the invented names and fleet."""

    def __init__(self, ref):
        self.st = State(NAMES, ref)
        self.t = TT.VR.T0
        self.off = itertools.count(1)
        self.ev(E.SessionStart, name="Build(1) 30 Nov 26 (08 00 00)", build="1", local=None)
        self.ev(E.Login, handle="Pilot_Example")
        self.enter()

    def ship(self, vid, cls, event, t, at=None, own=True):
        """A vehicle record as the state keeps it (`State._vehicle`), with FW4's `own` and `last`."""
        v = self.st._vehicle(vid, cls)
        v["own"], v["last"] = own, {"event": event, "t": t, "at": at}
        return self


def led_row(cls, event, t, place=None, ship=None):
    """A row of the ledger hint's `ships` (`ledger._ships`): `t` an ISO time."""
    return {"ship": ship, "class": cls, "event": event, "place": place,
            "t": iso_pst(t) if isinstance(t, float) else t, "state": "seen"}


def ctx(st, ships=None, ledger=None, live=False):
    led = {"carried": None, "history": None, "bought": None, "ships": ships} if ships is not None else ledger
    return TT.ctx_of(st, live=live, ledger=led, now=NOW)


def texts_of(block):
    return list(TT.texts(block))


class Case(unittest.TestCase):
    def fleet(self, st, ships=None, ledger=None):
        """Idle's `fleet`, checked on the way against the rule that holds for every state here."""
        block = views.idle_view(ctx(st, ships, ledger))["fleet"]
        for text in texts_of(block):
            self.assertLessEqual(len(text), views.MAX_LINE, text)
            for word in BANNED:
                self.assertNotIn(word, text.lower(), "never said (§7.12): %r" % text)
        return block


# ---------------------------------------------------------------------------- UP-R42, the fleet

class FleetRowsTest(Case):
    """UP-R42: own ships of the fleet from the state and the ledger, one row each, the newest first."""

    def test_the_briefs_example(self):
        p = Play(Fleet(self).ref).ship("101", "DRAK_Golem_OX", "seat_left", pst("Nov 30 3:05 PM"), "XX_EXAMPLE_STATION")
        ships = [led_row("ORIG_m80", "ship_retrieved", pst("Nov 29 6:40 PM"), "Example City"),
                 led_row("ANVL_C8R_Pisces", "vehicle_destroyed", pst("Nov 28 9:12 PM"))]
        self.assertEqual(self.fleet(p.st, ships), {"rows": [
            {"ship": "Drake Golem OX", "text": "Seat left at Example Station, Nov 30, 3:05 PM", "state": "seen"},
            {"ship": "Origin M80", "text": "Retrieved at Example City, Nov 29, 6:40 PM", "state": "retrieved"},
            {"ship": "Anvil C8R Pisces Rescue", "text": "Destroyed, Nov 28, 9:12 PM", "state": "destroyed"}],
            "more": 0})

    def test_three_in_the_state_and_two_in_the_ledger_give_five_newest_first(self):
        p = Play(Fleet(self).ref)
        p.ship("101", "DRAK_Golem_OX", "seat_left", pst("Nov 30 3:05 PM"), "XX_EXAMPLE_STATION")
        p.ship("102", "ANVL_Liberator", "quantum_target", pst("Nov 28 10:00 AM"), "XX_EXAMPLE_CITY")
        p.ship("103", "DRAK_Golem", "stowed", pst("Dec 1 9:30 AM"), "XX_EXAMPLE_STATION")
        ships = [led_row("ORIG_m80", "ship_retrieved", pst("Nov 29 6:40 PM"), "Example City"),
                 led_row("ANVL_C8R_Pisces", "vehicle_destroyed", pst("Nov 27 9:12 PM"))]
        b = self.fleet(p.st, ships)
        self.assertEqual([(r["ship"], r["text"], r["state"]) for r in b["rows"]], [
            ("Drake Golem", "Stored at Example Station, Dec 1, 9:30 AM", "seen"),
            ("Drake Golem OX", "Seat left at Example Station, Nov 30, 3:05 PM", "seen"),
            ("Origin M80", "Retrieved at Example City, Nov 29, 6:40 PM", "retrieved"),
            ("Anvil Liberator", "Quantum route set at Example City, Nov 28, 10:00 AM", "seen"),
            ("Anvil C8R Pisces Rescue", "Destroyed, Nov 27, 9:12 PM", "destroyed")])
        self.assertEqual(b["more"], 0)

    def test_a_time_on_the_day_of_now_is_the_clock_alone(self):
        p = Play(Fleet(self).ref).ship("101", "ORIG_m80", "seat_left", pst("Dec 2 8:15 AM"))
        self.assertEqual(self.fleet(p.st)["rows"][0]["text"], "Seat left, 8:15 AM")

    def test_no_ship_gives_null(self):
        p = Play(Fleet(self).ref)
        self.assertIsNone(self.fleet(p.st))
        self.assertIsNone(self.fleet(p.st, []))


# ---------------------------------------------------------------------------- ruling U124

class OneRowAClassTest(Case):
    """U124: one row a class, by the newest of the state's and the ledger's; the state's on a tie."""

    def test_the_newer_of_the_state_and_the_ledger(self):
        ref = Fleet(self).ref
        p = Play(ref).ship("101", "DRAK_Golem_OX", "seat_left", pst("Nov 30 3:05 PM"), "XX_EXAMPLE_STATION")
        newer = [led_row("DRAK_Golem_OX", "ship_retrieved", pst("Nov 30 4:00 PM"), "Example City")]
        older = [led_row("DRAK_Golem_OX", "ship_retrieved", pst("Nov 29 4:00 PM"), "Example City")]
        self.assertEqual(self.fleet(p.st, newer)["rows"],
                         [{"ship": "Drake Golem OX", "text": "Retrieved at Example City, Nov 30, 4:00 PM", "state": "retrieved"}])
        self.assertEqual(self.fleet(p.st, older)["rows"],
                         [{"ship": "Drake Golem OX", "text": "Seat left at Example Station, Nov 30, 3:05 PM", "state": "seen"}])

    def test_equal_times_give_the_states(self):
        t = pst("Nov 30 3:05 PM")
        p = Play(Fleet(self).ref).ship("101", "DRAK_Golem_OX", "seat_left", t, "XX_EXAMPLE_STATION")
        ships = [led_row("DRAK_Golem_OX", "vehicle_destroyed", t, "Example City")]
        self.assertEqual(self.fleet(p.st, ships)["rows"],
                         [{"ship": "Drake Golem OX", "text": "Seat left at Example Station, Nov 30, 3:05 PM", "state": "seen"}])

    def test_two_vehicle_ids_or_two_spellings_of_one_class_give_one_row(self):
        p = Play(Fleet(self).ref)
        p.ship("101", "DRAK_Golem_OX", "seat_left", pst("Nov 30 3:05 PM"))
        p.ship("102", "DRAK_Golem_OX", "stowed", pst("Nov 30 5:05 PM"))
        ships = [led_row("drak_golem_ox", "ship_retrieved", pst("Nov 30 4:05 PM")),
                 led_row("DRAK_GOLEM_OX", "seat_left", pst("Nov 29 4:05 PM"))]
        self.assertEqual(self.fleet(p.st, ships)["rows"],
                         [{"ship": "Drake Golem OX", "text": "Stored, Nov 30, 5:05 PM", "state": "seen"}])


class OnlyTheFleetTest(Case):
    """U124: only a class the fleet table holds; only the user's own ships."""

    def test_a_class_the_fleet_lacks_has_no_row(self):
        ref = Fleet(self).ref
        self.assertIs(ref.ship(NOT_FLEET)["fleet"], False, "the class is in the ships table, not the fleet")
        p = Play(ref).ship("101", NOT_FLEET, "seat_left", pst("Nov 30 3:05 PM"))
        p.ship("102", "ORIG_m80", "seat_left", pst("Nov 30 1:05 PM"))
        ships = [led_row(NOT_FLEET, "ship_retrieved", pst("Dec 1 3:05 PM")),
                 led_row("XX_No_Such_Class", "ship_retrieved", pst("Dec 1 3:05 PM"))]
        self.assertEqual([r["ship"] for r in self.fleet(p.st, ships)["rows"]], ["Origin M80"])

    def test_a_ship_not_own_has_no_row(self):
        p = Play(Fleet(self).ref).ship("101", "ORIG_m80", "seat_left", pst("Nov 30 3:05 PM"), own=False)
        self.assertIsNone(self.fleet(p.st))

    def test_an_empty_fleet_file_gives_null(self):
        p = Play(Fleet(self, fleet={}).ref).ship("101", "ORIG_m80", "seat_left", pst("Nov 30 3:05 PM"))
        self.assertIsNone(self.fleet(p.st, [led_row("DRAK_Golem_OX", "seat_left", pst("Nov 30 3:05 PM"))]))


class StatesAndWordsTest(Case):
    """§7.12's three states, and the event in words."""

    WANT = {"seat_left": ("Seat left", "seen"), "ship_retrieved": ("Retrieved", "retrieved"),
            "vehicle_destroyed": ("Destroyed", "destroyed"), "stowed": ("Stored", "seen"),
            "quantum_target": ("Quantum route set", "seen"), "something_new": ("Seen", "seen")}

    def test_each_event_its_words_and_state(self):
        classes = list(FLEET)
        for i, (event, (words, state)) in enumerate(sorted(self.WANT.items())):
            with self.subTest(event=event):
                p = Play(Fleet(self).ref).ship("10%d" % i, classes[i], event, pst("Nov 30 3:05 PM"), "XX_EXAMPLE_CITY")
                self.assertEqual(self.fleet(p.st)["rows"], [{"ship": FLEET[classes[i]], "state": state,
                                                             "text": "%s at Example City, Nov 30, 3:05 PM" % words}])
                bare = self.fleet(Play(Fleet(self).ref).st, [led_row(classes[i], event, pst("Nov 30 3:05 PM"))])
                self.assertEqual(bare["rows"][0]["text"], "%s, Nov 30, 3:05 PM" % words, "no place: no \"at\"")
                self.assertNotIn(" at ", bare["rows"][0]["text"])

    def test_every_vehicle_event_of_the_state_has_its_words(self):
        self.assertEqual(set(views.FLEET_WORDS), VEHICLE_KINDS)


class BoundsTest(Case):
    """§7.22: at most 6 rows; a long place is cut and the time still ends the text."""

    def test_eight_ships_give_six_rows_and_two_more(self):
        p = Play(Fleet(self).ref)
        for i, cls in enumerate(FLEET):
            p.ship("1%02d" % i, cls, "seat_left", pst("Nov 30 3:05 PM") - 60 * i)
        b = self.fleet(p.st)
        self.assertEqual(views.MAX_FLEET, 6)
        self.assertEqual([r["ship"] for r in b["rows"]], [FLEET[c] for c in list(FLEET)[:6]])
        self.assertEqual(b["more"], 2)

    def test_a_long_place_is_cut_and_the_time_shows(self):
        p = Play(Fleet(self).ref).ship("101", "ORIG_m80", "seat_left", pst("Nov 30 3:05 PM"), "XX_LONG_PLACE")
        long_name = "Long Place " + "x" * 189
        self.assertEqual(len(long_name), 200)
        ships = [led_row("DRAK_Golem_OX", "ship_retrieved", pst("Nov 29 3:05 PM"), long_name, ship="y" * 200)]
        rows = self.fleet(p.st, ships)["rows"]
        for r, when in zip(rows, ("Nov 30, 3:05 PM", "Nov 29, 3:05 PM")):
            self.assertTrue(r["text"].endswith(", " + when), r["text"])
            self.assertIn(long_name[:views.MAX_NAME_TEXT - 1] + "…", r["text"])
            self.assertLessEqual(len(r["text"]), views.MAX_LINE)
            self.assertLessEqual(len(r["ship"]), views.MAX_NAME_TEXT)


class EditedHintTest(Case):
    """The ledger hint is data anyone could have edited (`ledger.py`): nothing in it raises, and the good
    rows stand."""

    def test_odd_hints(self):
        ref = Fleet(self).ref
        p = Play(ref).ship("101", "ORIG_m80", "seat_left", pst("Nov 30 3:05 PM"))
        good = led_row("DRAK_Golem_OX", "ship_retrieved", pst("Nov 29 3:05 PM"), "Example City")
        state_row = {"ship": "Origin M80", "text": "Seat left, Nov 30, 3:05 PM", "state": "seen"}
        good_row = {"ship": "Drake Golem OX", "text": "Retrieved at Example City, Nov 29, 3:05 PM", "state": "retrieved"}
        for ledger in (None, "x", 7, [], {"ships": {"a": good}}, {"ships": None}, {}):
            with self.subTest(ledger=ledger):
                self.assertEqual(self.fleet(p.st, ledger=ledger)["rows"], [state_row])
        odd = [7, None, "x", [good], led_row("DRAK_Golem", "seat_left", "not a time"),
               led_row("DRAK_Golem", "seat_left", "2026-11-31T25:00:00-08:00"), led_row(12, "seat_left", pst("Dec 1 3:05 PM")),
               led_row(["DRAK_Golem"], "seat_left", pst("Dec 1 3:05 PM")), dict(good, t=None),
               led_row("ANVL_Liberator", {"x": 1}, pst("Nov 28 3:05 PM"), place=["Example City"]), good]
        self.assertEqual(self.fleet(p.st, odd)["rows"], [
            state_row, good_row, {"ship": "Anvil Liberator", "text": "Seen, Nov 28, 3:05 PM", "state": "seen"}])


class IdleOnlyTest(Case):
    """§11 (a), UP-R42: the block is in Idle's model and in no other view's."""

    def test_only_idle_has_fleet(self):
        p = Play(Fleet(self).ref).ship("101", "ORIG_m80", "seat_left", pst("Nov 30 3:05 PM"))
        ships = [led_row("DRAK_Golem_OX", "ship_retrieved", pst("Nov 29 3:05 PM"))]
        for live in (False, True):
            c = ctx(p.st, ships, live=live)
            for v in views.MODELS:
                with self.subTest(view=v, live=live):
                    m = views.model(c, v, {"name": v})
                    self.assertEqual("fleet" in m, v == "idle")
            self.assertEqual(len(views.idle_view(c)["fleet"]["rows"]), 2)


class EachPartFailsAloneTest(Case):
    """A fault costs its own part only (`views._guard`)."""

    def test_a_ledger_whose_read_raises_costs_the_fleet_only(self):
        class Broken(dict):
            def get(self, *a):
                raise RuntimeError("x")

        p = Play(Fleet(self).ref).ship("101", "ORIG_m80", "seat_left", pst("Nov 30 3:05 PM"))
        broken = views.idle_view(ctx(p.st, ledger=Broken()))
        plain = views.idle_view(ctx(p.st, ledger=None))
        self.assertIsNone(broken["fleet"])
        self.assertIsNotNone(plain["fleet"])
        self.assertEqual(dict(broken, fleet=None), dict(plain, fleet=None))

    def test_a_fault_in_the_injury_words_costs_nows_line_only(self):
        p = Play(Fleet(self).ref).ev(E.Injury, severity="Severe", part="Left Arm", tier=2)
        plain = views.now_view(ctx(p.st, live=True))
        with mock.patch.object(views, "injury_words", side_effect=RuntimeError("x")):
            broken = views.now_view(ctx(p.st, live=True))
        self.assertEqual(plain["health"], "Severe injury: left arm, tier 2")
        self.assertEqual(broken, dict(plain, health=None))


# ---------------------------------------------------------------------------- UP-R42, health (§7.13)

# Combat's `health` for five states, printed from `main` at 02c4271 (before this stage), on an export
# made with `git checkout-index -a`: the shared helper must keep every word.
COMBAT_ON_MAIN = {"one": "Severe injury: left arm, tier 2", "two": "Moderate injury: torso, tier 1",
                  "downed": "Downed", "dead": "Dead", "none": None}


class HealthTest(Case):
    """§7.13: Now carries Combat's injury line while an injury stands, and nothing otherwise."""

    def models(self, st):
        c = ctx(st, live=True)
        return views.now_view(c), views.combat_view(c)

    def states(self):
        ref = Fleet(self).ref
        one = Play(ref).ev(E.Injury, severity="Severe", part="Left Arm", tier=2)
        two = Play(ref).ev(E.Injury, severity="Severe", part="Left Arm", tier=2).ev(
            E.Injury, severity="Moderate", part="Torso", tier=1)
        downed = Play(ref).ev(E.Incapacitated)
        dead = Play(ref)
        dead.st.health.update(status="dead", t=dead.t)
        return {"one": one, "two": two, "downed": downed, "dead": dead, "none": Play(ref)}

    def test_combats_words_are_mains(self):
        for k, p in self.states().items():
            with self.subTest(state=k):
                self.assertEqual(self.models(p.st)[1]["health"], COMBAT_ON_MAIN[k])

    def test_now_says_the_newest_injury_as_combat_does(self):
        s = self.states()
        for k, want in (("one", "Severe injury: left arm, tier 2"), ("two", "Moderate injury: torso, tier 1")):
            now, combat = self.models(s[k].st)
            self.assertEqual(now["health"], want)
            self.assertEqual(now["health"], combat["health"])

    def test_no_injury_is_null_on_now_downed_and_dead_included(self):
        for k in ("none", "downed", "dead"):
            with self.subTest(state=k):
                self.assertIsNone(self.models(self.states()[k].st)[0]["health"])

    def test_downed_with_an_injury_says_the_injury_on_both(self):
        p = Play(Fleet(self).ref).ev(E.Incapacitated).ev(E.Injury, severity="Critical", part="Head", tier=3)
        now, combat = self.models(p.st)
        self.assertEqual(now["health"], "Critical injury: head, tier 3")
        self.assertEqual(combat["health"], now["health"])

    def test_the_med_bed_and_a_respawn_end_it(self):
        bed = Play(Fleet(self).ref).ev(E.Injury, severity="Severe", part="Left Arm", tier=2).ev(E.MedicalBed)
        self.assertIsNone(self.models(bed.st)[0]["health"])
        again = Play(Fleet(self).ref).ev(E.Injury, severity="Severe", part="Left Arm", tier=2)
        self.assertIsNotNone(self.models(again.st)[0]["health"])
        again.ev(E.Spawned)                          # in the world already: a respawn
        self.assertIsNone(self.models(again.st)[0]["health"])

    def test_the_longest_injury_line_is_under_max_line(self):
        p = Play(Fleet(self).ref).ev(E.Injury, severity="Critical", part="P" * 100, tier=9)
        self.assertLessEqual(len(self.models(p.st)[0]["health"]), views.MAX_LINE)

    def test_health_is_on_now_and_combat_only(self):
        p = Play(Fleet(self).ref).ev(E.Injury, severity="Severe", part="Left Arm", tier=2)
        c = ctx(p.st, live=True)
        self.assertEqual({v for v in views.MODELS if "health" in views.model(c, v, {"name": v})}, {"now", "combat"})


if __name__ == "__main__":
    unittest.main()
