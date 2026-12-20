"""Each ore's best spots (T525, built by T534): the top three places to mine an ore, each with its
share of the rocks, the odds of reaching a quality floor there, and the nearest refinery with its
bonus for the ore. The model only: the page draws it (design option B, the spot list).

The user's choices of Dec 9, 2026 (DECISIONS.md, "Best spots per ore"):

- **Rule A.** A spot's weight is its share of the rocks times the chance a lot there reaches the
  floor: a pick's or a card's lowest quality, ANY_FLOOR (800) when it is left on Any. The higher weight
  first; equal weights (to WEIGHT_DIGITS decimals) by the distance to the nearest refinery, the nearer
  first, a spot with no distance after those with one; then by the spot's name (A to Z, then its key).
- **The current system first.** With a place known, the spots in its system come first, ranked by
  rule A, then the rest, ranked the same; with no place, the spots of every system together.
- **The nine Pyro PYAM-FARSTAT stations are not refineries** (`RefData.refinery_places`).

How each figure is worked out [and how it is known]:

- **Share:** `RefData.ore_spots`, the one index of where an ore spawns (the larger share where a
  spot's two rock mixes list it) [game]. What a share counts (rocks or clusters) is not stated
  [verify, T525 §2].
- **The draw at a spot:** the ore's `quality.distribution` in ores.json, replaced by an override whose
  `where` names the spot (`"QV Breaker Station"`: a spot whose name starts with it), else by one whose
  `where` is the spot's system (`"Pyro System"`) [game].
- **Odds:** the chance a lot reaches the floor, P(draw >= t), where t is the `from` of the lowest
  quality band whose snap value is at least the floor (`quality.bands`; the floor itself when the bands
  are not sound). Two readings of the model, because whether the game clamps a draw under `min` to
  `min` or draws again is not known [verify, T525 §3]: clamp, 1 - Phi((t - mean) / sd); redraw, the
  normal cut to `min`..`max`. The odds are the range between the two; rule A weighs the LOW end (the
  clamp reading, the one T525's `rank.txt` used).
- **Grade:** the range a lot can read under a draw: the snap values of the bands its `min` and `max`
  fall in ("553-1000"). A block's grade is its system's draw (with no system, the ore's own
  distribution), with no location override; each spot also carries its own (QV Breaker: "661-1000").
- **Nearest refinery:** the refinery place in the spot's system (refineries.json `places`, less the
  PYAM-FARSTAT stations) at the shortest straight-line distance from the spot's position, both from
  locations.json `pos` [game]. That straight-line distance stands for travel time is a reasoning
  [verify]: quantum routes bend around bodies. A spot with no position (a group of bases, a belt, a
  cluster: 8 of 79 in 4.10.3) has none (null), never the system's best bonus in its place.
- **Bonus:** that refinery's newest report for the ore (`RefData.yield_bonus`), with its date and its
  source ("uex": UEX, crowd-reported; "terminal": the user's screenshot) [ref / seen]; null when none
  is reported, or its date is not a day. The game's files hold no bonus (T532).

`block` is the one function; the catalog's rows, the picks block and Mining's cards all call it, so
the three cannot rank or word a spot two ways. Every text is cleaned and cut (`catalog.cut`); every
figure is worded. Never raises on a damaged table: a figure that cannot be read is null.
"""
import math
import weakref

from . import catalog
from .names import norm, town_text
from .words import signed_percent

ANY_FLOOR = 800             # the floor of a pick left on Any (the user's rule A, Dec 9)
MAX_SPOTS = 3               # spots in a list
NAME_CHARS = 60             # a spot's, a body's, a system's or a refinery's name (catalog.PLACE_CHARS)
SOURCE_CHARS = 20           # a bonus's source word
WEIGHT_DIGITS = 9           # weights equal to this many decimals are a tie (no float noise)
GM = 1e9                    # meters in a gigameter: distances are worded in Gm, one decimal
SYSTEM_WHERE = " system"    # an override's `where` names a system as "Pyro System"

_nearest_cache = weakref.WeakKeyDictionary()      # RefData -> {spot key: nearest or None}


