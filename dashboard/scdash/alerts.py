"""Alerts and timers, as pure functions of the state, the plan, the
user block and "now" (seconds since the epoch, passed in: nothing here reads the clock).

Alerts are of three sorts:

- **What is true now** (a missing stick base, downed, dead, a stuck hangar queue, monitored
  space down): shown while it holds and the game runs.
- **What just happened** (a refinery order done, a crime against the user, a failed contract):
  each has a lifetime counted from its *event's* time, so rereading a session after a restart
  raises nothing old.
- **What the game's stream warns of** (stage EA, plan T1049 5.4, R-E21): the stream's model says
  which warnings are lit (`readouts.Warnings`, which holds the limits and the delays), and
  `stream_alerts` gives each its box in STREAM_ALERTS' words: shown while it is lit and the game
  runs, after the log's alerts of its level. None on a stale model, on no model, or with the
  config's `alerts.stream` off (`stream=False`). Its id names no occurrence, so a dismissed one
  would stay hidden for good: `stream_over` names the keys the service forgets once it is over.

Every alert has a `key` (plan DX §5.1, `dismiss.key`): a digest of its `id`, `level`, `kind` and
`title` (and for the preflight alert the missing devices), never of its `text` or `do`, which are
worded with the clock or hold a reading that moves each second. An alert the user dismissed on the
page (its key in `dismissed`) is left out before the sort and the cut to MAX_ALERTS; `alert_keys`
and `dismissed_now` read the same full list (`_all_alerts`), so the dismiss route's "is this a box
now" never disagrees with the board.

Preflight: only a missing stick base or throttle is the red alert. Both present in another
order than usual is a pass with a note on the Preflight view, not an alert (corrected
2026-11-27).

Timers come from the plan and from quick timers the user adds. A "work order completed" notice
clears a refinery timer only when the timer's `ready_at` is at or before the notice's time, give
or take a few minutes, and with two orders at one station it clears the earliest that fits:
an old notice read again after a restart cannot clear a newer timer.
"""
import math

from . import dismiss
from . import readouts as readoutslib
from .config import is_default_joysticks
from .names import norm
from .state import SELF_DESTRUCTED_OTHER, clock_facts, expected_of, match_joysticks
from .words import clock, day_clock, duration, iso, local, money

BAD, WARN, OK = "bad", "warn", "ok"
LEVEL_ORDER = {BAD: 0, WARN: 1, OK: 2}
MAX_ALERTS = 6
MAX_TIMERS = 20
CLEAR_TOLERANCE_S = 5 * 60            # "give or take a few minutes"
QUICK_SHOWN_AFTER_S = 30 * 60         # a quick timer stays this long after it is ready

# What just happened: notable kind -> (level, label, lifetime in seconds, what to do).
EVENT_ALERTS = {
    "quantum_obstructed": (WARN, "Attention", 120, "Travel somewhere else first to find a clear path"),
    "refinery_done": (OK, "Done", 10 * 60, None),
    "blueprint": (OK, "Received", 5 * 60, None),
    "contract_failed": (WARN, "Contract", 5 * 60, None),
    "contract_withdrawn": (WARN, "Contract", 5 * 60, None),
    "reward": (OK, "Paid", 2 * 60, None),
    "crimestat": (WARN, "Law", 10 * 60, "Security will now engage you"),
    "crime": (WARN, "Law", 5 * 60, None),
    "attacked": (BAD, "Attacked", 5 * 60, "A player started a fight: check your surroundings"),
    "fined": (WARN, "Law", 3 * 60, None),
    "impounded": (WARN, "Law", 10 * 60, None),
    "injury": (WARN, "Injury", 5 * 60, "Treat it in a medical bed"),      # severe or critical only
    # Stage FW4, from the game's notices [game text, none seen in a log]:
    # "Leaving Hostile Territory" and "Assigned Loading Area Revoked" raise nothing.
    "cargo_transfer_complete": (OK, "Cargo", 2 * 60, None),
    "cargo_obstruction": (WARN, "Cargo", 2 * 60, None),
    "cargo_repossessed": (WARN, "Cargo", 10 * 60, None),
    "hostile_territory": (WARN, "Attention", 2 * 60, None),
}
LEFT_ALERTS = {"server crash": (BAD, "Server", 5 * 60, "The server crashed: rejoin from the menu"),
               "kicked for inactivity": (WARN, "Server", 5 * 60, None)}
