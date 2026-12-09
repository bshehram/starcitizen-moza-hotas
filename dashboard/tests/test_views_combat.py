"""Stage CB1, part M (dashboard/UPDATES.md phase 3, §7.1, §7.2; rulings U85 to U91): Combat's seven new
keys, `brief`, `after`, `after_more`, `after_est_from`, `tally.recent`, `ship.fit` and `law.crime`, and
the table of tones `views.COMBAT_WARN`.

Every table is invented in a temporary folder (`test_catalogs.Tables`) or is the tracked `reference/`
folder with a price path in an empty temporary folder: nothing git-ignored is read (ruling U95). Every
title, id, name and figure is invented. Each class names the requirement it holds.
"""
import copy
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_catalogs as TC
import test_view_rules as VR
import test_views_tracker as TVT
from scdash import catalogs, views
from scdash import picks as pickslib
from scdash.refdata import RefData
from scdash.state import CRIPPLED, DESTROYED

B, H = VR.B, VR.H
FAM, FAM_GROUP, FAM_FOOT, FAM_MIXED = TC.FAM, TC.FAM_GROUP, TC.FAM_FOOT, TC.FAM_MIXED
FAM_ZULU = "zulu-co/defend/ship/-"            # a fourth combat family, the tests' own
NEW = ("brief", "after", "after_more", "after_est_from")
OLD = ("view", "on_foot", "downed", "where", "ship", "tally", "contract", "law", "ship_left", "health", "controls",
       "telemetry")
ENC = {"groups": [{"name": "Target", "ships": [1, 1], "faction": ["Criminal"], "class": ["VeryEasy", "Easy"],
                   "skill": [40, 60]},
                  {"name": None, "ships": [2, 4], "faction": None, "class": None, "skill": None}],
       "groups_more": 0, "classes": [["EXMP_Test_Code"], None], "classes_src": "tags, unverified",
       "people": {"groups": 2, "most": 18, "at_once": 12, "factions": ["Example_Gang"]}}
LAW = {"_meta": {"build": "x"},
       "infractions": {"Homicide": {"name": "Homicide", "felony": True, "fine_x": 2, "lifetime": 168},
                       "Trespassing": {"name": "Trespassing", "felony": False, "fine_x": 1, "lifetime": 168},
                       "Battery": {"name": "Battery", "felony": None, "fine_x": 1, "lifetime": 168}},
       "jurisdictions": {"Example": ["Homicide", "Trespassing", "Battery"]}}
M80_LIKE = {"guns": [{"size": 5, "n": 2}, {"size": 4, "n": 2}], "racks": [{"size": 4, "n": 4}],
            "shields": [{"size": 2, "n": 2}], "turrets": {"guns": [], "racks": [], "unlisted": 0}}


def doc():
    """test_catalogs' invented brief table, with a ship contract that has every kind of line, and a
    fourth combat family."""
    d = TC.briefs_doc()
    d["encounters"]["enc2"] = copy.deepcopy(ENC)
    d["contracts"]["Guild_Bounty_Easy_01"].update(waves=3, escape=600, partial_pay=[[76, 99, 0.76]], encounter="enc2")
    d["contracts"]["Zulu_Defend_01"] = TC._row(FAM_ZULU, "Super", mental=3, risk=3)
    d["families"][FAM_ZULU] = TC._family("Zulu Co", "defend", "ship", None, None, {"Super": 1}, contracts=1,
                                         rank=None, rep=None)
    return d


def tables(test, briefs=None, pay=None, law=None):
    t = TC.Tables(briefs=doc() if briefs is None else briefs, pay=pay, law=LAW if law is None else law)
    test.addCleanup(t.cleanup)
    return t.ref()


def held(ref, internal="Guild_Bounty_Easy_01", setting="ship"):
    return TVT.Play(ref).accept(B, VR.BOUNTY).set(B, internal=internal, view="combat", setting=setting)


def aboard(p, cls="EXMP_Fighter", name="Example Fighter"):
    p.st.ship = {"name": name, "vehicle_id": None, "class": cls, "aboard": True, "seated": None, "t": p.t,
                 "own": True}
    return p


def ctx_of(st, picks=None, on_foot=None):
    ctx = TVT.ctx_of(st)
    if picks is not None:
        ctx.picks = pickslib.block(ctx, {"contracts": {"items": picks}}, None)
    if on_foot is not None:
        ctx.f.on_foot = on_foot
    return ctx


def combat(st, picks=None, on_foot=None):
    return views.combat_view(ctx_of(st, picks, on_foot))


def kinds(m):
    return [x["kind"] for x in m["brief"]["expect"]]


# ---------------------------------------------------------------------------- UP-R35, U85, U86

class BriefInAShipTest(unittest.TestCase):
    """UP-R35: `brief` with every kind of line in U86's order; the caption; no tone on an expect line."""

    def test_every_kind_of_line_in_order(self):
        m = combat(held(tables(self)).st, on_foot=False)
        br = m["brief"]
        self.assertEqual(br["caption"], "From the game's records")
        self.assertEqual(br["expect"], [
            {"kind": "waves", "name": None, "text": "3 waves", "tone": None},
            {"kind": "escape", "name": None, "text": "The target can escape", "tone": None},
            {"kind": "group", "name": "Target", "text": "1 ship, Criminal, Very easy to Easy, pilot 40 to 60",
             "tone": None},
            {"kind": "group", "name": None, "text": "2 to 4 ships", "tone": None},
            {"kind": "people", "name": None, "text": "Up to 18 people, 12 at once: Example Gang", "tone": None},
            {"kind": "partial", "name": None, "text": "Partial pay for partial work", "tone": None}])
        self.assertEqual((br["expect_more"], br["group"], br["site"], br["harm"]), (0, None, None, []))
        self.assertEqual(br["marks"], None)
        self.assertFalse(m["on_foot"])

    def test_one_wave_and_null_without_a_brief_row_or_a_contract(self):
        d = doc()
        d["contracts"]["Guild_Bounty_Easy_01"]["waves"] = 1
        self.assertEqual(combat(held(tables(self, d)).st)["brief"]["expect"][0]["text"], "1 wave")
        ref = tables(self)
        self.assertIsNone(combat(held(ref, internal="Not_In_The_Table").st)["brief"])
        self.assertIsNone(combat(TVT.Play(ref).st)["brief"])

    def test_no_you_and_no_met_in_any_text(self):
        ref = tables(self, pay=TC.PAY)
        models = [combat(aboard(held(ref)).st, on_foot=False), combat(held(ref, "Gang_Eliminate_Agree", "foot").st),
                  combat(TVT.Play(ref).st, picks=[{"key": FAM}, {"key": FAM_FOOT}], on_foot=False)]
        for m in models:
            for t in TVT.texts(m):
                self.assertNotRegex(t.lower(), r"\b(you|your|yours|met)\b")
                self.assertLessEqual(len(t), views.MAX_LINE)


