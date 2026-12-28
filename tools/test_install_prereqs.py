"""Tests for tools/scinstall/prereqs.py, the steps H3 and B1 to B4 (plan T1194, stage 5 A and B).

    python tools/test_install_prereqs.py

Every step runs on an invented PC (`install_test_support.FakeWorld`), which plays winget, rustup, pip and
`scsdk.py`: nothing is installed, built or downloaded. The text of cargo's failures is written after its own messages;
the names, versions and paths in them are invented.
"""
import copy
import fnmatch
import io
import re
import sys
import unittest
from unittest import mock

from install_test_support import CARGO, GB, LIVE, LOCAL, PROBE, PY, SOURCE, VSWHERE, X86, FakeWorld, stock_pc
from scinstall import checks, home, prereqs, screens
from scinstall import world as w

WINGET = LOCAL + "\\Microsoft\\WindowsApps\\winget.exe"
LINK = LOCAL + "\\Microsoft\\WinGet\\Links\\protoc.exe"
PACKED = LOCAL + "\\Microsoft\\WinGet\\Packages\\Google.Protobuf_Microsoft.Winget.Source_1a2b\\bin\\protoc.exe"
KIT = X86 + "\\Windows Kits\\10\\Lib\\10.0.26100.0\\um\\x64\\kernel32.lib"
SCSDK = SOURCE + "\\tools\\scsdk.py"
CHECK = "python -X utf8 " + SCSDK + " check"
BUILD = "python -X utf8 " + SCSDK + " build --progress"
NOT_BUILT = "scsdk: sc-5.0.4 (0123456789ab), 5 files, bridge: not built\n"
BUILT = "scsdk: sc-5.0.4 (0123456789ab), 5 files, bridge: built\n"
BEFORE = ("Windows will now ask whether Microsoft's installer may make changes. Answer Yes. Its own window shows the "
          "progress; this one waits.")
NO_PLAIN = ("scsdk build: no plain folder could be made in C:\\ProgramData or C:\\, and protoc cannot read a letter in "
            "the path of: %s: nothing built")
AGREED = ["--accept-source-agreements", "--accept-package-agreements"]
NO_RUST = {CARGO + "cargo.exe": None, CARGO + "rustc.exe": None}
GONE = {"B1": {"files": NO_RUST}, "B2": {"files": {LINK: None}}, "B3": {"files": {VSWHERE: None, KIT: None}}}
CAME = {"B1": {"files": {CARGO + "cargo.exe": "", CARGO + "rustc.exe": "", CARGO + "rustup.exe": ""}},
        "B2": {"files": {PACKED: ""}}, "B3": {"files": {VSWHERE: "", KIT: ""}}}
IDS = {"B1": "Rustlang.Rustup", "B2": "Google.Protobuf", "B3": "Microsoft.VisualStudio.BuildTools"}


class PC(FakeWorld):
    """A FakeWorld that also keeps each command as the list it was given, with how it was run."""

    def __init__(self, script):
        super().__init__(script)
        self.commands = []

    def run(self, args, timeout, **ways):
        self.commands.append((list(args), dict(ways, timeout=timeout)))
        return super().run(args, timeout, **ways)

    def made(self):
        """The commands that change something, without the ones that only look."""
        return [args for args, ways in self.commands if ways.get("changes", True)]


def options(**changes):
    made = {"source": SOURCE, "repo": SOURCE, "python": PY, "live": LIVE, "in_place": False, "protoc": None,
            "parts": {"ffb": True, "dashboard": True, "guide": False, "bindings": False},
            "autostart": {}, "desktop": True}
    made.update(changes)
    return made


def one_line(text):
    return " ".join(text.split())


def sentence(result):
    """The words the flow shows for a failure, made of nothing but the result."""
    text_id = "S6" if result["fields"]["cause"] == "game_running" else result["fields"]["cause"]
    assert result["sentence"] in (text_id, None), result
    return one_line(screens.render(text_id, **{name: result["fields"][name] for name in screens.fields_of(text_id)}))


class Case(unittest.TestCase):
    def step(self, name, pc, record=None, **given):
        """Run a step; its record and its options must be left as they were."""
        record = {"installed_by_setup": ["Python.Python.3.15"]} if record is None else record
        given = options(**given)
        before = copy.deepcopy((record, given))
        result = prereqs.STEPS[name](pc, record, given)
        self.assertEqual((record, given), before)
        self.assertEqual(result["id"], name)
        if not result["ok"]:
            self.assertTrue(sentence(result))
        return result


