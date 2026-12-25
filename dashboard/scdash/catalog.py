"""The catalog (plan T277 §4.4, stage P2; round 5b, stage P2-fix): every ore and every mining spot,
worded for the page's ore table and place chooser, built once per service run and served whole on
`GET /api/catalog`.

`make(ref, names)` builds the answer with `build()` and returns its bytes and `rev`. It opens no file
of its own: every figure comes through the `RefData` the views use, from the tables it reads once per
run, so the table and the cards cannot show two figures for one thing. Where an ore spawns, its share
at each spot, its mode and one rock's reading come from RefData's one index of the slim ore table
(`ore_names`, `ore_spots`, `ore_reading`, `spot_keys`, `spot_info`, `spot_mix`; NP-R51, R52): the index
`ore_pick` judges a pick by and `mining` takes its share from. The places' groups come from each spot's
`planet` and the planets' and moons' orbit order (`spot_info`, `system_planets`, `planet_moons`; stage
PG). The best refinery comes from `RefData.best_refinery`; the best price is the first dated entry of
`RefData.best_prices` (`data/reference/prices.json` when it exists), the rule a Mining card's `sell`
follows with no place known (review T342 F3, T353), so an undated top row does not leave the row's
`sell` null while the card shows a price: `first_dated` over `dated_prices`, the rule's one copy,
which the views take too (review T353 N2, T379; review T379 N4, T387); what an ore crafts comes from
`RefData.crafts` (`reference/crafting.json`). Places are named by the service's `LocationNames`
through `place_text`, which the views name every price-table place by too (review T353 N1, T379), and
the goods catalog (`catalogs.py`) its places (review T379 N4, T387).

Nothing here writes anything or keeps anything between calls. An ore table that judges nothing
(missing, not JSON, or read with `ores` or `spots` not an object that holds something:
`RefData.ore_table_has("ores", "spots")` false) raises `TableError`, and the service answers 503 naming
it. A missing price or crafting table is no error: `sell`, `prices_from` and `crafts` are null. A
damaged entry of the ore table is left out by the index, not raised (`RefData.ore_index_skipped()`
counts them): a spot key or an ore name a page could not send back as it is (an ore's name over 40
characters is left out, never cut: `POST /api/picks/ores` takes it back), a rock row of the wrong shape
or a share out of 0 to 1; a reading that is not a whole number from 1 to 10**9 is no reading.

Every text is cleaned of control, bidirectional and zero-width characters (`words.clean_text`) and
bounded; every figure is a worded string (STATE.md, "Conventions"); every crowd-reported figure
carries its date ("Nov 26"). The answer's shape is in STATE.md ("The endpoints", `GET /api/catalog`).
"""
import hashlib
import re

from . import bestspots
from . import modules
from .names import norm
from .refdata import ORE_KEY_CHARS, SPOT_KEY_CHARS
from .server import json_text
from .words import clean_text, money, number, signed_percent

SCHEMA = 1
ORE_CHARS = ORE_KEY_CHARS   # an ore's name (NP-R8): a longer one is left out by RefData's index, never cut
PLACE_CHARS = 60            # a place's name (NP-R8), and a place in `at` of `refine` and `sell`
TEXT_CHARS = 60             # every other worded text: found_text, crafts.cell, a place's ores, systems
KEY_CHARS = SPOT_KEY_CHARS  # a spot's key (the page sends it back to POST /api/picks/place as it is)
REV_CHARS = 12              # `rev`: this many hex characters of the SHA-256 (the repo's other hashes are 12)
NOT_BUILT = "the catalog is not built yet"

MODE_WORDS = {"ship": "Ship", "vehicle": "ROC", "hand": "Hand"}
TIER_RANK = {"Common": 1, "Uncommon": 2, "Rare": 3, "Epic": 4, "Legendary": 5}
# The systems in the order the design draws them; any other after them, A to Z.
SYSTEM_ORDER = ("Stanton", "Pyro", "Nyx")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class TableError(ValueError):
    """The ore table judges nothing: missing, not JSON, or `ores` or `spots` not an object that holds
    something (`RefData.ore_table_has("ores", "spots")` false)."""


