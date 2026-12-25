"""The page /contracts: what a contract asks, who is there and what it gives, by its title (tools/pages.py builds it).

A row is a title from one company, as the mobiGlas shows it; the game's files have a contract per place, rank and size behind it.
What is equal in all contracts of a row stands on the row, what differs in its `ways`, each different way once (plan T1170).
Read: contracts.json, briefs.json and blueprints.json alone. A fact the files do not give is no key: never null, never a guess."""
import importlib.util
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

ORDER = 4
NAME = "Contracts"
TITLE = "Contracts by their title · Star Citizen"
DESCRIPTION = ("Type the title of a Star Citizen contract: whether one player can do it, who is hostile, the rank it asks, the standing "
               "and the blueprints it gives.")
LINE = "What a contract asks and what it gives, by its title."
PARTS = ("kit",)
ICONS = ("bp", "crew", "doc", "down", "find", "hand", "pin", "plus", "warn", "x")
OLD = "contracts and what they give may have changed until this page is updated"
NOTES = ("What a contract pays is set by the game's servers and is not in its files; where the files name a sum, it is shown.",
         "The files list every contract of this version. Which of them you are offered depends on where you are, your rank and the day.")
CREDITS = ()

SYSTEMS = ("Stanton", "Pyro", "Nyx")
KINDS = (("combat", "Combat"), ("cargo", "Cargo"), ("mining", "Mining"), ("salvage", "Salvage"), ("mission", "Other work"))
HOW = {"ship": "In a ship", "foot": "On foot", "vehicle": "In a vehicle"}
TOKEN = re.compile(r"~mission\(([^)|]*)(?:\|[^)]*)?\)")
GAPS = {"TargetName": "a name", "Location": "a place", "Destination": "a place", "Ship": "a ship", "Objects": "what to guard",
        "ClaimNumber": "a number"}                              # a title's token that the server fills, in a word
# A ship group's role by the name the record gives it. One of no known role stands under `also`: a friend is never called hostile.
FRIEND = re.compile(r"(\d\w\w )?ShipToDefend|FriendlyProbe|Allies|EscortShip|RecipientShip")
THING = re.compile(r"SalvageableShip|ShipToBoard")              # what the job is about, no side of a fight
FOE = re.compile(r"wave|enem|target|ace\s?pilot|defenders|reinforcement|attack|heist|hostile|ambush", re.I)
# What the game's makers wrote at each step of a scale; the record has the same words without their commas and periods.
SAYS = (
    "Safe and sound, zzzz", "Barely even breaking a sweat", "Minimal danger, FPS, not ship action", "Ship could get damaged, could lose cargo",
    "Player might die, ship could explode", "Player likely to die, ship too", "Without help, player and ship die",
    "Hands free gaming", "Zero risk of action", "Easy PvE only action", "Normal PvE only action", "Hard PvE or Easy PvP action",
    "Multiplayer PvE or Expert PvP action", "PvE, PvP, large group action, eg warzone",
    "AFK gaming", "Requires minimal thought", "Routine light work", "Moments of concentration required", "Like spinning 10 plates at once",
    "Extremely hard to manage alone", "Insane complexity, not soloable")
STEPS = 7                                                       # of a scale; an eighth reads "No content like this yet"
SCALES = ("risk", "skill", "mental")
SPANS = ("pay", "goods")                                        # they differ on nearly every haul: a span or a sum, never a way


def clean(text):
    return re.sub(r"\s+", " ", text.replace("\\n", " ")).strip()


def ident(name):
    """A name for the address: the rule of the blueprints' page (blueprints.py `ident`), because the two link by it."""
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", name.lower().replace('"', "")).encode("ascii", "ignore").decode()).strip("-")


def known(words, key, what):
    if key not in words:
        raise ValueError("contracts: no word for the %s %r" % (what, key))
    return words[key]


def upper(text):
    return text[0].upper() + text[1:]


def title_of(raw):
    """A title as it is read, a gap in braces where the server puts a word: "Chase Down {a name}"."""
    text = clean(raw)
    if "{" in text or "}" in text:
        raise ValueError("contracts: a brace in the title %r" % raw)
    return clean(TOKEN.sub(lambda m: "{%s}" % known(GAPS, m.group(1), "token of the title %r," % raw), text))


def span(lo, hi):
    return "{:,.0f}".format(lo) if hi is None or lo == hi else "{:,.0f} to {:,.0f}".format(lo, hi)