class Winget(Case):
    def pc(self, step, answer, **more):
        """The stock PC without the step's tool; `answer` is winget's, "came" for an install that works."""
        script = stock_pc(**GONE[step])
        script["runs"]["winget install --id %s*" % IDS[step]] = {"code": 0, "then": CAME[step]} if answer == "came" else answer
        script.update(more)
        return PC(script)

    def test_a_tool_that_is_there_is_left_alone(self):
        for step in ("B1", "B2", "B3"):
            with self.subTest(step=step):
                pc = PC(stock_pc())
                result = self.step(step, pc)
                self.assertEqual((result["ok"], result["detail"], pc.changed, pc.printed), (True, "already", [], []))
                self.assertNotIn("record", result["fields"])

    def test_a_missing_tool_is_installed_with_the_plans_line(self):
        form = [WINGET, "install", "--id", None, "--exact", "--source", "winget"] + AGREED
        override = {
            "B1": ["--override", "-y --profile minimal --default-toolchain stable"], "B2": [],
            "B3": ["--override", "--passive --wait --norestart --add Microsoft.VisualStudio.Component.VC.Tools.x86.x64 "
                                 "--add Microsoft.VisualStudio.Component.Windows11SDK.26100"]}
        for step in ("B1", "B2", "B3"):
            with self.subTest(step=step):
                pc = self.pc(step, "came")
                result = self.step(step, pc)
                line = [IDS[step] if part is None else part for part in form] + override[step]
                self.assertEqual(pc.made(), [line])
                how = next(ways for args, ways in pc.commands if args == line)
                self.assertTrue(how["attached"])               # winget's own progress shows
                self.assertGreaterEqual(how["timeout"], 1800)
                self.assertTrue(result["ok"], result)
                self.assertEqual(result["fields"]["record"], {"installed_by_setup": ["Python.Python.3.15", IDS[step]]})
                self.assertEqual(one_line(" ".join(pc.printed)), BEFORE if step == "B3" else "")
                self.assertEqual(self.step(step, pc)["detail"], "already")
                self.assertEqual(len(pc.made()), 1)

    def test_protoc_is_found_without_a_new_window(self):
        pc = self.pc("B2", "came")                             # winget put it on a PATH this process does not have
        self.assertEqual(self.step("B2", pc)["fields"]["path"], PACKED)
        self.assertNotIn("WinGet", pc.env("PATH"))

    def test_a_program_is_recorded_once(self):
        record = {"installed_by_setup": [IDS["B1"]]}
        self.assertEqual(self.step("B1", self.pc("B1", "came"), record)["fields"]["record"], record)
        self.assertEqual(self.step("B1", self.pc("B1", "came"), {})["fields"]["record"], record)

    def test_without_winget_the_official_page_is_named(self):
        for step, words in (("B1", "install Rust yourself from rustup.rs"),
                            ("B2", "install Protobuf yourself from github.com/protocolbuffers/protobuf/releases"),
                            ("B3", "install Microsoft's C++ build tools yourself from visualstudio.microsoft.com/")):
            with self.subTest(step=step):
                pc = self.pc(step, "came")
                del pc.files[WINGET.lower()]
                result = self.step(step, pc)
                self.assertEqual((result["ok"], result["fields"]["cause"], pc.made()), (False, "W0", []))
                self.assertIn(words, sentence(result))

    def test_what_each_exit_code_says(self):
        rust, tools = "Installing Rust did not work: ", "Installing Microsoft's C++ build tools did not work: "
        for step, code, cause, words in (
                ("B1", 0x8A150008, "S3", "I could not reach static.rust-lang.org."),
                ("B2", 0x8A150107, "S3", "I could not reach github.com."),
                ("B3", 0x8A150107, "S3", "I could not reach download.microsoft.com."),
                ("B2", 0x80072EE7, "S3", "I could not reach github.com."),          # Windows: the name is not known
                ("B1", 0x8A150045, "S3", "I could not reach cdn.winget.microsoft.com."),
                ("B3", 0x8A150105, "S4", "This needs about 7 GB free on C:; there is 140 GB."),
                ("B1", 0x80070070, "S4", "This needs about 4 GB free on C:; there is 140 GB."),
                ("B1", 0x800700E1, "S7", "blocked rustup-init.exe."),
                ("B3", 0x8A15002D, "S7", "blocked vs_BuildTools.exe."),
                ("B3", 0x8A150102, "S12", tools + "another installation is running on this PC; wait for it to end, "
                                                  "then press R."),
                ("B1", 0x8A15003A, "S12", rust + "the rules of this PC do not allow it (winget ended with 0x8A15003A)."),
                ("B1", 0x8A150006, "S12", rust + "winget ended with 0x8A150006."),
                ("B3", 0x8A150006, "S12", tools + "winget ended with 0x8A150006."),
                ("B1", 0x8A15010C, "S12", rust + "winget ended with 0x8A15010C."),
                ("B1", 1, "S12", rust + "winget ended with 1."),
                ("B1", 0, "S12", rust + "I still cannot find Rust on this PC.")):
            for given in {code, code - 2 ** 32 if code >= 2 ** 31 else code}:       # as Python and as the documents say it
                with self.subTest(step=step, code=hex(code), given=given):
                    pc = self.pc(step, [given, ""])
                    result = self.step(step, pc)
                    self.assertEqual((result["ok"], result["fields"]["cause"]), (False, cause))
                    self.assertIn(words, sentence(result))
                    self.assertNotIn("record", result["fields"])
                    self.assertIn("winget ended with ", result["detail"])
                    self.assertEqual(result["fields"].get("retry", True), code != 0x8A15003A)
                    self.assertEqual(len(pc.made()), 1)

    def test_no_to_windows_question(self):
        ffb = "force feedback cannot work without it, so I will leave force feedback out."
        dashboard = "the dashboard works without ship readings"
        for parts, words in (({"dashboard": True}, dashboard + "."), ({"ffb": True}, ffb),
                             ({"dashboard": True, "ffb": True}, dashboard + "; " + ffb), ({}, dashboard + ".")):
            for code in (0x800704C7, 0x8A15010C, 1223, 1602, 5004, 740):
                with self.subTest(parts=parts, code=code):
                    result = self.step("B3", self.pc("B3", [code, ""]), parts=parts)
                    self.assertEqual(result["fields"]["cause"], "S5")
                    self.assertTrue(sentence(result).endswith("Without them there is no bridge: " + words))

    def test_a_restart_is_asked_for(self):
        for code, came, listed in ((3010, True, True), (0x8A150109, True, True), (0x8A15010B, False, True),
                                   (0x8A15010A, False, False)):
            with self.subTest(code=hex(code)):
                pc = self.pc("B3", {"code": code, "then": CAME["B3"] if came else {}})
                result = self.step("B3", pc)
                self.assertEqual((result["ok"], result["fields"]["restart"], result["fields"]["cause"]),
                                 (came, True, "S13"))
                self.assertIn("Restart, then double-click Install.cmd again", sentence(result))
                self.assertEqual("record" in result["fields"], listed)
                if came:                                       # after the restart the step is done
                    self.assertEqual(self.step("B3", pc)["detail"], "already")

    def test_a_code_that_is_not_zero_with_the_tool_there_is_no_failure(self):
        for code, words in ((1, "1"), (0x8A15002B, "0x8A15002B")):
            pc = self.pc("B1", {"code": code, "then": CAME["B1"]})
            result = self.step("B1", pc)
            self.assertEqual((result["ok"], result["detail"], len(pc.made())), (True, "winget ended with " + words, 1))

    def test_installed_for_winget_and_not_there_runs_once_more_with_force(self):
        for step in ("B1", "B2", "B3"):
            for code in (0x8A15002B, 0x8A150061, 0x8A15010D):
                with self.subTest(step=step, code=hex(code)):
                    pc = self.pc(step, ([code, ""], {"code": 0, "then": CAME[step]}))
                    result = self.step(step, pc)
                    first, second = pc.made()
                    self.assertEqual(second, first + ["--force"])
                    self.assertEqual((result["ok"], result["fields"]["record"]["installed_by_setup"][-1]), (True, IDS[step]))

    def test_force_is_tried_once_and_its_answer_counts(self):
        pc = self.pc("B3", [0x8A15002B, ""])
        result = self.step("B3", pc)
        self.assertEqual((len(pc.made()), result["fields"]["cause"]), (2, "S12"))
        self.assertIn("I still cannot find Microsoft's C++ build tools on this PC.", sentence(result))
        self.assertIn("winget ended with 0x8A15002B; with --force winget ended with 0x8A15002B", result["detail"])
        self.assertEqual(self.step("B3", self.pc("B3", ([0x8A15002B, ""], [0x800704C7, ""])))["fields"]["cause"], "S5")

    def test_the_hash_is_never_waved_through(self):
        with open(prereqs.__file__, encoding="utf-8") as f:
            source = f.read()
        self.assertNotIn("ignore-security-hash", source)
        self.assertNotIn("ignore-local-archive", source)

    def test_winget_that_takes_too_long_or_does_not_start(self):
        for answer, words in (([None, "timeout"], "Installing Protobuf did not work: it took longer than 30 minutes."),
                              ([None, "denied"], "Installing Protobuf did not work: Windows did not start winget.")):
            result = self.step("B2", self.pc("B2", answer))
            self.assertEqual(result["fields"]["cause"], "S12")
            self.assertIn(words, sentence(result))

    def test_too_little_room_stops_before_anything_is_downloaded(self):
        for step, need in (("B1", 4), ("B2", 3), ("B3", 7)):
            with self.subTest(step=step):
                pc = self.pc(step, "came", free={"C:": need * GB - 1})
                result = self.step(step, pc)
                self.assertEqual((result["fields"]["cause"], pc.made(), pc.printed), ("S4", [], []))
                self.assertIn("This needs about %d GB free on C:; there is %d GB." % (need, need - 1), sentence(result))
                self.assertTrue(self.step(step, self.pc(step, "came", free={"C:": need * GB}))["ok"])
        self.assertTrue(self.step("B1", self.pc("B1", "came", free={}))["ok"])      # not told: go on
        self.assertEqual(sum(tool.gb for tool in prereqs.TOOLS.values()) + prereqs.BUILD_GB, checks.BRIDGE_GB)


