"""Tests for SC Guide's store (stage J1): tools/scguide/text.py, user.py and dashplan.py, on the invented
store in tools/scguide_fixture/user/, its ids index tools/scguide_fixture/user_ids.json and its schema-1
twin tools/scguide_fixture/user_schema1/state.json (no real lot, place, ship or player: keep it so).

Run: python -m unittest discover -s tools -p "test_guide_user.py"   (light: no archive, no browser)

The class DashPlanEqualsGameplan imports tools/gameplan.py to prove R-D1; it goes at the cutover, with
gameplan.py (plan section 7.1).
"""

import copy
import datetime
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

from scguide import dashplan, text as T, user  # noqa: E402

FIX = TOOLS / "scguide_fixture"
STORE = FIX / "user"
S1 = FIX / "user_schema1" / "state.json"
IDS = {k: v for k, v in json.loads((FIX / "user_ids.json").read_text(encoding="utf-8")).items() if not k.startswith("_")}
NOW = datetime.datetime(2027, 1, 10, 12, 0, 0)


def exists(link):
    return link in IDS


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def dump(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def tree_bytes(folder):
    folder = Path(folder)
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()} if folder.exists() else {}


def js_value(data):
    """The value an app data script hands over: SCG.put("name", JSON.parse("...")). The literal is a JSON string."""
    s = data.decode("ascii")
    assert s.startswith("SCG.put(") and s.endswith("));\n"), s[:40]
    name, rest = s[len("SCG.put("):].split(", JSON.parse(", 1)
    return json.loads(name), json.loads(json.loads(rest[:-len("));\n")]))


