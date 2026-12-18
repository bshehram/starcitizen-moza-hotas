"""The ledger (stage FW5): what the earlier sessions' summaries say, for the board.

A new launch of the game resets the state, so what outlives a session is only what its summary
file said when it ended. The service walks the summaries (`service.ledger_walk`: newest first, the
current session's own left out, at most 200 files of at most 1 MB, stopping after the first that
ended more than 7 days before now) and hands what it parsed to `build`, which makes the board's
`ledger` hint:

- `carried`: the contracts still active at the end of the newest summary whose `world_entries` is
  above 0 (a launch that never reached the world is passed over), when that session ended less than
  72 hours before now. Only rows with a mission id and stage FW4's `objectives` counts (a summary
  from before FW4 gives none), less the ids the user dismissed; at most 30.
- `history`: every contract with an end status, counted once, whose end (else its summary's end)
  is within 7 days before now; the four givers with the most completed; the pay the log printed.
- `bought`: the open commodity buy of that same newest world summary (a line for the page, never
  the state's fact).
- `ships`: each of the user's own ships once, by the newest thing seen of it; at most 6.
- `lots` (plan T964 H-L2): the kiosk-bought lots still open, carried from the world summaries that ended within
  7 days before now (`hold.carry`: each summary's `hold` lots, less the later summaries' sales and lost ships,
  by class), a buy at most 7 days old, at most 12, each with `session` "earlier". A summary without `hold`
  (every one written before stage SW2b) gives none. Never put into the state (H-L3): `hold.build` meets them
  with this session's trades in the service.

Carried contracts are never held: nothing here puts one into the state, and no rule reads the
ledger. Whether a contract outlives a launch is not known.

Pure: no file, no clock (`now` is passed in). A summary is a file anyone could have edited, so
every function here takes any JSON value without raising, every text is cleaned and cut, and every
list is bounded. The hint is data, not words: stage TR1 words it for the page.
"""
import math

from . import hold as holdlib
from .events import real_mission
from .words import clean_text, iso, parse_time

CARRY_S = 72 * 3600          # a world session ended less than this before now gives carried rows
WEEK_S = 7 * 86400           # the history's span, and where the walk stops
MAX_CARRIED = 30             # carried rows in the hint
MAX_DISMISSED = 30           # dismissed ids in the user block
MAX_GIVERS = 4               # `history.by_giver`
MAX_SHIPS = 6                # `ships`
MAX_ID = 40                  # a mission id's length (real ones are UUIDs, 36)
MAX_ROWS = 1000              # contract rows, and own-ship rows, kept from one summary
TEXT = {"title": 120, "giver": 80, "kind": 40, "view": 40, "internal": 120, "commodity": 80,
        "place": 120, "ship": 80, "class": 80, "event": 40}
# A summary contract's status at the session's end -> its history count (state.END_STATUS's words)
ENDS = {"complete": "completed", "failed": "failed", "abandoned": "abandoned", "withdrawn": "withdrawn"}
SHIP_STATES = {"vehicle_destroyed": "destroyed", "ship_retrieved": "retrieved"}


def empty():
    """The hint after a walk that found nothing."""
    return {"carried": None, "history": None, "bought": None, "ships": [], "lots": []}


def mission_key(x):
    """A mission id as the ledger and the user block keep it: a text of 1 to 40 characters with no
    space, control or bidi character, that `events.real_mission` accepts (not all zeros); else None."""
    if not isinstance(x, str) or not 1 <= len(x) <= MAX_ID or clean_text(x) != x:
        return None
    if any(ch.isspace() for ch in x):
        return None
    return x if real_mission(x) else None


def _text(x, n):
    """A text cleaned (`clean_text`) and cut to `n` characters, or None (not a text, or empty)."""
    if not isinstance(x, str):
        return None
    t = clean_text(x).strip()[:n].strip()
    return t or None


def _when(x):
    """(seconds, ISO text) of a time `words.parse_time` reads, else (None, None)."""
    t = parse_time(x)
    return (t, iso(t)) if t is not None else (None, None)


def _count(x):
    """A whole number from 0 to a million (not a bool), else None."""
    if isinstance(x, bool) or not isinstance(x, int) or not 0 <= x <= 10 ** 6:
        return None
    return x


def _amount(x):
    """A finite number of at least 0 (not a bool) as a float, else None."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    try:
        v = float(x)
    except (OverflowError, ValueError):
        return None
    return v if math.isfinite(v) and v >= 0 else None


def _objectives(x):
    """Stage FW4's counts {"done", "open", "failed"}, each a whole number, else None."""
    if not isinstance(x, dict):
        return None
    out = {k: _count(x.get(k)) for k in ("done", "open", "failed")}
    return out if None not in out.values() else None


