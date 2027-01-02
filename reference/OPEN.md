# What is open or waiting on the user (root §6)

Root [`AGENTS.md`](../AGENTS.md) §6, moved here word for word on 2027-01-01: a pointer to §6 of the root file, anywhere in the repo, means this file. Paths in the text are written from the repo root, and "this file" or "this document" in it means the root file as it was: these reference files together.

**This is the live list.** An item of [`ISSUES.md`](ISSUES.md) that leaves something open gets a line here, and a line that is settled comes out: its item in the log keeps the story.

Sections:

- 6. Issues & recommendations found in `MOZA.xml`

---

## 6. Issues & recommendations found in `MOZA.xml`

The dated issue log, items 1 to 39 (every finding and change to the profile since June 2026, with
its reason, what was tried and dropped, and how each thing is known), is
[`reference/ISSUES.md`](ISSUES.md); items 1 to 31 were this section until 2026-11-30.
"`reference/ISSUES.md` item N" in this file is item N there. **New items go there, numbered on**,
and an item that leaves something open or waiting on the user also gets a line here.

Open or waiting on the user (the item has the detail):

- **Item 11:** the ten cleared game defaults are accepted by the game, not checked in flight one by
  one.
- **Item 14:** shield faces work in the Corsair; whether the pilot seat owns them on the crewed
  Liberator, Perseus and Ironclad Assault is open. Also asked, not answered: which seat the Corsair
  test was flown from (the docs take it to be the pilot's). The Corsair, Perseus and Ironclad
  Assault left the fleet on 2026-12-07, and the Galaxy (S3 *Quadrant* too) came and went with the faces untried (2026-12-31 to
  2027-01-01): the Liberator is left to settle the pilot-seat question on, and the others wait for a ship that uses them.
- **Item 15:** the Golem OX tractor distance on the MHG lower hat in Salvage mode is a trial. Since
  2026-12-29 the box moves while the hat is held (`activationMode="all"`, the user's word): loaded and
  accepted that day, not tried. Open: whether it moves the box at all, and how fast.
- **Item 19:** the structural-field mode on the rocker center has not been tried on the Hyūn. The
  Hyūn left the fleet on 2026-12-07. The Salvation, which left with it, is back since 2026-12-13
  and has a disintegration field too (§11 **[game]**), so the trial can be run in it; that its field
  is the tool this mode cycles is not checked **[verify]**.
- **Item 22:** the salvage bank on the MHG right hat (Salvation, Hyūn), fire left / right on MTQ A2 /
  A3 and the jettison hold on A1 have not been tried in a ship. The Hyūn left the fleet on
  2026-12-07; the Salvation, which left with it, is back since 2026-12-13, so the salvage bank and
  A2 / A3 can be tried in it (its first flight, that day, used no Salvage-mode control, by the
  dashboard's recording); the jettison hold is for the Golem Teach's Special (§11).
- **Item 27:** that the game skips profile copies under dot-folders (which `gamedata.py check`'s
  `STRAY-PROFILE` relies on) is an inference from one look at the menu.
- **Item 28:** whether holding the missile-launch button does more than a tap, with missiles fitted.
- **Item 29:** the swapped AB6 wing buttons (js1 49 to 51, 53 to 55): loaded, not reported flown.
  Asked on 2026-11-28, not answered, with no recommendation recorded: should *Shields - Set to Max*
  (js1 56, a hold) move to the left wing with the other assignment buttons? The left wing is full
  (49 to 51 the increases, 52 the reset), so 56 would trade places with one of them, most likely the
  reset; a yes is a binding change like item 29, with the cards and the rig data.
- **Item 33:** the Golem OX's tractor beam on the rig, all a trial: detach, throw and reset rotation on js1 5, js1 2 and the
  COM hat press in Salvage mode, and the stock tractor distance pair on js1 3 / 4 cleared. Loaded and
  accepted by the game (2026-12-05), not tried in a ship; whether the on-foot `tractor_beam` map
  reaches a vehicle beam at all is untried. On 2026-12-14 the user reached the OX's tractor view by
  the knob and used the beam there (item 38), but pressed none of the three buttons in it.
- **Item 38:** the Golem OX's tractor view on the MTQ mode knob (2026-12-14): detent 5 also enters it
  (`v_enter_remote_turret_1`), detent 4 also leaves it (`turret_remote_exit`). Loaded and accepted
  by the game on 2026-12-14. Detent 5 is flown: it took the user into the view in the OX that
  afternoon, and the beam worked there (their report). Open: whether detent 4 leaves the view (one
  turn from 5 to 4 and back in the view, not reported on, and the recording cannot show it). The
  trials of items 15 and 33 can now be tried in the view; none of their buttons was pressed there
  that day.
- **Item 32:** MTQ toggle A's doors and ports worked in flight (the user, 2026-12-02). Its LIVE-day
  check for 5.0 is answered by item 41: the six actions move to `seat_general`.
- **Item 35:** the "FD", "ALT" and "AP" keys (`js2_button9` *Jump Drive - Request Jump*,
  `js2_button8` *Request Landing*, `js2_button10` *Autoland*) fire on the press
  (`activationMode="press"`, 2026-12-08), one action each: *Request Cargo Loading* (the ALT hold)
  and *Docking (Initiate)* (the AP tap) are off the rig, each with a clear. Loaded and accepted by the
  game (2026-12-08, 6:33 and 6:37 PM): `validate_actionmaps.py` lists
  the three bindings `OK`, the docking clear `NOT-IN-EXPORT`, and the cargo clear `OK` (the game
  kept the old hold's `delayed_press` on it, §2.5). This also ends item
  12's open question (docking was never tried on the AP tap). All three keys are confirmed working
  in a ship: ALT that evening by the dashboard's recording and the log, AP by the user's report of
  2026-12-09, and FD on the morning of 2026-12-09 by the recording and the log (a press of 237 ms
  in the Golem OX at the Pyro Gateway, followed by the jump). Open: a press clearly past 0.25 s
  firing on FD or ALT, what the press mode adds over the old tap. Every FD press seen working so far
  was under 0.25 s (237, 236 and 235 ms on 2026-12-09, 236 ms on 2026-12-10), and every ALT press
  at most 254 ms (twice exactly 250 ms and twice 254 ms on 2026-12-09, once 250 ms on 2026-12-10,
  the rest shorter): too near 0.25 s to show how the game judged them, short enough that the old
  tap may also have fired. The longer ALT presses seen so far (two at Orison at 1:05 PM and eight
  at the Stanton Gateway in Nyx at 3:11 PM on 2026-12-09, one of them held 2,268 ms) all fell in
  bursts in which no press got an answer, short ones included, so they show nothing either way
  **[inferred]**. The NAV key's record does not settle it: its presses measured at 250 to 269 ms
  worked 7 of 7 since the change, but 16 of 28 under the old tap too (item 34).
- **Item 36:** the dashboard's recordings of 2026-12-09 and 12-10 confirm Set Power Off, the gear
  lever, headlights on, LAMP both ways, the VTOL switch (off in the Argo MOLE; in a kept ship, the
  Golem Teach's Special, by the recording of 2026-12-12), boost and the mini-stick strafes; and, read
  on 2026-12-15, decoy and noise on the MHG left hat (recordings of 2026-12-08 to 12-14, the last in
  the M80 on Gilly's Flight School Combat Gauntlet). *Flight / Systems Ready* powers
  up and never down (settled on 2026-12-27 from all the recordings); the power-down is the rocker's left
  side. Open: one press of *Headlights Off* (2026-12-09, 12:52 PM,
  the Golem OX) left the lights on, unexplained (two more presses agreed on 2026-12-15, at 9:35 AM
  and 6:03 PM). One LAMP press
  `differed` that evening, in quantum travel; on 5.0 the game takes the toggle there (four presses on
  the morning of 2026-12-19) **[seen]**, and two more in a jump that afternoon did nothing (item 40), so why
  some fail is not known. The speed limiter and G-safe presses `agreed` both ways that afternoon. By the user's word, *Reset Assignments* on the AB6's left wing 4 reset the power triangle on
  2026-12-15 (5:42 PM) **[told]**.
- **Item 37:** the force feedback service (`ffb/`, 2026-12-13): built with 33 effects and benched hands
  off on the base. **Since 2026-12-19, about 11:35 AM, the ceiling is 30 % and every effect 20 %**, the user's
  word ("lets adjust the force feel to 30 / 20 instead of 40 / 30 percents") **[told]**, with our added
  spring's cap five ninths of the size (11.11 %) and the base's own Spring (75) and Adaptive Centering
  (40 / 20) unchanged: live on the service and flown twice that day (2:07 to 3:04 PM and 4:44 to 6:09 PM, 1,147
  plays, none missing **[seen]**), and kept: "30/ 20 is good lets leave it at that" (6:20 PM) **[told]**. That morning 20 / 10 was flown from 10:32 to 10:36 AM ("too weak now") and 40 / 30 from 10:36 to 11:28 AM
  **[told]**. Before that, flown at 30 % under 40 % from the evening of 2026-12-14 (7:36 to 8:09 PM, a
  combat mission, 914 plays, 6 missing and 1 false, read by T842 **[seen]**; the user: it feels "right
  now" **[told]**); no
  effect tuned one by one. `stiffness`
  plays since 2026-12-14 (stage G-B, `8f40f7a`): the spring's unit, 32767, was measured with the user's
  hand on the stick (`grip`, 2:13 PM) **[seen]**. The hands-off `offset` cross-check of
  that unit was closed on the user's word (Dec 14, about 3:50 PM) after three safe stops. The
  bench's `scale` step passed on the real base at Adaptive Centering 60 / 30 (Dec 15, 7:26 AM,
  `bench-20261215-072655.json`) **[seen]**, and still passes under R44 in four parts (review T844,
  ruling T846, built as T847, `a7354dd`); 60 / 30 is about as far as the step will pass on a
  released stick **[inferred, T846]**; `UNITS_CONFIRMED` unchanged, the service not held (`ffb/BENCH.md`).
  Flown at 60 / 30 on Dec 15 (8:34 to 10:03 AM, the Golem OX; T850): 592 plays, 4 missing, 0 false,
  none a fault of the service; a released stick not faster home than at 40 / 20, and on the bench it overshoots
  center more **[seen]**; the user's word on 60 / 30: back to 40 / 20 (about 10:35 AM on Dec 15, after flying it) **[told]**. Back at 40 / 20 since about 10:35 AM on Dec 15 (the user's choice); flown so that evening (5:35 to 6:24 PM, the Golem OX; T925): 307 plays, 0 missing, 0 false; the held pull and the returns with no effect of ours the same as at 60 / 30 and at 40 / 20 on Dec 14 **[seen]**; the user: "Feels right, keep 40/20" **[told]**. **Since 2026-12-22 the mining hum ends as the rock breaks** (it ran on until a mode change on
  2026-12-21), read from the small fall of the shields; on the recordings only, not flown.
- **Item 39:** the hand-held tractor beam on the Xbox controller (2026-12-14), the controller's one
  custom block (§4), a trial in four layouts, each the user's pick. Layout 1 (loaded 4:13 PM on
  2026-12-14, the tip refused and taken out) and layout 2 (a held Y pushes and a held RB pulls,
  rotation under LB; loaded and accepted at 7:37 PM, the pacing attributes not kept) were tried on
  foot. Layout 3 (2026-12-15, `bd07f02`): pull back on a held LB, push on a held Y, rotation off the
  pad through five `gp1_ ` clears; loaded at 9:25 AM, the user: "LB pulls smooth now" **[told]**,
  and the saved profile of the 10:03 AM quit shows the clears emptied the gamepad slots **[seen]**
  (§2.5). **Layout 4 (`9b20bf9`, about 10:05 AM):** push on a held RB and pull on a held LB (both
  `all`), *Interaction Mode* moved from RB to Y (`player_choice`), so that RB carries the push
  alone, the same five clears; 3 rebinds and 5 clears. Loaded and accepted on the evening of
  2026-12-15 (the saved profile of the 6:24 PM quit) **[seen]**, and working on foot by the user's
  word that evening: "all good", RB pushes and LB pulls smoothly, Interaction Mode on Y works
  **[told]**. Left open: only whether the third-person toggle on LB + Y gets in the way while
  pulling, which the user did not mention.
- **Item 40:** eleven one-shot buttons fire on the press (`activationMode="press"`, 2026-12-18, the
  user's choice, ahead of 5.0): the missile-mode toggle (js1 4), fire left / right salvage beam (js2
  2 / 3), the speed limiter and G-safe presses (js2 13 / 16), the COM hat's five inputs (js2 57 to
  61) and the camera-cycle press (js2 62); A1's jettison stays a hold. LAMP (js2 4) was the twelfth
  until item 42. Loaded and accepted by the game on 5.0 (2026-12-18). The missile toggle, the speed
  limiter and G-safe are confirmed in a ship both ways (the two recordings of 2026-12-19) **[seen]**,
  and the camera-cycle press and the COM hat's five inputs by the user's word (2026-12-27) **[told]**.
  Open: A2 / A3, the salvage beams, which no reading of the recorder shows: they need the user's word.
- **Item 43:** the gimbal toggle on the MHG right hat press (js1 16) fires on the press (2026-12-24):
  loaded, and confirmed both ways that evening. Open: whether MAN beats FXD against turrets (won
  twice on MAN and once on FXD so far).
- **Item 42:** the Stream Deck's LAMP key works both ways since LAMP on MTQ A4 is back on the game's own
  `tap` (2026-12-19, 7:30 and 7:35 PM) **[seen, told]**. Open, the user's to raise: the deck's keys for
  other actions on `press` here (*Request Landing*, the speed limiter, G-safe) most likely fail the same way
  **[inferred]**; none was tried.