SHIP_LOST_S = 5 * 60


def _ms(t):
    return int(round(t * 1000)) if t is not None else None


def _alert(aid, level, kind, title, text=None, do=None, t=None, until=None, since=None, key=None):
    # `since_ms`: a running duration ("waiting 13 min") is the page's to count from this, never
    # worded here, or the text would freeze between rebuilds (stage 3 review).
    # `key` (plan DX §5.1): made here from the raw values, before the payload's scrub and clip; the
    # preflight alert passes its own, which also holds the missing devices.
    if key is None:
        key = dismiss.key("a", aid, level, kind, title)
    return {"id": aid, "key": key, "level": level, "kind": kind, "title": title, "text": text, "do": do,
            "t": iso(t), "t_ms": _ms(t), "until_ms": _ms(until), "since_ms": _ms(since)}


# ---------------------------------------------------------------------------- the stream's warnings
# Stage EA (plan T1049 5.4, R-E21). The limits are `readouts.LIMITS`' alone, and the model's
# `warnings` is the lit list. A text has this table's words and CIG's own formatted value from the
# model's `cig` (a fuel's percent is made here: `cig` does not carry it), never a text of the game's. A
# value that is missing gives no text, and the title stands alone.

_BODY = next(lim for lim in readoutslib.LIMITS if lim.id == "body_temp")
BODY_TEMP_MIDDLE_C = (_BODY.low[0] + _BODY.high[0]) / 2       # 36.75: under it too cold, else too hot


def _at(model, block, name):
    """The model's `block[name]`, or None for a block that is not an object."""
    b = model.get(block)
    return b.get(name) if isinstance(b, dict) else None


def _real(v):
    """A number a text can be made from: not a flag, a NaN or an infinity."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 1e9


def _cig(name, words="%s"):
    """The text function of one of CIG's formatted values: `words` with it, or None without it."""
    def text(model):
        v = _at(model, "cig", name)
        return words % v if isinstance(v, str) and v else None
    return text


def _fuel(name, words):
    """The text function of a fuel, the ship part's fraction as whole percent: half up, "0%" only for 0
    (as `views._pct` words the band's). None for anything but a number from 0 to 1."""
    def text(model):
        v = _at(model, "ship", name)
        if not _real(v) or not 0.0 <= v <= 1.0:
            return None
        pct = (int(round(v * 10000)) + 50) // 100
        return words % ("%d%%" % (1 if pct == 0 and v > 0 else pct))
    return text


def _body_temp(model):
    """"34.8\u00b0, too cold": CIG's text and the side the reading is on; None when either is missing."""
    t, v = _cig("body_temp")(model), _at(model, "vitals", "body_temp_c")
    if t is None or not _real(v):
        return None
    return "%s, too %s" % (t, "cold" if v < BODY_TEMP_MIDDLE_C else "hot")


# A warning's id -> (kind, title, the text from the model). A title that differs by level is {level: title}.
STREAM_ALERTS = {
    "oxygen": ("Vitals", "Oxygen", _cig("oxygen", "Blood oxygen %s")),
    "health": ("Vitals", "Health", _cig("health", "Health %s")),
    "body_temp": ("Vitals", "Body temperature", _body_temp),
    "hunger": ("Vitals", "Hunger", _cig("hunger", "Hunger %s: eat")),
    "thirst": ("Vitals", "Thirst", _cig("thirst", "Thirst %s: drink")),
    "radiation": ("Vitals", "Radiation", _cig("ambient_radiation", "Radiation %s")),
    "intoxication": ("Vitals", {WARN: "Intoxicated", BAD: "Overdosed"}, lambda model: None),
    "fuel_h2": ("Fuel", "Hydrogen fuel", _fuel("fuel", "Hydrogen %s")),
    "fuel_qt": ("Fuel", "Quantum fuel", _fuel("qt_fuel", "Quantum fuel %s")),
    "missile": ("Missile", "Missile", lambda model: "Incoming missile"),
}