def _place(x):
    """A summary's worded place ({"code", "name", "place"}): its name, else its place, else None."""
    if not isinstance(x, dict):
        return None
    return _text(x.get("name"), TEXT["place"]) or _text(x.get("place"), TEXT["place"])


def _contract(c):
    if not isinstance(c, dict):
        return None
    status = c.get("status") if isinstance(c.get("status"), str) else None
    return {"mission_id": mission_key(c.get("mission_id")), "status": status,
            "title": _text(c.get("title"), TEXT["title"]),
            "giver_name": _text(c.get("giver_name"), TEXT["giver"]), "giver": _text(c.get("giver"), TEXT["giver"]),
            "kind": _text(c.get("kind"), TEXT["kind"]), "view": _text(c.get("view"), TEXT["view"]),
            "internal": _text(c.get("internal"), TEXT["internal"]),
            "accepted": _when(c.get("accepted"))[1], "ended": _when(c.get("ended"))[1],
            "objectives": _objectives(c.get("objectives")), "reward": _amount(c.get("reward"))}


def _ship(s):
    """An own ship's row with a readable `last`, else None (not own, or nothing seen of it)."""
    if not isinstance(s, dict) or s.get("own") is not True or not isinstance(s.get("last"), dict):
        return None
    last = s["last"]
    t = _when(last.get("t"))[1]
    event = _text(last.get("event"), TEXT["event"])
    if t is None or event is None:
        return None
    vid = s.get("vehicle_id")
    return {"vehicle_id": vid if isinstance(vid, (str, int)) and not isinstance(vid, bool) else None,
            "name": _text(s.get("name"), TEXT["ship"]), "class": _text(s.get("class"), TEXT["class"]),
            "own": True, "last": {"event": event, "t": t, "place": {"name": _place(last.get("place"))}}}


def _bought(b):
    if not isinstance(b, dict):
        return None
    commodity = _text(b.get("commodity"), TEXT["commodity"])
    if commodity is None:
        return None
    place = _place(b.get("at")) if "at" in b else _text(b.get("place"), TEXT["place"])
    return {"commodity": commodity, "scu": _amount(b.get("scu")), "price": _amount(b.get("price")),
            "place": place, "t": _when(b.get("t"))[1]}


def digest(sm):
    """What the ledger needs of one summary, cleaned and bounded, in the summary's own key names (so
    a digest is a summary `digest` and `build` take again, with the same result); None when the
    summary cannot be read: not an object, or a `contracts` or `ships` that is there and not a list.
    Inside, what cannot be read is left out, never fatal: a row that is not an object, a time that
    is not one (None), a title that is a number (None), a count that is not a whole number (no
    `objectives`). At most MAX_ROWS contract rows and MAX_ROWS own-ship rows are kept (a real
    session has tens; a cut is not noticed: a guard on memory, not a figure)."""
    if not isinstance(sm, dict):
        return None
    contracts, ships = sm.get("contracts", []), sm.get("ships", [])
    if not isinstance(contracts, list) or not isinstance(ships, list):
        return None
    world = _count(sm.get("world_entries"))
    rows = []
    for c in contracts:
        row = _contract(c)
        if row is not None:
            rows.append(row)
            if len(rows) >= MAX_ROWS:
                break
    own = []
    for s in ships:
        row = _ship(s)
        if row is not None:
            own.append(row)
            if len(own) >= MAX_ROWS:
                break
    session = sm.get("session")
    return {"session": session if isinstance(session, str) and len(session) <= 200 else None,
            "end": _when(sm.get("end"))[1], "world_entries": world or 0,
            "contracts": rows, "ships": own, "bought": _bought(sm.get("bought")),
            "hold": holdlib.clean_block(sm.get("hold"))}


def _digests(summaries, digested=False):
    """Each summary through `digest`, those it cannot read left out. `digested`: the list is already
    `digest`'s output (the service's kept walk) and is taken as it is, so a dismiss does not clean
    every row again under the service's lock (review of FW5)."""
    if not isinstance(summaries, (list, tuple)):
        return []
    if digested:
        return list(summaries)
    return [d for d in (digest(sm) for sm in summaries) if d is not None]


def _newest_world(ds):
    return next((d for d in ds if d["world_entries"] > 0), None)


