"""The game's telemetry stream, cleaned into the few readings the page shows
(stage 6).

This project's own. It is the one module outside `telemetry*.py` that imports a telemetry
module, so that the service, which has its own reasons to call `getattr`, can import this one
instead (`tests/test_telemetry_static.py` decides what a file that imports telemetry may do).

    ro = Readouts(live_dir=...)   # one telemetry_sdk.SdkReader (CIG's bridge); starts and connects nothing
    ro.game_side()                # 5.0: the game's switches, and whether the bridge may run
    ro.start()                    # the reader's thread, idle until the gate opens
    ro.allow(on, port)            # every turn: the gate (the game runs and its log announced the stream)
    ro.nudge()                    # the log says the character spawned: try now
    model = ro.sample()           # once a second: the model below, or None
    board.build(..., readouts=model)
    ro.status()                   # counters for `status`: never a reading
    ro.stop(); ro.join(timeout)

**The model is a whitelist.** `clean()` reads the reader's readings by name, checks each for
type and range, and builds a small fixed dict of numbers, booleans and words from fixed sets.
No text the game sent reaches it but the ten cut texts under `texts` (stage B's seven,
plan T1009 R-B3, and stage EM's three, plan T1049: below): the ship's class is kept only when it has the shape of a class
name, as a key for the reference table (and, in `Readouts`, for the VTOL row's memory, MAX_VTOL_CLASSES
below), and is never shown as it is. Of the `other` tree, where a
later build's new fields land (a 5.0 build may add some that name players), only `_stage_b` and
`_stage_e` read: the place's names, the frame's game clock, the tracked contract's revision, the
weapons list (a class and three flags of each, never its name, which holds an entity id) and whether
there is a force feedback part, each by its path.

**The readings never enter the state.** The model goes to `board.build` beside the state; it is
never in `State`, `to_dict()`, `state.json` or a session summary, so it cannot move the
session's last-event time or event count (dashboard/CLAUDE.md, "Interfaces from stage 1").

How things are known: what the two recordings of 2026-11-27 show is marked [seen 2026-11-27,
recordings] (the Golem, the pilot's seat, one quantum jump). Leaving a seat is in
neither, so the model is built for both a vehicle part that stops and one that lingers.
"""
import hashlib
import math
import re
import time
from collections import namedtuple

from . import operatormode
from . import telemetry_auth
from . import telemetry_readings
from . import telemetry_sdk
from .words import clean_text

# The first second of a vehicle part is not read: its first message is partial (countermeasures
# read 0 and 0, and were right 63 ms later; crew_role was missing once 0.3 s in) [seen
# 2026-11-27, recordings].
SETTLE_S = 1.0
# A stream that is connected but silent: its last model stays this long, marked stale, then goes.
HOLD_S = 10.0
# The VTOL row (under Gear in the band since M3's rework; a cell of its own before), on a vehicle
# whose VTOL the stream has shown moving. The one switch for it, kept for the user to settle: the
# Architect read the row as theirs to choose (False hides it).
SHOW_VTOL = True
# "Moving" is a change of the VTOL word within one stay (the vehicle's part, from its first message to
# the seat left, the stream lost or another vehicle's key): two VTOL words read past the stay's settle
# second (SETTLE_S, whose first message can be partial) that differ, whatever lies between them (a
# reading UNSPECIFIED is no word and changes nothing). The stay's first word alone moves nothing, so
# a reading that never changes in a stay draws no row, whatever word it is: since 2026-12-08
# (DECISIONS.md TM-19, the user's choice; T461 found the cause). Before, any word other than DEPLOYED
# counted, and the Liberator, whose reading never moves (DEPLOYED after a retrieval and in flight,
# RETRACTED after a bed respawn, the VTOL switch moving neither) [seen 2026-12-07, four recordings,
# T461; and run-2026-12-05T13-24-39, the switch pressed at 5:49:40 to 5:49:42 AM while it read
# RETRACTED, no change], was taken for a VTOL ship by a stay that began RETRACTED. A power-on DEPLOYED
# to RETRACTING is a change, so the Golem keeps its row [seen 2026-11-27 and 2026-12-07, recordings].
# The cost, accepted by the user: a VTOL ship sat in with its VTOL already in, of a class not yet seen
# changing in this run, draws no row until its VTOL moves.
# Since 2026-12-04 (DECISIONS.md TM-17, the user's choice) `Readouts` remembers, by the vehicle's class
# (`_class`, what the band names the ship by; never an entity's or a player's id), every class whose
# VTOL it has seen moving, for the life of the object (the service's run; nothing is written), so the
# row survives a seat change, a message without the vehicle's name and a lost stream: before, it went
# with the vehicle's key and came back only when the VTOL moved again (T265). Only such a change
# remembers a class (TM-19): the stay's class, also when it is named only on a later message of the
# stay, and each change of the stay makes it the newest again. At most MAX_VTOL_CLASSES are kept, the
# one whose VTOL moved longest ago out first. A vehicle without a class keeps the old rule: the row
# once its VTOL has moved since the vehicle's part appeared.
MAX_VTOL_CLASSES = 64

MAX_BALANCE = 10 ** 15
MAX_SPEED = 299792458                 # m/s: anything faster is not a speed
MAX_COUNT = 9999                      # countermeasures
CLASS_RE = re.compile(r"[A-Za-z0-9_]{1,64}", re.ASCII)
MAX_CLASS = 64

SEATS = ("pilot", "seat", "foot")
SHIP_SEATS = ("pilot", "seat")
LOCOMOTION = ("ON_FOOT", "EVA", "SEATED")
# The stream's `vehicle_type` words but UNSPECIFIED (which the readings table makes None) [game: the
# 4.10.201 schema, recorder.TEL_ENUMS]. The model's `ship.type` (T787, plan T781 §4.6, stage K3): stage
# K4 tells a ground vehicle by it. Only SPACESHIP was ever read on this PC [seen 2026-12-14: 456 changes
# in 65 recordings]; GROUND, GRAVLEV and BOAT are from the schema alone [verify at the first drive].
VEHICLE_TYPES = ("SPACESHIP", "GROUND", "GRAVLEV", "BOAT")
GEAR = {"RETRACTED": "up", "DEPLOYED": "down", "RETRACTING": "moving", "DEPLOYING": "moving"}
VTOL = {"RETRACTED": "in", "DEPLOYED": "out", "RETRACTING": "moving", "DEPLOYING": "moving"}
# The power lamps: the master power rocker and the AB6 right wing's three toggles (root CLAUDE.md
# §4), which have no light of their own. The shield lamp needs both the generators and the
# emitters (they read off together in NAV mode [seen 2026-11-27, recordings]).
POWER = (("main", ("power_powerplants",)), ("weapons", ("power_weapons",)),
         ("thrusters", ("power_engines",)),
         ("shields", ("power_shield_generators", "power_shield_emitters")))
# The master mode (stage M1). This build's
# stream has no field for it [game: the layout of 4.10.201], so it is read from the quantum drive's
# warning light and the power flags: `warn_qdrv` lit with both shield power flags off and the
# engines or the power plant on is NAV; `warn_qdrv` OFF with the shield generators, the shield
# emitters or the engines powered is SCM; anything else is not known. Seen once: the Golem,
# recording 1 of 2026-11-27 (on its own clock: SCM from 207.75 s, when the shields powered up; the
# light on at 231.03 s and the shield power off 0.17 s later, so neither word for that moment; NAV
# to 433.35 s, the engines and the power plant on throughout, then SCM) [seen 2026-11-27,
# recordings; ref: CSR NOTES.md, "NAV mode shows as shld OFF with qdrv NOMINAL"]. In the Golem on
# 2026-12-03 the user switched the master mode with the NAV key and "the dashboard updated" (their
# word; that the word followed the key is the lead's reading: MASTER_RULE_CHECKED below); [verify]
# in other ships, in a quantum jump and in a ground vehicle. A powered ship that is not flight
# ready (the power plant alone, every light OFF) is not known, never SCM; a lit light with nothing
# powered (a fault light, or a snapshot without the power message) is not known, never NAV; a
# quantum-drive warning in SCM with the shields up is not known either. Accepted, as no recording
# has them (review T169, finding 6): a quantum-drive fault in SCM with the shields off reads NAV,
# and NAV with the quantum drive's light dark and the engines on reads SCM. A ground vehicle has no
# master mode: the view drops the word for a class the ships table calls one (`views._mode`); this
# module has no table.
QDRV_LIT = ("NOMINAL", "MINOR_FLASHING", "MINOR_ON", "MAJOR_FLASHING", "MAJOR_ON")
# 5.0's own field (`vehicle.state.master_mode.mode`, NAVIGATION, SCM or STEALTH [CIG src: types.proto])
# wins whenever it gives one of these three (plan T1009 5.5 and R-B4, stage B2; the user's answer to plan Q4,
# Dec 18: "the game's word first"): NAVIGATION is "NAV", SCM "SCM", STEALTH "STEALTH", a word the rule never
# gives. Any other value (UNSPECIFIED, which the table reads as None; the message sent without its mode; a
# word this table lacks) is absent, and the rule below decides, as it does on 4.10, whose layout lacks the
# field, and for a snapshot with no `master_mode` message (the table drops a reading whose parent message is
# missing). Until B2 (T1029, 2026-12-18) a snapshot carrying the reading let it decide alone, so such a
# value was not known (None), never the rule's guess. `master_mode_spooled` False, with the field's word, is the model's
# `master_spooling` (with `sdk` only).
MASTER_MODES = {"NAVIGATION": "NAV", "SCM": "SCM", "STEALTH": "STEALTH"}
# "In a quantum jump" (the ship part's `jump`, which hides the speed behind the band's dash: the stream
# freezes the speed at its value when the drive engaged). This build's stream has no field for it [game:
# the layout of 4.10.201], so it is read from six readings: `speed_limiter` (.active) on and `esp`
# (.active) off, with the quantum drive's warning light lit (QDRV_LIT), the engines powered and neither
# shield power flag on, which is the master rule's NAV with the engines on (`_master` above, but read here
# from the readings alone, so 5.0's own master field does not decide it).
# - Until T292 (2026-12-05) the rule was the first two alone, read off one jump in one ship [seen
#   2026-11-27, recordings]. The five recordings of Dec 4 and 5 (Golem, Golem OX, Liberator) hold 36
#   spells of that pair [seen, T292]: in every one `speed_limiter` was on (it is on almost always), so
#   the pair is in effect ESP off. 23 were no jump: seated in a ship powered off or powering up or down
#   (one of 239 s, the engines off; the quantum light lit with the engines off for 2 s of a Liberator's
#   power-up) and landing in SCM with the gear down (the engines on, the shields on, the light OFF). The
#   other 13 were jumps, each wholly inside this rule: 12 began within 3 s of a press of the quantum key,
#   and one when the pilot sat back down in the middle of a jump that the log then saw arrive. So the
#   rule is seen to hold in these recordings only (2026-11-27, 2026-12-04 and 2026-12-05), in three ships.
# - Short hops to a marker with no route count as jumps, though the log has no arrival line for them:
#   in two the speed froze for 17 s and 22 s after changing every second before, the ship came out at 37
#   and 3 m/s, and the log streamed in new location content in those seconds [seen, Dec 4 7:28 and 7:54
#   PM]; that they were jumps is inferred from that. A hold of the quantum key that engaged nothing
#   started no spell [seen, Dec 4].
# - Not known (`_jump` gives None, and the speed shows the dash) when the first two hold and one of the
#   other four (the light, the engines, the two shield flags) is not sent: no recording has that.
# - The rule also holds while the drive spools, for the second to three seconds before the speed
#   freezes, when the speed sent is still real: the dash is shown for that time too.
# - [verify], seen in no recording: NAV with the gear down (if ESP goes off there, the rule reads a jump)
#   and a jump with the shields on (5.0's master modes); a ship without a quantum drive light never reads
#   a jump.
JUMP_RULE = ("speed_limiter", "esp", "warn_qdrv", "power_engines", "power_shield_generators",
             "power_shield_emitters")
