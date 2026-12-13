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
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))      # gameplan.py imports tools/headless.py from there (T350)
import headless  # noqa: E402
TOOL = Path(os.environ.get("GAMEPLAN_TOOL") or HERE / "gameplan.py")
spec = importlib.util.spec_from_file_location("gameplan_under_test", TOOL)
gp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gp)
DASHBOARD = HERE.parent / "dashboard"


class QuietGuard:
    """tools/headless.py with a fake account read (count 0), a state folder of the test's own and no canary hold, so a
    launch here reaches only the stand-in and the real account and state folder are never read (R14 of T350)."""

    def __init__(self, reader=None):
        self.reader = reader or (lambda: {"bad": 0, "locked": False, "age_s": 1000})

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="gameplan-guard-")
        self.patches = [mock.patch.dict(os.environ, {headless.STATE_ENV: self.tmp.name}),
                        mock.patch.object(headless, "ACCOUNT_READER", self.reader),
                        mock.patch.object(headless, "CANARY_S", 0.0)]
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()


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
                              history=fx / "history", ref=fx / "reference", rig=fx / "rig.json", dashboard=DASHBOARD,
                              prices=fx / "prices.json", blueprints=fx / "blueprints.json")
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
        self.assertIn('<a href="#ores">Ores <small>3</small></a>', toc)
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
        self.assertIn('class="band bulk held"', blk(p, "ore-facts Ferrite").group(0))   # q350: the big part of every rock, held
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
        self.assertEqual(len([n for n in names if n.endswith("-1920")]), 10)     # the fixture's ten sections (C3 added Blueprints)
        cmd = gp.shot_command(FIXTURE / "page.html", "/tmp/x.png", "&only=now", 1920, 2600, "dark")
        self.assertIn("--headless=new", headless.command("edge", "/tmp/p", cmd))     # the helper adds the shared part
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
        cmd = gp.measure_command(FIXTURE / "page.html", 1000)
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
            (lambda st: st["recipes"].__setitem__("x", {"title": "X"}), "state.recipes.x: needs an objective, materials or blueprints"),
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


class TestObjectiveCap(Base):                         # T249: the dashboard keeps 12 objectives, the page keeps all
    @staticmethod
    def obj(oid, n, done=None, status=None):
        o = {"id": oid, "n": n, "status": status or ("done" if done is not None else "planned"),
             "chip": "Done" if done is not None else "Planned", "title": f"Invented objective {oid}"}
        if done:
            o["done"] = done
        return o

    def with_objectives(self, extra):
        """The fixture's three objectives (haul in progress, stock blocked, craft done Jan 3; updated Jan 6, 2027)
        followed by `extra`."""
        st = self.state()
        st["objectives"] += extra
        self.set_state(st)
        return st

    def plan_ids(self):
        return [o["id"] for o in json.loads(self.paths.plan_out.read_text(encoding="utf-8"))["objectives"]]

    def test_the_open_ones_then_the_newest_done_in_the_state_files_order(self):
        # 15 objectives: 9 open, 6 done, done ones out of date order and between open ones; "Dec 30" is of 2026
        # (the year before `updated`), so it is older than "Jan 2" although December sorts after January.
        st = self.with_objectives([
            self.obj("o4", 4), self.obj("d-dec30", 11, "Dec 30"), self.obj("o5", 5), self.obj("o6", 6),
            self.obj("d-noday", 13, ""), self.obj("o7", 7), self.obj("d-jan5", 12, "Jan 5"), self.obj("o8", 8),
            self.obj("o9", 9), self.obj("d-jan2", 14, "Jan 2"), self.obj("o10", 10), self.obj("d-jan4", 15, "Jan 4")])
        page = self.built()
        self.assertEqual(self.plan_ids(), ["haul", "stock", "craft", "o4", "o5", "o6", "o7", "d-jan5", "o8", "o9", "o10",
                                           "d-jan4"])
        for i, what in ((4, "d-dec30, done Dec 30"), (7, "d-noday, done on no day given"), (12, "d-jan2, done Jan 2")):
            self.assertTrue(any(l.startswith(f"cut    plan.json, objectives[{i}] ({what}): left out") for l in self.log),
                            self.log)
        self.assertEqual(sum(l.startswith("cut    plan.json, objectives[") for l in self.log), 3, self.log)
        now = blk(page, "now-objectives").group(0)                 # the page keeps every objective
        self.assertIn("9 open · 6 done", now)
        for o in st["objectives"]:
            self.assertIn(o["title"], now)
        dplan = gp.dashboard_plan_module(self.paths)
        norm, skipped = dplan.normalize(json.loads(self.paths.plan_out.read_text(encoding="utf-8")))
        self.assertEqual(skipped, {})
        self.assertEqual(dplan.current_objective(norm)["id"], "haul")
        self.assertEqual(self.check(), 0, "\n".join(self.log))

    def test_of_two_done_the_same_day_the_earlier_in_the_state_file_stays(self):
        self.with_objectives([self.obj(f"o{n}", n) for n in range(4, 13)] +          # 11 open: room for one done
                             [self.obj("d-first", 13, "Jan 5"), self.obj("d-second", 14, "Jan 5")])
        self.built()
        self.assertEqual(self.plan_ids(), ["haul", "stock"] + [f"o{n}" for n in range(4, 13)] + ["d-first"])

    def test_twelve_open_fit_and_thirteen_write_nothing(self):
        self.with_objectives([self.obj(f"o{n}", n) for n in range(4, 14)])          # 12 open, craft done
        self.built()
        self.assertEqual(self.plan_ids(), ["haul", "stock"] + [f"o{n}" for n in range(4, 14)])
        before = Snapshot(self.paths)
        st = self.state()
        st["objectives"][2]["status"] = "blocked"                                  # craft reopened: 13 open
        self.set_state(st)
        self.assertEqual(self.build(), 1)
        self.assertTrue(any(l.startswith("build: nothing written (state.objectives: 13 objectives are not done")
                            for l in self.log), self.log)
        self.assertTrue(Snapshot(self.paths) == before)
        self.assertTrue(any(l.endswith("; mark one done, or take one out of the state file)") for l in self.log), self.log)
        self.fails_with("plan: state.objectives: 13 objectives are not done")

    def test_done_days_at_and_after_updated_and_a_day_that_does_not_exist(self):
        # `updated` is Jan 6, 2027 (the clock is not it). Newest first: "Jan 6" (updated's own day, of 2027), craft's
        # "Jan 3", "Dec 30" (2026), "Jan 7" (after updated's day: Jan 7, 2026, older than Dec 30), "Feb 30" (no
        # such day: the oldest, and no error).
        extra = [self.obj("d-jan7", 11, "Jan 7"), self.obj("d-feb30", 13, "Feb 30"), self.obj("d-dec30", 14, "Dec 30"),
                 self.obj("d-jan6", 15, "Jan 6")]
        for room, kept, cut in ((3, ["d-dec30", "d-jan6"], ["d-jan7", "d-feb30"]),
                                (4, ["d-jan7", "d-dec30", "d-jan6"], ["d-feb30"])):
            self.fresh()
            opens = [self.obj(f"o{n}", n) for n in range(4, 4 + 10 - room)]          # 12 - room open in all
            self.with_objectives(opens + extra)
            self.built()
            self.assertEqual(self.plan_ids(), ["haul", "stock", "craft"] + [o["id"] for o in opens] + kept, room)
            for oid in cut:
                self.assertTrue(any(f"({oid}, done " in l and "left out" in l for l in self.log), self.log)

    def test_the_cap_is_the_dashboards(self):
        self.assertEqual(gp.MAX_OBJECTIVES, gp.dashboard_plan_module(self.paths).MAX_LIST)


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
                                # the last block of the page, so no later marker reads as inside it (T672; search
                                # after steps-script since T685)
                                ("<!-- gp:end search -->", "", "gp:begin search is never ended"),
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
        seen, lines = [], []

        def run(cmd, **kw):
            lines.append((list(cmd), headless.seed_ok(next(a for a in cmd if a.startswith("--user-data-dir="))[16:])[0]))
            seen.append((cmd[-1].split("?")[0].rsplit("/", 1)[-1], kw.get("creationflags"),
                         next(a for a in cmd if a.startswith("--window-size="))))
            if "--dump-dom" in cmd:                         # the measuring run: a copy of the page, never the page
                return mock.Mock(stdout=b'<html data-gp-heights="{&quot;now&quot;:5000}">')
            Path(next(a for a in cmd if a.startswith("--screenshot=")).split("=", 1)[1]).write_bytes(b"png")
        with tempfile.TemporaryDirectory() as d, mock.patch.object(gp, "find_browser", return_value="edge"), \
                mock.patch.object(gp.subprocess, "run", side_effect=run), QuietGuard():
            rc = gp.shots(gp.Paths(page=page), d, ("00-top", "01-now-1920"), out=lambda line: None)
        self.assertEqual(rc, 0)
        # Every run went through tools/headless.py (T350): its shared part, one profile folder, seeded at each run.
        profiles = {next(a for a in cmd if a.startswith("--user-data-dir=")) for cmd, _ in lines}
        self.assertEqual(len(profiles), 1)
        self.assertIn("gameplan-shots-", profiles.pop())
        for cmd, seeded in lines:
            self.assertEqual(cmd[:2], ["edge", "--headless=new"])
            self.assertIn("--disable-gpu", cmd)
            self.assertIn("--disable-features=msWindowTabManagerPublic", cmd)
            self.assertTrue(seeded or not headless._WINDOWS, "the profile held the seed at the launch")
        self.assertEqual({f for _, f, _ in seen}, {(gp.BELOW_NORMAL | gp.NO_WINDOW) if os.name == "nt" else 0})
        self.assertEqual([u for u, _, _ in seen], ["measure.html", "measure.html", "page.html", "page.html", "page.html", "page.html"])
        self.assertEqual(seen[-1][2], f"--window-size=1920,{5000 + gp.SHOT_PAD}")    # Now at its own measured height


