"""Day and night on a planet's ground (plan T1108, stage S): the sun's math, what was seen, and `board.daylight`.

dashboard/STATE.md, "`daylight`", has the shapes. A body turns once in `hours` on the real clock, the same on every
server seen; `reference/daylight.json` has that, the sun's direction and the angle its longitude 0 started from, and
the names table has each place's position on its body (`local`). So whether it is light at a place, and when that
changes, is arithmetic: a place's four changes are each at a fixed hour angle.

    turn = 360 * (t - 60 * shift - EPOCH) / (3600 * hours)
    H    = wrap180(star_lon - start_deg - turn - lon)       +90 morning horizon, 0 noon, -90 evening: H FALLS with time

The start angle is good to some minutes, and a patch can move it. What the user sees corrects it: a line of
data/daylight.jsonl for each sunrise, sunset, first light or last light told to Claude (`scdash.py sun saw`) or pressed
on the page, and for each time LAMP went on in a ship where the clock says it is day (`lamp_on`). `judge()` makes the
shift, its error and the clock's word of trust from those of the running build.

Where a job is comes from its map marker, which the log gives in the planet's own frame when the job is taken (T1119,
`State.marker_spot`): a place of the table, or a spot of its own, "Near ..." the closest one.

Pure but for `Sightings`, the file's reader and writer. The PC's clock is the clock, and times are seconds since 1970:
no time zone is in the math; the words take the caller's.
"""
import json
import math
import os
from pathlib import Path

from .words import short_day

EPOCH = 1577836800.0                 # 2020-01-01T00:00:00Z, where `start_deg` is told for
TWILIGHT = -12.0                     # the sun's height at first and last light: at -11.5 the user called it sunrise starting [told, Dec 23, 2026]
# each change: the sun's height, and the side of the day (+1 morning, H above 0; -1 evening)
CHANGES = {"light": (TWILIGHT, 1), "sunrise": (0.0, 1), "sunset": (0.0, -1), "dark": (TWILIGHT, -1)}
LAMP_ON = "lamp_on"

NAME = "daylight.jsonl"              # in the data folder: append only, a line a sighting
MAX_READ = 1 << 20                   # its newest part, at most this much, is read
LOOK_SECONDS = 5.0                   # the service looks at the file this often (one stat)

NEWEST = 6                           # sightings that count (R6), and how far off one may be, in minutes:
FAR_MIN, WILD_MIN = 37.0, 12.0       # ... from the model; from the median of three or more
SEEN_ERR = {"sunrise": 4.0, "sunset": 4.0, "light": 6.0, "dark": 6.0}
MODEL_ERR, LEAST_ERR, UNCHECKED_ERR = 5.0, 3, 30
LAMP_HEIGHT = 3.0                    # LAMP says something only with the sun this far above or below the horizon
LAMP_APART = 600.0                   # ... and two of them only this many seconds apart, both of the last day (R7)
LAMP_KEEP_S = 86400.0
ASK_S = 900.0                        # the page may ask this long before and after a change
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


def _first(body, lon, angle, shift):
    """A time the place was at this hour angle; it is there again after each whole turn."""
    return EPOCH + 60.0 * shift + 10.0 * body["hours"] * wrap180(body["star_lon"] - body["start_deg"] - lon - angle)


def _next_ms(body, lon, angle, now_ms, shift):
    """The next time after `now_ms` the place is at this hour angle, in whole ms: the same one whenever it is asked."""
    first, turn = _first(body, lon, angle, shift), 3600.0 * body["hours"]
    k = math.floor((now_ms / 1000.0 - first) / turn)
    ms = int(round((first + k * turn) * 1000))
    while ms <= now_ms:
        k += 1
        ms = int(round((first + k * turn) * 1000))
    return ms


def near(body, site, change, t, shift=0.0):
    """The time of this change nearest to `t`, or None at a place without it."""
    angle = site.angles[change] if site.angles else None
    if angle is None:
        return None
    first, turn = _first(body, site.lon, angle, shift), 3600.0 * body["hours"]
    return first + round((t - first) / turn) * turn


def light(body, site, now, shift=0.0):
    """({"state", "next", "next_ms", "then", "then_ms", "changes"}, the time in ms this holds until) at a place.
    The state goes by the changes themselves, so it is the new one at the very ms a change is given for."""
    if site.angles is None:
        return dict(dict.fromkeys(("state", "next", "next_ms", "then", "then_ms")), changes=[]), None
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

LANDS = frozenset(("alpine", "arctic", "beach", "desert", "forest", "grass", "mountains", "swamp"))   # the table's `land` words


