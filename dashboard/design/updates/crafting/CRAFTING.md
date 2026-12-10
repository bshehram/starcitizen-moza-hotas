# Crafting, the blueprint table, "Picked"'s BLUEPRINTS group, Now's and Idle's new lines (AC-D, T579)

Designer's private draft, 2026-12-10. Drawn, rendered headless and measured in the mockup; **not built, not
seen on the side monitor.** Brief: `.claude/scbot/notes/UPD5/briefs/AC-D.design.brief.md` (plan
`dashboard/UPDATES.md` §7.9, §7.12, §7.13; rulings U120, U124, U125, U129). The data the screens draw is
the models' shapes in AC2a's and AC2b's "The model" and AC1's "The catalog". Every text is invented.

## What it is for

- **Crafting** (hand-picked only): for each picked blueprint (up to four), what it takes and at what
  quality, where that ore is found and refined best, what the quality moves, which contract families
  hand it out, and two actions, "Pick its ores" and "Start a timer". From a seat away: **what to gather
  for the first card.**
- **The blueprint table**: the ore/contract/goods table component with a fourth spec, where up to four
  blueprints are picked.
- **Now**: two quiet additions, the picked blueprints (in "Picked") and an injury that stands.
- **Idle**: the fleet block, where each ship of the fleet was last seen. From a seat away: **which ship
  was left where.** A fact list, never a prompt.

## What wins

