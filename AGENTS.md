# MOZA HOTAS for Star Citizen: the binding profile and what is built beside it

`MOZA.xml` is the control profile the game loads for a MOZA flight rig. Beside it: its reference and tools, a side-screen dashboard, a force-feedback service and SC Guide. The repo is public. Tooling is Python 3, run from this folder (`python -m pip install -r tools/requirements.txt`). The user starts a session with `@SCBOT.md`, their standing brief.

Every session loads this file, so it holds only what you must know before you know to look. The detail is in `reference/`, one topic a file: open the one a task needs (index below).

## The rig

- **`js1`** is the MOZA MHG grip (buttons 1-29) on the AB6 force-feedback base (49-62): `js1_x` roll, `js1_y` pitch, `js1_rotz` twist = yaw. **`js2`** is the MOZA MTQ throttle (1-65): `js2_roty` throttle, `js2_slider2` FLAPS = mining laser power, `js2_slider1` SPEEDBRAKE = salvage beam spacing, `js2_x` / `js2_y` mini-stick = camera look.
- **Ships only.** On foot and in ground vehicles the user plays on an Xbox controller on the game's stock layout, so the rig has no on-foot and no `vehicle_*` bindings, only clears there, and none is added. `MOZA.xml` holds two controller blocks, the only exceptions: the hand-held tractor beam (RB push, LB pull, *Interaction Mode* on Y, rotation cleared) and the hand mining tool (gather beam on LT). Nothing else on the controller changes without the user's word.
- **The MHG trigger, hats and rocker do a different job in each operator mode** (guns, missile, scan, mining, salvage: the MTQ knob's detents 1 to 5). Only operator-gated actionmaps may share a button. A map that is always live (power, defensive, movement, view, `seat_general`) never shares one.
- **One-shot rig buttons name `activationMode="press"`,** the user's choice: a quick click fires whatever the lag. On purpose not: A1 jettison is a hold (`delayed_press`), LAMP on A4 keeps the stock `tap` (the Stream Deck's key needs it), boost and the zoom dial are stock, the OX's tractor distance is `all`.
- **The AB6 must be powered and seen by MOZA Cockpit before the game starts,** or it is missing from the game's joystick list and every `js1_` binding is dead. The order of the `Connected joystickN` lines in `Game.log` is not the instance order: the saved profile keeps each instance on its device by product GUID.
- **Some of the layout lives in MOZA Cockpit, not in the file,** and a MOZA update can change it: the MHG mini-stick in Button Mapping mode, the MTQ detent mode Disabled with the lever calibrated between its detents, FLAPS and SPEEDBRAKE sending their axes, the AB6 on Integrated force feedback with its Spring above zero.

## Rules that fail silently