class Sandbox(unittest.TestCase):
    """A copy of the fixture store under a temporary data folder, and a plan.json path."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scg-user-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        shutil.copytree(STORE, self.tmp / "data" / "user")
        self.paths = user.Paths(self.tmp / "data", plan_out=self.tmp / "plan.json")
        self.lines = []

    def build(self, now=NOW):
        self.lines = []
        return user.build(self.paths, IDS, now=now, out=self.lines.append)

    def check(self):
        self.lines = []
        return user.check(self.paths, IDS, out=self.lines.append)

    def edit(self, rel, fn):
        p = self.paths.user / rel
        obj = load(p)
        fn(obj)
        dump(p, obj)

    def status(self):
        return js_value(self.paths.status.read_bytes())[1]


# ====================================================================== the text compiler
class Text(unittest.TestCase):

    def test_the_three_forms_compile_to_the_plans_tokens(self):
        toks = T.fill_names(T.compile_text("plain **bold** {seen: log} [[ore:ferrite]]", exists), IDS.get)
        self.assertEqual(toks, ["plain ", ["b", "bold"], " ", ["m", "seen", "log"], " ", ["l", "ore:ferrite", "Ferrite"]])

    def test_link_words_and_a_mark_without_detail(self):
        self.assertEqual(T.compile_text("[[ore:ferrite|the ore]] {you}", exists),
                         [["l", "ore:ferrite", "the ore"], " ", ["m", "you"]])

    def test_backslash_makes_braces_brackets_stars_literal(self):
        self.assertEqual(T.compile_text(r"\{ \} \[\[x\]\] \*\* \\ \n", exists), ["{ } [[x]] ** \\ \\n"])

    def test_a_marks_detail_holds_an_escaped_closing_brace(self):
        self.assertEqual(T.compile_text(r"{seen: a\}b}", exists), [["m", "seen", "a}b"]])

    def test_an_unescaped_closing_brace_after_a_mark_fails(self):
        # {seen: a}b} would end the mark at the first brace and leave a stray one: a fault, not "b}" shown.
        with self.assertRaisesRegex(T.TextError, "closing brace with no mark open"):
            T.compile_text("{seen: a}b}", exists)

    def test_faults(self):
        cases = {
            "{told: Dec 3}": "unknown kind",
            "{seen: log": "not closed",
            "**bold": "not closed",
            "[[ore:ferrite": "not closed",
            "a ]] b": "no link open",
            "{seen: [[ore:ferrite]]}": "inside a mark",
            "**a {seen} b**": "inside a bold",
            "[[ferrite]]": "an address is kind:id",
            "[[rock:ferrite]]": "an address is kind:id",
            "[[ore:nope]]": "no record",
            "[[ore:Ferrite]]": "no record",                 # ids are matched exactly, case included
            "<img src=x onerror=alert(1)>": "markup",
            "<script>alert(1)</script>": "markup",
            "a </b> b": "markup",
            "{seen:}": "no detail",
            "[[ore:ferrite|]]": "no words",
        }
        for s, msg in cases.items():
            with self.subTest(s=s), self.assertRaisesRegex(T.TextError, msg):
                T.compile_text(s, exists)

    def test_a_less_than_sign_before_no_letter_is_text(self):
        self.assertEqual(T.compile_text("a < b, <3", exists), ["a < b, <3"])

    def test_plain_text_takes_none_of_the_forms(self):
        T.check_plain("Mine Ferrite at 600 or better (seen).")
        for s in ("a [[ore:ferrite]]", "a **b**", "{seen}", "x } y", "<b>x</b>", "a ]] b", " "):
            with self.subTest(s=s), self.assertRaises(T.TextError):
                T.check_plain(s)

    def test_words(self):
        toks = T.compile_text("A **b** {seen: log} [[ore:ferrite|c]]", exists)
        self.assertEqual(T.words(toks), "A b c")
        self.assertEqual(T.words(toks, marks=True), "A b seen log c")


class Blocks(unittest.TestCase):

    def ctx(self):
        return T.BlockContext(exists, {"haul"}, {"sample.png"})

    def test_every_block_compiles(self):
        ctx = self.ctx()
        blocks = [{"p": "a"}, {"h": "b"}, {"list": ["c"]}, {"steps": ["d"]},
                  {"table": {"head": ["x", "y"], "rows": [["1", "?"]]}}, {"img": "img/sample.png", "alt": "e"},
                  {"ask": "f [[ore:ferrite]]"}, {"live": "needs", "objective": "haul"},
                  {"live": "needs", "blueprints": ["bp:bp_craft_exmp_rifle_01"]},
                  {"live": "standing", "ladder": "ladder:guild_standing"}, {"live": "reach"}]
        out = T.compile_blocks(blocks, ctx, "b")
        self.assertEqual(out[0], {"p": ["a"]})
        self.assertEqual(out[4], {"table": {"head": [["x"], ["y"]], "rows": [[["1"], ["?"]]]}})
        self.assertEqual(out[7], {"live": "needs", "objective": "haul"})
        self.assertEqual(len(ctx.asks), 1)
        self.assertIn("ore:ferrite", ctx.links)
        self.assertIn("ladder:guild_standing", ctx.links)

    def test_block_faults(self):
        cases = [
            ({"quote": "x"}, "unknown block"),
            ({"p": "a", "h": "b"}, "exactly one type key"),
            ({"p": "a", "style": "x"}, "unknown key"),
            ({"p": ""}, "empty text"),
            ({"list": []}, "at least one"),
            ({"table": {"head": ["a", "b"], "rows": [["1"]]}}, "2 cells"),
            ({"table": {"head": ["a"], "rows": [[""]]}}, "empty text"),
            ({"img": "img/missing.png", "alt": "x"}, "no picture"),
            ({"img": "../state.json", "alt": "x"}, "a picture is img/"),
            ({"img": "img/sample.png"}, "alt text"),
            ({"live": "prices"}, "unknown live table"),
            ({"live": "needs", "objective": "nope"}, "no objective"),
            ({"live": "needs"}, "takes one of"),
            ({"live": "standing", "ladder": "ore:ferrite"}, "takes a ladder"),
            ({"live": "reach", "ladder": "ladder:guild_standing"}, "no parameters"),
            ({"live": "reach", "giver": "giver:shady_giver"}, "unknown key"),
        ]
        for b, msg in cases:
            with self.subTest(b=b), self.assertRaisesRegex(T.TextError, msg):
                T.compile_block(b, self.ctx(), "b[0]")


# ====================================================================== the store as written
class FixtureStore(unittest.TestCase):

    def setUp(self):
        faults, self.comp = user.check_store(user.read_store(STORE), IDS)
        self.assertEqual(faults, [])
        self.u = user.user_value(self.comp)

    def test_overlay(self):
        ov = self.u["overlay"]
        fe = ov["ore:ferrite"]
        self.assertEqual(len(fe["owned"]), 4)
        self.assertEqual(fe["refining"][0]["ready_at"], "2027-01-10T14:30:00-08:00")
        self.assertIn(["plan:rifle", "The Example Rifle"], fe["planned"])
        self.assertIn("objective:haul", [p[0] for p in fe["planned"]])
        self.assertEqual([n[0] for n in fe["noted"]], ["note:n-mining-2"])      # the superseded note is not shown
        self.assertIn(["entry:j-20270109-1", T.words(T.fill_names(T.compile_text(
            "Two runs in the [[ship:exmp_digger]], **+100,000**; the balance 123,456.", exists), IDS.get))], fe["written"])
        self.assertTrue(ov["place:home_port"]["home"])
        self.assertIn(["ship:exmp_hauler", "Example Hauler"], ov["place:home_port"]["here"])
        self.assertEqual(ov["ladder:guild_standing"]["standing"], {"value": 120, "goal_rank": "Contractor"})
        self.assertTrue(ov["giver:shady_giver"]["rejected"])
        self.assertEqual(ov["bp:bp_craft_exmp_rifle_01"]["owned"][0]["what"], "blueprint")
        self.assertEqual(ov["contract:guild_job_01"]["awarded"], [["bp:bp_craft_exmp_rifle_01", "Example Rifle"]])
        self.assertEqual(ov["ship_item:powr_exmp_s01_spark"]["fitted"],
                         [{"on": ["ship:exmp_hauler", "Example Hauler"], "crafted": True}])
        self.assertTrue(ov["method:fast_careful"]["dashboard"])
        self.assertIn("written", ov["objective:craft"])                       # store records are linked both ways too

    def test_now(self):
        now = self.u["now"]
        self.assertEqual(now["objective"], "haul")
        self.assertEqual([e["id"] for e in now["latest"]], ["j-20270110-1", "j-20270109-2", "j-20270109-1"])
        self.assertEqual([a["in"] for a in now["asks"]], ["entry:j-20270109-2", "plan:rifle"])
        self.assertEqual(now["orders"][0]["station"], ["place:far_station", "Far Station"])

    def test_needs_count_by_the_dashboards_rule(self):
        needs = {(n["ore"][0], n.get("min_quality")): n for n in self.u["objectives"][0]["needs"]}
        self.assertEqual(needs[("ore:ferrite", 600)]["held_scu"], "0.80")
        self.assertEqual(needs[("ore:ferrite", 800)]["held_scu"], "0.00")
        self.assertEqual(needs[("ore:glimmer", None)]["held_scu"], "2.58")
        self.assertEqual([l["counts"] for l in needs[("ore:ferrite", 800)]["lots"]], ["below", "below", "unread", "unknown"])

    def test_every_link_carries_its_name(self):
        def links(x):
            if isinstance(x, list):
                if x and x[0] == "l":
                    yield x
                else:
                    for v in x:
                        yield from links(v)
            elif isinstance(x, dict):
                for v in x.values():
                    yield from links(v)
        files = user.app_files(self.comp)
        seen = 0
        for name, data in files.items():
            for t in links(js_value(data)[1]):
                self.assertEqual(len(t), 3, (name, t))
                self.assertTrue(t[2])
                seen += 1
        self.assertGreater(seen, 10)

    def test_app_files_are_ascii_classic_scripts(self):
        files = user.app_files(self.comp)
        self.assertEqual(sorted(files), ["journal.2026-12.js", "journal.2027-01.js", "notes.js", "plans.js", "user.js"])
        for name, data in files.items():
            self.assertEqual(js_value(data)[0], name[:-3])
            data.decode("ascii")
            self.assertNotIn(b"<", data)

    def test_search_rows(self):
        rows = {(r[0], r[1]): r for r in user.search_rows(self.comp)}
        self.assertIn(("entry", "j-20270109-1"), rows)
        self.assertIn("Ferrite", rows[("entry", "j-20270109-1")][3])
        self.assertNotIn(("note", "n-mining-1"), rows)
        self.assertIn(("objective", "haul"), rows)


# ====================================================================== R-J1
class FactsFromStateAlone(Sandbox):

    def test_r_j1_texts_never_move_a_fact(self):
        self.assertEqual(self.build(), 0)
        before = js_value((self.paths.app / "user.js").read_bytes())[1]
        # every text says other figures: a lot, a balance, a ship somewhere else
        self.edit("journal/2027/2027-01-09.json", lambda d: d["entries"][0]["body"].append(
            {"p": "Balance 999,999; 50 SCU of [[ore:ferrite]] at q1000 at [[place:far_station]]; the [[ship:exmp_hauler]] at Field One."}))
        self.edit("plans/rifle.json", lambda d: d["blocks"].append({"p": "Holding 9 SCU of [[ore:glimmer]]."}))
        self.assertEqual(self.build(), 0)
        after = js_value((self.paths.app / "user.js").read_bytes())[1]
        for k in ("balance", "hangar", "objectives"):
            self.assertEqual(before[k], after[k], k)
        # and a fact moves only with state.json
        self.edit("state.json", lambda s: s["lots"][0].update(scu="0.90"))
        self.assertEqual(self.build(), 0)
        moved = js_value((self.paths.app / "user.js").read_bytes())[1]
        self.assertEqual(moved["hangar"]["lots"][0]["scu"], "0.90")
        self.assertEqual(moved["objectives"][0]["needs"][0]["held_scu"], "0.90")

    def test_the_hangar_reads_the_state_only(self):
        state = load(STORE / "state.json")
        h = user.hangar(state, lambda l: IDS.get(l))
        self.assertEqual(h["ships"][0]["at"], ["place:home_port", "Home Port"])
        self.assertEqual(h["lots"][2]["scu"], "not read")


# ====================================================================== R-J2 to R-J4: one fault per rule
FAULTS = [
    # (name, file, the change, words the fault must hold)
    ("unknown block", "journal/2027/2027-01-09.json",
     lambda d: d["entries"][0]["body"].append({"quote": "x"}), ["journal/2027/2027-01-09.json", "j-20270109-1", "unknown block"]),
    ("unknown mark kind", "journal/2027/2027-01-09.json",
     lambda d: d["entries"][1].update(title="Kept {told: Dec 3}"), ["j-20270109-2", "unknown kind"]),
    ("markup", "journal/2027/2027-01-10.json",
     lambda d: d["entries"][0]["body"].append({"p": "<img src=x onerror=alert(1)>"}), ["j-20270110-1", "markup"]),
    ("markup in a plain field", "state.json",
     lambda s: s["objectives"][1].update(title="<b>Craft</b>"), ["state.objectives[1].title", "markup"]),
    ("link to no record", "plans/rifle.json",
     lambda p: p.update(summary="See [[ore:nope]]."), ["plans/rifle.json", "summary", "no record"]),
    ("state link to no record", "state.json",
     lambda s: s["lots"][0].update(at="place:nowhere"), ["state.lots[0].at", "no record: place:nowhere"]),
    ("state link of the wrong kind", "state.json",
     lambda s: s["lots"][0].update(at="ore:ferrite"), ["state.lots[0].at", "takes a place"]),
    ("duplicate entry id", "journal/2027/2027-01-09.json",
     lambda d: d["entries"][1].update(id="j-20270109-1"), ["j-20270109-1", "twice"]),
    ("duplicate note id", "notes/mining.json",
     lambda t: t["notes"][2].update(id="n-mining-2"), ["notes/mining.json", "n-mining-2", "twice"]),
    ("duplicate objective id", "state.json",
     lambda s: s["objectives"][2].update(id="haul"), ["state.objectives", "'haul' twice"]),
    ("entry id of another day", "journal/2027/2027-01-10.json",
     lambda d: d["entries"][0].update(id="j-20270109-9"), ["j-20270109-9", "on this day"]),
    ("day file not named by its day", "journal/2027/2027-01-10.json",
     lambda d: d.update(day="2027-01-11"), ["journal/2027/2027-01-10.json", "name is its day"]),
    ("R-J2 a fact with no known", "state.json",
     lambda s: s["lots"][0].pop("known"), ["state.lots[0].known", "missing"]),
    ("R-J2 a known of an unknown kind", "state.json",
     lambda s: s["ships"][0]["known"].update(kind="told"), ["state.ships[0].known.kind", "not one of"]),
    ("R-J2 a when that is no ISO day", "state.json",
     lambda s: s["standing"][0]["known"].update(when="Jan 10"), ["state.standing[0].known.when", "ISO day or minute"]),
    ("R-J2 the balance with no known", "state.json",
     lambda s: s["balance"].pop("known"), ["state.balance.known", "missing"]),
    ("R-J3 a note with no mark", "notes/mining.json",
     lambda t: t["notes"][2].update(text="The laser is slow."), ["n-mining-3", "at least one mark"]),
    ("R-J3 a note with no as_of", "notes/mining.json",
     lambda t: t["notes"][2].pop("as_of"), ["n-mining-3.as_of", "missing"]),
    ("unknown key", "state.json",
     lambda s: s["lots"][0].update(colour="red"), ["state.lots[0].colour", "unknown key"]),
    ("an amount typed as a number", "state.json",
     lambda s: s["lots"][0].update(scu=0.8), ["state.lots[0].scu", "amount"]),
    ("too many open objectives", "state.json",
     lambda s: [o.update(status="planned") for o in s["objectives"][3:]], ["dashboard keeps at most 12"]),
    ("a note replacing a current note", "notes/mining.json",
     lambda t: t["notes"][0].update(status="current"),
     ["n-mining-2.replaces", "the note n-mining-1 it replaces is marked current: a replaced note is marked superseded"]),
    ("a current note replacing itself", "notes/mining.json",
     lambda t: t["notes"][2].update(replaces="n-mining-3"), ["n-mining-3.replaces", "cannot replace itself"]),
    ("a superseded note replacing itself", "notes/mining.json",
     lambda t: t["notes"][0].update(replaces="n-mining-1"), ["n-mining-1.replaces", "cannot replace itself"]),
    # the rules across the state's entries (review T866, finding 2)
    ("two objectives in progress", "state.json",
     lambda s: s["objectives"][1].update(status="in_progress"), ["state.objectives", "haul, craft are all in progress"]),
    ("a run id twice", "state.json",
     lambda s: s["plan"]["runs"].append(copy.deepcopy(s["plan"]["runs"][0])), ["state.plan.runs", "the id 'run-1' twice"]),
    ("current_run naming no run", "state.json",
     lambda s: s["plan"].update(current_run="run-9"), ["state.plan.current_run", "no run 'run-9'"]),
    ("a standing listed twice", "state.json",
     lambda s: s["standing"].append(copy.deepcopy(s["standing"][0])), ["state.standing", "ladder:guild_standing is listed twice"]),
    ("a blueprint listed twice", "state.json",
     lambda s: s["blueprints"].append(copy.deepcopy(s["blueprints"][0])),
     ["state.blueprints", "bp:bp_craft_exmp_rifle_01 is listed twice"]),
    ("a giver rejected twice", "state.json",
     lambda s: s["rejected"].append(copy.deepcopy(s["rejected"][0])), ["state.rejected", "giver:shady_giver is listed twice"]),
    ("a time with no offset", "state.json",
     lambda s: s.update(updated="2027-01-10T09:00:00"), ["state.updated", "a time with its offset"]),
    ("a time in ISO's compact form (finding 6)", "state.json",
     lambda s: s["orders"][0].update(ready_at="20270110T143000-0800"), ["state.orders[0].ready_at", "a time with its offset"]),
    ("an hour past 23", "state.json",
     lambda s: s["standing"][0]["known"].update(when="2027-01-10 24:00"), ["state.standing[0].known.when", "ISO day or minute"]),
    ("a minute past 59", "state.json",
     lambda s: s["standing"][0]["known"].update(when="2027-01-10 07:60"), ["state.standing[0].known.when", "ISO day or minute"]),
    ("the dashboard would leave something out", "state.json",
     lambda s: s["plan"]["runs"][0].update(kind="hauling"), ["plan.normalize() would leave out"]),
    ("a plan in the wrong file", "plans/rifle.json",
     lambda p: p.update(id="gun"), ["plans/rifle.json", "plans/<its id>.json"]),
    # T878: an entry's time in words is plain text of at most 60 characters
    ("a time_note with markup", "journal/2027/2027-01-10.json",
     lambda d: d["entries"][0].update(time_note="<b>Morning</b>"), ["j-20270110-1.time_note", "markup"]),
    ("a time_note with a mark", "journal/2027/2027-01-10.json",
     lambda d: d["entries"][0].update(time_note="Morning {you}"), ["j-20270110-1.time_note", "a brace"]),
    ("a time_note of 61 characters", "journal/2027/2027-01-10.json",
     lambda d: d["entries"][0].update(time_note="M" * 61), ["j-20270110-1.time_note", "at most 60 characters"]),
    ("a time_note that is no text", "journal/2027/2027-01-10.json",
     lambda d: d["entries"][0].update(time_note=9), ["j-20270110-1.time_note", "should be a text"]),
    # T878: a standing's org is a link to an org
    ("a standing's org of another kind", "state.json",
     lambda s: s["standing"][0].update(org="ladder:guild_standing"), ["state.standing[0].org", "takes a org"]),
    ("a standing's org to no record", "state.json",
     lambda s: s["standing"][0].update(org="org:nope"), ["state.standing[0].org", "no record: org:nope"]),
    # T881: a rejected giver and a blueprint's from take an org too, and still no other kind
    ("a rejected giver of another kind", "state.json",
     lambda s: s["rejected"][0].update(giver="ladder:guild_standing"), ["state.rejected[0].giver", "takes a giver or org"]),
    ("a rejected org to no record", "state.json",
     lambda s: s["rejected"][0].update(giver="org:nope"), ["state.rejected[0].giver", "no record: org:nope"]),
    ("a blueprint's from of another kind", "state.json",
     lambda s: s["blueprints"][0].update({"from": "ladder:guild_standing"}),
     ["state.blueprints[0].from", "takes a contract or giver or event or org"]),
]


class StoreFaults(Sandbox):
    """Each fault stops build before anything is written; the app data, plan.json and the history stay
    byte for byte the last good ones, and build-status.js names the fault's file and id."""

    def test_one_fault_per_rule(self):
        self.assertEqual(self.build(), 0)
        app0, plan0, hist0 = tree_bytes(self.paths.app), self.paths.plan_out.read_bytes(), tree_bytes(self.paths.history)
        good = tree_bytes(self.paths.user)
        for name, rel, fn, words in FAULTS:
            with self.subTest(name):
                self.edit(rel, fn)
                try:
                    self.assertEqual(self.build(now=NOW + datetime.timedelta(minutes=5)), 1, self.lines)
                    st = self.status()
                    self.assertFalse(st["ok"])
                    text = "\n".join(self.lines)
                    for w in words:
                        self.assertIn(w, text)
                    self.assertEqual(tree_bytes(self.paths.app), app0)
                    self.assertEqual(self.paths.plan_out.read_bytes(), plan0)
                    self.assertEqual(tree_bytes(self.paths.history), hist0)
                    self.assertEqual(self.check(), 1)
                finally:                                                 # back to the good store, also after a failure
                    for r, data in good.items():
                        (self.paths.user / r).write_bytes(data)
                    for folder, files in ((self.paths.history, hist0), (self.paths.app, app0)):   # one failure, one case
                        shutil.rmtree(folder, True)
                        for r, data in files.items():
                            (folder / r).parent.mkdir(parents=True, exist_ok=True)
                            (folder / r).write_bytes(data)
                    self.paths.plan_out.write_bytes(plan0)
        self.assertEqual(self.build(), 0)
        self.assertTrue(self.status()["ok"])

    def test_a_stray_file_and_a_picture_of_another_kind(self):
        (self.paths.user / "readme.txt").write_text("x")
        self.assertEqual(self.build(), 1)
        self.assertIn("readme.txt: a file the store does not know", "\n".join(self.lines))
        (self.paths.user / "readme.txt").unlink()
        (self.paths.user / "img" / "a.gif").write_bytes(b"GIF89a")
        self.assertEqual(self.build(), 1)
        (self.paths.user / "img" / "a.gif").unlink()
        (self.paths.user / "img" / "Thumbs.db").write_bytes(b"x")           # Windows' own file is passed over
        self.assertEqual(self.build(), 0, self.lines)

    def test_a_key_given_twice_and_not_json(self):
        p = self.paths.user / "state.json"
        raw = p.read_text(encoding="utf-8")
        p.write_text(raw.replace('"schema": 2,', '"schema": 2, "schema": 2,', 1), encoding="utf-8")
        self.assertEqual(self.build(), 1)
        self.assertIn("twice in one object", "\n".join(self.lines))
        p.write_text(raw.replace('"schema": 2,', '"schema": NaN,', 1), encoding="utf-8")
        self.assertEqual(self.build(), 1)
        self.assertIn("state.json: cannot read it (NaN is not JSON)", "\n".join(self.lines))     # the reader's own refusal

    def test_odd_types_are_named_faults_never_errors(self):
        odd = [("state.json", lambda s: s.update(objectives=5)), ("state.json", lambda s: s.update(lots={"a": 1})),
               ("state.json", lambda s: s["lots"].append("x")), ("state.json", lambda s: s["plan"].update(runs=[{"id": 3}])),
               ("state.json", lambda s: s["plan"]["runs"][0].update(legs=[{"to": {"a": [None, 1.5, "<b>"]}}])),
               ("journal/2027/2027-01-09.json", lambda d: d.update(entries=[5])),
               ("journal/2027/2027-01-09.json", lambda d: d["entries"][0].update(id=7, title=["x"], body="y", refs="z")),
               ("plans/rifle.json", lambda p: p.update(status=["x"], updated=3, blocks={"p": "x"}, refs=None)),
               ("notes/mining.json", lambda t: t["notes"][2].update(id=7)),
               ("notes/mining.json", lambda t: t["notes"][1].update(about="ore:ferrite", replaces=["x"])),
               ("notes/mining.json", lambda t: t.update(notes={"a": 1}))]
        good = tree_bytes(self.paths.user)
        for rel, fn in odd:
            with self.subTest(rel=rel, i=odd.index((rel, fn))):
                self.edit(rel, fn)
                self.assertEqual(self.build(), 1)
                self.assertNotIn("an error in the tool", "\n".join(self.lines))
                for r, data in good.items():
                    (self.paths.user / r).write_bytes(data)

    def test_an_app_file_over_the_limit_is_refused(self):
        old = user.MAX_APP_FILE_BYTES
        user.MAX_APP_FILE_BYTES = 1000
        self.addCleanup(setattr, user, "MAX_APP_FILE_BYTES", old)
        self.assertEqual(self.build(), 1)
        self.assertIn("user.js", "\n".join(self.lines))
        self.assertFalse((self.paths.app / "user.js").exists())

    def test_a_lone_surrogate_is_a_fault_naming_the_file_and_field(self):
        # review T866, finding 5: JSON's \ud800 escape makes a text no UTF-8 can hold; it was "an error in the tool"
        self.assertEqual(self.build(), 0)
        app0, plan0, hist0 = tree_bytes(self.paths.app), self.paths.plan_out.read_bytes(), tree_bytes(self.paths.history)
        good = tree_bytes(self.paths.user)
        cases = [("state.json", lambda s: s["objectives"][1].update(title="Craft \ud800 the rifle"),
                  "state.json: state.objectives[1].title: a lone surrogate"),
                 ("state.json", lambda s: s["lots"][0].update(note="kept {seen: log} \udfff"),
                  "state.json: state.lots[0].note: a lone surrogate"),
                 ("state.json", lambda s: s["lots"][0].update({"col\ud800": "x"}),
                  "state.json: state.lots[0].col\\ud800: a lone surrogate"),
                 ("journal/2027/2027-01-09.json", lambda d: d["entries"][0].update(title="A day \udc00"),
                  "journal/2027/2027-01-09.json: entries[0].title: a lone surrogate"),
                 ("notes/mining.json", lambda t: t["notes"][2].update(text="Slow {seen: log} \ud83d"),
                  "notes/mining.json: notes[2].text: a lone surrogate"),
                 ("plans/rifle.json", lambda p: p.update(summary="\ud800"), "plans/rifle.json: summary: a lone surrogate")]
        for rel, fn, words in cases:
            with self.subTest(words):
                p = self.paths.user / rel
                obj = load(p)
                fn(obj)
                p.write_text(json.dumps(obj, indent=2) + "\n", encoding="ascii")       # \ud800 as JSON writes it
                try:
                    self.assertEqual(self.build(now=NOW + datetime.timedelta(minutes=5)), 1, self.lines)
                    text = "\n".join(self.lines)
                    self.assertIn(words, text)
                    self.assertNotIn("an error in the tool", text)
                    self.assertIn(words.split(": a lone")[0], self.status()["fault"])
                    self.assertEqual(tree_bytes(self.paths.app), app0)
                    self.assertEqual(self.paths.plan_out.read_bytes(), plan0)
                    self.assertEqual(tree_bytes(self.paths.history), hist0)
                finally:
                    for r, data in good.items():
                        (self.paths.user / r).write_bytes(data)
        self.assertEqual(self.build(), 0)

    def test_the_text_checks_refuse_a_lone_surrogate(self):
        for s in ("a \ud800 b", "\udfff"):
            for fn in (T.check_plain, T.compile_text):
                with self.subTest(fn=fn.__name__, s=ascii(s)):
                    with self.assertRaisesRegex(T.TextError, "lone surrogate"):
                        fn(s)
        self.assertEqual(T.compile_text("\U0001F600 ok"), ["\U0001F600 ok"])          # a real character beyond the BMP is fine
        T.check_plain("\U0001F600 ok")