def cell_rows(block):
    """The text of every cell, row by row, of the tables in a block."""
    return [[re.sub(r"<[^>]+>", " ", c).split() for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
            for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", block, re.S) if "<td" in tr]


def words(cells):
    return [" ".join(c) for c in cells]


class TestOreCatalog(Refuses):
    """C2 (T119): the ore catalog's blocks: ore-places, ore-prices, ore-uses, ore-index; and ore-facts without Found."""

    def edit_json(self, name, change):
        path = self.paths.ref / f"{name}.json" if name in ("ores", "refineries") else getattr(self.paths, name)
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def test_places_are_ranked_merged_and_set_by_the_spot(self):
        b = blk(self.built(), "ore-places Ferrite").group(0)
        rows = [words(r) for r in cell_rows(b)]
        self.assertEqual([r[0] for r in rows], ["Field A", "Ring L1–L3", "Ring L5", "Moon B", "Belt L1, L4"])
        self.assertEqual([r[3] for r in rows], ["30%", "20%", "20%", "15%", "10%"])
        self.assertEqual(rows[0][2], "Asteroid field")      # the spot's kind, though the found entry says "surface" (rule 6)
        self.assertEqual(rows[3][2], "Moon surface")
        self.assertEqual(rows[4][2], "Belt")
        self.assertEqual(rows[0][4], "Slagite 25%, Azurite 20%, Cobalt 15%")   # the three biggest others, not Ferrite
        self.assertEqual(rows[2][4], "Cobalt 80%")          # Ring L5 has another mix: not merged into L1-L3
        self.assertIn("merged", b)
        self.assertIn('<span class="k game">game</span>', b)

    def test_places_stop_at_twelve_and_count_the_rest(self):
        def more(d):
            for i in range(10):
                d["spots"][f"x{i}"] = {"name": f"Extra {i:02d}", "system": "Testa", "kind": "planet"}
                d["ores"]["Ferrite"]["found"].append({"spot": f"x{i}", "share": 0.05 - i * 0.001, "mode": "ship"})
        self.edit_json("ores", more)
        b = blk(self.built(), "ore-places Ferrite").group(0)
        self.assertEqual(len(cell_rows(b)), 12)
        self.assertIn("3 more places, with a share of 4.1% to 4.3%.", b)

    def test_no_place_says_so_and_names_the_traces(self):
        b = blk(self.built(), "ore-places Carbide-Pure").group(0)
        self.assertIn("No place in the spawn tables of this build has a rock of Carbide (Pure). Rocks of Ferrite carry it as a trace.", b)
        self.assertNotIn("<table", b)

    def test_places_of_a_slot_preset_are_inside_and_marked_public_or_by_contract(self):
        # T655: an ore no spawn table places, held by the own slots of a station (on the map), a hidden group, and
        # a cave under a moon that also has a spawn mix for that way of mining
        def slots(d):
            slot = {"slots": ["Carbide minable"], "mix": "SlotX"}
            d["spots"]["st-a"] = {"name": "Station A", "system": "Testa", "kind": "station", "placed": "slots",
                                  "on_starmap": True, "rocks": {"hand": [dict(slot, ore="Carbide (Pure)", share=1.0,
                                                                              rock="Rock_CP", inside=["station"])]}}
            d["spots"]["st-hid"] = {"name": "Stations in Testa, off the star map (4)", "system": "Testa",
                                    "kind": "station", "placed": "slots", "on_starmap": False,
                                    "rocks": {"hand": [dict(slot, ore="Carbide (Pure)", share=1.0, rock="Rock_CP")]}}
            d["spots"]["moon-b"]["rocks"]["hand"].append(dict(slot, ore="Carbide (Pure)", share=0.25, rock="Rock_CP",
                                                              mix="CaveX", inside=["cave"]))
            d["spots"]["moon-b"]["rocks"]["hand"].append(dict(slot, ore="Ferrite", share=0.75, rock="Rock_F",
                                                              mix="CaveX", inside=["cave"]))
            d["ores"]["Carbide (Pure)"]["found"] = [
                {"spot": "st-a", "share": 1.0, "mode": "hand", "rock": "Rock_CP", "slots": ["Carbide minable"],
                 "inside": ["station"], "on_starmap": True},
                {"spot": "st-hid", "share": 1.0, "mode": "hand", "rock": "Rock_CP", "slots": ["Carbide minable"],
                 "inside": ["station"], "on_starmap": False},
                {"spot": "moon-b", "share": 0.25, "mode": "hand", "rock": "Rock_CP", "slots": ["Carbide minable"],
                 "inside": ["cave"], "on_starmap": True}]
        self.edit_json("ores", slots)
        p = self.built()
        b = blk(p, "ore-places Carbide-Pure").group(0)
        self.assertNotIn("No place in the spawn tables", b)
        rows = [words(r) for r in cell_rows(b)]
        self.assertEqual([r[0] for r in rows], ["Station A", "Stations in Testa, off the star map (4) worked out · contract only",
                                                "Moon B"])
        self.assertEqual([r[2] for r in rows], ["Inside the station · public", "Inside the station · contract only",
                                                "In a cave"])
        self.assertEqual([r[3] for r in rows], ["100%", "100%", "25%"])
        self.assertEqual(rows[2][4], "Ferrite 75%")          # the cave's own slots, not the moon's spawn mix
        self.assertIn("reached through a contract", b)        # the hidden row's mark says why
        self.assertIn("Inside: the place’s own slots hold it", b)
        # the moon's spawn rows read only its spawn mix: Glimmer keeps "Moon B", with no "(surface)"
        self.assertNotIn("(surface)", blk(p, "ore-places Glimmer").group(0))

    def test_found_left_the_rock_and_the_explosion_multiplier_joined_it(self):
        p = self.built()
        f = blk(p, "ore-facts Ferrite").group(0)
        self.assertNotIn("Found", f)
        self.assertIn("Resistance −0.2 · instability 10 · explosion multiplier 30</dd>", f)
        self.assertIn("Resistance +0.4 · instability 0</dd>", blk(p, "ore-facts Glimmer").group(0))   # none stored: left out
        self.assertIn("The game gives this rock no scan figure.", blk(p, "ore-facts Carbide-Pure").group(0))

    def test_prices_best_sells_cheapest_buys_each_with_its_day(self):
        p = self.built()
        b = blk(p, "ore-prices Ferrite").group(0)
        rows = [words(r) for r in cell_rows(b)]
        self.assertEqual([(r[0], r[2]) for r in rows[:5]], [("Beta Station", "1,200"), ("Gamma Yard", "1,100"), ("Delta Post", "1,000"),
                                                          ("Epsilon Depot", "950"), ("Alpha Station", "900")])
        self.assertEqual([(r[0], r[2]) for r in rows[5:]], [("Zeta Market", "600"), ("Delta Post", "650"), ("Gamma Yard", "700")])
        self.assertEqual(rows[0][3], "ref · UEX · Dec 21")
        self.assertEqual(rows[2][3], "ref · UEX")            # no date on the row: no day in its mark, never a made-up one
        self.assertNotIn("Eta Outpost", b)                   # pays 0: does not buy it
        self.assertIn("UEX snapshot fetched Jan 2", b)
        g = blk(p, "ore-prices Glimmer").group(0)
        self.assertIn("aUEC per SCU, as ore", g)
        self.assertIn("Listed as Glimmer (Ore).", g)
        self.assertIn("No terminal in the snapshot sells it.", g)
        self.assertIn("No terminal in the price snapshot trades Carbide (Pure).", blk(p, "ore-prices Carbide-Pure").group(0))

    def test_a_zero_price_is_no_price(self):
        def zero(d):
            for r in d["commodities"]["Ferrite"]["rows"]:
                if r["terminal"] != 2:
                    r["sell"] = None if r["terminal"] != 7 else 0
        self.edit_json("prices", zero)
        b = blk(self.built(), "ore-prices Ferrite").group(0)
        self.assertIn("Beta Station", b)
        self.assertNotIn("Eta Outpost", b)                   # pays 0: it does not buy Ferrite

    def test_no_price_snapshot_is_one_line_and_the_check_passes(self):
        self.paths.prices.unlink()
        p = self.built()
        b = blk(p, "ore-prices Ferrite").group(0)
        self.assertRegex(b, r"No price snapshot on this PC \([^()<]*prices\.json, which the dashboard writes\)\.")
        self.assertNotIn("<table", b)
        self.assertRegex(blk(p, "ore-index").group(0), r"No price snapshot on this PC \([^()<]*prices\.json\), so no prices\.")
        self.assertEqual(self.check(), 0, "\n".join(self.log))
        self.assertTrue(any(l.startswith("WARN   prices:") and "not on this PC" in l for l in self.log), self.log)

    def test_an_unreadable_price_snapshot_is_not_a_missing_one(self):
        self.paths.prices.write_text("{", encoding="utf-8")
        self.refuses("cannot read")
        self.paths.prices.write_text('{"terminals": {}}', encoding="utf-8")
        self.refuses("holds no 'commodities' map")

    def test_uses_fold_finishes_and_sort_by_source(self):
        b = blk(self.built(), "ore-uses Ferrite").group(0)
        rows = [words(r) for r in cell_rows(b)]
        self.assertEqual([r[0] for r in rows], ["Frostline Cooler · size 1", "Testa Core Light Armor · and 2 finishes",
                                                "Q-1 Rifle Rifle · and 2 finishes", "Echo Radar · size 2", "Q-1 Magazine Magazine"])
        self.assertEqual([r[1] for r in rows], ["2 SCU", "0.5 SCU", "1 SCU", "0.25 SCU", "0.1 SCU"])   # two slots of one: summed
        self.assertEqual([r[3] for r in rows], ["Default", "In a pool", "No source", "No source", "No source"])  # a finish in a pool
        self.assertEqual(rows[3][2], "Nothing listed")
        self.assertIn("<td><i>no effect</i></td>", b)        # the magazine: listed with a null range
        self.assertNotIn("Probe", b)                         # a mission item is no player blueprint
        self.assertIn("5 items · 9 blueprints with finishes", b)        # the Q-1 "Hawkeye" folds in (T127)
        self.assertIn("3 pieces", blk(self.page(), "ore-uses Glimmer").group(0))

    def test_uses_stop_at_ten_and_count_the_rest(self):
        def more(d):
            for i in range(11):
                rec = f"BP_CRAFT_SHLD_TST_S01_W{i:02d}_SCItem"
                d["blueprints"][rec] = {"class": "player", "category": "VehicleComponentS1", "obtain": "none",
                                        "item": {"entity": rec[9:], "name": f"Ward {i:02d}", "header": {"Item Type": "Shield"}, "size": 1}}
                d["resources"]["Ferrite"]["uses"].append({"blueprint": rec, "class": "player", "slot": "CORE", "amount": 0.01,
                                                          "unit": "SCU", "stats": [], "no_effect": []})
        self.edit_json("blueprints", more)
        b = blk(self.built(), "ore-uses Ferrite").group(0)
        self.assertEqual(len(cell_rows(b)), 10)
        self.assertIn("6 more items take it.", b)

    def test_no_blueprint_table_is_one_line_and_the_check_passes(self):
        self.paths.blueprints.unlink()
        p = self.built()
        b = blk(p, "ore-uses Ferrite").group(0)
        self.assertRegex(b, r"No blueprint table on this PC \([^()<]*blueprints\.json; <code>")
        self.assertNotIn("<table", b)
        self.assertEqual(self.check(), 0, "\n".join(self.log))
        self.assertTrue(any(l.startswith("WARN   blueprints:") for l in self.log), self.log)

    def test_a_table_from_another_build_warns_and_names_both(self):
        self.edit_json("blueprints", lambda d: d["_meta"].update(build="1.0.0.2"))
        self.built()
        self.assertEqual(self.check(), 0, "\n".join(self.log))
        self.assertTrue(any("from build 1.0.0.2; ores.json is from build 1.0.0.1" in l for l in self.log), self.log)

    def test_the_index(self):
        b = blk(self.built(), "ore-index").group(0)
        rows = [words(r) for r in cell_rows(b)]
        self.assertEqual([r[0] for r in rows], ["Mined by ship · 1", "Ferrite", "Mined by ground vehicle · 1", "Carbide (Pure)",
                                                "Mined by hand · 1", "Glimmer"])
        fe, ca, gl = rows[1], rows[3], rows[5]
        self.assertEqual(fe[1:], ["Common", "Field A 30% · Testa", "Quarta 6 · Testa 2", "Alpha +5", "1,200", "9", "2.00"])
        self.assertEqual(ca[2:], ["not in the spawn tables", "–", "none listed", "–", "–", "–"])   # nothing held: a dash
        self.assertEqual(gl[-1], "not read")                 # held but not read: never 0.00
        self.assertEqual(gl[-2], "1")
        self.assertIn('<a href="#ore-carbide-pure">Carbide (Pure)</a>', b)

    def test_the_index_links_only_to_cards_on_the_page(self):
        p = self.page()
        i, j = p.index('  <article class="ore" id="ore-carbide-pure"'), p.index("</article>", p.index('id="ore-carbide-pure"')) + 11
        state, _ = gp.load_state(self.paths.state)
        body = gp.b_ore_index(gp.Ctx(state, self.paths, p[:i] + p[j:]), None)
        self.assertIn('>Carbide (Pure)</td>', body)
        self.assertNotIn('href="#ore-carbide-pure"', body)
        self.assertIn('<a href="#ore-ferrite">Ferrite</a>', body)

    def test_a_terminal_report_is_marked_seen_terminal(self):
        self.edit_json("refineries", lambda d: d["stations"]["beta"]["yields"]["Ferrite"].insert(
            0, {"bonus": 7, "date": "2027-01-03", "src": "seen", "source": "terminal"}))
        b = blk(self.built(), "ore-refine Ferrite").group(0)
        self.assertIn('<span class="k seen">seen · terminal · Jan 3</span>', b)
        self.assertIn('<span class="k ref">ref · UEX · Jan 2</span>', b)


class TestCardCheck(Refuses):
    def card(self, sid):
        p = self.page()
        i = p.index(f'  <article class="ore" id="ore-{sid}"')
        return p, i, p.index("</article>", i) + len("</article>\n")

    def test_an_ore_without_a_card(self):
        p, i, j = self.card("carbide-pure")
        self.set_page(p[:i] + p[j:])
        self.fails_with("the ore 'Carbide (Pure)' needs one card (article.ore#ore-carbide-pure) and has 0")
        self.refuses("needs one card")

    def test_two_cards_for_one_ore(self):
        p, i, j = self.card("glimmer")
        self.set_page(p[:j] + p[i:j].replace("Glimmer -->", "glimmer -->") + p[j:])
        self.fails_with("the ore 'Glimmer' needs one card (article.ore#ore-glimmer) and has 2")

    def test_a_card_for_no_ore(self):
        p, i, j = self.card("glimmer")
        self.set_page(p[:j] + '  <article class="ore" id="ore-cobalt"><header><h3>Cobalt</h3></header></article>\n' + p[j:])
        self.fails_with("the card #ore-cobalt at line")

    def test_each_card_holds_the_new_blocks(self):
        for name in ("ore-places", "ore-prices", "ore-uses", "ore-chips"):
            with self.subTest(block=name):
                self.fresh()
                p = self.page()
                m = blk(p, f"{name} Glimmer")
                self.set_page(p[:m.start()] + p[m.end():])
                self.fails_with(f"the ore card #ore-glimmer needs {name} Glimmer once")

    def test_the_index_is_required(self):
        p = self.page()
        m = blk(p, "ore-index")
        self.set_page(p[:m.start()] + p[m.end():])
        self.fails_with("the page needs the block ore-index exactly once, and has it 0 times")

    def test_a_card_pasted_into_a_block_is_no_second_card(self):
        p = self.built()
        m = blk(p, "held-other")
        i = m.group(0).index("<!-- gp:end held-other -->")
        stray = '<article class="ore" id="ore-ferrite"><h3>Ferrite</h3></article>\n'
        self.set_page(p[:m.start()] + m.group(0)[:i] + stray + m.group(0)[i:] + p[m.end():])
        self.fails_with("held-other is out of date or was edited by hand")
        self.assertFalse([l for l in self.log if "needs one card" in l], self.log)   # the card in the block is not counted

    def test_two_ores_with_one_anchor(self):
        self.edit = json.loads((self.paths.ref / "ores.json").read_text(encoding="utf-8"))
        self.edit["ores"]["glimmer"] = self.edit["ores"]["Glimmer"]
        (self.paths.ref / "ores.json").write_text(json.dumps(self.edit), encoding="utf-8")
        self.fails_with("share the anchor #ore-glimmer")


class TestCardsCommand(Base):
    """`cards`: the index's shell, a group per way of mining, every missing card's shell; old cards moved whole."""

    def cards(self):
        self.log = []
        return gp.cards(self.paths, self.out)

    def strip(self):
        """The fixture page as the real page was before C2: no index, no groups, one card missing, and the old cards
        without the three new blocks."""
        p = self.page()
        i = p.index('  <div class="block" id="ore-index">')
        p = p[:i] + p[p.index("  </div>\n", i) + len("  </div>\n"):]
        i = p.index('  <article class="ore" id="ore-carbide-pure"')
        p = p[:i] + p[p.index("</article>\n", i) + len("</article>\n"):]
        for name in ("ore-places", "ore-prices", "ore-uses", "ore-chips"):
            for ore in ("Ferrite", "Glimmer"):
                m = blk(p, f"{name} {ore}")
                p = p[:m.start()] + (m.group(0)[len(m.group(0).rstrip("\n")):] if name == "ore-chips" else "") + p[m.end():]
        self.set_page(p)
        return p

    @staticmethod
    def card_text(p, sid):
        i = p.index(f'<article class="ore" id="ore-{sid}"')
        return p[i:p.index("</article>", i) + len("</article>")]

    def test_cards_writes_the_shells_and_moves_old_cards_whole(self):
        old = self.strip()
        self.assertEqual(self.cards(), 0, "\n".join(self.log))
        p = self.page()
        order = [p.index(x) for x in ('id="ore-index"', 'id="ores-ship"', 'id="ore-ferrite"', 'id="ores-vehicle"', 'id="ore-carbide-pure"',
                                      'id="ores-hand"', 'id="ore-glimmer"', 'id="held-other-box"')]
        self.assertEqual(order, sorted(order))
        added = re.compile(r"\n[ ]*<!-- gp:(?:begin|end) ore-(?:places|prices|uses) (?:Ferrite|Glimmer) -->(?=\n)"
                           r"|<!-- gp:begin ore-chips (?:Ferrite|Glimmer) --><!-- gp:end ore-chips (?:Ferrite|Glimmer) -->")
        for sid in ("ferrite", "glimmer"):
            new = self.card_text(p, sid)
            self.assertNotEqual(new, self.card_text(old, sid))
            self.assertEqual(added.sub("", new), self.card_text(old, sid), f"the card of {sid} changed beyond its new markers")
        shell = self.card_text(p, "carbide-pure")
        self.assertIn('data-mode="vehicle"', shell)
        self.assertIn("<h3>Carbide (Pure) <a", shell)
        for name in gp.CARD_BLOCKS:
            self.assertEqual(shell.count(f"<!-- gp:begin {name} Carbide-Pure -->"), 1, name)
        self.assertTrue(any(n.startswith("page.") for n in os.listdir(self.paths.history)))
        self.assertEqual(self.build(), 0, "\n".join(self.log))
        self.assertEqual(self.check(), 0, "\n".join(self.log))
        before = self.paths.page.read_bytes()
        self.assertEqual(self.cards(), 0)
        self.assertIn("cards: nothing to do: every ore has its card, in its group", self.log)
        self.assertEqual(self.paths.page.read_bytes(), before)

    def test_cards_sorts_a_group_and_follows_a_new_mode(self):
        ores = json.loads((self.paths.ref / "ores.json").read_text(encoding="utf-8"))
        ores["ores"]["Azurite"] = dict(ores["ores"]["Ferrite"], found=[])
        (self.paths.ref / "ores.json").write_text(json.dumps(ores), encoding="utf-8")
        self.assertEqual(self.cards(), 0, "\n".join(self.log))
        p = self.page()
        self.assertLess(p.index('id="ore-azurite"'), p.index('id="ore-ferrite"'))
        glimmer = self.card_text(p, "glimmer")
        ores["ores"]["Glimmer"]["modes"] = ["ship"]
        (self.paths.ref / "ores.json").write_text(json.dumps(ores), encoding="utf-8")
        self.assertEqual(self.cards(), 0, "\n".join(self.log))
        p = self.page()
        ship, vehicle = p.index('id="ores-ship"'), p.index('id="ores-vehicle"')
        self.assertTrue(p.index('id="ore-ferrite"') < p.index('id="ore-glimmer"') < vehicle, "Glimmer is not in the ship group")
        self.assertLess(ship, p.index('id="ore-glimmer"'))
        self.assertEqual(self.card_text(p, "glimmer"), glimmer)

    def test_cards_leaves_a_placed_page_alone(self):
        self.strip()
        self.assertEqual(self.cards(), 0, "\n".join(self.log))
        p = self.page()
        g = p.index('id="ores-ship"')
        end = p.index("  </div>\n", p.index("</article>", g))         # the ship group's closing tag, after its cards
        self.set_page(p[:end] + "    <p>A note typed at the foot of the group.</p>\n" + p[end:])
        before = self.paths.page.read_bytes()
        self.assertEqual(self.cards(), 0, "\n".join(self.log))
        self.assertIn("cards: nothing to do: every ore has its card, in its group", self.log)
        self.assertEqual(self.paths.page.read_bytes(), before)

    def test_cards_refuses_a_card_outside_the_ores(self):
        p = self.page()
        i = p.index('  <article class="ore" id="ore-carbide-pure"')
        j = p.index("</article>\n", i) + len("</article>\n")
        card = p[i:j]
        p = p[:i] + p[j:]
        k = p.index('  <div class="dossier" id="craft">')
        self.set_page(p[:k] + card + p[k:])
        before = self.paths.page.read_bytes()
        self.assertEqual(self.cards(), 1)
        self.assertTrue(any("sits outside the Ores section" in l for l in self.log), self.log)
        self.assertEqual(self.paths.page.read_bytes(), before)
        self.assertFalse(self.paths.history.exists())


class TestFixRound1(Refuses):
    """T119 fix round 1, after the T122 review: one test per finding."""
    edit_json = TestOreCatalog.edit_json

    def cards(self):
        self.log = []
        return gp.cards(self.paths, self.out)

    def add_ore(self, name, mode="ship"):
        self.edit_json("ores", lambda d: d["ores"].__setitem__(name, dict(d["ores"]["Ferrite"], found=[], modes=[mode])))

    def test_h1_a_spot_with_two_mixes_is_two_rows(self):
        def two(d):
            d["spots"]["moon-c"] = {"name": "Moon C", "system": "Testa", "kind": "moon", "mixes": ["MIX_C", "MIX_C_Belt"],
                                    "rocks": {"ship": [{"ore": "Ferrite", "rock": "Rock_Ferrite_S", "share": 0.12, "mix": "MIX_C"},
                                                       {"ore": "Tinite", "rock": "Rock_Tinite", "share": 0.4, "mix": "MIX_C"},
                                                       {"ore": "Ferrite", "rock": "Rock_Ferrite", "share": 0.25, "mix": "MIX_C_Belt"},
                                                       {"ore": "Azurite", "rock": "Rock_Azurite", "share": 0.6, "mix": "MIX_C_Belt"}]}}
            d["ores"]["Ferrite"]["found"] += [{"spot": "moon-c", "share": 0.25, "mode": "ship", "rock": "Rock_Ferrite"},
                                              {"spot": "moon-c", "share": 0.12, "mode": "ship", "rock": "Rock_Ferrite_S"}]
        self.edit_json("ores", two)
        rows = {r[0]: r for r in (words(c) for c in cell_rows(blk(self.built(), "ore-places Ferrite").group(0)))}
        self.assertEqual(rows["Moon C (belt)"][2:], ["Belt", "25%", "Azurite 60%"])          # its own mix's setting and rocks
        self.assertEqual(rows["Moon C (surface)"][2:], ["Moon surface", "12%", "Tinite 40%"])

    def test_h2_a_single_part_rock_has_no_big_part(self):
        p = self.built()
        g = blk(p, "ore-facts Glimmer").group(0)
        self.assertIn("<h4>Quality <span", g)
        self.assertIn("Each rock reads one of these 2 figures", g)
        self.assertNotIn("big part", g)
        self.assertIn("The big part of a rock always reads 350. The small part reads one of the other 2", blk(p, "ore-facts Ferrite").group(0))

    def test_m1_every_override_is_printed(self):
        self.edit_json("ores", lambda d: d["ores"]["Ferrite"]["quality"]["overrides"].append(
            {"where": "QV Breaker Station", "min": 651, "max": 1000, "mean": 500, "sd": 100}))
        f = blk(self.built(), "ore-facts Ferrite").group(0)
        self.assertIn("kept to 1–1000; in Testa the spread is 120; in QV Breaker Station it is kept to 651–1000</dd>", f)

    def test_m2_refine_shows_five_gains_then_one_line(self):
        def many(d):
            for i, b in enumerate([9, 8, 7, 6, 1, 0, -1, -4]):
                d["stations"][f"s{i}"] = {"name": f"Stop {i} Station", "system": "Quarta", "place": f"s{i}",
                                          "yields": {"Ferrite": [{"bonus": b, "date": "2027-01-02", "src": "ref", "source": "uex"}]}}
            d["stations"]["beta"]["yields"]["Glimmer"] = [{"bonus": -1, "date": "2027-01-01", "src": "ref", "source": "uex"}]
        self.edit_json("refineries", many)
        p = self.built()
        b = blk(p, "ore-refine Ferrite").group(0)
        rows = [words(r) for r in cell_rows(b)]
        self.assertEqual([r[0] for r in rows], ["Stop 0", "Stop 1", "Stop 2", "Stop 3", "Alpha"])
        self.assertEqual(rows[0][1], "Quarta")
        self.assertIn("5 more list +1 to −4; the whole table is in", b)        # the sixth gain, the zero and the losses
        g = blk(p, "ore-refine Glimmer").group(0)
        self.assertIn("No refinery lists a gain for Glimmer; the smallest loss is Beta −1", g)

    def test_m3_the_index_labels_a_raw_ore_price(self):
        self.assertIn('25,000<span class="sub">as ore</span>', blk(self.built(), "ore-index").group(0))

    def test_m4_cards_keeps_hand_text_with_the_card_it_follows(self):
        self.assertEqual(self.cards(), 0, "\n".join(self.log))
        self.add_ore("Azurite")
        self.assertEqual(self.cards(), 0, "\n".join(self.log))
        p = self.page()
        note = "  <p class=\"note\" id=\"my-note\">Typed after Azurite.</p>\n"
        i = p.index("</article>", p.index('id="ore-azurite"')) + len("</article>\n")
        self.set_page(p[:i] + note + p[i:])
        self.add_ore("Gabbro")
        self.assertEqual(self.cards(), 0, "\n".join(self.log))
        p = self.page()
        self.assertTrue(p.index('id="ore-azurite"') < p.index('id="my-note"') < p.index('id="ore-ferrite"') < p.index('id="ore-gabbro"'))
        self.assertIn("did    nothing on the page moved", self.log)
        st = json.loads((self.paths.ref / "ores.json").read_text(encoding="utf-8"))
        st["ores"]["Glimmer"]["modes"] = ["ship"]                    # now Glimmer must move, past the note: refused
        (self.paths.ref / "ores.json").write_text(json.dumps(st), encoding="utf-8")
        before = self.paths.page.read_bytes()
        self.assertEqual(self.cards(), 1)
        self.assertTrue(any("hand text sits between the cards #ore-azurite and #ore-ferrite" in l for l in self.log), self.log)
        self.assertEqual(self.paths.page.read_bytes(), before)

    def test_m5_a_rock_mined_two_ways_reads_both(self):
        def both(d):
            d["ores"]["Carbide (Pure)"]["rocks"] = {"Rock_Carbide_V": {"mode": "vehicle", "signature": 4000},
                                                    "Rock_Carbide_H": {"mode": "hand", "signature": 3000}}
        self.edit_json("ores", both)
        f = blk(self.built(), "ore-facts Carbide-Pure").group(0)
        self.assertIn('Mined with a ROC or another ground vehicle: one rock reads <span class="sig">4,000</span>. '
                      'Mined by hand: one rock reads <span class="sig">3,000</span>.', f)

    def test_m6_a_place_linked_by_name_is_worked_out(self):
        def akiro(d):
            d["spots"]["cluster-z"] = {"name": "Cluster Z", "system": "Testa", "kind": "field", "src": "ref",
                                       "note": "Linked by name only [inference].", "rocks": {"ship": [{"ore": "Ferrite", "share": 0.5}]}}
            d["ores"]["Ferrite"]["found"].append({"spot": "cluster-z", "share": 0.5, "mode": "ship", "src": "ref"})
        self.edit_json("ores", akiro)
        p = self.built()
        want = '<span class="k inf" title="Linked by name only [inference].">worked out · by name</span>'
        self.assertIn(want, blk(p, "ore-places Ferrite").group(0))
        self.assertIn("Cluster Z " + want, blk(p, "ore-index").group(0))

    def test_m7_the_refinery_table_shows_the_plan_and_folds_the_rest(self):
        self.edit_json("refineries", lambda d: d["stations"]["alpha"]["yields"].__setitem__(
            "Carbide (Pure)", [{"bonus": 4, "date": "2027-01-03", "src": "seen", "source": "terminal"}]))
        b = blk(self.built(), "refineries").group(0)
        main, fold = b.split("<details", 1)
        self.assertIn('<th class="n">Ferrite</th>', main)
        self.assertNotIn("Carbide", main)                          # not an ore of the plan
        self.assertIn('<th class="n">Carbide (Pure)</th>', fold)
        self.assertIn('title="terminal · 2027-01-03"', fold)
        self.assertIn('<td class="cname" style="white-space:nowrap">Alpha</td>', main)

    def test_header_chips_beside_a_hand_chip(self):
        p = self.built()
        self.assertIn('<span class="chip acc">Mined by ship</span><span class="chip">Common</span><span class="chip">9 blueprints</span>',
                      blk(p, "ore-chips Ferrite").group(0))
        i = p.index('<div class="uses"><!-- gp:begin ore-chips Glimmer -->')
        head = p[i:p.index("</div>", i)]
        self.assertIn('<span class="chip">1 blueprint</span>', head)
        self.assertTrue(head.rstrip().endswith('<!-- gp:end ore-chips Glimmer --><span class="chip acc">Brooch</span>'), head)

    def test_t1_a_card_block_twice_in_one_card(self):
        p = self.page()
        m = blk(p, "ore-prices Ferrite")
        self.set_page(p[:m.end()] + m.group(0) + p[m.end():])
        self.fails_with("the ore card #ore-ferrite needs ore-prices Ferrite once")

    def test_t1_a_missing_table_never_prints_a_local_path(self):
        self.paths.prices = self.tmp / "elsewhere" / "prices.json"
        b = blk(self.built(), "ore-prices Ferrite").group(0)
        self.assertIn("prices.json", b)
        self.assertNotIn(str(self.tmp), b)
        self.assertNotIn(self.tmp.as_posix(), b)

    def test_t1_places_go_stanton_pyro_nyx_before_name(self):
        def tie(d):
            d["spots"]["a-rock"] = {"name": "A Rock", "system": "Pyro", "kind": "field", "rocks": {"ship": []}}
            d["spots"]["z-rock"] = {"name": "Z Rock", "system": "Stanton", "kind": "field", "rocks": {"ship": []}}
            d["ores"]["Ferrite"]["found"] += [{"spot": "a-rock", "share": 0.9, "mode": "ship"}, {"spot": "z-rock", "share": 0.9, "mode": "ship"}]
        self.edit_json("ores", tie)
        rows = [words(r) for r in cell_rows(blk(self.built(), "ore-places Ferrite").group(0))]
        self.assertEqual([r[0] for r in rows[:2]], ["Z Rock", "A Rock"])

    def test_t1_a_price_keeps_its_cents(self):
        self.edit_json("prices", lambda d: d["commodities"]["Ferrite"]["rows"][1].update(sell=1200.5))
        self.assertIn('<td class="n">1,200.50</td>', blk(self.built(), "ore-prices Ferrite").group(0))

    def test_l1_a_table_that_states_no_build_warns(self):
        self.edit_json("blueprints", lambda d: d["_meta"].pop("build"))
        self.built()
        self.assertEqual(self.check(), 0, "\n".join(self.log))
        self.assertTrue(any("states no build" in l for l in self.log), self.log)

    def test_l2_a_card_in_the_wrong_group_or_order(self):
        self.assertEqual(self.cards(), 0, "\n".join(self.log))
        self.assertEqual(self.build(), 0, "\n".join(self.log))
        p = self.page()
        i = p.index('  <article class="ore" id="ore-glimmer"')
        j = p.index("</article>\n", i) + len("</article>\n")
        card, p = p[i:j], p[:i] + p[j:]
        k = p.index('  <article class="ore" id="ore-ferrite"')
        self.set_page(p[:k] + card + p[k:])
        self.fails_with("the card #ore-glimmer sits in #ores-ship; Glimmer is mined by hand (#ores-hand)")
        self.fails_with("the cards in #ores-ship are not in alphabetical order (Glimmer, Ferrite)")

    def test_l3_one_piece_and_ties(self):
        def one(d):
            d["resources"]["Glimmer"]["uses"][0]["amount"] = 1
        self.edit_json("blueprints", one)
        self.edit_json("prices", lambda d: d["commodities"]["Ferrite"]["rows"][4].update(buy=700))
        p = self.built()
        self.assertIn(">1 piece<", blk(p, "ore-uses Glimmer").group(0))
        b = blk(p, "ore-prices Ferrite").group(0)
        self.assertIn("Ties are listed by place name; 1 more charges the same 700.", b)
        self.assertIn("Epsilon Depot", b.split("Cheapest to buy")[1])

    def test_l3_the_eyebrow_count_stays_true(self):
        p = self.page().replace('<div class="sec-head"><h2>Ores</h2></div>',
                                '<div class="sec-head"><span class="eyebrow">One card per ore · 2 cards</span><h2>Ores</h2></div>')
        self.set_page(p)
        self.fails_with("the Ores eyebrow says 2 cards; the section holds 3")


class TestC2Leftovers(Refuses):
    """T123: N1 (cards after a patch adds an ore) and one test per surviving mutation of review T122 (CONFIRM-FR1.md)."""
    edit_json = TestOreCatalog.edit_json

    def cards(self):
        self.log = []
        return gp.cards(self.paths, self.out)

    def eyebrow(self, n):
        self.set_page(self.page().replace('<div class="sec-head"><h2>Ores</h2></div>',
                                          f'<div class="sec-head"><span class="eyebrow">One card per ore · {n} cards</span><h2>Ores</h2></div>'))

    def drop_card(self, sid):
        p = self.page()
        i = p.index(f'  <article class="ore" id="ore-{sid}"')
        self.set_page(p[:i] + p[p.index("</article>\n", i) + len("</article>\n"):])

    def test_n1_cards_moves_a_true_eyebrow_to_the_new_count(self):
        self.drop_card("carbide-pure")          # the page after a patch adds an ore: its eyebrow is true for it
        self.eyebrow(2)
        self.assertEqual(self.cards(), 0, "\n".join(self.log))
        self.assertIn("One card per ore · 3 cards", self.page())
        self.assertIn("did    the Ores eyebrow now says 3 cards (it said 2)", self.log)
        self.assertEqual(self.build(), 0, "\n".join(self.log))

    def test_n1_a_wrong_eyebrow_never_stops_cards_and_the_check_says_what_to_do(self):
        self.drop_card("carbide-pure")
        self.eyebrow(7)
        self.assertEqual(self.cards(), 0, "\n".join(self.log))
        self.assertIn("One card per ore · 7 cards", self.page())          # an eyebrow already wrong is left alone
        self.fails_with("the Ores eyebrow says 7 cards; the section holds 3 (change the eyebrow by hand to say 3 cards)")

    def test_h2_a_gem_part_at_full_scale_has_no_big_part(self):     # mutation "H2: scale 1 counts as two-part"
        self.edit_json("ores", lambda d: d["ores"]["Glimmer"]["rocks"]["Rock_Glimmer"].__setitem__(
            "composition", [{"ore": "Glimmer", "min": 50, "max": 100, "quality_scale": 1}]))   # shaped as the game's gems
        g = blk(self.built(), "ore-facts Glimmer").group(0)
        self.assertIn("<h4>Quality <span", g)
        self.assertNotIn("big part", g)

    def test_m4_hand_text_inside_a_group_is_refused(self):          # mutation "M4: group hand text not refused"
        self.assertEqual(self.cards(), 0, "\n".join(self.log))
        p = self.page()
        i = p.index("</div>", p.index('<div class="block" id="ores-hand"')) + len("</div>")   # after the group's heading
        self.set_page(p[:i] + '\n    <p class="note" id="hand-note">Typed inside the group.</p>' + p[i:])
        self.edit_json("ores", lambda d: d["ores"]["Glimmer"].__setitem__("modes", ["ship"]))   # Glimmer must move now
        before = self.paths.page.read_bytes()
        self.assertEqual(self.cards(), 1, "\n".join(self.log))
        self.assertTrue(any("the group #ores-hand holds hand text besides its heading and its cards" in l for l in self.log), self.log)
        self.assertEqual(self.paths.page.read_bytes(), before)

    def test_m1_an_override_that_moves_only_the_center(self):        # mutation "M1: a mean change not said"
        self.edit_json("ores", lambda d: d["ores"]["Ferrite"]["quality"].__setitem__(
            "overrides", [{"where": "Testa System", "min": 1, "max": 1000, "mean": 520, "sd": 100}]))
        self.assertIn("kept to 1–1000; in Testa the draw centers on 520</dd>", blk(self.built(), "ore-facts Ferrite").group(0))

    def test_m7_an_ore_named_only_by_a_recipe_is_a_plan_ore(self):  # mutation "M7: recipes left out of plan_ores"
        self.edit_json("refineries", lambda d: d["stations"]["alpha"]["yields"].__setitem__(
            "Glimmer", [{"bonus": 3, "date": "2027-01-02", "src": "ref", "source": "uex"}]))
        main = blk(self.built(), "refineries").group(0).split("<details", 1)[0]
        self.assertIn('<th class="n">Glimmer</th>', main)               # Glimmer is in a recipe, in no objective
        self.assertIn("The ores of the plan (Ferrite, Glimmer)", main)

    def test_chips_name_each_way_of_mining(self):                   # mutation "chips: mode chip always 'Mined by ship'"
        p = self.built()
        self.assertIn('<span class="chip acc">Mined by ground vehicle</span>', blk(p, "ore-chips Carbide-Pure").group(0))
        self.assertIn('<span class="chip acc">Mined by hand</span>', blk(p, "ore-chips Glimmer").group(0))

    def test_l3_the_tie_line_counts_only_rows_at_the_cut_price(self):   # mutation "L3: tie line counts every later row"
        def tie(d):
            for r in d["commodities"]["Ferrite"]["rows"]:
                if r["terminal"] == 6:
                    r["sell"] = 900                 # Zeta Market pays what the fifth row pays
                if r["terminal"] == 7:
                    r["sell"] = 850                 # Eta Outpost pays less: past the cut, not a tie
        self.edit_json("prices", tie)
        b = blk(self.built(), "ore-prices Ferrite").group(0)
        self.assertIn("Ties are listed by place name; 1 more pays the same 900.", b)

    def test_m3_the_index_note_names_the_unit(self):                # mutation "M3: the index note's unit sentence dropped"
        self.assertIn("Sells up to: aUEC per SCU, refined where the ore refines, else as mined.",
                      blk(self.built(), "ore-index").group(0))


def entry(page, eid):
    """One catalog entry (a details.bp), as the page holds it."""
    i = page.index(f'<details class="bp" id="{eid}"')
    return page[i:page.index("</details>", i) + len("</details>")]


class TestBlueprintCatalog(Refuses):
    """C3 (T123): the blueprint catalog: bp-owned, bp-catalog, bp-group x4, bp-pools; the owned list of the state file."""
    edit_json = TestOreCatalog.edit_json

    def test_finishes_fold_into_one_entry(self):
        p = self.built()
        rifle = entry(p, "bp-tst-rifle-ballistic-01-e")
        self.assertIn('<span id="bp-tst-rifle-ballistic-01-gold">Q-1 &quot;Gold&quot; Rifle</span>', rifle)
        self.assertIn('<div class="piece" id="bp-tst-rifle-ballistic-01-mag">', rifle)       # the magazine in its weapon's entry
        self.assertNotIn('id="bp-tst-rifle-ballistic-01-gold-e"', p)                        # no entry of its own
        core = entry(p, "bp-set-tst-light-armor-01")
        self.assertIn('Finishes: <span id="bp-tst-light-armor-core-01-01-blue">Blue</span>, '
                      '<span id="bp-tst-light-armor-core-01-01-red">Red</span>.', core)       # a one-piece set: its finish words
        self.assertIn("Each finish is its own blueprint in the game, with the recipe of its item.", core)
        self.assertIn('<div class="piece" id="bp-tst-light-armor-core-01-01-01">', core)      # one piece: no set table
        self.assertIn('<summary><b>Rifles</b>', p)
        self.assertIn('<summary><b>Light armor</b>', p)
        self.assertIn('<summary><b>Size 2</b>', p)

    def test_the_base_finish_is_01_01_not_the_shortest_name(self):
        self.edit_json("blueprints", lambda d: d["blueprints"]["BP_CRAFT_tst_light_armor_core_01_01_01"]["item"].__setitem__("name", "Testa Core Standard"))
        core = entry(self.built(), "bp-set-tst-light-armor-01")
        self.assertIn('<span class="nm">Testa Core Standard</span>', core)
        self.assertIn('<span id="bp-tst-light-armor-core-01-01-red">', core)       # the shorter name is a finish

    def test_a_finish_with_a_recipe_of_its_own_shows_it(self):
        rifle = entry(self.built(), "bp-tst-rifle-ballistic-01-e")
        self.assertIn('<div class="piece" id="bp-tst-rifle-ballistic-01-crimson">', rifle)
        self.assertIn("a finish with its own recipe", rifle)
        self.assertIn("1.5 SCU", rifle)
        self.assertEqual(rifle.count('id="bp-tst-rifle-ballistic-01-crimson"'), 1)
        self.assertIn("except 1, whose own recipe is shown above", rifle)

    def test_an_armor_set_reads_as_one_table(self):
        brava = entry(self.built(), "bp-set-tst-brava-medium-01")
        self.assertEqual(brava.count("<table"), 1)
        heads = re.findall(r'<th class="n" id="(bp-[^"]+)">(\w+)</th>', brava)
        self.assertEqual([h[1] for h in heads], ["Helmet", "Core", "Arms", "Legs"])
        self.assertEqual(heads[0][0], "bp-tst-brava-medium-helmet-01-01-01")
        rows = [words(r) for r in cell_rows(brava)]
        self.assertEqual(rows[0], ["Plating", "Cobalt", "0.03 SCU", "0.05 SCU", "0.04 SCU", "0.04 SCU", "Damage Mitigation ×0.9 at q0 → ×1.1 at q1000"])
        self.assertEqual(rows[-1][:2], ["Craft time", "3 min 20 s"])
        self.assertIn("Medium armor set · 4 pieces · Testa Works", brava)
        self.assertIn('<span class="nm">Brava</span>', brava)                # the words its pieces' names share
        self.assertIn('Night (<span id="bp-tst-brava-medium-helmet-01-01-02">Helmet</span>, '
                      '<span id="bp-tst-brava-medium-core-01-01-02">Core</span>)', brava)

    def test_a_set_whose_pieces_differ_gets_a_table_each(self):
        self.edit_json("blueprints", lambda d: d["blueprints"]["BP_CRAFT_tst_brava_medium_legs_01_01_01"]["tiers"][0]["slots"][0]["effects"][0]
                       ["ranges"][0].__setitem__("m1", 1.15))
        brava = entry(self.built(), "bp-set-tst-brava-medium-01")
        self.assertEqual(brava.count("<table"), 4)
        self.assertIn('<div class="piece" id="bp-tst-brava-medium-legs-01-01-01">', brava)
        self.assertIn("×0.9 at q0 → ×1.15 at q1000", brava)

    def test_quality_effects_read_as_the_table_gives_them(self):
        p = self.built()
        self.assertIn("Cooling ×0.8 at q0 → ×1 at q500 → ×1.2 at q1000", entry(p, "bp-cool-tst-s01-frost-scitem-e"))   # two ranges
        self.assertIn("Power Pips −1 at q0–399, 0 at q400–899, +1 at q900–1000", entry(p, "bp-powr-tst-s01-sparky-scitem-e"))  # additive
        self.assertIn("<i>Damage Mitigation: no effect</i>", entry(p, "bp-set-tst-brava-medium-01"))                    # a null range
        self.assertIn("<i>Ammo Count: no effect</i>", entry(p, "bp-tst-rifle-ballistic-01-e"))
        self.assertIn("<i>Nothing listed</i>", entry(p, "bp-radr-tst-s02-echo-scitem-e"))                              # no modifier at all
        self.assertIn("0.4 SCU ×1.15", entry(p, "bp-powr-tst-s01-sparky-scitem-e"))                                   # a quantity multiplier
        self.assertIn('<a href="#ore-ferrite">Ferrite</a> <span class="sub">q800 or better</span>', entry(p, "bp-cool-tst-s01-frost-scitem-e"))

    def test_a_gem_slot_counts_pieces_and_links_its_ore(self):
        rows = [words(r) for r in cell_rows(entry(self.built(), "bp-gems-tst-brooch-e"))]
        self.assertEqual(rows[0][:3], ["Stone", "Glimmer", "3 pieces"])
        self.assertIn('<a href="#ore-glimmer">Glimmer</a>', entry(self.page(), "bp-gems-tst-brooch-e"))

    def test_a_recipe_that_fills_two_of_three(self):
        p = self.built()
        echo = entry(p, "bp-radr-tst-s02-echo-scitem-e")
        self.assertIn('<p class="note">Any 2 of these 3 parts.</p>', echo)
        self.assertEqual(len(cell_rows(echo)), 3)
        self.assertEqual(p.count("Any "), 1)                         # every other recipe fills all its slots
        self.assertNotIn("q0 or better", p)

    def test_how_to_get_it(self):
        p = self.built()
        brava = entry(p, "bp-set-tst-brava-medium-01")
        self.assertIn('One of 3 in the pool <a href="#pool-bp-rewards-tst-guild"><code>BP_REWARDS_TST_Guild</code></a> (Helmet, Core)', brava)
        rows = re.findall(r"<li>(.*?)</li>", brava)
        self.assertEqual(strip_html(rows[0]), "“Haul ore to [place]” · needs Neutral (0) · Quarta, Testa · 2 variants Reached In a ship")
        self.assertEqual(strip_html(rows[2]), "“Clear the [place]” · needs Trusted (500) · Testa · 1 variant Needs 400 more On foot")
        self.assertIn("Arms: <span", brava)                          # a piece no pool holds says so
        self.assertIn("from your standing in the state file: The Guild 100", brava)
        for gone in ("A secret job", "An old job", "An event job", "A draft job", "Old Order"):     # not released: left out
            self.assertNotIn(gone, p)
        self.assertIn("4 more awards in the files count as not released and are left out", brava)
        self.assertIn("“Long haul” · needs Hauler (100) · Testa · 1 variant <span class=\"chip warn\">Standing not tracked</span>", brava)  # another ladder
        rifle = entry(p, "bp-tst-rifle-ballistic-01-e")
        self.assertEqual(rifle.count("No pool in this build holds it"), 1)       # one line for an entry in no pool
        self.assertIn("The only blueprint in the pool", entry(p, "bp-gems-tst-brooch-e"))

    def test_the_note_names_only_the_standings_it_used(self):
        st = self.state()
        st["standing"].append({"id": "smiths", "who": "The Smiths", "value": "50", "known": {"kind": "you", "when": "Jan 6"}})
        st["ranks"]["smiths"] = [{"name": "Neutral", "at": 0}]
        self.set_state(st)
        p = self.page().replace("    <!-- gp:end standing guild -->\n",
                                "    <!-- gp:end standing guild -->\n    <!-- gp:begin standing smiths -->\n    <!-- gp:end standing smiths -->\n")
        self.set_page(p)
        brava = entry(self.built(), "bp-set-tst-brava-medium-01")
        self.assertIn("from your standing in the state file: The Guild 100", brava)
        self.assertNotIn("The Smiths", brava)

    def test_a_tree_of_another_text_is_not_taken(self):
        state, _ = gp.load_state(self.paths.state)
        ctx = gp.Ctx(state, self.paths, self.page(), gp.Tree("<p>another page</p>"))
        self.assertEqual(ctx.tree.text, self.page())

    def test_how_far_you_are_when_the_standing_is_not_tracked(self):
        st = self.state()
        st["standing"], st["ranks"] = [], {}
        for o in st["objectives"]:
            for s in o.get("slots") or []:
                s["v"] = s["v"].replace("{standing:guild}", "100")
        st["plan"]["notes"] = [n.replace("{standing:guild}", "100") for n in st["plan"]["notes"]]
        self.set_state(st)
        p = self.page().replace("    <!-- gp:begin standing guild -->\n    <!-- gp:end standing guild -->\n", "")
        self.set_page(p)
        brava = entry(self.built(), "bp-set-tst-brava-medium-01")
        self.assertIn('2 variants <span class="chip ok">Neutral: open to anyone</span>', brava)
        self.assertIn('1 variant <span class="chip warn">Standing not tracked</span>', brava)
        self.assertNotIn("from your standing", brava)

    def test_illegal_events_missions_and_closed_scenarios(self):
        b = entry(self.built(), "bp-gems-tst-brooch-e")
        givers = re.findall(r'<li class="giver"><b>([^<]+)</b>', b)
        self.assertEqual(givers, ["Market Hall", "Relief Corps", "The Guild", "Smugglers Den"])   # illegal after every legal giver
        self.assertIn('<b>Smugglers Den</b> <span class="chip bad">Illegal</span>', b)
        self.assertIn("“Run the goods past [target]” · needs Runner (0)", b)
        self.assertIn("“Relief: Small Order of [black box title]”", b)
        self.assertIn("1 more award in the files counts as not released and is left out", b)
        self.assertRegex(b, r'<li>“Run the goods past \[target\]”[^\n]*<span class="chip bad">Illegal</span></li>')
        self.assertIn("Event points, tier 2 · from 5,000 points", b)
        self.assertIn('<span class="chip warn" title="Fest_Scenario">Waits on a closed scenario</span>', b)
        self.assertIn("“Relief: Small Order of [black box title]” · a blueprint for that mission only", b)
        self.assertIn("<code>TST_Market_Fair</code> · no rank named", b)    # a contract with no title
        self.assertNotIn("Setting not settled", self.page())         # the lead's call on T126 F6: the kind, else nothing
        self.assertRegex(b, r'<li>“Run the goods past \[target\]”[^\n]*<span class="chip">Delivery</span> <span class="chip bad">Illegal</span></li>')
        self.assertRegex(b, r'<li><code>TST_Market_Fair</code> · no rank named · Testa · 1 variant <span class="chip warn"[^>]*>Waits on a closed scenario</span></li>')

    def test_a_pool_with_no_award_and_an_award_from_scmdb(self):
        p = self.built()
        self.assertIn("No contract, event or mission in this build awards this pool", entry(p, "bp-shld-tst-s01-twina-scitem-e"))
        self.assertIn('<span class="chip">Not released</span>', entry(p, "bp-shld-tst-s01-twina-scitem-e"))   # pool-only
        pool = entry(p, "pool-bp-rewards-tst-empty")
        self.assertIn('<span class="chip">No award</span>', pool)
        self.assertIn("Test Probe <span class=\"sub\">(mission, not in the catalog)</span>", pool)
        self.assertIn("1 entry of the pool names no blueprint", pool)
        self.assertIn('<span class="k ref">ref · SCMDB · Jan 2</span>', entry(p, "bp-shld-tst-s01-twinb-scitem-e"))

    def test_status_chips_and_the_closed_entries(self):
        p = self.built()
        chips = {eid: re.findall(r'<span class="chip[^"]*">([^<]+)</span>', entry(p, eid).split("</summary>")[0])
                 for eid in ("bp-set-tst-brava-medium-01", "bp-cool-tst-s01-frost-scitem-e", "bp-gems-tst-brooch-e",
                             "bp-radr-tst-s02-echo-scitem-e", "bp-shld-tst-s01-twina-scitem-e")}
        self.assertEqual(chips, {"bp-set-tst-brava-medium-01": ["Owned 1 of 4", "In a pool"], "bp-cool-tst-s01-frost-scitem-e": ["Default"],
                                 "bp-gems-tst-brooch-e": ["Owned"], "bp-radr-tst-s02-echo-scitem-e": ["No source"],
                                 "bp-shld-tst-s01-twina-scitem-e": ["Not released"]})
        self.assertFalse(re.search(r'<details class="bp"[^>]* open', p), "an entry is open by default")
        self.assertIn('<details class="fold bpsub" open>\n<summary><b>Medium armor</b><span>1 entry</span></summary>', p)
        self.assertIn('worked out · record name</span>', entry(p, "bp-cool-tst-s04-hulk-scitem-e"))

    def test_every_record_has_one_anchor_and_the_groups_are_ordered(self):
        p = self.built()
        table = json.loads(self.paths.blueprints.read_text(encoding="utf-8"))
        for rec, bp in table["blueprints"].items():
            n = p.count(f'id="{gp.bp_anchor(rec, bp)}"')
            self.assertEqual(n, 1 if bp["class"] == "player" else 0, rec)
        subs = re.findall(r'<summary><b>([^<]+)</b><span>', blk(p, "bp-group ship-components").group(0))
        self.assertEqual(subs, ["Coolers", "Power plants", "Radars", "Shields", "Trinkets"])
        names = re.findall(r'<span class="nm">([^<]+)', blk(p, "bp-group ship-components").group(0))
        self.assertEqual(names[:2], ["COOL TST S04 Hulk ", "Frostline"])     # alphabetical in a subgroup

    def test_the_catalog_line(self):
        b = blk(self.built(), "bp-catalog").group(0)
        self.assertIn('<a href="#bpg-armor">Armor</a> <b>6</b> · <a href="#bpg-personal-weapons">Personal weapons</a> <b>2</b> · '
                      '<a href="#bpg-ship-components">Ship components</a> <b>7</b> · <a href="#bpg-ship-weapons">Ship weapons</a> <b>1</b> · '
                      '<a href="#bp-pools">Pools</a> <b>5</b>', b)
        self.assertIn("16 entries for 35 player blueprints", b)
        self.assertIn("Left out, as no player blueprint: internal 1, mission 1, other 1 (records by class).", b)
        self.assertNotIn("Template Pistol", self.page().split('<div class="block" id="bp-pools">')[0])   # class other: no entry

    def test_the_owned_table(self):
        p = self.built()
        rows = [words(r) for r in cell_rows(blk(p, "bp-owned").group(0))]
        self.assertEqual([r[0] for r in rows], ["Brooch", "Brava Helmet", "Twin Ward"])      # newest first
        self.assertEqual(rows[0][1:4], ["Gem brooch", "Smugglers Den", "Jan 4 5:34 PM seen · log · Jan 4"])   # Pacific (T126 F4)
        self.assertEqual(rows[1][1], "Medium Armor · Helmet")       # no hand text: the game's item type and the piece
        self.assertEqual(rows[2][2], "Unknown")
        self.assertIn('<a href="#bp-shld-tst-s01-twinb-scitem">Twin Ward</a>', p)
        self.assertIn("<td>Crafted <b>Jan 5</b>.</td>", p)
        self.assertIn('<a href="#blueprints">Blueprints <small>3 owned</small></a>', blk(p, "toc").group(0))
        self.assertIn("A note typed under the table.", p)

    def test_a_shared_name_never_resolves_to_its_first_record(self):
        p = self.built()
        self.assertIn('<span class="chip ok">Owned</span>', entry(p, "bp-shld-tst-s01-twinb-scitem-e"))
        self.assertNotIn("Owned", entry(p, "bp-shld-tst-s01-twina-scitem-e"))
        for change, words_ in (
                (lambda b: b.pop("record"), "the name matches 2 records (BP_CRAFT_SHLD_TST_S01_TwinA_SCItem, BP_CRAFT_SHLD_TST_S01_TwinB_SCItem)"),
                (lambda b: b.__setitem__("record", "BP_CRAFT_GEMS_TST_Brooch"), "is not one of the records with that name"),
                (lambda b: b.__setitem__("record", "BP_CRAFT_Nothing"), "is no player blueprint of the table"),
                (lambda b: b.__setitem__("name", "Twin Wart") or b.pop("record"), "no blueprint of the table has that name")):
            with self.subTest(words=words_):
                self.fresh()
                st = self.state()
                change(st["blueprints"][1])
                self.set_state(st)
                self.refuses(words_)
                self.fails_with(words_)

    def test_one_blueprint_owned_twice(self):
        st = self.state()
        st["blueprints"].append({"name": "Brooch", "record": "BP_CRAFT_GEMS_TST_Brooch", "known": {"kind": "you", "when": "Jan 6"}})
        self.set_state(st)
        self.refuses("BP_CRAFT_GEMS_TST_Brooch is owned twice in the state file")

    def test_the_owned_list_in_the_state_file(self):
        def twice(st):
            st["blueprints"].append(dict(st["blueprints"][0]))
        self.state_says(twice, "state.blueprints: 'Brava Helmet' is listed twice")
        self.fresh()
        self.state_says(lambda st: st["blueprints"][0].__setitem__("seen", "yes"), "state.blueprints[0].seen: unknown key")
        self.fresh()
        self.state_says(lambda st: st["blueprints"][0].__setitem__("received", "Jan 4"), "state.blueprints[0].received: not a time")
        self.fresh()
        self.state_says(lambda st: st["blueprints"][0].pop("known"), "state.blueprints[0].known: missing")

    def test_ore_uses_link_to_the_catalog_and_owned_comes_first(self):
        st = self.state()
        st["blueprints"].append({"name": "Q-1 Rifle", "known": {"kind": "seen", "what": "log", "when": "Jan 3"}})
        self.set_state(st)
        p = self.built()
        rows = [words(r) for r in cell_rows(blk(p, "ore-uses Ferrite").group(0))]
        self.assertEqual(rows[0][0], "Q-1 Rifle Rifle · and 2 finishes")
        self.assertEqual(rows[0][3], "Owned")
        self.assertIn('<a href="#bp-tst-rifle-ballistic-01">Q-1 Rifle</a>', blk(p, "ore-uses Ferrite").group(0))
        self.assertIn('<span class="chip ok">Owned</span>', blk(p, "ore-uses Glimmer").group(0))
        self.assertIn("(received not read)", entry(p, "bp-tst-rifle-ballistic-01-e"))    # no time typed: never a made-up one

    def test_no_blueprint_table(self):
        self.paths.blueprints.unlink()
        p = self.built()
        for name in ("bp-catalog", "bp-group armor", "bp-pools"):
            self.assertIn("No blueprint table on this PC", blk(p, name).group(0))
        owned = blk(p, "bp-owned").group(0)
        self.assertIn("<td class=\"cname\">Brava Helmet</td>", owned)            # listed, not linked
        self.assertEqual(self.check(), 0, "\n".join(self.log))
        self.assertTrue(any(l.startswith("WARN   blueprints:") for l in self.log), self.log)

    def test_each_group_needs_its_block(self):
        p = self.page()
        m = blk(p, "bp-group ship-weapons")
        self.set_page(p[:m.start()] + p[m.end():])
        self.fails_with("the blueprint group Ship weapons needs its block, bp-group ship-weapons, once on the page, and has it 0 times")
        self.set_page(p.replace("bp-group ship-weapons -->", "bp-group boats -->"))
        self.refuses("no blueprint group 'boats'")
        for name in ("bp-owned", "bp-catalog", "bp-pools"):
            with self.subTest(block=name):
                m = blk(p, name)
                self.set_page(p[:m.start()] + p[m.end():])
                self.fails_with(f"the page needs the block {name} exactly once, and has it 0 times")

    def test_links_only_to_blocks_on_the_page(self):
        p = self.page()
        for g in ("armor", "personal-weapons"):
            m = blk(p, f"bp-group {g}")
            p = p[:m.start()] + p[m.end():]
        m = blk(p, "bp-pools")
        p = p[:m.start()] + p[m.end():]
        state, _ = gp.load_state(self.paths.state)
        ctx = gp.Ctx(state, self.paths, p)
        self.assertNotIn("href", gp.b_bp_owned(ctx, None).split("Brava Helmet")[0].rsplit("<tr>", 1)[1])   # its group is not on the page
        self.assertIn('href="#bp-gems-tst-brooch"', gp.b_bp_owned(ctx, None))
        self.assertNotIn('href="#pool-', gp.b_bp_group(ctx, "ship-components"))
        self.assertNotIn('href="#bp-tst-rifle', gp.b_ore_uses(ctx, "Ferrite"))


def chips_of(page, eid):
    """The status chips in an entry's closed line."""
    return re.findall(r'<span class="chip[^"]*">([^<]+)</span>', entry(page, eid).split("</summary>")[0])


def award_rows(text):
    """The award rows of a block of How to get it, tags stripped."""
    return [strip_html(r) for r in re.findall(r"<li>(.*?)</li>", text)]


class TestC3FixRound1(Refuses):
    """T127: the fixes of review T126 (F1 to F6), one test per fix, and one per surviving mutation of that review (F5)."""
    edit_json = TestOreCatalog.edit_json

    def owned_too(self, name):
        st = self.state()
        st["blueprints"].append({"name": name, "known": {"kind": "you", "when": "Jan 6"}})
        self.set_state(st)

    # ---- F1: How to get it and the chip read every finish of the entry
    def test_f1_a_finish_in_a_pool_its_item_is_not_in(self):
        brava = entry(self.built(), "bp-set-tst-brava-medium-01")
        self.assertIn('The only blueprint in the pool <a href="#pool-bp-rewards-tst-night"><code>BP_REWARDS_TST_Night</code></a> '
                      '(the finish Night (Helmet)), which these award', brava)
        night = brava.split("BP_REWARDS_TST_Night</code></a>")[1].split("</ul>")[0]
        self.assertEqual(len(award_rows(night)), 3)                    # its awards are listed with it

    def test_f1_finishes_no_pool_holds_under_an_item_in_one(self):
        brava = entry(self.built(), "bp-set-tst-brava-medium-01")
        self.assertIn('<p><span class="chip">No source</span> No pool in this build holds the finishes Ember (Helmet, Core); Night (Core), '
                      'and none is a default blueprint.', brava)
        rifle = entry(self.page(), "bp-tst-rifle-ballistic-01-e")      # nothing of the entry in a pool: the item's line, then the finishes'
        self.assertEqual(rifle.count("No pool in this build holds it"), 1)
        self.assertIn("No pool in this build holds the finishes Q-1 &quot;Crimson&quot; Rifle, Q-1 &quot;Gold&quot; Rifle, "
                      "Q-1 &quot;Hawkeye&quot; Rifle, and none is a default blueprint.", rifle)

    def test_f1_a_finish_in_a_pool_while_its_item_is_in_none(self):
        p = self.built()
        core = entry(p, "bp-set-tst-light-armor-01")
        self.assertIn('One of 3 in the pool <a href="#pool-bp-rewards-tst-guild"><code>BP_REWARDS_TST_Guild</code></a> (the finish Red), '
                      'which these award', core)
        self.assertIn('<p>Testa Core: <span class="chip">No source</span> No pool in this build holds it', core)
        self.assertIn("No pool in this build holds the finish Blue, and it is not a default blueprint.", core)
        self.assertEqual(chips_of(p, "bp-set-tst-light-armor-01"), ["In a pool"])     # the best of its records, the finish's

    def test_f1_one_pool_holding_the_item_and_a_finish(self):
        def ember_too(d):
            d["pools"]["BP_REWARDS_TST_Guild"]["blueprints"].append({"blueprint": "BP_CRAFT_tst_brava_medium_helmet_01_01_03", "weight": 1.0})
            d["blueprints"]["BP_CRAFT_tst_brava_medium_helmet_01_01_03"]["pools"] = [
                {"pool": "BP_REWARDS_TST_Guild", "weight": 1.0, "pool_weight": 4, "pool_size": 4}]
        self.edit_json("blueprints", ember_too)
        brava = entry(self.built(), "bp-set-tst-brava-medium-01")
        self.assertIn("(Helmet, Core; the finish Ember (Helmet)), which these award", brava)
        self.assertEqual(brava.count("BP_REWARDS_TST_Guild</code></a>"), 1)          # one line per pool

    def test_f1_a_pool_holding_the_whole_item_and_a_finish_names_both(self):
        def base_too(d):
            d["pools"]["BP_REWARDS_TST_Guild"]["blueprints"].append({"blueprint": "BP_CRAFT_tst_light_armor_core_01_01_01", "weight": 1.0})
            d["blueprints"]["BP_CRAFT_tst_light_armor_core_01_01_01"]["pools"] = [
                {"pool": "BP_REWARDS_TST_Guild", "weight": 1.0, "pool_weight": 4, "pool_size": 4}]
        self.edit_json("blueprints", base_too)
        core = entry(self.built(), "bp-set-tst-light-armor-01")
        self.assertIn("(Testa Core; the finish Red), which these award", core)        # not "(the finish Red)": the item is in it too
        self.assertNotIn("Testa Core: <span", core)

    # ---- F2: a rank band's top
    def night_rows(self, value=None):
        if value is not None:
            st = self.state()
            st["standing"][0]["value"] = value
            self.set_state(st)
        brava = entry(self.built(), "bp-set-tst-brava-medium-01")
        rows = award_rows(brava.split("BP_REWARDS_TST_Night</code></a>")[1].split("</ul>")[0])
        clear = [r for r in award_rows(brava) if r.startswith("“Clear the")][0]
        return {r.split("”")[0].lstrip("“"): r for r in rows}, clear

    def test_f2_the_band_is_printed(self):
        rows, _clear = self.night_rows()
        self.assertEqual(rows["Greet the newcomers"], "“Greet the newcomers” · needs Neutral (0), that rank only · Testa · 1 variant Reached")
        self.assertEqual(rows["Patrol the [place]"], "“Patrol the [place]” · needs Neutral (0) to Trusted (500) · Testa · 1 variant Reached")
        self.assertEqual(rows["Guard the vault"], "“Guard the vault” · needs Elite (2,000) · Testa · 1 variant Needs 1,900 more")   # the top
        self.assertIn('title="A band such as Neutral to Jr. Contractor is read as reaching to the end of its top rank',
                      entry(self.page(), "bp-set-tst-brava-medium-01"))

    def test_f2_reached_inside_the_band_past_it_above(self):
        cases = (("0", "Reached", "Reached", "Needs 2,000 more", "Needs 500 more"),       # at the band's bottom
                 ("499", "Reached", "Reached", "Needs 1,501 more", "Needs 1 more"),
                 ("500", "Past this band", "Reached", "Needs 1,500 more", "Reached"),     # at the top rank's start: still inside
                 ("1,999", "Past this band", "Reached", "Needs 1 more", "Reached"),       # the last point of the top rank
                 ("2,000", "Past this band", "Past this band", "Reached", "Reached"))     # the next rank: past; the ladder's top: open
        for value, greet, patrol, vault, clear in cases:
            with self.subTest(value=value):
                self.fresh()
                rows, clear_row = self.night_rows(value)
                self.assertTrue(rows["Greet the newcomers"].endswith(greet), rows["Greet the newcomers"])
                self.assertTrue(rows["Patrol the [place]"].endswith(patrol), rows["Patrol the [place]"])
                self.assertTrue(rows["Guard the vault"].endswith(vault), rows["Guard the vault"])
                self.assertTrue(clear_row.endswith(clear + " On foot"), clear_row)     # mutation "Reached needs more than the rank"

    def test_f2_open_to_anyone_only_when_the_band_has_no_top(self):
        st = self.state()
        st["standing"], st["ranks"] = [], {}
        for o in st["objectives"]:
            for s in o.get("slots") or []:
                s["v"] = s["v"].replace("{standing:guild}", "100")
        st["plan"]["notes"] = [n.replace("{standing:guild}", "100") for n in st["plan"]["notes"]]
        self.set_state(st)
        self.set_page(self.page().replace("    <!-- gp:begin standing guild -->\n    <!-- gp:end standing guild -->\n", ""))
        brava = entry(self.built(), "bp-set-tst-brava-medium-01")
        rows = {r.split("”")[0].lstrip("“"): r for r in award_rows(brava)}
        self.assertTrue(rows["Haul ore to [place]"].endswith("Neutral: open to anyone In a ship"), rows["Haul ore to [place]"])
        self.assertTrue(rows["Greet the newcomers"].endswith("Standing not tracked"))
        self.assertTrue(rows["Patrol the [place]"].endswith("Standing not tracked"))

    def test_f5_a_contract_with_no_scope_is_compared_with_the_standing(self):     # mutation "compared only on the ladder's scope"
        self.edit_json("blueprints", lambda d: next(a for a in d["pools"]["BP_REWARDS_TST_Guild"]["awards"]
                                                     if a["contract"] == "TST_Guild_Clear").__setitem__("scope", None))
        brava = entry(self.built(), "bp-set-tst-brava-medium-01")
        self.assertIn("“Clear the [place]” · needs Trusted (500) · Testa · 1 variant Needs 400 more On foot", award_rows(brava))

    # ---- F3: suits, flight suits, jacket and pants, a weapon finish whose record has no _NN
    def test_f3_a_suit_is_a_piece_of_its_set(self):
        ogre = entry(self.built(), "bp-set-tst-ogre-heavy-01")
        self.assertEqual([h for h in re.findall(r'<th class="n" id="bp-[^"]+">(\w+)</th>', ogre)], ["Helmet", "Suit"])
        self.assertIn('Snow Camo (<span id="bp-tst-ogre-heavy-suit-01-03-01">Suit</span>)', ogre)
        self.assertNotIn('id="bp-tst-ogre-heavy-suit-01-01-01-e"', self.page())

    def test_f3_a_flight_suit_joins_its_helmet(self):
        p = self.built()
        z = entry(p, "bp-set-tst-flightsuit-01")
        self.assertIn('<span class="nm">Zephyr Dawn</span><span class="wh">Suit set · 2 pieces · Testa Works</span>', z)
        self.assertIn('Dusk (<span id="bp-tst-flightsuit-01-07-02">Flight suit</span>); '
                      'Noon (<span id="bp-tst-flightsuit-01-07-03">Flight suit</span>)', z)
        self.assertEqual(p.count('<span class="nm">Zephyr'), 1)

    def test_f3_jacket_and_pants_of_armor_fold_and_clothing_does_not(self):
        p = self.built()
        vexa = entry(p, "bp-set-tsg-01")
        self.assertIn('<span class="nm">Vexa Armor</span><span class="wh">Light armor set · 2 pieces · Testa Works</span>', vexa)
        self.assertEqual(re.findall(r'<th class="n" id="bp-[^"]+">(\w+)</th>', vexa), ["Core", "Legs"])   # the game's own words
        self.assertIn('<details class="bp" id="bp-tsc-jacket-01-01-01-e">', p)               # a clothing jacket: its own entry
        self.assertIn("<summary><b>Clothing</b>", p)

    def test_f3_a_weapon_finish_whose_record_has_no_number(self):
        p = self.built()
        self.assertIn('<span id="bp-tst-rifle-ballistic-imp01">Q-1 &quot;Hawkeye&quot; Rifle</span>', entry(p, "bp-tst-rifle-ballistic-01-e"))
        self.assertNotIn('id="bp-tst-rifle-ballistic-imp01-e"', p)
        self.assertIn('<details class="bp" id="bp-tst-rifle-ballistic-imp02-e">', p)         # another recipe: its own entry

    # ---- F4: owned times in Pacific time
    def test_f4_pacific_time_on_both_sides_of_daylight_time(self):
        utc = gp.datetime.timezone.utc

        def at(*a):
            return gp.pacific(gp.datetime.datetime(*a, tzinfo=utc)).strftime("%b %d %H:%M")
        self.assertEqual(at(2027, 3, 14, 9, 59), "Mar 14 01:59")      # the second Sunday of March: standard time to 2 AM
        self.assertEqual(at(2027, 3, 14, 10, 0), "Mar 14 03:00")      # then daylight time
        self.assertEqual(at(2027, 11, 7, 8, 59), "Nov 07 01:59")      # the first Sunday of November: daylight time to 2 AM
        self.assertEqual(at(2027, 11, 7, 9, 0), "Nov 07 01:00")       # then standard time again
        self.assertEqual(at(2026, 3, 8, 10, 0), "Mar 08 03:00")       # 2026: March 8, November 1
        self.assertEqual(at(2026, 11, 1, 9, 0), "Nov 01 01:00")
        self.assertEqual(at(2026, 11, 25, 1, 34), "Nov 24 17:34")

    def test_f4_the_owned_table_and_entry_print_pacific(self):
        st = self.state()
        st["blueprints"][0]["received"] = "2027-07-05T03:34:00+02:00"      # another offset: 01:34 UTC, Jul 4 6:34 PM daylight time
        st["blueprints"][0]["known"]["when"] = "Jul 4"
        self.set_state(st)
        p = self.built()
        rows = [words(r) for r in cell_rows(blk(p, "bp-owned").group(0))]
        self.assertEqual(rows[0][:4], ["Brava Helmet", "Medium Armor · Helmet", "The Guild · Haul ore", "Jul 4 6:34 PM seen · log · Jul 4"])
        self.assertIn("<th>Received (Pacific)</th>", p)
        self.assertIn("Brava Helmet (received Jul 4 6:34 PM, The Guild · Haul ore)", entry(p, "bp-set-tst-brava-medium-01"))

    def test_f4_a_log_mark_carries_the_pacific_day(self):
        self.state_says(lambda st: st["blueprints"][2]["known"].__setitem__("when", "Jan 5"),
                        "state.blueprints[2].known.when: 'Jan 5', but the log line was received on Jan 4 in Pacific time")
        self.fresh()
        st = self.state()
        st["blueprints"][2]["known"] = {"kind": "you", "when": "Jan 9"}     # your word on a later day keeps its own day
        self.set_state(st)
        self.assertEqual(self.build(), 0, "\n".join(self.log))

    def test_f4_a_worked_out_year_is_marked(self):
        rows = blk(self.built(), "bp-owned").group(0)
        self.assertIn('Jan 2 2:00 AM <span class="k seen">seen · log · Jan 2</span> <span class="k inf" title="The year is worked out: '
                      'the note it came from gave the day and time only.">worked out · year</span>', rows)

    # ---- F6
    def test_f6_finish_words_and_the_games_line_break(self):
        p = self.built()
        self.assertIn('Ember (<span id="bp-tst-brava-medium-helmet-01-01-03">Helmet</span>, '
                      '<span id="bp-tst-brava-medium-core-01-01-03">Core</span>)', entry(p, "bp-set-tst-brava-medium-01"))
        self.assertNotIn("Brava Ember Helmet (", p)
        self.assertNotIn("Dawn\\n", p)
        self.assertIn('<span class="nm">Zephyr Dawn</span>', p)          # "Dawn\n" would share no word with "Zephyr Helmet Dawn"
        self.assertEqual(gp.game_text("Zephyr Flight Suit Dawn\\n"), "Zephyr Flight Suit Dawn")

    def test_f6_the_kind_where_the_setting_is_not_settled(self):
        b = entry(self.built(), "bp-gems-tst-brooch-e")
        self.assertIn('<span class="chip">Delivery</span>', b)
        patrol = [r for r in re.findall(r"<li>.*?</li>", entry(self.page(), "bp-set-tst-brava-medium-01")) if "Patrol" in r][0]
        self.assertTrue(patrol.endswith('<span class="chip ok">Reached</span></li>'), patrol)     # its kind is "unknown": nothing

    def test_f6_a_pool_says_who_awards_it(self):
        p = self.built()
        self.assertIn('<summary><span class="nm">The Guild</span><span class="wh"><code>BP_REWARDS_TST_Night</code> · 1 blueprint · '
                      '3 released awards</span>', entry(p, "pool-bp-rewards-tst-night"))
        self.assertIn('<span class="nm">Market Hall, Relief Corps and 2 more</span>', entry(p, "pool-bp-rewards-tst-gems"))
        self.assertIn('<span class="nm"><code>BP_REWARDS_TST_Empty</code></span><span class="wh">2 blueprints', entry(p, "pool-bp-rewards-tst-empty"))

    # ---- F5: the surviving mutations of review T126, one test each (two more are in the F2 and F4 tests above)
    def test_f5_ranges_joined_at_the_same_quality_and_kept_apart_when_they_differ(self):
        def ranges(r0, r1):              # both slots of the cooler, so no untouched slot prints the expected text
            self.edit_json("blueprints", lambda d: [s["effects"][0].__setitem__("ranges", [r0, r1]) for s in
                                                    d["blueprints"]["BP_CRAFT_COOL_TST_S01_Frost_SCItem"]["tiers"][0]["slots"]])
            return entry(self.built(), "bp-cool-tst-s01-frost-scitem-e")
        lin = {"kind": "linear"}
        self.assertIn("Cooling ×0.8 at q0 → ×1 at q500 → ×1.2 at q1000",
                      ranges(dict(lin, q0=0, q1=500, m0=0.8, m1=1.0), dict(lin, q0=500, q1=1000, m0=1.0, m1=1.2)))
        self.fresh()
        self.assertIn("Cooling ×0.8 at q0 → ×1 at q500 → ×1.1 at q501 → ×1.2 at q1000",
                      ranges(dict(lin, q0=0, q1=500, m0=0.8, m1=1.0), dict(lin, q0=501, q1=1000, m0=1.1, m1=1.2)))

    def test_f5_craft_time_keeps_its_hours(self):
        self.assertIn("<small>1 h 2 min 5 s</small>", entry(self.built(), "bp-powr-tst-s01-sparky-scitem-e"))

    def test_f5_a_weight_tie_goes_to_the_heavier(self):
        def tie(d):
            for piece, w in (("helmet", "Light"), ("core", "Light"), ("arms", "Heavy"), ("legs", "Heavy")):
                d["blueprints"][f"BP_CRAFT_tst_brava_medium_{piece}_01_01_01"]["item"]["subtype"] = w
        self.edit_json("blueprints", tie)
        self.assertIn("Heavy armor set · 4 pieces", entry(self.built(), "bp-set-tst-brava-medium-01"))

    def test_f5_a_pool_nothing_released_awards(self):
        self.edit_json("blueprints", lambda d: [a.__setitem__("not_for_release", True) for a in d["pools"]["BP_REWARDS_TST_Night"]["awards"]])
        pool = entry(self.built(), "pool-bp-rewards-tst-night")
        self.assertIn('<span class="st"><span class="chip">Not released</span></span>', pool)

    def test_f5_an_event_tier_counts_no_variants(self):
        self.assertRegex(entry(self.built(), "bp-gems-tst-brooch-e"), r"<li>Event points, tier 2 · from 5,000 points <span")

    def test_f5_a_recipe_of_two_tiers_is_no_set_table(self):
        def two(d):
            for rec, b in d["blueprints"].items():
                if rec.startswith("BP_CRAFT_tst_brava_medium_"):            # its finishes too, so they keep its recipe
                    b["tiers"].append(json.loads(json.dumps(b["tiers"][0])))
        self.edit_json("blueprints", two)
        brava = entry(self.built(), "bp-set-tst-brava-medium-01")
        self.assertEqual(brava.count("<table"), 8)
        self.assertIn('<p class="note">Tier 2, 3 min 20 s</p>', brava)

    def test_f5_a_quality_floor_of_one_is_not_printed(self):
        self.edit_json("blueprints", lambda d: d["blueprints"]["BP_CRAFT_COOL_TST_S01_Frost_SCItem"]["tiers"][0]["slots"][1]["options"][0]
                       .__setitem__("min_quality", 1))
        self.assertNotIn("q1 or better", self.built())

    def test_f5_the_eyebrow_turns_singular(self):
        one = self.page().replace('<div class="sec-head"><h2>Ores</h2></div>', '<div class="sec-head"><span class="eyebrow">One card per ore · 2 cards'
                                  '</span><h2>Ores</h2></div>')
        i = one.index('  <article class="ore" id="ore-carbide-pure"')
        two = one[:i] + one[one.index("</article>\n", i) + 11:]                    # two cards, the eyebrow true of them
        i = two.index('  <article class="ore" id="ore-glimmer"')
        last = two[:i] + two[two.index("</article>\n", i) + 11:]                   # one card left
        page, did = gp.follow_eyebrow(two, last)
        self.assertIn("One card per ore · 1 card</span>", page)
        self.assertEqual(did, ["the Ores eyebrow now says 1 card (it said 2)"])

    def test_f5_an_owned_finish_counts_for_its_item(self):
        self.owned_too("Testa Red Core")
        p = self.built()
        self.assertEqual(chips_of(p, "bp-set-tst-light-armor-01"), ["A finish owned", "In a pool"])
        row = [words(r) for r in cell_rows(blk(p, "ore-uses Ferrite").group(0)) if words(r)[0].startswith("Testa Core")][0]
        self.assertEqual(row[3], "Owned")


def strip_html(s):
    return " ".join(re.sub(r"<[^>]+>", " ", s).split())


def plain(s):
    """Text without its tags, and no space left before a comma or a stop where a tag closed."""
    return re.sub(r"\s+([,.;:)])", r"\1", strip_html(s))


def table_rows(page, name):
    """The rows of a block's table, each a list of its cells as text."""
    b = blk(page, name).group(0)
    return [[plain(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)] for tr in re.findall(r"<tr>(.*?)</tr>", b, re.S) if "<td" in tr]


def award(giver, title, contract, mn=None, mx=None, **kw):
    """An invented contract award in the table's shape (SCHEMA.md, Pool): `mn`, `mx` are (rank name, value)."""
    st = None if mn is None else {"min": {"name": mn[0], "rank": "Rank", "value": mn[1]},
                                  "max": None if mx is None else {"name": mx[0], "rank": "Rank", "value": mx[1]}}
    a = {"kind": "contract", "contract": contract, "title": title, "giver": giver, "faction": {"record": "F_TST", "name": giver},
         "scope": "FactionReputationScope", "illegal": False, "standing": st, "systems": ["Testa"], "regions": ["Testa"],
         "max_instances": -1, "template_not_for_release": False, "template_work_in_progress": False, "not_for_release": False,
         "work_in_progress": False, "scenarios": [], "requires": [], "variants": [], "on": ["Completed"], "src": "game"}
    a.update(kw)
    return a


def add_pool(d, rec, members, awards):
    """Add an invented pool to the blueprint table, its members' `pools` too (as the table keeps both)."""
    d["pools"][rec] = {"blueprints": [{"blueprint": m, "weight": 1.0} for m in members], "pool_size": len(members),
                       "pool_weight": len(members), "awards": awards, "src": "game"}
    for m in members:
        d["blueprints"][m].setdefault("pools", []).append({"pool": rec, "weight": 1.0, "pool_weight": len(members), "pool_size": len(members)})


def reach_world(d):
    """C4's Within reach cases on top of the fixture's own pools (The Guild's ladder: Neutral 0, Trusted 500, Elite 2000)."""
    add_pool(d, "BP_REWARDS_TST_Rookie", ["BP_CRAFT_tst_brava_medium_arms_01_01_01"],
             [award("The Guild", "Welcome drill", "TST_Rookie", ("Neutral", 0), ("Neutral", 0))])
    add_pool(d, "BP_REWARDS_TST_Escort", ["BP_CRAFT_tst_brava_medium_legs_01_01_01"],     # sorts before Guild by name: by rank here
             [award("The Guild", "Escort the envoy", "TST_Trusted", ("Trusted", 500))])
    add_pool(d, "BP_REWARDS_TST_Elite", ["BP_CRAFT_tst_ogre_heavy_helmet_01_01_01"],
             [award("The Guild", "Hold the line", "TST_Elite", ("Elite", 2000))])
    add_pool(d, "BP_REWARDS_TST_Den", ["BP_CRAFT_GATS_TST_S2_Spitter"],
             [award("The Guild", "Quiet job", "TST_Den", ("Neutral", 0), illegal=True)])
    add_pool(d, "BP_REWARDS_TST_Far", ["BP_CRAFT_POWR_TST_S01_Sparky_SCItem"],
             [award("Far Traders", "Trade run", "TST_Far", ("Neutral", 0))])
    add_pool(d, "BP_REWARDS_TST_Shady", ["BP_CRAFT_RADR_TST_S02_Echo_SCItem"],
             [award("Shady Agency", "Odd job", "TST_Shady", scope=None)])
    add_pool(d, "BP_REWARDS_TST_Closed", ["BP_CRAFT_COOL_TST_S04_Hulk_SCItem"],
             [award("The Guild", "Sealed vault", "TST_Closed", ("Neutral", 0),
                    scenarios=[{"scenario": "TST_Gate", "name": "TST_Gate", "enabled": False}])])


class TestC4PlanningViews(Refuses):
    """C4 (T129): Within reach (bp-reach), Craft now (bp-craftable), the state's `rejected` and recipes read from the table."""
    edit_json = TestOreCatalog.edit_json

    def standing(self, value):
        st = self.state()
        st["standing"][0]["value"] = value
        self.set_state(st)

    def reject(self, *givers):
        st = self.state()
        st["rejected"] = [{"giver": g, "what": "Their jobs", "known": {"kind": "you", "when": "Jan 5"}} for g in givers]
        self.set_state(st)

    def own(self, *names):
        st = self.state()
        st["blueprints"] += [{"name": n, "known": {"kind": "you", "when": "Jan 6"}} for n in names]
        self.set_state(st)

    def lots(self, *lots):
        st = self.state()
        st["lots"] += [dict({"at": "Home Port", "known": {"kind": "seen", "what": "terminal", "when": "Jan 5"}}, ore=o, q=q, scu=s)
                       for o, q, s in lots]
        self.set_state(st)

    # ---- Within reach
    def test_reach_order_now_rank_past_untracked_closed_complete(self):
        self.edit_json("blueprints", reach_world)
        self.reject("Shady Agency")
        self.standing("600")
        rows = table_rows(self.built(), "bp-reach")
        got = [(r[3].split(": ", 1)[-1], r[4]) for r in rows]
        self.assertEqual(got, [
            ("Brava Core, Testa Red Core", "Reached"),          # the fixture's Guild pool, Neutral: reachable now
            ("Brava Helmet Night", "Reached"),                  # the Night pool, by "Patrol" (Neutral to Trusted)
            ("Brava Legs", "Reached"),                          # Trusted (500): reached at 600, after the Neutral ones
            ("Spitter Repeater", "Reached"),                    # illegal: after every legal row of its tier
            ("Ogre Helmet", "Needs 1,400 more"),                # a higher rank
            ("Brava Arms", "Past this band"),                   # Neutral only: past it at 600
            ("Sparky", "Standing not tracked"),                 # a giver with no standing in the state file
            ("Echo", "Standing not tracked"),                   # a giver you rejected: listed, never hidden
            ("COOL TST S04 Hulk", "Waits on a closed scenario"),
            ("You own the one blueprint in the pool.", "Complete"),   # complete pools last
            ("You own the one blueprint in the pool.", "Complete"),
        ])
        self.assertIn("Illegal", rows[3][0])
        self.assertIn("Rejected by you", rows[7][0])
        self.assertTrue(rows[4][1].startswith("needs Elite (2,000)"))
        self.assertEqual(rows[0][2], "In a ship")                     # the setting from the contract table
        self.assertEqual(rows[6][2], "–")                             # not in the contract table

    def test_reach_lists_every_pool_with_a_released_award(self):
        p = self.built()
        rows = table_rows(p, "bp-reach")
        self.assertEqual(len(rows), 4)                # Guild, Night, Gems, Ref; Empty has no award at all
        note = strip_html(blk(p, "bp-reach").group(0).split('<p class="note">')[1])
        self.assertIn("One row per pool with a released award: 4 of 5 pools; the other 1 is listed under Pools.", note)
        # the page breaks words anywhere: the rank keeps its words whole, the setting and the chip stay on one line
        self.assertIn('<td style="overflow-wrap:normal">needs Neutral (0)</td><td style="white-space:nowrap">In a ship</td>', p)

        def none_released(d):                          # a pool whose awards are all left out by the release reading
            for a in d["pools"]["BP_REWARDS_TST_Night"]["awards"]:
                a["not_for_release"] = True
        self.edit_json("blueprints", none_released)
        rows = table_rows(self.built(), "bp-reach")
        self.assertEqual(len(rows), 3)
        self.assertNotIn("Brava Helmet Night", " ".join(r[3] for r in rows))

    def test_reach_at_standing_zero_reads_reached_only_where_the_band_holds_neutral(self):
        self.edit_json("blueprints", reach_world)
        for value, rookie, trusted in (("0", "Reached", "Needs 500 more"), ("499", "Reached", "Needs 1 more"),
                                       ("500", "Past this band", "Reached")):
            with self.subTest(standing=value):
                self.standing(value)
                rows = {r[3].split(": ", 1)[-1]: r[4] for r in table_rows(self.built(), "bp-reach")}
                self.assertEqual(rows["Brava Arms"], rookie)
                self.assertEqual(rows["Brava Legs"], trusted)

    def test_reach_shows_the_award_easiest_for_you(self):
        self.standing("600")                          # Night: "Greet" is past, "Patrol" reached, "Vault" needs Elite
        row = [r for r in table_rows(self.built(), "bp-reach") if "Brava Helmet Night" in r[3]][0]
        self.assertIn("“Patrol the [place]”", row[0])
        self.assertEqual(row[1], "needs Neutral (0) to Trusted (500)")
        self.standing("100")                          # both reached: the lower band, then by title
        row = [r for r in table_rows(self.built(), "bp-reach") if "Brava Helmet Night" in r[3]][0]
        self.assertIn("“Greet the newcomers”", row[0])
        self.assertIn("2 more awards", row[0])

    def test_reach_prefers_a_giver_you_have_not_rejected(self):
        def two_givers(d):
            add_pool(d, "BP_REWARDS_TST_Pair", ["BP_CRAFT_POWR_TST_S01_Sparky_SCItem"],
                     [award("Aardvark Agency", "Burrow", "TST_A", ("Neutral", 0)), award("Far Traders", "Trade run", "TST_Far", ("Neutral", 0))])
        self.edit_json("blueprints", two_givers)
        self.reject("Aardvark Agency")
        row = [r for r in table_rows(self.built(), "bp-reach") if "Sparky" in r[3]][0]
        self.assertTrue(row[0].startswith("Far Traders"), row[0])
        self.assertNotIn("Rejected by you", row[0])

    def test_rejected_giver_is_marked_everywhere_and_never_hidden(self):
        p = self.built()                              # the fixture rejects Smugglers Den, whose award is in the Gems pool
        self.assertIn('<b>Smugglers Den</b> <span class="chip bad">Illegal</span> <span class="chip warn" title="Smuggling runs">'
                      'Rejected by you</span> <span class="k you">you · Jan 5</span>', entry(p, "bp-gems-tst-brooch-e"))
        note = plain(blk(p, "bp-reach").group(0).split('<p class="note">')[1])
        self.assertIn("Rejected by you, listed with a chip, never hidden: Smugglers Den (Smuggling runs) you · Jan 5.", note)

        def only_smugglers(d):
            d["pools"]["BP_REWARDS_TST_Gems"]["awards"] = [a for a in d["pools"]["BP_REWARDS_TST_Gems"]["awards"] if a.get("giver") == "Smugglers Den"]
        self.edit_json("blueprints", only_smugglers)
        st = self.state()
        st["blueprints"] = [b for b in st["blueprints"] if b["name"] != "Brooch"]
        self.set_state(st)
        row = [r for r in table_rows(self.built(), "bp-reach") if "Brooch" in r[3]][0]
        self.assertTrue(row[0].startswith("Smugglers Den Illegal Rejected by you you · Jan 5"), row[0])

    def test_rejected_rules(self):
        self.state_says(lambda st: st["rejected"].append({"giver": "Nobody Inc", "known": {"kind": "you", "when": "Jan 5"}}),
                        "state.rejected[1]: no award of the blueprint table is from 'Nobody Inc'")
        self.fresh()
        self.state_says(lambda st: st["rejected"].append({"giver": "smugglers den ", "known": {"kind": "you"}}),
                        "state.rejected[1]: the giver 'smugglers den ' is listed twice")
        self.fresh()
        self.state_says(lambda st: st["rejected"][0]["known"].__setitem__("kind", "seen"),
                        "state.rejected[0].known.kind: a rejection is your word")
        self.fresh()
        self.state_says(lambda st: st["rejected"][0].pop("giver"), "state.rejected[0].giver: missing")

    def test_untracked_giver_says_so_and_sorts_after_tracked(self):
        self.edit_json("blueprints", reach_world)
        rows = table_rows(self.built(), "bp-reach")
        far = [i for i, r in enumerate(rows) if "Sparky" in r[3]][0]
        elite = [i for i, r in enumerate(rows) if "Ogre Helmet" in r[3]][0]
        self.assertEqual(rows[far][4], "Standing not tracked")      # its band is open from Neutral, but the state does not track it
        self.assertLess(elite, far)                                    # a tracked giver's higher rank comes first

    def test_an_illegal_easiest_award_names_the_legal_one(self):
        def den_has_a_legal_one(d):
            reach_world(d)
            d["pools"]["BP_REWARDS_TST_Den"]["awards"].append(award("The Guild", "Hold the line", "TST_Elite", ("Elite", 2000)))
        self.edit_json("blueprints", den_has_a_legal_one)
        row = [r for r in table_rows(self.built(), "bp-reach") if "Spitter" in r[3]][0]
        self.assertIn("Illegal", row[0])
        self.assertIn("Legal: “Hold the line” from The Guild, needs Elite (2,000) Needs 1,900 more", row[0])

    def test_reach_nearest_band_first(self):
        def mixed(d):
            add_pool(d, "BP_REWARDS_TST_Mixed", ["BP_CRAFT_POWR_TST_S01_Sparky_SCItem"],      # legal needs 1,900; illegal needs 400
                     [award("The Guild", "Hold the line", "TST_Elite", ("Elite", 2000)),
                      award("The Guild", "Quiet escort", "TST_Q", ("Trusted", 500), illegal=True)])
            add_pool(d, "BP_REWARDS_TST_Olds", ["BP_CRAFT_RADR_TST_S02_Echo_SCItem"],          # both past at 2,000: the higher is nearer
                     [award("The Guild", "Alpha drill", "TST_A1", ("Neutral", 0), ("Neutral", 0)),
                      award("The Guild", "Zulu patrol", "TST_Z1", ("Neutral", 0), ("Trusted", 500))])
        self.edit_json("blueprints", mixed)
        row = [r for r in table_rows(self.built(), "bp-reach") if "Sparky" in r[3]][0]
        self.assertEqual(row[4], "Needs 400 more")
        self.assertIn("Legal: “Hold the line” from The Guild, needs Elite (2,000) Needs 1,900 more", row[0])
        self.standing("2000")
        row = [r for r in table_rows(self.built(), "bp-reach") if "Echo" in r[3]][0]
        self.assertEqual(row[4], "Past this band")
        self.assertIn("“Zulu patrol”", row[0])

    def test_rejection_matches_the_giver_in_any_case(self):
        self.reject("smugglers den")
        self.assertIn("Rejected by you", entry(self.built(), "bp-gems-tst-brooch-e"))

    def test_reach_tail_by_chip_then_giver(self):                       # review T126 of T129, L3
        def tail(d):
            reach_world(d)
            add_pool(d, "BP_REWARDS_TST_Able", ["BP_CRAFT_tst_ogre_heavy_suit_01_01_01"], [award("Able Co", "Big order", "TST_Able", ("Trusted", 500))])
            add_pool(d, "BP_REWARDS_TST_Zed", ["BP_CRAFT_tst_ogre_heavy_suit_01_03_01"], [award("Zed Traders", "Small order", "TST_Zed", ("Neutral", 0))])
            add_pool(d, "BP_REWARDS_TST_Norank", ["BP_CRAFT_tst_rifle_ballistic_01"], [award("The Guild", "Odd errand", "TST_N", scope=None)])
        self.edit_json("blueprints", tail)
        rows = table_rows(self.built(), "bp-reach")
        got = [(r[0].split(" “")[0], r[4]) for r in rows if r[4] in ("Standing not tracked", "No rank named", "Waits on a closed scenario")]
        self.assertEqual(got, [("Able Co", "Standing not tracked"), ("Far Traders", "Standing not tracked"),
                               ("Shady Agency", "Standing not tracked"), ("Zed Traders", "Standing not tracked"),
                               ("The Guild", "No rank named"), ("The Guild", "Waits on a closed scenario")])

    def test_a_migrated_recipe_keeps_its_ores_in_the_refineries_table(self):    # review T126 of T129, M1
        self.edit_json("refineries", lambda d: d["stations"]["alpha"]["yields"].__setitem__(
            "Cobalt", [{"bonus": 3, "date": "2027-01-02", "src": "ref", "source": "uex"}]))
        main = blk(self.built(), "refineries").group(0).split("<details", 1)[0]
        self.assertIn('<th class="n">Cobalt</th>', main)        # Cobalt is only in the brava recipe, which names blueprints
        self.assertIn(", Cobalt)", strip_html(main))

    def test_the_two_views_are_required(self):
        self.built()
        for name in ("bp-reach", "bp-craftable"):
            with self.subTest(name=name):
                p = self.page()
                m = blk(p, name)
                self.set_page(p[:m.start()] + p[m.end():])
                self.fails_with(f"the page needs the block {name} exactly once, and has it 0 times")
                self.set_page(p)

    def test_reach_without_the_table(self):
        self.paths.blueprints.unlink()
        p = self.built()
        self.assertIn("No blueprint table on this PC", blk(p, "bp-reach").group(0))
        self.assertIn("No blueprint table on this PC", blk(p, "bp-craftable").group(0))

    # ---- Craft now
    def craft(self):
        return {r[0]: (r[1], r[2]) for r in table_rows(self.built(), "bp-craftable")}

    def test_craft_covered_short_and_the_order(self):
        self.own("Testa Core")
        rows = table_rows(self.built(), "bp-craftable")
        self.assertEqual([(r[0], r[1]) for r in rows], [("Testa Core", "Covered"), ("Brooch", "Check in game"),
                                                        ("Brava Helmet", "Short"), ("Twin Ward", "Short")])
        self.assertEqual(rows[0][2], "Ferrite 0.5 SCU: hold 2.00, best q640")
        self.assertEqual(rows[2][2], "Cobalt 0.06 SCU: 0.06 short (none held); Azurite 0.01 SCU: 0.01 short (none held)")

    def test_craft_short_says_how_much(self):
        self.lots(("Cobalt", 500, "0.02"))
        got = self.craft()["Brava Helmet"]
        self.assertEqual(got[0], "Short")
        self.assertIn("Cobalt 0.06 SCU: 0.04 short (hold 0.02, best q500)", got[1])

    def test_craft_a_lot_not_read_is_check_in_game_never_covered(self):
        self.lots(("Azurite", None, "not read"))
        self.assertEqual(self.craft()["Twin Ward"], ("Check in game", "Azurite 0.3 SCU: 1 lot not read"))
        self.lots(("Azurite", 300, "0.5"))           # the lots read cover it: the one not read changes nothing
        self.assertEqual(self.craft()["Twin Ward"], ("Covered", "Azurite 0.3 SCU: hold 0.5, best q300, 1 lot not read"))

    def test_craft_respects_choose(self):
        self.own("Echo")                              # fills any 2 of its 3 parts: Ferrite, Azurite, Cobalt
        self.lots(("Azurite", 300, "0.5"))
        got = self.craft()["Echo"]
        self.assertEqual(got[0], "Covered")
        self.assertIn("Ferrite 0.25 SCU: hold 2.00", got[1])
        self.assertIn("Azurite 0.2 SCU: hold 0.5", got[1])
        self.assertNotIn("Cobalt", got[1])
        self.assertIn("Any 2 of its 3 parts; the best 2 are shown.", got[1])

    def test_craft_two_parts_of_one_material_at_two_floors(self):
        self.own("Frostline")                         # Ferrite 1.5 at any quality + 0.5 at q800 or better
        self.assertEqual(self.craft()["Frostline"],
                         ("Short", "Ferrite 1.5 SCU + 0.5 SCU at q800 or better: 0.50 short (hold 2.00, best q640, 0.00 at q800 or better)"))
        self.lots(("Ferrite", 900, "0.6"))
        self.assertEqual(self.craft()["Frostline"][0], "Covered")      # 2.6 held, 0.6 of it at q800 or better
        self.fresh()
        self.own("Frostline")
        st = self.state()
        st["lots"] = [{"ore": "Ferrite", "q": 900, "scu": "1.0", "at": "Home Port", "known": {"kind": "you", "when": "Jan 5"}},
                      {"ore": "Ferrite", "q": 300, "scu": "0.8", "at": "Home Port", "known": {"kind": "you", "when": "Jan 5"}}]
        self.set_state(st)                             # 1.8 in all for 2.0: short by the total, though the q800 part is held
        self.assertIn("0.20 short", self.craft()["Frostline"][1])

    def test_craft_pieces_and_scaled_amounts(self):
        self.assertEqual(self.craft()["Brooch"][0], "Check in game")   # 3 pieces; the Glimmer lot is read in SCU (not read)
        st = self.state()
        st["lots"] = [l for l in st["lots"] if l["ore"] != "Glimmer"]
        self.set_state(st)
        self.assertEqual(self.craft()["Brooch"], ("Short", "Glimmer 3 pieces: none held"))
        self.fresh()
        self.own("Testa Core")
        self.edit_json("blueprints", lambda d: d["blueprints"]["BP_CRAFT_tst_light_armor_core_01_01_01"]["tiers"][0]["slots"][0]
                       ["options"][0].__setitem__("multiplier", 1.15))
        got = self.craft()["Testa Core"]
        self.assertEqual(got[0], "Check in game")
        self.assertIn("the recipe scales this amount", got[1])

    def test_craft_an_item_and_an_amount_not_given(self):
        self.own("Testa Core")
        self.edit_json("blueprints", lambda d: d["blueprints"]["BP_CRAFT_tst_light_armor_core_01_01_01"]["tiers"][0]["slots"][0]
                       .__setitem__("options", [{"amount": 1, "kind": "item", "min_quality": 0, "name": "Wyrm Eye", "ore": None,
                                                 "resource": "Wyrm_Eye", "unit": "count", "entity": "Wyrm_Eye"}]))
        self.assertEqual(self.craft()["Testa Core"], ("Check in game", "Wyrm Eye 1 piece: an item, which the state file does not track"))
        self.edit_json("blueprints", lambda d: d["blueprints"]["BP_CRAFT_tst_light_armor_core_01_01_01"]["tiers"][0]["slots"][0]
                       .__setitem__("options", [{"amount": None, "kind": "resource", "min_quality": 0, "name": "Ferrite", "ore": "Ferrite",
                                                 "resource": "Ferrite", "unit": "SCU"}]))
        self.assertEqual(self.craft()["Testa Core"], ("Check in game", "Ferrite not read: the table gives no amount"))

    # ---- recipes read from the table
    def test_recipe_reads_its_needs_from_the_table(self):
        rows = [words(r) for r in cell_rows(blk(self.built(), "recipe-held brava").group(0))]
        self.assertEqual([r[:2] for r in rows], [["Cobalt", "0.16 SCU"], ["Azurite", "0.03 SCU"]])     # two records, sums
        b = blk(self.page(), "recipe-held brava").group(0)
        self.assertIn("Needs from the recipes of Brava Helmet and Brava Core <span class=\"k game\">game</span>.", b)
        self.assertIn('<p class="note"><span class="chip">Set aside</span> A note printed under the table.</p>', b)
        st = self.state()
        st["recipes"]["brava"]["blueprints"] = ["BP_CRAFT_tst_light_armor_core_01_01_01"]
        st["recipes"]["gem"] = {"title": "Two gems", "blueprints": ["BP_CRAFT_GEMS_TST_Brooch"] * 2}
        st["recipes"]["three"] = {"title": "Three cores", "blueprints": ["BP_CRAFT_tst_light_armor_core_01_01_01"] * 3}
        self.set_state(st)
        self.set_page(self.page().replace("<!-- gp:end recipe-held brava -->", "<!-- gp:end recipe-held brava -->\n"
                                          "<!-- gp:begin recipe-held gem -->\n<!-- gp:end recipe-held gem -->\n"
                                          "<!-- gp:begin recipe-held three -->\n<!-- gp:end recipe-held three -->"))
        p = self.built()
        self.assertEqual([words(r)[:2] for r in cell_rows(blk(p, "recipe-held brava").group(0))], [["Ferrite", "0.5 SCU"]])   # as stored
        self.assertEqual([words(r)[:3] for r in cell_rows(blk(p, "recipe-held gem").group(0))],
                         [["Glimmer", "6 pieces", "Check in game"]])     # whole; pieces against a lot read in SCU (T126 L2)
        self.assertEqual([words(r)[2] for r in cell_rows(blk(p, "recipe-held part").group(0))][1], "0.00, 1 lot not read")   # typed: as before
        self.assertEqual([words(r)[:2] for r in cell_rows(blk(p, "recipe-held three").group(0))], [["Ferrite", "1.50 SCU"]])
        self.assertIn("Needs from the recipes of 3 × Testa Core", blk(p, "recipe-held three").group(0))

    def test_recipe_with_an_objective_must_agree_with_the_table(self):
        def haul_from(recs):
            st = self.state()
            st["recipes"]["haul"]["blueprints"] = recs
            self.set_state(st)
        haul_from(["BP_CRAFT_tst_light_armor_core_01_01_01"] * 5)          # 5 × 0.5 = 2.50, the objective's typed need
        rows = [words(r) for r in cell_rows(blk(self.built(), "recipe-held haul").group(0))]
        self.assertEqual(rows[0][:3], ["Ferrite", "2.50 SCU", "0.80 at q400 or better, 1.20 below"])     # the objective's floor kept
        haul_from(["BP_CRAFT_tst_rifle_ballistic_01"])
        self.refuses("the blueprints of the recipe haul take 1.00 SCU (the table wins: change the objective's need_scu)")
        haul_from(["BP_CRAFT_tst_light_armor_core_01_01_01"] * 5 + ["BP_CRAFT_POWR_TST_S01_Sparky_SCItem"])
        self.refuses("the blueprints of the recipe haul take Cobalt (0.40 SCU), which the objective's materials do not list")
        haul_from(["BP_CRAFT_POWR_TST_S01_Sparky_SCItem"])
        self.refuses("state.objectives haul: Ferrite is typed with a need of 2.50 SCU, and no blueprint of the recipe haul takes it in SCU")

    def test_recipe_blueprint_rules(self):
        self.state_says(lambda st: st["recipes"]["brava"].__setitem__("blueprints", []), "state.recipes.brava.blueprints: names no blueprint")
        self.fresh()
        self.state_says(lambda st: st["recipes"]["brava"].__setitem__("materials", [{"ore": "Cobalt", "need_scu": "0.16"}]),
                        "state.recipes.brava.materials[0].need_scu: a recipe that names blueprints reads its needs from the blueprint table")
        self.fresh()
        self.state_says(lambda st: st["recipes"]["haul"].update(blueprints=["BP_CRAFT_tst_rifle_ballistic_01"], materials=[{"ore": "Ferrite"}]),
                        "state.recipes.haul: names blueprints, an objective and materials")
        self.fresh()
        self.state_says(lambda st: st["recipes"]["brava"]["blueprints"].append("BP_CRAFT_Carryable_TST_Probe"),
                        "state.recipes.brava.blueprints[2]: BP_CRAFT_Carryable_TST_Probe is no player blueprint of the blueprint table")
        self.fresh()
        self.state_says(lambda st: st["recipes"]["brava"].__setitem__("materials", [{"ore": "Ferrite", "min_quality": 500}]),
                        "state.recipes.brava.materials[0]: Ferrite is no material of its blueprints (Cobalt, Azurite)")
        self.fresh()
        self.state_says(lambda st: st["recipes"]["brava"].__setitem__("note", "<div>x</div>"), "state.recipes.brava.note: <div> is not allowed")

    def test_recipe_notes_two_tiers_and_choose_and_refuses_a_choice_of_materials(self):
        def two(d):
            b = d["blueprints"]["BP_CRAFT_tst_brava_medium_core_01_01_01"]
            b["tiers"].append(json.loads(json.dumps(b["tiers"][0])))
            b["tiers"][1]["slots"][0]["options"][0]["amount"] = 9.0
        self.edit_json("blueprints", two)
        st = self.state()
        st["recipes"]["brava"]["blueprints"].append("BP_CRAFT_RADR_TST_S02_Echo_SCItem")
        self.set_state(st)
        b = blk(self.built(), "recipe-held brava").group(0)
        self.assertIn("Brava Core has 2 recipe tiers; the needs are tier 1&#x27;s.", b)
        self.assertIn("Echo fills any 2 of its 3 parts; the needs list every part.", b)
        self.assertEqual([words(r)[:2] for r in cell_rows(b)], [["Cobalt", "0.36 SCU"], ["Azurite", "0.23 SCU"], ["Ferrite", "0.25 SCU"]])
        self.edit_json("blueprints", lambda d: d["blueprints"]["BP_CRAFT_tst_brava_medium_helmet_01_01_01"]["tiers"][0]["slots"][1]["options"]
                       .append({"amount": 0.01, "kind": "resource", "min_quality": 0, "name": "Ferrite", "ore": "Ferrite", "resource": "Ferrite", "unit": "SCU"}))
        self.refuses("of BP_CRAFT_tst_brava_medium_helmet_01_01_01 offers 2 materials; a need is read from a part with one")

    def test_recipe_floor_from_its_materials(self):
        st = self.state()
        st["recipes"]["brava"]["materials"] = [{"ore": "Cobalt", "min_quality": 600}]
        st["lots"].append({"ore": "Cobalt", "q": 500, "scu": "1.0", "at": "Home Port", "known": {"kind": "you", "when": "Jan 5"}})
        self.set_state(st)
        rows = [words(r) for r in cell_rows(blk(self.built(), "recipe-held brava").group(0))]
        self.assertEqual(rows[0][:3], ["Cobalt", "0.16 SCU", "0.00 at q600 or better, 1.00 below"])

    def test_recipe_without_the_table(self):
        self.paths.blueprints.unlink()
        b = blk(self.built(), "recipe-held brava").group(0)
        self.assertIn("Its needs come from the blueprint table, which is not on this PC", b)
        self.assertNotIn("<td", b)                   # nothing typed to fall back on: no row is made up


class TestC5Refresh(Base):
    """C5 (T129): refresh runs the blueprint table, build, check, then names every game table from another build."""

    def setUp(self):
        super().setUp()
        self.manifest = self.tmp / "build_manifest.id"
        self.manifest.write_text(json.dumps({"Data": {"Branch": "test", "Version": "1.0.0.1"}}), encoding="utf-8")
        self.calls = []

    def fake_catalog(self, rc=0, msg="", lines=("  35 blueprints",)):
        def run(paths, out):
            self.calls.append(paths.blueprints)
            for line in lines:
                out("catalog " + line)
            return rc, msg
        return mock.patch.object(gp, "run_catalog", run)

    def refresh(self, manifest=None):
        self.log = []
        return gp.refresh(self.paths, self.out, manifest=manifest or self.manifest)

    def test_refresh_runs_every_step(self):
        with self.fake_catalog():
            self.assertEqual(self.refresh(), 0, "\n".join(self.log))
        text = "\n".join(self.log)
        for step in ("step 1 of 4", "step 2 of 4", "step 3 of 4", "step 4 of 4", "refresh: done; every table is from build 1.0.0.1"):
            self.assertIn(step, text)
        self.assertIn("dashboard/reference/build_reference.py (dashboard/CLAUDE.md), which refresh does not run", self.log[0])
        self.assertIn("catalog   35 blueprints", text)
        self.assertIn("check: 0 problems", text)
        self.assertEqual(self.calls, [self.paths.blueprints])
        self.assertTrue(self.paths.plan_out.exists())                # the build wrote

    def test_refresh_stops_first_on_a_dashboard_table_from_another_build(self):     # review T126 of T129, L1
        self.build()
        before = Snapshot(self.paths)
        TestOreCatalog.edit_json(self, "ores", lambda d: d["_meta"].__setitem__("build", "0.9.0.7"))
        TestOreCatalog.edit_json(self, "refineries", lambda d: d["_meta"].pop("build"))
        with self.fake_catalog():
            self.assertEqual(self.refresh(), 1)
        self.assertIn("STALE  ores: ores.json is from build 0.9.0.7; the game is build 1.0.0.1; the dashboard's routine writes it", self.log)
        self.assertIn("STALE  refineries: refineries.json states no build; the game is build 1.0.0.1; the dashboard's routine writes it", self.log)
        self.assertIn("table  contracts: build 1.0.0.1", self.log)
        self.assertTrue(self.log[-1].startswith("refresh: stopped before step 1: 2 of the dashboard's tables not from the installed build "
                                                "(ores, refineries); the dashboard's tables"), self.log[-1])
        self.assertEqual(self.calls, [])                              # nothing read from Data.p4k, nothing built
        self.assertTrue(Snapshot(self.paths) == before)

    def test_refresh_names_a_blueprint_table_from_another_build(self):
        TestOreCatalog.edit_json(self, "blueprints", lambda d: d["_meta"].__setitem__("build", "0.9.0.7"))
        with self.fake_catalog():
            self.assertEqual(self.refresh(), 1)
        self.assertIn("STALE  blueprints: blueprints.json is from build 0.9.0.7; the game is build 1.0.0.1; "
                      "tools/gameplan_catalog.py build writes it (step 1)", self.log)
        self.assertEqual(self.log[-1], "refresh: stopped at step 4: the blueprint table is not from the installed build")

    def test_refresh_stops_at_the_catalog(self):
        self.build()
        before = Snapshot(self.paths)
        with self.fake_catalog(rc=1, msg="Data.p4k not found: pass --p4k <path>"):
            self.assertEqual(self.refresh(), 1)
        self.assertEqual(self.log[-1], "refresh: stopped at step 1, tools/gameplan_catalog.py build (exit 1): Data.p4k not found: pass --p4k <path>")
        self.assertFalse(any("step 2" in line for line in self.log))
        self.assertTrue(Snapshot(self.paths) == before)

    def test_refresh_stops_at_the_build_and_at_the_check(self):
        st = self.state()
        st["schema"] = 2
        self.set_state(st)
        with self.fake_catalog():
            self.assertEqual(self.refresh(), 1)
        self.assertEqual(self.log[-1], "refresh: stopped at step 2, build (the lines above say why)")
        self.assertFalse(any("step 3" in line for line in self.log))
        self.fresh()
        with self.fake_catalog(), mock.patch.object(gp, "check", lambda paths, out: 1):
            self.assertEqual(self.refresh(), 1)
        self.assertEqual(self.log[-1], "refresh: stopped at step 3, check (the lines above say why)")

    def test_refresh_needs_the_installed_build(self):
        with self.fake_catalog():
            self.assertEqual(self.refresh(manifest=self.tmp / "nothing.id"), 1)
        self.assertTrue(self.log[-1].startswith("refresh: stopped before step 1: the installed build is not known (cannot read"))
        self.assertEqual(self.calls, [])
        self.manifest.write_text('{"Data": {}}', encoding="utf-8")
        with self.fake_catalog():
            self.assertEqual(self.refresh(), 1)
        self.assertTrue(self.log[-1].endswith("names no Data.Version)"))

    def test_run_catalog_command_line(self):
        done = mock.Mock(returncode=2, stdout="  35 blueprints\n\n  out written\n".encode(), stderr=b"warning\nores table not found: x\n")
        with mock.patch.object(gp.subprocess, "run", return_value=done) as run:
            self.log = []
            rc, msg = gp.run_catalog(self.paths, self.out)
        cmd = run.call_args[0][0]
        self.assertEqual(cmd, [sys.executable, str(gp.CATALOG), "build", "--out", str(self.paths.blueprints),
                               "--ores", str(self.paths.ref / "ores.json")])
        self.assertNotIn("shell", run.call_args[1])
        self.assertEqual((rc, msg), (2, "ores table not found: x"))
        self.assertEqual(self.log, ["catalog   35 blueprints", "catalog   out written"])

    def test_the_command_line_takes_refresh(self):
        fx = self.tmp / "fx"
        args = ["refresh", "--page", str(fx / "page.html"), "--state", str(fx / "state.json"), "--plan-out", str(fx / "out" / "plan.json"),
                "--history", str(fx / "history"), "--ref", str(fx / "reference"), "--rig", str(fx / "rig.json"),
                "--prices", str(fx / "prices.json"), "--blueprints", str(fx / "blueprints.json"), "--manifest", str(self.manifest)]
        with self.fake_catalog(), mock.patch("builtins.print"):
            self.assertEqual(gp.main(args), 0)
        self.assertEqual(self.calls, [fx / "blueprints.json"])


class TestEdgeLeavesNoTabEntry(unittest.TestCase):
    """Every headless Edge the tool starts carries the switch that keeps its page out of Windows' Alt+Tab list."""

    def test_every_command_line_has_the_switch(self):
        """The tool builds no command line of its own (T350): it hands its switches to tools/headless.py, which adds
        the shared part with the switch (and refuses one that restates it)."""
        lines = [gp.measure_command(FIXTURE / "page.html", 1920),
                 gp.shot_command(FIXTURE / "page.html", "/tmp/x.png", "&only=now", 1920, 2600, "dark")]
        for cmd in lines:
            self.assertIn("--disable-features=msWindowTabManagerPublic", headless.command("edge", "/tmp/p", cmd))
        src = TOOL.read_text(encoding="utf-8")
        for switch in ("--headless", "--user-data-dir", "--disable-features", "--disable-gpu"):
            self.assertNotIn(switch, src, "a command line of the tool's own: start the browser through tools/headless.py")
        self.assertEqual(src.count("headless.run("), 2, "the measuring run and the shots")

    def test_a_guard_that_stops_the_shots_is_said_and_starts_nothing(self):
        said, made, real = [], [], tempfile.mkdtemp

        def mkdtemp(*a, **kw):
            made.append(Path(real(*a, **kw)))
            return str(made[-1])
        with tempfile.TemporaryDirectory() as d, QuietGuard(reader=lambda: None), \
                mock.patch.object(gp, "find_browser", return_value="edge"), \
                mock.patch.object(gp.subprocess, "run", side_effect=AssertionError("a browser was started")), \
                mock.patch.object(gp.tempfile, "mkdtemp", side_effect=mkdtemp):
            rc = gp.shots(gp.Paths(page=FIXTURE / "page.html"), d, (), out=said.append)
        if not headless._WINDOWS:
            self.skipTest("the guard exists only on Windows")
        self.assertEqual(rc, 1)
        self.assertTrue(any("stopped by the browser guard" in s and "GuardUnavailable" in s for s in said), said)
        self.assertEqual(sorted(p.name.split("-")[1] for p in made), ["measure", "shots"])   # gameplan-shots-: new_profile's
        self.assertEqual([p for p in made if p.exists()], [], "the profile and the copy were removed")


class TestShotWidths(unittest.TestCase):
    def test_widths_replace_the_defaults(self):
        names = [s[0] for s in gp.shot_list((FIXTURE / "page.html").read_text(encoding="utf-8"), widths=(3840, 1080), big=False)]
        self.assertIn("03-ores-3840", names)
        self.assertIn("03-ores-1080", names)
        self.assertFalse([n for n in names if n.startswith("99-") or n.endswith("-1920")])
        with mock.patch("builtins.print"):
            self.assertEqual(gp.main(["shots", "--widths", "wide"]), 2)
            self.assertEqual(gp.main(["shots", "--widths", "100"]), 2)


class TestOreLoadout(Base):
    """T666 (plan T657 5.4, L4 to L7): the ore-loadout block, from the fixture's invented mining.json."""

    def table(self, name):
        return json.loads((self.paths.ref / f"{name}.json").read_text(encoding="utf-8"))

    def put(self, name, data):
        (self.paths.ref / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def edit(self, name, change):
        d = self.table(name)
        change(d)
        self.put(name, d)

    def block(self, arg):
        return gp.b_ore_loadout(gp.Ctx(self.state(), self.paths, self.page()), arg)

    def rows(self, arg):
        """[(label, value as text with marks as [word])] and the note, of the block as written."""
        from html import unescape
        b = unescape(self.block(arg))
        out = []
        for label, value in re.findall(r'<tr><th scope="row">(.*?)</th><td>(.*?)</td></tr>', b):
            value = re.sub(r'<span class="k [a-z]+">(.*?)</span>', r"[\1]", value)
            out.append((label, re.sub(r"<(?!br)[^>]+>", "", value)))
        note = re.search(r'<p class="note">(.*?)</p>', b, re.S).group(1)
        return out, re.sub(r'<span class="k [a-z]+">(.*?)</span>', r"[\1]", note)

    def test_s1_a_ship_ore(self):
        self.edit("mining", lambda d: d.pop("flown"))
        rows, note = self.rows("Ferrite")
        self.assertEqual([r[0] for r in rows], ["Mine it with", "Modules", "If a rock reads impossible"])
        self.assertEqual(rows[0][1], "Test Hauler, Test Laser [you]")
        self.assertEqual(rows[1][1], "Kestrel + Kestrel [you]")
        self.assertEqual(rows[2][1], "Overrun + Overrun (always on, crafted): a rock 1.3 times as heavy [worked out]<br>"
                                     "Flare + Flare, fired: a rock 2.3 times as heavy [worked out]")
        self.assertIn("a resistance of 0.52, so the laser keeps 35 % of its power on it; instability 300; the green window "
                      "is 7.3 % of the bar with this pair [game] [worked out].", note)
        self.assertIn("the mass a set breaks is not confirmed in play.", note)
        self.edit("mining", lambda d: d.update(mass_proven=True))
        self.assertNotIn("not confirmed in play", self.rows("Ferrite")[1])
        self.assertIn('<h4>Recommended loadout</h4>', self.block("Ferrite"))

    def test_s2_the_gadget_comes_last(self):
        self.edit("mining", lambda d: d["ores"]["Ferrite"].update(gadget={"name": "Wedge", "ratio": 4.04, "with": ["Flare", "Flare"]}))
        rows, _ = self.rows("Ferrite")
        labels = [r[0] for r in rows]
        self.assertEqual(labels, ["Mine it with", "Modules", "If a rock reads impossible", "Last resort", "Your report"])
        self.assertEqual(rows[3][1], "a Wedge on the rock, with Flare + Flare fired: a rock 4.0 times as heavy [worked out]")
        self.edit("mining", lambda d: d["ores"]["Ferrite"].update(harder=[], gadget={"name": "Wedge", "ratio": 1.9, "with": ["Kestrel", "Kestrel"]}))
        rows, _ = self.rows("Ferrite")
        self.assertEqual(rows[2][1], "no set of the rule reaches further than this one [worked out]")
        self.assertEqual(rows[3][1], "a Wedge on the rock, with Kestrel + Kestrel: a rock 1.9 times as heavy [worked out]")

    def test_trip_the_pair_for_a_trip_named_with_the_default(self):
        def trip(d):
            d["ores"]["Ferrite"].update(trip=True, resistance=0.7, harder=[{"modules": ["Flare", "Flare"], "ratio": 1.66, "fire": ["Flare", "Flare"]}])
            d["ores"]["Ferrite"]["setup"]["modules"] = ["Overrun", "Overrun"]
        self.edit("mining", trip)
        rows, note = self.rows("Ferrite")
        self.assertEqual(rows[1][1], "Overrun + Overrun (crafted), fitted for a trip to this ore; your default is Kestrel + Kestrel [you · Jan 2]")
        self.assertEqual(rows[2][1], "Flare + Flare, fired: a rock 1.7 times as heavy [worked out]")
        self.assertIn("the laser keeps 13 % of its power on it", note)   # 12.5, half up
        self.assertIn("Under 25 % of its power, the rule fits the pair for a trip.", note)

    def test_s3_the_report_and_its_day(self):
        p = self.built()
        b = blk(p, "ore-loadout Ferrite").group(0)
        self.assertIn('<th scope="row">Your report</th><td>Mined in the test field with two Kestrel: no damage to the hauler. '
                      '<span class="k you">you · Jan 2</span></td>', b)
        self.assertIn('<b>Kestrel + Kestrel</b> <span class="k you">you · Jan 2</span>', b)
        self.assertEqual(self.check(), 0, "\n".join(self.log))

    def test_s4_a_vehicle_ore(self):
        self.edit("ores", lambda d: d["ores"]["Glimmer"].update(modes=["vehicle"], found=[dict(d["ores"]["Glimmer"]["found"][0], mode="vehicle")]))
        rows, note = self.rows("Glimmer")
        self.assertEqual(rows, [("Mine it with", "Test Suit, Test Suit Laser at full power [game] [ref · CIG Q&A · Mar 2025]"),
                                ("Modules", "none fits this laser [game]")])
        self.assertEqual(note, "Not tried in play yet. The records hold no mass for this rock, so whether the laser breaks every one is not worked out.")
        self.edit("mining", lambda d: d["tools"]["vehicle"].update(slots=2))
        rows, note = self.rows("Glimmer")
        self.assertEqual(rows[-1], ("Modules", "?"))
        self.assertIn("Not worked out: the module table gives the Test Suit Laser module ports a player can use", note)

    def test_s5_a_hand_ore_on_open_ground_in_the_order_of_hand_first(self):
        rows, note = self.rows("Glimmer")
        multi = "Test Multi-Tool with the Test Head (beam 0.05) [game]"
        suit = "Test Suit with its power reduced (beam 0.12) [game] [worked out] [ref · CIG Q&A · Mar 2025]"
        self.assertEqual(rows, [("Mine it with", multi), ("Or", suit), ("Modules", "none [game]")])
        self.assertEqual(note, "Not tried in play yet. The suit’s laser has a wider window (+35 %) and more instability (+20 %) "
                               "than the hand tool [game]. Which control reduces the suit’s power was not read.")
        self.edit("mining", lambda d: d["tools"].update(hand_first="vehicle"))
        self.assertEqual(self.rows("Glimmer")[0][:2], [("Mine it with", suit), ("Or", multi)])

    def test_s6_a_hand_ore_found_only_inside_or_nowhere(self):
        self.edit("ores", lambda d: d["ores"]["Glimmer"]["found"][0].update(inside=["cave"]))
        rows, note = self.rows("Glimmer")
        self.assertEqual(rows, [("Mine it with", "Test Multi-Tool with the Test Head (beam 0.05) [game]"), ("Modules", "none [game]")])
        self.assertEqual(note, "Not tried in play yet. The Test Suit mines hand rocks too [ref · CIG Q&A · Mar 2025]; whether the "
                               "suit reaches a rock inside a cave is not known.")
        self.edit("ores", lambda d: d["ores"]["Glimmer"].update(found=[]))
        self.assertEqual(self.rows("Glimmer")[1], "Not tried in play yet. The Test Suit mines hand rocks too [ref · CIG Q&A · Mar 2025].")

    def test_s7_an_ore_of_both_classes(self):
        rows, note = self.rows("Carbide-Pure")
        self.assertEqual([r[0] for r in rows], ["Larger rocks", "Hand rocks", "Modules"])
        self.assertEqual(note.count("Not tried in play yet."), 1)
        self.assertIn("The records hold no mass for the larger rocks", note)
        self.edit("ores", lambda d: d["ores"]["Carbide (Pure)"].update(found=[{"spot": "x", "name": "X", "mode": "hand", "share": 1, "rock": "R"},
                                                                              {"spot": "y", "name": "Y", "mode": "vehicle", "share": 1, "rock": "S", "inside": ["cave"]}]))
        rows, note = self.rows("Carbide-Pure")
        self.assertEqual([r[0] for r in rows], ["Larger rocks", "Hand rocks", "Or", "Modules"])
        self.assertTrue(note.endswith("Whether the suit reaches a rock inside a cave is not known."), note)

    def test_s8_never_the_default_in_place_of_an_answer(self):
        cases = [(lambda d: d["ores"].pop("Ferrite"), "Not worked out: the module table has no entry for this ore."),
                 (lambda d: d["ores"]["Ferrite"]["setup"].update(modules="Kestrel"),
                  "Not worked out: the module table’s entry for this ore cannot be read whole (setup holds no modules or no window)."),
                 (lambda d: d["ores"]["Ferrite"]["harder"][0].pop("ratio"), "cannot be read whole (a set of harder lacks"),
                 (lambda d: d["flown"]["Ferrite"].update(when="soon"), "cannot be read whole (the report in flown lacks"),
                 (lambda d: d["_meta"].update(build="9.9"), "Not worked out: the module table is from build 9.9, the ore table from build 1.0.0.1.")]
        for change, words in cases:
            with self.subTest(words=words):
                self.fresh()
                self.edit("mining", change)
                rows, note = self.rows("Ferrite")
                self.assertEqual(rows, [("Mine it with", "Test Hauler, Test Laser [you]"), ("Modules", "?")])
                self.assertIn(words, note.replace("'", "’"))
                self.assertNotIn("Kestrel", self.block("Ferrite"))
        self.fresh()
        self.edit("mining", lambda d: d["tools"]["ship"].pop("laser_name"))
        self.assertEqual(self.rows("Ferrite")[0], [("Modules", "?")])
        self.fresh()
        self.edit("mining", lambda d: d["_meta"].update(build="9.9"))
        rows, note = self.rows("Glimmer")
        self.assertEqual(rows, [("Mine it with", "?"), ("Modules", "?")])
        self.assertNotIn("Test Multi-Tool", self.block("Glimmer"))
        self.fresh()
        self.edit("mining", lambda d: d["tools"].pop("hand"))
        self.assertIn("Not worked out: the module table’s tools cannot be read whole.", self.rows("Glimmer")[1])

    def test_l7_every_name_comes_from_the_table(self):
        def rename(d):
            d["ores"]["Ferrite"]["setup"]["modules"] = ["Zed-1", "Zed-2"]
            d["ores"]["Ferrite"]["harder"] = [{"modules": ["Yod", "Yod"], "ratio": 1.5, "fire": ["Yod"]}]
            d["tools"]["ship"].update(name="Other Ship", laser_name="Other Laser")
            d["tools"]["hand"]["name"] = "Other Hand Tool"
            d["tools"]["vehicle"]["name"] = "Other Suit"
        self.edit("mining", rename)
        p = self.built()
        b = blk(p, "ore-loadout Ferrite").group(0)
        self.assertIn("Other Ship, Other Laser", b)
        self.assertIn("<b>Zed-1 + Zed-2</b>", b)
        self.assertIn("Yod + Yod, Yod fired: a rock 1.5 times as heavy", b)
        self.assertIn("Other Hand Tool", blk(p, "ore-loadout Glimmer").group(0))
        self.assertIn("Other Suit with its power reduced", blk(p, "ore-loadout Glimmer").group(0))
        import io
        import tokenize
        names = ("Rieger", "Surge", "Sabir", "ATLS", "GEO", "Pitman", "Golem", "Lawson", "OreBit", "Multi-Tool", "Kestrel")
        with open(TOOL, "rb") as f:
            for tok in tokenize.tokenize(f.readline):
                if tok.type == tokenize.STRING:
                    hit = [n for n in names if n in tok.string]
                    self.assertFalse(hit, f"gameplan.py line {tok.start[0]} types {hit} in a string")

    def test_l4_cards_adds_the_pair_and_check_wants_it(self):
        p = self.page()
        for ore in ("Ferrite", "Glimmer", "Carbide-Pure"):
            p = p[:blk(p, f"ore-loadout {ore}").start()] + p[blk(p, f"ore-loadout {ore}").end():]
        self.set_page(p)
        self.fails_with("the ore card #ore-glimmer needs ore-loadout Glimmer once")
        self.log = []
        self.assertEqual(gp.cards(self.paths, self.out), 0, "\n".join(self.log))
        new = self.page()
        for ore in ("Ferrite", "Glimmer", "Carbide-Pure"):
            places, load, facts = (new.index(f"<!-- gp:begin {n} {ore} -->") for n in ("ore-places", "ore-loadout", "ore-facts"))
            self.assertLess(places, load)
            self.assertLess(load, facts)
            self.assertIn(f"<!-- gp:end ore-loadout {ore} -->\n", new)
        added = re.compile(r"[ ]*<!-- gp:(?:begin|end) ore-loadout [A-Za-z-]+ -->\n")
        for sid in ("ferrite", "glimmer", "carbide-pure"):
            self.assertEqual(added.sub("", TestCardsCommand.card_text(new, sid)), TestCardsCommand.card_text(p, sid), sid)
        self.log = []
        self.assertEqual(gp.cards(self.paths, self.out), 0)
        self.assertIn("cards: nothing to do: every ore has its card, in its group", self.log)
        self.assertEqual(self.build(), 0, "\n".join(self.log))
        self.assertEqual(self.check(), 0, "\n".join(self.log))

    def test_l4_places_and_loadout_both_missing_land_in_order(self):
        p = self.page()
        for n in ("ore-places", "ore-loadout"):
            m = blk(p, f"{n} Carbide-Pure")
            p = p[:m.start()] + p[m.end():]
        self.set_page(p)
        self.assertEqual(gp.cards(self.paths, self.out), 0, "\n".join(self.log))
        new = self.page()
        order = [new.index(f"<!-- gp:begin {n} Carbide-Pure -->") for n in ("ore-places", "ore-loadout", "ore-facts")]
        self.assertEqual(order, sorted(order))
        self.assertIn("        <!-- gp:begin ore-loadout Carbide-Pure -->\n        <!-- gp:end ore-loadout Carbide-Pure -->\n", new)
        self.fresh()
        p = self.page()
        m = blk(p, "ore-places Glimmer")
        self.set_page(p[:m.start()] + p[m.end():])
        self.assertEqual(gp.cards(self.paths, self.out), 0, "\n".join(self.log))
        new = self.page()
        order = [new.index(f"<!-- gp:begin {n} Glimmer -->") for n in ("ore-places", "ore-loadout", "ore-facts")]
        self.assertEqual(order, sorted(order), "ore-places goes before an ore-loadout already there")
        shell = gp.card_shell("Azurite", {"modes": ["ship"]})
        self.assertLess(shell.index("ore-places Azurite"), shell.index("ore-loadout Azurite"))
        self.assertLess(shell.index("gp:end ore-loadout Azurite"), shell.index("ore-facts Azurite"))

    def test_the_module_table_is_a_page_table(self):
        said = []
        self.assertNotIn("mining", gp._stale_tables(self.paths, "1.0.0.1", said.append, gp.DASHBOARD_TABLES))
        self.edit("mining", lambda d: d["_meta"].update(build="9.9"))
        self.assertIn("mining", gp._stale_tables(self.paths, "1.0.0.1", said.append, gp.DASHBOARD_TABLES))
        (self.paths.ref / "mining.json").unlink()
        self.assertNotEqual(self.build(), 0)
        self.assertTrue(any("mining.json" in line for line in self.log), self.log)


def js_balance(code):
    """The script's brackets, outside its strings and comments, as a list of problems (empty when they pair up). A
    syntax check short of running the script: no JavaScript engine is needed for the tests."""
    probs, stack, i, n = [], [], 0, len(code)
    pairs = {")": "(", "]": "[", "}": "{"}
    while i < n:
        c = code[i]
        if code.startswith("/*", i):
            j = code.find("*/", i + 2)
            if j < 0:
                return probs + [f"a comment at {i} is never closed"]
            i = j + 2
            continue
        if code.startswith("//", i):
            j = code.find("\n", i)
            i = n if j < 0 else j + 1
            continue
        if c in "'\"":
            j = i + 1
            while j < n and code[j] != c:
                if code[j] == "\n":
                    return probs + [f"a string at {i} runs past its line"]
                j += 2 if code[j] == "\\" else 1
            i = j + 1
            continue
        if c in "([{":
            stack.append((c, i))
        elif c in ")]}":
            if not stack or stack[-1][0] != pairs[c]:
                probs.append(f"{c!r} at {i} closes nothing open")
            else:
                stack.pop()
        i += 1
    return probs + [f"{c!r} at {at} is never closed" for c, at in stack]


class TestSteps(Refuses):                             # T672: Back and Forward on the page
    def setUp(self):
        super().setUp()
        self.p = self.built()

    def body(self, name):
        m = re.search(r"<!-- gp:begin %s -->\n(.*?)\n[ \t]*<!-- gp:end %s -->" % (re.escape(name), re.escape(name)), self.p, re.S)
        self.assertIsNotNone(m, name)
        return m.group(1)

    def script(self):
        s = gp.STEPS_SCRIPT
        self.assertTrue(s.startswith("<script>\n") and s.endswith("\n</script>"), s[:20])
        return s[len("<script>\n"):-len("\n</script>")]

    def test_the_build_writes_the_buttons(self):
        b = self.body("steps")
        self.assertEqual(b, gp.STEPS_HTML)
        self.assertRegex(b, r'^<div class="backfwd" data-steps role="group" aria-label="Back and forward" hidden>')
        buttons = re.findall(r"<button ([^>]*)>([^<]*)</button>", b)
        self.assertEqual([t for _a, t in buttons], ["&larr; Back", "Forward &rarr;"])
        back, fwd = (dict(re.findall(r'([\w-]+)="([^"]*)"', a)) for a, _t in buttons)
        self.assertEqual((back["data-step"], fwd["data-step"]), ("back", "forward"))
        self.assertTrue(all(re.search(r"\bdisabled\b", a) and 'type="button"' in a for a, _t in buttons))
        self.assertIn("Alt+Left", back["title"])                    # the keyboard keys, named in the titles
        self.assertIn("Alt+Right", fwd["title"])
        self.assertIn("mouse's back button", back["title"])
        self.assertIn("mouse's forward button", fwd["title"])
        # the group's class is its own: the page styles .steps already (Now's numbered steps), seen on T672's first try
        self.assertEqual(len(re.findall(r'class="[^"]*\bbackfwd\b', TOOL.read_text(encoding="utf-8"))), 1)
        self.assertNotIn('class="steps"', b)

    def test_the_script_is_written_whole_after_the_buttons(self):
        s = self.body("steps-script")
        self.assertEqual(s, gp.STEPS_SCRIPT)
        self.assertEqual((s.count("<script"), s.count("</script")), (1, 1))
        self.assertLess(self.p.index("<!-- gp:begin steps -->"), self.p.index("<!-- gp:begin steps-script -->"))
        self.assertEqual(self.build(), 0)                             # a second build changes nothing
        self.assertEqual(self.page(), self.p)

    def test_the_script_reads_whole(self):
        code = self.script()
        self.assertEqual(js_balance(code), [])
        self.assertFalse("`" in code, "a backtick in the script")    # no template strings: js_balance does not read them
        self.assertIsNone(gp.SCRIPT_NET_RE.search(code))             # the page's rule: no script that fetches
        self.assertEqual(js_balance("(function () { var a = [1, '(']; }"), ["'(' at 0 is never closed"])
        self.assertEqual(js_balance("a /* ( */ ) // ]\n"), ["')' at 10 closes nothing open"])

    def test_the_script_finds_the_buttons_the_block_draws(self):
        code = self.script()
        for sel, attr in (("'[data-steps]'", "data-steps"), ("""'[data-step="back"]'""", 'data-step="back"'),
                          ("""'[data-step="forward"]'""", 'data-step="forward"')):
            self.assertIn(sel, code)
            self.assertIn(attr, gp.STEPS_HTML)

    def test_what_the_script_rests_on(self):
        code = self.script()
        # the browser's own history, through the Navigation API; without it nothing changes and the buttons stay hidden
        self.assertIn("if (!nav || typeof nav.addEventListener !== 'function'", code)
        self.assertLess(code.index("if (!nav ||"), code.index("bar.hidden = false"))
        # a step back or forward is put back by the script, never by the browser's scroll (the view script sets the
        # history's scroll to manual), and at once: the page scrolls smoothly by its stylesheet
        self.assertIn("e.intercept({ scroll: 'manual', focusReset: 'manual'", code)
        self.assertIn("behavior: 'instant'", code)
        self.assertNotIn("scrollRestoration", code)                  # the view script's to set, not this one's
        # the place of the step being left is kept in that step, before the browser moves
        self.assertIn("nav.updateCurrentEntry({ state: s })", code)
        self.assertGreaterEqual(code.count("keep();"), 3)
        # a click on a link to the #target already in the address is a step of its own
        self.assertIn("e.userInitiated", code)
        self.assertIn("nav.navigate(to.url, { history: 'push' })", code)
        # the buttons: off where there is nowhere to go, as the window's history says
        self.assertIn("back.disabled = !nav.canGoBack; fwd.disabled = !nav.canGoForward;", code)
        self.assertIn("nav.addEventListener('currententrychange', mark)", code)

    def test_each_is_required_once(self):
        for name in ("steps", "steps-script"):
            with self.subTest(name=name):
                self.fresh()
                p = self.built()
                m = blk(p, name)
                self.set_page(p[:m.start()] + p[m.end():])
                self.fails_with(f"the page needs the block {name} exactly once, and has it 0 times")
                self.refuses(f"needs the block {name} exactly once")
                self.set_page(p[:m.end()] + m.group(0) + p[m.end():])
                self.fails_with(f"the page needs the block {name} exactly once, and has it 2 times")

    def test_the_script_before_its_buttons(self):
        m = blk(self.p, "steps-script")
        p = self.p[:m.start()] + self.p[m.end():]
        i = p.index("<!-- gp:begin steps -->")
        self.set_page(p[:i] + m.group(0) + p[i:])
        self.fails_with("steps-script at line")
        self.fails_with("comes before steps at line")
        self.refuses("comes before steps")

    def test_a_block_changed_by_hand(self):
        for name, old, new in (("steps", " hidden>", ">"), ("steps-script", "bar.hidden = false;", "")):
            with self.subTest(name=name):
                self.set_page(self.p.replace(old, new, 1))
                self.fails_with(f"{name} is out of date or was edited by hand")


class TestSearch(Refuses):                            # T685: the Jump box searches as it is typed in
    def setUp(self):
        super().setUp()
        self.p = self.built()

    def body(self, name):
        m = re.search(r"<!-- gp:begin %s -->\n(.*?)\n[ \t]*<!-- gp:end %s -->" % (re.escape(name), re.escape(name)), self.p, re.S)
        self.assertIsNotNone(m, name)
        return m.group(1)

    def script(self):
        s = gp.SEARCH_SCRIPT
        self.assertTrue(s.startswith("<script>\n") and s.endswith("\n</script>"), s[:20])
        return s[len("<script>\n"):-len("\n</script>")]

    def test_the_build_writes_the_list_and_its_script(self):
        b = self.body("search")
        self.assertEqual(b, gp.SEARCH_HTML + "\n" + gp.SEARCH_SCRIPT)
        self.assertEqual((b.count("<style"), b.count("</style>"), b.count("<script"), b.count("</script>")), (1, 1, 1, 1))
        # the list's box: empty and hidden until the script fills it, a listbox the input names
        self.assertRegex(b, r'<div class="jumpfind" id="jumpfind" role="listbox" aria-label="[^"]+" hidden></div>')
        self.assertEqual(self.p.count('id="jumpfind"'), 1)
        self.assertLess(b.index("</style>"), b.index('id="jumpfind"'))
        self.assertLess(b.index('id="jumpfind"'), b.index("<script>"))
        self.assertEqual(self.build(), 0)                             # a second build changes nothing
        self.assertEqual(self.page(), self.p)

    def test_the_script_reads_whole(self):
        code = self.script()
        self.assertEqual(js_balance(code), [])
        self.assertFalse("`" in code, "a backtick in the script")
        self.assertIsNone(gp.SCRIPT_NET_RE.search(code))
        self.assertIsNone(gp.SCRIPT_NET_RE.search(gp.SEARCH_HTML))
        self.assertNotIn("%(", code)                                  # every limit filled in
        self.assertIn("var NAMES = 8, TEXTS = 12, WAIT = 80;", code)
        self.assertEqual(gp.SEARCH_LIMITS, {"NAMES": 8, "TEXTS": 12, "WAIT": 80})

    def test_what_the_script_rests_on(self):
        code = self.script()
        # the ids it reads: the Jump box and its datalist on the page, its own list in the block
        for wanted in ("getElementById('jump')", "getElementById('jumpfind')", "getElementById('jumplist')"):
            self.assertIn(wanted, code)
        self.assertIn('<input id="jump"', self.p)
        self.assertIn('<datalist id="jumplist">', self.p)
        # no second dropdown: the datalist comes off the box when the script runs (with scripts off it stays)
        self.assertIn("box.removeAttribute('list');", code)
        self.assertIn("data.querySelectorAll('option')", code)
        self.assertIn("getAttribute('data-id')", code)
        self.assertIn('data-id="', self.body("jump"))
        # a move is one step of the window's history, made as the old Jump box made it; nothing else moves the address
        self.assertEqual(code.count("location.hash = "), 1)
        for other in ("pushState", "replaceState", "navigation.navigate", "location.href =", "location.assign"):
            self.assertNotIn(other, code)
        # the page's text: the main column only, never hidden parts, scripts, styles or the datalist
        self.assertIn("document.querySelector('main')", code)
        for tag in ("SCRIPT", "STYLE", "TEMPLATE", "DATALIST", "OPTION"):
            self.assertRegex(code, r"\b%s: 1\b" % tag)                # \b: NOSCRIPT is not SCRIPT
        self.assertIn("n.hidden", code)
        # the keys, the close on blur and on an empty box, the cap on both kinds of hit, a debounce
        for key in ("'ArrowDown'", "'ArrowUp'", "'Enter'", "'Escape'"):
            self.assertIn(key, code)
        self.assertIn("box.addEventListener('blur', close);", code)
        self.assertIn("if (!q) { close(); return; }", code)
        self.assertIn(".slice(0, NAMES)", code)
        self.assertIn("out.texts.length < TEXTS", code)
        self.assertIn("setTimeout(update, WAIT)", code)
        # the page may put the block anywhere: the script waits for the page to be read
        self.assertIn("document.addEventListener('DOMContentLoaded', start)", code)
        # the look is the page's own: its color and font variables, nothing typed in but the shadow
        css = gp.SEARCH_HTML
        self.assertEqual(sorted(set(re.findall(r"var\((--[\w-]+)\)", css))),
                         ["--accent-ink", "--accent-soft", "--f-body", "--go", "--go-soft", "--ink", "--ink-2", "--muted",
                          "--rule", "--surface", "--surface-2"])
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b", css), [])

    def test_it_is_required_once(self):
        m = blk(self.p, "search")
        self.set_page(self.p[:m.start()] + self.p[m.end():])
        self.fails_with("the page needs the block search exactly once, and has it 0 times")
        self.refuses("needs the block search exactly once")
        self.set_page(self.p[:m.end()] + m.group(0) + self.p[m.end():])
        self.fails_with("the page needs the block search exactly once, and has it 2 times")

    def test_it_needs_the_jump_box_and_its_list(self):
        self.set_page(self.p.replace('<input id="jump" list="jumplist" autocomplete="off">\n', "", 1))
        self.fails_with('the search block needs the Jump box, an <input id="jump">, on the page')
        self.refuses("the search block needs the Jump box")
        self.set_page(self.p.replace('<datalist id="jumplist">', '<datalist id="jumpnames">', 1))
        self.fails_with('reads its names from <datalist id="jumplist">, which must hold the jump block')
        self.set_page(self.p)
        self.assertEqual(self.check(), 0, "\n".join(self.log))

    def test_a_block_changed_by_hand(self):
        for old, new in (("box.removeAttribute('list');", ""), (" hidden></div>", "></div>")):
            with self.subTest(old=old):
                self.set_page(self.p.replace(old, new, 1))
                self.fails_with("search is out of date or was edited by hand")


if __name__ == "__main__":
    unittest.main(verbosity=1)
