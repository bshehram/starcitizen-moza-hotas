# Issues & recommendations found in `MOZA.xml`

The dated issue log of the MOZA profile: every finding, change and open question about the
bindings, each with its reason and how it is known, from the first commit (June 2026) on. Items
1 to 31 were section 6 of root [`CLAUDE.md`](../CLAUDE.md) until 2026-11-30, when they moved here
with their numbers and their words, to keep that file under Claude Code's size limit.
"`reference/ISSUES.md` item N", anywhere in the repo, is item N here.

- **New items go at the end, numbered on** (34 is next). An item that leaves something open or
  waiting on the user also gets a line in the list in root `CLAUDE.md` §6; take the line off when
  the item settles.
- **Section numbers in the items are root `CLAUDE.md`'s** (§1.1, §2.5, §4, §10.3, §11), and
  "item N" is an item of this file. Paths in code spans are from the repo root.
- **Some sentences here are quoted.** `STATUS` in `tools/regen_cards.py` quotes whole sentences of
  items as `{'In': 'reference/ISSUES.md item N', 'Text': ...}`, and `dashboard/tests/test_rig.py`
  checks that each occurs exactly once in this file and root `CLAUDE.md` together, in the item
  named. Rewrite a quoted sentence only together with its quote, then regenerate (root
  `CLAUDE.md` §8.3, §8.5).

---

