#!/usr/bin/env python3
"""The docs that load by themselves stay short, and what they point at is there.

    python tools/test_notes_index.py

An AGENTS.md loads into a session without being asked for (the root's in every session, a folder's
when a file there is read), and SCBOT.md, a role prompt and a sub-agent definition are read whole.
What grows there is paid for in every session, so each has a budget here, in characters. Detail goes
into a file that is opened only when it is needed.

It holds: (a) each of those files within its budget; (b) a budget for every AGENTS.md in the repo;
(c) no CLAUDE.md or CLAUDE.local.md, because one beside an AGENTS.md switches it off [seen
2027-01-01, Claude Code 2.1.356 and 2.1.358]; (d) no `@path` import in an AGENTS.md, which would load
the named file at once; (e) every file an index names exists; (f) reference/BINDINGS.md and MOZA.xml
hold the same rebinds.

"In the repo" is every file git does not ignore, tracked or not, so a new file is seen before it is
added; in an export without .git, every file outside the ignored folders. Standard library only. It
reads and writes nothing of the repo's: EachCheckCanFail puts the faults into a temporary folder.
"""
import fnmatch
import os
import posixpath
import re
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ElementTree
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# The folders git ignores that an index may name all the same (plans, the user's record, what a
# tool writes): they are not in a fresh clone, so nothing is said of a file in one.
IGNORED_ROOTS = (".claude", "dashboard/data", "guide/data", "ffb/data", "deck/data")
# Names an index gives without a folder, of files a tool writes into one of those.
MADE_HERE = {"actions.json"}                 # dashboard/data/rig/

# file or pattern -> (its budget in characters, where its detail goes instead). A file over its
# budget is cut, not given more room.
BUDGETS = {
    "AGENTS.md": (12_500, "reference/<TOPIC>.md"),
    "dashboard/AGENTS.md": (14_500, "dashboard/notes/<topic>.md"),
    "dashboard/screenshots/AGENTS.md": (3_000, "dashboard/screenshots/notes/<topic>.md"),
    "tools/AGENTS.md": (10_000, "tools/notes/<tool>.md"),
    "ffb/AGENTS.md": (7_000, "ffb/notes/<topic>.md"),
    "scsdk/AGENTS.md": (3_500, "scsdk/notes/<topic>.md"),
    "scsdk/bridge/AGENTS.md": (2_500, "scsdk/notes/bridge.md"),
    "videos/AGENTS.md": (3_000, "videos/notes/<topic>.md"),
    "deck/AGENTS.md": (3_000, "deck/notes/<topic>.md"),
    "cockpit/AGENTS.md": (3_000, "cockpit/notes/<topic>.md"),
    "docs/AGENTS.md": (2_500, "tools/notes/pages.md"),
    "guide/AGENTS.md": (1_500, "guide/notes/<topic>.md or tools/notes/guide_<topic>.md"),
    "reference/AGENTS.md": (1_500, "the reference/<TOPIC>.md it is about"),
    "cards/AGENTS.md": (1_500, "reference/CARDS-AND-RIG.md"),
    "diagrams/AGENTS.md": (1_500, "reference/CONTROLS.md or reference/CARDS-AND-RIG.md"),
    "prompts/AGENTS.md": (5_500, "prompts/notes/<TOPIC>.md"),
    "SCBOT.md": (15_500, "prompts/notes/SCBOT-<TOPIC>.md"),
    "prompts/SCBOT-ARCHITECT.md": (7_500, "prompts/notes/ARCHITECT.md"),
    "prompts/SCBOT-DESIGNER.md": (7_500, "prompts/notes/DESIGNER.md"),
    "prompts/SCBOT-WORKER.md": (7_500, "prompts/notes/WORKER.md"),
    "prompts/SCBOT-REVIEWER.md": (7_500, "prompts/notes/REVIEWER.md"),
    "prompts/SCBOT-DASHBOARD.md": (5_500, "prompts/notes/DASHBOARD.md"),
    "prompts/agents/scbot-*.md": (1_700, "the role's prompt, prompts/SCBOT-<ROLE>.md"),
}


