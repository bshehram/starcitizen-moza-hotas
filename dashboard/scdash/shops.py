"""The shops and services of the game's places, for the page (T1079; the user, Dec 19, 2026: "besides ore data, there
is also shops and contracts").

Three readers of two tables, `RefData.place_services` (shops.json `services`, T1072: the star map's amenities, the shops
the game's files put there, hand-written notes) and `RefData.stock_rows` (stock.json, git-ignored: what players reported
to UEX):

- `place_rows(ref, place)`: Now's rows for the place the user is at (its services, its beds, its trade terminal, its
  shops by deck);
- `arrival_line(ref, place)`: the one line of Travel's "On arrival";
- `build_shops(ref)`: the shop catalog (`GET /api/catalog/shops`), the page's Shops table: every shop with a report or a
  known range, and every good a shop was reported to sell, with its sellers.

How a thing is known, and how it is said: what a place offers is the game's own [game]; what a shop sells, and every
price, is a player's report [ref: UEX], so each price carries its day, and one from before the patch of `PATCH` says so.
Whether a place's beds set the wake-up point is read only where a note says it; anywhere else the row says it is not
known. Nothing here is worked out at each message: the rows are kept on the `RefData` they were made from."""

import re

from .catalog import cut, day, encode
from .names import norm
from .refdata import _day_ok
from .words import money, number

SCHEMA = 1
# After a patch that changes shops or prices: its first day on LIVE. 5.0 came on Dec 18, 2026 [seen].
PATCH = ("5.0", "2026-12-18")
OLD_TEXT = "before %s" % PATCH[0]
ROW_CHARS = 270                        # one row of Now's block: three lines of the portrait page
LINE_CHARS = 160
NAME_CHARS = 80
FOOD = "food and drink"
# UEX's categories in the words of the page; one not here is "other things"
KINDS = {}
for _word, _cats in (
        ("personal weapons", ("Personal Weapons", "Attachments")),
        ("armor", ("Helmets", "Arms", "Torso", "Legs", "Undersuits", "Backpacks")),
        ("clothes", ("Jackets", "Footwear", "Legwear", "Shirts", "Hats", "Gloves")),
        ("ship guns", ("Guns", "Missiles", "Turrets", "Missile Racks", "Bombs", "Bomb Racks")),
        ("ship parts", ("Coolers", "Shield Generators", "Power Plants", "Quantum Drives", "Radar", "Flight Blade",
                        "Jump Modules", "External Fuel Tanks", "Docking Collars", "Module")),
        ("mining gear", ("Mining Modules", "Mining Laser Heads", "Gadgets")),
        ("salvage gear", ("Scraper Beams", "Salvage Beams")),
        ("tractor beams", ("Tractor Beams",)),
        ("medical supplies", ("Consumables",)),
        (FOOD, ("Foods", "Drinks")),
        ("liveries", ("Liveries",)),
        ("containers", ("Container",)),
        ("decorations", ("Decorations", "Mobiglas"))):
    for _c in _cats:
        KINDS[_c] = _word
# the order of a deck's shops: what the user shops for first, food last (by the kind words of `_shop_kind`)
RANK = ("weapon", "armor", "mining", "ship", "salvage", "commodit", "ore", "tool", "med", "hack", "container", "cloth")
OTHER = "other things"
# a hand-written range's first words, shorter (shops.hand.json `sells`)
SHORT = {"buys and sells commodities by the SCU": "commodities", "buys raw ore": "raw ore", "clothes and shoes": "clothes",
         "multi-tool and its attachments": "multi-tool and mining gadgets", "ships and ground vehicles": "ships",
         "mining modules": "mining modules and lasers", "ship guns": "ship guns and parts", "power plants": "ship parts"}
LOOT = "Equipment Contested Zone"      # UEX's name for a contested zone's dispensers: no shop of the station's
STALL = ("drink", "food", "coffee", "noodle", "meal", "snack")
AUTO = "loads and unloads a stored ship by itself"


def _memo(ref, key, make):
    kept = ref.__dict__.setdefault("_shops_memo", {})
    if key not in kept:
        kept[key] = make()
    return kept[key]


def _base(code):
    return re.sub(r"-\d+$", "", code) if isinstance(code, str) else None