# The drive's mark (T761, 2026-12-13; the force feedback service's own, `ffb/scffb/effects.py`
# QUANTUM_EDGE_S, plan T693 13.19 T2). The rule above also holds in Arena Commander's NAV, where ESP
# reads false for a whole flight: in the user's flight of Dec 13, 6:04 to 6:16 PM (the M80), its three
# NAV stretches read as jumps and the band showed the speed's dash through them [seen, the recording,
# T753 and T761]. So a spell of the rule (the fresh snapshots in a row in which `_jump` does not read
# False) is a jump only when its first snapshot carries one of three marks (`JumpMark`); without one,
# the model's `jump` is False, the speed shown, for the whole spell:
# - the drive's edge: `esp` read True at a snapshot at most JUMP_EDGE_S before, and `g_safe` not read
#   True. The drive turns ESP and G-safe off together [seen, T753: in the start's reading in 21 of 22
#   jumps]. A G-safe read True rules the edge out: Dec 8, 7:43 PM, the Golem OX, ESP off with G-safe
#   on and the speed climbing past 540 m/s, no jump [seen, T753 and T761]. A G-safe not sent does not
#   (the FFB service needs it read False): a build without the reading keeps the edge [verify];
# - no history: the stay (the vehicle's part, `Readouts._from`) has not yet read `esp` as a flag, and
#   `g_safe` reads False: the pilot back in the seat in the middle of a jump, or the stream or the
#   service starting in one [seen: two returns, and three recordings that open in a jump];
# - the same jump again: the vehicle is the one of the last marked spell (its key, `_key`), and `esp`
#   has not read True since: the pilot back in the seat, or a two-second engines-off reading in the
#   middle of a jump whose speed stayed frozen (Dec 5, about 6:03 PM, the Golem) [seen]. Of the 196
#   marked spells that ended inside a recording, 193 ended at a reading of ESP True [seen, T761],
#   which ends this mark; the other three, the two pilots who stood up and that blip.
# JUMP_EDGE_S: the service samples once a second (`Readouts.sample`), where the FFB service reads every
# 63 ms. Between the recordings' consecutive lines in a vehicle, 92 % of the 30,375 gaps under 3 s are
# 0.9 to 1.1 s and about 0.3 % 1.1 to 1.9 s (a late turn) [seen, T761]. So the edge is the snapshot a
# turn before the spell: 2.5 s covers a late turn and a turn that took no new snapshot (about 2.0 s),
# and stays under the reader's own STALE_S (3.0 s).
# Checked over the 64 recordings of Dec 4 to 13 [seen, T761, the snapshots in the recordings' order]:
# of the 200 spells that read a jump in the PU sessions, 199 still do (the one that does not is the
# Dec 8 boost above), and Arena Commander's 3 read none.
JUMP_MARK = ("esp", "g_safe")
JUMP_EDGE_S = 2.5
# 5.0's own word for the jump (plan T1009 5.5 and R-B4, stage B2): `qt_state` (vehicle.state.quantum_travel
# .state), when it is one of QT_STATES' words, is the model's `jump` alone: TRAVELING ("Travel in progress,
# from ramp-up to arrival" [CIG src: types.proto]) is the jump, every other state (OFF, IDLE, ALIGNING,
# "Spooling and calibrating toward a target", COOLDOWN) no jump, so the speed is shown while the drive
# aligns. The spell is the frames between the changes of that word; no mark is needed. Absent, UNSPECIFIED
# (None after the table) or a word QT_STATES lacks: the rule and its mark decide, exactly as before, and
# `JumpMark` keeps the rule running underneath all along, so it is right the moment the word goes. Which
# 5.0 state the rule's spell starts in (the ramp-up, by CIG's comment) is B0's to see [verify].
JUMP_FIELD = "qt_state"
# The stream's event that starts the operator mode afresh (read
# by stage M2): counted in the model as `seat_entries`, never kept.
SEAT_EVENT = "ACTOR_ENTER_SEAT"
# Every reading the model is made from. Since stage M3 the band's key ring no longer counts them all:
# it counts the shown set (`shown()` below), the readings behind what the band draws for one model,
# so a reading the band never shows (the seat and the class) or does not show now (QT's row while
# it is hidden, the jump rule outside a jump) cannot keep the ring up. This list stays as the record
# of what the model reads; the tests pin which of it the user has not compared with the cockpit.
# `warn_shld` is not used: the shield power flags say the same, and the rule reads them. Stage B's
# readings (5.0) are STAGE_B below. The band's payload words some of them since stage BM
# (`views._fight`, `views._law_marks`), and `shown()` does not count those yet: it must (shield_level,
# shield_faces, hull_health, crime_stat, armistice) before telemetry_readings.VERIFIED is widened so far that
# the key ring can go (plan T1009 P.8).
USED = ("balance_auec", "locomotion", "in_vehicle", "crew_role", "vehicle_class", "vehicle_type", "speed_mps",
        "speed_limiter", "esp", "g_safe", "fuel_hydrogen_frac", "fuel_quantum_frac", "gear", "vtol",
        "coupled", "lights_on", "light_amplification",
        "power_powerplants", "power_weapons", "power_engines", "power_shield_generators",
        "power_shield_emitters", "decoys", "noise", "warn_qdrv", "master_mode", "qt_state")
# The key ring's shown set (stage M3; the key ring follows
# what the band shows): the readings behind the cells the band always draws while it is there (H2, Gear,
# Flight, Lights, LAMP, Pwr's four lamps, Decoy, Noise), ...
BAND = ("fuel_hydrogen_frac", "gear", "coupled", "lights_on", "light_amplification",
        "power_powerplants", "power_weapons", "power_engines", "power_shield_generators",
        "power_shield_emitters", "decoys", "noise")
# ... the MODE cell's master part, while it is drawn: what the master rule reads (`_master`; review
# T166, finding 5, and T169's note: the power plant too) while the rule is not yet checked in a ship
# (MASTER_RULE_CHECKED below), or 5.0's own reading alone for a snapshot that carries it (the ship
# part's `master_field`) ...
MASTER_RULE = ("warn_qdrv", "power_shield_generators", "power_shield_emitters", "power_engines",
               "power_powerplants")
MASTER_FIELD = ("master_mode",)
# True once the user has checked the master rule's word in a ship, as operatormode.CHECKED is for
# the operator rule: then a master word the rule made counts as one checked thing, its word, and
# `shown()` adds none of MASTER_RULE for it. Each of those readings is still counted wherever the
# band draws it on its own (Pwr's lamps, BAND: so MAIN, `power_powerplants`, which the user has not
# compared with the cockpit, keeps the ring), and none goes into telemetry_readings.VERIFIED:
# `warn_qdrv` is drawn nowhere else, and the SHD lamp going off in NAV is still an open check of
# stage 5's (dashboard/CLAUDE.md, "Only the user can check"). It means the rule was checked in a
# ship, not that every word it gives is right: the cases above that no recording has (a
# quantum-drive fault, a ship without a quantum drive) are as accepted as before. It covers every
# ship and class, though only the Golem was flown. 5.0's own reading (MASTER_FIELD) is not
# covered: still counted, unchecked.
# Checked: the user's flight of 2026-12-03, 7:41 to 8:11 AM, in the Golem on Daymar (4.10, so the
# rule, not 5.0's field), the rig's reader on: "when i switched modes the dashboard updated", and
# asked which switches, the mode knob and the NAV key, the MTQ key that cycles the master mode
# (relayed by the lead). One ship; a quantum jump and a ground vehicle were not reported.
MASTER_RULE_CHECKED = True
# ... and never these, which choose whether the band is drawn and which ship the strip names but
# show no value of their own (a wrong class shows as a wrong name, which the user sees). Since T787
# `vehicle_type` too: the model's `ship.type`, which no cell of the band draws.
NEVER_SHOWN = ("locomotion", "in_vehicle", "crew_role", "vehicle_class", "vehicle_type")

