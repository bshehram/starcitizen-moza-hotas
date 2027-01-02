# The look: the base color and the light look

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 7664-7731, 7870-8047. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Where the light look's opening says the pop-up "will set it": it does, since settings stage S3 (`frame-and-settings.md`).

Sections:

- The base color: `scdash/theme.py`, one reader of `config.json`, the live look, the signature can miss a write, `Theme`, the page, the diagrams; measured and seen
- The light look: `theme.LIGHT`, one mechanism (the stylesheet), signal surfaces keep the dark look, the toast's shadow, each key of a settings group is judged alone, the live look, the ring
- Tests; the review's fixes; measured and seen; captured

## The base color (2026-11-28)

Built in stage A (its stage B, the setting on
the desk panel, is overtaken by the settings pop-up). One setting,
`theme.base` in `data/config.json` (an RGB triple as MOZA Cockpit writes an LED color, default
`0,0,255`), from which the page takes every color but the fixed ones.

- **`scdash/theme.py`** is the reference module (the vectors under it are exact, so do not
  "tidy" it): `parse_base`, `derive(base, look=DARK)`. The light look added a second `Look`
  record and rewrote `sheet()` ("The light look" below).
- **One reader of `config.json`**, `config.read_config`: at most 1 MB and one byte, read binary,
  decoded as `utf-8-sig`, `ValueError` and `RecursionError` caught, only an object taken. Used by
  `load_settings` at the start and by the live look, so one file never means two things. Since it,
  a file with a byte-order mark is read (it gave every setting its default before), and one nested
  100,000 deep gives the defaults with a note instead of raising out of `load_settings`.
- **The live look** (`Service._refresh_theme`, beside `_refresh_plan` in `_after_read`, and once
  in `_run` before the server starts, so `/theme.css` and `status` are right from the first
  request): at most every `PLAN_CHECK_SECONDS`, on a turn that runs anyway (no wake-up of its
  own: about 10 s with no game process is the design); one `os.stat`; a read only when the
  signature (size, `st_mtime_ns`) differs from the one recorded. **The signature is recorded only
  once the content was judged, the one taken before the read** (PlanStore's rule): a file held for
  a moment is read when the hold ends, untouched (`ThemeHeld`). The new `Theme` is made before
  anything is recorded, so a failing derivation loses nothing. Only `theme` (its base and its
  appearance) is taken live; a changed other known setting is logged as needing a restart
  (unknown keys are not mentioned:
  a restart does nothing for them either). The first look stands for the start's read and notes
  nothing; but when it cannot use the file (held, a folder in its place, damaged), the start most
  likely could not either and ran on the defaults, so the first look that can read the file
  names every known setting it holds as needing a restart (`_started_on_defaults`; the theme
  review's P2). The start's own read is not known to the service: one that worked, followed
  within that moment by a look that did not, would get the line too. A damaged file keeps the
  current base and its `from`. With `--base` the file's `theme.base` is not read (its
  `theme.appearance` still is, at the start and live); `start --base` when an instance already
  answers starts nothing and says the flag was not applied.
- **The signature can miss a write** [seen 2026-11-28, the review T034]: two writes of the same
  size less than about 1 ms apart can share (size, `st_mtime_ns`) on this PC (242 of 300
  back-to-back rewrites did; none of 100 with 1 ms or more between them), so a change written
  that soon after a look's read is not seen until the file changes again. By hand that cannot
  happen. The settings pop-up's own write of `config.json` must therefore not
  rely on the look to see it; how it does without is the settings pop-up's to settle.
- **`Theme`** (in `service.py`) holds one base's tokens in both looks, the appearance, the sheet's
  bytes and its revision; it is replaced whole, never changed in place, because a worker thread
  serves `/theme.css` from it.
  The theme is not a board input: a change sets `_dirty`, which makes that turn publish.
- **The page**: `app.js`'s `applyTheme` compares `service.theme.rev` (used only when it matches
  `^r[0-9a-f]{12}$`) with the `--theme-rev` its applied sheet sets, and swaps the link: the new one
  in after the current one, the old one out on `load`; on `error` the new one out and one retry
  5 s later. Each message may ask once, so a base changed twice within one merge of messages is
  not missed. The page holds no token name and derives nothing. `style.css`'s `:root` colors are
  `derive((0, 0, 255))` in the dark look, with `color-scheme: dark`, plus the fixed tokens (status
  colors, their fills, the failed-preflight screen's five, `--c-claude`, `--c-shadow`,
  `--c-scrim`): what the page shows when `/theme.css` did not load. Change them by running the
  module (a test compares them), never by hand.
