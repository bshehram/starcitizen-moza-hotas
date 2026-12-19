"""Which view to show: a small table of rules, the first row that fits wins.

A pure function of the state, the plan, the user's hand pick and whether the game process is
running; it never reads the clock. `choose()` answers with the view, the rule that picked it, a
plain reason, and the *context*: a short key naming what the rule saw (this jump, this leg of
this run, this contract, this ship). A view picked by hand is kept while the context is the same
and dropped the moment it changes ("a view picked by hand stays until the context next changes"):
the service stores the pick with the context it was made in (`pick()`), and forgets it
when `choose()` says `pick_dropped`.

The log does not say which operator mode the seat is in, so these rows are the best signal for
the activity there is. Tune them here, in `RULES`.

**The seat.** The log records leaving a seat, never taking one, so after getting up and sitting
down again in the same ship it still says "out of the seat". When the telemetry stream is on, its
model (`readouts.clean`) says "pilot" or "seat" (in a vehicle's seat) or "foot". `Facts` follows
it in two cases only: in a seat of the log's own ship (`same_ship`), and on foot. In any other
case (another vehicle, no usable class, no model) the log's answer stands. The
model counts only while the game runs and the log says the user is in the game world
(`session["game"]` "in_game"): at the main menu, while the game starts, after it ended, or with
no game process, its seat is not taken (the T036 review, F8). A stale model (connected but silent) keeps its seat: its block stays on the
page, dimmed, until `Readouts.sample()` ends it after `readouts.HOLD_S`, and the seat lasts as
long, so a few seconds of silence do not turn the view or drop a pick (stage 6b-A2, the
Architect's decision in T045; until then a stale model gave the log's answer at once). The ship
is always the log's record: the stream never invents one. `choose()` and `pick()` must be
given the same model, or a pick is made in one context and dropped at the next build.

**Stage FW6 (rulings U18 to U20).** `choose()`, `auto()` and `pick()` also
take the rig's model (`rig`, `operatormode.Tracker`'s `{"operator", "laser"}`, or None) and the
pinned mission id (`pin`, or None); `Facts` keeps both, and neither enters the state. Like the
stream's model, both must be the same in `choose()` and `pick()` (the board reads them the same
way in both: `pinned`). Three rows come with them: `contracts` (the tracker, behind
`TRACKER_ON`, which stage TR2 turned on with the page that draws it), `operator` (the mode knob in a
ship with no single job) and `bought` (Cargo where Now would stand after a commodity buy). The
leading contract is one function, `leading()`: the pinned one while the pin stands, else the one
worked last when that was after the newest accept, else the most recently touched. Every limit is
counted in the log's event time.
"""
import hashlib
import re

from .plan import REFERENCE, VIEWS, current_run
from .words import clock, compatible, day_clock, local, parse_time

# An open quantum target older than this, in event time, is an intention that was dropped:
# targets outnumber arrivals about 1.4 to 1 [ref]. 20 minutes covers a long jump with a
# hangar queue before it [my reasoning].
STALE_TARGET_S = 20 * 60
LEG_WINDOW = 2              # how far ahead of the last leg reached an arrival may match (one skipped)
# PLAN T277 §4.9: how long, in event time, the two rules that stand in for Now at a station hold.
# A sale logged here brings up Selling for 15 minutes (each new sale renews them); an arrival at a
# refinery station after mining, or where an order completed, brings up Refinery for 20 minutes
# from the arrival [user, O3; the figures are the plan's].
SALE_HOLD_S = 900
STATION_HOLD_S = 1200
# Stage FW6: rule `contracts` brings up the contract tracker. It cannot fit
# while this is False. Stage TR2 turned it on, with `contracts` in plan.VIEWS, in the commit that
# draws the view.
TRACKER_ON = True
# How long, in event time, rule `bought` holds Cargo after a commodity buy: two hours [user].
# A buy exactly this old still fits; one second older does not.
BOUGHT_HOLD_S = 7200
# Plan T998 M-R2 (stage MG4): how long, in event time, rule `kiosk` holds Trade after a commodity kiosk's newest
# line (`State.kiosk_t`): 15 minutes [user, Dec 18]. A line exactly this old still fits; one second older does not.
KIOSK_VIEW_S = 900
# The operator words of the rig's model (operatormode.py) that rule `operator` follows, and its view.
OPERATOR_VIEWS = {"MINE": ("mining", "Mining"), "SALV": ("salvage", "Salvage")}


