# What is still open: the checks only the user can make, and what is settled

Moved word for word from this folder's old long notes file: lines 302 to 460, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: What is still open · Questions for the user · Only the user can check · Settled by stage 5 · Settled since stage 5 · [seen].

## What is still open

Moved here on 2026-12-02 from the plan's "Only the user can do these", "Questions waiting for the
user", "Left open by reviews and builders" and the live items of "The work queue, in order",
together with this file's own open points and unverified list.
Only what is still open came over: what was settled stays in git history. Correct an item when a new
fact touches it, and take it out when it is settled.

**Questions for the user** live in one place each: the dashboard's in [`DECISIONS.md`](../DECISIONS.md)
§13 (none open: the user answered the last five on 2026-12-02, about 4:30 to 4:32 PM, each in the
entry it changes: the look's default turning blue in ST-1, the light look's toast shadow following
the look in ST-9, the crew's two defaults in BP-5 and BP-3, the builders' choices kept as built in
their own entries, toggle A's rows kept undated in RG-3), the
crew's in [`../prompts/AGENTS.md`](../../prompts/AGENTS.md#questions-waiting-for-the-user), and the
bindings' in the root [`../AGENTS.md`](../../AGENTS.md) §6.

### Only the user can check

Most of these were steps of the user's final test session (stage 5, the git-ignored
`data/stage5-checklist.md`), flown on 2026-12-02: what it settled is under *Settled by stage 5*
below, and what it left is here. The profile's own flight reports are in the root `../AGENTS.md` §6.

- **A service started mid-flight** opens nothing by itself (`OPEN_AT_SERVICE_START`, since T041):
  check that case with the game in front before switching it on (`fg_log.py`, read only, no window;
  steps in `.claude/scbot/notes/T008/`). The launch case is settled (below).
- **Stick and throttle while another window has the keyboard** (on the ground): whether the game
  still takes them. It decides how the Claude terminal may be used in flight.
- **With the game running:** what stage 5 left of the ship band's checks (the ten steps in
  `.claude/scbot/notes/T029/briefs/6b-C.brief.md`): QT fuel under H2 (4.10 never sent it;
  5.0 does, and the band drew it in both sessions on 5.0, Dec 18 and 19 **[seen, the recordings]**), MAIN
  against the master power rocker, SHD going off in NAV, the speed's dash in a quantum
  jump and H2's with the power off, a decoy and a noise launched (each count drops), a seat change (stand up and sit down: the ship's name comes back; leave the ship: "On
  foot"), no VTOL row under Gear in a ship without VTOL, a turret seat (whether the band shows at all), and
  whether "No new readings" shows in a loading screen or a jump; typing into the real terminal panel
  (a question, a snowman and an emoji); the scan readings against a real scan, in Mining and Salvage
  (the user means to test them on their next Golem mining session); a window held open by a busy
  terminal.
- **The MODE cell (stage M3): what the flight of 2026-12-03 left.** The mode knob and the NAV key
  are settled (*Settled since stage 5* below), with this report beside them: **during many
  combinations of knob and stick-toggle presses, at some point the MODE cell did not reflect the
  game** (the user, about 11:22 AM on 2026-12-03, of that session: "there was some strangeness with
  the SC Dashboard when selecting the mode selector and switching with the knob vs the button
  missile/gun on the stick - the SC Dashboard was not showing the correct change i think only after a
  refresh of redoing the button action"; then "honestly i am not exactly sure" and "i did alot of
  combos of button presses and i just noticed that at some point the SC dashboard did not reflect
  correctly"). The case is not pinned down (their closest guess when asked: the stick's missile
  toggle, AB6 4, with the knob on Scan or Mining); under investigation, task T216. The toggle is
  under the same `operatormode.CHECKED` as the knob, now True; `operatormode.TOGGLE_REPORTED` stays
  False. Also left: a quantum jump and a ground vehicle showing what the MODE cell's design says, and the master
  word in a ship other than the Golem. The payload's `verified` stays false in every ship, for MAIN
  (the ship band's item above), not for the MODE cell; since T221 (2026-12-03, [`DECISIONS.md`](../DECISIONS.md)
  VW-10) the page draws no ring for it. The day MAIN is checked, `verified` turns true for a MSL the
  toggle set too, and for a master word in any ship (`readouts.MASTER_RULE_CHECKED` covers ships
  other than the Golem): a test fails then until the toggle is reported right
  (`operatormode.TOGGLE_REPORTED`) or gets a check of its own (review T212).