def repo_files(root=REPO):
    """The repo-relative paths, with forward slashes, of the files that are in the repo and on disk."""
    try:
        run = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--cached", "--others",
                              "--exclude-standard"], capture_output=True, timeout=60)
        names = {n for n in run.stdout.decode("utf-8", "replace").split("\0") if n}
        if run.returncode == 0 and names:
            return {n for n in names if (root / n).is_file()}
    except (OSError, subprocess.SubprocessError):
        pass
    out = set()
    for folder, folders, files in os.walk(root):
        rel = Path(folder).relative_to(root).as_posix()
        rel = "" if rel == "." else rel + "/"
        folders[:] = [d for d in folders if d not in (".git", "__pycache__") and
                      rel + d not in IGNORED_ROOTS]
        out |= {rel + name for name in files}
    return out


def read(root, name):
    return (root / name).read_bytes().decode("utf-8-sig").replace("\r\n", "\n")


def budgeted(files, budgets):
    """{path: (budget, where detail goes)} for the files there are."""
    return {name: rule for pattern, rule in budgets.items()
            for name in files if name == pattern or ("*" in pattern and
                                                     fnmatch.fnmatchcase(name, pattern))}


def over_budget(root, files, budgets):
    """(a), and a budget whose file is gone."""
    said = ["%s has a budget in BUDGETS and is not in the repo: take its line out" % pattern
            for pattern in budgets if not budgeted(files, {pattern: budgets[pattern]})]
    for name, (most, instead) in sorted(budgeted(files, budgets).items()):
        size = len(read(root, name))
        if size > most:
            said.append("%s has %s characters, %s over its budget of %s. It is loaded or read whole, "
                        "so it holds only what must be known before one knows to look. Move detail to "
                        "%s and leave one line here that says when to open it; don't raise the budget"
                        % (name, format(size, ","), format(size - most, ","), format(most, ","),
                           instead))
    return said


def without_a_budget(files, budgets):
    """(b)"""
    known = budgeted(files, budgets)
    return ["%s loads by itself and has no budget: give it one in BUDGETS (a small folder's is 1,500 to "
            "3,000), and put its detail in %s/notes/<topic>.md" % (name, posixpath.dirname(name) or ".")
            for name in sorted(files) if posixpath.basename(name) == "AGENTS.md" and name not in known]


def old_names(root, files):
    """(c): the names Claude Code reads in place of an AGENTS.md, in the repo or, ignored by git or
    not, on disk beside one."""
    old = {"claude.md", "claude.local.md"}
    found = {name for name in files if posixpath.basename(name).lower() in old}
    for name in files:
        if posixpath.basename(name) == "AGENTS.md":
            folder = posixpath.dirname(name)
            for other in ("CLAUDE.md", "CLAUDE.local.md", ".claude/CLAUDE.md"):
                if (root / folder / other).is_file():
                    found.add(posixpath.join(folder, other))
    return ["%s: Claude Code reads it and then not the AGENTS.md there. Move what it says into AGENTS.md "
            "or the file its index names, and delete it" % name for name in sorted(found)]


def without_code(text):
    """The text with its fenced blocks and code spans taken out: no import is read inside one."""
    text = re.sub(r"(?ms)^[ \t]*(```|~~~).*?^[ \t]*\1[^\n]*$", "", text)
    return re.sub(r"(`+)(?:(?!\n[ \t]*\n).)+?\1", "", text, flags=re.S)


def imports(root, files):
    """(d)"""
    return ["%s imports %s, which loads that file whenever this one loads: name it by its plain path, in "
            "backticks" % (name, found.group(0))
            for name in sorted(files) if posixpath.basename(name) == "AGENTS.md"
            for found in re.finditer(r"(?<![\w`])@[\w.~/\\-]+", without_code(read(root, name)))]


