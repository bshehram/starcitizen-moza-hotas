"""T1076: the guild halls' contract boards in the model: where a family's contracts are taken, what
their guild asks and gives (`scdash/taken.py`), the same on a tier's part (`RefData.family_span`), in the
contract catalog, a picked family's card, the "Picked" items, and a held contract's block on every view.

The word tests use an invented table (test_catalogs' with boards and guilds put in); the real-table tests
use the committed briefs.json. `AcceptedFromALog` replays an invented log in the line shapes of the samples'
real ones, with a board contract's internal name from the committed table. **No board contract has been
accepted in a log we have [seen, 2026-12-19]:** that its lines have this shape in play is not shown here.
"""
import json
import tempfile
import unittest
from pathlib import Path

import scdash_testlib as lib
import test_catalogs as TC
import test_view_rules as VR
import test_views_tracker as TT
from scdash import catalogs, pickgroups, pipeline, taken, views
from scdash import picks as pickslib
from scdash.refdata import RefData

GUILD = "example-mercenaries"
BOARD_MG = {"kind": "career", "guild": GUILD, "reach": "town", "mobiglas": False, "people": ["outlaws"], "size": None,
            "where": "indoors"}
NOTICE = {"kind": "notice", "guild": None, "reach": "region", "mobiglas": False, "people": ["not outlaws"], "size": None,
          "where": None}


def board_doc():
    """test_catalogs' invented table with boards: FAM's Easy contracts in the mobiGlas, its Medium and Hard
    ones at the guild's board; FAM_FOOT wholly at that board; FAM_NONE at a notice board."""
    d = TC.briefs_doc()
    c = d["contracts"]
    d["boards"] = {"system": "Zulu", "body": "Zulu I", "contracts": {"career": 5, "notice": 1},
                   "halls": [{"town": "Town %d" % i, "region": "East", "site": "Site %d" % i, "place": "town-%d" % i} for i in range(3)]}
    d["guilds"] = {GUILD: {"name": "Example Mercenaries", "companies": ["Example Guild"], "from": [0, 650, 1550],
                           "in_mobiglas": 0, "on_board": 5, "opens": [1, 0, 0], "ranks": ["Applicant", "Junior", "Contractor"]}}
    c["Guild_Bounty_Medium_01"].update(board=dict(BOARD_MG), guild={"key": GUILD, "rank": None, "rep": 50})
    c["Guild_Bounty_Hard_01"].update(board=dict(BOARD_MG, reach="planet", where="open"), guild={"key": GUILD, "rank": 2, "rep": 150})
    c["Gang_Eliminate_Agree"].update(board=dict(BOARD_MG, where="mixed"), guild={"key": GUILD, "rank": 1, "rep": 100})
    c["Gang_Eliminate_Differ"].update(board=dict(BOARD_MG, reach="system"), guild={"key": GUILD, "rank": 2, "rep": 100})
    c["Gang_Eliminate_NoList"].update(board=dict(BOARD_MG, where=None, people=["outlaws", "neutral"]), guild={"key": GUILD, "rank": 1, "rep": 100})
    c["Story_Example_01"].update(board=dict(NOTICE))
    ref = TC.Tables(briefs=d)
    try:
        r = ref.ref()
        for key, fam in d["families"].items():      # the builder's part of a family's row, from the same rows
            span = r.family_span(key)
            fam.update(board=span["board"], guild=span["guild"])
    finally:
        ref.cleanup()
    return d