def bare(facts):
    """The facts that are there: a fact not known has no key."""
    return {k: v for k, v in facts.items() if v is not None and v != [] and v != {}}


def blueprint_ids(ref):
    """{a blueprint's key: its row on the page /blueprints}, by that page's own file; {} where it is not built."""
    path = Path(__file__).with_name("blueprints.py")
    if not path.is_file():
        return {}
    spec = importlib.util.spec_from_file_location("alone_blueprints_ids", path)
    page = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(page)
    return page.ids(ref) if hasattr(page, "ids") else {}


class Facts:
    """What the tables say of one contract, in words."""

    def __init__(self, ref, contracts, briefs, blueprints, ids):
        self.ref, self.contracts, self.offered = ref, contracts["contracts"], contracts["offered"]
        self.briefs, self.rows = briefs, briefs["contracts"]
        self.says = {re.sub(r"[^a-z0-9]+", " ", t.lower()).strip(): t for t in SAYS}
        self.names, self.lists, self.pools = [], [], {}
        for b in blueprints["rows"]:
            for pool in b["pools"]:
                self.pools.setdefault(pool, []).append([clean(b["name"]), ids.get(b["key"])])

    def of(self, name):
        """The facts of one contract; `step` is the lowest rank's place on its ladder, for the order."""
        from scdash import catalogs, taken
        from scdash.pickgroups import TIER_WORDS
        c, b = self.contracts[name], self.rows[name]
        family, system, at = self.briefs["families"][b["family"]], b.get("system"), {"guild": b.get("guild"), "board": b.get("board")}
        if system is not None and system not in SYSTEMS:
            raise ValueError("contracts: %s is in the system %r, which this page does not know" % (name, system))
        places = self.offered.get(name) or ([system] if system == "Nyx" else [])      # a contract that names no place: in Nyx it is offered there; of another system `in` alone says it
        rank, step = self.rank(b, family)
        steps = [b.get(s) for s in SCALES]
        harm, crime = b.get("do_not_harm") or {}, b.get("crimestat")
        facts = {
            "job": known(self.briefs["shapes"], b["shape"], "job"), "kind": known(dict(KINDS), c["view"], "kind") and c["view"],
            "how": c.get("setting") and known(HOW, c["setting"], "setting"), "law": catalogs.LAW_WORDS.get(family.get("lawful")),
            "places": places, "in": sorted({s for s in SYSTEMS if any(s in p for p in places)} | ({system} if system else set())),
            "job_in": system if places and system and not any(system in p for p in places) else None,
            "taken": taken.taken_text(at, self.ref), "rank": rank, "step": step, "guild_rank": taken.guild_needs(at, self.ref),
            "rep": b.get("rep") or None, "guild_rep": taken.guild_rep(at, self.ref),
            "crime": "%d to %d" % tuple(crime) if crime and crime[0] else None,
            "class": b.get("tier") and known(TIER_WORDS, b["tier"], "class"),
            "alone": False if STEPS in steps else True if all(steps) else None,
            "sides": self.sides(b.get("encounter")), "waves": b.get("waves"),
            "spare": [w for w in ("allies", "civilians") if harm.get(w)], "site": self.site(b), "own": self.own_people(b),
            "part": True if b.get("partial_pay") else None, "limit": True if b.get("deadline") else None,
            "blueprints": self.blueprints(b), "buy_in": b.get("buy_in") or None, "pay": b.get("pay") or None, "goods": self.goods(b)}
        facts.update({s: self.scale(s, b.get(s)) for s in SCALES})
        return bare(facts)

    def rank(self, b, family):
        """("Contractor or higher", its step), or "Any rank", "Contractor only", "Contractor to Sr. Contractor"; (None, None) with none."""
        ranks = (self.briefs["ladders"].get(family.get("ladder") or "") or {}).get("ranks") or []
        r = b.get("rank")
        if not r or r[0] is None or not 0 <= r[0] < len(ranks):
            return None, None
        lo, hi, first = r[0], len(ranks) - 1 if r[1] is None else r[1], 1 if ranks[0] == "Not Eligible" else 0
        if hi >= len(ranks) - 1:
            return "Any rank" if lo <= first else ranks[lo] + " or higher", lo
        return ranks[lo] + " only" if lo == hi else "%s to %s" % (ranks[lo], ranks[hi]), lo

    def scale(self, name, step):
        if not step or step > STEPS:
            return None
        said = re.sub(r"[^a-z0-9]+", " ", self.briefs["scales"][name][step - 1].lower()).strip()
        return {"at": step, "says": known(self.says, said, "step %d of %s," % (step, name))}

    def sides(self, key):
        """Who flies in it, by the record's own group names, and who stands on the ground. "?": of a side the record does not name."""
        from scdash import catalogs
        e = self.briefs["encounters"].get(key) if key else None
        if not e:
            return None
        who, classes = {"fight": set(), "guard": set(), "also": set()}, []
        for g in e.get("groups") or []:
            name = (g.get("name") or "").strip()
            if catalogs._no_ships(g) or THING.fullmatch(name):
                continue
            side = "guard" if FRIEND.fullmatch(name) else "fight" if FOE.search(name) else "also"
            who[side] |= {catalogs.faction_words(t) for t in g.get("faction") or []} or {"?"}
            if side == "fight":
                classes += g.get("class") or []
        who["also"] -= who["fight"]
        if who["fight"] - {"?"}:
            who["also"].discard("?")
        out = {side: sorted(names - {"?"}) or ["?"] for side, names in who.items() if names}
        out["ships"] = catalogs._classes_text(classes)
        people = e.get("people")
        if people:
            out["people"] = bare({"most": people.get("most"), "who": sorted({catalogs.faction_words(t) for t in people.get("factions") or []})})
        return {k: v for k, v in out.items() if v is not None}     # people with nothing said of them stay: somebody is there

    def site(self, b):
        """Where the fight on foot is: "Partly indoors", or "Indoors or in the open" when its sites differ."""
        sites = self.briefs["sites"]
        found = [sites[s].get("where") for s in b.get("sites") or [] if s in sites] or [(b.get("board") or {}).get("where")]
        words = [w for k, w in (("indoors", "indoors"), ("mixed", "partly indoors"), ("open", "in the open")) if k in found]
        return upper(" or ".join(words)) if words else None

    def own_people(self, b):
        """True where the people at a site it may pick are not hostile by default: not to be shot first."""
        own = [(self.briefs["sites"].get(s) or {}).get("own") or {} for s in b.get("sites") or []]
        return True if any(o.get("not_hostile") is True for o in own) else None

    def goods(self, b):
        """What is hauled or handed in: {what: up to 4 lines "Hydrogen 2,816 to 4,608 SCU", more: how many beside, box: the largest}."""
        haul, lines = b.get("haul"), []
        for o in (haul or {}).get("orders") or []:
            what, line = clean(o["what"]) if o.get("what") else None, None
            if o.get("min_scu") is not None:
                line = " ".join(x for x in (what, span(o["min_scu"], o.get("max_scu")) + " SCU") if x)
            elif o.get("min_count") is not None:
                n = span(o["min_count"], o.get("max_count"))
                line = "%s %s" % (n, what or ("item" if n == "1" else "items"))
            else:
                line = what
            if line and line not in lines:
                lines.append(line)
        more = max(0, len(lines) - 4) + ((haul or {}).get("orders_more") or 0)
        return bare({"what": lines[:4], "more": more or None, "box": (haul or {}).get("max_box_scu") or None}) or None

    def blueprints(self, b):
        """[[a list of `lists`, the chance]]: the contract gives one of that list, so often of 1."""
        out = []
        for e in b.get("blueprints") or []:
            names = sorted(self.pools.get(e["pool"], []), key=lambda n: (n[0].casefold(), n[1] or ""))
            if not e.get("chance") or not names:               # a mission's own item, which no player crafts: nothing to promise
                continue
            if len(names) > e["size"]:
                raise ValueError("contracts: %s holds %d blueprints and the contract says %d" % (e["pool"], len(names), e["size"]))
            entry = [place_in(self.lists, {"of": e["size"], "names": [place_in(self.names, n) for n in names]}), e["chance"]]
            if entry not in out:                                # fewer names than `of`: one of them no player table names
                out.append(entry)
        return out


