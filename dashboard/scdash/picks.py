"""The user's picks: the ores and the place said with the mouse (PLAN T277 §4.2 to §4.5, stage P1).

Kept in the `user` block of data/state.json beside the quick timers and the view picked by hand:

    "picks": {"ores": [{"ore": "Laranite", "min_quality": 600}, {"ore": "Titanium", "min_quality": null}],
              "ores_at": "2026-11-30T16:05:00.000Z", "over": null,
              "place": {"spot": "lyria", "at": "2026-11-30T16:04:40.000Z",
                        "at_event": "2026-11-30T16:04:31.512Z", "anchor": "-"}}

The pure parts: reading the block with bounds (`clean`, for plan.clean_user and the service's
user_block_from_file: shape and bounds only, no table), the plan key (`plan_key`), what a place
pick records (`place_record`) and when it goes (`place_dropped`), the checks of a request's ore
list (`ores_from_request`), and the payload's `picks` block (`block`, for board.build). Whether a
name is an ore or a spot is judged only in `block` and the routes, and only by an ore table that
was read: a missing table judges nothing, nor does one whose `spots` (for a spot, and for an ore's
spawn record) or `ores` is not an object (`RefData.ore_table_has`, PLAN round 4); nothing here
deletes the ore list but the user. The place pick goes on a docked arrival (`state.stay
["docked_t"]`), which is a landing made in play (PLAN §4.9, round 4), never a log-in, a return
from the menu or a respawn. dashboard/STATE.md, "`picks`", describes the payload block and the
routes. The pick groups beside these keys (contract families, goods, blueprints) and the pin are
scdash/pickgroups.py's (stage FW1): `clean`, `block` and `empty_block`
call it, and nothing else here knows them.
"""
import re

from . import config
from .names import norm
from .plan import current_objective, current_run
from .server import json_depth_over, json_text
from .words import clean_text, iso, number, parse_time

MAX_PICK_ORES = 6                                  # ores in the list (PLAN §4.2)
QUALITY_STEPS = (600, 700, 800, 900, 950)          # the page's choices besides Any [user, 2026-12-04]
QUALITY_RANGE = (1, 1000)                          # a stored lowest quality, a whole number
MAX_NAME = 40                                      # an ore's or a spot's name, stored or in an error
MAX_ANCHOR = 200                                   # a place key (a code the names table lacks is its own key)
NO_PLACE = "-"                                     # the anchor when the log named no location
OVER_RE = re.compile(r"(?:run|objective):[A-Za-z0-9_.:-]{1,40}")    # a plan key (plan.ID_RE ids)
# What this build reads; any other key is carried. P1's four, then the pick groups and the pin,
# read through scdash/pickgroups.py (stage FW1; its KEYS, in order).
KNOWN_KEYS = ("ores", "ores_at", "over", "place", "contracts", "goods", "crafts", "pin")


def empty():
    """The stored block with nothing picked."""
    return {"ores": [], "ores_at": None, "over": None, "place": None}


def quality_value(x):
    """A lowest quality as stored: (True, None) for none, (True, n) for a whole number from 1 to
    1000 (600.0 counts, `true` does not), (False, None) otherwise."""
    if x is None:
        return True, None
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False, None
    if isinstance(x, float) and not x.is_integer():
        return False, None
    lo, hi = QUALITY_RANGE
    return (True, int(x)) if lo <= x <= hi else (False, None)


def _name(x, n=MAX_NAME):
    """A stored name: a text of 1 to `n` characters with no control or bidi character, else None."""
    if not isinstance(x, str) or not x.strip() or len(x) > n or clean_text(x) != x:
        return None
    return x


def valid_name(x):
    """Can a request's name be looked up: a text of 1 to 40 characters with no control or bidi
    character? (`norm()` would match "Go‮ld" to Gold; such a name is refused instead.)"""
    return _name(x) is not None


def _time(x, left, what):
    if x is None:
        return None
    t = parse_time(x)
    if t is None:
        left.append("%s that cannot be read" % what)
    return iso(t) if t is not None else None