def _is_food(text):
    return any(w in text for w in STALL)


def _rank(kind):
    low = (kind or "").lower()
    return len(RANK) + 1 if _is_food(low) else next((i for i, w in enumerate(RANK) if w in low), len(RANK))


def good_kind(good):
    """What a good is, in words: UEX's category, a ship, or a ship to rent."""
    if good.get("kind") == "ship":
        return "Ship"
    if good.get("kind") == "rental":
        return "Ship to rent"
    return cut(good["category"], NAME_CHARS) if isinstance(good.get("category"), str) else None


def _tail(name, where, place):
    """A terminal's name without the place at its end ("Refinery Shop - Levski" -> "Refinery Shop"), and what stands
    between the two in brackets' place: "Traveler Rentals, Riker Memorial Spaceport"."""
    parts = [p.strip() for p in (name or "").split(" - ") if p.strip()]
    ends = {norm(x) for x in (where, place) if x}
    while len(parts) > 1 and (norm(parts[-1]) in ends or any(e and (norm(parts[-1]) in e or e in norm(parts[-1])) for e in ends)):
        parts.pop()
    return ", ".join(parts) or None


def _make_shops(ref):
    """Every shop of the page, [{"key", "name", "place" (our id or None), "at" (the place's name), "system", "deck",
    "sells", "kind", "n", "newest", "code"}], and the goods with their sellers: ({id: shop}, [good])."""
    shops, goods, codes = {}, {}, {}
    for gid, g, tid, t, price, when in ref.stock_rows():
        place = t.get("place")
        s = shops.get(tid)
        if s is None:
            e = ref.place_services(place) if place else None
            mine = next((x for x in (e or {}).get("shops") or [] if _base(x["shop"]) == _base(t.get("shop"))), None)
            at = (e or {}).get("name") or t.get("where")
            s = shops[tid] = {"key": tid, "name": cut(_tail(t.get("terminal"), t.get("where"), at) or "Shop", NAME_CHARS), "place": place,
                              "at": cut(at, NAME_CHARS) if at else None, "system": t.get("system"),
                              "deck": (mine or {}).get("where"), "sells": (mine or {}).get("sells"), "kinds": {}, "n": 0,
                              "newest": None, "code": _base(t.get("shop"))}
            if place:
                codes.setdefault(place, set()).add(s["code"])
        s["n"] += 1
        word = {"ship": "ships", "rental": "ships for rent"}.get(g.get("kind")) or KINDS.get(g.get("category")) or OTHER
        s["kinds"][word] = s["kinds"].get(word, 0) + 1
        if _day_ok(when) and (s["newest"] is None or when > s["newest"]):
            s["newest"] = when
        goods.setdefault(gid, {"key": gid, "name": cut(g["name"], NAME_CHARS), "kind": good_kind(g), "rows": []})["rows"].append((price, tid, when))
    # a shop the game's files have at a place and nobody reported: only where what it sells is known, and only at a place
    # whose every reported shop is matched to the game's own (else it could be the same shop under another name)
    for place in ref.service_places():
        have = codes.get(place, set())
        if None in have:
            continue
        for x in ref.place_services(place)["shops"]:
            if x["sells"] and _base(x["shop"]) not in have:
                e = ref.place_services(place)
                key = "%s/%s" % (place, _base(x["shop"]))
                shops[key] = {"key": key, "name": cut(x["name"], NAME_CHARS), "place": place, "at": cut(e["name"], NAME_CHARS),
                              "system": e["system"], "deck": x["where"], "sells": x["sells"], "kinds": {}, "n": 0, "newest": None,
                              "code": _base(x["shop"])}
    for s in shops.values():
        s["kind"] = _shop_kind(s)
    for g in goods.values():
        g["rows"].sort(key=lambda r: (r[0], str(shops[r[1]]["name"])))
    return shops, sorted(goods.values(), key=lambda g: (str(g["name"]).casefold(), g["key"]))


