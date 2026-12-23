"""Display names for location codes, from dashboard/reference/locations.json when it exists.

The file's agreed shape:
    {"_meta": {...},
     "locations": {"LOC_RR_S3_L1": {"name": "ARC-L1 Wide Forest Station", "short": "ARC-L1",
                                    "kind": "station", "body": "ArcCorp", "system": "Stanton",
                                    "place": "arc-l1", "src": "game"}}}
Keys are codes exactly as the log prints them, from either family: quantum targets
(`LOC_RR_S3_L1`, `OOC_Stanton_3b_Wala`) and inventory locations (`RR_ARC_L1`,
`Stanton4_NewBabbage`). `place` is the same for every code that means the same place.

A missing or unreadable file gives an empty table: every code is then shown raw.
"""
import json
import re

from .words import clean_text, iso, parse_time

# Codes made up per mission or per player, which no table can hold [seen 2026-11:
# MISSION_QT_Quantum_Beacon_LongRange_<n> (36 routes), NavPoint_Dynamic_<n>]. Not "unmapped".
# T215: `UnattendedVehicleMarker_<entity id>`, the marker of a ship left parked, which the game offers
# as a quantum target [seen in the 41 logs on this PC, 2026-11-27 to 12-03: 23 markers in 25 logs; as
# a quantum target in 5 of them (3 markers), and in the other 20 only in `CEntity::OnOwnerRemoved`
# lines, which scdash does not read (review T224)]. Its id is never shown: the name is "your parked
# ship", or, where the state knows the ship (`marker_vehicle`, `State.place_word`), that ship's.
MARKER_PREFIX = "UnattendedVehicleMarker_"
# Since 5.0 a destination on Nyx I is logged as a bare entity id [seen, Dec 18]: a place, its name not in the log.
DYNAMIC_RE = re.compile(r"^(?:MISSION_QT_|NavPoint_Dynamic_|UnattendedVehicleMarker_|[0-9]+$)")
NUMBER_RE = re.compile(r"[0-9]+")
UNNAMED = "an unnamed place"
GROUND_SITE = "a site on %s"               # a number the log's route calls a "surface location", in a system with one such planet
# The kinds of place a user is at when the log's inventory location has their number (T1080): a station's zone, a
# city's, an outpost's. The same line gives the number of a planet, a field or a whole system too, which is where
# they fly, not a place they are at.
AT_KINDS = {"station", "landing zone", "gateway", "outpost", "asteroid base", "settlement", "point of interest"}
DYNAMIC_NAMES = (("MISSION_QT_", "Mission beacon"), ("NavPoint_Dynamic_", "Nav point"),
                 (MARKER_PREFIX, "your parked ship"))
MARKER_RE = re.compile(r"UnattendedVehicleMarker_([1-9][0-9]{0,19})")


def marker_vehicle(code):
    """The entity id (text) of the vehicle an unattended-vehicle marker stands for, or None for any
    other code. It is the marker's own id less one [seen: of the 38 logs-and-marker pairs above, 37
    name a ship at exactly that id in the same log (Liberator, Golem, Golem OX, C8R Pisces,
    Salvation), one names no vehicle there, and none names one at another id within three]: a
    pattern read from the logs, not a rule the game states."""
    m = MARKER_RE.fullmatch(code) if isinstance(code, str) else None
    return str(int(m.group(1)) - 1) if m else None


def is_marker(code):
    """Is this code a parked ship's marker (any code with the prefix, which `name()` calls "your
    parked ship")?"""
    return isinstance(code, str) and code.startswith(MARKER_PREFIX)


NO_MAP_NAME = "no name on the map"


def town_text(town, on_map=None, guess=False):
    """A town of a planet's ground in one line, by the name a user finds on the star map first (T1081: the map shows
    the names of the sites, not the towns' [told, Dec 19, 2026]): "Burchard's Main Site (Liar's Ford)"; a name that is
    a guess, its largest site's, has a "?": "Liberated Fort Quebec? (Amity Junction)"; a town with no named site says
    so: "Amity Gables (no name on the map)"."""
    if not on_map:
        return "%s (%s)" % (town, NO_MAP_NAME)
    return "%s%s (%s)" % (on_map, "?" if guess else "", town)


_NORM_RE = re.compile(r"[^a-z0-9]+")
MAX_FIND = 200            # find_place() reads no longer text (stage 3 review: 500 cached 60 KB texts)
MAX_FOUND = 500           # its cache