# Stage B (plan T1009 5.3 and 5.4, stage B1): 5.0's new fields, in every model `Readouts` gives
# (`clean(..., sdk=...)`). From `clean()` without `sdk` (one snapshot, with no bridge beside it) none of
# the keys below is in the model (R-B5's "absent"). The
# readings' paths, units and CIG's comments are telemetry_readings.TABLE's; none has been compared
# with the cockpit. Every value is range-checked here as `clean()` checks today's: a number out of
# its range is None, a word outside its set is None. Stage B2 (5.5) adds to the ship part, with `sdk`
# only: `master_from` and `jump_from` ("stream" or "rule": which gave `master` and `jump`), `master_spooling`
# (True while 5.0's master word is still spooling) and `operator` ({"word", "from"}: 5.0's operator word,
# operatormode.STREAM_WORDS, or None and "rule"). `master` and `jump` take 5.0's words on every path
# (MASTER_MODES, JUMP_FIELD), with or without `sdk`.
STAGE_B = ("qt_state", "qt_spool_frac", "qt_calibration_frac", "qt_eta_s", "qt_distance_m",
           "qt_destination", "shield_level", "shield_faces", "hull_health", "crime_stat", "armistice",
           "jurisdiction", "game_state", "menu_open", "debug_fps", "debug_frame_ms", "debug_main_ms",
           "debug_render_ms", "debug_gpu_ms", "debug_vram_used_mb", "debug_vram_budget_mb",
           "debug_ping_ms", "debug_loss_pct", "debug_server_fps")
QT_STATES = {"OFF": "off", "IDLE": "idle", "ALIGNING": "aligning", "TRAVELING": "traveling",
             "COOLDOWN": "cooldown"}
GAME_STATES = {"FRONT_END": "front_end", "LOADING": "loading", "IN_GAME": "in_game"}
MAX_ETA_S = 86400.0                   # a day: a quantum trip's ETA beyond it is not one
MAX_DISTANCE_M = 1e13                 # 10,000 Gm: past any system's size
MAX_CRIME = 5                         # the HUD's CrimeStat runs 0 to 5
MAX_OBJECTIVES = 999
MAX_ENDS_S = 366 * 86400              # a contract's time left past a year is not read
FACES = (1, 2, 4)                     # CIG: 1 (bubble), 2 (front/back) or 4 (quadrant)
# The debug block: (model key, reading, kind, top). "ms" and "fps" are floats from 0 to `top`,
# rounded to 0.1; "mb" whole MiB from 0 to `top`; "pct" a percent from 0 to 100.
DEBUG = (("fps", "debug_fps", "num", 10000.0), ("frame_ms", "debug_frame_ms", "num", 10000.0),
         ("main_ms", "debug_main_ms", "num", 10000.0), ("render_ms", "debug_render_ms", "num", 10000.0),
         ("gpu_ms", "debug_gpu_ms", "num", 10000.0), ("vram_used_mb", "debug_vram_used_mb", "mb", 1 << 20),
         ("vram_budget_mb", "debug_vram_budget_mb", "mb", 1 << 20), ("ping_ms", "debug_ping_ms", "num", 100000.0),
         ("loss_pct", "debug_loss_pct", "num", 100.0), ("server_fps", "debug_server_fps", "num", 10000.0))
# R-B3: the texts the game sent, each through words.clean_text and cut to this many characters. The
# plan names place 48, jurisdiction 48, title 60, giver 40 and objective 120; the system and the
# destination are cut as the place is. A text cut short ends in "…", which counts (`_text`, stage BM), so
# the page never cuts one itself. They live under the model's `texts` and nowhere else: never in
# `status`, the service's log, a session record or a recording (tests/test_readouts_fields.py).
TEXT_CUTS = {"place": 48, "system": 48, "jurisdiction": 48, "destination": 48, "contract_title": 60,
             "contract_giver": 40, "contract_objective": 120}
# R-B6: CIG's own formatted text of a catalog field (`fields()[id]["text"]`), taken only as a word of 1
# to 16 printable ASCII characters ("5:12", "41.2 Gm", "82%"); never formatted here.
CIG_TEXT = re.compile(r"[\x20-\x7e]{1,16}", re.ASCII)
CIG_TEXT_IDS = {"eta_text": "qt_eta", "distance_text": "qt_dist", "shields_text": "shields"}

# Stage EM (plan T1049 6.1 to 6.4, 2026-12-19): every other field of 5.0's stream, in the model with `sdk`
# only, as stage B's (`_stage_e`; dashboard/STATE.md, "`readouts`", has each key, range and word). Nothing
# on the page draws them yet, so `shown()` and the key ring do not count them, and none has been compared
# with the cockpit. Each limit below is the edge that is still a value; past it the value is None.
MIN_ALTITUDE, MAX_ALTITUDE = -100000.0, 1e7        # m, the altitude and the radar altitude
MAX_CLIMB = 100000.0                               # m/s, either way
MAX_HEADING = 360.0
MAX_G = 1000.0                                     # G, either way (`g` and `g_peak`)
MAX_DENSITY = 1000.0                               # kg/m3
MAX_POINTS = 100000.0                              # a vital's `now` and `max`
MIN_TEMP_C, MAX_TEMP_C = -273.15, 10000.0          # the body and the outside
MAX_HEART = 1000.0                                 # beats a minute
MAX_INTOXICATION = 3                               # CIG: 0 sober, 1 mildly, 2 intoxicated, 3 overdosed
MAX_GRAVITY = 1000.0                               # G
MAX_PRESSURE = 1000.0                              # atm
MAX_RADIATION = 1e6
MAX_PRESET = 64                                    # the preset's number, its index plus 1
MAX_WEAPONS = 16                                   # weapons in `weapons.list`; `more` counts the rest
MAX_RATE = 2 ** 40                                 # bits a second
MAX_SERVER_MS = 100000.0                           # mine: the plan names no range for the server's frame times
MAX_HITCHES = 2 ** 32
MAX_WHOLE = 2 ** 53                                # mine: what JSON carries whole (the sequence, the two clocks)
LAMPS = {"NOMINAL": "nominal", "OFF": "off", "MINOR_FLASHING": "minor_flashing", "MINOR_ON": "minor",
         "MAJOR_FLASHING": "major_flashing", "MAJOR_ON": "major"}
LAMP_NAMES = ("pwr", "wpn", "thr", "shld", "cool", "qdrv", "radr", "prox", "hit", "misl")
DOOR_OPEN = {"OPENED": "open", "CLOSED": "closed"}
DOOR_LOCK = {"LOCKED": "locked", "UNLOCKED": "unlocked"}
TRANSFORMATION = {"RETRACTED": "in", "DEPLOYED": "out", "RETRACTING": "moving", "DEPLOYING": "moving"}
LOCOMOTIONS = {"ON_FOOT": "foot", "EVA": "eva", "SEATED": "seated"}
ROLES = {"PILOT": "pilot", "GUNNER": "gunner", "CREW": "crew"}
EVENTS = {"ACTOR_SPAWN": "spawn", "ACTOR_DEAD": "dead", "ACTOR_ENTER_SEAT": "enter_seat",
          "ACTOR_LEAVE_SEAT": "leave_seat", "ACTOR_RESPAWN": "respawn", "ACTOR_DOWNED": "downed"}
POWER_FLAGS = ("powerplants", "engines", "weapons", "coolers", "life_support", "gravity_generators", "sensors",
               "shield_generators", "shield_emitters")
ASSISTS = tuple(name for name, _, _ in telemetry_readings.ASSISTS)
FLIGHT_SETTINGS = ("spacebrake_boost", "g_safe_off_by_boost", "hud_scm", "hud_nav", "hud_labels", "course_prediction")
WEAPON_SETTINGS = ("fallback_convergence", "magnified_ui", "precision_lines", "staggered_fire", "lag_pips",
                   "single_pips", "fading_pips", "gimbals_locked")
# A vital: (model key, its readings' names, decimals). The oxygen is a fraction (1.0 of 1.0), so it is kept
# to 4 places as `_fraction` keeps one: to one place 0.54 would read 0.5 and light its warning.
VITALS = (("health", "health", "health_max", 1), ("oxygen", "oxygen_frac", "oxygen_max", 4),
          ("hunger", "hunger", "hunger_max", 1), ("thirst", "thirst", "thirst_max", 1))
# The readings whose being there says the message is: the flight block's (its state and its instruments), the
# assists' (the settings'), the weapons' (never its list: an unarmed ship sends the message and no weapon, T1054)
# and the player's (the actor's three parts).
FLIGHT_READ = ("landed", "transformation", "altitude_m", "radar_altitude_m", "vertical_speed_mps", "heading_deg",
               "g_force", "g_limit", "atmospheric_density", "boost_engaged", "boost_output_frac",
               "boost_reserves_frac", "boost_critical")
ASSISTS_READ = ASSISTS + tuple(a + "_available" for a in ASSISTS) + FLIGHT_SETTINGS
WEAPONS_READ = ("weapon_preset", "weapon_preset_index") + tuple("wpn_" + n for n in WEAPON_SETTINGS)
PLAYER_READ = ("locomotion", "crew_role", "balance_auec", "crime_stat", "heart_rate_bpm", "gravity_g", "pressure_atm",
               "intoxication", "external_temperature_c", "radiation_rate", "breathable", "health", "health_max",
               "oxygen_frac", "oxygen_max", "hunger", "hunger_max", "thirst", "thirst_max", "body_temperature_c")
# The debug block's six more keys: as DEBUG, with "int" a whole number from 0 to `top`.
DEBUG_MORE = (("net_in_bps", "debug_net_in_bps", "int", MAX_RATE), ("net_out_bps", "debug_net_out_bps", "int", MAX_RATE),
              ("server_min_ms", "debug_server_min_ms", "num", MAX_SERVER_MS),
              ("server_max_ms", "debug_server_max_ms", "num", MAX_SERVER_MS),
              ("server_hitches", "debug_server_hitches", "int", MAX_HITCHES),
              ("universe_ms", "debug_universe_ms", "int", MAX_WHOLE))