class TimeNoteAndOrg(Sandbox):
    """T878: an entry's `time_note` (the time in words) reaches the app data; a standing's `org` is a link,
    two orgs may share one ladder, and an org's standing hangs on the org in the overlay."""
    ORG_IDS = dict(IDS, **{"org:guild_org": "Guild Org", "org:other_org": "Other Org"})

    def comp(self, ids):
        faults, comp = user.check_store(user.read_store(self.paths.user), ids)
        return [str(f) for f in faults], comp

    def test_a_time_note_reaches_the_journal_file(self):
        self.edit("journal/2027/2027-01-10.json", lambda d: d["entries"][0].update(time_note="Before 9 AM, planning"))
        self.assertEqual(self.build(), 0, self.lines)
        _name, month = js_value((self.paths.app / "journal.2027-01.js").read_bytes())
        entry = next(e for d in month["days"] for e in d["entries"] if e["id"] == "j-20270110-1")
        self.assertEqual(entry["time_note"], "Before 9 AM, planning")
        self.assertEqual(self.check(), 0, self.lines)

    def test_sixty_characters_pass(self):
        self.edit("journal/2027/2027-01-10.json", lambda d: d["entries"][0].update(time_note="M" * 60))
        self.assertEqual(self.comp(IDS)[0], [])

    def test_an_orgs_standing(self):
        def two(s):
            s["standing"][0]["org"] = "org:guild_org"
            s["standing"].append(dict(copy.deepcopy(s["standing"][0]), org="org:other_org", value=5))
        self.edit("state.json", two)
        faults, comp = self.comp(self.ORG_IDS)
        self.assertEqual(faults, [])                                     # one ladder, two orgs: no fault
        u = user.user_value(comp)
        self.assertEqual(u["hangar"]["standing"][0]["org"], ["org:guild_org", "Guild Org"])
        ov = u["overlay"]
        self.assertEqual(ov["org:guild_org"]["standing"],
                         {"value": 120, "goal_rank": "Contractor", "ladder": ["ladder:guild_standing", "Guild Standing"]})
        self.assertEqual(ov["org:other_org"]["standing"]["value"], 5)
        self.assertNotIn("standing", ov.get("ladder:guild_standing", {}))
        self.edit("state.json", lambda s: s["standing"][1].update(org="org:guild_org"))
        faults, _comp = self.comp(self.ORG_IDS)
        self.assertTrue([f for f in faults if "ladder:guild_standing for org:guild_org is listed twice" in f], faults)


