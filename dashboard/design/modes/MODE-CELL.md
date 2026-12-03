# The band's MODE cell, fitted to the band's line counts

A design for a Worker to build: the rework of stage M3 (`MODES.md` §2 and §5). Written 2026-12-02
from about 4:30 PM by the Architect of queue task T177, for build 4.10.201.48085. Portrait comes
first, as the user asked (`../../DECISIONS.md` PG-9). Every layout here was rendered and measured on
mockups: copies of M3's page with the change made in them, on test instances with invented values,
in headless Edge. **Nothing here is built, and nothing has been seen on the side monitor.**

How each fact is known: **[seen]** measured or read on this PC, with the date; **[verify]** my
reasoning or an open point. Decisions marked *mine* are open to change. Measurements were taken with
the game not running on the band; the page's fonts and scale are the same with it running.

## What it is for, and what it is not

Stage M3 (T173) put the MODE cell first in the ship band, as the user chose (`MODES.md` "Decided",
Q2: "The ship band's first cell"). A cell of its own costs 116 to 203 px, and a VTOL ship's band had
17 to 113 px to spare at 1920, so M3 added a line: one more at 1920 in every VTOL state, and at 1080
one more in most of them. The user chose (2026-12-02, about 4:20 PM) **"Redesign to fit"**, not
"accept the wrap", and then (about 4:27 PM): "i use SC Dashboard in portrait mode on the 15.6" side
monitor so we need to always make sure our design is perfect for that orientation".

This design keeps MODE the band's first cell and every line count the tests pin, in both
orientations, for every word the cell can show. It does not change the words (`MODES.md` §2), the
key ring's rule (M3's `shown()` and `verified()`), the service, or the rig reader (task T174).

## Where it stands

- **Designed, mocked up and measured** (2026-12-02, 4:30 to 5:00 PM): design **A** recommended, **AB**
  the alternative; four other options measured or reasoned out (below).
- **Waiting on the user:** A or AB ("Decisions", Q1). The Worker brief covers both:
  `.claude/scbot/queue/T173.rework.brief.md` (git-ignored).
- **Then:** the rework of M3 in its worktree, a review, and the commit of M3 with it.

## The facts it rests on

- **The band's room** is 1,880 px at 1920 (padding 20 a side) and 1,056 at 1080 (24 a side) [seen
  2026-12-02, T177's probe; the same as 6b-D's]. The band spans the whole frame in both orientations
  with the terminal on or off (landscape: across the terminal's column; portrait: the terminal is a
  band at the bottom), so **the terminal cannot change the band's lines**; T173's 960 probes and
  T177's 3,072 found no difference from the terminal or the look [seen].
- **The pins** (`test_the_band_s_lines_at_1920_and_1080_nothing_cut`, from 6b-D's measurement,
  `../../CLAUDE.md`, "Measured (the ship band, stage 6b-D)") [seen]: a ship without VTOL 1 line at
  1920 and 2 at 1080; every VTOL state measured (VTOL In at 1,236 m/s, landing, landing with Lights and
  LAMP on, VTOL In with the gear moving, gear and VTOL moving at 187 and at 1,236 m/s, the two
  decoupled states) 1 and 2; the longest (decoupled, gear and VTOL moving, 1,888 m/s, 188 / 188) 2 and
  3. The test pins six of these; this design holds all twelve.
- **The room each VTOL state left at 1920 before M3:** 113, 93, 110, 87, 31, 17, 42 and 37 px (6b-D)
  [seen]. A cell of its own can never fit 17 px: MODE's is 116 px with the dash alone [seen, T173 and
  T177]. So something around it has to give.
- **The cells' parts at 1920** [seen 2026-12-02, T177, `cells-m3.json`]: a cell is 2 x 20 px of padding
  + its label + 12 px + its value. Labels: MODE 52 px, FLIGHT 66, GEAR 50, VTOL 47. Values: the dash 11,
  NAV 35, SCM 38, MINING 64, EXTRACT 77, NAV/SCN 79, SALVAGE 79, SCM/MSL 83, SCM/GUN 83, FRACTURE 91;
  Coupled 81, the triangle with Decoupled 132; VTOL In 19, Out 34, Moving 69. At 1080 each cell is 8
  px wider (padding 24).
- **The H2 cell's form** (stage 6b-D): QT's row under H2 in the same cell, two rows of 21 px with 4 px
  between them, fits the band's 48 px line, so a second row adds no height
  (`../../CLAUDE.md`, "The ship band and the balance") [seen].

## The design (A): Flight a row under MODE, in the first cell

