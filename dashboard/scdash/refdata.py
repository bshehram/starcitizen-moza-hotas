"""The reference tables stage 3 reads, loaded slim and only when something asks.

The service has to stay under 45 MB of private working set (ruling U40). A plain `json.load` of contracts.json
holds 2.3 MB, and that memory stays taken even after a slim copy is made and the big one dropped
[seen 2026-11-27: the private working set did not come back down]. So every table here is read
through a `json` object hook that turns each entry into a small tuple the moment it is parsed,
keeping only the fields the views use: the full table never exists in memory. Measured on
2026-11-27: contracts 0.7 MB this way.

Each table is read on first use and kept: contracts when the first contract appears, ships when
the first ship does, prices only when a view shows a price, ores for the Mining view (and for
the Salvage view, to find its spot), salvage for the two views' scan readings lists. A
missing or unreadable file gives an empty table and the answers say so ("no table"); nothing
here raises.

crafting.json (what an ore crafts; tools/guide_catalog.py dashboard) is read at the first `crafts()`.

blueprints.json (one row per player blueprint; tools/guide_catalog.py blueprints, stage AC1) is read at
the first blueprint lookup (`has_blueprints`, `blueprint`, `blueprint_keys`, `families_awarding`), every row
checked by `_blueprints_hook`; the pools index `families_awarding` reads is made at its first call.

mining.json (each ore's mining modules for the Golem's laser; T544, reference/build_reference.py) is
read at the first `mining_entry()`, and set aside whole when it is of another build than ores.json.

ship_weapons.json (a ship weapon's class -> the name the game shows, its size and kind; stage EN of plan
T1049, reference/build_reference.py) is read at the first `ship_weapon()`.

The fleet (which ships are the user's, and each one's job) is ships.json's own `fleet` block, except
where a fleet file stands in for it: one given as `RefData(fleet=...)`, else the file named by the
environment variable SCDASH_TEST_FLEET (`FLEET_ENV`), which the dashboard's tests set to their fixed
test fleet (tests/fleet_fixture.json, plan T442 T1 to T4). The service never sets it.

The price table is the git-ignored data/reference/prices.json, except where a file stands in for it:
one given as `RefData(prices=...)`, else the file named by the environment variable
SCDASH_TEST_PRICES (`PRICES_ENV`), which the dashboard's tests set for every service instance they
start (tests/prices_fixture.json, T368), so a browser scene's prices are the same in every checkout.
Unset or empty, nothing changes. pay.json is read beside whichever price file is used. The service
never sets it.

The lookups follow each table's `_meta.lookup` text exactly; `contract()` quotes the order.
"""
import json
import os
import re
import sys
from pathlib import Path

from . import config
from .names import norm
from .words import clean_text, fit

_I = sys.intern

# Plan and log words for a commodity, against the game's English names in prices.json [mine].
COMMODITY_ALIASES = {"rmc": "Recycled Material Composite", "cm": "Construction Materials",
                     "construction mat": "Construction Materials", "construction mat.": "Construction Materials"}

MAX_CACHE = 300                    # answers kept per kind of lookup
MAX_LOOKUP = 200                   # longest text a pattern lookup is run on (real titles: under 80)


def _s(x):
    return _I(x) if isinstance(x, str) else x


def _load(path, hook=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f, object_hook=hook) if hook else json.load(f)
    except (OSError, ValueError, RecursionError):
        return None


def _remember(cache, key, value):
    if len(cache) >= MAX_CACHE:
        cache.clear()                # rare: a session meets a few dozen contracts and ships
    cache[key] = value
    return value


# ---------------------------------------------------------------------------- contracts

# A contract entry: kind, view, setting, giver, subs, also, type, generator. `also` is a tuple of
# (generator, view, kind) for a contract that more than one generator offers.
_C_FIELDS = ("generator", "giver", "type", "template", "legacy", "sub_of")


def _contracts_hook(d):
    if "generator" in d and "src" not in d and set(d) <= {"generator", "view", "kind"}:
        return (_s(d.get("generator")), _s(d.get("view")), _s(d.get("kind")))          # an `also` row
    if "src" in d and "view" in d and "contracts" not in d and any(k in d for k in _C_FIELDS):
        also = d.get("also")
        also = tuple(a for a in also if isinstance(a, tuple)) if isinstance(also, list) else ()
        subs = d.get("subs")
        return ("C", _s(d.get("kind")), _s(d.get("view")), _s(d.get("setting")), _s(d.get("giver")),
                subs if isinstance(subs, int) else 0, also, _s(d.get("type")), _s(d.get("generator")))
    if "contracts" in d and "src" in d:                                                 # a generator
        return ("G", _s(d.get("kind")), _s(d.get("view")), _s(d.get("setting")), _s(d.get("giver")))
    if "pattern" in d:
        return ("P", d.get("pattern"), _s(d.get("kind")), _s(d.get("view")), _s(d.get("setting")))
    if "src" in d and "view" in d and set(d) <= {"kind", "src", "setting", "view"}:     # a title
        return ("T", _s(d.get("kind")), _s(d.get("view")), _s(d.get("setting")))
    if set(d) == {"name", "src"}:                                                       # a mission type
        return _s(d.get("name"))
    if d and all(isinstance(v, int) for v in d.values()):                               # view counts
        return None
    return d


class _Contracts:
    def __init__(self, data):
        def pick(name, tag):
            v = data.get(name) if isinstance(data, dict) else None
            if not isinstance(v, dict):
                return {}
            return {k: e for k, e in v.items() if isinstance(e, tuple) and e and e[0] == tag}
        self.contracts = pick("contracts", "C")
        self.generators = pick("generators", "G")
        self.titles = pick("titles", "T")
        types = data.get("types") if isinstance(data, dict) else None
        self.types = {k: v for k, v in (types or {}).items() if isinstance(v, str)}

        def rows(name):
            v = data.get(name) if isinstance(data, dict) else None
            return [e for e in (v or []) if isinstance(e, tuple) and e and e[0] == "P" and isinstance(e[1], str)]
        self.patterns = rows("title_patterns")
        self.rules = rows("rules")
        self._compiled = {}

    def rx(self, pattern):
        c = self._compiled.get(pattern)
        if c is None:
            try:
                c = re.compile(pattern)
            except re.error:
                c = False
            self._compiled[pattern] = c
        return c or None


UNKNOWN_CONTRACT = {"kind": "unknown", "view": "mission", "setting": None, "giver": None,
                    "type": None, "how": "unknown"}
# A sub-contract's name: its contract's name, "_" and its index as the reference builder writes its
# sub-contract rows ("%s_%d"): ASCII digits, no leading zero, here at most three. Read only so (T459):
# the beacon guard (tests/test_learn_gaps.py, LR17) checks <name>_0 to <name>_<n-1> as written that
# way, and `\d` with int() also took X_00, X_01 and the digits of other scripts (U+0661).
SUB_RE = re.compile(r"^(.+)_(0|[1-9][0-9]{0,2})$")


# ---------------------------------------------------------------------------- the other tables

def _ships_hook(d, fits=None):
    """The object hook of ships.json and of a fleet file: a fleet entry and a vehicle class each to a
    tuple ("F", ...) / ("S", name, cargo_scu, kind, variant, maker_code, operator_modes, fit), cargo
    grids dropped. `fit` (stage CB1) is kept frozen (`_fit_frozen`), and rows with
    equal fits share one object through `fits`, a dict the caller keeps for one read (None: no sharing).
    A mount of a fit (`{"size": 5, "n": 2}`, the only objects of the table with a `size` [seen
    2026-12-08]) is kept as it is: its values are all numbers, and the cargo-grid rule below would
    otherwise make it None."""
    if "job" in d and "name" in d:                                            # a fleet entry
        return ("F", _s(d.get("name")), _s(d.get("job")), d.get("note"))
    if "name" in d and ("cargo_how" in d or "maker" in d):                    # a vehicle class
        scu = d.get("cargo_scu")
        om = d.get("operator_modes")              # the pilot seat's record, by name (T218, fix round T252)
        return ("S", _s(d.get("name")), scu if isinstance(scu, (int, float)) and not isinstance(scu, bool) else None,
                _s(d.get("kind")), _s(d.get("variant")), _s(d.get("maker_code")),
                sys.intern(om) if isinstance(om, str) and om else None, _fit_frozen(d.get("fit"), fits))
    if "size" in d:                                                           # a mount of a `fit`
        return d
    if d and all(isinstance(v, (int, float)) for v in d.values()):            # cargo grids
        return None
    return d


def _fit_frozen(fit, fits):
    """A class's `fit` as the ship table keeps it: an object frozen as the brief table freezes its
    objects (`_Obj`, a list as a tuple), None for anything that is not an object. With `fits` (a dict
    for one read), an equal fit already met is answered instead, so equal fits share one object: 169
    different fits over the 1,008 rows that have one [seen 2026-12-08]. `RefData.stock_fit` thaws it."""
    if not isinstance(fit, dict):
        return None
    frozen = _freeze(fit)
    if fits is None:
        return frozen
    try:
        key = json.dumps(fit, sort_keys=True)
    except (TypeError, ValueError):
        return frozen
    return fits.setdefault(key, frozen)


def _freeze(v):
    """A JSON value frozen: an object as an `_Obj` (its keys, then its values), a list as a tuple, a
    text interned."""
    if isinstance(v, dict):
        return _Obj((tuple(_I(k) for k in v),) + tuple(_freeze(x) for x in v.values()))
    if isinstance(v, list):
        return tuple(_freeze(x) for x in v)
    return _I(v) if isinstance(v, str) else v


def _shops_hook(d):
    if "kind" in d and "places" in d and "name" in d:
        where = d.get("where") if isinstance(d.get("where"), dict) else {}
        return ("H", _s(d.get("kind")), _s(d.get("name")), _s(d.get("place")), _s(d.get("sells")),
                {k: w for k, w in where.items() if isinstance(w, str)})
    return d


def _resources_hook(d):
    if "record" in d and "name" in d:
        return _s(d.get("name"))
    return d


def _prices_hook(d):
    if "terminal" in d and ("buy" in d or "sell" in d) and "place" in d:      # one row
        return ("R", _s(d.get("place")), _num(d.get("buy")), _num(d.get("sell")), _s(d.get("date")))
    if "terminal" in d and "type" in d:                                       # a terminal: its place's system
        return ("P", _s(d.get("place")), _s(d.get("system")))                 # (best_price, plan T277 §4.4)
    return d


def _ores_hook(d):
    # Keep the rocks' cluster readings, their look-alikes, the quality figures and each spot's
    # rock mix; drop the rest (where else an ore is found, its traces, its element figures).
    if "spot" in d and "share" in d and "rock" in d:                          # an ore's `found` row
        return None
    if "quality_scale" in d:                                                  # composition, traces
        return None
    if "same_spots" in d:
        return ("L", _s(d.get("ore")), d.get("scan"), tuple(_s(x) for x in d.get("same_spots") or ()))
    if "rocks" in d and "chance" in d and "scan" in d:
        return ("Z", d.get("rocks"), d.get("chance"), d.get("scan"),
                tuple(x for x in d.get("lookalikes") or () if isinstance(x, tuple)))
    if "scan" in d and "lookalikes" in d and "rocks" not in d:               # a rock alone (`alone`)
        return ("A", d.get("scan"), tuple(x for x in d.get("lookalikes") or () if isinstance(x, tuple)))
    if "ore" in d and "rock" in d and "share" in d:                           # a spot's rock row
        row = ("M", _s(d.get("ore")), _s(d.get("rock")), d.get("share"), _s(d.get("mix")), _s(d.get("cluster")))
        on = d.get("grounds")                 # T1074: a ground spot's row ends with the grounds it stands on
        return row + (tuple(_s(g) for g in on if isinstance(g, str)),) if isinstance(on, list) else row
    if "resistance" in d and "instability" in d:                              # element figures
        return None
    return d


def _salvage_hook(d):
    # Keep each spot's readings and the cargo containers' value; drop the pieces and the cluster
    # presets (the record of where the readings come from: no lookup needs them).
    if "scan_min" in d and "scan_max" in d and "kind" in d:                  # a reading
        return ("R", _s(d.get("kind")), _s(d.get("name")), d.get("signature"), d.get("min"), d.get("max"),
                d.get("scan_min"), d.get("scan_max"))
    if "kind" in d and "signature" in d and "src" in d:                       # a piece
        return None
    if "sizes" in d and "clustering" in d:                                    # a cluster preset
        return None
    return d


# ---------------------------------------------------------------------------- crafting (plan T277 §4.10)

CRAFT_KINDS = 3                    # kinds named in the worded `kinds`
CRAFT_TEXT = 80                    # longest worded line
CRAFT_MAX = 99999                  # a count is a whole number from 0 to this (plan T277 §4.10, round 4)
CRAFT_UNITS = ("SCU", "count")     # the units a top row may name


def _craft_count(x):
    return x if isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= CRAFT_MAX else None


def _crafting_hook(d):
    # crafting.json, written by tools/guide_catalog.py dashboard: keep each ore's count, kinds,
    # stats and items; drop the slot names (no view shows them). _meta passes through (small).
    # A row of the wrong shape becomes ("X",). Then (plan T277 §4.10, round 4): a count out of range
    # or a malformed kinds row makes the ore ("X",), which reads as absent (null); a malformed top row
    # makes `top` None, malformed stats make `stats` None. So no wording meets a value it cannot word.
    if "kind" in d and "count" in d and len(d) == 2:                         # a kinds row
        kind, n = d.get("kind"), _craft_count(d.get("count"))
        return ("K", _s(kind), n) if isinstance(kind, str) and kind and n is not None else ("X",)
    if "item" in d and "amount" in d and "unit" in d:                         # a top row
        item, a, unit = d.get("item"), _num(d.get("amount")), d.get("unit")
        if isinstance(item, str) and item and a is not None and 0 < a < float("inf") and unit in CRAFT_UNITS:
            return ("T", _s(item), a, _s(unit))                               # 0 < a < inf: no NaN either
        return ("X",)
    if "blueprints" in d and "kinds" in d and "top" in d:                     # an ore
        n, kinds, stats, top = _craft_count(d.get("blueprints")), d.get("kinds"), d.get("stats"), d.get("top")
        if n is None or not isinstance(kinds, list) or not all(isinstance(k, tuple) and k[0] == "K" for k in kinds):
            return ("X",)
        stats = tuple(_s(x) for x in stats) if isinstance(stats, list) and all(isinstance(x, str) for x in stats)             else None
        top = tuple(top) if isinstance(top, list) and all(isinstance(t, tuple) and t[0] == "T" for t in top) else None
        return ("C", n, tuple(kinds), stats, top)
    return d


def _cut_line(text, n=None):
    """`text` within `n` characters (CRAFT_TEXT by default), cut with an ellipsis; nothing when there
    is no room at all."""
    n = CRAFT_TEXT if n is None else n
    if len(text) <= n:
        return text
    if n < 1:
        return ""
    return text[:n - 1].rstrip() + "…"


def _amount_text(a, unit):
    """2.08 SCU -> '2.08 SCU'; a count (hand-mined gems) -> '7 pieces', '1 piece'. `a` is a positive
    finite number (the hook drops any other); a very large or very small one is worded with an
    exponent ('1e+300 SCU'), so the text stays short."""
    if isinstance(a, float) and a.is_integer() and a < 10 ** 7:
        a = int(a)
    if isinstance(a, int):
        num = str(a) if a < 10 ** 7 else "%.3g" % a
    elif a >= 1000:
        num = ("%.1f" % a).rstrip("0").rstrip(".") if a < 10 ** 7 else "%.3g" % a
    else:
        num = "%.3g" % a
        if "e" in num and a >= 1e-10:                   # under 0.0001: no exponent while it is short
            num = ("%.10f" % a).rstrip("0").rstrip(".")
    if unit == "count":
        return "%s piece%s" % (num, "" if a == 1 else "s")
    return "%s %s" % (num, unit) if unit else num


# ---------------------------------------------------------------------------- blueprints (stage AC1)

BP_KEY_CHARS = 120                 # a blueprint's key: a text of 1 to this many characters, or the row is left out
BP_NEEDS = 20                      # needs kept per row (the first ones, in the recipe's order)
BP_STATS = 16                      # stat labels kept per row
BP_POOLS = 32                      # pool names kept per row
BP_FIELDS = ("key", "name", "name_src", "kind", "slot", "size", "time_s", "needs", "stats", "pools")
BP_NEED_FIELDS = ("resource", "ore", "amount", "unit", "min_quality", "slot", "alt")


def _bp_text(x):
    return _s(x) if isinstance(x, str) else None


def _bp_number(x):
    """A finite number (not a bool), else None."""
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) != float("inf") else None


def _bp_texts(v, most):
    return tuple(_s(x) for x in v if isinstance(x, str))[:most] if isinstance(v, list) else ()


def _blueprints_hook(d):
    # blueprints.json, written by tools/guide_catalog.py blueprints: `_meta` cut to build and change;
    # a need to ("N", resource, ore, amount, unit, min_quality, slot, alt), each field of a wrong type
    # None (`alt` a bool or None); a row to ("B", key, name, name_src, kind, slot, size, time_s, needs,
    # stats, pools), a field of a wrong type None or (), at most BP_NEEDS needs, BP_STATS stats and
    # BP_POOLS pools; a row without a key of 1 to BP_KEY_CHARS characters ("X",). Parsed inside out, so a
    # row's needs are tuples already.
    if "generated_by" in d:
        return {"build": d.get("build"), "change": d.get("change")}
    if "key" in d and "resource" not in d:                                    # a row
        key = d.get("key")
        if not isinstance(key, str) or not 1 <= len(key) <= BP_KEY_CHARS:
            return ("X",)
        needs = d.get("needs")
        needs = tuple(n for n in needs if isinstance(n, tuple) and n and n[0] == "N")[:BP_NEEDS] \
            if isinstance(needs, list) else ()
        time_s = _bp_number(d.get("time_s"))
        return ("B", _s(key), _bp_text(d.get("name")), _bp_text(d.get("name_src")), _bp_text(d.get("kind")),
                _bp_text(d.get("slot")), _bp_number(d.get("size")), time_s if time_s is None or time_s >= 0 else None,
                needs, _bp_texts(d.get("stats"), BP_STATS), _bp_texts(d.get("pools"), BP_POOLS))
    if "resource" in d and "amount" in d:                                     # a need
        alt = d.get("alt")
        return ("N", _bp_text(d.get("resource")), _bp_text(d.get("ore")), _bp_number(d.get("amount")),
                _bp_text(d.get("unit")), _bp_number(d.get("min_quality")), _bp_text(d.get("slot")),
                alt if isinstance(alt, bool) else None)
    return d


