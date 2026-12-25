"""Day and night on the ground of every planet and moon (plans T1108 and T1144): the sun's math, what was seen,
`board.daylight`, the Daylight section's model and its catalog of places.

dashboard/STATE.md, "`daylight`", has the shapes. A body turns once in `hours` on the real clock, the same on every
server seen; `reference/daylight.json` has that, the sun's direction and the angle its longitude 0 started from. Each
place's position on its body is in the names table (`local`: Nyx I's) or in that file's `places` (every other body's).
So whether it is light at a place, and when that changes, is arithmetic: a place's four changes are each at a fixed hour
angle.

    turn = 360 * (t - 60 * shift - EPOCH) / (3600 * hours)
    H    = wrap180(star_lon - start_deg - turn - lon)       +90 morning horizon, 0 noon, -90 evening: H FALLS with time

The start angle is good to some minutes, and a patch can move it. What the user sees corrects it: a line of
data/daylight.jsonl for each sunrise, sunset, first light or last light told to Claude (`scdash.py sun saw`) or pressed
on the page. `judge()` makes the shift, its error and the clock's word of trust from those of the running build, for the
body they were seen on alone. (Until Dec 24, 2026 LAMP going on counted too; those lines, `lamp_on`, are passed over.)

Where a job is comes from its map marker, which the log gives in the planet's own frame when the job is taken (T1119,
`State.marker_spot`): a place of the table, or a spot of its own, "Near ..." the closest one.

Pure but for `Sightings`, the file's reader and writer. The PC's clock is the clock, and times are seconds since 1970:
no time zone is in the math; the words take the caller's.
"""
import json
import math
import os
import re
import sys
from pathlib import Path

from .catalog import encode
from .words import short_day

EPOCH = 1577836800.0                 # 2020-01-01T00:00:00Z, where `start_deg` is told for
TWILIGHT = -12.0                     # the sun's height at first and last light: at -11.5 the user called it sunrise starting [told, Dec 23, 2026]
# each change: the sun's height, and the side of the day (+1 morning, H above 0; -1 evening)
CHANGES = {"light": (TWILIGHT, 1), "sunrise": (0.0, 1), "sunset": (0.0, -1), "dark": (TWILIGHT, -1)}
HOME = "nyx-i"                       # the section's body with nothing else to go by
SYSTEMS = ("Nyx", "Stanton", "Pyro")
BODIES, SITES = frozenset(("planet", "moon")), frozenset(("outpost", "landing zone"))     # kinds of the names table
STILL = ({"name": "Levski", "system": "Nyx", "say": "no day or night there"},               # places with no turn to go by
         {"name": "Fuego", "system": "Pyro", "say": "it does not turn: always light or always dark, which one is not known"})

NAME = "daylight.jsonl"              # in the data folder: append only, a line a sighting
MAX_READ = 1 << 20                   # its newest part, at most this much, is read
LOOK_SECONDS = 5.0                   # the service looks at the file this often (one stat)

NEWEST = 6                           # sightings that count (R6), and how far off one may be, in minutes:
FAR_MIN, WILD_MIN = 37.0, 12.0       # ... from the model; from the median of three or more
SEEN_ERR = {"sunrise": 4.0, "sunset": 4.0, "light": 6.0, "dark": 6.0}
MODEL_ERR, LEAST_ERR, UNCHECKED_ERR = 5.0, 3, 30
ASK_S = 900.0                        # the page may ask this long before and after a change, or as long as the clock may be off
AGAIN_S = 1200.0                     # the same change at the same place, told again this soon, is one sighting
MAX_ROWS = 8
SAME_M = 300.0                       # a job's marker this close to a place is that place's, and two markers are one spot
GROUND_M = 10000.0                   # ... and a spot this much higher or lower than all of a body's places is not on it


# ------------------------------------------------------------------------------ the sun

def lonlat(local):
    """(longitude, latitude) in degrees of a place at `local` (x, y, z from the body's center), or None."""
    try:
        x, y, z = (float(v) for v in local)
    except (TypeError, ValueError):
        return None
    if not all(map(math.isfinite, (x, y, z))) or not (x or y or z):
        return None
    return math.degrees(math.atan2(y, x)), math.degrees(math.atan2(z, math.hypot(x, y)))


def wrap180(a):
    return (a + 180.0) % 360.0 - 180.0


def hour_angle(body, lon, t, shift=0.0):
    turn = 360.0 * (t - 60.0 * shift - EPOCH) / (3600.0 * body["hours"])
    return wrap180(body["star_lon"] - body["start_deg"] - turn - lon)


def height(body, lon, lat, t, shift=0.0):
    """The sun's height over the horizon, in degrees."""
    la, ls, h = (math.radians(v) for v in (lat, body["star_lat"], hour_angle(body, lon, t, shift)))
    return math.degrees(math.asin(max(-1.0, min(1.0, math.sin(la) * math.sin(ls) + math.cos(la) * math.cos(ls) * math.cos(h)))))