1. **✅ Fixed - `v_toggle_mining_mode_fracture` (`js1_button18`) was invalid** (not a real action). Swapped to `v_toggle_mining_mode` as a placeholder; proper mining wiring is deferred. *(See Mining table + note.)*
2. **✅ Fixed - `fire_guns0` / `fire_guns1` comments corrected** - they're weapon **groups 1/2**, not trigger stages. The bindings themselves were always fine. *(See Weapons note.)*
3. **✅ Fixed - `v_toggle_jump_request` comment clarified** as inter-system jump-point travel (distinct from in-system quantum, `v_toggle_qdrive_engagement`). Binding unchanged.
4. **Doubled door bindings** (`js2_button25` = unlock+open, `js2_button26` = lock+close) fire two actions per press by design. Intended as "open up / seal up" buttons - just be aware both fire.
5. **✅ Combat + multi-mode pass (js1 + WPN hat) - superseded 2026-11-26 by item 22** (power moved to the AB6 wings, the banks to the MHG right hat, shield faces to the WPN hat): the **power-pip triangle moved to the MTQ "WPN" hat** (`js2_button52–56`), **replacing the shield-faceting** that only worked on Size-3-shield ships (see *Countermeasures*) - pips work on every ship. The freed **AB6 wings (`js1_button49–56`) are now a multi-mode bank**: secondary target-acquisition in combat, mining modules + jettison in Mining, focus/fire/gimbal/axis/structural in Salvage. The **MHG rocker (22/23)** also gains stepped salvage beam-spacing. **MHG grip fully bound (1–29).** Earlier work: coolie hat (25–29) = target acquisition, right hat ↓/← (14/15) = sub-target/attacker back. Removed the dead `v_toggle_mining_mode` placeholder. *(In-game verifies: `v_engineering_assignment_*` and `v_target_pin_selected` action maps - see §4 notes.)*
6. **✅ Fixed - AB6 levers are mixed-mode, not button-only:** an earlier doc claimed the "Slider"/"Dial" levers (57–62) were 3-position button-only "not an analog axis." They are **mixed-mode** (3 detent buttons **plus** an analog axis, `js1_slider1`/`js1_slider2`). Corrected in §1 and §3.2. *(2026-11: which of the two they emit turned out to be a per-lever MOZA Cockpit setting - both were found on Button Mapping, i.e. buttons only; see §1.1.)*
7. **Only remaining free js1 hardware = the two AB6 levers (57–62), deliberately unbound:** maintained set-and-hold levers suit neither momentary combat actions nor the wing power panel (a held detent would fight the pip taps). Reserved for a future **modal/analog** use (e.g. a multi-role analog value) - confirm which axis is `js1_slider1` vs `js1_slider2` in `joy.cpl` first. **MTQ (js2)** remains essentially full (only the rocker center 22, slider detents 31/36-40/43, and the throttle axes `js2_rotx`, `js2_rotz` and `js2_z` are intentional gaps).
8. **Device-instance fragility:** see the warning in §1 - keep USB enumeration order stable so `js1`/`js2` don't swap.
9. **✅ Actionmap-correctness review (vs the game's own export):** validated every binding against `…\Profiles\default\actionmaps.xml` (the game's normalized export) using [`tools/validate_actionmaps.py`](../tools/validate_actionmaps.py) - the game **drops** any action placed in the wrong map, so its export is an authoritative oracle (and the catalog's *keyword category* is **not** the actionmap). Two issues fixed: **`v_target_pin_selected`** moved `spaceship_targeting_advanced`→**`spaceship_targeting`** (the game dropped pin from the *advanced* map, so pinning a target did nothing), and **`view_restore_defaults` removed** (it sat in `spaceship_view`, where the game drops it - it was dead; the cockpit recenter-on-cycle is `v_view_cycle_fwd`'s own behavior). Every other bound action sits in the actionmap the game files it under. Authoritative local sources + the re-check workflow are in **§10**. *(A separate experiment - driving advanced-camera FoV from the throttle dial - was abandoned: `view_enable_camview_mode` engages the sticky cinematic/Director camera, the wrong tool for in-flight zoom; the dial's existing `v_view_dynamic_zoom_rel_*` cockpit zoom is the ceiling.)*

10. **✅ Alpha 4.10.3 review (2026-11-20, build `4.10.201.48085`) - validated against the game's own files.** With starbinder gone (domain expired), every binding was checked against `defaultProfile.xml` extracted from `Data.p4k` by the new [`tools/gamedata.py`](../tools/gamedata.py). Result: **all 119 existing bindings are valid in this build and sit in the correct actionmap** - no action was renamed or moved under the profile. (Renames that did *not* affect it: `v_ifcs_toggle_gravity_compensation` → `v_ifcs_gravity_compensation_toggle`; `v_invoke_docking` / `v_toggle_docking_mode` → `v_toggle_docking_request`.)
11. **✅ Fixed - stock joystick defaults were still live under the profile (§2.5).** The check exposed something the export-based validator structurally can't: game defaults on `js1` that the profile never overrode. Two overlapped single-purpose buttons and were cleared - *Landing System (Toggle)* on the sub-target hat (`js1_button12`) and *Interaction Mode* on trigger stage 2 (`js1_button6`). Eight more (the ground-vehicle driving set) were cleared so the rig is inert in ground vehicles such as the Ursa, which are driven on the Xbox controller. Full list, and the defaults deliberately kept, in §4 *Cleared game defaults*. **Not yet flight-tested.**
12. **✅ Fleet tuning (§11):** added *Docking (Initiate)* on a tap of "AP" for the Liberator's docking collar, and brought back *Request Cargo Loading* as a hold on "ALT" for C2 / Golem OX hauling. No existing binding moved.
13. **✅ Fixed - `MOZA_BINDINGS.html` had keypad 8/10 backwards** (it missed the June ATC↔Autoland swap). Corrected with the new tap/hold functions.
14. **Partly settled - shield faces on the S3-shield ships: they work in the Corsair; the crewed ships are open.** The Liberator carries Size 3 shields (confirmed in the game files). Since the 2026-11-23 rebuy, the Wiki API also lists S3 *Quadrant* shields on the **Perseus** (2x), **Ironclad Assault** (4x) and **Corsair** (1x) **[ref]**. So four ships in the fleet, not one, are where `v_shield_raise_level_*` could do anything (the C2, which also had them, left on 2026-11-22). They stay unbound: there is no free hat in an always-active map, and the power-pip triangle already covers shield strength. Revisit if face management turns out to matter on any of the four. Check first whether the pilot seat controls the faces on the crewed ships. **Update 2026-11-26:** bound on the freed "WPN" hat as a trial (item 22). **Update 2026-11-28:** all five work in the Corsair, by the user's report: the four raises (js2 53 to 56) and the reset on the hat press (js2 52). The seat was not stated and is taken to be the pilot's. Still open: whether the pilot seat owns the faces on the crewed Liberator, Perseus and Ironclad Assault, and the top and bottom faces, which are not bound.
15. **Open - Golem OX tractor beam.** The OX has a deployable tractor turret and, in the game files, a *salvage* controller, so its tractor may run through Salvage operator mode (trigger = *Toggle Fire Focused*). `tractor_beam_vehicle_increase/decrease_distance` (in `spaceship_salvage`) are unbound on the rig - mouse wheel / gamepad shoulders only. Check in-ship which mode drives it before binding; the MHG right hat ↑/↓ (12/14) is the natural spot if targeting is inactive in that mode. **Update 2026-11-26:** trial binding on the MHG lower hat ↑/↓ in Salvage mode (item 22); test it in the OX. **Update 2026-12-05:** still untried; three more tractor-beam actions joined it as a trial, and the stock on-foot distance pair on js1 3 / 4 is cleared (item 33).

16. **✅ Reverse throttle is now proportional (2026-11-20; superseded on the evening of 2026-11-26, when reverse went to the stick press alone and the axis was unbound - item 24).** Reverse used to be the rear-detent **button** `js2_button34`, so crossing the idle detent meant instant full reverse. MOZA Cockpit 1.5.48's *Throttle Detent Setup* has a **Reverse Thrust** mode that turns the travel behind the idle detent into its own axis (Z / RZ); `v_strafe_back` now sits on `js2_rotz`. The device steps and the calibration trap ("rev idle" goes just behind the detent, **not** at the rear stop) are in §1.1. Axis behavior was confirmed in MOZA Cockpit (0 at the detent, 65535 at the stop); a first flight the same day (Avenger Titan) had it working with no invert - the fallback is in the §4 row. This supersedes the old "reverse is binary by necessity" note: that was true of the software of the time, which had no way to give the rear travel its own axis.

17. **⚠ Game option with a backwards label - "Defaults → Flight → Decoupled On" (found 2026-11-20, build `4.10.201.48085`).** Tested by the user across three launches: with the menu on **Yes** the ship spawned **coupled**; on **No** it spawned **decoupled**. The stored value is honest - `IFCS_Setting_CoupledEnabled` in `…\user\client\0\Profiles\default\attributes.xml`, where `1` = coupled (the game's default, so the entry is simply absent) and `0` = decoupled. The user wants to start **coupled**: menu on *Yes*, no `…CoupledEnabled = 0` line in the file. Two things learned about that file: the game drops an entry once it equals the default, so a missing setting is not readable from it; and hand-edits made with the game closed are picked up at the next launch. Re-check the label's sense after a patch before trusting either reading.

18. **✅ Fixed - the mining fracture/extract switch shared a button with an always-live action (2026-11-21).** `v_toggle_mining_laser_type` (*Switch Mining Laser (Toggle)*, the fracture ↔ extraction switch - the game's own hint strings are *Laser Type (Fracture / Extract)*) sat on `js1_button4` together with `v_toggle_missile_mode`. That second action is in `seat_general`, which is not operator-gated, so in Mining mode one press fired both. The user reported they could not get the laser mode to switch in the Golem. The switch now lives on the MHG upper rocker **center** (`js1_button24`), whose only other binding is *Aim Mode - Cycle* in the operator-gated `spaceship_weapons`. `js1_button4` is now missile-mode toggle only. The doc had also mis-described the action as "switch laser heads/modules". `gamedata.py check` passes (131 OK, no new ghost on button 24). **Confirmed in flight by the user (2026-11-28):** the rocker center switched the laser mode on all three ARC-L4 runs of 2026-11-27 in the Golem.

19. **✅ Salvage "mode" press moved to the rocker center for the Gatac Hyun (2026-11-22).** The user asked for the button that switches the mining laser between fracture and extraction to also switch salvage between scraping and fracturing, for a trial of the **Gatac Hyūn** (mining + salvage hybrid, *Flight ready* in 4.10.3 per the wiki). What was found:
    - **[game]** The game has no single "scraping ↔ fracturing" switch. Hull scraping is the salvage **heads** (trigger = *Toggle Fire Focused*). Fracturing and disintegrating belong to a separate **structural salvage** tool whose HUD strings call its modes *Fracture Field*, *Disintegration Field* and *Suction*; *Cycle Structural Salvage Modes* cycles them. Its fire actions were already bound: *Toggle Fire Fracture* = left hat → (`js1_button8`), *Toggle Fire Disintegrate* = left hat ← (`js1_button10`).
    - **[ref]** The wiki's port list gives the Hyun two salvage arms with S2 Baler heads, each carrying a hardware-locked Abrade scraper module, plus an `S1SalvageDisintegrationArea`, the same layout as the Salvation. Guides describe right mouse (*Cycle Tool Mode*, `v_salvage_cycle_modifiers_focused`) as swapping scraper attachments, not switching to fracture. With one locked module per head it likely has nothing to cycle on the Hyun. It stays on left-hat press (`js1_button11`).
    - **Change:** `v_salvage_cycle_modifiers_structural` moved from AB6 right wing 4 (`js1_button56`) to the rocker center (`js1_button24`), the mining fracture/extract button. Wing 4 is now free in Salvage mode. `gamedata.py check` passes (131 OK, no ghost on 24 or 56). The Hyun's vehicle definition in `Data.p4k` could not be read (not plain zstd, the same for the Salvation's in this build), so its exact structural tool is unconfirmed. **Not yet tried in-ship.** If the rocker center does nothing on the Hyun, check whether the structural tool must be focused first (*Focus Fracture tool*, `v_salvage_focus_fracture`, unbound).

20. **✅ Strafe and target acquisition swapped places (2026-11-23).** The user found the target-acquisition cluster on the MHG top mini-stick (js1 25–29) "barely used". Strafing and the decoupled toggle, which sat on the MTQ "COM" hat (js2 57–61), felt like they belonged on the stick. The two clusters swapped direction for direction:
    - **MHG mini-stick:** ↑ 25 strafe up · ↓ 27 strafe down · → 26 strafe right · ← 28 strafe left · press 29 decoupled toggle.
    - **MTQ "COM" hat:** ↑ 61 cycle all fwd · ↓ 60 cycle all back · → 58 closest hostile · ← 59 cycle pinned fwd · press 57 pin target. *Pin Selected Target* stays in `spaceship_targeting`.
    - Both clusters are in always-live (`spaceship_movement`) or combat-only (`spaceship_targeting*`) maps and no other binding used these ten buttons, so nothing doubles up.
    - `gamedata.py check` passes: 131 OK, 0 unknown, 0 wrong-map, no ghost on js1 25–29 or js2 57–61.
    - Strafing now depends on the mini-stick being in **Button Mapping** mode (§1.1).
    - Clicking the stick in while strafing toggles decoupled mode.
    - **Loaded and validated in-game on 2026-11-26** (`validate_actionmaps.py` after each load of that day, §10.3). **Not reported from a flight since.**
    - *Update 2026-11-26 (item 21):* the stick press 29 is now full reverse, and the decoupled toggle went back to the MTQ "COM" hat press (tap; hold = pin).
    - *Update 2026-11-28 (item 30):* the decoupled toggle left the rig, and the COM hat press is a tap to pin.

21. **✅ Full reverse on the MHG stick press; decoupled back on the MTQ "COM" hat press (2026-11-26). The two-rebind reverse described here failed on load - see item 23.** The user asked for three things:
    - **Reverse on button 29.** The user wanted **both**: full reverse instantly on the stick press, and the proportional reverse on the throttle lever behind the detent (item 16).
      - The first commit wrongly moved the axis off, on the old belief that an action holds one joystick input. The game files disprove that: `layout_all_blank.xml` clears js1, js2 and js3 separately on every action (§2.5).
      - `v_strafe_back` now carries **two rebinds**: `js2_rotz` (proportional) and `js1_button29` (held = full).
      - The game offers no separate "full reverse" action. The only other reverse-related action, *Throttle - Forward / Back Invert*, flips a half-axis instead.
      - The user's complaint about the axis was really the forward creep below.
    - **Decoupled toggle onto the throttle unit,** "near the ESP or wherever you recommend". The MTQ has no free buttons (item 7), so it shares a press:
      - **First try: keypad A4** (tap = decoupled, hold = LAMP with `delayed_press`). **Rejected by the user** within the hour: they use LAMP far more than decoupling and want A4 to be LAMP alone. Lesson: LAMP is a frequently used control on this rig.
      - **Final: the "COM" hat press** (`js2_button57`), decoupled's home before 2026-11-23. **Tap = decoupled** (stock `tap`). **Hold = pin target** through the game's own hold action `v_target_pin_selected_hold` (stock `delayed_press`, in `spaceship_targeting`), which replaces the tap version `v_target_pin_selected`. No attributes needed - the same split as the "AP" key (dock / autoland).
      - Other options offered: the SPD key's free tap (hold = quantum), or an AB6 base lever as a coupled / decoupled switch using `v_ifcs_vector_decoupling_on` / `_off`.
    - **Forward creep at idle.** The user reported the ship sometimes inching forward with the throttle resting in the idle detent. That is the **forward** axis (`js2_roty`) reading a hair above zero in the detent's slack. It is fixed on the device, not in the profile: redo the MTQ **Idle** calibration a few mm forward of the detent (§1.1). **Done the same day:** Idle at ~15 % of travel, with the detent resting at ~13 %. An SC-side deadzone can't help, because SC's axis options are center-symmetric and would act at mid-throw.
    - `gamedata.py check` passes: 131 OK, 0 unknown, 0 wrong-map, no ghost on `js1_button29`, `js2_button4` or `js2_button57`.
    - **Not yet loaded in-game or flown.** After loading, run `validate_actionmaps.py` and check the export:
      - `v_strafe_back` should be listed with **both** `js2_rotz` and `js1_button29`. If only one survives, the game does limit an action to one joystick input after all, and this needs rethinking.
      - The decoupled toggle and `v_target_pin_selected_hold` should both be on `js2_button57`, and LAMP on `js2_button4` with no activation mode.
    - *Update 2026-11-28 (item 30):* the decoupled toggle is off the rig, and the COM hat press is pin on a tap again.

22. **✅ AB6 wings became a power panel; mining / salvage banks moved to the MHG right hat (2026-11-26).**
    - **The user's decisions:**
      - Left wing 49–51 = power toggles weapons / thrusters / shields (from MTQ A1–A3), 52 = assignment reset.
      - Right wing 53–55 = assignment taps weapons / engines / shields, mirroring the left wing, and 56 = shields to max (hold). These four came off the MTQ "WPN" hat.
      - The eight combat target-cycle bindings on the wings were deleted. The user never used them; general cycling is on the COM hat and the MHG hats.
    - **The consequence:** `spaceship_power` is always live, so the wings could no longer double as the Mining (49–52) and Salvage (49–55) banks. One press would have fired both, e.g. module 2 would also have cut thruster power.
    - **The plan:** written by a separate Fable 5.2 session at the user's request, checked here against the catalog and the game-data tool, then approved by the user.
      - Mining and salvage banks go to the **MHG right hat** (12–16), whose combat role is unchanged. Reason: when mining, the throttle hand is on the FLAPS lever, and head focus joins the left hat's salvage fire on the stick hand.
      - The alternative, the banks on the MTQ "WPN" hat, was offered and declined.
      - Jettison is alone on MTQ **A1**; salvage fire left / right are on **A2 / A3**.
      - Shield faces go on the freed "WPN" hat (item 14). The vehicle tractor distance is a trial on the MHG lower hat ↑/↓ in Salvage mode (item 15).
    - **Extras the user chose:**
      - Jettison needs a hold (`delayed_press`).
      - A `js1_ ` clear on *Autoland*: its stock js1 hold sits on right hat ↑, which the plan made busier. **Removed the same day (item 23):** it replaced the Autoland binding.
      - The tractor trial above.
    - **Counts:** 121 bindings + 11 clears across 21 actionmaps. `gamedata.py check`: 130 OK, 0 unknown, 0 wrong-map. No ghost on js1 12–19 or 49–56; the ghost list is otherwise unchanged.
    - **Not yet loaded in-game or flown.** After loading, `validate_actionmaps.py` should show:
      - the eight power actions on js1 49–56;
      - shield faces on js2 52–56;
      - jettison on `js2_button1` with `delayed_press`;
      - `v_autoland` with both `js2_button10` and `js1_ ` (wrong - it kept only the clear, item 23).
    - **Things to test in-ship:**
      - the OX tractor in Salvage mode;
      - the salvage bank (Salvation / Hyūn).
    - **Tested since:** module activation on the right hat works in the Golem (slots 1 and 2). The user's report of 2026-11-28: they used it on all three ARC-L4 runs of 2026-11-27.
    - **Also tested since:** the shield faces on the "WPN" hat, raises and reset, work in the Corsair (the user's report of 2026-11-28, item 14).
    - *Update 2026-11-28 (item 29):* the user swapped 49–51 with 53–55, so the assignment taps now sit on the left wing above the reset and the power toggles on the right wing above shields to max.

23. **✅ Fixed - the first load of the 2026-11-26 rework lost two bindings and left nine old ones behind (2026-11-26).**
    - **What the user saw:** after loading the profile, the throttle no longer reversed behind the idle detent. The stick press (29) reversed fine, and so did the AB6 wing power panel.
    - **Cause 1 - one joystick input per action (§2.5).** The game's export after the load held only the *last* rebind of each two-rebind action:
      - `v_strafe_back` = `js1_button29` only. The `js2_rotz` axis was gone.
      - `v_autoland` = the `js1_ ` clear only. The "AP" hold was gone; the user had not noticed yet.
    - **Cause 2 - loading is an overlay (§2.5).** Nine bindings deleted from the file earlier that day were still in the export:
      - the tap *Pin Selected Target* on `js2_button57`, so a tap of the COM hat press toggled decoupled **and** pinned;
      - the eight wing target-cycle actions on `js1_button49–56`, each firing together with a power-panel button.
    - **Why the tooling missed it:** `validate_actionmaps.py` compared actionmaps only, never inputs. `gamedata.py check` did not look at rebind counts.
    - **Fixes:**
      - `v_strafe_back` is `js2_rotz` alone again (proportional reverse, as flown 2026-11-20).
      - The `js1_ ` clear on `v_autoland` is removed. The js2 rebind already replaces the stock js1 default.
      - **Stick-press full reverse is now a trial on a different action:** `v_strafe_longitudinal` (*Throttle - Forward / Back*) on `js1_button29`, with `<flight_strafe_longitudinal invert="1"/>` in the js1 `<options>` so the button's full deflection points backward.
        - Unverified. Whether a button drives this axis action, and whether the invert applies to a button, are both guesses.
        - If the press thrusts forward or does nothing, remove both lines.
        - Other routes considered: MOZA Cockpit 2.0.0.111 shows no button-to-keyboard mapping in its install files (the action's keyboard slot, stock `S`, is separate and free). *Throttle - Forward / Back Invert* only flips the throttle half-axis while held, so it is not an instant full reverse.
      - The nine leftovers were deleted from `…\Profiles\default\actionmaps.xml` with the game closed. Backup: `actionmaps.xml.before-leftover-cleanup-2026-11-26.bak` in the same folder.
      - `gamedata.py check` gained `MULTI-BIND`. `validate_actionmaps.py` gained `INPUT-DIFF` and `LEFTOVER` (§10).
    - **State:** `gamedata.py check` gives 131 OK, 0 unknown, 0 wrong-map, 0 multi-bind. The validator against the cleaned export gives 0 leftovers and 2 input-diffs (`v_strafe_back`, `v_autoland`), which is the game still holding the bad load.
    - **Reloaded and validated the same day (1:09 PM):** `validate_actionmaps.py` gives 128 OK, 0 mismatch, 0 input-diff, 0 leftover, and the usual 3 stock-equal `NOT-IN-EXPORT`. The export lists `v_strafe_back` = `js2_rotz`, `v_autoland` = `js2_button10` and `v_strafe_longitudinal` = `js1_button29`.
      - The game wrote `<flight_strafe_longitudinal invert="1"/>` under **both** joystick instances, as it already did with `flight_view_pitch`. So a per-instance option in the file ends up on every joystick. Harmless here: nothing on js2 is bound to that action.
      - That session was the first after the USB re-wire (stick base and throttle moved to other ports, no hubs). The game still enumerated AB6 = joystick 1, MTQ = joystick 2, Razer keyboard = 3.
    - **Flown 2026-11-26 (Golem, New Babbage → ARC-L4 → MIC-L2), the user's report:** the throttle's reverse behind the detent works. The stick press does **not** reverse (item 24). Autoland on the "AP" hold and the rest of the rework were not reported then. **Autoland on the "AP" hold works** (the user, 2026-11-28, after the Golem runs of 2026-11-27).

24. **✅ Reverse is the MHG stick press alone; the throttle's reverse axis is unbound (2026-11-26).**
    - **The user's flight report that afternoon:** after the corrected reload, the press on `v_strafe_longitudinal` does nothing for reverse. Reverse works only on the throttle lever.
    - **Why [game]:** in `defaultProfile.xml`, `v_strafe_longitudinal` has no `onPress` / `onRelease` (it is axis-only), so a button bound to it never fires. `v_strafe_back` is the only reverse action with press / release triggers, and it holds one joystick input, the throttle axis (§2.5).
    - **The user's decision that evening:** `v_strafe_back` goes to the stick press (`js1_button29`), held for full reverse, and the throttle's reverse axis `js2_rotz` is left unbound. Their reasons: the lever can rest in the idle detent, and they never have to pull it through the detent lock, which they found annoying. This is the arrangement that reversed fine on the first 2026-11-26 load (item 23).
    - **Removed from `MOZA.xml`:** the `v_strafe_longitudinal` binding and its `<flight_strafe_longitudinal invert="1"/>` option. The game's saved profile still held both from the last load. With the user's OK and the game closed, they were deleted from `…\Profiles\default\actionmaps.xml` that evening: the `<action>` block and the option line under each joystick instance. Backup: `actionmaps.xml.before-reverse-cleanup-2026-11-26.bak` in the same folder.
    - **State:** `gamedata.py check` gives 130 OK, 0 unknown, 0 wrong-map, 0 multi-bind. `validate_actionmaps.py` gives 126 OK, 0 leftover and one input difference (`v_strafe_back`: the game still holds `js2_rotz`), which loading the profile clears. That was the state when it was written.
    - **Loaded and validated the same evening.** `Game.log` shows `MOZA.xml loaded` at 6:29 PM. After the 8:29 PM quit, `validate_actionmaps.py` gives 127 OK, 0 mismatch, 0 input-diff, 0 leftover and the usual 3 stock-equal `NOT-IN-EXPORT`. The export lists `v_strafe_back` = `js1_button29`. The session flew the Corsair (New Babbage → ARC-L1 → Wala → New Babbage) and the Golem (New Babbage → Wala → MIC-L5). 
    - **Confirmed in flight (user, 2026-11-26 night):** "pressing the coolie hat button goes in reverse now".
    - **Options weighed on the way, none of them bound:**
      - *Throttle - Forward / Back Invert* (`v_strafe_longitudinal_invert`, press / release, unbound) on the press. Its description reads "Inverts Strafe Longitudinal Absolute Axis Half (Neutral - Backward)", so while held it should make the throttle's forward travel act as reverse: reverse at whatever the lever is set to, nothing at idle. Whether it acts on a throttle bound to `v_strafe_forward` is unknown. **Rejected by the user (2026-11-26), untried:** they don't want the forward throttle turned into reverse.
      - A helper program that turns button 29 into the keyboard `S` key while held. `S` is the stock keyboard binding of `v_strafe_back`, and the keyboard slot is separate from the joystick one (§2.5). It needs software running beside the game; nothing is installed.
      - Give the press another job, or leave it empty. Anything on it also fires when the stick is clicked in while strafing.
    - **Spacebrake on the press: considered and dropped the same day.** The user first chose it, then decided the MTQ switch's spring-return position (`js2_button51`) is the best place for the brake. The edit was reverted before any commit. Don't suggest moving the brake again.
    - **Further candidates put to the user for the press (2026-11-26), not taken:** *Boost* (`v_afterburner`; it would leave the MTQ face button `js2_button65` free), *Enable / Disable Target Padlock (Toggle, Hold)* (`v_look_ahead_start_target_tracking`, unbound, untried), or nothing.

25. **✅ The throttle's power band is between its two detents (2026-11-27, a device change; no binding changed).**
    - **What the user wanted:** with reverse on the MHG stick press (item 24) the lever never goes behind the idle detent. So they asked for the forward throttle to run only between the detents: zero resting in the idle detent, full power at the forward detent, without pushing past it. Before, the forward detent gave about 75 % and the last quarter lay beyond it.
    - **What they did in MOZA Cockpit (their report):**
      - ran MTQ → *Panel Axis Calibration* (the *Dual Throttle Calibration* dialog, which records the range the levers are swept through during a countdown) and swept only between the two detents;
      - then set *Throttle Detent Settings → Limit Output Mode* to **Disabled**.
      - "That did the trick." §1.1 has the rows.
    - **How it got there:** I had suggested sweeping from the rear stop to the forward detent and keeping *Reverse Thrust* mode with new Idle and Rev idle marks. The user's way is simpler: with the range starting at the idle detent there is nothing behind it to set aside, so the detent mode can be off.
    - **Nothing in `MOZA.xml` changed but its comments.** `v_strafe_forward` is still `js2_roty`, and `gamedata.py check` still gives 130 OK.
    - **State:** set on the device, by the user's report. Flown in the 6:13 PM and 7:14 PM sessions that day (two more trips to ARC-L4 in the Golem), and **confirmed by the user at the end of the night: "throttle is good"**. The readings at the two detents were not seen in a screenshot. The cards and the binding sheet were updated.
    - **Watch for forward creep at idle.** Zero is now exactly on the idle detent, which has slack; on 2026-11-20 the same placement let the ship inch forward now and then. The fix would be to redo the calibration starting a few mm forward of the detent.
    - **Fallback that was not needed:** a response curve on the throttle axis in the profile's `<options>` block. Untested; SC's axis options are symmetric about the middle of an axis, so it might also have added a dead band above idle.
    - **Also seen that evening:** the *Throttle Detent Setup* dialog showed X = Y = 11227 with the levers at 29.6 % of travel, and the same figure in a later screenshot with them at 13.0 %. So those two readouts do not always refresh: don't read a live value off a still of that dialog.

26. **✅ Settled - which way the scan-angle buttons move the scan cone (2026-11-28; wording only, no binding changed).**
    - **The conflict:** MHG lower hat ↑ (`js1_button17`) is `v_inc_scan_focus_level` and ↓ (`js1_button19`) is `v_dec_scan_focus_level`. From the first commit (June 22, 2026) until now, the card, §4, the `MOZA.xml` comments and `reference/MOZA_BINDINGS.html` said that ↑ **narrows** the scan cone and ↓ **widens** it.
    - **Where each wording came from:**
      - "Narrows / widens" was the first session's own reading. The starbinder catalog of the time gave only the labels (*Increase / Decrease Scanning Angle*) with no description, and the first `MOZA.xml` comment read "Narrow scan angle (more focused)". That reads like an inference from the action's internal name (`..._focus_level`), not from anything the game says.
      - **[game]** The 4.10 catalog, read from the game's `global.ini`: *Increase Scanning Angle*, described as "Increase the angle of the Scanning Cone", and *Decrease Scanning Angle*, "Decrease the angle of the Scanning Cone". A larger cone angle reads as a **wider** cone: the opposite of the old wording.
    - **Found by** an independent review that compared the card tables with `MOZA.xml` and the catalog row by row (2026-11-28).
    - **First change (that morning):** the card said *Scan angle +* / *Scan angle -*, and §4, the XML comments, the binding sheet and the dashboard's rig data gave the game's wording. None of them claimed a direction, and the item asked the user to press lower hat ↑ in a ship and watch the scan cone on the HUD.
    - **The user's answer (2026-11-28, about 12:41 PM), in their words:** "when i press button 17 on stick the radxar scope gets smaller and when i press 19 it gets wider".
    - **Confirmed by the user (2026-11-28): lower hat ↑ narrows the scan cone and ↓ widens it.** So the first session's "narrows / widens" was right, and the game's label and description read the other way. **[seen]** The log of the 12:28 PM session names the Golem around that time. The user did not say which operator mode the seat was in.
    - **Second change (that afternoon):** the card says *Scan angle + (narrows)* / *Scan angle - (widens)*, and §4, the `MOZA.xml` comments, the binding sheet and the dashboard's rig data give the direction beside the game's label. The rig marks both buttons flown.

27. **✅ Fixed - a second "MOZA (1)" in the game's Control Profiles menu (2026-11-28; no binding changed).**
    - **What the user saw:** the profile list in the Keybindings menu showed "MOZA" and "MOZA (1)", with a single `MOZA.xml` in this folder.
    - **Cause [seen]:** a Claude session that morning had saved a before-copy of the profile as `dashboard/data/handoff/session3/rig-fix/MOZA.before.xml`, to prove a comments-only edit. It is five folders down and git-ignored, and it carries the same profile name. The game lists profile files it finds in subfolders, and numbers a repeated name. After the copy was renamed to `.xml.txt` the second entry was gone, by the user's report (whether the menu was only reopened or the game restarted was not stated).
    - **Harmless this time:** the copy's bindings were identical, and `validate_actionmaps.py` run against the game's saved profile that minute gave 127 OK, nothing different, nothing left over.
    - **Not proven:** two more copies existed at the same time under a folder whose name starts with a dot (`.claude/worktrees/…/MOZA.xml`, the working copies of two builders) and the user saw no entries for them. So the game seems to skip dot-folders. That is an inference from one look at one menu.
    - **Fixes:** the folder-layout note at the top of root `CLAUDE.md` no longer says the game ignores subfolders. `gamedata.py check` reports any other control-profile `.xml` under the mappings folder as `STRAY-PROFILE` and exits non-zero (it skips dot-folders, on the inference above). `SCBOT.md` carries the rule for sessions: no profile copy with an `.xml` name anywhere under this folder.

28. **Open - whether holding the missile-launch button does anything (2026-11-28; wording only, no binding changed).**
    - **The conflict:** the MHG top-left face button (`js1_button2`) is `v_weapon_toggle_launch_missile`. From the first commit (June 22, 2026) until now, §4, the `MOZA.xml` comment, `reference/MOZA_BINDINGS.html` and the dashboard's rig data said that holding it builds a stronger lock before release.
    - **Where each wording came from:**
      - "Hold to build a stronger lock" was the first session's own wording: its §4 row named the action *Launch Missiles* and added the hold. The starbinder catalog committed with it already labeled this action *Launch Missiles (Tap)* and listed a separate *Launch Missiles (Hold)*, with no activation modes and no description.
      - **[game]** The 4.10 catalog, read from the game's own files: `v_weapon_toggle_launch_missile` is *Launch Missiles (Tap)*, stock mode `press`. The separate *Launch Missiles (Hold)* is `v_weapon_launch_missile`, stock mode `delayed_press`, and this profile does not bind it.
    - **Found by** the independent review of the dashboard's rig data, which compared each row's wording with the label of the action bound to it (2026-11-28).
    - **Change:** §4, the `MOZA.xml` comment, the binding sheet and the rig data now give the game's label and claim nothing about a hold. The printed card always said only "Launch missiles".
    - **Tried once, inconclusive (2026-11-28, about 12:50 PM).** The user, in their words: "i doint have any missles on golem but in scm missle mode holding the launch button 2 does nothing". With no missiles fitted, neither a tap nor a hold could launch anything, so the hold is not checked yet.
    - **Still open, and only the user can settle it:** in a ship with missiles fitted, in Missile operator mode (knob detent 2) with a target locked, hold the button and see whether anything differs from a tap. If the hold matters, the unbound *Launch Missiles (Hold)* may be the action to bind.

29. **✅ AB6 wings: the power-assignment taps and the power toggles swapped places (2026-11-28).**
    - **The user's request (about 10:30 AM), in their words:** "i want to swap the ab6 wing buttons 49-51 with the buttons 53-55 because i find myself needing to use the power assignment up buttons alot more than power on off buttons and it makes more sense all the power assignment buttons are together on the left side with button 52 being and staying as reset power assignment to even on left wing".
    - **Change:**
      - Left wing 49 / 50 / 51 = *Weapons / Engines / Shields - Increase (Tap)* (were on 53 / 54 / 55). 52 = *Reset Assignments*, unchanged.
      - Right wing 53 / 54 / 55 = *Toggle Power - Weapons / Thrusters / Shields* (were on 49 / 50 / 51). 56 = *Shields - Set to Max (Hold)*, unchanged: the user did not mention it, and it stays below the toggles.
      - All eight stay in `spaceship_power` with one `<rebind>` each. Nothing else is bound on js1 49–56, so nothing doubles up and no other control moved.
    - **Counts unchanged:** 120 bindings + 10 clears across 21 actionmaps. `gamedata.py check`: 130 OK, 0 unknown, 0 wrong-map, 0 multi-bind, and the same ghost list (none on js1 49–56).
    - **Carried over to** the cards, `reference/MOZA_BINDINGS.html`, `README.md` and the dashboard's rig data. The dashboard's combat strip lists the power toggles and shields to max, so it now names right wing 1 / 2 / 3 and right wing 4.
    - **Status.** The six moved bindings are loaded and accepted by the game, not yet reported flown. Buttons 52 and 56 did not change and keep the user's 2026-11-26 report (item 23).
    - **Loaded and validated [seen]:** after the user's 2:09 PM quit on 2026-11-28, `validate_actionmaps.py` gave 0 input-diff and 0 leftover, with the six actions on their new buttons (§10.3). Before that load it reported an `INPUT-DIFF` on each of the six, as expected.

30. **✅ The COM hat press is pin on a tap, and the decoupled toggle is off the rig (2026-11-28).**
    - **The user's words (about 10:40 AM):** "i dont think having decoupled mode on button 57 is right place, it can be mistakenly pressed during combat when trying to pin a selected target ... i think we should remove the binding for decoupled mode from button 57 for now as i really dont go into that advanced racing mode even in combat." Asked whether pin should go back to a tap: "yes that pin should go back on quick tap as its tricky to do hold on coolie hats".
    - **Lesson (the user's):** telling a tap from a short hold on a hat press is awkward for them, so a tap / hold split does not belong on a hat press. A plain held button, such as reverse on the MHG stick press, is a different case and works for them (item 24).
    - **Change:**
      - `js2_button57` = *Pin Selected Target* (`v_target_pin_selected`, in `spaceship_targeting`, stock mode `tap`, no attribute), alone on the press.
      - *Enable / Disable decoupled mode* (`v_ifcs_vector_decoupling_toggle`) is no longer bound on the rig. The keyboard's stock key (`C`) still toggles it.
      - *Pin Selected Target (Hold)* (`v_target_pin_selected_hold`) left the profile.
    - **Why the file clears both old actions:**
      - **[seen]** The game's saved profile, written at 10:16 AM that day, held both of them on `js2_button57`.
      - Loading a profile is an overlay (§2.5). Had the file simply dropped them, both would have stayed, and a tap would toggle decoupled as well as pin: the mistake the user wanted gone.
      - **[game]** Neither action has a stock joystick binding in the 4.10 catalog. So a `js1_ ` clear brings nothing stock back; it only empties the one joystick slot.
      - Both clears stay in the file, so that any load leaves the slot empty. The other ways would have been clearing them by hand in the game's Keybindings menu, or deleting them from the saved profile with the game closed (that needs the user's OK each time).
    - **Counts:** 119 bindings + 12 clears (10 of game defaults, 2 of old bindings) across 21 actionmaps. `gamedata.py check`: 131 OK, 0 unknown, 0 wrong-map, 0 multi-bind, and the same ghost list.
    - **Status.** Pin on the tap of js2 57 is loaded and accepted by the game, not yet reported flown.
    - **Loaded and validated [seen]:** after the user's 2:09 PM quit on 2026-11-28 (the same load as the wing swap, item 29), `validate_actionmaps.py` gave 0 mismatch, 0 input-diff and 0 leftover, with `v_target_pin_selected` on `js2_button57`.
    - **The two clears came out `NOT-IN-EXPORT` [seen]:** the export lists neither action. Before the load each of them could have come out as `OK` (the game lists `js1_ `) or as `NOT-IN-EXPORT` (an empty slot equals stock, and the export lists only what differs from stock); it is the second. A clear the game had not taken would have shown as an `INPUT-DIFF`, still on `js2_button57`. So, as far as the export shows, a tap of the press now pins and does nothing else.
    - **The dashboard's Combat strip** changed in the same commit, at the user's request: it shows the assignment taps (left wing 1 / 2 / 3) and the reset (left wing 4) instead of the power toggles, which they use far less. Shields to max stays, and the COM hat press entry is now pin on a tap.

31. **✅ Fixed - the catalog's reader missed two spellings of the activation mode (2026-11-28; no
    binding changed).**
    - **What was wrong [game]:** the game's `defaultProfile.xml` writes an action's activation mode
      as `activationMode` on 732 actions, `ActivationMode` on 21 and `activationmode` on one.
      `gamedata.py` read only the first spelling, from the first `catalog` run (2026-11-20) on.
      So 22 actions had a blank *Activation* cell in the catalog: 19 in `spaceship_salvage`
      (`press` on 11, `all` on the 8 nudges), `stopwatch_reset` (`delayed_press`),
      `stopwatch_trigger` (`tap`) and `pl_hud_open_scoreboard` (`all`). The rig data carried
      `"activation": null` on the 7 rows with bound salvage actions (`js1-11` to `js1-16`,
      `js1-24`).
    - **Found by** the review of the actions view's design (queue task T018), which counted the
      spellings.
    - **Change:** `activation()` reads the attribute in any letter case. The catalog gained the 22
      cells and `dashboard/web/rig/rig.json` the 7 values; nothing else moved. `check`'s output did
      not change: none of the 22 has a joystick default.
    - **What stays:** item 24's reason holds in every spelling: `v_strafe_longitudinal` has no
      mode and no trigger flag **[game]**. That an action has no trigger is a fact of the file, not
      a rule about what a button can fire: two on-foot actions without one (`prone_rollleft`,
      `prone_rollright`) have a keyboard key as their default.

32. **✅ MTQ toggle A also unlocks and locks all ports (2026-12-01; flown 2026-12-02).**
    - **The user's request (about 6:44 PM), in their words:** "please update the key bindings so the switch for unlock all doors also unlcoks all ports and same for when lock all doors it locks all ports. that way its same switch on mtq panel." Their reason, as the session relayed it: they expect to need the ports unlocked to swap the Drake Golem's ore pods.
    - **Change:**
      - `js2_button25` (toggle A up) also fires *Port Unlock All* (`v_unlock_all_ports`), beside *Unlock All Doors* and *Open All Doors*.
      - `js2_button26` (toggle A down) also fires *Port Lock All* (`v_lock_all_ports`), beside *Lock All Doors* and *Close All Doors*.
      - Both in `spaceship_general`, one `<rebind>` each, no activation attribute. **[game]** Both have the stock mode `press` and no stock binding on any device.
      - `spaceship_general` is always live and toggle A carries nothing else, so each throw now fires three actions on purpose, as it fired the door pair before (§2.4, §5). No other control moved.
      - *Port Lock Toggle All* (`v_toggle_all_portlocks`, stock Right Alt + K) stays on the keyboard; the rig does not bind it.
    - **What a port lock does [verify]:** the game's text names it and says no more. **[game, `global.ini`]** The cockpit's lock panel offers *Ports (Lock All)* and *Ports (Unlock All)*, and a notice reads *Ship Ports Unlocked*; none of the three actions has a description. That the ports have to be unlocked to swap the Golem's ore pods was the user's expectation when they asked. **Answered by the user the same evening** (about 7:20 PM, relayed by the game session): "after i unlocked the ports on the golem, i swapped out the full pods for the empty ones on the ox", in the 6:15 PM session, before this binding was loaded (which key or menu they used is not stated). So with the Golem's ports unlocked its ore pods come off and others go on [user]; that a locked port stops the swap was not tried.
    - **Counts:** 121 bindings + 12 clears (10 of game defaults, 2 of old bindings) across 21 actionmaps. `gamedata.py check`: 133 OK, 0 unknown, 0 wrong-map, 0 multi-bind, and the same ghost list.
    - **Carried over to** the XML comments, the cards, `reference/MOZA_BINDINGS.html`, `README.md`, the dashboard's rig data and its Landing and loading strip.
    - **Status.** Loaded, accepted by the game, and confirmed in flight by the user on 2026-12-02: "Worked", the doors and the ports both. The door actions on the same throws did not change.
    - **Before the load [seen]:** `validate_actionmaps.py` against the saved profile of 12:47 PM that day lists both new actions as `NOT-IN-EXPORT` and nothing else new (126 OK, 0 mismatch, 0 input-diff, 0 leftover). After the next load and quit, both should be listed as `OK` on their buttons: they differ from stock, so the export holds them.
    - **After the load [seen]:** after the user's 8:25 AM quit on 2026-12-02, `validate_actionmaps.py` gives 128 OK, 0 mismatch, 0 input-diff, 0 leftover and the usual 5 `NOT-IN-EXPORT` (§10.3): both port actions are held on their buttons. No log since 2026-12-01 has a `MOZA.xml loaded` line, so which session loaded the profile is not shown.
    - **Flown (2026-12-02) [user]:** in the dashboard's final test session (8:00 to 8:25 AM, the Golem OX, MIC-L1 to New Babbage) the session asked the user: "MTQ toggle A now also unlocks (up) and locks (down) all ports ... Did it work in the ship?", and the option they chose read "Worked: Doors and ports opened and closed with the toggle." (relayed by the lead). Which doors and ports the Golem OX has, and whether a locked port stops a pod swap, were not looked at.
    - **LIVE-day check for 5.0 [PTU, provisional]:** on the PTU build `5.0.203.25460` (change 13329268, its `Data.p4k` of 2026-12-01 2:20 PM), `gamedata.py check --p4k <PTU>\Data.p4k` gives 127 OK and 6 `WRONG-MAP`: the four door actions and both port actions are defined in `seat_general` there, not in `spaceship_general` (queue task T138 found the nine door and port actions moved in that build's catalog). On that build the game would drop all six, and toggle A would do nothing. Nothing was changed on it. On LIVE day, run `check` first; if the six are still in `seat_general`, which actionmap they go in is the user's binding decision (`seat_general` is live in every operator mode, §5).
33. **Open - the Golem OX's tractor beam: three trial bindings and two cleared defaults (2026-12-05).**
    - **The user's decisions (about 1:12 PM, relayed by the lead):** answering the session's questions, they chose to clear the two stock tractor-beam defaults on the MHG pinky and upper thumb, and to bind three more tractor-beam actions now, as a trial, on buttons that carry nothing in Salvage mode. Rotate stays on R and the mouse, and the turret's camera stays on the cockpit interaction (*Enter Remote Turret*).
    - **Change:** a new actionmap block, `tractor_beam`, one `<rebind>` per action and no activation attribute:
      - `tractor_beam_detach` on `js1_button5` (MHG lower-center face button; *Lock Target Under Reticle* in combat).
      - `tractor_beam_throw` on `js1_button2` (MHG top-left face button; *Launch Missiles (Tap)* in missile mode).
      - `tractor_beam_reset_rotation` on `js2_button57` (MTQ "COM" hat press; a tap pins the selected target in combat).
      - Two clears, each `js1_ `: `tractor_beam_increase_distance` (stock `js1_button3`, the pinky = *Look behind*) and `tractor_beam_decrease_distance` (stock `js1_button4`, the upper thumb = *Toggle Missile Operator Mode*). Both buttons are `seat_general`, live in every operator mode; if the map is live in the seat while the OX's beam holds something, a press of either would also change its distance [verify]. On foot the user plays on the Xbox controller.
    - **The actions [game, the catalog]:** all five are in `tractor_beam`, which the game files as *On Foot - All*. Stock modes: detach `press` (key B), throw `all` (right mouse button), reset rotation `press` (middle mouse button), the distance pair `press` (mouse wheel, joystick buttons 3 and 4). None of the three bound ones has a menu name in 4.10 (the catalog's label cell is empty), so the game's Keybindings menu does not list them; whether the game takes a profile binding for such an action shows only in its export after a load [verify]. That holding the throw charges it is how the hand-held beam is described, not checked here [verify].
    - **Why these inputs:** each otherwise carries only an operator-gated action that is not live in Salvage mode (targeting, missiles; §5) and no `spaceship_salvage` action, and its stock joystick defaults are menu and spectator ones (`gamedata.py check`). No always-live map is on any of the three.
    - **An exception to §1's scope rule:** `tractor_beam` is the first *On Foot - All* map with bindings in this profile; the on-foot and ground-vehicle maps before it hold only clears. It is bound for the OX's vehicle beam, not for play on foot.
    - **What the game files show (queue task T329, 2026-12-05) [game]:**
      - The OX carries a yaw-only remote turret holding a SureGrip S1 tractor beam (150 m reach, full strength to 75 m, detach mode on, cargo mode off), and a salvage controller with tractor parameters and no arm, scraper or structural ones.
      - The OX pilot seat offers Salvage operator mode in NAV and SCM (HUD short label SLVG). Every dedicated vehicle tractor seat in the game (Caterpillar, Reclaimer, Hull C, Railen, MOTH, Taurus, RAFT and more) is a Salvage-only seat, and 15 salvage controllers carry tractor parameters. So a vehicle tractor beam runs in Salvage operator mode; the link from the mode to the beam is in code, so that step is an inference, a strong one [game, inferred].
      - The pilot's cockpit interactions include *Deploy Turret*, *Retract Turret* and *Enter Remote Turret*; no keybind deploys the turret, and whether Salvage mode deploys it by itself is not in the records.
      - The vehicle control hints for Salvage mode name salvage actions only: no hint names `tractor_beam_vehicle_*` or any `tractor_beam` action, whose hints appear only in the on-foot carry set. Whether the `tractor_beam` map's actions reach a vehicle beam at all is not in the files [verify].
      - Off the rig, Salvage mode is reached with M (*Cycle Industrial Operator Modes*) or a middle-mouse tap; on the rig it is knob detent 5.
    - **Use so far [seen]:** the dashboard's recordings of Dec 4 and 5 show the user in the OX pilot seat once, for 26 seconds at 11:17 AM on Dec 5 (one press of the Map key, engines unpowered); no log since Dec 4 has a vehicle tractor line. Nothing shows the beam used, so the distance trial of item 15 is untried too.
    - **Counts:** 124 bindings + 14 clears (12 of game defaults, 2 of old bindings) across 22 actionmaps. `gamedata.py check`: 138 OK, 0 unknown, 0 wrong-map, 0 multi-bind; the two `GHOST` lines on js1 3 and 4 are gone (24 ghosts on bound inputs, was 26).
    - **Before the load [seen]:** `validate_actionmaps.py` against the saved profile of 11:56 AM that day gives 128 OK, 0 mismatch, 0 input-diff, 0 leftover and 10 `NOT-IN-EXPORT`: the usual 5 and the five new actions. After a load and quit all five should be `OK`: the three bindings and the two clears all differ from stock, so the export holds them.
    - **Carried over to** the XML comments, the cards, the dashboard's rig data and its controls table, `reference/MOZA_BINDINGS.html` and `README.md`. The activity strips do not show the three (the Landing and loading strip keeps the distance trial of item 15).
    - **Status.** Written, not loaded. Trial, untried in a ship: whether the three tractor_beam bindings act on the Golem OX's vehicle tractor beam is not known. If they do nothing there, the three come out; the two clears stay either way.