def _bp_chance(x):
    """A pool entry's chance when it counts: a finite number above 0 and at most 1 (not a bool)."""
    x = _bp_number(x)
    return x if x is not None and 0 < x <= 1 else None


def _int(x):
    return x if isinstance(x, int) and not isinstance(x, bool) else None


SETTING_LABEL = {"surface": "Surface", "asteroid": "Asteroids"}


def _num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) < float("inf")


_PYAM = norm("PYAM-FARSTAT")


def _system_key(x):
    """A system's name as the lookups compare it (`norm()`): None when no system is asked for, ""
    for one that is not a name (it matches nothing)."""
    if x is None:
        return None
    return norm(x) if isinstance(x, str) and len(x) <= MAX_LOOKUP else ""


def _sell_row_ok(r):
    """A price row ("R", place, buy, sell, date) that pays for its commodity, as `best_price` has
    counted one since stage P2: its place a text, its `sell` a number (not a bool) above 0 and finite
    (0 < x < inf: no NaN either). Anything of another shape is not (stage P3's fix round, NP-R55)."""
    return isinstance(r, tuple) and len(r) >= 5 and isinstance(r[1], str) and \
        isinstance(r[3], (int, float)) and not isinstance(r[3], bool) and 0 < r[3] < float("inf")


def _row_day(r):
    """A price row's date as the lookups compare it: the text, else "" (no date sorts oldest)."""
    return r[4] if isinstance(r[4], str) else ""


# -- the one index of where an ore spawns (PLAN T277 §4.4, round 5b: RefData._pick_index and its lookups)

SPAWN_MODES = ("ship", "vehicle", "hand")  # a spot's rock lists the index reads, in the order an ore's mode is chosen
ORE_KEY_CHARS = 40                 # an ore's name: the key POST /api/picks/ores takes back, so never cut
SPOT_KEY_CHARS = 60                # a spot's key: the key POST /api/picks/place takes back, so never cut
READING_MAX = 10 ** 9              # a signature, a scan reading, a count of rocks: a whole number up to this


TIER_ORDER = ("Legendary", "Epic", "Rare", "Uncommon", "Common")   # the rarest first (PLAN T277 §4.2, Q3)


def rarest_key(tier, name):
    """The sort key of a place's ores (PLAN T277 §4.2, Q3; round 4): by tier, the rarest first, an ore
    with no tier (or one not in TIER_ORDER) last; within one tier by name A to Z (the share plays no
    part). `name` a text."""
    rank = TIER_ORDER.index(tier) if tier in TIER_ORDER else len(TIER_ORDER)
    return rank, name.casefold(), name


def _key_ok(k, n):
    """A table key that is shown and sent back as it is: a text of 1 to `n` characters that `clean_text`
    and `strip` leave unchanged."""
    return isinstance(k, str) and 0 < len(k) <= n and clean_text(k) == k and k.strip() == k


def _reading(x):
    """A signature, a scan reading or a count of rocks that can be worded: a whole number (not a bool)
    from 1 to READING_MAX, else None (a damaged table's 10**400 does not go through a float)."""
    return x if isinstance(x, int) and not isinstance(x, bool) and 0 < x <= READING_MAX else None


def _chance_ok(x):
    """A cluster size's chance that can be worded as a share: a number (not a bool) from 0 to 1 (stage
    P3's fix round, review T340 F1: a chance of 1e307 made the Mining card's percent raise, 10**400 gave
    300 digits, 2.0 read "200%")."""
    return isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x <= 1


def _spawn_row(r):
    """(ore, share, rock) of a spot's rock row (the slim ("M", ore, rock, share, mix, cluster)) that
    counts, else None: its ore a name `_key_ok` takes within ORE_KEY_CHARS, its share a number (not a
    bool) from 0 to 1, its rock a text or None."""
    if not (isinstance(r, tuple) and len(r) >= 4 and r[0] == "M"):
        return None
    ore, rock, share = r[1], r[2], r[3]
    if not _key_ok(ore, ORE_KEY_CHARS) or isinstance(share, bool) or not isinstance(share, (int, float)):
        return None
    if not 0 <= share <= 1 or (rock is not None and not isinstance(rock, str)):
        return None
    return ore, share, rock


def _ship_rock(rocks):
    """An ore's ship rock whose readings stand for it: its asteroid ship rock, else any ship rock (the
    rule `RefData.mining` uses for an ore not at the spot)."""
    ship = [r for r in rocks.values() if isinstance(r, dict) and r.get("mode") == "ship"]
    return next((r for r in ship if r.get("setting") == "asteroid"), None) or (ship[0] if ship else None)


def _top_size(rock):
    """(scan, rocks) of a ship rock's most likely cluster: in its first cluster preset (the rock's own),
    the size with the highest chance, the fewest rocks on a tie; None without one. A size is the slim
    ("Z", rocks, chance, scan, lookalikes); one whose rocks or scan is not `_reading`'s, or whose chance
    is not a number from 0 to 1 (`_chance_ok`), is passed over."""
    clusters = rock.get("clusters")
    first = clusters[0] if isinstance(clusters, list) and clusters else None
    sizes = first.get("sizes") if isinstance(first, dict) else None
    best = None
    for z in sizes if isinstance(sizes, list) else ():
        if not (isinstance(z, tuple) and len(z) >= 4 and z[0] == "Z"):
            continue
        n, chance, scan = _reading(z[1]), z[2], _reading(z[3])
        if n is None or scan is None or not _chance_ok(chance):
            continue
        if best is None or (chance, -n) > (best[0], -best[1]):
            best = (chance, n, scan)
    return (best[2], best[1]) if best else None


def _deposit_reading(rocks, mode, entries):
    """A hand or ROC ore's reading: among the rocks its spawn entries of that mode name, the signature
    most entries name, the smallest on a tie; else that of any rock of that mode; None without one."""
    counts = {}
    for e in entries:
        rk = rocks.get(e[3]) if e[2] == mode and e[3] is not None else None
        sig = _reading(rk.get("signature")) if isinstance(rk, dict) else None
        if sig is not None:
            counts[sig] = counts.get(sig, 0) + 1
    if counts:
        return min(counts, key=lambda s: (-counts[s], s))
    sigs = (_reading(r.get("signature")) for r in rocks.values() if isinstance(r, dict) and r.get("mode") == mode)
    return next((s for s in sigs if s is not None), None)


# The fleet's source (plan T442, T1). The environment variable names a fleet file that stands in for
# ships.json's own `fleet` block; only tests/scdash_testlib.py sets it, for the test process and every
# process a test starts. OWN_FLEET, given as `RefData(fleet=OWN_FLEET)`, reads the table's own block
# whatever the environment says (a test about the user's real fleet).
FLEET_ENV = "SCDASH_TEST_FLEET"

# The price table's stand-in (T368): a file named by this variable is read in place of
# data/reference/prices.json when no `prices` is given. Only tests/test_service_helpers.py sets it, for
# the service instances the tests start; unset or empty, the path is DATA_DIR's as before.
PRICES_ENV = "SCDASH_TEST_PRICES"


class _OwnFleet:
    def __repr__(self):
        return "refdata.OWN_FLEET"


OWN_FLEET = _OwnFleet()


def _word_key(name):
    """A place's name with spaces, marks, case and the word "Station" aside: "Checkmate Station" -> "checkmate"."""
    return re.sub(r"station$", "", re.sub(r"[^a-z0-9]", "", name.lower())) if isinstance(name, str) else ""