1. **The first cell is MODE's**, as decided (Q2), and holds two rows in the H2 cell's form: **MODE**
   and its word on top, **FLIGHT** and its word under it. A grid of two columns (label, value):
   `align-items: center; align-content: center; row-gap: var(--s-1)`, the column gap the cell's own
   `--s-3` (12 px). The labels share a column and so do the values, so the two words start at the
   same x. *Mine:* MODE on top, because it is the cell's name and the user's request.
2. **Flight's own cell goes.** The band's order: MODE (with Flight), H2 (with QT's row), Speed, Gear,
   VTOL (VTOL ships), Lights, LAMP, Pwr, Decoy, Noise, the key.
3. **Width, no fixed number:** 2 x `--rd-pad` + the wider label (FLIGHT, 66 px) + 12 + the wider value.
   Flight's value is 81 px (Coupled) or 132 (the triangle with Decoupled), so with Decoupled the MODE
   word never widens the cell, and with Coupled only SCM/GUN, SCM/MSL, SCM/SCN and FRACTURE do, by 1 to
   10 px. Against the band before M3 (Flight's 200 px cell at 1920), the first cell costs 0 to 10 px.
   Measured: 200 to 210 px at 1920 when coupled, 251 when decoupled; 8 px more at 1080.
4. **Tones:** Flight's amber and its triangle stay Flight's: the tone class goes on Flight's row
   (`rd__row rd--flight rd--warn`, a `span` with `display: contents`), never on the cell, so the
   existing `.rd--warn > .rd__v` colors Flight's word alone. MODE never takes a tone or the triangle.
5. **Both orientations:** the same cell. `--rd-pad` 20 px at 1920 and 24 in the narrow block, as now;
   lines of 52 and 48 px. In portrait the first line holds MODE / FLIGHT, H2, Speed, Gear and, on a VTOL
   ship, VTOL; the second Lights, LAMP, Pwr, Decoy, Noise and the key: the lines before M3, with Flight
   moved into the first cell. On a ship without VTOL, Lights joins the first line, as before M3.
6. **Both looks:** the geometry is the same (measured); colors come from the existing tokens, no new
   token, no new color, nothing under 18 px.
7. **The terminal on or off:** no effect on the band (fact above; measured).
8. **States:** no mode word: the dimmed dash in MODE's row. Stale: the whole band dims, as now.
   Offline: the band is hidden, as now. A jump: Speed's dash, as now. Flight's dash when the block
   has no Flight word, as now.
9. **The key ring:** M3's rule stands. The band shows the same readings, only arranged differently,
   so `shown()` is unchanged.
10. **A new MODE word** wider than FRACTURE (91 px at 1920) eats into the tightest state's room at 1920
    (7 px: "Measured"). Measure any new word over this matrix before it ships (*mine*).

What the user sees change, against the band before M3: the MODE row on top of the first cell, and
Flight moved from the middle of the band to that cell, under MODE. Everything else is where it was.

## The alternative (AB): A, and VTOL a row under Gear

A as above, and the Gear cell takes the same form: **GEAR** on top, **VTOL** under it on a VTOL ship
(the row hidden on any other, so the Gear cell is then exactly as now). VTOL's own cell goes. The
gain: the band is **one line at 1920 and two at 1080 in every state measured, the longest included**,
with 106 px or more to spare at 1920 and 16 or more at 1080, so it never changes height and the view
under it never moves when the gear or VTOL starts moving. The costs: VTOL moves under Gear; in portrait
a VTOL ship's Lights moves up to the first line, so Lights and LAMP sit on different lines (as they
already do for a ship without VTOL); and the longest state's pins change, downward (2 to 1 at 1920, 3
to 2 at 1080), which the user's "let the band wrap when long" (TM-8) then no longer needs for today's
values (the wrap stays, for values not yet seen).

## Measured

**How** [seen 2026-12-02, 4:38 to 4:57 PM, the game not running]: the band as M3 built it, with
each design's change made in a copy of the page (`app.js`, `style.css`), on a test instance over
`samples/run_a.log` with a played stream, in headless Edge; each cell's box read with
`getBoundingClientRect`. The states are 6b-D's and T173's; the MODE word is written into each message
through the tests' EDIT hook (a test instance has no rig). Every one of the cell's 16 words (the dash,
SCM, NAV, GUN, MSL, SCN, SCM/GUN, SCM/MSL, SCM/SCN, NAV/GUN, NAV/MSL, NAV/SCN, MINING, FRACTURE,
EXTRACT, SALVAGE), both looks, the terminal on and off, at 1080x1920 and 1920x1080: 1,536 probes a
design. **The look and the terminal changed nothing in any probe; no cell was cut; the first cell's
words start at `--pad` (36 / 40 px) and the key's end there.** "Room" is the least room left on a full
line, over all words; the key shows its words, the ring alone, or nothing (its rules are unchanged).