class BriefTableMissingTest(unittest.TestCase):
    """UP-R35: with the brief table missing `brief` is null, `after` empty, `after_est_from` null, and
    every key the model had before the stage is what the functions it was made from give."""

    def test_missing_table(self):
        ref = tables(self, briefs=False)
        for p, picks in ((held(ref), None), (TVT.Play(ref), [{"key": FAM}])):
            p = aboard(p)
            ctx = ctx_of(p.st, picks, on_foot=False)
            m = views.combat_view(ctx)
            self.assertEqual((m["brief"], m["after"], m["after_more"], m["after_est_from"]), (None, [], 0, None))
            self.assertEqual(set(m), set(OLD) | set(NEW))
            c = views.own_contract(ctx, "combat")
            self.assertEqual(m["contract"], views.contract_block(ctx, c) if c else None)
            law = dict(m["law"])
            self.assertIsNone(law.pop("crime"))
            self.assertEqual(law, views.law_block(ctx))
            tally = dict(m["tally"])
            self.assertEqual(tally.pop("recent"), [])
            self.assertEqual(tally, dict(p.st.tally, kills_verified=False))
            ship = dict(m["ship"])
            self.assertIsNone(ship.pop("fit"))
            self.assertEqual(ship, {"name": "Example Fighter", "note": None})


class NotSoloableTest(unittest.TestCase):
    """U85, U87: `brief.group` is the block's word on a foot and on a ship contract alike, toned on foot
    only (CB1 fix 2: the user's choice of Dec 8 reversed the lead's ruling, which toned it in a ship too)."""

    def test_group(self):
        for internal, setting in (("Guild_Bounty_Easy_01", "ship"), ("Gang_Eliminate_Agree", "foot")):
            with self.subTest(setting=setting):
                d = doc()
                d["contracts"][internal]["risk"] = 7
                m = combat(held(tables(self, d), internal, setting).st)
                self.assertEqual(m["brief"]["group"], {"text": "Not soloable", "tone": "warn" if setting == "foot" else None})
                self.assertEqual(m["brief"]["group"]["text"], m["contract"]["brief"]["group"])
                d["contracts"][internal]["risk"] = 6
                self.assertIsNone(combat(held(tables(self, d), internal, setting).st)["brief"]["group"])


# ---------------------------------------------------------------------------- U86

class ExpectTest(unittest.TestCase):
    def brief(self, enc=None, **row):
        d = doc()
        d["contracts"]["Guild_Bounty_Easy_01"].update(row)
        if enc is not None:
            d["encounters"]["enc2"] = enc
        return combat(held(tables(self, d)).st)["brief"]

    def test_six_groups_and_groups_more(self):
        g = {"name": "Wave1", "ships": [1, 2], "faction": None, "class": ["Hard"], "skill": None}
        br = self.brief({"groups": [dict(g) for _ in range(6)], "groups_more": 2}, waves=None, escape=None,
                        partial_pay=None)
        self.assertEqual(kinds({"brief": br}), ["group"] * 6)
        self.assertEqual(br["expect_more"], 2)
        self.assertEqual(br["expect"][0], {"kind": "group", "name": "Wave1", "text": "1 to 2 ships, Hard", "tone": None})

    def test_ten_lines_at_most(self):
        enc = dict(copy.deepcopy(ENC), groups=[{"name": "G", "ships": [1, 1]} for _ in range(6)])
        br = self.brief(enc)
        self.assertEqual(len(br["expect"]), views.MAX_EXPECT)
        self.assertEqual(kinds({"brief": br}), ["waves", "escape"] + ["group"] * 6 + ["people", "partial"])
        # a seventh group (no table of this build keeps one) is counted, never dropped unsaid
        enc["groups"].append({"name": "G", "ships": [1, 1]})
        br = self.brief(enc)
        self.assertEqual((len(br["expect"]), br["expect"][-1]["kind"], br["expect_more"]), (10, "partial", 1))

    def test_group_words(self):
        groups = [{"name": "Named Alone", "ships": None, "faction": None, "class": None, "skill": None},
                  {"name": "Hijacked890J", "ships": [1, 1], "faction": ["Zed", "Alpha", "UEE_Navy", "PrivateSecurity",
                                                                          "Mike"], "class": ["Super"], "skill": [80, 80]},
                  {"name": "First Wave ", "ships": [3, 3], "faction": None, "class": ["Medium", "EndGame"],
                   "skill": None}]
        br = self.brief({"groups": groups, "groups_more": 0, "classes": [["EXMP_Test_Code"], None, None]},
                        waves=None, escape=None, partial_pay=None)
        self.assertEqual([(x["name"], x["text"]) for x in br["expect"]],
                         [("Hijacked890J", "1 ship, Alpha, Mike, Private Security, +2 more, Super, pilot 80"),
                          ("First Wave", "3 ships, Medium to End Game")])

    def test_the_people_line_in_its_forms(self):
        cases = (({"most": 18, "at_once": 12, "factions": ["Example_Gang"]}, "Up to 18 people, 12 at once: Example Gang"),
                 ({"most": 18, "at_once": 18, "factions": ["Example_Gang"]}, "Up to 18 people: Example Gang"),
                 ({"most": None, "at_once": 12, "factions": ["Example_Gang"]}, "? people, 12 at once: Example Gang"),
                 ({"most": None, "at_once": None, "factions": ["Example_Gang"]}, "? people: Example Gang"),
                 ({"most": 18, "at_once": None, "factions": None}, "Up to 18 people"),
                 # the lead's ruling (Dec 8): one person reads "person"; the real table has most 1 on 4 encounters
                 ({"most": 1, "at_once": 1, "factions": ["Example_Gang"]}, "Up to 1 person: Example Gang"))
        for people, want in cases:
            with self.subTest(want=want):
                br = self.brief({"people": dict(people, groups=1)}, waves=None, escape=None, partial_pay=None)
                self.assertEqual(br["expect"], [{"kind": "people", "name": None, "text": want, "tone": None}])

    def test_faction_names_are_the_game_s_and_a_group_s_name_its_own(self):
        """T481's K1 (CB1 fix 2): a faction reads by `catalogs.faction_words` (the game's own name where it
        has one), on a group line and the people line; a group's own name keeps tag words (U86)."""
        enc = {"groups": [{"name": "XenoThreat", "ships": [2, 2], "faction": ["XenoThreat", "HeadHunters"],
                           "class": None, "skill": None}],
               "groups_more": 0, "people": {"groups": 1, "most": 4, "at_once": None, "factions": ["Ninetails", "NewGang_Alpha"]}}
        br = self.brief(enc, waves=None, escape=None, partial_pay=None)
        self.assertEqual([(x["name"], x["text"]) for x in br["expect"]],
                         [("Xeno Threat", "2 ships, Headhunters, XenoThreat"), (None, "Up to 4 people: New Gang Alpha, Nine Tails")])

    def test_no_wave_line_for_zero_waves(self):
        """Review T469 F4: a record of 0 waves gives no line ("0 waves" says nothing)."""
        self.assertEqual(kinds({"brief": self.brief(waves=0)})[0], "escape")
        self.assertEqual(self.brief(waves=1)["expect"][0]["text"], "1 wave")

    def test_a_group_of_no_ships_gives_no_line(self):
        """The lead's ruling, CB1 fix 1 (review suggestion): a group whose ships are [0, 0] gives no line
        and is not counted; [0, 2] is a span and stands."""
        groups = [{"name": "Empty", "ships": [0, 0], "faction": ["Criminal"], "class": ["Hard"], "skill": [40, 40]},
                  {"name": "Kept", "ships": [0, 2], "faction": None, "class": None, "skill": None}]
        br = self.brief({"groups": groups, "groups_more": 0}, waves=None, escape=None, partial_pay=None)
        self.assertEqual([(x["name"], x["text"]) for x in br["expect"]], [("Kept", "0 to 2 ships")])
        self.assertEqual(br["expect_more"], 0)

    def test_no_class_code_in_any_text(self):
        m = combat(held(tables(self)).st)
        self.assertFalse([t for t in TVT.texts(m) if "EXMP_Test_Code" in t])

    def test_the_real_table(self):
        ref = real_ref(self)
        codes = re.compile(r"\b[A-Z]{3,5}_[A-Za-z0-9_]+\b")
        n = 0
        for internal in all_contracts(ref):
            b = ref.brief(internal)
            row = (b or {}).get("contract") or {}
            lines, more = views._expect(row)
            n += bool(lines)
            self.assertLessEqual(len(lines), views.MAX_EXPECT)
            order = ["waves", "escape", "group", "people", "partial"]
            self.assertEqual([x["kind"] for x in lines], sorted((x["kind"] for x in lines), key=order.index))
            for x in lines:
                self.assertLessEqual(len(x["text"]), views.MAX_LINE)
                self.assertIsNone(codes.search(x["text"]), x["text"])
            self.assertGreaterEqual(more, 0)
        self.assertGreater(n, 300)


