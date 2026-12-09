"""The closing state on the page's payload (plan T539 §5.8 part 4, K2-R4): `views.last_known`, the
payload's top-level `last` and the idle model's `last_known` (the idle model's `last` stays the hello's
"Last session ..." line: the lead's ruling, Dec 9).

The hint is `closing.glance`'s dict, as the service hands it in `hints["last"]`. Every figure is invented.

    python -m unittest discover -s dashboard/tests -p "test_views_last.py"
"""
import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_view_rules as VR
from scdash import board, closing, views
from scdash.state import State

TZ = timezone(timedelta(hours=-8), "PST")
NOW = datetime(2026, 12, 9, 21, 20, tzinfo=timezone.utc).timestamp()      # 1:20 PM in TZ
T = int(datetime(2026, 12, 9, 21, 11, tzinfo=timezone.utc).timestamp() * 1000)   # 1:11 PM
T_FUEL = T - 5 * 60_000                                                        # 1:06 PM
YESTERDAY = int(datetime(2026, 12, 9, 4, 3, tzinfo=timezone.utc).timestamp() * 1000)   # Dec 8, 8:03 PM


def hint(**over):
    g = {"when": T, "cut_short": False, "balance": {"v": 250000, "t": T}, "ship": {"v": "DRAK_Golem", "t": T},
         "fuel": {"v": 0.974, "t": T_FUEL}, "qt": None}
    g.update(over)
    return g


def build(last=None, game_running=False, hints=None):
    h = {"last": last} if hints is None else hints
    return board.build(State(VR.NAMES, VR.REF), now=NOW, game_running=game_running, tz=TZ, hints=h)


class TheObject(unittest.TestCase):
    def test_the_whole_object(self):
        p = build(hint())
        self.assertEqual(p["last"], {
            "when_ms": T, "when_text": "1:11 PM", "cut_short": False,
            "balance": {"text": "250,000", "as_of": "1:11 PM"},
            "ship": {"name": "Drake Golem", "as_of": "1:11 PM",
                     "fuel": {"text": "97%", "fill": 0.974, "tone": None, "as_of": "1:06 PM"}, "qt_fuel": None}})
        self.assertEqual(p["problems"], [])

    def test_the_idle_model_carries_the_same_object_as_last_known(self):
        p = build(hint(cut_short=True, qt={"v": 0.15, "t": T}))
        self.assertEqual(p["view"]["rule"], "no_game")
        self.assertEqual(p["model"]["view"], "idle")
        self.assertEqual(p["model"]["last_known"], p["last"])
        self.assertIsNotNone(p["last"])
        self.assertEqual(p["last"]["ship"]["qt_fuel"], {"text": "15%", "fill": 0.15, "tone": "warn", "as_of": "1:11 PM"})
        self.assertIs(p["last"]["cut_short"], True)

    def test_the_idle_models_last_stays_the_hello_line(self):
        p = build(hint())
        self.assertIn("last", p["model"])
        self.assertIsNone(p["model"]["last"])                     # no session in this state: no hello line
        self.assertNotEqual(p["model"]["last"], p["last"])

    def test_while_the_game_runs_the_payload_still_carries_it(self):
        p = build(hint(), game_running=True)
        self.assertNotEqual(p["model"]["view"], "idle")
        self.assertEqual(p["last"]["balance"]["text"], "250,000")

    def test_a_time_on_another_day_carries_its_date(self):
        p = build(hint(when=YESTERDAY, balance={"v": 5, "t": YESTERDAY}, ship=None, fuel=None))
        self.assertEqual((p["last"]["when_text"], p["last"]["balance"]["as_of"]), ("Dec 8, 8:03 PM", "Dec 8, 8:03 PM"))

    def test_from_a_real_fold(self):
        lines = [{"t": T - 9000, "m": 0, "k": "head"},
                 {"t": T - 8000, "m": 1000, "k": "tel", "r": {"balance_auec": 1234567, "vehicle_class": "DRAK_Golem",
                                                              "fuel_hydrogen_frac": 0.05}},
                 {"t": T, "m": 9000, "k": "svc", "what": "game gone"}]
        c = closing.fold(lines, name="run-2026-12-09T21-10-51-000Z.jsonl")
        p = build(closing.glance(c.items(), c.recording()))
        self.assertEqual(p["last"]["balance"], {"text": "1,234,567", "as_of": "1:11 PM"})
        self.assertEqual(p["last"]["ship"]["fuel"], {"text": "5%", "fill": 0.05, "tone": "bad", "as_of": "1:11 PM"})


