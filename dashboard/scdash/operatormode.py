"""Stage M2: the operator mode from the rig's own presses.
Pure: no ctypes, no clock, no file, no log. `scdash/riginput.py` reads the buttons; the
service hands each rising edge to a `Tracker` and its model to `board.build` (stage M3 draws it).

The game sends no operator mode [game], so this is an inference with a stated rule,
wrong in known cases (the game can change the mode without the rig: a seat entry, a keyboard key,
a mode the ship lacks): it shows an operator mode only after a press this seat has seen, and drops
it at every seat change (the service's resets). It was marked not yet checked until the user's
flight of 2026-12-03 (`CHECKED`, with what that check covers and what it does not).

Task T218 (the design: T216's DIAGNOSIS §4.2) made the rule master-aware and seat-aware. Each seat
has a list of operator modes per master mode and a default for each [game: the seat's
OperatorModeAvailabilityParams record: reference/ships.json keeps each record once, in
`operator_records`, and names a class's pilot seat record in its `operator_modes`]; a master switch changes the operator mode; a request for a mode the list lacks
does nothing. Where the game's files do not settle what the game does, the rule does not guess: the
operator becomes "?" (`UNKNOWN`, the cell's "?"), the user's rule of 2026-12-03 (memory
`no-checklists-self-checking`). Each open point is a constant below, None until the session recorder
and the user's captures settle it; the rule works out the answer under every value an open constant
can take, and gives a word only when they all agree.

The model: `operator` (None: nothing seen since the last reset; a word; or "?"), `laser`, `master`
(the last master word the service handed, "SCM" or "NAV", None since the last reset), `before_msl`
(the operator a press into Missile left) and `before_nav` (the operator a switch from SCM to NAV
left). The events:

- **A knob detent X** (MTQ `js2_button17..21`, `v_set_*_mode`: 17 guns, 18 missile, 19 scan, 20
  mining, 21 salvage): X when the seat allows X in the master mode; no change when it does not
  [game: the list; the program's "Unable to transition to %s operator mode"]. When the seat's record
  is not known (a class the table lacks or has no lists for, a seat not the pilot's), the service
  hands every distinct record of the table and the rule follows each (review T235 item 3, the lead's
  decision under the user's rule): a word only when every record gives it. With no record at all (no
  table, or a test's None) the fallback: X, as before T218, but in NAV a detent 17 or 18 is "?".
- **The toggle** (AB6 4, *Toggle Missile Operator Mode*): no change when the seat does not allow
  Missile in the master mode. From GUN, MSL. From MSL, back to the master's default or to
  `before_msl` (TOGGLE_BACK): a word only when the two agree, as GUN, MSL, GUN does in SCM. From SCN,
  MINE, SALV or QTM, "?" (TOGGLE_ENTERS). From None or "?", no word.
- **A master switch** (`Tracker.master`, handed by the service from the stream's master word): the
  first word after a reset is no switch, and the presses made before it are read in that master
  (taken to hold since them): a record's worlds of the other master are dropped, and the fallback's
  GUN or MSL becomes not known when the word is NAV (review T235 finding 1). A word equal to the
  model's changes nothing (a master going to None and back is no switch: the service hands only
  words). Otherwise the operator is kept
  if the new master's list has it and KEEP_ON_SWITCH, else the new master's default, or for a switch
  back to SCM the operator `before_nav` held (SCM_RETURN).
- **The rocker center** (AB6 24) in Mining: the laser turned over, behind `LASER_TRACKING`.
- **A press made while another window is in front** (`Tracker.outside`, stage H2): the operator
  unknown (None), as after a reset; the master word is kept (it comes from the stream).

Which of the record's two arrays the game uses is open (LIST): where `masterModes` and
`operatorModeByMasterMode` disagree (in NAV every fleet seat's second array adds GUN and MSL), a
request is "?". While the master is not known since the last reset, the SCM and NAV lists are both
tried. Only rising edges reach this: the knob's resting detent was never sent to the game (riginput's
baseline).

A press made while another window is in front (stage H2, the user's choice
"Show unknown", 2026-12-02): whether the game takes the stick's and the throttle's buttons then is
not known [verify: dashboard/CLAUDE.md, "Only the user can check"], so the mode is unknown, as after
`reset`, until the next press made with the game in front takes the rule's path from unknown: a
knob detent the seat allows sets a mode again, while the missile toggle (or the rocker center in
Mining) from unknown stays unknown. The service decides which presses were made outside the game;
this only takes them.

Stage B2 (plan T1009 5.5 and R-B4; the user's answer to plan Q4, Dec 18: "the game's word first"): 5.0's
stream sends the seat's operator mode (`actor.state.operator_mode`, "only set when seated" [CIG src]).
When it gives a word of STREAM_WORDS, that word is the cell's at once (`Tracker.stream`, `Tracker.source`
"stream"): no blending, no hold. With none (4.10, the own reader, UNSPECIFIED, a word the table lacks)
the rule above decides, as before; it runs underneath all along, so it is right the moment the word goes.
"""

