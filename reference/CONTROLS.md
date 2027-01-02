# Physical controls: every button number and axis (root §3)

Root [`AGENTS.md`](../AGENTS.md) §3, moved here word for word on 2027-01-01: a pointer to §3 of the root file, anywhere in the repo, means this file. Paths in the text are written from the repo root, and "this file" or "this document" in it means the root file as it was: these reference files together.

Sections:

- 3. Physical control reference
  - 3.1 `js1` - MHG grip (1–29)
  - 3.2 `js1` - AB6 base (49–62)
  - 3.3 `js2` - MTQ throttle (1–65)

---

## 3. Physical control reference

Button indices come directly from the MOZA configurator diagrams (`diagrams/MOZA_AB6.png`, `diagrams/MOZA_MHG.png`, `diagrams/MOZA_MTQ.png`).

### 3.1 `js1` - MHG grip (1–29)

| # | Physical control | # | Physical control |
| --- | --- | --- | --- |
| 1 | Main index **trigger** (blade) | 16 | Right hat - **center press** |
| 2 | Top-left face thumb button | 17 | Lower/front thumb hat - **up** |
| 3 | Lower side button (pinky side) | 18 | Lower hat - **right** |
| 4 | Upper thumb button | 19 | Lower hat - **down** |
| 5 | Lower-center face thumb button | 20 | Lower hat - **left** |
| 6 | Trigger **second stage** (front of trigger) | 21 | Lower hat - **center press** |
| 7 | Left thumb hat - **up** | 22 | Upper thumb **rocker - up** |
| 8 | Left thumb hat - **right** (near knurled wheel press) | 23 | Upper rocker - **down** |
| 9 | Left thumb hat - **down** | 24 | Upper rocker - **center** |
| 10 | Left thumb hat - **left** | 25 | Top coolie/POV hat - **up** |
| 11 | Left thumb hat - **center press** | 26 | Top coolie hat - **right** |
| 12 | Right hat - **up** | 27 | Top coolie hat - **down** |
| 13 | Right hat - **right** | 28 | Top coolie hat - **left** |
| 14 | Right hat - **down** | 29 | Top coolie hat - **center press** |
| 15 | Right hat - **left** | | |

### 3.2 `js1` - AB6 base (49–62)

| # | Physical control | # | Physical control |
| --- | --- | --- | --- |
| 49 | Left wing button 1 (top) | 56 | Right wing button 4 (bottom) |
| 50 | Left wing button 2 | 57 | Left **"Slider"** lever - top |
| 51 | Left wing button 3 | 58 | Left "Slider" lever - middle |
| 52 | Left wing button 4 (bottom) | 59 | Left "Slider" lever - bottom |
| 53 | Right wing button 1 (top) | 60 | Right **"Dial"** lever - top |
| 54 | Right wing button 2 | 61 | Right "Dial" lever - middle |
| 55 | Right wing button 3 | 62 | Right "Dial" lever - bottom |

> **Buttons 25–29 are the MHG's top mini-stick, not a fixed hat.** The "top coolie hat" in these tables is the round thumb control at the top-center of the grip head. It only reports as buttons 25–29 (4 directions + press) while MOZA Cockpit has it in **Button Mapping** mode; in **Axis Mode** it reports two analog axes and no buttons. See §1.1.

> **Wing buttons (49–56)** are plain **momentary pushbuttons** (physically labeled 1–4 per wing): 49–52 = **left** wing, 53–56 = **right** wing. Since 2026-11-26 they are the always-live **power panel** (§4 *Power management*): since 2026-11-28 the left wing holds the power-assignment taps and the reset, and the right wing the power toggles and shields to max (`reference/ISSUES.md` item 29).
>
> ⚠ **Note (corrected):** The left **"Slider"** (57/58/59) and right **"Dial"** (60/61/62) are **mixed-mode levers**, *not* button-only as an earlier version of this doc claimed. Each emits **both** its 3 detent buttons (57 = top/100 … 59 = bottom/0; 60 = top/full … 62 = bottom/0) **and** a continuous **analog axis** - the js1 slider-family `js1_slider1` / `js1_slider2` (which lever maps to which needs `joy.cpl` confirmation, the same counter-intuitive name↔number mapping seen on the MTQ). Both are **maintained** (stay where you leave them), so they suit set-and-hold analog values, not momentary actions. They are currently **UNBOUND** in this combat profile (see `reference/ISSUES.md` item 7 for why). **Which of the two they emit is a MOZA Cockpit setting** (AB6 → Panel Settings → *Slider Axis Mode*, one dropdown per lever): on 2026-11-20 both were set to **Button Mapping** - buttons 57–62 only, no axis (§1.1). Switch a lever to an axis mode before giving it an analog job.

### 3.3 `js2` - MTQ throttle (1–65)