# The zero-width characters (U+200B-200D, the word joiner U+2060, the byte-order mark U+FEFF): they
# show as nothing, so a place key of only them would word a bare "at" (review T379 N3). Taken out
# here, where places and keys are worded, not in `words.clean_text`, which keeps every character a
# page shows as nothing (`words.INVISIBLE_CHARS`, these five among them) so that a player's name
# stays apart from the word beside it (review T387 F1); the name scrubber reads all of them as gap
# characters (`words.GAP`, T391). The class is `words.ZERO_WIDTH_CHARS`, and a test holds the two
# equal (dashboard/tests/test_scrub_gaps.py). Only these five are taken out here: a place or key made
# of the other invisible characters still words as nothing (a stated limit, T391 L3).
_ZERO_WIDTH = re.compile("[\u200b-\u200d\u2060\ufeff]")


def cut(text, n):
    """`text` cleaned of control and bidi characters (`words.clean_text`) and of the zero-width ones
    (`_ZERO_WIDTH`), within `n` characters (an ellipsis where cut); None for anything that is not a
    text, or nothing left."""
    if not isinstance(text, str):
        return None
    text = _ZERO_WIDTH.sub("", clean_text(text)).strip()
    if not text:
        return None
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


def day(d):
    """'2026-11-26' -> 'Nov 26', '2026-11-09' -> 'Nov 9'; None for anything that is not such a date."""
    try:
        y, m, dd = (int(x) for x in d.split("-"))
        if not (1 <= m <= 12 and 1 <= dd <= 31 and y > 0):
            return None
        return "%s %d" % (MONTHS[m - 1], dd)
    except (ValueError, AttributeError, TypeError):
        return None


def found_text(n_spots, systems, pickable):
    """The Found cell as drawn (plan §4.4, round 5): '5 spots · Pyro, Stanton', '1 spot · Stanton', and
    'no spawn record' for a row that cannot be picked."""
    if not pickable:
        return "no spawn record"
    text = "%d spot%s" % (n_spots, "" if n_spots == 1 else "s")
    return cut("%s · %s" % (text, systems) if systems else text, TEXT_CHARS)


def crafts_cell(crafts):
    """The Crafts cell as drawn (plan §4.4, round 5): the count, ' · ', and the name of the kind with
    the most blueprints without its own count: '41 · ship components'. The name is the first entry of
    `RefData.crafts`'s `kinds` ('ship components 22, armor 12, ...': the part before the first ', ',
    without its last word); with `kinds` empty, or a first entry of one word, the count alone."""
    count = crafts.get("count") if isinstance(crafts, dict) else None
    if not isinstance(count, str) or not count:
        return None
    kinds = crafts.get("kinds") if isinstance(crafts.get("kinds"), str) else ""
    first = kinds.split(", ", 1)[0].strip()
    name = first.rsplit(" ", 1)[0].strip() if " " in first else ""
    return cut("%s · %s" % (count, name) if name else count, TEXT_CHARS)


def share_text(share):
    """A share of the rocks at a spot, worded: 0.285 -> '28%', 0.348 -> '35%' (rounded, not cut); an ore that is there
    never reads '0%': '<1%'."""
    whole = round(share * 100)
    return "<1%" if share > 0 and not whole else "%d%%" % whole


def place_text(names, place, fallback=None):
    """A place key's short name for a line, the one rule for the catalog's `at` and every place the
    views word from a price or refinery table (review T353 N1, T379), and the goods catalog's `at`
    (review T379 N4, T387): the first of the place's short name, its name (`names`, the service's
    `LocationNames`; None: neither), `fallback` and the key itself that is still a text once `cut` has
    cleaned it of control, bidi and zero-width characters and trimmed it, within PLACE_CHARS. None
    when all of them clean to nothing (an empty or blank key, or one of only such characters): then no
    place is worded, never a bare "at"."""
    known = names is not None and isinstance(place, str) and place
    for text in (names.place_short(place) if known else None, names.place_name(place) if known else None,
                 fallback, place):
        text = cut(text, PLACE_CHARS)
        if text:
            return text
    return None