GAME_MODE_RE = re.compile(r"[A-Za-z0-9_]{1,32}", re.ASCII)
# Three more texts the game sent, under `texts` by the same rule (R-B3): the ship's name, its maker's and the
# weapon preset's.
TEXT_CUTS_E = {"ship": 48, "maker": 48, "preset": 32}
# No entity id leaves `clean()` (R-E4). A weapon's name is its class and an id, `<CLASS>_<digits>` [seen
# 2026-12-19, the capture], so one trailing `_` with at least six digits is cut, as `RefData.ship_weapon` cuts it
# (a class may end in a number of its own, `WEP_TractorBeam_S1_Utility_1`: T1054); a class or a ship's name that
# still holds ID_RE (a run of six digits, longer than any model's number) is not kept.
ENTITY_TAIL = re.compile(r"_[0-9]{6,}\Z", re.ASCII)
ID_RE = re.compile(r"[0-9]{6}", re.ASCII)
# R-B6 for the status pages (plan T1049 7): CIG's own text of every catalog field they name, by its id, under
# the model's `cig`: 1 to 24 characters, printable ASCII or the degree sign, the superscript three and the dash
# [seen 2026-12-19: the capture's longest is 18 and it holds no other]. Never the balance's, a name's or a
# place's field.
CIG_IDS = ("alt", "radar_alt", "vsi", "heading", "g_current", "g_max", "atmo_density", "health", "oxygen", "hunger",
           "thirst", "body_temp", "heart_rate", "intoxication", "breathable", "pressure", "ext_temp",
           "ambient_radiation", "gravity", "fps", "frame_ms", "main_ms", "render_ms", "gpu_ms", "vram", "ping",
           "packet_loss", "server_fps") + tuple("ann_" + n for n in LAMP_NAMES)
CIG_WORDS = re.compile("[\\x20-\\x7e\u00b0\u00b3\u2014]{1,24}")

# The warnings (plan T1049 5.4 and 6.4), one row each, in the order the model lists them: where the reading is
# in the model (`of`: a path), how it is read (`kind`: "share" a vital's `now` as a percent of its own `max`,
# "percent" a fraction as a percent, "number" as it is, "lamp" a word of MISSILE_LIT), and its levels: `low` (at
# or under) and `high` (at or over), each (warn, bad) with None for a level it has not. `on` samples in a row
# light it and `off` clear it. `source`: where the limits come from.
WARN_ON, WARN_OFF = 3, 5
MISSILE_LIT = ("minor_flashing", "minor", "major_flashing", "major")
Limit = namedtuple("Limit", "id of kind low high on off source")
_CATALOG = "CIG's catalog (scsdk/fields.toml)"
_MINE = "this project's own (plan T1049 5.4) [verify: the game's HUD levels not read]"
LIMITS = (
    Limit("oxygen", ("vitals", "oxygen"), "share", (50.0, 25.0), None, WARN_ON, WARN_OFF, _CATALOG),
    Limit("health", ("vitals", "health"), "share", (50.0, 25.0), None, WARN_ON, WARN_OFF, _CATALOG),
    Limit("body_temp", ("vitals", "body_temp_c"), "number", (35.5, 35.0), (38.0, 39.0), WARN_ON, WARN_OFF, _CATALOG),
    Limit("hunger", ("vitals", "hunger"), "share", (25.0, 10.0), None, WARN_ON, WARN_OFF, _MINE),
    Limit("thirst", ("vitals", "thirst"), "share", (25.0, 10.0), None, WARN_ON, WARN_OFF, _MINE),
    Limit("radiation", ("surroundings", "radiation"), "number", None, (0.3, 0.7), WARN_ON, WARN_OFF, _CATALOG),
    Limit("intoxication", ("vitals", "intoxication"), "number", None, (2, 3), WARN_ON, WARN_OFF,
          "CIG's words for the levels (types.proto)"),
    Limit("fuel_h2", ("ship", "fuel"), "percent", (20.0, 10.0), None, WARN_ON, WARN_OFF,
          _CATALOG + " (its danger level); the 10 % this project's own"),
    Limit("fuel_qt", ("ship", "qt_fuel"), "percent", (20.0, None), None, WARN_ON, WARN_OFF,
          _CATALOG + " (its danger level)"),
    Limit("missile", ("systems", "lamps", "misl"), "lamp", None, None, 1, 3,
          "CIG's comment on the lamp: 'Incoming missile warning' (types.proto)"),
)
LEVELS = ("warn", "bad")


# --------------------------------------------------------------------------- the model

def clean(snapshot, vtol_ok=False, sdk=None):
    """The model of one snapshot as the reader's `latest()` gives it, or None when it has no
    `locomotion`, no balance and no vehicle part. Pure; never raises.

        {"seat": "pilot" | "seat" | "foot" | None, "eva": True | False | None,
         "balance": int or None, "stale": False, "seat_entries": int,
         "ship": None or {"class", "type", "speed", "jump", "fuel", "qt_fuel", "gear", "vtol", "coupled",
                          "lights", "lamp", "master", "master_field",
                          "power": {"main", "weapons", "thrusters", "shields"},
                          "decoys", "noise"},
         and with `sdk` (stage B1) also "qt", "shields", "hull", "crime", "armistice", "game",
         "debug", "contract" and, unless `sdk["texts"]` is not True, "texts" (`_stage_b`); and (stage
         EM) "flight", "assists", "systems", "weapons", "vitals", "surroundings", "me", "stream" and
         "cig" (`_stage_e`)}

    `vtol_ok`: show the VTOL state (`Readouts` says when). `seat_entries` is 0 here: one snapshot
    carries no count, and `Readouts.sample()` puts its own in, as it does `stream`'s counts; the model's
    `warnings` are there from `sample()` alone (`Warnings`). `master_field`: True when the
    snapshot carries 5.0's `master_mode` reading, which then decides `master` alone (for the key
    ring's shown set, `shown()`). Whether the readings are checked is not in the model: it depends
    on what the band draws, which the view decides (`shown()`, `verified()`). `jump` here is the rule
    of the one snapshot (JUMP_RULE): one snapshot carries no history, and `Readouts` applies the drive's
    mark (JUMP_MARK) over the snapshots in order. `eva` (T787): True while `locomotion` is EVA, False
    for ON_FOOT and SEATED, None with no such reading; `seat` is "foot" for both ON_FOOT and EVA, as
    before. `ship.type` (T787): the stream's `vehicle_type`, one of VEHICLE_TYPES or None.
    `sdk` (stage B1): None, today's model; or {"contract": SdkReader.contract(), "fields":
    SdkReader.fields(), "texts": bool}, and the model has stage B's keys too (`_stage_b`), and the ship
    part B2's `master_from`, `master_spooling`, `jump_from` and `operator` (STAGE_B's comment). `master`
    and `jump` are 5.0's own words when a snapshot gives them (MASTER_MODES, JUMP_FIELD), on every path.
    dashboard/STATE.md, "`readouts`", has each value's range and words."""
    try:
        return _clean(snapshot, vtol_ok is True, False, sdk=sdk)
    except Exception:                      # noqa: BLE001 - hostile data never reaches the caller
        return None


def _master(r):
    """The master mode from one snapshot's readings: "SCM", "NAV", "STEALTH" (5.0's field only) or None
    (QDRV_LIT and MASTER_MODES above have the rule and how it is known): 5.0's field when it gives a word
    (`_master_field`), else the rule. Pure."""
    word = _master_field(r)
    return word if word is not None else _master_rule(r)


def _master_field(r):
    """5.0's own master word ("NAV", "SCM" or "STEALTH"), or None: absent, UNSPECIFIED or unknown, when
    the rule decides (stage B2). Pure."""
    return _word(r.get("master_mode"), MASTER_MODES)


def _master_rule(r):
    """The rule alone (QDRV_LIT above): "SCM", "NAV" or None. Pure."""
    qdrv = r.get("warn_qdrv")
    shields = r.get("power_shield_generators") is True or r.get("power_shield_emitters") is True
    engines = r.get("power_engines") is True
    if qdrv == "OFF":
        return "SCM" if shields or engines else None
    powered = engines or r.get("power_powerplants") is True
    if isinstance(qdrv, str) and qdrv in QDRV_LIT and not shields and powered:
        return "NAV"
    return None


def _jump(r):
    """Whether one snapshot's readings say the ship is in a quantum jump (JUMP_RULE above has the rule
    and how it is known): True, False, or None for not known. Pure.

    False when `speed_limiter` is not on or `esp` is not off (a missing one included, as before T292),
    or when one of the other four readings shows no jump: the light a word other than a lit one, the
    engines False, either shield flag True. None when the pair holds and none of the four shows no jump,
    but one of them is not sent (None, or not of its type): the stream's reader gives None for a reading whose
    message is missing or that the build's layout lacks (an unsent bool inside a sent message reads
    False). The band cannot tell a jump then, so the speed is not shown: `views` draws the dash for a
    `jump` that is not False, as for a jump."""
    if r.get("speed_limiter") is not True or r.get("esp") is not False:
        return False
    qdrv, engines = r.get("warn_qdrv"), r.get("power_engines")
    shields = (r.get("power_shield_generators"), r.get("power_shield_emitters"))
    if ((isinstance(qdrv, str) and qdrv not in QDRV_LIT) or engines is False
            or any(s is True for s in shields)):
        return False
    if not isinstance(qdrv, str) or engines is not True or any(s is not False for s in shields):
        return None
    return True


def _qt_jump(r):
    """5.0's own word for the jump (JUMP_FIELD above): True while `qt_state` is TRAVELING, False in
    another of QT_STATES' states, None when it is absent, UNSPECIFIED or unknown (the rule decides). Pure."""
    v = r.get(JUMP_FIELD)
    if not isinstance(v, str) or v not in QT_STATES:
        return None
    return v == "TRAVELING"


