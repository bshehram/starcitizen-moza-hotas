"""Tests of scguide/migrate.py (SC Guide plan T854, section 5.1; stage J2, T875).

    python -B -m unittest discover -s tools -p "test_guide_migrate.py"

On the invented fixture `scguide_fixture/migrate/` (no real lot, place, ship, player or account):
a schema-1 state file, a page with a journal of two days in two years and a gallery, the reused
tables a name may resolve to (ref/), the game tables K8 and K9 write (game/reputation.json, game/mission_extras.json, invented), a blueprint
catalog, a move map and a name map (names.json). Every run writes into a temporary folder.
"""
import datetime
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import gameplan
from scguide import migrate as M
from scguide import user as U

FX = Path(__file__).resolve().parent / "scguide_fixture" / "migrate"


def names():
    return M.Names.from_tables(FX / "ref", FX / "game", FX / "blueprints.json")


class Run(unittest.TestCase):
    """One migration of the fixture, shared by the tests that read its output."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="t875-"))
        cls.out = cls.tmp / "out"
        cls.lines = []
        cls.names = names()
        cls.code, cls.rep = M.migrate(FX / "state.json", FX / "page" / "index.html", cls.out, cls.names,
                                      json.loads((FX / "moves.json").read_text(encoding="utf-8")), None, cls.lines.append)
        cls.state = json.loads((cls.out / "user" / "state.json").read_text(encoding="utf-8"))
        cls.src = json.loads((FX / "state.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def day(self, d):
        return {e["id"]: e for e in json.loads((self.out / "user" / "journal" / d[:4] / (d + ".json")).read_text(encoding="utf-8"))["entries"]}

    # the run as a whole -------------------------------------------------------------------------------
    def test_exit_and_store_passes_user_check(self):
        self.assertEqual(self.code, 0, self.lines)
        faults, comp = U.check_store(U.read_store(self.out / "user"), self.names.ids)
        self.assertEqual(faults, [])
        self.assertEqual(self.rep["store_faults"], [])
        faults, _comp, files, _plan = U.prepare(U.Paths(self.tmp / "out", None), self.names.ids)
        self.assertEqual(faults, [])

    def test_rm1_holds_for_every_fixture_entry(self):
        self.assertEqual(self.rep["rm1_differs"], [])
        self.assertEqual(self.rep["counts"]["journal_entries"], 5)
        self.assertFalse(any(line.startswith("R-M1") for line in self.lines))

    def test_rm3_every_leaf_carried_or_reported(self):
        paths = [p for p, _v in M.leaves(self.src, "")]
        rep_paths = [r["path"] for r in self.rep["reported"]]
        c = self.rep["counts"]
        self.assertEqual(c["state_values"], len(paths))
        self.assertEqual(c["carried"] + c["reported"], len(paths))
        self.assertEqual(len(rep_paths), c["reported"])
        self.assertTrue(set(rep_paths) <= set(paths))
        # each reported value is the source's value at that path
        src = dict(M.leaves(self.src, ""))
        for r in self.rep["reported"]:
            self.assertEqual(r["value"], src[r["path"]], r["path"])

    def test_rm3_stops_a_run_that_drops_a_fact(self):
        orig = M.StateMover.rejected

        def drop_what(self, path, x, dst):
            x = dict(x)
            return orig(self, path, {k: v for k, v in x.items() if k != "what"}, dst)
        M.StateMover.rejected = drop_what
        try:
            with tempfile.TemporaryDirectory() as t:
                with self.assertRaisesRegex(M.MigrateError, r"R-M3: 1 value.*rejected\[0\]\.what"):
                    M.migrate(FX / "state.json", FX / "page" / "index.html", Path(t) / "o", self.names, {}, None, lambda s: None)
                self.assertFalse((Path(t) / "o" / "user" / "state.json").exists())
        finally:
            M.StateMover.rejected = orig

    def test_refuses_a_folder_that_holds_files(self):
        with self.assertRaises(M.MigrateError):
            M.migrate(FX / "state.json", FX / "page" / "index.html", self.out, self.names, {}, None, lambda s: None)

    # names ----------------------------------------------------------------------------------------------
    def unresolved(self, path):
        return [u for u in self.rep["unresolved"] if u["path"] == path]

    def test_resolved_names_become_links(self):
        s = self.state
        self.assertEqual(s["home"], "place:home_port")
        self.assertEqual([x["ore"] for x in s["lots"]], ["ore:ferrite", "resource:dustweed", "ore:glimmer"])
        self.assertEqual(s["lots"][1]["at"], "place:home_port")          # a name another code of the place gives
        self.assertEqual(s["ships"], [{"ship": "ship:exmp_hauler", "at": "place:far_station",
                                       "known": {"kind": "you", "when": "2027-01-09"}}])  # the NPC variant is no candidate
        self.assertEqual(s["standing"][0]["ladder"], "ladder:guild_standing")
        self.assertEqual(s["rejected"][0]["giver"], "giver:example_giver")
        self.assertEqual(s["plan"]["refine_method"], "method:quicksort")
        self.assertEqual([b["bp"] for b in s["blueprints"]], ["bp:bp_craft_exmp_rifle_01", "bp:bp_craft_exmp_twin_b",
                                                              "bp:bp_craft_exmp_twin_a", "bp:bp_craft_exmp_courier"])
        self.assertEqual(s["blueprints"][0]["from"], "contract:exmp_contract_01")
        self.assertEqual(s["blueprints"][2]["from"], "contract:exmp_job_02")   # T878: "<giver>, <contract title>"

    def test_an_ambiguous_name_is_reported_and_left_out(self):
        u = self.unresolved("ships[1].ship")
        self.assertEqual(len(u), 1)
        self.assertEqual(u[0]["why"], "more than one record has the name")
        self.assertEqual(u[0]["matches"], ["ship:exmp_twin_a", "ship:exmp_twin_b"])
        self.assertEqual(len(self.state["ships"]), 1)
        self.assertNotIn("ship:exmp_twin_a", json.dumps(self.state))
        self.assertEqual(self.unresolved("blueprints[1].name")[0]["why"], "more than one record has the name")
        self.assertTrue(all(r["why"].startswith("left out") for r in self.rep["reported"] if r["path"].startswith("blueprints[1].")))

    def test_an_unknown_name_is_reported_and_left_out(self):
        self.assertEqual(self.unresolved("lots[2].ore")[0]["why"], "no record has the name")
        self.assertEqual(len(self.state["lots"]), 3)
        self.assertEqual(self.unresolved("objectives[0].materials[1].ore")[0]["why"], "no record has the name")
        self.assertEqual(len(self.state["objectives"][0]["materials"]), 1)
        # an optional field's unknown name leaves the field out, not the entry
        self.assertEqual(self.unresolved("blueprints[2].from"), [])
        rep = {r["path"]: r["why"] for r in self.rep["reported"]}
        self.assertIn("lots[2].ore", rep)

    def test_resolve_never_takes_the_first_of_two(self):
        n = self.names
        self.assertEqual(n.resolve(["ship"], "Twin")[0], "many")
        self.assertEqual(n.resolve(["ship"], "twin"), ("many", ["ship:exmp_twin_a", "ship:exmp_twin_b"]))
        self.assertEqual(n.resolve(["ore", "resource"], "Dustweed"), ("ok", "resource:dustweed"))
        self.assertEqual(n.resolve(["ship"], "Nothing"), ("none", []))
        self.assertEqual(n.resolve(["faction"], "Anything")[0], "nokind")
        self.assertEqual(n.blueprint("Twin Part")[0], "many")
        self.assertEqual(n.blueprint("Twin Part", "BP_CRAFT_EXMP_RIFLE_01"), ("none", ["BP_CRAFT_EXMP_RIFLE_01"]))

    # values ---------------------------------------------------------------------------------------------
    def test_whens_and_done_take_the_year_rule(self):
        s = self.state
        self.assertEqual(s["lots"][0]["known"]["when"], "2027-01-09 19:23")
        self.assertEqual(s["lots"][1]["known"]["when"], "2026-12-30")          # Dec 30, before an updated of Jan 10
        self.assertEqual(s["objectives"][1]["done"], "2026-12-30")
        self.assertNotIn("when", s["lots"][2]["known"])                         # "sometime" is reported
        self.assertNotIn("what", s["lots"][2]["known"])                         # three words: reported

    def test_year_rule_agrees_with_gameplan_done_day(self):
        for up in ("2026-12-15T10:00:00-08:00", "2027-01-10T10:20:00-08:00", "2027-03-01T00:00:00-08:00", "2028-02-29T09:00:00-08:00"):
            for mon in range(1, 13):
                for d in (1, 15, 28, 29, 31):
                    text = "%s %d" % (M.MONTHS[mon - 1], d)
                    want = gameplan.done_day({"done": text}, up)
                    got = M.iso_when(text, up)
                    self.assertEqual(got, want.isoformat() if want else None, (text, up))
        self.assertEqual(M.year_of(12, 30, "2027-01-10T10:20:00-08:00"), 2026)
        self.assertEqual(M.year_of(1, 10, "2027-01-10T10:20:00-08:00"), 2027)
        self.assertEqual(M.year_of(1, 11, "2027-01-10T10:20:00-08:00"), 2026)

    def test_clock_forms(self):
        self.assertEqual(M.iso_when("Dec 3 7:23 PM", "2026-12-15T10:00:00-08:00"), "2026-12-03 19:23")
        self.assertEqual(M.iso_when("Dec 3, 12:05 AM", "2026-12-15T10:00:00-08:00"), "2026-12-03 00:05")
        self.assertIsNone(M.iso_when("Dec 3 13:05 PM", "2026-12-15T10:00:00-08:00"))
        self.assertEqual(M.clock_range("8:34–10:03 AM"), ("08:34", "10:03"))
        self.assertEqual(M.clock_range("11 AM–2:15 PM"), ("11:00", "14:15"))
        self.assertEqual(M.clock_range("9 PM"), ("21:00", None))
        self.assertIsNone(M.clock_range("11:30–1:15 PM"))                       # a start after its end is not guessed
        self.assertIsNone(M.clock_range("Morning, planning"))

    def test_standing_and_tokens(self):
        st = self.state["standing"][0]
        self.assertEqual((st["value"], st["goal_rank"]), (1200, "Member"))
        o = self.state["objectives"][0]
        self.assertEqual(o["title"], "Rifle at 1,200 standing")
        self.assertEqual(o["slots"][0]["v"], "1,200")
        self.assertEqual(self.state["plan"]["preflight"][1], "At 1,200 now")
        self.assertEqual(sorted(t["path"] for t in self.rep["standing_tokens"]),
                         ["objectives[0].slots[0].v", "objectives[0].title", "plan.preflight[1]"])

    def test_prose_and_notes(self):
        lot = self.state["lots"][0]
        self.assertEqual(lot["note"], "Sold **half** \\{kept\\} {seen: log}")
        rep = {r["path"]: r["why"] for r in self.rep["reported"]}
        self.assertIn("longer than a note", rep["lots[3].note"])
        self.assertIn("history", rep["ships[0].as_of"])
        for k in ("aim", "steps_title", "steps[0].what", "next", "plan"):
            self.assertIn("objectives[0].%s" % k, rep)
        self.assertNotIn("r2", [r["id"] for r in self.state["plan"]["runs"]])  # a run with braces is reported
        self.assertEqual(self.state["plan"]["current_run"], "r1")

    # the journal ----------------------------------------------------------------------------------------
    def test_days_and_ids(self):
        j = self.rep["journal"]
        self.assertEqual(j["id_map"]["j-1230-1"], "j-20261230-1")
        self.assertEqual(j["id_map"]["j-0110-3"], "j-20270110-3")
        self.assertEqual(sorted(self.day("2027-01-10")), ["j-20270110-1", "j-20270110-2", "j-20270110-3"])
        self.assertEqual(sorted(self.day("2026-12-30")), ["j-20261230-1", "j-20261230-2"])

    def test_every_construct(self):
        e = self.day("2027-01-10")["j-20270110-1"]
        self.assertEqual((e["kind"], e["start"], e["end"]), ("session", "08:34", "10:03"))
        self.assertEqual(e["title"], "Mined Ferrite, +1,000 & a \\{brace\\}")
        b = e["body"]
        self.assertEqual(b[0], {"p": "Stick 1, throttle 2. {seen: log} Read the rock {game: records} and {ref: wiki · Jan 9}; "
                                     "the price held {inf}."})                      # <br>, and four mark kinds
        self.assertEqual(b[1], {"p": "**Bold start** {seen: capture} **bold end** and \\[x\\] a\\*b back\\\\slash."})
        self.assertEqual(b[2], {"list": ["First **item**", "Second item"]})
        self.assertEqual(b[3], {"steps": ["Step one", "Step two {you: Jan 10}"]})
        self.assertEqual(b[4], {"table": {"head": ["Ore", "SCU"], "rows": [["Ferrite", "0.42"], ["Glimmer", "?"]]}})
        self.assertEqual(b[5], {"img": "img/shot.png", "alt": "The rock, from the left"})
        self.assertTrue((self.out / "user" / "img" / "shot.png").is_file())
        self.assertEqual(b[6], {"p": "After the picture."})
        d = self.day("2027-01-10")
        self.assertEqual(d["j-20270110-2"]["body"], [{"p": ": no sale {you}; it sits in Far Station."}])   # the fifth kind; <i> dropped
        self.assertEqual(d["j-20270110-2"]["kind"], "decision")
        self.assertEqual(self.rep["journal"]["forms_dropped"], {"italic": 1})

    def test_anchor_links(self):
        e = self.day("2027-01-10")["j-20270110-3"]
        self.assertEqual(e["body"], [{"p": "See [[ore:ferrite|the rifle plan]] and a lost anchor, then "
                                           "[[entry:j-20261230-1|the old entry]]."}])
        self.assertEqual(e["kind"], "plan")
        self.assertNotIn("start", e)
        self.assertEqual(self.rep["journal"]["anchors_without_successor"], [{"entry": "j-20270110-3", "href": "#nowhere"}])
        self.assertEqual(self.rep["journal"]["times_in_words"], [{"entry": "j-20270110-3", "old": "j-0110-3", "words": "Morning, planning",
                                                                  "carried": True}])
        self.assertEqual(e["time_note"], "Morning, planning")             # T878: the time in words is kept

    def test_empty_time_and_runon_headline(self):
        e = self.day("2026-12-30")["j-20261230-1"]
        self.assertEqual((e["kind"], e["title"], e["body"]), ("note", "Two fabricators set up", [{"p": ". One by each door."}]))
        self.assertNotIn("start", e)
        self.assertIn("j-20261230-1", self.rep["journal"]["headline_runs_on"])
        self.assertEqual(self.day("2026-12-30")["j-20261230-2"]["body"], [{"p": "The {seen: recording · log} line."}])

    def test_gallery(self):
        g = self.rep["gallery"]
        self.assertEqual([(x["file"], x["caption"]) for x in g], [("img/shot.png", "Front"), (None, "Gone")])


    # T878: the time in words, the standing's organization and ladder, a blueprint's `from` -----------
    def test_time_words_are_counted_by_rm1_on_both_sides(self):
        page_text, root = M.read_page(FX / "page" / "index.html")
        _days, old = M.migrate_journal(root, page_text, {}, FX / "page", None, {})
        self.assertTrue(old["j-20270110-3"].startswith("Morning, planning "), old["j-20270110-3"])
        self.assertEqual(M.entry_words({"time_note": "Before 9 AM", "title": ["Title"], "body": [{"p": ["Text."]}]}),
                         "Before 9 AM Title Text.")
        self.assertFalse(any("time_note" in e for d in ("2026-12-30", "2027-01-10") for e in self.day(d).values()
                             if "start" in e))                           # a clock gives start and end, no words

    def test_a_time_that_is_no_time_note_stays_reported(self):
        self.assertIsNone(M.time_note_fault("Afternoon, planning"))
        self.assertIsNone(M.time_note_fault("M" * 60))
        self.assertIn("60 characters", M.time_note_fault("M" * 61))
        self.assertIn("markup", M.time_note_fault("<b>noon</b>"))
        self.assertIn("a brace", M.time_note_fault("noon {you}"))

    def test_the_entry_kind_rule(self):
        self.assertEqual(M.entry_kind("Decision: keep it", "Morning, planning", None), "decision")
        self.assertEqual(M.entry_kind("A plan", "Morning, Planning", ("09:00", "10:00")), "plan")
        self.assertEqual(M.entry_kind("A run", "9 - 10 AM", ("09:00", "10:00")), "session")
        self.assertEqual(M.entry_kind("A thing", "9 AM", ("09:00", None)), "note")
        self.assertEqual(M.entry_kind("A thing", "Morning", None), "note")

    def test_a_standing_finds_its_org_and_the_ladder_with_its_rank(self):
        st = self.state["standing"]
        self.assertEqual(len(st), 1)
        self.assertEqual((st[0]["ladder"], st[0]["org"]), ("ladder:guild_standing", "org:example_guild"))
        self.assertEqual(list(st[0])[:2], ["ladder", "org"])
        # the context's other ladder has the rank too, at another standing: the rank's figure decides
        self.assertEqual(self.names.ladder_of("org:example_guild", "member", 400), ("ok", "ladder:other_ladder"))
        self.assertEqual(self.names.ladder_of("org:example_guild", "Member", 300), ("norank", []))
        twin = {u["kinds"][0]: u for u in self.unresolved("standing[1].who")}
        self.assertEqual(twin["ladder"]["matches"], ["ladder:twin_ladder_a", "ladder:twin_ladder_b"])
        self.assertIn("more than one of the organization's ladders", twin["ladder"]["why"])
        self.assertNotIn("org", twin)                                    # its org was found
        alias = {u["kinds"][0]: u["why"] for u in self.unresolved("standing[2].who")}
        self.assertEqual(alias, {"org": "no record has the name",
                                 "ladder": "no single organization has the name, and the name map gives no ladder"})
        lone = {u["kinds"][0]: u["why"] for u in self.unresolved("standing[3].who")}
        self.assertEqual(lone, {"ladder": "none of the organization's ladders has the target's rank at goal_at"})
        rep = {r["path"] for r in self.rep["reported"]}
        self.assertTrue({"standing[1].value", "standing[2].value", "standing[3].value"} <= rep)

    def test_a_blueprints_from_by_giver_and_title(self):
        n = self.names
        self.assertEqual(n.awarded_by("Somebody, Job Two"), ("ok", "contract:exmp_job_02"))
        self.assertEqual(n.awarded_by("somebody, job two"), ("ok", "contract:exmp_job_02"))
        self.assertEqual(n.awarded_by("Somebody, Job Three"), ("many", ["contract:exmp_job_03", "contract:exmp_job_03b"]))
        self.assertEqual(n.awarded_by("Somebody, Job Four"), ("none", []))          # another giver's contract
        self.assertEqual(n.awarded_by("Somebody, Job Five"), ("ok", "contract:broker_job_05"))  # by its giver_link
        self.assertEqual(n.awarded_by("Nobody, Job Two"), ("none", []))
        self.assertEqual(n.awarded_by("Somebody,Job Two"), ("none", []))
        self.assertEqual(n.awarded_by("Example Contract"), ("ok", "contract:exmp_contract_01"))
        self.assertEqual(n.awarded_by("Example Event"), ("ok", "event:example_event"))
        self.assertEqual(n.awarded_by(None), ("none", []))

    def test_an_org_that_awarded_or_was_rejected(self):
        """T881: a `from` or a rejected name that names exactly one organization (and no giver, contract or
        event) links to it; two organizations of the name are reported and the entry left out."""
        s = self.state
        self.assertEqual((s["blueprints"][-1]["bp"], s["blueprints"][-1]["from"]), ("bp:bp_craft_exmp_courier", "org:courier_firm"))
        self.assertEqual(self.unresolved("blueprints[4].from"), [])
        self.assertEqual([x["giver"] for x in s["rejected"]], ["giver:example_giver", "org:courier_firm"])
        self.assertEqual([(u["kinds"], u["why"], u["matches"]) for u in self.unresolved("rejected[2].giver")],
                         [(["giver", "org"], "more than one record has the name", ["org:twin_firm_a", "org:twin_firm_b"])])

    def test_the_org_rule_comes_after_the_others(self):
        n = self.names
        self.assertEqual(n.awarded_by("Courier Firm"), ("ok", "org:courier_firm"))
        self.assertEqual(n.awarded_by("COURIER FIRM"), ("ok", "org:courier_firm"))           # case folded
        self.assertEqual(n.awarded_by("Example Giver"), ("ok", "giver:example_giver"))       # a giver of the name first
        self.assertEqual(n.awarded_by("Somebody, Job Two"), ("ok", "contract:exmp_job_02"))  # the title rule first
        self.assertEqual(n.awarded_by("Twin Firm"), ("many", ["org:twin_firm_a", "org:twin_firm_b"]))
        self.assertEqual(n.awarded_by("Nobody At All"), ("none", []))
        kinds = list(M.REJECTED_KINDS)
        self.assertEqual(n.resolve(kinds, "courier firm"), ("ok", "org:courier_firm"))
        self.assertEqual(n.resolve(kinds, "Example Giver"), ("ok", "giver:example_giver"))
        # with no organization table the other rules' answer stands; with no table at all, none holds the kinds
        self.assertEqual(M.Names({}, {"giver": {"someone": {"giver:someone"}}}).awarded_by("Courier Firm"), ("none", []))
        self.assertEqual(M.Names({}, {}).awarded_by("Courier Firm"), ("nokind", []))
        self.assertEqual(M.Names({}, {"org": {"courier firm": {"org:courier_firm"}}}).awarded_by("Courier Firm"),
                         ("ok", "org:courier_firm"))                                    # an org table alone

    def test_k_tables_as_their_builders_write_them(self):
        n = self.names
        self.assertEqual(n.org_ladders["org:example_guild"], ["ladder:other_ladder", "ladder:guild_standing"])
        self.assertEqual(n.org_ladders["org:lone_org"], [])
        self.assertEqual(n.ladder_ranks["ladder:twin_ladder_b"], [("member", 800)])      # a rank with no name is no match
        self.assertEqual(n.resolve(["giver"], "Example Giver"), ("ok", "giver:example_giver"))
        self.assertEqual(n.resolve(["org"], "TWIN ORG"), ("ok", "org:twin_org"))
        self.assertEqual(self.state["rejected"][0]["giver"], "giver:example_giver")


class WithNames(unittest.TestCase):
    """T878: --names, the user's map from a name as written to a record, used before the exactly-one-match rule."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="t878-"))
        cls.names = names()
        cls.names.load_map(json.loads((FX / "names.json").read_text(encoding="utf-8")))
        cls.lines = []
        cls.code, cls.rep = M.migrate(FX / "state.json", FX / "page" / "index.html", cls.tmp / "out", cls.names,
                                      json.loads((FX / "moves.json").read_text(encoding="utf-8")), None, cls.lines.append)
        cls.state = json.loads((cls.tmp / "out" / "user" / "state.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_the_map_resolves_and_the_store_passes(self):
        self.assertEqual(self.code, 0, self.lines)
        self.assertEqual(self.rep["store_faults"], [])
        self.assertEqual([x["ship"] for x in self.state["ships"]], ["ship:exmp_hauler", "ship:exmp_twin_a"])
        alias = [x for x in self.state["standing"] if x["value"] == 10]
        self.assertEqual([(x["ladder"], x.get("org")) for x in alias], [("ladder:other_ladder", "org:example_guild")])
        self.assertEqual(sorted((u["kind"], u["name"]) for u in self.rep["names_map"]["used"]),
                         [("ladder", "The Guild (its other name)"), ("org", "The Guild (its other name)"),
                          ("org", "Twin Firm"), ("ship", "Twin")])
        self.assertEqual([x["giver"] for x in self.state["rejected"]],                 # T881: the map's org section
                         ["giver:example_giver", "org:courier_firm", "org:twin_firm_b"])
        self.assertEqual(self.rep["names_map"]["unused"], [{"kind": "place", "name": "Nowhere Bay", "addr": "place:far_station"}])

    def test_every_address_is_checked(self):
        n = names()
        with self.assertRaisesRegex(M.MigrateError, "ship:nope: no record"):
            n.load_map({"ship": {"Gone": "ship:nope"}})
        with self.assertRaisesRegex(M.MigrateError, "place:far_station.*no ship"):
            n.load_map({"ship": {"Gone": "place:far_station"}})
        with self.assertRaisesRegex(M.MigrateError, "should be an object"):
            n.load_map({"ship": ["ship:exmp_hauler"]})
        bad = self.tmp / "bad-names.json"
        bad.write_text(json.dumps({"giver": {"Gone": "giver:nobody_at_all"}}), encoding="utf-8")
        out = []
        code = M.main(["--state", str(FX / "state.json"), "--page", str(FX / "page" / "index.html"), "--out", str(self.tmp / "o2"),
                       "--ref", str(FX / "ref"), "--game", str(FX / "game"), "--blueprints", str(FX / "blueprints.json"),
                       "--names", str(bad)], out=out.append)
        self.assertEqual(code, 2)
        self.assertIn("giver:nobody_at_all", out[-1])
        self.assertFalse((self.tmp / "o2").exists())

    def test_the_maps_org_section_comes_first(self):
        """T881: the map's org section is read for a `from` and a rejected name before any other rule."""
        n = names()
        n.load_map({"org": {"Example Giver": "org:giver_named_org"}})
        self.assertEqual(n.awarded_by("Example Giver"), ("ok", "org:giver_named_org"))
        self.assertEqual(n.resolve(list(M.REJECTED_KINDS), "Example Giver"), ("ok", "org:giver_named_org"))
        self.assertEqual(n.awarded_by("example giver"), ("ok", "giver:example_giver"))   # the map takes the name as written

    def test_without_the_map_the_rule_holds(self):
        n = names()
        self.assertEqual(n.resolve(["ship"], "Twin")[0], "many")
        n.load_map({"ship": {"Twin": "ship:exmp_twin_b"}})
        self.assertEqual(n.resolve(["ship"], "Twin"), ("ok", "ship:exmp_twin_b"))
        self.assertEqual(n.resolve(["ship"], "twin")[0], "many")                   # the map takes the name as written


class RM1(unittest.TestCase):
    """R-M1's comparison catches a changed word, a lost entry and a mark's wording."""

    def comp(self, title, body):
        class C:
            days = [{"entries": [{"id": "j-20270110-1", "title": title, "body": body}]}]
        return C

    def test_catches(self):
        old = {"j-20270110-1": M.old_words('<li id="j-0110-1"><time>9 PM</time><div><b class="hl">A title</b><br>One '
                                           '<span class="k inf">worked out</span> two<ul><li>x</li></ul></div></li>')}
        self.assertEqual(old["j-20270110-1"], "A title One worked out two x")
        good = self.comp(["A title"], [{"p": ["One ", ["m", "inf"], " two"]}, {"list": [["x"]]}])
        self.assertEqual(M.rm1(old, good), [])
        for title, body in ((["A title"], [{"p": ["One ", ["m", "inf"], " three"]}, {"list": [["x"]]}]),
                            (["A title"], [{"p": ["One ", ["m", "seen"], " two"]}, {"list": [["x"]]}]),
                            (["A title"], [{"p": ["One ", ["m", "inf", "log"], " two"]}, {"list": [["x"]]}]),
                            (["A title"], [{"p": ["One ", ["m", "inf"], " two"]}])):
            self.assertEqual(len(M.rm1(old, self.comp(title, body))), 1, body)

        class Empty:
            days = []
        self.assertEqual(M.rm1(old, Empty)[0][2], None)                          # a lost entry differs


if __name__ == "__main__":
    unittest.main()
