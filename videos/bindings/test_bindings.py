#!/usr/bin/env python3
"""What video 4 says about the buttons, held against MOZA.xml; nothing is filmed or spoken: python videos/bindings/test_bindings.py

`python videos/bindings/test_bindings.py table` prints each button, what the picture says and the action in MOZA.xml.
"""
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "kit")]

import cut  # noqa: E402
import story  # noqa: E402

TOLD = story.load("bindings")
STEPS = [step for step in TOLD["steps"] if "draw" in step]
cut.drawn("bindings", STEPS[0], 1, 1)
DRAWN = cut.DRAWN["bindings"]
ONLY_DRAWN = {"printer", "file", "profiles", "cockpit", "back"}


def bound():
    """{"actionmap/action": the joystick input} of MOZA.xml."""
    found = {}
    for group in ET.parse(story.REPO / "MOZA.xml").getroot().iter("actionmap"):
        for action in group.iter("action"):
            for one in action.iter("rebind"):
                if one.get("input", "").startswith("js"):
                    found["%s/%s" % (group.get("name"), action.get("name"))] = one.get("input")
    return found


def said():
    """(where, the card, its row) of every button the video names."""
    for name, (card, _, rows) in DRAWN.CARDS.items():
        for row in rows:
            yield name, card, row
    for job in DRAWN.JOBS:
        for mode in ("flying", "mining", "salvage"):
            yield "%s, %s" % (job.name, mode), "stick", getattr(job, mode)


def inputs(card, row):
    device = DRAWN.FILES[card][1]
    return ["%s_button%d" % (device, n) for n in row.buttons] or [DRAWN.AXIS[action] for action in row.actions]


class Buttons(unittest.TestCase):
    def test_each_does_in_the_profile_what_the_video_says(self):
        real, count = bound(), 0
        for where, card, row in said():
            with self.subTest(where, text=row.text):
                self.assertEqual([real.get(action) for action in row.actions], inputs(card, row))
                count += len(row.actions)
        self.assertGreater(count, 40)

    def test_a_mode_shows_the_jobs_of_that_mode(self):
        for job in DRAWN.JOBS:
            self.assertEqual({"spaceship_mining"}, {a.split("/")[0] for a in job.mining.actions})
            self.assertEqual({"spaceship_salvage"}, {a.split("/")[0] for a in job.salvage.actions})
            self.assertTrue(all(a.startswith(("spaceship_weapons/", "spaceship_targeting")) for a in job.flying.actions))

    def test_the_light_is_on_the_number(self):
        """Where a button is said to be, the card has a dark disc with the number in white."""
        for card in DRAWN.FILES:
            paper = DRAWN.sheet(card).convert("L")
            for n, (x, y) in DRAWN.places(card).items():
                x, y = round(x) + DRAWN.PAD, round(y) + DRAWN.PAD
                edge = [paper.getpixel((x + dx, y + dy)) for dx, dy in ((-15, 0), (15, 0), (0, -15), (0, 15))]
                self.assertLess(sorted(edge)[1], 90, "%s, button %d: %s" % (card, n, edge))
        self.assertTrue({1, 29, 49, 56} <= set(DRAWN.places("stick")) and {5, 10, 21, 30} <= set(DRAWN.places("throttle")))


class Pictures(unittest.TestCase):
    def test_every_step_can_be_drawn_and_its_words_name_what_appears(self):
        """A `word` that is not in the step's words stops the drawing."""
        for step in STEPS:
            with self.subTest(step["id"]):
                paint = cut.drawn("bindings", step, 8.0, 8.4)
                for t in (0, 4.0, 8.4):
                    self.assertEqual((cut.WIDE, cut.PICTURE), paint(t).size)

    def test_what_is_only_drawn_says_so(self):
        self.assertEqual([], [s["id"] for s in STEPS if s["draw"] in ONLY_DRAWN and not s["note"].startswith("Drawing")])

    def test_a_step_that_cannot_be_drawn_is_named(self):
        from unittest import mock
        text = 'film = "page"\n[[scene]]\nid = "a"\ncaption = "A"\n[[scene.step]]\ndraw = "nothing"\n'
        with mock.patch.object(Path, "is_file", return_value=True), mock.patch.object(Path, "read_text", side_effect=[text, "", "def draw_gear("]):
            with self.assertRaisesRegex(story.Wrong, "scene a, step 1: drawn.py cannot draw 'nothing'"):
                story.load("x")


def table():
    real = bound()
    for where, card, row in said():
        for button, action in zip(inputs(card, row), row.actions):
            print("| %s | %s | %s | %s | %s |" % (button, where, row.text, action, "same" if real.get(action) == button else "WRONG"))


if __name__ == "__main__":
    table() if sys.argv[1:] == ["table"] else unittest.main()
