"""tools/alone/contracts.py: what the page /contracts holds (task T1173). No browser: that is
dashboard/tests/test_page_alone_contracts.py. What is true of every page is tools/test_pages.py's.

- `Tables`: the tracked tables: every titled contract in a row of each of its titles and in no other, and each contract's
  facts put together again from its row and one of its ways, against what briefs.json and contracts.json say of it.
- `ThisBuild`: figures of one game build, skipped on another.
- `Invented`: contracts made here: what stands on a row and what in a way, a fact not known, friend and foe, lists of
  blueprints, addresses, sub-contracts, and what stops a build.

Run: `python tools/test_pages_contracts.py`.
"""
import copy
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pages  # noqa: E402
import test_pages as P  # noqa: E402

sys.path.insert(0, str(pages.ROOT / "dashboard"))                          # the words are the dashboard's own

BUILD = {"version": "5.0.205.51942", "change": "13486822"}
REF = pages.ROOT / "dashboard" / "reference"
_spec = importlib.util.spec_from_file_location("alone_contracts_tested", pages.HERE / "contracts.py")
C = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(C)

ROW = {"id", "title", "giver", "pay", "goods", "ways"}
FACTS = {"job", "kind", "how", "law", "places", "in", "job_in", "taken", "rank", "step", "guild_rank", "rep", "guild_rep", "crime", "class",
         "alone", "risk", "skill", "mental", "sides", "waves", "spare", "site", "own", "part", "limit", "blueprints", "buy_in"}

FRIENDS = {"ShipToDefend", "1st ShipToDefend", "2nd ShipToDefend", "FriendlyProbe", "Allies", "EscortShip", "RecipientShip"}


def table(name):
    return json.loads((REF / name).read_text(encoding="utf-8"))


def nothing_in(x):
    """True when `x` holds a null, an empty text, list or map somewhere: a fact not known must have no key."""
    if isinstance(x, dict):
        return any(nothing_in(v) for v in x.values())
    if isinstance(x, list):
        return not x or any(nothing_in(v) for v in x)
    return x is None or x == ""


def ways(row):
    """Every way of a row whole: what stands on it with what differs."""
    shared = {k: v for k, v in row.items() if k not in ROW}
    return [{**shared, **w} for w in row.get("ways", [{}])]


