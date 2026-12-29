"""Tests for tools/scinstall/screens.py: every word the installer shows (plan T1194, R9).

    python tools/test_install_screens.py

`install_fixture/screens/` holds the plan's own texts (sections 7, 8 and 9), copied from it with their
`<...>` places: a file a screen, and `sentences.txt`, one line a sentence. A test fills the places in, renders the
same screen and compares the words, and every line that had no place and fits the width. A text the plan does not
give is in `NOT_IN_PLAN`, and nothing else may be missing here. `sentences.txt` also holds the three texts for a PC
with an AB9 and no AB6, whose words are plan T1220's (stage S4).
"""
import re
import unittest

from install_test_support import FIXTURE
from scinstall import screens
from scinstall.screens import TEXTS, WIDTH, render

SCREENS = FIXTURE / "screens"
HOME = "%USERPROFILE%\\AppData\\Local\\Programs\\starcitizen-moza-hotas"
LOG = "%USERPROFILE%\\AppData\\Local\\starcitizen-moza-hotas\\setup\\logs\\setup-20261228-101112.log"
LIVE = "C:\\Program Files\\Roberts Space Industries\\StarCitizen\\LIVE"
TOOLS = "Rust, Protobuf and Microsoft's C++ build tools"


def plan(name):
    return (SCREENS / (name + ".txt")).read_text(encoding="ascii").rstrip("\n")


def sentences():
    return dict(line.split(": ", 1) for line in plan("sentences").split("\n"))


def words(text):
    return text.split()


class Rendered:
    """`render`, and the ids it was asked for: what no test asks for is not compared with the plan."""

    seen = set()

    def __call__(self, text_id, **fields):
        self.seen.add(text_id)
        return render(text_id, **fields)

    def text(self, text_id):
        self.seen.add(text_id)
        return TEXTS[text_id]


show = Rendered()