class NullCases(unittest.TestCase):
    def test_no_hint_or_not_an_object(self):
        for h in (None, [], "x", 5, True):
            p = build(h)
            self.assertIsNone(p["last"], h)
            self.assertIsNone(p["model"]["last_known"], h)
        self.assertIsNone(build(hints=None)["last"])
        self.assertIsNone(board.build(State(VR.NAMES, VR.REF), now=NOW, game_running=False, tz=TZ)["last"])

    def test_neither_a_balance_nor_a_ship(self):
        for b in (None, {"v": -1, "t": T}, {"v": True, "t": T}, {"v": 10 ** 15 + 1, "t": T}, {"v": 1.5, "t": T},
                  {"v": "1", "t": T}, {"v": 5, "t": "T"}, {"v": 5, "t": 1000}, [5]):
            self.assertIsNone(build(hint(balance=b, ship=None, fuel=None))["last"], b)

    def test_balance_only_and_ship_only(self):
        p = build(hint(ship=None, fuel=None))
        self.assertIsNone(p["last"]["ship"])
        p = build(hint(balance=None))
        self.assertIsNone(p["last"]["balance"])
        self.assertEqual(p["last"]["ship"]["name"], "Drake Golem")
        self.assertEqual(build(hint(balance={"v": 0, "t": T}))["last"]["balance"]["text"], "0")

    def test_a_ship_without_fuel(self):
        for f in (None, {"v": 0, "t": T}, {"v": 1.2, "t": T}, {"v": True, "t": T}, {"v": 0.5, "t": None}, "x"):
            p = build(hint(fuel=f, qt=f))
            self.assertIsNone(p["last"]["ship"]["fuel"], f)
            self.assertIsNone(p["last"]["ship"]["qt_fuel"], f)
            self.assertEqual(p["last"]["ship"]["name"], "Drake Golem")

    def test_an_unknown_class_is_ship_and_never_shown(self):
        p = build(hint(ship={"v": "ZZZ_Unknown_Hull", "t": T}))
        self.assertEqual(p["last"]["ship"]["name"], "Ship")
        self.assertNotIn("ZZZ_Unknown_Hull", json.dumps(p))
        self.assertEqual(views.SEAT_SHIP_WORD, "Ship")
        self.assertIsNone(build(hint(ship={"v": 5, "t": T}, balance=None))["last"])

    def test_a_when_that_is_no_time_gives_none(self):
        for w in (None, "1", True, -1, 2 ** 60, 1.5e12):
            self.assertIsNone(build(hint(when=w))["last"], w)

    def test_the_payload_that_failed_has_last_null(self):
        with mock.patch.object(board, "_build", side_effect=RuntimeError("x")):
            p = build(hint())
        self.assertEqual(p["view"]["rule"], "error")
        self.assertIn("last", p)
        self.assertIsNone(p["last"])

    def test_a_fault_in_the_wording_costs_last_alone(self):
        with mock.patch.object(views, "last_known", side_effect=RuntimeError("x")):
            p = build(hint())
        self.assertIsNone(p["last"])
        self.assertIn("last: RuntimeError", " ".join(p["problems"]))
        self.assertEqual(p["model"]["view"], "idle")
        self.assertIsNone(p["model"]["last_known"])


if __name__ == "__main__":
    unittest.main()
