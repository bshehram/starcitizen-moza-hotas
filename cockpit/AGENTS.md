# `cockpit/`: the AB6's MOZA Cockpit preset

`MOZA_AB6_Star_Citizen.preset` is the AB6 base's "Star Citizen" force-feedback preset, byte for byte as MOZA Cockpit saved it: the user's chosen set. `python tools/cockpit_preset.py check [--base]` compares it with Cockpit's preset, Cockpit's device file and the base, and writes nothing; `pull` brings Cockpit's preset into the repo; `install --yes` puts the repo's back. For people: [`README.md`](README.md).

## Rules

- **Cockpit's sliders are the only way to change a setting.** One touch writes the base and Cockpit's device file, and auto-save writes the preset about 4 s later, so the three stay in step. Nothing here writes the base through MOZA's SDK: `check --base` only reads.
- **The values are the user's.** One changes on their word only: they move the slider, then `pull`, `check --base`, and the new value goes into the table of `notes/preset.md` (a test compares it with the file) and into `reference/HARDWARE.md` §1.1.
- **Never put Cockpit's other files here** (its device file, `lastLoadPresets.json`, its journal and logs): they hold the base's hardware id or a path under the user's profile. The preset is safe: numbers, booleans and lists of numbers, which the tool's fence checks at `pull` and `install`.
- **The preset stays LF** (`.gitattributes` here): Cockpit writes LF, and a CRLF copy would never equal it.
- **Before `install`, quit Cockpit from its tray icon** (closing the window only hides it): the tool refuses while Cockpit runs. Our force-feedback effects (`ffb/`) need Cockpit running, so they stop too.
- **Auto-save keeps every touch,** a stray one too: `check` shows it as `PRESET-DIFF`.
- **Cockpit's *Load last preset on startup* stays on,** or Cockpit loads its idle preset at every start (`IDLE-AT-START`). *Return to Idle Preset* and *Initialize* do the same on one click (`BASE-DIFF`): load the Star Citizen preset again.
- **Another game's preset left loaded stays loaded** when Star Citizen starts: Cockpit has no Star Citizen entry to switch on (`NOT-LOADED`).
- **A repo-to-Cockpit routine is verified only once it ran and `check --base` came back as expected.** The import on a fresh install is a trial, not yet run.

## Index

| File | Holds | Open when |
| --- | --- | --- |
| `notes/preset.md` | What the file is, the three places that must agree, the three routines step by step, the traps, what `check` found on the real base, the fourteen watched settings and the reason for each value | Before a `pull` or an `install`; `check` prints a difference; a value changed |
| `../tools/cockpit_preset.py` (its docstring), `../tools/AGENTS.md` | Statuses, exit codes, the fence | A status you cannot read |

Tests: `python tools/test_cockpit_preset.py`, on the invented `tools/cockpit_preset_fixture/` (no real id in it: keep it so).
