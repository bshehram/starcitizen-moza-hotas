#!/usr/bin/env python3
"""The Sandbox run's own logic, with nothing started: python tools/install_fixture/sandbox/test_sandbox.py

`drive.ps1` runs here in its dry mode, under Windows PowerShell 5.1, against the stand-ins of `fakes.ps1`. What the
installer's window "shows" is taken from the installer's own golden transcripts and from bootstrap.ps1, so a changed
question fails here before it leaves a run standing still in the Sandbox.
"""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1]
sys.path[:0] = [str(HERE), str(TOOLS)]

import expect  # noqa: E402
import known  # noqa: E402
import start  # noqa: E402
from scinstall import screens  # noqa: E402

TRANSCRIPTS = HERE.parent / "transcripts"
RUNS = json.loads((HERE / "runs.json").read_text(encoding="utf-8"))
BOOTSTRAP = (TOOLS / "scinstall" / "bootstrap.ps1").read_text(encoding="ascii")
POWERSHELL = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
# A line of a transcript that ends with a question, and what was typed.
ASKS = re.compile(r"^(.*(?:\[(?:Y/n|y/N|K/d|[YN1]|[1-4](?: [1-4])*)\]|\[Q\]uit|\(S: [^)]+\)|"
                  r"every part needs the game\.|Press Enter to close\.)) ?(\S*)$")
PAUSE = "Press any key to continue . . . "


def chunks(text):
    """A transcript as what the window shows up to each question."""
    found, now = [], ""
    for line in text.split("\n"):
        if line.startswith("(exit code"):
            break
        asked = ASKS.match(line)
        if asked:
            found.append(now + asked.group(1) + " ")
            now = ""
        else:
            now += line + "\n"
    if now.strip():
        found.append(now)
    return found


def transcript(name):
    return chunks((TRANSCRIPTS / (name + ".txt")).read_text(encoding="utf-8"))


def bootstrap_text(start_of_it):
    """A sentence of bootstrap.ps1 in single or double quotes, as it is shown."""
    return re.search(r"""(["'])(%s.*?)\1\r?\n""" % re.escape(start_of_it), BOOTSTRAP).group(2)


def question(text):
    """What drive.ps1's Find-Question answers for a text, by the same rule."""
    best = (None, -1)
    for one in RUNS["questions"]:
        if re.search(r"(?:%s) *\Z" % one["ends"], text):
            for hit in re.finditer(one["says"].replace(" ", r"\s+"), text):
                best = max(best, (one["id"], hit.start()), key=lambda b: b[1])
    return best[0]


WELCOME = "Star Citizen on a MOZA rig: setup\n\n"
NO_WINGET = WELCOME + "This needs Python.\n" + bootstrap_text("Windows' installer tool (winget)") + "\n" + PAUSE
P1 = WELCOME + "Install Python 3.15 now, for your user only? About 150 MB, 2 minutes, no\nadministrator rights.\n[Y/n] "
OPEN_FILE = {"title": "Open File - Security Warning", "class": "#32770", "process": "explorer",
             "words": ["Text: The publisher could not be verified.", "Button: Run", "Button: Cancel"]}
SMARTSCREEN = {"title": "Windows protected your PC", "class": "Shell_Dialog", "process": "smartscreen",
               "words": ["Hyperlink: More info", "Button: Run anyway", "Button: Don't run"]}
STRANGE = {"title": "Something else", "class": "#32770", "process": "explorer", "words": ["Text: Hello"]}
UAC_ON = {"EnableLUA": 1, "ConsentPromptBehaviorAdmin": 5}
WINGET = {"match": r"winget\.exe --version", "code": 0, "output": "v1.30"}


