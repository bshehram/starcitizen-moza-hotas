"""The page /blueprints: what every blueprint takes to craft, and which jobs give it (tools/pages.py builds it).

A row of the page is a model with its finishes: the blueprints of one name, kind, part, size, craft time and recipe. A job line
is made from the very contracts that give a list the blueprint is on, never from their family's sums; what the records do not
say is null, or left out of a list. Made from dashboard/reference/blueprints.json and briefs.json alone."""
import collections
import json
import re
import unicodedata

ORDER = 3
NAME = "Blueprints"
TITLE = "Every blueprint: what it takes and who gives it · Star Citizen"
DESCRIPTION = "Every crafting blueprint of Star Citizen: the materials it takes, how long the crafting takes, and which contracts give it."
LINE = "What each blueprint takes to craft, and which jobs give it."
PARTS = ("kit",)
ICONS = ("box", "check", "clock", "doc", "down", "find", "warn", "x")
OLD = "recipes and the jobs that give them may have changed until this page is updated"
NOTES = ()
CREDITS = ()

# The table's kinds in the page's words and order; the parts of each by the slot the game stores (blueprints.json, `slot`).
KINDS = (("armor", "Armor"), ("personal weapons", "Personal weapons"), ("ship components", "Ship parts"), ("ship weapons", "Ship weapons"), ("gadgets", "Gadgets"))
WORN = {"Char_Armor_Helmet": "Helmet", "Char_Armor_Torso": "Core", "Char_Armor_Arms": "Arms", "Char_Armor_Legs": "Legs", "Char_Armor_Backpack": "Backpack",
        "Char_Armor_Undersuit": "Undersuit", "Char_Clothing_Feet": "Clothing", "Char_Clothing_Legs": "Clothing", "Char_Clothing_Torso_0": "Clothing", "Char_Clothing_Torso_1": "Clothing"}
WEIGHT = {"Light": "Light armor", "Medium": "Medium armor", "Heavy": "Heavy armor"}
SLOTS = {
    "personal weapons": {"WeaponAttachment.Magazine": "Magazine", "WeaponAttachment.IronSight": "Sight", "WeaponAttachment.Barrel": "Barrel attachment",
                         "WeaponAttachment.BottomAttachment": "Underbarrel attachment", "WeaponPersonal.Knife": "Knife",
                         "WeaponPersonal.Small": None, "WeaponPersonal.Medium": None, "WeaponPersonal.Large": None},
    "ship components": {"PowerPlant.Power": "Power plant", "Cooler": "Cooler", "Shield": "Shield", "QuantumDrive": "Quantum drive", "Radar.MidRangeRadar": "Radar",
                        "WeaponMining.Gun": "Mining laser", "MiningModifier.Gun": "Mining module", "Container.Cargo": "Ore pod", "TractorBeam": "Tractor beam",
                        "SalvageHead": "Tractor beam", "SalvageModifier": "Scraper module", "DockingCollar.Fuel": "Fuel nozzle"},
    "ship weapons": {"WeaponGun.Gun": None},
    "gadgets": {"Gadget.Gadget": "Mining gadget", "WeaponPersonal.Gadget": "Tool"},
}
# None above: the game's slot says "a gun" and no more, so the last of these words in its name tells which. With none of them: the second word here
NAMED = {"personal weapons": (("Rifle", "Pistol", "SMG", "LMG", "HMG", "Shotgun", "Crossbow", "Launcher"), "Gun"),
         "ship weapons": (("Cannon", "Repeater", "Gatling", "Scattergun"), "Other")}
SETTING = {"ship": "In a ship", "foot": "On foot", "vehicle": "In a vehicle"}
LAW = {True: "Lawful", False: "Unlawful"}


def clean(name):
    """A name as it is said: without the stray \\n and the hard spaces some have in the game's file."""
    return re.sub(r"\s+", " ", name.replace("\\n", " ")).strip()


def ident(name):
    """A name for the address: lower case, accents off, dashes."""
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", name.lower().replace('"', "")).encode("ascii", "ignore").decode()).strip("-")