def dated_prices(ref, what, system=None):
    """The prices of a good that can be shown, best first: the entries of `ref.best_prices(what,
    system)` (`system` None: anywhere) whose date is a day (`day`), in that order, as an iterator. An
    undated price, or one whose date is not a day, is never shown: a dated one below it is taken
    instead (NP-R16; round 5c, lead, Dec 5). The one copy of the rule (review T353 N2, T379; review
    T379 N4, T387): `first_dated` takes the first, the views' Cargo `best` the first three."""
    return (e for e in ref.best_prices(what, system) if day(e.get("date")))


def first_dated(ref, what, system=None):
    """Where a good sells best by a price that can be shown: the first of `dated_prices`, or None. The
    catalog's ore-row `sell` and the views' Mining card `sell`, Selling's `best` and Salvage's `sell`
    all take their price here (review T353 N2, T379)."""
    return next(dated_prices(ref, what, system), None)


def _ore_row(name, ref, names):
    """One ore's row (plan §4.4), with the raw dates of its `sell` and `refine` (for `prices_from` and
    `refine_from`): (row, sell date or None, refine date or None). `name` is one of
    `RefData.ore_names()`, shown as it is (the index takes only names a page can send back)."""
    pickable = (ref.ore_pick(name) or {}).get("pickable") is True
    reading = ref.ore_reading(name) or {}
    at, systems = {}, set()
    for spot, share, _mode, _rock in ref.ore_spots(name):
        at[spot] = {"share": share, "text": share_text(share)}
        s = cut((ref.spot_info(spot) or {}).get("system"), TEXT_CHARS)
        if s:
            systems.add(s)
    systems_text = cut(", ".join(sorted(systems, key=str.casefold)), TEXT_CHARS) if systems else None
    mode = reading.get("mode") if pickable else None
    tier = cut(reading.get("tier"), TEXT_CHARS) if mode else None    # a row that cannot be picked shows none
    rock = reading.get("signature") if mode else None
    top = reading.get("top") if mode == "ship" else None
    refine = None
    b = ref.best_refinery(name)
    if b and isinstance(b[2], (int, float)) and not isinstance(b[2], bool) and -1000 < b[2] < 1000 and day(b[3]):
        refine = {"bonus": signed_percent(b[2]), "at": place_text(names, b[0], b[1]), "date": day(b[3]),
                  "value": b[2]}
    sell = None
    # The first dated entry of best_prices (`first_dated`), as a Mining card's `sell` takes it: a price
    # that cannot be shown (no date, or a date that is not a day) gives way to a dated one below it.
    p = first_dated(ref, reading.get("refined") or name)
    if p and isinstance(p.get("sell"), (int, float)) and not isinstance(p["sell"], bool) and day(p.get("date")):
        sell = {"price": money(p["sell"]), "at": place_text(names, p["place"]), "date": day(p["date"]),
                "value": p["sell"]}
    crafts = ref.crafts(name)
    if isinstance(crafts, dict):
        crafts = dict(crafts, cell=crafts_cell(crafts))
    else:
        crafts = None
    row = {"ore": name, "pickable": pickable, "mode": MODE_WORDS.get(mode),
           "tier": tier, "tier_rank": TIER_RANK.get(tier, 0),
           "rock": number(rock) if rock else None,
           "top": number(top[0]) if top else None, "top_rocks": "×%d" % top[1] if top else None,
           "spots": len(at), "systems": systems_text,
           "found_text": found_text(len(at), systems_text, pickable),
           "at": at, "refine": refine, "sell": sell, "crafts": crafts}
    return row, (p["date"] if sell else None), (b[3] if refine else None)


def _spot_ores(mix):
    """A spot's three most common ship ores, and how many more: 'Iron, Quartz, Laranite +2', from
    `RefData.spot_mix` (the larger share of an ore listed twice; ties by name). A spot with no ship ore
    names its other ores by the same rule, each with its mode word (MODE_WORDS): 'Sadaryx (Hand)' (T661:
    the QV Breaker Stations of T655, where Sadaryx is mined by hand, would otherwise show a blank line in
    the place chooser). Null only for a spot with no ore at all."""
    order = [e[0] for e in mix if e[2] == "ship"]
    if not order:
        order = ["%s (%s)" % (e[0], MODE_WORDS[e[2]]) for e in mix]   # e[2] is one of SPAWN_MODES
    if not order:
        return None
    text = ", ".join(order[:3])
    return cut(text + (" +%d" % (len(order) - 3) if len(order) > 3 else ""), TEXT_CHARS)