class OrgLinks(Sandbox):
    """T881: a rejected entry's `giver` and a blueprint's `from` may link to an org (an organization with no
    giver record); the hangar shows the org, the overlay hangs each on it, and the same org rejected twice is
    a duplicate."""
    ORG_IDS = dict(IDS, **{"org:courier_firm": "Courier Firm"})

    def comp(self, ids):
        faults, comp = user.check_store(user.read_store(self.paths.user), ids)
        return [str(f) for f in faults], comp

    def test_an_org_rejected_and_an_org_that_awarded(self):
        def edit(s):
            s["rejected"].append({"giver": "org:courier_firm", "what": "its runs",
                                  "known": {"kind": "you", "when": "2027-01-03"}})
            s["blueprints"][0]["from"] = "org:courier_firm"
        self.edit("state.json", edit)
        faults, comp = self.comp(self.ORG_IDS)
        self.assertEqual(faults, [])
        u = user.user_value(comp)
        self.assertEqual(u["hangar"]["rejected"][1]["giver"], ["org:courier_firm", "Courier Firm"])
        self.assertEqual(u["hangar"]["blueprints"][0]["from"], ["org:courier_firm", "Courier Firm"])
        ov = u["overlay"]
        self.assertTrue(ov["org:courier_firm"]["rejected"])
        self.assertEqual(ov["org:courier_firm"]["awarded"], [["bp:bp_craft_exmp_rifle_01", "Example Rifle"]])
        self.assertTrue(ov["giver:shady_giver"]["rejected"])                # the giver's entry is untouched
        self.edit("state.json", lambda s: s["rejected"].append(copy.deepcopy(s["rejected"][1])))
        faults, _comp = self.comp(self.ORG_IDS)
        self.assertTrue([f for f in faults if "org:courier_firm is listed twice" in f], faults)


