# Best spots per ore: the look (T531, Designer, 2026-12-09)

**Chosen: B, the spot list** (the user, Dec 9, about 1:10 PM). Option A stays below as history, **not chosen**.
The full mockup (both options, every screen, the build and capture scripts, 156 captures and `measure.json`) stays
git-ignored in `dashboard/data/design/bestspots/`; this folder holds what a build needs: this file, B's stylesheet,
the mockup's fit and B's key captures.

**The ask** (the user, Dec 9, about 10:46 AM): in the ore table (the picker, PICKS.md S2) and on Mining's picked-ore
cards (S1), each ore's **top 3 spots**: each spot named (spot + body), its **share**, the **quality range**, the
**nearest refinery** with its bonus for the ore, and where the ore **sells best**. The facts are T525's
(`.claude/scbot/notes/T525/DATA.md`); the ranking the user settled at 11:32 AM (share x the chance of reaching the
pick's floor, 800 when Any; ties by refinery distance, then name; **the place's system first** when a place is
known; the 9 PYAM-FARSTAT stations are not refineries). The layout does not depend on the ranking.

Two options, drawn on the page as `main` builds it today (the built markup dumped from a test instance, the built
`style.css` linked in place), invented values. **Drawn and measured, not built.**

- **A, "on the lines" (not chosen):** nothing new but lines. A card gains three full-width lines, BEST (the three spots with
  shares), REFINE (the refinery nearest the first spot) and GRADE (the range and the odds at the pick's floor); a
  table row's second line carries Best, Refine and Grade on every row, up to two lines high.
- **B, "the spot list" (chosen):** one new element, a three-row list (spot, system, share, odds, nearest refinery, distance,
  bonus) under a head that holds the grade. On a card it stands under the facts; in the table it opens under one
  row at a time (a click on the ore's name), so the rows keep today's height.

**Chosen: B**, the Designer's pick too, because only B gives each spot its own refinery and odds, which is what the ask lists per spot, and
the picker keeps two more rows in sight (7 against 5, portrait with the terminal). A is the one to choose if the
spots must be visible on every table row without a click. Either way, see *What gives way* below: with two or three
picks in the user's own frame no extra card line survives, today included.

## The word for the quality line: **GRADE**

QUALITY is taken (what the ore's quality moves in a craft). GRADE is five letters, shorter than QUALITY (the longest
label), so the label column does not grow (its floor is 4.5 label sizes, 81 px; 90 in P-off). Its value: the range
and the odds of the pick's floor, "**553-1000** · 800+ in 3-6% of rocks". The range is one per ore, the same in
every system [game]; the odds differ by system (Pyro's wider spread), so with spots in two systems A says both
("800+: 5-9% of rocks in Stanton, 9-15% in Nyx") and B gives each spot its own. QV Breaker's floor (Torite,
Savrilium: 651) is said beside the range: "562-1000 (651-1000 at QV Breaker)". The odds are a range because the
model behind them has two readings (T525 §3); "800+" is the pick's floor (900+ for a 900 pick).

## What each option shows

The invented ores (place: Lyria, Stanton, so Stanton spots come first):

| Ore | State it carries | Spots drawn |
| --- | --- | --- |
| Gold | full data, picked at 800 | ARC L5 (ArcCorp), CRU L4 (Crusader), MIC L3 (microTech), 18% each, +9 more; refineries Pyro Gateway (Stanton) 13.5 Gm -6% (Oct 24), CRU-L1 Ambitious Dream Station 9.2 Gm +3%, MIC-L1 Shallow Frontier Station (the longest station name) 6.1 Gm +4% |
| Riccite | no bonus reported; **no spot in the place's system** (the closest the data has to a Pyro-only ore) | Terminus, Bloom, Ignis (Pyro V), all Pyro, 10%; Ruin Station 0.0 Gm, Orbituary 0.0 Gm, Nyx Gateway (Pyro) 32.0 Gm, each "no report" |
| Savrilium | **invented on purpose**: fewer than 3 spots, a spot with no position, the longest spot names | Asteroid mining bases in Stanton (51) 2% (no position: refinery "?"), QV Breaker Station BRK-235 (Keeger Belt, Nyx) 2%, Levski 4.1 Gm +6% (Nov 9) |

**No ore is Pyro-only and no spawning ore has fewer than 4 spots** [game, `ores.json` read 2026-12-09]: Riccite and
Stileron are Pyro plus "QV Extraction Stations in Nyx (40)". The two states are drawn because the layout must hold
them, from Riccite's "not in this system" case and the invented Savrilium.

**A correction to T525's DATA.md** (§7, the Riccite example): it names Riccite's Nyx spot "Akiro Cluster". The
table says otherwise [game, `ores.json` read 2026-12-09]: Riccite's eight spots are Adir, Akiro Cluster, Asteroid
mining bases in Pyro (86), Bloom, Ignis, Terminus and Vatra, all in Pyro, and **QV Extraction Stations in Nyx (40)**,
its one Nyx spot. Akiro Cluster is a Pyro spot.

### A card (Mining, one to three picks: full cards)

Both options keep the card as built: head, readings, then `.ofacts` with SELL (first column) and CRAFTS, QUALITY,
MOST (second). FOUND goes: the best spots take its place, and are drawn whether or not the ore is in the place's
mix.

- **SELL is the "sells best" line**, unchanged: "**31,000** (Dec 8) at Area 18", in-system first (built rule).
- **A (not chosen, history):** three `.ofact` lines across the card's full width (`.ofacts__wide`, grid-column 1 / -1, the label column
  the first column's, so the values start where SELL's does):
  - BEST "ARC L5 (ArcCorp) 18% · CRU L4 (Crusader) 18% · MIC L3 (microTech) 18% · +9 more" (`clamp1`, whole in
    `title`). A spot's body and, outside the place's system, its system are in brackets. With no spot in the place's
    system the line starts "Not in Stanton:" in `--c-text-3`.
  - REFINE "Pyro Gateway (Stanton) 13.5 Gm from ARC L5 **-6%** (Oct 24)": the refinery nearest the first spot. One
    flex line: **only the station truncates**; the distance, "from <spot>", the bonus and its date never shrink.
    No bonus: "no bonus reported" (`--c-text-3`). No position for the spot: "?" (title says why).
  - GRADE as above (`clamp2`).
- **B (chosen):** the list `.bsl` under the two columns, across the card (inside `.ofacts`, grid-column 1 / -1; a build may
  give it a valid wrapper: a `<dl>` should hold only `dt`/`dd` groups):
  - head: "BEST SPOTS" (`.cap`), "3 of 12" (`--c-text-3`), and right-aligned "GRADE **553-1000**";
  - under it, only when no spot is in the place's system: "Not in Stanton: the best spots elsewhere";
  - one row per spot, cells on the list's seven columns (subgrid): **spot** in `--c-text` 500 with its body in
    `--c-text-3` (wraps to a second line, never cut) · system (`--c-text-3`) · share (`--c-text`) · "800+ 3-6%" ·
    nearest refinery (truncates, whole in `title`) · "13.5 Gm" · bonus "**-6%** (Oct 24)" (`.pos` / `.neg`, date
    `.fdate`) or "no report". No position: the refinery cell "?", the distance and bonus empty.
- **Half cards (four to six picks), both options alike:** SELL, BEST (A's compact line, `clamp2`, in FOUND's place)
  and CRAFTS, as FOUND is today. Captured (`*-mining4_*`).

### A table row (the picker)

- **A (not chosen, history):** the second line `.orow__line2` holds Best (the three spots, no "+N"), Refine (nearest the first spot, no
  "from"), Grade ("800+ 3-6%"), Crafts, One rock; it may take **two lines** (max-height 2 x 1.25 x `--t-s`), and an
  item that does not fit there wraps out of sight, the last first (the built rule, one line taller). Its heads
  (`.otab__cols2`) read Best, Refine, Grade, Crafts, One rock. The old Refinery item (best bonus anywhere) and Found
  item leave the second line; in the wide table (view region 1700 px and over) their line-1 columns Found and Best
  refinery stay, and the second line comes back for Best, Refine and Grade alone.
- **B (chosen):** rows as today, plus a chevron (`i-down`, `--c-text-3`) after each ore's name. A click on the name opens that
  row's list `.bsl` (the card's element, the same columns) under its second line and above LOWEST; the open row is
  `--c-pane` with its chevron turned and in `--c-accent`; one row open at a time, a second click closes it. In the
  wide table the list sits under line 1 and hugs its content (`justify-self: start`), not the full row.