# The stream's operator modes in the dashboard's words (stage B2, plan T1009 5.5; the readouts model's
# `ship.operator.word`): the knob's and NAV's words above, and three the rule never gives, which
# `views.OPERATOR_WORDS` has no cell word for yet (TUR, as reference/ships.json names Turret; REFUEL;
# INACTIVE). Two are open until B0's recording (plan 5.6 item 3) [verify]: which word Guns mode sends
# (FLIGHT, COMBAT or either: both read GUN here) and what the Golem OX's tractor view sends.
STREAM_WORDS = {"FLIGHT": "GUN", "COMBAT": "GUN", "MISSILE": "MSL", "SCANNING": "SCN", "MINING": "MINE",
                "SALVAGE": "SALV", "QUANTUM_NAVIGATION": "QTM", "TURRET": "TUR", "REFUEL": "REFUEL",
                "INACTIVE": "INACTIVE"}


def stream_word(value):
    """The dashboard's word for the stream's operator mode `value`, or None: not a string, UNSPECIFIED
    (None after the readings table) or a word STREAM_WORDS lacks. Pure."""
    return STREAM_WORDS.get(value) if isinstance(value, str) else None


# True once the user has checked the rule in a ship (as telemetry_readings.VERIFIED is for the
# stream; `readouts.verified` reads it for the band's key ring while the MODE cell draws an operator
# part). It means that the rule was checked in a ship, not that every value it gives is right: the
# rule is wrong in known cases (the docstring).
# Checked: the user's flight of 2026-12-03, 7:41 to 8:11 AM, in the Golem on Daymar, with the rig's
# reader on for the first time. Their words, relayed by the lead: "when i switched modes the
# dashboard updated", and asked which switches, the mode knob and the NAV key (the NAV key is the
# master part's: readouts.MASTER_RULE_CHECKED). Which of the knob's five detents were turned was not
# said. Not settled: the missile toggle (AB6 4, the MHG upper thumb button), whose GUN / MSL flip
# this flag covers too, since it gates the whole operator part (TOGGLE_REPORTED below).
CHECKED = True

# Whether the user has reported the missile toggle's GUN / MSL flip right in a ship. False: it is
# not. Later that morning (about 11:22 AM) the user added that during many combinations of knob and
# stick-toggle presses, at some point the MODE cell did not reflect the game ("i did alot of combos
# of button presses and i just noticed that at some point the SC dashboard did not reflect
# correctly"); the case is not pinned down (their closest guess: the toggle with the knob on Scan
# or Mining), under investigation in task T216. Today MAIN (`power_powerplants`, unchecked) keeps
# the band's key ring up in every ship, so CHECKED covering the toggle changes nothing on the page;
# the day MAIN goes into telemetry_readings.VERIFIED the ring would go for a MSL the toggle set
# too. test_readouts.CheckedInFlightTest fails then until this is True after a report that the
# toggle works, or the toggle's presses get a check of their own (review T212, finding 2).
TOGGLE_REPORTED = False

# Q7 (the user, by about 12:35 PM on 2026-12-02): "MINING until checked". While False (the shipped
# value) the model's `laser` stays None in Mining and the page shows MINING. The fracture and
# extract toggle below is built and tested behind it; it is switched on only after the user has
# reported the game's start state from a Golem session, which then goes in LASER_START.
LASER_TRACKING = False

# The mining laser's state when Mining is entered, as the user reports it: "FRACTURE" or
# "EXTRACT". Unset (None) until then; with it unset the laser stays None even with tracking on.
LASER_START = None

OPERATORS = ("GUN", "MSL", "SCN", "MINE", "SALV")   # what the knob sets
# Every word the rule can give: the knob's, and NAV's default (QTM, the HUD's own word: the user's
# choice of 2026-12-03, "NAV/QTM"). A seat's default outside these (FLT, TUR) is treated as not known.
WORDS = OPERATORS + ("QTM",)
UNKNOWN = "?"                 # an event whose result the game's files do not settle: the cell's "?"
LASERS = ("FRACTURE", "EXTRACT")
MASTERS = ("SCM", "NAV")