class Words(TC.TablesCase):
    """`taken.py` over the invented table."""

    def setUp(self):
        self.r = self.ref(board_doc())

    def row(self, key):
        return catalogs.contract_row(self.r.family(key), self.r)

    def test_a_family_partly_at_a_board(self):
        r = self.row(TC.FAM)
        self.assertEqual(r["taken"], {
            "text": "Guild hall board, some in the mobiGlas",
            "hall": "2 of 7 at a guild hall on Zulu I (3 on the map, such as Site 0): Example Mercenaries board; 5 in the mobiGlas",
            "job": "job: same town, Zulu I", "where": "indoors on 1, in the open on 1"})
        self.assertEqual(r["taken_at"], ["mobiGlas", "Guild board"])
        self.assertEqual(r["guild"], {"name": "Example Mercenaries", "rank": "none to Contractor (1,550)", "rank_min": 0,
                                      "rep": "+50 to +150 Example Mercenaries"})

    def test_a_family_wholly_at_a_guilds_board(self):
        r = self.row(TC.FAM_FOOT)
        self.assertEqual(r["taken"], {
            "text": "Guild hall: Example Mercenaries board",
            "hall": "Take it at a guild hall on Zulu I (3 on the map, such as Site 0): Example Mercenaries board",
            "job": "job: same town, Zulu", "where": "indoors on 1, partly indoors on 1, ? on 1"})
        self.assertEqual(r["taken_at"], ["Guild board"])
        self.assertEqual((r["guild"]["rank"], r["guild"]["rank_min"], r["guild"]["rep"]),
                         ("Junior (650) to Contractor (1,550)", 1, "+100 Example Mercenaries"))

    def test_a_notice_board_and_the_mobiglas(self):
        n, m = self.row(TC.FAM_NONE), self.row(TC.FAM_GROUP)
        self.assertEqual((n["taken"]["text"], n["taken"]["hall"], n["taken"]["job"], n["taken"]["where"], n["taken_at"], n["guild"]),
                         ("Guild hall: notice board", "Take it at a guild hall on Zulu I (3 on the map, such as Site 0): notice board",
                          "job: same region", None, ["Notice board"], None))
        self.assertEqual((m["taken"], m["taken_at"], m["guild"]), (None, ["mobiGlas"], None))

    def test_a_board_contract_the_mobiglas_lists_too(self):
        d = board_doc()
        d["contracts"]["Story_Example_01"]["board"]["mobiglas"] = True
        d["families"][TC.FAM_NONE]["board"].update(only_board=0)
        r = self.ref(d)
        row = catalogs.contract_row(r.family(TC.FAM_NONE), r)
        self.assertEqual(row["taken"]["text"], "Guild hall notice board, also in the mobiGlas")
        self.assertTrue(row["taken"]["hall"].endswith("notice board; also in the mobiGlas"), row["taken"])
        self.assertEqual(row["taken_at"], ["mobiGlas", "Notice board"])
        self.assertEqual(taken.taken_text(r.brief_row("Story_Example_01"), r), "Guild hall: notice board, also in the mobiGlas")

    def test_an_unknown_where_reads_a_question_mark_on_foot_only(self):
        d = board_doc()
        for i in ("Gang_Eliminate_Agree", "Gang_Eliminate_Differ"):
            d["contracts"][i]["board"]["where"] = None
        r = self.ref(d)
        self.assertEqual(taken.taken_cell(r.family(TC.FAM_FOOT), r)["where"], "indoors or open: ?")
        self.assertIsNone(self.row(TC.FAM_NONE)["taken"]["where"])

    def test_a_tiers_part_is_worked_out_again(self):
        """`family_span(key, up_to)` covers the part's contracts alone: the card of an easy part says the mobiGlas
        (nothing), a medium one its one board contract, whose guild asks for no rank."""
        card = lambda up: catalogs.family_card(self.r, TC.FAM, up)
        self.assertEqual((card("Easy")["taken"], card("Easy")["guild"]), (None, None))
        mid = card("Medium")
        self.assertEqual((mid["taken"]["hall"], mid["taken"]["job"], mid["taken"]["where"]),
                         ("1 of 3 at a guild hall on Zulu I (3 on the map, such as Site 0): Example Mercenaries board; 2 in the mobiGlas",
                          "job: same town", "indoors"))
        self.assertEqual((mid["guild"]["rank"], mid["guild"]["rep"]), (None, "+50 Example Mercenaries"))
        self.assertEqual(card("Hard")["guild"]["rank"], "none to Contractor (1,550)")
        span = self.r.family_span(TC.FAM, "Medium")
        self.assertEqual(span["board"], {"board": 1, "only_board": 1, "of": 3, "kinds": ["career"], "guilds": [GUILD],
                                         "reach": ["town"], "where": ["indoors"]})
        self.assertEqual(span["guild"], {"key": GUILD, "rank": [0, 0], "rep": [50, 50]})

    def test_the_filter_lists_the_words_some_row_has(self):
        doc = TC.contracts_answer(self.r)[0]
        self.assertEqual(doc["filters"]["taken"], ["mobiGlas", "Guild board", "Notice board"])
        old = TC.contracts_answer(self.ref(TC.briefs_doc()))[0]
        self.assertEqual(old["filters"]["taken"], [], "a table that knows no boards: no filter, and no claim")
        self.assertEqual({tuple(r["taken_at"]) for r in old["rows"]}, {()})

    def test_one_contracts_words(self):
        r = self.r
        hard, med, easy = (r.brief_row("Guild_Bounty_%s_01" % t) for t in ("Hard", "Medium", "Easy"))
        self.assertEqual([taken.taken_text(x, r) for x in (hard, easy)], ["Guild hall: Example Mercenaries board", None])
        self.assertEqual([taken.guild_needs(x, r) for x in (hard, med, easy)], ["Example Mercenaries Contractor (1,550)", None, None])
        self.assertEqual([taken.guild_rep(x, r) for x in (hard, easy)], ["+150 with Example Mercenaries", None])
        self.assertEqual(taken.board_site(r.brief_row("Gang_Eliminate_NoList"))["people"], None, "two kinds of people: none named")
        self.assertIsNone(taken.board_site(easy))

    def test_damaged_values_word_nothing_and_never_raise(self):
        for bad in (None, 7, "x", [], {"board": "x"}, {"board": True, "of": -1}, {"board": 1, "of": 1, "kinds": None, "guilds": [3], "reach": "town"}):
            fam = dict(self.r.family(TC.FAM), board=bad, guild=bad)
            with self.subTest(bad=bad):
                taken.at_words(fam, self.r)
                taken.taken_cell(fam, self.r)
                taken.guild_cell(fam, self.r)
                row = {"board": bad, "guild": bad}
                for f in (taken.taken_text, taken.guild_needs, taken.guild_rep):
                    self.assertIsNone(f(row, self.r))
                taken.board_site(row)
        self.assertEqual(taken.guild_cell({"guild": {"key": GUILD, "rank": [9, 9], "rep": None}}, self.r)["rank"],
                         "Example Mercenaries ?", "a rank the table does not name is unknown, never left out")

    def test_the_picked_items_and_the_lengths(self):
        self.assertEqual(taken.CHARS, catalogs.CARD_CHARS)
        st = TT.Play(self.r).st
        ctx = TT.ctx_of(st)
        block = pickslib.block(ctx, {"contracts": {"items": [{"key": TC.FAM, "up_to": "Easy"}, {"key": TC.FAM_FOOT}], "at": None}}, None)
        self.assertEqual([x["taken"] for x in block["contracts"]["items"]], [None, "Guild hall: Example Mercenaries board"])


