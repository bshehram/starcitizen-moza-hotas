"""The pick groups beside P1's picks: contract families, goods, blueprints, and the pin
(stage FW1).

Kept in the user block's `picks` object of data/state.json beside P1's four keys (scdash/picks.py),
each stored as an object, all times ISO 8601 UTC:

    "contracts": {"items": [{"key": "<family key>", "up_to": "Hard"}], "at": "<ISO or null>"},
    "goods":     {"items": [{"key": "Titanium"}], "at": "<ISO or null>", "over": null},
    "crafts":    {"items": [{"key": "<blueprint key>"}], "at": "<ISO or null>"},
    "pin":       {"mission": "<mission id>", "at": "<ISO or null>", "at_event": "<ISO or null>"}

A group the user never set is absent, and so is `pin` with nothing pinned (never null): a build
that does not know these keys carries objects only (P1's `picks._carry`).

The pure parts: reading a group or the pin with bounds (`clean_group`, `clean_pin`, called by
`picks.clean`: shape and bounds only, no table), what a route stores (`set_group`, `pin_record`),
the checks of a request's list (`items_from_request`), judging stored keys by a table that was read
(`judge`), and the payload's keys (`block`, called by `picks.block`). Each key is stored and shown
in the table's own spelling, never the request's.

The table each group is judged by is asked through `getattr`: a lookup `RefData` lacks counts as a
table that is missing, exactly as a file that is not there (the brief and contract-family lookups
come with stage FW3, the blueprint ones with AC1; until then those two groups judge nothing). A
missing table judges nothing: the stored group is kept, not rewritten and not shown, and its route
answers 409. dashboard/STATE.md, "`picks`", describes the payload keys and the routes.
"""
from . import ledger as ledgerlib
from .names import norm
from .picks import OVER_RE, error_name
from .plan import current_run
from .taken import taken_cell
from .words import clean_text, iso, parse_time

TIERS = ("Intro", "VeryEasy", "Easy", "Medium", "Hard", "VeryHard", "Super")   # in order
TIER_WORDS = {"Intro": "Intro", "VeryEasy": "Very easy", "Easy": "Easy", "Medium": "Medium",
              "Hard": "Hard", "VeryHard": "Very hard", "Super": "Super"}
MAX_KEY = 120                      # a stored key or mission id
MAX_REV = 64                       # a catalog's rev in the payload

# The groups' table as data. `has` and `look` name the RefData methods the group is judged by (a method
# RefData lacks: the table is missing); `table` and `thing` are the words of the route's 409 and 400.
GROUPS = {
    "contracts": {"most": 6, "over": False, "up_to": True, "has": "has_briefs", "look": "family",
                  "table": "brief", "thing": "contract family"},
    "goods": {"most": 6, "over": True, "up_to": False, "has": "prices_available", "look": "commodity_name",
              "table": "price", "thing": "commodity"},
    "crafts": {"most": 4, "over": False, "up_to": False, "has": "has_blueprints", "look": "blueprint",
               "table": "blueprint", "thing": "blueprint"},
}
GROUP_NAMES = tuple(GROUPS)
KEYS = GROUP_NAMES + ("pin",)      # what picks.clean reads through this module (picks.KNOWN_KEYS)
REVS = ("contracts", "goods", "blueprints", "shops")


class TableMissing(ValueError):
    """The group's table was not read: the route's 409."""


def valid_key(x, n=MAX_KEY):
    """A stored key: a text of 1 to `n` characters with no control or bidi character, else None."""
    if not isinstance(x, str) or not x.strip() or len(x) > n or clean_text(x) != x:
        return None
    return x


def _time(x, left, what):
    if x is None:
        return None
    t = parse_time(x)
    if t is None:
        left.append("%s that cannot be read" % what)
    return iso(t) if t is not None else None