class Rustup(Case):
    OLD = {"rustc --version": "rustc 1.87.0 (0123456ab 2025-05-09)\n"}
    UPDATE = [CARGO + "rustup.exe", "update", "stable"]

    def test_a_rust_that_is_too_old_is_updated(self):
        pc = PC(stock_pc(files={CARGO + "rustup.exe": ""}, runs={**self.OLD, "rustup update stable": {
            "code": 0, "then": {"runs": {"rustc --version": "rustc 1.100.1 (20ddd0171 2026-11-25)\n"}}}}))
        result = self.step("B1", pc)
        self.assertEqual((pc.made(), result["ok"], result["found"]), ([self.UPDATE], True, "1.100.1"))
        self.assertNotIn("record", result["fields"])           # Rust was there before Setup

    def test_rustup_with_no_rust_yet(self):
        silent = {"cargo --version": [1, "error: no default toolchain"], "rustc --version": [1, "error"]}
        pc = PC(stock_pc(files={CARGO + "rustup.exe": ""}, runs={**silent, "rustup update stable": {
            "code": 0, "then": {"runs": {"cargo --version": "cargo 1.100.1\n", "rustc --version": "rustc 1.100.1\n"}}}}))
        self.assertTrue(self.step("B1", pc)["ok"])
        self.assertEqual(pc.made(), [self.UPDATE])

    def test_an_update_that_fails(self):
        for answer, words in (([1, ""], "rustup ended with 1."), ([0, ""], "I still cannot find Rust on this PC."),
                              ([None, "timeout"], "it took longer than 60 minutes.")):
            pc = PC(stock_pc(files={CARGO + "rustup.exe": ""}, runs={**self.OLD, "rustup update stable": answer}))
            result = self.step("B1", pc)
            self.assertIn("Installing Rust did not work: " + words, sentence(result))
            self.assertEqual(pc.made(), [self.UPDATE])         # never winget's --force over a person's Rust

    def test_an_old_rust_without_rustup_gets_rustup(self):
        pc = PC(stock_pc(runs={**self.OLD, "winget install --id Rustlang.Rustup*": {
            "code": 0, "then": {"runs": {"rustc --version": "rustc 1.100.1\n"}}}}))
        self.assertTrue(self.step("B1", pc)["ok"])
        self.assertEqual([line[1] for line in pc.made()], ["install"])

    def test_the_persons_own_default_stays_and_the_build_uses_the_stable_one(self):
        class Pinned(PC):                                      # an old Rust is the default, a new stable beside it
            def run(self, args, timeout, env=None, **ways):
                if args[1:] == ["--version"] and (env or {}).get("RUSTUP_TOOLCHAIN") == "stable":
                    return w.Ran(0, "rustc 1.100.1 (20ddd0171 2026-11-25)", "")
                return super().run(args, timeout, env=env, **ways)

        pc = Pinned(stock_pc(runs={**self.OLD, CHECK: (NOT_BUILT, BUILT), BUILD: ""}))
        self.assertEqual((self.step("B1", pc)["detail"], pc.made()), ("already", []))
        self.assertTrue(self.step("B4", pc)["ok"])
        self.assertEqual(pc.ran_env[-2]["RUSTUP_TOOLCHAIN"], "stable")