class Site:
    """A place of the table; or a marker's spot away from all of them, with `place` None (`Sites.spot`)."""
    __slots__ = ("place", "name", "sub", "kind", "body", "town", "region", "hall", "land", "at", "lon", "lat", "angles")

    @property
    def under(self):
        """The line under the name: the town or the region, then the ground ("Liar's Ford · Desert")."""
        return " · ".join(x for x in (self.sub, self.land and self.land.capitalize()) if x) or None


def _fold(text):
    return " ".join(text.replace("’", "'").casefold().split())


class Sites:
    """The places on the bodies that have a row in daylight.json, from the names table (`RefData.day_sites` keeps one)."""

    def __init__(self, names, bodies):
        self.bodies = bodies
        self._on = {(b["system"], b["name"]): key for key, b in bodies.items()}
        self.by_place, self._of, self._named, outposts = {}, {}, {}, {}
        for code, e in names.table.items():
            body = self._on.get((e.get("system"), e.get("body")))
            if body is None:
                continue
            self._of[code] = body
            if e.get("kind") == "planet" or not isinstance(e.get("name"), str) or not isinstance(e.get("place"), str):
                continue
            s = Site()
            s.town = names.town(code) if e.get("kind") == "settlement" else None
            s.place, s.body, s.name = e["place"], body, (s.town and s.town["map"]) or e["name"]
            s.sub = e["name"] if s.name != e["name"] else next(
                (x for x in (e.get("town"), e.get("region")) if isinstance(x, str) and x), None)
            s.kind, s.region = e.get("kind"), e["region"] if isinstance(e.get("region"), str) else None
            s.hall = s.kind == "outpost" and e.get("guild_hall") is True
            s.land = e["land"] if isinstance(e.get("land"), str) and e["land"] in LANDS else None
            at = lonlat(e.get("local"))
            s.at = tuple(float(v) for v in e["local"]) if at else None
            s.lon, s.lat = at or (None, None)
            s.angles = angles(bodies[body], s.lat) if at else None
            self.by_place[s.place] = s
            if e.get("kind") == "outpost":
                outposts[_fold(e["name"])] = s.place
            for n in {_fold(n) for n in (s.place, s.name, e["name"])}:
                self._named.setdefault(n, []).append((e.get("kind") != "outpost", s.place))
        self._outposts = sorted(outposts.items(), key=lambda x: (-len(x[0]), x[0]))
        self._told, self._spots = {}, {}
        self.halls = {b: sorted((s for s in self.by_place.values() if s.hall and s.body == b), key=lambda s: s.name)
                      for b in bodies}
        self._ground = {b: [s for s in self.by_place.values() if s.at and s.kind != "region" and s.body == b] for b in bodies}
        self._radii = {b: (min(r), max(r)) for b, of in self._ground.items() for r in [[math.hypot(*s.at) for s in of]] if r}

    def body_of(self, code):
        """The body with a clock a location code is on, or None."""
        return self._of.get(code)

    def named(self, text):
        """The place of this name (a site before the town it is in), or None: no such name, or two of them."""
        found = sorted(set(self._named.get(_fold(text), ()))) if isinstance(text, str) else []
        return found[0][1] if found and (len(found) == 1 or found[0][0] != found[1][0]) else None

    def like(self, text, most=6):
        """Names that hold `text`, for a name nothing has."""
        t = _fold(text)
        return sorted({self.by_place[p].name for n, v in self._named.items() if t and t in n for _, p in v})[:most]

    def told(self, text):
        """The place of the longest outpost's name that stands whole in this text, with the name's length; or None."""
        if text not in self._told:
            if len(self._told) >= 300:
                self._told.clear()
            t = _fold(text)
            self._told[text] = next(((len(n), p) for n, p in self._outposts if _whole(n, t)), None)
        return self._told[text]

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
        close = min((x for x in by if x[0] <= SAME_M), key=lambda x: (x[2].kind != "outpost", x[0]), default=None)
        if close:
            return close[2]
        far, _, next_to = min(by, key=lambda x: x[:2])
        far = "%d m" % round(far, -1) if far < 950 else "%.1f km" % (far / 1000.0)
        s = Site()
        s.place, s.kind, s.body, s.town, s.region, s.hall, s.at = None, "spot", key, None, next_to.region, False, pos
        s.name, s.sub = "Near " + next_to.name, ", ".join(x for x in (far, s.region) if x)
        s.land = next_to.land
        s.lon, s.lat = lonlat(pos)
        s.angles = angles(self.bodies[key], s.lat)
        return s