def angles(body, lat):
    """{change: its hour angle at this latitude, or None where the sun never gets to that height}."""
    la, ls = math.radians(lat), math.radians(body["star_lat"])
    flat, out = math.cos(la) * math.cos(ls), {}
    for name, (alt, side) in CHANGES.items():
        c = (math.sin(math.radians(alt)) - math.sin(la) * math.sin(ls)) / flat if flat > 1e-9 else 2.0
        out[name] = side * math.degrees(math.acos(c)) if -1.0 < c < 1.0 else None
    return out


def local_time(body, lon, now, shift=0.0):
    """The hour by the place's own sun, "14:20": noon is the sun at its highest, a turn has 24 of them. In steps of 10
    minutes: on Nyx I a local hour is 6 real minutes, and the clock is not good to less (plan T1144 A2)."""
    n = int((12.0 - hour_angle(body, lon, now, shift) / 15.0) % 24.0 * 6.0 + 1e-6) % 144
    return "%02d:%02d" % (n // 6, n % 6 * 10)


def _first(body, lon, angle, shift):
    """A time the place was at this hour angle; it is there again after each whole turn."""
    return EPOCH + 60.0 * shift + 10.0 * body["hours"] * wrap180(body["star_lon"] - body["start_deg"] - lon - angle)


def _turn_ms(body):
    return int(round(3600000.0 * body["hours"]))


def _next_ms(body, lon, angle, now_ms, shift):
    """The next time after `now_ms` the place is at this hour angle, in whole ms: the same one whenever it is asked."""
    first, turn = _first(body, lon, angle, shift), 3600.0 * body["hours"]
    k = math.floor((now_ms / 1000.0 - first) / turn)
    ms = int(round((first + k * turn) * 1000))
    while ms <= now_ms:
        k += 1
        ms = int(round((first + k * turn) * 1000))
    return ms


def at_local(body, lon, hour, now, shift=0.0, err_min=0):
    """(the moment in ms a place's own clock reads `hour`, 22.5 for 22:30, on `local_time`'s clock; is that about now?):
    the next one after `now`, or, where the nearest one, to come or just over, is no farther off than the clock may be, that
    one. The rule in one sentence is in STATE.md, "The daylight catalog": the page does the same sum."""
    now_ms = math.floor(now * 1000.0)
    ms = _next_ms(body, lon, 180.0 - 15.0 * hour, now_ms, shift)
    last, wide = ms - _turn_ms(body), 60000 * err_min
    if now_ms - last <= min(wide, ms - now_ms):
        return last, True
    return ms, ms - now_ms <= wide


def hour_of(text):
    """The hour in "22:00", "22", "10pm", "10:30 pm", "midnight" or "noon" (22.5 for 22:30), or None."""
    t = " ".join(text.lower().split())
    if t in ("midnight", "noon"):
        return 12.0 if t == "noon" else 0.0
    m = re.fullmatch(r"([0-9]{1,2})(?::([0-5][0-9]))?(?: ?([ap])m)?", t)
    h, half = (int(m[1]), m[3]) if m else (24, None)
    if h > 23 or half and not 1 <= h <= 12:
        return None
    return (h % 12 + 12 * (half == "p") if half else h) + int(m[2] or 0) / 60.0


def near(body, site, change, t, shift=0.0):
    """The time of this change nearest to `t`, or None at a place without it."""
    angle = site.angles[change] if site.angles else None
    if angle is None:
        return None
    first, turn = _first(body, site.lon, angle, shift), 3600.0 * body["hours"]
    return first + round((t - first) / turn) * turn


def no_light():
    """A row's light where it is not known."""
    return dict(dict.fromkeys(("state", "next", "next_ms", "then", "then_ms")), changes=[])


def light(body, site, now, shift=0.0):
    """({"state", "next", "next_ms", "then", "then_ms", "changes"}, the time in ms this holds until) at a place.
    The state goes by the changes themselves, so it is the new one at the very ms a change is given for."""
    if site.angles is None:
        return no_light(), None
    now_ms = math.floor(now * 1000.0)
    when = {n: _next_ms(body, site.lon, a, now_ms, shift) for n, a in site.angles.items() if a is not None}
    alt, h = height(body, site.lon, site.lat, now, shift), hour_angle(body, site.lon, now, shift)
    day = when["sunset"] < when["sunrise"] if "sunset" in when else alt >= 0
    lit = when["dark"] < when["light"] if "dark" in when else alt >= TWILIGHT
    state = "day" if day else "dark" if not lit else "dusk" if h < 0 else "dawn"
    changes = sorted(([n, ms] for n, ms in when.items()), key=lambda x: x[1])
    holds = [ms for _, ms in changes]
    if len(changes) < 4 and state in ("dusk", "dawn"):       # near a pole dusk turns to dawn with no change between
        holds += [_next_ms(body, site.lon, a, now_ms, shift) for a in (0.0, 180.0)]
    pair = (changes + [[None, None]] * 2)[:2]
    return {"state": state, "next": pair[0][0], "next_ms": pair[0][1], "then": pair[1][0], "then_ms": pair[1][1],
            "changes": changes}, min(holds, default=None)


# ------------------------------------------------------------------------------ the places

# the tables' ground words: a region's of Nyx I (`land` in the names table), and daylight.json's of every other body's places
LANDS = frozenset(("alpine", "arctic", "beach", "desert", "forest", "grass", "mountains", "swamp",
                   "acid", "barren", "city", "rock", "savanna", "scrapyard", "snow", "tundra", "volcanic"))
WOODS = frozenset(("Forest", "Savanna"))     # trees stand there by the word itself
NO_TREES = "no trees"                # the page's word beside the grounds
STAND, FIT = 1, 2                    # `Site.trees`: scattered trees stand there; trees can grow there, not known to stand


def ground(land):
    """A `land` word of the table as the page says it, or None: a place's (`Site.ground`), or a whole body's (its row's)."""
    return land.capitalize() if isinstance(land, str) and land in LANDS else None


class Site:
    """A place of the table; or a marker's spot away from all of them, with `place` None (`Sites.spot`). `trees`: 0, STAND or
    FIT; `mixed`: its ground is of more than one kind."""
    __slots__ = ("place", "name", "sub", "kind", "body", "town", "region", "hall", "hostile", "land", "trees", "mixed", "at", "lon",
                 "lat", "angles")

    @property
    def under(self):
        """The line under the name: the town or the region, then the ground ("Liar's Ford · Desert"); where a body has the
        name twice, the position ("69° N, 179° E")."""
        return " · ".join(x for x in (self.sub, self.ground) if x) or None

    @property
    def ground(self):
        """The ground as the page says it ("Desert"), or None: not known."""
        return ground(self.land)

    @property
    def part(self):
        """The region it is in; a region's own row is in it too. None where the body has none."""
        return self.name if self.kind == "region" else self.region


def _line(text):
    return " ".join(text.replace("’", "'").split())


def _fold(text):
    return _line(text.casefold())


def _of_body(table, body, kind):
    """What one of daylight.json's tables of the ground has for a body: a `kind`, an empty one where it has none."""
    got = table.get(body) if isinstance(table, dict) else None
    return got if isinstance(got, kind) else kind()


def meant(text, names):
    """Those of `names` that `text` is, any case; else those it is a part of."""
    t = _fold(text)
    return [n for n in names if _fold(n) == t] or [n for n in names if t and t in _fold(n)]


def still(text):
    """The place of STILL with this name, or None."""
    return next((x for x in STILL if _fold(x["name"]) == _fold(text)), None)


NUMBER = re.compile(r"[A-Za-z]+([0-9]+)([a-z]?)")            # a body's own code: Stanton2, Pyro5a, nyx1


class Sites:
    """The places with a position on the ground of the bodies that have a row in daylight.json (`RefData.day_sites` keeps
    one): the names table's, `places` (that file's: {body: {place: [x, y, z]}}) telling where one is that has no `local`, and
    `grounds` (its `lands`, `mixed`, `trees` and `trees_fit`, each by body) what it stands on where the names table does not."""

    def __init__(self, names, bodies, places=None, grounds=None):
        self.bodies = bodies
        lands, mixed, stand, fit = ({b: _of_body((grounds or {}).get(x), b, kind) for b in bodies} for x, kind in (
            ("lands", dict), ("mixed", list), ("trees", list), ("trees_fit", list)))
        on, spots = {(b["system"], b["name"]): key for key, b in bodies.items()}, places if isinstance(places, dict) else {}
        self.by_place, self._of, self._named, by_name, twice, number, left = {}, {}, {}, {}, {}, {}, []
        for code, e in names.table.items():
            body, kind = on.get((e.get("system"), e.get("body"))), e.get("kind")
            if body is None:
                continue
            if kind in BODIES:
                self._of[code] = body
                n = NUMBER.fullmatch(code)
                if n:
                    number[body] = int(n[1]), n[2]
                continue
            if not isinstance(e.get("name"), str) or not isinstance(e.get("place"), str):
                continue
            if e["place"] in self.by_place:                  # another code of the same place
                self._of[code] = self.by_place[e["place"]].body
                continue
            own = lonlat(e.get("local")) is not None
            spot = e["local"] if own else spots[body].get(e["place"]) if isinstance(spots.get(body), dict) else None
            at = lonlat(spot)
            if at is None:                                   # a station, a belt, a Lagrange point: over the body, not on it
                left.append((code, e["place"]))
                continue
            self._of[code] = body
            s = Site()
            s.town = names.town(code) if kind == "settlement" else None
            s.place, s.body, s.name = e["place"], body, (s.town and s.town["map"]) or e["name"]
            s.sub = e["name"] if s.name != e["name"] else next(
                (x for x in (e.get("town"), e.get("region")) if isinstance(x, str) and x), None)
            s.kind, s.region = kind, e["region"] if isinstance(e.get("region"), str) else None
            s.hall, s.hostile = kind == "outpost" and e.get("guild_hall") is True, e.get("stance") == "hostile"
            s.land = e.get("land") or lands[body].get(s.place)
            s.trees = STAND if s.place in stand[body] else FIT if s.place in fit[body] else 0
            s.mixed = s.place in mixed[body]
            s.at, (s.lon, s.lat) = tuple(float(v) for v in spot), at
            s.angles = angles(bodies[body], s.lat)
            self.by_place[s.place] = s
            twice.setdefault((body, _fold(s.name)), []).append(s)
            if kind in SITES:
                by_name.setdefault(_fold(e["name"]), []).append((s.place, None if own else _line(e["name"])))
            for n in {_fold(n) for n in (s.place, s.name, e["name"])}:
                self._named.setdefault(n, []).append((kind not in SITES, s.place))
        self._of.update((code, self.by_place[place].body) for code, place in left if place in self.by_place)
        for same in twice.values():
            for s in same if len(same) > 1 else ():
                s.sub = s.sub or "%d° %s, %d° %s" % (abs(round(s.lat)), "S" if s.lat < 0 else "N", abs(round(s.lon)), "W" if s.lon < 0 else "E")
        # a name two places have ("Derelict Outpost") names neither of them
        self._outposts = sorted(((n, *of[0]) for n, of in by_name.items() if len(of) == 1), key=lambda x: (-len(x[0]), x[0]))
        self._told, self._spots = {}, {}
        self.order = sorted(bodies, key=lambda b: (SYSTEMS.index(bodies[b]["system"]) if bodies[b]["system"] in SYSTEMS else len(SYSTEMS),
                                                   number.get(b, (math.inf, "")), bodies[b]["name"]))       # a planet, then its moons
        self.places = {b: [s for s in self.by_place.values() if s.kind != "settlement" and s.body == b] for b in bodies}
        for of in self.places.values():
            if not any(s.region for s in of):                # Nyx I's stand in the table's order, by region and town
                of.sort(key=lambda s: (s.name.lower(), s.place))
        self.halls = {b: sorted((s for s in of if s.hall), key=lambda s: s.name) for b, of in self.places.items()}
        self._ground = {b: [s for s in self.by_place.values() if s.kind != "region" and s.body == b] for b in bodies}
        self._radii = {b: (min(r), max(r)) for b, of in self._ground.items() for r in [[math.hypot(*s.at) for s in of]] if r}

    def body_of(self, code):
        """The body with a clock a location code is on the ground of, or the body itself; None for what is over it."""
        return self._of.get(code)

    def body_named(self, text):
        """The body of this name, or None."""
        return next((k for k, b in self.bodies.items() if _fold(b["name"]) == _fold(text)), None)

    def called(self, text):
        """The places of this name or id, the sites before the towns."""
        return [self.by_place[p] for _, p in sorted(set(self._named.get(_fold(text), ())))]

    def named(self, text):
        """The place of this name (a site before the town it is in), or None: no such name, or two of them."""
        found = sorted(set(self._named.get(_fold(text), ()))) if isinstance(text, str) else []
        return found[0][1] if found and (len(found) == 1 or found[0][0] != found[1][0]) else None

    def like(self, text, most=6):
        """Names that hold `text`, for a name nothing has."""
        t = _fold(text)
        return sorted({self.by_place[p].name for n, v in self._named.items() if t and t in n for _, p in v})[:most]

    def told(self, text, body=None):
        """The place of the longest site's name that stands whole in this text, with the name's length; or None. With
        `body` a place on that one alone. Many names away from Nyx I are plain words ("Fetch", "Elsewhere", "The Yard"):
        such a name counts in its own letters only, and one of a single word only after another word."""
        if (text, body) not in self._told:
            if len(self._told) >= 300:
                self._told.clear()
            t, own = _fold(text), _line(text)
            self._told[text, body] = next(((len(n), p) for n, p, exact in self._outposts
                                           if (_whole(n, t) if exact is None else _whole(exact, own, " " not in exact))
                                           and (body is None or self.by_place[p].body == body)), None)
        return self._told[text, body]

    def spot(self, key, pos):
        """Where a map marker at `pos` (x, y, z in meters from the center of the body `key`) is: the place of the table
        within SAME_M of it, a site before a town, else a Site of its own; None with the marker not on the ground."""
        if (key, pos) not in self._spots:
            if len(self._spots) >= 300:
                self._spots.clear()
            low, high = self._radii.get(key, (math.inf, 0.0))
            on = low - GROUND_M <= math.hypot(*pos) <= high + GROUND_M
            self._spots[key, pos] = self._spot(key, pos) if on else None
        return self._spots[key, pos]

    def _spot(self, key, pos):
        by = [(math.dist(s.at, pos), s.place, s) for s in self._ground[key]]
        close = min((x for x in by if x[0] <= SAME_M), key=lambda x: (x[2].kind not in SITES, x[0]), default=None)
        if close:
            return close[2]
        far, _, next_to = min(by, key=lambda x: x[:2])
        far = "%d m" % round(far, -1) if far < 950 else "%.1f km" % (far / 1000.0)
        s = Site()
        s.place, s.kind, s.body, s.town, s.region, s.hall, s.hostile, s.at = None, "spot", key, None, next_to.region, False, False, pos
        s.name, s.sub = "Near " + next_to.name, ", ".join(x for x in (far, s.region) if x)
        s.land, s.trees, s.mixed = next_to.land, 0, False
        s.lon, s.lat = lonlat(pos)
        s.angles = angles(self.bodies[key], s.lat)
        return s


def _whole(name, text, after=False):
    """Does `name` stand whole in `text`? With `after`, only where a word comes before it in the same sentence."""
    i = text.find(name)
    while i >= 0:
        j = i + len(name)
        if not text[i - 1:i].isalnum() and not text[j:j + 1].isalnum() and (not after or text[:i].rstrip()[-1:].isalnum()):
            return True
        i = text.find(name, i + 1)
    return False


def here(state, sites):
    """The place the user is at, on the ground of a body with a clock, as near as the log tells it (R3): the place
    itself, else the town they are in or toward, else the region. None elsewhere, and with the planet alone known."""
    loc = state.location
    body = sites.body_of(loc["code"]) if loc and loc["left"] is None else None
    if body is None:
        return None
    codes, kind = [loc["code"]], state.names.entry(loc["code"]).get("kind")
    if kind in BODIES or kind == "region":
        g = state.ground_now() or {}
        codes = [g.get("at"), g.get("town"), g.get("region")] + codes
    for code in codes:
        s = sites.by_place.get(state.names.place(code)) if code and sites.body_of(code) == body else None
        if s is not None:
            return s.place
    return None


def stands(state, sites):
    """`here`, where what the user sees can be held against the clock: None with the region alone known, whose middle is up
    to 6 minutes of sun from its sites (a town's is within one). So nothing is asked there."""
    place = here(state, sites)
    return None if place is None or sites.by_place[place].kind == "region" else place


def heading(state, sites, jump):
    """(the body, the place or None) the quantum target `jump` (rules.Facts.jump) is on; (None, None) for none."""
    if not jump:
        return None, None
    code = jump["target"]
    if state.names.known(code):
        s = sites.by_place.get(state.names.place(code))
        return sites.body_of(code), s.place if s and s.body == sites.body_of(code) else None
    place = sites.named(state.jump_word(jump))               # a number, by the name learned for it (T1109)
    return (sites.by_place[place].body, place) if place else (None, None)


def jobs(state, sites):
    """[(contract, its Site)] of the active contracts whose site is known; two spots within SAME_M are one Site."""
    out, spots = [], []
    for c in state.current_contracts():
        s = _job_site(state, sites, c)
        if s is not None and s.place is None:
            one = next((x for x in spots if x.body == s.body and math.dist(x.at, s.at) <= SAME_M), None)
            if one is None:
                spots.append(s)
            else:
                s = one
        if s is not None:
            out.append((c, s))
    return out


def _job_site(state, sites, c):
    """Where a contract's work is (T1119), or None. First the map marker of an objective not done yet; then the longest name
    that stands in the words of one; then, the work having gone on where the last marker was, that; then a name in the
    words of an objective that is done. A name counts only on the marker's body, when there is one."""
    m = state.marker_spot(c)
    key = sites.body_of(m["planet"]) if m else None
    told = [(o.get("state") == "active",) + f for o in c["objectives"] if isinstance(o.get("text"), str)
            for f in [sites.told(o["text"], key)] if f]
    is_open, _, place = max(told, default=(False, 0, None))
    at = sites.spot(key, m["pos"]) if key else None
    if at is not None and (m["open"] or not is_open):
        return at
    return sites.by_place.get(place)


# ------------------------------------------------------------------------------ what was seen

class Sightings:
    """data/daylight.jsonl: `lines` (dicts of `t` in ms, `place`, `saw`, `by`, `change`) as last read, `skipped` the
    lines passed over (not a line of ours, or of a place not in the table), `version` one higher at each new read."""

    def __init__(self, path):
        self.path, self.lines, self.skipped, self.version, self._sig = Path(path), [], 0, 0, None

    def refresh(self, sites):
        """One stat; read again when the file changed. True when it was read."""
        try:
            st = os.stat(self.path)
            sig = (st.st_mtime_ns, st.st_size)
        except FileNotFoundError:
            sig = ()
        if sig == self._sig:
            return False
        lines, skipped = self._read(sites) if sig else ([], 0)
        self.lines, self.skipped, self._sig = lines, skipped, sig
        self.version += 1
        return True

    def _read(self, sites):
        with open(self.path, "rb") as f:
            size = f.seek(0, os.SEEK_END)
            f.seek(max(0, size - MAX_READ))
            raw = f.read(MAX_READ).split(b"\n")
        if size > MAX_READ:
            raw = raw[1:]                                    # its first line is cut
        out, skipped = [], 0
        for line in raw:
            got = _sighting(line, sites) if line.strip() else {}
            if got:
                out.append(got)
            skipped += got is None
        return out, skipped

    def add(self, t, place, saw, by, change):
        """One line more, in one write. A last line without its end (a write cut short) is closed first, or the new one
        would be lost with it."""
        row = {"t": int(round(t * 1000)), "place": place, "saw": saw, "by": by, "change": change}
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOINHERIT", 0))
        try:
            end = os.lseek(fd, 0, os.SEEK_END)
            if end:
                os.lseek(fd, end - 1, os.SEEK_SET)
            torn = end and os.read(fd, 1) != b"\n"
            data = (b"\n" if torn else b"") + json.dumps(row).encode("ascii") + b"\n"
            if os.write(fd, data) != len(data):
                raise OSError("the line was not written whole")
        finally:
            os.close(fd)
        return row

    def had(self, t, place, saw):
        """Was this change told for this place within AGAIN_S of `t`?"""
        return any(x["place"] == place and x["saw"] == saw and abs(x["t"] / 1000.0 - t) < AGAIN_S for x in self.lines)


def _sighting(line, sites):
    """A line of the file, None when it is not one of ours, {} for an old line that no longer counts."""
    try:
        x = json.loads(line.decode("utf-8"))
        if x["saw"] == "lamp_on":
            return {}
        ok = (type(x["t"]) is int and 0 < x["t"] < 4102444800000 and x["place"] in sites.by_place
              and x["saw"] in SEEN_ERR and isinstance(x["by"], str) and isinstance(x["change"], str))
        return {k: x[k] for k in ("t", "place", "saw", "by", "change")} if ok else None
    except (ValueError, KeyError, TypeError, RecursionError):
        return None


def judge(lines, sites, key, change):
    """The clock of the body `key` on the build `change` (R6): {"shift" in minutes, "err_min", "state", "saw", "seen_t"},
    the last two the newest sunrise or sunset that counts. What was seen on another body says nothing about this one, not
    even one of the same hours: at 4.7 each moved, or not, by itself."""
    body = sites.bodies[key]
    mine = [x for x in lines if change is not None and x["change"] == change and sites.by_place[x["place"]].body == key]
    home = change is not None and change == body["checked_change"]       # never where it is null: nobody has checked it yet
    seen = []
    for x in sorted(mine, key=lambda x: x["t"])[-NEWEST:]:
        at = near(body, sites.by_place[x["place"]], x["saw"], x["t"] / 1000.0)
        if at is not None and abs(x["t"] / 1000.0 - at) <= FAR_MIN * 60.0:
            seen.append(((x["t"] / 1000.0 - at) / 60.0, x))
    if len(seen) >= 3:
        s = sorted(m for m, _ in seen)
        mid = (s[(len(s) - 1) // 2] + s[len(s) // 2]) / 2.0
        seen = [(m, x) for m, x in seen if abs(m - mid) <= WILD_MIN]
    shift, err = 0.0, UNCHECKED_ERR
    if seen:
        w = [(SEEN_ERR[x["saw"]] ** -2, m) for m, x in seen] + ([(MODEL_ERR ** -2, 0.0)] if home else [])
        total = sum(a for a, _ in w)
        shift = sum(a * m for a, m in w) / total
        err = max(LEAST_ERR, math.ceil(total ** -0.5 - 1e-9))
    elif home:
        err = body["err_min"]
    sun = [x for _, x in seen if x["saw"] in ("sunrise", "sunset")]
    return {"shift": round(shift, 3), "err_min": err, "state": "checked" if sun else "worked_out" if home or seen else "unchecked",
            "saw": sun[-1]["saw"] if sun else None, "seen_t": sun[-1]["t"] / 1000.0 if sun else None}


def trust(clock, tz=None):
    """The clock's word of trust for the page: {"state", "text", "err_min"}."""
    state, err = clock["state"], clock["err_min"]
    if state == "checked":
        text = "%s seen %s: right to about %d min" % (clock["saw"].capitalize(), short_day(clock["seen_t"], tz), err)
    else:
        text = {"worked_out": "Worked out, right to about %d min", "unchecked": "Not checked on this build: may be up to %d min off"}[state] % err
    return {"state": state, "text": text, "err_min": err}


def clock_of(hint, sites, key, change):
    """The clock of the body `key`: the one in the service's `hints["daylight"]` (`hint`), else as it stands with nothing seen."""
    return ((hint.get("clocks") if isinstance(hint, dict) else None) or {}).get(key) or judge((), sites, key, change)


def face(sites, key, clock, tz=None):
    """A clock as the page takes it, in `board.daylight` and in `board.guild` alike: whose it is, the turn a change comes round
    by, and its trust."""
    body = sites.bodies[key]
    return {"key": key, "body": body["name"], "turn_min": round(body["hours"] * 60.0, 1), "trust": trust(clock, tz)}


# ------------------------------------------------------------------------------ the page's block

def row(sites, place, now, shift):
    """(a place's row without its why, the time in ms it holds until)."""
    return _row(sites, sites.by_place[place], now, shift)


def _row(sites, s, now, shift):
    lit, until = light(sites.bodies[s.body], s, now, shift)
    return dict({"place": s.place, "name": s.name, "sub": s.under}, **lit), until


def _order(r):
    """Those with light first: day for good, then those that never get fully dark, then by how much of it is left, the most at
    the top, and twilight for good; then the dark ones, the first to get light at the top (R4), dark for good last. Light:
    not `dark`, until the change `dark`. The page sorts its lists the same way (web/app.js, `dsRank`)."""
    at = dict((n, ms) for n, ms in r["changes"])
    if r["state"] is None:
        return 2, 0.0, r["name"]
    if r["state"] == "dark":
        return 1, at.get("light", math.inf), r["name"]
    if not at:
        return 0, -math.inf if r["state"] == "day" else math.inf, r["name"]
    return 0, -at.get("dark", sys.float_info.max), r["name"]


def ground_on(sites, s):
    """A place's ground, else the word all of its body has, or None."""
    return s.ground or ground(sites.bodies[s.body].get("land"))


def picked(sites, key, region=None, halls=False, hostile=False, land=None):
    """The places of the body `key`, but its towns, that are all of what is asked: of this region (`Site.part`), a guild hall,
    hostile, on this ground. NO_TREES as the page has it: the ground is known, no wood, and no tree stands or can grow there."""
    def fits(s):
        g = ground_on(sites, s)
        return (region in (None, s.part) and (s.hall or not halls) and (s.hostile or not hostile)
                and (land in (None, g) or land == NO_TREES and bool(g) and not s.trees and g not in WOODS))
    return [s for s in sites.places[key] if fits(s)]


def listing(sites, key, now, shift, **only):
    """[a row a place of the body `key`, but its towns, that is all of `only` (`picked`)], in the halls' order."""
    return sorted((_row(sites, s, now, shift)[0] for s in picked(sites, key, **only)), key=_order)


def local_row(sites, place, hour, now, shift, err_min):
    """A place's row as it is when its own clock reads `hour` (`at_local`), with that moment, `at_ms`, and whether that is
    about now, `now`."""
    s = sites.by_place[place]
    ms, about = at_local(sites.bodies[s.body], s.lon, hour, now, shift, err_min)
    return dict(_row(sites, s, ms / 1000.0, shift)[0], at_ms=ms, now=about)


def local_listing(sites, key, hour, now, shift, err_min, **only):
    """[`local_row` a place, as `listing` picks them]: about now first, the nearest to it at the top, then the soonest first."""
    rows = [local_row(sites, s.place, hour, now, shift, err_min) for s in picked(sites, key, **only)]
    return sorted(rows, key=lambda r: (not r["now"], abs(r["at_ms"] - now * 1000.0), r["name"]))


def spread(sites, rows, most):
    """At most `most` of the rows, in their order: the first ones of each region in turn. A region is a band of longitude, so
    the first 60 of Nyx I's places as they come are one region's. Where a body has none, the first ones."""
    seen, turns = {}, []
    for i, r in enumerate(rows):
        part = sites.by_place[r["place"]].part
        seen[part] = seen.get(part, 0) + 1
        turns.append((seen[part], i))
    return [rows[i] for i in sorted(i for _, i in sorted(turns)[:most])]


def halls(sites, key, now, shift):
    """([a row a guild hall], the time in ms the first of them holds until), in `_order`."""
    out = [_row(sites, s, now, shift) for s in sites.halls[key]]
    return sorted((r for r, _ in out), key=_order), min((u for _, u in out if u), default=None)


def ask(sites, place, now, shift, told=(), err_min=0):
    """({"place", "options", "noted"} or None, when that changes in ms): the changes the page may ask about here, each from
    ASK_S before it to ASK_S after it (R10), or by as much as the clock may be off (`err_min`); of more than two the two
    nearest to now. `noted`: {an offered change: the ms it was last told for here}, for AGAIN_S, as long as `Sightings.had`
    takes it for the same one; `told`: [(place, change, ms)], pressed or told to Claude."""
    s = sites.by_place[place]
    body, now_ms, times, wide = sites.bodies[s.body], math.floor(now * 1000.0), [], int(max(ASK_S, 60.0 * err_min) * 1000)
    for name, angle in s.angles.items():
        if angle is not None:
            nxt = _next_ms(body, s.lon, angle, now_ms, shift)
            times += [(nxt - _turn_ms(body), name), (nxt, name)]
    times.sort()
    options = [x for x in times if x[0] - wide <= now_ms < x[0] + wide]
    options = sorted(sorted(options, key=lambda x: (abs(x[0] - now_ms), -x[0]))[:2])
    edges = [e for ms, _ in times for e in (ms - wide, ms + wide)]
    edges += [(a + b + 1) // 2 for (a, _), (b, _) in zip(times, times[2:]) if b - a <= 2 * wide]     # the nearest two are others from there
    edges = [e for e in edges if e > now_ms]
    names, noted, again = [n for _, n in options], {}, int(AGAIN_S * 1000)
    for where, saw, ms in told:
        if where == place and saw in names and abs(now_ms - ms) < again:
            noted[saw] = max(ms, noted.get(saw, ms))
    edges += [ms + again for ms in noted.values()]
    return {"place": place, "options": names, "noted": noted} if names else None, min(edges, default=None)


class _Around:
    """Where the user is heading, is and works, and every body's clock: what `block` and `view` are both made of. `hint`: the
    service's {"clocks": {body: judge()}, "ask": may the page ask, "told": as `ask` takes it}, or None: the clocks with
    nothing seen."""

    def __init__(self, ctx, hint):
        self.now, st = ctx.now, ctx.state
        self.sites, self.build = ctx.ref.day_sites(st.names), st.session["build"]
        self.hint = hint if isinstance(hint, dict) else {}
        self.to_body, self.to = heading(st, self.sites, ctx.f.jump)
        loc = st.location
        self.at_body = self.sites.body_of(loc["code"]) if loc and loc["left"] is None else None
        self.at, self.work = here(st, self.sites), jobs(st, self.sites)
        self.job_body = self.work[0][1].body if self.work else None

    def clock(self, key):
        return clock_of(self.hint, self.sites, key, self.build)

    def rows(self, named, key=None):
        """[(a site, its row, the time in ms that holds until)], no site twice: where the user is heading, where they are and
        the sites of their jobs; on the body `key` alone when it is given."""
        out, seen, at_site, of = [], set(), {}, self.sites.by_place.get
        for c, s in self.work:                               # every contract whose site a row is, whatever the row's why
            at_site.setdefault(s, []).append(named(c)[0])
        for why, s, c in [("heading", of(self.to), None), ("here", of(self.at), None)] + [("job", s, c) for c, s in self.work]:
            if s is None or s in seen or (key is not None and s.body != key) or len(out) >= MAX_ROWS:
                continue
            seen.add(s)
            r, holds = _row(self.sites, s, self.now, self.clock(s.body)["shift"])
            if why == "here" and s.kind == "settlement":
                r["name"] = "Near " + r["name"]             # the log says the town, not which of its sites
            cid, title = named(c) if c else (None, None)
            out.append((s, dict(r, why=why, job=title, contract=cid, contracts=at_site.get(s, [])), holds))
        return out


def block(ctx, hint, named):
    """`board.daylight` and the ms it holds until: ({...}, ms), or (None, None) where it has nothing to say (R1): one body's,
    of the jump under way, else where the user is, else of their newest job. `hint` as `_Around` takes it. `named`: a
    contract's (id, title) as the views send them."""
    a = _Around(ctx, hint)
    sites, key = a.sites, a.to_body or a.at_body or a.job_body
    if key is None:
        return None, None
    clock, rows = a.clock(key), a.rows(named, key)
    all_halls, holds = halls(sites, key, ctx.now, clock["shift"])
    asks = a.hint.get("ask") is True and any(s.place == a.at for s, _, _ in rows) and stands(ctx.state, sites) == a.at
    asked, edge = ask(sites, a.at, ctx.now, clock["shift"], a.hint.get("told") or (), clock["err_min"]) if asks and a.at else (None, None)
    return dict(face(sites, key, clock, ctx.tz), panel=bool(sites.halls[key]), rows=[r for _, r, _ in rows], halls=all_halls, ask=asked), \
        min((x for x in [u for _, _, u in rows] + [holds, edge] if x), default=None)


# ------------------------------------------------------------------------------ the Daylight section (plan T1144)

def view(ctx, hint, named):
    """The section's model: the body to open on and why, every body's clock, and the user's own rows on any body. The page
    works out all the other places from the catalog, and every time to come by itself."""
    a = _Around(ctx, hint)
    sites, st, now_ms = a.sites, ctx.state, math.floor(ctx.now * 1000.0)
    if not sites.bodies:
        return {"view": "daylight", "unavailable": True}
    known = [st.location and st.location["code"]] + [b and b["name"] for b in (st.body, st.near)]
    last = next((k for k in map(sites.body_of, known) if k), None)       # the ground they left, or were last near
    key, why = next(((k, w) for k, w in ((a.to_body, "heading"), (a.at_body, "here"), (a.job_body, "job"), (last, "last")) if k),
                    (HOME if HOME in sites.bodies else sites.order[0], None))
    clocks = {k: a.clock(k) for k in sites.order}
    return {"view": "daylight", "start": {"body": key, "name": sites.bodies[key]["name"], "why": why},
            "clocks": {k: {"shift_ms": int(round(c["shift"] * 60000)), "trust": trust(c, ctx.tz)} for k, c in clocks.items()},
            "rows": [dict(r, body=s.body, ground=s.ground, noon_ms=_next_ms(sites.bodies[s.body], s.lon, 0.0, now_ms, clocks[s.body]["shift"]))
                     for s, r, _ in a.rows(named)]}


def catalog(sites):
    """(bytes, rev) of `GET /api/catalog/daylight`: every place but the towns, by body, with the time of day its four changes
    and its noon come at: at every t = c + shift_ms (mod turn_ms), t in ms since 1970. No shift and no trust is in it: they
    move, and come with `view`."""
    return encode({"still": STILL, "bodies": [
        dict({"key": k, "name": sites.bodies[k]["name"], "system": sites.bodies[k]["system"], "turn_ms": _turn_ms(sites.bodies[k])},
             **_ground_of(ground(sites.bodies[k].get("land"))), places=[_entry(sites.bodies[k], s) for s in sites.places[k]])
        for k in sites.order if sites.places[k]]})


def _ground_of(word):
    return {"g": word} if word else {}


def _entry(body, s):
    def comes(angle):
        return None if angle is None else int(round(1000.0 * _first(body, s.lon, angle, 0.0))) % _turn_ms(body)
    out = {"p": s.place, "n": s.name, "k": "hall" if s.hall else {"region": "region", "landing zone": "city"}.get(s.kind, "site")}
    out.update((k, v) for k, v in (("s", s.sub), ("g", s.ground), ("t", s.trees), ("m", 1 if s.mixed else None), ("r", s.region),
                                       ("h", 1 if s.hostile else None)) if v)
    out["c"], out["z"] = [comes(s.angles[n]) for n in CHANGES], comes(0.0)
    if out["c"] == [None] * 4:                               # no change ever: the sun stays in one band
        alt = height(body, s.lon, s.lat, EPOCH)
        out["a"] = "day" if alt >= 0 else "dusk" if alt >= TWILIGHT else "dark"
    return out