def clean(raw):
    """The `picks` block as stored, from any JSON value, and a list of what was left out (for the
    service's one log line). Shape and bounds only: a wrong type, a seventh ore, an ore named twice
    (as `norm()` compares names), a quality out of range, a name over 40 characters are left out.
    The pick groups and the pin (stage FW1) are read by `pickgroups.clean_group` and
    `pickgroups.clean_pin`, by the same kind of bounds, and kept only when the file held them.

    A key this build does not know (a pick group a later build stores here) is carried through
    unchanged, after the four it knows, by the service's own rule for the user block's other keys
    (service.user_block_from_file): its name a text of at most 64 characters, its value an object
    nested at most MAX_USER_EXTRA_DEPTH deep, and all such keys together at most
    MAX_USER_EXTRA_KEYS keys and MAX_USER_EXTRA_BYTES of JSON, taken in the file's order; one that
    fails is left out and listed. So going back a version loses nothing (PLAN T277 §4.2;
    ruled in plan review T301). Nothing here or in `block` puts a
    carried key in the payload. Never raises."""
    out, left = empty(), []
    if raw is None:
        return out, left
    if not isinstance(raw, dict):
        left.append("picks that are not an object")
        return out, left
    ores = raw.get("ores")
    if ores is not None and not isinstance(ores, list):
        left.append("a picked ore list that is not a list")
    seen = set()
    for x in ores[:10 * MAX_PICK_ORES] if isinstance(ores, list) else []:
        name = _name(x.get("ore")) if isinstance(x, dict) else None
        ok, q = quality_value(x.get("min_quality")) if isinstance(x, dict) else (False, None)
        if name is None:
            left.append("a picked ore with no usable name")
        elif not ok:
            left.append("a picked ore's lowest quality out of range")
        elif norm(name) in seen:
            left.append("an ore picked twice")
        elif len(out["ores"]) >= MAX_PICK_ORES:
            left.append("a picked ore past the %d" % MAX_PICK_ORES)
        else:
            seen.add(norm(name))
            out["ores"].append({"ore": name, "min_quality": q})
    if isinstance(ores, list) and len(ores) > 10 * MAX_PICK_ORES:
        left.append("%d picked ores past the first %d" % (len(ores) - 10 * MAX_PICK_ORES, 10 * MAX_PICK_ORES))
    out["ores_at"] = _time(raw.get("ores_at"), left, "a pick time")
    over = raw.get("over")
    if over is not None:
        if isinstance(over, str) and OVER_RE.fullmatch(over):
            out["over"] = over
        else:
            left.append("a plan key that is not one")
    p = raw.get("place")
    if p is not None:
        spot = _name(p.get("spot")) if isinstance(p, dict) else None
        anchor = _name(p.get("anchor"), MAX_ANCHOR) if isinstance(p, dict) else None
        if spot is None or anchor is None:
            left.append("a place pick with no usable spot or anchor")
        else:
            out["place"] = {"spot": spot, "at": _time(p.get("at"), left, "a place pick time"),
                            "at_event": _time(p.get("at_event"), left, "a place pick's event time"),
                            "anchor": anchor}
            town = p.get("town")                # T1081: only on a ground spot's pick; unusable: the spot stands alone
            if town is not None:
                if _name(town, MAX_ANCHOR):
                    out["place"]["town"] = town
                else:
                    left.append("a place pick's town that is no name")
    # Stage FW1: the pick groups and the pin (the KNOWN_KEYS that are pickgroups.KEYS), each kept
    # only when the file held it as an object (absent otherwise: a block without them reads as
    # nothing picked; `pin` is never null). With KNOWN_KEYS cut back to P1's four this is P1's
    # function exactly, which is how tests/test_pickgroups.py keeps P1's carry rule in view.
    from . import pickgroups                       # here: pickgroups reads this module at its import
    for k in KNOWN_KEYS:
        if k in pickgroups.KEYS and k in raw:
            v, why = pickgroups.clean_pin(raw[k]) if k == "pin" else pickgroups.clean_group(k, raw[k])
            left.extend(why)
            if v is not None:
                out[k] = v
    _carry(raw, out, left)
    return out, left