class Facts:
    """What the rules look at, read once from the state, the plan, the stream's model, the rig's
    model and the pin."""

    def __init__(self, state, plan, game_running, readouts=None, tz=None, rig=None, pin=None, trade=None):
        self.state = state
        # Plan T943 R-N6: the trade desk's pinned run while the desk is on and a step of it is open, else
        # None (`trade_pin` of the service's `hints["trade"]`, as given). Read by rule `trade_pin` only.
        self.trade_pin = trade_pin(trade)
        # Plan T998 M-R2: the trade desk on (the hint a dict whose `enabled` is True, as `trade_pin` reads it).
        # Read by rule `kiosk` only.
        self.trade_on = isinstance(trade, dict) and trade.get("enabled") is True
        self.tz = tz                # the build's zone, for the times in a `why` (NP-R50); None: this computer's
        # Stage FW6: the rig's model (operatormode's {"operator", "laser"}, or None) and the pinned
        # mission id (or None), as given. Read by rules `operator`, `contracts` and `contract`; never
        # written into the state.
        self.rig = rig
        self.pin = pin if isinstance(pin, str) and pin else None
        # The stream's model as given (the views read it from here), its seat while the log
        # says the user is in the game world, and the class of the vehicle it is in (a key; None
        # without a ship part). A stale model keeps its seat: `Readouts.sample()` ends it after
        # HOLD_S, so the seat lasts exactly as long as its readings on the page.
        self.readouts = readouts
        m = readouts if isinstance(readouts, dict) else None
        in_world = bool(game_running) and state.session["game"] == "in_game"
        seat = m.get("seat") if m is not None and in_world else None
        self.seat = seat if seat in SEATS else None
        part = m.get("ship") if m is not None else None
        cls = part.get("class") if isinstance(part, dict) else None
        self.stream_class = cls if isinstance(cls, str) and CLASS_SHAPE.fullmatch(cls) else None
        s = state.session
        self.live = bool(game_running) and s["game"] != "ended"
        self.game = s["game"]
        self.health = state.health["status"]
        q = state.quantum
        last = s["last_t"] or 0
        self.jump = q if (q and q["closed"] is None and q["arrived"] is None
                          and last - q["selected"] <= STALE_TARGET_S) else None
        self.run = current_run(plan)
        self.progress = run_progress(state, self.run)
        loc = state.location
        self.here = state.names.place(loc["code"]) if loc and loc["left"] is None else None
        self.sell = [x for x in (plan or {}).get("sell") or []
                     if self.here and x.get("where") and _same_place(state, x["where"], self.here)]
        cs = state.current_contracts()
        # Stage FW6 (ruling U18): the active contracts, whether the pin stands (its contract is one
        # of them), the contract worked since the newest accept (or None), and the leading one.
        self.active = cs
        self.pin_stands = self.pin is not None and any(c["mission_id"] == self.pin for c in cs)
        self.worked = _worked_since_accept(cs)
        self.contract = _leading(cs, self.pin)
        self.combat_contract = next((c for c in cs if c["view"] == "combat"), None)
        sh = state.ship
        info = state.ship_info() if sh else None
        self.ship = sh
        self.ship_info = info
        # The stream may do two things only: put the user back in the log's own ship when its
        # vehicle is that ship (`same_ship`), or say on foot. A seat in any other vehicle, or in
        # one with no usable class, leaves the log's answer (the T036 review: after the seat
        # line, a seat in another ship put the user back in the log's ship).
        if self.seat in SHIP_SEATS and sh and sh["own"] and same_ship(sh, self.stream_class, state.ref):
            seated = True
        elif self.seat == "foot":
            seated = False
        else:                                       # no model or seat, another vehicle, not in the world
            seated = bool(sh and sh["own"] and sh["aboard"] and sh["seated"] is not False)
        self.ship_job = (info or {}).get("job") if seated else None
        self.seated = seated
        self.on_foot = not seated