MTQ, AB6 = "mtq", "ab6"                       # riginput's device names
KNOB = {17: "GUN", 18: "MSL", 19: "SCN", 20: "MINE", 21: "SALV"}   # MTQ detents 1 to 5
MISSILE_TOGGLE = 4                            # AB6 (the MHG grip's upper thumb button)
LASER_TOGGLE = 24                             # AB6 (the MHG rocker's center), Mining only

# The open points, each None until it is settled (T216's in-game test was retired by the user's rule
# against checklists, 2026-12-03; the session recorder, R1 to R4, and the user's captures settle them).
# None means every value below is tried and "?" is shown where they disagree. Set one only on evidence,
# and say where it is.
#
# LIST [verify, T216 step 8]: which of the seat record's two arrays the game uses, "masterModes" (it
# agrees with CIG's Master Modes guide: NAV's modes QTM, FLT and SCN [ref: CIG comm-link 20053, read by
# T216]) or "operatorModeByMasterMode" (whose NAV list also has GUN and MSL). Settled by a knob detent 17
# or 18, or a toggle, in NAV with the HUD captured.
LIST = None
LISTS = ("masterModes", "operatorModeByMasterMode")
# KEEP_ON_SWITCH: on a master switch, does an operator the new master allows stay (True), or does the
# game go to the new master's default (False)? Settled False on 2026-12-09 (task T507, the lead's ruling
# on the user's ask of about 8:27 AM that day, "please get rid of that question mark"): the user's Game
# Bar capture of 2026-12-09, 8:26:13 AM, shows the Golem OX's HUD at "NAV QT" with a quantum target set
# while the band read "NAV/?" [seen]; the user's word of 2026-12-08, about 6:02 PM, "regular NAV QT mode"
# in the Liberator after a seat entry and the NAV key [told]; and the game shows its "QT ENGAGE" hint only
# in the QuantumNavigation operator mode [game: ControlHintsConfig_PU_Vehicle, display conditions only].
# Neither the capture nor the word comes from a switch made from Scan or Mining with no quantum target
# or jump between, so that the game never keeps a mode NAV allows is not seen [verify].
# With it False a switch into NAV reads NAV's default, QTM (the band's "NAV/QTM"), in every seat of the
# fleet (the CombatSeat, SalvageSeat_Missiles and DRAK_Golem_MiningSeat records), from a seat entry with
# no press seen or from any SCM mode, under either LIST: both arrays give NAV the default QTM in each.
# A seat whose record is not known still reads "NAV/?": the table's CombatSeat_Missiles_Only record
# gives NAV the default MSL in its second array, and GravLev GUN. LIST still decides a knob detent 17 or
# 18 and the toggle in NAV; SCM_RETURN still decides a switch back to SCM. Before (task T448): most
# switches into NAV in the recordings came straight after a seat entry, with no operator press seen, and
# read "NAV/?" (None in the worlds that kept the mode, QTM in the others).
KEEP_ON_SWITCH = False
# TOGGLE_BACK [verify, T216 steps 3 and 5]: the toggle from Missile goes to the master's default
# ("default"; a community line read only as a search summary says so [ref, weak]) or to the mode before
# Missile ("before"). The program's switchToCachedOperatorModeOnExit sits among turret fields [game: its
# place in StarCitizen.exe's strings, read by T218], so it does not settle a pilot seat. Settled by the
# toggle twice from Scan through the knob's Missile.
TOGGLE_BACK = None
# SCM_RETURN [verify, T216 step 10]: on a switch back to SCM when the operator is not kept, the game
# goes to SCM's default ("default") or to the mode SCM had before NAV ("cached"). Settled by Missile,
# NAV, SCM.
SCM_RETURN = None
# TOGGLE_ENTERS [verify, T216 steps 2 and 4]: True once the toggle is seen to enter Missile from Scan,
# Mining or Salvage (the HUD then MISL); until then such a toggle gives "?". From GUN it is MSL in every
# reading of the action's name, so that case is not open.
TOGGLE_ENTERS = None

EMPTY = {"operator": None, "laser": None, "master": None, "worlds": None}

