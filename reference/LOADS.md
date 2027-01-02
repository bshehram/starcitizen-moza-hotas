# The load log: what the two checks said after each change and each load (root §10.3, its state entries)

Root [`AGENTS.md`](../AGENTS.md) §10.3's state entries, moved here word for word on 2027-01-01: a pointer to §10.3's state on a date of the root file, anywhere in the repo, means this file. Paths in the text are written from the repo root, and "this file" or "this document" in it means the root file as it was: these reference files together.

**The next entry goes at the end of this file,** in the same form: the date and time, what changed in `MOZA.xml` since the last load, what step 1 and step 2 printed (the counts, the exit code), what the saved profile holds, and how each thing is known. The last entry is the current state: read it with `tail`, not the whole file. When the file passes 40,000 characters, its oldest entries move, unchanged, to `LOADS-<year>.md` beside it. The rules the entries use (what `NOT-IN-EXPORT` or a clear held as an empty slot means) are in [`VALIDATION.md`](VALIDATION.md).

Sections:

One entry a change or a load, oldest first:

- State on 2026-11-20
- State on 2026-11-26
- State on 2026-11-26, evening
- State on 2026-11-26, night
- State on 2026-11-28
- Later on 2026-11-28
- State after the user's 2:09 PM quit on 2026-11-28
- State on 2026-12-01
- State after the user's 8:25 AM quit on 2026-12-02
- State on 2026-12-05
- State after the user's 8:32 PM quit on 2026-12-05
- [seen]
- State on 2026-12-08
- State after the user's 2:43 PM quit on 2026-12-08
- [seen]
- State on 2026-12-08, evening
- State after the 6:37 PM load on 2026-12-08
- State on 2026-12-14
- Later on 2026-12-14
- State after the 4:13 PM load on 2026-12-14
- [seen]
- Later on 2026-12-14, after the user's try on foot
- [seen]
- After the 6:15 PM quit on 2026-12-14
- [seen]
- State after the 7:37 PM load on 2026-12-14
- [seen]
- State after the 10:03 AM quit on 2026-12-15
- Later on 2026-12-15
- State after the 6:24 PM quit on 2026-12-15
- [inferred]
- [verify]
- State on 2026-12-18
- State on the branch `prep-5.0-toggle-a`, 2026-12-18, for 5.0's LIVE day
- State on 2026-12-18, 5.0 on LIVE (build `5.0.205.33738`, change 13468618)
- State after the first 5.0 session, 2026-12-18
- [seen]
- State after the 6:06 PM load on 2026-12-24
- State on 2026-12-29

---