SEATS = ("pilot", "seat", "foot")
SHIP_SEATS = ("pilot", "seat")
# The shape readouts.clean() keeps a class name in (readouts.CLASS_RE, checked equal by
# tests/test_readouts.py). Checked again here, whatever model is given: the class is only ever a
# key, into the reference table and for `same_ship`. The strip never words it (it names the
# vehicle from the table, the log, or the fixed word "Ship": views._seat_ship_name, the T036
# review's F1).
CLASS_SHAPE = re.compile(r"[A-Za-z0-9_]{1,64}", re.ASCII)


def same_ship(sh, cls, ref=None):
    """Is the log's ship record `sh` the vehicle of class `cls` the stream is in? Its class,
    without regard to case, or its name fitting the class: with the reference `ref` given, by the
    one name rule (`RefData.ship_fit`, the class's own name in the table first, plan T442 R3);
    with none, by the words alone (`words.compatible`). Both callers pass the table (`Facts`,
    `views._seat_ship_name`). With no class the answer is no: an unknown class fits any name, and
    the stream must not put the user in a ship the log has not tied to it."""
    if not sh or not isinstance(cls, str) or not cls:
        return False
    if isinstance(sh.get("class"), str) and sh["class"].lower() == cls.lower():
        return True
    name = sh.get("name")
    if not (isinstance(name, str) and name):
        return False
    return ref.ship_fit(name, cls) > 0 if ref is not None else compatible(name, cls)


# ---------------------------------------------------------------- the leading contract (stage FW6)

def _accept_t(c):
    """A contract's accept time for the rules: its `accepted`, else the time the state first saw it
    (`t`: a contract from an earlier launch has no accept line), else 0 (ruling U18)."""
    for k in ("accepted", "t"):
        v = c.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return v
    return 0


def _worked_since_accept(cs):
    """Of the active contracts `cs` (the most recently touched first), the one with the latest
    `worked_t`, when that is later than the newest accept among them; else None. Ties go to the
    most recently touched (`max` keeps the first)."""
    if not cs:
        return None
    newest = max(_accept_t(c) for c in cs)
    worked = [c for c in cs if isinstance(c.get("worked_t"), (int, float)) and c["worked_t"] > newest]
    return max(worked, key=lambda c: c["worked_t"]) if worked else None


def _leading(cs, pin):
    """`leading()` over the active contracts already read (the most recently touched first)."""
    if not cs:
        return None
    if pin is not None:
        for c in cs:
            if c["mission_id"] == pin:
                return c                        # the pin stands: its contract is active
    return _worked_since_accept(cs) or cs[0]


def leading(state, pin):
    """The leading contract (ruling U18): with `pin` a mission id, that contract
    while the pin stands (it is active in the state); else, when some active contract has a
    `worked_t` later than the newest accept among the active contracts, the one worked last; else
    the most recently touched active contract (`state.current_contracts()[0]`). None with none
    active. `Facts.contract`, so rule `contract` shows the worked contract's view: a marker line on
    another contract no longer takes the lead; a new accept does, until a contract is worked again."""
    return _leading(state.current_contracts(), pin if isinstance(pin, str) and pin else None)


def pinned(picks):
    """The pinned mission id in the user's picks as `picks.clean` reads them (`plan.clean_user`'s
    `picks`), or None. board.build and board.pick both read the pin through this, so the rules get
    the same value in both."""
    p = picks.get("pin") if isinstance(picks, dict) else None
    m = p.get("mission") if isinstance(p, dict) else None
    return m if isinstance(m, str) and m else None


def _same_place(state, text, place):
    n = state.names
    p = n.find_place(text)
    return p is not None and p == place


def leg_places(state, leg):
    """Every place key a plan leg can mean: its codes (from either family), its `place`, its
    `to` read as a name."""
    n = state.names
    out = set()
    for code in leg.get("codes") or []:
        p = n.place(code)
        if p:
            out.add(p)
    if leg.get("place"):
        out.add(leg["place"])
    p = n.find_place(leg.get("to"))
    if p:
        out.add(p)
    return out