# One world: the rule under one value of each open point, followed event by event. A tuple (master,
# list, keep, back, ret, operator, before_msl, before_nav, seat): `operator` a word or None (not known in
# that world), `before_msl` the operator a press into Missile left, `before_nav` the one a switch from SCM
# to NAV left, `seat` the seat record the world follows (None: a world made without one, the fallback
# rule). The model's operator is the worlds' common word, None when every world knows nothing, and "?"
# when they disagree: so a word is shown only when every reading of the open points, and every seat record
# the seat may have, gives it.
M, LIST_, KEEP, BACK, RET, OP, BM, BN, SEAT = range(9)


def _values(setting, choices):
    return (setting,) if setting in choices else choices


def _seat(seat):
    """`seat` if it has the shape of a seat record (RefData.operator_modes: the record's `SCM`, `NAV`
    and `by_master` lists), else None."""
    if not isinstance(seat, dict):
        return None
    for part in (seat, seat.get("by_master")):
        if not isinstance(part, dict):
            return None
        for m in MASTERS:
            ml = part.get(m)
            if not isinstance(ml, dict) or not isinstance(ml.get("modes"), list):
                return None
    return seat


def _seats(seat):
    """The seat records the rule follows: one (the pilot's seat of a class the table has lists for), each
    of a sequence (the seat's record not known: RefData.operator_records, every distinct record of the
    table, one world per record, review T235 item 3), or none (the fallback rule: no table at all, or a
    test's None). A malformed record is left out."""
    if isinstance(seat, (list, tuple)):
        return tuple(s for s in (_seat(x) for x in seat) if s is not None)
    s = _seat(seat)
    return (s,) if s is not None else ()


def _lists(seat, master, which):
    """(the modes allowed, the default or None) for one master under one of the record's arrays."""
    ml = (seat if which == LISTS[0] else seat["by_master"])[master]
    d = ml.get("default")
    return [x for x in ml["modes"] if isinstance(x, str)], (d if d in WORDS else None)


def _options(opts):
    o = {"list": LIST, "keep": KEEP_ON_SWITCH, "back": TOGGLE_BACK, "ret": SCM_RETURN, "enters": TOGGLE_ENTERS}
    o.update(opts or {})
    return o


def _worlds(m, seats, o):
    """The model's worlds, made from its operator, before_msl and before_nav when it has none yet (after
    a reset, or a model a test wrote): one per seat record in `seats` and per value of each open point,
    and while the master is not known since the last reset one per master too with a seat record
    (without one: the master None, the rule before T218 until the first master word)."""
    ws = m.get("worlds")
    if isinstance(ws, tuple) and ws:
        return ws
    op = m["operator"] if m["operator"] in WORDS else None
    bm = m.get("before_msl") if m.get("before_msl") in WORDS else None
    bn = m.get("before_nav") if m.get("before_nav") in WORDS else None
    masters = (m["master"],) if m["master"] in MASTERS else (MASTERS if seats else (None,))
    return tuple((mm, which, keep, back, ret, op, bm, bn, s)
                 for s in (seats or (None,))
                 for mm in masters
                 for which in _values(o["list"], LISTS)
                 for keep in _values(o["keep"], (True, False))
                 for back in _values(o["back"], ("default", "before"))
                 for ret in _values(o["ret"], ("default", "cached")))


def _knob(w, x):
    seat = w[SEAT]
    op, bm = w[OP], w[BM]
    if seat is None:
        if w[M] == "NAV" and x in ("GUN", "MSL"):
            return w[:OP] + (None, bm, w[BN], seat)  # no list: in NAV guns and missile are not known
    elif x not in _lists(seat, w[M], w[LIST_])[0]:
        return w                                       # the game refuses it: no change
    if x == "MSL" and op != "MSL":
        bm = op
    return w[:OP] + (x, bm, w[BN], seat)


def _toggle(w, enters):
    seat = w[SEAT]
    op, bm = w[OP], w[BM]
    if seat is not None:
        modes, default = _lists(seat, w[M], w[LIST_])
        if "MSL" not in modes:
            return w                                   # no Missile in this master: no change
    elif w[M] == "NAV":
        return w[:OP] + (None, bm, w[BN], seat)        # no list: the toggle in NAV is not known
    else:
        modes, default = None, "GUN"                   # no list: every pilot seat record's SCM default [game]
    if op == "MSL":
        if w[BACK] == "default":
            new = default
        else:
            new = bm if bm in WORDS and (modes is None or bm in modes) else None
        return w[:OP] + (new, bm, w[BN], seat)
    if op == "GUN" or (op in WORDS and enters is True):
        return w[:OP] + ("MSL", op, w[BN], seat)
    return w[:OP] + (None, bm, w[BN], seat)