def floor_of(x):
    """The floor a list is ranked at: a lowest quality from 1 to 1000, given as a number or as its
    worded digits ("600", "1,000", "800+"), rounded up to a whole number; ANY_FLOOR for anything else
    (Any, null, 0, a word, a figure out of range)."""
    if isinstance(x, str):
        t = x.replace(",", "").strip().rstrip("+").strip()
        x = int(t) if t.isdigit() else None
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not 1 <= x <= 1000:
        return ANY_FLOOR
    return int(math.ceil(x))


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) < float("inf")


def _draw(d):
    """(min, max, mean, sd) of a distribution record, or None when a figure is missing, not a finite
    number, `sd` is not above 0 or `min` is above `max`."""
    if not isinstance(d, dict) or not all(_num(d.get(k)) for k in ("min", "max", "mean", "sd")):
        return None
    lo, hi, mean, sd = (float(d[k]) for k in ("min", "max", "mean", "sd"))
    return (lo, hi, mean, sd) if sd > 0 and lo <= hi else None


def _overrides(quality):
    xs = quality.get("overrides") if isinstance(quality, dict) else None
    return [o for o in xs if isinstance(o, dict) and isinstance(o.get("where"), str)] if isinstance(xs, list) else []


def _system_draw(quality, system):
    """The draw of a system: its override (`where` "<system> System"), else the ore's own distribution."""
    if isinstance(system, str) and system:
        want = norm(system + SYSTEM_WHERE)
        for o in _overrides(quality):
            if norm(o["where"]) == want:
                return _draw(o)
    return _draw(quality.get("distribution")) if isinstance(quality, dict) else None


def _spot_draw(quality, info):
    """The draw at a spot (`info`: its cleaned `name` and `system`, texts or None): an override whose
    `where` the spot's name starts with (as `norm()` compares; not a system's), else the spot's
    system's draw."""
    name = norm(info.get("name") or "")
    for o in _overrides(quality):
        where = norm(o["where"])
        if where and not o["where"].lower().endswith(SYSTEM_WHERE) and name.startswith(where):
            return _draw(o)
    return _system_draw(quality, info.get("system"))


def _bands(quality):
    """The quality bands as (from, to, value), ascending by `from`, when they are sound (each figure a
    finite number, the values never falling), else None."""
    xs = quality.get("bands") if isinstance(quality, dict) else None
    if not isinstance(xs, list) or not xs:
        return None
    rows = []
    for b in xs:
        if not isinstance(b, dict) or not all(_num(b.get(k)) for k in ("from", "to", "value")):
            return None
        rows.append((float(b["from"]), float(b["to"]), float(b["value"])))
    rows.sort()
    if any(a[2] > b[2] for a, b in zip(rows, rows[1:])):
        return None
    return rows


def _threshold(bands, floor):
    """The lowest draw whose lot reaches `floor`: the `from` of the lowest band whose snap value is at
    least `floor`; `floor` itself with no sound bands; None when no band reaches it."""
    if bands is None:
        return float(floor)
    hit = [b[0] for b in bands if b[2] >= floor]
    return min(hit) if hit else None


def _phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def odds(draw, t):
    """(low, high): the chance a draw reaches `t` under the model's two readings, clamp (a draw under
    `min` is set to `min`) and redraw (the normal cut to `min`..`max`), the lower first. (0, 0) when
    `t` is None or above `max`; (1, 1) when `t` is at most `min`."""
    lo, hi, mean, sd = draw
    if t is None or t > hi:
        return 0.0, 0.0
    if t <= lo:
        return 1.0, 1.0
    z = _phi((t - mean) / sd)
    clamp = 1.0 - z
    a, b = _phi((lo - mean) / sd), _phi((hi - mean) / sd)
    redraw = (b - z) / (b - a) if b > a else clamp
    clamp, redraw = (max(0.0, min(1.0, x)) for x in (clamp, redraw))
    return min(clamp, redraw), max(clamp, redraw)


def _pct(x):
    r = x * 100
    if r <= 0:
        return "0"
    if r < 0.5:
        return "<1"
    return "%d" % int(r + 0.5)


def odds_text(low, high):
    """"3-6%", "13%" when both ends word alike, "<1-1%", "0%"; whole percents, half up."""
    a, b = _pct(low), _pct(high)
    return "%s%%" % a if a == b else "%s-%s%%" % (a, b)


def _snap(bands, x):
    """The snap value of the band `x` falls in (the last band whose `from` is at most `x`), or `x`
    rounded with no sound bands or none below it."""
    if bands:
        below = [b for b in bands if b[0] <= x]
        if below:
            return below[-1][2]
    return x


