# `tools/` — working notes for Claude

The regeneration and validation scripts. The human-facing usage, requirements, and gotchas are in
[`README.md`](README.md); this file is the working guidance for editing or running them.

## What you need to know

- **All tooling is Python 3, cross-platform.** The user wants the repo workable from a Mac too, so
  the PowerShell scripts were ported to Python on 2026-11-23 and deleted. Keep it that way: no
  new `.ps1`, no Windows-only APIs, `pathlib` for paths, argument lists (not shell strings) for
  subprocesses. Dependencies go in [`requirements.txt`](requirements.txt).
- **Run everything from the project root**, not from inside `tools/`. The scripts locate the repo
  from their own path, but the docs and commands assume the root.
- **`gamedata.py` is the ground-truth reader.** It pulls `Data\Libs\Config\defaultProfile.xml`
  and the English `global.ini` straight out of `Data.p4k` (read-only, ~1 s) — the game's own list
  of every action, its **actionmap**, and its default bindings for the build that is installed.
  - `python tools/gamedata.py check` — run this **first** after any edit to
    [`../MOZA.xml`](../MOZA.xml) and after every game patch. `UNKNOWN` = the action name no longer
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
    [`../reference/`](../reference/CLAUDE.md) and removes the previous snapshot. After it runs,
    update the version stamp in [`../CLAUDE.md`](../CLAUDE.md).
  - Needs `zstandard` on Python < 3.14 (installed with `--user` into the system Python 3.12 on
    2026-11-23). The user has cleared installing packages like this as needed.
  - Finds `Data.p4k` by walking up from the repo (`LIVE` = four folders above the root). In a
    clone outside the game install that path doesn't exist, so `--p4k` is required there.
  - **The activation mode is read in any letter case** (`activation()`): the game's file writes
    `activationMode`, `ActivationMode` (21 actions) and `activationmode` (1). Until 2026-11-28 it
    read the first spelling only, so those 22 had a blank *Activation* cell in the catalog and
    `"activation": null` in `rig.json`. `has_trigger()` and `is_analog()` beside it say only what
    the file says: a mode or trigger flag, and an `optionGroup` or an axis default (an action can
    have both, or neither). None of them says a button "cannot" fire an action.
  - `python tools/gamedata.py actions` (since 2026-11-28) writes the dashboard's list of every
    action, bound or not: `dashboard/data/rig/actions.json`, git-ignored, schema in
    [`../dashboard/RIG.md`](../dashboard/RIG.md), working notes in
    [`../dashboard/CLAUDE.md`](../dashboard/CLAUDE.md), "The actions list's start-up step".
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
    message; a community extractor such as unp4k is the fallback (see [`../CLAUDE.md` §10](../CLAUDE.md)).
- **`validate_actionmaps.py` is the post-load proof.** It diffs [`../MOZA.xml`](../MOZA.xml)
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
  it (since 2026-12-08, when a load kept the old mode on a clear: root `CLAUDE.md` §2.5), and such
  clears are listed apart, as information. Since T851 (2026-12-15) a slot the profile only clears
  and the export holds empty, the action listed for another slot, counts as the clear too, for the
  joystick slot as for the gamepad's (`slot_result`, fact 5 of the docstring: the gamepad clear of
  `tractor_beam_reset_rotation` left the action listed with its joystick input alone), listed apart
  under *Clears held as an empty slot*; a binding held as an empty slot stays `INPUT-DIFF`, and an
  emptied slot hides no difference on the other slot. Non-zero exit on `MISMATCH`, `INPUT-DIFF` or `LEFTOVER`. Before that date it
  compared actionmaps only and reported a clean result while two bindings were lost. Reads local
  files only. It can only be as fresh as the last time the profile was loaded in-game: the game
  writes the export when it quits, so load, quit, then run. Tests: `python tools/test_validate_actionmaps.py`
  (28 tests, about 1.6 s; 14 since T493, the gamepad slot's 7 in `GamepadSlot` since T790 B1 and its fix round T806, a gamepad clear held with a mode among them, and the emptied slot's 7 in `ClearHeldAsAnEmptySlot` since T851, four of which fail on the script of `bd07f02` and 6 of 6 hand mutations of the rule caught: invented profiles and exports in a temporary folder, never
  `MOZA.xml` or the game's files; a clear held with a leftover mode or multiTap, a clear not taken, a
  binding's mode differing both ways, and the counts line as the dashboard's `parse_validator` reads
  it; `VALIDATE_TOOL` names another copy of the script, so the tests of the 2026-12-08 rule can be
  seen failing on the one of `72beb83`).
