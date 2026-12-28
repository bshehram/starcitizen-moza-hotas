"""Tests for tools/scinstall/state.py: the record, the scrubber and the log (plan T1194, sections 10 and 11.2, R18).

    python tools/test_install_state.py

Invented names only (`example`, `Sam`), on `install_test_support.FakeWorld`.
"""
import json
import secrets
import unittest

import scsdk
from install_test_support import LOCAL, PROFILE, PY, FakeWorld, stock_pc
from scinstall import state
from scinstall.state import Log, LoggedWorld, scrub
from scinstall.world import DryWorld

SETUP = LOCAL + "\\starcitizen-moza-hotas\\setup"
LOG = SETUP + "\\logs\\setup-20261228-110000.log"
PC = "DESK-1"
BRIDGE = "D:\\SC\\scsdk\\bin\\scbridge.exe"


def a_world(**changes):
    env = {"USERNAME": "example", "COMPUTERNAME": PC, **changes.pop("env", {})}
    return FakeWorld(stock_pc(env=env, dirs=[SETUP + "\\logs"], **changes))


def logged(world, path=LOG):
    return world.files[path.lower()][1].decode("utf-8")


class Scrub(unittest.TestCase):
    def clean(self, text):
        return scrub(text, [PROFILE], ["example"], [PC])

    def test_nothing_private_survives(self):
        forms = []
        for name in ("example", "EXAMPLE", "Example"):
            forms += [name, "C:\\Users\\%s" % name, "c:/users/%s" % name, "C:\\\\Users\\\\%s" % name,
                      "C:\\Users\\%s\\AppData\\x.txt" % name, "file:///C:/Users/%s/x" % name, "%s_notes" % name]
        forms += [PC, PC.lower(), "\\\\%s\\share" % PC]
        for form in forms:
            for line in (form, form + " at the start", "at the end " + form, "in the \"%s\" middle" % form,
                         "ran x: exit 1\n%s\nmore" % form):
                with self.subTest(line):
                    out = self.clean(line).lower()
                    self.assertNotIn("example", out)
                    self.assertNotIn(PC.lower(), out)

    def test_what_stands_in_their_place(self):
        self.assertEqual("%USERPROFILE%\\x, %USERPROFILE%/y, <user> on <pc>",
                         self.clean("c:\\users\\EXAMPLE\\x, C:/Users/example/y, Example on desk-1"))

    def test_a_longer_word_is_left_alone(self):
        for text in ("examples", "counterexample", "C:\\Users\\examples\\x", "DESK-10", "xDESK-1"):
            self.assertEqual(text, self.clean(text))

    def test_the_plain_folder_of_the_build_has_no_name_in_it(self):
        line = "cargo:    Compiling scbridge v0.1.0 (C:\\ProgramData\\%s%s\\scsdk\\bridge)"
        for name in ("Zo\u00eb", "Zo", "Sam", "\u7f8e\u54b2"):
            for _ in range(50):
                text = line % (scsdk.PLAIN_PREFIX, secrets.token_hex(8))
                self.assertEqual(text, scrub(text, ["C:\\Users\\" + name], [name], [PC]))

    def test_other_ways_to_write_a_name(self):
        name = "Sam \u00c9x"
        for text in ("C:/Users/Sam%20%C3%89x/a", "C:\\\\Users\\\\Sam \\u00c9x\\\\a", "C:\\Users\\Sam \ufffdx\\a"):
            self.assertRegex(scrub(text, ["C:\\Users\\" + name], [name], []), r"^%USERPROFILE%[\\/]+a$")

    def test_names_that_are_not_there(self):
        self.assertEqual("a b", scrub("a b", [], [None, ""], [None]))


class Record(unittest.TestCase):
    def test_it_comes_back(self):
        world = a_world()
        record = state.new_record(home="D:\\SC", parts={"guide": True}, steps=["H1"])
        state.save(world, SETUP, record)
        self.assertEqual(record, state.load(world, SETUP))
        self.assertEqual(["state.json"], [n for n in world.list_dir(SETUP) if n.startswith("state")])
        state.forget(world, SETUP)
        self.assertIsNone(state.load(world, SETUP))

    def test_it_is_on_the_disk_before_it_takes_the_old_ones_place(self):
        """A power cut leaves the old record or the new one, never zeros."""
        world, seen = FakeWorld(stock_pc()), []
        write, replace = world.write_bytes, world.replace
        world.write_bytes = lambda path, data, **ways: (seen.append(("write", ways["flush"])),
                                                        write(path, data, **ways))
        world.replace = lambda one, other: (seen.append(("replace", other)), replace(one, other))
        state.save(world, PROFILE, state.new_record(home="C:\\SC"))
        self.assertEqual([("write", True), ("replace", PROFILE + "\\state.json")], seen)

    def test_the_plans_own_example_is_a_record(self):
        old = {"schema": 1, "mode": "copy", "home": "C:/Users/example/SC", "parts": {"dashboard": True},
               "bridge": "declined", "profile_copy": None, "steps_done": ["H1"], "finished": True}
        self.assertEqual({"dashboard": True}, state.read_record(json.dumps(old).encode())["parts"])

    def test_a_damaged_one_is_kept_and_counts_as_none(self):
        for bad in (b"{", b"\xff\xfe", b"[]", b'{"schema": 2, "home": "D:\\\\SC"}', b'{"schema": 1}',
                    b'{"schema": 1, "home": "D:\\\\SC", "parts": []}',
                    b'{"schema": 1, "home": "D:\\\\SC", "bridge": "x"}'):
            with self.subTest(bad):
                world = a_world()
                world.files[(SETUP + "\\state.json").lower()] = (SETUP + "\\state.json", bad)
                self.assertIsNone(state.load(world, SETUP))
                self.assertEqual([], world.changed)        # R1: a look changes nothing
                state.save(world, SETUP, state.new_record(home="D:\\SC"))
                self.assertEqual(bad, world.read_bytes(SETUP + "\\state.damaged.json"))
                self.assertEqual("D:\\SC", state.load(world, SETUP)["home"])

    def test_what_is_on_the_pc_is_taken_over(self):
        before = state.new_record(home="D:\\Old", shortcuts=["a"], env={"SCDASH_LIVE": "x"},
                                  parts={"guide": True})
        after = state.new_record(before, home="D:\\New")
        self.assertEqual((["a"], {"SCDASH_LIVE": "x"}, {}), (after["shortcuts"], after["env"], after["parts"]))