- **The side monitor:** the rig reference there (the five drawings above their rows, quiet rows
  under Mining and Salvage: T144; on the user's next Golem mining session) and in portrait; the
  views; a "+N more" line where a view cut rows (T142); full screen in landscape (the side monitor
  stands in portrait, where it was seen).
- **The terminal and the window:** the S4 switch worked on and off in the user's own use on
  2026-12-01 (their report of 2026-12-02: "from the testing i did yesterday with the terminal claude
  switch, it was working fine"), but the design's six checks for the user were not walked one by
  one: left are those plain use does not
  cover, no `claude.exe` left after Off (Task Manager), `/resume` after On listing the conversation
  from before the switch, the switch from a plain tab, and the pop-up at the side monitor (all four
  parts in sight, the switch readable from the seat). Also: the panel's Claude with no working
  folder and no prompt suggestions (T110); a second panel conversation closing the first (T105);
  `open --main` with Layout forced each way (T059); the message box under pythonw (the tests patch
  it). (Pinning the shortcut to the taskbar was seen on Dec 11, 3:39 PM: plan T627's stage R, one
  pinned button for SC Dashboard and one for SC Game Plan, each with its own icon and running; the
  capture is in the crew's notes, `notes/T627/R/`.)
- **Not yet looked at by the user:** the theme's captures (`data/design/theme/`, `index.html` lists
  them); the light look; the game's actions in Find (`data/design/actions/c1/fix1/index.html`); the
  4K tab by eye.
- **Stages AC1 to AC3, RC1 and RC2, built and not yet seen in a session** (on `main` Dec 10 and 11; nothing
  for the user to do: a session with the page open shows them, and the recording checks what it
  can): the Crafting view with its two actions ("Pick its ores", "Start a timer"), the blueprint table
  and "Picked"'s BLUEPRINTS group, Now's lines for the picked blueprints and for an injury, and Idle's
  fleet block. Parts V and L reached `main` after the last session of Dec 10 ended; part T during
  it, and whether the blueprint table was opened then is not known **[verify]**. Of
  the checks K1 to K15, six came up in the two recordings that hold RC1's keys, Dec 10 at 5:18 PM and
  6:08 PM (`run-2026-12-11T01-18-41-169Z`, `run-2026-12-11T02-08-19-289Z`) **[seen, the reader run
  on Dec 10 and 11]**: K3 agreed, K1, K2, K13 and K15 noted, and K9 noted in the second. K4 to K8,
  K10, K11, K12 and K14 have not come up; K10 cannot in the fleet of Dec 10 (no seat mines and
  salvages). Beside them on main: AC3's follow-up (task T595, `7b77c9d`; Idle's 11 px in landscape at a
  balance of a billion aUEC or more accepted by the user, [`DECISIONS.md`](../DECISIONS.md) VW-46), and
  the fix of check c9 (task T600, `3b3ab45`).
- **Four page parts of Dec 9 with no record of being seen on the side monitor** [verify]: each ore's
  best spots (PG-21) and its MODULES line (PG-22) on Mining's cards and in the ore table's open row, the
  x that dismisses a box (PG-20), and the idle view's "Last known" block with the strip's hand-over
  (TM-21). Each is built and tested in a headless browser; no report of the user's, capture or recording
  check in these docs says it was seen in a session, and no real pointer has opened a spot list, hovered a
  MODULES title or clicked an x. Nothing for the user to do: a session with the page open shows them.
- **The actions list's start-up step, timed three times:** right after a Windows restart (a cold
  cache), while the game is loading, and in the PU. Each: `python dashboard/scdash.py stop`, delete
  `dashboard/data/rig/actions.state.json`, `python dashboard/scdash.py start`, then read
  `actions.took_ms` from `status --json` and the "actions list: built" line in
  `dashboard/data/service.log`. Targets: under 3 s and 100 MB (over 3 s is reported, not a failure).