- **The diagrams** are masked boxes: `.dg__img` is a `<div role="img">` whose `--art` is set from
  script to `url("/rig/<image>")`, drawn in `--c-text` through that mask. Without `--art` the
  mask falls back to a transparent image: a masked box with no mask is a solid rectangle. The
  image is fetched when the box is drawn, as the `<img>` was.

**Measured and seen** (2026-11-28, the game running on the PC) [seen]: a look that finds the
file unchanged costs about 8.5 µs (one `stat`), one with a new base about 1 ms (read and
derive; a single cold derivation up to 30 ms, `255,128,0` the dearest). In headless Edge against
a real instance, a change of `config.json` recolored the open page in 0.5 to 1.0 s with a
stand-in game process and in 8.4 to 9.0 s without one (one loop turn), each time with no reload,
one theme link left and the accent equal to the module's. The real page was captured at four
bases (Mining, Now, the rig reference under Salvage and the failed preflight, both ways up, and
Mining with the terminal region on), and the captures were judged for color against the
mockup's. Not seen: the side monitor beside the lit rig, which only the user can judge.

## The light look (2026-11-28, settings stage S1)

Built in stage S1, with the user's
answers of about 2:15 PM: the small status marks on the light ground are the 4.6:1
shades, the alerts keep their own colors on their dark fills, and the diagram's changed numbers
get a ring in both looks. One more key, `theme.appearance` in `data/config.json`: `"dark"` (the
default), `"light"` or `"system"`. The pop-up that will set it is stage S3; today it is set in the
file.

- **`theme.LIGHT`** is the dark record mirrored in contrast around the ground,
  `(Y' + 0.05) * (Y + 0.05) = MIRROR_K`, so every pair of tokens has the same contrast ratio in
  both looks. Chosen, not mirrored: the ground (0.90), the accent's chroma (0.25), one accent
  luminance for every hue (0.0617), the look's own ink blue for a base with no color, and the
  status inks `#007845`, `#905E00`, `#D30013` (`fit(INK_Y, INK_C, hue)`, 4.6:1 on the darkest
  light ground). The quiet rule runs against the inks: the light accent goes quiet only on red and
  orange rigs, and by 0.219 at most.
- **One mechanism, the stylesheet.** `theme.sheet(dark, light, appearance)` writes every derived
  token as `light-dark(<light>,<dark>)` and `color-scheme` from the appearance (`light dark` for
  `"system"`); the revision covers both, so a change of either reaches the page as a base change
  does (the link swap). The page needed no script and no attribute: `app.js` and `index.html` are
  unchanged. `style.css` holds the status colors, `--c-shadow` and `--c-scrim` as pairs (the dark
  halves are the old values; tests pin both halves), and `color-scheme: dark` on `:root` as the
  fallback when `/theme.css` did not load.