NAME = re.compile(r"[\w./*-]*[\w*-]\.(?:md|py|json|png|svg|xml|toml|txt|cmd|html|ps1|preset|js|css|rs|dll)"
                  r"(?!\w)")
LINK = re.compile(r"\]\(([^)\s]+)\)")


def names_in(text):
    """(line number, file name) for each file an index sends its reader to: every link, every name in
    backticks in a table's row, and every .md name with a folder in it, wherever it stands. A name
    with a placeholder (<topic>) is none."""
    for number, line in enumerate(text.split("\n"), 1):
        for target in LINK.findall(line):
            if "://" not in target and not target.startswith("#"):
                yield number, target.split("#")[0]
        for span in re.findall(r"`([^`]+)`", line):
            for word in span.split():
                if "<" in word or ">" in word or "\\" in word:
                    continue
                for found in NAME.finditer(word):
                    name = found.group(0)
                    if line.startswith("|") or ("/" in name and name.endswith(".md")):
                        yield number, name


def dead_names(root, files, budgets):
    """(e): a name is looked for from the file's own folder, then from the repo's root, letter case
    included; one without a folder may be any file of the repo."""
    bare = {posixpath.basename(name) for name in files} | MADE_HERE
    said = []
    for name in sorted(budgeted(files, budgets)):
        for number, target in names_in(read(root, name)):
            places = [posixpath.normpath(posixpath.join(base, target))
                      for base in (posixpath.dirname(name), "")]
            if any(place == top or place.startswith(top + "/")
                   for place in places for top in IGNORED_ROOTS):
                continue
            if "/" not in target and fnmatch.filter(bare, target):
                continue
            if not any(place in files or ("*" in place and fnmatch.filter(files, place))
                       for place in places):
                said.append("%s, line %d, names %s, which is not in the repo" % (name, number, target))
    return said


def rebinds_of_profile(text):
    """Counter of (input, actionmap, action, mode) for every <rebind> of a profile."""
    return Counter((bind.get("input", ""), group.get("name", ""), action.get("name", ""),
                    bind.get("activationMode", ""))
                   for group in ElementTree.fromstring(text).iter("actionmap")
                   for action in group.iter("action") for bind in action.iter("rebind"))


def rebinds_of_table(text):
    """The same of every table in BINDINGS.md that has an Actionmap and an Action column. A clear is
    `js1_ ` with its space, so what stands in the backticks is taken as it is; the clears' table has
    no Mode column, since a clear names none."""
    rows, heads = Counter(), None
    for line in text.split("\n"):
        if not line.startswith("|"):
            heads = None
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if heads is None:
            heads = cells
        elif {"Actionmap", "Action"} <= set(heads) and set("".join(cells)) - set("-: "):
            row = dict(zip(heads, cells))
            plain = [(re.match(r"`([^`]*)`$", row.get(key, "")) or [None, row.get(key, "")])[1]
                     for key in (heads[0], "Actionmap", "Action")]
            rows[tuple(plain) + (row.get("Mode", "").strip("`"),)] += 1
    return rows


def unlike(profile, table):
    """(f)"""
    def shown(rebind):
        return "`%s` in %s / %s, mode %s" % (rebind[:3] + (rebind[3] or "not named",))
    have, told = rebinds_of_profile(profile), rebinds_of_table(table)
    return (["in MOZA.xml and not in reference/BINDINGS.md: " + shown(r) for r in sorted((have - told).elements())]
            + ["in reference/BINDINGS.md and not in MOZA.xml: " + shown(r)
               for r in sorted((told - have).elements())])


