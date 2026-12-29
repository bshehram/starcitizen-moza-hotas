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


class PageFilms(unittest.TestCase):
    """Video 2's kind: the dashboard's own page. No browser and no service starts here."""

    def setUp(self):
        self.folder = Path(self.enterContext(__import__("tempfile").TemporaryDirectory()))
        self.enterContext(mock.patch.dict(sys.modules))

    def take(self, *marks):
        import json
        from PIL import Image
        for name, color in (("wide-1", "red"), ("tall-1", "blue")):
            (self.folder / name).mkdir()
            Image.new("RGB", (8, 4), color).save(self.folder / name / "1.jpg")
        first = [{"kind": "screen", "t": 0, "w": 8, "h": 4}, {"kind": "shot", "t": 0.1, "eyes": "wide-1", "file": "wide-1/1.jpg"},
                 {"kind": "shot", "t": 0.1, "eyes": "tall-1", "file": "tall-1/1.jpg"}]
        (self.folder / "marks.jsonl").write_text("\n".join(json.dumps(m) for m in first + list(marks)), encoding="utf-8")
        return cut.PageTake(self.folder)

    def test_a_step_ends_where_its_work_did_not_where_the_next_begins(self):
        take = self.take({"kind": "step", "t": 1, "id": "a.1"}, {"kind": "off", "t": 13}, {"kind": "step", "t": 60, "id": "b.1"}, {"kind": "off", "t": 64})
        self.assertEqual({"a.1": (1, 13), "b.1": (60, 64)}, take.steps)
        self.assertEqual([[1, 13, 6.0]], take.pieces({"id": "a.1", "fast": True}, 2))
        self.assertEqual([[60, 64, 1.0]], take.pieces({"id": "b.1"}, 2))

    def test_the_upright_desk_shows_the_upright_page(self):
        take = self.take()
        for view, red in (("desk-tall", False), ("desk-wide", True), ("window", True)):
            take.watch({"view": view})
            _, image = next(take.frames(0, 1, 1))
            self.assertEqual(red, image.getpixel((1, 1))[0] > 128, view)

    def test_a_hidden_pointer_is_not_drawn(self):
        take = self.take({"kind": "mouse", "t": 1, "x": 5, "y": 5}, {"kind": "mouse", "t": 3, "x": -1000, "y": -1000})
        self.assertEqual([(5, 5), None], [take.mouse(2), take.mouse(4)])

    def test_every_set_and_every_line_of_the_session_is_nobodys(self):
        import page
        acts, told = page.session("dashboard"), story.load("dashboard")
        self.assertEqual([], [s["id"] for s in told["steps"] if "do" in s and s["set"] not in acts.SETS])
        text = page.Film.written(page.Film, acts.past(900, acts.OX, *acts.ago(90, *acts.job(*acts.HAUL)))).decode()
        self.assertEqual({acts.ME}, set(re.findall(r"(?:Player ?\[|name |Handle\[)(\w+)", text)))
        self.assertTrue(all(len(n) == 12 and n.startswith("9000000") for n in re.findall(r"(?<![-\w])\d{10,}\b", text)))

    def test_every_picture_with_data_says_so(self):
        told = story.load("dashboard")
        bare = [s["id"] for s in told["steps"] if "do" in s and s["note"] != "Example data"]
        self.assertEqual(["needs.2"], bare)                  # its small line is where the switch is; the scene has said it


class Voices(unittest.TestCase):
    def test_the_voices_python_is_outside_the_mappings_folder(self):
        """It holds .xml files, and the game lists every .xml under that folder as a control profile."""
        self.assertFalse(voice.KOKORO.resolve().is_relative_to(story.REPO.resolve()))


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

    def test_the_camera_over_a_page_moves_softly_and_never_leaves_it(self):
        size = (4800, 2260)
        for a, b in (([0, 0, 4800, 2260], [100, 400, 2000, 941]), ([0, 200, 1500, 706], [3300, 1500, 1500, 706])):
            eye = cut.Glide(size)
            eye.look(a)
            way = [list(eye.look(b)) for _ in range(int(cut.SLOW * cut.FPS) + 1)]
            self.assertEqual(b, way[-1])
            self.assertEqual(b, eye.look(b))
            for x, y, w, h in way:
                self.assertTrue(x >= 0 and y >= 0 and x + w <= size[0] + 1 and y + h <= size[1] + 1, (x, y, w, h))
                self.assertAlmostEqual(size[0] / size[1], w / h, 1)
            steps = [max(abs(p - q) for p, q in zip(one, two)) for one, two in zip([a] + way, way)]
            self.assertLess(max(steps[0], steps[-2]), max(steps) / 4)
        self.assertEqual(a, cut.Glide(size).look(a))
        self.assertEqual(a, eye.look(a, jump=True))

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


class Links(unittest.TestCase):
    def test_every_page_has_the_tables_links_and_its_clip(self):
        found = re.compile(r"(?:youtube\.com/watch\?v=|youtu\.be/)([\w-]{11})")
        table = found.findall((HERE / "README.md").read_text(encoding="utf-8"))
        self.assertEqual(len(VIDEOS), len(set(table)))
        pages = [HERE.parent / p / "README.md" for p in (".", "dashboard", "guide", "ffb", "reference", "cards")]
        for page in pages + [HERE / name / "youtube.txt" for name in VIDEOS]:
            text = page.read_text(encoding="utf-8")
            with self.subTest(page=str(page)):
                self.assertTrue(found.findall(text))
                self.assertLessEqual(set(found.findall(text)), set(table))
                for clip in re.findall(r"videos/clips/(\w+\.gif)", text) if (HERE / "clips").is_dir() else ():   # not in the ZIP
                    self.assertTrue((HERE / "clips" / clip).is_file(), clip)


class Speaking(unittest.TestCase):
    def test_a_word_it_says_wrong_gets_its_sound(self):
        text = voice.ssml("MOZA & MOZAIC", "-4%", {"MOZA": "moe-zah"})
        self.assertEqual("Mohza & MOZAIC", voice.respelled("MOZA & MOZAIC", {"MOZA": "Mohza"}))
        self.assertIn("<sub alias='moe-zah'>MOZA</sub> &amp; MOZAIC", text)


if __name__ == "__main__":
    unittest.main()