def _candidates(ds, now):
    """The newest world summary's carried rows before the dismissed ids are taken out (each mission
    id once, the first kept), and that summary; ([], summary) past 72 hours."""
    d = _newest_world(ds)
    if d is None:
        return [], None
    end_t = parse_time(d["end"])
    if end_t is None or not isinstance(now, (int, float)) or now - end_t >= CARRY_S:
        return [], d
    out, seen = [], set()
    for c in d["contracts"]:
        mid = c["mission_id"]
        if c["status"] != "active" or mid is None or c["objectives"] is None or mid in seen:
            continue
        seen.add(mid)
        out.append(c)
    return out, d


def carried_candidates(summaries, now, digested=False):
    """The mission ids that are carried rows of the newest world summary before the dismissed ids
    are taken out: the service keeps in `tracker.dismissed` only ids in this list. `digested` as for
    `build`."""
    return [c["mission_id"] for c in _candidates(_digests(summaries, digested), now)[0]]


def _dismissed_set(dismissed):
    if not isinstance(dismissed, (list, tuple, set, frozenset)):
        return set()
    return {x for x in dismissed if isinstance(x, str)}


def _carried(ds, now, dismissed):
    rows, d = _candidates(ds, now)
    gone = _dismissed_set(dismissed)
    out = []
    for c in rows:
        if c["mission_id"] in gone:
            continue
        o = c["objectives"]
        out.append({"id": c["mission_id"], "title": c["title"], "giver": c["giver_name"] or c["giver"],
                    "kind": c["kind"], "view": c["view"], "internal": c["internal"], "accepted": c["accepted"],
                    "done": o["done"], "open": o["open"], "failed": o["failed"]})
        if len(out) >= MAX_CARRIED:
            break
    return {"session_end": d["end"], "rows": out} if out else None


class _Tally:
    """The history's counts as they are added up."""

    def __init__(self):
        self.counts = {"completed": 0, "failed": 0, "abandoned": 0, "withdrawn": 0}
        self.givers = {}
        self.pay = 0.0
        self.paid = False
        self.n = 0

    def add(self, status, giver, reward):
        key = ENDS.get(status)
        self.counts[key] += 1
        self.n += 1
        if key == "completed" and giver:
            self.givers[giver] = self.givers.get(giver, 0) + 1
        if reward is not None and reward >= 0:   # below 0 is no award, 0 a real figure (ruling F4)
            self.pay += reward
            self.paid = True

    def out(self, at_least):
        if not self.n:
            return None
        top = sorted(self.givers.items(), key=lambda kv: (-kv[1], kv[0].casefold(), kv[0]))[:MAX_GIVERS]
        return dict(self.counts, by_giver=[[g, n] for g, n in top],
                    pay=round(self.pay, 2) if self.paid else None, at_least=bool(at_least))


def _history(ds, now, reached_back, skipped):
    tally = _Tally()
    if isinstance(now, (int, float)):
        since, seen = now - WEEK_S, set()
        for d in ds:
            d_end = parse_time(d["end"])
            for c in d["contracts"]:
                if c["status"] not in ENDS:
                    continue
                t = parse_time(c["ended"])
                t = d_end if t is None else t
                if t is None or not since <= t <= now:
                    continue
                mid = c["mission_id"]
                if mid is not None:
                    if mid in seen:
                        continue                   # one contract in two summaries counts once
                    seen.add(mid)
                tally.add(c["status"], c["giver_name"] or c["giver"], c["reward"])
    skipped = _count(skipped) or 0
    return tally.out(not (reached_back is True and skipped == 0))


def _ships(ds):
    newest = {}
    for d in ds:
        for s in d["ships"]:
            key = ("id", s["vehicle_id"]) if s["vehicle_id"] is not None else ("name", s["name"], s["class"])
            t = parse_time(s["last"]["t"])
            if key not in newest or t > newest[key][0]:
                newest[key] = (t, s)
    rows = sorted(newest.values(), key=lambda ts: -ts[0])[:MAX_SHIPS]
    return [{"ship": s["name"], "class": s["class"], "event": s["last"]["event"],
             "place": s["last"]["place"]["name"], "t": s["last"]["t"],
             "state": SHIP_STATES.get(s["last"]["event"], "seen")} for _, s in rows]


