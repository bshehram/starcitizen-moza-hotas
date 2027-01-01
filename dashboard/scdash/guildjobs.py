"""The Mercenary Guild jobs' strategy (plan T1127, stage S): the table `reference/guild_jobs.json`, `board.guild`, and the
bytes of `GET /api/guild`.

dashboard/STATE.md, "`guild`", has the shapes. The words, the ratings and each site's turrets are the table's, typed in
`reference/guild_jobs.hand.json` or counted in the game's files by the builder; `clean` keeps the rows that can be worked
with. This module works out which of them the moment calls for: the sites of each guild job held, from its map markers and
objectives (`job_sites`), the step each site is for, the jobs worth taking at a guild hall, and since when the user is on
private property, where turrets fire at 9 to 17 s, and the light at each site. The page counts from those times itself:
nothing here ticks.

A job is known by its contract's record name (`match`), never by its title: two jobs are titled "Crash the Party".

Pure: it reads no clock and no file.
"""
import math

from . import daylight
from . import killtargets
from .catalog import TableError, encode

PREFIX = "CB_MG_"                                            # how a guild job's record name starts
KINDS = ("terminal", "target", "generators", "indoors")      # what a step is
TAKES = ("yes", "ok", "leave")
RATES = ("green", "yellow", "red")
WAYS = ("go", "harder", "ground")                             # the groups of a board, in the order of RATES
TRAVEL = ("go to ", "return to ")                            # objectives that only say where to be
TERMINAL_WORD = "Computer"                                   # in the text of a terminal's objective
MAX_JOBS, MAX_SITES = 3, 4


# ------------------------------------------------------------------------------ the table

def clean(data):
    """The table as the rest of this module takes it, or None for one that cannot be used. A job or a site with a part of
    another type is left out alone; of two jobs with one record name the first keeps it."""
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list) or not isinstance(data.get("sites"), dict):
        return None
    fire, late = data.get("fire_s"), data.get("late_s")
    if not (_number(fire) and _number(late) and 0 < fire <= late):
        return None
    jobs, by_match = [], {}
    for row in data["jobs"]:
        job = _job(row)
        match = [m for m in row["match"] if m not in by_match] if job else []
        if match and all(job["id"] != j["id"] for j in jobs):
            jobs.append(job)
            by_match.update(dict.fromkeys(match, job))
    if not jobs:
        return None
    sites = {k: s for k, s in ((k, _site(v)) for k, v in data["sites"].items()) if s}
    halls = [{"name": h["name"], "say": _text(h.get("say"))} for h in data.get("halls") or () if isinstance(h, dict) and _text(h.get("name"))] \
        if isinstance(data.get("halls", []), list) else []
    return {"fire_s": fire, "late_s": late, "halls": halls, "way_in": _opening(data.get("way_in")), "opening": _opening(data.get("opening")), "tip": _text(data.get("tip")),
            "drop": _text(data.get("drop")), "standing": _text(data.get("standing")), "jobs": jobs, "by_match": by_match, "sites": sites}


def job_for(table, internal):
    """The job of a contract's record name, or None: an exact match, for titles are shared."""
    return table["by_match"].get(internal)


def _number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _count(x):
    return isinstance(x, int) and not isinstance(x, bool) and x >= 0


def _text(x):
    return x if isinstance(x, str) and x else None


def _texts(x):
    return isinstance(x, list) and all(_text(t) for t in x)


def _opening(x):
    """A block of the highlights: `opening`, or `way_in`, which has no `turrets` (T1256)."""
    if not isinstance(x, dict) or not _text(x.get("title")) or not _texts(x.get("lines")):
        return None
    t = x.get("turrets")
    return {"title": x["title"], "lines": x["lines"],
            "turrets": {k: {"do": v["do"], "reach": v.get("reach")} for k, v in t.items() if isinstance(v, dict) and _text(v.get("do"))}
            if isinstance(t, dict) else {}}