def run_progress(state, run):
    """How far the session has come along the run's legs.

    Legs are reached in order: walking the places the log shows (quantum arrivals and inventory
    locations, in time), a place moves the run on when it is one of the next LEG_WINDOW legs
    after the last one reached, so a start at the run's last stop does not count as its end.
    Legs the plan marks `done` (Claude marks them after a session) are passed already.

    Returns {"reached": index or None, "at": index the user is at now or None, "heading": index
    of the leg the open quantum target goes to or None, "now": the leg shown as current, "done":
    sorted list of indices}.
    """
    out = {"reached": None, "at": None, "heading": None, "now": None, "done": []}
    if not run or not run.get("legs"):
        return out
    legs = run["legs"]
    places = [leg_places(state, g) for g in legs]
    p = max([g["index"] for g in legs if g.get("done")], default=-1)
    seen = p
    names = state.names
    for visit in state.places:
        pl = names.place(visit["code"])
        for j in range(max(seen, 0), min(len(legs), seen + 1 + LEG_WINDOW)):
            if pl in places[j]:
                seen = j
                break
    out["reached"] = seen if seen >= 0 else None
    loc = state.location
    here = names.place(loc["code"]) if loc and loc["left"] is None else None
    if seen >= 0 and here is not None and here in places[seen]:
        out["at"] = seen
    q = state.quantum
    if q and q["closed"] is None and q["arrived"] is None:
        tp = names.place(q["target"])
        for j in range(max(seen, 0), min(len(legs), seen + 1 + LEG_WINDOW)):
            if tp in places[j] and j != out["at"]:
                out["heading"] = j
                break
    if out["heading"] is not None:
        out["now"] = out["heading"]
    elif out["at"] is not None:
        out["now"] = out["at"]
    elif seen + 1 < len(legs):
        out["now"] = seen + 1
    done = {g["index"] for g in legs if g.get("done")}
    if out["now"] is not None:
        done.update(range(0, out["now"]))
    elif seen >= 0:
        done.update(range(0, seen + 1))
    out["done"] = sorted(done)
    return out


# ---------------------------------------------------------------------------- the table

def _contract_view(f):
    c = f.contract
    return c["view"] or "mission"


def _downed_view(f):
    # The first plan put Now with the alert on top; the chosen mockup draws a downing in a fight on
    # the Combat view, the alert across it (#downed). So: Combat when a combat
    # contract is active, otherwise Now. The alert is on top either way.
    return "combat" if f.combat_contract else "now"


# ---------------------------------------------------------------- the two rules in Now's place
#
# PLAN T277 §4.9 [user, O3]: with no plan run current, Selling and Refinery come up by themselves at
# a station, held so that they can only stand where Now would have stood. Five limits do it: they are
# the last rows above `else`; they carry Now's own context key (`now:<here>`, `_context`'s last
# line), so a view picked by hand outlives them; each needs evidence, not a location, and no plan run
# current; each needs the user on foot (`Facts.on_foot`), Refinery also docked, with a pilot seat
# left since the arrival (`state.ship_left`, round 5f, NP-R63); and each ends by itself, by a limit in
# the log's event time (`session["last_t"]`, never the clock) or when the place changes. A missing
# fact never makes one fit: no place, no arrival (`stay["docked_t"]`), no seat left, no table.

def _station_base(f):
    """What both rules need first: in the game world, no plan run current, on foot, at a known place."""
    return (f.game == "in_game" and f.run is None and f.on_foot and f.here is not None
            and f.state.session["last_t"] is not None)


def _sales_here(f):
    """The commodity sales logged at the current place that went through (or whose result the log
    did not give), oldest first: `state.trade` rows whose `at` names this place."""
    names = f.state.names
    return [r for r in f.state.trade
            if r.get("kind") == "commodity_sell" and r.get("result") in ("Success", None)
            and isinstance(r.get("t"), (int, float)) and r.get("at") and names.place(r["at"]) == f.here]


def _sold_here(f):
    """A sale logged here at most SALE_HOLD_S before the session's last event: its row, else None."""
    if not _station_base(f):
        return None
    # Round 5a: a sale counts only in the stay it was made in (`stay`, P1's), so a jump and back,
    # the menu or a respawn does not bring Selling back. No stay, no rule.
    stay = f.state.stay
    if not (stay and stay["place"] == f.here):
        return None
    last = f.state.session["last_t"]
    recent = [r for r in _sales_here(f) if r["t"] >= stay["t"] and last - r["t"] <= SALE_HOLD_S]
    return recent[-1] if recent else None


