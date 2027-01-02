# `gamedata.py`, `validate_actionmaps.py` and where the game is

The game-data reader (`check`, `catalog`, `actions`), the post-load validator, and the one rule by which every tool finds the game's folder.

Moved word for word out of the always-loaded notes of `tools/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `tools/`; only the targets of relative links were rewritten for this folder.

Sections:
- `gamedata.py`: the ground-truth reader
- `validate_actionmaps.py`: the post-load proof
- Where the game is: one rule for every tool

## `gamedata.py`: the ground-truth reader

- **`gamedata.py` is the ground-truth reader.** It pulls `Data\Libs\Config\defaultProfile.xml`
  and the English `global.ini` straight out of `Data.p4k` (read-only, ~1 s) — the game's own list
  of every action, its **actionmap**, and its default bindings for the build that is installed.
  - `python tools/gamedata.py check` — run this **first** after any edit to
    [`../MOZA.xml`](../../MOZA.xml) and after every game patch. `UNKNOWN` = the action name no longer
    exists; `WRONG-MAP` = the game will silently drop it; `MULTI-BIND` = the action has more
    than one `<rebind>` of one device type, and the game keeps only the last (added 2026-11-26 after
    a second rebind silently replaced the throttle's reverse axis and Autoland; per device type since
    plan T790 stage B1, 2026-12-14: an action has one slot per device type, `device_of()`, so a
    joystick rebind beside a gamepad one is none, and the line names the device, "2 joystick
    rebinds"); `PAD-INPUT` = a gamepad rebind with a `+`-separated part no stock gamepad binding of
    the build uses (a typing mistake the game would drop; printed after the `UNKNOWN` lines, exit 1);
    `BAD-PREFIX` = a `<rebind>` whose input has no known device prefix, `device_of()` None: none of
    `js<N>_`, `gp<N>_`, `kb<N>_`, `mo<N>_` in lower case (`GP1_y`, `gp_y`, `jsl_x`, `JS1_button5`), an
    empty input or no `input` attribute; one line per such rebind, naming the actionmap, the action and
    the input as written (`no input attribute` for a missing one), printed right after the `UNKNOWN`
    lines, exit 1 (since T806, 2026-12-14, review T802 C1: such a typing mistake fills no slot these
    tools read, and passed `check` silently; a clear, `js1_ ` or `gp1_ `, has a known prefix; the
    counts line is unchanged); `STRAY-PROFILE` = another
    control-profile `.xml` somewhere under the mappings folder, which the game lists in its
    profile menu as a second "MOZA (1)" (added 2026-11-28 after a session's before-copy did
    exactly that; printed only when one is found, dot-folders skipped); `GHOST` = a stock joystick binding
    (they land on `js1`) the profile neither rebinds nor clears. A ghost on an input the profile
    also uses double-fires wherever both maps are active — judge each one by whether the two
    contexts can be live together; many (spectator, menus, turret aim) are harmless or wanted.
    When the profile has a gamepad rebind (`gp<N>_`), a section follows the two `GHOST` lists
    (`pad_lines()`): one line per gamepad rebind in the profile's order, with the mode in force and
    the action's stock gamepad binding it replaces, and a `shares on foot:` line when an action of
    `ON_FOOT_MAPS` has the same input in force on the gamepad (the profile's gamepad rebind of it,
    else its stock inputs; information only). A profile with no gamepad rebind, no action with two
    rebinds and every input of a known prefix prints exactly what it printed before B1: today's
    `MOZA.xml` with its gamepad lines taken out does (test 13 compares the old `cmd_check` on that
    copy). Any other profile with no gamepad rebind can print otherwise in three ways (review T802,
    finding 3): a `MULTI-BIND` line names its device ("2 joystick rebinds", before B1 "2 rebinds");
    rebinds of two device types on one action (a joystick one beside a keyboard one) are no
    `MULTI-BIND`, where before B1 they were one and the exit was 1; and a rebind with no known prefix
    is a `BAD-PREFIX` line (exit 1), where before B1 it showed only as part of a `MULTI-BIND` when its
    action had another rebind, and from B1 to T806 not at all. `slot_state()`'s `multi-bind` and `other-device` follow the same
    rule (a gamepad rebind is no problem in the actions list; a keyboard or mouse one is), and
    `pad_slot()` says what the gamepad slot holds. Tests: `GamepadSlot`, `BadPrefix` (on the tests'
    built archive, no game needed) and `GamepadWithTheGame` in
    `dashboard/tests/test_actions.py`. Note: with `--mapping` outside the repo, `check` counts the
    repo's own `MOZA.xml` as a `STRAY-PROFILE` and exits 1.
  - `python tools/gamedata.py catalog` — rewrites the catalog in
    [`../reference/`](../../reference/AGENTS.md) and removes the previous snapshot. After it runs,
    update the version stamp in [`../AGENTS.md`](../../AGENTS.md).
  - Needs `zstandard` on Python < 3.14 (installed with `--user` into the system Python 3.12 on
    2026-11-23). The user has cleared installing packages like this as needed.
  - Finds `Data.p4k` by the one rule of the tools here (*Where the game is*, before `guide.py`'s entry).
  - **The activation mode is read in any letter case** (`activation()`): the game's file writes
    `activationMode`, `ActivationMode` (21 actions) and `activationmode` (1). Until 2026-11-28 it
    read the first spelling only, so those 22 had a blank *Activation* cell in the catalog and
    `"activation": null` in `rig.json`. `has_trigger()` and `is_analog()` beside it say only what
    the file says: a mode or trigger flag, and an `optionGroup` or an axis default (an action can
    have both, or neither). None of them says a button "cannot" fire an action.
  - `python tools/gamedata.py actions` (since 2026-11-28) writes the dashboard's list of every
    action, bound or not: `dashboard/data/rig/actions.json`, git-ignored, schema in
    [`../dashboard/RIG.md`](../../dashboard/RIG.md), working notes in
    [`../dashboard/AGENTS.md`](../../dashboard/AGENTS.md), "The actions list's start-up step".
    `build_actions()` is its pure core (tested on an invented game part,
    `dashboard/tests/samples/actions_game.json`); `--check` writes nothing and exits 10 when the file
    would change; exit codes start at 10 (Python's own are 1 and 2), so that the dashboard's
    service can tell failures apart without reading text (its start-up step, stage B, is
    `dashboard/scdash/actions.py`, 2026-11-28). Rules that must hold:
    - **One state function** (`slot_state()`) decides bound / cleared / stock / unbound for both
      `check`'s GHOST lines and the list. `check`'s output must not move: test 13 keeps the old
      `cmd_check` beside the new one and compares their lines on the real profile.
    - **The loader is bounded** (`check` and `catalog` use it too): the archive opened with read,
      write and delete sharing (`open_shared()`, copied from `dashboard/scdash/winutil.py`), the
      directory walked in `CD_CHUNK` pieces joined by `CD_OVERLAP` (`find_entries()`), no directory over
      `CD_MAX` (2 GiB), no entry over `ENTRY_MAX`, each entry unpacked to exactly the size its directory
      record gives (a zstd frame cut short unpacks without an error), the directory checked to lie inside
      the file. `read_central_directory`,
      `read_entry`, `zstd_decompress`, `cryxml_to_tree`, `build_info` and the constants keep their
      signatures and behavior for `../dashboard/reference/build_reference.py`; the new limits are
      optional arguments only this loader passes. The loader's errors are `GameDataError`, a
      `SystemExit`, so uncaught they end a program exactly as the old `sys.exit("text")` did.
    - **The actions command** checks the size and time of `Data.p4k` and `build_manifest.id`
      before and after its read and throws the result away when either moved (exit 15), and ends
      itself at `--time-limit` (exit 17): the service ends no process.
    - In a git worktree `LIVE` is not the game's folder (the worktree is not inside it): pass
      `--p4k`. The tests read `SCDASH_LIVE` for the same reason.
  - It reads only plain-zstd entries. If CIG ever encrypts those two files it exits with a clear
    message; a community extractor such as unp4k is the fallback (see [`../AGENTS.md` §10](../../AGENTS.md)).

## `validate_actionmaps.py`: the post-load proof

- **`validate_actionmaps.py` is the post-load proof.** It diffs [`../MOZA.xml`](../../MOZA.xml)
  against the game's normalized export (`…\Profiles\default\actionmaps.xml`). The game **drops**
  wrong-map actions, so a `MISMATCH` — or an unexplained `NOT-IN-EXPORT` on a non-default action —
  means the running game did not keep a binding. Since 2026-11-26 it also compares the **inputs**:
  `INPUT-DIFF` = the game holds a different input for that action (a lost or replaced binding, or
  the profile not loaded since an edit), and `LEFTOVER` = a joystick binding the game holds that
  `MOZA.xml` does not declare (loading is an overlay, so a binding removed from the file lingers
  in the game). Since plan T790 stage B1 (2026-12-14) it reads the gamepad slot (`gp<N>_`) beside
  the joystick's: each action's two slots compared device by device (their order inside an
  `<action>` does not count), one result per action, the `INPUT-DIFF` line joystick first, a gamepad
  rebind on an action the profile does not declare a `LEFTOVER`, the devices named on a
  `NOT-IN-EXPORT` line when a gamepad is one, and an information line counting the export's rebinds
  whose prefix is none of `js`, `gp`, `kb`, `mo` (the guard for the game writing a gamepad rebind back
  in another form). Keyboard and mouse rebinds stay out of it. A clear the game holds counts as the clear whatever `activationMode` it keeps on
  it (since 2026-12-08, when a load kept the old mode on a clear: root `AGENTS.md` §2.5), and such
  clears are listed apart, as information. Since T851 (2026-12-15) a slot the profile only clears
  and the export holds empty, the action listed for another slot, counts as the clear too, for the
  joystick slot as for the gamepad's (`slot_result`, fact 5 of the docstring: the gamepad clear of
  `tractor_beam_reset_rotation` left the action listed with its joystick input alone), listed apart
  under *Clears held as an empty slot*; a binding held as an empty slot stays `INPUT-DIFF`, and an
  emptied slot hides no difference on the other slot. Non-zero exit on `MISMATCH`, `INPUT-DIFF` or `LEFTOVER`. Before that date it
  compared actionmaps only and reported a clean result while two bindings were lost. Reads local
  files only. It can only be as fresh as the last time the profile was loaded in-game: the game
  writes the export when it quits, so load, quit, then run. Tests: `python tools/test_validate_actionmaps.py`
  (32 tests, about 2 s; the keyboard slot's 4 in `KeyboardSlot` since 2026-12-19; 14 since T493, the gamepad slot's 7 in `GamepadSlot` since T790 B1 and its fix round T806, a gamepad clear held with a mode among them, and the emptied slot's 7 in `ClearHeldAsAnEmptySlot` since T851, four of which fail on the script of `bd07f02` and 6 of 6 hand mutations of the rule caught: invented profiles and exports in a temporary folder, never
  `MOZA.xml` or the game's files; a clear held with a leftover mode or multiTap, a clear not taken, a
  binding's mode differing both ways, and the counts line as the dashboard's `parse_validator` reads
  it; `VALIDATE_TOOL` names another copy of the script, so the tests of the 2026-12-08 rule can be
  seen failing on the one of `72beb83`).

## Where the game is: one rule for every tool

- **Where the game is: one rule for every tool here**, `gamedata.live_folder()` (T1158, Dec 25, 2026): the tool's own
  flag (`--p4k`, `--saved`, the validator's `--profile`), else the `SCDASH_LIVE` variable (the game's LIVE
  folder, the one the dashboard and `ffb/` read too), else the repo's own place, told by the names of the
  folders above it (`user/client/0/controls`), so a clone or a worktree elsewhere finds nothing instead of a
  `Data.p4k` five folders up. It stands in `gamedata.py`, not in a module of its own, because that file has to
  run alone (`dashboard/tests/test_actions.py` copies it so). `guide.py` (with `kb build`) and
  `validate_actionmaps.py` take it from there; `guide_catalog.py` and the dashboard's `build_reference.py`
  through `gamedata.LIVE`; `guide_window.py` through the dashboard's `config.live_folder()` (the variable,
  then the place). `config.json`'s `live` is the dashboard's and `ffb/`'s alone. `not_found()` is the one
  sentence for a file that is not there, with both ways out. A new tool takes its path from it
  (`test_no_other_tool_works_the_folder_out`).
  - One place keeps a sentence of its own, on purpose: `gamedata.py`'s actions section (`builder_code_hash`: `main`
    adds the sentence after it, only when no `--p4k` was given, so the dashboard's own run reads as before).
  - Tests: `python tools/test_gamefolder.py` (16, invented installs in a temporary folder; about 3 s).