On Crafting the first card's needs (name, amount, quality) and its two actions never give way; every
other line gives way before a card does, a kind at a time, from every card at once (PICKS.md's rule).
On Now nothing new moves the first thing read (the place, or the next step, and the timer beside it):
the injury line sits under that row, and the craft lines are the first thing Now drops. On Idle the
fleet block keeps its first three rows over the "Last session" list.

## Layout (the system's values)

Regions used (PICKS.md "Frames and regions", IDLE-LAST.md):

| Frame | Crafting / table: bare + bar (governs) | in a seat + bar (tightest) | Now: in a seat (governs) | Now: bare | Idle: bare |
| --- | --- | --- | --- | --- | --- |
| P-on | 1080 x 1017 | 1080 x 920 | 1080 x 1006 | 1080 x 1103 | 1080 x 1103 |
| P-off | 1080 x 1497 | 1080 x 1400 | 1080 x 1486 | 1080 x 1583 | 1080 x 1583 |
| L-on | 1140 x 805 | 1140 x 752 | 1140 x 811 | 1140 x 864 | 1140 x 891 |
| L-off | 1920 x 805 | 1920 x 752 | 1920 x 811 | 1920 x 864 | 1920 x 891 |

**Crafting.** The view: the built head (`act__head`: icon `doc`, "Crafting", the quiet tool "Blueprint
table" in `act__tools`, as Cargo's "Goods table"), then one block `act__hero bpcs frame` (Mining's hero
pane): the line over the cards (`crf__top`: `picked_text` in `ores__from`'s look, and with `left_out` the
line "1 picked blueprint is not in the blueprint table", `crf__left`, icon `dot`), the cards
(`bpcs__cards`), and "+N more picked" (`bpcs__more`, counts the cards the fit dropped, cards only).

- **One or two picked: full cards.** One column under a 1500 px view (`@container view`), two side by
  side from 1500 px (`bpcs--two`), with Mining's hairline between.
- **Three or four picked: half cards** (`bpcs--half`), two to a row under 1500 px (2 x 2 in portrait and
  L-on), four in a row from 1500 px (L-off). Hairlines as Mining's half cards.

**A card** (`section.bpc`, a sibling of `.ore`):

1. Head: the name (`bpc__name`: 600 `--t-xl` caps, `--t-l` in a half card, two lines, then ellipsis
   with the whole in `title`); under it `bpc__sub`: the kind (`--t-s`, `--c-text-3`) and the time with
   the clock icon (`--t-m`, `--c-text`), no time: nothing.
2. **NEEDS** (`bneeds`, one grid with a subgrid per row): what (`--t-m`, two lines then ellipsis) | amount
   (`--t-m` 500, right) | quality ("600+", `--t-m`, `--c-text-2`, right; empty with none). Column heads
   NEEDS / AMOUNT / QUALITY (`cap`) on a full card only. A bullet before each (`--c-accent`, 10 px).
   - In a **full card** the FOUND and REFINE lines sit in a fourth column beside their need
     (`bneed__subs`, `grid-column: 4`), each a key (`cap` look) and its words (`--t-s`), wrapping to a
     second line inside the column when long. In a **half card** they sit under the need.
   - "+N more" under the list: `needs_more` (`bneeds__more`).
3. "Quality moves: fuel use, speed" (`bpc__stats`, `--t-s`, `--c-text-2`), as the model words it.
4. **FROM** (`bpc__from`): `cap` "From", then one row a family, each a **button into the contract table
   at that family** (`frow`: the text, the chance in `--t-s` `--c-text-3`, the `find` icon; 44 px high,
   hairlines between; hover and focus in `--c-accent`). In a half card the chance wraps under the text.
   "+N more" (`frows__more`) is `from.more` plus the rows the fit dropped.
5. The actions (`bpc__acts`, at the card's foot): **Pick its ores** (`pbtn`, accent, icon `pick`) and
   **Start a timer · 28 min** (`pbtn pbtn--quiet`, icon `clock`, the card's `time` in the words). Both
   48 px high, never under 18 px text.

Question 1's option B (`data-lead="from"`) moves FROM between the head and NEEDS; nothing else changes.

**The blueprint table** (`otab otab--bp`, the component as built for goods): title "Blueprints" (icon
`doc`) with "1,627 blueprints in this build's table" (`blueprints_text`); the bar: the kind filter
(`seg`: All, Armor, Personal weapon, Ship weapon, Ship component, Other = any other stored word), a
break, the name search (the rig Find's `find__box`, 44 px, placeholder "Find by name"), "Has a contract
family" (`seg` checkbox), Back (layer only), "N of 4 picked", "Show N blueprints". Columns: tick |
Blueprint (name `--t-m`; under it kind · slot · size, `--t-s` `--c-text-3`) | Needs (`needs` text, `--t-s`,
two lines) | Quality ("600+") | Time | From ("3 contract families"; "No contract family" and "?" in
`--c-text-3`). Sorts: Blueprint (name), Time (`value_time`), From (`from_n`); Needs and Quality are quiet
heads. A fifth tick is refused in the row as the ore table does ("Four at most: untick one to pick X.",
`orow--refused`, the count toned full). C5: the same table in the view's place (no Back).

**Picked** (desk panel): the BLUEPRINTS group as the goods group: the names joined by ", " on two lines,
"Picked 4:12 PM", "1 picked blueprint is not in the blueprint table" (`ppick__wait`, only above 0),
"Blueprint table" and "Clear".

**Now.** The injury line is Combat's own `act__next act__next--warn` line ("Health", the warn icon, the
text on up to two lines), a block right after the top row (`data-cut` 3.1: after the notes and other
timers, before the contract). The picked blueprints are lines of the "Picked" `hblk` (icon `doc`, one
line each, then "+3 more"), a kind at `data-cut` 6.7, the first thing Now drops (before Here's digest at
6.5 and the Picked block at 6). With no ore or place picked the Picked block holds only these lines.

**Idle.** The fleet block (`section.fleet frame`, the `lastk` pane's look) between "Last known" and the
bottom row: head "Fleet" with `asof` "The last the log saw of each ship"; rows on one grid: the mark
(icon, `--c-text-3`), the ship (`--t-m` 600, at most 40 characters wide, ellipsis), the text (`--t-m`,
`--c-text-2`, one line, ellipsis: the time is the text's end, see the rule below). Rows 4 to 6 give way
at 3.5 (before "Last session" at 3), with "+N more" (`more` plus the dropped rows).

## Each element, its states and the mockup's example

| Element | States drawn | Example |
| --- | --- | --- |
| Card head | name of 40 characters; no time (no timer action) | "Example Heavy Quantum Drive Mark Six Two", "2 h 05 min" |
| Need | ore need with found and refine; a `count` need ("3"); a need with no ore (no lines); a choice | "Recycled Material Composite 12.5 SCU 850+"; refine "+12% at Example Deep Space Refinery Station (Nov 17)" |
| A choice (`alt`) | ring bullet, the tag "A CHOICE", name and amount in `--c-text-2`, `title` "One of the options the recipe accepts: not all of them are needed" | "Example Crystal  A CHOICE  2" (C2) |
| FROM | rows (C1, C2: 3 rows and "+2 more"); known none: "No contract family hands it out" between hairlines, icon `dot`; absent (contract table missing): no FROM at all | C4 shows all three |
| Pick its ores | adding: "Pick its ores"; replacing (picked ores + its ores > 6): "Pick its ores in place of yours", `title` "Your picked ores and its 5 would pass six: its ores replace yours"; none: no button | C7 |
| Start a timer | "Start a timer · 28 min"; no time: no button | C3 |
| Line over the cards | "Picked 4:12 PM"; with `left_out` the second line | C8 |
| C5 / C6 | nothing picked: the table in the view's place; table missing: the built empty block "No blueprint table" / "This service has no blueprint table, so there is nothing to pick or craft from." | |
| Table `from` | "3 contract families", "1 contract family", "No contract family", "?" | T6 has "?" |
| T5 | the built failed state: "The blueprint table could not be built", "Try again" | |
| Fleet row | seen (icon `ship`), retrieved (`check`), destroyed (`x`): same color, no tone; the word is in the text | I1 |

## Rules a build could get wrong

- **The class names `.need` and `.needs` are taken** (Mission's materials, built). The design's are
  `.bneed*` / `.bneeds*`: reuse them or pick others that do not collide.
- A kind of card line leaves every card at once (`data-group`): refine 2.9, found 2.8, stats 2.7, FROM's
  rows past the first 2.6, the whole FROM 2.55; then cards from the last (2.1). The first card's name,
  needs and actions are never dropped; a card's needs never are while the card is drawn.
- "+N more picked" counts cards only; FROM's "+N more" counts `more` and its own dropped rows only.
- A need's name wraps to two lines before it is cut; the amount and quality never wrap and never cut.
- A choice is never drawn like a need needed whole: the ring, the tag and the quieter color together.
- FROM's absent state draws nothing (not "?", not "none"). "?" appears only in the table's From column.
- "Pick its ores" is worded by the page from the picked ores and `pick_ores` (§7.9): the replacing words
  whenever the two would pass six, never a silent drop.
- The fleet text is the model's (event, place, time); the place is cut by the model so the time shows.
  The page cuts the line's end only past the model's own bound.
- No fleet row is toned: a destroyed row is a fact (icon `x` in `--c-text-3`, no `--c-bad`).
- With the fleet block drawn, Idle's "Ships" entry is dropped (option A) or kept (option B), Q2.
- Only the table's rows scroll; the view never does.

## New to the system, and reused (PG-3)

- **New:** the blueprint card `bpc` (from `.ore`'s parts: the head's caps name, the pane, hairlines,
  half cards); the needs grid `bneeds` (a subgrid table, as `fleet__rows`); the choice tag `bneed__alt`
  (the `cap` type in a 1 px `--c-line-2` box: the one new small element); the FROM row button `frow`; the
  fleet block `fleet` (the `lastk` pane, a three-column row grid); the table's fourth column spec
  `otab--bp`. No new color, type size, token or kind of container.
- **Reused:** `act__head`/`act__tools`, `act__hero frame`, `ores__from`, `pbtn`/`pbtn--quiet`/`pbtn--sm`,
  `cap`, `asof`, `more`, the `otab` component (`seg`, `tick`, `orow--refused`, `otab__count--full`,
  `vfail`), `find__box`, `ppick__grp`, `hblk`/`hlist`, `act__next--warn`, `empty`, the icons `doc`,
  `pick`, `clock`, `find`, `dot`, `ship`, `check`, `x`, `warn`.

## Model keys the design needs that the briefs' models lack

- **None for C, P, N and I.** The words "Pick its ores in place of yours" need the count of picked ores,
  which the page has from the picks block.
- **T4 only (rows that open):** the catalog row would need `needs_all` (every need whole, worded as on
  a card) and `families` (up to 3 "giver · shape, chance" texts). Without them rows do not open; I
  recommend not opening rows (picking shows the card with both), so no key is asked for. T4 is drawn
  only to show what opening would cost.

## Not proven

- Nothing is built; nothing seen on the side monitor; no real pointer has touched the FROM rows, the
  actions or the table's filters.
- The mockup's fit is `fit.js` (the picks stand-in of app.js `fit()`); the page's own fit may order
  cuts within a level differently.
- A real blueprint table's longest name, needs text and kind words are not read (AC1 builds them): the
  mockup's 40-character name and five needs are the brief's.
- How a choice reads to the user is my judgment from the captures.

## Decisions

| # | Question | Recommendation (first) and the other | Costs | The user's answer |
| --- | --- | --- | --- | --- |
| Q1 | What a Crafting card leads with | **A: the materials** (c1, c2) / B: where it comes from (c1-from, c2-from) | B puts FROM above the needs: in P-on with four cards FROM is dropped anyway, so they differ only where FROM fits; with one or two cards B pushes the needs down by 1 to 3 rows of 44 px | no answer yet |
| Q2 | Idle's "Ships" entry with the fleet block there | **A: drop it** (i1, i2) / B: keep it (i1-ships, i2-ships) | A loses a non-fleet ship of the last session (a ship the fleet table lacks); B names fleet ships twice and costs one or two list lines | no answer yet |
| D1 (mine) | Half cards from three picks, four in a row from 1500 px | as drawn | four full cards never fit a portrait region | open to change |
| D2 (mine) | Rows of the table do not open | as drawn | T4 would need two catalog keys | open to change |
| D3 (mine) | The injury line in Combat's warn look | as drawn | the brief says "quiet": a plain line would drop the amber icon and cap | open to change |
| D4 (mine) | Craft lines inside Now's "Picked" block, dropped first | as drawn | a block of their own would cost a pane's padding | open to change |
| D5 (mine) | Fleet marks: ship / check / x, all `--c-text-3` | as drawn | | open to change |

## How many fit, and the rest measured [seen, the mockup, Dec 10]

Rendered headless (test_page_browser.Edge through tools/headless.py) from file:// pages; 192 captures
(48 screens; Crafting and table screens with the hand-pick bar, the others without), each measured with
T396's paint.js and `measure.js`. Every row is in `measured.md` beside this file. **In all 192: no text
under 18 px (the least is 18 px), nothing painted past its box, no view scrolls (only the table's rows
do), no "aboard", "claim", "owned" or "you have", and "?" only in T6's From cell.**

| What | P-on (governs / tightest) | P-off | L-on | L-off |
| --- | --- | --- | --- | --- |
| C1: one card whole, its needs, found and refine lines, FROM and both actions in sight | yes / yes | yes / yes | yes / yes | yes / yes |
| C2 (4 x 5 needs): cards drawn | 4 / 4 | 4 / 4 | 2 / 2, "+2 more picked" | 4 / 4 |
| C2: needs drawn | 20 of 20 | 20 | 10 (the two cards') | 20 |
| C2: found and refine lines | none (refine, found, stats gone) | none | none | none |
| C2: FROM rows | none (FROM gone) | 1 a card, "+4 more" | 1 a card | 1 a card |
| C3 (6 needs, +2 more): found lines | 3 of 5 (refine gone) | all 5 | none | all 5 |
| C4 (3 half cards): FROM rows | 2 of 2 | 2 | 1 | 2 |
| C7 (2 full cards) | 2 cards, found and refine gone | all | 1 card (the second gives way) | all |
| Table rows wholly in sight (T1; T6 the longest) | 9 / 8 (T6: 10) | 16 / 14 | 6 / 5 | 6 / 5 |
| T1 over Now (in a seat) | 9 | 16 | 6 | 6 |
| N1: craft lines (in a seat; bare) | 2 + "+3 more"; same | same | same | same |
| N3 (the fullest Now): what gave way | the craft lines | the craft lines | Here's digest and Picked | the same |
| I1: fleet rows (3) | 3 | 3 | 3, "Last session" gives way | 3, the same |
| I2: fleet rows (6, +2 more) | 6, the "Picked" line of Last session gives way | 6 | 6; the note and Last session give way | the same |

What gives way on Crafting, in order (the highest first; a kind from every card at once): refine (2.9),
found (2.8), stats (2.7), FROM's rows past the first (2.6), FROM (2.55), then cards from the last (2.1).
C5 (the table in the view's place) needs the host class `v--table`, as Mining's in-place table has.

## This folder

`build.py` (writes `screens/` and `index.html`; imports the picks mockup's shells), `crafting.css` (every
new rule), `built.css` (web/style.css at `02c4271`, `built.css.from`), `fit.js` (the cargo mockup's, its
`counts()` taking `data-rowsel`), `type.js`, `measured.md`, `captures/`. Capture and measure scripts are in
`.claude/scbot/notes/T579/` (`cap.py`, `measure.js`, `summ.py`, `sheet.py`).

## Captures

`captures/<screen>_<frame>[_bar].png`, frames P-on, P-off, L-on, L-off; `_bar` = the hand-pick bar
shown. Screens: `c1` to `c8` (bare + bar, governing) and `c1-seat` to `c8-seat` (in a seat + bar);
`c1-from`, `c2-from` (Q1 option B); `t1`, `t2`, `t3`, `t3-filter`, `t4`, `t5`, `t6` and their `-seat`
twins; `t1-now`, `t3-now` (over Now, no bar); `p1`; `n1`, `n2`, `n3` (in a seat) and `n1-bare` to
`n3-bare`; `i1`, `i2`, `i3`, and `i1-ships`, `i2-ships` (Q2 option B).

The questions side by side, my pick on the left: `q1_c1_A-then-B_P-on.png`, `q1_c2_A-then-B_P-off.png`,
`q2_i1_A-then-B_P-on.png`, `q2_i2_A-then-B_P-on.png`.