## Layout and measurements [seen, the mockup, headless Edge, 2026-12-09 11:35 to 11:50 AM]

In a seat (the band drawn), the regions match PICKS.md: P-on 1080 x 1006, P-off 1080 x 1486, L-on 1140 x 838,
L-off 1920 x 838. 156 captures, every one measured by `capture.py`:

- **Smallest text** 18 px outside the controls block in every capture (20 px in P-off, where `--t-s` is 21). No
  figure, share, distance, bonus, date or grade cut or painted past its card or row (0 findings). No view overflows.
- **Table rows wholly in sight** as drawn (10 rows, three picked with their LOWEST lines): A: P-on 5, P-off 10,
  L-on 4, L-off 5. B, no row open: P-on 7; one row open: P-on 5 to 6, L-on 3 to 4, L-off 5 to 6.
- **No new color, type size or line width.** Tokens used: `--t-s`, `--t-cap`, `--c-text`, `-2`, `-3`, `--c-accent`,
  `--c-pane`, `--c-ok`, `--c-bad`, `--hair`, `--s-1` to `--s-4`, `--w-semi`. All in `bestspots.css`.

## What gives way (Mining's fit)

The new lines are kinds (PG-16: a kind leaves every card at once). Proposed levels, so that **each frame keeps what
it keeps today** and the new lines show only in room that is left: MOST 2.9, QUALITY 2.8, **GRADE 2.78, REFINE
2.75** (A), **BEST 2.7** (A) or **the list 2.7** (B), both at FOUND's level, then CRAFTS 2.6 and SELL 2.5 as built.
Nothing else moves. The controls' type steps (8) still go first, and the block gives way at 2.15 (PG-13, PG-14).

