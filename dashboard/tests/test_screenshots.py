"""The screenshots in dashboard/screenshots/ against their manifest, shots.json (no browser, no log,
a few seconds; screenshots/AGENTS.md has the rules).

What is checked: the manifest parses and its ids and files are unique; every file it names is in the
folder and no other PNG is; each image's size (a crop: the page's width and a height no larger than
the page), its chunks (IHDR, PLTE, IDAT and IEND only: no text, time, color profile or EXIF chunk),
its budget and the folder's total; each entry's fields, and a caption that says "staged" wherever
something is; the screens plan reads whole as a plan; every image the two READMEs link is a manifest
file (no link at all passes); the tracked files of the folder hold no session name, no path under a
user's profile and no e-mail address; and the terminal stand-in's `screen` mode prints the staged
screen's bytes and nothing of its probe lines.

The test never imports capture.py: it reads what capture.py writes."""
import json
import os
import re
import struct
import subprocess
import sys
import threading
import time
import unittest

import scdash_testlib as lib
from scdash import plan as P

SHOTS = lib.DASHBOARD / "screenshots"
MANIFEST = SHOTS / "shots.json"
PLAN = SHOTS / "plan.screens.json"
SCREEN = SHOTS / "terminal-screen.txt"
FFB = SHOTS / "ffb.screens.json"
STANDIN = lib.TESTS / "terminal_standin.py"
README = lib.DASHBOARD.parent / "README.md"
GUIDE = lib.DASHBOARD / "README.md"
TRACKED = ("capture.py", "shots.json", "plan.screens.json", "ffb.screens.json", "terminal-screen.txt", "README.md", "AGENTS.md",
           "notes/capturing.md")

PNG_SIG = b"\x89PNG\r\n\x1a\n"
CHUNKS = (b"IHDR", b"PLTE", b"IDAT", b"IEND")
FIELDS = {"id", "file", "size", "source", "plan", "expect", "terminal", "telemetry", "settings", "staged", "steps",
          "crop", "budget_kb", "caption"}
STAGED = {"stream", "mode", "terminal-screen", "click", "type", "quick-timer", "stop", "sample-log", "ffb"}
WINDOWS = {"window", "window-top"}          # a window's own box: narrower than its page
CROPS = {"band", "alerts", "offline"} | WINDOWS
PAGE_KB, CROP_KB = 150, 60
SAMPLE_LOGS = lib.TESTS / "samples"
# A backup's name as the game writes it ("27 Nov 26 (17 20 01)"), a path under a user's profile, an
# e-mail address: none may be in a tracked file of the folder (a real session is named only on
# capture.py's command line).
SESSION_NAME = re.compile(r"\d\d [A-Z][a-z]{2} \d\d \(\d\d \d\d \d\d\)")
PROFILE_PATH = re.compile(r"\\Users\\|/Users/", re.I)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
LINK_GUIDE = re.compile(r"""(?<![\w/.-])screenshots/([^\s"')>\]]+)""")
LINK_ROOT = re.compile(r"""dashboard/screenshots/([^\s"')>\]]+)""")


def manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def chunks(data):
    """The chunk types of a PNG in order; ValueError when it is not one whole PNG."""
    if not data.startswith(PNG_SIG):
        raise ValueError("not a PNG")
    pos, out = len(PNG_SIG), []
    while pos < len(data):
        if pos + 12 > len(data):
            raise ValueError("a chunk runs past the end")
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        pos += 12 + n
        if pos > len(data):
            raise ValueError("a chunk runs past the end")
        out.append(kind)
        if kind == b"IEND":
            break
    if pos != len(data):
        raise ValueError("bytes after IEND")
    return out


def png_size(data):
    return struct.unpack(">II", data[16:24])