# T1109: what place each number was that 5.0 logs a quantum target as, kept from session to session. Each shard has its
# own number for a place, and it was the same number again days later [seen, Dec 19 to 23, 2026: 1,126 numbers named in
# the logs, none with two places]; whether one can ever come to mean another place is not known [verify], so the newer
# word always wins.
MAX_KEPT = 4000              # numbers kept: past it the ones named longest ago go
KEPT_SLACK = 200             # ... this many at once, so a flood of names does not sort the table at each one
KEPT_FRESH_S = 86400.0       # the time of an entry that is only told again moves once a day: each change is a write
KEPT_NUMBER_RE = re.compile(r"[1-9][0-9]{0,19}")
MAX_KEPT_CODE, MAX_KEPT_NAME = 200, 60


class KeptPlaces:
    """number -> {"code": a code of the names table or None, "name": the name the game's stream gives the place or
    None, "t": when it was told}. Told both ways, a place has both. Neither: two places were told for the number, and
    it names nothing until it is told again. Pure: the service reads and writes the file (data/places.json)."""

    def __init__(self):
        self.rows = {}
        self.changed = False                  # something the file does not hold yet

    def get(self, number):
        """(code, name), either None."""
        row = self.rows.get(number)
        return (row["code"], row["name"]) if row else (None, None)

    def learn(self, number, t, code=None, name=None):
        """The place `number` stands for, told at `t`: by its code (the stream's name held for the same place, or for a
        place without a code, stays), or by its name alone (then no code is known), or by neither (it names nothing).
        Older than what is held: passed over, so the order the logs are read in does not matter."""
        row = self.rows.get(number)
        if row is not None:
            if t < row["t"]:
                return
            if code and name is None and row["code"] in (None, code):
                name = row["name"]
            if (row["code"], row["name"]) == (code, name):
                if t - row["t"] >= KEPT_FRESH_S:
                    row["t"], self.changed = t, True
                return
        self.rows[number] = {"code": code, "name": name, "t": t}
        self.changed = True
        if len(self.rows) > MAX_KEPT:
            for n in sorted(self.rows, key=lambda n: self.rows[n]["t"])[:len(self.rows) - MAX_KEPT + KEPT_SLACK]:
                del self.rows[n]

    def take(self, raw):
        """The entries of a file's object added to those held, the newer of two winning. Returns how many it left out
        because they were not entries. Never raises. `changed` is left as it was."""
        places = raw.get("places") if isinstance(raw, dict) else None
        bad, changed = 0, self.changed
        for number, v in places.items() if isinstance(places, dict) else ():
            t = parse_time(v.get("t")) if isinstance(v, dict) else None
            code, name = (v.get("code"), v.get("name")) if isinstance(v, dict) else (None, None)
            if t is None or not KEPT_NUMBER_RE.fullmatch(number) or not (code is None or _text(code, MAX_KEPT_CODE)) \
                    or not (name is None or _text(name, MAX_KEPT_NAME)):
                bad += 1
                continue
            row = self.rows.get(number)
            if row is None or t > row["t"]:
                self.rows[number] = {"code": code, "name": name, "t": t}
        if len(self.rows) > MAX_KEPT:
            self.rows = dict(sorted(self.rows.items(), key=lambda x: -x[1]["t"])[:MAX_KEPT])
        self.changed = changed
        return bad

    def out(self):
        """The file's object."""
        return {"schema": 1,
                "about": "the places the game's log gives as a number alone, by the names learned for them (T1109)",
                "places": {n: {"code": r["code"], "name": r["name"], "t": iso(r["t"])}
                           for n, r in sorted(self.rows.items())}}


def _text(x, most):
    return isinstance(x, str) and 0 < len(x) <= most and clean_text(x) == x


def norm(text):
    """'MIC-L2 Long Forest' -> 'micl2longforest': names as the plan and the log write them."""
    return _NORM_RE.sub("", (text or "").lower())