def place_in(items, item):
    if item not in items:
        items.append(item)
    return items.index(item)


def titles_of(contract):
    return sorted({title_of(t) for t in contract.get("filled") or ([contract["title"]] if contract.get("title") else [])})


def together(facts):
    """One row's facts out of its contracts': what all share, `pay` as a span, `goods` as a sum, and the `ways` that differ,
    the lowest rank first. A fact one contract lacks is not shared: it stands with the ways that have it."""
    row, ways = {}, []
    pays, goods = sorted(f["pay"] for f in facts if "pay" in f), [f["goods"] for f in facts if "goods" in f]
    for f in facts:
        way = {k: v for k, v in f.items() if k not in SPANS}
        if way not in ways:
            ways.append(way)
    for k in [k for k in ways[0] if all(k in w and w[k] == ways[0][k] for w in ways)]:
        row[k] = ways[0][k]
        for w in ways:
            del w[k]
    if pays:
        row["pay"] = [pays[0], pays[-1]]
    if goods:
        what = sorted({line for g in goods for line in g.get("what", [])})
        row["goods"] = goods[0] if len(goods) == len(facts) and all(g == goods[0] for g in goods) else bare({
            "kinds": len(what) or None, "what": what[:4], "more": max(0, len(what) - 4) or None, "box": max(g.get("box") or 0 for g in goods) or None})
    if len(ways) > 1:
        row["ways"] = sorted(ways, key=lambda w: (w.get("step") or 0, str(w.get("places")), json.dumps(w, sort_keys=True)))
    return row