class Zstandard(Case):
    LINE = [PY, "-m", "pip", "install", "zstandard"]

    def pc(self, answer, version="3.12.10", shown=([1, "WARNING: Package(s) not found: zstandard"],)):
        return PC(stock_pc(runs={PY + " " + PROBE: version + " 64\n", "python -m pip show zstandard": shown,
                                 "python -m pip install zstandard": answer}))

    def test_python_with_its_own_needs_nothing(self):
        for version in ("3.14.0", "3.15.3"):
            pc = self.pc("", version)
            result = self.step("H3", pc)
            self.assertEqual((result["ok"], result["found"], result["detail"], pc.made()), (True, "built in", "already", []))

    def test_an_older_python_gets_it(self):
        there = "Name: zstandard\nVersion: 0.26.0\n"
        pc = self.pc("Successfully installed zstandard-0.26.0\n", shown=([1, ""], there))
        result = self.step("H3", pc)
        self.assertEqual((pc.made(), result["ok"], result["found"]), ([self.LINE], True, "0.26.0"))
        self.assertEqual((self.step("H3", pc)["detail"], len(pc.made())), ("already", 1))

    def test_only_for_the_parts_that_need_it(self):
        pc = self.pc("")
        result = self.step("H3", pc, parts={"ffb": True, "bindings": True})
        self.assertEqual((result["ok"], result["fields"]["skipped"], pc.commands), (True, True, []))
        for part in ("dashboard", "guide"):
            self.assertFalse(self.step("H3", self.pc(""), parts={part: True})["ok"])

    def test_what_pip_says(self):
        did = "Adding a Python package (zstandard) did not work: "
        for answer, cause, words in (
                ([1, "WARNING: Retrying (Retry(total=4)) after connection broken by 'NewConnectionError(...)'\n"
                     "ERROR: Could not find a version that satisfies the requirement zstandard"],
                 "S3", "I could not reach pypi.org."),
                ([1, "ERROR: Could not install packages due to an OSError: [WinError 5] Access is denied: "
                     "'C:\\\\Python312\\\\Lib\\\\site-packages\\\\zstandard\\\\backend_c.pyd'"],
                 "S7", "blocked C:\\Python312\\Lib\\site-packages\\zstandard\\backend_c.pyd."),
                ([1, "ERROR: Could not install packages due to an OSError: [Errno 28] No space left on device"],
                 "S4", "This needs about 1 GB free on C:;"),
                ([1, "C:\\Python312\\python.exe: No module named pip"], "S12",
                 did + "C:\\Python312\\python.exe: No module named pip. The whole"),
                ([1, ""], "S12", did + "I still cannot find zstandard on this PC."),
                ([None, "timeout"], "S12", did + "it took longer than 15 minutes."),
                ([None, "missing"], "S12", did + "Windows did not start Python.")):
            with self.subTest(answer=answer):
                result = self.step("H3", self.pc(answer))
                self.assertEqual(result["fields"]["cause"], cause)
                self.assertIn(words, sentence(result))

    def test_a_python_that_does_not_answer(self):
        result = self.step("H3", self.pc("", "2.7.18"))
        self.assertIn("Windows did not start Python", sentence(result))


