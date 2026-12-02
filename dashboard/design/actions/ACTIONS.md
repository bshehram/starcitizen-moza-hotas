# Actions in the rig reference: what is bound and what is not

The implementer's brief for one feature of the dashboard's Rig reference section
([`../../BUILD-HISTORY.md`](../../BUILD-HISTORY.md) §4 item 20). Written 2026-11-28 by the feature's designer, and
revised the same morning after the user answered its three questions (§11). Reviewed the same day
by a second Architect (queue task T018), who then revised it to that review: §14 lists each finding
and where it was applied. A Worker builds from this file; a reviewer checks the build against it.

Marks, as everywhere in this project: **[game]** read from the installed game's files,
**[seen]** read from files or captures on this PC with the date, **[ref]** from the project's
docs, **[verify]** reasoning or an open point. "By the review" after a mark: read, counted or
measured by the reviewer on 2026-11-28, about 12:15 PM, with the game not running. "The user" is the
repo's owner.

## 1. What it is for, and what it is not

The user, 2026-11-28, about the Rig reference's Find page: "it would be better i think if it
also showed logically and clearly which bindings we do have bound and which ones exist that we
have not bound (like ESP and Decoupled, etc) and if we can make it pull the available bindings
from existing game files so its always updated with the latest patch in the game, thats better
than relying on third party websites databases or APIs".

So:

- A list of **the game's own actions**, grouped the way the game's Keybindings menu groups them,
  each marked **bound** (and to which control of the rig) or **not bound**.