class RefData:
    """The reference tables, each read on first use. `folder` is dashboard/reference by default;
    `prices` is the git-ignored dashboard/data/reference/prices.json (absent: no prices); with no
    `prices` given, the file the environment's SCDASH_TEST_PRICES names when it is set and not empty
    (T368), else that path.

    `fleet` says where the user's fleet is read from, settled here once into `fleet_file` (a Path,
    or None for ships.json's own `fleet` block): a path (str or Path) names a fleet file; OWN_FLEET
    names the table's own block; None (the default) takes the file the environment's
    SCDASH_TEST_FLEET names when it is set and not empty, else the table's own block. A fleet file
    is `{"fleet": {<class>: {"name", "job", "note"}}}`, the shape of ships.json's `fleet`; one that
    cannot be read or has no `fleet` object gives an EMPTY fleet, never the table's own (T2)."""

    def __init__(self, folder=None, prices=None, fleet=None):
        self.folder = Path(folder) if folder else config.REFERENCE_DIR
        if prices:
            self.prices_path = Path(prices)
        else:
            env = os.environ.get(PRICES_ENV)
            self.prices_path = Path(env) if env else config.DATA_DIR / "reference" / "prices.json"
        if fleet is OWN_FLEET:
            self.fleet_file = None
        elif fleet is not None:
            self.fleet_file = Path(fleet)
        else:
            env = os.environ.get(FLEET_ENV)
            self.fleet_file = Path(env) if env else None
        self._contracts = None
        self._ships = None
        self._fleet = None
        self._ships_lower = None
        self._op_records = None                    # ships.json `operator_records`: name -> record (T252)
        self._op_distinct = None
        self._shops = None
        self._services = {}                        # shops.json `services`: place -> what is there (T1072)
        self._stock = None                         # stock.json: (terminals, goods)
        self._place_words = None                   # our places by their names, spaces and case aside (`_placed`)
        self._resources = None
        self._controls = None
        self._refineries = None
        self._prices = None
        self._prices_lower = None
        self._positions = None                     # locations.json: place -> (x, y, z) in meters (T534)
        self._daylight = None                      # daylight.json: (body -> its row, body -> its places, {table: body -> its
                                                   # places' ground}), plans T1108, T1144, T1150
        self._day_sites = None                     # (a names table, the daylight.Sites made of it)
        self._guild = None                         # (guild_jobs.json as `guildjobs.clean` gives it, or None,) (plan T1127)
        self._price_systems = None                 # a price row's place -> its system (the terminals)
        self._ores = None
        self._salvage = None
        self._words = None
        self._words_for = None
        self._cache = {"contract": {}, "ship": {}, "mining": {}, "spot_scan": {}, "salvage_scan": {}}
        self.loaded = []                  # which tables were read, in order (for status and tests)

    def _note(self, name, ok):
        self.loaded.append(name if ok else name + " (missing)")

    # -- contracts ---------------------------------------------------------------------------

    def _contract_table(self):
        if self._contracts is None:
            data = _load(self.folder / "contracts.json", _contracts_hook)
            self._contracts = _Contracts(data if isinstance(data, dict) else {})
            self._note("contracts", isinstance(data, dict))
        return self._contracts

    def contract(self, contract=None, generator=None, title=None):
        """Kind, view, setting (foot, ship, vehicle or None), giver and mission type of a contract,
        and `how` it was found, following contracts.json `_meta.lookup` in its order:

        1. contracts[contract]; if missing and the name ends in `_<n>` (n written as `SUB_RE` says:
           ASCII digits, no leading zero), the entry without it when that entry has `subs` greater
           than n (a sub-contract is logged as <name>_<index>);
           when the entry has `also` and the generator is one of those, that one;
        2. generators[generator] when it has a view (all its contracts agree);
        3. titles[title], then the first title pattern that matches;
        4. the first rule whose pattern matches the contract, else the generator;
        5. kind "unknown", view "mission": the caller lists it for data/unmapped.json.
        """
        key = (contract, generator, title)
        hit = self._cache["contract"].get(key)
        if hit is not None:
            return hit
        # The title patterns and the rules are regular expressions, some of them quadratic on long
        # text: none is run on a text longer than any real one (a 32 KB name took 3.5 s, stage 3
        # review). The exact lookups by name still are.
        if title and len(title) > MAX_LOOKUP:
            title = None
        t = self._contract_table()
        info = None
        if contract:
            e, how = t.contracts.get(contract), "contract"
            if e is None:
                m = SUB_RE.match(contract)
                if m:
                    base = t.contracts.get(m.group(1))
                    if base is not None and base[5] > int(m.group(2)):
                        e, how = base, "sub-contract"
            if e is not None:
                info = {"kind": e[1], "view": e[2], "setting": e[3], "giver": e[4], "type": e[7], "how": how}
                if e[6] and generator and generator != e[8]:
                    for g, view, kind in e[6]:
                        if g == generator:
                            gen = t.generators.get(generator)
                            info.update(view=view or info["view"], kind=kind or info["kind"],
                                        giver=(gen[4] if gen else None) or info["giver"], how=how + ", also")
                            break
        if info is None and generator:
            g = t.generators.get(generator)
            if g is not None and g[2]:
                info = {"kind": g[1], "view": g[2], "setting": g[3], "giver": g[4], "type": None, "how": "generator"}
        if info is None and title:
            ti = t.titles.get(title)
            if ti is not None:
                info = {"kind": ti[1], "view": ti[2], "setting": ti[3], "giver": None, "type": None, "how": "title"}
            else:
                for _, pattern, kind, view, setting in t.patterns:
                    rx = t.rx(pattern)
                    if rx is not None and rx.search(title):
                        info = {"kind": kind, "view": view, "setting": setting, "giver": None, "type": None,
                                "how": "title pattern"}
                        break
        c_rule = contract if contract and len(contract) <= MAX_LOOKUP else None
        g_rule = generator if generator and len(generator) <= MAX_LOOKUP else None
        if info is None and (c_rule or g_rule):
            for _, pattern, kind, view, setting in t.rules:
                rx = t.rx(pattern)
                if rx is None:
                    continue
                if (c_rule and rx.search(c_rule)) or (g_rule and rx.search(g_rule)):
                    info = {"kind": kind, "view": view, "setting": setting, "giver": None, "type": None, "how": "rule"}
                    break
        if info is None:
            info = dict(UNKNOWN_CONTRACT)          # step 5: only this goes to data/unmapped.json
        info["view"] = info.get("view") or "mission"
        if not info.get("giver") and generator:
            g = t.generators.get(generator)
            info["giver"] = g[4] if g is not None and g[4] else None
        info["type_name"] = t.types.get(info.get("type")) if info.get("type") else None
        info["unmapped"] = info["how"] == "unknown"
        return _remember(self._cache["contract"], key, info)

    # -- ships -------------------------------------------------------------------------------

    def _ship_table(self):
        if self._ships is None:
            fits = {}
            data = _load(self.folder / "ships.json", lambda d: _ships_hook(d, fits))
            ok = isinstance(data, dict)
            ships = data.get("ships") if ok else None
            fleet = data.get("fleet") if ok else None
            self._ships = {k: v for k, v in (ships or {}).items() if isinstance(v, tuple) and v[0] == "S"}
            fleet_ok = None
            if self.fleet_file is not None:
                # A fleet file stands in for the table's block (T2): unreadable, not an object, or
                # with no `fleet` object, the fleet is empty; never the table's own.
                own = _load(self.fleet_file, _ships_hook)
                fleet = own.get("fleet") if isinstance(own, dict) else None
                fleet_ok = isinstance(fleet, dict)
                if not fleet_ok:
                    fleet = None
            self._fleet = {k: v for k, v in (fleet or {}).items() if isinstance(v, tuple) and v[0] == "F"}
            recs = data.get("operator_records") if ok else None
            self._op_records = {k: dict(v, record=k) for k, v in (recs if isinstance(recs, dict) else {}).items()
                                if isinstance(k, str) and isinstance(v, dict)}
            self._note("ships", ok)
            if fleet_ok is not None:
                self._note("fleet", fleet_ok)
        return self._ships

    def ship_fit(self, name, cls):
        """How well a ship channel's name fits a vehicle class: 2, 1 or 0, the one name rule the state
        and the rules ask (plan T442, R1). 2 when the table knows the class (as `ship()` finds it:
        exact, then without regard to case) and the name is that class's own name (`ship(cls)`'s
        name, compared by `names.norm`): the game's own answer to what the class is called, which the
        words rule misses for most classes ("Drake Golem Teach's Special" is DRAK_Golem_Teach, whose
        possessive the words read as two extra words). Otherwise `words.fit`, the guess kept for a
        class the table lacks or a name that is not its own. An empty name or class fits with 1, as
        `words.fit` says. Without the ships table every answer is `words.fit`'s."""
        if not name or not cls:
            return 1
        own = self.ship(cls)
        if own and own.get("name") and norm(own["name"]) == norm(name):
            return 2
        return fit(name, cls)

    def ship(self, cls=None, name=None):
        """A vehicle's display name, job (mining, salvage, cargo, combat or None: the fleet's, from
        ships.hand.json), cargo grid in SCU (None when the records do not settle it), whether it
        is in the user's fleet, and its class. By class as the log prints it (exact, then without
        regard to case, as ships.json says), else by the ship channel's name for a fleet ship."""
        key = (cls, name)
        hit = self._cache["ship"].get(key)
        if hit is not None:
            return hit or None
        ships = self._ship_table()
        found = None
        if cls:
            if cls in ships:
                found = cls
            else:
                if self._ships_lower is None:
                    self._ships_lower = {k.lower(): k for k in ships}
                found = self._ships_lower.get(cls.lower())
        if found is None and name:
            n = norm(name)
            found = next((k for k, f in self._fleet.items() if norm(f[1]) == n), None)
        if found is None:
            _remember(self._cache["ship"], key, {})
            return None
        s = ships.get(found)
        f = self._fleet.get(found)
        out = {"class": found, "name": (f[1] if f else None) or (s[1] if s else None) or name,
               "job": f[2] if f else None, "note": f[3] if f else None, "fleet": f is not None,
               "cargo_scu": s[2] if s else None, "kind": s[3] if s else None,
               "variant": s[4] if s else None}
        return _remember(self._cache["ship"], key, out)

    def stock_fit(self, cls):
        """Where a vehicle class's default loadout puts its stock weapons and shields: ships.json's
        `fit` for the class (ruling U83), {"guns": [{"size", "n"}], "racks": [...],
        "shields": [...], "turrets": {"guns": [...], "racks": [...], "unlisted": n}}, as the table has
        it, in a new object each call (changing an answer changes no later one). The class is found as
        `ship()` finds it (exact, then without regard to case; not by a ship channel's name). None for
        a class the table lacks, a row with no `fit` or one that is not an object, and a `cls` that is
        None or not a text. Kept out of `ship()`, whose dict reaches the state's snapshot. Not
        `ship_fit`, the name rule."""
        if not isinstance(cls, str) or not cls:
            return None
        ships = self._ship_table()
        found = cls if cls in ships else None
        if found is None:
            if self._ships_lower is None:
                self._ships_lower = {k.lower(): k for k in ships}
            found = self._ships_lower.get(cls.lower())
        s = ships.get(found) if found is not None else None
        f = s[7] if s is not None and len(s) > 7 else None
        return _thaw(f) if isinstance(f, _Obj) else None

    def operator_modes(self, cls):
        """The pilot's seat's record of operator modes for a vehicle class, or None: a class the table
        lacks, or one with no pilot seat found. The record is ships.json's `operator_records` entry the
        class's `operator_modes` names (per master mode its default and its list, from both of the
        record's arrays), with its name in `record`; one dict per record, shared by every class that
        has it. Looked up as `ship()` looks up a class (exact, then without regard to case). Kept out of
        `ship()`, whose dict reaches the state's snapshot. Read by the service's operator rule
        (operatormode.Tracker, task T218)."""
        info = self.ship(cls) if cls else None
        s = self._ship_table().get(info["class"]) if info else None
        name = s[6] if s and len(s) > 6 else None
        return self._op_records.get(name) if name else None

    def operator_records(self):
        """Every distinct record of operator modes in the table (two records with the same lists count
        once, the first by name), as a tuple: what the operator rule follows when the seat's record is not
        known (a class the table lacks or has none for, a seat not the pilot's; review T235 item 3).
        Empty without the table."""
        if self._op_distinct is None:
            self._ship_table()
            seen = {}
            for name in sorted(self._op_records):
                r = self._op_records[name]
                key = json.dumps({k: v for k, v in r.items() if k != "record"}, sort_keys=True)
                seen.setdefault(key, r)
            self._op_distinct = tuple(seen.values())
        return self._op_distinct

    def is_vehicle(self, cls):
        """Is this class a ship or vehicle a pilot flies (and not a sentry or other thing that a
        <Vehicle Destroyed> line also names)? Its class must start with a maker code [ref: CSR
        counts a victim only then]: one the log's classes use, or the maker code ships.json gives
        it. ships.json alone is not enough: it lists 'Orbital_Sentry_SecurityNetwork' as a ship
        (a turret by Broad & Rabiee) [seen in the table]."""
        if not cls:
            return False
        from .words import MAKERS
        prefix = cls.partition("_")[0]
        if prefix in MAKERS:
            return True
        self._ship_table()
        s = self._ships.get(cls)
        return bool(s and s[5] and prefix.upper() == s[5].upper())

    # -- shops, resources --------------------------------------------------------------------

    def shop(self, name):
        """A shop's kind and display name, and its place when the name belongs to one place only
        (shops.json: a name shared across a chain has no place; the caller takes it from the last
        inventory location in the log). A name ending in "-<digits>" is also looked up without it."""
        if not name:
            return None
        e = self._shop_table().get(name)
        if e is None:
            base = re.sub(r"-\d+$", "", name)
            e = self._shops.get(base) if base != name else None
        if e is None:
            return None
        return {"kind": e[1], "name": e[2], "place": e[3]}

    def resource(self, rid):
        """The English name of a commodity from the resource id in a sale or purchase line."""
        if not rid:
            return None
        return self._resource_table().get(rid.lower())

    def _shop_table(self):
        if self._shops is None:
            data = _load(self.folder / "shops.json", _shops_hook)
            shops = data.get("shops") if isinstance(data, dict) else None
            self._shops = {k: v for k, v in (shops or {}).items() if isinstance(v, tuple) and v[0] == "H"}
            services = data.get("services") if isinstance(data, dict) else None
            self._services = {k: v for k, v in (services or {}).items() if isinstance(v, dict)}
            self._note("shops", isinstance(data, dict))
        return self._shops

    def place_services(self, place):
        """What a place offers (shops.json `services`, T1072), or None for a place the table does not
        have: its name and system, the star map's `amenities`, the largest `hangar` and `pad`, the `shops`
        there (a shop's `<name>` and `<name>-001` once), each with kind, name, what it `sells` and `where`
        in the place, and the `notes`, each a (text, source letter) pair."""
        table = self._shop_table()
        e = self._services.get(place)
        if e is None:
            return None
        shops, seen = [], set()
        for code in e.get("shops") or []:
            s = table.get(code)
            key = re.sub(r"-\d+$", "", code)
            if s is None or key in seen:
                continue
            seen.add(key)
            shops.append({"shop": code, "kind": s[1], "name": s[2], "sells": s[4], "where": s[5].get(place)})
        shops.sort(key=lambda s: (s["kind"] or "", s["name"] or ""))
        notes = [(n["text"], _s(n.get("src"))) for n in e.get("notes") or []
                 if isinstance(n, dict) and isinstance(n.get("text"), str)]
        return {"place": place, "name": _s(e.get("name")), "system": _s(e.get("system")),
                "amenities": [a for a in e.get("amenities") or [] if isinstance(a, str)],
                "hangar": _s(e.get("hangar")), "pad": _s(e.get("pad")), "shops": shops, "notes": notes}

    def _stock_table(self):
        """stock.json beside prices.json (git-ignored; absent: no stock), as (terminals, goods)."""
        if self._stock is None:
            data = _load(self.prices_path.with_name("stock.json"), lambda d: d)
            terms = data.get("terminals") if isinstance(data, dict) else None
            goods = data.get("goods") if isinstance(data, dict) else None
            terms = {k: self._placed(t) for k, t in terms.items()} if isinstance(terms, dict) else {}
            self._stock = (terms, goods if isinstance(goods, dict) else {})
            self._note("stock", isinstance(data, dict))
        return self._stock

    def _placed(self, t):
        """A terminal with our place id. The builder matches UEX's names word for word and leaves three places out: Area
        18 ("Area18" here), Checkmate ("Checkmate Station") and one shop of Grim HEX (its building's name) [seen, T1079]:
        the terminal's `where`, then the end of its own name, is matched here with spaces, case and "Station" aside."""
        if not isinstance(t, dict) or t.get("place"):
            return t
        if self._place_words is None:
            self._shop_table()
            self._place_words = {_word_key(e.get("name")): k for k, e in self._services.items()}
        names = (t.get("where"), str(t.get("terminal") or "").split(" - ")[-1])
        place = next((self._place_words[k] for k in map(_word_key, names) if k and k in self._place_words), None)
        return dict(t, place=place) if place else t

    def service_places(self):
        """The ids of every place `place_services` knows."""
        self._shop_table()
        return list(self._services)

    def stock_rows(self):
        """Every price a shop charges [ref: UEX], as (good's id, good, terminal's id, terminal, price, 'YYYY-MM-DD')."""
        terms, goods = self._stock_table()
        for gid, g in goods.items():
            if not isinstance(g, dict) or not isinstance(g.get("name"), str):
                continue
            for r in g.get("rows") or []:
                t = terms.get(str(r[0])) if isinstance(r, list) and len(r) == 4 else None
                buy = _num(r[1]) if isinstance(t, dict) else None
                if buy is not None and buy > 0:
                    yield gid, g, str(r[0]), t, buy, _s(r[3])

    def _stock_rows(self):
        terms, goods = self._stock_table()
        for g in goods.values():
            if not isinstance(g, dict) or not isinstance(g.get("name"), str):
                continue
            for r in g.get("rows") or []:
                t = terms.get(str(r[0])) if isinstance(r, list) and len(r) == 4 else None
                if isinstance(t, dict):
                    yield g, t, _num(r[1]), _num(r[2]), _s(r[3])

    def stock_at(self, place):
        """What the shops of a place were reported to sell [ref: UEX]: one row per terminal and good,
        {terminal, shop, good, kind, category, price, date}, by terminal then good. [] when nothing is known."""
        out = [{"terminal": _s(t.get("terminal")), "shop": _s(t.get("shop")), "good": g["name"],
                "kind": _s(g.get("kind")), "category": _s(g.get("category")), "price": buy, "date": day}
               for g, t, buy, _sell, day in self._stock_rows() if buy is not None and t.get("place") == place]
        return sorted(out, key=lambda r: (r["terminal"] or "", r["good"]))

    def sold_where(self, good):
        """Where a good is sold [ref: UEX]: {place, where, system, terminal, shop, price, date}, the cheapest
        first; the name as the game writes it, case aside. [] when no report has it."""
        low = (good or "").strip().lower()
        out = [{"place": _s(t.get("place")), "where": _s(t.get("where")), "system": _s(t.get("system")),
                "terminal": _s(t.get("terminal")), "shop": _s(t.get("shop")), "price": buy, "date": day}
               for g, t, buy, _sell, day in self._stock_rows() if buy is not None and g["name"].lower() == low]
        return sorted(out, key=lambda r: (r["price"], r["terminal"] or ""))

    def _resource_table(self):
        if self._resources is None:
            data = _load(self.folder / "resources.json", _resources_hook)
            res = data.get("resources") if isinstance(data, dict) else None
            self._resources = {k.lower(): v for k, v in (res or {}).items() if isinstance(v, str)}
            self._note("resources", isinstance(data, dict))
        return self._resources

    # -- the game's own words ------------------------------------------------------------------

    def game_words(self, names=None):
        """Every word of a place (the names table `names`), maker, ship, commodity, shop and
        contract giver the tables hold, lower case, with the law module's own (crimes,
        jurisdictions, a stoplist): what a word in a crime or comms notice can be other than a
        player's handle (law.learnable). Built once per names table, on the first such notice;
        about 0.5 MB."""
        if self._words is not None and self._words_for is names:
            return self._words
        from . import law
        from .words import MAKERS
        out = law.fixed_words()
        for code, v in MAKERS.items():
            out.update(law.words_of(code))
            out.update(law.words_of(v))
        for cls, s in self._ship_table().items():
            out.update(law.words_of(cls))
            out.update(law.words_of(s[1]))
        for f in self._fleet.values():
            out.update(law.words_of(f[1]))
        for v in self._resource_table().values():
            out.update(law.words_of(v))
        for k, v in self._shop_table().items():
            out.update(law.words_of(k))
            out.update(law.words_of(v[2]))
        t = self._contract_table()
        for e in list(t.contracts.values()) + list(t.generators.values()):
            out.update(law.words_of(e[4]))
        for v in t.types.values():
            out.update(law.words_of(v))
        for e in (getattr(names, "table", None) or {}).values():
            for key in ("name", "short", "body", "system"):
                out.update(law.words_of(e.get(key)))
        self._words, self._words_for = frozenset(out), names
        return self._words

    # -- controls, refineries ----------------------------------------------------------------

    def controls(self, mode):
        """The controls strip for an operator mode (mining, salvage, combat, cargo, travel), from
        controls.json: a title and the items in order, each with where it is, what it does and
        its status (flown, unverified, trial or None)."""
        if self._controls is None:
            data = _load(self.folder / "controls.json")
            modes = data.get("modes") if isinstance(data, dict) else None
            out = {}
            for m, v in (modes or {}).items():
                if not isinstance(v, dict):
                    continue
                knob = v.get("knob") if isinstance(v.get("knob"), dict) else None
                items = []
                for it in v.get("items") or []:
                    if isinstance(it, dict) and it.get("where") and it.get("text"):
                        # stage K4: each part's text and its [actionmap, action] pairs (stage K2), for
                        # the keys beside the row (keys.controls_block); never sent as they are
                        parts = [{"what": pt.get("text"), "actions": [a for a in pt.get("actions") or ()
                                                                     if isinstance(a, list) and len(a) == 2
                                                                     and all(isinstance(x, str) for x in a)]}
                                 for pt in it.get("parts") or () if isinstance(pt, dict)]
                        items.append({"where": it["where"], "what": it["text"], "status": it.get("status"),
                                      "parts": parts})
                out[m] = {"title": v.get("title") or m.title(), "knob": knob.get("hint") if knob else None,
                          "items": items[:12]}
            self._controls = out
            self._note("controls", isinstance(data, dict))
        return self._controls.get(mode)

    def _refinery_table(self):
        if self._refineries is None:
            data = _load(self.folder / "refineries.json")
            ok = isinstance(data, dict)
            methods, stations, places = {}, {}, {}
            for k, v in ((data or {}).get("methods") or {}).items() if ok else ():
                if isinstance(v, dict) and v.get("name"):
                    methods[k] = {"name": v["name"], "detail": v.get("detail"), "yield": v.get("yield"),
                                  "speed": v.get("speed")}
            for p, v in ((data or {}).get("stations") or {}).items() if ok else ():
                if not isinstance(v, dict):
                    continue
                y = {}
                for ore, reports in (v.get("yields") or {}).items():
                    r = reports[0] if isinstance(reports, list) and reports and isinstance(reports[0], dict) else None
                    if r and isinstance(r.get("bonus"), (int, float)):
                        y[_I(ore)] = (r["bonus"], r.get("date"), r.get("source"))
                stations[p] = {"name": v.get("name"), "yields": y,
                               "system": v.get("system") if isinstance(v.get("system"), str) else None}
            for p, v in ((data or {}).get("places") or {}).items() if ok else ():
                if isinstance(v, dict):
                    places[p] = {"name": v.get("name"), "short": v.get("short"),
                                 "system": v.get("system") if isinstance(v.get("system"), str) else None}
            self._refineries = {"methods": methods, "stations": stations, "places": places}
            self._note("refineries", ok)
        return self._refineries

    def method(self, name):
        """A refining method by its display name ('Pyrometric Chromalysis') or record key."""
        if not name:
            return None
        ms = self._refinery_table()["methods"]
        if name in ms:
            return ms[name]
        n = norm(name)
        return next((m for m in ms.values() if norm(m["name"]) == n), None)

    def yield_bonus(self, place, ore):
        """(bonus in percent, date, source) for an ore at a station's place, newest report, or None."""
        st = self._refinery_table()["stations"].get(place)
        if not st or not ore:
            return None
        y = st["yields"].get(ore)
        if y is None:
            n = norm(ore)
            y = next((v for k, v in st["yields"].items() if norm(k) == n), None)
        return y

    def best_refinery(self, ore, places=None, system=None):
        """The station with the highest yield bonus for an ore: (place, name, bonus, date), or None.
        `places` limits the choice (a plan's refinery legs); `system` (plan T277 §4.4, stage P2) to the
        stations in that system, by the table's `system` of each station, matched as `norm()` matches
        names (a station with none is in no system; a system that is not a name matches none). Ties:
        the first station in the table's order."""
        best = None
        want = _system_key(system)
        if want == "":
            return None
        for p, st in self._refinery_table()["stations"].items():
            if places is not None and p not in places:
                continue
            if want is not None and _system_key(st.get("system")) != want:
                continue
            y = self.yield_bonus(p, ore)
            if y is not None and (best is None or y[0] > best[2]):
                best = (p, st["name"], y[0], y[1])
        return best

    def has_refinery(self, place):
        return place in self._refinery_table()["places"]

    # -- positions (T534: each ore's best spots, their nearest refinery) --------------------------

    def _position_table(self):
        """locations.json read once (`self.folder`), kept as place key -> (x, y, z): an entry's `pos`
        (meters, in its system's coordinates [game]) under its `place`, the first entry of a place that
        has one (every code of a place carries the same `pos` in the committed table [seen
        2026-12-09]). A `pos` that is not three finite numbers, or a `place` that is not a text, is
        left out. {} with no table."""
        if self._positions is None:
            data = _load(self.folder / "locations.json")
            locs = data.get("locations") if isinstance(data, dict) else None
            out = {}
            for v in locs.values() if isinstance(locs, dict) else ():
                if not isinstance(v, dict) or not isinstance(v.get("place"), str) or not v["place"]:
                    continue
                pos = v.get("pos")
                if isinstance(pos, list) and len(pos) == 3 and all(_finite(x) for x in pos):
                    out.setdefault(_I(v["place"]), tuple(float(x) for x in pos))
            self._positions = out
            self._note("locations", isinstance(data, dict))
        return self._positions

    def place_pos(self, place):
        """A place key's position, (x, y, z) in meters, or None (no such place, none given, no table)."""
        return self._position_table().get(place) if isinstance(place, str) else None

    def daylight_bodies(self):
        """daylight.json's `bodies` (plan T1108), read once: a body's place key -> its row, one that cannot be worked
        with left out (`checked_change` null is a row: a body never checked in the game); {} with no table."""
        return self._daylight_table()[0]

    def _daylight_table(self):
        if self._daylight is None:
            data = _load(self.folder / "daylight.json")
            data = data if isinstance(data, dict) else {}
            rows, places = data.get("bodies"), data.get("places")
            self._daylight = {k: v for k, v in (rows.items() if isinstance(rows, dict) else ()) if isinstance(v, dict)
                              and all(isinstance(v.get(x), str) and v[x] for x in ("name", "system"))
                              and (v.get("checked_change", 0) is None or isinstance(v.get("checked_change"), str) and v["checked_change"])
                              and all(_finite(v.get(x)) for x in ("hours", "star_lon", "star_lat", "start_deg", "err_min"))
                              and v["hours"] > 0}, places, {x: data.get(x) or {} for x in ("lands", "mixed", "trees", "trees_fit")}
            self._note("daylight", isinstance(rows, dict))
        return self._daylight

    def day_sites(self, names):
        """The places of the names table `names` on those bodies (`daylight.Sites`), built once per table."""
        if self._day_sites is None or self._day_sites[0] is not names.table:
            from . import daylight
            self._day_sites = (names.table, daylight.Sites(names, *self._daylight_table()))
        return self._day_sites[1]

    def guild_jobs(self):
        """guild_jobs.json (plan T1127), read once: the clean rows (`guildjobs.clean`), or None with no table that can be
        used."""
        if self._guild is None:
            from . import guildjobs
            self._guild = (guildjobs.clean(_load(self.folder / "guild_jobs.json")),)
            self._note("guild_jobs", self._guild[0] is not None)
        return self._guild[0]

    def spot_pos(self, spot):
        """An ores.json spot's position: that of its one place (`spots.<key>.places`), or None. A spot
        that lists several places is a group (the asteroid bases of a system) and has no one position;
        so has a spot whose place has none (belts, clusters) [game, 8 of 79 spots in 4.10.3]."""
        key = self._spot_key(spot)
        sp = self._ore_table()["spots"].get(key) if key is not None else None
        places = sp.get("places") if isinstance(sp, dict) else None
        if not isinstance(places, list) or len(places) != 1:
            return None
        return self.place_pos(places[0])

    def refinery_places(self, system=None):
        """The refineries a nearest refinery is chosen from (T534): refineries.json's `places` with a
        position (`place_pos`), less the nine PYAM-FARSTAT stations, which the user ruled are not
        refineries (Dec 9: no one has seen a refinery terminal at one; the game places none of them in
        the world, T532), each by its name or key starting "PYAM-FARSTAT" as `norm()` compares. A tuple
        of (place, name, system, pos) in the table's order, only those in `system` when one is given
        (matched as `norm()` matches names; a system that is not a name matches none). `name` is the
        place's name, or its short name when another place has the same name (the gateways: "Pyro
        Gateway (Stanton)" and "Pyro Gateway (Nyx)")."""
        want = _system_key(system)
        if want == "":
            return ()
        places = self._refinery_table()["places"]
        names = [norm(v["name"]) for v in places.values() if isinstance(v.get("name"), str) and v.get("name")]
        out = []
        for p, v in places.items():
            name = v.get("name") if isinstance(v.get("name"), str) and v.get("name") else p
            if norm(name).startswith(_PYAM) or norm(p).startswith(_PYAM):
                continue
            if names.count(norm(name)) > 1 and isinstance(v.get("short"), str) and v.get("short"):
                name = v["short"]                  # "Pyro Gateway (Stanton)": two gateways share a name
            if want is not None and _system_key(v.get("system")) != want:
                continue
            pos = self.place_pos(p)
            if pos is not None:
                out.append((p, name, v.get("system"), pos))
        return tuple(out)

    def ore_quality(self, ore):
        """An ore's `quality` block of ores.json (`distribution`, `overrides`, `bands`), matched as
        `ore_pick` matches the name, or None (no such ore, no block, a table that judges nothing).
        The figures are checked where they are used (`bestspots`)."""
        if not self.ore_table_has("ores", "spots"):
            return None
        key = self._ore_key(ore)
        o = self._ore_table()["ores"].get(key) if key is not None else None
        q = o.get("quality") if isinstance(o, dict) else None
        return q if isinstance(q, dict) else None

    # -- prices ------------------------------------------------------------------------------

    def _price_table(self):
        if self._prices is None:
            data = _load(self.prices_path, _prices_hook)
            com = data.get("commodities") if isinstance(data, dict) else None
            out = {}
            for name, v in (com or {}).items() if isinstance(com, dict) else ():
                if isinstance(v, dict) and isinstance(v.get("rows"), list):
                    out[_I(name)] = tuple(r for r in v["rows"] if isinstance(r, tuple) and r and r[0] == "R")
            # A row's place -> its system, from the terminals (each names its place and system).
            terms = data.get("terminals") if isinstance(data, dict) else None
            systems = {}
            for t in terms.values() if isinstance(terms, dict) else ():
                if isinstance(t, tuple) and t[0] == "P" and isinstance(t[1], str) and isinstance(t[2], str):
                    systems.setdefault(t[1], t[2])
            self._prices = out
            self._prices_lower = {k.lower(): k for k in out}
            self._price_systems = systems
            self._note("prices", isinstance(data, dict))
        return self._prices

    def prices_available(self):
        return bool(self._price_table())

    def commodity_name(self, text):
        """The prices table's name for a commodity as a plan or the log writes it."""
        if not text:
            return None
        table = self._price_table()
        if text in table:
            return text
        low = text.strip().lower()
        if low in COMMODITY_ALIASES:
            return COMMODITY_ALIASES[low]
        return self._prices_lower.get(low) or self._prices_lower.get(re.sub(r"\s*\((ore|raw)\)$", "", low))

    def price(self, commodity, place):
        """What a terminal at `place` pays (`sell`) and charges (`buy`) per SCU for a commodity,
        with the date of the row: {'sell', 'buy', 'date', 'sell_date', 'buy_date'}, or None.
        Crowd-reported (UEX), so always shown with its date. Several terminals at one place: the best
        of each. `date` is the newer of the two rows' dates; `sell_date` and `buy_date` (stage P3's fix
        round, PLAN T277 NP-R56) are each the date of the row its figure was read from (where several
        rows give that figure, the newest of their dates), None with no figure or no date."""
        name = self.commodity_name(commodity)
        if not name or not place:
            return None
        rows = [r for r in self._price_table().get(name, ()) if r[1] == place]
        if not rows:
            return None
        sells = [r for r in rows if r[3] is not None]
        buys = [r for r in rows if r[2] is not None]
        sell = max(sells, key=lambda r: r[3]) if sells else None
        buy = min(buys, key=lambda r: r[2]) if buys else None
        dates = [r[4] for r in (sell, buy) if r is not None and r[4]]

        def own_date(chosen, i):
            if chosen is None:
                return None
            same = [r[4] for r in rows if r[i] is not None and r[i] == chosen[i] and isinstance(r[4], str) and r[4]]
            return max(same) if same else None
        return {"commodity": name, "sell": sell[3] if sell else None, "buy": buy[2] if buy else None,
                "date": max(dates) if dates else None, "sell_date": own_date(sell, 3), "buy_date": own_date(buy, 2)}

    def best_prices(self, commodity, system=None):
        """Every place that pays for a commodity (PLAN T277 §4.5, round 5c, NP-R55; stage P3's fix
        round): a tuple of {"commodity", "place", "system", "sell", "date"}, one for each place, that
        place's row with the highest `sell` (among equal, the newer date), the highest `sell` first,
        ties the newer date, then the place's key A to Z. A row counts when its `sell` is a finite
        number above 0 and its place a text, anywhere or only at places in `system` (each row's place
        is put in a system by the price table's terminals; a place no terminal names is in no system;
        matched as `norm()` matches names); a row with no date counts, with `date` None. () with no
        table, no such commodity, a system that is not a name, or nothing paid. Never raises on a
        damaged table: a row of another shape is skipped. Crowd-reported (UEX), so dated."""
        name = self.commodity_name(commodity)
        want = _system_key(system)
        if not name or want == "":
            return ()
        systems = self._price_systems or {}
        best = {}
        for r in self._price_table().get(name, ()):
            if not _sell_row_ok(r) or (want is not None and _system_key(systems.get(r[1])) != want):
                continue
            if r[1] not in best or (r[3], _row_day(r)) > (best[r[1]][3], _row_day(best[r[1]])):
                best[r[1]] = r
        rows = sorted(best.values(), key=lambda r: r[1])
        rows.sort(key=_row_day, reverse=True)
        rows.sort(key=lambda r: r[3], reverse=True)
        return tuple({"commodity": name, "place": r[1], "system": systems.get(r[1]), "sell": r[3],
                      "date": _row_day(r) or None} for r in rows)

    def best_price(self, commodity, system=None):
        """Where a commodity sells best (plan T277 §4.4, stage P2): the first entry of `best_prices`
        (since stage P3's fix round, NP-R55, so the two cannot differ): the row that pays the most per
        SCU (`sell`, a finite number above 0), anywhere or only at places in `system`.
        {"commodity", "place", "system", "sell", "date"}, or None (no table, no such commodity, nothing
        paid there). Ties: the newer row, then the place's key A to Z. Crowd-reported (UEX), so always
        shown with its date, the row's own."""
        found = self.best_prices(commodity, system)
        return found[0] if found else None

    def pays_most(self, place):
        """What a terminal at `place` pays most for (PLAN T277 §4.5, round 5c, NP-R55; stage P3's fix
        round): a tuple of {"commodity", "sell", "date"}, one for each commodity the place pays for,
        its row there with the highest `sell` (among equal, the newer date; a row counts as in
        `best_prices`), the highest `sell` first, ties by the commodity's name A to Z. () for no
        place, no table, nothing paid. Never raises on a damaged table."""
        if not isinstance(place, str) or not place:
            return ()
        out = []
        for name, rows in self._price_table().items():
            top = None
            for r in rows if isinstance(rows, tuple) else ():
                if _sell_row_ok(r) and r[1] == place and (top is None or (r[3], _row_day(r)) > (top[3], _row_day(top))):
                    top = r
            if top is not None:
                out.append({"commodity": name, "sell": top[3], "date": _row_day(top) or None})
        out.sort(key=lambda e: (str(e["commodity"]).casefold(), str(e["commodity"])))
        out.sort(key=lambda e: e["sell"], reverse=True)
        return tuple(out)

    # -- ores --------------------------------------------------------------------------------

    def _ore_table(self):
        if self._ores is None:
            data = _load(self.folder / "ores.json", _ores_hook)
            ok = isinstance(data, dict)
            # A part that is not an object (a number, a text, a list, true, null) reads as {} (PLAN
            # T277 §4.7, NP-R44): then no lookup meets a shape it cannot read, and none raises.
            ores, spots = (data.get("ores"), data.get("spots")) if ok else (None, None)
            systems = data.get("systems") if ok else None              # stage PG: each system's planets
            self._ores = {"ores": ores if isinstance(ores, dict) else {},
                          "spots": spots if isinstance(spots, dict) else {},
                          "systems": systems if isinstance(systems, dict) else {}}
            self._note("ores", ok)
        return self._ores

    def mining(self, ores, spot):
        """For each target ore at a mining spot (an ores.json spot key, such as 'cru-l5-field'):
        its tier, its share of the rocks there (the largest where two of the spot's rock mixes list it,
        from `spot_mix`), the ship scan readings per cluster size with their
        chance, the quality figures a lot snaps to, and the look-alikes that also spawn there.
        Cached per (ores, spot): the Mining view asks for the same figures twice a second."""
        key = (tuple(ores), spot)
        hit = self._cache["mining"].get(key)
        if hit is not None:
            return hit
        t = self._ore_table()
        sp = t["spots"].get(spot) if spot else None
        mix = {}
        if isinstance(sp, dict):
            # The one index (PLAN T277 §4.4, round 5b; NP-R52): an ore the spot's rock mixes list more
            # than once has its largest share, and that row's rock, as the catalog's `at` has it.
            for ore_name, share, mode, rock_name in self.spot_mix(spot):
                if mode == "ship":
                    mix[ore_name] = (rock_name, share)
        out = []
        for ore in ores:
            o = t["ores"].get(ore)
            if o is None:
                n = norm(ore)
                ore_key = next((k for k in t["ores"] if norm(k) == n), None)
                o = t["ores"].get(ore_key) if ore_key else None
                ore = ore_key or ore
            if not isinstance(o, dict):
                out.append({"ore": ore, "known": False})
                continue
            rock_name, share = mix.get(ore, (None, None))
            # A damaged table (stage P3, P2's review): `rocks` that is not an object reads as none, and a
            # size whose rocks or scan is not a whole number from 1 to READING_MAX (`_reading`), or whose
            # chance is not a number from 0 to 1 (`_chance_ok`), is passed over, as `_top_size` does: no
            # view meets a 10**400 or a 1e307 it cannot word.
            rocks = o.get("rocks") if isinstance(o.get("rocks"), dict) else {}
            rock = rocks.get(rock_name) if isinstance(rock_name, str) else None
            if not isinstance(rock, dict):       # not at this spot: the asteroid rock, else any ship rock
                rock = _ship_rock(rocks)
            reads = []
            clusters = (rock or {}).get("clusters")
            for cl in clusters if isinstance(clusters, list) else ():
                sizes = cl.get("sizes") if isinstance(cl, dict) else None
                for z in sizes if isinstance(sizes, list) else ():
                    if not (isinstance(z, tuple) and len(z) >= 5 and z[0] == "Z"):
                        continue
                    n, chance, scan = _reading(z[1]), z[2], _reading(z[3])
                    if n is None or scan is None or not _chance_ok(chance):
                        continue
                    alike = [{"ore": a[1], "scan": _reading(a[2])} for a in z[4] if isinstance(a, tuple)
                             and len(a) >= 4 and isinstance(a[1], str) and _reading(a[2]) is not None
                             and spot and isinstance(a[3], tuple) and spot in a[3]]
                    reads.append({"rocks": n, "chance": chance, "scan": scan, "alike_here": alike})
                break                            # the first cluster preset is the rock's own
            q = o.get("quality") if isinstance(o.get("quality"), dict) else {}
            values = q.get("values") if isinstance(q.get("values"), list) else []
            out.append({"ore": ore, "known": True, "tier": o.get("tier") if isinstance(o.get("tier"), str) else None,
                        "share": share, "here": share is not None, "reads": reads,
                        "values": [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]})
        result = {"spot": spot, "spot_name": sp.get("name") if isinstance(sp, dict) else None,
                  "spot_known": isinstance(sp, dict), "ores": out}
        return _remember(self._cache["mining"], key, result)

    def has_ores(self):
        """Was ores.json read? (False: missing or not JSON; "ores (missing)" in `loaded`.)"""
        self._ore_table()
        return "ores" in self.loaded

    # -- the user's picks (PLAN T277 §4.2, §4.3; stage P1): new lookups, read from the same slim table

    def ore_table_has(self, *parts):
        """Was ores.json read with each of `parts` ("ores", "spots") an object that holds something?
        Only then does the table judge a picked name of that kind (PLAN T277 §4.2, round 4): a table
        whose `spots` is not an object judges no spot and one whose `ores` is not an object no ore,
        as a missing table judges nothing. With no parts: `has_ores()`. (`_ore_table` reads a part
        that is null, [], "", 0, false or absent as {}, so an empty object counts as not read too.)"""
        if not self.has_ores():
            return False
        t = self._ore_table()
        return all(isinstance(t.get(p), dict) and t.get(p) for p in parts)

    def _pick_index(self):
        """Made once from the slim table: (ore -> its spawn entries, place key -> spot, (body, system)
        -> planet or moon spot, spot -> its mix, how many damaged entries were skipped). The first and
        the fourth are the one index of where an ore spawns (PLAN T277 §4.4, round 5b; NP-R51, R52):
        `ore_pick`'s `pickable`, the catalog's rows and places and `mining`'s share all read it.

        A spot counts when its key is a text of 1 to SPOT_KEY_CHARS characters that `clean_text` and
        `strip` leave unchanged and its value is an object. Its rock lists "ship", "vehicle" and "hand"
        are read (any other key is ignored), each row as `_spawn_row` says. An ore listed more than
        once at one spot is one entry, with its largest share and that row's mode and rock (on equal
        shares the mode first in SPAWN_MODES' order, then the earlier row): Terminus has two rock
        mixes, and both list Copper, Ice and Titanium [seen 2026-12-05]. An ore's entries are (spot,
        share, mode, rock) in the table's spot order; a spot's are (ore, share, mode, rock), the
        largest share first, ties by the ore's name (a spot that counts with no row has an empty mix).
        An ore has a spawn record when it has an entry: the same 33 ores, and the same 508 (ore, spot)
        pairs, as the table's `found` lists (checked 2026-12-05 [seen]). The count is of the spots,
        the rows and the ores (`ore_names`) skipped because they do not count."""
        idx = getattr(self, "_picks_idx", None)
        if idx is None:
            by_ore, by_place, by_body, by_spot, skipped = {}, {}, {}, {}, 0
            t = self._ore_table()
            spots = t["spots"]
            for key, sp in spots.items() if isinstance(spots, dict) else ():
                if not isinstance(sp, dict):
                    skipped += 1
                    continue
                if _key_ok(key, SPOT_KEY_CHARS):
                    best = {}
                    rocks = sp.get("rocks") if isinstance(sp.get("rocks"), dict) else {}
                    for mode in SPAWN_MODES:
                        rows = rocks.get(mode)
                        for r in rows if isinstance(rows, list) else ():
                            e = _spawn_row(r)
                            if e is None:
                                skipped += 1
                            elif e[0] not in best or e[1] > best[e[0]][1]:
                                best[e[0]] = (e[0], e[1], mode, e[2])
                    by_spot[key] = tuple(sorted(best.values(), key=lambda e: (-e[1], e[0])))
                    for ore, share, mode, rock in best.values():
                        by_ore.setdefault(ore, []).append((key, share, mode, rock))
                else:
                    skipped += 1
                places = sp.get("places")
                for place in places if isinstance(places, list) else ():
                    if isinstance(place, str):
                        by_place.setdefault(place, key)
                system = sp.get("system") if isinstance(sp.get("system"), str) else ""
                if sp.get("kind") in ("planet", "moon") and isinstance(sp.get("body"), str):
                    by_body.setdefault((norm(sp["body"]), norm(system)), key)
            ores = t["ores"]
            skipped += sum(1 for k, o in (ores.items() if isinstance(ores, dict) else ())
                           if not (_key_ok(k, ORE_KEY_CHARS) and isinstance(o, dict)))
            idx = self._picks_idx = ({k: tuple(v) for k, v in by_ore.items()}, by_place, by_body, by_spot, skipped)
        return idx

    def _ore_key(self, name):
        """ores.json's own key for an ore's name, matched as `ore_pick` matches it (exactly, else as
        `norm()` matches names), or None."""
        ores = self._ore_table()["ores"]
        if not isinstance(ores, dict) or not isinstance(name, str) or not name or len(name) > MAX_LOOKUP:
            return None
        if name in ores:
            return name
        n = norm(name)
        return next((k for k in ores if norm(k) == n), None)

    def _spot_key(self, spot):
        """ores.json's own key for a spot, matched as `spot_info` matches it (exactly, else as `norm()`
        matches it), or None."""
        spots = self._ore_table()["spots"]
        if not isinstance(spots, dict) or not isinstance(spot, str) or not spot or len(spot) > MAX_LOOKUP:
            return None
        if spot in spots:
            return spot
        n = norm(spot)
        return next((k for k in spots if norm(k) == n), None)

    def ore_names(self):
        """The table's ore keys that count, in the table's order (PLAN T277 §4.4, round 5b): a name of
        1 to ORE_KEY_CHARS characters that `clean_text` and `strip` leave unchanged, whose value is an
        object (a page sends the name back as it is, so a longer one is left out, not cut; it is
        counted in `ore_index_skipped`). () when `ore_table_has("ores", "spots")` is false."""
        if not self.ore_table_has("ores", "spots"):
            return ()
        return tuple(k for k, o in self._ore_table()["ores"].items() if _key_ok(k, ORE_KEY_CHARS) and isinstance(o, dict))

    def spot_keys(self):
        """The keys of the spots that count (`_pick_index`), with or without rows, in the table's order;
        () when `ore_table_has("ores", "spots")` is false."""
        if not self.ore_table_has("ores", "spots"):
            return ()
        return tuple(self._pick_index()[3])

    def ore_spots(self, ore):
        """Where an ore spawns: a tuple of (spot, share, mode, rock), one per spot, in the table's spot
        order, the largest share where two of a spot's rock mixes list it (NP-R52). () for an unknown
        ore, one with no spawn record, or a table that judges nothing (`ore_table_has("ores", "spots")`
        false). The ore matched as `ore_pick` matches it. Never raises."""
        if not self.ore_table_has("ores", "spots"):
            return ()
        key = self._ore_key(ore)
        return self._pick_index()[0].get(key, ()) if key is not None else ()

    def spot_mix(self, spot):
        """A spot's ores: a tuple of (ore, share, mode, rock), the largest share first, ties by the
        ore's name, one entry per ore (its largest share). () for an unknown spot or one that does not
        count. The spot matched as `spot_info` matches it. Never raises."""
        key = self._spot_key(spot)
        return self._pick_index()[3].get(key, ()) if key is not None else ()

    def ground_spots(self):
        """The spots whose ores are listed by the ground they stand on (T1075), A to Z."""
        spots = self._ore_table()["spots"]
        return sorted(k for k, v in spots.items() if isinstance(v, dict) and v.get("placed") == "ground") \
            if isinstance(spots, dict) else []

    def spot_ground(self, spot):
        """The ground of a spot whose ores are listed by the ground they stand on (Nyx I; ores.json's `placed` "ground",
        T1074), or None: {"grounds": {key: {"kind": "soil" | "geology" | "tag", "name", "towns", "regions"}}, "towns":
        {town's name: {"region", "ground": {key: its share of the land within 15 km}}}, "ores": {ore: its ground keys}}.
        Never raises."""
        spots = self._ore_table()["spots"]
        key = self._spot_key(spot)
        sp = spots.get(key) if key is not None and isinstance(spots, dict) else None
        if not isinstance(sp, dict) or sp.get("placed") != "ground":
            return None
        grounds = {k: v for k, v in (sp.get("grounds") or {}).items() if isinstance(v, dict)} \
            if isinstance(sp.get("grounds"), dict) else {}
        towns = {k: v for k, v in (sp.get("towns") or {}).items() if isinstance(v, dict) and isinstance(v.get("ground"), dict)} \
            if isinstance(sp.get("towns"), dict) else {}
        ores = {}
        for rocks in (sp.get("rocks") or {}).values() if isinstance(sp.get("rocks"), dict) else ():
            for r in rocks if isinstance(rocks, list) else ():
                if isinstance(r, tuple) and r[0] == "M" and len(r) == 7 and isinstance(r[1], str):
                    have = ores.setdefault(r[1], [])
                    have.extend(g for g in r[6] if g in grounds and g not in have)
        return {"grounds": grounds, "towns": towns, "ores": ores}

    def ore_reading(self, ore):
        """One ore's reading for the catalog's row and, from stage P3, a card: {"ore": the table's key,
        "mode": "ship" | "vehicle" | "hand" | None, "tier": text or None, "refined": text or None,
        "signature": int or None, "top": (scan, rocks) or None}, or None for an unknown ore or a table
        that judges nothing. `mode` is the first of SPAWN_MODES among `ore_spots(ore)`, None with no
        spawn record (then `signature` and `top` are None too). `signature`: for a ship ore, that of
        `_ship_rock`; for a vehicle or hand ore, `_deposit_reading`; each a whole number from 1 to
        READING_MAX, else None. `top`, ship only: `_top_size` of that rock. Never raises."""
        if not self.ore_table_has("ores", "spots"):
            return None
        key = self._ore_key(ore)
        o = self._ore_table()["ores"].get(key) if key is not None else None
        if not isinstance(o, dict):
            return None
        entries = self._pick_index()[0].get(key, ())
        modes = {e[2] for e in entries}
        mode = next((m for m in SPAWN_MODES if m in modes), None)
        rocks = o.get("rocks") if isinstance(o.get("rocks"), dict) else {}
        signature = top = None
        if mode == "ship":
            rock = _ship_rock(rocks)
            if rock is not None:
                signature, top = _reading(rock.get("signature")), _top_size(rock)
        elif mode is not None:
            signature = _deposit_reading(rocks, mode, entries)
        return {"ore": key, "mode": mode,
                "tier": o.get("tier") if isinstance(o.get("tier"), str) else None,
                "refined": o.get("refined") if isinstance(o.get("refined"), str) else None,
                "signature": signature, "top": top}

    def ore_index_skipped(self):
        """How many spots, rock rows and ores the one index left out because they do not count (a key a
        page could not send back as it is, a row of the wrong shape, a share out of 0 to 1): 0 for a
        sound table, and for a missing one."""
        return self._pick_index()[4]

    def ore_pick(self, name):
        """Whether an ore can be picked: {"ore": ores.json's own key for the name (matched as
        `norm()` matches names: "laranite" -> "Laranite"), or None when the table has no such ore,
        "pickable": True when it has a spawn record in this build, `ore_spots` giving something: the
        one index the catalog's `at` comes from, so the two cannot differ (PLAN T277 §4.4, round 5b;
        NP-R51)}. None when the table was not read, or its `ores` or `spots` is not an object
        (`ore_table_has`; a spawn record is read from the spots): such a table judges nothing."""
        if not self.ore_table_has("ores", "spots"):
            return None
        ores = self._ore_table()["ores"]
        if not isinstance(name, str) or not name or len(name) > MAX_LOOKUP:
            return {"ore": None, "pickable": False}
        key = name if name in ores else next((k for k in ores if norm(k) == norm(name)), None)
        return {"ore": key, "pickable": key is not None and bool(self.ore_spots(key))}

    def spot_info(self, spot):
        """An ores.json spot by its key (exactly, else as `norm()` matches it): {"spot" (the table's
        key), "name", "system", "body", "kind", "planet"}, or None (no such spot, no table, or a `spots`
        that is not an object: callers that judge a pick by it ask `ore_table_has("spots")` first).
        `planet` (stage PG) is the planet the spot is or orbits, a text, or None when the spot has none
        or the table names none (a table from before stage PG)."""
        spots = self._ore_table()["spots"]
        if not isinstance(spots, dict) or not isinstance(spot, str) or not spot or len(spot) > MAX_LOOKUP:
            return None
        key = spot if spot in spots else next((k for k in spots if norm(k) == norm(spot)), None)
        sp = spots.get(key) if key else None
        if not isinstance(sp, dict):
            return None
        planet = sp.get("planet")
        return {"spot": key, "name": sp.get("name") or key, "system": sp.get("system"),
                "body": sp.get("body"), "kind": sp.get("kind"),
                "planet": planet if isinstance(planet, str) and planet else None}

    def system_planets(self, system):
        """The planets of a system in orbit order, the nearest to its star first, as ores.json's
        `systems.<system>.planets` lists them (stage PG): a tuple of texts, the system matched exactly,
        else as `norm()` matches names. An entry that is not a text of 1 to MAX_LOOKUP characters is
        left out, and so is a second one `norm()` takes for the same name. () for a system the table
        does not list, a table with no `systems`, or a `planets` that is not a list. Never raises."""
        systems = self._ore_table()["systems"]
        if not isinstance(system, str) or not system or len(system) > MAX_LOOKUP:
            return ()
        key = system if system in systems else next((k for k in systems if norm(k) == norm(system)), None)
        entry = systems.get(key) if key is not None else None
        return self._names_in_order(entry.get("planets") if isinstance(entry, dict) else None)

    def planet_moons(self, system, planet):
        """A planet's moons in orbit order, the nearest first, as ores.json's
        `systems.<system>.moons.<planet>` lists them (stage PG, the lead's ruling of Dec 5): a tuple of
        texts, the system and the planet each matched exactly, else as `norm()` matches names, entries
        left out as `system_planets` leaves them out. () when the table lists none. Never raises."""
        systems = self._ore_table()["systems"]
        if not isinstance(system, str) or not system or len(system) > MAX_LOOKUP:
            return ()
        if not isinstance(planet, str) or not planet or len(planet) > MAX_LOOKUP:
            return ()
        key = system if system in systems else next((k for k in systems if norm(k) == norm(system)), None)
        entry = systems.get(key) if key is not None else None
        moons = entry.get("moons") if isinstance(entry, dict) else None
        if not isinstance(moons, dict):
            return ()
        pkey = planet if planet in moons else next((k for k in moons if norm(k) == norm(planet)), None)
        return self._names_in_order(moons.get(pkey) if pkey is not None else None)

    @staticmethod
    def _names_in_order(values):
        """The texts of 1 to MAX_LOOKUP characters in a list, in its order, a second one `norm()` takes
        for the same name left out; () for anything that is not a list."""
        if not isinstance(values, list):
            return ()
        out, seen = [], set()
        for p in values:
            if isinstance(p, str) and p and len(p) <= MAX_LOOKUP and norm(p) not in seen:
                seen.add(norm(p))
                out.append(p)
        return tuple(out)

    def spot_by_places(self, place):
        """The spot whose `places` list holds this place key (an asteroid base of a base group), or
        None."""
        return self._pick_index()[1].get(place) if isinstance(place, str) else None

    def spot_by_body(self, body, system=None):
        """The planet or moon spot of this body (a place's `body` in locations.json), in `system`
        when one is given, or None."""
        if not isinstance(body, str) or not body:
            return None
        by_body = self._pick_index()[2]
        if system:
            return by_body.get((norm(body), norm(system)))
        return next((v for (b, _), v in by_body.items() if b == norm(body)), None)

    def spot_scan(self, spot):
        """Every reading a ship's scanner can get from the ship rocks at a spot:
        {"spot_known", "name", "groups": [{"label", "rows": [{"scan", "ore", "rocks", "alike"}]}],
        "hand": [signature, ...], "vehicle": [...]}. A row is one (ore, rocks) of a group: each cluster
        size of the rock the spot's row names (its own cluster preset), and the rock alone at 1 where
        the table gives it `alone`; ascending by scan, then ore. `alike` is that reading's look-alikes
        whose `same_spots` holds this spot, as (ore, scan). One group with no label, unless the spot
        has several rock mixes, each of one setting, the settings all different: then one group per
        mix, "Surface" before "Asteroids". `hand` and `vehicle` are the distinct per-rock signatures
        of the spot's hand-mined and ROC rocks. A row naming a rock the table lacks, or one with no
        signature or no cluster, is skipped. Cached per spot."""
        hit = self._cache["spot_scan"].get(spot)
        if hit is not None:
            return hit
        t = self._ore_table()
        sp = t["spots"].get(spot) if spot else None
        if not isinstance(sp, dict):
            return _remember(self._cache["spot_scan"], spot,
                             {"spot_known": False, "name": None, "groups": [], "hand": [], "vehicle": []})
        rows_of = sp.get("rocks") if isinstance(sp.get("rocks"), dict) else {}

        def rock(ore, code):
            o = t["ores"].get(ore)
            rk = (o.get("rocks") or {}).get(code) if isinstance(o, dict) and isinstance(o.get("rocks"), dict) else None
            return rk if isinstance(rk, dict) else None

        by_mix, settings = {}, {}
        for r in rows_of.get("ship") or []:
            if not (isinstance(r, tuple) and r[0] == "M" and len(r) >= 6):
                continue
            ore, code, mix, preset = r[1], r[2], r[4], r[5]
            rk = rock(ore, code)
            sig = _reading(rk.get("signature")) if rk else None
            cls = [c for c in rk.get("clusters") or [] if isinstance(c, dict)] if rk else []
            if not sig or not cls:
                continue
            own = [c for c in cls if c.get("preset") == preset] or cls
            reads = by_mix.setdefault(mix, {})
            settings.setdefault(mix, set()).add(rk.get("setting"))
            for c in own:
                found = [(z[1], z[3], z[4]) for z in c.get("sizes") or () if isinstance(z, tuple) and z[0] == "Z"]
                a = c.get("alone")
                if isinstance(a, tuple) and a[0] == "A":
                    found.append((1, a[1], a[2]))
                for n, scan, looks in found:
                    # A count of rocks, a scan and a look-alike's scan a row can word: `_reading`'s 1 to
                    # READING_MAX (stage P3's fix round, review T340: a 10**400 reached a row's count).
                    if not (_reading(n) and _reading(scan)):
                        continue
                    alike = [(x[1], x[2]) for x in looks if isinstance(x, tuple) and len(x) == 4 and x[0] == "L"
                             and isinstance(x[3], tuple) and spot in x[3] and _reading(x[2])]
                    key = (ore, n, scan)
                    if key in reads:
                        reads[key] = reads[key] + [x for x in alike if x not in reads[key]]
                    else:
                        reads[key] = alike
        mixes = [m for m in (sp.get("mixes") or []) if m in by_mix] + sorted(
            (m for m in by_mix if m not in (sp.get("mixes") or [])), key=lambda m: str(m))

        def group(label, keys):
            rows = {}
            for m in keys:
                for k, alike in by_mix[m].items():
                    rows[k] = rows[k] + [x for x in alike if x not in rows[k]] if k in rows else list(alike)
            return {"label": label, "rows": [{"scan": k[2], "ore": k[0], "rocks": k[1], "alike": v}
                                             for k, v in sorted(rows.items(), key=lambda kv: (kv[0][2], kv[0][0], kv[0][1]))]}
        labels = [SETTING_LABEL.get(next(iter(settings[m]))) if len(settings[m]) == 1 else None for m in mixes]
        if len(mixes) > 1 and None not in labels and len(set(labels)) == len(labels):
            groups = [group(lab, [m]) for lab, m in zip(labels, mixes)]
            groups.sort(key=lambda g: g["label"] != "Surface")
        else:
            groups = [group(None, mixes)] if mixes else []

        def sigs(mode):
            out = set()
            for r in rows_of.get(mode) or []:
                if isinstance(r, tuple) and r[0] == "M":
                    rk = rock(r[1], r[2])
                    if rk and _reading(rk.get("signature")):
                        out.add(rk["signature"])
            return sorted(out)
        result = {"spot_known": True, "name": sp.get("name") if isinstance(sp.get("name"), str) else None,
                  "groups": groups, "hand": sigs("hand"), "vehicle": sigs("vehicle")}
        return _remember(self._cache["spot_scan"], spot, result)

    def _salvage_table(self):
        if self._salvage is None:                  # read once; False: missing or not JSON
            data = _load(self.folder / "salvage.json", _salvage_hook)
            self._salvage = data if isinstance(data, dict) else False
            self._note("salvage", self._salvage is not False)
        return self._salvage or None

    def salvage_scan(self, spot):
        """The salvage readings a ship's scanner can get at a spot, from salvage.json: {"here",
        "name", "readings", "cargo"}: the spot's own readings with `here` true, or those of every
        preset (`any`) with `here` false when the table does not have the spot. A reading is
        {"kind", "name", "signature", "min", "max", "scan_min", "scan_max"}; `cargo` is the cargo
        containers' one value, or None. None when the table is missing or not JSON. Rows of
        another shape are skipped; a table of another shape raises nothing and gives no rows."""
        hit = self._cache["salvage_scan"].get(spot)
        if hit is not None:
            return hit or None
        data = self._salvage_table()
        if data is None:
            return None

        def reads(rows):
            out = []
            for r in rows if isinstance(rows, list) else ():
                if isinstance(r, tuple) and r[0] == "R" and isinstance(r[1], str) and all(_int(x) for x in r[3:]):
                    out.append({"kind": r[1], "name": r[2] if isinstance(r[2], str) else None, "signature": r[3],
                                "min": r[4], "max": r[5], "scan_min": r[6], "scan_max": r[7]})
            return out
        spots = data.get("spots") if isinstance(data.get("spots"), dict) else {}
        sp = spots.get(spot) if spot else None
        here = isinstance(sp, dict) and bool(reads(sp.get("readings")))
        if here:
            name, rows = sp.get("name") if isinstance(sp.get("name"), str) else None, reads(sp.get("readings"))
        else:
            anyr = data.get("any") if isinstance(data.get("any"), dict) else {}
            name, rows = None, reads(anyr.get("readings"))
        others = data.get("others") if isinstance(data.get("others"), dict) else {}
        cc = others.get("cargo_container") if isinstance(others.get("cargo_container"), dict) else {}
        result = {"here": here, "name": name, "readings": rows, "cargo": _int(cc.get("signature")) or None}
        return _remember(self._cache["salvage_scan"], spot, result)

    def spot_ores(self, spot, n=None):
        """The ship-mineable ores at a spot (for a Mining view with no plan and no picks), **the rarest
        tier first** (Legendary to Common), within one tier by name A to Z, an ore with no tier last
        (PLAN T277 §4.2, Q3, round 4: the share plays no part in the order; `rarest_key`): all of them,
        or the first `n`. Read from the one index (`spot_mix`, its entries whose mode is "ship"), so an
        ore two of the spot's rock mixes list is named once. [] for an unknown spot. Never raises."""
        ores = self._ore_table()["ores"]
        ship = [e[0] for e in self.spot_mix(spot) if e[2] == "ship"]

        def tier(o):
            t = ores.get(o).get("tier") if isinstance(ores.get(o), dict) else None
            return t if isinstance(t, str) else None
        out = sorted(ship, key=lambda o: rarest_key(tier(o), o))
        return out if n is None else out[:n]

    def ore_alikes(self, ore):
        """An ore's look-alikes anywhere (PLAN T277 §4.5, stage P3: a Mining card's `alike` with no
        place): for each cluster size of the ship rock that stands for it (`_ship_rock`, its first
        cluster preset, as `mining` reads it), every ore the table lists as reading within 1% of it,
        wherever that ore spawns. A tuple of (rocks, look-alike's name, its scan), in the sizes' order,
        then the table's; rocks and scan whole numbers from 1 to READING_MAX (`_reading`), the name a
        text of 1 to ORE_KEY_CHARS characters; anything else is passed over, and so is a size `mining`
        passes over (its rocks or scan not `_reading`'s, its chance not `_chance_ok`'s). () for a hand
        or ROC ore, an unknown ore, or a table that judges nothing. Never raises."""
        if not self.ore_table_has("ores"):
            return ()
        key = self._ore_key(ore)
        o = self._ore_table()["ores"].get(key) if key is not None else None
        rock = _ship_rock(o["rocks"]) if isinstance(o, dict) and isinstance(o.get("rocks"), dict) else None
        clusters = rock.get("clusters") if rock else None
        first = clusters[0] if isinstance(clusters, list) and clusters else None
        sizes = first.get("sizes") if isinstance(first, dict) else None
        out = []
        for z in sizes if isinstance(sizes, list) else ():
            if not (isinstance(z, tuple) and len(z) >= 5 and z[0] == "Z") or _reading(z[1]) is None \
                    or _reading(z[3]) is None or not _chance_ok(z[2]):
                continue
            for a in z[4] if isinstance(z[4], tuple) else ():
                if isinstance(a, tuple) and len(a) >= 3 and isinstance(a[1], str) and \
                        0 < len(a[1]) <= ORE_KEY_CHARS and _reading(a[2]) is not None:
                    out.append((z[1], a[1], a[2]))
        return tuple(out)

    def mining_spot(self, place):
        """The ores.json spot for a place: the place itself, or its asteroid field ('cru-l5' ->
        'cru-l5-field': a leg to an L-point names the station's code)."""
        if not place or not isinstance(place, str):
            return None
        spots = self._ore_table()["spots"]
        for cand in (place, place + "-field", re.sub(r"-field$", "", place)):
            if cand in spots:
                return cand
        return None

    # -- crafting ------------------------------------------------------------------------------

    def _crafting_table(self):
        """crafting.json's ores, read on first use (kept here, not in __init__: one table, one attribute)."""
        t = getattr(self, "_crafting", None)
        if t is None:
            data = _load(self.folder / "crafting.json", _crafting_hook)
            ok = isinstance(data, dict) and isinstance(data.get("ores"), dict)
            rows = {k: v for k, v in (data["ores"].items() if ok else ())
                    if isinstance(k, str) and isinstance(v, tuple) and v[0] == "C" and v[1] is not None}
            t = self._crafting = {"ores": rows, "norm": {norm(k): k for k in rows}}
            self._note("crafting", ok)
        return t

    def crafts(self, ore, card=False):
        """What an ore crafts, worded for the page (plan T277 §4.10), from crafting.json (game data,
        written by tools/guide_catalog.py dashboard). For the catalog's rows {"count", "kinds",
        "value"}; for a Mining card (card=True) {"count", "kinds", "stats", "top"}. `kinds` names the
        first three kinds with their counts, cut at 80 characters; `stats` is "Quality moves ..." (null
        when the ore's quality moves no stat in any of them); `top` names the item that takes the most
        ("Most: <item>, 2.08 SCU", or "7 pieces" for a count), within 80 characters; `count` is at most
        five digits. Null when the table is missing or unreadable, for an ore it lacks (no player
        blueprint takes it), and for an ore whose `blueprints` or a kind's `count` is not a whole number
        from 0 to 99,999 (or whose kinds are malformed). `top` is null when a top row's item is not a
        name, its amount not a finite number above 0, or its unit not "SCU" or "count"; `stats` is null
        when it is not a list of labels (`_crafting_hook`). Nothing raises. A new dict on every call."""
        t = self._crafting_table()
        if not isinstance(ore, str) or not ore:
            return None
        key = ore if ore in t["ores"] else t["norm"].get(norm(ore))
        row = t["ores"].get(key) if key else None
        if row is None:
            return None
        _, count, kinds, stats, top = row
        kinds = [k for k in kinds if k[1] and k[2] is not None]
        kinds_text = _cut_line(", ".join("%s %d" % (k[1], k[2]) for k in kinds[:CRAFT_KINDS]))
        if not card:
            return {"count": str(count), "kinds": kinds_text, "value": count}
        most = None
        if top:
            tail = ", " + _amount_text(top[0][2], top[0][3])
            room = CRAFT_TEXT - len("Most: ") - len(tail)
            most = _cut_line("Most: " + _cut_line(top[0][1], room) + tail)    # the outer cut: a bound, always
        return {"count": str(count), "kinds": kinds_text,
                "stats": _cut_line("Quality moves " + ", ".join(stats)) if stats else None,
                "top": most}

    # -- blueprints (stage AC1): blueprints.json, read at the first lookup ---------------

    def _blueprint_table(self):
        """blueprints.json's rows by key, in the table's order, read on first use: a row of the wrong shape
        (`_blueprints_hook`) and every row of a key the table names twice are left out. `ok`: the file was
        read and `rows` is a list."""
        t = getattr(self, "_bps", None)
        if t is None:
            data = _load(self.folder / "blueprints.json", _blueprints_hook)
            ok = isinstance(data, dict) and isinstance(data.get("rows"), list)
            good = [r for r in (data["rows"] if ok else ()) if isinstance(r, tuple) and r[0] == "B"]
            seen = {}
            for r in good:
                seen[r[1]] = seen.get(r[1], 0) + 1
            rows = {r[1]: r for r in good if seen[r[1]] == 1}
            t = self._bps = {"ok": ok, "rows": rows, "norm": _norm_index(rows), "pools": None}
            self._note("blueprints", ok)
        return t

    def has_blueprints(self):
        """True when blueprints.json was read and its `rows` is a list."""
        return self._blueprint_table()["ok"]

    def _blueprint_key(self, key):
        t = self._blueprint_table()
        if not isinstance(key, str) or not key or len(key) > MAX_LOOKUP:
            return None
        if key in t["rows"]:
            return key
        return t["norm"].get(norm(key))

    def blueprint(self, key):
        """A blueprint's row as a new dict with every field of the table (BP_FIELDS; `needs` a list of
        dicts with BP_NEED_FIELDS), `key` in the table's own spelling: `key` is compared exactly, then
        through `names.norm()` where that form is one row's alone. None for a key the table lacks, a
        value that is not a text, a text over MAX_LOOKUP, or a missing table."""
        k = self._blueprint_key(key)
        if k is None:
            return None
        r = self._blueprint_table()["rows"][k]
        out = dict(zip(BP_FIELDS, r[1:]))
        out["needs"] = [dict(zip(BP_NEED_FIELDS, n[1:])) for n in r[8]]
        out["stats"], out["pools"] = list(r[9]), list(r[10])
        return out

    def blueprint_keys(self):
        """The blueprints' keys in the table's order; () with no table."""
        return tuple(self._blueprint_table()["rows"])

    def _pool_index(self):
        """{pool: {family: (chance, size, pool)}}: per reward pool, each brief-table family whose contracts
        hand it out, with the entry of the highest chance (then the smaller size, then the pool's name).
        A sub row reads its parent's row, as `brief_row` does; a chance counts only as `_bp_chance` says.
        Made once, at the first `families_awarding`."""
        bt = self._blueprint_table()
        if bt["pools"] is None:
            t = self._brief_table()
            index = {}
            for fam, members in t.members.items():
                for internal in members:
                    row = t.contracts.get(internal)
                    parent = _field(row, "sub_of")
                    src = t.contracts.get(parent) if isinstance(parent, str) else None
                    entries = _field(src if src is not None else row, "blueprints")
                    if not isinstance(entries, tuple) or isinstance(entries, _Obj):
                        continue
                    for e in entries:
                        pool, chance = _field(e, "pool"), _bp_chance(_field(e, "chance"))
                        if not isinstance(pool, str) or chance is None:
                            continue
                        size = _field(e, "size")
                        size = size if isinstance(size, int) and not isinstance(size, bool) else None
                        got = index.setdefault(pool, {})
                        new = (chance, size, pool)
                        if fam not in got or _award_order(new) < _award_order(got[fam]):
                            got[fam] = new
            bt["pools"] = index
        return bt["pools"]

    def families_awarding(self, key):
        """The contract families whose contracts hand out a reward pool that holds the blueprint:
        one row a family, from its entry with the highest chance (a tie: the smaller pool, then
        the pool's name), as [{"family", "giver", "shape", "chance", "pool_size"}], the highest chance
        first, then the smaller pool, then the family's key. `giver` and `shape` are the family row's
        `giver` and `shape_word`; `pool_size` the entry's `size`, None when not a whole number. A chance
        counts when it is a finite number above 0 and at most 1. [] when the tables were read and no
        family hands it out; None when either table is missing or the blueprint table lacks the key."""
        k = self._blueprint_key(key)
        if k is None or not self.has_briefs():
            return None
        index = self._pool_index()
        best = {}
        for pool in self._blueprint_table()["rows"][k][10]:
            for fam, entry in index.get(pool, {}).items():
                if fam not in best or _award_order(entry) < _award_order(best[fam]):
                    best[fam] = entry
        t, out = self._brief_table(), []
        for fam, (chance, size, _pool) in best.items():
            row = t.families.get(fam)
            giver, shape = _field(row, "giver"), _field(row, "shape")      # `family()`'s giver and shape_word
            out.append({"family": fam, "giver": giver if isinstance(giver, str) else None,
                        "shape": t.shapes.get(shape) if isinstance(shape, str) else None,
                        "chance": chance, "pool_size": size})
        out.sort(key=lambda r: (-r["chance"], r["pool_size"] is None, r["pool_size"] or 0, r["family"]))
        return out

    # -- the mining modules (T544): mining.json, read at the first lookup that needs it ---------
    #
    # mining.json (T544 stage R, written by reference/build_reference.py from mining.hand.json and
    # the game's records) holds each ore's module setup for the Golem's laser: the default pair, the
    # harder rungs, the gadget. Kept: `_meta.build`, `mass_proven`, the table's `tools` (the tool for
    # each rock class, T657 stage D; `mining_tools`), and each ore's `mode`, `modes`, `setup`, `harder`
    # and `gadget` as the table has them (`MINING_KEEP`; `modules.block` reads and checks them). The table is set aside whole, judging no ore, when it is missing or not JSON
    # ("missing"), has no `ores` object or no `_meta.build` ("unreadable"), or is of another build
    # than ores.json's `_meta.build`, or ores.json's build cannot be read ("stale: ..."): its rungs
    # were worked out from other records. The reason is noted once in `loaded` ("mining (stale: built
    # for 4.10.1, ores.json for 4.10.2)"), which the service's status lists as `reference_tables`;
    # never per ore. Nothing here raises.

    MINING_KEEP = ("mode", "modes", "setup", "harder", "gadget")

    def _mining_table(self):
        t = getattr(self, "_mining", None)
        if t is None:
            data = _load(self.folder / "mining.json")
            meta = data.get("_meta") if isinstance(data, dict) else None
            build = meta.get("build") if isinstance(meta, dict) else None
            ores = data.get("ores") if isinstance(data, dict) else None
            if data is None:
                why = "missing"
            elif not isinstance(ores, dict) or not _text_ok(build):
                why = "unreadable"
            else:
                theirs = _head_meta(self.folder / "ores.json").get("build")
                if not _text_ok(theirs):
                    why = "stale: ores.json's build unknown"
                elif theirs != build:
                    why = "stale: built for %s, ores.json for %s" % (_cut_line(clean_text(build), 40),
                                                                    _cut_line(clean_text(theirs), 40))
                else:
                    why = None
            rows = {} if why else {k: {f: v[f] for f in self.MINING_KEEP if f in v}
                                   for k, v in ores.items() if isinstance(k, str) and isinstance(v, dict)}
            tools = None if why else data.get("tools")
            t = self._mining = {"why": why, "mass_proven": not why and data.get("mass_proven") is True,
                                "tools": tools if isinstance(tools, dict) else {},
                                "ores": rows, "norm": {norm(k): k for k in rows}}
            self.loaded.append("mining (%s)" % why if why else "mining")
        return t

    def mining_why(self):
        """Why mining.json judges no ore ("missing", "unreadable", "stale: ..."), or None when it was
        read and is of ores.json's build."""
        return self._mining_table()["why"]

    def mining_mass_proven(self):
        """True only when mining.json is in use and its `mass_proven` is exactly true: only then is a
        mass from it shown (T544 PLAN 4.1: the scale of its masses is not yet confirmed in play)."""
        return self._mining_table()["mass_proven"]

    def mining_tools(self):
        """mining.json's `tools` (the tool for each rock class: `ship`, `vehicle`, `hand`, and `hand_first`;
        T657 stage D) as the table has it (the table's own: a caller copies before it changes anything),
        when it is an object and the table is in use (`mining_why()` is None); else {}. Never raises."""
        try:
            return self._mining_table()["tools"]
        except Exception:                # noqa: BLE001 - a fault costs the tools ({}), never the caller's
            return {}

    def mining_entry(self, ore):
        """mining.json's entry for an ore (matched as `norm()` matches names): a dict of the
        `MINING_KEEP` keys the table has, as it has them (the table's own: a caller copies before it
        changes anything); None for an ore the table does not have, or with the table set aside."""
        t = self._mining_table()
        if not isinstance(ore, str) or not ore or len(ore) > MAX_LOOKUP:
            return None
        key = ore if ore in t["ores"] else t["norm"].get(norm(ore))
        return t["ores"].get(key) if key is not None else None

    # -- the brief table, the pay estimates, the law table (stage FW3) ---------
    #
    # briefs.json is read once, at the first lookup that needs it, through `_briefs_hook` (each
    # object kept as a `_Obj`, its site rows cut to what `site_for` answers with, no encounter's
    # `classes`); pay.json (git-ignored, beside prices.json in data/reference/) and law.json
    # each at their own first use. A file that is missing, not JSON or of the wrong shape gives an
    # empty table: every lookup answers None (`has_briefs` false) and nothing raises. A
    # table built before stage FW2b or FW2c (no `sites`, `encounters` empty, null keys) is normal:
    # those answers are None. Each answer is a new dict, the table's own spelling in it; nothing a
    # caller passes in reaches an answer but through the table's key.

    def _brief_table(self):
        t = getattr(self, "_briefs", None)
        if t is None:
            t = self._briefs = _Briefs(_load(self.folder / "briefs.json", _briefs_hook({})))
            self._note("briefs", t.ok)
        return t

    def has_briefs(self):
        """True when briefs.json was read and holds a `families` object."""
        return self._brief_table().ok

    def _family_key(self, key):
        t = self._brief_table()
        if not isinstance(key, str) or not key or len(key) > MAX_LOOKUP:
            return None
        if key in t.families:
            return key
        return t.norm_family.get(norm(key))

    def family(self, key):
        """A family's row with `key` (the table's own spelling; `key` is compared
        through `names.norm()`, and two keys of the table that compare equal answer only to their
        own spelling), `shape_word` (from `shapes`) and `ladder_name` (the ladder's `name`) added,
        or None."""
        t = self._brief_table()
        k = self._family_key(key)
        if k is None:
            return None
        out = _thaw(t.families[k])
        shape, ladder = out.get("shape"), out.get("ladder")
        lad = t.ladders.get(ladder) if isinstance(ladder, str) else None
        out.update(key=k, shape_word=t.shapes.get(shape) if isinstance(shape, str) else None,
                   ladder_name=lad.get("name") if isinstance(lad, dict) and isinstance(lad.get("name"), str) else None)
        return out

    def family_span(self, key, up_to=None):
        """The family's row (`family`) with every span and three-word flag, `contracts`,
        `tiers`, `systems`, `pay_kind` and `blueprints` worked out again over exactly its contracts
        (its rows, sub rows included, as the builder counts them) at or below `up_to` in `tiers`'
        order; the contracts with no tier word are then left out. `up_to` None is the whole family.
        `up_to` is added. None for a family the table lacks, and for an `up_to` the family's `tiers`
        lack. `board` and `guild` (T1076: where the contracts are taken, and their guild's ranks and standing)
        are worked out again too. `ladder`, `offered`, `site` and the family's own words (giver, shape, kind, view,
        setting, lawful) stay the whole family's: no row carries the first two, and `site` is a
        summary of the sites table, not a figure."""
        got = self._span_rows(key, up_to)
        if got is None:
            return None
        fam, rows = got
        fam.update(_span_part(rows, self._brief_table().tiers), up_to=up_to)
        return fam

    def _span_rows(self, key, up_to):
        """(the family's row, its frozen rows at or below `up_to`): the rows of `_span_names`, which
        `family_span`, `family_group` and `family_contracts` read; None for a family the table lacks
        or an `up_to` its `tiers` lack."""
        got = self._span_names(key, up_to)
        if got is None:
            return None
        fam, names = got
        t = self._brief_table()
        return fam, [t.contracts[i] for i in names]

    def _span_names(self, key, up_to):
        """(the family's row, the internal names of its rows, sub rows included, at or below `up_to`
        in `tiers`' order, in the table's order): the one selection of a part of a family. The rows
        with no tier word are left out when `up_to` is given. None for a family the table lacks or an
        `up_to` its `tiers` lack."""
        t = self._brief_table()
        k = self._family_key(key)
        if k is None:
            return None
        fam = self.family(k)
        names = t.members.get(k, ())
        if up_to is not None:
            tiers = fam.get("tiers") if isinstance(fam.get("tiers"), dict) else {}
            if not isinstance(up_to, str) or up_to not in tiers or up_to not in t.tiers:
                return None
            allowed = set(t.tiers[:t.tiers.index(up_to) + 1])
            names = tuple(i for i in names if _field(t.contracts[i], "tier") in allowed)
        return fam, tuple(names)

    def family_group(self, key, up_to=None):
        """How many of a family's contracts the record rates not soloable (ruling U38), over
        exactly the rows `family_span(key, up_to)` covers: {"of", "at", "unrated", "tiers": {tier:
        {"of", "at", "unrated"}}}. A row is not soloable when its `mental`, its `risk` or its `skill`
        is the rating 7 (`GROUP_STEP`), whatever the other two hold; with none of the three at 7 it is
        unrated when any of them is no rating (a rating is an int from 1 to 7: null, a bool, a text,
        7.0, a 0 and an 8 are none), and rated when all three are ratings (`_group_count`). `tiers` has
        one entry per tier word the rows carry, in the table's tier order; rows with no
        tier word count in the top figures only. None exactly where `family_span` answers None."""
        got = self._span_rows(key, up_to)
        if got is None:
            return None
        _fam, rows = got
        by = {}
        for r in rows:
            tier = _field(r, "tier")
            if isinstance(tier, str):
                by.setdefault(tier, []).append(r)
        out = _group_count(rows)
        out["tiers"] = {tier: _group_count(by[tier]) for tier in self._brief_table().tiers if tier in by}
        return out

    def brief_row(self, internal):
        """A contract's row alone (a sub row: its parent's row, with `sub_of`), its `encounter` still
        the key; None for a contract the table lacks. Nothing is inferred from the name."""
        t = self._brief_table()
        if not isinstance(internal, str) or len(internal) > MAX_LOOKUP or internal not in t.contracts:
            return None
        row = t.contracts[internal]
        parent = _field(row, "sub_of")
        src = t.contracts.get(parent) if isinstance(parent, str) else None
        out = _thaw(src if src is not None else row)
        if src is not None:
            out["sub_of"] = parent
        return out

    def brief(self, internal):
        """{"contract": the row (`brief_row`), "family": `family(row's family)`}, or None. The row's
        `encounter` is the object the table's `encounters` holds under its key, without `classes`
        and `classes_src` (ruling U36), None where the key is null or names nothing."""
        row = self.brief_row(internal)
        if row is None:
            return None
        t = self._brief_table()
        key = row.get("encounter")
        enc = t.encounters.get(key) if isinstance(key, str) else None
        row["encounter"] = _thaw(enc) if enc is not None else None
        fam = row.get("family")
        return {"contract": row, "family": self.family(fam) if isinstance(fam, str) else None}

    def ladder(self, key):
        """{"name", "scope", "ranks"} of a ladder (`key` compared as `family` compares), or None;
        each part None when the table's is not a text (`ranks`: a list of texts)."""
        t = self._brief_table()
        if not isinstance(key, str) or not key or len(key) > MAX_LOOKUP:
            return None
        k = key if key in t.ladders else t.norm_ladder.get(norm(key))
        lad = t.ladders.get(k) if k else None
        if lad is None:
            return None
        ranks = lad.get("ranks")
        return {"name": lad.get("name") if isinstance(lad.get("name"), str) else None,
                "scope": lad.get("scope") if isinstance(lad.get("scope"), str) else None,
                "ranks": list(ranks) if isinstance(ranks, list) and all(isinstance(r, str) for r in ranks) else None}

    def site_facts(self, site):
        """{"where", "own_people", "own_not_hostile"} of one site of the table's `sites`, or None.
        `where` is "indoors", "open" or "mixed" (stage MIX, MX-R3: open ground and an enclosed part of
        the place's own, shown "Partly indoors"), None for any other word or none (a table from a later
        build then reads "?", never an error); `own_people` (stage TR1, ruling U42) is True
        where the site's `own` is an object, False where it is null, None for a site row without
        `own` or with one of another type; `own_not_hostile` is the site's `own.not_hostile` (True,
        False, None), False for a site whose `own` is null (no own people: none of them is not
        hostile), None for a site row without `own`."""
        t = self._brief_table()
        s = t.sites.get(site) if isinstance(site, str) else None
        if s is None:
            return None
        where = _field(s, "where")
        own = _field(s, "own", _NO)
        if own is _NO or (own is not None and not isinstance(own, _Obj)):
            people, nh = None, None
        elif own is None:
            people, nh = False, False
        else:
            people = True
            nh = _field(own, "not_hostile")
            nh = nh if isinstance(nh, bool) else None
        return {"where": where if where in SITE_WORDS else None, "own_people": people,
                "own_not_hostile": nh}

    def site_for(self, internal, text=None):
        """A held contract's site: of the contract's `sites`, the
        candidates are those whose `name` fits `text` (compared through `names.norm()`; the filler
        `~mission(...)` fits any text), or all of them while `text` is None. {"candidates": n,
        "where", "own_people", "own_not_hostile"}, each fact only when every candidate has the same
        non-null value (`site_facts`), else None: `where` is one of `site_facts`' three words, "indoors",
        "open" or "mixed", only when every candidate reads that word (candidates "open" and "mixed" read
        None, and so "?"; no rule merges two words, MX-R3). None for a contract the table lacks, a contract
        whose `sites` is null, and a table built before stage FW2b (no `sites` object)."""
        t = self._brief_table()
        row = self.brief_row(internal)
        if row is None or not t.has_sites or not isinstance(row.get("sites"), list):
            return None
        keys = list(dict.fromkeys(k for k in row["sites"] if isinstance(k, str)))
        if text is None:
            cand = keys
        elif not isinstance(text, str) or len(text) > MAX_LOOKUP:
            cand = []
        else:
            want = norm(text)
            cand = [k for k in keys if _name_fits(_field(t.sites.get(k), "name"), want)]
        facts = [self.site_facts(k) or {} for k in cand]
        return {"candidates": len(cand), "where": _agreed([f.get("where") for f in facts]),
                "own_people": _agreed([f.get("own_people") for f in facts]),
                "own_not_hostile": _agreed([f.get("own_not_hostile") for f in facts])}

    def family_keys(self):
        """The families' keys in the table's order; () with no table."""
        return tuple(self._brief_table().families)

    def boards(self):
        """Where the contract boards stand (briefs.json `boards`, 5.0): {"system", "body", "halls": how many, "sites":
        the halls' sites by the names the star map shows (T1081), in the table's order ([] with none)}, each other
        None when the table's is of another type; None with a table that knows no boards (an older build's)."""
        b = self._brief_table().boards
        if b is None:
            return None
        halls = b.get("halls")
        return {"system": b["system"] if isinstance(b.get("system"), str) else None,
                "body": b["body"] if isinstance(b.get("body"), str) else None,
                "halls": len(halls) if isinstance(halls, list) else None,
                "sites": [x["site"] for x in halls if isinstance(x, dict) and isinstance(x.get("site"), str) and x["site"]]
                if isinstance(halls, list) else []}

    def guild(self, key):
        """{"name", "ranks", "from"} of a guild of the table (`from`: the standing each rank starts at), a new
        object, or None. `key` is the table's own."""
        g = self._brief_table().guilds.get(key) if isinstance(key, str) else None
        if g is None:
            return None
        return {"name": g["name"] if isinstance(g.get("name"), str) else None,
                "ranks": [x for x in g["ranks"] if isinstance(x, str)] if isinstance(g.get("ranks"), list) else [],
                "from": list(g["from"]) if isinstance(g.get("from"), list) else []}

    def board_wheres(self, key, up_to=None):
        """How many of a family's board contracts carry each `where` word (None: the record gives none), over
        exactly the rows `family_span(key, up_to)` covers; {} with no board contract, or where that answers None."""
        got = self._span_rows(key, up_to)
        out = {}
        for r in got[1] if got is not None else ():
            b = _field(r, "board")
            if isinstance(b, _Obj):
                w = _field(b, "where")
                w = w if w in SITE_WORDS else None
                out[w] = out.get(w, 0) + 1
        return out

    def family_contracts(self, key, up_to=None):
        """The internal names of a family's rows (sub rows included), in the table's order; (). With
        `up_to` (a tier's key, "Hard"): exactly the rows `family_span(key, up_to)` covers (stage CB1,
        ruling U83), () where that answers None."""
        if up_to is None:
            k = self._family_key(key)
            return tuple(self._brief_table().members.get(k, ())) if k else ()
        got = self._span_names(key, up_to)
        return got[1] if got is not None else ()

    def scale_word(self, scale, step):
        """The word of step `step` (counted from 1) of the table's scale `scale`, or None."""
        words = self._brief_table().scales.get(scale) if isinstance(scale, str) else None
        if not words or not isinstance(step, int) or isinstance(step, bool) or not 1 <= step <= len(words):
            return None
        return words[step - 1]

    def _pay_table(self):
        p = getattr(self, "_pay", None)
        if p is None:
            data = _load(self.prices_path.with_name("pay.json"), _pay_hook)
            meta = data.get("_meta") if isinstance(data, dict) else None
            figures = data.get("pay") if isinstance(data, dict) else None
            ok = isinstance(meta, dict) and isinstance(figures, dict) and _text_ok(meta.get("change")) \
                and _text_ok(meta.get("source")) and _day_ok(meta.get("fetched"))
            p = self._pay = {"ok": ok, "change": meta["change"] if ok else None,
                             "source": clean_text(meta["source"]) if ok else None,
                             "fetched": meta["fetched"] if ok else None,
                             "pay": {k: v for k, v in figures.items() if isinstance(k, str) and _figure_ok(v)}
                             if ok else {}}
            self._note("pay", ok)
        return p

    def _contracts_change(self):
        c = getattr(self, "_c_change", _NO)
        if c is _NO:
            c = self._c_change = _head_change(self.folder / "contracts.json")
        return c

    def _pay_live(self):
        p = self._pay_table()
        return p if p["ok"] and p["change"] == self._contracts_change() else None

    def pay_estimate(self, internal):
        """SCMDB's estimate for a contract, a number above 0, or None: only when
        pay.json was read, is well formed (`_meta` with `change`, `source` and a `fetched` day, `pay`
        an object) and its `_meta.change` equals contracts.json's. A sub row without a figure of its
        own takes its parent's. Never worded here: whoever words it writes "est." and names
        `pay_source()`."""
        p = self._pay_live()
        if p is None or not isinstance(internal, str):
            return None
        v = p["pay"].get(internal)
        if v is None:
            parent = _field(self._brief_table().contracts.get(internal), "sub_of")
            v = p["pay"].get(parent) if isinstance(parent, str) else None
        return v

    def pay_source(self):
        """{"source", "fetched"} of the estimates under `pay_estimate`'s condition, else None."""
        p = self._pay_live()
        return {"source": p["source"], "fetched": p["fetched"]} if p else None

    def _law_table(self):
        t = getattr(self, "_law", None)
        if t is None:
            data = _load(self.folder / "law.json", _law_hook)
            inf = data.get("infractions") if isinstance(data, dict) else None
            rows = {k: v for k, v in inf.items() if isinstance(k, str) and isinstance(v, tuple) and v and v[0] == "L"} \
                if isinstance(inf, dict) else {}
            t = self._law = {"rows": rows, "norm": _norm_index(rows)}
            self._note("law", isinstance(inf, dict))
        return t

    def infraction(self, name):
        """{"name", "felony", "fine_x", "lifetime"} of a crime from law.json, by the name the log's notice
        prints (compared through `names.norm()`), or None. `felony` is True, False or None; `fine_x`
        and `lifetime` numbers or None (`lifetime` the record's own figure, in a unit neither the
        records nor the game's text name); `name` the entry's own, else its key."""
        t = self._law_table()
        if not isinstance(name, str) or not name or len(name) > MAX_LOOKUP:
            return None
        k = name if name in t["rows"] else t["norm"].get(norm(name))
        if k is None:
            return None
        _, own, felony, fine_x, lifetime = t["rows"][k]
        return {"name": own if _text_ok(own) else k, "felony": felony if isinstance(felony, bool) else None,
                "fine_x": _figure_or_none(fine_x), "lifetime": _figure_or_none(lifetime)}

    # -- the ship weapons' names (stage EN of plan T1049) ---------------------------------------

    def _weapon_table(self):
        t = getattr(self, "_weapons", None)
        if t is None:
            data = _load(self.folder / "ship_weapons.json", _weapons_hook)
            rows = data.get("weapons") if isinstance(data, dict) else None
            t = self._weapons = {k: v for k, v in rows.items() if isinstance(v, tuple) and v[0] == "W"} \
                if isinstance(rows, dict) else {}
            self._note("ship_weapons", isinstance(rows, dict))
        return t

    def ship_weapon(self, name):
        """{"class", "name", "size", "kind"} of a ship weapon from ship_weapons.json, by the name the telemetry
        stream gives it: the weapon's class as it is, else the class with the entity id behind it taken
        off (WEAPON_ID_RE, once), else None. Nothing is guessed from the parts of a name, so a class the
        table lacks, one that only differs in case, a name that is no text and a missing table all answer
        None, and the caller shows what it has. `name` is the game's display name ("CF-117 Bulldog
        Repeater"), `size` a whole number or None, `kind` the table's word ("gun", "missile rack",
        "mining laser"...) or None. A new dict each call."""
        if not isinstance(name, str) or not name or len(name) > MAX_LOOKUP:
            return None
        t = self._weapon_table()
        cls = name if name in t else WEAPON_ID_RE.sub("", name)
        row = t.get(cls)
        return {"class": cls, "name": row[1], "size": row[2], "kind": row[3]} if row is not None else None

    # -- the goods catalog's reading of the price table (stage FW3) ---------------

    def price_commodities(self):
        """The price table's commodity names, A to Z; () with no table."""
        return tuple(sorted(self._price_table(), key=lambda n: (str(n).casefold(), str(n))))

    def goods_prices(self, commodity):
        """A commodity's prices over the rows that count (a place text, a day 'YYYY-MM-DD', the
        figure a finite number above 0): {"buy": the lowest buy, "sell": the highest sell, each
        {"place", "system", "price", "date"} or None (ties: the newer day, then the place A to Z),
        "at": {place: {"buy": that place's lowest, "sell": its highest, "buy_date", "sell_date"}}};
        None when no row counts. `buy_date` and `sell_date` (stage CG1b, the addendum's DK2) are the
        raw day ('YYYY-MM-DD') of the row the place's `buy` and `sell` came from, among rows with the
        same figure the newer day (`sells`' rule), None where the figure is None; all four keys are
        always there. `commodity` is the table's own name (no alias)."""
        rows = self._price_table().get(commodity) if isinstance(commodity, str) else None
        systems = self._price_systems or {}
        buy = sell = None
        at = {}
        for r in rows or ():
            if not _dated_row(r):
                continue
            b = r[2] if _figure_ok(r[2]) else None
            s = r[3] if _figure_ok(r[3]) else None
            if b is None and s is None:
                continue
            here = at.setdefault(r[1], {"buy": None, "sell": None, "buy_date": None, "sell_date": None})
            if b is not None:
                if here["buy"] is None or (b, _neg_day(r[4])) < (here["buy"], _neg_day(here["buy_date"])):
                    here["buy"], here["buy_date"] = b, r[4]
                if buy is None or (b, _neg_day(r[4]), r[1]) < (buy[2], _neg_day(buy[4]), buy[1]):
                    buy = r
            if s is not None:
                if here["sell"] is None or (-s, _neg_day(r[4])) < (-here["sell"], _neg_day(here["sell_date"])):
                    here["sell"], here["sell_date"] = s, r[4]
                if sell is None or (-s, _neg_day(r[4]), r[1]) < (-sell[3], _neg_day(sell[4]), sell[1]):
                    sell = r
        if not at:
            return None

        def entry(r, i):
            return None if r is None else {"place": r[1], "system": systems.get(r[1]), "price": r[i], "date": r[4]}
        return {"buy": entry(buy, 2), "sell": entry(sell, 3), "at": at}

    def sells(self, place):
        """What a terminal at `place` sells (stage CG1b, ruling U107): a tuple of
        {"commodity", "buy", "date"}, one for each commodity with a row at `place` that counts on the
        buy side exactly as `goods_prices` counts one (the place a text, the day 'YYYY-MM-DD', `buy` a
        finite number above 0): that place's lowest `buy` (among equal, the newer day), with that
        row's own day, by the commodity's name A to Z (as `price_commodities` orders them). () for a
        place that is not a text or is empty, no table, nothing sold. Never raises on a damaged
        table: a row of another shape is skipped. It keeps nothing (no index, no cache).
        Crowd-reported (UEX), so dated."""
        if not isinstance(place, str) or not place:
            return ()
        table = self._price_table()
        out = []
        for name, rows in table.items() if isinstance(table, dict) else ():
            low = None
            for r in rows if isinstance(rows, (tuple, list)) else ():
                if _dated_row(r) and r[1] == place and _figure_ok(r[2]) and \
                        (low is None or (r[2], _neg_day(r[4])) < (low[2], _neg_day(low[4]))):
                    low = r
            if low is not None:
                out.append({"commodity": name, "buy": low[2], "date": low[4]})
        out.sort(key=lambda e: (str(e["commodity"]).casefold(), str(e["commodity"])))
        return tuple(out)

    def trades_at(self, place):
        """Does the price table trade at `place` (stage CG1b, ruling U111: the picks block's
        `goods.here`)? True when it has at least one row at `place` that counts on either side as
        `goods_prices` counts one (the place a text, the day 'YYYY-MM-DD', the `buy` or the `sell` a
        finite number above 0); false for no table, a place that is not a text or is empty, nothing
        there. Never raises on a damaged table. It keeps nothing."""
        if not isinstance(place, str) or not place:
            return False
        table = self._price_table()
        for rows in table.values() if isinstance(table, dict) else ():
            for r in rows if isinstance(rows, (tuple, list)) else ():
                if _dated_row(r) and r[1] == place and (_figure_ok(r[2]) or _figure_ok(r[3])):
                    return True
        return False