def _clean(snapshot, vtol_ok, hide_ship, mark=True, sdk=None):
    if not isinstance(snapshot, dict):
        return None
    r = snapshot.get("readings")
    if not isinstance(r, dict):
        return None
    w = snapshot.get("withheld")
    w = w if isinstance(w, dict) else {}
    in_vehicle = not hide_ship and r.get("in_vehicle") is True
    loco = _word(r.get("locomotion"), LOCOMOTION)
    balance = _int(r.get("balance_auec"), MAX_BALANCE)
    if loco is None and balance is None and not in_vehicle:
        return None
    if in_vehicle and loco == "SEATED":
        seat = "pilot" if r.get("crew_role") == "PILOT" else "seat"
    elif not in_vehicle and loco in ("ON_FOOT", "EVA"):
        seat = "foot"
    else:
        seat = None             # SEATED with no vehicle part (the climb in, a chair), or a part that lingered
    ship = None
    if seat in SHIP_SEATS:
        # In a quantum jump the speed is frozen at its value when the drive engaged: JUMP_RULE above
        # (since T292, 2026-12-05; before, `speed_limiter` on with `esp` off alone).
        stream_jump = _qt_jump(r)          # stage B2: 5.0's own word, when it gives one, decides alone
        if stream_jump is not None:
            jump = stream_jump
        else:
            jump = _jump(r)                # True, False, or None: not known (no speed then either)
            if jump is not False and mark is not True:
                jump = False               # the rule without the drive's mark (JUMP_MARK above, T761)
        field = _master_field(r)
        vtol = w.get("vtol") if "vtol" in w else r.get("vtol")
        ship = {"class": _class(r.get("vehicle_class")),
                "type": _word(r.get("vehicle_type"), VEHICLE_TYPES),
                "speed": None if jump is not False else _speed(r.get("speed_mps")),
                "jump": jump,
                "fuel": _tank(r, "fuel_hydrogen_frac"),
                "qt_fuel": _tank(r, "fuel_quantum_frac"),
                "gear": _word(r.get("gear"), GEAR),
                "vtol": _word(vtol, VTOL) if vtol_ok else None,
                "coupled": _bool(r.get("coupled")),
                "lights": _bool(r.get("lights_on")),
                "lamp": _bool(r.get("light_amplification")),
                "master": field if field is not None else _master_rule(r),
                "master_field": field is not None,
                "power": {k: all(r.get(n) is True for n in names) for k, names in POWER},
                "decoys": _int(r.get("decoys"), MAX_COUNT),
                "noise": _int(r.get("noise"), MAX_COUNT)}
    eva = None if loco is None else loco == "EVA"
    out = {"seat": seat, "eva": eva, "balance": balance, "stale": False, "seat_entries": 0, "ship": ship}
    if isinstance(sdk, dict):
        out.update(_stage_b(r, snapshot.get("other"), ship is not None, sdk))
        if ship is not None:               # stage B2 (plan T1009 5.5, R-B4): which source gave each word
            ship["master_from"] = "stream" if field is not None else "rule"
            ship["master_spooling"] = field is not None and r.get("master_mode_spooled") is False
            ship["jump_from"] = "stream" if stream_jump is not None else "rule"
            # the seat's operator mode, 5.0's word (operatormode.STREAM_WORDS) or None: the rig's rule then,
            # which the service's operatormode.Tracker runs (`Tracker.stream` takes this word)
            word = operatormode.stream_word(r.get("operator_mode"))
            ship["operator"] = {"word": word, "from": "stream" if word is not None else "rule"}
            if r.get("in_turret") is True:     # stage EM: a manned turret's own light amplification
                ship["lamp"] = _bool(r.get("turret_light_amplification"))
        _stage_e(out, r, snapshot.get("other"), ship is not None, sdk)
    return out


def _stage_b(r, other, ship_shown, sdk):
    """Stage B's keys (plan T1009 5.4) from one snapshot's readings `r`, its `other` tree (the place
    and the system: `actor.state.location.hierarchy`, and the frame's `header.game_time_unix_ms`), and
    `sdk`: {"contract", "fields", "texts"} (`clean()`). `qt`, `shields` and `hull` follow the ship
    part: None while it is not drawn. A block is None when its message is absent (R-B5); a value inside
    one is None when it is not sent or out of range. `contract` is the latched one ("waiting": False); with
    none, while the frame itself says one is tracked (`actor.state.tracked_contract.revision` above 0: its
    details have not arrived), that revision with no figures and "waiting": True (stage BM), else None.
    `texts` is left out whole when `sdk["texts"]` is not True. Pure."""
    fields = sdk.get("fields") if isinstance(sdk.get("fields"), dict) else {}
    contract = sdk.get("contract") if isinstance(sdk.get("contract"), dict) else None
    details = contract.get("details") if contract is not None else None
    details = details if isinstance(details, dict) else {}
    other = other if isinstance(other, dict) else {}
    qt = None
    if ship_shown and ("qt_state" in r or "qt_spool_frac" in r):     # the drive's message is there
        qt = {"state": _word(r.get("qt_state"), QT_STATES),
              "spool": _fraction(r.get("qt_spool_frac")),
              "calibration": _fraction(r.get("qt_calibration_frac")),
              "eta_s": _ranged(r.get("qt_eta_s"), MAX_ETA_S),
              "distance_m": _ranged(r.get("qt_distance_m"), MAX_DISTANCE_M),
              "eta_text": _cig_text(fields, CIG_TEXT_IDS["eta_text"]),
              "distance_text": _cig_text(fields, CIG_TEXT_IDS["distance_text"])}
    shields = None
    if ship_shown and ("shield_level" in r or "shield_faces" in r):  # the shields' message is there
        shields = {"level": _fraction(r.get("shield_level")),
                   "faces": _faces(r.get("shield_faces")),
                   "text": _cig_text(fields, CIG_TEXT_IDS["shields_text"])}
    game = None
    if "game_state" in r or "menu_open" in r:
        game = {"state": _word(r.get("game_state"), GAME_STATES), "menu": _bool(r.get("menu_open"))}
    debug = None
    if any(name in r for _, name, _, _ in DEBUG):                   # the game's Debug Info option is on
        debug = {key: (_int(r.get(name), top) if kind == "mb" else _ranged(r.get(name), top))
                 for key, name, kind, top in DEBUG}
    block = None
    if contract is not None:
        block = {"revision": _int(contract.get("revision"), 2 ** 32 - 1),
                 "done": _int(details.get("objectives_completed", 0), MAX_OBJECTIVES),
                 "total": _int(details.get("objectives_total", 0), MAX_OBJECTIVES),
                 "ends_in_s": _ends_in(details.get("ends_at_unix_ms"), _path(other, ("header", "game_time_unix_ms"))),
                 "waiting": False}
    else:
        revision = _int(_path(other, ("actor", "state", "tracked_contract", "revision")), 2 ** 32 - 1)
        if revision:                       # tracked, its details not here yet (None and 0: nothing tracked)
            block = {"revision": revision, "done": None, "total": None, "ends_in_s": None, "waiting": True}
    out = {"qt": qt, "shields": shields,
           "hull": _fraction(r.get("hull_health")) if ship_shown else None,
           "crime": _int(r.get("crime_stat"), MAX_CRIME), "armistice": _bool(r.get("armistice")),
           "game": game, "debug": debug, "contract": block}
    if sdk.get("texts") is True:
        hierarchy = _path(other, ("actor", "state", "location", "hierarchy"))
        names = [h.get("display_name") for h in hierarchy if isinstance(h, dict)] if isinstance(hierarchy, list) else []
        objective = details.get("current_objective")
        out["texts"] = {
            "place": _text(names[-1] if len(names) > 1 else None, TEXT_CUTS["place"]),
            "system": _text(names[0] if names else None, TEXT_CUTS["system"]),
            "jurisdiction": _text(r.get("jurisdiction"), TEXT_CUTS["jurisdiction"]),
            "destination": _text(r.get("qt_destination"), TEXT_CUTS["destination"]) if qt is not None else None,
            "contract_title": _text(details.get("title"), TEXT_CUTS["contract_title"]),
            "contract_giver": _text(details.get("giver_name"), TEXT_CUTS["contract_giver"]),
            "contract_objective": _text(objective.get("text") if isinstance(objective, dict) else None,
                                        TEXT_CUTS["contract_objective"])}
    return out


def _stage_e(out, r, other, ship_shown, sdk):
    """Stage EM's keys (plan T1049 6.2) into the model `out` that `_stage_b` has filled, from one
    snapshot's readings `r`, its `other` tree (the weapons list and the frame's header) and `sdk`.
    `flight`, `assists`, `systems` and `weapons` are None while the ship part is not drawn; a block, and
    in `systems` each of `power`, `lamps` and `doors`, is None when its message is absent; the player's
    three are None with no player's part, else whole, and a value inside any is None when it was not
    sent or is out of range. `stream`'s counts are 0 here (one snapshot has no memory:
    `Readouts.sample()` puts its own in). Pure."""
    other = other if isinstance(other, dict) else {}
    flight = assists = systems = weapons = None
    if ship_shown:
        if any(n in r for n in FLIGHT_READ):
            flight = {"landed": _bool(r.get("landed")),
                      "altitude_m": _within(r.get("altitude_m"), MIN_ALTITUDE, MAX_ALTITUDE),
                      "radar_altitude_m": _within(r.get("radar_altitude_m"), MIN_ALTITUDE, MAX_ALTITUDE),
                      "vertical_speed": _within(r.get("vertical_speed_mps"), -MAX_CLIMB, MAX_CLIMB),
                      "heading": _within(r.get("heading_deg"), 0, MAX_HEADING),
                      "g": _within(r.get("g_force"), -MAX_G, MAX_G),
                      "g_peak": _within(r.get("g_limit"), -MAX_G, MAX_G),
                      "density": _within(r.get("atmospheric_density"), 0, MAX_DENSITY, 3),
                      "boost": {"engaged": _bool(r.get("boost_engaged")),
                                "output": _fraction(r.get("boost_output_frac")),
                                "reserves": _fraction(r.get("boost_reserves_frac")),
                                "critical": _bool(r.get("boost_critical"))},
                      "transformation": _word(r.get("transformation"), TRANSFORMATION)}
        if any(n in r for n in ASSISTS_READ):
            assists = {a: {"can": _bool(r.get(a + "_available")), "on": _bool(r.get(a))} for a in ASSISTS}
            assists.update((n, _bool(r.get(n))) for n in FLIGHT_SETTINGS)
        power = lamps = doors = None
        if any("power_" + f in r for f in POWER_FLAGS):
            power = {f: _bool(r.get("power_" + f)) for f in POWER_FLAGS}
        if any("warn_" + n in r for n in LAMP_NAMES):
            lamps = {n: _word(r.get("warn_" + n), LAMPS) for n in LAMP_NAMES}
        if "doors_open" in r or "doors_locked" in r:
            doors = {"open": _word(r.get("doors_open"), DOOR_OPEN), "lock": _word(r.get("doors_locked"), DOOR_LOCK)}
        systems = {"power": power, "lamps": lamps, "doors": doors}
        if any(n in r for n in WEAPONS_READ):
            weapons = _weapons(r, _path(other, ("weapons", "weapons")))
    vitals = surroundings = me = None
    if any(n in r for n in PLAYER_READ):
        vitals = {key: {"now": _within(r.get(now), 0, MAX_POINTS, digits),
                        "max": _within(r.get(top), 0, MAX_POINTS, digits)}
                  for key, now, top, digits in VITALS}
        vitals.update(body_temp_c=_within(r.get("body_temperature_c"), MIN_TEMP_C, MAX_TEMP_C),
                      heart_rate=_within(r.get("heart_rate_bpm"), 0, MAX_HEART),
                      intoxication=_int(r.get("intoxication"), MAX_INTOXICATION))
        surroundings = {"gravity_g": _within(r.get("gravity_g"), 0, MAX_GRAVITY, 3),
                        "pressure_atm": _within(r.get("pressure_atm"), 0, MAX_PRESSURE, 3),
                        "external_temp_c": _within(r.get("external_temperature_c"), MIN_TEMP_C, MAX_TEMP_C),
                        "radiation": _within(r.get("radiation_rate"), 0, MAX_RADIATION, 3),
                        "breathable": _bool(r.get("breathable"))}
        loco = _word(r.get("locomotion"), LOCOMOTIONS)
        turret = _bool(r.get("in_turret"))
        me = {"locomotion": loco, "role": _word(r.get("crew_role"), ROLES) if loco == "seated" else None,
              "turret": turret, "turret_lamp": _bool(r.get("turret_light_amplification")) if turret else None}
    out.update(flight=flight, assists=assists, systems=systems, weapons=weapons, vitals=vitals,
               surroundings=surroundings, me=me,
               stream={"sequence": _int(r.get("frame_sequence"), MAX_WHOLE),
                       "game_time_ms": _int(_path(other, ("header", "game_time_unix_ms")), MAX_WHOLE),
                       "last_event": None, "events": dict.fromkeys(EVENTS.values(), 0), "force_feedback": 0},
               cig=_cig_texts(sdk.get("fields")))
    if out.get("debug") is not None:
        out["debug"].update((key, _int(r.get(name), top) if kind == "int" else _ranged(r.get(name), top))
                            for key, name, kind, top in DEBUG_MORE)
    if out.get("game") is not None:
        mode = r.get("game_mode")
        out["game"]["mode"] = mode if isinstance(mode, str) and GAME_MODE_RE.fullmatch(mode) else None
    if "texts" in out:
        out["texts"].update(ship=_text_e(r.get("vehicle_entity"), "ship") if ship_shown else None,
                            maker=_text_e(r.get("vehicle_manufacturer"), "maker") if ship_shown else None,
                            preset=_text_e(r.get("weapon_preset"), "preset"))


