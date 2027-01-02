# The stats panel

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 7206-7307. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Sections:

- The row; three forms; the event
- The pop-up's row *System stats*; the pop-up's *Stats colors*; the pop-up drawn smaller to fit
- The game's server numbers (plan T1009 stage B6b)
- Tests; measured

## The stats panel (T658 stage S3, 2026-12-12)

The page's side of plan T658 (the service's side is `scdash/sysstats.py` in the module map, its data
`STATE.md`, "The stats event"). The design is the Designer's option B,
`data/design/stats/STATS.md` (git-ignored, with its mockup and captures), chosen by the user on Dec 12.

- **The row.** `index.html` wraps the feed in `.botrow` with `<section class="st" id="stats">`. While
  `service.stats.on` is not true, and always in a replay, `.botrow` is `display: contents` and the panel
  is hidden, so the feed is the grid's item exactly as before and the page is unchanged (R14). On,
  `renderStats` (in `render`, before the feed) sets `.app[data-stats="on"]`: the row takes the grid area
  `feed`, its rule and fill, in two equal halves (540 / 540 portrait, 570 / 570 landscape beside the
  terminal, 960 / 960 without).
- **Three forms, by the conditions that set the feed's lines** (style.css, "the bottom row and the stats
  panel"), never a size query of the panel's own: **row** by default (landscape, and a portrait frame
  1400 px tall or less): the frame rate and the three tiles, and only where the panel is 760 px or wider
  (landscape, terminal off, a frame 1520 px wide or more) the limit line and the table's values as items,
  cut by whole lines; **full** in a portrait frame over 1400 px: the row is 304 px, the feed shows 10
  lines (8 under the plan note), and the panel adds the graph, the table with its meters and the settings
  line, which drops whole parts from its end; **line** under the rig reference's one feed line: four
  items, those at a level first (bad, then warn), the ones that wrapped out of sight counted `+N`
  (`stLine`, measured only in that form and only after a change). The panel keeps its size containment
  in every form, so nothing it draws moves the row or the view above it.
- **The event** (`source.addEventListener("stats")` in `connect`): `onStats` parses it and `drawStats`
  writes the cells `buildStats` made once. Only changed texts, classes and `--v` values are written;
  the graph's one `path` only when the graph changed (a gap starts a new subpath, a point alone is a
  `h0` dot with round caps); a level is its color alone, the accent at ok, amber and red (no word and no
  mark since Dec 12, DECISIONS ST-17). A stats
  event touches nothing outside `#stats`: no view block, no fit, and it is not proof of life for the
  lost-connection rule (only `state` and `keepalive` are). Every number is the service's text; the page
  adds the labels and units. `–` for the frame rate while the game is off or the capture is off, `?` for
  any value that should be known and is not; neither takes a level. `statsTick`, on the one-second tick:
  no event for 3.5 s and every value is `?`, no level, the graph empty, until the next event (R19).
- **The pop-up's row** *System stats*, Off / On after *Frame rate capture*, is a radio group like the
  frame capture's (`SET_GROUPS.stats`, `settingsOf().stats` from `service.stats.on`; disabled in a
  replay and with a message that has no `service.stats`).
- **The pop-up's *Stats colors*** (stage S6, T674; DECISIONS ST-16; plan section 9, R29 and R30): after
  *System stats*, `#set-lim` holds one row per entry of `service.stats.limits`, built by `limBuild` in the
  message's order (built again only when its keys or their order change) and filled by `limFill` (called by
  `fillSettings`): the label, a line of the unit and its direction ("fps, below", with " · recommended W / B"
  while the pair in force is not the recommended one), the amber and the red field (the unit's first word
  inside), a field that is not its recommended number marked `data-changed` (the `--c-accent-dim` border),
  and the row's own `.set__msg` line. `limitsOf` reads the block (the page holds no table of labels, units or
  ranges). A field takes digits only, four at most, typed or pasted (`limInput`); `limTry` sends a row on
  Enter or when the focus leaves the row (`focusout` on `#set-lim`; not when the window loses the focus) when
  both fields hold digits and the pair is not the one in force: `sendLimits` posts `{"key": "stats.limits",
  "value": {"<key>": {"warn", "bad"}}}` through the pop-up's one-change-at-a-time `busy` (another change on
  its way: the row's line says "Not sent", `heldBack`). Until a message carries the pair (`limCarried`;
  `SET_HOLD_MS` at most, `limRelease`) the row keeps what was typed, read-only and `aria-busy`; a row typed
  in and not sent keeps its text through messages (`typed`). A refusal: `settingRefusal`'s words on the row's
  line, the changed fields `aria-invalid`, the row back to the numbers in force; closed meanwhile, the toast.
  *Reset to recommended* (`#set-lim-reset`, `limReset`) sends "recommended", disabled while `custom` is false.
  In a replay the fields and the reset are disabled and the help line says "No system stats in a replay. Its
  colors cannot be changed here."