class Values(unittest.TestCase):
    """The time and day forms (review T866, findings 2 and 6)."""

    def test_is_time_takes_the_extended_form_with_its_offset_only(self):
        for v in ("2027-01-10T10:20:00-08:00", "2027-01-10T10:20:00+00:00", "2999-12-31T23:59:59+14:00"):
            self.assertTrue(user.is_time(v), v)
        for v in ("2027-01-10T10:20:00", "20270110T102000-0800", "2027-01-10T10:20:00Z", "2027-01-10 10:20:00-08:00",
                  "2027-01-10T10:20:00.5-08:00", "2027-01-10T10:20-08:00", "2027-01-10T10:20:00-0800",
                  "2027-02-30T10:20:00-08:00", "1999-12-31T10:20:00-08:00", "2027-01-10", 20270110, None):
            self.assertFalse(user.is_time(v), v)

    def test_is_when_takes_hours_to_23_and_minutes_to_59(self):
        for v in ("2027-01-10", "2027-01-10 00:00", "2027-01-10 23:59", "2027-01-10T23:59"):
            self.assertTrue(user.is_when(v), v)
        for v in ("2027-01-10 24:00", "2027-01-10 23:60", "2027-01-10 99:99", "2027-01-10T10:20:00-08:00", "2027-1-10"):
            self.assertFalse(user.is_when(v), v)