def _group(body, belts):
    """The chooser's group of a spot in an ore table from before stage PG (plan §4.4, round 5b): null
    when its `body` is null or is the name of a spot whose `kind` is "belt" (Nyx's belts, and a station
    in one, have the belt's name as `body`), otherwise its `body`."""
    return None if body is None or body in belts else body


TOWN_ORES = 4


def _town_ores(ground, town):
    """The ores on the ground near a town, the one with the most of its land first, each whose ground is
    `bestspots.GOOD_GROUND` of it or more: 'Aluminum, Copper, Bexalite, Gold +3', by `RefData.spot_ground` (T1081):
    TOWN_ORES names, what a town's button holds in one line. None with none, or a town the ore table lacks."""
    land = (ground["towns"].get(town) or {}).get("ground") or {}
    share = {o: max((land.get(k, 0.0) for k in keys if ground["grounds"][k].get("kind") != "tag"), default=0.0)
             for o, keys in ground["ores"].items()}
    got = sorted((o for o, s in share.items() if s >= bestspots.GOOD_GROUND), key=lambda o: (-share[o], o))
    return cut(", ".join(got[:TOWN_ORES]) + (" +%d" % (len(got) - TOWN_ORES) if len(got) > TOWN_ORES else ""), TEXT_CHARS) if got else None


def _ground_level(ref, names, spot, name):
    """The second level of a spot listed by its ground (Nyx I, T1081), or None: {"regions": [{"name", "towns": [{"town":
    its place key, "name", "map": the name the star map shows or null, "guess", "hall", "ores"}]}], "sites": [[a named
    site's name, its town's key]]}, the towns in `LocationNames.towns`' order, the sites A to Z. The page
    searches them (`groundDraw`)."""
    ground = ref.spot_ground(spot) if names is not None else None
    towns = names.towns(name) if ground else []
    if not towns:
        return None
    regions, sites = {}, []
    for code, t in towns:
        regions.setdefault(cut(t["region"], PLACE_CHARS), []).append({
            "town": t["key"], "name": cut(t["name"], PLACE_CHARS), "map": cut(t["map"], PLACE_CHARS),
            "guess": t["guess"], "hall": t["hall"], "ores": _town_ores(ground, t["name"])})
        sites += [[cut(e.get("name"), PLACE_CHARS), t["key"]] for e in names.sites(code) if e.get("name")]
    return {"regions": [{"name": r, "towns": x} for r, x in regions.items()],
            "sites": sorted(sites, key=lambda x: (x[0].casefold(), x[1]))}