class Screens(unittest.TestCase):
    maxDiff = None

    def same(self, name, shown, *filled, moved=()):
        """`shown` has the words of the plan's screen with each (place, value) of `filled` put in, and each
        line of the plan that fits and has no place, its blanks aside; not the lines of `moved`, which a value
        in the line above pushes along."""
        text = plan(name)
        for place, value in filled:
            self.assertIn(place, text)
            text = text.replace(place, value)
        self.assertEqual(words(text), words(shown))
        lines = [words(line) for line in shown.split("\n")]
        for line in plan(name).split("\n"):
            if len(line) <= WIDTH and not re.search(r"[<>]", line) and line in text.split("\n") \
                    and line.strip() not in moved:
                self.assertIn(words(line), lines)
        self.fits(shown)

    def fits(self, shown):
        for line in shown.split("\n"):
            self.assertTrue(len(line) <= WIDTH or " " not in line.strip(), "%d: %s" % (len(line), line))
            self.assertEqual(line, line.rstrip())
            self.assertTrue(line.isascii(), line)

    def test_W1(self):
        shown = show("W1")
        self.same("W1", shown)
        self.assertEqual({22}, {re.match(r"  \d\. \S+(?: \S+)* {2,}", line).end() for line in shown.split("\n")[1:5]})

    def test_W2(self):
        shown = [show("W2.windows", name="Windows 11", bits=64), show("W2.python", version="3.15.3"),
                 show("W2.game", channel="LIVE", folder="C:\\...\\LIVE"),
                 "  " + show("W2.moza", ab6=show.text("W2.moza.yes"), mtq=show.text("W2.moza.no")),
                 show("W2.browser", name="Microsoft Edge"), show("W2.disk", drive="C:", free=140),
                 show("W2.game_closed.no", steps=show.text("W2.game_closed.two"))]
        self.same("W2", "\n".join(shown))
        self.assertEqual({42}, {line.index("ok") for line in shown if line.endswith("ok")})
        self.assertEqual(WIDTH, len(shown[-1]))

    def test_Q1(self):
        self.same("Q1", show("Q1", note1=show.text("Q1.no_ab6"), note4=show.text("Q1.no_mtq"), default="2 3"),
                  ("<for a MOZA AB6 or AB9: no AB6 was seen on this PC>",
                   "for a MOZA AB6 or AB9: no AB6 was seen on this PC"),
                  ("<for the MHG + AB6 + MTQ: no MTQ was seen on this PC>",
                   "for the MHG + AB6 + MTQ: no MTQ was seen on this PC"), ("<2 3>", "2 3"))
        self.assertIn("\n  1. Force feedback\n", render("Q1", note1="", note4="", default="1 2 3 4"))

    def test_Q2(self):
        places = [("LIVE", LIVE), ("PTU", "D:\\RSI\\StarCitizen\\PTU")]
        self.assertEqual(plan("Q2"), show("Q2", places=screens.places_list(places)))

    def test_Q3(self):
        for name in ("head", "three", "rust", "protoc", "cpp", "total", "yes", "no", "without_ffb", "without_dashboard",
                     "default"):
            show.text("Q3." + name)
        whole = "<the dashboard works without ship readings / force feedback\n     cannot work without it, so I will " \
                "leave force feedback out>"
        moved = ("this setup again any time to add it.",)
        self.same("Q3", screens.bridge_question(("rust", "protoc", "cpp"), "6 GB", "5 to 40", True),
                  (whole, "force feedback cannot work without it, so I will leave force feedback out"),
                  ("<Y when force feedback is chosen, else N>", "Y"), moved=moved)
        self.same("Q3", screens.bridge_question(("rust", "protoc", "cpp"), "6 GB", "5 to 40", False),
                  (whole, "the dashboard works without ship readings"),
                  ("<Y when force feedback is chosen, else N>", "N"), moved=moved)

    def test_Q3_with_tools_that_are_there(self):
        shown = screens.bridge_question(("protoc",), "510 MB", "2 to 10", True)
        self.assertIn("needs one free tool:", shown)
        self.assertNotIn("Rust  ", shown)
        self.assertNotIn("Microsoft", shown)
        self.fits(shown)
        shown = screens.bridge_question((), None, None, False)
        self.assertNotIn("license", shown)
        self.assertIn("on this PC already", shown)
        self.fits(shown)

    def test_S9(self):
        self.assertEqual(plan("S9"), show("S9"))

    def test_Q4(self):
        place = "<the dashboard's service / force feedback>"
        moved = ("in to Windows? It waits quietly until the game runs, with your ordinary", "rights. [Y/n]")
        self.same("Q4", show("Q4", what=show.text("Q4.dashboard")), (place, "the dashboard's service"),
                  moved=moved)
        self.same("Q4", show("Q4", what=show.text("Q4.ffb")), (place, "force feedback"), moved=moved)

    def test_W3(self):
        shown = [show("W3.head"), show("W3.home", home=HOME), show("W3.home_other"), show("W3.live"),
                 show("W3.tools", tools=TOOLS), show("W3.dashboard", signin=show.text("W3.signin")), show("W3.guide"),
                 show("W3.bindings"), show("W3.sum", disk="6 GB", minutes="10 to 45"), show("W3.start")]
        self.same("W3", "\n".join(shown), ("C:\\Users\\<you>", "%USERPROFILE%"))
        self.assertIn("\n    .\\Install.cmd -Home \"D:\\Folder\")", shown[2])

    def test_W5(self):
        shown = [show("W5.head", count=show.text("W5.three")), ""]
        shown += [show("W5." + item, mark=" ") for item in ("telemetry", "cockpit", "bindings")]
        shown += ["", show("W5.joystick")]
        self.assertEqual(plan("W5"), "\n".join(shown))
        self.assertTrue(render("W5.cockpit", mark="x").startswith(" [x] In MOZA Cockpit"))
        self.assertEqual(TEXTS["W5.cockpit"].replace("AB6", "AB9"), TEXTS["W5.cockpit.ab9"])

    def test_W6(self):
        shown = [show("W6.head"), show("W6.ffb", what=show.text("W6.ffb.telemetry")),
                 show("W6.dashboard", address="http://127.0.0.1:47826/", signin=show.text("W6.dashboard.signin")),
                 show("W6.guide"), show("W6.bindings"), show("W6.delete"), show("W6.tail"), show("W6.guides", home=HOME),
                 show("W6.log", log=LOG), show("W6.close")]
        self.same("W6", "\n".join(shown), ("<home>", HOME), ("<path of the log>", LOG))
        self.assertIn("\n" + LOG + "\n", "\n".join(shown))

    def test_R1(self):
        home = screens.short_path(HOME.replace("%USERPROFILE%", "C:\\Users\\example"), 32)
        self.assertEqual(plan("R1"), show("R1", parts="SC Dashboard, SC Guide", date="Dec 28", home=home,
                                          update="\n" + show("R1.update")))

    def test_every_sentence(self):
        without = "the dashboard works without ship readings"
        cases = {
            "S1": (("<what>", "what", "Windows 10, build 18363, 64-bit"),), "S2": (),
            "W0": (("<program>", "program", "Python"), ("<official address>", "address", "python.org/downloads")),
            "S3": (("<host>", "host", "static.rust-lang.org"),),
            "S4": (("<n>", "need", 8), ("<drive>", "drive", "C:"), ("<m>", "free", 3), ("<other drive>", "other", "D:")),
            "S5": (("<what the parts do without it>", "without", without),), "S6": (),
            "S7": (("<file>", "file", "C:\\Games Folder\\scbridge.exe"),), "S8": (),
            "S10": (("<path>", "path", "C:\\Users\\example\\Some Folder"),),
            "S12": (("<step>", "step", "Building SC Guide"), ("<the command's last line>", "line", "no room")),
            "W2.moza.ab9": (("<seen>", "ab9", show.text("W2.moza.yes")), ("<not seen>", "mtq", show.text("W2.moza.no"))),
            "W5.cockpit.ab9": (("<mark>", "mark", "x"),),
            "S13": (), "Q5": (("<SC Dashboard and SC Guide>", "what", show.text("Q5.both")),),
            "W4.step": (("3/9", None, "3/9"), ("Building", None, "Building")), "W4.skipped": (("<why>", "why", "no"),),
            "again.unfinished": (("<date>", "date", "Dec 28"),),
            "ask.again": (("...", "choices", "Y, N"),), "again.newer": (), "again.kept_yours": (), "W4.building": (),
        }
        given = {"W4.step": {"number": 3, "total": 9, "step": show.text("step.B4")},
                 "W4.building": {"done": 57, "total": 130, "time": "2 min 10 s"},
                 "again.newer": {"new": "Dec 28", "old": "Dec 20"}, "again.kept_yours": {"name": "MOZA.xml"}}
        texts = sentences()
        for text_id, text in texts.items():
            with self.subTest(text_id):
                if text_id == "S11":
                    start = text.replace("<folder>", "C:\\Games").split(" <")[0]
                    self.assertEqual("I cannot write to C:\\Games.", start)
                    for one, way in (("home", "choose another with -Home."),
                                     ("game", "copy MOZA.xml there yourself: Explorer will ask for permission.")):
                        self.assertIn(": %s>" % way, text)
                        shown = show("S11." + one, folder="C:\\Games")
                        self.assertEqual(words("%s %s" % (start, way[0].upper() + way[1:])), words(shown))
                        self.fits(shown)
                    continue
                fields = dict(given.get(text_id, {}))
                for place, name, value in cases.get(text_id, ()):
                    self.assertIn(place, text)
                    text = text.replace(place, str(value))
                    if name:
                        fields[name] = value
                if text_id == "again.newer":
                    text = text.replace("<date>", "Dec 28", 1).replace("<date>", "Dec 20", 1)
                shown = show(text_id, **fields)
                self.assertEqual(words(text), words(shown.rstrip(".") if text_id == "again.clone" else shown))
                self.fits(shown)

    def test_zz_nothing_is_missing(self):
        """Every text is compared with the plan above, or is named as one the plan does not give. It counts
        what the other tests of this class rendered, so it runs last (by its name) and not alone."""
        self.assertEqual(set(TEXTS), Rendered.seen | screens.NOT_IN_PLAN)
        self.assertEqual(set(), Rendered.seen & screens.NOT_IN_PLAN)

    def test_every_text_fits_and_is_ascii(self):
        fill = {"home": HOME, "log": LOG, "folder": HOME, "path": HOME, "file": HOME, "places": "  1. LIVE   " + LIVE,
                "version": "1.100.1", "mark": " ", "update": "", "note1": TEXTS["Q1.no_ab6"], "note4": TEXTS["Q1.no_mtq"]}
        for text_id in TEXTS:
            with self.subTest(text_id):
                text = render(text_id, **{f: fill.get(f, "word word") for f in screens.fields_of(text_id)})
                if text_id == "Q2":                      # a path with blanks in it, longer than no line
                    text = text.replace(LIVE, "path")
                self.fits(text)


