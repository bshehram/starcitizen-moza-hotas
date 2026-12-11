# The contract tracker (Contracts view): the design to build

The tracked design of UPDATES §6's contract tracker, for the builders of stages TR2 and after (filed Dec 6 2026, task
T421). Chosen by the user on Dec 6 (DECISIONS VW-19: the leading contract as one full card, the rest as rows; VW-20:
a row that does not lead shows the short brief). Drawn by T410 (Designer) from
`.claude/scbot/notes/UPD2/briefs/TR-D.design.brief.md`, reviewed by T413, fixed by T421 to rulings U73 to U76 and the
review's findings, confirmed by T413. Drawn in the built look (`dashboard/web/style.css` at `832c547`, with stage W1's
leads; stage W2 was not on main) and `design/type/TYPE.md`'s rule. Drawn and measured in a mockup, which stays
git-ignored in `dashboard/data/design/updates/tracker/` (its `build.py`, 38 screens and 248 captures); nothing is
built, nothing seen on the panel. Every text in it is invented.

## What it is for

One screen with every contract held. From the seat, in this order: how many are held (the head), which one the
dashboard follows (the leading card, first and largest), the next thing each wants (the leading card's objective,
the view's largest text, then each row's objective line). It comes up by itself (two kinds held, none pinned, none
seen worked: A2, U71) and is reached three ways by hand: the desk panel's "Show a view" list ("Contracts" after
"Mission", with the flag icon: U75), a block's "Contract 2 of 3" line, and the pin's row in the desk panel's "Picked".

## The user's choices (Dec 6, 2026)

- **VW-19:** the leading contract is one full card, first and largest; every other held contract is a row of one
  pane (option A of the question Q1).
- **VW-20:** a held row that does not lead carries the short brief: the law, the shape and the solo load (or "Not
  soloable" in its place), on one line (option A of Q2).

## Layout

One column in P-on, P-off and L-on; two in a view region 1500 px wide or more (L-off), by a container query on the
view region: the leading card left, the rest right. Top to bottom (one column):

1. **Head** (`.trk__head`): `act__kind` "CONTRACTS" with the flag icon (accent, `--t-l`), the count (a lead, role
   name, `--t-xl`: 32 in P-on, 38 in P-off), the kinds (`--t-m`, `--c-text-2`), and once per view at the right
   "est.: SCMDB, Dec 5" (`.asof`, only when a row shows an estimate). Wraps to two lines at the longest.
2. **The note** (A6 only): "The contract table is missing: no briefs." (`--t-s`, warn icon, text in `--c-text-2`).
3. **The leading contract**, the model's first row, number 01 in every screen (a `.contract` with the accent edge
   `inset 3px`): marks row (number in accent, LEADING, PINNED tags; "Accepted 4:30 PM" `.asof`; the pin control
   `.pbtn--sm`), the contract head as built (From giver, KIND · SETTING, and the pay at `--t-l` in the reward's
   place), the title (`--t-l`, `clamp2`), the objective (`.obj--now` at `--t-2xl`: 44 / 52, a sentence lead built on
   2 lines) or, with no open objective, the model's line (`--t-m`, `--c-text-3`, never a lead: U76), the count line
   ("Objective 2 of 3", "1 of 3 done", "Delivery window: ?"), the place (pin icon, `--t-m`), the payout's other parts
   as a label list (REPUTATION, BLUEPRINTS, PARTIAL PAY; `.cap` + `--t-s`), the brief on one line (`clamp2`), and on
   foot the site line (SITE · where · own people · candidates).
4. **The other held contracts**: rows of one framed pane (`.trk-trows`), each: number, title (`--t-s`, `--c-text-2`,
   `clamp1`), objective or the model's line (`--t-m`, `clamp1`), the meta line (KIND · setting · From giver ·
   Accepted · window), the short brief, and at the right the pay (`--t-m`) over "1 of 3 done", then a Pin control,
   except a contract that cannot be pinned (`pinnable` false: no mission id), which has none (review T453).
   "+4 more held" under.