class TheLog(unittest.TestCase):
    def test_it_goes_on_in_the_bootstraps_file(self):
        came = "10:59:58 bootstrap: said: Python 3.15.3 is installed."
        world = a_world(env={"SCINSTALL_LOG": LOG}, files={LOG: came + "\r\n"})
        log = Log(world, SETUP)
        log.add("one\ntwo")
        self.assertEqual("Python.Python.3.15", log.python_installed())
        self.assertEqual([came, "11:00:00 one", " " * 11 + "two", ""], logged(world).split("\r\n"))

    def test_it_makes_its_own(self):
        world = a_world()
        Log(world, SETUP).add("one")
        self.assertEqual("11:00:00 one\r\n", logged(world))

    def test_two_megabytes_and_no_more(self):
        world = a_world(files={LOG: "old line\r\n" * 220000}, env={"SCINSTALL_LOG": LOG})
        Log(world, SETUP).add("the newest")
        self.assertLessEqual(len(logged(world)), state.LOG_BYTES)
        self.assertTrue(logged(world).startswith("old line\r\n") and logged(world).endswith("the newest\r\n"))

    def test_ten_are_kept(self):
        names = ["setup-202612%02d-100000.log" % day for day in range(1, 14)]
        world = a_world(files={SETUP + "\\logs\\" + n: "x" for n in names + ["mine.txt"]})
        Log(world, SETUP).prune()
        self.assertEqual(sorted(names[3:] + ["mine.txt"]), sorted(world.list_dir(SETUP + "\\logs")))

    def test_one_that_cannot_be_written_stops_nothing(self):
        log = Log(a_world(held=[LOG]), SETUP)
        log.add("one")
        log.add("two")
        self.assertFalse(log.works)

    def test_a_command_and_what_is_shown(self):
        out = "\n".join("line %d in %s" % (n, PROFILE) for n in range(60))
        world = a_world(runs={PY + " x.py": [3, out]}, keys=["example"])
        both = LoggedWorld(world, Log(world, SETUP))
        both.run([PY, "x.py"], 5, env={"SECRET": "hush"})
        both.say("Hello in " + PROFILE)
        self.assertEqual("example", both.ask("Who?\n[me]"))
        text = logged(world)
        self.assertRegex(text, r"ran %USERPROFILE%\\\S+\\python\.exe x\.py: exit 3\r\n")
        self.assertNotIn("line 19 ", text)
        self.assertIn("line 20 in %USERPROFILE%\r\n", text)
        self.assertIn("said: Hello in %USERPROFILE%\r\n", text)
        self.assertIn("said: [me]", text)
        self.assertNotIn("hush", text)
        self.assertNotIn("example", text)

    def test_facts_are_never_kept(self):
        """`scbridge facts` prints the length and the source of the telemetry passphrase."""
        facts = '{"passphrase": {"found": true, "length": 37, "source": "invented"}}'
        world = a_world(runs={"scbridge facts*": facts})
        both = LoggedWorld(world, Log(world, SETUP))
        ran = both.run([BRIDGE, "facts", "--live", "D:\\LIVE"], 5, changes=False)
        self.assertEqual(facts, ran.out)
        self.assertIn("ran %s facts --live D:\\LIVE: exit 0 (its output is not kept)\r\n" % BRIDGE, logged(world))
        for word in ("37", "invented", "passphrase", "length"):
            self.assertNotIn(word, logged(world))

    def test_a_dry_run_shows_the_lines_and_writes_none(self):
        world = a_world()
        log = Log(world, SETUP, dry=True)
        dry = DryWorld(LoggedWorld(world, log))
        dry.run([PY, "-m", "pip", "show", "Pillow"], 5, changes=False)
        dry.run([PY, "x.py"], 5)
        dry.say("said once")
        log.prune()
        self.assertEqual([], world.changed)
        self.assertEqual(1, world.printed.count("said once"))
        self.assertEqual(1, sum(line.startswith("log: ran ") for line in world.printed))
        self.assertEqual(1, sum(line.startswith("would: run ") for line in world.printed))


if __name__ == "__main__":
    unittest.main()
