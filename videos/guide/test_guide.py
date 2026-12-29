#!/usr/bin/env python3
"""Video 3 says what the guide shows: the numbers it speaks are the ones in the game's tables, and Setup's drawn window has
the installer's own words. `python videos/guide/test_guide.py`; nothing is filmed or spoken. Without the game's tables
(they are never in git) the first test is skipped.
"""
import json
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "kit"), str(HERE)]

import session  # noqa: E402
from story import Wrong, load  # noqa: E402

POOL = "BP_MISSIONREWARD_CFP_Outpost_RegionAB"


class Words(unittest.TestCase):
    def setUp(self):
        self.said = " ".join(step.get("say", "") for step in load("guide")["steps"])

    def test_the_numbers_are_the_games(self):
        try:
            tables = session.game_tables()
        except Wrong as none:
            self.skipTest(str(none))
        table = json.loads((tables / "game" / "live" / "blueprints.json").read_text(encoding="utf-8"))
        pool = next(v for k, v in table["pools"].items() if k.lower() == POOL.lower())
        jobs = pool["awards"]
        self.assertEqual([len(pool["blueprints"]), len(jobs)], [6, 9])
        self.assertEqual(sum(1 for job in jobs if job["standing"]["min"]["value"] == 0), 2)
        self.assertEqual({job["giver"] for job in jobs}, {"Citizens for Prosperity"})
        rifle = next(v for k, v in table["blueprints"].items() if k.lower() == "bp_craft_ksar_rifle_energy_01")["tiers"][0]
        takes = {o["name"]: (o["amount"], o["unit"]) for slot in rifle["slots"] for o in slot["options"]}
        self.assertEqual((set(takes), takes["Beradom"][0], rifle["craft_s"]), ({"Riccite", "Beryl", "Beradom"}, 3, 180))
        for words in ("six blueprints", "There are nine", "Two of them start at zero", "three pieces of Beradom", "three minutes"):
            self.assertIn(words, self.said)

    def test_bloom_has_two_of_the_three(self):
        ores = json.loads((session.REPO / "dashboard" / "reference" / "ores.json").read_text(encoding="utf-8"))["ores"]
        there = {ore for ore in ("Riccite", "Beryl", "Beradom")
                 if any(f["spot"] == "bloom" and f["src"] == "game" for f in ores[ore if ore in ores else ore.lower()]["found"])}
        self.assertEqual(there, {"Riccite", "Beradom"})

    def test_setup_speaks_for_itself(self):
        says = "".join(session.setup_says())
        for words in ("3. Repair", "build SC Guide from your game", "Start? [Y/n] y", "[6/6]"):
            self.assertIn(words, says)
        self.assertIn("choose three: Repair", self.said)


if __name__ == "__main__":
    unittest.main()
