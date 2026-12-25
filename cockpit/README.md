# MOZA Cockpit: the settings behind the rig

Two things that live in MOZA Cockpit and not in the game: the few device settings the
[binding profile](../README.md#the-binding-profile) counts on, and my AB6's "Star Citizen" preset, the
feel of the base itself.

## What the profile expects

| Device | Setting in MOZA Cockpit | Set it to | Otherwise |
| --- | --- | --- | --- |
| **MHG grip** | Grip Settings: the top mini-stick's mode | **Button Mapping** | It sends an axis instead of buttons 25 to 29, and the strafes and reverse are dead. |
| **MHG grip** | *Press stick to switch mode* | **Off** | Pressing the mini-stick, which is reverse, changes its mode in flight. |
| **MHG grip** | *Enable Yaw Axis Output* | **On** | The twist does not yaw. |
| **MTQ throttle** | Throttle Detent Settings: *Limit Output Mode* | **Disabled** | A band of the lever's travel goes to other axes or buttons, which are not bound. |
| **MTQ throttle** | Panel Axis Calibration | Sweep the levers **only between the idle detent and the forward detent** | Full thrust sits past the forward detent, or the ship creeps forward at idle. If it creeps anyway, start the sweep a few millimeters forward of the idle detent. |
| **MTQ throttle** | *Throttle Input Sync* | **On** | The two levers no longer count as one throttle. |
| **MTQ throttle** | Flaps, and Speedbrake | **Axis Mode**, and **Split Mapping** (any mode that sends the axis) | Mining laser power (Flaps) and salvage beam spacing (Speedbrake) are dead. |
| **AB6 base** | Force feedback mode | **Integrated**, Spring above zero | Only for the [force feedback service](../ffb/README.md); the spring is what centers the stick. |

The grip and the throttle have no presets in Cockpit, so look at these again after a MOZA update.

## The AB6 preset

`MOZA_AB6_Star_Citizen.preset` is my base's preset as MOZA Cockpit saved it: the spring, damper,
inertia, friction, overall intensity, Adaptive Centering and the rest (343 settings in all). It is the
source of truth in git for the base's feel. To try it, import the file with Cockpit's Preset Library
and **Load** it onto the AB6; I have not run that import on a fresh Cockpit yet, so save your own
preset first. Its force feedback part in short: Integrated mode, Spring 75, Damper 40, Inertia 10,
Friction 10, overall intensity 100, Adaptive Centering 40 with a range of 20.

The rest of this page is for keeping a preset in git, as I do.

## Where it belongs

The file is a copy of Cockpit's own preset file, byte for byte. In Cockpit it lives in
`Documents\MOZA Cockpit 2.0\PresetLibrary\`, under the name
`{b63d5e2f-277e-4bc1-92f6-8fe2aa010174}.preset` (Cockpit's id for this preset). Cockpit reads it
when it starts, so a copy put there takes effect only after **Cockpit is quit and started again,
and the preset is loaded** onto the AB6.

## Three places that must agree

The settings live in three places at once: the **base** itself (its own memory), Cockpit's **device
file** for this base, and Cockpit's **preset**. Cockpit's sliders keep all three in step: one touch
writes the base and the device file at once, and Cockpit saves the preset about four seconds later.
**So the way to change a setting is a slider in Cockpit**, then a `pull` into the repo.

## The three routines

| Direction | What to do | State |
| --- | --- | --- |
| Cockpit -> repo (the normal one) | Move the sliders in Cockpit, with the game closed. Then `python tools/cockpit_preset.py pull` copies the preset into this folder, and `python tools/cockpit_preset.py check --base` compares the repo, Cockpit and the base. Commit. | Working (2026-12-13). |
| Repo -> Cockpit, on this PC (put a saved version back) | Quit Cockpit from its **tray icon** (closing its window only hides it). Run `python tools/cockpit_preset.py install --yes`: it refuses while Cockpit runs, keeps a dated backup of Cockpit's file, then copies the repo's file in. Start Cockpit: with *Load last preset on startup* on, it applies the preset to the base. Run `check --base`. If the base did not follow, choose the preset in Cockpit's Preset Library and **Load Now**. | **Run once on Dec 13, 2026: passed** (the base matched the repo copy afterward). |
| Repo -> Cockpit, a fresh install (Cockpit has no such preset) | Import the file with Cockpit's Preset Library, then **Load** it onto the AB6, then `check --base`. | **A trial, not yet run.** |

## Traps

- **Keep *Load last preset on startup* on** (Cockpit's settings). Off, Cockpit loads its idle preset
  at every start: intensity 70, Spring 50, Damper 30, Inertia 10, Friction 10. `check` says
  `IDLE-AT-START`.
- **Avoid *Return to Idle Preset*** (and *Initialize*): one click puts the idle values on the base.
  Load the Star Citizen preset again afterwards.
- **Cockpit saves every touch of a slider,** an accidental one too, a few seconds later. `check`
  shows a stray touch as `PRESET-DIFF`; move the slider back, or put the repo's version back.
- **An FS2024 preset can stay loaded.** Cockpit switches presets by game, and Star Citizen is not
  one of its games, so nothing switches back to this preset when Star Citizen starts. `check` says
  `NOT-LOADED`.

## The check

`python tools/cockpit_preset.py check` compares this file with Cockpit's preset and device file and
writes nothing; `--base` also reads the base's settings through MOZA's SDK (read-only, with Cockpit
running). The statuses and exit codes are described in the [tools README](../tools/README.md).

Nothing in this folder is personal: the preset holds only numbers. Cockpit's device file and its
other files hold the base's hardware id, so they never come into the repo.