- **Every named action of the game**, in every group (the user: "scope i think should be
  everything honestly"). On foot, in ground vehicles and in menus the user plays on a gamepad and
  the rig binds nothing, by design ([`../../../CLAUDE.md`](../../../CLAUDE.md) §1). Those groups
  are in the list, marked as such. This is a view of the whole game, not a plan to bind them.
- Read from **the installed game's files**. No web site, no community database, no API.
- **Kept current by the dashboard's service itself, when it starts** (the user: "i want the
  service to refresh it by itself and not rely on a claude session running externally"; and "it
  only needs to refresh itself when it first starts up").
- For a ship action that is not bound, **which controls of the rig have room for it**, as far as
  the rig's own tables know. The user decides what to bind next from this.

It is not a binding editor. Nothing on the page changes `MOZA.xml`. It does not advise what to
bind.

## 2. Where it stands

- **Designed, mocked up and reviewed, not built.** The mockup runs on real data and was captured in
  both orientations, terminal region on and off (§9). The user saw the first round's captures:
  "those images look ok". No real pointer has touched it and it has not been seen on the 15.6 inch
  panel.
- **The user's three answers are in** (§11) and this brief is written to them.
- **Reviewed on 2026-11-28 (T018), before any build.** Thirteen findings and a list of small ones,
  accepted by the lead and applied here; a fourteenth turned up while they were applied (§14). The
  mockup was **not** changed: where this brief and the mockup differ, this brief is right (§9
  lists the differences).
- **Build order:** stage 0 (the reader's fix: the activation mode in any letter case), stage A (the
  builder and its command), stage B (the service's start-up step), stage C1 (the page's lists) and
  stage C2 (the page's states and its captures). §12 has the five briefs. Stage 0 waits until queue
  task T014 is committed.
- **Built:** stages 0 and A are on `main`; stage B (`dashboard/scdash/actions.py`, queue task T003)
  was built and reviewed on 2026-11-28 (T047, no finding that blocks it, a small round after it).
  Its three timings with the real game are the user's (§12, stage B, "With the user"). Stages C1
  and C2 are not built.

## 3. The facts it rests on

| Fact | How it is known |
| --- | --- |
| The game defines 1,104 actions in 50 actionmaps. Each actionmap carries the name the Keybindings menu shows for it (`UILabel`: "Flight - Movement", "Vehicles - Weapons", "On Foot - All"...), non-empty for 39 of the 50. 753 actions have a name of their own in the English text (794 carry the attribute; 40 of those are blank and 1 names a text the English file does not have); the other 351 are not shown in the game's menu. | [game] `defaultProfile.xml` and `global.ini` in `Data.p4k`, build 4.10.201.48085, read 2026-11-28 with `tools/gamedata.py`'s loader; counted again by the review. |
| The actionmap's second attribute, `UICategory` (FLIGHT, ON FOOT, Vehicle, CAMERA), is empty for the seat, turret and lights maps. It cannot decide what belongs to a ship. | [game], same read. |
| `MOZA.xml` named 131 actions: 119 bound, 12 cleared. All 119 bound ones are in ship actionmaps. | [seen 2026-11-28, 11:19 AM, after that morning's binding change; an hour earlier it was 120 and 10] |
| Named actions by where they belong: 431 in the 24 ship actionmaps (119 bound, 310 not bound, 1 cleared, 1 with the game's joystick default still live, *Weapon Preset - Fire*); 58 in the turret and camera maps (2 live defaults, the turret's pitch and yaw); 264 on foot, in ground vehicles, menus and spectator (0 bound; 9 cleared). 16 actions without a menu name also touch the stick (a live default each: 15 in `default`, 1 in `mining`), so 769 are listed. Two of the 310 are actions whose joystick slot `MOZA.xml` keeps empty although the game gives them no joystick default (*Enable / Disable decoupled mode* and *Pin Selected Target (Hold)*, root `reference/ISSUES.md` item 30): the first draft of this brief counted them as cleared (§5.3). | [game] + `MOZA.xml`, the mockup's generator, 11:19 AM; counted again by the review. |
| An action holds one joystick input. A rebind in the profile replaces the game's joystick default; an action the profile never names keeps that default, live on joystick 1. | [ref] root `CLAUDE.md` §2.5, proven there by the game's export. |
| How an action is fired, as the game's file says it: an activation mode (the attribute is spelled `activationMode` on 732 actions, `ActivationMode` on 21 and `activationmode` on 1), the trigger flags `onPress` / `onHold` / `onRelease`, and, for an action that takes an analog value, an `optionGroup` (76 actions). Read in any letter case, 106 actions have neither a mode nor a flag (59 of them named); 56 of those have an `optionGroup`. 20 actions have a trigger **and** an `optionGroup`: `v_strafe_forward`, which carries this rig's throttle axis, `v_mining_throttle`, `v_space_brake` and others. | [game] counted by the review (`axis.out.txt`, `axis2.out.txt` in `.claude/scbot/notes/T018/`). |
| A button bound to one action without a trigger, `v_strafe_longitudinal`, did nothing in flight. Two other actions without a trigger (`prone_rollleft`, `prone_rollright`) have a keyboard key as the game's own default. So "no trigger" is a fact of the file, not a rule about what a button can fire. | [ref] root `reference/ISSUES.md` item 24 (one flight report); [game] for the two defaults. |
| `tools/gamedata.py` `activation()` reads only the spelling `activationMode`. The other 22 actions (19 in `spaceship_salvage`, the stop watch's two, the scoreboard) come out with no activation: 22 blank cells in the tracked catalog, and `"activation": null` on the 7 rows of `rig.json` that carry bound salvage actions. Stage 0 corrects the reader. | [seen 2026-11-28 by the review] the code, the catalog, `rig.json`. |
| `rig.json` says, for 18 actionmaps, in which operator modes the map is live, dead or not known, and for each of the 96 controls what it does in each mode, with `"unknown"` cells. Six controls have nothing bound: the two base levers, the power rocker's rest position, the lever detents, and two throttle axes. | [seen] `dashboard/web/rig/rig.json` schema 2, 2026-11-28; [`../../RIG.md`](../../RIG.md). |
| Reading the two game files takes 0.31 s (wall and CPU). With today's loader the process peaks at 524 MiB (549 MB), because it holds the archive's whole central directory, which is 454 MiB (475.5 MB, 1,399,137 entries). Reading that directory in 8 MiB pieces finds the same two entries in the same time with a peak of 58 MB (43 to 44 MB before the labels are parsed). The entry of `global.ini` sits at 96 % of the directory, so the whole directory is walked every time. `defaultProfile.xml` is 184 KB unpacked and `global.ini` 10.7 MB; both are zstd-packed; each entry's extra field is 206 bytes. | [seen 2026-11-28, 11:14 AM, this PC, the file cache warm, three runs; measured again by the review, 0.31 to 0.38 s. Not measured: a cold cache, and with the game loading at the same moment.] |
| This PC's Python is 3.12.10. It has no `compression.zstd` (that is in 3.14 and later). The `zstandard` package, 0.25.0, is installed; `tools/requirements.txt` lists it. | [seen 2026-11-28] |
| The page already receives the running game's version: `state.session.version` is the log's `FileVersion:` line, the same string as `Version` in the game's `build_manifest.id`. | [seen] `scdash/state.py`, `tests/samples/*.log`. |
| The service serves from `web/rig/` exactly `rig.json` and the images; each file at most 1 MiB. `Server.files` maps a request path to a file **under `web_dir`**, and the `Server` is not given the data folder. The service refuses changes until the log has been read once (`_first_read_done`). A message goes to the page only from `_publish`, which runs when `_dirty` is set or the board is due; `_wake` shortens the loop's wait and runs no turn; with no game the loop turns every 10 s. The service knows the repo's root (`config.REPO_ROOT`); the game's `LIVE` folder is `settings["live"]`, else `config.default_live()`. | [seen] `scdash/server.py`, `scdash/service.py`, `scdash/config.py`; read again by the review. |
| Nothing in the service signals, suspends or ends a process, its own children included: `tests/test_service.py` `NothingEndsAProcess` scans every file of `scdash/` for `.kill(`, `.terminate(`, `TerminateProcess` and their kin, and fails on one. | [seen 2026-11-28 by the review] the test; BUILD-HISTORY §8. |
| Every test instance outside `test_wiring` is the real service started as a process (`scdash.py run --background --data <temp>`) by `tests/test_service_helpers.py` (`cli()`, `Instance.spawn()`), with a fresh data folder and no `live` setting: its `LIVE` is the real install. `replay` starts one the same way. | [seen 2026-11-28 by the review] the test helpers, `scdash.py`. |
| On this install `build_manifest.id` was last written at 4:19:53 PM on 2026-11-27 and `Data.p4k` at 4:34:11 PM: the build file was in place 14 minutes before the archive was complete. | [seen 2026-11-28 by the review] the two files' times. A fresh install; the order during a patch is not known. |
| A game file the service reads is opened with read, write and delete sharing: a plain open blocks another program's delete, rename, overwrite and swap of the file for as long as it is held. | [ref] BUILD-HISTORY §8, tested there on a scratch file by two agents, 2026-11-27. |
| Python's own exit codes: `sys.exit("text")`, which `gamedata.py` uses for every loader error, and an uncaught exception exit 1; a script that is not there and an argparse error exit 2. A `pythonw` child started with pipes, no window and below-normal priority has working `stdout` and `stderr`. | [seen 2026-11-28 by the review, this PC's Python 3.12.10] |
| `dashboard/reference/build_reference.py` imports from `tools/gamedata.py`: `read_central_directory` (it needs the whole directory), `zstd_decompress` (it unpacks the game's record database with it), `cryxml_to_tree`, `build_info`, `LABELS_ENTRY`, `LIVE`. | [seen 2026-11-28 by the review] the code. |
| The game's file writes mouse inputs in the `keyboard` attribute: *Weapon Preset - Fire* has `keyboard="mouse1"` and no `mouse` attribute; others have `lalt+mouse2` and `maxis_z` there. | [game] by the review. |
| Two actions of one group can have the same menu name: `v_pitch` and `v_pitch_mouse` are both "Pitch" (so Yaw, Roll and the two Look pairs); `v_lights_on` and `v_lights_off` are both "Headlights (Enable)", and both are bound; on foot, "Weapon Select Radial Menu" occurs three times. No action has two joystick defaults, or a joystick default with a modifier. | [game] counted by the review. |
| This PC's Python is a per-user install, so the interpreter's path holds the Windows user name. | [seen 2026-11-28 by the review] |
| `tools/regen_cards.py`'s `read_catalog()` splits the catalog's Markdown rows on `\|` and skips a row that does not give six cells. No name holds a pipe today. | [seen] the code; [game] the count. The reason the new table is not built on the Markdown catalog. |

**Not checked:** whether an action without a menu name can be bound through the profile file;
what `smart_toggle`, `hold_toggle` and `all` do exactly (the page shows those names unworded);
which Python the logon task will start the service with (there is no logon task yet), and whether
that one has `zstandard`; whether the game's own reader takes attribute names in any letter case
(the evidence that it does: the 22 actions' own key defaults, and the stop watch's labels "(Long
Press)" and "(Short Press)" over `delayed_press` and `tap`); how the launcher holds `Data.p4k` and
orders its writes during a patch; whether the archive's last-write time moves while a writer
still has it open (if it does not, the before / after check of §5.1 can miss a patch in progress,
and the sharing mode is what is left).

## 4. The design in one page

- **One builder, two ways to run it.** `python tools/gamedata.py actions` reads the game's files,
  `MOZA.xml` and `rig.json` and writes the list. The dashboard's service runs that same command
  as a child process, as one step of its start-up, when the list is missing or was built from
  other inputs. A session and the tests run it by hand.
- **The list lives in the service's data folder,** `dashboard/data/rig/actions.json`,
  git-ignored. There is no tracked copy: one file, one truth.
- **A normal start costs six file stats.** A rebuild happens only after a game patch, a binding
  change, a change of the rig data or of the builder, or when the last build could not read the
  game's files. It runs after the service is up, in a child process with a time limit of its own,
  so it cannot delay the log or the page.
- **Toward the game it only reads, and with care:** the archive is opened with full sharing, read
  in bounded pieces and closed, and a read during which the archive changed is thrown away (§5.1).
- **A failure keeps the last good list** and the page says what failed.
- **Page:** the Find page gets a two-way switch, **Controls** (the 96, as today) and **Actions**
  (the game's list). Actions has a rail of the game's groups in three parts: in a ship, other
  seats and cameras, and on the gamepad (collapsed at first). Rows read like control rows the
  other way around: the action's name first, the control's number in the badge.
- **From an action to a control:** an opened ship action that is not bound shows "Room": the
  controls with nothing bound, and the controls that are idle in the modes the action's group is
  live in. A click on one opens that control on its diagram page.
- **From a word to an action:** typing "esp" on Controls finds no control and then lists the
  game's actions that match.
- **Honesty:** every fact carries its source; where the rig's tables do not know, the page says
  "not known" and never "free".

## 5. The data

### 5.1 The builder and its command

`tools/gamedata.py` gets a third command beside `check` and `catalog`.

```
python tools/gamedata.py actions            write dashboard/data/rig/actions.json
python tools/gamedata.py actions --check    build in memory, say what would change, write nothing; exit 10 if it would change
        --p4k <Data.p4k>   --mapping <MOZA.xml>   --rig <rig.json>   --out <file>   --time-limit <seconds>
```

- **Why there** (the designer's decision): it is the tool that reads the game's own control
  definitions. `check` already decides "bound", "cleared" and "game default still live" (its
  GHOST lines). **Both commands must use one function for that**, so the console report and the
  page cannot disagree. `check`'s output stays as it is, byte for byte.
- **What "bound" means, edge by edge.** The one function decides it this way:
  - The game keeps one joystick input per action. The last `<rebind>` of an action wins, and
    more than one is a `multi-bind` problem (root `CLAUDE.md` §2.5).
  - Only a `js<N>_` input counts. A rebind to another device (`kb1_`, `mo1_`, `gp1_`) leaves the
    joystick slot as it was and is named in `problems` (`other-device`).
  - A clear is a joystick prefix with nothing after it but spaces (`js1_ `).
  - An `<action>` with no `<rebind>` does not touch the action: its state is what it would be if
    the profile did not name it. The prototype crashes on one (`rebinds[-1]`), and today's
    `check` counts one as overriding the game default; it stops doing so. That is the one
    change in `check`'s behavior, and no line of its output on today's profile moves, because the
    profile has no such action.
  - A game joystick default lands on joystick 1. If an action ever has more than one joystick
    default, or one with a modifier, the first plain one is taken and the action is named in
    `problems` (`extra-default`). No action has either today (§3).
  - The same action name in two actionmaps is two actions: map and name together are the key.
- **A pure core.** `build_actions(game, profile, rig, previous)` takes the parsed game part, the
  profile's bindings, `rig.json` as a dict and the existing list (or none), and returns the
  document. It opens no file. The command and the tests wrap it. This is what lets the tests run
  without the game.
- **The archive is opened so that it is in nobody's way.** With read, write and delete sharing:
  on Windows through `CreateFileW` and `msvcrt.open_osfhandle`, the way
  `dashboard/scdash/winutil.py` `open_shared()` does (copy the method; `tools/` does not import
  the dashboard), elsewhere a plain `open`. A plain open would block the launcher's delete,
  rename or swap of the archive for as long as it is held (§3). One guarded branch with a
  fallback is within `tools/CLAUDE.md`'s "no Windows-only APIs": the tool still runs on every
  system. The archive is opened once, read and closed. `check` and `catalog` get the same opener.
- **The archive's directory is read in pieces.** Today `read_central_directory()` returns all
  454 MiB of it. `load_game_data()` instead walks it with a new function,
  `find_entries(f, names)`: pieces of `CD_CHUNK` (8 MiB), each joined to the last `CD_OVERLAP`
  (256 KB) of the piece before it, so that an entry's 46-byte header, its name and its extra
  field are whole in one buffer wherever a piece ends; it stops when every name is found. The
  process stays near 60 MB (§3). `check` and `catalog` use it and print what they printed before.
- **What stays as it is, because another tool imports it:** `read_central_directory(f)`,
  `read_entry(f, cd, name)`, `zstd_decompress(data)`, `cryxml_to_tree(buf)`, `build_info(p4k)`,
  `LABELS_ENTRY`, `PROFILE_ENTRY` and `LIVE`, with their signatures and results
  (`dashboard/reference/build_reference.py`, §3). `find_entries` hands `read_entry` a small
  buffer that holds the entry's own directory record, which `read_entry` already takes.
- **Bounded reads.** Nothing the archive says about itself is trusted for a size. The directory
  must lie inside the file. A piece is at most `CD_CHUNK`. An entry whose packed or unpacked size
  is over `ENTRY_MAX` (64 MiB; `global.ini` is 10.7 MB) is an error and is not read. The zstd
  decoder is given `ENTRY_MAX` as its output limit. A read that yields no actionmap or no action
  is an error, never an empty list. The limits are new optional arguments that only this loader
  passes: `zstd_decompress(data)` called as today keeps its behavior, because
  `build_reference.py` unpacks hundreds of megabytes with it.
- **The archive must not change under the read.** The builder takes the size and the
  modification time of `Data.p4k` and of `build_manifest.id` before it opens the archive and again
  after its last read. If either moved, the result is thrown away: nothing is written, exit 15.
  (The build file can be in place before the archive is complete, §3.)
- **Exit codes, so the service can say what failed without parsing text.** Python itself exits 1
  for `sys.exit("text")` and for an uncaught exception, and 2 for a missing script or an argparse
  error (§3), so the builder's own codes start at 10:

  | Code | Meaning |
  | --- | --- |
  | 0 | Written, or nothing to change. |
  | 10 | `--check` found a difference. |
  | 11 | `Data.p4k` not found or not readable, and no existing list to keep the game part of. |
  | 12 | No zstd decoder. |
  | 13 | `rig.json` missing or not schema 2. |
  | 14 | The profile could not be read. |
  | 15 | The archive or the build file changed while it was read. |
  | 16 | Any other failure the builder caught: a damaged archive, an entry over the limit. |
  | 17 | Its own time limit was reached. |

  The loader's `sys.exit("text")` calls become exceptions of the builder's own, turned into these
  codes in one place; `check` and `catalog` catch them, print the same text and exit 1 as before.
  The last line on stderr says it in words. A code that is not in this table (1, 2, a crash) is
  the service's `error` (§5.5).
- **Its own time limit.** `--time-limit <seconds>` (none by default; the service passes its own):
  a timer thread, started before anything is read, ends the process with code 17 (`os._exit`)
  when the time is up. The child ends itself, because the service ends no process (§3, §5.5), and
  a child whose parent was killed cannot stay behind.
- **Without the game** (the archive missing, or not readable at that moment): the builder keeps
  the game part of the existing list (every action's game fields, the groups, `_meta.build`,
  `_meta.activation`) and rebuilds the profile and rig parts. It says so on the console and sets
  `_meta.game_read` to false. A profile action the kept list does not hold cannot be judged (the
  list holds the 769 listed actions, not all 1,104): it goes to `problems` as `unchecked`, not as
  `unknown`. With no existing list and no game: exit 11. A clone on another machine has no list
  (there is no tracked copy), so there this path always ends in 11.
- **Writing:** the folder is made when it is missing. The file goes through a temporary file in
  the same folder and a rename, retried for about two seconds while a reader holds the old file,
  as `regen_cards.py`'s `write_atomic` does. UTF-8, LF, one action per line (the mockup's `dump()`
  shows the layout). A run that changes nothing leaves the file and its `generated` date alone.
  Temporary files a killed run left are swept at the next run.
- **It says what it cost.** The command's last line on stdout is its own wall time and peak
  working set ("done in 0.61 s, peak 58 MB"; the peak from `GetProcessMemoryInfo` on Windows,
  `resource.getrusage` elsewhere). The service keeps the child's last lines for its log, so the
  figures of a real start-up can be read there without the service looking into the child.
- `tools/regen_cards.py` is not touched. It does not call the builder.

### 5.2 What is listed, and how it is sorted

1. **Every action that has a name in the game's menu, in every actionmap.** An action with no
   menu name is listed only when it touches the stick: the profile names it, or its game
   joystick default is live. The rest are counted (`hidden`).
2. **Groups are the game's own**, one per actionmap, in the game's order, named by the
   actionmap's `UILabel` ("Flight - Movement"). An actionmap without one keeps its internal name
   and `unnamed: true`. Four actionmaps share the name "On Foot - All"; the page tells them apart
   by adding the internal name (§6.2).
3. **Where a group belongs** (`SCOPE` in the builder; the mockup's `build.py` has the full
   table). It no longer decides what is listed. It decides which part of the rail a group is in,
   how its rows are marked, and whether "Room" is worked out:
   - `ship`, the pilot's seat: `seat_general`, `spaceship_general`, `vehicle_mfd`,
     `spaceship_view`, `spaceship_movement`, `spaceship_quantum`, `spaceship_docking`,
     `spaceship_targeting`, `spaceship_targeting_advanced`, `spaceship_target_hailing`,
     `spaceship_radar`, `spaceship_scanning`, `spaceship_mining`, `spaceship_salvage`,
     `spaceship_weapons`, `spaceship_missiles`, `spaceship_defensive`, `spaceship_auto_weapons`,
     `spaceship_power`, `spaceship_hud`, `lights_controller`, `vehicle_mobiglas`, `stopwatch`,
     `IFCS_controls`.
   - `seat`, other seats and the camera: `turret_movement`, `turret_advanced`,
     `view_director_mode`.
   - `off`, everything else: on foot, E.V.A., ground vehicles, menus, spectator, tools. Played on
     the gamepad; the rig binds nothing there by design.
   - An actionmap of the game that is in none of the three is `new`: shown with the `seat`
     groups, tagged, named in `_meta.unsorted`, and the builder prints a warning. A patch that
     adds an actionmap is therefore seen at once.

### 5.3 The file: `dashboard/data/rig/actions.json`, schema 1

About 155 KB today. Top level: `_meta`, `scopes`, `groups`.

**`_meta`**

| Field | Type | Meaning | How it is known |
| --- | --- | --- | --- |
| `schema` | int | 1. | Builder. |
| `generated` | `YYYY-MM-DD` | The day a hash last moved. | Builder. |
| `generated_by`, `doc` | string | "tools/gamedata.py actions (do not edit by hand)"; `dashboard/RIG.md`. | Builder. |
| `build` | object | `{version, branch, change, date}` of the build the game part was read from, e.g. `{"version": "4.10.201.48085", "branch": "sc-alpha-4.10.0", "change": "13220821", "date": "Wed Nov 18 2026"}`. | [game] `build_manifest.id`. |
| `game_read` | bool | True when this run read the game's files; false when it kept the game part of the list before it. The service never records a list with false as current (§5.5). | Builder. |
| `previous` | object or null | `{version}` of the build the list was made for before this one; null when there was no earlier list. | The existing list (§5.5). |
| `removed` | list | Actions the earlier build's list held and this build does not have: `[{group, id, label, state}]`. Empty normally. | The existing list and [game]. |
| `sources` | object | In words, how each kind of fact is known: `game`, `profile`, `rig`, `scope`. The page shows `game` as the source line's tooltip. | Builder text. |
| `states` | object | The meaning of `bound`, `unbound`, `stock`, `cleared`, one sentence each. `cleared`: "MOZA.xml removes the game's joystick default for it and binds nothing." `unbound`: "Nothing on the rig is bound to it: the game gives it no joystick default, and MOZA.xml does not name it or only keeps its joystick slot empty." | Builder text. |
| `activation` | object | The game's own activation modes: `{name: {press, hold, release, taps, press_after, release_within, words}}`. `words` is one line for the modes whose behavior is understood (`tap`, `press`, `delayed_press` and its kin, `double_tap`, `hold`), with the game's own timings in it ("held for 0.25 s, then it fires once"); an empty string for the rest. | [game] the `ActivationModes` element; the wording [ref] root `CLAUDE.md` §2.3. |
| `hash` | object | 12 hex digits each: `game` (the actionmaps and actions as parsed, with their resolved names and descriptions, and the activation table, so that a patch that only rewords a name moves it), `profile` (`MOZA.xml`'s bindings as parsed), `rig` (the parts of `rig.json` used: `maps`, and each row's id, inputs, buttons, unbound flag and modes), `tables` (`SCOPE` and the texts), `code` (the builder's code, the way `rig.json` hashes its own). | Builder. |
| `counts` | object | `groups`, and per scope and in total: `groups`, `actions`, `named`, `listed`, `bound`, `unbound` (listed and not bound), `stock`, `cleared`, `hidden` (no menu name, not listed), `new`. **Define `unbound` over listed actions**; the mockup's file counts hidden ones in it, which is wrong. | Builder. |
| `unsorted` | list of string | Actionmaps not in `SCOPE`. Empty normally. | Builder. |
| `problems` | list | What `check` reports as UNKNOWN, WRONG-MAP or MULTI-BIND, and what else the builder cannot place, as data: `[{kind, map, action, inputs, defined_in?}]`. `kind` is `unknown`, `wrong-map`, `multi-bind`, `no-row` (a bound input no row of `rig.json` carries), `other-device` (a rebind to a keyboard, mouse or gamepad input), `extra-default` (the game gives the action more than one joystick default, or one with a modifier) or `unchecked` (the game's files were not read and the kept list does not hold the action). Empty normally. After a patch that renames a bound action, this is how the page says so. | `MOZA.xml` against [game] and `rig.json`. |

**`scopes[]`**: `{id, name}` for `ship` ("In a ship"), `seat` ("Other seats and cameras"), `new`
("New in this build, not sorted yet"), `off` ("On foot, ground, menus"), in that order.

**`groups[]`**, one per actionmap, in the game's order (all 50, also those with nothing listed):

| Field | Type | Meaning | How it is known |
| --- | --- | --- | --- |
| `id` | string | The actionmap's name: what goes in `<actionmap name="...">`. | [game] |
| `name` | string | The game's menu name for it; the id when it has none (`unnamed: true`). | [game] |
| `scope` | string | `ship`, `seat`, `off` or `new`. | `SCOPE`. |
| `counts` | object | As in `_meta.counts`, for this group. | Builder. |
| `modes` | object or null | `{live, dead, unknown}`: lists of operator mode ids, copied from `rig.json`'s `maps`. **Null when `rig.json` has no entry for the actionmap** (it has entries only for the maps `MOZA.xml` binds in). Absent on `off` groups. | `rig.json`, which rests on quoted sentences of the docs. |
| `room` | object | Which controls could carry an action of this group (§5.4). **Absent on `off` groups:** no room is looked for where the rig binds nothing by design. | `rig.json`. |
| `actions` | list | The listed actions, in the game's order. | below |

**`groups[].actions[]`**

| Field | Type | Meaning | How it is known |
| --- | --- | --- | --- |
| `id` | string | The action's name: `<action name="...">`. Unique within its group, not across groups (`v_pitch` exists for ships and for ground vehicles). | [game] |
| `label` | string | The game's menu name; the id when it has none (`hidden: true`). | [game] |
| `desc` | string or absent | The game's description, when it has one that is not the label again. | [game] |
| `act` | string | The game's stock activation mode (`tap`, `press`, `delayed_press`, `hold`, `smart_toggle`...), or its trigger flags joined (`press+release`), or `""`. The mode is read from the attribute in any letter case (`activationMode`, `ActivationMode`, `activationmode`, §3): as `gamedata.activation()` gives it once stage 0 is in. | [game] |
| `press` | bool | The game's file gives the action a trigger: `act` is not empty. | [game] |
| `analog` | bool | The action takes an analog value: it has an `optionGroup`, or one of its stock defaults is an axis (`x`, `y`, `z`, `rotx`, `roty`, `rotz`, `slider<n>`, `maxis_*`, `thumb*`). An action can be both (`v_strafe_forward`), one, or neither. There is no `kind`: the first draft's "axis or button" called seven bound buttons axes (§3). | [game] |
| `keys` | object or absent | The game's stock bindings: `{kb: [...], mouse: [...], pad: [...], js: [...]}`, a key only when non-empty. **Sorted by the input's own name, not by the attribute it stands in:** `mouse<n>`, `maxis_*` and `mwheel_*`, with or without a modifier, go under `mouse`, because the game's file writes many of them in its `keyboard` attribute (§3). The mockup merges the two as `kbm` and so writes "Keyboard MOUSE3". | [game] |
| `state` | string | `bound`, `unbound`, `stock` or `cleared` (`_meta.states`). **`cleared` only when the game has a joystick default for the action**, which the profile removes. A clear on an action without one is `unbound` with `slot_cleared`. | `MOZA.xml` and [game], by the function `check` shares. |
| `input` | string | `bound` only: the profile's input, `js2_button57`. | `MOZA.xml`. |
| `mode` | string or absent | `bound` only: the `activationMode` the profile sets, when it sets one. | `MOZA.xml`. |
| `row` | string or absent | `bound` only: the id of the `rig.json` row that carries the input. Absent when no row does: the list is still written, with a `no-row` entry in `_meta.problems` (the two files are out of step; `regen_cards.py` puts it right). | `rig.json`. |
| `stock` | object | `stock` only: `{input, row?, with?}`: the game's joystick default as it lands on joystick 1 (`js1_button1`; the first plain one, §5.1), the rig row that sends it (absent when the rig has none, e.g. `js1_hat1_up`), and the `map/action` names the profile binds to the same input. | [game], `rig.json`, `MOZA.xml`. |
| `cleared` | object | `cleared` only: `{input, row?}`: the game default that was removed, always present. | [game], `rig.json`. |
| `slot_cleared` | `true` or absent | `unbound` only: `MOZA.xml` names the action and keeps its joystick slot empty, though the game gives it no joystick default (an earlier version of the profile bound it; loading a profile is an overlay, root `CLAUDE.md` §2.5). Listed under Not bound, with Room. | `MOZA.xml` and [game]. |
| `new` | `true` or absent | Not in the earlier build's list (§5.5). | The existing list. |
| `hidden` | `true` or absent | No name in the game's menu. | [game] |

Examples (2026-11-28, after that morning's binding change; the fields as this brief defines them,
which the mockup's file does not all have):

```json
{"id": "v_ifcs_toggle_esp", "label": "E.S.P. - Toggle On / Off (Press)", "act": "smart_toggle", "press": true, "analog": false, "state": "unbound"}
{"id": "v_ifcs_vector_decoupling_toggle", "label": "Enable / Disable decoupled mode", "desc": "Switch between coupled or decoupled mode", "act": "tap", "press": true, "analog": false, "keys": {"kb": ["c"], "pad": ["b"]}, "state": "unbound", "slot_cleared": true}
{"id": "v_autoland", "label": "Autoland", "desc": "Activate Autoland", "act": "delayed_press", "press": true, "analog": false, "keys": {"kb": ["n"], "pad": ["dpad_down"], "js": ["button12"]}, "state": "bound", "input": "js2_button10", "row": "js2-10"}
{"id": "v_toggle_landing_system", "label": "Landing System (Toggle)", "act": "tap", "press": true, "analog": false, "keys": {"kb": ["n"], "pad": ["dpad_down"], "js": ["button12"]}, "state": "cleared", "cleared": {"input": "js1_button12", "row": "js1-12"}}
{"id": "v_weapon_preset_attack", "label": "Weapon Preset - Fire", "act": "all", "press": true, "analog": false, "keys": {"mouse": ["mouse1"], "pad": ["triggerr_btn"], "js": ["button1"]}, "state": "stock", "stock": {"input": "js1_button1", "row": "js1-1", "with": ["spaceship_weapons/v_weapon_preset_fire_guns0", "spaceship_mining/v_toggle_mining_laser_fire", "spaceship_salvage/v_salvage_toggle_fire_focused"]}}
{"id": "v_pitch", "label": "Pitch", "act": "", "press": false, "analog": true, "keys": {"pad": ["thumbry"], "js": ["y"]}, "state": "bound", "input": "js1_y", "row": "js1-y"}
{"id": "v_strafe_forward", "label": "Throttle - Increase", "act": "press+release", "press": true, "analog": true, "keys": {"kb": ["w"]}, "state": "bound", "input": "js2_roty", "row": "js2-ry"}
{"id": "v_salvage_reset_gimbal", "label": "Salvage Mode Gimbal Reset", "act": "press", "press": true, "analog": false, "keys": {"kb": ["lalt+g"]}, "state": "bound", "input": "js1_button16", "row": "js1-16"}
{"id": "moveforward", "label": "Move Forward", "act": "hold", "press": true, "analog": false, "keys": {"kb": ["w"]}, "state": "unbound"}
```

A group's head:

```json
{"id": "spaceship_mining", "name": "Vehicles - Mining", "scope": "ship",
 "counts": {"actions": 10, "named": 10, "listed": 10, "bound": 9, "unbound": 1, "stock": 0, "cleared": 0, "hidden": 0, "new": 0},
 "modes": {"live": ["mining"], "dead": ["combat", "missile", "scan", "salvage"], "unknown": []},
 "room": {"known": true,
          "buttons": {"free": ["js1-2", "js1-5", "js1-15", "js1-57-59", "js2-22"], "maybe": [{"row": "js2-7", "modes": ["mining"]}]},
          "axes": {"free": ["js2-z-rz", "js2-dial", "js2-rx"], "maybe": []}}}
```

### 5.4 "Room": which controls could carry an action

Computed per group, in the builder, from `rig.json` and the game's live defaults (so it is tested
in Python and the page only draws it). `buttons` are rows with button numbers, `axes` rows
without. **Not computed for `off` groups.**

A row that carries a live game default of a `ship` or `seat` group (an action of state `stock`
whose `stock.row` is this row) counts, for these rules, as `primary` in every mode that group is
live in, and as `unknown` in the modes that group leaves unknown, or in every mode when `rig.json`
has no entry for that group. It never lowers a cell: `primary` and `variant` stay. Today one row
is concerned, the trigger with *Weapon Preset - Fire*, and no result changes **[counted by the
review]**. This comes before rule 1.

Let *live* be the modes the group is live in and *unknown* the modes the docs leave open
(`groups[].modes`). For each row of `rig.json`:

1. `unbound: true`: **free**. Nothing is bound to it in any mode.
2. The group has no known live mode (`modes` is null, or `live` is empty): stop here. Only rule 1
   applies, `room.known` is false, and `maybe` stays empty. This is the case for every actionmap
   the rig data knows nothing about: the MFDs, target hailing, the stop watch, the turret and
   camera maps, and any `new` one.
3. The row is `primary` or `variant` in a live mode: busy. Not listed.
4. The row has no `primary` or `variant` cell at all, has `unknown` cells, and every one of them
   is a live mode: busy. It is bound, so it acts somewhere, and wherever it may act the group is
   live. (The star map key against an always-live group.)
5. Otherwise collect the doubt: the live modes where the row is `unknown`, and the group's
   unknown modes where the row is not `none`. No doubt: **free** (idle in every mode the group is
   live in). Some doubt: **maybe**, with those modes named.

What this gave on 2026-11-28: an always-live group (movement, power, view...) has four free
button rows, all with nothing bound (the two base levers, the rocker's rest, the lever detents)
and no bound button that is idle in every mode. *Vehicles - Mining* has 17 bound buttons idle in
Mining mode, the right hat's left direction among them, which is what root `CLAUDE.md` §4 says by
hand. So the answer for ESP is the honest one: the rig has no spare momentary button in every
mode, and the page says exactly that.

**The page must not say more than this.** "Free" on the page is rule 1 or rule 5 with no doubt.
A `maybe` is shown as "not known", with its modes. A group with `room.known` false gets the
sentence "The rig's tables do not say in which operator modes this group is live". An `off`
group gets "Not looked for" (§6.4).

**Which list an action reads** is the page's affair (§6.4): `room.buttons` when the action has a
trigger (`press`), `room.axes` when it takes an analog value (`analog`), both when it is both.

**Deliberately left out:** sharing a press between a tap and a hold. The rig does it three times
(root `CLAUDE.md` §2.3), and it would be the only way to add an always-live action without moving
one. But `rig.json` does not say which controls are momentary: an encoder click cannot be held, a
lever position is held always. A list of "open halves" would include those. And a share changes
how a key the user already uses feels, which is their decision. If it is wanted later, `rig.json`
first needs a physical kind per control.

### 5.5 Staying current: one step of the service's start-up

The user, 2026-11-28: "i want the service to refresh it by itself and not rely on a claude
session running externally", and then: "it only needs to refresh itself when it first starts up,
which is a small CPU penalty as it checks to make sure it has latest and correct bindings and
all that, which is a good thing i think as part of its start up routine".

So the service checks the list **once, at start**, and nothing watches for changes while it
runs. A new module, `scdash/actions.py`, holds the step; it uses the standard library only.

**What it checks.** Six files: the game's `build_manifest.id` and `Data.p4k` (size and time only:
the service itself never opens the archive), the profile (`config.REPO_ROOT / "MOZA.xml"`), the
rig data (`web/rig/rig.json`), the builder (`tools/gamedata.py`) and the list itself
(`data/rig/actions.json`). The game's folder is the service's own: `settings["live"]`, else
`config.default_live()`; with neither, the step fails with `no-game`. Beside the list sits a
small record of the last check, `data/rig/actions.state.json`:

```json
{"schema": 1, "checked": "2026-11-28T19:19:05Z", "result": "built", "code": 0, "took_ms": 640,
 "list": {"size": 153201, "mtime_ns": 1795979945000000000, "build": "4.10.201.48085", "generated": "2026-11-28", "game_read": true},
 "inputs": {"manifest": [413, 1795900000000000000], "archive": [159686569984, 1795900900000000000],
            "profile": [41872, 1795979000000000000], "rig": [91544, 1795978000000000000],
            "builder": [24310, 1795970000000000000]}}
```

(each input as size and modification time; no path is stored). `result` is `built` (the child
ran and read the game's files), `kept-game` (it ran and kept the game part of the list before
it) or `failed`.

**The rule.**

1. The record exists with schema 1, its `result` is `built`, its `list.game_read` is true, the
   list is there with the recorded size and time, and each of the five inputs has its recorded
   size and time: **keep the list**. A normal start ends here, after six stats and one read of a
   file under 1 KB.
2. Anything else (no record, no list, any size or time different, a last result that was not
   `built`): **build**, by running the builder as a child process (below).
3. Then write the record: the result, the exit code, the time it took, and the list as it now is
   on disk. **The inputs are recorded as they are now only after a `built`.** After a `failed` or
   a `kept-game` they stay as they were at the last `built` (absent when there never was one), so
   the next start builds again. A list whose game part was not read is never "current": that is
   what keeps a start that met a missing, locked or half-written archive from fixing an old
   build's list in place for good.

A file whose time changed and whose content did not (a fresh checkout) costs one build, under a
second. That is accepted in place of hashing the inputs at every start.

**How the build runs.**

- **When:** after the HTTP server is listening and the log has been read once
  (`_first_read_done`), so it cannot delay the first request or the first read. If the first
  read has not finished 30 s after start, the step runs anyway.
- **Where:** a daemon thread (`scdash-actions`) does the stats and waits for the child. It never
  holds the service's lock while it waits.
- **How a result reaches the page.** A message goes out only from `_publish`, when `_dirty` is
  set, and with no game the loop's next turn can be 10 s away (§3). So each time the block
  changes (`checking` to `building`, then to `ready` or `failed`), the thread takes the lock,
  stores the block, sets `_dirty` and publishes the way a change from the page does
  (`_after_change`): at once, except while the reader is catching up on a large log, when the
  loop's own next message carries it. Each change of the block costs one save of `state.json`,
  like any other message.
- **Before the child:** the service makes `data/rig/` when it is missing, and looks at the paths
  of the list and of the record with `link_on_the_way()`. A junction or a link on the way: no
  child is started, and the result is `failed` with `error`, logged once. The child knows nothing
  of the service's rule that nothing is written through a link, so the service checks for it.
- **The child:** `[sys.executable, <REPO_ROOT>/tools/gamedata.py, "actions", "--p4k",
  <LIVE>/Data.p4k, "--mapping", <REPO_ROOT>/MOZA.xml, "--rig", <web>/rig/rig.json, "--out",
  <data>/rig/actions.json, "--time-limit", "30"]`, no shell, `stdin` closed, `stdout` and `stderr`
  to pipes of which the last 2 KB are kept for the service's log, `CREATE_NO_WINDOW` and
  `BELOW_NORMAL_PRIORITY_CLASS` on Windows, the repo root as its folder. Not `python -I`: the
  zstd package may be in the user's site folder.
- **Why a child and not the service's own code:** the read's memory (about 60 MB, 524 MiB if the
  directory were not read in pieces) never enters the service; its parsing does not hold the
  service's interpreter; and the service itself imports nothing outside the standard library.
- **Bounded, and the service ends no process.** Nothing in `scdash/` may signal or end a process,
  its own children included (`NothingEndsAProcess`, §3), so the child ends itself: it is given
  `--time-limit` = `ACTIONS_BUILD_SECONDS` (30, in `config.py`) and exits 17 when that is up
  (§5.1). The service waits for it `ACTIONS_BUILD_SECONDS` + `ACTIONS_WAIT_GRACE_SECONDS` (5) at
  most. Past that it stops waiting, logs the child's process id, and the result is `timeout`. The
  pipes are read, and closed, by a reader thread each: on Windows a close from another thread
  waits for a read in progress [seen 2026-11-28, 3.5 to 5 s, until the child wrote or ended], so
  each reader closes its own end once its read returns, at once for a child that has exited. A
  child that ignores its limit keeps its two readers until it is ended by hand. One build per start, never a retry loop. A stop of the service
  does not wait for a running child and does not touch it: the child ends by itself within its
  limit, and because nothing was recorded, the next start builds again.
- **What an exit code means to the service.** 0, and the list is on disk afterwards: `ready`;
  the service reads the list (below) and records `built` when the list's `game_read` is true,
  `kept-game` when it is false. 11 `no-game`, 12 `no-zstd`, 13 `no-rig`, 14 `no-profile`, 15
  `busy`, 16 `error`, 17 `timeout`. **Every other code is `error`:** 1 and 2 are Python's own (a
  traceback, a `gamedata.py` that does not know the command), a negative or very large one is a
  crash. An exit 0 that leaves no list is `error` too. A builder that is not there is
  `no-builder`, and no child is started. Code 10 never comes back: the service does not pass
  `--check`.
- **What the service reads from the list.** After a child that exited 0, the step's thread opens
  the list as the server would (at most 1 MiB), parses it with `json.loads`, and takes
  `_meta.build.version`, `_meta.generated` and `_meta.game_read`, each checked for its type and
  cut to 40 characters. A list that cannot be read that way is `failed` with `error`. Nothing
  else of the file stays in memory. At a start that keeps the list, the three come from the
  record. No text of the child is ever parsed.
- **Read-only toward the game:** the child opens `Data.p4k` and `build_manifest.id` for reading,
  with full sharing and in bounded pieces (§5.1), and writes only under `data/rig/`. The service
  takes the two files' sizes and times and opens neither.
- **Measured** (§3): 0.31 to 0.38 s for the game read on a warm cache, 58 MB with the directory
  read in pieces. **The Worker measures** the whole child (wall time and peak working set, from
  the service's side) with a warm cache and the game not running, and with the game running if
  it happens to be, and the service's own private working set before and after the step (budget
  30 MB, BUILD-HISTORY §9). Targets for the child: under 3 s and under 100 MB. A cold cache (the first
  run after a restart of Windows) and a game that is loading or in the PU are the user's to
  arrange: stage B's brief lists them under "With the user". The figures go into
  `dashboard/CLAUDE.md` with their date.

**Tests and replays.** Every test instance and every replay is a real service with a fresh data
folder, whose game folder is the real install (§3). Without a switch each of them would run the
real builder on the real archive. One environment variable, read once when the service is made,
decides:

| `SCDASH_ACTIONS` | The step |
| --- | --- |
| unset or empty | The real builder, `tools/gamedata.py`. |
| `off` | No step: no stat, no child, no `service.actions` block. The route answers from whatever list is in the instance's own data folder (a 404 without one). |
| a path to a script | That script in place of `tools/gamedata.py`, with the same arguments. For tests. |

- `tests/test_service_helpers.py` sets `off` for the test process itself and for every process
  it starts (`cli()`, `Instance.spawn()`); a test of the step or of the page's states sets a
  stand-in script. **No test starts the real builder through the service.** The tests of the
  builder itself call `tools/gamedata.py` (§10).
- **Why not a key in `config.json`** (the reviewer's decision, open to change): that file is in
  the data folder, which every account on the PC can write (BUILD-HISTORY §8), and the key would name a
  program for the service to run.
- **A replay runs no step** (the reviewer's decision, open to change): its data folder is
  temporary, and it must not build. With the variable unset, its route serves the default data
  folder's list (`config.DATA_DIR / "rig" / "actions.json"`), read-only, when there is one, and
  its message carries a `ready` block read from that list once, at start. With `off` (every
  test), or with no such list: no block, and a 404.

**The zstd decoder.** Both game files are zstd-packed. The service stays standard-library; the
child needs a decoder: `compression.zstd` on Python 3.14 and later, else the `zstandard`
package. This PC's Python is 3.12.10 with `zstandard` installed **[seen]**. With neither, the
child exits 12 and the page says "Python has no zstd decoder (install the zstandard package)".
The Worker checks that the interpreter the service is started with can import one, and says
which in the report, by version and never by path (§8). A decoder written in Python was
considered and rejected (§13).

**What the service tells the page.** The message's `service` block gains `actions`:

```json
{"state": "ready", "rev": 2, "has_list": true, "build": "4.10.201.48085", "generated": "2026-11-28", "reason": null}
```

| Field | Values |
| --- | --- |
| `state` | `checking` (start-up, the step has not finished), `building` (the child is running), `ready` (kept or built), `failed` (the build failed or ran out of time). |
| `rev` | An integer that goes up each time the list on disk was replaced (the step compares the list's size and time before and after the child). The page fetches the list again when it differs from the `rev` it fetched under. |
| `has_list` | Whether a list is on disk (after a failure: the last good one). |
| `build`, `generated` | The list's own, as the step read them (above); null without a list. |
| `reason` | With `failed`, one of a fixed set of words: `no-game`, `no-zstd`, `no-rig`, `no-profile`, `no-builder`, `busy`, `timeout`, `error`. The page turns each into a sentence. **No path and no text of the child reaches the page;** its last lines go to the service's log. |

`STATE.md` gets the block. `Service.status()`, and so `/api/status` and `status --json`, gains
`actions`: the block, and the record's `result`, `code` and `took_ms`. No path.

**What is new in a patch.** When the installed build differs from the build in the existing
list, the builder compares: a named action listed now that the old list did not have in the same
group gets `new: true`; one the old list had and the game no longer has goes to `_meta.removed`;
`_meta.previous` names the old build. A later run on the same build keeps `previous`, `removed`
and the `new` flags from the existing list (they cannot be recomputed). With no existing list,
or one of another schema, there is no `previous` and no flag. The flags last until the next
build change.

**What "at start only" means in practice.** The service starts at logon. A game patch installed
while the PC stays on is picked up at the next start of the service, not before. Until then the
page says so: it compares `state.session.version` (the running game, from the log) with the
list's build, and when they differ it shows "The game is now build X. This list was read from
build Y. It is checked again when the dashboard's service next starts." Rule 3 is what makes that
sentence true: a start that found the archive missing, locked or changing records nothing as
current. The same holds for a binding change made while the service runs: after
`python tools/regen_cards.py`, restart the service (`python dashboard/scdash.py stop`, then
`start`); the page reloads itself when the service does. A session may instead run
`python tools/gamedata.py actions` by hand, which writes the same file; the page then shows it
after its next reload.

### 5.6 Serving

`/rig/actions.json` is served from the data folder (`<data>/rig/actions.json`), as JSON, with
every rule `rig.json` has: a plain folder and a plain file (`server._plain` on both: no
junction, no link, a single hard link), the size limit `config.MAX_RIG_FILE_BYTES` (1 MiB), read
from disk at each request, and a 404 for anything else.

**It is a route the service registers, not an entry of the server's file table.** `Server.files`
maps a path to a file under `web_dir`, and `_file` checks `web/rig` (§3); the `Server` does not
know the data folder and does not need to. `Service._register()` adds
`server.route("GET", "/rig/actions.json", fn, READ)`. `fn` makes the checks above on
`<data>/rig/` and on the file and returns `200, (bytes, "application/json; charset=utf-8", ())`,
the shape `_file` returns. The route exists whether or not the file does: a request before the
first build gets a 404. `data/rig/actions.state.json` has no route and is never served. The
server's own table, `rig_files()` and its name rule are not changed.

(`config.MAX_RIG_FILE_BYTES`' comment, which an earlier draft of this brief asked to have
corrected, already says "rig.json 89 KB" **[seen 2026-11-28 by the review]**: nothing to do.)

## 6. The page

All of it is inside the Find page of the Rig reference (`web/app.js`, the `rig*` code;
`web/style.css`). The user: "yes agree inside of Find is perfect". The head (tabs, key, mode
filter) does not change.

The list is fetched the first time the Actions list or a bridge (§6.5) needs it
(`cache: "no-cache"`), and again when `service.actions.rev` has changed since; never before, and
nothing here runs on the tick.

**How the section hears of a message.** `vReference(m)` is called on every message while the
reference is the view, and the module's `payload` holds the last message (§3). That is the hook:
there the section is handed `payload.service.actions` and `payload.state.session.version`,
compares them with what it last drew, and redraws only the source line and the notices, or
fetches the list again. Nothing is added to `render()` or to the tick.

### 6.1 Find's bar

```
[ search box, as today ] [ CONTROLS 96 | ACTIONS 769 ]                 hint, right-aligned
```

- A two-button switch (`.seg`), 50 px high like the search box, 18 px capitals, the count in
  lighter weight after each name; the pressed one cyan with a 3 px cyan line under it, the same
  pressed look as the mode filter. `aria-pressed` on both. Counts: the rig's rows, and every
  listed action (`counts.total.listed`, 769 today: the 753 the game names and the 16 unnamed ones
  that touch the stick), so the number is the sum of the rail's three parts. Until the list is
  loaded the second count is left out.
- The hint reads "Click a row to see it on its diagram" on Controls and "Click an action to open
  it" on Actions. The search box's placeholder: "A number or a word" and "A word, or a button
  number".
- The choice is kept while the reference stays mounted, with the page, filter and open row
  (§ "The rig reference" in [`../../CLAUDE.md`](../../CLAUDE.md)). The typed text is kept across
  the switch.

### 6.2 The Actions list

```
[ALL 431][▮ BOUND 119][┄ NOT BOUND 310][GAME DEFAULT LIVE 1][CLEARED 1]      Game files · build 4.10.201.48085
┌ rail ───────────────────────┐ ┌ list ────────────────────────────────────────────┐
│ IN A SHIP · BOUND / ALL     │ │ FLIGHT - MOVEMENT  26 OF 103 BOUND   Live in every operator mode │
│ All ship groups   119 / 431 │ │ BOUND · 26                                        │
│ Vehicles - Seats…   8 / 28  │ │ [ Y ] Pitch  Stick · Stick forward / back         │
│ Flight - Movement  26 / 103 │ │ [10 ] Autoland [HOLD] Throttle · AP key        ✓  │
│ …                           │ │ NOT BOUND · 76                                    │
│ OTHER SEATS AND CAMERAS     │ │ [ – ] E.S.P. - Toggle On / Off (Press)            │
│ ON THE GAMEPAD, NOT THE RIG │ │ [ – ] Toggle VTOL  Keyboard K                     │
│ On foot, ground, menus  280 │ │                                                   │
│ ⌄ Show its 15 groups        │ │                                                   │
└─────────────────────────────┘ └───────────────────────────────────────────────────┘
```

**It opens on "All ship groups", key All,** the first time. After that it keeps what was chosen.

**The state keys** (`.akey`, 40 px high, joined like the mode filter): All, Bound, Not bound,
Game default live, Cleared, and "New in this build" only when the count is not zero. Bound and
Not bound carry a small swatch of their badge (22 x 14 px: filled, and dashed outline). One is
pressed at a time; it filters the list. **The counts are for what is in view:** the chosen group
or part, or the matches when text is typed.

**The source line**, right of the keys: "Game files · build 4.10.201.48085", 18 px condensed,
quiet. Its tooltip is `_meta.sources.game` and the day the list was built. The other states of
this line and the notices under the keys are in §6.6.

**The keys and the source line are one wrapping row.** When the line does not fit beside the keys
(portrait with the sixth key, or one of the longer wordings of §6.6), it takes a row of its own
under them, right-aligned. It is never clipped: in the mockup's portrait capture with six keys it
reads "Game files · buil" at the screen's edge (§9).

**The rail** (`.rail`), the game's groups, left: 348 px wide (330 in portrait; 420 and 380 with
the terminal off), its own scroll, a hairline on its right. Three parts, each under a caption:

1. "In a ship · bound / all": "All ship groups", then every `ship` group that lists an action,
   in the game's order (21 today).
2. "Other seats and cameras": the `seat` groups, and any `new` one with a "New" tag.
3. "On the gamepad, not the rig": one entry, "On foot, ground, menus", with the number of
   actions there (280 today), and under it a quiet line with a chevron, "Show its 15 groups".
   **The 15 groups are folded away at first.** A click on that line unfolds them (and it then
   reads "Hide its 15 groups"); choosing one of them, or typing in the search box, unfolds them
   too. The fold is kept like the rest of the section's state.

- An entry (`.rail__b`) is 30 px high (34 and 36 with the terminal off), 18 px condensed: the
  name, cut with an ellipsis and whole in its tooltip, and a count right-aligned in tabular
  figures: "26 / 103" (bound of all listed) in parts 1 and 2, the number of actions alone in
  part 3, where nothing is bound by design. In parts 1 and 2 a 2 px bar along the entry's foot
  is filled to the bound share (`--fill`, set from script with `style.setProperty`, the page's
  rule for meters). The chosen one: white, a 3 px cyan line at its left, its count and bar cyan.
  `aria-current`.
- **Groups that share a menu name show the internal name after it:** "On Foot - All · player",
  "On Foot - All · prone". A group with no menu name shows its internal name alone ("mining").
- With text typed, the first caption reads "Matches", each count is the number of matches in
  that group, groups with none are dimmed, part 3 is unfolded, and the list shows the matches of
  every group in all three parts. While text is typed **no entry is marked as chosen** until one
  is clicked: the list is not one group's. A click on an entry narrows the list, and the keys'
  counts, to that entry's matches and marks it; a second click on it shows every match again.
  When the text is cleared, the group chosen before the typing is back. (In the mockup the old
  group stays marked, with a count of 0, over a list of other groups' matches, §9.)
- Under the Mining or Salvage filter, a `ship` group the docs call dead in that mode is dimmed
  (below). Unknown or unrecorded is never dimmed. Under Flight a group is dimmed only when it is
  dead in all three of combat, missile and scan.
- **Dimmed has to be seen at a glance.** A dimmed entry (a dead group, or one without a match): its
  name and count in the third text color, no bar, and the whole entry at 55 % opacity. The
  mockup's step, from the second text color to the third and nothing else, could not be told
  apart in its captures (§9). Stage C1 looks at a capture and says whether it now can.
- The chosen entry is kept in sight when the rail scrolls. With part 3 folded the rail has 30
  lines. With the terminal on it holds about 21 of them in landscape and about 23 in portrait,
  and scrolls; in portrait with the terminal off it holds all 30. Unfolded it has 45 and scrolls
  in every layout **[seen in the captures; the unfolded rail with the terminal off was not
  looked at]**.

**The list**, right, in the page's `.rows` / `.rows__scroll` with the "More below" tag.

- Per group a heading (`.find__sec`): the game's name (with the internal name where it is
  shared), then a count in cyan, then at the right a line in plain case. It wraps under the name
  when the list is narrow.
  - `ship`, `seat`, `new`: "26 of 103 bound", and the modes line: "Live in every operator mode",
    "Live in Mining", "Live in Combat · not known: Missile, Scan", "Operator modes not known"
    (no live mode on record), or "Operator modes not recorded" (`modes` null).
  - `off`: "78 actions", with " · 2 touch the stick" when some do, and the line "On the gamepad:
    the rig binds nothing here".
- Then one section per state that has rows, each with a caption and its count. In a `ship` or
  `seat` group, in this order: "Bound · 26", "Not bound · 76", "Game default still live",
  "Game default cleared · 1" (Flight - Movement's figures; a section with no row is left out).
  In an `off` group the two that touch the stick come first: "Game default
  cleared", "Game default still live", then "Not bound". Rows keep the game's order inside a
  section.
- One column of rows; two from a list width of 1040 px (a container query on the list, so the
  terminal's state needs no rule of its own). The page's own rule gives Find's lists two or three
  columns; an action's name is longer than a control's job, so this list overrides it.
- "All ship groups" shows every `ship` group, one after another. "On foot, ground, menus" shows
  every `off` group, after one paragraph: "On foot, E.V.A., ground vehicles, menus and spectator
  are played on the gamepad: the rig binds nothing there, by design. They are listed so the
  whole game is in one place: 280 actions in 15 groups. 38 of them touch the stick: 9 game
  defaults the profile clears and 29 it leaves live."

### 6.3 An action's row

The page's own row (`li.rr`), with these parts:

| State | Badge (`.rr__n`) | Name | Hint (`.rr__h`) | Mark |
| --- | --- | --- | --- | --- |
| bound | The control's label as the diagram prints it ("57", "RY", "Slider"), the page's filled badge. | The game's label. | The device and where the control is: "Throttle · AP key". | The control's flown, unverified or trial mark for this job (below). |
| not bound, in a ship or seat group | An en dash in a dashed outline, the look an unbound control has today. | The game's label, in the normal text color: these rows are the point of the list. | The game's keyboard or mouse default when it has one: "Keyboard C", "Mouse 3". Nothing otherwise. | none |
| not bound, in an `off` group | The same dash, its outline in the quieter line color. | The game's label in the second text color: readable, and plainly not a candidate. | As above. | none |
| game default live | The label of the control that sends the default, in an outlined (not filled) badge; "js1" when the rig has no such control. | The game's label. | "game default, still live · Stick · Trigger". | none |
| cleared | An x in a quiet outline. | The game's label, in the third text color. | "game default removed · Stick 12 · Right hat ↑": always a control or an input, because `cleared` exists only where the game has a default (§5.3). | none |

- **Always name the device in the hint.** "4" is a stick button and a throttle key; the badge
  alone cannot tell them apart.
- Tags after the name, the page's `.rr__tag`: "tap" or "hold" when the control is a tap / hold
  key (`rig.json` `jobs`), "hold" when the profile sets `delayed_press`, "New" in cyan for
  `new`, "no menu name" for `hidden`, "slot kept empty" for `slot_cleared`.
- **The mark of a bound action** is the status of its own job in `rig.json`: the job in `jobs`
  that names the action; else the variant whose mode is the action's `part` in the row's
  `actions`; else the row's status. No status there, no mark.
- The name is one line, cut with an ellipsis, whole in the tooltip and whole when opened. **The
  hint gives way first:** it is cut, then left out, before the name is cut, and it never wraps
  under the name (it did in one portrait capture, §9).
- **A label that occurs more than once in its group** (§3) is followed by the action's internal
  name, quiet, in the terminal's type face: "Pitch · v_pitch_mouse", "Headlights (Enable) ·
  v_lights_off". Every row of such a set gets it. The game's label itself is not reworded.
- Pointing lights the row; nothing else moves.

### 6.4 An opened action

A click opens the row in place (a second click closes it; one open at a time). The opened row
takes the whole width of the list when the list has two columns (`column-span: all`). It adds
lines in the page's `.rr__v` form, a 7.2 em caption column and the text:

| Caption | Text | Source |
| --- | --- | --- |
| What | The game's description, or "The game gives no description" in the quiet color. | [game] |
| Press | The activation mode's name and its wording: "delayed_press: held for 0.25 s, then it fires once"; the name alone when `_meta.activation` has no wording. For an action without a trigger (`press` false): "The game's file gives it no press, hold or release trigger.", and when it is `analog`: "It takes an analog value (an axis)." **Never "a button cannot fire it"**: that rested on one flight report, and the game's own defaults have two counter-examples (§3). After it, when the profile sets a mode: " · the profile sets delayed_press". | [game], `MOZA.xml` |
| Game default | "keyboard C · gamepad b · joystick button12", or "none on any device". | [game] |
| Name | `spaceship_movement / v_ifcs_toggle_esp` in the terminal's type face, 18 px: what goes into `MOZA.xml`. | [game] |
| On the rig | Bound, or a game default that is live: the control as a chip (below). For a live default with `stock.with`: "MOZA.xml binds 3 actions to the same input. Both fire where both groups are live." For `slot_cleared`: "MOZA.xml keeps this action's joystick slot empty." | `rig.json`, `MOZA.xml` |
| Room | Not bound only. One sentence, then up to three lines of chips. | `room` |

**Room**, for an action that is not bound.

- **In an `off` group:** one quiet sentence and nothing else: "Not looked for. The rig is used
  only in ships; this group is played on the gamepad."
- **Otherwise** use `room.buttons` when the action has a trigger (`press`), `room.axes` when it
  is `analog`, and both, buttons first, when it is both (the throttle's own action is: a button
  or an axis can carry it). When it is neither, use `room.buttons` and put this sentence first:
  "The game's file does not say how this action is fired." Say "button" or "axis" accordingly.
  - The sentence: "This group is live in every operator mode, so a control has to do nothing in
    all five." or "This group is live in Mining mode." (with " (not known: Missile, Scan)" when
    the group has unknown modes) or, when `room.known` is false, "The rig's tables do not say in
    which operator modes this group is live, so only a control with nothing bound is sure."
  - "17 idle there": the free rows that are bound elsewhere, as chips. For an always-live group
    the line reads "Idle: No bound button is idle in every mode", quiet. Left out when
    `room.known` is false.
  - "4 unbound": the free rows with nothing bound, one chip per line, each with the row's own
    text after it ("Left "Slider" lever, reserved", "Power rocker at rest", "Reverse thrust
    axes, not output by the device"), because that text is why the control is empty. **That text
    wraps onto a second line when it is long; it is never cut.** In the captures it reads
    "Reverse thrust axes, n..." (§9). For an always-live action these controls are all the room
    there is, and none of them is a momentary button: only that text says so.
  - "3 not known": the `maybe` rows, each followed by "in Mining" (its doubtful modes).

A chip (`.rchip`): 30 px high, the control's label in a filled box, then where it is; its tooltip
is the device, the page and the control's job. In the Room lines chips are grouped by device,
with the device's name as a small caption before each run, always (a bound action's one chip
needs none: its row's hint names the device). A click on a chip goes to that control's page with
the row open, exactly as a click on a Find row does today.

A bound action's row also goes there when its chip is clicked. The row itself only opens.

### 6.5 The bridge from Controls

On the Controls list, when text is typed and the list is loaded or can be loaded: after the
control matches (or after "Nothing on the rig matches ..."), a heading in the lead style, "The
game's actions · 4 match · 4 not bound", with a "Show in Actions" button at its right, and up to
eight matching action rows under it, each with its group's name first in the hint. `ship` and
`seat` matches come before `off` ones. "Show in Actions" switches the list and keeps the text.
Typing "esp" is the case to try: no control, four actions.

Search on Actions: every word must occur in the action's label, internal name, description,
group name, or, when bound, its control's label, place and group. A number therefore finds the
actions bound to that button. It searches all three parts of the rail.

### 6.6 States to build

The list's own states, from `service.actions` (§5.5) and the fetch:

| `service.actions` | The list | What is shown |
| --- | --- | --- |
| `checking` or `building` | none yet (`has_list` false) | In the list's place: "Reading the game's actions…". The Controls list works. |
| `checking` or `building` | one on disk | That list, and the source line reads "Checking against the game's files…". When `rev` changes the list is fetched again and redrawn, keeping the group, key, text and open row where they still exist. |
| `ready` | fetched, schema 1 | The list; "Game files · build X". |
| `failed` | one on disk | The list, the source line amber with a triangle, "Not checked · build X", and a notice under the keys: "The list could not be checked when the dashboard started: *sentence*. This is the list read from build X on *date*." |
| `failed` | none | In the list's place, a pane: "The game's actions could not be read", the sentence, and "It is tried again when the dashboard's service next starts." No button: the page cannot start the step. |
| any | the fetch failed, or the file is not schema 1 | The same pane with "the list could not be loaded" and the page's "Try again" button, which fetches again. |
| `service.actions` absent (an older service) | whatever the fetch gives | As `ready` or as the failed fetch. |

The sentences for `reason`: `no-game` "Data.p4k was not found"; `no-zstd` "Python has no zstd
decoder (install the zstandard package)"; `no-rig` "the rig reference's data is missing or of
another version"; `no-profile` "MOZA.xml could not be read"; `no-builder` "tools/gamedata.py was
not found"; `busy` "the game's files were being changed while they were read (a patch, perhaps)";
`timeout` "reading the game's files took longer than 30 seconds and was given up";
`error` "the reader failed; the service's log has the detail".

Other states:

| State | What is shown |
| --- | --- |
| The running game is another build than the list (`state.session.version` is a non-empty string and differs from `_meta.build.version`) | The source line amber with a triangle, "Out of date · build Y", and the notice: "The game is now build X. This list was read from build Y: actions may have been added, renamed or removed since. It is checked again when the dashboard's service next starts." The list is still shown. |
| `_meta.problems` not empty | One red notice per problem under the keys, with the octagon: "MOZA.xml binds js2 button9 to spaceship_movement / v_x, which this build of the game does not have. That binding is dead." For `no-row`: "... which the rig reference has no control for: its data is older than the profile." |
| `_meta.game_read` false | The source line reads "Game files · build X · kept". Its tooltip says that the game's files could not be read at the last build, and that they are read again when the dashboard's service next starts. |
| A group with nothing in the chosen state | "Nothing in this group is cleared", in the page's empty-result style. |
| No match | "No action of the game matches "zzzz"". |
| `_meta.unsorted` not empty | The `new` groups are in the rail's second part, tagged "New"; no banner. |
| `_meta.removed` not empty | A quiet line at the foot of "All ship groups": "Gone since build X: N actions", their labels in its tooltip. |
| The longest names | "Vehicles - Multi Function Displays (MFDs)" and "Quick Keys, Interactions, and Inner Thought" in the rail (cut, tooltip); "Y Offset Negative / Spectator Freecam Focal Point Backward" as a row (cut, whole when opened). |
| Narrow (the view under 860 px) | The rail goes above the list as a scrolling strip at most five entries high, and the section scrolls as the rest of the reference does there. **Not mocked up**: build it, capture it, and say so in the report. |

### 6.7 Measurements, from the mockup

The mockup's `actions.css` is the reference; every size in it is 18 px or more and it has no
inline style. The numbers that matter:

| Part | Size |
| --- | --- |
| Switch button | 50 px high, 18 px side padding (14 in portrait), 18 px capitals, letter-spacing .1em |
| State key | 40 px high, 14 px side padding (10 in portrait); swatch 22 x 14 px |
| Keys and source line | one wrapping row; the line goes under the keys, right-aligned, when it does not fit beside them |
| Rail | 348 px (portrait 330; terminal off: landscape 420, portrait 380); entry 30 px (34 / 36 terminal off); bar 2 px |
| Gap rail to list | 16 px (12 portrait, 24 landscape terminal off) |
| List columns | 1; 2 from 1040 px of list width |
| Caption column of an opened row | 7.2 em |
| Chip | 30 px high, label box at least 40 px wide |
| Type | the reference's own tokens: 18 px captions and hints, 21 px row names (26 px with the terminal off), nothing smaller |

Colors are the page's tokens only. No new color: bound is the page's filled badge, not bound its
dashed outline, amber and red appear only with their triangle and octagon and a sentence. A dimmed
rail entry is the third text color at 55 % opacity (§6.2): an opacity, not a new color.

## 7. What happens when something fails

| Failure | Result |
| --- | --- |
| No `Data.p4k` (missing, or it cannot be opened), a list on disk | The game part is kept, the rest rebuilt, `game_read` false; exit 0. The service shows `ready`, records `kept-game`, and builds again at its next start. |
| No `Data.p4k`, no list | Exit 11; the service reports `failed`, `no-game`; the page's pane. |
| No zstd decoder | Exit 12; `failed`, `no-zstd`; the last good list stays. |
| `rig.json` missing or not schema 2 | Exit 13; `failed`, `no-rig`; the last good list stays. |
| The profile cannot be read | Exit 14; `failed`, `no-profile`; the last good list stays. |
| The archive or the build file changed while it was read | Exit 15; nothing is written; `failed`, `busy`; the last good list stays; the next start builds again. |
| A damaged archive: no directory, a directory outside the file, an entry over 64 MiB, a zstd frame that does not decode, nothing to list in what was read | Exit 16; `failed`, `error`; no read over the limits was made. |
| A bound input with no rig row | Written, with a `no-row` problem; the page shows the action with its input in the outlined badge and a red notice. |
| The profile names an action the game does not have | Written, with a `problems` entry; the page shows it in red; `check` still exits non-zero as today. |
| The child runs past its 30 s | It ends itself, exit 17; `failed`, `timeout`; the last good list stays (the child writes through a temporary file, so its end leaves no half-written list). |
| The child does not end at its limit | Five seconds later the service stops waiting and logs the child's process id; `failed`, `timeout`. The service ends no process (its pipes are closed by their readers once it ends). |
| That child writes the list after the service stopped waiting | The list on disk is new, and the route serves it, but the block stays `failed` (`has_list` as it was before, `rev` unchanged) until the next start, which builds again: nothing was recorded. Accepted (the review T047): only a child that ignores its own limit does it, and the real builder ends itself. |
| The child exits with a code §5.1's table does not have (1, 2, a crash), or exits 0 and leaves no list | `failed`, `error`. |
| The child cannot be started | `failed`, `error`. When `tools/gamedata.py` is not there: `no-builder`, and no child is started. |
| A junction or a link on the way to the list or the record | No child is started; `failed`, `error`; logged once. |
| The list the child left cannot be read by the service (over 1 MiB, not JSON, a `_meta` of the wrong shape) | `failed`, `error`. |
| The record `actions.state.json` is damaged | Treated as absent: one build. |
| The list on disk is damaged or another schema | The record does not match it, so one build; if that fails, the page's failed-fetch pane. (A record edited by hand to match a damaged list is kept, and the page shows the failed-fetch pane until an input next changes: known, and accepted.) |
| The list is held by a reader while it is replaced | Retried for about two seconds, as `write_atomic` does. |
| The service is stopped while the child runs | The stop is not held up and the child is left alone: it finishes, or ends itself within its limit. Nothing was recorded, so the next start builds again. |
| An action row names a rig row the page's `rig.json` does not have | The row is drawn with its input ("js2 button57") in the outlined badge and no chip; nothing throws. |
| A test instance, or a replay | No step (§5.5). |

## 8. Rules that are easy to break

- **One function decides bound, cleared and live default**, for `check` and for the list.
- **The service imports nothing new.** `scdash/actions.py` uses the standard library; the game's
  files are read only in the child.
- **The step never runs on the main loop's thread, never holds the service's lock while the
  child runs, and never runs twice in one start.**
- **Nothing is written outside `data/rig/`,** and nothing at all toward the game.
- **No path and no child output in the message to the page:** fixed reason words only.
- **The page computes no "room".** It draws `room`. A row id it cannot find is left out.
- **Never the word "free" for a `maybe`,** never a room list when `room.known` is false except
  the unbound controls, and no room at all for an `off` group.
- **An `off` row is never styled as a candidate,** and the text never suggests binding it.
- **Every text from the list goes in as a text node.** Action names come from the game's files;
  treat them as hostile anyway.
- **No inline style, no outside resource, nothing under 18 px, nothing on the tick, no fetch
  before the list is first wanted.**
- **Do not reword the game's labels.** Controls rows have screen wording written by hand; action
  rows show the game's own label, so the user can find it in the game's menu.
- **`check`'s console output does not change.**
- **The game's archive is opened with full sharing, read in bounded pieces and closed,** and a read
  during which it changed is thrown away. Never a plain open, and never a size taken from the
  archive without a limit.
- **A list whose game part was not read is never recorded as current.**
- **The service ends no process.** The child ends itself at its own time limit; the step has no
  `kill`, no `terminate`, no job object. `NothingEndsAProcess` passes unchanged.
- **The step publishes its own result.** It does not wait for the loop's next turn.
- **The builder's exit codes start at 10,** and the service treats every code it does not know
  as `error`.
- **No test starts the real builder through the service.** The test helpers set
  `SCDASH_ACTIONS=off`.
- **The loader functions another tool imports keep their names and their behavior** (§5.1).
- **Never "a button cannot fire it".** The page says what the game's file says, and the one
  flight report as a report.
- **No interpreter path in a tracked file or a report:** the Python version only. The path holds
  the Windows user name (§3).
- **The mockup is not the implementation.** `mock.js` is a throwaway that draws the head by
  hand and the Controls list plainly. Take the design from this file and `actions.css`.

## 9. The mockup

`dashboard/data/design/actions/` (git-ignored). Real data, the page's own stylesheet (a copy)
plus `actions.css`, one screen per address.

- `build.py`: the prototype builder. **The reference for the layout of the file and for the room
  rule, and for nothing else.** Known differences from this brief: `kind` instead of `press` and
  `analog`, with the activation mode read in one spelling only; an action whose slot is cleared
  without a game default is `cleared` there and `unbound` with `slot_cleared` here; `keys.kbm`
  instead of `kb` and `mouse`; `counts.unbound` counts hidden actions; `room` is present on `off`
  groups and ignores live game defaults; a profile action without a rebind crashes it; it loads
  the whole directory through a plain open; no `hash.code`, `removed`, `game_read`, `hidden`
  count, `no-row`, `other-device`, `extra-default` or `unchecked` problem, `new` logic, no-game
  path, exit codes or time limit; `scopes[].listed` is a leftover.
- `index.html`, `mock.js`, `actions.css`, `page.css`, `actions.json`, `rig.js`.
- `shoot.py`: headless Edge with a profile of its own in the temp folder, the page as a file,
  no port, no window. 23 screens, each at 1920 x 1080 and 1080 x 1920, terminal on and off:
  92 captures in `shots/`.

**Two rounds.** Screens `01` to `23` were captured before the user's answers, with the pilot
seat as the scope: their rail's third part is one line, their switch says "Actions 431", and
their counts are from before that morning's binding change (120 bound). Screens `30` to `33`
were captured after, with every named action: `30_everything` (the default view, part 3 folded),
`31_off_open` (part 3 unfolded, all gamepad groups), `32_off_group` (one gamepad group, an
action opened), `33_q_wave` (a search that only matches an emote).

Looked at by the designer: first round `01_movement_L-on`, `03_open_esp_L-on`,
`03_open_esp_P-on`, `04_open_mining_L-off`, `05_open_bound_L-on`, `06_all_groups_P-off`,
`08_off_L-on`, `08_off_P-off`, `10_controls_q_esp_L-on`, `20_demo_stale_L-on`; second round
`30_everything_P-off`, `31_off_open_L-on`, `31_off_open_P-on`. **Captured but not looked at:**
the rest, among them `32`, `33`, the Mining filter (`23`), the axis action (`13`), targeting
with "not known" chips (`14`) and the "new" and "problem" demos (`21`, `22`). **Not mocked up:**
the states of §6.6's first table (reading, checking, not checked, could not be read), the
"Hide its 15 groups" wording, and the narrow layout. The three `demo` screens use invented
states; everything else is the real data of that morning.

**The review's look (2026-11-28, T018).** Twelve more captures, none of them on the designer's
list: `30_everything_L-on`, `32_off_group_L-on`, `14_open_targeting_L-on`, `13_open_axis_P-on`,
`23_mining_filter_L-off`, `22_demo_problem_L-on`, `31_off_open_P-off`, `33_q_wave_L-off`,
`11_controls_q_decoupled_L-on`, `21_demo_new_P-off`, `15_mfd_P-on`, `04_open_mining_P-on`. The
other 54 of the 66 are still not looked at. What they showed, and where this brief answers it:

- **The source line is clipped** in portrait once the sixth key is there: it reads "Game files ·
  buil" at the screen's edge (`21_demo_new_P-off`). §6.2: the keys and the line wrap.
- **The reason on an unbound chip is cut off:** "Reverse thrust axes, n...", "Left "Slider" lever,
  r..." (`13_open_axis_P-on`, `14_open_targeting_L-on`). §6.4: that text wraps.
- **"Dimmed" cannot be seen:** a group dead under Mining, or without a match, goes from
  (169, 184, 198) to (147, 164, 181), sampled in `23_mining_filter_L-off` and `33_q_wave_L-off`.
  §6.2: a stronger cue.
- **A search leaves the old group marked:** "Flight - Movement 0" stays chosen over a list of two
  other groups' matches (`33_q_wave_L-off`). §6.2: nothing is marked while text is typed.
- A long row wraps its hint under the name in portrait with the terminal off ("Melee - Attack
  Heavy Right (Hold)" over "Keyboard MOUSE2", `31_off_open_P-off`). §6.3: the hint gives way.
- What held: the default view, an opened gamepad action, the "not known" chips, the problem
  notice, the bridge from Controls and "Operator modes not recorded" draw as §6 says, and rows of
  gamepad groups are plainly quieter than ship rows ((169, 184, 198) against (228, 236, 242)).

The mockup itself was not changed after the review. `13_open_axis` shows the sentence "a button
cannot fire it", and the first-round screens show Decoupled as bound: both are what this brief
no longer says.

## 10. Tests

`dashboard/tests/test_actions.py` (the reader and the builder), `test_actions_step.py` (the
service's step), `test_server.py`, `test_page_rig.py`, `test_page_static.py`,
`test_page_browser.py`. Each of these must be able to fail; name the mutation that proves it in
the report. No test depends on a tracked list: there is none. No test starts the real builder
through the service (§5.5). The numbers are kept from the first draft, which is why they are not
in order: 1 to 23 are its tests, 24 and up came with the review.

**The reader** (stage 0; always run, on elements the test builds itself):

24. `activation()` gives the mode for `activationMode`, `ActivationMode` and `activationmode`,
    the joined flags when there is no mode, and `""` for neither. `has_trigger()` and
    `is_analog()`: an action with a mode, with flags only, with an `optionGroup`, with an axis
    default and no `optionGroup`, with a trigger and an `optionGroup`, with nothing.

**The builder, without the game** (stage A; always run), on a small game part kept in
`tests/samples/actions_game.json` (invented: a few groups of each scope, named and unnamed
actions, actions without a trigger, joystick defaults, a mode in each spelling) with a built
profile and a built `rig.json`:

1. States: a bound action is `bound` with the profile's input and mode; a game default the
   profile clears is `cleared` with that default; a clear on an action without a joystick default
   is `unbound` with `slot_cleared`; an unnamed action with a joystick default is `stock`; the
   rest `unbound`. A second rebind on one action makes a `multi-bind` problem and the last one
   wins. An `<action>` with no `<rebind>` leaves the action as the game has it. A rebind to a
   keyboard input leaves the joystick slot alone and makes an `other-device` problem.
2. What is listed: every named action of every scope, `off` included; an unnamed action only
   when it is not `unbound`.
3. Counts add up: per group, per scope and in total, `listed = bound + unbound + stock +
   cleared`, `named + hidden-or-listed-unnamed = actions`.
4. The room rule, one case per rule of §5.4: an unbound row; a row live in the group's mode; a
   row unknown everywhere against an always-live group (busy) and against a one-mode group
   (maybe); a row idle in the group's modes (free); a group with no known mode (`known` false,
   `maybe` empty); no `room` on an `off` group; a row that carries a live default of a ship group
   is busy where that group is live.
5. `row` is the rig row that lists the input; a bound input no row lists gives a `no-row`
   problem and still a list.
6. An actionmap not in `SCOPE` is `new` and in `_meta.unsorted`.
7. The patch path: an old list for build A, a game part for build B with one action added and
   one removed gives `previous`, one `new`, one `removed`; a second run on B keeps all three.
8. The no-game path: with no game part given and an existing list, the result has the same game
   fields, `game_read` false, and the new profile's states; a profile action the kept list does
   not hold is an `unchecked` problem.
9. Deterministic: two builds of the same inputs give the same bytes; a build over its own output
   rewrites nothing.
10. On the real `MOZA.xml` and `rig.json` of the checkout with the sample game part: every
    `<action>` of the profile the sample knows comes out with its input.
25. `press`, `analog` and `keys`: an action with a mode, in each spelling, is `press`; one with
    an `optionGroup` is `analog`; one with both is both; `keyboard="mouse1"`, `lalt+mouse2` and
    `maxis_z` come out under `mouse`.
26. The loader on an archive the test builds itself (a small ZIP64 file with stored entries),
    with `CD_CHUNK` and `CD_OVERLAP` set small: three layouts, in which a piece ends inside the
    wanted entry's header, inside its name, and inside its extra field. Both entries are found
    each time, and no read of the directory is larger than `CD_CHUNK`. The old
    `read_central_directory()` and `read_entry()` give the same bytes on the same archive.
27. Limits: an entry that declares 8 GB packed, one that declares 8 GB unpacked, a directory
    whose offset and size point outside the file, a 10-byte file, a file of zeros. Each is the
    builder's error, and the file object that records the reads saw none over the limits.
28. The archive changes under the read (a stat that differs at the second look): nothing is
    written, and the command's code is 15.
29. Exit codes, with the command run as a process on broken inputs: 11 (no archive and no list),
    13 (no rig file; one of schema 1), 14 (a profile that is not XML), 16 (the archives of test
    27), 17 (`--time-limit 1` with a read that is made to block), 10 from `--check` after a
    binding change, and 0 with `game_read` false when the archive is missing and a list exists.
30. `read_central_directory`, `read_entry`, `zstd_decompress`, `cryxml_to_tree`, `build_info`,
    `LABELS_ENTRY`, `PROFILE_ENTRY` and `LIVE` are there, with the signatures
    `build_reference.py` calls them by.

**The builder, with the game** (stage A; skipped with a printed line when `Data.p4k` is not
there; the only tests that open the archive, and they call `tools/gamedata.py` themselves):

11. A full build into a temporary folder succeeds, has no `unsorted` and no `problems`, and
    every `<action>` of `MOZA.xml` is in it, in its actionmap's group, with its input.
12. `gamedata.py actions --check` against that build exits 0, and 10 after a binding is changed
    in a copy of the profile (a copy with a `.txt` name, outside the repo).
13. `check`'s output on the real profile is the same before and after the refactor (keep the
    old output with the test and compare the lines).
14. The loader never asks the archive for more than `CD_CHUNK` bytes of the directory in one
    read (a file object that records its reads), and the loader `check` and `catalog` use still
    finds both entries. (`catalog` itself is run by no test: it rewrites a tracked file. The
    stage's "done when" runs it once.)

**The service's step** (stage B; `scdash/actions.py`, with a stand-in for the child:
`tests/actions_standin.py`, named in `SCDASH_ACTIONS`, which does what a small file the test
writes tells it: the code to exit with, how long to sleep, the list to copy, whether to honor
`--time-limit`):

15. Record and list as recorded, the record's result `built` and its `game_read` true, inputs
    unchanged: no child is started, state `ready`.
16. No record; no list; an input's size changed; an input's time changed; the archive's size or
    time changed; the list's size changed; a record whose result is `kept-game` or `failed`; a
    record whose `list.game_read` is false: each starts exactly one child.
17. A child that exits 0 and writes a list: `ready`, `rev` one higher, the record written with
    `built` and the new sizes and times. One that exits 0 with a list whose `game_read` is
    false: `ready`, and the record says `kept-game` and keeps the inputs of the last `built`.
18. A child that exits 11 to 17: `failed` with the matching reason. One that exits 1, 2, 9 or
    255, or 0 with no list on disk: `failed`, `error`. (An exit 0 that left the old list as it was
    is the builder's "nothing to change": `ready`.) In every case the old list is byte for
    byte as it was, `has_list` is true, and the record's inputs are unchanged, so the next start
    builds.
19. A child that honors `--time-limit` (1 s in the test) ends itself: `timeout`. One that ignores
    it: the service stops waiting at the limit plus the grace (both set small), reports
    `timeout`, and its pipes are closed once the child ends; the test, which made the `Service` in its own process,
    ends that child itself.
20. A stop of the service while the child runs returns without waiting for the child, and
    nothing was recorded.
21. The step starts only after the first read, or after its 30 s; the routes answer while a
    slow child runs (a request during the child's sleep gets its answer).
22. The message carries `service.actions`, and nothing in it holds a path or the child's text
    (a child that prints a path and the user name on stderr; search the message for both).
23. A damaged record is treated as absent.
31. The step publishes its own result: with no game and the loop's next turn 10 s away, the
    stream carries the `ready` (or `failed`) block within 2 s of the child's end. While the
    reader is catching up, nothing goes out from the step.
32. The switch: with `SCDASH_ACTIONS=off` no stat is made, no child is started, the message has
    no `actions` block, and the route serves a list put into the data folder by hand. With a
    path, that script runs. Importing `tests/test_service_helpers.py` sets `off`, and a process
    started by `cli()` or `Instance.spawn()` has it.
33. A junction at `data/rig`, and a link in the list's place: no child is started, `failed`,
    `error`, one line in the log.
34. What the service reads from the list: `build` and `generated` in the block are the list's
    own; a list over 1 MiB, one that is not JSON, and one whose `_meta.build.version` is 2,000
    characters long give `failed`, `error`, or the value cut, as §5.5 says, and none of them
    can make the message fail.
35. A replay, with the variable unset and the default data folder pointed at a temporary one
    that holds a list: no child, a `ready` block, the list served; with `off`: no block. (It
    never reads `dashboard/data`.)
36. `NothingEndsAProcess` in `tests/test_service.py` passes with `scdash/actions.py` in place,
    unchanged.
37. `status` carries the block and the record's `result`, `code` and `took_ms`, and no path.

**The route** (stage B): `/rig/actions.json` is a 404 before the file exists and is served with
the JSON type and the common headers after it appears, with no restart; a hard-linked list, a
list over 1 MiB and a `data/rig` that is a junction are each a 404;
`/rig/actions.state.json` is a 404 always; the server's name rule still refuses `other.json`.

**The page, the lists** (stage C1; the browser tests' `Scene`, with `SCDASH_ACTIONS` naming the
stand-in, which copies a list built from the sample game part):

- the switch shows both counts and the Actions list; it opens on "All ship groups";
- the keys filter and count what is in view;
- the rail's counts equal the file's; part 3 is folded at first, unfolds on a click, on choosing
  one of its groups and on typing;
- two groups with one menu name show their internal names, and two actions of one group with one
  label show theirs;
- a bound action's badge is its rig row's label and its chip opens that row's page;
- an opened unbound action of an always-live group shows the unbound chips, each with its whole
  text (nothing cut: `scrollWidth` is `clientWidth`), and "No bound button is idle in every
  mode"; a `maybe` row is under "not known" and never under "idle";
- an action that is `press` and `analog` shows both room lists; one that is neither shows the
  sentence; no text on the page holds "cannot fire";
- an action with `slot_cleared` is under Not bound, is counted by that key, and has Room;
- an opened `off` action shows "Not looked for" and no chip;
- typing "esp" on Controls shows the bridge;
- with text typed no rail entry is marked; a click narrows and marks; clearing the text brings
  the old group back;
- a dimmed entry's computed opacity is 0.55 and a live one's is 1;
- in each of the four shapes, with six keys, the source line lies inside the view and none of
  its text is cut;
- nothing under 18 px and no inline style (the measuring the rig captures already do).

**The page, the states** (stage C2):

- each row of §6.6's first table: `checking` without a list, `building` with one, `ready`,
  `failed` with a list (the notice, and the sentence of each of the eight reasons), `failed`
  without;
- a `rev` that goes up makes the page fetch again and keeps the chosen group; the section hears
  it through `vReference`, and nothing was added to the tick or to `render()` (the static test);
- a `state.session.version` other than the list's build shows the out-of-date notice;
- a list with `game_read` false shows "· kept";
- a list of schema 2 shows the failed-fetch pane and leaves Controls working;
- under 860 px the rail is above the list and the section scrolls;
- nothing under 18 px, no inline style and no cut source line in any of these states.

**How it will be attacked.** A reviewer should try first: a label with markup in it; `rig.json`
and the list from different commits; a profile with an action in the wrong map, one bound twice,
one with no rebind; an actionmap the scope table does not know; a group whose every mode is
unknown; the record edited so it matches a list that is damaged; a child that writes a huge list
(over 1 MiB), that never exits, that exits 0 without writing, that exits 1 or 2; two services
started at once on one data folder; `Data.p4k` replaced by a 10-byte file, appended to while it
is read, or held open by another program with no sharing; and whether any test still passes
with the room rule's step 4 removed, with the child's own time limit removed, with the wait's
grace removed, with the before / after check removed, with the overlap set to 0, with
`SCDASH_ACTIONS` ignored, with the step's own publish removed, or with the step moved onto the
main thread.

## 11. The user's decisions

Answered on 2026-11-28, at about 11:15 AM, with a follow-up a few minutes later.

| # | Question | The user's answer | What was recommended, and what the answer costs |
| --- | --- | --- | --- |
| 1 | After a game patch, who refreshes the list? | **The service, by itself, when it starts:** "i want the service to refresh it by itself and not rely on a claude session running externally". Then: "it only needs to refresh itself when it first starts up, which is a small CPU penalty as it checks to make sure it has latest and correct bindings and all that, which is a good thing i think as part of its start up routine". | Recommended: a session does it in the patch routine. The answer costs a child process at start (only when something changed), the zstd package where Python is older than 3.14, and one consequence: a patch installed while the PC stays on is picked up at the service's next start, and the page says so until then (§5.5). |
| 2 | Which groups are in the list? | **Everything:** "scope i think should be everything honestly". | Recommended: the pilot's seat in full and the rest only where it touches the stick. The answer makes the list 769 rows instead of 527; the gamepad groups are folded away at first and marked as outside what the rig binds (§6.2). |
| 3 | Where does it live? | **Inside Find:** "yes agree inside of Find is perfect". | As recommended. |

They also said of the first round's captures: "those images look ok".

Decisions the designer made, open to change: the builder's place (`gamedata.py`); the list in
the data folder with no tracked copy; a child process for the build; stats, not hashes, to
decide at start; the room rule; no room for gamepad groups; no tap / hold suggestions; "New in
this build" flags; device names in every hint; the game's labels unworded.

Decisions the reviewer made on 2026-11-28 (T018), accepted by the lead, open to change: `press`
and `analog` in place of `kind`; a cleared slot without a game default counts as not bound;
exit codes from 10; the before / after check of the archive, and its stat among the inputs;
`SCDASH_ACTIONS` as the one switch, in the environment and not in `config.json`; a replay runs
no step and serves the default folder's list; the list's count on the switch (769, not 753); a
dimmed rail entry at 55 % opacity; nothing marked in the rail while text is typed; the internal
name after a doubled label; stage 0 before stage A, and stage C in two halves. One decision the
lead has not seen yet (§14, finding 14): the service ends no process, so the child ends itself.

## 12. Stages

Five Workers, one after the other: 0, A, B, C1, C2. None commits. Each stage's files are listed
with it; a stage touches nothing else.

| Stage | What | Files |
| --- | --- | --- |
| 0 | The reader takes the activation mode in any letter case; the catalog and the rig data regenerated | `tools/gamedata.py` (three functions), `dashboard/tests/test_actions.py` (new), `reference/SC_KEYBINDS_DATABASE_v4.10.md`, `dashboard/web/rig/rig.json`, `dashboard/reference/*.json` only if stale, a line each in `tools/CLAUDE.md` and `tools/README.md` |
| A | The builder and its command | `tools/gamedata.py`, `dashboard/tests/test_actions.py`, `dashboard/tests/samples/actions_game.json` (new), `dashboard/RIG.md`, `tools/README.md`, `tools/CLAUDE.md` |
| B | The service's start-up step | `dashboard/scdash/actions.py` (new), `dashboard/scdash/service.py`, `dashboard/scdash/config.py`, `dashboard/tests/test_actions_step.py` (new), `dashboard/tests/actions_standin.py` (new), `dashboard/tests/test_service_helpers.py`, `dashboard/tests/test_server.py`, `dashboard/STATE.md`, `dashboard/CLAUDE.md` |
| C1 | The page: the two lists, rows, opened rows, Room, the bridge | `dashboard/web/app.js`, `dashboard/web/style.css`, `dashboard/tests/test_page_rig.py`, `dashboard/tests/test_page_static.py` |
| C2 | The page: the states of §6.6, the narrow layout, the captures | the same four, `dashboard/tests/test_page_browser.py`, `dashboard/CLAUDE.md` |

Root `CLAUDE.md` is in no stage's list: a stage that needs a line there (0, A) proposes it to the
lead, because other agents edit that file. Stage A shares no file with the theme build (queue
task T001); B, C1 and C2 do (`service.py`, `config.py`, `app.js`, `style.css`, the page tests,
`STATE.md`, `dashboard/CLAUDE.md`) and run after it or before it, not beside it.

### Stage 0: the reader takes the activation mode in any letter case

- **Starts after queue task T014 is committed.** On 2026-11-28 T014 is changing
  `tools/regen_cards.py` and regenerating `dashboard/web/rig/`, `cards/` and
  `dashboard/reference/`: this stage regenerates the same files and must start from T014's
  result. The lead may fold this stage into stage A, as its first commit.
- **Goal:** `gamedata.activation()` reads the attribute in any letter case (§3). Two small
  helpers beside it, `has_trigger(action)` and `is_analog(action)`, which give §5.3's `press`
  and `analog` and which only stage A's builder will call. Test 24. The three regenerations
  below. The doc lines.
- **Read first:** this file §3 (the three rows on how an action is fired), §5.3 (`act`, `press`,
  `analog`), §14 finding 1; `tools/gamedata.py`; `tools/CLAUDE.md`; root `CLAUDE.md` §7, §8.3
  and §8.5; `prompts/CLAUDE.md`, "How a crew build is run" (the limits for heavy runs while the
  game may be running; until 2026-12-02 the plan's "How the build is run").
- **Owns:** in `tools/gamedata.py`, `activation()` and the two helpers, nothing else of the
  file; `dashboard/tests/test_actions.py` (new, with test 24; stage A adds to it); the
  regenerated files; one line each in `tools/CLAUDE.md` and `tools/README.md`.
- **What it regenerates, in this order, and what must come out:**
  1. `python tools/gamedata.py catalog` rewrites `reference/SC_KEYBINDS_DATABASE_v4.10.md`.
     Expected: exactly 22 changed lines, each gaining its Activation cell: 19 in
     `spaceship_salvage` (`press` on 11, `all` on the 8 nudges), `stopwatch_reset`
     (`delayed_press`), `stopwatch_trigger` (`tap`), `pl_hud_open_scoreboard` (`all`).
  2. `python tools/regen_cards.py` (the full run: Pillow and a headless Chromium browser, one at
     a time) rewrites `dashboard/web/rig/rig.json`. Expected: `"activation"` goes from null to
     `"press"` on the 7 bound salvage actions (rows `js1-11` to `js1-16` and `js1-24`), and
     `_meta` moves (the catalog's hash, `generated`). No image, no card (`cards/*.png`,
     `cards/*.svg`) and no row id changes: the run leaves a file alone when it already holds the
     same thing.
  3. `python dashboard/reference/build_reference.py --check`. Only if it says a table is stale:
     `python dashboard/reference/build_reference.py` (about a minute, a peak near 520 MB, it
     reads `Data.p4k`: with the game closed), and the changed tables under
     `dashboard/reference/`.
  Anything else that changes, or a run that refuses: stop and report. Then
  `python -m unittest discover -s dashboard/tests -p "test_rig.py"`, the same with
  `"test_reference.py"`, and `python tools/gamedata.py check`, whose output must be what it was
  (none of the 22 actions has a joystick default).
- **Root `CLAUDE.md`** (propose to the lead; do not edit). No statement about a binding changes.
  What may change: §2.3's sentence "Every action has a stock activation mode (the *Activation*
  column of the catalog)", since 106 actions have none in any spelling; a new item in the issue log (now root `reference/ISSUES.md`) that
  records the reader's fault and its correction (22 blank cells in the catalog, 7 nulls in
  `rig.json`, since the catalog was first made); §8.5 only if the regeneration moves something
  it states. `reference/ISSUES.md` item 24's "Why" stays as it is: `v_strafe_longitudinal` has no trigger in any
  spelling **[game]**.
- **Does not touch:** `MOZA.xml`; `tools/regen_cards.py` itself; anything under
  `dashboard/scdash/`; anything under `dashboard/web/` but the regenerated `rig.json`; the rest
  of `gamedata.py`.
- **Easy to break:** the helpers say what the game's file says and no more. Nothing this stage
  writes, in code or docs, says that a button "cannot" fire an action (§8).
- **Done when:** test 24 passes, and fails with the any-case read taken out; the catalog's diff
  is the 22 lines; `rig.json`'s diff is the 7 values and `_meta`; `test_rig.py` and
  `test_reference.py` pass; `gamedata.py check` prints what it printed before.
- **Report:** the three diffs in numbers, what the reference check said, the lines proposed for
  root `CLAUDE.md`.

### Stage A: the builder and its command

- **Goal:** `build_actions()` and `python tools/gamedata.py actions` with `--check`, `--rig`,
  `--out`, `--time-limit` and the exit codes; the archive opened with full sharing; the loader
  that reads the directory in pieces, with its limits and the before / after check; the list's
  schema in `dashboard/RIG.md`; tests 1 to 14 and 25 to 30.
- **Read first:** this file §3, §5.1 to §5.4, §5.5 "What is new in a patch", §7, §8, §10;
  `tools/gamedata.py`; the mockup's `build.py` and §9's list of where it differs;
  [`../../RIG.md`](../../RIG.md); `tools/regen_cards.py` `write_atomic`, `rig_code`, `canon` (to
  reuse the method, not to edit); `dashboard/scdash/winutil.py` `open_shared()` (to copy the
  method); the lines of `dashboard/reference/build_reference.py` that call `gamedata` (to keep
  them working).
- **Owns:** `tools/gamedata.py`; `dashboard/tests/test_actions.py` and
  `tests/samples/actions_game.json`; a new section "actions.json" in `dashboard/RIG.md`; the
  lines in `tools/README.md` and `tools/CLAUDE.md` that name the new command. Root `CLAUDE.md`
  §7 and §10.3 gain the command: propose the lines to the lead.
- **Does not touch:** `MOZA.xml`, `rig.json`, `tools/regen_cards.py`, `reference/`,
  `dashboard/reference/`, anything under `dashboard/scdash/` or `dashboard/web/`.
- **Easy to break:** §8 whole. In particular: one function for `check` and the list; the loader
  functions `build_reference.py` imports stay; `zstd_decompress(data)` called as today has no
  limit; no read of the archive without a size limit; a clear without a game default is
  `unbound`.
- **Done when:** the suite passes; a build into a scratch folder gives the counts of §3 or the
  report says why they moved; `--check` exits 0 on it and 10 after a binding is changed in a
  scratch copy of the profile (a `.txt` name, outside the repo); `gamedata.py check` prints what
  it printed before; after `python tools/gamedata.py catalog`, `git diff --quiet reference/`
  (the command rewrites a tracked file, and after stage 0 it must rewrite it to the same bytes);
  `python dashboard/reference/build_reference.py --check` still runs; the peak working set of
  `actions`, as the command's own last line gives it, is under 100 MB.
- **Report:** the counts, the peak and time measured, the mutation each test caught, what
  differs from this brief and why.

### Stage B: the service's start-up step

- **Goal:** §5.5 and §5.6: `scdash/actions.py`; its place in the service's start; the record;
  the step's own publish; `service.actions` in the message and in `status`; the route for
  `/rig/actions.json`; the switch `SCDASH_ACTIONS` and the stand-in script; tests 15 to 23 and
  31 to 37 and the route's; the measurements a Worker can take; the text for
  `dashboard/STATE.md` (the block) and `dashboard/CLAUDE.md` (module map, what the step costs,
  how to rerun it, the switch).
- **Read first:** this file §3, §4, §5.5, §5.6, §7, §8, §10; `scdash/service.py` around
  `_first_read_done`, `_publish`, `_after_change`, `_register`, `status`, the start and the
  stop; `scdash/server.py` `_plain`, `_file`, `route`; `scdash/config.py`;
  `tests/test_service_helpers.py`; `tests/test_service.py` `NothingEndsAProcess`;
  [`../../BUILD-HISTORY.md`](../../BUILD-HISTORY.md) §8 and §9 for the service's rules and budgets.
- **Owns:** `dashboard/scdash/actions.py` (new); the start, message, status and route parts of
  `scdash/service.py` that the step needs; `ACTIONS_BUILD_SECONDS` and
  `ACTIONS_WAIT_GRACE_SECONDS` in `scdash/config.py`; `tests/test_actions_step.py` and
  `tests/actions_standin.py` (new); the switch's lines in `tests/test_service_helpers.py`; the
  route's cases in `tests/test_server.py`; `dashboard/STATE.md`; `dashboard/CLAUDE.md`.
- **Does not touch:** `tools/gamedata.py` beyond reporting a fault in it to the lead; the page;
  `dashboard/scdash.py` (the text form of `status` stays as it is; `status --json` carries the
  block through `Service.status()`); `config.example.json` (there is no new setting);
  `scdash/server.py`, unless `_plain` has to be given a public name; `tests/test_service.py`.
- **Easy to break:** the service ends no process (`NothingEndsAProcess` must pass unchanged);
  the step publishes its own result; a `kept-game` or `failed` result never records the inputs
  as current; nothing of the child but its exit code decides anything; no path in the message,
  in `status` or in a tracked doc; no test starts the real builder through the service.
- **With the user** (the Worker does not do these; the lead puts them on BUILD-HISTORY's "Only the user
  can do these"). Each is one start of the real service with the record removed first
  (`python dashboard/scdash.py stop`, delete `dashboard/data/rig/actions.state.json`,
  `python dashboard/scdash.py start`), then `python dashboard/scdash.py status --json` for
  `actions.took_ms`, and the step's line in `dashboard/data/service.log` for the child's own
  "done in ... s, peak ... MB":
  1. **A cold cache:** the first thing after a restart of Windows, before the game or any tool
     has read the game's folder.
  2. **The game loading:** within the first minute after the game is started from the launcher.
  3. **In the PU:** once the user stands in the game world.
  Targets: under 3 s and under 100 MB each time. Over 3 s is reported, not a failure: the 30 s
  limit still holds. Which Python the logon task starts the service with is checked by the task
  that builds the logon task (queue task T007): there is none yet.
- **Done when:** the suite passes, `NothingEndsAProcess` unchanged among it. On a test instance
  (a temporary data folder, a free port, `SCDASH_ACTIONS` unset, `--live` an empty folder, so the
  real builder runs and finds no archive): with a list on disk the message says `ready`, the list
  says `game_read` false, the record says `kept-game`, and a second start builds again; with no
  list, `failed` and `no-game`. On a test instance whose `--live` is the real folder, with the
  game not running: with the record matching, a start runs no child (seen in the service's log
  and in `status`); after the record's `profile` entry is edited in that instance's data folder
  (the real `MOZA.xml` is not touched), a start runs one, and the list is replaced only if its
  content changed. The warm measurement and the service's own memory before and after the step
  are in the report. The interpreter the service runs under can import a zstd decoder (said by
  version). Each test instance is stopped by the Worker that started it; never port 47826, never
  `dashboard/data`.
- **Report:** the measurements with their conditions, the mutation each test caught, anything
  in the service's rules the step strains, and the "With the user" list as it should go into
  BUILD-HISTORY.

### Stage C1: the page, the lists

- **Goal:** §6.1 to §6.5 and §6.7, in `web/app.js` and `web/style.css`, for a list that is there
  (`ready`), plus the one plain pane for a list that could not be loaded, so that the page is
  never broken; the page tests "the lists" of §10; 24 captures, looked at.
- **Read first:** this file §4, §6.1 to §6.5, §6.7, §8, §9 (the review's look), §10; the mockup's
  `actions.css` and the captures named in §9; `web/app.js` from "the rig reference" to
  `RENDERERS`; the `rig` rules of `web/style.css`;
  `dashboard/data/handoff/session4/views-rig/cap_rig.py` for the capture method;
  `tests/actions_standin.py` (stage B's).
- **Owns:** the rig section of `web/app.js` and of `web/style.css`; `tests/test_page_rig.py`; the
  rig cases of `tests/test_page_static.py`.
- **Does not touch:** the data, the service, the head of the reference, the live views,
  `render()`, the tick.
- **Easy to break:** every text from the list goes in as a text node; no inline style (set
  `--fill` with `style.setProperty`); nothing under 18 px; the page computes no room; never
  "free" for a `maybe`; never "cannot fire"; an `off` row is never styled as a candidate; the
  game's labels are not reworded.
- **Done when:** the page tests of the lists pass. Six screens are captured in the four shapes
  (both orientations, the terminal on and off) and looked at: the default view; an opened
  not-bound action of an always-live group (ESP); an opened bound action; "All ship groups"
  under the Mining filter; a search ("wave"); the bridge ("decoupled" typed on Controls). The
  report says of each of §9's faults (the clipped source line, the cut reason on a chip, the
  dimming, the mark during a search, the wrapped hint) whether it is gone, with the capture that
  shows it. The measuring finds no type under 18 px, no inline style and no overflow of the
  view. The Controls list behaves as before with the list missing.
- **Report:** the captures to look at first, what was not built as written and why, what no
  real pointer has touched.

### Stage C2: the page, the states

- **Goal:** §6.6 whole: every state of the list and of the source line, the notices, the narrow
  layout; hearing `service.actions` and the game's version through `vReference`, and the fetch
  again when `rev` goes up; the page tests "the states" of §10; the captures; the doc text for
  `dashboard/CLAUDE.md` ("The rig reference").
- **Read first:** this file §5.5 "What the service tells the page", §6 (its opening and §6.6),
  §7, §8, §10; stage C1's report and code; `tests/actions_standin.py` and
  `tests/test_page_browser.py` (`Scene`, `Edge`).
- **Owns:** the rig section of `web/app.js` and of `web/style.css`; `tests/test_page_rig.py`; the
  rig cases of `tests/test_page_static.py` and `tests/test_page_browser.py`;
  `dashboard/CLAUDE.md` ("The rig reference").
- **Does not touch:** the data, the service, the head of the reference, the live views,
  `render()`, the tick.
- **Easy to break:** the rules of stage C1; no fetch before the list is first wanted; nothing on
  the tick; a redraw after a new `rev` keeps the group, the key, the text and the open row where
  they still exist; the page cannot start the step, so no state offers a button that pretends to.
- **Done when:** the page tests of the states pass. Every row of §6.6's two tables is captured
  in the four shapes and looked at; of the eight `failed` reasons, two in the four shapes and the
  other six in one. The narrow layout (under 860 px) is built, captured and looked at. The
  measuring finds no type under 18 px, no inline style, no overflow and no cut source line in
  any captured state.
- **Report:** the captures to look at first, what was not built as written and why, what no
  real pointer has touched, and what the user should be shown.

## 13. Considered and rejected

- **Refreshing while the service runs** (watching the build file, or building again when the
  log shows a new game version). The designer's first draft of the service's refresh; the user
  chose start-up only, in the words quoted in §11. If the wait after a patch turns out to
  matter, the smallest addition is one more run of the same step when a new game session's
  version differs from the list's build.
- **A tracked copy of the list in `web/rig/`,** with the service's copy beside it. Two files
  that can disagree, a 155 KB generated file changing in git at every binding change and patch,
  and nothing gained on a PC that has the game.
- **Building inside the service's own process,** on a thread. The read's memory would enter the
  service, a stall could not be ended, and the zstd package would become something the service
  itself imports.
- **A zstd decoder written in Python,** so no package is needed. Several hundred lines to write
  and prove correct, slow on the 10.7 MB text file, for a decoder that Python 3.14 brings and
  that is already installed here.
- **Hashing the inputs at every start.** Exact, but it reads four files where six stats do,
  and a needless build costs under a second.
- **Building the list from the Markdown catalog** in `reference/`. It is a rendering for people;
  its reader in `regen_cards.py` drops a row with a pipe in it; and the user asked for the
  game's files.
- **Putting it in `build_reference.py`.** A full run loads the game's record database: a minute
  and 520 MB for a list that needs a second.
- **A ninth tab.** The tab row is full at 1140 px and at 1920 px **[seen 2026-11-28, captures of
  the built page]**; the user chose Find.
- **The pilot's seat only,** with the rest counted. The designer's first scope; the user chose
  everything.
- **Listing the 351 actions without a menu name.** They cannot be found in the game's menu, and
  whether the profile can bind them is not known.
- **Interleaving bound and not bound in the game's order.** The user asked to see "clearly"
  which is which; two sections per group do that, and the keys reduce it to one.
- **Rewording the game's labels for the screen,** as the Controls rows are. 753 hand-written
  lines to keep true after every patch, and the label is what the game's menu shows.
- **Tap / hold sharing suggestions.** §5.4.
- **A hand-kept note per action** ("left unbound on purpose: ESP stays on in the settings").
  Useful, but it is a second place for what root `CLAUDE.md` §4 and root `reference/ISSUES.md` already say. A
  suggestion for later, if the user wants the reasons on the page.

- **`kind`: "axis" or "button".** The first draft's field, with the sentence "a button cannot
  fire it" for every action without an activation mode. It rested on a reader that missed two
  spellings of the attribute, and it called seven bound buttons of this rig axes. An action can
  have a trigger, take an analog value, both or neither (§3, §5.3).
- **The service ending its child at the time limit** (`kill`), or a Windows job object that ends
  it, or one named exception in `NothingEndsAProcess` for the step's own child. Each has the
  service end a process, which BUILD-HISTORY §8 promises it never does, and which that test checks
  bluntly on purpose: it cannot tell whose process a call ends. The child's own time limit does
  the job without it. What is given up: a child that hangs before its timer starts stays until
  it is ended by hand. (The reviewer's decision, §14 finding 14; not yet seen by the lead.)
- **Counting a cleared slot as "cleared" whatever the game's default.** The user's own example
  of something not bound, Decoupled, then sat under "Game default cleared", with no Room.
- **A key in `config.json` that names the builder, or turns the step off.** The file can be
  written by every account on the PC, and the key would name a program for the service to run.
  An environment variable does what the tests need.
- **Waiting until the archive has sat unchanged for 60 seconds** before reading it, the rule
  BUILD-HISTORY §8 has for the telemetry reader. It would put a wait, or a second try, into a step that
  runs once. The before / after check and the record's rule 3 catch the same case from the
  other side. If the launcher turns out to write without moving the file's time, this is the
  next thing to add.
- **Exit codes 1 to 6.** 1 and 2 are Python's own.

## 14. Review of 2026-11-28 (T018)

A second Architect reviewed this brief before any build: the code it builds on, the game's
files (read-only), twelve captures. The lead accepted findings 1 to 13 and the small ones, and
the reviewer applied them here the same day. Finding 14 turned up while they were applied; the
lead has not seen it. The evidence is in `.claude/scbot/notes/T018/` (`NOTES.md`,
`facts.out.txt`, `axis.out.txt`, `axis2.out.txt`).

| # | Finding | Where it was applied |
| --- | --- | --- |
| 1 | High. `gamedata.activation()` misses two spellings of the activation attribute (22 actions), and "no activation = an axis, a button cannot fire it" would have been said of 7 bound salvage buttons. | §3 (three rows); §5.3 `act`, `press`, `analog` in place of `kind`; §5.4 and §6.4 (which room list, the Press wording); §8; §12 stage 0; §13; tests 24, 25. |
| 2 | High. A list could stay on an old build for good: a build that could not read the archive was recorded as current, and the archive was not among the inputs. | §3 (the two files' times); §5.1 (the before / after check, code 15); §5.5 (six files, the record's `result` and `game_read`, rules 1 and 3); §6.6 (`busy`, "· kept"); §7; tests 16, 17, 28. |
| 3 | High. The child opened the archive with a plain open and took sizes from it without a limit. | §3 (BUILD-HISTORY §8's rule, the measurements); §4; §5.1 (full sharing, pieces, limits); §5.5 "Read-only toward the game"; §8; tests 26, 27. |
| 4 | High. Every test instance and every replay would have run the real builder on the real archive, and the page tests could not put the step into its states. | §3; §5.5 "Tests and replays" (`SCDASH_ACTIONS`); §8; §12 stage B (`test_service_helpers.py`, `actions_standin.py`); tests 32, 35. |
| 5 | High. Exit codes 1 and 2 are Python's own. | §3; §5.1 (codes from 10); §5.5 "What an exit code means"; §7; §13; tests 18, 29. |
| 6 | Medium. A cleared slot without a game default (Decoupled) was "cleared", not "not bound", and had no Room. | §3 (310 not bound, 1 cleared); §5.3 `state`, `cleared`, `slot_cleared`, `_meta.states`, the examples; §6.2 (the figures); §6.3; §6.4 "On the rig"; §13; test 1 and a page test. |
| 7 | Medium. The step's result did not reach the page by itself, and how the service learns the list's build was not said. | §3; §5.5 "How a result reaches the page", "What the service reads from the list"; §8; tests 31, 34. |
| 8 | Medium. `/rig/actions.json` could not be an entry of the server's file table; the child could write through a link. | §3; §5.5 "Before the child"; §5.6 (a route the service registers); §7; test 33 and the route's. |
| 9 | Medium. `build_reference.py` imports the loader the stage was told to change, and test 14 could not fail at a piece's edge. | §3; §5.1 ("What stays as it is", `find_entries`, `CD_OVERLAP`); §8; §12 stage A's "done when"; tests 26, 30. |
| 10 | Medium. Stage B's four measurements need the user. | §5.5 "Measured"; §5.1 "It says what it cost"; §12 stage B, "With the user". |
| 11 | Medium. Four faults in captures nobody had looked at: the clipped source line, the cut reason on a chip, a dimming that cannot be seen, the old group marked during a search (and a hint that wraps). | §6.2 (the wrapping row, the mark, the dimming); §6.3 (the hint gives way); §6.4 (the text wraps); §6.7; §9 "The review's look"; §12 stage C1's "done when"; page tests. |
| 12 | Medium. Two actions of one group can share a label. | §3; §6.3 (the internal name after it); a page test. |
| 13 | Medium. The game writes mouse inputs in its `keyboard` attribute, so "Keyboard MOUSE1" would have stayed. | §3; §5.3 `keys`; test 25. |
| 14 | Medium, found while applying, **not yet seen by the lead**. The design had the service kill its child at the time limit; `tests/test_service.py` `NothingEndsAProcess` forbids every such call in `scdash/`, and BUILD-HISTORY §8 promises none. | §3; §5.1 (`--time-limit`, code 17); §5.5 "Bounded, and the service ends no process"; §7; §8; §13 (the other ways); tests 19, 20, 36. To change it, change those places. |

The small ones:

| Small finding | Where |
| --- | --- |
| Edges of "bound": an action with no rebind, a rebind to another device, more than one joystick default. | §5.1 "What bound means, edge by edge"; §5.3 `problems`; test 1. |
| `hash.game` did not cover the resolved names. | §5.3 `hash`. |
| In the no-game path a profile action outside the kept list cannot be judged. | §5.1 "Without the game"; §5.3 `problems` (`unchecked`); test 8. |
| Room ignored live game defaults (no row is wrong today). | §5.4, the paragraph before the rules; test 4. |
| The interpreter's path holds the Windows user name. | §3; §5.5 "The zstd decoder"; §8. |
| The child had no limit of its own. | §5.1 "Its own time limit"; it became the mechanism of finding 14. |
| `status` did not show the step. | §5.5; test 37. |
| Stage C was the largest stage. | §12: C1 and C2. |
| How the section hears of a message was not said. | §6, the paragraph before §6.1. |
| Stale or loose: the `MAX_RIG_FILE_BYTES` comment (already corrected), "40 of the 50" (39), the example row `moveforward`, "Actions 753" over 769 rows. | §5.6; §3; §5.3's examples; §6.1. |

**Not applied here, because the file is not this brief's:** `dashboard/BUILD-HISTORY.md` §4 item 20 still
says "five files", "308 not bound, 3 cleared" and three stages, and its work queue and the queue
tasks T002 to T004 list the old stages and files (T003 still names `scdash/server.py` and the
comment fix; T004 is now two stages; stage 0 has no task). The mockup and its captures were not
changed.
