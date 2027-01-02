# The AB6's "Star Citizen" preset: the file, the three places, the routines, the traps, the watched settings

This folder's working notes as they stood until 2027-01-01, word for word. `tools/test_cockpit_preset.py` reads this file: the table under *The watched settings* must hold the tracked preset's values, and the words it shares with `cockpit/README.md` stay. Paths in the text are written from `cockpit/`.

Sections:

- What the file is
- Three places that must agree
- The routines
- Traps
- What the check found on the real base (2026-12-13, 2:48 PM, game closed) [seen]
- The watched settings
- The tool, in short

---

MOZA Cockpit's side of the rig: the AB6 base's **"Star Citizen" preset**, tracked byte for byte as
[`MOZA_AB6_Star_Citizen.preset`](../MOZA_AB6_Star_Citizen.preset), and the tool that keeps it, Cockpit
and the base in step, [`../tools/cockpit_preset.py`](../../tools/cockpit_preset.py). The user's own
page is [`README.md`](../README.md). The design and every fact behind it is T702's
(`.claude/scbot/notes/T702/RECOMMENDED.md`, git-ignored); built in T704 (2026-12-13).

## What the file is

- **Cockpit's preset file, copied as it is.** JSON, LF, no BOM, 2-space indent: 200
  `device_params` (mode, torque, intensity, game gain, the four forces, Adaptive Centering,
  temperature mode, curves, limits) and 143 `telemetry_params` (Cockpit's telemetry effects, which no
  game feeds here), and twelve top-level fields. In Cockpit it lives at
  `Documents\MOZA Cockpit 2.0\PresetLibrary\{b63d5e2f-277e-4bc1-92f6-8fe2aa010174}.preset`, listed in
  `PresetIndex.index` beside it **[seen 2026-12-13]**. The `uuid` is the random id Cockpit gave the
  preset, not an id of the PC, the account or the base; it stays, so a copy lands on the same library
  entry. `date` is the save time (Unix seconds) and is never compared.
- **The values it holds are the user's chosen set** (their choice through the lead, about 2:38 PM on
  2026-12-13, set A of T702 with the intensity back to 100 **[told]**). They moved the sliders in
  Cockpit themselves and saved the preset from Cockpit's preset drop-down (about 2:42 PM **[told]**;
  the file's `date` is 2:42:22 PM **[seen]**). The lead's read-only SDK read at 2:43 PM gave the same
  values on the base **[seen]**, and the first `pull` (2:47 PM) brought the file into the repo.
- **Safe to publish:** every setting is a number, a boolean or a list of numbers, and the top-level
  fields are the twelve `cockpit_preset.py` allows, each of the shape today's file has (its fence,
  which `pull` and `install` run, `../tools/AGENTS.md`). Never put Cockpit's other files here:
  `DeviceParameter\AB6\<base id>.json`, `lastLoadPresets.json`, `DeviceConfiguration\*.json`, the
  journal and the logs hold the base's hardware id or a path under the user's profile.
- **A `.preset` file is not a control profile,** so the game does not list it (root `AGENTS.md`,
  *Folder layout*). `.gitattributes` here keeps it LF on a Windows checkout (`core.autocrlf` is true
  in this repo; Cockpit writes LF), or the repo's copy would never equal Cockpit's.

## Three places that must agree