def all_contracts(ref):
    for key in ref.family_keys():
        yield from ref.family_contracts(key)


def real_ref(test):
    tmp = tempfile.TemporaryDirectory(prefix="scdash-cb1-")
    test.addCleanup(tmp.cleanup)
    return RefData(folder=lib.DASHBOARD / "reference", prices=Path(tmp.name) / "prices.json", fleet=lib.TEST_FLEET)


# ---------------------------------------------------------------------------- UP-R36, U88

class SiteOnFootTest(unittest.TestCase):
    """UP-R36: `brief.site`'s words are the block's in every case of TR1's table; the tones by fact."""

    def model(self, d, internal="Gang_Eliminate_Agree", text=None):
        p = held(tables(self, d), internal, "foot")
        if text:
            p.obj(B, text, "o1", TVT.WORK)
        return combat(p.st)

    def test_the_five_own_lines_and_their_tones(self):
        cases = (("no people", (None, None), None), ("not hostile", (True, True), "warn"),
                 ("hostile", (False, False), None), ("if any", (None, False), None), ("unknown", (True, False), None))
        for name, (a, c), tone in cases:
            with self.subTest(name):
                d = doc()
                for site, nh in (("Example_Outpost_001", a), ("Example_Cave_002", c)):
                    d["sites"][site]["own"] = None if nh is None else {"groups": 1, "not_hostile": nh}
                m = self.model(d)
                site = m["brief"]["site"]
                self.assertEqual({k: site[k] for k in ("where", "own", "candidates")}, m["contract"]["brief"]["site"])
                self.assertEqual((site["where_tone"], site["own_tone"]), ("warn", tone))

    def test_where_differs_and_one_site(self):
        m = self.model(doc(), "Gang_Eliminate_Differ")
        self.assertEqual((m["brief"]["site"]["where"], m["brief"]["site"]["where_tone"]), ("?", "warn"))
        m = self.model(doc(), "Gang_Eliminate_Differ", "Go to Example Field")
        site = m["brief"]["site"]
        self.assertEqual({k: site[k] for k in ("where", "own", "candidates")}, m["contract"]["brief"]["site"])
        self.assertEqual((site["where"], site["where_tone"], site["own_tone"], site["candidates"]),
                         ("In the open", None, "warn", "1 site"))
        m = self.model(doc(), text="Go to Nowhere Known")                  # no candidate fits: every site it lists
        self.assertEqual(m["brief"]["site"]["candidates"], m["contract"]["brief"]["site"]["candidates"])

    def test_the_own_line_s_question_mark_is_not_toned(self):
        """CB1 fix 1 (review suggestion): `own_tone` needs both facts of the lookup true; an answer with
        `own_not_hostile` true and `own_people` not true words "?" and is not toned (no table makes one
        today, so the lookup is stood in for)."""
        for people, want in ((True, ("The site's own people are not hostile by default", "warn")),
                             (None, ("?", None)), (False, ("?", None))):
            answer = {"where": "indoors", "own_people": people, "own_not_hostile": True, "candidates": 2}
            with self.subTest(people=people):
                with mock.patch.object(views, "_site_lookup", return_value=answer):
                    m = self.model(doc())
                site = m["brief"]["site"]
                self.assertEqual((site["own"], site["own_tone"], site["where_tone"]), want + ("warn",))
                self.assertEqual(site["own"], m["contract"]["brief"]["site"]["own"])

    def test_an_unknown_site_is_toned_on_foot(self):
        """CB1 fix 2, the user's choice of Dec 8 ("make site '?' louder", the lead's reading): on a foot
        contract the site line reading "?" is toned "warn", from the lookup's `where` (neither indoors nor
        open), never from the word; the own line's "?" beside it stays untoned; `site.where_unknown` taken
        out of `COMBAT_WARN` tones it nowhere, and a ship contract's lookup is never toned."""
        answer = {"where": None, "own_people": None, "own_not_hostile": True, "candidates": 2}
        with mock.patch.object(views, "_site_lookup", return_value=answer):
            site = self.model(doc())["brief"]["site"]
            self.assertEqual((site["where"], site["where_tone"], site["own"], site["own_tone"]), ("?", "warn", "?", None))
            with mock.patch.dict(views.COMBAT_WARN, {k: v for k, v in views.COMBAT_WARN.items()
                                                     if k != "site.where_unknown"}, clear=True):
                self.assertIsNone(self.model(doc())["brief"]["site"]["where_tone"])
            self.assertIsNone(views._combat_site(ctx_of(held(tables(self), "Gang_Eliminate_Differ", "ship").st),
                                                 {"setting": "ship", "objectives": []})["where_tone"])
        for where, want in (("open", ("In the open", None)), ("indoors", ("Indoors", "warn"))):
            with self.subTest(where=where), mock.patch.object(views, "_site_lookup", return_value=dict(answer, where=where)):
                site = self.model(doc())["brief"]["site"]
                self.assertEqual((site["where"], site["where_tone"]), want)

    def test_null_sources(self):
        m = self.model(doc(), "Gang_Eliminate_NoList")
        br = m["brief"]
        for key in ("site", "marks", "harm"):
            self.assertIn(key, br)
        self.assertEqual((br["site"], br["marks"], br["harm"]), (None, None, []))
        self.assertIsNone(m["contract"]["brief"]["site"])


# ---------------------------------------------------------------------------- U87, U88

MARKS = (({"from_start": True, "at_percent_left": None}, "Targets are marked from the start", None),
         ({"from_start": True, "at_percent_left": 34}, "Targets are marked from the start; enemies when 34% are left",
          None),
         ({"from_start": False, "at_percent_left": None}, "Targets are not marked from the start", "warn"),
         ({"from_start": False, "at_percent_left": 34}, "Enemies are marked when 34% are left", "warn"),
         ({"from_start": None, "at_percent_left": 34}, "Enemies are marked when 34% are left", "warn"),
         ({"from_start": None, "at_percent_left": None}, None, None))


