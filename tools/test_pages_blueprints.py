"""tools/alone/blueprints.py: what the page /blueprints holds (task T1169). No browser: that is
dashboard/tests/test_page_alone_blueprints.py. What is true of every page is tools/test_pages.py's.

- `Tables`: the two tracked tables: every blueprint in one row once, its name and its recipe told whole, its givers and the
  lengths of their lists against the dashboard's own reading (`RefData.families_awarding`), the counts again by hand.
- `ThisBuild`: figures and a few blueprints of one game build, skipped on another.
- `Invented`: ranks, places, two lists of one family, sub rows, names, addresses, and what stops a build, on tables made here.

Run: `python tools/test_pages_blueprints.py`.
"""
import collections
import copy
import importlib.util
import json
import random
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pages  # noqa: E402
import test_pages as P  # noqa: E402

BUILD = {"version": "5.0.205.51942", "change": "13486822"}
REF = pages.ROOT / "dashboard" / "reference"
_spec = importlib.util.spec_from_file_location("alone_blueprints_tested", pages.HERE / "blueprints.py")
B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B)


def table(name):
    return json.loads((REF / name).read_text(encoding="utf-8"))


class Tables(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.opened = P.opened(lambda: pages.data_of(pages.SECTIONS["blueprints"]))
        cls.bp, cls.br = table("blueprints.json"), table("briefs.json")
        cls.doc, cls.places = B.work(cls.bp, cls.br)
        from scdash import refdata
        cls.ref = refdata.RefData()

    def test_the_files_it_is_made_from(self):
        """The two tables; locations.json is the frame's (`pages.sources`)."""
        self.assertEqual(sorted({Path(p).name for p in self.opened}), ["blueprints.json", "briefs.json", "locations.json"])

    def test_its_shape(self):
        d, m = self.data, self.bp["_meta"]
        self.assertEqual(d, self.doc)
        self.assertEqual(list(d), ["schema", "build", "counts", "kinds", "materials", "givers", "jobs", "rows"])
        self.assertEqual((d["schema"], d["build"]), (1, {"version": m["build"], "change": m["change"]}))
        self.assertEqual({tuple(r) for r in d["rows"]}, {("id", "name", "kind", "part", "more", "size", "time", "needs", "moves", "of")})
        self.assertEqual({tuple(o) for r in d["rows"] for o in r["of"]}, {("finish", "jobs", "start")})
        self.assertEqual({tuple(n) for r in d["rows"] for n in r["needs"]}, {("what", "amount", "for", "quality", "choice")})
        self.assertEqual({tuple(j) for j in d["jobs"]}, {("giver", "what", "where", "rank", "how", "law", "of", "chance")})
        for list_ in [[r["id"] for r in d["rows"]], [k["id"] for k in d["kinds"]], [x["id"] for x in d["materials"]], [x["id"] for x in d["givers"]]] + [[p["id"] for p in k["parts"]] for k in d["kinds"]]:
            self.assertEqual(len(list_), len(set(list_)), "an address names one")
            self.assertTrue(all(re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", i) for i in list_), list_[:3])

    def test_every_blueprint_stands_in_one_row_once(self):
        self.assertEqual(set(self.places), {x["key"] for x in self.bp["rows"]})
        seen = {(r["id"], n) for r, n in self.places.values()}
        self.assertEqual(len(seen), len(self.bp["rows"]))
        self.assertEqual(sum(len(r["of"]) for r in self.data["rows"]), len(self.bp["rows"]))
        self.assertEqual([r["name"].lower() for r in self.data["rows"]], sorted(r["name"].lower() for r in self.data["rows"]))

    def test_the_address_of_every_blueprint_for_the_other_pages(self):
        """`ids`: every key of the table, its row's address, the same from one build to the next."""
        got = B.ids(self.ref)
        self.assertEqual(set(got), {x["key"] for x in self.bp["rows"]})
        self.assertEqual(set(got.values()), {r["id"] for r in self.data["rows"]})
        self.assertEqual({k: r["id"] for k, (r, _) in self.places.items()}, got)
        self.assertEqual(B.ids(self.ref), got)
        name = {x["key"]: x["name"] for x in self.bp["rows"]}
        self.assertEqual({got[k] for k in name if name[k] == "Agni"}, {"agni"})

    def test_a_row_tells_each_of_its_blueprints_whole(self):
        """The model and the finish are the game's name again; the kind, the size, the time, the recipe are the blueprint's."""
        words = lambda s: collections.Counter(re.findall(r"[^\s\"]+", s))      # a finish's quotes are not said
        for x in self.bp["rows"]:
            row, n = self.places[x["key"]]
            of = row["of"][n]
            with self.subTest(key=x["key"]):
                self.assertEqual(words(row["name"]) + words(of["finish"]), words(x["name"].replace("\\n", " ")))
                self.assertEqual((row["kind"], row["size"]), (x["kind"], "S%d" % x["size"] if x["kind"] in ("ship components", "ship weapons") else None))
                self.assertEqual(of["start"], x["start"])
                self.assertEqual([(m["what"], float(m["amount"].split()[0]), m["amount"].split()[1].rstrip("s"), m["for"], m["quality"] or 0, m["choice"]) for m in row["needs"]],
                                 [(m["ore"] or m["resource"], m["amount"], {"SCU": "SCU", "count": "piece"}[m["unit"]], m["slot"], m["min_quality"] if m["min_quality"] > 1 else 0, m["alt"]) for m in x["needs"]])
                self.assertLessEqual(set(row["moves"]), set(x["stats"]))
                got = [int(v) for v in re.findall(r"\d+", row["time"])]
                self.assertEqual(got, [x["time_s"]] if x["time_s"] < 60 else [x["time_s"] // 60] if x["time_s"] < 3600 else [x["time_s"] // 3600, x["time_s"] % 3600 // 60])

    def test_the_givers_and_the_lists_are_the_dashboards_own(self):
        """`families_awarding` gives a family's best entry; the page says every list of it, so the best of each is the same."""
        def best(rows):
            out = {}
            for who, what, chance, size in rows:
                out.setdefault((who, what), []).append((-chance, size))
            return {k: min(v) for k, v in out.items()}
        some = 0
        for key, (row, n) in self.places.items():
            mine = [self.data["jobs"][j] for j in row["of"][n]["jobs"]]
            theirs = self.ref.families_awarding(key)
            self.assertEqual(best((j["giver"], j["what"], j["chance"], j["of"]) for j in mine), best((f["giver"], f["shape"], f["chance"], f["pool_size"]) for f in theirs), key)
            self.assertGreaterEqual(len(mine), len({(f["giver"], f["shape"]) for f in theirs}), key)
            some += bool(mine)
        self.assertEqual(some, self.data["counts"]["from_contract"])
        self.assertGreater(some, 0)

    def test_the_places_and_the_ranks_are_those_of_the_contracts_that_give_it(self):
        """Again from the contracts, one blueprint after another, with no pools in between."""
        c, fam = self.br["contracts"], self.br["families"]
        by_pool = collections.defaultdict(list)
        for x in c.values():
            for e in c.get(x.get("sub_of"), x)["blueprints"] or ():
                by_pool[e["pool"]].append((x, e))
        for x in self.bp["rows"]:
            got = collections.defaultdict(lambda: (set(), []))
            for pool in x["pools"]:
                for con, e in by_pool[pool]:
                    f = fam[con["family"]]
                    places, ranks = got[con["family"], e["chance"], e["size"]]
                    places.update([con["system"]] if con["system"] else [])
                    ranks.extend(con["rank"][:1] if con["rank"] and f["ladder"] else [])
            want = {(fam[k]["giver"], self.br["shapes"][fam[k]["shape"]], chance, size, tuple(sorted(places)), self.br["ladders"][fam[k]["ladder"]]["ranks"][min(ranks)] if ranks else None)
                    for (k, chance, size), (places, ranks) in got.items()}
            row, n = self.places[x["key"]]
            self.assertEqual({(j["giver"], j["what"], j["chance"], j["of"], tuple(j["where"]), j["rank"]) for j in (self.data["jobs"][i] for i in row["of"][n]["jobs"])}, want, x["key"])

    def test_the_counts(self):
        d = self.data
        rows = {x["key"]: x for x in self.bp["rows"]}
        self.assertEqual(d["counts"], {"blueprints": len(rows), "from_contract": sum(1 for r in d["rows"] for o in r["of"] if o["jobs"]), "start": sum(1 for x in rows.values() if x["start"])})
        per = collections.Counter(x["kind"] for x in rows.values())
        self.assertEqual({k["kind"]: k["n"] for k in d["kinds"]}, dict(per))
        for k in d["kinds"]:
            self.assertEqual(k["n"], sum(p["n"] for p in k["parts"]))
            self.assertEqual({p["name"]: p["n"] for p in k["parts"]}, dict(collections.Counter(self.places[x["key"]][0]["part"] for x in rows.values() if x["kind"] == k["kind"])))
        need = collections.Counter(n for x in rows.values() for n in {n["ore"] or n["resource"] for n in x["needs"]})
        self.assertEqual({m["name"]: m["n"] for m in d["materials"]}, dict(need))
        give = collections.Counter(g for x in rows.values() for g in {f["giver"] for f in self.ref.families_awarding(x["key"])})
        self.assertEqual({g["name"]: g["n"] for g in d["givers"]}, dict(give))
        self.assertEqual(sorted({j for r in d["rows"] for o in r["of"] for j in o["jobs"]}), list(range(len(d["jobs"]))), "no line of no blueprint")
        self.assertEqual(len({json.dumps(j) for j in d["jobs"]}), len(d["jobs"]), "each line once")

    def test_the_same_bytes_whatever_order_the_tables_have(self):
        bp, br = copy.deepcopy(self.bp), copy.deepcopy(self.br)
        random.Random(7).shuffle(bp["rows"])
        contracts = list(br["contracts"].items())
        random.Random(8).shuffle(contracts)
        br["contracts"] = dict(contracts)
        self.assertEqual(pages.as_json(B.work(bp, br)[0]), pages.as_json(self.data))

    def test_no_character_that_is_not_one(self):
        text = pages.as_json(self.data)
        for bad in ("\ufffd", "\xa0", "\\n"):
            self.assertNotIn(bad, text)

    def test_nothing_of_a_price_or_the_users(self):
        self.assertNotRegex(pages.as_json(self.data).lower(), r"auec|price|uex|scmdb|owned")


class ThisBuild(unittest.TestCase):
    """Figures of the build 5.0.205.51942 [game, through the two tables]."""

    @classmethod
    def setUpClass(cls):
        cls.data = pages.data_of(pages.SECTIONS["blueprints"])
        if cls.data["build"] != BUILD:
            raise unittest.SkipTest("the figures are of the build %s" % BUILD["version"])
        cls.rows = {r["id"]: r for r in cls.data["rows"]}

    def jobs(self, row, finish=""):
        return [self.data["jobs"][j] for o in self.rows[row]["of"] if o["finish"] == finish for j in o["jobs"]]

    def test_figures(self):
        self.assertEqual(self.data["counts"], {"blueprints": 1708, "from_contract": 757, "start": 8})
        self.assertEqual([len(self.data[k]) for k in ("rows", "materials", "givers")], [828, 38, 23])
        self.assertEqual([(k["name"], k["n"]) for k in self.data["kinds"]], [("Armor", 942), ("Personal weapons", 281), ("Ship parts", 380), ("Ship weapons", 98), ("Gadgets", 7)])
        self.assertEqual({r["name"] for r in self.data["rows"] for o in r["of"] if o["start"]},
                         {"S-38 Pistol", "S-38 Magazine (20 cap)", "P4-AR Rifle", "P4-AR Magazine (40 cap)"} | {"Field Recon Suit " + p for p in ("Arms", "Core", "Helmet", "Legs")})

    def test_a_rifle_with_finishes_of_no_contract(self):
        r = self.rows["p6-lr-sniper-rifle"]
        self.assertEqual((r["name"], r["part"], r["time"], [o["finish"] for o in r["of"]]), ("P6-LR Sniper Rifle", "Rifle", "3 min", ["", "Archangel", "Blacklist", "Rime"]))
        self.assertEqual([(n["what"], n["amount"]) for n in r["needs"]], [("Taranite", "0.06 SCU"), ("Hephaestanite", "0.02 SCU"), ("Iron", "0.03 SCU"), ("Hadanite", "1 piece")])
        self.assertEqual([(j["giver"], j["where"], j["rank"], j["of"], j["chance"]) for j in self.jobs("p6-lr-sniper-rifle")], [("Citizens for Prosperity", ["Pyro"], "Jr. Contractor", 12, 1)])
        self.assertEqual(self.jobs("p6-lr-sniper-rifle", "Rime"), [])

    def test_a_choice_a_quality_and_a_start(self):
        self.assertEqual({n["choice"] for n in self.rows["aztalan-legs"]["needs"]}, {True})
        self.assertIn(800, [n["quality"] for n in self.rows["deluge-module"]["needs"]])
        self.assertEqual([o["start"] for o in self.rows["field-recon-suit-core"]["of"]], [True])
        self.assertEqual((self.rows["agni"]["part"], self.rows["agni"]["size"], self.rows["agni"]["time"]), ("Quantum drive", "S3", "28 min"))

    def test_a_family_with_two_lists_has_a_line_for_each_with_its_own_places_and_rank(self):
        got = [(j["what"], j["how"], j["of"], j["where"]) for j in self.jobs("arclight-pistol-battery-30-cap") if j["giver"] == "Shubin Interstellar" and j["how"] == "On foot"]
        self.assertEqual(got, [("Gather and deliver", "On foot", 6, ["Stanton"]), ("Gather and deliver", "On foot", 7, ["Nyx", "Pyro"])])


def blueprint(name, **over):
    return {"key": over.pop("key", "K_" + name), "name": name, "name_src": "game", "kind": "ship components", "slot": "Cooler", "size": 1, "time_s": 60,
            "needs": [{"resource": "Tin", "ore": "Tin", "amount": 1.0, "unit": "SCU", "min_quality": 0, "slot": "Shell", "alt": False}], "stats": ["Integrity"], "pools": [], "start": False, **over}


def tables(rows, contracts=(), **families):
    meta = {"build": "9.0.1.2", "change": "3"}
    fam = {"acme/scan/ship/lawful": {"giver": "Acme", "shape": "scan", "setting": "ship", "lawful": True, "ladder": "steps"},
           "acme/haul/-/-": {"giver": "Acme", "shape": "haul", "setting": None, "lawful": None, "ladder": None},
           "zed/scan/foot/unlawful": {"giver": "Zed <b>&", "shape": "scan", "setting": "foot", "lawful": False, "ladder": "steps"}, **families}
    con = {}
    for n, c in enumerate(contracts):
        con[c.pop("name", "C%d" % n)] = {"family": "acme/scan/ship/lawful", "system": None, "rank": None, "blueprints": None, **c}
    return {"_meta": meta, "rows": rows}, {"_meta": meta, "families": fam, "contracts": con, "shapes": {"scan": "Scan", "haul": "Haul"},
                                           "ladders": {"steps": {"ranks": ["First", "Second", "Third"]}}, "boards": {"system": "Nyx"}}


def gives(pool, size=5, chance=1):
    return [{"pool": pool, "size": size, "chance": chance}]


class Invented(unittest.TestCase):
    def lines(self, contracts, pools=("P",)):
        doc, places = B.work(*tables([blueprint("Cold One", pools=list(pools))], contracts))
        row, n = places["K_Cold One"]
        return [doc["jobs"][j] for j in row["of"][n]["jobs"]]

    def test_the_rank_is_the_lowest_of_the_contracts_that_give_it(self):
        """The family has a contract of the first rank, which gives nothing: the page may not promise the job to it."""
        self.assertEqual(self.lines([{"rank": [0, 2]}, {"rank": [2, 2], "blueprints": gives("P")}, {"rank": [1, 2], "blueprints": gives("P")}]),
                         [{"giver": "Acme", "what": "Scan", "where": [], "rank": "Second", "how": "In a ship", "law": "Lawful", "of": 5, "chance": 1}])

    def test_the_places_are_those_of_the_contracts_that_give_it(self):
        got = self.lines([{"system": "Pyro"}, {"system": "Stanton", "blueprints": gives("P")}, {"system": "Nyx", "blueprints": gives("P")}, {"blueprints": gives("P")}])
        self.assertEqual([j["where"] for j in got], [["Nyx", "Stanton"]])

    def test_a_contract_with_no_system_has_no_place_and_a_boards_has_the_boards(self):
        self.assertEqual([j["where"] for j in self.lines([{"blueprints": gives("P")}])], [[]])
        self.assertEqual([j["where"] for j in self.lines([{"blueprints": gives("P"), "board": {"kind": "career"}}])], [["Nyx"]])

    def test_what_is_not_known_is_null(self):
        self.assertEqual(self.lines([{"family": "acme/haul/-/-", "rank": [1, 1], "blueprints": gives("P")}]),
                         [{"giver": "Acme", "what": "Haul", "where": [], "rank": None, "how": None, "law": None, "of": 5, "chance": 1}])
        self.assertEqual(self.lines([{"rank": [7, 7], "blueprints": gives("P")}])[0]["rank"], None, "a step the ladder has not")

    def test_a_sub_row_gives_its_parents_list_at_its_own_place_and_rank(self):
        got = self.lines([{"name": "Up", "system": "Pyro", "rank": [2, 2], "blueprints": gives("P")}, {"sub_of": "Up", "system": "Nyx", "rank": [1, 1]}])
        self.assertEqual([(j["where"], j["rank"]) for j in got], [(["Nyx", "Pyro"], "Second")])

    def test_a_family_with_two_lists_has_two_lines(self):
        got = self.lines([{"system": "Pyro", "rank": [0, 0], "blueprints": gives("P", 7)}, {"system": "Nyx", "rank": [2, 2], "blueprints": gives("Q", 4)},
                          {"system": "Stanton", "rank": [1, 1], "blueprints": gives("Q", 3, 0.25)}], ("P", "Q"))
        self.assertEqual([(j["of"], j["chance"], j["where"], j["rank"]) for j in got], [(4, 1, ["Nyx"], "Third"), (7, 1, ["Pyro"], "First"), (3, 0.25, ["Stanton"], "Second")])

    def test_a_list_with_no_chance_is_none(self):
        self.assertEqual(self.lines([{"blueprints": gives("P", 5, 0)}, {"blueprints": gives("P", 5, None)}]), [])

    def test_a_finish_goes_to_its_own_model(self):
        gun = dict(kind="personal weapons", slot="WeaponPersonal.Medium")
        arm = dict(kind="armor", slot="Char_Armor_Arms.Heavy")
        doc, places = B.work(*tables([blueprint('Volt "Rust" Rifle', **gun), blueprint("Volt Rifle", **gun), blueprint("Volt\xa0“Rust” SMG", **gun), blueprint("Volt Arms Dark Red", **arm),
                                      blueprint("Volt Arms", **{**arm, "time_s": 61}), blueprint("Volt Arms Black/Grey", **arm), blueprint('Volt "Rust" Cooler'), blueprint("Coat\\n", kind="armor", slot="Char_Clothing_Torso_0")]))
        self.assertEqual([(r["name"], r["part"], r["more"], [o["finish"] for o in r["of"]]) for r in doc["rows"]],
                         [("Coat", "Clothing", None, [""]), ('Volt "Rust" Cooler', "Cooler", None, [""]), ("Volt Arms", "Arms", "Heavy armor", [""]), ("Volt Arms", "Arms", "Heavy armor", ["Black/Grey", "Dark Red"]),
                          ("Volt Rifle", "Rifle", None, ["", "Rust"]), ("Volt SMG", "SMG", None, ["Rust"])])
        self.assertEqual({k: places[k][0]["of"][places[k][1]]["finish"] for k in ("K_Volt Arms Dark Red", 'K_Volt "Rust" Rifle')}, {"K_Volt Arms Dark Red": "Dark Red", 'K_Volt "Rust" Rifle': "Rust"})

    def test_another_recipe_is_another_model(self):
        dear = blueprint("Cold One", key="B", needs=[{"resource": "Gold", "ore": None, "amount": 2.5, "unit": "count", "min_quality": 700, "slot": None, "alt": True}])
        doc, _ = B.work(*tables([blueprint("Cold One", key="A"), dear]))
        self.assertEqual([(r["id"], r["needs"][0]) for r in doc["rows"]], [("cold-one", {"what": "Tin", "amount": "1 SCU", "for": "Shell", "quality": None, "choice": False}),
                                                                           ("cold-one-2", {"what": "Gold", "amount": "2.5 pieces", "for": None, "quality": 700, "choice": True})])

    def test_what_a_better_material_improves_is_true_of_every_finish(self):
        doc, _ = B.work(*tables([blueprint("Cold One", key="A", stats=["Heat", "Integrity"]), blueprint("Cold One", key="B", stats=["Integrity", "Noise"])]))
        self.assertEqual([(r["moves"], len(r["of"])) for r in doc["rows"]], [(["Integrity"], 2)])

    def test_the_address_of_two_with_one_name(self):
        """`-2` to the second; never the address another name has; the smaller size keeps the name whatever its key."""
        rows = [blueprint("TS", key="A", size=3), blueprint("TS", key="B", size=2), blueprint("TS-2", key="C"), blueprint('Hyūn "Étoile"', key="D")]
        for some in (rows, rows[::-1]):
            doc, places = B.work(*tables(some))
            self.assertEqual({k: places[k][0]["id"] for k in "ABCD"}, {"A": "ts-3", "B": "ts", "C": "ts-2", "D": "hyun-etoile"})

    def test_the_last_word_tells_a_gun(self):
        gun = lambda name, kind="ship weapons", slot="WeaponGun.Gun": B.part_of({"key": "k", "name": name, "kind": kind, "slot": slot})[0]
        self.assertEqual([gun("Rifle Cannon"), gun("Tigerstrike T-19P"), gun("P8-SC SMG Shotgun", "personal weapons", "WeaponPersonal.Small"), gun("Odd", "personal weapons", "WeaponPersonal.Small")], ["Cannon", "Other", "Shotgun", "Gun"])

    def test_the_time_in_words(self):
        self.assertEqual([B.time_of(s) for s in (None, 10, 59, 60, 1710, 3599, 3600, 9079)], [None, "10 s", "59 s", "1 min", "28 min", "59 min", "1 h 00 min", "2 h 31 min"])

    def test_what_it_does_not_know_stops_the_build(self):
        """A new slot, kind or unit of a patch is said by name, with the blueprint: nothing stands on the page under a wrong word."""
        for over, says in (({"slot": "Cooler.Big"}, "'Cooler.Big'"), ({"slot": None}, "None"), ({"kind": "FPSGadgets"}, "'FPSGadgets'"), ({"kind": "armor", "slot": "Char_Armor_Tail.Light"}, "'Char_Armor_Tail.Light'"),
                           ({"kind": "personal weapons", "slot": "WeaponPersonal.Huge"}, "'WeaponPersonal.Huge'"),
                           ({"needs": [{"resource": "Tin", "ore": None, "amount": 1, "unit": "kg", "min_quality": 0, "slot": None, "alt": False}]}, "'kg'")):
            with self.subTest(over=over), self.assertRaises(ValueError) as cm:
                B.work(*tables([blueprint("Fine"), blueprint("New Thing", key="BP_NEW", **over)]))
            for part in ("BP_NEW", "New Thing", says):
                self.assertIn(part, str(cm.exception))

    def test_two_tables_of_two_builds_stop_it(self):
        class Ref:
            folder = None
        with P.tempfile.TemporaryDirectory() as tmp:
            Ref.folder = Path(tmp)
            bp, br = tables([blueprint("Cold One")])
            for change, ok in (("3", True), ("4", False)):
                br["_meta"] = {"build": "9.0.1.2", "change": change}
                for name, doc in (("blueprints.json", bp), ("briefs.json", br)):
                    (Ref.folder / name).write_text(json.dumps(doc), encoding="utf-8")
                if ok:
                    self.assertEqual(B.data(Ref, None)["build"], {"version": "9.0.1.2", "change": "3"})
                else:
                    self.assertRaisesRegex(ValueError, r"\(3\), briefs.json of 9.0.1.2 \(4\)", B.data, Ref, None)


if __name__ == "__main__":
    unittest.main()