class Tables(unittest.TestCase):
    maxDiff = 3000

    @classmethod
    def setUpClass(cls):
        cls.data, cls.opened = P.opened(lambda: pages.data_of(pages.SECTIONS["contracts"]))
        cls.con, cls.bri, cls.bps = table("contracts.json"), table("briefs.json"), table("blueprints.json")
        cls.rows = {(r["title"], cls.data["givers"][r["giver"]]["name"] if "giver" in r else None): r for r in cls.data["rows"]}

    def test_the_files_it_is_made_from(self):
        """The three tables; locations.json is the frame's (`pages.sources`), and what stands beside the dashboard's code is read
        when that is loaded. No pay table, no guild jobs, no hand file."""
        read = [Path(p) for p in self.opened if Path(p).parent != pages.ROOT / "dashboard" / "scdash"]
        self.assertEqual({p.name for p in read}, {"contracts.json", "briefs.json", "blueprints.json", "locations.json"})
        self.assertEqual({p.parent for p in read}, {REF})

    def test_its_shape(self):
        d = self.data
        self.assertEqual(list(d), ["schema", "build", "counts", "kinds", "givers", "names", "lists", "rows"])
        self.assertEqual((d["schema"], d["build"]), (1, {"version": self.bri["_meta"]["build"], "change": self.bri["_meta"]["change"]}))
        self.assertEqual(json.dumps(d), json.dumps(pages.data_of(pages.SECTIONS["contracts"])), "the same tables, the same bytes")
        for r in d["rows"]:
            self.assertLessEqual({"id", "title"}, set(r))
            self.assertLessEqual(set(r) - ROW, FACTS, r["id"])
            self.assertFalse(nothing_in(r), "%s: a fact not known has no key" % r["id"])
            for w in r.get("ways", ()):
                self.assertTrue(set(w) <= FACTS and not set(w) & set(r), "%s: a fact stands on the row or in its ways" % r["id"])
            if "ways" in r:
                self.assertGreater(len(r["ways"]), 1)
                self.assertEqual(len(r["ways"]), len({json.dumps(w, sort_keys=True) for w in r["ways"]}), "each different way once")
                self.assertEqual([w.get("step") or 0 for w in r["ways"]], sorted(w.get("step") or 0 for w in r["ways"]), "the lowest rank first")
                for k in set().union(*r["ways"]):
                    self.assertGreater(len({json.dumps(w.get(k)) for w in r["ways"]}), 1, "%s: %s is equal in all ways and stands in them" % (r["id"], k))
        for ids in ([r["id"] for r in d["rows"]], [g["id"] for g in d["givers"]], [k["id"] for k in d["kinds"]], *([j["id"] for j in k["jobs"]] for k in d["kinds"])):
            self.assertEqual(len(ids), len(set(ids)), "an address names one")
            self.assertTrue(all(re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", i) for i in ids))
        self.assertEqual(len(d["names"]), len({tuple(n) for n in d["names"]}))
        self.assertTrue(all(x["names"] and max(x["names"]) < len(d["names"]) and len(x["names"]) <= x["of"] for x in d["lists"]))
        self.assertNotIn("~mission", json.dumps(d))

    def titles(self, name):
        c = self.con["contracts"][name]
        gap = lambda m: "{%s}" % C.GAPS[m.group(1)]                        # noqa: E731
        return {re.sub(r"\s+", " ", re.sub(r"~mission\(([^)|]*)[^)]*\)", gap, t.replace("\\n", " "))).strip()
                for t in c.get("filled") or [c["title"]]} if c.get("title") else set()

    def test_every_contract_in_a_row_of_each_of_its_titles(self):
        """And in no other: the rows' names are the contracts' titles with their companies, no more and no less."""
        want = {(t, c.get("giver")) for name, c in self.con["contracts"].items() for t in self.titles(name)}
        self.assertEqual(set(self.rows), want)
        n = self.data["counts"]
        self.assertEqual(n, {"contracts": len(self.con["contracts"]), "nameless": sum(not self.titles(k) for k in self.con["contracts"]),
                             "rows": len(self.rows), "titles": len({t for t, _ in self.rows})})

    def test_the_round_trip(self):
        """Each contract's facts are those of its row with exactly one of its ways, whole: nothing of one way is said of all, and
        nothing is lost. That way says of it what the tables say, each fact against the raw field (`says`, which reads them again);
        and no way is there that no contract has."""
        met, facts = {}, C.Facts(pages.sources()[0], self.con, self.bri, self.bps, C.blueprint_ids(pages.sources()[0]))
        for name, c in self.con["contracts"].items():
            b, own = self.bri["contracts"][name], facts.of(name)
            own = {k: v for k, v in own.items() if k not in C.SPANS}
            if "blueprints" in own:
                own["blueprints"] = [[facts.lists[i], n] for i, n in own["blueprints"]]
                own["blueprints"] = [[{"of": x["of"], "names": [facts.names[n] for n in x["names"]]}, n] for x, n in own["blueprints"]]
            for t in self.titles(name):
                key = (t, c.get("giver"))
                row = self.rows[key]
                fits = [i for i, w in enumerate(self.whole(row)) if w == own]
                self.assertEqual(len(fits), 1, "%s in %r: %d ways are its" % (name, row["title"], len(fits)))
                self.assertTrue(self.says(ways(row)[fits[0]], name, c, b), name)
                met.setdefault(key, set()).add(fits[0])
                self.assertEqual("pay" in row, any(self.bri["contracts"][k].get("pay") for k in self.of_row(key)), name)
                if b.get("pay"):
                    self.assertTrue(row["pay"][0] <= b["pay"] <= row["pay"][1], name)
        for key, row in self.rows.items():
            self.assertEqual(met[key], set(range(len(row.get("ways", [1])))), "%s: a way of no contract" % (key,))

    def whole(self, row):
        """The ways of a row with their lists of blueprints written out (kept: a row is asked for once a contract)."""
        if row["id"] not in self.kept:
            d, out = self.data, ways(row)
            for w in out:
                if "blueprints" in w:
                    w["blueprints"] = [[{"of": d["lists"][i]["of"], "names": [d["names"][n] for n in d["lists"][i]["names"]]}, c] for i, c in w["blueprints"]]
            self.kept[row["id"]] = out
        return self.kept[row["id"]]
    kept = {}

    def of_row(self, key):
        if not self.members:
            for name, c in self.con["contracts"].items():
                for t in self.titles(name):
                    self.members.setdefault((t, c.get("giver")), []).append(name)
        return self.members[key]
    members = {}

    def says(self, w, name, c, b):
        """Whether the way `w` says of the contract what the tables say: each fact against the raw field, None where it has none."""
        d, fam = self.bri, self.bri["families"][b["family"]]
        ranks = (d["ladders"].get(fam["ladder"] or "") or {}).get("ranks") or []
        rank = b["rank"] if ranks and b["rank"] and b["rank"][0] is not None else None
        spawn = d["encounters"].get(b["encounter"] or "") or {}
        lists = [(self.data["lists"][i]["of"], {self.data["names"][n][0] for n in self.data["lists"][i]["names"]}, chance) for i, chance in w.get("blueprints", ())]
        raw = []
        for e in b["blueprints"] or ():
            names = {re.sub(r"\s+", " ", x["name"].replace("\\n", " ")).strip() for x in self.bps["rows"] if e["pool"] in x["pools"]} if e["pool"] not in self.pools else self.pools[e["pool"]]
            self.pools[e["pool"]] = names
            if names and e["chance"] and (e["size"], names, e["chance"]) not in raw:
                raw.append((e["size"], names, e["chance"]))
        groups = {(g["name"] or "").strip() for g in spawn.get("groups") or () if g["ships"] != [0, 0]}
        board = b.get("board") or {}
        guild = b.get("guild") or {}
        harm = b["do_not_harm"] or {}
        step = lambda s: b[s] if b[s] and b[s] <= 7 else None              # noqa: E731
        return all((
            w["job"] == d["shapes"][b["shape"]], w["kind"] == c["view"], w.get("how") == {None: None, **C.HOW}[c["setting"]],
            w.get("law") == {True: "Lawful", False: "Unlawful", None: None}[fam["lawful"]],
            w.get("places") == (self.con["offered"].get(name) or (["Nyx"] if b["system"] == "Nyx" else None)),
            b["system"] is None or b["system"] in w.get("in", ()), w.get("step") == (rank and rank[0]), ("rank" in w) == (rank is not None),
            rank is None or w.get("rank", "").startswith(("Any rank", ranks[rank[0]])), w.get("rep") == (b["rep"] or None),
            all((w.get(s) or {}).get("at") == step(s) for s in ("risk", "skill", "mental")),
            w.get("alone") == (False if 7 in [b[s] for s in ("risk", "skill", "mental")] else True if all(b[s] for s in ("risk", "skill", "mental")) else None),
            w.get("spare", []) == [k for k in ("allies", "civilians") if harm.get(k)], w.get("waves") == b["waves"],
            w.get("buy_in") == (b["buy_in"] or None), ("limit" in w) == bool(b["deadline"]), ("part" in w) == bool(b["partial_pay"]),
            ("people" in w.get("sides", {})) == bool(spawn.get("people")), lists == raw,
            ("guard" in w.get("sides", {})) == bool(groups & FRIENDS), "fight" not in w.get("sides", {}) or bool(groups - FRIENDS - {""}),
            ("taken" in w) == bool(board), ("guild_rep" in w) == bool(guild.get("rep")), ("guild_rank" in w) == bool(guild.get("rank")),
            ("crime" in w) == bool(b["crimestat"] and b["crimestat"][0]), ("class" in w) == (b["tier"] is not None)))
    pools = {}

    def test_the_names_of_friends(self):
        """The groups a player guards, each by its whole name, are all in the records, and no other group of them is taken for one."""
        names = {(g["name"] or "").strip() for e in self.bri["encounters"].values() for g in e.get("groups") or () if g["ships"] != [0, 0]}
        self.assertEqual({n for n in names if C.FRIEND.fullmatch(n)}, FRIENDS)
        self.assertEqual({n for n in names if not (C.FRIEND.fullmatch(n) or C.THING.fullmatch(n) or C.FOE.search(n))},
                         {"", "CaterpillarToBoard", "Probe 1", "Probe 2", "Probe 3", "Hijacked890J", "2 x Medium Difficulty", "FakeShip",
                          "Survey_Vehicle", "Support1", "Support2"} & names, "a new group's name: read its records and give it a side, or leave it here")

    def test_the_blueprints_page_has_every_id(self):
        """Every id beside a name is a row of /blueprints, where that page is built; no page, no ids, and all else the same."""
        page = pages.SECTIONS.get("blueprints")
        if page is None:
            self.assertEqual({n[1] for n in self.data["names"]}, {None})
            return
        there = {r["id"]: r["name"] for r in pages.data_of(page)["rows"]}
        for name, i in self.data["names"]:
            self.assertIn(i, there, name)
            self.assertTrue(name.startswith(there[i]) or there[i].split()[0] in name, "%s is not %s" % (name, there[i]))

    def test_the_counts_beside_the_choices(self):
        every = lambda r, k: {json.dumps(w[k]) for w in ways(r) if k in w}   # noqa: E731
        for k in self.data["kinds"]:
            mine = [r for r in self.data["rows"] if json.dumps(k["kind"]) in every(r, "kind")]
            self.assertEqual(k["n"], len(mine))
            self.assertEqual({j["name"]: j["n"] for j in k["jobs"]}, {j["name"]: sum(json.dumps(j["name"]) in every(r, "job") for r in mine) for j in k["jobs"]})
        self.assertEqual([g["name"] for g in self.data["givers"]], sorted((g["name"] for g in self.data["givers"]), key=str.casefold))
        for i, g in enumerate(self.data["givers"]):
            mine = [r for r in self.data["rows"] if r.get("giver") == i]
            self.assertEqual((g["n"], g["bp"]), (len(mine), sum(bool(every(r, "blueprints")) for r in mine)))
            laws = set().union(*(every(r, "law") for r in mine))
            self.assertEqual(g.get("law"), json.loads(laws.pop()) if len(laws) == 1 else None)


@unittest.skipUnless(table("contracts.json")["_meta"]["change"] == BUILD["change"], "figures of another build")
class ThisBuild(unittest.TestCase):
    def test_the_figures(self):
        d = pages.data_of(pages.SECTIONS["contracts"])
        n = lambda k: sum(any(k in w for w in ways(r)) for r in d["rows"])   # noqa: E731
        self.assertEqual(d["counts"], {"contracts": 2615, "nameless": 21, "rows": 1031, "titles": 1027})
        self.assertEqual((n("blueprints"), len(d["lists"]), len(d["givers"]), sum("giver" not in r for r in d["rows"])), (340, 152, 30, 94))
        self.assertEqual([(k["name"], k["n"], len(k["jobs"])) for k in d["kinds"]],
                         [("Combat", 472, 22), ("Cargo", 266, 9), ("Mining", 48, 2), ("Salvage", 23, 2), ("Other work", 230, 10)])
        self.assertEqual(sum("ways" in r for r in d["rows"]), 367)
        self.assertEqual(sum(any(w.get("alone") is False for w in ways(r)) for r in d["rows"]), 35)
        self.assertEqual((n("rank"), n("rep"), n("spare"), n("own"), n("taken"), sum("pay" in r for r in d["rows"])), (666, 648, 41, 57, 244, 27))
        self.assertEqual([sum(any(s in w.get("sides", {}) for w in ways(r)) for r in d["rows"]) for s in ("fight", "guard", "also", "people")], [320, 106, 54, 100])
        self.assertEqual(sorted((x["of"], len(x["names"])) for x in d["lists"] if x["of"] != len(x["names"])), [(11, 10), (12, 11)])

    def test_a_few_rows(self):
        d = pages.data_of(pages.SECTIONS["contracts"])
        by = {r["id"]: r for r in d["rows"]}
        r = by["chase-down"]
        self.assertEqual((r["title"], r["rank"], r["risk"]["at"], r["how"]), ("Chase Down {a name}", "Contractor or higher", 3, "On foot"))
        self.assertEqual({i for i in by if i.startswith("track-down")}, {"track-down-eckhart-security", "track-down-foxwell-enforcement"})
        six = by["verified-bounty-high-risk-target"]
        self.assertEqual((len(six["ways"]), sum("blueprints" in w for w in six["ways"])), (6, 4))
        self.assertIs(by["a-troublesome-task"]["alone"], False)


# ---------------------------------------------------------------- an invented game

def made(**contracts):
    """(contracts.json, briefs.json, blueprints.json) with these contracts: name=(a contracts.json row, a briefs.json row), each
    over a plain one."""
    meta = {"build": "9.9.9.9", "change": "1"}
    con = {"_meta": meta, "contracts": {}, "offered": {}}
    bri = {"_meta": meta, "contracts": {}, "families": {
        "a": {"ladder": "ladder", "lawful": True}, "b": {"ladder": None, "lawful": None}}, "shapes": {"hunt": "Hunt", "haul": "Haul", "other": "Other"},
        "ladders": {"ladder": {"name": "Ladder", "ranks": ["Not Eligible", "Neutral", "Junior", "Senior", "Chief"]}},
        "scales": {"risk": ["Safe and sound zzzz", "Barely even breaking a sweat", "Minimal danger FPS NOT ship action", "Ship could get damaged Could lose cargo",
                            "Player might die Ship could explode", "Player likely to die Ship too", "Without help Player and Ship die", "No content like this yet"],
                   "skill": ["Hands free gaming"] * 8, "mental": ["AFK gaming"] * 8, "knowledge": []},
        "sites": {"s1": {"where": "open", "own": {"not_hostile": True}}, "s2": {"where": "indoors", "own": None}},
        "encounters": {}, "boards": {}, "guilds": {}}
    for name, (c, b) in contracts.items():
        c = dict(c)
        if "offered" in c:
            con["offered"][name] = c.pop("offered")
        con["contracts"][name] = {"view": "combat", "setting": "foot", "giver": "Red Lines", "title": "A Hunt", **c}
        bri["contracts"][name] = {"family": "a", "shape": "hunt", "system": None, "rank": None, "encounter": None, "sites": None, "blueprints": None, **b}
    pool = lambda n, *pools: {"key": n.lower(), "name": n, "pools": list(pools)}      # noqa: E731
    return con, bri, {"_meta": meta, "rows": [pool("Rifle", "P1"), pool("Coat", "P1", "P2"), pool("Boots", "P2")]}


def build(tables, ids=None):
    class Ref:
        pass
    with tempfile.TemporaryDirectory() as tmp:
        for name, t in zip(("contracts", "briefs", "blueprints"), tables):
            (Path(tmp) / (name + ".json")).write_text(json.dumps(t), encoding="utf-8")
        ref = Ref()
        ref.folder = Path(tmp)
        ref.guild = ref.boards = lambda *a: None
        was, C.blueprint_ids = C.blueprint_ids, lambda ref: ids or {}
        try:
            return C.data(ref, None)
        finally:
            C.blueprint_ids = was


class Invented(unittest.TestCase):
    maxDiff = None

    def rows(self, ids=None, **contracts):
        return build(made(**contracts), ids)["rows"]

    def test_one_fact_that_differs(self):
        """Two contracts of a title: what they share stands on the row, what differs in two ways, the lower rank first."""
        r, = self.rows(x=({}, {"rank": [3, None], "risk": 2}), y=({}, {"rank": [2, 3], "risk": 2}))
        self.assertEqual(r, {"id": "a-hunt", "title": "A Hunt", "giver": 0, "job": "Hunt", "kind": "combat", "how": "On foot", "law": "Lawful",
                             "risk": {"at": 2, "says": "Barely even breaking a sweat"},
                             "ways": [{"rank": "Junior to Senior", "step": 2}, {"rank": "Senior or higher", "step": 3}]})
        self.assertNotIn("ways", self.rows(x=({}, {"rep": 5}), y=({}, {"rep": 5}))[0], "the same twice is one way")

    def test_a_fact_one_of_them_does_not_know(self):
        """It is not said of the title: it stands with the way that has it, and the other has no such key."""
        r, = self.rows(x=({}, {"rep": 100, "waves": 2}), y=({}, {"waves": 2}))
        self.assertEqual((r["waves"], "rep" in r, r["ways"]), (2, False, [{"rep": 100}, {}]))
        bare, = self.rows(x=({"giver": None, "setting": None, "view": "mission"}, {"family": "b"}))
        self.assertEqual(bare, {"id": "a-hunt", "title": "A Hunt", "job": "Hunt", "kind": "mission"})

    def test_the_ranks_words(self):
        for r, want in (([1, None], "Any rank"), ([0, 4], "Any rank"), ([2, None], "Junior or higher"), ([2, 4], "Junior or higher"),
                        ([2, 3], "Junior to Senior"), ([3, 3], "Senior only"), ([None, 3], None), (None, None), ([9, 9], None)):
            self.assertEqual(self.rows(x=({}, {"rank": r}))[0].get("rank"), want, r)
        self.assertNotIn("rank", self.rows(x=({}, {"rank": [2, 3], "family": "b"}))[0], "no ladder, no word for a step")

    def test_not_for_one_player(self):
        steps = {"risk": 7, "skill": 3, "mental": 3}
        self.assertEqual([self.rows(x=({}, s))[0].get("alone") for s in (steps, {**steps, "risk": 6}, {"skill": 7}, {"risk": 2})], [False, True, False, None])
        self.assertNotIn("risk", self.rows(x=({}, {"risk": 8}))[0], "the eighth step says there is nothing of the kind")

    def sides(self, *groups, people=None):
        tables = made(x=({}, {"encounter": "e"}))
        tables[1]["encounters"]["e"] = {"groups": [{"name": n, "ships": s, "faction": f, "class": c} for n, s, f, c in groups], "people": people}
        return build(tables)["rows"][0].get("sides")

    def test_friend_and_foe(self):
        """By the group's name alone: one nobody knows is `also` there; a friend among them is guarded, whatever its faction."""
        self.assertEqual(self.sides(("Wave1", [1, 2], ["Outlaw"], ["Easy", "Hard"]), ("ShipToDefend", [1, 1], ["Civilian"], ["Super"]), ("Support1", [1, 1], ["Navy"], None)),
                         {"fight": ["Outlaw"], "guard": ["Civilian"], "also": ["Navy"], "ships": "Easy to Hard"})
        self.assertEqual(self.sides(("Allies", [2, 2], ["Outlaw"], None)), {"guard": ["Outlaw"]})
        self.assertEqual(self.sides(("Brand New Word", [1, 1], ["Navy"], ["Hard"])), {"also": ["Navy"]})
        self.assertEqual(self.sides(("Allies and Targets", [1, 1], ["Navy"], None)), {"fight": ["Navy"]}, "only a friend's whole name makes a friend")
        self.assertEqual(self.sides(("", [1, 1], None, None)), {"also": ["?"]})
        self.assertEqual(self.sides(("Wave1", [1, 1], ["Outlaw"], None), ("", [1, 1], ["Outlaw"], None)), {"fight": ["Outlaw"]}, "said once")
        self.assertIsNone(self.sides(("Wave1", [0, 0], ["Outlaw"], None)), "a group with no ship in it")
        self.assertIsNone(self.sides(("SalvageableShip", [1, 1], ["Navy"], None)), "a wreck is no side")
        self.assertEqual(self.sides(people={"most": None, "factions": []}), {"people": {}}, "somebody is there, and nothing said of them")
        self.assertEqual(self.sides(people={"most": 10, "factions": ["Outlaw"]}), {"people": {"most": 10, "who": ["Outlaw"]}})

    def test_the_sites(self):
        self.assertEqual([self.rows(x=({}, {"sites": s}))[0].get("site") for s in (["s1"], ["s1", "s2"], ["s9"], None)], ["In the open", "Indoors or in the open", None, None])
        self.assertEqual([self.rows(x=({}, {"sites": s}))[0].get("own") for s in (["s1", "s2"], ["s2"], None)], [True, None, None])

    def test_lists_of_blueprints(self):
        """One that a player cannot craft is no promise and is left out; one with fewer names than its size keeps both numbers;
        a chance stays; one with more names than its size is a mistake and stops the build."""
        b = lambda *e: {"blueprints": [{"pool": p, "size": n, "chance": c} for p, n, c in e]}      # noqa: E731
        d = build(made(x=({}, b(("P1", 2, 1), ("P2", 3, 0.25), ("Gone", 1, 1))), y=({"title": "Other"}, b(("Gone", 1, 1)))), {"rifle": "a-rifle"})
        self.assertEqual(d["names"], [["Coat", None], ["Rifle", "a-rifle"], ["Boots", None]])
        self.assertEqual(d["lists"], [{"of": 2, "names": [0, 1]}, {"of": 3, "names": [2, 0]}])
        self.assertEqual([r.get("blueprints") for r in d["rows"]], [[[0, 1], [1, 0.25]], None])
        with self.assertRaisesRegex(ValueError, "P1 holds 2 blueprints and the contract says 1"):
            self.rows(x=({}, b(("P1", 1, 1))))

    def test_titles(self):
        """Filled ones make a row each; a gap is a word in braces; the company stands in an id two companies would share."""
        d = build(made(a=({"title": "~mission(X)", "filled": ["Easy Run to ~mission(Destination)", "Hard Run to ~mission(Location|Address)"]}, {}),
                       b=({"title": None}, {}), c=({"giver": "Blue Sky"}, {}), d=({}, {}), e=({"title": "A  Hunt\\nThere"}, {}),
                       f=({"title": "A Hunt!", "giver": None}, {}), g=({"title": "~mission(TargetName) Runs"}, {})))
        self.assertEqual([(r["id"], r["title"]) for r in d["rows"]], [
            ("a-hunt-blue-sky", "A Hunt"), ("a-hunt-red-lines", "A Hunt"), ("a-hunt-there", "A Hunt There"), ("a-hunt", "A Hunt!"),
            ("easy-run-to", "Easy Run to {a place}"), ("hard-run-to", "Hard Run to {a place}"), ("runs", "{a name} Runs")])
        self.assertEqual((d["counts"]["contracts"], d["counts"]["nameless"]), (7, 1))
        self.assertEqual([r["id"] for r in self.rows(a=({"title": "On {}".format("~mission(Location)")}, {}), b=({"title": "On ~mission(TargetName)"}, {}))], ["on", "on-2"])

    def test_a_sub_contract_with_its_own_title(self):
        """It stands in a row of its own, with its parent's facts, and not in its parent's."""
        rows = self.rows(run=({"title": "~mission(X)", "filled": ["Big Run"], "offered": ["Nyx"]}, {"rep": 5}),
                         run_0=({"title": "Night Run", "sub_of": "run", "offered": ["Nyx"]}, {"rep": 5, "sub_of": "run"}),
                         run_1=({"title": "~mission(X)", "filled": ["Big Run"], "sub_of": "run", "offered": ["Nyx"]}, {"rep": 5, "sub_of": "run"}))
        self.assertEqual([(r["title"], r["rep"], r["places"], "ways" in r) for r in rows], [("Big Run", 5, ["Nyx"], False), ("Night Run", 5, ["Nyx"], False)])

    def test_figures_as_spans(self):
        """The pay is a span and the goods are summed over the title; neither makes a way."""
        haul = lambda n, **more: {"haul": {"max_box_scu": n, "orders_more": 0, "orders": [{"what": w, "min_scu": 5, "max_scu": n} for w in ("Tin", "Salt", "Gold")]}, **more}   # noqa: E731
        r, = self.rows(x=({}, haul(8, pay=1000)), y=({}, haul(16, pay=4000)), z=({}, {}))
        self.assertEqual(r["pay"], [1000, 4000])
        self.assertEqual(r["goods"], {"kinds": 6, "what": ["Gold 5 to 16 SCU", "Gold 5 to 8 SCU", "Salt 5 to 16 SCU", "Salt 5 to 8 SCU"], "more": 2, "box": 16})
        self.assertNotIn("ways", r)
        one, = self.rows(x=({}, {"haul": {"max_box_scu": None, "orders": [{"what": None, "min_count": 1, "max_count": 1}, {"what": "Pearl", "min_count": 3, "max_count": 5}, {"what": "Ore"}]}}))
        self.assertEqual(one["goods"], {"what": ["1 item", "3 to 5 Pearl", "Ore"]})

    def test_where(self):
        r, = self.rows(x=({"offered": ["Pyro B: Pyro 3"]}, {"system": "Nyx"}))
        self.assertEqual((r["places"], r["in"], r["job_in"]), (["Pyro B: Pyro 3"], ["Nyx", "Pyro"], "Nyx"))
        r, = self.rows(x=({}, {"system": "Nyx"}))
        self.assertEqual((r["places"], r["in"], "job_in" in r), (["Nyx"], ["Nyx"], False))
        r, = self.rows(x=({}, {"system": "Pyro"}))
        self.assertEqual((r["in"], "places" in r, "job_in" in r), (["Pyro"], False, False), "the record names a system and no place: nothing is said of where it is offered")

    def test_what_stops_a_build(self):
        """What the page has no word for stops it, by name; nothing is shown as the record spells it."""
        for what, c, b in (("'Danger'", {"title": "~mission(Danger) Job"}, {}), ("a brace in the title 'A {b} c'", {"title": "A {b} c"}, {}),
                           ("the job 'dance'", {}, {"shape": "dance"}), ("the kind 'race'", {"view": "race"}, {}), ("the setting 'boat'", {"setting": "boat"}, {}),
                           ("'Terra'", {}, {"system": "Terra"}), ("the class 'Odd'", {}, {"tier": "Odd"}), ("for none", {"title": "~mission(TargetName)"}, {})):
            with self.subTest(what), self.assertRaisesRegex(ValueError, re.escape(what)):
                self.rows(x=(c, b))
        tables = made(x=({}, {"risk": 2}))
        tables[1]["scales"]["risk"][1] = "A new word"
        with self.assertRaisesRegex(ValueError, "step 2 of risk, 'a new word'"):
            build(tables)
        tables = made(x=({}, {}))
        tables[2]["_meta"] = {"build": "9.9.9.9", "change": "2"}
        with self.assertRaisesRegex(ValueError, "different builds"):
            build(copy.deepcopy(tables))


if __name__ == "__main__":
    unittest.main()