| Place | What it holds | How it changes |
| --- | --- | --- |
| **The base itself** | Every parameter (385 by the SDK's list), in its own memory; survives power-off. | A Cockpit slider writes one parameter at once; a preset load writes many. |
| **Cockpit's device file**, `Documents\MOZA Cockpit 2.0\DeviceParameter\AB6\<base id>.json` | 14 of the values, for this one base (`device_params`), and `owned_device_params` with `restorePolicy: automatic`. Its name is the base's hardware id. | Written with each slider touch. |
| **Cockpit's preset** (the tracked file) | All 343 settings. | Auto-save writes it about 4 s after the last slider touch. |

**Cockpit's sliders are the way to change the settings** [seen 2026-12-13, T702]: one touch writes the
base and the device file, and auto-save writes the preset, so all three stay in step. Writing the
base through MOZA's SDK would leave two masters (the next Cockpit start would most likely put the
preset's values back **[inferred]**), and nothing here does it: `check --base` only reads.

## The routines

| Direction | Routine | State |
| --- | --- | --- |
| **Cockpit -> repo** (the normal one) | Move the sliders in Cockpit (the game closed); wait for auto-save; `python tools/cockpit_preset.py pull`; `python tools/cockpit_preset.py check --base`; update the table below and root `AGENTS.md` §1.1; commit. | Every step seen working on 2026-12-13 (the first pull at 2:47 PM). |
| **Repo -> Cockpit, this PC** (undo a change, or put a version back) | 1. Quit Cockpit from its **tray icon** (closing the window only hides it). 2. `python tools/cockpit_preset.py install --yes`: refuses while `MOZA Cockpit.exe` or `cockpit-native.exe` runs, keeps a dated backup of Cockpit's file under `%LOCALAPPDATA%\scbot-cockpit\backup\<yyyymmdd-hhmmss>\`, then copies the repo's file over it byte for byte. 3. Start Cockpit: with *Load last preset on startup* on, it applies the last loaded preset to the base. 4. `check --base`. If the base did not follow: Cockpit's Preset Library, choose the preset, **Load Now**. | **Run once, 2026-12-13, 3:33 PM, with the user's OK: passed [seen].** The user quit Cockpit from the tray; `install` backed up and found Cockpit's file already the repo's, byte for byte; Cockpit restarted; `check --base` at 3:33 PM: 346 OK, 0 BASE-DIFF (the two `DynamicConditionForceEnable` lines now agree: Cockpit's start applied the whole preset), exit 0. Not yet seen: a changed file taken in behind Cockpit's back (the index's `date` no longer matching) |
| **Repo -> Cockpit, a fresh install** (the library has no such preset; `install` refuses and says so) | Cockpit's Preset Library import (its code has an import with "Preset import successful"), then **Load** onto the AB6; then `check --base`. | **Trial, not yet run.** Not known: where the import button is, and what it does with a uuid already in the library. |

Call a repo -> Cockpit routine verified only after it was run once and `check --base` came back as
expected.

## Traps

- ***Load last preset on startup* off:** Cockpit then loads its idle preset at every start (its own
  text: "If unchecked, Cockpit will load a default idle preset every time it starts"): intensity 70,
  Spring 50, Damper 30, Inertia 10, Friction 10. `check` reports `IDLE-AT-START`.
- ***Return to Idle Preset*** (a quick action) and *Initialize* (Expert Settings) do the same on one
  click. Afterwards `check --base` shows `BASE-DIFF`s; load the Star Citizen preset again.
- **Auto-save saves every touch,** an accidental one too, about 4 s later. There is no undo but moving
  the slider back, or `install` from the repo. `check` after a session shows a stray touch as
  `PRESET-DIFF`.
- **An FS2024 preset left loaded:** *Auto-switch presets* is on, and Star Citizen is not among
  Cockpit's games, so nothing switches back for it. Once FS2024 is set up in Cockpit, an AB6 preset
  matched to an aircraft stays loaded when Star Citizen starts **[inferred, T633]**. `check` reports
  `NOT-LOADED` when `lastLoadPresets.json` names another preset.
- **Our force-feedback service needs Cockpit running** (MOZA's SDK talks to it), so quitting Cockpit
  for `install` also stops the service's effects (`ffb/`).

## What the check found on the real base (2026-12-13, 2:48 PM, game closed) [seen]

`check` exited 0 (OK 346). `check --base` read 200 of 200 `device_params` and found four differences:

- **`Main_DynamicConditionForceEnable_Aileron` and `_Elevator`: the preset 1, the base 0.** Real
  differences, unexplained. Cockpit's start-up apply wrote 11 parameters at 6:10 AM that day, and
  these two may never have been written to the base **[verify]**. Left as `BASE-DIFF` on purpose (the
  lead's ruling) for the install trial. **Settled 2026-12-13, 3:33 PM [seen]:** after the trial's
  Cockpit restart both read 1 on the base, and `check --base` exits 0.
- **`Main_VariablePointCurve_AileronPositiveBack` and `_ElevatorPositiveBack`:** the same 6 points;
  after them the preset pads with 0, the base with 255. A curve reads as [N, x1, y1, ... xN, yN] and
  then unused values **[inferred from these two]**, so against the base the tool compares N and the N
  points only and prints the padding as a `NOTE` (the lead's ruling, T704). A changed point or a
  different N is still a `BASE-DIFF`. Two preset files are compared whole.

## The watched settings

The fourteen settings of T702's §4, with the values of the tracked file. `tools/test_cockpit_preset.py`
fails when a value here differs from the file's: after a `pull` that moves one, change it here and in
root `AGENTS.md` §1.1. "Default" in the reasons is MOZA's AB6 idle preset.

| Setting (Cockpit's label) | Parameter | Value | Why |
| --- | --- | --- | --- |
| Force Feedback Mode | `Main_CtrlModeSet` | 2 (Integrated) | MOZA recommends it, and the SDK's effects (`ffb/`) play in it or in Telemetry (0), not in DirectInput (1) **[ref: SC FFB]**. |
| Temperature Control | `Main_Steer_TempProtectMode` | 2 (Aggressive) | Conservative may fade the force in a long fight. 2 is taken to be Aggressive from a screenshot beside a read **[verify]**. |
| Maximum Torque Output | `Main_Steer_TorqueMax` | 100 | It clips, it does not scale; every official MOZA preset uses 100. |
| Overall Force Feedback Intensity | `Main_Steer_AllStrengthCoefficient` | 100 | The volume of everything the base does, its own spring included; 100 until 2:15 PM on 2026-12-13, 75 for half an hour, then back to 100 (the user's choice). |
| Game Force Feedback Gain | `Main_Steer_GameForceFeedbackCoefficient` | 100 | Star Citizen sends the stick nothing; 100 cannot mute the SDK's effects. |
| Spring | `Main_Steer_SpringCoefficient` | 75 | The centering flown since 2026-11-20 (default 50). |
| Damper | `Main_Steer_DampCoefficient` | 40 | Settles a released stick without swinging past center; 75 until 2:42 PM on 2026-12-13. |
| Inertia | `Main_Steer_InertiaCoefficient` | 10 | MOZA: start low, it makes the stick sluggish; 75 until 2:42 PM. |
| Friction | `Main_Steer_FricCoefficient` | 10 | A constant drag swallows small corrections and vibrations; 75 until 2:42 PM. |
| Adaptive Centering | `Main_Steer_StartForceEnable` | 1 (on) | A breakout force (MOZA's own name for it, in the command list inside `MOZA_SDK.dll` **[seen, T832]**) that pulls a released stick home against the base's own drag. Cockpit 2.0.0.132 shows it on the AB6's *Advanced Settings* tab, under *Centering*, as *Adaptive Centering Compensation* **[seen, the user's screenshot, 2026-12-14]**. |
| Hands-off Detection | `Main_Steer_StartForceHandsOffEnable` | 1 (on) | The user's setting. Cockpit's tooltip: it detects whether the pilot has let go of the stick, to decide when adaptive centering steps in **[seen, translated from Cockpit's code, T832]**; the flight traces of 2026-12-14 agree (a hand-led stick got about 3 % of torque at 5 % deflection, a released one 11 to 20 %) **[seen, T832]**. So the breakout force acts on a released stick and stays out while flying **[inferred]**. |
| Adaptive Centering: Effect Strength | `Main_Steer_StartForceCoefficient_ALL` | 40 | Back to 40 at the user's choice at about 10:35 AM on 2026-12-15, after flying 60 / 30 that morning: the stick returned to center no faster in flight, and on the bench a released stick overshot center more (`reference/ISSUES.md` item 37; 60 / 30 is also about as far as the bench's `scale` step passes, ruling T846) **[seen; the choice told]**. 60 from about 8:13 PM on 2026-12-14 ("better, want more" after 40 / 20 [told]); 40 from 7:12 PM that day, about twice the pull of 20 **[inferred, T832]**, the first step for a quicker, firmer return of a released stick (Spring, Damper, Inertia and Friction kept). At 20 (MOZA's recommended value with low drag, from 2:42 PM on 2026-12-13) it measured about 18 % of full torque **[seen, T832, from `grip`]**; 100, then 75, until 2:42 PM on 2026-12-13. |
| Adaptive Centering: Effective Range | `Main_Steer_StartForceTransitionZone_ALL` | 20 | Cockpit's *Compensation Effective Range*: the deflection over which the pull builds **[inferred, T832]**; 20 with Strength 40 keeps the center no steeper than 20 / 10 did. Back to 20 with Strength 40 at about 10:35 AM on 2026-12-15 (the user's choice; 30 from about 8:13 PM on 2026-12-14, 20 from 7:12 PM that day); 10 (MOZA's recommended value) from 2:42 PM on 2026-12-13; 75, then 50, until then. |
| Advanced mode | `Main_Steer_AdvancedSettingEnable` | 0 (off) | Per-axis factors, all 100: nothing to gain. |

## The tool, in short

`python tools/cockpit_preset.py check [--base]` (writes nothing), `pull`, `install --yes` (run once, passed, 2026-12-13).
Statuses, exit codes and the rules are in the script's docstring and in
[`../tools/AGENTS.md`](../../tools/AGENTS.md). Tests: `python tools/test_cockpit_preset.py` on the
invented `tools/cockpit_preset_fixture/` (no real id: keep it that way).
