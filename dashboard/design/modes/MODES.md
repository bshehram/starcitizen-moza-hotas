# The mode indicator, closing with the launcher, and the missing QT gauge

A design for Workers to build, from the user's verdict on stage 5 ("Done, with changes I want",
2026-12-02, after the 8:00 AM session). Written 2026-12-02 from 8:29 AM by the Architect of queue
task T164, for build 4.10.201.48085 (change 13220821). Nothing here is built. **No layout in this
file has been rendered:** the widths below are estimates from the measured band (`../../CLAUDE.md`,
"Measured (the ship band, stage 6b-D)"), and stage M3 measures and captures them before anything is
committed.

How each fact is known: **[game]** read from the installed game's files; **[seen]** read from a log,
a recording or a file on this PC, with the date; **[ref]** from documentation or a community source,
named; **[verify]** my reasoning or an open point. Decisions marked *mine* are open to change.
"The user" quotes are from the brief of T164.

## What it is for, and what it is not

1. **A mode indicator.** "one thing that is missing is an indicator of what Mode i am in, meaning
   SCM/GUN or SCM/MSL or NAV/GUn or NAV/SCN or FRACTURE or EXTRACT for example if im on mining or
   SALVAGE if im in salvcaginmg mode". The master mode (SCM or NAV) with the operator mode (guns,
   missile, scan, mining with the laser's fracture or extract, salvage), read at a glance.
2. **Close with the launcher.** "SC Dashboard should exit when RSI Launcher exits only at that
   time": one close at the moment the RSI Launcher exits, not a rule that keeps the dashboard shut
   while the launcher is absent.
3. **The QT gauge.** "i did not see gauge for QT" (the Golem OX, a jump from MIC-L1 to New Babbage,
   8:08 to 8:10:50 AM). Why it stayed hidden.

Not in it: anything that writes to the game, reads its memory or screen, or sends it input
(`../../BUILD-HISTORY.md` §17); a view switch driven by the mode (a suggestion at the end).

## Where it stands