def every(row, name):
    """Every value a fact has in a row, on it or in its ways."""
    return [row[name]] if name in row else [w[name] for w in row.get("ways", ()) if name in w]


def rows_of(facts, contracts):
    """(the rows A to Z, who gives them). A contract with three titles stands in three rows; one without a title in none."""
    groups = {}
    for name in sorted(contracts):
        for title in titles_of(contracts[name]):
            groups.setdefault((title, contracts[name].get("giver")), []).append(facts.of(name))
    givers = sorted({g for _, g in groups if g}, key=lambda g: (g.casefold(), g))
    shared = Counter(title for title, _ in groups)              # a title two companies have: the company stands in its id
    rows, used = [], Counter()
    for (title, giver), found in sorted(groups.items(), key=lambda x: (x[0][0].casefold(), x[0][0], x[0][1] or "")):
        name = ident(re.sub(r"\{[^}]*\}", " ", title)) + ("-" + ident(giver) if giver and shared[title] > 1 else "")
        used[name] += 1
        row = {"id": name if used[name] == 1 else "%s-%d" % (name, used[name]), "title": title}
        if giver:
            row["giver"] = givers.index(giver)
        rows.append({**row, **together(found)})
    seen = Counter(r["id"] for r in rows)
    twice = [i for i, n in seen.items() if n > 1 or not i]
    if twice:
        raise ValueError("contracts: the address %r stands for two titles, or for none" % twice[0])
    return rows, givers


def data(ref, names):
    contracts, briefs, blueprints = (json.loads((ref.folder / n).read_text(encoding="utf-8")) for n in ("contracts.json", "briefs.json", "blueprints.json"))
    builds = {(t["_meta"]["build"], t["_meta"]["change"]) for t in (contracts, briefs, blueprints)}
    if len(builds) > 1:
        raise ValueError("contracts: the tables are of different builds, %s: make all of one game" % sorted(builds))
    facts = Facts(ref, contracts, briefs, blueprints, blueprint_ids(ref))
    rows, givers = rows_of(facts, facts.contracts)
    kinds, companies = [], []
    for kind, word in KINDS:
        mine = [r for r in rows if kind in every(r, "kind")]
        jobs = Counter(j for r in mine for j in set(every(r, "job")))
        kinds.append({"id": ident(word), "kind": kind, "name": word, "n": len(mine),
                      "jobs": [{"id": ident(j), "name": j, "n": n} for j, n in sorted(jobs.items(), key=lambda x: (-x[1], x[0]))]})
    for i, giver in enumerate(givers):
        mine = [r for r in rows if r.get("giver") == i]
        laws = {law for r in mine for law in every(r, "law")}
        companies.append(bare({"id": ident(giver), "name": giver, "n": len(mine), "bp": sum(bool(every(r, "blueprints")) for r in mine),
                               "law": min(laws) if len(laws) == 1 else None,
                               "in": sorted({s for r in mine for v in every(r, "in") for s in v}),
                               "kinds": [word for kind, word in KINDS if any(kind in every(r, "kind") for r in mine)]}))
    version, change = builds.pop()
    return {"schema": 1, "build": {"version": version, "change": change},
            "counts": {"contracts": len(facts.contracts), "nameless": sum(not titles_of(c) for c in facts.contracts.values()),
                       "rows": len(rows), "titles": len({r["title"] for r in rows})},
            "kinds": kinds, "givers": companies, "names": facts.names, "lists": facts.lists, "rows": rows}