def _whole(name, text):
    i = text.find(name)
    while i >= 0:
        j = i + len(name)
        if not text[i - 1:i].isalnum() and not text[j:j + 1].isalnum():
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
    if kind in ("planet", "region"):
        g = state.ground_now() or {}
        codes = [g.get("at"), g.get("town"), g.get("region")] + codes
    for code in codes:
        s = sites.by_place.get(state.names.place(code)) if code and sites.body_of(code) == body else None
        if s is not None and s.angles:
            return s.place
    return None


def stands(state, sites):
    """`here`, where what the user sees can be held against the clock: None with the region alone known, whose middle is up
    to 6 minutes of sun from its sites (a town's is within one). So nothing is asked there, and LAMP tells nothing."""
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
    words of an objective that is done."""
    told = [(o.get("state") == "active",) + f for o in c["objectives"] if isinstance(o.get("text"), str)
            for f in [sites.told(o["text"])] if f]
    is_open, _, place = max(told, default=(False, 0, None))
    m = state.marker_spot(c)
    key = sites.body_of(m["planet"]) if m else None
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
            got = _sighting(line, sites) if line.strip() else None
            if got:
                out.append(got)
            elif line.strip():
                skipped += 1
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
    try:
        x = json.loads(line.decode("utf-8"))
        ok = (type(x["t"]) is int and 0 < x["t"] < 4102444800000 and x["place"] in sites.by_place
              and (x["saw"] in SEEN_ERR or x["saw"] == LAMP_ON) and isinstance(x["by"], str) and isinstance(x["change"], str))
        return {k: x[k] for k in ("t", "place", "saw", "by", "change")} if ok else None
    except (ValueError, KeyError, TypeError, RecursionError):
        return None


def judge(lines, sites, key, change, now):
    """The clock of the body `key` on the build `change` (R6, R7): {"shift" in minutes, "err_min", "state", "saw",
    "seen_t"}, the last two the newest sunrise or sunset that counts. LAMP counts for LAMP_KEEP_S: `doubtful` ends."""
    body = sites.bodies[key]
    mine = [x for x in lines if change is not None and x["change"] == change and sites.by_place[x["place"]].body == key]
    home = change is not None and change == body["checked_change"]
    seen = []
    for x in sorted((x for x in mine if x["saw"] in SEEN_ERR), key=lambda x: x["t"])[-NEWEST:]:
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
    last = max((x["t"] for _, x in seen), default=0)
    lamps = {1: [], -1: []}                                  # LAMP on in the clock's day, and in its night
    for x in mine:
        if x["saw"] == LAMP_ON and x["t"] > last and now - x["t"] / 1000.0 < LAMP_KEEP_S:
            s = sites.by_place[x["place"]]
            alt = height(body, s.lon, s.lat, x["t"] / 1000.0, shift) if s.angles else 0.0
            if abs(alt) > LAMP_HEIGHT:
                lamps[1 if alt > 0 else -1].append(x["t"] / 1000.0)
    twice = {k: bool(v) and max(v) - min(v) >= LAMP_APART for k, v in lamps.items()}
    sun = [x for _, x in seen if x["saw"] in ("sunrise", "sunset")]
    state = "checked" if sun else "worked_out" if home or seen or twice[-1] else "unchecked"
    if state == "worked_out" and not seen:
        err = body["err_min"]
    return {"shift": round(shift, 3), "err_min": err, "state": "doubtful" if twice[1] else state,
            "saw": sun[-1]["saw"] if sun else None, "seen_t": sun[-1]["t"] / 1000.0 if sun else None}


def lamp_tells(clock, body, site, t):
    """Is LAMP going on here now worth a line (R8)? With the clock's sun well up it speaks against the clock; on a build
    nothing has checked yet it speaks for it with the sun well down."""
    alt = height(body, site.lon, site.lat, t, clock["shift"])
    return alt > LAMP_HEIGHT or (clock["state"] == "unchecked" and alt < -LAMP_HEIGHT)


def trust(clock, tz=None):
    """The clock's word of trust for the page: {"state", "text", "err_min"}."""
    state, err = clock["state"], clock["err_min"]
    if state == "checked":
        text = "%s seen %s: right to about %d min" % (clock["saw"].capitalize(), short_day(clock["seen_t"], tz), err)
    else:
        text = {"worked_out": "Worked out, right to about %d min" % err, "unchecked": "Not checked since the patch",
                "doubtful": "LAMP went on twice in its daylight"}[state]
    return {"state": state, "text": text, "err_min": err}


# ------------------------------------------------------------------------------ the page's block

def row(sites, place, now, shift):
    """(a place's row without its why, the time in ms it holds until)."""
    return _row(sites, sites.by_place[place], now, shift)