def clean_group(name, raw):
    """One group as stored, from any JSON value, and a list of what was left out: a wrong
    type, an item past the most, a key named twice (as `names.norm()` compares), a key over 120
    characters or with a control or bidi character, an `up_to` that is not one of TIERS (or on a
    group that takes none: the item stays, its `up_to` goes), a time that is not one, a goods
    `over` that is not a plan key. (None, [why]) when `raw` is not an object. Never raises."""
    left = []
    g = GROUPS.get(name) if isinstance(name, str) else None
    if g is None:
        return None, ["a pick group this build does not know"]
    if not isinstance(raw, dict):
        return None, ["a picked %s group that is not an object" % name]
    items = raw.get("items")
    if items is not None and not isinstance(items, list):
        left.append("a picked %s list that is not a list" % name)
    look = items[:10 * g["most"]] if isinstance(items, list) else []
    out, seen = [], set()
    for x in look:
        key = valid_key(x.get("key")) if isinstance(x, dict) else None
        if key is None:
            left.append("a picked %s with no usable key" % g["thing"])
        elif norm(key) in seen:
            left.append("a %s picked twice" % g["thing"])
        elif len(out) >= g["most"]:
            left.append("a picked %s past the %d" % (g["thing"], g["most"]))
        else:
            seen.add(norm(key))
            item = {"key": key}
            up = x.get("up_to")
            if up is not None:
                if g["up_to"] and isinstance(up, str) and up in TIERS:
                    item["up_to"] = up
                else:
                    left.append("a picked %s's hardest tier that is not one" % g["thing"])
            out.append(item)
    if isinstance(items, list) and len(items) > len(look):
        left.append("%d picked %s past the first %d" % (len(items) - len(look), name, len(look)))
    stored = {"items": out, "at": _time(raw.get("at"), left, "a %s pick time" % name)}
    if g["over"]:
        over = raw.get("over")
        if over is not None and not (isinstance(over, str) and OVER_RE.fullmatch(over)):
            left.append("a %s plan key that is not one" % name)
            over = None
        stored["over"] = over
    return stored, left


def clean_pin(raw):
    """The pin as stored, from any JSON value, and a list of what was left out: (None, [why])
    when it is not an object or names no usable mission id (then the key stays absent, never
    null); a time that cannot be read is stored as null and listed. Never raises."""
    if not isinstance(raw, dict):
        return None, ["a pin that is not an object"]
    mission = valid_key(raw.get("mission"))
    if mission is None:
        return None, ["a pin with no usable mission id"]
    left = []
    return {"mission": mission, "at": _time(raw.get("at"), left, "a pin time"),
            "at_event": _time(raw.get("at_event"), left, "a pin's event time")}, left


def set_group(name, items, now, over=None):
    """The stored value a route writes: `items` (already in the table's spelling), `at` from the
    service's clock, and for goods `over` (the current plan key, `plan_key`)."""
    out = {"items": items, "at": iso(now)}
    if GROUPS[name]["over"]:
        out["over"] = over
    return out


def pin_record(state, mission, now):
    """What a pin stores: the mission id, the service's clock (`at`, for the words) and the log's
    last event time (`at_event`; None before any event)."""
    return {"mission": mission, "at": iso(now), "at_event": iso(state.session["last_t"])}


def plan_key(plan):
    """What picked goods are shown over (`over`): "run:<id>" when the current run has a
    `trade` block naming a commodity, else None."""
    trade = plan_trade(plan)
    return "run:%s" % trade[0]["id"] if trade else None


def plan_trade(plan):
    """(the current run, its trade block's commodity) when that run's `trade` names one, else None."""
    run = current_run(plan)
    trade = run.get("trade") if isinstance(run, dict) else None
    com = trade.get("commodity") if isinstance(trade, dict) else None
    return (run, com) if isinstance(com, str) and com.strip() else None


def _lookup(name, ref):
    """The group's lookup when its table was read, else None (a method `ref` lacks: missing)."""
    g = GROUPS[name]
    has, look = getattr(ref, g["has"], None), getattr(ref, g["look"], None)
    if not callable(has) or not callable(look) or not has():
        return None
    return look


def _found(name, key, ref, look):
    """(the table's key, its record) for a stored or asked key, or None when the table lacks it."""
    if valid_key(key) is None:
        return None
    rec = look(key)
    if name == "goods":
        # The table's name: what commodity_name gives back for itself (an alias whose name the
        # table lacks is no name of the table).
        if not isinstance(rec, str) or valid_key(rec) is None or look(rec) != rec:
            return None
        return rec, rec
    if not isinstance(rec, dict) or valid_key(rec.get("key")) is None:
        return None
    return rec["key"], rec


def judge(name, items, ref):
    """(table_read, kept, left_out) for a stored list: `kept` holds (item in the table's spelling,
    the table's record) for each key the table has, in order; `left_out` counts the keys it lacks
    and a second key that is the same table key. With the table missing: (False, [], 0)."""
    look = _lookup(name, ref)
    if look is None:
        return False, [], 0
    kept, seen, left = [], set(), 0
    for x in items or []:
        f = _found(name, x.get("key") if isinstance(x, dict) else None, ref, look)
        if f is None or f[0] in seen:
            left += 1
            continue
        seen.add(f[0])
        item = {"key": f[0]}
        if isinstance(x.get("up_to"), str):
            item["up_to"] = x["up_to"]
        kept.append((item, f[1]))
    return True, kept, left