class RealTable(unittest.TestCase):
    """The committed table (5.0.205.33738)."""

    @classmethod
    def setUpClass(cls):
        cls.ref = RefData(prices=Path(tempfile.gettempdir()) / "scdash-no-such-prices.json")
        cls.doc = catalogs.contracts_doc(cls.ref)
        cls.rows = {r["key"]: r for r in cls.doc["rows"]}

    def test_every_board_family_says_where(self):
        at = {k for k in self.rows if (self.ref.family(k).get("board"))}
        self.assertEqual({k for k, r in self.rows.items() if r["taken"]}, at)
        self.assertEqual(len(at), 39)
        for k in at:
            with self.subTest(k):
                r = self.rows[k]
                self.assertIn("a guild hall on Nyx I (25 on the map, such as Rayari Embleton Hub): ", r["taken"]["hall"])
                self.assertTrue(r["taken"]["job"], "how far the job lies")
                self.assertNotIn("…", json.dumps([r["taken"], r["guild"]], ensure_ascii=False), "no text cut")
        for k, r in self.rows.items():
            self.assertEqual("mobiGlas" in r["taken_at"], not r["taken"] or "mobiGlas" in r["taken"]["text"], k)

    def test_the_rows_the_brief_names(self):
        r = self.rows["hockrow-agency/sabotage/foot/lawful"]
        self.assertEqual(r["taken"], {"text": "Guild hall: Mercenary Guild board",
                                      "hall": "Take it at a guild hall on Nyx I (25 on the map, such as Rayari Embleton Hub): Mercenary Guild board",
                                      "job": "job: same town, same region, Nyx I", "where": "indoors"})
        self.assertEqual(r["guild"]["rank"], "none to Veteran Contractor (3,750)")
        self.assertEqual(r["guild"]["rep"], "+100 to +200 Mercenary Guild")
        self.assertEqual(self.rows["bounty-hunters-guild/ship-bounty/ship/lawful"]["taken"]["text"],
                         "Guild hall board, some in the mobiGlas")
        self.assertEqual(self.rows["-/gather/-/-"]["taken"]["text"], "Guild hall: notice board")


# ------------------------------------------------------------------ accepted, from an invented log

def held_log(internal, generator, title, objective):
    """The sample `built_bounty.log` up to its contract, then one contract accepted in the same line shapes."""
    head = lib.sample_bytes("built_bounty.log").decode("utf-8").replace("\r\n", "\n")
    head = head[:head.index("<2026-11-28T03:07:00.000Z>")]
    m, o = "e0000031-0000-4000-8000-000000000031", "e0000033-0000-4000-8000-000000000033"
    note = ('<2026-11-28T03:07:00.005Z> [Notice] <SHUDEvent_OnNotification> Added notification "%s: " [%d] to queue. New queue size: 1, '
            'MissionId: [' + m + '], ObjectiveId: [%s] [Team_CoreGameplayFeatures][Missions][Comms]\n')
    return (head + "<2026-11-28T03:07:00.000Z> [Notice] <CLocalMissionPhaseMarker::CreateMarker> Creating objective marker: missionId [" + m
            + "], generator name [%s], contract [%s], contractDefinitionId[e0000032-0000-4000-8000-000000000032], objectiveId [%s], "
              "markerEntityId [4470], zoneHostId [900000000007], [Team_MissionFeatures][Missions]\n" % (generator, internal, o)
            + note % ("Contract Accepted:  " + title, 20, "") + note % ("New Objective: " + objective, 21, o)).encode("utf-8")


