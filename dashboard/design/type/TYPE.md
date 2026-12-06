> **Filed Dec 6, 2026 (SCBOT-1).** The user's picks are in `dashboard/DECISIONS.md` PG-15: the rule
> (smaller in the scale's steps, then a second line, never cut), Travel's clock under the destination in
> portrait, and names starting no larger than 4xl. The sheets behind the picks are in `captures/` beside
> this file; the mockup that drew them stays git-ignored in `dashboard/data/design/type/`. The plan that
> builds it is plan T390 (git-ignored notes).

# Type: a view's main words are never cut

The design file for the look of the leads (plan T390, design brief D1; queue task T396). A private draft
in `dashboard/data/design/type/` (git-ignored); the lead files it under `dashboard/design/type/` once the
user has picked.

How each fact is known: **[seen]** read from a capture or a measurement of this mockup, rendered headless
in Edge on 2026-12-06; **[built]** read from `web/style.css` / `web/app.js` on main 2ba5499; **[verify]**
the Designer's reasoning or an open point. Decisions marked *mine* are the Designer's and open to change.
**State:** drawn, rendered and measured in the mockup. Nothing here is built, nothing has been seen on the
real panel.

## What it is for

The dashboard cut its main words: Travel showed "Mission ..." for "Mission beacon" at 168 px over 460 px
of empty screen. The user chose the rule on Dec 6 (`dashboard/DECISIONS.md` PG-15): a view's main words,
its **leads**, are drawn smaller in the scale's steps until whole, then on a second line, and cut only
past that. Stages W1 and W2 build that rule at today's start sizes. This file is what the user picks
from for the two questions the rule left open:

- **Q2**: the largest size a place name may have (Travel's name starts at `5xl`, 168 px in P-off, or at
  `4xl`, 112 px);
- **Q3**: in portrait, Travel's count-up clock beside the name (as built) or under it.

## The mockup

- `build.py` writes one screen per address into `screens/` (87 screens; `index.html` lists them). The
  views' markup mirrors `web/app.js` [built]: vTravel's `dest` pane, `travel__body`, the timer line and
  the controls block; the Now top block and the compact contract card; vRefinery's head, hero and panes;
  Cargo's lead; Idle's bottom; the Mission card. Each lead is written as plan T390 §5's `lead()` writes it
  (class `lead`, `data-lead`, `data-built`, `data-lines`, no clamp class). Other blocks a view has
  (Now's materials, law, notes; Idle's state; Cargo's stops) are not drawn: they change nothing a lead's
  line width depends on, and the cost of a lead's extra height is measured as the pane's height.
- The shells (strip, ship band, feed, terminal region) are the picks mockup's, built-page markup with
  invented values (`dashboard/data/design/picks/shell*.tpl.html`).
- `built.css` is `web/style.css` on main 2ba5499, a snapshot. `type.css` holds the lead rules exactly as
  plan T390 §5 writes them and the Travel variants. `fit.js` is the picks mockup's stand-in for app.js
  `fit()` (the height pass); `type.js` is plan T390 §5's `fitText()` / `wholeLead()` / `growLeads()`,
  run in that order, with one mockup-only extra (`data-force-size`, `data-force-lines`) to draw a choice
  the rule does not make.
- The capture and measuring scripts are in `.claude/scbot/notes/T396/` (`cap.py` through the tests'
  `Edge`, i.e. `tools/headless.py`; `paint.js`; `summ.py`; `compose.py`).

## The rule the mockup draws with (plan T390, not redesigned)

| Lead | Role | Ladder in P-off (px) | Ladder in P-on, L-on, L-off (px) | Then |
| --- | --- | --- | --- | --- |
| `.dest__name` (Travel) | name | 168, 112, 72, 52 (start 112 in B, C, E) | 136, 92, 60, 44 (start 92 in B, C, E) | two lines at the floor, then cut |
| `.refhero__name` (Refinery) | name | 112, 72, 52 | 92, 60, 44 (136 in L-off when the region is 700 px high or more) | two lines, then cut |
| `.place__name` (Now) | name | 112, 72, 52, on two lines throughout | 60, 44 | cut |
| `.next` (Now, Idle; Cargo) | sentence | 52, 38 (Cargo 72, 52, 38) | 32 (Cargo 60, 44, 32) | a fourth line at the floor, then cut |
| `.obj--now .obj__t` (Mission; Now's card) | sentence | 112, 72, 52, 38 (card 52, 38) | 44, 32 (L-off 60, 44, 32; card 32) | a fourth line, then cut |

## The user's two questions

| Question | Recommendation (the Designer's pick) | Other options drawn | What each costs or displaces | The user's answer |
| --- | --- | --- | --- | --- |
| **Q2.** The largest size Travel's name may have | **`4xl`: 112 px in P-off, 92 px in the other frames**, in every frame. Refinery and Now already start at `4xl` in P-off (112), so the three name leads start alike there. | `5xl` (168 / 136), as W1 builds it (A with the clock beside, D with it under) | Q2 alone changes only the names that fit at the top size; the clock's place decides the others. **Clock under, D against C:** P-off 168/112/72/72 against 112/112/72/72 (Levski / Mission beacon / Nyx Gateway (Stanton) / People's Service Station Alpha), Levski's pane 402 against 351 px; P-on 136/136/92/60 against 92/92/92/60, and D steps the controls block to 12 px with the hand-pick bar (C nothing); L-on: D drops the controls block (bar off) and the controls and the timer line (bar on), C up to three controls rows (bar off) or the controls (bar on). **Clock beside, A against B:** P-off 168/72/72/52 against 112/72/72/52, Levski's pane 301 against 250; P-on 136/92/60/44 against 92/92/60/44; L-on (Levski): A steps the controls to 12 (bar off) and drops them (bar on), B nothing (bar off) or three rows and 12 px (bar on); L-off 136/136/136/92 against 92 for all four, and with the bar A drops the controls where B steps them to 12. So 5xl buys 168 px for the shortest names at the price of the pane's height and, in the tight frames, the controls. | |
| **Q3.** Travel's clock in portrait | **Under the name (C)**: the name, its sub lines and the clock each take the pane's whole width (960 px of line in P-off instead of 636); the clock is one line under a hairline: its label, the figure, "since ...". In landscape the clock stays beside the name (B: `4xl`, as built otherwise). | Beside the name (A, B); beside the sub lines (E) | C's pane is 50 to 138 px taller than A's in P-off (351 against 301 for "Levski", 351 against 213 for "Mission beacon"), where 219 to 342 px of the region still stay empty; against the page as built (every name on one line at 168, its pane 301 px) C's pane is 13 to 50 px taller for these four names. In P-on, C steps nothing and drops nothing, the hand-pick bar off or on (A neither). In L-on C would drop up to three controls rows (bar off) or the whole controls block (bar on), which is why landscape keeps the clock beside. E costs about what A costs everywhere and gives the names C's sizes, but its stacked clock sits tight under a long name and the pane reads in two directions (sheet 1b). | |

Why C first (*mine*): the view is for one thing, where the user is going, and C gives the name the pane's
whole width: 112 px for names up to 14 characters, 72 px up to 30 (the clock figure's own size: as large,
never smaller; "Nyx Gateway (Stanton)" is 72 in P-off), 52 px on one line up to 39. It reads top to bottom
(name, where it is, the clock), and in portrait it is never cut: the longest name the data has (76
characters) is whole on two lines at the floor in both portrait frames (sheet 3). With the clock beside (A
or B), names of 22 to 30 characters sit at the floor (52, under the clock's 72) and the 76-character name is
cut. Why `4xl` first: the user asked for the letters a bit smaller, the three name leads then start alike in
P-off, the name's size varies less from one target to the next, and the top size costs height and, in the
tight frames, the controls (Q2's row). The Architect recommended C too. If the user prefers the shorter
pane, E is the second choice.

## Travel's destination pane

**Portrait (C).** `.dest` in a column (`flex-direction: column; align-items: stretch; gap: var(--s-4)`);
`.dest__name` at `var(--t-4xl)`; the sub lines as built; `.dest__clock` a wrapping flex row on one
baseline (`gap: var(--s-1) var(--s-4)`, `padding-top: var(--s-3)`, `border-top: var(--hair)`, left
aligned), the figure (`.dest__fig`, `--t-3xl`, accent) between the label (`.cap`) and `.dest__since`,
both with `margin-top: 0`. In P-off: pane 351 px for a one-line name at 112, 314 at 72, 295 at 52, 354
for two lines at 52 [seen]. Built page today: a narrow view (width < 860) already stacks the clock under
the name at `4xl` (style.css 1948-1950); C is that arrangement on one line.

**Landscape (B).** As built (the clock beside, right aligned, stacked) with `.dest__name` at
`var(--t-4xl)`: L-on 92, 92, 60, 60 for the four names; L-off 92 for all four [seen].

**E (drawn, not picked).** The name on the whole width; under it a row: the sub lines (flex 1) and the
clock as built (stacked, right). Needs a wrapper (`.dest__foot`, `.dest__lines`) the built markup does not
have; `gap: var(--s-3)` between the name and that row.

### Measured, the four names (Sheets 1 and 2) [seen]

Cell: name size px / lines; the pane's height; in P-off the px of the region left empty under the last
block (`e`); then what the height fit did: the controls block's type step (`ctl 12 px`) or what it dropped.
"bar" = the hand-pick bar shown (the tightest region). Regions: P-off 1080x1486 (bar 1400), P-on
1080x1006 (920), L-on 1140x838 (752), L-off 1920x838 (752).

| Variant, name | P-off | P-off bar | P-on | P-on bar | L-on | L-on bar | L-off | L-off bar |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A, Levski | 168/1; pane 301 e355 | 168/1; pane 301 e269 | 136/1; pane 265 | 136/1; pane 265 | 136/1; pane 265; ctl 12 px | 136/1; pane 265; drops controls | 136/1; pane 265 | 136/1; pane 265; drops controls |
| B, Levski | 112/1; pane 250 e406 | 112/1; pane 250 e320 | 92/1; pane 225 | 92/1; pane 225 | 92/1; pane 225 | 92/1; pane 225; ctl 12 px; drops 3 controls rows | 92/1; pane 225 | 92/1; pane 225; ctl 12 px |
| C, Levski | 112/1; pane 351 e305 | 112/1; pane 351 e219 | 92/1; pane 314 | 92/1; pane 314 | 92/1; pane 314; ctl 12 px; drops 3 controls rows | 92/1; pane 314; drops controls | 92/1; pane 314; ctl 12 px | 92/1; pane 314; drops controls |
| D, Levski | 168/1; pane 402 e254 | 168/1; pane 402 e168 | 136/1; pane 354 | 136/1; pane 354; ctl 12 px | 136/1; pane 354; drops controls | 136/1; pane 354; drops controls, timer | 136/1; pane 354; drops controls | 136/1; pane 354; drops controls, timer |
| E, Levski | 112/1; pane 326 e330 | 112/1; pane 326 e244 | 92/1; pane 287 | 92/1; pane 287 | 92/1; pane 287; ctl 12 px; drops 1 controls rows | 92/1; pane 287; drops controls | 92/1; pane 287; ctl 16 px | 92/1; pane 287; drops controls |
| A, Mission beacon | 72/1; pane 213 e443 | 72/1; pane 213 e357 | 92/1; pane 225 | 92/1; pane 225 | 92/1; pane 225 | 92/1; pane 225; ctl 12 px; drops 3 controls rows | 136/1; pane 265 | 136/1; pane 265; drops controls |
| B, Mission beacon | 72/1; pane 213 e443 | 72/1; pane 213 e357 | 92/1; pane 225 | 92/1; pane 225 | 92/1; pane 225 | 92/1; pane 225; ctl 12 px; drops 3 controls rows | 92/1; pane 225 | 92/1; pane 225; ctl 12 px |
| C, Mission beacon | 112/1; pane 351 e305 | 112/1; pane 351 e219 | 92/1; pane 314 | 92/1; pane 314 | 92/1; pane 314; ctl 12 px; drops 3 controls rows | 92/1; pane 314; drops controls | 92/1; pane 314; ctl 12 px | 92/1; pane 314; drops controls |
| D, Mission beacon | 112/1; pane 351 e305 | 112/1; pane 351 e219 | 136/1; pane 354 | 136/1; pane 354; ctl 12 px | 136/1; pane 354; drops controls | 136/1; pane 354; drops controls, timer | 136/1; pane 354; drops controls | 136/1; pane 354; drops controls, timer |
| E, Mission beacon | 112/1; pane 326 e330 | 112/1; pane 326 e244 | 92/1; pane 287 | 92/1; pane 287 | 92/1; pane 287; ctl 12 px; drops 1 controls rows | 92/1; pane 287; drops controls | 92/1; pane 287; ctl 16 px | 92/1; pane 287; drops controls |
| A, Nyx Gateway (Stanton) | 72/1; pane 213 e443 | 72/1; pane 213 e357 | 60/1; pane 195 | 60/1; pane 195 | 60/1; pane 195 | 60/1; pane 195; ctl 14 px; drops 1 controls rows | 136/1; pane 265 | 136/1; pane 265; drops controls |
| B, Nyx Gateway (Stanton) | 72/1; pane 213 e443 | 72/1; pane 213 e357 | 60/1; pane 195 | 60/1; pane 195 | 60/1; pane 195 | 60/1; pane 195; ctl 14 px; drops 1 controls rows | 92/1; pane 225 | 92/1; pane 225; ctl 12 px |
| C, Nyx Gateway (Stanton) | 72/1; pane 314 e342 | 72/1; pane 314 e256 | 92/1; pane 314 | 92/1; pane 314 | 92/1; pane 314; ctl 12 px; drops 3 controls rows | 92/1; pane 314; drops controls | 92/1; pane 314; ctl 12 px | 92/1; pane 314; drops controls |
| D, Nyx Gateway (Stanton) | 72/1; pane 314 e342 | 72/1; pane 314 e256 | 92/1; pane 314 | 92/1; pane 314 | 92/1; pane 314; ctl 12 px; drops 3 controls rows | 92/1; pane 314; drops controls | 136/1; pane 354; drops controls | 136/1; pane 354; drops controls, timer |
| E, Nyx Gateway (Stanton) | 72/1; pane 290 e367 | 72/1; pane 290 e281 | 92/1; pane 287 | 92/1; pane 287 | 92/1; pane 287; ctl 12 px; drops 1 controls rows | 92/1; pane 287; drops controls | 92/1; pane 287; ctl 16 px | 92/1; pane 287; drops controls |
| A, People's Service Station Alpha | 52/1; pane 194 e462 | 52/1; pane 194 e376 | 44/1; pane 181 | 44/1; pane 181 | 60/1; pane 195 | 60/1; pane 195; ctl 14 px; drops 1 controls rows | 92/1; pane 225 | 92/1; pane 225; ctl 12 px |
| B, People's Service Station Alpha | 52/1; pane 194 e462 | 52/1; pane 194 e376 | 44/1; pane 181 | 44/1; pane 181 | 60/1; pane 195 | 60/1; pane 195; ctl 14 px; drops 1 controls rows | 92/1; pane 225 | 92/1; pane 225; ctl 12 px |
| C, People's Service Station Alpha | 72/1; pane 314 e342 | 72/1; pane 314 e256 | 60/1; pane 284 | 60/1; pane 284 | 60/1; pane 284; ctl 14 px; drops 1 controls rows | 60/1; pane 284; drops controls | 92/1; pane 314; ctl 12 px | 92/1; pane 314; drops controls |
| D, People's Service Station Alpha | 72/1; pane 314 e342 | 72/1; pane 314 e256 | 60/1; pane 284 | 60/1; pane 284 | 60/1; pane 284; ctl 14 px; drops 1 controls rows | 60/1; pane 284; drops controls | 136/1; pane 354; drops controls | 136/1; pane 354; drops controls, timer |
| E, People's Service Station Alpha | 72/1; pane 290 e367 | 72/1; pane 290 e281 | 60/1; pane 258 | 60/1; pane 258 | 60/1; pane 258; ctl 14 px | 60/1; pane 258; drops controls | 92/1; pane 287; ctl 16 px | 92/1; pane 287; drops controls |

## The long names (Sheet 3) [seen]

| Name | C, P-off | C, P-on | A, P-off | A, P-on |
| --- | --- | --- | --- | --- |
| Stanton-Pyro Jump Point Wreck Site (34) | 52, 1 line | 60, 1 line | 52, 2 lines | 44, 1 line |
| Greycat Stanton IV Production Complex-A (39) | 52, 1 line | 44, 1 line | 52, 2 lines | 44, 2 lines |
| Stanton Gateway (Nyx) / Stanton Gateway (Pyro) (46) | 52, 2 lines | 44, 1 line | 52, 2 lines | 44, 2 lines |
| Brio's Breaker Yard / ... (76) | **52, 2 lines, whole** | **44, 2 lines, whole** | 52, 2 lines, cut; whole on 3 lines (pane 306, against 301 for "Levski" at 168) | 44, 2 lines, cut; whole on 3 (pane 275) |
| PYAM-SUPVISR-3-4 / PYAM-SUPVISR-3-5 | 52, 1 line | 44, 1 line | 52, 2 lines | 44, 2 lines |

With the clock under the name no name the data has is cut in portrait, so the brief's third-line question
(the rule cuts the 76-character name; whole on a third line instead?) only arises with the clock beside.
In landscape (B) a name below 92 px has A's line, so A's landscape figures hold for it: the 46- and
76-character names are whole on two lines at 44 in L-on, on one line in L-off [seen for A; B's long names
not drawn, inferred]. **The second line's height: 1.02** (*mine*, plan T390's value): it is the built
two-line name's own (`.place__name`, `300 .../1.02`), so the system gains nothing; at 52 px the descenders
of one line clear the capitals of the next (sheet 3, enlarged). The built one-line names' .92 to .95 would likely bring the lines to touching [verify: not drawn].

## The other name leads (Sheet 4) [seen]

| Lead | Frame | Levski (6) | Mission beacon (14) | People's Service Station Alpha (30) | Stanton Gateway (Nyx) / (Pyro) (46) | Other |
| --- | --- | --- | --- | --- | --- | --- |
| Refinery, the order's countdown as built | P-off (countdown under) | 112 | 112 | 72 | 52, 2 lines | ARC-L1 over its full name: 112 |
| | P-on (countdown beside) | 92 | 92 | 44 | 44, 2 lines | 92 |
| Refinery, no order | P-off | 112 | 112 | 72 | 52, 2 lines | 112 |
| | P-on | 92 | 92 | 60 | 44, 1 line | 92 |
| Now, the place (no plan) | P-off | 112 | 112 | 112, 2 lines | 72, 2 lines | "Not known yet": 112 |
| | P-on | 60 | 60 | 60, 2 lines | 44, 2 lines | 60 |

With Travel's names starting at `4xl`, **neither changes** (*mine*): Refinery and Now already start at
`4xl` (112) in P-off, so the three name leads start alike there. One name lead would then start above
`4xl`: Refinery in L-off (136, `5xl`, where the region is 700 px high or more). If the user's answer to Q2 is
a cap for every name, it becomes 92 there (sheet 4b) [seen]: Levski, Mission beacon and ARC-L1 go from 136 to
92; People's Service Station Alpha (92) and the 46-character name (60) do not change; nothing is cut or dropped,
the bar off or on. Under the cap the order's countdown figure (`count__fig`) is larger than the name.

## The sentence leads (Sheet 5) [seen]

| Lead | P-off: 30 / 110 / 151 / 455 characters | P-on: 30 / 110 / 151 / 455 |
| --- | --- | --- |
| Now's next step | 52/1, 52/3, 52/3, 38/4 cut | 32/1, 32/3, 32/4, 32/4 cut |
| Cargo's next step | 72/1, 52/3, 38/3, 38/4 cut | 60/2, 32/3, 32/4, 32/4 cut |
| Idle's next step | 52/1, 52/3, 52/3, 38/4 cut | 32/1, 32/2, 32/2, 32/4 cut |
| Mission's current objective (23 / 60 / 110) | 112/2, 72/2, 52/3 | 44/1, 44/2, 44/3 |
| Now's card, current objective (23 / 60 / 110) | 52/1, 52/2, 52/3 | 32/1, 32/1, 32/2 |

The 151-character sentence is whole in P-off and L-off everywhere (L-off: Now 32/2, Cargo 44/3, Idle
32/1). **A corpus finding:** the 455-character sentence is whole in Idle in L-off (32 px, three lines), so
it does not reach the cut there; it ends cut everywhere else.

## Travel's legs (Sheet 6) [seen]

`.leg__why` on up to two lines (`clamp2`, TY-R9) with a 110-character reason, measured on the current leg
(the reason's own size and painted lines): P-off 21 px, one line (the legs pane is wide); P-on 18 px, two
lines; L-on 18 px, two lines; L-off 18 px, one line; whole in all four, the bar off and on.

## The states

No destination ("No destination" at `3xl`, "No quantum target is set"; pane 178 px in P-off, 164 elsewhere);
the obstructed warning (C, P-off: pane 390 with "Mission beacon" at 112); a place not known on Now ("Not
known yet", 112 / 60); the 76-character name (whole in portrait with C; cut and marked with A); the
455-character sentence (cut and marked, but for Idle in L-off). The name with a word wider than the line
("PYAM-SUPVISR-3-4 / PYAM-SUPVISR-3-5") is never wider than its line at the floor in any frame, so
`overflow-wrap: break-word` is not exercised by it. There is no loading or stale state of these texts.

## Measured for every screen [seen]

87 screens, each in the four frames with the hand-pick bar off and on (696 frames,
`.claude/scbot/notes/T396/measurements.md`): **every lead up to 46 characters and every 110-character
sentence whole**; the smallest text outside the controls block 18 px; no text painted past its box, none
over another; no view over its region (the height fit's stand-in steps and drops as the page would).

## Rules a build could get wrong

- **The clock under the name is keyed by the page's orientation, not the view's shape.** P-on's view is
  1080x1006 (wider than tall), so `@container view (aspect-ratio <= .85)` (P-off's tall tokens) does not
  reach it: use `@container page (orientation: portrait)`.
- The text fit measures the name with the clock already under it (the layout first, then `fitText()`).
- `.dest__name` starts at `--t-4xl`; `.dest__name--none` stays at `--t-3xl`.
- The clock row is one baseline: label, figure, "since ...". It wraps only where the row is narrower than
  the three (no measured frame); the figure never shrinks.
- A name's second line takes line-height 1.02 (plan T390's `.lead[data-built="1"]:not([data-lines="1"])`).

## New and reused

Nothing new to the system: no size, color, line or container. Reused: `--t-4xl`, `--t-3xl`, `--hair`,
`--s-1`, `--s-3`, `--s-4`, the `.cap`, `.dest__fig`, `.dest__since` as built, the narrow-view arrangement
of the clock under the name (style.css 1948-1950) set on one line, and `.place__name`'s 1.02.

## Captures

Sheets in `.claude/scbot/notes/T396/sheets/`, every frame's capture in `.claude/scbot/notes/T396/shots/`
(`<screen>_<frame>[_bar].png`):

| Sheet | File | What |
| --- | --- | --- |
| 1a | `1a_travel_P-off_pages.png` | P-off, in a seat, the whole page, "Levski" and "Mission beacon", the five variants, the pick first |
| 1b | `1b_travel_P-off_panes.png` | the pane, five variants x five names (the four and ARC-L1 over its full name) |
| 1c | `1c_pssa_both_ways.png` | A and B: the 30-character name on one line at 52 (the rule) and on two lines at 72 |
| 2 | `2_travel_P-on.png`, `2_travel_L-on.png`, `2_travel_L-off.png` | P-on: C (the pick) and A; L-on, L-off: B (the pick in landscape), C (the portrait recommendation, drawn for comparison only) and A; the four names |
| 3 | `3_long_names_P-off.png`, `3_long_names_P-on.png` | the pick with the long names and the states; A's 76-character name cut and on three lines |
| 4 | `4_refinery_now_P-off.png`, `4_refinery_now_P-on.png` | Refinery's station and Now's place |
| 4b | `4b_refinery_L-off_cap4.png` | Refinery in L-off, as built (5xl, 136) and under a 4xl cap (92) |
| 5 | `5_sentences_P-off.png`, `5_sentences_P-on.png` | the sentence leads |
| 6 | `6_leg_why.png` | the legs' reasons, captioned with the reason's own size and lines |

## What is not proven

- The mockup is static: the views' markup is written by hand from `web/app.js`, not by it; the height fit
  is the picks mockup's stand-in for `fit()`, and the text fit a copy of plan T390's code. Measurements
  should match the built page within a few px [verify once W1 is built].
- Other blocks of Now (materials, law, notes), Idle's state block and Cargo's stops are not drawn; they
  change no lead's width, but Now and Idle look emptier than the page.
- B's long names in landscape are inferred from A's (above). The legs in landscape were drawn with A's
  pane; they are the same block in B. The tick refit (the clock gaining a digit at
  10 h) was not drawn.
- Nothing has been seen on the real panel; no real log drove any screen.