def grade_text(bands, draw):
    """The range a lot can read under a draw: "553-1000", or None with no draw."""
    if draw is None:
        return None
    return "%d-%d" % (int(round(_snap(bands, draw[0]))), int(round(_snap(bands, draw[1]))))


GROUND_CHARS = 120               # a ground spot's words in the place of its body (`ground_text`)


def _nearest(ref, spot, system):
    """The refinery nearest a spot within its system (`RefData.refinery_places`): (place, name,
    meters), the nearer first and on equal distances the place's key A to Z; None when the spot has no
    position or its system no refinery with one. Kept per RefData and spot."""
    cache = _nearest_cache.setdefault(ref, {})
    if spot in cache:
        return cache[spot]
    here = ref.spot_pos(spot)
    best = None
    if here is not None and isinstance(system, str) and system:
        for place, name, _system, pos in ref.refinery_places(system):
            d = math.dist(here, pos)
            if best is None or (d, place) < (best[2], best[0]):
                best = (place, name, d)
    cache[spot] = best
    return best


def _refinery(ref, ore, near):
    """A spot's `refinery`: {"place", "name", "distance", "bonus", "bonus_value", "date", "source"},
    or None with no nearest refinery. The bonus, its value, date and source are null when no report
    for the ore is known there, or its bonus is not a number from -1000 to 1000, or its date not a day."""
    if near is None:
        return None
    out = {"place": catalog.cut(near[0], NAME_CHARS), "name": catalog.cut(near[1], NAME_CHARS) or catalog.cut(near[0], NAME_CHARS),
           "distance": "%.1f Gm" % (near[2] / GM), "bonus": None, "bonus_value": None, "date": None, "source": None}
    y = ref.yield_bonus(near[0], ore)
    if y and _num(y[0]) and -1000 < y[0] < 1000 and catalog.day(y[1]):
        out.update(bonus=signed_percent(y[0]), bonus_value=y[0], date=catalog.day(y[1]),
                   source=catalog.cut(y[2], SOURCE_CHARS))
    return out


def _body(info, name):
    """A spot's body for its line: its `body`, else its `planet`, the first that is not the spot's own
    name; None when neither is (a planet, an asteroid base group)."""
    for b in (info.get("body"), info.get("planet")):
        if isinstance(b, str) and b and norm(b) != norm(name):
            return catalog.cut(b, NAME_CHARS)
    return None


def ground_text(ref, spot, ore, most=3):
    """Where an ore stands on a spot listed by its ground (Nyx I, T1074), in words: "arid ground: Spooner's Operations
    (Blackburn Range), Dohm's Complex (Crystal Rock), ...", at most `most` towns that are nearly all that ground, each
    by the name the star map shows (T1081, `names.town_text`), those first whose name is known and not a guess; towns
    with no name there only when the ground has no other. None on any other spot."""
    g = ref.spot_ground(spot)
    keys = (g or {"ores": {}})["ores"].get(ore) or []
    if not keys:
        return None
    named = [g["grounds"][k] for k in keys if g["grounds"][k].get("kind") != "tag"]
    if not named:
        return "among %s" % " or ".join(str(g["grounds"][k].get("name") or k) for k in keys)
    words = [str(x.get("name") or "?") for x in named]
    if len(words) > 1 and len({w.rpartition(" ")[0] for w in words}) == 1 and all(w[-1:].isdigit() for w in words):
        words = words[:1] + [w.rpartition(" ")[2] for w in words[1:]]        # "granite 1 or 2"
    head = " or ".join(words) + " ground"
    towns = [t for t in named[0].get("towns") or [] if isinstance(t, dict) and t.get("name")]
    if not towns:
        return head
    near = [town_text(t["name"], t.get("map_name"), t.get("map_guess"))
            for t in [t for t in towns if t.get("map_name")] or towns]
    return "%s: %s" % (head, ", ".join(near[:most]) + (", \u2026" if len(near) > most else ""))


GOOD_GROUND = 1 / 3              # from this share of the land near a town its ore is worth the trip there (T1081: `ground_towns`, the chooser)