def _text_e(v, key):
    """One of TEXT_CUTS_E's three, cut to its length; None for one that holds ID_RE (R-E4)."""
    text = _text(v, TEXT_CUTS_E[key])
    return text if text is None or not ID_RE.search(text) else None


def _weapons(r, items):
    """The model's `weapons`: the preset's number, the counts over every weapon of the list `items`, the
    first MAX_WEAPONS of them and the eight settings. A flag not in an item is False (proto3)."""
    items = [w for w in items if isinstance(w, dict)] if isinstance(items, list) else []
    index = _int(r.get("weapon_preset_index"), MAX_PRESET - 1)
    return {"preset": None if index is None else index + 1,
            "ready": sum(1 for w in items if w.get("ready_to_fire") is True), "total": len(items),
            "more": max(0, len(items) - MAX_WEAPONS),
            "list": [{"class": _weapon_class(w.get("name")), "powered": _bool(w.get("is_powered", False)),
                      "ready": _bool(w.get("ready_to_fire", False)),
                      "in_preset": _bool(w.get("contained_in_preset", False))} for w in items[:MAX_WEAPONS]],
            "settings": {n: _bool(r.get("wpn_" + n)) for n in WEAPON_SETTINGS}}


def _weapon_class(name):
    """A weapon's class from its name, or None (ENTITY_TAIL and ID_RE above): never the name itself."""
    cls = _class(ENTITY_TAIL.sub("", name)) if isinstance(name, str) else None
    return cls if cls is None or not ID_RE.search(cls) else None


def _cig_texts(fields):
    """CIG's formatted texts of CIG_IDS (R-B6): {id: text}, an id without one left out."""
    out = {}
    for fid in CIG_IDS:
        f = fields.get(fid) if isinstance(fields, dict) else None
        t = f.get("text") if isinstance(f, dict) else None
        if isinstance(t, str) and CIG_WORDS.fullmatch(t):
            out[fid] = t
    return out


# --------------------------------------------------------------------------- the warnings

def level(model, limit):
    """"bad", "warn" or None: what `limit` (a row of LIMITS) says of the model's reading now, with no
    memory, so a page's tone and the alert of one reading come from the one table (plan T1049 R-E9). None
    for a reading that is not there, and for a vital without a `max`. Pure."""
    v = _path(model, limit.of)
    if limit.kind == "lamp":
        return "bad" if isinstance(v, str) and v in MISSILE_LIT else None
    if limit.kind == "share":
        now, top = (v.get("now"), v.get("max")) if isinstance(v, dict) else (None, None)
        v = now / top * 100.0 if _number(now) and _number(top) and top > 0 else None
    elif limit.kind == "percent":
        v = v * 100.0 if _number(v) else None
    if not _number(v):
        return None
    for i, word in reversed(tuple(enumerate(LEVELS))):
        low, high = limit.low and limit.low[i], limit.high and limit.high[i]
        if (low is not None and v <= low + 1e-9) or (high is not None and v >= high - 1e-9):
            return word
    return None


class Warnings:
    """The warnings' memory over the samples in order (plan T1049 6.4, R-E8): `step(model)` once a sample.
    A reading past a limit for `on` samples in a row lights its warning, at the level it reads then; a
    lit one rises at once, and leaves a level once it has not reached it for `off` samples in a row (to
    the level under it while that holds, else out). A stale model or None clears every count. It keeps
    counts and levels, never a reading. Never raises for a model `clean()` made."""

    def __init__(self):
        self.clear()

    def clear(self):
        self._on = dict.fromkeys((lim.id for lim in LIMITS), 0)              # samples in a row past a limit
        self._off = {lim.id: [lim.off] * len(LEVELS) for lim in LIMITS}      # samples in a row under each level
        self._lit = dict.fromkeys((lim.id for lim in LIMITS), 0)             # 0 dark, 1 warn, 2 bad

    def step(self, model):
        """The lit warnings in LIMITS' order, `{"id", "level"}` each."""
        if not isinstance(model, dict) or model.get("stale") is not False:
            self.clear()
            return []
        out = []
        for lim in LIMITS:
            word = level(model, lim)
            now = LEVELS.index(word) + 1 if word is not None else 0
            off = self._off[lim.id] = [0 if now > i else n + 1 for i, n in enumerate(self._off[lim.id])]
            self._on[lim.id] = self._on[lim.id] + 1 if now else 0
            lit = self._lit[lim.id]
            if lit or self._on[lim.id] >= lim.on:
                lit = max(lit, now)
            while lit and off[lit - 1] >= lim.off:
                lit -= 1
            self._lit[lim.id] = lit
            if lit:
                out.append({"id": lim.id, "level": LEVELS[lit - 1]})
        return out


# --------------------------------------------------------------------------- the key ring

def shown(model, balance=False, qt=False, vtol=False, master=False):
    """The names of the readings the band shows for `model` (one `clean()` made), as the design's
    table counts them (stage M3): BAND always while the ship part is there; `balance_auec` while
    the balance is drawn; `fuel_quantum_frac` only while QT's row is drawn; `speed_mps` while the
    ship part's `jump` is False and, while it is not (True, or None: not known), JUMP_RULE's and
    JUMP_MARK's readings instead (the speed's dash comes from them; `views` draws the dash for a `jump`
    that is not False), or JUMP_FIELD alone when the stream said the jump (`jump_from` "stream", stage
    B2); `vtol`
    only while its row (under Gear) is drawn; the master part's names only while the MODE cell draws
    a master word: MASTER_FIELD when the ship part's `master_field` is True, else MASTER_RULE while
    MASTER_RULE_CHECKED is not True (read at each call; once it is, the rule's check stands for its
    word, and its readings count only where BAND draws them). NEVER_SHOWN never. With no ship part
    there is no band and no ring: nothing.

    `balance`, `qt`, `vtol` and `master` say what the view draws (`views.readouts`): the master
    part from the view's word, never the model's `master` (a ground vehicle's model still carries
    the rule's word: review T169). A stale model is the last fresh one marked stale, so it keeps
    its last shown set. A tuple in USED's order, each name once. Pure; never raises."""
    if not isinstance(model, dict) or not isinstance(model.get("ship"), dict):
        return ()
    sh = model["ship"]
    names = set(BAND)
    if balance is True:
        names.add("balance_auec")
    if qt is True:
        names.add("fuel_quantum_frac")
    if sh.get("jump") is not False:
        names.update((JUMP_FIELD,) if sh.get("jump_from") == "stream" else JUMP_RULE + JUMP_MARK)
    else:
        names.add("speed_mps")
    if vtol is True:
        names.add("vtol")
    if master is True:
        if sh.get("master_field") is True:
            names.update(MASTER_FIELD)
        elif MASTER_RULE_CHECKED is not True:
            names.update(MASTER_RULE)
    return tuple(n for n in USED if n in names)


def verified(names, operator=False):
    """Whether the key ring can go: every name of a shown set (`shown()`) is one the user has
    compared with the cockpit (telemetry_readings.VERIFIED), and, while the MODE cell draws the
    operator part, the user has checked the operator rule in a ship (operatormode.CHECKED). Both
    read at each call. The master part's own check (MASTER_RULE_CHECKED) is in `shown()`, which
    then counts no reading for the rule's word. Pure."""
    if operator is True and operatormode.CHECKED is not True:
        return False
    return all(n in telemetry_readings.VERIFIED for n in names)


def _word(v, table):
    """A state from a fixed set: the table's word for it (or the state itself for a tuple)."""
    if not isinstance(v, str) or v not in table:
        return None
    return table[v] if isinstance(table, dict) else v


def _int(v, hi):
    return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= hi else None


def _number(v):
    """A real number: an int of any size (never turned into a float, so 10**400 is just out of
    range) or a finite float. Not a bool."""
    if isinstance(v, bool):
        return False
    return isinstance(v, int) or (isinstance(v, float) and math.isfinite(v))


def _speed(v):
    return int(round(v)) if _number(v) and 0 <= v <= MAX_SPEED else None