class MarksAndHarmTest(unittest.TestCase):
    """U88's marks table and the do-not-harm lines, on foot (toned) and in a ship (untoned)."""

    def brief(self, setting, **row):
        internal = "Gang_Eliminate_Agree" if setting == "foot" else "Guild_Bounty_Easy_01"
        d = doc()
        d["contracts"][internal].update(row)
        return combat(held(tables(self, d), internal, setting).st)["brief"]

    def test_the_marks_table(self):
        for marks, text, tone in MARKS:
            for setting in ("foot", "ship"):
                with self.subTest(marks=marks, setting=setting):
                    got = self.brief(setting, marks=marks)["marks"]
                    want = None if text is None else {"text": text, "tone": tone if setting == "foot" else None}
                    self.assertEqual(got, want)

    def test_harm(self):
        allies, civilians = "Allies at the site: do not harm", "Civilians at the site: do not harm"
        for flags, texts in (({"allies": True, "civilians": True}, [allies, civilians]),
                             ({"allies": True, "civilians": False}, [allies]),
                             ({"allies": None, "civilians": None}, []), (None, [])):
            for setting in ("foot", "ship"):
                with self.subTest(flags=flags, setting=setting):
                    tone = "warn" if setting == "foot" else None
                    self.assertEqual(self.brief(setting, do_not_harm=flags)["harm"],
                                     [{"text": t, "tone": tone} for t in texts])


class ToneTest(unittest.TestCase):
    """U87: a tone follows a fact and the contract's setting, and `COMBAT_WARN` alone decides it."""

    def test_changing_only_the_fact_changes_only_its_line(self):
        def model(where):
            d = doc()
            for site in ("Example_Outpost_001", "Example_Cave_002"):
                d["sites"][site]["where"] = where
            return combat(held(tables(self, d), "Gang_Eliminate_Agree", "foot").st)
        a, b = model("indoors"), model("open")
        self.assertEqual((a["brief"]["site"]["where"], a["brief"]["site"]["where_tone"]), ("Indoors", "warn"))
        self.assertEqual((b["brief"]["site"]["where"], b["brief"]["site"]["where_tone"]), ("In the open", None))
        for m in (a, b):
            m["brief"].pop("site")
            m["contract"]["brief"].pop("site")
        self.assertEqual(list(TVT.texts(a)), list(TVT.texts(b)))

    def foot_and_ship(self):
        out = []
        for internal, setting in (("Gang_Eliminate_Agree", "foot"), ("Guild_Bounty_Easy_01", "ship")):
            d = doc()
            d["contracts"][internal].update(marks={"from_start": False, "at_percent_left": None}, risk=7,
                                            do_not_harm={"allies": True, "civilians": False})
            out.append(combat(held(tables(self, d), internal, setting).st)["brief"])
        return out

    def test_the_same_record_on_a_foot_and_a_ship_contract(self):
        foot, ship = self.foot_and_ship()
        for key in ("marks", "harm"):
            self.assertEqual(TVT.texts(foot[key]).__next__(), TVT.texts(ship[key]).__next__())
        self.assertEqual((foot["marks"]["tone"], foot["harm"][0]["tone"], foot["group"]["tone"]), ("warn", "warn", "warn"))
        self.assertEqual((ship["marks"]["tone"], ship["harm"][0]["tone"], ship["group"]["tone"]), (None, None, None))

    def test_a_key_taken_out_is_toned_nowhere(self):
        for key, where in (("marks", lambda br: br["marks"]["tone"]), ("harm", lambda br: br["harm"][0]["tone"]),
                           ("group", lambda br: br["group"]["tone"])):
            with self.subTest(key=key):
                table = {k: v for k, v in views.COMBAT_WARN.items() if k != key}
                with mock.patch.dict(views.COMBAT_WARN, table, clear=True):
                    foot, ship = self.foot_and_ship()
                self.assertEqual((where(foot), where(ship)), (None, None))
                others = [f for k, f in (("marks", lambda br: br["marks"]["tone"]),
                                         ("harm", lambda br: br["harm"][0]["tone"])) if k != key]
                for f in others:
                    self.assertEqual(f(foot), "warn")

    def test_card_chars_is_max_line(self):                                         # (guard)
        self.assertEqual(catalogs.CARD_CHARS, views.MAX_LINE)

    def test_the_table_as_ruled(self):
        self.assertEqual(views.COMBAT_WARN, {"site.where": ("foot",), "site.where_unknown": ("foot",),
                                             "site.own": ("foot",), "marks": ("foot",), "harm": ("foot",),
                                             "group": ("foot",), "card.site": ("foot",), "card.site_own": ("foot",),
                                             "card.harm": ("foot",), "card.group": ("foot",)})
        self.assertEqual(views.CARD_INDOORS_WARN, ("all", "some"))
        # stage MIX: "Partly indoors" toned nowhere (the user's choice of CB-D's design, Dec 8)
        self.assertEqual((views.WHERE_WARN, views.CARD_PARTLY_WARN), (("indoors",), ()))


# ---------------------------------------------------------------------------- UP-R35, U89

class AfterTest(unittest.TestCase):
    """`after`: the picked combat families' cards while no contract shows, in U89's order."""

    def setUp(self):
        self.ref = tables(self)

    def test_empty_while_a_contract_shows(self):
        m = combat(held(self.ref).st, picks=[{"key": FAM}, {"key": FAM_FOOT}])
        self.assertEqual((m["after"], m["after_more"], m["after_est_from"]), ([], 0, None))

    def test_four_combat_families_give_three_cards_and_one_more_a_cargo_family_none(self):
        picks = [{"key": k} for k in (FAM_MIXED, FAM, FAM_GROUP, FAM_ZULU, FAM_FOOT)]
        m = combat(TVT.Play(self.ref).st, picks=picks, on_foot=False)
        self.assertEqual([c["key"] for c in m["after"]], [FAM, FAM_GROUP, FAM_ZULU])
        self.assertEqual(m["after_more"], 1)
        self.assertIsNone(m["brief"])

    def test_the_view_s_setting_first(self):
        picks = [{"key": FAM}, {"key": FAM_FOOT}]
        foot = combat(TVT.Play(self.ref).st, picks=picks, on_foot=True)
        ship = combat(TVT.Play(self.ref).st, picks=picks, on_foot=False)
        self.assertEqual([c["key"] for c in foot["after"]], [FAM_FOOT, FAM])
        self.assertEqual([c["key"] for c in ship["after"]], [FAM, FAM_FOOT])

    def test_a_pick_with_up_to_gives_the_part(self):
        whole = combat(TVT.Play(self.ref).st, picks=[{"key": FAM}], on_foot=False)["after"][0]
        part = combat(TVT.Play(self.ref).st, picks=[{"key": FAM, "up_to": "Easy"}], on_foot=False)["after"][0]
        self.assertEqual((whole["up_to"], part["up_to"]), (None, "up to Easy"))
        self.assertNotEqual(whole["contracts"], part["contracts"])
        self.assertEqual(part["contracts"], catalogs.family_card(self.ref, FAM, "Easy")["contracts"])
        self.assertEqual({k: v for k, v in part.items() if not k.endswith("_tone") and k != "up_to"},
                         catalogs.family_card(self.ref, FAM, "Easy"))

    def test_a_card_that_is_none_is_passed_over(self):
        real = catalogs.family_card
        with mock.patch.object(catalogs, "family_card", lambda ref, key, up_to=None: None if key == FAM else
                               real(ref, key, up_to)):
            m = combat(TVT.Play(self.ref).st, picks=[{"key": k} for k in (FAM, FAM_GROUP)], on_foot=False)
        self.assertEqual(([c["key"] for c in m["after"]], m["after_more"]), ([FAM_GROUP], 0))