**A, portrait first.** Lines at 1080x1920 and at 1920x1080, against the count before M3 for the same
values:

| Values | Before M3 | A at 1080x1920: lines; room; key | A at 1920x1080: lines; room; key |
| --- | --- | --- | --- |
| A ship without VTOL, gear up, coupled, 186 m/s (QT or not) | 2 / 1 | **2**; 127 px; words | **1**; 241 px; words |
| VTOL In, gear up, coupled, 1,236 m/s, 96 / 96 | 2 / 1 | **2**; 106 px; ring | **1**; 103 px; ring |
| VTOL Out, gear down, coupled, 12 m/s (landing) | 2 / 1 | **2**; 106 px; ring | **1**; 83 px; ring |
| The same, Lights and LAMP on | 2 / 1 | **2**; 123 px; ring | **1**; 100 px; ring |
| VTOL In, gear moving, coupled, 88 m/s | 2 / 1 | **2**; 106 px; ring | **1**; 77 px; ring |
| Gear and VTOL moving, coupled, 187 m/s | 2 / 1 | **2**; 67 px; ring | **1**; 21 px; none |
| Gear and VTOL moving, coupled, 1,237 m/s | 2 / 1 | **2**; 53 px; ring | **1**; 7 px; none |
| VTOL Out, gear down, decoupled, 16 m/s | 2 / 1 | **2**; 88 px; ring | **1**; 42 px; none |
| VTOL In, gear moving, decoupled, 89 m/s | 2 / 1 | **2**; 83 px; ring | **1**; 37 px; none |
| The longest, 1,888 m/s, 188 / 188, QT or not | 3 / 2 | **3**; 56 px; words | **2**; 73 px; words |
| The longest with QT, 1,887 m/s | 2 / 2 | **2**; 1 px; ring | **2**; 74 px; words |

Every count is the count before M3, for every word. The first cell is 200 px at 1920 when coupled
(SCM/SCN 201, SCM/MSL and SCM/GUN 202, FRACTURE 210) and 251 when decoupled, whatever the word; 8 px
more at 1080. In the decoupled states the band's widths are exactly those before M3, in another order.
The last row is 6b-D's own edge ("1,887 m/s: 2, 97 px, the first line 1,055 of 1,056"): one digit
narrower than the pinned 1,888, the band fits two lines with 1 px to spare, before M3 and with A alike
(both measured again today: 1,055 of 1,056 on both pages). With 1,888 m/s in portrait the third line
holds Noise and the key (before M3: Decoy, Noise and the key).

**AB.** Every state above takes **2 lines at 1080x1920 and 1 at 1920x1080**, the longest too (16 to
17 px of room at 1080, 106 at 1920); the everyday VTOL states keep 48 to 118 px at 1080 and 156 to 234
at 1920, and the key keeps its words in all of them at 1920 but the longest.

**Beyond the pins** (wide digits in coupled states, which no test pins; dark look, terminal on,
all 16 words; lines at 1920 / 1080):

| Values | Before M3 | M3 as built | A | AB |
| --- | --- | --- | --- | --- |
| Gear and VTOL moving, coupled, 1,888 m/s, 96 / 96 | 1 / 2 | 2 / 3 | 1 / 2 | 1 / 2 |
| The same with 188 / 188 | 2 / 2 | 2 / 3 | 2 / 2 | 1 / 2 |
| VTOL In, gear up, coupled, 1,888 m/s, 188 / 188, Lights and LAMP on | 1 / 2 | 2 / 2 or 3 | 1 / 2 | 1 / 2 |
| No VTOL, gear moving, decoupled, 1,888 m/s, 188 / 188 | 1 / 2 | 1 or 2 / 2 or 3 | 1 / 2 | 1 / 2 |

**Where the data is** (git-ignored, `.claude/scbot/notes/T177/`): `measure-A.json`, `measure-AB.json`
with `measure-A.md` and `measure-AB.md`; `extra-*.json` and `longest-*.json`; the model of the other
options, `model-1.md`, from `cells-m3.json`; the mockups in `mock/`; the scripts in `scripts/`; the
captures (before M3, M3 as built, A, AB and B; both looks, the terminal off and on, portrait first) in
`captures/`, side by side in `index.html`. The model reproduced all 240 of M3's measured line counts
before it was used for the options not mocked up.

