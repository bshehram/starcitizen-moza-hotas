# The MODULES line: the look (T549, Designer, 2026-12-09)

**Chosen: B, "ladder"** (the user, Dec 9, about 6:15 PM; DECISIONS PG-22). The user chose A, "across", at about
3:35 PM, and T552 built it (`891cae4`); built and measured with the model's own blocks, A cost the controls' type
in the user's own frame (portrait with the terminal on, one ore picked: 18 to 12 px; landscape with the terminal
on: 16 to 12), and B was offered as costing nothing in any frame. So A stays below, **not chosen**, with what it
cost. B built by T559 (`web/app.js`, `web/style.css`, `tests/test_page_modules.py`). The full mockup (both
options, every frame, the capture scripts, 114 captures, `measure.json` and `measure-cross.json`) stays
git-ignored in `dashboard/data/design/modules/`; this folder holds what a build needs: this file, the mockup's
stylesheet and script, and B's key captures (from the build's test, `T552_CAPTURES`).

**How the build differs from the mockup** (T552, T559): the page draws the line inside the render (`oreFacts`,
the open row's `under` hook), so the fit places it at once; a half card draws the set alone instead of letting
the rungs wrap out of sight (the design measured 0 of 2 rungs on every half card), in a third form of the value
(`omod__v--set`) beside the ladder (`--ladder`, a full card) and the line (`--line`, the open row); every name
of a pair is a box of its own, so the ladder wraps a twin pair between its names, never inside one; and a
first column that holds MODULES alone (no SELL) and gave way leaves the card the one-column grid it has without
the key. **B as built, measured** by the build's test (`test_11`, run_a at ARC-L4, the model's own blocks and
the design's two-rung ones against no `modules` key): in the four frames with one pick and with two, the
controls' type and every other card line are the same with the key as without it. The ladder shows with one
pick in P-on (both rungs; `B-model1_P-on.png`, `B-mining1_P-on.png`), and the set on half cards with four picks
in P-off (`B-mining4_P-off.png`); in the other one- and two-pick frames it gives way. The table below says B
shows exactly where the spot list shows: measured, not with two picks in P-off, where the list stays and the
ladder gives way (beside CRAFTS alone it would add height). **A as built, measured** (T552, the model's first
ore alone): the controls' type 18 to 12 px in P-on and 16 to 12 in L-on, every card line kept.

**The ask** (the user, Dec 9, through T544): "a small 'recommended modules' area" beside an ore's best spots: which
two modules to fit to the Golem's Pitman laser for that ore. The default is two Rieger-C3 on every ship ore, so the
line's real job is the answer to "this rock reads IMPOSSIBLE: what do I change to, and how much more does it break".
Brief: `.claude/scbot/notes/T544/briefs/modules.design.brief.md`; the data, one block per ore: T544 `PLAN.md` 6.4.

**Drawn into the page as `main` builds it today** (92025a2), not on a dumped copy: a test instance of the service (the
test harness's `Scene`: run_a.log at ARC-L4, seated, the terminal's stand-in on) in headless Edge (the harness's
`Edge`, so `tools/headless.py`). `modules.js`, run ahead of the page, adds the line after each render; `modules.css`
styles it; **the page's own `fit()`** places it (the view region is resized by a pixel and back once the line is in).
The spots, sells, readings and crafts are the instance's; the module blocks are invented (`capture.py`, `MODS`).
**Drawn and measured, not built.**

## Two options

Both write the same words. They differ only in where a **full card** (one to three picks) puts them; a half card (four
to six picks) and the ore table's open row are the same in both.

- **A, "across" (my pick; chosen at 3:35 PM, not chosen since 6:15 PM, for its measured cost):** one line across the card, under the two columns and above the spot list:
  `MODULES  Rieger-C3 + Rieger-C3   if impossible: Overrun + Overrun ×1.4 · Surge + Surge [FIRED] ×2.5`.
  One line high in every frame and with any module name; a rung that does not fit the width goes out of sight whole,
  the last first. Level **2.65** (between the spot list and CRAFTS).
- **B, "ladder" (chosen, Dec 9, about 6:15 PM; built by T559):** in the first column under SELL (the room FOUND left when the spot list took its place), the set on
  its line and each rung on a line of its own: `MODULES  Rieger-C3 + Rieger-C3` / `if impossible Overrun + Overrun
  ×1.4` / `then Surge + Surge [FIRED] ×2.5`. Beside a full second column (CRAFTS, QUALITY, MOST) it costs no height.
  Level **2.75** (between QUALITY and the spot list), where it costs **nothing in any frame**: it shows exactly where
  the spot list shows.

**Why A first** (the Designer's case at 3:25 PM, before the build measured A's cost). It is one line in every frame and with every name, so it reads the same wherever it shows; it stands
right above the spots it goes with; and at 2.65 it shows in seven frames where B at 2.75 does not (in two of them
in the spot list's place). B's ladder is cleaner on a lone card, but in a card's first column beside another card
(two picks, landscape) the column is narrow: "FIRED ×1.2" and the ratios fall to lines of their own, and the longest
names (Torrent III, Stampede) take five lines (`sheet-states.png`, right column). What A costs is in the fit table:
the spot list in two terminal-off frames, MOST in two, and in one frame the controls' type (18 to 14). In the user's
own frame (portrait with the terminal) it costs nothing. B at 2.75 is the choice if nothing on today's cards may move.

## The words (both options)

| State | The block (invented) | Drawn | In the title (hover) |
| --- | --- | --- | --- |
| An easy ore (Iron) | one rung, Surge + Surge 1.44, both fired | **Rieger-C3 + Rieger-C3** if impossible: Surge + Surge [FIRED] **×1.4** | Fit Rieger-C3 + Rieger-C3. If a rock reads impossible: Surge + Surge, fired, breaks a rock 1.4 times as heavy, against two Rieger-C3. |
| A resistant ore (Gold) | Overrun + Overrun 1.38 (always on), Surge + Surge 2.46 fired | ... if impossible: Overrun + Overrun **×1.4** · Surge + Surge [FIRED] **×2.5** | the same, both rungs, "; then " between |
| The hardest (Quantainium) | 7.03, 10.5, gadget Sabir 12.0 | ... **×7.0** · ... **×10.5** | ... "A Sabir on the rock: 12 times." (the Sabir only here) |
| One fired module (Copper) | Rieger-C3 + Surge 1.2, fire [Surge] | if impossible: Rieger-C3 + Surge [FIRED] **×1.2** | Rieger-C3 + Surge (Surge fired) breaks ... |
| Mass known (Beryl; off today) | reach 8759 | **Rieger-C3 + Rieger-C3** to 8,800 mass · ... | Fit ...: it breaks a rock to 8,800 mass. ... |
| No rung (Tin) | harder [] | **Rieger-C3 + Rieger-C3** | Fit Rieger-C3 + Rieger-C3. |
| By hand (Aphorite) | mode hand | **None** mined by hand | Mined by hand, not with the ship laser: no module applies |
| With a ROC (Beradom) | mode vehicle | **None** mined with a ROC | Mined with a ROC or ATLS GEO, not with the ship laser: no module applies |
| Unknown (Torite) | null | **?** | Not known: the module table has no entry for this ore, or it did not load |
| Longest names (Taranite; invented) | Torrent III pair 1.21, Stampede pair 10.55 fired | ... Torrent III + Torrent III **×1.2** · Stampede + Stampede [FIRED] **×10.6** | |

- **The set** (`setup`): the two names joined by " + ", `--c-text` 500, **never cut** and first. It is written out
  ("Rieger-C3 + Rieger-C3", not "2× Rieger-C3") so that no "×" stands beside the ratios.
- **"if impossible"**: quiet (`.bq`, `--c-text-3`), the scan panel's own word. It rides inside the first rung's box, so
  with no rung in sight it is not drawn alone.
- **A rung**: the pair in the value's color (`--c-text-2`), then **×1.4** (`--c-text` 500, `.num`): how much heavier a
  rock it breaks than two Rieger-C3, one decimal (1.38 to ×1.4, 7.03 to ×7.0). What "×" means is in the title.
- **FIRED**: a tag after each fired module (the label type, `.cap`'s font, in a 1 px box of its own color: the Take /
  Skip tag's look, `.q`, at the line's height); two of one module, both fired, carry one tag after the pair. Always-on
  modules carry nothing. So the two differ by a box, not by a sentence.
- **Mass** (`reach`, off today): "to 8,800 mass" after the set, quiet, hundreds; part of the set, so never cut.

## Where it stands, and its level in Mining's fit

- **A full card, A:** a column of its own across the card (`.omod__across`, grid-column 1 / -1, as the build's
  `.ofacts__col--wide`), after the two columns, before the spot list.
- **A full card, B:** the first column, after SELL. With no SELL the column holds MODULES alone.
- **A half card (both):** the one column, after BEST (SELL, BEST, MODULES, CRAFTS), the line form. A half card is
  never wide enough for a rung (measured: 0 of 2 in every frame drawn): the set alone, the rungs in the title.
- **The ore table's open row (both):** under the spot list, from the row's second column (as `.orow > .bsl`), the
  label in the list head's type (`.cap`, spaced capitals), the line form. Measured with the row open: both rungs in
  every frame drawn.
- **The kind:** `data-group="modules"`, one unit on every card (PG-16). The order of giving way becomes MOST 2.9,
  QUALITY 2.8, [B: MODULES 2.75], the spot list 2.7, [A: MODULES 2.65], CRAFTS 2.6, SELL 2.5. Nothing else moves.

Kinds every card keeps, by the page's own fit (S SELL, C CRAFTS, Q QUALITY, M MOST, LIST the spot list, MOD the
line; "ctl N" the controls' type step, "gone" the block gave way; rungs shown / rungs). Seated, invented picks
(1: Gold; 2: Gold, Quantainium; 3: Gold, Quantainium, Iron). The last two columns are the other level of each option,
measured only (`measure-cross.json`):

| Picks | Frame | Today | A (2.65) | B (2.75) | A (2.75) | B (2.65) |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | P-on | S C Q M LIST; ctl 14 | S C Q M MOD LIST; ctl 16 (rungs 2/2) | S C Q M MOD LIST; ctl 14 (rungs 2/2) | S C Q M MOD LIST; ctl 16 (rungs 2/2) | S C Q M MOD LIST; ctl 14 (rungs 2/2) |
| 1 | P-on ctl-off | S C Q M LIST; ctl off | S C Q M MOD LIST; ctl off (rungs 2/2) | S C Q M MOD LIST; ctl off (rungs 2/2) | S C Q M MOD LIST; ctl off (rungs 2/2) | S C Q M MOD LIST; ctl off (rungs 2/2) |
| 1 | P-off | S C; ctl 18 | S C MOD; ctl 14 (rungs 2/2) | S C; ctl 18 | S C; ctl 18 | S C; ctl 18 |
| 1 | P-off ctl-off | S C Q M LIST; ctl off | S C Q MOD LIST; ctl off (rungs 2/2) | S C Q M MOD LIST; ctl off (rungs 2/2) | S C Q MOD LIST; ctl off (rungs 2/2) | S C Q M MOD LIST; ctl off (rungs 2/2) |
| 1 | L-on | S C; ctl 16 | S C MOD; ctl 18 (rungs 2/2) | S C; ctl 16 | S C; ctl 16 | S C MOD; ctl 14 (rungs 2/2) |
| 1 | L-on ctl-off | S C Q M LIST; ctl off | S C Q M MOD LIST; ctl off (rungs 2/2) | S C Q M MOD LIST; ctl off (rungs 2/2) | S C Q M MOD LIST; ctl off (rungs 2/2) | S C Q M MOD LIST; ctl off (rungs 2/2) |
| 1 | L-off | S C LIST; ctl 14 | S C MOD; ctl 18 (rungs 2/2) | S C LIST; ctl 14 | S C LIST; ctl 14 | S C MOD; ctl 14 (rungs 2/2) |
| 1 | L-off ctl-off | S C Q M LIST; ctl off | S C Q M MOD LIST; ctl off (rungs 2/2) | S C Q M MOD LIST; ctl off (rungs 2/2) | S C Q M MOD LIST; ctl off (rungs 2/2) | S C Q M MOD LIST; ctl off (rungs 2/2) |
| 2 | P-on | S; ctl 14 | S; ctl 14 | S; ctl 14 | S; ctl 14 | S; ctl 14 |
| 2 | P-on ctl-off | S C; ctl off | S C MOD; ctl off (rungs 2/2) | S C; ctl off | S C; ctl off | S C; ctl off |
| 2 | P-off | S C LIST; ctl 14 | S C MOD; ctl 16 (rungs 2/2) | S C LIST; ctl 14 | S C LIST; ctl 14 | S C MOD; ctl 18 (rungs 2/2) |
| 2 | P-off ctl-off | S C Q M LIST; ctl off | S C Q MOD LIST; ctl off (rungs 2/2) | S C Q M MOD LIST; ctl off (rungs 2/2) | S C Q MOD LIST; ctl off (rungs 2/2) | S C Q M MOD LIST; ctl off (rungs 2/2) |
| 2 | L-on | none; ctl gone | none; ctl gone | none; ctl gone | none; ctl gone | none; ctl gone |
| 2 | L-on ctl-off | none; ctl off | none; ctl off | none; ctl off | none; ctl off | none; ctl off |
| 2 | L-off | S C; ctl 18 | S C MOD; ctl 18 (rungs 2/2) | S C; ctl 18 | S C; ctl 18 | S C MOD; ctl 14 (rungs 2/2) |
| 2 | L-off ctl-off | S C Q M LIST; ctl off | S C Q M MOD LIST; ctl off (rungs 2/2) | S C Q M MOD LIST; ctl off (rungs 2/2) | S C Q M MOD LIST; ctl off (rungs 2/2) | S C Q M MOD LIST; ctl off (rungs 2/2) |
| 3 | P-on | none; ctl gone | none; ctl gone | none; ctl gone | none; ctl gone | none; ctl gone |
| 3 | P-on ctl-off | none; ctl off | none; ctl off | none; ctl off | none; ctl off | none; ctl off |
| 3 | P-off | S; ctl 14 | S; ctl 14 | S; ctl 14 | S; ctl 14 | S; ctl 14 |
| 3 | P-off ctl-off | S C; ctl off | S C MOD; ctl off (rungs 1/1,2/2) | S C; ctl off | S C; ctl off | S C; ctl off |
| 3 | L-on | none; ctl gone | none; ctl gone | none; ctl gone | none; ctl gone | none; ctl gone |
| 3 | L-on ctl-off | none; ctl off | none; ctl off | none; ctl off | none; ctl off | none; ctl off |
| 3 | L-off | none; ctl 14 | none; ctl 14 | none; ctl 14 | none; ctl 14 | none; ctl 14 |
| 3 | L-off ctl-off | S; ctl off | S; ctl off | S; ctl off | S; ctl off | S; ctl off |

What it displaces, against Today:
- **A at 2.65:** gains the line in 1 P-off, 1 L-on, 1 L-off, 2 P-on ctl-off, 2 P-off, 2 L-off and 3 P-off ctl-off.
  Costs: the spot list in 1 L-off and 2 P-off; MOST in 1 and 2 P-off ctl-off; the controls' type 18 to 14 in 1 P-off
  (and 16 to 18, 14 to 16, 14 to 18 the other way in four frames: measured, the cause not studied). Portrait with the
  terminal: nothing.
- **B at 2.75:** the line wherever the spot list shows; every other cell as Today.
- **Two or three picks in portrait with the terminal and the controls:** no option shows the line (today SELL alone,
  or nothing).

## Layout and measurements [seen: the mockup, headless Edge, 2026-12-09, 3:25 to 3:40 PM]

114 captures plus the states sheet, every one measured by `capture.py` (`measure.json`):
- **Smallest text** 18 px outside the controls block in every capture (20 px in P-off). No view overflows. No set
  cut or painted past its card (0 findings).
- **Height:** A's line 23 px (26 in P-off), plus the 8 px row gap. B's ladder 72 px on a lone card (83 in P-off); in a
  two-card row's first column 81 to 135 px (wrapped rungs).
- **The label:** MODULES is wider than QUALITY (the label column's floor, 4.5 label sizes), so its value starts 6 px
  (P-on) to 7 px (P-off) right of SELL's.
- **The table** with Gold's row open (scrolled to the row): rows wholly in sight P-on 7, P-off 13, L-on 4, L-off 7.
- **No new color, type size or line width.** Tokens: `--t-s`, `--t-cap`, `--c-text`, `-2`, `-3`, `--s-1` to `--s-4`,
  `--w-semi`, `--w-cond`, `--f-ui`.

## Rules a build could get wrong

- The set is never cut, never wraps in the line form, and stays first. Only whole rungs leave, the last first; a
  figure or a FIRED tag never leaves its pair (each rung is one `nowrap` box in the line form; in the ladder a rung may
  wrap between words, never inside a name, tag or figure).
- The line is one kind on every card at once; a half card has the line form.
- No rung: the set alone, no "if impossible". Not mined with the ship: **None** and how it is mined. Unknown (null):
  **?**, the reason in the title, never the default pair in its place.
- The ratios are the block's; the page rounds to one decimal and writes "×". The words are the page's.
- The Sabir is never on the line, only in the title.

## New to the system, and reused

New: the line's value (`.omod__v`, line and ladder forms, the rung box), the FIRED tag (`.omod__fire`), A's
full-width column (`.omod__across`) and the open row's line (`.orow > .omod`). Reused: `.ofact` (label column, value
type), `.bq`, `.cap`, `.num`, the `.q` tag's 1 px box, `.orow__line2`'s "wraps out of sight" rule.

## Captures (`captures/`)

| File | What |
| --- | --- |
| `sheet-states.png` | every state, A beside B (two cards in landscape, the terminal and controls off), and the open row |
| `B-mining1_P-on.png` | B as built: one pick, portrait with the terminal and the controls, the design's two-rung block (Gold's): the ladder under SELL, both rungs, the FIRED tag |
| `B-model1_P-on.png` | the same frame with the model's own block |
| `B-model2_P-off.png` | B as built: two picks, portrait with the terminal off: the spot list stays, the ladder gave way |
| `B-mining4_P-off.png` | B as built: four picks, half cards: the set alone |
| `table-Gold_P-on.png` | the ore table, Gold's row open (the mockup; the open row is the same in both options) |
| `<T,A,B>-mining<1-3>_<frame>[_ctl-off].png` | every frame of one, two and three picks; T is today |
| `A-mining4_*`, `A-states6_*` | four and six picks (half cards) |
| `<A,B>-states-<a,b,c>_*` | the other states, two cards each, three frames |
| `table-<ore>_<frame>.png` | the open row for each state |

## Not proven

- The fit is the page's own, but the line is added after each render and the fit run again by a resize; a build draws
  it inside the render. The first fit after a render is not tried.
- The module blocks are invented (T544's examples). Nothing seen on the real panel; no pointer hovered a title (read
  from the DOM); no row opened by a real click.
- Headless Edge only, 1080x1920 and 1920x1080, in a seat, the dark look.

## Decisions

| Question | Recommendation | Cost of each | The user's answer |
| --- | --- | --- | --- |
| A or B | **A** | A: one line wherever it shows; at 2.65 it takes the spot list in two terminal-off frames. B: free beside a full column, three lines, wraps in a two-card row | A (Dec 9, about 3:35 PM); **B** at about 6:15 PM, after the build measured A's cost in their frame |
| The level | **2.65 for A** (after the list, before CRAFTS); **2.75 for B** | 2.65 shows the line in more frames and costs the list in two; 2.75 never moves the list, and the line shows only where the list does | 2.65 with A; 2.75 with B |
| The label | **MODULES** (the brief's) | Its value starts 6 to 7 px right of SELL's. FIT would align (3 letters); raising the label floor to 5 sizes aligns every card's labels | MODULES |
| Fired against always on | **A boxed FIRED tag** (mine) | A plain capital word is quieter but reads as a label; a word in brackets needs reading | The boxed tag |
| The ratio | **×1.4, its meaning in the title** (mine) | "1.4× mass" says it on the line, 5 more characters per rung | As in the chosen line (the brief) |
| Twin pairs | **Written out**, "Rieger-C3 + Rieger-C3" (mine) | "2× Rieger-C3" is shorter, and puts a second "×" beside the ratio | As in the chosen line (the brief) |
| The open row | **Under the spot list** (mine) | Above it, the line would split line 2 from the list | Under the spot list |

Decisions marked "mine" are the Designer's, open to change.

## This folder

Tracked, in `dashboard/design/modules/`:
- `DESIGN.md`, this file.
- `modules.js`: the mockup's script, which drew the line into the built page of a test instance (`modWords`: the
  words, which the build's `modWords` in `app.js` follows); `modules.css`: what the line added to the stylesheet,
  taken into `style.css` for the line form.
- `captures/`: `B-mining1_P-on.png`, `B-model1_P-on.png`, `B-model2_P-off.png`, `B-mining4_P-off.png` (B as
  built, T559), `table-Gold_P-on.png` and `sheet-states.png` (the mockup) (the table under "Captures" names each).
  A's captures (`A-mining1_P-on.png`, `A-mining2_L-off_ctl-off.png`, `A-mining4_P-off.png`) were in `891cae4`.

Git-ignored, in `dashboard/data/design/modules/`: the rest of the captures, `capture.py` (`python capture.py --level
2.65 --level-b 2.75`, about 8 minutes; `--only`, `--measure-only`, `--tag`), `sheet.py`, `summ.py`, `measure.json`,
`measure-cross.json` and `titles.json`. The mockup's scripts start their browser through the test harness's `Edge`.
