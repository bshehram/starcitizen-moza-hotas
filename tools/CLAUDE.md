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
  - Finds `Data.p4k` by the one rule of the tools here (*Where the game is*, before `guide.py`'s entry).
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
  (32 tests, about 2 s; the keyboard slot's 4 in `KeyboardSlot` since 2026-12-19; 14 since T493, the gamepad slot's 7 in `GamepadSlot` since T790 B1 and its fix round T806, a gamepad clear held with a mode among them, and the emptied slot's 7 in `ClearHeldAsAnEmptySlot` since T851, four of which fail on the script of `bd07f02` and 6 of 6 hand mutations of the rule caught: invented profiles and exports in a temporary folder, never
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
  stage P). Its users: `regen_cards.render_png`, the Guide's app tests (`tools/guide_app_support.py`),
  and the dashboard's test browsers (`test_page_browser.Edge`). Tests: `python tools/test_headless.py` (the helper, no real browser) and
  `python tools/test_headless_scan.py` (no tracked `.py` file but the helper and `test_*.py` holds
  `--headless`, nor `--user-data-dir` outside those and `dashboard/scdash/window.py`; and
  `render_png` goes through `headless.run`). A test that drives the helper with a stand-in patches
  `headless.ACCOUNT_READER` (count 0), points `SCDASH_TESTBROWSER_STATE` at a temp folder and sets
  `headless.CANARY_S` to 0, so the real account and state folder are never touched.
- **`trade.py` and `sctrade/`: trade prices and routes from open community data** (plan T931,
  `.claude/scbot/notes/T931/PLAN.md`, the user's ask of 2026-12-16; built as T932 stage A, T933 stage
  B, T934 stage C; SC CargoDeck's route finder, checked row by row, and the leading scan: plan T938,
  `.claude/scbot/notes/T938/PLAN.md`, built as T939, T940 and T941 on 2026-12-17). For a session asked "prices at a place", "who buys or sells a commodity best",
  "a good route for this ship". Standard library only; the package's docstrings are the reference.
  - **Nine commands:** `prices <place> [--commodity C] [--all]`; `find <commodity> (--buy | --sell)
    [--system S] [--near PLACE] [--top N] [--unconfirmed]`; `routes --ship SHIP [--from PLACE | --no-start] [--scu N]
    [--max-box N] [--qt-speed MM_S] [--budget AUEC | --local-budget AUEC] [--systems a,b|all] [--legs 1|2|both]
    [--sort hour|profit] [--top N] [--illegal] [--any-stock] [--unconfirmed] [--auto-load]
    [--stations-only] [--no-cd | --cd-file FILE]` (`--ship`, since T950, in this order: a class key of
    `dashboard/reference/ships.json` (`DRAK_Golem_OX`, letter case aside), its maker and model as that table writes
    them (`Drake Golem OX`, what SC Dashboard's trade desk sends), R-N5 over sc-trade.tools' ships and the store's
    as before (`ox`, `golem ox`), then a model name of that table (`Avenger Titan`); the first, second and fourth only
    whole, never a prefix or a part, and two ships (two makers' `Blade`) exit 2 with both names; `Dataset.ship`'s
    docstring has the rule, `test_trade_core.ShipWholeNames` the tests; SC CargoDeck's ranking first, checked row by row, below; then the
    reader's own one-leg routes and two-leg circuits, by profit an hour; `--auto-load` keeps only terminals UEX
    marks auto-loading, at both ends, and `--stations-only` leaves outposts out, plan T938 R-A; the
    ship's cargo from the game's `dashboard/reference/ships.json`, its drive's speed from the store's
    fitted drive and `guide/data/game/live/ship_components.json`, its start from the store, each
    unknown shown as `?` and never a default; `--no-start`, plan T943 R-T4, ranks with no known start: exit 2 with
    `--from`, the store's place not read, `start` null, no row counting a trip to its first terminal, `+start`
    and `to start` printed `?`, `From: ? (--no-start)`, and `--systems` all systems unless given);
    `market [--systems a,b|all] [--auto-load] [--stations-only] [--illegal] [--unconfirmed] [--min-change PCT]
    [--top N]` (below); `sell --hold NAME=SCU [--hold ...] [--ship SHIP] [--from PLACE | --no-start] [--systems a,b|all]
    [--auto-load] [--stations-only] [--illegal] [--unconfirmed] [--top N] [--no-cd | --cd-file FILE ...]` (below);
    `margins [--system S] [--sort scu|pct] [--top N] [--auto-load] [--stations-only] [--illegal] [--unconfirmed]
    [--any-stock] [--no-cd | --cd-file FILE ...]` (below); `list (places | commodities | ships)`; `status` (each
    cache file's age, each source's counts and left-out reasons, the names one source gives alone, the
    time model); `refresh [--full]`. Every command takes `--json` (one object, R-O4), `--offline` (no
    socket), `--refresh` (the three price files treated as expired), `--max-age-days N` (30),
    `--show-left-out`, `--cache DIR`, `--now ISO`, `--game-dir DIR`, `--store FILE`.
  - **Three sources**, each figure labeled with its source and age: `SCTT`, sc-trade.tools' open
    crowd-sourced listings (raw player reports, all pages) and its open lists of places, shops,
    commodities and ships (the largest box); `UEX`, UEX's open API (its price table, the commodities
    with the legality and volatility flags, the terminals with auto-load and the largest box); `CD`,
    SC CargoDeck's open `/api/reports` (fresh player reports; its players' names, `id`, `by`, `user`,
    are dropped as the answer is parsed and never cached or printed). A report that names a place and no
    shop (SCTT's, CD's) is filed at the place's shop UEX has that commodity and side at (the nearest UEX
    price when several do), and a one-segment SCTT place takes its system from the site's own place list.
    **The misread filter** (review T935's amendments): a price outside 0.5 to 1.5 x UEX's average for the
    commodity and side is left out (`band`), unless another report at the same terminal, from another
    source or from the same one 24 hours or more apart, agrees within 10 % (then it is kept, flagged
    `off average`); a price that is another report's price at the terminal with a digit read in front
    (45,600 beside 5,600), or above the band with the rest inside it, is left out first (`digit`); and as
    before a commodity UEX marks not traded (`not_traded`) and a whole box's price (`box_price`). **The
    figure** is the newest passing report that another source backs (UEX's own, or one of another source
    within 10 %; one source's reports never back each other; a CargoDeck scan at most 72 hours old, newer than
    every other source's report there and within 25 % of the newest of them, leads unbacked, flagged `one scan`:
    plan T938 R-X, the user's answer of 2026-12-17, and `status` counts them); when none is backed, the newest, flagged
    `unconfirmed`, and a newer report passed over shows in "other sources" as `SCTT 9,400? 5h`. **By the
    user's choice of Dec 16**, `routes` and `find` leave `unconfirmed` figures out by default and count
    them under the table ("N on unconfirmed prices (--unconfirmed)", "N unconfirmed prices left out
    (--unconfirmed)"); `--unconfirmed` lists them, flagged; `prices` always lists them with
    `[unconfirmed]`. Age never hides a figure (`stale` is a flag). A UEX sell row's demand of 0 is
    unknown (`room ?`). Times are local in the tables, UTC in `--json` and the cache.
  - **The cache** is `guide/data/ref/trade/` (git-ignored), nine files `{"_meta", "data"}` written
    through a temporary file and a rename: the listings expire after 60 minutes, UEX's prices after 15 and
    CargoDeck's reports after 5 (plan T938 R-H1, since 2026-12-17; until then 60 and 15; kept 30 days, merged), the
    six lists after 7 days. A tenth file, `cd_routes.json`, holds CargoDeck's route-finder answers (and an eleventh, `cd_prices.json`,
    `sell`'s `get_commodity_prices` answers, kept the same way and read back through `cargodeck.parse_saved_prices`): parsed rows
    only, newest first, at most 20 entries, none older than a day, each read back through the same check and
    cleaning as a fresh answer (`cargodeck.parse_saved`, review T942 F5): an entry that fails it is no saved
    answer, the result's `note` says so, and the next write leaves it out. A command first
    fetches what has expired (`sctrade/fetch.py`, the only module that imports a network module), unless
    `--offline`. The listings sync: a full fetch (every page, de-duplicated) with no cache, with
    `refresh --full`, every 7 days, when the server's total fell or ran ahead of the cache; else a short
    one (page 0, then every page since the last fetch's start minus 24 hours). About 77 requests and 90
    seconds for a full refresh, about 4 to 6 for a short one.
  - **Politeness, enforced in `fetch.py`:** only the ten URLs of its allowlist, each with its one method (host and
    exact path; query keys `page` and `submitedAtOrAfter` on the listings only; the tenth,
    `https://sccargodeck.com/mcp`, POST only, no query), refused before any socket; on the nine GETs exactly two headers, `User-Agent: Mozilla/5.0 (compatible; sc-trade-reader/1.0)` and `Accept:
    application/json`; no redirect followed, no cookie kept; one request at a time, 1.1 s at least
    between starts, 60 s timeout; 429, 5xx and network errors retried twice (15 s, 30 s, or a numeric
    `Retry-After` up to 120 s); never the same file again within 10 minutes of its last fetch (5 for `cd_reports.json`, R-H1), even with
    `--refresh` or `--full`; a `fetch.lock` younger than 5 minutes means another run is fetching, and
    this one answers from the cache. Each request is logged on stderr (local time, method, URL, status, bytes).
    **The one POST** (plan T938 R-K): `cargodeck.request_body` is its only builder, a JSON-RPC `tools/call` of
    `find_trade_routes` with eight checked arguments (`ship` or `scu`, `budget`, `system`, `auto_load_only`,
    `stations_only`, `include_illegal`, `sort_by`, `limit` 20); `margins` asks the same tool through a second
    builder, `cargodeck.margin_body` over `check_margin_args` (plan T998 M-T4): exactly `scu` 100 and `budget`
    `NO_BUDGET` (two constants), `system` or `from_system` and `to_system`, the three booleans, `sort_by`
    `margin_per_scu` or `roi`, `limit` 20, chosen by `cargodeck.body_for` by its sort (`check_args` is not
    widened); no `initialize`, no session, nothing of the user but a `--budget` they typed themselves. **The live balance never goes** (plan T1000 stage T1, the user's yes of Dec 18; CIG's licence section 5 keeps telemetry on the player's PC): SC Dashboard's trade desk passes the balance it read from the game's stream as `routes --local-budget N`, which caps the reader's own loads as `--budget` does, sends CargoDeck `NO_BUDGET` (the same body as with no budget), and cuts CargoDeck's rows to N on this PC (`cargodeck.apply_budget`, below). `--budget` and `--local-budget` are one or the other (exit 2 for both), and `--local-budget` below 1 exits 2;
    three headers (`User-Agent`, `Accept: application/json, text/event-stream`, `Content-Type:
    application/json`); 20 s timeout; at most two POSTs a command in all (`fetch.CD_MAX_POSTS`, review T942 F4,
    the lead's ruling): the ask and one retry, either 5 s after a network error or a 5xx (none on a 429) or by
    cargo size when CargoDeck does not know the ship, whichever comes first (a ship not known after the retry was
    spent fails with a note saying so); the same arguments never asked again within 5 minutes, whatever
    `--refresh` says; the answer checked before use (`cargodeck.parse_answer`: 1 MB at most, each string cleaned
    and cut to 60 characters, 20 rows, unknown keys and every `url` dropped, each number an int within
    `NUMBER_MAX` or a finite float and inside its field's `cargodeck.RANGES` (review T942 F2, F3: an int of 310
    digits once raised out of `routes`); a changed shape is `shape changed: <key>` and is not cached). The POST is
    stamped on the command's one clock (`fetch._ANCHOR`, review T942 F1): its log line, `asked_utc` and the
    5-minute window use the time the request started, not the command's start.
  - **Never, and why:** sc-trade.tools' route finder, best-buyer tool, itinerary, circuits, transaction
    lists and reports (`/api/tools/*`, the `transactions` and `reports` endpoints) need a token the site
    licenses; its free pages make one in the browser from a key in their script. The tool never calls
    them, never sends, makes or stores a token of any kind, never calls the site's server-time endpoint
    and never drives a browser at its pages (no headless Edge: that would be reading the licensed part
    by machine), and nothing of CargoDeck's but `/api/reports` and the `tools/call` of its two tools to `/mcp`. An open endpoint that answers
    400, 401 or 403 stops its source with `closed (R-P4)`: do not change the tool to get past it. The
    site's terms forbid republishing or reproducing its material, so no real copy of any source's data
    goes in a tracked file: `trade_fixture/`, the tests and every example in the docs use invented
    figures (real names of places, commodities and ships are facts of the game); real copies live only
    in the git-ignored cache.
  - **SC CargoDeck's route finder leads `routes`** (plan T938; the user's word of 2026-12-17: CargoDeck's MCP
    server is their primary trade source, with the reader's own figures the check and the fallback). `routes`
    asks `find_trade_routes` once (`fetch.ask_cargodeck`) and prints its rows first, in CargoDeck's order
    (`sctrade/render_cd.py`), each checked against the reader's own data (`sctrade/cdcheck.py`, R-V1 to R-V4):
    each end matched by its normalized name inside its system and the alias table (never a prefix or the
    nearest name: no match is `not in our data`; a city's shop by R-N1a); an age per end from the newest
    passing report within 2 % of CargoDeck's price (its stated source first, `?` when none); a verdict, the
    first of `unknown`, `differs` (with ours), `unconfirmed`, `no stock`, `ok`; then the notes `one scan`,
    `stale`, `sources differ`, `auto-load ? (UEX: no)`, `legality ?`, `load > demand`, in that order.
    `Best confirmed: #N (buy 5d, sell 16h)` is the first `ok` row, with its two ages in the words of its `age b/s`
    cell (`--json`: `best_confirmed_age_h`). No row is hidden or moved for its verdict; a row outside
    `--systems` is counted, not shown. CargoDeck's `net`, `min` and `aUEC/h` are printed as given, `[ref CD]`,
    never recomputed, but with `--local-budget N` (plan T1000 T1): each row's load is cut to `floor(N / buy price)` SCU
    (`routes.py`'s rule), a row N cannot buy one SCU of is left out and counted, a cut row's net is CargoDeck's less
    the margin of the SCU not bought plus their share of its fees (taken to go with the load, plan T938 G2
    [inferred]; the fuel stays whole) and its aUEC/h that net over CargoDeck's minutes (kept, for its own load
    [verify]), and when a row was cut the rows are ranked again by `--sort`, ties in CargoDeck's order; `--json`
    rows gain `cd_rank` and `capped` (CargoDeck's own figures, or null), the object `local_budget` ({"budget",
    "capped", "left_out"}); the text gains a `CD#` column, `*` on the figures worked out here, a line saying what N
    did and a footer for `*`. Tests: `test_trade_cd.ApplyBudget`, `LocalBudget`. `+start` is the reader's own estimate [assumed]. The reader's own tables follow, byte for
    byte what `--no-cd` prints. When the route finder does not answer, the first line is `WARNING:
    CargoDeck's route finder did not answer (<reason>); the ranking below is the reader's own` and the exit
    code is 4; with `--offline` and nothing cached the line is `CargoDeck's ranking: not asked (--offline,
    nothing cached for these options)` and the exit code is unchanged. `--offline` uses a cached answer of
    any age (the bracket gives its age), `--no-cd` leaves CargoDeck out, `--cd-file FILE` reads a saved
    answer: none of the three sends a POST. `--json` gains the key `cargodeck`; `status` prints `CargoDeck's
    route finder: last asked <time>, fresh` (under 5 minutes: used without asking) or `expired`, the patch and
    the answers cached, or `never asked`, and its `--json` has `cd_route_finder` and `figures_one_scan`.
    Claude's sessions also call `sc-cargodeck` directly (`prompts/CLAUDE.md` says how it is registered), for
    what the command does not cover. Before the leading scan (R-X) the reader kept UEX's older figure beside a
    fresh CargoDeck scan that no other source backed within 10 % (the one-source rule, R-M5), and so once
    priced a Pyro run lower than CargoDeck did [seen, 2026-12-17, 7:16 AM; plan T938 found it].
  - **`sell`** (plan T964 H-T1 to H-T9, `.claude/scbot/notes/T964/PLAN.md` sections 4 and 13, built as T966 on
    2026-12-17, H-T9 as T973 the same evening; `sctrade/sell.py`, whose docstring has the rule, and `render_sell.py`): where a load already aboard
    sells. **A second CargoDeck tool, and why:** the route finder plans a new purchase from a buy terminal's stock
    and cannot carry a load that is aboard (plan F10, D5), so `sell` asks `get_commodity_prices` (`cargodeck.PRICES_TOOL`;
    `cargodeck.TOOLS` holds the only two names ever sent), once a commodity, through the same allowed POST
    (`fetch.ask_prices`, `cargodeck.prices_body`). **What the request carries:** exactly `commodity` (the reader's own
    name of it), `auto_load_only` and `limit` 20; never the amount, the price paid, the ship, the place or a budget
    (the user's yes of Dec 17 to sending the name, plan Q3). The same arguments not asked again within 5 minutes,
    none with `--offline` (a saved answer of any age, else `not asked`), at most two POSTs a commodity (the ask and
    one retry), so six for three holds. CargoDeck's rows keep its order; a row is left out only by the filters, each
    counted in `cargodeck.left_out` (`outside_systems`, `unknown_place`: a station the reader cannot match, plan D6;
    `illegal`, `unknown_legality`, `manual_load`, `not_station`); each kept row has `cdcheck`'s sell-end verdict,
    its `origins` (`UEX`, `SCTT`, `scan`: CargoDeck's player scans; a CargoDeck row whose source is "UEX" is origin
    `UEX` and adds nothing beside UEX's own report, P15), the note `one source` with one origin, `age_h` the newest
    among them; `best_confirmed` the first `ok` row with two origins, `best_single` the first `ok` row (H-T8).
    **`stock`** (H-T9, on every row, after `origins`): the stock level the terminal had when the price was read, from
    the newest report that states one among the reports `origins` counted for the row (smallest `age_h`, on a tie
    `UEX`, `SCTT`, `scan`), `{"level": 1 to 7, "name": sources.LEVEL_NAMES[level], "src": that report's origin,
    "age_h": its age}`; a newer counted report with no level does not hide an older one with a level; only a whole
    number 1 to 7 is a level (UEX's `status_sell`, sc-trade.tools' saturation, a CargoDeck scan's `status`); null
    when no counted report states one, never a default and never a level from a report at another price or
    terminal; CargoDeck's own `get_commodity_prices` row states none. It is handed on only (plan D18: an old price
    read at an empty terminal is that terminal's top price, which the dashboard words): no rank, verdict, note,
    `origins`, `age_h` or `best_*` reads it. The text prints it in CargoDeck's check column after the age ("ok,
    UEX + scan, 11h, empty 12h"), nothing when null; the reader's own table does not print it. The
    reader's own sell figures follow (its `rows`, the same filters plus `--unconfirmed`, counted in the hold's
    `left_out`). `demand` null for 0; `takes` the smaller of the SCU and a known demand; `fetch` = `takes` x price,
    before the kiosk's loading and unloading fees (charged on the buy and the sale, [told] Dec 17; the game's files state it (GlobalShopCommodityParams [game]), and `sctrade/fees.py` (T1079, Dec 19) makes the
    estimate: the fewest boxes the commodity, the ship and both terminals take, the base once an end, nothing for an
    end loaded by hand; that the figures add up is inferred, and the one trade of Dec 17 took more at the buy and none seen at the sale (`fees.py`'s docstring). `routes` shows it beside the profit, never inside it;
    `sell` and `fetch` still count none); `minutes` the reader's estimate to the terminal plus its unloading (`routes.handle_min`),
    null with `--no-start` or no `--ship`; `jumps` null with no start. Exit 2 for a bad `--hold` (NAME=SCU, SCU above
    0, at most 100,000, two decimals), a fourth one, a commodity given twice or not known, `--no-start` with `--from`,
    `--top` below 1, no start known; 4 when CargoDeck did not answer for a hold (the first line `WARNING: CargoDeck did
    not answer for <commodity> (<reason>)`, the reader's rows still printed). The fixture's answer is the invented
    `trade_fixture/cd_mcp/prices_laranite.json`; `expected/sell.json` and `sell.txt` are the output byte for byte
    (`python tools/test_trade_sell.py --write` writes them again after a deliberate change). H-T9's tests are
    `test_trade_sell.Stock` (10, on the fixture's reports with levels patched or added in memory: the fixture
    files are unchanged, so every row of the pinned output has a level); 23 of 23 hand mutations of its rule
    caught (`.claude/scbot/notes/T973/mutate.py`).
  - **`margins`** (plan T998 M-T1 to M-T10, `.claude/scbot/notes/T998/PLAN.md` sections 3 and 4, built as T1013
    on 2026-12-18; `sctrade/margins.py`, whose docstring has the rule, and `render_margins.py`): with no ship, start,
    budget or hold, the best margins (sell less buy a SCU, before fees; `margin_pct` over the buy price) inside
    `--system` (`within`) and from it to the reader's other systems (`out`), or, without `--system`, inside one
    system and between systems (anywhere mode, `system` null); one row a trade (commodity, buy terminal), its best
    buyer the row and `more_buyers` the others; by `margin` (`--sort scu`, the default, the user's answer of Dec 18)
    or `margin_pct` (`pct`), ties by the sell terminal's name for a trade's best leg and by commodity, then buy
    terminal name for the order; `--top` (3) cuts, `totals` count before it. **The reader ranks; CargoDeck
    cross-checks** (the user's answer of Dec 18, for this list only): the legs pass `routes`' own functions in
    M-T2's order, each left-out leg counted once (`illegal`, `unknown_legality`, `unconfirmed`, `no_stock`,
    `manual_load`, `not_station`). CargoDeck's route finder is asked for its margin order (`fetch.ask_margins`,
    the same path, cache and 5-minute rule as `routes`' ask, at most two POSTs an ask): with `--system S` one ask
    `system: S` and one `from_system: S, to_system: X` for each other system of `cargodeck.SYSTEMS`, in anywhere
    mode one `system: "All"`; a system CargoDeck does not know is `not asked`. **What a press sends:** the name of
    a star system and nothing else of the user's (the user's yes of Dec 18; never the balance, plan T1000 T1).
    Each answered ask is labeled by `cdcheck.check` unchanged; a shown row's `cd` is CargoDeck's row for the same
    leg (`rank`, `agrees`, `fee_per_scu`), and `above` names every CargoDeck row (one a leg) that out-ranks the last
    shown row and is not shown, with its `why` (`unknown`, `differs`, `unconfirmed`, `no stock`, `not station`,
    `manual load`, `illegal`, `legality ?`, `no margin`, else `not ranked` with `detail` "ours #N" when the reader
    ranks the trade lower: a CargoDeck row within 2 % at each end can out-rank by margin a leg the reader ranks
    below the cut), at most 5, `above_more` the rest. `via` the gateways by the fewest jumps (`routes.system_path`),
    `[]` inside one system, null with no path. `--json`: M-T8's object (`command`, `generated_utc`, `system`,
    `options`, `divisions` with `key`, `from`, `to`, `rows`, `totals`, `left_out`, `cargodeck`; `sources`,
    `warnings`); an end has a `find --json` row's keys plus `body`, `origins` and `stock` (`sell.origins`,
    `sell.stock`, either side). The footer: "A margin is sell less buy a SCU, before kiosk fees [CargoDeck's
    estimate: about N a SCU for both ends, ref CD]. ..." (N the mean of the shown rows' `fee_per_scu`). Exit 2 for
    an unknown `--system` ("unknown system S"), `--top` below 1, more `--cd-file` than asks (`--cd-file` once an
    ask, in the asks' order); 4 when an ask that was due got no answer (first line `WARNING: CargoDeck did not
    answer for <In S | S to X | every system> (<reason>); that list is not cross-checked`). The fixture's answers
    are the invented `trade_fixture/cd_mcp/margins_within.json`, `margins_out_pyro.json`, `margins_out_nyx.json`
    (written by `.claude/scbot/notes/T1013/make_cd.py`); `expected/margins.json` and `margins.txt` the output byte
    for byte (`python tools/test_trade_margins.py --write`). SC Dashboard's trade desk runs it (plan T998 MG2).
  - **`market`** (plan T943 R-T1 to R-T3, `.claude/scbot/notes/T943/PLAN.md` 4.2, built as T945 on 2026-12-17;
    `sctrade/market.py`, whose docstring has the rule): per commodity, among its sell figures (what a terminal
    pays) in `--systems` (default all) that pass the filters, through the very functions `routes` uses
    (`routes.legality`, `confirmed_ok`, `auto_load_end`, `station_end`: one rule, not a copy), the terminal with
    the highest figure; its average is `price_sell_avg` of UEX's newest sell row for that terminal and commodity
    (kept on every UEX report by `sources.uex_reports`, R-T3; nothing new is fetched); `change_pct` = (price -
    average) / average x 100 to one decimal. No average at the best terminal (absent, not a number, 0): the
    commodity is left out and counted (`no_average`), never another terminal's average; a rounded change smaller
    than `--min-change` (default 2; 2.0 is kept) is left out as `flat`. Order: the size of the change, then the
    name; `--top` (10) cuts, `totals.listed` counts before the cut. `--json`: `command`, `generated_utc`,
    `options`, `rows` (the place keys of a `find --json` row, `terminal` its name, plus `average`, `average_src`,
    `change_pct`, `auto_load`), `totals`, `left_out` (`flat`, `no_average`, and per figure `unconfirmed`,
    `manual_load`, `not_station`, per commodity `illegal`, `unknown_legality`), `sources`, `warnings`; no `args`.
    The text's footer: "The average is UEX's own for that terminal [ref UEX]; its window is not stated." The
    fixture's UEX rows carry invented averages (`.claude/scbot/notes/T945/add_avg.py`). Exit codes as `find`'s;
    `--min-change` below 0 or not finite and `--top` below 1 exit 2. SC Dashboard's trade desk runs it (plan T943).
  - **Exit codes:** 0 answered from data within its expiry; 2 bad arguments, or a name that did not
    resolve (the candidates listed, never a pick), or `routes` without a known cargo size (`--scu`) or
    start (`--from`); 3 no usable data (a needed source has no cache and could not be fetched: the line
    names it, the URL and the reason, `network`, `HTTP <n>`, `closed (R-P4)`, `shape changed: <key>` or
    `another run is fetching`); 4 answered with a source that failed: an expired cache because a refresh
    failed (or `--offline`), or (`routes`) CargoDeck's route finder not answering; the first line `WARNING: <source> could not be refreshed (<reason>); its data is <age>
    old`. A failed answer never replaces a cache file (R-F7), and one source failing never stops the
    others.
  - **The time model is assumed:** a route's minutes are straight lines between the game's positions
    (`dashboard/reference/locations.json`), quantum at the drive's top speed, and fixed minutes per stop,
    jump and load (`TIME_MODEL`, printed by `status` and in `--json`, marked `[assumed]`), never timed in
    flight. Prices are players' reports, as old as the report: the kiosk has the last word on stock.
  - **Tests:** `python -B -m unittest discover -s tools -p "test_trade*.py"` (under 30 s): `test_trade_core.py`
    (stage A, on the invented `trade_fixture/`, whose `expected/` files are the commands' output byte for
    byte), `test_trade_routes.py` (stage B), `test_trade_fetch.py` (stage C: a fake opener records every
    request and answers from an invented server, with a fake sleep and clock; `socket.socket` and the real
    opener fail the test if reached), `test_trade_cd.py` (plan T938: the POST, its fence and answer check, the
    checked table, the wiring, the `status` line and R-H1's times, on the fixture and the invented answers in
    `trade_fixture/cd_mcp/`; review T942's fix round in `FixRoundT942` and `WiringT942`, each test failing on
    `facf269`; `test_trade_routes.py` runs `routes` with `--no-cd`, the reader's own tables). Plan T943's
    `market` is `test_trade_core.Market` (its `expected/market.json` and `market.txt` byte for byte) and
    `--no-start` `test_trade_routes.NoStart`; plan T964's `sell` is `test_trade_sell.py` (15 of 15 hand mutations caught,
    `.claude/scbot/notes/T966/mutate.py`); plan T998's `margins` is `test_trade_margins.py` (38 tests; 39 of 40 hand
    mutations caught, the one left equivalent: `.claude/scbot/notes/T1013/mutate.py`, and review T1016's five survivors, M2,
    M10, M12, M14 and M22, caught by `FixRoundT1016`, T1019); 19 of 19 hand mutations of their rules caught
    (`.claude/scbot/notes/T945/mutate.py`). No test opens a socket, reads `guide/data/` or depends on the PC's
    clock or zone. Run the whole set and a live `refresh --full` only while `Get-Process StarCitizen`
    finds nothing; single test classes at any time.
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

- **`guide_catalog.py` writes the dashboard's crafting and blueprint tables, and holds the blueprint catalog's builder** (since 2026-11-30, T116; under this name since the cutover of 2026-12-15, plan T854 stage X1).
  Four commands: `dashboard` and `blueprints` write the dashboard's two tracked tables; `scmdb --from DIR` makes the SCMDB extract, `guide/data/scmdb.json` (git-ignored; not under `guide/data/ref/`, where `guide.py build` reads every `.json` as a layer; `--out-extract` names another file); `build` writes the whole catalog, with the extract's awards, to the file its required `--out` names (a research command: no default file, and nothing reads its output). SC Guide's own blueprint table is not this tool's output: `python tools/guide.py kb build --only blueprints` writes `guide/data/game/live/blueprints.json` with the same `Builder` and no extract. The catalog's shape, field by field, is in `.claude/scbot/notes/T116/SCHEMA.md` (draft 4 since T121, with every requirement kind's fields); the script's docstring says what it reads.
  - **Reads** `Data\Game2.dcb` and `global.ini` through the DataCore reader of
    `dashboard/reference/build_reference.py` (imported, never changed), `dashboard/reference/ores.json`
    (only to name each resource's ore the way the ore cards do), and, for `build`, the SCMDB extract when
    it exists (`--scmdb`, default `guide/data/scmdb.json`, the file `scmdb --from <folder>` makes from an
    SCMDB snapshot; its awards are used only for pools the game data names no award for, marked
    `src: "ref"` with the source and date). The two files' text is hashed into `_meta.inputs`, the script
    into `_meta.generator`.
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
    hash of the whole tool, so **any edit to `tools/guide_catalog.py` makes `dashboard --check` answer 1
    until the table is written again with the game closed**. A run that changes nothing keeps the file and
    its `generated` date. After a game patch, with the game closed: `python dashboard/reference/build_reference.py`
    first, then `python tools/guide_catalog.py dashboard` and `blueprints` (each with `--check`), then
    `python dashboard/reference/build_reference.py --fetch-pay`, online, for the pay estimates
    (git-ignored `dashboard/data/reference/pay.json`; nothing until SCMDB has the new build's dataset).
    `python tools/guide.py patch` runs them in order (`scguide/patch.py`; the online fetch only with
    `--online`). The table's caveats and size are in `../dashboard/CLAUDE.md`, "Reference data: what
    a reader must know".
  - **`blueprints`** (since 2026-12-10, stage AC1, for the dashboard's Crafting view and blueprint table):
    writes `dashboard/reference/blueprints.json` (tracked: one row per player blueprint, game data
    alone, built with `Builder(src, ores, {})`; about 20 s, game closed or not: 42 s seen on Dec 10 with the
    game running, as the run lowers its own priority). More than one file is named
    `blueprints.json`: the tracked one is the dashboard's, `guide/data/game/live/blueprints.json` is SC
    Guide's (`guide.py kb build`), and `build` writes the one its `--out` names. Every table's `_meta.generator` is the hash of the
    whole tool file, so any edit to it makes `dashboard --check` and `blueprints --check` answer 1 until both
    are rebuilt (seen in AC1: crafting.json's `generated` and `generator` moved, nothing else). The row's
    fields are in the table's own `_meta.lookup` and in `../dashboard/STATE.md`, "The blueprint catalog".
    The `blueprints` tests read `tools/guide_catalog_fixture/blueprints_records.json`, five invented player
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
    dropped silently. A missing ores table or Data.p4k stops the run with one line. After a patch, run `build --out <a file outside the repo>` and read that list first.
  - **`source`** (default / contract / event / temporary / gated / pool-only / none) is worked out: a
    scenario with `schedule.enabled` false counts as a closed gate, which says nothing about what CIG runs
    on the live servers (`ContentUnBlocker_Scenario` is off in the files and may be on in the game). Two more readings, not game facts: an award whose contract template is marked not for release or work in progress, or whose contract has `maxInstances` 0, counts as not released (review T120, 2026-11-30: 10 awards and the Siege of Orison contract `SOO2`); the reward flags `on` are named by the file's `EMissionResult` enum on the assumption that index order is that enum's.
  - **Tests:** `python -m unittest discover -s tools -p "test_guide_catalog.py"` (100 tests, about a
    second; counted on 2026-12-10) on the invented `guide_catalog_fixture/` (no real item, place, contract or player: keep it
    that way). Each rule was taken out once: the review's 49 mutations plus 25 of the fix round: all caught but one equivalent; T121's 20 (the location requirement, the `scmdb` comparison's unreleased set, the sweep): 20 of 20 caught (2026-11-30).
- **`pages.py` makes the pages that stand alone** (plan T1160, since 2026-12-25): one section of the dashboard as one HTML
  file, `docs/<name>/index.html`, cut from `dashboard/web/app.js` and `style.css` between comment marks (`// [alone: <part>]`,
  `// [alone: end]`), and beside them the front page, a manifest each and the worker for a day without a network
  ([`../docs/CLAUDE.md`](../docs/CLAUDE.md)). `python tools/pages.py build` after any change to a marked part, to
  `dashboard/web/alone/`, to `alone/` or to a table a page shows, and commit `docs/`; `check` writes nothing (exit 10 when it
  would change). A build stops at a name used from outside the marks and at a word that sends or keeps something.
  **A section is one file in `alone/`** (`alone/daylight.py`): its words, the marks it takes and its `data`. The file's
  opening text and `docs/CLAUDE.md`, *A new page*, have the rest. Tests: `python tools/test_pages.py` and
  `test_pages_<name>.py`, no browser; in one, `python -m unittest discover -s dashboard/tests -p "test_page_alone*.py"`,
  which also fail when a style rule that dresses the section stands outside the marks.
- **`guide_window.py` opens SC Guide (`guide/app/index.html`) in an Edge app window of its own**
  (plan T854, stage S5, 2026-12-15; made from the retired window tool (plan T627, stage B2, 2026-12-11;
  its plan is `.claude/scbot/notes/T627/PLAN.md`, sections 4.1 and 4.4, requirements G-R1 to G-R9),
  importing nothing of it). Commands `open [--side] [--route "#/..."]`, `shortcut [--side] [--desktop]
  [--folder DIR]`, `close [--side]` (Setup's, before it takes the guide away), `status [--side]`, `icon-link [--check]`; `--page` and `--profile` on each, and
  `--manifest` on `open` and `status`, for tests and proofs. Its docstring says each command in full.
  - **What it rests on.** It imports `scdash.window`, `scdash.winutil` and `scdash.config` from
    `../dashboard/` and nothing else of the dashboard's: no service, no server, no socket. The window
    shows the page's own file (`Path.as_uri()`), so nothing else needs to run. From `headless.py` it
    uses only `seed_profile`, `seed_ok` and `NotSeeded`: the window is a visible one, started by
    `window.launch(window.command(...))`, never through the helper's headless launches (the source
    must not name them: a test reads it, and `test_headless_scan.py` still holds for it, so the file
    never spells out the profile or headless switches).
  - **Two windows** (the user's answer U2): the main screen's from `%LOCALAPPDATA%\scdash\guide`,
    shortcut `SC Guide.lnk`; with `--side` the side screen's from `%LOCALAPPDATA%\scdash\guide-side`,
    shortcut `SC Guide (side screen).lnk`. A profile folder is where Edge saves a window's place, and it
    decides the window's taskbar id, so each window keeps its own saved place and has its own taskbar
    button. Both shortcuts go on the Desktop (the user's answer, Dec 15: `shortcut --desktop` and
    `shortcut --side --desktop`, run by X1-E of the cutover).
  - **`open`**, under `window.OpenerLock(profile)` (held until the started browser's lock file
    appears, `window.LOCKFILE_WAIT` at most; a second opener waits `OPENER_WAIT` and decides
    afresh): the page missing, exit 1, nothing written; then `status.js` is written (below); the
    profile in use, never a second window (the lead's ruling on review T635, F5): `find_window` takes
    the one window `window.app_identity` finds, or with two kinds of window or more (or none with an
    id) the first visible window of the profile's browser as `winutil.window_app_ids` lists them,
    whatever its kind, and `winutil.show_window` brings it forward, nothing started; in use and no
    window found (a browser running with its window closed, or Windows unreadable), it says so and
    exits 1, nothing started; not in use, `headless.seed_profile` then `headless.seed_ok`, and nothing
    starts when either fails (a Chromium browser on an unseeded profile tries a Windows sign-in:
    T345). The shortcuts run `open` with `pythonw`: what the user must see then goes to
    `winutil.message_box`, and an unexpected error is caught and shown by its kind (`cmd_open`).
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
  - **The place** (`saved_place`, `choose_place`, `default_place`): Edge saves an app window's
    place at its close (`Default\Preferences`, `browser.app_window_placement`, the app name `_` +
    the address's path split at its dots) but does not bring it back [seen, T627 stage P, P5], so
    every launch passes `--window-position` and `--window-size` (and `--start-maximized`) from what
    Edge saved, when it is whole (JSON integers, `maximized` a boolean, at least 300 by 200) and fits
    one display's work area (`on_display`, review T635 F3): no larger than it and its top-left 200 by
    100 inside it, both with 16 pixels of slack (`FRAME_SLACK`) for a window snapped to an edge, whose
    invisible border Windows keeps outside the work area [verify: not seen in Edge's saved place].
    So a damaged Preferences (2,000,000 pixels, 20-digit numbers) gives the default place. The main
    window's default is centered on the primary display, at most 1600 by 1600 and 80 pixels inside the
    work area; the side window's is the window the dashboard opens on the side display before full
    screen (`window._pick_side`, `window.side_rect`), maximized; with one display, the main default
    place, and the console says so. Anything of another shape gives the default place and no error.
    Nothing of the script writes in the profile but the seed (a test compares the profile's files
    before and after every command).
  - **The profile** is `%LOCALAPPDATA%\scdash\guide` (or `guide-side`); with LOCALAPPDATA unset it
    refuses. A `--profile` that is not a full path, or is one of the dashboard's (`window.profile_dir()`,
    and the `window.profile` setting of `dashboard/data/config.json` when one is set) is refused: the
    dashboard's service closes every window of its own profile when the RSI Launcher exits. Refused
    too, with `window.profile_dir`'s own tests (review T635, F4): a browser's everyday profile
    (Edge's or Chrome's `User Data`, any channel, and the others `window._everyday_profile` knows;
    seeding it would write into the user's own `Local State`), a folder inside a git repo (this one,
    or any with a `.git` in it or above it, a worktree's included), and one inside the game's LIVE
    folder.
  - **The taskbar id is read, never set or computed** (plan T627 4.1): `shortcut` writes on the link
    the id `window.app_identity` reads from the open window (exit 0, `Taskbar identity: <id>`), and
    without one writes the link with no id and exits 3; `status` prints `window.taskbar_state`'s line
    over the screen's own links (`screen_of`): the Desktop's, the one in the shortcut folder and every
    pinned link that is the screen's; a fault while reading prints `Taskbar   could not be read
    (<kind>)` and `status` still exits 0. Nothing here pins, unpins or writes among the pinned links.
    Seen with the retired window tool on Dec 11, 3:39 PM (plan T627 stage R), the same mechanism: with
    the user's pin, `status` read `one button` for the id Windows held for the open window, and the
    taskbar showed one button for it with its icon; the user confirmed the view coming back after a
    close (T646).
  - **Shortcuts** go into `guide/data/` by default (git-ignored), not beside the tracked page. The
    icon is `guide/app/icon/guide.ico`, the compass the retired page used (the user's answer, Dec 15;
    copied in by X1-E of the cutover); until it exists the shortcut is written without one.
  - **`icon-link`** prints `<link rel="icon" type="image/x-icon" href="icon/guide.ico">`, a link to the icon file
    beside the page (since Dec 15: the page's Content-Security-Policy allows `file:` images only, and refused the
    `data:` line of `window.icon_link`, X1-E); `--check` exits 0 only when the page holds exactly that icon line,
    and 1 when it does not. The line sits after the page's `<title>` (`IconLink.test_the_real_page` checks it).
  - **Tests:** `python tools/test_guide_window.py` (79 tests, about 1.2 s; `Status.test_the_installed_build`
    skips unless `build_manifest.id` is found, so in a worktree set `SCDASH_LIVE`). The 49 tests of the
    retired window tool were carried over (on that tool 18 of 18 hand mutations were caught, and 10 of
    10 of review T635's fix round, T644); `Route`, `Status` and `Side` are S5's. The seams the tests replace:
    `window.launch`, `profile_in_use`, `app_identity`, `find_browser`, `icon_link`, `taskbar_state`,
    `winutil.show_window`, `message_box`, `monitors`, `boot_time`, `taskbar_pins`, `write_shortcut`,
    and `profile_browser` and `window_app_ids`; the seed runs for real on temporary folders, and the
    opener lock is the real one, held by a second holder in the test. 30 of 30 hand mutations of S5's
    rules caught (the script is `.claude/scbot/notes/T858/mutate.py`, git-ignored). Seen once
    (2026-12-15, T858): a headless Edge through `headless.py` given the page's address with `#/ores`
    hands the page that `location.hash`.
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
  - **Since T921:** `.tbl td` wraps with `overflow-wrap: break-word` (a column's least width is its longest word; `anywhere`
    broke "Frame" into "Fram e"), `.tbl th` wraps at spaces, a table wider than its block scrolls sideways in `.tbl-wrap`
    with a thin scrollbar (`scrollbar-width: thin`; the test browser hides scrollbars, so the scrollbar itself is not
    seen in a capture), `.rtext` keeps the data's line breaks (`white-space: pre-line`), a tab's count stands apart
    (`.cattabs a .n`). `list.js` chooses its columns again when the list pane's width changed (`refit`, a record opened
    or closed beside it: the Name column had shrunk to nothing beside a record opened by its route) and words a cell by
    `display.facet_labels`; `search.js` words a result's kind by `display.kind_nouns`. Tests: `test_guide_app_kb.py`
    class `T921` (4; six hand mutations, one per app fix, all caught: `.claude/scbot/notes/T921/HANDOFF.md`).
  - `guide_app_support` gives S2 to S4 `fixture_tree`, `Browser` (`open(route, page=)`, `on_new_document`,
    `forget`, `screenshot`, `eval`, `wait`, `key`, `click`, `set_size`, `requests`, `errors`), `SIZES`, `measure`
    (a form control counts in the 18 px floor), `mutate`, `put_file`, `read_file`, `write_status`. A `wait` on an
    expression that gives a DOM node never succeeds (a node comes back as `{}`): wait on `!!...`.
  - Tests: `python -B -m unittest discover -s tools -p "test_guide_app.py"` (39 tests, about 146 s, 2026-12-15);
    T900's eleven hand mutations caught (`.claude/scbot/notes/T900/` names them; the script was in the T900
    scratchpad), and before them six of the frame (the script is `.claude/scbot/notes/T890/mut.py`, git-ignored). Captures of every state: `.claude/scbot/notes/T890/capture.py`.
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
- **`guide.py` and `scguide/`: SC Guide's pipeline** (plan `.claude/scbot/notes/T854/PLAN.md`, stage K1,
  T856, 2026-12-15). `python tools/guide.py kb build [--channel live|ptu] [--only ...] [--check]` writes the
  game tables into `guide/data/game/<channel>/` (git-ignored); `status` reads only `build_manifest.id`
  and the tables' headers. Before the first `kb build`, `build` (exit 2), `check` (exit 1) and `status` say that
  it comes first and write nothing (T1158; until then `build` stopped at a link of the reused tables, "the
  link guild goes to 'Academy of Science'"); with some tables there and others not, the fault is followed by
  a line naming those that are missing. Exit 0 done, 1 `--check` found a table that would change, 2 a table failed or
  a usage error, 3 the game is running (checked before anything is opened), 4 another run holds the
  lock. Extractors are the modules of `scguide/kb/` (each exposes `TABLES` and `DECL`; a new stage adds
  a file and edits none); `scguide/kb/common.py` holds the table writer, the census (a table whose
  record counts do not add up to kept + left out by a named reason is not written), ids, text cleaning,
  the game check and the lock, built on the catalog tool `guide_catalog`'s helpers (imported, not copied). The
  first table, `blueprints`, runs `guide_catalog.Builder`: on 4.10.201.48085 its maps equal those of the catalog tool's `build`
  (1,635 blueprint records, 176 pools). `clean_text` also strips markup tags (`<EM4>`), which
  the retired page tool's text cleaner did not, adding no space before closing punctuation where a tag sat
  (T879); its expected texts are literals in `test_guide_kb.py` since the cutover. Tests:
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
    the retired page tool; 203 entries; `PageFold` pins it to the frozen
    `tools/scguide_fixture/armor_page_fold.json`, read through `guide_test_support.frozen`); about 50 s (the first table to ask builds the run's item index). Tests
    `test_guide_kb_armor.py` (22).
  - `clothing.py` (K6b, T869): every Char_Clothing_* item (2,074 = 1,989 kept + 75 `no_name` + 10
    `internal_part`, the Medical subtype's body models [inferred]), one record per item and one entry per
    record (no fold), armor.py's helpers imported; about 4 s once the run's item index is built. Since T879 it also
    reads Char_Accessory_Eyes (class Eyewear, 16 kept) and Char_Head_Piercings (class Piercing, 75 kept, 5
    `no_name`; many share a name, "Ball" several times): SC Guide holds everything a player can wear. `PageItems` pins the clothing items the retired page tool filed
    under armor to the frozen `tools/scguide_fixture/clothing_page_items.json` (through `guide_test_support.frozen`).
    Tests `test_guide_kb_clothing.py` (23).
  - `reputation.py` (K8, T861): ladders (`ladder`), organizations (`org`) and AI factions (`faction`) in
    `records`, with `loose_ranks` (named rank records no kept ladder lists, kept), `contexts` and
    `reward_sizes`; 30 of 46 ladders, 208 of 377 rank slots, 37 of 39 organizations, 42 of 60 factions kept;
    the six ladders of `dashboard/reference/briefs.json` agree (`briefs_problems`). In 5.0 six organizations are
    guilds (`_meta.guilds`, `is_guild`): five `FactionReputation_Guild_*` records share the ladder of scope `Guild`,
    and the Bounty Hunters Guild has its own. Lore the game has not written ("TBD", "WIP Area", a leadership that is
    only a year) is left out and named in `_meta.lore_unwritten` (T1077). Tests `test_guide_kb_reputation.py` (27).
  - `surface.py` (T1068, 2026-12-19): table `surface_sites`, a planet laid out site by site in its own container
    (5.0's Nyx I, `nyx1.socpak`): 8 regions, 99 towns and lone sites, 635 named sites, each with its position, who
    runs it, friend or foe, weapons off or not, pads, freight elevators, guild halls, medical beds, turrets, and what
    missions can use there in the open and indoors; and the planet's own entry with its text. It reads the archive's
    containers through `src.container(pak)` and `src.parse_xml(blob)` (guide_catalog's sources have both; a fixture
    gives `containers`), and gives an empty table without them. Its `places` extend `locations` (sections.EXTENDS,
    `orphans: node`): a site becomes a place of its own until `locations.json` names it, then the two merge. A site's
    parent is its town, else its region, else the planet, and `locations`' own body link gives way. A new group
    preset or pad size stops the run by name. `tools/test_guide_kb_surface.py` (8 tests, an invented planet).
    Since T1081 each town has `map_name`, `map_site` and `map_guess`: its name on the star map
    (`../dashboard/CLAUDE.md`, "A town's name on the star map"). `ids.town_name`: a town's page, its links and
    the ground table lead with the map's name, "Burchard's Main Site (Liar's Ford)", so the search finds both.
    The halls' tables have the hall's site first.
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
    `stage_fixture(stage, folder, also=(), edit=None)`, `stage_doc`, `stage_source`, `source_of`, `REFERENCE`,
    and since the cutover `frozen(name)`: a frozen expected value kept at the fixture folder's top level (the
    `.json` files under `scguide_fixture/game/` are all read as stages).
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
  `kind:id`, under 1,900,000 written bytes. JSON only, no archive (about 1 s on 4.10.3). **`build`
  writes `dashboard/data/plan.json` by default from the default data folder (`guide/data`); from another
  `--data` it writes none unless `--plan-out` names one; `--no-plan` writes none** (X1-R3, since the cutover
  of 2026-12-15). `check` then checks it too: missing, written by another tool, or out of date. Exit 0, 1 (check problem or store fault), 2, 4. A build is all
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
- **Since T921 (V1's display defects, Dec 15):** a pool's Awards table has six columns (Contract, Giver, Standing,
  Systems, Chance, Terms): the board title shows after the contract link only when it differs from the contract's
  name (`award_contract`), and kind, pays on, illegal, offered once, needs and released are one "Terms" cell
  (`award_terms`, unknown parts left out, "?" when none is known). A weapon's "Rounds in a magazine" comes from its
  own `capacity`, else its stock magazine's record ("Rounds in the stock magazine"), else its card ("... (the game's
  card)"), else the row is left out (`display_items.magazine_rounds`, registered in `display.ADJUST`, a
  (table, kind) hook on a page's blocks). `display.Ctx` carries `records` (the table's records by id,
  `display.records_of`), passed by `compile.py`'s one `display.Ctx(...)` call. `display.kind_nouns` (manifest
  `display.kind_nouns`) names each kind whose tables all name it alike (search shows "Blueprint", not "Bp");
  `facet_labels` also words each table's category column (the list's cells and facet menus read "Ship component,
  size 3", not VehicleComponentS3); `cat_words` capitalizes a value no list words ("power suit" is in ships' words).
  Tests: `test_guide_display_core.py` 25, `test_guide_display_items.py` 18 (`MagazineRounds` 5),
  `test_guide_display.py` 22 (`T921Words` 2).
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
  `ids` is a mapping `kind:id` -> name (C1's ids index, matched exactly). `dashplan` is the plan writer (a port
  of the retired page tool's, proven equal value for value before the cutover: R-D1). Its behavior is pinned
  by `DashPlanGolden` in `test_guide_user.py` against `scguide_fixture/user_plan.json` (and the cuts list,
  `user_plan_cuts.json`). An entry may carry `time_note` (plain, at most 60 characters) and a standing an `org` link; two
  standings may share a ladder with different orgs (T878). A rejected entry's `giver` links to a giver or an org, and a
  blueprint's `from` to a contract, giver, event or org (T881). Tests: `python -m unittest discover -s tools -p
  "test_guide_user.py"` (59, about 3 s) on the invented `scguide_fixture/user/`, `user_ids.json`,
  `user_plan.json` and `user_plan_cuts.json`; the fixture generator is in the T857 notes.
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
  in order (steps 4 and 5 are `tools/guide_catalog.py dashboard` and `blueprints`, the last `tools/pages.py build`), one line each, stops at the first failure with its output (step 1, `gamedata.py check`, only
  reported), exits 3 while the game runs, and lists the files git reports changed. `ref fetch uex-items` saves
  UEX's `items_prices_all` (no token needed on 2026-12-15 [ref]; their API page allows use in any project; kept
  git-ignored) as `guide/data/ref/uex_items.<kind>.json` layers. `user relink` rewrites only the store links a
  live diff's rename map names, imports user.py and text.py, and refuses a diff that ends in ptu. Everything `guide.py`
  prints is UTF-8, errors replaced (`printable_stdout`, T909: a redirected stdout on Windows is cp1252). Tests:
  `python -B -m unittest discover -s tools -p "test_guide_patch.py"` (32, with fakes for every child command) on
  `scguide_fixture/patch/`.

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
- **`scguide/boards.py` and `display_boards.py`: the contract boards and the guilds, joined** (T1077, 2026-12-19, for
  5.0's Nyx I). `boards.join()` runs once in `compile.make_nodes_ext`, after every adapter and before the links are
  resolved, and reads four tables that do not name each other: `briefs` (`boards`, `guilds`, each row's `board` and
  `guild`, T1071), `contracts`, `reputation` and `surface_sites` (T1068). It makes a record per contract board (kind
  `board`, table `contracts`, section Missions: four guild boards and the notice board), and adds `taken` to a
  contract (board, reach, whose site, size, target, how many such sites the planet has, guild standing), `work` and
  `class` to a guild's and a company's organization (ranks, what each opens, its contracts under the rank that opens
  them, the companies, the halls), `boards` to a town and to its hall's site, and `at_boards` to a blueprint and a
  pool. Five relations, all hard (`sections.RELATIONS`, 2.3). Nothing is written into a table, so the joins are made
  anew at each build, and without `boards` and `guilds` in `briefs.json` nothing is added. **Counted as briefs counts
  them:** a sub-contract's row is its parent's, and a contract of a guild's board that pays no guild standing is under
  the guild's first rank. **Inferred, and said on the page or in the docstring:** every hall hands out every board's
  contracts (the generators name no hall); the count of sites is by owner and size alone, shown only where a size or
  outlaws are asked for; "Covalex Independent Contractors" is Covalex (a contractor text that begins with the name of
  a company of the guild). `display_boards.add(table, kind, lines, top=)` adds lines to a page another module declares.
  A new reach, size, owner or target word of a patch fails `RealTables.test_every_word_is_known`. Tests: `python -B -m
  unittest discover -s tools -p "test_guide_boards.py"` (20, an invented planet; `RealTables` as in
  `test_guide_display_items.py`); 18 of 19 hand mutations caught, the 19th changes nothing.
- **Retired at the cutover (2026-12-15), plan T854 stage X1.** SC Guide replaced the SC Game Plan page
  (the user's go, Dec 15). Removed: `gameplan.py`, `test_gameplan.py`, `gameplan_fixture/` (the page's
  writer: its plan writer lives on as `scguide/dashplan.py`, its catalog fold in `scguide/kb/armor.py`);
  `gameplan_window.py`, `test_gameplan_window.py` (now `guide_window.py`); `scguide/migrate.py`, its
  test and fixture (the one-time move of the page's state and journal into the store, done and proven
  that day). Renamed: `gameplan_catalog.py`, its test and fixture, to `guide_catalog`. Git keeps them:
  `git log --diff-filter=D --oneline -- tools/gameplan.py` names the commit that removed them. The page
  itself and its folder are in `guide/data/archive/` (git-ignored), and nothing reads them. Where another
  entry here says "the retired page tool" it means `gameplan.py`, "the retired window tool"
  `gameplan_window.py`.

- **The double-click installer: `Install.cmd` (root), `install.py`, `scinstall/`** (2026-12-28; plan `.claude/scbot/notes/T1194/PLAN.md`, the steps'
  contract beside it). For strangers: one ZIP, one double-click, the four parts to choose from, everything built on their PC, nothing of ours
  precompiled (the user's word). The order: `Install.cmd` starts Windows PowerShell 5.1 on `scinstall/bootstrap.ps1`, which finds a 64-bit Python 3.12+
  in the registry or has winget install the newest (`$PythonId`), then `install.py`: `checks.py` (one function a need, reading only), `flow.py` (the
  questions, the second run's *Check*, *Change*, *Repair*, *Remove*), `home.py` (the copy to `%LOCALAPPDATA%\Programs\starcitizen-moza-hotas`, `manifest.json`,
  the update, the removal), `prereqs.py` (Rust, Protobuf, Microsoft's build tools, the bridge), `parts.py` (each part's own commands, its check and undo),
  `state.py` (`state.json`, the log and its scrubber), `screens.py` (every sentence, by id).
  - **`world.py` is the one door to the PC:** each method is marked `@reads` or `@changes`; `DryWorld` prints a change and makes none; a command that only
    looks has to be named in `only_reads`. A program is started by its full path. Tests run on `FakeWorld` (`install_test_support.py`), a PC written as a dict.
  - **Nobody's file is replaced or deleted** unless its SHA-256 is one the manifest recorded, or it is damaged (empty or zeroed). A run that was cut off
    anywhere goes on at the next start (`pending` in the manifest and the record). Break a rule here only with the review's list beside you
    (`.claude/scbot/notes/T1206/`).
  - **Two bases, an AB6 or an AB9** (2026-12-29, plan `.claude/scbot/notes/T1220/PLAN.md`, 5.10). Force feedback needs one of them: the needs `ab6` and `ab9`
    (USB id `VID_346E&PID_1000`; like the others, "Windows has listed it at some time"). `checks.base_word(found)` says which one this PC has: `"AB6"` when it was seen,
    beside an AB9 too, as in the service; else `"AB9"`; else None. **`ab6` still means the AB6 itself:** the bindings, their notes and the dashboard's joystick
    check (step D1) go by it and the MTQ. Three texts show only with an AB9 and no AB6: `W2.moza.ab9` (the devices' line in the table), `Q1.ab9` (said
    when force feedback is chosen, in place of `Q1.anyway1`) and `W5.cockpit.ab9` (the step in MOZA Cockpit; `Flow.cockpit_step` looks for itself, because
    *Check*, an update and a run that goes on have no results of `look`). A PC with an AB6, or with no base, reads what it read before, so the set-up
    video stands. The installer writes no setting of the service: the "half strength" of `Q1.ab9` is the service's own start on an AB9 (stage S3).
    The transcript is `ab9-no-ab6.txt`.
  - **A changed question or sentence** moves three things: `screens.py`, `install_fixture/screens/` (the plan's texts, compared word for word) or `NOT_IN_PLAN`,
    and the transcripts (`python tools/test_install_flow.py --write`, then READ them: they are what a person sees); a changed question also goes into
    `install_fixture/sandbox/runs.json`.
  - **`bootstrap.ps1` and `Install.cmd`:** ASCII, CRLF (the root `.gitattributes`), PowerShell 5.1 syntax. A function that starts winget or Python must not have its
    output assigned or piped, or the program loses the window.
  - **A folder name with a letter outside ASCII** (a Windows user name such as Zoë): protoc cannot read it, so `scsdk.py build` then builds in a plain folder under
    `%ProgramData%` and deletes it.
  - **Tests:** `python tools/test_install_<bootstrap|checks|flow|home|parts|prereqs|screens|state>.py` (about 440, the slowest 37 s; they install and start nothing).
    `.github/workflows/installer.yml` runs them, a real install and the bridge's build on GitHub's clean Windows (it uploads nothing; the user's yes of
    2026-12-28), and the repo's suites on the newest Python. `install_fixture/sandbox/` runs the whole thing in Windows Sandbox, which stays turned on on the
    user's PC (`RUN.md` there; runs a to d, 6 to 9 minutes each, all held on 2026-12-28): run it again after a change to what a stranger meets.

## Where the detail lives

- Card generator internals and layout knobs: [`../CLAUDE.md` §8](../CLAUDE.md).
- Catalog refresh and why the source changed from starbinder to the game files: [`../CLAUDE.md` §7](../CLAUDE.md).
- Actionmap correctness and the two-step check workflow: [`../CLAUDE.md` §10](../CLAUDE.md).
- `scsdk.py`, `test_scsdk.py` and `scsdk_fixture/` (Cloud Imperium Games' SDK, pinned: check, status, update, build, clean): [`../scsdk/CLAUDE.md`](../scsdk/CLAUDE.md).