# ====================================================================== build and check
class BuildAndCheck(Sandbox):

    def test_build_then_check(self):
        self.assertEqual(self.build(), 0, self.lines)
        self.assertEqual(self.check(), 0, self.lines)
        self.assertTrue(self.status()["ok"])
        self.assertEqual(load(self.paths.plan_out)["_about"], dashplan.ABOUT)

    def test_r_c1_app_data_is_derived_only(self):
        self.assertEqual(self.build(), 0)
        first = tree_bytes(self.paths.app)
        shutil.rmtree(self.paths.app)
        self.assertEqual(self.build(now=NOW + datetime.timedelta(hours=1)), 0)
        self.assertEqual(tree_bytes(self.paths.app), first)

    def test_a_second_build_writes_nothing(self):
        self.assertEqual(self.build(), 0)
        self.assertEqual(self.build(now=NOW + datetime.timedelta(hours=1)), 0)
        self.assertFalse([l for l in self.lines if l.startswith(("wrote", "kept"))], self.lines)

    def test_check_finds_a_stale_file_a_foreign_plan_and_a_missing_zip(self):
        self.assertEqual(self.build(), 0)
        (self.paths.app / "notes.js").write_bytes(b"SCG.put(\"notes\", JSON.parse(\"{}\"));\n")
        self.assertEqual(self.check(), 1)
        self.assertIn("notes.js is out of date", "\n".join(self.lines))
        self.build()
        plan = load(self.paths.plan_out)
        plan["_about"] = "The user's plan for the dashboard, written whole by tools/gameplan.py from gameplan/data/state.json."
        dump(self.paths.plan_out, plan)
        self.assertEqual(self.check(), 1)
        self.assertIn("was not written by this tool", "\n".join(self.lines))
        self.build()
        for z in self.paths.history.iterdir():
            z.unlink()
        self.assertEqual(self.check(), 1)
        self.assertIn("has no zip", "\n".join(self.lines))

    def test_a_month_gone_from_the_journal_goes_from_the_app_data(self):
        self.assertEqual(self.build(), 0)
        shutil.rmtree(self.paths.user / "journal" / "2026")                   # December's only day goes
        self.assertEqual(self.build(), 0, self.lines)
        self.assertFalse((self.paths.app / "journal.2026-12.js").exists())
        self.assertEqual(self.check(), 0, self.lines)

    def test_no_store_writes_nothing(self):
        shutil.rmtree(self.paths.user)
        self.paths.plan_out.write_bytes(b"the other writer's plan")
        self.assertEqual(self.build(), 0)
        self.assertEqual(self.paths.plan_out.read_bytes(), b"the other writer's plan")
        self.assertFalse(self.paths.app.exists() or self.paths.status.exists())

    def test_the_live_channel_only(self):
        self.assertEqual(self.paths.app, self.tmp / "data" / "app" / "live")
        self.assertEqual(user.Paths(self.tmp / "data", channel="ptu").user, self.paths.user)


# ====================================================================== R-J5: the history zips
class History(Sandbox):

    def test_r_j5_every_accepted_state_is_zipped_and_restores(self):
        self.assertEqual(self.build(), 0)
        app_a = tree_bytes(self.paths.app)
        zips = user.history_zips(self.paths.history)
        self.assertEqual(len(zips), 1)
        self.assertEqual(user.zip_hash(zips[0][0]), user.store_hash(self.paths.user))
        self.edit("state.json", lambda s: s["balance"].update(auec=7))
        self.assertEqual(self.build(now=NOW + datetime.timedelta(minutes=1)), 0)
        self.assertEqual(len(user.history_zips(self.paths.history)), 2)
        self.assertNotEqual(tree_bytes(self.paths.app), app_a)
        # unzip the first state over an empty store folder and build: that state's app data, byte for byte
        restored = user.Paths(self.tmp / "restored")
        user.restore_zip(zips[0][0], restored.user)
        self.assertEqual(user.build(restored, IDS, now=NOW, out=lambda *_: None), 0)
        self.assertEqual(tree_bytes(restored.app), app_a)

    def test_a_refused_store_is_not_zipped(self):
        self.edit("state.json", lambda s: s["lots"][0].pop("known"))
        self.assertEqual(self.build(), 1)
        self.assertEqual(user.history_zips(self.paths.history), [])

    def test_prune_keeps_thirty_days_then_one_a_week(self):
        h = self.paths.history
        h.mkdir(parents=True)
        names = ["2026-11-02-100000.zip", "2026-11-03-100000.zip", "2026-11-04-090000.zip",    # one ISO week
                 "2026-11-10-100000.zip",                                                       # the next week
                 "2026-12-20-100000.zip", "2026-12-21-100000.zip", "2027-01-09-100000.zip",     # inside 30 days
                 "notes.txt", "2026-11-03-100000.zip.bak"]
        for n in names:
            (h / n).write_bytes(b"x")
        removed = sorted(p.name for p in user.prune_history(h, NOW))
        self.assertEqual(removed, ["2026-11-02-100000.zip", "2026-11-03-100000.zip"])
        self.assertTrue((h / "notes.txt").exists() and (h / "2026-11-03-100000.zip.bak").exists())

    def test_the_window_is_thirty_days_to_the_second(self):
        # review T866, finding 2: the zips above could not tell 7 days from 30. NOW - 30 days = 2026-12-11 12:00:00.
        h = self.paths.history
        h.mkdir(parents=True)
        names = ["2026-12-08-100000.zip", "2026-12-11-115959.zip",     # before the edge, one ISO week: the newer stays
                 "2026-12-11-120000.zip",                              # on the edge: inside, kept
                 "2026-12-22-100000.zip", "2026-12-23-100000.zip",     # 18 and 19 days old, one ISO week: both kept
                 "2027-01-09-100000.zip"]
        for n in names:
            (h / n).write_bytes(b"x")
        self.assertEqual([p.name for p in user.prune_history(h, NOW)], ["2026-12-08-100000.zip"])
        self.assertEqual(user.KEEP_DAYS, 30)

    def test_a_held_zip_is_not_pruned_and_never_a_traceback(self):
        h = self.paths.history
        h.mkdir(parents=True)
        for n in ("2026-01-05-100000.zip", "2026-01-06-100000.zip", "2026-02-02-100000.zip"):
            (h / n).write_bytes(b"x")
        real = os.unlink

        def unlink(p, *a, **k):
            if Path(p).name == "2026-01-05-100000.zip":
                raise PermissionError(13, "held by another program", str(p))
            return real(p, *a, **k)
        old = user.WRITE_TRIES
        user.WRITE_TRIES = 2
        self.addCleanup(setattr, user, "WRITE_TRIES", old)
        held = []
        with mock.patch.object(user.os, "unlink", unlink):
            removed = user.prune_history(h, NOW, held)
        self.assertEqual(removed, [])
        self.assertEqual([p.name for p, _why in held], ["2026-01-05-100000.zip"])
        self.assertTrue((h / "2026-01-05-100000.zip").exists())

    def test_the_newest_zip_is_always_kept(self):
        h = self.paths.history
        h.mkdir(parents=True)
        for n in ("2026-01-05-100000.zip", "2026-01-06-100000.zip"):
            (h / n).write_bytes(b"x")
        self.assertEqual([p.name for p in user.prune_history(h, NOW)], ["2026-01-05-100000.zip"])

    def test_restore_refuses_a_full_folder_and_an_entry_outside(self):
        self.assertEqual(self.build(), 0)
        z = user.history_zips(self.paths.history)[0][0]
        with self.assertRaisesRegex(ValueError, "not empty"):
            user.restore_zip(z, self.paths.user)
        bad = self.tmp / "bad.zip"
        with zipfile.ZipFile(bad, "w") as zf:
            zf.writestr("../evil.json", "{}")
        with self.assertRaisesRegex(ValueError, "outside the store"):
            user.restore_zip(bad, self.tmp / "out")
        self.assertFalse((self.tmp / "evil.json").exists())