def card(group="none", indoors="none", own="none", harm=None, site=True, mixed="none"):
    c = {"key": "x", "group": group, "harm": harm, "pay_from": None,
         "site": {"sites": "3", "indoors": indoors, "mixed": mixed, "open": "?", "own_not_hostile": own, "no_list": None,
                  "text": "x", "own_text": None} if site else None}
    return c


class CardToneTest(unittest.TestCase):
    """U87, U89: a card's four tones, from its own facts and its family's record setting."""

    def tones(self, setting, **kw):
        ctx = ctx_of(TVT.Play(tables(self)).st)
        with mock.patch.object(catalogs, "family_card", lambda ref, key, up_to=None: card(**kw)):
            c = views._card(ctx, {"key": "x", "up_to": None, "up_to_word": None}, setting)
        return c["group_tone"], c["site_tone"], c["site_own_tone"], c["harm_tone"]

    def test_site_and_own_and_harm(self):
        for flag, tone in (("all", "warn"), ("some", "warn"), ("none", None), ("?", None)):
            with self.subTest(flag=flag):
                self.assertEqual(self.tones("foot", indoors=flag)[1], tone)
                self.assertEqual(self.tones("foot", own=flag)[2], tone)
                self.assertEqual(self.tones("ship", indoors=flag, own=flag, harm="Allies: do not harm"), (None,) * 4)
        self.assertEqual(self.tones("foot", harm="Allies: do not harm")[3], "warn")
        self.assertEqual(self.tones("foot", harm=None), (None,) * 4, "review T469 F4: no harm, no tone")
        self.assertEqual(self.tones("foot", indoors="all", own="all", site=False)[1:3], (None, None))

    def test_mx_r6_partly_indoors_is_not_toned_on_a_card(self):
        """Stage MIX, the user's choice of CB-D's design (Dec 8): a card's `site.mixed` tones nothing
        (CARD_PARTLY_WARN empty), while its `indoors` still does; CARD_PARTLY_WARN patched to ("all",
        "some") tones a foot family partly indoors at all or some of its sites and changes no other tone;
        a ship family is never toned; "card.site" taken out of COMBAT_WARN tones neither."""
        for mixed in ("all", "some", "none", "?"):
            for indoors in ("none", "?"):
                with self.subTest(mixed=mixed, indoors=indoors):
                    self.assertIsNone(self.tones("foot", indoors=indoors, mixed=mixed)[1])
            with self.subTest(mixed=mixed, indoors="some"):
                self.assertEqual(self.tones("foot", indoors="some", mixed=mixed)[1], "warn")
        full = dict(group="some", own="some", harm="Allies: do not harm")
        with mock.patch.object(views, "CARD_PARTLY_WARN", ("all", "some")):
            for mixed, tone in (("all", "warn"), ("some", "warn"), ("none", None), ("?", None)):
                with self.subTest(patched=mixed):
                    self.assertEqual(self.tones("foot", indoors="none", mixed=mixed)[1], tone)
                    self.assertEqual(self.tones("ship", indoors="none", mixed=mixed, **full), (None,) * 4)
            self.assertEqual(self.tones("foot", indoors="some", mixed="none")[1], "warn")
            patched = self.tones("foot", indoors="none", mixed="all", **full)
            with mock.patch.dict(views.COMBAT_WARN, {k: v for k, v in views.COMBAT_WARN.items() if k != "card.site"},
                                 clear=True):
                self.assertEqual([self.tones("foot", indoors=i, mixed=m)[1] for i, m in (("some", "none"), ("none", "all"))],
                                 [None, None])
        self.assertEqual(self.tones("foot", indoors="none", mixed="all", **full), patched[:1] + (None,) + patched[2:],
                         "the patch changes the site tone alone")

    def test_group_on_a_foot_family_only(self):
        """CB1 fix 2, the user's choice of Dec 8: a family's "not soloable" is toned on foot only."""
        for flag, tone in (("all", "warn"), ("some", "warn"), ("none", None), ("?", None)):
            for setting in ("foot", "ship", None):
                with self.subTest(flag=flag, setting=setting):
                    self.assertEqual(self.tones(setting, group=flag)[0], tone if setting == "foot" else None)

    def test_the_real_cards_of_a_foot_family(self):
        m = combat(TVT.Play(tables(self)).st, picks=[{"key": FAM_FOOT}], on_foot=True)
        c = m["after"][0]
        self.assertEqual(c["site"]["indoors"], "some")              # 2 of 3 listed sites in TC's table
        self.assertEqual((c["site_tone"], c["up_to"]), ("warn", None))


class CardToneByFamilyTest(unittest.TestCase):
    """U87, U89 (review T469 F1): through `combat_view`, a card is toned by its family's record setting,
    never by the view's `on_foot`, in the two cases where they differ."""

    def doc(self):
        d = doc()
        for row in d["contracts"].values():
            if row["family"] in (FAM_FOOT, FAM_GROUP):
                row["do_not_harm"] = {"allies": True, "civilians": False}
            if row["family"] == FAM_GROUP:
                row["sites"] = ["Example_Outpost_001", "Example_Field_003"]
        d["families"][FAM_GROUP]["site"] = {"sites": 2, "indoors": 1, "open": 1, "own_not_hostile": 1, "no_list": 0}
        d["contracts"]["Gang_Eliminate_NoList"]["mental"] = 7     # the foot family not soloable on some
        return d

    def card(self, key, on_foot):
        c = combat(TVT.Play(tables(self, self.doc())).st, picks=[{"key": key}], on_foot=on_foot)["after"][0]
        return {k: c[k] for k in ("key", "group", "harm", "group_tone", "site_tone", "site_own_tone", "harm_tone")}

    def test_a_foot_family_s_card_shown_in_a_ship_is_toned_as_on_foot(self):
        card = self.card(FAM_FOOT, False)
        self.assertEqual(card, {"key": FAM_FOOT, "group": "some", "harm": "Allies: do not harm", "group_tone": "warn",
                                "site_tone": "warn", "site_own_tone": "warn", "harm_tone": "warn"})
        self.assertEqual(self.card(FAM_FOOT, True), card)

    def test_a_ship_family_s_card_shown_on_foot_is_not_toned(self):
        """Its group too, since CB1 fix 2 (the user's choice: "not soloable" toned on foot only)."""
        card = self.card(FAM_GROUP, True)
        self.assertEqual(card, {"key": FAM_GROUP, "group": "all", "harm": "Allies: do not harm", "group_tone": None,
                                "site_tone": None, "site_own_tone": None, "harm_tone": None})
        self.assertEqual(self.card(FAM_GROUP, False), card)
        self.assertEqual(combat(TVT.Play(tables(self, self.doc())).st, picks=[{"key": FAM_GROUP}],
                                on_foot=True)["after"][0]["site"]["indoors"], "some")


