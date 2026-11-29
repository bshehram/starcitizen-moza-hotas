"""Tests for tools/gameplan.py, run on the invented fixture in tools/gameplan_fixture/.

    python tools/test_gameplan.py            (or: python -m unittest tools.test_gameplan)

Each test copies the fixture into a temporary folder and runs the tool there; nothing outside it is written.
The dashboard's own plan.py (dashboard/scdash/plan.py) is used to check plan.json, as the tool does.
Set GAMEPLAN_TOOL to another copy of gameplan.py to test that copy (a mutation run does).
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "gameplan_fixture"
TOOL = Path(os.environ.get("GAMEPLAN_TOOL") or HERE / "gameplan.py")
spec = importlib.util.spec_from_file_location("gameplan_under_test", TOOL)
gp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gp)
DASHBOARD = HERE.parent / "dashboard"


def tree_hash(folder):
    h = hashlib.sha256()
    if folder.exists():
        for p in sorted(folder.rglob("*")):
            if p.is_file():
                h.update(str(p.relative_to(folder)).encode())
                h.update(p.read_bytes())
    return h.hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gameplan-test-"))
        shutil.copytree(FIXTURE, self.tmp / "fx")
        fx = self.tmp / "fx"
        self.paths = gp.Paths(page=fx / "page.html", state=fx / "state.json", plan_out=fx / "out" / "plan.json",
                              history=fx / "history", ref=fx / "reference", rig=fx / "rig.json", dashboard=DASHBOARD)
        self.log = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def out(self, line):
        self.log.append(line)

    def build(self):
        self.log = []
        return gp.build(self.paths, self.out)

    def check(self):
        self.log = []
        return gp.check(self.paths, self.out)

    def page(self):
        return self.paths.page.read_text(encoding="utf-8")

    def set_page(self, text):
        self.paths.page.write_text(text, encoding="utf-8", newline="\n")

    def state(self):
        return json.loads(self.paths.state.read_text(encoding="utf-8"))

    def set_state(self, st):
        self.paths.state.write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf-8")

    def fails_with(self, words):
        self.assertEqual(self.check(), 1, "check passed, but it should fail: " + words)
        self.assertTrue(any(words in line for line in self.log), f"no line says {words!r}:\n" + "\n".join(self.log))

    def built(self):
        self.assertEqual(self.build(), 0, "\n".join(self.log))
        return self.page()

    def fresh(self):
        """A new copy of the fixture, for one more case in a loop."""
        self.tearDown()
        self.setUp()


class TestBuild(Base):
    def test_build_then_check_passes(self):
        self.built()
        self.assertEqual(self.check(), 0, "\n".join(self.log))

    def test_the_stamp_is_when_the_facts_changed(self):
        p = self.built()
        stamp = p[p.index("<!-- gp:begin stamp -->"):p.index("<!-- gp:end stamp -->")]
        self.assertIn("Test 1.0 · build 1.0.0.1", stamp)
        self.assertIn("Updated Jan 6, 2027 · 8:00 AM", stamp)     # state.json's `updated`, not the clock

    def test_second_build_changes_no_byte(self):
        self.built()
        before = (self.paths.page.read_bytes(), self.paths.plan_out.read_bytes(), tree_hash(self.paths.history))
        self.assertEqual(self.build(), 0, "\n".join(self.log))
        after = (self.paths.page.read_bytes(), self.paths.plan_out.read_bytes(), tree_hash(self.paths.history))
        self.assertEqual(before[0], after[0], "the page changed on a second build")
        self.assertEqual(before[1], after[1], "plan.json changed on a second build")
        self.assertEqual(before[2], after[2], "history/ changed on a second build")
        self.assertIn("build: nothing changed", self.log)

    def test_history_gets_copies_only_when_something_changed(self):
        self.assertFalse(self.paths.history.exists())
        self.built()
        first = sorted(p.name for p in self.paths.history.iterdir())
        self.assertTrue(any(n.startswith("page.") for n in first), first)
        self.assertTrue(any(n.startswith("state.") for n in first), first)
        self.built()
        self.assertEqual(first, sorted(p.name for p in self.paths.history.iterdir()), "a build that changed nothing kept a copy")
        st = self.state()
        st["lots"][0]["scu"] = "0.90"
        self.set_state(st)
        self.built()
        third = sorted(p.name for p in self.paths.history.iterdir())
        self.assertEqual(len([n for n in third if n.startswith("page.")]), 2, third)
        self.assertEqual(len([n for n in third if n.startswith("plan.")]), 1, third)
        self.assertEqual(len([n for n in third if n.startswith("state.")]), 2, third)

    def test_page_and_plan_are_written_through_a_temporary_file(self):
        calls = []
        real = os.replace

        def spy(src, dst):
            calls.append((Path(src), Path(dst), Path(dst).exists() and Path(dst).read_bytes()))
            return real(src, dst)
        old_page = self.paths.page.read_bytes()
        with mock.patch.object(gp.os, "replace", side_effect=spy):
            self.assertEqual(self.build(), 0, "\n".join(self.log))
        targets = {c[1].resolve() for c in calls}
        self.assertIn(self.paths.page.resolve(), targets)
        self.assertIn(self.paths.plan_out.resolve(), targets)
        for src, dst, before in calls:
            self.assertEqual(src.parent.resolve(), dst.resolve().parent, "the temporary file must sit beside the target")
            self.assertNotEqual(src.resolve(), dst.resolve())
            if dst.resolve() == self.paths.page.resolve():
                self.assertEqual(before, old_page, "the page was written before the rename")
        self.assertEqual([p for p in self.paths.page.parent.iterdir() if p.name.endswith(".tmp")], [])

    def test_a_failed_rename_leaves_the_page_whole(self):
        old = self.paths.page.read_bytes()
        with mock.patch.object(gp.os, "replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                gp.atomic_write(self.paths.page, b"half")
        self.assertEqual(self.paths.page.read_bytes(), old)
        self.assertEqual([p for p in self.paths.page.parent.iterdir() if p.name.endswith(".tmp")], [])

    def test_one_lot_changes_every_place_that_shows_it(self):
        self.built()
        p1, plan1 = self.page(), json.loads(self.paths.plan_out.read_text(encoding="utf-8"))
        self.assertIn(">0.80<", p1)
        st = self.state()
        st["lots"][0]["scu"] = "1.70"
        self.set_state(st)
        p2 = self.built()
        plan2 = json.loads(self.paths.plan_out.read_text(encoding="utf-8"))
        self.assertIn(">1.70<", p2)
        self.assertNotIn(">0.80<", p2)
        held = lambda p: p["objectives"][0]["materials"][0]["held_scu"]
        self.assertEqual((held(plan1), held(plan2)), (0.8, 1.7))
        self.assertIn("<b>2.05</b> of 2.50 SCU", p2)          # the meter: 1.70 held + 0.35 due
        self.assertIn("1.70 SCU", p2)                          # the quality band of q640


class TestAmounts(Base):
    def test_an_amount_comes_out_as_typed(self):
        p = self.built()
        self.assertIn('<td class="n">0.80</td>', p)            # ore-held prints the lot as read
        self.assertNotIn('<td class="n">0.8</td>', p)
        self.assertIn("All</td><td class=\"n\">2.00</td>", p)  # the sum, to two decimals
        self.assertIn("0.35 at q640", p)                       # the order's lot
        self.assertIn("not read", p)

    def test_next_step_is_cut_at_a_word_and_normalize_leaves_nothing_out(self):
        st = self.state()
        # 97 short words, then a long one across the 300th character, so a cut inside a word cannot pass by chance
        st["objectives"][0]["next_step"] = "Go " * 97 + "Supercalifragilistic and the rest of the way home, twice over."
        self.set_state(st)
        self.built()
        plan = json.loads(self.paths.plan_out.read_text(encoding="utf-8"))
        text = plan["objectives"][0]["next_step"]
        self.assertLessEqual(len(text), 300)
        self.assertTrue(text.endswith("…"), text[-20:])
        kept, orig = text[:-1], st["objectives"][0]["next_step"]
        self.assertTrue(orig.startswith(kept), "not cut at the start")
        self.assertIn(orig[len(kept)], " ,;:.", f"cut inside a word: ...{kept[-15:]!r} + {orig[len(kept):len(kept) + 5]!r}")
        left = gp.plan_left_out(plan, self.paths)
        self.assertEqual(left, "")


class TestCheckFails(Base):
    def setUp(self):
        super().setUp()
        self.built()

    def test_a_hand_edited_block(self):
        p = self.page()
        self.set_page(p.replace("Haul the ore home</h3>", "Haul it all home</h3>", 1))
        self.fails_with("now-next is out of date or was edited by hand")

    def test_a_missing_pinned_id(self):
        p = self.page()
        self.assertEqual(p.count('<div class="dossier" id="haul">'), 1)
        self.set_page(p.replace('<div class="dossier" id="haul">', '<div class="dossier">', 1))
        self.fails_with("pinned: the id 'haul' is gone")

    def test_an_id_used_twice(self):
        self.set_page(self.page().replace('<div class="dossier" id="craft">', '<div class="dossier" id="haul">', 1))
        self.fails_with("ids: 'haul' is used 2 times")

    def test_a_link_with_no_id(self):
        self.set_page(self.page().replace("Done on day one.", 'Done on <a href="#nowhere">day one</a>.', 1))
        self.fails_with("points to #nowhere")

    def test_a_missing_picture(self):
        (self.paths.page.parent / "img" / "pic.svg").unlink()
        self.fails_with("img/pic.svg is not on disk")

    def test_anything_from_the_network(self):
        for bad, words in (('<img src="https://example.com/a.png" alt="">', "reaches the network"),
                           ('<a href="//example.com/x">x</a>', "reaches the network"),
                           ('<div style="background:url(https://example.com/b.png)"></div>', "style url() reaches the network")):
            with self.subTest(bad=bad):
                self.set_page(self.page().replace("<p>Two trips", bad + "<p>Two trips", 1))
                self.fails_with(words)
                self.set_page(self.page().replace(bad, "", 1))
        p = self.page()
        self.set_page(p.replace("body { margin: 0; }", '@import url("https://fonts.example/css");\nbody { margin: 0; }', 1))
        self.fails_with("the stylesheet loads https://fonts.example/css")

    def test_a_mark_of_an_unknown_kind(self):
        self.set_page(self.page().replace('<span class="k inf">worked out</span>', '<span class="k guess">guess</span>', 1))
        self.fails_with("a mark of an unknown kind")

    def test_a_mark_whose_word_is_wrong(self):
        self.set_page(self.page().replace('<span class="k inf">worked out</span>', '<span class="k inf">my reading</span>', 1))
        self.fails_with('must start with the word "worked out"')

    def test_a_journal_entry_with_no_headline(self):
        self.set_page(self.page().replace('<b class="hl">Second trip done.</b> ', "", 1))
        self.fails_with("entry j-0105-2 has no headline")

    def test_journal_entries_out_of_order(self):
        self.set_page(self.page().replace('id="j-0105-2"', 'id="j-0105-9"', 1))
        self.fails_with("numbers its entries [9, 1]")

    def test_tags_that_do_not_balance(self):
        self.set_page(self.page().replace("<p>Done on day one.", "<div><p>Done on day one.", 1))
        self.fails_with("tags:")

    def test_a_state_file_with_an_unknown_key(self):
        st = self.state()
        st["lots"][0]["grade"] = "A"
        self.set_state(st)
        self.fails_with("state.lots[0].grade: unknown key")

    def test_a_state_file_with_a_number_where_text_belongs(self):
        st = self.state()
        st["lots"][0]["scu"] = 0.8
        self.set_state(st)
        self.fails_with('state.lots[0].scu: a number where text belongs (write "0.8")')
        st["lots"][0]["scu"] = "0.80"
        st["objectives"][0]["title"] = 5
        self.set_state(st)
        self.fails_with("state.objectives[0].title: a number where text belongs")

    def test_a_state_file_with_an_unknown_mark(self):
        st = self.state()
        st["lots"][0]["known"]["kind"] = "rumor"
        self.set_state(st)
        self.fails_with("a mark of an unknown kind: 'rumor'")

    def test_a_plan_that_normalize_would_cut(self):
        st = self.state()
        st["plan"]["runs"][0]["legs"][0]["view"] = "teleport"
        self.set_state(st)
        self.fails_with("plan.normalize() would leave out")

    def test_a_plan_json_out_of_date(self):
        st = self.state()
        st["plan"]["notes"] = ["Another note."]
        self.set_state(st)
        self.fails_with("is out of date with the state file")

    def test_a_broken_marker(self):
        self.set_page(self.page().replace("<!-- gp:end now-where -->", "<!-- gp:end now-orders -->", 1))
        self.fails_with("closes gp:begin now-where")


class TestBlocks(Base):
    def test_calls_and_checks_are_collected_with_a_link_home(self):
        p = self.built()
        calls = p[p.index("<!-- gp:begin now-calls -->"):p.index("<!-- gp:end now-calls -->")]
        self.assertIn("Which lots go first?", calls)
        self.assertIn("<b>Suggested</b>The better lots", calls)
        self.assertIn('<a href="#haul-split">Plans › Haul the ore</a>', calls)
        self.assertNotIn('id="haul-split"', calls)
        checks = p[p.index("<!-- gp:begin now-checks -->"):p.index("<!-- gp:end now-checks -->")]
        self.assertIn("Does the hatch open from outside?", checks)
        self.assertIn('href="#haul-check"', checks)

    def test_the_side_list_and_the_jump_list(self):
        p = self.built()
        toc = p[p.index("<!-- gp:begin toc -->"):p.index("<!-- gp:end toc -->")]
        self.assertIn('<a href="#plans">Plans <small>2 open</small></a>', toc)
        self.assertIn('<a href="#ores">Ores <small>2</small></a>', toc)
        self.assertIn('<a href="#journal">Journal <small>3</small></a>', toc)
        self.assertIn("<span>Know</span>", toc)
        self.assertIn('data-id="haul"', p)
        self.assertIn('data-id="ore-ferrite"', p)

    def test_the_journal_day_and_the_latest_entries(self):
        p = self.built()
        self.assertIn('<time datetime="2027-01-05">Tue, Jan 5</time><span class="gist">Second trip done.; First trip.</span><span class="cnt">2 entries</span>', p)
        latest = p[p.index("<!-- gp:begin now-latest -->"):p.index("<!-- gp:end now-latest -->")]
        self.assertEqual(re.findall(r'href="#(j-[\d-]+)"', latest), ["j-0105-2", "j-0105-1", "j-0103-1"])

    def test_the_ore_blocks(self):
        p = self.built()
        self.assertIn("<b>6,000</b><small>2 rocks · 70% of clusters</small>", p)
        self.assertIn('class="band bulk"', p)                 # q350: the big part of every rock
        self.assertIn('class="band skip"', p)                 # q410: below the run's skip_below 450
        self.assertIn('class="band take held"', p)            # q640: at or above the run's min_quality 600, and held
        self.assertIn("Mined by hand", p)
        self.assertIn('<span class="plus">+5</span>', p)      # the newest report of Alpha, not the older +2
        self.assertNotIn('<span class="plus">+2</span>', p)
        held = p[p.index("<!-- gp:begin ore-held Glimmer -->"):p.index("<!-- gp:end ore-held Glimmer -->")]
        self.assertIn("0.00 and 1 not read", held)            # an amount not read is never a zero
        st = self.state()
        st["lots"] = [l for l in st["lots"] if l["ore"] != "Glimmer"]
        self.set_state(st)
        p = self.built()
        held = p[p.index("<!-- gp:begin ore-held Glimmer -->"):p.index("<!-- gp:end ore-held Glimmer -->")]
        self.assertIn("None held.", held)

    def test_the_tables_of_the_dashboard(self):
        p = self.built()
        self.assertIn('<td class="n">5.0</td>', p)             # Alpha is 5.0 Gm from home (3, 4, 0)
        self.assertIn('<span class="chip acc">Yours</span>', p)
        self.assertIn("<td>Launch</td>", p)
        self.assertIn("tap: Dock", p)
        self.assertIn("Salvage: Pull", p)
        self.assertNotIn("<td>Fire</td>", p)                  # flown: not listed
        self.assertIn("Slagite", p)

    def test_a_block_with_an_unknown_ore_stops_the_build(self):
        self.set_page(self.page().replace("ore-facts Glimmer -->", "ore-facts Unobtanium -->"))
        self.assertEqual(self.build(), 1)
        self.assertTrue(any("ore-facts Unobtanium" in l for l in self.log), self.log)
        self.assertFalse(self.paths.plan_out.exists(), "a build that stopped wrote plan.json")


class TestShots(unittest.TestCase):
    def test_every_section_in_both_widths_headless(self):
        page = (FIXTURE / "page.html").read_text(encoding="utf-8")
        shots = gp.shot_list(page)
        names = [s[0] for s in shots]
        self.assertIn("01-now-1920", names)
        self.assertIn("01-now-1000", names)
        self.assertIn("99-now-3840", names)
        self.assertEqual(len([n for n in names if n.endswith("-1920")]), 9)
        cmd = gp.shot_command("edge", "/tmp/p", FIXTURE / "page.html", "/tmp/x.png", "&only=now", 1920, 2600, "dark")
        self.assertIn("--headless=new", cmd)
        self.assertTrue(cmd[-1].endswith("?theme=dark&only=now"), cmd[-1])
        self.assertNotIn("#", cmd[-1])                        # a fragment gave blank shots

    def test_each_section_at_its_own_full_height(self):     # T069 B finding 2
        page = (FIXTURE / "page.html").read_text(encoding="utf-8")
        secs = re.findall(r'<section class="sec" id="([\w-]+)"', page)
        heights = {1920: {secs[0]: 7300, secs[1]: 1200}, 1000: {secs[0]: 40000}}
        shots = {s[0]: s for s in gp.shot_list(page, heights=heights)}
        self.assertEqual(shots[f"01-{secs[0]}-1920"][3], 7300 + gp.SHOT_PAD)
        self.assertEqual(shots[f"02-{secs[1]}-1920"][3], 1200 + gp.SHOT_PAD)
        self.assertEqual(shots[f"01-{secs[0]}-1000"][3], gp.SHOT_MAX_H)      # taller than the browser draws: cut, and said
        self.assertEqual(shots[f"02-{secs[1]}-1000"][3], gp.fixed_height(1000))  # not measured: the fixed height
        self.assertEqual(shots["00-top"][3], 1080)

    def test_the_heights_are_read_from_a_copy_of_the_page(self):
        page = (FIXTURE / "page.html").read_text(encoding="utf-8")
        copy = gp.measure_page(page, FIXTURE)
        self.assertIn(f'<base href="{FIXTURE.resolve().as_uri()}/">', copy)  # the pictures load from the page's folder
        self.assertEqual(copy.count("data-gp-heights"), 1)
        self.assertLess(copy.index("data-gp-heights"), copy.lower().rindex("</body>"))
        self.assertNotIn(".open = true", copy)                              # the folds stay as the page opens them
        self.assertEqual(page, (FIXTURE / "page.html").read_text(encoding="utf-8"))
        dom = '<html data-theme="light" data-gp-heights="{&quot;now&quot;:3402,&quot;rules&quot;:5093,&quot;x&quot;:-1}"><body>'
        self.assertEqual(gp.heights_from_dom(dom), {"now": 3402, "rules": 5093})
        self.assertEqual(gp.heights_from_dom("<html><body>"), {})
        self.assertEqual(gp.heights_from_dom('<html data-gp-heights="{broken">'), {})
        cmd = gp.measure_command("edge", "/tmp/p", FIXTURE / "page.html", 1000)
        self.assertIn("--dump-dom", cmd)
        self.assertIn("--window-size=1000,1200", cmd)


class Snapshot:
    """What a build may write: the page, plan.json and history/, as bytes."""

    def __init__(self, paths):
        self.page = paths.page.read_bytes()
        self.plan = paths.plan_out.read_bytes() if paths.plan_out.exists() else None
        self.history = tree_hash(paths.history)

    def __eq__(self, other):
        return (self.page, self.plan, self.history) == (other.page, other.plan, other.history)


class Refuses(Base):
    """Helpers for a build that must stop with nothing written, naming what is wrong."""

    def refuses(self, words, built_first=False):
        before = Snapshot(self.paths)
        rc = self.build()
        self.assertEqual(rc, 1, "build passed, but it should stop: " + words + "\n" + "\n".join(self.log))
        self.assertTrue(any(words in line for line in self.log), f"no line says {words!r}:\n" + "\n".join(self.log))
        self.assertTrue(Snapshot(self.paths) == before, "a build that stopped wrote the page, plan.json or history/")
        self.assertEqual([p for p in self.paths.page.parent.rglob("*.tmp")], [])

    def state_says(self, change, words):
        st = self.state()
        change(st)
        self.set_state(st)
        self.refuses(words)
        self.fails_with(words)


class TestBuildWritesOnlyAGoodPage(Refuses):          # T069 finding 1
    def setUp(self):
        super().setUp()
        self.built()

    def test_markup_that_would_break_the_page_writes_nothing(self):
        for aim in ("Text with <b>an open tag", "Text <!-- oops", "<b>x</b></div></article></section>"):
            with self.subTest(aim=aim):
                self.state_says(lambda st: st["objectives"][0].__setitem__("aim", aim), "state.objectives[0].aim")

    def test_the_page_as_built_is_checked_before_it_is_written(self):
        # each passes the state file's own rules and breaks only the page it lands in
        for aim, words in (('<a href="#nowhere">x</a>', "points to #nowhere"),
                           ('<span class="k seen">ref · wrong</span>', 'must start with the word "seen"')):
            with self.subTest(aim=aim):
                st = self.state()
                st["objectives"][0]["aim"] = aim
                self.set_state(st)
                self.assertEqual(gp.validate_state(st), [])
                self.refuses(words)
                self.assertTrue(any("the page as built would fail" in l for l in self.log), self.log)

    def test_the_inline_rules(self):
        for html_, words in (("x</b>", "</b> closes nothing"), ("<b><i>x</b></i>", "</b> closes <i> first"),
                             ("<b/>", "must be written <b></b>"), ("<!DOCTYPE x>", "no comment, declaration"),
                             ("<?x?>", "no comment, declaration"), ("a ]]> b", "no comment, declaration"),
                             ("<div>x</div>", "<div> is not allowed"), ('<b onclick="x()">x</b>', "attribute onclick"),
                             ('<a href="https://example.com">x</a>', "a link must point into the page"),
                             ('<span class="k rumor">rumor</span>', "a mark of an unknown kind"), ("<b>open", "<b> is never closed")):
            with self.subTest(html=html_):
                st = self.state()
                st["objectives"][0]["aim"] = html_
                errs = gp.validate_state(st)
                self.assertTrue(any(words in e for e in errs), errs)
        st = self.state()
        st["objectives"][0]["aim"] = "Fine: <b>bold</b>, <a href=\"#haul\">a link</a>, a <br> and a < b."
        self.assertEqual(gp.validate_state(st), [])


class TestCleanFailures(Refuses):                    # T069 finding 2: a message naming the field, never a traceback
    def test_the_inputs_that_crashed_the_tool(self):
        def runs(f):
            return lambda st: f(st["plan"]["runs"])
        cases = [
            (runs(lambda r: r.__setitem__(0, "x")), "state.plan.runs[0]: should be an object"),
            (runs(lambda r: r[0].__setitem__("targets", 5)), "state.plan.runs[0].targets: should be a list"),
            (runs(lambda r: r[0].__setitem__("targets", [5])), "state.plan.runs[0].targets[0]: should be an object"),
            (runs(lambda r: r[0]["targets"][0].__setitem__("skip_below", 5000)), "state.plan.runs[0].targets[0].skip_below"),
            (runs(lambda r: r[0].__setitem__("status", "flying")), "state.plan.runs[0].status: not a status"),
            (runs(lambda r: r.append(dict(r[0]))), "state.plan.runs: id 'run-1' is used twice"),
            (lambda st: st["plan"].__setitem__("current_run", "nope"), "state.plan.current_run: no run 'nope'"),
            (lambda st: st["plan"].__setitem__("sell", ["x"]), "state.plan.sell[0]: should be an object"),
            (lambda st: st["plan"].__setitem__("sell", 5), "state.plan.sell: should be a list"),
            (lambda st: st["lots"][0].__setitem__("scu", "9" * 400), "state.lots[0].scu: an amount as read"),
            (lambda st: st["lots"][0].__setitem__("scu", "٣.٧"), "state.lots[0].scu: an amount as read"),
            (lambda st: st["lots"][0].__setitem__("scu", "0.80\n"), "state.lots[0].scu: an amount as read"),
            (lambda st: st["objectives"][0]["materials"][0].__setitem__("need_scu", "2.5 SCU"), "need_scu: an amount is typed as read"),
            (lambda st: st.__setitem__("updated", "0001-01-01T00:00:00-08:00"), "state.updated: a time in the year 1"),
            (lambda st: st["orders"][0].__setitem__("ready_at", "9999-12-31T23:59:59+14:00"), "a time in the year 9999"),
            (lambda st: st["objectives"][0].__setitem__("n", 10 ** 400), "state.objectives[0].n: an objective's number"),
            (lambda st: st["objectives"][0].__setitem__("n", 0), "state.objectives[0].n: an objective's number"),
        ]
        for change, words in cases:
            with self.subTest(words=words):
                self.fresh()
                self.state_says(change, words)

    def test_a_day_that_is_no_date(self):
        p = self.page().replace('id="day-0103"', 'id="day-0230"').replace("journal-day 0103", "journal-day 0230").replace('id="j-0103-', 'id="j-0230-')
        self.set_page(p)
        self.refuses("journal-day 0230: 0230 is not a day of 2026")
        self.fails_with('a day needs id="day-MMDD" with a real month and day')
        p = p.replace("0230", "0229")                   # Feb 29: a day of the leap years only; a day after Jan 6 is in 2026
        self.set_page(p)
        self.refuses("0229 is not a day of 2026")

    def test_a_block_that_fails_stops_the_build_without_a_traceback(self):
        def boom(ctx, arg):
            raise RuntimeError("a bug")
        with mock.patch.dict(gp.BLOCKS, {"now-where": boom}):
            self.refuses("now-where: could not be made (RuntimeError: a bug)")
            self.fails_with("now-where: could not be made (RuntimeError: a bug)")

    def test_a_check_that_fails_is_reported_not_raised(self):
        self.built()
        with mock.patch.object(gp, "check_marks", side_effect=RuntimeError("a bug")):
            self.fails_with("marks: the check could not run (RuntimeError: a bug)")

    def test_an_unreadable_page_or_state(self):
        self.paths.state.write_text("{", encoding="utf-8")
        self.refuses("cannot read it")
        self.set_state(json.loads((FIXTURE / "state.json").read_text(encoding="utf-8")))
        self.paths.page.write_bytes(b"\xff\xfe not utf-8")
        self.assertEqual(self.build(), 1)
        self.assertTrue(any("nothing written" in l and "not UTF-8 text" in l for l in self.log), self.log)
        self.assertEqual(self.check(), 1)
        self.assertTrue(any("cannot read the page" in l and "not UTF-8 text" in l for l in self.log), self.log)

    def test_files_too_big(self):
        st = self.state()
        st["lots"] += [dict(st["lots"][0]) for _ in range(9000)]
        self.set_state(st)
        self.refuses("the tool reads a state file of at most")


def blk(page, name):
    m = re.search(r"[ \t]*<!-- gp:begin %s -->.*?<!-- gp:end %s -->\n?" % (re.escape(name), re.escape(name)), page, re.S)
    assert m, name
    return m


class TestRequiredBlocks(Refuses):                   # T069 finding 3
    def setUp(self):
        super().setUp()
        self.built()

    def test_a_block_cut_out_and_typed_by_hand(self):
        for name in ("now-orders", "stamp", "now-where", "toc", "held-other"):
            with self.subTest(name=name):
                self.fresh()
                p = self.page()
                m = blk(p, name)
                self.set_page(p[:m.start()] + "<p>Typed by hand: 99 SCU.</p>\n" + p[m.end():])
                self.fails_with(f"the page needs the block {name} exactly once, and has it 0 times")
                self.refuses(f"needs the block {name} exactly once")

    def test_a_block_twice(self):
        p = self.page()
        m = blk(p, "now-where")
        self.set_page(p[:m.end()] + m.group(0) + p[m.end():])
        self.fails_with("the page needs the block now-where exactly once, and has it 2 times")

    def test_an_ore_card_without_its_blocks(self):
        p = self.page()
        m = blk(p, "ore-held Glimmer")
        self.set_page(p[:m.start()] + p[m.end():])
        self.fails_with("the ore card #ore-glimmer needs ore-held Glimmer once")
        p = self.page()
        i = p.index("<section class=\"sec\" id=\"crafting\"")
        self.set_page(p[:i] + m.group(0) + p[i:])          # ...and the block outside any ore card
        self.fails_with("ore-held Glimmer at line")

    def test_a_journal_day_without_its_block(self):
        p = self.page()
        m = blk(p, "journal-day 0103")
        self.set_page(p[:m.start()] + p[m.end():])
        self.fails_with("the journal day #day-0103 needs journal-day 0103 once")

    def test_a_recipe_without_its_table(self):
        p = self.page()
        m = blk(p, "recipe-held part")
        self.set_page(p[:m.start()] + p[m.end():])
        self.fails_with("the recipe 'part' of the state file has no recipe-held part")

    def test_a_standing_without_its_ladder(self):           # T055 stage B: the standing is typed once, shown by its block
        p = self.page()
        m = blk(p, "standing guild")
        self.set_page(p[:m.start()] + '<p class="note">The Guild: about 100.</p>\n' + p[m.end():])
        self.fails_with("the standing 'guild' of the state file needs its ladder, standing guild, once on the page, and has it 0 times")
        self.refuses("needs its ladder")


class TestStageB(Refuses):                            # T055 stage B: the standing ladder, the ores with no card, old tags
    def test_the_standing_ladder_reads_the_state_file(self):
        lad = blk(self.built(), "standing guild").group(0)
        self.assertIn('<div class="rung here" role="listitem"><b>Neutral</b><span class="num">0 · now ≈100</span></div>', lad)
        self.assertIn('<div class="rung goal" role="listitem"><b>Trusted</b><span class="num">500 · the part</span></div>', lad)
        self.assertIn("<b>The Guild:</b> ≈100 of 500. Counted from the log, never read in the game.", lad)
        st = self.state()
        st["standing"][0]["value"] = "750"
        self.set_state(st)
        lad = blk(self.built(), "standing guild").group(0)
        self.assertIn('<div class="rung here goal" role="listitem"><b>Trusted</b><span class="num">500 · now ≈750 · the part</span></div>', lad)
        self.assertIn('<div class="rung" role="listitem"><b>Neutral</b><span class="num">0</span></div>', lad)
        st["standing"][0]["value"] = "500"                  # a standing at a rank's figure has that rank
        self.set_state(st)
        self.assertIn('<div class="rung here goal" role="listitem"><b>Trusted</b><span class="num">500 · now ≈500 · the part</span></div>',
                      blk(self.built(), "standing guild").group(0))
        st["standing"][0]["value"] = "not read"             # a standing is a whole number (T069 B finding 4)
        self.set_state(st)
        self.refuses("state.standing[0].value: a standing is a whole number of zero or more")

    def test_the_ladder_prints_its_figures_and_its_mark(self):   # stage B fix round: the review's mutations 3 to 5
        lad = blk(self.built(), "standing guild").group(0)
        self.assertIn('<div class="rung" role="listitem"><b>Elite</b><span class="num">2,000</span></div>', lad)
        self.assertIn('≈100 of 500. Counted from the log, never read in the game. <span class="k inf">worked out · counted</span></p>', lad)
        st = self.state()
        st["standing"][0]["known"] = {"kind": "seen", "what": "mobiGlas"}   # read in the game: no "≈"
        st["standing"][0]["value"] = "2,000"
        self.set_state(st)
        lad = blk(self.built(), "standing guild").group(0)
        self.assertNotIn("≈", lad)
        self.assertIn('<div class="rung here" role="listitem"><b>Elite</b><span class="num">2,000 · now 2,000</span></div>', lad)
        self.assertIn('<b>The Guild:</b> 2,000 of 500. Counted from the log, never read in the game. <span class="k seen">seen · mobiGlas</span></p>', lad)

    def test_each_standing_draws_its_own_ladder(self):      # stage B fix round: state.ranks holds one ladder per standing id
        p = self.page().replace("<!-- gp:begin standing guild -->\n    <!-- gp:end standing guild -->",
                                "<!-- gp:begin standing guild -->\n    <!-- gp:end standing guild -->\n"
                                "    <!-- gp:begin standing rivals -->\n    <!-- gp:end standing rivals -->")
        self.assertIn("standing rivals", p)
        self.set_page(p)
        st = self.state()
        st["standing"].append({"id": "rivals", "who": "The Rivals", "value": "40", "known": {"kind": "inf", "what": "counted"}, "goal_at": 90})
        st["ranks"]["rivals"] = [{"name": "Stranger", "at": 0}, {"name": "Friend", "at": 90}]
        self.set_state(st)
        page = self.built()
        guild, rivals = blk(page, "standing guild").group(0), blk(page, "standing rivals").group(0)
        self.assertIn("<b>Trusted</b>", guild)
        self.assertNotIn("Stranger", guild)
        self.assertIn('<div class="rung here" role="listitem"><b>Stranger</b><span class="num">0 · now ≈40</span></div>', rivals)
        self.assertIn('<div class="rung goal" role="listitem"><b>Friend</b><span class="num">90</span></div>', rivals)
        self.assertNotIn("Trusted", rivals)
        self.assertEqual(self.check(), 0, "\n".join(self.log))

    def test_a_standing_has_one_ladder(self):               # stage B fix round: the review's mutation 6
        p = self.built()
        m = blk(p, "standing guild")
        self.set_page(p[:m.end()] + m.group(0) + p[m.end():])
        self.fails_with("the standing 'guild' of the state file needs its ladder, standing guild, once on the page, and has it 2 times")
        self.refuses("and has it 2 times")

    def test_a_ladder_needs_its_standing_and_the_ranks(self):
        p = self.page().replace("<!-- gp:begin standing guild -->\n    <!-- gp:end standing guild -->",
                                "<!-- gp:begin standing guild -->\n    <!-- gp:end standing guild -->\n"
                                "    <!-- gp:begin standing nobody -->\n    <!-- gp:end standing nobody -->")
        self.set_page(p)
        self.refuses("standing nobody: no standing 'nobody' in the state file")
        self.fresh()
        self.state_says(lambda st: (st.pop("ranks"), st["standing"][0].pop("goal_at")),
                        "state.standing[0]: the standing 'guild' has no ladder; give it one, state.ranks.guild")

    def test_a_lot_of_an_ore_with_no_card_has_a_home(self):
        other = blk(self.built(), "held-other").group(0)
        self.assertIn("Every ore held has its card on this page.", other)
        st = self.state()
        st["lots"].append({"ore": "Cobalt", "q": 410, "scu": "0.30", "at": "Port Alpha", "known": {"kind": "seen", "what": "log"}})
        self.set_state(st)
        other = blk(self.built(), "held-other").group(0)
        self.assertIn('<td class="cname">Cobalt</td><td class="n">q410</td><td class="n">0.30</td><td>Port Alpha <span class="k seen">seen · log</span></td>', other)
        self.assertNotIn("Ferrite", other)                  # an ore with a card is shown there, not here

    def test_the_ores_with_no_card_in_order(self):          # stage B fix round: the review's mutation 2
        st = self.state()
        st["lots"] += [{"ore": "Cobalt", "q": 300, "scu": "0.10", "at": "Port Alpha", "known": {"kind": "seen"}},
                       {"ore": "Cobalt", "q": None, "scu": "0.20", "at": "Port Alpha", "known": {"kind": "seen"}},
                       {"ore": "Cobalt", "q": 410, "scu": "0.30", "at": "Port Alpha", "known": {"kind": "seen"}},
                       {"ore": "Azurite", "q": 100, "scu": "0.40", "at": "Port Alpha", "known": {"kind": "seen"}}]
        self.set_state(st)
        other = blk(self.built(), "held-other").group(0)
        rows = re.findall(r'<td class="cname">(\w+)</td><td class="n">([^<]+)</td><td class="n">([0-9.]+)</td>', other)
        self.assertEqual(rows, [("Azurite", "q100", "0.40"), ("Cobalt", "q410", "0.30"), ("Cobalt", "q300", "0.10"),
                                ("Cobalt", gp.UNREAD, "0.20")])    # by ore, then the best quality first, unread last

    def test_a_card_typed_inside_a_block_is_no_card(self):  # stage B fix round: the review's mutation 1
        st = self.state()
        st["lots"].append({"ore": "Cobalt", "q": 410, "scu": "0.30", "at": "Port Alpha", "known": {"kind": "seen"}})
        self.set_state(st)
        p = self.built()
        m = blk(p, "held-other")
        stray = '<article class="ore" id="ore-cobalt"><h3>Cobalt</h3></article>\n'
        i = m.group(0).index("<!-- gp:end held-other -->")
        self.set_page(p[:m.start()] + m.group(0)[:i] + stray + m.group(0)[i:] + p[m.end():])
        self.assertEqual(self.build(), 0, "\n".join(self.log))   # the block is written again, and Cobalt stays in it
        other = blk(self.page(), "held-other").group(0)
        self.assertIn('<td class="cname">Cobalt</td>', other)
        self.assertNotIn("<article", other)

    def test_an_old_source_tag_fails(self):
        for tag in ('<span class="src">UEX</span>', '<small class="src">UEX</small>', '<span class="src x">UEX</span>',
                    '<b class="note src">UEX</b>'):            # any element with the class src (T069 B finding 4)
            with self.subTest(tag=tag):
                self.fresh()
                p = self.built().replace("<p>Done on day one.", "<p>Done on day one. " + tag)
                self.set_page(p)
                self.fails_with("an old source tag <" + tag[1:tag.index(">") + 1])
                self.refuses("an old source tag")


class TestSecondBuild(Refuses):                       # T069 finding 4
    def test_a_call_under_a_block_that_writes_headings(self):
        p = self.page()
        i = p.index("<!-- gp:end now-objectives -->") + len("<!-- gp:end now-objectives -->")
        self.set_page(p[:i] + '\n<div data-call id="call-x"><p class="q">Q?</p><p class="rec"><b>Suggested</b> R</p></div>' + p[i:])
        self.built()
        st = self.state()
        st["objectives"][1]["title"] = "A new title for the shelf"
        self.set_state(st)
        self.built()
        before = Snapshot(self.paths)
        self.assertEqual(self.build(), 0, "\n".join(self.log))
        self.assertIn("build: nothing changed", self.log)
        self.assertTrue(Snapshot(self.paths) == before)
        calls = blk(self.page(), "now-calls").group(0)
        self.assertIn('<a href="#call-x">Now</a>', calls)    # no heading a block wrote in the label

    def test_a_plan_link_to_a_box_whose_heading_a_block_writes(self):
        st = self.state()
        st["objectives"][1]["plan"] = "#next"              # #next's h3 is the current objective's title
        self.set_state(st)
        self.built()
        self.assertIn('<a href="#next">Plans › Stock the shelf</a>', self.page())
        st["objectives"][0]["title"] = "Haul it all"
        self.set_state(st)
        self.built()
        self.assertIn('<a href="#next">Plans › Stock the shelf</a>', self.page())
        self.assertEqual(self.build(), 0)
        self.assertIn("build: nothing changed", self.log)

    def test_a_check_in_an_ore_card_is_labeled_with_the_card(self):
        p = self.page()
        i = p.index("<!-- gp:end ore-held Ferrite -->") + len("<!-- gp:end ore-held Ferrite -->")
        self.set_page(p[:i] + '\n<p data-check id="chk-f"><span class="q">Does it crack?</span></p>' + p[i:])
        self.built()
        self.assertIn('<a href="#chk-f">Ores › Ferrite</a>', blk(self.page(), "now-checks").group(0))

    def test_a_check_in_a_box_inside_a_dossier_names_both(self):
        p = self.page().replace("<p>Done on day one.",
                                '<div class="part"><h4>The parts list</h4><p data-check id="chk-in"><span class="q">Is it all there?</span></p></div>\n'
                                "    <p>Done on day one.", 1)
        self.set_page(p)
        self.assertIn('<a href="#chk-in">Plans › Craft the part › The parts list</a>', blk(self.built(), "now-checks").group(0))

    def test_blocks_that_do_not_settle_stop_the_build(self):
        n = iter(range(1000))
        with mock.patch.dict(gp.BLOCKS, {"stamp": lambda ctx, arg: f"<p>{next(n)}</p>"}):
            self.refuses("stamp does not settle: built twice it comes out different")


class TestStateRules(Base):                           # the state file's shape, each rule once (T069 finding 6)
    def errs(self, change):
        st = self.state()
        change(st)
        return gp.validate_state(st)

    def assertErr(self, change, words):
        errs = self.errs(change)
        self.assertTrue(any(words in e for e in errs), f"{words!r} not in {errs}")

    def test_each_rule(self):
        def o(i=0):
            return lambda st: st["objectives"][i]
        cases = [
            (lambda st: st.__setitem__("schema", 2), "state.schema: this tool knows schema 1"),
            (lambda st: st["objectives"][1].__setitem__("id", "haul"), "id 'haul' is used twice"),
            (lambda st: st["objectives"][1].__setitem__("n", 2), "number 2 is used twice"),
            (lambda st: st["objectives"][1].__setitem__("status", "in_progress"), "are all in progress"),
            (lambda st: st["orders"].append(dict(st["orders"][0])), "state.orders: id 'alpha-ferrite' is used twice"),
            (lambda st: st["recipes"]["haul"].__setitem__("objective", "nothing"), "state.recipes.haul.objective: no objective 'nothing'"),
            (lambda st: st["recipes"]["haul"].__setitem__("objective", "stock"), "objective 'stock' lists no materials"),
            (lambda st: st["recipes"].__setitem__("x", {"title": "X"}), "state.recipes.x: needs an objective or materials"),
            (lambda st: st.__setitem__("updated", "2027-01-06T08:00:00"), "a time needs its offset"),
            (lambda st: st.__setitem__("updated", "yesterday"), "not a time"),
            (lambda st: st["lots"][0].__setitem__("scu", "0,80"), "state.lots[0].scu: an amount as read"),
            (lambda st: st["orders"][0]["lots"][0].__setitem__("scu", "lots"), "state.orders[0].lots[0].scu: an amount as read"),
            (lambda st: st["lots"][0].__setitem__("q", 1200), "a quality is a whole number from 0 to 1000"),
            (lambda st: st["lots"][0].__setitem__("q", True), "a quality is a whole number"),
            (lambda st: st["objectives"][0].__setitem__("plan", "haul"), "should be a link into the page (#id)"),
            (lambda st: st["objectives"][0].__setitem__("id", "bad id!"), "not a valid id: 'bad id!'"),
            (lambda st: st["objectives"][0].__setitem__("id", "haul\n"), "not a valid id"),
            (lambda st: st["objectives"][0].__setitem__("status", "doing"), "not a status: 'doing'"),
            (lambda st: st["orders"][0].__setitem__("state", "collected"), "not an order state: 'collected'"),
            (lambda st: st["objectives"][0]["slots"][0].__setitem__("have", "yes"), "should be true or false"),
            (lambda st: st["lots"][0].pop("known"), "state.lots[0].known: missing"),
            (lambda st: st["objectives"][0].__setitem__("title", "  "), "state.objectives[0].title: should be a text"),
            (lambda st: st["lots"][0]["known"].__setitem__("what", "the list less the part"), "at most 2 words"),
            (lambda st: st["objectives"][0]["slots"][2].__setitem__("v", "{standing:nobody}"), "{standing:nobody} names no standing"),
            (lambda st: st["standing"].append(dict(st["standing"][0])), "state.standing: id 'guild' is used twice"),
            (lambda st: st.__setitem__("pinned_ids", "now"), "state.pinned_ids: should be a list"),
            (lambda st: st.__setitem__("home", {"name": "X"}), "state.home.place: missing"),
            (lambda st: st.__setitem__("recipes", {"bad id": {"title": "X", "materials": [{"ore": "Ferrite"}]}}), "state.recipes.bad id: not a valid id"),
            (lambda st: st["ranks"]["guild"].reverse(), "state.ranks.guild: the ranks go up"),
            (lambda st: st["ranks"]["guild"].append(dict(st["ranks"]["guild"][-1])), "state.ranks.guild: the ranks go up"),
            (lambda st: st["ranks"]["guild"][1].__setitem__("at", "500"), "state.ranks.guild[1].at: should be a whole number"),
            (lambda st: st["standing"][0].__setitem__("goal_at", 600), "state.standing[0].goal_at: 600 is no rank in state.ranks.guild"),
            (lambda st: st.__setitem__("ranks", [{"name": "Neutral", "at": 0}]), "state.ranks: should be an object"),
            (lambda st: st["ranks"].__setitem__("rivals", [{"name": "Neutral", "at": 0}]), "state.ranks.rivals: names no standing (the ids: guild)"),
            (lambda st: st["ranks"].__setitem__("guild", []), "state.ranks.guild: a ladder needs at least one rank"),
            (lambda st: st["ranks"].pop("guild"), "state.standing[0]: the standing 'guild' has no ladder"),
            (lambda st: st["standing"].append({"who": "X", "value": "5", "known": {"kind": "inf"}, "goal_at": 0}),
             "state.standing[1].goal_at: a goal needs the standing's id"),
            # T069 B finding 4: a standing is a whole number of zero or more
            (lambda st: st["standing"][0].__setitem__("value", "-50"), "state.standing[0].value: a standing is a whole number of zero or more"),
            (lambda st: st["standing"][0].__setitem__("value", "about 120"), "state.standing[0].value: a standing is a whole number"),
            (lambda st: st["standing"][0].__setitem__("value", "1,20"), "state.standing[0].value: a standing is a whole number"),
            (lambda st: st["standing"][0].__setitem__("value", "0120"), "state.standing[0].value: a standing is a whole number"),
            (lambda st: st["standing"][0].__setitem__("value", "1" * 10), "state.standing[0].value: a standing is a whole number"),
            (lambda st: st["standing"][0].__setitem__("value", "120\n"), "state.standing[0].value: a standing is a whole number"),
            (lambda st: st["standing"][0].__setitem__("value", "１２０"), "state.standing[0].value: a standing is a whole number"),
            (lambda st: st["standing"][0].__setitem__("value", 120), 'state.standing[0].value: a number where text belongs (write "120")'),
        ]
        for change, words in cases:
            with self.subTest(words=words):
                self.assertErr(change, words)
        self.assertEqual(gp.validate_state(self.state()), [])
        for v in ("0", "1200", "1,200", "95,250", "999,999,999"):
            with self.subTest(value=v):
                self.assertEqual(self.errs(lambda st: st["standing"][0].__setitem__("value", v)), [])


class TestPlanJson(Base):                             # what plan.json holds (T069 finding 6)
    def plan(self):
        self.built()
        return json.loads(self.paths.plan_out.read_text(encoding="utf-8"))

    def test_every_key_from_the_state_file(self):
        st = self.state()
        st["plan"]["sell"] = [{"what": "Ferrite", "scu": 1.2, "where": "Home Port"}]
        self.set_state(st)
        p = self.plan()
        self.assertEqual(p["current_run"], "run-1")
        self.assertEqual(p["timers"], [{"id": "order-alpha-ferrite", "kind": "refinery", "label": "Ferrite from the field",
                                        "location": "Alpha Station", "ready_at": "2027-01-06T09:30:00-08:00"}])
        self.assertEqual(p["objectives"][0]["materials"], [{"name": "Ferrite", "need_scu": 2.5, "held_scu": 0.8, "min_quality": 400}])
        self.assertEqual(p["sell"], st["plan"]["sell"])
        self.assertEqual(p["runs"], st["plan"]["runs"])
        self.assertEqual(p["preflight"], ["Plug in the stick."])
        self.assertEqual(p["notes"][1], "The Guild standing is about 100.")    # the token, filled from `standing`
        self.assertEqual(p["refine_method"], "Fast Careful Method")

    def test_long_texts_are_cut_and_the_cut_is_said(self):
        st = self.state()
        st["objectives"][0]["title"] = "Title " * 60
        st["plan"]["notes"] = ["Note " * 70]
        st["orders"][0]["label"] = "Label " * 20
        self.set_state(st)
        p = self.plan()
        self.assertLessEqual(len(p["objectives"][0]["title"]), 300)
        self.assertLessEqual(len(p["notes"][0]), 300)
        self.assertLessEqual(len(p["timers"][0]["label"]), 80)
        for where in ("objectives[0].title", "plan.notes[0]", "orders[0].label"):
            self.assertTrue(any(l.startswith("cut    plan.json, " + where) for l in self.log), self.log)
        self.assertEqual(gp.plan_left_out(p, self.paths), "")

    def test_the_quality_floor_counts_a_lot_at_the_floor(self):
        st = self.state()
        st["lots"][1]["q"] = 400                          # 1.2 SCU at exactly the floor of 400
        st["orders"][0]["lots"][0]["q"] = 300             # due, but below the floor: not counted
        self.set_state(st)
        p = self.plan()
        self.assertEqual(p["objectives"][0]["materials"][0]["held_scu"], 2.0)
        page = self.page()
        self.assertIn("<b>2.00</b> of 2.50 SCU", page)
        self.assertNotIn("due at", blk(page, "now-objectives").group(0))

    def test_a_missing_plan_json(self):
        self.built()
        self.paths.plan_out.unlink()
        self.fails_with("does not exist (run build)")

    def test_a_plan_that_normalize_would_cut_writes_nothing(self):
        self.built()
        before = Snapshot(self.paths)
        st = self.state()
        st["plan"]["runs"][0]["legs"][0]["view"] = "teleport"
        self.set_state(st)
        self.assertEqual(self.build(), 1)
        self.assertTrue(any("would leave out" in l for l in self.log), self.log)
        self.assertTrue(Snapshot(self.paths) == before)


class TestWhatThePageShows(Base):                     # user-visible output, each rule once (T069 findings 6 and 8)
    def test_text_is_escaped(self):
        st = self.state()
        st["objectives"][0]["title"] = 'Haul <b>this</b> & "that"'
        st["ships"][0]["at"] = "<img src=x>"
        self.set_state(st)
        p = self.built()
        self.assertIn("Haul &lt;b&gt;this&lt;/b&gt; &amp; &quot;that&quot;", p)
        self.assertIn("&lt;img src=x&gt;", p)
        self.assertNotIn("<img src=x>", p)

    def test_a_single_lot_as_typed_and_a_sum_to_two_decimals(self):
        st = self.state()
        st["objectives"][0]["materials"][0].pop("min_quality")
        st["lots"] = [st["lots"][1], st["lots"][2]]       # one Ferrite lot left: "1.2"
        st["orders"] = []
        self.set_state(st)
        p = self.built()
        self.assertIn("<b>1.2</b> of 2.50 SCU", p)
        st["lots"].append({"ore": "Ferrite", "q": 500, "scu": "0.105", "at": "Home Port", "known": {"kind": "seen"}})
        st["lots"].append({"ore": "Ferrite", "q": 500, "scu": "0.02", "at": "Home Port", "known": {"kind": "seen"}})
        self.set_state(st)
        p = self.built()
        self.assertIn("<b>1.33</b> of 2.50 SCU", p)       # 1.2 + 0.105 + 0.02 = 1.325, half up
        st["lots"] = st["lots"][2:]
        self.set_state(st)
        self.assertIn("<b>0.13</b> of 2.50 SCU", self.built())   # 0.125 rounds up, not to even

    def test_a_floor_that_is_still_your_call(self):
        st = self.state()
        m = st["objectives"][0]["materials"][0]
        m.pop("min_quality")
        m["floor_open"] = True
        self.set_state(st)
        meters = blk(self.built(), "now-objectives").group(0)
        self.assertIn('<div class="m-note">2.00 held · q350, q640 · 0.35 due at Alpha Station</div>', meters)
        self.assertNotIn("short", "".join(re.findall(r'<div class="m-note">([^<]*)</div>', meters)))
        self.assertNotIn("covered", meters)
        self.assertNotIn('class="meter ok"', meters)

    def test_lots_without_a_quality(self):
        st = self.state()
        st["lots"].append({"ore": "Ferrite", "q": None, "scu": "3.00", "at": "Home Port", "known": {"kind": "seen"}})
        self.set_state(st)
        p = self.built()
        self.assertIn("3.00 more of a quality not read, not counted", p)   # a floor of 400: not counted, and said so
        self.assertNotIn("below q0", p)
        st["objectives"][0]["materials"][0].pop("min_quality")              # no floor: it counts
        self.set_state(st)
        self.built()
        plan = json.loads(self.paths.plan_out.read_text(encoding="utf-8"))
        self.assertEqual(plan["objectives"][0]["materials"][0]["held_scu"], 5.0)

    def test_an_unread_lot_is_said(self):
        st = self.state()
        st["lots"][1]["scu"] = "not read"
        self.set_state(st)
        self.assertIn("1 lot not read", blk(self.built(), "now-objectives").group(0))

    def test_the_standing_has_one_home(self):
        p = self.built()
        self.assertIn('<span class="v">≈100 of 500</span>', p)
        st = self.state()
        st["standing"][0]["value"] = "250"
        self.set_state(st)
        self.assertIn('<span class="v">≈250 of 500</span>', self.built())
        self.assertEqual(json.loads(self.paths.plan_out.read_text(encoding="utf-8"))["notes"][1], "The Guild standing is about 250.")

    def test_a_time_in_another_offset_prints_in_the_page_time(self):
        st = self.state()
        st["orders"][0]["ready_at"] = "2027-01-06T17:30:00+00:00"
        self.set_state(st)
        self.assertIn("Ready <b>Jan 6, about 9:30 AM</b>", self.built())

    def test_the_year_of_a_day_after_updated(self):
        p = self.page().replace('id="day-0103"', 'id="day-1231"').replace("journal-day 0103", "journal-day 1231").replace('id="j-0103-', 'id="j-1231-')
        self.set_page(p)
        self.assertIn('<time datetime="2026-12-31">Thu, Dec 31</time>', self.built())

    def test_latest_is_the_three_newest(self):
        p = self.page().replace('<li id="j-0105-2">', '<li id="j-0105-3"><time>Night</time><div><b class="hl">Third.</b> More.</div></li>\n      <li id="j-0105-2">')
        self.set_page(p)
        latest = blk(self.built(), "now-latest").group(0)
        self.assertEqual(re.findall(r'href="#(j-[\d-]+)"', latest), ["j-0105-3", "j-0105-2", "j-0105-1"])

    def test_the_controls_list(self):
        rig = json.loads(self.paths.rig.read_text(encoding="utf-8"))
        rig["rows"][1]["where"] = "Thumb <b>button"
        self.paths.rig.write_text(json.dumps(rig), encoding="utf-8")
        p = blk(self.built(), "controls-open").group(0)
        self.assertIn("Thumb &lt;b&gt;button", p)
        self.assertIn("3 functions on 2 controls not yet confirmed in a ship", p)

    def test_calls_copy_no_ids_and_skip_what_sits_in_a_block(self):
        p = self.page().replace('<p class="q">Which lots go first?</p>', '<p class="q">Which <b id="inner">lots</b> go first?</p>')
        m = blk(p, "now-where")
        p = p[:m.start()] + m.group(0).replace("<!-- gp:end now-where -->",
                                                '<div data-call id="in-block"><p class="q">Hidden?</p><p class="rec">No</p></div>\n<!-- gp:end now-where -->') + p[m.end():]
        self.set_page(p)
        calls = blk(self.built(), "now-calls").group(0)
        self.assertIn("Which <b>lots</b> go first?", calls)
        self.assertNotIn("Hidden?", calls)

    def test_a_block_never_writes_a_marker(self):
        p = self.page().replace('<p class="q">Which lots go first?</p>', '<p class="q">Which lots <!-- gp:begin stamp --><!-- gp:end stamp --> go first?</p>')
        self.set_page(p)
        before = Snapshot(self.paths)
        self.assertEqual(self.build(), 1)
        self.assertTrue(any("now-calls wrote a gp marker" in l for l in self.log), self.log)
        self.assertTrue(Snapshot(self.paths) == before)


class TestCheckFailsMore(Base):                       # the page checks, each rule once (T069 findings 6 and 8)
    def setUp(self):
        super().setUp()
        self.built()

    def insert(self, html_):
        self.set_page(self.page().replace("<p>Two trips", html_ + "<p>Two trips", 1))

    def test_links_and_files(self):
        for bad, words in (('<option data-id="nowhere"></option>', "points to #nowhere"),
                           ('<img src="img/none.png" alt="">', "img/none.png is not on disk"),
                           ('<a href="img/none2.png">x</a>', "img/none2.png is not on disk"),
                           ('<img srcset="img/none3.png 2x" src="img/pic.svg" alt="">', "img/none3.png is not on disk"),
                           ('<div style="background:url(img/none4.png)"></div>', "img/none4.png is not on disk"),
                           ('<img src="img/pic%20two.svg" alt="">', "img/pic%20two.svg is not on disk"),
                           ('<a href="../outside.html">x</a>', "is outside the page's folder")):
            with self.subTest(bad=bad):
                self.fresh()
                self.insert(bad)
                self.fails_with(words)
        self.fresh()
        self.insert('<img src="img/pi%63.svg" alt="">')        # %63 is "c": the file is there
        self.assertEqual(self.check(), 0, "\n".join(self.log))

    def test_nothing_from_the_network(self):
        for bad in ('<img src="https:/example.com/a.png" alt="">', '<img src="https:example.com/a.png" alt="">',
                    r'<img src="\\host\share\a.png" alt="">', '<a href="C:\\Temp\\x.html">x</a>', '<a href="/etc/x">x</a>',
                    '<a href="file:///C:/x.html">x</a>', '<a href="javascript:alert(1)">x</a>',
                    '<video poster="https://example.com/p.jpg"></video>', '<img srcset="img/pic.svg 1x, https://example.com/b.png 2x" alt="">',
                    '<a ping="https://example.com/p" href="#now">x</a>', '<object data="https://example.com/x"></object>',
                    '<iframe srcdoc="x"></iframe>', '<meta http-equiv="refresh" content="0;url=https://example.com/">',
                    '<base href="img/">', '<script>fetch("x")</script>',
                    '<div style="background:url(\'//example.com/b.png\')"></div>'):
            with self.subTest(bad=bad):
                self.fresh()
                self.insert(bad)
                self.assertEqual(self.check(), 1, bad)
                self.assertTrue(any("network:" in l for l in self.log), "\n".join(self.log))
        for css in ("body { background: url(https://example.com/b.png); }", '@import"https://example.com/x.css";',
                    'body { background: image-set("https://example.com/a.png" 1x); }', '@import "local.css";'):
            with self.subTest(css=css):
                self.fresh()
                self.set_page(self.page().replace("body { margin: 0; }", css + "\nbody { margin: 0; }", 1))
                self.fails_with("the stylesheet loads")

    def test_two_kinds_on_one_mark(self):
        self.set_page(self.page().replace('<span class="k inf">worked out</span>', '<span class="k inf seen">worked out</span>', 1))
        self.fails_with("a mark of an unknown kind")

    def test_the_journal_rules(self):
        for old, new, words in (('id="day-0105"', 'id="day-5"', 'a day needs id="day-MMDD"'),
                                ('id="j-0105-2"', 'id="j-5"', 'an entry needs id="j-MMDD-n"'),
                                ('id="j-0103-1"', 'id="j-0104-1"', "entry j-0104-1 sits in day-0103"),
                                ('<li id="j-0105-2"><time>Evening</time>', '<li id="j-0105-2">', "entry j-0105-2 has no <time>"),
                                ('<section class="sec" id="journal"', '<section class="sec" id="log"', "journal: no element with id 'journal'")):
            with self.subTest(words=words):
                self.fresh()
                p = self.page()
                self.assertEqual(p.count(old), 1, old)
                self.set_page(p.replace(old, new, 1))
                self.fails_with(words)
        self.fresh()
        p = self.page()
        i = p.index('<details class="day" id="day-0103"')
        self.set_page(p[:i] + '<ol class="log"><li>Outside any day.</li></ol>\n' + p[i:])
        self.fails_with("an entry outside any day")

    def test_the_marker_grammar(self):
        for old, new, words in (("<!-- gp:begin stamp -->", "<!-- gp:begin stomp -->", "unknown block 'stomp'"),
                                ("<!-- gp:begin ore-held Ferrite -->", "<!-- gp:begin ore-held -->", "needs an argument"),
                                ("<!-- gp:begin stamp -->", "<!-- gp:begin stamp now -->", "takes no argument"),
                                ("<!-- gp:begin stamp -->", "<!--gp:begin stamp-->", "a gp marker that is not"),
                                ("<!-- gp:end journal-day 0103 -->", "", "gp:begin journal-day is never ended"),
                                ("<!-- gp:begin stamp -->", "", "gp:end stamp with no begin")):
            with self.subTest(words=words):
                self.fresh()
                p = self.page()
                self.set_page(p.replace(old, new, 1))
                self.fails_with(words)
        self.fresh()
        p = self.page()
        self.set_page(p.replace("<!-- gp:end now-next -->", "<!-- gp:begin stamp -->\n<!-- gp:end now-next -->", 1))
        self.fails_with("gp:begin stamp inside the block now-next")

    def test_a_crlf_page_keeps_its_line_ends(self):
        self.paths.page.write_bytes(self.paths.page.read_bytes().replace(b"\n", b"\r\n"))
        st = self.state()
        st["ships"][0]["at"] = "Elsewhere"
        self.set_state(st)
        self.assertEqual(self.build(), 0, "\n".join(self.log))
        raw = self.paths.page.read_bytes()
        self.assertIn(b"Elsewhere", raw)
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"), "a line end lost its \\r")


class TestHistory(Base):
    def test_a_copy_holds_what_was_there_before(self):
        old_page = self.paths.page.read_bytes()
        self.built()
        copy = [p for p in self.paths.history.iterdir() if p.name.startswith("page.")]
        self.assertEqual([p.read_bytes() for p in copy], [old_page])
        state_copy = [p for p in self.paths.history.iterdir() if p.name.startswith("state.")]
        self.assertEqual([p.read_bytes() for p in state_copy], [self.paths.state.read_bytes()])

    def test_the_state_is_copied_only_when_it_changed(self):
        self.built()
        p = self.page()
        self.set_page(p.replace("Haul the ore home</h3>", "Haul it all home</h3>", 1))    # the page changes, the state not
        self.built()
        names = sorted(x.name for x in self.paths.history.iterdir())
        self.assertEqual(len([n for n in names if n.startswith("page.")]), 2, names)
        self.assertEqual(len([n for n in names if n.startswith("state.")]), 1, names)

    def test_the_newest_copy_by_its_stamp(self):
        h = self.paths.history
        h.mkdir()
        for name in ("state.2027-01-06-080000.json", "state.2027-01-06-080000-2.json", "state.2027-01-05-235959-9.json"):
            (h / name).write_text("{}", encoding="utf-8")
        self.assertEqual(gp.newest_state_copy(h).name, "state.2027-01-06-080000-2.json")

    def test_a_pinned_id_is_never_dropped(self):
        self.built()
        st = self.state()
        st["pinned_ids"].remove("haul")
        self.set_state(st)
        self.fails_with("pinned: 'haul' was pinned in state.")
        self.assertEqual(self.build(), 1)
        self.assertTrue(any("'haul' was pinned" in l for l in self.log), self.log)

    def test_a_rename_is_retried_while_a_reader_holds_the_file(self):
        real, calls = os.replace, []

        def flaky(src, dst):
            calls.append(dst)
            if len(calls) < 3:
                raise PermissionError("held open")
            return real(src, dst)
        with mock.patch.object(gp.os, "replace", side_effect=flaky):
            gp.atomic_write(self.paths.page, b"whole", wait=0)
        self.assertEqual(self.paths.page.read_bytes(), b"whole")
        self.assertEqual(len(calls), 3)


class TestPortable(unittest.TestCase):
    def test_no_f_string_needs_python_3_12(self):
        import io
        import tokenize
        if not hasattr(tokenize, "FSTRING_START"):
            self.skipTest("this Python tokenizes f-strings whole; the file parsing at all is the test")
        src = TOOL.read_text(encoding="utf-8")
        depth, quote, bad = 0, None, set()
        for t in tokenize.generate_tokens(io.StringIO(src).readline):
            if t.type == tokenize.FSTRING_START:
                depth += 1
                if depth == 1:
                    quote = t.string[-1]
                continue
            if t.type == tokenize.FSTRING_END:
                depth -= 1
                continue
            if depth and t.type == tokenize.STRING and ("\\" in t.string or quote in (t.string[0], t.string[-1])):
                bad.add(t.start[0])
        self.assertEqual(sorted(bad), [], "f-strings that Python 3.8 to 3.11 refuse (a backslash or the same quote inside the braces)")

    def test_shots_run_below_normal_with_no_window(self):
        page = FIXTURE / "page.html"
        seen = []

        def run(cmd, **kw):
            seen.append((cmd[-1].split("?")[0].rsplit("/", 1)[-1], kw.get("creationflags"),
                         next(a for a in cmd if a.startswith("--window-size="))))
            if "--dump-dom" in cmd:                         # the measuring run: a copy of the page, never the page
                return mock.Mock(stdout=b'<html data-gp-heights="{&quot;now&quot;:5000}">')
            Path(next(a for a in cmd if a.startswith("--screenshot=")).split("=", 1)[1]).write_bytes(b"png")
        with tempfile.TemporaryDirectory() as d, mock.patch.object(gp, "find_browser", return_value="edge"), \
                mock.patch.object(gp.subprocess, "run", side_effect=run):
            rc = gp.shots(gp.Paths(page=page), d, ("00-top", "01-now-1920"), out=lambda line: None)
        self.assertEqual(rc, 0)
        self.assertEqual({f for _, f, _ in seen}, {(gp.BELOW_NORMAL | gp.NO_WINDOW) if os.name == "nt" else 0})
        self.assertEqual([u for u, _, _ in seen], ["measure.html", "measure.html", "page.html", "page.html", "page.html", "page.html"])
        self.assertEqual(seen[-1][2], f"--window-size=1920,{5000 + gp.SHOT_PAD}")    # Now at its own measured height


if __name__ == "__main__":
    unittest.main(verbosity=1)
