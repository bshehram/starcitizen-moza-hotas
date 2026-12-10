# The last known values with no game running (T543, stage K-D of T539)

**Chosen: variant 2, with the hand-over** (the user, 2026-12-09, about 2:50 PM): the "Last known" block in the
idle view, and the last known balance kept in the strip's aUEC cell while the game starts, until the live one
arrives. Built by T539 stage K2 (`web/app.js`: `vIdle` with `lastKnown` and `drawLastKnown`, from the idle
model's `last_known`; `renderReadouts` with `roHandOver` and `roBalKey`, from the payload's top-level `last`;
`web/style.css`: this folder's `idle-last.css` moved in as it is; `tests/test_page_last.py`). Variant 1 (the
strip cell with no game, the "Last ship" block) is not built; of it only the cell's look (`si--last`, the time
in the key) is used, for the hand-over. The full mockup (snapshots of the built page, the scripts, 58 captures,
`measured.json`) stays git-ignored in `dashboard/data/design/idle/`; this folder holds this file, the
stylesheet and eight captures of variant 2 (`captures/`).

Designer's file, 2026-12-09. Drawn, rendered and captured headless; not built, not seen on the side
monitor. Brief: `.claude/scbot/notes/T539/briefs/idle.design.brief.md` (plan T539 §1, §5.8). The
user's answer to Q1 was A: the balance and the last ship's fuel, each with its time.

## What it is for

With no game running the user glances at the side screen and reads: what did I close with, and how
old is that. Nothing is operated. Every value is the last one the dashboard held (payload `last`,
present only while no game runs) and always carries its own time, so an old balance is never read as
the current one.

## The two variants