def part_of(x):
    """(what a blueprint makes: a part of its kind; an armor's weight or None)"""
    kind, slot = x["kind"], x["slot"] or ""
    a, _, b = slot.partition(".")
    if kind == "armor" and a in WORN:
        return WORN[a], WEIGHT.get(b) if a.startswith("Char_Armor_") else None
    if slot not in SLOTS.get(kind, ()):
        raise ValueError("%s (%s): no word for the slot %r of the kind %r" % (x["key"], x["name"], x["slot"], kind))
    if SLOTS[kind][slot]:
        return SLOTS[kind][slot], None
    known, other = NAMED[kind]
    return next((w for w in reversed(re.findall(r"[A-Za-z]+", x["name"])) if w in known), other), None


def model_of(x, part):
    """(the model's name, its finish or ""): what follows an armor's part word, or a personal weapon's words in quotes."""
    name = clean(x["name"])
    if x["kind"] == "armor" and part != "Clothing":
        m = re.match(r"(.*\b%s)\b\s*(.*)$" % part, name)
        return (m[1], m[2]) if m else (name, "")
    m = re.search(r'\s*["“]([^"”]+)["”]', name) if x["kind"] == "personal weapons" else None
    return (clean(name.replace(m[0], " ", 1)), m[1]) if m else (name, "")