def _board(x):
    """The names on offer by how to go in, each a phrase or names: `go` and `harder` by air, `ground` on the ground, and `why` the
    reason of each; None for another shape."""
    out, why = {k: x.get(k) for k in WAYS}, x.get("why", {})
    if not all(v is None or _text(v) or _texts(v) for v in out.values()) or not isinstance(why, dict):
        return None
    return dict(out, why={k: v for k, v in why.items() if out.get(k) and _text(v)})


def _words(x):
    """What a job with words of its own calls the groups of WAYS, or None: then the page's own (T1256)."""
    return {k: x[k] for k in WAYS} if isinstance(x, dict) and all(_text(x.get(k)) for k in WAYS) else None


def _job(x):
    if not isinstance(x, dict) or not all(_text(x.get(k)) for k in ("id", "name")) or x.get("take") not in TAKES \
            or not _texts(x.get("match")) or not _texts(x.get("how", [])) or not isinstance(x.get("steps", []), list):
        return None
    out = {"id": x["id"], "name": x["name"], "take": x["take"], "how": x.get("how", []), "board": None, "steps": [],
           "regional": x.get("regional") is True, "on_foot": x.get("on_foot") is True, "words": _words(x.get("words")),
           "at": {k: b for k, b in ((k, _board(v)) for k, v in x["at"].items() if isinstance(v, dict)) if b} if isinstance(x.get("at"), dict) else {}}
    for k in ("prize", "what", "runs", "why"):
        if x.get(k) is not None and _text(x[k]) is None:
            return None
        out[k] = x.get(k)
    if x.get("board") is not None:
        out["board"] = _board(x["board"]) if isinstance(x["board"], dict) else None
        if out["board"] is None:
            return None
    for s in x.get("steps", []):
        if not isinstance(s, dict) or s.get("kind") not in KINDS or not _texts(s.get("sizes")) or not _texts(s.get("plan", [])) \
                or any(s.get(k) is not None and _text(s[k]) is None for k in ("rule", "red")):
            return None
        out["steps"].append({"kind": s["kind"], "sizes": s["sizes"], "rule": s.get("rule"), "red": s.get("red"), "plan": s.get("plan", [])})
    return out


def _site(x):
    if not isinstance(x, dict) or not _text(x.get("size")) or not isinstance(x.get("turrets"), list) \
            or not all(_count(n) for n in x["turrets"]) or not isinstance(x.get("rate"), dict):
        return None
    notes = x.get("notes") if isinstance(x.get("notes"), dict) else {}
    return {"size": x["size"], "turrets": x["turrets"],
            "generators": x["generators"] if _count(x.get("generators")) else None,
            "open": x["open"] if _count(x.get("open")) else None,
            "rate": {k: v for k, v in x["rate"].items() if k in KINDS and v in RATES},
            "notes": {k: v for k, v in notes.items() if k in KINDS and _text(v)}}


def make(ref):
    """(bytes, rev) of `GET /api/guild`: the way in, the opening, the line of the jobs for standing and every job, less the record
    names. TableError with no table."""
    table = ref.guild_jobs()
    if table is None:
        raise TableError("guild_jobs.json is missing or cannot be used")
    return encode({k: table[k] for k in ("halls", "way_in", "opening", "standing", "jobs")})


# ------------------------------------------------------------------------------ the sites of a job

class _At:
    """A site of a job: `open` until its own objective is done, `reached` the time it was, `over` with the work there done."""
    __slots__ = ("site", "open", "reached", "over")

    def __init__(self, site, is_open, reached):
        self.site, self.open, self.reached, self.over = site, is_open, reached, not is_open and reached is None


def _same(a, b):
    return a is b or (a.place is None and b.place is None and a.body == b.body and math.dist(a.at, b.at) <= daylight.SAME_M)


