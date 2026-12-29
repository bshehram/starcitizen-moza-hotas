"""One ready-to-draw model per view (the screens of the chosen design).

Each model holds exactly what its screen shows, already worded and in display units: local
times, American month-first dates, plain numbers with thousands commas. The page only places
them. Countdowns and clocks come as `*_ms` epoch milliseconds for the page's one-second timer,
so a model does not change every second (the service sends only what changed). The exceptions come from
the game's stream and move with its frames: `readouts`, and on the SDK path Travel's `qt` and `tracked`'s
time left.

Nothing here shows what the log cannot know: no gauge for cargo aboard or salvage
amounts; shields and hull only from 5.0's own fields (`_fight`, the SDK path). Held amounts
come from the plan and say "as of" its `updated` time. Prices come from
data/reference/prices.json when it exists, always with their date.

Every function takes a `Ctx` (below) and returns a dict. dashboard/STATE.md describes each key.
"""
import math
import re
from itertools import islice

from . import bestspots
from . import catalog
from . import catalogs
from . import config
from . import daylight                                  # plan T1144: the Daylight section's model
from . import hold as holdlib
from . import ledger as ledgerlib
from . import modules
from . import operatormode
from . import pickgroups
from . import plan as planlib
from . import shops as shoplib                         # T1079: a place's shops and services
from . import readouts as readoutslib
from . import sysstats as statslib                     # plan T1049 7.3: the stats panel's own judging
from . import taken as takenlib                        # T1076: where a board's contract is taken, its guild
from . import tradedesk as tradelib                 # plan T964 H-V2: what a press asks about, the service's own rule
from .alerts import JOY_OFF_WHY, JOY_REFUSED_LINE, earned, missing_why, preflight_alert, when
from .catalogs import LAW_WORDS, SETTING_WORDS
from .names import GROUND_SITE, UNNAMED, is_marker, norm
from .refdata import _amount_text, _day_ok, _figure_ok, rarest_key
from .rules import SHIP_SEATS, leading, leg_places, pin_steps, same_ship
from .state import _quantity            # a sale's logged unit, read as the feed reads it (T186)
from .state import expected_of, match_joysticks     # T207: the preflight check's devices
from . import gamepad as gamepadlib                 # T630: the Xbox controller's row on Preflight
from . import keys as keyslib                        # stage K4: the keys and the hands block
from .state import CRIPPLED, DESTROYED              # stage CB1: a tally row's level (ruling U90)
from .words import clock, hours_minutes, money, number, parse_time, scu, ship_class, short_day, signed_percent, week_day

MAX_OBJS = 8                # objectives shown in a contract block (the mockup was drawn for 2 to 5)
MAX_OTHERS = 4
# Stage TR1, the contract tracker (rulings U68, U73). A limit is the most rows a frame
# draws; the page's fit counts what a shorter region cannot hold into the group's "+N more".
MAX_HELD = 8                # `held` rows; `more_held` counts the rest
MAX_ENDED = 6               # `ended.rows`
MAX_CARRIED_ROWS = 6        # `carried.rows` and `last.rows`
# A delivery window's figure and end are worded only once the record's unit and a clock are
# known; until then a window reads "Delivery window: ?" with no `ends_ms`.
DEADLINE_CHECKED = False
# Sentences for a view that leans on a shape no real game log has shown yet. Kept in the payload
# (`unverified`); since T221 the page draws only Selling's (how to read a figure), not Cargo's: it
# shows what things do, never whether they were checked (DECISIONS VW-10). Worded for any player
# (the README review T219 saw "the project's record of the user's logs" in a published image).
# "kills" is used by no view.
UNVERIFIED = {
    "hauling": "Hauling drop-offs are read from the objective text the game has for them; that "
               "reading has not yet been checked against a real haul.",
    "kills": "Ships you destroyed are counted from the killer's id on the destroyed line; that "
             "count has not yet been checked against a real kill.",
    "sell_scu": "A commodity sale's quantity is given as logged: its unit is not proven.",
}


class Ctx:
    """What every model may read: the state, the plan, the rule facts, the reference tables,
    `now` and the time zone (None: this computer's), and the timers already built."""

    def __init__(self, state, plan, facts, now, tz=None, timers=None):
        self.state = state
        self.plan = plan
        self.f = facts
        self.ref = state.ref
        self.names = state.names
        self.now = now
        self.tz = tz
        self.timers = timers or []
        self.run = facts.run
        self.progress = facts.progress
        self.rig = None               # stage M2's operator mode, set by board.build (the MODE cell's operator part)
        self.picks = None             # PLAN T277 §4.5: the payload's `picks` block, set by board.build (picks.block)
        self.ledger = None            # stage TR1: the service's `ledger` hint (ledger.build), set by board.build
        self.caught_up = False        # stage TR1: the log is caught up (`hints["caught_up"] is True`), set by board.build
        self.last = None              # plan T539 §5.8: the closing state's hint (`closing.glance`'s dict), set by board.build
        self.gamepad = None           # T630: the Xbox controller's reading (`gamepad.Reader`), set by board.build
        self.keys = None              # stage K4: {"snap": keys.Snapshot or None, "word": KY-M6's}, set by board.build
        self.hands = None             # stage K4: the payload's `hands` block, set by board.build before the model
        self.trade = None             # plan T943 TD3: the service's `hints["trade"]` (a dict), set by board.build
        self.daylight = None          # plan T1144: the service's `hints["daylight"]` (a dict), set by board.build
        self.stats_limits = None      # stage EV: the stats panel's pairs (`config.stats_limits`), None the recommended ones

    def when(self, t):
        return when(t, self.now, self.tz)

    def ms(self, t):
        return int(round(t * 1000)) if t is not None else None


# ---------------------------------------------------------------------------- shared blocks

def alone(st, code, short=False):
    """A place's name where it stands alone (a heading, a cell, the start of a line): a parked
    ship's marker with a capital ("Your parked Anvil Liberator"); in a sentence ("To ...", "Left
    ...", the feed's lines) `State.place_word` keeps the small letter (T215, review T224)."""
    return _capital(code, st.place_word(code, short=short))


def _capital(code, w):
    return w[:1].upper() + w[1:] if w and (is_marker(code) or w == UNNAMED or w.startswith(GROUND_SITE[:-2])) else w


def place_words(ctx, code):
    if not code:
        return None
    n = ctx.names
    return {"code": code, "name": alone(ctx.state, code), "short": alone(ctx.state, code, short=True),
            "body": n.entry(code).get("body")}


def controls(ctx, mode):
    """The controls strip for an operator mode (controls.json, from the card tables)."""
    c = ctx.ref.controls(mode)
    if not c:
        return None
    if (ctx.hands or {}).get("context") in keyslib.HANDS_CONTEXTS:
        return None                       # stage K4 (KY-M3): the hands are off the rig
    title = c["title"] + (" · %s" % c["knob"] if c.get("knob") else "")
    base = {"mode": mode, "title": title,
            "items": [{"where": i["where"], "what": i["what"], "status": i["status"]} for i in c["items"]]}
    # stage K4 (plan T781 §4.7): the keys beside each row and the keyboard-only list, in a guard of
    # their own: a fault leaves the block as it was before, with `keys` "none"
    k = ctx.keys or {}
    return _guard(lambda: keyslib.controls_block(base, c["items"], mode, k.get("snap"), k.get("word", "none")),
                  keyslib.plain(base, c["items"]))


def _objective_order(objs):
    """Pickups before drop-offs (the courier announces the drop-off first [seen]), each by its
    drop index, everything else in the order announced."""
    def key(io):
        i, o = io
        st = o.get("stop") or {}
        rank = {"pickup": 0, "dropoff": 1}.get(st.get("kind"), 0)
        return (rank, st.get("index") if st.get("index") is not None else 99, i)
    return [o for _, o in sorted(enumerate(objs), key=key)]


def current_objective(c):
    """The objective in large type: for a run of stops, the first open pickup, else the first open
    drop-off; otherwise the newest one still open (as the state's `objective`)."""
    objs = c["objectives"]
    live = [o for o in objs if o["state"] == "active"]
    if not live:
        return None
    stops = [o for o in _objective_order(live) if o.get("stop")]
    if stops:
        return stops[0]
    return live[-1]


def leading_contract(ctx):
    """The leading contract (rulings U18, U69): `rules.leading`, the pinned one
    while its pin stands, else the one worked last since the newest accept, else the most recently
    touched; None with none active. Now and Mission show it; nothing here works a lead out again."""
    return leading(ctx.state, ctx.f.pin)


def own_contract(ctx, view):
    """The contract a view of a kind of its own (Mining, Salvage, Combat, Cargo) shows (ruling U69):
    the leading contract when its `view` is `view`, else the most recently touched active contract
    of that view, else None."""
    lead = leading_contract(ctx)
    if lead is not None and lead["view"] == view:
        return lead
    return next((c for c in ctx.state.current_contracts() if c["view"] == view), None)


def _held_order(ctx):
    """Every active contract in the tracker's order (ruling U73): the leading one first, then the rest
    in `state.current_contracts()`'s order (the most recently touched first)."""
    cs = ctx.state.current_contracts()
    lead = leading_contract(ctx)
    return cs if lead is None else [lead] + [c for c in cs if c is not lead]


def _contract_id(c):
    return c["mission_id"] or ("title:" + (c["title"] or ""))


def _contract_title(c):
    return c["title"] or c["internal"] or "Untitled contract"


def _kind_name(c):
    return c["type_name"] or (c["kind"] or "").capitalize() or None


def contract_block(ctx, c, compact=False):
    """A contract as every view draws it: giver, reward (only when the log printed one), title,
    the objectives as a checklist with the current one marked, "Objective k of n". Stage TR1 adds,
    from `contract_row`: `n` and `of` (its place in the tracker's order and the number of active
    contracts), `pinned`, `leads`, `time`, `payout`, `brief`, `line` ("Contract 2 of 3", "Contract 1
    of 3 · pinned"; null with fewer than two active) and `est_from` (the estimate's source and day when
    this block's pay is an estimate). Stage TR2 adds, from the same row: `obj_n` and `obj_of` (the
    numbers of `count`, "Objective `obj_n` of `obj_of`", null exactly when `count` is) and `progress`
    (the row's object, its `text` "1 of 3 done")."""
    if c is None:
        return None
    out = _block(ctx, c, compact)
    order = _held_order(ctx)
    row = contract_row(ctx, c, order)
    n, of = row["n"], len(order)
    at = row["objective"] or {}
    out.update(n=n, of=of, pinned=row["pinned"], leads=row["leads"], time=row["time"],
               payout=row["payout"], brief=row["brief"],
               obj_n=at.get("obj_n"), obj_of=at.get("obj_of"), progress=dict(row["progress"]),
               line=("Contract %d of %d" % (n, of) + (" · pinned" if row["pinned"] else ""))
               if n is not None and of >= 2 else None,
               # its own guard (review T429 F2): a `pay_source` that raises costs this key only
               est_from=_guard(lambda: _est_from(ctx)) if (row["payout"] or {}).get("pay_from") == "estimate" else None)
    return out


def _award(c):
    """The log's award as the contract holds it, or None when there is none or it is a figure below 0:
    a figure below 0 is no figure (the lead's ruling on review T429 F4); 0 is a real one."""
    r = c.get("reward")
    return None if r is None or (_num(r) is not None and r < 0) else r


def _block(ctx, c, compact):
    """`contract_block`'s keys before stage TR1, each with the value it had (ruling U64), but `reward`
    for an award below 0, which is null as with no award (`_award`, review T429 F4)."""
    cur = current_objective(c)
    shown = [o for o in _objective_order(c["objectives"]) if o["state"] != "withdrawn"]
    items, k = [], None
    nxt = False
    for o in shown:
        if o is cur:
            st = "now"
            k = len(items) + 1
            nxt = True
        elif o["state"] == "complete":
            st = "done"
        elif o["state"] == "failed":
            st = "failed"
        elif nxt:
            st, nxt = "next", False
        else:
            st = "later"
        stop = o.get("stop") or None
        items.append({"text": o["text"], "state": st, "optional": bool(o.get("optional")),
                      "stop": _stop_words(stop) if stop else None})
    # A window that always holds the current row, with what is cut on each side counted (the
    # first form cut the list before counting, and could cut the current row: stage 3 review).
    limit = 3 if compact else MAX_OBJS
    n = len(items)
    start = 0
    if n > limit:
        at = (k - 1) if k else 0
        start = max(0, min(at - (limit - 1) // 2, n - limit))
    shown_items = items[start:start + limit]
    return {"id": _contract_id(c),
            "title": _contract_title(c),
            "giver": c["giver_name"], "kind": c["kind"], "kind_name": _kind_name(c),
            "view": c["view"], "setting": c["setting"], "status": c["status"],
            "reward": money(_award(c)) if _award(c) is not None else None,
            "objectives": shown_items, "before": start, "after": max(0, n - start - limit),
            "more": n - len(shown_items),
            "count": "Objective %d of %d" % (k, len(shown)) if k and len(shown) > 1 else None,
            "current": cur["text"] if cur else None,
            "unmapped": c["unmapped"]}


def _stop_words(st):
    amount = None
    if st.get("total") is not None:
        amount = "%s/%s %s" % (number(st["amount"]), number(st["total"]), st["unit"])
    return {"kind": st["kind"], "index": st.get("index"), "item": st.get("item"), "place": st.get("place"),
            "amount": amount, "verified": st.get("verified")}


def law_block(ctx):
    z = ctx.state.zone
    marks = []
    if z.get("monitored_down"):
        marks.append({"on": False, "icon": "eye", "text": "Monitored space down"})
    elif z.get("monitored") is not None:
        marks.append({"on": bool(z["monitored"]), "icon": "eye",
                      "text": "Monitored space" if z["monitored"] else "Not monitored"})
    if z.get("armistice") is not None:
        marks.append({"on": bool(z["armistice"]), "icon": "noshield",
                      "text": "Armistice zone: combat prohibited" if z["armistice"] else "No armistice: weapons free"})
    return {"jurisdiction": "%s jurisdiction" % z["jurisdiction"] if z.get("jurisdiction") else None,
            "marks": marks}


def materials_block(ctx, names_wanted=None):
    """Needed against held, from the plan's current objective (held is only as fresh as the
    plan's `updated`)."""
    plan = ctx.plan
    obj = planlib.current_objective(plan)
    if not obj or not obj["materials"]:
        return None
    want = {norm(n) for n in names_wanted} if names_wanted else None
    items = []
    for m in obj["materials"]:
        if want is not None and norm(m["name"]) not in want:
            continue
        need, held = m["need_scu"], m["held_scu"]
        fill = (min(1.0, held / need) if need else None) if held is not None else None
        ok = held is not None and need is not None and held >= need
        short = round(need - held, 2) if (need is not None and held is not None and not ok) else None
        items.append({"name": m["name"], "held": scu(held), "need": scu(need), "unit": m["unit"],
                      "fill": round(fill, 3) if fill is not None else None, "ok": ok,
                      "short": scu(short), "note": "Covered" if ok else ("%s to go" % scu(short) if short else None),
                      "min_quality": number(m["min_quality"]) if m["min_quality"] is not None else None,
                      "_short": short})
    if not items:
        return None
    worst = max((x for x in items if x["_short"]), key=lambda x: x["_short"], default=None)
    for x in items:
        del x["_short"]
    t = plan.get("updated_t")
    return {"asof": "held as of %s" % ctx.when(t) if t else "held as the plan says (no update time)",
            "items": items,
            "first": "%s first: it is %s SCU short." % (worst["name"], worst["short"]) if worst else None}


def soonest_timer(ctx, where=None):
    for t in ctx.timers:
        if t["state"] == "running" and (where is None or t["where"] == where):
            return t
    return None


def _ship_name(ctx):
    sh = ctx.state.ship
    if not sh:
        return None
    info = ctx.f.ship_info or {}
    return info.get("name") or sh["name"] or ship_class(sh["class"])


def strip(ctx, view):
    """The status strip's words for this moment (the page adds the clock and counts up the
    session from `session_since_ms`)."""
    st = ctx.state
    s = st.session
    f = ctx.f
    if not f.live:
        state, tone = "No game running", "off"
    elif view == "preflight" and st.preflight.get("ok") is False:
        state, tone = "Preflight failed", "bad"
    elif st.health["status"] == "downed":
        state, tone = "Downed", "bad"
    elif st.health["status"] == "dead":
        state, tone = "Dead", "bad"
    elif f.jump is not None:
        # The log has the target and the arrival, not the moment the drive spools: honest words.
        state, tone = "Quantum travel", "quantum"
    elif s["game"] == "menu":
        state, tone = "Main menu", "live"
    elif s["game"] == "not_running":
        state, tone = "Game starting", "live"
    else:
        state, tone = "In game", "live"
    if f.live and s["start"] is not None:
        session = {"label": "Session", "since_ms": ctx.ms(s["start"]), "text": None}
    elif s["start"] is not None:
        session = {"label": "Last played", "since_ms": None, "text": week_day(s["start"], ctx.tz)}
    else:
        session = {"label": "Session", "since_ms": None, "text": "none yet"}
    if f.jump is not None:
        where = {"icon": "jump", "text": "To %s" % st.jump_word(f.jump, short=True)}   # T215: a marker too
    elif s["game"] == "menu" and f.live:
        where = {"icon": "pin", "text": "Main menu"}
    elif st.location:
        loc = st.location
        name = alone(st, loc["code"])
        where = {"icon": "pin", "text": name if loc["left"] is None else "Left %s" % st.place_word(loc["code"], short=True)}
    elif st.body:
        where = {"icon": "pin", "text": "Near %s" % ctx.names.name(st.body["name"])}
    else:
        where = {"icon": "pin", "text": None}
    name = _ship_name(ctx)
    sh = st.ship
    if f.seat in SHIP_SEATS:                             # the stream: in a vehicle's seat
        ship = {"icon": "ship", "text": _seat_ship_name(ctx, name)}
    elif f.seat == "foot":                               # the stream: on foot
        ship = {"icon": "walk", "text": "On foot"}
    elif f.live and s["game"] == "in_game" and (not sh or not sh["aboard"] or sh["seated"] is False):
        ship = {"icon": "walk", "text": "On foot"}       # out of the seat: the log says no more
    elif name and sh and sh["aboard"]:
        ship = {"icon": "ship", "text": name}
    elif name:
        ship = {"icon": "ship", "text": name}
    else:
        ship = {"icon": "ship", "text": "No ship"}
    return {"state": state, "tone": tone, "session": session, "where": where, "ship": ship}


SEAT_SHIP_WORD = "Ship"       # the ship cell when neither the table nor the log names the vehicle


def _seat_ship_name(ctx, log_name):
    """The ship cell while the stream says the user is in a vehicle's seat: the reference
    table's name for the stream's class, else the log's name when its ship record is that
    vehicle (`same_ship`, asked through the table), else SEAT_SHIP_WORD. The stream's class is only a key: it is never
    worded, so no text the game sent reaches the page (the T036 review: a class the table did
    not know was worded into the strip)."""
    cls = ctx.f.stream_class
    if cls:
        name = (ctx.ref.ship(cls) or {}).get("name")
        if name:
            return name
    sh = ctx.state.ship
    if sh and cls and same_ship(sh, cls, ctx.ref) and log_name:
        return log_name
    return SEAT_SHIP_WORD


# ---------------------------------------------------------------------------- the readouts

FUEL_WARN = 0.20              # hydrogen under this is amber...
FUEL_BAD = 0.10               # ...and under this red (the Architect's choice, open to change)
MAX_BALANCE = 10 ** 15
MAX_COUNT = 9999
POWER_LAMPS = (("main", "Main"), ("weapons", "Wpn"), ("thrusters", "Thr"), ("shields", "Shd"))
GEAR_WORDS = {"up": ("Up", None), "down": ("Down", None), "moving": ("Moving", "warn")}
VTOL_WORDS = {"in": ("In", None), "out": ("Out", None), "moving": ("Moving", "warn")}
ON_OFF = {True: ("On", None), False: ("Off", None)}     # the lights and LAMP: neither is a warning
# The master mode's words (stage M1; readouts._master has the rule): this table's own strings, so
# nothing the stream sent is ever the text. STEALTH is 5.0's own field alone (stage B2).
MASTER_WORDS = {"SCM": "SCM", "NAV": "NAV", "STEALTH": "STEALTH"}
# The operator mode's words (stage M3, the design's wording table; the rig's rule is
# operatormode's): the user's own forms. Mining is MINING until the user has reported the laser's
# start state (Q7): FRACTURE or EXTRACT only while operatormode.LASER_TRACKING is True.
# Task T218: QTM, NAV's quantum mode (the user's choice of 2026-12-03, "NAV/QTM", the HUD's own word),
# and "?", the rule's word for a press or a master switch whose result the game's files do not settle
# (the user's rule: unknown shows "?", never a guess). Stage B2 (plan T1009, the user's answer to plan Q4,
# Dec 18): TURRET, REFUEL and INACTIVE, which only 5.0's stream gives (operatormode.STREAM_WORDS), in the
# chosen design's words (T1012, D2); each is joined to the master as Guns is.
OPERATOR_WORDS = {"GUN": "GUN", "MSL": "MSL", "SCN": "SCN", "MINE": "MINING", "SALV": "SALVAGE", "QTM": "QTM",
                  "TUR": "TURRET", "REFUEL": "REFUEL", "INACTIVE": "INACTIVE", "?": "?"}
LASER_WORDS = {"FRACTURE": "FRACTURE", "EXTRACT": "EXTRACT"}
# The operator modes the master joins with a slash and no spaces ("SCM/GUN", as the user wrote it);
# Mining and Salvage stand alone, the master left out, as in the user's examples. Made once here,
# so every text is this table's own string.
MODE_WORDS = {(m, o): m + "/" + o for m in MASTER_WORDS.values()
              for o in ("GUN", "MSL", "SCN", "TURRET", "REFUEL", "INACTIVE", "?")}
MODE_WORDS[("NAV", "QTM")] = "NAV/QTM"     # T218: QTM is NAV's alone (the rule gives it only in NAV)
# The ships table's kind for a vehicle that has no master mode (review T169, finding 1): in one,
# the rule's lights and power flags would still say SCM. Read as the strip reads the table
# (`_seat_ship_name`); a class the table does not know keeps the rule.
GROUND_KIND = "ground vehicle"


def readouts(ctx):
    """The stream's readings, worded (dashboard/STATE.md, "`readouts`"), or None with no model.
    Every string is one of this function's own words or digits it formatted, or CIG's formatted shield
    percent (`readouts.CIG_TEXT`, short ASCII): no name or text the game typed is in it. On the SDK path
    (`_fx`) the ship part has `fight`, `law` and `mode.spooling` too (stage BM)."""
    m = ctx.f.readouts
    if not isinstance(m, dict):
        return None
    sh = m.get("ship")
    ship = _ship_readouts(sh, _ground_vehicle(ctx), ctx.rig, _fx(ctx), _ex(ctx)) if isinstance(sh, dict) else None
    balance = _figure(m.get("balance"), MAX_BALANCE)
    # The key ring follows what the band draws (stage M3): the shown set from the cells as worded
    # here, the master part from the MODE cell's word (not the model's), the operator's own check
    # while its part is drawn.
    mode = ship["mode"] if ship else {}
    names = readoutslib.shown(m, balance=balance is not None,
                              qt=bool(ship) and ship["qt_fuel"] is not None,
                              vtol=bool(ship) and ship["vtol"] is not None,
                              master=mode.get("master") is not None)
    return {"stale": m.get("stale") is True,
            "verified": readoutslib.verified(names, operator=mode.get("operator") is not None),
            "balance": balance, "ship": ship}


def _ground_vehicle(ctx):
    """Whether the stream's vehicle class is one the ships table calls a ground vehicle."""
    cls = ctx.f.stream_class
    return bool(cls) and (ctx.ref.ship(cls) or {}).get("kind") == GROUND_KIND


def _ship_readouts(sh, ground=False, rig=None, fx=None, ex=None):
    """The band's cells from the model's ship part `sh`. With `fx` (`_fx`: the SDK path's model) also
    `fight`, `law` and `mode.spooling` (plan T1009 K1 to K3); with None none of the three exists. With `ex`
    (`_ex`: a model with stage EM's keys) also `doors` and `ifcs` (plan T1049 5.3), by the same rule."""
    power = sh.get("power") if isinstance(sh.get("power"), dict) else {}
    speed = sh.get("speed")
    qt = sh.get("qt_fuel")
    band = {"fuel": _fuel(sh.get("fuel")),
            # quantum fuel: drawn only with a value; 0 is an empty tank (readouts._tank makes any other 0 None)
            "qt_fuel": _fuel(qt) if _number(qt) and qt >= 0 else None,
            "speed": {"text": None if sh.get("jump") is not False else _figure(speed, 299792458),
                      "unit": "m/s"},
            "gear": _state_words(sh.get("gear"), GEAR_WORDS),
            "vtol": _state_words(sh.get("vtol"), VTOL_WORDS),
            "flight": ({"text": "Coupled", "tone": None} if sh.get("coupled") is True else
                       {"text": "Decoupled", "tone": "warn"} if sh.get("coupled") is False else None),
            "lights": _on_off(sh.get("lights")),
            "lamp": _on_off(sh.get("lamp")),
            "mode": _mode(None if ground else sh.get("master"), rig),
            "power": [{"label": label, "on": power.get(key) is True} for key, label in POWER_LAMPS],
            "decoys": _figure(sh.get("decoys"), MAX_COUNT),
            "noise": _figure(sh.get("noise"), MAX_COUNT)}
    if fx is not None:
        # the drawn master part alone: in Mining and Salvage, and in a ground vehicle, there is none to mark
        band["mode"]["spooling"] = sh.get("master_spooling") is True and band["mode"]["master"] is not None
        band["fight"] = _guard(lambda: _fight(fx))
        band["law"] = _guard(lambda: _law_marks(fx, "CS"))
    if ex is not None:
        band["doors"] = _guard(lambda: _band_doors(ex))
        band["ifcs"] = _guard(lambda: _band_ifcs(ex))
    return band


# 5.0's fields on the views (plan T1009, "Stage B, the page stages", P.4; stage BM, T1031). The stream's
# model has them on the SDK path only (readouts.STAGE_B), and there alone the keys below exist: `fight`,
# `law` and `mode.spooling` in the band, Travel's `qt`, `tracked` on Now, Combat and Cargo, Now's `where`.
# A text the game sent (the model's `texts`, cleaned and cut in readouts._text) is passed on as it is, in
# seven places and no other: `qt.dest`, `tracked.giver`, `.title` and `.objective`, `where.name`,
# `where.system` and `where.law.name` (PG-2, tests/test_views_fields.py): never in the strip, the band, an
# alert or a key service.page_projection reads, so no recording holds one. CIG's formatted figures (the
# shield percent, the ETA, the distance) are shown as CIG wrote them, the numbers behind them only for
# fills, tones and the fallbacks named here. None is "not sent": 0 is a real value.
FACE_WARN = 0.50              # a shield face or the hull under this is amber...
FACE_BAD = 0.25               # ...and under this red (the design's, T1012 D2)
FACE_KEYS = {2: "FB", 4: "FBLR"}     # CIG's order: Front, Back, Left, Right; one face is the gauge alone
# Travel's word for the drive's state. The drive spools and calibrates in IDLE and COOLDOWN, in NAV; ALIGNING is
# the 0 to 1.6 s between the key and the jump, both ratios at 1 [seen, the capture of Dec 19, T1044], so IDLE's word
# comes from the ratios (`_qt_idle`) and ALIGNING's is the jump starting (T1048).
QT_WORDS = {"off": "Off", "idle": "Idle", "aligning": "Jump starting", "traveling": "Traveling", "cooldown": "Cooling down"}
QT_BUSY = ("aligning", "traveling")
QT_NO_FIGURES = "no time or distance for this target"


def _fx(ctx):
    """The stream's model when it has 5.0's fields (the SDK path: readouts._stage_b always gives the key
    `game`), else None: no model, or one without those fields. Every key of stage BM hangs on it (PG-1)."""
    m = ctx.f.readouts
    return m if isinstance(m, dict) and "game" in m else None


def _pct(v):
    """A fraction of the model (0.0 to 1.0, four places) as whole percent, half up, "0%" only for 0; None
    for anything else."""
    if not _number(v) or not 0.0 <= v <= 1.0:
        return None
    pct = (int(round(v * 10000)) + 50) // 100
    return "%d%%" % (1 if pct == 0 and v > 0 else pct)


def _level_tone(v):
    return "bad" if v < FACE_BAD else ("warn" if v < FACE_WARN else None)


def _fight(fx):
    """K1, the shields and the hull. `shields` None: the ship sent no shields message (no row). Its text
    is CIG's, else the level's percent, else None (the page's `?`); red only at 0 with the shields' power on
    and outside NAV, never toned by a face: in NAV, and with their power off, the game itself takes them to 0
    within seconds [seen, the capture of Dec 19, T1044], so that 0 is no alarm. The faces (and `low`, one of
    them) are toned under the same condition alone: they pass through amber and red while they fall (T1054).
    `faces` with two or four of them; `low` the weakest, the first of the lowest in CIG's order, None when
    the faces are equal (none is weaker: all full, all down). `hull` text None: not sent."""
    sh, hull = fx.get("shields"), fx.get("hull")
    shields = None
    if isinstance(sh, dict):
        level = sh.get("level") if _number(sh.get("level")) else None
        vals = sh.get("faces") if isinstance(sh.get("faces"), list) else []
        keys = FACE_KEYS.get(len(vals), "")
        ship = fx.get("ship") or {}
        meant_up = (ship.get("power") or {}).get("shields") is True and ship.get("master") != "NAV"
        faces = [{"k": k, "fill": v, "tone": _level_tone(v) if meant_up else None} for k, v in zip(keys, vals)]
        low = min(faces, key=lambda f: f["fill"]) if len({f["fill"] for f in faces}) > 1 else None
        shields = {"text": sh.get("text") or _pct(level), "fill": level if level is not None else 0,
                   "tone": "bad" if level == 0 and meant_up else None, "faces": faces or None,
                   "low": {"text": "%s %s" % (low["k"], _pct(low["fill"])), "tone": low["tone"]} if low else None}
    known = _pct(hull) is not None
    return {"shields": shields,
            "hull": {"text": _pct(hull), "fill": hull if known else 0, "tone": _level_tone(hull) if known else None}}


def _law_marks(fx, word):
    """K2, the armistice lamp and the CrimeStat mark, worded "CS 2" in the band and "CrimeStat 2" on Now:
    1 and 2 amber, 3 to 5 red, 0 and not sent no mark. None when neither is lit. No text of the game."""
    n = fx.get("crime")
    crime = None
    if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= readoutslib.MAX_CRIME:
        crime = {"text": "%s %d" % (word, n), "tone": "warn" if n <= 2 else "bad"}
    armistice = fx.get("armistice") is True
    return {"armistice": armistice, "crime": crime} if armistice or crime else None


def _fx_texts(fx):
    """The model's `texts`, or {} with the setting `telemetry.texts` off."""
    return fx["texts"] if isinstance(fx.get("texts"), dict) else {}


def _qt_moving(v):
    return _number(v) and 0 < v < 1


def _qt_idle(spool, calibration):
    """IDLE's word in NAV, from the two ratios: "Ready" only with both at 1."""
    if _qt_moving(spool):
        return "Spooling"
    if _qt_moving(calibration):
        return "Calibrating"
    if spool == 1:
        return "Ready" if calibration == 1 else "Spooled"
    return QT_WORDS["idle"]


def _qt(fx):
    """K4, Travel's quantum part: None when not seated or the ship has no quantum drive. The spool and the
    calibration in NAV while either is between 0 and 1, but not while the jump starts or runs; the time and the
    distance while traveling (CIG's texts; `?` for a number that came without one; `note` when neither number
    came). `busy` (the page's accent): the drive spools or calibrates for a jump, starts one or travels."""
    q = fx.get("qt")
    if not isinstance(q, dict):
        return None
    state = q.get("state") if q.get("state") in QT_WORDS else None
    nav = (fx.get("ship") or {}).get("master") == "NAV"
    bars = nav and state not in QT_BUSY and (_qt_moving(q.get("spool")) or _qt_moving(q.get("calibration")))
    word = _qt_idle(q.get("spool"), q.get("calibration")) if nav and state == "idle" else QT_WORDS.get(state, "?")
    out = {"state": state, "word": word, "busy": state in QT_BUSY or (bars and state == "idle"),
           "stale": fx.get("stale") is True,
           "dest": _fx_texts(fx).get("destination") if state in QT_BUSY else None,
           "spool": None, "calibration": None, "eta": None, "distance": None, "note": None}
    if bars:
        for k in ("spool", "calibration"):
            text = _pct(q.get(k))
            out[k] = {"text": text, "fill": q[k] if text is not None else 0}
    elif state == "traveling":
        if q.get("eta_s") is None and q.get("distance_m") is None:
            out["note"] = QT_NO_FIGURES
        else:
            out["eta"] = q.get("eta_text") or ("?" if q.get("eta_s") is not None else None)
            out["distance"] = q.get("distance_text") or ("?" if q.get("distance_m") is not None else None)
    return out


def _time_left(s):
    """"14:32 left", "2:14:32 left" from an hour; None with no limit and at 0 (`tracked.out`)."""
    if not isinstance(s, int) or isinstance(s, bool) or s <= 0:
        return None
    h, m = divmod(s // 60, 60)
    return ("%d:%02d:%02d left" % (h, m, s % 60)) if h else "%d:%02d left" % (m, s % 60)


def tracked_block(ctx, fx):
    """K5, the contract the game tracks, on Now, Combat and Cargo: None with none tracked, and with the
    setting `telemetry.texts` off. `wait`: tracked, its details not here yet (every figure and text null).
    `same`: the log's leading contract has this title, the log's cut as the model cut the game's; else
    `also` names the log's. The view's own `contract` is never changed by it."""
    c = fx.get("contract")
    if not isinstance(c, dict) or not isinstance(fx.get("texts"), dict):
        return None
    texts = _fx_texts(fx)
    wait = c.get("waiting") is True
    done, total, ends = c.get("done"), c.get("total"), c.get("ends_in_s")
    title = None if wait else texts.get("contract_title")
    cut = readoutslib.TEXT_CUTS["contract_title"]
    lead = leading_contract(ctx)
    same = False
    if lead is not None and title:
        logged = _cut(lead["title"], cut)
        same = logged == title or norm(logged) == norm(title) != ""     # "": a title with no letter `norm` keeps
    return {"wait": wait, "stale": fx.get("stale") is True, "revision": c.get("revision"),
            "giver": None if wait else texts.get("contract_giver"), "title": title,
            "objective": None if wait else texts.get("contract_objective"),
            "progress": "%d of %d done" % (done, total) if not wait and done is not None and total else None,
            "left": None if wait else _time_left(ends), "out": not wait and ends == 0, "same": same,
            "also": "The log's newest contract: %s" % _cut(_contract_title(lead), cut)
            if lead is not None and not same else None}


def _where_now(fx):
    """K6, Now's place and whose law, from the stream: None while it is stale or names no place (Now then
    shows the log's `location`, which this never changes). `law` None with no jurisdiction and no mark.
    `system`: the game's name ("Nyx System" [seen, Dec 19]), with " system" after it only when the name lacks
    the word."""
    texts = _fx_texts(fx)
    if fx.get("stale") is True or not texts.get("place"):
        return None
    marks = _law_marks(fx, "CrimeStat") or {"armistice": False, "crime": None}
    name, system = texts.get("jurisdiction"), texts.get("system")
    if system and "system" not in system.lower().split():
        system += " system"
    return {"name": texts["place"], "system": system or None,
            "law": dict(marks, name=name) if name or marks["armistice"] or marks["crime"] else None}


def _figure(v, hi):
    """A whole number from 0 to `hi`, thousands separated, or None."""
    if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= hi:
        return "{:,}".format(v)
    return None


def _fuel(v):
    """Whole percent rounded down, never "0%" above 0; amber under FUEL_WARN, red under
    FUEL_BAD. Not known: no text and an empty meter."""
    if not (isinstance(v, (int, float)) and not isinstance(v, bool) and 0.0 <= v <= 1.0):
        return {"text": None, "fill": 0, "tone": None}
    pct = int(v * 100 + 1e-9)
    if pct == 0 and v > 0:
        pct = 1
    tone = "bad" if v < FUEL_BAD else ("warn" if v < FUEL_WARN else None)
    return {"text": "%d%%" % pct, "fill": round(float(v), 4), "tone": tone}


# ---------------------------------------------------------------------------- the last known state

LAST_T_MIN, LAST_T_MAX = 31_536_000_000, 4_102_444_800_000     # ms: board.MIN_NOW to MAX_NOW, a time every date function can word


def _last_t(t):
    return isinstance(t, int) and not isinstance(t, bool) and LAST_T_MIN <= t <= LAST_T_MAX


def last_known(ctx):
    """Plan T539 §5.8 part 4: the closing state's hint (`ctx.last`, the dict `closing.glance` gives, set
    by board.build from `hints["last"]`) worded for the page, or None. The payload's top-level `last`
    and the idle model's `last_known` are this object:

    {"when_ms", "when_text", "cut_short", "balance": {"text", "as_of"} or None,
     "ship": {"name", "as_of", "fuel": {"text", "fill", "tone", "as_of"} or None, "qt_fuel": the same} or None}

    The balance worded as `readouts.balance` is (`_figure`, MAX_BALANCE); the ship by the reference
    table's name for its class, else SEAT_SHIP_WORD (the class is only a key, never shown); the fuels
    as the band words them (`_fuel`). Every `as_of` and `when_text` is `ctx.when` of the time in
    seconds: "1:11 PM" today, "Dec 8, 8:03 PM" on another day. None with no hint, and when neither a
    balance nor a ship can be worded. Reads no clock and no file."""
    g = ctx.last
    if not isinstance(g, dict) or not _last_t(g.get("when")):
        return None
    balance = None
    b = g.get("balance")
    if isinstance(b, dict) and _last_t(b.get("t")):
        text = _figure(b.get("v"), MAX_BALANCE)
        if text is not None:
            balance = {"text": text, "as_of": ctx.when(b["t"] / 1000)}
    ship = None
    sh = g.get("ship")
    if isinstance(sh, dict) and isinstance(sh.get("v"), str) and _last_t(sh.get("t")):
        name = (ctx.ref.ship(sh["v"]) or {}).get("name") or SEAT_SHIP_WORD
        ship = {"name": name, "as_of": ctx.when(sh["t"] / 1000),
                "fuel": _last_fuel(ctx, g.get("fuel")), "qt_fuel": _last_fuel(ctx, g.get("qt"))}
    if balance is None and ship is None:
        return None
    return {"when_ms": g["when"], "when_text": ctx.when(g["when"] / 1000), "cut_short": g.get("cut_short") is True,
            "balance": balance, "ship": ship}


def _last_fuel(ctx, part):
    """A fuel part of the hint ({"v", "t"}) as the band words it, with its time; None when not there."""
    if not isinstance(part, dict) or not _last_t(part.get("t")):
        return None
    v = part.get("v")
    if not (isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v <= 1):
        return None
    f = _fuel(v)
    if f["text"] is None:
        return None
    return dict(f, as_of=ctx.when(part["t"] / 1000))


def _state_words(v, table):
    if not isinstance(v, str) or v not in table:
        return None
    text, tone = table[v]
    return {"text": text, "tone": tone}


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _mode(v, rig=None):
    """The MODE cell (stage M3, the design's wording table): `v` the model's master
    mode (None in a ground vehicle, which has none: `_ground_vehicle`), `rig` stage M2's operator
    mode (`operatormode.Tracker`'s model, or None when the rig is not read).

    `text`: "SCM/GUN" and the like with both parts ("NAV/QTM", and "SCM/?" or "NAV/?" when the rule
    cannot tell, task T218); MINING (or, while
    operatormode.LASER_TRACKING is True, FRACTURE or EXTRACT) and SALVAGE alone, the master left out;
    the master alone ("SCM", "NAV") before an operator press in this seat; the operator alone
    ("GUN", "MSL", "SCN") with no master word; null with neither. Since stage B2 5.0's own words too:
    the master "STEALTH", the operators "TURRET", "REFUEL" and "INACTIVE" ("STEALTH/TURRET").
    `master` and `operator` are the two parts as `text` draws them, each null when it is not drawn: so
    in Mining and Salvage `master` is null, and the key ring then counts no master reading (`readouts.shown`). Every
    string is one of this module's own tables. Always an object, so the page has one shape to draw. On the
    SDK path `_ship_readouts` adds `spooling`: 5.0 says the drawn master mode is still spooling (stage BM)."""
    word = MASTER_WORDS.get(v) if isinstance(v, str) else None
    op = rig.get("operator") if isinstance(rig, dict) else None
    op = op if isinstance(op, str) and op in OPERATOR_WORDS else None
    if op is None:
        return {"text": word, "master": word, "operator": None}
    said = OPERATOR_WORDS[op]
    laser = rig.get("laser")
    if op == "MINE" and operatormode.LASER_TRACKING is True and isinstance(laser, str) and laser in LASER_WORDS:
        said = LASER_WORDS[laser]
    if op in ("MINE", "SALV") or word is None:
        return {"text": said, "master": None, "operator": said}
    if (word, said) not in MODE_WORDS:        # QTM under an SCM word (a turn's lag): not a pair the HUD has
        said = OPERATOR_WORDS["?"]
    return {"text": MODE_WORDS[(word, said)], "master": word, "operator": said}


def _on_off(v):
    """A flag as "On" / "Off" (a bool only: 1 and 0 are not flags), or None."""
    if not isinstance(v, bool):
        return None
    text, tone = ON_OFF[v]
    return {"text": text, "tone": tone}


def _combat_figures(ctx):
    """Combat's countermeasures, in a ship, from a fresh model with a ship part; else None."""
    m = ctx.f.readouts
    if not isinstance(m, dict) or m.get("stale") is not False or not isinstance(m.get("ship"), dict):
        return None
    sh = m["ship"]
    return {"decoys": _figure(sh.get("decoys"), MAX_COUNT), "noise": _figure(sh.get("noise"), MAX_COUNT)}


def injury_words(st):
    """The newest standing injury in words, "Severe injury: left arm, tier 2", or None while the state
    holds no injury (stage AC2b). Combat's `health` and Now's `health` both read it, so
    the two say the same. At most 125 characters, under MAX_LINE: the injury line's pattern in
    `events.py` takes a body part of 1 to 100 characters and a tier of one digit."""
    injuries = st.health["injuries"]
    if not injuries:
        return None
    i = injuries[-1]
    return "%s injury: %s, tier %d" % (i["severity"], i["part"].lower(), i["tier"])


# ---------------------------------------------------------------------------- the status pages (stage EV)

# 5.0's telemetry whole (plan T1049 section 7, stage EV, T1054): the pages Ship, Me and Game, made of sections.
# One function makes a section, for its page and for the `free` of a live view (5.5), so the two cannot differ: a
# dict {"key", "title", "tier", "cells"}, or None when its message is absent. The labels, the kinds and the order of
# the cells are the tables below. A value with a catalog id is CIG's own text as it came (`cig`, R-E6), None (the
# page's `?`) when it did not; only what CIG does not format is formatted here. A cell's `k` is its name in its
# section, the same in every message. dashboard/STATE.md, "The status pages", has the shapes.
FREE_VIEWS = ("now", "travel", "combat", "mining", "salvage", "cargo", "mission")
FREE_SEAT = ("flight", "doors")                  # in a seat, top to bottom...
FREE_SEAT_OF = {"combat": ("weapons", "lamps", "flight", "doors")}     # ...and on a view with a list of its own
FREE_FOOT = ("vitals", "surroundings")           # on foot and in EVA
SHIP_SECTIONS = ("flight", "doors", "ship", "power", "lamps", "assists", "weapons", "settings")
ME_SECTIONS = ("vitals", "surroundings", "seat")
GAME_SECTIONS = ("client", "network", "server", "stream")

# (the cell's `k`, its label, its catalog id)
FLIGHT_TOP = (("alt", "Altitude", "alt"), ("radar_alt", "Above ground", "radar_alt"), ("climb", "Climb", "vsi"),
              ("heading", "Heading", "heading"))
FLIGHT_FORCES = (("g", "G-force", "g_current"), ("g_peak", "Peak G", "g_max"), ("density", "Air density", "atmo_density"))
VITAL_GAUGES = (("health", "Health"), ("oxygen", "Oxygen"), ("hunger", "Hunger"), ("thirst", "Thirst"))   # also their ids
AIR_FIGURES = (("pressure", "Pressure", "pressure"), ("ext_temp", "Outside temperature", "ext_temp"))
CLIENT_FIGURES = (("fps", "Frame rate", "fps"), ("frame_ms", "Frame time", "frame_ms"), ("main_ms", "Main thread", "main_ms"),
                  ("render_ms", "Render thread", "render_ms"), ("gpu_ms", "GPU", "gpu_ms"))
# (the model's key and the cell's `k`, its label)
POWER_CELLS = (("powerplants", "Power plants"), ("engines", "Engines"), ("weapons", "Weapons"), ("coolers", "Coolers"),
               ("life_support", "Life support"), ("gravity_generators", "Gravity generators"), ("sensors", "Sensors"),
               ("shield_generators", "Shield generators"), ("shield_emitters", "Shield emitters"))
LAMP_CELLS = (("pwr", "Power"), ("wpn", "Weapons"), ("thr", "Thrusters"), ("shld", "Shields"), ("cool", "Cooling"),
              ("qdrv", "Quantum drive"), ("radr", "Radar"), ("prox", "Proximity"), ("hit", "Hit"), ("misl", "Missile"))
ASSIST_CELLS = (("coupled", "Coupled"), ("esp", "ESP"), ("gravity_compensation", "Gravity compensation"), ("g_safe", "G-safe"),
                ("cruise", "Cruise control"), ("speed_limiter", "Speed limiter"), ("proximity_assist", "Proximity assist"),
                ("proximity_assist_landing", "Proximity (landing)"), ("stability", "Stability assist"),
                ("ifcs_core", "IFCS core"), ("wind_compensation", "Wind compensation"), ("command_behaviour", "Control surfaces"))
# The two assists the rig switches (js2 16 and js2 13) show the pilot's switch, here and on the band: `can`, the stream's
# `.enabled`, went off, on and off again within a second of each of three presses of each [seen, Dec 19, 2026, the recording
# of 2:07 PM; T1083], though the SDK's comment on it says "installed and can be toggled". `on`, `.active`, is whether the
# assist is acting now: G-safe's goes off in a quantum jump, in a boost and with the engines off, and the limiter's is on
# through a jump with the switch off [seen, the same day].
# No assist is ever said to be "not installed" (T1084): `.enabled` was False for Coupled for one second in flight [seen, Dec
# 19, 10:47 AM, the Golem], so False does not say it. The other ten show `on` alone.
SWITCHED_ASSISTS = ("g_safe", "speed_limiter")
FLIGHT_SETTING_CELLS = (("spacebrake_boost", "Spacebrake uses boost"), ("g_safe_off_by_boost", "G-safe off in boost"),
                        ("hud_scm", "Advanced HUD in SCM"), ("hud_nav", "Advanced HUD in NAV"), ("hud_labels", "HUD labels"),
                        ("course_prediction", "Course prediction"))
WEAPON_SETTING_CELLS = (("gimbals_locked", "Gimbals locked"), ("staggered_fire", "Staggered fire"),
                        ("precision_lines", "Precision lines"), ("single_pips", "Single pip"), ("lag_pips", "Lag pips"),
                        ("fading_pips", "Fading pips"), ("magnified_ui", "Magnified weapon view"),
                        ("fallback_convergence", "Fallback convergence"))
WEAPON_LAMPS = (("powered", "Power"), ("ready", "Ready"), ("in_preset", "Preset"))
MAX_WEAPON_CELLS = 8
# The words: the model's word -> the page's.
DOOR_WORDS = {"open": "Open", "closed": "Closed"}
TYPE_WORDS = {"SPACESHIP": "Spaceship", "GROUND": "Ground vehicle", "GRAVLEV": "Gravlev", "BOAT": "Boat"}
TRANSFORM_WORDS = {"in": "Retracted", "out": "Deployed", "moving": "Moving"}
LOCO_WORDS = {"foot": "On foot", "eva": "EVA", "seated": "Seated"}
ROLE_WORDS = {"pilot": "Pilot", "gunner": "Gunner", "crew": "Crew"}
OPERATOR_FULL = {"GUN": "Guns", "MSL": "Missiles", "SCN": "Scanning", "MINE": "Mining", "SALV": "Salvage",
                 "QTM": "Quantum navigation", "TUR": "Turret", "REFUEL": "Refuel", "INACTIVE": "Inactive"}
GAME_STATE_WORDS = {"front_end": "Main menu", "loading": "Loading", "in_game": "In game"}
EVENT_WORDS = {"spawn": "Spawned", "dead": "Died", "enter_seat": "Entered a seat", "leave_seat": "Left a seat",
               "respawn": "Respawned", "downed": "Downed"}
# A toned cell's mark word (PG-1: a color needs its shape and a word), (warn, bad): the body temperature's is the
# side it crossed, at either level. Intoxication's own word is its mark, and the missile's is its lamp's.
LIMIT_MARKS = {**dict.fromkeys(("oxygen", "health", "hunger", "thirst", "fuel_h2", "fuel_qt"), ("LOW", "VERY LOW")),
               "radiation": ("HIGH", "VERY HIGH"), "intoxication": (None, None), "missile": (None, None)}
NO_MODEL_NOTE = "No readings from the game"
NO_SHIP_NOTES = {"foot": "No ship: you are on foot", "eva": "No ship: you are in EVA"}     # else "No ship"
NO_ME_NOTE = "No reading of you yet"
DEBUG_OFF_NOTE = "The game's Debug Info option is off"
NO_FORCE_FEEDBACK = "Not sent by the game yet"


def _ex(ctx):
    """The stream's model when it has stage EM's keys (readouts._stage_e always gives the key `stream`), else
    None. Every key of stage EV hangs on it (R-E10)."""
    m = ctx.f.readouts
    return m if isinstance(m, dict) and "stream" in m else None


def _of(node, key):
    """`node[key]` when it is a dict, else {}: a block of the model whose message may be absent."""
    v = node.get(key) if isinstance(node, dict) else None
    return v if isinstance(v, dict) else {}


def _limit_tone(wid, model):
    """(tone, mark) of the reading the warning `wid` of readouts.LIMITS watches, on its value now, with no memory:
    the one table the alerts are worked out from (R-E9), so a cell and its alert cannot disagree."""
    limit = next(lim for lim in readoutslib.LIMITS if lim.id == wid)
    tone = readoutslib.level(model, limit)
    if tone is None:
        return None, None
    if wid == "body_temp":
        v = model["vitals"]["body_temp_c"]
        return tone, "COLD" if v < (limit.low[0] + limit.high[0]) / 2 else "HOT"
    return tone, LIMIT_MARKS[wid][readoutslib.LEVELS.index(tone)]


def _stats_tone(name, value, limits, game=None):
    """(tone, mark) as the stats panel judges `value` for its row `name` (sysstats._judged, with its own two words),
    by `limits`, its pairs (`Ctx.stats_limits`; None: the recommended ones). None for the server's rows in the menu and
    while loading (`game`, the model's), where no server is joined and the panel draws a dash."""
    if value is None or (isinstance(game, dict) and game.get("state") in statslib.MENU_STATES):
        return None, None
    tone, mark = statslib._judged(name, value, limits, None, {}, {})
    return (tone, mark) if tone in ("warn", "bad") else (None, None)


def _sx(key, title, tier, cells):
    return {"key": key, "title": title, "tier": tier, "cells": cells}


def _c_figure(k, label, text, tone=None, mark=None):
    return {"k": k, "label": label, "kind": "figure", "text": text, "tone": tone, "mark": mark}


def _c_gauge(k, label, text, fill, tone=None, mark=None):
    """`fill` None: not known, the text alone."""
    return {"k": k, "label": label, "kind": "gauge", "text": text, "fill": fill, "tone": tone, "mark": mark}


def _c_text(k, label, text, tone=None):
    return {"k": k, "label": label, "kind": "text", "text": text, "tone": tone}


def _lit(on):
    return "on" if on is True else "off" if on is False else "unknown"


def _c_lamp(k, label, on, words=("ON", "OFF")):
    """A lamp from a flag: lit, dark or not known (no flag: no word either)."""
    state = _lit(on)
    text = {"on": words[0], "off": words[1]}.get(state)
    return {"k": k, "label": label, "kind": "lamp", "state": state, "text": text, "tone": None}


def _share(now, top):
    """`now` of `top` as a fill, 0 to 1; None without both, or with a `top` of 0."""
    if not _number(now) or not _number(top) or top <= 0:
        return None
    return round(min(1.0, max(0.0, now / top)), 4)


def _sx_flight(ex):
    f = ex.get("flight")
    if not isinstance(f, dict):
        return None
    cig, boost = _of(ex, "cig"), _of(f, "boost")
    tone, mark = ("bad", "CRITICAL") if boost.get("critical") is True else \
        (None, "ENGAGED" if boost.get("engaged") is True else None)
    return _sx("flight", "Flight", 1, [
        *(_c_figure(k, label, cig.get(fid)) for k, label, fid in FLIGHT_TOP),
        _c_lamp("landed", "Landed", f.get("landed"), ("LANDED", "IN FLIGHT")),
        *(_c_figure(k, label, cig.get(fid)) for k, label, fid in FLIGHT_FORCES),
        _c_gauge("boost", "Boost", _pct(boost.get("reserves")), boost.get("reserves"), tone, mark),
        _c_gauge("boost_out", "Boost output", _pct(boost.get("output")), boost.get("output"))])


def _sx_doors(ex):
    """Open or closed only. The stream's lock state is never shown (Dec 19): it stands still per ship (UNLOCKED on the
    M80, M60 and Pisces, LOCKED on the Golem), through toggle A's lock at 4:59:02 PM too [seen], while the user's doors
    and ports were locked [told]. The recorder still keeps it; show it again only once a recording has it change."""
    d = _of(ex, "systems").get("doors")
    if not isinstance(d, dict):
        return None
    tone = "warn" if _of(ex, "flight").get("landed") is False else None
    return _sx("doors", "Doors", 1, [
        _c_text("open", "Doors", DOOR_WORDS.get(d.get("open")), tone if d.get("open") == "open" else None)])


def _sx_ship(ex):
    sh, me = ex.get("ship"), _of(ex, "me")
    if not isinstance(sh, dict):
        return None
    cells = [_c_text("type", "Type", TYPE_WORDS.get(sh.get("type")))]
    moved = TRANSFORM_WORDS.get(_of(ex, "flight").get("transformation"))
    if moved is not None:                              # only when sent: most ships have none
        cells.append(_c_text("transformation", "Transformation", moved))
    if me.get("turret") is True:
        cells.append(_c_lamp("turret_lamp", "Turret light amplification", me.get("turret_lamp")))
    return _sx("ship", "Ship", 1, cells)


def _sx_power(ex):
    p = _of(ex, "systems").get("power")
    if not isinstance(p, dict):
        return None
    return _sx("power", "Power", 2, [_c_lamp(k, label, p.get(k)) for k, label in POWER_CELLS])


def _sx_lamps(ex):
    """The ten warning lamps: lit for a minor or a major state, whose flashing is in CIG's word alone (PG-3)."""
    lamps, cig = _of(ex, "systems").get("lamps"), _of(ex, "cig")
    if not isinstance(lamps, dict):
        return None
    cells = []
    for k, label in LAMP_CELLS:
        word = lamps.get(k) or ""
        tone = "bad" if word.startswith("major") else "warn" if word.startswith("minor") else None
        cells.append({"k": k, "label": label, "kind": "lamp", "state": "on" if tone else "off" if word else "unknown",
                      "text": cig.get("ann_" + k) if word else None, "tone": tone})
    return _sx("lamps", "Warning lamps", 2, cells)


def _sx_assists(ex):
    """Never toned: an assist that is off is a state (fact 7). Lit: in effect now; the two of SWITCHED_ASSISTS read
    their switch, as the band's lamps do."""
    a = ex.get("assists")
    if not isinstance(a, dict):
        return None
    return _sx("assists", "Assists", 2, [
        _c_lamp(k, label, _of(a, k).get("can" if k in SWITCHED_ASSISTS else "on")) for k, label in ASSIST_CELLS])


def _weapon_label(ref, cls):
    """A weapon's name: the game's with its size, when the reference tables have the class (`RefData.ship_weapon`,
    T1053), else the class in words, "KLWE LaserRepeater S1"; "Weapon" for one with no class."""
    if not isinstance(cls, str):
        return "Weapon"
    look = getattr(ref, "ship_weapon", None)
    row = _guard(lambda: look(cls)) if callable(look) else None
    name, size = (row.get("name"), row.get("size")) if isinstance(row, dict) else (None, None)
    if not isinstance(name, str) or not name:
        return cls.replace("_", " ")
    return "%s S%d" % (name, size) if isinstance(size, int) and not isinstance(size, bool) and size > 0 else name


def _sx_weapons(ex, ref=None):
    """`more`: the weapons without a cell. The preset's name is a text the game sent (R-E5)."""
    w = ex.get("weapons")
    if not isinstance(w, dict):
        return None
    items = w.get("list") or []
    preset = _fx_texts(ex).get("preset") or ("Preset %d" % w["preset"] if w.get("preset") is not None else None)
    cells = [_c_text("preset", "Preset", preset), _c_figure("ready", "Ready", "%d of %d" % (w["ready"], w["total"]))]
    cells += [{"k": "w%d" % i, "label": _weapon_label(ref, x.get("class")), "kind": "weapon",
               "lamps": [{"label": label, "state": _lit(x.get(key))} for key, label in WEAPON_LAMPS]}
              for i, x in enumerate(items[:MAX_WEAPON_CELLS])]
    return dict(_sx("weapons", "Weapons", 2, cells), more=max(0, len(items) - MAX_WEAPON_CELLS) + w.get("more", 0))


def _sx_settings(ex):
    """The flight settings' six (the assists' message) and the weapons' eight; those of an absent message are left
    out."""
    a, w = ex.get("assists"), _of(ex, "weapons").get("settings")
    cells = [_c_lamp(k, label, a.get(k)) for k, label in FLIGHT_SETTING_CELLS] if isinstance(a, dict) else []
    if isinstance(w, dict):
        cells += [_c_lamp(k, label, w.get(k)) for k, label in WEAPON_SETTING_CELLS]
    return _sx("settings", "Settings", 3, cells) if cells else None


def _sx_vitals(ex):
    v, cig = ex.get("vitals"), _of(ex, "cig")
    if not isinstance(v, dict):
        return None
    cells = [_c_gauge(k, label, cig.get(k), _share(_of(v, k).get("now"), _of(v, k).get("max")), *_limit_tone(k, ex))
             for k, label in VITAL_GAUGES]
    return _sx("vitals", "Vitals", 1, cells + [
        _c_figure("body_temp", "Body temp", cig.get("body_temp"), *_limit_tone("body_temp", ex)),
        _c_figure("heart_rate", "Heart rate", cig.get("heart_rate")),
        _c_text("intoxication", "Intoxication", cig.get("intoxication"), _limit_tone("intoxication", ex)[0])])


def _sx_surroundings(ex):
    cig = _of(ex, "cig")
    if not isinstance(ex.get("surroundings"), dict):
        return None
    return _sx("surroundings", "Surroundings", 1, [
        _c_text("air", "Air", cig.get("breathable")),
        *(_c_figure(k, label, cig.get(fid)) for k, label, fid in AIR_FIGURES),
        _c_figure("radiation", "Radiation", cig.get("ambient_radiation"), *_limit_tone("radiation", ex)),
        _c_figure("gravity", "Gravity", cig.get("gravity"))])


def _sx_seat(ex, rig=None):
    """Role and Operator mode only while seated: CIG sets the operator mode only then. It is the MODE cell's (`rig`,
    stage M2), else the stream's own word; the rule's "?" is not known."""
    me = ex.get("me")
    if not isinstance(me, dict):
        return None
    cells = [_c_text("state", "State", LOCO_WORDS.get(me.get("locomotion")))]
    if me.get("locomotion") == "seated":
        op = rig.get("operator") if isinstance(rig, dict) else None
        op = op if op is not None else _of(_of(ex, "ship"), "operator").get("word")
        cells += [_c_text("role", "Role", ROLE_WORDS.get(me.get("role"))),
                  _c_text("operator", "Operator mode", OPERATOR_FULL.get(op) if isinstance(op, str) else None)]
    crime = (_law_marks({"crime": ex.get("crime")}, "CrimeStat") or {}).get("crime") or {}
    return _sx("seat", "Seat", 2, cells + [
        _c_lamp("armistice", "Armistice", ex.get("armistice")),
        _c_figure("crime", "CrimeStat", _figure(ex.get("crime"), readoutslib.MAX_CRIME), crime.get("tone"))])


def _sx_client(ex, limits=None):
    """The game's own figures of this PC (its Debug Info option), then its state, its mode's id and its menu; the
    cells of an absent message are left out."""
    d, g, cig = ex.get("debug"), ex.get("game"), _of(ex, "cig")
    cells = []
    if isinstance(d, dict):
        used, top = d.get("vram_used_mb"), d.get("vram_budget_mb")
        fill = _share(used, top)
        vram = _c_gauge("vram", "Video memory", cig.get("vram"), fill,
                        *_stats_tone("vram", None if fill is None else 100.0 * used / top, limits))
        vram["of"] = None if fill is None else "of {:,} MB".format(top)
        cells = [_c_figure(k, label, cig.get(fid)) for k, label, fid in CLIENT_FIGURES] + [
            vram, _c_figure("universe", "Universe clock", _utc_clock(d.get("universe_ms")))]
    if isinstance(g, dict):
        cells += [_c_text("state", "State", GAME_STATE_WORDS.get(g.get("state"))), _c_text("mode", "Mode", g.get("mode")),
                  _c_lamp("menu", "Pause menu", g.get("menu"), ("OPEN", "CLOSED"))]
    return _sx("client", "Client", 1, cells) if cells else None


def _sx_network(ex, limits=None):
    d, cig, game = _of(ex, "debug"), _of(ex, "cig"), ex.get("game")
    ping, loss, received, sent = (d.get(k) for k in ("ping_ms", "loss_pct", "net_in_bps", "net_out_bps"))
    if ping is loss is received is sent is None:       # its message is absent (in the menu, or the option is off)
        return None
    return _sx("network", "Network", 2, [
        _c_figure("ping", "Ping", cig.get("ping"),         # judged on the number the stats panel shows, as it does
                  *_stats_tone("ping", None if ping is None else statslib._half_up(ping), limits, game)),
        _c_figure("loss", "Packet loss", cig.get("packet_loss"),
                  *_stats_tone("loss", None if loss is None else statslib._loss_shown(loss), limits, game)),
        _c_figure("received", "Received", _rate(received)), _c_figure("sent", "Sent", _rate(sent))])


def _sx_server(ex, limits=None):
    d = _of(ex, "debug")
    fps, low, top, hitches = (d.get(k) for k in ("server_fps", "server_min_ms", "server_max_ms", "server_hitches"))
    if fps is low is top is hitches is None:
        return None
    return _sx("server", "Server", 2, [
        _c_figure("fps", "Frame rate", _of(ex, "cig").get("server_fps"),
                  *_stats_tone("server_fps", None if fps is None else statslib._half_up(fps), limits, ex.get("game"))),
        _c_figure("min_ms", "Shortest frame", _ms_text(low)), _c_figure("max_ms", "Longest frame", _ms_text(top)),
        _c_figure("hitches", "Hitches", _figure(hitches, readoutslib.MAX_HITCHES))])


def _sx_stream(ex, tz=None):
    s = _of(ex, "stream")
    events, ff, at = _of(s, "events"), s.get("force_feedback") or 0, s.get("game_time_ms")
    seen = ["%s %s" % (word, "{:,}".format(events[k])) for k, word in EVENT_WORDS.items() if events.get(k)]
    return _sx("stream", "Stream", 2, [
        _c_figure("sequence", "Game frame", _figure(s.get("sequence"), readoutslib.MAX_WHOLE)),
        _c_figure("clock", "Game clock", clock(at / 1000, tz) if _last_t(at) else None),
        _c_text("last_event", "Last event", EVENT_WORDS.get(s.get("last_event"), "None yet")),
        _c_text("force_feedback", "Force feedback",
                "Sent: {:,} sample{}".format(ff, "" if ff == 1 else "s") if ff else NO_FORCE_FEEDBACK),
        _c_text("events", "Events", " · ".join(seen) or "None yet")])


def _rate(bps):
    """Bits a second as "850 kb/s", from 1,000 kb/s "1.2 Mb/s"; "0 kb/s" only for none at all."""
    if not _number(bps) or bps < 0:
        return None
    kb = max(1 if bps else 0, int(bps / 1000 + 0.5))
    return "%d kb/s" % kb if kb < 1000 else "{:,.1f} Mb/s".format(bps / 1e6)


def _ms_text(v):
    """Milliseconds: one decimal under 100, whole from there ("38.2 ms", "1,240 ms")."""
    if not _number(v):
        return None
    return "%.1f ms" % v if round(v, 1) < 100 else "{:,} ms".format(int(v + 0.5))


def _utc_clock(ms):
    """The time of day in UTC of the game's universe clock, "2:14:07 PM". Its date is not shown: it reads a year of
    its own [verify, plan T1049 fact 7]. 0 is proto3's "not sent"."""
    if not isinstance(ms, int) or isinstance(ms, bool) or ms <= 0:
        return None
    s = ms // 1000 % 86400
    return "%d:%02d:%02d %s" % ((s // 3600 + 11) % 12 + 1, s // 60 % 60, s % 60, "AM" if s < 43200 else "PM")


def _section(ctx, ex, key):
    """One section by its key, in a guard of its own: a fault costs that section."""
    make = {"flight": _sx_flight, "doors": _sx_doors, "ship": _sx_ship, "power": _sx_power, "lamps": _sx_lamps,
            "assists": _sx_assists, "weapons": lambda x: _sx_weapons(x, ctx.ref), "settings": _sx_settings,
            "vitals": _sx_vitals, "surroundings": _sx_surroundings, "seat": lambda x: _sx_seat(x, ctx.rig),
            "client": lambda x: _sx_client(x, ctx.stats_limits), "network": lambda x: _sx_network(x, ctx.stats_limits),
            "server": lambda x: _sx_server(x, ctx.stats_limits), "stream": lambda x: _sx_stream(x, ctx.tz)}[key]
    return _guard(lambda: make(ex))


def _sections(ctx, ex, keys):
    return [s for s in (_section(ctx, ex, k) for k in keys) if s is not None]


def _status(name, ex, sections=(), title=None, sub=None, note=None):
    return {"view": name, "status": {"page": name, "title": title, "sub": sub, "stale": ex is not None and ex.get("stale") is True,
                                     "note": note if ex is not None else NO_MODEL_NOTE, "sections": list(sections)}}


def ship_status(ctx):
    """The Ship page (plan T1049 7.1). `title` and the maker in `sub` are texts the game sent (R-E5); without them
    the ships table's name, and no maker."""
    ex = _ex(ctx)
    if ex is None:
        return _status("ship", None)
    if not isinstance(ex.get("ship"), dict):
        return _status("ship", ex, note=NO_SHIP_NOTES.get(_of(ex, "me").get("locomotion"), "No ship"))
    texts, landed = _fx_texts(ex), _of(ex, "flight").get("landed")
    sub = [texts.get("maker"), TYPE_WORDS.get(ex["ship"].get("type")), {True: "Landed", False: "In flight"}.get(landed)]
    return _status("ship", ex, _sections(ctx, ex, SHIP_SECTIONS),
                   title=texts.get("ship") or _guard(lambda: _seat_ship_name(ctx, _ship_name(ctx))),
                   sub=" · ".join(x for x in sub if x) or None)


def me_status(ctx):
    """The Me page (7.2)."""
    ex = _ex(ctx)
    if ex is None:
        return _status("me", None)
    me = ex.get("me")
    if not isinstance(me, dict):
        return _status("me", ex, note=NO_ME_NOTE)
    words = [LOCO_WORDS.get(me.get("locomotion")), ROLE_WORDS.get(me.get("role"))]
    return _status("me", ex, _sections(ctx, ex, ME_SECTIONS), title=" · ".join(x for x in words if x) or None)


def game_status(ctx):
    """The Game page (7.3)."""
    ex = _ex(ctx)
    if ex is None:
        return _status("game", None)
    return _status("game", ex, _sections(ctx, ex, GAME_SECTIONS), title=GAME_STATE_WORDS.get(_of(ex, "game").get("state")),
                   note=DEBUG_OFF_NOTE if ex.get("debug") is None else None)


def _free(ctx, view):
    """The sections at the foot of the live view `view` (plan T1049 5.5): in a seat Flight and Doors (Combat's four),
    on foot and in EVA Vitals and Surroundings, each the very section of its page; None when none is left."""
    ex = _ex(ctx)
    if isinstance(ex.get("flight"), dict):
        keys = FREE_SEAT_OF.get(view, FREE_SEAT)
    else:
        keys = FREE_FOOT if isinstance(ex.get("vitals"), dict) else ()
    made = _sections(ctx, ex, keys)
    return {"stale": ex.get("stale") is True, "sections": made} if made else None


def _with_free(ctx, made):
    """A live view's model with its key `free`: on FREE_VIEWS, and only from a model with stage EM's keys (R-E10)."""
    if made["view"] in FREE_VIEWS and _ex(ctx) is not None:
        made["free"] = _guard(lambda: _free(ctx, made["view"]))
    return made


# The band's two rows (plan T1049 5.3). IFCS_BAND: the lamps the IFCS row may draw, in order (`limit` since T1083).
IFCS_BAND = ("g_safe", "limit")
IFCS_LAMPS = {"g_safe": ("G-SAFE", "g_safe"), "limit": ("LIMIT", "speed_limiter")}     # the label, the assist


def _band_doors(ex):
    """The DOORS row: OPEN, amber only while the ship is not landed; None with no doors message and while closed. `text`
    None (the page's `?`): the state is not known. The lock state is not read (`_sx_doors`)."""
    d = _of(ex, "systems").get("doors")
    if not isinstance(d, dict) or d.get("open") == "closed":
        return None
    text = "OPEN" if d.get("open") == "open" else None
    return {"text": text, "tone": "warn" if text and _of(ex, "flight").get("landed") is False else None}


def _band_ifcs(ex):
    """The IFCS row's lamps: each assist of IFCS_BAND whose switch the stream sends, lit while it is on; None with none."""
    out = []
    for k in IFCS_BAND:
        label, name = IFCS_LAMPS[k]
        a = _of(_of(ex, "assists"), name)
        if a.get("can") is not None:
            out.append({"k": k, "label": label, "state": _lit(a.get("can"))})           # SWITCHED_ASSISTS
    return out or None


# ---------------------------------------------------------------------------- the views

def _with(made, **keys):
    """The keys a planet's ground adds to a model (T1075), each only when there is something to say: anywhere else the
    model is the one from before."""
    made.update({k: v for k, v in keys.items() if v})


def now_view(ctx):
    plan = ctx.plan
    obj = planlib.current_objective(plan)
    steps = []
    for o in (plan or {}).get("objectives") or []:
        st = "done" if o["status"] == "done" else ("now" if o is obj else "later")
        steps.append({"text": o["title"], "state": st})
    here = None
    if ctx.f.here:
        for r in (plan or {}).get("runs") or []:
            for g in r["legs"]:
                if ctx.f.here in leg_places(ctx.state, g) and g.get("do"):
                    here = {"place": ctx.names.place_name(ctx.f.here), "do": g["do"], "run": r["name"]}
                    break
            if here:
                break
    if here is None:
        here = _guard(lambda: _here_digest(ctx))         # PLAN T277 §4.5: the place's digest, no plan
    t = soonest_timer(ctx)
    loc = ctx.state.location
    made = {"view": "now",
            "next": (obj or {}).get("next_step"),
            "steps": steps[:8],
            "timer": t,
            "materials": materials_block(ctx),
            "here": here,
            "picked": _guard(lambda: _now_picked(ctx)),
            "contract": contract_block(ctx, leading_contract(ctx), compact=True),
            # stage AC2b: Combat's injury words while an injury stands, else None
            "health": _guard(lambda: injury_words(ctx.state)),
            # stage AC2a (ruling U125): the picked blueprints and their needs, else None
            "crafts": _guard(lambda: now_crafts(ctx)),
            "notes": list((plan or {}).get("notes") or []),
            "location": place_words(ctx, loc["code"]) if loc and loc["left"] is None else None}
    # T1075: the game's records on the place on a planet's ground; T1079: the services and shops of any other place
    _with(made, site=_guard(lambda: _site_here(ctx) or _services_here(ctx)))
    now = ctx.state.ground_now()
    if made["location"] and now and now["in_town"] and now["region"]:
        names = _ground_names(ctx, now)                      # T1081: by the name the star map shows, the town after it
        made["location"].update(name=names[0], region=", ".join(names[1:-1]))
    fx = _fx(ctx)
    if fx is not None:                    # stage BM (plan T1009 K5, K6): the SDK path alone
        made["tracked"] = _guard(lambda: tracked_block(ctx, fx))
        made["where"] = _guard(lambda: _where_on_ground(ctx, _where_now(fx)))
    return _with_free(ctx, made)


def _here_digest(ctx):
    """Now's `here` when the plan gives none (PLAN T277 §4.5): {"place", "from", "lines", "parts"} for
    the effective place, at most MAX_HERE lines from the makers of Travel's arrival list (the rocks
    there by its spot, the refinery and prices by the log's place), `parts` parallel to `lines`. None
    when the place is not known or nothing is known about it."""
    place = effective_place(ctx)
    if not place:
        return None
    lines, parts = _place_lines(ctx, place["spot"], ctx.f.here, MAX_HERE)
    if not lines:
        return None
    return {"place": _cut(place["name"], MAX_NAME_TEXT), "from": place["from"], "lines": lines, "parts": parts}


def _picked_text(ctx):
    """The picked ores in words, "Laranite 600+, Titanium", or None."""
    ores = ["%s %s+" % (o["ore"], o["min_quality"]) if o.get("min_quality") else o["ore"] for o in _picked_ores(ctx)]
    return _cut(", ".join(ores), MAX_LINE) if ores else None


def _now_picked(ctx):
    """Now's `picked` (PLAN T277 §4.5, round 5): {"asof", "ores", "place"}, what the dashboard works
    from: "4:05 PM", "Laranite 600+, Titanium", "Place: Lyria (picked 4:04 PM)", a part null when there
    is none; None when no ore is picked and no place pick stands."""
    ores = _picked_text(ctx)
    pp = _place_pick(ctx)
    place = None
    if pp:
        # The name is cut before the time is added, so the time always shows (review T340 S2).
        t = _picked_time(pp.get("text"))
        place = "Place: %s" % _cut(pp["name"], MAX_NAME_TEXT) + (" (picked %s)" % t if t else "")
    if not ores and not place:
        return None
    return {"asof": _picked_time(_picks(ctx).get("ores_text")) if ores else None, "ores": ores, "place": place}


def _leg_list(ctx):
    run = ctx.run
    if not run:
        return []
    done = set(ctx.progress["done"])
    out = []
    for g in run["legs"]:
        i = g["index"]
        st = "now" if i == ctx.progress["now"] else ("done" if i in done else "later")
        out.append({"place": g["to"], "why": g.get("do"), "state": st, "gm": number(g["gm"], 1) if g.get("gm") else None})
    return out


def _arrive_list(ctx, leg):
    """What to do on arrival: the leg's own list, else what its view needs first."""
    if leg is None:
        return []
    if leg.get("arrive"):
        return list(leg["arrive"])
    out = []
    view = leg.get("view")
    mode = {"mining": "mining", "salvage": "salvage", "combat": "combat"}.get(view)
    c = ctx.ref.controls(mode) if mode else None
    if c and c.get("knob"):
        out.append("Turn the mode knob to %s (%s)." % (view.capitalize(), c["knob"]))
    if view == "mining":
        targets = _targets(ctx)
        ref = ctx.ref.mining([t["ore"] for t in targets], _spot(ctx, leg))
        reads = ["%s reads %s" % (o["ore"], number(o["reads"][0]["scan"])) for o in ref["ores"] if o.get("reads")]
        if reads:
            out.append(", ".join(reads) + ".")
        takes = sorted({t["min_quality"] for t in targets if t.get("min_quality")})
        if takes:
            out.append("Take rocks at %s and up." % number(takes[0]))
    elif view == "refinery":
        if leg.get("refine"):
            out.append("Refine %s." % _and(leg["refine"]))
        if leg.get("leave"):
            out.append("Leave out %s." % _and(leg["leave"]))
    elif view == "selling":
        sell = [x["what"] for x in (ctx.plan or {}).get("sell") or [] if x.get("where")
                and ctx.names.find_place(x["where"]) in leg_places(ctx.state, leg)]
        if sell:
            out.append("Sell %s." % _and(sell))
    if leg.get("do") and not out:
        out.append(leg["do"])
    return out[:6]


def _and(words):
    words = list(words)
    if len(words) <= 1:
        return "".join(words)
    return ", ".join(words[:-1]) + " and " + words[-1]


def travel_view(ctx):
    q = ctx.f.jump or ctx.state.quantum
    leg = None
    if ctx.run and ctx.progress["heading"] is not None:
        leg = ctx.run["legs"][ctx.progress["heading"]]
    dest = None
    if q:
        n = ctx.names
        e = n.entry(q["target"])
        sub = []
        if leg and norm(leg["to"]) not in (norm(n.short(q["target"])), norm(n.name(q["target"]))):
            sub.append(leg["to"])
        elif e.get("body") and e.get("kind"):
            sub.append("%s near %s" % (e["kind"].capitalize(), e["body"]) if e["kind"] != "planet" else e["body"])
        if leg:
            sub.append("leg %d of %d" % (leg["index"] + 1, len(ctx.run["legs"])))
        dest = {"short": _capital(q["target"], ctx.state.jump_word(q, short=True)),
                "name": _capital(q["target"], ctx.state.jump_word(q)),
                "code": q["target"], "sub": " · ".join(sub) or None}       # T215: a parked ship's marker too
    arrive = _arrive_list(ctx, leg)
    arrive_from = "plan" if arrive else None
    arrive_parts = [None] * len(arrive)
    if not arrive and q:
        # No list from the plan (PLAN T277 §4.5): built from the destination, its own guard.
        lines, parts = _guard(lambda: _place_lines(ctx, _spot_of(ctx, q["target"])[0],
                                                   ctx.names.place(q["target"]), MAX_ARRIVE), ([], []))
        services = (GROUND_SERVICES.get(ctx.names.place(q["target"]))             # T1075
                    or _guard(lambda: shoplib.arrival_line(ctx.ref, ctx.names.place(q["target"]))))      # T1079
        if services:
            lines, parts = lines[:MAX_ARRIVE - 1] + [services], parts[:MAX_ARRIVE - 1] + [None]
        if lines:
            arrive, arrive_parts, arrive_from = lines, parts, "place"
    made = {"view": "travel",
            "dest": dest,
            "since_ms": ctx.ms(q["selected"]) if q else None,
            "since_text": "since %s" % ctx.when(q["selected"]) if q else None,
            "clock_label": "Since the target was set",
            "from": q.get("start") if q else None,
            "fuel": money(q["fuel"]) if q and q.get("fuel") is not None else None,
            "obstructed": bool(q and q.get("obstructed")),
            "run": ctx.run["name"] if ctx.run else None,
            "legs": _leg_list(ctx),
            "arrive": arrive,
            "arrive_parts": arrive_parts,
            "arrive_from": arrive_from,
            "timer": soonest_timer(ctx),
            "controls": controls(ctx, "travel"),
            # stage CG1a (ruling U104): the held cargo stops at the destination, its own guard
            "stops_there": _guard(lambda: _stops_there(ctx, q), []),
            # stage CG1b (ruling U109): what the destination pays and charges for the bought and picked goods
            "goods_there": _guard(lambda: _goods_there(ctx, q), []),
            # plan T943 TD3 (R-M6): the pinned run's step at the destination, its own guard
            "run_there": _guard(lambda: _run_there(ctx, q))}
    # T1075: with no target and no list, where the picked ores stand on the system's ground planet
    _with(made, go=_guard(lambda: _ground_go(ctx)) if not q and not arrive else None)
    fx = _fx(ctx)
    if fx is not None:                    # stage BM (plan T1009 K4): the SDK path alone
        made["qt"] = _guard(lambda: _qt(fx))
    return _with_free(ctx, made)


def _targets(ctx):
    """The run's target ores, each with the quality to take a rock at: its own, else the plan
    objective's material of the same name."""
    run = ctx.run
    targets = [dict(t) for t in (run or {}).get("targets") or []]
    obj = planlib.current_objective(ctx.plan)
    mats = {norm(m["name"]): m for m in (obj or {}).get("materials") or []}
    for t in targets:
        if t.get("min_quality") is None and norm(t["ore"]) in mats:
            t["min_quality"] = mats[norm(t["ore"])]["min_quality"]
    if not targets and mats:
        targets = [{"ore": m["name"], "min_quality": m["min_quality"], "skip_below": None} for m in mats.values()]
    return targets


def _spot(ctx, leg):
    if leg and leg.get("spot"):
        return leg["spot"]
    places = sorted(leg_places(ctx.state, leg)) if leg else []
    if not places and ctx.f.here:
        places = [ctx.f.here]
    for p in places:
        s = ctx.ref.mining_spot(p)
        if s:
            return s
    return None


_PICK_FROM_BLOCK = object()


def effective_place(ctx, pick=_PICK_FROM_BLOCK):
    """The place every view looks things up by (PLAN T277 §4.3), first that gives an ores.json spot:
    1 the current plan leg's `spot`, or its places ("plan"); 2 the place picked by hand while it
    stands ("pick"); 3 the log's place as a spot or a spot's field by name (`RefData.mining_spot`,
    "log"); 4 the log's place through the spot whose `places` list holds it (asteroid bases, "log");
    5 the log's place through its body, when that planet or moon is a spot ("body").

    `pick`: the standing place pick's spot key, or None (picks.block works it out); left out, it is
    the one the context's picks block shows. The log's place is `Facts.here` (a location not left).
    Returns {"spot", "name", "system", "from"} or None. A suggestion (`picks.last_seen`) is never a
    place: only a pick made from it is."""
    p = None
    if pick is _PICK_FROM_BLOCK:
        p = ctx.picks.get("place") if isinstance(ctx.picks, dict) else None
        pick = p["spot"] if isinstance(p, dict) and p.get("from") == "pick" else None
    ref = ctx.ref

    def found(spot, source):
        info = ref.spot_info(spot) if spot else None
        return {"spot": info["spot"], "name": info["name"], "system": info["system"],
                "from": source} if info else None

    leg = _current_leg(ctx)
    if leg:
        cands = ([leg["spot"]] if leg.get("spot") else []) + sorted(leg_places(ctx.state, leg))
        for c in cands:
            out = found(ref.mining_spot(c), "plan")
            if out:
                return out
    if pick:
        out = found(pick, "pick")
        if out:
            town = p.get("town") if isinstance(p, dict) and p.get("spot") == out["spot"] else None
            return dict(out, town=town) if town else out          # T1081: a town of the place, picked with it
    here = ctx.f.here
    if not here:
        return None
    out = found(ref.mining_spot(here), "log") or found(ref.spot_by_places(here), "log")
    if out:
        return out
    loc = ctx.state.location
    e = ctx.names.entry(loc["code"]) if loc else {}
    return found(ref.spot_by_body(e.get("body"), e.get("system")), "body")


def _current_leg(ctx):
    if not ctx.run:
        return None
    i = ctx.progress["at"]
    if i is None:
        i = ctx.progress["now"]
    return ctx.run["legs"][i] if i is not None else None


# The scan readings list on the Mining and Salvage views.
MAX_SCAN_ROWS = 40            # rows over all groups; past it the first in the list's order stay
MAX_SCAN_GROUPS = 4
MAX_SCAN_NAME = 40
MAX_SCAN_TITLE = 80
MAX_SCAN_FOOT = 240
MAX_SCAN_PAIRS = 3            # pairs of plan targets that read within 1% of each other, named in the key
TIMES = "×"              # the sign before a count: "×3"
SCAN_NOTE = "Spot not in the ore table: no list of readings, and look-alikes are unknown."
SCAN_NOTE_NO_TABLE = "The ore table is missing: no list of readings, and look-alikes are unknown."
SALVAGE_KIND_WORDS = {"hull piece": ("Hull piece", "Hull pieces"), "scrap": ("Scrap piece", "Scrap field")}


def _cut(text, n):
    text = text if isinstance(text, str) else ""
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


def _or_words(items):
    """['a', 'b', 'c'] -> 'a, b or c'."""
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " or " + items[-1]


def _bounded(groups):
    """At most MAX_SCAN_ROWS rows over the groups, the first in the list's own order; a group left
    with no row is not sent. (groups, how many rows were left out)."""
    left, more, out = MAX_SCAN_ROWS, 0, []
    for g in groups[:MAX_SCAN_GROUPS]:
        keep = g["rows"][:max(0, left)]
        more += len(g["rows"]) - len(keep)
        left -= len(keep)
        if keep:
            out.append({"label": g["label"], "rows": keep})
    for g in groups[MAX_SCAN_GROUPS:]:
        more += len(g["rows"])
    return out, more


def _scan_block(title, groups, foot=None):
    groups, more = _bounded(groups)
    if not groups:
        return None
    return {"title": _cut(title, MAX_SCAN_TITLE), "groups": groups, "more": more, "foot": foot}


def _mining_scan(ctx, spot, targets):
    """The Mining view's list: every reading of the spot's ship rocks, the targets (`targets`, the
    ore names the view shows as plan targets; empty for a spot's own ores) marked, and the readings
    a target row lists as its look-alikes here marked `near` within the same group."""
    s = ctx.ref.spot_scan(spot)
    if not s["spot_known"]:
        return None
    tset = {norm(o) for o in targets}
    groups, pairs = [], []
    for g in s["groups"]:
        alike = set()
        for r in g["rows"]:
            if norm(r["ore"]) in tset:
                alike.update((norm(a[0]), a[1]) for a in r["alike"])
        rows = []
        for r in g["rows"]:
            target = norm(r["ore"]) in tset
            rows.append({"scan": number(r["scan"]), "name": _cut(r["ore"], MAX_SCAN_NAME),
                         "count": "%s%d" % (TIMES, r["rocks"]), "target": target,
                         "near": not target and (norm(r["ore"]), r["scan"]) in alike})
            # Two targets that read alike: both keep the target's mark (a target row is never
            # `near`), and the key names the pair (the user's choice, 2026-12-01).
            if target and (norm(r["ore"]), r["scan"]) in alike:
                for t in g["rows"]:
                    if norm(t["ore"]) in tset and norm(t["ore"]) != norm(r["ore"]) and \
                            (norm(r["ore"]), r["scan"]) in {(norm(a[0]), a[1]) for a in t["alike"]}:
                        pair = "%s, %s" % tuple(_cut(x, MAX_SCAN_NAME) for x in sorted(
                            (t["ore"], r["ore"]), key=lambda o: next(i for i, x in enumerate(g["rows"]) if x["ore"] == o)))
                        if pair not in pairs:
                            pairs.append(pair)
        groups.append({"label": g["label"], "rows": rows})
    out = _scan_block("Readings at %s" % (s["name"] or spot), groups)
    if out:
        out["pairs"] = pairs[:MAX_SCAN_PAIRS]
    return out


def _salvage_signature(readings):
    """The one signature every hull piece and scrap row shares, or None."""
    sigs = {r["signature"] for r in readings if r["kind"] in ("hull piece", "scrap")}
    return next(iter(sigs)) if len(sigs) == 1 else None


def _mining_foot(ctx, spot):
    """What else reads at the spot and is not a ship rock: salvage (from salvage.json, the spot's own
    rows only) and the hand and ROC rocks' per-rock values. Null when no part applies; cut at a
    whole part."""
    parts = []
    sv = ctx.ref.salvage_scan(spot)
    if sv and sv["here"]:
        rows = sv["readings"]
        sig = _salvage_signature(rows)
        if sig:
            bits = []
            hull = sorted({(r["scan_min"], r["min"]) for r in rows if r["kind"] == "hull piece" and r["min"] == r["max"]})
            if hull:
                bits.append("%s is %s hull piece%s" % (_or_words(number(x[0]) for x in hull),
                                                       _or_words(str(x[1]) for x in hull),
                                                       "" if [x[1] for x in hull] == [1] else "s"))
            scrap = [r["scan_max"] for r in rows if r["kind"] == "scrap"]
            if scrap:
                bits.append("up to %s a scrap field" % number(max(scrap)))
            if bits:
                parts.append("salvage reads in %ss (%s)" % (number(sig), ", ".join(bits)))
        der = sorted({r["signature"] for r in rows if r["kind"] == "derelict"})
        if der:
            parts.append("%s a derelict" % _or_words(number(x) for x in der))
    s = ctx.ref.spot_scan(spot)
    if s["hand"]:
        parts.append("%s each hand deposit" % _or_words(number(x) for x in s["hand"]))
    if s["vehicle"]:
        parts.append("%s each ROC deposit" % _or_words(number(x) for x in s["vehicle"]))
    while parts:
        text = "Not ship rocks: %s." % ", ".join(parts)
        if len(text) <= MAX_SCAN_FOOT:
            return text
        parts.pop()
    return None


def _salvage_row(r):
    n, lo, hi = r["scan_min"], r["min"], r["max"]
    if r["kind"] == "derelict":
        return {"scan": number(n), "name": _cut("Derelict · %s" % (r["name"] or "unnamed"), MAX_SCAN_NAME),
                "count": None, "target": False, "near": False}
    word = _cut(r["kind"].capitalize(), MAX_SCAN_NAME)
    one, many = SALVAGE_KIND_WORDS.get(r["kind"], (word, word))
    if lo == hi:
        return {"scan": number(n), "name": one if lo == 1 else many, "count": "%s%d" % (TIMES, lo),
                "target": False, "near": False}
    return {"scan": "%s+" % number(n), "name": _cut("%s, up to %s" % (many, number(r["scan_max"])), MAX_SCAN_NAME),
            "count": "%s%d to %s%d" % (TIMES, lo, TIMES, hi), "target": False, "near": False}


def _salvage_scan(ctx, spot):
    """The Salvage view's list: what the records place at the spot, or at any field when the table
    does not have it. Null when the table is missing or holds no reading."""
    sv = ctx.ref.salvage_scan(spot)
    if not sv or not sv["readings"]:
        return None
    title = ("Scan readings at %s" % sv["name"] if sv["name"] else "Scan readings here") if sv["here"] \
        else "Scan readings · any field"
    foot = []
    sig = _salvage_signature(sv["readings"])
    if sig:
        foot.append("Every hull piece and scrap piece reads %s: reading ÷ %s = pieces." % (number(sig), number(sig)))
    if sv["cargo"]:
        foot.append("A lone %s can also be a cargo container." % number(sv["cargo"]))
    while foot and len(" ".join(foot)) > MAX_SCAN_FOOT:          # cut at a whole sentence
        foot.pop()
    out = _scan_block(title, [{"label": None, "rows": [_salvage_row(r) for r in sv["readings"]]}],
                      " ".join(foot) or None)
    if out:
        out["pairs"] = []
    return out


# -- the views without a plan (PLAN T277 §4.5, stage P3) ---------------------------------------
# Every line is a reference lookup, worded here with its date where the figure is crowd-reported
# (UEX prices, refinery reports), and absent when its table has nothing: no line from a guess.

MAX_FOUND = 3                 # a card's `found` entries; `found_more` counts the rest
MAX_ALIKE = 4                 # look-alikes named in `alike`
MAX_ARRIVE = 5                # Travel's `arrive` lines built from the destination
MAX_HERE = 4                  # Now's `here.lines`
MAX_ROCKS_NAMED = 6           # ores named on a "Rocks here: ..." line
MAX_PLACE_ROWS = 8            # Refinery's best bonuses here, Selling's best prices here
MAX_BEST = 3                  # Cargo's `best`
MAX_LINE = 160                # every worded line and text made here (a line of pieces loses whole pieces)
MAX_NAME_TEXT = 60            # a place's or an item's name inside a line
SCAN_NOTE_NO_PLACE = "Place not known: pick a place for the list of readings there."
SPOT_LINE = "Nothing picked: the ores of this place, the rarest first"
NEAR_LINE = "Nothing picked: the ores that stand here first"                     # T1075
MODE_CARD = {"ship": "Ship", "vehicle": "ROC", "hand": "Hand"}
TIER_DEPOSIT = {"vehicle": "ROC-mined", "hand": "Hand-mined"}
FLAT_NOTE = "flat price at any quality"      # the user's rule for low lots [user], not a game fact
PRICES_NOTE = "No price table on this PC: prices here and elsewhere are not known."   # Selling (round 5c)
SALVAGE_GOODS = ("Recycled Material Composite", "Construction Materials")


def _guard(fn, default=None):
    """A new part made in a guard of its own (PLAN T277 §4.5): a fault costs that part only."""
    try:
        return fn()
    except Exception:
        return default


def _day(d):
    """'2026-11-26' -> 'Nov 26'; None for anything that is not such a date (catalog.day)."""
    return catalog.day(d)


def _place_where(place):
    """PLAN T277 §4.3's words for where a place came from, made in the view's model: a place picked by
    hand "Lyria · place picked by hand", one through its body "Near Lyria"; None for the plan and the
    log (a view then words its head as it did before)."""
    if not place or not place.get("name"):
        return None
    name = _cut(place["name"], MAX_NAME_TEXT)
    if place.get("town"):
        name = "%s, %s" % (_near_town(place["town"]), name)
    if place.get("from") == "pick":
        return "%s · place picked by hand" % name
    if place.get("from") == "body":
        return "Near %s" % name
    return None


def _picked_time(text):
    """The time words of picks.block's "Picked 4:05 PM" (`ores_text`, a place pick's `text`), or None."""
    head = "Picked "
    return text[len(head):] if isinstance(text, str) and text.startswith(head) and len(text) > len(head) else None


def _picks(ctx):
    return ctx.picks if isinstance(ctx.picks, dict) else {}


def _picked_ores(ctx):
    """The picked ores the payload shows, [{"ore", "min_quality" (worded, or None)}], in the picked order."""
    return [o for o in _picks(ctx).get("ores") or [] if isinstance(o, dict) and isinstance(o.get("ore"), str)]


def _place_pick(ctx):
    """The standing place pick (the picks block's `place` when it came from a pick), or None."""
    p = _picks(ctx).get("place")
    return p if isinstance(p, dict) and p.get("from") == "pick" else None


def _share_word(share):
    return catalog.share_text(share)


def _place_short(ctx, place, fallback=None):
    """A place key's short name for a line (a price row's or a station's place): `catalog.place_text`,
    the catalog's own rule, so the text is cleaned of control, bidi and zero-width characters, within
    `catalog.PLACE_CHARS` (60, as MAX_NAME_TEXT), and a card and the catalog name a place alike
    (review T353 N1, T379). None when the names, `fallback` and the key all clean to nothing: the
    caller then words no place, never a bare "at"."""
    return catalog.place_text(ctx.names, place, fallback)


def _refined(ctx, ore):
    return (ctx.ref.ore_reading(ore) or {}).get("refined") or ore


def _dated_line(head, figures, n=MAX_LINE):
    """A line of several dated figures (PLAN T277 §4.5, round 5): `figures` are (text,
    date words). Each figure is dated when their dates differ, "Refinery: Laranite +3% (Oct 24),
    Titanium -2% (Nov 2)"; one date at the end only when every figure shares it and there are at most
    two, "Refinery: Laranite +3%, Titanium -2% (Oct 24)"; three or more always one by one. (line,
    parts): `parts` the pieces that joined give the line exactly, None for a line of one piece (a
    shared date makes one piece, so a cut never takes a date). Past `n` whole pieces are left out from
    the end. (None, None) with no figure."""
    figures = [f for f in figures if f[0] and f[1]]
    if not figures:
        return None, None
    if len(figures) <= 2 and len({d for _, d in figures}) == 1:
        line = head + ", ".join(f for f, _ in figures) + " (%s)" % figures[0][1]
        if len(line) <= n:
            return line, None
        figures = figures[:1]
    pieces = ["%s (%s)" % f for f in figures]
    parts = [head + pieces[0]] + [", " + p for p in pieces[1:]]
    while len(parts) > 1 and len("".join(parts)) > n:
        parts.pop()
    line = "".join(parts)
    if len(line) > n:
        return None, None
    return line, (parts if len(parts) > 1 else None)


def _spot_of(ctx, code):
    """A location code's ores.json spot by PLAN T277 §4.3's orders 3 to 5 (by name or field, through a
    spot's `places`, through its body): (spot, "log" or "body"), or (None, None)."""
    if not code:
        return None, None
    ref = ctx.ref
    place = ctx.names.place(code)
    s = (ref.mining_spot(place) or ref.spot_by_places(place)) if place else None
    if s:
        return s, "log"
    e = ctx.names.entry(code) or {}
    s = ref.spot_by_body(e.get("body"), e.get("system"))
    return (s, "body") if s else (None, None)


def _best_here(ctx, place, n):
    """The `n` ores with the best reported refinery bonus at a station's place: [(ore, bonus, date)],
    the best first, then by name."""
    out = []
    for ore in ctx.ref.ore_names():
        y = ctx.ref.yield_bonus(place, ore)
        if y and isinstance(y[0], (int, float)) and not isinstance(y[0], bool) and _day(y[1]):
            out.append((ore, y[0], y[1]))
    out.sort(key=lambda r: (-r[1], r[0]))
    return out[:n]


# T1074: a planet whose ores are listed by the ground they stand on (Nyx I). A town's shares are of the land within
# 15 km of it [game, ores.json]; what stands on loose rock or grass has no map, so it is never said to be missing.
GROUND_LEAST = 0.02                    # a ground with less of the land near a town than this is not named there


def _ground_here(ctx, spot):
    """The ground around the user at `spot`, or None (no ground list, or no town known): {"town", "in_town", "ground":
    {key: share}, "of": `RefData.spot_ground`}, `town` as `names.LocationNames.town` gives it. The town is the one picked
    by hand while that pick stands (T1081), else the one the log has the user in; outside one, the town whose sites the
    game loads around them (State.ground_now), said as such ("toward")."""
    g = ctx.ref.spot_ground(spot) if spot else None
    if g is None:
        return None
    p = ctx.picks.get("place") if isinstance(ctx.picks, dict) else None
    if isinstance(p, dict) and p.get("from") == "pick" and p.get("spot") == spot and p.get("town"):
        town, in_town = p["town"], False
    else:
        now = ctx.state.ground_now()
        if not now or not now["town"] or ctx.names.place(now["planet"]) != spot:
            return None
        town, in_town = ctx.names.town(now["town"]), now["in_town"]
    t = g["towns"].get(town["name"]) if town else None
    return {"town": town, "in_town": in_town, "ground": t["ground"], "of": g} if t else None


def _ore_ground(ctx, spot, ore, here):
    """Where an ore stands, for its card at a ground spot: near the town known, the largest of its grounds and its share
    there ("arid ground, 87% near Baltz's Main Site", "no arid ground near ..."), else `bestspots.ground_text`. The town
    by the name the star map shows alone (T1081): its own stands at the view's head, and the card has no room for both."""
    if not here:
        return bestspots.ground_text(ctx.ref, spot, ore, 2)
    grounds = here["of"]["grounds"]
    keys = [k for k in here["of"]["ores"].get(ore) or [] if grounds[k].get("kind") != "tag"]
    if not keys:
        return bestspots.ground_text(ctx.ref, spot, ore, 2)
    near = here["town"]["map"] or here["town"]["name"]
    best = max(keys, key=lambda k: (here["ground"].get(k, 0.0), k))
    share = here["ground"].get(best, 0.0)
    if share < GROUND_LEAST:
        return "no %s ground near %s" % (" or ".join(str(grounds[k].get("name")) for k in keys), near)
    return "%s ground, %d%% near %s" % (grounds[best].get("name"), round(share * 100), near)


def _near_town(town):
    """A town the user is near, in a line: "Baltz's Main Site (Rocky Hold)". Its site stands there whether the star map
    shows it or not, so a guess has no "?" here, and a town with no named site is its own name."""
    return "%s (%s)" % (town["map"], town["name"]) if town["map"] else town["name"]


def _stands_here(here, ore):
    """Does an ore's ground lie near the town known? True too for one with no mapped ground."""
    keys = here["of"]["ores"].get(ore) or []
    mapped = [k for k in keys if here["of"]["grounds"][k].get("kind") != "tag"]
    return not mapped or any(here["ground"].get(k, 0.0) >= GROUND_LEAST for k in mapped)


def _ground_block(ctx, spot, marked):
    """Mining's `ground`: {"title", "town": the town's own name where the title has its star-map name (T1081), "rows": [{"ground", "share", "ores": [{"name", "picked"}]}]}, each ground an ore
    stands on near the town known, the most of it first; None with no such town. A soil and the rock under it are two
    layers of the same land, so the shares of one town may add up to 200%."""
    here = _ground_here(ctx, spot)
    if here is None:
        return None
    want, rows = {norm(o) for o in marked}, []
    for k, share in sorted(here["ground"].items(), key=lambda x: (-x[1], x[0])):
        names = sorted(o for o, keys in here["of"]["ores"].items() if k in keys)
        if share >= GROUND_LEAST and names and k in here["of"]["grounds"]:
            rows.append({"ground": str(here["of"]["grounds"][k].get("name")), "share": "%d%%" % round(share * 100),
                         "ores": [{"name": o, "picked": norm(o) in want} for o in names]})
    if not rows:
        return None
    town = here["town"]
    made = {"title": "Ground near %s" % (town["map"] or town["name"]), "rows": rows}
    return dict(made, town=town["name"]) if town["map"] else made


# T1075: what no site of a planet has [game: T1068 read every site's tiles on Nyx I], so where to go for it
GROUND_SERVICES = {"nyx-i": "No ship services on the surface: refuel and claim at Levski"}
# [game, T1067: the rocks of Nyx I's own classes carry half the signature of the same ore's rocks elsewhere, one a spot]
ALONE_LINE = "each rock stands alone, half the usual number"
MAX_GROUND_TOWNS = 3                   # towns named that are good for all the picked ores, as far as they fit:
GROUND_LINE = 108                      # what one line of Travel's list holds in the portrait page


def _ground_lines(ctx, spot, ores):
    """Where the ores `ores` stand at a ground spot, a line each; None at any other spot. Near a town known, how much of
    its land is their ground ("Copper: arid ground, 87% near Baltz's Main Site"). From farther off, where to
    go, by the names the star map shows (T1081): the towns good for all of them ("For Copper and Torite: Spooner's
    Operations (Blackburn Range), arid 100%, granite 1 93%; ..."), then each ground's towns ("Copper on arid ground:
    Spooner's Operations (Blackburn Range), ..."), ores of one ground on one line."""
    g = ctx.ref.spot_ground(spot)
    if g is None:
        return None
    here = _ground_here(ctx, spot)
    if here:
        return ["%s: %s" % (o, _ore_ground(ctx, spot, o, here) or "does not stand here") for o in ores]
    by, gone = {}, []
    for o in ores:
        if g["ores"].get(o):
            by.setdefault(tuple(g["ores"][o]), []).append(o)
        else:
            gone.append(o)
    lines = []
    mapped = [o for o in ores if any(g["grounds"][k].get("kind") != "tag" for k in g["ores"].get(o) or ())]
    if len({tuple(g["ores"][o]) for o in mapped}) > 1:
        line = None
        for name, on in bestspots.ground_towns(ctx.ref, spot, mapped, GROUND_LEAST)[:MAX_GROUND_TOWNS]:
            town = "%s, %s" % (name, ", ".join("%s %d%%" % (n, round(s * 100)) for n, s in on))
            if line is None:
                line = "For %s: %s" % (_and(mapped) if len(mapped) < 4 else "all of them", town)
            elif len(line) + len(town) + 2 <= GROUND_LINE:
                line += "; " + town
        if line:
            lines.append(line)
    for names in by.values():
        text = bestspots.ground_text(ctx.ref, spot, names[0], 2)
        lines.append("%s %s%s" % (_and(names), "" if text.startswith("among ") else "on ", text))
    if gone:
        lines.append("%s: not on %s" % (_and(gone), (ctx.ref.spot_info(spot) or {}).get("name") or "this planet"))
    return lines


def _ground_go(ctx):
    """Travel's `go` with no destination set: {"at", "lines"}, where the picked ores stand on a planet of the system the
    user is in, listed by its ground (Nyx I, seen from Levski), and the services it lacks. None without such ores."""
    loc = ctx.state.location
    picked = [o["ore"] for o in _picked_ores(ctx)]
    if not picked or loc is None or loc["left"] is not None or ctx.state.ground_now():
        return None
    system = ctx.names.entry(loc["code"]).get("system")
    for spot in ctx.ref.ground_spots():
        info = ctx.ref.spot_info(spot) or {}
        g = ctx.ref.spot_ground(spot)
        if info.get("system") != system or not any(g["ores"].get(o) for o in picked):
            continue
        lines = [_cut(x, MAX_LINE) for x in _ground_lines(ctx, spot, picked)[:MAX_ARRIVE - 1]]
        return {"at": _cut(info.get("name"), MAX_NAME_TEXT),
                "lines": lines + [GROUND_SERVICES[spot]] if spot in GROUND_SERVICES else lines}
    return None


def _ground_names(ctx, now):
    """Where the user is on a planet's ground (`State.ground_now`), by the names the star map shows first (T1081): the
    site they jumped to ("Burchard's Main Site"), else in a town "Near <its main site>" (the log does not say which of
    its sites), then the town, the region and the planet, each once."""
    town = ctx.names.town(now["town"]) if now["in_town"] else None
    lead = ctx.names.name(now["at"]) if now["at"] else "Near %s" % town["map"] if town and town["map"] else None
    rest = [town["name"] if town else None] + [ctx.names.name(c) if c else None for c in (now["region"], now["planet"])]
    return [x for x in dict.fromkeys([lead] + rest) if x]


def _where_on_ground(ctx, where):
    """Now's `where` on a planet whose places the log tells better than the stream, which stops at the planet's name
    [seen, T1044]: the first of `_ground_names` as the name, the others under it. Any other place the stream names
    stands."""
    now = ctx.state.ground_now()
    if where is None or now is None or norm(where["name"]) != norm(ctx.names.name(now["planet"])):
        return where
    names = _ground_names(ctx, now)
    return dict(where, name=names[0], system=", ".join(names[1:]) or where["system"])


PAD_WORDS = (("S", "small"), ("M", "medium"), ("L", "large"), ("XL", "extra large"))
MAX_SITE_NAMES = 3


def _names_line(names, most=MAX_SITE_NAMES):
    names = list(names)
    return ", ".join(names[:most]) + (", +%d more" % (len(names) - most) if len(names) > most else "")


def _site_here(ctx):
    """Now's `site` on a planet's ground (T1075): {"at", "town", "rows": [{"k", "text"}]}, what the game's records hold
    about the town the log has the user in: `at` "At <the site they jumped to>", else "Near <its main site>" (the log does
    not say which of its sites), by the name the star map shows, and `town` the town's own name (T1081); a town with no
    named site is its own `at`. Who runs its sites and their standing
    reaction, where weapons are off, its pads and freight elevators; then the services the planet lacks. In no town the
    services alone; None off such a planet. "Hostile" is the records' word for a group's guards; how they act was not
    seen in play, and the line says so."""
    now = ctx.state.ground_now()
    if now is None:
        return None
    rows, name = [], None
    if now["in_town"]:
        name, e, sites = ctx.names.name(now["town"]), ctx.names.entry(now["town"]), ctx.names.sites(now["town"])
        n = len(sites)
        foes, good = [s for s in sites if s.get("stance") == "hostile"], [s for s in sites if s.get("stance") == "friendly"]
        who = list(dict.fromkeys(s.get("run_by") for s in foes if s.get("run_by")))
        if foes:
            rows.append({"k": "People", "text": "%shostile by default, not seen in play: %s" % (
                "%d sites friendly, %d " % (len(good), len(foes)) if good else "" if n == 1 else "All ", _names_line(who) or "?")})
        elif good:
            rows.append({"k": "People", "text": "Friendly: %s" % (_names_line(list(dict.fromkeys(
                s.get("run_by") for s in good if s.get("run_by")))) or "?")})
        elif sites:
            rows.append({"k": "People", "text": "Nobody"})
        off = [str(s.get("name")) for s in sites if s.get("armistice")]
        if sites:
            rows.append({"k": "Weapons", "text": "Allowed at every site" if not off else
                         "Off here" if len(off) == n else "Off at %s; allowed elsewhere" % _names_line(off)})
        pads = e.get("pads") if isinstance(e.get("pads"), dict) else {}
        known = [(w, pads[k]) for k, w in PAD_WORDS if pads.get(k)] + [
            ("of " + str(k), v) for k, v in pads.items() if k not in dict(PAD_WORDS)]
        lifts = [s for s in sites if s.get("freight")]
        land = [", ".join("%s %s" % (v, w) for w, v in known) if known else "None in the open",
                "%d freight elevator%s at %s" % (e["freight"], "" if e["freight"] == 1 else "s", _names_line(
                    [str(s.get("name")) for s in lifts]) or "?") if e.get("freight") else "no freight elevator"]
        rows.append({"k": "Pads", "text": " \u00b7 ".join(land)})
    planet = ctx.names.place(now["planet"])
    if planet in GROUND_SERVICES:
        rows.append({"k": "Services", "text": GROUND_SERVICES[planet]})
    if not rows:
        return None
    lead = _ground_names(ctx, now)[0]
    made = {"at": _cut("At %s" % lead if now["at"] and name else lead, MAX_NAME_TEXT),
            "rows": [dict(r, text=_cut(r["text"][:1].upper() + r["text"][1:], MAX_LINE)) for r in rows]}
    return dict(made, town=_cut(name, MAX_NAME_TEXT)) if name and lead != name else made


def _services_here(ctx):
    """Now's `site` at a place with services or shops (T1079; `shops.place_rows`): {"at", "src", "rows", "shops"}:
    Services, Beds, Trade, then its shops, a row a deck; `shops` is the place's key when the Shops table has shops there. None anywhere else."""
    here = ctx.f.here
    rows = shoplib.place_rows(ctx.ref, here) if here else None
    if not rows:
        return None
    made = {"at": _cut(ctx.names.place_name(here), MAX_NAME_TEXT), "src": "the game's files; what shops sell: UEX", "rows": rows}
    if shoplib.at_place(ctx.ref, here):
        made["shops"] = here
    return made


def _place_ores(ctx, spot):
    """The ores the Mining view shows at a spot with nothing picked and no plan (PLAN T277 §4.2 Q3,
    §4.5): every ore of the place, the rarest tier first, within one tier by name A to Z, the ROC and
    hand ores as ores with no tier (last). Also the order of "Rocks here" (round 5c, NP-R57)."""
    ship = ctx.ref.spot_ores(spot)
    others = [e[0] for e in ctx.ref.spot_mix(spot) if e[2] != "ship"]
    tier = {o: (ctx.ref.ore_reading(o) or {}).get("tier") for o in ship}
    here = _guard(lambda: _ground_here(ctx, spot))          # T1074: near a town, what its ground holds comes first
    return sorted(ship + others, key=lambda o: ((not _stands_here(here, o)) if here else False,) + tuple(
        [rarest_key(tier.get(o), o)]))


def _rocks_line(names):
    """"Rocks here: Quantainium, Bexalite, ... and 9 more" (round 5c, NP-R57): the first
    MAX_ROCKS_NAMED names, " and N more" for every name not named; a name is never cut: past MAX_LINE
    names leave from the end and are counted in N. None with no name."""
    shown = list(names[:MAX_ROCKS_NAMED])
    while shown:
        more = len(names) - len(shown)
        line = "Rocks here: %s" % ", ".join(shown) + (" and %d more" % more if more else "")
        if len(line) <= MAX_LINE:
            return line
        shown.pop()
    return None


def _place_lines(ctx, spot, place, n):
    """Lines about a place (Travel's arrival list, Now's digest; PLAN T277 §4.5): the rocks there (one
    line per picked ore, else "Rocks here" in the Mining view's order, `_place_ores`), the refinery
    bonuses there for the picked ores ("Refinery: "; else its three best, "Refinery best: "), each
    dated, and what a terminal there pays for the picked ores' refined goods, dated by the sell row's
    own date. `spot` an ores.json spot or None, `place` a station's place key or None. (lines, parts):
    parts parallel to lines, None for a line of one piece. At most `n`."""
    lines, parts = [], []
    picked = [o["ore"] for o in _picked_ores(ctx)]
    on_ground = _guard(lambda: _ground_lines(ctx, spot, picked)) if spot and picked else None      # T1075
    if on_ground:
        lines.extend(on_ground)
        parts.extend([None] * len(lines))
    elif spot:
        mix = {e[0]: e[1] for e in ctx.ref.spot_mix(spot)}
        if picked:
            for ore in picked:
                lines.append("%s: %s of rocks here" % (ore, _share_word(mix[ore])) if ore in mix
                             else "%s: not in this spot's rock mix" % ore)
        elif mix:
            line = _rocks_line(_place_ores(ctx, spot))
            if line:
                lines.append(line)
        parts.extend([None] * (len(lines) - len(parts)))
    if place:
        if picked:
            figs = []
            for ore in picked:
                y = ctx.ref.yield_bonus(place, ore)
                if y and isinstance(y[0], (int, float)) and not isinstance(y[0], bool):
                    figs.append(("%s %s" % (ore, signed_percent(y[0])), _day(y[1])))
        else:
            figs = [("%s %s" % (o, signed_percent(b)), _day(d)) for o, b, d in _best_here(ctx, place, 3)]
        line, pieces = _dated_line("Refinery: " if picked else "Refinery best: ", figs)
        if line:
            lines.append(line)
            parts.append(pieces)
        for ore in picked:
            what = _refined(ctx, ore)
            p = ctx.ref.price(what, place)
            if p and isinstance(p.get("sell"), (int, float)) and _day(p.get("sell_date")):
                lines.append("Buys %s at %s (%s)" % (_cut(what, MAX_NAME_TEXT), money(p["sell"]), _day(p["sell_date"])))
                parts.append(None)
    lines = [_cut(x, MAX_LINE) for x in lines[:n]]
    return lines, parts[:n]


def _card_found(ctx, ore, place, here):
    """A card's `found` and `found_more` (PLAN T277 §4.5): where else the ore spawns, from the one
    index (`RefData.ore_spots`, the larger share where a spot's mixes list it twice, NP-R52), the
    effective place's body first, then its system, then the rest, each by share (then by name), at most
    MAX_FOUND. Sent only when the ore is not in the place's mix or there is no place: else (None, 0)."""
    if place and here:
        return None, 0
    info = ctx.ref.spot_info(place["spot"]) if place else None
    body = (info or {}).get("body")
    system = (place or {}).get("system")
    rows = []
    for spot, share, _mode, _rock in ctx.ref.ore_spots(ore):
        if place and spot == place["spot"]:
            continue
        si = ctx.ref.spot_info(spot) or {}
        group = 0 if body and si.get("body") == body else (1 if system and si.get("system") == system else 2)
        rows.append((group, -share, str(si.get("name") or spot).casefold(), si.get("name") or spot, share))
    rows.sort()
    found = [{"name": _cut(r[3], MAX_NAME_TEXT), "share": _share_word(r[4])} for r in rows[:MAX_FOUND]]
    return found, max(0, len(rows) - len(found))


def _first_dated(ctx, what, system=None):
    """Where a good sells best by a price that can be shown: `catalog.first_dated`, the first dated
    entry of `RefData.best_prices` for it, in `system` (None: anywhere), or None. An undated price is
    never shown (NP-R16): a dated one below it is taken instead, as Cargo's `best` takes it, so a Mining
    card's `sell`, Selling's `best` and Salvage's `sell` agree with Cargo on any table, an undated top
    row included (round 5c, lead, Dec 5; Selling and Salvage since review T340 U1), and with the
    catalog's ore-row `sell`, which takes the same function (review T353 N2, T379)."""
    return catalog.first_dated(ctx.ref, what, system)


def _best_dated(ctx, what, system):
    """`_first_dated` in `system` when it has a dated price there, else anywhere (`system` None or
    empty: anywhere)."""
    return (_first_dated(ctx, what, system) if system else None) or _first_dated(ctx, what)


def _card_sell(ctx, ore, system):
    """A card's `sell`: where the ore's refined good sells best, in the effective place's system when
    it has a dated price there, else anywhere: {"price", "at", "date"}, or None (no price table, no
    dated price). Crowd-reported (UEX), so dated. The first dated entry of `RefData.best_prices`
    (`_best_dated`), as Cargo's `best` takes it, so the two agree on any table, an undated top row
    included (round 5c, lead, Dec 5)."""
    p = _best_dated(ctx, _refined(ctx, ore), system)
    if not p:
        return None
    return {"price": money(p["sell"]), "at": _place_short(ctx, p["place"]), "date": _day(p["date"])}


def _card_crafts(ctx, ore):
    """A card's `crafts` (PLAN T277 §4.10, round 5): `RefData.crafts(ore, card=True)` and three keys
    made here, the design's rows: `line` ("41 blueprints: ship components 22, ..."; "1 blueprint: ..."),
    `quality` (`stats` without its first word "Quality"; `stats` whole when it does not start so) and
    `most` (`top` without "Most: ", the same rule). Null with no crafting table or none for the ore."""
    c = ctx.ref.crafts(ore, card=True)
    if not isinstance(c, dict):
        return None
    word = "blueprint" if c.get("count") == "1" else "blueprints"
    line = "%s %s" % (c.get("count"), word) + (": %s" % c["kinds"] if c.get("kinds") else "")

    def without(text, head):
        if not isinstance(text, str):
            return None
        return text[len(head):] if text.startswith(head) and len(text) > len(head) else text
    return dict(c, line=_cut(line, MAX_LINE), quality=_cut(without(c.get("stats"), "Quality "), MAX_LINE) if c.get("stats") else None,
                most=_cut(without(c.get("top"), "Most: "), MAX_LINE) if c.get("top") else None)


def _ores_line(ctx, ores_from, alone=False, near=False):
    """Mining's `ores_line`, the line over the cards (PLAN T277 §4.5, round 5). `alone`: every reading is of one rock at
    a ground spot, said after it; `near`: a town is known, so its ground's ores lead (T1075)."""
    if alone:
        line = NEAR_LINE if near and ores_from == "spot" else _ores_line(ctx, ores_from)
        return _cut("%s \u00b7 %s" % (line, ALONE_LINE) if line else ALONE_LINE[:1].upper() + ALONE_LINE[1:], MAX_LINE)
    if ores_from == "picks":
        t = _picked_time(_picks(ctx).get("ores_text"))
        return "Your picks · %s" % t if t else "Your picks"
    if ores_from == "spot":
        return SPOT_LINE
    if ores_from == "plan":
        run = ctx.run
        if run and run.get("targets"):
            leg = _current_leg(ctx)
            if run.get("legs") and leg is not None:
                return _cut("Plan: %s, leg %d of %d" % (run["name"], leg["index"] + 1, len(run["legs"])), MAX_LINE)
            return _cut("Plan: %s" % run["name"], MAX_LINE)
        obj = planlib.current_objective(ctx.plan)
        if obj and obj.get("title"):
            return _cut("Plan: %s" % obj["title"], MAX_LINE)
        return _cut("Plan: %s" % run["name"], MAX_LINE) if run else "Plan"
    return None


def _rocks_text(n):
    return "%d rock%s" % (n, "" if n == 1 else "s")


def _alike_anywhere(ctx, ores):
    """`alike` with no place: the cards' ship ores' look-alikes anywhere (`RefData.ore_alikes`)."""
    items = []
    for ore in ores:
        for rocks, other, scan in ctx.ref.ore_alikes(ore):
            items.append("%s %s reads like %s at %s" % (other, number(scan), ore, _rocks_text(rocks)))
    if not items:
        return "None within 1% anywhere."
    return _cut("Within 1%% anywhere: %s." % "; ".join(items[:MAX_ALIKE]), MAX_LINE * 2)


def mining_view(ctx):
    leg = _current_leg(ctx)
    picks = _picks(ctx)
    showing = picks.get("showing") if picks else None
    # The place every lookup goes through (PLAN T277 §4.3); a spot the plan's leg names stays the view's
    # spot, as before, even one the ore table lacks (its scan note says so).
    place = effective_place(ctx)
    spot = leg["spot"] if leg and leg.get("spot") else (place["spot"] if place else _spot(ctx, leg))
    targets = _targets(ctx)
    picked = _picked_ores(ctx)
    if showing == "picks" and picked:
        # The picked ores, in the picked order, take and skip from each one's quality (worded already).
        ores_from = "picks"
        targets = [{"ore": o["ore"], "min_quality": o.get("min_quality"), "skip_below": None, "worded": True}
                   for o in picked]
    elif targets:
        ores_from = "plan"
    else:
        targets = []
        ores_from = None
        if spot:
            targets = [{"ore": o, "min_quality": None, "skip_below": None} for o in _place_ores(ctx, spot)]
            ores_from = "spot" if targets else None
    planned = ores_from == "plan"
    ref = ctx.ref.mining([t["ore"] for t in targets], spot)
    tmap = {norm(t["ore"]): t for t in targets}
    spot_name = ref["spot_name"] or (leg["to"] if leg else None)
    here_mix = {e[0] for e in ctx.ref.spot_mix(spot)} if spot else set()
    on_ground = _guard(lambda: ctx.ref.spot_ground(spot)) if spot else None       # T1074
    ground_here = _guard(lambda: _ground_here(ctx, spot)) if on_ground else None
    system = (place or {}).get("system")
    ores, alike = [], []
    for o in ref["ores"]:
        t = tmap.get(norm(o["ore"]), {})
        take = t.get("min_quality")
        skip = t.get("skip_below") if t.get("skip_below") is not None else take
        if t.get("worded"):
            take_text, skip_text = ("%s+" % take if take else None), (take or None)
        else:
            take_text = "%s+" % number(take) if take is not None else None
            skip_text = number(skip) if skip is not None else None
        reading = _guard(lambda: ctx.ref.ore_reading(o["ore"])) or {}
        mode = reading.get("mode")
        reads = []
        if mode in TIER_DEPOSIT:
            # A hand or ROC ore: one reading, each deposit's signature, no cluster figures (NP-R13).
            sig = reading.get("signature")
            if sig is not None:
                reads.append({"rocks": None, "rocks_text": "each deposit", "scan": number(sig),
                              "chance": None, "chance_text": None, "top": True})
            tier_text = TIER_DEPOSIT[mode]
        else:
            for i, r in enumerate(o.get("reads") or []):
                reads.append({"rocks": r["rocks"], "rocks_text": _rocks_text(r["rocks"]), "scan": number(r["scan"]),
                              "chance": r["chance"], "chance_text": catalog.share_text(r["chance"] or 0),
                              "top": i == 0})
                for a in r["alike_here"]:
                    alike.append({"ore": o["ore"], "alike": a["ore"], "scan": number(a["scan"]), "rocks": r["rocks"]})
            tier = o.get("tier")
            stands = _guard(lambda: _ore_ground(ctx, spot, o["ore"], ground_here)) if on_ground else None
            if stands:
                tier_text = _cut("%s · %s" % (tier, stands) if tier else stands, MAX_LINE)
            elif o.get("share") is not None:
                tier_text = "%s · %d%% of rocks here" % (tier, round(o["share"] * 100))
            elif ref["spot_known"]:
                tier_text = "%s · not in this spot's rock mix" % tier if tier else "Not in this spot's rock mix"
            else:
                tier_text = tier
        found, found_more = _guard(lambda: _card_found(ctx, o["ore"], place, o["ore"] in here_mix), (None, 0))
        ores.append({"name": o["ore"], "known": o.get("known", False), "tier_text": tier_text,
                     "take": take_text, "skip": skip_text, "reads": reads[:4],
                     "mode": MODE_CARD.get(mode),
                     "found": found, "found_more": found_more,
                     # T534: the best spots, at the card's own floor (800 with none), the place's
                     # system first; drawn whether or not the ore is in the place's mix.
                     "best_spots": _guard(lambda: bestspots.block(ctx.ref, o["ore"], t.get("min_quality"), system)),
                     "modules": _guard(lambda: modules.block(ctx.ref, o["ore"])),       # T544: mining modules
                     "sell": _guard(lambda: _card_sell(ctx, o["ore"], system)),
                     "crafts": _guard(lambda: _card_crafts(ctx, o["ore"]))})
    ship_names = [c["name"] for c in ores if c["mode"] not in ("ROC", "Hand")]
    if not ores:
        alike_text = None
    elif alike:
        alike_text = "Within 1%% here: %s." % "; ".join(
            "%s %s reads like %s at %s" % (a["alike"], a["scan"], a["ore"], _rocks_text(a["rocks"])) for a in alike[:4])
    elif ref["spot_known"]:
        alike_text = "None within 1%% at %s." % spot_name
    elif spot is None:
        alike_text = _guard(lambda: _alike_anywhere(ctx, ship_names))
    else:
        alike_text = "Spot not in the ore table: look-alikes unknown."
    # The scan readings list, its foot and its note, each made in a guard of its own: a fault in
    # one costs that part only, not the view (board replaces a model that raises). The marked rows:
    # the picked ores with picks showing, the plan's targets with the plan's.
    marked = [o["name"] for o in ores] if ores_from in ("picks", "plan") else []
    scan = scan_note = None
    try:
        scan = _mining_scan(ctx, spot, marked)
    except Exception:
        scan = None
    if scan:
        try:
            scan["foot"] = _mining_foot(ctx, spot)
        except Exception:
            scan["foot"] = None
        hit = any(r["target"] for g in scan["groups"] for r in g["rows"])
        scan["target_word"] = ("picked" if ores_from == "picks" else "plan target") if hit else None
    elif ores and spot is None:
        scan_note = SCAN_NOTE_NO_PLACE if ctx.ref.has_ores() else SCAN_NOTE_NO_TABLE
    elif ores and not ref["spot_known"]:
        scan_note = SCAN_NOTE if ctx.ref.has_ores() else SCAN_NOTE_NO_TABLE
    body = None
    if leg:
        e = {}
        for code in leg.get("codes") or []:
            e = ctx.names.entry(code)
            if e:
                break
        body = e.get("body")
    # §4.3's words only when the view shows the effective place's spot (round 5c): a leg's own spot
    # keeps the head of before, whatever pick stands.
    where = (_place_where(place) if place and spot == place["spot"] else None) or \
        ", ".join(x for x in (spot_name, body) if x)
    here = _here_name(ctx)
    if on_ground and here and place and place["from"] == "body" and spot == place["spot"]:
        now = ctx.state.ground_now()                         # T1074: the town and its region, not "Near Nyx I"
        where = ", ".join(_ground_names(ctx, now) if now else [here, spot_name] if here != spot_name else [here])
    if ctx.run:
        where = (where + " · " if where else "") + "plan: %s" % ctx.run["name"]
    made = {"view": "mining",
            "where": where or None,
            "spot": spot, "spot_known": ref["spot_known"],
            "ores_from": ores_from,
            "ores_line": _ores_line(ctx, ores_from, on_ground is not None and _one_rock(ores), ground_here is not None)
            if ores else None,
            "ores": ores,
            "goal": materials_block(ctx, [t["ore"] for t in targets]) if planned else (
                None if ores_from == "picks" else materials_block(ctx)),
            "alike": alike_text,
            "scan": scan,
            "scan_note": scan_note,
            "refine": _refine_rows(ctx, [o["name"] for o in ores], system),
            "contract": _contract_of_view(ctx, "mining"),
            "controls": controls(ctx, "mining")}
    _with(made, ground=ground_here and _guard(lambda: _ground_block(ctx, spot, marked)))
    return _with_free(ctx, made)


def _one_rock(ores):
    """Is every ship reading of the view's ores the number of one rock?"""
    reads = [r["rocks"] for o in ores for r in o["reads"] if r.get("chance") is not None]
    return bool(reads) and all(n == 1 for n in reads)


def _refine_rows(ctx, ores, system=None):
    """Where to refine each ore with the bonus: the plan's refinery legs first, else the best
    station the yield table knows, in `system` (the effective place's, PLAN T277 §4.5) when it has a
    report there, else anywhere."""
    if not ores:
        return None
    method = _method(ctx, None)
    legs = [g for g in (ctx.run or {}).get("legs") or [] if g.get("view") == "refinery"]
    rows = []
    for ore in ores:
        found = None
        for g in legs:
            if g.get("refine") and norm(ore) not in {norm(x) for x in g["refine"]}:
                continue
            for p in leg_places(ctx.state, g):
                y = ctx.ref.yield_bonus(p, ore)
                if y is not None:
                    found = (p, y[0], y[1])
                    break
            if found:
                break
        if found is None:
            b = (ctx.ref.best_refinery(ore, system=system) if system else None) or ctx.ref.best_refinery(ore)
            found = (b[0], b[2], b[3]) if b else None
        if found:
            rows.append({"ore": ore, "at": ctx.names.place_name(found[0]) or found[0],
                         "bonus": signed_percent(found[1]), "positive": found[1] > 0, "date": found[2]})
    return {"method": method["name"] if method else None, "rows": rows} if rows else None


def _method(ctx, leg):
    name = (leg or {}).get("method") or (ctx.plan or {}).get("refine_method") or "Pyrometric Chromalysis"
    m = ctx.ref.method(name)
    return m or {"name": name, "detail": None}


def _contract_of_view(ctx, view):
    return contract_block(ctx, own_contract(ctx, view))


def _salvage_hold(ctx, to_go):
    """Salvage's `hold`: the seated ship's grid and how many full holds the goal's SCU to go makes. None
    when `ship_info.cargo_scu` is not a finite number above 0 (`_grid_scu`, as Cargo's `grid` reads it):
    a bad figure costs the hold only, not Salvage (T537)."""
    grid = _grid_scu(ctx)
    if grid is None:
        return None
    sub = None
    if to_go:
        n = -(-to_go // grid)
        sub = "About %d full hold%s to go" % (n, "s" if n != 1 else "")
    return {"title": "%s hold" % ctx.f.ship_info["name"], "scu": scu(grid), "sub": sub}


def salvage_view(ctx):
    run = ctx.run if ctx.run and ctx.run.get("salvage") else None
    sv = (run or {}).get("salvage") or {}
    goal = sv.get("goal") or {}
    plan = ctx.plan or {}
    g = None
    if goal.get("name"):
        need, held = goal.get("need_scu"), goal.get("held_scu")
        to_go = round(need - held, 2) if need is not None and held is not None and need > held else None
        t = plan.get("updated_t")
        sub = []
        if held is not None:
            sub.append("Held as of %s" % ctx.when(t) if t else "Held as the plan says")
        if to_go:
            sub.append("%s SCU to go" % scu(to_go))
        g = {"title": "%s%s" % (goal["name"], " for %s" % goal["for"] if goal.get("for") else ""),
             "held": scu(held), "need": scu(need), "unit": "SCU",
             "fill": round(min(1.0, held / need), 3) if need and held is not None else None,
             "sub": " · ".join(sub) or None, "_to_go": to_go}
    hold = _guard(lambda: _salvage_hold(ctx, g["_to_go"] if g else None))    # T537: in a guard of its own
    if g:
        del g["_to_go"]
    sell = None
    if sv.get("sell_at"):
        place = ctx.names.find_place(sv["sell_at"])
        rows, dates = [], []
        for what, note in [(x, "keep for repairs" if goal.get("for") == "repairs" else "keep") for x in sv.get("keep") or []] + \
                [(x, "sell") for x in sv.get("sell") or []]:
            p = ctx.ref.price(what, place) if place else None
            if p and p["date"]:
                dates.append(p["date"])
            rows.append({"what": what, "note": note, "price": money(p["sell"]) if p and p["sell"] is not None else None})
        sell = {"title": "Sell at %s" % (ctx.names.place_name(place) if place else sv["sell_at"]), "rows": rows,
                "foot": "aUEC per SCU · UEX, %s" % _date_words(max(dates)) if dates else None}
    leg = _current_leg(ctx)
    # The scan list's spot and the head (PLAN T277 §4.3, round 5c, "A view's spot and its head";
    # NP-R43): the plan leg's own spot, else the effective place's, else none. `where` stays as before
    # but for a place picked by hand (always named, "Lyria · place picked by hand", also when the
    # salvage table has no list for it) and a place through its body when the table has that spot's
    # own list ("Near Yela").
    where = (leg or {}).get("to") or _here_name(ctx)
    if leg and leg.get("spot"):
        spot = leg["spot"]
    else:
        place = _guard(lambda: effective_place(ctx))
        spot = place["spot"] if place else None
        if place and place["from"] == "pick":
            where = _place_where(place) or where
        elif place and place["from"] == "body":
            listed = _guard(lambda: ctx.ref.salvage_scan(place["spot"]))
            if listed and listed.get("here"):
                where = _place_where(place) or where
    try:                                       # its own guard: a fault here costs the list only
        scan = _salvage_scan(ctx, spot)
    except Exception:
        scan = None
    if sell is None:
        sell = _guard(lambda: _salvage_sell(ctx))
    made = {"view": "salvage",
            "where": where,
            "goal": g, "hold": hold,
            "next": sv.get("next") or (leg or {}).get("do"),
            "scan": scan,
            "contract": _contract_of_view(ctx, "salvage"),
            "sell": sell,
            "controls": controls(ctx, "salvage")}
    return _with_free(ctx, made)


def _salvage_sell(ctx):
    """Salvage's `sell` when the plan gives none (PLAN T277 §4.5, round 5): Recycled Material
    Composite and Construction Materials, each at its best dated price in the effective place's system
    ("best in Stanton"), else anywhere ("best anywhere", also when the system has no dated price for
    either), the date before the place in each line. Each good's price is the first dated entry of
    `RefData.best_prices` (`_first_dated`, review T340 U1), as a Mining card's `sell` takes it. The
    three keys the view had stay, `rows` empty. None with no price table or no price."""
    if not ctx.ref.prices_available():
        return None
    system = (effective_place(ctx) or {}).get("system")

    def lines(sys_name):
        out = []
        for what in SALVAGE_GOODS:
            p = _first_dated(ctx, what, sys_name)
            if p:
                at = _place_short(ctx, p["place"])      # None: no place is worded, never a bare "at"
                out.append(_cut("%s %s (%s)%s" % (what, money(p["sell"]), _day(p["date"]),
                                                  " at %s" % at if at else ""), MAX_LINE))
        return out
    got = lines(system) if system else []
    asof = "best in %s" % _cut(system, MAX_NAME_TEXT) if got else "best anywhere"
    got = got or lines(None)
    if not got:
        return None
    return {"title": "Sell", "asof": asof, "lines": got, "rows": [], "foot": None}


def _date_words(d):
    """'2026-11-26' -> 'Nov 26' (a price row's date, already a calendar day)."""
    try:
        y, m, day = (int(x) for x in d.split("-"))
        return "%s %d" % (("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")[m - 1], day)
    except (ValueError, IndexError, AttributeError):
        return d


def _here_name(ctx):
    loc = ctx.state.location
    if loc and loc["left"] is None:
        return alone(ctx.state, loc["code"])
    if ctx.state.body:
        return "Near %s" % ctx.names.name(ctx.state.body["name"])
    return None


# ---------------------------------------------------------------------------- Combat (stage CB1)
# Rulings U85 to U90: what the game's records hold about the combat
# contract the view shows (`brief`), the picked families' cards while it shows none (`after`), the last
# ships destroyed and lost (`tally.recent`), the ship's stock fit (`ship.fit`) and the last crime
# (`law.crime`). Each is made in a guard of its own: a part that raises costs that part only.
MAX_EXPECT = 10             # `brief.expect`: 3 flags, the table's 6 groups and the people line (U86)
MAX_AFTER = 3               # `after` cards; `after_more` counts the rest (U89)
MAX_RECENT = 3              # `tally.recent` rows (U90)
MAX_FACTIONS = 3            # factions named on a line, A to Z, then "+N more" (U86)
BRIEF_CAPTION = "From the game's records"
FIT_FROM = "stock, from the game's records"
TURRETS_ONLY = "turrets only"   # an empty `guns` or `missiles` whose class's turrets hold that kind
CRIME_STAND_IN = "a crime"      # the state's word for a crime its notice did not name (`State._on_crime`)
SOME_OR_ALL = ("all", "some")   # a family's flag words that tone a card's group and own-people lines (U87)
HARM_LINES = (("allies", "Allies at the site: do not harm"), ("civilians", "Civilians at the site: do not harm"))
# Which facts carry "warn" (ruling U87): a key to the records' own setting words the fact is toned on
# (the held contract's `setting`, or a card's family's; never the view's `on_foot`), or None for any
# setting; a key taken out is a fact never toned. Read for the held contract's lines and the cards alike.
# The facts toned are the user's answers of 2026-12-08, `card.site`'s "some" the lead's ruling; `group`,
# `card.group` and `site.where_unknown`: the user's choice of CB-D's design (Dec 8, about 4:23 PM; UPD3
# RULINGS, CB1 fix 2). The same choice tones "Partly indoors" (a site's `where` "mixed") nowhere, on a held
# contract or a card: the `where` words and card flags that tone are WHERE_WARN, CARD_INDOORS_WARN and
# CARD_PARTLY_WARN below (stage MIX).
COMBAT_WARN = {
    "site.where": ("foot",),     # the user's answer: "Indoors"; "Partly indoors" not (the user's choice: WHERE_WARN)
    # the user's choice ("make site '?' louder"), the lead's reading: the on-foot site line reading "?" is
    # a caution. The one "?" line toned: an exception to U87's "no '?' line is toned" (the own line's "?",
    # an expect line and a card's site line stay untoned)
    "site.where_unknown": ("foot",),
    "site.own": ("foot",),       # the user's answer: the site's own people not hostile by default
    "marks": ("foot",),          # the user's answer: enemies not marked from the start
    "harm": ("foot",),           # the user's answer: allies / civilians, do not harm
    "group": ("foot",),          # the user's choice: "Not soloable" on foot only, not in a ship (U87 had any setting)
    "card.site": ("foot",),      # "all": the user's answer; "some": the lead's ruling (CARD_INDOORS_WARN); "Partly indoors": never
    "card.site_own": ("foot",),  # the user's answer, carried to a family
    "card.harm": ("foot",),      # the same
    "card.group": catalogs.GROUP_WARN,   # ("foot",): as "group", by the family's setting; the row's mark reads it too (K2)
}
CARD_INDOORS_WARN = ("all", "some")   # the lead's ruling: a family indoors at some of its sites is toned too
# "Partly indoors" is never toned (the user's choice of CB-D's design, Dec 8; DECISIONS VW-36): kept as two
# constants so that another ruling is one line and one test (stage MIX, MX-R6).
WHERE_WARN = ("indoors",)             # a held contract's lookup `where` words "site.where" tones; "mixed" is not one
CARD_PARTLY_WARN = ()                 # a card's `site.mixed` flags that tone "card.site": none


def _warn(key, setting):
    """"warn" when `COMBAT_WARN` tones the fact `key` on a contract or a family of the records' setting
    word `setting`; None otherwise (a key taken out, another setting)."""
    if key not in COMBAT_WARN:
        return None
    on = COMBAT_WARN[key]
    return "warn" if on is None or setting in on else None


def _line(kind, text, name=None):
    """One `brief.expect` line; no expect line is toned (the user's answer, ruling U87)."""
    return {"kind": kind, "name": name, "text": text, "tone": None}


def _pair(v):
    """[lo, hi] of whole numbers from 0 up with lo <= hi -> (lo, hi); else None."""
    if not (isinstance(v, list) and len(v) == 2):
        return None
    lo, hi = _whole(v[0]), _whole(v[1])
    return (lo, hi) if lo is not None and hi is not None and 0 <= lo <= hi else None


def _factions(tags):
    """Faction tags in words (`catalogs.faction_words`: the game's own name where it has one, else the
    tag's words; CB1 fix 2), A to Z, at most MAX_FACTIONS, then "+N more"; None with none."""
    if not isinstance(tags, list):
        return None
    names = list(dict.fromkeys(w for w in (catalogs.faction_words(x) for x in tags) if w))
    if not names:
        return None
    names.sort(key=lambda w: (w.casefold(), w))
    more = len(names) - MAX_FACTIONS
    return ", ".join(names[:MAX_FACTIONS] + (["+%d more" % more] if more > 0 else []))


def _classes(tags):
    """A group's classes as the first and the last of its scale words ("Very easy to Easy", "Hard"):
    `pickgroups.TIER_WORDS`, a word that table lacks in tag words; None with none. Never a ship class."""
    if not isinstance(tags, list):
        return None
    words = [pickgroups.TIER_WORDS.get(x) or catalogs.tag_words(x) for x in tags if isinstance(x, str)]
    words = [w for w in words if w]
    if not words:
        return None
    return words[0] if words[0] == words[-1] else "%s to %s" % (words[0], words[-1])


def _group_line(g):
    """One kept encounter group (ruling U86): its name in tag words (the record's own, also where it
    names a ship) and the parts that exist; None for a group with no part, and for one whose ships are
    [0, 0] ("0 ships" says nothing; the lead's ruling, CB1 fix 1, as `catalogs._no_ships` on a card)."""
    if not isinstance(g, dict):
        return None
    parts = []
    ships = _pair(g.get("ships"))
    if ships == (0, 0):
        return None
    if ships:
        lo, hi = ships
        parts.append("1 ship" if lo == hi == 1 else
                     ("%s ships" % number(lo) if lo == hi else "%s to %s ships" % (number(lo), number(hi))))
    parts += [_factions(g.get("faction")), _classes(g.get("class"))]
    skill = _pair(g.get("skill"))
    if skill:
        parts.append("pilot %s" % number(skill[0]) if skill[0] == skill[1]
                     else "pilot %s to %s" % (number(skill[0]), number(skill[1])))
    parts = [p for p in parts if p]
    if not parts:
        return None
    return _line("group", catalog.cut(", ".join(parts), MAX_LINE), name=catalogs.tag_words(g.get("name")))


def _people_line(p):
    """The people line (ruling U86): "Up to 18 people: Example Gang", "Up to 1 person" (the
    lead's ruling, Dec 8), "? people" with no `most`; ", 12 at once" after the count only when
    `at_once` is a figure below `most` (or `most` is null); no ": ..." without factions."""
    if not isinstance(p, dict):
        return None
    most, at_once = _whole(p.get("most")), _whole(p.get("at_once"))
    most = most if most is not None and most >= 0 else None
    at_once = at_once if at_once is not None and at_once >= 0 else None
    text = "? people" if most is None else ("Up to 1 person" if most == 1 else "Up to %s people" % number(most))
    if at_once is not None and (most is None or at_once < most):
        text += ", %s at once" % number(at_once)
    fac = _factions(p.get("factions"))
    return _line("people", catalog.cut(text + (": " + fac if fac else ""), MAX_LINE))


def _expect(row):
    """(`brief.expect`, `brief.expect_more`) from a brief row (ruling U86): waves, escape, each kept
    group in the records' order, the people line, partial pay; at most MAX_EXPECT lines. A group line
    past the bound (no table of this build makes one: it keeps 6 groups) is counted with the
    encounter's `groups_more`, so that nothing is dropped unsaid."""
    enc = row.get("encounter") if isinstance(row.get("encounter"), dict) else {}
    head, tail = [], []
    waves = _whole(row.get("waves"))
    if waves is not None and waves > 0:
        head.append(_line("waves", "1 wave" if waves == 1 else "%s waves" % number(waves)))
    escape = _num(row.get("escape"))
    if escape is not None and escape > 0:
        head.append(_line("escape", "The target can escape"))       # no figure: its unit is not in the record
    people = _people_line(enc.get("people"))
    if people:
        tail.append(people)
    if isinstance(row.get("partial_pay"), list) and row["partial_pay"]:
        tail.append(_line("partial", "Partial pay for partial work"))
    groups = enc.get("groups") if isinstance(enc.get("groups"), list) else []
    lines = [x for x in (_group_line(g) for g in groups) if x is not None]
    room = MAX_EXPECT - len(head) - len(tail)
    more = _whole(enc.get("groups_more"))
    more = more if more is not None and more >= 0 else 0
    return head + lines[:room] + tail, more + max(0, len(lines) - room)


def _combat_marks(row, setting):
    """`brief.marks` (ruling U88's table): {"text", "tone"} or None. Toned where the record does not
    mark the targets from the start, on a contract whose setting `COMBAT_WARN["marks"]` names."""
    m = row.get("marks") if isinstance(row.get("marks"), dict) else {}
    start = m.get("from_start") if isinstance(m.get("from_start"), bool) else None
    left = _num(m.get("at_percent_left"))
    if start is True:
        return {"text": "Targets are marked from the start"
                + ("; enemies when %d%% are left" % round(left) if left is not None else ""), "tone": None}
    if left is not None:
        return {"text": "Enemies are marked when %d%% are left" % round(left), "tone": _warn("marks", setting)}
    if start is False:
        return {"text": "Targets are not marked from the start", "tone": _warn("marks", setting)}
    return None


def _harm(row, setting):
    """`brief.harm` (ruling U88): a line for each do-not-harm flag that is true, allies first; a false
    or null flag words nothing."""
    d = row.get("do_not_harm") if isinstance(row.get("do_not_harm"), dict) else {}
    return [{"text": text, "tone": _warn("harm", setting)} for k, text in HARM_LINES if d.get(k) is True]


def _combat_site(ctx, c):
    """`brief.site` (ruling U88): the block's three words, from the same lookup and the same wording
    (`_site_lookup`, `_site_words`, with the place `contract_row` hands over), with `where_tone` and
    `own_tone` read from the lookup's answer, never from the words; None where the lookup is.
    `own_tone` needs both facts true (`own_people` and `own_not_hostile`, SITE_OWN's only pair that
    says so): with any other pair the `own` word is "?", and the own line's "?" is not toned (CB1 fix
    1). `where_tone` is `site.where`'s for a lookup `where` in WHERE_WARN ("indoors"; "mixed", the word
    "Partly indoors", is not: the user's choice, stage MIX), and `site.where_unknown`'s for one that
    SITE_WHERE does not word (the word "?": the user's choice, CB1 fix 2, the one "?" line toned, an
    exception to U87)."""
    _text, place = _where(c, current_objective(c))
    s = _site_lookup(ctx, c, place)
    if s is None:
        return None
    out = _site_words(s)
    where = s.get("where")
    out.update(where_tone=_warn("site.where", c["setting"]) if where in WHERE_WARN
               else _warn("site.where_unknown", c["setting"]) if where not in SITE_WHERE else None,
               own_tone=_warn("site.own", c["setting"])
               if s.get("own_people") is True and s.get("own_not_hostile") is True else None)
    return out


def _combat_brief(ctx, c, block):
    """Combat's `brief` (rulings U85 to U88), beside the shown contract's block: null with no contract
    or no brief row. `group` and `site` stand only where the block's own `brief` has them, and
    `group`'s word is the block's, read from it."""
    if c is None or not isinstance(c.get("internal"), str):
        return None
    b = ctx.ref.brief(c["internal"])
    if not isinstance(b, dict):
        return None
    row = b.get("contract") if isinstance(b.get("contract"), dict) else {}
    setting = c.get("setting")
    blk = (block or {}).get("brief")
    blk = blk if isinstance(blk, dict) else {}
    expect, more = _expect(row)
    return {"caption": BRIEF_CAPTION,
            "group": {"text": blk["group"], "tone": _warn("group", setting)} if blk.get("group") is not None else None,
            "expect": expect, "expect_more": more,
            "site": _combat_site(ctx, c) if blk.get("site") is not None else None,
            "marks": _combat_marks(row, setting),
            "harm": _harm(row, setting)}


def _card(ctx, item, setting):
    """One `after` card (ruling U89): `catalogs.family_card` over the pick's part (its `up_to`, the
    tier's key), with the pick's `up_to_word` and the four tones of `COMBAT_WARN` added, read from the
    card's own facts and the family's record setting `setting`; None where the catalog has no card.
    `site_tone` reads the site cell's flags: `indoors` in CARD_INDOORS_WARN, or `mixed` in
    CARD_PARTLY_WARN (empty: "Partly indoors" is not toned, stage MIX)."""
    card = catalogs.family_card(ctx.ref, item["key"], item.get("up_to"))
    if not isinstance(card, dict):
        return None
    card = dict(card)
    site = card.get("site") if isinstance(card.get("site"), dict) else None
    card.update(
        up_to=item.get("up_to_word"),
        group_tone=_warn("card.group", setting) if card.get("group") in SOME_OR_ALL else None,
        site_tone=_warn("card.site", setting) if site and (site.get("indoors") in CARD_INDOORS_WARN
                                                          or site.get("mixed") in CARD_PARTLY_WARN) else None,
        site_own_tone=_warn("card.site_own", setting)
        if site and site.get("own_not_hostile") in SOME_OR_ALL else None,
        harm_tone=_warn("card.harm", setting) if card.get("harm") is not None else None)
    return card


def _after(ctx, c, on_foot):
    """(`after`, `after_more`), ruling U89: while the view shows no contract, a card for each picked
    family of view combat, those whose record setting fits the view first (foot while `on_foot`, else
    ship), then the rest, each in the picked order; each card in a guard of its own, one that is None
    passed over. ([], 0) with a contract, no picks block, or the brief table missing."""
    if c is not None or not isinstance(ctx.picks, dict) or not ctx.ref.has_briefs():
        return [], 0
    grp = ctx.picks.get("contracts") if isinstance(ctx.picks.get("contracts"), dict) else {}
    items = grp.get("items") if isinstance(grp.get("items"), list) else []
    want = "foot" if on_foot else "ship"
    fits, others = [], []
    for item in items:
        fam = _guard(lambda item=item: ctx.ref.family(item["key"]))
        if isinstance(fam, dict) and fam.get("view") == "combat":
            (fits if fam.get("setting") == want else others).append((item, fam.get("setting")))
    cards = [x for x in (_guard(lambda i=i, s=s: _card(ctx, i, s)) for i, s in fits + others) if x is not None]
    return cards[:MAX_AFTER], max(0, len(cards) - MAX_AFTER)


def _recent(ctx):
    """`tally.recent` (ruling U90): `State.tally_recent`'s newest rows, worded; [] with none."""
    out = []
    for r in ctx.state.tally_recent(MAX_RECENT)[:MAX_RECENT]:
        side, level = r.get("side"), r.get("level")
        if side == "lost":
            what = "Lost"
        elif side == "kill" and _whole(level) is not None and level >= DESTROYED:
            what = "Destroyed"
        elif side == "kill" and _whole(level) == CRIPPLED:
            what = "Crippled"
        else:
            continue
        out.append({"what": what, "ship": _cut(ctx.state._class_word(r.get("class")), MAX_NAME_TEXT),
                    "text": ctx.when(r.get("t")), "tone": "bad" if what == "Lost" else None})
    return out


def _mounts(v):
    """A list of {"size", "n"} -> [(size, n)]; ValueError for any other shape."""
    if not isinstance(v, list):
        raise ValueError("not a list of mounts")
    out = []
    for m in v:
        size, n = (_whole(m.get("size")), _whole(m.get("n"))) if isinstance(m, dict) else (None, None)
        if size is None or n is None or size < 0 or n < 1:
            raise ValueError("not a mount")
        out.append((size, n))
    return out


def _mount_words(mounts):
    """[(5, 2), (4, 2)] -> "2x S5, 2x S4", in the table's order."""
    return _cut(", ".join("%sx S%s" % (number(n), number(size)) for size, n in mounts), MAX_LINE)


def _ship_fit(ctx):
    """`ship.fit` (ruling U90): the stock fit of the vehicle `_ship_name` names (the class its
    `ship_info` found, by class or by a fleet ship's name, else the state's), worded; None with no
    class, a class the table lacks or keeps no fit for, or a fit of another shape."""
    sh = ctx.state.ship if isinstance(ctx.state.ship, dict) else {}
    info = ctx.f.ship_info if isinstance(ctx.f.ship_info, dict) else {}
    cls = info.get("class") or sh.get("class")
    if not isinstance(cls, str) or not cls:
        return None
    fit = ctx.ref.stock_fit(cls)
    if not isinstance(fit, dict) or not isinstance(fit.get("turrets"), dict):
        return None
    tur = fit["turrets"]
    try:
        guns, racks, shields = _mounts(fit.get("guns")), _mounts(fit.get("racks")), _mounts(fit.get("shields"))
        t_guns, t_racks = _mounts(tur.get("guns")), _mounts(tur.get("racks"))
    except ValueError:
        return None
    unlisted = _whole(tur.get("unlisted"))
    if unlisted is None or unlisted < 0:
        return None
    n_racks = sum(n for _, n in racks)
    return {"guns": _mount_words(guns) if guns else (TURRETS_ONLY if t_guns or unlisted > 0 else "none"),
            "missiles": ("1 rack" if n_racks == 1 else "%s racks" % number(n_racks)) if racks
            else (TURRETS_ONLY if t_racks else "none"),
            "shields": _mount_words(shields) if shields else "none",
            "from": FIT_FROM}


def _crime(ctx):
    """`law.crime` (ruling U90), on Combat's `law` only: the newest row of `state.law` whose kind is
    "crime" (the user's own; "attacked" rows are other people's), its felony flag from
    `RefData.infraction`; None with none. The state's stand-in for a crime its notice did not name
    reads "A crime" with no flag, and its time stays (the lead's ruling, Dec 8). No `lifetime` (M21)."""
    row = next((r for r in reversed(ctx.state.law) if isinstance(r, dict) and r.get("kind") == "crime"), None)
    if row is None:
        return None
    at = ctx.when(row.get("t"))
    name = row.get("crime")
    if not isinstance(name, str) or not name.strip() or name == CRIME_STAND_IN:
        return {"name": "A crime", "text": None, "felony": None, "when": at}
    info = ctx.ref.infraction(name)
    felony = info.get("felony") if isinstance(info, dict) and isinstance(info.get("felony"), bool) else None
    return {"name": catalog.cut(name, MAX_NAME_TEXT), "text": {True: "Felony", False: "Misdemeanor"}.get(felony),
            "felony": felony, "when": at}


def combat_view(ctx):
    st = ctx.state
    c = own_contract(ctx, "combat")           # stage TR1 (ruling U69): `on_foot` reads the shown contract
    on_foot = (c is not None and c["setting"] == "foot") or ctx.f.on_foot
    downed = st.health["status"] in ("downed", "dead")
    name = _ship_name(ctx)
    run = ctx.run if ctx.run and ctx.run.get("combat") else None
    cb = (run or {}).get("combat") or {}
    lost = st.ships_lost[-1] if st.ships_lost else None
    if downed and lost and st.health["t"] is not None and 0 <= st.health["t"] - lost["t"] <= 300:
        v = st.vehicles.get(lost["vehicle_id"]) or {}
        where = "No ship · %s destroyed %s" % (v.get("name") or st._class_word(lost["class"]), ctx.when(lost["t"]))
    elif on_foot:
        here = _here_name(ctx)
        where = "On foot" + (" · %s" % here if here else "")
    else:
        where = "Pilot seat" + (" · %s" % name if name else "")
    tally = dict(st.tally)
    tally["kills_verified"] = False
    if not on_foot:
        tally["recent"] = _guard(lambda: _recent(ctx))             # stage CB1 (ruling U90)
    left = st.ship_left
    ship_left = None
    if on_foot and left:
        where_left = alone(st, left["code"]) if left.get("code") else (
            ctx.names.name(left["body"]) if left.get("body") else None)
        ship_left = {"name": left["name"], "where": where_left, "when": ctx.when(left["t"])}
    health = injury_words(st)                 # stage AC2b: the wording Now's `health` shares
    if health is None and st.health["status"] != "ok":
        health = {"downed": "Downed", "dead": "Dead"}.get(st.health["status"], st.health["status"])
    block = contract_block(ctx, c) if c else None
    after, after_more = _guard(lambda: _after(ctx, c, on_foot), ([], 0))
    law = law_block(ctx)
    law["crime"] = _guard(lambda: _crime(ctx))                     # stage CB1 (U90): Combat's `law` only
    made = {"view": "combat",
            "on_foot": bool(on_foot), "downed": downed,
            "where": where,
            "ship": None if on_foot else ({"name": name, "note": cb.get("ship_note"),
                                           "fit": _guard(lambda: _ship_fit(ctx))} if name else None),
            "tally": None if on_foot else tally,
            "contract": block,
            # stage CB1 (rulings U85 to U89): each in a guard of its own
            "brief": _guard(lambda: _combat_brief(ctx, c, block)),
            "after": after, "after_more": after_more,
            "after_est_from": _guard(lambda: _est_from(ctx))
            if any(x.get("pay_from") == "estimate" for x in after) else None,
            "law": law,
            "ship_left": ship_left,
            "health": health,
            "controls": None if on_foot else controls(ctx, "combat"),
            "telemetry": None if on_foot else _combat_figures(ctx)}
    fx = _fx(ctx)
    if fx is not None:                    # stage BM (plan T1009 K5): the SDK path alone, in a ship and on foot
        made["tracked"] = _guard(lambda: tracked_block(ctx, fx))
    return _with_free(ctx, made)


def cargo_view(ctx):
    st = ctx.state
    c = own_contract(ctx, "cargo")            # stage TR1 (ruling U69): the stops are the shown contract's
    stops = []
    if c:
        for o in _objective_order(c["objectives"]):
            s = o.get("stop")
            if not s:
                continue
            stops.append({"kind": s["kind"], "index": s.get("index"), "place": s.get("place"),
                          "item": s.get("item"), "scu": s["total"] if s.get("unit") == "SCU" else None,
                          "boxes": s["total"] if s.get("unit") == "boxes" else None,
                          "delivered": s.get("amount"), "state": "done" if o["state"] == "complete" else o["state"],
                          "verified": bool(s.get("verified"))})
    cur = current_objective(c) if c else None
    this_stop = None
    if cur and cur.get("stop"):
        s = cur["stop"]
        here = ctx.f.here
        at = ctx.names.find_place(s.get("place")) if s.get("place") else None
        if s.get("unit") == "SCU" and s.get("total") is not None:
            big, unit = scu(s["total"] - (s.get("amount") or 0)), "SCU off" if s["kind"] == "dropoff" else "SCU on"
        else:
            big, unit = s.get("item") or "Cargo", "to drop off" if s["kind"] == "dropoff" else "to pick up"
        place = s.get("place")
        this_stop = {"big": big, "unit": unit, "kind": s["kind"], "here": bool(at and here and at == here),
                     "sub": ", ".join(x for x in ((s.get("commodity") if s.get("unit") == "SCU" else None),
                                                  "at %s" % place if place else None) if x) or None,
                     "verified": bool(s.get("verified"))}
    total = None
    scus = [x["scu"] for x in stops if x["kind"] == "dropoff" and x["scu"] is not None]
    if scus:
        n = len([x for x in stops if x["kind"] == "dropoff"])
        total = {"big": scu(sum(scus)), "unit": "SCU", "sub": "in %d stop%s" % (n, "s" if n != 1 else "")}
    elif stops:
        pk = sum(1 for x in stops if x["kind"] == "pickup")
        dp = sum(1 for x in stops if x["kind"] == "dropoff")
        total = {"big": str(len(stops)), "unit": "stops",
                 "sub": ", ".join(x for x in ("%d pickup%s" % (pk, "s" if pk != 1 else "") if pk else None,
                                              "%d drop-off%s" % (dp, "s" if dp != 1 else "") if dp else None) if x)}
    grid = _guard(lambda: _cargo_grid(ctx, sum(scus) if scus else None))    # T537: in a guard of its own
    keys = None
    cc = ctx.ref.controls("cargo")
    if cc and cc["items"]:
        keys = [{k: cc["items"][0][k] for k in ("where", "what", "status")}]   # stage K4: not its `parts`
    head = None
    if c:
        kind = c["type_name"] or (c["kind"] or "Contract").capitalize()
        com = next((x["item"] for x in stops if x["scu"] is not None and x["item"]), None)
        head = "%s%s · %d stop%s" % (kind, " %s" % com if com else "", len(stops), "s" if len(stops) != 1 else "") \
            if stops else kind
    desk = _guard(lambda: _desk(ctx))       # first: plan T964 H-M8 leaves out Cargo's older sell lines for a
    omit = _guard(lambda: _omit(ctx, desk), frozenset())     # commodity whose hold group has sell rows
    trade = _trade_block(ctx, omit)
    if head is None and trade:
        head = "Trade run"
    unverified = []
    if any(x["kind"] == "dropoff" and not x["verified"] for x in stops):
        unverified.append(UNVERIFIED["hauling"])
    e = earned(st)
    model = {"view": "cargo",
            "head": head,
            "this_stop": this_stop, "contract_total": total, "grid": grid,
            "next": (_current_leg(ctx) or {}).get("do"),   # the leg's `do`, as Salvage sends it
            "keys": keys,
            "contract": contract_block(ctx, c) if c else None,
            "stops": stops,
            "trade": trade,
            "earned": {"big": "+%s" % money(e), "unit": "aUEC"} if e else None,
            "controls": controls(ctx, "cargo"),
            "unverified": unverified,
            # stage CG1a (rulings U98 to U103, U115): new keys only, each in a guard of its own
            "manifest": _guard(lambda: _manifest(ctx)),
            "brief": _guard(lambda: _cargo_brief(ctx, c)),
            "pickup": _guard(lambda: _pickup(ctx, c)),
            # stage CG1b (rulings U98, U106 to U108; the addendum's DK1, DK4): new keys only, each in
            # a guard of its own
            **_cargo_trade(ctx, omit),
            # plan T943 TD3 (R-M1, R-M5): the trade desk and the pinned run, each in a guard of its own
            "desk": desk,
            "run": _guard(lambda: _run(ctx))}
    if desk and desk.get("hold"):           # H-M8's last sentence, once the older lines are known
        _guard(lambda: _hold_snapshot_notes(ctx, model))
    fx = _fx(ctx)
    if fx is not None:                    # stage BM (plan T1009 K5): the SDK path alone
        model["tracked"] = _guard(lambda: tracked_block(ctx, fx))
    return _with_free(ctx, model)


def _cargo_grid(ctx, need):
    """Cargo's `grid`: the seated ship's grid against the shown contract's drop-off SCU (`need`, None
    when no drop-off's SCU is logged). None when `ship_info.cargo_scu` is not a finite number above 0
    (`_grid_scu`, as the trade keys read it): a text, NaN, negative or missing figure is unknown, and
    the rest of Cargo still draws (T537)."""
    g = _grid_scu(ctx)
    if g is None:
        return None
    if need is None:
        sub = "cargo grid"
    elif need <= g:
        sub = "room to spare" if need < g else "exactly full"
    else:
        sub = "%s SCU more than the grid" % scu(need - g)
    return {"title": "%s grid" % ctx.f.ship_info["name"], "big": scu(g), "unit": "SCU", "sub": sub}


# Stage CG1a, Cargo's model for contracts (rulings U98 to U104, U115).
MAX_MANIFEST_STOPS = 16     # `manifest` stop rows over all its places; `manifest.more` counts the rest
MAX_MANIFEST_PLACES = 8     # `manifest.places`
MAX_STOPS_THERE = 3         # Travel's `stops_there` lines
MAX_GRADE = 20              # a brief's grade word
# Cargo's cautions (ruling U103; the user's answer of Dec 9: "over the grid only"), shaped as COMBAT_WARN:
# a fact's key and the records' setting words it is toned on, None for any setting. A key taken out is
# a fact never toned; "?" never carries a tone.
CARGO_WARN = {
    "grid": None,    # what is still to deliver is more than the seated ship's grid (`manifest.grid.fits` false, U115)
}
GRADE_WORDS = {"ExtraSmall": "Extra small"}     # a brief's grade: any other word as the record has it
OPEN_STOP = ("now", "open")                     # a manifest stop still to do
_NO_KEY = object()                              # no current stop: a place key nothing equals


def _cargo_warn(key, setting=None):
    """"warn" when `CARGO_WARN` tones the fact `key` (on `setting`, a records' setting word); else None."""
    if key not in CARGO_WARN:
        return None
    on = CARGO_WARN[key]
    return "warn" if on is None or setting in on else None


def _cargo_line(kind, text):
    """One line object of Cargo's `brief.lines`: no brief line is toned (CARGO_WARN has none)."""
    return {"kind": kind, "text": text, "tone": None}


def _whole_pieces(pieces, sep, n=MAX_LINE, more=0):
    """`pieces` joined by `sep`, whole pieces only, at most `n` long with ", +N more" after them when
    pieces were left out or `more` (counted elsewhere) is above 0; None with no piece and no `more`."""
    pieces = [p for p in pieces if p]
    for k in range(len(pieces), -1, -1):
        rest = len(pieces) - k + more
        text = sep.join(pieces[:k])
        if rest:
            text = "%s, +%d more" % (text, rest) if text else "+%d more" % rest
        if len(text) <= n:
            return text or None
    return None


def _cargo_held(ctx):
    """[(n, contract)]: the held contracts of the cargo view, `n` the place in `_held_order` from 1."""
    return [(i + 1, c) for i, c in enumerate(_held_order(ctx)) if c["view"] == "cargo"]


def _stop_key(ctx, s):
    """(group key, found): `names.find_place` of the stop's place text; else "text:" and the text's
    `norm`; (None, False) for a stop with no place text (ruling U100)."""
    text = s.get("place")
    if not isinstance(text, str) or not text.strip():
        return None, False
    found = ctx.names.find_place(text)
    return (found, True) if found else ("text:" + norm(text), False)


def _stop_text(s, what):
    """A manifest stop in words: "Titanium 0 of 12 SCU", "0 of 12 boxes", or a courier's item."""
    total, amount = _num(s.get("total")), _num(s.get("amount"))
    if s.get("unit") in ("SCU", "boxes") and total is not None:
        unit = "SCU" if s["unit"] == "SCU" else ("box" if total == 1 else "boxes")
        fig = "%s of %s %s" % (scu(amount), scu(total), unit) if amount is not None else "%s %s" % (scu(total), unit)
        return _cut("%s %s" % (what, fig) if what else fig, MAX_LINE)
    return what


def _cargo_stops(ctx, n, c, now_obj):
    """The manifest stops of one held cargo contract, in `_objective_order`: one per objective with a
    stop that is not withdrawn, never merged. Each is (row, key, found, place text, the stop)."""
    out = []
    for i, o in enumerate(_objective_order(c["objectives"])):
        s = o.get("stop")
        if not s or o["state"] == "withdrawn":
            continue
        what = next((x for x in (s.get("commodity"), s.get("item")) if isinstance(x, str) and x.strip()), None)
        what = _cut(what, MAX_NAME_TEXT) if what else None
        is_scu = s.get("unit") == "SCU"
        state = ("now" if o is now_obj else "done" if o["state"] == "complete"
                 else "failed" if o["state"] == "failed" else "open")
        row = {"kind": s.get("kind"), "what": what,
               "scu": scu(_num(s.get("total"))) if is_scu else None,
               "done": scu(_num(s.get("amount"))) if is_scu else None,
               "text": _stop_text(s, what), "contract": n, "state": state}
        key, found = _stop_key(ctx, s)
        out.append({"row": row, "key": key, "found": found, "place": s.get("place"), "stop": s, "i": i})
    return out


def _to_deliver(s):
    """A drop-off stop's SCU still to deliver: its total less its amount, never under 0; None with no figure."""
    total = _num(s.get("total"))
    if s.get("unit") != "SCU" or total is None:
        return None
    return max(0, total - (_num(s.get("amount")) or 0))


def _unsized(x):
    """Is the manifest stop `x` an open drop-off whose size in SCU nobody knows: counted in boxes
    (finding 4), or with no unit and no item (the lead's ruling on review T501 F-A: an objective text that
    matched none of `state._stop`'s shapes, so only its id says drop-off)? A courier's item stop is not one
    [verify: that a courier's box needs no grid room worth counting]."""
    s = x["stop"]
    return (x["row"]["kind"] == "dropoff" and x["row"]["state"] in OPEN_STOP
            and (s.get("unit") == "boxes" or (s.get("unit") != "SCU" and x["row"]["what"] is None)))


def _record_drops(ctx, c):
    """The drops the contract's record gives (`haul.drops`, a whole number), or None."""
    if not isinstance(c.get("internal"), str):
        return None
    b = ctx.ref.brief(c["internal"])
    row = b.get("contract") if isinstance(b, dict) else None
    haul = row.get("haul") if isinstance(row, dict) else None
    return _whole(haul.get("drops")) if isinstance(haul, dict) else None


def _manifest(ctx):
    """Cargo's `manifest` (ruling U100, with U115's `left`): the stops of every held cargo contract by
    place, their total, what is still to deliver, the seated ship's grid against it, and the counts."""
    held = _cargo_held(ctx)
    if not held:
        return None
    shown = own_contract(ctx, "cargo")
    cur = current_objective(shown) if shown else None
    now_obj = cur if cur is not None and cur.get("stop") else None
    every, by_contract = [], []
    for n, c in held:
        stops = _cargo_stops(ctx, n, c, now_obj)
        every += stops
        by_contract.append((n, c, stops))
    # the counts, over every stop (ruling U100, finding 4)
    no_stops = sum(1 for _, _, stops in by_contract if not stops)

    def is_short(c, stops):
        drops = _guard(lambda: _record_drops(ctx, c))     # a record that raises costs `short` only
        return drops is not None and drops > sum(1 for x in stops if x["row"]["kind"] == "dropoff")
    short = sum(1 for _, c, stops in by_contract if is_short(c, stops))
    unsized = sum(1 for _, _, stops in by_contract if any(_unsized(x) for x in stops))
    no_pickup = sum(1 for _, _, stops in by_contract if not any(x["row"]["kind"] == "pickup" for x in stops))
    at_least = no_stops > 0 or short > 0 or unsized > 0
    drops = [x for x in every if x["row"]["kind"] == "dropoff" and x["stop"].get("unit") == "SCU"
             and _num(x["stop"].get("total")) is not None]
    total = left = None
    need = None
    if drops:
        whole = sum(_num(x["stop"]["total"]) for x in drops)
        need = sum(_to_deliver(x["stop"]) for x in drops if x["row"]["state"] in OPEN_STOP)
        lead = "at least " if at_least else ""
        total = {"scu": scu(whole), "at_least": at_least, "text": "%s%s SCU" % (lead, scu(whole))}
        left = {"scu": scu(need), "at_least": at_least, "text": "%s%s SCU still to deliver" % (lead, scu(need))}
    elif at_least:
        total = {"scu": None, "at_least": True, "text": "?"}
        left = {"scu": None, "at_least": True, "text": "?"}
    # the seated ship's grid against what is still to deliver (U115), as `cargo_view` reads the grid
    grid = _guard(lambda: _manifest_grid(ctx, need, at_least))    # T537: a bad figure costs the grid only
    places, more = _manifest_places(ctx, every, now_obj)
    notes = []
    for kind, k, one, many in (
            ("no_stops", no_stops, "1 contract has no stop in the log yet",
             "%d contracts have no stop in the log yet"),
            ("short", short, "1 contract shows fewer drops in the log than its record gives",
             "%d contracts show fewer drops in the log than their records give"),
            ("unsized", unsized, "1 contract has a drop-off whose SCU is not known",
             "%d contracts have drop-offs whose SCU is not known"),
            ("no_pickup", no_pickup, "1 contract has no pickup in the log", "%d contracts have no pickup in the log")):
        if k > 0:
            notes.append({"kind": kind, "text": one if k == 1 else many % k})
    return {"contracts": len(held), "places": places, "total": total, "left": left, "grid": grid,
            "no_stops": no_stops, "short": short, "unsized": unsized, "no_pickup": no_pickup,
            "notes": notes, "more": more}


def _manifest_grid(ctx, need, at_least):
    """`manifest.grid` (U115): the seated ship's grid against what is still to deliver. None when
    `ship_info.cargo_scu` is not a finite number above 0 (`_grid_scu`, as `cargo_view`'s `grid` reads
    it, T537)."""
    g = _grid_scu(ctx)
    if g is None:
        return None
    if need is not None and need > g:
        more = scu(need - g)
        sub, fits = ("at least %s SCU more than the grid" % more if at_least
                     else "%s SCU more than the grid" % more), False
    elif at_least:
        sub, fits = "?", None
    elif need is None:
        sub, fits = "cargo grid", None
    else:
        sub, fits = ("room to spare" if need < g else "exactly full"), True
    return {"title": "%s grid" % ctx.f.ship_info["name"], "big": scu(g), "unit": "SCU", "sub": sub, "fits": fits,
            "tone": _cargo_warn("grid") if fits is False else None}


def _manifest_places(ctx, every, now_obj):
    """(places, more): the stops grouped by place in U100's order, bounded by MAX_MANIFEST_STOPS and
    MAX_MANIFEST_PLACES (done stops leave first, the last in the order first; then stops from the end;
    a place left with no stop leaves); `more` counts the stops left out."""
    groups = {}
    for x in every:                         # contracts in order, each one's objectives in order
        groups.setdefault(x["key"], []).append(x)
    here = ctx.f.here
    now_key = _stop_key(ctx, now_obj["stop"])[0] if now_obj else _NO_KEY
    first = {k: i for i, k in enumerate(groups)}

    def place_rank(k):
        xs = groups[k]
        is_here = bool(xs[0]["found"]) and here is not None and k == here
        has_open = any(x["row"]["state"] in OPEN_STOP for x in xs)
        lead = 0 if is_here else 1 if k == now_key else 2
        return (0 if has_open else 1, lead, first[k])
    ordered = []
    for k in sorted(groups, key=place_rank):
        xs = sorted(groups[k], key=lambda x: (0 if x["row"]["kind"] == "pickup" else 1, x["row"]["contract"], x["i"]))
        ordered.append((k, xs))
    flat = [x for _, xs in ordered for x in xs]
    keep = list(flat)

    def n_places():
        return len({x["key"] for x in keep})
    while len(keep) > MAX_MANIFEST_STOPS or n_places() > MAX_MANIFEST_PLACES:
        done = [x for x in keep if x["row"]["state"] == "done"]
        keep.remove(done[-1] if done else keep[-1])
    kept = {id(x) for x in keep}
    places = []
    for k, xs in ordered:
        rows = [x["row"] for x in xs if id(x) in kept]
        if not rows:
            continue
        text = xs[0]["place"]
        places.append({"place": _cut(text, MAX_NAME_TEXT) if isinstance(text, str) and text.strip() else None,
                       "here": bool(xs[0]["found"]) and here is not None and k == here,
                       "stops": rows})
    return places, len(flat) - len(keep)


def _order_words(o):
    """One order of a brief's `haul.orders` as {"what", "text", "box"}, or None (ruling U101, finding 6)."""
    if not isinstance(o, dict):
        return None
    what = o.get("what")
    what = _cut(what, MAX_NAME_TEXT) if isinstance(what, str) and what.strip() else None
    text = box = None
    if "min_scu" in o or "max_scu" in o:
        lo, hi, b = _num(o.get("min_scu")), _num(o.get("max_scu")), _num(o.get("max_box_scu"))
        if lo is not None and lo >= 0:
            if hi is None:
                text = "%s SCU or more" % scu(lo)
            elif hi == lo:
                text = "%s SCU" % scu(lo)
            elif hi > lo:
                text = "%s to %s SCU" % (scu(lo), scu(hi))
        box = "boxes up to %s SCU" % scu(b) if b is not None and b > 0 else None
    elif "min_count" in o or "max_count" in o:
        lo, hi = _whole(o.get("min_count")), _whole(o.get("max_count"))
        if lo is not None and lo >= 0:
            if hi is None or hi == lo:
                text = "%s item%s" % (number(lo), "" if lo == 1 else "s")
            elif hi > lo:
                text = "%s to %s items" % (number(lo), number(hi))
    if what is None and text is None:
        return None
    return {"what": what, "text": text, "box": box}


def _cargo_brief(ctx, c):
    """Cargo's `brief` (ruling U101): the shown contract's haul from its record, beside the block's own
    `brief`; null with no contract, no row, or a row that gives none of its parts. Nothing is read from
    a contract's name, and nothing about time (the block's `time` says "Delivery window: ?")."""
    if c is None or not isinstance(c.get("internal"), str):
        return None
    b = ctx.ref.brief(c["internal"])
    row = b.get("contract") if isinstance(b, dict) else None
    if not isinstance(row, dict):
        return None
    haul = row.get("haul") if isinstance(row.get("haul"), dict) else {}
    lines = []
    route, grade = haul.get("route"), haul.get("grade")
    if isinstance(route, str) and route.strip():
        lines.append(_cargo_line("route", _cut(route, MAX_NAME_TEXT)))
    if isinstance(grade, str) and grade.strip():
        lines.append(_cargo_line("grade", _cut(GRADE_WORDS.get(grade, grade), MAX_GRADE)))
    box = _num(haul.get("max_box_scu"))
    if box is not None and box > 0:
        lines.append(_cargo_line("box", "boxes up to %s SCU" % scu(box)))
    drops = _whole(haul.get("drops"))
    if drops is not None and drops >= 1:
        lines.append(_cargo_line("drops", "%d drop%s" % (drops, "" if drops == 1 else "s")))
    pickups = _whole(haul.get("pickups"))
    if pickups is not None and pickups >= 2:
        lines.append(_cargo_line("pickups", "%d pickups" % pickups))
    froms = [round(p[0]) for p in (row.get("partial_pay") if isinstance(row.get("partial_pay"), list) else [])
             if isinstance(p, list) and len(p) == 3 and None not in [_num(x) for x in p]]
    if froms:
        lines.append(_cargo_line("partial", "partial pay from %d%%" % min(froms)))
    orders = [w for w in (_order_words(o) for o in (haul.get("orders") if isinstance(haul.get("orders"), list) else []))
              if w is not None]
    more = _whole(haul.get("orders_more"))
    more = more if more is not None and more >= 0 else None
    if not lines and not orders:
        return None
    return {"caption": BRIEF_CAPTION,
            "lines": lines,
            "line": _whole_pieces([x["text"] for x in lines], " · ") if lines else None,
            "orders": orders, "orders_more": more,
            "orders_line": _whole_pieces([" ".join(x for x in (o["what"], o["text"]) if x) for o in orders],
                                         ", ", more=more or 0) if orders else None}


def _pickup(ctx, c):
    """Cargo's `pickup` (ruling U102): "Pickup: ?" when the shown contract has no pickup stop logged
    (withdrawn ones apart); null otherwise."""
    if c is None:
        return None
    logged = any((o.get("stop") or {}).get("kind") == "pickup" and o["state"] != "withdrawn" for o in c["objectives"])
    return None if logged else {"text": "Pickup: ?"}


def _stops_there(ctx, q):
    """Travel's `stops_there` (ruling U104): the open stops of the held cargo contracts at the
    destination's place (`names.place` of the target), by U100's rule; `[]` with none."""
    dest = ctx.names.place(q["target"]) if q and q.get("target") else None
    if not dest:
        return []
    drops, picks = [], []
    for n, c in _cargo_held(ctx):
        for x in _cargo_stops(ctx, n, c, None):
            if x["row"]["state"] not in OPEN_STOP or not x["found"] or x["key"] != dest:
                continue
            (picks if x["row"]["kind"] == "pickup" else drops if x["row"]["kind"] == "dropoff" else []).append(x)
    out = []
    if drops:
        figs = [f for f in (_to_deliver(x["stop"]) for x in drops) if f is not None]
        head = "%d drop-off%s here" % (len(drops), "" if len(drops) == 1 else "s")
        # "at least" when a drop-off there has a size nobody knows (the lead's ruling on review T501 F-C)
        lead = "at least " if any(_unsized(x) for x in drops) else ""
        out.append(_line_of("dropoff", "%s: %s%s SCU" % (head, lead, scu(sum(figs))) if figs else head))
    if picks:
        what = picks[0]["row"]["what"] if len(picks) == 1 else None
        head = "%d pickup%s here" % (len(picks), "" if len(picks) == 1 else "s")
        out.append(_line_of("pickup", "%s: %s" % (head, what) if what else head))
    return out[:MAX_STOPS_THERE]


def _line_of(kind, text):
    """A `stops_there` line: {"kind", "text"}, at most MAX_LINE."""
    return {"kind": kind, "text": _cut(text, MAX_LINE)}


def _trade_block(ctx, omit=frozenset()):
    """What was bought this session, and what the plan says about selling it. `omit`: commodities whose
    hold group has sell rows (plan T964 H-M8): no UEX price and no `best` lines for them."""
    st = ctx.state
    buy = next((r for r in reversed(st.trade) if r["kind"] == "commodity_buy" and r["result"] in (None, "Success")), None)
    tr = ((ctx.run or {}).get("trade") or {}) if ctx.run else {}
    if buy is None and not tr.get("commodity"):
        return None
    out = {"bought": None, "sell": None, "best": None}
    if buy is not None:
        info = st.shop_info(buy)
        what = buy.get("commodity") or tr.get("commodity") or "a commodity"
        q = "%s SCU of %s" % (scu(buy["scu"]), what) if buy.get("scu") is not None else what
        out["bought"] = "Bought %s%s, %s/SCU." % (q, " at %s" % info["place_name"] if info["place_name"] else "",
                                                 money(buy["per_scu"])) if buy.get("per_scu") else \
            "Bought %s for %s aUEC." % (q, money(buy["price"]))
    if tr.get("sell_at"):
        place = ctx.names.find_place(tr["sell_at"])
        where = ctx.names.place_name(place) if place else tr["sell_at"]
        price = tr.get("sell_price")
        p = ctx.ref.price(tr.get("commodity") or (buy or {}).get("commodity"), place) if place else None
        parts = ["Sell at %s" % where]
        if price is not None:
            parts.append("the plan says %s/SCU" % money(price))
            amount = (buy or {}).get("scu") or tr.get("scu")
            cost = (buy or {}).get("per_scu") or tr.get("buy_price")
            if amount and cost is not None:
                parts.append("about %s" % _signed_money(amount * (price - cost)))
        if p and p.get("sell") is not None and not (omit and _ckey(ctx, tr.get("commodity") or (buy or {}).get("commodity")) in omit):
            parts.append("UEX %s/SCU on %s" % (money(p["sell"]), _date_words(p["date"])))
        out["sell"] = ": ".join([parts[0], ", ".join(parts[1:])]) + "." if len(parts) > 1 else parts[0] + "."
    if buy is not None and buy.get("commodity"):
        out["best"] = [] if omit and _ckey(ctx, buy["commodity"]) in omit else _guard(lambda: _trade_best(ctx, buy))
    return out


def _trade_best(ctx, buy):
    """Where the commodity the log saw bought sells best (PLAN T277 §4.5; round 5c, NP-R55): the first
    MAX_BEST entries of `RefData.best_prices` that have a date (each place's best row; the best price
    first, ties the newer, then the place's key), each {"at", "price", "date", "gain"}: `gain` the
    bought quantity times the price less the buy price, when the log gave both, else None. None with
    no dated price. The dated entries are `catalog.dated_prices`, the rule `_first_dated` takes its one
    price from (review T379 N4, T387): not `first_dated` itself, which gives only the first."""
    rows = list(islice(catalog.dated_prices(ctx.ref, buy["commodity"]), MAX_BEST))
    amount, cost = buy.get("scu"), buy.get("per_scu")
    out = [{"at": _place_short(ctx, e["place"]), "price": money(e["sell"]), "date": _day(e["date"]),
            "gain": _signed_money(amount * (e["sell"] - cost)) if amount and cost is not None else None}
           for e in rows]
    return out or None


def _signed_money(x):
    return ("+" if x >= 0 else "-") + money(abs(x))


# Stage CG1b, Cargo's model for trade (rulings U98, U106 to U109; the
# addendum's DK1 and DK4). Every price is a dated crowd report (UEX) through `RefData`'s lookups, each
# dated by its own row (DECISIONS DP-13), and counted only as the goods table counts one (a finite
# figure above 0 with a day 'YYYY-MM-DD'); every sum of prices is an estimate, worded "est.". Nothing
# says what is aboard: a buy is "bought, no sale logged", and a sale's bare number is "as logged".

MAX_GOODS = 6               # Cargo's `goods` cards (the goods group's most)
MAX_BUY_HERE = 8            # `buy_here.rows`; `buy_here.more` counts the rest
MAX_TRADE_ROWS = 6          # `trades.rows`; `trades.more` counts the rest
MAX_OPEN = 3                # `trades.open`
MAX_GOODS_THERE = 6         # Travel's `goods_there` lines
MAX_SELL_GOODS = 7          # Selling's `goods` rows
COUNTED = (None, "Success")  # a trade row's result that counts: a refused one is no trade


def _goods_group(ctx):
    g = _picks(ctx).get("goods")
    return g if isinstance(g, dict) else {}


def _goods_showing(ctx):
    """The picked goods the payload shows (`picks.goods.showing` "picks"), their keys in the picked
    order, at most MAX_GOODS; [] otherwise (`ctx.picks` None included)."""
    g = _goods_group(ctx)
    if g.get("showing") != "picks":
        return []
    out = []
    for x in g.get("items") or []:
        k = x.get("key") if isinstance(x, dict) else None
        if isinstance(k, str) and k and k not in out:
            out.append(k)
    return out[:MAX_GOODS]


def _grid_scu(ctx):
    """The grid of the ship the log has the user in, as Cargo's `grid` reads it: a number above 0, else None."""
    info = ctx.f.ship_info
    g = info.get("cargo_scu") if isinstance(info, dict) else None
    return g if _figure_ok(g) else None


def _for_ship(ctx, margin):
    """"est. +147,200 for 64 SCU": the margin a SCU times the grid; None with no grid, or a margin of 0
    or less."""
    grid = _grid_scu(ctx)
    if grid is None or not _figure_ok(margin):
        return None
    return _cut("est. %s for %s SCU" % (_signed_money(margin * grid), scu(grid)), MAX_LINE)


def _place_prices(ctx, what, place):
    """What a terminal at `place` charges (`buy`) and pays (`sell`) for `what`, as the goods table
    counts a figure: `RefData.goods_prices`' `at[place]` (the addendum's DK2: the place's lowest buy
    and highest sell, each with its own row's day). {"buy", "sell"}, each (figure, raw day) or None;
    None when no row there counts. `what` goes through `commodity_name` (a log's or a plan's name)."""
    if not isinstance(place, str) or not place:
        return None
    name = ctx.ref.commodity_name(what)
    p = ctx.ref.goods_prices(name) if name else None
    v = p.get("at", {}).get(place) if isinstance(p, dict) else None
    if not isinstance(v, dict):
        return None
    out = {side: (v.get(side), v.get(side + "_date")) for side in ("buy", "sell")}
    out = {side: f if _figure_ok(f[0]) and _day_ok(f[1]) else None for side, f in out.items()}
    return out if out["buy"] or out["sell"] else None


def _at_here(ctx, key, days, sell=True):
    """A card's `at_here`: what a terminal where the user stands charges and pays, {"buy", "sell"},
    each {"price", "date"} or None; None with no place or no counted row there. Adds the raw days
    shown to `days`."""
    pp = _place_prices(ctx, key, ctx.f.here)
    if pp is None:
        return None
    out = {}
    for side in ("buy", "sell") if sell else ("buy",):     # H-M8: `sell` False leaves it None
        f = pp[side]
        out[side] = {"price": money(f[0]), "date": _day(f[1])} if f else None
        if f:
            days.append(f[1])
    out.setdefault("sell", None)
    return out


def _goods_card(ctx, key, days, omit=frozenset()):
    """One picked good's card (ruling U106): `catalogs.goods_card`'s key, buy, sell and margin (its
    `days` taken off and added to `days`), `for_ship` and `at_here`; a good with no counted price is
    the empty card."""
    mine = []
    card = catalogs.goods_card(ctx.ref, ctx.names, key, ctx.f.here)
    if card is None:
        card = {"key": key, "buy": None, "sell": None, "margin": None}
    else:
        mine += card.pop("days", None) or []
    gone = bool(omit) and _ckey(ctx, key) in omit       # H-M8: its sell side is the hold's sell rows
    if gone:
        if card.get("sell"):
            mine = mine[:-1]                 # the days are the buy's, then the sell's
        card.update(sell=None, margin=None)
    margin = card["margin"]["value"] if isinstance(card.get("margin"), dict) else None
    card["for_ship"] = _for_ship(ctx, margin) if card["margin"] else None
    card["at_here"] = _at_here(ctx, key, mine, sell=not gone)
    days += mine
    return card


def _goods(ctx, omit=frozenset()):
    """Cargo's `goods` and `goods_from` (ruling U106): a card per picked good showing, in the picked
    order; a card that raises costs that card only. `goods_from` names the source and the newest day
    shown (`catalogs.prices_from`), None with none."""
    cards, days = [], []
    for key in _goods_showing(ctx):
        card = _guard(lambda: _goods_card(ctx, key, days, omit))
        if card is not None:
            cards.append(card)
    return cards, catalogs.prices_from(days)


def _goods_line(ctx, goods):
    """The line over the cards (the addendum's DK1), as Mining's `ores_line` for picked ores: "Your
    picks · 4:11 PM" with the time the goods group was picked, "Your picks" with none; None with no card."""
    if not goods:
        return None
    t = _picked_time(_goods_group(ctx).get("text"))
    return "Your picks · %s" % t if t else "Your picks"


def _buy_here(ctx, goods, omit=frozenset()):
    """`buy_here` (ruling U107): what the terminal where the user stands sells that pays more at
    another place, while no goods card shows and the plan does not speak; None otherwise or with no
    row. A row: the good's lowest dated buy here (`RefData.sells`), the best dated sell at another
    place (the first entry of `best_prices` with a day 'YYYY-MM-DD' whose place is not here), the
    margin above 0, `for_ship`. The highest margin first, ties by name; at most MAX_BUY_HERE."""
    here = ctx.f.here
    if not isinstance(here, str) or not here or goods or _goods_showing(ctx) or _goods_group(ctx).get("showing") == "plan":
        return None
    found = []
    for e in ctx.ref.sells(here):
        what = e["commodity"]
        if omit and _ckey(ctx, what) in omit:      # plan T964 H-M8
            continue
        s = next((x for x in ctx.ref.best_prices(what) if x["place"] != here and _day_ok(x.get("date"))), None)
        if s is None or not s["sell"] - e["buy"] > 0:
            continue
        found.append((s["sell"] - e["buy"], what, e, s))
    if not found:
        return None
    found.sort(key=lambda r: (-r[0], str(r[1]).casefold(), str(r[1])))
    rows, days = [], []
    for m, what, e, s in found[:MAX_BUY_HERE]:
        days += [e["date"], s["date"]]
        rows.append({"what": _cut(what, MAX_NAME_TEXT), "buy": money(e["buy"]), "date": _day(e["date"]),
                     "sell": {"price": money(s["sell"]), "at": _place_short(ctx, s["place"]),
                              "system": catalog.cut(s.get("system"), MAX_NAME_TEXT), "date": _day(s["date"])},
                     "margin": "%s a SCU" % _signed_money(m), "for_ship": _for_ship(ctx, m)})
    where = ctx.names.place_name(here)
    return {"where": _cut(where, MAX_LINE) if isinstance(where, str) and where else None, "rows": rows,
            "more": len(found) - len(rows), "from": catalogs.prices_from(days)}


def _trade_what(r):
    c = r.get("commodity")
    return _cut(c, MAX_NAME_TEXT) if isinstance(c, str) and c.strip() else "a commodity"


def _trade_row(ctx, r):
    """One `trades` row: a counted commodity buy or sale in words. A buy's quantity is SCU (its line
    gives the unit); a sale's only when its line gave cSCU (`scu_verified`), else its bare number is
    `logged`, "8 as logged", the words `selling_view` uses (T183, T186)."""
    buy = r["kind"] == "commodity_buy"
    n = _num(r.get("scu"))
    logged = None
    if buy or r.get("scu_verified") is True:
        amount = scu(n) if n is not None else None
    else:
        amount = None
        if n is not None:
            unit = _quantity(r["quantity"] if isinstance(r.get("quantity"), str) else None)[1]
            logged = "%s%s as logged" % (scu(n), " " + unit if unit else "")
    place = ctx.state.shop_info(r).get("place_name")
    price = _num(r.get("price"))
    return {"did": "Bought" if buy else "Sold", "what": _trade_what(r), "scu": amount, "logged": logged,
            "amount": money(price) if price is not None else None,
            "at": _cut(place, MAX_NAME_TEXT) if isinstance(place, str) and place else None,
            "text": ctx.when(r["t"])}


def _last_session(ctx):
    """`trades.last_session` (ruling U108; the addendum's DK4): the ledger hint's `bought`, the buy the
    last session ended on with no sale logged, as one line that names the commodity; None with none.
    The hint's `t` is an ISO time (`ledger._bought`), worded as its local day, "Dec 7"."""
    b = ctx.ledger.get("bought") if isinstance(ctx.ledger, dict) else None
    if not isinstance(b, dict):
        return None
    c = b.get("commodity")
    what = _cut(c, MAX_NAME_TEXT) if isinstance(c, str) and c.strip() else "a commodity"
    n = _num(b.get("scu"))
    place = b.get("place") if isinstance(b.get("place"), str) and b["place"].strip() else None
    t = parse_time(b.get("t"))
    d = _guard(lambda: short_day(t, ctx.tz)) if t is not None else None
    text = "Last session: bought %s%s%s, no sale logged" % (
        "%s SCU of %s" % (scu(n), what) if n is not None else what,
        " at %s" % _cut(place, MAX_NAME_TEXT) if place else "", ", %s" % d if d else "")
    return {"what": what, "text": _cut(text, MAX_LINE)}


def _trades(ctx):
    """`trades` (ruling U108): this session's counted commodity buys and sales (result None or
    "Success"), the newest first, at most MAX_TRADE_ROWS; the sums over all of them, null when the
    state's trade list is at its cap (`config.MAX_TRADES`: no sum is whole); per resource its newest
    buy with no counted sale of it after (`open`, `State._bought_now`'s rule for every resource);
    `last_session` from the ledger hint. None with no row and no `last_session`."""
    st = ctx.state
    rows = [r for r in st.trade if r.get("kind") in ("commodity_buy", "commodity_sell") and r.get("result") in COUNTED]
    last = _guard(lambda: _last_session(ctx))
    if not rows and last is None:
        return None
    newest = rows[::-1]
    shown = [x for x in (_guard(lambda: _trade_row(ctx, r)) for r in newest[:MAX_TRADE_ROWS]) if x is not None]
    whole = len(st.trade) < config.MAX_TRADES
    spent = [_num(r.get("price")) for r in rows if r["kind"] == "commodity_buy"]
    earned = [_num(r.get("price")) for r in rows if r["kind"] == "commodity_sell"]
    spent = sum(x for x in spent if x is not None) if spent and whole else None
    earned = sum(x for x in earned if x is not None) if earned and whole else None
    net = (earned or 0) - (spent or 0) if whole and (spent is not None or earned is not None) else None
    opens, sold, seen = [], set(), set()
    for r in newest:
        if r["kind"] == "commodity_sell":
            sold.add(r.get("item"))
        elif r.get("item") not in sold and r.get("item") not in seen:
            seen.add(r.get("item"))
            opens.append({"what": _trade_what(r), "text": _cut("Bought %s, no sale logged since" % ctx.when(r["t"]), MAX_LINE)})
    return {"rows": shown, "more": max(0, len(rows) - MAX_TRADE_ROWS),
            "spent": money(spent) if spent is not None else None,
            "earned": money(earned) if earned is not None else None,
            "net": _signed_money(net) if net is not None else None,
            "open": opens[:MAX_OPEN], "last_session": last}


def _cargo_trade(ctx, omit=frozenset()):
    """Cargo's keys of stage CG1b, each in a guard of its own."""
    goods, goods_from = _guard(lambda: _goods(ctx, omit), ([], None))
    return {"goods": goods, "goods_from": goods_from,
            "goods_line": _guard(lambda: _goods_line(ctx, goods)),
            "buy_here": _guard(lambda: _buy_here(ctx, goods, omit)),
            "trades": _guard(lambda: _trades(ctx))}


# ---------------------------------------------------------------------------- the trade desk (plan T943 TD3)
#
# Cargo's `desk` and `run` and Travel's `run_there` (plan T943 R-M1 to R-M7, R-N3), from the service's
# `hints["trade"]` as `board.build` puts it on the context (`ctx.trade`): `{"enabled", "state", "since",
# "answer", "failed", "pin", "budget", "budget_read"}`. `answer` is the trimmed object of R-S6 (the reader's
# `routes` and `market` JSON under their own key names, every row with its `key`), `pin` the `trade_pin` of
# R-N2 with its `done` times set by the service. Nothing in either is trusted: a key that is missing or of
# the wrong type reads as unknown ("?" or null), never as a default. Every age is worded at this build from
# the report's own time and the context's clock (R-M4). With no hint, or the desk off, all three keys are
# null and Cargo and Travel are as before (R-M7).

DESK_STALE_S = 15 * 60          # R-M1: `asked.stale` from 15 minutes after the answer (plan T943 D8)
MAX_DESK_ROWS = 4               # `desk.rows`: CargoDeck's rows after `best`; `more` counts the rest
MAX_OWN_ROWS = 3                # `desk.own.rows`
MAX_MARKET_ROWS = 6             # `desk.market.rows`
MAX_ROW_NOTES = 3               # a row's `check.notes` (the service keeps 3)
MAX_ROW_FLAGS = 4               # an own or market row's `flags` (the service keeps 4)
PRICE_MOVED = 0.02              # R-M5: a pinned price that moved by more than this is `changed`
DESK_RULE = "auto-load at both ends"
DESK_ASK_FIRST, DESK_ASK_AGAIN = "Find routes", "Ask again"
DESK_NEVER = ("A press asks UEX, sc-trade.tools and SC CargoDeck for this ship's routes; "   # ruling G3
              "it goes online.")
DESK_NO_SHIP = "No ship known yet: routes for a ship are not asked. Margins and the market are."   # plan T998 M-M6
DESK_NO_SHIP_HOW = "no ship known"               # M-M6: `for.ship_how` with no ship (`for.ship` null)
DESK_NO_ROUTE = "No route for this ship and budget."
DESK_CD_NO_ROW = ("CargoDeck found no route for this ship and budget; "      # the lead's ruling on review T951 F-g
                  "this is the reader's own ranking.")
DESK_SHIP_HOWS = ("aboard", "on the kiosk", "last aboard", "last flown")    # the hint's `ship_how`
                                                  # (tradedesk.SHIP_HOWS; plan T964 H-V9, H-M11)
DESK_NO_PASS = "None of these rows passes the check."
DESK_OWN_EMPTY = "The reader found no route of its own."          # ruling G4: `own.empty`
DESK_NO_BALANCE = "none, balance not known"       # the lead's words for a press with no balance (Q3)
DESK_CD_TEXT, DESK_OWN_TEXT = "CargoDeck's ranking, checked", "The reader's own ranking"
DESK_OWN_SUB = "minutes assumed, no fee or fuel counted"
DESK_CD_NET, DESK_OWN_NET = "CargoDeck's, after its fees and fuel", "the reader's, minutes assumed"
# Plan T1000 T1: the balance stays on this PC, so CargoDeck ranks for any budget and the reader cuts its rows to
# the balance. A cut row's net and aUEC/h are worked out here; when a row was cut the order is the reader's.
DESK_CD_NET_HERE = "worked out here for what the balance buys"
DESK_CD_TEXT_HERE = "CargoDeck's routes, checked, ranked here for the balance"
DESK_CD_LEFT = "%d not affordable with the balance"
DESK_MARKET_SUB = "Sell price against UEX's average"
DESK_MARKET_EMPTY = "No sell price is 2 % or more off its average."
DESK_FROM_STORE = "the Guide's record"            # R-S3 step 2: the reader took the store's place
RUN_SOURCE = {"cd": "CargoDeck's row, checked", "own": "The reader's own row",
              "margins": "The reader's margins"}                 # plan T998 M-N2, M-N3: a margin row's pin
CD_ANSWERED = ("ok", "cached", "file")            # CargoDeck answered (plan T938 R-K8, `cdcheck.ANSWERED`)
VERDICTS = ("ok", "differs", "unconfirmed", "no stock", "unknown")      # plan T938 R-V3
WARN_VERDICTS = ("differs", "no stock", "unconfirmed", "unknown")       # R-M2: `check.tone` "warn"
SRC_WORDS = {"UEX": "UEX", "SCTT": "SCTT", "CD": "scan", "Player Scan": "scan",   # R-M2's `src`
             "log": "log"}                     # plan T964 H-M5: a sell pin's buy step is the log's
ROW_KEY = re.compile(r"r[0-9a-f]{24}")            # R-N1: a desk row's key


def _desk_hint(ctx):
    """The service's `hints["trade"]` while the desk is on, else None (R-M7)."""
    t = getattr(ctx, "trade", None)
    return t if isinstance(t, dict) and t.get("enabled") is True else None


def _obj(x):
    return x if isinstance(x, dict) else {}


def _items(x, n=None):
    out = [v for v in x if isinstance(v, dict)] if isinstance(x, list) else []
    return out if n is None else out[:n]


def _text(x, n=MAX_NAME_TEXT):
    """A non-empty string, cut to `n`, else None."""
    return _cut(x.strip(), n) if isinstance(x, str) and x.strip() else None


def _words(x, n=MAX_ROW_FLAGS):
    return [_cut(v.strip(), MAX_NAME_TEXT) for v in x if isinstance(v, str) and v.strip()][:n] \
        if isinstance(x, list) else []


def _row_key(r):
    k = r.get("key")
    return k if isinstance(k, str) and ROW_KEY.fullmatch(k) else None


def _answer(t):
    """The answer in hand: the R-S6 object when it holds a `routes` object, else None."""
    a = t.get("answer")
    return a if isinstance(a, dict) and isinstance(_obj(a.get("routes")).get("obj"), dict) else None


def _held(t):
    """The answer in hand whichever of its children answered (plan T998 M-V4, M-V6): `_answer`'s, or one of
    schema 3 that holds a `margins` part (an answer or a failure) when `routes` failed or was not run (no ship).
    A schema 1 or 2 answer without `routes` reads as before (None). The desk's `state`, `asked`, `ask_word`,
    `mismatch` and `market` follow it, so that the margins block has the desk's age (M-M1)."""
    a = t.get("answer")
    return a if _answer(t) is not None or (isinstance(a, dict) and isinstance(a.get("margins"), dict)) else None


def _routes_failed(held):
    """The reason of a failed `routes` child in the answer in hand (M-V4: `{"exit": N, "reason": ...}`), else None."""
    r = _obj(held).get("routes") if isinstance(held, dict) else None
    if not isinstance(r, dict) or isinstance(r.get("obj"), dict) or "exit" not in r:
        return None
    return _text(r.get("reason"), MAX_LINE) or "the reason is not known"


def _desk_age(ctx, ts=None, age_h=None, asked_t=None):
    """R-M4: a report's age at this build in the reader's short form ('40m', '5h', '2d'): from its own
    time `ts` when it has one, else its age when asked plus the time since; '?' when neither is known."""
    t = parse_time(ts)
    if t is None:
        a = _num(age_h)
        if a is None or a < 0 or asked_t is None:
            return "?"
        t = asked_t - a * 3600
    h = max(0.0, ctx.now - t) / 3600
    return "%dm" % int(h * 60) if h < 1 else "%dh" % int(h) if h < 24 else "%dd" % int(h // 24)


def _ago(ctx, t):
    """'3 min ago', '2h ago', '1d ago' (the reader's own words for a cached answer)."""
    m = int(max(0.0, ctx.now - t) // 60)
    return "%d min ago" % m if m < 60 else "%dh ago" % (m // 60) if m < 24 * 60 else "%dd ago" % (m // 1440)


def _desk_money(x):
    v = _num(x)
    return money(v) if v is not None else "?"


def _load_text(x):
    v = _num(x)
    return "%s SCU" % scu(v) if v is not None and v > 0 else "?"


def _minutes_text(x):
    v = _num(x)
    return "%s min" % scu(round(v, 1)) if v is not None and v >= 0 else "?"


def _start_text(x):
    v = _num(x)
    return "+%d min" % round(v) if v is not None and v >= 0 else "?"


def _src_word(s):
    return SRC_WORDS.get(s, "?") if isinstance(s, str) else "?"


def _desk_here(ctx, name):
    here = ctx.f.here
    at = ctx.names.find_place(name) if name and here else None
    return bool(at and at == here)


def _here_word(ctx):
    """The name of the user's place (the log's, as `ctx.f.here` judges it), cut, or None."""
    loc = ctx.state.location
    return _text(alone(ctx.state, loc["code"])) if ctx.f.here and loc and loc["left"] is None else None


def _desk_balance(ctx):
    """The balance the stream gives (as `readouts.balance` reads it), or None."""
    m = ctx.f.readouts
    b = m.get("balance") if isinstance(m, dict) else None
    return b if isinstance(b, int) and not isinstance(b, bool) and 0 <= b <= MAX_BALANCE else None


def _over(cost, balance):
    return None if cost is None or balance is None else cost > balance


def _cost(legs):
    """Load times buy price over the legs; None when any is unknown."""
    total = 0
    for leg in legs:
        load, price = _num(leg.get("load")), _num(_obj(leg.get("buy")).get("price"))
        if load is None or price is None or load < 0 or price < 0:
            return None
        total += load * price
    return total if legs else None


def _desk_check(c):
    """R-M2's `check`: CargoDeck's row's verdict (plan T938 R-V3), "unknown" for anything else."""
    c = _obj(c)
    v = c.get("verdict") if c.get("verdict") in VERDICTS else "unknown"
    return {"verdict": v, "tone": "warn" if v in WARN_VERDICTS else None,
            "detail": _text(c.get("detail"), MAX_LINE) if v == "differs" else None,
            "notes": _words(c.get("notes"), MAX_ROW_NOTES)}


def _end(ctx, place, system, price, age, src):
    place = _text(place)
    return {"place": place or "?", "system": _text(system) or "?", "price": _desk_money(price), "age": age,
            "src": _src_word(src), "here": _desk_here(ctx, place)}


def _cd_end(ctx, e, asked_t):
    """An end of CargoDeck's row: its station and price, the matching report's age and source (plan T938
    R-V2), CargoDeck's own stated source when no report of ours matches."""
    m = e.get("match") if isinstance(e.get("match"), dict) else None
    age = _desk_age(ctx, None, m.get("age_h"), asked_t) if m else "?"
    return _end(ctx, e.get("name"), e.get("system"), e.get("price"), age, m.get("src") if m else e.get("source"))


def _own_end(ctx, e, asked_t):
    """An end of the reader's own leg: its terminal (the reader's display name) and figure."""
    return _end(ctx, e.get("terminal"), e.get("system"), e.get("price"),
                _desk_age(ctx, e.get("ts_utc"), e.get("age_h"), asked_t), e.get("src"))


def _desk_row(ctx, r, asked_t, balance, pin_key):
    """R-M2: one of CargoDeck's rows, checked by the reader."""
    buy, sell = _obj(r.get("buy")), _obj(r.get("sell"))
    rank, key = _whole(r.get("rank")), _row_key(r)
    cost = _cost([{"load": r.get("load"), "buy": buy}])
    return {"key": key, "rank": rank, "commodity": _text(r.get("commodity")) or "?", "load": _load_text(r.get("load")),
            "buy": _cd_end(ctx, buy, asked_t), "sell": _cd_end(ctx, sell, asked_t),
            "cost": _desk_money(cost), "over_balance": _over(cost, balance),
            "net": _desk_money(r.get("net_profit")),
            "net_how": DESK_CD_NET_HERE if isinstance(r.get("capped"), dict) else DESK_CD_NET,     # plan T1000 T1
            "minutes": _minutes_text(r.get("minutes")), **_fee(r),
            "per_hour": _desk_money(r.get("profit_per_hour")), "start": _start_text(r.get("start_minutes")),
            "jump": r.get("jump") if isinstance(r.get("jump"), bool) else None,
            "check": _desk_check(r.get("check")), "pinned": key is not None and key == pin_key}


def _fee(r):
    """A desk row's `fee`, a key only when known (T1079): the kiosks' loading fee for both ends, the reader's estimate from the game's own figures,
    never inside the net the row shows; with CargoDeck's own figure, which its net has taken off, beside it."""
    ours, theirs = _num(r.get("loading_fee")), _num(r.get("fees"))
    if ours is None:
        return {}
    return {"fee": "loading fee, rough est. %s, both ends%s" % (money(ours), " (CargoDeck took off %s)" % money(theirs) if theirs else "")}


def _own_leg(ctx, leg, asked_t):
    return {"commodity": _text(leg.get("commodity")) or "?", "load": _load_text(leg.get("load")),
            "buy": _own_end(ctx, _obj(leg.get("buy")), asked_t), "sell": _own_end(ctx, _obj(leg.get("sell")), asked_t)}


def _own_row(ctx, r, rank, asked_t, balance, pin_key):
    """R-M2's own row: one of the reader's own (a leg, or a circuit with its two `legs`), `rank` its place
    in the reader's table; no `check`, the reader's `flags`."""
    legs = _items(r.get("legs"), 2)
    circuit = r.get("kind") == "circuit" and len(legs) == 2
    shown = [_own_leg(ctx, x, asked_t) for x in (legs if circuit else legs[:1])]
    first = shown[0] if shown else {"commodity": "?", "load": "?", "buy": _own_end(ctx, {}, asked_t),
                                     "sell": _own_end(ctx, {}, asked_t)}
    jumps = [_num(x.get("jumps")) for x in (legs if circuit else legs[:1])]
    key = _row_key(r)
    cost = _cost(legs if circuit else legs[:1])
    return {"key": key, "rank": rank,
            "commodity": ", then ".join(x["commodity"] for x in shown) if circuit else first["commodity"],
            "load": first["load"], "buy": first["buy"], "sell": first["sell"],
            "cost": _desk_money(cost), "over_balance": _over(cost, balance),
            "net": _desk_money(r.get("profit")), "net_how": DESK_OWN_NET, "minutes": _minutes_text(r.get("minutes")), **_fee(r),
            "per_hour": _desk_money(r.get("profit_per_hour")), "start": _start_text(r.get("start_minutes")),
            "jump": None if not jumps or None in jumps else any(j > 0 for j in jumps),
            "check": None, "flags": _words(r.get("flags")), "legs": shown if circuit else None,
            "pinned": key is not None and key == pin_key}


def _market_row(ctx, r, asked_t):
    """R-M3: one commodity at its best-paying terminal against UEX's average there."""
    c = _num(r.get("change_pct"))
    return {"commodity": _text(r.get("commodity")) or "?", "price": _desk_money(r.get("price")),
            "change": "%+.1f %%" % c if c is not None else "?",
            "dir": None if c is None or c == 0 else "up" if c > 0 else "down",
            "place": _text(r.get("place")) or "?", "system": _text(r.get("system")) or "?",
            "age": _desk_age(ctx, r.get("ts_utc"), r.get("age_h"), asked_t), "src": _src_word(r.get("src")),
            "flags": _words(r.get("flags"))}


def _rows(make, items):
    """Each row in a guard of its own: a row that cannot be worded is left out, the others stay in order."""
    return [x for x in (_guard(lambda r=r, i=i: make(r, i)) for i, r in enumerate(items)) if x is not None]


def _pin_key(t):
    pin = t.get("pin")
    return _row_key(pin) if isinstance(pin, dict) else None


def _cd_answered(robj):
    cd = robj.get("cargodeck")
    return isinstance(cd, dict) and cd.get("state") in CD_ANSWERED


def _desk_ship(ctx, t):
    """The ship a press now would send, and where it came from: the hint's `ship` and `ship_how` (the
    service's own pick, `Service._td_ship`, so that the model and the service agree: review T951 F-e), as
    (name or None, "aboard" | "last flown" | None). Only a hint with no `ship` key (one made before the
    hint carried it) falls back to the seated ship, (`_ship_name(ctx)`, None)."""
    if "ship" not in t:
        return _ship_name(ctx), None
    name = _text(t.get("ship"))
    how = t.get("ship_how")
    return name, (how if name is not None and how in DESK_SHIP_HOWS else None)


def _desk_for(ctx, t, ans, robj):
    """R-M1's `for`: what the answer in hand was asked for, or with none what a press would ask for now
    (the ship as the service would send it, `_desk_ship`)."""
    seated = bool(ctx.f.seated)
    ship_how = None if seated else "last flown"
    if ans is not None:
        fa = _obj(ans.get("for"))
        ship = _text(fa.get("ship")) or "?"
        hold = _load_text(_obj(robj.get("ship")).get("cargo_scu"))
        how = fa.get("start_how")
        start = robj.get("start") if isinstance(robj.get("start"), dict) else {}
        place = (_text(start.get("name")) or _text(fa.get("place")) or "?") if how in ("log", "store") else None
        from_how = None if how == "log" else DESK_FROM_STORE if how == "store" else "?"
        budget, read = fa.get("budget"), fa.get("budget_read")
        if fa.get("ship_how") in DESK_SHIP_HOWS[1:]:      # plan T964 H-V5, H-M11: how the answer's ship was found
            ship_how = fa["ship_how"]
    else:
        name, how = _desk_ship(ctx, t)
        ship = name                         # plan T998 M-M6: null with no ship, `ship_how` saying so
        if "ship" in t:                     # the hint says where the ship came from
            ship_how = how if how in DESK_SHIP_HOWS[1:] else None     # H-M11: "on the kiosk", "last aboard"
        if name is None:
            ship_how = DESK_NO_SHIP_HOW
        hold = _load_text(_grid_scu(ctx)) if name is not None or not _hold_askable(t) else "?"
        word = _here_word(ctx)
        place, from_how = (word, None) if word else (None, "?")
        budget, read = t.get("budget"), t.get("budget_read")
    budget = _whole(budget)
    read_t = parse_time(read) if budget is not None else None
    return {"ship": ship, "ship_how": ship_how, "hold": hold,
            "from": place, "from_how": from_how,
            "budget": money(budget) if budget is not None and budget > 0 else DESK_NO_BALANCE,
            "budget_read": "balance read %s" % ctx.when(read_t) if read_t is not None and budget else None,
            "rule": DESK_RULE}


def _mismatch(ctx, ans):
    """R-M1's `mismatch`: one sentence naming only what differs between the answer's ship and place and
    the state's now; None when nothing known differs."""
    fa = _obj(ans.get("for"))
    a_ship, n_ship = _text(fa.get("ship")), _ship_name(ctx)
    ship = bool(a_ship and n_ship and norm(a_ship) != norm(n_ship))
    a_place, here = _text(fa.get("place")), ctx.f.here
    place = bool(a_place and here and ctx.names.find_place(a_place) != here)
    now_place = (_here_word(ctx) or "?") if place else None
    if ship and place:
        text = "Asked for %s at %s; you are now in the %s at %s." % (a_ship, a_place, n_ship, now_place)
    elif ship:
        text = "Asked for %s; you are now in the %s." % (a_ship, n_ship)
    elif place:
        text = "Asked at %s; you are now at %s." % (a_place, now_place)
    else:
        return None
    return _cut(text, MAX_LINE)


def _desk_market(ctx, ans, asked_t):
    """R-M3: null when the market command failed (an exit other than 0 or 4, or no object)."""
    m = _obj(ans.get("market"))
    obj = m.get("obj")
    if m.get("exit") not in (0, 4) or isinstance(m.get("exit"), bool) or not isinstance(obj, dict):
        return None
    rows = _rows(lambda r, i: _market_row(ctx, r, asked_t), _items(obj.get("rows")))
    return {"sub": DESK_MARKET_SUB, "rows": rows[:MAX_MARKET_ROWS], "more": max(0, len(rows) - MAX_MARKET_ROWS),
            "empty": None if rows else DESK_MARKET_EMPTY}


def _desk_note(ctx, t, ans, robj, ship_known, best, others, own_n=0, cd_n=0, held=None, rfail=None):
    """R-M1's `note`, `note_kind` and `note_tone` (rulings G2, G3): the one sentence that matters most, which
    row of R-M1's note table it is, and that row's tone, the first row that applies; three Nones with none.
    Plan T998 M-M6: with no ship the sentence says what a press asks; a failed `routes` child in the answer in
    hand (`rfail`, M-V4) is its reason, kind "failed", tone "warn"."""
    failed = _obj(t.get("failed"))
    fail_t = parse_time(failed.get("when"))
    held = held if held is not None else ans
    asked_t = parse_time(held.get("asked")) if held else None
    if failed and (held is None or fail_t is None or asked_t is None or fail_t > asked_t):
        return (_cut("Could not ask at %s: %s" % (ctx.when(fail_t) or "?", _text(failed.get("reason"), MAX_LINE)
                                                   or "the reason is not known"), MAX_LINE), "failed", "warn")
    if not ship_known:
        if _hold_askable(t):                 # plan T964 H-M11: a press still asks where the load sells
            a = t.get("answer")
            sold = isinstance(a, dict) and a.get("routes") is None and isinstance(a.get("sell"), dict)
            return (DESK_NO_SHIP_SELL if sold else DESK_NO_SHIP_HOLD), "no_ship", None
        return DESK_NO_SHIP, "no_ship", None
    if rfail is not None:
        return _cut(rfail, MAX_LINE), "failed", "warn"
    if ans is None:
        return DESK_NEVER, "never", None
    if not _cd_answered(robj):
        cd = robj.get("cargodeck")
        reason = _text(cd.get("reason"), 40) if isinstance(cd, dict) else None
        if isinstance(cd, dict) and cd.get("state") != "skipped":
            if best is None and not others:          # the reader has no row either
                return ("CargoDeck's route finder did not answer (%s), and the reader found no route."
                        % (reason or "?"), "no_cd", "warn")
            return ("CargoDeck's route finder did not answer (%s); this is the reader's own ranking."
                    % (reason or "?"), "no_cd", "warn")
        return "CargoDeck was not asked; this is the reader's own ranking.", "no_cd", "warn"
    if not cd_n:                             # CargoDeck answered with no row (decided from its rows: the
        return (DESK_CD_NO_ROW, "no_cd", "warn") if own_n else (DESK_NO_ROUTE, "no_route", None)   # reader's lead)
    w = _obj(ans.get("routes")).get("exit") == 4 and next(iter(_words(robj.get("warnings"), 1)), None)
    return (_cut(w, MAX_LINE), "warning", "warn") if w else (None, None, None)


def _desk(ctx):
    """Cargo's `desk` (plan T943 R-M1, section 4.6), or None while the desk is off."""
    t = _desk_hint(ctx)
    if t is None:
        return None
    ans, held = _answer(t), _held(t)          # plan T998 M-V4: `held` also when `routes` failed or was not run
    robj = _obj(_obj(ans.get("routes")).get("obj")) if ans else {}
    asked_t = parse_time(held.get("asked")) if held else None
    since_t = parse_time(t.get("since"))
    since = t.get("since") if since_t is not None else None
    busy = {"since": since, "text": "Asking", "when": (ctx.when(since_t) or "?") if since_t is not None else "?"} \
        if t.get("state") == "asking" else None
    state = "ok" if held else "failed" if isinstance(t.get("failed"), dict) else "never"
    ship_known = _desk_ship(ctx, t)[0] is not None      # the ship a press would send (review T951 F-e)
    pin_key, balance = _pin_key(t), _desk_balance(ctx)
    best = best_note = own = source = None
    others, own_rows, cd_n = [], [], 0
    if ans is not None:
        own_rows = _rows(lambda r, i: _own_row(ctx, r, i + 1, asked_t, balance, pin_key), _items(robj.get("rows")))
        if _cd_answered(robj):
            cd = robj["cargodeck"]
            rows = _rows(lambda r, i: _desk_row(ctx, r, asked_t, balance, pin_key), _items(cd.get("rows")))
            cd_n = len(rows)
        if _cd_answered(robj) and (rows or not own_rows):
            bc = _whole(cd.get("best_confirmed"))
            at = next((i for i, r in enumerate(rows) if bc is not None and r["rank"] == bc), None)
            if at is not None:
                best, others = rows[at], rows[:at] + rows[at + 1:]
            elif rows:
                best, best_note, others = rows[0], DESK_NO_PASS, rows[1:]
            start = _text(_obj(robj.get("start")).get("name"))
            own = {"title": _cut("From %s, by the reader" % (start or "?"), MAX_LINE), "sub": DESK_OWN_SUB,
                   "rows": own_rows[:MAX_OWN_ROWS], "more": max(0, len(own_rows) - MAX_OWN_ROWS),
                   "empty": None if own_rows else DESK_OWN_EMPTY}
            data_t = parse_time(cd.get("updated_utc"))
            lb = _obj(cd.get("local_budget"))                  # plan T1000 T1: what the balance did here
            cut_n, left_n = _whole(lb.get("capped")) or 0, _whole(lb.get("left_out")) or 0
            sub = "patch %s · its data of %s" % (_text(cd.get("patch"), 20) or "?", ctx.when(data_t) if data_t else "?")
            source = {"kind": "cd", "text": DESK_CD_TEXT_HERE if cut_n > 0 else DESK_CD_TEXT,
                      "sub": _cut(sub + (" · " + DESK_CD_LEFT % left_n if left_n > 0 else ""), MAX_LINE)}
        else:                                # CargoDeck did not answer, or (the lead's ruling after T954) it
            best, others = (own_rows[0], own_rows[1:]) if own_rows else (None, [])     # answered with no row
            source = {"kind": "own", "text": DESK_OWN_TEXT, "sub": DESK_OWN_SUB}       # while the reader has rows
    note, note_kind, note_tone = _desk_note(ctx, t, ans, robj, ship_known, best, others, len(own_rows), cd_n,
                                            held, _routes_failed(held))
    out = {"state": state, "can_ask": busy is None,     # plan T998 M-M6: never false for want of a ship or a hold
            "ask_word": DESK_ASK_FIRST if state == "never" else DESK_ASK_AGAIN,
            "asked": {"text": "Asked %s" % (ctx.when(asked_t) or "?") if asked_t else "Asked ?",
                      "age": _ago(ctx, asked_t) if asked_t is not None else "?",
                      "stale": asked_t is None or ctx.now - asked_t >= DESK_STALE_S} if held else None,
            "busy": busy,
            "for": _desk_for(ctx, t, ans, robj),
            "mismatch": _mismatch(ctx, held) if held else None,
            "note": note, "note_kind": note_kind, "note_tone": note_tone,
            "source": source,
            "best": best, "best_note": best_note,
            "rows": others[:MAX_DESK_ROWS], "more": max(0, len(others) - MAX_DESK_ROWS),
            "own": own,
            "market": _guard(lambda: _desk_market(ctx, held, asked_t)) if held else None}
    if "hold" in t:                          # plan T964 H-M1, H-M6: only with the hint's `hold`
        out["hold"] = _guard(lambda: _desk_hold(ctx, t))
    return out


# -- what the log says was bought and not sold, and where it sells (plan T964 H-M1 to H-M11)
#
# `desk.hold` from the hint's `hold` (`hold.build`'s answer, plan T964 H-H7: open lots, newest buy first) and
# the answer's sell part (`answer["sell"]`, the reader's `sell --json` as the service trims it, H-V4, H-V5;
# `answer["for"]["holds"]` names what it asked about, by resource id). Built in a guard of its own: a fault costs
# `desk.hold` only, and with no `hold` key in the hint the desk is `main`'s (H-M6). Every total is worked out
# here from the hold as it is now and the row's price (H-M3, D3); every figure about money is the log's or a
# listed price, before the kiosk's loading fees (H-H8, D17): no fee is worked out. The model never says
# "aboard": it says bought, sold, listed (plan 1).

HOLD_SUB = "From the log's kiosk buys and sales; the log cannot see the cargo grid."
SELL_OLD_H = 6                  # D7: a sell price older than this many hours is in the warning look
MAX_HOLD_ASKED = tradelib.MAX_HOLDS     # H-V2: a press asks where the three largest loads sell
MAX_HOLD_GROUPS = 6             # H-M1: the three a press asks about, then three more as lines; `more` the rest
MAX_HOLD_NOTES = 3              # H-M1's `notes`
MAX_SELL_ROWS = 3               # a group's `rows` after `best`; `more` counts the rest
MAX_SELL_NOTES = 4              # a sell row's `check.notes`, an own row's `flags`
HOLD_SRC = {"cd": "CargoDeck's prices, checked, before fees", "own": "The reader's own prices, before fees"}
HOLD_SRC_SUB = "minutes assumed, no fuel counted"
HOLD_NOTE = {"unnamed": "The reference table does not name this commodity.",
             "not_asked": "Not asked about: a press asks for the three largest loads.",
             "ask": "A press of the desk's button asks where this sells.",
             "none": "No auto-loading station or city is known to buy this."}
# Why a press would not ask about a group (H-V2, review T977 finding B): past the three largest (the plan's
# sentence), a name the service does not put on a command line (`tradedesk.safe_commodity`: "E'tam", "Xa'Pyen"),
# or no amount it can send (`tradedesk.scu_arg`; a lot whose sale was not proven, ruling D22, has 0 left).
HOLD_NOT_ASKED = {"past": HOLD_NOTE["not_asked"],
                  "name": "Not asked about: the desk cannot send this name to the trade reader.",
                  "amount": "Not asked about: the log does not say how much of this is left."}
HOLD_OWN = "CargoDeck did not answer (%s); these are the reader's own prices."
HOLD_CD_NO_ROW = "CargoDeck listed no auto-loading station or city for this; these are the reader's own prices."
HOLD_MANUAL = "bought with manual loading: the log does not say where the boxes are"
HOLD_TWO = "this is the highest price two sources agree on."
ORIGINS = ("UEX", "SCTT", "scan")                  # H-T8's origins, in the reader's order
ONE_ORIGIN = ("one source", "one scan")            # D13: said by the tag's "<origin> alone"
STOCK_FULL = {6: "nearly full then", 7: "full then"}       # H-M10 as the lead's ruling D20 leaves it
HOLD_OLD_LEAD = "Read %s ago: the kiosk may pay less now, and less as your load goes in."     # D20
SELL_RUN_SOURCE = {"cd": "The log's buy; CargoDeck's price, checked", "own": "The log's buy; the reader's price"}
SELL_NET_HOW = "by the listed price, less the log's buy, before fees"     # H-M5, P19
DESK_NO_SHIP_HOLD = "No ship known yet: a press asks where your load sells."          # H-M11
DESK_NO_SHIP_SELL = "No ship known yet: routes need one; this answer is where your load sells."


def _hold_hint(t):
    h = t.get("hold") if isinstance(t, dict) else None
    return h if isinstance(h, dict) else None


def _short_age(h):
    """Hours in the reader's short form ('40m', '11h', '2d')."""
    return "%dm" % int(h * 60) if h < 1 else "%dh" % int(h) if h < 24 else "%dd" % int(h // 24)


def _hold_groups(lots):
    """The open lots by resource (a lot whose commodity is "?" alone), each group newest lot first; the groups
    ordered by what was paid for what is left, largest first (H-V2; an unknown price counts 0), ties in the
    hold's order (newest buy first)."""
    groups, by = [], {}
    for lot in lots:
        res = lot.get("resource")
        named = isinstance(res, str) and res and lot.get("commodity") not in (None, "?")
        if named and res in by:
            by[res].append(lot)
            continue
        groups.append([lot])
        if named:
            by[res] = groups[-1]

    def worth(g):
        return sum((_num(x.get("per_scu")) or 0) * (_num(x.get("left")) or 0) for x in g)
    return sorted(groups, key=lambda g: -worth(g))


def _hold_asked(h):
    """What a press of the desk's button would ask about now (H-V2), worked out by the service's own functions on
    the same hold (`hints["trade"]["hold"]` is the service's `hold.build` answer): `tradedesk.hold_groups`, then
    `tradedesk.asked_holds` (of the first three, each whose name passes `safe_commodity` and whose amount passes
    `scu_arg`; the one after a group that fails does not take its place). Returns (the set of resources a press
    asks about, {resource: the service's group} for every group it lists). One rule, so that the model never says
    a press asks about a load the service will not send, nor offers a press that can only be refused (review T977
    finding B)."""
    listed = tradelib.hold_groups(h) if isinstance(h, dict) else []
    return {g["resource"] for g in tradelib.asked_holds(listed)}, {g["resource"]: g for g in listed}


def _not_asked_why(g, asked, listed):
    """None when a press would ask about this group, else why not: "name", "amount" or "past" (HOLD_NOT_ASKED)."""
    res, name = g[0].get("resource"), g[0].get("commodity")
    if res in asked:
        return None
    if not tradelib.safe_commodity(name):
        return "name"
    if res not in listed or tradelib.scu_arg(listed[res]["scu"]) is None:
        return "amount"
    return "past"


def _hold_askable(t):
    return bool(_hold_asked(_hold_hint(t))[0])


def _figures(g):
    """A group's amounts and money: `left` (None when an amount is not sure), `of` (what was bought), `paid` for
    what is left and `per` a SCU (None when not known or not sure), `per_shown` (the logged price a SCU,
    weighted by what is left, or by what was bought when an amount is not sure)."""
    left = [_num(x.get("left")) for x in g]
    bought = [_num(x.get("scu")) for x in g]
    per = [_num(x.get("per_scu")) for x in g]
    sure = all(x.get("left_sure") is True for x in g) and None not in left
    amount = round(sum(v for v in left if v is not None), 2)
    paid = sum(p * v for p, v in zip(per, left)) if sure and None not in per else None
    w = left if sure else bought
    tw = sum(v for v in w if v is not None)
    shown = sum(p * v for p, v in zip(per, w)) / tw if None not in per and None not in w and tw > 0 else None
    return {"left": amount if sure else None, "of": round(sum(v for v in bought if v is not None), 2),
            "paid": paid, "per": paid / amount if paid is not None and amount > 0 else None, "per_shown": shown}


def _lot_time(ctx, lot):
    t = _num(lot.get("t"))
    if t is None:
        return "?"
    if lot.get("session") == "earlier":                 # D14: its day, and the page's caption says "earlier"
        return _guard(lambda: short_day(t, ctx.tz)) or "?"
    return ctx.when(t) or "?"


def _lot_place(ctx, lot):
    if lot.get("session") == "earlier":
        return _text(lot.get("place")) or "?"
    info = _guard(lambda: ctx.state.shop_info({"shop": lot.get("shop"), "at": lot.get("at")})) or {}
    return _text(info.get("place_name")) or "?"


def _class_name(ctx, ship):
    cls = ship.get("class") if isinstance(ship, dict) else None
    info = _guard(lambda: ctx.ref.ship(cls)) if isinstance(cls, str) and cls else None
    return _text(info.get("name")) if isinstance(info, dict) else None


def _sold(ctx, g, fig):
    """H-M2's `sold`: "30 sold 7:02 PM, as logged" (the sales' sum and the newest one's time), or with a sale
    that is not sure "a sale of 30 as logged" (that sale's amount); None with no sale."""
    sales = [s for x in g for s in _items(x.get("sales")) if _num(s.get("t")) is not None]
    if not sales:
        return None
    if fig["left"] is None:
        s = max((s for s in sales if s.get("sure") is not True), key=lambda s: s["t"], default=sales[-1])
        n = _num(s.get("scu"))
        return "a sale of %s as logged" % (scu(n) if n is not None else "?")
    n = sum(_num(s.get("scu")) or 0 for s in sales)
    return _cut("%s sold %s, as logged" % (scu(round(n, 2)), ctx.when(max(s["t"] for s in sales)) or "?"), MAX_LINE)


def _ship_note(ctx, lot, name):
    """State 11's sentence for a manual buy; state 10's when the user sits in another ship; else None."""
    if lot.get("auto") is False:
        return HOLD_MANUAL
    now = _ship_name(ctx) if ctx.f.seated else None
    if name and now and norm(name) != norm(now):
        return _cut("in the %s; you are in the %s" % (name, now), MAX_LINE)
    return None


def _origins(r):
    o = r.get("origins")
    return list(dict.fromkeys(x for x in o if x in ORIGINS)) if isinstance(o, list) else []


def _stock_note(r, verdict=None):
    """H-M10 under the lead's ruling D20: the stock at the report, worded only for a terminal nearly full or
    full (levels 6, 7; none beside the verdict `no stock`, which says it). Level 1 ("empty") gets no note: UEX
    gives it on 91 % of its sell rows, so it does not tell an empty terminal from a default [seen, T973]."""
    s = r.get("stock")
    lv = _whole(s.get("level")) if isinstance(s, dict) else None
    return STOCK_FULL.get(lv) if verdict != "no stock" else None


def _yours(ctx, res, place):
    """H-M9: what the kiosk paid the user a SCU at this place, from this session's newest sure sale there of
    the same resource; None with none."""
    at = ctx.names.find_place(place) if place and place != "?" else None
    if not at or res is None:
        return None
    for r in reversed(ctx.state.trade):
        if r.get("kind") != "commodity_sell" or r.get("result") not in COUNTED or holdlib.resource(r.get("item")) != res:
            continue
        n, price, box = _num(r.get("scu")), _num(r.get("price")), _num(r.get("boxes_scu"))
        sure = n is not None and n > 0 and (r.get("scu_verified") is True or (box is not None and abs(box - n) <= 0.01))
        if sure and price is not None and ctx.state.shop_info(r).get("place") == at:
            return _cut("The kiosk paid you %s a SCU here at %s, as logged." % (money(price / n), ctx.when(r["t"]) or "?"),
                        MAX_LINE)
    return None


def _hold_sell_row(ctx, r, kind, fig, res, asked_t, pin_key):
    """H-M3: one sell row, its money from the hold as it is now (`fig`)."""
    origins = _origins(r)
    a = _num(r.get("age_h"))
    h = a + max(0.0, ctx.now - asked_t) / 3600 if a is not None and a >= 0 and asked_t is not None else None
    old = h is not None and h > SELL_OLD_H
    price = _num(r.get("price"))
    if fig["left"] is None:
        fetch = takes = gain = "?"
        gv = None
    else:
        d = _num(r.get("demand"))
        take = d if d is not None and 0 < d < fig["left"] else fig["left"]
        takes = "takes %s of %s SCU" % (scu(take), scu(fig["left"])) if take < fig["left"] else None
        fv = take * price if price is not None else None
        gv = fv - take * fig["per"] if fv is not None and fig["per"] is not None else None
        fetch, gain = _desk_money(fv), (_signed_money(gv) if gv is not None else "?")
    src = " + ".join(origins) or _src_word(r.get("source") if kind == "cd" else r.get("src"))
    jumps = _num(r.get("jumps"))
    place = _text(r.get("place")) or "?"
    key = _row_key(r)
    row = {"key": key, "rank": _whole(r.get("rank")), "place": place, "system": _text(r.get("system")) or "?",
           "here": _desk_here(ctx, None if place == "?" else place),
           "price": _desk_money(price), "age": _short_age(h) if h is not None else "?", "age_tone": "warn" if old else None,
           "src": src, "fetch": fetch, "takes": takes, "gain": gain, "gain_tone": "warn" if gv is not None and gv < 0 else None,
           "trip": _minutes_text(r.get("minutes")), "jump": None if jumps is None else jumps > 0}
    if kind == "cd":
        v = r.get("verdict") if r.get("verdict") in VERDICTS else "unknown"
        one = v == "ok" and len(origins) == 1
        notes = [n for n in _words(r.get("notes"), MAX_SELL_NOTES + 2) if not (one and n in ONE_ORIGIN)]
        stock = _stock_note(r, v)
        row["check"] = {"verdict": v, "tone": "warn" if v != "ok" or one else None,
                        "detail": _text(r.get("detail"), MAX_LINE) if v != "ok" else "%s alone" % origins[0] if one else None,
                        "notes": (notes + ([stock] if stock and stock not in notes else []))[:MAX_SELL_NOTES]}
    else:
        flags = _words(r.get("flags"), MAX_SELL_NOTES + 2) + _words(r.get("notes"), MAX_SELL_NOTES + 2) + \
            [x for x in (_stock_note(r),) if x]
        row["check"], row["flags"] = None, list(dict.fromkeys(flags))[:MAX_SELL_NOTES]
    row["yours"] = _yours(ctx, res, place)
    row["pinned"] = key is not None and key == pin_key
    return row


def _passed(row, n_origins):
    """H-M7's sentence for the first row a confirmed lead passed over."""
    c = row["check"]
    if c is not None and c["verdict"] != "ok":
        why = "does not pass the check (%s)" % c["verdict"]
    else:
        why = "rests on %s alone, %s old" % (row["src"] if n_origins == 1 else "?", row["age"])
    return _cut("Rank %s, %s at %s, %s; %s" % (row["rank"] if row["rank"] is not None else "?", row["place"],
                                               row["price"], why, HOLD_TWO), MAX_LINE)


def _single(row):
    return _cut("No price is backed by a second source: this one is %s's alone, %s old." % (row["src"], row["age"]),
                MAX_LINE)


def _confirmed(row, origins):
    """H-M7: a CargoDeck row that may lead with no sentence: verdict `ok` on two origins or more (review T977
    finding C: the answer's `best_confirmed` is taken only when its row is that)."""
    c = row.get("check")
    return isinstance(c, dict) and c.get("verdict") == "ok" and len(origins) >= 2


def _hold_lead(made, kind, part):
    """H-M7: (best, best_note, the rows that do not lead). `made`: [(row model, origins)] in the source's
    order; `part`: the reader's hold (its `best_confirmed` and `best_single`)."""
    if not made:
        return None, None, []
    if kind == "cd":
        cd = _obj(part.get("cargodeck"))
        bc, bs = _whole(cd.get("best_confirmed")), _whole(cd.get("best_single"))
        at = next((i for i, (r, o) in enumerate(made) if bc is not None and r["rank"] == bc and _confirmed(r, o)),
                  None)                       # a best_confirmed that is not `ok` on two origins counts as none
        single = next((i for i, (r, o) in enumerate(made) if bs is not None and r["rank"] == bs), None)
        if at is None and single is not None:
            note, at = _single(made[single][0]), single
        elif at is None:
            note, at = DESK_NO_PASS, 0
        else:
            note = _passed(made[0][0], len(made[0][1])) if at > 0 else None
    else:
        at = next((i for i, (r, o) in enumerate(made) if len(o) >= 2), None)
        if at is None:
            note, at = _single(made[0][0]), 0
        else:
            note = _passed(made[0][0], len(made[0][1])) if at > 0 else None
    best = made[at][0]
    if note is None and best["age_tone"] == "warn":          # D20: an old lead, when H-M7 gave no sentence
        note = _cut(HOLD_OLD_LEAD % best["age"], MAX_LINE)
    return best, note, [r for i, (r, o) in enumerate(made) if i != at]


def _sell_parts(t):
    """What the answer in hand asked where it sells: (its asked time, {resource: the reader's hold object, or
    None when the answer has no part for it}, the sell part's failure reason or None)."""
    a = t.get("answer") if isinstance(t, dict) else None
    if not isinstance(a, dict):
        return None, {}, None
    holds = _items(_obj(a.get("for")).get("holds"), MAX_HOLD_ASKED)
    sell = a.get("sell")
    obj = sell.get("obj") if isinstance(sell, dict) else None
    ok = isinstance(sell, dict) and sell.get("exit") in (0, 4) and not isinstance(sell.get("exit"), bool) \
        and isinstance(obj, dict)
    reason = None if ok else (_text(sell.get("reason"), MAX_LINE) if isinstance(sell, dict) else None) or \
        "the reason is not known"
    parts = _items(obj.get("holds")) if ok else []
    out = {}
    for i, fh in enumerate(holds):
        res = holdlib.resource(fh.get("resource"))
        name = _text(fh.get("commodity"))
        if res is None:
            continue
        cands = ([parts[i]] if i < len(parts) else []) + parts
        out[res] = next((p for p in cands if name and norm(_text(p.get("commodity")) or "") == norm(name)), None)
    return parse_time(a.get("asked")), out, reason


def _hold_group(ctx, g, why, t, sell, pin_key):
    """H-M2: one group (`why`: None when a press would ask about it, else why not, `_not_asked_why`)."""
    lot, fig = g[0], _figures(g)
    name = _text(lot.get("commodity")) or "?"
    res = holdlib.resource(lot.get("resource"))
    ship = _class_name(ctx, lot.get("ship"))
    more = len(g) - 1
    seen = [x["seen"] for x in g if isinstance(x.get("seen"), dict) and _num(x["seen"].get("t")) is not None]
    check = None
    if seen:
        s = max(seen, key=lambda s: s["t"])
        stacks = [v for v in (_num(x) for x in s.get("stacks") or [] if isinstance(s.get("stacks"), list)) if v]
        if s.get("ok") is True:
            check = {"tone": None, "text": _cut("The kiosk listed %s in this ship at %s" % (
                _load_text(fig["left"]), ctx.when(s["t"]) or "?"), MAX_LINE)}
        elif s.get("ok") is False:
            check = {"tone": "warn", "text": _cut("A kiosk at %s listed other cargo in this ship (%s SCU); the log says %s." % (
                ctx.when(s["t"]) or "?", scu(round(sum(stacks), 2)), scu(fig["left"]) if fig["left"] is not None else "?"),
                MAX_LINE)}
    out = {"id": lot.get("id") if isinstance(lot.get("id"), str) and holdlib.ID_RE.fullmatch(lot["id"]) else None,
           "commodity": name, "amount": _load_text(fig["left"]), "amount_sure": fig["left"] is not None,
           "of": None, "sold": _sold(ctx, g, fig),
           "bought": _cut("Bought %s at %s%s" % (_lot_time(ctx, lot), _lot_place(ctx, lot),
                                                  " and %d more buy%s" % (more, "s" if more > 1 else "") if more else ""),
                          MAX_LINE),
           "earlier": lot.get("session") == "earlier",
           "paid": _desk_money(fig["paid"]), "per_scu": _desk_money(fig["per_shown"]),
           "ship": ship or "?", "ship_note": _ship_note(ctx, lot, ship), "check": check,
           "can_dismiss": t.get("replay") is not True,
           "state": None, "note": None, "note_kind": None, "note_tone": None, "source": None, "asked": None,
           "best": None, "best_note": None, "rows": [], "more": 0}
    out["of"] = "of %s" % scu(fig["of"]) if out["sold"] else None
    asked_t, parts, reason = sell
    if name == "?":
        state = "unnamed"
    elif res in parts and parts[res] is not None and reason is None:
        state = "ok"
    elif res in parts and reason is not None:
        state = "failed"
    elif why is not None:
        state = "not_asked"
    else:
        state = "ask"
    if state == "failed":
        out["note"], out["note_tone"] = _cut("Could not ask where this sells at %s: %s" % (
            (ctx.when(asked_t) if asked_t is not None else None) or "?", reason), MAX_LINE), "warn"
    if state == "ok":
        part = parts[res]
        cd = _obj(part.get("cargodeck"))
        cd_rows = _items(cd.get("rows")) if cd.get("state") in CD_ANSWERED else []
        own_rows = _items(part.get("rows"))
        kind, raw = ("cd", cd_rows) if cd_rows else ("own", own_rows)
        made = [(r, _origins(x)) for r, x in ((_guard(lambda x=x: _hold_sell_row(ctx, x, kind, fig, res, asked_t, pin_key)), x)
                                               for x in raw) if r is not None]
        if not made:
            state = "none"
        else:
            best, note, others = _hold_lead(made, kind, part)
            if kind == "own":
                why = _text(cd.get("reason"), 40) if cd.get("state") not in CD_ANSWERED else None
                out["note"], out["note_tone"] = (HOLD_CD_NO_ROW if cd.get("state") in CD_ANSWERED
                                                 else _cut(HOLD_OWN % (why or "?"), MAX_LINE)), "warn"
            out.update(source={"kind": kind, "text": HOLD_SRC[kind], "sub": HOLD_SRC_SUB},
                       asked={"text": "Asked %s" % (ctx.when(asked_t) or "?") if asked_t else "Asked ?",
                              "age": _ago(ctx, asked_t) if asked_t is not None else "?",
                              "stale": asked_t is None or ctx.now - asked_t >= DESK_STALE_S},
                       best=best, best_note=note, rows=others[:MAX_SELL_ROWS], more=max(0, len(others) - MAX_SELL_ROWS))
    out["state"] = state
    if state == "not_asked":
        out["note"] = HOLD_NOT_ASKED[why]
    elif state in HOLD_NOTE:
        out["note"] = HOLD_NOTE[state]
    out["note_kind"] = state if out["note"] else None
    return out


def _hold_notes(ctx, h):
    """H-M1's notes: a load lost with its ship (state 12), a kiosk list the log cannot name (13), the trade
    list at its cap (17); at most 3."""
    notes = []
    for lot in _items(h.get("lost")):
        e = _obj(lot.get("ended"))
        name = _text(lot.get("commodity")) or "?"
        notes.append({"kind": "lost", "tone": "warn", "text": _cut("%s %s was in the %s, destroyed %s (as logged)" % (
            _load_text(lot.get("left")), name, _class_name(ctx, lot.get("ship")) or "?",
            (ctx.when(e["t"]) if _num(e.get("t")) is not None else None) or "?"), MAX_LINE)})
    for n in _items(h.get("notes")):
        if n.get("kind") != "unnamed":
            continue
        stacks = [v for v in (_num(x) for x in (n.get("stacks") if isinstance(n.get("stacks"), list) else [])) if v]
        k = len(stacks)
        notes.append({"kind": "unnamed", "tone": "warn", "text": _cut(
            "A kiosk at %s listed %d load%s in the %s (%s SCU%s) the log cannot name." % (
                (ctx.when(n["t"]) if _num(n.get("t")) is not None else None) or "?", k, "s" if k != 1 else "",
                _class_name(ctx, n.get("ship")) or "?", scu(round(sum(stacks), 2)), " in all" if k > 1 else ""),
            MAX_LINE)})
    if h.get("whole") is False:
        first = next((r for r in ctx.state.trade if _num(r.get("t")) is not None), None)
        notes.append({"kind": "cap", "tone": None, "text": _cut("Trades before %s are no longer in the list." % (
            (ctx.when(first["t"]) if first else None) or "?"), MAX_LINE)})
    return notes[:MAX_HOLD_NOTES]


def _hold_gone(ctx, h):
    """H-M1's `gone`: the newest load the user took off, for the undo; None with none."""
    lot = next(iter(_items(h.get("gone"))), None)
    if lot is None or not isinstance(lot.get("id"), str) or not holdlib.ID_RE.fullmatch(lot["id"]):
        return None
    return {"id": lot["id"], "text": _cut("Taken off the desk: %s %s, bought %s" % (
        _load_text(lot.get("left")), _text(lot.get("commodity")) or "?", _lot_time(ctx, lot)), MAX_LINE)}


def _desk_hold(ctx, t):
    """H-M1: `desk.hold`, or None with no group, no note and nothing to undo (state 1)."""
    h = _hold_hint(t)
    if h is None:
        return None
    groups = _hold_groups(_items(h.get("lots")))
    sell, pin_key = _sell_parts(t), _pin_key(t)
    asked, listed = _hold_asked(h)
    shown = []
    for g in groups:
        if len(shown) < MAX_HOLD_GROUPS:
            m = _guard(lambda: _hold_group(ctx, g, _not_asked_why(g, asked, listed), t, sell, pin_key))
            if m is not None:
                shown.append(m)
    notes, gone = _hold_notes(ctx, h), _hold_gone(ctx, h)
    if not shown and not notes and gone is None:
        return None
    more = _whole(h.get("more"))
    return {"lots": shown, "more": max(0, len(groups) - len(shown)) + (more if more and more > 0 else 0),
            "notes": notes, "gone": gone, "sub": HOLD_SUB}


# -- H-M8: one sell place for a carried commodity on Cargo

def _ckey(ctx, name):
    """A commodity's name as Cargo compares it: the reference table's name, normalized; None for none."""
    if not isinstance(name, str) or not name.strip():
        return None
    c = _guard(lambda: ctx.ref.commodity_name(name))
    return norm(c if isinstance(c, str) and c.strip() else name)


def _omit(ctx, desk):
    """The commodities whose group in `desk.hold` has sell rows (`state` "ok"), as `_ckey` gives them."""
    return frozenset(_ckey(ctx, g.get("commodity")) for g in _items(_obj(_obj(desk).get("hold")).get("lots"))
                     if g.get("state") == "ok" and g.get("commodity") != "?")


def _snapshot_day(ctx, name):
    """The newest day of the reference table's dated prices for a commodity, worded ('Dec 9'), or None."""
    days = [e.get("date") for e in islice(catalog.dated_prices(ctx.ref, name), 50)]
    return _day(max(days)) if days else None


def _hold_snapshot_notes(ctx, model):
    """H-M8's last sentence: a group with no rows (`ask`, `failed`, `none`) whose commodity Cargo still prices
    from the reference table gets "Cargo's other prices are the UEX snapshot of <its day>." on its note."""
    shown = set()
    tr = _obj(model.get("trade"))
    if tr.get("best") or (isinstance(tr.get("sell"), str) and " UEX " in tr["sell"]):
        buy = next((r for r in reversed(ctx.state.trade) if r["kind"] == "commodity_buy" and r["result"] in COUNTED), None)
        shown.add(_ckey(ctx, (buy or {}).get("commodity")))
    for c in _items(model.get("goods")):
        if c.get("sell") or _obj(c.get("at_here")).get("sell"):
            shown.add(_ckey(ctx, c.get("key")))
    for r in _items(_obj(model.get("buy_here")).get("rows")):
        shown.add(_ckey(ctx, r.get("what")))
    for g in _items(_obj(_obj(model.get("desk")).get("hold")).get("lots")):
        if g.get("state") in ("ask", "failed", "none") and g.get("note") and _ckey(ctx, g.get("commodity")) in shown:
            day = _snapshot_day(ctx, g["commodity"])
            if day:
                g["note"] = _cut("%s Cargo's other prices are the UEX snapshot of %s." % (g["note"], day), MAX_LINE)


# -- the best margins (plan T998 M-M1 to M-M7)
#
# `margins_block` turns the margins part of the answer in hand (the reader's `margins --json` as the service trims
# it, plan T998 M-V5: two divisions, `within` then `out`, at most 3 rows each) into the block a page draws (M-M1).
# A pure function of what it is handed: the trimmed answer (or None), the answer's `for.system`, the hint's
# `system` (what a press now would send), the log's place now as a predicate on a place name (the desk's rule,
# `_desk_here`), the failed child's reason, and the clock. It reads no file and no state. It is called by nothing
# but its tests and the pinned run until the page stage (MG4) hangs it. Figures are text in the desk's forms
# (digits grouped, "?" for a figure the answer does not hold); an optional line is null when there is nothing to
# say. A tone is "warn" exactly where M-M2 to M-M5 say and nowhere else (M-M7): the page reads no sentence. The
# block has no age of its own: the desk's `asked`, `busy`, `can_ask` and `ask_word` serve it.

MG_DIVISIONS = ("within", "out")
MAX_MG_ROWS = 3                 # a division's rows (the service keeps 3, M-V5)
MAX_MG_ABOVE = 2                # M-M4: `above` names at most two, then "+N more"
MG_ANSWERED = ("ok", "partial")     # a division's `cargodeck.state` when CargoDeck answered (M-M2's `check`)
MG_SOURCE_CD, MG_SOURCE = "The reader's margins, checked against CargoDeck", "The reader's margins"
MG_SUB = "sell less buy a SCU, before fees \u00b7 auto-load stations only"     # the service's standing rule (M-V3)
MG_NEVER = "A press asks UEX, sc-trade.tools and SC CargoDeck for the best margins %s; it goes online."   # T1005 1
MG_CD_FAILED = "CargoDeck did not answer: not cross-checked."
MG_CD_PART = "CargoDeck answered in part: %s not cross-checked."
MG_CD_NOT_ASKED = "CargoDeck was not asked."
MG_FEES = "CargoDeck counts about %s a SCU in kiosk fees; not taken off"
# T1079: ours, from the game's own figures (tools/sctrade/fees.py [game]; that they add up is inferred): two ends' base, and
# two ends' figure of a box by its SCU; test_shops.py holds the words to that table. "Rough": the one trade it could be
# held against took 40 % more at the buy (T1084; the module's docstring)
MG_FEE_OWN = "Loading fee, rough est., both ends: 300 a trip, then about 43 a SCU in boxes of 32, 45 in 16s, 60 in 1s; not taken off"
MG_NET_HOW = "before fees"      # M-N3: a margin pin's run, its sum line the margin a SCU
MG_LEFT = (("illegal", "%d illegal"), ("unknown_legality", "%d of unknown legality"),
           ("unconfirmed", "%d unconfirmed"), ("no_stock", "%d with no stock"),
           ("manual_load", "%d with manual loading"), ("not_station", "%d at outposts"))
MG_WHY = {"no stock": "no stock at the buy kiosk by our data", "differs": "our price differs",
          "unconfirmed": "one source only", "unknown": "not in our data", "not station": "an outpost",
          "manual load": "no auto-load", "illegal": "not legal everywhere", "legality ?": "not legal everywhere",
          "no margin": "no margin by our prices"}
MG_FULL = "the buyer was full"      # M-M4: `no stock` when the reader's detail says the sell end was full
MG_RANKED = "#%s by our prices"     # M-M4: `not ranked`, the reader's own rank of the trade (ruling 4, section 15)
MG_RANK = re.compile(r"ours #([1-9][0-9]{0,2})")     # that rank's `detail`, matched whole; any other draws "?"
MG_DIFFERS, MG_DIFFERS_DETAIL = "DIFFERS", "from CargoDeck"     # M-M2: a row CargoDeck prices apart (ruling 8)


def _mg_hours(e, now, asked_t):
    """An end's age in hours at this build: from its report's own time, else its age when asked plus the time
    since (R-M4); None when neither is known."""
    t = parse_time(e.get("ts_utc"))
    if t is None:
        a = _num(e.get("age_h"))
        if a is None or a < 0 or asked_t is None:
            return None
        t = asked_t - a * 3600
    return max(0.0, now - t) / 3600


def _mg_stock(e, side):
    """M-M2's `stock` and `stock_tone` of an end."""
    s = _obj(e.get("stock"))
    lv = _whole(s.get("level"))
    if side == "buy":
        q = _num(e.get("qty"))
        if q is not None and q >= 0:
            return "%s SCU in stock" % scu(q), None
        name = _text(s.get("name"), 20)
        return ("%s stock then" % name, "warn" if lv == 2 else None) if name else (None, None)
    d = _num(e.get("demand"))
    if d is not None and d > 0:
        return "takes %s SCU" % scu(d), None
    return ("nearly full then", "warn") if lv == 6 else (None, None)


def _mg_end(e, side, here, now, asked_t):
    """M-M2's `buy` or `sell`."""
    e = _obj(e)
    place = _text(e.get("place")) or _text(e.get("terminal"))
    h = _mg_hours(e, now, asked_t)
    stock, tone = _mg_stock(e, side)
    return {"place": place or "?", "where": _text(e.get("body")), "system": _text(e.get("system")) or "?",
            "here": bool(place and callable(here) and _guard(lambda: here(place)) is True),
            "price": _desk_money(e.get("price")), "age": _short_age(h) if h is not None else "?",
            "age_tone": "warn" if h is not None and h > SELL_OLD_H else None,
            "src": " + ".join(_origins(e)) or _src_word(e.get("src")), "stock": stock, "stock_tone": tone}


def _mg_trip(r):
    """M-M2's `trip`: the jumps and the gateways in order; "?" when the game table has no path."""
    j, via = _whole(r.get("jumps")), r.get("via")
    names = [_text(v) for v in via] if isinstance(via, list) else None
    if j is None or j < 0 or names is None or None in names or len(names) != j:
        return {"jumps": None, "text": "?"}
    if j == 0:
        return {"jumps": 0, "text": None}
    return {"jumps": j, "text": _cut("%d jump%s, through the %s" % (j, "" if j == 1 else "s", ", then the ".join(names)),
                                     MAX_LINE)}


def _mg_check(r, answered):
    """M-M2's `check`, the first that applies. Every row shown passed the reader's check, so `word` is "OK" unless
    CargoDeck lists the same leg at a price more than 2 % from the reader's: then "DIFFERS" (ruling 8, section 15).
    The flag `one scan` comes first, also on a row whose CargoDeck price differs."""
    cd, word = r.get("cd"), "OK"
    if "one scan" in _words(r.get("flags"), 8):
        tone, detail = "warn", "one scan"
    elif isinstance(cd, dict):
        agrees = cd.get("agrees")
        if agrees is False:
            word, tone, detail = MG_DIFFERS, "warn", MG_DIFFERS_DETAIL
        else:
            tone, detail = (None, "CargoDeck agrees") if agrees is True else (None, "?")
    else:
        tone, detail = None, "not in CargoDeck's list" if answered else "reader only"
    return {"word": word, "tone": tone, "detail": detail}


def _mg_row(r, answered, here, now, asked_t, pin_key):
    """M-M2: one trade with its best buyer."""
    key = _row_key(r)
    m, pct, n = _num(r.get("margin")), _num(r.get("margin_pct")), _whole(r.get("more_buyers"))
    return {"key": key, "pinned": key is not None and key == pin_key, "commodity": _text(r.get("commodity")) or "?",
            "margin": _signed_money(m) if m is not None else "?",
            "margin_pct": "%d %%" % math.floor(pct + 0.5) if pct is not None else "?",
            "buy": _mg_end(r.get("buy"), "buy", here, now, asked_t),
            "sell": _mg_end(r.get("sell"), "sell", here, now, asked_t),
            "trip": _mg_trip(r), "check": _mg_check(r, answered),
            "more_buyers": "+%d other buyer%s" % (n, "" if n == 1 else "s") if n is not None and n > 0 else None}


def _mg_heads(system):
    """M-M3: the two divisions' heads, by the system the answer was asked in (anywhere mode with none)."""
    if system:
        return {"within": "In %s" % system, "out": "From %s to another system" % system}
    return {"within": "Inside one system", "out": "Between systems"}


def _mg_age_note(r, now, asked_t):
    """M-M4's `age_note` from the first row's two ends."""
    hb, hs = _mg_hours(_obj(r.get("buy")), now, asked_t), _mg_hours(_obj(r.get("sell")), now, asked_t)
    ob, os_ = hb is not None and hb > SELL_OLD_H, hs is not None and hs > SELL_OLD_H
    if ob and os_:
        return "Its prices were read up to %s ago: the kiosk has the last word." % _short_age(max(hb, hs))
    if ob or os_:
        return "Its %s price was read %s ago: the kiosk has the last word." % (
            "buy" if ob else "sell", _short_age(hb if ob else hs))
    return None


def _mg_above(cd):
    """M-M4's `above`: at most two of CargoDeck's higher rows the list does not show, then "+N more". A `not ranked`
    row words the reader's own rank from its `detail` ("ours #5" gives "#5 by our prices"), and "?" with any other
    `detail`, so a cut or hostile answer never draws its own text (ruling 4, section 15)."""
    items, more = _items(cd.get("above")), _whole(cd.get("above_more"))
    parts = []
    for a in items[:MAX_MG_ABOVE]:
        why, m, detail = a.get("why"), _num(a.get("margin")), a.get("detail")
        if why == "not ranked":
            n = MG_RANK.fullmatch(detail) if isinstance(detail, str) else None
            words = MG_RANKED % n.group(1) if n else "?"
        elif why == "no stock" and isinstance(detail, str) and "full" in detail:
            words = MG_FULL
        else:
            words = MG_WHY.get(why, "?") if isinstance(why, str) else "?"
        parts.append("%s %s (%s)" % (_text(a.get("commodity")) or "?", _signed_money(m) if m is not None else "?", words))
    rest = max(0, len(items) - MAX_MG_ABOVE) + (more if more is not None and more > 0 else 0)
    if rest:
        parts.append("+%d more" % rest)
    return _cut("CargoDeck ranks higher: " + ", ".join(parts), MAX_LINE) if parts else None


def _mg_left(lo):
    """M-M4's `left`: the non-zero `left_out` counts in words; None when all are 0 (or none is readable)."""
    lo = _obj(lo)
    parts = [w % _whole(lo.get(k)) for k, w in MG_LEFT if (_whole(lo.get(k)) or 0) > 0]
    if not parts:
        return None
    return _cut((parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]) + " left out", MAX_LINE)


def _mg_division(d, key, head, here, now, asked_t, pin_key):
    """M-M1's division: its head, rows and lines (M-M4); a division the answer lacks draws its head and nothing
    it would have to make up (`more` and every line null)."""
    if not isinstance(d, dict):
        return {"key": key, "head": head, "rows": [], "more": None, "empty": None, "age_note": None,
                "above": None, "left": None}
    cd = _obj(d.get("cargodeck"))
    answered = cd.get("state") in MG_ANSWERED
    items = _items(d.get("rows"))
    rows = _rows(lambda r, i: _mg_row(r, answered, here, now, asked_t, pin_key), items)[:MAX_MG_ROWS]
    trades = _whole(_obj(d.get("totals")).get("trades"))
    return {"key": key, "head": head, "rows": rows,
            "more": max(0, trades - len(rows)) if trades is not None else None,
            "empty": None if rows else "No margin %s passes the check." % (head[:1].lower() + head[1:]),
            "age_note": _guard(lambda: _mg_age_note(items[0], now, asked_t)) if rows else None,
            "above": _guard(lambda: _mg_above(cd)), "left": _guard(lambda: _mg_left(d.get("left_out")))}


def _mg_ask_name(a):
    f, t = _text(a.get("from")), _text(a.get("to"))
    if f == t:
        return "every system" if f in (None, "All") else "in %s" % f
    return "%s to %s" % (f or "?", t or "?")


def _mg_source(divs, heads):
    """M-M5: `source.text`, and `note` with its tone when CargoDeck did not answer for every division."""
    states = [_obj(_obj(divs.get(k)).get("cargodeck")).get("state") for k in MG_DIVISIONS]
    if all(s == "ok" for s in states):
        return MG_SOURCE_CD, None, None
    if all(s == "not asked" for s in states):
        return MG_SOURCE, MG_CD_NOT_ASKED, None
    if not any(s in MG_ANSWERED for s in states):
        return MG_SOURCE, MG_CD_FAILED, "warn"
    names = []
    for k, s in zip(MG_DIVISIONS, states):
        if s == "ok":
            continue
        cd = _obj(_obj(divs.get(k)).get("cargodeck"))
        missed = [_mg_ask_name(a) for a in _items(cd.get("asks")) if a.get("state") not in CD_ANSWERED]
        names += missed or [heads[k][:1].lower() + heads[k][1:]]
    return MG_SOURCE, _cut(MG_CD_PART % " and ".join(dict.fromkeys(names)), MAX_LINE), "warn"


def _mg_fees(divs):
    """M-M5's `fees`: from the shown rows' `cd.fee_per_scu`, one figure or a range; None when no row has one (the page's
    line is then our own estimate alone, `fee_own`, T1079)."""
    fees = sorted({f for k in MG_DIVISIONS for r in _items(_obj(divs.get(k)).get("rows"), MAX_MG_ROWS)
                   for f in [_num(_obj(r.get("cd")).get("fee_per_scu"))] if f is not None and f > 0})
    if not fees:
        return None
    return MG_FEES % (money(fees[0]) if len(fees) == 1 else "%s to %s" % (money(fees[0]), money(fees[-1])))


def _mg_moved(asked, now_sys):
    """M-M3's `moved`."""
    if now_sys is None:
        return None
    if asked is None:
        return "Asked without a system; you are in %s now." % now_sys
    return "Asked in %s; you are in %s now." % (asked, now_sys) if norm(asked) != norm(now_sys) else None


def _margins_block(answer, asked_system, system_now, here, failed, now, asked_t, pin_key):
    asked, now_sys = _text(asked_system), _text(system_now)
    out = {"state": "never",
           "system": {"asked": None, "now": now_sys,          # T1005 ruling 2: what a press now would send
                      "text": "In %s, by the log's place" % now_sys if now_sys else "Current system: ?"},
           "moved": None, "source": None, "fees": None, "note": None, "note_tone": None, "divisions": []}
    if isinstance(answer, dict):
        out["state"] = "ok"
    elif failed is not None and failed is not False:
        out["state"] = "failed"
    else:                                   # T1005 ruling 1: state 1's line is the block's `note`
        out["note"] = MG_NEVER % ("from %s" % now_sys if now_sys else "in every system")
        return out
    out["system"]["asked"] = asked
    out["moved"] = _mg_moved(asked, now_sys)
    if out["state"] == "failed":
        out["note"] = _text(failed, MAX_LINE) if isinstance(failed, str) else None
        out["note"], out["note_tone"] = out["note"] or "the reason is not known", "warn"
        return out
    divs = {}
    for d in _items(answer.get("divisions")):
        if d.get("key") in MG_DIVISIONS and d["key"] not in divs:
            divs[d["key"]] = d
    heads = _mg_heads(asked)
    out["divisions"] = [_guard(lambda k=k: _mg_division(divs.get(k), k, heads[k], here, now, asked_t, pin_key)) or
                        _mg_division(None, k, heads[k], here, now, asked_t, pin_key) for k in MG_DIVISIONS]
    text, out["note"], out["note_tone"] = _guard(lambda: _mg_source(divs, heads), (MG_SOURCE, None, None))
    out["source"] = {"text": text, "sub": MG_SUB}
    out["fees"] = _guard(lambda: _mg_fees(divs))
    _with(out, fee_own=MG_FEE_OWN if any(_items(_obj(divs.get(k)).get("rows"), 1) for k in MG_DIVISIONS) else None)
    return out


def margins_block(answer, asked_system, system_now, here, failed, now, asked_t=None, pin_key=None, enabled=True):
    """Plan T998 M-M1: the margins block, or None with the desk off (`enabled` false) or on a fault (a guard of
    its own: a fault costs the block only).

    `answer`: the trimmed `margins` object of the answer in hand (`answer["margins"]["obj"]` of an exit 0 or 4),
    or None. `asked_system`: the answer's `for.system` (None: asked in anywhere mode). `system_now`: the hint's
    `system`, what a press now would send (None: anywhere). `here`: a predicate, true for a place name that is
    the log's place now (the desk's rule, `_desk_here`), or None. `failed`: the failed margins child's reason
    (M-V4), or None. `now`: the clock (epoch seconds). `asked_t`: when the answer was asked (an end with no
    report time is aged from it). `pin_key`: the pinned row's key, for a row's `pinned`."""
    if not enabled:
        return None
    return _guard(lambda: _margins_block(answer, asked_system, system_now, here, failed, now, asked_t, pin_key))


def _margin_in_answer(ctx, held, key, asked_t):
    """A margin pin's row in the answer in hand (plan T998 M-N3), as (its M-M2 model, its raw dict, "margins"),
    or None."""
    m = _obj(_obj(held).get("margins"))
    ex = m.get("exit")
    obj = m.get("obj") if ex in (0, 4) and not isinstance(ex, bool) else None
    for d in _items(_obj(obj).get("divisions")):
        answered = _obj(d.get("cargodeck")).get("state") in MG_ANSWERED
        for r in _items(d.get("rows")):
            if key is not None and _row_key(r) == key:
                return _mg_row(r, answered, lambda n: _desk_here(ctx, n), ctx.now, asked_t, key), r, "margins"
    return None


def _per_scu_text(x):
    """M-N3: "+4,100 a SCU", or "?"."""
    v = _num(x)
    return "%s a SCU" % _signed_money(v) if v is not None else "?"


# -- the pinned run (R-M5, R-N3)

def _row_in_answer(ctx, ans, key, asked_t, balance):
    """The answer's row with the pin's key, as (its model, its raw dict, "cd" or "own"), or None."""
    robj = _obj(_obj(ans.get("routes")).get("obj"))
    if _cd_answered(robj):
        for r in _items(robj["cargodeck"].get("rows")):
            if _row_key(r) == key:
                return _desk_row(ctx, r, asked_t, balance, key), r, "cd"
    for i, r in enumerate(_items(robj.get("rows"))):
        if _row_key(r) == key:
            return _own_row(ctx, r, i + 1, asked_t, balance, key), r, "own"
    return None


def _raw_legs(raw, kind):
    """A row's legs as {"commodity", "load", "buy", "sell"} dicts, as the pin keeps them."""
    if kind in ("cd", "margins"):           # plan T998 M-N3: a margin row is one leg with no load
        return [{"commodity": raw.get("commodity"), "load": raw.get("load"), "buy": _obj(raw.get("buy")),
                 "sell": _obj(raw.get("sell"))}]
    return _items(raw.get("legs"), 2)


def _changed(pin_legs, raw_legs, check):
    """R-M5's sentence when the row is in the answer: a price that moved by more than 2 %, else a verdict
    that is no longer `ok`; None when neither."""
    for pl, rl in zip(pin_legs, raw_legs):
        for side, word in (("buy", "Buy"), ("sell", "Sell")):
            was, now = _num(_obj(pl.get(side)).get("price")), _num(_obj(rl.get(side)).get("price"))
            if was is not None and now is not None and abs(now - was) > PRICE_MOVED * abs(was):
                return "%s price now %s (was %s)." % (word, money(now), money(was))
    if check is not None and check["verdict"] != "ok":
        return "The check now says %s." % check["verdict"]
    return None


def _run(ctx):
    """Cargo's `run` (plan T943 R-M5): the pinned run, its steps from the pin's `done` (the service marks
    them from logged trades, R-N4); its prices, ages, net and check from the answer's row with its key
    while the answer holds one (R-N3), else from the pinned copy. Null with no pin or the desk off."""
    t = _desk_hint(ctx)
    pin = t.get("pin") if t else None
    steps_done = pin_steps(pin)
    if not steps_done:
        return None
    if pin.get("source") == "sell":         # plan T964 H-M5
        return _sell_run(ctx, t, pin, steps_done)
    legs = _items(pin.get("legs"), 2)
    ans, balance, key = _answer(t), _desk_balance(ctx), _row_key(pin)
    source = pin.get("source") if pin.get("source") in RUN_SOURCE else None
    margin = source == "margins"            # plan T998 M-N3: no load and no net; the sum line is the margin a SCU
    fee = None                             # T1079: the loading fee, est.: a row of the latest answer alone has one
    if margin:
        ans = _held(t)
    asked_t = parse_time(ans.get("asked")) if ans else None
    found = (_margin_in_answer(ctx, ans, key, asked_t) if margin else _row_in_answer(ctx, ans, key, asked_t, balance)) \
        if ans and key else None
    if found and margin:
        model, raw, kind = found
        shown = [model]
        changed = _changed(legs, _raw_legs(raw, kind), None)
        cost, over, net, net_how, check = "?", None, _per_scu_text(raw.get("margin")), MG_NET_HOW, None
    elif found:
        model, raw, kind = found
        shown = model.get("legs") or [model]
        changed = _changed(legs, _raw_legs(raw, kind), model["check"])
        cost, over, net = model["cost"], model["over_balance"], model["net"]
        net_how, check, fee = model["net_how"], model["check"], model.get("fee")
    else:
        shown = [{"buy": _end(ctx, e["buy"].get("place"), e["buy"].get("system"), e["buy"].get("price"),
                              _desk_age(ctx, e["buy"].get("ts")), e["buy"].get("src")),
                  "sell": _end(ctx, e["sell"].get("place"), e["sell"].get("system"), e["sell"].get("price"),
                               _desk_age(ctx, e["sell"].get("ts")), e["sell"].get("src"))}
                 for e in ({"buy": _obj(x.get("buy")), "sell": _obj(x.get("sell"))} for x in legs)]
        changed = None if ans is None else _cut("Not in the latest answer (asked %s)." % (ctx.when(asked_t) or "?"),
                                                MAX_LINE)
        c = _num(pin.get("cost"))
        cost, over, net = _desk_money(c), _over(c, balance), _desk_money(pin.get("net"))
        net_how = (DESK_CD_NET_HERE if pin.get("here") is True else DESK_CD_NET) if source == "cd" else \
            DESK_OWN_NET if source == "own" else None
        check = _desk_check(pin.get("check")) if source == "cd" and isinstance(pin.get("check"), dict) else None
        if margin:
            net, net_how = _per_scu_text(pin.get("per_scu")), MG_NET_HOW
    steps, now_given, titles = [], False, []
    for i, leg in enumerate(legs):
        what = _text(leg.get("commodity")) or "?"
        load = _load_text(leg.get("load"))
        ends = shown[i] if i < len(shown) else shown[-1]
        titles.append("%s, %s to %s" % (what, ends["buy"]["place"], ends["sell"]["place"]))
        for side, verb, did in (("buy", "Buy", "Bought"), ("sell", "Sell", "Sold")):
            done_t = steps_done[len(steps)][1]
            if done_t is not None:
                state = "done"
            else:
                state, now_given = ("open" if now_given else "now"), True
            e = ends[side]
            steps.append({"what": side, "state": state,
                          "text": _cut("%s %s%s" % (verb, "" if load == "?" else load + " ", what), MAX_LINE),
                          "place": e["place"], "system": e["system"], "price": e["price"], "age": e["age"],
                          "src": e["src"], "here": e["here"],
                          "done": "%s %s, as logged" % (did, ctx.when(done_t)) if done_t is not None else None})
    at = parse_time(pin.get("at"))
    return {"title": _cut("; then ".join(titles), MAX_LINE),
            "pinned": "Pinned %s" % ctx.when(at) if at is not None else "Pinned ?",
            "source": RUN_SOURCE.get(source, "?"),
            "steps": steps, "cost": cost, "over_balance": over, "net": net, "net_how": net_how, "check": check, **({"fee": fee} if fee else {}),
            "changed": changed, "finished": all(s["state"] == "done" for s in steps)}


# -- H-M5: the pinned run of a sell pin

def _sell_run(ctx, t, pin, steps_done):
    """Cargo's `run` for a sell pin (`source` "sell", H-N2): R-M5's shape, its buy step done by the log's buy
    and worded with the log's figures (D15), its sell step from the answer's sell row with the pin's key while
    the answer holds one (H-N3), else from the pinned copy; `net` the row's total less what was paid for that
    amount, from the hold as it is now (H-M3, H-M5)."""
    leg = next(iter(_items(pin.get("legs"), 1)), {})
    pb, ps = _obj(leg.get("buy")), _obj(leg.get("sell"))
    what, key = _text(leg.get("commodity")) or "?", _row_key(pin)
    hm = _guard(lambda: _desk_hold(ctx, t)) or {}
    grp = row = None
    for g in _items(hm.get("lots")):
        for r in ([g["best"]] if isinstance(g.get("best"), dict) else []) + _items(g.get("rows")):
            if key is not None and r.get("key") == key:
                grp, row = g, r
    if grp is None:
        grp = next((g for g in _items(hm.get("lots")) if norm(g.get("commodity") or "") == norm(what)), None)
    kind = (grp["source"]["kind"] if row is not None and isinstance(grp.get("source"), dict) else
            "cd" if isinstance(pin.get("check"), dict) else "own")
    load = grp["amount"] if grp is not None else _load_text(leg.get("load"))
    buy = _end(ctx, pb.get("place"), pb.get("system"), pb.get("price"), _desk_age(ctx, pb.get("ts")), "log")
    buy["src"] = "log"
    if grp is not None:
        buy["price"] = grp["per_scu"]
    if row is not None:
        sell = {k: row[k] for k in ("place", "system", "price", "age", "src", "here")}
        was = _num(ps.get("price"))
        now = float(row["price"].replace(",", "")) if re.fullmatch(r"[0-9,]+(\.[0-9]+)?", row["price"]) else None
        changed = "Sell price now %s (was %s)." % (money(now), money(was)) if (
            was is not None and now is not None and abs(now - was) > PRICE_MOVED * abs(was)) else \
            "The check now says %s." % row["check"]["verdict"] if row["check"] and row["check"]["verdict"] != "ok" else None
        net, check = row["gain"], row["check"]
    else:
        sell = _end(ctx, ps.get("place"), ps.get("system"), ps.get("price"), _desk_age(ctx, ps.get("ts")), ps.get("src"))
        asked_t = parse_time(_obj(t.get("answer")).get("asked"))
        changed = _cut("Not in the latest answer (asked %s)." % (ctx.when(asked_t) or "?"), MAX_LINE) \
            if isinstance(t.get("answer"), dict) else None
        n = _num(pin.get("net"))
        net = _signed_money(n) if n is not None else "?"
        check = _desk_check(pin.get("check")) if kind == "cd" and isinstance(pin.get("check"), dict) else None
    steps, now_given = [], False
    for (side, verb, did), e in zip((("buy", "Buy", "Bought"), ("sell", "Sell", "Sold")), (buy, sell)):
        done_t = steps_done[len(steps)][1] if len(steps) < len(steps_done) else None
        if done_t is not None:
            state = "done"
        else:
            state, now_given = ("open" if now_given else "now"), True
        steps.append({"what": side, "state": state,
                      "text": _cut("%s %s%s" % (verb, "" if load == "?" else load + " ", what), MAX_LINE),
                      "place": e["place"], "system": e["system"], "price": e["price"], "age": e["age"],
                      "src": e["src"], "here": e["here"],
                      "done": "%s %s, as logged" % (did, ctx.when(done_t)) if done_t is not None else None})
    at = parse_time(pin.get("at"))
    c = _num(pin.get("cost"))
    return {"title": _cut("Sell %s%s at %s" % ("" if load == "?" else load + " ", what, sell["place"]), MAX_LINE),
            "pinned": "Pinned %s" % ctx.when(at) if at is not None else "Pinned ?",
            "source": SELL_RUN_SOURCE[kind], "steps": steps,
            "cost": grp["paid"] if grp is not None else _desk_money(c),
            "over_balance": False,               # what was paid is spent: no balance is asked of a sale
            "net": net, "net_how": SELL_NET_HOW, "check": check,
            "changed": changed, "finished": all(s["state"] == "done" for s in steps)}


def _run_there(ctx, q):
    """Travel's `run_there` (R-M6): while the destination is the place of the pinned run's step to do
    now, one line; else None."""
    dest = ctx.names.place(q["target"]) if q and q.get("target") else None
    run = _run(ctx) if dest else None
    step = next((s for s in run["steps"] if s["state"] == "now"), None) if run else None
    if not step or step["place"] == "?" or ctx.names.find_place(step["place"]) != dest:
        return None
    return {"text": _cut("Pinned run: %s there" % (step["text"][:1].lower() + step["text"][1:]), MAX_LINE)}


def _there_line(kind, what, why, text):
    return {"kind": kind, "what": _cut(what, MAX_NAME_TEXT), "why": why, "text": _cut(text, MAX_LINE)}


def _goods_there(ctx, q):
    """Travel's `goods_there` (ruling U109): at the destination's place (`names.place` of the target),
    for the open buy's commodity what a terminal there pays ("Buys Titanium at 9,400 (Nov 26)", T277's
    words), then per picked good showing what one pays and what one charges ("Sells Titanium at 7,100
    (Dec 2)"), each figure dated by its own row and counted as the goods table counts one; the bought
    good is not repeated. At most MAX_GOODS_THERE; [] with none."""
    dest = ctx.names.place(q["target"]) if q and q.get("target") else None
    if not dest:
        return []
    out, seen = [], set()
    b = ctx.state.bought
    bought = b.get("commodity") if isinstance(b, dict) else None
    goods = ([(bought, "bought")] if isinstance(bought, str) and bought.strip() else []) + \
        [(k, "picked") for k in _goods_showing(ctx)]
    for what, why in goods:
        same = ctx.ref.commodity_name(what) or what
        if same in seen:
            continue
        seen.add(same)
        pp = _place_prices(ctx, what, dest) or {}
        if pp.get("sell"):
            out.append(_there_line("buys", what, why, "Buys %s at %s (%s)" % (
                _cut(what, MAX_NAME_TEXT), money(pp["sell"][0]), _day(pp["sell"][1]))))
        if why == "picked" and pp.get("buy"):
            out.append(_there_line("sells", what, why, "Sells %s at %s (%s)" % (
                _cut(what, MAX_NAME_TEXT), money(pp["buy"][0]), _day(pp["buy"][1]))))
    return out[:MAX_GOODS_THERE]


def _sell_goods(ctx, rows, rows_from):
    """Selling's `goods` (ruling U109): rows in `_sell_row`'s shape (`note` never set) with `why`: the
    open buy's commodity ("bought"), then the picked goods showing ("picked"), each commodity once
    (two names are one when `commodity_name` gives both the same), leaving out one `rows` lists when
    `rows_from` is "plan" or "picks". At most MAX_SELL_GOODS; [] with none."""
    here = ctx.f.here
    system = (effective_place(ctx) or {}).get("system")
    seen = set()
    if rows_from in ("plan", "picks"):
        seen.update(ctx.ref.commodity_name(r["what"]) or r["what"] for r in rows if isinstance(r.get("what"), str))
    b = ctx.state.bought
    bought = b.get("commodity") if isinstance(b, dict) else None
    out = []
    for what, why in ([(bought, "bought")] if isinstance(bought, str) and bought.strip() else []) + \
            [(k, "picked") for k in _goods_showing(ctx)]:
        same = ctx.ref.commodity_name(what) or what
        if same in seen:
            continue
        seen.add(same)
        out.append(dict(_sell_row(ctx, what, here, system, note=False), why=why))
    return out[:MAX_SELL_GOODS]


def mission_view(ctx):
    cs = ctx.state.current_contracts()
    c = leading_contract(ctx)                 # stage TR1 (ruling U69): `others` are the rest
    go = None
    if c:
        cur = current_objective(c)
        stop = (cur or {}).get("stop") or {}
        leg = _current_leg(ctx)
        if stop.get("place"):
            go = {"place": stop["place"], "sub": "From the objective"}
        elif leg and leg.get("do"):
            go = {"place": leg["to"], "sub": leg["do"]}
        else:
            go = {"place": None, "sub": "Marker set by the contract"}
    others = [{"title": x["title"] or x["internal"] or "Untitled contract", "giver": x["giver_name"],
               "objective": x["objective"]} for x in cs if x is not c]
    made = {"view": "mission",
            "contract": contract_block(ctx, c) if c else None,
            "go_next": go,
            "others": {"count": len(others), "items": others[:MAX_OTHERS]}}
    return _with_free(ctx, made)


def refinery_view(ctx):
    st = ctx.state
    leg = _current_leg(ctx)
    here = ctx.f.here
    if here is None and leg:
        here = next(iter(sorted(leg_places(st, leg))), None)
    method = _method(ctx, leg)
    targets = [t["ore"] for t in _targets(ctx)]
    refine_list = (leg or {}).get("refine") or []
    leave_list = (leg or {}).get("leave") or []
    refine, leave = [], []
    for ore in refine_list or targets:
        y = ctx.ref.yield_bonus(here, ore) if here else None
        refine.append({"ore": ore, "bonus": signed_percent(y[0]) if y else None, "positive": bool(y and y[0] > 0),
                       "date": y[1] if y else None})
    refine_from = "plan" if refine else None
    if not refine:
        # No refine list from the plan (PLAN T277 §4.5): the picked ores, else the best bonuses here;
        # each row's bonus here dated, and `better` where to go (its own guard).
        got = _guard(lambda: _refine_unplanned(ctx, here))
        if got:
            refine, refine_from = got
    for ore in leave_list:
        b = None
        for g in (ctx.run or {}).get("legs") or []:
            if g is leg or g.get("view") != "refinery" or norm(ore) not in {norm(x) for x in g.get("refine") or []}:
                continue
            for p in leg_places(st, g):
                y = ctx.ref.yield_bonus(p, ore)
                if y is not None:
                    b = (p, y[0])
                    break
            if b:
                break
        leave.append({"ore": ore, "why": "refine at %s (%s)" % (ctx.names.place_name(b[0]), signed_percent(b[1])) if b else None})
    name = ctx.names.place_name(here) if here else None
    timers = [t for t in ctx.timers if t["kind"] == "refinery" and here and ctx.names.find_place(t["where"] or "") == here]
    done = [{"text": "%s at %s" % ("Work order complete" if r["count"] == 1 else "%d work orders complete" % r["count"],
                                   ctx.when(r["t"])), "count": r["count"]}
            for r in st.refinery if here and ctx.names.find_place(r["station"]) == here]
    sold = any(r["kind"] == "refinery_sell" and r["result"] in (None, "Success") and r.get("at")   # T215: not a refused one
               and st.names.place(r["at"]) == here for r in st.trade)
    return {"view": "refinery",
            "station": {"name": name, "short": ctx.names.place_short(here) if here else None},
            "method": {"name": method["name"], "detail": method.get("detail")},
            "refine": refine, "leave": leave,
            "refine_from": refine_from,
            "timers": timers, "done_here": done[-5:],
            "sold_ore": sold,
            "note": (leg or {}).get("do")}


def _better(ctx, ore, here, mine, system):
    """Where an ore refines better than here (PLAN T277 §4.5): another station in `system`, else
    anywhere, with a bonus 2 points or more above `mine` (any, with no report here): {"at", "bonus",
    "date"}, or None."""
    for b in ((ctx.ref.best_refinery(ore, system=system) if system else None), ctx.ref.best_refinery(ore)):
        if b and b[0] != here and isinstance(b[2], (int, float)) and _day(b[3]) and (mine is None or b[2] >= mine + 2):
            return {"at": _place_short(ctx, b[0], b[1]), "bonus": signed_percent(b[2]), "date": _day(b[3])}
    return None


def _refine_unplanned(ctx, here):
    """Refinery's rows with no refine list from the plan: the picked ores ("picks"), else the
    MAX_PLACE_ROWS best bonuses here ("place"). A row {"ore", "bonus", "date", "positive", "better"}:
    the bonus here with its report's date (both null with no report here), `better` from `_better`.
    (rows, refine_from), or None with no row."""
    place = effective_place(ctx)
    system = (place or {}).get("system")
    picked = [o["ore"] for o in _picked_ores(ctx)]
    rows = []
    if picked:
        for ore in picked:
            y = ctx.ref.yield_bonus(here, ore) if here else None
            mine = y[0] if y and isinstance(y[0], (int, float)) and _day(y[1]) else None
            rows.append({"ore": ore, "bonus": signed_percent(mine) if mine is not None else None,
                         "date": _day(y[1]) if mine is not None else None, "positive": bool(mine and mine > 0),
                         "better": _better(ctx, ore, here, mine, system)})
        return rows, "picks"
    for ore, bonus, date in (_best_here(ctx, here, MAX_PLACE_ROWS) if here else []):
        rows.append({"ore": ore, "bonus": signed_percent(bonus), "date": _day(date), "positive": bonus > 0,
                     "better": _better(ctx, ore, here, bonus, system)})
    return (rows, "place") if rows else None


def selling_view(ctx):
    st = ctx.state
    here = ctx.f.here
    rows, dates = [], []
    total = 0.0
    for x in (ctx.plan or {}).get("sell") or []:
        if not (here and x.get("where") and ctx.names.find_place(x["where"]) == here):
            continue
        p = ctx.ref.price(x["what"], here)
        if p and p.get("date"):
            dates.append(p["date"])
        value = x["scu"] * x["price"] if x.get("scu") is not None and x.get("price") is not None else None
        if value:
            total += value
        rows.append({"what": x["what"], "scu": scu(x["scu"]), "quality": number(x["quality"]) if x.get("quality") is not None else None,
                     "price": money(x["price"]) if x.get("price") is not None else None,
                     "uex": money(p["sell"]) if p and p.get("sell") is not None else None,
                     "uex_date": _day(p.get("sell_date")) if p and p.get("sell") is not None else None,
                     "value": money(value) if value else None, "note": x.get("note")})
    sold, as_logged = [], []
    for r in st.trade:
        if r["kind"] in ("commodity_sell", "sell") and r.get("at") and st.names.place(r["at"]) == here:
            what = r.get("commodity") or ("a commodity" if r.get("kind") == "commodity_sell" else r.get("item")) or "a commodity"
            # SCU only for a quantity the line gives in cSCU (`scu_verified`); a sale's bare number is
            # given as logged, in the feed's words (State._on_commodity_sell; T183, T186)
            logged = r.get("scu") is not None and r.get("scu_verified") is not True
            if logged:
                unit = _quantity(r["quantity"] if isinstance(r.get("quantity"), str) else None)[1]
                q = "%s (%s%s as logged)" % (what, scu(r["scu"]), " " + unit if unit else "")
            else:
                q = "%s SCU of %s" % (scu(r["scu"]), what) if r.get("scu") is not None else what
            sold.append({"text": "Sold %s for %s aUEC" % (q, money(r["price"])), "time": ctx.when(r["t"])})
            as_logged.append(logged)
    rows_from = "plan" if rows else None
    if not rows and (here or _picked_ores(ctx)):
        # No plan rows here (PLAN T277 §4.5; round 5c, NP-R58: with picks also when no place is known)
        got = _guard(lambda: _sell_unplanned(ctx, here))
        if got:
            rows, rows_from = got
    return {"view": "selling",
            "where": ctx.names.place_name(here) if here else None,
            "rows": rows,
            "rows_from": rows_from,
            "prices_note": _guard(lambda: None if ctx.ref.prices_available() else PRICES_NOTE),
            "total": "%s aUEC" % money(total) if total else None,
            "sold": sold[-6:],
            "prices_from": "UEX, %s" % _date_words(max(dates)) if dates else None,
            # the note only with a line shown that gives its number as logged
            "unverified": [UNVERIFIED["sell_scu"]] if any(as_logged[-6:]) else [],
            # stage CG1b (ruling U109): the bought and the picked goods, its own guard
            "goods": _guard(lambda: _sell_goods(ctx, rows, rows_from), [])}


def _has_quality(ctx, what):
    """Whether a commodity has a quality (review T340 S4): an ore, or an ore's refined material, by
    the ore table's names (" (Ore)" / " (Raw)" taken off as the price table's names carry them). A
    good such as a gift has none, and the user's low-lot note does not go on its row."""
    if not isinstance(what, str):
        return False
    key = norm(re.sub(r"\s*\((ore|raw)\)$", "", what.strip(), flags=re.IGNORECASE))
    for ore in ctx.ref.ore_names():
        if norm(ore) == key or norm((ctx.ref.ore_reading(ore) or {}).get("refined") or "") == key:
            return True
    return False


def _sell_row(ctx, what, here, system, note=True):
    """A Selling row with no plan (PLAN T277 §4.5): what a terminal here pays (`uex`, dated by the
    sell row's own date, `RefData.price`'s `sell_date`: round 5c, NP-R56), where it sells best
    (`best`: the first dated entry of `RefData.best_prices` in `system` when it has one there, else
    anywhere, `_best_dated`, as a Mining card's `sell`: review T340 U1), and the note on a row a
    terminal here buys for a good that has a quality (`_has_quality`). Nobody knows what is held:
    `scu`, `quality`, `price`, `value` null. `here` None: `uex`, `uex_date` and `note` null."""
    p = ctx.ref.price(what, here) if here else None
    uex = p["sell"] if p and isinstance(p.get("sell"), (int, float)) and _day(p.get("sell_date")) else None
    b = _best_dated(ctx, what, system)
    best = {"price": money(b["sell"]), "at": _place_short(ctx, b["place"]), "date": _day(b["date"])} \
        if b else None
    return {"what": _cut(what, MAX_NAME_TEXT), "scu": None, "quality": None, "price": None,
            "uex": money(uex) if uex is not None else None,
            "uex_date": _day(p["sell_date"]) if uex is not None else None,
            "value": None, "best": best,
            "note": FLAT_NOTE if uex is not None and note and _has_quality(ctx, what) else None}


def _sell_unplanned(ctx, here):
    """Selling's rows with no plan rows here: the picked ores' refined goods ("picks"; with no place
    known too, round 5c, NP-R58: then `uex`, `uex_date` and `note` null), else what this terminal pays
    most for, the first MAX_PLACE_ROWS dated entries of `RefData.pays_most` ("place"). (rows,
    rows_from) or None with no row."""
    system = (effective_place(ctx) or {}).get("system")
    picked = [o["ore"] for o in _picked_ores(ctx)]
    if picked:
        rows, seen = [], set()
        for ore in picked:
            what = _refined(ctx, ore)
            if what not in seen:
                seen.add(what)
                rows.append(_sell_row(ctx, what, here, system))
        return rows, "picks"
    if not here or not ctx.ref.prices_available():
        return None
    pays = [e["commodity"] for e in ctx.ref.pays_most(here) if _day(e.get("date"))][:MAX_PLACE_ROWS]
    rows = [_sell_row(ctx, name, here, system) for name in pays]
    return (rows, "place") if rows else None


ROLE = {"AB6": "stick base", "MTQ": "throttle"}


def preflight_view(ctx):
    """The Preflight view (dashboard/STATE.md, "`preflight`"). Since T207 the devices checked are the
    state's (`joysticks.expected`): the MOZA pair keeps its words exactly; any other list is worded
    from its labels; an empty one is the check turned off (verdict "off", never a failure)."""
    st = ctx.state
    pf = st.preflight
    expected = expected_of(st)
    moza = config.is_default_joysticks(expected)
    where = match_joysticks(st.joysticks, expected)
    by_index = {at: w for w, at in zip(expected, where) if at is not None}
    devices = []
    for j in st.joysticks:
        w = by_index.get(j["index"])
        if w:
            role, mark, mark_text = ROLE.get(w["label"], w["label"]), "ok", "Found"
        else:
            low = j["name"].lower()
            role = "keyboard" if ("keyboard" in low or "huntsman" in low) else "other device"
            mark, mark_text = "info", ""
        devices.append({"slot": "Joystick %d" % (j["index"] + 1), "name": j["name"], "role": role,
                        "mark": mark, "mark_text": mark_text})
    unmatched = [w for w, at in zip(expected, where) if at is None]
    for name in pf.get("missing") or []:
        w = next((w for w in unmatched if w["name"] == name), None)
        if w is not None:
            unmatched.remove(w)
        devices.append({"slot": "Not found", "name": name, "role": ROLE.get(w["label"], w["label"]) if w else "",
                        "mark": "bad", "mark_text": "Missing"})
    if pf.get("off") is True:
        title, do, why = "Joystick check off", None, JOY_OFF_WHY
        verdict, kicker = "off", "Preflight"
    elif pf.get("ok") is False and moza:
        title, do = preflight_alert(pf, st)
        missing = " ".join(pf.get("missing") or [])
        first = next((d for d in devices if d["slot"] == "Joystick 1"), None)
        if "AB6" in missing and first:
            who = "The keyboard" if first["role"] == "keyboard" else first["name"]
            why = "%s took joystick 1. Every stick binding points at it." % who
        elif "AB6" in missing:
            why = "No joystick was listed at all."
        else:
            why = "The throttle is not in the list: its bindings do nothing."
        verdict, kicker = "fail", "Preflight failed"
    elif pf.get("ok") is False:
        title, do = preflight_alert(pf, st)
        why = missing_why(st, pf)
        verdict, kicker = "fail", "Preflight failed"
    elif pf.get("ok") is True:
        # another list: its one label, or a count (review T210 S1: eight labels outgrew the title)
        title = ("Stick base and throttle connected" if moza else "%s connected" % expected[0]["label"]
                 if len(expected) == 1 else "Both devices connected" if len(expected) == 2
                 else "All %d devices connected" % len(expected))
        do, why = None, None
        verdict, kicker = "pass", "Preflight passed"
    else:
        title, do, why = "Waiting for the joystick list", None, None
        verdict, kicker = "waiting", "Preflight"
    note = None
    if pf.get("ok") and pf.get("order") == "differs":
        # "this has worked" is the user's rig's (root CLAUDE.md §1); another list is told the order
        # only (review T210 S2)
        note = ("Listed in a different order than usual; this has worked." if moza
                else "Listed in a different order than in your joysticks list.")
    prof = st.profile
    out = {"view": "preflight",
           "verdict": verdict, "kicker": kicker, "title": title, "why": why, "note": note,
           "devices": devices, "do": do,
           "plan_notes": list((ctx.plan or {}).get("preflight") or []),
           "profile": "%s loaded at %s" % (prof["name"], ctx.when(prof["t"])) if prof else None}
    if getattr(st, "joysticks_refused", False) is True:
        out["setting"] = JOY_REFUSED_LINE      # only then: the default's model keeps its keys (T210 N1)
    # T630 (DECISIONS VW-57): the Xbox controller, read live; a notice only. Added after the verdict
    # is decided and never read by it; the key only with a reading, so a model without one keeps its keys.
    pad = gamepadlib.row(getattr(ctx, "gamepad", None))
    if pad is not None:
        out["gamepad"] = pad
    return out


START_THE_GAME = "Start Star Citizen. This page fills in as you play."


def idle_view(ctx):
    st = ctx.state
    s = st.session
    last = None
    facts = []
    lists = []
    if s["start"] is not None:
        end = (s["ended"] or {}).get("t") or s["last_t"]
        last = "Last session %s · %s to %s" % (week_day(s["start"], ctx.tz), ctx.when(s["start"]),
                                                ctx.when(end) if end else "?")
        played = (end - s["start"]) if end else None
        places = []
        for p in st.places:
            # a parked ship's marker by its ship (T215, review T224 note 5); every other place by its place
            name = (st.place_word(p["code"]) if is_marker(p["code"])
                    else st.names.place_name(st.names.place(p["code"])) or st.names.name(p["code"]))
            if not places or places[-1] != name:
                places.append(name)
        done = sum(1 for c in st.contracts.values() if c["status"] == "complete")
        sales = sum(r["price"] for r in st.trade if r["kind"] in ("sell", "commodity_sell")
                    and r["price"] is not None and r["result"] in (None, "Success"))
        facts = [{"value": hours_minutes(played) or "?", "label": "played"},
                 {"value": str(len(set(places))), "label": "places"},
                 {"value": str(done), "label": "contracts done"},
                 {"value": money(sales), "label": "aUEC from sales"},
                 {"value": str(len(st.deaths)), "label": "deaths"}]
        if places:
            lists.append({"label": "Places", "text": ", ".join(places[:8]), "ok": False})
        ships = []
        for v in st.vehicles.values():
            n = v.get("name") or (st.ref.ship(v.get("class")) or {}).get("name") or (ship_class(v["class"]) if v.get("class") else None)
            if n and n not in ships:
                ships.append(n)
        if ships:
            lists.append({"label": "Ships", "text": ", ".join(ships[:6]), "ok": False})
    picked = _guard(lambda: _idle_picked(ctx))           # PLAN T277 §4.5: absent when nothing is picked
    if picked:
        lists.append({"label": "Picked", "text": picked, "ok": False})
    waiting = [t for t in ctx.timers if t["state"] in ("ready", "done")]
    if waiting:
        lists.append({"label": "Waiting", "ok": True, "text": "; ".join(
            "%s%s: %s" % (t["label"], " at %s" % t["where_short"] if t.get("where_short") else "", t["text"])
            for t in waiting[:3])})
    obj = planlib.current_objective(ctx.plan)
    run = ctx.run
    nxt = (obj or {}).get("next_step") or ("%s: %s" % (run["name"], run["note"]) if run and run.get("note") else None)
    idle = {"view": "idle",
            "title": "Nothing running",
            "last": last,
            # plan T539 §5.8: the closing state's block, the same object as the payload's top-level `last`
            # (`last` here is the hello's "Last session ..." line, older than it: the lead's ruling, Dec 9)
            "last_known": _guard(lambda: last_known(ctx)),
            # stage AC2b (ruling U124): where each ship of the fleet was last seen
            "fleet": _guard(lambda: fleet_block(ctx)),
            "facts": facts,
            "next": nxt,
            "notes": list((ctx.plan or {}).get("preflight") or []),
            "lists": lists}
    if (s["start"] is None and not st.vehicles and idle["last_known"] is None and idle["fleet"] is None
            and not ctx.f.live):
        # T1210: nothing of any session yet, as right after the install: what to do. The key is there only
        # then, so a model with an earlier session keeps its keys.
        idle["do"] = START_THE_GAME
    return idle


# Stage AC2b (rulings U124, U125): Idle's fleet block.
MAX_FLEET = 6                 # `fleet.rows`; `more` counts the rest
FLEET_WORDS = {"seat_left": "Seat left", "ship_retrieved": "Retrieved", "vehicle_destroyed": "Destroyed",
               "stowed": "Stored", "quantum_target": "Quantum route set"}
FLEET_SEEN = "Seen"           # the words for an event FLEET_WORDS lacks (a ledger row anyone could have edited)
PARKED_WORDS = "your parked"  # how a parked ship's marker is worded as a place: such a place is left out of a row


def _a_time(t):
    return isinstance(t, (int, float)) and not isinstance(t, bool) and math.isfinite(t)


def _fleet_candidates(ctx):
    """Each own ship's newest thing seen, as (class, event, t, place): first the state's vehicles
    with `own` true and a `last`, the place as a summary words it (`State.place_word`); then the
    rows of the ledger hint's `ships`, each `t` read with `parse_time`. The state's come first, so
    they win a tie (`fleet_block`). Anything that is not a dict is passed over; the caller drops a
    candidate whose time is not a time. A place that names the user's own parked ship is left out
    (the lead's ruling on AC2b's report, T582): "Seat left at your parked Anvil Liberator" reads too
    close to "aboard". The state's marker is `names.is_marker(at)`; the ledger's place is a
    text starting "your parked" (`PARKED_WORDS`, in any case), the words `State.place_word` and
    `names.name` give a marker."""
    st = ctx.state
    out = []
    for v in list(st.vehicles.values()):
        last = v.get("last") if isinstance(v, dict) else None
        if not isinstance(last, dict) or v.get("own") is not True:
            continue
        at = last.get("at")
        out.append((v.get("class"), last.get("event"), last.get("t"),
                    st.place_word(at) if at and not is_marker(at) else None))
    led = ctx.ledger
    rows = led.get("ships") if isinstance(led, dict) else None
    for r in rows if isinstance(rows, list) else ():
        if isinstance(r, dict):
            place = r.get("place")
            if isinstance(place, str) and place.strip().lower().startswith(PARKED_WORDS):
                place = None
            out.append((r.get("class"), r.get("event"), parse_time(r.get("t")), place))
    return out


def fleet_block(ctx):
    """Idle's `fleet` (dashboard/STATE.md "idle"): where each ship of the fleet was last seen in the
    log, `{"rows": [{"ship", "text", "state"}], "more"}`, newest first, or None with no row.

    Two rules (ruling U124). Only a class the fleet table holds (`RefData.ship(cls)["fleet"]`): the
    log's "own" also holds for a ship melted last week. And one row a class (compared in lower case),
    by the newest candidate of the state's and the ledger's, the state's on a tie: the ledger keys by
    vehicle id, and two rows would read as two ships. The text is the event's words, the place, the
    time ("Seat left at Example Station, Nov 30, 3:05 PM"); the place is cut to MAX_NAME_TEXT so the
    time always shows, and the whole stays under MAX_LINE (17 + 4 + 60 + 2 + 16 characters). No word
    says a ship is aboard another or asks for a claim."""
    best = {}
    for cls, event, t, place in _fleet_candidates(ctx):
        if not isinstance(cls, str) or not _a_time(t):
            continue
        row = ctx.ref.ship(cls)
        if not row or row.get("fleet") is not True:
            continue
        key = cls.lower()
        old = best.get(key)
        if old is None or t > old[0]:          # only a newer one: the first of a tie, the state's, stays
            best[key] = (t, row, event, place)
    rows = []
    for t, row, event, place in sorted(best.values(), key=lambda b: -b[0]):
        event = event if isinstance(event, str) else None
        place = _cut(place, MAX_NAME_TEXT) if isinstance(place, str) and place.strip() else None
        words = FLEET_WORDS.get(event, FLEET_SEEN)
        rows.append({"ship": _cut(row.get("name") or ship_class(row["class"]), MAX_NAME_TEXT),
                     "text": "%s, %s" % ("%s at %s" % (words, place) if place else words, ctx.when(t)),
                     "state": ledgerlib.SHIP_STATES.get(event, "seen")})
    if not rows:
        return None
    return {"rows": rows[:MAX_FLEET], "more": max(0, len(rows) - MAX_FLEET)}


def _idle_picked(ctx):
    """Idle's "Picked" line (PLAN T277 §4.5, stage AC2a): "Laranite 600+, Titanium ·
    place: Lyria (picked Nov 30, 4:04 PM) · craft: Example Drive, Example Rifle"; "Place: Lyria (...)"
    or the ores alone, each with " · craft: ..." after it when blueprints are picked; "Craft: Example
    Drive, Example Rifle" with only blueprints picked; None when nothing is picked. The blueprint names
    (`_craft_names`) give way first, whole names and then ", +N more"; then the ores, cut as before; the
    place's time always shows. With no blueprint picked the text is the one before stage AC2a, byte for
    byte."""
    p = _now_picked(ctx)
    names = _craft_names(ctx)
    if not p:
        return CRAFT_HEAD + _whole_pieces(names, ", ", MAX_LINE - len(CRAFT_HEAD)) if names else None
    rest = " · place%s" % p["place"][len("Place"):] if p["ores"] and p["place"] else ""
    if not names:
        if p["ores"] and p["place"]:
            # The ores give way, not the place's time (review T340 S2): the place part is bounded already.
            return _cut(p["ores"], max(1, MAX_LINE - len(rest))) + rest
        return p["ores"] or p["place"]
    front = p["ores"] or p["place"]          # the ores give way after the names; a place alone is bounded already
    crafts = _whole_pieces(names, ", ", MAX_LINE - len(front + rest + CRAFT_PART))
    if crafts is None:
        crafts = "+%d more" % len(names)
        front = _cut(front, max(1, MAX_LINE - len(rest + CRAFT_PART + crafts))) if p["ores"] else front
    return front + rest + CRAFT_PART + crafts


# Stage AC2a (rulings U120, U125): the Crafting view's model, Now's
# `crafts` and the blueprint names on Idle's "Picked" line. Nothing here comes from the log, and no text
# says what the user owns or holds. `crafting` is in plan.VIEWS since stage AC3 part V: picked by hand only, no rule
# chooses it.
MAX_CRAFT_CARDS = 4           # `cards` (the crafts pick group holds at most 4); `more` counts the rest
MAX_NEEDS = 6                 # a card's `needs`, in the recipe's order; `needs_more` counts the rest
MAX_FROM = 3                  # a card's `from.rows`; `from.more` counts the rest
MAX_NOW_CRAFTS = 2            # Now's `crafts.lines`; `more` counts the other picked blueprints
MAX_CARD_STATS = 4            # the stat labels a card's `stats` names before ", +N more"
CARD_PICK_ORES = 6            # a card's `pick_ores`: picks.MAX_PICK_ORES, the most POST /api/picks/ores takes
CARD_TIMER_MAX = 24 * 60      # the most `timer_min` gives: service.MINUTES_RANGE's top, POST /api/timers/add's most
CRAFT_STATS_HEAD = "Quality moves: "
CRAFT_HEAD = "Craft: "        # Idle's "Picked" entry with only blueprints picked
CRAFT_PART = " · craft: "     # ...and after the ores or the place


def _craft_items(ctx):
    """The crafts pick group's items with a text key, [{"key", "name"}], in the picked order."""
    grp = _picks(ctx).get("crafts")
    items = grp.get("items") if isinstance(grp, dict) else None
    return [i for i in items if isinstance(i, dict) and isinstance(i.get("key"), str)] if isinstance(items, list) else []


def _craft_names(ctx):
    """The picked blueprints' names as the picks block has them, each cut to MAX_NAME_TEXT; "?" for an
    item with none."""
    return [_cut(i["name"], MAX_NAME_TEXT) if isinstance(i.get("name"), str) and i["name"].strip() else "?"
            for i in _craft_items(ctx)]


def _craft_head(bp):
    """A blueprint's `name`, `kind` and `time` in the blueprint catalog's own words: the functions
    `catalogs.blueprint_row` calls (the name cut to `catalog.TEXT_CHARS`, which is MAX_NAME_TEXT), so a
    card and the table's row never differ."""
    return {"name": catalog.cut(bp.get("name"), catalog.TEXT_CHARS), "kind": catalogs.kind_text(bp.get("kind")),
            "time": catalogs.time_text(bp.get("time_s"))}


def _need_what(n):
    """A need's name: its ore, else its resource, cut to MAX_NAME_TEXT; None with neither."""
    for x in (n.get("ore"), n.get("resource")):
        if isinstance(x, str) and x.strip():
            return _cut(x, MAX_NAME_TEXT)
    return None


def _need_amount(n):
    """A need's amount as `refdata._amount_text` words it ("4.28 SCU"; a count "3 pieces", "1 piece"),
    so one amount reads the same here and on Mining's "Crafts" line; None with no amount above 0."""
    a = n.get("amount")
    if not _figure_ok(a):
        return None
    unit = n.get("unit")
    return _cut(_amount_text(a, unit if isinstance(unit, str) and unit.strip() else None), MAX_NAME_TEXT)


def _need_quality(n):
    """"600+" for a `min_quality` that is a number above 0 (`catalogs.min_quality_text`'s words), else None."""
    return "%s+" % catalogs.min_quality_text([n]) if _figure_ok(n.get("min_quality")) else None


def _need_found(ctx, ore):
    """Where the ore spawns most: the first place Mining's card names for it with no place to start from
    (`_card_found`: by share, then by name), in the card's words, "Example Moon 5%"; None with none."""
    found, _more = _card_found(ctx, ore, None, False)
    return "%s %s" % (found[0]["name"], found[0]["share"]) if found else None


def _need_refine(ctx, ore):
    """The ore's best refinery bonus in any system (`RefData.best_refinery`), in Mining's refine words:
    the bonus, the place as `_refine_rows` names it, the report's day, "+7% at Example Station (Nov 17)";
    None with no report."""
    b = ctx.ref.best_refinery(ore)
    if not b:
        return None
    at = _cut(ctx.names.place_name(b[0]) or b[0], MAX_NAME_TEXT)
    d = _day(b[3])
    return "%s at %s%s" % (signed_percent(b[2]), at, " (%s)" % d if d else "")


def _craft_need(ctx, n):
    """One of a card's `needs`: {"what", "amount", "quality", "alt", "found", "refine"}. `alt` is the
    row's (true: the recipe lets the crafter choose; never worded as needed whole). `found` and `refine`
    only for a need with an ore, each in a guard of its own. A need that is not a dict raises: it costs
    the card (`crafting_view`)."""
    ore = n.get("ore") if isinstance(n.get("ore"), str) and n["ore"].strip() else None
    alt = n.get("alt")
    return {"what": _need_what(n), "amount": _need_amount(n), "quality": _need_quality(n),
            "alt": alt if isinstance(alt, bool) else None,
            "found": _guard(lambda: _need_found(ctx, ore)) if ore else None,
            "refine": _guard(lambda: _need_refine(ctx, ore)) if ore else None}


def _stat_word(label):
    """A stat label in lower case, word by word, as `catalogs.slot_text` lowers a word: only a capital and
    lower-case letters ("Fuel use" -> "fuel use"; "EM signature" keeps "EM")."""
    return " ".join(w.lower() if w[:1].isupper() and w[1:].islower() else w for w in label.split())


def _craft_stats(bp):
    """A card's `stats`: "Quality moves: fuel use, speed", at most MAX_CARD_STATS labels, then ", +N
    more"; None with none."""
    labels = [_stat_word(s) for s in bp.get("stats") or [] if isinstance(s, str) and s.strip()]
    if not labels:
        return None
    extra = len(labels) - MAX_CARD_STATS
    text = ", ".join(labels[:MAX_CARD_STATS]) + (", +%d more" % extra if extra > 0 else "")
    return _cut(CRAFT_STATS_HEAD + text, MAX_LINE)


def _award_chance(f):
    """A family row's `chance`: "25%: one of 12 in the pool", "25%" alone when the pool's size is not a
    whole number; the percent as `_blueprints` words one (`_percent_span`)."""
    pct = _percent_span([f.get("chance")])
    size = _whole(f.get("pool_size"))
    if pct is None or pct == "?" or size is None or size < 0:
        return pct
    return "%s: one of %s in the pool" % (pct, number(size))


def _craft_from(ctx, key):
    """A card's `from`: the contract families that hand the blueprint out (`RefData.families_awarding`),
    {"rows": [{"family", "text", "chance"}], "more"}, at most MAX_FROM rows in its order (the highest
    chance first); {"rows": [], "more": 0} when no family hands it out; None when a table is missing.
    The two stay two facts (ruling U120). `text`: "giver · shape", the shape alone with no giver."""
    fams = ctx.ref.families_awarding(key)
    if fams is None:
        return None
    rows = []
    for f in fams[:MAX_FROM]:
        parts = [_cut(x, MAX_NAME_TEXT) for x in (f.get("giver"), f.get("shape")) if isinstance(x, str) and x.strip()]
        rows.append({"family": f.get("family"), "text": " · ".join(parts) or "?", "chance": _award_chance(f)})
    return {"rows": rows, "more": max(0, len(fams) - MAX_FROM)}


def _route_quality(q):
    """A quality as POST /api/picks/ores takes one (`picks.quality_value`): a whole number from 1 to 1000,
    else None."""
    return int(q) if q is not None and float(q).is_integer() and 1 <= q <= 1000 else None


def _craft_pick_ores(ctx, needs):
    """A card's `pick_ores`, what "Pick its ores" sends, in the shape POST /api/picks/ores takes for one
    ore: each ore of the needs that the ore table can pick (`RefData.ore_pick`: known, with a spawn
    record, as the route asks), once, with the highest `min_quality` among its needs as the route takes
    one (else null); the largest SCU amount first, an ore needed only by count after every SCU one, ties
    in the recipe's order; at most CARD_PICK_ORES. A need that is a choice is included: the user unpicks
    what they did not choose."""
    got = {}
    for i, n in enumerate(needs):
        ore = n.get("ore")
        if not isinstance(ore, str) or not ore.strip():
            continue
        j = ctx.ref.ore_pick(ore)
        if not j or j.get("ore") is None or not j.get("pickable"):
            continue
        e = got.setdefault(j["ore"], {"i": i, "q": None, "scu": None})
        q, a = n.get("min_quality"), n.get("amount")
        if _figure_ok(q) and (e["q"] is None or q > e["q"]):
            e["q"] = q
        if n.get("unit") == "SCU" and _figure_ok(a) and (e["scu"] is None or a > e["scu"]):
            e["scu"] = a
    order = sorted(got.items(), key=lambda kv: (kv[1]["scu"] is None, -(kv[1]["scu"] or 0), kv[1]["i"]))
    return [{"ore": k, "min_quality": _route_quality(e["q"])} for k, e in order[:CARD_PICK_ORES]]


def _craft_timer(t):
    """A card's `timer_min`: the craft time's minutes rounded up, at least 1; None with no time, or over
    CARD_TIMER_MAX (the most POST /api/timers/add takes)."""
    if _num(t) is None or t < 0:
        return None
    m = max(1, math.ceil(t / 60))
    return m if m <= CARD_TIMER_MAX else None


def craft_card(ctx, bp):
    """One card of the Crafting view (dashboard/STATE.md "crafting") from `RefData.blueprint`'s row."""
    key = bp["key"]
    needs = bp.get("needs") if isinstance(bp.get("needs"), list) else []
    head = _craft_head(bp)
    return {"key": key, "name": head["name"], "kind": head["kind"], "time": head["time"],
            "needs": [_craft_need(ctx, n) for n in needs[:MAX_NEEDS]],
            "needs_more": max(0, len(needs) - MAX_NEEDS),
            "stats": _craft_stats(bp),
            "from": _craft_from(ctx, key),
            "pick_ores": _craft_pick_ores(ctx, needs),
            "timer_min": _craft_timer(bp.get("time_s"))}


def _item_card(ctx, item):
    bp = ctx.ref.blueprint(item["key"])
    return craft_card(ctx, bp) if bp is not None else None


def crafting_view(ctx):
    """The Crafting view's model (dashboard/STATE.md "crafting"): one card for each
    picked blueprint (`ctx.picks["crafts"]`) in the picked order, each made in a guard of its own (a fault
    costs that card alone), an item the table lacks skipped; at most MAX_CRAFT_CARDS, `more` counting the
    rest. `table_missing` with no blueprint table, `nothing_picked` when the table was read and nothing is
    picked; `picked_text` and `left_out` are the group's. Sent since stage AC3 part V, on a hand pick only."""
    grp = _picks(ctx).get("crafts")
    grp = grp if isinstance(grp, dict) else {}
    left = _whole(grp.get("left_out"))
    out = {"view": "crafting", "cards": [], "more": 0, "nothing_picked": False, "table_missing": False,
           "picked_text": _cut(grp["text"], MAX_LINE) if isinstance(grp.get("text"), str) else None,
           "left_out": left if left is not None and left >= 0 else 0}
    if not ctx.ref.has_blueprints():
        out["table_missing"] = True
        return out
    items = _craft_items(ctx)
    if not items:
        out["nothing_picked"] = True
        return out
    cards = []
    for item in items:
        card = _guard(lambda item=item: _item_card(ctx, item))
        if card is not None:
            cards.append(card)
    out["cards"], out["more"] = cards[:MAX_CRAFT_CARDS], max(0, len(cards) - MAX_CRAFT_CARDS)
    return out


def _craft_line(bp):
    """One line of Now's `crafts`: the name, then every need in the recipe's order ("Agricium 4.28 SCU",
    a choice with " (a choice)" after it, `catalogs.CHOICE_WORDS`), whole pieces within MAX_LINE
    (`_whole_pieces`, ", +N more")."""
    name = _craft_head(bp)["name"] or "?"
    pieces = []
    for n in bp.get("needs") or []:
        what = _need_what(n)
        if what is None:
            continue
        amount = _need_amount(n)
        pieces.append(what + (" " + amount if amount else "") + (catalogs.CHOICE_WORDS if n.get("alt") is True else ""))
    head = "%s: " % name
    body = _whole_pieces(pieces, ", ", MAX_LINE - len(head))
    return head + body if body else name


def now_crafts(ctx):
    """Now's `crafts` (ruling U125; dashboard/STATE.md "now"): {"lines", "more"}, a line for each of the
    first MAX_NOW_CRAFTS picked blueprints the table has, in the picked order; `more` counts the other
    picked blueprints the table has. None with no blueprint table or no such blueprint."""
    if not ctx.ref.has_blueprints():
        return None
    lines, n = [], 0
    for item in _craft_items(ctx):
        bp = ctx.ref.blueprint(item["key"])
        if bp is None:
            continue
        n += 1
        if len(lines) < MAX_NOW_CRAFTS:
            line = _guard(lambda bp=bp: _craft_line(bp))
            if line:
                lines.append(line)
    return {"lines": lines, "more": n - len(lines)} if lines else None


def reference_view(ctx, mode="flight", auto="now"):
    """The rig's reference cards. The cards themselves are a static file the
    page loads; this says only which mode to open them on and what the rules would show."""
    return {"view": "reference", "mode": mode, "auto": auto}


# ---------------------------------------------------------------------------- the contract tracker
# Stage TR1 (rulings U64 to U69, U72 to U76) made the model; stage TR2 turned the view
# `contracts` on with the page that draws it (`contracts` in plan.VIEWS, rules.TRACKER_ON True), so a
# payload carries `contracts_view` when the rules or a hand pick choose it. Every view's contract block
# carries `contract_row`'s keys (TR1's nine, TR2's `obj_n`, `obj_of` and `progress`).

LEAD_INS = ("Go to ", "Return to ", "Clear ")          # objective texts that name a place [seen 2026-12-05]
NO_BRIEFS = "The contract table is missing: no briefs."
NO_OBJECTIVE_YET = "No objective in the log yet"     # ruling U76: no objective of the contract seen
NO_OPEN_OBJECTIVE = "No open objective in the log"   # ...every one seen is done, failed or withdrawn
WINDOW_TEXT = "Delivery window: ?"
MAX_POOL_NAME = 40          # a blueprint pool's name inside `payout.blueprints`
NOT_SOLOABLE = "Not soloable"
GROUP_STEP = 7              # a mental, risk or skill rating of 7 is "not soloable" (ruling U38's predicate)
SITE_WHERE = {"indoors": "Indoors", "mixed": "Partly indoors", "open": "In the open"}   # "mixed": the user's, Dec 8
SITE_OWN = {(False, False): "No people of the site's own",
            (True, True): "The site's own people are not hostile by default",
            (True, False): "The site's own people are hostile by default",
            (None, False): "The site's own people, if any, are hostile by default"}   # else "?"
END_WORDS = {"complete": "Complete", "failed": "Failed", "abandoned": "Abandoned", "withdrawn": "Withdrawn"}
END_TONES = {"complete": "ok", "failed": "bad"}        # ruling U80: an ended row's `tone`; null for any other


def _num(x):
    """A finite number (not a bool), else None."""
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) != float("inf") else None


def _whole(x):
    return x if isinstance(x, int) and not isinstance(x, bool) else None


def _est_from(ctx):
    """'SCMDB, Dec 5': the estimates' source and fetched day as the contract catalog words them
    (`catalogs.contracts_doc`), or None."""
    src = ctx.ref.pay_source() or {}
    source, fetched = catalog.cut(src.get("source"), catalog.TEXT_CHARS), catalog.day(src.get("fetched"))
    return "%s, %s" % (source, fetched) if source and fetched else None


def _progress(c):
    """{"done", "open", "failed", "text"} over the objectives that are not withdrawn; `text` null with
    no objective seen."""
    objs = [o for o in c["objectives"] if o["state"] != "withdrawn"]
    done = sum(1 for o in objs if o["state"] == "complete")
    return {"done": done, "open": sum(1 for o in objs if o["state"] == "active"),
            "failed": sum(1 for o in objs if o["state"] == "failed"),
            "text": "%d of %d done" % (done, len(objs)) if objs else None}


def _place_of(o):
    """The place an objective names: its stop's place (the stop patterns), else the rest of a text
    that begins with one of LEAD_INS; None."""
    stop = o.get("stop") or {}
    place = stop.get("place") if isinstance(stop.get("place"), str) else None
    if not place and isinstance(o.get("text"), str):
        lead = next((x for x in LEAD_INS if o["text"].startswith(x)), None)
        place = o["text"][len(lead):] if lead else None
    return place.strip() or None if place else None


def _where(c, cur):
    """(the row's `where`, the place before its cut): the place the row's own objective `cur` names
    (`current` true, ruling U78), else the newest objective, open ones first, that names one (`current`
    false); (None, None) with none. A withdrawn objective is never asked, as `_progress` leaves it out
    (the lead's ruling on review T429 F5). Nothing from a marker, the giver or a table."""
    objs = [o for o in reversed(c["objectives"]) if o["state"] != "withdrawn"]
    tries = ([(cur, True)] if cur and cur["state"] != "withdrawn" else []) + \
        [(o, False) for o in [o for o in objs if o["state"] == "active"] + [o for o in objs if o["state"] != "active"]]
    for o, own in tries:
        place = _place_of(o)
        if place:
            return {"text": _cut(place, MAX_NAME_TEXT), "from": "objective", "current": own}, place
    return None, None


def _time(row):
    """A delivery window from the brief row's `deadline`: no figure and no end while
    DEADLINE_CHECKED is False; `expected` is worded nowhere."""
    if not isinstance(row, dict) or _num(row.get("deadline")) is None:
        return None
    return {"window": True, "text": WINDOW_TEXT, "ends_ms": None}


def _pay(ctx, c, row):
    """(pay, pay_from) in this order: the log's award, the record's fixed figure, SCMDB's
    estimate ("est."), else (None, None). A figure of the record or the estimate counts above 0; the log's
    counts from 0 (`_award`: below 0 is as no award, review T429 F4)."""
    r = _num(_award(c))
    if r is not None:
        return "%s aUEC" % money(r), "log"
    fig = _num(row.get("pay")) if isinstance(row, dict) else None
    if isinstance(row, dict) and row.get("pay_kind") == "fixed" and fig is not None and fig > 0:
        return "%s aUEC" % money(fig), "record"
    est = _num(ctx.ref.pay_estimate(c["internal"])) if isinstance(c["internal"], str) else None
    if est is not None and est > 0:
        return "est. %s aUEC" % money(est), "estimate"
    return None, None


def _percent_span(chances):
    """'25%', '25 to 100%' over the chances (0 to 1) that are figures; None with none; "?" when a
    figure is out of that range (the lead's ruling on review T429 F6: not "150%")."""
    xs = [x for x in (_num(v) for v in chances) if x is not None]
    if any(not 0 <= x <= 1 for x in xs):
        return "?"
    ps = sorted({round(x * 100) for x in xs})
    if not ps:
        return None
    return "%d%%" % ps[0] if len(ps) == 1 else "%d to %d%%" % (ps[0], ps[-1])


def _pool(e):
    """A pool's name with underscores as spaces, cut to MAX_POOL_NAME; "?" without one."""
    name = e.get("pool") if isinstance(e.get("pool"), str) else None
    return _cut(name.replace("_", " ").strip(), MAX_POOL_NAME) if name and name.strip() else "?"


def _size(e):
    n = _whole(e.get("size"))
    return number(n) if n is not None and n >= 0 else "?"


def _blueprints(row):
    """'25%: one of 12 in Example Pool'; '100%: 3 pools: Example Pool (12), Other Pool (4), +1 more';
    without any chance the text starts at "one of" or at the count. None with no list."""
    pools = [e for e in row.get("blueprints") or [] if isinstance(e, dict)] if isinstance(row.get("blueprints"), list) else []
    if not pools:
        return None
    if len(pools) == 1:
        text = "one of %s in %s" % (_size(pools[0]), _pool(pools[0]))
    else:
        named = ", ".join("%s (%s)" % (_pool(e), _size(e)) for e in pools[:2])
        text = "%d pools: %s%s" % (len(pools), named, ", +%d more" % (len(pools) - 2) if len(pools) > 2 else "")
    span = _percent_span([e.get("chance") for e in pools])
    return _cut("%s: %s" % (span, text) if span else text, MAX_LINE)


def _partial(row):
    """'Pays 76% at 76 to 99% done, 45% at 51 to 75%, 15% at 26 to 50%' from the row's `partial_pay`
    rows [least %, most %, share], in the record's order; None with none ("done" is the Architect's
    reading of the thresholds [verify])."""
    parts = []
    for p in row.get("partial_pay") or [] if isinstance(row.get("partial_pay"), list) else []:
        if not (isinstance(p, list) and len(p) == 3) or None in [_num(x) for x in p]:
            continue
        lo, hi, share = round(p[0]), round(p[1]), round(p[2] * 100)
        span = "%d%%" % lo if lo == hi else "%d to %d%%" % (lo, hi)
        parts.append("%d%% at %s%s" % (share, span, " done" if not parts else ""))
    return _cut("Pays " + ", ".join(parts), MAX_LINE) if parts else None


def _payout(ctx, c, b):
    """`payout` (ruling U64): {"pay", "pay_from", "rep", "blueprints", "partial"}, each
    null when not known. `b` is `RefData.brief`'s answer or None."""
    row = (b or {}).get("contract") or {}
    fam = (b or {}).get("family") or {}
    pay, pay_from = _pay(ctx, c, row)
    rep = None
    r = _num(row.get("rep"))
    if r is not None:
        lad = ctx.ref.ladder(fam.get("ladder")) if isinstance(fam.get("ladder"), str) else None
        name = (lad or {}).get("name")
        rep = "{:+,.0f}".format(round(r)) + (" with %s" % _cut(name, MAX_NAME_TEXT) if name else "")
    rep = ", ".join(x for x in (rep, takenlib.guild_rep(row, ctx.ref)) if x) or None      # the guild's beside it (T1076)
    return {"pay": pay, "pay_from": pay_from, "rep": rep,
            "blueprints": _blueprints(row), "partial": _partial(row)}


def _needs(ctx, row, fam):
    """The record's band of ranks in its ladder's words (ruling U67), the requirement only."""
    lad = ctx.ref.ladder(fam.get("ladder")) if isinstance(fam.get("ladder"), str) else None
    ranks = (lad or {}).get("ranks")
    band = row.get("rank")
    if not ranks or not (isinstance(band, list) and len(band) == 2):
        return None
    lo, hi, top = _whole(band[0]), _whole(band[1]), len(ranks) - 1
    if lo is None or hi is None or not 0 <= lo <= hi <= top:
        return None
    if lo == 0 and hi == top:
        return None
    if hi == top:
        return "%s or higher" % ranks[lo]
    if lo == hi:
        return "%s only" % ranks[lo]
    return "%s to %s" % (ranks[lo], ranks[hi])


def _marks(row):
    """'From the start', 'Not from the start', 'At 34% left', 'From the start; at 34% left'; None."""
    m = row.get("marks") if isinstance(row.get("marks"), dict) else {}
    parts = []
    if isinstance(m.get("from_start"), bool):
        parts.append("From the start" if m["from_start"] else "Not from the start")
    left = _num(m.get("at_percent_left"))
    if left is not None:
        parts.append(("at %d%% left" if parts else "At %d%% left") % round(left))
    return "; ".join(parts) or None


def _site(ctx, c, place):
    """`brief.site` (rulings U42, U67): `RefData.site_for` with the place the row's `where` was read
    from (before its cut), on an on-foot contract; when that fits none of the contract's sites, every
    site it lists; None when neither has a candidate, or the lookup is None."""
    s = _site_lookup(ctx, c, place)
    return _site_words(s) if s is not None else None


def _site_lookup(ctx, c, place):
    """The lookup `_site` words, kept apart so that Combat's `brief.site` (stage CB1, ruling U88) reads
    the same answer for its tones: `RefData.site_for` as `_site` says, or None. A contract of a guild hall's
    board lists no site (T1076): `_board_lookup`."""
    if c["setting"] != "foot":
        return _board_lookup(ctx, c)
    s = ctx.ref.site_for(c["internal"], place)
    if s is not None and s.get("candidates") == 0 and place is not None:
        s = ctx.ref.site_for(c["internal"], None)
    return s if _whole((s or {}).get("candidates")) else _board_lookup(ctx, c)


def _board_lookup(ctx, c):
    """What a board contract's record says of its site (`taken.board_site`): the template's word for indoors
    or the open, and whose site the job picks; None for any other contract, and off foot for one whose
    template gives no word (a delivery or a haul has no site to speak of). On foot an unknown word stays,
    and reads "?"."""
    s = takenlib.board_site(ctx.ref.brief_row(c["internal"])) if isinstance(c.get("internal"), str) else None
    return s if s is not None and (c["setting"] == "foot" or s["where"] is not None) else None


def _site_words(s):
    """The three words of a lookup `_site_lookup` answered: the block's `brief.site` and Combat's. A board
    contract's has no `candidates` (None), and its `own` is whose site the job picks, where the record says."""
    n = _whole(s["candidates"])
    return {"where": SITE_WHERE.get(s.get("where"), "?"),
            "own": s.get("people") or SITE_OWN.get((s.get("own_people"), s.get("own_not_hostile")), "?"),
            "candidates": None if n is None else "1 site" if n == 1 else "%s sites" % number(n)}


def _brief(ctx, c, b, place):
    """`brief` (ruling U67): null without a brief row; each key null where its source is."""
    if b is None:
        return None
    row = b.get("contract") or {}
    fam = b.get("family") or {}
    lawful = fam.get("lawful")
    steps = [row.get(k) for k in ("mental", "risk", "skill")]
    return {"law": LAW_WORDS.get(lawful) if isinstance(lawful, bool) else None,
            "unlawful": (lawful is False) if isinstance(lawful, bool) else None,       # ruling U80
            "shape": catalog.cut(fam.get("shape_word"), catalog.TEXT_CHARS),
            "solo": ctx.ref.scale_word("mental", row.get("mental")),
            "risk": ctx.ref.scale_word("risk", row.get("risk")),
            "group": NOT_SOLOABLE if any(_whole(x) == GROUP_STEP for x in steps) else None,
            "needs": " and ".join(x for x in (_needs(ctx, row, fam), takenlib.guild_needs(row, ctx.ref)) if x) or None,
            "marks": _marks(row),
            "site": _site(ctx, c, place),
            "taken": takenlib.taken_text(row, ctx.ref)}


def contract_row(ctx, c, order=None):
    """One held contract's row of the tracker (rulings U64 to U76). `order`:
    `_held_order(ctx)` when the caller has it. `payout` and `brief` are each made in a guard of their
    own: a part that raises is null and the rest stands."""
    order = _held_order(ctx) if order is None else order
    n = next((i + 1 for i, x in enumerate(order) if x is c), None)
    pin = ctx.f.pin
    cur = current_objective(c)
    shown = [o for o in _objective_order(c["objectives"]) if o["state"] != "withdrawn"]
    k = next((i + 1 for i, o in enumerate(shown) if o is cur), None) if cur else None
    progress = _progress(c)
    where, place = _where(c, cur)
    b = _guard(lambda: ctx.ref.brief(c["internal"])) if isinstance(c["internal"], str) else None
    t = _num(c.get("accepted"))
    # `count` in words as the block words it; `obj_n` and `obj_of` its two numbers (stage TR2), null
    # exactly when `count` is: the tracker's card draws the number by itself.
    counted = bool(k) and len(shown) > 1
    objective = {"text": cur["text"], "count": "Objective %d of %d" % (k, len(shown)) if counted else None,
                 "obj_n": k if counted else None, "obj_of": len(shown) if counted else None} \
        if cur else None
    # `pinnable` (T453 fix round 1, review finding 5): the pin route's own test of the id the page
    # sends, `pickgroups.contract_of` and `is_active` (service.py `_api_picks_pin`): false for a
    # contract held without a mission id (its id is "title:<title>"), which the route always refuses.
    pinnable = pickgroups.is_active(pickgroups.contract_of(ctx.state, _contract_id(c)))
    return {"id": _contract_id(c), "n": n, "title": _contract_title(c), "giver": c["giver_name"],
            "kind_name": _kind_name(c), "view": c["view"],
            "setting": SETTING_WORDS.get(c["setting"]) if isinstance(c["setting"], str) else None,
            "status": c["status"],
            "leads": bool(order) and order[0] is c,
            "pinned": pin is not None and c["mission_id"] == pin and bool(ctx.f.pin_stands),
            "pinnable": pinnable,
            "can_pin": pinnable and bool(ctx.caught_up),
            "accepted": {"text": "Accepted %s" % ctx.when(t), "ms": ctx.ms(t)} if t is not None else None,
            "objective": objective,
            "no_objective": None if objective else (NO_OBJECTIVE_YET if progress["text"] is None else NO_OPEN_OBJECTIVE),
            "progress": progress,
            "where": where,
            "time": _guard(lambda: _time((b or {}).get("contract"))),
            "payout": _guard(lambda: _payout(ctx, c, b)),
            "brief": _guard(lambda: _brief(ctx, c, b, place)),
            "unmapped": c["unmapped"]}


def _counted(n, one, many):
    return "%d %s" % (n, one if n == 1 else many)


def _kinds(order):
    """'2 hauling, 1 bounty': the counts by kind word in lower case, the most first, then A to Z."""
    by = {}
    for c in order:
        k = (_kind_name(c) or "other").lower()
        by[k] = by.get(k, 0) + 1
    return ", ".join("%d %s" % (n, k) for k, n in sorted(by.items(), key=lambda kn: (-kn[1], kn[0]))) or None


def _small_row(ctx, rid, title, giver, kind_name, counts):
    """A carried row's shape: {"id", "title", "giver", "kind_name", "progress", "pinned"}."""
    done, open_, failed = (_whole(x) or 0 for x in counts)
    total = done + open_ + failed
    return {"id": rid, "title": title, "giver": giver, "kind_name": kind_name,
            "progress": "%d of %d done" % (done, total) if total else None,
            "pinned": ctx.f.pin is not None and rid == ctx.f.pin}


def _pin_first(ctx, rows, key):
    """`rows` with the pin's row first, the rest in their order (ruling U74)."""
    pin = ctx.f.pin
    return sorted(rows, key=lambda r: pin is None or key(r) != pin)


def _carried(ctx):
    """`carried`: `ledger.carried_now`'s rows, the pin's first, at most MAX_CARRIED_ROWS. Null with no
    row or no ledger; with no game running, null once the state's own session reached the world (it
    has taken the earlier session's place, ruling U66)."""
    spawns = _whole(ctx.state.session.get("spawns"))
    if not ctx.f.live and spawns is not None and spawns > 0:
        return None
    rows = _pin_first(ctx, ledgerlib.carried_now(ctx.ledger, ctx.state), lambda r: r.get("id"))
    if not rows:
        return None
    # A row with no title reads as a held row does (the lead's ruling on review T429, choice 4).
    out = [_small_row(ctx, r.get("id"), r.get("title") or r.get("internal") or "Untitled contract", r.get("giver"),
                      r["kind"].capitalize() if isinstance(r.get("kind"), str) and r["kind"] else None,
                      (r.get("done"), r.get("open"), r.get("failed"))) for r in rows[:MAX_CARRIED_ROWS]]
    end = parse_time((ctx.ledger.get("carried") or {}).get("session_end"))
    text = "Held when the last session ended%s. Not seen in this one." % (", %s" % ctx.when(end) if end is not None else "")
    return {"text": text, "rows": out, "more": len(rows) - len(out)}


def _last(ctx):
    """`last` (rulings U66, U74): with no game running, the state's still-active contracts in the
    carried row's shape, the pin's first, then the most recently touched; null with none."""
    cs = _pin_first(ctx, ctx.state.current_contracts(), lambda c: c["mission_id"])
    if not cs:
        return None
    rows = []
    for c in cs[:MAX_CARRIED_ROWS]:
        p = _progress(c)
        rows.append(_small_row(ctx, _contract_id(c), _contract_title(c), c["giver_name"], _kind_name(c),
                               (p["done"], p["open"], p["failed"])))
    s = ctx.state.session
    end = (s.get("ended") or {}).get("t") if isinstance(s.get("ended"), dict) else None
    end = _num(end) if _num(end) is not None else _num(s.get("last_t"))
    return {"text": "As the last session ended" + (", %s" % ctx.when(end) if end is not None else ""),
            "rows": rows, "more": len(cs) - len(rows)}


def _ended(ctx):
    """`ended` (ruling U68): the state's contracts with an end status, newest end first, at most
    MAX_ENDED; `pay` the log's printed amount only. Null with none."""
    cs = [c for c in ctx.state.contracts.values() if c["status"] not in (None, "active")]
    if not cs:
        return None
    cs.sort(key=lambda c: (_num(c.get("ended")) is not None, _num(c.get("ended")) or 0, c.get("touched") or c.get("t") or 0),
            reverse=True)
    rows = []
    for c in cs[:MAX_ENDED]:
        t, r = _num(c.get("ended")), _num(_award(c))
        st = c["status"] if isinstance(c["status"], str) else ""
        rows.append({"title": _contract_title(c), "giver": c["giver_name"],
                     "end": END_WORDS.get(st, st.capitalize() or None), "tone": END_TONES.get(st),
                     "text": ctx.when(t) if t is not None else None,
                     "pay": "%s aUEC" % money(r) if r is not None else None})
    return {"rows": rows, "more": len(cs) - len(rows)}


def _history(ctx):
    """`history`: `ledger.history_now` in words; null when it answers None."""
    h = ledgerlib.history_now(ctx.ledger, ctx.state, ctx.now)
    if h is None:
        return None
    parts = ["%d completed" % h["completed"]] + ["%d %s" % (h[k], k) for k in ("failed", "abandoned", "withdrawn") if h[k] > 0]
    pay = _num(h.get("pay"))
    return {"text": ("Last 7 days, at least: " if h["at_least"] else "Last 7 days: ") + ", ".join(parts),
            "at_least": bool(h["at_least"]),
            "by_giver": [{"giver": g, "done": n} for g, n in h["by_giver"]],
            "pay": "%s aUEC printed by the log" % money(pay) if pay is not None else None}


def contracts_view(ctx):
    """The contract tracker's model (dashboard/STATE.md "contracts"). Live: every
    active contract in `held`, the leading one first (ruling U73). With no game running: `held` empty,
    the head "No game running", the state's still-active contracts under `last` (ruling U66)."""
    live = bool(ctx.f.live)
    rows, more = [], 0
    if live:
        order = _held_order(ctx)
        rows = [contract_row(ctx, c, order) for c in order[:MAX_HELD]]
        more = len(order) - len(rows)
        head = {"held": len(order), "text": "No contract held" if not order else _counted(len(order), "contract held", "contracts held"),
                "kinds": _kinds(order), "pinned": bool(ctx.f.pin_stands)}
    else:
        head = {"held": 0, "text": "No game running", "kinds": None, "pinned": False}
    est = any((r["payout"] or {}).get("pay_from") == "estimate" for r in rows)
    return {"view": "contracts", "head": head, "held": rows, "more_held": more,
            "est_from": _guard(lambda: _est_from(ctx)) if est else None,      # review T429 F2: its own guard
            "note": None if _guard(ctx.ref.has_briefs, True) else NO_BRIEFS,
            "carried": _guard(lambda: _carried(ctx)),
            "last": None if live else _guard(lambda: _last(ctx)),
            "ended": _guard(lambda: _ended(ctx)),
            "history": _guard(lambda: _history(ctx))}


# ---------------------------------------------------------------------------- the view Trade (plan T998 MG4)
#
# Plan T998 M-R1, M-R4 (stage MG4, placement A): the best margins in a view of their own, picked by hand or by rule
# `kiosk`. One desk, two views: the head is Cargo's desk's own (`_desk`), and the block is `margins_block` as MG3
# built it, from the answer in hand. With the desk off, or no hint at all (a replay), the view says so in one of
# the two sentences below, its only wording of its own.

TRADE_OFF = "The trade desk is off. Turn it on in Settings, under Trade desk."
TRADE_NO_HINT = "A replay has no trade desk: it never goes online."


def _trade_desk(ctx):
    """The view's `desk`: `_desk`'s five head values and `fail`. None while the desk is off.

    `fail` (ruling c of the stage's brief, as the lead ruled on T1025's finding 2, Dec 18) is the desk's own run
    failing alone: `_desk_note`'s first row, "Could not ask at <time>: <reason>", a run that got no answer and is
    newer than the answer in hand (or with none in hand), else None. Never the reason of a failed `routes` child
    inside a kept answer ("the trade reader does not know this ship"), which `_desk` also words as a "failed"
    note: Trade is about the margins, and a routes child's failure belongs to Cargo."""
    d = _desk(ctx)
    if d is None:
        return None
    out = {k: d[k] for k in ("state", "can_ask", "ask_word", "asked", "busy")}
    t = _desk_hint(ctx)
    failed, held = _obj(t.get("failed")), _held(t)
    fail_t = parse_time(failed.get("when"))
    asked_t = parse_time(held.get("asked")) if held else None
    own = bool(failed) and (held is None or fail_t is None or asked_t is None or fail_t > asked_t)   # as `_desk_note`
    out["fail"] = d["note"] if own and d["note_kind"] == "failed" else None
    return out


def _trade_margins(ctx, t):
    """The view's `margins`: `margins_block` on the answer in hand (`_held`): its margins part's trimmed object
    when that child answered (exit 0 or 4), else the failed child's reason (M-V4); the answer's `for.system`, the
    hint's `system`, the desk's rule for "here", the clock, when it was asked and the pin's key."""
    held = _held(t)
    part = held.get("margins") if isinstance(held, dict) else None
    answer = failed = None
    if isinstance(part, dict):
        ex, obj = part.get("exit"), part.get("obj")
        if isinstance(obj, dict) and ex in (0, 4) and not isinstance(ex, bool):
            answer = obj
        else:
            failed = _text(part.get("reason"), MAX_LINE) or "the reason is not known"
    asked_t = parse_time(held.get("asked")) if isinstance(held, dict) else None
    return margins_block(answer, _obj(_obj(held).get("for")).get("system"), t.get("system"),
                         lambda n: _desk_here(ctx, n), failed, ctx.now, asked_t, _pin_key(t))


def trade_view(ctx):
    """The view Trade's model (dashboard/STATE.md "trade"): `{"view", "desk", "margins", "off"}`. With the
    desk on, `desk` (`_trade_desk`) and `margins` (`_trade_margins`), each in a guard of its own (a fault costs
    its key only), and `off` None; with the hint a dict whose `enabled` is not True, `desk` and `margins` None
    and `off` TRADE_OFF; with no hint (a replay), the same with TRADE_NO_HINT."""
    t = getattr(ctx, "trade", None)
    if not isinstance(t, dict):
        return {"view": "trade", "desk": None, "margins": None, "off": TRADE_NO_HINT}
    if t.get("enabled") is not True:
        return {"view": "trade", "desk": None, "margins": None, "off": TRADE_OFF}
    return {"view": "trade", "desk": _guard(lambda: _trade_desk(ctx)),
            "margins": _guard(lambda: _trade_margins(ctx, t)), "off": None}


def daylight_view(ctx):
    """The Daylight section (plan T1144): the body to open on, every body's clock and the user's own rows. The places are
    the catalog's (`GET /api/catalog/daylight`), and the page counts by itself: nothing here moves `next_change_ms`."""
    return daylight.view(ctx, ctx.daylight, lambda c: (_contract_id(c), _contract_title(c)))


MODELS = {"now": now_view, "travel": travel_view, "mining": mining_view, "salvage": salvage_view,
          "combat": combat_view, "cargo": cargo_view, "mission": mission_view, "refinery": refinery_view,
          "selling": selling_view, "preflight": preflight_view, "idle": idle_view,
          "contracts": contracts_view, "crafting": crafting_view, "trade": trade_view,
          # stage EV: the status pages. Not in plan.VIEWS until their page stage, so no pick reaches them yet
          "ship": ship_status, "me": me_status, "game": game_status,
          "daylight": daylight_view}      # plan T1144: picked by hand, no rule shows it


def model(ctx, view, chosen=None):
    if view == "reference":
        chosen = chosen or {}
        return reference_view(ctx, chosen.get("mode", "flight"), chosen.get("auto", "now"))
    return MODELS.get(view, now_view)(ctx)

# ---------------------------------------------------------------------------- the hands (stage K4)

STRIP_VIEWS = ("travel", "mining", "salvage", "combat", "cargo")   # the views whose model carries `controls`


def hands(ctx, view):
    """The payload's `hands` (plan T781 §4.6, §4.7; stage K4): what the user's hands are on, from
    the stream's model (seat, `eva`, `ship.type`), the ships table (a ground vehicle's class), the
    state's `held` (only while the game runs: a crash with no quit line leaves it set, review T795)
    and health, with the list's controls for a ground vehicle, a held tool or on foot. `rig` on a
    view with a rig strip, else `none`. The ground vehicle's name is the strip's (the ships table's
    or the log's, never the stream's text); the tool's and its head's are the list's."""
    st = ctx.state
    f = ctx.f
    m = f.readouts if isinstance(f.readouts, dict) else None
    ship = m.get("ship") if m is not None else None
    held = st.held if f.live and isinstance(st.held, dict) else None
    k = ctx.keys or {}
    snap, word = k.get("snap"), k.get("word", "none")
    tools = (snap.lists or {}).get("tools") if snap is not None else None
    w, fam, tool = keyslib.context(f.seat, m.get("eva") if m is not None else None, st.health["status"],
                                   ship.get("type") if isinstance(ship, dict) else None, _ground_vehicle(ctx),
                                   held, ctx.now, tools, view in STRIP_VIEWS)
    name = None
    if w == "ground":
        n = _seat_ship_name(ctx, _ship_name(ctx))
        name = None if n == SEAT_SHIP_WORD else n
    since = keyslib.held_age(held, ctx.now) if w == "tool" else None
    return keyslib.hands_block(w, snap, word, tool, fam, since, name)