Both are drawn on snapshots of the built page (main `f3ab418`, `web/style.css` copied as `built.css`,
the service's `/theme.css` for the default base as `theme-dark.css` / `theme-light.css`), with every
played value replaced by an invented one. Both use one new block, `.lastk`, built from the system's
own parts (below).

**Variant 1, the strip.** The strip's aUEC cell (`#b-bal`, `.si--bal`) stays shown with no game,
carrying the last figure: its key reads `aUEC · 1:11 PM` (the time in the key, uppercase as every
key), the figure one step down from live text (`--c-text-2`, class `si--last`). Cut short: the key
reads `aUEC · CUT SHORT 1:11 PM`, "cut short" in `--c-warn`. The fuel has its place in the idle
view: a `.lastk` block headed "Last ship" (the ship and its fuel, no balance).

**Variant 2, the idle view (my pick).** The strip as today. A `.lastk` block headed "Last known"
holds the balance and the ship with its fuel, each with its time, between the facts and the bottom
row.

**My recommendation: variant 2, with the hand-over from variant 1 if the user wants one.** Variant
2 keeps the three values and their times together under one heading, gives the balance the facts'
figure size (44 px, 72 px in the tall shape) instead of the strip's 21 px, and costs the strip
nothing. Variant 1's merit is that the balance stays where it is in play; its costs: the time must
fit in an 18 px key, the cut-short mark is said twice (strip and block), and at the longest values
the strip's place gives way to almost nothing (49 px in landscape, 96 px in portrait: `v1-long_*`).
At real balances (6 to 9 digits, `aUEC · 1:11 PM`) the strip cell is 183 px and the place keeps 529
px in portrait.

## Layout and measurements (rendered, measured in the page)

| Screen | Block height | Room left under it | Strip |
| --- | --- | --- | --- |
| v2 fresh, P-on / P-off / L | 145 / 175 / 145 px | 378 / 536 / 189 px | as today |
| v2 longest, P-on / P-off / L | 284 / 339 / 284 px | 239 / 372 / 50 px | as today |
| v1 fresh, P-on / P-off / L | 135 / 158 / 135 px | 388 / 554 / 199 px | cell 183 px; place 529 (P), 285 (L) |
| v1 longest, P / L | 176 / 176 px | 346 / 158 px | cell 390 px; place 96 (P), 49 (L) |

In all 58 screens: no computed text under 18 px in the new parts (20 px is the least in the tall
shape), nothing clipped, nothing past the view's edge, the view does not scroll. The longest ship
name ("Anvil F7C-M Super Hornet Heartseeker Mk II") fits whole in every shape; its ellipsis rule is
there for longer ones. The 18-digit balance is whole everywhere (390 px at 44 px, 637 px at 72 px).

Where it sits: in `vIdle`, a block after `facts` and before `bottom` (the view's flex column, gap
`--s-6`; `bottom` keeps `margin-top: auto`, so the block takes room from the empty band, never from
the bottom row). Portrait on: the band left is 239 to 388 px; landscape: 50 px at the longest
(tight, but whole), 189 px at real values.

## Each element

- **Head** (`h2.label`: `.cap` + `.asof`): "Last known" (v2) or "Last ship" (v1). Its right side
  is empty after a clean quit (the hello line already gives the session's end) and reads
  `⚠ CUT SHORT 1:11 PM` (`last.when_text`, icon `#i-warn`, `--c-warn`) when `cut_short` is true.
- **Balance** (v2 only; v1 in the strip): `.fig__line` with `.fig__num` (`--t-2xl` 44 px; `--t-3xl`
  in the tall shape, computed 72 px) and `.fig__unit` "aUEC", then `.asof` "As of 1:11 PM" under
  it. Example `1,284,350`; longest `999,999,999,999,999,999`. Never cut, never smaller: its column
  is `max-content`. A balance over 11 characters (over 999,999,999) puts the block in one column
  (class `lastk--long`, set by the page from the text's length), the ship under it.
- **Ship** (`.lastk__ship`, a grid of five columns: key, meter 96 to 240 px, value, spacer, time):
  the name (`--t-l` 26 px, `--t-xl` tall; one line, ellipsis) with its `.asof` on the right; then
  H2 and, when sent, QT, each a row as the band words them: key (the band's `rd__k` look), segmented
  meter (`meter meter--live`, `--v` = `fill`), value (`--t-m`, `--t-l` tall), its own `.asof` on the
  right. Tones as the band's: `warn` amber, `bad` red, on the value and the lit cells. Examples:
  97 % fresh, 14 % warn (old), 8 % bad (cut short), 100 % H2 and QT (longest).
- **Times:** "1:11 PM" today, "Dec 8, 8:03 PM" another day, always "As of ..." (`.asof`: 18 px,
  condensed caps, `--c-text-3`). Old values get no other mark (my decision: the date form is the
  mark).
- **Two columns, one column:** two columns (balance | ship, a hairline between) in every region
  over 900 px wide, which is all four of the user's shapes; one column under 900 px or with a long
  balance.

## States (each drawn and captured)

| State | Screens | What shows |
| --- | --- | --- |
| None | `none_*` | the page as today (no block, no cell, no dash) |
| Fresh | `v1-fresh_*`, `v2-fresh_*` | all at 1:11 PM, fuel 1:06 PM |
| Old, mixed ages | `v1-old_*`, `v2-old_*` | balance Dec 8, 8:03 PM; ship Dec 5, 6:47 PM; fuel 14 % warn, Dec 5, 6:40 PM |
| Partial: balance only | `v1-partial_*`, `v2-partial_*` | v2: the balance alone, full width; v1: the strip cell, no block |
| Partial: ship, no fuel | `v1-nofuel_P-on`, `_L-on`; `v2-nofuel_*` | the name and its time, no H2 row |
| Cut short | `v1-cut_*`, `v2-cut_*` | the head's warn mark; fuel 8 % bad |
| Longest | `v1-long_*`, `v2-long_*` | 18 digits, the 42-character ship, H2 and QT, "Nov 26, 12:59 PM", cut short |
| Game starting (hand-over) | `hand-menu_*`, `hand-live_*` | the strip cell with the last figure and its time in Preflight's main menu, then the live cell |
| Light look | `v1-fresh_P-on-light`, `v2-fresh_P-on-light` | the same on the light tokens |

Sizes: `_P-on`, `_P-off` (1080x1920), `_L-on`, `_L-off` (1920x1080), terminal region on and off.

**The hand-over** (one variant, the user decides): while the game starts and sits in the main menu,
the strip's aUEC cell shows the last figure as in variant 1 (`aUEC · 1:11 PM`, dimmed); when the
live balance arrives the cell turns live (key `aUEC`, full text), in place, nothing moves but the
key's words. Today the plan passes `last` only while no game runs, and `renderReadouts` hides the
cell under the rules `no_game` and `menu`; a hand-over needs the service to keep `last` until
`readouts.balance` comes, and the page to draw it in the cell until then.

## What is new and what is reused

New: the block `.lastk` and its parts (`idle-last.css`, 50 lines) and the variant-1 cell modifier
`si--last`. Reused: `.frame` with `--fill: var(--c-pane)` (as `.idle__last`), `.label` / `.cap` /
`.asof`, `.fig__line` / `.fig__num` / `.fig__unit`, the meter and its tones, the band's key look,
the icon `#i-warn`. No new color, type size or token.

## What the page stage would build

`vIdle` gains one block from `last` (keys of plan §5.8) in a guard of its own; `meter()` sets `--v`
(no style attribute: CSP); `lastk--long` from `balance.text.length > 11`; a row only for a value
that is there (null ship: no ship cell; null `fuel.text`: no H2 row; null `qt_fuel`: no QT row);
nothing at all when `last` is null. Variant 1 also: `renderReadouts` draws `last.balance` in
`#b-bal` under `no_game` with the class `si--last` and the key's words.

## Not proven

- Not built, so not measured on the page's own fit: the snapshots freeze the built page's fit at
  one moment; the block's room was measured against that layout.
- Not seen on the side monitor; no real `last` payload exists yet (stage K1).
- The text sizes in the tall shape come from the built tokens as computed (72 px balance), not from
  a rule of mine.
- Seen in passing, not this task's: in a snapshot of the tall shape, a five-character "aUEC from
  sales" figure ("48,500") at 92 px ran into the next fact's column. The snapshot froze the page's
  fit, so whether the built page does this is **[verify]**.

## Decisions

| Question | Recommendation | Costs | Answer |
| --- | --- | --- | --- |
| Variant 1 (strip) or variant 2 (idle block)? | 2 | 1: the place in the strip gives way at long values, the time in an 18 px key; 2: 145 px of the idle view's empty band | 2 (the user, Dec 9) |
| The hand-over at the game's start? | yes, in the strip cell | a plan change (the service keeps `last` until the live balance) | yes (the user, Dec 9) |
| Cut short worded "Cut short <time>" in amber with the triangle | mine | open to change | - |
| The head's time only when cut short | mine | the clean quit's time is in the hello line | - |
| No extra mark for a value from another day | mine | the date form is the mark | - |
| Variant 1's figure in `--c-text-2`, not the stale band's 45 % opacity | mine | at 45 % the key's text-3 falls to about 3:1 | - |