class TheManifest(unittest.TestCase):
    def setUp(self):
        self.m = manifest()
        self.shots = self.m["shots"]

    def test_ids_and_files_are_unique_and_named_after_the_id(self):
        ids = [s["id"] for s in self.shots]
        files = [s["file"] for s in self.shots]
        self.assertEqual(len(ids), len(set(ids)), "an id twice")
        self.assertEqual(len(files), len(set(files)), "a file twice")
        for s in self.shots:
            self.assertEqual(s["file"], s["id"] + ".png", s["id"])
            self.assertRegex(s["id"], r"^[a-z0-9]+(-[a-z0-9]+)*$")

    def test_every_entry_has_its_fields_and_says_what_is_staged(self):
        slots = set(self.m["slots"])
        for s in self.shots:
            with self.subTest(s["id"]):
                self.assertEqual(set(s), FIELDS)
                self.assertIn(s["expect"]["view"], P.VIEWS)
                self.assertLessEqual(set(s["expect"]), {"view", "rule"})
                self.assertTrue(set(s["staged"]) <= STAGED, s["staged"])
                src = s["source"]
                self.assertIn(src["kind"], ("session", "sample"))
                if src["kind"] == "session":
                    self.assertIn(src["slot"], slots)
                    self.assertNotIn("sample-log", s["staged"])
                else:
                    self.assertTrue((SAMPLE_LOGS / src["file"]).is_file(), src["file"])
                    self.assertIn("sample-log", s["staged"], "a sample log is staged")
                if s["staged"]:
                    self.assertIn("staged", s["caption"].lower(), "the caption says what is staged")
                if src["kind"] == "sample":
                    self.assertNotIn("real session", s["caption"].lower())
                if s["terminal"]:
                    self.assertIn("terminal-screen", s["staged"])
                if s["telemetry"]:
                    self.assertIn("stream", s["staged"], "the stream is always staged: a scene never reads the game's")
                self.assertEqual("ffb" in s["staged"], any(x["do"] == "ffb" for x in s["steps"]),
                                 "the force feedback is always staged: a scene never reads the real service's folder")
                self.assertTrue(s["crop"] is None or s["crop"] in CROPS, s["crop"])
                self.assertEqual(s["budget_kb"], CROP_KB if s["crop"] else PAGE_KB)
                self.assertIn(tuple(s["size"]), ((1080, 1920), (1920, 1080)))

    def test_the_screens_plan_reads_whole(self):
        raw = json.loads(PLAN.read_text(encoding="utf-8"))
        plan, skipped = P.normalize(raw)
        self.assertEqual(skipped, {}, "the screens plan lost something on the way")
        run_ids = [r["id"] for r in plan["runs"]]
        for s in self.shots:
            spec = s["plan"]
            if isinstance(spec, dict):
                self.assertEqual(spec["name"], "screens")
                self.assertIn(spec["current_run"], run_ids)
            else:
                self.assertIn(spec, (None, "screens"))
        self.assertRegex(raw["_cut"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")


    def test_the_screens_force_feedback_is_settings_the_service_takes_whole(self):
        sys.path.insert(0, str(lib.DASHBOARD.parent / "ffb"))
        self.addCleanup(sys.path.remove, str(lib.DASHBOARD.parent / "ffb"))
        from scffb import settings
        given = json.loads(FFB.read_text(encoding="utf-8"))["settings"]
        got = settings.from_obj(given)
        self.assertEqual(got.unknown, 0, "a key or an effect the service does not have")
        self.assertTrue(got.enabled)
        self.assertEqual({n: {"on": got.effect(n).on, "strength": got.effect(n).strength} for n in given["effects"]},
                         given["effects"])


class TheImages(unittest.TestCase):
    def setUp(self):
        self.m = manifest()
        self.shots = self.m["shots"]

    def test_every_file_is_there_and_no_other_png(self):
        named = {s["file"] for s in self.shots}
        there = {p.name for p in SHOTS.iterdir() if p.suffix.lower() == ".png"}
        self.assertEqual(sorted(named - there), [], "named in shots.json, not in the folder")
        self.assertEqual(sorted(there - named), [], "in the folder, not in shots.json")

    def test_each_image_has_its_size_chunks_and_budget(self):
        for s in self.shots:
            p = SHOTS / s["file"]
            if not p.is_file():
                continue                                  # the test above names it
            with self.subTest(s["id"]):
                data = p.read_bytes()
                kinds = chunks(data)
                self.assertEqual(kinds[0], b"IHDR")
                self.assertEqual(kinds[-1], b"IEND")
                self.assertIn(b"PLTE", kinds, "256 colors: a palette")
                self.assertEqual([k for k in kinds if k not in CHUNKS], [], "only IHDR, PLTE, IDAT and IEND")
                w, h = png_size(data)
                sw, sh = s["size"]
                if s["crop"] in WINDOWS:
                    self.assertTrue(1 <= w < sw and 1 <= h <= sh, "a window is inside its page: %dx%d" % (w, h))
                elif s["crop"]:
                    self.assertEqual(w, sw)
                    self.assertTrue(1 <= h <= sh, "a crop is no higher than its page: %d" % h)
                else:
                    self.assertEqual((w, h), (sw, sh))
                self.assertLessEqual(len(data), s["budget_kb"] * 1024, "over its budget")

    def test_the_folder_keeps_its_budget(self):
        total = sum(p.stat().st_size for p in SHOTS.iterdir() if p.suffix.lower() == ".png")
        self.assertLessEqual(total, self.m["folder_budget_kb"] * 1024)


class TheLinks(unittest.TestCase):
    def test_every_linked_image_is_a_manifest_file(self):
        files = {s["file"] for s in manifest()["shots"]}
        for doc, rx in ((GUIDE, LINK_GUIDE), (README, LINK_ROOT)):
            if not doc.is_file():
                continue
            text = doc.read_text(encoding="utf-8")
            for name in rx.findall(text):
                with self.subTest(doc=doc.name, link=name):
                    if name.lower().endswith(".png"):
                        self.assertIn(name, files)


class NothingPersonal(unittest.TestCase):
    def test_the_tracked_files_hold_no_session_name_profile_path_or_address(self):
        for name in TRACKED:
            p = SHOTS / name
            if not p.is_file():
                continue
            with self.subTest(name):
                text = p.read_text(encoding="utf-8")
                # bool(): a failure names the kind, never the value it found (as test_privacy does)
                self.assertFalse(bool(SESSION_NAME.search(text)), "a session's name (not shown)")
                self.assertFalse(bool(PROFILE_PATH.search(text)), "a path under a user's profile (not shown)")
                self.assertFalse(bool(EMAIL.search(text)), "an e-mail address (not shown)")

    def test_the_patterns_catch_what_they_are_for(self):
        self.assertTrue(SESSION_NAME.search("Game Build(13220821) 27 Nov 26 (17 20 01).log"))
        # spelled with a placeholder the repo's privacy scan helper knows is one (privscan2.py)
        self.assertTrue(PROFILE_PATH.search(r"C:\Users\<user>\AppData"))
        self.assertTrue(PROFILE_PATH.search("/Users/<user>/"))
        self.assertTrue(EMAIL.search("someone@example.org"))
        self.assertIsNone(EMAIL.search("<slot>=<session name or log path>@<ISO time>"))


@unittest.skipUnless(sys.platform == "win32", "the stand-in is a Windows console program")
class TheStandInsScreen(unittest.TestCase):
    def run_screen(self, env_value, seconds=15.0):
        """What `terminal_standin.py screen` prints with SCDASH_STANDIN_SCREEN = `env_value` (None:
        unset), read until it has been quiet for a second after its first bytes or `seconds` pass."""
        env = dict(os.environ)
        env.pop("SCDASH_STANDIN_SCREEN", None)
        if env_value is not None:
            env["SCDASH_STANDIN_SCREEN"] = str(env_value)
        kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        proc = subprocess.Popen([sys.executable, str(STANDIN), "screen"], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, **kw)
        got = bytearray()

        def read():
            while True:
                b = proc.stdout.read1(65536) if hasattr(proc.stdout, "read1") else proc.stdout.read(1)
                if not b:
                    return
                got.extend(b)
        t = threading.Thread(target=read, daemon=True)
        t.start()
        try:
            end = time.monotonic() + seconds
            last, quiet_since = -1, time.monotonic()
            while time.monotonic() < end:
                if len(got) != last:
                    last, quiet_since = len(got), time.monotonic()
                elif time.monotonic() - quiet_since >= (1.0 if got else 3.0):
                    break
                time.sleep(0.05)
            self.assertIsNone(proc.poll(), "the screen mode sleeps until it is ended")
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait(10)
            t.join(10)
            proc.stdout.close()
        return bytes(got)

    def test_it_prints_the_file_and_nothing_of_its_probe(self):
        raw = SCREEN.read_bytes()
        lines = raw.replace(b"\r\n", b"\n").split(b"\n")
        if lines[-1] == b"":
            lines.pop()
        want = b"".join(ln + b"\r\n" for ln in lines)
        got = self.run_screen(SCREEN)
        self.assertEqual(got, want)
        self.assertNotIn(b"{", got, "the probe line's JSON")
        for word in (b"READY", b"RED", b"argv"):
            self.assertNotIn(word, got)

    def test_without_a_file_it_prints_nothing(self):
        self.assertEqual(self.run_screen(None, seconds=4.0), b"")

    def test_the_staged_screen_holds_no_brace_and_no_path(self):
        text = SCREEN.read_text(encoding="utf-8")
        self.assertNotIn("{", text, "a brace would read as the probe line in the check above")
        self.assertNotRegex(text, r"[A-Za-z]:\\|/home/|\\Users\\")


if __name__ == "__main__":
    unittest.main()
