# The page: the rig reference

Moved word for word from this folder's old long notes file: lines 2762 to 2997, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: The rig reference.

Part of "The page (stage 3, 2026-11-28)", which starts in `page-drawing.md`. The data's fields are in `../RIG.md`.

**The rig reference** (`app.js`, after the views and before `RENDERERS`; schema in
[`RIG.md`](../RIG.md)). `vReference` returns one block whose node is made once and kept, so the
page, the filter and the open row survive a trip to Live. `rigModel(json)` reads `rig.json`
schema 2 with no guess (a file of another schema, or a failed fetch, shows a "Try again" button);
`rigJob(row, filter, model)` is the schema's reading rule for a row's job under a filter.
`rig.json` is fetched on the first open (`cache: "no-cache"`), an image when its page is drawn,
and nothing in the section runs on the tick.

- Eight pages, one per view of the file, and Find. A row and its number on the diagram light
  each other on hover; a click opens the row (its job in every mode, each line with its own
  mark). A mark's tooltip is the clause of `rig.json`'s `_meta.status` before its first ":" or
  ";" (at most 160 characters), else the page's own words in `RIG_MARKS`.
- The filter (All, Flight, Mining, Salvage) takes the live `view.mode` each time the reference
  opens. Under Mining or Salvage a control that changes job is cyan, one that keeps it white, one
  that does nothing there gray; under Flight nothing is cyan and a missile or scan job carries its
  mode's name.
- Find opens on what the filter changes (under Flight the missile and scan jobs, nothing first
  under All), then everything else; a number matches button numbers, words
  are tried as a phrase first, then each word anywhere in a row's texts.