- **Signal surfaces keep the dark look.** One rule gives `.alert`, `.toast`, `.si--bad`,
  `.app.is-fail .view` and `.app.is-fail .feed` `color-scheme: dark`; a second says the text color
  again for those that set none of their own, because `color` is inherited already resolved [seen:
  without it an alert's title took the light look's ink, rgb(18, 21, 26)]. A fixed fill
  (`--c-warn-tint`, `--c-bad-tint`, the hatching, the failed-preflight colors, `--c-on-bad`) is
  used only inside a surface: the failed preflight's own fills are written under
  `:where(.app.is-fail .view)` and the red alert's under `:where(.alert)`, which add no
  specificity (`.alert.alert--bad` would have beaten `.offline`'s padding), so the static test can
  prove the containment from the source.
- **The toast's shadow is the page's** (the user's answer of 2026-12-02, [`DECISIONS.md`](../DECISIONS.md)
  ST-9; T180). The toast stays a signal surface, but its shadow falls on the page, so it follows the
  look as the desk panel's does: `rgba(24, 32, 48, .22)` in the light look, black at 55 % in the dark
  one as before. `var(--c-shadow)` on the toast would resolve under its own `color-scheme: dark`, so
  it takes `--c-shadow-page`, registered with `@property` as an inherited `<color>` and set on `:root`
  from `--c-shadow`: a registered color holds the color `light-dark()` chose on `:root`, and the toast
  inherits that color. Unregistered, the property would carry the pair to the toast and resolve it
  dark there [seen 2026-12-02 in headless Edge: T180's prototype, and its mutation that took the
  `@property` out, which both tests below catch]. So the toast's shadow is the one color of a signal
  surface that is not the dark look's; the walk of every drawn element stages no toast. Held by
  `test_page_static.BaseColor.test_the_toast_s_shadow_is_the_page_s` (the rule as text) and
  `test_page_browser.LightLookInTheBrowser.test_the_toast_s_shadow_follows_the_look` (the computed
  shadow against the desk panel's under "light", "dark" and "system" with either scheme, the toast's
  own colors unchanged).
- **Each key of a settings group is judged alone** (`config._check` with its notes): a refused
  `theme.appearance` takes `"dark"` and leaves `theme.base`, and the other way round; this holds
  for `window` and `terminal` too, and a key a group does not have is noted (stage 4's `_check`,
  kept in the merge onto `main`; `WHOLE_BLOCK`, which refused the theme whole, went). A group that
  is not an object is refused whole, as before. `config.theme_setting(obj, flag_base=None)`
  returns `({"base", "appearance"}, given, notes)`.
- **The live look** takes the appearance beside the base and logs `theme appearance light (was
  dark)`. `--base` now fixes only the base: the look runs with the flag too and takes the file's
  appearance (`theme_setting(obj, flag_base)` drops the file's `theme.base` before it is judged,
  so it is not noted either). Its two lines about the file are worded for the base in use: a
  refused `theme` says `using {'base': '<the flag's base>', 'appearance': 'dark'}`, and the file
  gone says `the theme takes the default look, dark; the base stays <the flag's base> (--base)`,
  or without the flag `the theme takes its defaults, base 0,0,255 and the dark look` (the review
  T049's F7: they named 0,0,255 and the default base under the flag). The start's own notes
  (`load_settings`, in `scdash.py`) still judge the file's `theme.base` under the flag, as in stage
  A: a refused one there is noted with `using '0,0,255'`.
- **The ring** (`.dn--em:not(.dn--axis)`): 2 px of the accent 2 px off the disc, 4 px pointed at
  or opened, where a plain number's is 3 px as before; an axis word keeps its box.
- `service.theme` and `status.theme` gained `appearance` and `pale_light`; the `Theme` line of
  `status` reads `Theme     0,0,255 (config.json), dark`. `fixed` is stage S3's.

**Tests** (each shown to fail without what it checks: 23 mutations, all caught, the run's list in
the git-ignored `.claude/scbot/notes/T006/`): `LightRecord`, `DeriveLight`, `LightSweep` and `Sheet`
in `test_theme.py` (the mirror, the inks, the light vectors, the sweep under `LIGHT` with the inks
at 4.5:1 and the accent 0.200 or more from the text, the two-look sheet byte for byte);
the appearance cases among the `Theme*` classes of `test_wiring.py` (each key alone,
the start's appearance, the appearance live in process and over HTTP, `--base` with the file's
appearance, the `Theme` line); five rules in `BaseColor` of `test_page_static.py` (the pairs, the
dark fallback, the two surface rules, every fixed fill inside a surface, the ring; each checker
first run on made-up rules that break it); and `LightLookInTheBrowser` in `test_page_browser.py`
(each appearance under each emulated scheme; the failed preflight's view and feed, a red, an amber
and a green alert, the strip's red cell and the toast captured in both looks one pixel inside
their boxes and compared to the pixel; the ink on the ground and the fixed color inside an alert;
"system" following the scheme with no message; the 18 px floor in every view in the light look;
the ring in both looks). `EDIT` there rewrites each message, for the alerts and marks a log does
not have. A capture waits until no animation runs: the failed preflight's head fades in when it is
drawn again, and `--force-prefers-reduced-motion` does not stop it (its `arrive` animation is not
in the reduced-motion rule; not changed here).

**The review's fixes** (T049's findings F1 to F5 and F7, made by T050 on the merge onto `main`,
each with a test that fails without it; the mutation run is in the git-ignored
`.claude/scbot/notes/T050/`):

- The rule that sets `color-scheme: dark` names exactly the five surfaces, in order
  (`test_page_static.SURFACES`): a page part added to it used to pass. Stage S3 extends the list on
  purpose, in the stylesheet and in `SURFACES` together.
- `test_every_drawn_element_in_the_light_look` (`LightLookInTheBrowser`) walks every drawn element
  of every view, both ways up, with three alerts and a red feed line, the desk panel, the "no
  connection" banner and the rig reference under Salvage, in both looks, on the class's scene and
  on a second one with data (the whole of `run_a.log` with its plan, in a second tab: the class's
  scene draws most views as an empty frame, and no figure with a unit, so `.fig__unit` added to the
  dark rule passed the walk there); about 70 s. Outside the five surfaces (the design's list, not
  the stylesheet's, so a part wrongly put in the dark rule is caught) the scheme is light, no color
  is one only the dark look has, and text of its own is 4.5:1 or better on the first ground under
  it; inside them every color equals the dark look's. It is the review's probe `p_page.py`, made a
  test.
- The fixed-fill check counts only the element and its ancestors (`ancestry()`): a part followed
  by `+` or `~` is a sibling (`.alert + .pickbar` is outside the alert; `.alert .x + .y` is inside
  it, since siblings share a parent).
- `color: inherit`, `unset`, `initial`, `revert`, `revert-layer` and `currentColor` are no color of
  a surface's own (`NOT_OWN_COLOR`): such a surface belongs in the second rule, and a rule that
  gives a surface one of them is reported even when the surface is in the second rule (placed
  after it, it undoes it: the review's own mutation, which the fix it proposed would not have
  caught).
- The file gone and a damaged file are tested from the light look too (`gone_from`,
  `damaged_from`): gone gives the default appearance, damaged keeps the current one; both check
  the theme the service holds and the sheet it serves, not only the last message (a change made
  without a publish passed).
- An axis word's box is checked on the levers page under Salvage, where "Dial" changes job (on the
  grip's front page the list was empty, and `all()` passed on nothing).
- The `--base` lines above, and README's "a refused word ... the page takes the dark look" (it said
  "stays dark": a light page turns dark).
- The pixel test of the signal surfaces counts a pixel as differing only when a channel moves by
  more than 1 of 255 (`PIXEL_NOISE`). The red hatching's repeating gradient is painted 1 of 255
  apart from one paint to the next, on a lattice along its stripes [seen 2026-11-28: T049 once on
  the failed preflight's view; the lead's whole suite twice on main, 12,784 pixels of the red
  alert, every one off by exactly 1 on the two hatching colors, the text, icon and border equal];
  a look difference is tens of units.
- The test's own alerts carry one fixed time in both looks (`ALERT_T_MS`, in `show_alert` and in
  `stage()`'s alerts). The page writes an alert's `t_ms` beside its kind as a clock time, and the
  time was read from the clock for each look, so a minute that ended between the dark and the
  light shot changed that line [seen 2026-11-28, T050: the amber alert, 69 pixels, all in its kind
  and time line].
- A pair of shots is compared only when both were taken under the same strip text, read just
  before and just after each shot (`capture`, `STRIP_TEXT`); otherwise the pair is taken again,
  back to back, at most `RETAKES` (3) times. The strip's clock has proportional digits (its
  `font` shorthand resets `.num`'s `tabular-nums`; the rule dates from stage 2), so its block
  changes width each minute and moves the blocks after it by a fraction of a pixel [seen
  2026-11-29, T050: 277.22, 277.53, 277.72 and 275.61 px at 5:23 to 5:26 AM; the joystick cell
  146 then 147 px wide after `INNER_BOX`'s rounding, which failed one class run in five]. A
  difference under one strip text still fails.
- A surface that differs gets up to `DIFF_PAIRS` (3) more pairs, each back to back, and passes
  when any dark shot of it matches any light shot to `PIXEL_NOISE` (the lead's choice,
  2026-11-29). The renderer paints a small icon's edge in one of two states from one paint to the
  next, either look in either [seen 2026-11-29, T050: the four corner pixels of the failed
  preflight feed's first 18 px icon, (125,131,147) or (115,120,134); a first pair differed in
  about 6 runs of 17, and once a retake differed too with the states swapped; waiting up to 1 s
  after the animations did not change it], while a look difference is the same at every paint
  and never matches. Every differing pair goes to stderr ("... differed on N pixels between the
  looks in pair K ...") with its shots kept in a `scdash-shots-first-` folder. Shown not to let a
  look difference through: each CSS mutation that changes a captured surface's paint fails after
  every pair (T050's `mutate_paint.py`, in the git-ignored `.claude/scbot/notes/T050/`).
- `LightLookHarness` checks all of it with no browser: `differing` at `PIXEL_NOISE` (1 of 255 the
  same, 2 counts); `show_alert` and `stage()` run on a page that records their scripts, just
  before and just after a minute ends; and the pixel test itself with `capture` scripted (a pair
  the strip moved between is taken again; a difference once passes on the next pair, one for two
  pairs on the third; the two states swapped pass by a cross-match; a difference that stays
  fails after every pair; a strip that never holds fails), and `capture` on a page whose strip
  changes during the shot.

F6 (the toast's dark shadow on the light page) was left for the user's call, and settled on
2026-12-02: the shadow follows the look ("The toast's shadow is the page's" above).

**Measured and seen** [seen 2026-11-28, the game running]: `derive(base, LIGHT)` takes 0.6 to
1.9 ms (the dark one 0.6 to 21 ms, red and orange the dearest), so a `Theme` costs up to about
23 ms, at the start and on a change only.

**Captured** [seen 2026-11-28, headless Edge 158, the game running; the git-ignored
`.claude/scbot/notes/T006/captures/`]: the real page under `"light"` at bases `0,0,255`,
`0,255,0`, `255,0,0` and `255,255,255` (Mining, Now, three alerts, the rig reference under
Salvage, the failed preflight, both ways up with the terminal off, and Mining with it on), looked
at beside the mockup's `look_*` and `inks_bases` sheets: the same look, with the 4.6:1 inks. In
the dark look, the same screens and the desk panel at the four bases, from this build and from
`30c841c` side by side with the page's clock frozen in both: 38 of 57 identical; the rig
reference differs only where the ring is drawn (about 5,000 pixels); Mining and Now in portrait
on 11 to 43 pixels by at most 2 of 255 (the renderer's own noise); and the desk panel, with a
timer list long enough to scroll, only in its two native scroll bars, which are now dark. Under
`"system"` a headless page with no emulated scheme showed the dark look on this PC
(`prefers-color-scheme: dark`; Windows' app mode is dark): headless Edge follows the system
setting, not the light look the settings design expected. Not seen: the real app window (not opened
while the game ran), the side monitor, a change of Windows' app mode.