- **`cockpit_preset.py` keeps the AB6's "Star Citizen" preset of MOZA Cockpit in the repo** (T704,
  2026-12-13; the design is T702's, `.claude/scbot/notes/T702/RECOMMENDED.md` §7, requirements CP-R1
  to CP-R8 in its `briefs/preset.md`). The tracked file is `../cockpit/MOZA_AB6_Star_Citizen.preset`;
  what it is, the three places that must agree, the routines and the traps are in
  [`../cockpit/CLAUDE.md`](../cockpit/CLAUDE.md). Standard library only.
  - **`check [--base]` writes nothing anywhere** (`--base` imports `ffb/scffb/moza.py` with
    `sys.dont_write_bytecode` and uses only `MozaBase.open`, `sdk.parameters`, `sdk.read` and
    `close`, on a `MozaBase(reader=True)` since HOLD-A (2026-12-13), which takes no hold, so it reads
    beside a running service and sends nothing; every value is collected before anything is printed, because MOZA's SDK session points
    standard output at the null device). Statuses and exit codes are in the script's docstring:
    `PRESET-DIFF`, `DEVICE-FILE-DIFF`, `BASE-DIFF`, `NO-REPO-FILE`, `NO-PRESET`, `NOT-LOADED`,
    `IDLE-AT-START` exit 1; `NOT-ON-BASE` is one counted line, and `NOTE` lines change nothing.
    Values compare as numbers (`[75]`, `75`, `75.0`; false and true as 0 and 1), lists element by
    element, `date` never. One exception, against the base only (the lead's ruling, T704): a
    `Main_VariablePointCurve_*` list is [N, x1, y1, ... xN, yN] and then padding **[inferred]**, so
    the same N and points with other padding is a `NOTE`, and a changed point or N a `BASE-DIFF`.
  - **No hardware id, account name or profile path in any output:** device files are "device file
    1", bases in `lastLoadPresets.json` "base 1", Cockpit's folder `Documents\MOZA Cockpit 2.0`,
    error texts lose any hex run of 12 or more characters (`masked`), and an `OSError` prints its
    text without its file name.
  - **`pull` and `install` go through one fence** (`fence`), because `pull` copies the raw bytes:
    strict JSON (`parse`: no NaN or Infinity, no key given twice in any object, nesting too deep a
    refusal and not a `RecursionError`), an object holding exactly the twelve keys of `TOP_KEYS`,
    each top-level text of the shape the 2026-12-13 preset has (`TOP_TEXT`: `date` digits,
    `vehicles` empty, `uuid` a braced uuid, ...), `devices` short device names with `AB6`, `games`
    empty names only, every setting name of `SETTING_KEY`'s pattern (`Main_...` in `device_params`,
    lower case in `telemetry_params`, `-` allowed as the real `..._y-2` keys have it) with no hex run
    of 12 or more, and only numbers, booleans and lists of them as values. A refusal never prints a
    refused value, nor a key that could be an id or a path (`safe_name`). The 343 real settings pass
    (a test). Both write through a temporary file in the target's folder and a rename, and read the
    file back. `library_entry` takes a preset by its uuid before its name, and refuses an index
    `file_path` that is not a plain `.preset` name (without that check `install` wrote over
    `lastLoadPresets.json`: review T705).
  - **`install` (run once on the real folder, 2026-12-13 3:33 PM, passed):** never run it against the real Cockpit folder without the
    user's OK at the time. It refuses without `--yes`, while `moza cockpit.exe` or
    `cockpit-native.exe` runs (`tasklist`; a list it cannot read refuses too), without an index
    entry for the repo file's uuid, and when the library's file is missing; it backs that file up
    under `%LOCALAPPDATA%\scbot-cockpit\backup\<yyyymmdd-hhmmss>\` first. The process list and the
    backup root are arguments of `cmd_install`, for the tests.
  - Tests: `python tools/test_cockpit_preset.py` (about a second), on the invented
    `cockpit_preset_fixture/` (its `.gitattributes` keeps the bytes as written); no real id in it,
    keep it that way. Two tests read the tracked files: the watched-settings table of
    `../cockpit/CLAUDE.md` against the tracked preset (14 rows; skipped without the preset), and
    the preset's LF rule (skipped where git gives no answer, as in an export), and the tracked
    preset passes the fence. `COCKPIT_TOOL` names another copy of the script, for a mutation run: 51
    tests on 2026-12-13 after review T705's fix round, and 37 of 38 hand mutations of the rules
    caught (21 of 22 before the round, and one or more per fix); the one left (the curve
    rule not comparing N) is equivalent, since curves with another N have point lists of another
    length (the script is `.claude/scbot/notes/T704/mutate.py`, git-ignored).
- **`regen_cards.py` rebuilds [`../cards/`](../cards/CLAUDE.md)** from the art in
  [`../diagrams/`](../diagrams/CLAUDE.md) plus binding tables embedded in the script. Key rules:
  - The cards are **not auto-derived from [`../MOZA.xml`](../MOZA.xml)**. When a binding changes,
    edit the matching row in this script *and* the XML, then re-run. See [`../CLAUDE.md` §8.3](../CLAUDE.md).
    The script does read the XML for the dashboard files, its joystick rebinds and clears only
    (`read_profile()`, since plan T790 stage B1: a gamepad rebind is no rig input and does not name
    the action; `test_rig.ReadProfileJoystickOnly`). It makes every file (rig and cards) in
    memory, checks them, and writes **nothing** when the tables and the XML disagree: a bound input
    with no row, a row whose input is bound nowhere, a row whose `Actions` / `VariantActions` are
    not the actions bound on its input, a variant with no action in its mode, two jobs live in one
    mode on one press, one of the words trial, unverified or flown (whole words, any case) in a
    row's `Screen`, `Where`, `ScreenVariants`, its jobs' `Screen`, its `Primary`, its `Hint` or a
    variant's `Text`, or in a column header (`Header`) (the card's wording since T221, 2026-12-03:
    "tractor dist + (trial)" was printed and shown on the dashboard; `Hint` and headers since its
    review T231). Other phrasing ("not yet tried") is not caught. Files are written through a temporary file, retried while a reader (the
    dashboard's service) holds the old one; a file that already holds the same thing is left alone
    (a PNG judged by `png_facts`: pixels, palette, chunk list), and `rig.json` goes last. A write
    that still fails can leave a mixed set, which `test_rig.py` catches and a rerun repairs. A
    killed run's leftovers are swept at the next start.
  - Needs Pillow and a Chromium-family browser (Chrome, Edge or Chromium; `CARD_BROWSER`
    overrides the search). Look at both PNGs after a run for clipped text.
  - **The same run also writes the dashboard's rig reference** into `../dashboard/web/rig/`
    (since 2026-11-27, schema 2 since 2026-11-28): `rig.json` and eight view images
    (`grip_front`, `grip_side`, `base`, `keypad`, `dials`, `levers`, `right_module`,
    `left_module`) in the page's colors, MOZA's sample readings painted out. Inputs besides the
    tables: `MOZA.xml` (actions and actionmaps per input), the catalog in `../reference/` (labels,
    stock activation modes, stock joystick bindings), the art. The literals after the tables say
    the rest: `CARD_ART` (the cards' six crops, unchanged), `VIEWS` (the screen's eight),
    `MODES` / `LIVE_MODES` / `MAPS` (which operator modes each actionmap is live in, and which
    modes each of the page's filters covers, with the whole sentences that say so and where they
    sit), `STATUS` (the one hand-kept place for flown / unverified / trial, each quoting root
    `CLAUDE.md` or its issue log `reference/ISSUES.md`), `READINGS`, `DISCS` and `DISC_FINDER` (the number discs, found by code and named
    from rough positions), `FINGERPRINTS` (the names as read by eye), `RIG_ART`.
    `python tools/regen_cards.py --dashboard-only` writes just those files, without the browser.
    `--sheets <folder>` writes contact sheets to read the disc names by eye, `--fingerprints` prints
    the table to pin them (root `CLAUDE.md` §8.3 and §8.5 say when). `STATUS_WORDS` and
    `MODE_WORDS` are advisory: the run prints a warning when a quote uses no word of its status or
    mode, and nothing fails. The schema is in [`../dashboard/RIG.md`](../dashboard/RIG.md).
  - `dashboard/tests/test_rig.py` reads the tables with `ast` and **fails when any of those inputs
    (or the rig code) changed and the rig files were not regenerated**; it also checks the card
    tables against `MOZA.xml` (inputs and actions), the printed `cards/*.svg` against the tables,
    every quoted sentence against root `CLAUDE.md` and `reference/ISSUES.md` (once in the two, in
    the place named, as whole sentences),
    the strips' statuses in `dashboard/reference/controls.hand.json` against `STATUS`, the PNGs
    themselves (decoded, hashed, discs found again, names against `FINGERPRINTS`) and the pinned row
    ids; with Pillow it compares the files with a fresh in-memory build (`rig.json` byte for byte,
    each PNG by `png_facts`). The rig code's hash is over the parsed code, so a comment or a blank
    line in it needs no regeneration. Run it with
    `python -m unittest discover -s dashboard/tests -p "test_rig.py"`. So after any card edit, run the
    full generator and commit `dashboard/web/rig/` with the cards.
  - **A change to what `controls.json` reads of the card tables moves the `inputs` hash of the
    dashboard's reference tables** (`dashboard/reference/*.json`): each row's `Label`, `Primary`,
    `Hint` and `Unbound`, its variants' tag and text, and its jobs' press and screen wording (since
    T221, 2026-12-03: a press row of `controls.hand.json` takes its job's own words) (`CARD_FIELDS`,
    `VARIANT_FIELDS`, `JOB_FIELDS` in `build_reference.py`, which `read_card_tables` cuts the rows to
    and `card_bytes` hashes, as Python parses them). A comment, any other code and any other field
    (a row's own `Screen`, `Where`, `Actions`, a variant's color) move nothing (since 2026-11-28;
    before, the whole file was hashed). After a change to one of those fields rerun
    `python dashboard/reference/build_reference.py` (35 s on 2026-11-28 with the game closed, 58 s
    with it running; it reads `Data.p4k`) and commit the tables. `--check` says whether they are current, and
    `dashboard/tests/test_reference.py` fails while a committed table's `inputs` is stale. An edit
    of `build_reference.py` itself moves every table's `generator` hash, which no test checks:
    rerun it then too.
  - `read_catalog()` reads a catalog row by the Markdown table's escape (`\|` is a pipe inside a
    cell, as `gamedata.py catalog` writes it) and stops the run on a row that starts like an
    action's but has not its seven cells. Until 2026-11-28 it split on every pipe and dropped such
    a row without a word. `test_rig.py` reads the catalog with a reader of its own by the same
    rule; its `CatalogRows` tests both.
  - The rounding helpers (`rnd`, `r1`) round half-to-even on purpose, to reproduce the original
    geometry exactly. Read [`../CLAUDE.md` §8.4](../CLAUDE.md) before changing the render code.
- **`headless.py` is the one place a headless Edge or Chrome is started** (T350, part 2 of T347).
  Why: on 2026-12-05 the dashboard's test browsers, each on a fresh profile folder, tried
  blank-password Windows sign-ins and locked the user's account 13 times. `headless.start` (a browser
  that stays up, for DevTools) and `headless.run` (one that runs to its exit: `--screenshot`,
  `--dump-dom`) seed the profile's `Local State` with an answer dated 2100 before every launch, read
  it back (`NotSeeded`, nothing started, when it does not hold; every read of a `Local State` is strict,
  `_local_state`: NaN, Infinity or a number that reads as infinity is not JSON, so the seed refuses it
  and `seed_ok` answers no, T649) and build the command line themselves
  (`headless.command`: `--headless=new`, the profile, `--disable-gpu`, one merged `--disable-features`
  that always holds `msWindowTabManagerPublic`; a caller's arg that restates or undoes that part is a
  `ValueError`). Callers hand over only their own switches. On Windows a guard reads the account's
  bad-password count (`NetUserGetInfo`, never a sign-in): nothing starts unless it is 0, a move off 0
  writes the latch `TRIPPED.json` in `%LOCALAPPDATA%\scdash\testbrowser\` that stops every launch
  until a person removes it on the user's word, and a first start without a recent proof is a
  ten-second canary under a machine-wide lock. Every launch leaves Windows' `__COMPAT_LAYER` out of the browser's environment (under it Edge
  relaunches itself and the process started is not the browser: T473, T475), and a canary whose
  started process ends inside its hold is still watched to the hold's end, then refused with
  `CanaryEnded` (a `GuardUnavailable`; the count is 0, no latch, no proof). `python tools/headless.py status` prints the guard's
  state and starts and writes nothing; `prove` is run only by the stage that owns the proof (T350
  stage P). Its users: `regen_cards.render_png`, `gameplan.py shots`, and the dashboard's
  `test_page_browser.Edge`. Tests: `python tools/test_headless.py` (the helper, no real browser) and
  `python tools/test_headless_scan.py` (no tracked `.py` file but the helper and `test_*.py` holds
  `--headless`, nor `--user-data-dir` outside those and `dashboard/scdash/window.py`; and
  `render_png` goes through `headless.run`). A test that drives the helper with a stand-in patches
  `headless.ACCOUNT_READER` (count 0), points `SCDASH_TESTBROWSER_STATE` at a temp folder and sets
  `headless.CANARY_S` to 0, so the real account and state folder are never touched.
- **`scbot.py` is the SCBOT crew guard** ([`../prompts/CLAUDE.md`](../prompts/CLAUDE.md)):
  the script Claude Code's hooks run (`hook`), the work queue (`queue`), and `install` /
  `uninstall` / `check` / `status` / `meter` / `crew` / `close`. Standard library only.
  The hooks call an installed copy under `.claude/scbot/bin/`, so after any edit run
  `python tools/test_scbot.py` and then `python tools/scbot.py install --scope project`
  (a Claude Code settings change: the user's OK first). It must keep two properties: it
  fails open, and it only ever refuses a new tool call, never ends an agent.
  `test_scbot.py` runs entirely in temporary folders.
  **The lead compacts instead of closing** (plan T529, `.claude/scbot/notes/T529/PLAN.md`, the
  user's choice of 2026-12-09; built as T535, R1 to R20 in the plan):
  - **Two modes, from the hook's own environment** (`compact_mode`): with `DISABLE_AUTO_COMPACT`
    or `DISABLE_COMPACT` set to a true value (anything but empty, `0`, `false`, `no`, `off`) a
    lead is in closing mode and keeps the closing rule of 2026-12-06 unchanged
    (`closing_pre_tool`: 60, 80, 90); otherwise it compacts (`compact_pre_tool`): nothing is
    pending, the state notice at 60 and 65 once per compaction cycle, the hold from 70, reading
    closed at 80 with the user told to type `/compact`, around Claude Code's compaction near 75
    (the user's point since 2026-12-09, a window of 783,000; until then near 90, with the lines
    at 75, 80, 85 and 95). Each hook keeps the mode in the record
    (`note_mode`), and `status`, `crew` and `meter` print it from there ("this session compacts",
    "this session cannot compact (DISABLE_AUTO_COMPACT set)"), never from the shell's environment.
    The start notice carries the same two phrases, the words `SCBOT.md` tells a session to look
    for (`status` used "mode compacts" until review T535 finding 3).
    The tests clear both variables in `Sandbox` and a closing-mode test calls `closing()`.
  - **Files** under `.claude/scbot/lead/<label>/`: `STATE.md` (the lead's; the guard reads its
    time, and its second line for R12), `SNAPSHOT.md` (the guard's, rewritten at each `PreCompact`
    of the lead: the crew running or stopped since the state file was written, the queue's
    claimed and handed-over lines) and `history/STATE-<yyyymmdd-hhmmss>.md` (copies, at a
    compaction, at `close` and when a start finds another session's file; a copy is skipped when
    the newest one holds the same bytes).
  - **The meter across a compaction** (`read_usage`, `boundary_of`): a main-chain
    `compact_boundary` met before any reply ends the search, so a figure from before it is never
    used; its `postTokens` is the reading, and without one there is none (and no fault) until the
    next reply. A sub-agent's boundary counts only in its own transcript. A reply after the
    boundary that holds no usage the guard can read (`unread_reply`: not synthetic, no positive
    usage) is a fault, `unreadable`, with or without `postTokens`, and the fault carries the
    boundary so the compaction is still recorded (review T535 finding 1; before, the reading
    stuck at `postTokens`). Seen 2026-12-09: none of 24,181 replies in the 80 newest transcripts,
    828 of them after a boundary, was without usage.
  - **Three hooks and the meter record one compaction** (`note_compaction`): `PreCompact` (left as
    `record["precompact"]`), `PostCompact`, `SessionStart` with source `compact`, and the meter
    meeting a boundary not recorded yet. Entries are keyed by the boundary's uuid, read from the
    transcript at each signal; a hook that reads none joins the newest entry the meter has not
    seen within `MERGE_S`. A record with no `compactions` key (a session live before this) takes
    the boundary already in its transcript as known. A new entry sets `record["recover"]` and
    ends the hold's moment.
  - **`PreCompact`** never blocks a lead's own compaction, in either mode or trigger: it writes the
    snapshot, keeps the state file, and prints the summary's instructions as **plain text**
    (`{"_plain": ...}`, which `cmd_hook` writes as it is; on an allowed `PreCompact` a fault goes
    to the log only, since stdout is read as instructions). A lead's automatic one under
    `SCBOT_LEAD_COMPACT_MIN` is logged and said once at its next call as early. A sub-agent's
    automatic one (an `agent_id`, or a transcript under `subagents/`) under
    `SCBOT_CREW_COMPACT_BLOCK` is blocked (a window set too low) and said once per sub-agent.
  - **`SessionStart` with source `compact`** ends no crew record and returns the recovery text
    (`recovery_text`: what to read in order, the gate's list, at most 12 crew rows and 12 queue
    lines, under 5,900 characters whatever their sizes) and a one-line `systemMessage`. The
    dashboard's session is told its state file and the play notes; a stand-alone lead its role
    prompt first.
  - **The hold** (`hold_refusal`, compact mode, from `SCBOT_LEAD_HOLD`): while the state file is
    missing, empty, or older than the moment the session reached the line (`hold_t`), its newest
    crew event (the marker `state/<sid>/crew.t`, touched at each start, stop and hand-back) or the
    user's newest prompt (`prompt_t`), what `lead-reserve` does not leave open is refused, and a
    resume. A write of the state file is always open; a write call of it after the newest moment
    that leaves the file stale (a path that cannot be written) lifts the hold with a fault said.
    File times are compared with one second of slack (`CLOCK_SLACK`). Each moment is capped at
    now (`hold_moments`), and under the hold a moment later than now (the clock stepped back) is
    moved back to now in the record and the crew marker (`settle_moments`, logged), so a write
    of the state file after it holds; a cap at the reading alone moves with the clock and would
    hold again a second after the write (review T535 finding 2).
  - **The gate** (`gate_step`, both modes): while `recover` is set, `Agent`, `Task`, `Workflow`
    and a `SendMessage` to a finished member are refused until the lead has read, with the Read
    tool, `SCBOT.md` and a role prompt whole (no offset, no limit) and the state file (the
    snapshot when no state file newer than the session's start exists); the dashboard's session
    only the state file or the snapshot. A file that does not exist is never needed.
  - **A state file from an earlier session** (`earlier_state_notice`): said in the start notice
    with that session's state and the file's time, and the file kept in `history/` then; for a
    new session, at its first prompt instead, once its label is settled (T557, *Labels* below).
  - **The crew's handoff** (R13, R14): a member's task is the first `T<digits>` in its name, else
    its description. The `Agent` call's name and description are kept beside the reservation
    (`<token>.ask`) and bound at `SubagentStart` when exactly one of that type is waiting
    (`bind_ask`; a name in the `SubagentStart` input itself wins). The start text and the 25, 40
    and 45 notices name the handoff note and the `queue note` command (`handoff_hint`). At a crew
    role's final report (the hand-back, or the stop for one without it) the report is saved and
    sent back once per run when no `HANDOFF.md` newer than the first start is in the task's notes
    folder, the `agent-<id>` folder or among the files the member wrote (`handoff_back`; counted
    apart from the length check). `Sandbox` takes that check as met unless a test calls
    `handoff_check()`, since most tests stop members that wrote no note.
  - **`install` retires** what an earlier install set and the fragment dropped (`retire`: the
    value from before the first install put back, one line printed each, `--dry-run` too), so the
    old `DISABLE_AUTO_COMPACT` leaves both settings files. **`check`** fails on that variable or
    `DISABLE_COMPACT` set true in any of the three settings files, the project's
    `autoCompactEnabled` not true or `idleCompaction` not false, the local file switching either
    back, a compaction window under 750,000 (`WINDOW_MIN`; 900,000 until 2026-12-09) anywhere, `PostCompact` not hooked, and
    a `PreCompact` hook of ours still matching `auto`, `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` in any
    file's env, and `autoCompactEnabled` written as a string (review T535 finding 6); it notes a
    shell started before the switch, or with that variable set. `install` prints a `warning:`
    line for each `DISABLE_AUTO_COMPACT` or `DISABLE_COMPACT` still set true in the project or the
    user file once it is done (`compact_off_left`: there before the first install, no install
    record, set by hand, or outside `--scope`), and says the session must be restarted; it still
    exits 0 (review T535 finding 5).
  - Tests: the classes `Compact` (G1), `Recovery` (G2) and `Handoff` (R13, R14), and the R15 and
    R16 tests in `Install`; 211 tests in about 18 s (2026-12-09, after the fix round T535F). Each rule was taken out of a
    copy: G1 18 of 18, G3's install and check 11 of 11, G2 51 of 51, R13 and R14 16 of 16 caught
    (the scripts are in the builders' scratchpads; their lists in `.claude/scbot/notes/T535/`).
  **The queue's overlap rule** (`cmd_queue`, since T267, 2026-12-04, with review T269's fix
  round): a claim is refused while another session that counts as live holds an overlapping
  file. One exception is by assertion: `--take` on a holder that still counts as live
  declares it ended, and that session keeps its other claims, overlapping or not. Counting as
  live (`LIVE_STATES`): a live or pending-closing session, and one whose `session.json` is there
  but cannot be read or parsed, or gives no text id or a different one (F3: the queue fails
  safe there; `--force` is the way past, and it skips every other check of the claim too).
  A missing record does not count, and a holder id that is not a text reads as no record (F8:
  before, it raised).
  - An ordinary claim, of an open task, counts every other session's overlapping claim, live
    or not, and when that holder is not live it names the task to take over first.
  - A take-over (a task claimed by another session; `--take` is needed only while that session
    counts as live) passes over the claims of the session it takes from and of every session
    that does not count as live (ended, closed, stale, or with no record). It prints each
    overlapping claim it passed over, with the task, the label, the session id and the state,
    and names them in the taken task's log (F2: an ended or stale session comes back at its
    next call). Before, it counted them all, and three overlapping tasks of one session that
    ended without `close` each refused the other two (none could be taken over or marked done).
  - `done`, `drop` and `handover` of a claimed task are refused to anyone but its holder, by
    session id; after a take-over that is the taker. A blocked task has no holder check, nor
    have `block`, `unblock` and `note`, and `--session` takes any session id: the check catches
    mistakes, it is not a lock. A blocked task's files are not counted by the overlap check, and
    `unblock` gives the task back to its owner without one (both older than T267).
  - A session that ends without `close` keeps its claims on purpose (a call after `SessionEnd`
    opens it again), so `queue list` and the refusals name such a holder with its state, and
    its id in a refusal.
  - Its tests are the last eleven of the `Queue` class. Faults put into the rule: the
    builder's 23 all caught; of the review's 8 (`mutate2.py`), 7 caught and 1 equivalent
    (X7). The builder's script is in `.claude/scbot/notes/T267/`.

  Labels (since T556, 2026-12-09, the user's word: one SCBOT session, called just SCBOT) are
  plain `SCBOT`, and `DASH` for the dashboard's terminal session; only a second one live beside
  it gets a number, the lowest free from 2 (`SCBOT-2`, `DASH-2`), with the start notice's
  warning, and nothing is refused (`label_for`). A record labeled `SCBOT-1` from before keeps its
  label and still reads, closes and hands over by it, and a plain-labeled start with no state
  file of its own is pointed at the newest `lead/<series>-N/STATE.md` another session wrote
  (`numbered_state_notice`). Tests: the `PlainLabels` class (6; 217 tests in all, 18 s, on
  2026-12-09); 7 of 7 faults put into the rules were caught (the script is in the T556 notes).
  From 2026-11-30 to then they were `SCBOT-N` and `DASH-N`, numbered from 1.
  **A stand-alone role session** (T557, the user's word of 2026-12-09: "just individual SCBOT,
  and other specific stand alone sessions if I want"), whose first prompt is
  `@prompts/SCBOT-<ROLE>.md`, is labeled by its role (`ROLE_SERIES`: `ARCHITECT`, `DESIGNER`,
  `WORKER`, `REVIEWER`, and `WORKER-2` beside a live `WORKER`), is not warned, and is no rival
  of an SCBOT session (`series_of`, `scbot_rivals`). Only a second session of the SCBOT series
  (started with `@SCBOT.md`, or with no role prompt) is `SCBOT-2` with the warning. A start
  cannot see the prompt, so a new session that is not the dashboard's gets an SCBOT label at its
  start and is settled at its first prompt (`settle_session`, `assign_label(settle=True)`): the
  label of its series (a line says so when it changes, with the new state file), then the
  one-session warning and the markers on the other SCBOT sessions (`one_session_lines`), then the
  state file's notice (`earlier_state_notice`). The start gives the last two only to a settled
  session (`settled`: the dashboard's, or one whose first prompt was read), so a role session is
  never pointed at SCBOT's handover. An SCBOT session started beside a role session still waiting
  for its first prompt may get `SCBOT-2` and takes plain `SCBOT` at its own first prompt once it
  is free. Tests: the `RoleLabels` class (6), and R11, R12 and R20 read their notices at the first
  prompt; all fail on the script of b1ee5c7.
  **`<command> --help` or `-h`** (T546: `install --help` ran the install, 2026-12-09, 2:36 PM),
  anywhere after a command, prints that command's lines of `USAGE` (`command_help`) and exits 0
  before anything is read or written; alone it prints the whole `USAGE`. Tests: the
  `HelpWritesNothing` class (3: every command in `COMMANDS` with both flags and with its options,
  in process and `install --help` as a process, each compared with the whole sandbox tree before
  and after); on b1ee5c7's script `install --help` installs into the sandbox and the test fails.
  226 tests in all, about 20 s, on 2026-12-09. Never run a `--help` of the real script on this
  machine to try it: the sandbox test is the way. The dashboard's
  session (since 2026-11-30) is the one the panel marks with `SCBOT_SESSION_KIND=dashboard` in Claude's environment; such a
  session's start closes every other live dashboard record the way `close --force` does, and a
  prompt from one closed so opens it again ([`../prompts/CLAUDE.md`](../prompts/CLAUDE.md),
  *Labels*). Its tests are the `Dashboard` class (19) and one `check` test in `Install`. Each rule
  was taken out of a copy, by the builder's script and the reviewer's (git-ignored, in
  `.claude/scbot/notes/T105/` and `T128/`), in the fix round of 2026-11-30: 30 of 30 caught, and
  of the reviewer's 30, 28 caught and 2 equivalent (`prompt-files-entry-gone`,
  `handover-busy-drops-partial`).

- **`gameplan.py` keeps the game plan page and the dashboard's plan in step** (the page is
  `gameplan/index.html`, git-ignored; its design is `gameplan/design/DESIGN.md`, also ignored).
  The page is prose written by hand, with blocks between `<!-- gp:begin NAME [ARG] -->` and
  `<!-- gp:end NAME [ARG] -->` that the tool writes. **Never edit inside a block:** change
  `gameplan/data/state.json` (or the reference table) and run `build`; `check` fails on a block
  that differs from what the tool would write.
  - **Commands** (from the project root): `build` rewrites every block, writes
    `dashboard/data/plan.json` whole from the state file, keeps copies in `gameplan/history/`, then
    checks; `check` changes nothing; `refresh` is the game plan's one command after a game patch (C5; the dashboard's tables come first, below): it reads the game's
    `build_manifest.id` (`--manifest`) and first compares the dashboard's tables the page reads (`ores`,
    `refineries`, `locations`, `contracts`, `mining`, the price snapshot) with it: one from another build, or stating none,
    is a `STALE` line and it stops before step 1 with exit 1 (those tables have their own routine, the dashboard's
    `build_reference.py`, which `refresh` never runs, and neither does it run `gameplan_catalog.py dashboard`
    or `blueprints`: after a patch, with the game closed, run `python dashboard/reference/build_reference.py`
    first, then `python tools/gameplan_catalog.py dashboard` and `python tools/gameplan_catalog.py blueprints`
    (each has `--check`), then, online, `python dashboard/reference/build_reference.py --fetch-pay` (SCMDB's
    pay estimates for the new build, into the git-ignored `dashboard/data/reference/pay.json`; it writes
    nothing while SCMDB has no dataset for that build), then `refresh`). Then it runs `tools/gameplan_catalog.py build` (a child
    process that lowers its own priority and reads `Data.p4k`: one run at a time), `build`, `check`, and last
    compares the blueprint table's build. It stops at the first step that fails, naming it. `cards` writes what the ore catalog needs before `build` can fill
    it: the index's shell (`#ore-index`), one group per way an ore is mined (`#ores-ship`, `#ores-vehicle`,
    `#ores-hand`) and the shell of every card the page lacks, in alphabetical order within its group.
    When every card already sits in its group in order, it only adds the new shells beside their
    neighbors and the marker pairs a card lacks, and moves nothing; otherwise it moves cards whole, byte
    for byte, and refuses (naming the text) when hand text sits between two cards or in a group besides
    its heading. It also refuses for a card outside the Ores section or inside a block, two cards with
    one id, or a card for no ore of `ores.json`; it keeps a copy of the page in `history/` first, and a
    second run says "nothing to do". `shots` takes headless screenshots of every section (light and
    dark, 1920 and 1000 px wide, the top of the page, the first section at 3840) into `shots/` beside
    the page, each section at its own full height with the folds as the page opens them: a first
    headless run per width reads every section's height from a copy of the page in a temporary folder
    (`measure_page`, `<base>` on the page's folder), and each window is that height plus 40 px, up to
    32,000 (every run goes through `headless.run` on one profile folder from `headless.new_profile`, which
    the helper seeds again before each run; the helper's command line keeps the pages out of the Alt+Tab
    list, as in the dashboard's tests since T114, and a stop by its guard is said and exits 1; 32,000 is the
    tallest window headless Edge was seen to draw whole; a taller section is cut and its
    line says so). A section whose height could not be read gets the old fixed window, and the run
    says so. `--page`, `--state`, `--plan-out`, `--history`, `--ref`, `--rig`, `--dashboard`, `--prices`, `--blueprints`, `--manifest` (refresh) and
    `--out` move any path; `shots --widths 3840,1080` replaces the two widths (the knowledge-base build used `--page gameplan/index.new.html`).
  - **Blocks:** `stamp`, `toc`, `jump` (the side list and the Jump box, from the page's own sections
    and headings), `steps` and `steps-script` (Back and Forward, T672: `STEPS_HTML`, the two buttons at the top of
    the side list, hidden and off until the script shows them, their titles naming Alt+Left, Alt+Right and the mouse's
    side buttons; `STEPS_SCRIPT`, the script, at the end of the page after the view script of T646, and after the buttons,
    which `check` requires. Both are the same on every page. The script rests on the Navigation API, which Edge gives a
    `file://` page [seen, T672]: every move inside the page (a link, the Jump box) stays the browser's own step; at each
    move it keeps the place being left in that step (`updateCurrentEntry`: the element with an id at the top of `<main>`
    and how far into it, and the scroll); a link to a fold opens it; a click on a link to the `#target` already in the
    address is a step of its own unless the view stands at it (the browser would only replace the step); a step back or
    forward is intercepted with `scroll: 'manual'` and put back at once: the folds around the kept place and the step's
    `#target` opened, the place in view, else the target. The view script keeps the scroll restoration manual, so without
    this the browser moved nothing on Back or Forward [seen, T672]. The buttons are off where `navigation.canGoBack` /
    `canGoForward` say there is nowhere to go; Alt+Left, Alt+Right and the mouse's buttons are the browser's own and walk
    the same steps. Without the API the buttons stay hidden and the page behaves as before. The proof, real headless
    Edge through `headless.py` on the real page: `.claude/scbot/notes/T672/proof/prove.py <scratch folder> [--shots]`
    (git-ignored; 19 checks), with the class `.backfwd`'s rules in the page's own stylesheet), `search` (the Jump box searches as it is typed in, T685:
    `SEARCH_HTML`, the list's style in the page's own color and font variables and its empty `#jumpfind` listbox, and
    `SEARCH_SCRIPT`, the same on every page, after `steps-script` at the end of the page; it waits for the page to be
    read, so its place is not checked. As the box is typed in (80 ms debounce), a list under it, never over it and
    inside the window (above the box when there is more room there), shows first up to 8 names of the jump list (read
    from `#jumplist`'s options; any case, anywhere in the name, those starting with it first), then up to 12 blocks of
    `<main>`'s text holding it (hidden parts, scripts, styles, buttons, the side column and the `#` anchors left out;
    folds included), each with a snippet, the match marked, its section and h3; the page's text is read once, at the
    first focus. Arrow keys move, Enter or a click goes there, Escape closes; the list closes when the box empties or
    loses the focus. A move is one `location.hash` step, as the old Jump box made it, so Back and Forward walk it; a
    text hit goes to the nearest id around it, opens the folds around it and centers it; no highlight, since the page
    has no highlight idiom. The script takes the `list` attribute off `#jump` at load, so the browser's own dropdown
    never shows; with scripts off the datalist works as before. The old hand-written `change` listener was removed from
    the page (T685). `check` fails when the page has no `<input id="jump">` or no `<datalist id="jumplist">` holding
    the jump block. The proof, real headless Edge through `headless.py` on a copy of the real page:
    `.claude/scbot/notes/T685/proof/prove.py <scratch folder>` (git-ignored; 28 checks, captures in `<scratch>/shots/`)), `now-next`, `now-objectives`, `now-orders`, `now-where` (from the state file),
    `now-calls`, `now-checks` (collected from the page), `now-latest`, `journal-day MMDD`,
    `ore-facts ORE` (scan, quality, the rock; a single-part rock, as every hand and ground-vehicle rock is,
    gets a plain "Quality" heading and no "big part"; every quality override is printed), `ore-refine ORE`
    (up to five stations with a gain, best first, with system and mark, then one line for the rest;
    marks `ref · UEX · <day>` or `seen · terminal · <day>`), `ore-held ORE`, `ore-places ORE` (every place
    with a rock of the ore, ranked by share, then Stanton, Pyro, Nyx, then name; the setting from the spot's
    `kind`, never the rock's class; a spot with two rock mixes for one way of mining, Yela and Terminus,
    gives one row per mix, named by it, with that mix's setting and neighbors; places differing only by
    the Lagrange number merge when they agree; a place whose own slots hold the rock (ores.json `found` with `slots`,
    T655) reads "In a cave", "Inside the station" or "Inside", with " · public" or " · contract only" (a worked-out mark)
    for a place listed for its slots, its share of the slots, and its neighbors from its own slots only; a place linked to its preset by name only is marked worked
    out), `ore-prices ORE` (the five best sell and three cheapest buy points of the UEX snapshot, each
    marked with its row's day; the refined ore, else the raw "(Ore)" row, labeled "as ore"),
    `ore-uses ORE` (every item a player blueprint makes from the ore, from `gameplan/data/ref/blueprints.json`,
    finishes folded), `ore-chips ORE` (the card header's chips: how it is mined, its tier, how many
    player blueprints take it), `ore-loadout ORE` (Recommended loadout, plan T657 5.4, from
    `dashboard/reference/mining.json`, a page table since T666: for a ship ore the user's ship and laser, the fitted
    module set (on a `trip` ore the trip set, with the rule's default named beside it), the sets to change to when a
    rock reads impossible with each ratio to one place, the gadget last as "Last resort" (never first), and the
    user's report from `flown` with its day; for a ground-vehicle ore the suit's laser at full power and "none fits
    this laser" (its `slots` 0); for a hand ore on open ground the two hand tools in the order of `tools.hand_first`
    (the suit's reduced beam is the table's power times `low_power.factor`, worked out); for a hand ore found only
    inside, or nowhere, the hand tool and a line that the suit mines hand rocks too; an ore of both classes gets
    "Larger rocks" and "Hand rocks" rows, each note once. Where the table does not answer for a ship ore (no
    entry, an entry it cannot read whole, a table of another build than `ores.json`, the ship tool unreadable), it
    prints "?" and the reason, never the default set (S8). Every name comes from the table; the only names typed in
    the tool are `CRAFTED` ("crafted" after a rung all of whose modules no shop sells), and a test reads the tool's
    string tokens for the real ones), `ore-index` (one row per ore in the three groups; raw-ore prices labeled),
    `bp-owned` (the blueprints owned, from the state file's `blueprints`, each linking to its entry; a name that
    matches no record, or several and names none in `record`, stops the build), `bp-catalog` (each group with
    its count, the pools, the records left out by class), `bp-group GROUP` (`armor`, `personal-weapons`,
    `ship-components`, `ship-weapons`: a fold per subgroup, open; one closed entry per item with its finishes
    under it; an armor set one entry with one table when its pieces share their slots; recipe, what each
    material's quality changes, craft time, the owned line, and How to get it, from every record of the entry,
    finishes included: a line per pool that holds the item or a finish (naming which), its awards grouped by
    giver and board title, legal before illegal, easiest rank first (a giver in the state file's `rejected`
    carries a "Rejected by you" chip), then the records no pool holds. A rank
    prints as the table's band ("needs Neutral (0) to Jr. Contractor (800)"; a band reaches to the end of its
    top rank: worked out); against the state file's standing it reads "Needs N more", "Reached", "Past this
    band", or "Neutral: open to anyone" for an open band from Neutral; beside each award the setting from
    `contracts.json`, else its kind, else nothing; awards not released are counted and left out; the entry's
    chip is the best source of any of its records), `bp-pools` (every pool once, named by who awards it, with its
    record, size and members; its awards inside), `bp-reach` (Within reach, C4: one row per pool with a released
    award, 150 of 176 in 4.10.3; its award easiest for the player: open before waiting on a closed scenario, a
    giver not rejected first, then reached, needs more (least first), past its band, not compared; legal before
    illegal; the lowest rank. Rows by tier (reached, needs more, past), legal before illegal, then rank; then the
    tail grouped by chip ("Standing not tracked", "No rank named", event points, waiting on a closed scenario),
    legal before illegal, then giver; pools owned whole last ("Complete"). Each row: the giver with an Illegal
    and a "Rejected by you" chip where they apply, the board title and systems, the easiest legal award too when
    the easiest is illegal, the band, the setting or kind, the pool's blueprints not owned; marked worked out),
    `bp-craftable` (Craft now, C4: every owned blueprint against the state file's lots: Covered, "Check in game"
    when it rests on a lot or a quality not read or on pieces against lots read in SCU, or Short with how much;
    a recipe filling N of M parts is judged on its best N; one material at two quality floors is checked floor by
    floor; refinery orders are not counted). Anchors: `#bp-<record without BP_CRAFT_, lower case, - for _>`
    on every player record, `#bp-set-<set>-<model>`, `#bp-<item>-e`, `#pool-<slug>`, `#bpg-<group>`. Finishes
    fold by DESIGN-CATALOG §5 rule 3, and suits and flight suits are armor pieces, an armor jacket and pants are
    one set, and a personal weapon record with no `_NN` is a finish of the one weapon with its stem and recipe.
    `ore-uses` rows link to their entries, owned items first with an Owned chip, `recipe-held ID` (a recipe that names `blueprints` reads its needs from the blueprint table, the note under
    the table naming the records; an objective it names must type the same needs or the block stops; a need
    counted in pieces with a lot not read shows "Check in game"; without the table it falls back on what is
    typed and says so), `held-other` (every lot of an ore
    with no card on the page), `standing ID` (a contractor's ladder: the state file's `ranks`, the rung
    the standing's `value` sits on, the `goal_at` rung), `methods`, `refineries` (a column per ore the plan names, from the objectives and the recipes, a recipe that
    names `blueprints` giving the ores of its records, then every ore folded below),
    `lookalikes` (from `dashboard/reference/ores.json`, `refineries.json`, `locations.json`),
    `controls-open` (the rig rows, jobs and variants whose status is `unverified` or `trial`, from
    `dashboard/web/rig/rig.json`). Blocks read only hand-written content: a heading a block wrote never
    names a link or a label (`Ctx.by_hand`), so the page is parsed once per build and a second build
    changes nothing; the jump list, which also lists the headings other blocks write, is made last.
    **Required, each exactly once:** `stamp`, the seven `now-*`, `methods`, `refineries`, `lookalikes`,
    `controls-open`, `held-other`, `ore-index`, `bp-owned`, `bp-reach`, `bp-craftable`, `bp-catalog`, `bp-pools`, the four `bp-group`, `steps`, `steps-script` (after `steps`), `search`, `toc`, `jump`; besides them every ore of `ores.json` has
    exactly one card (`article.ore#ore-<slug>`, in its mode group, in alphabetical order; `check_cards`), each
    holding its own eight (`CARD_BLOCKS`: `ore-chips`, `ore-places`, `ore-loadout`, `ore-facts`, `ore-refine`,
    `ore-prices`, `ore-uses`, `ore-held`; `cards` adds a missing `ore-loadout` pair on its own lines directly before
    `ore-facts`, after `ore-places`, and a missing `ore-places` before `ore-loadout`; an ore whose name has a space or a parenthesis takes a slug-like argument,
    `Carinite-Pure`); the Ores eyebrow's "N cards" must be the count; every journal day its `journal-day`, every
    recipe of the state file has a `recipe-held`, and every standing with an `id` its `standing` block
    (`REQUIRED`, `check_required`). A cut-out block is a problem.
  - **Optional tables:** the UEX price snapshot (`dashboard/data/reference/prices.json`, git-ignored,
    written by the dashboard) and the blueprint table (`gameplan/data/ref/blueprints.json`, git-ignored,
    written by `tools/gameplan_catalog.py build`). A missing file prints one line in each block that reads
    it and `check` passes with a `WARN` line; a file that is there but cannot be read stops the build.
    `check` also warns (never fails) when a table is from another build than `ores.json`, or states none.
    `cards` moves the Ores eyebrow's "N cards" to the new count when it was true of the page before the run,
    and leaves an eyebrow that was already wrong alone (the build's check names it and says what to type); it
    never refuses for the eyebrow (N1, fixed in T123).
  - **The state file** (`SHAPES` in the script is the full shape): `schema`, `updated` (when the facts
    last changed: the page's stamp, never the clock; every other time prints in its offset), `patch`,
    `build`, `home`, `pinned_ids` (ids the check requires on the page; `check` also fails when an id of
    the newest state copy in `history/` is gone from the list), `objectives` (with `steps`, `slots`,
    `materials`, `next_step` for the dashboard; one at most `in_progress`, each `n` once), `lots`
    (every lot as read: `scu` is **text** such as `"0.80"` (up to 6 digits, a point and 4), or
    `"not read"`; each with `known`, whose `what` is at most two words: the rest goes in the lot's
    `note`), `orders`, `ships`, `standing` (with an `id`, its `value` is typed once: `{standing:ID}` in
    any text of the objectives or the plan prints it, and its `standing ID` block draws the ladder; the
    value is a whole number of zero or more, as text, with or without commas between the thousands
    (`"120"`, `"1,200"`); optional `goal_at`, a rank of its own ladder, and `goal`, its label), `ranks`
    (one ladder per standing id, `"guild": [{"name", "at"}, ...]`, going up: every standing with an id
    has one, and every ladder names a standing; contractors can share figures today and still differ
    tomorrow),
    `recipes` (each with `title` and its needs typed in `materials` or an objective's, or read from the table:
    `blueprints`, one record per craft, beside which a material gives only `min_quality`; `note`, html printed
    under the table), `blueprints` (the owned list, C3: `name` as the log's "Received Blueprint" line gives it,
    `record` only when two records share the name, `received` as the log stamps it in UTC, printed in US
    Pacific time by the tool's own rule of 2007 (daylight time from the second Sunday of March to the first
    Sunday of November, 2:00 AM), since `zoneinfo` has no data on Windows without `tzdata`; `received_note`
    for a part of it worked out; a log mark's `known.when` must be its Pacific day; `from`, `what`, `known`,
    `note`), `rejected` (C4: the givers the user turned down, `{"giver": as the blueprint table names it,
    "what", "known": kind `you` with the day, "note"}`; matched without regard to case, listed once, and a giver
    of some award in the table, or `bp-reach` stops the build), and `plan` (the dashboard keys
    `preflight`, `notes`, `refine_method`, `current_run`, `runs`, `sell`, passed through; a run's `id`,
    `status` and `targets` are checked, the rest is `plan.normalize()`'s). A material's `floor_open`
    says its quality floor is still the user's call: its meter lists the qualities held and says
    neither short nor covered. Keys starting with `_` are comments. Any problem names its field
    (`state.plan.runs[0].targets: should be a list`); times are within the years 2000 to 2999. A lot
    counts for a material when it was read and, with a floor, its quality is at least the floor
    (`counted()`, the one rule of the meters, the recipe tables and plan.json; a lot of unread
    quality counts only where there is no floor). One lot prints as typed; a sum, to two decimals.
  - **An `html` field** (an objective's `aim`, `next`, a step's `detail`, a lot's `note`...) takes
    `b i em strong a span br small time`, each closed in order, `class href title datetime` only,
    links into the page, marks of the five kinds, and no comment or declaration. The build also
    checks the page it made, so what passes here and still breaks its place stops the build.
  - **What the page keeps by hand:** marks are `<span class="k KIND">WORD · source · day</span>` with
    KIND one of `game`, `seen`, `ref`, `you`, `inf` (word "worked out"; an old source tag, any element
    with the class `src`, fails the check); a journal entry is
    `<li id="j-MMDD-n">` (n counts down to 1 through the day, newest first) inside
    `<details class="day" id="day-MMDD">`, with a `<time>` and a `<b class="hl">` headline; an open
    decision is an element with an `id`, `data-call` and children `.q`, `.rec`, `.alt`, and a thing to
    check in the game one with an `id`, `data-check`, `.q` and optionally `.how`. Sections are
    `<section class="sec" id=... data-group=...>`; their `h2` names them in the side list.
  - **The page's references:** nothing but `#id`, `data:` and a relative path to a file beside the
    page (percent-escapes decoded), in every URL attribute, `srcset`, `ping`, a `style` or the
    stylesheet's `url()` and `image-set()`; no scheme (`https:`, `http:x`, `file:`, `javascript:`),
    `//host`, UNC or absolute path, no `@import`, `srcdoc`, meta refresh or `<base>`, and no script
    that fetches. A journal entry outside a `<details class="day">` fails too.
  - **Writing:** a build makes the page and the plan in memory and runs every check on them first;
    if anything fails it writes nothing (`build: nothing written ...`) and exits 1. The page and the
    plan go through a temporary file beside them and a rename (retried while a reader holds the old
    one); the page keeps its own line ends. Before a build that changes the page or the plan, the old
    ones and the state file are copied to `history/`; a build that changes nothing copies nothing.
    `plan.json` is checked with the dashboard's own `plan.normalize()`, which must leave nothing out;
    a text over plan.py's length is cut at a word, and the build prints a `cut` line for each. The dashboard keeps at most 12 objectives (plan.py's `MAX_LIST`; the tool's `MAX_OBJECTIVES`, which a test holds equal), so plan.json gets every objective not done, then the newest done ones by the day their `done` names (the state file's order is not the order they were done in; a done objective naming no day counts as the oldest), kept in the state file's order, with a `cut` line for each one left out; the page keeps them all, and more than 12 not done writes nothing (T249). No
    input ends in a traceback: a block or a check that fails is reported by name. Caps: a state file
    of 1 MB, a page of 32 MB.
  - **Tests:** `python tools/test_gameplan.py` (274 tests, about 70 s on 2026-12-13; T685 added `TestSearch`, 6 tests of the block, its script's brackets and what it rests on, and 16 of 16 hand mutations were caught; T666 added `TestOreLoadout`, 13 tests, and 16 of 16 hand mutations of its rules were caught; T672 added `TestSteps`, 8 tests of the two blocks, the script's brackets (`js_balance`, no JavaScript engine needed) and what it rests on, and 14 of 14 hand mutations were caught, `GAMEPLAN_TOOL` naming the changed copy), on the invented
    `gameplan_fixture/` (no real lot, place, ship or player: keep it that way; the repo is public).
    Each rule they guard was taken out once and its test failed (20 of 20, 2026-11-29); the fix round
    after the review reran the review's mutations and one per new rule: 138 mutations, 137 caught; the one left, "build: exit code ignores the check", is equivalent (the closing check repeats the checks the build ran on what it then wrote), 2026-11-29. Stage B's rules (`held-other`, the `standing` ladder and its rung, the `ranks` and `goal_at` checks, the old-tag check) were each taken out once: 8 of 8 caught, 2026-11-29. The fix round after their review (T069 B) reran the review's 23 mutations of them and one per new rule: 34 mutations, 33 caught; the one left, "standing: no ranks allowed (the block)", is equivalent (validate_state refuses a standing with an id and no ladder before any block runs; that rule's own mutation is caught), 2026-11-29. C2, the ore catalog (T119, reviewed by T122):
    the builder's 30 mutations of the fix round all caught; of the reviewer's 13, 6 caught, the 7 left
    listed in `.claude/scbot/notes/T122/CONFIRM-FR1.md` and caught by tests in C3, 2026-11-30.
    C3, the blueprint catalog (T123, reviewed by T126): the builder's 88 mutations caught; the fix round (T127)
    ran the reviewer's 14 survivors and one or more per fix, 43 of 43 caught (`.claude/scbot/notes/T127/MUTATIONS.md`);
    the reviewer's confirmation, 26 of 27 (the one left: a default blueprint's finish in no pool, none today).
    C4 and C5 (T129, reviewed by T126's reviewer): `TestC4PlanningViews` and `TestC5Refresh` (`refresh` with a
    fake catalog run and a fixture `build_manifest.id`); the builder's 64 mutations caught; the fix round's 9
    (the review's M1, L1-L3), 8 caught; the one left: the plan's ores not kept in the table's recipe order
    (it would swap two Places columns), 2026-11-30.
    Python 3.8 or later: no f-string may hold a backslash or its own quote inside the braces (a test
    reads the file's tokens for that on 3.12; only 3.12 was run here).
- **`gameplan_catalog.py` writes the blueprint table for the game plan page** (since 2026-11-30, T116):
  `gameplan/data/ref/blueprints.json`, git-ignored. Its shape, field by field, is in `.claude/scbot/notes/T116/SCHEMA.md` (draft 4 since T121, with every requirement kind's fields), copied beside the table as `gameplan/data/ref/SCHEMA.md` (git-ignored; copy it next to the page's design when the page is built); the script's docstring says what it reads.
  - **Reads** `Data\Game2.dcb` and `global.ini` through the DataCore reader of
    `dashboard/reference/build_reference.py` (imported, never changed), `dashboard/reference/ores.json`
    (only to name each resource's ore the way the ore cards do), and `gameplan/data/ref/scmdb.json` when
    it exists (the extract `scmdb --from <folder>` makes from an SCMDB snapshot; its awards are used only
    for pools the game data names no award for, marked `src: "ref"` with the source and date). The two
    files' text is hashed into `_meta.inputs`, the script into `_meta.generator`.
  - **Writes** deterministically: `_meta` indented, then one line per entry of every map, sorted; a run
    that changes nothing keeps the old `generated` date, so two runs give identical bytes. Written through a
    temporary file and a rename, retried for two seconds while a reader holds the old file. `--check` exits
    0 when current and 1 when the file would change or is missing. The run lowers its own priority (below normal on Windows, nice elsewhere), so it may run while the game is up. Two runs at once do not break each other: a run sweeps only the temporary files of runs that have ended (the pid in the name is not running: one Toolhelp snapshot of the process table on Windows, which opens no process, and `os.kill(pid, 0)` elsewhere; when that cannot be read, nothing is swept). Each run still reads `Data.p4k`, so run one at a time.
  - **`dashboard`** (since 2026-12-05, plan T277 stage PC, for the side-screen dashboard): builds the same
    catalog in memory, never with the SCMDB extract, and writes the tracked `dashboard/reference/crafting.json`:
    per ore, how many player blueprints take it, of which kinds, up to four stats its quality moves and up to
    three items that take the most of it (no item with no name, or with one made from its record). It reads
    `Data.p4k` and `dashboard/reference/ores.json` (ores are named as it names them), so it needs the game
    installed (or `--fixture FILE`, an invented record set, which the tests use). `--check` builds in memory
    and writes nothing: exit 0 when the table is current, 1 when it would change. `_meta.generator` is the
    hash of the whole tool, so **any edit to `tools/gameplan_catalog.py` makes `dashboard --check` answer 1
    until the table is written again with the game closed**. A run that changes nothing keeps the file and
    its `generated` date. After a game patch, with the game closed: `python dashboard/reference/build_reference.py`
    first, then `python tools/gameplan_catalog.py dashboard` and `blueprints` (each with `--check`), then
    `python dashboard/reference/build_reference.py --fetch-pay`, online, for the pay estimates
    (git-ignored `dashboard/data/reference/pay.json`; nothing until SCMDB has the new build's dataset).
    `tools/gameplan.py refresh` runs none of them. The table's caveats and size are in `../dashboard/CLAUDE.md`, "Reference data: what
    a reader must know".
  - **`blueprints`** (since 2026-12-10, stage AC1, for the dashboard's Crafting view and blueprint table):
    `gameplan_catalog.py` has four commands: `build` (the game plan page's whole catalog,
    `gameplan/data/ref/blueprints.json`, git-ignored), `scmdb`, `dashboard` (`dashboard/reference/crafting.json`)
    and `blueprints` (`dashboard/reference/blueprints.json`, tracked: one row per player blueprint, game data
    alone, built with `Builder(src, ores, {})`; about 20 s, game closed or not: 42 s seen on Dec 10 with the
    game running, as the run lowers its own priority). Two files are named
    `blueprints.json`: the tracked one is the dashboard's. Every table's `_meta.generator` is the hash of the
    whole tool file, so any edit to it makes `dashboard --check` and `blueprints --check` answer 1 until both
    are rebuilt (seen in AC1: crafting.json's `generated` and `generator` moved, nothing else). The row's
    fields are in the table's own `_meta.lookup` and in `../dashboard/STATE.md`, "The blueprint catalog".
    The `blueprints` tests read `tools/gameplan_catalog_fixture/blueprints_records.json`, five invented player
    blueprints added to `records.json`'s records in memory, so `records.json`, `build`'s pinned bytes
    (`BUILD_PIN`) and the crafting figures stay as they were.
  - **Facts it rests on [game, 4.10.3]:** a slot is a `CraftingCost_Select` under
    `tiers[].recipe.costs.mandatoryCost.options[]`; a `CraftingCost_Resource` stores SCU
    (`SStandardCargoUnit.standardCargoUnits`), a `CraftingCost_Item` a count (hand-mined gems, Saldynium
    ore, a Yormandi eye; the item's `ResourceContainer.defaultComposition` names its resource); a quality
    effect is `CraftingGameplayPropertyModifierValueRange_Linear` or `_LinearIntegerAdditive`, up to five
    ranges, or a null range = no effect. Pools are handed out by `BlueprintRewards` in a contract's
    `contractResults` (1,054), by `MissionModifier_TemporaryBlueprint` (2) and by `ScenarioProgress` tier
    rewards (25, the Xenothreat event; gated through the contracts that feed the event's points). The
    default blueprints are `CraftingGlobalParams.defaultBlueprintSelection` (9). A star system is the tag
    just below the tag named "System" in the location tag tree.
  - **A record shape it does not know** is listed in `_meta.unhandled` and printed as a warning, never
    dropped silently. A missing ores table or Data.p4k stops the run with one line. After a patch, run `build` and read that list first.
  - **`source`** (default / contract / event / temporary / gated / pool-only / none) is worked out: a
    scenario with `schedule.enabled` false counts as a closed gate, which says nothing about what CIG runs
    on the live servers (`ContentUnBlocker_Scenario` is off in the files and may be on in the game). Two more readings, not game facts: an award whose contract template is marked not for release or work in progress, or whose contract has `maxInstances` 0, counts as not released (review T120, 2026-11-30: 10 awards and the Siege of Orison contract `SOO2`); the reward flags `on` are named by the file's `EMissionResult` enum on the assumption that index order is that enum's.
  - **Tests:** `python -m unittest discover -s tools -p "test_gameplan_catalog.py"` (100 tests, about a
    second; counted on 2026-12-10) on the invented `gameplan_catalog_fixture/` (no real item, place, contract or player: keep it
    that way). Each rule was taken out once: the review's 49 mutations plus 25 of the fix round: all caught but one equivalent; T121's 20 (the location requirement, the `scmdb` comparison's unreleased set, the sweep): 20 of 20 caught (2026-11-30).
- **`gameplan_window.py` opens the game plan page in an Edge app window of its own** (plan T627,
  stage B2, 2026-12-11; the plan is `.claude/scbot/notes/T627/PLAN.md`, sections 4.1 and 4.4, and
  its requirements G-R1 to G-R9). Commands `open`, `shortcut [--desktop] [--folder]`, `status`,
  `icon-link [--check]`; `--page` and `--profile` on each, for tests and proofs.
  - **What it rests on.** It imports `scdash.window` and `scdash.winutil` from `../dashboard/` (as
    `gameplan.py` imports `scdash.plan`) and nothing else of the dashboard's: no service, no server,
    no socket. From `headless.py` it uses only `seed_profile`, `seed_ok` and `NotSeeded`: the window
    is a visible one, started by `window.launch(window.command(...))`, never through the helper's
    headless launches (the source must not name them: a test reads it, and `test_headless_scan.py`
    still holds for it, so the file never spells out the profile or headless switches).
  - **`open`**, under `window.OpenerLock(profile)` (held until the started browser's lock file
    appears, `window.LOCKFILE_WAIT` at most; a second opener waits `OPENER_WAIT` and decides
    afresh): the page missing, exit 1; the profile in use, never a second window (the lead's ruling
    on review T635, F5; the plan was silent): `find_window` takes the one window `window.app_identity`
    finds, or with two kinds of window or more (or none with an id) the first visible window of the
    profile's browser as `winutil.window_app_ids` lists them, whatever its kind, and
    `winutil.show_window` brings it forward, nothing started; in use and no window found (a browser
    running with its window closed, or Windows unreadable), it says so and exits 1, nothing started
    (until T644 it launched into the running browser); not in use, `headless.seed_profile` then
    `headless.seed_ok`, and nothing starts when either fails (a Chromium browser on an unseeded
    profile tries a Windows sign-in: T345). Under
    `pythonw` what the user must see goes to `winutil.message_box`, and an unexpected error is
    caught and shown by its kind (`cmd_open`).
  - **The place** (`saved_place`, `choose_place`, `default_place`): Edge saves an app window's
    place at its close (`Default\Preferences`, `browser.app_window_placement`, the app name `_` +
    the address's path split at its dots) but does not bring it back [seen, T627 stage P, P5], so
    every launch passes `--window-position` and `--window-size` (and `--start-maximized`) from what
    Edge saved, when it is whole (JSON integers, `maximized` a boolean, at least 300 by 200) and fits
    one display's work area (`on_display`, review T635 F3): no larger than it and its top-left 200 by
    100 inside it, both with 16 pixels of slack (`FRAME_SLACK`) for a window snapped to an edge, whose
    invisible border Windows keeps outside the work area [verify: not seen in Edge's saved place].
    So a damaged Preferences (2,000,000 pixels, 20-digit numbers) gives the default place; else
    centered on the primary
    display, at most 1600 by 1600 and 80 pixels inside the work area. Anything of another shape
    gives the default place and no error. Nothing of the script writes in the profile but the seed
    (a test compares the profile's files before and after every command).
  - **The profile** is `%LOCALAPPDATA%\scdash\gameplan`; with LOCALAPPDATA unset it refuses. A
    `--profile` that is not a full path, or is one of the dashboard's (`window.profile_dir()`, and
    the `window.profile` setting of `dashboard/data/config.json` when one is set) is refused: the
    dashboard's service closes every window of its own profile when the RSI Launcher exits. Refused
    too, with `window.profile_dir`'s own tests (review T635, F4): a browser's everyday profile
    (Edge's or Chrome's `User Data`, any channel, and the others `window._everyday_profile` knows;
    seeding it would write into the user's own `Local State`), a folder inside a git repo (this one,
    or any with a `.git` in it or above it), and one inside the game's LIVE folder.
  - **The taskbar id is read, never set or computed** (plan 4.1): `shortcut` writes on the link the
    id `window.app_identity` reads from the open window (exit 0, `Taskbar identity: <id>`), and
    without one writes the link with no id and exits 3; `status` prints `window.taskbar_state`'s
    line over the Desktop's link, the one beside the page (`gameplan/SC Game Plan.lnk`) and every
    pinned link that runs this script's `open` or opens the page itself; a fault while reading
    prints `Taskbar   could not be read (<kind>)` and `status` still exits 0. Nothing here pins,
    unpins or writes among the pinned links. Seen on Dec 11, 3:39 PM (plan T627 stage R): with the
    user's pin, `status` read `one button` for the id `MSEdge._/C:/Progrindex.html.gameplan.Default`,
    and the taskbar showed one SC Game Plan button with the compass icon; the user confirmed the
    view coming back after a close (T646).
  - **`icon-link`** prints `window.icon_link` of `gameplan/icon/gameplan.ico` (beside the page);
    `--check` exits 0 only when the page has exactly one icon line and it is that one. The page's
    line goes after `<title>`, pasted by hand; after the icon is drawn again, paste it again.
  - **Tests:** `python tools/test_gameplan_window.py` (49 tests, under a second; 2026-12-11; the
    two of `WithB1` run stage B1's own `icon_link` and `taskbar_state`). The seams the other tests replace: `window.launch`, `profile_in_use`, `app_identity`, `find_browser`,
    `icon_link`, `taskbar_state`, `winutil.show_window`, `message_box`, `monitors`, `boot_time`,
    `taskbar_pins`, `write_shortcut`, and in the `test_f5_*` tests `profile_browser` and
    `window_app_ids`; the seed runs for real on temporary folders, and the
    opener lock is the real one, held by a second holder in the test. Each rule was taken out once
    by hand: 18 of 18 caught (the script is `.claude/scbot/notes/T632/mutate.py`, git-ignored); the
    fix round of review T635 (T644) added the `test_f3_*`, `test_f4_*` and `test_f5_*` tests, which
    fail on 99dc71e's script (31 failures), and 10 of 10 hand mutations of F3 to F5 were caught.
- **`guide_window.py` opens SC Guide (`guide/app/index.html`) in an Edge app window of its own**
  (plan T854, stage S5, 2026-12-15; made from `gameplan_window.py`, which the cutover removes, and
  importing nothing of it). What the `gameplan_window.py` entry says about what it rests on, `open`
  (the opener lock, never a second window, the seed before every launch, `pythonw` and the message
  box), the place, the profile's refusals and the taskbar id holds for it unchanged. The differences:
  - **Two windows** (the user's answer U2): the main screen's from `%LOCALAPPDATA%\scdash\guide`,
    shortcut `SC Guide.lnk`; with `--side` the side screen's from `%LOCALAPPDATA%\scdash\guide-side`,
    shortcut `SC Guide (side screen).lnk`. Each keeps its own saved place and has its own taskbar id.
    The side window's default place is the window the dashboard opens on the side display before
    full screen (`window._pick_side`, `window.side_rect`), maximized; with one display, the main
    default place, and the console says so.
  - **`open --route "#/..."`**: the view to open, as the address's fragment. Refused (exit 1, nothing
    started or written) unless it starts with `#/`, has no control character and is at most 1,000
    characters; the rest is percent-encoded (`check_route`). The saved place is looked up by the
    address without it. With the window already open the route goes into `status.js` only.
  - **`status.js`**: at each open, after the page check and before the window is shown or started,
    `guide/data/status.js` (the `data` folder beside the page's own) is written through a temporary
    file and a rename: `SCG.put("status", JSON.parse("..."))` holding `schema`, `written`, `screen`,
    `route`, `manifest` (`read`, `missing`, `unreadable`) and `build` (`version`, `change`, `branch`,
    `date` from the game's `build_manifest.id`; `--manifest`, default the one in
    `config.live_folder()`). ASCII only, `<` escaped. A write fault is said and never stops the open.
  - **Shortcuts** go into `guide/data/` by default (git-ignored), not beside the tracked page; `status`
    counts only the screen's own links (`screen_of`). The icon is `guide/app/icon/guide.ico`; until it
    exists the shortcut is written without one.
  - **Tests:** `python tools/test_guide_window.py` (79 tests, about 1.2 s; `Status.test_the_installed_build`
    skips unless `build_manifest.id` is found, so in a worktree set `SCDASH_LIVE`). The 49 tests of
    `test_gameplan_window.py` are carried over; `Route`, `Status` and `Side` are S5's. 30 of 30 hand
    mutations of S5's rules caught (the script is `.claude/scbot/notes/T858/mutate.py`, git-ignored).
    Seen once (2026-12-15, T858): a headless Edge through `headless.py` given the page's address with
    `#/ores` hands the page that `location.hash`.
- **`guide/app/`, SC Guide's app, and its tests: `guide_app_support.py`, `test_guide_app.py`** (plan T854 stage S1,
  T887 and T890, 2026-12-15; the brief is `.claude/scbot/queue/T887.brief.md`, the contract the other stages build on
  is the head comment of `guide/app/js/core/scg.js`). The app is a static page on `file:`; its data are
  `SCG.put(...)` scripts under `guide/data/` (git-ignored), and nothing else loads code. What the tests hold:
  - **Static** (no browser): no markup or network word in any file under `guide/app/` (`innerHTML`, `fetch(`,
    `eval(`, `@import` ...), also `setHTMLUnsafe`, `parseHTMLUnsafe` and `setHTML`; no `className =` in `js/core/` but
    `dom.js` (nor in `js/app/` since T911: `Static` in `test_guide_app_misc.py`); no `http(s):`, no `//` address or
    `url(`; `setAttribute`, `createElement` and `createTextNode` only in `js/core/dom.js`; `index.html` names exactly its 22 scripts in order. The 13 files of
    `js/kb/`, `js/you/` and `js/app/` are S2's, S3's and S4's: only their place in `index.html` is checked.
  - **In a browser**, headless Edge only through `headless.py` (`guide_app_support.Browser`); every browser class
    skips, saying so, while `StarCitizen.exe` runs. `Safety`: R-A6 payloads show as text, and payloads before every
    string of every data file show as text on every route (`every_route`) with the search panel open; `dom.attr`'s
    names, `dom.el`'s tags (`SCG.dom.TAGS`), `dom.script`'s paths and `SCG.load`'s own name check each refuse alone
    with no request; the loader refuses names outside the folder; a file putting another name faults only the Search
    section; R-A7 every request a `file:` URL under the temp tree over every route and up to 150 of the links they show.
    `Frame`: R-A1 and R-A10 measures at the three `SIZES` and rule 8's sizes, the floor notice, the theme and R-A9,
    a `select.fl` at 18 px. `Routes`: R-A2 (ten switches by the rail, four Back steps by history and two by the Back
    button, one Forward: each section's `show` gets its own kept state, mounted once), R-A3 and R-A4 (every route
    form, a record in the second table holding its kind, `#/go/`, `#/search?in=`, not here with the nearest names,
    a rename from `changes.js`, also with the search index held back 1.5 s). `States`: every whole-app state of
    rule 7 by mutating a fresh copy of the fixture's tree, the band order (cannot > fault > ptu > newer > missing >
    other), the rail's signs (word hidden in portrait), the PTU channel, what cannot be read (scg.js's contract, T900
    after review T898: the manifest faults the whole window and a good one clears it; a file the manifest names that
    does not load, or a name it gives that the loader refuses, faults only its sections (box data-state `cannotfile`),
    and the next refresh clears it once the file loads or is no longer named), and R-A1's measures on every state
    screen at the three sizes. `Lists`: R-A5 (a 5,000-row list keeps at most 150 rows, also at a 2 px row height), R-A11
    (figures printed), and no window resize listener per list (one shared, `SCG.list._live()`). `Refresh`: R-A8 through the `SCG.refreshEvery(ms)` seam and a `focus` event (route, filters
    and scroll kept; a file whose hash changed read once again; the search box takes the focus), a status route
    taken once, and the first status written after a start with none taken (T890's fix in `refresh.js`);
    `SCG.onManifest` (for S2, T896) runs before the router's first `handle()` and again at a manifest that differs.
  - **A list's cells lie in one line only under a `--cols` template** (a `cols-*` class on the list or an
    ancestor); without one they stack and are cut (T890, `list.js`'s head comment).
  - **Figures** (2026-12-15, game closed, headless, without the window's creation): first usable view 39 to 52 ms;
    search over 40,000 synthetic names at most 36.8 ms; a keystroke's Event Timing at most 32 ms (two runs).
  - `guide_app_support` gives S2 to S4 `fixture_tree`, `Browser` (`open(route, page=)`, `on_new_document`,
    `forget`, `screenshot`, `eval`, `wait`, `key`, `click`, `set_size`, `requests`, `errors`), `SIZES`, `measure`
    (a form control counts in the 18 px floor), `mutate`, `put_file`, `read_file`, `write_status`. A `wait` on an
    expression that gives a DOM node never succeeds (a node comes back as `{}`): wait on `!!...`.
  - Tests: `python -B -m unittest discover -s tools -p "test_guide_app.py"` (39 tests, about 146 s, 2026-12-15);
    T900's eleven hand mutations caught (`.claude/scbot/notes/T900/` names them; the script was in the T900
    scratchpad), and before them six of the frame (the script is `.claude/scbot/notes/T890/mut.py`, git-ignored). Captures of every state: `.claude/scbot/notes/T890/capture.py`.
- **`guide.py` and `scguide/`: SC Guide's pipeline** (plan `.claude/scbot/notes/T854/PLAN.md`, stage K1,
  T856, 2026-12-15). `python tools/guide.py kb build [--channel live|ptu] [--only ...] [--check]` writes the
  game tables into `guide/data/game/<channel>/` (git-ignored); `status` reads only `build_manifest.id`
  and the tables' headers. Exit 0 done, 1 `--check` found a table that would change, 2 a table failed or
  a usage error, 3 the game is running (checked before anything is opened), 4 another run holds the
  lock. Extractors are the modules of `scguide/kb/` (each exposes `TABLES` and `DECL`; a new stage adds
  a file and edits none); `scguide/kb/common.py` holds the table writer, the census (a table whose
  record counts do not add up to kept + left out by a named reason is not written), ids, text cleaning,
  the game check and the lock, built on `gameplan_catalog`'s helpers (imported, not copied). The first
  table, `blueprints`, runs `gameplan_catalog.Builder`: on 4.10.201.48085 its maps equal the catalog's
  (1,635 blueprint records, 176 pools). `clean_text` also strips markup tags (`<EM4>`), which
  `gameplan.game_text` does not, adding no space before closing punctuation where a tag sat (T879). Tests:
  `python -m unittest discover -s tools -p "test_guide_kb.py"` (31; fixture `tools/scguide_fixture/`, invented records). The docstrings of `guide.py` and `common.py`
  are the reference.
- **SC Guide's game tables, one extractor each in `scguide/kb/`** (plan T854 stages K3 to K10, 2026-12-15;
  each module's docstring is the reference; every run is `python tools/guide.py kb build [--only t]`, and each
  test file below runs with `python -m unittest discover -s tools -p "<file>"`; a test class that reads the
  installed table skips without it). Every table's census adds up per record type (kept + left out by a
  named reason of `common.REASONS`); the counts are for 4.10.201.48085.
  - **What every extractor shares in `common.py`** (T879): one item index per run, `ctx.items()` (an
    `ItemIndex`): every EntityClassDefinition read once at `ITEM_DEPTH` (4), keeping per record its first
    AttachDef (`ad`), `type`, `sub`, the first ammunition container's `ammoParamsRecord` (`ammo`) and its
    `tags`; `all`, `by_type(t)`, `of_types(pred)`, `by_name`. armor, clothing, tools (and so consumables and
    misc_items), fps_weapons, ship_items, ship_specs and loot take their scan from it; the AttachDef dicts are
    shared, never changed. On 4.10.201.48085 the tables are byte for byte what each module's own scan gave
    (only `_meta.generator` moved), and a full `kb build` of the 14 tables went from 450 s to 108 s (the index
    is built by the first table that asks, armor: about 50 s). One placeholder rule: `PLACEHOLDER_KEYS` /
    `placeholder_key`, `PLACEHOLDER_NAME` / `placeholder_name` ("TEST STRING NAME", "<= PLACEHOLDER =>") and
    `name_and_reason(src, key)`; no module carries a copy (`test_guide_kb.Rules.test_one_placeholder_rule`).
  - `ship_items.py` (K3, T862): `ship_components` and `ship_weapons`, kind `ship_item`; census per AttachDef
    Type.SubType; AmmoParams counted once in `ship_weapons` (joined = kept, FPS ammo = `other_table`, the rest
    `not_joined`). A kept gun or launcher whose `ammoParamsRecord` names no record of the source is kept with
    the figures its ammunition gives absent, and the reference is listed in `_meta.census.AmmoParams.missing`
    ({reference: [record names]}, written only when one exists; T909, 5.0 PTU: BANU_EnergyRepeater_S2).
    Mining figures by the dashboard's rule, ported (scguide may not import `build_reference`).
    Tests `test_guide_kb_ship_items.py` (19; `GUIDE_K3_TABLES` points R-K7 at a real table).
  - `ship_specs.py` (K4, T863): kind `ship` per vehicle class (id from the class key `ships.json` uses; `class`
    keeps it): health, the stock flight controller's figures (IFCSParams), fuel, thrusters, shield controller,
    armor signal multipliers, the stock loadout tree linking K3's items, stock paints; kind `ship_item` for
    flight blades and paints (`fits` from RequiredTags). A ship-bound part is kept when a kept vehicle carries
    it, else `internal_part` (or its vehicle's reason, or `placeholder`). The run fails on a `ships.json` key
    with no vehicle record; when `ships.json`'s `_meta.build` is another build than the one read, the
    failure says first that the input is stale: build the dashboard tables from that build first (on the ptu
    channel they are LIVE's, so the table waits for LIVE; T909). Since K4b (T884, ruling T876 section 7) a loadout item links only when
    `ship_items.left_out_reason` (imported) gives no reason, else it carries `left_out`; a maker is written and
    linked only when `places_extra.maker_reason` (imported) keeps it: a GUID, a paint's logo or a left-out maker
    gives none, the one kept maker of the same English name is linked instead, else the name alone as
    `maker_name`; `_meta.makers` counts each case. `ITEM_TYPES` is `ship_items.TABLE_OF`'s types, and every
    other extractor that writes a maker (armor, clothing, tools, fps_weapons) applies this rule through
    `ship_specs.Makers`, imported (T886). Tests `test_guide_kb_ship_specs.py` (31).
  - `armor.py` (K6, T865): every Char_Armor_* item (2,534 = 2,495 kept + 37 `no_name` + 2 `placeholder`), one
    record per item plus the map `entries` (the fold of DESIGN-CATALOG section 5 rule 3, ported from
    `gameplan.py`; 203 entries); about 50 s (the first table to ask builds the run's item index). Tests
    `test_guide_kb_armor.py` (22).
  - `clothing.py` (K6b, T869): every Char_Clothing_* item (2,074 = 1,989 kept + 75 `no_name` + 10
    `internal_part`, the Medical subtype's body models [inferred]), one record per item and one entry per
    record (no fold), armor.py's helpers imported; about 4 s once the run's item index is built. Since T879 it also
    reads Char_Accessory_Eyes (class Eyewear, 16 kept) and Char_Head_Piercings (class Piercing, 75 kept, 5
    `no_name`; many share a name, "Ball" several times): SC Guide holds everything a player can wear. Tests `test_guide_kb_clothing.py` (23).
  - `reputation.py` (K8, T861): ladders (`ladder`), organizations (`org`) and AI factions (`faction`) in
    `records`, with `loose_ranks` (named rank records no kept ladder lists, kept), `contexts` and
    `reward_sizes`; 30 of 46 ladders, 208 of 377 rank slots, 37 of 39 organizations, 42 of 60 factions kept;
    the six ladders of `dashboard/reference/briefs.json` agree (`briefs_problems`). Tests
    `test_guide_kb_reputation.py` (25).
  - `mission_extras.py` and `places_extra.py` (K9, T868): what `contracts.json` and `locations.json` lack.
    Givers (kind `giver`), events (kind `event`, named by the scenario record's own `name` field, the
    designers' text), the older mission system's entries (kind `contract`, system `broker`; 2,584 = 1,526 kept
    + 606 `not_released` + 386 `other_table` (rows of `briefs.json`) + 66 `no_name`; nearly all of the kept
    ones name a mission module not in the installed archive, so most likely retired [inferred]); makers (kind
    `maker`, the ids K3 links to; 1,024 paint-logo records `internal_part`; the rule is
    `maker_reason`, the folder `common.PAINT_LOGO_DIR`), the star map's amenities per
    `locations.json` place. Tests `test_guide_kb_mission_extras.py` (16), `test_guide_kb_places_extra.py`
    (13); their fixture adds stand-ins `tools/scguide_fixture/reference/briefs.json` and `locations.json`.
  - `tools.py`, `consumables.py`, `misc_items.py` (K7, T867): `tools` (every WeaponPersonal.Gadget, Gadget.*,
    Misc.Gadget, MobiGlas.*, RemovableChip.*, FPS_Deployable.* and Suit.ThrusterPack record, kind `gear`; a
    gadget's fire actions as `modes`, not its 800-figure weapon component; 147 records), `consumables` (Food.*,
    Drink.*, FPS_Consumable.*, Misc.Consumable, Container.Medical, kind `gear`, each content's effects per
    micro-SCU and a worked-out total; side maps `subtypes`, `consumable_types`, `med_beds`, `drug_efficacy`,
    `medical_config`; 243) and `misc_items` (Misc.Utility and Bottle.Default, kind `item`, shown under Gear;
    77). The item helpers the three share (one scan of EntityClassDefinition, the left-out rule template >
    placeholder > ai_only > no_name, the record basics, the description's Key: value blocks) are the first
    part of `tools.py`, which the other two import and name in GENERATOR_EXTRA: an edit there moves all three
    generators. About 1 s for the three once the index is built. Tests `test_guide_kb_tools.py` (19), `test_guide_kb_consumables.py`
    (12), `test_guide_kb_misc_items.py` (4), on `scguide_fixture/game/tools_consumables.json`.
  - `loot.py` (K10, T870): loot tables, loot archetypes and secondary choices (kind `loot`, under Gear), each
    named from its record's name with the prefix cut (`name_from: "record"`: the files hold no English name
    for them [inferred]); each selector's items joined through the tag tree (an item has a tag when its
    `tags` hold that tag or one below it in `Tag.children` [inferred from the data]: "Clothing" picks 0 items
    exactly and 1,939 through the tree); tags written as their path, since 70 of the 106 tag names the
    selectors use also name another tag. On 4.10.3: 54 tables, 34 archetypes, 24 secondary choices, 5,273
    item links; 31 of 373 selectors pick nothing (mission-item terms and two underbarrel sizes), counted by
    kind in `_meta.selectors`; under 1 s. What uses each loot table (which container or place) is not in
    the records it reads. An empty (null) optional-data entry is read as absent (5.0 PTU; T909). Tests
    `test_guide_kb_loot.py` (32).
  - `fps_weapons.py` (K5, T864): personal weapons, attachments and their ammo, kind `gear`; WeaponPersonal 518
    (its 44 Gadget records `other_table`: they are K7's) and WeaponAttachment 501 per Type.SubType, ammo joined
    to its weapon (`_meta.ammo_joined`, 54), not counted in the census; 582 records, about 1.0 MB, about 3 s.
    Since T886 its stock parts (magazine,
    attachments) are `links.stock_parts` (relation `gear -stock_parts-> gear`, hard). Tests
    `test_guide_kb_fps_weapons.py` (26).
  - **Each stage's tests read only that stage's own fixture file** (T871): `tools/guide_test_support.py` gives
    `stage_fixture(stage, folder, also=(), edit=None)`, `stage_doc`, `stage_source`, `source_of`, `REFERENCE`.
    `guide.py kb build --fixture` merges every `scguide_fixture/game/*.json`, so a total asserted on the whole
    folder moved each time a stage added its file (seen three times on 2026-12-15). Only K1's `test_guide_kb.py`
    runs on the whole folder, and it asserts no stage's totals; `test_guide_kb_support.py` (7) fails when a
    `test_guide_kb_*.py` names the fixture folder in code. A new stage's tests use the helper; the rule is in its
    docstring.
- **`scguide/compile.py`, `ids.py`, `sections.py`: `guide.py build` and `check`** (stage C1, T860,
  2026-12-15). `build` reads the game tables (`guide/data/game/<channel>/`), the reused tables
  (`dashboard/reference/`, `--ref`), the ref layers (`guide/data/ref/*.json`: `_meta.source`, `day`, `kind`,
  `values` by exact name) and the store (`scguide/user.py`), and writes `guide/data/app/<channel>/`:
  `<table>.rows.js`, `<table>.dNN.js`, `search.js`, `manifest.js` (last, with every file's sha256), and
  `build-status.js`; then runs `check`. Every table must be declared in `sections.TABLES`; `ids.py` maps each
  table's own keys to the id rule (one adapter per table). A declared link to no record fails the build
  (exit 2) naming the record; a join on a name that finds nothing is counted (`UNJOINED`, the manifest's
  `unjoined`). Back-links are made from every link of every table. Chunks: 2^k per table by sha256 of
  `kind:id`, under 1,900,000 written bytes. JSON only, no archive (about 1 s on 4.10.3). **No
  `dashboard/data/plan.json` unless `--plan-out` names one** (1c22034): until the cutover `gameplan.py` is its
  only writer. Exit 0, 1 (check problem or store fault), 2, 4. A build is all
  or nothing: any fault after its first write puts every app file, the status and the store's files back (exit 1).
  An unreadable or non-object table, NaN or an infinity in any input, or a new table's key outside the id rule fails
  it (exit 2). Strings with game markup are made plain (line breaks kept). `check` names any `.js` no manifest
  names (T877, after review T873). Relations are declared in `sections.RELATIONS` (ruling T876,
  `.claude/scbot/notes/T876/RULING.md`, keyed by source kind, relation and target kind, each with its back name,
  labels, and hard or soft with a ceiling): an undeclared one, a hard link to nothing, or a soft relation past its
  ceiling (counted from 50 links) fails the build; a soft miss stays on the record as `unlinked` words, counted in
  the manifest's `relations`. `EXTENDS` is a list (table, part, kind, base, what to do without one): a
  `ship_specs` ship merges into its `ships` record, 17 spec-only classes become ship records, and `_variant` takes
  the spec's mark first. Search is `search.NN.js` parts of at most 1,000,000 bytes (T882). **On the real 4.10.3 tables `build` and
  `check` exit 0 with nothing patched** (T886, Dec 15: 77 files, 56.6 MB, 5.3 s; search in two parts). Tests: `python -m unittest discover -s tools -p
  "test_guide_compile.py"` (73; 14 in `FixRoundT873`, the ruling's 18 cases and 4 more in `RulingT876`) on
  `scguide_fixture/compile/` (made by `.claude/scbot/notes/T882/make_fixture.py`)
  and J1's fixture store.
- **`scguide/display_core.py` and `display_items.py`: the pages of the other 12 tables** (C3 part A, second half, T891 and
  T892, Dec 15): blueprints, ores, ships, contracts, locations (core) and ship_components, ship_weapons, fps_weapons,
  armor, clothing, tools, consumables (items), each declared with `display.decl` and custom blocks registered in
  display's `CUSTOM`; `display.PENDING` is empty, and the R-C8 census passes on the real 4.10.3 tables (82 MB of app
  data). A heading's noun is `display.noun_of` (a contracts contract is a Contract). Tests: `test_guide_display_core.py`
  (14), `test_guide_display_items.py` (13; `RealTables` reads `GUIDE_REAL_GAME` or `guide/data/game/live`, else skips).
- **Since review T897's fix round (T899):** no custom block claims a subtree (`.**`): `display.label_faults` makes
  one a census fault, as it does a blank label or caption and a label repeated in a group; `*` in a path never
  matches a list step. The generic item blocks' keys are listed in `display_items.py` (`*_KEYS`), so a key a patch
  adds fails the build until it is listed. A loadout tree node is `[depth, port, item, size, type]` with a head
  (size from the linked record); the source block carries a `mark` (game, ref, seen or user). `test_guide_display_core.py`
  24 (10 in `FixRoundT899`); `test_guide_compile.py`'s small chunk limit is 2,600.
- **`scguide/changes_app.py`: the Changes files** (stage C3 part B, T889, 2026-12-15; R-C9). The compile calls
  `files(data_dir, channel, index) -> ({file: bytes}, manifest entry or None)`: the newest diff that ends in the
  channel (live: `diff.latest_live`; ptu: the newest live-to-ptu folder) made into `changes.js` (from, to,
  `renames`, `touches` or null with no store and in ptu, `tables` with label, the four counts, `chunks` and
  `side`) and `changes.dNN.js` (the four lists per table, a table too big for one chunk split under its own
  name). Pure: reads the changes folder, writes nothing. A field is worded by the display label where
  `declared_label()` finds one in `display.py`'s declarations (head facts and stats figures, `[...]` read as
  `[]`), else by its path; directions are diff.py's alone. Every map of records is listed (armor's entries,
  places_extra's places), so a table's counts can be larger than the manifest's. Tests: `python -B -m unittest
  discover -s tools -p "test_guide_changes_app.py"` (24); 23 of 23 hand mutations caught.
- **`scguide/user.py`, `text.py`, `dashplan.py`: SC Guide's store** (stage J1, T857, with the fix round T872 after
  review T866; plan `.claude/scbot/notes/T854/PLAN.md` 4.5 and 4.10). The store is `guide/data/user/`
  (git-ignored): `state.json` (schema 2; `SHAPES` in user.py is its whole shape), `journal/<yyyy>/<yyyy-mm-dd>.json`,
  `plans/<id>.json`, `notes/<topic>.json`, `img/`. `user.build(Paths(...), ids)` reads each store file once and
  checks it all first (a lone surrogate, NaN, a key twice, an unknown file, a link to no record: each a fault
  named by file and field); on any fault it writes nothing but the status file. Else it works out every change
  and makes them all or none, in order: the zip of exactly the bytes it read into `guide/data/user-history/`
  (when the store changed; all of 30 days kept, then the newest of each week, pruned after the writes), the app
  files (`user.js`, `journal.<yyyy-mm>.js`, `plans.js`, `notes.js` in `guide/data/app/live/`), the plan when
  `plan_out` is given, and the status file last; a file held past about 2 s puts back what was written, byte
  for byte, and exits 1 with a `WRITE` line. `user.check` changes nothing. A time is only
  `2027-01-10T10:20:00-08:00` (an offset, no `Z`, no fraction). Texts: `**bold**`, `{kind: detail}`,
  `[[kind:id|words]]`, backslash escapes, typed blocks; no HTML; the dashboard-bound fields are plain text.
  `ids` is a mapping `kind:id` -> name (C1's ids index, matched exactly). `dashplan` ports `gameplan.py`'s plan
  writer; R-D1 is `DashPlanEqualsGameplan` in `test_guide_user.py`, which imports `gameplan.py` and goes at the
  cutover. An entry may carry `time_note` (plain, at most 60 characters) and a standing an `org` link; two
  standings may share a ladder with different orgs (T878). A rejected entry's `giver` links to a giver or an org, and a
  blueprint's `from` to a contract, giver, event or org (T881). Tests: `python -m unittest discover -s tools -p
  "test_guide_user.py"` (59, about 3 s) on the invented `scguide_fixture/user/`, `user_ids.json`,
  `user_schema1/`; the fixture generator is in the T857 notes.
- **`scguide/migrate.py`: moving the game plan into the store** (stage J2, T875; plan section 5.1). `python -m
  scguide.migrate --state S --page P --out EMPTY [--ref] [--game] [--blueprints] [--moves] [--img-root]`, run from
  `tools/` (`guide.py user migrate` once wired), moves the schema-1 `gameplan/data/state.json` and the page's
  journal into a schema-2 store in an empty folder (it refuses one that has files), with `migrate-report.json`
  beside it. A name is linked only when exactly one record matches; R-M3 stops the run when a value is neither
  carried nor reported; R-M1 exits 1 on any journal entry whose words differ before and after. Run it only on
  copies until the cutover. `--names FILE` (`{kind: {name as written: kind:id}}`, every address checked: one
  that is missing or of the wrong kind stops the run, exit 2) is used before the exactly-one-match rule;
  `--game` reads K8 `reputation` and K9 `mission_extras`; a standing gets its `org` (exactly one org of that
  name) and its ladder through the org's reputation context (the one ladder with a rank of the target's name);
  a blueprint's `from` also resolves "<giver>, <title>" (one giver, one contract of that title and giver), else, and for a rejected name no giver has, the one org of that
  name, the map's org section read first (T881);
  `<time>` words go to an entry's `time_note` (T878). Tests: `python -B -m unittest discover -s tools -p
  "test_guide_migrate.py"` (32) on the invented `scguide_fixture/migrate/`.
- **`scguide/diff.py`, `patch.py`, `ref.py`, `relink.py`: patch day** (stage C2, T874; plan 4.7 to 4.9). `guide.py kb
  diff [--from live|prev|ptu] [--to live|ptu] [--only t] [--report]` matches records by guid, then by key: added,
  removed, renamed (by guid only, never by name), changed per field at any depth (`stats.damage.physical`,
  `ports[optic].size`) with each number's change and percent; "buff" / "nerf" only where `diff.DIRECTIONS` declares
  a field's direction (each with its source; T880 declared fps_weapons, armor, clothing, tools,
  consumables, mission_extras and reputation reward sizes, each sign from the records or the game's own card and
  description text; a field whose sign is not settled stays up / down), else up / down.
  A diff ending in live also diffs the dashboard's tracked tables (`git show HEAD` against the disk; needs a git
  checkout). It writes `summary.json` (with `renames` and "touches you", the store links a change reaches) and
  `report.md` under `guide/data/changes/<from>__<to>/`. `kb build` copies a live table of another build to
  `game/prev/` before writing it. `--channel ptu` writes only `game/ptu/` and `app/ptu/` and builds with no store
  (R-T1, R-T2). `guide.py patch [--from N] [--online]` runs root `CLAUDE.md` section 7's commands as child processes
  in order, one line each, stops at the first failure with its output (step 1, `gamedata.py check`, only
  reported), exits 3 while the game runs, and lists the files git reports changed. `ref fetch uex-items` saves
  UEX's `items_prices_all` (no token needed on 2026-12-15 [ref]; their API page allows use in any project; kept
  git-ignored) as `guide/data/ref/uex_items.<kind>.json` layers. `user relink` rewrites only the store links a
  live diff's rename map names, imports user.py and text.py, and refuses a diff that ends in ptu. Everything `guide.py`
  prints is UTF-8, errors replaced (`printable_stdout`, T909: a redirected stdout on Windows is cp1252). Tests:
  `python -B -m unittest discover -s tools -p "test_guide_patch.py"` (33, with fakes for every child command) on
  `scguide_fixture/patch/`. `guide.py user migrate ...` hands its line to `scguide/migrate.py` (J2).

- **`scguide/display.py`: what the app shows of each record** (plan T854 stage C3 part A, T888, 2026-12-15; shapes in
  `.claude/scbot/notes/T885/briefs/DATA.md` section 6). `guide.py build` calls it from `compile.compile_game`: the
  census (R-C8: every key path of a declared table's records is shown by a block, consumed, or hidden with a reason of
  five words or more, else the build fails naming the table, the kind and the path), `_cat` (and `_base` where a table
  has `entries`) appended to every rows file's columns, a `page` of blocks in every detail, and `display` in the
  manifest (categories per section, nouns, `facet_labels` naming makers by their code: the choice of C3 step 2).
  Declarations are `DECL` lines per (table, kind) in the module (its docstring has the small language); categories
  `CATEGORY`, `WORDS`, `KIND_WORDS`. **`PENDING`** names the tables not yet declared against the installed build:
  their census is skipped and their page is the generic one, and `build` prints a `DISPLAY` line naming them; the
  stage is done when it is empty. `compile.changes_module()` is part B's hook (`scguide/changes_app.py`; absent,
  `changes` is null). Tests: `python -m unittest discover -s tools -p "test_guide_display.py"` (18) on the compile
  fixture; `test_guide_compile.py`'s small chunk limit is 2,400 since C3 (pages make details larger).

## Where the detail lives

- Card generator internals and layout knobs: [`../CLAUDE.md` §8](../CLAUDE.md).
- Catalog refresh and why the source changed from starbinder to the game files: [`../CLAUDE.md` §7](../CLAUDE.md).
- Actionmap correctness and the two-step check workflow: [`../CLAUDE.md` §10](../CLAUDE.md).