def _fraction(v):
    """0.0 to 1.0, rounded to 4 places; a hair over 1 (the readings table's own tolerance) is
    1.0; anything else is None."""
    if not _number(v):
        return None
    if 1.0 < v <= 1.001:
        v = 1.0
    return round(float(v), 4) if 0.0 <= v <= 1.0 else None


def _tank(r, name):
    """A fuel tank's fraction (both tanks, T1054, the lead's ruling of Dec 19): 0 once rounded is an empty tank,
    with its 0 %, its red and its warning, only while the engines' power is on; with it off, or not known, 0 is
    "not known" and raises nothing, as 5.0 reads hydrogen at 0 in every frame with the engines off [seen
    2026-12-19, the capture]. The readings table has the same rule (`zero_unpowered`) for who reads them there."""
    v = _fraction(r.get(name))
    return None if v == 0 and r.get("power_engines") is not True else v


def _bool(v):
    return v if isinstance(v, bool) else None


def _ranged(v, hi):
    """A real number from 0 to `hi` as a float rounded to 0.1, else None (stage B)."""
    return round(float(v), 1) if _number(v) and 0 <= v <= hi else None


def _within(v, lo, hi, digits=1):
    """A real number from `lo` to `hi` as a float rounded to `digits` places, else None (stage EM)."""
    return round(float(v), digits) + 0.0 if _number(v) and lo <= v <= hi else None      # + 0.0: no "-0.0"


def _faces(v):
    """A shield face list: 1, 2 or 4 fractions (FACES), each as `_fraction`; any other count, or a
    face that is not one, is None for the whole list (stage B)."""
    if not isinstance(v, list) or len(v) not in FACES:
        return None
    faces = [_fraction(x) for x in v]
    return None if any(x is None for x in faces) else faces


def _cig_text(fields, fid):
    """CIG's formatted text of catalog field `fid` (R-B6), or None: a word of CIG_TEXT only."""
    f = fields.get(fid) if isinstance(fields, dict) else None
    t = f.get("text") if isinstance(f, dict) else None
    return t if isinstance(t, str) and CIG_TEXT.fullmatch(t) else None


def _text(v, cut):
    """A text the game sent (R-B3): through words.clean_text, spaces at its ends dropped, and one longer
    than `cut` characters cut to its first `cut - 1`, spaces at the end dropped, and "…"; None for a
    text that is not a string or is empty after that."""
    if not isinstance(v, str):
        return None
    v = clean_text(v).strip()
    if len(v) > cut:
        v = v[:cut - 1].rstrip() + "…"
    return v or None


def _path(node, steps):
    for s in steps:
        node = node.get(s) if isinstance(node, dict) else None
    return node


def _ends_in(ends_ms, now_ms):
    """Whole seconds from the frame's game time to a contract's end (both the server's clock, UTC ms),
    0 when it is past, None when either is not a whole number or the result passes MAX_ENDS_S."""
    if not all(isinstance(x, int) and not isinstance(x, bool) and x > 0 for x in (ends_ms, now_ms)):
        return None
    s = max(0, ends_ms - now_ms) // 1000
    return s if s <= MAX_ENDS_S else None


def _class(v):
    if isinstance(v, str) and len(v) <= MAX_CLASS and CLASS_RE.fullmatch(v):
        return v
    return None


def _key(v):
    """A vehicle's entity name as a comparison key only: a digest, so no text is kept."""
    if not isinstance(v, str):
        return None
    return hashlib.blake2b(v.encode("utf-8", "replace"), digest_size=16).digest()


def _age(v):
    return v if _number(v) and v >= 0 else None


def _port(v):
    return isinstance(v, int) and not isinstance(v, bool) and 0 < v < 65536


# --------------------------------------------------------------------------- the drive's mark

_NO_STAY = object()             # JumpMark's stay key while no vehicle's part is read


class JumpMark:
    """The drive's mark over one run of snapshots in order (JUMP_MARK and JUMP_EDGE_S above have the
    rule and how it is known; T761): the one place the rule lives. `Readouts` holds one and gives it
    every fresh snapshot, the stay's settle second included; the recording checker
    (`recordcheck.jump_spells`) walks a recording's readings through one. `follow()` takes a
    snapshot's readings with its vehicle's key, keeps the stay (a new key, or a snapshot not in a
    vehicle, starts it afresh) and says whether the spell of the rule it is in carries a mark;
    `new_stay()` also ends the stay (the stream lost); `step()` is the mark alone. It keeps no reading:
    the time of the last snapshot whose `esp` read True, two flags and vehicle comparison keys. Never
    raises for a dict of any readings and a number `t`."""

    def __init__(self):
        self._stay = _NO_STAY     # the stay's vehicle key (`follow`)
        self._esp_t = None        # the time of the last snapshot whose `esp` read True
        self._spell = None        # None: no spell of the rule; else whether the spell in hand has a mark
        self._esp_seen = False    # this stay has read `esp` as a flag (True or False)
        self._armed = None        # the key of the last marked spell's vehicle, until `esp` reads True

    def new_stay(self):
        """A vehicle's part begins or ends (another key, the seat left, the stream lost): the spell in
        hand ends and the stay's history goes. ESP's time and the armed vehicle stay."""
        self._spell, self._esp_seen, self._stay = None, False, _NO_STAY

    def follow(self, r, t, key=None):
        """`step()` within the stay: a snapshot not in a vehicle (`in_vehicle` not True) ends the stay,
        and one in a vehicle whose `key` is not the stay's starts a new one first. `key`: the vehicle's
        comparison key (`Readouts`: the entity's digest; a recording, which keeps no entity name: its
        class), None when not sent."""
        if r.get("in_vehicle") is not True:
            self.new_stay()
        elif key != self._stay:
            self.new_stay()
            self._stay = key
        return self.step(r, t, key)

    def step(self, r, t, key=None):
        """Whether the spell of the rule that the readings `r` (a snapshot's, at time `t` on the
        caller's clock) are in carries a mark: True, or False when `_jump(r)` reads False or the spell
        has none. `key`: the vehicle's comparison key (`_key`), or None (no third mark then). The mark
        is decided at the spell's first snapshot and kept to its end. Stage B2: a snapshot whose
        `qt_state` gives a word (`_qt_jump`) returns that word instead, its spell the frames between the
        word's changes; the rule's own spell, ESP's time and the armed vehicle are still followed on it,
        so the rule is right the moment the word goes."""
        stream_jump = _qt_jump(r)
        if _jump(r) is False:
            self._spell = None
        elif self._spell is None:
            g = r.get("g_safe")
            edge = self._esp_t is not None and t - self._esp_t <= JUMP_EDGE_S and g is not True
            fresh = not self._esp_seen and g is False
            again = key is not None and key == self._armed
            self._spell = edge or fresh or again
            if self._spell:
                self._armed = key
        esp = r.get("esp")
        if esp is True:
            self._esp_t, self._armed = t, None
        if isinstance(esp, bool):
            self._esp_seen = True
        return stream_jump if stream_jump is not None else self._spell is True


# --------------------------------------------------------------------------- the reader held

