#!/usr/bin/env python3
"""The kit's own logic, with nothing filmed or spoken: python videos/test_videos.py"""
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "kit")]

import cut  # noqa: E402
import film  # noqa: E402
import make  # noqa: E402
import story  # noqa: E402
import voice  # noqa: E402

FILM = (HERE / "kit" / "film.ps1").read_text(encoding="ascii")
DRIVE = (film.SANDBOX / "drive.ps1").read_text(encoding="ascii")
VIDEOS = [p.parent.name for p in HERE.glob("*/storyboard.toml")]
POWERSHELL = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"


def a_take(steps, **marks):
    """A take without a film: its steps as {id: (from, to)} and its marks as {kind: [times]}."""
    take = cut.Take.__new__(cut.Take)
    take.steps, take.size = steps, film.SCREEN
    take.marks = {kind: [m if isinstance(m, dict) else {"t": m} for m in found] for kind, found in marks.items()}
    take.when = {kind: [m["t"] for m in found] for kind, found in take.marks.items()}
    take.white = []
    take.moves = sorted(t for found in take.when.values() for t in found)
    return take


class Storyboards(unittest.TestCase):
    def test_each_can_be_made(self):
        for name in VIDEOS:
            told = story.load(name)
            for step in told["steps"]:
                with self.subTest(name, step=step["id"]):
                    cut.bar(step["caption"], step["note"], ("Y", "Enter"))              # too long a caption stops it
            ids = [step["id"] for step in told["steps"]]
            self.assertEqual([], [part for part in told.get("clip", []) if part[0] not in ids])

    def test_a_wrong_step_is_named(self):
        text = '[[scene]]\nid = "a"\ncaption = "A"\n[[scene.step]]\ndo = "open-paje"\n'
        with mock.patch.object(Path, "is_file", return_value=True), mock.patch.object(Path, "read_text", side_effect=[text, FILM]):
            with self.assertRaisesRegex(story.Wrong, "scene a, step 1: film.ps1 cannot do 'open-paje'"):
                story.load("x")

    def test_the_questions_it_answers_are_the_installers(self):
        import json
        known = {q["id"] for q in json.loads((film.SANDBOX / "runs.json").read_text(encoding="utf-8"))["questions"]}
        asked = re.findall(r"Wait-Question '(\w+)'", FILM)
        for step in story.load("setup")["steps"]:
            if step.get("do") in ("read", "answer"):
                asked.append(step["with"] if isinstance(step["with"], str) else step["with"][0])
        self.assertGreater(len(asked), 6)
        self.assertEqual([], [one for one in asked if one not in known])


class Filming(unittest.TestCase):
    @unittest.skipUnless(POWERSHELL.is_file(), "no Windows PowerShell here")
    def test_it_refuses_to_run_outside_the_sandbox(self):
        done = subprocess.run([str(POWERSHELL), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "kit" / "film.ps1")],
                              capture_output=True, text=True)
        self.assertEqual((2, True), (done.returncode, "only inside Windows Sandbox" in done.stderr))

    def test_every_function_it_calls_is_there(self):
        own = set(re.findall(r"^function ([\w-]+)", FILM, re.M))
        lent = set(re.findall(r"^function ([\w-]+)", DRIVE, re.M))
        called = set(re.findall(r"(?<![\w.-])([A-Z][a-z]+-[A-Z]\w+)", re.sub(r"#.*", "", FILM)))
        cmdlets = {"Add-AppxPackage", "Add-Type", "ConvertFrom-Json", "ConvertTo-Json", "Expand-Archive",
                   "Get-Content", "Get-ChildItem", "Get-Process", "Join-Path",
                   "New-Object", "Remove-Item", "Select-Object", "Set-ItemProperty", "Split-Path", "Start-Process", "Start-Sleep", "Stop-Process", "Where-Object",
                   "ForEach-Object"}
        self.assertEqual(set(), called - own - lent - cmdlets)

    def test_the_games_folder_is_never_mapped(self):
        with mock.patch.object(film, "OUT", Path(self.enterContext(__import__("tempfile").TemporaryDirectory()))), \
                mock.patch.object(film.shutil, "which", return_value=sys.executable):
            told = story.load("setup")
            folder = film.prepare("setup", told, {step["id"]: 1.0 for step in told["steps"]}, "main")
            mapped = re.findall(r"<HostFolder>(.*?)</HostFolder>", (folder / "run.wsb").read_text(encoding="utf-8"))
            self.assertEqual([str(folder / "in"), str(folder / "out"), str(Path(sys.executable).resolve().parent)], mapped)
            self.assertFalse((folder / "in" / "live" / "Data.p4k").exists())
            self.assertIn("film.ps1", (folder / "run.wsb").read_text(encoding="utf-8"))