- **`MOZA.xml` stays in this folder and is the only control-profile `.xml` anywhere under it.** The game lists profile files from subfolders too, so a copy shows up as a second profile. A copy is named `.xml.txt`.
- **An action sits in the actionmap the game defines for it,** or the game drops the binding with no error. The catalog's section heading is the actionmap. One action name can be in two maps (ship, ground vehicle): two separate bindings.
- **One joystick input per action, `js1` and `js2` together.** Of two joystick `<rebind>` lines the game keeps the last. Each device type has its own slot, so a joystick line and a gamepad line in one `<action>` are fine.
- **A clear is `input="js1_ "`,** the prefix and one space (`gp1_ ` for the gamepad). It belongs only on an action the profile does not bind on that device: beside a rebind it wipes it.
- **The game's defaults stay live under the profile.** Stock joystick bindings land on `js1`. One that the profile neither rebinds nor clears fires together with whatever the profile put on that button (a `GHOST`).
- **Loading is an overlay, not a reset.** A binding taken out of the file stays in the game until a clear or the game's menu removes it (a `LEFTOVER`). A rebind loaded without a mode keeps the mode the game held: name the mode when it changes.
- **A load from the Options menu asks which device each part goes to,** and its GamePad list starts on *None*: pick the controller, or its lines are not loaded.
- **Loaded is not flown.** Written, checked, accepted by the game and confirmed in a ship are four states: say which. Every fact carries how it is known: `[game]`, `[seen]`, `[told]`, `[ref]`, `[inferred]`, `[verify]`.
- **`tools/regen_cards.py` quotes sentences of the `reference/BINDINGS-*.md` files, `reference/FLEET.md` and `reference/ISSUES.md` word for word** (`STATUS`, `MAPS`), and `dashboard/tests/test_rig.py` fails when one changes. Rewrite a quoted sentence together with its quote, and keep it unique.
- **`diagrams/` is source art: never edited or deleted. `cards/` and `dashboard/web/rig/` are generated: never edited by hand.**
- **Nothing personal in a tracked file:** no name, handle, e-mail, id, PC part or setting, or path under the user's profile.
- **A headless browser starts only through `tools/headless.py`** (an unprepared one locked the user's Windows account), and nothing heavy runs while the game does: no test suite, no browser, no `Data.p4k` read.

## Changing a binding

1. Find the action in `reference/SC_KEYBINDS_DATABASE_v5.0.md` (its section heading is the actionmap) and the control in `reference/BINDINGS.md`. Moving a control the user did not name waits for their answer.
2. Edit `MOZA.xml`. `python tools/gamedata.py check` must exit 0: `UNKNOWN`, `WRONG-MAP`, `MULTI-BIND`, `PAD-INPUT`, `BAD-PREFIX` and `STRAY-PROFILE` fail it, and the known `GHOST` list is expected.
3. Say the same thing in the table's row, in the binding's own subsection (the table's head says which file), in its card row and `STATUS` entry in `tools/regen_cards.py`, and in `reference/README.md`'s list of what is flown. Then `python tools/regen_cards.py` and `python -m unittest discover -s dashboard/tests -p "test_rig.py"`. Every step: `reference/CARDS-AND-RIG.md` §8.3.
4. The user loads it (console `pp_rebindkeys MOZA.xml`, or Options > Keybindings > Control Profiles) and quits the game. Then `python tools/validate_actionmaps.py` must exit 0: `MISMATCH`, `INPUT-DIFF` and `LEFTOVER` fail it.

**No dated entry goes in this file.** A finding or a change is a numbered item at the end of `reference/ISSUES.md`. What it leaves open is a line in `reference/OPEN.md`, taken out when settled. What the checks said after a change or a load is an entry at the end of `reference/LOADS.md`. A ship bought or melted is `reference/FLEET.md`.

After a game patch `python tools/guide.py patch` runs every step (`reference/PATCH.md`). Names and labels here are those of Alpha 5.0, build `5.0.205.51942`.

## Index: what to open, and when

Section numbers are the ones this file had while it held everything, so "§10.3" in a comment, a test or another doc is found here.

| File | Holds | Open when |
| --- | --- | --- |
| `reference/BINDINGS.md` | Every rebind in one table: input, control, actionmap, action, menu label, mode | "What is on js2 8?"; before any binding change |
| `reference/BINDINGS-FLIGHT.md`, `reference/BINDINGS-COMBAT.md`, `reference/BINDINGS-CONTROLLER-CLEARS.md`, `reference/BINDINGS-MINING-SALVAGE.md` | §4: what each binding does, why, and what was seen of it in a ship. §5, in the last: what shares a button across operator modes | You need the reason or the evidence for a binding; before a button gets a second job |
| `reference/PROFILE-FORMAT.md` | §2: the XML, input names (§2.2), activation modes (§2.3), ghosts, overlays and the menu load (§2.5) | Before a `<rebind>` of a kind the file does not have yet; the game kept something you did not expect |
| `reference/VALIDATION.md` | §10: the two checks and every word they print (§10.3) | A check prints something you cannot read |
| `reference/LOADS.md` | The dated entries that closed §10.3 (its rules: `reference/VALIDATION.md`): what the checks said after each change and load | What does the game hold now (its last entry); after a load, to add one |
| `reference/OPEN.md` | §6: what is open or waiting on the user | Before proposing a trial; when something is confirmed |
| `reference/ISSUES.md` | The dated log of every finding and change, numbered | Why something is as it is; what was tried and dropped |
| `reference/HARDWARE.md` | §1: devices, GUIDs, the keyboard that can take slot 1. §1.1: every MOZA Cockpit setting the profile needs | A dead or swapped stick; after a MOZA update |
| `reference/CONTROLS.md` | §3: every button number and axis of the three devices | Which physical control a number is |
| `reference/CARDS-AND-RIG.md` | §8: the cards, the generator's tables, `STATUS` and `MAPS`, the dashboard's rig data (§8.5) | After a binding or status change; `test_rig.py` fails |
| `reference/PATCH.md` | §7: the catalog and the tables after a patch. §9: links | A new game build |
| `reference/FLEET.md` | §11: the ships, and which controls matter on each (§11.1) | A question about a ship; the fleet changed |
| `reference/PROJECT.md` | The long entry for each part of the repo, and the whole folder tree | The history of a part |
| `reference/PERFORMANCE.md` | The frame-rate tools | Frame-rate work |

## The other parts

Each has its own `AGENTS.md`, which opens with where that part stands.

- `dashboard/`: the side-screen dashboard, a local service that follows `Game.log` and the game's telemetry, and a page for the side monitor. Decisions: `dashboard/DECISIONS.md`.
- `guide/`: SC Guide, the game's knowledge base with the user's own record (`guide/data/`, git-ignored); `python tools/guide.py build` after a session.
- `ffb/`: the force-feedback service for the AB6 through MOZA's SDK. The force ceiling and the base's own Spring are the user's settings: `ffb/AGENTS.md` before touching either.
- `scsdk/`: Cloud Imperium Games' SDK, pinned: the only way the dashboard and `ffb/` read telemetry.
- `cockpit/`: the AB6's MOZA Cockpit preset, tracked byte for byte (`tools/cockpit_preset.py`).
- `deck/`: two pages of our own for the Stream Deck beside CIG's StarDeck; nothing of it is in `MOZA.xml`.
- `docs/`: dashboard sections as stand-alone pages, written by `tools/pages.py build`, never by hand.
- `videos/`: the how-to videos, each remade from its storyboard by `videos/make.py`.
- `prompts/`: the crew's role prompts and the sources of what `tools/scbot.py install` puts under `.claude/`.
- `tools/`: every script and its tests, with `tools/AGENTS.md`. `Install.cmd` is the installer for strangers (`tools/install.py`).
- `cards/`, `diagrams/`, `reference/`: the printable button cards, MOZA's numbered art they are cut from, and the reference files above.

## The docs convention

- Every folder has a `README.md` for people and an `AGENTS.md` for whoever works in it. **A `README.md` links only to `README.md` files.** An `AGENTS.md` may link anywhere. `SCBOT.md`, the role prompts in `prompts/` and the files of `reference/` but its `README.md` are agent docs; `prompts/SCBOT-README.md` is a human doc.
- **An `AGENTS.md` loads by itself** (the root's in every session, a folder's when a file there is read), so it stays short: what the folder is, the rules that go wrong unannounced, and an index. Current truth only, no history. It names files by plain path, never `@path`, which loads the file at once.
- **Detail goes beside it:** from this file into `reference/<TOPIC>.md`, from a folder's into `<folder>/notes/<topic>.md`. One topic a file, none named `AGENTS.md` or `CLAUDE.md`, none with an `.xml` name. A `notes` folder needs no `README.md` and no `AGENTS.md`.