def _stream_alert(wid, level, model=None):
    """The alert of the warning `wid` at `level`, its text from `model`."""
    kind, title, text = STREAM_ALERTS[wid]
    return _alert("w:" + wid, level, kind, title[level] if isinstance(title, dict) else title,
                  text(model) if model is not None else None, None, t=None)


# A warning's id -> its boxes' keys, one a level: what a dismissal of it can have stored.
STREAM_KEYS = {wid: tuple(_stream_alert(wid, level)["key"] for level in (WARN, BAD)) for wid in STREAM_ALERTS}


def stream_alerts(model, health_status):
    """The alerts of the model's lit `warnings`, the missile first, then in their order (`readouts.LIMITS`'), each with the id
    "w:<warning>", no time, and the key `_alert` makes of id, level, kind and title: the level is in it,
    so one dismissed at amber comes back at red, and the reading in the text is not. `health_status`:
    the log's word; downed and dead have an alert of their own, so `health` gives none then. [] for no
    model, a stale one, or `warnings` that is not a list; an entry that is not {"id": one of
    STREAM_ALERTS', "level": "warn" or "bad"} is skipped. Pure; never raises for a model of JSON
    values, whatever is in it."""
    if not isinstance(model, dict) or model.get("stale") is True or not isinstance(model.get("warnings"), list):
        return []
    out = []                      # an incoming missile is first: the page draws three lines (the lead's word, Dec 19)
    for w in sorted(model["warnings"], key=lambda w: not (isinstance(w, dict) and w.get("id") == "missile")):
        wid, level = (w.get("id"), w.get("level")) if isinstance(w, dict) else (None, None)
        if not isinstance(wid, str) or wid not in STREAM_ALERTS or level not in (WARN, BAD):
            continue
        if wid == "health" and health_status in ("downed", "dead"):
            continue
        out.append(_stream_alert(wid, level, model))
    return out


def _is_good(model, limit):
    """True when the reading of `limit` (a row of readouts.LIMITS) is there and past none of its levels.
    `readouts.level` gives None for both a good reading and none, so a number is told from none by the same
    function with a limit every number is under."""
    if readoutslib.level(model, limit) is not None:
        return False
    if limit.kind == "lamp":
        word = model
        for step in limit.of:
            word = word.get(step) if isinstance(word, dict) else None
        return isinstance(word, str)
    return readoutslib.level(model, limit._replace(low=(math.inf, math.inf))) is not None


def stream_over(model, keys):
    """Of the dismissed `keys`, those the service is to forget (the lead's ruling of Dec 19, 2026, an
    amendment to plan T1049 5.4): both levels' of each stream warning that is over, so that its next lighting
    is a box again. Over: the model is there and not stale, the warning is not in its `warnings`, and its
    reading is back on the good side of its limit. A stale model, none, or a reading that was not sent
    forgets nothing, so a gap in the stream brings no box back; nor does a reading that flickers at its
    limit, since the warning stays lit until it has been good for the model's own clearing time. Pure."""
    if not keys or not isinstance(model, dict) or model.get("stale") is True \
            or not isinstance(model.get("warnings"), list):
        return []
    held = frozenset(keys)
    lit = [w.get("id") for w in model["warnings"] if isinstance(w, dict)]
    return [k for lim in readoutslib.LIMITS if lim.id in STREAM_KEYS and lim.id not in lit
            for k in STREAM_KEYS[lim.id] if k in held and _is_good(model, lim)]