- **Off the rig** (plan T781 §4.11 surface 5, stage P3, [`DECISIONS.md`](../DECISIONS.md) RG-9): one
  button, "Off the rig", on the head's second row at its left, before the marks' key (`kxOpen` in
  `drawHead`, `.kx-open` inside `.rig__left` with the key, `data-page` "kx", `aria-pressed` on any of
  the four pages), one line tall in the filter buttons' look, so the row of tabs keeps today's height
  and the diagram pages their room (the user's choice of Dec 14; beside Find it did not fit with the
  All or Flight filter). Where the head is one row (landscape, terminal off) it rides with the key and
  the filter at the right. It opens the page shown there last (`st.kx`, at first Keyboard only), and each of
  the four pages carries the four as its own tabs above its body (`kxTabs`; `.kx-page` is the tabs
  and `.kx-body`, which scrolls). The four, picked by hand, are each the complete
  list of `/rig/actions.json`'s `lists` ([`RIG.md`](../RIG.md)): Keyboard only (five panes, Travel,
  Mining, Salvage, Combat, Cargo), Ground vehicle and On foot (one pane each, the items with a
  controller input first), Hand tools (one pane, a group per tool family, tractor, mining,
  salvage_repair, other, under the context's title and the game's names of its tools and heads). A
  page asks for the list as Find does (mounting the reference fetches nothing); a page's own tab's
  second line is its count once the list is read ("4 lists", the ground list's `total`, "3 tools", the
  on-foot `total`), an empty line (its box kept) before that. The pages are bare (`drawKeys`, `kxPanes`, `kxPane`; no
  diagram, so nothing of `fit()` or the layout memory), P1's list rows at the section's 18 px, never
  stepped, two columns and three in a region 1,500 px wide or more, scrolling inside the section.
  One rule makes a list input a press (`kxPress`, KY-V25): the tag of `_meta.activation[<the input's
  mode, else the action's act>]`, `changed` for `src` "user", `was` the replaced bindings' words,
  `cleared` as sent, `shared` when two actions of one pane hold the same `dev` and `raw`. The states
  in words: Find's own panes while the list is read, missing or damaged (`actPane`); "No lists in
  this actions list" for `lists` null; "?" with "This list was made before the keys were read" for a
  list with no `_meta.saved`; a quiet "None" for a list of no items. A test holds that the head is
  no taller with the button than without it, in the four shapes and the four filters, but one: at
  1920x1080 with the terminal off and the Flight filter the one-row head has no room for it, and the
  key, the filter and the button go to a row of their own (66 px less for the diagram there; the
  lead's call, RG-9), which the test pins.
- **Find's Keys line** (stage P3, KY-V26): an opened action shows "Keys", its keyboard, mouse and
  controller presses in force (P1's `keyPress`, the user's changes and removals marked), or the quiet
  "none on keyboard, mouse or controller", then "Stick default" only when the game's stock layout
  gives it a joystick input. A collapsed row's hint is the keyboard key in force, else the mouse one,
  in the builder's words ("Keyboard Left Alt + N"). The page has no key words of its own any more;
  a list with no `_meta.saved` shows "?" and no hint. `actProblem` words every problem kind the list
  can send, the multi-bind one by device type. Tests: `tests/test_page_rigkeys.py` (its last class
  builds the real list from the installed game, and skips with the reason without it).
- **The layout** (built by T144 on 2026-12-01, with the lead's
  three decisions on it). The diagram's floor (`p.floor`) is the largest of `RIG_ART_MIN` and the
  smallest scale at which every two numbers the page draws keep apart, each mark at the size
  `fit()` draws it: two bound round numbers `RIG_DISC_GAP` (14 px), two bound numbers of which one
  is a box `RIG_BOX_GAP` (3), a pair with an unbound number `RIG_UNBOUND_GAP` (2; unbound numbers
  never set it beyond that). The file's `scale_18` no longer counts (the page draws its own discs,
  at least `RIG_DISC_MIN`, over the art's; the page no longer reads it). The stylesheet names the
  view region's arrangement in `--rig-arr` (`duo` terminal on, `wide` landscape terminal off,
  `tall` portrait terminal off, `narrow` under 860 px), and `fit()` lays out each page once per
  page and room (the view region's size and the head's height, `layouts`), with the rows as each of
  `RIG_FITTED` (Flight, Mining, Salvage) draws them, none opened, so a filter, an opened row, a
  pointer or a message never moves a page. In `duo` the rows column beside the diagram takes up to
  `RIG_ROWS_GROW` (160 px) while rows would scroll under a filter, never past the floor; if rows
  are still out of sight there, it grows on down to `p.least` (round numbers `RIG_DISC_GAP_LEAST`,
  8 px apart) only when that brings every row into sight (state `gave`), else it stays at the floor.
  With every row in sight and the diagram under its floor, it gives width back down to
  `RIG_ROWS_MIN` (400), never while a row is out of sight, and stops where a row would go out of
  sight (`gave` again: Grip front on the side monitor with the terminal on). Review T148 found the
  first version narrowing with rows already out of sight (a 48 px alert there: 114 to 188 px of rows
  hidden). Still under its floor after that, it stays beside at `p.least` or above (`gave`): with
  every row in sight where it can, else (no width brings them all in) at the rows width, from
  `RIG_ROWS_MIN` to its own plus `RIG_ROWS_GROW` by 20 px, that leaves the most rows wholly in sight
  under the worst of the three filters (then under all three, then the larger diagram: `most()`); only
  when no width holds `p.least` does `rigChoose()` scroll the section. Review T148's second round
  found the fix of its first round scrolling Grip front on the side monitor at 2x with all 22 rows
  below the diagram (an 80 or 120 px alert, a 1080x1700 window); now 1.128x, rows 470 px, 19 to 22
  rows in sight. It also measures the diagram above its rows (`rig__body--stack`, the rows in two columns
  from a 900 px region, hints whole on a line of their own, the page's notes under the rows), drawn
  at the smallest of the three filters' scales and held there (`--dg-h`, the rows `--rows-h` the
  rest). `rigChoose()` (pure; `window.scdash.rigChoose` for its test) keeps it when it is
  `RIG_STACK_GAIN` (1.1) times the side-by-side scale under the best filter and no smaller under the
  worst (the lead's Q-C as amended after T148), and, since T151, whenever side by side leaves rows
  out of sight and stacking holds the floor (`beside.all`: rows in sight outrank size). `tall` holds
  its diagram the same way; under its floor (T151) it gives way to `p.least` with every row in sight
  (`gave`), else draws the diagram at `p.least` with the rows scrolling under it when each filter
  leaves a row in sight. `wide` keeps its 40 / 60 split (`--rows-w` on `.rig`, `calc(60% -
  var(--s-6))`) while the diagram holds its floor; under it, the same search as `duo`'s side by side
  (`besideFit()`: the rows give the diagram width, then `p.least`). Where no arrangement holds the
  floor, not even at `p.least` (and always under 860 px), the section scrolls as a whole
  (`rig--scroll`, its head clipped sideways as before): the diagram at the largest scale that leaves
  the most rows in the section's sight under it (as many as at its floor, each fitted filter, the
  section at its top: every row where they fit), never under its floor and never larger than the
  section shows whole (the old size, kept where no row is in sight even at the floor: the small
  tabs); its row held at the art, the rows under it. Before T151 it was drawn as tall as the section:
  Right module on the side monitor with a 100 px alert at 2x with 3 of 13 rows in sight (7 now, at
  1.64x), 1 with 160 px (5), none at 1080x1600 (3); with the terminal off, 7 of 8 pages scrolled at 1280x1024 (6 of 8 beside now) and
  at 1000x1200 (all above their rows now, 3 to 8 rows in sight). `fit()` keeps the rows' scroll position, and the section's, through a new layout
  (review T148: an opened row dropped out of sight when the band went and came back). A scrolled
  section starts each page at its top and stays where it was when its page is drawn again (a row
  opened, a filter); `draw()` brings an opened row into sight in the section there, not in the rows'
  list, which does not scroll (review T148's second round: at 1280x720 a row opened from Find stayed
  out of sight, and a page opened 1,144 px down). The roomy landscape shape (large rows, 40 / 60) applies only in a
  view region 640 px high or more; under that the 1280x720 tab with the terminal off is laid out as
  with it on. `window.scdash.rig()` gives each page's `floor` and `least`, and the state's `arr`
  (`beside`, `stacked`, `scroll`; null on Find) and `gave`. `draw()` runs the page's `fit()` as soon
  as the page is in place (`pageFit`), so an opened row is brought into sight in the layout it is
  shown in; the region's `ResizeObserver` runs it again on a resize. Measured with the band on (T144's
  `cap_build.py`): on the side monitor with the terminal on Grip side, Base, Levers, Right module
  and Left module stack (Base 1.61x), Grip front gives way at 1.18x with every row in sight
  (T150's probe, 2026-12-01: 1.128x with a 48 px alert, every row; with 80 or 120 px, 20 to 22 of 22;
  in a 1080x1700 window 19 to 22; on the main screen 1.278x as before, and 1.170x beside, `gave`,
  with a 120 px alert). Since T395 (names and gray jobs never cut, below) Grip front there gives way at
  1.128x (rows 470 px) with every row in sight, and with a 48 px alert Salvage leaves 16 px of its last
  row out (21 of 22), as the user chose on Dec 7 ("Whole words, list scrolls").