@unittest.skipUnless(POWERSHELL.is_file(), "needs Windows PowerShell 5.1")
class DryRuns(unittest.TestCase):
    def drive(self, run, installers, **scene):
        """Runs drive.ps1 -Dry; gives (exit code, done.json, steps, calls)."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        made = start.prepare(run, Path(folder.name), "https://github.com/example/examples", "installer")
        self.out = made / "out"
        for name in ("drive.ps1", "fakes.ps1"):
            (made / "in" / name).write_bytes((HERE / name).read_bytes())
        runs = json.loads((made / "in" / "runs.json").read_text(encoding="utf-8"))
        runs["quiet_minutes"] = 2
        (made / "in" / "runs.json").write_text(json.dumps(runs), encoding="utf-8")
        scene = {"installers": installers, "edge": True, "wizard": True, "settings": UAC_ON, **scene}
        (made / "scene.json").write_text(json.dumps(scene), encoding="utf-8")
        ran = subprocess.run([str(POWERSHELL), "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                              str(made / "in" / "drive.ps1"), "-In", str(made / "in"), "-Out", str(self.out),
                              "-Dry", str(made / "scene.json")], capture_output=True, text=True, timeout=300,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.assertEqual("", ran.stderr)
        steps = [json.loads(line) for line in (self.out / "steps.jsonl").read_text(encoding="utf-8").splitlines()]
        calls = (self.out / "calls.txt").read_text(encoding="utf-8").splitlines()
        return ran.returncode, json.loads((self.out / "done.json").read_text(encoding="utf-8")), steps, calls

    def one(self, steps, name):
        found = [step for step in steps if step["name"] == name]
        self.assertEqual(1, len(found), (name, [s["name"] for s in steps]))
        return found[0]

    def held(self, done):
        self.assertEqual([], [c["what"] for c in done["checks"] if not c["ok"]], done["fault"])
        self.assertTrue(done["ok"], done["fault"])

    def test_run_a(self):
        code, done, steps, calls = self.drive("a", [{"windows": [OPEN_FILE], "chunks": [NO_WINGET], "exit": 2}])
        self.held(done)
        self.assertEqual(0, code)
        self.assertIn("press Run in Open File - Security Warning", calls)
        self.assertIn("press Extract in Extract Compressed (Zipped) Folders", calls)
        prompt = self.one(steps, "prompt-open-file")
        self.assertTrue((self.out / prompt["picture"]).is_file())
        self.assertIn("Button: Cancel", prompt["words"])
        self.assertEqual("2", self.one(steps, "a1")["exit"])
        self.assertIn("ZoneId=3", self.one(steps, "the ZIP")["note"])
        self.assertIn("2 files, 2 of them marked; Install.cmd marked: True; VERSION: abc", self.one(steps, "Extract All")["note"])
        self.assertIn("Windows' installer tool", (self.out / "a1.txt").read_text(encoding="utf-8"))
        self.assertFalse([c for c in calls if c.startswith("set ")])

    def test_run_a_fails_when_the_sentence_does_not_come(self):
        text = NO_WINGET.replace("is missing on this PC", "is somewhere")
        code, done, steps, _ = self.drive("a", [{"chunks": [text], "exit": 1}])
        self.assertEqual(1, code)
        self.assertFalse(done["ok"])
        self.assertEqual([False, True, True, False], [c["ok"] for c in done["checks"]])

    def test_run_b(self):
        first = [P1] + ["Python 3.15.3 is installed.\n" + transcript("no-moza-gear")[0]] + transcript("no-moza-gear")[1:]
        # The Guide's step fails, once tried again, and is left out, as with a game folder that has no Data.p4k.
        end = first.index(next(c for c in first if "Done." in c))
        work, rest = first[end].split("[8/11]")
        first[end:] = [work + "[8/11] Reading your game\nIt did not work.\n[R]etry, [S]kip this part, [Q]uit ",
                       "It did not work.\n[R]etry, [S]kip this part, [Q]uit ",
                       "Building it needs three free tools: Microsoft's C++ build tools\n[8/11]" + rest.replace(
                           "SC Guide         built: open it from the Start menu, SC MOZA", "SC Guide   left out: no"),
                       ]
        first[-1] = first[-1].replace("Press Enter to close. ", PAUSE)
        odd = transcript("no-moza-gear")
        code, done, steps, calls = self.drive("b", [
            {"windows": [SMARTSCREEN, STRANGE], "chunks": first, "exit": 1, "home": "C:/home"},
            {"chunks": transcript("again-remove"), "exit": 0},
            {"chunks": odd, "exit": 0, "home": "C:/odd"}], quiet=[WINGET])
        # The strange dialog stays: it is pictured, nothing in it is pressed, and the installer never opens.
        self.assertFalse(done["ok"])
        self.assertIn("b1 did not open", done["fault"])
        self.assertIn("press More info in Windows protected your PC", calls)
        self.assertIn("press Run anyway in Windows protected your PC", calls)
        self.assertFalse([c for c in calls if "Something else" in c])
        self.assertTrue((self.out / self.one(steps, "dialog")["picture"]).is_file())

        code, done, steps, calls = self.drive("b", [
            {"windows": [SMARTSCREEN], "chunks": first, "exit": 1, "home": "C:/home"},
            {"chunks": transcript("again-remove"), "exit": 0},
            {"chunks": odd, "exit": 0, "home": "C:/odd"}], quiet=[WINGET])
        self.held(done)
        typed = [c[5:] for c in calls if c.startswith("type ")]
        self.assertEqual(["y", "2 3", "y", "y", "y", "y", "r", "s", ""], typed[:9])
        self.assertEqual(["4", "y", "d", ""], typed[9:13])
        self.assertEqual(["2", "y", "n", "n", "y", ""], typed[13:])
        self.assertIn("set ConsentPromptBehaviorAdmin to 0", calls)
        self.assertIn("changed from 5 to 0", self.one(steps, "UAC, in this throwaway Windows only")["note"])
        self.assertIn("cmd Install.cmd -Home C:\\Zo\u00eb & Sam\\SC MOZA, TEMP C:\\Zo\u00eb & Sam\\Temp, CARGO_HOME C:\\Zo\u00eb & Sam\\cargo", calls)
        self.assertEqual(11, len([s for s in steps if s["name"] == "b3 step"]))
        self.assertTrue(all(isinstance(s["seconds"], int) for s in steps if s["name"].endswith(" step")))
        self.assertIn("run python.exe -X utf8 \"C:/home\\tools\\scsdk.py\" check", calls)

    def test_run_c(self):
        page = "".join('<a href="https://www.python.org/ftp/python/%s/python-%s-amd64.exe">' % (v, v)
                       for v in ("3.9.13", "3.15.3", "3.14.11")) + "https://www.python.org/ftp/python/3.16.0/python-3.16.0a3-amd64.exe"
        first = transcript("no-moza-gear")
        first.insert(1, screens.render("Q2.none") + " ")
        code, done, steps, calls = self.drive("c", [
            {"chunks": first, "exit": 0, "home": "C:/home"}, {"chunks": transcript("again-check"), "exit": 0},
            {"chunks": transcript("again-repair"), "exit": 0}, {"chunks": transcript("again-remove"), "exit": 0}],
            python_page=page)
        self.held(done)
        self.assertIn("unblock repo-branch.zip", calls)
        self.assertLess(calls.index("unblock repo-branch.zip"), calls.index("extract all"))
        self.assertIn("0 of them marked; Install.cmd marked: False", self.one(steps, "Extract All")["note"])
        self.assertIn("download https://www.python.org/ftp/python/3.15.3/python-3.15.3-amd64.exe", calls)
        typed = [c[5:] for c in calls if c.startswith("type ")]
        self.assertTrue(typed[1].endswith("TypedGame"), typed[1])
        self.assertEqual(["1", ""], typed[7:9])
        self.assertEqual(3, calls.count("explorer Setup.lnk"))
        self.assertTrue((self.out / "c4-listing.txt").is_file())

    def test_winget_comes_as_packages_and_a_run_without_it_stops(self):
        """GitHub's API refuses after about ten runs in an hour, so nothing here may ask it."""
        first = [P1]
        code, done, steps, calls = self.drive("b", [{"chunks": first, "exit": 0}], quiet=[
            {"match": r"msixbundle https://github\.com/.*/latest/download/", "code": 22, "output": "404"}])
        self.assertEqual((1, False), (code, done["ok"]))
        self.assertIn("ended with 22: 404", done["fault"])
        self.assertFalse([c for c in calls if "api.github.com" in c or "WinGet.Client" in c or c.startswith("explorer")])
        code, done, steps, calls = self.drive("b", [{"chunks": first, "exit": 0}], quiet=[WINGET])
        self.assertEqual("v1.30", self.one(steps, "winget, as packages")["note"])
        self.assertEqual(["curl.exe", "curl.exe", "tar.exe", "powershell.exe", "winget.exe"],
                         [c.split()[1] for c in calls if "winget" in c.lower() and c.startswith("run ")][1:6])          # the first one asks whether it is there

    def test_run_d(self):
        first = transcript("no-moza-gear")
        first[0] += "Microsoft's C++ build tools"
        quiet = [WINGET, {"match": "installationPath", "code": 0, "output": "C:\\BT\n"},
                 {"match": "vswhere", "code": 0, "output": ""}]
        first[0], first[-2] = first[0].replace("Microsoft's C++ build tools", ""), "Microsoft's C++ build tools\n" + first[-2]
        code, done, steps, calls = self.drive("d", [{"chunks": first, "exit": 0, "home": "C:/home"}], quiet=quiet)
        self.held(done)
        self.assertEqual("winget ended with 0x8A150006", self.one(steps, "a No to the UAC question")["note"])
        order = [i for i, c in enumerate(calls) if re.search(r"ask\.cmd|ConsentPrompt|BuildTools|modify --installPath \"C:\\BT\"|network", c)]
        self.assertEqual(["explorer ask.cmd", "set ConsentPromptBehaviorAdmin to 0"], [calls[i] for i in order[:2]])
        self.assertIn("modify", calls[order[3]])
        self.assertEqual(["network False", "network True"], [calls[i] for i in order[4:]])
        self.assertTrue(any("scsdk.py\" build --progress" in c for c in calls[order[4]:order[5]]))

    def test_no_edge_and_no_wizard(self):
        _, done, steps, calls = self.drive("a", [{"chunks": [NO_WINGET], "exit": 2}], edge=False, wizard=False)
        self.held(done)
        self.assertIn("download https://github.com/example/examples/archive/refs/heads/installer.zip", calls)
        self.assertIn("not Edge", self.one(steps, "the ZIP")["note"])
        self.assertIn("copy out of the zip", calls)
        self.assertIn("not Extract All", self.one(steps, "Extract All")["note"])

    def test_keys_that_do_not_arrive_are_typed_again(self):
        _, done, steps, calls = self.drive("a", [{"chunks": [NO_WINGET], "exit": 2}], deaf=2)
        self.held(done)
        self.assertEqual(["lost ", "lost ", "type "], [c for c in calls if c.startswith(("lost", "type"))])

    def test_a_question_nobody_planned_ends_the_run_and_is_pictured(self):
        code, done, steps, _ = self.drive("a", [{"chunks": ["What is your name? "], "exit": 0}])
        self.assertEqual(1, code)
        self.assertIn("a1 stood still", done["fault"])
        self.assertTrue((self.out / self.one(steps, "a1")["picture"]).is_file())
        self.assertIn("What is your name?", (self.out / "a1.txt").read_text(encoding="utf-8"))

    def test_it_refuses_outside_the_sandbox(self):
        """Without -Dry. -In has no run.json on purpose: were the refusal ever lost, the driver would stop at that
        missing file, before it does anything to this PC."""
        with tempfile.TemporaryDirectory() as folder:
            ran = subprocess.run([str(POWERSHELL), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                  str(HERE / "drive.ps1"), "-In", folder, "-Out", folder],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(2, ran.returncode)
            self.assertIn("only inside Windows Sandbox", ran.stderr)
            self.assertEqual([], os.listdir(folder))
        drive = (HERE / "drive.ps1").read_text(encoding="ascii")
        self.assertLess(drive.index("only inside Windows Sandbox"), drive.index("'run.json'"))
        self.assertLess(drive.index("'run.json'"), drive.index("What reaches outside: fakes.ps1"))


class TheTable(unittest.TestCase):
    """runs.json against the installer's own words."""

    def test_every_question_of_every_transcript_is_known(self):
        seen = set()
        for file in sorted(TRANSCRIPTS.glob("*.txt")):
            text = ""
            for chunk in chunks(file.read_text(encoding="utf-8")):
                text += chunk
                if chunk.endswith(" ") and chunk.strip():
                    found = question(text)
                    self.assertIsNotNone(found, (file.name, chunk[-200:]))
                    seen.add(found)
                    text += "x\n"
        self.assertLessEqual({"Q1", "Q3", "S9", "Q4", "Q5", "W3", "R1", "remove", "data", "failed", "newer", "close"}, seen)

    def test_the_questions_no_transcript_has(self):
        for text, wanted in ((P1, "P1"), (NO_WINGET, "pause"), (screens.render("Q2.none") + " ", "Q2.none"),
                             (screens.render("S6") + " ", "game-runs"), (screens.render("B4.wait") + " ", "game-runs"),
                             (screens.render("again.unfinished", date="Dec 28") + " ", "unfinished")):
            self.assertEqual(wanted, question(text), text[-80:])

    def test_an_answered_question_is_not_asked_again(self):
        self.assertIsNone(question(P1 + "y"))
        self.assertIsNone(question(P1 + "\n"))

    def test_the_answers_and_checks_name_what_exists(self):
        known = {one["id"] for one in RUNS["questions"]}
        words = " ".join(" ".join([BOOTSTRAP, *screens.TEXTS.values()]).split())
        for name, run in RUNS["runs"].items():
            for opening, answers in run["answers"].items():
                self.assertLessEqual(set(answers), known, (name, opening))
                self.assertRegex(opening, "^%s[1-9]$" % name)
        for sentence in ("is missing on this PC.", "python.org/downloads/windows", "is installed.", "left out: ",
                         "SC Dashboard     running: ", "What I found:", "Removed.", "Microsoft's C++ build tools"):
            self.assertIn(" ".join(sentence.split()), words)
        self.assertEqual("The bridge", screens.TEXTS["label.bridge"].strip())

    def test_the_fakes_stand_in_for_everything_outside(self):
        drive = (HERE / "drive.ps1").read_text(encoding="ascii")
        outside = drive[drive.index("# --- What reaches outside"):drive.index("if ($Dry) { . ")]
        names = set(re.findall(r"(?m)^function ([\w-]+)", outside))
        fakes = set(re.findall(r"(?m)^function ([\w-]+)", (HERE / "fakes.ps1").read_text(encoding="ascii")))
        self.assertEqual(set(), names - fakes)
        rest = drive.replace(outside, "")
        self.assertNotRegex(rest, r"Start-Process|Invoke-WebRequest|\[SandboxConsole\]|\[SandboxDesktop\]|Remove-Item|Set-ItemProperty")


class TheFiles(unittest.TestCase):
    def test_the_settings_file(self):
        with tempfile.TemporaryDirectory(prefix="Zo\u00eb & Sam ") as folder:
            made = start.prepare("a", Path(folder), "https://github.com/example/examples", "installer")
            root = ET.fromstring((made / "run.wsb").read_text(encoding="utf-8"))
            maps = [(m.find("HostFolder").text, m.find("ReadOnly").text) for m in root.iter("MappedFolder")]
            self.assertEqual([(str(made / "in"), "true"), (str(made / "out"), "false")], maps)
            self.assertEqual({"drive.ps1", "runs.json", "run.json", "live"}, {p.name for p in (made / "in").iterdir()})
            self.assertEqual([], list(Path(folder).rglob("*.xml")))
        template = (HERE / "installer.wsb").read_text(encoding="utf-8")
        self.assertNotRegex(template, r"[A-Z]:\\(?!Sandbox(In|Out)\b)")

    def test_no_profile_and_no_archive_in_the_game_folder(self):
        files = [p.relative_to(HERE.parent / "live").as_posix() for p in (HERE.parent / "live").rglob("*") if p.is_file()]
        self.assertEqual(["Game.log", "build_manifest.id", "user/client/0/invented.txt"], sorted(files))

    def test_the_output_stays_out_of_the_repo(self):
        with self.assertRaisesRegex(start.CannotRun, "outside the repo"):
            start.prepare("a", HERE / "x", "https://github.com/example/examples", "installer")
        self.assertFalse((HERE / "x").exists())

    def test_an_odd_address_or_branch_is_refused(self):
        for page, branch in (("https://example.com/a/b", "main"), ("https://github.com/example/examples", "a b&c")):
            with self.assertRaises(start.CannotRun):
                start.zip_of(page, branch)


class Starting(unittest.TestCase):
    """start.py with a world that starts nothing."""

    def setUp(self):
        self.asked, self.tasks, self.boxes = [], '"explorer.exe","1"', [""]

    def look(self, args):
        self.asked.append(args)
        if args[0] == "tasklist":
            return self.tasks
        return self.boxes.pop(0) if args[:2] == ["wsb", "list"] else ""

    def test_when_it_must_not_start(self):
        there = Path(sys.executable)
        self.tasks = '"StarCitizen.exe","7"'
        with self.assertRaisesRegex(start.CannotRun, "Star Citizen is running"):
            start.ready(self.look, there)
        self.tasks = '"WindowsSandboxServer.exe","7"'
        with self.assertRaisesRegex(start.CannotRun, "open already"):
            start.ready(self.look, there)
        self.tasks = ""
        with self.assertRaisesRegex(start.CannotRun, "not turned on"):
            start.ready(self.look, there / "missing")
        start.ready(self.look, there)

    def go(self, folder, step):
        mine = "11111111-2222-3333-4444-555555555555"
        self.boxes = ["99999999-2222-3333-4444-555555555555 Running", "99999999-2222-3333-4444-555555555555\n" + mine]
        launched, clock = [], [0.0]

        def sleep(seconds):
            clock[0] += seconds
            step(clock[0])

        why = start.run_it(folder, 25, self.look, launched.append, sleep, lambda: clock[0], Path("sandbox.exe"))
        self.assertEqual([["sandbox.exe", str(folder / "run.wsb")]], launched)
        self.assertEqual([["wsb", "stop", "--id", mine]], [a for a in self.asked if a[:2] == ["wsb", "stop"]])
        return why, clock[0]

    def test_it_waits_for_the_end_and_stops_only_its_own(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / "out").mkdir()
            why, _ = self.go(folder, lambda t: t >= 60 and (folder / "out" / "done.json").write_text("{}"))
            self.assertEqual("", why)

    def test_it_gives_up_in_time_and_when_the_game_starts(self):
        with tempfile.TemporaryDirectory() as name:
            why, took = self.go(Path(name), lambda t: None)
            self.assertIn("not done after 35 minutes", why)
            self.assertLess(took, 36 * 60)
            self.asked = []
            why, took = self.go(Path(name), lambda t: setattr(self, "tasks", '"starcitizen.exe","7"'))
            self.assertIn("Star Citizen was started", why)
            self.assertEqual(5, took)

    def test_what_it_prints(self):
        with tempfile.TemporaryDirectory() as name:
            out = Path(name) / "out"
            out.mkdir()
            (out / "steps.jsonl").write_text('{"at":"10:00:00","name":"a1","ok":false,"exit":"2","seconds":5,"note":"x"}\n', encoding="utf-8")
            lines, good = start.told(Path(name))
            self.assertFalse(good)
            self.assertRegex(lines[0], r"^! 10:00:00  a1 +5 s  exit: 2; x$")
            self.assertIn("did not end", lines[1])
            (out / "done.json").write_text(json.dumps({"run": "a", "ok": True, "fault": "", "minutes": 3, "checks": [
                {"ok": True, "in": "a1", "what": "it says so"}]}), encoding="utf-8")
            lines, good = start.told(Path(name))
            self.assertTrue(good)
            self.assertIn("held   a1: it says so", lines)

    def test_prepare_starts_nothing(self):
        with tempfile.TemporaryDirectory() as name, mock.patch.object(start, "run_it") as run_it, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(0, start.main(["a", "--out", name, "--prepare", "--repo", "https://github.com/example/examples"]))
            run_it.assert_not_called()


class TheWorkflow(unittest.TestCase):
    """What .github/workflows/installer.yml must never do. That it runs, only GitHub can show."""

    def test_it_only_reads_and_uploads_nothing(self):
        text = (TOOLS.parent / ".github" / "workflows" / "installer.yml").read_text(encoding="utf-8")
        used = re.findall(r"(?m)^\s*- uses: (.+)$", text)
        self.assertTrue(used)
        for one in used:
            self.assertRegex(one, r"^actions/(checkout|setup-python)@[0-9a-f]{40} # v\d+\.\d+\.\d+$")
        self.assertEqual(len(re.findall(r"uses:", text)), len(used))
        self.assertIn("\npermissions:\n  contents: read\n\n", text)
        self.assertEqual(1, text.count("permissions:"))
        self.assertEqual(text.count("actions/checkout@"), text.count("persist-credentials: false"))
        self.assertNotRegex(text, r"upload-artifact|actions/cache|gh release|secrets\.|GITHUB_TOKEN|github\.token|git push")

    def test_the_comparison(self):
        self.assertEqual("", expect.compare("# a note\none two\nthree\n! four", "x one\n  two y three"))
        self.assertIn("missing: three", expect.compare("one\nthree", "one two"))
        self.assertIn("too early: one", expect.compare("two\none", "one two"))
        self.assertIn("must not come: two", expect.compare("one\n! two", "one two"))


class Known(unittest.TestCase):
    """known.py: the dashboard's suite on GitHub's runner may fail in the named tests, and in no other."""
    KNOWN = {"test_a.Case.test_slow": "too slow there"}
    SLOW, OTHER = "FAIL: test_slow (test_a.Case.test_slow)", "ERROR: test_x (test_b.Case.test_x)"

    def test_the_verdict(self):
        for lines, code, wanted, word in (
                ([], 0, 0, "Every test passed."), ([self.SLOW, "FAILED (failures=1, skipped=3)"], 1, 0, "too slow there"),
                ([self.SLOW, self.OTHER, "FAILED (failures=1, errors=1)"], 1, 1, "NOT KNOWN: test_b.Case.test_x"),
                ([self.SLOW, "FAILED (failures=2)"], 1, 1, "counted 2 failures and named 1"),       # one it did not name
                ([self.SLOW, self.SLOW, "FAILED (failures=2)"], 1, 0, "too slow there"),           # in two files
                ([self.SLOW], 1, 1, "counted no failures"), ([], 1, 1, "named 0")):                 # it ended half way
            with self.subTest(lines=lines, code=code):
                got, said = known.verdict(lines, code, self.KNOWN)
                self.assertEqual(got, wanted, said)
                self.assertIn(word, " ".join(said))

    def test_a_failure_counts_when_it_fails_by_itself_too(self):
        lines = [self.OTHER, "ERROR: test_y (test_b.Case.test_y)", "FAILED (errors=2)"]
        asked = []

        def alone(name):
            asked.append(name)
            return name.endswith("test_x")

        got, said = known.verdict(lines, 1, self.KNOWN, alone)
        self.assertEqual((got, asked), (1, ["test_b.Case.test_x", "test_b.Case.test_y"]))
        self.assertIn("passed by itself, not counted: test_b.Case.test_x", " ".join(said))
        self.assertIn("NOT KNOWN: test_b.Case.test_y", said)
        self.assertEqual(known.verdict(lines, 1, self.KNOWN, lambda name: True)[0], 0)
        many = ["FAIL: t (test_b.Case.test_%d)" % n for n in range(known.AGAIN + 1)] + ["FAILED (failures=%d)" % (known.AGAIN + 1)]
        self.assertEqual(known.verdict(many, 1, self.KNOWN, lambda name: self.fail("run again"))[0], 1)

    def test_a_test_is_run_by_itself(self):
        self.assertTrue(known.passes_alone("test_install_screens.%s" % self.first_test("test_install_screens")))
        self.assertFalse(known.passes_alone("test_install_screens.NoSuchCase.test_nothing"))
        self.assertFalse(known.passes_alone("test_no_such_file.Case.test_nothing"))

    def first_test(self, module):
        text = (TOOLS / (module + ".py")).read_text(encoding="utf-8")
        found = re.search(r"(?s)\nclass (\w+)\(.*?\n    def (test_\w+)\(", text)
        return "%s.%s" % found.groups()

    def test_the_list_names_tests_that_are_there_each_with_a_reason(self):
        for name, reason in known.read(HERE / "known.txt").items():
            module, case, test = name.split(".")
            text = (TOOLS.parent / "dashboard" / "tests" / (module + ".py")).read_text(encoding="utf-8")
            self.assertRegex(text, r"(?s)\nclass %s\(.*\n    def %s\(" % (case, test))
            self.assertGreater(len(reason), 20, name)

    def test_a_run(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "known.txt"
            path.write_text("# a remark\ntest_a.Case.test_slow   too slow there\n", encoding="utf-8")
            code = "print(%r); print('FAILED (failures=1)'); raise SystemExit(1)"
            for line, wanted in ((self.SLOW, 0), (self.SLOW.replace("slow", "new"), 1)):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(known.main([str(path), "python", "-c", code % line]), wanted)
                self.assertTrue(out.getvalue().startswith(line))


if __name__ == "__main__":
    unittest.main()