def ground_towns(ref, spot, ores, least=0.02):
    """The towns of a ground spot where every one of `ores` stands: [(the town's words, `names.town_text`, [(the ground's
    name, its share of the land near the town), ...])], one pair per ground in the ores' order. First the towns a user can
    find (T1081): with GOOD_GROUND or more of every ground, those whose star-map name is known, then those where it is a
    guess; then the others with a name; last those with none. In each, the town whose scarcest ground is largest first. An ore's ground there is the largest of its own; one with no mapped ground (loose rock, grass, water) is left
    out, and with no mapped ore, or a ground with less than `least` near a town, nothing is said."""
    g = ref.spot_ground(spot)
    if g is None:
        return []
    need = []
    for o in ores:
        keys = tuple(k for k in g["ores"].get(o) or () if g["grounds"][k].get("kind") != "tag")
        if keys and keys not in need:
            need.append(keys)
    rows = []
    for name, t in g["towns"].items():
        best = [max(((t["ground"].get(k, 0.0), k) for k in keys)) for keys in need]
        if best and min(best)[0] >= least:
            good, on_map, guess = min(best)[0] >= GOOD_GROUND, t.get("map_name"), t.get("map_guess")
            rows.append((3 if not on_map else 2 if not good else 1 if guess else 0, -min(best)[0],
                         -sum(s for s, _ in best), town_text(name, on_map, guess), best))
    rows.sort(key=lambda r: r[:4])
    return [(name, [(g["grounds"][k].get("name"), s) for s, k in dict.fromkeys(best)]) for *_, name, best in rows]


def block(ref, ore, floor=None, system=None):
    """An ore's best spots: {"floor", "floor_text", "system", "in_system", "grade", "count", "shown",
    "total", "spots"}, or None for an ore with no spawn record (or a table that judges nothing).

    `floor`: the lowest quality the list is for (`floor_of`: a number or its worded digits; ANY_FLOOR
    for Any). `system`: the effective place's system, whose spots come first; None (no place) ranks
    every system's spots together. The shape is in STATE.md ("Best spots")."""
    spots = ref.ore_spots(ore)
    if not spots:
        return None
    key = (ref.ore_pick(ore) or {}).get("ore") or ore
    floor = floor_of(floor)
    sys_name = catalog.cut(system, NAME_CHARS) if isinstance(system, str) else None
    want = norm(sys_name) if sys_name else None
    quality = ref.ore_quality(key) or {}
    bands = _bands(quality)
    t = _threshold(bands, floor)
    rows = []
    for spot, share, _mode, _rock in spots:
        raw = ref.spot_info(spot) or {}
        name = catalog.cut(raw.get("name"), NAME_CHARS) or catalog.cut(spot, NAME_CHARS) or "?"
        info = {"name": name, "system": catalog.cut(raw.get("system"), NAME_CHARS),
                "body": raw.get("body"), "planet": raw.get("planet")}
        draw = _spot_draw(quality, info)
        o = odds(draw, t) if draw else None
        near = _nearest(ref, spot, info["system"])
        weight = share * (o[0] if o else 1.0)
        later = 0 if want is None or norm(info["system"] or "") == want else 1
        order = (later, -round(weight, WEIGHT_DIGITS), near is None, near[2] if near else 0.0,
                 name.casefold(), spot)
        rows.append((order, {
            "spot": spot, "name": name,
            "body": catalog.cut(ground_text(ref, spot, key, 2), GROUND_CHARS) or _body(info, name),
            "system": info["system"],
            "share": catalog.share_text(share),
            "odds": odds_text(*o) if o else None,
            "grade": grade_text(bands, draw),
            "refinery": _refinery(ref, key, near)}))
    rows.sort(key=lambda r: r[0])
    shown = [r[1] for r in rows[:MAX_SPOTS]]
    return {"floor": floor, "floor_text": "%d+" % floor,
            "system": sys_name,
            "in_system": None if want is None else any(norm(s["system"] or "") == want for s in shown),
            "grade": grade_text(bands, _system_draw(quality, sys_name)),
            "count": "%d of %d" % (len(shown), len(rows)), "shown": len(shown), "total": len(rows),
            "spots": shown}


def catalog_lists(ref, ore, systems):
    """A catalog row's `best_spots`: {"": the block with no place, <system>: the block with that system
    first, for each of `systems`}, every one at ANY_FLOOR (the picker's floor for an ore not picked);
    None for an ore with no spawn record."""
    first = block(ref, ore)
    if first is None:
        return None
    out = {"": first}
    for s in systems:
        if isinstance(s, str) and s and s not in out:
            out[s] = block(ref, ore, None, s)
    return out