def _told(sites, o):
    """The site an objective's words name, or None."""
    named = sites.told(o["text"]) if isinstance(o.get("text"), str) else None
    return sites.by_place[named[1]] if named else None


def _site_of(sites, c, o):
    """The site of an objective: its marker's, else the one its words name; or None."""
    for m in reversed(c["_spots"]):
        key = sites.body_of(m["planet"]) if m["id"] and m["id"] == o["id"] else None
        s = sites.spot(key, m["pos"]) if key else None
        if s is not None:
            return s
    return _told(sites, o)


def job_sites(sites, c, large=None):
    """[(a site, is the user's work there now)] of a contract, at most MAX_SITES (R2). Its sites are its map markers' (all of
    them are written when the job is taken), then those its objectives name. Its own objective, "Go to ..." or "<name> Located
    at ...", opens a site and is complete on arrival; each other objective done ends the work at the site reached last before it. First
    the sites reached, the last one first, then the open ones in the markers' order, the one the view's large line names
    before them (`large`, that objective: by its marker, else by its words); with none of either the last one."""
    found = []
    for m in c["_spots"]:
        key = sites.body_of(m["planet"])
        s = sites.spot(key, m["pos"]) if key else None
        if s is not None:
            found = [x for x in found if not _same(x.site, s)] + [_At(s, m["open"], m["done"])]
    worked = []
    for o in c["objectives"]:
        text = o.get("text") if isinstance(o.get("text"), str) else ""
        reached = o["done"] if o["state"] == "complete" else None
        s = _told(sites, o)
        if s is not None and all(x.site is not s for x in found):
            found.append(_At(s, o["state"] == "active", reached))
        if not text.casefold().startswith(TRAVEL) and not killtargets.LOCATED_RE.match(text):
            worked += (o.get("_before") or []) + ([reached] if reached is not None else [])
    for t in sorted(worked):
        last = max((x for x in found if x.reached is not None and not x.over and x.reached <= t), key=lambda x: x.reached, default=None)
        if last is not None:
            last.over = True
    at = sorted((x for x in found if not x.open and not x.over), key=lambda x: -x.reached)
    named = _site_of(sites, c, large) if large else None
    still = sorted((x for x in found if x.open), key=lambda x: named is None or not _same(x.site, named))    # the rest keep their order
    out = [(x.site, True) for x in at] + [(x.site, False) for x in still]
    if not out and found:
        out = [(max(found, key=lambda x: x.reached or 0).site, False)]
    return out[:MAX_SITES]


def _step(job, row, c):
    """The job's step a site is for, by the site's size (R3): of two that fit the terminal until its objective is done, then
    the next. None with no row for the job or the site, or no step for its size."""
    fits = [s for s in job["steps"] if row["size"] in s["sizes"]] if job and row else []
    if len(fits) > 1:
        done = any(o["state"] == "complete" and TERMINAL_WORD in (o.get("text") or "") for o in c["objectives"])
        fits = [s for s in fits if (s["kind"] == "terminal") is not done] or fits
    return fits[0] if fits else None


# ------------------------------------------------------------------------------ the page's block

def _site_out(table, job, c, s, at):
    row = table["sites"].get(s.place)
    step = _step(job, row, c)
    out = {"place": s.place, "name": s.name, "sub": s.under, "at": at, "rate": None, "turrets": None, "generators": None,
           "open": None, "note": None}
    if row:
        sizes = row["turrets"]
        out.update(turrets=[["FOS-M%d" % n, sizes.count(n)] for n in sorted(set(sizes), reverse=True)],
                   generators=row["generators"], open=row["open"])
    if step:
        out.update(rate=row["rate"].get(step["kind"]), note=row["notes"].get(step["kind"]))
    return out, step