- Under Mining or Salvage a part page's row that does nothing there (gray, `rr--quiet`) shows no
  place and no mode's name (`rr--line`); its job takes one line where it fits and more lines where it
  does not, never cut, and its title is its job; opened, it is drawn with them. Before T395
  (DECISIONS RG-7) the job was held on one line and cut (js1-17 and js1-19 under Mining, in every
  shape). Find's rows keep their place (a typed word may match it).
- A control's name (`.rr__h`) sits on its job's line when it is whole there, else on a line of its
  own; a name wider than the row's whole line wraps (Levers' js2-31-43 on the main screen with the
  terminal on). It is never cut since T395 (DECISIONS RG-7): before, it stayed beside its job while
  7em were free there and was cut when it was wider, 5 to 30 names a shape over the eight pages and
  four filters, and 54 to 61 in Find's control list. The layout search was not changed: it measures
  the rows as drawn, so a name on a line of its own is a row 20 px taller to it. What moved, measured
  on 336 states before and after: Grip front drawn 2.7 to 4.2 % smaller in portrait, Dials 4.1 % on the main
  screen with the terminal on and the band off, no arrangement changed, and on the main screen with
  the terminal on Grip front's list scrolls by one or two more rows under Mining and Salvage (the
  user's choice, Dec 7). Dials is drawn 8.2 % smaller (1.742x to 1.599x) on the side monitor with the
  terminal and the band on and a 120 px alert, or the pick bar with a 48 px alert; and there, with an
  80 px alert, Grip front keeps 20 of 22 rows in sight under Salvage (21 before) and 12 under All (13
  before), covered by the user's \"Whole words, list scrolls\" (Dec 7) by the lead's ruling. Find's list of the game's actions keeps its one-line hints (`.ar .rr__h`).
  Held by `test_page_rig.RigLayoutWithTheBand`'s `test_no_control_s_name_is_cut_on_any_page_under_any_filter`,
  `test_a_gray_row_s_job_is_whole_and_takes_a_second_line_only_when_it_must` and
  `test_no_row_text_is_cut_in_parts_or_in_find` (one sweep: every page and filter in eight shapes with
  the band on and four with it off, and Find's control list with nothing typed, "button" and "mode
  knob"; `ROW_TEXTS` is the measure of "whole"), and
  `ActionsInTheBrowser.test_the_actions_list_keeps_its_one_line_hints`.
- Under 1500 px the head takes two rows.
- The head's key and filter travel together in `.rig__tools` (`display: contents` in the grid
  shapes, so nothing changes there). In landscape with the terminal off and a region 1500 px wide
  or more, the head is a wrapping flex row whose parts never shrink: one row when the tabs, the
  key and the filter fit, else the key and the filter on a second row, right-aligned. Before
  `6fa5dd9` the key slid over the Find tab at about 1920 wide (found by the user).