class AcceptedFromALog(unittest.TestCase):
    """What the views say of a board contract once the log names it: the kind, the giver, the place the
    objective names, indoors or open, and the guild. The log is invented (see the module's docstring)."""

    def models(self, *args):
        with tempfile.TemporaryDirectory(prefix="scdash-taken-") as tmp:
            p = Path(tmp) / "Game.log"
            p.write_bytes(held_log(*args))
            st = pipeline.read_whole(p, VR.NAMES).state
        out = TT.models(st)
        out["contracts"] = TT.tracker(st)
        return out

    def test_on_foot_at_a_guilds_board(self):
        m = self.models("CB_MG_G_Hockrow_Sabotage_Servers_Multi_H_Locked", "HockrowAgency_CareerBoard",
                        "Multi-Location Demolition Run", "Go to Last Landings")
        for v in ("now", "combat"):
            c = m[v]["contract"]
            with self.subTest(v):
                self.assertEqual((c["giver"], c["kind_name"], c["view"], c["setting"], c["unmapped"]),
                                 ("Hockrow Agency", "Mercenary", "combat", "foot", False))
                self.assertEqual(c["brief"]["site"], {"where": "Indoors", "own": "An outlaws' site", "candidates": None})
        self.assertEqual((m["combat"]["brief"]["site"]["where"], m["combat"]["brief"]["site"]["where_tone"],
                          m["combat"]["brief"]["site"]["own_tone"]), ("Indoors", "warn", None))
        row = m["contracts"]["held"][0]
        self.assertEqual(row["where"]["text"], "Last Landings")
        self.assertEqual(row["brief"]["taken"], "Guild hall: Mercenary Guild board")
        self.assertEqual(row["brief"]["needs"].split(" and ")[-1], "Mercenary Guild Veteran Contractor (3,750)")
        self.assertTrue(row["payout"]["rep"].endswith(", +200 with Mercenary Guild"), row["payout"]["rep"])

    def test_on_foot_with_no_word_for_the_site(self):
        m = self.models("CB_MG_L_Eckhart_AttackOnAllFronts_E", "EckhartSecurity_CareerBoard", "End Hostile Takeover", "Go to Rocky Hold")
        self.assertEqual((m["combat"]["brief"]["site"]["where"], m["combat"]["brief"]["site"]["where_tone"]), ("?", "warn"))
        self.assertEqual(m["combat"]["contract"]["giver"], "Eckhart Security")

    def test_in_a_ship(self):
        s = self.models("CB_MG_L_NorthRock_Sabotage_Infrastructures_ShipRetaliation_Single_E", "NorthRock_CareerBoard",
                        "Destroy Outlaw Fuel Tanks", "Destroy the fuel tanks")["combat"]
        self.assertEqual((s["contract"]["giver"], s["contract"]["setting"]), ("Northrock Service Group", "ship"))
        self.assertEqual((s["brief"]["site"]["where"], s["brief"]["site"]["where_tone"]), ("In the open", None))

    def test_mission_and_cargo(self):
        m = self.models("CB_MG_G_Hockrow_Espionage_Download_Multi_H", "HockrowAgency_CareerBoard", "Multi-Location Data Recovery",
                        "Go to Winter Junction")["mission"]["contract"]
        self.assertEqual((m["giver"], m["kind_name"], m["brief"]["site"]["where"]), ("Hockrow Agency", "Investigation", "Indoors"))
        c = self.models("CB_ITG_G_HaulCargo_1to4_SmallBits_Large", "LingFamilyHauling_CareerBoard", "Ling Multi-Point Delivery (Large)",
                        "Go to Big Junction")["cargo"]
        self.assertEqual((c["contract"]["giver"], c["contract"]["kind_name"], c["contract"]["brief"]["site"]),
                         ("Ling Family Hauling", "Delivery", None), "a haul with no word for its site says none")
        self.assertIsNotNone(c["brief"], "the haul's own record")

    def test_a_notice_boards_contract(self):
        m = self.models("NB_L_Local_DownloadSingle", "NoticeBoard_Nyx1", "Lost Files", "Go to Vera Rest")
        row = m["contracts"]["held"][0]
        self.assertEqual((row["brief"]["taken"], row["brief"]["site"]["where"]), ("Guild hall: notice board", "Indoors"))
        self.assertIsNone(row["brief"]["needs"])
        self.assertEqual((row["giver"], row["kind_name"], row["where"]["text"]), ("Notice board", "Investigation", "Vera Rest"))


if __name__ == "__main__":
    unittest.main()