class Renderer(unittest.TestCase):
    def test_a_missing_field_is_refused(self):
        with self.assertRaises(screens.WrongFields):
            render("S4", need=8, drive="C:", free=3)
        with self.assertRaises(screens.WrongFields):
            render("S4", need=8, drive="C:", free=3, other=None)

    def test_a_field_the_text_does_not_have_is_refused(self):
        with self.assertRaises(screens.WrongFields):
            render("S2", what="x")

    def test_an_unknown_text(self):
        with self.assertRaises(KeyError):
            render("S99")

    def test_a_value_is_not_read_as_a_field(self):
        self.assertIn("{home}", render("W4.skipped", why="{home}"))

    def test_a_long_line_goes_on_under_its_own_text(self):
        lines = render("Q3.no", without=TEXTS["Q3.without_ffb"]).split("\n")
        self.assertTrue(lines[0].startswith("  N  not now: "))
        self.assertTrue(all(line.startswith("     ") and line[5] != " " for line in lines[1:]))
        lines = render("W6.ffb", what="one thing and another thing and " * 3).split("\n")
        self.assertTrue(all(line.startswith(" " * 19) and line[19] != " " for line in lines[1:]))

    def test_a_path_is_never_cut(self):
        path = "C:\\Some Folder With Blanks\\" + "x" * 40 + " y\\LIVE"
        lines = render("S11.home", folder=path).split("\n")
        self.assertTrue(any(path in line for line in lines), lines)

    def test_a_line_of_exactly_the_width_stays_whole(self):
        for length, count in ((WIDTH - 1, 1), (WIDTH, 1), (WIDTH + 1, 2)):
            why = ("word " * 30)[:length - len("skipped: ") - 1] + "x"
            why = why.replace(" x", "xx")
            self.assertEqual(count, len(render("W4.skipped", why=why).split("\n")), length)

    def test_the_short_path(self):
        self.assertEqual("C:\\...\\LIVE", screens.short_path(LIVE, 18))
        self.assertEqual("D:\\SC\\LIVE", screens.short_path("D:\\SC\\LIVE", 18))


if __name__ == "__main__":
    unittest.main()