def _orders_here(f):
    """The refinery orders the log saw complete at this station (`station`, a name, read back to a
    place key as the Refinery view does)."""
    names = f.state.names
    return [r for r in f.state.refinery
            if isinstance(r.get("t"), (int, float)) and r.get("station")
            and names.find_place(r["station"]) == f.here]


def _refinery_here(f):
    """Refinery's evidence, or None: ("mined", docked_t) when the session's first mining evidence
    came before this stay's arrival, else ("order", t) for the newest order completed here. Needs a
    docked location at a place with a refinery, an arrival in this stay (`stay["docked_t"]`, None
    after a log-in, a return from the menu or a respawn there) at most STATION_HOLD_S before the
    session's last event, no sale here since that arrival, and a pilot seat left at or after that
    arrival (`state.ship_left`, NP-R63): flying through a place's landing zone never fits. The
    landing id, and so the arrival, is gained in flight on entering the zone, and "on foot" is only
    "not known to be seated", which stays true after the user sits down again; the seat left is the
    line that shows a stop. A `ship_left` with no number `t` gives no fit."""
    if not _station_base(f):
        return None
    st = f.state
    loc, stay = st.location, st.stay
    if not (loc and loc["docked"] and loc["left"] is None):
        return None
    if not (stay and stay["place"] == f.here and stay["docked_t"] is not None):
        return None
    docked = stay["docked_t"]
    left = st.ship_left
    if not (isinstance(left, dict) and isinstance(left.get("t"), (int, float)) and left["t"] >= docked):
        return None
    if st.session["last_t"] - docked > STATION_HOLD_S or not st.ref.has_refinery(f.here):
        return None
    if any(r["t"] > docked for r in _sales_here(f)):
        return None
    if st.mined_t is not None and st.mined_t < docked:
        return ("mined", docked)
    orders = _orders_here(f)
    return ("order", orders[-1]["t"]) if orders else None


def _why_time(f, t):
    """A time in a rule's `why`, in the build's zone (`f.tz`; None: this computer's): the clock
    without seconds, with the day before it when its local date is not the session's last event's.
    The rules get no `now` and read no clock: the session's last event is their time (NP-R50)."""
    last = f.state.session["last_t"]
    if last is not None and local(t, f.tz).date() != local(last, f.tz).date():
        return day_clock(t, f.tz)
    return clock(t, f.tz, seconds=False)


def _sold_here_why(f):
    return "A sale was logged here at %s" % _why_time(f, _sold_here(f)["t"])


def _refinery_here_why(f):
    how, t = _refinery_here(f)
    if how == "mined":
        return "On foot at a refinery after mining this session (docked %s)" % _why_time(f, t)
    return "A work order completed here at %s" % _why_time(f, t)


# ---------------------------------------------------------------- stage FW6's three rules

def _contract_kind(c):
    return c["view"] or "mission"


def _tracker(f):
    """Rule `contracts`: `TRACKER_ON` (read at each call); two or more active contracts whose views
    differ; no pin stands (a waiting pin, whose contract is not active, does not); and no active
    contract worked since the newest accept among them (U18, U20)."""
    if TRACKER_ON is not True:
        return False
    cs = f.active
    return (len(cs) >= 2 and len({_contract_kind(c) for c in cs}) >= 2
            and not f.pin_stands and f.worked is None)


def _tracker_key(f):
    ids = sorted((c["mission_id"] or c["title"] or "") for c in f.active)
    return "contracts:%s" % hashlib.sha1("\n".join(ids).encode("utf-8", "replace")).hexdigest()[:16]