def _shop_kind(s):
    """What kind of shop it is, in a few words: the first thing its hand-written range names, else the kinds of goods
    most of its reports are of (at most two, the second only with a fifth of them); None for a shop with one
    thing reported, which shows no kind (T1084: "Bounty Office (medical supplies)" came from one), but a food stall."""
    if s["sells"]:
        first = s["sells"].split(",")[0].strip()
        return FOOD if _is_food(first) else SHORT.get(first, first)
    if s["n"] < 2:
        return FOOD if s["kinds"].get(FOOD) else None
    if s["kinds"].get("medical supplies", 0) * 3 >= s["n"]:
        return "medical supplies"           # UEX files the medical gun under Personal Weapons
    kinds = sorted(s["kinds"].items(), key=lambda kv: (-kv[1], kv[0]))
    most = [k for k, n in kinds if n * 5 >= s["n"]][:2] or [k for k, _n in kinds[:1]]
    return " and ".join(most) if most else None


def shops(ref):
    return _memo(ref, "all", lambda: _make_shops(ref))


def at_place(ref, place):
    """The shops of one place, in the page's order; [] for none known."""
    return _memo(ref, ("at", place), lambda: sorted(
        (s for s in shops(ref)[0].values() if place and s["place"] == place), key=lambda s: (_rank(s["kind"]), str(s["name"]))))


# ------------------------------------------------------------------------------------------ a place's services

def _facts(ref, place):
    """(entry, has): the place's services and the set of its amenities; (None, set()) for one the table does not have,
    and for a planet, moon or outpost the star map gives no amenity and the files no shop."""
    e = ref.place_services(place) if place else None
    if e is None or not (e["amenities"] or any(s["kind"] != "landing services" for s in e["shops"])):
        return None, set()
    return e, set(e["amenities"])


def _has_refinery(e, has):
    return "Refinery" in has or any(s["kind"] == "refinery" for s in e["shops"])


def _auto(e):
    """True where a note says the trade terminal loads a stored ship, False where one says it is not marked so, else
    None (no note: not known here)."""
    said = [t for t, _src in e["notes"] if "trade terminal" in t.lower()]
    if any("by itself" in t for t in said):
        return True
    return False if any("does not mark" in t for t in said) else None


def _services(e, has):
    out = ["refuel and repair"] if "Vehicle Services" in has else ["no refuel or repair on the star map"]
    if _has_refinery(e, has):
        out.append("refinery")
    if e["hangar"]:
        out.append("hangars to %s" % e["hangar"])
    if e["pad"]:
        out.append("pads to %s" % e["pad"])
    if "Docking" in has:
        out.append("docking ports")
    if "Garage" in has:
        out.append("garage")
    return out


def _beds(e, has):
    said = [t for t, _src in e["notes"] if "wake up" in t.lower() or "beds" in t.lower()]
    kind = "Hospital" if "Hospital" in has or any("Hospital-tier" in t for t in said) else "Clinic" if "Clinic" in has else None
    if kind is None:
        return None
    if any("you can set them as the place you wake up" in t for t in said):
        return "%s beds \u00b7 they can be your wake-up point" % kind
    return "%s beds \u00b7 wake-up point: ?" % kind                     # not read at that place


def _trade(e, has):
    if not any(a.startswith("Commodity Trading") for a in has) and not any(s["kind"] == "commodity terminal" for s in e["shops"]):
        return None
    ways = [w for a, w in (("Commodity Trading - Loading Dock", "loading dock"), ("Commodity Trading - Freight Elevator", "freight elevators")) if a in has]
    auto = _auto(e)
    first = "The terminal %s" % AUTO if auto else "Trade terminal, not marked as loading a ship by itself" if auto is False else "Trade terminal"
    return " \u00b7 ".join([first] + ways)


def _deck_text(found, room=ROW_CHARS):
    """"Cordry's (armor), Tech Shop (hacking chips), food and drink at 6 stalls" for one deck's shops, in `room`."""
    out, stalls, seen = [], [], set()
    for s in found:
        if norm(s["name"]) in seen:
            continue
        seen.add(norm(s["name"]))
        (stalls if s["kind"] == FOOD else out).append(s)
    words = [s["name"] + (" (%s)" % s["kind"] if s["kind"] and norm(s["kind"]) != norm(s["name"]) else "") for s in out]
    if stalls:
        words.append("%s (%s)" % (stalls[0]["name"], FOOD) if len(stalls) == 1 else "%s at %d stalls" % (FOOD, len(stalls)))
    while len(words) > 1 and len(", ".join(words)) > room:
        words = words[:-2] + ["+%d more" % (int(words[-1][1:].split()[0]) + 1 if words[-1].startswith("+") else 2)]
    return ", ".join(words)