def items_shape(name, items):
    """The 400s a route can give before it looks at a table (in its order): ValueError with
    the reason, else None."""
    g = GROUPS[name]
    if not isinstance(items, list) or len(items) > g["most"]:
        raise ValueError("items must be a list of at most %d" % g["most"])
    allowed = {"key", "up_to"} if g["up_to"] else {"key"}
    for x in items:
        if not isinstance(x, dict) or "key" not in x or set(x) - allowed:
            raise ValueError("each entry of items must be {\"key\": <key>}" +
                             (" or {\"key\": <key>, \"up_to\": <tier>}" if g["up_to"] else ""))


def items_from_request(name, items, ref):
    """The stored list for `POST /api/picks/group`, in the order of the route's refusals after the
    body's shape (`items_shape`): TableMissing (409), `<key> is listed twice`, `no such <thing>:
    <key>`, `no such tier for <key>: <word>` (ValueError). Each key is stored as the table's own;
    a key that differs from it only by case reads back in the table's spelling."""
    items_shape(name, items)
    g = GROUPS[name]
    look = _lookup(name, ref)
    if look is None:
        raise TableMissing("the %s table is missing: nothing to pick from" % g["table"])
    seen = set()
    for x in items:
        k = x["key"]
        if isinstance(k, str):
            if norm(k) in seen:
                raise ValueError("%s is listed twice" % error_name(k))
            seen.add(norm(k))
    out, keys = [], set()
    for x in items:
        f = _found(name, x["key"], ref, look)
        if f is None:
            raise ValueError("no such %s: %s" % (g["thing"], error_name(x["key"])))
        if f[0] in keys:
            raise ValueError("%s is listed twice" % error_name(f[0]))
        keys.add(f[0])
        item = {"key": f[0]}
        up = x.get("up_to")
        if up is not None:
            tiers = f[1].get("tiers") if isinstance(f[1], dict) else None
            if not (isinstance(up, str) and up in TIERS and isinstance(tiers, dict) and up in tiers):
                raise ValueError("no such tier for %s: %s" % (error_name(f[0]), error_name(up)))
            item["up_to"] = up
        out.append(item)
    return out


def _text(x):
    return x if isinstance(x, str) and x else None


def empty_group(name):
    """A payload group with nothing in it (never null)."""
    out = {"items": [], "text": None, "left_out": 0, "max": GROUPS[name]["most"]}
    if GROUPS[name]["over"]:
        out.update(showing=None, plan_goods=[], can_switch=False)
    if name == "goods":
        out.update(here=None, here_name=None)          # stage CG1b (ruling U111): `_here`
    return out


def empty_block():
    """The payload's pick keys with nothing picked (a failed build gets these too)."""
    out = {name: empty_group(name) for name in GROUP_NAMES}
    out["pin"] = None
    out["catalog_revs"] = {k: None for k in REVS}
    return out


def _word(name, item, rec, grp, ref=None):
    """One payload item from a kept (item, record); an `up_to` the family's tiers lack is dropped
    and counted in the group's `left_out`, the family staying picked. A family's `taken` is where its
    contracts (those up to the tier) are taken, None for the mobiGlas (T1076), in a guard of its own."""
    if name == "goods":
        return {"key": item["key"]}
    if name == "crafts":
        return {"key": item["key"], "name": _text(rec.get("name"))}
    up = item.get("up_to")
    tiers = rec.get("tiers")
    if up is not None and not (up in TIERS and isinstance(tiers, dict) and up in tiers):
        grp["left_out"] += 1
        up = None
    return {"key": item["key"], "giver": _text(rec.get("giver")), "shape": _text(rec.get("shape_word")),
            "up_to": up, "up_to_word": "up to %s" % TIER_WORDS[up] if up else None,
            "taken": _taken(item["key"], up, ref)}


def _taken(key, up, ref):
    try:
        return _text((taken_cell(ref.family_span(key, up), ref, up) or {}).get("text"))
    except Exception:                  # noqa: BLE001 - where it is taken is an extra: never the group's
        return None


def contract_of(state, mid):
    """The state's contract of that mission id, or None."""
    c = state.contracts.get(mid) if isinstance(getattr(state, "contracts", None), dict) else None
    return c if isinstance(c, dict) and c.get("mission_id") == mid else None


def is_active(c):
    """Is this contract held and running: status active and no end seen?"""
    return isinstance(c, dict) and c.get("status") == "active" and c.get("ended") is None


def carried_title(hints, state, mid):
    """The title of the ledger's carried row of mission `mid` (the service's `hints["ledger"]`, the
    hint `views.contracts_view` draws its carried rows from, through `ledger.carried_now`), or None
    with no ledger, no such row or no title. A contract title only, never the row's internal name;
    board.build scrubs it with the rest of the payload, as it does the carried rows' titles."""
    for r in ledgerlib.carried_now(hints.get("ledger"), state):
        if r.get("id") == mid:
            return _text(r.get("title"))
    return None