def _carry(raw, out, left):
    """The keys of `raw` that `clean` does not know, into `out` (see `clean`)."""
    size = extra = 0
    for k, v in raw.items():
        if k in KNOWN_KEYS:
            continue
        why = None
        if not isinstance(k, str) or len(k) > 64:
            why = "a key name over 64 characters"
        elif not isinstance(v, dict):
            why = "not an object"
        elif extra >= config.MAX_USER_EXTRA_KEYS:
            why = "more than %d keys" % config.MAX_USER_EXTRA_KEYS
        elif json_depth_over(v, config.MAX_USER_EXTRA_DEPTH):
            why = "nested deeper than %d" % config.MAX_USER_EXTRA_DEPTH
        else:
            n = len(json_text(v))
            if size + n > config.MAX_USER_EXTRA_BYTES:
                why = "over %d KB together" % (config.MAX_USER_EXTRA_BYTES // 1024)
            else:
                size += n
        if why:
            left.append("a picks key %r left out (%s)" % (str(k)[:40], why))
            continue
        extra += 1
        out[k] = v


def plan_key(plan):
    """What the picks are shown over (PLAN §4.2): "run:<id>" when a run is current and gives
    targets, else "objective:<id>" when the current objective's materials give them (the two
    sources of views._targets), else None."""
    run = current_run(plan)
    if run and run.get("targets"):
        return "run:%s" % run["id"]
    obj = current_objective(plan)
    if obj and obj.get("materials"):
        return "objective:%s" % obj["id"]
    return None


def anchor_of(state):
    """The place key of the log's location, whether it was left or not, else NO_PLACE."""
    loc = state.location
    if not loc:
        return NO_PLACE
    return (state.names.place(loc["code"]) or NO_PLACE)[:MAX_ANCHOR]


def place_record(state, spot, now, town=None):
    """What a place pick stores: the spot (the table's own key), the service's clock (`at`, for
    the words), the log's last event time (`at_event`, what the drop rule compares; None before
    any event, which counts as earlier than every event) and the anchor. `town`: the place key of a town of a
    ground spot (Nyx I), picked with it (T1081); left out with none."""
    out = {"spot": spot, "at": iso(now), "at_event": iso(state.session["last_t"]), "anchor": anchor_of(state)}
    return dict(out, town=town) if town else out


def place_dropped(state, place, ref):
    """Does the place pick go (PLAN §4.2, "When the place pick goes")? True when the ore table was
    read and has no such spot; or the log's location (left or not) has a place key and it is not
    the anchor (a place named after none, or another place; a log with no location, as a new
    session after a bed log-in, keeps it); or the stay's docked arrival (`state.stay["docked_t"]`)
    or the quantum target selected last is later than the pick's `at_event`.

    The arrival is a landing made in play (§4.9, round 4): a log-in at a station, a return from
    the menu and a respawn are not arrivals, so they keep the pick at the anchor's own place (a
    respawn elsewhere drops it by the anchor). A jump through a jump point is no condition (§4.2:
    reaching one takes a quantum target). With no ore table, or one whose `spots` is not an object
    (`RefData.ore_table_has`), it judges nothing (False)."""
    if not place or not ref.ore_table_has("spots"):
        return False
    if ref.spot_info(place["spot"]) is None:
        return True
    if state.location is not None and anchor_of(state) != place["anchor"]:
        return True
    at_e = parse_time(place.get("at_event"))

    def later(t):
        return t is not None and (at_e is None or t > at_e)
    q = state.quantum
    if q and later(q.get("selected")):
        return True
    stay = getattr(state, "stay", None)
    return bool(stay) and later(stay.get("docked_t"))


def error_name(x):
    """A name as an error repeats it: cut to 40 characters, control and bidi characters out."""
    return clean_text(x if isinstance(x, str) else repr(x))[:MAX_NAME]


def ores_from_request(entries, ref):
    """The stored ore list for `POST /api/picks/ores`' `ores`, or ValueError with the 400's reason.
    Each name is stored as the table's own key. `ref.ore_table_has("ores", "spots")` is checked by
    the caller (409)."""
    if not isinstance(entries, list) or len(entries) > MAX_PICK_ORES:
        raise ValueError("ores must be a list of at most %d" % MAX_PICK_ORES)
    out, seen = [], set()
    for x in entries:
        if not isinstance(x, dict) or "ore" not in x or set(x) - {"ore", "min_quality"}:
            raise ValueError("each entry of ores must be {\"ore\": <name>, \"min_quality\": <1 to 1000 or null>}")
        name = x["ore"]
        j = ref.ore_pick(name) if _name(name) is not None else None    # no control or bidi character
        if not j or j["ore"] is None:
            raise ValueError("no such ore: %s" % error_name(name))
        if not j["pickable"]:
            raise ValueError("%s has no spawn record in this build" % j["ore"])
        if j["ore"] in seen:
            raise ValueError("an ore is listed twice: %s" % j["ore"])
        ok, q = quality_value(x.get("min_quality"))
        if not ok:
            raise ValueError("min_quality must be a whole number from 1 to 1000 or null")
        seen.add(j["ore"])
        out.append({"ore": j["ore"], "min_quality": q})
    return out


def empty_block():
    """The payload's `picks` block with nothing in it (never null: a failed build gets this),
    with the pick groups' empty forms (stage FW1, `pickgroups.empty_block`)."""
    from . import pickgroups
    return dict({"ores": [], "ores_text": None, "showing": None, "plan_targets": [], "can_switch": False,
                 "place": None, "place_dropped": False, "last_seen": None, "left_out": 0,
                 "catalog_rev": None, "max_ores": MAX_PICK_ORES, "quality_steps": list(QUALITY_STEPS)},
                **pickgroups.empty_block())


def _hint_place(x):
    if not isinstance(x, dict):
        return None
    out = {k: x.get(k) for k in ("spot", "name", "text")}
    return out if all(isinstance(v, str) and v for v in out.values()) else None


def block(ctx, picks, hints=None):
    """The payload's `picks` block (PLAN §4.5) for the views' context `ctx` (the state, the plan,
    the reference tables, `now`) and the stored block as `clean` read it. `hints`: what the service
    works out beside the build, {"last_seen", "catalog_rev"} (stages PR and P2 fill them), and for
    `pickgroups.block` {"caught_up", "catalog_revs", "carried_ids", "carried_for"} (stage FW1).
    Pure: it reads no clock and no file but the reference tables."""
    from . import views                            # here: views imports plan, which reads this module
    ref = ctx.ref
    hints = hints if isinstance(hints, dict) else {}
    picks = picks if isinstance(picks, dict) else empty()
    out = empty_block()
    stand = None
    # Only a table that was read judges a name: an ore by its `ores` and its spawn record (read
    # from the `spots`), a spot by the `spots` (`RefData.ore_table_has`, round 4).
    floors = []
    if ref.ore_table_has("ores", "spots"):
        for x in picks.get("ores") or []:
            j = ref.ore_pick(x["ore"])
            if not j or j["ore"] is None or not j["pickable"]:
                out["left_out"] += 1
                continue
            q = x.get("min_quality")
            out["ores"].append({"ore": j["ore"], "min_quality": number(q) if q is not None else None})
            floors.append(q)
    pl = picks.get("place")
    if pl and ref.ore_table_has("spots"):
        out["place_dropped"] = place_dropped(ctx.state, pl, ref)
        stand = None if out["place_dropped"] else pl["spot"]
    if out["ores"] and picks.get("ores_at"):
        out["ores_text"] = "Picked %s" % ctx.when(parse_time(picks["ores_at"]))
    place = views.effective_place(ctx, pick=stand)
    if place:
        at = parse_time((picks.get("place") or {}).get("at")) if place["from"] == "pick" else None
        place["text"] = "Picked %s" % ctx.when(at) if at is not None else None
        if place["from"] == "pick" and pl.get("town"):       # T1081: the town picked with a ground spot, by its names
            body = (ref.spot_info(place["spot"]) or {}).get("name")
            town = ctx.names.town(ctx.names.town_code(pl["town"], body))
            if town and ref.spot_ground(place["spot"]):
                place["town"] = town
    out["place"] = place
    # T534: each picked ore's best spots for the picker's row: at the pick's own floor (800 for Any),
    # the place's system first. Made in a guard of its own: a fault costs that ore's list (null).
    from . import bestspots, modules
    for o, q in zip(out["ores"], floors):
        try:
            o["best_spots"] = bestspots.block(ref, o["ore"], q, (place or {}).get("system"))
        except Exception:                          # noqa: BLE001 - a fault costs the list, not the block
            o["best_spots"] = None
        o["modules"] = views._guard(lambda: modules.block(ref, o["ore"]))     # T544: the ore's mining modules
    key = plan_key(ctx.plan)
    if key is not None:
        out["plan_targets"] = [t["ore"] for t in views._targets(ctx) if isinstance(t.get("ore"), str)]
    out["can_switch"] = bool(out["ores"]) and bool(out["plan_targets"])
    if out["ores"] and (key is None or key == picks.get("over")):
        out["showing"] = "picks"
    elif key is not None:
        out["showing"] = "plan"
    elif place and ref.spot_ores(place["spot"], n=1):
        out["showing"] = "place"
    out["last_seen"] = _hint_place(hints.get("last_seen")) if place is None else None
    rev = hints.get("catalog_rev")
    out["catalog_rev"] = rev if isinstance(rev, str) and 0 < len(rev) <= 64 else None
    from . import pickgroups                       # stage FW1: the pick groups, the pin, catalog_revs
    out.update(pickgroups.block(ctx, picks, hints))
    return out