def _operator(f):
    """Rule `operator` (ruling U19): "MINE" or "SALV" when it fits, else None. Seated (as `Facts`
    works it out) in a ship that is the user's own whose table job is None; the stream's model a
    dict with a dict `ship` part (without it the band draws no MODE cell); the rig's model a dict
    whose `operator` is MINE or SALV. Never on "?", any other word, or a missing model of either
    kind."""
    sh = f.ship
    if not (f.seated and sh and sh["own"]) or f.ship_job is not None:
        return None
    m = f.readouts
    if not (isinstance(m, dict) and isinstance(m.get("ship"), dict)):
        return None
    op = f.rig.get("operator") if isinstance(f.rig, dict) else None
    return op if isinstance(op, str) and op in OPERATOR_VIEWS else None


PIN_DONE_KEYS = (("buy", "sell"), ("buy2", "sell2"))   # plan T943 R-N2, R-N4: a pin's `done`, leg by leg


def pin_steps(pin):
    """Plan T943 R-N4: a trade pin's steps in order, as (`done` key, the time it was logged done or None):
    two a leg (buy, sell; then buy2, sell2 for a circuit's second leg), over its first two legs that are
    objects; [] for anything that is not such a pin. A step is done only by a time that reads as one."""
    if not isinstance(pin, dict):
        return []
    legs = pin.get("legs")
    n = min(2, sum(1 for x in legs if isinstance(x, dict))) if isinstance(legs, list) else 0
    done = pin.get("done") if isinstance(pin.get("done"), dict) else {}
    return [(k, parse_time(done.get(k))) for pair in PIN_DONE_KEYS[:n] for k in pair]


def trade_pin(trade):
    """Plan T943 R-N6: the pin of `trade` (the service's `hints["trade"]`) while the desk is on
    (`enabled` True) and a step of it is still open, else None. A finished pin chooses nothing."""
    if not isinstance(trade, dict) or trade.get("enabled") is not True:
        return None
    steps = pin_steps(trade.get("pin"))
    return trade["pin"] if any(t is None for _, t in steps) else None


def _ship_name(f):
    return (f.ship_info or {}).get("name") or f.ship["name"] or "your ship"


def _bought(f):
    """Rule `bought`: the state's `bought` fact when it fits, else None. In the game world, no plan
    run current, no active contract, `state.bought` set, and the session's last event at most
    BOUGHT_HOLD_S after the buy (event time, never the clock)."""
    if f.game != "in_game" or f.run is not None or f.active:
        return None
    b = getattr(f.state, "bought", None)
    last = f.state.session["last_t"]
    if not isinstance(b, dict) or not isinstance(b.get("t"), (int, float)) or last is None:
        return None
    return b if last - b["t"] <= BOUGHT_HOLD_S else None


def _kiosk(f):
    """Rule `kiosk` (plan T998 M-R2): the time of the commodity kiosk's newest line when the rule fits, else None.
    In the game world, on foot, the trade desk on, no plan run current, no active contract, and the session's last
    event at most KIOSK_VIEW_S after the kiosk's newest line (`State.kiosk_t`; event time, never the clock)."""
    if f.game != "in_game" or not f.on_foot or not f.trade_on or f.run is not None or f.active:
        return None
    t = getattr(f.state, "kiosk_t", None)
    last = f.state.session["last_t"]
    if not isinstance(t, (int, float)) or isinstance(t, bool) or last is None:
        return None
    return t if 0 <= last - t <= KIOSK_VIEW_S else None


def _bought_why(f):
    b = _bought(f)
    # The commodity's name from the reference table; never the resource's id, which is a GUID.
    return "Bought %s at %s" % (b.get("commodity") or "a commodity", _why_time(f, b["t"]))