def paths(x, at=""):
    """{path: value} of every leaf of a model (dicts and lists walked)."""
    if isinstance(x, dict):
        return {p: v for k, y in x.items() for p, v in paths(y, "%s.%s" % (at, k)).items()} or {at: x}
    if isinstance(x, list):
        return {p: v for i, y in enumerate(x) for p, v in paths(y, "%s[%d]" % (at, i)).items()} or {at: x}
    return {at: x}


class PartlyIndoorsTest(unittest.TestCase):
    """Stage MIX (T468), MX-R5 and MX-R6 as the user chose (CB-D's design, Dec 8, about 4:23 PM):
    "Partly indoors" (a site's `where` "mixed") is worded on a held contract and toned nowhere; the
    tones are read from the lookup's answer through WHERE_WARN, never from the words."""

    def model(self, where=None, d=None, setting="foot"):
        d = d or doc()
        if where:
            for site in ("Example_Outpost_001", "Example_Cave_002"):
                d["sites"][site]["where"] = where
        return combat(held(tables(self, d), "Gang_Eliminate_Agree", setting).st)

    def test_a_held_contract_whose_sites_are_partly_indoors(self):
        """Through the tables: every candidate "mixed" words "Partly indoors", the block's word, untoned
        on foot; changing only the sites' word from "indoors" changes only the site line's word and tone."""
        m = self.model("mixed")
        site = m["brief"]["site"]
        self.assertEqual((site["where"], site["where_tone"], site["candidates"]), ("Partly indoors", None, "2 sites"))
        self.assertEqual({k: site[k] for k in ("where", "own", "candidates")}, m["contract"]["brief"]["site"])
        a, b = paths(self.model("indoors")["brief"]), paths(m["brief"])
        self.assertEqual({p for p in a if a[p] != b.get(p)}, {".site.where", ".site.where_tone"})
        d = doc()                                    # "mixed" beside "indoors": "?" (site_for's rule), toned as "?"
        d["sites"]["Example_Outpost_001"]["where"] = "mixed"
        site = self.model(d=d)["brief"]["site"]
        self.assertEqual((site["where"], site["where_tone"]), ("?", "warn"))

    def lookup(self, where, setting="foot"):
        answer = {"where": where, "own_people": True, "own_not_hostile": True, "candidates": 2}
        with mock.patch.object(views, "_site_lookup", return_value=answer):
            if setting == "foot":
                return self.model()["brief"]["site"]
            return views._combat_site(ctx_of(held(tables(self), "Gang_Eliminate_Differ", "ship").st),
                                      {"setting": "ship", "objectives": []})

    def tones(self, setting="foot"):
        return {w: (s["where"], s["where_tone"]) for w in ("mixed", "indoors", "open", None)
                for s in (self.lookup(w, setting),)}

    def test_the_lookup_s_word_and_tone(self):
        """As ruled: "Partly indoors" and "In the open" untoned, "Indoors" and "?" toned on foot (the "?"
        through `site.where_unknown`, CB1 fix 2, which "mixed" never reaches); nothing in a ship."""
        self.assertEqual(self.tones(), {"mixed": ("Partly indoors", None), "indoors": ("Indoors", "warn"),
                                        "open": ("In the open", None), None: ("?", "warn")})
        self.assertEqual({w: t for w, (_word, t) in self.tones("ship").items()}, dict.fromkeys(("mixed", "indoors", "open", None)))

    def test_where_warn_alone_decides_which_word_tones(self):
        """Each patch changes exactly the lines it names: WHERE_WARN with "mixed" tones "Partly indoors"
        (and no other line of the brief); WHERE_WARN empty un-tones "Indoors"; "site.where" taken out of
        COMBAT_WARN tones neither word, whatever WHERE_WARN holds, and leaves the "?" line toned."""
        base = self.tones()
        with mock.patch.object(views, "WHERE_WARN", ("indoors", "mixed")):
            self.assertEqual(self.tones(), dict(base, mixed=("Partly indoors", "warn")))
            with mock.patch.object(views, "_site_lookup", return_value={"where": "mixed", "own_people": True,
                                                                         "own_not_hostile": True, "candidates": 2}):
                patched = paths(self.model()["brief"])
            self.assertEqual({w: t for w, (_word, t) in self.tones("ship").items()}, dict.fromkeys(("mixed", "indoors", "open", None)))
            with mock.patch.dict(views.COMBAT_WARN, {k: v for k, v in views.COMBAT_WARN.items() if k != "site.where"},
                                 clear=True):
                self.assertEqual(self.tones(), dict(base, indoors=("Indoors", None)))
        with mock.patch.object(views, "_site_lookup", return_value={"where": "mixed", "own_people": True,
                                                                     "own_not_hostile": True, "candidates": 2}):
            unpatched = paths(self.model()["brief"])
        self.assertEqual({p for p in patched if patched[p] != unpatched.get(p)}, {".site.where_tone"})
        with mock.patch.object(views, "WHERE_WARN", ()):
            self.assertEqual(self.tones(), dict(base, indoors=("Indoors", None)))

    def test_a_foot_family_partly_indoors_has_an_untoned_card(self):
        """Through `combat_view`: a foot family whose listed sites all read "mixed" has a card whose
        `site.mixed` is "all" and whose site line is not toned; CARD_PARTLY_WARN patched to ("all",
        "some") tones it."""
        d = doc()
        for site in ("Example_Outpost_001", "Example_Cave_002", "Example_Field_003"):
            d["sites"][site]["where"] = "mixed"
        d["families"][FAM_FOOT]["site"].update(indoors=0, mixed=3, open=0, no_list=0)

        def card_of():
            return combat(TVT.Play(tables(self, d)).st, picks=[{"key": FAM_FOOT}], on_foot=True)["after"][0]
        c = card_of()
        self.assertEqual((c["site"]["indoors"], c["site"]["mixed"], c["site"]["text"], c["site_tone"]),
                         ("none", "all", "Partly indoors at 3 of 3 sites", None))
        with mock.patch.object(views, "CARD_PARTLY_WARN", ("all", "some")):
            self.assertEqual(card_of()["site_tone"], "warn")


class GroupToneRowTest(unittest.TestCase):
    """T481's K2 (CB1 fix 2): one constant tones the catalog row's group mark and a card's `group_tone`;
    over the real table, every whole-family card's `group_tone` equals its row's."""

    def test_one_constant(self):
        self.assertIs(views.COMBAT_WARN["card.group"], catalogs.GROUP_WARN)

    def test_the_real_table(self):
        ref = real_ref(self)
        ctx = ctx_of(TVT.Play(ref).st)
        rows = {r["key"]: r for r in catalogs.contracts_doc(ref)["rows"]}
        grouped = 0
        for key, row in rows.items():
            card = views._card(ctx, {"key": key, "up_to": None, "up_to_word": None}, ref.family(key).get("setting"))
            self.assertEqual(card["group_tone"], row["group_tone"], key)
            grouped += row["group"] in ("all", "some")
        # [seen 2026-12-08, build 4.10.201.48085] 24 families are group content in part or whole, none on
        # foot: no row of this build is toned; the invented cases are GroupTone's in test_catalogs
        self.assertGreater(grouped, 0)
        self.assertGreater(len(rows), 100)