def _missing(table, kill, now, place):
    """The words on what the server did not make, a target (T1138) or the generators (T1186), from `c["_kill"]` at `now`:
    {"level", "say", "do"}, or None. `place`: the job's first site, whose row says how many generators there are."""
    found = kill and kill.missing(now)
    if not found:
        return None
    level, who = found[0], found[1] or "The target"
    if isinstance(kill, killtargets.Generators):
        who = "The generator" if (table["sites"].get(place) or {}).get("generators") == 1 else "The generators"
    if level == "firm":
        return {"level": level, "say": who + " never spawned", "do": " ".join(["Drop this job."] + ([table["drop"]] if table["drop"] else []))}
    if getattr(kill, "kind", None) == "ship":
        return {"level": level, "say": "The target is in a ship, not here yet: wait before you fly", "do": None}
    return {"level": level, "say": "No sign of %s yet: wait before you fly" % (found[1] or "the target"), "do": None}


def _judged_at(ctx):
    """The time a wait is judged at (T1138): now while the game runs and its log is read to the end, else its last line's, so
    that no wait runs out in a log half read or after a crash."""
    return ctx.now if ctx.f.live and ctx.caught_up else min(ctx.now, ctx.state.session["last_t"] or ctx.now)


IN_A_SHIP = "The target is in a ship: fight it in the air, away from the site's turrets."
ON_FOOT = "The target is on foot, not in a ship."
WORST = "FOS-M8"                                              # on foot under one of these is no job for the ship (the user, Dec 26, 2026)


def _job_out(table, job, c, on, named, missing=None):
    rows = [_site_out(table, job, c, s, at) for s, at in on]
    first, step = rows[0]
    kind = step and step["kind"] == "target" and getattr(c["_kill"], "kind", None)       # what the log said at the computer (PG-41)
    if kind == "ship" and first["rate"]:
        first["rate"] = "yellow"                             # the site's own rate is for a man on foot there: this one is by air, and not easy
    plan, rule, (cid, title) = step["plan"] if step else [], step and step["rule"], named(c)
    take, why = job and job["take"], job and job["why"]
    if first["rate"] == "red":                               # not one for the ship: how the job's other sites are done is no help there
        rule, plan, first["note"] = step["red"] or rule, [table["drop"]] if table["drop"] else [], None
    if kind == "ship":
        rule, plan, first["note"] = IN_A_SHIP, [], None
    elif kind == "foot":
        rule = " ".join(filter(None, (ON_FOOT, rule)))
    lead = {"level": "ship", "say": None, "why": "The target is in a ship"} if kind == "ship" else None      # in the page's largest words
    worst = next((n for size, n in first["turrets"] or [] if size == WORST), 0)
    if kind == "foot" and worst:
        take, why = "leave", ON_FOOT
        lead = {"level": "stop", "say": "Drop this job", "why": "The target is on foot, under %d x %s" % (worst, WORST)}
    if missing and missing["level"] == "firm":               # nothing is left to do at any site; `missing` has the word on dropping
        take, why, rule, plan, first["note"] = "leave", None, None, [], None
        lead = {"level": "stop", "say": "Drop this job", "why": missing["say"]}
    return {"contract": cid, "id": job and job["id"], "name": job["name"] if job else title, "take": take,
            "prize": job and job["prize"], "why": why, "step": step and step["kind"],
            "words": job and job["words"], "on_foot": bool(job and job["on_foot"]),
            "rule": rule, "plan": plan, "missing": missing, "lead": lead, "sites": [r for r, _ in rows]}