## Considered and rejected

| Option | What it does | Why not |
| --- | --- | --- |
| M3 as built, the wrap accepted | MODE a cell of its own | The user chose "Redesign to fit". |
| B: VTOL under Gear, MODE a cell of its own | Frees the VTOL cell (119 to 169 px) | Fails at 1920: gear and VTOL moving at 1,237 m/s with FRACTURE, and the decoupled states with the longer words (VTOL In from MINING up, VTOL Out from EXTRACT up), take 2 lines; at 1080 its margins are 1 to 7 px [modeled from measured widths; the FRACTURE cases captured beside A and AB]. |
| C: Noise under Decoy, MODE alone | Frees one figure cell (about 128 px) | Fails at both widths: the decoupled states take 2 lines at 1920 and 3 at 1080 [modeled from measured widths, and captured]. |
| D: LAMP under Lights, MODE alone | Frees one word cell | Fails as C [modeled]. |
| B with C, or B with D | Two pairs, MODE alone | 1920 fits; at 1080 a VTOL ship's margins are 1 to 7 px, so portrait is on a knife edge [modeled]. |
| Tighter cells | `--rd-pad` 20 to 14 px at 1920 frees about 120 px | Not enough for words from MINING up in the decoupled states, crowds the line work the user already tightened once (TM-8), and needs the same at 1080 [reasoned]. |
| A shorter word or an icon | MODE's value narrower | The dash alone is 116 px of cell at 1920 against 17 px of room: the label and padding are the cost, not the word. Icons would replace the user's own words (`MODES.md` §2) [reasoned]. |
| The key shrinking further | | The key already shrinks to nothing and never forces a line; there is nothing left to take [seen, 6b-D]. |
| MODE in the status strip, or merged into STATE | A cell outside the band | Against the user's Q2 ("the ship band's first cell"); the strip is the game's state, not the ship's, and its two-row rules (PG-6) have no room in portrait's first row [reasoned]. |
| MODE over Flight at Flight's place | Flight stays put | MODE would not be first (Q2) [reasoned]. |
| MODE with Speed | The two rows MODE and SPEED | Speed's value changes every second and its unit makes the value column 30 px wider; Flight is a mode too [reasoned]. |

## Decisions

| # | Question | Recommendation, first | What each option costs | The user's answer |
| --- | --- | --- | --- | --- |
| Q1 | How MODE fits the band | **A: Flight a row under MODE in the first cell.** Every pinned count holds, every word, both orientations; the least change to the band. | A: Flight moves from the middle of the band to the first cell. AB: as A, and VTOL moves under Gear, and the band never changes height (the longest's pins go down: 1 at 1920, 2 at 1080), but in portrait a VTOL ship's Lights moves up a line. | **AB, the user's choice (2026-12-02, about 5:52 PM, through AskUserQuestion, recommended by the lead under PG-9: the band never changes height, portrait always 2 lines)** |

*Mine, open to change:* MODE on top of the first cell; the first cell's columns shared (MODE's word
starts where Flight's does); a new word measured before it ships.

## How it will be attacked

What a reviewer should try first, and what the tests must catch:

1. **The widest word in the tightest state at 1920:** FRACTURE with gear and VTOL moving at 1,237 m/s,
   coupled: 7 px to spare. The line test must run its states with FRACTURE as well as the dash (today
   it runs only the dash, because its stream sends no annunciators).
2. **States outside the pins** with wide digits (1,888 m/s, 188 / 188; "4" is this face's widest, review T187) in coupled states: see
   "Measured", "Beyond the pins".
3. **The tone leaking:** Flight amber must not color MODE's word (the class on the row, not the cell).
4. **The row read as a cell:** the tests' band reader must list Flight as a row of the first cell, so a
   build that leaves Flight a cell of its own fails the order test.
5. **A ship without VTOL** (AB: the Gear cell with its VTOL row hidden must be exactly as wide as
   today's Gear cell).
6. **Light look, terminal on, portrait:** one capture of each against the dark one; the geometry must
   be the same.

## The rework stage

The Worker's brief: `.claude/scbot/queue/T173.rework.brief.md`. It builds A (or AB, by the user's
answer) in M3's worktree, sets the two held-back tests to the pins above with FRACTURE added, writes
the doc lines T173 owed, and measures its build over the same matrix with T177's scripts
(`.claude/scbot/notes/T177/scripts/`), which must reproduce the table above.
