# Picks: the dashboard without a game plan

The design for the Workers who build it. The user chose it on 2026-12-05 from the Designer's sheets
(queue tasks D1, T296 and T306; review T305 found it ready to show). It answers the design brief of
plan T277, round 4: what the dashboard shows when there is no game plan, or beside one, from ores the
user picks by hand.

How each fact is known: **[seen]** read from a capture or a measurement of the mockup, 2026-12-05;
**[verify]** the Designer's reasoning or an open point. Decisions marked *mine* are the Designer's and
open to change. **State:** drawn, rendered headless and measured in the mockup. S1 was amended on 2026-12-06
(T382): the order of giving way after the user's decision PG-13, the line over the cards in two forms, and the
label column after review T343's finding F-dt, each measured in the mockup [seen, 2026-12-06]; the controls'
place (2.15) is the user's answer of the same day. Amended again the same day (T384) after PG-14: the controls
block's text steps down to 12 px before anything gives way, drawn and measured in the mockup [seen, 2026-12-06].
Stage P4a built
S1 and S4 before the amendments (worktree P4a, review T343 PASS AFTER FIXES); neither amendment is built.
Nothing has been seen on the real panel, and no real pointer has used it.

## What it is for

The user picks up to six ores, each with a lowest quality if they want one, in a table of every ore the
game has, and a place if the log does not name one. Mining then shows the picked ores as its cards, with
the price, the crafting use and where else the ore is found; the desk panel says what is picked; the
other views gain small blocks about the picks and the place. A plan, when there is one, still shows its
own cards, and a switch goes between the two.

What it is not: no state of the game is guessed. A value the dashboard does not have shows as absent or
as "?", never as a stand-in.

## The user's choices (2026-12-05)

| Question | The user's answer | Not chosen (not drawn here) |
| --- | --- | --- |
| How four to six picked ores are carried | **Six half cards** ("Way B"): every pick as a half card, two to a row, the readings list kept in portrait (in L-on it gives way with five or six); three to a row where the view region is 1500 px or wider is *mine*, not the user's | Way A: the first three as full cards, the rest as one-line dense cards |
| The ore picker | **The table**, sortable by a column head | A grid of small cards with the same fields |
| Full cards in a wide region (landscape, terminal off) | **Two to a row** where the view region is 1500 px wide or more; portrait always one to a row | One to a row everywhere |

All three were the Designer's recommendations. The rejected options stay in the git-ignored mockup
(`dashboard/data/design/picks/`) and are not part of this design.

## Frames and regions

Every figure here is measured in the **view region**: the part of the page the view draws in, below the
strip and the ship band, above the feed and the terminal band. Portrait first (1080 x 1920 at 100 %),
landscape kept working (1920 x 1080). Measured in the built page through a test instance with a played
stream [seen]:

| Frame | Bare | Bare + hand-pick bar | In a seat | In a seat + bar |
| --- | --- | --- | --- | --- |
| P-on (portrait, terminal band on) | 1080 x 1103 | 1080 x 1017 | 1080 x 1006 | 1080 x 920 |
| P-off (portrait, band off) | 1080 x 1583 | 1080 x 1497 | 1080 x 1486 | 1080 x 1400 |
| L-on (landscape, terminal column on) | 1140 x 891 | 1140 x 805 | 1140 x 838 | 1140 x 752 |
| L-off (landscape, column off) | 1920 x 891 | 1920 x 805 | 1920 x 838 | 1920 x 752 |

These are an activity view's. **Now's feed is one line longer in landscape** (the built page gives every
other view the short feed, `feed--short`), so Now's landscape regions are 27 px lower: in a seat 811, in
a seat + bar 725, bare + bar 778. The table and the chooser opened as a layer over Now, and the desk panel
over Now, are measured in Now's regions [seen: all 512 measured frames match].

**The region a screen is met in governs it**, and its tightest region is where it is checked again:

| Screens | Governing | Tightest |
| --- | --- | --- |
| Mining with picks, Travel, Salvage, Cargo | in a seat | in a seat + bar |
| The table and the chooser (in Mining's place, or a layer over Now); Now; the desk panel over Now | in a seat | in a seat + bar |
| Selling, Refinery | bare | bare + bar |
| Refinery with no place known | bare + bar (a place not known never meets the rule that opens Refinery, so it is only reached by hand) | the same |
| Idle | bare, the strip reading "No game running" | - |

## Measured [seen]

64 mockup screens in the four frames, each in its governing and its tightest region (512 frames):

- **Smallest text 18 px** in every frame, as the browser computed it, outside the controls block; the block's at
  its smallest step is 12 px (PG-14). Re-checked after the T384 amendment over the 15 S1 screens in the four
  frames, the hand-pick bar off and on (120 frames): nothing outside the block under 18 px, nothing in it under
  12, no text past its box or the block, none over another, no view over its region [seen, 2026-12-06].
- **Nothing painted past its card or the view**, no text over text, nothing sideways.
- **Scrolling**: only the table's rows, and the chooser's body in its tightest region in landscape for
  Pyro's 38 places (L-on 586 of 662 px, L-off 586 of 641). No view or page scrolls. In 34 frames a table
  row or its second line stands half under the bottom of the rows' scroll box, as in any scrolling list.
- **Table rows wholly in sight as it opens** (in a seat | in a seat + bar):

  | Case | P-on | P-off | L-on | L-off |
  | --- | --- | --- | --- | --- |
  | In Mining's place, place from the log, nothing picked | 9 \| 8 | 14 \| 13 | 7 \| 6 | 11 \| 9 |
  | A layer over Now, two picked | 8 \| 7 | 14 \| 13 | 5 \| 4 | 9 \| 7 |
  | A layer over Now, six picked and a seventh refused | 6 \| 5 | 11 \| 10 | 4 \| 4 | 6 \| 5 |

- **Cards in sight, which kinds of new line every card keeps, and the controls block** (in a seat; "controls at
  14": the block stays, its text at that step, PG-14; "as built": at its own size; "(6)": the seventh and eighth
  controls gave way; no "controls": the block gave way; "list cut": the readings list gave way) [seen,
  2026-12-06, S1's order with PG-13 and PG-14, the controls at 2.15]:

  | Picks | P-on | P-off | L-on | L-off |
  | --- | --- | --- | --- | --- |
  | 1, full card | 1; the four; controls at 14 | 1; Sell, Crafts, Quality; controls at 14 (6) | 1; the four; controls at 14 | 1; the four; controls at 14 |
  | 2, full cards | 2; Sell; controls at 14 (6) | 2; the four; controls at 14 | 2; none | 2; the four; controls at 14 (6) |
  | 3, full cards | 3; none | 3; none; controls at 18 | 3; none, list cut | 3; none |
  | 4, half cards | 4; Sell; controls at 12 | 4; Sell, Crafts; controls at 18 | 4; none | 4; none; controls at 14 (6) |
  | 5, half cards | 5; none | 5; Sell; controls at 12 (6) | 5; none, list cut | 5; none; controls at 14 (6) |
  | 6, half cards | 6; none | 6; Sell; controls at 12 (6) | 6; none, list cut | 6; none; controls at 14 (6) |

  Found shows only with three picks (Hephaestanite is not in Lyria's mix) and gives way before Crafts and
  Sell; half cards carry Sell and Crafts only. In P-off one card is the built single card, its figures stacked
  down the card, so it keeps fewer lines than in P-on. In the tightest region (P-on with the bar) six half cards
  all stay, the list goes and the controls stay at 12 px; in L-on with the bar four stay ("Also:" names the other
  two). The block stays in the same cases as before PG-14; at its smaller steps the cards keep more lines (two
  or four picks in P-on now keep Sell) or the block keeps all eight controls where it kept six. With picks and
  no plan the controls at 2.15 and at 2.45 give the same table (no goal pane, no contract).
- **The controls block with one plan target, and three picks with the longest values, seated** (one target:
  review T343's case, drawn again as `s1-one-target`: one card in the place's mix, the goal pane and the refine
  pane, the readings list, eight controls; its heights match the built page's within 4 px as built: controls 157 /
  187 / 157 / 132 px, list 228 / 322 / 228 / 195, the row 167 / 200 / 167 / 167 in P-on / P-off / L-on / L-off;
  three picks: `s1-pick3`) [seen, 2026-12-06]. "Before PG-14": the same screen with T382's design, the controls
  at 2.15 and always at their own size.

  | One target | The controls | What else gave way | Before PG-14 |
  | --- | --- | --- | --- |
  | P-on | 8 at 14 px | the readings list's foot | 6 as built; the foot |
  | P-on + bar | 6 at 14 px | the foot, MOST, QUALITY | 8 as built; the foot, every kind |
  | P-off | 6 at 14 px | the foot, the refine pane, MOST, the goal pane | 6 as built; the foot, the refine pane, MOST, QUALITY, CRAFTS, the goal pane |
  | P-off + bar | 8 at 16 px | the foot, the refine pane, every kind, the goal pane | 6 as built; the foot, every kind, the row |
  | L-on | 8 at 14 px | the foot, the refine pane, the goal pane | 6 as built; the same |
  | L-on + bar | 6 at 12 px | the foot, the refine pane, MOST, QUALITY, the goal pane | 8 as built; the foot, the refine pane, every kind, the goal pane |
  | L-off | 8 at 12 px | the foot, every kind | 6 as built; the refine pane, the goal pane |
  | L-off + bar | 6 at 16 px | the foot, the refine pane, MOST, the goal pane | 8 as built; the foot, the refine pane, MOST, QUALITY, the goal pane |

  | Three picks | The controls | What else gave way | Before PG-14 |
  | --- | --- | --- | --- |
  | P-on | gave way | the foot, the refine pane, every kind | the same |
  | P-on + bar | 8 at 12 px | the refine pane, every kind, the readings list | 6 as built; every kind, the row, the readings list |
  | P-off | 8 at 18 px | the refine pane, every kind | 6 as built (21 px); the same |
  | P-off + bar | 8 at 16 px | the foot, the refine pane, every kind | 6 as built; the foot, every kind, the row |
  | L-on | gave way | the refine pane, every kind, the readings list | the same |
  | L-on + bar | 8 at 12 px | the refine pane, every kind, the readings list, the third card | 6 as built; every kind, the row, the readings list, the third card |
  | L-off | gave way | the refine pane, every kind | the same |
  | L-off + bar | gave way | the foot, every kind, the row | the same |

  "Every kind": all the kinds the screen has (four on the one target, five with FOUND on three picks). The
  controls stay in all eight one-target cases, as before PG-14; what their smaller text buys is the rest of the
  view: in L-off the goal pane and the refine pane stay where the four kinds go (the order puts the kinds first),
  with the bar P-on and L-on keep two kinds where they kept none and L-off three where it kept two, and in P-on,
  L-on, L-off and P-off with the bar all eight controls stay where six did. With three picks the block still gives way in four cases: even at 12 px it does not fit
  (PG-13's order then applies), and where it stays it now keeps all eight. A line gone while the controls stand
  above 12 px did not fit with them at 12: the text grew back into the room it left (the second pass). In every
  case the 12 px text paints inside its row and the block, and nothing else is under 18 px.
- **Full cards that fit with every new line shown** (six picks; head + cards, with the readings list /
  without): P-on 1 / 2, P-off 2 / 3, L-on 1 / 1, L-off 2 / 2 (two to a row). The fit drops new lines
  before cards (the table above), but past three picks no new line survives on full cards, which is why
  four picks and more turn into half cards.
- **Scan figures**: full cards P-on 92 px, L-on 92, P-off 105 to 114 (stepped down by `fitFigures()`),
  L-off two to a row 93 to 104 (never under P-on's 92), one pick in P-off 200 (the built single card);
  half cards 44 px (`--t-2xl`), P-off 50 to 52.
- **The cards of one row line up**: wherever two or three cards share a row, their first figures start
  at the same height, none off by more than 1 px: 86 rows (51 of half cards, 35 of full cards) in the four
  frames, governing and tightest; and 114 rows of half cards in three variants of the six-pick screen with
  short names (Iron, Gold, Tin), where a Take / Skip fits beside one name and wraps under the next.

## S1. Mining: the picked ores as cards

The built order, one column: the head; the hero with the line over the cards and the cards; the readings
list; the built row under it (`act__main`: the goal pane when a plan's cards show, the compact contract
card, the refine pane); the controls.

- **Head** (built `.act__head`): `MINING` · where ("Lyria · place picked by hand", "Near Lyria", "Place
  not known") · the built chip · **new** "Ores" (`.pbtn--sm`, `i-find`): the way to the table.
- **Line over the cards** (new `.ores__top`, never dropped): the built `.ores__from` ("Your picks · 4:05 PM";
  "Nothing picked: the ores of this place, the rarest first"; "Plan: Run B, leg 2 of 3") and the switch (S4).
  Two forms (PG-13). **With the switch:** a 48 px row (the built `.pick` button's `min-height: 48px`), pulled up 8 px, 16 px
  over the cards: 56 px from the hero's content top to the cards. **Without it:** only its words, one line at the
  hero's own top padding like any pane's first line, 8 px over the cards (the controls title's spacing):
  23.4 px high (27.3 in P-off, where `--t-s` is 21), 31 px to the cards (35 in P-off) [seen]. It saves
  25 px (21 in P-off). The rule keys on the switch (`.ores__top:not(:has(.swl))`): the markup is the same
  but for the button.
- **One to three picks: full cards.** The built `.ore` (name, tier line, Take / Skip, three readings) and,
  new, `.ofacts`: a hairline, then label and value rows, SELL and FOUND in the first column, CRAFTS,
  QUALITY and MOST in the second. Labels are `.cap`-style (18 px, condensed, `--c-text-3`), values 18 px
  semi-condensed in `--c-text-2`. **The label column** is `minmax(calc(4.5 * var(--t-cap)), max-content)`:
  81 px where labels are 18 px, 90 px where they are 20 px (P-off), wider than QUALITY, the longest label
  (it paints 78.6 and 87.3 px; CRAFTS 71.9 and 79.9), and as wide as any longer label would need, so no label
  paints past its box; the value starts 12 px after the column. Measured on 204 drawn labels in 15 screens,
  four frames, bar off and on: every one inside its box, at least 14.4 px from its value [seen]. Each row of a
  column keeps the same floor, so the values of a column line up.
  - **SELL** "**31,000** (Nov 26) at Area 18": the date stands right after the price, so a long place is
    what the clamp cuts, never the date. Longest: "1,800,000 (Nov 26) at MIC-L1 Shallow Frontier
    Station". `clamp1`, the whole value in `title`.
  - **FOUND** only for an ore not in this place's mix, or with no place: "ARC L1 28% · Lyria 5% · Wala
    5% · +9 more"; `clamp2`.
  - **CRAFTS** "41 blueprints: ship components 22, armor 12, ship weapons 7", `clamp2`; **QUALITY**
    "moves Integrity, Cooling"; **MOST** "Omnisky XII Cannon, 2.08 SCU"; `clamp1` each, whole in `title`.
- **Four to six picks: half cards** (`.ores__cards.ores--half`, each `.ore.ore--half`), the user's choice.
  Two to a row (*mine:* three where the view region is 1500 px wide or more, which is L-off alone); figures at `--t-2xl`, no meters; the
  tier line on its own line; the name clamps to one line; `.ofacts` in one column. One to three picks are
  full cards, four to six half cards, in every frame (the user's choice: past three picks the large-card
  look gives way).
- **Full cards two to a row** (`.ores--grid`) only where the **view region** is 1500 px wide or more: a
  container query on `view`, never the window. Of the four frames that is L-off alone. They read in
  picked order, left to right, then down.
- **The cards of one row line up.** Full cards two to a row, and half cards always: each card spans three
  rows of the cards' grid and takes them as its own (`grid-template-rows: subgrid`), so the head, the readings and the new
  lines each start at one height across the row, whatever makes one head taller (a Take / Skip on one
  card only, a name or tier line that wraps). The 16 px between rows of cards moves from the grid's gap to
  the card's `margin-top`. Half cards need it as much as full ones: a half card's Take / Skip sits beside a
  short name and wraps under a long one, so two heads of one row differ by a line. A card with no Take /
  Skip keeps no hidden room, and a head shorter than its row's keeps its lines together at the top
  (`align-content: start`).
- **Take / Skip** come from the picked quality (or, on a plan's card, the plan's target quality, as
  built). With nothing picked there is none.
- **The plan's cards carry the new parts too**; the readings list's key then reads "plan target", and
  "picked" while picks show; with nothing picked there is no target key.
- **Hand and ROC ores**: the tier line reads "Hand-mined" / "ROC-mined"; one reading, "3,000 · each
  deposit", no meter.
- **No place**: the readings list gives way to one line ("Place not known: pick a place for the list of
  readings there." and "Pick a place") and the look-alike sentence; the two go with the list.
- **The compact contract** is the built `contractCard(c, "compact")` in the row under the readings list,
  as `vMining` places it, not a full card above the cards.
- **Nothing picked, a place known**: all the place's ores as cards, the rarest tier first, A to Z within
  a tier, an ore with no tier last (at Lyria: Agricium; Beryl, Laranite, Torite; Iron, Quartz, Titanium;
  Hadanite). The fit names the ones it drops on "Also:".

**What gives way first** (`data-cut`, the highest first; at one level, later before earlier): **the controls
block's type steps first (level 8: 18, 16, 14, 12 px; PG-14, below)**, then the head's chip (6), the readings list's foot (5), the refine pane (4), the new card
lines one kind at a time, MOST (2.9), QUALITY (2.8), FOUND (2.7), CRAFTS (2.6), SELL (2.5), a control past the first six (2.45: after every card line, the user's answer of Dec 8, DECISIONS PG-13; task T466), the compact
contract (2.4), the goal pane (2.3), the empty row (2.2), then **the controls block (2.15)**, the readings list
with, when there is no place, the "Place not known" line and the look-alike sentence (2), then the cards
after the first, the last first (1), named on "Also:". **Never dropped**: the head with the way to the table
and the switch, the line over the cards, and the first card's name, tier line, Take / Skip and readings.

**Moved on 2026-12-06 (PG-13 and the user's answer the same day): the controls block, 3 to 2.15.** No other
level moved; the five kinds keep their numbers, and in app.js the change is the level `vMining` passes to
`controlsBlock`. The cards' extra lines give way before the controls (PG-13), FOUND and SELL with the other
three (*mine*: the user's words are "the cards' extra lines", and those are all five). The goal pane, the
compact contract and their row give way before the controls too (the user's choice, Dec 6): with one plan
target, seated, only 2.15 keeps the controls in all eight frame-and-bar cases (2.45 kept them in P-on alone;
Measured). The readings list still outlasts the controls.

**The second pass** (app.js `fit()`, mirrored in `fit.js`): after dropping, the fit puts back, the most
important first, any dropped unit the view turns out to have room for, the kinds being one run, and the
controls' type steps another, given back last. So kinds come back into room a later drop freed (L-off with one plan target: the goal pane goes for the controls, and all four
kinds come back into the room it left).

**A kind of line goes from every card at once and comes back to every card at once** (`data-group` on
each `.ofact`): no card keeps a line its neighbour lost. app.js's `fit()` does this since stage P4a; `fit.js` in
this folder is the mockup's stand-in that mirrors it (the second pass and the built `fitFigures()` too) and
checks every level on Mining against the order above (`MINING_LEVELS`).

### The controls block's type steps (PG-14, 2026-12-06)

The controls block (which rig buttons do what in this mode) is a reference the user glances at, not the
view's main information, so when a view runs short of room its text steps down from 18 px toward a floor of
12 px before any other line gives way, and the block gives way (Mining: at 2.15) only if it still does not fit
at 12 px. The user's words: "i like having controls reference on the panel but if it cant be its normal font
size lets just make that part smaller". The 12 px floor is theirs (DECISIONS PG-14), an exception to PG-2 for
this block alone: no other text on any screen goes under 18 px.

- **The steps: 18, 16, 14, 12 px**, in that order, never between them (*mine*: four sizes the eye can tell apart,
  each worth 13 px of height in portrait; a continuous size would put arbitrary sizes on the page, and 1 px steps
  would double the fit's measures for 6 px each). Every text in the block takes the step at once: the title, the
  "+ N more" count in it, each control's name and its job. In P-off, where the block is drawn at 21 px (the title
  20), the first step brings it to 18, the other frames' size; elsewhere the 18 step changes nothing and the fit
  goes on to 16.
- **What steps with the text** (*mine*): the title's icon, 2 px over the title (20, 18, 16, 14 px; 20 as built);
  the leader dots' lift, 2/9 of the text (4 px at 18, as built; 2.7 px at 12), so the dots stay at the
  middle of the small letters; and P-off's 6 px between rows, which takes the other frames' 2 px from the first
  step. **What stays**: the pane's padding (12 / 24 / 16 px), the 8 px under the title, the corner brackets, the
  columns (two in P-on, P-off and L-on, three in L-off) and their gaps. The block keeps the pane's shape and the
  place of every control; only its type gets smaller.
- **The block's height at each step** (eight controls | six; measured with the steps forced, s1-pick1) [seen]:

  | Frame | As built | 18 | 16 | 14 | 12 |
  | --- | --- | --- | --- | --- | --- |
  | P-on, L-on (2 columns, 4 rows \| 3) | 157 \| 132 | 157 \| 132 | 144 \| 122 | 132 \| 111 | 119 \| 101 |
  | P-off (2 columns, text 21 px as built) | 187 \| 154 | 157 \| 132 | 144 \| 122 | 132 \| 111 | 119 \| 101 |
  | L-off (3 columns, 3 rows \| 2) | 132 \| 106 | 132 \| 106 | 122 \| 99 | 111 \| 91 | 101 \| 84 |

  At 12 px the block is 38 px shorter than as built in P-on and L-on, 68 px in P-off, 31 px in L-off. No text at
  any step paints past the block or its own row's box.
- **The order: the steps come first, in every view** (level 8, above every `data-cut`; no view with a controls block has a level
  above 7, though Selling's rows, which have no controls block, reach 8 and up: `countRow(r, 3 + i)`). Then a control past the first six (7) and the rest of the view's order, unchanged, in every view but Mining; in Mining, since Dec 8 (PG-13), a control past the sixth gives way at 2.45, after every card line, and the rest of its order is S1's above. So the controls past
  the sixth stay until the text is at 12 px: the user's words put the controls' presence before their size, and
  PG-14 puts the shrink before any other line, the block's own rows included. Nothing of the levels 7 to 4 has a
  reason to go before the steps that PG-14 does not already answer: the head's chip, the readings list's foot and
  the refine pane are lines of the view's information, and the steps are the part the user chose to draw smaller.
- **The second pass gives the steps back last.** The steps of a block are one run, as the kinds of card line are:
  taken largest first, tried back in the second pass after every other dropped unit (they were taken first), the
  smallest first, and once one stays, the steps before it stay too. So whatever comes back (a control past the
  sixth, a card line, a pane) comes back before the text grows, and the text ends at the largest step that fits
  with all of it. A line the fit dropped while the controls stand above 12 px is one that did not fit even with
  the controls at 12: the text grew back into the room that line left (one plan target in P-on: the readings
  list's foot goes even at 12 px, and the controls end at 14 with all eight).
- **Every view with a controls block takes the same steps**, from `controlsBlock` (one place), with PG-14's reason,
  a reference glanced at, holding in each; none differs. Each view's order with the steps (the first to go first):

  | View | Order of giving way |
  | --- | --- |
  | Mining | **the steps (8)**, the head's chip (6), the readings list's foot (5), the refine pane (4), MOST to SELL (2.9 to 2.5), a control past six (2.45, since Dec 8), the compact contract (2.4), the goal pane (2.3), the row (2.2), the controls block (2.15), the readings list (2), the cards after the first (1) |
  | Travel | **the steps (8)**, a control past six (7), the controls block (5), the timer line (4), the legs (3), "On arrival" (2) |
  | Salvage | **the steps (8)**, a control past six (7), the readings list's foot (5), the sell pane (4), the controls block (3; later in the page than the readings, so first at 3), the salvage readings (3), the contract row (2) |
  | Combat, in a seat | **the steps (8)**, a control past six (7), the law pane and, under a contract, the tally (4), the controls block (3), the row (2); downed or on foot there is no controls block |
  | Cargo | **the steps (8)**, a control past six (7), "At a stop" and the trade pane (4), the controls block (3), the row (2) |

  Travel's block still gives way at 5, before its timer, and the other views' at 3: PG-13 moved Mining's alone,
  and this design moves no block. The mockup draws the steps on Mining only (its other views are stand-ins
  with no controls block); the other four rows are read from app.js as built in stage P4a [verify: not rendered].
- **How the fit drives it** (app.js `fit()`, mirrored in `fit.js`):
  - The build writes on the block `data-shrink="8"` (the steps' level) and `data-steps="18 16 14 12"`, both from
    `controlsBlock`, with the two numbers kept in app.js's choices (`CTL_SHRINK`, `CTL_STEPS`). The fit writes
    `data-step="16"` (and so on) on the block when it takes a step, and removes it at the start of every fit, so
    each fit measures from the block's own size. The stylesheet does the rest (`picks.css`, "the controls
    block's type steps"): each step re-scopes `--t-cap` and `--t-s` on the block, as the tall frame re-scopes them
    on `.v`; no script sets a font size.
  - Each step is a unit of the fit at the block's `data-shrink` level. Units sort by level, the highest first; at
    one level a block's own steps go in their order (18 first), anything else later before earlier. Taking a step
    writes its size; giving it back writes the step before it, or removes `data-step` after the first.
  - First pass: units are taken in that order until the view fits, so the steps first, one at a time.
  - Second pass: as built, from the unit before the last taken back to the first, each is given back and taken
    again if the view overflows; the steps are one run per block (`stepHeld`, as `kindHeld`), never given back
    out of order.
  - While the block itself is dropped, the second pass gives its steps back (nothing of it is in sight, so the
    view fits either way); the next fit starts from its own size again.
- **What the build's tests must change** (the build's, not this design's files): the floor in
  `test_page_static.py` (every type token 18 px or more wherever it is set, every font size 18 px or more) lets
  `--t-cap` and `--t-s` go under 18 only in `.ctl[data-step="N"]`, set to N px, N one of `CTL_STEPS`, never under
  12, and the icon's `calc(var(--t-cap) + 2px)` only under `.ctl[data-step]`; `test_page_browser.py`'s painted
  floor allows text under 18 px only inside a `.ctl` with a `data-step`, at that step's size and never under 12.
  Tests of their own:
  - each step forced in turn: every text in the block is that step's size, and paints inside its row (or the
    title) and inside the block;
  - `CTL_STEPS` and the `.ctl[data-step]` rules agree both ways: a rule for every step, a step for every rule;
  - in each view with a controls block, `data-shrink` is above every `data-cut` of the view;
  - with room enough at 12 px nothing with a `data-cut` is dropped;
  - after any fit the block one step larger overflows the view, unless it is at its own size (the step is the
    largest that fits);
  - a dropped block still overflows the view at 12 px with every unit above its level dropped;
  - Mining's block is at 2.15 (a level check).

States drawn in the mockup: one pick; three picks with the longest values; six picks; a hand ore among
ship ores; no place; no price table (no SELL); no crafting table (no CRAFTS, QUALITY, MOST); with a
contract; the switch both ways; the place's own ores with nothing picked.

## S2. The ore table, the picker

One component (`.otab`) in two homes: **in Mining's place** when Mining has nothing to show (no Back),
and **as a layer over the view region** (`.layer`: the view's grid cell, opaque `--c-bg`, a 2 px
`--c-accent-dim` top line, its own size container) with Back.

- **How it opens.** Both filters on **All**, all 39 rows. With a place: the place's ores first (its ship
  ores, then its ROC and hand ores, each by share, the largest first: Laranite 28%, Quartz 24%, Iron 20%,
  Beryl 12%, Titanium 10%, Agricium 4%, Torite 2%, then Hadanite 12%), then every other ore, the rarest
  tier first, an ore with no tier after those with one, the rows that cannot be picked last, ties by
  name. The head marked as sorting: "Here" with a place, "Tier" without.
- **Sorting.** A click on a column head sorts by that column alone; ties by name. Found sorts by the
  number of places, the fewest first, so the six rows with no spawn record (no places) come first when it
  ascends.
- **"Here"** is a filter the user switches on: it leaves the place's ores in the same order, and **a
  ticked row is never hidden** by a filter (Hephaestanite, ticked and not at Lyria, stays after the
  place's run). **With no place** "Here" is drawn and cannot be chosen (the built
  `.seg__b:has(input:disabled)`), and the Here column is empty.
- **Head**: `ORES` · the place with its source ("Lyria picked by hand", "from the log", "Place not
  known") · "Pick a place" · "Clear" (a picked place only); with no place, the suggestion bar ("Last seen:
  Lyria, Nov 30, 7:56 AM · Use"); then the bar: the two filters (built `.seg`), the count ("2 of 6
  picked"), the send button ("Show 2 ores", accent filled, **new**), Back. The first time, one line says
  what the table is for.
- **Column heads** (**new** `.colh`, buttons): 18 px caps; the sorted one in the text color with a 2 px
  accent underline and `i-down`, `aria-sort` on it.
- **Rows** (`.orow`): line 1 = tick, Ore, Tier (or "Hand" / "ROC"), Likeliest, Here, Best price
  "**31,000** (Nov 26) Area 18" (`clamp1`: the place truncates, the date stays). Line 2 = Crafts,
  Refinery, Found, One rock, one line high, so an item that does not fit wraps out of sight, the last
  first. Picked rows: `--c-pane`, a 3 px accent inset, and LOWEST with the six-way choice (built `.seg`:
  Any, 600, 700, 800, 900, 950). From a view region of 1040 px Crafts moves to line 1; from 1700 px every
  column stands on one line.
- **Tick** (**new** `.tick`); a row that cannot be picked has a dashed, disabled tick.
- **A seventh pick is refused in place**: the row is marked and one line under it says "Six at most:
  untick one to pick Quartz."; the count reads "6 of 6" in the warning color.
- **The service's refusal** is the built toast ("Picks not changed: the service did not accept them.").
  **Sending**: the button reads "Showing 2 ores…", busy and disabled.
- **Loading and error**: the frame (the title, and Back as a layer) and one line, "Loading the ore
  table…"; an error shows the built `.vfail` with its two lines and **Try again**, and no filters, count
  or send button.
- **No price table**: the column stays; one line under the heads says why.
- **Dates**: Best price "**31,000** (Nov 26) Area 18" and Best refinery "+8% (Oct 19) MIC-L1": the figure,
  its date, then the place, which is what a clamp cuts.

**One component fed by a column list** (more tables will reuse it; the look does not depend on it). The
table draws its heads, its first-line cells, its second-line fields with their labels, and their order of
dropping from one list, and its row and head builders name no column. Each column: `key` (what a click on
its head sorts by), `head` (its words), its head's classes, `slots` (where it stands on line 1, in list
order: always, or only from a view region of 1040 or 1700 px, each with the function that draws the
cell); a column with a second line also has its label there (also the words of its second-line head), the
value it draws there, `drop` (One rock 1, Found 2, Refinery 3, Crafts 4: the lowest goes first) and, if
needed, more classes for its second-line head. Crafts stands in two places on line 1 (after the price from
1040 px, at the end from 1700 px), so it is two entries with one key. The tick, the refusal line and the
lowest-quality choice belong to the component, not to a column. Another table is another list and another
source of rows. The mockup's list is `COLUMNS` in `screens_more.py` (git-ignored folder).

## S3. The place chooser

A layer like the table's, opened from it. Head: `PICK A PLACE` · the state ("Fuego from the log", "Lyria
picked 4:04 PM" with Clear, "Place not known") · Back. A bar: the systems as a built `.seg` with counts
(Stanton 36, Pyro 38, Nyx 5), then the suggestion (no place) or "A click picks the place at once." Body:
groups by body in CSS columns of 196 px or more (five in L-on); a place is a button of two lines
("**ARC-L1** · field", "Iron, Quartz, Laranite +2"). Loading and error: the frame and one line; the
error with Try again; no system counts. A whole system fits without scrolling in the seat region of every
frame; in its tightest region Pyro scrolls up and down in landscape, never sideways.

## S4. The switch

A button on the line over the cards (the built `.pick` look, `i-live`): "Back to the plan: Agricium,
Beryl" while picks show, "Show my picks: Laranite, Titanium" while the plan's cards show (with the goal
pane and the key "plan target"). With only one of the two there is no button. It truncates past 62 % of
the line.

## S5. The desk panel's "Picked"

A last `.panel__part`: `PICKED`, then **a list of pick groups** (`dl.ppick__list`, two columns: a `.cap`
label in `--c-text-3`, and its value), so a later kind of pick is one more row of the same shape: ORES
"Laranite 600+, Titanium" (21 px, `clamp2`), PLACE "**Lyria** · picked 4:04 PM" (`clamp1`); then the
actions on all of them, "Ore table" and "Clear". States: two ores; nothing picked (the Now view under it
has no Picked block, to agree); six ores with the longest place; a change in flight ("Clearing…").

## S6. The other views

New blocks use `.hblk` (a framed pane, a `.cap` head, an `.asof` at the right, 18 px lines with an icon,
`clamp1`), `.prow` (Refinery rows) and `.sr--p` (Selling rows). **Every crowd figure carries its date,
the figure "here" included**: `.fdate` (`--c-text-3`) beside its figure, before any place that may be
cut. The rest of each view in the mockup is a stand-in drawn with built classes.

- **Now**: the place first, the contract and the refinery timer as built, then Here (at most 4 lines) and
  Picked. The place: the log's place under "You are at"; with none from the log, a place picked by hand
  under "Place", with its system and "picked by hand" under it (T435 ruling P1, Dec 7, as built). **Nothing picked: no Picked block.** A place from the log with nothing to say and nothing
  picked: the place alone. In landscape Here gives way first, then Picked: with a contract and a timer,
  L-on keeps Picked and L-off keeps neither, a few pixels short [seen]. Here's refinery line dates each
  figure when their dates differ, "Refinery: Laranite +3% (Oct 24), Titanium -2% (Nov 2)", and puts one
  date at the end only when every figure shares it ("Laranite +3%, Titanium -2% (Oct 24)"). When the line
  cannot hold every figure with its date, it ends after the last figure that fits whole with its date and
  holds the whole line in `title`, so a cut never takes a date. Drawn with the two dates above and measured
  uncut in every frame that shows it [seen]; the longest pair of names with two dates not drawn [verify].
- **Travel**: "On arrival", up to 5 lines; with nothing to say the block is absent.
- **Refinery** (bare): by the rule, two picks: "Laranite **+3%** (Oct 24) · better: ARC-L2 +7% (Nov
  17)"; Titanium with no report here has no bonus, only the dated best elsewhere; one "Work order
  complete" line. No picks: the eight best bonuses here, each dated, with no "better" line. No place: the
  station reads "?", the rows carry only "best: …", and nothing says "no report here". Rows after the
  third give way as counted rows ("+N more"), a row whole or not at all (T435 ruling 1, Dec 7, as built).
- **Selling** (bare): rows What · Here "30,200 (Nov 26)" · "best **31,000** (Nov 26) at Area 18". By the
  rule after a first sale: the picks' rows above the logged sale. No picks: the sale, and "This terminal
  pays most for", 8 rows in price order with the longest place. No price table: one line. "flat price at
  any quality" is the table's `.asof`.
- **Salvage**: one block of "Sells best" lines, absent with no price table. **Cargo**: three lines with
  their gains; without a quantity, no gain; with no price table, no "Sells best" lines. **Idle**: the "Picked" line, the strip "No game running" and "Last played Mon, Nov
  30"; with nothing picked the line is absent.

## The shell agrees with each screen

The strip's place and the feed follow where the screen's place came from: a place **picked by hand**
means the log names none, so the strip reads the system ("Stanton") [verify: what the built strip shows
in space with no named place] and the feed has no arrival line; a place **from the log** ("Near Lyria")
has "Arrived at Lyria" in the feed and "Lyria" in the strip. No feed line is about picks. Travel's strip
reads "To Lyria", as the built strip does in quantum travel; Idle's reads "No game running".

## Rules a build could get wrong

- A price, a refinery bonus or a "here" figure always keeps its date; the place after it is what
  truncates (`clamp1`, the whole in `title`).
- Nothing is under 18 px, ever, but the controls block at a type step (PG-14): 18, 16, 14 or 12 px, every text
  of the block at once, never under 12, never between the steps, and only through `data-step` and the
  stylesheet; scan figures step down together (`fitFigures()`) and never below 18.
- The controls' type steps come before every `data-cut` of the view (level 8), the controls past the sixth
  included, in every view with a controls block; in the second pass they are one run, given back last.
- A kind of card line leaves every card at once and returns to every card at once.
- Mining's controls block gives way at 2.15, after the empty row (2.2) and before the readings list (2) (PG-13
  and the user's answer, Dec 6); the five kinds keep 2.9 to 2.5, the contract 2.4, the goal pane 2.3.
- The line over the cards takes the short form whenever it holds no switch; the rule keys on `:has(.swl)`, so
  the builder adds no class. With the switch it keeps its 48 px row (the button's height).
- No label paints past its box: the label column is a floor of 4.5 label sizes that grows with a longer label,
  never a fixed width in px.
- The first card's name, tier line, Take / Skip and readings, the head with "Ores" and the switch, and
  the line over the cards are never dropped.
- Two to a row comes from a container query on the view region (1500 px), not the window or the frame.
- The cards of a row line up (the subgrid rule, for full cards two to a row and for half cards).
- A line with several figures dates each one when their dates differ, and a cut never takes a date (Now's
  refinery line, S6).
- A ticked row is never hidden by a filter; the count can never read "6 of 6" with a pick out of sight.
- With no place: Here cannot be chosen, the Here column is empty, the readings list gives way to one line.
- Loading and error states hold no filters, counts or send button.
- Only the table's rows scroll (and the chooser's body in its tightest landscape region); the view never
  scrolls.

## New to the system, and reused

New: the tick; the sortable column head; the filled send button; the layer over the view region;
`.ofacts` rows on a card; the half card; `.hblk`; the place button in the chooser; the suggestion bar;
`.fdate` (a date beside its figure, `--c-text-3`); the controls block's type steps (`data-shrink`, `data-steps`,
`data-step`: 16, 14 and 12 px exist on the page only there, the user's exception to PG-2, PG-14). No new color or
line width. Reused: `.ore`,
`.reads`, `.q`, `.seg`, `.pick`, `.pbtn`, `.chip`, `.scan`, `.ref` / `.rrow`, `.ctl`,
`.contract--compact`, `.goal`, `.vfail`, `.toast`, `.panel`, `.pickbar`.

## This folder

- `PICKS.md`, this file.
- `picks.css`: what is new to the stylesheet, against the built tokens (the mockup's own, without the
  two rejected options).
- `fit.js`: the mockup's stand-in for app.js `fit()`: the order of giving way with the all-cards rule
  (`data-group`), the controls' type steps (`data-shrink`, `data-steps`, one run, given back last), the second pass
  (kinds one run), the "Also:" line, and `fitFigures()` mirrored; on Mining it checks every `data-cut` and
  `data-shrink` against `MINING_LEVELS`, S1's order, and `data-steps` against `CTL_STEPS`, and leaves any mismatch
  on `<html data-fit-levels>`; the step it ends at is on `<html data-fit-step>`. Not the page's code.
- `captures/`, from the mockup, in a seat. The five of the user's choice (portrait, the terminal band on, unless named):
  - `mining-six-picks_P-on.png`: six picks as half cards, with the readings list (made Dec 5, before the Dec 6
    amendments: the controls block and the line over the cards as they were then).
  - `ore-table_P-on.png`: the table as a layer over Now, two picked, opened on All.
  - `place-chooser_P-on.png`: the chooser, Pyro (the most places), a place from the log.
  - `desk-panel-picked_P-on.png`: the desk panel over Now, two ores and a place picked.
  - `mining-two-to-a-row_L-off.png`: three picks, landscape with the terminal off, two to a row (made Dec 5,
    before the Dec 6 amendments).

  The amendments' (2026-12-06, T382 and T384), with the fit and the CSS above:
  - `mining-one-target_<frame>_bar.png` and `mining-one-target_<frame>.png`: one plan target, in the four frames,
    the hand-pick bar on and off; the controls stay in all eight, at the step the table under Measured gives.
  - `mining-controls-steps_P-on_P-off.png`: the controls block at each step (P-on as built, 16, 14, 12; P-off as
    built at 21 px, then 18), steps forced.
  - `mining-controls-12px_P-on_2x.png`: the block at 12 px, at 2x.
  - `mining-line-over-the-cards_with-and-without-switch_P-on.png`: the line's two forms, one above the other: with
    the switch a 48 px row, 56 px from the hero's top to the cards; without it the short line, 25 px less.
  - `mining-label-column_P-off_P-on_2x.png`: CRAFTS, QUALITY and MOST at 2x in P-off (labels 20 px) and P-on.
  - `mining-three-picks-longest_P-on.png`, `mining-three-picks-longest_L-off.png`: three picks with the longest
    values (Hephaestanite), bar off; `mining-three-picks-longest_P-on_bar.png`: the same with the bar, where the
    readings list goes and the controls stay at 12 px.

The whole mockup (65 screens, the rejected options, the probes behind the counts) is git-ignored in
`dashboard/data/design/picks/` of the main checkout: `python build.py` there writes `screens/`, one screen
per address. Its data is invented; the place names are the game's own catalog.

## Not proven

No real pointer has used the table, the chooser or the panel; nothing has been seen on the real panel;
S6's surrounding views are stand-ins; `fit.js` stands in for app.js's fit; the ore and place figures are
invented; `title` tooltips not tried; the strip's place with no named place is a guess [verify]; the built
`fitFigures()` was mirrored, not run against these cards; `subgrid` was rendered in headless Edge only. The
2026-12-06 amendment is drawn and measured in the mockup only: the one-target case's heights match the built
page's (review T343's probe) within 4 px, but its card, plan and goal values are invented; `fit.js` mirrors
app.js's second pass from reading it, not from running both on one page. The type steps (T384) are drawn on
Mining only; Travel, Salvage, Combat and Cargo take them by the same `controlsBlock` and fit, but no screen of
theirs with a controls block was rendered; 12 px text has not been seen on the real 15.6 inch panel from the seat.

## Decisions

| Question | Recommendation (first) and cost | Answer |
| --- | --- | --- |
| How are four to six picks carried? | **Six half cards**; three full cards and three dense ones would lose the readings list or cards first | **Half cards**: the user, 2026-12-05 |
| Table or card grid? | **The table** (sorts, reads down); the grid showed fewer rows in sight (6 against 8, P-on) | **The table**: the user, 2026-12-05 |
| Full cards two to a row where the region is 1500 px or wider? | **Two to a row**: keeps the readings list with three picks | **Two to a row**: the user, 2026-12-05 |
| The regions, the order of giving way, how the table opens | drawn as the Architect ruled (plan T277) | the Architect's, open to change |
| Every crowd figure dated; no Picked block with nothing picked; loading and error states; A to Z within a tier | drawn as the lead ruled | the lead's, confirmed by the brief's round 4 (T298) |
| *Mine:* a kind of line goes from all cards at once | needs a rule app.js's fit lacks | open to change |
| *Mine:* the date beside its figure, before the place | the place truncates instead | open to change |
| *Mine:* the cards of a row line up (subgrid, full and half cards) | a CSS rule on the cards' grid; a card spans three grid rows | open to change |
| *Mine:* three half cards to a row where the view region is 1500 px or wider (L-off) | two to a row there would make each card over 900 px wide for three figures | open to change |
| *Mine:* Now's refinery line dates each figure when the dates differ | longer than one date at the end; one date only when all share it | open to change |
| *Mine:* Refinery with no place drawn with the hand-pick bar | it can only be reached by hand | open to change |
| PG-13: the cards' extra lines give way before the controls block; the line over the cards shorter with no switch | drawn as decided: the kinds before the controls, the short line | **The user, 2026-12-06** (captures before choosing turned down) |
| *Mine:* FOUND and SELL go before the controls too | the user's words name the cards' extra lines; in P-on the controls fit only with every kind gone | open to change |
| Do the goal pane, the compact contract and their row also give way before the controls (controls at 2.15)? | **Yes**: the controls stay in all eight one-target cases, seated; costs the goal pane (and a contract) in six of them (P-off, L-on, L-off, each with and without the bar). No (2.45): the controls stay only in P-on | **Yes, the user, 2026-12-06** ("controls outlast them") |
| *Mine:* the label column, 4.5 label sizes that grows with a longer label | fixes F-dt in every frame with no new token; the fixed 76 px let QUALITY paint past its box | open to change |
| *Mine:* the short line: no 48 px button row, at the hero's padding, 8 px over the cards | saves 25 px (21 in P-off) | open to change |
| PG-14: the controls block's text steps down to 12 px before anything gives way; the block gives way only if it does not fit at 12 | drawn as decided (a 14 px floor was the recommendation) | **The user, 2026-12-06** ("if it cant be its normal font size lets just make that part smaller"); 14 and 16 turned down |
| *Mine:* steps of 2 px (18, 16, 14, 12), not a continuous size or 1 px steps | 13 px of height a step in portrait; continuous sizes are arbitrary sizes on the page; 1 px steps double the measures for 6 px each | open to change |
| *Mine:* the steps before the controls past the sixth | PG-14 puts the shrink before any other line, and the user's words put the controls' presence before their size; costs: eight controls at 12 px rather than six at a larger size | open to change |
| *Mine:* the type, the icon, the dots' lift and P-off's row gap step; the padding, the columns and their gaps stay | the block keeps its shape and every control its place. Not chosen: a third column at a step, which would keep the text larger (three columns at 14 px would be about 111 px in P-on, two at 12 are 119 [verify: calculated, not rendered]) but move every control | open to change |
| *Mine:* the steps given back last in the second pass, as one run | whatever else fits comes back before the text grows | open to change |
| *Mine:* the same steps in all five views with a controls block, each view's order otherwise unchanged | PG-14's reason holds in each; PG-14 as written names Mining | open to change |

## The markup picks.css expects

One example of each new element, taken from the mockup's screens (icons shortened to `<svg:i-name/>`; the
built parts around them are as in `dashboard/web/`).

### the line over the cards, with the switch  (`s1-switch-picks`)

```html
<div class="ores__top">
  <p class="ores__from clamp1">Your picks · 4:05 PM</p>
  <button class="pick swl" type="button">
    <svg:i-live/>
    <span class="pick__t">Back to the plan: Agricium, Beryl</span></button></div>
```

### the line over the cards, without the switch: the short form  (`s1-one-target`)

```html
<div class="ores__top">
  <p class="ores__from clamp1">Plan: Run C, leg 1 of 2</p></div>
```

### the controls block's level and type steps (the built block; `data-cut` changes, and three attributes are new)  (`s1-one-target`)

`data-shrink` and `data-steps` come from `controlsBlock` in every view; `data-step` is written by the fit only
(absent at the block's own size). The count in the head is the built `moreLine`.

```html
<div data-cut="2.15" data-shrink="8" data-steps="18 16 14 12" data-step="14" class="blk ctl frame" data-key="ctl">
  <h2 class="ctl__title cap"><svg:i-stick/>Mining mode · Knob detent 4<span class="more ctl__more" data-more="below">+ 2 more</span></h2>
  <dl class="ctl__list"><div class="ctl__item"><dt>Trigger</dt><dd>Fire laser</dd></div> ... </dl></div>
```

### a full card's new lines (after the built .reads)  (`s1-pick3`)

```html
<dl class="ofacts">
  <div class="ofacts__col">
    <div class="ofact" data-cut="2.5" data-group="sell">
      <dt>Sell</dt>
      <dd>
        <span class="clamp1" title="31,000 (Nov 26) at Area 18">
          <b>31,000</b>
          <span class="fdate">(Nov 26)</span> at Area 18</span></dd></div></div>
  <div class="ofacts__col">
    <div class="ofact" data-cut="2.6" data-group="crafts">
      <dt>Crafts</dt>
      <dd>
        <span class="clamp2" title="41 blueprints: ship components 22, armor 12, ship weapons 7">
          41 blueprints: ship components 22, armor 12, ship weapons 7</span></dd></div>
    <div class="ofact" data-cut="2.8" data-group="quality">
      <dt>Quality</dt>
      <dd>
        <span class="clamp1" title="moves Integrity, Cooling">moves Integrity, Cooling</span></dd></div>
    <div class="ofact" data-cut="2.9" data-group="most">
      <dt>Most</dt>
      <dd>
        <span class="clamp1" title="Omnisky XII Cannon, 2.08 SCU">Omnisky XII Cannon, 2.08 SCU</span></dd></div></div></dl>
```

### a half card's head with no Take/Skip (in .ores__cards.ores--half; the card is .ore.ore--half)  (`s1-six-b`)

```html
<div class="ore__head">
  <h2 class="ore__name clamp1" title="Titanium">Titanium</h2>
  <span class="ore__tier clamp1" title="Common · 10% of rocks here">Common · 10% of rocks here</span></div>
```

### the table's top (title, filters, count, send, Back)  (`s2-two`)

```html
<div class="otab__top">
  <div class="otab__title">
    <h1 class="act__kind">
      <svg:i-find/>Ores</h1>
    <p class="otab__place">
      <b class="clamp1" title="Lyria">Lyria</b>
      <span class="otab__src">picked by hand</span></p>
    <button class="pbtn pbtn--sm pbtn--quiet" type="button">
      <svg:i-pin/>Pick a place</button>
    <button class="pbtn pbtn--sm pbtn--quiet" type="button">
      <svg:i-x/>Clear</button></div>
  <div class="otab__bar">
    <div class="seg" role="radiogroup">
      <label class="seg__b">
        <input type="radio" name="f-here">Here</label>
      <label class="seg__b">
        <input type="radio" name="f-here" checked>All</label></div>
    <div class="seg" role="radiogroup">
      <label class="seg__b">
        <input type="radio" name="f-mode">Ship</label>
      <label class="seg__b">
        <input type="radio" name="f-mode">ROC</label>
      <label class="seg__b">
        <input type="radio" name="f-mode">Hand</label>
      <label class="seg__b">
        <input type="radio" name="f-mode" checked>All</label></div>
    <p class="otab__count">
      <b class="num">2</b> of 6 picked</p>
    <button class="pbtn otab__send" type="button">
      <svg:i-check/>Show 2 ores</button>
    <button class="pbtn pbtn--quiet" type="button">
      <svg:i-x/>Back</button></div></div>
```

### the column heads (line 1, then the second-line heads)  (`s2-two`)

```html
<div class="otab__cols">
  <span></span>
  <button class="colh " type="button">Ore</button>
  <button class="colh colhw" type="button">Mode</button>
  <button class="colh " type="button">Tier</button>
  <button class="colh colhw colh--num" type="button">One rock</button>
  <button class="colh colh--num" type="button">Likeliest</button>
  <button class="colh colh--num" type="button" aria-sort="descending">Here
    <svg:i-down/></button>
  <button class="colh " type="button">Best price</button>
  <button class="colh colh1" type="button">Crafts</button>
  <button class="colh colhw" type="button">Found</button>
  <button class="colh colhw" type="button">Best refinery</button>
  <button class="colh colhw" type="button">Crafts</button>
  <div class="otab__cols2">
    <button class="colh colh--quiet colh2-crafts" type="button">Crafts</button>
    <button class="colh colh--quiet" type="button">Refinery</button>
    <button class="colh colh--quiet" type="button">Found</button>
    <button class="colh colh--quiet" type="button">One rock</button></div></div>
```

### a picked row  (`s2-two`)

```html
<div class="orow orow--picked">
  <label class="tick">
    <input type="checkbox" checked>
    <svg:i-check/></label>
  <span class="orow__ore clamp1">Laranite</span>
  <span class="orow__wide clamp1">Ship</span>
  <span class="orow__tier clamp1">Uncommon</span>
  <span class="orow__wide num">3,825</span>
  <span class="orow__clu num">11,475
    <i>×3</i></span>
  <span class="orow__here num">28%</span>
  <span class="orow__price clamp1" title="31,000 (Nov 26) Area 18">
    <b>31,000</b>
    <span class="fdate">(Nov 26)</span> Area 18</span>
  <span class="orow__crafts1 clamp1" title="41 · ship components">41 · ship components</span>
  <span class="orow__wide clamp1" title="5 spots · Pyro, Stanton">5 spots · Pyro, Stanton</span>
  <span class="orow__wide clamp1" title="+8% (Oct 19) MIC-L1">+8% (Oct 19) MIC-L1</span>
  <span class="orow__wide clamp1" title="41 · ship components">41 · ship components</span>
  <p class="orow__line2">
    <span class="orow__f orow__f--crafts">
      <b>Crafts</b>
      <span title="41 · ship components">41 · ship components</span></span>
    <span class="orow__f orow__f--ref">
      <b>Refinery</b>
      <span title="+8% (Oct 19) MIC-L1">+8% (Oct 19) MIC-L1</span></span>
    <span class="orow__f orow__f--found">
      <b>Found</b>
      <span title="5 spots · Pyro, Stanton">5 spots · Pyro, Stanton</span></span>
    <span class="orow__f orow__f--one">
      <b>One rock</b>
      <span title="3,825">3,825</span></span></p>
  <div class="orow__q">
    <span class="cap">Lowest</span>
    <div class="seg" role="radiogroup">
      <label class="seg__b">
        <input type="radio" name="q-Laranite">Any</label>
      <label class="seg__b">
        <input type="radio" name="q-Laranite" checked>600</label>
      <label class="seg__b">
        <input type="radio" name="q-Laranite">700</label>
      <label class="seg__b">
        <input type="radio" name="q-Laranite">800</label>
      <label class="seg__b">
        <input type="radio" name="q-Laranite">900</label>
      <label class="seg__b">
        <input type="radio" name="q-Laranite">950</label></div></div></div>
```

### a row that cannot be picked  (`s2-nospawn`)

```html
<div class="orow orow--nopick">
  <label class="tick">
    <input type="checkbox" disabled>
    <svg:i-check/></label>
  <span class="orow__ore clamp1">Carinite</span>
  <span class="orow__wide clamp1"></span>
  <span class="orow__tier orow__tier--mode orow__tierw clamp1"></span>
  <span class="orow__wide num"></span>
  <span class="orow__clu"></span>
  <span class="orow__here num"></span>
  <span class="orow__price"></span>
  <span class="orow__crafts1 clamp1" title="21 · ship weapons">21 · ship weapons</span>
  <span class="orow__wide clamp1" title="no spawn record">no spawn record</span>
  <span class="orow__wide clamp1" title=""></span>
  <span class="orow__wide clamp1" title="21 · ship weapons">21 · ship weapons</span>
  <p class="orow__line2">
    <span class="orow__f orow__f--crafts">
      <b>Crafts</b>
      <span title="21 · ship weapons">21 · ship weapons</span></span>
    <span class="orow__f orow__f--found">
      <b>Found</b>
      <span title="no spawn record">no spawn record</span></span></p></div>
```

### the refused seventh  (`s2-six-refused`)

```html
<div class="orow orow--refused">
  <label class="tick tick--refused">
    <input type="checkbox">
    <svg:i-check/></label>
  <span class="orow__ore clamp1">Quartz</span>
  <span class="orow__wide clamp1">Ship</span>
  <span class="orow__tier clamp1">Common</span>
  <span class="orow__wide num">2,205</span>
  <span class="orow__clu num">6,615
    <i>×3</i></span>
  <span class="orow__here num">24%</span>
  <span class="orow__price clamp1" title="1,550 (Nov 26) Area 18">
    <b>1,550</b>
    <span class="fdate">(Nov 26)</span> Area 18</span>
  <span class="orow__crafts1 clamp1" title=""></span>
  <span class="orow__wide clamp1" title="31 spots · Nyx, Pyro, Stanton">31 spots · Nyx, Pyro, Stanton</span>
  <span class="orow__wide clamp1" title="+2% (Nov 17) ARC-L1">+2% (Nov 17) ARC-L1</span>
  <span class="orow__wide clamp1" title=""></span>
  <p class="orow__line2">
    <span class="orow__f orow__f--ref">
      <b>Refinery</b>
      <span title="+2% (Nov 17) ARC-L1">+2% (Nov 17) ARC-L1</span></span>
    <span class="orow__f orow__f--found">
      <b>Found</b>
      <span title="31 spots · Nyx, Pyro, Stanton">31 spots · Nyx, Pyro, Stanton</span></span>
    <span class="orow__f orow__f--one">
      <b>One rock</b>
      <span title="2,205">2,205</span></span></p>
  <p class="orow__refuse">
    <svg:i-warn/>Six at most: untick one to pick Quartz.</p></div>
```

### a place in the chooser  (`s3-log`)

```html
<button class="spot" type="button" aria-pressed="false" title="Pyro I">
  <span class="spot__n">
    <b>Pyro I</b> · planet</span>
  <span class="spot__o">Quartz, Titanium, Beryl +3</span></button>
```

### the desk panel's Picked part  (`s5-two`)

```html
<div class="ppick">
  <dl class="ppick__list">
    <div class="ppick__grp" data-group="ores">
      <dt class="cap">Ores</dt>
      <dd class="clamp2">
        <span class="ppick__ores">Laranite 600+, Titanium</span></dd></div>
    <div class="ppick__grp" data-group="place">
      <dt class="cap">Place</dt>
      <dd class="clamp1">
        <b>Lyria</b> · picked 4:04 PM</dd></div></dl>
  <div class="ppick__do">
    <button class="pbtn" type="button">
      <svg:i-find/>Ore table</button>
    <button class="pbtn pbtn--quiet" type="button">
      <svg:i-x/>Clear</button></div></div>
```

### a Now block  (`s6-now-all`)

```html
<section class="hblk frame" data-cut="3.5">
  <h2 class="hblk__h">
    <span class="cap">Picked</span>
    <span class="asof">4:05 PM</span></h2>
  <ul class="hlist">
    <li>
      <svg:i-pick/>
      <span class="clamp2">Laranite 600+, Titanium</span></li>
    <li>
      <svg:i-pin/>
      <span class="clamp1">Place: Lyria (picked 4:04 PM)</span></li></ul></section>
```

### a Refinery row  (`s6-refinery-arrival`)

```html
<div class="prow">
  <span class="prow__k clamp1">Laranite</span>
  <span class="prow__fig">
    <b class="num pos">+3%</b>
    <span class="fdate">(Oct 24)</span></span>
  <p class="prow__better">better:
    <b>ARC-L2 +7%</b> (Nov 17)</p></div>
```

### a Selling row  (`s6-selling-first`)

```html
<div class="sr sr--p" data-row="">
  <span class="sr__what">
    <b class="clamp1">Laranite</b></span>
  <span class="sr__here">
    <span class="sr__price num">30,200</span>
    <span class="fdate">(Nov 26)</span></span>
  <span class="sr__best clamp1" title="best 31,000 (Nov 26) at Area 18">best
    <b>31,000</b>
    <span class="fdate">(Nov 26)</span> at Area 18</span></div>
```