class Readouts:
    """One `telemetry_sdk.SdkReader` (CIG's bridge as a child process, started only while the gate is
    open), its gate, and the model it gives once a second.

    `reader` is for tests: anything with `start`, `stop`, `join`, `wake`, `set_port`, `latest`,
    `take_events`, `status` and `connected`. Without it an SdkReader is made here, with
    `allowed()` as its `game_running` and no default port, so it starts and connects nothing until
    `allow(True, port)` has given it a port.

    `sample()`, `allow()` and `nudge()` are called from the service's loop; `allowed()` from the
    reader's thread; `status()` from any thread. `model` is never changed in place, so a caller
    can hold it.

    `live_dir` (plan T981 stage A4) is the folder of the log the service follows (LIVE for the real
    service; never `config.default_live()`): the bridge reads the passphrase under it, and
    `game_side()` the game's switches (`telemetry_auth.read_switches`: no passphrase in this process,
    R-P7). Without it (None) nothing of the game's side is read and `game_side()` gives None.

    `capture_file`: called at each start of the bridge for the file that run records the stream to
    (CIG's capture); None: no capture. `bridge`: keyword arguments added to the SdkReader's (tests: `program`, `build`, `manifest`, `popen`, `waiter`).
    `texts` (stage B1, the setting `telemetry.texts`, config.telemetry_texts): whether the model
    carries the game's texts (`texts`); anything but True leaves them out."""

    def __init__(self, live_dir=None, reader=None, clock=time.monotonic, capture_file=None, bridge=None,
                 texts=True, say=None):
        self._on = False
        self.texts = texts is True    # stage B1, `telemetry.texts`: False leaves the model's `texts` out
        self._port = None
        self._clock = clock
        self.model = None             # the last model handed out
        self.version = 0              # moves when the model handed out differs from the last
        self._fresh = None            # the last model made from a snapshot, for the stale hold
        self._since = None            # when the vehicle part was first seen (the clock's time)
        self._vehicle = None          # that vehicle's key (`_key`)
        self._vtol_moved = False      # the stream has shown this stay's VTOL word change (TM-19)
        self._vtol_word = None        # this stay's last VTOL word read past its settle second
        self._vtol_classes = {}       # the classes whose VTOL it has shown so, oldest first (kept for life)
        self._jumps = JumpMark()      # the drive's mark over the fresh snapshots (JUMP_MARK, T761)
        self._events = 0              # stream events taken (counted, not used)
        self._seat_entries = 0        # of them, ACTOR_ENTER_SEAT: the model's `seat_entries` (stage M1)
        self._event_counts = dict.fromkeys(EVENTS.values(), 0)     # of them, each kind (stage EM: `stream.events`)
        self._last_event = None       # the last kind's word; no time is kept
        self._ff_samples = 0          # samples whose snapshot held a force feedback part (R-E12)
        self._warnings = Warnings()   # the warnings' memory (stage EM)
        self._built_key = None        # bridge_built(): telemetry_sdk.files_key() of the last check that passed
        self._live_dir = live_dir
        if reader is None:
            reader = telemetry_sdk.SdkReader(live_dir, game_running=self.allowed, default_port=None,
                                             fields=True, capture_file=capture_file, say=say, **dict(bridge or {}))
        self._reader = reader

    # -- the reader's life -------------------------------------------------

    def start(self):
        self._reader.start()

    def stop(self):
        """Never blocks: the reader's thread ends within about a second (`join` waits)."""
        self._reader.stop()

    def join(self, timeout=None):
        return self._reader.join(timeout)

    # -- the gate ------------------------------------------------------------

    def allow(self, on, port=None):
        """The gate, set every turn. It opens only when `on` is True (the game runs and this
        session's log announced the stream) and a valid port is known (this call's or an earlier
        one's), so no announcement means no connection. Closed, the reader idles and connects
        to nothing, and `sample()` gives None. A valid `port` that differs goes to the reader."""
        new = _port(port) and port != self._port
        if new:
            self._port = port
        on = on is True and self._port is not None
        was = self._on
        self._on = on                 # before any wake, so a woken reader sees it
        if new:
            self._reader.set_port(port)
        if on and not was:
            self._reader.wake()

    def allowed(self):
        """The gate's value (from the reader's thread: one attribute, nothing more)."""
        return self._on

    def nudge(self):
        """Try to connect now (the log says the character spawned)."""
        self._reader.wake()

    # -- the model -----------------------------------------------------------

    def sample(self):
        """The model now, or None. Call once a second. Its `seat_entries` is the number of
        ACTOR_ENTER_SEAT events this object has taken from the stream, ever: a count only, so a
        caller (stage M2's operator mode) sees a seat entry as the number moving; the events
        themselves are never kept. Its `stream` has the same count for each kind of event, the last
        kind's word, and how many samples' snapshots held a force feedback part (CIG fills none yet: the
        first is the sign that it does). Its `warnings` are `Warnings`' over the samples."""
        events = self._reader.take_events()
        if isinstance(events, list):
            self._events += len(events)
            names = [e.get("name") for e in events if isinstance(e, dict)]
            self._seat_entries += sum(1 for n in names if n == SEAT_EVENT)
            for word in (_word(n, EVENTS) for n in names):
                if word is not None:
                    self._event_counts[word] += 1
                    self._last_event = word
        m, snap = None, None
        if self._on:
            snap, age = self._reader.latest()
            now = self._clock()
            if snap is not None:
                o = snap.get("other") if isinstance(snap, dict) else None
                if isinstance(o, dict) and "force_feedback" in o:
                    self._ff_samples += 1
                m = self._fresh = self._from(snap, _age(age) or 0.0, now)
            else:
                a = _age(age)
                if a is not None and a <= HOLD_S and self._fresh is not None:
                    m = dict(self._fresh, stale=True)
        if snap is None and m is None:      # no stream, the gate shut, or silent past HOLD_S
            self._fresh = None
            self._forget_vehicle()
        warnings = self._warnings.step(m)
        if m is not None:
            m = dict(m, seat_entries=self._seat_entries, warnings=warnings,
                     stream=dict(m["stream"], last_event=self._last_event, events=dict(self._event_counts),
                                 force_feedback=self._ff_samples))
        if m != self.model:
            self.model = m
            self.version += 1
        return self.model

    def readings(self):
        """Stage R3, the session recorder (T220's DESIGN.md §4.5): `(readings, vtol, other)` from the
        newest snapshot, all from the one `latest()`. `readings` is the snapshot's `readings` dict as the
        stream's reader holds it (the same object until a newer snapshot, so a caller can tell a new one
        by identity), or None: the gate shut, no snapshot, or one without readings. `vtol` is the
        snapshot's withheld `vtol` (T262's L1: the decoder files it under `withheld`, which the page
        never shows and the recording studies), or None when the snapshot has none or `readings` is
        None. `other` (T539 PLAN §5.7) is the snapshot's `other` tree (every field the table does not
        name), or None when it is not a dict or `readings` is None. Read only, never changed; the
        recorder's writer keeps only the design's names and shapes, and of `other` only numbers and
        flags. Nothing of this object moves, and a reader that raises gives (None, None, None)."""
        if not self._on:
            return None, None, None
        try:
            snap, _ = self._reader.latest()
        except Exception:                 # noqa: BLE001 - no readings rather than a fault in the loop's turn
            return None, None, None
        r = snap.get("readings") if isinstance(snap, dict) else None
        if not isinstance(r, dict):
            return None, None, None
        w = snap.get("withheld")
        o = snap.get("other")
        return r, (w.get("vtol") if isinstance(w, dict) else None), (o if isinstance(o, dict) else None)

    def _from(self, snap, age, now):
        r = snap.get("readings") if isinstance(snap, dict) else None
        r = r if isinstance(r, dict) else {}
        w = snap.get("withheld") if isinstance(snap, dict) else None
        w = w if isinstance(w, dict) else {}
        hide = False
        vtol_ok = False
        if r.get("in_vehicle") is True:
            key = _key(r.get("vehicle_entity"))
            if self._since is None or key != self._vehicle:
                self._since, self._vehicle, self._vtol_moved, self._vtol_word = now - age, key, False, None
            cls = _class(r.get("vehicle_class"))
            v = w.get("vtol") if "vtol" in w else r.get("vtol")
            hide = now - self._since < SETTLE_S
            if isinstance(v, str) and v in VTOL and not hide:     # a change within the stay (TM-19)
                if self._vtol_word is not None and v != self._vtol_word:
                    self._vtol_moved = True
                    self._remember_vtol(cls)
                self._vtol_word = v
            if self._vtol_moved and cls is not None and cls not in self._vtol_classes:
                self._remember_vtol(cls)      # a stay that moved, its class named only on a later message
            vtol_ok = self._vtol_moved or (cls is not None and cls in self._vtol_classes)
        else:
            self._forget_vehicle()
        try:
            # every fresh snapshot, hidden or not, at its own time (the clock's, less its age)
            mark = self._jumps.follow(r, now - age, self._vehicle)
            return _clean(snap, SHOW_VTOL and vtol_ok, hide, mark, sdk=self._sdk_inputs())
        except Exception:                  # noqa: BLE001 - as clean()
            return None

    def _sdk_inputs(self):
        """Stage B1: `_clean`'s `sdk`. A reader whose `contract()` or `fields()` raises gives None
        for that one."""
        out = {"texts": self.texts, "contract": None, "fields": None}
        try:
            out["contract"] = self._reader.contract()
        except Exception:                  # noqa: BLE001 - a missing part, never a fault in the turn
            pass
        try:
            out["fields"] = self._reader.fields()
        except Exception:                  # noqa: BLE001 - as above
            pass
        return out

    def _remember_vtol(self, cls):
        """Remember `cls` (a class `_class` passed, or None: nothing) as one whose VTOL has moved, as
        the newest; past MAX_VTOL_CLASSES the oldest goes (MAX_VTOL_CLASSES above has the rule)."""
        if cls is None:
            return
        self._vtol_classes.pop(cls, None)
        self._vtol_classes[cls] = True
        while len(self._vtol_classes) > MAX_VTOL_CLASSES:
            del self._vtol_classes[next(iter(self._vtol_classes))]

    def _forget_vehicle(self):
        """The vehicle's part is gone (the seat left, the stream lost): its key, its settle second,
        its own VTOL flag and its last VTOL word go, and the jump mark's stay (`JumpMark.new_stay`);
        the classes remembered stay (MAX_VTOL_CLASSES above)."""
        self._since, self._vehicle, self._vtol_moved, self._vtol_word = None, None, False, None
        self._jumps.new_stay()

    # -- the game's side (5.0) ----------------------------------------------

    def game_side(self):
        """The game's side of 5.0's telemetry for the service's gate (plan T981 5.6 b), read now
        from the game's files: None when this object was made without `live_dir`, else a dict of
        fixed words and numbers only: the switches (`enabled`, `port`, `external`, `triggers`,
        `debug`, `profile`; `telemetry_auth.read_switches`, which keeps nothing of the passphrase
        beside them) and `built`, whether the bridge may run (`bridge_built`). A read that fails
        gives every switch None. It reads a few small files: the service calls it at most every 5 s,
        only while the game runs and the gate is shut."""
        if self._live_dir is None:
            return None
        side = telemetry_auth.read_switches(self._live_dir)
        return {"enabled": side.enabled, "port": side.port, "external": side.external,
                "triggers": side.triggers, "debug": side.debug, "profile": side.profile,
                "built": self.bridge_built()}

    def bridge_built(self):
        """Whether the bridge's program passes its check (`telemetry_sdk.check_program`: built, its
        hash, its pin). A pass holds while the program, build.json and the manifest stand as they were
        (`telemetry_sdk.files_key`, as the reader's own check does); a failure is not kept, so a file
        that was locked for a moment does not shut the gate for the service's life (review T1057, F2)."""
        r = self._reader
        try:
            files = (r.program, r.build_file, r.manifest_file)
        except AttributeError:            # a stand-in reader
            return False
        key = telemetry_sdk.files_key(*files)
        if key is None:
            self._built_key = None
            return False
        if key != self._built_key:
            try:
                ok = telemetry_sdk.check_program(*files) is None
            except Exception:             # noqa: BLE001 - not known to pass: not built
                ok = False
            self._built_key = key if ok else None
        return self._built_key is not None

    # -- the bridge (plan T1009) ---------------------------------------------

    def bridge_status(self):
        """The SdkReader's own status: its counters and fixed words."""
        st = self._reader.status()
        return dict(st) if isinstance(st, dict) else None

    def contract(self):
        """Stage B: the bridge's contract (`SdkReader.contract()`)."""
        return self._reader.contract()

    def fields(self):
        """Stage B: the bridge's catalog fields (`SdkReader.fields()`)."""
        return self._reader.fields()

    # -- status --------------------------------------------------------------

    def status(self):
        """The reader's own status (counters and states, no reading and no text the game sent)
        and the gate, the seat word, whether a ship part is shown, the version and the events
        taken. Never a reading value: no balance, speed or class."""
        st = self._reader.status()
        out = dict(st) if isinstance(st, dict) else {}
        m = self.model
        out.update(allowed=self._on, seat=m["seat"] if m else None,
                   ship_shown=bool(m and m["ship"]), stale=bool(m and m["stale"]),
                   version=self.version, events_seen=self._events)
        out["telemetry_source"] = "sdk"   # the one reader there is (the key stays from when there were two)
        out["bridge"] = st if isinstance(st, dict) else None     # plan T1009 4.3: the SdkReader's own keys, nested
        return out