# -- the brief table's slim form (stage FW3) -------------------------------------------------------

class _Obj(tuple):
    """A JSON object of the brief table, kept slim in one tuple: (keys, value, value, ...), `keys`
    one tuple shared by every object with the same keys, the values frozen (a list as a tuple, every
    text interned)."""
    __slots__ = ()


_NO = object()                     # "not there", where None is an answer
_INDEX = {}                        # a keys tuple -> {key: its place}, made at a lookup
_FILLER = re.compile(r"~mission\([^)]*\)")
_META_KEEP = ("build", "change", "units")
_SITE_KEEP = ("name", "where", "own")
SITE_WORDS = ("indoors", "open", "mixed")   # the `where` words `site_facts` passes (MX-R3); any other: None
_SPAN_FIELDS = ("rank", "crimestat", "skill", "mental", "risk", "knowledge", "expected", "deadline", "buy_in",
                "rep", "pay", "items", "waves")    # the builder's BRIEF_SPAN_FIELDS
_HEAD = 65536                      # how much of contracts.json is read for its `_meta.change`
_HEAD_RE = re.compile(r'\s*\{\s*"_meta"\s*:\s*')
_DAY_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def _frozen(v):
    if isinstance(v, list):
        return tuple(_frozen(x) for x in v)
    return _I(v) if isinstance(v, str) else v