def _first(w, word):
    """A world at the first master word after a reset, the operator worked out before it (review T235
    finding 1). The word is taken to hold since the presses (the same assumption as taking it as no
    switch): a world made with a seat record already followed each master, and it is kept only when its
    master is the word (the caller drops the others); a world made without one followed the rule with
    no master, as in SCM, and in NAV its GUN and MSL become not known, as the fallback's NAV rule makes
    a detent 17 or 18 or the toggle there."""
    if w[SEAT] is not None:
        return w
    op = None if word == "NAV" and w[OP] in ("GUN", "MSL") else w[OP]
    return (word,) + w[1:OP] + (op, w[BM], w[BN], None)


def _switch(w, new):
    seat = w[SEAT]
    op, bn = w[OP], w[BN]
    if w[M] == "SCM" and new == "NAV":
        bn = op
    if seat is None:
        # no list (T216 §4.2, "No seat"): GUN and MSL are not known after a switch; SCN, MINE and SALV
        # are kept only in the worlds where the game keeps a mode (there is no default to go to)
        out = op if w[KEEP] and op in ("SCN", "MINE", "SALV") else None
    else:
        modes, default = _lists(seat, new, w[LIST_])
        if w[KEEP] and (op in modes or op is None):
            out = op                                   # kept (or still not known)
        elif new == "SCM" and w[RET] == "cached":
            out = w[BN] if w[BN] in modes else None    # the mode SCM had before NAV
        else:
            out = default
    return (new,) + w[1:OP] + (out, w[BM], bn, seat)


def _shown(worlds):
    ops = {w[OP] for w in worlds}
    return ops.pop() if len(ops) == 1 else UNKNOWN


def _clean(model):
    m = dict(EMPTY)
    if isinstance(model, dict):
        m.update({k: model.get(k) for k in EMPTY})
        for k in ("before_msl", "before_nav"):         # a model a test wrote may seed its worlds
            if model.get(k) in WORDS:
                m[k] = model[k]
    m["operator"] = m["operator"] if m["operator"] in WORDS + (UNKNOWN,) else None
    m["master"] = m["master"] if m["master"] in MASTERS else None
    m["laser"] = m["laser"] if m["laser"] in LASERS and m["operator"] == "MINE" else None
    if not isinstance(m["worlds"], tuple):
        m["worlds"] = None
    return m


def _out(m, worlds):
    """The model with these worlds. Once a word was shown, a result no world knows is "?" too: None is
    kept for "nothing seen since the last reset"."""
    shown = _shown(worlds)
    out = {k: m[k] for k in EMPTY}
    out.update(worlds=worlds, operator=UNKNOWN if shown is None and m["operator"] is not None else shown)
    return out


def step(model, device, button, seat=None, laser_tracking=None, laser_start=None, opts=None):
    """The model after one rising edge of `button` on `device` ("mtq" or "ab6"). Pure: a new dict,
    `model` untouched. `seat` is the pilot's seat record of the class (RefData.operator_modes), or a
    sequence of records when the seat's is not known (RefData.operator_records: a word only when every
    record gives it), or None (the fallback rule); it is used for worlds made now, after a reset, and
    each world keeps its record. `laser_tracking` and `laser_start` default to the module's constants,
    read at each call (a test switches them with mock.patch); `opts` overrides the open points for
    worlds made now (a test's "list", "keep", "back", "ret", "enters")."""
    tracking = LASER_TRACKING if laser_tracking is None else laser_tracking
    start = LASER_START if laser_start is None else laser_start
    m = _clean(model)
    seats = _seats(seat)
    o = _options(opts)
    op = m["operator"]
    if device == MTQ and button in KNOB:
        x = KNOB[button]
        worlds = tuple(_knob(w, x) for w in _worlds(m, seats, o))
    elif device == AB6 and button == MISSILE_TOGGLE:
        worlds = tuple(_toggle(w, o["enters"]) for w in _worlds(m, seats, o))
    elif device == AB6 and button == LASER_TOGGLE and op == "MINE" and tracking is True and m["laser"] in LASERS:
        return dict(_out(m, _worlds(m, seats, o)), laser="EXTRACT" if m["laser"] == "FRACTURE" else "FRACTURE")
    else:
        return {k: m[k] for k in EMPTY}
    out = _out(m, worlds)
    if out["operator"] != "MINE":
        out["laser"] = None
    elif device == MTQ and KNOB[button] == "MINE":
        # Mining entered: the laser starts in the reported state. A detent press while already in
        # Mining (the knob nudged off and back) leaves it unknown: whether the game then resets the
        # laser is not known [verify], and a wrong word is worse than none.
        entered = op != "MINE"
        out["laser"] = start if tracking is True and entered and start in LASERS else None
    return out