- The section's taste choices are the 23 `RIG_*` constants at its head, each commented.
- **Find's second list: the game's actions** (stage C1, 2026-11-29).
  A switch in Find's bar, Controls (the rig's 96) and Actions (`/rig/actions.json`, schema 1,
  every action the game lists: 772 on 4.10.201.48085); the switch carries both counts, and the bar
  has no other count (with one, the hint was cut in three of the four shapes: review T064). The
  list is fetched with `cache: "no-cache"` and the page's time limit for a request
  (`REQUEST_SECONDS`) the first time the Actions list, or text typed on Controls, wants it; a
  failed fetch is tried once more after `ACT_RETRY_MS` (600 ms: the service may be replacing the
  file, review T047), one that ran out of time is not, then the plain pane "The game's actions
  could not be read", with the reason ("the dashboard service did not answer within 8 s" for the
  time limit) and Try again. Nothing of it runs on the tick or in `render()`. Every lookup by a
  name from the file is a `Map` or an own property (a group named "constructor" lost the whole
  list: review T064). Actions has the state keys (with "New in this build" when the
  list has a new action) and the source line on one wrapping row; a rail of the game's groups in
  three parts (in a ship; other seats and cameras; on the gamepad, folded at first); the rows,
  each with the control's label as the diagram prints it in the badge, the game's label, the
  device and place in the hint, and the mark of the action's own job (`rig.json` `jobs`, then the
  variant of the action's `part`, then the row). An opened row has What, Press, Game default,
  Name, On the rig, and, when nothing is bound, Room: the file's `room` drawn as it is (the page
  computes none, says "not known" for a `maybe`, never "free"), its chips grouped by device; a
  chip opens its control's page with the row open; a drag that selects text in a row (its
  internal name, to copy it) does not close it. Names that repeat are told apart by the game's
  internal names: two groups that share a menu name show the internal name after it ("On Foot - All ·
  player"), a group with no menu name shows its internal name alone, and an action whose label
  repeats in its group shows its internal name after the label, in the row and in its tooltip (the
  game names both `v_pitch` and `v_pitch_mouse` "Pitch" [game, 4.10]). With text typed, the list
  shows every group's matches and no rail entry is marked until one is clicked, which narrows the
  list to that entry. The rail moves only when the chosen entry changes
  or the fold line is clicked (it stays in sight with the groups it showed); a key, a row, the mode
  filter leave a rail the user scrolled where it is. Hiding the gamepad's groups while one of
  them is chosen chooses "On foot, ground, menus". An empty list says why: no action matches the
  text, N match but none in the entry clicked, N match but none in the key's state (one match is
  "it", with its own state), or the list holds none. Typing on Controls adds the bridge: up to eight of the game's actions that match,
  and "Show in Actions"; it, and a click on one of its rows, open Actions on key All with no entry
  clicked, so every match is there (review T064). `rigModel` now keeps each row's
  `actions` (with their `part`) and each job's `actions`, and `M.devName`. The state `st` gained
  `list`, `grp`, `key`, `fold`, `asel` and `qgrp`, kept while the reference stays mounted; the
  typed text is shared by both lists. `window.scdash.rig()` reports `actions` (the list's totals,
  or whether it is loading or failed; since C2 also `wanted`, the `rev` it was fetched under, and
  the service's last word, `heard` and `version`).
- **The list's states** (stage C2, 2026-12-01). `vReference`
  hands each message's `service.actions` and `state.session.version` to the section (`rigHear`,
  then the mounted section's `hear`, `actHear`): nothing is added to `render()` or the tick, and a
  message that changes neither redraws nothing. Nothing is fetched while the service says it has
  no list (`has_list` false) and is checking, building or failed. A `rev` other than the one the
  last fetch was made under fetches the list again (and a fetch that ends after `rev` moved is
  made again); the new list keeps the group, the clicked entry and the open action where it still
  has them, and the key and the text always. A fetch that fails drops the list for the pane. In
  the list's place: "Reading the game's actions…" (fetching, or the service still reading for a
  first list); for `failed` with no list a pane with the reason's sentence and "It is tried again
  when the dashboard's service next starts.", and no button (the page cannot start the step); for
  a failed fetch the pane with Try again. The source line is one of "Checking against the game's
  files…" (checking, building), "Not checked · build X" (failed), "Out of date · build Y" (the log's
  build is another; not said while the list is checked, when "checked again when the service next
  starts" would not be true), or "Game files · build X", with " · kept" when `game_read` is false;
  the amber ones carry the triangle. Under the keys (`.act__notes`, at most 40 % of Find's height,
  scrolling): the failed notice, the out-of-date notice, and one red notice with the octagon per
  `_meta.problems` entry (`actProblem`: the design words `unknown` and `no-row`; the other five
  kinds' sentences are this stage's, from root `AGENTS.md` §2.5 and §10 and
  `gamedata.slot_state`; inputs read as the builder reads them: a joystick one starts `js<n>_`, one
  with nothing after it is "a clear of js1"; `other-device` names only the other inputs, and says
  the slot is the game's only when no joystick rebind is among them, review T133). "Gone from the
  game since build X: N actions, in every group" ends the list under All ship groups, the labels
  in its tooltip (it counts every group's, and says so: review T133). The reasons' sentences are `ACT_REASON`; a word the page does not know
  reads as `error`'s.
- With text typed, the Controls list starts with "25 of 96 controls match “hat”": the bar has had
  no count since C1's fix F3 (review T064, round 2).
- A dimmed rail entry is at .70 opacity: the user's choice of 2026-12-01 (about 7:47 AM), from a
  sheet of the rail at .55, .70 and .85 in both looks (`data/design/actions/c2/sheets/dim_compare.png`,
  git-ignored), because at .70 it is clearly dimmed beside a live group: 4.22:1 dark and 3.69:1
  light at the default base, 3.47:1 at worst over 4,096 bases (light, on `--c-pane-2`). It was .55
  until C2 (2.6:1 light, 3.0:1 dark: review T064) and .85 in between. The page's 7:1 rule for text
  cannot hold for an entry that has to look dimmed. `test_page_static` checks 3.4:1 over eleven
  bases in both looks, the worst of the 4,096 among them.
- Under 860 px the rail is a strip above the list, at most five entries high, with the notices
  above it, and the section scrolls (built in C1, checked and captured in C2). Find's bar wraps
  there, so the hint takes a line of its own, whole (C2's captures found it cut at 820 px, and at
  1280 x 800 with the terminal on, where the view is 755 px). The notices keep their own height
  (`flex: none`): shrinking, they were squeezed to 2 px by the list in C2's first captures.
- Its tests (`test_page_rig.py`): `ActionStatesInTheBrowser` says each state in the page's own
  copy of the service's messages (`ACT_STUB` wraps the page's EventSource ahead of its script and
  counts the list's fetches), and `ActionStepInTheBrowser` has the service's own step make three
  (a list checked while the page is open, then replaced; exit 13; exit 11) with the stand-in
  builder. The test list's build is run_a.log's, and it has no problem (`act_list`; the builder's
  own six are kept in `BUILDER_PROBLEMS`, and one test draws them), so C1's tests see the plain
  state. `ACT_STUB` can also hold the list's answer (`hold`, ms) to make a rev move during a fetch.