Kinds every card keeps, in a seat (S SELL, F FOUND, C CRAFTS, Q QUALITY, M MOST, Bst BEST, R REFINE, G GRADE, LIST
the spot list; "Today" is the same invented cards with today's lines, drawn for this comparison):

| Picks | Frame | Today | A | B |
| --- | --- | --- | --- | --- |
| 1 | P-on | S F C Q M; ctl 18 | S C Q M Bst R G; ctl 18 | S C Q M LIST; ctl 14 |
| 1 | P-on ctl-off | S F C Q M; ctl off | S C Q M Bst R G; ctl off | S C Q M LIST; ctl off |
| 1 | P-off | S F C Q; ctl 14 | S C Bst; ctl 14 | S C; ctl 18 |
| 1 | P-off ctl-off | S F C Q M; ctl off | S C Q M Bst R G; ctl off | S C Q LIST; ctl off |
| 1 | L-on | S F C Q M; ctl 12 | S C Bst R; ctl 12 | S C; ctl 16 |
| 1 | L-on ctl-off | S F C Q M; ctl off | S C Q M Bst R G; ctl off | S C Q M LIST; ctl off |
| 1 | L-off | S F C Q M; ctl 14 | S C Bst R G; ctl 14 | S C; ctl 18 |
| 1 | L-off ctl-off | S F C Q M; ctl off | S C Q M Bst R G; ctl off | S C Q M LIST; ctl off |
| 2 | P-on | S; ctl 14 | S; ctl 14 | S; ctl 14 |
| 2 | P-on ctl-off | S F C Q; ctl off | S C Bst; ctl off | S C; ctl off |
| 2 | P-off | S F C Q M; ctl 18 | S C Bst R G; ctl 18 | S C; ctl 18 |
| 2 | P-off ctl-off | S F C Q M; ctl off | S C Q M Bst R G; ctl off | S C Q LIST; ctl off |
| 2 | L-on | none; no ctl | none; no ctl | none; no ctl |
| 2 | L-on ctl-off | none; ctl off | none; ctl off | none; ctl off |
| 2 | L-off | S F C Q M; ctl 12 | S C Bst R G; ctl 14 | S C; ctl 18 |
| 2 | L-off ctl-off | S F C Q M; ctl off | S C Q M Bst R G; ctl off | S C Q M LIST; ctl off |
| 3 | P-on | none; no ctl | none; no ctl | none; no ctl |
| 3 | P-on ctl-off | none; ctl off | none; ctl off | none; ctl off |
| 3 | P-off | S; ctl 12 | S; ctl 12 | S; ctl 12 |
| 3 | P-off ctl-off | S C; ctl off | S C; ctl off | S C; ctl off |
| 3 | L-on | none; no ctl | none; no ctl | none; no ctl |
| 3 | L-on ctl-off | none; ctl off | none; ctl off | none; ctl off |
| 3 | L-off | none; no ctl | none; no ctl | none; no ctl |
| 3 | L-off ctl-off | none; ctl off | none; ctl off | none; ctl off |

What this says:
- **One pick:** A shows all three new lines in P-on (controls at 18 px) and every landscape frame with the controls
  off; B shows the list in P-on but the controls step to 14 px; in P-off with the controls on, A keeps BEST and B
  loses its list.
- **Two or three picks in P-on: no extra card line survives in either option, nor today** beyond SELL (two picks)
  or nothing (three). With the controls off, two picks keep BEST in A and lose the list in B.
- **Tried and not recommended:** the best spots outlasting CRAFTS (level 2.55, `*_best-late` captures). It buys
  BEST nowhere new in P-on, and in B costs CRAFTS too, because the list is four lines high and the kinds are one run.

## Rules a build could get wrong

- A bonus, a price, a distance and every date are never cut: the station (and only it) truncates, whole in
  `title`. A spot's name is never cut: in B it wraps to a second line (the longest, "Asteroid mining bases in
  Stanton (51)", fits on one in every frame drawn); in A's lines it rides a `clamp1`/`clamp2` with its `title`.
- An unknown is "?" (refinery with no position) or left out (no bonus: "no report" / "no bonus reported"); never the
  system's best bonus standing in for the nearest.
- Bonuses are UEX or terminal reports: each keeps its date in `.fdate`, as the built Refinery item does.
- "Not in <system>:" appears only when a place is known and none of the three spots is in its system.
- The list is one kind (`data-group="spots"`), dropped and put back whole; its rows never drop one by one.
- B's class names are new (`.bsl*`): the built `.spot` is the place chooser's button (a collision found and fixed in
  this mockup).
- B's open row is page state, like the draft; one at a time.

## New to the system, and reused

New: B's spot list (`.bsl`, its head and rows on a subgrid) and the table row's chevron and open state; A's
full-width card lines (`.ofacts__wide`) and the refinery line's flex (`.rfn`); `.bq`, quiet words inside a value.
Reused: `.ofact`, `.ofacts`, `.fdate`, `.cap`, `.pos` / `.neg`, `.orow__line2` / `.orow__f`, `.colh`, `i-down`.

## Captures

Filed here (`captures/`, option B, in a seat; the name is `<screen>_<frame>[_ctl-off]`):

| File | What |
| --- | --- |
| `B-mining1_P-on.png` | one pick, full data (Gold), portrait with the terminal; the controls at 14 px |
| `B-one-riccite_P-on.png` | no bonus reported; no spot in the place's system ("Not in Stanton") |
| `B-one-savrilium_P-on.png` | a spot with no position ("?"), two spots, the longest spot and station names |
| `B-mining3_P-on.png` | three picks: no extra card line survives (as today) |
| `B-mining2_L-off_ctl-off.png` | landscape, the terminal and the controls off: two cards side by side, each with its list |
| `B-table-riccite_P-on.png` | the table, narrow region, Riccite's row open |
| `B-table-savrilium_L-off.png` | the table, wide region (1700 px and over), Savrilium's row open |

Every other capture named above (A's, today's comparison, the `_best-late` order variant, the contact sheets) is in
the git-ignored mockup's `captures/`.

## Not proven

- The fit is the mockup's stand-in (`fit.js`, PICKS' copy with today's and the new levels), not app.js's;
  "controls off" is the block hidden and its levels removed, standing in for `page.controls` "hide" (T524).
- The values are invented; the real catalog may hold longer combinations (a long station beside a long spot) than
  drawn. Nothing was seen on the real panel; no pointer opened a B row; `title` tooltips not tried.
- The odds as a range ("3-6%") rest on T525's two readings of the quality model [verify there].
- Rendered in headless Edge only (subgrid included).

## Decisions

| Question | Recommendation | Cost of each | The user's answer |
| --- | --- | --- | --- |
| A or B | **B** | B: one new element and a click per ore in the table; the list is 4 lines on a card (controls 14 px with one pick in P-on). A: no new element, but one refinery (the first spot's) and two fewer table rows in sight | **B** (Dec 9, about 1:10 PM) |
| The quality line's word | **GRADE** | RANGE reads as a distance beside Gm; ODDS hides the range | |
| Where the spots stand in the order of giving way | **FOUND's level (2.7)**, REFINE and GRADE just before it | Later (2.55) gains nothing in the user's frame and costs CRAFTS in B | |
| Best spots drawn even when the ore is in the place's mix (FOUND is not today) | **Yes** (mine) | One more line or list on such a card | |
| A's table: Refinery (best anywhere) and Found leave the second line | **Yes** (mine; their wide columns stay) | The best bonus anywhere is then seen only in the wide table | |

Decisions marked "mine" are the Designer's, open to change.

## This folder

- `DESIGN.md`, this file.
- `bestspots.css`: what B adds to the built stylesheet (the spot list, the table row's chevron and open state); no
  new token.
- `fit.js`: the mockup's stand-in for app.js `fit()` (PICKS' copy with today's levels; B's list at 2.7, and A's
  levels kept from the comparison). Not the page's code.
- `captures/`: above.

The mockup itself (`build.py`, `capture.py`, `basecap.py`, the dumped markup it builds on, every screen) is
git-ignored in `dashboard/data/design/bestspots/`: `python basecap.py` there dumps the built page from a test
instance, then `python build.py && python capture.py` rebuild and recapture (about 6 minutes).