class PeopleCountTest(unittest.TestCase):
    """The lead's ruling on review T469 P1: a card says "some ?" when a people count of its span is
    unknown; a held contract's line keeps its own count (one contract has one count)."""

    def test_the_card_and_the_held_lines(self):
        d = doc()
        d["encounters"]["encK"] = {"people": {"groups": 1, "most": 10, "at_once": None, "factions": None}}
        d["encounters"]["encU"] = {"people": {"groups": 1, "most": None, "at_once": None, "factions": None}}
        d["contracts"]["Gang_Eliminate_Agree"]["encounter"] = "encK"
        d["contracts"]["Gang_Eliminate_Differ"]["encounter"] = "encU"
        ref = tables(self, d)
        card = combat(TVT.Play(ref).st, picks=[{"key": FAM_FOOT}], on_foot=True)["after"][0]
        self.assertEqual(card["encounter"], "People: up to 10, some ?")
        for internal, want in (("Gang_Eliminate_Agree", "Up to 10 people"), ("Gang_Eliminate_Differ", "? people")):
            with self.subTest(internal=internal):
                br = combat(held(ref, internal, "foot").st)["brief"]
                self.assertEqual([x["text"] for x in br["expect"] if x["kind"] == "people"], [want])

    def test_the_real_eckhart_family(self):
        """[seen 2026-12-08, build 4.10.201.48085] eckhart-security/eliminate-all (on foot): counts ?, 10,
        11 and 20 over its encounters; one contract of 20 and one of ?."""
        ref = real_ref(self)
        meta = json.loads((lib.DASHBOARD / "reference" / "briefs.json").read_text(encoding="utf-8"))["_meta"]
        if meta.get("build") != "4.10.201.48085":
            self.skipTest("the case was read on build 4.10.201.48085")
        key = "eckhart-security/eliminate-all/foot/lawful"
        card = combat(TVT.Play(ref).st, picks=[{"key": key}], on_foot=True)["after"][0]
        self.assertEqual(card["encounter"], "People: up to 20, some ?, Pirates, Pyro Outlaw")
        for internal, want in (("EckhartSecurity_DataFacility_RegionC_EliminateAll", "Up to 20 people: Pyro Outlaw"),
                               ("EckhartSecurity_DC_Stanton1_HDPC-Cassillo_MarkupWing_EliminateAll", "? people: Pirates")):
            with self.subTest(internal=internal):
                br = combat(held(ref, internal, "foot").st)["brief"]
                self.assertEqual([x["text"] for x in br["expect"] if x["kind"] == "people"], [want])


class EstFromTest(unittest.TestCase):
    """`after_est_from`: the estimates' source and day while a card shows an estimate."""

    def test_an_estimate_names_its_source(self):
        m = combat(TVT.Play(tables(self, pay=TC.PAY)).st, picks=[{"key": FAM}], on_foot=False)
        self.assertTrue(m["after"][0]["pay"].startswith("est."))
        self.assertEqual(m["after_est_from"], "SCMDB, Dec 5")

    def test_every_figure_the_record_s(self):
        d = doc()
        for k, r in d["contracts"].items():
            if r["family"] == FAM:
                r.update(pay=1000, pay_kind="fixed")
        m = combat(TVT.Play(tables(self, d, pay=TC.PAY)).st, picks=[{"key": FAM}], on_foot=False)
        self.assertNotEqual(m["after"][0]["pay_from"], "estimate")
        self.assertIsNone(m["after_est_from"])

    def test_no_pay_table_and_a_contract_shown(self):
        m = combat(TVT.Play(tables(self)).st, picks=[{"key": FAM}], on_foot=False)
        self.assertIsNone(m["after_est_from"])
        self.assertFalse([t for t in TVT.texts(m) if "est." in t])
        m = combat(held(tables(self, pay=TC.PAY)).st, picks=[{"key": FAM}])
        self.assertIsNone(m["after_est_from"])

    def test_a_pay_source_that_raises_costs_this_key_only(self):
        ref = tables(self, pay=TC.PAY)
        with mock.patch.object(ref, "pay_source", side_effect=RuntimeError("boom")):
            m = combat(TVT.Play(ref).st, picks=[{"key": FAM}], on_foot=False)
        self.assertIsNone(m["after_est_from"])
        self.assertTrue(m["after"][0]["pay"].startswith("est."))


# ---------------------------------------------------------------------------- U90

class TallyRecentTest(unittest.TestCase):
    def test_the_three_words_and_their_tone(self):
        p = aboard(TVT.Play(tables(self)))
        rows = [{"t": p.t - 1, "class": "ORIG_M80", "level": DESTROYED, "side": "lost"},
                {"t": p.t - 2, "class": "EXMP_Fighter_Two", "level": DESTROYED, "side": "kill"},
                {"t": p.t - 3, "class": "EXMP_Fighter_Three", "level": CRIPPLED, "side": "kill"},
                {"t": p.t - 4, "class": "EXMP_Fighter_Four", "level": DESTROYED, "side": "kill"}]
        with mock.patch.object(p.st, "tally_recent", lambda n=3: rows[:n]):
            ctx = ctx_of(p.st, on_foot=False)
            m = views.combat_view(ctx)
        self.assertEqual(m["tally"]["recent"], [
            {"what": "Lost", "ship": p.st._class_word("ORIG_M80"), "text": ctx.when(p.t - 1), "tone": "bad"},
            {"what": "Destroyed", "ship": p.st._class_word("EXMP_Fighter_Two"), "text": ctx.when(p.t - 2), "tone": None},
            {"what": "Crippled", "ship": p.st._class_word("EXMP_Fighter_Three"), "text": ctx.when(p.t - 3),
             "tone": None}])

    def test_empty_and_on_foot(self):
        p = aboard(TVT.Play(tables(self)))
        self.assertEqual(combat(p.st, on_foot=False)["tally"]["recent"], [])
        self.assertIsNone(combat(p.st, on_foot=True)["tally"])