COMPILED = ["   Compiling invented-%d v1.%d.0" % (n, n) for n in range(1, 90)]
OUTPUT = (["scsdk build: cargo build --release --locked ...", "cargo:     Updating crates.io index",
           "cargo:  Downloading crates ...", "cargo:   Downloaded invented-1 v1.1.0"] + ["cargo: " + c for c in COMPILED]
          + ["cargo:     Finished `release` profile [optimized] target(s) in 2m 10s",
             "scsdk build: cargo test --release --locked ...", "cargo: " + COMPILED[-1],
             "cargo:      Running unittests src\\lib.rs", "cargo: test result: ok. 60 passed"])


class Slow(PC):
    """A PC whose programs print a line every 20 seconds."""

    def __init__(self, script):
        super().__init__(script)
        self.over = []

    def run(self, args, timeout, on_line=None, **ways):
        def slowly(line):
            for _ in range(20):
                self.elapsed += 1
                on_line(None)
            on_line(line)
        return super().run(args, timeout, on_line=slowly if on_line else None, **ways)

    def say_over(self, text):
        self.over.append((self.elapsed, text))


class Bridge(Case):
    def pc(self, out="\n".join(OUTPUT), code=0, after=BUILT, kind=PC, **more):
        lock = "version = 4\n\n" + "[[package]]\nname = \"invented\"\n\n" * 129
        script = stock_pc(files={SOURCE + "\\scsdk\\bridge\\Cargo.lock": lock},
                          runs={CHECK: (NOT_BUILT, after), BUILD: out if isinstance(out, dict) else [code, out],
                                "python -X utf8 " + SCSDK + " clean": ""})
        script.update(more)
        return kind(script)

    def test_a_bridge_that_is_there_is_left_alone(self):
        pc = PC(stock_pc(processes=["starcitizen.exe"]))       # even while the game runs
        result = self.step("B4", pc)
        self.assertEqual((result["ok"], result["detail"], pc.changed), (True, "already", []))
        self.assertEqual(result["fields"]["record"], {"bridge": "built"})

    def test_the_build(self):
        pc = self.pc()
        result = self.step("B4", pc)
        self.assertEqual(pc.made(), [[PY, "-X", "utf8", SCSDK, "build", "--progress"]])
        ways = next(ways for args, ways in pc.commands if args[-1] == "--progress")
        self.assertEqual((ways["env"], ways["cwd"]), ({"SCDASH_LIVE": LIVE, "PROTOC": LINK}, SOURCE))
        self.assertGreater(ways["timeout"], 2 * 1800)          # scsdk.py's own limits come first
        self.assertEqual((result["ok"], result["fields"]["record"]), (True, {"bridge": "built"}))

    def test_protoc_comes_from_b2_or_is_found(self):
        self.step("B4", self.pc(), protoc=PACKED)
        for files, given, path in (({}, PACKED, PACKED), ({LINK: None, PACKED: ""}, None, PACKED)):
            pc = self.pc()
            for name, text in files.items():
                pc.files.pop(name.lower(), None)
                if text is not None:
                    pc.files[name.lower()] = (name, b"")
            self.step("B4", pc, protoc=given)
            self.assertEqual(pc.ran_env[-2]["PROTOC"], path)

    def test_the_one_line_counts_up_and_moves(self):
        pc = self.pc(kind=Slow)
        self.step("B4", pc)
        times, texts = [0] + [at for at, _ in pc.over], [text for _, text in pc.over]
        self.assertLessEqual(max(b - a for a, b in zip(times, times[1:])), 15)     # R20
        self.assertEqual(texts[0], "building: 0 of about 130 pieces, 1 s")
        self.assertEqual(texts[-1], "building: 89 of about 130 pieces, %d min %d s" % divmod(20 * len(OUTPUT), 60))
        self.assertIn("building: 57 of about 130 pieces, 20 min 20 s", texts)
        counts = [int(text.split()[1]) for text in texts]
        self.assertEqual((counts, len(texts)), (sorted(counts), len(set(texts))))
        self.assertEqual(pc.printed, [])                       # nothing but that line

    def test_the_number_of_pieces(self):
        pc = self.pc()
        self.assertEqual(prereqs.pieces(pc, SOURCE), 130)
        self.assertEqual(prereqs.pieces(pc, "C:\\nowhere"), 130)
        self.assertEqual([prereqs.minutes_and_seconds(s) for s in (0, 59.9, 60, 130)], ["0 s", "59 s", "1 min 0 s", "2 min 10 s"])

    def test_the_lines_are_the_ones_scsdk_prints(self):
        import scsdk
        count = prereqs.Count(PC(stock_pc()), 130)
        scsdk.run_shown([sys.executable, "-c", "print('   Compiling invented v1.0.0')"], timeout=60, out=count.line)
        self.assertEqual(count.pieces, {"invented v1.0.0"})

    def test_the_game_must_be_closed(self):
        pc = self.pc(processes=["starcitizen.exe"])
        result = self.step("B4", pc)
        self.assertEqual((result["ok"], result["sentence"], result["fields"]["cause"], pc.made()),
                         (False, "S6", "game_running", []))
        self.assertNotIn("record", result["fields"])
        started = self.pc("scsdk build: StarCitizen.exe runs, and nothing heavy runs beside the game: nothing built", 3)
        result = self.step("B4", started)
        self.assertEqual((result["fields"]["cause"], "record" in result["fields"]), ("game_running", False))

    def test_why_a_build_failed(self):
        did = "Building the telemetry bridge did not work: "
        failed = "\nscsdk build: cargo build failed (exit 101): nothing built"
        for out, code, cause, words in (
                ("scsdk build: cargo is not installed (Rust 1.88 or later, with protoc): nothing built", 2, "S12",
                 did + "cargo is not there, so Rust is missing."),
                ("scsdk build: protoc is not on PATH (or named by PROTOC): nothing built", 2, "S12",
                 did + "protoc is not there, so Protobuf is missing."),
                ("cargo: error: linker `link.exe` not found" + failed, 1, "S12",
                 did + "there is no linker, so Microsoft's C++ build tools are missing."),
                ("cargo:   = note: LINK : fatal error LNK1181: cannot open input file 'kernel32.lib'" + failed, 1, "S12",
                 did + "there is no linker, so"),
                ("cargo:   = note: LINK : fatal error LNK1104: cannot open file 'msvcrt.lib'" + failed, 1, "S12",
                 did + "there is no linker, so"),
                ("scsdk build: cargo build did not run (TimeoutExpired): nothing built", 1, "S12",
                 did + "it took longer than 30 minutes."),
                ("cargo: error: failed to download from `https://static.crates.io/crates/invented/1.0.0/download`\ncargo: "
                 "Caused by:\ncargo:   [6] Could not resolve host name (Could not resolve host: static.crates.io)" + failed,
                 1, "S3", "I could not reach static.crates.io."),
                ("cargo: error: failed to get `invented` as a dependency\ncargo:   failed to fetch into: C:\\x\ncargo:   "
                 "network failure seems to have happened" + failed, 1, "S3", "I could not reach crates.io."),
                ("cargo: error: failed to remove file `C:\\Temp\\release\\scbridge.exe`\ncargo: Caused by:\ncargo:   Zugriff "
                 "verweigert (os error 5)" + failed, 1, "S7", "blocked C:\\Temp\\release\\scbridge.exe."),
                ("cargo: LINK : fatal error LNK1104: cannot open file 'C:\\Temp\\release\\deps\\scbridge.exe'" + failed, 1,
                 "S7", "blocked C:\\Temp\\release\\deps\\scbridge.exe."),
                ("ERROR: PermissionError (Permission denied)", 1, "S7", "blocked scbridge.exe."),
                ("scsdk build: cargo made no scbridge.exe: nothing built", 1, "S7", "blocked scbridge.exe."),
                ("cargo: error: could not write (os error 112)" + failed, 1, "S4", "This needs about 3 GB free on C:;"),
                ("cargo: error[E0308]: mismatched types" + failed, 1, "S12",
                 did + "scsdk build: cargo build failed (exit 101): nothing built. The whole output is in the log."),
                ("scsdk build: cannot tell whether Star Citizen runs (OSError): nothing built", 3, "S12",
                 did + "scsdk build: cannot tell whether"),
                (NO_PLAIN % "the repo's folder", 1, "S10",
                 "The bridge could not be built in %s. Run .\\Install.cmd -Home \"C:\\SCMOZA\"" % SOURCE),
                (NO_PLAIN % "the repo's folder, cargo's home", 1, "S12", did + "scsdk build: no plain folder"),
                (NO_PLAIN % "cargo's home", 1, "S12", did + "scsdk build: no plain folder"),
                ("", 1, "S12", did + "scsdk.py ended with 1.")):
            with self.subTest(out=out[:70]):
                result = self.step("B4", self.pc(out, code))
                self.assertEqual((result["ok"], result["fields"]["cause"]), (False, cause))
                self.assertIn(words, sentence(result))
                self.assertEqual(result["fields"]["record"], {"bridge": "failed"})
                self.assertIn("\n".join(out.split("\n")[-3:]), result["detail"])

    def test_an_early_warning_is_not_the_reason(self):
        out = "\n".join(["cargo: warning: spurious network error (3 tries remaining)"] + OUTPUT
                        + ["cargo: error: linker `link.exe` not found", "scsdk build: cargo build failed (exit 101)"])
        self.assertIn("there is no linker", sentence(self.step("B4", self.pc(out, 1))))
        out = out.replace("linker `link.exe` not found", "invented")
        self.assertEqual(self.step("B4", self.pc(out, 1))["fields"]["cause"], "S12")

    def test_a_tool_that_does_not_answer_or_never_ends(self):
        for why, words in (("timeout", "it took longer than 30 minutes"), ("denied", "Windows did not start Python")):
            self.assertIn(words, sentence(self.step("B4", self.pc({"code": None, "why": why}))))

    def test_a_build_ended_here_leaves_no_folder(self):
        clean = [PY, "-X", "utf8", SCSDK, "clean"]
        pc = self.pc({"code": None, "why": "timeout"})
        self.step("B4", pc)
        self.assertEqual(pc.made()[1:], [clean])
        for out, code in (("\n".join(OUTPUT), 0), ("scsdk build: cargo build failed (exit 101): nothing built", 1)):
            pc = self.pc(out, code)                            # it ended by itself, and deleted its folder itself
            self.step("B4", pc)
            self.assertEqual(len(pc.made()), 1)

        class Stopped(PC):
            def run(self, args, timeout, **ways):
                ran = super().run(args, timeout, **ways)
                if args[-1] == "--progress":
                    raise KeyboardInterrupt
                return ran

        pc = self.pc(kind=Stopped)
        with self.assertRaises(KeyboardInterrupt):
            self.step("B4", pc)
        self.assertEqual(pc.made()[1:], [clean])

    def test_the_words_and_the_command_are_scsdks(self):
        import scsdk
        with open(scsdk.__file__, encoding="utf-8") as f:
            said = "".join(re.findall(r'"([^"\n]*)"', f.read()))
        self.assertIn(NO_PLAIN.split(" in C:")[0], said)
        self.assertIn("in the path of: %s: nothing built", said)
        with mock.patch.object(scsdk, "cmd_clean", return_value=0) as cleaned:
            self.assertEqual((scsdk.main(["clean"]), cleaned.call_count), (0, 1))
        self.assertTrue(fnmatch.fnmatchcase(scsdk.PLAIN_PREFIX + "0123456789abcdef", home.PLAIN_BUILDS))
        self.assertFalse(fnmatch.fnmatchcase(scsdk.PLAIN_PREFIX + "0123456789abcdef-old", home.PLAIN_BUILDS))

    def test_a_program_taken_away_after_the_build(self):
        gone = [1, "BUILD-MISSING bin/scbridge.exe is not there\n"]
        result = self.step("B4", self.pc(after=gone))
        self.assertEqual((result["ok"], result["fields"]["cause"]), (False, "S7"))
        self.assertIn("blocked scbridge.exe", sentence(result))

    def test_too_little_room_for_the_build(self):
        pc = self.pc(free={"C:": 3 * GB - 1})
        self.assertEqual((self.step("B4", pc)["fields"]["cause"], pc.made()), ("S4", []))


