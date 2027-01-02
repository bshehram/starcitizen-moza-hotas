# Bindings at a glance: every rebind in `MOZA.xml`

One row per `<rebind>`, sorted by input: what is on a control, in which actionmap, under which menu label, and the `activationMode` the profile names (blank = the action's stock mode, which the catalog gives). [`MOZA.xml`](../MOZA.xml) is the source of truth and this table says what it says: after a binding change, change its row here. What a binding does, why it is there, what shares its button in another operator mode and whether it was flown is in root §4, under the subsection of its actionmap (the first table below says which file), and in §5.

Today: 124 bindings and 16 clears across 23 actionmaps on the rig, and 4 rebinds and 5 clears for the Xbox controller.

Sections:

- Where §4's subsections are
- The rig: `js1` (MHG grip 1-29, AB6 base 49-62) and `js2` (MTQ throttle)
- The Xbox controller
- Clears

## Where §4's subsections are

| Subsection of root §4 | File |
| --- | --- |
| Power management - `spaceship_power` | [`BINDINGS-FLIGHT.md`](BINDINGS-FLIGHT.md) |
| Ship systems & utilities - `spaceship_general`, `seat_general` | [`BINDINGS-FLIGHT.md`](BINDINGS-FLIGHT.md) |
| Lights - `lights_controller` | [`BINDINGS-FLIGHT.md`](BINDINGS-FLIGHT.md) |
| Flight & movement - `spaceship_movement` | [`BINDINGS-FLIGHT.md`](BINDINGS-FLIGHT.md) |
| Quantum travel, navigation & docking - `spaceship_quantum`, `spaceship_hud`, `spaceship_docking` | [`BINDINGS-FLIGHT.md`](BINDINGS-FLIGHT.md) |
| Mode switching & LAMP - `seat_general`, `turret_movement` | [`BINDINGS-COMBAT.md`](BINDINGS-COMBAT.md) |
| Targeting - `spaceship_targeting`, `spaceship_targeting_advanced` | [`BINDINGS-COMBAT.md`](BINDINGS-COMBAT.md) |
| Radar & scanning - `spaceship_radar`, `spaceship_scanning` | [`BINDINGS-COMBAT.md`](BINDINGS-COMBAT.md) |
| Weapons - `spaceship_weapons` | [`BINDINGS-COMBAT.md`](BINDINGS-COMBAT.md) |
| Missiles - `spaceship_missiles` | [`BINDINGS-COMBAT.md`](BINDINGS-COMBAT.md) |
| Countermeasures & shield faces - `spaceship_defensive` | [`BINDINGS-COMBAT.md`](BINDINGS-COMBAT.md) |
| View & camera - `spaceship_view` | [`BINDINGS-COMBAT.md`](BINDINGS-COMBAT.md) |
| Hand-held tractor beam on the Xbox controller (trial) - `tractor_beam`, `player_choice` | [`BINDINGS-CONTROLLER-CLEARS.md`](BINDINGS-CONTROLLER-CLEARS.md) |
| Hand mining tool on the Xbox controller - `player` | [`BINDINGS-CONTROLLER-CLEARS.md`](BINDINGS-CONTROLLER-CLEARS.md) |
| Cleared game defaults and old bindings - `spaceship_movement`, `spaceship_targeting`, `spaceship_docking`, `player_choice`, `vehicle_general`, `vehicle_driver`, `tractor_beam` | [`BINDINGS-CONTROLLER-CLEARS.md`](BINDINGS-CONTROLLER-CLEARS.md) |
| Mining - `spaceship_mining` | [`BINDINGS-MINING-SALVAGE.md`](BINDINGS-MINING-SALVAGE.md) |
| Salvage - `spaceship_salvage` | [`BINDINGS-MINING-SALVAGE.md`](BINDINGS-MINING-SALVAGE.md) |
| Tractor beam (Golem OX trial) - `tractor_beam` | [`BINDINGS-MINING-SALVAGE.md`](BINDINGS-MINING-SALVAGE.md) |
| §5. Operator-mode reuse (mining & salvage) | [`BINDINGS-MINING-SALVAGE.md`](BINDINGS-MINING-SALVAGE.md) |

## The rig: `js1` (MHG grip 1-29, AB6 base 49-62) and `js2` (MTQ throttle)

| Input | Control | Actionmap | Action | In-game label | Mode |
| --- | --- | --- | --- | --- | --- |
| `js1_rotz` | MHG twist | `spaceship_movement` | `v_yaw` | Yaw |  |
| `js1_x` | MHG roll axis | `spaceship_movement` | `v_roll` | Roll |  |
| `js1_y` | MHG pitch axis | `spaceship_movement` | `v_pitch` | Pitch |  |
| `js1_button1` | MHG main trigger | `spaceship_weapons` | `v_weapon_preset_fire_guns0` | Weapon Presets - Fire Guns Group 1 |  |
| `js1_button1` | MHG main trigger | `spaceship_mining` | `v_toggle_mining_laser_fire` | Fire Mining Laser (Toggle) |  |
| `js1_button1` | MHG main trigger | `spaceship_salvage` | `v_salvage_toggle_fire_focused` | Toggle Fire Focused |  |
| `js1_button2` | MHG top-left face button | `spaceship_missiles` | `v_weapon_toggle_launch_missile` | Launch Missiles (Tap) |  |
| `js1_button2` | MHG top-left face button | `tractor_beam` | `tractor_beam_throw` | - |  |
| `js1_button3` | MHG lower side button (pinky) | `seat_general` | `v_view_look_behind` | Look behind |  |
| `js1_button4` | MHG upper thumb button | `seat_general` | `v_toggle_missile_mode` | Toggle Missile Operator Mode | press |
| `js1_button5` | MHG lower-center face button | `spaceship_targeting_advanced` | `v_target_under_reticle` | Lock Target Under Reticle |  |
| `js1_button5` | MHG lower-center face button | `tractor_beam` | `tractor_beam_detach` | - |  |
| `js1_button6` | MHG trigger stage 2 | `spaceship_weapons` | `v_weapon_preset_fire_guns1` | Weapon Presets - Fire Guns Group 2 |  |
| `js1_button6` | MHG trigger stage 2 | `spaceship_salvage` | `v_salvage_toggle_gimbal_mode` | Salvage Mode Gimbal (Toggle) |  |
| `js1_button7` | MHG left hat ↑ | `spaceship_defensive` | `v_weapon_countermeasure_decoy_launch` | Decoy - Launch Burst (tap), Set and Launch Burst (hold) |  |
| `js1_button8` | MHG left hat → | `spaceship_targeting_advanced` | `v_target_cycle_hostile_fwd` | Cycle Lock - Hostiles - Forward |  |
| `js1_button8` | MHG left hat → | `spaceship_salvage` | `v_salvage_toggle_fire_fracture` | Toggle Fire Fracture |  |
| `js1_button9` | MHG left hat ↓ | `spaceship_defensive` | `v_weapon_countermeasure_noise_launch` | Noise - Deploy (Tap) |  |
| `js1_button10` | MHG left hat ← | `spaceship_targeting_advanced` | `v_target_cycle_hostile_back` | Cycle Lock - Hostiles - Back |  |
| `js1_button10` | MHG left hat ← | `spaceship_salvage` | `v_salvage_toggle_fire_disintegrate` | Toggle Fire Disintegrate |  |
| `js1_button11` | MHG left hat center press | `spaceship_targeting` | `v_target_lock_selected` | Lock Selected Target |  |
| `js1_button11` | MHG left hat center press | `spaceship_salvage` | `v_salvage_cycle_modifiers_focused` | Cycle Focused Salvage Modifiers |  |
| `js1_button12` | MHG right hat ↑ | `spaceship_targeting_advanced` | `v_target_cycle_subitem_fwd` | Cycle Lock - Sub-Target - Forward |  |
| `js1_button12` | MHG right hat ↑ | `spaceship_mining` | `v_mining_use_consumable1` | Activate Mining Module (Slot 1) |  |
| `js1_button12` | MHG right hat ↑ | `spaceship_salvage` | `v_salvage_focus_all_heads` | Focus all salvage heads |  |
| `js1_button13` | MHG right hat → | `spaceship_targeting_advanced` | `v_target_cycle_attacker_fwd` | Cycle Lock - Attackers - Forward |  |
| `js1_button13` | MHG right hat → | `spaceship_mining` | `v_mining_use_consumable2` | Activate Mining Module (Slot 2) |  |
| `js1_button13` | MHG right hat → | `spaceship_salvage` | `v_salvage_focus_right` | Focus right salvage head |  |
| `js1_button14` | MHG right hat ↓ | `spaceship_targeting_advanced` | `v_target_cycle_subitem_back` | Cycle Lock - Sub-Target - Back |  |
| `js1_button14` | MHG right hat ↓ | `spaceship_mining` | `v_mining_use_consumable3` | Activate Mining Module (Slot 3) |  |
| `js1_button14` | MHG right hat ↓ | `spaceship_salvage` | `v_salvage_toggle_beam_spacing_axis` | Salvage Beam Axis (Toggle) |  |
| `js1_button15` | MHG right hat ← | `spaceship_targeting_advanced` | `v_target_cycle_attacker_back` | Cycle Lock - Attackers - Back |  |
| `js1_button15` | MHG right hat ← | `spaceship_salvage` | `v_salvage_focus_left` | Focus left salvage head |  |
| `js1_button16` | MHG right hat center press | `spaceship_weapons` | `v_weapon_gimbals_state_toggle` | Gimbal State - Toggle Locked / Unlocked | press |
| `js1_button16` | MHG right hat center press | `spaceship_salvage` | `v_salvage_reset_gimbal` | Salvage Mode Gimbal Reset |  |
| `js1_button17` | MHG lower hat ↑ | `spaceship_scanning` | `v_inc_scan_focus_level` | Increase Scanning Angle |  |
| `js1_button17` | MHG lower hat ↑ | `spaceship_salvage` | `tractor_beam_vehicle_increase_distance` | Tractor Beam Vehicle- Increase Distance | all |
| `js1_button18` | MHG lower hat → | `spaceship_scanning` | `v_scanning_trigger_scan` | Activate Scanning |  |
| `js1_button19` | MHG lower hat ↓ | `spaceship_scanning` | `v_dec_scan_focus_level` | Decrease Scanning Angle |  |
| `js1_button19` | MHG lower hat ↓ | `spaceship_salvage` | `tractor_beam_vehicle_decrease_distance` | Tractor Beam Vehicle - Decrease Distance | all |
| `js1_button20` | MHG lower hat ← | `spaceship_radar` | `v_invoke_ping` | Activate Ping (Hold & Release) |  |
| `js1_button21` | MHG lower hat center press | `spaceship_view` | `v_ads_toggle` | Precision Targeting - Toggle On / Off |  |
| `js1_button22` | MHG upper rocker ↑ | `spaceship_weapons` | `v_weapon_preset_next` | Weapon Presets - Next |  |
| `js1_button22` | MHG upper rocker ↑ | `spaceship_missiles` | `v_weapon_cycle_missile_fwd` | Cycle Next Missile Type |  |
| `js1_button22` | MHG upper rocker ↑ | `spaceship_mining` | `v_increase_mining_throttle` | Increase Mining Laser Power |  |
| `js1_button22` | MHG upper rocker ↑ | `spaceship_salvage` | `v_salvage_increase_beam_spacing` | Increase Beam Spacing |  |
| `js1_button23` | MHG upper rocker ↓ | `spaceship_weapons` | `v_weapon_preset_prev` | Weapon Presets - Previous |  |
| `js1_button23` | MHG upper rocker ↓ | `spaceship_missiles` | `v_weapon_cycle_missile_back` | Cycle Previous Missile Type |  |
| `js1_button23` | MHG upper rocker ↓ | `spaceship_mining` | `v_decrease_mining_throttle` | Decrease Mining Laser Power |  |
| `js1_button23` | MHG upper rocker ↓ | `spaceship_salvage` | `v_salvage_decrease_beam_spacing` | Decrease Beam Spacing |  |
| `js1_button24` | MHG upper rocker center | `spaceship_weapons` | `v_weapon_aim_type_cycle` | Aim Mode - Cycle |  |
| `js1_button24` | MHG upper rocker center | `spaceship_mining` | `v_toggle_mining_laser_type` | Switch Mining Laser (Toggle) |  |
| `js1_button24` | MHG upper rocker center | `spaceship_salvage` | `v_salvage_cycle_modifiers_structural` | Cycle Structural Salvage Modes |  |
| `js1_button25` | MHG top mini-stick ↑ | `spaceship_movement` | `v_strafe_up` | Strafe up (abs.) |  |
| `js1_button26` | MHG top mini-stick → | `spaceship_movement` | `v_strafe_right` | Strafe right (abs.) |  |
| `js1_button27` | MHG top mini-stick ↓ | `spaceship_movement` | `v_strafe_down` | Strafe down (abs.) |  |
| `js1_button28` | MHG top mini-stick ← | `spaceship_movement` | `v_strafe_left` | Strafe left (abs.) |  |
| `js1_button29` | MHG top mini-stick - press | `spaceship_movement` | `v_strafe_back` | Throttle - Decrease |  |
| `js1_button49` | AB6 left wing 1 (top) | `spaceship_power` | `v_engineering_assignment_weapons_increase` | Weapons - Increase (Tap) |  |
| `js1_button50` | AB6 left wing 2 | `spaceship_power` | `v_engineering_assignment_engine_increase` | Engines - Increase (Tap) |  |
| `js1_button51` | AB6 left wing 3 | `spaceship_power` | `v_engineering_assignment_shields_increase` | Shields - Increase (Tap) |  |
| `js1_button52` | AB6 left wing 4 (bottom) | `spaceship_power` | `v_engineering_assignment_reset` | Reset Assignments |  |
| `js1_button53` | AB6 right wing 1 (top) | `spaceship_power` | `v_power_toggle_weapons` | Toggle Power - Weapons |  |
| `js1_button54` | AB6 right wing 2 | `spaceship_power` | `v_power_toggle_thrusters` | Toggle Power - Thrusters |  |
| `js1_button55` | AB6 right wing 3 | `spaceship_power` | `v_power_toggle_shields` | Toggle Power - Shields |  |
| `js1_button56` | AB6 right wing 4 (bottom) | `spaceship_power` | `v_engineering_assignment_shields_max` | Shields - Set to Max (Hold) |  |
| `js2_roty` | MTQ throttle lever (RY) | `spaceship_movement` | `v_strafe_forward` | Throttle - Increase |  |
| `js2_slider1` | MTQ SPEEDBRAKE slider - axis ("Dial") | `spaceship_salvage` | `v_salvage_beam_spacing_abs` | Absolute Beam Spacing |  |
| `js2_slider2` | MTQ FLAPS slider - axis ("Slider") | `spaceship_mining` | `v_mining_throttle` | Increase / Decrease Mining Laser Power |  |
| `js2_x` | MTQ Left Module mini-stick - X axis | `spaceship_view` | `v_view_yaw` | Look left / right |  |
| `js2_y` | MTQ Left Module mini-stick - Y axis | `spaceship_view` | `v_view_pitch` | Look up / down |  |
| `js2_button1` | MTQ keypad A1 - hold (~0.25 s) | `spaceship_mining` | `v_jettison_volatile_cargo` | Jettison Cargo | delayed_press |
| `js2_button2` | MTQ keypad A2 | `spaceship_salvage` | `v_salvage_toggle_fire_left` | Toggle Fire Left | press |
| `js2_button3` | MTQ keypad A3 | `spaceship_salvage` | `v_salvage_toggle_fire_right` | Toggle Fire Right | press |
| `js2_button4` | MTQ keypad "A4" | `seat_general` | `v_light_amplification_toggle` | Light Amplification Toggle |  |
| `js2_button5` | MTQ keypad "NAV" (mid-top) | `spaceship_movement` | `v_master_mode_cycle` | Cycle Master Mode (Short Press) | press |
| `js2_button6` | MTQ keypad "HDG" (right-top) | `spaceship_hud` | `v_starmap` | Map |  |
| `js2_button7` | MTQ keypad "SPD" (mid-middle) - tap or hold | `spaceship_quantum` | `v_toggle_qdrive_engagement` | Engage Quantum Drive (Hold) | press |
| `js2_button8` | MTQ keypad "ALT" (right-mid) | `spaceship_movement` | `v_atc_request` | Request Landing | press |
| `js2_button9` | MTQ keypad "FD" (mid-bottom) | `spaceship_movement` | `v_toggle_jump_request` | Jump Drive - Request Jump | press |
| `js2_button10` | MTQ keypad "AP" (right-bottom) | `spaceship_movement` | `v_autoland` | Autoland | press |
| `js2_button11` | MTQ upper encoder CCW | `spaceship_movement` | `v_ifcs_speed_limiter_decrement` | Speed Limiter - Step Down (tap) |  |
| `js2_button12` | MTQ upper encoder CW | `spaceship_movement` | `v_ifcs_speed_limiter_increment` | Speed Limiter - Step Up (tap) |  |
| `js2_button13` | MTQ upper encoder center press | `spaceship_movement` | `v_ifcs_speed_limiter_toggle` | Speed Limiter - Enable / Disable | press |
| `js2_button14` | MTQ lower encoder CCW | `spaceship_movement` | `v_accel_range_decrement` | Acceleration Limiter - Step Down (tap) |  |
| `js2_button15` | MTQ lower encoder CW | `spaceship_movement` | `v_accel_range_increment` | Acceleration Limiter - Step Up (tap) |  |
| `js2_button16` | MTQ lower encoder center press | `spaceship_movement` | `v_ifcs_toggle_gforce_safety` | G-Force Safety On/Off (Toggle / Hold) | press |
| `js2_button17` | MTQ mode knob - detent 1 (full CCW) | `seat_general` | `v_set_guns_mode` | Set Guns Operator Mode |  |
| `js2_button18` | MTQ mode knob - detent 2 | `seat_general` | `v_set_missile_mode` | Set Missile Operator Mode |  |
| `js2_button19` | MTQ mode knob - detent 3 (center) | `seat_general` | `v_set_scan_mode` | Set Scanning Operator Mode |  |
| `js2_button20` | MTQ mode knob - detent 4 | `seat_general` | `v_set_mining_mode` | Set Mining Operator Mode |  |
| `js2_button20` | MTQ mode knob - detent 4 | `turret_movement` | `turret_remote_exit` | Exit Remote Turret |  |
| `js2_button21` | MTQ mode knob - detent 5 (full CW) | `seat_general` | `v_set_salvage_mode` | Set Salvage Operator Mode |  |
| `js2_button21` | MTQ mode knob - detent 5 (full CW) | `seat_general` | `v_enter_remote_turret_1` | Enter Remote Turret 1 |  |
| `js2_button23` | MTQ 3-pos rocker left | `spaceship_power` | `v_power_set_off` | Set Power Off |  |
| `js2_button24` | MTQ 3-pos rocker (right) | `spaceship_general` | `v_flightready` | Flight / Systems Ready |  |
| `js2_button25` | MTQ toggle A up | `seat_general` | `v_unlock_all_doors` | Unlock All Doors |  |
| `js2_button25` | MTQ toggle A up | `seat_general` | `v_open_all_doors` | Open All Doors |  |
| `js2_button25` | MTQ toggle A up | `seat_general` | `v_unlock_all_ports` | Port Unlock All |  |
| `js2_button26` | MTQ toggle A down | `seat_general` | `v_lock_all_doors` | Lock All Doors |  |
| `js2_button26` | MTQ toggle A down | `seat_general` | `v_close_all_doors` | Close All Doors |  |
| `js2_button26` | MTQ toggle A down | `seat_general` | `v_lock_all_ports` | Port Lock All |  |
| `js2_button27` | MTQ toggle B up | `lights_controller` | `v_lights_on` | Headlights (Enable) |  |
| `js2_button28` | MTQ toggle B down | `lights_controller` | `v_lights_off` | Headlights (Enable) |  |
| `js2_button29` | MTQ toggle C up (gear lever) | `spaceship_movement` | `v_retract_landing_system` | Landing System (Retract) |  |
| `js2_button30` | MTQ toggle C down (gear lever) | `spaceship_movement` | `v_deploy_landing_system` | Landing System (Deploy) |  |
| `js2_button49` | MTQ Right Module switch - rest/default | `spaceship_movement` | `v_vtol_off` | Disable VTOL |  |
| `js2_button50` | MTQ Right Module switch - forward-latch | `spaceship_movement` | `v_vtol_on` | Enable VTOL |  |
| `js2_button51` | MTQ Right Module switch - momentary back | `spaceship_movement` | `v_space_brake` | Spacebrake |  |
| `js2_button52` | MTQ "WPN" hat - press | `spaceship_defensive` | `v_shield_reset_level` | Shield reset levels |  |
| `js2_button53` | MTQ "WPN" hat → | `spaceship_defensive` | `v_shield_raise_level_right` | Shield raise level right |  |
| `js2_button54` | MTQ "WPN" hat ← | `spaceship_defensive` | `v_shield_raise_level_left` | Shield raise level left |  |
| `js2_button55` | MTQ "WPN" hat ↓ | `spaceship_defensive` | `v_shield_raise_level_back` | Shield raise level back |  |
| `js2_button56` | MTQ "WPN" hat ↑ | `spaceship_defensive` | `v_shield_raise_level_forward` | Shield raise level front |  |
| `js2_button57` | MTQ "COM" hat - press | `spaceship_targeting` | `v_target_pin_selected` | Pin Selected Target | press |
| `js2_button57` | MTQ "COM" hat - press | `tractor_beam` | `tractor_beam_reset_rotation` | - |  |
| `js2_button58` | MTQ "COM" hat → | `spaceship_targeting_advanced` | `v_target_cycle_hostile_reset` | Cycle Lock - Hostiles - Reset to Closest | press |
| `js2_button59` | MTQ "COM" hat ← | `spaceship_targeting_advanced` | `v_target_cycle_pinned_fwd` | Cycle Lock - Pinned - Forward | press |
| `js2_button60` | MTQ "COM" hat ↓ | `spaceship_targeting_advanced` | `v_target_cycle_all_back` | Cycle Lock - All - Back | press |
| `js2_button61` | MTQ "COM" hat ↑ | `spaceship_targeting_advanced` | `v_target_cycle_all_fwd` | Cycle Lock - All - Forward | press |
| `js2_button62` | MTQ Left Module mini-stick - press | `spaceship_view` | `v_view_cycle_fwd` | Cycle camera view | press |
| `js2_button63` | MTQ throttle dial - fwd/CW click | `spaceship_view` | `v_view_dynamic_zoom_rel_in` | Dynamic Zoom In (rel.) |  |
| `js2_button64` | MTQ throttle dial - back/CCW click | `spaceship_view` | `v_view_dynamic_zoom_rel_out` | Dynamic Zoom Out (rel.) |  |
| `js2_button65` | MTQ Left Module face button | `spaceship_movement` | `v_afterburner` | Boost |  |

## The Xbox controller

Stock but for these (root §4, *Hand-held tractor beam on the Xbox controller* and *Hand mining tool on the Xbox controller*).

| Input | Control | Actionmap | Action | In-game label | Mode |
| --- | --- | --- | --- | --- | --- |
| `gp1_shoulderl` | LB, held | `tractor_beam` | `tractor_beam_decrease_distance` | Tractor Beam - Decrease Distance | all |
| `gp1_shoulderr` | RB, held | `tractor_beam` | `tractor_beam_increase_distance` | Tractor Beam - Increase Distance | all |
| `gp1_triggerl_btn` | LT | `player` | `attackSecondary` | Tool - Secondary Fire |  |
| `gp1_y` | Y, held | `player_choice` | `pc_interaction_mode` | Interaction Mode |  |

## Clears

A clear binds nothing: it empties the action's slot for that device (`js1_ ` the joystick's, `gp1_ ` the gamepad's; root §2.5). *Empties* is what the slot held: a stock joystick input, or an input an earlier version of this profile put there.

| Clear | Actionmap | Action | In-game label | Empties |
| --- | --- | --- | --- | --- |
| `js1_ ` | `spaceship_movement` | `v_ifcs_vector_decoupling_toggle` | Enable / Disable decoupled mode | `js2_button57` (COM hat press, tap) |
| `js1_ ` | `spaceship_movement` | `v_atc_loading_area_request` | Request Cargo Loading | `js2_button8` ("ALT" key, hold, `delayed_press`) |
| `js1_ ` | `spaceship_movement` | `v_toggle_landing_system` | Landing System (Toggle) | `js1_button12` (tap) |
| `js1_ ` | `spaceship_docking` | `v_toggle_docking_request` | Docking (Initiate) | `js2_button10` ("AP" key, tap) |
| `js1_ ` | `spaceship_targeting` | `v_target_pin_selected_hold` | Pin Selected Target (Hold) | `js2_button57` (COM hat press, hold) |
| `js1_ ` | `player_choice` | `pc_interaction_mode` | Interaction Mode | `js1_button6` (hold) |
| `js1_ ` | `vehicle_general` | `v_horn` | Horn | `js1_button8` |
| `js1_ ` | `vehicle_general` | `v_view_yaw` | Look left / right | `js1_x` |
| `js1_ ` | `vehicle_general` | `v_view_pitch` | Look up / down | `js1_y` |
| `js1_ ` | `vehicle_driver` | `v_move` | Drive Forward / Backward | `js1_slider1` |
| `js1_ ` | `vehicle_driver` | `v_yaw` | Yaw Left / Right (Axis / HOTAS) | `js1_x` |
| `js1_ ` | `vehicle_driver` | `v_pitch` | Pitch Up / Down (Axis / HOTAS) | `js1_y` |
| `js1_ ` | `vehicle_driver` | `v_brake` | Brake | `js1_button7` (hold) |
| `js1_ ` | `vehicle_driver` | `v_boost` | Boost | `js1_button8` |
| `js1_ ` | `tractor_beam` | `tractor_beam_increase_distance` | Tractor Beam - Increase Distance | `js1_button3` |
| `js1_ ` | `tractor_beam` | `tractor_beam_decrease_distance` | Tractor Beam - Decrease Distance | `js1_button4` |
| `gp1_ ` | `tractor_beam` | `tractor_beam_reset_rotation` | - | a gamepad input an earlier layout of the block put there |
| `gp1_ ` | `tractor_beam` | `tractor_beam_rotate` | - | a gamepad input an earlier layout of the block put there |
| `gp1_ ` | `tractor_beam` | `tractor_beam_rotate_x` | - | a gamepad input an earlier layout of the block put there |
| `gp1_ ` | `tractor_beam` | `tractor_beam_rotate_z_up` | - | a gamepad input an earlier layout of the block put there |
| `gp1_ ` | `tractor_beam` | `tractor_beam_rotate_z_down` | - | a gamepad input an earlier layout of the block put there |