def _briefs_hook(keys):
    """The object hook of briefs.json: `_meta` cut to build, change and units; a site row to its
    name, where and own, its own people to `not_hostile`; an encounter without `classes` and
    `classes_src`; every object then frozen (`_Obj`). `keys` shares the key tuples within one read."""
    def hook(d):
        if "generated_by" in d or ("build" in d and "change" in d):
            return {k: _thaw(d[k]) for k in _META_KEEP if k in d}
        if "not_hostile" in d:
            d = {"not_hostile": d["not_hostile"]}
        elif "where_src" in d or ("types" in d and "name" in d):
            d = {k: d[k] for k in _SITE_KEEP if k in d}
        elif "groups" in d or "people" in d:
            d.pop("classes", None)
            d.pop("classes_src", None)
        k = tuple(d)
        k = keys.setdefault(k, tuple(_I(x) for x in k))
        return _Obj((k,) + tuple(_frozen(v) for v in d.values()))
    return hook


def _award_order(entry):
    """The order of a pool entry (chance, size, pool) within one family: the highest chance, then the
    smaller size (none last), then the pool's name A to Z."""
    chance, size, pool = entry
    return (-chance, size is None, size or 0, pool)


def _thaw(x):
    """A frozen value as JSON: an `_Obj` as a dict, a tuple as a list (new objects every time)."""
    if isinstance(x, _Obj):
        return {k: _thaw(v) for k, v in zip(x[0], x[1:])}
    if isinstance(x, tuple):
        return [_thaw(v) for v in x]
    return x