RULES = [
    # (rule, test, view, why)
    ("no_game", lambda f: not f.live, "idle",
     lambda f: "The game is not running"),
    ("menu", lambda f: f.game in ("menu", "not_running"), "preflight",
     lambda f: "The game is starting or at the main menu"),
    ("downed", lambda f: f.health in ("downed", "dead"), _downed_view,
     lambda f: "Downed" if f.health == "downed" else "Died"),
    ("travel", lambda f: f.jump is not None, "travel",
     lambda f: "Quantum target chosen, not arrived yet"),
    ("leg", lambda f: f.progress["at"] is not None and f.run["legs"][f.progress["at"]]["view"],
     lambda f: f.run["legs"][f.progress["at"]]["view"],
     lambda f: "At leg %d of %s: %s" % (f.progress["at"] + 1, f.run["name"], f.run["legs"][f.progress["at"]]["to"])),
    ("sell", lambda f: bool(f.sell), "selling",
     lambda f: "The plan has a sell list for this place"),
    # Stage FW6: directly above `contract`, the one case where `contract` guesses.
    ("contracts", _tracker, "contracts",
     lambda f: "%d contracts of different kinds are held, none pinned or worked since the last accept" % len(f.active)),
    ("contract", lambda f: f.contract is not None, _contract_view,
     lambda f: "Active contract: %s (%s)" % (f.contract["title"] or f.contract["internal"] or "untitled",
                                             f.contract["kind"] or "unknown kind")),
    ("ship", lambda f: f.ship_job in ("mining", "salvage", "cargo", "combat"), lambda f: f.ship_job,
     lambda f: "In the %s, a %s ship" % ((f.ship_info or {}).get("name") or f.ship["name"], f.ship_job)),
    # Stage FW6: directly below `ship`, so a ship with a job keeps it.
    ("operator", lambda f: _operator(f) is not None, lambda f: OPERATOR_VIEWS[_operator(f)][0],
     lambda f: "The mode knob says %s, in the %s" % (OPERATOR_VIEWS[_operator(f)][1], _ship_name(f))),
    # PLAN T277 §4.9: directly above `else`, in this order (a sale just made is the newer evidence).
    ("sold_here", lambda f: _sold_here(f) is not None, "selling", _sold_here_why),
    ("refinery_here", lambda f: _refinery_here(f) is not None, "refinery", _refinery_here_why),
    # Stage FW6: last of Now's variants (a sale or a refinery stop here is the newer evidence), with
    # Now's key (`_context`'s last line), so a view picked by hand outlives it.
    ("bought", lambda f: _bought(f) is not None, "cargo", _bought_why),
    # Plan T943 R-N6: directly after `bought`, the trade desk's pinned run while a step of it is open
    # (the desk on), with Now's key (`_context`'s last line), so a view picked by hand outlives it.
    ("trade_pin", lambda f: f.trade_pin is not None, "cargo", lambda f: "A pinned trade run"),
    # Plan T998 M-R2 (stage MG4): directly after `trade_pin`, Trade at a commodity kiosk on foot for 15 minutes of
    # event time (the desk on), with Now's key (`_context`'s last line), so a view picked by hand outlives it.
    ("kiosk", lambda f: _kiosk(f) is not None, "trade",
     lambda f: "Used a commodity kiosk at %s" % _why_time(f, _kiosk(f))),
    ("else", lambda f: True, "now",
     lambda f: "Nothing more specific in the log"),
]


def _context(rule, f):
    """The key a hand pick is kept under: the rule and the one thing it looked at."""
    s = f.state
    if rule == "no_game":
        return "idle:%s" % s.session["id"]
    if rule == "menu":
        return "menu:%s:%s" % (s.session["id"], s.session["spawns"])
    if rule == "downed":
        return "health:%s:%s" % (f.health, s.health["t"])
    if rule == "travel":
        return "travel:%s" % f.jump["offset"]
    if rule == "leg":
        return "leg:%s:%d" % (f.run["id"], f.progress["at"])
    if rule == "sell":
        return "sell:%s" % f.here
    if rule == "contracts":                    # stage FW6: the set of held contracts
        return _tracker_key(f)
    if rule == "contract":
        return "contract:%s" % (f.contract["mission_id"] or f.contract["title"])
    if rule == "ship":
        return "ship:%s" % (f.ship["vehicle_id"] or f.ship["name"])
    if rule == "operator":                     # stage FW6: the ship and the knob's word
        return "ship:%s:%s" % (f.ship["vehicle_id"] or f.ship["name"], _operator(f))
    # The place alone: walking between zones of one place, or opening the storage screen, moves
    # the location's time but is no change of context (stage 3 review). `sold_here` and
    # `refinery_here` come here too, on purpose (PLAN T277 §4.9): they are Now's variants at one
    # place, so a pick made under Now survives a sale logged here, and one made while they show
    # survives their time running out. Stage FW6's `bought` too, for the same reason, and plan T943's
    # `trade_pin` and plan T998's `kiosk`: so `pick()` makes the same key with or without the trade hint, and
    # needs none.
    return "now:%s" % f.here