def _row(sites, s, now, shift):
    lit, until = light(sites.bodies[s.body], s, now, shift)
    return dict({"place": s.place, "name": s.name, "sub": s.under}, **lit), until


def halls(sites, key, now, shift):
    """([a row a guild hall], the time in ms the first of them holds until): those with light first, the most of it left
    at the top, then the dark ones, the first to get light at the top (R4). Light: not `dark`, until the change `dark`."""
    out = [row(sites, s.place, now, shift) for s in sites.halls[key]]

    def order(r):
        at = dict((n, ms) for n, ms in r["changes"])
        if r["state"] is None:
            return 2, 0.0, r["name"]
        if r["state"] != "dark":
            return 0, -at.get("dark", math.inf), r["name"]
        return 1, at.get("light", math.inf), r["name"]
    return sorted((r for r, _ in out), key=order), min((u for _, u in out if u), default=None)


def ask(sites, place, now, shift, told=()):
    """({"place", "options", "noted"} or None, when that changes in ms): the changes the page may ask about here, each from
    ASK_S before it to ASK_S after it (R10). `noted`: {an offered change: the ms it was last told for here}, for AGAIN_S, as
    long as `Sightings.had` takes it for the same one; `told`: [(place, change, ms)], pressed or told to Claude."""
    s = sites.by_place[place]
    body, now_ms, options, edges = sites.bodies[s.body], math.floor(now * 1000.0), [], []
    for name, angle in (s.angles or {}).items():
        if angle is None:
            continue
        nxt = _next_ms(body, s.lon, angle, now_ms, shift)
        for ms in (nxt - int(round(3600000.0 * body["hours"])), nxt):
            start, end = ms - int(ASK_S * 1000), ms + int(ASK_S * 1000)
            if start <= now_ms < end:
                options.append((ms, name))
            edges += [e for e in (start, end) if e > now_ms]
    names, noted, again = [n for _, n in sorted(options)], {}, int(AGAIN_S * 1000)
    for where, saw, ms in told:
        if where == place and saw in names and abs(now_ms - ms) < again:
            noted[saw] = max(ms, noted.get(saw, ms))
    edges += [ms + again for ms in noted.values()]
    return {"place": place, "options": names, "noted": noted} if names else None, min(edges, default=None)


def block(ctx, hint, named):
    """`board.daylight` and the ms it holds until: ({...}, ms), or (None, None) where it has nothing to say (R1).
    `hint`: the service's {"clocks": {body: judge()}, "ask": may the page ask, "told": as `ask` takes it}, or None: the
    clock with nothing seen.
    `named`: a contract's (id, title) as the views send them."""
    st = ctx.state
    sites = ctx.ref.day_sites(st.names)
    if not sites.bodies:
        return None, None
    to_body, to = heading(st, sites, ctx.f.jump)
    loc = st.location
    at_body = sites.body_of(loc["code"]) if loc and loc["left"] is None else None
    work = jobs(st, sites)
    key = to_body or at_body or (work[0][1].body if work else None)
    if key is None:
        return None, None
    hint = hint if isinstance(hint, dict) else {}
    clock = (hint.get("clocks") or {}).get(key) or judge((), sites, key, st.session["build"], ctx.now)
    shift, at = clock["shift"], here(st, sites)
    rows, seen, until, at_site = [], set(), [], {}
    for c, s in work:                                        # every contract whose site a row is, whatever the row's why
        at_site.setdefault(s, []).append(named(c)[0])
    of = sites.by_place.get
    for why, s, c in [("heading", of(to), None), ("here", of(at), None)] + [("job", s, c) for c, s in work]:
        if s is None or s in seen or s.body != key or len(rows) >= MAX_ROWS:
            continue
        seen.add(s)
        r, holds = _row(sites, s, ctx.now, shift)
        if why == "here" and s.kind == "settlement":
            r["name"] = "Near " + r["name"]                 # the log says the town, not which of its sites
        cid, title = named(c) if c else (None, None)
        rows.append(dict(r, why=why, job=title, contract=cid, contracts=at_site.get(s, [])))
        until.append(holds)
    all_halls, holds = halls(sites, key, ctx.now, shift)
    asks = hint.get("ask") is True and of(at) in seen and stands(st, sites) == at
    asked, edge = ask(sites, at, ctx.now, shift, hint.get("told") or ()) if asks else (None, None)
    body = sites.bodies[key]
    return {"body": body["name"], "turn_min": round(body["hours"] * 60.0, 1), "trust": trust(clock, ctx.tz),
            "rows": rows, "halls": all_halls, "ask": asked}, min((x for x in until + [holds, edge] if x), default=None)