def _field(o, key, default=None):
    """One value of an `_Obj` (frozen), `default` when `o` is not one or lacks `key`."""
    if not isinstance(o, _Obj):
        return default
    keys = o[0]
    ix = _INDEX.get(keys)
    if ix is None:
        if len(_INDEX) > 4096:
            _INDEX.clear()
        ix = _INDEX[keys] = {k: i for i, k in enumerate(keys)}
    i = ix.get(key)
    return default if i is None else o[i + 1]


def _map(top, name, want=_Obj):
    """A top-level map of the table as {key: value} (values of type `want`); {} when not an object."""
    v = _field(top, name)
    if not isinstance(v, _Obj):
        return {}
    return {k: x for k, x in zip(v[0], v[1:]) if isinstance(k, str) and isinstance(x, want)}


def _norm_index(keys):
    """{norm(key): key}, a normalized form two keys share left out (each answers only to itself)."""
    out, twice = {}, set()
    for k in keys:
        n = norm(k)
        if n in out:
            twice.add(n)
        out[n] = k
    for n in twice:
        del out[n]
    return out


class _Briefs:
    """briefs.json as the lookups read it. `ok`: the table was read and `families` is an object."""

    def __init__(self, data):
        top = data if isinstance(data, _Obj) else None
        self.ok = isinstance(_field(top, "families"), _Obj)
        meta = _field(top, "_meta")
        self.meta = meta if isinstance(meta, dict) else {}
        self.families = _map(top, "families")
        self.contracts = _map(top, "contracts")
        self.has_sites = isinstance(_field(top, "sites"), _Obj)
        self.sites = _map(top, "sites")
        self.encounters = _map(top, "encounters")
        self.ladders = {k: _thaw(v) for k, v in _map(top, "ladders").items()}
        self.shapes = _map(top, "shapes", str)
        self.scales = {k: v for k, v in _map(top, "scales", tuple).items() if all(isinstance(w, str) for w in v)}
        tiers = _field(top, "tiers")
        self.tiers = tuple(x for x in tiers if isinstance(x, str)) if isinstance(tiers, tuple) and \
            not isinstance(tiers, _Obj) else ()
        self.boards = _thaw(_field(top, "boards")) if isinstance(_field(top, "boards"), _Obj) else None
        self.guilds = {k: _thaw(v) for k, v in _map(top, "guilds").items()}
        self.norm_family = _norm_index(self.families)
        self.norm_ladder = _norm_index(self.ladders)
        members = {}
        for internal, row in self.contracts.items():
            fam = _field(row, "family")
            if isinstance(fam, str) and fam in self.families:
                members.setdefault(fam, []).append(internal)
        self.members = {k: tuple(v) for k, v in members.items()}