MAX_CONTEXT = 120


def _short(ctx):
    """A context fits the user block whole (200 characters): a long one keeps its start and a
    hash of the rest, so a pick made on it still matches (stage 3 review)."""
    if len(ctx) <= MAX_CONTEXT:
        return ctx
    return "%s#%s" % (ctx[:80], hashlib.sha1(ctx.encode("utf-8", "replace")).hexdigest()[:16])


def auto(state, plan, game_running, readouts=None, tz=None, rig=None, pin=None, trade=None):
    """(rule, view, why, context, facts): the first row of RULES that fits. `readouts` is the
    stream's model (`readouts.clean`) or None; `tz` the zone a `why` words its times in (None: this
    computer's); `rig` the rig's model (operatormode's) or None; `pin` the pinned mission id or None
    (stage FW6). A view that is not in plan.VIEWS becomes Now, the rule keeping its name (so did
    rule `contracts` before stage TR2 put its view in plan.VIEWS, when a test turned it on)."""
    f = Facts(state, plan, game_running, readouts, tz, rig, pin, trade)
    for rule, test, view, why in RULES:
        if test(f):
            v = view(f) if callable(view) else view
            if v not in VIEWS or v == REFERENCE:
                v = "now"
            return rule, v, why(f), _short(_context(rule, f)), f
    raise AssertionError("the last rule always fits")


def suggested_mode(view, f):
    """The mode the reference cards open on: mining or salvage when that is what the user is at
    (the view the rules chose, else the ship's one job), flight otherwise."""
    if view in ("mining", "salvage"):
        return view
    if f.live and f.ship_job in ("mining", "salvage"):
        return f.ship_job
    return "flight"


def choose(state, plan, pick=None, game_running=True, readouts=None, tz=None, rig=None, pin=None, trade=None):
    """The view to show: {"name", "rule", "why", "context", "auto", "mode", "picked",
    "pick_dropped"}. `pick` is the user's hand pick as `pick()` made it, or None; `readouts`
    the stream's model, the same one `pick()` was given; `tz` the build's zone, for the times in
    `why` (`_why_time`, NP-R50); `rig` and `pin` (stage FW6) the rig's model and the pinned
    mission id, the same ones `pick()` was given; `trade` (plan T943 R-N6) the service's `hints["trade"]`,
    which `pick()` need not be given: rule `trade_pin` keeps Now's key.

    The reference cards are the one pick a change of context does not drop: they stay until
    the user picks Live again (the service then removes the pick). `auto` still says what the
    rules would show, so the page can go back to it."""
    rule, view, why, ctx, f = auto(state, plan, game_running, readouts, tz, rig, pin, trade)
    out = {"name": view, "rule": rule, "why": why, "context": ctx, "auto": view,
           "mode": suggested_mode(view, f), "picked": False, "pick_dropped": False}
    if pick and pick.get("view") == REFERENCE:
        out.update(name=REFERENCE, picked=True, why="The reference cards, picked by hand (the rules would show %s)" % view)
    elif pick:
        if pick.get("context") == ctx and pick.get("view") in VIEWS:
            out.update(name=pick["view"], picked=True, why="Picked by hand (until this changes: %s)" % why)
        else:
            out["pick_dropped"] = True
    return out, f


LIVE = "live"                          # the pick that ends a hand pick: back to the rules


def pick(state, plan, view, game_running=True, at=None, readouts=None, rig=None, pin=None):
    """The record the service saves in the user block when the user picks a view by hand:
    {"view", "context", "at"}. None for "live" (save no pick: the rules choose again) and for a
    name that is not a view (since stage AC3 part V every name in plan.VIEWS has a page).
    `readouts`, `rig` and `pin`: the stream's model, the rig's model and the pinned mission id, as
    `choose()` gets them."""
    if view == LIVE or view not in VIEWS:
        return None
    if view == REFERENCE:
        return {"view": REFERENCE, "context": REFERENCE, "at": at}
    _, _, _, ctx, _ = auto(state, plan, game_running, readouts, rig=rig, pin=pin)
    return {"view": view, "context": ctx, "at": at}