def time_of(s):
    return None if s is None else "%d s" % s if s < 60 else "%d min" % (s // 60) if s < 3600 else "%d h %02d min" % (s // 3600, s % 3600 // 60)


def amount_of(n, x):
    if n["unit"] == "SCU":
        return "%g SCU" % n["amount"]
    if n["unit"] == "count":
        return "%g piece%s" % (n["amount"], "" if n["amount"] == 1 else "s")
    raise ValueError("%s (%s): no word for the unit %r" % (x["key"], x["name"], n["unit"]))


def lists_of(briefs):
    """{reward pool: {family: [(a contract that gives from it, its chance, the list's length)]}}. A sub row gives its parent's lists,
    in its own place and at its own rank."""
    out = collections.defaultdict(lambda: collections.defaultdict(list))
    for c in briefs["contracts"].values():
        for e in (briefs["contracts"].get(c.get("sub_of")) or c).get("blueprints") or ():
            if e["chance"] and e["chance"] > 0:
                out[e["pool"]][c["family"]].append((c, e["chance"], e["size"]))
    return out


def job_of(briefs, family, chance, size, contracts):
    """The line of one kind of job of one giver that gives one of `size` blueprints: from its contracts alone."""
    f = briefs["families"][family]
    ranks = briefs["ladders"].get(f.get("ladder") or "", {}).get("ranks") or []
    low = min((c["rank"][0] for c in contracts if c.get("rank")), default=None)
    # a board's contract with no system of its own is in the boards' (briefs.json, `_meta.lookup`)
    where = {c.get("system") or (briefs["boards"]["system"] if c.get("board") else None) for c in contracts} - {None}
    return {"giver": f["giver"], "what": briefs["shapes"].get(f["shape"]), "where": sorted(where), "rank": ranks[low] if low is not None and low < len(ranks) else None,
            "how": SETTING.get(f.get("setting")), "law": LAW.get(f.get("lawful")), "of": size, "chance": chance}


def work(table, briefs):
    """(what the page holds, {a blueprint's key: (its row, its place in the row's `of`)})"""
    lists, words = lists_of(briefs), dict(KINDS)
    rows, needed, giving = {}, collections.Counter(), collections.Counter()
    parts = {k: collections.Counter() for k in words}
    text = lambda v: json.dumps(v, ensure_ascii=False, sort_keys=True)
    for x in table["rows"]:
        if x["kind"] not in words:
            raise ValueError("%s (%s): no word for the kind %r" % (x["key"], x["name"], x["kind"]))
        part, more = part_of(x)
        name, finish = model_of(x, part)
        needs = [{"what": n["ore"] or n["resource"], "amount": amount_of(n, x), "for": n["slot"], "quality": n["min_quality"] if (n["min_quality"] or 0) > 1 else None,
                  "choice": n["alt"]} for n in x["needs"]]
        size = "S%d" % x["size"] if x["kind"].startswith("ship ") and x["size"] is not None else None
        given = collections.defaultdict(list)                       # (family, chance, length) -> its contracts: a family with two lists has two lines
        for pool in x["pools"]:
            for family, got in lists.get(pool, {}).items():
                for c, chance, n in got:
                    given[family, chance, n].append(c)
        jobs = {text(j): j for j in (job_of(briefs, *key, cs) for key, cs in given.items())}
        model = {"name": name, "kind": x["kind"], "part": part, "more": more, "size": size, "time": time_of(x["time_s"]), "needs": needs, "s": x["time_s"] or 0}
        r = rows.setdefault(text(model), {**model, "moves": x["stats"], "of": []})
        r["moves"] = [m for m in r["moves"] if m in x["stats"]]     # what a better material improves in every one of them
        r["of"].append({"finish": finish, "jobs": jobs, "start": x["start"], "key": x["key"]})
        parts[x["kind"]][part] += 1
        needed.update({n["what"] for n in needs})
        giving.update({j["giver"] for j in jobs.values()} - {None})

    # the rows by name. Of two with one name the smaller is first, then the one that has a plain finish, then the quicker one: the
    # first keeps the name as its address, whatever order the table has
    order = lambda o: (o["finish"] != "", o["finish"].lower(), o["key"])
    for r in rows.values():
        r["of"].sort(key=order)
    out = sorted(rows.values(), key=lambda r: (r["name"].lower(), r["size"] or "", order(r["of"][0])[0], r["s"], r["of"][0]["key"]))
    taken = {ident(r["name"]) for r in out}                         # "TS-2" is a name too, and keeps its own
    said = set()
    for r in out:
        base = i = ident(r["name"])
        if i in said:
            i = next(t for t in ("%s-%d" % (base, n) for n in range(2, len(out) + 2)) if t not in taken)
        said.add(i), taken.add(i)
        r["id"] = i
    # every line once, in an order of its own; a finish names its lines by their place: the surest first, then the shortest list
    lines = sorted({t: j for r in out for o in r["of"] for t, j in o["jobs"].items()}.values(), key=lambda j: (-j["chance"], j["of"], j["giver"] or "", j["what"] or "", text(j)))
    at, places = {text(j): n for n, j in enumerate(lines)}, {}
    for r in out:
        for n, o in enumerate(r["of"]):
            o["jobs"] = sorted(at[t] for t in o["jobs"])
            places[o.pop("key")] = (r, n)
    every = [o for r in out for o in r["of"]]
    named = lambda c: [{"id": ident(n), "name": n, "n": c[n]} for n in sorted(c)]
    return {"schema": 1, "build": {"version": table["_meta"]["build"], "change": table["_meta"]["change"]},
            "counts": {"blueprints": len(every), "from_contract": sum(1 for o in every if o["jobs"]), "start": sum(1 for o in every if o["start"])},
            "kinds": [{"id": ident(word), "kind": k, "name": word, "n": sum(parts[k].values()),
                       "parts": [{"id": ident(p), "name": p, "n": n} for p, n in sorted(parts[k].items(), key=lambda t: (-t[1], t[0]))]} for k, word in KINDS],
            "materials": named(needed), "givers": named(giving), "jobs": lines,
            "rows": [{k: r[k] for k in ("id", "name", "kind", "part", "more", "size", "time", "needs", "moves", "of")} for r in out]}, places


def tables(ref):
    table, briefs = (json.loads((ref.folder / f).read_text(encoding="utf-8")) for f in ("blueprints.json", "briefs.json"))
    builds = [(t["_meta"]["build"], t["_meta"]["change"]) for t in (table, briefs)]
    if builds[0] != builds[1]:
        raise ValueError("blueprints.json is of the build %s (%s), briefs.json of %s (%s): make both of one game" % (*builds[0], *builds[1]))
    return table, briefs


def data(ref, names):
    return work(*tables(ref))[0]


def ids(ref):
    """{a blueprint's key in blueprints.json: the address of its row}: for the page of the contracts, whose build reads it."""
    return {key: row["id"] for key, (row, _) in work(*tables(ref))[1].items()}