def _number(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and x == x else None


def _span(values):
    """[lowest, highest] over the values (each a number or a pair), nulls passed over; None with none
    (the builder's `span`)."""
    lo = hi = None
    for v in values:
        a, b = (v[0], v[1]) if isinstance(v, tuple) and not isinstance(v, _Obj) and len(v) == 2 else (v, v)
        a, b = _number(a), _number(b)
        if a is not None:
            lo = a if lo is None else min(lo, a)
        if b is not None:
            hi = b if hi is None else max(hi, b)
    return None if lo is None and hi is None else [lo, hi]


def _flag(values):
    """'all', 'some' or 'none' over the values that are not None; None when every one is (the
    builder's `flag`)."""
    vs = [v for v in values if v is not None]
    if not vs:
        return None
    n = sum(1 for v in vs if v)
    return "all" if n == len(vs) else ("some" if n else "none")


def _object(d):
    return d if any(v is not None for v in d.values()) else None


def _span_part(rows, tier_order):
    """A family's figures over `rows` (frozen contract rows), as the builder works them out."""
    out = {"contracts": len(rows)}
    tiers = {}
    for r in rows:
        t = _field(r, "tier")
        if isinstance(t, str):
            tiers[t] = tiers.get(t, 0) + 1
    out["tiers"] = {t: tiers[t] for t in tier_order if tiers.get(t)}
    out["systems"] = sorted(set(s for s in (_field(r, "system") for r in rows) if isinstance(s, str)))
    for f in _SPAN_FIELDS:
        out[f] = _span(_field(r, f) for r in rows)
    kinds = sorted(set(k for k in (_field(r, "pay_kind") for r in rows) if isinstance(k, str)))
    out["pay_kind"] = kinds or None
    bps = [e for r in rows for e in (_field(r, "blueprints") or ()) if isinstance(e, _Obj)]
    pools = set(p for p in (_field(e, "pool") for e in bps) if isinstance(p, str))
    out["blueprints"] = {"pools": len(pools), "chance": _span(_field(e, "chance") for e in bps)} if bps else None
    out["marks"] = _object({"from_start": _flag(_field(_field(r, "marks"), "from_start") for r in rows),
                            "at_percent_left": _span(_field(_field(r, "marks"), "at_percent_left") for r in rows)})
    harm = []
    for r in rows:
        d = _field(r, "do_not_harm")
        for k in d[0] if isinstance(d, _Obj) else ():
            if k not in harm:
                harm.append(k)
    out["do_not_harm"] = _object({k: _flag(_field(_field(r, "do_not_harm"), k) for r in rows) for k in harm}) \
        if harm else None
    for name, f in (("escape", "escape"), ("partial_pay", "partial_pay"), ("has_deadline", "deadline")):
        out[name] = _flag(_field(r, f) is not None for r in rows)
    out["board"], out["guild"] = _board_part(rows)
    return out


_REACH = ("town", "region", "planet", "system")      # the builder's BOARD_REACH, nearest first
_WHERE = ("open", "indoors", "mixed")                # ... and its BOARD_WHERE


def _board_part(rows):
    """(`board`, `guild`) over `rows` (frozen contract rows), as the builder's `family_board` works them out
    for a whole family; each None with no contract that has one."""
    bs = [b for b in (_field(r, "board") for r in rows) if isinstance(b, _Obj)]
    gs = [g for g in (_field(r, "guild") for r in rows) if isinstance(g, _Obj)]
    board = guild = None
    if bs:
        def each(key):
            return [_field(b, key) for b in bs]
        board = {"board": len(bs), "only_board": sum(1 for v in each("mobiglas") if not v), "of": len(rows),
                 "kinds": sorted(set(k for k in each("kind") if isinstance(k, str))),
                 "guilds": sorted(set(k for k in each("guild") if isinstance(k, str))),
                 "reach": [w for w in _REACH if w in each("reach")], "where": [w for w in _WHERE if w in each("where")]}
    if gs:
        keys = set(_field(g, "key") for g in gs)
        guild = {"key": next(iter(keys)) if len(keys) == 1 else None, "rank": _span((_field(g, "rank") or 0) for g in gs),
                 "rep": _span(_field(g, "rep") for g in gs)}
    return board, guild


GROUP_STEP = 7                     # the step of the mental, risk and skill scales that names help or a group
                                   # ("Insane complexity NOT soloable", "Without help Player and Ship die",
                                   # "PvE PvP large group action eg warzone"; ruling U38, the lead's ruling of
                                   # 2026-12-06); the knowledge scale's step 7 ("Basically a Dev") is not read


def _group_count(rows):
    """{"of", "at", "unrated"} over frozen rows, by the three scales `mental`, `risk` and `skill`.
   A rating is an int from 1 to 7; anything else is none (null, a bool, a text, 7.0, and a
    whole number outside 1 to 7: the scales' eighth word "No content like this yet", or a 0). `at`
    counts the rows with any of the three at the rating 7 (`GROUP_STEP`), whatever the other two hold;
    `unrated` the rows with none at 7 and any of the three no rating. `knowledge` is not read."""
    at = unrated = 0
    for r in rows:
        steps = [_field(r, scale) for scale in ("mental", "risk", "skill")]
        rated = [type(v) is int and 1 <= v <= 7 for v in steps]
        if any(ok and v == GROUP_STEP for ok, v in zip(rated, steps)):
            at += 1
        elif not all(rated):
            unrated += 1
    return {"of": len(rows), "at": at, "unrated": unrated}


def _agreed(values):
    """The one value every entry has, when none is None; else None (and None for no entry)."""
    if not values or any(v is None for v in values):
        return None
    first = values[0]
    return first if all(v == first for v in values) else None


def _name_fits(name, want):
    """Does a site's name fit a place text (`want`, already through `norm()`)? Compared through
    `norm()`, each `~mission(...)` filler fitting any text, the rest in order."""
    if not isinstance(name, str) or len(name) > 2 * MAX_LOOKUP:
        return False
    parts = [norm(p) for p in _FILLER.split(name)]
    if len(parts) == 1:
        return parts[0] == want
    head, tail = parts[0], parts[-1]
    if not want.startswith(head) or not want.endswith(tail) or len(head) + len(tail) > len(want):
        return False
    pos, end = len(head), len(want) - len(tail)
    for p in parts[1:-1]:
        i = want.find(p, pos, end)
        if i < 0:
            return False
        pos = i + len(p)
    return True


def _text_ok(x):
    return isinstance(x, str) and bool(x.strip()) and len(x) <= MAX_LOOKUP


def _day_ok(x):
    """A day as the tables write it, 'YYYY-MM-DD', with a month 1 to 12 and a day 1 to 31 (the rule
    `catalog.day` words by)."""
    m = _DAY_RE.match(x) if isinstance(x, str) else None
    return bool(m) and int(m.group(1)) > 0 and 1 <= int(m.group(2)) <= 12 and 1 <= int(m.group(3)) <= 31


def _neg_day(d):
    """A day that sorts the newer first ('2026-12-05' before '2026-12-01')."""
    return tuple(-int(x) for x in d.split("-"))


def _dated_row(r):
    """A price row ("R", place, buy, sell, date) the goods catalog reads (`goods_prices`, `sells`,
    `trades_at`: one rule, stage CG1b): a tuple of at least five, its place a text that is not empty,
    its day 'YYYY-MM-DD' (`_day_ok`). Whether its `buy` or `sell` is a figure is each caller's."""
    return isinstance(r, tuple) and len(r) >= 5 and isinstance(r[1], str) and bool(r[1]) and _day_ok(r[4])


def _figure_ok(x):
    """A price or an estimate: a finite number above 0 (not a bool)."""
    return isinstance(x, (int, float)) and not isinstance(x, bool) and 0 < x < float("inf")


def _figure_or_none(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and -float("inf") < x < float("inf") else None


def _pay_hook(d):
    """pay.json's `_meta` cut to what `pay_source` and the build check read."""
    if "change" in d and ("source" in d or "fetched" in d):
        return {k: d.get(k) for k in ("source", "fetched", "change")}
    return d


def _law_hook(d):
    """law.json: an infraction as ("L", name, felony, fine_x, lifetime)."""
    if "felony" in d or "fine_x" in d:
        return ("L", d.get("name"), d.get("felony"), d.get("fine_x"), d.get("lifetime"))
    return d


# An entity id behind a weapon's class: 12 digits in every frame of the capture of Dec 19, 2026 [seen]. Six at
# least, so a class's own ending ("..._S3_Military_1") is never taken for one.
WEAPON_ID_RE = re.compile(r"_[0-9]{6,}\Z", re.ASCII)


def _weapons_hook(d):
    """ship_weapons.json: a weapon as ("W", name, size, kind); a row without a name is dropped (None)."""
    if "kind" in d and "name" in d:
        size = d.get("size")
        return ("W", d["name"], size if isinstance(size, int) and not isinstance(size, bool) and size >= 0 else None,
                _s(d["kind"]) if _text_ok(d["kind"]) else None) if _text_ok(d["name"]) else None
    return d


def _head_change(path):
    """contracts.json's `_meta.change` from the head of the file (the builder writes `_meta` first),
    without reading the table: a text, or None (missing, unreadable, `_meta` not first or longer than
    the head)."""
    try:
        with open(path, encoding="utf-8") as f:
            head = f.read(_HEAD)
    except (OSError, ValueError):
        return None
    m = _HEAD_RE.match(head)
    if not m:
        return None
    try:
        meta = json.JSONDecoder().raw_decode(head, m.end())[0]
    except (ValueError, RecursionError):
        return None
    change = meta.get("change") if isinstance(meta, dict) else None
    return change if _text_ok(change) else None


def _head_meta(path):
    """A table's `_meta` from the head of the file (the builder writes `_meta` first), without
    reading the table: a dict, or {} (missing, unreadable, `_meta` not first or longer than the
    head). (T544: ores.json's `_meta.build`, against which mining.json is judged stale.)"""
    try:
        with open(path, encoding="utf-8") as f:
            head = f.read(_HEAD)
    except (OSError, ValueError):
        return {}
    m = _HEAD_RE.match(head)
    if not m:
        return {}
    try:
        meta = json.JSONDecoder().raw_decode(head, m.end())[0]
    except (ValueError, RecursionError):
        return {}
    return meta if isinstance(meta, dict) else {}


_SHARED = None


def shared():
    """The process's one RefData over dashboard/reference (what the state uses by default)."""
    global _SHARED
    if _SHARED is None:
        _SHARED = RefData()
    return _SHARED