5. **Carried over** (framed): cap, the line "Held when the last session ended ... Not seen in this one.", rows
   (title, giver · kind · progress, Dismiss); the pin's row first, its tag "PINNED · WAITING" (U74). "+1 more".
6. **Ended this session** (no frame): one line a row: title, giver, the end word (Complete `--c-ok`, Failed `--c-bad`,
   Abandoned / Withdrawn `--c-text-3`), time, the log's pay only. "+2 more".
7. **History** (no frame): the text, the four givers with their counts, the log's pay.

A8 (no game running) has the head "No game running" and the group "As the last session ended, Dec 1, 8:14 PM" in the
carried shape, without Dismiss; its pin's row is first and reads "PINNED" only (U74: with no game running a pin
stands, it does not wait). A1 has the head "No contract held", a framed pane with one line and the button "What I'm
after" (the way to the contract table; absent in TR2's build, screen `a1-empty-tr2`), and the history.

## What wins, and what gives way

- **Main words (TYPE.md's rule, PG-15): the head's count and the leading contract's objective.** The objective
  steps 44 → 32 (P-off 52 → 38), then takes a third line, then is cut (only at the 300-character objective: A4).
  Everything else clamps, with the whole text as `title`: the leading title (2 lines), each row's title and
  objective (1 line), the brief (2 lines on the card, 1 on a row). The decision is mine: a 300-character title
  cannot be whole on any frame, and as a lead it took 3 lines and cost the fit a held row in P-on.
- **Always drawn:** the head with its count; the leading contract (the model's first row) with its marks, its
  title and its objective (or the model's line for no open objective). A carried group holding a waiting pin, and
  that row, are never dropped.
- **A held row is drawn whole or counted (U73).** A drawn row has its number, its title and its objective line; no
  row loses one of them to make room. `MAX_HELD` stays 8: the model's limit is not the page's fit.
- **The order of giving way** (data-cut, highest first; at one level the later before the earlier; a kind of line
  leaves every row at once; the second pass puts back, most important first, what still fits): history 9; ended
  rows 8.5 (the last first, counted in the group's "+N more"), then the ended group 8; carried rows 7.6 (counted in
  "+N more"), then the carried group 7.5 when none of it is pinned; the rows' brief 7; the rows' meta line 6; the
  card's payout parts 5; the card's site 4.8; the card's brief 4.6; the card's place 4.4; **last of all, 1: held
  rows, from the end of the model's order, never the first row, each counted in "+N more held".** After that the
  second pass may put back a short line such as the card's place beside a counted row. The "+N more held" figure is
  the model's `more_held` plus the rows the fit put away, so the head's count is always the held rows drawn and N
  together.
- **A carried, `last` or ended group is drawn with its first row or not at all (ruling U79):** the first row has
  no cut level of its own; the rows after it are counted at 7.6 and 8.5 as above. The captures
  `a4-fullest_P-off_bar` and `a11-change_L-on` of the mockup were drawn before this ruling.
- On a block on another view (B): the brief line gives way before the objective rows (2.5 on Mission's full block)
  and before the compact block itself (3.2 on Now's).

## How many rows fit [seen in the mockup, measured by script]

**Held rows drawn, of the model's 8, in each of the eight regions** (the leading contract counted; `check.py` over
T421's `m_all.json` in `.claude/scbot/notes/TR-D-fix1/`, the same figures in a second run). "Longest" is `a4-fullest` (12 held: 8 rows and the model's "+4 more held"); "usual" is
`a12-eight-usual`. In every region the head's count is the rows drawn and the "+N more held" figure
together, the first row is drawn, each drawn row has its title and objective line, the rows not drawn are the last
of the order, and the first row counted away does not fit even with every other unit hidden.

| Region | Longest | Usual | Leading objective, Longest / usual |
| --- | --- | --- | --- |
| P-off, in a seat | 8 | 8 | 38 / 52 px |
| L-off, in a seat | 8 | 8 | 32 / 44 px |
| P-on, in a seat | 7 | 8 | 32 / 44 px |
| L-on, in a seat | 5 | 6 | 32 / 44 px |
| P-off + bar | 8 | 8 | 38 / 52 px |
| L-off + bar | 8 | 8 | 32 / 44 px |
| P-on + bar | 6 | 8 | 32 / 44 px |
| L-on + bar | 3 | 5 | 32 / 44 px |

At usual lengths the
view draws all 8 in six of the eight regions; what gives way first there is the history, the ended group, the rows'
brief and meta lines and the card's payout line (P-on), then the card's brief and place (P-on + bar, L-on).

**Under 3 held at usual lengths** (`a3-three`, 2 ended): the view keeps the ended group in P-off, L-off and P-on (with and
without the bar) and the history in P-off and L-off only; in L-on both give way. With 6 ended (`a3-three-ended6`): 6 drawn in
P-off and L-off (with and without the bar), 4 and "+2 more" in P-on, 1 and "+5 more" in P-on + bar, the group gone
in L-on.

**The carried, `last` and ended groups at their limits, longest values** (each row a 300-character title, the
32-character giver "Highpoint Wilderness Specialists", "11 of 14 done"; the giver is whole on every row in
every frame, the title cut to one line with its mark, nothing painted past its box):

| Screen (state) | P-on | P-off | L-on | L-off | + bar (P-on, P-off, L-on, L-off) |
| --- | --- | --- | --- | --- | --- |
| `a5-carried-fullest`: carried, 6 and the model's "+1 more" | 6 +1 | 6 +1 | 6 +1 | 6 +1 | 6 +1 in all four |
| `a8-nogame-fullest` (bare): `last`, 6 and "+1 more" | 6 +1 | 6 +1 | 6 +1 | 6 +1 | met bare only |
| `a8-nogame-fullest` (bare): ended, 6 and "+2 more" | 6 +2 | 6 +2 | 6 +2 | 6 +2 | met bare only |
| `a13-ended-fullest`: ended, 6 and "+2 more" | 6 +2 | 6 +2 | 6 +2 | 6 +2 | 6 +2 in all four |

Room left under them (P-on, P-off, L-on, L-off, in a seat): `a5-carried-fullest` 323, 727, 156, 172 px (with the
bar 86 less); `a8-nogame-fullest` 162, 536, 70, 86; `a13-ended-fullest` 528, 958, 361, 377. Row heights at the
longest values: a carried or `last` row 55 to 56 px (62 to 63 in P-off), an ended row 29 to 30 (33 to 34); a held
row 68 at its least (75 in P-off), 93 with the meta line, 118 with meta and brief (134); the leading card 384 px at
its least with the longest title and objective, 421 to 465 in A2/A3.

**The limits, by U73's rule** (a group's limit stays 6 if some frame's governing region draws 6 rows of it in the
group's own state): **`MAX_HELD` 8** (U73); **`MAX_CARRIED_ROWS` 6**, for `carried` and `last` alike: every frame
draws 6 in a seat (`a5-carried-fullest`) and bare (`a8-nogame-fullest`); **`MAX_ENDED` 6**: every frame draws 6
(`a13-ended-fullest`, and bare in `a8-nogame-fullest`). Where a region holds fewer (under held rows), the group
counts the rest into its own "+N more", as the held rows do. Nothing in the view scrolls.

## "?" and absent

"?" has a fixed place in: the pay (card head, row side), "Delivery window: ?" (as the model words it), each part of
an on-foot site. Absent when null: the place, the payout parts, the brief, the site, accepted, progress, the
kinds, the source line. A held row with no open objective draws the model's line (`no_objective`, U76) in the
objective's place, muted (`--c-text-3`, `--t-m`, never under 18 px, never a lead, on the leading card too): "No
objective in the log yet" (no objective seen: no "N of M done") or "No open objective in the log" (every objective
seen is done, failed or withdrawn: "2 of 2 done" beside it, A4's row 06). "est." is part of the model's pay text,
drawn in the pay's own style, never warn-colored; its source and day once per view or block.

## B, C, D: the block on other views, Picked, the list of views

- **B, the block on every view:** a first line "CONTRACT 1 OF 30 · PINNED" (accent caps button with the flag icon,
  opens the tracker; absent with one contract). A pin that stands leads and the leading contract is number 1, so a
  pinned block always reads "Contract 1 of N · pinned": the real lines are "Contract 12 of 30" and "Contract 1 of 30
  · pinned" (the widest, drawn). The head's reward place shows `payout.pay` as worded ("est. 1,234,500 aUEC"), else
  today's `reward`; the count line gains "Delivery window: ?" and, at its right, "est.: SCMDB, Dec 5"; the brief's one
  line under it (`clamp1`). Rep, blueprints and partial pay stay on the tracker (my reading of "the payout"). With
  none of the new values the block is exactly today's (`b-full-today`, `b-compact-today`). Its hover takes the
  built quiet button's (`.pbtn:hover`: the text color `--c-text`; the line has no border), no underline (F9).
- **C, Picked:** the built `dl.ppick__list`, every group a row: ORES, PLACE, CONTRACTS (families one per line,
  up to 6), GOODS, BLUEPRINTS, PIN (title; "Pinned 4:20 PM", or "Waiting: not held in this session"). Each group's
  value has its own line of two `.pbtn--sm`: its table (or "Contracts" for the pin) and "Clear"; an empty group
  shows "Nothing picked" and its table button only. In landscape the panel scrolls (180 to 411 px over), as the
  built panel does (the rows below its fold are the only text the measurement finds cut without a mark: `c-none`,
  `c-pin`, `c-pin-waits`, `d-rail-unpicked` in L-on and L-off); portrait fits, and `c-pin-tr2` fits in every frame.
  **Built later (U70):** stage TR2 builds the pin's row only, beside ORES and PLACE,
  which are built (P4b). The CONTRACTS row and its "Contract table" button come with stage CB2, the GOODS row and its
  "Goods table" button with stage CG2, the BLUEPRINTS row and its "Blueprint table" button with stage AC3. Screen
  `c-pin-tr2` is "Picked" as TR2 builds it (ORES, PLACE, the pin's row with a contract pinned), as `a1-empty-tr2` is
  for the empty tracker; `c-none`, `c-full`, `c-pin` and `c-pin-waits` show every group, as after AC3.
- **D, the desk panel's "Show a view" list (U75):** a `.pick` "Contracts" with the flag icon after Mission (the built
  page has no other list of views), pressed and not (screens `d-rail-picked`, `d-rail-unpicked`).

## New to the system, and reused

New: the view and its parts (`.trk__*`, `.trk-trow`, `.trk-crow`, `.trk-erow`), the tag (the built rail tag's values
re-used under its own name), the block's `.contract__line`, `.contract__pay`, `.contract__brief`, the Picked group's
action line. No new color, size, line width, hover or kind of container. Reused: `.contract`, `.obj--now`,
`.contract__count`, `.act__kind`, `.asof`, `.cap`, `.pbtn--sm`, `.pbtn--quiet`, `.pbtn:hover`, `.frame`, `.toast`,
`[aria-busy]` dimming, `.ppick__list`, `.pick`, the lead rules. The CSS is `tracker.css` here.

## Rules a build could get wrong

- The class names `.trow` (Idle's timers), and possibly others, exist in the built sheet: the tracker's are prefixed.
- Only the count and the leading objective are leads; never give the leading title, or the line for no open
  objective, the lead rule.
- A held row is counted away only after every other unit, the last first, never the first row; a drawn row keeps
  its number, title and objective line.
- The head's count is the held rows drawn plus the "+N more held" figure (the model's `more_held` and the fit's).
- The carried group with a waiting pin has no data-cut; without one it goes as a group at 7.5. The pin's row is
  first in `carried` and in `last`; "WAITING" only on a carried row, from `picks.pin.waiting` (U74).
- The ended group counts its own rows ("+N more", the model's figure plus the fit's) before it goes as a group.
- "est." is never parsed out of the text; the source line appears once per view or block.
- An ended row's pay is the log's only (U68): absent otherwise, never "?".
- Two columns from the view region's width (1500 px), not the window.

## Found in the brief

What the first brief left open or got wrong, as T410 found it, and how each was settled:

- **The held rows (U73).** The brief said every held row's title and objective are never dropped, and that the
  model sends at most 8 held rows. At the longest values 8 do not fit P-on, L-on and the regions with the bar. T410
  counted held rows away as a last resort and recommended a model limit of seven; U73 ruled the model's limit stays 8 and the
  page draws a held row whole or counts it, last of all units (above).
- **A row with no objective (U76).** The brief had no words for it; T410 drew its own, "No objective in the log
  yet". U76 ruled two lines, sent by the model (`no_objective`), drawn in the objective's place.
- **The list of views (U75).** The first brief placed the entry in a list of views the built page does not have.
  T410 drew it in the desk panel's "Show a view" list, and U75 ruled that this is the list meant.
- **The pin with no game running (U74).** The brief did not say whether a pin waits with no game; T410 drew
  "PINNED · WAITING" on a row of `last`. U74 ruled it stands: "PINNED" there, "WAITING" on a carried row only.
- **The block's longest line.** "Contract 12 of 30 · pinned" cannot occur (a pin leads, and the leader is 1); the
  real widest is "Contract 1 of 30 · pinned", drawn since T421.
- **The carried and ended limits (6 and 6).** The brief asked how many fit each frame; nothing measured it until
  T421 (above, with the limits the measurement gives).

## Turned down

- **A card each (Q1's option B):** every held contract a card of one size, the leading one marked by its tags only;
  more held rows in P-on and L-on, but the leading objective at row size (21 to 24 px) and no place or payout on it.
- **The whole brief on every row (Q2's option B):** the whole line clamped to one, often cut mid-word at 1008 px.
- **A lower model limit of seven held rows** (T410's first recommendation): U73 keeps 8 and the page counts what does
  not fit.
- **The leading title as a lead:** it took 3 lines and a held row in P-on.

## This folder

- `TRACKER.md`, this file.
- `tracker.css`: what is new to the stylesheet, against the built tokens (the chosen options only).
- `fit.js`: the mockup's stand-in for app.js `fit()` (stage P4a's, with `data-base` and `data-word` on a "+N more"
  line: the model's own count and the word after the figure). Not the page's code.
- `type.js`: the mockup's stand-in for the lead fit of plan T390 (a lead steps down the type scale until whole, then
  takes a line, then is cut with its mark), in line with app.js on main after stages W2 and W3 since T434 (`61ccc27`:
  no 5xl, W3's `cell` role and its l and m steps, the mark taken off any lead drawn whole). The captures were drawn
  with W1's version. Not the page's code.
- `captures/`, from the mockup, in a seat with the terminal band on (P-on), unless named; `_bar` adds the hand-pick
  bar, the tightest region. Portrait: `a1-empty`, `a1-empty-tr2` (as TR2 builds it: no "What I'm after"), `a2-two`
  (the screen that comes by itself), `a2-haul-leads` (the leading contract with no objective), `a3-three`,
  `a4-fullest` (every longest value, 12 held), `a5-carried-fullest` (6 carried and "+1 more", the waiting pin first),
  `a6-nobriefs`, `a7-catching`, `a8-nogame-fullest` (bare: no game running, `last` and ended at their limits),
  `a10-unknown`, `a11-change` (a pin in flight, a row being dismissed, the toast), `a12-eight-usual` (8 held at usual
  lengths), then `a3-three`, `a4-fullest` and `a12-eight-usual` in P-off and `a4-fullest_P-on_bar`. Landscape:
  `a3-three_L-on`, `a12-eight-usual_L-on`, `a4-fullest_L-off` (two columns). The sheet `B_C_blocks-panel_P-on.png`:
  the full and the compact block at the usual long values, "Picked" with every group (as after AC3) and as TR2
  builds it. Every other screen and frame is in the git-ignored mockup.

## Not proven

No real pointer; nothing on the panel; `fit.js` and `type.js` stand in for app.js; stage W2 was not yet on main
(`built.css` is `832c547`): in the capture `b-full-fullest` Mission's 300-character objective is cut at the built
size, because that objective becomes a lead only with stage W2 (in `b-compact-fullest` the compact block clamps it
at 3 lines with its mark, as built); the sheets shown for B and C draw both blocks with the usual long title and
objective (`b-full-usual`, `b-compact-usual`) instead, and W2/W3 may change the sizes under every screen. The toast's
words for a refused pin and "Waiting: not held in this session" are mine; that "the page's existing busy mark" is
the `[aria-busy]` dimming of the pin controls is my reading; the data is invented; only the sheets were looked at by
eye, the rest were measured by script. A11's refused-pin toast and the busy marks were never driven by a real
change.

## Decisions

| Question | Answer | Who |
| --- | --- | --- |
| How a held contract is carried (Q1) | The leading contract as one full card, the rest as rows of one pane | The user, DECISIONS VW-19 (Dec 6) |
| How much of the brief a row that does not lead carries (Q2) | The short brief: law, shape, solo load (or "Not soloable") | The user, DECISIONS VW-20 (Dec 6) |
| The model's limits | `MAX_HELD` 8; `MAX_CARRIED_ROWS` 6 (carried and `last`); `MAX_ENDED` 6; what a region cannot hold is counted in the group's "+N more" | Ruling U73; the two group limits from T421's measurement (above) |
| A row with no open objective | The model's two lines (`no_objective`), muted, at a row objective's size | Ruling U76 |
| A pin with no game running | Stands: "PINNED" in `last`; "WAITING" only on a carried row, from `picks.pin.waiting` | Ruling U74 |
| The list of views | The desk panel's "Show a view" list, "Contracts" after "Mission" | Ruling U75 |
| The title is not a lead | clamp2 on the card | The Designer (T410), open to change |
| Rep, blueprints and partial pay only on the tracker | yes: the block on other views would grow by 2 lines | The Designer (T410), open to change |
| Ended rows counted one by one before the group goes | yes, at 8.5, the last first | The Designer (T421), open to change |

## The markup tracker.css expects

One example of each new element, taken from the mockup's screens (icons shortened to `<svg:i-name/>`; the built
parts around them are as in `dashboard/web/`; `title` holds the whole text of every clamped line).

### the head  (`a3-three`)

```html
<header class="blk trk__head" data-key="head">
<h1 class="act__kind"><svg:i-flag/>Contracts</h1>
<p class="trk__count lead" data-lead="name" data-built="1" data-lines="1" title="3 contracts held">3 contracts held</p>
<p class="trk__kinds clamp1" title="1 bounty, 1 delivery, 1 hauling">1 bounty, 1 delivery, 1 hauling</p>
<span class="asof trk__src">est.: SCMDB, Dec 5</span></header>
```

### the leading contract  (`a3-three`)

```html
<article class="blk contract trk__lead" data-key="lead">
<div class="trk__marks"><span class="obj__n">01</span><span class="trk__tag">Leading</span><span class="trk__tag"><svg:i-pin/>Pinned</span>
<span class="asof trk__acc">Accepted 4:12 PM</span>
<button class="pbtn pbtn--sm trk__pin" type="button" aria-pressed="true" title="Unpin"><svg:i-x/>Unpin</button></div>
<header class="contract__head">
<p class="contract__giver"><span class="contract__from">From</span><b class="clamp1" title="Covalex Shipping">Covalex Shipping</b></p><span class="contract__kind clamp1" title="Hauling · Ship">Hauling · Ship</span>
<p class="contract__pay num">50,250 aUEC</p></header>
<h2 class="contract__title clamp2" title="Direct Bulk Cargo Haul">Direct Bulk Cargo Haul</h2>
<ol class="objs">
<li class="obj obj--now"><span class="obj__n">01</span><span class="obj__t lead" data-lead="sentence" data-built="2" data-lines="2" title="Go to Example Station Cargo Deck">Go to Example Station Cargo Deck</span></li></ol>
<p class="contract__count"><span>Objective 1 of 2</span><span>0 of 2 done</span><span>Delivery window: ?</span></p>
<p class="trk__where" data-cut="4.4"><svg:i-pin/><span class="clamp1" title="Example Station Cargo Deck">Example Station Cargo Deck</span></p>
<dl class="trk__pay" data-cut="5">
<dt class="cap">Reputation</dt>
<dd class="clamp2" title="+40 with Covalex Shipping">+40 with Covalex Shipping</dd></dl>
<p class="trk__brief clamp2" data-cut="4.6">Lawful · Hauling · Manageable alone</p></article>
```

### a held row  (`a3-three`)

```html
<li class="trk-trow" data-cut="1" data-row=""><span class="obj__n trk-trow__n">02</span>
<div class="trk-trow__main">
<p class="trk-trow__title clamp1" title="Verified Bounty: Example Target With A Long Name at Example Mining Facility Tertiary Yard">Verified Bounty: Example Target With A Long Name at Example Mining Facility Tertiary Yard</p>
<p class="trk-trow__obj clamp1" title="Neutralize Example Target">Neutralize Example Target</p>
<p class="trk-trow__meta clamp1" title="Bounty · Ship · From Bounty Hunters Guild · Accepted 4:30 PM" data-cut="6" data-group="rmeta">Bounty · Ship · From Bounty Hunters Guild · Accepted 4:30 PM</p>
<p class="trk-trow__brief clamp1" data-cut="7" data-group="rbrief">Lawful · Ship bounty · Manageable alone</p></div>
<div class="trk-trow__side"><b class="trk-trow__pay num">est. 15,000 aUEC</b>
<span class="asof trk-trow__done">1 of 3 done</span></div>
<button class="pbtn pbtn--sm pbtn--quiet trk__pin" type="button"><svg:i-pin/>Pin</button></li>
```

### a held row with no open objective  (`a4-fullest`, row 06)

```html
<li class="trk-trow" data-cut="1" data-row=""><span class="obj__n trk-trow__n">06</span>
<div class="trk-trow__main">
<p class="trk-trow__title clamp1" title="Direct Bulk Cargo Haul">Direct Bulk Cargo Haul</p>
<p class="trk-trow__obj trk-trow__obj--none">No open objective in the log</p>
<p class="trk-trow__meta clamp1" title="Hauling · Ship · From Covalex Shipping · Accepted 4:12 PM · Delivery window: ?" data-cut="6" data-group="rmeta">Hauling · Ship · From Covalex Shipping · Accepted 4:12 PM · Delivery window: ?</p>
<p class="trk-trow__brief clamp1" data-cut="7" data-group="rbrief">Lawful · Hauling · Manageable alone</p></div>
<div class="trk-trow__side"><b class="trk-trow__pay num">50,250 aUEC</b>
<span class="asof trk-trow__done">2 of 2 done</span></div>
<button class="pbtn pbtn--sm pbtn--quiet trk__pin" type="button"><svg:i-pin/>Pin</button></li>
```


### the carried group, the pin's row first  (`a5-carried`)

```html
<section class="blk trk__carried frame" data-key="carried">
<h2 class="cap">Carried over</h2>
<p class="trk__sub clamp2" title="Held when the last session ended, Dec 1, 8:14 PM. Not seen in this one.">Held when the last session ended, Dec 1, 8:14 PM. Not seen in this one.</p>
<ul class="trk-crows">
<li class="trk-crow">
<div class="trk-crow__main">
<p class="trk-crow__title clamp1" title="Direct Bulk Cargo Haul">Direct Bulk Cargo Haul</p>
<p class="trk-crow__meta clamp1" title="Covalex Shipping · Hauling · 0 of 2 done">Covalex Shipping · Hauling · 0 of 2 done</p></div><span class="trk__tag"><svg:i-pin/>Pinned · waiting</span>
<button class="pbtn pbtn--sm pbtn--quiet" type="button"><svg:i-x/>Dismiss</button></li>
<li class="trk-crow" data-cut="7.6" data-row="">
<div class="trk-crow__main">
<p class="trk-crow__title clamp1" title="Courier Run">Courier Run</p>
<p class="trk-crow__meta clamp1" title="FTL Courier · Delivery · 1 of 3 done">FTL Courier · Delivery · 1 of 3 done</p></div>
<button class="pbtn pbtn--sm pbtn--quiet" type="button"><svg:i-x/>Dismiss</button></li></ul>
<p class="trk__more" data-more="below" data-base="0" hidden>+0 more</p></section>
```

### the ended group  (`a3-three`)

```html
<section class="blk trk__ended" data-key="ended" data-cut="8">
<h2 class="cap">Ended this session</h2>
<ul class="trk-erows">
<li class="trk-erow" data-cut="8.5" data-row=""><span class="trk-erow__title clamp1" title="Courier Run">Courier Run</span><span class="trk-erow__giver clamp1" title="FTL Courier">FTL Courier</span><span class="trk-erow__end trk-erow__end--complete">Complete</span><span class="trk-erow__t num">4:52 PM</span><span class="trk-erow__pay num">15,250 aUEC</span></li>
<li class="trk-erow" data-cut="8.5" data-row=""><span class="trk-erow__title clamp1" title="Box Delivery To Example Station">Box Delivery To Example Station</span><span class="trk-erow__giver clamp1" title="Covalex Shipping">Covalex Shipping</span><span class="trk-erow__end trk-erow__end--abandoned">Abandoned</span><span class="trk-erow__t num">4:21 PM</span><span class="trk-erow__pay num"></span></li></ul>
<p class="trk__more" data-more="below" data-base="0" hidden>+0 more</p></section>
```

### the history  (`a3-three`)

```html
<section class="blk trk__hist" data-key="history" data-cut="9">
<h2 class="cap">History</h2>
<p class="clamp2" title="Last 7 days: 14 completed, 1 failed, 2 abandoned">Last 7 days: 14 completed, 1 failed, 2 abandoned</p>
<p class="trk__givers clamp2" title="Covalex Shipping 8 · Bounty Hunters Guild 4">Covalex Shipping 8 · Bounty Hunters Guild 4</p>
<p class="clamp1" title="61,000 aUEC printed by the log">61,000 aUEC printed by the log</p></section>
```

### the block's first line, pay, count and brief  (`b-full-usual`)

```html
<button class="contract__line" type="button" title="Open Contracts"><svg:i-flag/>Contract 1 of 30 · pinned</button>
```

### the desk panel's pin row  (`c-pin-tr2`)

```html
<div class="ppick__grp" data-group="pin">
<dt class="cap">Pin</dt>
<dd><b class="clamp1" title="Verified Bounty: Example Target">Verified Bounty: Example Target</b><span class="ppick__when">Pinned 4:20 PM</span>
<div class="ppick__acts">
<button class="pbtn pbtn--sm" type="button"><svg:i-flag/>Contracts</button>
<button class="pbtn pbtn--sm pbtn--quiet" type="button"><svg:i-x/>Clear</button></div></dd></div>
```

The "+N more held" line (`a4-fullest`; hidden while N is 0, `data-base` the model's `more_held`):

```html
<p class="trk__more" data-more="below" data-base="4" data-word="held">+4 more held</p>
```