def pin_block(ctx, pin, hints):
    """The payload's `pin` (rulings U13): null with nothing pinned. `waiting` and
    `dropped` are both false until the log is caught up (`hints["caught_up"]` true), and while
    `hints["carried_for"]` is present and names another session than the state's (the carried
    ids then belong to an earlier session's walk). Once caught up: the contract active in the
    state, both false; held as ended (any status but active or none, or an end time), dropped;
    its id in `hints["carried_ids"]` and not active, waiting; else (neither held nor carried),
    dropped. Judged by the state, not by times, so a pin on a contract that ends in the same
    second as the pin is dropped. `title`: the state's title of the contract while the state holds
    it; else (stage TR2, a waiting pin above all) the title of the ledger's carried row of that
    mission (`carried_title`); null when neither knows one."""
    if not isinstance(pin, dict) or valid_key(pin.get("mission")) is None:
        return None
    mid = pin["mission"]
    c = contract_of(ctx.state, mid)
    at = parse_time(pin.get("at"))
    out = {"mission": mid, "title": _text(c.get("title")) if c else carried_title(hints, ctx.state, mid),
           "text": "Pinned %s" % ctx.when(at) if at is not None else None, "waiting": False, "dropped": False}
    if hints.get("caught_up") is not True:
        return out
    if "carried_for" in hints and hints["carried_for"] != ctx.state.session.get("id"):
        return out
    if is_active(c):
        return out
    ended = c is not None and (c.get("status") not in (None, "active") or c.get("ended") is not None)
    carried = hints.get("carried_ids")
    if not ended and isinstance(carried, (list, tuple)) and mid in {x for x in carried if isinstance(x, str)}:
        out["waiting"] = True
    else:
        out["dropped"] = True
    return out


def _here(ctx):
    """The goods group's `here` and `here_name` (stage CG1b, ruling U111): `here` is
    the user's place key (`ctx.f.here`) when the price table trades there (`RefData.trades_at`: a
    dated row with a figure at that place), so it is a key of the goods catalog's `at` (the price
    table's place, never an ore spot); `here_name` is `ctx.names.place_name(here)`, taken as the
    block's other texts are (`_text`; board.build scrubs and bounds it). (None, None) at no such
    place, with no facts, and when a lookup raises: in a guard of its own, so a raise here costs
    these two keys only and never the rest of the block."""
    try:
        here = getattr(getattr(ctx, "f", None), "here", None)
        if not isinstance(here, str) or not here or ctx.ref.trades_at(here) is not True:
            return None, None
        return here, _text(ctx.names.place_name(here))
    except Exception:                  # noqa: BLE001 - any failure of a lookup: both null, the block stands
        return None, None


def block(ctx, picks, hints=None):
    """The payload's pick keys for the views' context `ctx` (the state, the plan, the reference
    tables, `now`) and the stored block as `picks.clean` read it. `hints`: the service's
    {"caught_up", "catalog_revs", "carried_ids", "carried_for"} (FW3 and FW5 fill the last three).
    Pure: no clock, no file but the reference tables; board.build scrubs and bounds every text."""
    hints = hints if isinstance(hints, dict) else {}
    picks = picks if isinstance(picks, dict) else {}
    out = empty_block()
    for name in GROUP_NAMES:
        stored = picks.get(name) if isinstance(picks.get(name), dict) else {}
        grp = out[name]
        _read, kept, left = judge(name, stored.get("items") or [], ctx.ref)
        grp["left_out"] = left
        grp["items"] = [_word(name, item, rec, grp, ctx.ref) for item, rec in kept]
        at = parse_time(stored.get("at"))
        if grp["items"] and at is not None:
            grp["text"] = "Picked %s" % ctx.when(at)
    goods, stored = out["goods"], picks.get("goods") if isinstance(picks.get("goods"), dict) else {}
    trade, key = plan_trade(ctx.plan), plan_key(ctx.plan)
    goods["plan_goods"] = [trade[1]] if trade else []
    if goods["items"] and (key is None or key == stored.get("over")):
        goods["showing"] = "picks"
    elif key is not None:
        goods["showing"] = "plan"
    goods["can_switch"] = bool(goods["items"]) and bool(goods["plan_goods"])
    goods["here"], goods["here_name"] = _here(ctx)
    out["pin"] = pin_block(ctx, picks.get("pin"), hints)
    revs = hints.get("catalog_revs") if isinstance(hints.get("catalog_revs"), dict) else {}
    out["catalog_revs"] = {k: revs[k] if isinstance(revs.get(k), str) and 0 < len(revs[k]) <= MAX_REV else None
                           for k in REVS}
    return out