def when(t, now, tz=None):
    """'10:24 PM' on the same local day as `now`, else 'Nov 26, 4:21 PM'."""
    if t is None:
        return None
    if local(t, tz).date() == local(now, tz).date():
        return clock(t, tz, seconds=False)
    return day_clock(t, tz)


# T207: the Preflight view's line while the joystick check is off (an empty `joysticks.expected`).
JOY_OFF_WHY = "No joysticks are expected: joysticks.expected is empty in config.json."
# Review T210 N1: the Preflight view's quiet line when the file's joysticks list was refused at the
# start. Names no value from the file; the service's log has the reason.
JOY_REFUSED_LINE = ("Your joysticks list in config.json was refused, so the default list is used. "
                    "The service's log says why.")


def missing_labels(state):
    """The labels of the expected devices no listed joystick stands for (state.py's
    `match_joysticks`), in the list's order."""
    expected = expected_of(state)
    return [w["label"] for w, at in zip(expected, match_joysticks(state.joysticks, expected)) if at is None]


def _missing_of(pf, state):
    """The missing devices' labels: from the match, else (a state that no longer shows them) from
    `missing`'s names."""
    labels = missing_labels(state)
    if not labels:
        names = pf.get("missing") or []
        labels = [w["label"] for w in expected_of(state) if w["name"] in names]
    return labels


def missing_why(state, pf=None):
    """The Preflight view's `why` (and the alert's text) for a list other than the MOZA pair. One
    device missing is named by its label; more are counted, since the view's rows name each one
    and a list of labels outgrew the clamps (review T210 S1). Worded so a plural label reads right."""
    labels = _missing_of(pf or {}, state)
    if len(labels) == 1:
        return "The game did not list %s, so the bindings on that device do nothing." % labels[0]
    return "The game did not list %d of your devices, so the bindings on them do nothing." % len(labels)


def preflight_alert(pf, state=None):
    """The red alert for a missing device: its title and what to do. `state` gives the devices
    checked (T207, `joysticks.expected`): the MOZA pair, or no state, keeps the MOZA words, from
    `missing`; any other list names the one missing device by its label, or counts them (review
    T210 S1: the labels of eight devices did not fit the title or the Do-this box)."""
    expected = expected_of(state) if state is not None else None
    if expected is not None and not is_default_joysticks(expected):
        labels = _missing_of(pf, state)
        if len(labels) == 1:
            return ("%s not detected" % labels[0],
                    "Quit the game. Connect %s, then start the game again" % labels[0])
        return ("%d devices not detected" % len(labels),
                "Quit the game. Connect the devices marked Missing on the Preflight view, then start the game again")
    missing = " ".join(pf.get("missing") or [])
    ab6, mtq = "AB6" in missing, "MTQ" in missing
    if ab6 and mtq:
        return ("Stick base and throttle not detected",
                "Quit the game. Switch on the AB6 base and check the MTQ's cable; when MOZA Cockpit "
                "shows both, start the game again")
    if mtq:
        return ("Throttle not detected",
                "Quit the game. Check the MTQ throttle's cable; when MOZA Cockpit shows it, start the game again")
    return ("Stick base not detected",
            "Quit the game. Switch on the AB6 base, wait until MOZA Cockpit shows it, then start the game again")


def build_alerts(state, now, game_running, tz=None, dismissed=(), readouts=None, stream=True):
    """(alerts, next change in seconds or None). Alerts sorted red, amber, green, newest first.
    An alert whose key is in `dismissed` is left out before the cut to MAX_ALERTS, so up to six
    alerts that were not dismissed are sent (plan DX §5.3). The next change is worked out from every
    alert, dismissed or not. `readouts` (the stream's model or None) and `stream` (the config's
    `alerts.stream`): the stream's warnings, as `_all_alerts` takes them."""
    full, nxt = _all_alerts(state, now, game_running, tz, readouts, stream)
    gone = frozenset(dismissed or ())
    return [a for a in full if a["key"] not in gone][:MAX_ALERTS], nxt