| # | Physical control | # | Physical control |
| --- | --- | --- | --- |
| 1 | Keypad **A1** | 25 | Lower-strip **toggle A** (metal 2-pos) - up |
| 2 | Keypad **A2** | 26 | Lower-strip **toggle A** (metal 2-pos) - down |
| 3 | Keypad **A3** | 27 | Lower-strip **toggle B** (metal 2-pos) - up |
| 4 | Keypad **A4** | 28 | Lower-strip **toggle B** (metal 2-pos) - down |
| 5 | Keypad **"NAV"** (mid-col top) | 29 | Lower-strip **toggle C** (gear-style plastic lever) - up |
| 6 | Keypad **"HDG"** (right-col top) | 30 | Lower-strip **toggle C** (gear-style plastic lever) - down |
| 7 | Keypad **"SPD"** (mid-col middle) | 36–40 | **FLAPS slider** (right, mixed buttons+axis): 40 rest "0" … 36 "FULL" - see slider note |
| 8 | Keypad **"ALT"** (right-col middle) | 31 / 43 | **SPEEDBRAKE slider** (far-left, mixed buttons+axis): 43 rest "DOWN", 31 "ARMED" - see slider note. *(32–35 / 41 / 42 = main-throttle detent buttons, sent only in MOZA's Button detent mode - see §1.1)* |
| 9 | Keypad **"FD"** (mid-col bottom) | 49/50/51 | Right Module **3-position switch** - 49 rest, 50 latched-forward, 51 momentary-back |
| 10 | Keypad **"AP"** (right-col bottom) | | |
| 11 | Upper round encoder - CCW/left | 52–56 | Right Module **"WPN" hat** (smaller, 4-way + press): 56↑ 55↓ 53→ 54← 52=press |
| 12 | Upper encoder - CW/right | 57–61 | Right Module **"COM" hat** (larger, 4-way + press): 61↑ 60↓ 58→ 59← 57=press |
| 13 | Upper encoder - center press | 62 | Left Module **analog mini-stick press** (stick axes `js2_x`/`js2_y`, center 32767) |
| 14 | Lower encoder - CCW/left | 63 | **Throttle-lever dial** - forward/CW click (incremental encoder; pairs with 64) |
| 15 | Lower encoder - CW/right | 64 | **Throttle-lever dial** - back/CCW click (incremental encoder; pairs with 63) |
| 16 | Lower encoder - center press | 65 | Left Module face button |
| 17–21 | **Rotary mode-selector knob** - 5 detents physically engraved **1–5** (17 = pos 1/full CCW … 21 = pos 5/full CW); rests on one | | |
| 22/23/24 | 3-position rocker (23 L / 22 C / 24 R) | | |

**Axes** (confirmed in `joy.cpl`): the **throttle is a synced pair of bodies** reporting as **X Rotation + Y Rotation** = `js2_rotx` + `js2_roty`; the throttle is bound on `js2_roty` (`v_strafe_forward`) and its twin `js2_rotx` is left alone. With MOZA's **Reverse Thrust** detent mode on (§1.1) the lever travel behind the idle detent reports as a second pair, **Z + Z Rotation** = `js2_z` + `js2_rotz` (MOZA's names). Both are unbound since the evening of 2026-11-26: reverse is the MHG stick press (`js1_button29` on `v_strafe_back`, `reference/ISSUES.md` item 24). From 2026-11-20 until then `js2_rotz` was a proportional reverse. Raw readings seen in MOZA Cockpit on 2026-11-20, before the idle calibration: rear stop 0, lower (idle) detent ≈ 8400, forward detent ≈ 51600, front stop 65535 - so with the lever's range calibrated over its full travel the forward detent sat at roughly 75 % throttle. **Since 2026-11-27 the range is calibrated between the two detents and the detent mode is *Disabled* (§1.1, `reference/ISSUES.md` item 25):** `js2_roty` runs from 0 at the idle detent to full at the forward detent, and the Z / RZ pair is not output. The **Left Module mini-stick** = `js2_x` (camera yaw) / `js2_y` (camera pitch) drives **camera look**. The two side sliders are the slider-family axes: **FLAPS** (far right) = joy.cpl's **"Slider"** axis = `js2_slider2`, and **SPEEDBRAKE** (far left) = joy.cpl's **"Dial"** axis = `js2_slider1` - both set in MOZA Cockpit to output their axis (§1.1), now bound to mining-power / salvage-spacing (see slider note). *(The joy.cpl name↔SC number is counter-intuitive - "Slider"→slider2, "Dial"→slider1 - confirmed via SC's in-game binder, not guessable from joy.cpl.)*

