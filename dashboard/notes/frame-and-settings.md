# The frame (the Layout setting on the page) and the settings pop-up

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 8048-8263. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Sections:

- The frame (settings stage S2): the frame, the fit is the stylesheet's, the frame's edge, a window too small for the note, `app.js`, the service
- The proof that "Follow the window" did not change; tests
- The settings pop-up (settings stage S3): the gear, the pop-up, a choice, its help lines, the write (refuse, never repair)
- Tests

## The frame (2026-11-29, settings stage S2)

Built in stage S2, to
the user's answers of 2026-11-29: a layout forced on a window of the other shape is
drawn smaller and whole, with a note giving the percentage (question 2), and "Portrait" never turns
the picture (question 3). One more key, `page.orientation` in `data/config.json`: `"auto"` (the
default), `"landscape"` or `"portrait"`. The pop-up that will set it is stage S3; today it is set
in the file. [`STATE.md`](../STATE.md), `service.page`, has what the page gets.

- **The frame.** `index.html` wraps `.app` in `<div class="stage" id="stage">`, the query
  container `page` (`container: page / size`), and carries `data-orient="__SCDASH_ORIENT__"` on
  `<html>`. Every page-level query of `style.css` became a container query on `page`, by rule
  (the notes' `rewrite_css.py`): on `2109eb8` they were 17, not the 13 of the settings design's table (12
  `orientation` queries, one of them the portrait `--pad` and `--t-hero`, which moved from `:root`
  to `.app` because a container query cannot style its container or anything above it; two
  `portrait, max-width`; one `portrait and max-height`; two `max-width`). The window's lengths
  became the frame's (`41cqw`, `37.5cqh`, `100cqw`, `100cqh`); `.app` is `100%` of the frame, and
  the frame `var(--win-w)` by `var(--win-h)`, which are `100vw` and `100vh`, divided by 1.5 in the
  very large window's block, whose `zoom: 1.5` stays on `:root`. Only `prefers-reduced-motion`,
  the very large window's query and the fit's two blocks still ask the window.
- **The fit is the stylesheet's**, as the design's review chose: in a landscape window under
  `portrait` (and the other way round) the frame is exactly 1080 x 1920 (1920 x 1080), scaled by
  `--fs: min(tan(atan2(var(--win-w), var(--fw))), tan(atan2(var(--win-h), var(--fh))))` and
  centered; `.fitnote`, outside the frame, shows the layout's name and the percentage. The script's
  fallback (`layoutFrame()`) was not needed and is not built. **The frame's transform** makes it
  the containing block of the desk panel and the toast (`position: fixed`), so they stay inside a
  frame drawn smaller; a forced frame always has one, even at scale 1. `container-type: size` does
  not (Edge 158: computed `contain: none`; a fixed child ignores a moved frame under "auto": the
  review T076's F5; this line said it did).
- **The frame's edge** is the design's 1-pixel `--c-line-2` line at any scale: `body::before` in
  each fit block, `position: fixed`, a 1 px border just around the frame's drawn box, outside the
  transform, so the engine puts it on whole pixels (review T076, F4), and `z-index: 1`, above the
  frame. Without the `z-index` the frame's panes are painted over the line wherever its pixel is
  also the frame's last one (at some drawn sizes, the right edge at 1053.125 px at 1600 x 900, and
  in the very large window's zoom, where the 1 px offset is 1.5 device pixels). Found by the
  review's round 2; without it there was no full line pixel on 1099 of the 1999 rows of the right
  edge at 3840 x 2000, on 496 of 900 at 1600 x 900 with the terminal on and on 158 of 900 with it
  off. The first fix round's reading, "one full pixel each side" at 37.5 % to 68 %, was taken on
  one row in the view, where the frame was clear, and held only there. [seen 2026-11-29, headless
  Edge 158: on every row (column) of both edges inside the window, a full (42,51,69) pixel just
  outside the frame and the ground beyond it, at 37.5 %, 47 %, 56 %, 68 % and drawn larger (104 %
  in the zoomed 3840 x 2000, 112.5 %), the terminal off and on;
  `FrameInTheBrowser.test_the_frame_s_edge_is_one_full_pixel_at_any_scale`, which fails without
  the `z-index`.] Where a pane's line-colored border or head meets the edge, the frame's own last
  pixel is that color too (with the terminal on, 16 rows of the left edge at 1920 x 1080), so the
  line reads a pixel thicker there. Tried first: the frame's own `outline`, scaled with it (two
  faint pixels each side, (15,20,27) and (11,15,21) on a ground of (7,10,15) at 56 %, next to
  invisible at 37 %; `outline-width: calc(1px / var(--fs))` is snapped down to 1 px by the engine);
  `box-shadow: 0 0 0 calc(1px / var(--fs))` with `--fx` rounded (the left a full pixel, the right
  split wherever the drawn width is not whole: one (22,28,38) pixel at 56 %). A pseudo-element is not
  matched by `*`, so its box is content-box: its width is the drawn width, not 2 px more. Fixed, so
  a line outside the window (a frame touching both sides) never gives the page something to scroll.
- **A window too small for the note** (400 x 300, 300 x 400): it wraps (`overflow-wrap: anywhere`),
  then is cut (`max-width`, `max-height`, `overflow: hidden`) inside the window, so a focus can no
  longer move the page by its overflow (it went 8 px past at 400 x 300). Under "auto" such a window
  still overflows as on `2109eb8` (at 400 x 300 the strip alone is 356 px tall): that is "Follow the
  window" itself, which S2 leaves as it was.
- **`app.js`** sets `data-orient` from `service.page.orientation` (one of the three words, else
  nothing), writes the note's words when it starts, on `resize` and when the setting changes
  (`writeFitNote`, never on the tick); on a change it also puts an open desk panel under its button
  again and hides the toast, both placed in the old layout (review T076, F3: the panel stayed 4 px
  off at the side monitor's sizes, 36 px at 700 x 900); and it divides every box it measures on the screen by
  `drawnScale()`: the root's zoom times the frame's scale, exactly `zoom()` while the frame has no
  transform. Five places measure today (the desk panel and the toast, now from the frame's own box;
  the rig reference's two scrolls into sight; the actions rail, stage C1's, which the settings design did
  not know of). `zoom()` is read only by `drawnScale()` and the note.
- **The service** holds `page_orientation`, judged by `config.page_setting()` in the same live look
  as the theme (`_look_at_theme`, then `_take_page`; not renamed `_refresh_settings`, to keep the
  merge with the telemetry stage small): sent as `service.page`, served as `orient` in
  `_page_vars()` (the server's `page_vars` replaced whole on a change), in `status` as `page`
  `{orientation, from}`, and on the text's `Layout` line (`follow the window (default)`). The
  "restart needed" line leaves `page` out.

**The proof that "Follow the window" did not change** (S2's first "done when", taken before the
setting was read; the notes' `proof.py`, results in the git-ignored `.claude/scbot/notes/T042/proof/`)
[seen 2026-11-29, about 11:50 AM to 12:05 PM, headless Edge 158, the game running]: one instance of `2109eb8`'s page, and for
each screen two shots in the same second with the page's `Date.now` frozen: the old stylesheet, and
the new one (served through the DevTools Fetch domain) with `.app` wrapped in the frame and
`data-orient="auto"`. Every view the service can send, the desk panel open, the alerts and the failed
preflight, at 1920 x 1080, 1080 x 1920, 2560 x 1300, 1280 x 720, 820 x 1000 and 3840 x 2000 (zoomed),
terminal on and off: 180 pairs, no element's box moved (every element of `.app`, to 0.01 px), and at
most 4 pixels of a screen differed by more than 1 of 255 (worst 8 of 255, all at 3840 x 2000; up to
181 pixels by exactly 1).

**Tests** (each shown to fail without what it checks: 22 mutations, 15 read as text and 7 in the browser, all caught; the notes' `mutate.py`; the review T076's fix round, 30 more, each against the test made for it, 29 caught: the one missed, the portrait note's `max-width` floor of 200 px put back, is equivalent at the sizes tested, since the wrap alone keeps the note inside the window; the notes' `fix1/tools/mut.py`):
`test_page_static.TheFrame` (no `@media` but the window's own and the fit's two, in which every rule
begins `:root[data-orient=` the other shape; `vw` and `vh` only in `--win-w` and `--win-h`; no
container query without a known name; no `page` query that styles the frame or what is above it;
the fit's rules as designed; each box measured on the screen (`getBoundingClientRect(`,
`getClientRects(`) reaching a division by a name given `drawnScale()` in its function, measure by
measure (`unscaled_measures()`, with `function_at()` and `_bound_name()`: the review T076's F6, the
check was per function); no window size asked anywhere (`innerWidth`, `outerHeight`,
`visualViewport`, `screen.*`, `documentElement.clientWidth`) and no layout length (`offset*`) read
beside a screen box outside `drawnScale()`; no `cqw` or `cqh` inside the view region, written or
through a token (`frame_lengths()`, `view_frame_lengths()`), and the seven declarations that take
the frame's lengths pinned; `writeFitNote()` only at the start, on `resize` and in `applyPage()`,
which only `render()` calls, never the tick; `zoom()` only in `drawnScale()` and the
note; `.stage` the only parent of `.app`, the note outside it, `data-orient` on `<html>`; each check
first run on made-up text); in `BaseColor`, S1's three low points from T050's confirming run: a class
inside `:has()` is not the element's own (`ancestry()`), every `var()` names a token something sets
(`unset_tokens`), and F5 shown on the page's own stylesheet with the second rule's selectors as they
are; `PageLayoutSettings` and `PageLayoutLive` in `test_wiring.py`; the placeholder in
`test_server.FilesAndToken`; `test_cli.StatusLayout`; `FrameInTheBrowser` in `test_page_browser.py`
(a forced layout that fits is the window; one that does not is the side monitor's page drawn smaller,
centered, touching two opposite edges, with the note; the same page smaller box for box, Mining both
ways, terminal on and off; the desk panel under its button and inside the frame in seven shapes; the
refused change's toast inside the frame; the floor in the layout's own sizes, every view
(`SMALL_LAYOUT`); the very large window; no first frame at full size over ten loads; a change of
`config.json` re-fits the open page with no reload and is served to the next; and, from the review
T076's fix round: a page opened in a forced layout gives the layout's name and percentage with no
resize in it (F1); a change with the panel open puts it under its button again and takes the toast
(F3); one full pixel of the edge each side at six scales (F4); a word the page does not know, put in
a message through `EDIT`, changes nothing; the toast's right edge is the menu button's; the page's
own breakpoints and lengths pinned at seven window sizes and layouts (the terminal's column 780 at
1920 x 1080, 525 at 1280 x 720, 369 at 900 x 700, its band 720 and 488, the portrait padding 36,
the strip's rows, the feed's lines, the terminal's border side, the desk panel's room the frame's
height: F7, which the six changes made together passed before); the note inside the window and
nothing to scroll at 400 x 300 and 300 x 400); `RigInAFrame` in `test_page_rig.py` (the same page
smaller for grip front and Find; a row and its number lighting each other at the drawn places; a row
opened from Find in sight in its list, drawn smaller and larger); and `ActionsInAFrame` there (F2:
a rail of 97 groups and a ship group of 67 actions; the fold line, an entry half out of sight and a
row half out of sight brought into sight with their foot exactly on the list's, at 56 %, 112.5 %
and the very large window's 104 %). In `test_wiring.py`, `from` is `config.json` when the file says
"auto" at the start, and both held-file warnings name the layout too. `COLOR_LITERAL` no longer
takes `tan(` for the color tan.

## The settings pop-up (2026-11-29, settings stage S3)

Built in stage S3: a gear at the end of the status strip opens a modal pop-up with the
three settings of `config.json` (`theme.base`, `theme.appearance`, `page.orientation`; a fourth,
`terminal.enabled`, since stage S4-B: "Stage S4-B" at the end of this section; and a fifth,
`page.controls` (plan DX, stage DX-P1)), and the
service writes each through one `CHANGE` route, `POST /api/settings` ([`STATE.md`](../STATE.md), "The
settings write", has its answers). The user has used it since: the terminal's switch, on and off
(DECISIONS TL-10).
A fifth key, `page.controls` ("hide", the default since 2026-12-12, or "show": the controls block on each activity
view; DECISIONS ST-11), is taken by `POST /api/settings` since plan DX's stage DX-S (Dec 9), read
live as `page.orientation` is and sent as `service.page.controls`; its part in the pop-up and the
views without the block are stage DX-P1's (the fifth part, below, and "Rig controls" in "The page"). Tests: `tests/test_controls_setting.py`
(DX-R20 to R23).
Since plan T693 stage B3b-2 the pop-up's first part is Force feedback, shown only while the force feedback service
is installed, with a window of its own opened over the pop-up ("Force feedback", "The page"; DECISIONS ST-18).

- **The gear** is the strip's last thing, 10 px after the switcher: the cell stays `.sw` (a `<div>`
  now) holding the `<nav class="sw__nav">` of views (`display: contents`, so every rule for `.sw`
  holds) and then `#sw-gear`, which never shrinks (`flex: none`: it was squeezed to 24 px by a long
  place and ship, review T081 F2). Its 54 px (44 and the 10 apart) cut the place and the ship from
  1500 to 1553 px that fit without it, so the strip's two-row line moved from 1500 to 1554 px. The
  note beside a forced layout has a Settings button too; its focus ring is drawn inside it (the
  note is `overflow: hidden`, S2's review point 1).
- **The pop-up** is a `<dialog id="settings">`, a child of `<body>` outside the frame, opened with
  `showModal()`: always at full size, 680 px wide (less below 712), sized by `--win-w` and
  `--win-h` (the window over the very large window's zoom; no `vw` or `vh`, so S2's rule needs no
  exception), its one `@media (max-height: 1200px)` block (800 px until stage S4-B) holding only `.set` rules (S2's static
  test takes such a block and nothing else). Its content is one box, `.set__box`, which scrolls in
  a short window, so a press and a release that both land on the `<dialog>` itself are on the
  dimmed page and close it; a press in the color field let go out there is a selection and does
  not. **Chromium's modal does not keep Tab inside** [seen 2026-11-29, headless Edge 158: Tab past
  Done went to the document]: Tab on Done goes to Close, and Shift+Tab on Close, on the heading, on
  the `<dialog>` itself (where a click on its text puts the focus) or on `<body>` to Done. The
  listener is on the document: a key pressed with the focus on `<body>` never reaches the dialog
  (review T081 F4). The focus starts on the heading and goes back to the opener on close (the
  `close` event is a task: `aria-expanded` turns false a moment after `close()`).
- **A choice** goes out with `request()` under the desk panel's `busy`: the clicked control is busy
  and a radio group disabled until a message carries the answer's `value` (`SET_HOLD_MS`, 15 s, at
  most); `"applied": false` adds "Saved. The service has not picked it up yet." in the amber line's
  style, which goes with that message or the 15 s. A refusal goes back to what the service runs with
  and is worded under its control ("Not taken: " for a 400, "Not saved: " otherwise, a 403 as "This
  page is out of date. Reload it.", no answer as "The dashboard service did not answer. Nothing was
  changed.", and no answer within `REQUEST_SECONDS`, when the write may have been made, as "... did
  not answer within 8 s, so whether it was saved is not known. ..."); one that arrives after the
  pop-up was closed is also said in the toast, "Settings, <setting>: <the line>" (review T081 F3).
  Once a group's radios are enabled again, the focus goes back to its checked one when it had
  dropped to `<body>` (disabling them drops it), so the arrow keys keep working (`refocusGroup`,
  F4). While a change is on its way (and up to `SET_HOLD_MS` after "Saved. The service has not
  picked it up yet."), a choice in another group, or Apply, is not sent, and its line says "Not
  sent: another setting is still on its way. Try again in a moment." until the controls are free.
  The page's own changes (the switcher, the desk panel) share `busy`, so a click on them in that
  time is dropped as before, without a word. With no connection, or no message yet, a red notice
  (`.set__gone`, a sixth signal surface in the stylesheet and in `test_page_static.SURFACES`) and
  every setting's control disabled; `fixed` (`--base`) disables the color field and Apply and says
  so.
- **Its help lines** are written when it opens, with each message, when the browser's scheme changes,
  and from `writeFitNote` (start, resize, a layout change), which hands on the frame's percentage, so
  the pins on `zoom()`'s users and on `writeFitNote`'s callers did not move. The layout line names the
  window's size: `windowWords()` is the one place the page reads `innerWidth` and `innerHeight` (words
  only, no measure; pinned in `TheFrame`). Nothing of it runs on the tick; `showOffline` (called each
  second while the stream is lost) fills the pop-up only when the banner changes.
- **The write** (`service.py`): refuse, never repair, one key, the rest of the file byte for byte as
  `json.dumps(indent=2)` writes it (so `config.example.json` lost its blank lines and comes back byte
  for byte but for the key's line); the signature looked at before each try of the rename; then the
  live look on the file just written, its recorded signature dropped first. A key written twice
  anywhere is refused, not only at the top or in the key's group as the settings design has it: the whole
  file is written again, so json's choice of the last would drop the first. A text to be written
  over `config.MAX_CONFIG_BYTES` is refused too (409), for the value already held as well: the
  indent made a one-line file of 400 KB 2.6 MB, which `read_config` then refused, so every setting
  took its default at the next start (review T081 F1). An empty file is worded "it is empty".
  **Accepted limit** (the user, 2026-11-29, F5): an editor's save landing between the last look
  and the end of the rename, the rename included, is replaced, with no error for the editor
  (review T081: 38 of 600 saves 0 to 3 ms after a request); `replace_if_unchanged`'s docstring
  has the measurement, and why holding the old file open is no cure.

**Tests:** `SettingsReader`, `SettingsEndpoint`, `SettingsOverHTTP` and the settings route in
`Endpoints` (`test_wiring.py`); in `test_page_static.py` the `.set` media block, `windowWords`, the
tick and `showOffline` pins, the dialog outside the frame and the gear after the `<nav>`, and
`.set__gone` in `SURFACES`; `SettingsInTheBrowser` and `SettingsWithoutTheService`
(`test_page_browser.py`, real pointer and key events: the modal, Escape, the dimmed page, a base
typed and Enter, `0,300,0`, Light and Portrait from the pop-up, the note's button, a press let go
outside, a change held with the Fetch domain and an answer with `"applied": false`, markup in a
reason, a second page, the floor at 1920 x 1080, 1080 x 1920 and 1280 x 720, the service stopped,
`--base`; since the fix round of review T081: the gear's size and gap and the strip's names from
1500 to 1920 px, Shift+Tab from each starting place, the focus back after a choice, a refusal after
the close in the toast, a 403, no answer and a timeout worded, a second change held, a forced
layout that matches the window, a short and a narrow window and the dimmed page). The captures
(29, with contact sheets) are in the git-ignored `.claude/scbot/notes/T043/captures/`.

*("### Stage S4-B: the Claude terminal's switch in the pop-up (2026-11-30)", which followed here and also holds the pop-up's "Rig controls" part, is in `terminal-switch.md`. The pop-up's other rows: *Frame rate capture* in `frame-capture.md`, *System stats* and *Stats colors* in `stats-panel.md`, "Force feedback" in `ffb-page.md`.)*