- **The pop-up drawn smaller to fit** (T674; DECISIONS ST-16, PG-2's exception, ST-14 amended): `fitSettings`
  (after each fill, at a resize, when a line is shown or hidden, at the opening) keeps the pop-up at full size
  while `.set__box` holds everything, else sets `data-step` on the dialog to the first of `SET_STEPS`
  ("17 16 15 14 13 12") that fits; each `.set[data-step="N"]` rule sets `--t-cap` and `--t-s` to N px and
  `--t-m`, `--t-l`, `--set-row` (the fields' and cells' height, 48 px at full size) and `--s-1` to `--s-5` to
  N / 18 of theirs, rounded half up; at 12 it scrolls. It measures once and changes nothing when the step,
  the box's size and its content's height are as at the last fit. Measured [seen, T674, Dec 12, headless]:
  1080 x 1920 fits at step 16 (smallest text 16 px), 1920 x 1080 and 1280 x 720 scroll at step 12 (content
  1,174 px). The static tests are `test_page_static.SetSteps` (the steps and rules agree, the proportions,
  `--set-row`), and `SMALL_TYPE` (test_page_browser) holds text inside `.set[data-step]` to its step.
- **The game's server numbers** (plan T1009 stage B6b, its key K7; design T1012 D4, option A, the user's
  choice of Dec 18): with the event's `server` (the SDK path with the game's Debug Info option on) the panel
  gains one line, `.st__srv`, "SERVER  FPS 28 | PING 64 ms | LOSS 0.4 %", each item in its level's class, no
  word (ST-17). `buildStats` makes its cells once (`x.srv`); `stServer`, called by `drawStats`, puts the line
  first into `.st__p2w` with the first event that has the key and takes it out with the first that has not,
  so without the key the panel is the one above, to the byte. Full form: it takes the settings line's row
  and `.st__set` gives way (`.st__p2w:has(> .st__srv) ~ .st__set`). Row form: at 960 px it leads the
  wrapping items, so the last of them drop out of sight one line sooner; at 570 px and in a short portrait
  frame it is left out with the table. Line form: SRV and PING join the items after FPS, the worst first,
  the rest counted `+N` (`stLine` puts the two boxes in). The service words `?` (not sent, stale) and `–`
  (no server joined) itself: `stWrite` reads either as no value, so it has no unit and no level. With no
  event for 3.5 s the three read `?` like every other number. The pop-up needed no change for the three
  server limits: the rows come from the message (nine on the SDK path). Measured [seen, T1037, Dec 18,
  headless]: with nine rows and without force feedback's part the pop-up fits at step 15 in portrait (16 with six; with the
  part at step 14, DECISIONS ST-23) and scrolls inside itself at
  step 12 in landscape, as with six (229 px past its box; 107 with six).
- **Tests of B6b:** `tests/test_page_stats_server.py` (30 tests, about 90 s): today's panel and pop-up pinned
  by SHA-256 from the page before the stage (the markup, and each drawn node's place, size and color in the
  four frames; taken on this PC's fonts), each state, what gives way, the line form, the nine limits, and the
  four frames; `B6B_CAPTURES` and `B6B_MEASURED` write the captures and the figures.
- **Tests of S6:** `tests/test_page_stats_limits.py` (13 tests, about 45 s): as text (the section's place, no
  table in the page, digits only, text as text) and in headless Edge on a real instance whose `config.json`
  the pop-up writes, with a hook that records each POST (`window.__posts`) and can rewrite each state message
  (`window.__limOver`): the rows from the message, a send on Enter and on leaving the row, none with an empty
  field or the pair in force, a refusal, a message while typing, a replay, digits only, the fit just small
  enough, and a pair in the file and in force within 2 s with the reset taking it out. The panel's level is
  not read there: a test instance's sampler reads no source (every cell "?"), and the service side of R27 is
  `tests/test_stats_limits.py`'s.
- **Tests:** `tests/test_page_stats.py`: as text (R14, R17, R18, R19, R20, R21, R22) and in headless
  Edge with a hook that sets `service.stats.on` in each state message and hands the page's own listener
  known events (the halves and the row's height in the four frames, the forms, the 18 px floor, levels,
  `–` / `?` and the stale rule, that an event mutates nothing outside the panel and nothing at all when
  it repeats, the graph's gaps and dot, markup as text, and the pop-up's row writing `config.json`
  through the real service).
- **Measured (R8, 2026-12-12, game closed) [seen]:** one event a second for 120 s, portrait Idle with
  the terminal's band, the browser's own counters: the panel on costs 1.15 ms a second more main-thread
  time than off (`TaskDuration`; layout 0.35, style 0.16, script 0.16), under the plan's 2 ms. The script
  is `.claude/scbot/notes/T671/r8_cost.py` (git-ignored).