class DryRun(Case):
    def test_a_dry_run_says_what_it_would_run_and_runs_nothing(self):
        script = stock_pc(files={**NO_RUST, LINK: None, VSWHERE: None, KIT: None}, processes=["starcitizen.exe"],
                          runs={CHECK: NOT_BUILT, PY + " " + PROBE: "3.12.10 64\n", "python -m pip show zstandard": [1, ""]})
        for step, line in (("H3", "pip install zstandard"), ("B1", "winget.exe install --id Rustlang.Rustup --exact"),
                           ("B2", "--id Google.Protobuf --exact"), ("B3", "--id Microsoft.VisualStudio.BuildTools --exact"),
                           ("B4", "tools\\scsdk.py build --progress")):
            with self.subTest(step=step):
                pc = PC(script)
                result = self.step(step, w.DryWorld(pc))
                self.assertEqual((result["ok"], result["detail"], pc.changed, pc.made()), (True, "dry run", [], []))
                self.assertNotIn("record", result["fields"])
                self.assertEqual(len(pc.printed), 1)
                self.assertRegex(pc.printed[0], "^would: run .*" + re.escape(line))


class OneLine(unittest.TestCase):
    """`World.say_over`: one console line written over, ordinary lines in a file."""

    def shown(self, console, act):
        out = io.StringIO()
        out.isatty = lambda: console
        with mock.patch.object(sys, "stdout", out), mock.patch.object(w.time, "monotonic", lambda: self.clock):
            act(w.RealWorld())
        return out.getvalue()

    clock = 100.0

    def test_the_console_line_is_written_over_and_then_ended(self):
        def act(world):
            world.say_over("building: 10")
            world.say_over("done: 1")
            world.say_over("x")
            world.say("ok")
            world.say("next")
        self.assertEqual(self.shown(True, act), "\rbuilding: 10\rdone: 1     \rx      \nok\nnext\n")

    def test_a_question_ends_the_line_too(self):
        def act(world):
            world.say_over("building: 10")
            with mock.patch("builtins.input", lambda prompt: print(prompt) or " r "):
                self.assertEqual(world.ask("again?"), "r")
        self.assertEqual(self.shown(True, act), "\rbuilding: 10\nagain?\n")

    def test_a_file_gets_a_line_every_fifteen_seconds(self):
        def act(world):
            for second in range(0, 41):
                self.clock = 100.0 + second
                world.say_over("at %d" % second)
            world.say("ok")
        self.assertEqual(self.shown(False, act), "at 0\nat 15\nat 30\nok\n")


if __name__ == "__main__":
    unittest.main()