def build(summaries, now, dismissed=(), reached_back=False, skipped=0, digested=False):
    """The `ledger` hint from the summaries the walk read, newest first (any JSON
    values: each goes through `digest`, and one that cannot be read is passed over here; the walk
    counts it in `skipped`). `now`: the service's clock, seconds. `dismissed`: the mission ids the
    user dismissed. `reached_back`: the walk passed a summary that ended more than 7 days before
    now. `skipped`: how many summaries the walk could not read. `history.at_least` is true unless
    the walk reached back and skipped none. Never raises on any JSON value. `digested` true: the
    summaries are `digest`'s own output, taken as they are (only for a list `digest` made)."""
    ds = _digests(summaries, digested)
    out = empty()
    out["carried"] = _carried(ds, now, dismissed)
    out["history"] = _history(ds, now, reached_back, skipped)
    d = _newest_world(ds)
    out["bought"] = dict(d["bought"]) if d is not None and d["bought"] is not None else None
    out["ships"] = _ships(ds)
    out["lots"] = _lots(ds, now)
    return out


def _lots(ds, now):
    """H-L2: the carried lots, from the `hold` blocks of the summaries that reached the world and ended
    within `hold.HOLD_CARRY_S` (7 days) before now, oldest first."""
    if isinstance(now, bool) or not isinstance(now, (int, float)):
        return []
    blocks = []
    for d in reversed(ds):
        end = parse_time(d.get("end"))
        if d.get("world_entries", 0) > 0 and isinstance(d.get("hold"), dict) and end is not None \
                and now - end <= holdlib.HOLD_CARRY_S:
            blocks.append(d["hold"])
    return holdlib.carry(blocks, now)


def _state_contracts(state):
    """The current state's contract records: `State.contracts` (a dict by mission id), or a dict
    or list of them under a mapping's "contracts" key."""
    cs = getattr(state, "contracts", None)
    if cs is None and isinstance(state, dict):
        cs = state.get("contracts")
    if isinstance(cs, dict):
        return [c for c in cs.values() if isinstance(c, dict)]
    if isinstance(cs, list):
        return [c for c in cs if isinstance(c, dict)]
    return []


def carried_now(ledger, state):
    """The ledger's carried rows less those whose mission id the current state holds, active or
    ended: such a contract is held or ended now, never carried. A list, empty when
    there is none. Pure; for stage TR1."""
    carried = ledger.get("carried") if isinstance(ledger, dict) else None
    rows = carried.get("rows") if isinstance(carried, dict) else None
    if not isinstance(rows, list):
        return []
    held = {c.get("mission_id") for c in _state_contracts(state) if isinstance(c.get("mission_id"), str)}
    return [r for r in rows if isinstance(r, dict) and r.get("id") not in held]


def _ended_t(x):
    """A state contract's end: seconds (the state's form) or an ISO text (a snapshot's)."""
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x) if math.isfinite(x) else None
    return parse_time(x)


def history_now(ledger, state, now=None):
    """The ledger's history with the current session's own ended contracts added (a
    contract finished a minute ago is in it), by the same rule: each with an end status counts
    once; with `now` given, only when its end is within 7 days before now (a state contract with no
    end time counts: it ended in this session). `at_least` is the ledger's (true when the ledger has
    no history: nothing says the files reached back). `by_giver` merges the state's givers into the
    ledger's four, so a fifth giver the hint left out can be missed. None when nothing counts.
    Pure; for stage TR1."""
    base = ledger.get("history") if isinstance(ledger, dict) else None
    base = base if isinstance(base, dict) else {}
    tally = _Tally()
    for key in tally.counts:
        n = _count(base.get(key))
        if n:
            tally.counts[key] = n
            tally.n += n
    rows = base.get("by_giver") if isinstance(base.get("by_giver"), list) else []
    for row in rows[:MAX_GIVERS]:
        if isinstance(row, list) and len(row) == 2 and _text(row[0], TEXT["giver"]) and _count(row[1]):
            g = _text(row[0], TEXT["giver"])
            tally.givers[g] = tally.givers.get(g, 0) + row[1]
    pay = _amount(base.get("pay"))
    if pay is not None:
        tally.pay, tally.paid = pay, True
    since = now - WEEK_S if isinstance(now, (int, float)) and not isinstance(now, bool) else None
    for c in _state_contracts(state):
        status = c.get("status")
        if status not in ENDS:
            continue
        t = _ended_t(c.get("ended"))
        if since is not None and t is not None and not since <= t <= now:
            continue
        giver = _text(c.get("giver_name"), TEXT["giver"]) or _text(c.get("giver"), TEXT["giver"])
        tally.add(status, giver, _amount(c.get("reward")))
    at_least = base.get("at_least") if isinstance(base.get("at_least"), bool) else True
    return tally.out(at_least)