- **The contract and law lines not yet seen** (*Line shapes not yet seen in the user's logs*, under
  *What the logs showed that the plan did not say*): after a session with one of these, grep its
  `Game.log` for the line that settles it. A contract that fails or is withdrawn (`Contract Failed:` /
  `Withdrawn:` and the `CompletionType` and `Reason` of its `<EndMission>`; whether a haul's time-out
  reads `Delivery Window Expired`); `<MissionEnded>` and `<ObjectiveUpserted>` near an `<EndMission>`;
  a haul in the Golem OX (a `Deliver 0/<N> SCU` objective per drop, its completion, no pickup notice,
  `<CreateHaulingObjectiveHandler> Dropoff created`, the freight elevator's `FillUnstowRequest`);
  `Awarded <n> aUEC` after a haul, a courier run and a salvage contract; an RMC sale's
  `quantity[...]` against the SCU sold; a salvage contract's generator and contract names; a ship
  the user destroys (`killer` with the user's id, the `reason` word, one line or two); a crime, a
  fine and an attack by a player; a death on foot; a bounty's objectives; an insurance claim
  (`<CWallet::ProcessClaimToNextStep>`); monitored space going down.

**Settled by stage 5**, flown on 2026-12-02 from 8:00:57 to 8:25:54 AM in the Golem OX, MIC-L1 to
New Babbage with a quantum jump (arrival 8:10:50 AM **[seen in `Game.log`]**), the dashboard running
and its window on the side monitor; the
user reported at about 8:27 to 8:31 AM (the lead's notes, `.claude/scbot/notes/STAGE5/NOTES.md`):

- **The focus at launch.** The foreground log [seen]: the service opened the window at 8:00:58,
  which held the foreground for under a second, and the game took it back in the same second and
  held it to the end of the log, 8:14:05. The user, launching with their hands off: "nothing
  noticed". They flew the session with the window open; the checklist's step 5 (a key in the menu,
  stick and throttle on the ground) was not reported on its own.
- **The ship band against the cockpit, in part:** the user ticked H2; gear, VTOL, Lights; speed
  and Decoupled; the WPN, THR and SHD lamps, LAMP and the balance ("the gauge indicators all seemed
  to work, except i did not see gauge for QT", "all the switches seemed to work"). So 12 readings
  are checked and in `telemetry_readings.VERIFIED` since then: `fuel_hydrogen_frac`, `speed_mps`,
  `coupled`, `gear`, `vtol`, `lights_on`, `light_amplification`, `power_weapons`,
  `power_engines`, `power_shield_generators` and `power_shield_emitters` (the one SHD lamp), and
  `balance_auec`. Not checked: QT fuel (it never showed), MAIN, the speed's dash during a jump,
  H2's dash with the power off, the decoy and noise counts dropping, and SHD going off in NAV
  (above). The payload's `verified` is still false, because MAIN and the MODE cell's readings are
  not checked (since stage M3 it counts only what the band shows; since 2026-12-03, MAIN alone:
  below). Until T221 (2026-12-03) the band's key said so, "Not yet checked in a ship" with a ring;
  since then the page draws neither ([`DECISIONS.md`](../DECISIONS.md) VW-10).
- **MTQ toggle A** (doors and ports): "Worked" (root `../AGENTS.md` §6 and `reference/ISSUES.md`
  item 32).
- **The verdict:** "Done, with changes I want": a mode indicator, the dashboard ending when the RSI
  Launcher exits, and why QT never showed are task T164's.

**Settled since stage 5:**

- **The MODE cell against the mode knob and the NAV key** (2026-12-03): the user flew from 7:41 AM
  for 30 min 28 s **[seen: `timeline --list`]**, in the Golem on Daymar with the rig's reader on for
  the first time, and reported (relayed by the lead, by 8:20 AM) "when i switched modes the dashboard
  updated"; asked which switches, the mode knob and the NAV key. So the operator rule
  (`operatormode.CHECKED`) and the master rule's word (`readouts.MASTER_RULE_CHECKED`, T209) count
  as checked in a ship, and `verified` no longer waits on the MODE cell
  ([`DECISIONS.md`](../DECISIONS.md) TM-10). The rule's readings each stay as unchecked as they were:
  `warn_qdrv` is not in `telemetry_readings.VERIFIED`, MAIN still keeps `verified` false, and SHD going off
  in NAV is still open. Not said: which of the knob's detents were turned. Beside it, from later
  that morning: during many combinations of knob and stick-toggle presses, at some point the MODE
  cell did not reflect the game [user]; the case is not pinned down (task T216; *Only the user can
  check* above). The missile toggle is not settled.

Not to ask for: **a rotation while the window is open,** by the user's choice (2026-11-30, about
11:28 AM: setting portrait just right took a while, and they don't want to change it). Settled: a
`stop` stays stopped for ten minutes through the task's relaunches (2026-12-02, by the lead, three
relaunches **[seen in `data/service.log`]**), and a sign-in brings the service back (2026-11-29
**[seen]**).