def _shop_rows(ref, place):
    found = [s for s in at_place(ref, place) if not str(s["name"]).startswith(LOOT)]
    decks = {}
    for s in found:
        decks.setdefault(s["deck"], []).append(s)
    if not found:
        return []
    if set(decks) == {None}:
        return [{"k": "Shops", "text": _deck_text(found)}]
    out = []
    for deck, mine in sorted(decks.items(), key=lambda kv: (kv[0] is None, -len(kv[1]), str(kv[0]))):
        name, _, floor = (deck or "Elsewhere").partition(",")
        floor = floor.strip()[4:] if floor.strip().startswith("the ") else floor.strip()
        text = _deck_text(mine, ROW_CHARS - len(floor) - 2)
        out.append({"k": name.strip(), "text": "%s: %s" % (floor[:1].upper() + floor[1:], text) if floor else text})
    return out


def place_rows(ref, place):
    """Now's rows about the place the user is at, [{"k", "text"}]: Services, Beds, Trade, then its shops, a row a deck
    where the decks are known (`shop` true). None for a place with nothing known (a moon, an outpost with no amenity and no shop)."""
    def make():
        e, has = _facts(ref, place)
        if e is None:
            return None
        rows = [{"k": "Services", "text": " \u00b7 ".join(_services(e, has))}]
        for k, text in (("Beds", _beds(e, has)), ("Trade", _trade(e, has))):
            if text:
                rows.append({"k": k, "text": text})
        rows += [dict(r, shop=True) for r in _shop_rows(ref, place)]         # the page drops these first
        return [dict(r, text=cut(r["text"][:1].upper() + r["text"][1:], ROW_CHARS)) for r in rows]
    return _memo(ref, ("rows", place), make)


def arrival_line(ref, place):
    """The one line of Travel's "On arrival" about the destination: what a ship needs there. None as `place_rows`."""
    def make():
        e, has = _facts(ref, place)
        if e is None:
            return None
        out = _services(e, has)
        if _auto(e):
            out.append("the trade terminal loads a stored ship")
        text = ", ".join(out)
        return cut(text[:1].upper() + text[1:], LINE_CHARS)
    return _memo(ref, ("line", place), make)


# ------------------------------------------------------------------------------------------ the shop catalog

def shops_doc(ref):
    """The answer of `GET /api/catalog/shops`, `rev` "" (dashboard/STATE.md, "The shop catalog"). A thing's `rows` are
    [shop index, price text, day index], the cheapest first; `days` is [[words, before the patch of PATCH]]."""
    table, goods = shops(ref)
    order = sorted(table.values(), key=lambda s: (str(s["at"]).casefold(), str(s["deck"] or "\uffff"), _rank(s["kind"]), str(s["name"]).casefold(), s["key"]))
    index = {s["key"]: i for i, s in enumerate(order)}
    raw = sorted({w for g in goods for _p, _t, w in g["rows"] if _day_ok(w)}, reverse=True)
    at = {d: i for i, d in enumerate(raw)}
    reported = sum(1 for s in order if s["n"])
    return {"schema": SCHEMA, "rev": "",
            "shops_text": "%s things at %s shops" % (number(len(goods)), number(reported)) if goods else None,
            "prices_from": "UEX, players' reports, newest %s" % day(raw[0]) if raw else None,
            "old_text": OLD_TEXT,
            "days": [[day(d), d < PATCH[1]] for d in raw],
            "shops": [{"key": s["key"], "name": s["name"], "at": s["at"], "place": s["place"], "system": s["system"], "deck": s["deck"],
                       "sells": cut(s["sells"] or s["kind"], LINE_CHARS) if s["sells"] or s["kind"] else None, "n": s["n"],
                       "day": at.get(s["newest"])} for s in order],
            "things": [{"key": g["key"], "name": g["name"], "kind": g["kind"], "value": g["rows"][0][0],
                        "rows": [[index[t], money(p), at.get(w)] for p, t, w in g["rows"]]} for g in goods]}


def build_shops(ref):
    """(bytes, rev) of the shop catalog."""
    return encode(shops_doc(ref))