class LocationNames:
    def __init__(self, table=None, source=None, unnamed=None):
        self.table = table or {}
        self.unnamed = unnamed if isinstance(unnamed, dict) else {}    # town -> {"sites": [unnamed ground]} (T1074)
        self._ground = None             # entity name -> (region's code, town's code), built on first use (T1074)
        self._numbers = None            # the log's number of a place (`log_id`) -> its codes (T1080)
        self._ground_planets = None     # a planet's name -> its code, for those with places of their own in the table
        self.source = source
        self._by_place = None           # place -> (name, short), built on first use (stage 3)
        self._by_name = None            # normalized name or short -> place
        self._found = {}                # find_place() answers, bounded
        self.kept = None                # T1109: the KeptPlaces of earlier sessions, where there is one (the service's)

    @classmethod
    def load(cls, path):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            table = data.get("locations", {}) if isinstance(data, dict) else {}
            if not isinstance(table, dict):
                table = {}
            return cls({k: v for k, v in table.items() if isinstance(v, dict)}, str(path),
                       data.get("unnamed") if isinstance(data, dict) else None)
        except (OSError, ValueError):
            return cls({}, None)

    def known(self, code):
        return code in self.table

    @staticmethod
    def dynamic(code):
        return bool(code) and DYNAMIC_RE.match(code) is not None

    def entry(self, code):
        return self.table.get(code) or {}

    def name(self, code):
        """The display name, or the code itself when there is none."""
        if not code:
            return code
        e = self.table.get(code)
        if e and e.get("name"):
            return e["name"]
        for prefix, label in DYNAMIC_NAMES:
            if code.startswith(prefix):
                return label
        return UNNAMED if NUMBER_RE.fullmatch(code) else code

    def numbered(self, number):
        """(code, name) of the place earlier sessions kept for a number the log gives a quantum target as, each or both
        None; never a code this table does not hold (T1109)."""
        code, name = self.kept.get(number) if self.kept is not None else (None, None)
        return (code if self.known(code) else None), name

    def ground_body(self, text):
        """The one planet whose ground has places of its own in the system of the place called `text` (Nyx I, in Nyx),
        or None: no such place or planet, or two of them."""
        place = self.find_place(text) if text else None
        systems = {e.get("system") for e in self.table.values() if place and e.get("place") == place}
        bodies = {e.get("body") for e in self.table.values() if e.get("kind") == "region" and e.get("system") in systems}
        return bodies.pop() if len(bodies) == 1 else None

    def called(self, code, text):
        """Is `text` one of the names the table has for this code's place?"""
        e = self.entry(code)
        return norm(text) in {norm(e.get(k)) for k in ("name", "short", "map_name") if isinstance(e.get(k), str)}

    def short(self, code):
        e = self.table.get(code)
        if e and e.get("short"):
            return e["short"]
        return self.name(code)

    def place(self, code):
        """The place key shared by every code for the same place, or the code itself."""
        e = self.table.get(code)
        return (e.get("place") if e else None) or code

    # -- T1074: a planet laid out in one file (Nyx I): its regions, towns and sites -----------

    def _index_ground(self):
        if self._ground is not None:
            return
        by_name, ground = {}, {}
        for code, e in self.table.items():
            if e.get("kind") in ("region", "settlement") and "local" in e:
                by_name[e.get("body"), e["kind"], e.get("name")] = code
        for code, e in self.table.items():
            if "local" not in e:
                continue
            body, kind = e.get("body"), e.get("kind")
            region = code if kind == "region" else by_name.get((body, "region", e.get("region")))
            town = code if kind == "settlement" else by_name.get((body, "settlement", e.get("town")))
            ground[code] = (region, town)
        for town, v in self.unnamed.items():
            sites = v.get("sites") if isinstance(v, dict) else None
            for site in sites if town in ground and isinstance(sites, list) else ():
                if isinstance(site, str):
                    ground.setdefault(site, ground[town])
        self._ground = ground
        bodies = {e.get("body") for e in self.table.values() if "local" in e}
        self._ground_planets = {e.get("body"): k for k, e in sorted(self.table.items())
                                if e.get("kind") == "planet" and e.get("body") in bodies and e.get("log_id")}

    def by_number(self, number):
        """The codes of the one place the log's inventory location `number` stands for (`log_id`, worked out from the
        game's star map), the star map's own code first; () when the table does not know it, or knows two places
        of it (T1080)."""
        if self._numbers is None:
            found = {}
            for code, e in sorted(self.table.items()):
                if e.get("log_id"):
                    found.setdefault(str(e["log_id"]), []).append(code)
            self._numbers = {n: tuple(codes) for n, codes in found.items() if len({self.place(c) for c in codes}) == 1}
        return self._numbers.get(str(number), ())

    def place_at(self, number):
        """The code of the place a user is at when the log gives this number (AT_KINDS), or None: not a number the
        table knows, or a planet's, a field's, a system's (T1080)."""
        codes = self.by_number(number)
        return codes[0] if codes and self.entry(codes[0]).get("kind") in AT_KINDS else None

    def planet_of(self, number):
        """The code of the planet the log's inventory location `number` stands for, when it is a planet with places
        of its own in the table; else None."""
        codes = self.by_number(number)
        if not codes or self.entry(codes[-1]).get("kind") != "planet":
            return None
        return codes[-1] if self.ground_planet(self.entry(codes[-1]).get("body")) else None

    def ground_planet(self, body):
        """The code a planet's own log lines give it, of the planet named `body` with places of its own in the table,
        or None."""
        self._index_ground()
        return self._ground_planets.get(body)

    def ground(self, code):
        """(the region's code, the town's code) of a place on a planet's ground, named or not, either None; None for
        a code that is no such place."""
        self._index_ground()
        return self._ground.get(code)

    def sites(self, town):
        """The entries of the named sites in a town on a planet's ground, by name (T1075)."""
        self._index_ground()
        return sorted((self.table[c] for c, (_, t) in self._ground.items()
                       if t == town and c != town and c in self.table), key=lambda e: str(e.get("name")))

    # T1081: what the star map shows of a town, and a planet's towns as the place chooser lists them
    def town(self, code):
        """{"key": its place key, "name", "map": the name the star map shows it under or None, "guess": is that name a
        guess, "region", "hall": has it a guild hall, "text": `town_text`} of a town's code, or None for another code."""
        e = self.entry(code)
        if e.get("kind") != "settlement" or "local" not in e or not e.get("name"):
            return None
        on_map, guess = e.get("map_name"), e.get("map_guess") is True
        on_map = on_map if isinstance(on_map, str) and on_map else None
        return {"key": self.place(code), "name": e["name"], "map": on_map, "guess": guess and on_map is not None,
                "region": e.get("region"), "hall": e.get("guild_hall") is True, "text": town_text(e["name"], on_map, guess)}

    def towns(self, body):
        """[(code, `town`)] of the towns on the planet named `body`: by region A to Z, in it the towns whose map name is
        known, then the guesses, then those with none, each by the name shown."""
        out = [(c, self.town(c)) for c, e in self.table.items() if e.get("body") == body and e.get("kind") == "settlement"]
        return sorted(((c, t) for c, t in out if t), key=lambda x: (
            str(x[1]["region"]), 0 if x[1]["map"] and not x[1]["guess"] else 1 if x[1]["map"] else 2,
            (x[1]["map"] or x[1]["name"]).casefold(), x[0]))

    def town_code(self, key, body):
        """The code of the town with the place key `key` on the planet named `body`, or None."""
        if not isinstance(key, str):
            return None
        return next((c for c, e in self.table.items() if e.get("place") == key and e.get("body") == body
                     and self.town(c)), None)

    # -- stage 3: places named in words (the plan, objectives, refinery notices) -------------

    def _index(self):
        if self._by_place is not None:
            return
        by_place, by_name, field = {}, {}, set()
        for code, e in self.table.items():
            p = e.get("place")
            if not p:
                continue
            # The first entry with a name wins; a station's quantum code and inventory code
            # carry the same name [seen in locations.json].
            if p not in by_place and e.get("name"):
                by_place[p] = (e.get("name"), e.get("short") or e.get("name"))
            is_field = e.get("kind") == "field"
            for text in (e.get("name"), e.get("short"), code):
                k = norm(text)
                if len(k) < 3:
                    continue
                # 'CRU L5' (the field) and 'CRU-L5' (the station) read the same: the station
                # wins, since that is where a timer or a sale is; a field is named 'CRU-L5 field'.
                if k not in by_name or (by_name[k] in field and not is_field):
                    by_name[k] = p
            if is_field:
                field.add(p)
        self._by_place, self._by_name = by_place, by_name

    def place_name(self, place):
        """The display name of a place key ('mic-l2' -> 'MIC-L2 Long Forest Station')."""
        if not place:
            return None
        self._index()
        e = self._by_place.get(place)
        return e[0] if e else self.name(place)

    def place_short(self, place):
        if not place:
            return None
        self._index()
        e = self._by_place.get(place)
        return e[1] if e else self.short(place)

    def find_place(self, text):
        """The place a text names: a code from either family, a name or a short name in any
        case and punctuation ('MIC-L2', 'mic l2 long forest station'), or a longer text that
        holds one ('TDD New Babbage'). None when nothing fits."""
        if not text or not isinstance(text, str) or len(text) > MAX_FIND:
            return None                 # no place name is that long; and nothing long is kept
        if text in self._found:
            return self._found[text]
        e = self.table.get(text)
        if e and e.get("place"):
            out = e["place"]
        else:
            self._index()
            k = norm(text)
            out = self._by_name.get(k)
            if out is None and len(k) >= 5:
                # The longest known name inside the text, so 'TDD New Babbage' is New Babbage
                # and not a shorter name that happens to sit inside it.
                best = None
                for name, p in self._by_name.items():
                    if len(name) >= 5 and name in k and (best is None or len(name) > len(best[0])):
                        best = (name, p)
                out = best[1] if best else None
        if len(self._found) < MAX_FOUND:
            self._found[text] = out
        return out