class ShipFitTest(unittest.TestCase):
    def fit(self, answer, cls="EXMP_Fighter"):
        p = aboard(TVT.Play(tables(self)), cls=cls)
        ref = p.st.ref
        with mock.patch.object(ref, "stock_fit", return_value=answer):
            return combat(p.st, on_foot=False)["ship"]["fit"]

    def test_the_words(self):
        none = {"guns": [], "racks": [], "unlisted": 0}
        self.assertEqual(self.fit(M80_LIKE), {"guns": "2x S5, 2x S4", "missiles": "4 racks", "shields": "2x S2",
                                              "from": "stock, from the game's records"})
        cases = (({"turrets": dict(none, guns=[{"size": 5, "n": 1}])}, "guns", "turrets only"),
                 ({"turrets": dict(none, unlisted=2)}, "guns", "turrets only"),
                 ({}, "guns", "none"),
                 ({"turrets": dict(none, racks=[{"size": 3, "n": 2}])}, "missiles", "turrets only"),
                 ({"turrets": dict(none, unlisted=2)}, "missiles", "none"),
                 ({"racks": [{"size": 2, "n": 1}]}, "missiles", "1 rack"),
                 ({"shields": [{"size": 0, "n": 1}]}, "shields", "1x S0"),
                 ({}, "shields", "none"))
        for change, key, want in cases:
            with self.subTest(change=change, key=key):
                answer = {"guns": [], "racks": [], "shields": [], "turrets": dict(none)}
                answer.update(copy.deepcopy(change))
                self.assertEqual(self.fit(answer)[key], want)

    def test_null_for_no_fit_and_a_wrong_shape(self):
        for answer in (None, {"guns": [None], "racks": [], "shields": [], "turrets": {"guns": [], "racks": [], "unlisted": 0}},
                       {"guns": [], "racks": [], "shields": []}, "a text",
                       dict(M80_LIKE, turrets={"guns": [], "racks": [], "unlisted": -1})):
            with self.subTest(answer=answer):
                self.assertIsNone(self.fit(answer))

    def test_no_class_gives_null_and_asks_nothing(self):
        p = aboard(TVT.Play(tables(self)), cls=None)
        with mock.patch.object(p.st.ref, "stock_fit", side_effect=AssertionError("asked")):
            self.assertIsNone(combat(p.st, on_foot=False)["ship"]["fit"])

    def test_a_fleet_ship_known_by_its_name_alone(self):
        """Review T469 F4: the class is the one `ship_info` finds by a fleet ship's name where the state
        has no class (the test fleet's Liberator, over the real table)."""
        p = aboard(TVT.Play(real_ref(self)), cls=None, name="Anvil Liberator")
        self.assertEqual(combat(p.st, on_foot=False)["ship"]["fit"],
                         {"guns": "turrets only", "missiles": "4 racks", "shields": "2x S3",
                          "from": "stock, from the game's records"})

    def test_the_real_m80(self):
        ref = real_ref(self)
        p = aboard(TVT.Play(ref), cls="ORIG_m80", name="Origin M80")
        self.assertEqual(combat(p.st, on_foot=False)["ship"]["fit"],
                         {"guns": "2x S5, 2x S4", "missiles": "4 racks", "shields": "2x S2",
                          "from": "stock, from the game's records"})
        p = aboard(TVT.Play(ref), cls="AEGS_Javelin", name="Example Javelin")
        self.assertIsNone(combat(p.st, on_foot=False)["ship"]["fit"])


class LawCrimeTest(unittest.TestCase):
    def crime(self, *rows):
        p = TVT.Play(tables(self))
        for i, (kind, name) in enumerate(rows):
            p.st.law.append({"t": p.t + i, "kind": kind, "text": "x", "crime": name})
        ctx = ctx_of(p.st, on_foot=False)
        return views.combat_view(ctx)["law"]["crime"], ctx.when(p.t + len(rows) - 1) if rows else None

    def test_the_cases(self):
        got, at = self.crime(("crime", "Homicide"))
        self.assertEqual(got, {"name": "Homicide", "text": "Felony", "felony": True, "when": at})
        got, at = self.crime(("crime", "Homicide"), ("crime", "Trespassing"))
        self.assertEqual(got, {"name": "Trespassing", "text": "Misdemeanor", "felony": False, "when": at})
        got, at = self.crime(("crime", "Battery"))
        self.assertEqual(got, {"name": "Battery", "text": None, "felony": None, "when": at})
        got, at = self.crime(("crime", "Example Unknown Crime"))
        self.assertEqual(got, {"name": "Example Unknown Crime", "text": None, "felony": None, "when": at})
        # the stand-in: no flag, the time kept (the lead's ruling, Dec 8)
        got, at = self.crime(("crime", "a crime"))
        self.assertEqual(got, {"name": "A crime", "text": None, "felony": None, "when": at})
        self.assertIsNotNone(at)
        self.assertIsNone(self.crime()[0])
        self.assertIsNone(self.crime(("attacked", "Homicide"), ("fined", None))[0])
        got, _ = self.crime(("crime", "Homicide"), ("attacked", "Trespassing"))
        self.assertEqual(got["name"], "Homicide")

    def test_now_and_mission_have_no_crime_key(self):                              # (guard)
        p = held(tables(self))
        p.st.law.append({"t": p.t, "kind": "crime", "text": "x", "crime": "Homicide"})
        ctx = ctx_of(p.st)

        def keys(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    yield k
                    yield from keys(v)
            elif isinstance(x, list):
                for v in x:
                    yield from keys(v)
        for view in ("now", "mission"):
            self.assertNotIn("crime", set(keys(views.model(ctx, view, {"name": view}))))
        self.assertNotIn("crime", views.law_block(ctx))


# ---------------------------------------------------------------------------- each part fails alone

class EachPartFailsAloneTest(unittest.TestCase):
    def test_each_lookup_that_raises_costs_its_own_key(self):
        ref = tables(self)
        p = aboard(held(ref))
        p.st.law.append({"t": p.t, "kind": "crime", "text": "x", "crime": "Homicide"})
        with mock.patch.object(ref, "stock_fit", return_value=M80_LIKE):
            base = combat(p.st, on_foot=False)
        for name, key in (("brief", ("brief",)), ("stock_fit", ("ship", "fit")), ("infraction", ("law", "crime")),
                          ("tally_recent", ("tally", "recent"))):
            with self.subTest(name=name):
                target = p.st if name == "tally_recent" else ref
                with mock.patch.object(ref, "stock_fit", return_value=M80_LIKE), \
                        mock.patch.object(target, name, side_effect=RuntimeError("boom")):
                    m = combat(p.st, on_foot=False)
                got, want = copy.deepcopy(m), copy.deepcopy(base)
                inner_got, inner_want = got, want
                for k in key[:-1]:
                    inner_got, inner_want = inner_got[k], inner_want[k]
                self.assertIsNotNone(inner_want[key[-1]])
                self.assertIsNone(inner_got.pop(key[-1]))
                inner_want.pop(key[-1])
                if name == "brief":                    # the block's own brief is TR1's, in its own guard
                    got["contract"].pop("brief"), want["contract"].pop("brief")
                    got["contract"].pop("payout"), want["contract"].pop("payout")
                    got["contract"].pop("est_from"), want["contract"].pop("est_from")
                self.assertEqual(got, want)

    def test_a_card_that_raises_costs_that_card_only(self):
        ref = tables(self)
        real = catalogs.family_card

        def boom(r, key, up_to=None):
            if key == FAM_GROUP:
                raise RuntimeError("boom")
            return real(r, key, up_to)
        with mock.patch.object(catalogs, "family_card", boom):
            m = combat(TVT.Play(ref).st, picks=[{"key": k} for k in (FAM, FAM_GROUP, FAM_ZULU)], on_foot=False)
        self.assertEqual([c["key"] for c in m["after"]], [FAM, FAM_ZULU])


if __name__ == "__main__":
    unittest.main()
