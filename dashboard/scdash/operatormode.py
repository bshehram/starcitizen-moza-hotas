"""Stage M2: the operator mode from the rig's own presses (design/modes/MODES.md §2, "The operator
rule"). Pure: no ctypes, no clock, no file, no log. `scdash/riginput.py` reads the buttons; the
service hands each rising edge to a `Tracker` and its model to `board.build` (stage M3 draws it).

The game sends no operator mode (MODES.md §1 [game]), so this is an inference with a stated rule,
wrong in known cases (the game can change the mode without the rig: a seat entry, a keyboard key,
a mode the ship lacks): it shows an operator mode only after a press this seat has seen, and drops
it at every seat change (the service's resets). It was marked not yet checked until the user's
flight of 2026-12-03 (`CHECKED`, with what that check covers and what it does not).

The rule, every state and every event (`step`):

| Event | GUN | MSL | SCN | MINE | SALV | unknown |
| --- | --- | --- | --- | --- | --- | --- |
| MTQ knob detent 17 to 21 (`js2_button17..21`) | the detent's mode | the detent's | the detent's | the detent's | the detent's | the detent's |
| AB6 4, *Toggle Missile Operator Mode* (`js1_button4`) | MSL | GUN | unknown | unknown | unknown | unknown |
| AB6 24, the rocker center (`js1_button24`) | - | - | - | the laser turned over (behind `LASER_TRACKING`) | - | - |
| any of these made while another window is in front (`Tracker.outside`, stage H2) | unknown | unknown | unknown | unknown | unknown | unknown |
| anything else | - | - | - | - | - | - |

The knob's detents set a mode (`v_set_*_mode`, root CLAUDE.md §4: 17 guns, 18 missile, 19 scan,
20 mining, 21 salvage); the missile toggle flips guns and missile, and from scan, mining or salvage
it is not known what the game does [verify], so the mode is unknown then. Only rising edges reach
this: the knob's resting detent was never sent to the game (riginput's baseline).

A press made while another window is in front (stage H2, design/modes/HID.md §6, the user's choice
"Show unknown", 2026-12-02): whether the game takes the stick's and the throttle's buttons then is
not known [verify: dashboard/CLAUDE.md, "Only the user can check"], so the mode is unknown, as after
`reset`, until the next press made with the game in front takes the table's path from unknown: a
knob detent sets a mode again, while the missile toggle (or the rocker center in Mining) from unknown
stays unknown. The service decides which presses were made outside the game; this only takes them.
"""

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

OPERATORS = ("GUN", "MSL", "SCN", "MINE", "SALV")
LASERS = ("FRACTURE", "EXTRACT")

MTQ, AB6 = "mtq", "ab6"                       # riginput's device names
KNOB = {17: "GUN", 18: "MSL", 19: "SCN", 20: "MINE", 21: "SALV"}   # MTQ detents 1 to 5
MISSILE_TOGGLE = 4                            # AB6 (the MHG grip's upper thumb button)
LASER_TOGGLE = 24                             # AB6 (the MHG rocker's center), Mining only

EMPTY = {"operator": None, "laser": None}


def step(model, device, button, laser_tracking=None, laser_start=None):
    """The model after one rising edge of `button` on `device` ("mtq" or "ab6"). Pure: a new dict,
    `model` untouched. `laser_tracking` and `laser_start` default to the module's constants, read
    at each call (a test switches them with mock.patch)."""
    tracking = LASER_TRACKING if laser_tracking is None else laser_tracking
    start = LASER_START if laser_start is None else laser_start
    op = model.get("operator") if isinstance(model, dict) else None
    laser = model.get("laser") if isinstance(model, dict) else None
    op = op if op in OPERATORS else None
    laser = laser if laser in LASERS and op == "MINE" else None
    if device == MTQ and button in KNOB:
        new = KNOB[button]
        if new != "MINE":
            return {"operator": new, "laser": None}
        # Mining entered: the laser starts in the reported state. A detent press while already in
        # Mining (the knob nudged off and back) leaves it unknown: whether the game then resets
        # the laser is not known [verify], and a wrong word is worse than none.
        entered = op != "MINE"
        return {"operator": "MINE",
                "laser": start if tracking is True and entered and start in LASERS else None}
    if device == AB6 and button == MISSILE_TOGGLE:
        return {"operator": {"GUN": "MSL", "MSL": "GUN"}.get(op), "laser": None}
    if device == AB6 and button == LASER_TOGGLE and op == "MINE" and tracking is True and laser in LASERS:
        return {"operator": "MINE", "laser": "EXTRACT" if laser == "FRACTURE" else "FRACTURE"}
    return {"operator": op, "laser": laser}


class Tracker:
    """The operator mode for the service: `press()` for each rising edge in order, `reset()` at
    every seat change and when the game goes. `model` is a new dict after every change (never
    changed in place), so the service can hand it on as it is. Nothing of it is stored or logged."""

    def __init__(self):
        self.model = dict(EMPTY)

    def press(self, device, button):
        """One rising edge. True when the model changed."""
        new = step(self.model, device, button)
        if new == self.model:
            return False
        self.model = new
        return True

    def reset(self):
        """Unknown again (a seat entry, a seat or ship change, the game gone). True when it changed."""
        if self.model == EMPTY:
            return False
        self.model = dict(EMPTY)
        return True

    def outside(self):
        """A press made while another window was in front (stage H2): unknown again, exactly as
        `reset` (HID.md §6, rule 2), whatever the button. True when it changed."""
        return self.reset()