def alert_keys(state, now, game_running, tz=None, readouts=None, stream=True):
    """The keys of every alert that holds now, before the cut and whatever is dismissed: the dismiss
    route's "is this a box now" (plan DX §5.4)."""
    return [a["key"] for a in _all_alerts(state, now, game_running, tz, readouts, stream)[0]]


def dismissed_now(state, now, game_running, tz=None, dismissed=(), readouts=None, stream=True):
    """The dismissed alerts that hold now, as {"kind", "level"} and nothing else, in the built
    order, at most MAX_ALERTS: the board's `alerts_dismissed`, which the session recording's page
    line keeps (plan DX §5.3, §5.4)."""
    gone = frozenset(dismissed or ())
    return [{"kind": a["kind"], "level": a["level"]}
            for a in _all_alerts(state, now, game_running, tz, readouts, stream)[0]
            if a["key"] in gone][:MAX_ALERTS]


def _all_alerts(state, now, game_running, tz=None, readouts=None, stream=True):
    """(every alert that holds now, sorted; the next change in seconds or None): the one list
    `build_alerts`, `alert_keys` and `dismissed_now` read. With `stream` True, `readouts`' lit warnings
    (`stream_alerts`) are in it while the game runs: they have no time, so they sort after the log's
    alerts of their level, and they add nothing to the next change (the model says when they go)."""
    out = []
    nxt = []
    s = state.session
    live = bool(game_running) and s["game"] in ("menu", "in_game")

    # What is true now.
    pf = state.preflight
    if live and pf.get("ok") is False:
        title, do = preflight_alert(pf, state)
        first = next((j for j in state.joysticks if j["index"] == 0), None)
        text = ("Joystick 1 is %s: every stick binding points at it." % first["name"]) if first else None
        if not is_default_joysticks(expected_of(state)):          # T207: another list's own words
            text = missing_why(state, pf)
        # Plan DX §5.1: the title does not name the missing set in every case ("2 devices not
        # detected"), so the key also holds the missing devices: their names, then their labels.
        aid = "preflight:%s" % s["id"]
        names = [x for x in pf.get("missing") or []]
        key = dismiss.key("a", aid, BAD, "Preflight failed", title, *names, *_missing_of(pf, state))
        out.append(_alert(aid, BAD, "Preflight failed", title, text, do, t=s["start"], key=key))
    h = state.health
    if live and h["status"] == "downed":
        out.append(_alert("downed:%s" % h["t"], BAD, "Downed", "You are incapacitated",
                          _downed_text(state, now, tz), "Wait for a medic, or respawn at your regen point", t=h["t"]))
    elif live and h["status"] == "dead":
        out.append(_alert("dead:%s" % h["t"], BAD, "Dead", "You died",
                          "Gear left on the body at %s. A respawn confirms it." % when(h["t"], now, tz),
                          "Respawn at your regeneration point", t=h["t"]))
    q = state.hangar["queue"]
    if live and q is not None:
        facts = clock_facts(state, now)
        if facts["hangar_stuck"]:
            out.append(_alert("hangar:%s" % q["joined"], WARN, "Attention", "Hangar queue stuck",
                              "The estimate was %s." % duration(q["wait_s"]),
                              "Cancel at the hangar terminal and request again", t=q["joined"],
                              since=q["joined"]))
        elif q.get("wait_s"):
            nxt.append(q["joined"] + 2 * q["wait_s"])
    z = state.zone
    if live and z.get("monitored_down") and z.get("t") is not None:
        # Plan DX §5.3: the id names the occurrence, the time of the newest "monitored space down"
        # notice the state noted; every zone event rewrites the zone's `t` (an armistice change
        # while the comm array stays down), which would make it another alert. The zone's `t` stands
        # in when that entry has left `notable`. The alert's own `t` stays the zone's.
        t0 = next((x["t"] for x in reversed(state.notable) if x.get("kind") == "monitored_down"), z["t"])
        out.append(_alert("comms:%s" % t0, WARN, "Law", "Monitored space down",
                          "The game says monitored space is down here.", None, t=z["t"]))

    # What just happened, each for its lifetime from the event's own time.
    seen = {}
    for x in state.notable:
        spec = EVENT_ALERTS.get(x["kind"])
        if spec is None or (x["kind"] == "injury" and not x["text"].startswith(("Severe", "Critical"))):
            continue
        level, kind, life, do = spec
        until = x["t"] + life
        if now >= until:
            continue
        aid = "%s:%d" % (x["kind"], _ms(x["t"]))
        seen[aid] = seen.get(aid, 0) + 1
        if seen[aid] > 1:
            aid += ".%d" % seen[aid]
        title = x["text"]
        text = None
        if x["kind"] == "refinery_done":
            r = next((r for r in state.refinery if r["t"] == x["t"]), None)
            if r is not None:
                title = "Work order complete" if r["count"] == 1 else "%d work orders complete" % r["count"]
                text = "At %s" % r["station"]
        out.append(_alert(aid, level, kind, title, text, do, t=x["t"], until=until))
        nxt.append(until)
    for x in state.left_server:
        spec = LEFT_ALERTS.get(x["what"])
        if spec is None or now >= x["t"] + spec[2]:
            continue
        level, kind, life, do = spec
        title = "The server crashed" if x["what"] == "server crash" else "Kicked for inactivity"
        out.append(_alert("left:%d" % _ms(x["t"]), level, kind, title, None, do, t=x["t"], until=x["t"] + life))
        nxt.append(x["t"] + life)
    for x in state.ships_lost:
        until = x["t"] + SHIP_LOST_S
        if now >= until or x.get("reason") == "GameRules":
            continue
        v = state.vehicles.get(x["vehicle_id"]) or {}
        name = v.get("name") or state._class_word(x["class"])
        how = SELF_DESTRUCTED_OTHER if x.get("credited_other") else \
            "self-destructed" if x.get("reason") == "SelfDestruct" else "destroyed"
        out.append(_alert("lost:%s:%d" % (x["vehicle_id"], _ms(x["t"])), WARN, "Ship lost",
                          "Your %s was %s" % (name, how), None, None, t=x["t"], until=until))
        nxt.append(until)
    if live and stream is True:                       # stage EA: what the game's stream warns of
        out.extend(stream_alerts(readouts, h["status"]))

    out.sort(key=lambda a: (LEVEL_ORDER[a["level"]], -(a["t_ms"] or 0)))
    nxt = [t for t in nxt if t > now]
    return out, (min(nxt) if nxt else None)