**On `main` (2026-12-02), each built, reviewed and confirmed:** M1 SCM/NAV in the model (`0786c57`,
review T169), L1 the window closed when the launcher exits (`bf81771`, T170; on in the live
config), M2 the operator tracker and rig reader (`5f0e1d5`, T175; `rig_input` off until an HID
backend, task T174, replaces winmm's 2 to 4.5 % of a core), LW the launcher's window closed after a
quit (`a669406`, T176; on in the live config). **Left:** M3, the band's MODE cell and the key-ring
rule: built (T173) and reworked to design AB of `MODE-CELL.md` (2026-12-02, about 6:30 PM: Flight a
row under MODE, VTOL a row under Gear; every state measured 1 line at 1920 and 2 at 1080, the longest
included, every MODE word, equal to T177's AB mockup), reviewed (T187), fixed and confirmed; on main
(2026-12-02, about 8 PM); and the HID reader ([`HID.md`](HID.md), reviewed by T182): its stage H1 built in a
worktree (T174's build, 2026-12-02; reviewed by T188, fixed and confirmed the same evening, on main (about 8:15 PM); the hands-on
check done with the user; `rig_input` switched on in the live config on 2026-12-02 about 9:20 PM, once H1 and H2 were on `main`, the user's
word), then H2, a press made while another window is in front shown as unknown (HID.md §6, the
user's "Show unknown"): built in the worktree `H2` (T189, 2026-12-02 evening), not yet reviewed. The
design below was reviewed by T166 before the builds. The three findings are complete as far as the code,
the stream's layout, two recordings and the logs can show without the game. The user's five
answers (2026-12-02, about 8:55 AM) are in "Decided" below and the body follows them; the options
not taken are in "Considered and rejected". Five stages (M1, M2, M3, L1, LW) have Worker briefs in
the T164 notes (`.claude/scbot/notes/T164/briefs/`, git-ignored). Stage LW: built (T172), reviewed
(T176: "commit after named fixes") and fixed in its worktree; seen working at two real quits on
2026-12-02 (7:09 and 7:48 PM); L1's timing cut to 5 to 10 s by T191. Its
post rule follows the lead's direction after T172's probe of the real launcher (§3b). The MODE
cell's two rules were checked in a ship on 2026-12-03, with the mode knob and the NAV key, the
missile toggle not settled: at some point in many knob and toggle presses the cell did not reflect
the game, the case not pinned down (§2, "Checked in a ship"; T209, T216).

## Decided (2026-12-02, about 8:55 AM)

Asked by the lead, each answer the recommendation; Q5 decided by the lead.

| # | Question | Answer |
| --- | --- | --- |
| Q1 | Where the operator part comes from | The rig's controls: the MTQ knob and the two toggles, read-only, shown only after a press in the current seat, cleared at a seat change, marked not yet checked (the user) |
| Q2 | Where the indicator sits | The ship band's first cell (the user) |
| Q3 | Which window the launcher closes | Only the window the service opened (the user). **Replaced** on Dec 7 for the launcher's close by DECISIONS TL-13: the dashboard's window whoever opened it (the user: "Yes, always close") |
| Q4 | The launcher exits while the game runs | Keep the window; close it as soon as the game exits (the user) |
| Q5 | The QT row on 4.10 | Keep it as built (the lead) |
| Q7 (by about 12:35 PM, Dec 2) | The laser's fracture or extract rests on an assumed start state (review T166, finding 2) | "MINING until checked": in Mining the cell shows `MINING`; the fracture and extract tracking is built behind a flag (`operatormode.LASER_TRACKING`, False) that is switched on only after the user reports the game's start state from a Golem session (the user) |
| Q6 (about 9:01 AM) | The launcher pops back to the front about a second after a quit, with the focus on Launch, so a stray spacebar starts the game again | The dashboard closes the launcher's main window, the polite way (`WM_CLOSE`, as a click on its X), once, right after a quit it read in the game's log; and the user sets the launcher's Window Behavior to quit when its window is closed, so the launcher exits and L1 then closes the dashboard's own window (the user, the lead's recommendation; §3b, stage LW). Its cost: every quit closes the launcher, a quit meant to relaunch too. After review T166 (finding 1, the lead): the post waits until the launcher's window is the foreground window and the game has been gone 1 s; the setting ships off in code and the lead turns it on in the live config after review |

Added with the answers, from stage 5's results (T163): the band's key ring follows the readings the
band shows, not every reading the model is made from (§2, "The key ring"; stage M3).

## 1. Sources for the mode, ranked

### What the game gives in this build

- **The stream's layout has no master mode and no operator mode** **[game]**. The layout the service
  caches, `dashboard/data/telemetry/schema.json`, was read from `Bin64\StarCitizen.exe`; its key
  (size 175,570,944 bytes, modified time) equals the program file's today, so the 8:00 AM session
  ran the very build the layout and both recordings came from **[seen 2026-12-02]**. Its 28 messages
  hold no mode, mining or salvage field (the decoded text is in the T164 notes,
  `.claude/scbot/notes/T164/schema_4.10.txt`, git-ignored). The memory note's "no field for master
  mode" stands, confirmed. `telemetry_readings.TABLE` already lists `vehicle.state.master_mode.mode`
  (NAVIGATION, SCM or STEALTH) as a 5.0 field, compiled away on 4.10 **[ref: CSR's 5.0 test-build
  layout]**; no operator mode is listed for 5.0 either.
- **The log has no mode marker** **[seen 2026-12-02]**: no line with MasterMode, SCM, NAV mode,
  OperatorMode, Mining laser, Fracture, Extraction or Scanning in today's `Game.log` or any of the 34
  files in `logbackups\` (Nov 27 evening to Dec 1). "Salvage" lines are
  `<SetSalvageRepairAmmoCount_NoTarget>`, not a mode. The quantum lines are route and arrival
  markers (`<Calculate Route>`, `<Quantum Drive Arrived ...>`).
- **But the stream shows the master mode indirectly** **[seen 2026-11-27, recording 1, the Golem;
  ref: CSR NOTES.md, "NAV mode shows as shld OFF with qdrv NOMINAL"]**. In
  `capture-20261128-013116.sctlm` (the change points are in the T164 notes, `capdiff.txt`):

  | Time | Change | Reading |
  | --- | --- | --- |
  | 190.7 s | seated; `qdrv` OFF, `shld` OFF, `thr` OFF, power plant on, engines not yet | powered, not flight ready |
  | 207.5 to 212.5 s | `thr`, `shld`, `wpn` come on; shield generators and emitters on; engines on | flight ready, SCM |
  | 230.94 s | `qdrv` OFF to NOMINAL and `shld` NOMINAL to OFF; shield power off 0.17 s later | SCM to NAV |
  | 281.4 to 428.9 s | the jump (speed limiter on, ESP off); `qdrv` stays NOMINAL | NAV, in a jump |
  | 433.26 s | `qdrv` NOMINAL to OFF; `shld` OFF to MAJOR_ON (booting) to NOMINAL; shield power back | NAV to SCM |

  Recording 2 starts seated in SCM: `qdrv` OFF, `shld` NOMINAL. The weapons' `is_powered` and
  `ready_to_fire` stayed on through NAV, so they do not tell the modes apart; `ifcs_cruise_mode`
  and `advanced_hud_enabled_*` never moved.

### Ranked

| What | Best source | How known | Reliability |
| --- | --- | --- | --- |
| Master mode (SCM / NAV) | The stream's `annunciators.qdrv`, with `shld` and the shield power flags as a check | the fields [game]; the pattern [seen once, one ship] and [ref: CSR] | Good, inferred: one ship, one recording. A 5.0 `master_mode` field would replace it. |
| Operator mode (guns, missile, scan, mining, salvage) | None in the game. Only the rig's own inputs: the MTQ knob's detents (`js2_button17` to `21`) and the missile toggle (`js1_button4`) | the bindings (root `CLAUDE.md` §4) | An inference that is wrong in known cases (below). |
| Fracture / extract | None in the game. Only the rocker center's presses in Mining (`js1_button24`) | the binding (§4, *Mining*) | An inference that needs the start state [verify]. |
| Salvage | As the operator mode (knob detent 5) | as above | As above. |

**What an input-based operator mode gets wrong, and what T218 does about it** (T216's diagnosis,
`.claude/scbot/notes/T216/DIAGNOSIS.md`): each seat has a list of operator modes per master mode,
with a default for each [game: `OperatorModeAvailabilityParams`, carried in `reference/ships.json`
since T218: the table's `operator_records`, and per ship class its pilot seat's record in
`operator_modes`]; a master switch changes the operator mode; a request for a mode the list lacks
does nothing. The rule (stage M2, rewritten by T218 and its fix round T252) uses the pilot seat's
lists and the stream's master word, and where the game's files do not settle the game's answer it
shows "?", never a guess (the user's rule, 2026-12-03). The game can still change the mode without
the rig (a seat entry, a keyboard key); the knob's resting position is not a press the game
received. An operator mode is shown only after a press this seat has seen, and dropped at every
seat change.

### The operator part comes from the rig (Q1)

A new reader in the service reads the stick and throttle through Windows' joystick functions:
read-only, shared, nothing sent to a device (stage M2). It bends VW-5 ("a gap rather than a
guess"): it is a guess with a stated rule, shown under the band's "not yet checked" ring until the
user confirms it in a ship. Confirmed on 2026-12-03 with the mode knob (§2, "Checked in a ship"); the
missile toggle not settled (at some point in many knob and toggle presses the cell did not reflect
the game [user]; task T216).

## 2. The indicator

- **Where (Q2, decided):** the ship band's first cell, before H2, labeled `MODE`: the band is the
  ship's state while seated, and its master part comes from the same stream. Words are
  drawn upper case by the stylesheet, at the band's sizes (nothing under 18 px; no new token).
- **Wording** (the user's own forms; *mine*: a slash with no spaces, as they wrote it):

  | State | Value |
  | --- | --- |
  | SCM or NAV, and guns, missile or scan | `SCM/GUN`, `SCM/MSL`, `SCM/SCN`, `NAV/GUN`, `NAV/MSL`, `NAV/SCN` |
  | Mining | `MINING` (Q7: until the user has reported the laser's start state; the master part left out, as in the user's examples) |
  | Mining, once `LASER_TRACKING` is switched on after that report | `FRACTURE`, `EXTRACT` |
  | Salvage | `SALVAGE` |
  | Master known, operator not (after a seat change, before a press) | `SCM`, `NAV` |
  | Operator known, master not (not flight ready; a stream gone stale keeps its last master word, dimmed, as "Marks" says) | `GUN`, `MSL`, `SCN` |
  | Neither | the band's dimmed dash |
  | NAV's quantum mode (the user's choice, 2026-12-03); since 2026-12-09, `KEEP_ON_SWITCH` settled False ("The open points" below), every switch into NAV in a fleet seat reads it; until then every switch into NAV read `NAV/?` | `NAV/QTM` |
  | A press or a master switch whose result the game's files do not settle (T218) | `SCM/?`, `NAV/?`; `?` with no master word |

  Both unknown forms stay (the user, 2026-12-04, about 10:45 AM): the master alone (`SCM`, `NAV`)
  means nothing has been pressed since the seat entry; `SCM/?` and `NAV/?` mean the operator was
  known and an event the files do not settle followed.

- **Marks:** no tone (a mode is never a fault). Stale: dimmed with the band. Until the user had
  checked it in a ship, the band's key ring ("Not yet checked in a ship") stayed for it, by the rule
  below; since 2026-12-03 it does not (below, "Checked in a ship").
- **The key ring follows what the band shows** (stage M3; from T163's finding on stage 5's results).
  Today `verified` is all or nothing over `readouts.USED`, which holds readings the band never shows
  (the seat and class readings, the jump rule) and QT, which never shows on 4.10; so the ring stays
  though every shown cell but MAIN has been checked. The rule the 6b-C brief stated is "the ring goes
  when all the shown ones are in". As designed here (*mine*, open to change): `verified` is true when
  every name in **the shown set** is checked, the shown set being made per model as follows.

  | Drawn | Counts these names | When |
  | --- | --- | --- |
  | The balance (strip) | `balance_auec` | the band is drawn and `balance` is not null |
  | H2 | `fuel_hydrogen_frac` | always with the band |
  | QT's row | `fuel_quantum_frac` | only while `qt_fuel` is not null (the row is drawn) |
  | Speed | `speed_mps` | only while `jump` is false |
  | Speed's dash in a jump | `readouts.JUMP_RULE` (`speed_limiter`, `esp`, `warn_qdrv`, `power_engines`, `power_shield_generators`, `power_shield_emitters`) | only while `jump` is not false (true, or null: not known; the dash comes from them); `speed_mps` not counted then |
  | Gear, Flight, Lights, LAMP | `gear`, `coupled`, `lights_on`, `light_amplification` | always with the band |
  | VTOL | `vtol` | only while the VTOL row (under Gear, since M3's rework) is drawn |
  | Pwr's four lamps | `power_powerplants`, `power_weapons`, `power_engines`, `power_shield_generators`, `power_shield_emitters` | always with the band |
  | Decoy, Noise | `decoys`, `noise` | always with the band |
  | MODE, master part | what the rule reads: `warn_qdrv`, `power_shield_generators`, `power_shield_emitters`, `power_engines`, `power_powerplants`, while the rule is not yet checked; since it is (`readouts.MASTER_RULE_CHECKED`, True from 2026-12-03, T209), none: the rule's own check stands for its word; with a 5.0 `master_mode` reading, that name alone, checked or not | while the master part is shown |
  | MODE, operator part | the rig's own check, `operatormode.CHECKED` (False until the user confirmed; True from 2026-12-03, T209) | while the operator part is shown |

  Never counted: `locomotion`, `in_vehicle`, `crew_role` and `vehicle_class`, which choose whether
  the band is drawn and which ship the strip names but show no value of their own (*mine*: the strip's
  ship name follows the class; a wrong class shows as a wrong name, which the user would see). The
  key's other state ("No new readings") is unchanged. With today's `VERIFIED` and both rules
  checked in a ship (since 2026-12-03: "Checked in a ship" below) the ring stays only for MAIN
  (`power_powerplants`), and for QT, the jump rule or 5.0's `master_mode` while they are drawn; from
  M3 to then it stayed for MAIN and the MODE cell's readings too. `USED` stays as the list of every reading the model is made from, for its comment and the
  tests that pin `USED` minus `VERIFIED`.
- **Checked in a ship** (2026-12-03, T209; the user's flight from 7:41 AM, 30 min, in the Golem on
  Daymar, the rig's reader on for the first time): "when i switched modes the dashboard updated",
  and, asked which switches, the mode knob and the NAV key (relayed by the lead). So
  `operatormode.CHECKED` is True, and a new flag beside the master rule,
  `readouts.MASTER_RULE_CHECKED`, is True: a master word the rule made counts as one checked thing,
  its word, and the shown set takes none of the rule's readings for it. *Mine*, the narrowest honest
  reading of the report: it checks the rule's output, not each reading on its own, so no name went
  into `VERIFIED` (`warn_qdrv` is drawn nowhere else; MAIN is still unchecked as a lamp, and the
  SHD lamp going off in NAV is still an open check), and 5.0's own `master_mode` reading still
  counts, unchecked. With today's
  `VERIFIED` the ring stays only for MAIN, in every ship. Not covered by the report: which of the
  knob's detents were turned; the missile toggle's GUN / MSL flip (`js1_button4`), which
  `CHECKED` covers too, since it gates the whole operator part (a split by the press that set the
  mode would be narrower: proposed in T209's report, not built); the master word in other ships, in
  a quantum jump and in a ground vehicle. **Beside it, from later that morning:** during many
  combinations of knob and stick-toggle presses, at some point the MODE cell did not reflect the
  game (the user, about 11:22 AM: "there was some strangeness with the SC Dashboard when selecting
  the mode selector and switching with the knob vs the button missile/gun on the stick - the SC
  Dashboard was not showing the correct change i think only after a refresh of redoing the button
  action", then "honestly i am not exactly sure" and "i did alot of combos of button presses and i
  just noticed that at some point the SC dashboard did not reflect correctly"). The case is not
  pinned down (their closest guess when asked: the toggle with the knob on Scan or Mining); under
  investigation, task T216. `operatormode.TOGGLE_REPORTED` stays False.
- **The master rule** (stage M1; [verify] beyond the Golem, where on 2026-12-03 "the dashboard
  updated" as the user switched with the NAV key; amended after review T166, finding 5),
  only while `ship` is drawn: `qdrv` OFF with any of shield generators, shield emitters or engines
  on: **SCM**. `qdrv` lit (any state but OFF or UNSPECIFIED) with both shield power flags off:
  **NAV** (shields are offline in NAV, root `CLAUDE.md` §4), if the engines or the power plant are
  on (review T169, finding 5: "lit, nothing powered" is unknown). `qdrv` lit with a shield flag on (a
  quantum-drive warning in SCM, say), and everything else (all off, power plant only, the message
  missing): unknown. A ground vehicle's class (`reference/ships.json` `kind: "ground vehicle"`) is
  always unknown: it has no master mode (review T169, finding 1). Recording 1 reads the same under
  this rule but for 0.17 s at SCM to NAV (231.03 to 231.20 s on the capture's clock), when the light
  is lit before the shield power is off: unknown then, so one sample may show the dash. A 5.0
  `master_mode` reading (`vehicle.state.master_mode.mode` in CSR's 5.0 layout [ref]; the name must
  be read from 5.0's own layout) decides alone for a snapshot that carries it: NAVIGATION is NAV,
  SCM is SCM, any other value (STEALTH) unknown, never the rule's guess; a snapshot without it falls
  back to the rule (review T169, finding 2).
- **The operator rule** (stage M2; master- and seat-aware since T218 and its fix round T252,
  `scdash/operatormode.py`'s docstring has every event): the model is the operator (None, a word, or
  "?"), the laser, the last master word the service handed, and a set of *worlds*: one per value of
  each open point (below), per seat record the rule follows, and per master while the master is not
  known since the last reset. Each event is worked out in every world; the cell shows a word only
  when every world gives it, else "?" (None while nothing has been seen since the reset).
  - A knob detent X: X if the seat's list for the master has it, else no change [game: the list;
    the program's "Unable to transition to %s operator mode"].
  - The toggle (`js1_button4`): no change if the list lacks Missile (the Salvation's seat has none);
    GUN to MSL; MSL back to the master's default or to the mode before Missile; from SCN, MINE, SALV
    or QTM "?".
  - A master switch (from the stream's master word, handed before the turn's presses; a word going
    to None and back is no switch): the operator kept if the new master's list has it, else the new
    master's default (QTM in NAV, GUN in SCM) or, back in SCM, the mode SCM had before NAV. The first
    word after a reset is no switch: the presses made before it are read in that master (taken to
    hold since them), so knob 17 then SCM is GUN, and with no list knob 18 then NAV is "?", never
    NAV/MSL (review T235 finding 1).
  - The seat's record not known (a seat not the pilot's, no seat reported, a class the table lacks
    or has no record for): the rule follows every distinct record of the table (12 of the 14 records;
    two pairs have the same lists) and shows a word only when every record gives it (the lead's
    decision under the user's rule that unknown shows "?", 2026-12-04). So knob 19 (Scanning, in every
    record) reads SCN, while knob 20 or 21 reads "?". With no table at all, the rule before T218,
    but GUN and MSL are "?" after a switch and in NAV.
  - Unknown again (None) at a seat entry (the readouts model's seat or ship class changing, or an
    `ACTOR_ENTER_SEAT` stream event), leaving the seat, and the game process gone; a press made
    outside the game makes the operator None but keeps the master word.
  - `js1_button24` in MINE turns the laser word over behind `operatormode.LASER_TRACKING` (False
    until the user's report, Q7), from the start state the user reports, as before.
  - Unchanged from M2: a baseline is taken at the reader's first read and at every reacquire of a
    device (a USB drop and reconnect; review T166, finding 4): buttons held then are never presses.
    Nothing of it is stored or logged (TM-5's rule for readings). `operatormode.CHECKED` True (since
    2026-12-03, "Checked in a ship" above) means the user has checked the rule in a ship, not that
    every value is right.
- **The open points**, each a constant in `operatormode.py`, None (open) until the session recorder
  and the user's captures settle it [verify each]. T218 was built without the in-game test, with "?"
  where the files leave the game open (the user, 2026-12-03, about 11:57 AM). Four are open;
  `KEEP_ON_SWITCH` is settled (2026-12-09, its row).

  | Constant | The question (T216 test step) | Settled by |
  | --- | --- | --- |
  | `LIST` | which of the record's two arrays the game uses: `masterModes` (agrees with CIG's Master Modes guide [ref]) or `operatorModeByMasterMode` (its NAV list adds GUN and MSL, lacks FLT) (step 8) | a knob 1 or 2, or the toggle, in NAV, with the HUD captured |
  | `KEEP_ON_SWITCH` | does a mode the new master allows stay on a master switch (step 9) | **Settled False on 2026-12-09** (task T507, the lead's ruling on the user's request that morning to remove the "?"; `DECISIONS.md` TM-20): the user's Game Bar capture of 2026-12-09, 8:26 AM, shows the Golem OX's HUD at "NAV QT" with a quantum target set while the band read `NAV/?` [seen]; their word of 2026-12-08, about 6:02 PM, "regular NAV QT mode" in the Liberator after a seat entry and the NAV key [told]; the game shows its QT ENGAGE hint only in the quantum operator mode [game: display conditions]. Not seen: a switch from SCN or MINE before any quantum target or engage, the test this row first named (a QT seen during a jump alone does not settle it: T448) [verify] |
  | `TOGGLE_BACK` | the toggle from Missile goes to the default or to the mode before (steps 3, 5) | knob Scan, knob Missile, toggle, captured |
  | `SCM_RETURN` | back in SCM: the default or the mode before NAV (step 10) | knob Missile, NAV, SCM, captured |
  | `TOGGLE_ENTERS` | the toggle from Scan, Mining or Salvage enters Missile (steps 2, 4) | knob Scan, toggle, captured |

  With all five open the everyday paths kept their word: GUN, toggle, toggle gave MSL then GUN; GUN,
  NAV, SCM gave "NAV/?" then "SCM/GUN" (GUN in every world). Every switch into NAV read "NAV/?",
  from GUN, MSL, SCN or MINE, while `LIST` and `KEEP_ON_SWITCH` were open (review T235 note 5).
  Since 2026-12-09, `KEEP_ON_SWITCH` False, every switch into NAV in a fleet seat reads "NAV/QTM",
  from a seat entry with no press seen or from any SCM mode, under either `LIST`: both arrays give
  NAV the default QTM in the CombatSeat, SalvageSeat_Missiles and DRAK_Golem_MiningSeat records. So
  GUN, NAV, SCM gives "NAV/QTM" then "SCM/GUN". A seat whose record the table does not know can
  still read "NAV/?" (the table's CombatSeat_Missiles_Only record gives NAV the default MSL in its
  second array, and GravLev GUN). `LIST` still decides a knob detent 17 or 18 and the toggle in
  NAV, and `SCM_RETURN` a switch back to SCM.
- **Fit** [inferred before M3; since measured, and the cell redesigned as AB, VTOL a row under Gear:
  `MODE-CELL.md`; this estimate is kept as history]: the VTOL cell with its short word, and a speed four
  digits longer, added 138 px to the band (measured), so `SCM/GUN` is perhaps 150 to 190 px. At 1920 wide, ships without VTOL stay
  on one line (1,629 + ~170 of 1,880) and VTOL ships' everyday states (1,767 to 1,863) take two
  lines, with cells on both (TM-8 lets the band wrap). At 1080 wide (the side monitor's portrait),
  typical values stay at two lines and the longest at three.

## 3. Closing with the launcher

**Facts.**
- The launcher is an Electron program: seven processes named `RSI Launcher.exe` at 8:33 AM
  **[seen 2026-12-02]**, installed as electron-builder lays a program out (`Uninstall RSI
  Launcher.exe`, `resources\`), with an updater folder holding `installer.exe` under
  `%LOCALAPPDATA%\rsilauncher-updater\` **[seen]**, which is electron-updater's way **[ref: not
  read here; verify]**: an update quits the launcher, runs the installer and starts it again.
- Its log, `%APPDATA%\rsilauncher\logs\log.log` **[seen 2026-12-02]**: started 8:00:14, closed
  ("FORCE app to close") at 8:00:33 and was back 3.4 s later, launched the game at 8:00:48; saw the
  game exit at 8:25:56 and deleted its login data at 8:30:56; still running at 8:33. Every close
  writes "Removing all remaining login data" and "FORCE app to close" (also 5:38 AM today and 7:57
  PM on Dec 1). So **the launcher can vanish and come back within seconds**, before the game.
- Whether closing the launcher's window quits it or leaves it in the tray is not known [verify];
  the rule below counts processes, so a launcher in the tray is a running launcher.
- Today's window was the service's own: opened at 8:00:58 with the game, asked to close at 8:30:57,
  closed at 8:31:12 **[seen: data/service.log]**. The service owns only a window it started, in
  memory (WN-5; "the service never owns or closes one `open` started", `test_window_game.Race`).
  **Replaced** for the launcher's close by DECISIONS TL-13 (T452, Dec 7): it still owns only a window
  it started, and never closes one `open` started at the game's exit, but the launcher's exit closes
  the dashboard's window found by its profile folder, whoever started it (`Race` now says so).

**Design** (stage L1):
- **The setting:** `window.close_with_launcher`, true or false: false is the code's default (as
  `with_game` is "off": tests start stand-ins), true closes the window the service opened (Q3,
  decided: never a window opened by hand; **replaced** by DECISIONS TL-13, Dec 7: the dashboard's
  window whoever opened it). A value that is not a boolean is false with a note.
  `window.launcher_process`, default `"RSI Launcher.exe"`. The lead sets the live value to true
  after review.
- **Seeing it:** the same process-table snapshot as the game check (`process_check_seconds`, 10 s),
  by name, case-insensitive, no process opened; since T191, while the launcher has been seen and its
  exit is not taken, also a look for it alone between the game checks, at least every 5 s
  (`LAUNCHER_LOOK_SECONDS`), the same kind of snapshot. Under the tests' `SCDASH_TEST_NO_GAME` the name is
  fenced as the game's is (`fenced_game_name`), so no test sees the user's launcher.
- **The event, once** (**replaced** by DECISIONS TL-13, T452, Dec 7: the first look that finds none
  is the exit, and a wait on the launcher's processes makes that look as the last one ends, so a
  3.4 s restart is an exit when a look falls in it; the rest of this bullet is history): this
  service saw the launcher running at least once, then two looks in a row
  find none (`LAUNCHER_GONE_LOOKS` = 2), the second at least 5 s after the first
  (`LAUNCHER_GONE_SECONDS`), so 5 to 10 s after its last process ended; any absence under 5 s, like
  the 3.4 s restart, is ridden through. (It was 10 to 20 s, 10 s after the last look that found it,
  until the user asked on 2026-12-02 after the first real quit to cut it in half: T191.) The
  event fires once; a service started after the launcher closed sees none; a window opened by hand
  afterwards stays; the launcher started and quit again is a new event.
- **What it does** ("a window owned" **replaced** by DECISIONS TL-13, T452, Dec 7: the dashboard's
  window found by its profile folder, else the one owned)**:** with the game not running and a window
  owned, the close is due now, replacing a
  pending game-exit close. With the game running (Q4, decided): nothing then; the game's exit
  then closes the window at once instead of after `close_after_game_minutes`. The game coming back
  before that keeps the window, as today. A busy terminal holds
  it as it holds any close (TL-9; **replaced** on Dec 7 by the user's decision, DECISIONS TL-12,
  built by T447: the launcher's close is made with the terminal in use too). An opener still
  deciding: the close is set when it is done, as
  `_schedule_close(from_opener=True)` does. One log line (`window: the RSI Launcher has exited: ...`)
  and `status`'s `window.launcher` (`{"seen", "running", "exited"}`).

## 3b. Closing the launcher's window after a quit (Q6, stage LW)

**Facts.** The launcher's only window setting is "Window Behavior: This option will allow you to quit
the app when the window is closed." (default: hide to the tray), and it says "You can't exit the
application while the game is running." **[seen by the lead in the installed launcher's `app.asar`,
build of Nov 9]**; no setting stops it coming to the front. The game writes `<SystemQuit>` as its
last line, in the same millisecond **[seen: 2026-12-02 and 2026-12-01 logs]**; the launcher noticed
the game's exit 2.7 s after that line on 2026-12-02 **[seen: its log]**, and the user says it comes
back about a second after the quit. The reader polls the log once a second while the game runs.
T172's read-only probe of the real launcher (1:50 PM on 2026-12-02, the game not running) **[seen]**:
seven `RSI Launcher.exe` processes; one visible, unowned top-level window that is not a tool window,
class `Chrome_WidgetWin_1` (1040x908); hidden beside it a second `Chrome_WidgetWin_1` with
`NOACTIVATE | TOPMOST | LAYERED | TRANSPARENT` at the screen's bottom-right corner (a toast, by its
look), `Chrome_WidgetWin_0` tool windows, one hidden non-tool `Chrome_WidgetWin_0`, the tray's
`Electron_NotifyIconHostWindow`, owned IME windows, and message-only windows (not listed by
`EnumWindows`).

**A deliberate exception, exactly this wide.** Today the service's one message to another program is
`WM_CLOSE` to the window of a browser it started itself. Added: one `WM_CLOSE` to the RSI Launcher's
main window, once per quit the service read live in the log, and nothing else. Its own setting,
`window.close_launcher_after_quit` (true or false; the code's default false, so no test or stray
config can post to a real window; the live value true, the user's choice, set by the lead after
review). It shares `window.launcher_process` with L1.

**The design.**
- **The trigger:** a `Quit` event (`events.Quit`, `state.session["ended"]["how"] == "quit"`) of the
  session being followed, in live mode only (an explicit check of the service's mode), whose log
  time (UTC) is at most 10 s before the wall clock (`QUIT_FRESH_SECONDS`; never the replay's clock,
  review T166 finding 8): a catch-up after a restart, a replay and an old session never trigger. A
  crash writes no quit line, so nothing happens.
- **What it saw, at every real quit** (read-only, whatever the setting): at most 20 lines in
  `service.log`, one per change of what a look sees (time since the quit; game process present;
  the launcher's candidate windows counted; the main one visible, minimized, foreground), never a
  title. So the user's next quit shows the real timing before or after the post is switched on.
- **The watch:** a thread of its own (the main loop never waits on it), for at most
  `AFTER_QUIT_WATCH_SECONDS` (20) after the quit, a look every 0.25 s: one snapshot of the process
  table and one pass of `EnumWindows` (about 3 ms) [inferred from stage 2's 2.6 ms snapshot]. One
  watch at a time; a newer quit replaces it.
- **Post only when, in one look (amended after review T166, finding 1, and by the lead after T172's
  probe):** no process has the game's name, and none has for at least 1 s (the quitting one gone, none
  new); the foreground window (`GetForegroundWindow`) is a launcher main window and is not minimized: a
  launcher minimized, behind the game or in the tray never qualifies, so the one post is not spent
  before the pop-up. A launcher main window: top level, visible (`IsWindowVisible`), not owned
  (`GetWindow(GW_OWNER)` null), with none of `WS_EX_TOOLWINDOW`, `WS_EX_NOACTIVATE` or
  `WS_EX_TRANSPARENT` (the probe's toast has the last two, so it never counts even when it shows), of a
  class beginning `Chrome_WidgetWin_` **[seen: T172's probe]**, whose process, read again just before
  the post, has the launcher's name in a fresh snapshot. **The target is the foreground window itself:**
  other shown main windows of the launcher do not stop the post, since only the window in the front can
  take a stray key, and `GetForegroundWindow` names one window (the lead's direction after T172's probe;
  this text said "exactly one such window" before). Never by title; never this process, ids 0 or 4, or
  a process with the game's name. Electron's hidden windows (the tray's, message-only ones) are not
  visible or not enumerated, so they never count **[seen: T172's probe]**. Then `PostMessageW(WM_CLOSE)`
  once, one log line, and the watch ends.
- **No post, and why it is logged in one line:** no launcher main window in the front (the launcher in
  the tray that stays there, minimized, or behind another window); a game process appearing during the
  watch (the user started the game again): the watch ends at once; 20 s with the game still running.
- **Residual** [verify]: a Launch clicked in the quarter second between the window showing and the
  post (the launcher takes about 2 s from its launch line to the game's first line, 8:00:48 to
  8:00:50 on 2026-12-02 [seen]), so the game is not yet a process: the launcher gets the close while
  launching. Whether it then refuses, as it does while the game runs, is not known.
- **With the launcher's default Window Behavior** the close hides it to the tray: the hazard is gone,
  the launcher keeps running and L1 does nothing. With "quit on close" the launcher exits, and L1's
  two looks then close the dashboard's own window.

**The rule's wording and its test** (stage LW changes both, and nothing wider):
- `dashboard/CLAUDE.md`, "Stage 2" ("the one message it sends another program is the service's
  `WM_CLOSE` to the window it opened itself"): becomes two messages, the second "one `WM_CLOSE` to
  the RSI Launcher's main window after a game quit read in the log, with
  `window.close_launcher_after_quit` (stage LW)". The module map's `winutil.py` and `window.py` rows
  and `test_service.NothingEndsAProcess`'s docstring say the same.
- `NothingEndsAProcess`: `FORBIDDEN` keeps all it had (no `SendMessage`, `PostThreadMessage`, `WM_QUIT`,
  `DestroyWindow`, no ending of anything) and gains `SendInput`, `keybd_event` and
  `SetForegroundWindow` (review T176, F2; none is used), and the call scan matches any name beginning
  `PostMessage` (`PostMessageA` too). `test_the_one_posted_message_is_wm_close_in_close_windows` became
  `test_the_posted_messages_are_wm_close_in_two_functions`: `PostMessageW` is called in exactly two functions of `winutil.py`, `close_windows` and the
  new `close_launcher_window`, each with `_WM_CLOSE` as its message; `close_windows` is called only
  where it is today; `close_launcher_window` is called from exactly one place (the watch); no other
  module names `PostMessageW`. A new test: `close_launcher_window` refuses a name equal to the
  game's; with two shown it posts only to the one in the front, and nothing with neither; it posts to
  nothing owned, hidden, a tool, `NOACTIVATE` or `TRANSPARENT` window, one of another class, or one of
  another process; and one post goes to the main window with the probe's toast shown beside it.

## 4. The QT finding

**QT stayed hidden because the game sends no quantum fuel on 4.10, as far as everything readable
shows; the dashboard's code did what it was built to do.** Decided (Q5): the row stays as built, so
it appears by itself when a patch sends the value.
- The layout declares `VehicleFlightInstruments.quantum_fuel`, a float **[game]**, and today's game
  ran the same program file **[seen]** (§1).
- In both recordings (the Golem, Nov 27, a quantum jump included) the field was never sent **[seen]**.
  The stream sends no field at its zero value, so "never sent" is 0. Starglance reads it as always 0
  on 4.10 **[ref: FIELDS.md via BUILD-HISTORY §3]**.
- The code: `fuel_quantum_frac` takes `zero_none`, so 0 is None; `readouts` sends `qt_fuel` only above
  0; the page draws QT's row only when it is not null (STATE.md, "`qt_fuel`", which already says so).
- Not provable: what today's stream sent. The service keeps no readings (TM-5) and nothing recorded
  the session (`data/telemetry/` holds only the two Nov 27 captures). **One recording settles it:**
  `telemetry.capture()` through a quantum jump in any ship, as a second client (other tools report
  two clients streaming at once [ref: memory `sc-game-telemetry`, quirk list]; not seen here, see the
  aside), or with the service's `telemetry.enabled` false for that session. If `quantum_fuel` never
  appears, the game does not send it in this build.
- The log's `<Calculate Route>` line carries a "fuel estimate" for the route **[seen 2026-12-02]**:
  the fuel a jump needs, in a unit not known, not the tank. Not a source for the gauge.

Aside [inferred]: the two clients the game counted at 8:01 were most likely the dashboard's own
reader, which ends a connection after 30 s of silence and connects again; the game seems to notice a
closed connection only when it next sends (both were dropped at 8:02:10, at the spawn). Nothing to
change.

## 5. Stages

Each for one Worker in one context, from its brief in `.claude/scbot/notes/T164/briefs/`
(`M1.brief.md`, `M2.brief.md`, `M3.brief.md`, `L1.brief.md`, `LW.brief.md`). Every stage: the whole suite
(`python dashboard/tests/run_parallel.py`) before it goes onto `main`, and a review.

| Stage | What | Needs first | Main files |
| --- | --- | --- | --- |
| M1 | The master mode from the stream (§2's master rule) into `ship.mode`, and a seat-entry count | T163 on `main` (`fe89872`) | `scdash/readouts.py`, `scdash/views.py`, STATE.md, `test_readouts.py`, `test_views.py` |
| M2 | The rig's inputs and the operator tracker (§2's operator rule) | M1 and L1 on `main` | new `scdash/riginput.py` (winmm) and `scdash/operatormode.py` (the tracker, `CHECKED`, `LASER_TRACKING`; no ctypes), `scdash/service.py`, `scdash/board.py` (one argument passed on), `scdash/config.py`, `config.example.json`, new `test_riginput.py` |
| L1 | Closing with the launcher (§3) | nothing | `scdash/window.py`, `scdash/service.py`, `scdash/config.py`, `config.example.json`, `test_window_game.py` |
| M3 | The band's `MODE` cell, the operator part merged in, and the key ring's shown set; any change of the band's pinned line counts goes to the user with captures first (T166 finding 6, TM-8) | M1 and M2 on `main` | `web/app.js`, `web/style.css`, `scdash/readouts.py` (`verified`), `scdash/views.py` (the merge), the page tests |
| LW | Closing the launcher's window after a quit (§3b) | L1 on `main` | `scdash/winutil.py`, `scdash/window.py`, `scdash/service.py`, `scdash/config.py`, `config.example.json`, `test_service.py` (`NothingEndsAProcess`), a new `test_launcher_window.py` |
| H1 | The rig reader's HID backend in place of winmm's, the game gate, `POLL_HZ` 20 ([`HID.md`](HID.md) §3, §5, §7; H2 there is the fence for presses made with another window in front) | M2 on `main`, HID.md reviewed (T182) | `scdash/riginput.py`, `scdash/service.py` (`_rig_turn`, `_rig_condition_of`), `test_riginput.py`, `test_riginput_service.py` |

**Order (after review T166, finding 8).** First M1 and L1 side by side (they meet only in different
sections of STATE.md and `dashboard/CLAUDE.md`); then M2 (it needs M1's seat-entry count and edits
the same `_tick`, `_game_appeared`, `_game_gone` and module-map rows as L1, so it follows L1); then
M3 and LW side by side (M3 needs M1 and M2, LW needs L1; they meet only in different doc sections).
T163 is on `main` (`fe89872`), which M1 and M3 start from or after. Every pair that runs side by side works in its own worktree and merges three ways, file by file
(`../../../prompts/CLAUDE.md`, "How a crew build is run").
The user's own step, not a stage: the launcher's Window Behavior set to quit on close.

## 6. How it will be attacked

A reviewer tries first: the master rule on a powered ship that is not flight ready (must be unknown,
never SCM); shields switched off by the AB6 wing in SCM (`qdrv` OFF: still SCM); a damaged quantum
drive in SCM lighting `qdrv` (read as NAV: [verify], no recording has one); the launcher's 3.4 s
restart while a window is owned, and an update restart of 5 s or more (an exit since T191) [verify: its
length]; a launcher exit with the game running; a test instance that can see the real launcher or
the real stick; a knob resting on Mining at seat entry (must show nothing until a press); QT counted
in the shown set while its row is hidden; the jump rule counted while not in a jump; a reading or a
button state that reaches `state.json`, `status` or the log; a quit read in a catch-up or a replay
posting to the launcher; a post while the game process still runs, or to a second launcher window;
a `PostMessageW` anywhere but the two functions.

## 7. Considered and rejected

- **Master mode only, or nothing until the game sends a mode** (Q1's other options): the user chose
  the rig's controls. 5.0's layout adds a master mode only [ref].
- **The browser's Gamepad API for the rig:** the window never has the focus in flight, and whether
  Chromium gives a visible, unfocused window gamepad data is unknown [verify]; it also needs a press
  first.
- **The indicator in the strip, in a row of its own, or in place of Lights and LAMP** (Q2's other
  options): the strip's two-row rules (PG-6) would move; a row costs a line always; Lights and LAMP
  are cells the user asked for.
- **Also closing a window opened by hand** (Q3's other option), by a page that closes itself with
  `window.close()` on a message from the service: not chosen; it was unproven (Chromium's rule for
  a script closing a window it did not open, [ref: `LocalDOMWindow::close`, not read]). **Chosen on
  Dec 7** (the user: "Yes, always close"), by another means: the dashboard's browser found by its
  profile folder and sent the same `WM_CLOSE`, no page script (DECISIONS TL-13).
- **Closing mid-flight when the launcher exits, or ignoring the launcher while the game runs** (Q4's
  other options): the user chose to keep the window and close it as soon as the game exits.
- **A permanent `QT` dash, or no QT row** (Q5's other options): the row stays as built.
- **For the launcher's pop-up** (Q6): ending its process (scdash ends no other program's process,
  `NothingEndsAProcess`); a close at every look while the launcher shows (a rule, not one close per
  quit); acting on the game process's exit alone (a crash would close it too, and the user asked for
  the quit); waiting for the window to be in the foreground (it may come up behind and still take the
  next click).
- Tracking the NAV button (`js2_button5`) for the master mode: a toggle with no start state; the
  stream gives the state itself.
- Treating the knob's resting detent as the mode: the game did not receive it (§1).
- A launcher exit counted from one look: a 3.4 s restart was seen today. **Now the design**
  (DECISIONS TL-13, T452, Dec 7): "the exact same time" the user asked for leaves no wait to ride a
  restart through, so a launcher that restarts at its start closes a window opened by hand before
  play, which comes back with the game (told to the user). The way back, a short wait before the
  exit counts, gives up that much of "the exact same time" (plan T452, D-1).
- Closing a hand-opened window with `WM_CLOSE` from a record on disk: dropped in stage 4 (a writable
  record would choose whose windows close).
- Stopping the service with the launcher: the logon task starts it again within five minutes, and it
  is what opens the window with the next game.

Suggestion, not designed: once the operator mode is known, the view rules could follow it (Mining
view at knob detent 4), the user's call.