> **Throttle-lever dial (buttons 63/64):** a **detented thumb dial on the throttle lever**, *not* two Left-Module face buttons as an earlier version of this doc claimed. It is an **incremental rotary encoder** - each forward/CW click pulses button **63**, each back/CCW click pulses button **64** (a momentary pulse per click, no held/latched state). It is therefore only suited to **increment/decrement** pairs - it can't cleanly hold or toggle. It is **buttons-only** (no axis); the configurator's analog **"Dial"** axis is a *different* control - `joy.cpl` confirmed that axis is the **SPEEDBRAKE slider**, not this wheel (an earlier version of this doc guessed the Dial axis was this wheel - wrong). Note the "increment/decrement only" caveat is soft - a single deliberate click *does* fire a toggle once (ESP worked fine on it); it's just that *rolling* the wheel flips a toggle repeatedly, which is why ESP was moved off to A4. 63/64 drive `v_view_dynamic_zoom_rel_*`, which works in the **cockpit**; the 3rd-person `v_view_zoom_*` pair that once rode along on the same clicks was removed as dead. The other three zoom pairs (`zoom_*` / `spectate_*` / `pc_*`) are on-foot/spectator/interaction and can't fire from a pilot seat (rig is **vehicle-only**, see §1). The `view_fov`+camview experiment was **removed** - 3rd-person FoV zoom needs a *held* modifier (kb F4), and a momentary dial click can't hold anything (confirmed: stacking `view_fov` + `view_enable_camview_mode` on one click did nothing). So the dial does **cockpit zoom only**; 3rd-person FoV zoom stays on the keyboard (or a MOZA Pithouse macro that emits "hold F4 + tap NumPad±" per click). Buttons 63/64 firing is **confirmed in joy.cpl**. *(Buttons 62 and 65 are still believed to be the Left-Module mini-stick press and a face button respectively - re-verify if you find otherwise.)*

> **Side sliders - FLAPS (right) & SPEEDBRAKE (left):** two smooth-action levers. What each emits is a MOZA Cockpit setting (MTQ → Settings → *Flaps* / *Speedbrake*, §1.1); the profile only needs their **analog axes** (joy.cpl's **"Slider"** and **"Dial"**). In the June 2026 software both ran in a buttons-**and**-axis "mixed mode", which is what the detent numbers below describe. On 2026-11-20 FLAPS was set to **Axis Mode** (axis only - the detent buttons 36–40 are not emitted) and SPEEDBRAKE to **Split Mapping** (the 43 / 31 clicks plus the axis).
> - **FLAPS** (right): 5 engraved detents - **"0"** = button **40** (rest) · **"1"** = 39 · **"2"** = 38 · **"3"** = 37 · **"FULL"** = 36 - plus a smooth axis across the full throw.
> - **SPEEDBRAKE** (far left): rests at button **43** (engraved **"DOWN"**); a gentle nudge to the single click hits button **31** (**"ARMED"**); past that it slides smoothly to the bottom with **no further buttons** - just the axis down to 0.
>
> Both levers stay where you leave them (**maintained**, not self-centering), so they suit **set-and-hold analog values**, *not* momentary actions. **Now bound and confirmed in-ship (Golem + Salvation):** **FLAPS ("Slider" axis = `js2_slider2`) → mining laser power** (`v_mining_throttle`; rest ≈ 20% laser floor → FULL = 100%, no invert) and **SPEEDBRAKE ("Dial" axis = `js2_slider1`) → salvage beam spacing** (`v_salvage_beam_spacing_abs`; auto-mapped, no range to set) - both **modal** (active only in Mining / Salvage operator mode, so no flight/combat conflict). The **X/Y-Rotation** axes are the synced throttle pair, *not* these sliders. *(Buttons 32–35 and 41 / 42 are the main-throttle **detent buttons**, sent only while MOZA's Limit Output Mode is *Button*: observed on 2026-11-20 in that mode, the levers at rest lit **33 + 35**, pulled fully back they lit **32 + 34**, and 41 / 42 sit at the forward detent; 32 / 33 / 41 belong to the left body and 34 / 35 / 42 to the right, lighting in pairs because the bodies are synced. Until 2026-11 reverse was bound to button 34. The rig now runs in *Reverse Thrust* mode, where none of these are sent and reverse is the `js2_rotz` axis - §1.1.)*

> **Keypad labels (physical):** All keypad soft buttons (1–10) are **momentary press**. Left column = **A1–A4** (buttons 1–4). The mid+right 2×3 grid is engraved with MCP-style autopilot labels - **NAV** (5) · **HDG** (6) / **SPD** (7) · **ALT** (8) / **FD** (9) · **AP** (10) - repurposed to SC functions (see §4). The rotary knob's detents are engraved **1–5**.

> ⚠ **Note:** Buttons **44–48** are not present/labeled on the MTQ diagram - don't bind to them. The **rotary mode-selector knob does emit numbered buttons**: its five detents are **17–21** (see the row above). *(An earlier version of this doc wrongly described 17–21 as a "thumb directional hat" and claimed the rotary emits no buttons - both were incorrect; the diagram shows the knob's detents numbered 17–21.)*
