# `guide_window.py`: SC Guide's own Edge window

Commands, the profile, the shortcuts and the icon.

Moved word for word out of the always-loaded notes of `tools/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `tools/`; only the targets of relative links were rewritten for this folder.

Sections:
- What it is, the two windows, `open`
- `status.js`, the place, the profile, the taskbar id, shortcuts, `icon-link`
- Tests

## What it is, the two windows, `open`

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

## `status.js`, the place, the profile, the taskbar id, shortcuts, `icon-link`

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

## Tests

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