class TheShortDocs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = repo_files()

    def none(self, said):
        self.assertEqual(said, [], "\n" + "\n".join(said))

    def test_the_list_of_files_is_the_repos(self):
        self.assertGreater(len(self.files), 300)
        self.assertLessEqual({"AGENTS.md", "MOZA.xml", "reference/BINDINGS.md", "SCBOT.md"}, self.files)

    def test_each_always_loaded_file_is_within_its_budget(self):
        self.none(over_budget(REPO, self.files, BUDGETS))

    def test_each_agents_md_has_a_budget(self):
        self.none(without_a_budget(self.files, BUDGETS))

    def test_no_claude_md_switches_an_agents_md_off(self):
        self.none(old_names(REPO, self.files))

    def test_no_agents_md_imports_a_file(self):
        self.none(imports(REPO, self.files))

    def test_each_file_an_index_names_exists(self):
        names = sum(1 for name in budgeted(self.files, BUDGETS) for _ in names_in(read(REPO, name)))
        self.assertGreater(names, 200, "the indexes' names are not being read")
        self.none(dead_names(REPO, self.files, BUDGETS))

    def test_the_bindings_table_and_the_profile_hold_the_same_rebinds(self):
        profile, table = read(REPO, "MOZA.xml"), read(REPO, "reference/BINDINGS.md")
        self.assertGreater(sum(rebinds_of_profile(profile).values()), 100)
        self.none(unlike(profile, table))