class Cutting(unittest.TestCase):
    def test_a_wait_without_movement_is_cut_and_the_rest_is_kept(self):
        take = a_take({"a.1": (0, 30)}, mouse=[1, 2, 28])
        pieces = take.pieces({"id": "a.1"}, 6)
        self.assertEqual([1.0], sorted({speed for _, _, speed in pieces}))
        self.assertAlmostEqual(6, sum(b - a for a, b, _ in pieces), 1)
        for moved in (1, 2, 28):
            self.assertTrue(any(a <= moved <= b for a, b, _ in pieces), moved)

    def test_a_fast_step_takes_as_long_as_its_words(self):
        (a, b, speed), = a_take({"a.1": (0, 300)}, mouse=[]).pieces({"id": "a.1", "fast": True}, 10)
        self.assertAlmostEqual(10, (b - a) / speed)

    def test_the_view_stays_on_the_screen_and_has_the_pictures_shape(self):
        front = {"t": 0, "title": "x", "rect": [1500, 700, 400, 200]}
        x, y, w, h = cut.view_box(a_take({}, front=[front]), {"view": "window"}, 1)
        self.assertAlmostEqual(cut.WIDE / cut.PICTURE, w / h, 2)
        self.assertTrue(x >= 0 and y >= 0 and x + w <= film.SCREEN[0] + 1 and y + h <= film.SCREEN[1] + 1)
        self.assertTrue(x <= 1500 and x + w >= 1900 and y <= 700 and y + h >= 900)

    def test_the_console_is_shown_down_to_the_line_it_writes_in(self):
        front = {"t": 0, "title": "Star Citizen on a MOZA rig: setup", "rect": [291, 20, 1339, 832]}
        take = a_take({}, front=[front], row=[{"t": 0, "row": 24}])
        x, y, w, h = cut.view_box(take, {"view": "console"}, 1)
        self.assertEqual((291, 1339), (x, w))
        self.assertTrue(y < 20 + 32 + 24 * cut.LETTER and y + h >= 20 + 32 + 25 * cut.LETTER, (y, h))
        self.assertEqual(20, cut.view_box(take, {"view": "console-top"}, 1)[1])
        self.assertEqual(film.CONSOLE["font"], cut.LETTER)

    def test_a_fast_step_ends_before_the_white_window(self):
        take = a_take({"a.1": (0, 300)}, mouse=[])
        take.white = [290]
        self.assertAlmostEqual(289.7, take.pieces({"id": "a.1", "fast": True}, 10)[0][1])

    def test_subtitles_hold_every_word_in_order(self):
        steps = [{"id": "a.1"}, {"id": "a.2"}]
        said = {"a.1": "One two three. Four five, six seven eight nine ten eleven twelve thirteen fourteen fifteen.", "a.2": ""}
        text = cut.subtitles({"steps": steps}, {"a.1": (0, 9), "a.2": (9, 12)}, {"a.1": 8.0, "a.2": 0}, said)
        words = [line for line in text.splitlines() if line and not line.isdigit() and "-->" not in line]
        self.assertEqual(said["a.1"], " ".join(words))
        self.assertIn("00:00:00,000 --> ", text)

    def test_the_minutes_said_are_the_takes(self):
        self.assertEqual(["about a minute", "about 5 minutes"], [cut.minutes_said(n) for n in (40, 292)])

    def test_youtube_gets_the_chapters_of_the_finished_video(self):
        told = {"title": "T", "page": "p", "scene": [
            {"chapter": "One", "step": [{"id": "a.1"}]}, {"step": [{"id": "b.1"}]}, {"chapter": "Two", "step": [{"id": "c.1"}]}]}
        text = make.youtube("setup", told, {"a.1": (0, 9), "b.1": (9, 71), "c.1": (71, 90)})
        self.assertIn("0:00 One\n1:11 Two", text)
        with self.assertRaisesRegex(story.Wrong, "Two"):
            make.youtube("setup", told, {"a.1": (0, 9), "b.1": (9, 71), "c.1": (71, 75)})


class Speaking(unittest.TestCase):
    def test_a_word_it_says_wrong_gets_its_sound(self):
        text = voice.ssml("MOZA & MOZAIC", "-4%", {"MOZA": "moe-zah"})
        self.assertEqual("Mohza & MOZAIC", voice.respelled("MOZA & MOZAIC", {"MOZA": "Mohza"}))
        self.assertIn("<sub alias='moe-zah'>MOZA</sub> &amp; MOZAIC", text)


if __name__ == "__main__":
    unittest.main()
