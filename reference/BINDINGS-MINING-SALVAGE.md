# Bindings, part 4 of 4: mining, salvage, the Golem OX's tractor beam; operator-mode reuse (root §4 and §5)

Root [`AGENTS.md`](../AGENTS.md) §4 (Mining, Salvage, Tractor beam) and §5, moved here word for word on 2027-01-01: a pointer to them of the root file, anywhere in the repo, means this file. Paths in the text are written from the repo root, and "this file" or "this document" in it means the root file as it was: these reference files together.

§4 starts in [`BINDINGS-FLIGHT.md`](BINDINGS-FLIGHT.md); every binding in one table: [`BINDINGS.md`](BINDINGS.md).

Sections:

  - Mining - `spaceship_mining`
  - Salvage - `spaceship_salvage`
  - Tractor beam (Golem OX trial) - `tractor_beam`
- 5. Operator-mode reuse (mining & salvage)

---

### Mining - `spaceship_mining`

These reuse MHG controls; active only in **Mining** operator mode.

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js1_button1` | MHG trigger | `v_toggle_mining_laser_fire` → *Fire Mining Laser (Toggle)* | Fire/extract with the mining laser (reuses the gun trigger). |
| `js1_button22` | MHG rocker ↑ | `v_increase_mining_throttle` → *Increase Mining Laser Power* | Raise laser power toward the fracture window. |
| `js1_button23` | MHG rocker ↓ | `v_decrease_mining_throttle` → *Decrease Mining Laser Power* | Lower laser power. |
| `js2_slider2` *(FLAPS)* | MTQ FLAPS slider - **axis** ("Slider") | `v_mining_throttle` → *Increase / Decrease Mining Laser Power* | **Absolute** laser power on the maintained FLAPS lever - hold it in the green fracture window. Supersedes the ± rocker above. **Confirmed in Golem:** rest (up) = ~20% charge (the laser's minimum floor), FULL (down) = 100% - direction correct, **no invert needed**. |
| `js1_button24` | MHG upper rocker **center** | `v_toggle_mining_laser_type` → *Switch Mining Laser (Toggle)* | Switches the laser between **fracture** and **extraction** (the in-game hint reads *Laser Type (Fracture)* / *Laser Type (Extract)*). Puts every mining-laser control on the one rocker: ↑/↓ = power, push = mode. **Moved off `js1_button4` on 2026-11-21:** that button is also *Toggle Missile Operator Mode* in `seat_general`, which stays live in Mining mode, and the user could not get the laser mode to switch there (`reference/ISSUES.md` item 18). **Works here, by the user's report** (2026-11-28: used on all three ARC-L4 runs of 2026-11-27 in the Golem). |
| `js1_button12` | MHG right hat ↑ | `v_mining_use_consumable1` → *Activate Mining Module (Slot 1)* | Activate fitted mining module, slot 1 (e.g. Surge/OptiMax). Since 2026-11-26 (was AB6 left wing 1). **Works in the Golem** (user, 2026-11-28). |
| `js1_button13` | MHG right hat → | `v_mining_use_consumable2` → *Activate Mining Module (Slot 2)* | Module slot 2. **Works in the Golem** (user, 2026-11-28). |
| `js1_button14` | MHG right hat ↓ | `v_mining_use_consumable3` → *Activate Mining Module (Slot 3)* | Module slot 3. |
| `js2_button1` | MTQ keypad **A1** - **hold** (~0.25 s) | `v_jettison_volatile_cargo` → *Jettison Cargo* | Emergency dump of unstable cargo (e.g. Quantanium about to detonate). **Alone on A1** in every actionmap since 2026-11-26 (it used to share an AB6 wing with the salvage axis flip, so a wrong-mode press on the Hyūn could dump ore). Stock mode `press`; `activationMode="delayed_press"` is the user's choice, so a brush of the key can't dump the load. Never tried in-ship. |

> **Golem note:** reference data (the Star Citizen Wiki API extract for 4.10.3 and CIG's Golem Q&A) gives the Golem's bespoke laser **2 module slots**, so *Slot 3* (right hat ↓, `js1_button14`) has nothing to fire on it - harmless, and still correct for 3-slot heads on other mining ships. Slots 1 and 2 both fire on the Golem (user, 2026-11-28); that slot 3 does nothing there was not checked in-ship.
>
> **Mining bank on the MHG right hat (since 2026-11-26):** ↑ / → / ↓ = module slots 1 / 2 / 3, so the throttle hand can stay on the FLAPS lever holding laser power. **Slots 1 and 2 are confirmed in flight:** the user used them on all three ARC-L4 runs of 2026-11-27 in the Golem (their report, 2026-11-28). The same hat is sub-target / attacker cycling in combat and head focus in salvage. A stray right-hat flick in Mining mode spends a charge of an active module. Jettison is a hold on MTQ A1. The MHG rocker (22/23) doubles as mining-power ± here, and its center press (24) switches fracture ↔ extraction. *Toggle Laser Beam (High / low)* (`v_mining_use_permanent_modifier`) is unbound and unknown; right hat ← is free in Mining mode if it proves useful. **Removed earlier:** the old `v_toggle_mining_mode` placeholder (was on `js1_button18`) - it was in the wrong action map (`seat_general`, not `spaceship_mining`), shared the scan trigger, and duplicated the mode knob's `v_set_mining_mode`.

### Salvage - `spaceship_salvage`

These reuse MHG controls; active only in **Salvage** operator mode.

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js1_button1` | MHG trigger | `v_salvage_toggle_fire_focused` → *Toggle Fire Focused* | Toggle the focused salvage beam(s) on/off. |
| `js1_button6` | MHG trigger stage 2 | `v_salvage_toggle_gimbal_mode` → *Salvage Mode Gimbal (Toggle)* | Toggle salvage beam gimbal mode. |
| `js1_button10` | MHG left hat ← | `v_salvage_toggle_fire_disintegrate` → *Toggle Fire Disintegrate* | Fire the disintegrate beam (break down material). |
| `js1_button8` | MHG left hat → | `v_salvage_toggle_fire_fracture` → *Toggle Fire Fracture* | Fire the fracture beam (crack structures into salvageable pieces). |
| `js1_button11` | MHG left hat center press | `v_salvage_cycle_modifiers_focused` → *Cycle Focused Salvage Modifiers* | Cycle the mode/modifier of focused beam(s) (e.g. scraper vs tractor). |
| `js2_slider1` *(SPEEDBRAKE)* | MTQ SPEEDBRAKE slider - **axis** ("Dial") | `v_salvage_beam_spacing_abs` → *Absolute Beam Spacing* | **Absolute** beam gap on the maintained SPEEDBRAKE lever - set to match the panel and leave it. **Confirmed in Salvation:** sweeping the lever opens/closes the gap across full travel (auto-mapped, no range to set). |
| `js1_button22` | MHG rocker ↑ | `v_salvage_increase_beam_spacing` → *Increase Beam Spacing* | Step the gap **wider** (fine-trim on top of the SPEEDBRAKE axis). |
| `js1_button23` | MHG rocker ↓ | `v_salvage_decrease_beam_spacing` → *Decrease Beam Spacing* | Step the gap **narrower**. |
| `js1_button24` | MHG upper rocker **center** | `v_salvage_cycle_modifiers_structural` → *Cycle Structural Salvage Modes* | Cycles the **structural salvage field** between its modes - the game's HUD names them *Fracture Field*, *Disintegration Field* and *Suction*. The same press is the mining laser's fracture ↔ extraction switch, so the rocker center is the "tool mode" button in both modes. **Moved off AB6 right wing 4 (`js1_button56`) on 2026-11-22** for the Gatac Hyun (`reference/ISSUES.md` item 19). Hull **scraping** is not one of these modes: it is the salvage heads, fired with the trigger. |
| `js1_button12` | MHG right hat ↑ | `v_salvage_focus_all_heads` → *Focus all salvage heads* | Focus **all** heads. Since 2026-11-26 (the bank was on the AB6 wings). |
| `js1_button15` | MHG right hat ← | `v_salvage_focus_left` → *Focus left salvage head* | Focus **left** head only. |
| `js1_button13` | MHG right hat → | `v_salvage_focus_right` → *Focus right salvage head* | Focus **right** head only. |
| `js1_button14` | MHG right hat ↓ | `v_salvage_toggle_beam_spacing_axis` → *Salvage Beam Axis (Toggle)* | Toggle beams parallel **horizontal ↔ vertical**. |
| `js1_button16` | MHG right hat - **press** | `v_salvage_reset_gimbal` → *Salvage Mode Gimbal Reset* | Reset the salvage gimbal to center. |
| `js2_button2` | MTQ keypad **A2** | `v_salvage_toggle_fire_left` → *Toggle Fire Left* | Toggle-fire the **left** beam (regardless of focus). On the press since 2026-12-18 (`activationMode="press"`, the user's choice, §2.3; `reference/ISSUES.md` item 40): each press toggles. Its stock mode, `smart_toggle`, fires on the press and again on a release after 0.25 s **[game]**, so a hold fired the beam only while held **[inferred from its flags]**. Alone on A2. |
| `js2_button3` | MTQ keypad **A3** | `v_salvage_toggle_fire_right` → *Toggle Fire Right* | Toggle-fire the **right** beam. On the press since 2026-12-18, as A2. Alone on A3. |
| `js1_button17` | MHG lower hat ↑ | `tractor_beam_vehicle_increase_distance` → *Tractor Beam Vehicle- Increase Distance* | **Trial (2026-11-26):** push an object held by the vehicle tractor beam further out - for the Golem OX, whose tractor turret hangs off a *salvage* controller in the game files. Scan mode keeps scan angle + on this input. Unverified in-ship (`reference/ISSUES.md` item 15). **Moves while the hat is held since 2026-12-29** (`activationMode="all"`, the user's word; stock `press`, one 0.1 m step a push **[game]**): loaded and accepted that afternoon, not tried yet. |
| `js1_button19` | MHG lower hat ↓ | `tractor_beam_vehicle_decrease_distance` → *Tractor Beam Vehicle - Decrease Distance* | **Trial:** pull the held object closer. Scan mode keeps scan angle −. While held, as the push. |

> **Salvage bank on the MHG right hat (since 2026-11-26):** ↑ focus all · ← / → focus left / right · ↓ flip the beam axis · press = gimbal reset, with fire left / right on MTQ A2 / A3. Head focus now sits on the same hand as the left hat's fracture / disintegrate fire and modifier cycle. The bank used to be on the AB6 wings, which are now the always-live power panel. The MHG rocker is the salvage tool cluster: ↑/↓ (22/23) step the beam spacing, complementing the SPEEDBRAKE absolute axis, and the center press (24) cycles the structural field's mode. None of the bank's functions has been confirmed in-ship in its new place (nor was it on the wings).

### Tractor beam (Golem OX trial) - `tractor_beam`

The game files this map as *On Foot - All*: it is the hand-held tractor beam's. These three are bound as a trial for the Golem OX's rear tractor turret, at the user's choice on 2026-12-05 (`reference/ISSUES.md` item 33).

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js1_button5` | MHG lower-center face button | `tractor_beam_detach` → *(no menu name)* | **Trial:** the tractor beam's detach. Stock key B, mode `press`. In combat the button is *Lock Target Under Reticle*. |
| `js1_button2` | MHG top-left face button | `tractor_beam_throw` → *(no menu name)* | **Trial:** throw the held object. Stock right mouse button, mode `all`. In missile mode the button is *Launch Missiles (Tap)*. |
| `js2_button57` | MTQ "COM" hat - **press** | `tractor_beam_reset_rotation` → *(no menu name)* | **Trial:** reset the held object's rotation. Stock middle mouse button, mode `press`. In combat the press is *Pin Selected Target*. |

> In the OX's pilot seat a vehicle tractor beam runs only in Salvage operator mode, by the game files (a strong inference, `reference/ISSUES.md` item 33), so these three can act only there. The beam also answers only inside its turret's remote camera view, and entering that view puts the seat in Salvage mode by itself **[game]** (research T780, 2026-12-14): Salvage mode in the cockpit alone is not enough. Since 2026-12-14 knob detent 5 enters the view and detent 4 leaves it (*Mode switching & LAMP*, `reference/ISSUES.md` item 38); before that only the cockpit interaction *Enter Remote Turret* did, so none of the trials could have reached the beam from the rig alone. On 2026-12-14 the user went into the view by the knob and the beam worked there (their report), but none of these three buttons, nor the lower hat's distance pair, was pressed while the knob sat on 5 **[seen, the dashboard's recording]**: the trials are still untried. Each of the three buttons otherwise carries only an operator-gated action that is not live in Salvage mode, and no salvage action (§5). Trial, untried in a ship: whether these actions reach a vehicle tractor beam at all is not known, and the game's control hints for Salvage mode name none of them. All three are loaded (2026-12-05, 4:58 PM) and the game accepted them: the export it wrote at the 8:32 PM quit that day holds each on its button (§10.3) **[seen]**. None of the three has a menu name in 4.10, so the game's Keybindings menu does not list them. The beam's distance in a vehicle is the separate trial on the MHG lower hat (see *Salvage*); rotating the held object stays on R and the mouse. The turret's camera is on knob detent 5 since 2026-12-14, and on the cockpit interaction *Enter Remote Turret*. The same map's stock distance pair on js1 3 / 4 is cleared (next table).

## 5. Operator-mode reuse (mining & salvage)

The MHG trigger and hats are deliberately **shared** across flight, mining, and salvage. Which action fires depends on the seat's **operator mode** (set via the `v_set_*_mode` detents on the MTQ rotary mode-selector knob, or `v_toggle_missile_mode`):

| Physical control | Flight/SCM | Mining mode | Salvage mode |
| --- | --- | --- | --- |
| `js1_button1` (trigger) | Fire Guns Group 1 + the selected preset | Fire Mining Laser | Fire Focused Salvage Beam |
| `js1_button2` (top-left face) | Launch missiles (missile mode) | - | Tractor beam throw (trial) |
| `js1_button5` (lower-center face) | Lock target under reticle | - | Tractor beam detach (trial) |
| `js1_button6` (trigger 2) | Fire Guns Group 2 | - | Toggle Salvage Gimbal |
| `js1_button22/23` (rocker) | Weapon/missile cycle | Mining power ± | Beam spacing ± |
| `js1_button24` (rocker center) | Aim-type cycle | Fracture ↔ extraction | Structural field mode (fracture / disintegration / suction) |
| `js1_button8/10` (left hat ←/→) | Cycle hostiles | - | Fire Fracture / Disintegrate |
| `js1_button11` (left hat press) | Lock target | - | Cycle salvage modifiers |
| `js1_button12–15` (right hat directions) | Sub-target / attacker cycle | Modules 1–3 (↑ → ↓) | Focus all / right / left, beam axis |
| `js1_button16` (right hat press) | Gimbal lock toggle | - | Gimbal reset |
| `js1_button17/19` (lower hat ↑/↓) | Scan angle ± (Scan mode) | - | Vehicle tractor distance ± (trial) |
| `js2_button57` (MTQ COM hat press) | Pin selected target | - | Tractor beam reset rotation (trial) |
| `js2_button1–3` (MTQ A1–A3) | - | Jettison (A1, hold) | Fire left / right (A2 / A3) |

This is normal and intended - only one of these action maps is "live" at a time. **The reuse is safe only because these maps are operator-gated** (weapons/missiles/mining/salvage/targeting are never simultaneously live). The tractor-beam trial's map is the game's on-foot `tractor_beam`, not an operator mode's map; in the OX's seat its beam works only in Salvage mode, so its three buttons are ones whose other actions are dead there (§4 *Tractor beam*). Always-active maps (power, defensive, movement, view, **and `seat_general`**) are deliberately **not** reused this way - that's why the AB6-wing power panel, the WPN-hat shield faces and the left-hat countermeasures are single-purpose. `seat_general` (missile-mode toggle, look-behind, the mode knob) is live in *every* operator mode; the one past breach of this rule was the mining-laser switch sharing `js1_button4` with the missile-mode toggle (`reference/ISSUES.md` item 18). The knob's detents 4 and 5 also carry the Golem OX's tractor view since 2026-12-14 (out on 4, in on 5): each shares its detent on purpose with the mode it sets, like the door pairs, and the exit sits in `turret_movement`, the turret's own map (§4 *Mode switching & LAMP*). Since 2026-12-18 `seat_general` also holds MTQ toggle A's six door and port actions, which Star Citizen 5.0 files there **[game]**: they share their two throws with each other on purpose, as in `spaceship_general` before, and with nothing in any other map (§4 *Ship systems & utilities*, `reference/ISSUES.md` item 41).