def _downed_text(state, now, tz):
    where = None
    loc = state.location
    if loc and loc["left"] is None:
        where = state.place_word(loc["code"])          # a parked ship's marker by its ship (T215, review T224)
    elif state.body:
        where = state.names.name(state.body["name"])
    t = state.health["t"]
    text = "%s at %s" % (("Near %s" % where) if where else "Downed", when(t, now, tz))
    lost = next((x for x in reversed(state.ships_lost) if t is not None and 0 <= t - x["t"] <= 120), None)
    if lost:
        v = state.vehicles.get(lost["vehicle_id"]) or {}
        text += ", after the %s was destroyed" % (v.get("name") or state._class_word(lost["class"]))
    return text + "."


# ---------------------------------------------------------------------------- timers

def _same_station(state, location, station):
    """Does a timer's location (a code, 'MIC-L2', or a full name) name the station a notice names?"""
    if not location or not station:
        return False
    n = state.names
    a, b = n.find_place(location), n.find_place(station)
    if a and b:
        return a == b
    # No prefix matching: a timer at "M" was cleared by a MIC-L2 notice that way (stage 3
    # review). Unknown to the names table, the two must read the same.
    x, y = norm(location), norm(station)
    return bool(x) and x == y


def build_timers(state, plan, user, now, tz=None):
    """(timers, next change in seconds or None). Running first (soonest first), then ready, then
    done (cleared by a completion notice)."""
    items = []
    for t in (plan or {}).get("timers") or []:
        items.append({"id": "plan:" + t["id"], "source": "plan", "kind": t["kind"], "label": t["label"],
                      "location": t["location"], "ready_t": t["ready_t"], "started_t": t["started_t"],
                      "cleared_t": None})
    for t in (user or {}).get("timers") or []:
        if now - t["ready_t"] > QUICK_SHOWN_AFTER_S:
            continue
        items.append({"id": "quick:" + t["id"], "source": "quick", "kind": "quick", "label": t["label"],
                      "location": None, "ready_t": t["ready_t"], "started_t": t.get("added_t"),
                      "cleared_t": None})
    # Each notice clears at most its count of refinery timers at its station, each one
    # whose ready time is at or before the notice (with a few minutes' tolerance), earliest first.
    refinery = sorted((x for x in items if x["kind"] == "refinery"), key=lambda x: x["ready_t"])
    for n in sorted(state.refinery, key=lambda r: r["t"]):
        for _ in range(max(1, n["count"])):
            fit = [x for x in refinery if x["cleared_t"] is None and x["ready_t"] <= n["t"] + CLEAR_TOLERANCE_S
                   and _same_station(state, x["location"], n["station"])]
            if not fit:
                break
            fit[0]["cleared_t"] = n["t"]
    out, nxt = [], []
    names = state.names
    for x in items:
        place = names.find_place(x["location"]) if x["location"] else None
        where = names.place_name(place) if place else x["location"]
        if x["cleared_t"] is not None:
            st, text = "done", "Work order complete at %s" % when(x["cleared_t"], now, tz)
        elif now >= x["ready_t"]:
            st, text = "ready", "Ready since %s" % when(x["ready_t"], now, tz)
        else:
            st, text = "running", "Ready %s" % when(x["ready_t"], now, tz)
            nxt.append(x["ready_t"])
        if x["source"] == "quick":
            nxt.append(x["ready_t"] + QUICK_SHOWN_AFTER_S)
        out.append({"id": x["id"], "source": x["source"], "kind": x["kind"], "label": x["label"],
                    "where": where, "where_short": names.place_short(place) if place else x["location"],
                    "state": st, "text": text, "ready_at": iso(x["ready_t"]), "ready_ms": _ms(x["ready_t"]),
                    "ready_text": when(x["ready_t"], now, tz),
                    "started_ms": _ms(x["started_t"]) if x["started_t"] and x["started_t"] < x["ready_t"] else None,
                    "cleared_at": iso(x["cleared_t"])})
    rank = {"running": 0, "ready": 1, "done": 2}
    out.sort(key=lambda x: (rank[x["state"]], x["ready_ms"]))
    # The user's quick timers always have room (at most plan.MAX_QUICK); the plan's fill the
    # rest (twenty plan timers used to cut every quick one out: stage 3 review).
    quick = [x for x in out if x["source"] == "quick"]
    planned = [x for x in out if x["source"] != "quick"][:max(0, MAX_TIMERS - len(quick))]
    keep = {id(x) for x in quick + planned}
    out = [x for x in out if id(x) in keep]
    nxt = [t for t in nxt if t > now]
    return out, (min(nxt) if nxt else None)


def earned(state):
    """aUEC the log shows coming in this session: sales and contract pay that are logged."""
    total = 0.0
    for r in state.trade:
        if r["kind"] in ("sell", "commodity_sell") and r["price"] is not None and r["result"] in (None, "Success"):
            total += r["price"]
    total += sum(x["amount"] for x in state.rewards)
    return total


def money_text(x):
    return money(x) if x is not None else None
