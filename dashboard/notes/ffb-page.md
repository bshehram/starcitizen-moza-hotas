# Force feedback in the dashboard: the service's half and the page

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 7308-7409. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Sections:

- Read, never written; one writer; no list of effects; the fence; the pace; exit 1; tests
- The page: the band, the settings pop-up's first part, the window, a change, fitting, not drawn
- Measured; tests; captures

## Force feedback (plan T693 stages B3b-1 and B3b-2, 2026-12-13)

The dashboard's side of the force feedback service (`ffb/`, a process of its own; the plan is
`.claude/scbot/notes/T693/PLAN.md`, git-ignored). Stage B3b-1 is the service's half: the message's
`service.ffb` block, `status.ffb` and `POST /api/ffb`; stage B3b-2 is the page ("The page", at this section's end).
Shapes and answers: `STATE.md`, "Force feedback". Module: `scdash/ffb.py`.

- **Read, never written.** The dashboard reads `ffb/data/status.json` and `ffb/data/settings.json`, stats
  `ffb/data/lock` (installed = it exists) and opens nothing else there. Both files are opened with
  `winutil.open_shared`, so a read never makes the service's replace fail.
- **One writer.** A change from the page runs the service's own `python ffb/scffb.py set` (`ffb.Writer`):
  the rules on disk write the file, so an effect added to `ffb/` after the dashboard started is never
  dropped from it. Do not import `scffb` into `scdash/`: only `tests/test_ffb.py` imports
  `scffb.settings`, to hold `read_settings` to `load`.
- **No list of effects.** The rows are whatever names the status lists (33 since Dec 13: the 21 of plan T693 §13 and the 13 of §13.16, the ping
  counted once; the block holds up to `MAX_EFFECTS`, 64);
  `ffb.EFFECT_WORDS` only gives words for seven of them, and a status entry may carry its own `label`
  and `text`.
- **The fence.** No test instance reads or writes the real `ffb/data/`: under `SCDASH_TEST_NO_GAME` a
  live instance has no folder unless `SCDASH_TEST_FFB` names one (`service.log` then says
  "...the force feedback service's files are never read (the tests' fence)"); the tests give
  `Service(ffb=(folder, script))` with a temporary folder. A replay has none.
- **The pace.** Every 2 s while installed, the loop woken for it; one stat every `process_check_seconds`
  while not. Measured (2026-12-13, about 6:47 PM, the game not running) [seen]: one look with both files
  present and a 14-effect status, 0.297 ms of CPU (2,000 looks, `time.thread_time`), so about 0.15 ms of
  CPU a second.
- **Exit 1** of `set` means "the settings file is not valid", but an uncaught exception in `scffb` (an
  import error while `ffb/` is being edited) exits 1 too: the handler reads the file again, and only a
  file that reads invalid answers 409; else 503.
- Tests: `python -m unittest test_ffb test_ffb_service` from `dashboard/tests` (45 tests, about 7 s; the
  writer's tests run the real `ffb/scffb.py set` on temporary folders, so they need `ffb/scffb/` to
  import).

### The page (stage B3b-2, 2026-12-13)

The design the user picked on Dec 13, about 6:19 PM (DECISIONS TM-27 and ST-18; the Designer's mockups are in the
git-ignored `data/design/ffb/`, T717): built in T737 and finished in T739. Everything comes from `service.ffb`,
checked again by the page (`ffbOf`: the kinds, the name rule, an array of rows) and written with `textContent`;
`null` or absent draws nothing and leaves the page as it was. The code is the block "force feedback" in
`web/app.js`, right before `wireSettings()`; the style is `.ffb` and its kinds, `.rd--lamp.rd--two`, `.rd .ffb`
and `.ffbset__*` in `web/style.css`, copied from the Designer's `ffb.css` (tokens only, no forms B and C).

- **The band:** LAMP's cell takes a second row, `FFB` and the block's `word` (`makeBand`, `drawBand`), and the
  class `rd--two` only while the row is there; the row's word and kind are in the band's redraw key. `live`: the
  filled accent square (the word's `::before`), the word in `--c-text`; `rest`: the empty square, `--c-text-2`;
  `dry`: the empty square, `--c-text`, never the filled one; `fault`: no square, `#i-stop` and `--c-bad`;
  `unknown`: "?" in `--c-text-3`. The word never wraps (`white-space: nowrap`). The band's stale look leaves the
  row alone (`.band.is-stale > .rd--two > :not(.rd--ffbrow)`): it is not a reading of the stream.
- **The settings pop-up's first part**, "Force feedback" (`#set-ffb`, hidden while there is no block): the pop-up's
  Off / On (radios `ffb`) from `enabled`, unchecked while the file is invalid (the block's `enabled` is then null);
  the state line (the word in its look, then `text`); the amber line for an invalid file; a refusal line; the
  button "Strength and effects"; the help line ("Overall strength 80 %, 5 of 7 effects on.", or with no rows
  "... The effects are listed while the force feedback service runs.").
- **The window** is a second `<dialog class="set" id="ffbw">`, after the settings dialog, opened by the button
  with `showModal()` over the pop-up, which stays open; X, Done, Escape and a press and release on the dimmed page
  close the window only, and the focus goes back to the button (`ffbClosed`). The settings pop-up's Tab trap
  stands aside while it is open. In it: the same switch (radios `ffbw`) and state line, the help, the amber line,
  the grid (Overall, `data-key="master"`, then one `.lim__r` per entry of `effects`, in its order, built again only
  when the names or their order change: `ffbBuild`), the line for no rows, and the cap line from `cap` (a whole
  number as it is, else one decimal; null: "?"), no figure for it in the code.
- **A change** is `POST /api/ffb` through `request` (`sendFfb`), one at a time with every other setting (`busy`,
  `setWait`, `limWait`, `ffbWait`); the control is busy (`aria-busy`) from the click until a message carries the
  value (`ffbCarried`), `SET_HOLD_MS` at most; a refusal puts the service's words on the control's line and the
  control goes back to the value in force. A strength field takes digits only, three at most; Enter or leaving
  the row sends it when it is 0 to 100 and not the value in force; over 100 it is marked (`aria-invalid`) and not
  sent; Arrow Up and Down move it by 5. A field typed in and not sent keeps what was typed when a message comes.
- **Fitting:** both dialogs are drawn smaller to fit by one rule, `fitDialog` (`SET_STEPS`, ST-16), each with its
  own key (`fitSettings`, `ffbFit`).
- **Not drawn:** no word for a rig mute (no knob anywhere), no `.rd--ffb` or `.si--ffb` (forms B and C), no
  `.ffbset__none`.

**Measured** (T739, 2026-12-13, 8:18 PM, the game not running, headless Edge, the terminal on, the scene of
`test_page_ffb`) [seen]: the band at 1080 x 1920 keeps its two lines and the view its 1,006 px in every state; LAMP's cell is 146 px wide
without the row and with "?", 170 with "Live", 207 with "Dry run", 254 with "Not in front" and 257 with "Base
faults" (the mockup measured 146, 170 and 254). At 1920 x 1080 the band keeps one line at everyday values (LAMP's
cell 138 to 249 px). The settings pop-up at 1080 x 1920 was drawn at step 16 without the part, 15 with it (the
mockup measured 15) and 14 with the invalid file's amber line (since Dec 19, with nine limit rows, at 14 with it: DECISIONS ST-23); at 1920 x 1080 it is at step 12 and scrolls inside
itself, as it did before the part (content 1,175 px without it, 1,307 with it, 1,345 with the amber line, in a
1,046 px box). The window with seven effects has no step: 985 px high in portrait and 925 in landscape (1,070 and
1,006 with the amber line). With the 33 effects the service lists on `main`: step 13 and no scroll in portrait
(1,822 px), step 12 and a scroll inside itself in landscape (1,600 px in 1,046).

**Tests:** `python -m unittest test_page_ffb` from `dashboard/tests` (20: six as text, V13, V14, V15, V17, the part
first and the window after the settings dialog, only the rules the build uses; fourteen in headless Edge, V1 to
V16, about 50 s). Pinned lists the build extended: `test_page_static.py` (the heads, `fitDialog`, the band's
calls, two `set` dialogs), `test_page_controls.py` (`POPUP_BOX` counts only the parts not hidden) and
`test_page_terminal.py` (`StaticRules`: `showModal` on `sp.dlg` and `fw.dlg` only). The six breaks of the brief,
each made in a scratch export and restored, and the tests that caught them: the filled square for `dry` (V2); `white-space: nowrap` off the
word (V3: in the band `.rd` keeps it on one line anyway, so V3 also holds the two state lines, where the word's own
rule is all there is, beside the status's longest sentence, both ways up); the rows from a fixed list (V14 as text
and in Edge, with V7, V9 and V10); `innerHTML` for a label (V15 as text, and V14/V15 in Edge); the busy mark
dropped (V8); the invalid state's controls enabled (V11). The captures found one more: the cap line's "?" took the
page's boxed quality badge (`.q`, a border and padding); it is `.ffbset__q` since, and V12 holds it plain.

**Captures** of every state, portrait and landscape, are in the git-ignored `data/design/ffb/built/`
(`<part>-<state>_<P|L>.png`, `measured.json`), made by `.claude/scbot/notes/T739/cap.py`. 34, taken at 8:18 PM: the band in each kind and not installed, Settings normal, invalid, not known and not
installed, the window normal, invalid, not known and with 33 effects (also scrolled to its end), and the band and
the window in the light look. Beside the Designer's (`data/design/ffb/captures/`): the band is the mockup's form A
(LAMP's cell as wide, the view as tall); Settings has the part first, where the mockup had it after Rig controls
(ST-18); the window has no knob line, its cap line words the status's `cap`, and its foot names
`ffb/data/settings.json` (the brief's changes).