> **State on 2026-11-20:** both steps pass. Step 1: 131 entries OK, 0 unknown, 0 wrong-map. Step 2,
> after `MOZA.xml` was loaded in a 4.10.3 session: 128 OK, 0 mismatch, and the only 3 `NOT-IN-EXPORT`
> are the known stock-equal bindings (`v_pitch`, mining-laser fire, salvage focused fire). The export
> lists all 10 clears as `js1_ `, `v_strafe_back` on `js2_rotz`, and *Request Cargo Loading* with its
> `delayed_press` mode. That session enumerated AB6 = joystick 1, MTQ = 2, Razer keyboard = 3.
>
> **State on 2026-11-26:** both steps pass. Step 1: 131 OK, 0 unknown, 0 wrong-map, 0 multi-bind.
> Step 2, after the corrected profile was reloaded at 1:09 PM: 128 OK, 0 mismatch, 0 input-diff,
> 0 leftover, and the same 3 stock-equal `NOT-IN-EXPORT` (`reference/ISSUES.md` item 23). Flown that afternoon (`reference/ISSUES.md` items 23 and 24).
>
> **State on 2026-11-26, evening:** `MOZA.xml` changed after that load: reverse moved to the stick
> press alone and the failed trial came out (`reference/ISSUES.md` item 24). Step 1 passes (130 OK). Step 2 reports an
> input difference on `v_strafe_back` until the profile is
> loaded again. The trial's leftover was deleted from the saved profile with the game closed.
>
> **State on 2026-11-26, night:** both steps pass again. The profile was loaded at 6:29 PM. Step 2
> after the 8:29 PM quit: 127 OK, 0 mismatch, 0 input-diff, 0 leftover, and the same 3 stock-equal
> `NOT-IN-EXPORT`. The export lists `v_strafe_back` = `js1_button29`. That session enumerated
> AB6 = joystick 1, MTQ = 2, Razer keyboard = 3. Flown (Corsair, Golem); the user confirmed the
> stick press reverses (`reference/ISSUES.md` item 24).
>
> **State on 2026-11-28:** `MOZA.xml` changed after the last load: the AB6 wings' top three buttons
> swapped places (`reference/ISSUES.md` item 29). Step 1 passes (130 OK). Step 2, run against the saved profile before
> any load: 121 OK, 0 mismatch, 6 input-diff (the six moved actions, each still on its old button in
> the game), 0 leftover, and the same 3 stock-equal `NOT-IN-EXPORT`. Loading the profile clears the
> six.
>
> **Later on 2026-11-28:** the COM hat press became pin on a tap and the two old actions on it are
> cleared (`reference/ISSUES.md` item 30). Step 1 passes (131 OK). Step 2, still before any load: 119 OK, 0 mismatch,
> 8 input-diff (the six wing actions, and the two clears, which the game still holds as
> `js2_button57`), 0 leftover, and 4 `NOT-IN-EXPORT` (the usual 3, and the new
> `v_target_pin_selected`, which the game does not hold yet). One load clears all of it.
>
> **State after the user's 2:09 PM quit on 2026-11-28:** both steps pass. Step 1: 131 OK, 0 unknown,
> 0 wrong-map, 0 multi-bind. Step 2: 126 OK, 0 mismatch, 0 input-diff, 0 leftover, and 5
> `NOT-IN-EXPORT`: the usual 3 stock-equal, and the two clears of `reference/ISSUES.md` item 30, whose emptied slots
> equal stock. So the wing swap and pin on a tap (`reference/ISSUES.md` items 29 and 30) are loaded and accepted, not
> yet reported flown. The profile was loaded in the 12:28 PM or the 1:25 PM session (the saved
> profile of 10:16 AM still held the old bindings), but neither session's log holds a
> `MOZA.xml loaded` line, so the log does not show which, or how. Both logs list the Razer keyboard
> as joystick 0, the MTQ as 1 and the AB6 as 2, and the export written at 2:09 PM gives instance
> 1 = AB6, 2 = MTQ, 3 = Razer (§1) **[seen]**.
>
> **State on 2026-12-01:** `MOZA.xml` changed after the last load: MTQ toggle A also unlocks and
> locks all ports (`reference/ISSUES.md` item 32). Step 1 passes (133 OK, 0 unknown, 0 wrong-map,
> 0 multi-bind, the same ghost list). Step 2, against the saved profile of 12:47 PM that day, before
> any load: 126 OK, 0 mismatch, 0 input-diff, 0 leftover, and 7 `NOT-IN-EXPORT`: the usual 5, and
> the two new port actions, which the game does not hold yet. After the next load both should be
> `OK`.
>
> **State after the user's 8:25 AM quit on 2026-12-02:** both steps pass. Step 1: 133 OK, 0
> unknown, 0 wrong-map, 0 multi-bind. Step 2, against the export the game wrote at 8:25:50 AM: 128
> OK, 0 mismatch, 0 input-diff, 0 leftover, and the usual 5 `NOT-IN-EXPORT` (3 stock-equal, the two
> clears of `reference/ISSUES.md` item 30) **[seen]**: the two port actions are now held on their
> buttons. No log since 2026-12-01 has a `MOZA.xml loaded` line, so which session loaded the profile
> is not shown. The session's log lists the Razer keyboard as joystick 0, the MTQ as 1 and the AB6
> as 2, and the export gives instance 1 = AB6, 2 = MTQ, 3 = Razer (§1) **[seen]**. Toggle A, ports
> included, worked in that session by the user's report (`reference/ISSUES.md` item 32).
>
> **State on 2026-12-05:** `MOZA.xml` changed after the last load: the Golem OX's tractor-beam trial
> and two clears, in `tractor_beam` (`reference/ISSUES.md` item 33). Step 1 passes (138 OK, 0 unknown,
> 0 wrong-map, 0 multi-bind; the two `GHOST` lines on js1 3 and 4 are gone). Step 2, against the saved
> profile of 11:56 AM that day, before any load: 128 OK, 0 mismatch, 0 input-diff, 0 leftover, and 10
> `NOT-IN-EXPORT`: the usual 5 and the five new actions, which the game does not hold yet. After the
> next load all five should be `OK`: the three bindings and the two clears differ from stock.
>
> **State after the user's 8:32 PM quit on 2026-12-05** (both steps run at 5:19 AM on 2026-12-06):
> both steps pass. Step 1: 138 OK, 0 unknown, 0 wrong-map, 0 multi-bind, the same ghost list. Step 2,
> against the export the game wrote at 8:32:22 PM: 133 OK, 0 mismatch, 0 input-diff, 0 leftover, and
> the usual 5 `NOT-IN-EXPORT` (3 stock-equal, the two clears of `reference/ISSUES.md` item 30)
> **[seen]**. The export's `tractor_beam` block holds detach on `js1_button5`, throw on `js1_button2`,
> reset rotation on `js2_button57` and both distance actions as `js1_ ` **[seen]**, so the trial of
> `reference/ISSUES.md` item 33 is loaded and accepted, not tried in a ship. This time the log shows
> the load: the 4:51 PM session's log has the console's `pp_RebindKeys` at 4:58:06 PM and
> `%SAVEDATA%/Controls/Mappings/MOZA.xml loaded. Enjoy!` at 4:58:10 PM **[seen]**; the logs of the
> 5:46 PM and 7:28 PM sessions, whose quits wrote the export again, have no such line. From that
> 4:51 PM session on (the 5:13 AM log of 2026-12-06 too), the log lists only two joysticks, the AB6 as
> joystick 0 and the MTQ as 1, and no Razer keyboard; that morning's sessions and the 3:55 PM one
> listed the keyboard first, as before. The export gives instance 1 = AB6, 2 = MTQ, and instance 3
> with no device (§1) **[seen]**. Why the keyboard no longer appears was not shown then; on 2026-12-14 its game-controller interface was found disabled in Windows, the likely reason (§1) **[inferred]**.
>
> **State on 2026-12-08:** `MOZA.xml` changed after the last load: the MTQ "NAV" key (`js2_button5`,
> `v_master_mode_cycle`) and "SPD" key (`js2_button7`, `v_toggle_qdrive_engagement`) carry
> `activationMode="press"` (`reference/ISSUES.md` item 34). Step 1 passes (138 OK, 0 unknown, 0 wrong-map,
> 0 multi-bind, the same ghost list). Step 2, against the saved profile of 6:21 PM on 2026-12-07, before any
> load: 131 OK, 0 mismatch, 2 input-diff (the two actions, which the game holds with no mode), 0 leftover, and the usual 5 `NOT-IN-EXPORT`.
> After the next load both should be `OK`.
>
> **State after the user's 2:43 PM quit on 2026-12-08:** both steps pass. Step 1: 138 OK, 0 unknown,
> 0 wrong-map, 0 multi-bind, the same ghost list. Step 2, run at about 2:44 PM and again at 3:10 PM:
> 133 OK, 0 mismatch, 0 input-diff, 0 leftover, and the usual 5 `NOT-IN-EXPORT` (3 stock-equal, the
> two clears of `reference/ISSUES.md` item 30) **[seen]**. The export holds `js2_button5` and
> `js2_button7` with `activationMode="press"` **[seen]**, so the press modes of
> `reference/ISSUES.md` item 34 are loaded and accepted, not yet confirmed in a ship. This time the
> export was not written at the quit: it carries the time 1:50:13 PM, between the session's start
> (1:49 PM) and its entry into the world (1:50:52 PM), and the 2:43:30 PM quit left it as it was
> **[seen]**. So the profile was loaded at the main menu just before 1:50:13 PM (inferred); the log
> has no `MOZA.xml loaded` or `pp_RebindKeys` line, so it does not show the load. The log lists two
> joysticks, the AB6 as joystick 0 and the MTQ as 1, and no Razer keyboard, as every log has since
> the 4:51 PM session of 2026-12-05; the export gives instance 1 = AB6, 2 = MTQ, and instance 3 with
> no device (§1) **[seen]**.
>
> **State on 2026-12-08, evening:** `MOZA.xml` changed after the last load: the MTQ "FD", "ALT" and
> "AP" keys (`v_toggle_jump_request` on `js2_button9`, `v_atc_request` on `js2_button8`, `v_autoland`
> on `js2_button10`) carry `activationMode="press"`, and *Request Cargo Loading*
> (`v_atc_loading_area_request`) and *Docking (Initiate)* (`v_toggle_docking_request`) are cleared
> (`reference/ISSUES.md` item 35): 122 bindings + 16 clears. Step 1 passes (138 OK, 0 unknown,
> 0 wrong-map, 0 multi-bind, the same ghost list). Step 2, against the saved profile of 1:50:13 PM
> that day, before any load: 128 OK, 0 mismatch, 5 input-diff (the three bindings, which the game holds
> with no mode, and the two cleared actions, which it still holds on `js2_button8` with
> `delayed_press` and on `js2_button10`), 0 leftover, and the usual 5 `NOT-IN-EXPORT`. After the next
> load the three bindings should be `OK`, and the two clears `NOT-IN-EXPORT` (neither action has a
> stock joystick binding, so an emptied slot equals stock, as with the clears of
> `reference/ISSUES.md` item 30). *(Noted 2026-12-09: the prediction for the cargo clear did not
> hold. The game kept the old hold's mode on it, so it shows in the export; the next entry gives
> the outcome.)*
>
> **State after the 6:37 PM load on 2026-12-08:** the user loaded `MOZA.xml` at 6:33:27 PM and again
> at 6:37:18 PM (two `MOZA.xml loaded` lines in the game's log), and the game wrote its saved
> profile at the second load, while it kept running **[seen]**. Both steps pass. Step 1: 138 OK,
> 0 unknown, 0 wrong-map, 0 multi-bind, the same ghost list. Step 2: 132 OK, 0 mismatch,
> 0 input-diff, 0 leftover, and 6 `NOT-IN-EXPORT`: the usual 5, and the docking clear, whose emptied
> slot equals stock. The three press modes are held on their keys. The cargo clear is held as
> `<rebind input="js1_ " activationMode="delayed_press"/>`: the clear went in and the old hold's
> mode stayed (§2.5). Until the validator counted a clear as the clear whatever mode it keeps (a
> change of the same day), that was step 2's one `INPUT-DIFF`, beside 131 OK. So
> `reference/ISSUES.md` item 35 is loaded and accepted, not yet confirmed in a ship.
>
> **State on 2026-12-14:** `MOZA.xml` changed after the last load: knob detent 5 also enters the
> Golem OX's tractor view and detent 4 leaves it (`reference/ISSUES.md` item 38): 124 bindings +
> 16 clears across 23 actionmaps. Step 1 passes (140 OK, 0 unknown, 0 wrong-map, 0 multi-bind, the
> same ghost list). Step 2, against the saved profile of 5:36 AM that day, before any load: 132 OK,
> 0 mismatch, 0 input-diff, 0 leftover, and 8 `NOT-IN-EXPORT`: the usual 6 and the two new actions,
> which the game does not hold yet. After the next load both should be `OK`: neither has a stock
> joystick input, so the export must list them.
>
> **Later on 2026-12-14:** `MOZA.xml` changed again before any load: the hand-held tractor beam's
> controller block, layout 1 (`reference/ISSUES.md` item 39), seven gamepad rebinds in `tractor_beam`,
> four of them on new actions, and the header names the gamepad: 124 bindings + 16 clears across 23
> actionmaps on the rig, and 7 controller rebinds. Step 1 passes: 144 OK (four more actions), 0
> unknown, 0 wrong-map, 0 multi-bind, no `PAD-INPUT`, the same two ghost lists, and the section
> *Gamepad rebinds in this profile: 7* lists the seven inputs; `gp1_x` shares on foot with *reload*,
> *holster* and, while incapacitated, the respawn (a long hold), and `gp1_shoulderl+thumbry` with the
> zero-g vertical strafe **[seen]**. Step 2, against the saved profile of 5:36 AM that day, before any
> load: 129 OK, 0 mismatch, 3 input-diff, 0 leftover, and 12 `NOT-IN-EXPORT` **[seen]**. The three
> are the actions that gained a gamepad rebind beside their joystick one (reset rotation and the
> distance pair), each differing on the gamepad side only; the four new are the actions with a
> gamepad rebind alone (the turn hold, its two axes, the roll), listed with the word `gamepad`. After
> the next load all seven should be `OK`, and the `NOT-IN-EXPORT` count back to the usual 6 if item
> 38's two are taken too. Item 39 says what each other result means.
>
> **State after the 4:13 PM load on 2026-12-14:** the user played from 4:11 to 4:23 PM, and the game
> wrote its saved profile at 4:13:10 PM, as the session left the menu for the universe; the quit at
> 4:23 PM did not write it again **[seen]**. The log has no `MOZA.xml loaded` or `pp_RebindKeys`
> line, so how the profile was loaded is not shown. Step 2, run at 4:31 PM: 136 OK, 0 mismatch,
> 0 input-diff, 0 leftover, and 8 `NOT-IN-EXPORT` **[seen]**: the 3 stock-equal, the two clears of
> `reference/ISSUES.md` item 30, the docking clear, the cargo clear, whose slot the game now holds
> empty (from 2026-12-08 it held the clear with the old hold's `delayed_press`, §2.5), and
> `tractor_beam_rotate_y`, marked `gamepad`. So item 38's two knob actions and six of item 39's
> seven controller rebinds are loaded and accepted: the export holds the three shared actions'
> joystick and gamepad lines side by side, and `gp1_y` and `gp1_x` with `activationMode="press"`
> **[seen]**. The game did not take the tip: its action has no gamepad slot in the game's file, and
> the line came out of `MOZA.xml` the same day, as item 39's table decided. After that, step 1:
> 143 OK (one action fewer), 0 unknown, 0 wrong-map, 0 multi-bind, no `PAD-INPUT`, the same ghost
> lists, and *Gamepad rebinds in this profile: 6*; step 2: the same 136 OK, 0 mismatch,
> 0 input-diff, 0 leftover, and 7 `NOT-IN-EXPORT`, the usual set from now on **[seen]**. The log
> lists two joysticks, the AB6 as joystick 0 and the MTQ as 1, and the export gives instance 1 =
> AB6, 2 = MTQ, and instance 3 with no device (§1) **[seen]**. In a ship, detent 5 took the user
> into the Golem OX's tractor view that afternoon (§4 *Mode switching & LAMP*); the controller
> block is not yet used.
>
> **Later on 2026-12-14, after the user's try on foot:** the user loaded `MOZA.xml` again at
> 5:23 PM and the game wrote its saved profile then **[seen]**; against it, step 2 gave the same
> 136 OK, 0 mismatch, 0 input-diff, 0 leftover and 7 `NOT-IN-EXPORT` **[seen]**. Then `MOZA.xml`
> changed: the hand-held tractor beam's controller block moved to the user's second pick
> (`reference/ISSUES.md` item 39): push on `gp1_y` and pull on `gp1_shoulderr`, each
> `activationMode="all"` with `holdTriggerDelay="0.15" holdRepeatDelay="0.12"`, roll up on
> `gp1_shoulderl+thumbr_up` and a new roll down on `gp1_shoulderl+thumbr_down`: 124 bindings +
> 16 clears across 23 actionmaps on the rig, and 7 controller rebinds. Step 2, against the saved
> profile of 5:23 PM, before any load of the change: 133 OK, 0 mismatch, 3 input-diff, 0 leftover,
> and 8 `NOT-IN-EXPORT` **[seen]**. The three differ on the gamepad side only: the push in its mode
> (`all` in the file, `press` in the game), the pull in its input and mode (`gp1_shoulderr` with
> `all`, against `gp1_x` with `press`), and the roll up in its input (`gp1_shoulderl+thumbr_up`,
> against `gp1_shoulderl+shoulderr`); the eighth `NOT-IN-EXPORT` is the new roll down, marked
> `gamepad`. Step 1, run after the game closed (6:16 PM): 144 OK, 0 unknown, 0 wrong-map,
> 0 multi-bind, no `PAD-INPUT`, the same two ghost lists, and *Gamepad rebinds in this profile: 7*,
> where `gp1_shoulderr` shares on foot with *Interaction Mode* and no line names `gp1_x` any more
> **[seen]**. After the next load every action should be `OK` with the usual 7 `NOT-IN-EXPORT`,
> and the saved profile should hold no `gp1_x` and no `gp1_shoulderl+shoulderr`; whether it writes
> the pacing attributes back is read by hand, since no tool compares them. Item 39 says what each
> other result means.
>
> **After the 6:15 PM quit on 2026-12-14:** the change was still **not loaded** then (it was at
> 7:37 PM, the next entry). The session that
> started at 5:20 PM loaded `MOZA.xml` once, at 5:23 PM, before the change reached the profile at
> 5:55 PM, and the game wrote its saved profile again at the 6:15 PM quit **[seen, the log and the
> file's time]**. Step 2 against that saved profile gives what it gave before the load: 133 OK,
> 0 mismatch, 3 input-diff (the same three), 0 leftover and 8 `NOT-IN-EXPORT` **[seen]**, and the
> saved profile still holds `gp1_x` and `gp1_shoulderl+shoulderr` with no pacing attribute
> **[seen]**. So nothing about the game taking the second layout was known yet: one load was still
> needed.
>
> **State after the 7:37 PM load on 2026-12-14:** the user loaded `MOZA.xml` from the Options menu
> (*Keybindings > Control Profiles > Load*), before going into the universe, in the session that
> started at 7:36 PM; their capture of the dialog shows the GamePad row's list open on None, with
> `1: N/A`, the controller, below it (§2.5) **[seen]**. The game wrote its saved profile at 7:37:13
> PM; the log has no load line **[seen]**. Step 2, run at about 7:38 PM and again at 7:39 PM:
> 137 OK, 0 mismatch, 0 input-diff, 0 leftover, and the usual 7
> `NOT-IN-EXPORT`, "The game holds exactly what MOZA.xml declares." **[seen]**. The saved profile
> holds `gp1_y` and `gp1_shoulderr` with `activationMode="all"` and **neither** `holdTriggerDelay`
> nor `holdRepeatDelay`, and `gp1_shoulderl`, `gp1_shoulderl+a`, `gp1_shoulderl+thumbrx`,
> `gp1_shoulderl+thumbr_up` and `gp1_shoulderl+thumbr_down`; no `gp1_x` and no
> `gp1_shoulderl+shoulderr` **[seen]**. So the second layout of `reference/ISSUES.md` item 39 is
> loaded and accepted, not yet used on foot, and the game does not keep the pacing attributes in its
> saved profile (§2.3). Step 1 was not run again: the game was running, and the change since its
> run at 6:16 PM is in comments only. The log lists two joysticks, the AB6 as joystick 0 and the MTQ
> as 1, and the export gives instance 1 = AB6, 2 = MTQ, and instance 3 with no device (§1)
> **[seen]**.
>
> **State after the 10:03 AM quit on 2026-12-15:** `MOZA.xml` changed after the 7:37 PM load: the
> controller block's third layout (`bd07f02`, committed 9:20 AM; `reference/ISSUES.md` item 39),
> pull on `gp1_shoulderl` with `all`, push still on `gp1_y`, and `gp1_ ` clears on the four rotate
> actions and on reset rotation's gamepad line. In the session that started at 8:34 AM the log has
> `MOZA.xml loaded. Enjoy!` at 9:25:35 AM and no `pp_RebindKeys` line **[seen]**, from a load in the
> Options menu **[told]** (so a menu load can leave the line, §2.5); the user then reported "LB pulls smooth now" **[told]**. The game wrote its saved profile at the 10:03:37 AM
> quit **[seen]**: `tractor_beam_decrease_distance` `js1_ ` + `gp1_shoulderl` `all`,
> `tractor_beam_increase_distance` `js1_ ` + `gp1_y` `all`, `tractor_beam_reset_rotation`
> `js2_button57` alone, and no rotate action: the gamepad clears emptied the slots the game held,
> the first proof that a `gp1_ ` clear works (§2.5). Step 2 at 10:04 AM, before the validator's
> rule for an emptied slot: 132 OK, 0 mismatch, 1 input-diff (`tractor_beam_reset_rotation`:
> `MOZA=[js2_button57, clear (gp1_)]  GAME=[js2_button57]`), 0 leftover and 11 `NOT-IN-EXPORT` (the
> usual 7 and the four rotate actions, marked `gamepad`) **[seen, by the lead]**. With the rule
> (T851), at about 10:07 AM against the same files: 133 OK, 0 mismatch, 0 input-diff, 0 leftover,
> 11 `NOT-IN-EXPORT`, exit 0, the reset listed under *Clears held as an empty slot* **[seen]**. The
> 11 are the usual set from now on. The log lists two joysticks, the AB6 as joystick 0 and the MTQ as
> 1, and the export gives instance 1 = AB6, 2 = MTQ, and instance 3 with no device (§1) **[seen]**.
>
> **Later on 2026-12-15:** `MOZA.xml` changed again (loaded in the session of 5:35 PM, the next entry): the controller block's fourth
> layout (`9b20bf9`, about 10:05 AM; `reference/ISSUES.md` item 39): *Interaction Mode*
> (`player_choice`, `pc_interaction_mode`) gets `gp1_y` beside its `js1_ ` clear, the push moves to
> `gp1_shoulderr` with `all` and no pacing attribute, the pull and the five clears stay: 124
> bindings + 16 clears across 23 actionmaps on the rig, and 3 controller rebinds + 5 controller
> clears. Step 1, game closed (10:09 AM): 144 OK, 0 unknown, 0 wrong-map, 0 multi-bind, no
> `PAD-INPUT`, the same two ghost lists, exit 0, and *Gamepad rebinds in this profile: 8* (the three
> rebinds and the five clears; `gp1_y` on *Interaction Mode*, mode `hold+release`, "replaces stock:
> shoulderr"), with no `shares on foot:` line **[seen]**. Step 2 against the saved profile of
> 10:03 AM: 131 OK, 0 mismatch, 2 input-diff (`pc_interaction_mode`: `gp1_y` not held;
> `tractor_beam_increase_distance`: `gp1_shoulderr all` against `gp1_y all`), 0 leftover, 11
> `NOT-IN-EXPORT`, exit 1 **[seen]**. After the next load every action should be `OK`, the reset
> still under *Clears held as an empty slot*, with the usual 11 `NOT-IN-EXPORT`.
>
> **State after the 6:24 PM quit on 2026-12-15:** both steps pass, and the controller block's fourth
> layout (`9b20bf9`; `reference/ISSUES.md` item 39) is loaded and accepted. The log of the session
> that started at 5:35 PM has no `MOZA.xml loaded` and no `pp_RebindKeys` line **[seen]**; the saved
> profile of the 10:03 AM quit held the third layout, and no session ran between the two (the log
> backups) **[seen]**, so the profile was loaded in that session, most likely from the Options menu
> **[inferred]**. The game wrote its saved profile at the 6:24:38 PM quit **[seen]**:
> `tractor_beam_increase_distance` `js1_ ` + `gp1_shoulderr` `all`, `tractor_beam_decrease_distance`
> `js1_ ` + `gp1_shoulderl` `all`, `pc_interaction_mode` `js1_ ` + `gp1_y` with no mode,
> `tractor_beam_reset_rotation` `js2_button57` alone, and no rotate action. Step 2 (T924, and again
> at 6:33 PM): 133 OK, 0 mismatch, 0 input-diff, 0 leftover, 11 `NOT-IN-EXPORT` (the usual set),
> exit 0, the reset under *Clears held as an empty slot*, and "The game holds exactly what MOZA.xml
> declares." **[seen]**. Step 1, game closed (6:37 PM): 144 OK, 0 unknown, 0 wrong-map,
> 0 multi-bind, exit 0, *Gamepad rebinds in this profile: 8* **[seen]**. The user tried the layout
> on foot in that session: "all good", RB pushes and LB pulls smoothly, and Interaction Mode on Y
> works **[told]**. The log lists two joysticks, the AB6 as joystick 0 and the MTQ as 1, and the
> export gives instance 1 = AB6, 2 = MTQ, and instances 3 to 8 with no device, where the exports
> read before listed instance 3 alone **[seen]**; why it now lists six empty instances is not shown
> **[verify]**.

>
> **State on 2026-12-18:** `MOZA.xml` changed after the last load: twelve rebinds gain
> `activationMode="press"` (`reference/ISSUES.md` item 40); counts unchanged, 124 bindings + 16 clears
> across 23 actionmaps on the rig, and 3 controller rebinds + 5 controller clears. Step 1, game closed
> (6:05 AM): 144 OK, 0 unknown, 0 wrong-map, 0 multi-bind, exit 0, its output identical to the run before the
> change **[seen]**. Step 2 against the saved profile of the 6:38 PM quit on 2026-12-17, before any load:
> 121 OK, 0 mismatch, 12 input-diff (the twelve, each held on its input with no mode), 0 leftover, the
> usual 11 `NOT-IN-EXPORT`, exit 1 **[seen]**. After the next load every action should be `OK`; whether
> the game writes back `press` on *Toggle Missile Operator Mode*, where it equals the stock mode in
> 4.10, is not known, and if it does not the validator lists that action `INPUT-DIFF` **[verify]**.
>
> **State on the branch `prep-5.0-toggle-a`, 2026-12-18, for 5.0's LIVE day:** MTQ toggle A's six
> door and port actions move from `spaceship_general` to `seat_general` (`reference/ISSUES.md` item
> 41); counts unchanged, 124 bindings + 16 clears across 23 actionmaps (`spaceship_general` keeps
> *Flight / Systems Ready*). Step 1, game closed (about 6:29 AM): against LIVE's 4.10 files 138 OK,
> 0 unknown, 6 wrong-map (the six: 4.10 defines them in `spaceship_general` and `vehicle_general`),
> 0 multi-bind, exit 1, as expected on the branch; against the PTU build 13461600 (`--p4k` the PTU's
> `Data.p4k`) 144 OK, 0 unknown, 0 wrong-map, 0 multi-bind, exit 0; the two ghost lists the same in
> both **[seen]**. Step 2 against the saved profile of the 6:38 PM quit on 2026-12-17 (written by
> 4.10): 115 OK, 6 mismatch (the six, held in `spaceship_general`), 12 input-diff (item 40's press
> modes, not yet loaded), 6 leftover (the same six, held in `spaceship_general` and not declared
> there any more), the usual 11 `NOT-IN-EXPORT`, exit 1 **[seen]**. After the load on 5.0 the six
> should be `OK` in `seat_general`; whether 5.0 drops the saved profile's `spaceship_general` lines,
> whose actions it no longer defines there, or keeps them as `LEFTOVER` is not known **[verify]**.
>
> **State on 2026-12-18, 5.0 on LIVE (build `5.0.205.33738`, change 13468618):** the branch is merged,
> so `MOZA.xml` on `main` has toggle A's six in `seat_general`. Step 1 against LIVE's own files, game
> closed (5:20 PM): 144 OK, 0 unknown, 0 wrong-map, 0 multi-bind, no `PAD-INPUT`, exit 0, the same
> two ghost lists, and *Gamepad rebinds in this profile: 8* with no `shares on foot:` line **[seen]**.
> Of the profile's actions the catalog shows one other change from 4.10: the stock mode of *Toggle
> Missile Operator Mode* is `tap` now **[game]**. Not loaded in 5.0 yet, so step 2 waits for the first
> load and quit.
>
> **State after the first 5.0 session, 2026-12-18:** the user loaded the profile at the main menu
> before 5:56 PM **[told]**; the log has no `MOZA.xml loaded` and no `pp_RebindKeys` line **[seen]**.
> Step 2 at 5:56 PM, the game still running, and again after the 7:35 PM quit: 133 OK, 0 mismatch,
> 0 input-diff, 0 leftover, the usual 11 `NOT-IN-EXPORT`, exit 0, the reset under *Clears held as an
> empty slot*, and "The game holds exactly what MOZA.xml declares." **[seen]**. So item 40's twelve
> press modes and item 41's six actions in `seat_general` are loaded and accepted, and 5.0 kept none
> of the old `spaceship_general` lines. The log lists two joysticks, the AB6 as joystick 0 and the
> MTQ as 1 **[seen]**. On that flight (the Origin M60, Levski to Nyx I and back) neither toggle A nor
> any of the twelve but the camera-cycle press was used **[seen, the dashboard's recording]**; the
> NAV key and *Set Power Off* `agreed`, and nothing `differed`.
>
> **State on 2026-12-24, the hotfix `5.0.205.51942` (change 13486822, on LIVE since the evening of
> 2026-12-23):** nothing in the profile changed. Step 1, game closed (7:03 AM, and again at 7:10 AM):
> 144 OK, 0 unknown, 0 wrong-map, 0 multi-bind, exit 0, and the catalog the same but for its build line
> **[seen]**. Step 2 against the saved profile of the 8:20 PM quit on 2026-12-23, the first session on
> this build: 133 OK, 0 mismatch, 0 input-diff, 0 leftover, the usual 11 `NOT-IN-EXPORT`, exit 0, and
> "The game holds exactly what MOZA.xml declares." **[seen]**. The log lists the AB6 as joystick 1 and
> the MTQ as 2 in the dashboard's count, as usual **[seen]**.
>
> **State after the 6:06 PM load on 2026-12-24:** the user loaded the profile with the gimbal toggle's
> press mode and the hand mining tool's two controller lines (`reference/ISSUES.md` items 43 and 44) in
> the session of 6:01 to 6:55 PM; the game wrote its saved profile at 6:06:08 PM, and the log has no
> load line **[seen]**. Step 2: 134 OK, 0 mismatch,
> 0 input-diff, 0 leftover, 12 `NOT-IN-EXPORT`, exit 0 **[seen]**: the usual 11 and
> `weapon_change_mining_throttle`, which the game did not take. `attackSecondary` is held on
> `gp1_triggerl_btn` and `js1_button16` with `press` **[seen]**. The refused line then came out of
> `MOZA.xml`; nothing has to be loaded again, because the game never held it. After that, step 1, game
> closed: 145 OK, 0 unknown, 0 wrong-map, 0 multi-bind, exit 0, *Gamepad rebinds in this profile: 9*;
> step 2: 134 OK and the usual 11 `NOT-IN-EXPORT`, exit 0 **[seen]**.
>
> **State on 2026-12-29:** `MOZA.xml` changed after the last load: the Golem OX's tractor distance on js1 17 / 19 sets
> `activationMode="all"` (`reference/ISSUES.md` item 15). Step 1, game closed: 145 OK, 0 unknown, 0 wrong-map, 0 multi-bind,
> exit 0. Step 2, before any load: 132 OK, 2 input-diff (the two, held with no mode), 0 leftover, the usual 11
> `NOT-IN-EXPORT`, exit 1 **[seen]**. Loaded that afternoon: the saved profile of 2:29 PM gives 134 OK, 0 input-diff and
> the usual 11 `NOT-IN-EXPORT`, exit 0 **[seen]**.