class EachCheckCanFail(unittest.TestCase):
    """Each check on a small folder that is right, then with one fault at a time."""

    TABLE = ("# Bindings\n\n| Input | Control | Actionmap | Action | In-game label | Mode |\n"
             "| --- | --- | --- | --- | --- | --- |\n"
             "| `js2_button5` | NAV | `movement` | `v_cycle` | Cycle | press |\n"
             "| `js1_y` | stick | `movement` | `v_pitch` | Pitch |  |\n\n"
             "| Clear | Actionmap | Action | In-game label | Empties |\n| --- | --- | --- | --- | --- |\n"
             "| `js1_ ` | `rover` | `v_horn` | Horn | `js1_button8` |\n\n"
             "| Subsection | File |\n| --- | --- |\n| Movement | `x.md` |\n")
    PROFILE = ('<ActionMaps><actionmap name="movement"><action name="v_cycle"><rebind input="js2_button5" '
               'activationMode="press"/></action><action name="v_pitch"><rebind input="js1_y"/></action>'
               '</actionmap><actionmap name="rover"><action name="v_horn"><rebind input="js1_ "/></action>'
               '</actionmap></ActionMaps>')
    BUDGETS = {"AGENTS.md": (400, "reference/<TOPIC>.md"), "part/AGENTS.md": (200, "part/notes/<topic>.md"),
               "defs/a-*.md": (50, "the prompt")}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "repo"
        self.put("AGENTS.md", "# Root\n\nStart with `@START.md`; mail a" + "@" + "b.example.\n\n```\n@in/a/fence.md\n"
                              "```\n\n| File | When |\n| --- | --- |\n| `reference/ONE.md` | a `tool.py` change |\n"
                              "| `part/notes/two.md`, `<topic>.md` | `.claude/plan/PLAN.md` |\n")
        self.put("part/AGENTS.md", "# Part\n\nSee [the root](../AGENTS.md) and `notes/two.md`.\n")
        for name in ("reference/ONE.md", "part/notes/two.md", "tools/tool.py", "defs/a-1.md"):
            self.put(name, "x\n")

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def add(self, name, text):
        self.put(name, read(self.root, name) + text)

    def said(self):
        files = repo_files(self.root)
        return (over_budget(self.root, files, self.BUDGETS) + without_a_budget(files, self.BUDGETS)
                + old_names(self.root, files) + imports(self.root, files)
                + dead_names(self.root, files, self.BUDGETS))

    def one(self, *parts):
        said = self.said()
        self.assertEqual(len(said), 1, said)
        for part in parts:
            self.assertIn(part, said[0])

    def test_a_right_folder_passes(self):
        self.assertEqual(self.said(), [])
        self.assertEqual(unlike(self.PROFILE, self.TABLE), [])

    def test_a_file_over_its_budget(self):
        text = read(self.root, "part/AGENTS.md")
        self.put("part/AGENTS.md", (text + "\u2191" * (200 - len(text) - 1) + "\n").replace("\n", "\r\n"))
        self.assertEqual(self.said(), [])        # exactly at it: characters, not bytes, whatever the line ends
        self.add("part/AGENTS.md", "x")
        self.one("part/AGENTS.md has 201 characters, 1 over its budget of 200", "part/notes/<topic>.md")

    def test_a_file_of_a_pattern_over_its_budget(self):
        self.put("defs/a-2.md", "x" * 51)
        self.one("defs/a-2.md has 51 characters")

    def test_a_budget_with_no_file(self):
        (self.root / "defs/a-1.md").unlink()
        self.one("defs/a-*.md has a budget in BUDGETS and is not in the repo")

    def test_an_agents_md_with_no_budget(self):
        self.put("new/AGENTS.md", "# New\n")
        self.one("new/AGENTS.md loads by itself and has no budget")

    def test_an_old_name_beside_an_agents_md_or_anywhere(self):
        for name in ("CLAUDE.md", "part/CLAUDE.local.md", ".claude/CLAUDE.md", "part/notes/CLAUDE.md"):
            with self.subTest(name=name):
                self.put(name, "old\n")
                self.one(name + ": Claude Code reads it")
                (self.root / name).unlink()

    def test_an_import(self):
        for text in ("@reference/ONE.md\n", "See @reference/ONE.md.\n", "(@~/notes.md)\n"):
            with self.subTest(text=text):
                before = read(self.root, "part/AGENTS.md")
                self.add("part/AGENTS.md", text)
                self.one("part/AGENTS.md imports @")
                self.put("part/AGENTS.md", before)

    def test_a_name_with_no_file(self):
        for text, name in (("[gone](notes/gone.md)\n", "notes/gone.md"), ("In `notes/three.md`.\n", "notes/three.md"),
                           ("| `tol.py` | x |\n", "tol.py"), ("| `python tools/tol.py run` | x |\n", "tools/tol.py"),
                           ("| `notes/Two.md` | x |\n", "notes/Two.md"), ("| `notes/b-*.md` | x |\n", "notes/b-*.md")):
            with self.subTest(text=text):
                before = read(self.root, "part/AGENTS.md")
                self.add("part/AGENTS.md", text)
                self.one("part/AGENTS.md, line 4, names %s, which" % name)
                self.put("part/AGENTS.md", before)

    def test_a_rebind_that_differs(self):
        press, clear = ' activationMode="press"', 'input="js1_ "'
        for profile, table, lines in (
                (self.PROFILE.replace(press, ""), self.TABLE, 2),                          # its mode
                (self.PROFILE.replace("js1_y", "js1_x"), self.TABLE, 2),                   # its input
                (self.PROFILE.replace('"rover"', '"vehicle"'), self.TABLE, 2),             # its actionmap
                (self.PROFILE.replace("v_pitch", "v_roll"), self.TABLE, 2),                # its action
                (self.PROFILE.replace(clear, 'input="js1_"'), self.TABLE, 2),              # a clear without its space
                (self.PROFILE.replace(clear, clear + press), self.TABLE, 2),               # a mode on a clear
                (self.PROFILE, self.TABLE.replace("| `js1_y` | stick | `movement` | `v_pitch` | Pitch |  |\n", ""), 1),
                (self.PROFILE, self.TABLE + self.TABLE, 3),                                # each row twice
                (self.PROFILE.replace('<rebind input="js1_y"/>', ""), self.TABLE, 1)):
            said = unlike(profile, table)
            self.assertEqual(len(said), lines, said)


if __name__ == "__main__":
    unittest.main()