def _places(ref, names=None):
    """The spots that count (`RefData.spot_keys`) by system (SYSTEM_ORDER, then A to Z, a spot with no
    system last), then by group.

    Stage PG (plan §4.4, round 5b, "The places' groups"; NP-R53): a spot's group is its `planet` (the
    planet it is or orbits, `RefData.spot_info`), null when it has none. In a system the groups stand in
    `RefData.system_planets`' orbit order, then any planet that list lacks, A to Z, then the null group;
    in a group the planet's own spot comes first, then its moons in orbit order (`RefData.planet_moons`;
    a moon that list lacks after them, A to Z), then the other spots by name.
    An ore table from before stage PG (no spot names a `planet` and there is no `systems`,
    `RefData.ore_table_has("systems")` false) groups by `_group`: A to Z, the null group last, each
    group's planet or moon first, then by name."""
    spots = []
    for key in ref.spot_keys():
        info = ref.spot_info(key) or {}
        spots.append((key, info, cut(info.get("name"), PLACE_CHARS) or key))
    by_planet = ref.ore_table_has("systems") or any(info.get("planet") for _key, info, _name in spots)
    belts = {name for key, info, name in spots if info.get("kind") == "belt"}
    by_sys = {}
    for key, info, name in spots:
        system = cut(info.get("system"), PLACE_CHARS)
        entry = {"spot": key, "name": name, "kind": cut(info.get("kind"), TEXT_CHARS),
                 "ores": _spot_ores(ref.spot_mix(key))}
        level = _ground_level(ref, names, key, info.get("name"))
        if level:
            entry["ground"] = level
        if by_planet:
            body = cut(info.get("planet"), PLACE_CHARS)
            kind = info.get("kind")
            own = kind == "planet" and body is not None and norm(name) == norm(body)
            rank = 0 if own else 1 if kind == "moon" else 2
        else:
            body = _group(cut(info.get("body"), PLACE_CHARS), belts)
            rank = 0 if info.get("kind") in ("planet", "moon") and body is not None and body == name else 1
        by_sys.setdefault(system, {}).setdefault(body, []).append((rank, name.casefold(), key, entry))

    def sys_key(s):
        return (s is None, SYSTEM_ORDER.index(s) if s in SYSTEM_ORDER else len(SYSTEM_ORDER), (s or "").casefold())
    out = []
    for system in sorted(by_sys, key=sys_key):
        groups = by_sys[system]
        orbit = {}
        if by_planet:
            for i, planet in enumerate(ref.system_planets(system) if system is not None else ()):
                orbit.setdefault(norm(planet), i)
        none_at = len(orbit)

        def group_key(b):
            return (b is None, orbit.get(norm(b), none_at) if b is not None else none_at, (b or "").casefold(), b or "")

        def spots_of(body):
            # a moon's place in its planet's orbit order (`RefData.planet_moons`); a moon the list lacks
            # after the listed ones, A to Z; 0 for every other spot (stage PG, the lead's ruling of Dec 5)
            moons = {}
            if by_planet and system is not None and body is not None:
                for i, moon in enumerate(ref.planet_moons(system, body)):
                    moons.setdefault(norm(moon), i)

            def spot_key(e):
                return (e[0], moons.get(norm(e[3]["name"]), len(moons)) if e[0] == 1 and by_planet else 0) + e[1:3]
            return [e[3] for e in sorted(groups[body], key=spot_key)]
        out.append({"system": system, "groups": [{"body": body, "spots": spots_of(body)}
                                                 for body in sorted(groups, key=group_key)]})
    return out


def build(ref, names=None):
    """The catalog's answer (plan §4.4) from the views' `RefData` (`ref`) and the service's
    `LocationNames` (`names`; None names places by their tables' words). `rev` is "" here: `encode`
    puts it in. Raises TableError for an ore table the pick routes would not judge by
    (`RefData.ore_table_has("ores", "spots")` false)."""
    if not ref.ore_table_has("ores", "spots"):
        raise TableError("ores.json: missing, not JSON, or ores or spots not an object that holds something")
    ores, sell_days, refine_days = [], [], []
    places = _places(ref, names)
    systems = [p["system"] for p in places if p["system"]]
    for name in ref.ore_names():
        row, sold, refined = _ore_row(name, ref, names)
        # T534: the best spots at the picker's floor for an ore not picked (800), with no place ("")
        # and with each system first (`bestspots.catalog_lists`); null for an ore that cannot be picked.
        row["best_spots"] = bestspots.catalog_lists(ref, name, systems) if row["pickable"] else None
        row["modules"] = modules.block(ref, name) if row["pickable"] else None   # T544: never raises
        ores.append(row)
        sell_days += [sold] if sold else []
        refine_days += [refined] if refined else []
    return {"schema": SCHEMA, "rev": "",
            # "<where the figures come from>, newest <the newest date among the figures shown>" (round
            # 5b): "reports", as some bonuses are terminal readings, not crowd reports.
            "prices_from": "UEX, newest %s" % day(max(sell_days)) if sell_days else None,
            "refine_from": "reports, newest %s" % day(max(refine_days)) if refine_days else None,
            "ores": ores, "places": places}


def _bytes(doc):
    return json_text(doc, separators=(",", ":")).encode("utf-8")


def rev_of(doc):
    """`rev`: a short hash of the catalog's own bytes, worked out with `rev` empty (it cannot hash
    itself)."""
    return hashlib.sha256(_bytes(dict(doc, rev=""))).hexdigest()[:REV_CHARS]


def encode(doc):
    """(bytes, rev): the answer as served, `rev` in it."""
    rev = rev_of(doc)
    return _bytes(dict(doc, rev=rev)), rev


def make(ref, names=None):
    """(bytes, rev) of the catalog, built from `ref` (`build`; raises TableError as it does)."""
    return encode(build(ref, names))