def _hall(ctx, sites, table, held):
    """The jobs worth taking, on foot at a guild hall (R7); else None. `held`: the ids of the jobs held. On private property
    the user is at no hall: the log can go on naming the one they flew from [seen, Dec 23, 2026, 9:28 AM]."""
    s = sites.by_place.get(daylight.here(ctx.state, sites)) if ctx.f.on_foot and ctx.state.trespass is None else None
    if s is None or not s.hall:
        return None
    none, best = dict({k: None for k in WAYS}, why={}), table["halls"][0]["name"] if table["halls"] else s.name

    def board(j):                       # a job's names are the first hall's; another has its own, or is not the place for it (`leave`)
        own, away = j["at"].get(s.name), j["regional"] and s.name != best
        return dict(own or (not away and j["board"]) or none, leave="Not from here: take it at " + best if away and not own else None)
    return {"name": s.name,
            "jobs": [{"id": j["id"], "name": j["name"], "prize": j["prize"], "what": j["what"], "words": j["words"], **board(j)}
                     for j in table["jobs"] if j["take"] == "yes" and j["id"] not in held],
            "leave": list(dict.fromkeys(j["name"] for j in table["jobs"] if j["take"] == "leave")), "tip": table["tip"]}


def projection(guild):
    """What the recorder's page line keeps of `board.guild` (R11): [the first job's step, its first site's rating, does the
    clock run], or None with no job in it."""
    if not isinstance(guild, dict) or not guild.get("jobs"):
        return None
    job = guild["jobs"][0]
    return [job["step"], job["sites"][0]["rate"], guild["clock"] is not None]


def projected(v):
    """Is `v` such a list, or None? The recorder writes no other, and its reader takes no other."""
    return v is None or (isinstance(v, (list, tuple)) and len(v) == 3 and v[0] in KINDS + (None,) and v[1] in RATES + (None,)
                         and isinstance(v[2], bool))


def block(ctx, hint, named, large):
    """`board.guild` and the ms its light holds until: ({...}, ms), or (None, None) with nothing to say (R1). `hint`: the
    service's `hints["daylight"]`, or None. `named`: a contract's (id, title) as the views send them; `large`: its
    objective in the views' large type (`views.current_objective`), or None."""
    table = ctx.ref.guild_jobs()
    if table is None:
        return None, None
    sites = ctx.ref.day_sites(ctx.state.names)
    mine = [(c, job_for(table, c["internal"])) for c in ctx.f.active if (c["internal"] or "").startswith(PREFIX)]
    mine.sort(key=lambda x: x[0] is not ctx.f.contract)      # the leading one first, the rest as they were last touched
    jobs = [(c, job, on) for c, job in mine for on in [job_sites(sites, c, large(c))] if on]
    hall = _hall(ctx, sites, table, {job["id"] for _, job in mine if job})
    if not jobs and hall is None:
        return None, None
    out, until, at = [], [], _judged_at(ctx)
    for c, job, on in jobs[:MAX_JOBS]:
        kill = c["_kill"]
        out.append(_job_out(table, job, c, on, named, _missing(table, kill, at, on[0][0].place)))
        due = kill and kill.due(at)
        if due and at == ctx.now:                            # with the clock held a wait ends at the log's next line
            until.append(math.ceil(due * 1000))
    # The light has the clock of the planet the sites are on, wherever the user is: `board.daylight` may be another body's (T1149).
    key = jobs[0][2][0][0].body if jobs else None            # one planet's: a site on another has no light here
    clock = daylight.clock_of(hint, sites, key, ctx.state.session["build"]) if key else None
    for x, (_, _, on) in zip(out, jobs):
        for r, (s, _) in zip(x["sites"], on):
            lit, holds = daylight.light(sites.bodies[key], s, ctx.now, clock["shift"]) if s.body == key else (daylight.no_light(), None)
            r.update(lit)
            until.append(holds)
    since = ctx.state.trespass                               # None with no job: at a hall nobody is on private property
    return {"jobs": out, "more": max(0, len(jobs) - MAX_JOBS), "fire_s": table["fire_s"],     # the page says it before the clock runs too
            "daylight": daylight.face(sites, key, clock, ctx.tz) if key else None,
            "clock": None if since is None else {"in_ms": int(round(since * 1000)), "fire_s": table["fire_s"], "late_s": table["late_s"]},
            "hall": hall}, min((x for x in until if x), default=None)