# ====================================================================== review T866, finding 8: what build writes
class WritesAllOrNone(Sandbox):
    """build zips the bytes it checked, read once; and a target held past the retry is a WRITE fault with
    every change put back, never a traceback."""

    def setUp(self):
        super().setUp()
        old = user.WRITE_TRIES
        user.WRITE_TRIES = 2
        self.addCleanup(setattr, user, "WRITE_TRIES", old)

    def test_the_zip_holds_the_bytes_that_were_checked(self):
        p = self.paths.user / "state.json"
        checked = p.read_bytes()
        real = user.check_store

        def then_edited(st, ids):                      # an edit lands on disk after the checks, before the zip
            out = real(st, ids)
            p.write_bytes(checked.replace(b'"schema": 2,', b'"schema": 3,', 1))
            return out
        with mock.patch.object(user, "check_store", then_edited):
            self.assertEqual(self.build(), 0, self.lines)
        z = user.history_zips(self.paths.history)[-1][0]
        with zipfile.ZipFile(z) as zf:
            self.assertEqual(zf.read("state.json"), checked)
            raw = [(n, zf.read(n)) for n in zf.namelist()]
        self.assertEqual(user.zip_hash(z), user.raw_hash(raw))
        self.assertNotEqual(user.zip_hash(z), user.store_hash(self.paths.user))      # the disk moved on; the zip did not
        self.assertEqual(self.check(), 1)                                            # and check sees the edit

    def held_build(self, name):
        """A build while the file called `name` cannot be replaced."""
        real = os.replace

        def replace(src, dst, *a, **k):
            if Path(dst).name == name or (name == "*.zip" and str(dst).endswith(".zip")):
                raise PermissionError(13, "held by another program", str(dst))
            return real(src, dst, *a, **k)
        with mock.patch.object(user.os, "replace", replace):
            return self.build(now=NOW + datetime.timedelta(minutes=5))

    def test_the_write_order(self):
        # the zip first (R-J5: no app data without its zip), the status last (ok only once all is written)
        self.assertEqual(self.build(), 0)
        self.edit("state.json", lambda s: s["objectives"][0].update(title="Haul the ore home again"))
        seen, real = [], user.commit

        def record(changes):
            seen.extend(Path(p).name for p, _d in changes)
            return real(changes)
        with mock.patch.object(user, "commit", record):
            self.assertEqual(self.build(now=NOW + datetime.timedelta(minutes=5)), 0, self.lines)
        self.assertTrue(seen[0].endswith(".zip"), seen)
        self.assertEqual(seen[-1], "build-status.js")
        self.assertLess(seen.index("user.js"), seen.index("plan.json"))

    def test_a_held_target_puts_every_change_back(self):
        self.assertEqual(self.build(), 0)
        self.edit("state.json", lambda s: s["objectives"][0].update(title="Haul the ore home again"))   # zip, user.js, plan
        for n in ("2026-01-05-100000.zip", "2026-01-06-100000.zip"):     # one ISO week, long past: a build prunes the first
            (self.paths.history / n).write_bytes(b"x")
        before = {"app": tree_bytes(self.paths.app), "plan": self.paths.plan_out.read_bytes(),
                  "history": tree_bytes(self.paths.history)}
        for name in ("*.zip", "user.js", "plan.json", "build-status.js"):
            with self.subTest(held=name):
                self.assertEqual(self.held_build(name), 1, self.lines)
                text = "\n".join(self.lines)
                self.assertIn("WRITE  build: could not write", text)
                self.assertIn("nothing written", text)
                self.assertNotIn("could not put back", text)
                if name != "*.zip":
                    self.assertIn(name, text)
                self.assertFalse([l for l in self.lines if l.startswith(("wrote", "kept", "gone", "pruned"))], self.lines)
                self.assertEqual(tree_bytes(self.paths.app), before["app"])
                self.assertEqual(self.paths.plan_out.read_bytes(), before["plan"])
                self.assertEqual(tree_bytes(self.paths.history), before["history"])
                if name != "build-status.js":
                    self.assertFalse(self.status()["ok"])
                    self.assertIn("could not write", self.status()["fault"])
                self.assertFalse([p for p in self.tmp.rglob("*.tmp")])              # no temporary file left behind
        self.assertEqual(self.build(now=NOW + datetime.timedelta(minutes=9)), 0, self.lines)
        self.assertTrue(self.status()["ok"])
        self.assertFalse((self.paths.history / "2026-01-05-100000.zip").exists())     # pruned once the build went in
        self.assertEqual(self.check(), 0, self.lines)

    @unittest.skipUnless(os.name == "nt", "Windows refuses to replace a file another handle holds open")
    def test_a_file_really_held_open(self):
        self.assertEqual(self.build(), 0)
        self.edit("state.json", lambda s: s["objectives"][0].update(title="Haul the ore home again"))
        app0, hist0 = tree_bytes(self.paths.app), tree_bytes(self.paths.history)
        with open(self.paths.plan_out, "rb") as held:
            plan0 = held.read()
            self.assertEqual(self.build(now=NOW + datetime.timedelta(minutes=5)), 1, self.lines)
        self.assertIn("plan.json", "\n".join(self.lines))
        self.assertEqual((tree_bytes(self.paths.app), self.paths.plan_out.read_bytes(), tree_bytes(self.paths.history)),
                         (app0, plan0, hist0))
        self.assertEqual(self.build(now=NOW + datetime.timedelta(minutes=9)), 0, self.lines)