def master(model, word, seat=None, opts=None):
    """The model after the service hands the stream's master word ("SCM" or "NAV"; anything else
    changes nothing). Pure. The first word after a reset is no switch: it sets `master`, and the presses
    made before it are read in that master (`_first`: the worlds of the other master are dropped, and a
    world without a seat record takes the fallback's NAV rule). A different word is a switch, worked
    out in every world."""
    m = _clean(model)
    if word not in MASTERS or word == m["master"]:
        return {k: m[k] for k in EMPTY}
    if m["master"] is None:
        ws = m["worlds"]
        if not ws:                                     # no press since the reset: only the master
            return dict(m, master=word)
        out = dict(_out(m, tuple(_first(w, word) for w in ws if w[SEAT] is None or w[M] == word)), master=word)
        if out["operator"] != "MINE":
            out["laser"] = None
        return out
    worlds = tuple(_switch(w, word) for w in _worlds(m, _seats(seat), _options(opts)))
    # the laser after a switch is not known [verify], so it is dropped
    return dict(_out(m, worlds), master=word, laser=None)


class Tracker:
    """The operator mode for the service: `master()` with the stream's master word, then `press()` for
    each rising edge in order, `reset()` at every seat change and when the game goes. `seat` is what
    `step` takes: the class's pilot seat record while the seat is the pilot's and the table has it,
    else every distinct record of the table (the service sets it each turn), None with no table.
    `state` is the rule's whole model; `model` its board part, `{"operator", "laser"}`, a new dict
    after every change of it (never changed in place), so the service can hand it on as it is. Nothing
    of it is stored or logged."""

    def __init__(self):
        self.state = dict(EMPTY)                # the rule's whole model (`step`, `master`)
        self.model = {"operator": None, "laser": None}   # what the board gets: the operator and the laser
        self.seat = None
        self.word = None                        # stage B2: the stream's word this turn (`stream`), or None
        self.source = None                      # "stream" while that word is shown, "rule" while the rule's
                                                # word is, None with neither

    def _take(self, new):
        """Keep the rule's new model; True when the board's part (`model`) changed, which is then a
        new dict (a master word or a before_* alone moves nothing the page draws). Stage B2: while the
        stream gives a word (`stream`), the board's operator is that word and the rule's laser is kept
        only when the rule is in the same mode; the rule's model is kept underneath as it is."""
        self.state = new
        if self.word is not None:
            shown = {"operator": self.word, "laser": new["laser"] if new["operator"] == self.word else None}
            self.source = "stream"
        else:
            shown = {"operator": new["operator"], "laser": new["laser"]}
            self.source = "rule" if new["operator"] is not None else None
        if shown == self.model:
            return False
        self.model = shown
        return True

    def stream(self, value):
        """Stage B2: the stream's operator mode this turn, either the readouts model's word (a value of
        STREAM_WORDS) or the stream's own name (FLIGHT, MINING, ...); anything else (None included) hands
        the cell back to the rule. Call it each turn after `master` and before the presses. True when the
        model changed."""
        if isinstance(value, str) and value in STREAM_WORDS:
            value = STREAM_WORDS[value]
        self.word = value if isinstance(value, str) and value in STREAM_WORDS.values() else None
        return self._take(self.state)

    def press(self, device, button):
        """One rising edge. True when the model changed."""
        return self._take(step(self.state, device, button, self.seat))

    def master(self, word):
        """The stream's master word this turn ("SCM", "NAV", or None, which changes nothing). True
        when the model changed."""
        return self._take(master(self.state, word, self.seat))

    def reset(self):
        """Unknown again, the master too (a seat entry, a seat or ship change, the game gone), and the
        stream's word dropped until the next `stream` call. True when it changed."""
        self.word = None
        return self._take(dict(EMPTY))

    def outside(self):
        """A press made while another window was in front (stage H2): the operator unknown, as after
        `reset`, whatever the button; the master word stays (the stream's, not the
        press's). True when it changed."""
        return self._take(dict(EMPTY, master=self.state.get("master")))