# ====================================================================== R-D1: the dashboard's plan
class DashPlanEqualsGameplan(unittest.TestCase):
    """R-D1: from the schema-2 store, dashplan writes the plan gameplan.py writes from its schema-1 twin,
    value for value apart from _about. Removed at the cutover with gameplan.py (plan 7.1)."""

    @classmethod
    def setUpClass(cls):
        import gameplan
        cls.gameplan = gameplan
        state, errs = gameplan.load_state(S1)
        assert not errs, errs
        cls.cuts1 = []
        cls.plan1 = gameplan.plan_from_state(state, cls.cuts1)
        faults, cls.comp = user.check_store(user.read_store(STORE), IDS)
        assert not faults, faults

    def test_r_d1_equal_apart_from_about(self):
        a, b = dict(self.plan1), dict(self.comp.plan)
        self.assertNotEqual(a.pop("_about"), b.pop("_about"))
        self.assertEqual(a, b)
        self.assertEqual(dashplan.plan_bytes(dict(self.comp.plan, _about=self.plan1["_about"])),
                         self.gameplan.plan_bytes(self.plan1))
        self.assertEqual([c.replace("2027-01-03", "Jan 3").replace("2026-12-30", "Dec 30")
                          .replace("the Guide keeps it", "the page keeps it") for c in self.comp.cuts], self.cuts1)

    def test_the_pair_holds_what_the_review_attacks(self):
        p, s = self.comp.plan, self.comp.state
        self.assertGreater(len(s["objectives"]), dashplan.dashboard_plan_module().MAX_LIST)        # more than it keeps
        self.assertTrue(any("cut to at most 300" in c for c in self.comp.cuts))                   # a text over its limit
        self.assertTrue(any("cut to at most 80" in c for c in self.comp.cuts))
        floors = [m.get("min_quality") for m in s["objectives"][0]["materials"] if m["ore"] == "ore:ferrite"]
        self.assertEqual(floors, [600, 800])                                                     # one ore at two floors
        kinds = {dashplan.counted(l, 800) for l in s["lots"]}
        self.assertTrue({"below", "unread", "unknown"} <= kinds)                                 # lots not counted
        self.assertEqual(p["timers"][0]["ready_at"], "2027-01-10T14:30:00-08:00")                # an order's ready time
        self.assertEqual(p["timers"][0]["location"], "Far Station")                               # a link made a name
        self.assertEqual(p["refine_method"], "Fast Careful Method")
        self.assertEqual(p["runs"][0]["targets"][0]["ore"], "Ferrite")
        self.assertEqual(p["sell"][0]["where"], "Far Station")

    def test_done_days_keep_their_year(self):
        # d12 was done on 2026-12-30: the oldest, so the dashboard leaves it out; read as 2027-12-30 it would be kept.
        kept = [o["id"] for o in self.comp.plan["objectives"]]
        self.assertNotIn("d12", kept)
        self.assertNotIn("d11", kept)                       # no day: the oldest of all
        self.assertIn("d9", kept)
        self.assertNotIn("d10", kept)                       # two on one day at the edge: the earlier in the store stays

    def test_the_ported_helpers_match(self):
        for s, n in (("a b c d e f", 5), ("word " * 80, 300), ("x" * 90, 80), ("short", 80)):
            self.assertEqual(dashplan.cut_words(s, n), self.gameplan.cut_words(s, n))
        dp = dashplan.dashboard_plan_module()
        self.assertEqual((dp.MAX_TEXT, dp.MAX_LABEL, dp.MAX_LIST),
                         (self.gameplan.MAX_TEXT, self.gameplan.MAX_LABEL, self.gameplan.MAX_OBJECTIVES))
        for lot in ({"scu": "not read", "q": 5}, {"scu": "1", "q": None}, {"scu": "1", "q": 700}, {"scu": "1", "q": 400}):
            for floor in (0, 600):
                self.assertEqual(dashplan.counted(lot, floor), self.gameplan.counted(lot, floor))

    def test_cut_words_cuts_at_a_word_only_past_half(self):
        # review T866, finding 3: a space at or before n // 2 is passed over (the cut keeps more of the text);
        # these inputs tell `sp > n // 2` from `sp > 0` and from `sp >= n // 2`
        cases = [("ab cdefghijklmnopqrstuvwxyz", 20, "ab cdefghijklmnopqr…"),      # space at 2: no word cut
                 ("abcdefghij klmnopqrstuvwxyz", 20, "abcdefghij klmnopqr…"),      # space at 10 = n // 2: no word cut
                 ("abcdefghijk lmnopqrstuvwxyz", 20, "abcdefghijk…"),              # space at 11: cut there
                 ("abcdefghijklmnopqrstuvwxyz", 20, "abcdefghijklmnopqrs…")]       # no space at all
        for s, n, want in cases:
            with self.subTest(s=s):
                self.assertEqual(dashplan.cut_words(s, n), want)
                self.assertEqual(self.gameplan.cut_words(s, n), want)

    def test_dashplan_imports_nothing_of_gameplan(self):
        for f in ("dashplan.py", "user.py", "text.py"):
            src = (TOOLS / "scguide" / f).read_text(encoding="utf-8")
            self.assertNotIn("import gameplan", src, f)
            self.assertNotIn("from gameplan", src, f)


class NoArchive(unittest.TestCase):
    """test_guide_kb's archive ban allows `zipfile` in user.py for the history zips (5ad50c9); the store's
    code must still never reach the game's archive (review T866, finding 1)."""

    def test_user_py_never_names_the_archive(self):
        src = (TOOLS / "scguide" / "user.py").read_text(encoding="utf-8").lower()
        self.assertNotIn("p4k", src)
        self.assertNotIn("data.p4k", src)


class PlanEdges(unittest.TestCase):

    def test_a_link_with_no_name_is_a_plan_error(self):
        state = copy.deepcopy(load(STORE / "state.json"))
        with self.assertRaisesRegex(dashplan.PlanError, "no record: place:far_station"):
            dashplan.plan_from_store(state, lambda l: None if l == "place:far_station" else IDS.get(l))

    def test_a_text_that_is_not_a_link_goes_as_typed(self):
        self.assertEqual(dashplan.named({"to": "Field One", "x": ["ore:glimmer"]}, IDS.get, "w"),
                         {"to": "Field One", "x": ["Glimmer"]})


if __name__ == "__main__":
    unittest.main()
